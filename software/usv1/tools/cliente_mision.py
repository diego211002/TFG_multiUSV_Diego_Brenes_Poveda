#!/usr/bin/env python3
"""Cliente de prueba de /usv1/mision: lee los waypoints de un YAML, envia la mision y muestra
el feedback y el resultado. Ctrl+C cancela la mision.

Uso (dentro de usv1_jazzy):
  python3 /root/usv1_shared/cliente_mision.py /root/usv1_shared/mision_prueba.yaml
Formato del YAML:
  radio_aceptacion: 3.0
  waypoints:
    - [37.0000000, -6.0000000]
"""
import sys
import time

import yaml
import rclpy
from rclpy.action import ActionClient
from rclpy.node import Node
from geographic_msgs.msg import GeoPoint
from usv_interfaces.action import Mision


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    with open(sys.argv[1]) as f:
        cfg = yaml.safe_load(f)
    rclpy.init()
    nodo = Node('cliente_mision')
    cli = ActionClient(nodo, Mision, '/usv1/mision')
    print('Esperando el servidor /usv1/mision...')
    if not cli.wait_for_server(timeout_sec=30.0):
        print('No hay servidor /usv1/mision')
        return
    goal = Mision.Goal()
    goal.radio_aceptacion = float(cfg.get('radio_aceptacion', 3.0))
    goal.waypoints = [GeoPoint(latitude=float(a), longitude=float(b), altitude=0.0) for a, b in cfg['waypoints']]
    ultimo = {'t': 0.0}

    def fb(m):
        f = m.feedback
        if time.monotonic() - ultimo['t'] > 1.0 or f.estado != 'NAVEGANDO':
            ultimo['t'] = time.monotonic()
            extra = (f' | desvío ({f.punto_desvio.latitude:.7f}, {f.punto_desvio.longitude:.7f})'
                     if f.estado == 'DESVIO' else '')
            print(f'  [{f.estado}] waypoint {f.indice_actual + 1}/{len(goal.waypoints)}: '
                  f'{f.distancia_m:.1f} m{extra}')

    print(f'Enviando misión: {len(goal.waypoints)} waypoints, radio {goal.radio_aceptacion:.1f} m')
    fut = cli.send_goal_async(goal, feedback_callback=fb)
    rclpy.spin_until_future_complete(nodo, fut)
    gh = fut.result()
    if not gh.accepted:
        print('Misión RECHAZADA por el servidor (¿servicios aún no listos o misión en curso?)')
        return
    print('Misión aceptada')
    res_fut = gh.get_result_async()
    try:
        rclpy.spin_until_future_complete(nodo, res_fut)
    except KeyboardInterrupt:
        print('\nCancelando la misión...')
        c = gh.cancel_goal_async()
        rclpy.spin_until_future_complete(nodo, c, timeout_sec=5.0)
        rclpy.spin_until_future_complete(nodo, res_fut, timeout_sec=10.0)
    if res_fut.done():
        r = res_fut.result().result
        print(f'RESULTADO: éxito={r.exito}  waypoints={r.waypoints_completados}  '
              f'desvíos={r.desvios_realizados}  "{r.mensaje}"')
    nodo.destroy_node()
    rclpy.try_shutdown()


if __name__ == '__main__':
    main()
