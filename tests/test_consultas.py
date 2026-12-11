"""Pruebas de las consultas SQLite y del uso del indice temporal."""

import sqlite3
import tempfile
import unittest
from pathlib import Path

from server import database


class ConsultasSQLiteTest(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.ruta = Path(temporal.name) / "mediciones.db"
        database.inicializar_db(self.ruta)

    def insertar(
        self,
        temperatura: float,
        humedad: float,
        medida_en: str,
        recibida_en: str = "2026-11-27T18:00:01Z",
    ) -> int:
        with database.conexion_db(self.ruta) as conexion, conexion:
            cursor = conexion.execute(
                "INSERT INTO mediciones "
                "(temperatura, humedad, medida_en, recibida_en) "
                "VALUES (?, ?, ?, ?)",
                (temperatura, humedad, medida_en, recibida_en),
            )
            return int(cursor.lastrowid)

    def plan(self, sql: str, parametros: tuple[object, ...] = ()) -> list[str]:
        with database.conexion_db(self.ruta) as conexion:
            filas = conexion.execute(
                "EXPLAIN QUERY PLAN " + sql, parametros
            ).fetchall()
        return [fila["detail"] for fila in filas]

    def contar_indices_temporales(self) -> int:
        with database.conexion_db(self.ruta) as conexion:
            return int(
                conexion.execute(
                    "SELECT COUNT(*) FROM sqlite_master "
                    "WHERE type = 'index' AND name = ?",
                    ("idx_mediciones_fecha",),
                ).fetchone()[0]
            )

    def test_inicializar_conserva_filas_y_no_duplica_el_indice(self):
        self.insertar(26.5, 65.2, "2026-11-27T18:00:00Z")
        self.insertar(27.0, 70.0, "2026-11-27T18:00:10Z")

        database.inicializar_db(self.ruta)
        database.inicializar_db(self.ruta)

        with database.conexion_db(self.ruta) as conexion:
            total = conexion.execute(
                "SELECT COUNT(*) FROM mediciones"
            ).fetchone()[0]

        self.assertEqual(total, 2)
        self.assertEqual(self.contar_indices_temporales(), 1)

    def test_historial_ordena_por_medida_en_y_desempata_por_id(self):
        primero = self.insertar(26.5, 65.2, "2026-11-27T18:00:10Z")
        segundo = self.insertar(25.0, 60.0, "2026-11-27T18:00:00Z")
        tercero = self.insertar(27.0, 70.0, "2026-11-27T18:00:10Z")

        filas = database.consultar_mediciones(db_path=self.ruta)

        self.assertEqual(
            [fila["medida_en"] for fila in filas],
            [
                "2026-11-27T18:00:00Z",
                "2026-11-27T18:00:10Z",
                "2026-11-27T18:00:10Z",
            ],
        )
        self.assertEqual([fila["id"] for fila in filas], [segundo, primero, tercero])

    def test_historial_respeta_el_limite_indicado(self):
        self.insertar(26.5, 65.2, "2026-11-27T18:00:00Z")
        self.insertar(27.0, 70.0, "2026-11-27T18:00:10Z")

        filas = database.consultar_mediciones(limite=1, db_path=self.ruta)

        self.assertEqual(len(filas), 1)
        self.assertEqual(filas[0]["medida_en"], "2026-11-27T18:00:00Z")

    def test_historial_rechaza_limite_invalido(self):
        for limite in (0, -1, True, 1.5, "2"):
            with self.subTest(limite=limite):
                with self.assertRaises(ValueError):
                    database.consultar_mediciones(limite=limite, db_path=self.ruta)

    def test_ultima_medicion_desempata_por_id(self):
        self.insertar(26.5, 65.2, "2026-11-27T18:00:00Z")
        self.insertar(27.0, 70.0, "2026-11-27T18:00:10Z")
        ultima_id = self.insertar(28.0, 75.0, "2026-11-27T18:00:10Z")

        ultima = database.consultar_ultima(db_path=self.ruta)

        self.assertIsNotNone(ultima)
        self.assertEqual(ultima["id"], ultima_id)
        self.assertEqual(ultima["temperatura"], 28.0)

    def test_ultima_medicion_sin_registros_devuelve_none(self):
        self.assertIsNone(database.consultar_ultima(db_path=self.ruta))

    def test_consulta_usa_el_indice_temporal_sin_ordenar_en_temporal(self):
        planes = {
            "historial": self.plan(database.SQL_HISTORICO),
            "historial con limite": self.plan(
                database.SQL_HISTORICO + " LIMIT ?", (2,)
            ),
            "ultima": self.plan(database.SQL_ULTIMA, (1,)),
        }

        for nombre, plan in planes.items():
            with self.subTest(consulta=nombre):
                detalle = " ".join(plan)
                self.assertIn("USING INDEX idx_mediciones_fecha", detalle)
                self.assertNotIn("TEMP B-TREE", detalle)

    def test_esquema_rechaza_humedad_invalida_sin_dejar_filas(self):
        with database.conexion_db(self.ruta) as conexion:
            with self.assertRaises(sqlite3.IntegrityError):
                with conexion:
                    conexion.execute(
                        "INSERT INTO mediciones "
                        "(temperatura, humedad, medida_en, recibida_en) "
                        "VALUES (?, ?, ?, ?)",
                        (25.0, 100.1, "2026-11-27T18:00:00Z", "2026-11-27T18:00:01Z"),
                    )

            total = conexion.execute(
                "SELECT COUNT(*) FROM mediciones"
            ).fetchone()[0]

        self.assertEqual(total, 0)


if __name__ == "__main__":
    unittest.main()
