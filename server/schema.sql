-- Esquema de la base de datos de mediciones para un unico sensor.
-- Es idempotente: se puede ejecutar en cada arranque sin borrar filas
-- ni duplicar la tabla o el indice temporal.

CREATE TABLE IF NOT EXISTS mediciones (
    id INTEGER PRIMARY KEY,
    temperatura REAL NOT NULL,
    humedad REAL NOT NULL CHECK (humedad BETWEEN 0 AND 100),
    medida_en TEXT NOT NULL,
    recibida_en TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_mediciones_fecha
ON mediciones (medida_en);
