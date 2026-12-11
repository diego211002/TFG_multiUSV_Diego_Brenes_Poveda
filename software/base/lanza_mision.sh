#!/bin/bash
# lanza_mision.sh — Lanza una misión de la flota y TODO su registro desde una sola terminal.
#
# En una sola orden:
#   1. Comprueba base_jazzy, MAVROS (si va el USV2) y el fichero de misión.
#   2. Desarma los dos vehículos (si uno estaba armado, mision_usv1 abortaría).
#   3. Abre la vista en vivo (visor en http://localhost:8080 y el navegador), si no estaba ya abierta;
#      el visor se queda abierto entre misiones. Para cerrarlo: docker exec base_jazzy pkill -INT -f visor_vivo.py
#   4. Arranca en segundo plano: bag (rosbag2), TELEMETRÍA de los dos USV en paralelo (telemetria.csv, 1 Hz:
#      modo, armado, posición, GPS, velocidad, rumbo, batería V/A/W/%, distancia entre USV, fase de la misión),
#      medidor de M5, receptor de muestras de la cámara y,
#      con --larga, el medidor de sensores (P2 de la 3.4.1).
#   4. Lanza el coordinador en primer plano (Ctrl+C = cancelar la misión y flota en HOLD, como siempre).
#   4b. Abre la vista en vivo de la cámara del USV1 (http://localhost:8080) en el navegador de Windows.
#   5. Al terminar la misión (o tras Ctrl+C) detiene los registros, los copia y escribe resumen.txt.
#   6. Desarma los dos vehículos.
#
# Todo queda en una carpeta por misión:  ~/pruebas_campo/<sitio>_<AAAAMMDD>/<prueba>_<HHMMSS>/
#   mision.yaml  coordinador.log  telemetria.csv  bag/  bag_info.txt  m5.log/.csv  muestras/  sensores.log/.csv  resumen.txt
#
# Uso:
#   bash ~/lanza_mision.sh <prueba> <mision.yaml> [opciones] [-- parámetros extra del coordinador]
# Opciones:
#   --solo-usv1      solo el USV1 (-p usv2:=ninguno); por defecto van los dos
#   --sin-armar      no arma los vehículos (por defecto el coordinador v5.2 los arma él mismo tras
#                    comprobarlos y una cuenta atrás de 5 s; si uno no se arma, desarma los dos)
#   --larga          añade el medidor de sensores (P2 de la 3.4.1: M2)
#   --sin-m5         no mide la latencia M5
#   --sin-muestras   no recibe las muestras de la cámara
#   --sin-visor      no abre la vista en vivo (por defecto se arranca el visor y se abre el navegador)
#   --no-desarmar    no desarma los vehículos antes ni después
#   --sin-analisis   no analiza la misión al terminar (por defecto: analiza_mision.py -> analisis/)
#   --sitio NOMBRE   nombre del sitio para la carpeta del día (por defecto $SITIO o "campo")
# Ejemplos:
#   bash ~/lanza_mision.sh corta1 ~/mision_mp.yaml --solo-usv1 --sitio lago
#   bash ~/lanza_mision.sh p1_mision1 ~/mision_p1.yaml --larga --sitio lago
#   bash ~/lanza_mision.sh p2_mision3 ~/mision_p2.yaml --sitio lago -- -p separacion_minima:=4.0

PRUEBA=${1:?Uso: bash ~/lanza_mision.sh <prueba> <mision.yaml> [opciones] [-- parámetros del coordinador]}
YAML=${2:?Falta el fichero de misión (.yaml)}
shift 2
SOLO1=0; ARMAR=1; ANALISIS=1; LARGA=0; M5=1; MUESTRAS=1; DESARMAR=1; VISOR=1; SITIO=${SITIO:-campo}; EXTRA=""
while [ $# -gt 0 ]; do
  case "$1" in
    --solo-usv1) SOLO1=1 ;;
    --sin-armar) ARMAR=0 ;;
    --sin-analisis) ANALISIS=0 ;;
    --larga) LARGA=1 ;;
    --sin-m5) M5=0 ;;
    --sin-muestras) MUESTRAS=0 ;;
    --no-desarmar) DESARMAR=0 ;;
    --sin-visor) VISOR=0 ;;
    --sitio) shift; SITIO=$1 ;;
    --) shift; EXTRA="$*"; break ;;
    *) echo "Opción desconocida: $1"; exit 1 ;;
  esac
  shift
done

YAML=$(realpath "$YAML" 2>/dev/null)
[ -f "$YAML" ] || { echo "ERROR: no existe el fichero de misión"; exit 1; }
docker ps --format '{{.Names}}' | grep -qx base_jazzy || { echo "ERROR: base_jazzy no está en marcha (jazzy)."; exit 1; }
if [ $SOLO1 -eq 0 ] && ! docker exec base_jazzy pgrep -f mavros_node >/dev/null; then
  echo "ERROR: MAVROS del USV2 no está en marcha. Lanza 'bash ~/mavros_usv2.sh' (USV2 LISTO) o usa --solo-usv1."
  exit 1
fi
for f in coordinador.py medidor_m5.py receptor_muestras.py medidor_sensores.py registro_flota.py $([ $VISOR -eq 1 ] && echo visor_vivo.py); do
  [ -f ~/$f ] || { echo "ERROR: falta ~/$f"; exit 1; }
done

DIA=${DIA:-~/pruebas_campo/${SITIO}_$(date +%Y%m%d)}
HORA=$(date +%H%M%S)
D="$DIA/${PRUEBA}_${HORA}"
mkdir -p "$D" ~/logs
SELLO=$(date +%Y%m%d_%H%M%S)
TMP=/tmp/mision_$SELLO
BAG=bag_${PRUEBA}_${SELLO}
TZE='CET-1CEST,M3.5.0,M10.5.0/3'
cp "$YAML" "$D/mision.yaml"

ROS="source /opt/ros/jazzy/setup.bash; source /root/ws_usv/install/setup.bash"
TOPICOS="/ap/status /ap/geopose/filtered /ap/navsat /ap/goal_lla /ap/cmd_gps_pose /ap/twist/filtered \
/usv2/mavros/state /usv2/mavros/global_position/global /usv2/mavros/setpoint_position/global \
/usv2/mavros/timesync_status /usv1/mision/_action/feedback /usv1/mision/_action/status \
/usv1/camara/muestra /usv1/camara/estado /coordinador/estado /coordinador/presencia"

PARAMS="-p usv2:=real -p armar_usv2:=true -p armar_usv1:=true"
[ $SOLO1 -eq 1 ] && PARAMS="-p usv2:=ninguno -p armar_usv1:=true"
[ $ARMAR -eq 0 ] && PARAMS="$(echo $PARAMS | sed 's/ -p armar_usv[12]:=true//g')"
PARAMS="$PARAMS -p nombre_mision:=$PRUEBA $EXTRA"     # la cámara del USV1 usa este nombre en su sesión
SIN2=""; [ $SOLO1 -eq 1 ] && SIN2="--sin-usv2"

desarmar() {
  [ $DESARMAR -eq 1 ] || return
  echo "   Desarmando los vehículos ($1)..."
  docker exec base_jazzy bash -c "$ROS; timeout 10 ros2 service call /ap/arm_motors ardupilot_msgs/srv/ArmMotors '{arm: false}'" 2>&1 \
    | grep -o "result=[A-Za-z]*" | sed 's/^/      USV1: /'
  if [ $SOLO1 -eq 0 ]; then
    docker exec base_jazzy bash -c "$ROS; timeout 10 ros2 service call /usv2/mavros/cmd/arming mavros_msgs/srv/CommandBool '{value: false}'" 2>&1 \
      | grep -o "success=[A-Za-z]*" | sed 's/^/      USV2: /'
  fi
}

echo "=============================================================================="
echo " MISIÓN: $PRUEBA   ($(basename "$YAML"))"
echo " Carpeta: $D"
echo " Coordinador: $PARAMS"
echo "=============================================================================="
INICIO=$(date '+%Y-%m-%d %H:%M:%S')
desarmar "antes de la misión"

# ---------- vista en vivo ----------
if [ $VISOR -eq 1 ]; then
  if docker exec base_jazzy pgrep -f "/root/visor_vivo.py" >/dev/null; then
    echo "   [VIVO] visor ya abierto -> http://localhost:8080"
  elif [ -f ~/visor_vivo.py ]; then
    docker cp ~/visor_vivo.py base_jazzy:/root/visor_vivo.py >/dev/null
    nohup docker exec -e TZ="$TZE" base_jazzy bash -c "source /opt/ros/jazzy/setup.bash; python3 -u /root/visor_vivo.py --puerto 8080" \
      > "$DIA/visor_$(date +%H%M%S).txt" 2>&1 &
    sleep 2
    (cd /mnt/c && cmd.exe /c start "" "http://localhost:8080") >/dev/null 2>&1
    echo "   [VIVO] visor abierto -> http://localhost:8080 (se queda abierto entre misiones)"
  else
    echo "   [VIVO] AVISO: falta ~/visor_vivo.py; sin vista en vivo"
  fi
fi

# ---------- registros en segundo plano ----------
for f in coordinador.py medidor_m5.py receptor_muestras.py medidor_sensores.py registro_flota.py; do
  docker cp ~/$f base_jazzy:/root/$f >/dev/null
done
docker exec base_jazzy mkdir -p $TMP /root/bags
PIDS=()
docker exec base_jazzy bash -c "$ROS; ros2 bag record --include-hidden-topics -o /root/bags/$BAG --topics $TOPICOS" \
  > "$D/bag_consola.txt" 2>&1 &
PIDS+=($!); echo "   [REG] bag                -> $BAG"
docker exec -e TZ="$TZE" base_jazzy bash -c "$ROS; python3 -u /root/registro_flota.py --salida $TMP/telemetria $SIN2" \
  > "$D/telemetria_consola.txt" 2>&1 &
PIDS+=($!); echo "   [REG] telemetría de los dos USV (telemetria.csv, 1 Hz)"
if [ $M5 -eq 1 ]; then
  docker exec -e TZ="$TZE" base_jazzy bash -c "$ROS; python3 -u /root/medidor_m5.py --duracion 14400 \
    --salida $TMP/m5 --nota '$SITIO, $PRUEBA' $SIN2" > "$D/m5_consola.txt" 2>&1 &
  PIDS+=($!); echo "   [REG] latencia M5"
fi
if [ $MUESTRAS -eq 1 ]; then
  docker exec -e TZ="$TZE" base_jazzy bash -c "$ROS; python3 -u /root/receptor_muestras.py --salida $TMP/muestras" \
    > "$D/muestras_consola.txt" 2>&1 &
  PIDS+=($!); echo "   [REG] muestras de la cámara (una cada 20 s)"
fi
if [ $LARGA -eq 1 ]; then
  docker exec -e TZ="$TZE" base_jazzy bash -c "$ROS; python3 -u /root/medidor_sensores.py --duracion 14400 \
    --salida $TMP/sensores --nota '$SITIO, $PRUEBA, P2 3.4.1' $SIN2" > "$D/sensores_consola.txt" 2>&1 &
  PIDS+=($!); echo "   [REG] sensores (P2 de la 3.4.1)"
fi
sleep 4
echo "   La cámara del USV1 graba sola mientras dure la misión."
echo "------------------------------------------------------------------------------"

# ---------- parada de los registros (una sola vez) ----------
PARADO=0
parar_registros() {
  [ $PARADO -eq 1 ] && return; PARADO=1
  echo "------------------------------------------------------------------------------"
  echo "   Deteniendo los registros..."
  docker exec base_jazzy pkill -INT -f "ros2 bag record" 2>/dev/null
  docker exec base_jazzy pkill -INT -f "/root/medidor_m5.py" 2>/dev/null
  docker exec base_jazzy pkill -INT -f "/root/registro_flota.py" 2>/dev/null
  docker exec base_jazzy pkill -INT -f "/root/receptor_muestras.py" 2>/dev/null
  docker exec base_jazzy pkill -INT -f "/root/medidor_sensores.py" 2>/dev/null
  for i in $(seq 1 30); do
    vivos=0; for p in "${PIDS[@]}"; do kill -0 $p 2>/dev/null && vivos=1; done
    [ $vivos -eq 0 ] && break; sleep 1
  done
  docker exec base_jazzy bash -c "$ROS; ros2 bag info /root/bags/$BAG" > "$D/bag_info.txt" 2>&1
  docker cp base_jazzy:/root/bags/$BAG "$D/bag" >/dev/null 2>&1
  docker cp base_jazzy:$TMP/. "$D/" >/dev/null 2>&1
}
trap 'parar_registros' EXIT

# ---------- coordinador en primer plano ----------
trap ':' INT          # Ctrl+C lo recibe el coordinador (cancela y deja la flota en HOLD); el script sigue
docker cp "$YAML" base_jazzy:/root/mision_coordinador.yaml >/dev/null
docker exec -it -e TZ="$TZE" base_jazzy bash -c "$ROS; python3 -u /root/coordinador.py /root/mision_coordinador.yaml \
  --ros-args $PARAMS" 2>&1 | tee -i "$D/coordinador.log"
FIN=$(date '+%Y-%m-%d %H:%M:%S')
sleep 3               # unos segundos más de registro tras el final
parar_registros
trap - INT
desarmar "después de la misión"
cp "$D/coordinador.log" ~/logs/coordinador_${SELLO}.log

# ---------- resumen ----------
RES=$(grep -oE "Misión de la flota COMPLETADA|Misión ABORTADA|Cancelación por el operador|Armado cancelado|no se pudo armar[^\"]*|no empieza|rechazó la misión" \
      "$D/coordinador.log" | head -1)
{
  echo "RESUMEN DE LA MISIÓN"
  echo "===================="
  echo "Prueba:          $PRUEBA"
  echo "Sitio:           $SITIO"
  echo "Fichero:         $(basename "$YAML")  (copia: mision.yaml)"
  echo "Inicio (base):   $INICIO"
  echo "Fin (base):      $FIN"
  echo "Vehículos:       $([ $SOLO1 -eq 1 ] && echo 'solo USV1' || echo 'USV1 y USV2')"
  echo "Parámetros:      $PARAMS"
  echo "Resultado:       ${RES:-ver coordinador.log}"
  echo
  grep -E "RESUMEN|FALLO|SEPARACIÓN:|Resultado del USV1" "$D/coordinador.log" | sed 's/^\[[A-Z]*\] \[[0-9.]*\] \[coordinador\]: /  /'
  echo
  [ -f "$D/telemetria_resumen.txt" ] && { sed -n '2,5p' "$D/telemetria_resumen.txt"; echo; }
  echo "Ficheros:"
  ls -1 "$D" | sed 's/^/  /'
  echo
  echo "Cámara: el vídeo y las imágenes a 2 Hz están en la Jetson. Descargar con:"
  echo "  DIR=$DIA bash ~/descargar_datos_usv1.sh"
} > "$D/resumen.txt"

# ---------- análisis automático (M4, M5, M6, separación, gráficas) ----------
if [ $ANALISIS -eq 1 ]; then
  if [ ! -f ~/analiza_mision.py ]; then
    echo "AVISO: falta ~/analiza_mision.py: sin análisis automático" | tee -a "$D/resumen.txt"
  elif ! python3 -c "import mcap_ros2, matplotlib, yaml" 2>/dev/null; then
    echo "AVISO: faltan librerías para el análisis: pip install --break-system-packages mcap mcap-ros2-support matplotlib pyyaml" \
      | tee -a "$D/resumen.txt"
  elif grep -q "Misión aceptada por el USV1" "$D/coordinador.log"; then
    M5CSV=$(ls "$D"/m5*.csv 2>/dev/null | head -1)
    python3 ~/analiza_mision.py --mision "$D/mision.yaml" --log "$D/coordinador.log" \
      $([ -d "$D/bag" ] && echo "--bag $D/bag") $([ -n "$M5CSV" ] && echo "--m5 $M5CSV") \
      --nombre "$PRUEBA" --salida "$D/analisis" > "$D/analisis_consola.txt" 2>&1
    if [ -f "$D/analisis/resumen_analisis.txt" ]; then
      { echo; echo "ANÁLISIS (analisis/resumen_analisis.txt)"
        grep -E "^  (USV1|USV2|Flota):|≤ 2 m|≤ 1 s|^SEPARACIÓN|CORTE" "$D/analisis/resumen_analisis.txt"
      } >> "$D/resumen.txt"
    else
      echo "AVISO: el análisis falló; ver analisis_consola.txt" | tee -a "$D/resumen.txt"
    fi
  else
    echo "La misión no llegó a empezar: no hay nada que analizar." >> "$D/resumen.txt"
  fi
fi
echo "=============================================================================="
cat "$D/resumen.txt"
echo "=============================================================================="
