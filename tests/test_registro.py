"""Pruebas del registro en archivo de eventos de validacion (MDS-9 / MDS-21)."""

import ast
import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from device.registro import (
    RUTA_LOG_PREDETERMINADA,
    RegistroArchivo,
    ruta_log,
)

RUTA_MODULO = Path(__file__).resolve().parents[1] / "device" / "registro.py"


class RegistroArchivoTest(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.carpeta = Path(temporal.name)
        self.ruta = self.carpeta / "validacion.log"
        self.reloj = lambda: datetime(
            2026, 11, 27, 18, 0, 0, tzinfo=timezone.utc
        )

    def test_escribe_fecha_motivo_intento_y_recuperacion(self):
        registro = RegistroArchivo(self.ruta, reloj=self.reloj)

        registro.registrar("humedad fuera de rango", 2, "no")

        self.assertEqual(
            self.ruta.read_text(encoding="utf-8"),
            (
                "fecha=2026-11-27T18:00:00Z intento=2 "
                "motivo=humedad fuera de rango recuperacion=no\n"
            ),
        )

    def test_agrega_eventos_sin_sobrescribir(self):
        registro = RegistroArchivo(self.ruta, reloj=self.reloj)

        registro.registrar("lectura nula", 1, "no")
        registro.registrar("lectura nula", 2, "lectura valida")

        lineas = self.ruta.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lineas), 2)
        self.assertIn("intento=1", lineas[0])
        self.assertIn("recuperacion=no", lineas[0])
        self.assertIn("intento=2", lineas[1])
        self.assertIn("recuperacion=lectura valida", lineas[1])

    def test_crea_la_carpeta_del_log(self):
        ruta = self.carpeta / "logs" / "sensor.log"
        registro = RegistroArchivo(ruta, reloj=self.reloj)

        registro.registrar("muestra omitida", 3, "muestra omitida")

        self.assertTrue(ruta.is_file())

    def test_no_escribe_en_salida_estandar(self):
        registro = RegistroArchivo(self.ruta, reloj=self.reloj)
        salida = io.StringIO()
        errores = io.StringIO()

        with redirect_stdout(salida), redirect_stderr(errores):
            registro.registrar("lectura nula", 1, "no")

        self.assertEqual(salida.getvalue(), "")
        self.assertEqual(errores.getvalue(), "")
        self.assertTrue(self.ruta.is_file())

    def test_limpia_saltos_de_linea_del_motivo(self):
        registro = RegistroArchivo(self.ruta, reloj=self.reloj)

        registro.registrar("fallo\nsensor", 1, "no")

        lineas = self.ruta.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lineas), 1)
        self.assertIn("motivo=fallo sensor", lineas[0])

    def test_normaliza_la_fecha_a_utc(self):
        zona = timezone(timedelta(hours=-5))
        registro = RegistroArchivo(
            self.ruta,
            reloj=lambda: datetime(2026, 11, 27, 13, 0, 0, tzinfo=zona),
        )

        registro.registrar("lectura nula", 1, "no")

        self.assertIn(
            "fecha=2026-11-27T18:00:00Z",
            self.ruta.read_text(encoding="utf-8"),
        )

    def test_ruta_log_usa_el_argumento_o_la_variable_de_entorno(self):
        self.assertEqual(ruta_log(self.ruta), self.ruta)
        with mock.patch.dict(os.environ, {"LOG_PATH": str(self.ruta)}):
            self.assertEqual(ruta_log(), self.ruta)
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(ruta_log(), RUTA_LOG_PREDETERMINADA)

    def test_modulo_se_interpreta_con_sintaxis_de_python_35(self):
        codigo = RUTA_MODULO.read_text(encoding="utf-8")
        ast.parse(codigo, filename=str(RUTA_MODULO), feature_version=(3, 5))


if __name__ == "__main__":
    unittest.main()
