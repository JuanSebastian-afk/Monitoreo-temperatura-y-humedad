"""Pruebas del monitor de estado con reloj controlado (MDS-29)."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from client.estado_conexion import EstadoConexion
from client.monitor_estado import MonitorEstadoConexion
from client.api_client import SinMediciones, ErrorConexionServidor


class MonitorEstadoConexionTest(unittest.TestCase):
    def test_recuperacion_automatica_con_200_posterior(self):
        ahora = datetime(2026, 12, 11, 18, 0, 0, tzinfo=timezone.utc)
        reloj = {"valor": ahora}
        respuestas = [
            {
                "id": 1,
                "temperatura": 25.0,
                "humedad": 50.0,
                "medida_en": "2026-12-11T17:59:50Z",
            },
            ErrorConexionServidor("timeout"),
            {
                "id": 2,
                "temperatura": 26.0,
                "humedad": 55.0,
                "medida_en": "2026-12-11T18:00:05Z",
            },
        ]

        def consultar(**_kwargs):
            siguiente = respuestas.pop(0)
            if isinstance(siguiente, Exception):
                raise siguiente
            return siguiente

        monitor = MonitorEstadoConexion(
            consultar=consultar,
            reloj=lambda: reloj["valor"],
            umbral_segundos=30,
        )

        primero = monitor.consultar_estado()
        self.assertEqual(primero.estado, EstadoConexion.VIGENTE)
        self.assertEqual(primero.lectura.temperatura, 25.0)

        reloj["valor"] = reloj["valor"] + timedelta(seconds=10)
        segundo = monitor.consultar_estado()
        self.assertEqual(segundo.estado, EstadoConexion.DESCONECTADO)
        self.assertIsNotNone(segundo.lectura)
        self.assertEqual(segundo.lectura.temperatura, 25.0)
        self.assertIn("antigua", segundo.mensaje.lower())

        reloj["valor"] = reloj["valor"] + timedelta(seconds=10)
        tercero = monitor.consultar_estado()
        self.assertEqual(tercero.estado, EstadoConexion.VIGENTE)
        self.assertEqual(tercero.lectura.id if False else tercero.lectura.temperatura, 26.0)
        self.assertEqual(monitor.ultima_lectura.temperatura, 26.0)

    def test_404_sin_mediciones_no_conserva_lectura_inexistente(self):
        monitor = MonitorEstadoConexion(
            consultar=lambda **_kw: (_ for _ in ()).throw(SinMediciones("no hay")),
            reloj=lambda: datetime(2026, 12, 11, 18, 0, 0, tzinfo=timezone.utc),
        )

        resultado = monitor.consultar_estado()

        self.assertEqual(resultado.estado, EstadoConexion.SIN_MEDICIONES)
        self.assertIsNone(resultado.lectura)
        self.assertIsNone(monitor.ultima_lectura)

    def test_desconexion_sin_datos_previos_muestra_ausencia(self):
        monitor = MonitorEstadoConexion(
            consultar=lambda **_kw: (_ for _ in ()).throw(ErrorConexionServidor("refused")),
            reloj=lambda: datetime(2026, 12, 11, 18, 0, 0, tzinfo=timezone.utc),
        )

        resultado = monitor.consultar_estado()

        self.assertEqual(resultado.estado, EstadoConexion.SIN_MEDICIONES)
        self.assertIsNone(resultado.lectura)
        self.assertIn("no hay mediciones previas", resultado.mensaje.lower())

    def test_lectura_desactualizada_por_reloj_controlado(self):
        monitor = MonitorEstadoConexion(
            consultar=lambda **_kw: {
                "temperatura": 25.0,
                "humedad": 50.0,
                "medida_en": "2026-12-11T18:00:00Z",
            },
            reloj=lambda: datetime(2026, 12, 11, 18, 0, 30, tzinfo=timezone.utc),
            umbral_segundos=30,
        )

        resultado = monitor.consultar_estado()

        self.assertEqual(resultado.estado, EstadoConexion.DESACTUALIZADA)
        self.assertEqual(resultado.lectura.medida_en, "2026-12-11T18:00:00Z")


if __name__ == "__main__":
    unittest.main()
