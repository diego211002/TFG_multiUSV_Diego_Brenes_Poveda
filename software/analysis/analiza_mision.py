#!/usr/bin/env python3
"""analiza_mision.py v2 — análisis de una misión de la flota (M4, M5, M6, separación, telemetría y cámara).

v2 (1/12/2026): los alcances de cada punto se obtienen del BAG (recorriendo la ruta en orden con el radio de
aceptación, como el vehículo), no solo del log; M6 toma como referencia la línea «RESUMEN M6» del coordinador y
lo comprueba con el bag; se añaden la telemetría (velocidad, distancia, batería, energía) y la cámara (M2 de la
cámara, M3, M9). Con --dir se toman todos los ficheros de la carpeta de la misión.

Fuentes (todas opcionales salvo la misión y el log):
  --mision   mision.yaml        trayectoria planificada (waypoints + punto_espera + radio_aceptacion)
  --log      coordinador.log    inicio/fin de la misión, waypoints alcanzados (M6) y eventos
  --bag      <bag>.mcap|carpeta posiciones y modos reales de los dos USV (M4, separación)
  --m5       m5_*.csv           latencia de coordinación (M5)
  --salida   carpeta            resultados (por defecto: analisis_<log>)

Métricas y criterios (Sección 3.4.3):
  M4  error transversal: distancia de cada posición al tramo planificado activo (del punto alcanzado al
      siguiente objetivo). Solo cuenta mientras el vehículo está en GUIDED y tiene objetivo. Posiciones
      remuestreadas a 1 Hz por vehículo. Criterio: ≥ 90 % de las posiciones con error ≤ 2 m.
  M5  latencia en un sentido (RTT/2). Criterio: ≥ 90 % de las muestras ≤ 1 s (las perdidas cuentan como
      fallo). Se separan los cortes de enlace (≥ 5 pérdidas seguidas).
  M6  puntos de muestreo alcanzados (log del coordinador; comprobado con el bag: distancia mínima ≤ radio).
      Criterio: ≥ 85 %.
  IC de Wilson al 95 % y prueba binomial exacta unilateral H0: p ≤ p0 frente a H1: p > p0.

Limitaciones que se anotan en el resumen: posiciones autocorrelacionadas (el IC de M4 es orientativo);
la posición del USV1 llega por DDS en coma flotante de 32 bits (resolución ~0,4 m a 37° N).

Uso (WSL o base_jazzy; necesita: pip install mcap mcap-ros2-support matplotlib pyyaml):
  python3 analiza_mision.py --mision mision.yaml --log coordinador.log --bag bags/<bag> --m5 m5.csv
"""
import argparse
import csv
import glob
import hashlib
import math
import os
import re
import sys
from datetime import datetime

import warnings

import yaml

warnings.filterwarnings('ignore', category=DeprecationWarning)

R = 6371000.0
P0 = {'M4': 0.90, 'M4_sin_giros': 0.90, 'M5': 0.90, 'M5_sin_cortes': 0.90, 'M6': 0.85, 'M2c': 0.90, 'M3': 0.90}
UMBRAL_M4 = 2.0       # m
UMBRAL_M5 = 1000.0    # ms
CORTE_M5 = 5          # pérdidas seguidas = corte de enlace
COLOR = {'USV1': '#257de0', 'USV2': '#f47230'}
TXT, TXT2, REJ = '#191919', '#666666', '#e6e6e6'


# ---------------- estadística ----------------
def wilson(k, n, z=1.959964):
    if n == 0:
        return (float('nan'), float('nan'))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def binom_sup(k, n, p0):
    """P(X >= k | n, p0): p-valor unilateral de H1: p > p0."""
    if n == 0:
        return float('nan')
    return sum(math.comb(n, i) * p0 ** i * (1 - p0) ** (n - i) for i in range(k, n + 1))


def pct(x):
    return f'{100 * x:.1f} %'.replace('.', ',')


def num(x, d=2):
    return '-' if x is None else f'{x:.{d}f}'.replace('.', ',')


def linea_prop(nombre, k, n, p0):
    if n == 0:
        return f'{nombre}: sin datos'
    lo, hi = wilson(k, n)
    pv = binom_sup(k, n, p0)
    veredicto = 'CUMPLE' if k / n >= p0 else 'NO CUMPLE'
    sig = 'significativo' if pv < 0.05 else 'no significativo'
    return (f'{nombre}: {k}/{n} = {pct(k / n)}  IC95 Wilson [{pct(lo)}; {pct(hi)}]  -> {veredicto} '
            f'(umbral {pct(p0)}); binomial H1 p>{num(p0)}: p = {pv:.3g} ({sig} al 5 %)')


# ---------------- geometría ----------------
def enu(lat, lon, lat0, lon0):
    x = math.radians(lon - lon0) * R * math.cos(math.radians(lat0))
    y = math.radians(lat - lat0) * R
    return x, y


def dist_seg(p, a, b):
    ax, ay = a
    bx, by = b
    px, py = p
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def dist_m(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


# ---------------- lectura ----------------
def sha(f):
    h = hashlib.sha256()
    with open(f, 'rb') as fh:
        for b in iter(lambda: fh.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()[:12]


def leer_log(f):
    ev = {'acept': None, 'fin': None, 'res1': [], 'res2': [], 'usv2': False, 'resumen': [], 'eventos': [],
          'resultado': None}
    pat = re.compile(r'\[(\d+\.\d+)\] \[coordinador\]: (.*)$')
    for ln in open(f, encoding='utf-8', errors='replace'):
        ln = re.sub(r'\x1b\[[0-9;]*m', '', ln).rstrip('\r\n')
        m = pat.search(ln)
        if not m:
            continue
        t, txt = float(m.group(1)), m.group(2)
        ev['fin'] = t
        if 'USV2 real' in txt:
            ev['usv2'] = True
        if 'Misión aceptada por el USV1' in txt:
            ev['acept'] = t
        m1 = re.search(r'USV1 alcanzó el waypoint (\d+)', txt)
        if m1:
            ev['res1'].append((int(m1.group(1)), t))
        m2 = re.search(r'USV2 alcanzó el punto (\d+)', txt)
        if m2:
            ev['res2'].append((int(m2.group(1)), t))
        if txt.startswith('RESUMEN'):
            ev['resumen'].append(txt)
        if any(s in txt for s in ('FALLO', 'ABORTADA', 'COMPLETADA', 'Cancelación', 'SEPARACIÓN', 'Resultado del USV1',
                                   'no se pudo armar', 'alcanzó el final')):
            ev['eventos'].append((t, txt))
        if 'Misión de la flota COMPLETADA' in txt:
            ev['resultado'] = 'COMPLETADA'
        elif 'ABORTADA' in txt and ev['resultado'] is None:
            ev['resultado'] = 'ABORTADA'
        elif 'Cancelación por el operador' in txt:
            ev['resultado'] = 'CANCELADA'
        elif 'el USV1 no completó la misión' in txt and ev['resultado'] is None:
            ev['resultado'] = 'TERMINADA SIN ÉXITO (el USV1 no completó la misión)'
    return ev


def leer_bag(ruta, t0, t1):
    from mcap.reader import make_reader
    from mcap_ros2.decoder import DecoderFactory
    f = ruta if ruta.endswith('.mcap') else sorted(glob.glob(os.path.join(ruta, '*.mcap')))[0]
    tops = ['/ap/geopose/filtered', '/ap/status', '/usv2/mavros/global_position/global', '/usv2/mavros/state']
    d = {'p1': [], 'm1': [], 'p2': [], 'm2': []}
    with open(f, 'rb') as fh:
        r = make_reader(fh, decoder_factories=[DecoderFactory()])
        for _, ch, msg, m in r.iter_decoded_messages(topics=tops, start_time=int(t0 * 1e9), end_time=int(t1 * 1e9)):
            t = msg.log_time / 1e9
            if ch.topic == '/ap/geopose/filtered':
                la, lo = m.pose.position.latitude, m.pose.position.longitude
                if abs(la) > 1e-6:
                    d['p1'].append((t, la, lo))
            elif ch.topic == '/ap/status':
                d['m1'].append((t, 'GUIDED' if m.mode == 15 else str(m.mode), bool(m.armed)))
            elif ch.topic == '/usv2/mavros/global_position/global':
                if abs(m.latitude) > 1e-6:
                    d['p2'].append((t, m.latitude, m.longitude))
            else:
                d['m2'].append((t, m.mode, bool(m.armed)))
    return f, d


def alcances_bag(pos, ruta, radio):
    """Recorre la ruta en orden: el punto i cuenta como alcanzado la primera vez que el vehículo entra en su radio
    después de haber alcanzado el anterior (mismo criterio que el vehículo). Devuelve [(i (1..), t)]."""
    out, i = [], 0
    if not pos:
        return out
    o = ruta[0]
    for t, la, lo in pos:
        if i >= len(ruta):
            break
        if dist_m(enu(la, lo, *o), enu(*ruta[i], *o)) <= radio:
            out.append((i + 1, t))
            i += 1
    return out


def resumen_m6(ev):
    for linea in ev['resumen']:
        m = re.search(r'RESUMEN M6: USV1 (\d+)/(\d+).*?USV2 (\d+)/(\d+)', linea)
        if m:
            return {'USV1': (int(m.group(1)), int(m.group(2))), 'USV2': (int(m.group(3)), int(m.group(4)))}
        m = re.search(r'RESUMEN M6: USV1 (\d+)/(\d+)', linea)
        if m:
            return {'USV1': (int(m.group(1)), int(m.group(2)))}
    return None


def modo_en(serie, t):
    """Último modo conocido en t (serie ordenada de (t, modo, armado))."""
    ult = None
    for ti, mo, _ in serie:
        if ti > t:
            break
        ult = mo
    return ult


def remuestrear(pos, paso=1.0):
    out, sig = [], None
    for p in pos:
        if sig is None or p[0] >= sig:
            out.append(p)
            sig = p[0] + paso
    return out


# ---------------- análisis ----------------
def tramos_activos(ruta, alcances, t_ini, t_fin, pos_ini):
    """Lista de (t_desde, t_hasta, A, B, i): tramo hacia ruta[i] activo en [t_desde, t_hasta)."""
    tr, a, t = [], pos_ini, t_ini
    alc = sorted(alcances, key=lambda x: x[1])
    for i, b in enumerate(ruta):
        t_alc = next((ti for k, ti in alc if k == i + 1), None)
        hasta = t_alc if t_alc is not None else t_fin
        tr.append((t, hasta, a, b, i))
        if t_alc is None:
            break
        a, t = b, t_alc
    return tr


def m4_vehiculo(pos, modos, tramos, origen, inicio_util=None, radio=0.0):
    """Devuelve (errores, muestras); cada muestra lleva si está en zona de giro (a menos de `radio`
    del punto donde empieza el tramo: el vehículo acaba de alcanzarlo y aún está girando)."""
    errores, muestras = [], []
    for t, la, lo in remuestrear(pos):
        if inicio_util is not None and t < inicio_util:
            continue
        if modo_en(modos, t) != 'GUIDED':
            continue
        tr = next((x for x in tramos if x[0] <= t < x[1]), None)
        if tr is None:
            continue
        p = enu(la, lo, *origen)
        A = enu(*tr[2], *origen)
        e = dist_seg(p, A, enu(*tr[3], *origen))
        giro = tr[4] > 0 and dist_m(p, A) <= radio
        errores.append(e)
        muestras.append((t, la, lo, tr[4] + 1, e, giro))
    return errores, muestras


def resumen_num(v):
    if not v:
        return 'sin datos'
    s = sorted(v)
    n = len(s)
    q = lambda p: s[min(n - 1, int(round(p * (n - 1))))]
    media = sum(s) / n
    return (f'media {num(media)} m · mediana {num(q(0.5))} m · P95 {num(q(0.95))} m · máx. {num(s[-1])} m '
            f'(n = {n})')


def m5(fcsv, ventana=None):
    filas = list(csv.DictReader(open(fcsv, encoding='utf-8')))
    if ventana:
        filas = [f for f in filas if ventana[0] <= f['hora'][:8] <= ventana[1]]
    out = {}
    for v in sorted({f['vehiculo'] for f in filas}):
        fv = [f for f in filas if f['vehiculo'] == v]
        perd = [f['perdida'] == 'True' for f in fv]
        lat = [float(f['latencia_ms']) for f in fv if f['perdida'] != 'True' and f['latencia_ms']]
        ok = sum(1 for f in fv if f['perdida'] != 'True' and f['latencia_ms'] and float(f['latencia_ms']) <= UMBRAL_M5)
        # cortes: rachas de pérdidas >= CORTE_M5
        cortes, racha, ini = [], 0, None
        for f, p in zip(fv + [None], perd + [False]):
            if p:
                racha += 1
                ini = ini or f['hora']
            else:
                if racha >= CORTE_M5:
                    cortes.append((ini, prev, racha))
                racha, ini = 0, None
            if f:
                prev = f['hora']
        n_corte = sum(c[2] for c in cortes)
        out[v] = dict(n=len(fv), ok=ok, perdidas=sum(perd), lat=lat, cortes=cortes,
                      n_sin_corte=len(fv) - n_corte, ok_sin_corte=ok)
    return out


# ---------------- telemetría y cámara ----------------
def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def telemetria(fcsv, t0, t1):
    """Resumen por USV de telemetria.csv (registro_flota.py, 1 Hz) dentro de la misión [t0, t1].
    Cada autopiloto publica DOS monitores de batería en el mismo tópico (≈ 8 V y ≈ 24 V) y el registro guarda el
    último que llegó: se separan por tensión (< 15 V / ≥ 15 V). Energía = potencia media × duración."""
    filas = [r for r in csv.DictReader(open(fcsv, encoding='utf-8')) if t0 <= float(r['t_epoch']) <= t1]
    out = {}
    for v, p in (('USV1', 'usv1_'), ('USV2', 'usv2_')):
        ok = [r for r in filas if r.get(p + 'ok') == '1']
        if not ok:
            continue
        modos = {}
        for r in ok:
            modos[r[p + 'modo'] or '-'] = modos.get(r[p + 'modo'] or '-', 0) + 1
        dist, prev, serie = 0.0, None, []
        for r in ok:
            la, lo, t = _f(r[p + 'lat']), _f(r[p + 'lon']), float(r['t_epoch'])
            vel = _f(r[p + 'vel_ms'])
            if la is None:
                continue
            if prev:
                d = dist_m(enu(la, lo, prev[1], prev[2]), (0.0, 0.0))
                if d <= 5.0 * max(t - prev[0], 1.0):       # descarta saltos imposibles (> 5 m/s)
                    dist += d
            prev = (t, la, lo)
            serie.append((t, vel))
        mov = [x for _, x in serie if x is not None and x > 0.2]
        bats = {}
        for r in ok:
            vv, aa = _f(r[p + 'bat_v']), _f(r[p + 'bat_a'])
            if vv is None or vv <= 0:
                continue
            k = 'pack ≈ 8 V' if vv < 15 else 'pack ≈ 24 V'
            bats.setdefault(k, []).append((float(r['t_epoch']), vv, abs(aa) if aa is not None else None,
                                           _f(r[p + 'bat_pct'])))
        dur = t1 - t0
        bres = {}
        for k, m in bats.items():
            vs_ = [x[1] for x in m]
            ia = [x[2] for x in m if x[2] is not None]
            pw = [x[1] * x[2] for x in m if x[2] is not None]
            med = lambda l: sorted(l)[len(l) // 2]
            bres[k] = {'n': len(m), 'v_ini': med(vs_[:5]), 'v_fin': med(vs_[-5:]), 'v_min': min(vs_),
                       'i_media': sum(ia) / len(ia) if ia else None, 'i_max': max(ia) if ia else None,
                       'p_media': sum(pw) / len(pw) if pw else None,
                       'e_wh': (sum(pw) / len(pw)) * dur / 3600 if pw else None,
                       'pct_ini': m[0][3], 'pct_fin': m[-1][3], 'serie': m}
        out[v] = {'n': len(filas), 'ok': len(ok), 'modos': modos, 'dist': dist, 'serie': serie,
                  'v_mov': sum(mov) / len(mov) if mov else None, 'v_max': max(mov) if mov else None,
                  't_mov': len(mov), 'bat': bres}
    return out


def camara(dcam, t0, t1):
    fc = os.path.join(dcam, 'capturas.csv')
    filas = list(csv.DictReader(open(fc, encoding='utf-8')))
    rj = {}
    if os.path.exists(os.path.join(dcam, 'resumen.json')):
        import json
        rj = json.load(open(os.path.join(dcam, 'resumen.json'), encoding='utf-8'))
    des = float(rj.get('desfase_reloj_s', 0.0) or 0.0)
    for r in filas:
        r['_t'] = float(r['t_epoch']) + des          # hora de la base
    todas = filas
    filas = [r for r in filas if t0 <= r['_t'] <= t1]
    if not filas:
        return None
    val = [r for r in filas if r['valida'] == '1']
    lat = [float(r['latencia_ms']) for r in val if r['latencia_ms']]
    ts = [r['_t'] for r in filas]
    dts = [b - a for a, b in zip(ts, ts[1:])]
    dur = ts[-1] - ts[0]
    return {'n': len(filas), 'n_sesion': len(todas), 'validas': len(val), 'lat': sorted(lat),
            'lat_ok': sum(1 for x in lat if x <= 500), 'frec': (len(ts) - 1) / dur if dur > 0 else None,
            'dt_max': max(dts) if dts else None, 'huecos': sum(1 for d in dts if d > 1.0),
            'dur': dur, 'resumen': rj, 'desfase': des,
            'motivos': {r['motivo'] for r in filas if r['valida'] != '1'}}


def figura_telemetria(sal, tel, t0, titulo):
    """Paneles separados (sin doble eje): velocidad, corriente y tensión del pack de ≈ 8 V."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    col = {'USV1': '#257de0', 'USV2': '#f47230'}
    fig, ax = plt.subplots(3, 1, figsize=(9, 7.5), sharex=True)
    for v, r in tel.items():
        s = [(t - t0, x) for t, x in r['serie'] if x is not None]
        ax[0].plot([a for a, _ in s], [b for _, b in s], color=col[v], lw=1.6, label=v)
        b = r['bat'].get('pack ≈ 8 V')
        if b:
            ax[1].plot([x[0] - t0 for x in b['serie'] if x[2] is not None],
                       [x[2] for x in b['serie'] if x[2] is not None], color=col[v], lw=1.4, label=v)
            ax[2].plot([x[0] - t0 for x in b['serie']], [x[1] for x in b['serie']], color=col[v], lw=1.4, label=v)
    ax[0].set_ylabel('Velocidad [m/s]')
    ax[1].set_ylabel('Corriente pack 8 V [A]')
    ax[2].set_ylabel('Tensión pack 8 V [V]')
    ax[2].set_xlabel('Tiempo desde el inicio de la misión [s]')
    for a in ax:
        a.grid(alpha=0.25, lw=0.6)
        a.spines[['top', 'right']].set_visible(False)
    ax[0].legend(frameon=False, loc='upper right', ncol=2)
    ax[0].set_title(titulo, fontsize=11)
    fig.tight_layout()
    f = os.path.join(sal, 'telemetria.png')
    fig.savefig(f, dpi=150)
    plt.close(fig)
    return f


# ---------------- figuras ----------------
def figuras(dirs, mis, origen, tr_plan, datos, xte, m5r, titulo):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size': 9, 'axes.edgecolor': TXT2, 'axes.labelcolor': TXT, 'xtick.color': TXT2,
                         'ytick.color': TXT2, 'axes.grid': True, 'grid.color': REJ, 'grid.linewidth': 0.6,
                         'axes.spines.top': False, 'axes.spines.right': False, 'legend.frameon': False})
    figs = []
    # 1. trayectorias
    fig, ax = plt.subplots(figsize=(6.2, 5.2))
    wps, esp = mis['waypoints'], mis.get('espera')
    xy = [enu(a, b, *origen) for a, b in wps]
    ax.plot([p[0] for p in xy], [p[1] for p in xy], ls='--', lw=1.2, color=TXT2, label='Ruta planificada', zorder=1)
    rad = mis['radio']
    for i, p in enumerate(xy):
        ax.add_patch(plt.Circle(p, rad, fill=False, ls=':', lw=0.8, color=TXT2))
        ax.annotate(str(i + 1), p, textcoords='offset points', xytext=(5, 5), color=TXT, fontsize=8)
    if esp:
        pe = enu(*esp, *origen)
        ax.plot(*pe, marker='s', ms=7, color=TXT, ls='none', label='Punto de espera (USV1)', zorder=4)
    for v in ('USV1', 'USV2'):
        if datos.get(v):
            p = [enu(la, lo, *origen) for _, la, lo in datos[v]]
            ax.plot([q[0] for q in p], [q[1] for q in p], lw=2, color=COLOR[v], label=f'{v} (real)', zorder=3)
            ax.plot(*p[0], marker='o', ms=8, color=COLOR[v], mec='white', mew=2, ls='none', zorder=5)
    ax.set_aspect('equal')
    ax.set_xlabel('Este [m]')
    ax.set_ylabel('Norte [m]')
    ax.set_title(titulo, color=TXT, fontsize=10, loc='left')
    ax.legend(loc='best', fontsize=8)
    f = os.path.join(dirs, 'trayectorias.png')
    fig.tight_layout()
    fig.savefig(f, dpi=200)
    plt.close(fig)
    figs.append(f)
    # 2. error transversal en el tiempo (un panel por vehículo, mismo eje)
    vs = [v for v in ('USV1', 'USV2') if xte.get(v)]
    if vs:
        fig, axs = plt.subplots(len(vs), 1, figsize=(6.2, 2.3 * len(vs)), sharex=True, squeeze=False)
        t0 = min(xte[v][0][0] for v in vs)
        ymax = max(max(m[4] for m in xte[v]) for v in vs) * 1.1 + 0.2
        for ax, v in zip(axs[:, 0], vs):
            t = [(m[0] - t0) for m in xte[v]]
            ax.plot(t, [m[4] for m in xte[v]], lw=2, color=COLOR[v])
            tg = [(m[0] - t0, m[4]) for m in xte[v] if m[5]]
            if tg:
                ax.plot([x for x, _ in tg], [y for _, y in tg], ls='none', marker='o', ms=4, mfc='white',
                        mec=COLOR[v], mew=1.5, label='Zona de giro')
                ax.legend(loc='upper left', fontsize=8)
            ax.axhline(UMBRAL_M4, color=TXT2, lw=1, ls='--')
            ax.annotate('2 m (M4)', (t[-1], UMBRAL_M4), textcoords='offset points', xytext=(-40, 3), color=TXT2,
                        fontsize=8)
            ax.set_ylim(0, ymax)
            ax.set_ylabel('Error [m]')
            ax.set_title(v, color=TXT, fontsize=9, loc='left')
        axs[-1, 0].set_xlabel('Tiempo desde el inicio de la misión [s]')
        f = os.path.join(dirs, 'error_transversal.png')
        fig.tight_layout()
        fig.savefig(f, dpi=200)
        plt.close(fig)
        figs.append(f)
    # 3. latencia M5
    if m5r:
        fig, axs = plt.subplots(len(m5r), 1, figsize=(6.2, 2.3 * len(m5r)), sharex=True, squeeze=False)
        for ax, (v, r) in zip(axs[:, 0], m5r.items()):
            ax.plot(range(len(r['serie'])), [x if x is not None else float('nan') for x in r['serie']], lw=1.5,
                    color=COLOR.get(v, TXT))
            perd = [i for i, x in enumerate(r['serie']) if x is None]
            if perd:
                ax.plot(perd, [0] * len(perd), ls='none', marker='|', ms=8, color=TXT2, label='Muestra perdida')
                ax.legend(loc='upper right', fontsize=8)
            ax.set_ylabel('Latencia [ms]')
            ax.set_ylim(bottom=0)
            ax.set_title(v, color=TXT, fontsize=9, loc='left')
        axs[-1, 0].set_xlabel('Muestra (1 por segundo)')
        f = os.path.join(dirs, 'latencia_m5.png')
        fig.tight_layout()
        fig.savefig(f, dpi=200)
        plt.close(fig)
        figs.append(f)
    return figs


# ---------------- principal ----------------
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dir', help='carpeta de la misión (toma mision.yaml, coordinador.log, bag, m5.csv, '
                                   'telemetria.csv y, si están, capturas.csv/resumen.json de la cámara)')
    ap.add_argument('--mision')
    ap.add_argument('--log')
    ap.add_argument('--telemetria')
    ap.add_argument('--camara', help='carpeta de la sesión de la cámara (capturas.csv, resumen.json)')
    ap.add_argument('--bag')
    ap.add_argument('--m5')
    ap.add_argument('--salida')
    ap.add_argument('--m5-toda', action='store_true', help='analizar todo el fichero de M5, no solo la misión')
    ap.add_argument('--nombre', help='nombre de la misión para el informe')
    ap.add_argument('--incluir-esperas', action='store_true',
                    help='M4 del USV2 también mientras espera en un punto a que se le envíe el siguiente')
    ap.add_argument('--corte', action='append', default=[], metavar='USVn=HH:MM:SS[=motivo]',
                    help='M4 de ese vehículo solo hasta esa hora (p. ej. choque o atasco); se puede repetir')
    a = ap.parse_args()
    if a.dir:
        j = lambda x: os.path.join(a.dir, x)
        a.mision = a.mision or j('mision.yaml')
        a.log = a.log or j('coordinador.log')
        a.bag = a.bag or (j('bag') if os.path.isdir(j('bag')) else None)
        a.m5 = a.m5 or (j('m5.csv') if os.path.exists(j('m5.csv')) else None)
        a.telemetria = a.telemetria or (j('telemetria.csv') if os.path.exists(j('telemetria.csv')) else None)
        if not a.camara and os.path.exists(j('capturas.csv')):
            a.camara = a.dir
        a.salida = a.salida or j('analisis_v2')
        a.nombre = a.nombre or os.path.basename(os.path.normpath(a.dir))
    if not a.mision or not a.log:
        sys.exit('Faltan --mision y --log (o --dir)')

    cfg = yaml.safe_load(open(a.mision, encoding='utf-8'))
    wps = [tuple(map(float, w)) for w in cfg['waypoints']]
    if cfg.get('punto_espera'):
        esp = tuple(map(float, cfg['punto_espera']))
    else:
        esp = wps.pop()
    mis = {'waypoints': wps, 'espera': esp, 'radio': float(cfg.get('radio_aceptacion', 3.0))}
    lleg2 = tuple(map(float, cfg['llegada_usv2'])) if cfg.get('llegada_usv2') else None
    ev = leer_log(a.log)
    if ev['acept'] is None:
        sys.exit('El log no contiene «Misión aceptada por el USV1»: la misión no empezó (nada que analizar).')
    nombre = a.nombre or os.path.splitext(os.path.basename(a.log))[0]
    sal = a.salida or f'analisis_{nombre}'
    os.makedirs(sal, exist_ok=True)
    t0, t1 = ev['acept'], ev['fin']
    hora = lambda t: datetime.fromtimestamp(t).strftime('%H:%M:%S')
    n = len(wps)
    L = []
    L.append(f'ANÁLISIS DE LA MISIÓN «{nombre}»')
    L.append('=' * 78)
    L.append(f'Misión: {n} puntos de muestreo + punto de espera, radio {num(mis["radio"], 1)} m; '
             f'USV2 {"sí" if ev["usv2"] else "no"}')
    L.append(f'Inicio (misión aceptada): {hora(t0)}   fin del log: {hora(t1)}   duración {num(t1 - t0, 0)} s'
             f'   resultado: {ev["resultado"] or "-"}')
    L.append('')

    # ---- M6 ----
    a1 = {k for k, _ in ev['res1'] if k <= n}
    a2 = {k for k, _ in ev['res2'] if k <= n}
    vs = ['USV1'] + (['USV2'] if ev['usv2'] else [])
    rm6 = resumen_m6(ev)
    m6 = {}
    L.append('M6 — PUNTOS DE MUESTREO ALCANZADOS (referencia: línea «RESUMEN M6» del coordinador)')
    for linea in ev['resumen']:
        L.append(f'  log: {linea}')
    tot_k = tot_n = 0
    for v, s in (('USV1', a1), ('USV2', a2)):
        if v not in vs:
            continue
        k = rm6[v][0] if rm6 and v in rm6 else len(s)
        m6[v] = k
        L.append('  ' + linea_prop(v, k, n, P0['M6']))
        tot_k += k
        tot_n += n
    if len(vs) > 1:
        L.append('  ' + linea_prop('Flota', tot_k, tot_n, P0['M6']))
    if not rm6:
        L.append('  (sin línea RESUMEN M6 en el log: se cuentan los mensajes «alcanzó» del log)')
    L.append('')

    datos, xte, met = {}, {}, []
    origen = wps[0]
    if a.bag:
        fbag, d = leer_bag(a.bag, t0 - 2, t1 + 2)
        datos = {'USV1': [p for p in d['p1'] if t0 <= p[0] <= t1]}
        if ev['usv2']:
            datos['USV2'] = [p for p in d['p2'] if t0 <= p[0] <= t1]
        # comprobación de M6 con el bag
        L.append('M6 — COMPROBACIÓN CON EL BAG (distancia mínima a cada punto)')
        for v in vs:
            pv = datos.get(v) or []
            if not pv:
                L.append(f'  {v}: sin posiciones en el bag')
                continue
            dm = [min(dist_m(enu(la, lo, *origen), enu(*w, *origen)) for _, la, lo in pv) for w in wps]
            dentro = [i + 1 for i, x in enumerate(dm) if x <= mis['radio']]
            L.append(f'  {v}: dentro del radio en {dentro or "-"}; distancia mínima por punto [m]: '
                     + ', '.join(num(x, 1) for x in dm))
        alc = {'USV1': alcances_bag(datos['USV1'], wps + [esp], mis['radio'])}
        if ev['usv2'] and datos.get('USV2'):
            alc['USV2'] = alcances_bag(datos['USV2'], wps + ([lleg2] if lleg2 else []), mis['radio'])
        for v, lst in alc.items():
            k = sum(1 for i, _ in lst if i <= n)
            coincide = 'coincide con el log' if v in m6 and k == m6[v] else f'el log da {m6.get(v)}'
            L.append(f'  {v}: recorriendo la ruta en orden, {k}/{n} puntos alcanzados en el bag ({coincide})')
        L.append('  (el log es la referencia de M6; el bag lo comprueba de forma independiente)')
        L.append('')
        # ---- M4 ----
        L.append('M4 — ERROR TRANSVERSAL RESPECTO A LA RUTA PLANIFICADA (1 Hz, solo en GUIDED; tramos según los')
        L.append('     alcances del bag; incluye el tramo final al punto de espera / de llegada)')
        pos_ini1 = (datos['USV1'][0][1], datos['USV1'][0][2]) if datos['USV1'] else wps[0]
        tr1 = tramos_activos(wps + [esp], alc['USV1'], t0, t1, pos_ini1)
        e1, xte['USV1'] = m4_vehiculo(datos['USV1'], d['m1'], tr1, origen, radio=mis['radio'])
        res = {'USV1': e1}
        if ev['usv2'] and datos.get('USV2'):
            # el USV2 recibe su primer objetivo cuando el USV1 alcanza el punto 1 (alcance del bag; si no, el log)
            lib = next((t for k, t in alc['USV1'] if k == 1), None) or next((t for k, t in ev['res1'] if k == 1), t0)
            p_ini2 = min(datos['USV2'], key=lambda p: abs(p[0] - lib))
            tr2 = tramos_activos(wps + ([lleg2] if lleg2 else []), alc['USV2'], lib, t1, (p_ini2[1], p_ini2[2]))
            if not a.incluir_esperas:
                # el tramo k -> k+1 del USV2 empieza cuando el coordinador le envía el punto k+1 (registro
                # «USV2 alcanzó el punto k» del log); entre la llegada a k y ese envío el USV2 espera
                # detenido en k, sin tramo activo, y esas muestras no cuentan para M4
                lib2 = {k: t for k, t in ev['res2']}
                tr2 = [(max(td, lib2.get(i, td)) if i > 0 else td, th, A, B, i) for td, th, A, B, i in tr2]
                tr2 = [x for x in tr2 if x[0] < x[1]]
            e2, xte['USV2'] = m4_vehiculo(datos['USV2'], d['m2'], tr2, origen, inicio_util=lib, radio=mis['radio'])
            res['USV2'] = e2
        for c in a.corte:
            v, hh, *mot = c.split('=')
            if v in xte:
                antes = len(xte[v])
                xte[v] = [m for m in xte[v] if hora(m[0]) < hh]
                res[v] = [m[4] for m in xte[v]]
                L.append(f'  CORTE {v} a las {hh}{" (" + mot[0] + ")" if mot else ""}: se excluyen '
                         f'{antes - len(xte[v])} posiciones posteriores')
        for v, e in res.items():
            k = sum(1 for x in e if x <= UMBRAL_M4)
            L.append(f'  {v}: {resumen_num(e)}')
            L.append('    ' + linea_prop(f'{v} ≤ {num(UMBRAL_M4, 0)} m', k, len(e), P0['M4']))
            met.append((v, 'M4', k, len(e)))
            eg = [m[4] for m in xte[v] if not m[5]]
            kg = sum(1 for x in eg if x <= UMBRAL_M4)
            L.append(f'    Sin las zonas de giro ({len(e) - len(eg)} posiciones a ≤ {num(mis["radio"], 0)} m del punto '
                     f'recién alcanzado): {resumen_num(eg)}')
            L.append('    ' + linea_prop(f'{v} ≤ {num(UMBRAL_M4, 0)} m sin giros', kg, len(eg), P0['M4']))
            met.append((v, 'M4_sin_giros', kg, len(eg)))
        L.append('  Zona de giro: al alcanzar un punto, el objetivo pasa al siguiente con el vehículo aún a <= radio')
        L.append('  del punto y orientado según el tramo anterior; ahí el error transversal mide el giro, no el seguimiento.')
        L.append('  Nota: posiciones consecutivas autocorrelacionadas -> el IC es orientativo. La posición del USV1')
        L.append('  llega por DDS en float32 (resolución ~0,4 m); la del USV2 (MAVROS) en float64.')
        L.append('')
        # ---- separación ----
        if ev['usv2'] and datos.get('USV2') and datos['USV1']:
            p2 = datos['USV2']
            seps = []
            for t, la, lo in remuestrear(datos['USV1']):
                q = min(p2, key=lambda p: abs(p[0] - t))
                if abs(q[0] - t) <= 1.5:
                    seps.append((t, dist_m(enu(la, lo, *origen), enu(q[1], q[2], *origen))))
            if seps:
                tmin, smin = min(seps, key=lambda x: x[1])
                L.append(f'SEPARACIÓN USV1–USV2 (bag, 1 Hz): mínima {num(smin, 1)} m a las {hora(tmin)}; '
                         f'media {num(sum(s for _, s in seps) / len(seps), 1)} m (n = {len(seps)})')
                L.append('')
        with open(os.path.join(sal, 'error_transversal.csv'), 'w', newline='', encoding='utf-8') as fh:
            w = csv.writer(fh)
            w.writerow(['vehiculo', 'hora', 't_epoch', 'lat', 'lon', 'objetivo', 'error_m', 'zona_giro'])
            for v, ms in xte.items():
                for t, la, lo, i, e, g in ms:
                    w.writerow([v, hora(t), f'{t:.3f}', f'{la:.7f}', f'{lo:.7f}', i, f'{e:.3f}', int(g)])

    # ---- M5 ----
    m5r = {}
    if a.m5:
        L.append('M5 — LATENCIA DE COORDINACIÓN (RTT/2)')
        ventana = None if a.m5_toda else (hora(t0), hora(t1))
        r5 = m5(a.m5, ventana)
        if ventana and not r5:
            L.append(f'  AVISO: el fichero de M5 no cubre la misión ({ventana[0]}–{ventana[1]}): se analiza entero')
            ventana = None
            r5 = m5(a.m5)
        elif ventana:
            L.append(f'  Solo las muestras durante la misión ({ventana[0]}–{ventana[1]}); --m5-toda para el fichero entero')
        for v, r in r5.items():
            L.append('  ' + linea_prop(f'{v} ≤ 1 s (pérdidas = fallo)', r['ok'], r['n'], P0['M5']))
            if r['lat']:
                s = sorted(r['lat'])
                L.append(f'    latencia [ms]: media {num(sum(s) / len(s), 1)} · mediana {num(s[len(s) // 2], 1)} · '
                         f'P95 {num(s[int(0.95 * (len(s) - 1))], 1)} · máx. {num(s[-1], 1)}  (n válidas = {len(s)})')
            for ini, fin, k in r['cortes']:
                L.append(f'    CORTE DE ENLACE: {k} muestras seguidas perdidas ({ini} – {fin})')
            if r['cortes']:
                L.append('    ' + linea_prop(f'{v} sin los cortes de enlace', r['ok_sin_corte'], r['n_sin_corte'], P0['M5']))
            met.append((v, 'M5', r['ok'], r['n']))
            if r['cortes']:
                met.append((v, 'M5_sin_cortes', r['ok_sin_corte'], r['n_sin_corte']))
            filas = [f for f in csv.DictReader(open(a.m5, encoding='utf-8')) if f['vehiculo'] == v
                     and (ventana is None or ventana[0] <= f['hora'][:8] <= ventana[1])]
            m5r[v] = {'serie': [None if f['perdida'] == 'True' or not f['latencia_ms'] else float(f['latencia_ms'])
                                for f in filas]}
        L.append('')

    # ---- telemetría ----
    tel = {}
    if a.telemetria:
        tel = telemetria(a.telemetria, t0, t1)
        L.append('TELEMETRÍA (registro_flota.py, 1 Hz, solo durante la misión)')
        for v, r in tel.items():
            modos = ', '.join(f'{k} {c} s' for k, c in sorted(r['modos'].items(), key=lambda x: -x[1]))
            L.append(f'  {v}: datos frescos {r["ok"]}/{r["n"]} ({pct(r["ok"] / r["n"])}); modos: {modos}')
            L.append(f'    distancia recorrida {num(r["dist"], 0)} m; en movimiento (> 0,2 m/s) {r["t_mov"]} s, '
                     f'velocidad media {num(r["v_mov"])} m/s, máx. {num(r["v_max"])} m/s')
            for k, b in sorted(r['bat'].items()):
                L.append(f'    batería {k} (n = {b["n"]}): {num(b["v_ini"])} → {num(b["v_fin"])} V (mín. '
                         f'{num(b["v_min"])} V); corriente media {num(b["i_media"], 1)} A, máx. {num(b["i_max"], 1)} A; '
                         f'potencia media {num(b["p_media"], 1)} W → {num(b["e_wh"], 1)} Wh en la misión; '
                         f'carga {b["pct_ini"]:.0f} → {b["pct_fin"]:.0f} %')
        L.append('  (cada autopiloto publica dos monitores de batería en el mismo tópico; el registro guarda el último:')
        L.append('   se separan por tensión. Energía = potencia media × duración de la misión: es una estimación)')
        L.append('')

    # ---- cámara ----
    cam = None
    if a.camara and os.path.exists(os.path.join(a.camara, 'capturas.csv')):
        cam = camara(a.camara, t0, t1)
        if cam:
            L.append(f'CÁMARA DEL USV1 ({cam["resumen"].get("sesion", os.path.basename(a.camara))}, '
                     f'{cam["resumen"].get("resolucion", "-")}; desfase de reloj {num(cam["desfase"])} s corregido)')
            L.append(f'  Capturas durante la misión: {cam["n"]} de {cam["n_sesion"]} de la sesión ({num(cam["dur"], 0)} s)')
            L.append('  ' + linea_prop('M2 cámara: capturas válidas', cam['validas'], cam['n'], P0.get('M2c', 0.90)))
            if cam['lat']:
                s = cam['lat']
                L.append('  ' + linea_prop('M3: latencia ≤ 500 ms', cam['lat_ok'], len(s), P0.get('M3', 0.90)))
                L.append(f'    latencia [ms]: media {num(sum(s) / len(s), 1)} · mediana {num(s[len(s) // 2], 1)} · '
                         f'P95 {num(s[int(0.95 * (len(s) - 1))], 1)} · máx. {num(s[-1], 1)}')
            L.append(f'  M9: frecuencia de captura {num(cam["frec"])} Hz (criterio ≥ 1 Hz → '
                     f'{"CUMPLE" if cam["frec"] and cam["frec"] >= 1 else "NO CUMPLE"}); intervalo máx. '
                     f'{num(cam["dt_max"])} s; huecos > 1 s: {cam["huecos"]}')
            if cam['motivos']:
                L.append(f'  motivos de capturas no válidas: {", ".join(sorted(cam["motivos"]))}')
            L.append(f'  muestras enviadas a la base: {cam["resumen"].get("enviadas", "-")}')
            L.append('')
            met.append(('USV1', 'M2c', cam['validas'], cam['n']))
            if cam['lat']:
                met.append(('USV1', 'M3', cam['lat_ok'], len(cam['lat'])))

    # ---- eventos ----
    L.append('EVENTOS DEL COORDINADOR')
    for t, txt in ev['eventos']:
        L.append(f'  {hora(t)}  {txt}')
    L.append('')
    figs = figuras(sal, mis, origen, None, datos, xte, m5r, f'Misión {nombre}') if (datos or m5r) else []
    if tel:
        figs.append(figura_telemetria(sal, tel, t0, f'Misión {nombre} — telemetría'))
    # ---- trazabilidad ----
    L.append('FICHEROS DE ORIGEN (sha256, 12 primeros caracteres)')
    for etiqueta, f in (('misión', a.mision), ('log', a.log), ('bag', fbag if a.bag else None), ('M5', a.m5),
                        ('telem.', a.telemetria),
                        ('cámara', os.path.join(a.camara, 'capturas.csv') if cam else None)):
        if f:
            L.append(f'  {etiqueta:7s} {os.path.basename(f)}  {sha(f)}')
    L.append(f'  Generado con analiza_mision.py el {datetime.now().strftime("%d/%m/%Y %H:%M")}')
    L.append('FICHEROS GENERADOS: resumen_analisis.txt, metricas.csv'
             + (', error_transversal.csv' if a.bag else '') + ''.join(', ' + os.path.basename(f) for f in figs))
    texto = '\n'.join(L)
    open(os.path.join(sal, 'resumen_analisis.txt'), 'w', encoding='utf-8').write(texto + '\n')
    with open(os.path.join(sal, 'metricas.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['mision', 'vehiculo', 'metrica', 'exitos', 'ensayos', 'proporcion', 'ic95_inf', 'ic95_sup',
                    'umbral', 'p_binomial'])
        for v, s in (('USV1', a1), ('USV2', a2)):
            if v in vs:
                met.append((v, 'M6', m6.get(v, len(s)), n))
        for v, m, k, nn in met:
            lo, hi = wilson(k, nn)
            w.writerow([nombre, v, m, k, nn, f'{k / nn:.4f}' if nn else '', f'{lo:.4f}', f'{hi:.4f}', P0[m],
                        f'{binom_sup(k, nn, P0[m]):.4g}'])
    print(texto)
    print(f'\nResultados en {sal}/')


if __name__ == '__main__':
    main()
