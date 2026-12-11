# Parámetros de seguridad y RFD900x — ArduRover 4.7.2

> 20/11/2026. Configuración de los mecanismos 1, 2 y 4 de recuperación (M10) en los dos Pixhawk. El mecanismo 3 (vigilancia de la Jetson y supervisión del coordinador) ya está en `mision_usv1` v3 y `coordinador` v4.
> Se carga con Mission Planner → Config → Full Parameter List → *Load from file* (`usv1_seguridad.param` / `usv2_seguridad.param`) → revisar → *Write Params*. Después, exportar los parámetros completos de cada Pixhawk a un `.param` (respaldo y anexo del informe).

---

## 1. Lo que hay que saber antes de cargar nada

1. **En 4.7 cambiaron nombres.** `SYSID_THISMAV` pasa a `MAV_SYSID` y `SYSID_MYGCS` pasa a `MAV_GCS_SYSID`. Los de los failsafes (`FS_*`, `BATT_*`) no cambiaron.
2. **En Rover, `FS_ACTION` es una sola acción para el fallo de radio (emisora) y el de GCS.** No se puede poner RTL para uno y Hold para el otro.
3. **Por defecto, los failsafes se ignoran en HOLD.** Se activan también en HOLD con `FS_OPTIONS` bit 0. Lo necesitamos: si un vehículo está parado en HOLD (por un obstáculo o por la vigilancia) y se queda sin batería o sin enlaces, debe hacer RTL igualmente.
4. **El fallo de GCS solo se activa si alguna vez ha habido una GCS conectada**, y solo cuenta los heartbeats de la GCS configurada (`MAV_GCS_SYSID`, con su rango hasta `MAV_GCS_SYSID_HI`). MAVROS se presenta por defecto con el sysid 1, así que **hoy sus heartbeats no cuentan**: solo contaría Mission Planner (255). Ver § 3.
5. **Fallo de radio sin emisora:** con `FS_THR_ENABLE` = 1 y sin emisora encendida, el fallo de radio salta nada más arrancar y, según el foro de ArduPilot, bloquea el fallo de GCS. **Si un día se prueba sin emisora, poner `FS_THR_ENABLE` = 0.**

---

## 2. Valores propuestos

| Parámetro | USV1 | USV2 | Por qué |
|---|---|---|---|
| `MAV_SYSID` | 1 | 2 | Identificador de cada vehículo (el USV2 ya está en 2) |
| `FS_ACTION` | 1 (RTL) | 1 (RTL) | Acción del fallo de radio y del de GCS. Diseño: pérdida de ambos enlaces → RTL |
| `FS_OPTIONS` | 1 | 1 | Bit 0: los failsafes también actúan en HOLD |
| `FS_THR_ENABLE` | 1 | 1 | Fallo de radio activado: si se pierde la emisora (el mecanismo 4), el vehículo vuelve. **Consecuencia: apagar la emisora durante la misión provoca RTL** |
| `FS_GCS_ENABLE` | **0** | **1** | USV1: la pérdida de la red local la gestiona la Jetson; un fallo de GCS por el RFD900x dispararía RTL al perder solo el respaldo. USV2: RTL al perder MAVROS **y** Mission Planner |
| `FS_GCS_TIMEOUT` | — | 5 | s sin heartbeat de la GCS. Si en 4.7.2 no existe, el tiempo lo fija `FS_TIMEOUT` |
| `MAV_GCS_SYSID` | 255 | **254** | USV2: rango de GCS 254–255 para que cuenten MAVROS (254) y Mission Planner (255). Ver § 3 |
| `MAV_GCS_SYSID_HI` | — | 255 | Límite superior del rango. **Comprobar que existe** en la lista completa de parámetros |
| `FS_EKF_ACTION` | 1 (Hold) | 1 (Hold) | Degradación del posicionamiento → Hold (valor por defecto) |
| `FS_EKF_THRESH` | 0,8 | 0,8 | Sensibilidad por defecto |
| `BATT_LOW_VOLT` | 21,0 | 21,0 | Umbral del diseño (Sección 4.3.3). **Requiere el módulo de potencia midiendo la batería TATTU** |
| `BATT_LOW_TIMER` | 10 | 10 | s por debajo del umbral antes de actuar (evita falsos disparos por picos) |
| `BATT_FS_LOW_ACT` | 1 (RTL) | 1 (RTL) | Batería baja → RTL |
| `BATT_CRT_VOLT` | 19,8 | 19,8 | *Propuesta, no está en el diseño:* segundo escalón a 3,3 V/celda |
| `BATT_FS_CRT_ACT` | 2 (Hold) | 2 (Hold) | *Propuesta:* si la batería llega a crítica durante el RTL, se detiene en vez de quedarse sin energía navegando |
| `NET_P2_TYPE` | — | 0 | *Decisión pendiente:* desactiva la copia del MAVLink hacia 192.168.1.20:14551, que nadie usa |

`BATT_MONITOR` y la calibración de tensión dependen del módulo de potencia que se monte, y por eso no van en los `.param`: se configuran en Mission Planner → *Initial Setup → Battery Monitor*.

---

## 3. MAVROS como GCS del USV2 (sysid 254)

Para que el USV2 haga RTL **solo** al perder los dos enlaces, el autopiloto tiene que contar como GCS tanto a MAVROS (red local) como a Mission Planner (RFD900x):

- Mission Planner usa el sysid **255**.
- MAVROS debe usar el **254**; no conviene que use también el 255, porque habría dos GCS con el mismo identificador.
- En el USV2, `MAV_GCS_SYSID` = 254 y `MAV_GCS_SYSID_HI` = 255.

**A comprobar en el laboratorio** (antes de tocar `mavros_usv2.sh`):
```bash
docker exec base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; ros2 launch mavros apm.launch --show-args"
```
Si sale un argumento para el sysid, se pasa en el lanzamiento. Si no, se lanza el nodo con `-p system_id:=254`. Lo cambio en `mavros_usv2.sh` cuando sepamos cuál.

**Orden importante:** no activar `FS_GCS_ENABLE` = 1 en el USV2 hasta que MAVROS use el sysid 254. Mientras MAVROS siga con el 1, el autopiloto solo cuenta a Mission Planner: si se cierra Mission Planner, el USV2 haría RTL aunque MAVROS siga conectado. Hasta entonces, cargar el `.param` del USV2 con `FS_GCS_ENABLE,0`.

**Si `MAV_GCS_SYSID_HI` no existe en 4.7.2:** dejar `MAV_GCS_SYSID` en 255 y que MAVROS use también el 255 (cada GCS va por un enlace distinto: UDP y COM). Hay que comprobar después que Mission Planner y MAVROS siguen funcionando a la vez.

Riesgo a vigilar: `MAV_OPTIONS` bit 0 («aceptar MAVLink solo de la GCS») debe quedarse **desactivado**, o el autopiloto ignoraría al coordinador si algún día cambia el sysid.

---

## 4. RFD900x (mecanismo 1: enlace redundante y estación de respaldo)

### 4.1. Radios (Mission Planner → *Initial Setup → Optional Hardware → SiK Radio*)
| Ajuste | Par USV1 | Par USV2 | Nota |
|---|---|---|---|
| `NETID` | 25 | 26 | **Distinto en cada par**: base-USV1 y base-USV2 no deben mezclarse |
| `BAUD` | 57 | 57 | 57 600 bit/s, igual que `SERIAL1_BAUD` |
| `AIR_SPEED` | 64 | 64 | Por defecto; subirlo reduce el alcance |
| `TXPOWER` | 27 | 27 | ≈ 500 mW (diseño). 30 = 1 W |
| Banda | 868 MHz | 868 MHz | Diseño (versión europea) |
| `MAVLINK` | 1 | 1 | Modo MAVLink del firmware SiK |

Se configuran por parejas: el de la base y el del vehículo con los mismos valores.

### 4.2. Pixhawk (puerto TELEM1 = SERIAL1)
| Parámetro | Valor | Nota |
|---|---|---|
| `SERIAL1_PROTOCOL` | 2 | MAVLink 2 |
| `SERIAL1_BAUD` | 57 | Igual que el `BAUD` de la radio |

**Alimentación:** a potencia alta el RFD900x tiene picos de corriente notables. Comprobar en el manual del Pixhawk 6X el límite de corriente de TELEM1; a 500 mW suele bastar, pero si hay reinicios de la radio, alimentarla aparte.

### 4.3. Estación de respaldo
- Dos módems en la base, uno por par, en **dos puertos COM**. Mission Planner admite varias conexiones a la vez: conectar primero el USV1 y después el USV2.
- **No choca con MAVROS**, que usa UDP 14550 y no los COM. Mission Planner **no debe** abrir conexión UDP mientras corre MAVROS.
- Comprobación: con MAVROS en marcha, Mission Planner ve los dos vehículos por los COM, muestra sus modos y puede cambiarlos.

---

## 5. Comprobaciones en banco tras cargar los parámetros (antes de la P4)

| Qué | Cómo | Esperado |
|---|---|---|
| Parámetros escritos | Releer en Mission Planner y exportar a `.param` | Coinciden con la tabla |
| Fallo de batería | Armado **sin hélices**, subir `BATT_LOW_VOLT` por encima de la tensión real | RTL a los 10 s (sin GPS puede rechazarse y quedar en Hold). **Restaurar 21,0** |
| Fallo de GCS (USV2) | Armado sin hélices, con MAVROS (254) y Mission Planner (255): cerrar primero uno y después el otro | Con uno solo cerrado, nada; con los dos, RTL a los 5 s |
| Fallo de EKF | Requiere fix: desconectar el GPS en exterior | Hold |
| Emisora | Apagar la emisora con el vehículo armado | RTL (comprueba `FS_THR_ENABLE`) |

Los failsafes pueden no actuar con el vehículo desarmado: por eso estas comprobaciones, igual que la P4, se hacen **armado sin hélices**.

---

## Fuentes
- [Rover Failsafes](https://ardupilot.org/rover/docs/rover-failsafes.html)
- [Parameter Name Changes (Rover)](https://ardupilot.org/rover/docs/common-param-name-changes.html)
- [EKF Failsafe (Rover)](https://ardupilot.org/rover/docs/common-ekf-inav-failsafe.html)
- [MAVLink basics (MAV_GCS_SYSID y MAV_GCS_SYSID_HI)](https://ardupilot.org/dev/docs/mavlink-basics.html)
- [Telemetry / Serial Port Setup](https://ardupilot.org/rover/docs/common-telemetry-port-setup.html)
- [Configuring a Telemetry Radio using Mission Planner](https://ardupilot.org/rover/docs/common-configuring-a-telemetry-radio-using-mission-planner.html)
- [Foro de ArduPilot: Rover GCS Failsafe (interacción con `FS_THR_ENABLE`)](https://discuss.ardupilot.org/t/rover-gcs-failsafe/144533)
