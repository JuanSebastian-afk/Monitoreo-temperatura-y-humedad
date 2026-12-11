"""Graficas de lineas reutilizables para la interfaz Tkinter.

El componente mantiene una unica ``Figure`` y un unico ``Axes`` durante toda la
vida de la ventana. Cada actualizacion limpia esos mismos objetos y vuelve a
dibujar, de modo que el refresco periodico no acumula figuras ni memoria.
"""

from __future__ import annotations

import math
import re
from datetime import date, datetime, time, timedelta, timezone
from typing import Iterable, Mapping, Sequence

from matplotlib.dates import AutoDateLocator, DateFormatter
from matplotlib.figure import Figure

try:  # Permite importar la logica de datos en entornos sin Tk (por ejemplo, CI).
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
except ImportError:  # pragma: no cover - depende de la instalacion de Tk.
    FigureCanvasTkAgg = None

TITULO_TEMPERATURA = "Evolucion de temperatura"
ETIQUETA_X = "Fecha y hora (America/Bogota)"
ETIQUETA_Y_TEMPERATURA = "Temperatura (C)"
MENSAJE_SIN_DATOS_TEMPERATURA = (
    "No hay datos de temperatura para el intervalo seleccionado."
)

TITULO_HUMEDAD = "Evolucion de humedad"
ETIQUETA_Y_HUMEDAD = "Humedad (%)"
MENSAJE_SIN_DATOS_HUMEDAD = (
    "No hay datos de humedad para el intervalo seleccionado."
)

# Alias conservados por compatibilidad con MDS-45.
TITULO = TITULO_TEMPERATURA
ETIQUETA_Y = ETIQUETA_Y_TEMPERATURA
MENSAJE_SIN_DATOS = MENSAJE_SIN_DATOS_TEMPERATURA

PATRON_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# America/Bogota no aplica horario de verano; el desplazamiento fijo evita
# depender de la base tzdata del sistema, que no siempre esta disponible.
ZONA_BOGOTA = timezone(timedelta(hours=-5), "America/Bogota")
UTC = timezone.utc


def _normalizar_fecha(valor: datetime | date | str) -> datetime:
    """Convierte una fecha a UTC. Las fechas sin hora se toman en Bogota."""
    if isinstance(valor, datetime):
        fecha = valor
    elif isinstance(valor, date):
        fecha = datetime.combine(valor, time.min, tzinfo=ZONA_BOGOTA)
    elif isinstance(valor, str):
        texto = valor.strip()
        if not texto:
            raise ValueError("fecha vacia")
        if PATRON_FECHA.fullmatch(texto):
            fecha = datetime.combine(
                date.fromisoformat(texto), time.min, tzinfo=ZONA_BOGOTA
            )
        else:
            if texto.endswith(("Z", "z")):
                texto = texto[:-1] + "+00:00"
            fecha = datetime.fromisoformat(texto)
    else:
        raise TypeError("fecha no soportada")

    if fecha.tzinfo is None:
        fecha = fecha.replace(tzinfo=UTC)
    return fecha.astimezone(UTC)


def _limite_inferior(valor: datetime | date | str | None) -> datetime | None:
    if valor is None:
        return None
    return _normalizar_fecha(valor)


def _limite_superior(valor: datetime | date | str | None) -> datetime | None:
    """Devuelve un limite inclusivo; una fecha sin hora cubre todo el dia."""
    if valor is None:
        return None
    if isinstance(valor, date) and not isinstance(valor, datetime):
        fecha = datetime.combine(valor, time.max, tzinfo=ZONA_BOGOTA)
        return fecha.astimezone(UTC)
    if isinstance(valor, str):
        texto = valor.strip()
        if PATRON_FECHA.fullmatch(texto):
            fecha = datetime.combine(
                date.fromisoformat(texto), time.max, tzinfo=ZONA_BOGOTA
            )
            return fecha.astimezone(UTC)
    return _normalizar_fecha(valor)


def _leer_numero(valor: object, campo: str) -> float:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ValueError(f"{campo} invalida")
    numero = float(valor)
    if not math.isfinite(numero):
        raise ValueError(f"{campo} no finita")
    return numero


def _leer_temperatura(valor: object) -> float:
    return _leer_numero(valor, "temperatura")


def _leer_humedad(valor: object) -> float:
    humedad = _leer_numero(valor, "humedad")
    if humedad < 0 or humedad > 100:
        raise ValueError("humedad fuera de rango")
    return humedad


def _leer_id(medicion: Mapping[str, object], indice: int) -> tuple[int, int]:
    identificador = medicion.get("id")
    if isinstance(identificador, int) and not isinstance(identificador, bool):
        return identificador, indice
    if isinstance(identificador, str) and identificador.strip().isdigit():
        return int(identificador), indice
    return 0, indice


def _preparar_datos(
    mediciones: Iterable[Mapping[str, object]],
    campo: str,
    leer_valor,
    desde: datetime | date | str | None = None,
    hasta: datetime | date | str | None = None,
) -> list[tuple[datetime, float]]:
    limite_inferior = _limite_inferior(desde)
    limite_superior = _limite_superior(hasta)
    if (
        limite_inferior is not None
        and limite_superior is not None
        and limite_inferior > limite_superior
    ):
        return []

    preparados: list[tuple[datetime, float, int, int]] = []
    for indice, medicion in enumerate(mediciones):
        try:
            fecha = _normalizar_fecha(medicion["medida_en"])
            valor = leer_valor(medicion[campo])
        except (KeyError, TypeError, ValueError):
            continue
        if limite_inferior is not None and fecha < limite_inferior:
            continue
        if limite_superior is not None and fecha > limite_superior:
            continue
        identificador, orden_original = _leer_id(medicion, indice)
        preparados.append((fecha, valor, identificador, orden_original))

    preparados.sort(key=lambda fila: (fila[0], fila[2], fila[3]))
    return [(fecha, valor) for fecha, valor, _, _ in preparados]


def preparar_datos_temperatura(
    mediciones: Iterable[Mapping[str, object]],
    desde: datetime | date | str | None = None,
    hasta: datetime | date | str | None = None,
) -> list[tuple[datetime, float]]:
    """Filtra, ordena y normaliza las lecturas para la grafica.

    Las filas incompletas o invalidas se omiten para no romper la interfaz. El
    orden es cronologico por ``medida_en`` y, en caso de empate, por ``id``,
    igual que el historial del servidor. ``desde`` es inclusivo y ``hasta``
    incluye todo el dia cuando se recibe como fecha sin hora.
    """
    return _preparar_datos(
        mediciones, "temperatura", _leer_temperatura, desde, hasta
    )


def preparar_datos_humedad(
    mediciones: Iterable[Mapping[str, object]],
    desde: datetime | date | str | None = None,
    hasta: datetime | date | str | None = None,
) -> list[tuple[datetime, float]]:
    """Filtra, ordena y normaliza la humedad para la grafica.

    Aplica las mismas reglas que la serie de temperatura: omite filas
    incompletas/invalidas, respeta el intervalo y ordena por ``medida_en`` e
    ``id``.
    """
    return _preparar_datos(mediciones, "humedad", _leer_humedad, desde, hasta)


def _dibujar_sin_datos(axes, titulo: str, etiqueta_y: str, mensaje: str) -> None:
    axes.clear()
    axes.set_title(titulo)
    axes.set_xlabel(ETIQUETA_X)
    axes.set_ylabel(etiqueta_y)
    axes.set_xticks([])
    axes.set_yticks([])
    axes.set_xlim(0, 1)
    axes.set_ylim(0, 1)
    axes.grid(False)
    axes.text(
        0.5,
        0.5,
        mensaje,
        ha="center",
        va="center",
        transform=axes.transAxes,
        wrap=True,
    )


def _renderizar_serie(
    figura: Figure,
    axes,
    datos: list[tuple[datetime, float]],
    *,
    titulo: str,
    etiqueta_y: str,
    mensaje_vacio: str,
    color: str,
) -> int:
    if not datos:
        _dibujar_sin_datos(axes, titulo, etiqueta_y, mensaje_vacio)
        return 0

    fechas = [fecha for fecha, _ in datos]
    valores = [valor for _, valor in datos]

    axes.clear()
    axes.set_title(titulo)
    axes.set_xlabel(ETIQUETA_X)
    axes.set_ylabel(etiqueta_y)
    axes.plot(
        fechas,
        valores,
        color=color,
        linewidth=1.8,
        marker="o",
        markersize=4,
    )
    axes.grid(True, alpha=0.3)
    axes.xaxis.set_major_locator(AutoDateLocator(tz=ZONA_BOGOTA, maxticks=8))
    axes.xaxis.set_major_formatter(DateFormatter("%d/%m %H:%M", tz=ZONA_BOGOTA))
    if len(fechas) == 1:
        axes.set_xlim(
            fechas[0] - timedelta(minutes=1), fechas[0] + timedelta(minutes=1)
        )
    figura.autofmt_xdate(rotation=30)

    return len(datos)


def renderizar_temperatura(
    figura: Figure,
    axes,
    mediciones: Iterable[Mapping[str, object]],
    desde: datetime | date | str | None = None,
    hasta: datetime | date | str | None = None,
) -> int:
    """Dibuja la serie sobre ``axes`` y devuelve el numero de puntos.

    No crea una figura ni unos ejes nuevos: reutiliza los recibidos. Si no hay
    datos, deja un mensaje visible en el area de la grafica.
    """
    datos = preparar_datos_temperatura(mediciones, desde, hasta)
    return _renderizar_serie(
        figura,
        axes,
        datos,
        titulo=TITULO_TEMPERATURA,
        etiqueta_y=ETIQUETA_Y_TEMPERATURA,
        mensaje_vacio=MENSAJE_SIN_DATOS_TEMPERATURA,
        color="#c0392b",
    )


def renderizar_humedad(
    figura: Figure,
    axes,
    mediciones: Iterable[Mapping[str, object]],
    desde: datetime | date | str | None = None,
    hasta: datetime | date | str | None = None,
) -> int:
    """Dibuja la serie de humedad sobre ``axes`` y devuelve el numero de puntos.

    Reutiliza la misma figura y ejes recibidos. La escala Y es independiente
    (en %) porque el componente dibuja solo humedad en su propio ``Axes``.
    """
    datos = preparar_datos_humedad(mediciones, desde, hasta)
    return _renderizar_serie(
        figura,
        axes,
        datos,
        titulo=TITULO_HUMEDAD,
        etiqueta_y=ETIQUETA_Y_HUMEDAD,
        mensaje_vacio=MENSAJE_SIN_DATOS_HUMEDAD,
        color="#2980b9",
    )


class _GraficaSerie:
    """Base de widget Tkinter que incrusta una grafica reutilizable."""

    def __init__(self, maestro, figura: Figure | None = None) -> None:
        if FigureCanvasTkAgg is None:  # pragma: no cover
            raise RuntimeError("Tkinter no esta disponible para Matplotlib")
        self.figura = figura if figura is not None else Figure(figsize=(6, 3.2))
        self.axes = self.figura.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.figura, master=maestro)
        self.widget = self.canvas.get_tk_widget()
        self.actualizar([])

    def _renderizar(
        self,
        mediciones: Sequence[Mapping[str, object]],
        desde: datetime | date | str | None,
        hasta: datetime | date | str | None,
    ) -> int:
        raise NotImplementedError

    def actualizar(
        self,
        mediciones: Sequence[Mapping[str, object]],
        desde: datetime | date | str | None = None,
        hasta: datetime | date | str | None = None,
    ) -> int:
        """Redibuja la misma figura con las lecturas recibidas."""
        cantidad = self._renderizar(mediciones, desde, hasta)
        self.canvas.draw_idle()
        return cantidad


class GraficaTemperatura(_GraficaSerie):
    """Widget Tkinter que incrusta una grafica de temperatura reutilizable."""

    def _renderizar(self, mediciones, desde, hasta) -> int:
        return renderizar_temperatura(
            self.figura, self.axes, mediciones, desde, hasta
        )


class GraficaHumedad(_GraficaSerie):
    """Widget Tkinter que incrusta una grafica de humedad reutilizable."""

    def _renderizar(self, mediciones, desde, hasta) -> int:
        return renderizar_humedad(self.figura, self.axes, mediciones, desde, hasta)
