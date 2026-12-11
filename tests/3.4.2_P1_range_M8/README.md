# Test 1 of 3.4.2: communication range (M8)

On foot, 25 Nov 2026, field radio configuration (`configuration/README.md`). The Rocket of the base station stays fixed while an operator walks away with the autopilot, the Bullet AC and its battery. The range meter (`software/base/medidor_alcance.py`) sends one request per second through the link, logs the round-trip time and considers the link lost after 5 s without reply. As the autopilot has no position in these conditions, the distance is entered as marks read on Google Maps satellite imagery.

| Files | Run |
|---|---|
| `m8_rec1_20261125_173323`, `m8_rec1_20261125_174127`, `m8_rec1_20261125_174421` (`.log` and `.csv`) | USV2: outward walk up to 360 m and return to about 195 m |
| `m8_rec1_20261125_180359`, `m8_rec1_20261125_180413` (`.log` and `.csv`) | USV1: segment from 120 m to 40 m |
| `m8_airos_exito.png`, `m8_airos_fallo.png` | airOS interface of the Rocket with the link in good condition and close to its loss |

The `.log` header of all five runs reads "vehículo: USV2", which is the default value of the meter; the two 18:04 runs correspond to USV1. The `.csv` files contain one row per second with the reply status, the round-trip time and the distance marks. In the analysis, four anomalous round-trip times (about 1.8 × 10¹³ ms, caused by clock jumps of the base computer) are excluded.

Results (Section 6.3.1, Table 6.7): USV1 ≥ 120 m with no losses; USV2 stable up to 322 m, first sustained loss at 341 m.
