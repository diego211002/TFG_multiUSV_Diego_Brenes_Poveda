#!/bin/bash
# Diagnóstico de UN vehículo desde la base: datos, parámetros clave, cambio de modo (sin armar) y PreArm.
# Se ejecuta en WSL con base_jazzy en marcha (y, para el USV2, con mavros_usv2.sh lanzado).
# Uso:  bash ~/diagnostico_usv.sh 1        (USV1)
#       bash ~/diagnostico_usv.sh 2        (USV2)
#       bash ~/diagnostico_usv.sh 1 --sin-comandos   (solo mirar, sin cambiar de modo)
USV=${1:-}
[ "$USV" = 1 ] || [ "$USV" = 2 ] || { echo "Uso: bash ~/diagnostico_usv.sh 1|2 [--sin-comandos]"; exit 1; }
shift
DIR=${DIR:-~/pruebas_banco}
BASE="diagnostico_usv${USV}_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$DIR"
docker ps --format '{{.Names}}' | grep -qx base_jazzy || { echo "ERROR: base_jazzy no está en marcha."; exit 1; }
docker cp ~/diagnostico_usv.py base_jazzy:/root/diagnostico_usv.py >/dev/null
docker exec -it -e TZ="CET-1CEST,M3.5.0,M10.5.0/3" base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; \
  source /root/ws_usv/install/setup.bash 2>/dev/null; \
  python3 -u /root/diagnostico_usv.py --usv $USV --salida /tmp/$BASE $*"
docker cp base_jazzy:/tmp/$BASE.log "$DIR/" >/dev/null 2>&1 && echo "Guardado en $DIR/$BASE.log"
