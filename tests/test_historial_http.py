"""Verifica GET /mediciones desde un cliente HTTP externo real."""

import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from werkzeug.serving import make_server

from server.app import crear_app


class ClienteHTTPHistorialTest(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.ruta = Path(temporal.name) / "mediciones.db"
        self.servidor = make_server("127.0.0.1", 0, crear_app(self.ruta))
        self.hilo = threading.Thread(target=self.servidor.serve_forever, daemon=True)
        self.hilo.start()
        self.addCleanup(self._detener)
        self.base = f"http://127.0.0.1:{self.servidor.server_port}"

    def _detener(self):
        self.servidor.shutdown()
        self.hilo.join(timeout=5)

    def _post(self, datos):
        peticion = urllib.request.Request(
            self.base + "/mediciones",
            data=json.dumps(datos).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(peticion, timeout=5) as respuesta:
            return respuesta.status, json.loads(respuesta.read().decode())

    def _get(self):
        with urllib.request.urlopen(self.base + "/mediciones", timeout=5) as respuesta:
            return respuesta.status, json.loads(respuesta.read().decode())

    def test_cliente_externo_verifica_hora_unidades_y_orden(self):
        lecturas = [
            (26.5, 65.2, "2026-11-27T18:00:10Z"),
            (25.0, 60.0, "2026-11-27T13:00:00-05:00"),
            (27.0, 70.0, "2026-11-27T18:00:10Z"),
        ]
        for temperatura, humedad, medida_en in lecturas:
            estado, _ = self._post(
                {
                    "temperatura": temperatura,
                    "humedad": humedad,
                    "medida_en": medida_en,
                }
            )
            self.assertEqual(estado, 201)

        estado, filas = self._get()

        self.assertEqual(estado, 200)
        self.assertEqual(len(filas), 3)
        self.assertEqual(
            [fila["medida_en"] for fila in filas],
            [
                "2026-11-27T18:00:00Z",
                "2026-11-27T18:00:10Z",
                "2026-11-27T18:00:10Z",
            ],
        )
        self.assertEqual([fila["id"] for fila in filas], [2, 1, 3])
        self.assertEqual([fila["temperatura"] for fila in filas], [25.0, 26.5, 27.0])
        self.assertEqual([fila["humedad"] for fila in filas], [60.0, 65.2, 70.0])
        for fila in filas:
            self.assertIsInstance(fila["temperatura"], float)
            self.assertIsInstance(fila["humedad"], float)
            self.assertTrue(fila["medida_en"].endswith("Z"))
            self.assertTrue(fila["recibida_en"].endswith("Z"))

    def test_cliente_externo_base_vacia_devuelve_lista_vacia(self):
        estado, filas = self._get()

        self.assertEqual(estado, 200)
        self.assertEqual(filas, [])


if __name__ == "__main__":
    unittest.main()
