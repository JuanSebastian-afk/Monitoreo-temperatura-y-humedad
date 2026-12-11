"""API Flask para registrar mediciones en la base SQLite del servidor."""

from __future__ import annotations

import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, jsonify, request

from server import database

TEMPERATURA_MIN_C = 0.0
TEMPERATURA_MAX_C = 50.0
CAMPOS_OBLIGATORIOS = ("temperatura", "humedad", "medida_en")


def crear_app(db_path: str | Path | None = None) -> Flask:
    """Crea la aplicación, inicializa el esquema y registra POST /mediciones."""
    app = Flask(__name__)
    app.config["DB_PATH"] = database.ruta_db(db_path)
    database.inicializar_db(app.config["DB_PATH"])

    @app.post("/mediciones")
    def registrar_medicion():
        payload = request.get_json(silent=True)
        try:
            temperatura, humedad, medida_en = _validar_medicion(payload)
        except ValueError as error:
            return jsonify({"error": str(error)}), 400

        recibida_en = database.ahora_utc()
        try:
            medicion_id = database.insertar_medicion(
                temperatura,
                humedad,
                medida_en,
                recibida_en=recibida_en,
                db_path=app.config["DB_PATH"],
            )
        except ValueError as error:
            return jsonify({"error": str(error)}), 400
        except (sqlite3.Error, OSError):
            app.logger.exception("No se pudo guardar la medicion")
            return jsonify({"error": "no se pudo guardar la medicion"}), 500

        return (
            jsonify(
                {
                    "id": medicion_id,
                    "temperatura": temperatura,
                    "humedad": humedad,
                    "medida_en": medida_en,
                    "recibida_en": recibida_en,
                }
            ),
            201,
        )

    @app.get("/mediciones")
    def listar_mediciones():
        try:
            mediciones = database.consultar_mediciones(
                db_path=app.config["DB_PATH"]
            )
        except (sqlite3.Error, OSError):
            app.logger.exception("No se pudo consultar el historial")
            return jsonify({"error": "no se pudo consultar el historial"}), 500

        return jsonify(mediciones), 200

    return app


create_app = crear_app


def _validar_medicion(payload: object) -> tuple[float, float, str]:
    if not isinstance(payload, dict):
        raise ValueError("el cuerpo debe ser un objeto JSON")

    faltantes = [campo for campo in CAMPOS_OBLIGATORIOS if campo not in payload]
    if faltantes:
        raise ValueError("faltan campos obligatorios: " + ", ".join(faltantes))

    temperatura = _numero(payload["temperatura"], "temperatura")
    humedad = _numero(payload["humedad"], "humedad")

    if not TEMPERATURA_MIN_C <= temperatura <= TEMPERATURA_MAX_C:
        raise ValueError(
            "temperatura debe estar entre "
            f"{TEMPERATURA_MIN_C:g} y {TEMPERATURA_MAX_C:g} °C"
        )
    if not 0 <= humedad <= 100:
        raise ValueError("humedad debe estar entre 0 y 100")

    return temperatura, humedad, _fecha_utc(payload["medida_en"], "medida_en")


def _numero(valor: object, campo: str) -> float:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ValueError(f"{campo} es obligatorio y debe ser numérico")
    numero = float(valor)
    if not math.isfinite(numero):
        raise ValueError(f"{campo} debe ser un número finito")
    return numero


def _fecha_utc(valor: object, campo: str) -> str:
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError(f"{campo} es obligatorio y debe ser una fecha ISO 8601")

    texto = valor.strip()
    if texto.endswith(("Z", "z")):
        texto = texto[:-1] + "+00:00"
    try:
        instante = datetime.fromisoformat(texto)
    except ValueError as error:
        raise ValueError(f"{campo} debe ser una fecha ISO 8601") from error

    if instante.tzinfo is None:
        raise ValueError(f"{campo} debe incluir zona horaria UTC")
    return instante.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
