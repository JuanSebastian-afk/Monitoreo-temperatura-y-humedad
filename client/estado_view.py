"""Componentes de presentación del estado de conexión para Tkinter.

No depende de red: recibe :class:`client.estado_conexion.ResultadoEstado` ya
calculado y actualiza textos visibles.
"""

from __future__ import annotations

from dataclasses import dataclass

from client.api_client import formatear_fecha_local
from client.estado_conexion import EstadoConexion, Lectura, ResultadoEstado

ETIQUETAS_ESTADO = {
    EstadoConexion.VIGENTE: "Lectura vigente",
    EstadoConexion.SIN_MEDICIONES: "Sin mediciones",
    EstadoConexion.DESCONECTADO: "Desconectado (lectura antigua)",
    EstadoConexion.DESACTUALIZADA: "Lectura desactualizada",
}


def formatear_lectura(lectura: Lectura | None) -> str:
    """Devuelve texto visible con hora local de la medición."""
    if lectura is None:
        return "Sin datos disponibles."
    hora_local = formatear_fecha_local(lectura.medida_en)
    return (
        f"Temperatura: {lectura.temperatura:.1f} °C | "
        f"Humedad: {lectura.humedad:.1f} % | "
        f"Medida: {hora_local} (local)"
    )


def resumen_estado(resultado: ResultadoEstado) -> str:
    """Texto corto para la etiqueta de estado."""
    etiqueta = ETIQUETAS_ESTADO.get(resultado.estado, resultado.estado)
    if resultado.lectura is None:
        return etiqueta
    return f"{etiqueta} — hora de medición: {formatear_fecha_local(resultado.lectura.medida_en)}"


@dataclass
class TextosEstado:
    estado: str
    detalle: str
    lectura: str


def textos_para_resultado(resultado: ResultadoEstado) -> TextosEstado:
    """Calcula los textos que debe mostrar la interfaz."""
    return TextosEstado(
        estado=resumen_estado(resultado),
        detalle=resultado.mensaje,
        lectura=formatear_lectura(resultado.lectura),
    )
