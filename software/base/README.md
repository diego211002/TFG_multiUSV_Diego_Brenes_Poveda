# Base station software

ROS 2 Jazzy nodes and scripts that run on the base station (WSL 2, container `base_jazzy`). Versions used in the lake validation (1 Dec 2026).

## Mission execution

| File | Description |
|---|---|
| `lanza_mision.sh` | Runs a complete mission from one terminal: checks, disarm, live view, recording (bag, telemetry, M5, camera samples and, with `--larga`, sensors), coordinator, summary and analysis |
| `coordinador.py` | Fleet coordinator, v5.3: joint arming ("all or nothing"), `/usv1/mision` action client, follower route generation, minimum separation (10 m; 6 m on arrival), supervision of both vehicles with a 6 s persistence window, `/coordinador/presencia` at 2 Hz, return to the start point and final M6 summary |
| `registro_flota.py` | Telemetry of both USVs at 1 Hz in one row (`telemetria.csv`) and data freshness summary |
| `mavros_usv2.sh`, `ayudante_mavros_usv2.py` | Start MAVROS for USV2 (UDP 14550), check that the autopilot accepts commands and set the MAVLink stream rate |
| `prepara_misiones.py` | Converts Mission Planner `.kml` routes into mission files: start point H as the USV1 waiting point, sampling points, USV2 arrival point and review `.kml` |
| `mision_lago.py` | Creates and reviews missions from points copied from Google Maps (used before `prepara_misiones.py`) |

## Measurement

| File | Description |
|---|---|
| `prueba_m1_ciclos.py`, `prueba_m1_ciclos.sh` | Start-up cycle and command response (M1): 25 cycles per vehicle, mode change accepted within 120 s |
| `prueba_control_cli.sh` | Control test of M1 with the standard ROS 2 tools only (`ros2 service call`) |
| `medidor_m5.py` | Coordination latency (M5): ping/echo with USV1, MAVLink time sync with USV2 |
| `medidor_sensores.py` | Sensor availability (M2) in 1 s windows |
| `medidor_alcance.py`, `medir_alcance.sh` | Communication range (M8): one request per second, link lost after 5 s without reply, distance marks |
| `receptor_muestras.py` | Stores the geotagged camera samples sent by USV1 every 20 s |
| `visor_vivo.py` | Live view of the USV1 camera in the browser (`http://localhost:8080`) |
| `grafo_ros.py` | Captures the ROS 2 graph (nodes, topics, services, actions) to JSON and DOT, used instead of `rqt_graph` because the container has no display |

## Checks and data

| File | Description |
|---|---|
| `diagnostico_usv.py`, `diagnostico_usv.sh` | Diagnosis of one vehicle after assembly: autopilot data rates, key parameters, mode change without arming and pre-arm checks |
| `comprueba_usv1.sh` | Checks the USV1 from the base without changing anything on the vehicle ("USV1 LISTO") |
| `descargar_datos_usv1.sh` | Downloads camera sessions and logs from the Jetson |

## Manual launchers (`manual/`)

Equivalent to `lanza_mision.sh`, one terminal per process.

| File | Description |
|---|---|
| `coordinador.sh` | Runs the coordinator (or the USV1 simulator in `tools/`) inside `base_jazzy` |
| `grabar_bag.sh` | Records a rosbag2 bag inside `base_jazzy` and copies it to WSL |
| `medir_m5.sh`, `medir_sensores.sh`, `receptor_muestras.sh`, `visor_vivo.sh` | Run the corresponding node inside `base_jazzy` |

## Bench tools (`tools/`)

| File | Description |
|---|---|
| `prueba_vigilancia.py`, `prueba_vigilancia.sh` | Bench test of the USV1 link watchdog (M10): replaces the coordinator, publishes `/coordinador/presencia` and then cuts it |
| `sim_mision_usv1.py` | Simulator of `mision_usv1` (same `/usv1/mision` action server) to test the coordinator without GNSS or navigation |
| `genera_mision.py`, `genera_mision.sh` | Creates a short mission from the current USV1 position (land tests) |

Usage of `grafo_ros.py` inside the base container:

```bash
ROS_SUPER_CLIENT=TRUE python3 grafo_ros.py grafo_mision 8
```
