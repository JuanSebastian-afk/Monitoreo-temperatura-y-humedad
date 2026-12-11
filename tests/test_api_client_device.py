"""Pruebas del cliente HTTP del dispositivo (MDS-27 MDS-30)."""

import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import requests
from werkzeug.serving import make_server

from device import api_client
from device.simulator import Simulador
from server import database
from server.app import crear_app

MEDICION = {
    "temperatura": 26.5,
    "humedad": 65.2,
    "medida_en": "2026-11-27T18:00:00Z",
}


class RespuestaFalsa:
    def __init__(self, codigo, cuerpo=None, texto=""):
        self.status_code = codigo
        self._cuerpo = cuerpo
        self.text = texto

    def json(self):
        if self._cuerpo is None:
            raise ValueError("sin cuerpo JSON")
        return self._cuerpo


class SesionFalsa:
    """Transporte controlado: registra llamadas y simula respuestas/fallos."""

    def __init__(self, respuestas=None, errores=None):
        self.respuestas = list(respuestas or [])
        self.errores = list(errores or [])
        self.llamadas = []

    def post(self, url, **kwargs):
        self.llamadas.append((url, kwargs))
        if self.errores:
            raise self.errores.pop(0)
        return self.respuestas.pop(0)


class TransporteConResultados:
    """Transporte que conserva el resultado de cada envio del cliente."""

    def __init__(self, cliente):
        self.cliente = cliente
        self.resultados = []

    def enviar(self, medicion):
        self.resultados.append(self.cliente.enviar(medicion))


class ConfiguracionTest(unittest.TestCase):
    def test_url_y_timeout_desde_el_entorno(self):
        entorno = {
            "SERVER_URL": "http://192.168.1.50:5000/",
            "TIMEOUT_SEGUNDOS": "2.5",
        }
        with mock.patch.dict(os.environ, entorno):
            cliente = api_client.ClienteHTTP(sesion=SesionFalsa())

        self.assertEqual(cliente.url, "http://192.168.1.50:5000/mediciones")
        self.assertEqual(cliente.timeout, 2.5)

    def test_rechaza_timeout_invalido(self):
        with self.assertRaises(ValueError):
            api_client.ClienteHTTP(timeout=0, sesion=SesionFalsa())
        with self.assertRaises(ValueError):
            api_client.ClienteHTTP(timeout="no-numerico", sesion=SesionFalsa())


class EnvioTest(unittest.TestCase):
    def crear_cliente(self, respuestas=None, errores=None):
        sesion = SesionFalsa(respuestas=respuestas, errores=errores)
        cliente = api_client.ClienteHTTP(
            base_url="http://127.0.0.1:5000",
            timeout=3,
            sesion=sesion,
        )
        return cliente, sesion

    def test_201_confirma_y_el_cuerpo_lleva_solo_el_contrato(self):
        cliente, sesion = self.crear_cliente(
            respuestas=[RespuestaFalsa(201, {"id": 1})]
        )
        medicion = dict(MEDICION, simulado=True, unidades="C")

        resultado = cliente.enviar(medicion)

        self.assertTrue(resultado.aceptada)
        self.assertTrue(resultado)
        self.assertEqual(resultado.codigo_http, 201)
        self.assertIsNone(resultado.error)
        self.assertEqual(len(sesion.llamadas), 1)
        url, opciones = sesion.llamadas[0]
        self.assertEqual(url, "http://127.0.0.1:5000/mediciones")
        self.assertEqual(
            set(opciones["json"]), {"temperatura", "humedad", "medida_en"}
        )
        self.assertNotIn("simulado", opciones["json"])
        self.assertNotIn("unidades", opciones["json"])
        self.assertEqual(opciones["timeout"], 3)

    def test_400_informa_rechazo_sin_lanzar(self):
        cliente, _ = self.crear_cliente(
            respuestas=[
                RespuestaFalsa(400, {"error": "humedad debe estar entre 0 y 100"})
            ]
        )

        with self.assertLogs(api_client.registro, level="WARNING") as registro:
            resultado = cliente.enviar(MEDICION)

        self.assertFalse(resultado.aceptada)
        self.assertFalse(resultado)
        self.assertEqual(resultado.codigo_http, 400)
        self.assertIn("humedad", resultado.error)
        self.assertTrue(any("HTTP 400" in linea for linea in registro.output))

    def test_timeout_queda_registrado_y_el_siguiente_ciclo_continua(self):
        cliente, sesion = self.crear_cliente(
            errores=[requests.Timeout("timeout simulado")],
            respuestas=[RespuestaFalsa(201)],
        )

        with self.assertLogs(api_client.registro, level="WARNING") as registro:
            primero = cliente.enviar(MEDICION)
        segundo = cliente.enviar(MEDICION)

        self.assertFalse(primero.aceptada)
        self.assertIn("fallo de red o timeout", primero.error)
        self.assertTrue(segundo.aceptada)
        self.assertEqual(len(sesion.llamadas), 2)
        self.assertTrue(any("No se pudo enviar" in linea for linea in registro.output))

    def test_muestra_invalida_no_se_envia(self):
        cliente, sesion = self.crear_cliente()

        resultado = cliente.enviar(
            {"temperatura": 60, "humedad": 50, "medida_en": "2026-11-27T18:00:00Z"}
        )

        self.assertFalse(resultado.aceptada)
        self.assertIn("temperatura", resultado.error)
        self.assertEqual(sesion.llamadas, [])

    def test_recuperacion_ciclo_a_ciclo_desde_el_simulador(self):
        cliente, sesion = self.crear_cliente(
            errores=[requests.ConnectionError("servidor apagado")],
            respuestas=[RespuestaFalsa(201), RespuestaFalsa(201)],
        )
        transporte = TransporteConResultados(cliente)
        simulador = Simulador(
            semilla=7,
            intervalo_segundos=0,
            transporte=transporte,
        )

        simulador.ejecutar(cantidad=3)

        self.assertEqual(len(transporte.resultados), 3)
        self.assertEqual(
            [resultado.aceptada for resultado in transporte.resultados],
            [False, True, True],
        )
        self.assertEqual(len(sesion.llamadas), 3)


class ServidorRealTest(unittest.TestCase):
    def test_post_201_contra_flask_con_base_sqlite_temporal(self):
        with tempfile.TemporaryDirectory() as temporal:
            ruta = Path(temporal) / "mediciones-prueba.db"
            app = crear_app(ruta)
            servidor = make_server("127.0.0.1", 0, app, threaded=True)
            hilo = threading.Thread(target=servidor.serve_forever)
            hilo.daemon = True
            hilo.start()
            try:
                cliente = api_client.ClienteHTTP(
                    base_url="http://127.0.0.1:%d" % servidor.server_port,
                    timeout=5,
                )
                resultado = cliente.enviar(MEDICION)
            finally:
                servidor.shutdown()
                servidor.server_close()
                hilo.join(timeout=5)

            self.assertTrue(resultado.aceptada, resultado.error)
            self.assertEqual(resultado.codigo_http, 201)

            filas = database.consultar_mediciones(db_path=str(ruta))
            self.assertEqual(len(filas), 1)
            self.assertEqual(filas[0]["temperatura"], 26.5)
            self.assertEqual(filas[0]["humedad"], 65.2)
            self.assertEqual(filas[0]["medida_en"], "2026-11-27T18:00:00Z")
            self.assertTrue(filas[0]["recibida_en"])


if __name__ == "__main__":
    unittest.main()
