#!/bin/bash
# Arranque de MAVROS del USV2 desde la base, con comprobaciones previas.
# Se ejecuta en WSL (fuera de los contenedores), con 'jazzy' abierto (base_jazzy + Discovery Server).
#   1. Comprueba la ruta 192.168.1.0/24 con src 192.168.1.10 (la restablece si hace falta).
#   2. Comprueba que el Pixhawk 2 responde al ping.
#   3. Comprueba que Mission Planner (u otro programa de Windows) no ocupa el UDP 14550.
#   4. Lanza MAVROS (namespace usv2) y, en segundo plano (ayudante_mavros_usv2.py), espera a que
#      MAVROS conecte y el autopiloto acepte comandos (COMMAND_ACK), fija la tasa MAVLink a $TASA Hz
#      y la verifica midiendo /usv2/mavros/global_position/global.
# Uso:  bash ~/mavros_usv2.sh [tasa_hz]     (por defecto 10)
# Registro: ~/logs/mavros_usv2_<fecha>.log   (Ctrl+C detiene MAVROS)

TASA=${1:-10}
PIXHAWK=192.168.1.30
mkdir -p ~/logs
LOG=~/logs/mavros_usv2_$(date +%Y%m%d_%H%M%S).log
ok()  { echo "  [OK]  $*"; }
mal() { echo "  [ERROR] $*"; exit 1; }

echo "== Arranque de MAVROS del USV2 =="
docker ps --format '{{.Names}}' | grep -qx base_jazzy || mal "base_jazzy no está en marcha: abre 'jazzy' primero."
ok "base_jazzy en marcha"

if ip route | grep -q "192.168.1.0/24 .*src 192.168.1.10"; then
  ok "ruta 192.168.1.0/24 con src 192.168.1.10"
else
  echo "  [..] la ruta no tiene src 192.168.1.10: restableciendo (puede pedir la contraseña de WSL)"
  sudo systemctl restart ruta-usv2
  ip route | grep -q "192.168.1.0/24 .*src 192.168.1.10" || mal "no se pudo restablecer la ruta"
  ok "ruta restablecida"
fi

ping -c 2 -W 1 $PIXHAWK >/dev/null 2>&1 || mal "el Pixhawk 2 ($PIXHAWK) no responde: revisa la alimentación, el Ethernet y el Bullet 2."
ok "Pixhawk 2 responde al ping"

NETSTAT=/mnt/c/Windows/System32/NETSTAT.EXE
if [ -x "$NETSTAT" ]; then
  if "$NETSTAT" -ano -p udp 2>/dev/null | grep -q ":14550 "; then
    PIDW=$("$NETSTAT" -ano -p udp | grep ":14550 " | awk '{print $NF}' | head -1 | tr -d '\r')
    mal "el UDP 14550 está ocupado en Windows (PID $PIDW, probablemente Mission Planner): ciérralo."
  fi
  ok "UDP 14550 libre"
else
  echo "  [..] no se pudo comprobar el puerto 14550 en Windows: asegúrate de que Mission Planner está cerrado"
fi
docker exec base_jazzy pgrep -f mavros_node >/dev/null && mal "ya hay un MAVROS en marcha en base_jazzy (ciérralo antes)."

# Ayudante en segundo plano: espera la conexion y el COMMAND_ACK, fija la tasa MAVLink y la verifica
[ -f ~/ayudante_mavros_usv2.py ] || mal "falta ~/ayudante_mavros_usv2.py (cópialo junto a este script)."
docker cp ~/ayudante_mavros_usv2.py base_jazzy:/root/ayudante_mavros_usv2.py >/dev/null
( sleep 3
  docker exec base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; python3 -u /root/ayudante_mavros_usv2.py $TASA" 2>&1 \
    | grep --line-buffered "mavros_usv2.sh" | tee -a "$LOG"
) &

echo "  Lanzando MAVROS (registro en $LOG). Ctrl+C para detenerlo."
echo
docker exec -it base_jazzy bash -c "
  source /opt/ros/jazzy/setup.bash
  ros2 launch mavros apm.launch namespace:=usv2 fcu_url:=udp://0.0.0.0:14550@ tgt_system:=2
" 2>&1 | tee -a "$LOG"
