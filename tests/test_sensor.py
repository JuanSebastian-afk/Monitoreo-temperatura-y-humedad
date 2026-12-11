"""Pruebas de lectura del sensor GrovePi (MDS-6 / MDS-16).

Las pruebas no requieren GrovePi ni hardware: el acceso real se reemplaza por
un doble inyectado en :class:`device.sensor.LectorGrovePi`. Todo el archivo es
compatible con Python 3.5, la version de la Raspberry Pi.
"""

import io
import json
import math
import os
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from device.sensor import (
    HUMEDAD_MAX,
    HUMEDAD_MIN,
    MODULO_DHT_PREDETERMINADO,
    PIN_DHT_PREDETERMINADO,
    TEMPERATURA_MAX_C,
    TEMPERATURA_MIN_C,
    LectorGrovePi,
    SalidaLocal,
    Sensor,
    cargar_grovepi,
    crear_medicion,
    formatear_utc,
    leer_sensor_grovepi,
    main,
    validar_lectura,
)
from server import database

PATRON_UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
INICIO = datetime(2026, 11, 27, 18, 0, 0, tzinfo=timezone.utc)


class RelojControlable(object):
    """Reloj de pruebas que avanza un paso fijo en cada llamada."""

    def __init__(self, inicio=INICIO, paso_segundos=10):
        self.inicio = inicio
        self.paso = timedelta(seconds=paso_segundos)
        self.llamadas = 0

    def __call__(self):
        instante = self.inicio + self.paso * self.llamadas
        self.llamadas += 1
        return instante


class LectorSecuencia(object):
    """Doble de hardware que devuelve lecturas en orden."""

    def __init__(self, lecturas):
        self.lecturas = list(lecturas)
        self.llamadas = 0

    def leer(self):
        indice = self.llamadas
        self.llamadas += 1
        if indice >= len(self.lecturas):
            return self.lecturas[-1]
        return self.lecturas[indice]

    def __call__(self):
        return self.leer()


class TransporteMemoria(object):
    """Transporte de pruebas que conserva las mediciones recibidas."""

    def __init__(self):
        self.mediciones = []

    def enviar(self, medicion):
        self.mediciones.append(medicion)


class GrovePiFalso(object):
    """Doble de la biblioteca grovepi con la funcion dht."""

    def __init__(self, respuesta):
        self.respuesta = respuesta
        self.llamadas = []

    def dht(self, pin, modulo):
        self.llamadas.append((pin, modulo))
        return self.respuesta


def leer_json_lineas(texto):
    return [json.loads(linea) for linea in texto.splitlines() if linea.strip()]


class ValidacionTest(unittest.TestCase):
    def test_acepta_numeros_y_redondea_a_dos_decimales(self):
        self.assertEqual(validar_lectura(26, 65), (26.0, 65.0))
        self.assertEqual(validar_lectura(26.555, 65.234), (26.55, 65.23))

    def test_acepta_los_limites_del_sensor(self):
        self.assertEqual(
            validar_lectura(TEMPERATURA_MIN_C, HUMEDAD_MIN),
            (TEMPERATURA_MIN_C, HUMEDAD_MIN),
        )
        self.assertEqual(
            validar_lectura(TEMPERATURA_MAX_C, HUMEDAD_MAX),
            (TEMPERATURA_MAX_C, HUMEDAD_MAX),
        )

    def test_rechaza_tipos_y_numeros_no_finitos(self):
        casos = [
            (True, 50.0),
            ("26.5", 50.0),
            (None, 50.0),
            (25.0, False),
            (25.0, "50"),
            (math.nan, 50.0),
            (math.inf, 50.0),
            (25.0, -math.inf),
        ]

        for temperatura, humedad in casos:
            with self.subTest(temperatura=temperatura, humedad=humedad):
                with self.assertRaises(ValueError):
                    validar_lectura(temperatura, humedad)

    def test_rechaza_valores_fuera_de_rango(self):
        casos = [
            (-0.1, 50.0),
            (50.1, 50.0),
            (25.0, -0.1),
            (25.0, 100.1),
        ]

        for temperatura, humedad in casos:
            with self.subTest(temperatura=temperatura, humedad=humedad):
                with self.assertRaises(ValueError):
                    validar_lectura(temperatura, humedad)


class MedicionTest(unittest.TestCase):
    def test_crea_medicion_con_reloj_controlable_y_utc(self):
        medicion = crear_medicion(
            26.555,
            65.234,
            reloj=RelojControlable(paso_segundos=10),
        )

        self.assertEqual(
            medicion,
            {
                "temperatura": 26.55,
                "humedad": 65.23,
                "medida_en": "2026-11-27T18:00:00Z",
            },
        )

    def test_fecha_sin_zona_se_interpreta_como_utc(self):
        medicion = crear_medicion(
            25.0,
            50.0,
            reloj=lambda: datetime(2026, 11, 27, 18, 0, 0),
        )

        self.assertEqual(medicion["medida_en"], "2026-11-27T18:00:00Z")
        self.assertRegex(medicion["medida_en"], PATRON_UTC)

    def test_fecha_con_zona_se_normaliza_a_utc(self):
        zona = timezone(timedelta(hours=-5))
        instante = datetime(2026, 11, 27, 13, 0, 0, tzinfo=zona)

        self.assertEqual(formatear_utc(instante), "2026-11-27T18:00:00Z")

    def test_reloj_que_no_devuelve_datetime_falla(self):
        with self.assertRaises(TypeError):
            formatear_utc("2026-11-27T18:00:00Z")


class LectorGrovePiTest(unittest.TestCase):
    def test_llama_a_dht_con_el_puerto_y_tipo_confirmados(self):
        grovepi = GrovePiFalso([26.5, 65.2])

        lectura = LectorGrovePi(cargador=lambda: grovepi).leer()

        self.assertEqual(grovepi.llamadas, [(4, 0)])
        self.assertEqual(lectura, (26.5, 65.2))

    def test_permite_cambiar_puerto_y_tipo(self):
        grovepi = GrovePiFalso([27.0, 70.0])

        lectura = LectorGrovePi(
            pin=7,
            modulo=1,
            cargador=lambda: grovepi,
        ).leer()

        self.assertEqual(grovepi.llamadas, [(7, 1)])
        self.assertEqual(lectura, (27.0, 70.0))

    def test_atajo_permite_inyectar_el_doble(self):
        grovepi = GrovePiFalso([25.0, 60.0])

        lectura = leer_sensor_grovepi(cargador=lambda: grovepi)

        self.assertEqual(grovepi.llamadas, [(4, 0)])
        self.assertEqual(lectura, (25.0, 60.0))

    def test_rechaza_puerto_y_tipo_invalidos(self):
        with self.assertRaises(ValueError):
            LectorGrovePi(pin=-1)
        with self.assertRaises(ValueError):
            LectorGrovePi(pin=True)
        with self.assertRaises(ValueError):
            LectorGrovePi(pin="4")
        with self.assertRaises(ValueError):
            LectorGrovePi(modulo=-1)

    def test_rechaza_respuesta_con_formato_incorrecto(self):
        grovepi = GrovePiFalso([26.5])

        with self.assertRaises(ValueError):
            LectorGrovePi(cargador=lambda: grovepi).leer()

    def test_grovepi_ausente_produce_error_explicito(self):
        with mock.patch.dict(sys.modules, {"grovepi": None}):
            with self.assertRaises(RuntimeError):
                cargar_grovepi()


class SensorTest(unittest.TestCase):
    def test_lee_valida_y_marca_la_medicion(self):
        lector = LectorSecuencia([(26.555, 65.234)])
        sensor = Sensor(lector=lector, reloj=RelojControlable())

        medicion = sensor.leer()

        self.assertEqual(
            medicion,
            {
                "temperatura": 26.55,
                "humedad": 65.23,
                "medida_en": "2026-11-27T18:00:00Z",
            },
        )
        self.assertEqual(lector.llamadas, 1)

    def test_rechaza_lector_con_formato_o_valores_invalidos(self):
        casos = [
            None,
            (26.5,),
            ("26.5", 65.2),
            (26.5, 101.0),
        ]

        for crudo in casos:
            with self.subTest(crudo=crudo):
                with self.assertRaises(ValueError):
                    Sensor(lector=lambda: crudo).leer()

    def test_descarta_la_primera_lectura_por_omision(self):
        lector = LectorSecuencia(
            [(32.0, 66.0), (27.0, 58.0), (27.0, 57.0), (27.0, 57.0)]
        )
        transporte = TransporteMemoria()
        sensor = Sensor(
            lector=lector,
            intervalo_segundos=0,
            reloj=RelojControlable(),
            transporte=transporte,
        )

        self.assertEqual(sensor.ejecutar(cantidad=2), 2)

        self.assertEqual(lector.llamadas, 3)
        self.assertEqual(
            [medicion["temperatura"] for medicion in transporte.mediciones],
            [27.0, 27.0],
        )
        self.assertEqual(
            [medicion["humedad"] for medicion in transporte.mediciones],
            [58.0, 57.0],
        )
        self.assertEqual(
            [medicion["medida_en"] for medicion in transporte.mediciones],
            ["2026-11-27T18:00:10Z", "2026-11-27T18:00:20Z"],
        )

    def test_permite_conservar_la_primera_lectura(self):
        lector = LectorSecuencia([(32.0, 66.0), (27.0, 58.0)])
        transporte = TransporteMemoria()
        sensor = Sensor(
            lector=lector,
            intervalo_segundos=0,
            reloj=RelojControlable(),
            transporte=transporte,
            descartar_primera=False,
        )

        sensor.ejecutar(cantidad=1)

        self.assertEqual(lector.llamadas, 1)
        self.assertEqual(transporte.mediciones[0]["temperatura"], 32.0)
        self.assertEqual(transporte.mediciones[0]["humedad"], 66.0)

    def test_primera_lectura_invalida_no_detiene_el_muestreo(self):
        lector = LectorSecuencia([(math.nan, 66.0), (27.0, 58.0)])
        transporte = TransporteMemoria()
        sensor = Sensor(
            lector=lector,
            intervalo_segundos=0,
            reloj=RelojControlable(),
            transporte=transporte,
        )

        self.assertEqual(sensor.ejecutar(cantidad=1), 1)

        self.assertEqual(lector.llamadas, 2)
        self.assertEqual(transporte.mediciones[0]["temperatura"], 27.0)
        self.assertEqual(transporte.mediciones[0]["humedad"], 58.0)

    def test_cantidad_cero_no_lee_ni_entrega(self):
        lector = mock.Mock()
        sensor = Sensor(lector=lector, transporte=TransporteMemoria())

        self.assertEqual(sensor.ejecutar(cantidad=0), 0)
        lector.assert_not_called()

    def test_ejecuta_cantidad_con_intervalo_y_entrega(self):
        transporte = TransporteMemoria()
        dormir = mock.Mock()
        sensor = Sensor(
            lector=LectorSecuencia([(26.5, 65.2)]),
            intervalo_segundos=7,
            reloj=RelojControlable(),
            transporte=transporte,
            dormir=dormir,
            descartar_primera=False,
        )

        self.assertEqual(sensor.ejecutar(cantidad=3), 3)
        self.assertEqual(len(transporte.mediciones), 3)
        self.assertEqual(dormir.call_args_list, [mock.call(7), mock.call(7)])

    def test_intervalo_cero_no_duerme(self):
        dormir = mock.Mock()
        sensor = Sensor(
            lector=LectorSecuencia([(26.5, 65.2)]),
            intervalo_segundos=0,
            transporte=TransporteMemoria(),
            dormir=dormir,
            descartar_primera=False,
        )

        self.assertEqual(sensor.ejecutar(cantidad=2), 2)
        dormir.assert_not_called()

    def test_rechaza_intervalo_y_cantidad_invalidos(self):
        with self.assertRaises(ValueError):
            Sensor(intervalo_segundos=-1)
        with self.assertRaises(ValueError):
            Sensor(intervalo_segundos=math.nan)

        sensor = Sensor(
            lector=LectorSecuencia([(26.5, 65.2)]),
            transporte=TransporteMemoria(),
        )
        for cantidad in (-1, 1.5, True):
            with self.subTest(cantidad=cantidad):
                with self.assertRaises(ValueError):
                    sensor.ejecutar(cantidad=cantidad)

    def test_salida_local_es_json_del_contrato_con_unidades(self):
        flujo = io.StringIO()
        sensor = Sensor(
            lector=LectorSecuencia([(26.5, 65.2)]),
            reloj=RelojControlable(),
            transporte=SalidaLocal(flujo),
            descartar_primera=False,
        )
        sensor.ejecutar(cantidad=1)

        datos = leer_json_lineas(flujo.getvalue())
        self.assertEqual(len(datos), 1)
        self.assertEqual(
            set(datos[0]),
            {"temperatura", "humedad", "unidades", "medida_en"},
        )
        self.assertEqual(
            datos[0]["unidades"],
            {"temperatura": "°C", "humedad": "%"},
        )
        self.assertIs(type(datos[0]["temperatura"]), float)
        self.assertIs(type(datos[0]["humedad"]), float)
        self.assertRegex(datos[0]["medida_en"], PATRON_UTC)
        self.assertNotIn("simulado", datos[0])

    def test_integracion_guarda_en_base_de_prueba(self):
        with tempfile.TemporaryDirectory() as temporal:
            ruta = Path(temporal) / "sensor-prueba.db"
            database.inicializar_db(ruta)
            sensor = Sensor(
                lector=LectorSecuencia([(26.5, 65.2)]),
                reloj=RelojControlable(),
                transporte=TransporteMemoria(),
            )

            medicion = sensor.leer()
            database.insertar_medicion(
                temperatura=medicion["temperatura"],
                humedad=medicion["humedad"],
                medida_en=medicion["medida_en"],
                db_path=ruta,
            )

            filas = database.consultar_mediciones(db_path=ruta)
            self.assertEqual(len(filas), 1)
            self.assertEqual(filas[0]["temperatura"], 26.5)
            self.assertEqual(filas[0]["humedad"], 65.2)


class CliTest(unittest.TestCase):
    def test_cli_descarta_la_primera_y_entrega_muestras_estables(self):
        lector = LectorSecuencia(
            [(32.0, 66.0), (27.0, 58.0), (27.0, 57.0), (27.0, 57.0)]
        )
        salida = io.StringIO()

        with mock.patch(
            "device.sensor.LectorGrovePi",
            return_value=lector,
        ) as constructor:
            with redirect_stdout(salida):
                codigo = main(
                    [
                        "--pin",
                        "4",
                        "--tipo",
                        "0",
                        "--cantidad",
                        "2",
                        "--intervalo",
                        "0",
                    ]
                )

        constructor.assert_called_once_with(4, 0)
        self.assertEqual(codigo, 0)
        self.assertEqual(lector.llamadas, 3)
        datos = leer_json_lineas(salida.getvalue())
        self.assertEqual(len(datos), 2)
        self.assertEqual(
            [(dato["temperatura"], dato["humedad"]) for dato in datos],
            [(27.0, 58.0), (27.0, 57.0)],
        )
        self.assertTrue(
            all(PATRON_UTC.match(dato["medida_en"]) for dato in datos)
        )
        unidades = {"temperatura": "°C", "humedad": "%"}
        self.assertTrue(
            all(dato["unidades"] == unidades for dato in datos)
        )
        self.assertTrue(all("simulado" not in dato for dato in datos))

    def test_cli_acepta_el_alias_modulo(self):
        lector = LectorSecuencia([(27.0, 58.0)])

        with mock.patch(
            "device.sensor.LectorGrovePi",
            return_value=lector,
        ) as constructor:
            with redirect_stdout(io.StringIO()):
                main(
                    [
                        "--pin",
                        "7",
                        "--modulo",
                        "1",
                        "--cantidad",
                        "1",
                        "--intervalo",
                        "0",
                        "--sin-descartar-primera",
                    ]
                )

        constructor.assert_called_once_with(7, 1)

    def test_cli_puede_conservar_la_primera_lectura(self):
        lector = LectorSecuencia([(32.0, 66.0), (27.0, 58.0)])
        salida = io.StringIO()

        with mock.patch("device.sensor.LectorGrovePi", return_value=lector):
            with redirect_stdout(salida):
                main(
                    [
                        "--cantidad",
                        "1",
                        "--intervalo",
                        "0",
                        "--sin-descartar-primera",
                    ]
                )

        datos = leer_json_lineas(salida.getvalue())
        self.assertEqual(lector.llamadas, 1)
        self.assertEqual(datos[0]["temperatura"], 32.0)
        self.assertEqual(datos[0]["humedad"], 66.0)

    def test_cli_informa_error_de_hardware_y_termina(self):
        class LectorFalla(object):
            def __init__(self, pin, modulo):
                self.pin = pin
                self.modulo = modulo

            def leer(self):
                raise RuntimeError("GrovePi no esta disponible")

        salida = io.StringIO()
        with mock.patch("device.sensor.LectorGrovePi", LectorFalla):
            with redirect_stderr(salida):
                codigo = main(["--cantidad", "1", "--intervalo", "0"])

        self.assertEqual(codigo, 1)
        self.assertIn("Error del sensor", salida.getvalue())

    def test_cli_rechaza_intervalo_negativo(self):
        salida = io.StringIO()
        with redirect_stderr(salida):
            with self.assertRaises(SystemExit) as contexto:
                main(["--intervalo", "-1"])

        self.assertEqual(contexto.exception.code, 2)
        self.assertIn("intervalo_segundos", salida.getvalue())

    def test_cli_rechaza_intervalo_de_entorno_invalido(self):
        salida = io.StringIO()
        with mock.patch.dict(
            os.environ,
            {"INTERVALO_SEGUNDOS": "no-numerico"},
            clear=False,
        ):
            with redirect_stderr(salida):
                with self.assertRaises(SystemExit) as contexto:
                    main(["--cantidad", "1"])

        self.assertEqual(contexto.exception.code, 2)
        self.assertIn("INTERVALO_SEGUNDOS", salida.getvalue())


if __name__ == "__main__":
    unittest.main()
