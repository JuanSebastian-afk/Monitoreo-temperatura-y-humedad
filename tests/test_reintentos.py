"""Pruebas de reintentos y omision de muestras invalidas (MDS-9 / MDS-20).

No requieren GrovePi ni hardware: el lector, el reloj, el transporte y el
registro se reemplazan por dobles. Tambien comprueban la sintaxis de Python
3.5.3 usada en la Raspberry Pi.
"""

import ast
import math
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from device.reintentos import SensorConReintentos

RUTA_MODULO = Path(__file__).resolve().parents[1] / "device" / "reintentos.py"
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


class RegistroMemoria(object):
    def __init__(self):
        self.eventos = []

    def registrar(self, motivo, intento, recuperacion):
        self.eventos.append((motivo, intento, recuperacion))


class ReintentosTest(unittest.TestCase):
    def test_primera_lectura_valida_no_reintenta_ni_registra(self):
        lector = LectorSecuencia([(26.5, 65.2)])
        registro = RegistroMemoria()
        dormir = mock.Mock()
        reloj = RelojControlable()

        sensor = SensorConReintentos(
            lector=lector,
            reloj=reloj,
            registro=registro,
            espera_segundos=0.5,
            dormir=dormir,
        )
        medicion = sensor.leer()

        self.assertEqual(
            medicion,
            {
                "temperatura": 26.5,
                "humedad": 65.2,
                "medida_en": "2026-11-27T18:00:00Z",
            },
        )
        self.assertEqual(lector.llamadas, 1)
        self.assertEqual(reloj.llamadas, 1)
        self.assertEqual(registro.eventos, [])
        dormir.assert_not_called()

    def test_lectura_nula_luego_valida_registra_intento_y_recuperacion(self):
        lector = LectorSecuencia([None, (27.0, 58.0)])
        registro = RegistroMemoria()
        dormir = mock.Mock()

        sensor = SensorConReintentos(
            lector=lector,
            reloj=RelojControlable(),
            registro=registro,
            intentos=3,
            espera_segundos=0.5,
            dormir=dormir,
        )
        medicion = sensor.leer()

        self.assertEqual(medicion["temperatura"], 27.0)
        self.assertEqual(medicion["humedad"], 58.0)
        self.assertEqual(lector.llamadas, 2)
        self.assertEqual(dormir.call_args_list, [mock.call(0.5)])
        self.assertEqual(
            registro.eventos,
            [
                ("lectura nula", 1, "no"),
                ("lectura nula", 2, "lectura valida"),
            ],
        )

    def test_excepcion_luego_valida_registra_motivo(self):
        lector = LectorSecuencia(
            [RuntimeError("sensor desconectado"), (25.0, 60.0)]
        )
        registro = RegistroMemoria()

        sensor = SensorConReintentos(
            lector=lector,
            registro=registro,
            intentos=2,
            espera_segundos=0,
        )
        medicion = sensor.leer()

        self.assertEqual(medicion["humedad"], 60.0)
        self.assertEqual(lector.llamadas, 2)
        self.assertIn("RuntimeError", registro.eventos[0][0])
        self.assertIn("sensor desconectado", registro.eventos[0][0])
        self.assertEqual(registro.eventos[0][1:], (1, "no"))
        self.assertEqual(registro.eventos[1][1:], (2, "lectura valida"))

    def test_reintenta_numeros_no_finitos_y_rangos_invalidos(self):
        lector = LectorSecuencia(
            [
                (math.nan, 50.0),
                (25.0, -1.0),
                (51.0, 50.0),
                (25.0, 100.1),
                (25.0, 50.0),
            ]
        )
        registro = RegistroMemoria()

        sensor = SensorConReintentos(
            lector=lector,
            registro=registro,
            intentos=5,
            espera_segundos=0,
        )
        medicion = sensor.leer()

        self.assertEqual(medicion["temperatura"], 25.0)
        self.assertEqual(medicion["humedad"], 50.0)
        self.assertEqual(lector.llamadas, 5)
        self.assertEqual(
            [evento[1:] for evento in registro.eventos],
            [
                (1, "no"),
                (2, "no"),
                (3, "no"),
                (4, "no"),
                (5, "lectura valida"),
            ],
        )
        self.assertIn("finito", registro.eventos[0][0])
        self.assertIn("humedad", registro.eventos[1][0])
        self.assertIn("temperatura", registro.eventos[2][0])
        self.assertIn("humedad", registro.eventos[3][0])

    def test_agota_intentos_y_omite_la_muestra(self):
        lector = LectorSecuencia([None])
        registro = RegistroMemoria()
        dormir = mock.Mock()

        sensor = SensorConReintentos(
            lector=lector,
            registro=registro,
            intentos=3,
            espera_segundos=0.25,
            dormir=dormir,
        )
        self.assertIsNone(sensor.leer())

        self.assertEqual(lector.llamadas, 3)
        self.assertEqual(dormir.call_args_list, [mock.call(0.25), mock.call(0.25)])
        self.assertEqual(
            [evento[1:] for evento in registro.eventos],
            [(1, "no"), (2, "no"), (3, "no"), (3, "muestra omitida")],
        )
        self.assertTrue(
            all(evento[0] == "lectura nula" for evento in registro.eventos)
        )

    def test_ejecutar_continua_despues_de_una_muestra_omitida(self):
        lector = LectorSecuencia(
            [None, (25.0, 50.0), (math.inf, 50.0), (26.0, 60.0)]
        )
        transporte = TransporteMemoria()
        registro = RegistroMemoria()

        sensor = SensorConReintentos(
            lector=lector,
            transporte=transporte,
            registro=registro,
            intentos=1,
            espera_segundos=0,
        )
        enviadas = sensor.ejecutar(cantidad=4)

        self.assertEqual(enviadas, 2)
        self.assertEqual(lector.llamadas, 4)
        self.assertEqual(
            [(m["temperatura"], m["humedad"]) for m in transporte.mediciones],
            [(25.0, 50.0), (26.0, 60.0)],
        )
        self.assertEqual(
            [evento[2] for evento in registro.eventos],
            ["no", "muestra omitida", "no", "muestra omitida"],
        )

    def test_transmision_nunca_recibe_muestras_invalidas(self):
        lector = LectorSecuencia(
            [
                None,
                (math.nan, 50.0),
                (25.0, -1.0),
                (51.0, 50.0),
                (0.0, 0.0),
                (50.0, 100.0),
            ]
        )
        transporte = TransporteMemoria()

        sensor = SensorConReintentos(
            lector=lector,
            transporte=transporte,
            intentos=1,
            espera_segundos=0,
        )
        enviadas = sensor.ejecutar(cantidad=6)

        self.assertEqual(enviadas, 2)
        self.assertEqual(
            [(m["temperatura"], m["humedad"]) for m in transporte.mediciones],
            [(0.0, 0.0), (50.0, 100.0)],
        )
        for medicion in transporte.mediciones:
            self.assertIsInstance(medicion["temperatura"], float)
            self.assertIsInstance(medicion["humedad"], float)
            self.assertTrue(0.0 <= medicion["temperatura"] <= 50.0)
            self.assertTrue(0.0 <= medicion["humedad"] <= 100.0)

    def test_usa_el_reloj_de_prueba_solo_en_la_lectura_valida(self):
        reloj = RelojControlable()
        sensor = SensorConReintentos(
            lector=LectorSecuencia([None, (26.0, 60.0)]),
            reloj=reloj,
            intentos=2,
            espera_segundos=0,
        )

        medicion = sensor.leer()

        self.assertEqual(medicion["medida_en"], "2026-11-27T18:00:00Z")
        self.assertEqual(reloj.llamadas, 1)

    def test_cantidad_cero_no_lee_ni_entrega(self):
        lector = mock.Mock()
        sensor = SensorConReintentos(
            lector=lector,
            transporte=TransporteMemoria(),
            intentos=1,
        )

        self.assertEqual(sensor.ejecutar(cantidad=0), 0)
        lector.assert_not_called()

    def test_valida_parametros_de_reintento_y_ejecucion(self):
        for intentos in (0, -1, True, 1.5):
            with self.subTest(intentos=intentos):
                with self.assertRaises(ValueError):
                    SensorConReintentos(lector=lambda: None, intentos=intentos)
        for espera in (-1, math.nan, math.inf):
            with self.subTest(espera=espera):
                with self.assertRaises(ValueError):
                    SensorConReintentos(
                        lector=lambda: None,
                        espera_segundos=espera,
                    )
        with self.assertRaises(ValueError):
            SensorConReintentos(lector=None)

        sensor = SensorConReintentos(lector=lambda: None)
        for cantidad in (-1, True, 1.5):
            with self.subTest(cantidad=cantidad):
                with self.assertRaises(ValueError):
                    sensor.ejecutar(cantidad=cantidad)
        with self.assertRaises(ValueError):
            sensor.ejecutar(cantidad=1)

    def test_modulo_se_interpreta_con_sintaxis_de_python_35(self):
        codigo = RUTA_MODULO.read_text(encoding="utf-8")
        ast.parse(codigo, filename=str(RUTA_MODULO), feature_version=(3, 5))


if __name__ == "__main__":
    unittest.main()
