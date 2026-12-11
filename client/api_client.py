"""Cliente HTTP para consultar la ultima medicion del servidor Flask.

El endpoint :data:`URL_PREDETERMINADA` corresponde al contrato de la API REST
del proyecto. La URL puede cambiarse con el argumento ``url`` o con las
variables de entorno ``MEDICIONES_URL`` (URL completa) y ``SERVER_URL``
(URL base del servidor).
"""

from __future__ import annotations

import json
import math
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping

URL_PREDETERMINADA = "http://127.0.0.1:5000/mediciones/ultima"
RUTA_ULTIMA_MEDICION = "/mediciones/ultima"
TIMEOUT_PREDETERMINADO = 5.0


class ErrorConsulta(Exception):
    """Error base al consultar la ultima medicion."""


class SinMediciones(ErrorConsulta):
    """El servidor respondio 404: todavia no hay mediciones registradas."""


class ErrorConexion(ErrorConsulta):
    """No fue posible obtener una respuesta valida del servidor."""


@dataclass(frozen=True)
class UltimaMedicion:
    """Datos de la ultima medicion mostrados por la interfaz."""

    temperatura: float
    humedad: float
    medida_en: str

    @classmethod
    def desde_json(cls, datos: Any) -> "UltimaMedicion":
        """Valida el JSON recibido y construye la medicion."""
        if not isinstance(datos, dict):
            raise ErrorConexion("La respuesta del servidor no es un objeto JSON.")

        temperatura = cls._numero(datos, "temperatura")
        humedad = cls._numero(datos, "humedad")
        if not 0 <= humedad <= 100:
            raise ErrorConexion("La humedad recibida esta fuera del rango 0 a 100 %.")

        medida_en = datos.get("medida_en") or datos.get("recibida_en")
        if not isinstance(medida_en, str) or not medida_en.strip():
            raise ErrorConexion("La respuesta no incluye la fecha de la medicion.")

        return cls(
            temperatura=temperatura,
            humedad=humedad,
            medida_en=medida_en.strip(),
        )

    @staticmethod
    def _numero(datos: Mapping[str, Any], campo: str) -> float:
        valor = datos.get(campo)
        if isinstance(valor, bool) or not isinstance(valor, (int, float)):
            raise ErrorConexion(f"La respuesta no incluye un {campo} numerico valido.")
        numero = float(valor)
        if not math.isfinite(numero):
            raise ErrorConexion(f"El {campo} recibido no es un numero finito.")
        return numero


def normalizar_url(url: str) -> str:
    """Devuelve una URL http(s) que apunta al endpoint de la ultima medicion.

    Acepta tanto la URL completa como la URL base del servidor, por ejemplo
    ``http://127.0.0.1:5000``. Un valor vacio o un esquema no soportado
    producen ``ValueError`` antes de iniciar la interfaz.
    """
    texto = str(url).strip()
    if not texto:
        raise ValueError("La URL del servidor no puede estar vacia.")

    partes = urllib.parse.urlsplit(texto)
    if partes.scheme not in ("http", "https") or not partes.netloc:
        raise ValueError("La URL debe comenzar por http:// o https://.")

    texto = texto.rstrip("/")
    if not texto.endswith(RUTA_ULTIMA_MEDICION):
        texto += RUTA_ULTIMA_MEDICION
    return texto


def resolver_url(
    url: str | None = None,
    entorno: Mapping[str, str] | None = None,
) -> str:
    """Resuelve la URL efectiva a partir del argumento o del entorno."""
    if url is not None:
        return normalizar_url(url)

    variables = os.environ if entorno is None else entorno
    configurada = variables.get("MEDICIONES_URL")
    if configurada:
        return normalizar_url(configurada)

    servidor = variables.get("SERVER_URL")
    if servidor:
        return normalizar_url(servidor)

    return URL_PREDETERMINADA


def formatear_fecha_hora(valor: str) -> str:
    """Convierte una fecha ISO 8601 UTC a la hora local legible.

    Si el servidor envia un valor no reconocible se muestra tal cual para no
    ocultar la respuesta recibida.
    """
    texto = str(valor).strip()
    try:
        fecha = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    except ValueError:
        return texto

    if fecha.tzinfo is None:
        fecha = fecha.replace(tzinfo=timezone.utc)
    return fecha.astimezone().strftime("%Y-%m-%d %H:%M:%S")


class ClienteUltimaMedicion:
    """Consulta ``GET /mediciones/ultima`` mediante la biblioteca estandar."""

    def __init__(
        self,
        url: str = URL_PREDETERMINADA,
        timeout: float = TIMEOUT_PREDETERMINADO,
    ) -> None:
        if timeout <= 0:
            raise ValueError("El timeout debe ser mayor que cero.")
        self.url = normalizar_url(url)
        self.timeout = float(timeout)

    def consultar(self) -> UltimaMedicion:
        """Devuelve la ultima medicion o lanza un :class:`ErrorConsulta`."""
        solicitud = urllib.request.Request(
            self.url,
            headers={"Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(solicitud, timeout=self.timeout) as respuesta:
                estado = getattr(respuesta, "status", 200)
                if estado != 200:
                    raise ErrorConexion(
                        f"El servidor respondio con el estado HTTP {estado}."
                    )
                cuerpo = respuesta.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise SinMediciones("Aun no hay mediciones registradas.") from exc
            raise ErrorConexion(
                f"El servidor respondio con el estado HTTP {exc.code}."
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ErrorConexion(
                "No fue posible conectarse con el servidor."
            ) from exc

        try:
            datos = json.loads(cuerpo.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ErrorConexion("El servidor no devolvio un JSON valido.") from exc

        return UltimaMedicion.desde_json(datos)
