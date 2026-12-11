"""Pruebas de presentación del estado de conexión (MDS-29, MDS-37).

No abre ventanas Tkinter: valida textos visibles para los cuatro estados.
"""

from __future__ import annotations

import unittest
from datetime import datetime, timezone

from client.estado_conexion import EstadoConexion, Lectura, ResultadoEstado
from client.estado_view import formatear_lectura, resumen_estado, textos_para_resultado


class EstadoViewTest(unittest.TestCase):
    def lectura(self) -> Lectura:
        return Lectura(
            temperatura=26.5,
            humedad=65.2,
            medida_en="2026-12-11T18:00:10Z",
            medida_en_utc=datetime(2026, 12, 11, 18, 0, 10, tzinfo=timezone.utc),
        )

    def test_lectura_vigente_muestra_hora_visible(self):
        resultado = ResultadoEstado(
            estado=EstadoConexion.VIGENTE,
            mensaje="Lectura vigente.",
            lectura=self.lectura(),
            edad_segundos=5.0,
        )

        textos = textos_para_resultado(resultado)

        self.assertIn("Lectura vigente", textos.estado)
        self.assertIn("hora de medición", textos.estado)
        self.assertIn("26.5", textos.lectura)
        self.assertIn("65.2", textos.lectura)
        self.assertIn("Medida:", textos.lectura)

    def test_sin_mediciones_muestra_ausencia(self):
        resultado = ResultadoEstado(
            estado=EstadoConexion.SIN_MEDICIONES,
            mensaje="Servidor disponible, pero no hay mediciones registradas.",
            lectura=None,
        )

        textos = textos_para_resultado(resultado)

        self.assertIn("Sin mediciones", textos.estado)
        self.assertEqual(textos.lectura, "Sin datos disponibles.")

    def test_desconexion_conserva_lectura_y_la_marca_antigua(self):
        resultado = ResultadoEstado(
            estado=EstadoConexion.DESCONECTADO,
            mensaje="Sin conexión con el servidor. Se conserva la última lectura conocida y se marca como antigua. Detalle: timeout",
            lectura=self.lectura(),
        )

        textos = textos_para_resultado(resultado)

        self.assertIn("Desconectado", textos.estado)
        self.assertIn("antigua", textos.estado.lower())
        self.assertIn("26.5", textos.lectura)
        self.assertIn("conserva", textos.detalle.lower())

    def test_lectura_desactualizada_muestra_hora(self):
        resultado = ResultadoEstado(
            estado=EstadoConexion.DESACTUALIZADA,
            mensaje="Lectura desactualizada: supera el umbral de vigencia.",
            lectura=self.lectura(),
            edad_segundos=40.0,
        )

        textos = textos_para_resultado(resultado)

        self.assertIn("desactualizada", textos.estado.lower())
        self.assertIn("hora de medición", textos.estado)

    def test_formatear_lectura_none(self):
        self.assertEqual(formatear_lectura(None), "Sin datos disponibles.")


if __name__ == "__main__":
    unittest.main()
