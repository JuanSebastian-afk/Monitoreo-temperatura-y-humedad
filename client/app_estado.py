"""Ventana Tkinter para mostrar última medición y estado de conexión (MDS-29).

La consulta se ejecuta en un hilo de fondo y la UI se actualiza con
``after`` en el hilo principal, manteniendo la ventana receptiva.
"""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from collections.abc import Callable
from tkinter import ttk
from typing import Any

from client.api_client import obtener_ultima, timeout_segundos, url_servidor
from client.estado_conexion import UMBRAL_VIGENCIA_SEGUNDOS, ResultadoEstado
from client.estado_view import TextosEstado, textos_para_resultado
from client.monitor_estado import MonitorEstadoConexion, reloj_utc

INTERVALO_REVISION_MS = 50
INTERVALO_REFRESCO_MS = 10_000


class EstadoConexionFrame(ttk.Frame):
    """Panel con última lectura visible y estado de conexión."""

    def __init__(
        self,
        master: tk.Misc,
        *,
        base_url: str | None = None,
        timeout: float | str | None = None,
        umbral_segundos: float = UMBRAL_VIGENCIA_SEGUNDOS,
        intervalo_refresco_ms: int = INTERVALO_REFRESCO_MS,
        consultar: Callable[..., dict[str, Any]] = obtener_ultima,
        reloj: Callable[[], Any] = reloj_utc,
    ) -> None:
        super().__init__(master, padding=12)
        self._cola: queue.Queue[tuple[str, object]] = queue.Queue()
        self._consulta_activa = False
        self._after_revision: str | None = None
        self._after_refresco: str | None = None
        self._intervalo_refresco_ms = intervalo_refresco_ms
        self._monitor = MonitorEstadoConexion(
            consultar=consultar,
            reloj=reloj,
            umbral_segundos=umbral_segundos,
            base_url=url_servidor(base_url),
            timeout=timeout_segundos(timeout),
        )

        self.estado_var = tk.StringVar(master=self, value="Estado: sin consultar")
        self.detalle_var = tk.StringVar(
            master=self, value="Presione Refrescar para consultar la última medición."
        )
        self.lectura_var = tk.StringVar(master=self, value="Sin datos disponibles.")

        self._crear_componentes()

    def _crear_componentes(self) -> None:
        self.columnconfigure(0, weight=1)

        ttk.Label(
            self,
            text="Estado de conexión",
            font=("TkDefaultFont", 14, "bold"),
        ).grid(row=0, column=0, sticky="w", pady=(0, 8))

        panel = ttk.LabelFrame(self, text="Última medición", padding=10)
        panel.grid(row=1, column=0, sticky="ew")
        panel.columnconfigure(0, weight=1)

        ttk.Label(panel, textvariable=self.lectura_var, wraplength=760).grid(
            row=0, column=0, sticky="w"
        )

        estado_panel = ttk.LabelFrame(self, text="Estado", padding=10)
        estado_panel.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        estado_panel.columnconfigure(0, weight=1)

        ttk.Label(
            estado_panel,
            textvariable=self.estado_var,
            font=("TkDefaultFont", 10, "bold"),
        ).grid(row=0, column=0, sticky="w")
        ttk.Label(estado_panel, textvariable=self.detalle_var, wraplength=760).grid(
            row=1, column=0, sticky="w", pady=(4, 0)
        )

        acciones = ttk.Frame(self)
        acciones.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        acciones.columnconfigure(0, weight=1)

        self._boton = ttk.Button(acciones, text="Refrescar", command=self.refrescar)
        self._boton.grid(row=0, column=1, sticky="e")
        ttk.Label(
            acciones,
            text=f"Refresco automático cada {self._intervalo_refresco_ms // 1000} s.",
        ).grid(row=0, column=0, sticky="w")

    def iniciar(self) -> None:
        """Inicia refresco automático."""
        self.refrescar()
        self._programar_refresco()

    def detener(self) -> None:
        """Cancela callbacks pendientes (útil al cerrar/pruebas)."""
        for attr in ("_after_revision", "_after_refresco"):
            after_id = getattr(self, attr)
            if after_id is not None:
                try:
                    self.after_cancel(after_id)
                except Exception:
                    pass
                setattr(self, attr, None)

    def refrescar(self) -> None:
        """Consulta la última medición sin bloquear la ventana."""
        if self._consulta_activa:
            return
        self._consulta_activa = True
        self._boton.configure(state="disabled")
        self.detalle_var.set("Consultando la última medición...")
        hilo = threading.Thread(target=self._consultar_en_segundo_plano, daemon=True)
        hilo.start()
        self._after_revision = self.after(INTERVALO_REVISION_MS, self._revisar_cola)

    def _programar_refresco(self) -> None:
        self._after_refresco = self.after(self._intervalo_refresco_ms, self._refresco_automatico)

    def _refresco_automatico(self) -> None:
        self.refrescar()
        self._programar_refresco()

    def _consultar_en_segundo_plano(self) -> None:
        try:
            resultado = self._monitor.consultar_estado()
        except Exception as error:  # límite defensivo de UI
            self._cola.put(("error", error))
        else:
            self._cola.put(("ok", resultado))

    def _revisar_cola(self) -> None:
        try:
            tipo, dato = self._cola.get_nowait()
        except queue.Empty:
            self._after_revision = self.after(INTERVALO_REVISION_MS, self._revisar_cola)
            return

        self._consulta_activa = False
        self._boton.configure(state="normal")
        if tipo == "ok":
            self.aplicar_resultado(dato)  # type: ignore[arg-type]
        else:
            self.detalle_var.set(f"Error inesperado al consultar: {dato}")

    def aplicar_resultado(self, resultado: ResultadoEstado) -> None:
        """Aplica un resultado ya calculado a los widgets."""
        textos: TextosEstado = textos_para_resultado(resultado)
        self.estado_var.set(textos.estado)
        self.detalle_var.set(textos.detalle)
        self.lectura_var.set(textos.lectura)


def crear_ventana(
    *,
    base_url: str | None = None,
    timeout: float | str | None = None,
    umbral_segundos: float = UMBRAL_VIGENCIA_SEGUNDOS,
) -> tk.Tk:
    """Crea la ventana principal del estado de conexión."""
    ventana = tk.Tk()
    ventana.title("Monitoreo - Estado de conexión")
    ventana.geometry("760x260")
    ventana.minsize(640, 220)
    frame = EstadoConexionFrame(
        ventana,
        base_url=base_url,
        timeout=timeout,
        umbral_segundos=umbral_segundos,
    )
    frame.pack(fill="both", expand=True)
    frame.iniciar()
    ventana.protocol("WM_DELETE_WINDOW", lambda: (frame.detener(), ventana.destroy()))
    return ventana


def main() -> None:
    crear_ventana().mainloop()


if __name__ == "__main__":
    main()
