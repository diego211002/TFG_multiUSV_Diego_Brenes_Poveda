"""Figura de una misión del lago: (a) trayectoria planificada frente a la real, (b) error transversal.
Uso: python3 fig_mision.py <carpeta_mision> <analisis_dir> <salida_sin_ext> [HH:MM:SS_inicio] [HH:MM:SS_fin] [corte_usv1] """
import sys, csv, math, yaml, re
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
d, an, out = sys.argv[1], sys.argv[2], sys.argv[3]
ini = sys.argv[4] if len(sys.argv) > 4 else None
fin = sys.argv[5] if len(sys.argv) > 5 else None
corte = sys.argv[6] if len(sys.argv) > 6 else None
C1, C2, GR, TX = '#257de0', '#f47230', '#8a8a8a', '#191919'
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 9, 'axes.spines.top': False,
                     'axes.spines.right': False, 'axes.edgecolor': '#999999', 'axes.labelcolor': TX,
                     'xtick.color': '#555555', 'ytick.color': '#555555', 'axes.formatter.use_locale': False})
m = yaml.safe_load(open(f'{d}/mision.yaml'))
wps = [tuple(map(float, w)) for w in m['waypoints']]
H = tuple(map(float, m['punto_espera'])); L2 = tuple(map(float, m['llegada_usv2'])) if m.get('llegada_usv2') else H
R = float(m.get('radio_aceptacion', 4))
lat0, lon0 = H
def xy(la, lo):
    return ((lo - lon0) * 111320 * math.cos(math.radians(lat0)), (la - lat0) * 110540)
tel = list(csv.DictReader(open(f'{d}/telemetria.csv')))
if ini: tel = [r for r in tel if r['hora_base'] >= ini]
if fin: tel = [r for r in tel if r['hora_base'] <= fin]
ex = list(csv.DictReader(open(f'{an}/error_transversal.csv')))
t0 = min(float(r['t_epoch']) for r in ex)
fig, (a, b) = plt.subplots(1, 2, figsize=(10.5, 4.3), gridspec_kw={'width_ratios': [1, 1.25]})
# (a) trayectoria
P = [xy(*w) for w in wps]
pH, pL = xy(*H), xy(*L2)
a.plot([p[0] for p in P] + [pH[0]], [p[1] for p in P] + [pH[1]], ls='--', lw=1.1, color=GR, zorder=1)
a.plot([P[-1][0], pL[0]], [P[-1][1], pL[1]], ls=':', lw=1.1, color=GR, zorder=1)
for i, p in enumerate(P, 1):
    a.add_patch(plt.Circle(p, R, fill=False, ls='-', lw=0.6, color='#bbbbbb', zorder=0))
    a.plot(*p, marker='o', ms=4, color=TX, zorder=4)
    a.annotate(f'WP{i}', p, xytext=(4, 4), textcoords='offset points', fontsize=8, color=TX)
a.plot(*pH, marker='s', ms=5, color=TX, ls='none', zorder=4); a.annotate('H', pH, xytext=(4, -10), textcoords='offset points', fontsize=8)
a.plot(*pL, marker='D', ms=4, color=TX, ls='none', zorder=4)
for k, c, lab in (('usv1', C1, 'USV1'), ('usv2', C2, 'USV2')):
    pts = [xy(float(r[f'{k}_lat']), float(r[f'{k}_lon'])) for r in tel if r[f'{k}_lat'] and not (k == 'usv1' and corte and r['hora_base'] > corte)]
    a.plot([p[0] for p in pts], [p[1] for p in pts], lw=1.6, color=c, zorder=3)
if corte:
    r = next(r for r in tel if r['hora_base'] >= corte)
    p = xy(float(r['usv1_lat']), float(r['usv1_lon']))
    a.plot(*p, marker='x', ms=8, mew=2, color='#ec4647', zorder=5)
a.set_aspect('equal'); a.set_xlabel('Este (m)'); a.set_ylabel('Norte (m)')
a.grid(True, color='#eeeeee', lw=0.6); a.set_title('(a) Trayectorias', fontsize=10, loc='left')
hand = [Line2D([], [], color=C1, lw=1.6, label='USV1 (real)'), Line2D([], [], color=C2, lw=1.6, label='USV2 (real)'),
        Line2D([], [], color=GR, ls='--', lw=1.1, label='Ruta planificada'),
        Line2D([], [], color=TX, marker='o', ls='none', ms=4, label='Punto de muestreo'),
        Line2D([], [], color=TX, marker='s', ls='none', ms=5, label='Punto de espera (USV1)'),
        Line2D([], [], color=TX, marker='D', ls='none', ms=4, label='Llegada (USV2)')]
if corte: hand.append(Line2D([], [], color='#ec4647', marker='x', ls='none', ms=7, mew=2, label='Contacto con obstáculo'))
a.legend(handles=hand, fontsize=7.5, frameon=False, loc='upper center', bbox_to_anchor=(0.5, -0.16), ncol=2)
# (b) error transversal
for k, c in (('USV1', C1), ('USV2', C2)):
    rr = [r for r in ex if r['vehiculo'] == k]
    segs, cur, last = [], [], None
    for r in rr:
        t = float(r['t_epoch']) - t0
        if last is not None and t - last > 2.5: segs.append(cur); cur = []
        cur.append((t, float(r['error_m']))); last = t
    segs.append(cur)
    for j, s in enumerate(segs):
        b.plot([q[0] for q in s], [q[1] for q in s], lw=1.3, color=c, label=k if j == 0 else None)
    g = [(float(r['t_epoch']) - t0, float(r['error_m'])) for r in rr if r['zona_giro'] == '1']
    b.plot([q[0] for q in g], [q[1] for q in g], ls='none', marker='o', ms=3.2, mfc='white', mec=c, mew=0.9)
b.axhline(2, color='#555555', ls='--', lw=1)
b.set_xlabel('Tiempo desde el inicio de la misión (s)'); b.set_ylabel('Error transversal (m)')
b.set_ylim(bottom=0); b.grid(True, axis='y', color='#eeeeee', lw=0.6)
b.set_title('(b) Error transversal a 1 Hz', fontsize=10, loc='left')
h2 = [Line2D([], [], color=C1, lw=1.3, label='USV1'), Line2D([], [], color=C2, lw=1.3, label='USV2'),
      Line2D([], [], color=GR, marker='o', ls='none', ms=3.5, mfc='white', label='Zona de giro'),
      Line2D([], [], color='#555555', ls='--', lw=1, label='Umbral de M4 (2 m)')]
b.legend(handles=h2, fontsize=7.5, frameon=False, loc='upper center', bbox_to_anchor=(0.5, -0.16), ncol=4)
from matplotlib.ticker import FuncFormatter
fmt = FuncFormatter(lambda v, p: (f'{v:g}').replace('.', ',').replace('-', '−'))
for ax in (a, b): ax.xaxis.set_major_formatter(fmt); ax.yaxis.set_major_formatter(fmt)
fig.tight_layout()
fig.savefig(out + '.pdf'); fig.savefig(out + '.png', dpi=200)
fig.canvas.draw()
ren = fig.canvas.get_renderer()
for ax, suf in ((a, '_trayectorias'), (b, '_error')):
    bb = ax.get_tightbbox(ren)
    for lg in [ax.get_legend()]:
        if lg: bb = matplotlib.transforms.Bbox.union([bb, lg.get_window_extent(ren)])
    bb = bb.transformed(fig.dpi_scale_trans.inverted()).expanded(1.02, 1.03)
    fig.savefig(out + suf + '.png', dpi=200, bbox_inches=bb)
print('ok', out)
