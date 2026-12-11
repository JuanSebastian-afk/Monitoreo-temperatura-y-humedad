"""Pruebas de POST /mediciones con bases SQLite temporales."""

import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from server import database
from server.app import crear_app

VALIDO = {
    "temperatura": 26.5,
    "humedad": 65.2,
    "medida_en": "2026-11-27T13:00:00-05:00",
}


class PostMedicionesTest(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.ruta = Path(temporal.name) / "mediciones.db"
        self.client = crear_app(self.ruta).test_client()

    def post(self, payload):
        return self.client.post("/mediciones", json=payload)

    def contar(self):
        with database.conexion_db(self.ruta) as conexion:
            return conexion.execute("SELECT COUNT(*) FROM mediciones").fetchone()[0]

    def test_post_valido_guarda_y_responde_201(self):
        respuesta = self.post(VALIDO)

        self.assertEqual(respuesta.status_code, 201)
        datos = respuesta.get_json()
        self.assertEqual(datos["id"], 1)
        self.assertEqual(datos["temperatura"], 26.5)
        self.assertEqual(datos["humedad"], 65.2)
        self.assertEqual(datos["medida_en"], "2026-11-27T18:00:00Z")
        self.assertTrue(datos["recibida_en"].endswith("Z"))

        with database.conexion_db(self.ruta) as conexion:
            fila = conexion.execute(
                "SELECT * FROM mediciones WHERE id = ?", (datos["id"],)
            ).fetchone()
        self.assertIsNotNone(fila)
        self.assertEqual(fila["temperatura"], datos["temperatura"])
        self.assertEqual(fila["humedad"], datos["humedad"])
        self.assertEqual(fila["medida_en"], datos["medida_en"])
        self.assertEqual(fila["recibida_en"], datos["recibida_en"])

    def test_json_malformado_responde_400_sin_insertar(self):
        respuesta = self.client.post(
            "/mediciones",
            data='{"temperatura": 26.5,',
            content_type="application/json",
        )

        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("error", respuesta.get_json())
        self.assertEqual(self.contar(), 0)

    def test_cuerpo_no_objeto_responde_400_sin_insertar(self):
        respuesta = self.post([VALIDO])

        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(self.contar(), 0)

    def test_campos_obligatorios_y_tipos_invalidos(self):
        casos = [
            {},
            {"humedad": 50.0, "medida_en": "2026-11-27T18:00:00Z"},
            {"temperatura": "26.5", "humedad": 50.0, "medida_en": "2026-11-27T18:00:00Z"},
            {"temperatura": True, "humedad": 50.0, "medida_en": "2026-11-27T18:00:00Z"},
            {"temperatura": 25.0, "humedad": "50", "medida_en": "2026-11-27T18:00:00Z"},
            {"temperatura": 25.0, "humedad": 50.0, "medida_en": 123},
        ]

        for caso in casos:
            with self.subTest(caso=caso):
                self.assertEqual(self.post(caso).status_code, 400)

        self.assertEqual(self.contar(), 0)

    def test_rango_invalido_responde_400_sin_insertar(self):
        casos = [
            {**VALIDO, "temperatura": -0.1},
            {**VALIDO, "temperatura": 50.1},
            {**VALIDO, "humedad": -0.1},
            {**VALIDO, "humedad": 100.1},
        ]

        for caso in casos:
            with self.subTest(caso=caso):
                self.assertEqual(self.post(caso).status_code, 400)

        self.assertEqual(self.contar(), 0)

    def test_limites_de_temperatura_y_humedad_se_aceptan(self):
        limites = [
            {**VALIDO, "temperatura": 0.0, "humedad": 0.0},
            {**VALIDO, "temperatura": 50.0, "humedad": 100.0},
        ]

        for caso in limites:
            with self.subTest(caso=caso):
                self.assertEqual(self.post(caso).status_code, 201)

        self.assertEqual(self.contar(), 2)

    def test_numeros_no_finitos_responde_400_sin_insertar(self):
        cuerpos = [
            '{"temperatura": NaN, "humedad": 50.0, "medida_en": "2026-11-27T18:00:00Z"}',
            '{"temperatura": Infinity, "humedad": 50.0, "medida_en": "2026-11-27T18:00:00Z"}',
            '{"temperatura": 25.0, "humedad": -Infinity, "medida_en": "2026-11-27T18:00:00Z"}',
        ]

        for cuerpo in cuerpos:
            with self.subTest(cuerpo=cuerpo):
                respuesta = self.client.post(
                    "/mediciones", data=cuerpo, content_type="application/json"
                )
                self.assertEqual(respuesta.status_code, 400)

        self.assertEqual(self.contar(), 0)

    def test_medida_en_invalida_responde_400_sin_insertar(self):
        casos = [
            "2026-11-27T18:00:00",
            "no es una fecha",
            "",
            "2026-13-01T00:00:00Z",
        ]

        for valor in casos:
            with self.subTest(medida_en=valor):
                self.assertEqual(
                    self.post({**VALIDO, "medida_en": valor}).status_code, 400
                )

        self.assertEqual(self.contar(), 0)

    def test_fallo_de_escritura_responde_500_controlado(self):
        with mock.patch.object(
            database,
            "insertar_medicion",
            side_effect=sqlite3.OperationalError("disk I/O error"),
        ):
            respuesta = self.post(VALIDO)

        self.assertEqual(respuesta.status_code, 500)
        self.assertEqual(
            respuesta.get_json(), {"error": "no se pudo guardar la medicion"}
        )
        self.assertEqual(self.contar(), 0)

    def test_persistencia_tras_recrear_app_con_mismo_archivo(self):
        primera = self.post(VALIDO)
        self.assertEqual(primera.status_code, 201)
        self.assertEqual(primera.get_json()["id"], 1)

        segundo_client = crear_app(self.ruta).test_client()
        segunda = segundo_client.post(
            "/mediciones",
            json={
                "temperatura": 27.0,
                "humedad": 70.0,
                "medida_en": "2026-11-27T18:00:10Z",
            },
        )

        self.assertEqual(segunda.status_code, 201)
        self.assertEqual(segunda.get_json()["id"], 2)
        self.assertEqual(self.contar(), 2)


if __name__ == "__main__":
    unittest.main()
