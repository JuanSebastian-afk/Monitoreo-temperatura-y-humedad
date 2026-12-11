"""Lógica de presentación del historial, independiente de Tkinter.

``ModeloHistorial`` recibe cualquier objeto compatible con ``ttk.Treeview``
(``get_children``, ``delete`` e ``insert``) y una función para comunicar el
estado. Esto permite probar la vista sin abrir una ventana.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from datetime import tzinfo
from typing import Any

from client.api_client import preparar_filas

COLUMNAS = ("fecha", "temperatura", "humedad")
ENCABEZADOS = (
    ("fecha", "Fecha y hora local"),
    ("temperatura", "Temperatura (°C)"),
    ("humedad", "Humedad (%)"),
)
ANCHOS = (190, 130, 110)

ESTADO_INICIAL = "inicial"
ESTADO_OK = "ok"
ESTADO_VACIO = "vacio"
ESTADO_ERROR = "error"


class ModeloHistorial:
    """Llena la tabla y distingue entre historial vacío y error de conexión."""

    def __init__(
        self,
        arbol: Any,
        establecer_estado: Callable[[str], None],
    ) -> None:
        self._arbol = arbol
        self._establecer_estado = establecer_estado
        self.estado = ESTADO_INICIAL
        self.total = 0

    def limpiar(self) -> None:
        """Elimina todas las filas visibles de la tabla."""
        hijos = self._arbol.get_children()
        if hijos:
            self._arbol.delete(*hijos)

    def cargar(
        self,
        mediciones: Iterable[Mapping[str, Any]],
        zona_horaria: tzinfo | None = None,
    ) -> int:
        """Muestra las mediciones y devuelve cuántas filas insertó."""
        filas = preparar_filas(mediciones, zona_horaria)
        self.limpiar()
        for indice, fila in enumerate(filas):
            self._arbol.insert(
                "",
                "end",
                iid=str(indice),
                values=(
                    fila["fecha_local"],
                    f'{fila["temperatura"]:.1f}',
                    f'{fila["humedad"]:.1f}',
                ),
            )

        self.total = len(filas)
        if filas:
            self.estado = ESTADO_OK
            cantidad = "1 medición" if len(filas) == 1 else f"{len(filas)} mediciones"
            self._establecer_estado(f"Historial actualizado: {cantidad}.")
        else:
            self.estado = ESTADO_VACIO
            self._establecer_estado(
                "Historial vacío: todavía no hay mediciones registradas."
            )
        return len(filas)

    def mostrar_error(self, error: Exception) -> None:
        """Vacía la tabla y muestra un mensaje de error de conexión."""
        self.limpiar()
        self.total = 0
        self.estado = ESTADO_ERROR
        self._establecer_estado(
            f"Error de conexión: no se pudo cargar el historial. {error}"
        )
