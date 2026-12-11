"""plot_cross_track_error: figura del error transversal (M4) de una misión del lago.

Lee error_transversal.csv (salida de analiza_mision.py, en <misión>/analysis/) y dibuja el error de
cada USV frente al tiempo, con las muestras en zona de giro marcadas y el umbral de M4 (2 m).
Fuente CMU Serif y ancho del informe; guarda <salida>.pdf y <salida>.png (300 ppp).

Uso:  python3 plot_cross_track_error.py <error_transversal.csv> <salida> [ymax_m] [alto_in] [filas]
Las figuras del informe se rehicieron después en Excel a partir de estos mismos datos
(figures/lake_missions/data).
"""
import sys, csv
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter, MultipleLocator
src, out = sys.argv[1], sys.argv[2]
ymax = float(sys.argv[3]) if len(sys.argv) > 3 else 4
alto = float(sys.argv[4]) if len(sys.argv) > 4 else 2.9
C1, C2, GR, TX = '#257de0', '#f47230', '#8a8a8a', '#191919'
plt.rcParams.update({'font.family': 'CMU Serif', 'font.size': 10, 'mathtext.fontset': 'cm',
    'axes.spines.top': False, 'axes.spines.right': False, 'axes.edgecolor': '#999999',
    'xtick.color': '#444444', 'ytick.color': '#444444', 'axes.labelcolor': TX})
r = list(csv.DictReader(open(src)))
t0 = min(float(x['t_epoch']) for x in r)
filas = int(sys.argv[5]) if len(sys.argv) > 5 else 1
tmax = max(float(x['t_epoch']) for x in r) - t0
fig, axs = plt.subplots(filas, 1, figsize=(6.3, alto), squeeze=False)
axs = [a[0] for a in axs]
for fi, ax in enumerate(axs):
    for k, c in (('USV1', C1), ('USV2', C2)):
        rr = [x for x in r if x['vehiculo'] == k]
        seg, last = [], None
        def flush():
            if seg: ax.plot([q[0] for q in seg], [q[1] for q in seg], lw=1.1, color=c, solid_capstyle='round')
        for x in rr:
            t = float(x['t_epoch']) - t0
            if last is not None and t - last > 2.5: flush(); seg = []
            seg.append((t, float(x['error_m']))); last = t
        flush()
        g = [(float(x['t_epoch']) - t0, float(x['error_m'])) for x in rr if x['zona_giro'] == '1']
        ax.plot([q[0] for q in g], [q[1] for q in g], ls='none', marker='o', ms=2.8, mfc='white', mec=c, mew=0.8)
    ax.axhline(2, color='#555555', ls='--', lw=0.9)
    if fi == filas-1: ax.set_xlabel('Tiempo desde el inicio de la misión (s)')
    ax.set_ylabel('Error transversal (m)')
    ax.set_ylim(0, ymax); ax.set_xlim(fi*tmax/filas, (fi+1)*tmax/filas + 2)
    ax.yaxis.set_major_locator(MultipleLocator(1))
    ax.grid(True, axis='y', color='#eeeeee', lw=0.6)
    fmt = FuncFormatter(lambda v, p: f'{v:g}'.replace('.', ','))
    ax.xaxis.set_major_formatter(fmt); ax.yaxis.set_major_formatter(fmt)
h = [Line2D([], [], color=C1, lw=1.2, label='USV1'), Line2D([], [], color=C2, lw=1.2, label='USV2'),
     Line2D([], [], color=GR, marker='o', ls='none', ms=3.5, mfc='white', label='Zona de giro'),
     Line2D([], [], color='#555555', ls='--', lw=0.9, label='Umbral de M4 (2 m)')]
axs[-1].legend(handles=h, frameon=False, loc='upper center', bbox_to_anchor=(0.5, -0.24*2.9/alto*filas), ncol=4, fontsize=9.5)
fig.tight_layout()
fig.savefig(out + '.pdf'); fig.savefig(out + '.png', dpi=300)
print(out, max(float(x['error_m']) for x in r))
