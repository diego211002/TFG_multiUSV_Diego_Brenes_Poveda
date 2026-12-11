#!/usr/bin/env python3
"""Simulador de mision_usv1 para probar el coordinador en banco, sin GPS ni navegacion real.

Ofrece el mismo servidor de accion /usv1/mision: avanza un waypoint cada `seg_por_wp` s publicando
feedback NAVEGANDO (distancia decreciente) y, en el waypoint `wp_obstaculo` (indice desde 0; -1 para
desactivar), simula un obstaculo: PARADA_OBSTACULO durante `seg_parada` s y despues DESVIO hacia un
punto a 8 m al este durante `seg_por_wp` s, antes de continuar. No envia ninguna orden al Pixhawk 1.
IMPORTANTE: no ejecutar a la vez que el mision_usv1 real (mismo nombre de accion).

Uso (en la base):  python3 sim_mision_usv1.py [--ros-args -p seg_por_wp:=6.0 -p wp_obstaculo:=1]
"""
import math
import time

import rclpy
from rclpy.action import ActionServer, CancelResponse, GoalResponse
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from geographic_msgs.msg import GeoPoint
from usv_interfaces.action import Mision


class SimMision(Node):
    def __init__(self):
        super().__init__('sim_mision_usv1')
        self.declare_parameter('seg_por_wp', 6.0)
        self.declare_parameter('seg_parada', 5.0)
        self.declare_parameter('wp_obstaculo', 1)
        self.declare_parameter('fallar_en_wp', -1)     # simula un aborto del USV1 en ese waypoint
        cb = ReentrantCallbackGroup()
        ActionServer(self, Mision, '/usv1/mision', execute_callback=self.ejecutar,
                     goal_callback=lambda g: GoalResponse.ACCEPT,
                     cancel_callback=lambda g: CancelResponse.ACCEPT, callback_group=cb)
        self.get_logger().info('SIMULADOR de /usv1/mision listo (no mueve el vehículo real)')

    def ejecutar(self, gh):
        P = lambda n: self.get_parameter(n).value
        wps = gh.request.waypoints
        fb = Mision.Feedback()
        desvios = 0
        self.get_logger().info(f'[SIM] Misión recibida: {len(wps)} waypoints')

        def fase(estado, i, seg, d0):
            t0 = time.monotonic()
            while time.monotonic() - t0 < seg:
                if gh.is_cancel_requested:
                    return False
                fb.indice_actual, fb.estado = i, estado
                fb.distancia_m = float(max(0.0, d0 * (1 - (time.monotonic() - t0) / seg)))
                gh.publish_feedback(fb)
                time.sleep(0.2)
            return True

        for i in range(len(wps)):
            if i == P('fallar_en_wp'):
                gh.abort()
                return self.resultado(False, i, desvios, f'[SIM] fallo simulado en el waypoint {i + 1}')
            if i == P('wp_obstaculo'):
                if not fase('NAVEGANDO', i, P('seg_por_wp') / 2, 12.0):
                    return self.cancelada(gh, i, desvios)
                self.get_logger().info(f'[SIM] Obstáculo simulado hacia el waypoint {i + 1}')
                if not fase('PARADA_OBSTACULO', i, P('seg_parada'), 6.0):
                    return self.cancelada(gh, i, desvios)
                lat = wps[i].latitude
                lon = wps[i].longitude + 8.0 / (111320.0 * math.cos(math.radians(lat)))
                fb.punto_desvio = GeoPoint(latitude=lat, longitude=lon, altitude=0.0)
                desvios += 1
                if not fase('DESVIO', i, P('seg_por_wp'), 8.0):
                    return self.cancelada(gh, i, desvios)
                fb.punto_desvio = GeoPoint()
            if not fase('NAVEGANDO', i, P('seg_por_wp'), 12.0):
                return self.cancelada(gh, i, desvios)
            self.get_logger().info(f'[SIM] Waypoint {i + 1}/{len(wps)} alcanzado')
        fb.indice_actual, fb.estado, fb.distancia_m = len(wps), 'NAVEGANDO', 0.0
        gh.publish_feedback(fb)
        gh.succeed()
        return self.resultado(True, len(wps), desvios, f'[SIM] misión completada: {len(wps)} waypoints')

    def cancelada(self, gh, i, desvios):
        gh.canceled()
        return self.resultado(False, i, desvios, '[SIM] misión cancelada')

    def resultado(self, exito, n, desvios, msg):
        r = Mision.Result()
        r.exito, r.waypoints_completados, r.desvios_realizados, r.mensaje = exito, n, desvios, msg
        self.get_logger().info(msg)
        return r


def main():
    rclpy.init()
    n = SimMision()
    ex = MultiThreadedExecutor(num_threads=3)
    ex.add_node(n)
    try:
        ex.spin()
    except KeyboardInterrupt:
        pass
    finally:
        n.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
