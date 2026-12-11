"""Pruebas de GET /mediciones con el cliente de Flask."""

import tempfile
import unittest
from pathlib import Path

from server import database
from server.app import crear_app


class HistorialTest(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.ruta = Path(temporal.name) / "mediciones.db"
        self.app = crear_app(self.ruta)
        self.client = self.app.test_client()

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

    def test_historial_vacio_devuelve_lista_vacia(self):
        respuesta = self.client.get("/mediciones")

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.get_json(), [])

    def test_historial_ordena_por_medida_en_y_desempata_por_id(self):
        primero = self.crear(26.5, 65.2, "2026-11-27T18:00:10Z")
        segundo = self.crear(25.0, 60.0, "2026-11-27T18:00:00Z")
        tercero = self.crear(27.0, 70.0, "2026-11-27T18:00:10Z")

        respuesta = self.client.get("/mediciones")

        self.assertEqual(respuesta.status_code, 200)
        filas = respuesta.get_json()
        self.assertEqual([fila["id"] for fila in filas], [segundo["id"], primero["id"], tercero["id"]])
        self.assertEqual(
            [fila["medida_en"] for fila in filas],
            [
                "2026-11-27T18:00:00Z",
                "2026-11-27T18:00:10Z",
                "2026-11-27T18:00:10Z",
            ],
        )

    def test_historial_conserva_unidades_y_normaliza_la_hora(self):
        self.crear(26.5, 65.2, "2026-11-27T13:00:00-05:00")

        fila = self.client.get("/mediciones").get_json()[0]

        self.assertEqual(
            set(fila), {"id", "temperatura", "humedad", "medida_en", "recibida_en"}
        )
        self.assertEqual(fila["temperatura"], 26.5)
        self.assertEqual(fila["humedad"], 65.2)
        self.assertEqual(fila["medida_en"], "2026-11-27T18:00:00Z")
        self.assertTrue(fila["recibida_en"].endswith("Z"))

    def test_get_no_inserta_ni_modifica_filas(self):
        self.crear(26.5, 65.2, "2026-11-27T18:00:00Z")
        self.crear(27.0, 70.0, "2026-11-27T18:00:10Z")

        self.client.get("/mediciones")
        self.client.get("/mediciones")

        self.assertEqual(self.contar(), 2)


if __name__ == "__main__":
    unittest.main()
