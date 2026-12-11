#!/usr/bin/env python3
"""Prueba de banco de la vigilancia del enlace del USV1 (mecanismo 3 de recuperacion, M10).

Sustituye al coordinador (NO ejecutarlos a la vez): publica /coordinador/presencia cada 0,5 s, pone el
USV1 en GUIDED con /ap/mode_switch (el Pixhawk lo acepta sin GPS) y despues CORTA la presencia, como si
se perdiera el enlace con la base, pero sin tocar la red: asi la base sigue viendo /ap/status y mide
cuando aplica la Jetson el HOLD (esperado a los 5 s) y el RTL (a los 30 s; sin GPS el autopiloto puede
rechazarlo y el vehiculo queda en HOLD). Al final reanuda la presencia y comprueba que el modo NO cambia
(la reanudacion no es automatica). Termina dejando el USV1 en HOLD.

Requisitos: supervisor del agente y mision_usv1 v3 en marcha en la Jetson; base_jazzy en la base.
Uso: python3 prueba_vigilancia.py --salida /tmp/vig [--corte 40] [--sin-guided] [--nota "..."]
     --sin-guided: deja el USV1 en HOLD antes del corte (la vigilancia NO debe intervenir)
"""
import argparse
import signal
import socket
import threading
import time
from datetime import datetime

import rclpy
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy, HistoryPolicy
from rclpy.signals import SignalHandlerOptions
from ardupilot_msgs.msg import Status
from ardupilot_msgs.srv import ModeSwitch
from std_msgs.msg import Header

HOLD, RTL, GUIDED = 4, 11, 15
NOMBRE = {0: 'MANUAL', 4: 'HOLD', 10: 'AUTO', 11: 'RTL', 15: 'GUIDED'}
QOS_BE = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT, history=HistoryPolicy.KEEP_LAST)
QOS_STATUS = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                        durability=DurabilityPolicy.TRANSIENT_LOCAL, history=HistoryPolicy.KEEP_LAST)


class Prueba(Node):
    def __init__(self):
        super().__init__('prueba_vigilancia')
        self.presencia = True
        self.t_ult_presencia = None
        self.modo = None
        self.cambios = []          # (instante, modo)
        self.pub = self.create_publisher(Header, '/coordinador/presencia', QOS_BE)
        self.create_subscription(Status, '/ap/status', self.cb_st, QOS_STATUS)
        self.cli = self.create_client(ModeSwitch, '/ap/mode_switch')
        self.create_timer(0.5, self.tick)

    def tick(self):
        if self.presencia:
            h = Header()
            h.stamp = self.get_clock().now().to_msg()
            h.frame_id = 'prueba_vigilancia'
            self.pub.publish(h)
            self.t_ult_presencia = time.monotonic()

    def cb_st(self, m):
        if m.mode != self.modo:
            self.cambios.append((time.monotonic(), m.mode))
        self.modo = m.mode

    def pedir_modo(self, modo, intentos=5):
        for _ in range(intentos):
            r = ModeSwitch.Request()
            r.mode = modo
            fut = self.cli.call_async(r)
            fin = time.monotonic() + 3.0
            while time.monotonic() < fin and not fut.done():
                time.sleep(0.02)
            if fut.done() and fut.result() and fut.result().status:
                fin = time.monotonic() + 3.0
                while time.monotonic() < fin:
                    if self.modo == modo:
                        return True
                    time.sleep(0.05)
            time.sleep(0.5)
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--antes', type=float, default=10.0, help='s con presencia antes del corte')
    ap.add_argument('--corte', type=float, default=40.0, help='s sin presencia')
    ap.add_argument('--despues', type=float, default=15.0, help='s con presencia tras el corte')
    ap.add_argument('--sin-guided', action='store_true')
    ap.add_argument('--salida', default='/tmp/vig')
    ap.add_argument('--nota', default='')
    a = ap.parse_args()

    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    n = Prueba()
    ex = SingleThreadedExecutor()
    ex.add_node(n)
    threading.Thread(target=ex.spin, daemon=True).start()
    parar = {'v': False}
    signal.signal(signal.SIGINT, lambda *_: parar.__setitem__('v', True))
    inicio = datetime.now()
    L = []

    def out(txt):
        print(txt, flush=True)
        L.append(txt)

    def esperar(seg):
        fin = time.monotonic() + seg
        while time.monotonic() < fin and not parar['v']:
            time.sleep(0.1)

    caso = 'HOLD antes del corte (no debe intervenir)' if a.sin_guided else 'GUIDED antes del corte'
    out(f'== Prueba de la vigilancia del enlace del USV1 · {caso} ==')
    out('   1. Esperando /ap/status y el servicio /ap/mode_switch...')
    fin = time.monotonic() + 30
    while (n.modo is None or not n.cli.service_is_ready()) and time.monotonic() < fin and not parar['v']:
        time.sleep(0.2)
    if n.modo is None:
        out('   ERROR: no llega /ap/status (¿supervisor del agente en marcha?)')
        rclpy.try_shutdown()
        return
    out(f'      USV1 en {NOMBRE.get(n.modo, n.modo)}')

    out(f'   2. Publicando presencia {a.antes:.0f} s (la Jetson debe registrar "vigilancia del enlace ACTIVA")')
    esperar(a.antes / 2)
    objetivo = HOLD if a.sin_guided else GUIDED
    if not n.pedir_modo(objetivo):
        out(f'   ERROR: el USV1 no confirma {NOMBRE[objetivo]}')
        rclpy.try_shutdown()
        return
    out(f'      USV1 en {NOMBRE[objetivo]} (confirmado en /ap/status)')
    esperar(a.antes / 2)

    n.presencia = False
    time.sleep(0.6)
    t_corte = n.t_ult_presencia
    n_previos = len(n.cambios)
    out(f'   3. PRESENCIA CORTADA ({a.corte:.0f} s). Observando /ap/status...')
    ult_aviso = time.monotonic()
    while time.monotonic() - t_corte < a.corte and not parar['v']:
        for t, m in n.cambios[n_previos:]:
            out(f'      t = {t - t_corte:5.1f} s desde la última presencia: USV1 -> {NOMBRE.get(m, m)}')
        n_previos = len(n.cambios)
        if time.monotonic() - ult_aviso > 10:
            ult_aviso = time.monotonic()
            print(f'      ... {time.monotonic() - t_corte:4.0f} s sin presencia, USV1 en {NOMBRE.get(n.modo, n.modo)}',
                  flush=True)
        time.sleep(0.1)
    cambios_corte = [(t - t_corte, m) for t, m in n.cambios if t > t_corte]
    modo_fin_corte = n.modo

    out(f'   4. Presencia REANUDADA ({a.despues:.0f} s): el modo no debe cambiar')
    n.presencia = True
    n_previos = len(n.cambios)
    esperar(a.despues)
    cambios_despues = n.cambios[n_previos:]
    for t, m in cambios_despues:
        out(f'      Cambio tras reanudar: USV1 -> {NOMBRE.get(m, m)}')

    out('   5. Dejando el USV1 en HOLD')
    n.pedir_modo(HOLD)

    t_hold = next((t for t, m in cambios_corte if m == HOLD), None)
    t_rtl = next((t for t, m in cambios_corte if m == RTL), None)
    if a.sin_guided:
        ok = not cambios_corte
        ver = 'CORRECTO: la vigilancia no intervino' if ok else 'INCORRECTO: la vigilancia cambió el modo'
    else:
        ok = t_hold is not None and 4.5 <= t_hold <= 7.0 and not cambios_despues
        ver = ('CORRECTO' if ok else 'INCORRECTO') + (
            f': HOLD a {t_hold:.1f} s' if t_hold is not None else ': no se observó HOLD')
        if a.corte >= 31:
            ver += (f'; RTL a {t_rtl:.1f} s' if t_rtl is not None else
                    '; RTL no observado (normal sin GPS: revisar en el log de la Jetson que se pidió a los 30 s)')
        ver += '; sin reanudación automática' if not cambios_despues else '; ¡el modo cambió al reanudar!'

    R = ['', '=' * 78, 'PRUEBA DE LA VIGILANCIA DEL ENLACE DEL USV1 (mecanismo 3, M10)', '=' * 78,
         f'Inicio:   {inicio:%Y-%m-%d %H:%M:%S}   equipo: {socket.gethostname()}',
         f'Caso:     {caso}', f'Nota:     {a.nota or "-"}',
         'Esperado: HOLD a 5 s sin presencia (margen 4,5–7 s), RTL a 30 s si sigue en ese HOLD, '
         'y ningún cambio al volver la presencia.', '',
         'Cambios de modo durante el corte (s desde la última presencia):']
    R += [f'  {t:6.1f} s  -> {NOMBRE.get(m, m)}' for t, m in cambios_corte] or ['  (ninguno)']
    R += [f'Modo al final del corte: {NOMBRE.get(modo_fin_corte, modo_fin_corte)}', '', f'RESULTADO: {ver}']
    print('\n'.join(R), flush=True)
    with open(a.salida + '.log', 'w') as f:
        f.write('\n'.join(L + R) + '\n')
    n.destroy_node()
    rclpy.try_shutdown()


if __name__ == '__main__':
    main()
