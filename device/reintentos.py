"""Reintentos acotados para lecturas invalidas del sensor (MDS-9 / MDS-20).

Un lector puede devolver ``None``, lanzar una excepcion o entregar valores que
no cumplen la validacion. :class:`SensorConReintentos` intenta leer de nuevo
un numero acotado de veces, espera entre intentos y, si se agotan, omite la
muestra para que el muestreo continue. Solo las mediciones validas llegan al
transporte.

El codigo es compatible con Python 3.5.3, la version de la Raspberry Pi: no
usa f-strings, dataclasses ni anotaciones de variables.
"""

import math
import time
from datetime import datetime, timezone

from device.validacion import crear_medicion, validar_medicion

INTENTOS_PREDETERMINADOS = 3
ESPERA_PREDETERMINADA_SEGUNDOS = 0.5


def _entero_positivo(valor, campo):
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 1:
        raise ValueError("{} debe ser un entero positivo".format(campo))
    return valor


def _espera_no_negativa(valor):
    espera = float(valor)
    if not math.isfinite(espera) or espera < 0:
        raise ValueError("espera_segundos debe ser un numero finito no negativo")
    return espera


def _describir_error(error):
    """Convierte una excepcion en un motivo corto y de una sola linea."""
    mensaje = str(error).strip()
    if isinstance(error, ValueError) and mensaje:
        return mensaje
    nombre = type(error).__name__
    return "{}: {}".format(nombre, mensaje) if mensaje else nombre


class SensorConReintentos(object):
    """Valida lecturas, reintenta las invalidas y omite las que se agotan.

    ``lector`` debe ser un invocable sin argumentos que devuelva
    ``(temperatura, humedad)`` o ``None``. ``reloj`` permite fijar la fecha de
    la medicion en las pruebas y ``registro`` puede ser cualquier objeto con
    ``registrar(motivo, intento, recuperacion)``, como
    :class:`device.registro.RegistroArchivo`.

    ``intentos`` cuenta el primer intento; ``espera_segundos`` es la pausa
    entre intentos fallidos y nunca se aplica despues del ultimo.
    """

    def __init__(
        self,
        lector,
        reloj=None,
        transporte=None,
        intentos=INTENTOS_PREDETERMINADOS,
        espera_segundos=ESPERA_PREDETERMINADA_SEGUNDOS,
        dormir=None,
        registro=None,
    ):
        if not callable(lector):
            raise ValueError("lector debe ser invocable")
        self._lector = lector
        self._reloj = reloj if reloj is not None else (
            lambda: datetime.now(timezone.utc)
        )
        self._transporte = transporte
        self.intentos = _entero_positivo(intentos, "intentos")
        self.espera_segundos = _espera_no_negativa(espera_segundos)
        self._dormir = dormir if dormir is not None else time.sleep
        self._registro = registro

    def _anotar(self, motivo, intento, recuperacion):
        if self._registro is not None:
            self._registro.registrar(motivo, intento, recuperacion)

    def _leer_crudo(self):
        crudo = self._lector()
        if crudo is None:
            raise ValueError("lectura nula")
        if not isinstance(crudo, (list, tuple)) or len(crudo) != 2:
            raise ValueError(
                "formato invalido: se esperaba (temperatura, humedad)"
            )
        return crear_medicion(crudo[0], crudo[1], self._reloj)

    def leer(self):
        """Devuelve una medicion valida o ``None`` si se agotan los intentos.

        Cada fallo se registra con su motivo e intento. Si un intento
        posterior es valido, se registra la recuperacion. Al agotarse, se
        registra la omision de la muestra.
        """
        motivo = None
        for intento in range(1, self.intentos + 1):
            try:
                medicion = self._leer_crudo()
            except Exception as error:
                motivo = _describir_error(error)
                if intento == self.intentos:
                    self._anotar(motivo, intento, "muestra omitida")
                else:
                    self._anotar(motivo, intento, "no")
                    if self.espera_segundos > 0:
                        self._dormir(self.espera_segundos)
                continue

            if motivo is not None:
                self._anotar(motivo, intento, "lectura valida")
            return medicion

        return None

    def ejecutar(self, cantidad=None):
        """Procesa ``cantidad`` muestras y entrega solo las validas.

        ``cantidad`` cuenta las muestras intentadas, no solo las entregadas;
        las muestras omitidas no detienen el recorrido. ``None`` se ejecuta
        continuamente. Devuelve cuantas mediciones validas se transmitieron.
        """
        if cantidad is not None and (
            isinstance(cantidad, bool)
            or not isinstance(cantidad, int)
            or cantidad < 0
        ):
            raise ValueError("cantidad debe ser un entero no negativo o None")
        if self._transporte is None:
            raise ValueError("se requiere un transporte para ejecutar")

        enviadas = 0
        procesadas = 0
        while cantidad is None or procesadas < cantidad:
            medicion = self.leer()
            procesadas += 1
            if medicion is not None:
                self._transporte.enviar(validar_medicion(medicion))
                enviadas += 1
        return enviadas
