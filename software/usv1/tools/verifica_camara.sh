#!/bin/bash
# Comprueba, DENTRO de usv1_jazzy, que la imagen nueva tiene lo necesario para la cámara del USV1.
# Uso:  bash /root/usv1_shared/verifica_camara.sh
source /opt/ros/jazzy/setup.bash
echo "== Comprobación de la cámara del USV1 =="
python3 -c "import cv2; print('[OK] OpenCV', cv2.__version__)" 2>/dev/null || echo "[ERROR] OpenCV no está instalado"
P=$(ros2 pkg prefix realsense2_camera 2>/dev/null) && echo "[OK] realsense2_camera en $P" || echo "[NO] realsense2_camera no está"
P=$(ros2 pkg prefix v4l2_camera 2>/dev/null) && echo "[OK] v4l2_camera en $P" || echo "[NO] v4l2_camera no está"
[ -f /root/usv1_shared/camara_usv1.py ] && echo "[OK] camara_usv1.py en /root/usv1_shared" || echo "[ERROR] falta camara_usv1.py en /root/usv1_shared"
