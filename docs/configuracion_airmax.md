# Configuración de las radios airMAX — configuración de campo

> 24/11/2026. Sustituye a la configuración de banco (5210 MHz, 4 dBm). Copias de seguridad de airOS: `rocket_campo_5500.cfg`, `bullet_usv1_campo_5500.cfg`, `bullet_usv2_campo_5500.cfg` (**no subir al repositorio**: contienen la clave WPA2 y la contraseña de administración).

## Por qué se cambió
En la P1 de la 3.4.2 (M8, 19/11) el enlace se perdía hacia los 100 m. Las radios seguían en la configuración de banco: **Rocket a 4 dBm y Bullets a 4 dBm**, en **5210 MHz**. En España, la banda de 5150–5350 MHz está limitada a 200 mW de PIRE y a uso en interior; la de 5470–5725 MHz permite **1 W de PIRE en exterior**, con DFS.

## Configuración

| Ajuste | Rocket Prism 5AC (base) | Bullet AC USV1 | Bullet AC USV2 |
|---|---|---|---|
| Firmware | airOS 8.7.11 | airOS 8.5.7 | airOS 8.7.1 |
| Modo | Access Point, PtP **OFF** (PtMP: dos estaciones) | Station PtMP | Station PtMP |
| País | España | España | España |
| Frecuencia | **5500 MHz (DFS)**, 10 MHz | lista de búsqueda OFF (busca en todos) | lista de búsqueda OFF |
| Antena declarada | Custom, 2 dBi, cable 0 dB | UniFi Omni 4 dBi, cable 0 dB | UniFi Omni 4 dBi, cable 0 dB |
| Potencia | **28 dBm** (máximo del slider) → 30 dBm PIRE | **21 dBm** (máximo del equipo) → ~25 dBm PIRE | **21 dBm** → ~25 dBm PIRE |
| Ajuste de potencia automático (ATPC) | OFF | OFF | OFF |
| Distancia | automática (airMAX) | Auto Adjust ON | Auto Adjust ON |
| Calculate EIRP limit | ON | ON | ON |
| Sensitivity threshold | OFF | — | — |

La ganancia declarada debe ser la de la antena real: airOS solo limita la potencia según lo declarado. Con 21 dBm, los Bullets siguen dentro del límite legal mientras su antena tenga ≤ 9 dBi.

## Validación en banco 

| Medida | Antes (banco) | Después (campo) |
|---|---|---|
| Señal en el Rocket desde el Bullet USV1 | −45 dBm | −33 dBm (cadenas −34/−40) |
| Señal en el Bullet USV1 | −25 dBm | −28 dBm |
| Señal Bullet USV2 / Rocket | — | −34 dBm / −33 dBm (−42/−34) |
| Modulación | 8x (256QAM) | 8x (256QAM) en los dos |
| Capacidad | — | 33–37 Mbit/s |
| Ping Bullet 1 → Bullet 2 (dos saltos) | — | 50/50, 12,7 ms (9,5–18,8) |

Diferencia entre las cadenas del Rocket: cambia de signo según el Bullet → atribuida a la polarización (el Rocket recibe en dos polarizaciones; cada Bullet tiene una antena). Montar los Bullets en vertical.

## DFS: qué implica
- Al encender, el Rocket escucha **~60 s** antes de transmitir (en 5600–5650 MHz serían ~10 min: evitarlos). Esperar 1–2 min antes de comprobar la flota.
- Si detecta un radar, abandona el canal y no vuelve a él en 30 min; los Bullets lo siguen solos (lista de búsqueda en OFF). Durante el cambio **se corta la red local**: para el sistema es una «pérdida de la red local» (Tabla 4.14).
- Si en M8 el enlace se corta y vuelve ~1 min después sin cambiar la distancia, sospechar de DFS antes que de alcance: revisar el registro del Rocket (eventos de radar) y anotarlo como marca del medidor.

## Para llegar a 1000 m
- **Altura de las antenas**: sobre el agua, el alcance lo limita sobre todo la altura (zona de Fresnel y reflexión). Rocket en un mástil, lo más alto posible.
- En cada punto de M8, anotar la señal de los dos lados y la modulación (1x–8x): si cae rápido con la distancia, es altura; si no, configuración o antena.
- Si con mástil no se llega, la mejora siguiente es una antena de más ganancia en el Rocket (declarando su ganancia real).
