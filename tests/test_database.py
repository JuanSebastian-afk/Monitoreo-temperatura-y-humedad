"""Pruebas de la persistencia SQLite con bases temporales."""

import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from server import database


class PersistenciaSQLiteTest(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.ruta = Path(temporal.name) / "mediciones.db"
        database.inicializar_db(self.ruta)

    def test_inicializar_db_es_idempotente(self):
        database.inicializar_db(self.ruta)
        database.inicializar_db(self.ruta)

        with database.conexion_db(self.ruta) as conexion:
            tabla = conexion.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type = 'table' AND name = 'mediciones'"
            ).fetchone()
            indice = conexion.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type = 'index' AND name = 'idx_mediciones_fecha'"
            ).fetchone()

        self.assertIsNotNone(tabla)
        self.assertIsNotNone(indice)

    def test_insertar_devuelve_id_y_normaliza_fechas_utc(self):
        medicion_id = database.insertar_medicion(
            26.5,
            65.2,
            "2026-11-27T13:00:00-05:00",
            db_path=self.ruta,
        )

        with database.conexion_db(self.ruta) as conexion:
            fila = conexion.execute(
                "SELECT * FROM mediciones WHERE id = ?", (medicion_id,)
            ).fetchone()

        self.assertEqual(medicion_id, 1)
        self.assertEqual(fila["temperatura"], 26.5)
        self.assertEqual(fila["humedad"], 65.2)
        self.assertEqual(fila["medida_en"], "2026-11-27T18:00:00Z")
        self.assertTrue(fila["recibida_en"].endswith("Z"))

    def test_reabrir_la_base_conserva_las_filas(self):
        database.insertar_medicion(
            26.5, 65.2, "2026-11-27T18:00:00Z", db_path=self.ruta
        )
        database.insertar_medicion(
            27.0, 70.0, "2026-11-27T18:00:10Z", db_path=self.ruta
        )

        with database.conexion_db(self.ruta) as conexion:
            filas = conexion.execute(
                "SELECT * FROM mediciones ORDER BY id"
            ).fetchall()

        self.assertEqual(len(filas), 2)
        self.assertEqual([fila["id"] for fila in filas], [1, 2])
        self.assertEqual(filas[1]["temperatura"], 27.0)

    def test_rechaza_campos_obligatorios(self):
        casos = [
            {
                "temperatura": None,
                "humedad": 50.0,
                "medida_en": "2026-11-27T18:00:00Z",
            },
            {
                "temperatura": 25.0,
                "humedad": None,
                "medida_en": "2026-11-27T18:00:00Z",
            },
            {
                "temperatura": 25.0,
                "humedad": 50.0,
                "medida_en": None,
            },
            {
                "temperatura": 25.0,
                "humedad": 50.0,
                "medida_en": "2026-11-27T18:00:00",
            },
        ]

        for caso in casos:
            with self.subTest(caso=caso):
                with self.assertRaises(ValueError):
                    database.insertar_medicion(**caso, db_path=self.ruta)

    def test_rechaza_humedad_invalida(self):
        valores = [-0.1, 100.1, float("nan"), float("inf"), "65"]

        for valor in valores:
            with self.subTest(humedad=valor):
                with self.assertRaises(ValueError):
                    database.insertar_medicion(
                        25.0,
                        valor,
                        "2026-11-27T18:00:00Z",
                        db_path=self.ruta,
                    )

    def test_esquema_rechaza_nulos_y_humedad_invalida_sin_dejar_filas(self):
        insertar = (
            "INSERT INTO mediciones "
            "(temperatura, humedad, medida_en, recibida_en) "
            "VALUES (?, ?, ?, ?)"
        )

        with database.conexion_db(self.ruta) as conexion:
            with self.assertRaises(sqlite3.IntegrityError):
                with conexion:
                    conexion.execute(
                        insertar,
                        (
                            25.0,
                            None,
                            "2026-11-27T18:00:00Z",
                            "2026-11-27T18:00:01Z",
                        ),
                    )

            with self.assertRaises(sqlite3.IntegrityError):
                with conexion:
                    conexion.execute(
                        insertar,
                        (
                            25.0,
                            100.1,
                            "2026-11-27T18:00:00Z",
                            "2026-11-27T18:00:01Z",
                        ),
                    )

            total = conexion.execute(
                "SELECT COUNT(*) FROM mediciones"
            ).fetchone()[0]

        self.assertEqual(total, 0)

    def test_ruta_configurable_por_argumento_y_por_entorno(self):
        ruta_argumento = Path(self.ruta.parent) / "otra" / "mediciones.db"
        self.assertEqual(database.inicializar_db(ruta_argumento), ruta_argumento)
        self.assertTrue(ruta_argumento.exists())

        ruta_entorno = Path(self.ruta.parent) / "entorno" / "mediciones.db"
        with mock.patch.dict(
            os.environ, {database.VARIABLE_DB_PATH: str(ruta_entorno)}
        ):
            self.assertEqual(database.ruta_db(), ruta_entorno)


if __name__ == "__main__":
    unittest.main()
