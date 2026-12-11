<<<<<<< HEAD
﻿"""Cliente HTTP del historial de mediciones.

La URL y el timeout se pueden pasar como argumento o configurar con las
variables de entorno ``SERVER_URL`` y ``TIMEOUT_SEGUNDOS``. La vista Tkinter
reutiliza exactamente esta configuracion.
=======
"""Clientes HTTP para consultar mediciones al servidor Flask.

La URL y el timeout se pueden pasar como argumento o configurar con las
variables de entorno ``SERVER_URL`` y ``TIMEOUT_SEGUNDOS``.
>>>>>>> 38b15e0c22c9bb5853106fb13a521d81122840ed
"""

from __future__ import annotations

import json
import math
import os
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterable, Mapping
from datetime import datetime, timezone, tzinfo
from typing import Any

VARIABLE_SERVER_URL = "SERVER_URL"
VARIABLE_TIMEOUT = "TIMEOUT_SEGUNDOS"
SERVER_URL_PREDETERMINADA = "http://127.0.0.1:5000"
TIMEOUT_PREDETERMINADO = 5.0
RUTA_HISTORIAL = "/mediciones"
RUTA_ULTIMA = "/mediciones/ultima"
FORMATO_FECHA_LOCAL = "%Y-%m-%d %H:%M:%S"


class ErrorHistorial(Exception):
    """Falla al consultar o interpretar el historial remoto."""


class ErrorConexionServidor(ErrorHistorial):
    """No fue posible conectarse al servidor o interpretar su respuesta."""


class SinMediciones(ErrorHistorial):
    """El servidor respondió 404: no hay mediciones registradas."""


def url_servidor(base_url: str | None = None) -> str:
    """Devuelve la URL base del servidor sin barra final."""
    valor = (
        base_url
        or os.environ.get(VARIABLE_SERVER_URL)
        or SERVER_URL_PREDETERMINADA
    )
    return valor.rstrip("/")


def timeout_segundos(timeout: float | str | None = None) -> float:
    """Devuelve el timeout efectivo de la solicitud en segundos."""
    if timeout is None:
        timeout = os.environ.get(VARIABLE_TIMEOUT, TIMEOUT_PREDETERMINADO)
    try:
        valor = float(timeout)
    except (TypeError, ValueError) as error:
        raise ErrorHistorial("TIMEOUT_SEGUNDOS debe ser un numero") from error
    if not math.isfinite(valor) or valor <= 0:
        raise ErrorHistorial("el timeout debe ser un numero mayor que cero")
    return valor


def obtener_historial(
    base_url: str | None = None,
    timeout: float | str | None = None,
    desde: str | None = None,
    hasta: str | None = None,
) -> list[dict[str, Any]]:
    """Consulta ``GET /mediciones`` y devuelve la lista JSON del servidor.

    ``desde`` y ``hasta`` son opcionales (AAAA-MM-DD). Si vienen vacios o con
    solo espacios, se omiten para no enviar un filtro invalido.
    """
    url = url_servidor(base_url) + RUTA_HISTORIAL
    parametros = {}
    if desde is not None and str(desde).strip():
        parametros["desde"] = str(desde).strip()
    if hasta is not None and str(hasta).strip():
        parametros["hasta"] = str(hasta).strip()
    if parametros:
        url = url + "?" + urllib.parse.urlencode(parametros)
    tiempo = timeout_segundos(timeout)

    try:
        with urllib.request.urlopen(url, timeout=tiempo) as respuesta:
            estado = getattr(respuesta, "status", 200)
            if estado != 200:
                raise ErrorHistorial(f"el servidor respondio HTTP {estado}")
            cuerpo = json.loads(respuesta.read().decode("utf-8"))
    except ErrorHistorial:
        raise
    except urllib.error.HTTPError as error:
        raise ErrorHistorial(f"el servidor respondio HTTP {error.code}") from error
    except (urllib.error.URLError, TimeoutError) as error:
        motivo = getattr(error, "reason", error)
        raise ErrorHistorial(
            f"no se pudo conectar con {url} ({motivo})"
        ) from error
    except (OSError, UnicodeDecodeError, ValueError) as error:
        raise ErrorHistorial(f"respuesta invalida del servidor: {error}") from error

    if not isinstance(cuerpo, list):
        raise ErrorHistorial(
            "la respuesta del servidor no es una lista de mediciones"
        )
    return cuerpo


def obtener_ultima(
    base_url: str | None = None,
    timeout: float | str | None = None,
) -> dict[str, Any]:
    """Consulta ``GET /mediciones/ultima`` y devuelve el objeto JSON.

    Lanza :class:`SinMediciones` ante 404, o :class:`ErrorConexionServidor`
    ante desconexión/timeout/respuesta inválida.
    """
    url = url_servidor(base_url) + RUTA_ULTIMA
    tiempo = timeout_segundos(timeout)

    try:
        with urllib.request.urlopen(url, timeout=tiempo) as respuesta:
            estado = getattr(respuesta, "status", 200)
            if estado != 200:
                raise ErrorConexionServidor(f"el servidor respondió HTTP {estado}")
            cuerpo = json.loads(respuesta.read().decode("utf-8"))
    except (SinMediciones, ErrorConexionServidor, ErrorHistorial):
        raise
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise SinMediciones("no hay mediciones registradas") from error
        raise ErrorConexionServidor(
            f"el servidor respondió HTTP {error.code}"
        ) from error
    except (urllib.error.URLError, TimeoutError) as error:
        motivo = getattr(error, "reason", error)
        raise ErrorConexionServidor(
            f"no se pudo conectar con {url} ({motivo})"
        ) from error
    except (OSError, UnicodeDecodeError, ValueError) as error:
        raise ErrorConexionServidor(
            f"respuesta inválida del servidor: {error}"
        ) from error

    if not isinstance(cuerpo, dict):
        raise ErrorConexionServidor(
            "la respuesta del servidor no es un objeto de medición"
        )
    return cuerpo


def preparar_filas(
    mediciones: Iterable[Mapping[str, Any]],
    zona_horaria: tzinfo | None = None,
) -> list[dict[str, Any]]:
    """Convierte la respuesta del servidor en filas para la tabla.

    Ordena cronologicamente por ``medida_en`` y desempata por ``id``. Las
    fechas se presentan en la zona horaria local, salvo que se indique otra
    zona (util para pruebas deterministas).
    """
    filas: list[dict[str, Any]] = []
    for medicion in mediciones:
        if not isinstance(medicion, Mapping):
            raise ErrorHistorial("una medicion de la respuesta no es un objeto")
        try:
            instante = _fecha_utc(medicion["medida_en"])
            temperatura = _numero(medicion["temperatura"], "temperatura")
            humedad = _numero(medicion["humedad"], "humedad")
        except (KeyError, ValueError) as error:
            raise ErrorHistorial(
                "una medicion de la respuesta tiene formato invalido"
            ) from error

        filas.append(
            {
                "id": medicion.get("id"),
                "instante": instante,
                "fecha_local": instante.astimezone(zona_horaria).strftime(
                    FORMATO_FECHA_LOCAL
                ),
                "temperatura": temperatura,
                "humedad": humedad,
            }
        )

    filas.sort(key=lambda fila: (fila["instante"], _clave_id(fila["id"])))
    return filas


def formatear_fecha_local(
    medida_en: str,
    zona_horaria: tzinfo | None = None,
) -> str:
    """Convierte una fecha ISO 8601 UTC a texto de fecha y hora local."""
    return _fecha_utc(medida_en).astimezone(zona_horaria).strftime(
        FORMATO_FECHA_LOCAL
    )


def _fecha_utc(valor: object) -> datetime:
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError("medida_en debe ser una fecha ISO 8601")
    texto = valor.strip()
    if texto.endswith(("Z", "z")):
        texto = texto[:-1] + "+00:00"
    instante = datetime.fromisoformat(texto)
    if instante.tzinfo is None:
        raise ValueError("medida_en debe incluir zona horaria")
    return instante.astimezone(timezone.utc)


def _numero(valor: object, campo: str) -> float:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ValueError(f"{campo} debe ser numerico")
    numero = float(valor)
    if not math.isfinite(numero):
        raise ValueError(f"{campo} debe ser un numero finito")
    return numero


def _clave_id(valor: object) -> int:
    if isinstance(valor, bool) or not isinstance(valor, int):
        return 0
    return valor
