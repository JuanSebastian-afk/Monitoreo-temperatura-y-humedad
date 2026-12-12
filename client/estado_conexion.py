"""Clasificación del estado de conexión y vigencia de la última medición.

Reglas (MDS-29):
- ``medida_en`` se interpreta en UTC.
- El umbral es configurable; por defecto son 30 segundos para un muestreo de
  10 segundos.
- Borde: una lectura es vigente cuando su edad es estrictamente menor que el
  umbral (``edad < umbral``). Si la edad es igual o mayor al umbral, la
  lectura se considera desactualizada.
- Ante desconexión/timeout se conserva la última lectura conocida y se marca
  como antigua. Si jamás hubo datos, se muestra ausencia.
- Un 404 indica servidor disponible pero sin mediciones registradas.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping

UMBRAL_VIGENCIA_SEGUNDOS = 30.0


class EstadoConexion:
    """Nombres de estado mostrables por la interfaz."""

    VIGENTE = "vigente"
    SIN_MEDICIONES = "sin_mediciones"
    DESCONECTADO = "desconectado"
    DESACTUALIZADA = "desactualizada"


@dataclass(frozen=True)
class Lectura:
    """Última medición conocida, normalizada para la vista."""

    temperatura: float
    humedad: float
    medida_en: str
    medida_en_utc: datetime

    @classmethod
    def desde_respuesta(cls, datos: Mapping[str, Any]) -> "Lectura":
        if not isinstance(datos, Mapping):
            raise ValueError("la medición debe ser un objeto")
        medida_en = datos.get("medida_en")
        if not isinstance(medida_en, str) or not medida_en.strip():
            raise ValueError("medida_en es obligatorio")
        return cls(
            temperatura=_numero(datos.get("temperatura"), "temperatura"),
            humedad=_numero(datos.get("humedad"), "humedad"),
            medida_en=medida_en.strip(),
            medida_en_utc=_fecha_utc(medida_en),
        )


@dataclass(frozen=True)
class ResultadoEstado:
    """Estado calculado para la interfaz."""

    estado: str
    mensaje: str
    lectura: Lectura | None
    edad_segundos: float | None = None


def evaluar_respuesta(
    datos: Mapping[str, Any],
    ahora_utc: datetime,
    *,
    umbral_segundos: float = UMBRAL_VIGENCIA_SEGUNDOS,
) -> ResultadoEstado:
    """Clasifica una respuesta 200 con la última medición."""
    lectura = Lectura.desde_respuesta(datos)
    return evaluar_lectura(lectura, ahora_utc, umbral_segundos=umbral_segundos)


def evaluar_lectura(
    lectura: Lectura,
    ahora_utc: datetime,
    *,
    umbral_segundos: float = UMBRAL_VIGENCIA_SEGUNDOS,
) -> ResultadoEstado:
    """Clasifica una lectura según su edad respecto al umbral."""
    umbral = _validar_umbral(umbral_segundos)
    ahora = _asegurar_utc(ahora_utc, "ahora_utc")
    edad = (ahora - lectura.medida_en_utc).total_seconds()
    if edad < umbral:
        return ResultadoEstado(
            estado=EstadoConexion.VIGENTE,
            mensaje="Lectura vigente.",
            lectura=lectura,
            edad_segundos=edad,
        )
    return ResultadoEstado(
        estado=EstadoConexion.DESACTUALIZADA,
        mensaje="Lectura desactualizada: supera el umbral de vigencia.",
        lectura=lectura,
        edad_segundos=edad,
    )


def evaluar_sin_mediciones() -> ResultadoEstado:
    """Estado para 404: servidor disponible, pero sin mediciones."""
    return ResultadoEstado(
        estado=EstadoConexion.SIN_MEDICIONES,
        mensaje="Servidor disponible, pero no hay mediciones registradas.",
        lectura=None,
    )


def evaluar_desconexion(
    error: Exception,
    ultima_lectura: Lectura | None,
) -> ResultadoEstado:
    """Estado para timeout/desconexión conservando la última lectura conocida."""
    detalle = str(error).strip() or "error de conexión"
    if ultima_lectura is None:
        return ResultadoEstado(
            estado=EstadoConexion.SIN_MEDICIONES,
            mensaje=(
                "No se pudo conectar con el servidor y no hay mediciones previas. "
                f"Detalle: {detalle}"
            ),
            lectura=None,
        )
    return ResultadoEstado(
        estado=EstadoConexion.DESCONECTADO,
        mensaje=(
            "Sin conexión con el servidor. Se conserva la última lectura conocida "
            f"y se marca como antigua. Detalle: {detalle}"
        ),
        lectura=ultima_lectura,
    )


def _validar_umbral(valor: float) -> float:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ValueError("el umbral debe ser numérico")
    umbral = float(valor)
    if not math.isfinite(umbral) or umbral <= 0:
        raise ValueError("el umbral debe ser mayor que cero")
    return umbral


def _asegurar_utc(valor: datetime, campo: str) -> datetime:
    if not isinstance(valor, datetime):
        raise ValueError(f"{campo} debe ser datetime")
    if valor.tzinfo is None:
        raise ValueError(f"{campo} debe incluir zona horaria")
    return valor.astimezone(timezone.utc)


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
        raise ValueError(f"{campo} debe ser numérico")
    numero = float(valor)
    if not math.isfinite(numero):
        raise ValueError(f"{campo} debe ser un número finito")
    return numero
