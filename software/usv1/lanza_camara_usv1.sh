#!/bin/bash
# Lanza camara_usv1 dentro de usv1_jazzy y guarda su salida en /root/usv1_shared/camara_usv1_<fecha>.log
# Uso:  bash /root/usv1_shared/lanza_camara_usv1.sh            (cámara real: controlador lanzado aparte)
#       bash /root/usv1_shared/lanza_camara_usv1.sh prueba     (imagen sintética, sin cámara)
#       bash /root/usv1_shared/lanza_camara_usv1.sh <topico>   (otro tópico de imagen, p. ej. de v4l2_camera)
export TZ="CET-1CEST,M3.5.0,M10.5.0/3"   # hora de España en nombres y CSV (el contenedor va en UTC)
source /opt/ros/jazzy/setup.bash
source /root/ws_usv/install/setup.bash
python3 -c "import cv2" 2>/dev/null || { echo "ERROR: falta OpenCV en el contenedor (apt install python3-opencv)"; exit 1; }
ARGS=""
case "$1" in
  "") ;;
  prueba) ARGS="-p fuente:=prueba" ;;
  *) ARGS="-p topico_imagen:=$1" ;;
esac
# usv1.conf (servicio usv1). Los double se pasan siempre como decimal: ROS 2 rechaza un entero.
[ -f /root/usv1_shared/usv1.conf ] && source /root/usv1_shared/usv1.conf
dec() { awk -v v="$1" 'BEGIN{printf "%.1f", v}'; }
[ -n "$VIVO_FPS" ] && ARGS="$ARGS -p vivo_fps:=$(dec $VIVO_FPS)"
[ -n "$VIDEO_FPS" ] && ARGS="$ARGS -p fps_video:=$(dec $VIDEO_FPS)"
[ -n "$VIDEO_CODEC" ] && ARGS="$ARGS -p codec_video:=$VIDEO_CODEC"
[ -n "$VIDEO_CALIDAD" ] && ARGS="$ARGS -p calidad_video:=$VIDEO_CALIDAD"
[ -n "$ANCHO_MUESTRA" ] && ARGS="$ARGS -p ancho_envio:=$ANCHO_MUESTRA"
[ -n "$VIVO_ANCHO" ] && ARGS="$ARGS -p vivo_ancho:=$VIVO_ANCHO"
LOG=/root/usv1_shared/camara_usv1_$(date +%Y%m%d_%H%M%S).log
echo "camara_usv1 ($ARGS). Registro: $LOG"
python3 -u /root/usv1_shared/camara_usv1.py --ros-args $ARGS 2>&1 | tee -i "$LOG"
