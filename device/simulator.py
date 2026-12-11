"""Simulador de lecturas ambientales para desarrollar sin GrovePi.

Genera el mismo contenido JSON que el dispositivo (``temperatura``,
``humedad`` y ``medida_en`` en UTC) y lo entrega a un transporte. Por defecto
el transporte es la salida local, que agrega ``"simulado": true`` para no
confundir estas lecturas con datos reales.

La generacion y el transporte estan separados a proposito:

* :func:`generar_medicion` y :class:`Simulador` producen el diccionario del
  contrato.
* :class:`SalidaLocal` lo imprime como una linea JSON.
* Con ``--enviar`` se inyecta :class:`device.api_client.ClienteHTTP`, el mismo
  cliente que usara el lector real; no es necesario cambiar la generacion.

Cualquier integracion con el servidor debe apuntar a una base de prueba
(``db_path`` temporal o ``DB_PATH``), nunca a ``server/mediciones.db``.
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import random
import sys
import time
from datetime import datetime, timezone
from typing import Callable, Protocol, TextIO

INTERVALO_PREDETERMINADO_SEGUNDOS = 10.0
TEMPERATURA_MIN_C = 0.0
TEMPERATURA_MAX_C = 50.0
TEMPERATURA_SIMULADA_MIN_C = 18.0
TEMPERATURA_SIMULADA_MAX_C = 32.0
HUMEDAD_MIN = 0.0
HUMEDAD_MAX = 100.0
HUMEDAD_SIMULADA_MIN = 35.0
HUMEDAD_SIMULADA_MAX = 85.0

Reloj = Callable[[], datetime]
Medicion = dict[str, object]


def ahora_utc() -> datetime:
    """Instante actual con zona horaria UTC."""
    return datetime.now(timezone.utc)


def formatear_utc(instante: datetime) -> str:
    """Formatea una fecha como ISO 8601 UTC fijo, por ejemplo ``...Z``.

    Un ``datetime`` sin zona horaria se interpreta como UTC para que un reloj
    de pruebas sencillo siga siendo determinista. La salida siempre usa
    segundos, sin microsegundos, y termina en ``Z``.
    """
    if not isinstance(instante, datetime):
        raise TypeError("el reloj debe devolver un datetime")
    if instante.tzinfo is None:
        instante = instante.replace(tzinfo=timezone.utc)
    return instante.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def generar_medicion(
    aleatorio: random.Random,
    reloj: Reloj | None = None,
) -> Medicion:
    """Genera una lectura sintetica con el contrato JSON del dispositivo.

    ``aleatorio`` controla la reproducibilidad y ``reloj`` permite fijar o
    avanzar el instante de cada muestra. El resultado no incluye campos de
    transporte, solo ``temperatura``, ``humedad`` y ``medida_en``.
    """
    instante = (reloj or ahora_utc)()
    return {
        "temperatura": round(
            aleatorio.uniform(TEMPERATURA_SIMULADA_MIN_C, TEMPERATURA_SIMULADA_MAX_C),
            2,
        ),
        "humedad": round(
            aleatorio.uniform(HUMEDAD_SIMULADA_MIN, HUMEDAD_SIMULADA_MAX),
            2,
        ),
        "medida_en": formatear_utc(instante),
    }


class Transporte(Protocol):
    """Destino de las mediciones generadas."""

    def enviar(self, medicion: Medicion) -> None:
        """Entrega una medicion ya generada."""


class SalidaLocal:
    """Transporte que escribe una linea JSON en un flujo de texto."""

    def __init__(self, flujo: TextIO | None = None) -> None:
        self.flujo = flujo if flujo is not None else sys.stdout

    def enviar(self, medicion: Medicion) -> None:
        registro = {"simulado": True, **medicion}
        self.flujo.write(json.dumps(registro, ensure_ascii=False) + "\n")
        self.flujo.flush()


class Simulador:
    """Genera y entrega lecturas sinteticas de temperatura y humedad."""

    def __init__(
        self,
        semilla: int | None = None,
        intervalo_segundos: float = INTERVALO_PREDETERMINADO_SEGUNDOS,
        reloj: Reloj | None = None,
        transporte: Transporte | None = None,
        dormir: Callable[[float], None] | None = None,
    ) -> None:
        intervalo = float(intervalo_segundos)
        if not math.isfinite(intervalo) or intervalo < 0:
            raise ValueError(
                "intervalo_segundos debe ser un numero finito no negativo"
            )

        self.semilla = semilla
        self.intervalo_segundos = intervalo
        self._aleatorio = random.Random(semilla)
        self._reloj = reloj if reloj is not None else ahora_utc
        self._transporte = transporte if transporte is not None else SalidaLocal()
        self._dormir = dormir if dormir is not None else time.sleep

    def generar(self) -> Medicion:
        """Produce la siguiente medicion sin entregarla."""
        return generar_medicion(self._aleatorio, self._reloj)

    def ejecutar(self, cantidad: int | None = None) -> int:
        """Genera y entrega ``cantidad`` muestras; ``None`` es continuo.

        Espera ``intervalo_segundos`` entre muestras, salvo despues de la
        ultima. Con intervalo cero no se llama a ``dormir``.
        """
        if cantidad is not None and (
            isinstance(cantidad, bool)
            or not isinstance(cantidad, int)
            or cantidad < 0
        ):
            raise ValueError("cantidad debe ser un entero no negativo o None")

        enviadas = 0
        while cantidad is None or enviadas < cantidad:
            self._transporte.enviar(self.generar())
            enviadas += 1
            if cantidad is None or enviadas < cantidad:
                if self.intervalo_segundos > 0:
                    self._dormir(self.intervalo_segundos)
        return enviadas


def intervalo_predeterminado() -> float:
    """Lee ``INTERVALO_SEGUNDOS`` o usa el valor predeterminado."""
    valor = os.environ.get("INTERVALO_SEGUNDOS")
    if valor is None or not valor.strip():
        return INTERVALO_PREDETERMINADO_SEGUNDOS
    try:
        return float(valor)
    except ValueError as error:
        raise ValueError("INTERVALO_SEGUNDOS debe ser numerico") from error


def _entero_no_negativo(texto: str) -> int:
    try:
        valor = int(texto)
    except ValueError as error:
        raise argparse.ArgumentTypeError("debe ser un entero") from error
    if valor < 0:
        raise argparse.ArgumentTypeError("debe ser un entero no negativo")
    return valor


def construir_parser() -> argparse.ArgumentParser:
    """Crea el analizador de argumentos del simulador."""
    parser = argparse.ArgumentParser(
        description=(
            "Genera lecturas simuladas de temperatura y humedad en JSON. "
            "No requiere GrovePi ni hardware."
        )
    )
    parser.add_argument(
        "--semilla",
        type=int,
        default=None,
        help="semilla para reproducir la misma secuencia de lecturas",
    )
    parser.add_argument(
        "--cantidad",
        type=_entero_no_negativo,
        default=None,
        metavar="MUESTRAS",
        help="numero finito de muestras; por defecto se ejecuta continuamente",
    )
    parser.add_argument(
        "--intervalo",
        type=float,
        default=None,
        metavar="SEGUNDOS",
        help=(
            "espera entre muestras; por defecto INTERVALO_SEGUNDOS "
            f"o {INTERVALO_PREDETERMINADO_SEGUNDOS:g}"
        ),
    )
    parser.add_argument(
        "--enviar",
        action="store_true",
        help=(
            "envia cada muestra a POST /mediciones con device.api_client; "
            "usa SERVER_URL y TIMEOUT_SEGUNDOS"
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Punto de entrada de ``python -m device.simulator``."""
    parser = construir_parser()
    argumentos = parser.parse_args(argv)
    transporte = None
    if argumentos.enviar:
        try:
            from device.api_client import ClienteHTTP

            transporte = ClienteHTTP()
        except (ImportError, ValueError) as error:
            parser.error("no se pudo configurar el envio HTTP: %s" % error)
        logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    try:
        intervalo = (
            argumentos.intervalo
            if argumentos.intervalo is not None
            else intervalo_predeterminado()
        )
        simulador = Simulador(
            semilla=argumentos.semilla,
            intervalo_segundos=intervalo,
            transporte=transporte,
        )
    except ValueError as error:
        parser.error(str(error))

    try:
        simulador.ejecutar(cantidad=argumentos.cantidad)
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
