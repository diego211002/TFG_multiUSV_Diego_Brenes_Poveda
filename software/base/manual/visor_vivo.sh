#!/bin/bash
# Vista en vivo del USV1 en la base. Se ejecuta en WSL con base_jazzy en marcha.
# Abre después http://localhost:8080 en el navegador de Windows. Ctrl+C termina.
# Uso:  bash ~/visor_vivo.sh [puerto]
PUERTO=${1:-8080}
docker ps --format '{{.Names}}' | grep -qx base_jazzy || { echo "ERROR: base_jazzy no está en marcha (abre 'jazzy' en otra terminal)."; exit 1; }
docker cp ~/visor_vivo.py base_jazzy:/root/visor_vivo.py >/dev/null
docker exec -it -e TZ="CET-1CEST,M3.5.0,M10.5.0/3" base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; \
  python3 -u /root/visor_vivo.py --puerto $PUERTO"
