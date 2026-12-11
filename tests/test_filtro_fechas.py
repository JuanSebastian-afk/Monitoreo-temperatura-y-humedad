"""Pruebas de GET /mediciones filtrado por días de America/Bogota."""

import tempfile
import unittest
from pathlib import Path

from server import database
from server.app import crear_app


class FiltroFechasTest(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.ruta = Path(temporal.name) / "mediciones.db"
        self.app = crear_app(self.ruta)
        self.client = self.app.test_client()

        self.ids = {
            "antes": self.crear("2026-11-27T04:59:59Z"),
            "inicio_27": self.crear("2026-11-27T05:00:00Z"),
            "fin_27": self.crear("2026-11-28T04:59:59Z"),
            "inicio_28": self.crear("2026-11-28T05:00:00Z"),
            "fin_28": self.crear("2026-11-29T04:59:59Z"),
            "despues": self.crear("2026-11-29T05:00:00Z"),
        }

    def crear(self, medida_en):
        respuesta = self.client.post(
            "/mediciones",
            json={
                "temperatura": 26.5,
                "humedad": 65.2,
                "medida_en": medida_en,
            },
        )
        self.assertEqual(respuesta.status_code, 201)
        return respuesta.get_json()["id"]

    def consultar(self, **parametros):
        return self.client.get("/mediciones", query_string=parametros)

    def ids_de(self, respuesta):
        return [fila["id"] for fila in respuesta.get_json()]

    def contar(self):
        with database.conexion_db(self.ruta) as conexion:
            return conexion.execute("SELECT COUNT(*) FROM mediciones").fetchone()[0]

    def test_sin_filtro_devuelve_todo_en_orden(self):
        respuesta = self.consultar()

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            self.ids_de(respuesta),
            [
                self.ids["antes"],
                self.ids["inicio_27"],
                self.ids["fin_27"],
                self.ids["inicio_28"],
                self.ids["fin_28"],
                self.ids["despues"],
            ],
        )

    def test_rango_completo_incluye_ambos_bordes_de_bogota(self):
        respuesta = self.consultar(desde="2026-11-27", hasta="2026-11-28")

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            self.ids_de(respuesta),
            [
                self.ids["inicio_27"],
                self.ids["fin_27"],
                self.ids["inicio_28"],
                self.ids["fin_28"],
            ],
        )

    def test_un_solo_dia_incluye_todo_el_dia_final(self):
        respuesta = self.consultar(desde="2026-11-27", hasta="2026-11-27")

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            self.ids_de(respuesta), [self.ids["inicio_27"], self.ids["fin_27"]]
        )

    def test_solo_desde(self):
        respuesta = self.consultar(desde="2026-11-28")

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            self.ids_de(respuesta),
            [self.ids["inicio_28"], self.ids["fin_28"], self.ids["despues"]],
        )

    def test_solo_hasta(self):
        respuesta = self.consultar(hasta="2026-11-27")

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            self.ids_de(respuesta),
            [self.ids["antes"], self.ids["inicio_27"], self.ids["fin_27"]],
        )

    def test_parametros_vacios_equivalen_a_sin_filtro(self):
        respuesta = self.consultar(desde="", hasta="   ")

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(len(respuesta.get_json()), 6)

    def test_fecha_imposible_responde_400(self):
        respuesta = self.consultar(desde="2026-02-30", hasta="2026-03-01")

        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("error", respuesta.get_json())
        self.assertEqual(self.contar(), 6)

    def test_formatos_invalidos_responden_400(self):
        casos = [
            {"desde": "2026-2-3"},
            {"hasta": "27-11-2026"},
            {"desde": "2026/11/27"},
            {"hasta": "2026-11-27T00:00:00Z"},
            {"desde": "2026-13-01"},
            {"hasta": "2026-11-27' OR 1=1 --"},
        ]

        for parametros in casos:
            with self.subTest(parametros=parametros):
                self.assertEqual(self.consultar(**parametros).status_code, 400)

        self.assertEqual(self.contar(), 6)

    def test_rango_invertido_responde_400(self):
        respuesta = self.consultar(desde="2026-11-28", hasta="2026-11-27")

        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("error", respuesta.get_json())
        self.assertEqual(self.contar(), 6)

    def test_intervalo_valido_sin_datos_devuelve_200_vacio(self):
        respuesta = self.consultar(desde="2025-01-01", hasta="2025-01-02")

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.get_json(), [])

    def test_empate_de_hora_se_desempata_por_id_dentro_del_filtro(self):
        primero = self.crear("2026-11-27T17:00:00Z")
        segundo = self.crear("2026-11-27T17:00:00Z")

        respuesta = self.consultar(desde="2026-11-27", hasta="2026-11-27")

        self.assertEqual(
            self.ids_de(respuesta),
            [
                self.ids["inicio_27"],
                primero,
                segundo,
                self.ids["fin_27"],
            ],
        )


if __name__ == "__main__":
    unittest.main()
