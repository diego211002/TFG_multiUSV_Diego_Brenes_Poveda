#!/usr/bin/env python3
"""prepara_misiones.py — convierte las rutas de Mission Planner (.kml) en misiones de la flota y las revisa.

Para cada .kml:
  - WP H (posición de inicio de Mission Planner) -> no es punto de ruta: es el PUNTO DE ESPERA del USV1
    (los dos vuelven al final; el USV1 termina en H).
  - WP 1..N -> puntos de muestreo, en orden. Un WP a menos de `--min-h` m de H no se puede muestrear (el
    USV2 se detendría por separación con el USV1 parado en H): si es el último, se toma como aproximación
    final y se quita; si es otro, se avisa.
  - Llegada del USV2: punto a `--dist-llegada` m de H en dirección al último punto de muestreo (por donde
    llegan, que es agua). El coordinador v5.3 lo envía allí al terminar su ruta, con la separación mínima
    reducida a `separacion_llegada`.
  - `--vueltas N`: repite el circuito; desde la 2.ª vuelta se omite el WP1 si el giro de cierre
    (último -> WP1 -> WP2) supera 120° (se va directo del último al WP2).
  - `--hasta K`: solo los K primeros puntos (misiones cortas a partir de una ruta larga).

Revisión: tramos, giros (> 120° = aviso), distancia a la base (> 120 m = fuera de lo verificado para el USV1;
> 200 m = error), cruces, puntos a menos de 12 m de H, duración estimada a --vel m/s (+8 % por giros).
Salida: <nombre>.yaml, <nombre>_revision.kml (ruta, H, llegada del USV2, base) y una tabla resumen.

Uso:  python3 prepara_misiones.py ruta1.kml [ruta2.kml ...] --base "37.4759549, -5.9368165" [--vel 1.0]
      python3 prepara_misiones.py mision_larga_usvs.kml --vueltas 2 --sufijo _2v
"""
import argparse
import math
import os
import re

R = 6371000.0


def leer_kml(f):
    txt = open(f, 'rb').read()
    for cod in ('utf-8', 'utf-16'):
        try:
            s = txt.decode(cod)
            if '<Placemark' in s:
                break
        except UnicodeDecodeError:
            continue
    h, wps = None, []
    for nombre, coords in re.findall(r'<Placemark>\s*<name>(.*?)</name>.*?<Point>.*?<coordinates>(.*?)</coordinates>',
                                     s, re.S):
        lon, lat = [float(x) for x in coords.strip().split(',')[:2]]
        m = re.match(r'\s*WP\s*(\w+)', nombre)
        if not m:
            continue
        if m.group(1).upper() == 'H':
            h = (lat, lon)
        else:
            wps.append((int(m.group(1)), lat, lon))
    wps.sort()
    return h, [(la, lo) for _, la, lo in wps]


def xy(p, o):
    return (math.radians(p[1] - o[1]) * R * math.cos(math.radians(o[0])), math.radians(p[0] - o[0]) * R)


def latlon(x, y, o):
    return (o[0] + math.degrees(y / R), o[1] + math.degrees(x / (R * math.cos(math.radians(o[0])))))


def giro(a, b, c):
    v1, v2 = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])
    return math.degrees(math.atan2(v1[0] * v2[1] - v1[1] * v2[0], v1[0] * v2[0] + v1[1] * v2[1]))


def cruza(p1, p2, p3, p4):
    o = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    return o(p1, p2, p3) * o(p1, p2, p4) < 0 and o(p3, p4, p1) * o(p3, p4, p2) < 0


def f7(x):
    return f'{x:.7f}'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('kml', nargs='+')
    ap.add_argument('--base', default='37.4759549, -5.9368165', help='posición de la base "lat, lon"')
    ap.add_argument('--vel', type=float, default=1.0, help='velocidad de crucero estimada (m/s)')
    ap.add_argument('--radio', type=float, default=4.0)
    ap.add_argument('--vueltas', type=int, default=1)
    ap.add_argument('--hasta', type=int, default=0, help='usar solo los K primeros puntos')
    ap.add_argument('--min-h', type=float, default=12.0, help='distancia mínima de un punto de muestreo a H (m)')
    ap.add_argument('--dist-llegada', type=float, default=10.0, help='distancia de la llegada del USV2 a H (m)')
    ap.add_argument('--sufijo', default='')
    ap.add_argument('--salida', default='.')
    a = ap.parse_args()
    base = tuple(float(x) for x in a.base.split(','))
    os.makedirs(a.salida, exist_ok=True)
    tabla = []
    for f in a.kml:
        nombre = os.path.splitext(os.path.basename(f))[0].replace('_usvs', '') + a.sufijo
        h, wps = leer_kml(f)
        avisos, notas = [], []
        if h is None:
            avisos.append('sin WP H: se usa el último WP como punto de espera')
            h = wps.pop()
        n_kml = len(wps)
        if wps and math.dist(xy(wps[-1], h), (0, 0)) < a.min_h:
            notas.append(f'WP{n_kml} (a {math.dist(xy(wps[-1], h), (0, 0)):.1f} m de H) se toma como aproximación '
                         f'final, no como punto de muestreo')
            wps = wps[:-1]
        if a.hasta:
            wps = wps[:a.hasta]
            notas.append(f'solo los {a.hasta} primeros puntos')
        idx = list(range(1, len(wps) + 1))
        # vueltas
        ruta, etiq = list(wps), list(idx)
        if a.vueltas > 1:
            X = [xy(p, h) for p in wps]
            g_cierre = abs(giro(X[-1], X[0], X[1]))
            desde = 1 if g_cierre > 120 else 0
            if desde:
                notas.append(f'vueltas 2..{a.vueltas} sin el WP1 (el cierre WP{len(wps)}→WP1→WP2 giraba '
                             f'{g_cierre:.0f}°)')
            for _ in range(a.vueltas - 1):
                ruta += wps[desde:]
                etiq += idx[desde:]
        # llegada del USV2: a dist_llegada de H hacia el último punto
        ult = xy(ruta[-1], h)
        d_ult = math.hypot(*ult)
        lleg = latlon(ult[0] / d_ult * a.dist_llegada, ult[1] / d_ult * a.dist_llegada, h)
        # revisión
        X = [xy(p, h) for p in ruta]
        tram = [math.dist(X[i], X[i + 1]) for i in range(len(X) - 1)]
        giros = [(etiq[i + 1], giro(X[i], X[i + 1], X[i + 2])) for i in range(len(X) - 2)]
        g_fin = giro(X[-2], X[-1], (0, 0)) if len(X) > 1 else 0
        db = [math.dist(xy(p, base), (0, 0)) for p in wps]
        dh = [math.dist(xy(p, h), (0, 0)) for p in wps]
        for k, g in giros:
            if abs(g) > 120:
                avisos.append(f'giro de {abs(g):.0f}° en WP{k}')
        if abs(g_fin) > 120:
            avisos.append(f'giro de {abs(g_fin):.0f}° del último punto hacia H')
        for i, d in enumerate(dh):
            if d < a.min_h:
                avisos.append(f'WP{i + 1} a {d:.1f} m de H (< {a.min_h:.0f} m): el USV2 puede quedar detenido por '
                              f'separación si el USV1 ya está en H')
        for i, d in enumerate(db):
            if d > 200:
                avisos.append(f'WP{i + 1} a {d:.0f} m de la base (> 200 m)')
        lejos = [i + 1 for i, d in enumerate(db) if 120 < d <= 200]
        if lejos:
            avisos.append(f'WP{",".join(map(str, lejos))} a más de 120 m de la base (alcance del USV1 no verificado)')
        for t in range(len(wps) - 1):
            if tram[t] < 15:
                avisos.append(f'tramo WP{t + 1}→WP{t + 2} de {tram[t]:.0f} m (< 15 m: el USV2 se detendrá a menudo '
                              f'por separación)')
        Xw = [xy(p, h) for p in wps]
        cruces = [(i + 1, j + 1) for i in range(len(Xw) - 1) for j in range(i + 2, len(Xw) - 1)
                  if cruza(Xw[i], Xw[i + 1], Xw[j], Xw[j + 1])]
        # duración: H -> ruta -> H (USV1); el USV2 termina un tramo después (≈ llega a la vez)
        L = math.hypot(*X[0]) + sum(tram) + d_ult
        dur = L / a.vel * 1.08 / 60
        # yaml
        with open(os.path.join(a.salida, nombre + '.yaml'), 'w', encoding='utf-8') as fh:
            fh.write(f'# Misión {nombre}: generada de {os.path.basename(f)} con prepara_misiones.py\n')
            fh.write(f'# {len(wps)} puntos de muestreo (WP del KML){"; " + str(a.vueltas) + " vueltas" if a.vueltas > 1 else ""}'
                     f'; {len(ruta)} waypoints en total.\n')
            fh.write('# El USV1 termina en el WP H del KML (punto_espera); el USV2, en llegada_usv2 '
                     f'({a.dist_llegada:.0f} m de H).\n')
            for nt in notas:
                fh.write(f'# Nota: {nt}\n')
            fh.write(f'# Longitud {L:.0f} m; duración estimada {dur:.1f} min a {a.vel} m/s.\n')
            fh.write(f'radio_aceptacion: {a.radio}\nseparacion_tramos: 1\n')
            fh.write(f'punto_espera: [{f7(h[0])}, {f7(h[1])}]\n')
            fh.write(f'llegada_usv2: [{f7(lleg[0])}, {f7(lleg[1])}]\n')
            fh.write('waypoints:\n')
            for (la, lo), k in zip(ruta, etiq):
                fh.write(f'  - [{f7(la)}, {f7(lo)}]   # WP{k}\n')
        # kml de revisión
        pm = lambda n, p, c: (f'<Placemark><name>{n}</name><Style><IconStyle><color>{c}</color></IconStyle></Style>'
                              f'<Point><coordinates>{p[1]:.7f},{p[0]:.7f},0</coordinates></Point></Placemark>')
        with open(os.path.join(a.salida, nombre + '_revision.kml'), 'w', encoding='utf-8') as fh:
            fh.write('<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
                     f'<name>{nombre}</name>\n')
            for i, p in enumerate(wps):
                fh.write(pm(f'WP{i + 1}', p, 'ff00ffff') + '\n')
            fh.write(pm('H: espera USV1', h, 'ff0000ff') + '\n' + pm('Llegada USV2', lleg, 'ff0080ff') + '\n'
                     + pm('BASE', base, 'ffff0000') + '\n')
            coords = ' '.join(f'{p[1]:.7f},{p[0]:.7f},0' for p in [h] + ruta + [h])
            fh.write(f'<Placemark><name>Ruta</name><LineString><coordinates>{coords}</coordinates></LineString>'
                     '</Placemark>\n</Document></kml>\n')
        tabla.append(dict(nombre=nombre, n=len(wps), total=len(ruta), L=L, dur=dur, tmin=min(tram), tmax=max(tram),
                          gmax=max((abs(g) for _, g in giros), default=0), dbmax=max(db), dhmin=min(dh),
                          lleg_h=a.dist_llegada, cruces=cruces, avisos=avisos, notas=notas))
    # resumen
    print(f'{"Misión":28s} {"Puntos":>6s} {"WPs":>4s} {"Long.":>7s} {"Durac.":>7s} {"Tramos (m)":>11s} '
          f'{"Giro máx":>8s} {"Base máx":>8s} {"H mín":>6s}')
    for t in tabla:
        print(f'{t["nombre"]:28s} {t["n"]:6d} {t["total"]:4d} {t["L"]:6.0f}m {t["dur"]:5.1f}min '
              f'{t["tmin"]:4.0f}–{t["tmax"]:<4.0f}  {t["gmax"]:6.0f}°  {t["dbmax"]:6.0f}m {t["dhmin"]:5.1f}m')
    for t in tabla:
        print(f'\n{t["nombre"]}:')
        for nt in t['notas']:
            print(f'  · {nt}')
        if t['cruces']:
            print('  · cruces de tramos (sin riesgo si el USV2 va un punto por detrás): '
                  + ', '.join(f'{i}→{i + 1} con {j}→{j + 1}' for i, j in t['cruces']))
        for av in t['avisos'] or ['sin avisos']:
            print(f'  {"!" if t["avisos"] else "✔"} {av}')


if __name__ == '__main__':
    main()
