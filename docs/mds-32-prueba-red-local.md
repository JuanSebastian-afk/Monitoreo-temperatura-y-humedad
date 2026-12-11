# MDS-32: verificacion en dos equipos de la red local

Prueba reproducible para comprobar que la Raspberry Pi alcanza el Flask del PC,
que un `POST /mediciones` valido responde 201, que el servidor guarda la misma
lectura y `medida_en`, y que el siguiente envio funciona despues de una
interrupcion controlada.

No usar contraseñas, tokens ni capturas con credenciales en la evidencia.

## Topologia

| Equipo | Rol | Requisito |
| --- | --- | --- |
| PC servidor | Ejecuta Flask y SQLite | Misma red autorizada que la Pi; puerto 5000 permitido solo en esa red |
| Raspberry Pi | Cliente emisor | Misma red que el PC; `requests` instalado para el cliente HTTP |

El emisor de esta prueba (`device.prueba_red`) usa el mismo `ClienteHTTP` del
lector. No sustituye la integracion del sensor real de MDS-6.

`device/simulator.py` usa sintaxis moderna y no se puede importar en Python
3.5.3. Por eso la Pi usa `device.prueba_red.py`, compatible con 3.5.3. Si la
Pi tuviera Python 3.7 o superior, tambien se podria usar
`python3 -m device.simulator --enviar`.

## Preparacion

En ambos equipos, dentro del repositorio:

```bash
git fetch origin
git switch feature/MDS-27-envio-mediciones
git pull --ff-only
git rev-parse HEAD
date -u +%Y-%m-%dT%H:%M:%SZ
```

Anotar el hash y la hora UTC de cada equipo. Deben coincidir con la version
que se va a probar.

En el PC, obtener la IP de la interfaz LAN:

```bash
ip -4 addr show
```

En Windows:

```powershell
ipconfig
```

Usaremos el puerto `5000`. Si el laboratorio acordó otro, sustituirlo en todos
los comandos.

## Paso 1: iniciar Flask en el PC sin debug

Linux/macOS:

```bash
python3 -m flask --app server.app run --host 0.0.0.0 --port 5000
```

Windows PowerShell:

```powershell
py -m flask --app server.app run --host 0.0.0.0 --port 5000
```

Debe aparecer una linea similar a:

```text
Running on all addresses (0.0.0.0)
Running on http://IP_DEL_PC:5000
```

No agregar `--debug`. Si se usa otra base, definir `DB_PATH` antes de iniciar.
La base normal es `server/mediciones.db`; no versionarla.

## Paso 2: comprobar un POST valido desde la Pi

En la Pi, con la IP LAN del PC:

```bash
export SERVER_URL=http://IP_DEL_PC:5000
export TIMEOUT_SEGUNDOS=5
curl -i --max-time 5 -X POST "$SERVER_URL/mediciones" \
  -H "Content-Type: application/json" \
  -d '{"temperatura":25.0,"humedad":60.0,"medida_en":"2026-12-11T20:00:00Z"}'
```

Resultado esperado: `HTTP/1.1 201` y un JSON con `id`, `temperatura`,
`humedad`, `medida_en` y `recibida_en`.

Si `curl` no está disponible, usar el cliente del proyecto:

```bash
cd RUTA_DEL_REPOSITORIO
python3 -m device.prueba_red \
  --temperatura 25.0 --humedad 60.0 --medida-en 2026-12-11T20:00:00Z
```

## Paso 3: enviar con el cliente del dispositivo

En la Pi:

```bash
cd RUTA_DEL_REPOSITORIO
export SERVER_URL=http://IP_DEL_PC:5000
export TIMEOUT_SEGUNDOS=5
python3 -m device.prueba_red --temperatura 27.0 --humedad 58.0
```

La salida debe incluir la muestra exacta y el resultado:

```text
ENVIADO {"humedad": 58.0, "medida_en": "2026-12-11T20:05:00Z", "temperatura": 27.0}
RESULTADO aceptada=True codigo_http=201 error=None
```

En el PC, consultar la ultima medicion:

```bash
curl -s http://127.0.0.1:5000/mediciones/ultima
```

Comparar `temperatura`, `humedad` y `medida_en` con la linea `ENVIADO`. Deben
ser identicos. El servidor agrega `recibida_en`; `id` es asignado por SQLite.

## Paso 4: interrupcion controlada

1. En el PC, detener Flask con `Ctrl+C`.
2. En la Pi, enviar otra muestra:

```bash
python3 -m device.prueba_red --temperatura 27.0 --humedad 57.0
```

Resultado esperado: codigo de salida `1`, sin traceback, con una linea
`WARNING No se pudo enviar la medicion...` y:

```text
RESULTADO aceptada=False codigo_http=None error=fallo de red o timeout: ...
```

3. Reiniciar Flask en el PC con el mismo comando y la misma base.
4. En la Pi, enviar una muestra nueva:

```bash
python3 -m device.prueba_red --temperatura 27.0 --humedad 58.0
```

Resultado esperado: `HTTP 201`, `aceptada=True`. Consultar
`/mediciones/ultima` y comprobar que corresponde a la muestra nueva. La muestra
del paso 2 no debe aparecer porque no llego al servidor.

## Evidencia minima

| Dato | Valor |
| --- | --- |
| Hash de la rama en PC | |
| Hash de la rama en Pi | |
| Hora UTC del Paso 1 | |
| IP LAN del PC y puerto | |
| Respuesta del POST valido | |
| Linea `ENVIADO` del Paso 3 | |
| Respuesta de `/mediciones/ultima` | |
| Salida del fallo controlado | |
| Salida de la recuperacion | |
| Confirmacion en `/mediciones` | |

Guardar la salida completa de los comandos o capturas sin credenciales. No
incluir el contenido de `.env`.
