"""Pruebas de la grafica reutilizable de humedad (MDS-47/MDS-48)."""

import unittest
from datetime import date
from unittest.mock import patch

import matplotlib.pyplot as plt
from matplotlib.figure import Figure

from client.charts import (
    MENSAJE_SIN_DATOS_HUMEDAD,
    GraficaHumedad,
    preparar_datos_humedad,
    renderizar_humedad,
)

# Juego de lecturas reproducible para revision de MDS-48.
# Incluye limites 0 % y 100 %, un valor intermedio y una fila invalida que
# debe omitirse sin romper la grafica.
LECTURAS_MDS48 = [
    {"id": 1, "temperatura": 21.0, "humedad": 0.0, "medida_en": "2026-11-27T18:00:00Z"},
    {"id": 2, "temperatura": 22.5, "humedad": 50.0, "medida_en": "2026-11-27T18:10:00Z"},
    {"id": 3, "temperatura": 23.0, "humedad": 100.0, "medida_en": "2026-11-27T18:20:00Z"},
    {"id": 4, "temperatura": 24.0, "humedad": None, "medida_en": "2026-11-27T18:30:00Z"},
]


LECTURAS_MDS48_BORDE = [
    {"id": 10, "humedad": 0.0, "medida_en": "2026-11-27T18:00:00Z"},
    {"id": 11, "humedad": 12.345, "medida_en": "2026-11-27T18:05:00Z"},
    {"id": 12, "humedad": 100.0, "medida_en": "2026-11-27T18:10:00Z"},
    {"id": 13, "humedad": -1.5, "medida_en": "2026-11-27T18:15:00Z"},
    {"id": 14, "humedad": 120.0, "medida_en": "2026-11-27T18:20:00Z"},
    {"id": 15, "humedad": float("nan"), "medida_en": "2026-11-27T18:25:00Z"},
    {"id": 16, "humedad": float("inf"), "medida_en": "2026-11-27T18:30:00Z"},
    {"id": 17, "humedad": "50", "medida_en": "2026-11-27T18:35:00Z"},
    {"id": 18, "humedad": 55.5, "medida_en": None},
]


class DatosHumedadTest(unittest.TestCase):
    def test_ordena_por_fecha_y_desempata_por_id(self):
        mediciones = [
            {"id": 3, "humedad": 70.0, "medida_en": "2026-11-27T18:00:10Z"},
            {"id": 2, "humedad": 60.0, "medida_en": "2026-11-27T18:00:10Z"},
            {"id": 1, "humedad": 50.0, "medida_en": "2026-11-27T18:00:00Z"},
        ]

        datos = preparar_datos_humedad(mediciones)

        self.assertEqual([humedad for _, humedad in datos], [50.0, 60.0, 70.0])

    def test_acepta_valores_limite_0_y_100(self):
        mediciones = [
            {"id": 1, "humedad": 0.0, "medida_en": "2026-11-27T18:00:00Z"},
            {"id": 2, "humedad": 100.0, "medida_en": "2026-11-27T18:10:00Z"},
        ]

        datos = preparar_datos_humedad(mediciones)

        self.assertEqual([humedad for _, humedad in datos], [0.0, 100.0])

    def test_respeta_intervalo_de_dias_de_bogota_si_se_pasa(self):
        mediciones = [
            {"humedad": 10.0, "medida_en": "2026-11-27T04:59:59Z"},
            {"humedad": 20.0, "medida_en": "2026-11-27T05:00:00Z"},
            {"humedad": 30.0, "medida_en": "2026-11-28T04:59:59Z"},
            {"humedad": 40.0, "medida_en": "2026-11-28T05:00:00Z"},
        ]

        datos = preparar_datos_humedad(
            mediciones, desde=date(2026, 11, 27), hasta=date(2026, 11, 27)
        )

        self.assertEqual([humedad for _, humedad in datos], [20.0, 30.0])

    def test_rango_invertido_o_sin_datos_devuelve_lista_vacia(self):
        self.assertEqual(
            preparar_datos_humedad(
                [{"humedad": 50.0, "medida_en": "2026-11-27T05:00:00Z"}],
                desde=date(2026, 11, 28),
                hasta=date(2026, 11, 27),
            ),
            [],
        )
        self.assertEqual(preparar_datos_humedad([]), [])

    def test_omite_filas_incompletas_o_invalidas(self):
        datos = preparar_datos_humedad(LECTURAS_MDS48)

        self.assertEqual([humedad for _, humedad in datos], [0.0, 50.0, 100.0])

    def test_omite_valores_fuera_de_rango_no_finitos_o_tipo_invalido(self):
        datos = preparar_datos_humedad(LECTURAS_MDS48_BORDE)

        self.assertEqual([humedad for _, humedad in datos], [0.0, 12.345, 100.0])

    def test_acepta_decimales_dentro_del_rango(self):
        mediciones = [
            {"id": 1, "humedad": 33.33, "medida_en": "2026-11-27T18:00:00Z"},
            {"id": 2, "humedad": 66.67, "medida_en": "2026-11-27T18:10:00Z"},
        ]

        datos = preparar_datos_humedad(mediciones)

        self.assertEqual([humedad for _, humedad in datos], [33.33, 66.67])


class RenderizadoHumedadTest(unittest.TestCase):
    def setUp(self):
        self.figura = Figure()
        self.axes = self.figura.add_subplot(111)

    def tearDown(self):
        plt.close(self.figura)

    def test_muestra_mensaje_claro_cuando_no_hay_datos(self):
        cantidad = renderizar_humedad(self.figura, self.axes, [])

        self.assertEqual(cantidad, 0)
        self.assertIn(
            MENSAJE_SIN_DATOS_HUMEDAD, [texto.get_text() for texto in self.axes.texts]
        )
        self.assertEqual(len(self.axes.lines), 0)

    def test_redibuja_sobre_los_mismos_ejes_y_limpia_datos_previos(self):
        cantidad = renderizar_humedad(self.figura, self.axes, LECTURAS_MDS48)
        self.assertEqual(cantidad, 3)
        self.assertEqual(len(self.axes.lines), 1)
        self.assertEqual(list(self.axes.lines[0].get_ydata()), [0.0, 50.0, 100.0])

        renderizar_humedad(self.figura, self.axes, [])

        self.assertEqual(len(self.axes.lines), 0)
        self.assertIn(
            MENSAJE_SIN_DATOS_HUMEDAD, [texto.get_text() for texto in self.axes.texts]
        )

    def test_usa_escala_independiente_de_humedad(self):
        renderizar_humedad(self.figura, self.axes, LECTURAS_MDS48)

        self.assertEqual(self.axes.get_ylabel(), "Humedad (%)")
        self.assertEqual(self.axes.get_title(), "Evolucion de humedad")
        self.assertGreaterEqual(self.axes.get_ylim()[0], -5)
        self.assertLessEqual(self.axes.get_ylim()[1], 110)

    def test_ignora_valores_invalidos_o_fuera_de_rango_al_renderizar(self):
        cantidad = renderizar_humedad(self.figura, self.axes, LECTURAS_MDS48_BORDE)

        self.assertEqual(cantidad, 3)
        self.assertEqual(list(self.axes.lines[0].get_ydata()), [0.0, 12.345, 100.0])

    def test_varios_refrescos_no_crean_figuras_nuevas_en_pyplot(self):
        plt.close("all")
        inicial = len(plt.get_fignums())
        figura = Figure()
        axes = figura.add_subplot(111)
        try:
            for datos in (LECTURAS_MDS48, [], LECTURAS_MDS48_BORDE, LECTURAS_MDS48[:2], []):
                renderizar_humedad(figura, axes, datos)
            self.assertEqual(len(plt.get_fignums()), inicial)
        finally:
            plt.close(figura)


class _CanvasFalso:
    def __init__(self, figura, master=None):
        self.figura = figura
        self.master = master
        self.dibujos = 0

    def get_tk_widget(self):
        return object()

    def draw_idle(self):
        self.dibujos += 1


class GraficaHumedadTest(unittest.TestCase):
    def test_reutiliza_la_misma_figura_y_axes_en_varios_refrescos(self):
        with patch("client.charts.FigureCanvasTkAgg", _CanvasFalso):
            grafica = GraficaHumedad(maestro=object())
            figura = grafica.figura
            axes = grafica.axes

            grafica.actualizar(LECTURAS_MDS48)
            grafica.actualizar([])
            grafica.actualizar(LECTURAS_MDS48[:2])

        self.assertIs(grafica.figura, figura)
        self.assertIs(grafica.axes, axes)
        self.assertEqual(len(figura.axes), 1)
        self.assertGreaterEqual(grafica.canvas.dibujos, 4)


if __name__ == "__main__":
    unittest.main()
