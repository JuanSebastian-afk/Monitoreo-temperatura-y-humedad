"""Pruebas del estado de conexión/vigencia (MDS-29, MDS-36).

Usa reloj controlado para verificar el comportamiento exacto del borde:
- edad < umbral  => vigente
- edad == umbral => desactualizada
- edad > umbral  => desactualizada
"""

from __future__ import annotations

import json
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from unittest import mock

from client import api_client
from client.api_client import ErrorConexionServidor, SinMediciones
from client.estado_conexion import (
    UMBRAL_VIGENCIA_SEGUNDOS,
    EstadoConexion,
    evaluar_desconexion,
    evaluar_lectura,
    evaluar_respuesta,
    evaluar_sin_mediciones,
)


class RespuestaFalsa:
    def __init__(self, datos: object, estado: int = 200) -> None:
        self.status = estado
        self._cuerpo = json.dumps(datos).encode("utf-8")

    def read(self) -> bytes:
        return self._cuerpo

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None


class EstadoConexionTest(unittest.TestCase):
    def test_lectura_vigente_muestra_hora_visible(self):
        ahora = datetime(2026, 12, 11, 18, 0, 30, tzinfo=timezone.utc)
        medicion = {
            "id": 1,
            "temperatura": 26.5,
            "humedad": 65.2,
            "medida_en": "2026-12-11T18:00:10Z",
            "recibida_en": "2026-12-11T18:00:11Z",
        }

        resultado = evaluar_respuesta(medicion, ahora)

        self.assertEqual(resultado.estado, EstadoConexion.VIGENTE)
        self.assertIsNotNone(resultado.lectura)
        self.assertEqual(resultado.lectura.medida_en, "2026-12-11T18:00:10Z")
        self.assertEqual(resultado.edad_segundos, 20)
        self.assertIn("vigente", resultado.mensaje.lower())

    def test_borde_justo_antes_del_umbral_es_vigente(self):
        medida = datetime(2026, 12, 11, 18, 0, 0, tzinfo=timezone.utc)
        ahora = medida + timedelta(seconds=UMBRAL_VIGENCIA_SEGUNDOS - 0.001)
        lectura = evaluar_respuesta(
            {"temperatura": 25.0, "humedad": 50.0, "medida_en": medida.isoformat().replace("+00:00", "Z")},
            ahora,
        ).lectura
        assert lectura is not None
        resultado = evaluar_lectura(lectura, ahora)

        self.assertEqual(resultado.estado, EstadoConexion.VIGENTE)
        self.assertLess(resultado.edad_segundos, UMBRAL_VIGENCIA_SEGUNDOS)

    def test_borde_igual_al_umbral_es_desactualizada(self):
        medida = datetime(2026, 12, 11, 18, 0, 0, tzinfo=timezone.utc)
        ahora = medida + timedelta(seconds=UMBRAL_VIGENCIA_SEGUNDOS)
        resultado = evaluar_respuesta(
            {"temperatura": 25.0, "humedad": 50.0, "medida_en": "2026-12-11T18:00:00Z"},
            ahora,
        )

        self.assertEqual(resultado.estado, EstadoConexion.DESACTUALIZADA)
        self.assertEqual(resultado.edad_segundos, 30)
        self.assertIsNotNone(resultado.lectura)

    def test_borde_despues_del_umbral_es_desactualizada(self):
        medida = datetime(2026, 12, 11, 18, 0, 0, tzinfo=timezone.utc)
        ahora = medida + timedelta(seconds=UMBRAL_VIGENCIA_SEGUNDOS + 0.001)
        resultado = evaluar_respuesta(
            {"temperatura": 25.0, "humedad": 50.0, "medida_en": "2026-12-11T18:00:00Z"},
            ahora,
        )

        self.assertEqual(resultado.estado, EstadoConexion.DESACTUALIZADA)
        self.assertGreater(resultado.edad_segundos, UMBRAL_VIGENCIA_SEGUNDOS)

    def test_umbral_configurable(self):
        ahora = datetime(2026, 12, 11, 18, 0, 45, tzinfo=timezone.utc)
        medicion = {"temperatura": 25.0, "humedad": 50.0, "medida_en": "2026-12-11T18:00:00Z"}

        vigente = evaluar_respuesta(medicion, ahora, umbral_segundos=60)
        antigua = evaluar_respuesta(medicion, ahora, umbral_segundos=30)

        self.assertEqual(vigente.estado, EstadoConexion.VIGENTE)
        self.assertEqual(antigua.estado, EstadoConexion.DESACTUALIZADA)

    def test_sin_mediciones_404_muestra_ausencia(self):
        resultado = evaluar_sin_mediciones()

        self.assertEqual(resultado.estado, EstadoConexion.SIN_MEDICIONES)
        self.assertIsNone(resultado.lectura)
        self.assertIn("no hay mediciones", resultado.mensaje.lower())

    def test_desconexion_sin_lectura_previa_muestra_ausencia(self):
        resultado = evaluar_desconexion(TimeoutError("timed out"), None)

        self.assertEqual(resultado.estado, EstadoConexion.SIN_MEDICIONES)
        self.assertIsNone(resultado.lectura)
        self.assertIn("no hay mediciones previas", resultado.mensaje.lower())
        self.assertIn("timed out", resultado.mensaje)

    def test_desconexion_con_lectura_previa_la_conserva_como_antigua(self):
        previa = evaluar_respuesta(
            {"temperatura": 22.0, "humedad": 55.0, "medida_en": "2026-12-11T17:59:00Z"},
            datetime(2026, 12, 11, 18, 0, 0, tzinfo=timezone.utc),
        ).lectura
        assert previa is not None

        resultado = evaluar_desconexion(
            urllib.error.URLError(ConnectionRefusedError("refused")),
            previa,
        )

        self.assertEqual(resultado.estado, EstadoConexion.DESCONECTADO)
        self.assertEqual(resultado.lectura, previa)
        self.assertIn("conserva", resultado.mensaje.lower())
        self.assertIn("antigua", resultado.mensaje.lower())

    def test_medida_en_se_interpreta_en_utc(self):
        # Misma lectura expresada con offset -05:00 equivale a 18:00:00Z.
        ahora = datetime(2026, 12, 11, 18, 0, 10, tzinfo=timezone.utc)
        resultado = evaluar_respuesta(
            {"temperatura": 26.0, "humedad": 60.0, "medida_en": "2026-12-11T13:00:00-05:00"},
            ahora,
        )

        self.assertEqual(resultado.estado, EstadoConexion.VIGENTE)
        self.assertEqual(resultado.edad_segundos, 10)


class ObtenerUltimaTest(unittest.TestCase):
    def test_obtener_ultima_devuelve_objeto(self):
        datos = {
            "id": 3,
            "temperatura": 27.0,
            "humedad": 70.0,
            "medida_en": "2026-11-27T18:00:10Z",
            "recibida_en": "2026-11-27T18:00:12Z",
        }
        with mock.patch.object(
            api_client.urllib.request,
            "urlopen",
            return_value=RespuestaFalsa(datos),
        ) as abrir:
            respuesta = api_client.obtener_ultima("http://servidor:5000/", timeout=2.0)

        self.assertEqual(respuesta, datos)
        self.assertEqual(
            abrir.call_args.args[0], "http://servidor:5000/mediciones/ultima"
        )
        self.assertEqual(abrir.call_args.kwargs["timeout"], 2.0)

    def test_obtener_ultima_404_lanza_sin_mediciones(self):
        error = urllib.error.HTTPError(
            "http://x/mediciones/ultima", 404, "Not Found", hdrs=None, fp=None
        )
        with mock.patch.object(api_client.urllib.request, "urlopen", side_effect=error):
            with self.assertRaises(SinMediciones):
                api_client.obtener_ultima("http://127.0.0.1:1", timeout=0.2)

    def test_obtener_ultima_timeout_lanza_error_conexion(self):
        with mock.patch.object(
            api_client.urllib.request,
            "urlopen",
            side_effect=TimeoutError("timed out"),
        ):
            with self.assertRaises(ErrorConexionServidor) as ctx:
                api_client.obtener_ultima("http://127.0.0.1:1", timeout=0.2)
        self.assertIn("timed out", str(ctx.exception))

    def test_obtener_ultima_desconexion_lanza_error_conexion(self):
        with mock.patch.object(
            api_client.urllib.request,
            "urlopen",
            side_effect=urllib.error.URLError(ConnectionRefusedError("refused")),
        ):
            with self.assertRaises(ErrorConexionServidor):
                api_client.obtener_ultima("http://127.0.0.1:1", timeout=0.2)


if __name__ == "__main__":
    unittest.main()
