# Docker images and interfaces

The base station and the USV1 Jetson run ROS 2 Jazzy in Docker containers, so both use the same software. The images were built interactively on top of the official `ros:jazzy-ros-base` image and saved with `docker commit`; the Dockerfiles in this folder reproduce their contents.

| Path | Description |
|---|---|
| `base/Dockerfile` | Base station image `base_jazzy_ap` (WSL 2, amd64): MAVROS and the GeographicLib geoid data for USV2, `ardupilot_msgs` (ArduPilot Rover-4.7.2) for the DDS interface of USV1, and `usv_interfaces` |
| `usv_interfaces/` | Custom interfaces package: `Mision` action (route sent to USV1) and `EstadoFlota` and `Obstaculo` messages |

## Build

From this folder:

```bash
docker build -f base/Dockerfile -t base_jazzy_ap .
```

Inside the container, `/opt/ap_ws` holds `ardupilot_msgs` and `/root/ws_usv` holds `usv_interfaces`; both are loaded from `/root/.bashrc`.
