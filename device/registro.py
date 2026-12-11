"""Registro en archivo de eventos de validacion (MDS-9 / MDS-21).

Escribe una linea por evento con fecha UTC, motivo, intento y recuperacion.
No usa ``print`` ni la salida estandar: el archivo se elige con el argumento
``ruta`` o con la variable de entorno ``LOG_PATH`` y, por defecto, es
``validacion_sensor.log`` en el directorio de trabajo.

El codigo es compatible con Python 3.5.3: no usa f-strings, dataclasses ni
anotaciones de variables.
"""

import os
from datetime import datetime, timezone
from pathlib import Path

from device.validacion import formatear_utc

VARIABLE_LOG_PATH = "LOG_PATH"
RUTA_LOG_PREDETERMINADA = Path("validacion_sensor.log")


def ruta_log(ruta=None):
    """Resuelve la ruta del log: argumento, ``LOG_PATH`` o valor por defecto."""
    if ruta is not None:
        return Path(ruta)
    configurada = os.environ.get(VARIABLE_LOG_PATH)
    if configurada:
        return Path(configurada)
    return RUTA_LOG_PREDETERMINADA


class RegistroArchivo(object):
    """Agrega eventos a un archivo de texto, creando su carpeta si hace falta."""

    def __init__(self, ruta=None, reloj=None):
        self.ruta = ruta_log(ruta)
        self._reloj = reloj if reloj is not None else (
            lambda: datetime.now(timezone.utc)
        )
        self.ruta.parent.mkdir(parents=True, exist_ok=True)

    def registrar(self, motivo, intento, recuperacion):
        """Escribe ``fecha``, ``motivo``, ``intento`` y ``recuperacion``."""
        fecha = formatear_utc(self._reloj())
        motivo_limpio = " ".join(str(motivo).split()) or "sin motivo"
        recuperacion_limpia = (
            " ".join(str(recuperacion).split()) or "sin estado"
        )
        linea = (
            "fecha={} intento={} motivo={} recuperacion={}\n".format(
                fecha,
                intento,
                motivo_limpio,
                recuperacion_limpia,
            )
        )
        with self.ruta.open("a", encoding="utf-8") as archivo:
            archivo.write(linea)
