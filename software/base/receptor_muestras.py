#!/usr/bin/env python3
"""Receptor en la base de las muestras de la camara del USV1 (/usv1/camara/muestra, una cada 20 s).
Guarda cada imagen en <salida>/ con la hora de captura y escribe muestras.csv con la hora de captura,
la de recepcion, el retardo (relojes de la Jetson y de la base: solo orientativo) y la posicion del USV1
en la base (/ap/navsat) al recibirla. Ctrl+C termina.
Uso: python3 receptor_muestras.py --salida /tmp/muestras
"""
import argparse
import csv
import os
import signal
import time
from datetime import datetime

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy
from rclpy.signals import SignalHandlerOptions
from sensor_msgs.msg import CompressedImage, NavSatFix

QOS_REL = QoSProfile(depth=5, reliability=ReliabilityPolicy.RELIABLE, history=HistoryPolicy.KEEP_LAST)
QOS_BE = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT, history=HistoryPolicy.KEEP_LAST)


class Receptor(Node):
    def __init__(self, salida):
        super().__init__('receptor_muestras')
        self.salida = salida
        os.makedirs(salida, exist_ok=True)
        self.f = open(os.path.join(salida, 'muestras.csv'), 'w', newline='')
        self.w = csv.writer(self.f)
        self.w.writerow(['n', 'hora_captura', 'hora_recepcion', 'retardo_s', 'kb', 'lat', 'lon', 'archivo'])
        self.n = 0
        self.fix = None
        self.create_subscription(CompressedImage, '/usv1/camara/muestra', self.cb, QOS_REL)
        self.create_subscription(NavSatFix, '/ap/navsat', lambda m: setattr(self, 'fix', m), QOS_BE)

    def cb(self, m):
        t = time.time()
        st = m.header.stamp.sec + m.header.stamp.nanosec * 1e-9
        self.n += 1
        archivo = f'muestra_{self.n:04d}_{datetime.fromtimestamp(st).strftime("%H%M%S")}.jpg'
        with open(os.path.join(self.salida, archivo), 'wb') as f:
            f.write(bytes(m.data))
        lat = f'{self.fix.latitude:.7f}' if self.fix else ''
        lon = f'{self.fix.longitude:.7f}' if self.fix else ''
        self.w.writerow([self.n, datetime.fromtimestamp(st).strftime('%H:%M:%S'),
                         datetime.fromtimestamp(t).strftime('%H:%M:%S'), f'{t - st:.2f}',
                         f'{len(m.data) / 1024:.0f}', lat, lon, archivo])
        self.f.flush()
        print(f'   Muestra {self.n}: capturada {datetime.fromtimestamp(st):%H:%M:%S}, '
              f'{len(m.data) / 1024:.0f} KB, recibida {t - st:.1f} s después -> {archivo}', flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--salida', default='/tmp/muestras')
    a = ap.parse_args()
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    n = Receptor(a.salida)
    seguir = {'v': True}
    signal.signal(signal.SIGINT, lambda *_: seguir.__setitem__('v', False))
    print('== Receptor de muestras de la cámara del USV1 (Ctrl+C para terminar) ==', flush=True)
    while seguir['v']:
        rclpy.spin_once(n, timeout_sec=0.2)
    n.f.close()
    print(f'\n{n.n} muestras recibidas.', flush=True)
    n.destroy_node()
    rclpy.try_shutdown()


if __name__ == '__main__':
    main()
