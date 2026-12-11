"""Consultas periodicas y manuales de la ultima medicion en segundo plano.

La interfaz Tkinter nunca llama directamente al servidor: :class:`MonitorUltimaMedicion`
ejecuta cada consulta en un hilo daemon y entrega el resultado mediante el
callback ``al_resultado``. La ventana encola ese resultado y lo aplica a los
widgets con ``root.after``, que es la unica forma segura de tocar Tkinter.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from enum import Enum
from typing import Callable

from client.api_client import (
    ErrorConexion,
    SinMediciones,
    UltimaMedicion,
)

INTERVALO_PREDETERMINADO = 7.0


class EstadoConsulta(Enum):
    """Resultado posible de una consulta al servidor."""

    OK = "ok"
    SIN_DATOS = "sin_datos"
    ERROR = "error"


@dataclass(frozen=True)
class ResultadoConsulta:
    """Resultado normalizado que consume la interfaz grafica."""

    estado: EstadoConsulta
    medicion: UltimaMedicion | None = None
    mensaje: str = ""


def consultar_una_vez(cliente) -> ResultadoConsulta:
    """Consulta el servidor y traduce los errores a un resultado mostrable."""
    try:
        medicion = cliente.consultar()
    except SinMediciones:
        return ResultadoConsulta(
            estado=EstadoConsulta.SIN_DATOS,
            mensaje="Aun no hay mediciones registradas en el servidor.",
        )
    except ErrorConexion as exc:
        return ResultadoConsulta(
            estado=EstadoConsulta.ERROR,
            mensaje=str(exc),
        )
    return ResultadoConsulta(estado=EstadoConsulta.OK, medicion=medicion)


class MonitorUltimaMedicion:
    """Coordina consultas manuales y periodicas sin bloquear la interfaz."""

    def __init__(
        self,
        cliente,
        intervalo_segundos: float = INTERVALO_PREDETERMINADO,
        al_resultado: Callable[[ResultadoConsulta], None] | None = None,
    ) -> None:
        if intervalo_segundos <= 0:
            raise ValueError("El intervalo debe ser mayor que cero.")
        self.cliente = cliente
        self.intervalo_segundos = float(intervalo_segundos)
        self.al_resultado = al_resultado or (lambda _resultado: None)
        self._detener = threading.Event()
        self._consulta_en_curso = threading.Lock()
        self._hilo_periodico: threading.Thread | None = None

    @property
    def consulta_en_curso(self) -> bool:
        """Indica si hay una consulta ejecutandose en este momento."""
        return self._consulta_en_curso.locked()

    def consultar_ahora(self) -> ResultadoConsulta:
        """Ejecuta una consulta en el hilo actual; util para pruebas o cierre."""
        return consultar_una_vez(self.cliente)

    def solicitar_actualizacion(self) -> bool:
        """Lanza una consulta manual en segundo plano.

        Devuelve ``False`` si ya hay otra consulta en curso para no solapar
        peticiones ni actualizar la ventana con respuestas fuera de orden.
        """
        if not self._consulta_en_curso.acquire(blocking=False):
            return False

        hilo = threading.Thread(
            target=self._ejecutar_consulta,
            name="consulta-ultima-medicion",
            daemon=True,
        )
        try:
            hilo.start()
        except RuntimeError:
            self._consulta_en_curso.release()
            raise
        return True

    def _ejecutar_consulta(self) -> None:
        try:
            self.al_resultado(self.consultar_ahora())
        finally:
            self._consulta_en_curso.release()

    def iniciar(self) -> None:
        """Inicia la consulta periodica; la primera se hace de inmediato."""
        if self._hilo_periodico is not None and self._hilo_periodico.is_alive():
            return
        self._detener.clear()
        self._hilo_periodico = threading.Thread(
            target=self._bucle_periodico,
            name="monitor-ultima-medicion",
            daemon=True,
        )
        self._hilo_periodico.start()

    def _bucle_periodico(self) -> None:
        while not self._detener.is_set():
            self.solicitar_actualizacion()
            if self._detener.wait(self.intervalo_segundos):
                return

    def detener(self) -> None:
        """Solicita terminar la consulta periodica."""
        self._detener.set()

    def esperar(self, timeout: float | None = None) -> None:
        """Espera el fin del hilo periodico (se usa en pruebas)."""
        if self._hilo_periodico is not None:
            self._hilo_periodico.join(timeout)
