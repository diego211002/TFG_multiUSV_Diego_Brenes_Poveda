#!/bin/bash
# Lanza el contenedor del USV1 con todos sus nodos (lo ejecuta el servicio usv1 al encender la Jetson).
# Mismas opciones que run_jazzy.sh, pero sin terminal: dentro ejecuta servicios_usv1.sh.
NOMBRE=usv1_jazzy
IMAGEN=usv1_jazzy_dds
SERVIDOR=10.42.0.10:11811
COMPARTIDA=/home/diego/usv1_shared
docker rm -f $NOMBRE >/dev/null 2>&1
exec docker run --rm --name $NOMBRE \
    --net=host \
    --privileged \
    -v /dev:/dev \
    --security-opt seccomp=unconfined \
    --env ROS_DISCOVERY_SERVER=$SERVIDOR \
    --env ROS_SUPER_CLIENT=True \
    --mount type=bind,source=$COMPARTIDA,target=/root/usv1_shared \
    $IMAGEN bash /root/usv1_shared/servicios_usv1.sh
