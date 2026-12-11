# Cooperative multi-USV system for autonomous environmental sampling

Supporting material for the undergraduate thesis (*Trabajo Final de Graduación*) **"Diseño de un sistema multi-USV autónomo y cooperativo para muestreo y monitorización ambiental en entornos acuáticos"**, by **Diego Brenes Poveda**, Licenciatura en Ingeniería Mecatrónica, Instituto Tecnológico de Costa Rica (TEC). The work was carried out at the MACS research group (TEP-995), Universidad de Sevilla, within the HAERA project.

The repository contains the software, configuration files, missions, test records and figures behind the results of the thesis. Each folder maps to a section of the report (see the table below), so every metric in Chapter 6 can be traced back to the data and code that produced it.

## System overview

- **Fleet:** two unmanned surface vehicles (USV1, leader; USV2, follower) built on the group's Invader platforms, each with a Pixhawk 6X running **ArduRover 4.7.2**.
- **USV1:** NVIDIA Jetson (ROS 2 Jazzy in Docker) connected to its autopilot through **Micro XRCE-DDS** (`/ap/*` interfaces), and an Intel RealSense D455 camera.
- **USV2:** no onboard computer. It is controlled from the base station through **MAVROS** over MAVLink/UDP.
- **Base station:** laptop with ROS 2 Jazzy in Docker (WSL 2), running the fleet coordinator (v5.3), the measurement tools and the data logging.
- **Links:** Ubiquiti airMAX 5 GHz local network (Rocket Prism 5AC at the base, Bullet AC on each USV) as the main channel, and an RFD900x telemetry link to a backup station (Mission Planner).

## Repository structure

| Folder | Contents | Report section |
|---|---|---|
| `software/base` | Fleet coordinator, mission launcher, fleet logger, measurement tools (M1, M2, M5, M8), sample receiver, live viewer, mission preparation and ROS 2 graph capture | 4.4, 4.5, 6.1 |
| `software/usv1` | Jetson nodes (mission, camera, echo and data watchdog), Micro XRCE-DDS agent supervisor and automatic start-up service | 4.4, 4.6 |
| `software/docker` | Dockerfile of the ROS 2 Jazzy image of the base station and custom interfaces (`usv_interfaces`) | 4.4.1 |
| `software/analysis` | Mission analyser (M4, M5, M6), analysis of the sensor test (M2, M3, M9) and figure scripts | 6.1, 6.4 |
| `configuration` | Autopilot parameters used in each test and field configuration of the radios | 4.2, 4.6, 6.6 |
| `missions` | Lake validation missions: executed mission files, original Mission Planner routes and review files | 6.4 |
| `tests` | Records and analysis results of each test, organised as in Section 3.4 | 6.2, 6.3, 6.4 |
| `figures` | Trajectories and cross-track error of the lake missions, with their data, and the measured ROS 2 graph | 6.1.1, 6.4 |
| `cad` | Print files of the protective cover | 4.7.2, Appendix C |
| `docs` | Fleet start-up procedure, field checklist, safety parameters and radio configuration notes | 3.4, 6.1 |

## Metrics and where to find their data

| Metric | Test | Folder |
|---|---|---|
| M1: functional tests passed | 3.4.1, Test 1 | `tests/3.4.1_P1_startup_M1` |
| M2, M3, M9: sensor availability, acquisition latency, capture rate | 3.4.1, Test 2 | `tests/3.4.1_P2_sensors_M2_M3_M9` |
| M7, M12: added mass, connector accessibility | 3.4.1, Test 3 | `tests/3.4.1_P3_physical_M7_M12` |
| M10: recovery mechanisms | 3.4.1, Test 4 | `tests/3.4.1_P4_recovery_M10` |
| M8: communication range | 3.4.2, Test 1 | `tests/3.4.2_P1_range_M8` |
| M11: unmodified and stable hull | 3.4.2, Test 2 | `tests/3.4.2_P2_hull_M11` |
| M4, M5, M6: trajectory error, latency, mission success rate | 3.4.3, Tests 1 and 2 | `tests/3.4.3_P1_P2_lake_validation_M4_M5_M6` |

## Data scope

All the records from which the Chapter 6 metrics are computed are included: 1 Hz telemetry, M5 latencies, camera capture logs (`capturas.csv`), coordinator and Jetson logs, the rosbag2 recordings of the lake missions (MCAP), the autopilot logs (`.bin`) of the lake missions and the analysis outputs.

**Videos and camera images.** Because of their size, the video recordings of the tests (including the stability afloat of Test 2 of 3.4.2) and the images and videos of the camera sessions are published on Google Drive, in the same folder structure as `tests/`: [test videos and camera images](https://drive.google.com/drive/folders/1DNkKxq_EGXwWeSH2zebhGAa2oxsYjBRR?usp=sharing).

Not included:
- the backup files of the radio configuration, because they contain credentials (their field parameters are documented in `configuration/README.md`);
- the camera housing of USV1, a third-party model (linked in `cad/README.md`).

## Language

The code, logs, procedures and analysis outputs are in Spanish, the language of the thesis. Folder names and the README files are in English.

## License

The code is released under the MIT License (see `LICENSE`). The data, figures and drawings are released under the Creative Commons Attribution 4.0 International license (CC BY 4.0).
