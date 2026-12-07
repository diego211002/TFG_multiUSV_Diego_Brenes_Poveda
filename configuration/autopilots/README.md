# Autopilot parameters

ArduRover 4.7.2 parameter files of each Pixhawk 6X, as used in each test.

| File | Use |
|---|---|
| `usv1_seguridad_lago.param` | USV1 in the lake validation (1 Dec 2026) |
| `usv2_seguridad.param` | USV2 in the lake validation (1 Dec 2026) |
| `usv1_p4_20261203.param`, `usv2_p4_20261203.param` | Test 4 of Section 3.4.1 (3 Dec 2026), saved after restoring the temporary changes |
| `parametros_seguridad.md` | Description of the safety parameters and their values |

Deviations declared in the thesis (Sections 6.2.4 and 6.5):
- **Lake missions:** autopilot failsafes disabled to avoid interruptions by false alarms, including RC loss (`FS_THR_ENABLE = 0`), except low battery. Manual control from the RC transmitter was kept as the emergency recovery.
- **Arrival radius:** `WP_RADIUS = 1.5 m` on both autopilots, below the mission acceptance radius (2.5–4 m). Recommended: set it equal to the mission radius.
- **USV2 GCS failsafe:** `FS_GCS_ENABLE = 0`, because MAVROS is not identified as a ground station.
- **Test 4:** `EK3_GPS_CHECK = 0` on USV1 (GNSS accuracy between buildings) and `BATT_LOW_VOLT = 23.5 V` on USV2 (simulated low battery), both temporary and restored afterwards.
