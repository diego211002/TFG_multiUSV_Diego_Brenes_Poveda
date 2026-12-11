# Procedures

Operating documents written during the integration and field tests. They are in Spanish and are kept as they were used; the dates in their headers show the version.

| File | Contents |
|---|---|
| `arranque_flota.md` | Fleet start-up and operation, version 4 (30 Nov 2026) used in the lake validation: network, automatic start of USV1, MAVROS of USV2, arming, mission preparation from Mission Planner routes, recording of each test, emergency stops and troubleshooting |
| `checklist_campo.md` | Field checklist, version 4 (23 Nov 2026): material, start-up, recording and procedure of each test of Section 3.4. Its status table reflects that date |
| `parametros_seguridad.md` | Safety parameters of ArduRover 4.7.2 and RFD900x set-up (20 Nov 2026) for the recovery mechanisms (M10) |
| `configuracion_airmax.md` | Field configuration of the airMAX radios (24 Nov 2026) and the reasons for the change from the bench configuration |

The `.param` and `.cfg` files mentioned in these documents are not included: the parameters actually loaded in each test are in `configuration/autopilots/`, and the airOS backups contain credentials.
