# USV1 onboard software (Jetson)

Runs in the `usv1_jazzy` container, started automatically at boot by the `usv1` systemd service.

| File | Description |
|---|---|
| `mision_usv1.py` | Mission node, v3: `/usv1/mision` action server, targets sent through `/ap/cmd_gps_pose`, arming and mode changes through `/ap/arm_motors` and `/ap/mode_switch`; link watchdog on `/coordinador/presencia` (Hold after 5 s, RTL after 30 s, no automatic resume) |
| `camara_usv1.py` | RealSense D455 capture at 2 Hz (1280 × 720), MP4 video on the Jetson, geotagged sample to the base every 20 s, `capturas.csv` with validity and latency (M2, M3, M9) |
| `eco_usv1.py` | Echo node for the M5 latency measurement |
| `vigilancia_datos_usv1.py` | Checks that the autopilot publishes data after the DDS session is established |
| `agente_usb_auto.sh` | Micro XRCE-DDS agent supervisor: restarts sessions restored without autopilot entities |
| `lanza_camara_usv1.sh`, `lanza_d455.sh`, `instala_camara.sh` | Camera start-up and installation |
| `usv1.service` | systemd unit that starts the container and all nodes |
