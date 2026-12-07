# Cooperative multi-USV system for autonomous water sampling

Supporting material for the undergraduate thesis (*Trabajo Final de Grado*) **"Diseño de un sistema multi-USV cooperativo para el muestreo autónomo de calidad del agua"**, by **Diego Brenes Poveda**. The thesis is from the Licenciatura en Ingeniería Mecatrónica, Instituto Tecnológico de Costa Rica (TEC). The work was carried out at the MACS research group (TEP-995), Universidad de Sevilla, within the HAERA project.

The repository contains the software, configuration files, missions, test records and figures behind the results of the thesis. Each folder maps to a section of the report (see the table below), so every metric in Chapter 6 can be traced back to the data and code that produced it.

## System overview

- **Fleet:** two unmanned surface vehicles (USV1, leader; USV2, follower) based on the group's catamaran platform, each with a Pixhawk 6X running **ArduRover 4.7.2**.
- **USV1:** NVIDIA Jetson (ROS 2 Jazzy in Docker) connected to its autopilot through **Micro XRCE-DDS** (`/ap/*` interfaces), and an Intel RealSense D455 camera.
- **USV2:** no onboard computer. It is controlled from the base station through **MAVROS** over MAVLink/UDP.
- **Base station:** laptop with ROS 2 Jazzy in Docker (WSL), running the fleet coordinator, the measurement tools and the data logging.
- **Links:** Ubiquiti airMAX 5 GHz local network (Rocket Prism 5AC at the base, Bullet AC on each USV) as the main channel, and an RFD900x 868 MHz telemetry link to a backup station (Mission Planner).

## Repository structure

| Folder | Contents | Report section |
|---|---|---|
| `software/base` | Fleet coordinator, fleet logger, measurement tools (M2, M5, M8), sample receiver, live viewer, mission launcher and ROS 2 graph capture | 4.4, 4.5, 6.1 |
| `software/usv1` | Jetson nodes (mission, camera, echo and data watchdog) and Micro XRCE-DDS agent supervisor | 4.4, 4.6 |
| `software/docker` | ROS 2 Jazzy image shared by the base station and the Jetson, and custom interfaces | 4.4.1 |
| `software/analysis` | Mission analyser (M4, M5, M6) and figure scripts | 6.1, 6.4 |
| `configuration` | Autopilot parameters used in each test and field configuration of the radios | 4.2, 4.6, 6.5 |
| `missions` | Lake validation missions: executed mission files, original Mission Planner routes and review files | 6.4 |
| `tests` | Records and analysis results of each test, organised as in Section 3.4 | 6.2, 6.3, 6.4 |
| `figures` | Trajectories and cross-track error of all lake missions (including those not shown in the report) and the measured ROS 2 graph | 6.1.1, 6.4 |
| `cad` | Model, drawings and print files of the protective cover | 4.7.2, Appendix C |
| `docs` | Fleet start-up procedure and test checklists | 3.4, 6.1 |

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

All the records from which the Chapter 6 metrics are computed are included:
- 1 Hz telemetry;
- M5 latencies;
- camera capture logs;
- coordinator and Jetson logs;
- the rosbag2 recordings of the lake missions (MCAP);
- the analysis outputs.

The full camera videos are not included because of their size; a selection of images is provided instead. The backup files of the radio configuration are not included either, because they contain credentials; their field parameters are documented in `configuration/radios`.

## Language

The code, logs and analysis outputs are in Spanish, the language of the thesis. Folder names and the README files are in English.

## License

The code is released under the MIT License (see `LICENSE`). The data, figures and drawings are released under the Creative Commons Attribution 4.0 International license (CC BY 4.0).
