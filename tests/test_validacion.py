"""Pruebas de validacion de lecturas del sensor (MDS-9).

Las pruebas no requieren GrovePi ni hardware. Tambien comprueban que el
modulo se pueda interpretar con la sintaxis de Python 3.5, la version de la
Raspberry Pi.
"""

import ast
import math
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from device.validacion import (
    HUMEDAD_MAX,
    HUMEDAD_MIN,
    TEMPERATURA_MAX_C,
    TEMPERATURA_MIN_C,
    crear_medicion,
    formatear_utc,
    validar_lectura,
    validar_medicion,
)

RUTA_MODULO = Path(__file__).resolve().parents[1] / "device" / "validacion.py"


class ValidacionLecturaTest(unittest.TestCase):
    def test_acepta_numeros_y_redondea_a_dos_decimales(self):
        self.assertEqual(validar_lectura(26, 65), (26.0, 65.0))
        self.assertEqual(validar_lectura(26.555, 65.234), (26.55, 65.23))

    def test_acepta_los_limites_del_sensor(self):
        self.assertEqual(
            validar_lectura(TEMPERATURA_MIN_C, HUMEDAD_MIN),
            (TEMPERATURA_MIN_C, HUMEDAD_MIN),
        )
        self.assertEqual(
            validar_lectura(TEMPERATURA_MAX_C, HUMEDAD_MAX),
            (TEMPERATURA_MAX_C, HUMEDAD_MAX),
        )

    def test_rechaza_tipos_y_numeros_no_finitos(self):
        casos = [
            (True, 50.0),
            ("26.5", 50.0),
            (None, 50.0),
            (25.0, False),
            (25.0, "50"),
            (math.nan, 50.0),
            (math.inf, 50.0),
            (25.0, -math.inf),
        ]

        for temperatura, humedad in casos:
            with self.subTest(temperatura=temperatura, humedad=humedad):
                with self.assertRaises(ValueError):
                    validar_lectura(temperatura, humedad)

    def test_rechaza_valores_fuera_de_rango(self):
        casos = [
            (-0.1, 50.0),
            (50.1, 50.0),
            (25.0, -0.1),
            (25.0, 100.1),
        ]

        for temperatura, humedad in casos:
            with self.subTest(temperatura=temperatura, humedad=humedad):
                with self.assertRaises(ValueError):
                    validar_lectura(temperatura, humedad)


class MedicionTest(unittest.TestCase):
    def test_crea_medicion_con_reloj_controlable_y_utc(self):
        medicion = crear_medicion(
            26.555,
            65.234,
            reloj=lambda: datetime(2026, 11, 27, 18, 0, 0),
        )

        self.assertEqual(
            medicion,
            {
                "temperatura": 26.55,
                "humedad": 65.23,
                "medida_en": "2026-11-27T18:00:00Z",
            },
        )

    def test_normaliza_una_zona_horaria_a_utc(self):
        zona = timezone(timedelta(hours=-5))
        instante = datetime(2026, 11, 27, 13, 0, 0, tzinfo=zona)

        self.assertEqual(formatear_utc(instante), "2026-11-27T18:00:00Z")
        self.assertEqual(
            crear_medicion(25.0, 50.0, reloj=lambda: instante)["medida_en"],
            "2026-11-27T18:00:00Z",
        )

    def test_fecha_sin_zona_se_interpreta_como_utc(self):
        medicion = crear_medicion(
            25.0,
            50.0,
            reloj=lambda: datetime(2026, 11, 27, 18, 0, 0),
        )

        self.assertEqual(medicion["medida_en"], "2026-11-27T18:00:00Z")

    def test_reloj_que_no_devuelve_datetime_falla(self):
        with self.assertRaises(TypeError):
            formatear_utc("2026-11-27T18:00:00Z")

    def test_crear_medicion_valida_los_valores(self):
        with self.assertRaises(ValueError):
            crear_medicion(50.1, 50.0, reloj=lambda: datetime.now(timezone.utc))


class ValidacionMedicionTest(unittest.TestCase):
    def test_acepta_y_normaliza_una_medicion_completa(self):
        medicion = {
            "temperatura": 26.555,
            "humedad": 65.234,
            "medida_en": "2026-11-27T13:00:00-05:00",
        }

        self.assertEqual(
            validar_medicion(medicion),
            {
                "temperatura": 26.55,
                "humedad": 65.23,
                "medida_en": "2026-11-27T18:00:00Z",
            },
        )

    def test_conserva_campos_extra_y_no_modifica_la_entrada(self):
        medicion = {
            "temperatura": 26.5,
            "humedad": 65.2,
            "medida_en": "2026-11-27T18:00:00.123456Z",
            "simulado": True,
            "unidades": {"temperatura": "°C", "humedad": "%"},
        }

        normalizada = validar_medicion(medicion)

        self.assertTrue(normalizada["simulado"])
        self.assertEqual(
            normalizada["unidades"],
            {"temperatura": "°C", "humedad": "%"},
        )
        self.assertEqual(normalizada["medida_en"], "2026-11-27T18:00:00Z")
        self.assertEqual(medicion["medida_en"], "2026-11-27T18:00:00.123456Z")
        self.assertIsNot(normalizada, medicion)

    def test_rechaza_cuerpo_que_no_es_objeto(self):
        for valor in (None, [], "medicion", 25.0):
            with self.subTest(valor=valor):
                with self.assertRaises(ValueError):
                    validar_medicion(valor)

    def test_rechaza_campos_obligatorios_faltantes(self):
        casos = [
            {},
            {"humedad": 50.0, "medida_en": "2026-11-27T18:00:00Z"},
            {"temperatura": 25.0, "medida_en": "2026-11-27T18:00:00Z"},
            {"temperatura": 25.0, "humedad": 50.0},
        ]

        for caso in casos:
            with self.subTest(caso=caso):
                with self.assertRaises(ValueError):
                    validar_medicion(caso)

    def test_rechaza_valores_y_fechas_invalidos(self):
        casos = [
            {"temperatura": 50.1},
            {"humedad": -0.1},
            {"medida_en": "2026-11-27T18:00:00"},
            {"medida_en": "no es una fecha"},
            {"medida_en": "2026-13-01T00:00:00Z"},
            {"medida_en": "2026-11-27T18:00:00+99:00"},
            {"medida_en": 123},
        ]

        for cambio in casos:
            medicion = {
                "temperatura": 25.0,
                "humedad": 50.0,
                "medida_en": "2026-11-27T18:00:00Z",
            }
            medicion.update(cambio)
            with self.subTest(cambio=cambio):
                with self.assertRaises(ValueError):
                    validar_medicion(medicion)


class CompatibilidadPython35Test(unittest.TestCase):
    def test_modulo_se_interpreta_con_sintaxis_de_python_35(self):
        codigo = RUTA_MODULO.read_text(encoding="utf-8")
        ast.parse(codigo, filename=str(RUTA_MODULO), feature_version=(3, 5))


if __name__ == "__main__":
    unittest.main()
