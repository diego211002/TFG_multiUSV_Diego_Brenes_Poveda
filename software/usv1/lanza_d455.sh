#!/bin/bash
# Controlador de la Intel RealSense D455 dentro de usv1_jazzy: solo color (sin profundidad).
# Resolución y fps: CAMARA_PERFIL en usv1.conf (ancho x alto x fps), por defecto 640x480x15.
#   Perfiles de color de la D455: 640x480, 848x480, 1280x720 y 1280x800, a 5, 15 o 30 fps.
# Publica /camera/camera/color/image_raw.
# Uso:  bash /root/usv1_shared/lanza_d455.sh
[ -f /root/usv1_shared/usv1.conf ] && source /root/usv1_shared/usv1.conf
PERFIL=${CAMARA_PERFIL:-640x480x15}
source /opt/ros/jazzy/setup.bash
ros2 pkg prefix realsense2_camera >/dev/null 2>&1 || { echo "ERROR: falta realsense2_camera (apt install ros-jazzy-realsense2-camera)"; exit 1; }
echo "D455: color $PERFIL"
ros2 launch realsense2_camera rs_launch.py \
  enable_color:=true enable_depth:=false enable_infra1:=false enable_infra2:=false \
  rgb_camera.color_profile:=$PERFIL 2>&1 | tee -i /root/usv1_shared/d455_$(date +%Y%m%d_%H%M%S).log
