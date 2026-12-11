"""Emisor minimo para verificar la red local del dispositivo (MDS-32).

Este comando no reemplaza al lector real: permite comprobar que la Pi alcanza
el Flask del PC, que ``POST /mediciones`` responde 201 y que el servidor
guarda la misma lectura y ``medida_en``. Usa el mismo ``ClienteHTTP`` que el
lector para no duplicar la logica de transporte.

El codigo es compatible con Python 3.5.3: no usa f-strings, anotaciones de
variables, dataclasses ni funciones de 3.6+.
"""

import argparse
import json
import sys
from datetime import datetime, timezone

from device.api_client import ClienteHTTP

TEMPERATURA_PREDETERMINADA_C = 27.0
HUMEDAD_PREDETERMINADA = 58.0


def ahora_utc():
    """Devuelve el instante actual como texto ISO 8601 UTC con sufijo Z."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def construir_medicion(temperatura, humedad, medida_en=None):
    """Construye el cuerpo del contrato a partir de valores ya conocidos."""
    return {
        "temperatura": float(temperatura),
        "humedad": float(humedad),
        "medida_en": medida_en if medida_en else ahora_utc(),
    }


def construir_parser():
    """Crea el analizador de argumentos del emisor de prueba."""
    parser = argparse.ArgumentParser(
        description=(
            "Envia una medicion conocida a POST /mediciones usando SERVER_URL. "
            "Sirve para verificar la LAN y la recuperacion de MDS-32."
        )
    )
    parser.add_argument(
        "--temperatura",
        type=float,
        default=TEMPERATURA_PREDETERMINADA_C,
        help="temperatura en grados Celsius",
    )
    parser.add_argument(
        "--humedad",
        type=float,
        default=HUMEDAD_PREDETERMINADA,
        help="humedad relativa en porcentaje",
    )
    parser.add_argument(
        "--medida-en",
        dest="medida_en",
        default=None,
        help="fecha ISO 8601 UTC; por defecto se usa el reloj actual",
    )
    return parser


def main(argv=None):
    """Envia una muestra e informa el resultado con codigo 0 o 1."""
    argumentos = construir_parser().parse_args(argv)
    medicion = construir_medicion(
        argumentos.temperatura,
        argumentos.humedad,
        argumentos.medida_en,
    )

    print("ENVIADO " + json.dumps(medicion, sort_keys=True))
    resultado = ClienteHTTP().enviar(medicion)
    print(
        "RESULTADO aceptada={} codigo_http={} error={}".format(
            resultado.aceptada,
            resultado.codigo_http,
            resultado.error,
        )
    )
    return 0 if resultado.aceptada else 1


if __name__ == "__main__":
    sys.exit(main())
