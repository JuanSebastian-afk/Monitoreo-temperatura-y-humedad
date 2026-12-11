"""Pruebas de la vista de historial sin abrir Tkinter ni usar un servidor real."""

from __future__ import annotations

import json
import os
import unittest
import urllib.error
from datetime import timedelta, timezone
from unittest import mock

from client import api_client
from client.api_client import ErrorHistorial
from client.historial import ESTADO_ERROR, ESTADO_OK, ESTADO_VACIO, ModeloHistorial

ZONA_BOGOTA = timezone(timedelta(hours=-5))


class RespuestaFalsa:
    """Respuesta HTTP mínima compatible con el cliente."""

    def __init__(self, datos: object, estado: int = 200) -> None:
        self.status = estado
        self._cuerpo = json.dumps(datos).encode("utf-8")

    def read(self) -> bytes:
        return self._cuerpo

    def __enter__(self) -> "RespuestaFalsa":
        return self

    def __exit__(self, *args: object) -> None:
        return None


class ArbolFalso:
    """Doble de ttk.Treeview que conserva las filas insertadas."""

    def __init__(self) -> None:
        self.filas: dict[str, tuple[str, ...]] = {}

    def get_children(self) -> tuple[str, ...]:
        return tuple(self.filas)

    def delete(self, *iids: str) -> None:
        for iid in iids:
            self.filas.pop(iid, None)

    def insert(
        self,
        padre: str,
        indice: str,
        iid: str,
        values: tuple[str, ...],
    ) -> str:
        self.filas[iid] = tuple(values)
        return iid


class HistorialTkinterTest(unittest.TestCase):
    def setUp(self) -> None:
        self.arbol = ArbolFalso()
        self.mensajes: list[str] = []
        self.modelo = ModeloHistorial(self.arbol, self.mensajes.append)

    def test_muestra_varias_filas_en_orden_cronologico_con_hora_local(self):
        mediciones = [
            {
                "id": 2,
                "temperatura": 25.0,
                "humedad": 60.0,
                "medida_en": "2026-11-27T18:00:00Z",
            },
            {
                "id": 1,
                "temperatura": 26.5,
                "humedad": 65.2,
                "medida_en": "2026-11-27T18:00:10Z",
            },
            {
                "id": 3,
                "temperatura": 27.0,
                "humedad": 70.0,
                "medida_en": "2026-11-27T18:00:10Z",
            },
        ]

        total = self.modelo.cargar(mediciones, zona_horaria=ZONA_BOGOTA)

        self.assertEqual(total, 3)
        self.assertEqual(
            list(self.arbol.filas.values()),
            [
                ("2026-11-27 13:00:00", "25.0", "60.0"),
                ("2026-11-27 13:00:10", "26.5", "65.2"),
                ("2026-11-27 13:00:10", "27.0", "70.0"),
            ],
        )
        self.assertEqual(self.modelo.estado, ESTADO_OK)
        self.assertIn("3 mediciones", self.mensajes[-1])

    def test_historial_vacio_muestra_cero_filas_y_un_mensaje_propio(self):
        total = self.modelo.cargar([])

        self.assertEqual(total, 0)
        self.assertEqual(self.arbol.filas, {})
        self.assertEqual(self.modelo.estado, ESTADO_VACIO)
        self.assertIn("Historial vacío", self.mensajes[-1])
        self.assertNotIn("Error", self.mensajes[-1])

    def test_error_de_conexion_no_se_confunde_con_historial_vacio(self):
        with mock.patch.object(
            api_client.urllib.request,
            "urlopen",
            side_effect=urllib.error.URLError(
                ConnectionRefusedError(10061, "Connection refused")
            ),
        ):
            with self.assertRaises(ErrorHistorial) as capturado:
                api_client.obtener_historial(
                    base_url="http://127.0.0.1:1",
                    timeout=0.2,
                )

        self.modelo.mostrar_error(capturado.exception)

        self.assertEqual(self.arbol.filas, {})
        self.assertEqual(self.modelo.estado, ESTADO_ERROR)
        self.assertIn("Error de conexión", self.mensajes[-1])
        self.assertIn("127.0.0.1:1", self.mensajes[-1])
        self.assertNotIn("Historial vacío", self.mensajes[-1])

    def test_obtener_historial_consume_get_con_timeout_configurable(self):
        datos = [
            {
                "id": 1,
                "temperatura": 26.5,
                "humedad": 65.2,
                "medida_en": "2026-11-27T18:00:00Z",
                "recibida_en": "2026-11-27T18:00:01Z",
            }
        ]

        with mock.patch.object(
            api_client.urllib.request,
            "urlopen",
            return_value=RespuestaFalsa(datos),
        ) as abrir:
            mediciones = api_client.obtener_historial(
                base_url="http://servidor-prueba:5000/",
                timeout=1.5,
            )

        self.assertEqual(mediciones, datos)
        abrir.assert_called_once()
        self.assertEqual(
            abrir.call_args.args[0],
            "http://servidor-prueba:5000/mediciones",
        )
        self.assertEqual(abrir.call_args.kwargs["timeout"], 1.5)

    def test_respuesta_vacia_del_servidor_se_muestra_como_historial_vacio(self):
        with mock.patch.object(
            api_client.urllib.request,
            "urlopen",
            return_value=RespuestaFalsa([]),
        ):
            mediciones = api_client.obtener_historial(timeout=1.0)

        total = self.modelo.cargar(mediciones)

        self.assertEqual(total, 0)
        self.assertEqual(self.arbol.filas, {})
        self.assertEqual(self.modelo.estado, ESTADO_VACIO)

    def test_configuracion_de_url_y_timeout_por_entorno(self):
        with mock.patch.dict(
            os.environ,
            {
                "SERVER_URL": "http://192.168.1.10:5000/",
                "TIMEOUT_SEGUNDOS": "2.5",
            },
        ):
            self.assertEqual(
                api_client.url_servidor(),
                "http://192.168.1.10:5000",
            )
            self.assertEqual(api_client.timeout_segundos(), 2.5)


if __name__ == "__main__":
    unittest.main()
