#!/bin/bash
# Medicion de M5 desde la base. Se ejecuta en WSL, con base_jazzy (y MAVROS del USV2) en marcha y el
# nodo de eco lanzado en la Jetson. Ctrl+C termina antes y guarda lo medido.
# Uso:  bash ~/medir_m5.sh [duracion_s] ["nota"] [--sin-usv1|--sin-usv2]
# Ej.:  bash ~/medir_m5.sh 120 "Banco interior, prueba del medidor"
DUR=${1:-120}
NOTA=${2:-}
EXTRA=${3:-}
SELLO=$(date +%Y%m%d_%H%M%S)
DIR=${DIR:-~/pruebas_banco}   # en campo: DIR=~/pruebas_campo bash ~/medir_m5.sh ...
BASE="m5_${SELLO}"
mkdir -p "$DIR"
docker ps --format '{{.Names}}' | grep -qx base_jazzy || { echo "ERROR: base_jazzy no está en marcha."; exit 1; }
docker cp ~/medidor_m5.py base_jazzy:/root/medidor_m5.py >/dev/null
docker exec -it -e TZ="CET-1CEST,M3.5.0,M10.5.0/3" base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; \
  python3 -u /root/medidor_m5.py --duracion $DUR --salida /tmp/$BASE --nota \"$NOTA\" $EXTRA" 2>&1 | tee "$DIR/${BASE}_consola.txt"
docker cp base_jazzy:/tmp/$BASE.log "$DIR/" >/dev/null 2>&1 && docker cp base_jazzy:/tmp/$BASE.csv "$DIR/" >/dev/null 2>&1 \
  && cp "$DIR/$BASE.log" "$DIR/$BASE.csv" /mnt/c/Users/Diego/Downloads/ 2>/dev/null \
  && echo "Guardado en $DIR/$BASE.log y .csv (copia en Descargas)"
