#!/bin/bash
# Lanza el coordinador (o el simulador del USV1) dentro de base_jazzy y guarda la salida en ~/logs.
# Se ejecuta en WSL. Los .py y el .yaml deben estar en ~ (se copian al contenedor en cada ejecucion).
# Uso:  bash ~/coordinador.sh <mision.yaml> [parametros ROS, p. ej. -p separacion_tramos:=1 -p usv2:=ninguno]
#       bash ~/coordinador.sh sim [-p seg_por_wp:=6.0 -p wp_obstaculo:=1]      (simulador del USV1)
mkdir -p ~/logs
docker ps --format '{{.Names}}' | grep -qx base_jazzy || { echo "ERROR: base_jazzy no está en marcha."; exit 1; }
for f in ~/coordinador.py ~/sim_mision_usv1.py; do [ -f "$f" ] && docker cp "$f" base_jazzy:/root/ >/dev/null; done

if [ "$1" = "sim" ]; then
  shift; ARGS=""; [ $# -gt 0 ] && ARGS="--ros-args $*"
  LOG=~/logs/sim_usv1_$(date +%Y%m%d_%H%M%S).log
  echo "Simulador del USV1 (registro: $LOG). Ctrl+C para detenerlo."
  docker exec -it base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; source /root/ws_usv/install/setup.bash; \
    python3 -u /root/sim_mision_usv1.py $ARGS" 2>&1 | tee "$LOG"
  exit
fi

YAML=${1:?Uso: bash ~/coordinador.sh <mision.yaml> [-p ...]}
[ -f "$YAML" ] || { echo "ERROR: no existe $YAML"; exit 1; }
shift; ARGS=""; [ $# -gt 0 ] && ARGS="--ros-args $*"
docker cp "$YAML" base_jazzy:/root/mision_coordinador.yaml >/dev/null
LOG=~/logs/coordinador_$(date +%Y%m%d_%H%M%S).log
echo "Coordinador con $(basename "$YAML") (registro: $LOG). Ctrl+C cancela la misión y deja la flota en HOLD."
docker exec -it base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; source /root/ws_usv/install/setup.bash; \
  python3 -u /root/coordinador.py /root/mision_coordinador.yaml $ARGS" 2>&1 | tee "$LOG"
