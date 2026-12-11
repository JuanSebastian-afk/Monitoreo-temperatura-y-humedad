"""Pruebas del cliente HTTP de la ultima medicion, sin levantar el servidor."""

import json
import unittest
import urllib.error
from unittest import mock

from client import api_client


class RespuestaFalsa:
    """Respuesta minima compatible con el context manager de urlopen."""

    def __init__(self, cuerpo: bytes, status: int = 200) -> None:
        self.cuerpo = cuerpo
        self.status = status

    def read(self) -> bytes:
        return self.cuerpo

    def __enter__(self) -> "RespuestaFalsa":
        return self

    def __exit__(self, *_argumentos) -> bool:
        return False


def respuesta_json(datos: dict[str, object]) -> RespuestaFalsa:
    return RespuestaFalsa(json.dumps(datos).encode("utf-8"))


class ConsultarUltimaMedicionTest(unittest.TestCase):
    def test_http_200_devuelve_temperatura_humedad_y_fecha(self):
        respuesta = respuesta_json(
            {
                "id": 7,
                "temperatura": 26.5,
                "humedad": 65.2,
                "medida_en": "2026-11-27T18:00:00Z",
                "recibida_en": "2026-11-27T18:00:01Z",
            }
        )
        with mock.patch(
            "client.api_client.urllib.request.urlopen",
            return_value=respuesta,
        ) as urlopen:
            medicion = api_client.ClienteUltimaMedicion().consultar()

        self.assertEqual(medicion.temperatura, 26.5)
        self.assertEqual(medicion.humedad, 65.2)
        self.assertEqual(medicion.medida_en, "2026-11-27T18:00:00Z")
        solicitud = urlopen.call_args.args[0]
        self.assertEqual(solicitud.full_url, api_client.URL_PREDETERMINADA)
        self.assertEqual(solicitud.get_header("Accept"), "application/json")

    def test_http_404_indica_que_no_hay_mediciones(self):
        error = urllib.error.HTTPError(
            api_client.URL_PREDETERMINADA, 404, "Not Found", None, None
        )
        with mock.patch(
            "client.api_client.urllib.request.urlopen",
            side_effect=error,
        ):
            with self.assertRaises(api_client.SinMediciones):
                api_client.ClienteUltimaMedicion().consultar()

    def test_error_de_red_indica_error_de_conexion(self):
        with mock.patch(
            "client.api_client.urllib.request.urlopen",
            side_effect=urllib.error.URLError("sin red"),
        ):
            with self.assertRaises(api_client.ErrorConexion) as contexto:
                api_client.ClienteUltimaMedicion().consultar()

        self.assertIn("conectarse", str(contexto.exception))

    def test_http_500_indica_error_de_conexion(self):
        error = urllib.error.HTTPError(
            api_client.URL_PREDETERMINADA, 500, "Error interno", None, None
        )
        with mock.patch(
            "client.api_client.urllib.request.urlopen",
            side_effect=error,
        ):
            with self.assertRaises(api_client.ErrorConexion) as contexto:
                api_client.ClienteUltimaMedicion().consultar()

        self.assertIn("500", str(contexto.exception))

    def test_json_invalido_indica_error_de_conexion(self):
        with mock.patch(
            "client.api_client.urllib.request.urlopen",
            return_value=RespuestaFalsa(b"no es json"),
        ):
            with self.assertRaises(api_client.ErrorConexion):
                api_client.ClienteUltimaMedicion().consultar()

    def test_humedad_fuera_de_rango_se_rechaza(self):
        respuesta = respuesta_json(
            {
                "temperatura": 26.5,
                "humedad": 100.1,
                "medida_en": "2026-11-27T18:00:00Z",
            }
        )
        with mock.patch(
            "client.api_client.urllib.request.urlopen",
            return_value=respuesta,
        ):
            with self.assertRaises(api_client.ErrorConexion):
                api_client.ClienteUltimaMedicion().consultar()

    def test_respuesta_sin_fecha_se_rechaza(self):
        respuesta = respuesta_json({"temperatura": 26.5, "humedad": 65.2})
        with mock.patch(
            "client.api_client.urllib.request.urlopen",
            return_value=respuesta,
        ):
            with self.assertRaises(api_client.ErrorConexion):
                api_client.ClienteUltimaMedicion().consultar()


class ConfiguracionUrlTest(unittest.TestCase):
    def test_normaliza_url_base_y_conserva_url_completa(self):
        self.assertEqual(
            api_client.normalizar_url("http://127.0.0.1:5000"),
            api_client.URL_PREDETERMINADA,
        )
        self.assertEqual(
            api_client.normalizar_url("http://127.0.0.1:5000/"),
            api_client.URL_PREDETERMINADA,
        )
        self.assertEqual(
            api_client.normalizar_url("http://127.0.0.1:5000/mediciones/ultima/"),
            api_client.URL_PREDETERMINADA,
        )

    def test_rechaza_url_vacia_o_con_esquema_no_soportado(self):
        for valor in ("", "   ", "ftp://127.0.0.1/mediciones/ultima", "127.0.0.1"):
            with self.subTest(valor=valor):
                with self.assertRaises(ValueError):
                    api_client.normalizar_url(valor)

    def test_resuelve_argumento_mediciones_url_server_url_y_defecto(self):
        self.assertEqual(
            api_client.resolver_url(
                "http://10.0.0.5:9000",
                {"MEDICIONES_URL": "http://ignorada"},
            ),
            "http://10.0.0.5:9000/mediciones/ultima",
        )
        self.assertEqual(
            api_client.resolver_url(
                entorno={"MEDICIONES_URL": "http://10.0.0.6:5000/mediciones/ultima"}
            ),
            "http://10.0.0.6:5000/mediciones/ultima",
        )
        self.assertEqual(
            api_client.resolver_url(entorno={"SERVER_URL": "http://10.0.0.7:5000"}),
            "http://10.0.0.7:5000/mediciones/ultima",
        )
        self.assertEqual(api_client.resolver_url(entorno={}), api_client.URL_PREDETERMINADA)


if __name__ == "__main__":
    unittest.main()
