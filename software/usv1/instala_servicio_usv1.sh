#!/bin/bash
# Instala y activa el arranque automático del USV1. Se ejecuta UNA VEZ en la Jetson, FUERA del contenedor.
# Uso:  bash ~/usv1_shared/instala_servicio_usv1.sh
D=/home/diego/usv1_shared
for f in usv1.service arranque_usv1.sh servicios_usv1.sh usv1.conf; do
  [ -f $D/$f ] || { echo "ERROR: falta $D/$f"; exit 1; }
done
if docker ps --format '{{.Names}}' | grep -qx usv1_jazzy; then
  echo "ERROR: hay un contenedor usv1_jazzy abierto a mano. Ciérralo (exit en todas sus terminales) y repite."; exit 1
fi
chmod +x $D/arranque_usv1.sh $D/servicios_usv1.sh
sudo cp $D/usv1.service /etc/systemd/system/usv1.service
sudo systemctl daemon-reload
sudo systemctl enable usv1.service
echo "[OK] Servicio usv1 instalado y activado: arrancará solo al encender la Jetson."
echo "     Arrancarlo ahora:  sudo systemctl start usv1"
echo "     Estado:            systemctl status usv1      Registro: tail -f ~/usv1_shared/servicios_usv1.log"
echo "     Pararlo (trabajo manual en banco):  sudo systemctl stop usv1"
echo "     Desactivar el arranque automático:  sudo systemctl disable usv1"
