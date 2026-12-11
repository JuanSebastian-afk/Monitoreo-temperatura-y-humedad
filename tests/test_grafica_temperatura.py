"""Pruebas de la grafica reutilizable de temperatura (MDS-45)."""

import unittest
from datetime import date
from unittest.mock import patch

from matplotlib.figure import Figure

from client.charts import (
    MENSAJE_SIN_DATOS,
    GraficaTemperatura,
    preparar_datos_temperatura,
    renderizar_temperatura,
)


class DatosTemperaturaTest(unittest.TestCase):
    def test_ordena_por_fecha_y_desempata_por_id(self):
        mediciones = [
            {"id": 3, "temperatura": 23.0, "medida_en": "2026-11-27T18:00:10Z"},
            {"id": 2, "temperatura": 22.0, "medida_en": "2026-11-27T18:00:10Z"},
            {"id": 1, "temperatura": 21.0, "medida_en": "2026-11-27T18:00:00Z"},
        ]

        datos = preparar_datos_temperatura(mediciones)

        self.assertEqual([temperatura for _, temperatura in datos], [21.0, 22.0, 23.0])

    def test_respeta_intervalo_de_dias_de_bogota_si_se_pasa(self):
        mediciones = [
            {"temperatura": 20.0, "medida_en": "2026-11-27T04:59:59Z"},
            {"temperatura": 21.0, "medida_en": "2026-11-27T05:00:00Z"},
            {"temperatura": 22.0, "medida_en": "2026-11-28T04:59:59Z"},
            {"temperatura": 23.0, "medida_en": "2026-11-28T05:00:00Z"},
        ]

        datos = preparar_datos_temperatura(
            mediciones, desde=date(2026, 11, 27), hasta=date(2026, 11, 27)
        )

        self.assertEqual([temperatura for _, temperatura in datos], [21.0, 22.0])

    def test_respeta_limites_iso_con_zona_horaria(self):
        mediciones = [
            {"temperatura": 18.0, "medida_en": "2026-11-27T12:59:59Z"},
            {"temperatura": 19.0, "medida_en": "2026-11-27T13:00:00Z"},
            {"temperatura": 20.0, "medida_en": "2026-11-27T14:00:00Z"},
            {"temperatura": 21.0, "medida_en": "2026-11-27T14:00:01Z"},
        ]

        datos = preparar_datos_temperatura(
            mediciones,
            desde="2026-11-27T08:00:00-05:00",
            hasta="2026-11-27T09:00:00-05:00",
        )

        self.assertEqual([temperatura for _, temperatura in datos], [19.0, 20.0])

    def test_rango_invertido_o_sin_datos_devuelve_lista_vacia(self):
        mediciones = [
            {"temperatura": 21.0, "medida_en": "2026-11-27T05:00:00Z"},
        ]

        self.assertEqual(
            preparar_datos_temperatura(
                mediciones, desde=date(2026, 11, 28), hasta=date(2026, 11, 27)
            ),
            [],
        )
        self.assertEqual(preparar_datos_temperatura([]), [])

    def test_omite_filas_incompletas_o_invalidas(self):
        mediciones = [
            {"temperatura": 21.0, "medida_en": "2026-11-27T05:00:00Z"},
            {"temperatura": None, "medida_en": "2026-11-27T06:00:00Z"},
            {"temperatura": 22.0, "medida_en": "no-es-fecha"},
            {"medida_en": "2026-11-27T07:00:00Z"},
        ]

        datos = preparar_datos_temperatura(mediciones)

        self.assertEqual([temperatura for _, temperatura in datos], [21.0])


class RenderizadoTemperaturaTest(unittest.TestCase):
    def setUp(self):
        self.figura = Figure()
        self.axes = self.figura.add_subplot(111)

    def test_muestra_mensaje_claro_cuando_no_hay_datos(self):
        cantidad = renderizar_temperatura(self.figura, self.axes, [])

        self.assertEqual(cantidad, 0)
        self.assertIn(MENSAJE_SIN_DATOS, [texto.get_text() for texto in self.axes.texts])
        self.assertEqual(len(self.axes.lines), 0)

    def test_redibuja_sobre_los_mismos_ejes_y_limpia_datos_previos(self):
        mediciones = [
            {"temperatura": 22.0, "medida_en": "2026-11-27T18:00:10Z"},
            {"temperatura": 21.0, "medida_en": "2026-11-27T18:00:00Z"},
        ]

        cantidad = renderizar_temperatura(self.figura, self.axes, mediciones)

        self.assertEqual(cantidad, 2)
        self.assertEqual(len(self.axes.lines), 1)
        self.assertEqual(list(self.axes.lines[0].get_ydata()), [21.0, 22.0])

        renderizar_temperatura(self.figura, self.axes, [])

        self.assertEqual(len(self.axes.lines), 0)
        self.assertIn(MENSAJE_SIN_DATOS, [texto.get_text() for texto in self.axes.texts])


class _CanvasFalso:
    def __init__(self, figura, master=None):
        self.figura = figura
        self.master = master
        self.dibujos = 0

    def get_tk_widget(self):
        return object()

    def draw_idle(self):
        self.dibujos += 1


class GraficaTemperaturaTest(unittest.TestCase):
    def test_reutiliza_la_misma_figura_y_axes_en_cada_refresco(self):
        mediciones = [
            {"temperatura": 21.0, "medida_en": "2026-11-27T18:00:00Z"},
        ]

        with patch("client.charts.FigureCanvasTkAgg", _CanvasFalso):
            grafica = GraficaTemperatura(maestro=object())
            figura = grafica.figura
            axes = grafica.axes

            grafica.actualizar(mediciones)
            grafica.actualizar(
                [{"temperatura": 23.0, "medida_en": "2026-11-27T19:00:00Z"}]
            )

        self.assertIs(grafica.figura, figura)
        self.assertIs(grafica.axes, axes)
        self.assertEqual(len(figura.axes), 1)
        self.assertGreaterEqual(grafica.canvas.dibujos, 3)


if __name__ == "__main__":
    unittest.main()
