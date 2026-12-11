#!/bin/bash
# Arranque de todos los nodos del USV1 DENTRO del contenedor. Lo ejecuta arranque_usv1.sh (servicio usv1).
# v2 (24/11): vigilancia de datos del Pixhawk (vigilancia_datos_usv1.py). Si pide el reinicio, este
# script cierra los nodos igual que en una parada normal y sale con código 3: systemd relanza el contenedor.
# Cada nodo se relanza solo si termina. Al parar el servicio (docker stop) se cierran todos con SIGINT,
# para que camara_usv1 cierre bien el vídeo y el CSV.
set -m
D=/root/usv1_shared
[ -f $D/usv1.conf ] && source $D/usv1.conf
ARMAR_USV1=${ARMAR_USV1:-no}; CAMARA=${CAMARA:-si}; FUENTE_CAMARA=${FUENTE_CAMARA:-d455}
VIGILANCIA_DATOS=${VIGILANCIA_DATOS:-si}; VIGILANCIA_PRUEBA=${VIGILANCIA_PRUEBA:-no}
export VIVO_FPS=${VIVO_FPS:-5}        # imágenes/s de la vista en vivo (lo lee lanza_camara_usv1.sh)
export TZ="CET-1CEST,M3.5.0,M10.5.0/3"
REG=$D/servicios_usv1.log
log() { echo "[$(date '+%F %T')] SERVICIOS: $*" | tee -a $REG; }

# Sin terminal no se lee /root/.bashrc: se cargan aquí los mismos workspaces de ROS 2 que carga él
# (entre ellos el de ardupilot_msgs, que necesita mision_usv1). Los nodos lanzados heredan el entorno.
CARGADOS=""
while read -r linea; do
  f=$(echo "$linea" | awk '{print $2}')
  f=$(HOME=/root eval echo "$f")   # resuelve ~ y $HOME
  [ -f "$f" ] && source "$f" && CARGADOS="$CARGADOS $f"
done < <(grep -E '^\s*(source|\.)\s+\S*setup\.bash' /root/.bashrc 2>/dev/null)
PIDS=()

lanzar() {   # lanzar <nombre> <orden...>: ejecuta la orden en su propio grupo y la relanza si termina
  local nombre=$1; shift
  ( trap 'exit 0' INT TERM
    while true; do
      log "arranca $nombre"
      "$@"
      log "$nombre terminó (código $?); se relanza en 5 s"
      sleep 5
    done ) &
  PIDS+=($!)
}

parar() {
  log "parada solicitada: cerrando los nodos"
  for p in "${PIDS[@]}"; do kill -INT -- -"$p" 2>/dev/null; done
  for _ in $(seq 1 40); do
    vivos=0; for p in "${PIDS[@]}"; do kill -0 "$p" 2>/dev/null && vivos=1; done
    [ $vivos = 0 ] && break; sleep 0.5
  done
  if [ -f /tmp/usv1_reinicio_datos ]; then
    log "nodos cerrados: reinicio pedido por la vigilancia de datos (código 3, systemd relanza el contenedor)"
    exit 3
  fi
  log "nodos cerrados"; exit 0
}
trap parar TERM INT

rm -f /tmp/usv1_reinicio_datos
log "=== ARRANQUE DEL USV1 (armar=$ARMAR_USV1, cámara=$CAMARA/$FUENTE_CAMARA, vigilancia de datos=$VIGILANCIA_DATOS, vista en vivo=$VIVO_FPS img/s, servidor=$ROS_DISCOVERY_SERVER) ==="
log "workspaces cargados de .bashrc:${CARGADOS:- ninguno}"
python3 -c "import ardupilot_msgs" 2>/dev/null && log "ardupilot_msgs disponible" || log "AVISO: ardupilot_msgs NO disponible (mision_usv1 fallará)"
lanzar agente     bash $D/agente_usb_auto.sh
sleep 3
if [ "$ARMAR_USV1" = "si" ]; then lanzar mision bash $D/lanza_mision_usv1.sh armar
else                               lanzar mision bash $D/lanza_mision_usv1.sh; fi
lanzar eco        bash $D/lanza_eco_usv1.sh
if [ "$CAMARA" = "si" ]; then
  if [ "$FUENTE_CAMARA" = "prueba" ]; then
    lanzar camara bash $D/lanza_camara_usv1.sh prueba
  else
    lanzar d455   bash $D/lanza_d455.sh
    sleep 8
    lanzar camara bash $D/lanza_camara_usv1.sh
  fi
fi
if [ "$VIGILANCIA_DATOS" = "si" ]; then
  if [ "$VIGILANCIA_PRUEBA" = "si" ]; then
    lanzar vigilancia python3 $D/vigilancia_datos_usv1.py --ros-args -p simular_sin_datos:=true
  else
    lanzar vigilancia python3 $D/vigilancia_datos_usv1.py
  fi
fi
log "todos los nodos lanzados (${#PIDS[@]} procesos)"
while true; do wait; sleep 1; done
