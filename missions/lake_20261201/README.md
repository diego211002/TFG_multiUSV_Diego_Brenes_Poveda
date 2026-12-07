# Rutas de las misiones de validación — lago, 1 de diciembre de 2026

Lago del Parque de Ocio Las Graveras (La Rinconada, Sevilla). Estación base en el muelle: 37.4759549, −5.9368165.

Cada carpeta contiene la ruta de una misión en dos o tres formatos:

- `*.yaml`: fichero exacto con el que se lanzó la misión (copia guardada por `lanza_mision.sh` en la carpeta de la misión). Es la ruta de referencia del análisis.
- `*.kml` (sin sufijo): ruta original dibujada en Mission Planner, cuando se conserva.
- `*_revision.kml`: KML de revisión generado por `prepara_misiones.py` a partir de la ruta original (puntos de muestreo, punto final H y llegada del USV2).

| Carpeta | Misión (Capítulo 6) | Hora de inicio | Puntos por USV | Radio de aceptación | Puntos de retraso del USV2 | Resultado |
|---|---|---|---|---|---|---|
| `01_inicial` | Inicial | 10:59 | 6 | 4 m | 1 | Completada |
| `02a_larga_intentos_1_y_2` | Larga, intentos 1 y 2 (6 puntos × 8 vueltas) | 11:11 y 11:14 | 48 | 4 m | 1 | Cancelada antes del primer punto (muelle) |
| `02b_larga_intento_3` | Larga, intento 3 (rectángulo desplazado al oeste, 8 vueltas) | 11:18 | 48 | 4 m | 1 | Cancelada antes del primer punto |
| `03_ampliada` | Ampliada | 11:22 | 6 | 4 m | 1 | Detenida (vegetación de la orilla) |
| `04_25_puntos` | 25 puntos | 11:29 | 25 | 2,5 m | 4 | Completada |
| `05_trayectoria2` | Trayectoria 2 | 11:46 | 7 | 4 m | 1 | Parada de emergencia ante el muelle |
| `06_zigzag` | Zigzag | 12:07 | 22 | 3 m | 3 | Completada |
| `07_espiral` | Espiral | 12:32 | 8 | 3 m | 2 | Detenida por el operador al volver a H |

Notas:
- Los intentos 1 y 2 de la misión larga se generaron con `mision_lago.py` a partir de `mision_lago_m1.kml`; el resto, con `prepara_misiones.py`.
- Las rutas originales de Mission Planner de las misiones inicial, ampliada y larga (intento 3) no se conservan; se incluye su KML de revisión.
- Las misiones se ejecutan en modo Guided, por lo que los registros del autopiloto (`.bin`) no contienen la ruta planificada: la referencia es el `.yaml`.
