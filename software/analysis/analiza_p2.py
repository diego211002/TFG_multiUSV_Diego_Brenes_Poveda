#!/usr/bin/env python3
"""Analisis de la Prueba 2 de la Seccion 3.4.1 (sensores en mision continua): M2, M3 y M9.

Junta los dos registros de la prueba:
  - sensores_<fecha>.csv  (medidor_sensores, en la base): GPS, IMU y bateria de cada USV, por segundo.
  - capturas.csv          (camara_usv1, en la Jetson; se trae con descargar_datos_usv1.sh): una fila por
                          captura de la camara, con su validez y su latencia de adquisicion.
Metricas y criterios (Tabla 3.2 y Seccion 3.4.1):
  M2  disponibilidad de sensores: >= 90 % de las muestras validas (camara + sensores del autopiloto)
  M3  latencia de adquisicion de la camara (captura -> disponible en ROS 2, mismo reloj): >= 90 % de las
      muestras <= 500 ms
  M9  frecuencia media de captura de imagenes validas: >= 1 Hz
No necesita ROS: se ejecuta en WSL con python3.
Uso: python3 analiza_p2.py --camara <capturas.csv> [--sensores <sensores.csv>] [--salida informe_p2] [--nota ".."]
"""
import argparse
import csv
import statistics
from collections import defaultdict
from datetime import datetime


def pct(a, b):
    return 100.0 * a / b if b else 0.0


def est(v):
    s = sorted(v)
    n = len(s)
    q = lambda p: s[min(n - 1, int(round(p * (n - 1))))]
    return (f'media {statistics.mean(s):.1f}  desv {statistics.pstdev(s):.1f}  mín {s[0]:.1f}  '
            f'mediana {q(.5):.1f}  p95 {q(.95):.1f}  máx {s[-1]:.1f}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--camara', required=True)
    ap.add_argument('--sensores')
    ap.add_argument('--salida', default='informe_p2')
    ap.add_argument('--nota', default='')
    a = ap.parse_args()

    filas = list(csv.DictReader(open(a.camara)))
    n_cam = len(filas)
    validas = [f for f in filas if f['valida'] == '1']
    motivos = defaultdict(int)
    for f in filas:
        if f['valida'] != '1':
            motivos[f['motivo'] or '?'] += 1
    lat = [float(f['latencia_ms']) for f in validas if f['latencia_ms']]
    stamps = sorted(float(f['stamp_captura']) for f in validas if f['stamp_captura'])
    t_ini = float(filas[0]['t_epoch']) if filas else 0
    t_fin = float(filas[-1]['t_epoch']) if filas else 0
    dur_cam = t_fin - t_ini

    muestras = {('USV1', 'CÁMARA'): [n_cam, len(validas)]}
    dur_sens = 0
    if a.sensores:
        for f in csv.DictReader(open(a.sensores)):
            k = (f['vehiculo'], f['sensor'])
            muestras.setdefault(k, [0, 0])
            muestras[k][0] += 1
            muestras[k][1] += int(f['valido'])
            dur_sens = max(dur_sens, int(f['segundo']))

    L = ['=' * 78, 'PRUEBA 2 DE LA SECCIÓN 3.4.1: SENSORES EN MISIÓN CONTINUA (M2, M3, M9)', '=' * 78,
         f'Fecha del análisis: {datetime.now():%Y-%m-%d %H:%M}   Nota: {a.nota or "-"}',
         f'Cámara:   {a.camara}  ({n_cam} capturas en {dur_cam / 60:.1f} min)',
         f'Sensores: {a.sensores or "(no incluidos)"}' + (f'  ({dur_sens / 60:.1f} min)' if a.sensores else ''), '']

    # M2
    L.append('M2 — DISPONIBILIDAD DE SENSORES (criterio: ≥ 90 % de las muestras válidas)')
    L.append(f'  {"Vehículo":<9}{"Sensor":<9}{"Muestras":>10}{"Válidas":>10}{"Disponib.":>11}')
    for k in sorted(muestras):
        t, v = muestras[k]
        L.append(f'  {k[0]:<9}{k[1]:<9}{t:>10}{v:>10}{pct(v, t):>10.1f} %')
    tot = sum(t for t, _ in muestras.values())
    val = sum(v for _, v in muestras.values())
    peor = min(muestras, key=lambda k: pct(muestras[k][1], muestras[k][0]))
    m2 = pct(val, tot)
    L.append(f'  Global: {val}/{tot} = {m2:.1f} %  -> {"CUMPLE" if m2 >= 90 else "NO CUMPLE"}'
             f'   (sensor con menor disponibilidad: {peor[0]} {peor[1]}, '
             f'{pct(muestras[peor][1], muestras[peor][0]):.1f} %)')
    if motivos:
        L.append('  Capturas no válidas de la cámara: ' + ', '.join(f'{m} {c}' for m, c in motivos.items()))
    L.append('')

    # M3
    L.append('M3 — LATENCIA DE ADQUISICIÓN DE LA CÁMARA (criterio: ≥ 90 % de las muestras ≤ 500 ms)')
    if lat:
        ok = sum(1 for x in lat if x <= 500.0)
        m3 = pct(ok, n_cam)       # las capturas no validas cuentan como fuera de plazo
        L.append(f'  ≤ 500 ms: {ok}/{n_cam} = {m3:.1f} %  -> {"CUMPLE" if m3 >= 90 else "NO CUMPLE"}'
                 f'  (las capturas no válidas cuentan como fuera de plazo)')
        L.append(f'  Latencia [ms]: {est(lat)}')
    else:
        L.append('  Sin capturas válidas')
    L.append('')

    # M9
    L.append('M9 — FRECUENCIA DE CAPTURA DE IMÁGENES (criterio: ≥ 1 Hz de media)')
    if len(stamps) > 1:
        m9 = (len(stamps) - 1) / (stamps[-1] - stamps[0])
        dt = [b - x for x, b in zip(stamps[:-1], stamps[1:])]
        L.append(f'  {len(stamps)} imágenes válidas en {(stamps[-1] - stamps[0]) / 60:.1f} min -> {m9:.2f} Hz'
                 f'  -> {"CUMPLE" if m9 >= 1.0 else "NO CUMPLE"}')
        L.append(f'  Intervalo entre imágenes [s]: media {statistics.mean(dt):.3f}  máx {max(dt):.2f}')
    else:
        L.append('  Menos de dos imágenes válidas')
    L.append('')
    if dur_cam < 30 * 60:
        L.append(f'AVISO: la sesión de la cámara dura {dur_cam / 60:.1f} min; la prueba exige una misión '
                 f'continua de al menos 30 min.')
    with open(a.salida + '.log', 'w') as f:
        f.write('\n'.join(L) + '\n')
    print('\n'.join(L))
    print(f'\nGuardado en {a.salida}.log')


if __name__ == '__main__':
    main()
