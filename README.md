# Monitoreo de temperatura y humedad

Proyecto de Metodologías de Desarrollo de Software de la Universidad del Valle. El monitor registra temperatura (°C) y humedad relativa (%) con fecha y hora para consultar desde otro equipo cómo cambia el ambiente del laboratorio.

En el diseño de entrega, la Raspberry Pi y su sensor GrovePi+ producen las lecturas. Un servidor Flask en el PC las recibe por HTTP/JSON y las guarda en SQLite. El cliente de escritorio Tkinter consulta al servidor. La base permanece en el PC y conserva las mediciones entre reinicios.

[Ejecución local](#ejecutar-en-un-solo-computador) · [Laboratorio con Raspberry Pi](#ejecutar-en-el-laboratorio-con-la-raspberry-pi) · [Contrato de la API](#contrato-de-la-api)

## Arquitectura y tecnologías

```mermaid
flowchart TD
    kit["Sensor Grove y Raspberry Pi"] -->|JSON por línea| envio["Envío HTTP de laboratorio"]
    sim["Simulador en el PC"] -->|JSON por línea| envio
    envio -->|POST /mediciones| api["Servidor Flask en el PC"]
    gui["Historial en Tkinter"] -->|GET /mediciones| api
    api -->|Lista JSON| gui
    api <-->|SQL| db[("SQLite")]
```

La Raspberry y el simulador producen el mismo conjunto de datos. En la demostración, el comando de envío toma cada línea JSON y la publica en Flask. El escritorio obtiene por la API las filas que muestra al pulsar **Refrescar**.

| Componente | Tecnología | Responsabilidad |
|---|---|---|
| Adquisición | Raspberry Pi, GrovePi+ y Python | Medir temperatura y humedad con el kit. El simulador permite ensayar sin el sensor. |
| Servidor | Flask, HTTP y JSON | Validar los campos, registrar la hora de recepción y responder a las consultas. |
| Persistencia | SQLite y `sqlite3` | Conservar las mediciones y consultar por instante de captura. |
| Escritorio | Tkinter/ttk y `urllib` | Consultar el historial en segundo plano y mostrar los valores en unidades y hora local. |
| Gráficas | Matplotlib | Dibujar la serie temporal de temperatura a partir del historial. El componente está en `client/charts.py`. |
| Pruebas y seguimiento | `unittest`, cliente de pruebas de Flask, GitHub, Jira y Confluence | Verificar el comportamiento y vincular los cambios con sus historias. |

## Ejecutar en un solo computador

Se necesitan Git, Python 3.11 o posterior y una sesión gráfica para abrir la ventana. Los comandos usan la rama de integración `dev`. Para reproducir una entrega publicada, selecciona su revisión o etiqueta.

```sh
git clone --branch dev https://github.com/JuanSebastian-afk/Monitoreo-temperatura-y-humedad.git
cd Monitoreo-temperatura-y-humedad
```

**Linux** (Bash o Zsh):

```sh
python3 -m venv .venv
source .venv/bin/activate
```

**Windows** (PowerShell):

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Instala Flask, los datos de zonas horarias y las dependencias gráficas. SQLite y el simulador vienen con Python. En Linux, si falta Tk, instala el paquete de tu distribución (por ejemplo, `tk` en Arch o `python3-tk` en Debian/Ubuntu).

```sh
python -m pip install Flask tzdata -r client/requirements.txt
python -m tkinter
```

Cierra la ventana de prueba de Tk. Abre dos terminales en la raíz del repositorio y activa el mismo entorno en ambas. Para ejecutar el monitor:

1. **Terminal 1, servidor.** Para separar el ensayo de los registros del laboratorio, establece `export DB_PATH="$PWD/demo.sqlite3"` en Linux o `$env:DB_PATH = "$PWD/demo.sqlite3"` en PowerShell. Inicia Flask y deja esta terminal abierta.

   ```sh
   python -m flask --app server.app:create_app run --host 127.0.0.1 --port 5000
   ```

2. **Terminal 2, generar y enviar tres muestras.** El simulador imprime JSON, una línea por muestra. El siguiente comando publica esas líneas en Flask. Usa el bloque de tu sistema.

   **Linux**
   ```bash
   python -m device.simulator --semilla 7 --cantidad 3 --intervalo 0 |
     while IFS= read -r muestra; do
       curl --fail --silent --show-error -H 'Content-Type: application/json' \
         --data-binary "$muestra" http://127.0.0.1:5000/mediciones || break
     done
   ```

   **Windows**
   ```powershell
   python -m device.simulator --semilla 7 --cantidad 3 --intervalo 0 |
     ForEach-Object {
       Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:5000/mediciones' -ContentType 'application/json' -Body $_
     }
   ```

3. **Terminal 2, escritorio.** Ejecuta `python -m client.app` y pulsa **Refrescar**. En una base nueva aparecen tres filas con hora local, temperatura y humedad. También puedes abrir [la última lectura](http://127.0.0.1:5000/mediciones/ultima) y [el historial JSON](http://127.0.0.1:5000/mediciones) en el navegador. Anota un `id`, reinicia Flask sobre el mismo `DB_PATH` y comprueba que sigue en el historial.

Para repetir únicamente la generación local, ejecuta `python -m device.simulator --semilla 7 --cantidad 3 --intervalo 0`. Usa bases distintas para simulación y sensor real: el esquema guarda los valores y las fechas, no el origen de la muestra.

## Ejecutar en el laboratorio con la Raspberry Pi

1. En el **PC servidor**, selecciona el archivo SQLite de la práctica con `DB_PATH`. Inicia `python -m flask --app server.app:create_app run --host 0.0.0.0 --port 5000` dentro de la LAN del laboratorio. Habilita el puerto 5000 para los equipos de esa red. Mantén desactivado el depurador.
2. En el **PC del escritorio**, instala las dependencias como arriba. Configura, por ejemplo, `export SERVER_URL=http://192.168.1.20:5000` en Linux o `$env:SERVER_URL = 'http://192.168.1.20:5000'` en PowerShell. Sustituye la IP por la del servidor. Ejecuta `python -m client.app`.
3. En la **Raspberry**, con el controlador GrovePi instalado y el sensor conectado al puerto digital correcto, usa la revisión que contenga `device/sensor.py`. El lector de consola está disponible en la rama `feature/MDS-6-lectura-sensor`. En una copia del repositorio en la Pi, selecciona esa rama con `git switch feature/MDS-6-lectura-sensor` si tu revisión de entrega aún no contiene el lector. Comprueba las opciones con `python3 -m device.sensor --help`. Ejemplo para un sensor de tipo 0 en D4:

   ```sh
   python3 -m device.sensor --pin 4 --tipo 0 --cantidad 3
   ```

4. Para probar el recorrido completo con el lector de consola, envía **sus** muestras desde la Pi. Ajusta IP, puerto digital y tipo a tu montaje. El servidor devuelve un registro con `id` por cada escritura confirmada.

   ```bash
   export SERVER_URL=http://192.168.1.20:5000
   python3 -m device.sensor --pin 4 --tipo 0 --cantidad 3 |
     while IFS= read -r muestra; do
       curl --fail --silent --show-error -H 'Content-Type: application/json' \
         --data-binary "$muestra" "$SERVER_URL/mediciones" || break
     done
   ```

Pulsa **Refrescar** en el escritorio y compara hora y valores con la muestra del kit. Este recorrido manual permite probar la LAN antes de integrar el envío autónomo y su recuperación ante fallos (MDS-27).

## Estructura del repositorio

Archivos principales de la rama de integración:

```text
├── device/
│   ├── __init__.py
│   ├── validacion.py         # Validación de lecturas del sensor
│   ├── reintentos.py         # Reintentos y omisión de muestras inválidas
│   ├── registro.py           # Log de validación y recuperación
│   ├── demo_reintentos.py    # Secuencia de QA sin hardware
│   └── simulator.py          # Generación de muestras para el ensayo
├── server/
│   ├── app.py                # Rutas HTTP y validación
│   ├── database.py           # Escritura y consultas SQLite
│   └── schema.sql            # Tabla e índice
├── client/
│   ├── app.py                # Ventana y botón Refrescar
│   ├── api_client.py         # Consulta HTTP del historial
│   ├── historial.py          # Datos de la tabla y estados de consulta
│   ├── charts.py             # Componente gráfico de temperatura
│   └── requirements.txt
├── tests/                    # API, persistencia, simulador y escritorio
├── docs/
│   └── referencia-tecnica.md
├── .gitignore
└── README.md
```

El apartado de ejecución en el laboratorio indica la rama que contiene `device/sensor.py`.

## Modelo de datos

```mermaid
erDiagram
    mediciones {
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

DDL propuesto para `server/schema.sql`:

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

`server/database.py` implementa el acceso previsto. Inicializar al arrancar y usar una conexión por solicitud:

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

## API REST (contrato propuesto)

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

Integración con el cliente (MDS-24, Oscar): consumir con timeout, mostrar `medida_en` en hora local y las columnas temperatura (°C) y humedad (%), y distinguir `[]` (historial vacío) de un error HTTP o de conexión. La verificación desde un cliente HTTP externo (urllib) está en `tests/test_historial_http.py`; comprueba orden, desempate por id, unidades y normalización a UTC.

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

Este PR (`feature/MDS-12-historial`) incluye MDS-24 (tabla Tkinter, Oscar) y debe incluir MDS-25 (verificación/limpieza, Samuel). No crear ramas nuevas para la misma HU.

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

Contrato acordado con Oscar (MDS-44): los controles Tkinter deben omitir el parámetro al limpiar, enviar solo los extremos diligenciados, mostrar el error 400 y distinguir `[]` de un fallo de conexión. La rama de MDS-44 aún no está publicada; su integración y la verificación visual de Aplicar/Limpiar quedan pendientes en este PR.

### Gráfica de temperatura implementada (MDS-45)

`client/charts.py` ofrece una gráfica de líneas reutilizable para Tkinter con Matplotlib y `FigureCanvasTkAgg`:

- `GraficaTemperatura` crea una sola `Figure` y un solo `Axes`; cada llamada a `actualizar()` limpia y redibuja esos mismos objetos, sin acumular figuras en cada refresco.
- `preparar_datos_temperatura()` ordena las lecturas por `medida_en` y desempata por `id`, aunque el historial llegue desordenado.
- Acepta `desde` y `hasta` opcionales (`date`, `datetime` o texto ISO 8601) para respetar el intervalo filtrado. Las fechas sin hora cubren el día completo en `America/Bogota`, igual que `GET /mediciones`.
- El eje horizontal es temporal y muestra hora local de `America/Bogota`; el eje vertical representa temperatura en °C.
- Sin datos para el intervalo, el área de la gráfica muestra `No hay datos de temperatura para el intervalo seleccionado.` sin lanzar errores ni bloquear la ventana.
- Las filas incompletas o con valores inválidos se omiten para no romper la interfaz.

Uso previsto desde la ventana Tkinter:

```python
from client.charts import GraficaTemperatura

grafica = GraficaTemperatura(contenedor)
grafica.widget.pack(fill="both", expand=True)
# Tras consultar GET /mediciones y aplicar o limpiar el filtro:
grafica.actualizar(historial, desde=desde, hasta=hasta)
```

Pruebas del componente: `python -m unittest tests.test_grafica_temperatura -v`.

### Grafica de humedad implementada (MDS-47)

`client/charts.py` tambien expone `GraficaHumedad` / `renderizar_humedad` / `preparar_datos_humedad`, reutilizando el mismo componente Matplotlib (una sola `Figure`/`Axes` por grafica, sin crear figuras nuevas en cada refresco).

- Usa los registros del historial visible y el filtro (`desde`/`hasta`) con eje X temporal (America/Bogota) y eje Y independiente en `%`.
- Lista vacia o intervalo sin datos: muestra `No hay datos de humedad para el intervalo seleccionado.` sin romper la ventana.
- `client/app.py` actualiza temperatura y humedad en cada refresco (Aplicar/Limpiar/Refrescar), reutilizando las mismas instancias.

Juego de lecturas reproducible para revision de MDS-48 (`LECTURAS_MDS48`, incluye limites 0 % y 100 % y una fila invalida que se omite):

```python
LECTURAS_MDS48 = [
    {"id": 1, "temperatura": 21.0, "humedad": 0.0,   "medida_en": "2026-11-27T18:00:00Z"},
    {"id": 2, "temperatura": 22.5, "humedad": 50.0,  "medida_en": "2026-11-27T18:10:00Z"},
    {"id": 3, "temperatura": 23.0, "humedad": 100.0, "medida_en": "2026-11-27T18:20:00Z"},
    {"id": 4, "temperatura": 24.0, "humedad": None,  "medida_en": "2026-11-27T18:30:00Z"},
]
```

Pruebas del componente/integracion: `python -m unittest tests.test_grafica_humedad tests.test_integracion_graficas_historial -v`.

## Requisitos

- Git y Python 3.11 o superior para servidor, cliente y simulador (propuesta por confirmar). El cliente del dispositivo (`device/api_client.py`) debe funcionar además en Python 3.5.3.
- Tkinter disponible (`python -m tkinter`); en Linux puede requerir instalar Tk con el gestor de paquetes.
- Matplotlib para el cliente (`client/requirements.txt`); el dispositivo y el servidor no lo necesitan. En la Raspberry Pi, instalar `device/requirements.txt` con el `pip` del sistema.
- Raspberry Pi con GrovePi y Python compatibles con el sistema del laboratorio. No necesita Flask ni Matplotlib.

## Instalación y ejecución (previstas)

Estos comandos funcionarán cuando se implementen los módulos y archivos de dependencias.

```bash
git clone https://github.com/JuanSebastian-afk/Monitoreo-temperatura-y-humedad.git
cd Monitoreo-temperatura-y-humedad
python -m venv .venv
```

Activación en Windows PowerShell: `.\.venv\Scripts\Activate.ps1`. En Linux/macOS: `source .venv/bin/activate`.

```bash
python -m pip install -r server/requirements.txt -r client/requirements.txt -r device/requirements.txt
```

Instalar GrovePi aparte solo en el dispositivo real según las instrucciones del laboratorio.

Desde la raíz, en tres terminales con el entorno activo:

```bash
# Terminal 1
python -m flask --app server.app run --host 127.0.0.1 --port 5000
# Terminal 2
python -m device.simulator
# Terminal 3
python -m client.app
```

Para probar con hardware, iniciar Flask con `--host 0.0.0.0` en una red local autorizada, sin debug. Configurar la IP LAN del servidor en dispositivo y cliente; permitir el puerto 5000 solo en la red autorizada. No exponer el servidor de desarrollo a internet. Ejecutar `python -m device.sensor` en Raspberry Pi cuando esté implementado.

Configuración: `SERVER_URL` (http://127.0.0.1:5000), `TIMEOUT_SEGUNDOS` (5), `INTERVALO_SEGUNDOS` (10), `DB_PATH` (ruta SQLite).

### Simulador sin hardware (MDS-26)

`device/simulator.py` genera lecturas sintéticas con el mismo contrato JSON del dispositivo (`temperatura`, `humedad` y `medida_en` en UTC) y agrega `"simulado": true` al escribir la salida local. No requiere GrovePi ni dependencias externas.

Comando para producir tres muestras sin hardware:

```bash
python -m device.simulator --semilla 7 --cantidad 3 --intervalo 0
```

Salida de ejemplo (los valores dependen de la semilla y del instante):

```json
{"simulado": true, "temperatura": 22.53, "humedad": 42.54, "medida_en": "2026-11-27T18:00:00Z"}
{"simulado": true, "temperatura": 27.11, "humedad": 38.62, "medida_en": "2026-11-27T18:00:10Z"}
{"simulado": true, "temperatura": 25.5, "humedad": 53.28, "medida_en": "2026-11-27T18:00:20Z"}
```

- `--semilla` fija la secuencia para reproducir resultados.
- `--cantidad` limita las muestras; si se omite, el proceso continúa hasta `Ctrl+C`.
- `--intervalo` define los segundos entre muestras; también se puede configurar con `INTERVALO_SEGUNDOS` (10 por defecto). El valor `0` no espera entre muestras.
- La generación (`generar_medicion`) y el transporte (`SalidaLocal`) están separados. Antes de MDS-30 basta la salida local; después se podrá inyectar un transporte que use el mismo cliente HTTP del dispositivo sin cambiar la generación.
- Al integrar las lecturas con el servidor, usar una base de prueba (`DB_PATH` temporal o `db_path`), nunca `server/mediciones.db` durante las pruebas.
- Pruebas del simulador: `python -m unittest tests.test_simulator -v`.

### Envío de mediciones desde el dispositivo (MDS-27 MDS-30 MDS-31)

`device/api_client.py` implementa el transporte HTTP del dispositivo con `requests`. Se ejecuta en la Raspberry Pi con Python 3.5.3: no usa f-strings, anotaciones de variables, dataclasses ni funciones de 3.6+. `device/requirements.txt` instala una versión de `requests` compatible con esa versión.

- `ClienteHTTP(base_url=None, timeout=None, sesion=None)` lee `SERVER_URL` (por defecto `http://127.0.0.1:5000`) y `TIMEOUT_SEGUNDOS` (5 s).
- `enviar(medicion)` valida temperatura entre 0 y 50 °C y humedad entre 0 y 100 %, y envía a `POST /mediciones` solo `temperatura`, `humedad` y `medida_en`; descarta `simulado`, `unidades` y cualquier campo extra.
- HTTP 201: `ResultadoEnvio.aceptada` es `True` y el envío se registra en el log.
- HTTP 400: se informa el rechazo del servidor y la muestra no se reintenta.
- Fallo de red o timeout: se registra como advertencia y `enviar` devuelve un resultado no aceptado; el siguiente ciclo continúa.
- Una muestra inválida no genera solicitud HTTP.

`device/simulator.py --enviar` usa ese mismo cliente. Sin `--enviar` conserva la salida local y no requiere `requests`.

```bash
# Servidor Flask en otra terminal
py -m flask --app server.app run --host 127.0.0.1 --port 5000

# Tres muestras simuladas enviadas al servidor
py -m device.simulator --enviar --semilla 7 --cantidad 3 --intervalo 0
```

Variables: `SERVER_URL`, `TIMEOUT_SEGUNDOS` (5 s) e `INTERVALO_SEGUNDOS` (10 s por defecto).

Pruebas: `py -m unittest tests.test_api_client_device -v` cubre 201, 400, muestra inválida, timeout, recuperación ciclo a ciclo y un `POST` real contra Flask con una base SQLite temporal (8 pruebas). La integración con el simulador se prueba en `tests/test_simulator.py`.

#### Integración pendiente con el sensor real (MDS-6)

`device/sensor.py` aún no está en `dev`. Cuando llegue, debe:

1. importar `ClienteHTTP` desde `device.api_client`, sin duplicar la lógica HTTP;
2. convertir cada lectura del GrovePi al diccionario `{"temperatura": ..., "humedad": ..., "medida_en": ...}`;
3. crear un solo cliente por proceso y llamar `enviar(...)` en el bucle, respetando `INTERVALO_SEGUNDOS` (10 s inicial);
4. mantenerse compatible con Python 3.5.3 y no enviar muestras inválidas.

El simulador no necesita cambios: la generación y el transporte ya están separados.

#### Prueba en red local (MDS-32, Christopher)

En el equipo servidor, con la IP LAN visible (`ipconfig` o `ip addr`) y el puerto 5000 permitido solo en la red autorizada:

```bash
py -m flask --app server.app run --host 0.0.0.0 --port 5000
```

Desde otro equipo de la misma red (Windows PowerShell):

```powershell
$env:SERVER_URL = "http://IP_DEL_SERVIDOR:5000"
$env:TIMEOUT_SEGUNDOS = "5"
py -m device.simulator --enviar --semilla 7 --cantidad 3 --intervalo 0
```

Revisión esperada:

- el simulador muestra tres líneas `INFO Medicion aceptada ...` y termina con código 0;
- `curl.exe http://IP_DEL_SERVIDOR:5000/mediciones/ultima` responde 200 con la última lectura (`medida_en` en UTC);
- `curl.exe http://IP_DEL_SERVIDOR:5000/mediciones` contiene las tres muestras;
- con el servidor detenido, el comando no se interrumpe y registra `WARNING No se pudo enviar ...`; al reiniciarlo, un nuevo ciclo vuelve a enviar (recuperación);
- `server/mediciones.db` no se versiona: la prueba de red usa el archivo normal del servidor, mientras las pruebas unitarias usan SQLite temporal.

## Pruebas e integración continua

- Pruebas unitarias de validación y persistencia con SQLite temporal.
- Vista de historial sin ventana ni servidor real: varias filas, historial vacío y error de conexión.
- Caja negra: POST válido/inválido, última lectura, historial vacío, filtros y persistencia tras reinicio.
- Integración con simulador y hardware real; desconexión, recuperación y actualización de GUI.
- Comando: `python -m unittest discover -s tests -v`.
- GitHub Actions: `.github/workflows/pruebas.yml` se ejecuta en cada PR hacia `dev`, instala Flask, `tzdata`, Matplotlib y `requests`, usa una SQLite temporal y falla de forma visible si no descubre ninguna prueba. No instala GrovePi ni depende de la Pi.
- Resultado del workflow: [GitHub Actions — Pruebas](https://github.com/JuanSebastian-afk/Monitoreo-temperatura-y-humedad/actions/workflows/pruebas.yml).

## Gestión del proyecto

[Jira — Backlog MDS](https://metodologias-univalle.atlassian.net/issues?jql=project%20%3D%20MDS%20ORDER%20BY%20key%20ASC). Confluence para documentación técnica y seguimiento.

| Versión | Fecha prevista | Alcance |
|---|---|---|
| v1.0 | 30/11/2026 | Adquisición y almacenamiento |
| v1.1 | 02/12/2026 | Monitoreo y estado de conexión |
| v2.0 | 04/12/2026 | Historial, pruebas y entrega |

Los filtros y gráficos quedan sin versión comprometida.

## Convenciones

- Python en snake_case, nombres del dominio en español, sin tildes ni ñ en identificadores.
- Separar adquisición, comunicación, persistencia e interfaz.
- No subir .env, entornos virtuales, bases de datos, logs ni credenciales; preparar .gitignore.
- Acordar cambios de esquema y contrato JSON con el equipo; incluir pruebas y clave Jira en cada cambio.

## Flujo de trabajo con Git

Propuesta alineada con MDS-7: `main` estable, `dev` como integración y una rama por incidencia. Crear `dev` tras inicializar el repositorio y acordar el flujo con el equipo.

```bash
git switch dev
git pull
git switch -c feature/MDS-40-filtros-fecha
# Realizar cambios y pruebas
git add .
git commit -m "MDS-40 Agrega filtros por fecha"
git push -u origin feature/MDS-40-filtros-fecha
```

Abrir PR hacia dev, revisar y probar antes de integrar. Para cada entrega, PR de dev hacia main. No trabajar directamente en main. Usar claves MDS-XX en ramas, commits y títulos de PR. La vinculación automática requiere autorizar GitHub for Atlassian; los enlaces por sí solos no confirman la integración.

### Rama compartida por HU y PR hacia `dev`

Pasos que faltaban para integrar una HU sin duplicar ramas:

1. El coordinador parte de `origin/dev` actualizado y publica una sola rama por HU:
   ```bash
   git fetch origin
   git switch --no-track -c chore/MDS-7-integracion-github origin/dev
   git push -u origin chore/MDS-7-integracion-github
   ```
2. Los colaboradores recuperan la misma rama; no crean otra para su subtarea:
   ```bash
   git fetch origin
   git switch --track origin/chore/MDS-7-integracion-github
   git pull --ff-only
   ```
3. Cada subtarea hace commits pequeños con la clave de la HU y, si aplica, la de la subtarea. Separar implementación, pruebas y documentación cuando sean cambios reales.
4. Abrir un único PR de la rama de la HU hacia `dev`. Título con la clave del padre, por ejemplo `MDS-7 Integración de GitHub`; en el cuerpo enumerar las subtareas (`MDS-XX`) y el alcance.
5. El PR solo se acepta cuando el panel de Desarrollo de Jira y el check de CI del PR se pueden inspeccionar y están en verde. El workflow de CI lo aporta la subtarea MDS-49 (Samuel); si aún no está publicado, coordinar con Samuel y no reemplazarlo por una verificación manual.

### Promoción de versión de `dev` a `main`

Pasos que faltaban para cerrar una entrega:

1. Confirmar que `dev` está verde y sin PR pendientes de la versión.
2. Abrir un PR de `dev` hacia `main` con título de la versión y la clave del padre, por ejemplo `MDS-7 v1.0 Integración de GitHub`.
3. Revisar el diff completo `dev...main`, aprobar y fusionar; no hacer push directo a `main`.
4. Etiquetar la versión en el merge y publicar el tag:
   ```bash
   git switch main
   git pull --ff-only
   git tag -a v1.0 -m "MDS-7 v1.0"
   git push origin v1.0
   ```
5. Verificar el tag y el estado de `main` con `git log --oneline --decorate -5` y dejar la evidencia en Jira.

## GitHub for Atlassian: verificación

Requiere tu cuenta y permisos de administración del repositorio; no se puede verificar solo con Git local.

1. Autorizar la app en el repositorio correcto: GitHub → Settings → Applications → GitHub for Atlassian → Configure → seleccionar `JuanSebastian-afk/Monitoreo-temperatura-y-humedad` (no otra organización ni repositorio).
2. En Jira, abrir MDS-7 → panel **Desarrollo** y comprobar que aparecen la rama `chore/MDS-7-integracion-github`, el commit y el PR con la clave.
3. Evidencia real: captura del panel mostrando rama, commit y PR enlazados, más el check de CI del PR. Un enlace escrito en el README, sin el panel, no confirma la integración.

Comandos para contrastar la evidencia local antes de revisar el panel:

```bash
git log --oneline --decorate -5
git rev-parse HEAD
git ls-remote origin 'refs/heads/chore/MDS-7-integracion-github'
```

### Vincular una clave vs. Smart Commits

- **Vincular una clave**: incluir `MDS-7` (o la subtarea, p. ej. `MDS-49`) en el nombre de la rama, el mensaje de commit o el título/cuerpo del PR crea el enlace de trazabilidad en el panel de Desarrollo. No ejecuta transiciones ni registra tiempo.
- **Smart Commits**: directivas como `#comment`, `#time 1h` o `#close` dentro del mensaje de commit ejecutan acciones en Jira (comentario, trabajo, transición) cuando la integración y la cuenta están autorizadas. Requieren que el flujo permita la transición; no se activan solo por escribir la clave.
- Verificar ambos casos en el panel de MDS-7 con la rama, el commit y el PR reales; no asumir que la clave en el mensaje ya movió la incidencia.

## Después de git pull

| Si cambió... | Acción |
|---|---|
| `id` | Clave primaria asignada al guardar. Permite seguir una muestra después de reiniciar Flask. |
| `temperatura` | Valor numérico obligatorio en °C. La API acepta de 0 a 50, inclusive. |
| `humedad` | Humedad relativa en %. La API y SQLite exigen un valor entre 0 y 100, inclusive. |
| `medida_en` | Fecha y hora de captura, normalizadas a UTC. El historial se ordena por este campo y usa `id` para desempatar. |
| `recibida_en` | Fecha y hora UTC que asigna el servidor al recibir la medición. |

El índice `idx_mediciones_fecha` permite buscar por instante de captura. El [esquema SQL](server/schema.sql) contiene la definición ejecutada al inicializar la base.

## Contrato de la API

| Método | Ruta | Entrada | Respuesta |
|---|---|---|---|
| POST | `/mediciones` | Objeto JSON con temperatura, humedad y fecha con zona horaria. | `201` con el registro guardado, incluidos `id` y `recibida_en`. `400` si faltan campos o los datos son inválidos. |
| GET | `/mediciones/ultima` | Sin parámetros. | `200` con la última lectura por hora de captura. `404` si la base está vacía. |
| GET | `/mediciones` | Sin parámetros. | `200` con una lista cronológica. Una base vacía devuelve `[]`. |
| GET | `/mediciones?desde=2026-11-27&hasta=2026-11-30` | Uno o ambos extremos en formato `AAAA-MM-DD`. | `200` con las filas del intervalo o `[]`. `400` para fechas inválidas o invertidas. |

Los filtros representan días en `America/Bogota` e incluyen todo el día final. Un fallo de almacenamiento devuelve `500` con un objeto JSON de error.

Ejemplo de cuerpo para `POST /mediciones` con `Content-Type: application/json`:

```json
{
  "temperatura": 26.5,
  "humedad": 65.2,
  "medida_en": "2026-11-27T13:00:00-05:00"
}
```

La respuesta normaliza esa hora a `2026-11-27T18:00:00Z`. El cliente la convierte a hora local para mostrarla.

## Configuración

| Variable | Componente | Valor predeterminado |
|---|---|---|
| `DB_PATH` | Servidor | `server/mediciones.db` |
| `SERVER_URL` | Cliente de escritorio | `http://127.0.0.1:5000` |
| `TIMEOUT_SEGUNDOS` | Cliente HTTP del escritorio | 5 segundos |
| `INTERVALO_SEGUNDOS` | Simulador | 10 segundos. La opción `--intervalo` tiene precedencia. |

## Validación de lecturas del sensor

`device/validacion.py` concentra las reglas que debe cumplir una lectura antes de convertirse en una medición. Rechaza booleanos, textos, números no finitos y valores fuera de 0–50 °C o 0–100 %; redondea a dos decimales y normaliza `medida_en` a UTC con sufijo `Z`. El módulo es compatible con Python 3.5, la versión de la Raspberry Pi, y no requiere GrovePi ni hardware.

```python
from device.validacion import validar_lectura, crear_medicion, validar_medicion

validar_lectura(26.555, 65.234)  # (26.55, 65.23)

medicion = crear_medicion(26.5, 65.2)
# {"temperatura": 26.5, "humedad": 65.2, "medida_en": "..."}

validar_medicion({
    "temperatura": 26.5,
    "humedad": 65.2,
    "medida_en": "2026-11-27T13:00:00-05:00",
})
# medida_en queda como "2026-11-27T18:00:00Z"
```

La integración con el lector GrovePi de `device/sensor.py` (MDS-6) queda pendiente hasta que esa rama se fusione en `dev`; el módulo no modifica la adquisición ni el envío HTTP. Pruebas: `py -m unittest tests.test_validacion -v`.

## Reintentos, registro y recuperación

`device/reintentos.py` valida cada lectura y, si es nula, lanza una excepción o queda fuera de 0–50 °C / 0–100 %, reintenta hasta un máximo configurable con una espera entre intentos. Si se agotan, registra la omisión y continúa con la siguiente muestra; solo las mediciones válidas pasan al transporte.

`device/registro.py` agrega una línea por evento en UTC con `fecha`, `motivo`, `intento` y `recuperacion` (por ejemplo, `no`, `lectura valida` o `muestra omitida`). No escribe en la salida estándar. La ruta se elige con el argumento `--log`, la variable `LOG_PATH` o, por defecto, `validacion_sensor.log`; `*.log` está incluido en `.gitignore`.

Secuencia reproducible sin hardware:

```text
py -m device.demo_reintentos --log qa_validacion_sensor.log --espera 0
Get-Content qa_validacion_sensor.log
```

Salida esperada: 3 mediciones válidas transmitidas `(26.5, 65.2)`, `(0.0, 0.0)` y `(50.0, 100.0)`, 1 muestra omitida y 8 líneas de log. Los módulos de `device/` mantienen la sintaxis de Python 3.5.3 (sin f-strings, dataclasses ni anotaciones de variables). Pruebas: `py -m unittest tests.test_validacion tests.test_reintentos tests.test_registro tests.test_recuperacion -v`.

La secuencia detallada para QA está en [`docs/qa-validacion-sensor.md`](docs/qa-validacion-sensor.md).

## Pruebas y entrega

Desde la raíz, ejecuta `py -m unittest discover -s tests -v` en Windows (en la Raspberry Pi usa `python3`). Las pruebas usan bases temporales y cubren, entre otros casos, entradas inválidas, consulta vacía, orden del historial y persistencia. Para la aceptación física, registra el modelo y puerto del sensor, el ID de una lectura real y su consulta después del reinicio.

| Versión planificada | Sprints | Alcance |
|---|---|---|
| v1.0 | 1 y 2 | Adquisición, transmisión y almacenamiento. |
| v1.1 | 3 | Monitoreo y estados de conexión. |
| v2.0 | 4 | Historial y validación integrada. |

La demostración anterior funciona en etapas. En la revisión documentada de `dev` se pueden ejecutar la API, el simulador y el historial Tkinter. El ensayo físico, el envío autónomo, los estados en vivo y la evidencia de integración continua se validan con la revisión candidata. Los filtros de la API y el componente de gráfica de temperatura están documentados por separado de su integración visual.

- [Esquema SQLite, ejemplos de API, consultas y componentes gráficos](docs/referencia-tecnica.md)
- [Tablero Jira y planificación](https://metodologias-univalle.atlassian.net/jira/software/projects/MDS/boards/71/backlog) y [documentación del proyecto en Confluence](https://metodologias-univalle.atlassian.net/wiki/x/AQAGAQ)

**Flujo del equipo.** Una rama por HU, commits pequeños con su clave Jira y PR hacia `dev`. Las versiones estables se integran en `main`. Excluye entornos, bases, credenciales y logs de los commits.
