#!/bin/bash
# Grabacion con rosbag2 en la base (dentro de base_jazzy) y copia a WSL al terminar.
# base_jazzy se lanza con --rm y sin carpeta compartida: la grabacion se hace en /root/bags y al
# terminar se copia a ~/pruebas_banco/bags/<nombre>. Para parar antes de tiempo: Ctrl+C.
# Uso:  bash ~/grabar_bag.sh <nombre> [segundos]        (sin segundos: hasta Ctrl+C)
# Ej.:  bash ~/grabar_bag.sh prueba_bag 30

NOMBRE=${1:?Uso: bash ~/grabar_bag.sh <nombre> [segundos]}
DUR=${2:-0}
SELLO=$(date +%Y%m%d_%H%M%S)
BAG="${NOMBRE}_${SELLO}"
DEST=${DEST:-~/pruebas_banco/bags}   # en campo: DEST=~/pruebas_campo/bags bash ~/grabar_bag.sh ...
mkdir -p "$DEST"

TOPICOS="/ap/status /ap/geopose/filtered /ap/navsat /ap/goal_lla /ap/cmd_gps_pose /ap/twist/filtered \
/usv2/mavros/state /usv2/mavros/global_position/global /usv2/mavros/setpoint_position/global \
/usv2/mavros/timesync_status \
/usv1/mision/_action/feedback /usv1/mision/_action/status \
/usv1/camara/muestra /usv1/camara/estado /coordinador/estado /coordinador/presencia"

docker ps --format '{{.Names}}' | grep -qx base_jazzy || { echo "ERROR: base_jazzy no está en marcha."; exit 1; }

echo "== Grabación rosbag2: $BAG =="
[ "$DUR" -gt 0 ] && echo "   Duración: $DUR s" || echo "   Hasta Ctrl+C"
echo "   Tópicos: $(echo $TOPICOS | wc -w) (los que aún no existan se graban en cuanto aparezcan)"

PARAR=""
[ "$DUR" -gt 0 ] && PARAR="timeout -s INT $DUR"
trap 'echo; echo "   Deteniendo la grabación..."; docker exec base_jazzy pkill -INT -f "ros2 bag record" 2>/dev/null' INT

docker exec base_jazzy bash -c "
  source /opt/ros/jazzy/setup.bash; source /root/ws_usv/install/setup.bash
  mkdir -p /root/bags
  $PARAR ros2 bag record --include-hidden-topics -o /root/bags/$BAG --topics $TOPICOS
" 2>&1 | grep -v "^\s*$"
sleep 2
trap - INT

echo
echo "== Resumen de la grabación =="
docker exec base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; source /root/ws_usv/install/setup.bash; \
  ros2 bag info /root/bags/$BAG" 2>&1 | tee "$DEST/${BAG}_info.txt"
docker cp base_jazzy:/root/bags/$BAG "$DEST/" >/dev/null && echo && echo "Copiada a $DEST/$BAG (resumen en ${BAG}_info.txt)"
