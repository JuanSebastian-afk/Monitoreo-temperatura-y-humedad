"""Pruebas funcionales de caja negra para MDS-13 (subtarea MDS-38)."""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError

from client import api_client
from device.simulator import Simulador
from server import database
from server.app import crear_app


class TransporteClienteFlask:
    """Transporte que publica muestras del simulador contra Flask test_client."""

    def __init__(self, cliente_flask) -> None:
        self._cliente = cliente_flask
        self.respuestas = []

    def enviar(self, medicion: dict[str, object]) -> None:
        respuesta = self._cliente.post("/mediciones", json=medicion)
        self.respuestas.append(respuesta)


class TestFuncionalCajaNegra(unittest.TestCase):
    """Suite de caja negra sobre API Flask, SQLite temporal, simulador y cliente."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "caja_negra.sqlite3"
        self.app = crear_app(db_path=self.db_path)
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _contar_filas(self) -> int:
        with closing(sqlite3.connect(self.db_path)) as conn:
            fila = conn.execute("SELECT COUNT(*) FROM mediciones").fetchone()
        return int(fila[0])

    def test_cn01_base_vacia_ultima_404_e_historial_vacio(self) -> None:
        resp_ultima = self.client.get("/mediciones/ultima")
        self.assertEqual(resp_ultima.status_code, 404)
        self.assertIn("error", resp_ultima.get_json())

        resp_hist = self.client.get("/mediciones")
        self.assertEqual(resp_hist.status_code, 200)
        self.assertEqual(resp_hist.get_json(), [])

    def test_cn02_post_valido_retorna_201_y_normaliza_utc(self) -> None:
        entrada = {
            "temperatura": 24.5,
            "humedad": 62.0,
            "medida_en": "2026-12-11T10:00:00-05:00",
        }
        resp = self.client.post("/mediciones", json=entrada)
        self.assertEqual(resp.status_code, 201)
        cuerpo = resp.get_json()
        self.assertEqual(cuerpo["id"], 1)
        self.assertEqual(cuerpo["temperatura"], 24.5)
        self.assertEqual(cuerpo["humedad"], 62.0)
        self.assertEqual(cuerpo["medida_en"], "2026-12-11T15:00:00Z")
        self.assertTrue(cuerpo["recibida_en"].endswith("Z"))
        self.assertEqual(self._contar_filas(), 1)

        resp_ultima = self.client.get("/mediciones/ultima")
        self.assertEqual(resp_ultima.status_code, 200)
        self.assertEqual(resp_ultima.get_json()["id"], 1)

    def test_cn03_limites_humedad_validos_e_invalidos(self) -> None:
        validos = [0, 0.01, 99.99, 100]
        for idx, hum in enumerate(validos, start=1):
            resp = self.client.post(
                "/mediciones",
                json={
                    "temperatura": 22.0,
                    "humedad": hum,
                    "medida_en": f"2026-12-11T15:0{idx}:00Z",
                },
            )
            self.assertEqual(resp.status_code, 201, f"Fallo en humedad valida {hum}")

        self.assertEqual(self._contar_filas(), len(validos))

        invalidos = [-0.01, -1, 100.01, 150]
        for hum in invalidos:
            resp = self.client.post(
                "/mediciones",
                json={
                    "temperatura": 22.0,
                    "humedad": hum,
                    "medida_en": "2026-12-11T15:10:00Z",
                },
            )
            self.assertEqual(resp.status_code, 400, f"Debio rechazar humedad {hum}")

        self.assertEqual(self._contar_filas(), len(validos))

    def test_cn04_limites_temperatura_validos_e_invalidos(self) -> None:
        for idx, temp in enumerate([0.0, 50.0], start=1):
            resp = self.client.post(
                "/mediciones",
                json={
                    "temperatura": temp,
                    "humedad": 50.0,
                    "medida_en": f"2026-12-11T16:0{idx}:00Z",
                },
            )
            self.assertEqual(resp.status_code, 201)

        for temp in [-0.1, 50.1]:
            resp = self.client.post(
                "/mediciones",
                json={
                    "temperatura": temp,
                    "humedad": 50.0,
                    "medida_en": "2026-12-11T16:10:00Z",
                },
            )
            self.assertEqual(resp.status_code, 400)

        self.assertEqual(self._contar_filas(), 2)

    def test_cn05_muestra_nula_y_clases_invalidas_no_insertan(self) -> None:
        casos_invalidos = [
            None,
            {},
            {"temperatura": None, "humedad": 50, "medida_en": "2026-12-11T17:00:00Z"},
            {"temperatura": 25, "humedad": None, "medida_en": "2026-12-11T17:00:00Z"},
            {"temperatura": 25, "humedad": 50, "medida_en": None},
            {"temperatura": True, "humedad": 50, "medida_en": "2026-12-11T17:00:00Z"},
            {"temperatura": "25", "humedad": 50, "medida_en": "2026-12-11T17:00:00Z"},
            {"temperatura": 25, "humedad": 50, "medida_en": "2026-12-11T17:00:00"},
            {"temperatura": 25, "humedad": 50, "medida_en": "no-es-fecha"},
        ]
        for payload in casos_invalidos:
            resp = self.client.post("/mediciones", json=payload)
            self.assertEqual(resp.status_code, 400)

        resp_nan = self.client.post(
            "/mediciones",
            data='{"temperatura": NaN, "humedad": 50, "medida_en": "2026-12-11T17:00:00Z"}',
            content_type="application/json",
        )
        self.assertEqual(resp_nan.status_code, 400)
        self.assertEqual(self._contar_filas(), 0)

    def test_cn06_historial_ordenado_y_filtros_temporales(self) -> None:
        muestras = [
            {"temperatura": 21.0, "humedad": 55.0, "medida_en": "2026-12-10T23:30:00-05:00"},
            {"temperatura": 23.0, "humedad": 60.0, "medida_en": "2026-12-11T08:00:00-05:00"},
            {"temperatura": 22.0, "humedad": 58.0, "medida_en": "2026-12-11T08:00:00-05:00"},
        ]
        for m in muestras:
            self.assertEqual(self.client.post("/mediciones", json=m).status_code, 201)

        hist = self.client.get("/mediciones").get_json()
        self.assertEqual([fila["id"] for fila in hist], [1, 2, 3])

        ultima = self.client.get("/mediciones/ultima").get_json()
        self.assertEqual(ultima["id"], 3)

        filtrado = self.client.get("/mediciones?desde=2026-12-11&hasta=2026-12-11").get_json()
        self.assertEqual([fila["id"] for fila in filtrado], [2, 3])

        invertido = self.client.get("/mediciones?desde=2026-12-12&hasta=2026-12-11")
        self.assertEqual(invertido.status_code, 400)

    def test_cn07_persistencia_tras_recrear_app(self) -> None:
        resp = self.client.post(
            "/mediciones",
            json={
                "temperatura": 25.4,
                "humedad": 68.1,
                "medida_en": "2026-12-11T18:00:00Z",
            },
        )
        self.assertEqual(resp.status_code, 201)
        id_original = resp.get_json()["id"]

        app_reiniciada = crear_app(db_path=self.db_path)
        cliente_reiniciado = app_reiniciada.test_client()

        resp_ultima = cliente_reiniciado.get("/mediciones/ultima")
        self.assertEqual(resp_ultima.status_code, 200)
        self.assertEqual(resp_ultima.get_json()["id"], id_original)
        self.assertEqual(resp_ultima.get_json()["temperatura"], 25.4)

    def test_cn08_fallo_almacenamiento_500_y_recuperacion(self) -> None:
        with patch.object(
            database,
            "insertar_medicion",
            side_effect=sqlite3.OperationalError("database is locked"),
        ):
            resp_fallo = self.client.post(
                "/mediciones",
                json={
                    "temperatura": 24.0,
                    "humedad": 60.0,
                    "medida_en": "2026-12-11T18:30:00Z",
                },
            )
            self.assertEqual(resp_fallo.status_code, 500)
            self.assertIn("error", resp_fallo.get_json())

        self.assertEqual(self._contar_filas(), 0)

        resp_ok = self.client.post(
            "/mediciones",
            json={
                "temperatura": 24.0,
                "humedad": 60.0,
                "medida_en": "2026-12-11T18:31:00Z",
            },
        )
        self.assertEqual(resp_ok.status_code, 201)
        self.assertEqual(self._contar_filas(), 1)

    def test_cn09_flujo_con_simulador_reproducible(self) -> None:
        instantes = iter(
            [
                datetime(2026, 12, 11, 19, 0, 0, tzinfo=timezone.utc),
                datetime(2026, 12, 11, 19, 0, 10, tzinfo=timezone.utc),
            ]
        )
        transporte = TransporteClienteFlask(self.client)
        simulador = Simulador(
            semilla=7,
            intervalo_segundos=0,
            reloj=lambda: next(instantes),
            transporte=transporte,
        )
        enviadas = simulador.ejecutar(cantidad=2)
        self.assertEqual(enviadas, 2)
        self.assertTrue(all(r.status_code == 201 for r in transporte.respuestas))
        self.assertEqual(self._contar_filas(), 2)

    def test_cn10_sensor_desconectado_y_servidor_caido(self) -> None:
        self.client.post(
            "/mediciones",
            json={
                "temperatura": 23.5,
                "humedad": 61.0,
                "medida_en": "2026-12-11T19:10:00Z",
            },
        )
        resp_sensor = self.client.post("/mediciones", json={"temperatura": None, "humedad": None})
        self.assertEqual(resp_sensor.status_code, 400)
        self.assertEqual(self._contar_filas(), 1)

        with patch("urllib.request.urlopen", side_effect=URLError("Connection refused")):
            with self.assertRaises(Exception):
                api_client.consultar_mediciones(base_url="http://127.0.0.1:59999")


if __name__ == "__main__":
    unittest.main(verbosity=2)
