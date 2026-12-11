#!/bin/bash
# P2 de la 3.4.1 (M2): disponibilidad de los sensores del autopiloto de los dos USV, desde la base.
# Se ejecuta en WSL con base_jazzy, el agente del USV1 y MAVROS del USV2 en marcha. Ctrl+C termina antes.
# Uso:  [DIR=~/pruebas_campo] bash ~/medir_sensores.sh [duracion_s] ["nota"] [opciones]
#   opciones: --sin-usv1  --sin-usv2  --top-usv1-bateria <tópico> ...
DUR=${1:-1800}
NOTA=${2:-}
[ $# -gt 0 ] && shift; [ $# -gt 0 ] && shift
DIR=${DIR:-~/pruebas_banco}
BASE="sensores_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$DIR"
docker ps --format '{{.Names}}' | grep -qx base_jazzy || { echo "ERROR: base_jazzy no está en marcha."; exit 1; }
docker cp ~/medidor_sensores.py base_jazzy:/root/medidor_sensores.py >/dev/null
docker exec -it -e TZ="CET-1CEST,M3.5.0,M10.5.0/3" base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; \
  python3 -u /root/medidor_sensores.py --duracion $DUR --salida /tmp/$BASE --nota \"$NOTA\" $*" 2>&1 | tee "$DIR/${BASE}_consola.txt"
docker cp base_jazzy:/tmp/$BASE.log "$DIR/" >/dev/null 2>&1 && docker cp base_jazzy:/tmp/$BASE.csv "$DIR/" >/dev/null 2>&1 \
  && echo "Guardado en $DIR/$BASE.log y .csv"
