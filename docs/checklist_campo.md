# Lista de comprobación de campo — flota multi-USV

> Versión 4 (23/11/2026). Arranque automático del USV1 (servicio `usv1`), comprobación desde la base (`comprueba_usv1.sh`), bloque C (cámara) y procedimiento de la P2 de la 3.4.1.
> Versión 3 (19/11/2026). M8 a pie con el Pixhawk 2 y lecturas de airOS.
> Versión 2 (19/11/2026). Añade todas las pruebas pendientes del plan de la sección 3.4 y lo que hay que implementar o configurar antes de cada una. Cada casilla se marca en el orden en que aparece.

---

## Estado de las pruebas de la sección 3.4

| Nivel | Prueba | Métricas | Estado | Dónde |
|---|---|---|---|---|
| 3.4.1 Unitarias | P1 Arranque y respuesta a comandos | M1 | ✅ Hecha (18/11): USV1 88 %, USV2 100 %, global 94 % | Banco |
| 3.4.1 Unitarias | P2 Sensores en misión continua | M2, M3, M9 | ⬜ Pendiente (cámara validada en banco el 23/11: 100 %, 12,5 ms, 2 Hz) | Exterior, con GPS y módulo de potencia |
| 3.4.1 Unitarias | P3 Verificación física de componentes | M7, M12 | ⬜ Pendiente, con los vehículos montados | Laboratorio |
| 3.4.1 Unitarias | **P4 Mecanismos de recuperación** | M10 | ⬜ Pendiente. Mecanismo 3 implementado y validado en banco (19 y 23/11); faltan RFD900x, parámetros y emisora (§ A) | Banco y orilla |
| 3.4.2 Integración | **P1 Alcance de comunicación** | M8 | ⬜ Pendiente (medidor validado en banco el 19/11: detección de pérdida y recuperación) | Exterior, a pie con el Pixhawk 2 |
| 3.4.2 Integración | P2 Modificación del casco y estabilidad | M11 | ⬜ Pendiente | Agua |
| 3.4.3 Validación | P1 Navegación cooperativa por waypoints | M4, M5 | ⬜ Pendiente (medidor de M5 validado en banco el 19/11) | Agua |
| 3.4.3 Validación | P2 Tasa de éxito de misión | M6 | ⬜ Pendiente | Agua |

**Orden propuesto:** P3 → A3 → P4 (en banco) → ensayo previo en el agua → P2 de la 3.4.2 → P1 de la 3.4.2 → P2 de la 3.4.1 → P1 y P2 de la 3.4.3.

---

## A. Lo que falta antes de la Prueba 4 (M10)

El capítulo 4 del informe (Tabla de mecanismos de recuperación) describe cuatro mecanismos. Hoy solo funcionan en parte:

| Mecanismo | Qué falta |
|---|---|
| 1. Enlace redundante RFD900x + estación de respaldo (Mission Planner) | Montar y configurar los RFD900x en los dos USV y en la base; comprobar que Mission Planner ve los dos vehículos y cambia su modo por ese enlace |
| 2. Acciones de seguridad del autopiloto | Cargar `usv1_seguridad.param` / `usv2_seguridad.param` (ver `parametros_seguridad.md`) |
| 3. Supervisión del coordinador y de la Jetson | ✅ Implementado (`coordinador` v4.1, `mision_usv1` v3) y validado en banco: vigilancia HOLD a 5,2 s y RTL pedido a 30 s; casos 2a–2d del coordinador correctos |
| 4. Recuperación manual | Emisora RC emparejada y conmutador a MANUAL con prioridad, en los dos |

### Parámetros del autopiloto (comprobar los nombres en ArduRover 4.7.2 con Mission Planner)
- [ ] Batería: umbral bajo de 21,0 V → RTL (`BATT_LOW_VOLT`, `BATT_FS_LOW_ACT`), con el módulo de potencia calibrado
- [ ] Posicionamiento: fallo del EKF → Hold (`FS_EKF_ACTION`)
- [ ] USV2: pérdida de comunicación con las estaciones → RTL (`FS_GCS_ENABLE`, `FS_GCS_TIMEOUT`, `FS_ACTION`). **A verificar:** ArduPilot solo cuenta los heartbeats del sysid de GCS configurado. Para que el RTL salte *solo* al perder MAVROS **y** el RFD900x, MAVROS y Mission Planner deben enviar heartbeat con ese sysid.
- [ ] USV1: el fallo de GCS del autopiloto no interviene; la pérdida de la red local la gestiona la Jetson (mecanismo 3)
- [ ] Guardar los parámetros de cada Pixhawk en un `.param` (respaldo y anexo)

---

## 0. Requisitos antes de la primera salida (en el laboratorio)

- [ ] Batería y módulo de potencia montados en los dos USV
- [ ] M8N montado en el USV1 (quita el aviso *Compass 2 not found*) y brújula calibrada en los dos, ya montados en el casco
- [ ] PreArm limpio en los dos, comprobado con Mission Planner
- [ ] **A3**: armado y desarmado por ROS 2 sin hélices en los dos (`lanza_mision_usv1.sh armar` y `armar_usv2:=true`)
- [ ] **Prueba 3 de la 3.4.1 (M7, M12)** hecha (ver § P3)
- [ ] **Prueba 4 de la 3.4.1 (M10)** hecha en banco (ver § P4)
- [ ] Waypoints reales del sitio en el `.yaml` de misión (los de `mision_flota_prueba.yaml` son de ejemplo), comprobados sobre el mapa de Mission Planner
- [ ] Versiones finales de los scripts en la Jetson (`~/usv1_shared/`) y en WSL (`~`)
- [ ] Servicio de arranque automático instalado en la Jetson (`instala_servicio_usv1.sh`, una sola vez) y probado: al encender, `comprueba_usv1.sh` da USV1 LISTO
- [ ] `mkdir -p ~/pruebas_campo/bags` en WSL

### Material
- [ ] Portátil de la base cargado y su cargador
- [ ] Rocket (base), con su antena, su PoE, el cable Ethernet y un soporte elevado (mástil o trípode); Bullet de cada USV
- [ ] RFD900x de la base y de los USV, con sus antenas
- [ ] Baterías de los USV cargadas y de repuesto
- [ ] Emisora RC con pilas
- [ ] Cable USB del Pixhawk 1 y cable Ethernet del Pixhawk 2 de repuesto
- [ ] Para la P1 de la 3.4.2: soporte para el Bullet, batería y PoE del equipo móvil, teléfono; telémetro de respaldo por si falla el GPS
- [ ] Herramientas, bridas, cinta y bolsas secas

---

## 1. Red

- [ ] Rocket alimentado, elevado y apuntado hacia la zona de trabajo
- [ ] USV encendidos y Bullets enlazados (LED de señal)
- [ ] `ping 10.42.0.20` → Jetson del USV1
- [ ] `ping 192.168.1.30` → Pixhawk 2
- [ ] `ip route | grep 192.168.1` muestra `src 192.168.1.10`. Si no: `sudo systemctl restart ruta-usv2`
- [ ] Mission Planner ve los dos vehículos por el RFD900x (*no* por UDP 14550, que es para MAVROS)

## 2. USV1 (Jetson): arranque automático

La Jetson arranca sola el contenedor y todos los nodos al encenderse (servicio `usv1`: agente DDS con su supervisor, `mision_usv1`, eco de M5, controlador de la D455 y `camara_usv1`). **No hay que abrir terminales en la Jetson.**

- [ ] Configuración en `~/usv1_shared/usv1.conf`: `ARMAR_USV1=si` solo para misiones en el agua y **tras validar A3**; `CAMARA=si`; `FUENTE_CAMARA=d455`
- [ ] D455 y USB del Pixhawk 1 conectados (pueden conectarse antes o después de encender)
- [ ] Encender el USV1 y esperar ~1 min
- [ ] GPS con fix en el USV1 (si no, `mision_usv1` rechaza la misión por posición no válida)

Si hace falta trabajar a mano en la Jetson (banco): `sudo systemctl stop usv1`, trabajar con `jazzy` como siempre y, al terminar, `sudo systemctl start usv1`.

## 3. Base (WSL)

- [ ] Mission Planner sin conexión UDP en el 14550
- [ ] Terminal B1: `jazzy` (base_jazzy + Discovery Server)
- [ ] Terminal B2: `bash ~/comprueba_usv1.sh` → **USV1 LISTO** (servicio, contenedor, nodos, acción, servicios, tópicos y datos reales). Resumen de órdenes en `arranque_flota.md`
- [ ] Terminal B2: `bash ~/mavros_usv2.sh` → **USV2 LISTO**
- [ ] GPS con fix en el USV2 (si no, el coordinador no arranca: `exigir_gps`)

## 4. Registro (antes de cada misión o prueba)

- [ ] Terminal B3, bag: `DEST=~/pruebas_campo/bags bash ~/grabar_bag.sh <nombre_prueba>`
- [ ] Terminal B4, M5: `DIR=~/pruebas_campo bash ~/medir_m5.sh <duracion_s> "<nota: sitio, prueba, distancia>"`
- [ ] Terminal B6, muestras de la cámara: `DIR=~/pruebas_campo bash ~/receptor_muestras.sh <nombre_prueba>` (una imagen cada 20 s; la grabación empieza sola con la misión)
- [ ] Grabación de pantalla de Mission Planner (sirve de prueba en la P4 y en la P1 de la 3.4.2)
- [ ] Anotar la hora de inicio, el viento y el estado del agua

## 5. Misión

- [ ] Los dos USV en el agua, en la posición de salida, con alguien listo en la emisora RC
- [ ] Terminal B5: `bash ~/coordinador.sh ~/<mision>.yaml -p usv2:=real -p armar_usv2:=true`
- [ ] Comprobar que los dos pasan a GUIDED y avanzan hacia el primer waypoint

### Parada de emergencia, de más a menos suave
1. **Ctrl+C en el coordinador** → cancela la misión y deja la flota en HOLD (validado en banco: 91 ms)
2. **Mission Planner por el RFD900x** → HOLD o RTL del vehículo afectado
3. **Emisora RC → MANUAL** en el vehículo afectado
4. Desarmar desde Mission Planner o desde la emisora

Además, cada waypoint tiene un timeout de 600 s, tras el cual el vehículo pasa a HOLD sin intervención.

## 6. Al terminar cada misión o prueba

- [ ] Los dos en HOLD y desarmados
- [ ] Ctrl+C en el bag (B3) y en el medidor (B4) si no han terminado solos. Los dos guardan lo registrado
- [ ] Comprobar que existen el `.log` y el `.csv` de M5, el bag y su `_info.txt`, y el log del coordinador en `~/logs`
- [ ] Anotar el resultado (completada, abortada o cancelada) y cualquier incidencia

## 7. Al recoger

- [ ] Datos de la cámara: `DIR=~/pruebas_campo bash ~/descargar_datos_usv1.sh todas` (vídeo, imágenes a 2 Hz y `capturas.csv`)
- [ ] Copiar los logs de la Jetson: `scp diego@10.42.0.20:~/usv1_shared/*.log ~/pruebas_campo/jetson/`
- [ ] Descargar los logs de vuelo (`.bin`) de los dos Pixhawk con Mission Planner
- [ ] Apagar en orden: coordinador, MAVROS y `jazzy` en la base; en la Jetson, `sudo systemctl stop usv1` (cierra bien el vídeo) o simplemente apagar si no hay grabación en curso; después la alimentación
- [ ] Copia de seguridad de `~/pruebas_campo` en Windows o en la nube

---

# Procedimiento de cada prueba pendiente

## P3 de la 3.4.1 — Verificación física de componentes (M7, M12)

Censo, en el laboratorio, con los vehículos montados.

- [ ] Pesar cada USV con todo el hardware nuevo y restar la masa original → **M7: masa añadida ≤ 5 kg por vehículo**
- [ ] Comprobar uno por uno que se accede a todos los conectores sin desmontaje mayor → **M12: Sí**
- [ ] Fotos de cada vehículo y de cada conector, como evidencia

## P2 de la 3.4.1 — Sensores en misión continua (M2, M3, M9)

Misión continua de **al menos 30 min**, en exterior (GPS con fix) y con los **módulos de potencia montados** (si no, la batería cuenta como sensor no disponible). Sensores de M2: cámara del USV1 + GPS, IMU y batería de cada USV.

- [ ] USV1 con el servicio en marcha (`comprueba_usv1.sh` → USV1 LISTO) y MAVROS del USV2 (USV2 LISTO)
- [ ] Terminal B3: `DIR=~/pruebas_campo bash ~/medir_sensores.sh 1860 "P2 3.4.1, <sitio>"` (31 min)
- [ ] Arrancar la grabación a mano (no hay misión): `docker exec base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; ros2 service call /usv1/camara/grabar std_srvs/srv/SetBool '{data: true}'"`
- [ ] A los 31 min, pararla con `'{data: false}'`
- [ ] `DIR=~/pruebas_campo bash ~/descargar_datos_usv1.sh`
- [ ] `python3 ~/analiza_p2.py --camara ~/pruebas_campo/camara_usv1/sesion_<fecha>/capturas.csv --sensores ~/pruebas_campo/sensores_<fecha>.csv --salida ~/pruebas_campo/p2_3_4_1 --nota "<sitio>"`
- **Criterio:** M2 ≥ 90 % de muestras válidas; M3 ≥ 90 % ≤ 500 ms; M9 ≥ 1 Hz
- Limitación a anotar: sin metadatos de la D455, M3 se mide desde la llegada de la imagen a la Jetson hasta su disponibilidad en ROS 2

## P4 de la 3.4.1 — Mecanismos de recuperación ante fallos (M10)

Censo de los cuatro mecanismos. **Criterio: al menos tres actúan correctamente.**
Montaje: banco o caballete en la orilla, los dos USV armados **sin hélices**, misión en curso (coordinador, `mision_usv1` y MAVROS en marcha), registro completo (§ 4) y grabación de pantalla de Mission Planner. Se provoca un fallo cada vez y, antes del siguiente, se restablece todo.

| # | Fallo provocado | Cómo provocarlo | Respuesta esperada | Mecanismo |
|---|---|---|---|---|
| 1 | Pérdida de la red local | Desconectar la alimentación PoE del Rocket | USV1: Hold a los 5 s y RTL a los 30 s (Jetson). USV2: se detiene al alcanzar su punto. Mission Planner conserva el mando de los dos por el RFD900x | 1 y 3 |
| 2 | Pérdida del RFD900x | Desconectar la radio de la base | La misión continúa; aviso al operador | 1 |
| 3 | Pérdida de ambos enlaces | 1 + 2 a la vez | USV1: RTL (Jetson); USV2: RTL (autopiloto) | 2 y 3 |
| 4 | Batería baja | Subir temporalmente el umbral por encima de la tensión real (simulación; anotarlo y **restaurarlo** después) | El vehículo afectado pasa a RTL y el coordinador pone al otro en Hold | 2 y 3 |
| 5 | Degradación del posicionamiento | Desconectar el GPS del vehículo en marcha (requiere fix previo: hacerlo al aire libre) | El vehículo afectado pasa a Hold y el otro también | 2 y 3 |
| 6 | Fallo del ordenador a bordo del USV1 | Detener `mision_usv1` y el agente (o apagar la Jetson) | El coordinador detecta la pérdida de los tópicos y pone el USV2 en Hold; el USV1 se recupera desde Mission Planner o con la emisora | 1, 3 y 4 |
| 7 | Toma manual | Conmutador de la emisora → MANUAL durante la misión | Pasa a MANUAL con prioridad sobre GUIDED, en los dos | 4 |

- [ ] Registrar para cada caso: hora del fallo, modo resultante, tiempo de respuesta (en el bag o el `.bin`) y si se cumplió lo esperado
- [ ] Resultado: ___ de 4 mecanismos actúan correctamente

## P2 de la 3.4.2 — Modificación del casco y estabilidad (M11)

Censo, en el agua, con los vehículos completos. Seguir el procedimiento de la sección 3.4.2.

- [ ] Comprobar que no se ha modificado estructuralmente el casco
- [ ] Comprobar la flotación y la estabilidad con toda la carga montada, antes de cualquier misión autónoma

## P1 de la 3.4.2 — Alcance del canal principal (M8)

Tres recorridos a pie, alejando del Rocket (fijo en la base) el **Pixhawk 2 con su Bullet**, a distancia creciente y en línea de vista hasta perder el enlace. Se reporta el **alcance mínimo observado** de los tres como estimación conservadora. **Criterio: ≥ 100 m** (valor ideal: 1000 m). El medidor de M8 da la distancia por GPS, y airOS la evolución de la señal.

Material del equipo móvil:
- [ ] Pixhawk 2 con el GPS montado y con fix
- [ ] Bullet 2, con su cable Ethernet hasta el Pixhawk 2
- [ ] Alimentación de los dos: batería con el módulo de potencia para el Pixhawk y el PoE del Bullet
- [ ] Un palo o soporte para llevar el Bullet a la **altura que tendrá montado en el USV**; medir y anotar esa altura
- [ ] Teléfono para hablar con la base

Montaje de la base:
- [ ] Rocket fijo, a la altura y en la orientación de las misiones; anotar su altura
- [ ] `jazzy` y `bash ~/mavros_usv2.sh` → **USV2 LISTO**, con el equipo móvil junto a la base
- [ ] airOS del Rocket abierto en el navegador (página principal, con la señal de la estación remota)
- [ ] Trayecto elegido: recto, despejado y, si es posible, sobre el agua o pegado a la orilla. Si va sobre tierra, anotarlo para el informe

En cada recorrido:
- [ ] Equipo móvil junto a la base (la primera posición válida se toma como base) y lanzar:
  `DIR=~/pruebas_campo bash ~/medir_alcance.sh <N> "<sitio, altura Bullet X m, altura Rocket Y m>" --vehiculo USV2`
- [ ] Avanzar por tramos: **parar 20–30 s cada 25–50 m**. En cada parada, el operador de la base escribe en el medidor la lectura de airOS y pulsa Enter, por ejemplo `-58 dBm, ruido -95, cap 300/280`. Queda guardada como MARCA con la distancia
- [ ] Cerca del límite (señal por debajo de ~ -80 dBm, o `SIN RESPUESTA` intermitente), acortar los tramos a 10 m
- [ ] Pérdida de enlace: **5 s seguidos sin respuesta** (criterio fijado; el mismo en los tres recorridos). El medidor lo marca como `>>> ENLACE PERDIDO a … m`
- [ ] Seguir unos 20 m más para confirmar que no vuelve, y regresar hacia la base hasta `ENLACE RECUPERADO` (anotar también esa distancia)
- [ ] Ctrl+C en el medidor → `.log` y `.csv` con el alcance del recorrido, los eventos y las marcas
- [ ] Captura de airOS en la última parada con enlace

- [ ] Resultado: recorridos ___ m / ___ m / ___ m → alcance mínimo observado ___ m
- Para el informe: la curva de señal de airOS frente a la distancia (las marcas) muestra que la pérdida coincide con la caída de la señal; la distancia que estima airOS es aproximada y no sustituye a la del GPS

## P1 de la 3.4.3 — Navegación cooperativa por waypoints (M4, M5)

- [ ] Misión coordinada de **al menos 20 min** con los dos USV
- [ ] `DIR=~/pruebas_campo bash ~/medir_m5.sh 1200 "P1 3.4.3 misión N"` → ≈ 1200 muestras por USV
- [ ] Bag completo: la trayectoria planeada frente a la real da M4
- **Criterio, para cada USV:** ≥ 90 % de las posiciones con error transversal ≤ 2 m (M4) y ≥ 90 % de los mensajes con latencia ≤ 1 s (M5)

## P2 de la 3.4.3 — Tasa de éxito de misión (M6)

- [ ] **5 misiones** con al menos 5 puntos de muestreo por USV → 50 ensayos
- [ ] Anotar por cada punto: alcanzado / no alcanzado
- **Criterio:** ≥ 85 % de los puntos alcanzados

---

## Si algo falla

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| El ping al Pixhawk 2 no responde | Se perdió la ruta, o falla la alimentación o el Bullet 2 | `sudo systemctl restart ruta-usv2`; revisar los LED y el cable |
| `mavros_usv2.sh`: UDP 14550 ocupado | Mission Planner conectado por UDP | Desconectarlo del UDP; usar solo el RFD900x |
| No aparece USV2 LISTO (sin COMMAND_ACK) | El autopiloto no está listo | Apagar y encender la alimentación del Pixhawk 2 y relanzar |
| El USV1 se queda en `running...` o los servicios no responden | El agente no tiene sesión | Revisar `agente_salida_<fecha>.log`; desconectar y reconectar el USB (el supervisor relanza el agente) |
| `The passed service type is invalid` | Falta cargar el workspace | `source /root/ws_usv/install/setup.bash` |
| El coordinador no empieza | Algún USV sin fix de GPS | Esperar el fix; no desactivar `exigir_gps` en campo |
| `mision_usv1` rechaza la misión | Posición (0,0) o primer waypoint a más de 2 km | Esperar el fix; revisar las coordenadas del `.yaml` |
| M5 del USV1: todo perdido | Eco no lanzado o problema con el Discovery Server | Revisar J2; `ros2 node list --no-daemon --spin-time 5` |
| M5 del USV2: todo perdido | MAVROS desconectado | Revisar B2 y `/usv2/mavros/state` |
| `ros2 topic echo` no muestra nada en la base | Limitación conocida con el Discovery Server | Mirar el bag o los logs |
| `comprueba_usv1.sh`: falta un nodo del USV1 | El nodo se cayó o se está relanzando | En la Jetson: `tail -30 ~/usv1_shared/servicios_usv1.log` y el log de ese nodo; `sudo systemctl restart usv1` |
| `No RealSense devices were found!` | La D455 no está conectada o el contenedor no ve el USB | Revisar el cable (USB 3, puerto azul); el contenedor ya monta `/dev` y la detecta al conectarla |
| Se recupera la red pero tarda 80–110 s | Reconexión de la red/MAVROS tras un corte | Esperar; mientras, el respaldo es el RFD900x. Revisar `NET_DHCP` del Pixhawk 2 |
