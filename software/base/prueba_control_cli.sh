#!/bin/bash
# PRUEBA DE CONTROL de M1 (USV1) SIN el nodo de Python de la prueba.
# Usa solo herramientas estandar de ROS 2: tras cada reconexion del USB del Pixhawk 1 llama a
# /ap/mode_switch con "ros2 service call", cada intento desde un PROCESO NUEVO (sin ningun
# nodo que siga en marcha entre ciclos). Sirve para comprobar que los fallos observados en
# prueba_m1_ciclos.py no los provoca el propio script.
#
# Se ejecuta en WSL (fuera de los contenedores), con base_jazzy y el supervisor del agente en marcha.
# Uso:  bash ~/prueba_control_cli.sh [ciclos] ["nota"]
# Ej.:  bash ~/prueba_control_cli.sh 10 "CONTROL: solo ros2 service call, supervisor v3"

CICLOS=${1:-10}
NOTA=${2:-}
MAX=120          # s maximos para recuperar el servicio tras reconectar
SELLO=$(date +%Y%m%d_%H%M%S)
DIR=~/pruebas_banco
LOG="$DIR/control_cli_${SELLO}.log"
CSV="$DIR/control_cli_${SELLO}.csv"
mkdir -p "$DIR"

docker ps --format '{{.Names}}' | grep -qx base_jazzy || {
  echo "ERROR: base_jazzy no está en marcha. Abre 'jazzy' antes."; exit 1; }

ahora() { date +%s.%N; }
resta() { awk -v a="$1" -v b="$2" 'BEGIN{printf "%.1f", a-b}'; }

# Una llamada al servicio desde un proceso nuevo. Imprime el tipo de resultado.
llamar() {
  local out
  out=$(docker exec base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; source /root/ws_usv/install/setup.bash; \
        timeout 8 ros2 service call /ap/mode_switch ardupilot_msgs/srv/ModeSwitch '{mode: $1}'" 2>&1)
  if   echo "$out" | grep -q "status=True";                           then echo OK
  elif echo "$out" | grep -q "response:";                             then echo RESPUESTA_FALSE
  elif echo "$out" | grep -qi "failed to check service availability"; then echo ERROR_DISPONIBILIDAD
  elif echo "$out" | grep -qi "waiting for service";                  then echo SIN_SERVICIO
  else
    echo "$out" > /tmp/control_cli_ultima_salida.txt
    echo OTRO; fi
}

echo "ciclo,hora,resultado,t_servicio_s,intentos,ultimo_error" > "$CSV"
echo "== Prueba de control (solo ros2 service call): $CICLOS ciclos del USV1 =="
echo "Comprobando que el servicio responde antes de empezar..."
r=$(llamar 0)
echo "  Servicio: $r"
if [ "$r" != OK ]; then
  [ "$r" = OTRO ] && { echo "  Salida de la llamada:"; sed 's/^/    /' /tmp/control_cli_ultima_salida.txt | head -20; }
  echo "El servicio del USV1 debe responder antes de empezar. Prueba cancelada."; exit 1
fi

OK_TOTAL=0
declare -A ERRORES
TIEMPOS=""
for k in $(seq 1 "$CICLOS"); do
  echo
  echo "---------------- Ciclo $k/$CICLOS ----------------"
  hora=$(date +%H:%M:%S)
  read -r -p "1) DESCONECTA el USB del Pixhawk 1 en la Jetson, cuenta 3 s y pulsa Enter... " _
  read -r -p "2) CONECTA el USB y pulsa Enter en ese mismo momento... " _
  t0=$(ahora); n=0; res=FALLA; tok=""; ult=""
  while true; do
    dt=$(resta "$(ahora)" "$t0")
    awk -v d="$dt" -v m="$MAX" 'BEGIN{exit !(d > m)}' && break
    n=$((n + 1))
    r=$(llamar 4)
    if [ "$r" = OK ]; then
      tok=$(resta "$(ahora)" "$t0"); res=EXITO; break
    fi
    ult=$r
    ERRORES[$r]=$(( ${ERRORES[$r]:-0} + 1 ))
    printf "   intento %d (%s s): %s\n" "$n" "$dt" "$r"
    [ "$r" = OTRO ] && sed 's/^/      | /' /tmp/control_cli_ultima_salida.txt | head -5
    sleep 1
  done
  if [ "$res" = EXITO ]; then
    OK_TOTAL=$((OK_TOTAL + 1)); TIEMPOS="$TIEMPOS $tok"
    echo "   ÉXITO: servicio respondiendo (HOLD, status=True) a los $tok s, intento $n"
  else
    echo "   FALLA: el servicio no respondió en $MAX s ($n intentos, último: $ult)"
  fi
  echo "$k,$hora,$res,$tok,$n,$ult" >> "$CSV"
  echo "   Acumulado: $OK_TOTAL/$k"
done

{
  echo "=============================================================================="
  echo "PRUEBA DE CONTROL DE M1 (USV1): SOLO HERRAMIENTAS ESTÁNDAR DE ROS 2"
  echo "=============================================================================="
  echo "Fecha:   $(date '+%Y-%m-%d %H:%M:%S')"
  echo "Equipo:  $(hostname)"
  echo "Nota:    ${NOTA:--}"
  echo
  echo "PROCEDIMIENTO"
  echo "  Cada ciclo: desconexión del USB del Pixhawk 1 en la Jetson (~3 s) y reconexión."
  echo "  Tras reconectar, llamadas a /ap/mode_switch (HOLD) con 'ros2 service call', cada"
  echo "  intento desde un proceso nuevo, hasta recibir status=True o agotar $MAX s."
  echo "  No interviene el nodo de Python de la prueba M1: es un instrumento independiente."
  echo "  El tiempo incluye el arranque de la CLI (~2-3 s por intento): su resolución es baja;"
  echo "  el resultado relevante es el binario (éxito/falla)."
  echo
  echo "RESULTADOS POR CICLO"
  column -s, -t "$CSV" | sed 's/^/  /'
  echo
  echo "RESUMEN"
  echo "  Ciclos: $CICLOS   éxitos: $OK_TOTAL   fallas: $((CICLOS - OK_TOTAL))   tasa: $(awk -v a=$OK_TOTAL -v b=$CICLOS 'BEGIN{printf "%.1f", 100*a/b}') %"
  [ -n "$TIEMPOS" ] && echo "  Tiempo hasta servicio respondiendo [s]:$(echo $TIEMPOS | awk '{s=0; mn=$1; mx=$1; for(i=1;i<=NF;i++){s+=$i; if($i<mn)mn=$i; if($i>mx)mx=$i}; printf " media %.1f  mín %.1f  máx %.1f", s/NF, mn, mx}')"
  echo "  Intentos fallidos por tipo (todos los ciclos):"
  for t in "${!ERRORES[@]}"; do echo "    $t: ${ERRORES[$t]}"; done
  echo
  echo "Registro: $(basename "$CSV")"
} | tee "$LOG"

cp "$LOG" "$CSV" /mnt/c/Users/Diego/Downloads/ 2>/dev/null && echo "Copia en Descargas de Windows."
