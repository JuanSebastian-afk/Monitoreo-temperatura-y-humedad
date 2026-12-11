"""Pruebas de integracion de la vista de historial (MDS-47/MDS-48)."""

import queue
import unittest
from datetime import date
from unittest import mock

import client.app as app_mod
from client.charts import MENSAJE_SIN_DATOS_HUMEDAD, MENSAJE_SIN_DATOS_TEMPERATURA

# Juego de lecturas reproducible para revision de MDS-48.
LECTURAS_MDS48 = [
    {"id": 1, "temperatura": 21.0, "humedad": 0.0, "medida_en": "2026-11-27T18:00:00Z"},
    {"id": 2, "temperatura": 22.5, "humedad": 50.0, "medida_en": "2026-11-27T18:10:00Z"},
    {"id": 3, "temperatura": 23.0, "humedad": 100.0, "medida_en": "2026-11-27T18:20:00Z"},
]


class VarFalsa:
    def __init__(self, valor=""):
        self.valor = valor

    def set(self, valor):
        self.valor = valor

    def get(self):
        return self.valor


class EntradaFalsa:
    def __init__(self, valor=""):
        self.valor = valor

    def get(self):
        return self.valor

    def delete(self, inicio, fin):
        self.valor = ""


class WidgetFalso:
    def configure(self, **kwargs):
        self.configuracion = kwargs


class GraficaFalsa:
    def __init__(self):
        self.actualizaciones = []
        self.widget = object()

    def actualizar(self, mediciones, desde=None, hasta=None):
        self.actualizaciones.append((list(mediciones), desde, hasta))
        return len(mediciones)


class FrameFalso:
    """Construye HistorialFrame sin crear una ventana Tk real."""

    def _fake_init(self, master=None, **kwargs):
        self._base_url = app_mod.url_servidor(kwargs.get("base_url"))
        self._timeout = app_mod.timeout_segundos(kwargs.get("timeout"))
        self._consultar = kwargs.get("consultar", app_mod.obtener_historial)
        self._cola = queue.Queue()
        self._consulta_activa = False
        self._desde = ""
        self._hasta = ""
        self._entrada_desde = EntradaFalsa()
        self._entrada_hasta = EntradaFalsa()
        self._boton = WidgetFalso()
        self._estado = VarFalsa()
        self._grafica_temperatura = GraficaFalsa()
        self._grafica_humedad = GraficaFalsa()
        self._modelo = mock.Mock()
        self.after_calls = []

    def after(self, _ms, callback):
        self.after_calls.append(callback)


def _construir_frame(**kwargs):
    with mock.patch.object(app_mod.HistorialFrame, "__init__", FrameFalso._fake_init):
        frame = app_mod.HistorialFrame(None, **kwargs)
    frame.after = FrameFalso.after.__get__(frame, app_mod.HistorialFrame)
    frame.after_calls = []
    return frame


class IntegracionGraficasHistorialTest(unittest.TestCase):
    def test_actualiza_graficas_con_historial_visible_y_filtro(self):
        frame = _construir_frame()
        frame._desde = "2026-11-27"
        frame._hasta = "2026-11-27"
        frame._cola.put(("ok", LECTURAS_MDS48))

        frame._revisar_cola()

        frame._modelo.cargar.assert_called_once_with(LECTURAS_MDS48)
        self.assertEqual(
            frame._grafica_temperatura.actualizaciones,
            [(LECTURAS_MDS48, "2026-11-27", "2026-11-27")],
        )
        self.assertEqual(
            frame._grafica_humedad.actualizaciones,
            [(LECTURAS_MDS48, "2026-11-27", "2026-11-27")],
        )

    def test_lista_vacia_actualiza_graficas_con_mensaje_sin_datos(self):
        frame = _construir_frame()
        frame._cola.put(("ok", []))

        frame._revisar_cola()

        frame._modelo.cargar.assert_called_once_with([])
        self.assertEqual(frame._grafica_temperatura.actualizaciones[-1], ([], None, None))
        self.assertEqual(frame._grafica_humedad.actualizaciones[-1], ([], None, None))

    def test_varios_refrescos_reutilizan_misma_instancia_de_grafica(self):
        frame = _construir_frame()
        grafica_temp = frame._grafica_temperatura
        grafica_hum = frame._grafica_humedad

        frame._cola.put(("ok", LECTURAS_MDS48[:2]))
        frame._revisar_cola()
        frame._cola.put(("ok", LECTURAS_MDS48))
        frame._revisar_cola()
        frame._cola.put(("error", RuntimeError("sin conexion")))
        frame._revisar_cola()

        self.assertIs(frame._grafica_temperatura, grafica_temp)
        self.assertIs(frame._grafica_humedad, grafica_hum)
        self.assertEqual(len(grafica_temp.actualizaciones), 3)
        self.assertEqual(len(grafica_hum.actualizaciones), 3)
        self.assertEqual(grafica_hum.actualizaciones[-1], ([], None, None))

    def test_cambios_consecutivos_de_filtro_datos_vacio_datos(self):
        frame = _construir_frame()
        grafica_temp = frame._grafica_temperatura
        grafica_hum = frame._grafica_humedad

        frame._desde = "2026-11-27"
        frame._hasta = "2026-11-27"
        frame._cola.put(("ok", LECTURAS_MDS48))
        frame._revisar_cola()

        frame._desde = "2026-11-28"
        frame._hasta = "2026-11-28"
        frame._cola.put(("ok", []))
        frame._revisar_cola()

        frame._desde = "2026-11-27"
        frame._hasta = "2026-11-27"
        frame._cola.put(("ok", LECTURAS_MDS48))
        frame._revisar_cola()

        self.assertIs(frame._grafica_temperatura, grafica_temp)
        self.assertIs(frame._grafica_humedad, grafica_hum)
        self.assertEqual(
            grafica_temp.actualizaciones,
            [
                (LECTURAS_MDS48, "2026-11-27", "2026-11-27"),
                ([], "2026-11-28", "2026-11-28"),
                (LECTURAS_MDS48, "2026-11-27", "2026-11-27"),
            ],
        )
        self.assertEqual(
            grafica_hum.actualizaciones,
            [
                (LECTURAS_MDS48, "2026-11-27", "2026-11-27"),
                ([], "2026-11-28", "2026-11-28"),
                (LECTURAS_MDS48, "2026-11-27", "2026-11-27"),
            ],
        )

    def test_aplicar_y_limpiar_filtro_pasan_parametros_a_consulta(self):
        consultas = []

        def consultar(**kwargs):
            consultas.append(kwargs)
            return []

        frame = _construir_frame(consultar=consultar)
        frame._entrada_desde.valor = "2026-11-27"
        frame._entrada_hasta.valor = "2026-11-28"

        with mock.patch.object(threading := __import__("threading"), "Thread") as hilo:
            hilo.return_value.start.side_effect = lambda: None
            frame.aplicar_filtro()
            self.assertEqual(frame._desde, "2026-11-27")
            self.assertEqual(frame._hasta, "2026-11-28")
            frame._consultar_en_segundo_plano()
            frame._cola.get_nowait()  # descarta resultado

            frame._consulta_activa = False
            frame._entrada_desde.valor = ""
            frame._entrada_hasta.valor = ""
            frame.limpiar_filtro()
            self.assertEqual(frame._desde, "")
            self.assertEqual(frame._hasta, "")
            frame._consultar_en_segundo_plano()

        self.assertEqual(consultas[0]["desde"], "2026-11-27")
        self.assertEqual(consultas[0]["hasta"], "2026-11-28")
        self.assertEqual(consultas[1]["desde"], "")
        self.assertEqual(consultas[1]["hasta"], "")

    def test_juego_reproducible_mds48_genera_puntos_limite(self):
        from matplotlib.figure import Figure
        from client.charts import renderizar_humedad, renderizar_temperatura

        fig_h = Figure()
        ax_h = fig_h.add_subplot(111)
        puntos_h = renderizar_humedad(fig_h, ax_h, LECTURAS_MDS48, desde=date(2026, 11, 27), hasta=date(2026, 11, 27))
        self.assertEqual(puntos_h, 3)
        self.assertEqual(list(ax_h.lines[0].get_ydata()), [0.0, 50.0, 100.0])

        fig_t = Figure()
        ax_t = fig_t.add_subplot(111)
        puntos_t = renderizar_temperatura(fig_t, ax_t, LECTURAS_MDS48)
        self.assertEqual(puntos_t, 3)
        self.assertNotIn(MENSAJE_SIN_DATOS_HUMEDAD, [t.get_text() for t in ax_h.texts])
        self.assertNotIn(MENSAJE_SIN_DATOS_TEMPERATURA, [t.get_text() for t in ax_t.texts])


if __name__ == "__main__":
    unittest.main()
