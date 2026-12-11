#!/usr/bin/env python3
"""Medidor de M5 (latencia de los mensajes de coordinacion base - USV), segun la Seccion 4.5.4.

  USV1: cada `periodo` s se publica en /usv1/latencia/ping un std_msgs/Header con la marca de tiempo
        de la base y el numero de secuencia (frame_id). El nodo eco_usv1 de la Jetson lo devuelve por
        /usv1/latencia/pong y se calcula RTT = t_recepcion - t_envio con el reloj de la base.
        Un ping sin respuesta en `timeout_ping` s cuenta como perdido.
  USV2: cada `periodo` s se toma la ultima muestra de /usv2/mavros/timesync_status (round_trip_time_ms,
        TIMESYNC de MAVLink medido por MAVROS). Si no llega ninguna muestra nueva en el periodo, cuenta
        como perdida.
  Latencia en un sentido = RTT / 2 (sin sincronizar relojes). Criterio (Tabla 3.2, M5): >= 90 % de
  las muestras con latencia <= 1 s (valor ideal <= 0,8 s).

Uso: python3 medidor_m5.py --duracion 120 --salida /tmp/m5 [--nota "..."] [--sin-usv1] [--sin-usv2]
"""
import argparse
import csv
import signal
import socket
import statistics
import time
from datetime import datetime

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy, qos_profile_sensor_data
from rclpy.signals import SignalHandlerOptions
from std_msgs.msg import Header
from mavros_msgs.msg import TimesyncStatus

QOS = QoSProfile(depth=10, reliability=ReliabilityPolicy.RELIABLE, history=HistoryPolicy.KEEP_LAST)


class Medidor(Node):
    def __init__(self, usv1, usv2):
        super().__init__('medidor_m5')
        self.usv1, self.usv2 = usv1, usv2
        self.enviados = {}          # seq -> (t_envio_monotonic, hora)
        self.muestras = []          # filas del CSV
        self.ult_ts = None          # (instante, rtt_ms)
        self.t_ult_tomada = 0.0
        if usv1:
            self.pub = self.create_publisher(Header, '/usv1/latencia/ping', QOS)
            self.create_subscription(Header, '/usv1/latencia/pong', self.cb_pong, QOS)
        if usv2:
            self.create_subscription(TimesyncStatus, '/usv2/mavros/timesync_status', self.cb_ts,
                                     qos_profile_sensor_data)
        self.seq = 0

    def cb_pong(self, m):
        ahora = time.monotonic()
        try:
            seq = int(m.frame_id)
        except ValueError:
            return
        if seq in self.enviados:
            t0, hora = self.enviados.pop(seq)
            rtt = (ahora - t0) * 1000.0
            self.muestras.append({'vehiculo': 'USV1', 'seq': seq, 'hora': hora, 'rtt_ms': round(rtt, 2),
                                  'latencia_ms': round(rtt / 2, 2), 'perdida': False})

    def cb_ts(self, m):
        self.ult_ts = (time.monotonic(), float(m.round_trip_time_ms))

    def tick(self, timeout_ping, periodo):
        ahora = time.monotonic()
        hora = datetime.now().strftime('%H:%M:%S.%f')[:-3]
        if self.usv1:
            h = Header()
            h.stamp = self.get_clock().now().to_msg()
            h.frame_id = str(self.seq)
            self.enviados[self.seq] = (ahora, hora)
            self.pub.publish(h)
            self.seq += 1
            for s, (t0, hr) in list(self.enviados.items()):
                if ahora - t0 > timeout_ping:
                    del self.enviados[s]
                    self.muestras.append({'vehiculo': 'USV1', 'seq': s, 'hora': hr, 'rtt_ms': None,
                                          'latencia_ms': None, 'perdida': True})
        if self.usv2:
            if self.ult_ts and self.ult_ts[0] > self.t_ult_tomada:
                rtt = self.ult_ts[1]
                self.muestras.append({'vehiculo': 'USV2', 'seq': self.seq, 'hora': hora, 'rtt_ms': round(rtt, 2),
                                      'latencia_ms': round(rtt / 2, 2), 'perdida': False})
                self.t_ult_tomada = self.ult_ts[0]
            elif self.t_ult_tomada > 0 or ahora - self.t0 > 5:
                self.muestras.append({'vehiculo': 'USV2', 'seq': self.seq, 'hora': hora, 'rtt_ms': None,
                                      'latencia_ms': None, 'perdida': True})


def est(v):
    if not v:
        return None
    s = sorted(v)
    n = len(s)
    pct = lambda q: s[min(n - 1, int(round(q * (n - 1))))]
    jit = sum(abs(b - a) for a, b in zip(v[:-1], v[1:])) / (n - 1) if n > 1 else 0.0
    return {'n': n, 'media': statistics.mean(s), 'desv': statistics.pstdev(s), 'min': s[0],
            'p50': pct(0.5), 'p95': pct(0.95), 'max': s[-1], 'jit': jit}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--duracion', type=float, default=120.0)
    ap.add_argument('--periodo', type=float, default=1.0)
    ap.add_argument('--timeout-ping', type=float, default=5.0)
    ap.add_argument('--salida', default='/tmp/m5')
    ap.add_argument('--nota', default='')
    ap.add_argument('--sin-usv1', action='store_true')
    ap.add_argument('--sin-usv2', action='store_true')
    a = ap.parse_args()

    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    m = Medidor(not a.sin_usv1, not a.sin_usv2)
    seguir = {'v': True}
    signal.signal(signal.SIGINT, lambda *_: seguir.__setitem__('v', False))
    signal.signal(signal.SIGTERM, lambda *_: seguir.__setitem__('v', False))
    inicio = datetime.now()
    print(f'== Medición de M5: {a.duracion:.0f} s, una muestra cada {a.periodo:.1f} s por vehículo ==', flush=True)
    print('   Esperando 3 s a que se establezcan las suscripciones...', flush=True)
    fin_esp = time.monotonic() + 3.0
    while time.monotonic() < fin_esp:
        rclpy.spin_once(m, timeout_sec=0.05)
    m.t0 = time.monotonic()
    sig = m.t0
    ult_aviso = m.t0
    while seguir['v'] and time.monotonic() - m.t0 < a.duracion:
        if time.monotonic() >= sig:
            m.tick(a.timeout_ping, a.periodo)
            sig += a.periodo
        rclpy.spin_once(m, timeout_sec=0.01)
        if time.monotonic() - ult_aviso >= 30:
            ult_aviso = time.monotonic()
            r1 = sum(1 for x in m.muestras if x['vehiculo'] == 'USV1' and not x['perdida'])
            r2 = sum(1 for x in m.muestras if x['vehiculo'] == 'USV2' and not x['perdida'])
            print(f'   [t={time.monotonic() - m.t0:4.0f} s] muestras válidas: USV1 {r1}, USV2 {r2}', flush=True)
    # Recoger los pongs que aun esten en camino
    fin = time.monotonic() + a.timeout_ping
    while m.enviados and time.monotonic() < fin:
        rclpy.spin_once(m, timeout_sec=0.05)
    for s, (t0, hr) in list(m.enviados.items()):
        m.muestras.append({'vehiculo': 'USV1', 'seq': s, 'hora': hr, 'rtt_ms': None, 'latencia_ms': None,
                           'perdida': True})
    dur = time.monotonic() - m.t0

    with open(a.salida + '.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['vehiculo', 'seq', 'hora', 'rtt_ms', 'latencia_ms', 'perdida'])
        w.writeheader()
        w.writerows(sorted(m.muestras, key=lambda x: (x['vehiculo'], x['hora'])))

    L = ['=' * 78, 'MEDICIÓN DE M5: LATENCIA DE LOS MENSAJES DE COORDINACIÓN BASE – USV', '=' * 78,
         f'Inicio:     {inicio:%Y-%m-%d %H:%M:%S}   duración: {dur:.0f} s',
         f'Equipo:     {socket.gethostname()}', f'Nota:       {a.nota or "-"}', '',
         'MÉTODO (Sección 4.5.4)',
         '  USV1: mensaje cada 1 s de la base a la Jetson (/usv1/latencia/ping), devuelto por el nodo de eco',
         '        (/usv1/latencia/pong). RTT medido con el reloj de la base. Ping sin respuesta en '
         f'{a.timeout_ping:.0f} s = perdido.',
         '  USV2: RTT de TIMESYNC de MAVLink medido por MAVROS (/usv2/mavros/timesync_status), muestreado',
         '        cada 1 s. Sin muestra nueva en el periodo = perdida.',
         '  Latencia en un sentido = RTT / 2 (sin sincronización de relojes).',
         '  Criterio (Tabla 3.2, M5): ≥ 90 % de las muestras con latencia ≤ 1 s; valor ideal ≤ 0,8 s.', '',
         'RESULTADOS']
    for v in ('USV1', 'USV2'):
        mv = [x for x in m.muestras if x['vehiculo'] == v]
        if not mv:
            continue
        val = [x['latencia_ms'] for x in sorted(mv, key=lambda x: x['hora']) if not x['perdida']]
        n, nv = len(mv), len(val)
        perd = (n - nv) * 100.0 / n if n else 0.0
        le1 = sum(1 for x in val if x <= 1000.0) * 100.0 / n if n else 0.0
        le08 = sum(1 for x in val if x <= 800.0) * 100.0 / n if n else 0.0
        e = est(val)
        veredicto = ('CUMPLE el ideal' if le08 >= 90 else 'CUMPLE el marginal' if le1 >= 90 else 'NO CUMPLE')
        L.append(f'  {v}: muestras {n}, válidas {nv}, perdidas {n - nv} ({perd:.2f} %)')
        L.append(f'    Latencia ≤ 1 s: {le1:.1f} % · ≤ 0,8 s: {le08:.1f} %  -> {veredicto}  '
                 f'(las perdidas cuentan como fuera de plazo)')
        if e:
            L.append(f'    Latencia [ms]: media {e["media"]:.1f}  desv {e["desv"]:.1f}  mín {e["min"]:.1f}  '
                     f'mediana {e["p50"]:.1f}  p95 {e["p95"]:.1f}  máx {e["max"]:.1f}  jitter {e["jit"]:.1f}')
        L.append('')
    L.append(f'Registro por muestra: {a.salida.split("/")[-1]}.csv')
    with open(a.salida + '.log', 'w') as f:
        f.write('\n'.join(L) + '\n')
    print('\n'.join(L), flush=True)
    m.destroy_node()
    rclpy.try_shutdown()


if __name__ == '__main__':
    main()
