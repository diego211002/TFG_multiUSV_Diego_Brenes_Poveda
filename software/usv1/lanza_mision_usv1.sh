#!/bin/bash
# Lanza mision_usv1 dentro de usv1_jazzy y guarda su salida en /root/usv1_shared/mision_usv1_<fecha>.log
# Uso:  bash /root/usv1_shared/lanza_mision_usv1.sh            (sin armar, banco)
#       bash /root/usv1_shared/lanza_mision_usv1.sh armar      (arma al empezar la mision)
source /opt/ros/jazzy/setup.bash
source /root/ws_usv/install/setup.bash
ARMAR=false
[ "$1" = "armar" ] && ARMAR=true
LOG=/root/usv1_shared/mision_usv1_$(date +%Y%m%d_%H%M%S).log
echo "mision_usv1 (armar=$ARMAR). Registro: $LOG"
python3 -u /root/usv1_shared/mision_usv1.py --ros-args -p armar:=$ARMAR 2>&1 | tee -i "$LOG"
