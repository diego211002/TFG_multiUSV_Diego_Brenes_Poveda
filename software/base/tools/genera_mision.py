#!/usr/bin/env python3
"""genera_mision: crea una misión corta para el coordinador a partir de la posición actual del USV1.

Toma la posición del GPS del USV1 (/ap/navsat, con fix) durante unos segundos, la promedia y genera:
  - forma `linea` (por defecto): N waypoints en línea recta, separados `distancia` m, en el rumbo indicado
    (0 = norte, 90 = este, ...). Con --vuelta añade un último waypoint en el punto de partida.
  - forma `cuadrado`: 4 tramos de `distancia` m; el primero en el rumbo indicado, girando a la derecha
    (o a la izquierda con --izquierda) y el 4.º termina en el punto de partida. --n no se usa. Escribe el YAML del coordinador y muestra
cada waypoint con su enlace de Google Maps, para encontrar los puntos sobre el terreno.

Uso (dentro de base_jazzy):
  python3 genera_mision.py --n 3 --distancia 15 --rumbo 90 [--radio 4] [--vuelta] --salida /root/mision_tierra.yaml
  python3 genera_mision.py --forma cuadrado --distancia 15 --rumbo 90 [--izquierda]
"""
import argparse
import math
import time

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy
from sensor_msgs.msg import NavSatFix

R = 6371000.0
QOS_BE = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT, history=HistoryPolicy.KEEP_LAST)


def desplazar(lat, lon, dist, rumbo):
    """Punto a `dist` m de (lat, lon) en el rumbo dado (grados desde el norte)."""
    d = dist / R
    b = math.radians(rumbo)
    p1, l1 = math.radians(lat), math.radians(lon)
    p2 = math.asin(math.sin(p1) * math.cos(d) + math.cos(p1) * math.sin(d) * math.cos(b))
    l2 = l1 + math.atan2(math.sin(b) * math.sin(d) * math.cos(p1), math.cos(d) - math.sin(p1) * math.sin(p2))
    return math.degrees(p2), math.degrees(l2)


class Posicion(Node):
    def __init__(self, topico):
        super().__init__('genera_mision')
        self.muestras = []
        self.sin_fix = 0
        self.create_subscription(NavSatFix, topico, self.cb, QOS_BE)

    def cb(self, m):
        if m.status.status >= 0 and abs(m.latitude) > 1e-6:
            self.muestras.append((m.latitude, m.longitude))
        else:
            self.sin_fix += 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--n', type=int, default=3, help='número de waypoints (sin contar la vuelta)')
    ap.add_argument('--distancia', type=float, default=15.0, help='m entre waypoints')
    ap.add_argument('--rumbo', type=float, default=0.0, help='grados: 0 norte, 90 este, 180 sur, 270 oeste')
    ap.add_argument('--radio', type=float, default=4.0, help='radio de aceptación (m)')
    ap.add_argument('--vuelta', action='store_true', help='añadir el punto de partida como último waypoint')
    ap.add_argument('--forma', choices=['linea', 'cuadrado'], default='linea')
    ap.add_argument('--izquierda', action='store_true', help='cuadrado girando a la izquierda')
    ap.add_argument('--topico', default='/ap/navsat')
    ap.add_argument('--segundos', type=float, default=10.0)
    ap.add_argument('--salida', default='/root/mision_tierra.yaml')
    a = ap.parse_args()

    rclpy.init()
    n = Posicion(a.topico)
    print(f'Promediando la posición del USV1 ({a.topico}) durante {a.segundos:.0f} s...', flush=True)
    fin = time.monotonic() + a.segundos
    while time.monotonic() < fin:
        rclpy.spin_once(n, timeout_sec=0.1)
    muestras, sin_fix = n.muestras, n.sin_fix
    n.destroy_node()
    rclpy.try_shutdown()

    if len(muestras) < 5:
        print(f'ERROR: solo {len(muestras)} posiciones con fix ({sin_fix} sin fix). '
              'Espera a que el GPS del USV1 tenga fix a cielo abierto y repite.')
        raise SystemExit(1)
    lat0 = sum(m[0] for m in muestras) / len(muestras)
    lon0 = sum(m[1] for m in muestras) / len(muestras)
    disp = max(math.hypot((m[0] - lat0) * R * math.pi / 180,
                          (m[1] - lon0) * R * math.pi / 180 * math.cos(math.radians(lat0))) for m in muestras)

    etiquetas = []
    if a.forma == 'cuadrado':
        giro = -90.0 if a.izquierda else 90.0
        wps, (la, lo) = [], (lat0, lon0)
        for k in range(3):
            la, lo = desplazar(la, lo, a.distancia, (a.rumbo + k * giro) % 360)
            wps.append((la, lo))
            etiquetas.append(f'esquina {k + 1}, tramo hacia {(a.rumbo + k * giro) % 360:.0f}°')
        wps.append((lat0, lon0))
        etiquetas.append('vuelta al inicio')
        a.vuelta = True
        desc = (f'cuadrado de {a.distancia:.0f} m, primer tramo a {a.rumbo:.0f}°, girando a la '
                f'{"izquierda" if a.izquierda else "derecha"}')
    else:
        wps = [desplazar(lat0, lon0, a.distancia * (i + 1), a.rumbo) for i in range(a.n)]
        etiquetas = [f'{a.distancia * (i + 1):.0f} m desde la partida' for i in range(a.n)]
        if a.vuelta:
            wps.append((lat0, lon0))
            etiquetas.append('vuelta al inicio')
        desc = (f'{a.n} waypoints cada {a.distancia:.0f} m, rumbo {a.rumbo:.0f}°'
                f'{", con vuelta al inicio" if a.vuelta else ""}')

    with open(a.salida, 'w') as f:
        f.write(f'# Misión en tierra generada desde la posición del USV1 ({lat0:.7f}, {lon0:.7f}).\n')
        f.write(f'# {desc}.\n')
        f.write(f'radio_aceptacion: {a.radio:.1f}\nseparacion_tramos: 1\nwaypoints:\n')
        for la, lo in wps:
            f.write(f'  - [{la:.7f}, {lo:.7f}]\n')

    print(f'\nPartida (USV1): {lat0:.7f}, {lon0:.7f}   ({len(muestras)} muestras, dispersión máx. {disp:.1f} m)')
    if disp > a.radio:
        print(f'AVISO: la posición varía {disp:.1f} m, más que el radio de aceptación ({a.radio:.1f} m): '
              'GPS poco preciso; espera más satélites o sube --radio.')
    print(f'Radio de aceptación: {a.radio:.1f} m\n')
    print(f'Misión: {desc}\n')
    for i, ((la, lo), etiqueta) in enumerate(zip(wps, etiquetas), 1):
        print(f'  WP{i}: {la:.7f}, {lo:.7f}   ({etiqueta})   https://maps.google.com/?q={la:.7f},{lo:.7f}')
    print(f'\nMisión guardada en {a.salida}')


if __name__ == '__main__':
    main()
