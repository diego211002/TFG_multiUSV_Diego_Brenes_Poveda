# Lake validation missions (M4, M5, M6)

Las Graveras lake (La Rinconada, Seville), 1 Dec 2026. Base station on the floating dock at 37.4759549 N, 5.9368165 W. Mission routes are in `missions/` (same mission names: `01_initial`, `05_trajectory2`, etc.).

| Folder | Mission in the report | Start | Duration | Incident |
|---|---|---|---|---|
| `01_initial` | Inicial | 10:59 | 3.3 min | USV1 contact with the floating platform on the way back to the waiting point |
| `02_long_attempt1`, `02_long_attempt2`, `02_long_attempt3` | Larga (3 intentos) | 11:11, 11:14, 11:18 | 0.8 min | Cancelled before the first point: route crossed obstacles. Excluded from M6 (revised criterion) |
| `03_extended` | Ampliada | 11:22 | 2.9 min | Stopped because of the risk of snagging on the shore vegetation |
| `04_25_points` | 25 puntos | 11:29 | 3.5 min | None |
| `05_trajectory2` | Trayectoria 2 | 11:46 | 3.5 min | USV1 contact with the dock (badly placed point); emergency stop |
| `06_zigzag` | Zigzag | 12:07 | 11.1 min | None |
| `07_spiral` | Espiral | 12:32 | 3.3 min | Stopped by the operator as USV1 returned to its final point |

## Files in each mission folder

| File | Contents |
|---|---|
| `mision.yaml` | Executed mission (waypoints, waiting point, USV2 arrival point, acceptance radius) |
| `telemetria.csv` | 1 Hz telemetry of both USVs (`registro_flota.py`) |
| `m5.csv` | Coordination latency samples (M5) |
| `coordinador.log` | Coordinator log, including the final `RESUMEN M6` |
| `bag/` | rosbag2 recording (MCAP) |
| `camera/sesion_*/` | USV1 camera session of the mission: `capturas.csv` and `resumen.json` (images and video on Google Drive) |
| `autopilot/` | DataFlash logs (`.bin`) of both autopilots, ArduRover 4.7.2 (not available for the three long-mission attempts) |
| `analysis/` | Output of `analiza_mision.py` v3: `error_transversal.csv` (M4 samples used in the report), `metricas.csv`, `resumen_analisis.txt`, figures and `analysis_console.txt` |

## Autopilot logs

The `.bin` files keep the names given when they were downloaded; their GNSS time identifies the mission:

| Mission | Files | GNSS time (local) |
|---|---|---|
| `01_initial` | `EXP_1_USV1.bin`, `EXP_1_USV2.bin` | 10:59–11:02 |
| `03_extended` | `EXP_2_USV1.bin`, `EXP_2_USV2.bin`; `EXP_2_*_recuperacion.bin` (recovery from the shore in Manual and Auto) | 11:22–11:29 |
| `04_25_points` | `EXP_3_USV1.bin`, `EXP_3_USV2.bin` | 11:29–11:33 |
| `05_trajectory2` | `EXP_4_USV1.bin`, `EXP_4_USV2.bin` | 11:47–11:50 |
| `06_zigzag` | `EXP_5_USV1.bin`, `EXP_5_USV2.bin` | 12:07–12:19 |
| `07_spiral` | `EXP_6_USV1.bin`, `EXP_6_USV2.bin` | 12:33–12:36 |

The missions run in Guided mode, so the logs do not contain the planned route (see `missions/`).

## Onboard computer logs

`jetson/` holds the logs of the USV1 Jetson for the whole day: `mision_usv1`, DDS agent, camera, D455 driver, vehicle diagnostics and `servicios_usv1.log`.

Totals (Tables 6.9 and 6.11; missions in Table 6.8):
- **M4:** USV1 1253/1357 (92.3 %); USV2 957/1085 (88.2 %).
- **M5:** 1773/1773 per vehicle.
- **M6** (revised criterion, long-mission attempts excluded): 137/148 (92.6 %).
