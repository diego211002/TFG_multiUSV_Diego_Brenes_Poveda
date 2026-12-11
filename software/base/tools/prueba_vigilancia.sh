#!/bin/bash
# Prueba de banco de la vigilancia del enlace del USV1 (M10). Se ejecuta en WSL con base_jazzy en marcha
# (SIN el coordinador) y, en la Jetson, el supervisor del agente y mision_usv1 v3.
# Uso:  bash ~/prueba_vigilancia.sh ["nota"] [--corte 40] [--sin-guided]
DIR=${DIR:-~/pruebas_banco}
NOTA=${1:-}
[ $# -gt 0 ] && shift
BASE="vigilancia_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$DIR"
docker ps --format '{{.Names}}' | grep -qx base_jazzy || { echo "ERROR: base_jazzy no está en marcha."; exit 1; }
docker cp ~/prueba_vigilancia.py base_jazzy:/root/prueba_vigilancia.py >/dev/null
docker exec -it -e TZ="CET-1CEST,M3.5.0,M10.5.0/3" base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; \
  source /root/ws_usv/install/setup.bash; python3 -u /root/prueba_vigilancia.py --salida /tmp/$BASE --nota \"$NOTA\" $*"
docker cp base_jazzy:/tmp/$BASE.log "$DIR/" >/dev/null 2>&1 && cp "$DIR/$BASE.log" /mnt/c/Users/Diego/Downloads/ 2>/dev/null \
  && echo "Guardado en $DIR/$BASE.log (copia en Descargas)"
