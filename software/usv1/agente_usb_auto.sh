#!/bin/bash
# Supervisor del agente Micro-XRCE-DDS del USV1.
# Arranca un agente NUEVO (sesion DDS limpia) cada vez que el Pixhawk 1 aparece por USB y lo
# detiene cuando el USB desaparece. Asi cada reconexion sigue el orden de arranque validado
# (agente nuevo -> Pixhawk) en lugar de reutilizar la sesion anterior ("session re-established").
#
# Se ejecuta dentro de usv1_jazzy, en lugar de agente_usb.sh:
#   bash /root/usv1_shared/agente_usb_auto.sh
# Registro de eventos: /root/usv1_shared/agente_auto.log
# v2: arranca el agente en cuanto aparece el USB (sin espera), para no agotar los pings del Pixhawk.
# v3: guarda la salida completa de cada agente en /root/usv1_shared/agente_salida_<fecha>.log.
# v4: vigilancia de la sesion. Si tras "session established" el Pixhawk no crea ninguna entidad
#     (participante, topicos, servicios) en WD segundos (20), se reinicia SOLO el agente: con el
#     Pixhawk ya arrancado, un agente nuevo recupera la sesion completa (validado el 23/11).
#     En una conexion normal no interviene.

DEV=${DEV:-/dev/ttyACM1}
NOMBRE=$(basename "$DEV")
AGENTE=/root/usv1_shared/agente_usb.sh
REG=/root/usv1_shared/agente_auto.log
SAL=/root/usv1_shared/agente_salida_$(date +%Y%m%d_%H%M%S).log
PID=""
WD=${WD:-20}        # s con sesion pero sin entidades -> reiniciar el agente
OFF=0; VERIF=0; T_SES=""; T_AG=0; REINICIOS=0; TICK=0

log() { echo "[$(date '+%F %T')] SUPERVISOR: $*" | tee -a "$REG"; }

# En un contenedor privilegiado el nodo /dev/ttyACMx se queda aunque se desconecte el USB;
# la presencia real del dispositivo se comprueba en sysfs, que si se actualiza.
presente() { [ -e "/sys/class/tty/$NOMBRE/device" ]; }

parar() {
  if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null; then
    kill -INT -- -"$PID" 2>/dev/null
    for _ in 1 2 3 4 5 6 7 8 9 10; do kill -0 "$PID" 2>/dev/null || break; sleep 0.2; done
    kill -KILL -- -"$PID" 2>/dev/null
  fi
  PID=""
}

trap 'log "detenido por el operador"; parar; exit 0' INT TERM

[ -f "$AGENTE" ] || { echo "ERROR: no existe $AGENTE"; exit 1; }
log "iniciado (puerto $DEV, agente $AGENTE, salida del agente en $SAL)"

while true; do
  if presente; then
    if [ -z "$PID" ] || ! kill -0 "$PID" 2>/dev/null; then
      [ -n "$PID" ] && log "el agente terminó por sí solo; se relanza"
      log "USB presente: arrancando agente nuevo"
      echo "===== [$(date '+%F %T')] AGENTE NUEVO =====" >> "$SAL"
      OFF=$(stat -c %s "$SAL" 2>/dev/null || echo 0); VERIF=0; T_SES=""; T_AG=$SECONDS
      setsid bash -c "stdbuf -oL -eL bash '$AGENTE' 2>&1 | tee -a '$SAL'" &
      PID=$!
    elif [ $VERIF = 0 ] && [ $((TICK % 10)) = 0 ]; then
      # v4: comprobar (cada 1 s) si la sesion se completo con las entidades del Pixhawk
      NUEVO=$(tail -c +$((OFF + 1)) "$SAL" 2>/dev/null)
      if echo "$NUEVO" | grep -qE "participant created|topic created|datawriter created|datareader created|replier created"; then
        VERIF=1
        log "sesión completa: el Pixhawk creó sus entidades ($((SECONDS - T_AG)) s desde el arranque del agente)"
        REINICIOS=0
      elif echo "$NUEVO" | grep -qE "session established|session re-established"; then
        [ -z "$T_SES" ] && T_SES=$SECONDS
        if [ $((SECONDS - T_SES)) -ge $WD ]; then
          REINICIOS=$((REINICIOS + 1))
          log "VIGILANCIA: sesión sin entidades durante ${WD} s: se reinicia el agente (reinicio $REINICIOS)"
          echo "===== [$(date '+%F %T')] VIGILANCIA: REINICIO DEL AGENTE ($REINICIOS) =====" >> "$SAL"
          parar
          sleep 2
        fi
      fi
    fi
  else
    if [ -n "$PID" ]; then
      log "USB desconectado: deteniendo el agente"
      echo "===== [$(date '+%F %T')] USB DESCONECTADO =====" >> "$SAL"
      parar
    fi
  fi
  sleep 0.1
  TICK=$((TICK + 1))
done
