#!/usr/bin/env python3
"""Medidor de la disponibilidad de los sensores del autopiloto (M2), Prueba 2 de la Seccion 3.4.1.

Se ejecuta en la base durante la mision continua (>= 30 min). Cada segundo comprueba, para cada sensor,
si ha llegado al menos un dato VALIDO:
  GPS      NavSatFix con fix (status >= 0) y posicion distinta de (0, 0)
  IMU      Imu con valores finitos y modulo de la aceleracion entre 5 y 15 m/s2 (gravedad presente)
  Bateria  BatteryState con tension finita y > 1 V (exige el modulo de potencia conectado)
Topicos: USV1 por DDS de ArduPilot (/ap/...), USV2 por MAVROS (/usv2/mavros/...). Se pueden cambiar con
--top-<vehiculo>-<sensor>. La camara se mide en la Jetson (camara_usv1, capturas.csv) para que un corte
del enlace no cuente como fallo del sensor; analiza_p2.py junta los dos registros.

Salida: <salida>.csv (una fila por segundo y sensor: mensajes recibidos y si hubo dato valido) y
<salida>.log (disponibilidad por sensor y por vehiculo).
Uso: python3 medidor_sensores.py --duracion 1800 --salida /tmp/sens [--sin-usv1] [--sin-usv2] [--nota ".."]
"""
import argparse
import csv
import math
import signal
import socket
import time
from datetime import datetime

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy
from rclpy.signals import SignalHandlerOptions
from sensor_msgs.msg import BatteryState, Imu, NavSatFix

QOS_BE = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT, history=HistoryPolicy.KEEP_LAST)

TOPICOS = {
    ('USV1', 'GPS'): '/ap/navsat',
    ('USV1', 'IMU'): '/ap/imu/experimental/data',
    ('USV1', 'BATERIA'): '/ap/battery',
    ('USV2', 'GPS'): '/usv2/mavros/global_position/raw/fix',
    ('USV2', 'IMU'): '/usv2/mavros/imu/data',
    ('USV2', 'BATERIA'): '/usv2/mavros/battery',
}
TIPOS = {'GPS': NavSatFix, 'IMU': Imu, 'BATERIA': BatteryState}


def valido(sensor, m):
    if sensor == 'GPS':
        return m.status.status >= 0 and not (abs(m.latitude) < 1e-6 and abs(m.longitude) < 1e-6)
    if sensor == 'IMU':
        a = m.linear_acceleration
        mod = math.sqrt(a.x ** 2 + a.y ** 2 + a.z ** 2)
        return all(math.isfinite(v) for v in (a.x, a.y, a.z)) and 5.0 <= mod <= 15.0
    if sensor == 'BATERIA':
        return math.isfinite(m.voltage) and m.voltage > 1.0
    return False


class Medidor(Node):
    def __init__(self, topicos):
        super().__init__('medidor_sensores')
        self.cont = {k: [0, 0] for k in topicos}          # mensajes y validos en el segundo en curso
        self.total = {k: [0, 0] for k in topicos}         # segundos con mensajes y con dato valido
        self.vistos = {k: False for k in topicos}
        for k, top in topicos.items():
            self.create_subscription(TIPOS[k[1]], top, lambda m, k=k: self.cb(k, m), QOS_BE)

    def cb(self, k, m):
        self.vistos[k] = True
        self.cont[k][0] += 1
        if valido(k[1], m):
            self.cont[k][1] += 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--duracion', type=float, default=1800.0)
    ap.add_argument('--salida', default='/tmp/sens')
    ap.add_argument('--nota', default='')
    ap.add_argument('--sin-usv1', action='store_true')
    ap.add_argument('--sin-usv2', action='store_true')
    for (v, s), t in TOPICOS.items():
        ap.add_argument(f'--top-{v.lower()}-{s.lower()}', default=t)
    a = ap.parse_args()
    topicos = {(v, s): getattr(a, f'top_{v.lower()}_{s.lower()}') for (v, s) in TOPICOS
               if not (v == 'USV1' and a.sin_usv1) and not (v == 'USV2' and a.sin_usv2)}

    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    n = Medidor(topicos)
    seguir = {'v': True}
    signal.signal(signal.SIGINT, lambda *_: seguir.__setitem__('v', False))
    inicio = datetime.now()
    print(f'== Disponibilidad de sensores (M2): {a.duracion:.0f} s, ventanas de 1 s ==')
    print('   Esperando 5 s a que se establezcan las suscripciones...', flush=True)
    fin = time.monotonic() + 5.0
    while time.monotonic() < fin:
        rclpy.spin_once(n, timeout_sec=0.05)
    for k in n.cont:
        n.cont[k] = [0, 0]
    for k, top in topicos.items():
        print(f'   {k[0]} {k[1]:<8} {top:<42} {"recibiendo" if n.vistos[k] else "SIN DATOS (¿tópico?)"}',
              flush=True)

    f = open(a.salida + '.csv', 'w', newline='')
    w = csv.writer(f)
    w.writerow(['t_epoch', 'hora', 'segundo', 'vehiculo', 'sensor', 'mensajes', 'valido'])
    t0 = time.monotonic()
    sig = t0 + 1.0
    seg = 0
    while seguir['v'] and time.monotonic() - t0 < a.duracion:
        rclpy.spin_once(n, timeout_sec=0.01)
        if time.monotonic() < sig:
            continue
        sig += 1.0
        seg += 1
        hora = datetime.now().strftime('%H:%M:%S')
        for k in topicos:
            msgs, val = n.cont[k]
            n.total[k][0] += int(msgs > 0)
            n.total[k][1] += int(val > 0)
            w.writerow([f'{time.time():.3f}', hora, seg, k[0], k[1], msgs, int(val > 0)])
            n.cont[k] = [0, 0]
        if seg % 60 == 0:
            f.flush()
            res = '  '.join(f'{k[0]}-{k[1]} {100.0 * n.total[k][1] / seg:.0f} %' for k in topicos)
            print(f'   [{seg // 60:3d} min] {res}', flush=True)
    f.close()

    L = ['=' * 78, 'DISPONIBILIDAD DE LOS SENSORES DEL AUTOPILOTO (M2) — Prueba 2, Sección 3.4.1', '=' * 78,
         f'Inicio:   {inicio:%Y-%m-%d %H:%M:%S}   duración: {seg} s   equipo: {socket.gethostname()}',
         f'Nota:     {a.nota or "-"}',
         'Muestra: ventana de 1 s por sensor; disponible = al menos un dato válido en la ventana.', '',
         f'{"Vehículo":<9}{"Sensor":<9}{"Con datos":>11}{"Válidos":>10}{"Disponib.":>11}  Tópico']
    for v in ('USV1', 'USV2'):
        ks = [k for k in topicos if k[0] == v]
        if not ks:
            continue
        for k in ks:
            d = 100.0 * n.total[k][1] / seg if seg else 0.0
            L.append(f'{v:<9}{k[1]:<9}{n.total[k][0]:>11}{n.total[k][1]:>10}{d:>10.1f} %  {topicos[k]}')
        dv = 100.0 * sum(n.total[k][1] for k in ks) / (seg * len(ks)) if seg else 0.0
        L.append(f'{"":<9}{"TOTAL":<9}{"":>21}{dv:>10.1f} %')
    dg = 100.0 * sum(t[1] for t in n.total.values()) / (seg * len(topicos)) if seg else 0.0
    L += ['', f'Disponibilidad global de los sensores del autopiloto: {dg:.1f} % '
              f'(criterio M2: ≥ 90 %; la cámara se añade con analiza_p2.py)',
          f'Registro por segundo: {a.salida.split("/")[-1]}.csv']
    with open(a.salida + '.log', 'w') as fl:
        fl.write('\n'.join(L) + '\n')
    print('\n' + '\n'.join(L), flush=True)
    n.destroy_node()
    rclpy.try_shutdown()


if __name__ == '__main__':
    main()
