"""Acceso SQLite a las mediciones del unico sensor.

La tabla y el indice temporal se crean con :func:`inicializar_db`, que es
idempotente: no borra filas ni duplica indices al ejecutarse de nuevo.

Las consultas devuelven diccionarios con las columnas de ``mediciones`` y
usan SQL parametrizado. La ruta se resuelve con el argumento ``db_path``,
la variable de entorno ``DB_PATH`` o ``server/mediciones.db``.
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

RUTA_ESQUEMA = Path(__file__).with_name("schema.sql")
VARIABLE_DB_PATH = "DB_PATH"
RUTA_DB_PREDETERMINADA = Path(__file__).with_name("mediciones.db")

SQL_HISTORICO = """
SELECT id, temperatura, humedad, medida_en, recibida_en
FROM mediciones
ORDER BY medida_en, id
"""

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
    """Abre una conexion nueva; quien la recibe debe cerrarla."""
    ruta = ruta_db(db_path)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    conexion = sqlite3.connect(ruta, timeout=5.0)
    conexion.row_factory = sqlite3.Row
    return conexion


@contextmanager
def conexion_db(
    db_path: str | os.PathLike | None = None,
) -> Iterator[sqlite3.Connection]:
    """Conexion por solicitud que se cierra siempre al salir del bloque."""
    conexion = conectar(db_path)
    try:
        yield conexion
    finally:
        conexion.close()


def inicializar_db(db_path: str | os.PathLike | None = None) -> Path:
    """Crea la tabla y el indice si faltan, conservando las filas existentes."""
    ruta = ruta_db(db_path)
    sql = RUTA_ESQUEMA.read_text(encoding="utf-8")
    with conexion_db(ruta) as conexion:
        conexion.executescript(sql)
    return ruta


def consultar_mediciones(
    limite: int | None = None,
    db_path: str | os.PathLike | None = None,
) -> list[dict[str, object]]:
    """Devuelve el historial ordenado por ``medida_en`` y, en empate, por id.

    Si se indica ``limite``, solo se devuelven las primeras filas de ese
    orden. El valor se enlaza como parametro, nunca se interpola en el SQL.
    """
    sql = SQL_HISTORICO
    parametros: tuple[object, ...] = ()
    if limite is not None:
        if isinstance(limite, bool) or not isinstance(limite, int) or limite <= 0:
            raise ValueError("limite debe ser un entero positivo")
        sql += " LIMIT ?"
        parametros = (limite,)

    with conexion_db(db_path) as conexion:
        filas = conexion.execute(sql, parametros).fetchall()
    return [dict(fila) for fila in filas]


def consultar_ultima(
    db_path: str | os.PathLike | None = None,
) -> dict[str, object] | None:
    """Devuelve la medicion mas reciente o ``None`` si no hay registros.

    El desempate usa el id mayor cuando dos filas comparten ``medida_en``.
    """
    with conexion_db(db_path) as conexion:
        fila = conexion.execute(SQL_ULTIMA, (1,)).fetchone()
    return None if fila is None else dict(fila)
