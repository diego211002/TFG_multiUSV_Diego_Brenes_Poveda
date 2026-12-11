#!/usr/bin/env python3
"""registro_flota: telemetría de los dos USV en paralelo, una fila por segundo, en un .csv.

Se ejecuta en la base, dentro de base_jazzy (lo lanza lanza_mision.sh). Cada fila tiene la hora de la base y,
para cada vehículo, el último dato recibido de cada tópico y su edad, de modo que se ve en cada instante si
los dos estaban funcionando (columnas usvN_ok) y en qué estado.

  USV1 (DDS de ArduPilot): /ap/status (modo, armado), /ap/geopose/filtered (posición del EKF),
       /ap/navsat (fix GPS), /ap/twist/filtered (velocidad), /ap/battery (tensión, corriente, %).
  USV2 (MAVROS):           /usv2/mavros/state (modo, armado, conectado), /usv2/mavros/global_position/global,
       /usv2/mavros/gpsstatus/gps1/raw (fix, satélites), /usv2/mavros/vfr_hud (velocidad, rumbo, acelerador),
       /usv2/mavros/battery (tensión, corriente, %).
  Flota: /coordinador/estado (fase, waypoint de cada USV) y distancia entre los dos USV.

Además calcula, para los dos con el mismo método, la velocidad y el rumbo sobre el fondo a partir de las
posiciones (útil para comparar) y la potencia (V·A) de la batería medida.

Uso (dentro de base_jazzy):
  python3 registro_flota.py --salida /tmp/x/telemetria [--periodo 1.0] [--duracion 14400] [--sin-usv2]
  Ctrl+C (SIGINT) termina y cierra el fichero. Genera <salida>.csv y <salida>_resumen.txt.
"""
import argparse
import csv
import math
import signal
import time
from datetime import datetime

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy, HistoryPolicy, qos_profile_sensor_data
from rclpy.signals import SignalHandlerOptions

from geographic_msgs.msg import GeoPoseStamped
from geometry_msgs.msg import TwistStamped
from sensor_msgs.msg import BatteryState, NavSatFix

try:
    from ardupilot_msgs.msg import Status
except ImportError:
    Status = None
try:
    from mavros_msgs.msg import State, VfrHud, GPSRAW
except ImportError:
    State = VfrHud = GPSRAW = None
try:
    from usv_interfaces.msg import EstadoFlota
except ImportError:
    EstadoFlota = None

R = 6371000.0
QOS_BE = QoSProfile(depth=5, reliability=ReliabilityPolicy.BEST_EFFORT, history=HistoryPolicy.KEEP_LAST)
QOS_LATCH = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                       durability=DurabilityPolicy.TRANSIENT_LOCAL, history=HistoryPolicy.KEEP_LAST)
MODOS1 = {0: 'MANUAL', 1: 'ACRO', 3: 'STEERING', 4: 'HOLD', 5: 'LOITER', 6: 'FOLLOW', 7: 'SIMPLE',
          10: 'AUTO', 11: 'RTL', 12: 'SMART_RTL', 15: 'GUIDED'}
FIX_NAV = {-1: 'SIN_FIX', 0: 'FIX', 1: 'SBAS', 2: 'GBAS'}
FRESCO = 2.0           # s: un dato más antiguo se considera perdido


def dist(a, b):
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(min(1.0, h)))


def rumbo(a, b):
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dl = math.radians(b[1] - a[1])
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def f(v, n=2):
    return '' if v is None or (isinstance(v, float) and math.isnan(v)) else (f'{v:.{n}f}' if isinstance(v, float) else v)


class Registro(Node):
    def __init__(self, usv2=True):
        super().__init__('registro_flota')
        self.d = {}                  # clave -> (instante, valor)
        sub = self.create_subscription
        if Status is not None:
            sub(Status, '/ap/status', lambda m: self.guardar('st1', m), QOS_LATCH)
        sub(GeoPoseStamped, '/ap/geopose/filtered', lambda m: self.guardar('pos1', m), QOS_BE)
        sub(NavSatFix, '/ap/navsat', lambda m: self.guardar('gps1', m), QOS_BE)
        sub(TwistStamped, '/ap/twist/filtered', lambda m: self.guardar('vel1', m), QOS_BE)
        sub(BatteryState, '/ap/battery', lambda m: self.guardar('bat1', m), QOS_BE)
        if usv2:
            if State is not None:
                sub(State, '/usv2/mavros/state', lambda m: self.guardar('st2', m), qos_profile_sensor_data)
                sub(VfrHud, '/usv2/mavros/vfr_hud', lambda m: self.guardar('hud2', m), qos_profile_sensor_data)
                sub(GPSRAW, '/usv2/mavros/gpsstatus/gps1/raw', lambda m: self.guardar('raw2', m), qos_profile_sensor_data)
            sub(NavSatFix, '/usv2/mavros/global_position/global', lambda m: self.guardar('pos2', m), qos_profile_sensor_data)
            sub(BatteryState, '/usv2/mavros/battery', lambda m: self.guardar('bat2', m), qos_profile_sensor_data)
        if EstadoFlota is not None:
            sub(EstadoFlota, '/coordinador/estado', lambda m: self.guardar('flota', m), 10)
        self.prev = {1: None, 2: None}     # (t, lat, lon) para velocidad y rumbo por posiciones

    def guardar(self, k, m):
        self.d[k] = (time.time(), m)

    def ult(self, k, ahora):
        """(mensaje, edad_s) del último dato o (None, None)."""
        v = self.d.get(k)
        return (None, None) if v is None else (v[1], ahora - v[0])

    def cinem(self, i, lat, lon, ahora):
        """Velocidad (m/s) y rumbo (º) sobre el fondo a partir de posiciones (≥ 0,8 s entre ellas)."""
        p = self.prev[i]
        if lat is None:
            return None, None
        if p is None or ahora - p[0] > 5.0:
            self.prev[i] = (ahora, lat, lon)
            return None, None
        dt = ahora - p[0]
        if dt < 0.8:
            return None, None
        d = dist((p[1], p[2]), (lat, lon))
        v = d / dt
        r = rumbo((p[1], p[2]), (lat, lon)) if d > 0.3 else None
        self.prev[i] = (ahora, lat, lon)
        return v, r


COLS = ['hora_base', 't_epoch',
        'usv1_ok', 'usv1_modo', 'usv1_armado', 'usv1_lat', 'usv1_lon', 'usv1_fix', 'usv1_vel_ms', 'usv1_vel_pos_ms',
        'usv1_rumbo_pos', 'usv1_bat_v', 'usv1_bat_a', 'usv1_bat_w', 'usv1_bat_pct', 'usv1_edad_pos_s', 'usv1_edad_estado_s',
        'usv2_ok', 'usv2_modo', 'usv2_armado', 'usv2_conectado', 'usv2_lat', 'usv2_lon', 'usv2_fix', 'usv2_sats',
        'usv2_vel_ms', 'usv2_vel_pos_ms', 'usv2_rumbo', 'usv2_rumbo_pos', 'usv2_acelerador', 'usv2_bat_v', 'usv2_bat_a',
        'usv2_bat_w', 'usv2_bat_pct', 'usv2_edad_pos_s', 'usv2_edad_estado_s',
        'ambos_ok', 'distancia_usv_m', 'flota_fase', 'flota_wp_usv1', 'flota_wp_usv2']


def bateria(m):
    if m is None:
        return None, None, None, None
    v = float(m.voltage) if m.voltage == m.voltage else None
    a = float(m.current) if m.current == m.current else None
    pct = float(m.percentage) * 100.0 if m.percentage == m.percentage and m.percentage >= 0 else None
    w = v * a if v is not None and a is not None else None
    return v, a, w, pct


def fila(n, ahora, usv2):
    g = lambda k: n.ult(k, ahora)
    st1, e_st1 = g('st1')
    pos1, e_p1 = g('pos1')
    gps1, _ = g('gps1')
    vel1, _ = g('vel1')
    bat1, _ = g('bat1')
    lat1 = lon1 = None
    if pos1 is not None and e_p1 < FRESCO:
        lat1, lon1 = pos1.pose.position.latitude, pos1.pose.position.longitude
        if abs(lat1) < 1e-6 and abs(lon1) < 1e-6:
            lat1 = lon1 = None
    v1 = None
    if vel1 is not None:
        l = vel1.twist.linear
        v1 = math.sqrt(l.x ** 2 + l.y ** 2)
    vp1, rp1 = n.cinem(1, lat1, lon1, ahora)
    b1 = bateria(bat1)
    ok1 = int(e_p1 is not None and e_p1 < FRESCO and e_st1 is not None and e_st1 < 5.0)
    r = {'hora_base': datetime.fromtimestamp(ahora).strftime('%H:%M:%S'), 't_epoch': f'{ahora:.3f}',
         'usv1_ok': ok1,
         'usv1_modo': '' if st1 is None else MODOS1.get(st1.mode, st1.mode),
         'usv1_armado': '' if st1 is None else int(bool(st1.armed)),
         'usv1_lat': f(lat1, 7), 'usv1_lon': f(lon1, 7),
         'usv1_fix': '' if gps1 is None else FIX_NAV.get(gps1.status.status, gps1.status.status),
         'usv1_vel_ms': f(v1), 'usv1_vel_pos_ms': f(vp1), 'usv1_rumbo_pos': f(rp1, 0),
         'usv1_bat_v': f(b1[0]), 'usv1_bat_a': f(b1[1]), 'usv1_bat_w': f(b1[2], 1), 'usv1_bat_pct': f(b1[3], 0),
         'usv1_edad_pos_s': f(e_p1, 1), 'usv1_edad_estado_s': f(e_st1, 1)}
    lat2 = lon2 = None
    ok2 = 0
    if usv2:
        st2, e_st2 = g('st2')
        pos2, e_p2 = g('pos2')
        raw2, _ = g('raw2')
        hud2, _ = g('hud2')
        bat2, _ = g('bat2')
        if pos2 is not None and e_p2 < FRESCO and not (abs(pos2.latitude) < 1e-6 and abs(pos2.longitude) < 1e-6):
            lat2, lon2 = pos2.latitude, pos2.longitude
        vp2, rp2 = n.cinem(2, lat2, lon2, ahora)
        b2 = bateria(bat2)
        ok2 = int(e_p2 is not None and e_p2 < FRESCO and st2 is not None and e_st2 < 5.0 and bool(st2.connected))
        r.update({'usv2_ok': ok2,
                  'usv2_modo': '' if st2 is None else st2.mode,
                  'usv2_armado': '' if st2 is None else int(bool(st2.armed)),
                  'usv2_conectado': '' if st2 is None else int(bool(st2.connected)),
                  'usv2_lat': f(lat2, 7), 'usv2_lon': f(lon2, 7),
                  'usv2_fix': '' if raw2 is None else raw2.fix_type,
                  'usv2_sats': '' if raw2 is None else raw2.satellites_visible,
                  'usv2_vel_ms': '' if hud2 is None else f(float(hud2.groundspeed)),
                  'usv2_vel_pos_ms': f(vp2), 'usv2_rumbo': '' if hud2 is None else hud2.heading,
                  'usv2_rumbo_pos': f(rp2, 0),
                  'usv2_acelerador': '' if hud2 is None else f(float(hud2.throttle)),
                  'usv2_bat_v': f(b2[0]), 'usv2_bat_a': f(b2[1]), 'usv2_bat_w': f(b2[2], 1),
                  'usv2_bat_pct': f(b2[3], 0),
                  'usv2_edad_pos_s': f(e_p2, 1), 'usv2_edad_estado_s': f(e_st2, 1)})
    r['ambos_ok'] = int(ok1 and ok2) if usv2 else ''
    if lat1 is not None and lat2 is not None:
        r['distancia_usv_m'] = f(dist((lat1, lon1), (lat2, lon2)), 1)
    fl, e_fl = g('flota')
    if fl is not None and e_fl < 3.0:
        r.update({'flota_fase': fl.fase, 'flota_wp_usv1': int(fl.indice_usv1) + 1, 'flota_wp_usv2': int(fl.indice_usv2) + 1})
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--salida', default='/tmp/telemetria')
    ap.add_argument('--periodo', type=float, default=1.0)
    ap.add_argument('--duracion', type=float, default=14400.0)
    ap.add_argument('--sin-usv2', action='store_true')
    a = ap.parse_args()
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    n = Registro(usv2=not a.sin_usv2)
    seguir = {'v': True}
    signal.signal(signal.SIGINT, lambda *_: seguir.__setitem__('v', False))
    signal.signal(signal.SIGTERM, lambda *_: seguir.__setitem__('v', False))
    fcsv = open(a.salida + '.csv', 'w', newline='')
    w = csv.DictWriter(fcsv, fieldnames=COLS)
    w.writeheader()
    print(f'== Registro de telemetría de la flota cada {a.periodo:.1f} s -> {a.salida}.csv (Ctrl+C termina) ==',
          flush=True)
    t0 = time.time()
    sig = t0 + a.periodo
    filas = ok1 = ok2 = ambos = 0
    while seguir['v'] and time.time() - t0 < a.duracion:
        rclpy.spin_once(n, timeout_sec=0.05)
        ahora = time.time()
        if ahora >= sig:
            sig += a.periodo
            if ahora > sig:                   # si se ha retrasado, no acumula filas atrasadas
                sig = ahora + a.periodo
            r = fila(n, ahora, not a.sin_usv2)
            w.writerow(r)
            filas += 1
            ok1 += int(r['usv1_ok'] or 0)
            ok2 += int(r.get('usv2_ok') or 0)
            ambos += int(r['ambos_ok'] or 0) if not a.sin_usv2 else 0
            if filas % 30 == 0:
                fcsv.flush()
                print(f'   [{r["hora_base"]}] filas {filas} · USV1 ok {ok1} · USV2 ok {ok2} · ambos {ambos} · '
                      f'USV1 {r["usv1_modo"]} {r["usv1_bat_v"]} V · USV2 {r.get("usv2_modo", "")} '
                      f'{r.get("usv2_bat_v", "")} V · dist {r.get("distancia_usv_m", "-")} m', flush=True)
    fcsv.close()
    dur = time.time() - t0
    pc = lambda x: f'{100.0 * x / filas:.1f} %' if filas else '-'
    lineas = ['REGISTRO DE TELEMETRÍA DE LA FLOTA',
              f'Inicio (base): {datetime.fromtimestamp(t0):%Y-%m-%d %H:%M:%S}   duración: {dur:.0f} s   filas: {filas}',
              f'USV1 con datos frescos (< {FRESCO:.0f} s): {ok1}/{filas} ({pc(ok1)})']
    if not a.sin_usv2:
        lineas += [f'USV2 con datos frescos y MAVROS conectado: {ok2}/{filas} ({pc(ok2)})',
                   f'Los dos a la vez: {ambos}/{filas} ({pc(ambos)})']
    lineas.append(f'Fichero: {a.salida.split("/")[-1]}.csv')
    with open(a.salida + '_resumen.txt', 'w') as fr:
        fr.write('\n'.join(lineas) + '\n')
    print('\n'.join(lineas), flush=True)
    n.destroy_node()
    rclpy.try_shutdown()


if __name__ == '__main__':
    main()
