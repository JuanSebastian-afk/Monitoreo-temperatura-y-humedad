"""Pruebas del simulador de lecturas sin hardware (MDS-26)."""

import io
import json
import math
import os
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from device.simulator import (
    HUMEDAD_MAX,
    HUMEDAD_MIN,
    TEMPERATURA_MAX_C,
    TEMPERATURA_MIN_C,
    SalidaLocal,
    Simulador,
    intervalo_predeterminado,
    main,
)
from server import database

PATRON_UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
INICIO = datetime(2026, 11, 27, 18, 0, 0, tzinfo=timezone.utc)


class RelojControlable:
    """Reloj de pruebas que avanza un paso fijo en cada llamada."""

    def __init__(self, inicio=INICIO, paso_segundos=10):
        self.inicio = inicio
        self.paso = timedelta(seconds=paso_segundos)
        self.llamadas = 0

    def __call__(self):
        instante = self.inicio + self.paso * self.llamadas
        self.llamadas += 1
        return instante


class TransporteMemoria:
    """Transporte de pruebas que conserva las mediciones recibidas."""

    def __init__(self):
        self.mediciones = []

    def enviar(self, medicion):
        self.mediciones.append(medicion)


class ClienteHTTPFalso:
    """Sustituye a ClienteHTTP y conserva lo que recibe del simulador."""

    instancias = []

    def __init__(self):
        self.mediciones = []
        ClienteHTTPFalso.instancias.append(self)

    def enviar(self, medicion):
        self.mediciones.append(medicion)


def leer_json_lineas(texto):
    return [json.loads(linea) for linea in texto.splitlines() if linea.strip()]


class SimuladorTest(unittest.TestCase):
    def crear_simulador(self, **kwargs):
        opciones = {
            "semilla": 2026,
            "intervalo_segundos": 0,
            "reloj": RelojControlable(),
        }
        opciones.update(kwargs)
        return Simulador(**opciones)

    def test_salida_reproducible_con_misma_semilla_y_reloj(self):
        salidas = []
        for _ in range(2):
            flujo = io.StringIO()
            self.crear_simulador(transporte=SalidaLocal(flujo)).ejecutar(cantidad=3)
            salidas.append(flujo.getvalue())

        self.assertEqual(salidas[0], salidas[1])
        self.assertEqual(len(leer_json_lineas(salidas[0])), 3)

    def test_semilla_distinta_cambia_las_lecturas(self):
        primera = TransporteMemoria()
        segunda = TransporteMemoria()
        self.crear_simulador(semilla=1, transporte=primera).ejecutar(cantidad=3)
        self.crear_simulador(semilla=2, transporte=segunda).ejecutar(cantidad=3)

        self.assertNotEqual(primera.mediciones, segunda.mediciones)

    def test_json_tiene_tipos_del_contrato_y_marca_simulado(self):
        flujo = io.StringIO()
        self.crear_simulador(transporte=SalidaLocal(flujo)).ejecutar(cantidad=1)
        datos = leer_json_lineas(flujo.getvalue())[0]

        self.assertEqual(
            set(datos), {"simulado", "temperatura", "humedad", "medida_en"}
        )
        self.assertIs(datos["simulado"], True)
        self.assertIs(type(datos["temperatura"]), float)
        self.assertIs(type(datos["humedad"]), float)
        self.assertIsInstance(datos["medida_en"], str)

    def test_temperatura_y_humedad_en_rangos_finitos(self):
        transporte = TransporteMemoria()
        self.crear_simulador(transporte=transporte).ejecutar(cantidad=200)

        self.assertEqual(len(transporte.mediciones), 200)
        for medicion in transporte.mediciones:
            with self.subTest(medicion=medicion):
                temperatura = medicion["temperatura"]
                humedad = medicion["humedad"]
                self.assertIsInstance(temperatura, float)
                self.assertIsInstance(humedad, float)
                self.assertTrue(math.isfinite(temperatura))
                self.assertTrue(math.isfinite(humedad))
                self.assertGreaterEqual(temperatura, TEMPERATURA_MIN_C)
                self.assertLessEqual(temperatura, TEMPERATURA_MAX_C)
                self.assertGreaterEqual(humedad, HUMEDAD_MIN)
                self.assertLessEqual(humedad, HUMEDAD_MAX)

    def test_medida_en_usa_formato_utc_fijo_y_reloj_controlable(self):
        transporte = TransporteMemoria()
        self.crear_simulador(
            reloj=RelojControlable(paso_segundos=10),
            transporte=transporte,
        ).ejecutar(cantidad=3)

        for indice, medicion in enumerate(transporte.mediciones):
            texto = medicion["medida_en"]
            self.assertRegex(texto, PATRON_UTC)
            instante = datetime.strptime(texto, "%Y-%m-%dT%H:%M:%SZ").replace(
                tzinfo=timezone.utc
            )
            self.assertEqual(instante, INICIO + timedelta(seconds=10 * indice))

    def test_generacion_y_transporte_estan_separados(self):
        transporte = TransporteMemoria()
        self.crear_simulador(transporte=transporte).ejecutar(cantidad=1)
        medicion = transporte.mediciones[0]

        self.assertEqual(
            set(medicion), {"temperatura", "humedad", "medida_en"}
        )
        flujo = io.StringIO()
        SalidaLocal(flujo).enviar(medicion)
        self.assertIn('"simulado": true', flujo.getvalue())

    def test_cantidad_finita_e_intervalo_configurable(self):
        transporte = TransporteMemoria()
        dormir = mock.Mock()
        simulador = self.crear_simulador(
            intervalo_segundos=7,
            transporte=transporte,
            dormir=dormir,
        )

        self.assertEqual(simulador.ejecutar(cantidad=3), 3)
        self.assertEqual(len(transporte.mediciones), 3)
        self.assertEqual(dormir.call_args_list, [mock.call(7), mock.call(7)])

    def test_intervalo_cero_no_duerme(self):
        dormir = mock.Mock()
        simulador = self.crear_simulador(
            intervalo_segundos=0,
            transporte=TransporteMemoria(),
            dormir=dormir,
        )

        self.assertEqual(simulador.ejecutar(cantidad=2), 2)
        dormir.assert_not_called()

    def test_rechaza_intervalo_y_cantidad_invalidos(self):
        with self.assertRaises(ValueError):
            Simulador(intervalo_segundos=-1)

        simulador = self.crear_simulador(transporte=TransporteMemoria())
        with self.assertRaises(ValueError):
            simulador.ejecutar(cantidad=-1)

    def test_cli_produce_tres_muestras_sin_hardware(self):
        salida = io.StringIO()
        with redirect_stdout(salida):
            codigo = main(
                ["--semilla", "7", "--cantidad", "3", "--intervalo", "0"]
            )

        self.assertEqual(codigo, 0)
        datos = leer_json_lineas(salida.getvalue())
        self.assertEqual(len(datos), 3)
        self.assertTrue(all(dato["simulado"] is True for dato in datos))

    def test_integracion_usa_base_de_prueba(self):
        with tempfile.TemporaryDirectory() as temporal:
            ruta = Path(temporal) / "simulador-prueba.db"
            database.inicializar_db(ruta)
            transporte = TransporteMemoria()
            self.crear_simulador(transporte=transporte).ejecutar(cantidad=3)

            for medicion in transporte.mediciones:
                database.insertar_medicion(**medicion, db_path=ruta)

            filas = database.consultar_mediciones(db_path=ruta)
            self.assertEqual(len(filas), 3)
            self.assertTrue(ruta.exists())

    def test_intervalo_predeterminado_es_diez_segundos(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("INTERVALO_SEGUNDOS", None)
            self.assertEqual(intervalo_predeterminado(), 10)

    def test_cli_enviar_usa_el_cliente_http_del_dispositivo(self):
        ClienteHTTPFalso.instancias = []
        with mock.patch("device.api_client.ClienteHTTP", ClienteHTTPFalso):
            codigo = main(
                [
                    "--enviar",
                    "--semilla",
                    "7",
                    "--cantidad",
                    "3",
                    "--intervalo",
                    "0",
                ]
            )

        self.assertEqual(codigo, 0)
        self.assertEqual(len(ClienteHTTPFalso.instancias), 1)
        mediciones = ClienteHTTPFalso.instancias[0].mediciones
        self.assertEqual(len(mediciones), 3)
        for medicion in mediciones:
            self.assertEqual(
                set(medicion), {"temperatura", "humedad", "medida_en"}
            )
            self.assertGreaterEqual(medicion["temperatura"], TEMPERATURA_MIN_C)
            self.assertLessEqual(medicion["temperatura"], TEMPERATURA_MAX_C)
            self.assertGreaterEqual(medicion["humedad"], HUMEDAD_MIN)
            self.assertLessEqual(medicion["humedad"], HUMEDAD_MAX)


if __name__ == "__main__":
    unittest.main()
