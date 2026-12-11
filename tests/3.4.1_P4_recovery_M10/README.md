# Test 4 of 3.4.1: recovery mechanisms (M10)

Outdoors on campus, both vehicles armed on land without propellers, coordinated mission in progress (`mision.yaml`, 4 waypoints). There was no RFD900x on the day, so mechanism 1 was not evaluated. Each folder was created by `lanza_mision.sh` and contains the bag, the 1 Hz telemetry, the M5 log, the coordinator log and the summary.

Temporary conditions (restored afterwards): `EK3_GPS_CHECK = 0` on USV1, and `BATT_LOW_VOLT = 23.5 V` on USV2 for the low-battery case.

## Additional records

| Path | Contents |
|---|---|
| `<case>/camera/` | Camera session of USV1 during the case (`capturas.csv` and `resumen.json`; images and video on Google Drive). Only the valid cases are included; the camera records only while a mission is running |
| `jetson/` | Logs of the USV1 onboard computer for the whole day: `mision_usv1`, DDS agent, camera, D455 driver and `servicios_usv1.log` (Jetson responses in Table 6.5) |
| `base_logs/` | Base station logs of the day: vehicle diagnostics (`diagnostico_usv1/usv2_*.log`) and MAVROS start-up of USV2 (`mavros_usv2_*.log`). `mavros_usv2_20261203_161844.log.gz` is compressed (192 MB uncompressed): almost all its lines repeat `sendto: Network is unreachable`, logged while the WSL route to the fleet network was lost (run `p4_manual_165605`) |

The autopilot parameters saved after the test are in `configuration/autopilots/` (`usv1_p4_20261203.param`, `usv2_p4_20261203.param`).

## Valid cases (Table 6.5)

| Case | Folder | Response |
|---|---|---|
| Manual takeover of USV1 | `p4_manual3_170743` | `mision_usv1` detects MANUAL in 0.08 s; USV2 to HOLD at 0.1 s |
| Manual takeover of USV2 | `p4_manual4_170837` | Coordinator detects it at 6.2 s (6 s persistence); USV1 to HOLD at 6.3 s |
| USV1 onboard computer failure | `p4_jetson_170956` | Loss of the mission server detected at ~5.5 s; USV2 to HOLD |
| Local network loss | `p4_red_171800` | Jetson: USV1 HOLD at 5.2 s, RTL at 30.1 s; base detects it at 5.1 s |
| USV1 positioning degradation (4 repetitions) | `p4_gps_172519`, `p4_gps3_174141`, `p4_gps3_174225`, `p4_gps3_174523` | Autopilot HOLD in 3 of 4 (EKF failsafe); `mision_usv1` HOLD in 1 of 4; USV2 HOLD 0.1–0.3 s later |
| USV2 low battery | `p4_bateria_174844` | USV2 RTL; coordinator detects it at 6.2 s; USV1 to HOLD at 6.3 s |

## Discarded runs (incidents, not test cases)

| Folder | Reason |
|---|---|
| `p4_manual_162554`, `p4_manual_162659`, `p4_manual_163024` | GUIDED rejected on armed USV1: EKF without absolute position (fixed with `EK3_GPS_CHECK = 0`) |
| `p4_manual_165605` | USV2 not ready: WSL route to the fleet network lost |
| `p4_gps2_173137`, `p4_gps2_173342` | USV1 arming rejected: GPS safety switch pressed |
| `p4_gps3_174433` | Stopped by the operator after 0.5 s |
| `p4_bateria_174810` | Mission rejected: no recent `/ap/navsat` data after the GPS case |
| `p4_manual_170029`, `p4_manual_170442`, `p4_manual2_170545` | Complementary runs (switch moved to AUTO instead of MANUAL) |
