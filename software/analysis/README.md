# Analysis and figure scripts

| File | Description |
|---|---|
| `analiza_mision.py` | Mission analyser (v3) used for Table 6.8 and Section 6.4. It computes M4 (cross-track error at 1 Hz with respect to the active leg, Guided only; follower waits excluded), M4 without turn zones, M5 and M6 (coordinator `RESUMEN M6`, checked against the bag), with Wilson intervals and exact binomial tests |
| `plot_cross_track_error.py` | Cross-track error figures (CMU Serif, report width) |
| `plot_mission_trajectory.py` | Planned versus actual trajectory and cross-track error of one mission |
| `ros_graph_render.py`, `ros_graph_panels.py` | Simplified ROS 2 graph (Figure 6.3) and its four detail panels (Figures 6.4 to 6.7) from `grafo_mision.json` |

Example:

```bash
python3 analiza_mision.py --dir ../../tests/3.4.3_P1_P2_lake_validation_M4_M5_M6/06_zigzag_120738
python3 plot_cross_track_error.py <mission>/analysis/error_transversal.csv error_zigzag 5 4.6 2
```
