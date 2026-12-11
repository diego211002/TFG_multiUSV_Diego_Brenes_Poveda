#!/usr/bin/env python3
"""Ayudante de mavros_usv2.sh: espera a que MAVROS conecte con el Pixhawk 2, comprueba que el
autopiloto acepta comandos (COMMAND_ACK a MAV_CMD_REQUEST_MESSAGE, sin efecto) y fija la tasa
MAVLink, verificandola con la frecuencia real de /usv2/mavros/global_position/global.
Uso: python3 ayudante_mavros_usv2.py <tasa_hz>
"""
import sys
import time

import rclpy
from rclpy.qos import qos_profile_sensor_data
from mavros_msgs.msg import State
from mavros_msgs.srv import CommandLong, StreamRate
from sensor_msgs.msg import NavSatFix

TASA = int(sys.argv[1]) if len(sys.argv) > 1 else 10
P = '[mavros_usv2.sh]'


def esperar(nodo, fut, t):
    fin = time.time() + t
    while time.time() < fin and not fut.done():
        rclpy.spin_once(nodo, timeout_sec=0.05)
    return fut.result() if fut.done() else None


def main():
    rclpy.init()
    n = rclpy.create_node('ayudante_mavros_usv2')
    st = {'con': False}
    cnt = {'gps': 0}
    n.create_subscription(State, '/usv2/mavros/state', lambda m: st.__setitem__('con', m.connected),
                          qos_profile_sensor_data)
    n.create_subscription(NavSatFix, '/usv2/mavros/global_position/global',
                          lambda m: cnt.__setitem__('gps', cnt['gps'] + 1), qos_profile_sensor_data)
    cmd = n.create_client(CommandLong, '/usv2/mavros/cmd/command')
    tasa = n.create_client(StreamRate, '/usv2/mavros/set_stream_rate')

    t0 = time.time()
    while time.time() - t0 < 90 and not st['con']:
        rclpy.spin_once(n, timeout_sec=0.1)
    if not st['con']:
        print(f'{P} AVISO: MAVROS no conectó con el Pixhawk 2 en 90 s', flush=True)
        return
    print(f'{P} MAVROS conectado ({time.time() - t0:.1f} s)', flush=True)

    ack = False
    t1 = time.time()
    while time.time() - t1 < 60 and not ack:
        if cmd.wait_for_service(timeout_sec=2.0):
            r = CommandLong.Request()
            r.broadcast, r.command, r.param1 = False, 512, 1.0
            res = esperar(n, cmd.call_async(r), 5.0)
            ack = res is not None and res.success
        if not ack:
            time.sleep(1.0)
    if not ack:
        print(f'{P} AVISO: el autopiloto no confirmó comandos (COMMAND_ACK) en 60 s', flush=True)
        return
    print(f'{P} Autopiloto aceptando comandos (COMMAND_ACK recibido)', flush=True)

    for intento in range(1, 4):
        if tasa.wait_for_service(timeout_sec=5.0):
            r = StreamRate.Request()
            r.stream_id, r.message_rate, r.on_off = 0, TASA, True
            esperar(n, tasa.call_async(r), 5.0)
        time.sleep(1.0)
        cnt['gps'] = 0
        t2 = time.time()
        while time.time() - t2 < 5.0:
            rclpy.spin_once(n, timeout_sec=0.05)
        hz = cnt['gps'] / 5.0
        if hz >= 0.5 * TASA:
            print(f'{P} Tasa MAVLink fijada: global_position/global a {hz:.1f} Hz (pedidos {TASA} Hz). '
                  f'USV2 LISTO', flush=True)
            return
        print(f'{P} Tasa medida {hz:.1f} Hz tras el intento {intento}: se vuelve a pedir', flush=True)
    print(f'{P} AVISO: no se pudo verificar la tasa MAVLink de {TASA} Hz', flush=True)


if __name__ == '__main__':
    main()
