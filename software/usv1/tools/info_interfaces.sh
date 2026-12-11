#!/bin/bash
# Recoge las interfaces de ArduPilot que usara mision_usv1 y el contenido del workspace.
# Se ejecuta DENTRO de usv1_jazzy:  bash /root/usv1_shared/info_interfaces.sh
# Resultado: /root/usv1_shared/info_interfaces.log  (~/usv1_shared/ en la Jetson)
SAL=/root/usv1_shared/info_interfaces.log
source /opt/ros/jazzy/setup.bash
source /root/ws_usv/install/setup.bash
{
  echo "### $(date '+%F %T')  ROS_DISTRO=$ROS_DISTRO  ROS_DISCOVERY_SERVER=$ROS_DISCOVERY_SERVER"
  for t in msg/GlobalPosition msg/Status srv/ModeSwitch srv/ArmMotors; do
    echo; echo "===== ardupilot_msgs/$t"
    ros2 interface show ardupilot_msgs/$t
  done
  echo; echo "===== ros2 topic info /ap/cmd_gps_pose -v"
  ros2 topic info /ap/cmd_gps_pose -v --no-daemon 2>&1 | head -30
  echo; echo "===== ros2 topic list (/ap)"
  ros2 topic list --no-daemon --spin-time 5 2>&1 | grep /ap/
  echo; echo "===== ls /root/ws_usv/src"
  ls -la /root/ws_usv/src
  echo; echo "===== python3 / rclpy"
  python3 --version
  python3 -c "import rclpy, ardupilot_msgs.msg, usv_interfaces.action; print('rclpy, ardupilot_msgs y usv_interfaces: OK')"
} > "$SAL" 2>&1
echo "Hecho. Resultado en $SAL ($(wc -l < "$SAL") líneas)"
