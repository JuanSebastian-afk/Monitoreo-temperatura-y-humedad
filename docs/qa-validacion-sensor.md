# QA: validación, reintentos y recuperación del sensor

HU: MDS-9. Subtareas: MDS-20 (validación y reintentos) y MDS-21 (logging y pruebas de recuperación).

Esta secuencia no requiere GrovePi ni hardware. Usa `py` en Windows; si el launcher no está en el `PATH`, ejecuta `& "$env:LOCALAPPDATA\Programs\Python\Launcher\py.exe"` en lugar de `py`.

## 1. Preparación

Desde la raíz del repositorio:

```powershell
git switch feature/MDS-9-validacion-sensor
git pull --ff-only
```

## 2. Pruebas automatizadas de la subtarea

```powershell
py -m unittest tests.test_validacion tests.test_reintentos tests.test_registro tests.test_recuperacion tests.test_demo_reintentos -v
```

Resultado esperado:

```text
Ran 41 tests
OK
```

Qué cubren:

| Archivo | Casos |
|---|---|
| `tests/test_validacion.py` | Nulos, textos, booleanos, `NaN`, infinitos, humedad 0–100, temperatura 0–50, redondeo y fechas UTC. |
| `tests/test_reintentos.py` | Reintento con espera, excepción, recuperación, agotamiento con omisión, continuación y transporte solo con mediciones válidas. |
| `tests/test_registro.py` | Fecha, motivo, intento y recuperación en el `.log`; sin escritura en la salida estándar. |
| `tests/test_recuperacion.py` | Secuencia nulo → excepción → rango inválido → lectura válida, omisión y límites 0/50 °C y 0/100 %. |
| `tests/test_demo_reintentos.py` | Resumen de la secuencia de QA, contenido del log y sintaxis de Python 3.5. |

## 3. Secuencia reproducible con log real

```powershell
py -m device.demo_reintentos --log qa_validacion_sensor.log --espera 0
```

Resultado esperado en pantalla, sin una línea por evento:

```text
Secuencia: nulo, excepcion, rango invalido, recuperacion,
omision y limites validos.
Muestras intentadas: 4
Mediciones validas transmitidas: 3
Muestras omitidas: 1
Lecturas consumidas del lector: 10
Transmitidas (temperatura, humedad): [(26.5, 65.2), (0.0, 0.0), (50.0, 100.0)]
Log: ...\qa_validacion_sensor.log
```

La secuencia usada es:

1. Muestra 1: `None`, `RuntimeError("sensor desconectado")`, humedad `101.0` y lectura válida `(26.5, 65.2)`. Se recupera en el cuarto intento.
2. Muestra 2: cuatro lecturas `None`. Se agotan los intentos y la muestra se omite.
3. Muestra 3: `(0.0, 0.0)`, límite inferior válido.
4. Muestra 4: `(50.0, 100.0)`, límite superior válido.

## 4. Revisión del log

```powershell
Get-Content qa_validacion_sensor.log
```

Debe contener 8 líneas con este patrón, sin depender de la fecha exacta:

```text
fecha=... intento=1 motivo=lectura nula recuperacion=no
fecha=... intento=2 motivo=RuntimeError: sensor desconectado recuperacion=no
fecha=... intento=3 motivo=humedad debe estar entre 0 y 100 recuperacion=no
fecha=... intento=4 motivo=humedad debe estar entre 0 y 100 recuperacion=lectura valida
fecha=... intento=1 motivo=lectura nula recuperacion=no
fecha=... intento=2 motivo=lectura nula recuperacion=no
fecha=... intento=3 motivo=lectura nula recuperacion=no
fecha=... intento=4 motivo=lectura nula recuperacion=muestra omitida
```

Comprobaciones:

- La primera muestra se recupera y solo se transmite `(26.5, 65.2)`.
- La segunda muestra se omite y el proceso continúa con las dos siguientes.
- No se transmite ninguna lectura nula, con excepción o fuera de rango.
- El log incluye fecha, motivo, intento y recuperación.
- La salida estándar no muestra una línea por evento.

## 5. Verificar que el log no se sube a Git

```powershell
git status --short
```

`qa_validacion_sensor.log` no debe aparecer porque `.gitignore` incluye `*.log`. Al terminar, puedes borrarlo:

```powershell
Remove-Item qa_validacion_sensor.log
```

## 6. Suite completa

```powershell
py -m unittest discover -s tests -v
```

Resultado esperado al cierre de MDS-9:

```text
Ran 115 tests
OK
```

## Evidencia para Jira

- Ramas y commits: `git log --oneline origin/dev..HEAD`.
- Pruebas de las subtareas: 41/41 correctas.
- Suite completa: 115/115 correctas.
- Demostración: 3 mediciones válidas transmitidas, 1 muestra omitida y 8 eventos de log.
- Compatibilidad: módulos de `device/` interpretados con sintaxis de Python 3.5.3 en las pruebas.
- Pendiente físico: integrar con `device/sensor.py` (MDS-6) cuando se fusione en `dev` y repetir la secuencia en la Raspberry Pi con el DHT11 azul.
