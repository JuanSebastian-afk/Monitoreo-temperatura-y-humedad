"""Validacion de lecturas de temperatura y humedad (MDS-9).

Este modulo concentra las reglas que debe cumplir una lectura antes de
convertirse en una medicion del contrato del proyecto. La adquisicion sigue a
cargo de ``device/sensor.py`` (MDS-6), de modo que la validacion se puede
probar y reutilizar sin GrovePi ni hardware.

El codigo es compatible con Python 3.5, la version instalada en la Raspberry
Pi: no usa f-strings, anotaciones de variables ni funciones de Python 3.6 o
superior. La validacion rechaza booleanos, textos, numeros no finitos y
valores fuera de los rangos del sensor; ademas normaliza las fechas a UTC con
sufijo ``Z``.
"""

import math
import re
from datetime import datetime, timedelta, timezone

TEMPERATURA_MIN_C = 0.0
TEMPERATURA_MAX_C = 50.0
HUMEDAD_MIN = 0.0
HUMEDAD_MAX = 100.0
CAMPOS_OBLIGATORIOS = ("temperatura", "humedad", "medida_en")

PATRON_FECHA = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2}):(\d{2})"
    r"(?:\.(\d{1,6}))?(Z|z|[+-]\d{2}:?\d{2})$"
)


def _numero(valor, campo):
    """Convierte a ``float`` un numero finito y rechaza otros tipos."""
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ValueError("{} debe ser un numero".format(campo))
    numero = float(valor)
    if not math.isfinite(numero):
        raise ValueError("{} debe ser un numero finito".format(campo))
    return numero


def validar_lectura(temperatura, humedad):
    """Valida y normaliza una lectura cruda del sensor.

    Devuelve la temperatura en °C y la humedad relativa en % redondeadas a dos
    decimales. Los limites son inclusivos y coinciden con el contrato del
    servidor y con la ficha del sensor.
    """
    temperatura_c = _numero(temperatura, "temperatura")
    humedad_relativa = _numero(humedad, "humedad")

    if not TEMPERATURA_MIN_C <= temperatura_c <= TEMPERATURA_MAX_C:
        raise ValueError(
            "temperatura debe estar entre {:g} y {:g} °C".format(
                TEMPERATURA_MIN_C,
                TEMPERATURA_MAX_C,
            )
        )
    if not HUMEDAD_MIN <= humedad_relativa <= HUMEDAD_MAX:
        raise ValueError(
            "humedad debe estar entre {:g} y {:g}".format(
                HUMEDAD_MIN,
                HUMEDAD_MAX,
            )
        )

    return round(temperatura_c, 2), round(humedad_relativa, 2)


def formatear_utc(instante):
    """Formatea un ``datetime`` como ISO 8601 UTC fijo, por ejemplo ``...Z``.

    Un ``datetime`` sin zona horaria se interpreta como UTC para que un reloj
    de pruebas sencillo siga siendo determinista. La salida siempre usa
    segundos, sin microsegundos, y termina en ``Z``.
    """
    if not isinstance(instante, datetime):
        raise TypeError("el reloj debe devolver un datetime")
    if instante.tzinfo is None:
        instante = instante.replace(tzinfo=timezone.utc)
    return instante.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _fecha_utc(valor, campo):
    """Valida una fecha ISO 8601 con zona horaria y la normaliza a UTC."""
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError(
            "{} es obligatorio y debe ser una fecha ISO 8601".format(campo)
        )

    coincidencia = PATRON_FECHA.match(valor.strip())
    if coincidencia is None:
        raise ValueError(
            "{} debe ser una fecha ISO 8601 con zona horaria".format(campo)
        )

    anio, mes, dia, hora, minuto, segundo, fraccion, zona = coincidencia.groups()
    microsegundo = int((fraccion or "0").ljust(6, "0"))

    try:
        if zona in ("Z", "z"):
            desplazamiento = timezone.utc
        else:
            signo = 1 if zona[0] == "+" else -1
            horas = int(zona[1:3])
            minutos = int(zona[-2:])
            desplazamiento = timezone(
                signo * timedelta(hours=horas, minutes=minutos)
            )
        instante = datetime(
            int(anio),
            int(mes),
            int(dia),
            int(hora),
            int(minuto),
            int(segundo),
            microsegundo,
            tzinfo=desplazamiento,
        )
    except ValueError as error:
        raise ValueError("{} no es una fecha valida".format(campo)) from error

    return formatear_utc(instante)


def crear_medicion(temperatura, humedad, reloj=None):
    """Construye una medicion valida con la fecha UTC de la lectura.

    El resultado contiene solo el contrato que espera el servidor:
    ``temperatura``, ``humedad`` y ``medida_en``. La validacion de los valores
    es identica a la de :func:`validar_lectura`.
    """
    temperatura_c, humedad_relativa = validar_lectura(temperatura, humedad)
    instante = (reloj or (lambda: datetime.now(timezone.utc)))()
    return {
        "temperatura": temperatura_c,
        "humedad": humedad_relativa,
        "medida_en": formatear_utc(instante),
    }


def validar_medicion(medicion):
    """Valida una medicion completa y devuelve una copia normalizada.

    Acepta los campos del contrato (``temperatura``, ``humedad`` y
    ``medida_en``) y conserva campos adicionales como ``simulado`` o
    ``unidades``. La entrada no se modifica.
    """
    if not isinstance(medicion, dict):
        raise ValueError("la medicion debe ser un objeto JSON")

    faltantes = [campo for campo in CAMPOS_OBLIGATORIOS if campo not in medicion]
    if faltantes:
        raise ValueError(
            "faltan campos obligatorios: " + ", ".join(faltantes)
        )

    temperatura, humedad = validar_lectura(
        medicion["temperatura"],
        medicion["humedad"],
    )
    normalizada = dict(medicion)
    normalizada["temperatura"] = temperatura
    normalizada["humedad"] = humedad
    normalizada["medida_en"] = _fecha_utc(medicion["medida_en"], "medida_en")
    return normalizada
