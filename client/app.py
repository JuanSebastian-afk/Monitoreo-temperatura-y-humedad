"""Ventana Tkinter del historial de mediciones (MDS-24).

La consulta HTTP se ejecuta en un hilo de fondo y el resultado se publica en
una cola. La interfaz revisa esa cola con ``root.after`` para actualizar la
tabla sin bloquear el hilo principal de Tkinter.
"""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from collections.abc import Callable
from tkinter import ttk
from typing import Any

from client.api_client import (
    ErrorHistorial,
    obtener_historial,
    timeout_segundos,
    url_servidor,
)
from client.charts import GraficaHumedad, GraficaTemperatura
from client.historial import (
    ANCHOS,
    COLUMNAS,
    ENCABEZADOS,
    ModeloHistorial,
)

INTERVALO_REVISION_MS = 50


class HistorialFrame(ttk.Frame):
    """Vista con tabla, boton Refrescar y estados de la consulta."""

    def __init__(
        self,
        master: tk.Misc,
        *,
        base_url: str | None = None,
        timeout: float | str | None = None,
        consultar: Callable[..., list[dict[str, Any]]] = obtener_historial,
    ) -> None:
        super().__init__(master, padding=12)
        self._base_url = url_servidor(base_url)
        self._timeout = timeout_segundos(timeout)
        self._consultar = consultar
        self._cola: queue.Queue[tuple[str, object]] = queue.Queue()
        self._consulta_activa = False
        self._desde = ""
        self._hasta = ""

        self._crear_componentes()
        self._modelo = ModeloHistorial(self._arbol, self._estado.set)
        self._estado.set("Presione Refrescar para consultar el historial.")

    def _crear_componentes(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        ttk.Label(
            self,
            text="Historial de mediciones",
            font=("TkDefaultFont", 14, "bold"),
        ).grid(row=0, column=0, sticky="w", pady=(0, 8))

        contenedor = ttk.Frame(self)
        contenedor.grid(row=1, column=0, sticky="nsew")
        contenedor.columnconfigure(0, weight=1)
        contenedor.rowconfigure(0, weight=1)

        self._arbol = ttk.Treeview(
            contenedor,
            columns=COLUMNAS,
            show="headings",
            selectmode="browse",
        )
        for columna, texto in ENCABEZADOS:
            self._arbol.heading(columna, text=texto)
        for columna, ancho in zip(COLUMNAS, ANCHOS):
            self._arbol.column(
                columna,
                width=ancho,
                anchor="center",
                stretch=True,
            )
        self._arbol.grid(row=0, column=0, sticky="nsew")

        barra = ttk.Scrollbar(
            contenedor,
            orient="vertical",
            command=self._arbol.yview,
        )
        barra.grid(row=0, column=1, sticky="ns")
        self._arbol.configure(yscrollcommand=barra.set)

        graficas = ttk.Frame(self)
        graficas.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        graficas.columnconfigure(0, weight=1)
        graficas.columnconfigure(1, weight=1)
        self._grafica_temperatura = GraficaTemperatura(graficas)
        self._grafica_temperatura.widget.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self._grafica_humedad = GraficaHumedad(graficas)
        self._grafica_humedad.widget.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        pie = ttk.Frame(self)
        pie.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        pie.columnconfigure(4, weight=1)

        ttk.Label(pie, text="Desde (AAAA-MM-DD):").grid(row=0, column=0, sticky="w")
        self._entrada_desde = ttk.Entry(pie, width=12)
        self._entrada_desde.grid(row=0, column=1, sticky="w", padx=(4, 8))
        ttk.Label(pie, text="Hasta (AAAA-MM-DD):").grid(row=0, column=2, sticky="w")
        self._entrada_hasta = ttk.Entry(pie, width=12)
        self._entrada_hasta.grid(row=0, column=3, sticky="w", padx=(4, 8))

        acciones = ttk.Frame(pie)
        acciones.grid(row=0, column=4, sticky="e")
        ttk.Button(acciones, text="Aplicar", command=self.aplicar_filtro).pack(
            side="left", padx=(0, 6)
        )
        ttk.Button(acciones, text="Limpiar", command=self.limpiar_filtro).pack(
            side="left", padx=(0, 6)
        )
        self._boton = ttk.Button(acciones, text="Refrescar", command=self.refrescar)
        self._boton.pack(side="left")

        self._estado = tk.StringVar(master=self)
        ttk.Label(pie, textvariable=self._estado).grid(
            row=1, column=0, columnspan=5, sticky="w", pady=(6, 0)
        )

    def aplicar_filtro(self) -> None:
        """Guarda el rango visible y refresca la consulta."""
        self._desde = self._entrada_desde.get().strip()
        self._hasta = self._entrada_hasta.get().strip()
        self.refrescar()

    def limpiar_filtro(self) -> None:
        """Limpia el rango visible y refresca sin parametros de filtro."""
        self._entrada_desde.delete(0, tk.END)
        self._entrada_hasta.delete(0, tk.END)
        self._desde = ""
        self._hasta = ""
        self.refrescar()

    def refrescar(self) -> None:
        """Inicia una consulta manual sin bloquear la ventana."""
        if self._consulta_activa:
            return

        self._consulta_activa = True
        self._boton.configure(state="disabled")
        self._estado.set("Consultando el historial...")
        hilo = threading.Thread(
            target=self._consultar_en_segundo_plano,
            daemon=True,
        )
        hilo.start()
        self.after(INTERVALO_REVISION_MS, self._revisar_cola)

    def _consultar_en_segundo_plano(self) -> None:
        try:
            mediciones = self._consultar(
                base_url=self._base_url,
                timeout=self._timeout,
                desde=self._desde,
                hasta=self._hasta,
            )
        except Exception as error:  # Limite de la interfaz: todo error se muestra.
            self._cola.put(("error", error))
        else:
            self._cola.put(("ok", mediciones))

    def _actualizar_graficas(self, mediciones: list[dict[str, Any]]) -> None:
        desde = self._desde or None
        hasta = self._hasta or None
        self._grafica_temperatura.actualizar(mediciones, desde=desde, hasta=hasta)
        self._grafica_humedad.actualizar(mediciones, desde=desde, hasta=hasta)

    def _revisar_cola(self) -> None:
        try:
            tipo, dato = self._cola.get_nowait()
        except queue.Empty:
            self.after(INTERVALO_REVISION_MS, self._revisar_cola)
            return

        self._consulta_activa = False
        self._boton.configure(state="normal")
        if tipo == "ok":
            try:
                self._modelo.cargar(dato)
                self._actualizar_graficas(dato)
            except ErrorHistorial as error:
                self._modelo.mostrar_error(error)
                self._actualizar_graficas([])
        else:
            self._modelo.mostrar_error(dato)
            self._actualizar_graficas([])


def crear_ventana(
    *,
    base_url: str | None = None,
    timeout: float | str | None = None,
) -> tk.Tk:
    """Crea la ventana principal con la vista de historial."""
    ventana = tk.Tk()
    ventana.title("Monitoreo de temperatura y humedad")
    ventana.geometry("1180x720")
    ventana.minsize(900, 560)
    HistorialFrame(
        ventana,
        base_url=base_url,
        timeout=timeout,
    ).pack(fill="both", expand=True)
    return ventana


def main() -> None:
    crear_ventana().mainloop()


if __name__ == "__main__":
    main()
