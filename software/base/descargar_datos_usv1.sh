#!/bin/bash
# Descarga a la base los datos de la cámara del USV1 (vídeo, imágenes a 1 Hz, capturas.csv, resumen.json).
# Se ejecuta en WSL al terminar la misión o la prueba. Usa rsync si está disponible (reanuda si se corta).
# Uso:  [DIR=~/pruebas_campo] bash ~/descargar_datos_usv1.sh            (la última sesión)
#       [DIR=~/pruebas_campo] bash ~/descargar_datos_usv1.sh todas      (todas las sesiones)
DIR=${DIR:-~/pruebas_banco}
JETSON=diego@10.42.0.20
ORIGEN='~/usv1_shared/datos_camara'
mkdir -p "$DIR/camara_usv1"
if [ "$1" = "todas" ]; then
  SES="*"
else
  SES=$(ssh $JETSON "ls -t $ORIGEN | head -1")
  [ -n "$SES" ] || { echo "ERROR: no hay sesiones en la Jetson ($ORIGEN)"; exit 1; }
fi
echo "Descargando $SES desde la Jetson..."
if command -v rsync >/dev/null && ssh $JETSON "command -v rsync" >/dev/null; then
  rsync -av --partial "$JETSON:$ORIGEN/$SES" "$DIR/camara_usv1/"
else
  scp -r "$JETSON:$ORIGEN/$SES" "$DIR/camara_usv1/"
fi
echo "Datos en $DIR/camara_usv1/"
