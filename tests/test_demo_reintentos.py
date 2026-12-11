"""Pruebas de la secuencia reproducible de QA (MDS-9 / MDS-21)."""

import ast
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from device.demo_reintentos import main

RUTA_MODULO = (
    Path(__file__).resolve().parents[1] / "device" / "demo_reintentos.py"
)


class DemoReintentosTest(unittest.TestCase):
    def test_resumen_y_log_de_la_secuencia(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        ruta = Path(temporal.name) / "demo.log"
        salida = io.StringIO()

        with redirect_stdout(salida):
            codigo = main(["--log", str(ruta), "--espera", "0"])

        self.assertEqual(codigo, 0)
        texto = salida.getvalue()
        self.assertIn("Muestras intentadas: 4", texto)
        self.assertIn("Mediciones validas transmitidas: 3", texto)
        self.assertIn("Muestras omitidas: 1", texto)
        self.assertIn(
            "[(26.5, 65.2), (0.0, 0.0), (50.0, 100.0)]",
            texto,
        )

        lineas = ruta.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lineas), 8)
        self.assertTrue(
            any("recuperacion=lectura valida" in linea for linea in lineas)
        )
        self.assertTrue(
            any("recuperacion=muestra omitida" in linea for linea in lineas)
        )

    def test_modulo_se_interpreta_con_sintaxis_de_python_35(self):
        codigo = RUTA_MODULO.read_text(encoding="utf-8")
        ast.parse(codigo, filename=str(RUTA_MODULO), feature_version=(3, 5))


if __name__ == "__main__":
    unittest.main()
