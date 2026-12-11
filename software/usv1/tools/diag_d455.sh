#!/bin/bash
# Diagnóstico de la D455. Ejecutar DENTRO de usv1_jazzy:  bash /root/usv1_shared/diag_d455.sh
echo "== 1. ¿Ve el contenedor la D455 en el bus USB (sysfs)? =="
for d in /sys/bus/usb/devices/*; do
  [ -f "$d/idVendor" ] && [ "$(cat $d/idVendor)" = "8086" ] && \
    echo "   [OK] $(cat $d/product 2>/dev/null) (8086:$(cat $d/idProduct)) velocidad $(cat $d/speed) Mb/s, bus $(cat $d/busnum) disp. $(cat $d/devnum)"
done
echo "== 2. ¿Tiene el contenedor los nodos /dev/bus/usb? =="
[ -d /dev/bus/usb ] && echo "   [OK] /dev/bus/usb existe ($(ls /dev/bus/usb | wc -l) buses)" || echo "   [NO] /dev/bus/usb NO existe en el contenedor"
echo "== 3. ¿Hay /dev/video*? =="
ls /dev/video* 2>/dev/null | sed 's/^/   /' || echo "   [NO] ningún /dev/video*"
echo "== 4. ¿Es privilegiado? =="
grep -q "CapEff:.*3fffffffff\|CapEff:.*1ffffffffff\|CapEff:.*ffffffffff" /proc/self/status && echo "   [SÍ] privilegiado" || echo "   [NO] sin privilegios completos ($(grep CapEff /proc/self/status))"
echo "== 5. ¿Cómo se montó /dev? =="
mount | grep " /dev " | sed 's/^/   /'
echo "== 6. librealsense =="
RS=$(ls /opt/ros/jazzy/bin/rs-enumerate-devices 2>/dev/null || command -v rs-enumerate-devices)
[ -n "$RS" ] && timeout 15 "$RS" -s 2>&1 | head -15 | sed 's/^/   /' || echo "   (rs-enumerate-devices no disponible)"
