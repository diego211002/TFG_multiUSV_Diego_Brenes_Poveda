# Base station software

ROS 2 Jazzy nodes and scripts that run in the base station container (`base_jazzy`, WSL). Versions used in the tests reported in the thesis.

| File | Description |
|---|---|
| `coordinador.py` | Fleet coordinator, v5.3: joint arming ("all or nothing"), `/usv1/mision` action client, follower route generation, minimum separation (10 m; 6 m on arrival), supervision of both vehicles with a 6 s persistence window, `/coordinador/presencia` at 2 Hz, final M6 summary |
| `registro_flota.py` | 1 Hz telemetry of both USVs (`telemetria.csv`) |
| `medidor_m5.py` | Coordination latency (M5): ping/echo with USV1, MAVLink time sync with USV2 |
| `medidor_alcance.py` | Communication range (M8): one request per second, link lost after 5 s without reply, distance marks |
| `medidor_sensores.py` | Sensor availability (M2) in 1 s windows |
| `receptor_muestras.py` | Stores the geotagged camera samples sent by USV1 every 20 s |
| `visor_vivo.py` | Live view of the USV1 camera in the browser |
| `lanza_mision.sh` | Runs a complete mission from one terminal: disarm, recording (bag, telemetry, M5, samples), coordinator, summary and analysis |
| `mavros_usv2.sh` | Starts MAVROS for USV2 (UDP 14550) |
| `mision_lago.py`, `prepara_misiones.py` | Convert Mission Planner `.kml` routes into mission files and review them |
| `diagnostico_usv.sh`, `comprueba_usv1.sh` | Pre-mission checks of each vehicle |
| `descargar_datos_usv1.sh` | Downloads camera sessions and logs from the Jetson |
| `grafo_ros.py` | Captures the ROS 2 graph (nodes, topics, services, actions) to JSON and DOT, used instead of `rqt_graph` because the container has no display |

Usage of `grafo_ros.py` inside the base container:

```bash
ROS_SUPER_CLIENT=TRUE python3 grafo_ros.py grafo_mision 8
```
