"""Monitor de la última medición con conservación de estado ante fallos.

Ejecuta la consulta, clasifica el resultado y conserva la última lectura
conocida cuando hay desconexión/timeout.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from client.api_client import SinMediciones, obtener_ultima
from client.estado_conexion import (
    UMBRAL_VIGENCIA_SEGUNDOS,
    Lectura,
    ResultadoEstado,
    evaluar_desconexion,
    evaluar_respuesta,
    evaluar_sin_mediciones,
)


def reloj_utc() -> datetime:
    """Reloj real en UTC (inyectable en pruebas)."""
    return datetime.now(timezone.utc)


class MonitorEstadoConexion:
    """Consulta la última medición y conserva la última lectura conocida."""

    def __init__(
        self,
        *,
        consultar: Callable[..., dict[str, Any]] = obtener_ultima,
        reloj: Callable[[], datetime] = reloj_utc,
        umbral_segundos: float = UMBRAL_VIGENCIA_SEGUNDOS,
        base_url: str | None = None,
        timeout: float | str | None = None,
    ) -> None:
        self._consultar = consultar
        self._reloj = reloj
        self._umbral_segundos = umbral_segundos
        self._base_url = base_url
        self._timeout = timeout
        self.ultima_lectura: Lectura | None = None

    def consultar_estado(self) -> ResultadoEstado:
        """Consulta el servidor y devuelve el estado para la interfaz."""
        try:
            datos = self._consultar(base_url=self._base_url, timeout=self._timeout)
        except SinMediciones:
            # Servidor disponible pero sin mediciones: no hay lectura que conservar.
            self.ultima_lectura = None
            return evaluar_sin_mediciones()
        except Exception as error:
            return evaluar_desconexion(error, self.ultima_lectura)

        resultado = evaluar_respuesta(
            datos,
            self._reloj(),
            umbral_segundos=self._umbral_segundos,
        )
        self.ultima_lectura = resultado.lectura
        return resultado
