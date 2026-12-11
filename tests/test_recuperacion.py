"""Pruebas de recuperacion con log real (MDS-9 / MDS-21).

Simulan lectura nula, excepcion, limites, valores fuera de rango y vuelta a
una lectura valida. Comprueban que el archivo registra motivo, intento y
recuperacion, y que el transporte solo recibe mediciones validas.
"""

import io
import math
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from device.registro import RegistroArchivo
from device.reintentos import SensorConReintentos

INICIO = datetime(2026, 11, 27, 18, 0, 0, tzinfo=timezone.utc)


class RelojControlable(object):
    def __init__(self, inicio=INICIO, paso_segundos=10):
        self.inicio = inicio
        self.paso = timedelta(seconds=paso_segundos)
        self.llamadas = 0

    def __call__(self):
        instante = self.inicio + self.paso * self.llamadas
        self.llamadas += 1
        return instante


class LectorSecuencia(object):
    def __init__(self, lecturas):
        self.lecturas = list(lecturas)
        self.llamadas = 0

    def __call__(self):
        indice = self.llamadas
        self.llamadas += 1
        if indice >= len(self.lecturas):
            return self.lecturas[-1]
        valor = self.lecturas[indice]
        if isinstance(valor, BaseException):
            raise valor
        return valor


class TransporteMemoria(object):
    def __init__(self):
        self.mediciones = []

    def enviar(self, medicion):
        self.mediciones.append(medicion)


class RecuperacionConRegistroTest(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.ruta_log = Path(temporal.name) / "validacion.log"
        self.reloj_medicion = RelojControlable()
        self.registro = RegistroArchivo(
            self.ruta_log,
            reloj=lambda: INICIO,
        )

    def crear_sensor(self, lecturas, transporte, intentos=3, dormir=None):
        return SensorConReintentos(
            lector=LectorSecuencia(lecturas),
            reloj=self.reloj_medicion,
            transporte=transporte,
            registro=self.registro,
            intentos=intentos,
            espera_segundos=0.1,
            dormir=dormir if dormir is not None else mock.Mock(),
        )

    def lineas_log(self):
        return self.ruta_log.read_text(encoding="utf-8").splitlines()

    def test_nulo_excepcion_limites_y_recuperacion(self):
        transporte = TransporteMemoria()
        dormir = mock.Mock()
        sensor = self.crear_sensor(
            [
                None,
                RuntimeError("sensor desconectado"),
                (25.0, 101.0),
                (26.5, 65.2),
            ],
            transporte,
            intentos=4,
            dormir=dormir,
        )

        enviadas = sensor.ejecutar(cantidad=1)

        self.assertEqual(enviadas, 1)
        self.assertEqual(
            [(m["temperatura"], m["humedad"]) for m in transporte.mediciones],
            [(26.5, 65.2)],
        )
        self.assertEqual(transporte.mediciones[0]["medida_en"], "2026-11-27T18:00:00Z")
        self.assertEqual(dormir.call_args_list, [mock.call(0.1)] * 3)

        lineas = self.lineas_log()
        self.assertEqual(len(lineas), 4)
        self.assertIn("intento=1", lineas[0])
        self.assertIn("motivo=lectura nula", lineas[0])
        self.assertIn("recuperacion=no", lineas[0])
        self.assertIn("intento=2", lineas[1])
        self.assertIn("RuntimeError: sensor desconectado", lineas[1])
        self.assertIn("recuperacion=no", lineas[1])
        self.assertIn("intento=3", lineas[2])
        self.assertIn("humedad debe estar entre 0 y 100", lineas[2])
        self.assertIn("recuperacion=no", lineas[2])
        self.assertIn("intento=4", lineas[3])
        self.assertIn("recuperacion=lectura valida", lineas[3])
        self.assertTrue(all(linea.startswith("fecha=2026-11-27T18:00:00Z") for linea in lineas))

    def test_muestra_omitida_y_siguiente_lectura_valida(self):
        transporte = TransporteMemoria()
        sensor = self.crear_sensor(
            [None, None, (27.0, 58.0)],
            transporte,
            intentos=2,
        )

        enviadas = sensor.ejecutar(cantidad=2)

        self.assertEqual(enviadas, 1)
        self.assertEqual(
            [(m["temperatura"], m["humedad"]) for m in transporte.mediciones],
            [(27.0, 58.0)],
        )
        lineas = self.lineas_log()
        self.assertIn("intento=1", lineas[0])
        self.assertIn("intento=2", lineas[1])
        self.assertIn("recuperacion=muestra omitida", lineas[-1])
        self.assertEqual(
            sum("muestra omitida" in linea for linea in lineas),
            1,
        )

    def test_limites_validos_cubren_cero_y_maximos(self):
        transporte = TransporteMemoria()
        sensor = self.crear_sensor(
            [(0.0, 0.0), (50.0, 100.0)],
            transporte,
            intentos=3,
        )

        enviadas = sensor.ejecutar(cantidad=2)

        self.assertEqual(enviadas, 2)
        self.assertEqual(
            [(m["temperatura"], m["humedad"]) for m in transporte.mediciones],
            [(0.0, 0.0), (50.0, 100.0)],
        )
        self.assertFalse(self.ruta_log.exists())

    def test_la_transmision_no_recibe_invalidas_tras_omitir(self):
        transporte = TransporteMemoria()
        sensor = self.crear_sensor(
            [
                None,
                (math.nan, 50.0),
                (25.0, -1.0),
                (51.0, 50.0),
                (0.0, 0.0),
            ],
            transporte,
            intentos=1,
        )

        enviadas = sensor.ejecutar(cantidad=5)

        self.assertEqual(enviadas, 1)
        self.assertEqual(
            [(m["temperatura"], m["humedad"]) for m in transporte.mediciones],
            [(0.0, 0.0)],
        )
        self.assertEqual(
            sum("muestra omitida" in linea for linea in self.lineas_log()),
            4,
        )

    def test_no_escribe_en_salida_estandar(self):
        transporte = TransporteMemoria()
        sensor = self.crear_sensor([None, (26.0, 60.0)], transporte, intentos=2)
        salida = io.StringIO()
        errores = io.StringIO()

        with redirect_stdout(salida), redirect_stderr(errores):
            sensor.ejecutar(cantidad=1)

        self.assertEqual(salida.getvalue(), "")
        self.assertEqual(errores.getvalue(), "")
        self.assertEqual(len(transporte.mediciones), 1)
        self.assertTrue(self.ruta_log.is_file())


if __name__ == "__main__":
    unittest.main()
