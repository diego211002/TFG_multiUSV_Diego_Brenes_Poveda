#!/bin/bash
# Comprobación del USV1 desde la base (WSL), con base_jazzy en marcha. No cambia nada en el vehículo.
# Uso:  bash ~/comprueba_usv1.sh
J=diego@10.42.0.20
ok() { echo "   [OK] $*"; }; no() { echo "   [NO] $*"; FALLOS=$((FALLOS+1)); }
FALLOS=0
echo "== 1. Red =="
ping -c 2 -W 2 10.42.0.20 >/dev/null && ok "Jetson responde (10.42.0.20)" || no "la Jetson no responde al ping"
echo "== 2. Servicio de arranque automático en la Jetson =="
EST=$(ssh -o ConnectTimeout=5 $J 'systemctl is-active usv1; docker ps --format "{{.Names}} {{.Status}}" | grep usv1_jazzy; tail -2 ~/usv1_shared/servicios_usv1.log' 2>/dev/null)
echo "$EST" | head -1 | grep -qx active && ok "servicio usv1 activo" || no "servicio usv1 no activo ($(echo "$EST" | head -1))"
echo "$EST" | grep -q "usv1_jazzy Up" && ok "contenedor: $(echo "$EST" | grep usv1_jazzy)" || no "contenedor usv1_jazzy no está en marcha"
echo "$EST" | tail -2 | sed 's/^/        /'
echo "== 3. ROS 2 (desde base_jazzy, por el Discovery Server) =="
docker ps --format '{{.Names}}' | grep -qx base_jazzy || { no "base_jazzy no está en marcha (abre jazzy)"; exit 1; }
R=$(docker exec base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; source /root/ws_usv/install/setup.bash 2>/dev/null
  echo '#NODOS'; ros2 node list --no-daemon --spin-time 5 2>/dev/null
  echo '#SERVICIOS'; ros2 service list --no-daemon --spin-time 5 2>/dev/null
  echo '#TOPICOS'; ros2 topic list --no-daemon --spin-time 5 --include-hidden-topics 2>/dev/null")
for n in mision_usv1 eco_usv1 camara_usv1; do echo "$R" | grep -qx "/$n" && ok "nodo /$n" || no "falta el nodo /$n"; done
echo "$R" | grep -q "^/camera/camera$" && ok "controlador de la D455 (/camera/camera)" || no "falta el controlador de la D455"
echo "$R" | grep -qx "/usv1/mision/_action/status" && ok "acción /usv1/mision" || no "falta la acción /usv1/mision"
for s in /ap/mode_switch /ap/arm_motors /usv1/camara/grabar; do echo "$R" | grep -qx "$s" && ok "servicio $s" || no "falta el servicio $s"; done
for t in /ap/status /ap/navsat /camera/camera/color/image_raw; do echo "$R" | grep -qx "$t" && ok "tópico $t" || no "falta el tópico $t"; done
echo "== 4. Datos llegando de verdad (no solo nombres en el grafo) =="
D=$(docker exec base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; source /root/ws_usv/install/setup.bash 2>/dev/null; python3 - <<'PY'
import json, time, rclpy
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy, HistoryPolicy
from geographic_msgs.msg import GeoPoseStamped
from std_msgs.msg import String
rclpy.init(); n = rclpy.create_node('comprueba_usv1')
st = {'status': None, 'camara': None}
q1 = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT, durability=DurabilityPolicy.VOLATILE, history=HistoryPolicy.KEEP_LAST)
n.create_subscription(GeoPoseStamped, '/ap/geopose/filtered', lambda m: st.__setitem__('status', 'ok'), q1)
n.create_subscription(String, '/usv1/camara/estado', lambda m: st.__setitem__('camara', m.data), 10)
fin = time.time() + 10
while time.time() < fin and (st['status'] is None or st['camara'] is None):
    rclpy.spin_once(n, timeout_sec=0.2)
print('STATUS', st['status']); print('CAMARA', st['camara'])
PY" 2>/dev/null)
M=$(echo "$D" | sed -n 's/^STATUS //p')
[ -n "$M" ] && [ "$M" != "None" ] && ok "llegan datos del Pixhawk 1 (/ap/geopose/filtered)" \
  || no "NO llegan datos del Pixhawk 1 en 10 s: sesión DDS sin entidades (reconectar el USB y esperar 1 min)"
C=$(echo "$D" | sed -n 's/^CAMARA //p')
if [ -n "$C" ] && [ "$C" != "None" ]; then
  H=$(echo "$C" | python3 -c "import json,sys; d=json.load(sys.stdin); print(d.get('imagen_hace_s'))")
  python3 -c "import sys; h='$H'; sys.exit(0 if h not in ('None','') and float(h) < 2 else 1)" \
    && ok "la cámara entrega imágenes (última hace $H s)" || no "camara_usv1 vivo pero sin imágenes recientes (última: $H s)"
else
  no "no llega /usv1/camara/estado"
fi
echo
[ $FALLOS = 0 ] && echo "USV1 LISTO" || echo "USV1 CON $FALLOS FALLO(S): revisar arriba y ~/usv1_shared/servicios_usv1.log en la Jetson"
