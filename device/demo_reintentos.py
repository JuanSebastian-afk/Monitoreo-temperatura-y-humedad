"""Secuencia reproducible de QA para reintentos y recuperacion (MDS-9 / MDS-21).

Simula en orden una lectura nula, una excepcion, humedad fuera de rango y una
lectura valida (recuperacion); luego agota los intentos para omitir una muestra
y continua con los limites validos del sensor. El log se escribe en un archivo
y la salida estandar solo muestra un resumen, sin una linea por evento.

No requiere GrovePi ni hardware y es compatible con Python 3.5.3.
"""

import argparse
from datetime import datetime, timedelta, timezone

from device.registro import RegistroArchivo
from device.reintentos import SensorConReintentos

INICIO = datetime(2026, 11, 27, 18, 0, 0, tzinfo=timezone.utc)

LECTURAS = [
    None,
    RuntimeError("sensor desconectado"),
    (25.0, 101.0),
    (26.5, 65.2),
    None,
    None,
    None,
    None,
    (0.0, 0.0),
    (50.0, 100.0),
]


class RelojDemo(object):
    """Reloj determinista para que la secuencia sea reproducible."""

    def __init__(self, inicio=INICIO, paso_segundos=10):
        self.inicio = inicio
        self.paso = timedelta(seconds=paso_segundos)
        self.llamadas = 0

    def __call__(self):
        instante = self.inicio + self.paso * self.llamadas
        self.llamadas += 1
        return instante


class LectorDemo(object):
    """Lector de prueba que devuelve una secuencia fija de lecturas."""

    def __init__(self, lecturas):
        self.lecturas = list(lecturas)
        self.llamadas = 0

    def __call__(self):
        indice = self.llamadas
        self.llamadas += 1
        if indice >= len(self.lecturas):
            return (25.0, 50.0)
        valor = self.lecturas[indice]
        if isinstance(valor, BaseException):
            raise valor
        return valor


class TransporteResumen(object):
    """Transporte de prueba que conserva lo que se habria transmitido."""

    def __init__(self):
        self.mediciones = []

    def enviar(self, medicion):
        self.mediciones.append(medicion)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Reproduce nulo, excepcion, rango invalido, recuperacion, "
            "omision y limites sin hardware."
        )
    )
    parser.add_argument(
        "--log",
        default="qa_validacion_sensor.log",
        help="Archivo de log (por defecto: qa_validacion_sensor.log).",
    )
    parser.add_argument(
        "--espera",
        type=float,
        default=0.1,
        help="Segundos de espera entre intentos (por defecto: 0.1).",
    )
    args = parser.parse_args(argv)

    lector = LectorDemo(LECTURAS)
    transporte = TransporteResumen()
    registro = RegistroArchivo(args.log)
    sensor = SensorConReintentos(
        lector=lector,
        reloj=RelojDemo(),
        transporte=transporte,
        registro=registro,
        intentos=4,
        espera_segundos=args.espera,
    )

    cantidad = 4
    enviadas = sensor.ejecutar(cantidad=cantidad)
    transmitidas = [
        (medicion["temperatura"], medicion["humedad"])
        for medicion in transporte.mediciones
    ]

    print("Secuencia: nulo, excepcion, rango invalido, recuperacion,")
    print("omision y limites validos.")
    print("Muestras intentadas: {}".format(cantidad))
    print("Mediciones validas transmitidas: {}".format(enviadas))
    print("Muestras omitidas: {}".format(cantidad - enviadas))
    print("Lecturas consumidas del lector: {}".format(lector.llamadas))
    print("Transmitidas (temperatura, humedad): {}".format(transmitidas))
    print("Log: {}".format(registro.ruta))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
