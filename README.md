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

| Campo | Qué representa |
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
