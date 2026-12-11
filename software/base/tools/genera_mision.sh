#!/bin/bash
# Genera una misión corta desde la posición actual del USV1 y la deja en ~/mision_tierra.yaml.
# Se ejecuta en WSL con base_jazzy en marcha y el USV1 LISTO (GPS con fix).
# Uso:  bash ~/genera_mision.sh <n_waypoints> <distancia_m> <rumbo_grados> [--vuelta] [--radio 4] [--forma cuadrado [--izquierda]]
#   p. ej.  bash ~/genera_mision.sh 3 15 90 --vuelta          (3 puntos cada 15 m hacia el este y vuelta)
#           bash ~/genera_mision.sh 4 15 90 --forma cuadrado  (cuadrado de 15 m: 4 tramos, vuelve al inicio)
N=${1:?Uso: bash ~/genera_mision.sh <n> <distancia_m> <rumbo> [--vuelta] [--radio R]}; D=${2:?falta la distancia}; RB=${3:?falta el rumbo}
shift 3
docker ps --format '{{.Names}}' | grep -qx base_jazzy || { echo "ERROR: base_jazzy no está en marcha."; exit 1; }
docker cp ~/genera_mision.py base_jazzy:/root/genera_mision.py >/dev/null
docker exec -it base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; \
  python3 -u /root/genera_mision.py --n $N --distancia $D --rumbo $RB $* --salida /root/mision_tierra.yaml" || exit 1
docker cp base_jazzy:/root/mision_tierra.yaml ~/mision_tierra.yaml >/dev/null && echo "Copiada a ~/mision_tierra.yaml"
