# Test 2 of 3.4.1: sensor performance (M2, M3, M9)

Bench test, 1 Dec 2026, 16:43–17:14, indoors without GNSS fix: 1860 windows of 1 s per autopilot sensor and a camera session of 1844 s with 3689 captures at 1280 × 720. Scripts: `software/base/medidor_sensores.py` (availability meter), `software/usv1/camara_usv1.py` (captures) and `software/analysis/analiza_p2.py` (analysis).

| File | Contents |
|---|---|
| `sensores_20261201_164259.csv` | Availability meter, one row per second, vehicle and sensor (messages received and validity) |
| `sensores_20261201_164259.log` | Meter summary per sensor |
| `disponibilidad_por_minuto.csv` | Availability per minute of each sensor (battery and IMU of each USV), source of the figure |
| `p2_disponibilidad_por_minuto.png` | Figure of availability per minute (Section 6.2.2) |
| `camera/sesion_20261201_164352/` | Camera session: `capturas.csv` (validity and acquisition latency of each capture, M2, M3 and M9) and `resumen.json`. The images and the video are on Google Drive (see the main README) |

Results (Section 6.2.2, Table 6.3): M2 94.0 % (fleet), M3 3689/3689 captures ≤ 500 ms, M9 2.00 Hz.

The meter log reports 74.7 % because it includes the GNSS receivers, which have no fix indoors. As defined for this bench test, M2 in the thesis excludes GNSS and includes the camera; it is computed with `analiza_p2.py` from the meter CSV and `capturas.csv`.
