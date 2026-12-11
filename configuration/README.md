# Configuration

Configuration of the fleet as used in the bench and field tests described in the thesis.

## Autopilots (`autopilots/`)

Full parameter snapshots of each Pixhawk 6X (ArduRover 4.7.2), exported with Mission Planner.

| File | Vehicle | Configuration |
|---|---|---|
| `usv1_pixhawk.param` | USV1 | Lake validation missions (1 Dec 2026) |
| `usv2_pixhawk.param` | USV2 | Lake validation missions (1 Dec 2026) |
| `usv1_p4_20261203.param` | USV1 | Test 4 of Section 3.4.1, fault recovery (3 Dec 2026) |
| `usv2_p4_20261203.param` | USV2 | Test 4 of Section 3.4.1, fault recovery (3 Dec 2026) |

The lake snapshots were saved on 3 Dec 2026, before Test 4. Their configuration parameters match those recorded in the autopilot logs of the lake missions; only sensor calibrations, usage counters and telemetry stream rates differ.

Notes:
- **Lake missions:** the autopilot failsafes, including RC loss and low battery, were disabled to avoid interruptions by false alarms. Manual control from the RC transmitter was kept as the emergency recovery.
- **Arrival radius:** `WP_RADIUS` is below the acceptance radius used by the mission node and the coordinator (2.5–4 m). Setting it equal to the mission radius is recommended.
- **USV2 GCS failsafe:** `FS_GCS_ENABLE = 0`, because MAVROS is not identified as a ground station.
- **Test 4:** `EK3_GPS_CHECK = 0` on USV1 (GNSS accuracy between buildings) and `BATT_LOW_VOLT = 23.5 V` on USV2 (simulated low battery) were temporary. The snapshots were saved after restoring them.

## airMAX radios

Configuration used from 24 Nov 2026 onwards. The airOS backup files are **not** included because they contain the WPA2 key and the administrator password.

| Setting | Rocket Prism 5AC (base) | Bullet AC (USV1) | Bullet AC (USV2) |
|---|---|---|---|
| Firmware | airOS 8.7.11 | airOS 8.5.7 | airOS 8.7.1 |
| Mode | Access Point, PtMP (two stations) | Station PtMP | Station PtMP |
| Country | Spain | Spain | Spain |
| Frequency | 5500 MHz (DFS), 10 MHz channel | Scan list off | Scan list off |
| Declared antenna | 2 dBi, 0 dB cable | 4 dBi omni, 0 dB cable | 4 dBi omni, 0 dB cable |
| Output power | 28 dBm (≈ 30 dBm EIRP) | 21 dBm (≈ 25 dBm EIRP) | 21 dBm (≈ 25 dBm EIRP) |
| ATPC | Off | Off | Off |
| Calculate EIRP limit | On | On | On |

The 5470–5725 MHz band allows 1 W EIRP outdoors in Spain (CNAF UN-128), with DFS. When it starts up, the Rocket listens for about 60 s before transmitting.

IP addresses of the fleet network: base 192.168.1.10, USV1 Jetson 192.168.1.20, USV2 autopilot 192.168.1.30.
