"""Persistencia de mediciones en SQLite.

Solo el proceso servidor debe abrir ``mediciones.db``. Flujo previsto:

1. Al arrancar, llamar una vez a :func:`inicializar_db` (es idempotente).
2. Por cada solicitud, usar :func:`conexion_db` o :func:`insertar_medicion`;
   cada llamada abre y cierra su propia conexión.

La ruta del archivo se resuelve en este orden: argumento ``db_path``,
variable de entorno ``DB_PATH`` y, por defecto, ``server/mediciones.db``.
"""

from __future__ import annotations

import math
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

RUTA_ESQUEMA = Path(__file__).with_name("schema.sql")
VARIABLE_DB_PATH = "DB_PATH"
RUTA_DB_PREDETERMINADA = Path(__file__).with_name("mediciones.db")

SQL_CAMPOS_HISTORICO = """
SELECT id, temperatura, humedad, medida_en, recibida_en
FROM mediciones
"""
SQL_ORDEN_HISTORICO = " ORDER BY medida_en, id"
SQL_HISTORICO = SQL_CAMPOS_HISTORICO + SQL_ORDEN_HISTORICO
SQL_ULTIMA = """
SELECT id, temperatura, humedad, medida_en, recibida_en
FROM mediciones
ORDER BY medida_en DESC, id DESC
LIMIT ?
"""


def ruta_db(db_path: str | os.PathLike | None = None) -> Path:
    """Devuelve la ruta efectiva del archivo SQLite."""
    if db_path is not None:
        return Path(db_path)
    configurada = os.environ.get(VARIABLE_DB_PATH)
    if configurada:
        return Path(configurada)
    return RUTA_DB_PREDETERMINADA


def conectar(db_path: str | os.PathLike | None = None) -> sqlite3.Connection:
    """Abre una conexión nueva; quien la recibe debe cerrarla."""
    ruta = ruta_db(db_path)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    conexion = sqlite3.connect(ruta, timeout=5.0)
    conexion.row_factory = sqlite3.Row
    return conexion


@contextmanager
def conexion_db(
    db_path: str | os.PathLike | None = None,
) -> Iterator[sqlite3.Connection]:
    """Conexión por solicitud que se cierra siempre al salir del bloque."""
    conexion = conectar(db_path)
    try:
        yield conexion
    finally:
        conexion.close()


def inicializar_db(db_path: str | os.PathLike | None = None) -> Path:
    """Crea la tabla y el índice si faltan. Se puede llamar en cada arranque."""
    ruta = ruta_db(db_path)
    sql = RUTA_ESQUEMA.read_text(encoding="utf-8")
    with conexion_db(ruta) as conexion:
        conexion.executescript(sql)
    return ruta


def insertar_medicion(
    temperatura: float,
    humedad: float,
    medida_en: str | datetime,
    recibida_en: str | datetime | None = None,
    db_path: str | os.PathLike | None = None,
) -> int:
    """Inserta una medición validada y devuelve su id.

    La escritura usa SQL parametrizado dentro de una transacción. Si
    ``recibida_en`` se omite, se genera con el instante UTC actual.
    """
    temperatura_validada = _validar_numero(temperatura, "temperatura")
    humedad_validada = _validar_numero(humedad, "humedad")
    if not 0 <= humedad_validada <= 100:
        raise ValueError("humedad debe estar entre 0 y 100")
    medida_validada = _normalizar_utc(medida_en, "medida_en")
    recibida_validada = (
        ahora_utc()
        if recibida_en is None
        else _normalizar_utc(recibida_en, "recibida_en")
    )

    with conexion_db(db_path) as conexion, conexion:
        cursor = conexion.execute(
            """
            INSERT INTO mediciones (temperatura, humedad, medida_en, recibida_en)
            VALUES (?, ?, ?, ?)
            """,
            (
                temperatura_validada,
                humedad_validada,
                medida_validada,
                recibida_validada,
            ),
        )
        return int(cursor.lastrowid)


def consultar_mediciones(
    desde: str | None = None,
    hasta: str | None = None,
    db_path: str | os.PathLike | None = None,
    *,
    limite: int | None = None,
) -> list[dict[str, object]]:
    """Devuelve el historial filtrado por límites UTC ya normalizados.

    ``desde`` es inclusivo y ``hasta`` exclusivo; ``None`` omite el límite.
    Ordena por ``medida_en`` y desempata por ``id`` ascendente. Si se indica
    ``limite``, solo devuelve las primeras filas de ese orden. Una base vacía
    produce una lista vacía. Todos los valores se enlazan como parámetros.
    """
    if limite is not None:
        if isinstance(limite, bool) or not isinstance(limite, int) or limite <= 0:
            raise ValueError("limite debe ser un entero positivo")

    condiciones: list[str] = []
    parametros: list[object] = []
    if desde is not None:
        condiciones.append("medida_en >= ?")
        parametros.append(desde)
    if hasta is not None:
        condiciones.append("medida_en < ?")
        parametros.append(hasta)

    sql = SQL_CAMPOS_HISTORICO
    if condiciones:
        sql += " WHERE " + " AND ".join(condiciones)
    sql += SQL_ORDEN_HISTORICO
    if limite is not None:
        sql += " LIMIT ?"
        parametros.append(limite)

    with conexion_db(db_path) as conexion:
        filas = conexion.execute(sql, parametros).fetchall()
    return [dict(fila) for fila in filas]


def consultar_ultima(
    db_path: str | os.PathLike | None = None,
) -> dict[str, object] | None:
    """Devuelve la medición más reciente o ``None`` si no hay registros.

    El desempate usa el ``id`` mayor cuando dos filas comparten ``medida_en``.
    """
    with conexion_db(db_path) as conexion:
        fila = conexion.execute(SQL_ULTIMA, (1,)).fetchone()
    return None if fila is None else dict(fila)


def ahora_utc() -> str:
    """Instante actual en UTC con formato ISO 8601 terminado en ``Z``."""
    return _formatear_utc(datetime.now(timezone.utc))


def _validar_numero(valor: object, campo: str) -> float:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ValueError(f"{campo} es obligatorio y debe ser numérico")
    numero = float(valor)
    if not math.isfinite(numero):
        raise ValueError(f"{campo} debe ser un número finito")
    return numero


def _normalizar_utc(valor: object, campo: str) -> str:
    if isinstance(valor, datetime):
        instante = valor
    elif isinstance(valor, str) and valor.strip():
        texto = valor.strip()
        if texto.endswith("Z"):
            texto = texto[:-1] + "+00:00"
        try:
            instante = datetime.fromisoformat(texto)
        except ValueError as error:
            raise ValueError(f"{campo} debe ser una fecha ISO 8601") from error
    else:
        raise ValueError(f"{campo} es obligatorio y debe ser una fecha ISO 8601")

    if instante.tzinfo is None:
        raise ValueError(f"{campo} debe incluir zona horaria UTC")
    return _formatear_utc(instante)


def _formatear_utc(instante: datetime) -> str:
    return instante.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
