#!/usr/bin/env python3
"""mision_lago: crea y revisa misiones del coordinador con coordenadas reales (Google Maps).

No necesita ROS ni el contenedor: se ejecuta en WSL con Python 3, sin librerías extra.

1) Crear la misión a partir de los puntos copiados de Google Maps (clic derecho en el mapa -> se copian
   las coordenadas "lat, lon"). Un punto por línea en un .txt, en el orden en que se recorren:

     python3 ~/mision_lago.py crear puntos_lago.txt --espera "37.41, -6.00" --salida ~/mision_lago_m1.yaml
         [--radio 4] [--vueltas 3]

   - Los puntos del .txt son los puntos de muestreo (los recorren los dos USV; mínimo 5 para M6).
   - --espera: punto de espera del USV1 al final (el USV2 no va). Si se omite, se usa el PRIMER punto
     del .txt (vuelta a la salida) y no cuenta como punto de muestreo.
   - --vueltas N: repite la secuencia de puntos N veces (para alargar la misión larga hasta ≥ 31 min).

1b) Crear la misión a partir de un .kml exportado de Mission Planner (Plan -> guardar como KML):

     python3 ~/mision_lago.py kml ruta.kml --cada 4 --salida ~/mision_p1.yaml [--espera-ultimo | --espera "lat, lon"]
         [--radio 4] [--vueltas N] [--sep-tramos 1]

   - Toma los "WP n" en orden (ignora el "WP H", la posición de inicio). --cada N se queda con uno de cada N
     (el 1, el 1+N, ...) para que los puntos queden separados ≥ 15 m.
   - --espera-ultimo: el último WP del .kml es el punto de espera del USV1 (no lo visita el USV2).
   - Con --vueltas N, la última vuelta termina en el último punto de muestreo y el USV1 va después al de espera.

2) Revisar una misión antes de lanzarla (también las de genera_mision.sh):

     python3 ~/mision_lago.py revisar ~/mision_lago_m1.yaml --base "37.41, -6.00" [--vel 1.0]
         [--limite 200] [--sep 10] [--hist 2]

   Comprueba el número de puntos, la distancia entre puntos consecutivos, la distancia al punto de espera,
   la distancia máxima a la base y estima la duración con la velocidad de crucero (WP_SPEED). Escribe un
   .kml junto al .yaml para abrirlo en Google Earth o importarlo en Google My Maps y comprobar que todos
   los puntos caen en el agua.
"""
import argparse
import math
import os
import re
import sys

R = 6371000.0
SEP_TRAMOS = 1
NUM = r'(-?\d+(?:\.\d+)?)'


def dist(a, b):
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def coord(txt):
    m = re.search(NUM + r'\s*[,; ]\s*' + NUM, txt)
    if not m:
        raise ValueError(f'no se reconoce "lat, lon" en: {txt.strip()}')
    la, lo = float(m.group(1)), float(m.group(2))
    if not (-90 <= la <= 90 and -180 <= lo <= 180):
        raise ValueError(f'coordenadas fuera de rango: {txt.strip()}')
    return la, lo


def leer_puntos(ruta):
    pts = []
    with open(os.path.expanduser(ruta), encoding='utf-8') as f:
        for linea in f:
            linea = linea.split('#')[0].strip()
            if linea:
                pts.append(coord(linea))
    return pts


def leer_yaml(ruta):
    """Lector mínimo del YAML del coordinador (radio_aceptacion, waypoints, punto_espera)."""
    radio, wps, espera, en_wps = 3.0, [], None, False
    global SEP_TRAMOS
    with open(os.path.expanduser(ruta), encoding='utf-8') as f:
        for linea in f:
            l = linea.split('#')[0].rstrip()
            if not l.strip():
                continue
            if l.startswith('radio_aceptacion'):
                radio, en_wps = float(l.split(':')[1]), False
            elif l.startswith('separacion_tramos'):
                SEP_TRAMOS, en_wps = int(l.split(':')[1]), False
            elif l.startswith('punto_espera'):
                espera, en_wps = coord(l.split(':', 1)[1]), False
            elif l.startswith('waypoints'):
                en_wps = True
            elif en_wps and l.strip().startswith('-'):
                wps.append(coord(l))
            elif not l.startswith(' '):
                en_wps = False
    return radio, wps, espera


def leer_kml(ruta):
    """Puntos "WP n" de un .kml de Mission Planner, en orden (sin el WP H)."""
    with open(os.path.expanduser(ruta), 'rb') as f:
        datos = f.read()
    for cod in ('utf-16', 'utf-8-sig', 'utf-8', 'latin-1'):
        try:
            txt = datos.decode(cod)
            if '<Placemark' in txt:
                break
        except UnicodeError:
            continue
    pts = []
    for nombre, lo, la in re.findall(r'<name>\s*(WP[^<]*)</name>\s*<Point>.*?<coordinates>\s*' + NUM + ',' + NUM,
                                     txt, re.S):
        if re.match(r'WP\s*H\b', nombre.strip()):
            continue
        pts.append((float(la), float(lo)))
    if not pts:
        sys.exit('ERROR: no se han encontrado placemarks "WP n" en el .kml')
    return pts


def escribir_yaml(salida, wps, espera, radio, sep, cabecera):
    salida = os.path.expanduser(salida)
    with open(salida, 'w', encoding='utf-8') as f:
        for c in cabecera:
            f.write(f'# {c}\n')
        f.write('# waypoints: puntos de muestreo (USV1 y USV2). punto_espera: solo el USV1, al final.\n')
        f.write(f'radio_aceptacion: {radio:.1f}\nseparacion_tramos: {sep}\n')
        f.write(f'punto_espera: [{espera[0]:.7f}, {espera[1]:.7f}]\nwaypoints:\n')
        for la, lo in wps:
            f.write(f'  - [{la:.7f}, {lo:.7f}]\n')
    return salida


def desde_kml(a):
    todos = leer_kml(a.kml)
    if a.espera_ultimo:
        espera, base = todos[-1], todos[:-1]
    elif a.espera:
        espera, base = coord(a.espera), todos
    else:
        sys.exit('ERROR: indica --espera-ultimo o --espera "lat, lon"')
    vuelta = base[::a.cada]
    if len(vuelta) < 2:
        sys.exit('ERROR: con ese --cada quedan menos de 2 puntos')
    # última vuelta: se quitan los puntos finales demasiado cerca del punto de espera (≥ 15 m)
    ult = list(vuelta)
    while len(ult) > 1 and dist(ult[-1], espera) < 15.0:
        ult.pop()
    wps = vuelta * (a.vueltas - 1) + ult
    s = escribir_yaml(a.salida, wps, espera, a.radio, a.sep_tramos, [
        f'Misión desde {os.path.basename(a.kml)}: {len(todos)} WP en el KML; uno de cada {a.cada} '
        f'({len(vuelta)} por vuelta), {a.vueltas} vuelta(s).',
        f'Punto de espera: {"último WP del KML" if a.espera_ultimo else "indicado a mano"}.'])
    print(f'{len(todos)} WP leídos del KML -> {len(vuelta)} por vuelta (uno de cada {a.cada}), {a.vueltas} vuelta(s): '
          f'{len(wps)} puntos de muestreo + punto de espera')
    print(f'Misión guardada en {s}')
    print(f'Revísala con:  python3 ~/mision_lago.py revisar {a.salida} --base "<lat, lon de la base>" --vel <WP_SPEED>')


def crear(a):
    pts = leer_puntos(a.puntos)
    if not pts:
        sys.exit('ERROR: el fichero de puntos está vacío')
    espera = coord(a.espera) if a.espera else pts[0]
    wps = pts * a.vueltas
    salida = os.path.expanduser(a.salida)
    with open(salida, 'w', encoding='utf-8') as f:
        f.write(f'# Misión con coordenadas reales ({len(pts)} puntos de muestreo x {a.vueltas} vuelta(s)).\n')
        f.write('# waypoints: puntos de muestreo (USV1 y USV2). punto_espera: solo el USV1, al final.\n')
        f.write(f'radio_aceptacion: {a.radio:.1f}\nseparacion_tramos: 1\n')
        f.write(f'punto_espera: [{espera[0]:.7f}, {espera[1]:.7f}]\nwaypoints:\n')
        for la, lo in wps:
            f.write(f'  - [{la:.7f}, {lo:.7f}]\n')
    print(f'Misión guardada en {salida}: {len(wps)} puntos de muestreo + punto de espera')
    print(f'Revísala con:  python3 ~/mision_lago.py revisar {a.salida} --base "<lat, lon de la base>" --vel <WP_SPEED>')


def kml(ruta_kml, wps, espera, base):
    def pm(nombre, p, color):
        return (f'<Placemark><name>{nombre}</name><Style><IconStyle><color>{color}</color></IconStyle></Style>'
                f'<Point><coordinates>{p[1]:.7f},{p[0]:.7f},0</coordinates></Point></Placemark>\n')
    with open(ruta_kml, 'w', encoding='utf-8') as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="http://www.opengis.net/kml/2.2"><Document>\n')
        f.write(f'<name>{os.path.basename(ruta_kml)}</name>\n')
        for i, p in enumerate(wps, 1):
            f.write(pm(f'WP{i}', p, 'ff00ffff'))
        f.write(pm('ESPERA (USV1)', espera, 'ff0000ff'))
        if base:
            f.write(pm('BASE', base, 'ffff0000'))
        coords = ' '.join(f'{p[1]:.7f},{p[0]:.7f},0' for p in wps + [espera])
        f.write(f'<Placemark><name>Ruta</name><LineString><coordinates>{coords}</coordinates></LineString></Placemark>\n')
        f.write('</Document></kml>\n')


def revisar(a):
    radio, wps, espera = leer_yaml(a.yaml)
    implicita = espera is None
    if implicita:
        if len(wps) < 2:
            sys.exit('ERROR: hacen falta al menos 2 waypoints')
        espera = wps.pop()
    base = coord(a.base) if a.base else None
    errores, avisos = [], []
    dmin_tramo = (a.sep + a.hist + radio) / max(1, SEP_TRAMOS)

    print(f'Misión: {a.yaml}')
    print(f'  Radio de aceptación: {radio:.1f} m · separación mínima entre USV: {a.sep:.0f} m (+{a.hist:.0f} para reanudar)'
          f' · el USV2 va {SEP_TRAMOS} punto(s) por detrás')
    print(f'  Puntos de muestreo: {len(wps)} · punto de espera'
          f'{" = último waypoint del YAML" if implicita else " explícito"}: {espera[0]:.7f}, {espera[1]:.7f}\n')
    if len(set(wps)) < 5:
        errores.append(f'solo {len(set(wps))} puntos de muestreo distintos: M6 exige ≥ 5 por USV y misión')

    print('  N.º   Latitud      Longitud     Tramo (m)  A la base (m)')
    largo, prev = 0.0, None
    for i, p in enumerate(wps + [espera], 1):
        t = dist(prev, p) if prev else None
        if t is not None:
            largo += t
        db = dist(base, p) if base else None
        nombre = f'WP{i}' if i <= len(wps) else 'ESP'
        print(f'  {nombre:5s} {p[0]:.7f}  {p[1]:.7f}  {"" if t is None else f"{t:9.1f}"}  '
              f'{"" if db is None else f"{db:12.1f}"}')
        if t is not None and i <= len(wps) and t < 2 * radio + 2:
            errores.append(f'tramo de {t:.1f} m hasta WP{i}: demasiado corto para el radio de {radio:.0f} m')
        elif t is not None and i <= len(wps) and t < dmin_tramo:
            avisos.append(f'tramo de {t:.1f} m hasta WP{i} (< {dmin_tramo:.0f} m): el USV2 se detendrá a menudo por separación')
        if db is not None and db > a.limite:
            errores.append(f'{nombre} a {db:.0f} m de la base (límite {a.limite:.0f} m)')
        prev = p
    d_esp = dist(wps[-1], espera)
    if d_esp < a.sep + a.hist + radio:
        errores.append(f'el punto de espera está a {d_esp:.1f} m del último punto de muestreo: con la '
                       f'separación mínima el USV2 no podría alcanzarlo (≥ {a.sep + a.hist + radio:.0f} m)')

    print(f'\n  Recorrido del USV1 desde el WP1 hasta el punto de espera: {largo:.0f} m')
    if a.vel:
        dur = largo / a.vel + 5 * (len(wps) + 1)
        print(f'  Duración estimada a {a.vel:.2f} m/s: {dur / 60:.1f} min (+ el tramo desde la salida hasta el WP1)')
        if dur < 20 * 60:
            avisos.append(f'duración estimada {dur / 60:.1f} min: para la P1 de la 3.4.3 (M4, M5) hacen falta ≥ 20 min '
                          f'y ≥ 31 min si también es la P2 de la 3.4.1; usa --vueltas al crearla')
    ruta_kml = os.path.splitext(os.path.expanduser(a.yaml))[0] + '.kml'
    kml(ruta_kml, wps, espera, base)
    print(f'  KML para Google Earth / My Maps: {ruta_kml}')
    print('  Enlaces: ' + ' | '.join(f'WP{i}: https://maps.google.com/?q={p[0]:.7f},{p[1]:.7f}'
                                      for i, p in enumerate(wps[:6], 1)) + (' ...' if len(wps) > 6 else ''))
    for t in avisos:
        print(f'  AVISO: {t}')
    for t in errores:
        print(f'  ERROR: {t}')
    print('\n  ' + ('MISIÓN NO VÁLIDA: corrige los errores' if errores else
                     'Misión válida. Comprueba en el KML que todos los puntos están en el agua.'))
    sys.exit(1 if errores else 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='orden', required=True)
    c = sub.add_parser('crear')
    c.add_argument('puntos')
    c.add_argument('--espera')
    c.add_argument('--radio', type=float, default=4.0)
    c.add_argument('--vueltas', type=int, default=1)
    c.add_argument('--salida', default='~/mision_lago.yaml')
    k = sub.add_parser('kml')
    k.add_argument('kml')
    k.add_argument('--cada', type=int, default=1)
    k.add_argument('--espera')
    k.add_argument('--espera-ultimo', action='store_true')
    k.add_argument('--radio', type=float, default=4.0)
    k.add_argument('--vueltas', type=int, default=1)
    k.add_argument('--sep-tramos', type=int, default=1)
    k.add_argument('--salida', default='~/mision_kml.yaml')
    r = sub.add_parser('revisar')
    r.add_argument('yaml')
    r.add_argument('--base')
    r.add_argument('--vel', type=float)
    r.add_argument('--limite', type=float, default=200.0)
    r.add_argument('--sep', type=float, default=10.0)
    r.add_argument('--hist', type=float, default=2.0)
    a = ap.parse_args()
    {'crear': crear, 'kml': desde_kml, 'revisar': revisar}[a.orden](a)


if __name__ == '__main__':
    main()
