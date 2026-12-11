#!/usr/bin/env python3
"""diagnostico_usv: diagnóstico de UN vehículo desde la base, tras el montaje.

Tres partes:
  1. DATOS: qué llega del autopiloto en ~12 s (tasa y último valor): estado/modo, GPS (fix, satélites),
     posición del EKF, batería (tensión), IMU y reloj.
  2. PARÁMETROS: lee del autopiloto una lista de parámetros clave (identidad, GPS, batería, failsafes,
     enlace) y los muestra. USV1: servicio /ap/get_parameters (DDS de ArduPilot). USV2: nodo de parámetros
     de MAVROS (/usv2/mavros/param). Si el servicio no existe, lo dice (se revisan en Mission Planner).
  3. COMANDOS SENCILLOS, sin armar ni mover motores: cambia de modo (a HOLD, o a MANUAL si ya estaba en
     HOLD), comprueba que el autopiloto lo confirma y vuelve al modo inicial. Además, PreArm:
     USV1 con /ap/prearm_check si existe; USV2 recogiendo los mensajes PreArm del autopiloto (~35 s).

Uso (dentro de base_jazzy):  python3 diagnostico_usv.py --usv 1|2 [--salida /tmp/diag] [--sin-comandos]
"""
import argparse
import math
import time
from datetime import datetime

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy, HistoryPolicy
from rcl_interfaces.srv import GetParameters
from sensor_msgs.msg import NavSatFix, BatteryState, Imu

QOS_BE = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT, history=HistoryPolicy.KEEP_LAST)
QOS_STATUS = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                        durability=DurabilityPolicy.TRANSIENT_LOCAL, history=HistoryPolicy.KEEP_LAST)
QOS_REL = QoSProfile(depth=10, reliability=ReliabilityPolicy.RELIABLE, history=HistoryPolicy.KEEP_LAST)

MODOS_AP = {0: 'MANUAL', 1: 'ACRO', 3: 'STEERING', 4: 'HOLD', 5: 'LOITER', 6: 'FOLLOW', 7: 'SIMPLE',
            10: 'AUTO', 11: 'RTL', 12: 'SMART_RTL', 15: 'GUIDED', 16: 'INITIALISING'}
FIX = {-1: 'SIN FIX', 0: 'FIX', 1: 'FIX (SBAS)', 2: 'FIX (GBAS/RTK)'}
FIX_GPSRAW = {0: 'sin GPS', 1: 'sin fix', 2: 'fix 2D', 3: 'fix 3D', 4: 'DGPS', 5: 'RTK float', 6: 'RTK fijo'}

PARAMS_COMUNES = [
    ('MAV_SYSID', 'identidad MAVLink'), ('FRAME_CLASS', '2 = barco'),
    ('GPS1_TYPE', '0 = sin GPS'), ('SERIAL3_PROTOCOL', '5 = GPS'),
    ('COMPASS_USE', 'brújula 1 usada'), ('COMPASS_USE2', 'brújula 2 usada'),
    ('BATT_MONITOR', '0 = sin medir batería'), ('BATT_CAPACITY', 'mAh'),
    ('BATT_LOW_VOLT', 'V'), ('BATT_FS_LOW_ACT', 'acción batería baja'),
    ('BATT_CRT_VOLT', 'V'), ('BATT_FS_CRT_ACT', 'acción batería crítica'),
    ('FS_ACTION', 'acción failsafe RC/GCS'), ('FS_THR_ENABLE', 'failsafe de emisora'),
    ('FS_GCS_ENABLE', 'failsafe de GCS'), ('FS_OPTIONS', 'bit 0 = actúa en HOLD'),
    ('FS_EKF_ACTION', 'acción failsafe EKF'), ('ARMING_CHECK', 'comprobaciones de armado'),
    ('MAV_GCS_SYSID', 'sysid de la GCS'), ('MAV_GCS_SYSID_HI', 'rango de GCS'),
    ('SERIAL1_PROTOCOL', 'TELEM1 (RFD900x: 2)'),
]
PARAMS_USV = {
    1: [('DDS_ENABLE', '1 = DDS activo'), ('SERIAL0_PROTOCOL', 'USB'), ('SERIAL8_PROTOCOL', '45 = DDS por USB')],
    2: [('NET_ENABLE', 'Ethernet activo'), ('NET_DHCP', 'DHCP'), ('NET_P1_TYPE', 'puerto de red 1'),
        ('NET_P1_PROTOCOL', '2 = MAVLink2')],
}


def valor(pv):
    t = pv.type
    if t == 0:
        return None
    return {1: pv.bool_value, 2: pv.integer_value, 3: round(pv.double_value, 4), 4: pv.string_value}.get(t, '?')


class Diagnostico(Node):
    def __init__(self, usv, salida):
        super().__init__(f'diagnostico_usv{usv}')
        self.usv = usv
        self.lineas = []
        self.salida = salida
        self.datos = {}          # clave -> {'n': int, 't0': float, 'ult': msg}
        self.textos = []         # (t, texto) de STATUSTEXT (USV2)
        self.t_ini = time.monotonic()
        if usv == 1:
            from ardupilot_msgs.msg import Status
            from builtin_interfaces.msg import Time
            from geographic_msgs.msg import GeoPoseStamped
            self.sub('estado', Status, '/ap/status', QOS_STATUS)
            self.sub('gps', NavSatFix, '/ap/navsat', QOS_BE)
            self.sub('ekf', GeoPoseStamped, '/ap/geopose/filtered', QOS_BE)
            self.sub('bateria', BatteryState, '/ap/battery', QOS_BE)
            self.sub('imu', Imu, '/ap/imu/experimental/data', QOS_BE)
            self.sub('reloj', Time, '/ap/time', QOS_BE)
        else:
            from mavros_msgs.msg import State, GPSRAW, StatusText
            self.sub('estado', State, '/usv2/mavros/state', QOS_REL)
            self.sub('gps', NavSatFix, '/usv2/mavros/global_position/raw/fix', QOS_BE)
            self.sub('gpsraw', GPSRAW, '/usv2/mavros/gpsstatus/gps1/raw', QOS_BE)
            self.sub('ekf', NavSatFix, '/usv2/mavros/global_position/global', QOS_BE)
            self.sub('bateria', BatteryState, '/usv2/mavros/battery', QOS_BE)
            self.sub('imu', Imu, '/usv2/mavros/imu/data', QOS_BE)
            self.create_subscription(StatusText, '/usv2/mavros/statustext/recv',
                                     lambda m: self.textos.append((time.monotonic(), m.text)), QOS_REL)

    # ------------------------------------------------------------------ utilidades
    def sub(self, clave, tipo, topico, qos):
        self.datos[clave] = {'n': 0, 't0': None, 'ult': None, 'topico': topico}

        def cb(m, c=clave):
            d = self.datos[c]
            if d['t0'] is None:
                d['t0'] = time.monotonic()
            d['n'] += 1
            d['ult'] = m
        self.create_subscription(tipo, topico, cb, qos)

    def out(self, txt=''):
        print(txt, flush=True)
        self.lineas.append(txt)

    def girar(self, s):
        fin = time.monotonic() + s
        while time.monotonic() < fin:
            rclpy.spin_once(self, timeout_sec=0.05)

    def llamar(self, cli, req, t=5.0):
        if not cli.wait_for_service(timeout_sec=t):
            return None
        fut = cli.call_async(req)
        fin = time.monotonic() + t
        while not fut.done() and time.monotonic() < fin:
            rclpy.spin_once(self, timeout_sec=0.05)
        return fut.result() if fut.done() else None

    def servicio_existe(self, nombre):
        return any(n == nombre for n, _ in self.get_service_names_and_types())

    def modo(self):
        m = self.datos['estado']['ult']
        if m is None:
            return None
        return MODOS_AP.get(m.mode, str(m.mode)) if self.usv == 1 else m.mode

    # ------------------------------------------------------------------ 1. datos
    def parte_datos(self, ventana=12.0):
        self.out(f'== 1. DATOS DEL AUTOPILOTO ({ventana:.0f} s) ==')
        self.girar(ventana)
        res = {}
        for c, d in self.datos.items():
            hz = d['n'] / ventana if d['n'] else 0.0
            res[c] = hz
            est = 'OK ' if d['n'] else 'NO '
            det = self.detalle(c, d['ult'])
            self.out(f'   [{est}] {c:<8} {d["topico"]:<44} {hz:6.1f} Hz  {det}')
        return res

    def detalle(self, c, m):
        if m is None:
            return 'sin datos'
        if c == 'estado':
            if self.usv == 1:
                fs = list(m.failsafe) if hasattr(m, 'failsafe') else []
                return (f'modo {MODOS_AP.get(m.mode, m.mode)}, {"ARMADO" if m.armed else "desarmado"}'
                        + (f', failsafe {fs}' if fs else ''))
            return f'conectado={m.connected}, modo {m.mode}, {"ARMADO" if m.armed else "desarmado"}'
        if c in ('gps', 'ekf') and isinstance(m, NavSatFix):
            ok = m.status.status >= 0 and not (abs(m.latitude) < 1e-6 and abs(m.longitude) < 1e-6)
            pos = f'{m.latitude:.6f}, {m.longitude:.6f}' if ok else 'sin posición'
            return f'{FIX.get(m.status.status, m.status.status)}, {pos}'
        if c == 'gpsraw':
            return f'{FIX_GPSRAW.get(m.fix_type, m.fix_type)}, {m.satellites_visible} satélites'
        if c == 'ekf':    # GeoPoseStamped (USV1)
            p = m.pose.position
            if abs(p.latitude) < 1e-6 and abs(p.longitude) < 1e-6:
                return 'sin posición (0, 0)'
            return f'{p.latitude:.6f}, {p.longitude:.6f}'
        if c == 'bateria':
            v = m.voltage
            pct = f', {m.percentage * 100:.0f} %' if m.percentage == m.percentage and m.percentage > 0 else ''
            return f'{v:.2f} V{pct}' if v == v and v > 0.5 else f'{v:.2f} V (¿sin módulo de potencia?)'
        if c == 'imu':
            a = m.linear_acceleration
            g = math.sqrt(a.x ** 2 + a.y ** 2 + a.z ** 2)
            return f'|a| = {g:.2f} m/s² (en reposo ≈ 9,8)'
        if c == 'reloj':
            return f'{datetime.fromtimestamp(m.sec + m.nanosec * 1e-9):%Y-%m-%d %H:%M:%S} (hora del autopiloto)'
        return ''

    # ------------------------------------------------------------------ 2. parámetros
    def parte_parametros(self):
        self.out('== 2. PARÁMETROS ==')
        nombres = PARAMS_COMUNES + PARAMS_USV[self.usv]
        if self.usv == 1:
            srv = '/ap/get_parameters'
        else:
            cand = [n for n, t in self.get_service_names_and_types()
                    if n.startswith('/usv2/mavros/param') and n.endswith('/get_parameters')]
            srv = cand[0] if cand else '/usv2/mavros/param/get_parameters'
        if not self.servicio_existe(srv):
            self.girar(2.0)
        if not self.servicio_existe(srv):
            self.out(f'   [NO ] no existe el servicio {srv}: revisar los parámetros en Mission Planner')
            return None
        cli = self.create_client(GetParameters, srv)
        req = GetParameters.Request()
        req.names = [n for n, _ in nombres]
        r = self.llamar(cli, req, 8.0)
        if r is None:
            self.out(f'   [NO ] {srv} no respondió en 8 s')
            return None
        leidos = 0
        for (n, desc), pv in zip(nombres, r.values):
            v = valor(pv)
            if v is not None:
                leidos += 1
            self.out(f'   {n:<18} = {"-" if v is None else v!s:<10}  ({desc})')
        self.out(f'   Leídos {leidos}/{len(nombres)} por {srv}' +
                 ('  («-» = no existe en este firmware o no se ha descargado)' if leidos < len(nombres) else ''))
        return leidos

    # ------------------------------------------------------------------ 3. comandos
    def cambiar_modo(self, destino):
        if self.usv == 1:
            from ardupilot_msgs.srv import ModeSwitch
            num = {v: k for k, v in MODOS_AP.items()}[destino]
            cli = self.create_client(ModeSwitch, '/ap/mode_switch')
            req = ModeSwitch.Request()
            req.mode = num
            t0 = time.monotonic()
            r = self.llamar(cli, req, 5.0)
            if r is None:
                return False, 'el servicio /ap/mode_switch no respondió', None
            if not r.status:
                return False, f'rechazado (sigue en {MODOS_AP.get(r.curr_mode, r.curr_mode)})', None
        else:
            from mavros_msgs.srv import SetMode
            cli = self.create_client(SetMode, '/usv2/mavros/set_mode')
            req = SetMode.Request()
            req.custom_mode = destino
            t0 = time.monotonic()
            r = self.llamar(cli, req, 5.0)
            if r is None:
                return False, 'el servicio /usv2/mavros/set_mode no respondió', None
            if not r.mode_sent:
                return False, 'MAVROS no pudo enviar el cambio', None
        fin = time.monotonic() + 5.0
        while time.monotonic() < fin:
            rclpy.spin_once(self, timeout_sec=0.05)
            if self.modo() == destino:
                return True, 'confirmado', (time.monotonic() - t0) * 1000
        return False, f'no confirmado en 5 s (modo leído: {self.modo()})', None

    def parte_comandos(self):
        self.out('== 3. COMANDOS SENCILLOS (sin armar ni mover motores) ==')
        ini = self.modo()
        m = self.datos['estado']['ult']
        if ini is None:
            self.out('   [NO ] no se conoce el modo actual (no llega el estado): no se prueban comandos')
            return False
        if (self.usv == 1 and m.armed) or (self.usv == 2 and m.armed):
            self.out('   [NO ] el vehículo está ARMADO: por seguridad no se cambian modos')
            return False
        destino = 'MANUAL' if ini == 'HOLD' else 'HOLD'
        ok1, mot1, ms1 = self.cambiar_modo(destino)
        self.out(f'   [{"OK " if ok1 else "NO "}] {ini} → {destino}: {mot1}' + (f' en {ms1:.0f} ms' if ms1 else ''))
        ok2, mot2, ms2 = self.cambiar_modo(ini)
        self.out(f'   [{"OK " if ok2 else "NO "}] {destino} → {ini} (vuelta al inicial): {mot2}'
                 + (f' en {ms2:.0f} ms' if ms2 else ''))
        return ok1 and ok2

    def parte_prearm(self):
        self.out('== 4. PREARM (qué impediría armar) ==')
        if self.usv == 1:
            if self.servicio_existe('/ap/prearm_check'):
                from std_srvs.srv import Trigger
                r = self.llamar(self.create_client(Trigger, '/ap/prearm_check'), Trigger.Request(), 5.0)
                if r is None:
                    self.out('   [NO ] /ap/prearm_check no respondió')
                else:
                    self.out(f'   [{"OK " if r.success else "AVI"}] {"PreArm superado" if r.success else "PreArm NO superado"}'
                             + (f': {r.message}' if r.message else ''))
                    if not r.success:
                        self.out('         (el motivo concreto se ve en Mission Planner, pestaña Messages)')
                return
            self.out('   [ - ] /ap/prearm_check no existe en este firmware: revisar en Mission Planner (Messages)')
            return
        espera = max(0.0, 35.0 - (time.monotonic() - self.t_ini))
        if espera > 0:
            self.out(f'   Recogiendo mensajes del autopiloto ({espera:.0f} s más; repite los PreArm cada ~30 s)...')
            self.girar(espera)
        pre = sorted({t for _, t in self.textos if 'prearm' in t.lower()})
        if pre:
            for t in pre:
                self.out(f'   [AVI] {t}')
        else:
            self.out('   [OK ] ningún mensaje PreArm en 35 s')
        otros = [t for _, t in self.textos if 'prearm' not in t.lower()]
        for t in otros[-5:]:
            self.out(f'         mensaje: {t}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--usv', type=int, choices=[1, 2], required=True)
    ap.add_argument('--salida', default='/tmp/diagnostico')
    ap.add_argument('--sin-comandos', action='store_true')
    a = ap.parse_args()
    rclpy.init()
    n = Diagnostico(a.usv, a.salida)
    n.out('=' * 78)
    n.out(f'DIAGNÓSTICO DEL USV{a.usv} — {datetime.now():%Y-%m-%d %H:%M:%S}')
    n.out('=' * 78)
    hz = n.parte_datos()
    n.out()
    leidos = n.parte_parametros()
    n.out()
    cmd = None
    if a.sin_comandos:
        n.out('== 3. COMANDOS: omitidos (--sin-comandos) ==')
    else:
        cmd = n.parte_comandos()
    n.out()
    n.parte_prearm()
    n.out()
    n.out('== RESUMEN ==')
    faltan = [c for c, v in hz.items() if v == 0]
    n.out(f'   Datos:      {"todos llegan" if not faltan else "FALTAN: " + ", ".join(faltan)}')
    n.out(f'   Parámetros: {"no legibles por ROS 2 (usar Mission Planner)" if leidos is None else f"{leidos} leídos"}')
    n.out(f'   Comandos:   {"omitidos" if cmd is None else ("responde" if cmd else "NO responde bien")}')
    with open(a.salida + '.log', 'w') as f:
        f.write('\n'.join(n.lineas) + '\n')
    n.destroy_node()
    rclpy.try_shutdown()


if __name__ == '__main__':
    main()
