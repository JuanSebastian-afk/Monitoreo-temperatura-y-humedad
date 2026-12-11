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
from client.historial import (
    ANCHOS,
    COLUMNAS,
    ENCABEZADOS,
    ModeloHistorial,
)

INTERVALO_REVISION_MS = 50


class HistorialFrame(ttk.Frame):
    """Vista con tabla, botón Refrescar y estados de la consulta."""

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

        pie = ttk.Frame(self)
        pie.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        pie.columnconfigure(0, weight=1)

        self._estado = tk.StringVar(master=self)
        ttk.Label(pie, textvariable=self._estado).grid(
            row=0,
            column=0,
            sticky="w",
        )
        self._boton = ttk.Button(
            pie,
            text="Refrescar",
            command=self.refrescar,
        )
        self._boton.grid(row=0, column=1, sticky="e")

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
            )
        except Exception as error:  # Límite de la interfaz: todo error se muestra.
            self._cola.put(("error", error))
        else:
            self._cola.put(("ok", mediciones))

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
            except ErrorHistorial as error:
                self._modelo.mostrar_error(error)
        else:
            self._modelo.mostrar_error(dato)


def crear_ventana(
    *,
    base_url: str | None = None,
    timeout: float | str | None = None,
) -> tk.Tk:
    """Crea la ventana principal con la vista de historial."""
    ventana = tk.Tk()
    ventana.title("Monitoreo de temperatura y humedad")
    ventana.geometry("680x460")
    ventana.minsize(560, 320)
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
