# Figures

Figures of the results chapter generated from the test data. Figures that belong to a single bench test are in its folder in `tests/`.

## ROS 2 graph (`ros_graph/`)

ROS 2 graph captured on 3 Dec 2026 with `software/base/grafo_ros.py` (`grafo_mision.json`, 71 nodes and 166 topics) and its simplified rendering (`software/analysis/ros_graph_render.py`, `ros_graph_panels.py`).

| File | Contents |
|---|---|
| `grafo_mision.json`, `grafo_ros2_mision.dot` | Captured graph and its DOT description |
| `grafo_ros2_mision.png` | Simplified full graph of the fleet during a mission (Section 6.1) |
| `grafo_a_lider.png`, `grafo_b_seguidor.png`, `grafo_c_percepcion.png`, `grafo_d_medida.png` | Detail panels: leader mission, follower coordination, perception, and measurement and logging |

## Lake missions (`lake_missions/`)

Planned versus actual trajectories and cross-track error of the lake missions (Section 6.4), made in Excel (CMU Serif) from the `analysis/` output of each mission in `tests/3.4.3_P1_P2_lake_validation_M4_M5_M6`.

| File | Contents |
|---|---|
| `grafica_trayectoria2.png`, `grafica_error_trayectoria2.png` | Trajectory 2: trajectories and cross-track error |
| `grafica_trayectoria_25puntos.png`, `grafica_error_25puntos.png` | 25 points: trajectories and cross-track error |
| `grafica_trayectoria_zigzag.png`, `grafica_error_zigzag_a.png`, `grafica_error_zigzag_b.png` | Zigzag: trajectories and cross-track error |
| `grafica_trayectoria_inicial.png` | Initial mission: trajectories (not included in the thesis) |
| `muestra_25puntos.jpg`, `muestra_zigzag.jpg` | Camera samples received by the base during the 25 points and Zigzag missions |
| `data/` | Excel workbooks with the data of each figure (`tray_*.xlsx`, `error_*.xlsx`) and the chart templates (`trayectoria_M4.crtx`, `error_M4.crtx`) |
