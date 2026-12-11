# USV1 onboard software (Jetson)

Runs in the `usv1_jazzy` container (image `usv1_jazzy_dds`), started automatically at boot by the `usv1` systemd service. Versions used in the lake validation (1 Dec 2026).

## Automatic start-up

| File | Description |
|---|---|
| `usv1.service` | systemd unit that starts the container at boot and restarts it on failure |
| `arranque_usv1.sh` | Starts the `usv1_jazzy` container (host network, USB devices, Discovery Server) and runs `servicios_usv1.sh` inside it |
| `servicios_usv1.sh` | v2: starts every node inside the container, relaunches any node that stops and closes them cleanly on shutdown; exits with code 3 when the data watchdog asks for a container restart |
| `usv1.conf` | Start-up options read by `servicios_usv1.sh`: automatic arming, camera source and resolution, data watchdog, live view |
| `instala_servicio_usv1.sh` | Installs and enables the `usv1` service (run once on the Jetson, outside the container) |

## Nodes

| File | Description |
|---|---|
| `mision_usv1.py` | Mission node, v3: `/usv1/mision` action server, targets sent through `/ap/cmd_gps_pose`, arming and mode changes through `/ap/arm_motors` and `/ap/mode_switch`; link watchdog on `/coordinador/presencia` (Hold after 5 s, RTL after 30 s, no automatic resume). Includes the 30 Nov 2026 change that continues when the coordinator has already armed the vehicle |
| `lanza_mision_usv1.sh` | Launches `mision_usv1` with or without arming and logs its output |
| `agente_usb_auto.sh` | Micro XRCE-DDS agent supervisor, v4: starts a new agent each time the autopilot appears on USB and restarts sessions restored without autopilot entities |
| `vigilancia_datos_usv1.py` | Data watchdog: checks that the autopilot actually publishes data after the DDS session is established and requests a container restart otherwise (at most 3 per hour) |
| `eco_usv1.py`, `lanza_eco_usv1.sh` | Echo node for the M5 latency measurement |

## Camera

| File | Description |
|---|---|
| `camara_usv1.py` | v3: RealSense D455 capture at 2 Hz (1280 × 720), MP4 video on the Jetson, geotagged sample to the base every 20 s, optional live view, `capturas.csv` with validity and latency (M2, M3, M9) and `resumen.json` with the clock offset to the base |
| `lanza_d455.sh` | Starts the D455 driver (colour only) with the profile set in `usv1.conf` |
| `lanza_camara_usv1.sh` | Launches `camara_usv1` with the parameters set in `usv1.conf` |
| `instala_camara.sh` | Installs the camera dependencies in the container and saves the `usv1_jazzy_dds` image |

## Bench tools (`tools/`)

Not used by the system in operation; kept to diagnose and reproduce the setup on the bench.

| File | Description |
|---|---|
| `diag_d455.sh` | Checks that the container can access the D455: USB bus, `/dev` nodes, video devices, privileges and librealsense |
| `verifica_camara.sh` | Checks that the image has the camera dependencies (OpenCV, `realsense2_camera`) and that `camara_usv1.py` is in place |
| `info_interfaces.sh` | Lists the ArduPilot DDS interfaces used by `mision_usv1` and the contents of the workspace |
| `cliente_mision.py`, `mision_prueba.yaml` | Test client of the `/usv1/mision` action: sends the waypoints of a YAML file and shows feedback and result without the coordinator |
