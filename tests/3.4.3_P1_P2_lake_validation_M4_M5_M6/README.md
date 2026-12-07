# Lake validation missions (M4, M5, M6)

Las Graveras lake (La Rinconada, Seville), 1 Dec 2026. Base station on the floating dock at 37.4759549 N, 5.9368165 W. Mission routes are in `missions/lake_20261201`.

| Folder | Mission in the report | Duration | Incident |
|---|---|---|---|
| `01_initial_105908` | Inicial | 3.3 min | USV1 contact with the floating platform on the way back to the waiting point |
| `02_long_attempt1_111113`, `02_long_attempt2_111425`, `02_long_attempt3_111802` | Larga (3 intentos) | 0.8 min | Cancelled before the first point: route crossed obstacles. Excluded from M6 (revised criterion) |
| `03_extended_112220` | Ampliada | 2.9 min | Stopped because of the risk of snagging on the shore vegetation |
| `04_25_points_112903` | 25 puntos | 3.5 min | None |
| `05_trajectory2_114648` | Trayectoria 2 | 3.5 min | USV1 contact with the dock (badly placed point); emergency stop |
| `06_zigzag_120738` | Zigzag | 11.1 min | None |
| `07_spiral_123256` | Espiral | 3.3 min | Stopped by the operator as USV1 returned to its final point |

## Files in each mission folder

| File | Contents |
|---|---|
| `mision.yaml` | Executed mission (waypoints, waiting point, USV2 arrival point, acceptance radius) |
| `telemetria.csv` | 1 Hz telemetry of both USVs (`registro_flota.py`) |
| `m5.csv` | Coordination latency samples (M5) |
| `coordinador.log` | Coordinator log, including the final `RESUMEN M6` |
| `bag/` | rosbag2 recording (MCAP) |
| `analysis/` | Output of `analiza_mision.py` v3: `error_transversal.csv` (M4 samples used in the report), `metricas.csv`, `resumen_analisis.txt`, figures and `analysis_console.txt` |

Totals (Tables 6.8 and 6.9):
- **M4:** USV1 1253/1357 (92.3 %); USV2 957/1085 (88.2 %).
- **M5:** 1773/1773 per vehicle.
- **M6** (revised criterion, long-mission attempts excluded): 137/148 (92.6 %).
