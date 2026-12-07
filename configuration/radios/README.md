# airMAX radios: field configuration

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
