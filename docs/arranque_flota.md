# Arranque y operación de la flota — USV1 y USV2

> **Versión 4 — 30/11/2026 (noche)**, para las pruebas oficiales de la 3.4.3. Sustituye a la v3.1.
> Plan del 1/12: `plan_lago_20261201.md`. Novedades de la v4: **armado automático de la flota** (coordinador v5.2), **regreso al WP H** al terminar (v5.3), **misiones oficiales** generadas con `prepara_misiones.py` (§ 10), **análisis automático** de cada misión con `analiza_mision.py` (§ 13.1) y **plan del día de pruebas oficiales** (§ 16).
> Novedades de la v3: Mission Planner solo por el RFD900x, diagnóstico de cada vehículo, parámetros de seguridad, armado por ROS 2 (A3), misiones desde un `.kml` de Mission Planner, coordinador v5 (punto de espera y separación mínima), registro de cada prueba y problemas reales del 30/11 con su solución.
> Novedades de la v3.1: `lanza_mision.sh` abre la vista en vivo y registra la **telemetría de los dos USV en paralelo** (`telemetria.csv`, § 11.1). Pendiente: RTL del USV2 por pérdida de enlace (§ 8).
>
> Todo se hace desde el portátil de la base (WSL). La Jetson del USV1 arranca sola. Los scripts están en `~` de WSL: lánzalos siempre como `bash ~/<script>.sh`. **Ve paso a paso: no pases al siguiente hasta que el anterior dé el resultado indicado.**

---

## 0. Antes de salir

- [ ] Baterías de carga útil (Gens ace 6S) y de propulsión **al 100 %**; cargador y estación de energía
- [ ] Las **dos emisoras** con pilas y vinculadas (sin emisora encendida el vehículo **no se arma**: `FS_THR_ENABLE = 1`)
- [ ] RFD900x de la base y de los dos USV, con antenas; cable USB del de la base
- [ ] Rocket con su PoE, cable y mástil o trípode
- [ ] Conectores Ethernet del Pixhawk 2 asegurados con cinta o bridas (**el 30/11 se soltaron dos veces**)
- [ ] Ficheros de misión `.yaml` ya generados y revisados (§ 10); para las pruebas oficiales, los de `Descargas\TFG_misiones_oficiales`
- [ ] **Juego de baterías de repuesto** cargado (la misión larga y las cortas no caben en una carga: § 16)
- [ ] `mkdir -p ~/pruebas_campo/<sitio>_<AAAAMMDD>/{bags,jetson,camara,fotos}`

## 1. Encender

Orden: **Rocket → portátil → USV1 → USV2.**
- [ ] Tras encender el Rocket, **esperar 1–2 min** (canal DFS: comprueba que no hay radar)
- [ ] airOS del Rocket (`https://192.168.1.2`) → **REMOTE x2**, con los dos Bullets a 21 dBm
- [ ] La Jetson tarda **~1 min** en tener todo en marcha. Solo arranca sola si antes se le quitó la alimentación del todo

## 2. Red (WSL)

```bash
ip route | grep 192.168.1      # debe salir «src 192.168.1.10»; si no: sudo systemctl restart ruta-usv2
ping -c 2 192.168.1.2          # Rocket
ping -c 2 10.42.0.20           # Jetson (USV1)
ping -c 2 192.168.1.30         # Pixhawk 2 (USV2)
```

Si el Pixhawk 2 da **«Destination Host Unreachable»** con el Bullet del USV2 en REMOTE:
1. Revisar el **cable Ethernet** Bullet ↔ Pixhawk 2 (causa del 30/11)
2. Si el cable está bien: quitar la alimentación **solo del Pixhawk 2** 5 s y volver a darla, con el Bullet encendido; esperar 30 s y repetir el ping

## 3. Base de ROS 2 (terminal B1)

```bash
jazzy                          # base_jazzy + Discovery Server
```

## 4. USV1 (terminal B2)

```bash
bash ~/comprueba_usv1.sh       # → USV1 LISTO
```
**Lanzarlo ≥ 60 s después de encender o reiniciar el USV1.** Antes salen como fallo nodos que aún están arrancando (eco, cámara, D455). Si tras 2 min sigue fallando: `ssh diego@10.42.0.20 'tail -20 ~/usv1_shared/servicios_usv1.log'`.

## 5. USV2 (terminal B3, se deja abierta todo el día)

```bash
bash ~/mavros_usv2.sh          # → USV2 LISTO
```
- **No pulsar Ctrl+C en esta terminal**: detiene MAVROS y el coordinador no podrá usar el USV2.
- Mensajes normales al arrancar (no son errores): `got an unsolicited param value` (MAVROS y Mission Planner descargan los parámetros a la vez), `VER: … timeout`, `WP: timed out`, `RTT too high for timesync` (puntual). Paran solos en 1–2 min.
- **Sí hay que resolver:** `FCU: PreArm: Downloading logs` → Mission Planner está descargando logs y el USV2 **no se puede armar**; cancelar la descarga en *DataFlash Logs*.
- Para menos ruido: conectar primero Mission Planner (§ 6), esperar a que cargue los parámetros y después lanzar MAVROS.

## 6. Mission Planner (estación de respaldo)

- Conectar **solo por el COM del RFD900x**, a **57600** baudios. **Nunca por UDP 14550**: ese puerto es de MAVROS.
- Si aparece «Solo se permite un uso de cada dirección de socket»: se intentó UDP con el puerto ocupado. Cambiar a COM.
- Comprobar que ve los dos vehículos (sysid 1 y 2) y que no hay mensajes PreArm en rojo.
- Grabar la pantalla durante las misiones (evidencia de M10).

## 7. Diagnóstico de cada vehículo (antes de la primera misión del día)

```bash
bash ~/diagnostico_usv.sh 1        # USV1 (tras USV1 LISTO)
bash ~/diagnostico_usv.sh 2        # USV2 (tras USV2 LISTO)
bash ~/diagnostico_usv.sh 1 --sin-comandos     # solo mirar, sin cambiar de modo
```
Informe en `~/pruebas_banco/diagnostico_usvN_<fecha>.log` (copiarlo a la carpeta del día).

| Sección | Resultado esperado (valores del 30/11) |
|---|---|
| 1. Datos | Todo `[OK]`. USV1: GPS con fix (SBAS), EKF ~26 Hz, IMU ~9,8 m/s², batería ~8,4 V (normal: su monitor mide una batería de ~8 V). USV2: GPS con fix y ≥ 6 satélites, batería ~24 V, IMU ~9,8 m/s² |
| 1. Estado | **Desarmado**. Si sale `ARMADO`, desarmar antes de seguir (§ 9) |
| 2. Parámetros | USV2: leídos por ROS 2. USV1: «no respondió» es **normal**; se revisan en Mission Planner |
| 3. Comandos | Cambios de modo confirmados en ~100–200 ms |
| 4. PreArm | «Vehicle is Armable» (USV1) / ningún PreArm en 35 s (USV2) |

**GPS antes de cualquier misión:** fix 3D con ≥ 6 satélites en los dos (sin fix, `mision_usv1` rechaza la misión y el coordinador no arranca).

## 8. Parámetros de seguridad (una vez, o tras reinstalar firmware)

Mission Planner → *Config → Full Parameter List → Load from file* → revisar → *Write Params*.

| Vehículo | Fichero | Notas |
|---|---|---|
| USV1 | `usv1_seguridad_lago.param` | **Sin failsafe de batería**: su monitor mide la batería de ~8 V, y con `BATT_LOW_VOLT = 21` haría RTL nada más armar |
| USV2 | `usv2_seguridad.param` | Con failsafe de batería (mide la 6S) |

Valores que deben quedar (comprobar con `diagnostico_usv.sh 2` o en Mission Planner):

| Parámetro | USV1 | USV2 | Consecuencia |
|---|---|---|---|
| `FS_ACTION` | 1 (RTL) | 1 (RTL) | Acción del failsafe de emisora y de GCS |
| `FS_THR_ENABLE` | 1 | 1 | **Sin emisora encendida no se arma; apagar la emisora en misión → RTL** |
| `FS_GCS_ENABLE` | 0 | **0** | Con 1, el USV2 se detendría al desconectarse Mission Planner (MAVROS no cuenta como GCS) |
| `FS_EKF_ACTION` | 1 (Hold) | 1 (Hold) | Degradación del posicionamiento → Hold |
| `BATT_FS_LOW_ACT` / `CRT` | 0 / 0 | 1 (RTL) / 2 (Hold) | Batería baja del USV2 → RTL |

El RTL vuelve al punto donde se armó: **armar en el agua, no pegados al muelle.**

**Pendiente (30/11): RTL del USV2 por pérdida de enlace.** El USV1 hace RTL al perder la comunicación; el USV2 todavía no, porque los latidos de MAVROS no cuentan como GCS (`FS_GCS_ENABLE = 0`). Solución en curso: MAVROS con `system_id 254` y en el USV2 `FS_GCS_ENABLE = 1`, `MAV_GCS_SYSID = 254`, `MAV_GCS_SYSID_HI = 255`. Probarlo **al aire libre con fix de GPS** (sin posición de inicio no hay RTL), cortando a la vez el enlace Wi-Fi y el RFD900x.

## 9. Armado y desarmado por ROS 2 (A3) y armado automático

Con los dos en HOLD, sujetos y con las emisoras encendidas:
```bash
# Los dos a HOLD
docker exec base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; source /root/ws_usv/install/setup.bash; ros2 service call /ap/mode_switch ardupilot_msgs/srv/ModeSwitch '{mode: 4}'"
docker exec base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; ros2 service call /usv2/mavros/set_mode mavros_msgs/srv/SetMode '{custom_mode: HOLD}'"
# USV1: armar (result=True) y desarmar (result=True)
docker exec base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; source /root/ws_usv/install/setup.bash; ros2 service call /ap/arm_motors ardupilot_msgs/srv/ArmMotors '{arm: true}'"
docker exec base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; source /root/ws_usv/install/setup.bash; ros2 service call /ap/arm_motors ardupilot_msgs/srv/ArmMotors '{arm: false}'"
# USV2: armar (success=True) y desarmar (success=True)
docker exec base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; ros2 service call /usv2/mavros/cmd/arming mavros_msgs/srv/CommandBool '{value: true}'"
docker exec base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; ros2 service call /usv2/mavros/cmd/arming mavros_msgs/srv/CommandBool '{value: false}'"
```
Superada el 30/11 a las 11:35.

**Armado automático (coordinador v5.2, instalado el 30/11).** `lanza_mision.sh` arma la flota él mismo; no hace falta armar a mano:
1. Comprueba la flota (servidores, MAVROS, GPS de los dos, USV2 en GUIDED).
2. Cuenta atrás de **5 s** en pantalla («ARMANDO … manos fuera de las hélices»). **Ctrl+C la cancela sin armar nada.**
3. Arma el USV2 y después el USV1: hasta 3 intentos por vehículo, separados 3 s. Un vehículo ya armado se da por bueno.
4. **Todo o nada:** si uno no se arma, la flota pasa a HOLD, **se desarman los dos** y la misión no empieza. Los mensajes PreArm del USV2 quedan en el log.

`mision_usv1` (Jetson, parche del 30/11) sigue adelante si el USV1 ya está armado. `--sin-armar` en `lanza_mision.sh` desactiva el armado (banco). Sin emisora encendida el armado falla en el paso 3 (`FS_THR_ENABLE = 1`).

## 10. Preparar la misión (en casa o en el sitio)

### 10.0 Misiones oficiales (recomendado): `prepara_misiones.py`

1. En Mission Planner, *Plan* → dibujar la ruta → guardar como `.kml`. El **WP H** (posición de inicio) no se recorre: es el **punto de regreso**.
2. Convertir y revisar (una o varias rutas a la vez):
```bash
python3 ~/prepara_misiones.py ruta1.kml ruta2.kml --base "37.4759549, -5.9368165" [--vel 1.0]
python3 ~/prepara_misiones.py larga.kml --vueltas 2 --sufijo _2v        # misión larga
```
3. Abrir cada `<nombre>_revision.kml` y comprobar que los puntos, el H y la «Llegada USV2» están en el agua.

Qué hace con cada ruta:

| Elemento | Tratamiento |
|---|---|
| WP H | `punto_espera`: el **USV1 termina en H** |
| WP 1..N | Puntos de muestreo, en orden. El último se quita si está a < 12 m de H (aproximación final) |
| `llegada_usv2` | Punto a **10 m de H** hacia el último punto: el **USV2 aparca junto al USV1** |
| `--vueltas N` | Repite el circuito; desde la 2.ª vuelta omite el WP1 si el cierre gira > 120° |
| Revisión | Tramos, giros (> 120° = aviso), distancia a la base (> 120 m: alcance del USV1 sin verificar), cruces, duración estimada |

Al final de la misión (coordinador v5.3): el USV1 llega a H y se queda en HOLD; la **separación mínima baja a 6 m** (`separacion_llegada`) y el USV2 termina su ruta y va a su punto de llegada (10 m de H). Si el USV2 queda detenido por separación junto a ese punto, se da por llegado.

### 10.1 Diseñar la ruta en Mission Planner y convertirla (método anterior, `mision_lago.py`)
1. *Plan* → dibujar la ruta sobre el agua → guardar como **`.kml`** (el «WP H» es la posición de inicio y se ignora).
2. Convertirla:
```bash
python3 ~/mision_lago.py kml <ruta>.kml --cada 4 --espera-ultimo --salida ~/mision_<nombre>.yaml [--vueltas N] [--radio 4]
```
3. Revisarla con la posición real de la base y la velocidad de crucero (`WP_SPEED`):
```bash
python3 ~/mision_lago.py revisar ~/mision_<nombre>.yaml --base "<lat, lon>" --vel <WP_SPEED>
```
4. Abrir el `.kml` que genera la revisión y comprobar que **todos los puntos y el de espera están en el agua**.

También se puede crear desde una lista de coordenadas de Google Maps (`mision_lago.py crear puntos.txt --espera "lat, lon"`).

### 10.2 Reglas de la ruta
| Regla | Motivo |
|---|---|
| **Circuito cerrado, recorrido en un solo sentido** | En una ida y vuelta por la misma línea, el USV1 vuelve de frente contra el USV2 |
| **Puntos separados 15–30 m** (`--cada`) | Con 4–9 m, el USV2 queda siempre a menos de la separación mínima y no avanza |
| **≥ 5 puntos de muestreo por USV** (M6) | Tamaño de muestra de la P2 de la 3.4.3 |
| **Punto de espera a ≥ 15 m** del último punto y fuera de la ruta (con `prepara_misiones.py`: el WP H, con los puntos a ≥ 12 m de él) | El USV1 se queda allí; el USV2 aparca a 10 m |
| **Giros ≤ 120°**, sin horquillas | En cada giro el error transversal supera los 2 m durante unos segundos (M4) |
| Todo a **≤ 200 m** de la base | Alcance verificado (M8) |
| Misión larga: **≥ 20 min** (M4, M5) o **≥ 31 min** si también es la P2 de la 3.4.1 | `--vueltas N` hasta que la revisión lo cumpla |

### 10.3 Qué contiene el `.yaml`
| Campo | Significado |
|---|---|
| `radio_aceptacion` | Distancia (m) a la que un punto cuenta como alcanzado. 4 m por defecto (el GPS tiene ~2 m de error) |
| `separacion_tramos` | Puntos que el USV2 va por detrás del USV1 (1 por defecto) |
| `punto_espera` | Final de la ruta del USV1 (el WP H). Si falta, es el último waypoint |
| `llegada_usv2` | Final del USV2, cerca de H (opcional; v5.3). No cuenta como punto de muestreo |
| `waypoints` | Puntos de muestreo `[lat, lon]`, en orden; los recorren los dos USV. Es la trayectoria planificada de M4 |

## 11–13 en una sola terminal: `lanza_mision.sh` (recomendado)

```bash
bash ~/lanza_mision.sh <prueba> ~/mision_<nombre>.yaml --sitio <sitio> [--solo-usv1] [--larga] [--sin-visor] [--sin-armar] [--sin-analisis] [-- -p separacion_minima:=4.0]
```
Desarma los dos; abre la **vista en vivo** en el navegador (`http://localhost:8080`; si ya está abierta la reutiliza y se queda abierta entre misiones); arranca en segundo plano el bag, la **telemetría de los dos USV** (§ 11.1), M5, el receptor de muestras (y con `--larga` los sensores de la P2 de la 3.4.1); lanza el coordinador, que **arma la flota** tras la cuenta atrás (§ 9; Ctrl+C igual que siempre); detiene y copia los registros, desarma, escribe `resumen.txt` y **analiza la misión** (§ 13.1). Todo en `~/pruebas_campo/<sitio>_<AAAAMMDD>/<prueba>_<HHMMSS>/`. Requiere MAVROS en marcha si va el USV2. Lo de abajo (§ 11–12) es el procedimiento manual equivalente.

### 11.1 Telemetría de la flota (`telemetria.csv`)

`registro_flota.py` (en `base_jazzy`) escribe **una fila por segundo con la hora de la base** y los dos USV en la misma fila, para saber en cada instante si funcionan los dos (M4, M5, M6). Al terminar escribe `telemetria_resumen.txt` (porcentaje del tiempo con datos frescos del USV1, del USV2 y de los dos a la vez; «fresco» = menos de 2 s) y lo copia a `resumen.txt`.

| Columnas | Contenido |
|---|---|
| `hora_base`, `t_epoch` | Hora del portátil (CET) |
| `usv1_*` | `ok`, modo, armado, lat, lon, fix, velocidad (EKF y derivada de la posición), rumbo, batería V / A / W / %, antigüedad de la posición y del estado |
| `usv2_*` | Igual, más `conectado`, satélites, rumbo y acelerador de `vfr_hud` |
| `ambos_ok`, `distancia_usv_m` | Los dos con datos frescos; distancia entre ellos |
| `flota_fase`, `flota_wp_usv1`, `flota_wp_usv2` | Estado del coordinador (`/coordinador/estado`) |

A mano: `docker exec base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; source /root/ws_usv/install/setup.bash; python3 -u /root/registro_flota.py --salida /root/telemetria_prueba [--sin-usv2]"` (Ctrl+C para terminar).

## 11. Registro de cada prueba (una terminal por línea, **antes** de lanzar el coordinador)

Usar siempre la carpeta del día (`DIR=` / `DEST=`); si no, los datos van a `~/pruebas_campo` o `~/pruebas_banco` sueltos.
```bash
D=~/pruebas_campo/<sitio>_<AAAAMMDD>
DEST=$D/bags bash ~/grabar_bag.sh <sitio>_<fecha>_<prueba>                 # B4: bag (M4, trayectorias, estado)
DIR=$D bash ~/medir_m5.sh <duracion_s> "<sitio>, <prueba>"                  # B5: latencia M5
DIR=$D bash ~/receptor_muestras.sh <sitio>_<fecha>_<prueba>                 # B6: imagen de la cámara cada 20 s
DIR=$D bash ~/medir_sensores.sh 1860 "<sitio>, P2 3.4.1"                    # solo en la misión larga (M2)
bash ~/visor_vivo.sh                                                        # opcional: http://localhost:8080
```
La **cámara del USV1 graba sola** mientras hay misión (vídeo, imágenes a 2 Hz y `capturas.csv`); no hay que lanzar nada en la Jetson. Para seguirla: `ssh diego@10.42.0.20 'tail -f ~/usv1_shared/servicios_usv1.log'` → «Misión EN EJECUCIÓN».

Anotar en la hoja de campo: **hora real de inicio y fin**, fichero `.yaml`, viento, oleaje e incidencias.

## 12. Lanzar la misión (terminal B7)

- [ ] **Los dos DESARMADOS** (si uno está armado, `mision_usv1` aborta con «no se pudo armar»)
- [ ] Las dos emisoras encendidas, con alguien en cada una; acelerador en neutro
- [ ] Los dos en el agua, en la zona de salida, a unos metros uno del otro

```bash
bash ~/coordinador.sh ~/mision_<nombre>.yaml -p usv2:=ninguno                         # solo el USV1
bash ~/coordinador.sh ~/mision_<nombre>.yaml -p usv2:=real -p armar_usv2:=true        # los dos
#   opcional: -p separacion_minima:=4.0 -p histeresis_sep:=1.0   (por defecto 10 y 2 m)
```

Secuencia normal en el log:
1. `USV1 listo` → `USV2 listo` (hasta 60 s esperando a MAVROS) → `USV2 con posición GPS válida` → `USV2 GUIDED confirmado`
2. `Misión aceptada por el USV1` → `SEPARACIÓN: x m < … USV2 en HOLD` (salen juntos: normal)
3. `USV1 alcanzó el waypoint k: liberado para el USV2…` → `SEPARACIÓN recuperada … GUIDED` → `USV2 alcanzó el punto k`
4. `Misión de la flota COMPLETADA` → **`RESUMEN M6: USV1 n/n; USV2 n/n`** y la separación mínima

**Parada de emergencia** (de más a menos suave): Ctrl+C en el coordinador (flota en HOLD) → Mission Planner por el RFD900x (HOLD/RTL) → emisora a MANUAL → desarmar.

## 13. Al terminar cada misión

- [ ] **Desarmar los dos** (el coordinador los deja en HOLD, pero armados):
```bash
docker exec base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; source /root/ws_usv/install/setup.bash; ros2 service call /ap/arm_motors ardupilot_msgs/srv/ArmMotors '{arm: false}'"
docker exec base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; ros2 service call /usv2/mavros/cmd/arming mavros_msgs/srv/CommandBool '{value: false}'"
```
- [ ] Ctrl+C en el bag y en el receptor (guardan lo registrado); los medidores con duración terminan solos
- [ ] Comprobar: bag con su `_info.txt`, `.log`/`.csv` de M5, `telemetria.csv`, log del coordinador en `~/logs`
- [ ] Copiar la línea `RESUMEN M6` y la hora de fin a la hoja de campo
- [ ] Si se abortó: anotar la causa (el log dice `FALLO DEL USVn: …`) y **no repetir la misión para sustituirla** si cuenta para M6

## 13.1 Análisis de la misión (`analiza_mision.py`)

`lanza_mision.sh` lo ejecuta solo al terminar y deja en `<misión>/analisis/`: `resumen_analisis.txt`, `metricas.csv`, `error_transversal.csv`, `trayectorias.png`, `error_transversal.png` y `latencia_m5.png`. Las líneas principales se copian a `resumen.txt`.

| Métrica | Cálculo | Criterio |
|---|---|---|
| **M4** | Error transversal a 1 Hz respecto al tramo activo, solo en GUIDED con objetivo. Dos versiones: **todas las posiciones** y **sin zonas de giro** (a ≤ radio del punto recién alcanzado) | ≥ 90 % ≤ 2 m |
| **M5** | RTT/2 durante la misión; pérdidas = fallo; los **cortes de enlace** (≥ 5 pérdidas seguidas) se separan | ≥ 90 % ≤ 1 s |
| **M6** | Puntos alcanzados según el log, comprobados con el bag (distancia mínima ≤ radio) | ≥ 85 % |
| Separación | Distancia USV1–USV2 a 1 Hz (mínima y media) | — |

Todas con IC de Wilson al 95 % y prueba binomial exacta; el resumen incluye el sha256 de cada fichero de origen. Limitaciones anotadas: posiciones autocorrelacionadas (IC de M4 orientativo) y posición del USV1 en float32 (~0,4 m).

Requisito, una vez (instalado el 30/11; WSL no traía `pip`): `sudo apt install -y python3-pip python3-matplotlib python3-yaml` y `python3 -m pip install --break-system-packages mcap mcap-ros2-support`. A mano:
```bash
python3 ~/analiza_mision.py --mision mision.yaml --log coordinador.log --bag bag --m5 m5.csv --nombre <prueba> --salida analisis
```

## 14. Al recoger

```bash
D=~/pruebas_campo/<sitio>_<AAAAMMDD>
DIR=$D bash ~/descargar_datos_usv1.sh todas                              # vídeo, imágenes y capturas.csv
scp diego@10.42.0.20:'~/usv1_shared/*_<AAAAMMDD>_*.log' $D/jetson/      # solo los logs de hoy
cp ~/logs/coordinador_<AAAAMMDD>_* ~/logs/mavros_usv2_<AAAAMMDD>_* $D/
cp ~/mision_*.yaml $D/
cp -r $D /mnt/c/Users/Diego/Documents/                                   # copia de seguridad en Windows
cd $D && explorer.exe .                                                  # abrir la carpeta en Windows
```
- [ ] Logs `.bin` de los dos Pixhawk con Mission Planner (*DataFlash Logs*) → `$D/`
- [ ] Si `descargar_datos_usv1.sh` se lanzó sin `DIR=`, los datos quedan en `~/pruebas_campo/camara_usv1/`: juntarlos con `rsync -a ~/pruebas_campo/camara_usv1/ $D/camara_usv1/`

## 15. Apagado

1. Base: Ctrl+C en el coordinador, el visor, MAVROS y los medidores
2. USV1: `ssh -t diego@10.42.0.20 'sudo systemctl stop usv1 && tail -3 ~/usv1_shared/servicios_usv1.log && sudo shutdown -h now'` (debe salir «nodos cerrados»)
3. `sleep 30; ping -c 3 10.42.0.20` sin respuesta → quitar la alimentación de la Jetson, el Pixhawk 1, la D455 y el Bullet
4. USV2: quitar la alimentación. Base: `exit` en `jazzy` y apagar el Rocket

---

## Problemas y soluciones

| Síntoma | Causa | Solución |
|---|---|---|
| Ping al Pixhawk 2: «Destination Host Unreachable»; `ip neigh` → `FAILED` | Cable Ethernet suelto (30/11) o el Pixhawk arrancó antes que el Bullet | Revisar el cable; reiniciar solo el Pixhawk 2 con el Bullet encendido |
| Mission Planner: «Solo se permite un uso de cada dirección de socket» | Intento por UDP 14550, que usa MAVROS o se quedó abierto | Conectar por el COM del RFD900x; si hace falta UDP, cerrar Mission Planner del todo y parar MAVROS |
| `comprueba_usv1.sh`: faltan eco, cámara y D455 | Se lanzó a los pocos segundos de reiniciar | Esperar 60 s y repetir |
| MAVROS llena la pantalla de `unsolicited param value` | Descarga de parámetros simultánea con Mission Planner | Normal; esperar. No pulsar Ctrl+C |
| `FCU: PreArm: Downloading logs` | Mission Planner descargando logs | Cancelar la descarga |
| Coordinador: `"no se pudo armar (revisar PreArm)"` y el PreArm está superado | **El USV1 ya estaba armado** (ArduPilot responde «no» a armar un vehículo armado) | Desarmar (§ 13) y relanzar |
| No se arma y en Mission Planner sale failsafe de radio | Emisora apagada o desvinculada con `FS_THR_ENABLE = 1` | Encender y vincular la emisora |
| Coordinador espera tras `USV1 listo` | MAVROS parado | Esperar a que aborte (60 s); `bash ~/mavros_usv2.sh` → USV2 LISTO; relanzar |
| `FALLO DEL USV2: sin telemetría del USV2 desde hace 5 s` | Se cortó el enlace del USV2 (30/11: conexión física) | Poner el USV2 en HOLD desde Mission Planner o en MANUAL con la emisora; revisar cable y airOS; tras un corte la red tarda 80–110 s en volver |
| El USV2 no avanza, siempre en HOLD por separación | Puntos demasiado juntos | Puntos a 15–30 m (`--cada`), o `-p separacion_minima:=…` |
| `mision_usv1` rechaza la misión | Sin fix de GPS o primer punto a más de 2 km | Esperar el fix; revisar el `.yaml` |
| `descargar_datos_usv1.sh` deja los datos fuera de la carpeta del día | Lanzado sin `DIR=` | Usar `DIR=`; juntar con `rsync -a` |
| `ARMANDO …` y después «no se pudo armar el USVn» con los dos desarmados | PreArm (GPS, EKF, emisora) | Leer los PreArm del USV2 en el log o los del USV1 en Mission Planner; resolver y relanzar |
| El USV1 alcanza todos los puntos pero su acción termina «sin éxito» con mensaje vacío (30/11, 12:25) | Pendiente de diagnosticar (log de `mision_usv1` en la Jetson) | El coordinador v5.3 sigue con el USV2; guardar el log de la Jetson |
| «AVISO: faltan librerías para el análisis» | Falta `mcap` en WSL | Instalar como en § 13.1 y analizar a mano |
| `telemetria.csv` con `usv2_ok = 0` todo el rato | MAVROS parado o misión con `--solo-usv1` | Revisar la terminal B3 |

## Órdenes útiles

| Para qué | Orden |
|---|---|
| USV1 a HOLD | `docker exec base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; source /root/ws_usv/install/setup.bash; ros2 service call /ap/mode_switch ardupilot_msgs/srv/ModeSwitch '{mode: 4}'"` |
| USV2 a HOLD | `docker exec base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; ros2 service call /usv2/mavros/set_mode mavros_msgs/srv/SetMode '{custom_mode: HOLD}'"` |
| Estado y registro del USV1 | `ssh diego@10.42.0.20 'systemctl status usv1 --no-pager \| head -5; tail -20 ~/usv1_shared/servicios_usv1.log'` |
| Reiniciar todos los nodos del USV1 | `ssh -t diego@10.42.0.20 'sudo systemctl restart usv1'` (esperar 60 s) |
| Por qué falló el armado del USV1 | `ssh diego@10.42.0.20 'grep -i arm $(ls -t ~/usv1_shared/mision_usv1_*.log \| head -1) \| tail -5'` |
| Grabar a mano con la cámara (`true`/`false`) | `docker exec base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; ros2 service call /usv1/camara/grabar std_srvs/srv/SetBool '{data: true}'"` |
| Espacio en la Jetson (~13 MB/min de vídeo) | `ssh diego@10.42.0.20 'df -h /home \| tail -1; du -sh ~/usv1_shared/datos_camara'` |
| Hora real de la Jetson (sin pila de reloj) | `ssh diego@10.42.0.20 'date'` — si no cuadra, anotar la hora real al empezar |
| Qué ocupa el puerto UDP 14550 (PowerShell) | `netstat -ano -p udp \| findstr 14550` y `tasklist /FI "PID eq <PID>"` |

Modos de ArduRover: MANUAL 0 · HOLD 4 · AUTO 10 · RTL 11 · GUIDED 15.

## 16. Día de pruebas oficiales (P1 y P2 de la 3.4.3)

| Orden | Misión | Fichero | Duración (1 m/s) | Para qué |
|---|---|---|---|---|
| 0 | Prueba corta (1.ª del día) | `mision_trayectoria2.yaml` | 4 min | Armado automático, regreso a H, velocidad real, enlace. **No cuenta** |
| 1 | **Larga**, baterías al 100 % | `mision_larga_2v.yaml` (o `_3v` si la velocidad > 0,93 m/s) | 19–27 min | **P1: M4 y M5** (≥ 20 min) |
| — | Cambio o carga de baterías | — | ~1 h a 1C | — |
| 2–6 | 5 misiones de M6 | `mision_trayectoria1..4.yaml` + una 5.ª | 4–9 min | **P2: M6** (≥ 5 puntos por USV) |

```bash
bash ~/lanza_mision.sh p1_larga ~/mision_larga_2v.yaml --sitio lago
bash ~/lanza_mision.sh p2_t1 ~/mision_trayectoria1.yaml --sitio lago
```
- Elegir las vueltas de la larga con la velocidad de la misión 0: con 2 vueltas (1035 m) hace falta una velocidad ≤ 0,93 m/s para pasar de 20 min; si no, 3 vueltas (1516 m).
- Una misión que se aborte por una causa ajena al sistema (cable, batería) se repite **con la misma trayectoria** y se anota; si cuenta para M6, no se sustituye para mejorar el resultado.
- Vigilar el enlace del USV1 en los puntos a más de 120 m de la base (larga WP4–6; T1 WP7; T4 WP11–13).

## Software de las jornadas del 30/11 y el 1/12

| Fichero | Qué es |
|---|---|
| `coordinador.py` v5.3 (`Descargas\TFG_misiones_oficiales`) | v5.1 + armado automático todo o nada (v5.2) + regreso a H y llegada del USV2 (v5.3) |
| `prepara_misiones.py` | KML de Mission Planner → `.yaml` + revisión + KML (§ 10.0) |
| `analiza_mision.py` | M4, M5, M6, separación y gráficas de una misión (§ 13.1) |
| `lanza_mision.sh` | Toda la misión en una terminal, con armado y análisis |
| `mision_trayectoria1..4.yaml`, `mision_larga_2v/3v.yaml` | Misiones oficiales |

### Software de la jornada del 30/11 (`Descargas\TFG_lago_20261130` y `Descargas\TFG_camara_v3`)

| Fichero | Qué es |
|---|---|
| `coordinador.py` v5.1 | Punto de espera, separación mínima (10 m por defecto), `RESUMEN M6`, `/coordinador/presencia` y `/coordinador/mision`. Validado en el lago el 30/11 (USV2 en HOLD a 2,2 m al salir; seguimiento a un punto) |
| `lanza_mision.sh` | Toda la misión en una terminal (§ 11–13), con vista en vivo y telemetría |
| `registro_flota.py` | Telemetría de los dos USV en paralelo (§ 11.1) |
| `mision_lago.py` | `kml` (desde Mission Planner), `crear` (desde coordenadas) y `revisar` (comprobaciones y KML) |
| `usv1_seguridad_lago.param`, `usv2_seguridad.param` | Parámetros de seguridad (§ 8) |
| `coordinador_v41_respaldo.py` | Versión anterior, sin punto de espera ni separación |
