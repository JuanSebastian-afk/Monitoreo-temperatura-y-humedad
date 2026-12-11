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
│   ├── charts.py          # Gráficas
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

## Requisitos

- Git y Python 3.11 o superior para servidor, cliente y simulador (propuesta por confirmar).
- Tkinter disponible (`python -m tkinter`); en Linux puede requerir instalar Tk con el gestor de paquetes.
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

### Aplicación de escritorio

El cliente Tkinter consulta `GET /mediciones/ultima` y muestra temperatura,
humedad y fecha/hora en hora local. Requiere que el servidor esté disponible
con el endpoint de la última medición (MDS-33); no necesita dependencias
adicionales de Python.

Desde la raíz, con el entorno virtual activo:

```bash
python -m client.app
```

También se puede indicar otra URL o intervalo:

```bash
python -m client.app --url http://192.168.1.10:5000/mediciones/ultima --intervalo 7
```

La URL es configurable con `--url`, `MEDICIONES_URL` (URL completa) o
`SERVER_URL` (URL base del servidor). El intervalo automático debe estar entre
5 y 10 segundos (7 por defecto). El botón **Actualizar ahora** y la tecla F5
solicitan una consulta inmediata sin bloquear la ventana; las consultas se
ejecutan en hilos en segundo plano y los widgets se actualizan con
`root.after`. Si aún no hay mediciones o el servidor no responde, la ventana
muestra un mensaje claro sin cerrarse.

Para probar con hardware, iniciar Flask con `--host 0.0.0.0` en una red local autorizada, sin debug. Configurar la IP LAN del servidor en dispositivo y cliente; permitir el puerto 5000 solo en la red autorizada. No exponer el servidor de desarrollo a internet. Ejecutar `python -m device.sensor` en Raspberry Pi cuando esté implementado.

Configuración prevista: `SERVER_URL` (http://127.0.0.1:5000), `INTERVALO_SEGUNDOS` (10), `DB_PATH` (ruta SQLite).

## Pruebas e integración continua

- Pruebas unitarias de validación y persistencia con SQLite temporal.
- Pruebas del cliente de escritorio con respuestas HTTP simuladas (200, 404 y error de red), sin levantar el servidor ni abrir una ventana.
- Caja negra: POST válido/inválido, última lectura, historial vacío, filtros y persistencia tras reinicio.
- Integración con simulador y hardware real; desconexión, recuperación y actualización de GUI.
- Comando: `python -m unittest discover -s tests -v`.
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
