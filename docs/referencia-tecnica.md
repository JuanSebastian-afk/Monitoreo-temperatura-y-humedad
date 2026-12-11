# Referencia técnica del monitor ambiental

## Diseño de la base de datos

Para un único sensor basta una tabla. El servidor crea el archivo `server/mediciones.db`, que no debe subirse a Git.

```mermaid
erDiagram
    MEDICIONES {
        INTEGER id PK
        REAL temperatura
        REAL humedad
        TEXT medida_en
        TEXT recibida_en
    }
```

| Campo | Tipo | Restricción / significado |
|---|---|---|
| id | INTEGER | Clave primaria |
| temperatura | REAL | Obligatorio, °C |
| humedad | REAL | Obligatorio, 0 a 100 % |
| medida_en | TEXT | Instante de lectura, ISO 8601 UTC |
| recibida_en | TEXT | Instante de recepción, generado por servidor en UTC |

DDL de `server/schema.sql`:

```sql
CREATE TABLE IF NOT EXISTS mediciones (
    id INTEGER PRIMARY KEY,
    temperatura REAL NOT NULL,
    humedad REAL NOT NULL CHECK (humedad BETWEEN 0 AND 100),
    medida_en TEXT NOT NULL,
    recibida_en TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_mediciones_fecha
ON mediciones (medida_en);
```

Guardar fechas UTC con formato fijo (ejemplo: `2026-11-27T18:00:00Z`) y mostrar hora local. Validar números finitos y rangos del sensor en Python. Usar SQL parametrizado, transacciones y conexiones por solicitud. Separar bases de pruebas y mediciones reales.

### Implementación

`server/database.py` implementa el acceso a SQLite. Inicializar al arrancar y usar una conexión por solicitud:

```python
from server.database import inicializar_db, insertar_medicion

inicializar_db()  # idempotente: crea tabla e índice si faltan

medicion_id = insertar_medicion(
    temperatura=26.5,
    humedad=65.2,
    medida_en="2026-11-27T18:00:00Z",
)
```

- `insertar_medicion` valida campos obligatorios, números finitos y humedad entre 0 y 100; usa SQL parametrizado y una transacción.
- `recibida_en` se genera en UTC si se omite; ambas fechas se normalizan a UTC con sufijo `Z`.
- La ruta se toma del argumento `db_path`, de la variable `DB_PATH` o, por defecto, de `server/mediciones.db`.
- Cada llamada abre y cierra su propia conexión. Solo el proceso servidor debe abrir el archivo.

### Consultas y última medición (MDS-22)

`server/database.py` expone además:

```python
from server.database import consultar_mediciones, consultar_ultima

historial = consultar_mediciones()             # ordenado por medida_en e id
recientes = consultar_mediciones(limite=10)    # opcional, entero positivo
ultima = consultar_ultima()                    # None si no hay registros
```

El esquema crea `idx_mediciones_fecha` sobre `medida_en`; las consultas de historial y última medición usan ese índice (`USING INDEX`) sin ordenar en una tabla temporal. `consultar_ultima` desempata por `id` mayor cuando dos lecturas comparten `medida_en`.

## API REST

| Método | Ruta | Respuesta |
|---|---|---|
| POST | `/mediciones` | 201 al guardar; 400 si datos inválidos |
| GET | `/mediciones/ultima` | 200 con última lectura; 404 sin registros |
| GET | `/mediciones` | 200 con historial cronológico; lista vacía si no hay datos |
| GET | `/mediciones?desde=2026-11-27&hasta=2026-11-30` | 200 con historial filtrado; 400 si fechas inválidas |

Ejemplo de POST:

```json
{
  "temperatura": 26.5,
  "humedad": 65.2,
  "medida_en": "2026-11-27T18:00:00Z"
}
```

El servidor asigna id y recibida_en. Las fechas de filtro representan días en America/Bogota: inicio inclusivo y comienzo del día posterior al final exclusivo, convertidos a UTC. Las solicitudes tienen timeout y no bloquean el hilo de Tkinter.

### POST /mediciones implementado (MDS-19)

`server/app.py` implementa el endpoint sobre `server/database.py`:

- Exige un objeto JSON con `temperatura`, `humedad` y `medida_en`.
- Rechaza booleanos, textos y números no finitos; humedad fuera de 0–100 y temperatura fuera de 0–50 °C (ficha del Grove Temperature & Humidity Sensor documentado en Confluence; confirmar con el kit si usa otra revisión).
- Acepta `medida_en` ISO 8601 con zona horaria y la normaliza a UTC con sufijo `Z`.
- El servidor asigna `id` y `recibida_en`; responde 201 solo después del commit.
- Entrada inválida: 400 con `{"error": "..."}` y sin insertar filas.
- Fallo de almacenamiento: 500 controlado con `{"error": "no se pudo guardar la medicion"}`.

Ejemplo verificado para Cristian:

```bash
curl -i -X POST http://127.0.0.1:5000/mediciones \
  -H 'Content-Type: application/json' \
  -d '{"temperatura": 26.5, "humedad": 65.2, "medida_en": "2026-11-27T13:00:00-05:00"}'
```

```http
HTTP/1.1 201 CREATED
Content-Type: application/json
```

```json
{
  "id": 1,
  "temperatura": 26.5,
  "humedad": 65.2,
  "medida_en": "2026-11-27T18:00:00Z",
  "recibida_en": "2026-12-10T23:43:25.123456Z"
}
```

Respuesta de entrada inválida:

```json
{"error": "temperatura debe estar entre 0 y 50 °C"}
```

Pruebas: `python -m unittest discover -s tests -v` cubre petición válida, JSON malformado, cuerpo no objeto, campos y tipos inválidos, rangos, números no finitos, fecha inválida, fallo de escritura y persistencia tras recrear la app con el mismo archivo temporal.

### GET /mediciones/ultima implementado (MDS-33)

`GET /mediciones/ultima` devuelve 200 con la lectura más reciente: mayor `medida_en` y, en empate, `id` mayor. Si la base está vacía responde 404 con `{"error": "no hay mediciones registradas"}`. Un fallo de SQLite/OSError responde 500 controlado.

```bash
curl -i http://127.0.0.1:5000/mediciones/ultima
```

```json
{
  "id": 3,
  "temperatura": 27.0,
  "humedad": 70.0,
  "medida_en": "2026-11-27T18:00:10Z",
  "recibida_en": "2026-11-27T18:00:12.000000Z"
}
```

El cliente de escritorio (MDS-28) usa `temperatura`, `humedad` y `medida_en`; interpreta 404 como "sin mediciones" y muestra un error de conexión para otros fallos. Pruebas: `tests/test_ultima.py`.

### GET /mediciones implementado (MDS-23)

`GET /mediciones` devuelve 200 con una lista JSON de todas las lecturas, de la más antigua a la más reciente por `medida_en` y, en empate, por `id` ascendente. Una base vacía devuelve `[]`. Cada elemento conserva las unidades del contrato: `temperatura` en °C, `humedad` en % y fechas UTC con sufijo `Z`.

```bash
curl -s http://127.0.0.1:5000/mediciones
```

```json
[
  {"id": 2, "temperatura": 25.0, "humedad": 60.0, "medida_en": "2026-11-27T18:00:00Z", "recibida_en": "2026-11-27T18:00:01.000000Z"},
  {"id": 1, "temperatura": 26.5, "humedad": 65.2, "medida_en": "2026-11-27T18:00:10Z", "recibida_en": "2026-11-27T18:00:11.000000Z"},
  {"id": 3, "temperatura": 27.0, "humedad": 70.0, "medida_en": "2026-11-27T18:00:10Z", "recibida_en": "2026-11-27T18:00:12.000000Z"}
]
```


### Historial en Tkinter implementado (MDS-24)

`client/api_client.py` consulta `GET /mediciones` con la biblioteca estándar (`urllib`) y timeout configurable. La URL y el timeout se toman de los argumentos o de las variables de entorno `SERVER_URL` (por defecto `http://127.0.0.1:5000`) y `TIMEOUT_SEGUNDOS` (por defecto 5 s). Convierte `medida_en` de UTC a la hora local, valida los campos y ordena cronológicamente por fecha, con `id` como desempate.

`client/app.py` expone `HistorialFrame`, una vista Tkinter/ttk con `ttk.Treeview` y tres columnas: fecha y hora local, temperatura (°C) y humedad (%). El botón **Refrescar** lanza la consulta en un hilo `daemon`; el resultado se publica en una cola y la tabla se actualiza desde `root.after`, sin bloquear el hilo de la interfaz. Los estados se distinguen de forma explícita:

- historial vacío: `Historial vacío: todavía no hay mediciones registradas.` y 0 filas;
- error de conexión o servidor detenido: `Error de conexión: no se pudo cargar el historial. ...` y 0 filas.

```bash
python -m client.app
```

`client/historial.py` contiene el `ModeloHistorial`, independiente de Tkinter, que llena cualquier objeto compatible con `ttk.Treeview` y notifica el estado. Las pruebas `tests/test_historial_tkinter.py` cubren varias filas con hora local, historial vacío, error de conexión, timeout configurable y una respuesta `[]`; no abren ventanas ni levantan un servidor real:

```bash
python -m unittest discover -s tests -p "test_historial_tkinter.py" -v
```


### Filtro por fechas implementado (MDS-43)

`GET /mediciones?desde=AAAA-MM-DD&hasta=AAAA-MM-DD` filtra por días de `America/Bogota`:

- `desde` es inclusivo desde las 00:00 de ese día; `hasta` incluye todo el día final (límite exclusivo en la medianoche del día siguiente).
- Los límites se convierten a UTC antes de consultar SQLite, con SQL parametrizado y orden estable por `medida_en` e `id`.
- `desde` y `hasta` son independientes: si falta uno, ese extremo queda abierto. Un parámetro vacío o con solo espacios equivale a ausente, de modo que "Limpiar" en Tkinter no envía filtro.
- Formato estricto `AAAA-MM-DD`; fechas imposibles, formatos inválidos o `desde > hasta` responden 400 con `{"error": "..."}`.
- Un rango válido sin filas responde 200 con `[]`; sin filtros responde 200 con todo el historial.

```bash
curl -s 'http://127.0.0.1:5000/mediciones?desde=2026-11-27&hasta=2026-11-28'
```


### Gráfica de temperatura implementada (MDS-45)

`client/charts.py` ofrece una gráfica de líneas reutilizable para Tkinter con Matplotlib y `FigureCanvasTkAgg`:

- `GraficaTemperatura` crea una sola `Figure` y un solo `Axes`; cada llamada a `actualizar()` limpia y redibuja esos mismos objetos, sin acumular figuras en cada refresco.
- `preparar_datos_temperatura()` ordena las lecturas por `medida_en` y desempata por `id`, aunque el historial llegue desordenado.
- Acepta `desde` y `hasta` opcionales (`date`, `datetime` o texto ISO 8601) para respetar el intervalo filtrado. Las fechas sin hora cubren el día completo en `America/Bogota`, igual que `GET /mediciones`.
- El eje horizontal es temporal y muestra hora local de `America/Bogota`; el eje vertical representa temperatura en °C.
- Sin datos para el intervalo, el área de la gráfica muestra `No hay datos de temperatura para el intervalo seleccionado.` sin lanzar errores ni bloquear la ventana.
- Las filas incompletas o con valores inválidos se omiten para no romper la interfaz.

Ejemplo de integración del componente en una ventana Tkinter:

```python
from client.charts import GraficaTemperatura

grafica = GraficaTemperatura(contenedor)
grafica.widget.pack(fill="both", expand=True)
# Tras consultar GET /mediciones y aplicar o limpiar el filtro:
grafica.actualizar(historial, desde=desde, hasta=hasta)
```

Pruebas del componente: `python -m unittest tests.test_grafica_temperatura -v`.

### Validación de lecturas del sensor implementada (MDS-9)

`device/validacion.py` separa la validación de la adquisición para poder probarla sin GrovePi. Es compatible con Python 3.5, la versión instalada en la Raspberry Pi.

- `validar_lectura(temperatura, humedad)` acepta enteros o flotantes y devuelve ambos valores redondeados a dos decimales. Rechaza booleanos, textos, `NaN`, infinitos y valores fuera de 0–50 °C o 0–100 %.
- `crear_medicion(temperatura, humedad, reloj=None)` valida la lectura y construye el contrato `temperatura`, `humedad` y `medida_en` en UTC. Un `datetime` sin zona se interpreta como UTC; un reloj inyectable mantiene las pruebas deterministas.
- `validar_medicion(medicion)` valida un objeto completo, normaliza `medida_en` a UTC con sufijo `Z` y conserva campos adicionales como `simulado` o `unidades`. La entrada no se modifica. Rechaza fechas sin zona horaria, formatos inválidos, fechas imposibles y desplazamientos horarios inválidos.
- `formatear_utc(instante)` produce fechas ISO 8601 con segundos y sufijo `Z`, sin microsegundos.

La integración con el lector GrovePi de `device/sensor.py` (MDS-6) y con el envío HTTP (MDS-27) queda pendiente hasta que esas ramas se fusionen en `dev`; este cambio no modifica la adquisición ni el transporte.

Pruebas: `py -m unittest tests.test_validacion tests.test_reintentos tests.test_registro tests.test_recuperacion -v`.

### Reintentos, registro y recuperación (MDS-20 / MDS-21)

- `device/reintentos.py` reintenta una lectura nula, una excepción o un valor inválido hasta `intentos` veces (el primer intento cuenta) con `espera_segundos` entre fallos. Al agotarse, registra `muestra omitida` y devuelve `None` para que `ejecutar` continúe con la siguiente muestra. Antes de transmitir vuelve a validar con `validar_medicion`, de modo que el transporte nunca recibe muestras inválidas.
- `device/registro.py` agrega una línea UTC por evento con `fecha`, `intento`, `motivo` y `recuperacion`. Crea la carpeta del archivo, limpia saltos de línea del motivo y no escribe en la salida estándar. La ruta se resuelve con el argumento `ruta`, la variable `LOG_PATH` o `validacion_sensor.log` por defecto.
- `device/demo_reintentos.py` reproduce sin hardware la secuencia nulo, excepción, humedad fuera de rango, recuperación, omisión y límites válidos. El resumen se imprime una sola vez; el detalle queda en el log.
- `.gitignore` incluye `*.log` para que la evidencia local no se suba al repositorio.

Secuencia de QA:

```text
py -m device.demo_reintentos --log qa_validacion_sensor.log --espera 0
Get-Content qa_validacion_sensor.log
```

Resultado esperado: 4 muestras intentadas, 3 mediciones válidas transmitidas `(26.5, 65.2)`, `(0.0, 0.0)`, `(50.0, 100.0)`, 1 muestra omitida, 10 lecturas consumidas y 8 líneas de log.
