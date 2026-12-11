#!/usr/bin/env python3
"""Nodo de eco del USV1 para medir M5 (Seccion 4.5.4): devuelve sin modificar cada mensaje recibido
en /usv1/latencia/ping por /usv1/latencia/pong. La base calcula el RTT con su propio reloj.
Uso (dentro de usv1_jazzy):  bash /root/usv1_shared/lanza_eco_usv1.sh
"""
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy
from std_msgs.msg import Header

QOS = QoSProfile(depth=10, reliability=ReliabilityPolicy.RELIABLE, history=HistoryPolicy.KEEP_LAST)


class Eco(Node):
    def __init__(self):
        super().__init__('eco_usv1')
        self.pub = self.create_publisher(Header, '/usv1/latencia/pong', QOS)
        self.create_subscription(Header, '/usv1/latencia/ping', self.pub.publish, QOS)
        self.get_logger().info('Eco del USV1 activo: /usv1/latencia/ping -> /usv1/latencia/pong')


def main():
    rclpy.init()
    n = Eco()
    try:
        rclpy.spin(n)
    except KeyboardInterrupt:
        pass
    finally:
        n.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
