#!/bin/bash
# Prueba 1 (Seccion 3.4.1, M1): ciclos de arranque y respuesta a comandos, un vehiculo por ejecucion.
# Se ejecuta en WSL (fuera de los contenedores), con base_jazzy + MAVROS del USV2 y el
# agente del USV1 en marcha.
#
# Uso:  bash ~/prueba_m1_ciclos.sh <USV1|USV2> [ciclos] ["nota"]
# Ej.:  bash ~/prueba_m1_ciclos.sh USV1 1  "ENSAYO PREVIO (no cuenta)"
#       bash ~/prueba_m1_ciclos.sh USV1 25 "Banco interior, sin hélices, USB, Jetson Nano"
#       bash ~/prueba_m1_ciclos.sh USV2 25 "Banco interior, sin hélices, Ethernet + radio"
#
# Resultados en ~/pruebas_banco/m1_<vehiculo>_<fecha>_<hora>.{log,csv} y copia en Descargas.
set -e
VEH=$(echo "${1:-}" | tr '[:lower:]' '[:upper:]')
CICLOS=${2:-25}
NOTA=${3:-}
case "$VEH" in USV1|USV2) ;; *) echo "Uso: bash ~/prueba_m1_ciclos.sh <USV1|USV2> [ciclos] [\"nota\"]"; exit 1;; esac
SELLO=$(date +%Y%m%d_%H%M%S)
DIR=~/pruebas_banco
BASE="m1_${VEH,,}_${SELLO}"
mkdir -p "$DIR"

docker ps --format '{{.Names}}' | grep -qx base_jazzy || {
  echo "ERROR: base_jazzy no está en marcha. Abre 'jazzy' y lanza MAVROS antes."; exit 1; }
docker cp ~/prueba_m1_ciclos.py base_jazzy:/root/prueba_m1_ciclos.py >/dev/null

docker exec -it base_jazzy bash -c "
  source /opt/ros/jazzy/setup.bash
  source /root/ws_usv/install/setup.bash
  python3 -u /root/prueba_m1_ciclos.py --vehiculo $VEH --ciclos $CICLOS --salida /tmp/$BASE --nota \"$NOTA\"
" || true

if docker exec base_jazzy test -f /tmp/$BASE.log; then
  docker cp base_jazzy:/tmp/$BASE.log "$DIR/$BASE.log" >/dev/null
  docker cp base_jazzy:/tmp/$BASE.csv "$DIR/$BASE.csv" >/dev/null
  {
    echo
    echo "4. ENTORNO"
    echo "  Imagen base:  $(docker inspect --format '{{.Config.Image}} {{.Image}}' base_jazzy | cut -c1-40)"
    echo "  Ruta USV2:    $(ip route | grep '192.168.1.0/24')"
    echo "  WSL kernel:   $(uname -r)"
  } >> "$DIR/$BASE.log"
  cp "$DIR/$BASE.log" "$DIR/$BASE.csv" /mnt/c/Users/Diego/Downloads/ 2>/dev/null || true
  echo
  echo "Guardado: $DIR/$BASE.log y $DIR/$BASE.csv (copia en Descargas de Windows)"
else
  echo "No se completó ningún ciclo: no hay registro que guardar."
fi
