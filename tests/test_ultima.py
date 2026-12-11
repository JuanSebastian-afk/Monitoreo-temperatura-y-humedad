"""Pruebas de GET /mediciones/ultima con el cliente de Flask."""

import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from server import database
from server.app import crear_app


class UltimaMedicionTest(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.ruta = Path(temporal.name) / "mediciones.db"
        self.client = crear_app(self.ruta).test_client()

    def crear(self, temperatura, humedad, medida_en):
        respuesta = self.client.post(
            "/mediciones",
            json={
                "temperatura": temperatura,
                "humedad": humedad,
                "medida_en": medida_en,
            },
        )
        self.assertEqual(respuesta.status_code, 201)
        return respuesta.get_json()

    def contar(self):
        with database.conexion_db(self.ruta) as conexion:
            return conexion.execute("SELECT COUNT(*) FROM mediciones").fetchone()[0]

    def test_sin_registros_responde_404(self):
        respuesta = self.client.get("/mediciones/ultima")

        self.assertEqual(respuesta.status_code, 404)
        self.assertEqual(
            respuesta.get_json(), {"error": "no hay mediciones registradas"}
        )

    def test_devuelve_la_mas_reciente_por_medida_en(self):
        self.crear(25.0, 60.0, "2026-11-27T18:00:00Z")
        reciente = self.crear(27.0, 70.0, "2026-11-27T18:00:10Z")
        self.crear(26.0, 65.0, "2026-11-27T17:59:59Z")

        respuesta = self.client.get("/mediciones/ultima")

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.get_json()["id"], reciente["id"])
        self.assertEqual(respuesta.get_json()["temperatura"], 27.0)

    def test_desempata_por_id_mayor(self):
        self.crear(26.5, 65.2, "2026-11-27T18:00:10Z")
        ultima = self.crear(28.0, 75.0, "2026-11-27T18:00:10Z")

        respuesta = self.client.get("/mediciones/ultima")

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.get_json()["id"], ultima["id"])
        self.assertEqual(respuesta.get_json()["temperatura"], 28.0)

    def test_conserva_unidades_y_normaliza_la_hora(self):
        self.crear(26.5, 65.2, "2026-11-27T13:00:00-05:00")

        fila = self.client.get("/mediciones/ultima").get_json()

        self.assertEqual(
            set(fila), {"id", "temperatura", "humedad", "medida_en", "recibida_en"}
        )
        self.assertEqual(fila["temperatura"], 26.5)
        self.assertEqual(fila["humedad"], 65.2)
        self.assertEqual(fila["medida_en"], "2026-11-27T18:00:00Z")
        self.assertTrue(fila["recibida_en"].endswith("Z"))

    def test_no_inserta_ni_modifica_filas(self):
        self.crear(26.5, 65.2, "2026-11-27T18:00:00Z")
        self.crear(27.0, 70.0, "2026-11-27T18:00:10Z")

        self.client.get("/mediciones/ultima")
        self.client.get("/mediciones/ultima")

        self.assertEqual(self.contar(), 2)

    def test_error_de_consulta_responde_500_controlado(self):
        with mock.patch.object(
            database,
            "consultar_ultima",
            side_effect=sqlite3.OperationalError("disk I/O error"),
        ):
            respuesta = self.client.get("/mediciones/ultima")

        self.assertEqual(respuesta.status_code, 500)
        self.assertEqual(
            respuesta.get_json(), {"error": "no se pudo consultar la ultima medicion"}
        )

    def test_historial_sigue_disponible(self):
        self.crear(26.5, 65.2, "2026-11-27T18:00:00Z")

        respuesta = self.client.get("/mediciones")

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(len(respuesta.get_json()), 1)


if __name__ == "__main__":
    unittest.main()
