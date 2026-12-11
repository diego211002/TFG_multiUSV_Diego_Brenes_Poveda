#!/bin/bash
# Recibe en la base las muestras de la cámara del USV1 (una cada 20 s) mientras dura la misión.
# Se ejecuta en WSL con base_jazzy en marcha. Ctrl+C termina y copia las imágenes a WSL.
# Uso:  [DIR=~/pruebas_campo] bash ~/receptor_muestras.sh [nombre]
DIR=${DIR:-~/pruebas_banco}
NOMBRE="muestras_${1:-usv1}_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$DIR"
docker ps --format '{{.Names}}' | grep -qx base_jazzy || { echo "ERROR: base_jazzy no está en marcha."; exit 1; }
docker cp ~/receptor_muestras.py base_jazzy:/root/receptor_muestras.py >/dev/null
docker exec -it -e TZ="CET-1CEST,M3.5.0,M10.5.0/3" base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; \
  python3 -u /root/receptor_muestras.py --salida /tmp/$NOMBRE"
docker cp base_jazzy:/tmp/$NOMBRE "$DIR/" >/dev/null 2>&1 && echo "Guardado en $DIR/$NOMBRE"
