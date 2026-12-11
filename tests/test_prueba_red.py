import io
import re
import unittest
from contextlib import redirect_stdout
from unittest import mock

from device.api_client import ResultadoEnvio
from device.prueba_red import construir_medicion, main


class MedicionTest(unittest.TestCase):
    def test_conserva_la_fecha_conocida_y_convierte_a_float(self):
        medicion = construir_medicion(27, 58, "2026-12-11T20:00:00Z")

        self.assertEqual(
            {
                "temperatura": 27.0,
                "humedad": 58.0,
                "medida_en": "2026-12-11T20:00:00Z",
            },
            medicion,
        )

    def test_genera_fecha_utc_cuando_no_se_indica(self):
        medicion = construir_medicion(27.0, 58.0)

        self.assertRegex(
            medicion["medida_en"],
            re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$"),
        )


class MainTest(unittest.TestCase):
    def _ejecutar(self, resultado):
        enviados = []

        class ClienteFalso:
            def enviar(self, medicion):
                enviados.append(medicion)
                return resultado

        salida = io.StringIO()
        with mock.patch("device.prueba_red.ClienteHTTP", ClienteFalso):
            with redirect_stdout(salida):
                codigo = main(
                    [
                        "--temperatura",
                        "27",
                        "--humedad",
                        "58",
                        "--medida-en",
                        "2026-12-11T20:00:00Z",
                    ]
                )

        return codigo, enviados, salida.getvalue()

    def test_envio_aceptado_termina_con_cero(self):
        codigo, enviados, salida = self._ejecutar(
            ResultadoEnvio(codigo_http=201, aceptada=True)
        )

        self.assertEqual(0, codigo)
        self.assertEqual(
            [
                {
                    "temperatura": 27.0,
                    "humedad": 58.0,
                    "medida_en": "2026-12-11T20:00:00Z",
                }
            ],
            enviados,
        )
        self.assertIn("ENVIADO ", salida)
        self.assertIn("RESULTADO aceptada=True codigo_http=201", salida)

    def test_envio_rechazado_termina_con_uno(self):
        codigo, enviados, salida = self._ejecutar(
            ResultadoEnvio(codigo_http=None, aceptada=False, error="timeout")
        )

        self.assertEqual(1, codigo)
        self.assertEqual(1, len(enviados))
        self.assertIn("RESULTADO aceptada=False codigo_http=None", salida)
        self.assertIn("error=timeout", salida)


if __name__ == "__main__":
    unittest.main()
