"""Cliente HTTP del dispositivo para enviar mediciones al servidor Flask.

Este modulo se ejecuta en la Raspberry Pi con Python 3.5.3, por eso no usa
f-strings, anotaciones de variables, dataclasses ni otras funciones de 3.6+.

La URL base y el timeout se toman de los argumentos o de las variables de
entorno ``SERVER_URL`` (por defecto ``http://127.0.0.1:5000``) y
``TIMEOUT_SEGUNDOS`` (por defecto 5 s). El cuerpo del POST lleva solo
``temperatura``, ``humedad`` y ``medida_en``; campos de transporte como
``simulado`` o ``unidades`` se descartan.

El cliente esta pensado para reutilizarse en el lector real (``device/sensor.py``
de MDS-6): crear un :class:`ClienteHTTP` y llamar ``enviar`` por cada lectura.
"""

import logging
import math
import os

import requests

VARIABLE_SERVER_URL = "SERVER_URL"
VARIABLE_TIMEOUT = "TIMEOUT_SEGUNDOS"
SERVER_URL_PREDETERMINADA = "http://127.0.0.1:5000"
TIMEOUT_PREDETERMINADO_SEGUNDOS = 5.0
RUTA_MEDICIONES = "/mediciones"
CAMPOS_MEDICION = ("temperatura", "humedad", "medida_en")
TEMPERATURA_MIN_C = 0.0
TEMPERATURA_MAX_C = 50.0
HUMEDAD_MIN = 0.0
HUMEDAD_MAX = 100.0

registro = logging.getLogger(__name__)


class ResultadoEnvio(object):
    """Resultado de un intento de envio, sin lanzar excepciones de red.

    ``aceptada`` es verdadero solo cuando el servidor respondio 201.
    ``codigo_http`` conserva el estado recibido (o ``None`` si no hubo
    respuesta) y ``error`` explica el rechazo o el fallo de red.
    """

    def __init__(self, codigo_http=None, aceptada=False, error=None):
        self.codigo_http = codigo_http
        self.aceptada = aceptada
        self.error = error

    def __bool__(self):
        return self.aceptada

    def __repr__(self):
        return "ResultadoEnvio(codigo_http=%r, aceptada=%r, error=%r)" % (
            self.codigo_http,
            self.aceptada,
            self.error,
        )


def url_servidor(base_url=None):
    """Devuelve la URL base del servidor sin barra final."""
    valor = (
        base_url
        or os.environ.get(VARIABLE_SERVER_URL)
        or SERVER_URL_PREDETERMINADA
    )
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError("SERVER_URL debe ser una URL no vacia")
    return valor.strip().rstrip("/")


def timeout_segundos(valor=None):
    """Devuelve el timeout efectivo de la solicitud en segundos."""
    if valor is None:
        valor = os.environ.get(VARIABLE_TIMEOUT, TIMEOUT_PREDETERMINADO_SEGUNDOS)
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        raise ValueError("TIMEOUT_SEGUNDOS debe ser un numero") from None
    if not math.isfinite(numero) or numero <= 0:
        raise ValueError("el timeout debe ser un numero mayor que cero")
    return numero


def extraer_cuerpo(medicion):
    """Valida la lectura y devuelve solo los campos del contrato.

    Lanza :class:`ValueError` si falta un campo, si un valor no es finito o si
    esta fuera de los rangos aceptados por ``POST /mediciones``. Los campos
    adicionales (por ejemplo ``simulado``) no se envian al servidor.
    """
    if not isinstance(medicion, dict):
        raise ValueError("la medicion debe ser un objeto con los campos del contrato")

    faltantes = [campo for campo in CAMPOS_MEDICION if campo not in medicion]
    if faltantes:
        raise ValueError(
            "faltan campos obligatorios: " + ", ".join(faltantes)
        )

    temperatura = _numero(medicion["temperatura"], "temperatura")
    humedad = _numero(medicion["humedad"], "humedad")

    if not TEMPERATURA_MIN_C <= temperatura <= TEMPERATURA_MAX_C:
        raise ValueError(
            "temperatura debe estar entre %g y %g"
            % (TEMPERATURA_MIN_C, TEMPERATURA_MAX_C)
        )
    if not HUMEDAD_MIN <= humedad <= HUMEDAD_MAX:
        raise ValueError(
            "humedad debe estar entre %g y %g" % (HUMEDAD_MIN, HUMEDAD_MAX)
        )

    medida_en = medicion["medida_en"]
    if not isinstance(medida_en, str) or not medida_en.strip():
        raise ValueError("medida_en es obligatorio y debe ser una fecha ISO 8601")

    return {
        "temperatura": temperatura,
        "humedad": humedad,
        "medida_en": medida_en.strip(),
    }


class ClienteHTTP(object):
    """Transporte que envia mediciones a ``POST /mediciones``.

    Cumple el protocolo ``Transporte`` del simulador (``enviar(medicion)``).
    Los rechazos 400, los estados inesperados y los fallos de red o timeout se
    registran en el log y se devuelven en un :class:`ResultadoEnvio`; no
    interrumpen el siguiente ciclo de lectura.
    """

    def __init__(self, base_url=None, timeout=None, sesion=None):
        self.url = url_servidor(base_url) + RUTA_MEDICIONES
        self.timeout = timeout_segundos(timeout)
        self.sesion = sesion if sesion is not None else requests.Session()

    def enviar(self, medicion):
        """Envia una lectura y devuelve su :class:`ResultadoEnvio`."""
        try:
            cuerpo = extraer_cuerpo(medicion)
        except ValueError as error:
            registro.warning("Medicion no enviada: %s", error)
            return ResultadoEnvio(error=str(error))

        try:
            respuesta = self.sesion.post(
                self.url,
                json=cuerpo,
                timeout=self.timeout,
            )
        except requests.RequestException as error:
            registro.warning(
                "No se pudo enviar la medicion a %s: %s", self.url, error
            )
            return ResultadoEnvio(error="fallo de red o timeout: %s" % error)

        codigo = getattr(respuesta, "status_code", None)
        if codigo == 201:
            registro.info("Medicion aceptada por %s", self.url)
            return ResultadoEnvio(codigo_http=201, aceptada=True)

        detalle = _detalle_respuesta(respuesta)
        if codigo == 400:
            registro.warning(
                "El servidor rechazo la medicion (HTTP 400): %s", detalle
            )
        else:
            registro.warning(
                "El servidor respondio HTTP %s: %s", codigo, detalle
            )
        return ResultadoEnvio(codigo_http=codigo, error=detalle)


def _numero(valor, campo):
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ValueError("%s es obligatorio y debe ser numerico" % campo)
    numero = float(valor)
    if not math.isfinite(numero):
        raise ValueError("%s debe ser un numero finito" % campo)
    return numero


def _detalle_respuesta(respuesta):
    try:
        cuerpo = respuesta.json()
    except ValueError:
        cuerpo = None
    if isinstance(cuerpo, dict) and cuerpo.get("error"):
        return str(cuerpo["error"])
    texto = getattr(respuesta, "text", "")
    if texto:
        return texto[:200]
    return "respuesta HTTP %s" % getattr(respuesta, "status_code", "desconocida")
