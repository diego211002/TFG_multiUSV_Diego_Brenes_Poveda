# Test 1 of 3.4.1: start-up cycle and command response (M1)

Bench test, 18 Nov 2026, indoors, no propellers, 25 cycles per vehicle. Each cycle restarts the autopilot (USV1: USB of Pixhawk 1 disconnected and reconnected on the Jetson; USV2: Pixhawk 2 powered off and on) and checks that a mode change to HOLD is accepted within 120 s. Scripts: `software/base/prueba_m1_ciclos.py` and `prueba_m1_ciclos.sh`.

| File | Contents |
|---|---|
| `m1_usv1_20261118_130146.log` | Official run of USV1: result of each cycle, summary and environment |
| `m1_usv2_20261118_193528.log` | Official run of USV2 |
| `control_cli_20261118_124512.log` | Control test on USV1 with the standard ROS 2 tools only (`ros2 service call`, `software/base/prueba_control_cli.sh`), to check that the measuring node does not influence the result |
| `M1_Excel.xlsx` | Time to the first accepted command in each cycle, both vehicles |
| `m1_tiempos.png` | Figure of the time to the first accepted command in each cycle (Section 6.2.1) |

Result (Section 6.2.1, Table 6.2): 47/50 cycles (94.0 %); USV1 22/25, USV2 25/25.

The USV1 log reports 18 strict successes: in 4 further cycles the service answered only after the client was recreated, between 34 and 93 s, within the 120 s limit. These 4 cycles are counted as successes in the thesis (22/25, 88.0 %), as noted at the end of the log.
