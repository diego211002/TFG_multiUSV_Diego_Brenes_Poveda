# Analysis and figure scripts

| File | Description |
|---|---|
| `analiza_p2.py` | Analysis of Test 2 of Section 3.4.1 (sensors in continuous operation): M2, M3 and M9 from the base sensor log and the camera `capturas.csv` |
| `analiza_mision.py` | Mission analyser (v3) used for Tables 6.9 and 6.11 (Section 6.4). It computes M4 (cross-track error at 1 Hz with respect to the active leg, Guided only; follower waits excluded), M4 without turn zones, M5 and M6 (coordinator `RESUMEN M6`, checked against the bag), with Wilson intervals and exact binomial tests |
| `plot_cross_track_error.py` | Cross-track error figure of one mission from `error_transversal.csv` (CMU Serif, report width) |
| `plot_mission_trajectory.py` | Planned versus actual trajectory and cross-track error of one mission |
| `ros_graph_render.py`, `ros_graph_panels.py` | Simplified ROS 2 graph and its four detail panels (Section 6.1) from `grafo_mision.json`; the panels are generated from `figures/ros_graph/grafo_ros2_mision.dot` |

The trajectory and cross-track error figures of the thesis were finally made in Excel from the same data (`figures/lake_missions`); the two plotting scripts remain as tools to reproduce them.

Example:

```bash
python3 analiza_mision.py --dir ../../tests/3.4.3_P1_P2_lake_validation_M4_M5_M6/06_zigzag
python3 plot_cross_track_error.py <mission>/analysis/error_transversal.csv error_zigzag 5 4.6 2
```
