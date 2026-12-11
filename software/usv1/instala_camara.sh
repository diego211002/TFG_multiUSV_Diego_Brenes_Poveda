#!/bin/bash
# Instala en el contenedor de trabajo usv1_build lo que necesita la cámara del USV1 y guarda la imagen
# usv1_jazzy_dds (igual que compila_interfaces.sh). Se ejecuta en la Jetson, FUERA del contenedor, con
# conexión a Internet. Después hay que cerrar y volver a abrir usv1_jazzy (alias jazzy) para usarla.
#   - python3-opencv:             camara_usv1 (JPEG, vídeo MP4)
#   - ros-jazzy-realsense2-camera: controlador de la D455 (opción principal)
#   - ros-jazzy-v4l2-camera:       alternativa sencilla (solo color, como cámara UVC) si falla la anterior
# Uso:  bash ~/usv1_shared/instala_camara.sh
CONT=usv1_build
IMG=usv1_jazzy_dds
docker ps -a --format '{{.Names}}' | grep -qx "$CONT" || { echo "ERROR: no existe el contenedor $CONT"; exit 1; }
echo "== 1. Arrancando $CONT =="
docker start "$CONT" >/dev/null
echo "== 2. Instalando paquetes =="
docker exec "$CONT" bash -c '
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -y -q python3-opencv && echo "[OK] python3-opencv" || echo "[ERROR] python3-opencv"
apt-get install -y -q ros-jazzy-realsense2-camera && echo "[OK] realsense2_camera" || echo "[AVISO] realsense2_camera no disponible"
apt-get install -y -q ros-jazzy-v4l2-camera && echo "[OK] v4l2_camera" || echo "[AVISO] v4l2_camera no disponible"
apt-get clean
python3 -c "import cv2; print(\"OpenCV\", cv2.__version__)"
'
echo "== 3. Guardando la imagen $IMG =="
docker commit "$CONT" "$IMG"
docker images | grep "$IMG"
echo "== LISTO: cierra y vuelve a abrir usv1_jazzy para usar la imagen nueva =="
