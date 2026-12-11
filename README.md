# Monitoreo de temperatura y humedad

Proyecto final de **Metodologías de Desarrollo de Software (710011C)**, Universidad del Valle.

Sistema de monitoreo ambiental con Raspberry Pi y GrovePi+, servidor Flask, almacenamiento SQLite y aplicación de escritorio Tkinter. Los componentes se comunican mediante HTTP y JSON en una red local.

> Estado: diseño inicial. La estructura, comandos y endpoints de este documento son propuestas pendientes de implementación. Entrega prevista: 4 de diciembre de 2026.

## Tecnologías

| Capa | Tecnología |
|---|---|
| Hardware | Raspberry Pi, GrovePi+, sensor de temperatura y humedad |
| Adquisición | Python, GrovePi |
| Comunicación | HTTP/JSON, requests |
| Servidor | Flask |
| Base de datos | SQLite, sqlite3 |
| Interfaz | Tkinter + ttk |
| Gráficos | Matplotlib (mejora) |
| Pruebas | unittest, cliente de pruebas Flask |
| Gestión | Jira, Confluence, Git y GitHub |
| Integración continua | GitHub Actions (prevista) |

## Arquitectura cliente-servidor

```mermaid
flowchart LR
    S[Sensor + GrovePi+] --> R[Raspberry Pi / Python]
    R -->|POST /mediciones| A[Servidor Flask]
    C[Cliente Tkinter] -->|GET /mediciones| A
    A -->|JSON| C
    A <-->|SQL| D[(SQLite)]
```

El servidor se ejecutará en un computador del equipo. La Raspberry Pi transmite lecturas y el cliente de escritorio las consulta. Solo Flask accede al archivo SQLite. Un simulador permite desarrollar sin disponer del hardware.

## Funcionalidades

- Lectura periódica de temperatura en °C y humedad relativa en %, inicialmente cada 10 segundos.
- Validación, transmisión y almacenamiento persistente con fecha y hora.
- Última medición, historial y estado de conexión.
- Mejoras del Product Backlog: filtros por fecha y gráficas independientes de temperatura y humedad (MDS-40 a MDS-42).

## Estructura del repositorio (propuesta)

```text
Monitoreo-temperatura-y-humedad/
├── device/
│   ├── sensor.py          # Lectura GrovePi
│   ├── simulator.py       # Datos simulados
│   ├── api_client.py      # Envío HTTP
│   └── requirements.txt
├── server/
│   ├── app.py             # API Flask
│   ├── database.py        # Acceso SQLite
│   ├── schema.sql
│   └── requirements.txt
├── client/
│   ├── app.py             # Ventana Tkinter
│   ├── api_client.py      # Consultas HTTP
│   ├── charts.py          # Gráfica de temperatura reutilizable
│   └── requirements.txt
├── tests/
├── docs/
├── .github/workflows/     # CI prevista
├── .gitignore
└── README.md
```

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
- Comando previsto: `python -m unittest discover -s tests -v`.
- GitHub Actions previsto para ejecutar pruebas sin hardware en los PR; aún no existe workflow.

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

## Después de git pull

| Si cambió... | Acción |
|---|---|
| requirements.txt | Reinstalar dependencias del componente |
| schema.sql | Acordar actualización y respaldar la BD |
| Contrato API | Actualizar y probar ambos clientes |
| tests/ | Ejecutar pruebas |

## Referencias

- Guía del proyecto final de Metodologías de Desarrollo de Software, Universidad del Valle.
- Diapositivas del curso: Sistemas Embebidos y BD.
- [GrovePi](https://github.com/DexterInd/GrovePi)
- [Flask](https://flask.palletsprojects.com/)
- [Tkinter](https://docs.python.org/3/library/tkinter.html)
- [SQLite](https://www.sqlite.org/docs.html)
- [Matplotlib](https://matplotlib.org/)
