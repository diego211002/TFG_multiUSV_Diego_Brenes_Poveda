#!/bin/bash
# Medicion de M8 (un recorrido) desde la base. Se ejecuta en WSL con base_jazzy en marcha y, para el
# USV1, el eco lanzado en la Jetson; para el USV2, MAVROS conectado. Ctrl+C termina el recorrido.
# Uso:  bash ~/medir_alcance.sh <recorrido> ["nota"] [opciones del medidor]
#   opciones: --vehiculo USV2  --duracion 900  --umbral 5  --base-lat <lat> --base-lon <lon>
# Ej.:  DIR=~/pruebas_campo bash ~/medir_alcance.sh 1 "Lago X, viento flojo"
REC=${1:?Uso: bash ~/medir_alcance.sh <recorrido> [\"nota\"] [opciones]}
NOTA=${2:-}
shift; [ $# -gt 0 ] && shift
DIR=${DIR:-~/pruebas_banco}
BASE="m8_rec${REC}_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$DIR"
docker ps --format '{{.Names}}' | grep -qx base_jazzy || { echo "ERROR: base_jazzy no está en marcha."; exit 1; }
docker cp ~/medidor_alcance.py base_jazzy:/root/medidor_alcance.py >/dev/null
docker exec -it -e TZ="CET-1CEST,M3.5.0,M10.5.0/3" base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; \
  python3 -u /root/medidor_alcance.py --salida /tmp/$BASE --nota \"Recorrido $REC. $NOTA\" $*" 2>&1 | tee "$DIR/${BASE}_consola.txt"
docker cp base_jazzy:/tmp/$BASE.log "$DIR/" >/dev/null 2>&1 && docker cp base_jazzy:/tmp/$BASE.csv "$DIR/" >/dev/null 2>&1 \
  && cp "$DIR/$BASE.log" "$DIR/$BASE.csv" /mnt/c/Users/Diego/Downloads/ 2>/dev/null \
  && echo "Guardado en $DIR/$BASE.log y .csv (copia en Descargas)"
