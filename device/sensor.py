"""Lectura de temperatura y humedad con GrovePi (MDS-6 / MDS-16).

Hardware confirmado por Christopher:

* Kit Raspberry Pi 3 Model B, Raspbian 9 stretch, GrovePi+ v3.0 (I2C 0x04).
* Sensor Grove Temperature & Humidity v1.2 azul (DHT11).
* Lectura con ``grovepi.dht(puerto, tipo)`` usando ``tipo = 0``.
* Puerto digital D4 (``puerto = 4``), configurable con ``--pin``.

El modulo funciona con Python 3.5.3, la version instalada en la Pi: no usa
f-strings, dataclasses, anotaciones de variables ni otras funciones de
Python 3.6 o superior.

La adquisicion esta separada de la entrega:

* :class:`LectorGrovePi` encapsula el acceso a ``grovepi`` y permite inyectar
  un doble en las pruebas, sin instalar GrovePi en el PC.
* :func:`validar_lectura` y :func:`crear_medicion` convierten una lectura cruda
  al contrato JSON del proyecto (``temperatura``, ``humedad`` y ``medida_en``
  en UTC).
* :class:`Sensor` descarta la primera lectura por omision, porque puede ser
  inestable, y entrega las siguientes a un transporte.
* :class:`SalidaLocal` imprime una linea JSON con las unidades y, a partir de
  MDS-30, se puede inyectar un transporte HTTP sin cambiar la adquisicion.
"""

import argparse
import json
import math
import os
import sys
import time
from datetime import datetime, timezone

INTERVALO_PREDETERMINADO_SEGUNDOS = 10.0
TEMPERATURA_MIN_C = 0.0
TEMPERATURA_MAX_C = 50.0
HUMEDAD_MIN = 0.0
HUMEDAD_MAX = 100.0
PIN_DHT_PREDETERMINADO = 4
MODULO_DHT_PREDETERMINADO = 0
MODULO_DHT_AZUL = 0
MODULO_DHT_BLANCO = 1
UNIDADES = {"temperatura": "°C", "humedad": "%"}


def ahora_utc():
    """Instante actual con zona horaria UTC."""
    return datetime.now(timezone.utc)


def formatear_utc(instante):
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


def _numero(valor, campo):
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ValueError("{} debe ser un numero".format(campo))
    numero = float(valor)
    if not math.isfinite(numero):
        raise ValueError("{} debe ser un numero finito".format(campo))
    return numero


def validar_lectura(temperatura, humedad):
    """Valida y normaliza una lectura cruda del sensor.

    Rechaza booleanos, textos, numeros no finitos y valores fuera de los
    rangos del sensor. Devuelve los valores redondeados a dos decimales.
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


def crear_medicion(temperatura, humedad, reloj=None):
    """Construye una medicion valida con la fecha UTC de la lectura.

    El resultado contiene solo el contrato que espera el servidor:
    ``temperatura``, ``humedad`` y ``medida_en``. Las unidades se agregan al
    escribir la salida local para no alterar el cuerpo enviado a la API.
    """
    temperatura_c, humedad_relativa = validar_lectura(temperatura, humedad)
    instante = (reloj if reloj is not None else ahora_utc)()
    return {
        "temperatura": temperatura_c,
        "humedad": humedad_relativa,
        "medida_en": formatear_utc(instante),
    }


def cargar_grovepi():
    """Importa GrovePi solo cuando se va a usar el hardware."""
    try:
        import grovepi
    except ImportError as error:
        raise RuntimeError(
            "GrovePi no esta disponible; instale la biblioteca del kit en la "
            "Raspberry Pi o use un lector inyectado en las pruebas"
        ) from error
    return grovepi


def _validar_entero_no_negativo(valor, campo):
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 0:
        raise ValueError("{} debe ser un entero no negativo".format(campo))
    return valor


class LectorGrovePi(object):
    """Acceso al sensor real; el cargador se puede reemplazar en pruebas.

    ``pin`` es el puerto digital (D4 = 4) y ``modulo`` es el tipo de DHT:
    ``0`` para el sensor azul y ``1`` para el blanco. Para el kit confirmado
    se usa ``grovepi.dht(4, 0)``.
    """

    def __init__(
        self,
        pin=PIN_DHT_PREDETERMINADO,
        modulo=MODULO_DHT_PREDETERMINADO,
        cargador=None,
    ):
        self.pin = _validar_entero_no_negativo(pin, "pin")
        self.modulo = _validar_entero_no_negativo(modulo, "modulo")
        self._cargador = cargador if cargador is not None else cargar_grovepi

    def leer(self):
        """Devuelve ``(temperatura, humedad)`` sin validar los valores."""
        grovepi = self._cargador()
        valores = grovepi.dht(self.pin, self.modulo)
        if not isinstance(valores, (list, tuple)) or len(valores) != 2:
            raise ValueError(
                "grovepi.dht debe devolver [temperatura, humedad]"
            )
        return valores[0], valores[1]


def leer_sensor_grovepi(
    pin=PIN_DHT_PREDETERMINADO,
    modulo=MODULO_DHT_PREDETERMINADO,
    cargador=None,
):
    """Atajo para una lectura unica desde GrovePi.

    ``cargador`` permite inyectar un doble de la biblioteca en las pruebas.
    """
    return LectorGrovePi(pin, modulo, cargador).leer()


class Transporte(object):
    """Destino de las mediciones ya validadas (contrato informal)."""

    def enviar(self, medicion):
        """Entrega una medicion."""
        raise NotImplementedError


class SalidaLocal(object):
    """Transporte que escribe una linea JSON con unidades en un flujo."""

    def __init__(self, flujo=None):
        self.flujo = flujo if flujo is not None else sys.stdout

    def enviar(self, medicion):
        registro = {
            "temperatura": medicion["temperatura"],
            "humedad": medicion["humedad"],
            "unidades": {
                "temperatura": UNIDADES["temperatura"],
                "humedad": UNIDADES["humedad"],
            },
            "medida_en": medicion["medida_en"],
        }
        self.flujo.write(json.dumps(registro, ensure_ascii=False) + "\n")
        self.flujo.flush()


class Sensor(object):
    """Lee, valida y entrega mediciones del sensor de forma periodica."""

    def __init__(
        self,
        lector=None,
        pin=PIN_DHT_PREDETERMINADO,
        modulo=MODULO_DHT_PREDETERMINADO,
        intervalo_segundos=INTERVALO_PREDETERMINADO_SEGUNDOS,
        reloj=None,
        transporte=None,
        dormir=None,
        descartar_primera=True,
    ):
        intervalo = float(intervalo_segundos)
        if not math.isfinite(intervalo) or intervalo < 0:
            raise ValueError(
                "intervalo_segundos debe ser un numero finito no negativo"
            )

        self.pin = _validar_entero_no_negativo(pin, "pin")
        self.modulo = _validar_entero_no_negativo(modulo, "modulo")
        self.intervalo_segundos = intervalo
        self.descartar_primera = bool(descartar_primera)

        if lector is None:
            lector = LectorGrovePi(self.pin, self.modulo).leer
        self._lector = lector
        self._reloj = reloj if reloj is not None else ahora_utc
        self._transporte = transporte if transporte is not None else SalidaLocal()
        self._dormir = dormir if dormir is not None else time.sleep

    def leer(self):
        """Obtiene una lectura cruda, la valida y la marca en UTC."""
        crudo = self._lector()
        if not isinstance(crudo, (list, tuple)) or len(crudo) != 2:
            raise ValueError(
                "el lector debe devolver (temperatura, humedad)"
            )
        return crear_medicion(crudo[0], crudo[1], self._reloj)

    def _descartar_primera(self):
        """Consume la primera lectura, que puede ser inestable.

        Si esa lectura es invalida (por ejemplo ``NaN`` o fuera de rango) se
        ignora el error para que el muestreo continue con la siguiente.
        """
        try:
            self.leer()
        except ValueError:
            pass

    def ejecutar(self, cantidad=None):
        """Entrega ``cantidad`` mediciones; ``None`` se ejecuta continuamente.

        Con ``descartar_primera`` se consume una lectura antes de empezar a
        entregar. Espera ``intervalo_segundos`` entre muestras, salvo despues
        de la ultima. Con intervalo cero no se llama a ``dormir``.
        """
        if cantidad is not None and (
            isinstance(cantidad, bool)
            or not isinstance(cantidad, int)
            or cantidad < 0
        ):
            raise ValueError("cantidad debe ser un entero no negativo o None")

        if cantidad == 0:
            return 0
        if self.descartar_primera:
            self._descartar_primera()

        enviadas = 0
        while cantidad is None or enviadas < cantidad:
            self._transporte.enviar(self.leer())
            enviadas += 1
            if cantidad is None or enviadas < cantidad:
                if self.intervalo_segundos > 0:
                    self._dormir(self.intervalo_segundos)
        return enviadas


def intervalo_predeterminado():
    """Lee ``INTERVALO_SEGUNDOS`` o usa el valor predeterminado."""
    valor = os.environ.get("INTERVALO_SEGUNDOS")
    if valor is None or not valor.strip():
        return INTERVALO_PREDETERMINADO_SEGUNDOS
    try:
        return float(valor)
    except ValueError as error:
        raise ValueError("INTERVALO_SEGUNDOS debe ser numerico") from error


def _entero_no_negativo(texto):
    try:
        valor = int(texto)
    except ValueError as error:
        raise argparse.ArgumentTypeError("debe ser un entero") from error
    if valor < 0:
        raise argparse.ArgumentTypeError("debe ser un entero no negativo")
    return valor


def construir_parser():
    """Crea el analizador de argumentos del sensor real."""
    parser = argparse.ArgumentParser(
        description=(
            "Lee temperatura y humedad desde GrovePi y escribe cada medicion "
            "como una linea JSON. Requiere la biblioteca grovepi en la "
            "Raspberry Pi."
        )
    )
    parser.add_argument(
        "--pin",
        type=_entero_no_negativo,
        default=PIN_DHT_PREDETERMINADO,
        metavar="PUERTO",
        help=(
            "puerto digital del sensor; D4 corresponde a 4 "
            "(por defecto {})".format(PIN_DHT_PREDETERMINADO)
        ),
    )
    parser.add_argument(
        "--tipo",
        "--modulo",
        dest="modulo",
        type=_entero_no_negativo,
        default=MODULO_DHT_PREDETERMINADO,
        metavar="TIPO",
        help=(
            "tipo de DHT: 0 azul, 1 blanco "
            "(por defecto {})".format(MODULO_DHT_PREDETERMINADO)
        ),
    )
    parser.add_argument(
        "--cantidad",
        type=_entero_no_negativo,
        default=None,
        metavar="MUESTRAS",
        help=(
            "numero de muestras validas a entregar; por defecto se ejecuta "
            "continuamente"
        ),
    )
    parser.add_argument(
        "--intervalo",
        type=float,
        default=None,
        metavar="SEGUNDOS",
        help=(
            "espera entre muestras; por defecto INTERVALO_SEGUNDOS "
            "o {:g}".format(INTERVALO_PREDETERMINADO_SEGUNDOS)
        ),
    )
    parser.add_argument(
        "--sin-descartar-primera",
        dest="descartar_primera",
        action="store_false",
        help=(
            "conserva la primera lectura; por defecto se descarta porque "
            "puede ser inestable"
        ),
    )
    return parser


def main(argv=None):
    """Punto de entrada de ``python -m device.sensor``."""
    parser = construir_parser()
    argumentos = parser.parse_args(argv)
    try:
        intervalo = (
            argumentos.intervalo
            if argumentos.intervalo is not None
            else intervalo_predeterminado()
        )
        sensor = Sensor(
            pin=argumentos.pin,
            modulo=argumentos.modulo,
            intervalo_segundos=intervalo,
            descartar_primera=argumentos.descartar_primera,
        )
    except ValueError as error:
        parser.error(str(error))

    try:
        sensor.ejecutar(cantidad=argumentos.cantidad)
    except KeyboardInterrupt:
        return 130
    except (OSError, RuntimeError, ValueError) as error:
        print("Error del sensor: {}".format(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
