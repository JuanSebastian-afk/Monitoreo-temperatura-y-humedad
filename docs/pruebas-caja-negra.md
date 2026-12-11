# Matriz de Pruebas Funcionales de Caja Negra (MDS-13)

- **Historia / Tarea:** MDS-13 (`T-3: Ejecutar pruebas funcionales de caja negra`)
- **Subtareas:**
  - **MDS-38 (Samuel Molina Aguilar):** Diseño de casos, suite automatizada `unittest` con cliente Flask y SQLite temporal, y consolidación de resultados.
  - **MDS-39 (Christopher Caicedo):** Ejecución de ensayo físico en laboratorio con Raspberry Pi + GrovePi+.
- **Rama de trabajo:** `test/MDS-13-caja-negra`
- **Comando de ejecución:** `.\.venv\Scripts\python.exe -m unittest tests/test_caja_negra.py -v`

---

## 1. Distinción de entornos de prueba

| Entorno | Fuente de datos | Transporte | Persistencia | Propósito |
|---|---|---|---|---|
| **Dobles de prueba (automatizado)** | Diccionarios JSON controlados (válidos, límites y malformados) | `app.test_client()` en memoria | SQLite en `TemporaryDirectory` | Verificar clases de equivalencia, bordes y rechazos sin efectos secundarios |
| **Simulador (`device/simulator.py`)** | `Simulador(semilla=7)` determinista en °C y % | HTTP `POST /mediciones` | SQLite temporal | Validar flujo extremo a extremo sin hardware GrovePi+ |
| **Kit físico (`MDS-39`)** | Raspberry Pi + sensor GrovePi+ en puerto digital | HTTP `POST /mediciones` en LAN | Base SQLite de laboratorio (`DB_PATH`) | Validar lectura real, desconexión física del sensor y demostración final |

---

## 2. Matriz de casos de prueba (MDS-38 · Ejecución automatizada)

| ID | Escenario / Clase | Entrada | Salida esperada | Resultado observado | Estado |
|---|---|---|---|---|---|
| **CN-01** | Base de datos vacía | `GET /mediciones/ultima` y `GET /mediciones` sin registros previos | `404` con mensaje de error en `/ultima`; `200` con `[]` en historial | `404 {"error": "no hay mediciones registradas"}` y `200 []` | **PASA** |
| **CN-02** | Clase válida estándar y base temporal | `POST /mediciones` con `{"temperatura": 24.5, "humedad": 62.0, "medida_en": "2026-12-11T10:00:00-05:00"}` | `201` con `id`, `recibida_en` UTC y `medida_en` normalizada a `2026-12-11T15:00:00Z` | `201` con `id=1`, `medida_en="2026-12-11T15:00:00Z"` y 1 fila en SQLite | **PASA** |
| **CN-03** | Valores límite de humedad (`0 %` y `100 %`) y adyacentes | `humedad` en `{0, 0.01, 99.99, 100}` vs `{-0.01, -1, 100.01, 150}` | `201` para `[0, 100]`; `400` para valores fuera de rango sin insertar filas | 4 inserciones válidas (`201`) y 4 rechazos (`400`); conteo total = 4 filas | **PASA** |
| **CN-04** | Valores límite de temperatura (`0 °C` y `50 °C`) y adyacentes | `temperatura` en `{0.0, 50.0}` vs `{-0.1, 50.1}` | `201` para `[0, 50]`; `400` para adyacentes inválidos sin insertar filas | 2 inserciones válidas (`201`) y 2 rechazos (`400`); conteo total = 2 filas | **PASA** |
| **CN-05** | Muestra nula y clases inválidas | `None`, `{}`, campos `null`, booleanos, strings numéricos, fecha sin zona horaria, `NaN` | `400` en todos los casos y `0` filas insertadas en SQLite | Todos respondieron `400`; tabla permanece con `0` filas | **PASA** |
| **CN-06** | Historial ordenado y filtro temporal (`America/Bogota`) | 3 muestras en distinto orden de captura + `GET /mediciones?desde=2026-12-11&hasta=2026-12-11` y rango invertido | Historial ordenado por `(medida_en, id)`, filtro inclusivo del día en Bogotá (`200`) y `400` si `desde > hasta` | Orden `[1, 2, 3]`, `/ultima` retorna `id=3`, filtro retorna `[2, 3]`, invertido retorna `400` | **PASA** |
| **CN-07** | Persistencia tras reinicio de la aplicación | `POST /mediciones` (`id=1`), reinstanciar `crear_app(db_path)` y consultar `GET /mediciones/ultima` | `200` conservando `id=1` y valores originales | `200` con `id=1` y `temperatura=25.4` tras recrear la instancia Flask | **PASA** |
| **CN-08** | Fallo controlado de almacenamiento y recuperación | Simular `sqlite3.OperationalError` en `POST /mediciones`, verificar conteo y reintentar al restaurar BD | `500` controlado con JSON de error sin filas corruptas; `201` al recuperarse | `500 {"error": "no se pudo guardar la medicion"}` (0 filas), luego `201` (1 fila) | **PASA** |
| **CN-09** | Flujo extremo a extremo con simulador determinista | `Simulador(semilla=7)` enviando 2 muestras a `POST /mediciones` | `2` respuestas `201` y `2` registros persistidos | `2` muestras enviadas y persistidas correctamente | **PASA** |
| **CN-10** | Sensor desconectado y servidor caído | Payload nulo tras desconexión de sensor; consulta cliente con servidor inaccesible | Rechazo `400` conservando última lectura válida; error de red controlado en cliente | `400` sin pérdida de lectura previa; excepción controlada de red al caer servidor | **PASA** |

---

## 3. Evidencia de aceptación física con kit real (MDS-39 · Christopher Caicedo)

> *Para la aceptación física (según `README.md`), registrar el modelo y puerto del sensor, el ID de una lectura real y su consulta después del reinicio del servidor Flask.*

- **Modelo del sensor:** *(Completar tras ensayo físico, ej. Grove Temperature & Humidity Sensor DHT11 / DHT22)*
- **Puerto digital en GrovePi+:** *(Completar tras ensayo físico, ej. D4)*
- **ID de lectura real registrada (`POST /mediciones`):** *(Completar con el `id` devuelto por el servidor)*
- **Verificación tras reinicio (`GET /mediciones/ultima` / `GET /mediciones`):** *(Completar confirmando persistencia del `id` tras reiniciar Flask)*

| ID | Escenario físico | Procedimiento con Raspberry Pi + GrovePi+ | Resultado esperado | Resultado observado (MDS-39) | Estado |
|---|---|---|---|---|---|
| **CN-F01** | Lectura normal y persistencia tras reinicio | Ejecutar `device/sensor.py` conectado a GrovePi+, enviar lecturas por LAN a Flask (`DB_PATH`), anotar `id` y reiniciar Flask | `201` por cada lectura, visualización en Tkinter y conservación del `id` tras reinicio | *Pendiente de ejecución física (Christopher)* | **PENDIENTE** |
| **CN-F02** | Desconexión física del sensor | Desconectar cable Grove del puerto digital durante muestreo | Lectura fallida no publica datos inválidos; cliente conserva última lectura conocida | *Pendiente de ejecución física (Christopher)* | **PENDIENTE** |
| **CN-F03** | Caída y recuperación del servidor Flask | Detener proceso Flask en PC servidor, intentar envío y reiniciar Flask sobre el mismo `DB_PATH` | Cliente reporta indisponibilidad sin cerrarse y recupera historial persistido al reiniciar | *Pendiente de ejecución física (Christopher)* | **PENDIENTE** |
