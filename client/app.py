"""Ventana principal de escritorio para monitorear la ultima medicion.

La aplicacion consume ``GET /mediciones/ultima`` y muestra temperatura,
humedad y fecha/hora. La URL y el intervalo se pueden configurar por linea de
comandos o con las variables de entorno descritas en :mod:`client.api_client`.

Ejecucion desde la raiz del repositorio::

    python -m client.app
"""

from __future__ import annotations

import argparse
import tkinter as tk
from tkinter import ttk

from client.api_client import (
    ErrorConexion,
    SinMediciones,
    UltimaMedicion,
    formatear_fecha_hora,
    resolver_url,
    ClienteUltimaMedicion,
)

INTERVALO_PREDETERMINADO = 7.0
INTERVALO_MINIMO = 5.0
INTERVALO_MAXIMO = 10.0


def analizar_argumentos(argv: list[str] | None = None) -> argparse.Namespace:
    """Lee la URL y el intervalo de actualizacion de la linea de comandos."""
    analizador = argparse.ArgumentParser(
        description="Muestra la ultima temperatura y humedad registradas."
    )
    analizador.add_argument(
        "--url",
        help=(
            "URL completa de /mediciones/ultima o URL base del servidor. "
            "Por defecto usa http://127.0.0.1:5000/mediciones/ultima."
        ),
    )
    analizador.add_argument(
        "--intervalo",
        type=float,
        default=INTERVALO_PREDETERMINADO,
        help="Segundos entre consultas automaticas (5 a 10).",
    )
    argumentos = analizador.parse_args(argv)
    if not INTERVALO_MINIMO <= argumentos.intervalo <= INTERVALO_MAXIMO:
        analizador.error("--intervalo debe estar entre 5 y 10 segundos")
    return argumentos


class VentanaMonitoreo:
    """Construye y actualiza los widgets de la ventana principal."""

    def __init__(
        self,
        raiz: tk.Tk,
        cliente: ClienteUltimaMedicion,
        intervalo_segundos: float = INTERVALO_PREDETERMINADO,
    ) -> None:
        self.raiz = raiz
        self.cliente = cliente
        self.intervalo_segundos = intervalo_segundos

        self.temperatura = tk.StringVar(value="-- °C")
        self.humedad = tk.StringVar(value="-- %")
        self.fecha = tk.StringVar(value="Sin datos")
        self.estado = tk.StringVar(value="Listo para consultar.")

        self.raiz.title("Monitoreo de temperatura y humedad")
        self.raiz.minsize(440, 300)
        self.raiz.protocol("WM_DELETE_WINDOW", self.cerrar)
        self.raiz.bind("<F5>", lambda _evento: self.actualizar_ahora())
        self._construir_interfaz()

    def _construir_interfaz(self) -> None:
        marco = ttk.Frame(self.raiz, padding=20)
        marco.grid(row=0, column=0, sticky="nsew")
        self.raiz.columnconfigure(0, weight=1)
        self.raiz.rowconfigure(0, weight=1)
        marco.columnconfigure(0, weight=1)

        ttk.Label(
            marco,
            text="Ultima medicion",
            font=("TkDefaultFont", 16, "bold"),
        ).grid(row=0, column=0, sticky="w", pady=(0, 14))

        ttk.Label(marco, text="Temperatura").grid(row=1, column=0, sticky="w")
        ttk.Label(
            marco,
            textvariable=self.temperatura,
            font=("TkDefaultFont", 26, "bold"),
        ).grid(row=2, column=0, sticky="w", pady=(0, 10))

        ttk.Label(marco, text="Humedad relativa").grid(row=3, column=0, sticky="w")
        ttk.Label(
            marco,
            textvariable=self.humedad,
            font=("TkDefaultFont", 26, "bold"),
        ).grid(row=4, column=0, sticky="w", pady=(0, 10))

        ttk.Label(marco, text="Fecha y hora de la medicion").grid(
            row=5, column=0, sticky="w"
        )
        ttk.Label(
            marco,
            textvariable=self.fecha,
            font=("TkDefaultFont", 12),
        ).grid(row=6, column=0, sticky="w", pady=(2, 14))

        ttk.Button(
            marco,
            text="Actualizar ahora",
            command=self.actualizar_ahora,
        ).grid(row=7, column=0, sticky="ew", pady=(0, 12))

        ttk.Separator(marco).grid(row=8, column=0, sticky="ew", pady=(0, 10))
        ttk.Label(
            marco,
            textvariable=self.estado,
            wraplength=400,
            justify="left",
        ).grid(row=9, column=0, sticky="w")
        ttk.Label(
            marco,
            text=f"Servidor: {self.cliente.url}",
            foreground="#555555",
            wraplength=400,
        ).grid(row=10, column=0, sticky="w", pady=(6, 0))

    def iniciar(self) -> None:
        """Muestra la ventana y realiza la primera consulta."""
        self.actualizar_ahora()

    def actualizar_ahora(self) -> None:
        """Consulta el servidor y actualiza los widgets."""
        self.estado.set("Consultando el servidor...")
        self.raiz.update_idletasks()
        try:
            medicion = self.cliente.consultar()
        except SinMediciones:
            self._mostrar_sin_datos()
        except ErrorConexion as exc:
            self.estado.set(f"Error de conexion: {exc}")
        else:
            self._mostrar_medicion(medicion)

    def _mostrar_medicion(self, medicion: UltimaMedicion) -> None:
        self.temperatura.set(f"{medicion.temperatura:.1f} °C")
        self.humedad.set(f"{medicion.humedad:.1f} %")
        self.fecha.set(formatear_fecha_hora(medicion.medida_en))
        self.estado.set("Datos actualizados correctamente.")

    def _mostrar_sin_datos(self) -> None:
        self.temperatura.set("-- °C")
        self.humedad.set("-- %")
        self.fecha.set("Sin datos")
        self.estado.set("Aun no hay mediciones registradas en el servidor.")

    def cerrar(self) -> None:
        self.raiz.destroy()


def main(argv: list[str] | None = None) -> None:
    argumentos = analizar_argumentos(argv)
    try:
        url = resolver_url(argumentos.url)
        cliente = ClienteUltimaMedicion(url)
    except ValueError as exc:
        raise SystemExit(f"Configuracion invalida: {exc}") from exc

    raiz = tk.Tk()
    ventana = VentanaMonitoreo(raiz, cliente, argumentos.intervalo)
    ventana.iniciar()
    raiz.mainloop()


if __name__ == "__main__":
    main()
