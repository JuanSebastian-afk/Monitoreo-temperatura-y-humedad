# Monitoreo de temperatura y humedad

Proyecto de Metodologías de Desarrollo de Software de la Universidad del Valle. El monitor registra temperatura (°C) y humedad relativa (%) con fecha y hora para consultar desde otro equipo cómo cambia el ambiente del laboratorio.

En el diseño de entrega, la Raspberry Pi y su sensor GrovePi+ producen las lecturas. Un servidor Flask en el PC las recibe por HTTP/JSON y las guarda en SQLite. El cliente de escritorio Tkinter consulta al servidor. La base permanece en el PC y conserva las mediciones entre reinicios.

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

## Contrato, pruebas y entrega

| Operación | Resultado |
|---|---|
| `POST /mediciones` | Recibe `temperatura`, `humedad` y `medida_en` con zona horaria. Devuelve 201 tras guardar y 400 ante datos inválidos. |
| `GET /mediciones/ultima` | Última lectura por hora de captura. Una base vacía devuelve 404. |
| `GET /mediciones` | Historial cronológico o lista vacía. Los filtros opcionales `desde` y `hasta` representan días de Colombia en formato AAAA-MM-DD. |

Desde la raíz, ejecuta `python -m unittest discover -s tests -v`. Las pruebas usan bases temporales y cubren, entre otros casos, entradas inválidas, consulta vacía, orden del historial y persistencia. Para la aceptación física, registra el modelo y puerto del sensor, el ID de una lectura real y su consulta después del reinicio.

**Alcance de la entrega.** v1.0 reúne adquisición y almacenamiento, v1.1 añade monitoreo y estados de conexión, y v2.0 reúne el historial y la validación integrada. La demostración anterior funciona en etapas. En la revisión documentada de `dev` se pueden ejecutar la API, el simulador y el historial Tkinter. El ensayo físico, el envío autónomo, los estados en vivo y la evidencia de integración continua se validan con la revisión candidata. Los filtros de la API y el componente de gráfica de temperatura están documentados por separado de su integración visual.

- [Esquema SQLite, ejemplos de API, consultas y componentes gráficos](docs/referencia-tecnica.md)
- [Tablero Jira y planificación](https://metodologias-univalle.atlassian.net/jira/software/projects/MDS/boards/71/backlog) y [documentación del proyecto en Confluence](https://metodologias-univalle.atlassian.net/wiki/x/AQAGAQ)

**Flujo del equipo.** Una rama por HU, commits pequeños con su clave Jira y PR hacia `dev`. Las versiones estables se integran en `main`. Excluye entornos, bases, credenciales y logs de los commits.
