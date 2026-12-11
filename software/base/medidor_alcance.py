#!/usr/bin/env python3
"""Medidor de M8 (alcance del canal principal), Prueba 1 de la Seccion 3.4.2.

Un recorrido: el USV se aleja de la base en linea recta mientras este nodo, en la base, comprueba
cada segundo si el enlace responde y a que distancia esta el vehiculo.

  Enlace USV1: ping/pong con el nodo eco_usv1 de la Jetson (/usv1/latencia/ping -> /pong).
  Enlace USV2: llegada de muestras TIMESYNC de MAVROS (/usv2/mavros/timesync_status).
  Posicion:    USV1 /ap/navsat ; USV2 /usv2/mavros/global_position/global (sensor_msgs/NavSatFix).
               La posicion llega por el mismo enlace: la distancia en la perdida es la de la ultima
               posicion recibida cuando el enlace aun respondia.
  Base:        --base-lat/--base-lon, o la primera posicion valida recibida (USV junto a la base).

Perdida de enlace: `umbral` s seguidos (5 por defecto) sin ninguna respuesta. El alcance del recorrido
es la distancia a la base en la ultima respuesta antes de la primera perdida. Si no se pierde, el
resultado es ">= distancia maxima alcanzada con enlace".

Marcas: durante el recorrido, escribir un texto y pulsar Enter (p. ej. "-61 dBm parada 3") guarda una
MARCA con la hora, la distancia y el texto; sirve para anotar la senal de airOS en cada parada.
Enter sin texto guarda una marca vacia.

Uso: python3 medidor_alcance.py --vehiculo USV1 --duracion 900 --salida /tmp/m8 [--nota "..."]
                                [--base-lat 37.41 --base-lon -6.00] [--umbral 5]
"""
import argparse
import csv
import math
import select
import sys
import signal
import socket
import time
from datetime import datetime

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy, qos_profile_sensor_data
from rclpy.signals import SignalHandlerOptions
from std_msgs.msg import Header
from sensor_msgs.msg import NavSatFix

QOS = QoSProfile(depth=10, reliability=ReliabilityPolicy.RELIABLE, history=HistoryPolicy.KEEP_LAST)
R_TIERRA = 6371008.8


def distancia(lat1, lon1, lat2, lon2):
    """Distancia horizontal (haversine) en metros."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R_TIERRA * math.asin(math.sqrt(a))


def fix_valido(m):
    return m.status.status >= 0 and not (abs(m.latitude) < 1e-6 and abs(m.longitude) < 1e-6)


class Alcance(Node):
    def __init__(self, vehiculo, base):
        super().__init__('medidor_alcance')
        self.v = vehiculo
        self.base = base                 # (lat, lon) o None
        self.pos = None                  # ultima posicion valida (lat, lon)
        self.t_ok = None                 # instante de la ultima respuesta del enlace
        self.rtt = None
        self.pos_ok = None               # posicion en la ultima respuesta
        self.n_resp = 0
        self.enviados = {}
        self.seq = 0
        if vehiculo == 'USV1':
            self.pub = self.create_publisher(Header, '/usv1/latencia/ping', QOS)
            self.create_subscription(Header, '/usv1/latencia/pong', self.cb_pong, QOS)
            self.create_subscription(NavSatFix, '/ap/navsat', self.cb_pos, qos_profile_sensor_data)
        else:
            from mavros_msgs.msg import TimesyncStatus
            self.create_subscription(TimesyncStatus, '/usv2/mavros/timesync_status', self.cb_ts,
                                     qos_profile_sensor_data)
            self.create_subscription(NavSatFix, '/usv2/mavros/global_position/global', self.cb_pos,
                                     qos_profile_sensor_data)

    def respuesta(self, rtt_ms):
        self.t_ok = time.monotonic()
        self.rtt = rtt_ms
        self.n_resp += 1
        if self.pos:
            self.pos_ok = self.pos

    def cb_pong(self, m):
        try:
            seq = int(m.frame_id)
        except ValueError:
            return
        t0 = self.enviados.pop(seq, None)
        if t0 is not None:
            self.respuesta((time.monotonic() - t0) * 1000.0)

    def cb_ts(self, m):
        self.respuesta(float(m.round_trip_time_ms))

    def cb_pos(self, m):
        if not fix_valido(m):
            return
        self.pos = (m.latitude, m.longitude)
        if self.base is None:
            self.base = self.pos
            self.get_logger().info(f'Base tomada de la primera posición válida: {self.pos[0]:.7f}, {self.pos[1]:.7f}')

    def ping(self):
        if self.v != 'USV1':
            return
        h = Header()
        h.stamp = self.get_clock().now().to_msg()
        h.frame_id = str(self.seq)
        self.enviados[self.seq] = time.monotonic()
        self.pub.publish(h)
        self.seq += 1
        ahora = time.monotonic()
        for s in [s for s, t in self.enviados.items() if ahora - t > 10.0]:
            del self.enviados[s]

    def dist(self, p):
        return distancia(self.base[0], self.base[1], p[0], p[1]) if (p and self.base) else None


def fmt(x, d=1):
    return '-' if x is None else f'{x:.{d}f}'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--vehiculo', choices=['USV1', 'USV2'], default='USV1')
    ap.add_argument('--duracion', type=float, default=900.0)
    ap.add_argument('--umbral', type=float, default=5.0, help='s seguidos sin respuesta = enlace perdido')
    ap.add_argument('--base-lat', type=float)
    ap.add_argument('--base-lon', type=float)
    ap.add_argument('--salida', default='/tmp/m8')
    ap.add_argument('--nota', default='')
    a = ap.parse_args()
    base = (a.base_lat, a.base_lon) if a.base_lat is not None and a.base_lon is not None else None

    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    n = Alcance(a.vehiculo, base)
    seguir = {'v': True}
    signal.signal(signal.SIGINT, lambda *_: seguir.__setitem__('v', False))
    signal.signal(signal.SIGTERM, lambda *_: seguir.__setitem__('v', False))
    inicio = datetime.now()
    print(f'== Medición de M8 ({a.vehiculo}): hasta {a.duracion:.0f} s; pérdida = {a.umbral:.0f} s sin respuesta ==')
    print('   Escribe un texto + Enter para guardar una MARCA (p. ej. la señal de airOS en una parada).')
    print('   Ctrl+C termina el recorrido y guarda los resultados.\n', flush=True)

    filas, eventos, marca_pend = [], [], []
    perdido = False
    d_max_ok = 0.0
    alcance = None
    hubo_perdida = False
    t0 = time.monotonic()
    sig = t0
    while seguir['v'] and time.monotonic() - t0 < a.duracion:
        rclpy.spin_once(n, timeout_sec=0.01)
        if sys.stdin.isatty() and select.select([sys.stdin], [], [], 0)[0]:
            txt = sys.stdin.readline().strip()
            d_m = n.dist(n.pos)
            marca_pend.append(txt)
            eventos.append((datetime.now().strftime('%H:%M:%S'), time.monotonic() - t0, 'MARCA', d_m, txt))
            print(f'   ### MARCA guardada a {fmt(d_m)} m: {txt or "(sin texto)"}', flush=True)
        ahora = time.monotonic()
        if ahora < sig:
            continue
        sig += 1.0
        n.ping()
        t = ahora - t0
        sin_resp = (ahora - n.t_ok) if n.t_ok else t
        d_ok = n.dist(n.pos_ok)
        if d_ok is not None and not perdido:
            d_max_ok = max(d_max_ok, d_ok)
        if n.t_ok is None:
            estado = 'ESPERANDO'
        elif sin_resp >= a.umbral:
            estado = 'PERDIDO'
        elif sin_resp > 1.5:
            estado = 'SIN RESPUESTA'
        else:
            estado = 'OK'
        if estado == 'PERDIDO' and not perdido:
            perdido = True
            eventos.append((datetime.now().strftime('%H:%M:%S'), t, 'PÉRDIDA', d_ok, ''))
            if not hubo_perdida:
                hubo_perdida = True
                alcance = d_ok
            print(f'\n   >>> ENLACE PERDIDO a {fmt(d_ok)} m de la base (última respuesta hace {sin_resp:.0f} s)\n', flush=True)
        elif estado == 'OK' and perdido:
            perdido = False
            eventos.append((datetime.now().strftime('%H:%M:%S'), t, 'RECUPERACIÓN', d_ok, ''))
            print(f'\n   >>> ENLACE RECUPERADO a {fmt(d_ok)} m de la base\n', flush=True)
        d_act = n.dist(n.pos)
        rtt = n.rtt if estado == 'OK' else None
        filas.append({'t_epoch': f'{time.time():.3f}', 'hora': datetime.now().strftime('%H:%M:%S'),
                      't_s': round(t, 1), 'estado': estado, 'rtt_ms': fmt(rtt, 2) if rtt else '',
                      'lat': f'{n.pos[0]:.7f}' if n.pos else '', 'lon': f'{n.pos[1]:.7f}' if n.pos else '',
                      'dist_m': fmt(d_act) if d_act is not None else '', 's_sin_respuesta': round(sin_resp, 1),
                      'marca': ' | '.join(marca_pend)})
        marca_pend.clear()
        print(f'   t={t:5.0f} s   d={fmt(d_act):>7} m   RTT={fmt(rtt):>6} ms   {estado}', flush=True)
    dur = time.monotonic() - t0

    with open(a.salida + '.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0].keys()) if filas else ['t_epoch'])
        w.writeheader()
        w.writerows(filas)

    if hubo_perdida and alcance is None:
        res = ('SIN RESULTADO DE DISTANCIA: hubo pérdida de enlace, pero no había posición válida '
               '(¿sin fix de GPS?)')
    elif alcance is not None:
        res = f'ALCANCE DEL RECORRIDO: {alcance:.1f} m (distancia en la última respuesta antes de la primera pérdida)'
    elif n.t_ok is None:
        res = 'SIN RESULTADO: el enlace no respondió nunca (¿eco lanzado? ¿MAVROS conectado?)'
    else:
        res = f'SIN PÉRDIDA: ALCANCE ≥ {d_max_ok:.1f} m (distancia máxima alcanzada con enlace)'
    L = ['=' * 78, 'MEDICIÓN DE M8: ALCANCE DEL CANAL PRINCIPAL (Prueba 1, Sección 3.4.2)', '=' * 78,
         f'Inicio:     {inicio:%Y-%m-%d %H:%M:%S}   duración: {dur:.0f} s',
         f'Equipo:     {socket.gethostname()}   vehículo: {a.vehiculo}', f'Nota:       {a.nota or "-"}',
         f'Base:       {fmt(n.base[0], 7) if n.base else "-"}, {fmt(n.base[1], 7) if n.base else "-"}'
         f'  ({"indicada" if base else "primera posición válida del vehículo"})',
         f'Criterio de pérdida: {a.umbral:.0f} s seguidos sin respuesta. Criterio de aceptación (M8): '
         'alcance mínimo de los 3 recorridos ≥ 100 m (ideal 1000 m).', '',
         res,
         f'Distancia máxima con enlace: {d_max_ok:.1f} m · respuestas recibidas: {n.n_resp}', '']
    if eventos:
        L.append('EVENTOS')
        for hr, t, tipo, d, txt in eventos:
            L.append(f'  {hr}  t={t:5.0f} s  {tipo:<13} a {fmt(d):>6} m  {txt}'.rstrip())
        L.append('')
    L.append(f'Registro por segundo: {a.salida.split("/")[-1]}.csv')
    with open(a.salida + '.log', 'w') as f:
        f.write('\n'.join(L) + '\n')
    print('\n' + '\n'.join(L), flush=True)
    n.destroy_node()
    rclpy.try_shutdown()


if __name__ == '__main__':
    main()
