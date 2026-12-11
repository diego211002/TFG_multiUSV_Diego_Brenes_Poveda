#!/usr/bin/env python3
"""Prueba 1 de la Seccion 3.4.1: ciclo de arranque y respuesta a comandos (M1).

Cada ejecucion prueba UN vehiculo (--vehiculo USV1 o USV2), 25 ciclos por vehiculo:
  1. Arranque: el operador reinicia el autopiloto (USV1: desconectar y conectar el USB
     del Pixhawk 1 con el agente en marcha; USV2: apagar y encender el Pixhawk 2).
     El script detecta automaticamente la perdida de comunicacion.
  2. Comunicacion autopiloto - ROS 2: se mide el tiempo desde que el operador indica el
     encendido hasta que la base recibe de nuevo el estado del vehiculo
     (USV1: /ap/status recibido y servicio /ap/mode_switch respondiendo a una consulta de
     comprobacion sin efecto, el cambio al modo actual; USV2: /usv2/mavros/state con
     connected=True y COMMAND_ACK del autopiloto a un comando sin efecto,
     MAV_CMD_REQUEST_MESSAGE de SYS_STATUS).
  3. Comando de prueba: se envia HOLD y se confirma en el estado del vehiculo.
Resultado binario por ciclo: EXITO o FALLA.

Salidas (se reescriben al final de cada ciclo, por si la prueba se interrumpe):
  <salida>.log (informe) y <salida>.csv (un registro por ciclo y vehiculo).
"""
import argparse
import subprocess
import csv
import socket
import statistics
import sys
import threading
import time
from datetime import datetime

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy, HistoryPolicy

from ardupilot_msgs.msg import Status
from ardupilot_msgs.srv import ModeSwitch
from geographic_msgs.msg import GeoPoseStamped
from mavros_msgs.msg import State
from mavros_msgs.srv import CommandLong, SetMode
from sensor_msgs.msg import Imu, NavSatFix

MODOS_AP = {0: 'MANUAL', 4: 'HOLD', 10: 'AUTO', 11: 'RTL', 15: 'GUIDED'}
QOS_BE = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT,
                    history=HistoryPolicy.KEEP_LAST)
QOS_STATUS = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                        durability=DurabilityPolicy.TRANSIENT_LOCAL,
                        history=HistoryPolicy.KEEP_LAST)

PERDIDA_USV1_S = 2.0      # sin mensajes /ap/... durante este tiempo -> USV1 sin comunicacion
PERDIDA_USV2_S = 3.0      # sin mensajes de MAVROS durante este tiempo -> USV2 sin comunicacion
MAX_APAGADO_S = 120.0     # tiempo maximo para detectar el apagado
MAX_ARRANQUE_S = 120.0    # tiempo maximo para recuperar la comunicacion
MAX_CONFIRMACION_S = 5.0  # tiempo maximo para confirmar el comando
DIAG_SERVICIO_S = 10.0    # USV1: telemetria sin servicio durante este tiempo -> diagnostico automatico
COMANDO = 'HOLD'
APAGAR = {'USV1': 'DESCONECTA el USB del Pixhawk 1', 'USV2': 'APAGA el Pixhawk 2'}
ENCENDER = {'USV1': 'CONECTA el USB del Pixhawk 1', 'USV2': 'ENCIENDE el Pixhawk 2'}
VIA = {'USV1': 'DDS', 'USV2': 'MAVROS'}


class Nodo(Node):
    def __init__(self):
        super().__init__('prueba_m1_ciclos')
        self.ult1 = 0.0                    # ultimo mensaje cualquiera del USV1
        self.status1 = (0.0, None)         # (instante, modo)
        self.modo1_num = 0                 # modo actual del USV1 (numero de ArduRover)
        self.ult2 = 0.0                    # ultimo mensaje cualquiera del USV2
        self.state2 = (0.0, None, False)   # (instante, modo, connected)

        self.create_subscription(Status, '/ap/status', self.cb_status1, QOS_STATUS)
        self.create_subscription(GeoPoseStamped, '/ap/geopose/filtered', self.cb_any1, QOS_BE)
        self.create_subscription(State, '/usv2/mavros/state', self.cb_state2, QOS_BE)
        self.create_subscription(Imu, '/usv2/mavros/imu/data', self.cb_any2, QOS_BE)
        self.create_subscription(Imu, '/usv2/mavros/imu/data_raw', self.cb_any2, QOS_BE)
        self.create_subscription(NavSatFix, '/usv2/mavros/global_position/global', self.cb_any2, QOS_BE)

        self.cli1 = self.create_client(ModeSwitch, '/ap/mode_switch')
        self.cli2 = self.create_client(SetMode, '/usv2/mavros/set_mode')
        self.cli2_cmd = self.create_client(CommandLong, '/usv2/mavros/cmd/command')

    def cb_any1(self, _):
        self.ult1 = time.monotonic()

    def cb_status1(self, m):
        ahora = time.monotonic()
        self.ult1 = ahora
        self.status1 = (ahora, MODOS_AP.get(m.mode, str(m.mode)))
        self.modo1_num = m.mode

    def cb_any2(self, _):
        self.ult2 = time.monotonic()

    def cb_state2(self, m):
        ahora = time.monotonic()
        if m.connected:
            self.ult2 = ahora
        self.state2 = (ahora, m.mode, m.connected)

    def en_linea1(self):
        return time.monotonic() - self.ult1 < PERDIDA_USV1_S

    def en_linea2(self):
        return (time.monotonic() - self.ult2 < PERDIDA_USV2_S) and self.state2[2]

    def en_linea(self, v):
        return self.en_linea1() if v == 'USV1' else self.en_linea2()

    def spin(self, s=0.01):
        rclpy.spin_once(self, timeout_sec=s)


def esperar_enter(nodo, texto):
    """Muestra `texto` y sigue procesando ROS 2 hasta que el operador pulse Enter."""
    evento = threading.Event()

    def leer():
        try:
            sys.stdin.readline()
        finally:
            evento.set()

    print(texto, flush=True)
    threading.Thread(target=leer, daemon=True).start()
    while not evento.is_set():
        nodo.spin(0.005)
    return time.monotonic()


def estad(v):
    if not v:
        return None
    return {'n': len(v), 'media': statistics.mean(v), 'desv': statistics.pstdev(v),
            'min': min(v), 'max': max(v), 'p50': statistics.median(v)}


def escribir_salidas(a, VEH, filas, fecha_ini, ciclos_repetidos, terminada):
    with open(a.salida + '.csv', 'w', newline='') as f:
        campos = ['ciclo', 'vehiculo', 'hora', 't_telemetria_s', 't_comunicacion_s', 'modo_tras_arranque',
                  't_servicio_ms', 'servicio_ok', 't_confirmacion_ms', 'resultado', 'detalle',
                  'diag_proceso_nuevo', 'cliente_recreado']
        w = csv.DictWriter(f, fieldnames=campos)
        w.writeheader()
        w.writerows(filas)

    L = []
    L.append('=' * 78)
    L.append('PRUEBA 1 (SECCIÓN 3.4.1): CICLO DE ARRANQUE Y RESPUESTA A COMANDOS (M1)')
    L.append('=' * 78)
    L.append(f'Inicio:          {fecha_ini:%Y-%m-%d %H:%M:%S}')
    L.append(f'Última escritura:{datetime.now():%Y-%m-%d %H:%M:%S}' + ('' if terminada else '   (PRUEBA EN CURSO O INTERRUMPIDA)'))
    L.append(f'Equipo base:     {socket.gethostname()}')
    L.append(f'Nota:            {a.nota or "-"}')
    L.append('')
    L.append(f'Vehículo:        {" y ".join(f"{v} ({VIA[v]})" for v in VEH)}')
    L.append('')
    L.append('DEFINICIÓN DEL CICLO (opción A: reinicio del autopiloto)')
    if 'USV1' in VEH:
        L.append('  1. Arranque USV1: desconexión y conexión del USB del Pixhawk 1 (agente Micro-XRCE-DDS en')
        L.append('     marcha en la Jetson; el USB alimenta el Pixhawk 1).')
    if 'USV2' in VEH:
        L.append('  1. Arranque USV2: apagado y encendido del Pixhawk 2 (MAVROS en marcha en la base).')
    L.append('  2. Comunicación autopiloto - ROS 2, medida desde que el operador indica el encendido:')
    if 'USV1' in VEH:
        L.append('     USV1: recepción de /ap/status y respuesta del servicio /ap/mode_switch a una consulta')
        L.append('     de comprobación sin efecto (cambio al modo actual), repetida cada 1 s hasta que responde (DDS).')
        L.append('     Se registra también el tiempo hasta la primera telemetría (t_telemetría).')
    if 'USV2' in VEH:
        L.append('     USV2: recepción de /usv2/mavros/state con connected=True y COMMAND_ACK del autopiloto a un')
        L.append('     comando sin efecto (MAV_CMD_REQUEST_MESSAGE de SYS_STATUS), repetido cada 1 s (MAVLink + MAVROS).')
        L.append('     Se registra también el tiempo hasta la conexión de MAVROS (t_telemetría).')
    L.append(f'  3. Comando de prueba: {COMANDO}, confirmado en el estado publicado por el vehículo')
    L.append(f'     (máx. {MAX_CONFIRMACION_S:.0f} s).')
    L.append(f'  Falla de arranque si la comunicación no se recupera en {MAX_ARRANQUE_S:.0f} s.')
    if 'USV1' in VEH:
        L.append(f'  Diagnóstico automático (USV1): si hay telemetría pero el servicio no responde en {DIAG_SERVICIO_S:.0f} s,')
        L.append('  se llama al servicio desde un proceso nuevo (ros2 service call) y se recrea el cliente del nodo.')
        L.append('  ÉXITO* = el servicio solo respondió tras recrear el cliente (no cuenta como éxito estricto).')
    L.append('  Criterio de aceptación (Tabla 3.2 y Sección 3.4.1): tasa de éxito ≥ 90 % (ideal ≥ 95 %),')
    L.append('  n = 50 ciclos en total, 25 por vehículo.')
    L.append('  Sin armar el vehículo y sin hélices.')
    L.append('')

    L.append('1. RESULTADOS POR CICLO')
    L.append(f'  {"Ciclo":>5} {"Hora":>8}' + ''.join(f'  {v + " t_com(s)":>13} {"conf(ms)":>9} {"res.":>6} ' for v in VEH))
    ciclos = sorted({f['ciclo'] for f in filas})
    for c in ciclos:
        r = {f['vehiculo']: f for f in filas if f['ciclo'] == c}
        def cel(v):
            x = r.get(v)
            if not x:
                return f'{"-":>13} {"-":>9} {"-":>6}'
            tc = '-' if x['t_comunicacion_s'] is None else f'{x["t_comunicacion_s"]:.1f}'
            tf = '-' if x['t_confirmacion_ms'] is None else f'{x["t_confirmacion_ms"]:.0f}'
            et = {'EXITO': 'ÉXITO', 'EXITO_CLIENTE_RECREADO': 'ÉXITO*'}.get(x['resultado'], 'FALLA')
            return f'{tc:>13} {tf:>9} {et:>6}'
        hora = next(iter(r.values()))['hora']
        L.append(f'  {c:>5} {hora:>8}' + ''.join(f'  {cel(v)} ' for v in VEH))
    L.append('')

    L.append('2. RESUMEN POR VEHÍCULO')
    tot_n = tot_ok = 0
    for v in VEH:
        via = VIA[v]
        fv = [f for f in filas if f['vehiculo'] == v]
        n = len(fv)
        ok = sum(1 for f in fv if f['resultado'] == 'EXITO')
        tot_n += n
        tot_ok += ok
        tasa = ok * 100.0 / n if n else 0.0
        estado = ('cumple el ideal (≥95 %)' if tasa >= 95 else
                  'cumple el marginal (≥90 %)' if tasa >= 90 else 'NO cumple (<90 %)') if n else '-'
        nrec = sum(1 for f in fv if f['resultado'] == 'EXITO_CLIENTE_RECREADO')
        L.append(f'  {v} ({via}): ciclos {n}, éxitos {ok}, fallas {n - ok}, tasa de éxito {tasa:.1f} % -> {estado}')
        if nrec:
            L.append(f'    De las fallas, {nrec} se recuperaron recreando el cliente (ÉXITO*): '
                     f'tasa con esa mitigación {(ok + nrec) * 100.0 / n:.1f} %')
        diags = [f for f in fv if f.get('diag_proceso_nuevo')]
        if diags:
            nresp = sum(1 for f in diags if f['diag_proceso_nuevo'] == 'responde')
            L.append(f'    Diagnóstico con proceso nuevo: {nresp} de {len(diags)} casos respondió el servicio')
        s0 = estad([f['t_telemetria_s'] for f in fv if f['t_telemetria_s'] is not None])
        s1 = estad([f['t_comunicacion_s'] for f in fv if f['t_comunicacion_s'] is not None])
        if s0:
            L.append(f'    Tiempo hasta la primera telemetría [s]:  media {s0["media"]:.1f}  desv {s0["desv"]:.1f}  '
                     f'mín {s0["min"]:.1f}  mediana {s0["p50"]:.1f}  máx {s0["max"]:.1f}')
        s2 = estad([f['t_confirmacion_ms'] for f in fv if f['t_confirmacion_ms'] is not None])
        if s1:
            L.append(f'    Tiempo hasta comunicación con ROS 2 [s]: media {s1["media"]:.1f}  desv {s1["desv"]:.1f}  '
                     f'mín {s1["min"]:.1f}  mediana {s1["p50"]:.1f}  máx {s1["max"]:.1f}')
        if s2:
            L.append(f'    Tiempo de confirmación del comando [ms]: media {s2["media"]:.0f}  desv {s2["desv"]:.0f}  '
                     f'mín {s2["min"]:.0f}  mediana {s2["p50"]:.0f}  máx {s2["max"]:.0f}')
        modos = sorted({f['modo_tras_arranque'] for f in fv if f['modo_tras_arranque']})
        if modos:
            L.append(f'    Modo tras el arranque: {", ".join(modos)}')
        for f in fv:
            if f['resultado'] != 'EXITO':
                L.append(f'    Falla en el ciclo {f["ciclo"]}: {f["detalle"]}')
    L.append('')
    tasa_g = tot_ok * 100.0 / tot_n if tot_n else 0.0
    L.append('3. RESULTADO GLOBAL')
    objetivo = 25 * len(VEH)
    L.append(f'  Ensayos: {tot_n} (objetivo {objetivo})   éxitos: {tot_ok}   tasa de éxito: {tasa_g:.1f} %')
    if tot_n:
        L.append(f'  M1: {"CUMPLE" if tasa_g >= 90 else "NO CUMPLE"} el valor marginal (≥90 %); '
                 f'{"cumple" if tasa_g >= 95 else "no cumple"} el valor ideal (≥95 %).')
    if tot_n < objetivo:
        L.append(f'  Atención: faltan {objetivo - tot_n} ensayos para el tamaño de muestra planificado.')
    if len(VEH) == 1:
        L.append('  La tasa global de M1 se obtiene combinando este registro con el del otro vehículo (50 ensayos).')
    if ciclos_repetidos:
        L.append(f'  Ciclos repetidos por no detectar el apagado (no cuentan como ensayo): {ciclos_repetidos}')
    L.append('')
    L.append(f'Registro detallado: {a.salida.split("/")[-1]}.csv')
    with open(a.salida + '.log', 'w') as f:
        f.write('\n'.join(L) + '\n')
    return L


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--vehiculo', choices=['USV1', 'USV2', 'ambos'], required=True)
    ap.add_argument('--ciclos', type=int, default=25)
    ap.add_argument('--salida', default='/tmp/prueba_m1')
    ap.add_argument('--nota', default='')
    a = ap.parse_args()

    VEH = ['USV1', 'USV2'] if a.vehiculo == 'ambos' else [a.vehiculo]
    rclpy.init()
    nodo = Nodo()
    filas = []
    repetidos = 0
    fecha_ini = datetime.now()
    terminada = False

    print(f'== Prueba M1: {a.ciclos} ciclos de {" y ".join(VEH)} ==', flush=True)
    try:
        print('Comprobando que el vehículo está en línea...', flush=True)
        t = time.monotonic()
        while time.monotonic() - t < 30 and not all(nodo.en_linea(v) for v in VEH):
            nodo.spin()
        print('  ' + '   '.join(f'{v}: {"en línea" if nodo.en_linea(v) else "SIN COMUNICACIÓN"}' for v in VEH), flush=True)
        if not all(nodo.en_linea(v) for v in VEH):
            print('El vehículo debe estar en línea antes de empezar. Prueba cancelada.')
            return

        k = 1
        while k <= a.ciclos:
            print(f'\n---------------- Ciclo {k}/{a.ciclos} ----------------', flush=True)
            hora = datetime.now().strftime('%H:%M:%S')

            # 1. Apagado: detectar la perdida de comunicacion
            print('1) ' + ' y '.join(APAGAR[v] for v in VEH) + '.', flush=True)
            t = time.monotonic()
            perdido = {v: False for v in VEH}
            while time.monotonic() - t < MAX_APAGADO_S and not all(perdido.values()):
                nodo.spin()
                for v in VEH:
                    if not perdido[v] and not nodo.en_linea(v):
                        perdido[v] = True
                        print(f'   {v} sin comunicación (apagado detectado)', flush=True)
            if not all(perdido.values()):
                repetidos += 1
                print('   No se detectó el apagado: el ciclo se repite (no cuenta).', flush=True)
                esperar_enter(nodo, '   Deja el vehículo encendido y en línea y pulsa Enter.')
                continue

            # 2. Encendido y recuperacion de la comunicacion
            t0 = esperar_enter(nodo, '2) ' + ' y '.join(ENCENDER[v] for v in VEH) +
                               ', y pulsa Enter en ese mismo momento.')
            tc = {'USV1': None, 'USV2': None}
            ttel = {'USV1': None, 'USV2': None}
            modo_arr = {'USV1': None, 'USV2': None}
            sonda = None
            t_sonda = 0.0
            sonda2 = None
            t_sonda2 = 0.0
            t_tel_abs = None
            diag_cli = None
            recreado = False
            while time.monotonic() - t0 < MAX_ARRANQUE_S and any(tc[v] is None for v in VEH):
                nodo.spin()
                ahora = time.monotonic()
                if 'USV1' in VEH and tc['USV1'] is None and nodo.status1[0] > t0:
                    if ttel['USV1'] is None:
                        ttel['USV1'] = ahora - t0
                        t_tel_abs = ahora
                        print(f'   USV1: telemetría recibida a los {ttel["USV1"]:.1f} s; '
                              f'comprobando el servicio...', flush=True)
                    if sonda is not None and sonda.done():
                        tc['USV1'] = ahora - t0
                        modo_arr['USV1'] = nodo.status1[1]
                        print(f'   USV1 en línea a los {tc["USV1"]:.1f} s (servicio respondiendo, '
                              f'modo {modo_arr["USV1"]}' + (', tras recrear el cliente' if recreado else '') + ')', flush=True)
                    elif not recreado and ahora - t_tel_abs > DIAG_SERVICIO_S:
                        # Diagnostico automatico: proceso nuevo y cliente recreado
                        print(f'   USV1: {DIAG_SERVICIO_S:.0f} s con telemetría y sin servicio -> diagnóstico:', flush=True)
                        try:
                            r = subprocess.run(['timeout', '15', 'ros2', 'service', 'call', '/ap/mode_switch',
                                                'ardupilot_msgs/srv/ModeSwitch', f'{{mode: {nodo.modo1_num}}}'],
                                               capture_output=True, text=True, timeout=20)
                            diag_cli = 'responde' if 'response:' in r.stdout else 'no responde'
                        except Exception as e:
                            diag_cli = f'error ({e.__class__.__name__})'
                        print(f'      a) proceso nuevo (ros2 service call): {diag_cli}', flush=True)
                        nodo.destroy_client(nodo.cli1)
                        nodo.cli1 = nodo.create_client(ModeSwitch, '/ap/mode_switch')
                        recreado = True
                        sonda = None
                        print('      b) cliente del nodo recreado; se sigue consultando...', flush=True)
                    elif sonda is None or ahora - t_sonda > 1.0:
                        rs = ModeSwitch.Request()
                        rs.mode = nodo.modo1_num
                        sonda = nodo.cli1.call_async(rs)
                        t_sonda = ahora
                if 'USV2' in VEH and tc['USV2'] is None and nodo.state2[0] > t0 and nodo.state2[2]:
                    if ttel['USV2'] is None:
                        ttel['USV2'] = ahora - t0
                        print(f'   USV2: MAVROS conectado a los {ttel["USV2"]:.1f} s; '
                              f'comprobando que el autopiloto acepta comandos...', flush=True)
                    if sonda2 is not None and sonda2.done() and getattr(sonda2.result(), 'success', False):
                        tc['USV2'] = ahora - t0
                        modo_arr['USV2'] = nodo.state2[1]
                        print(f'   USV2 en línea a los {tc["USV2"]:.1f} s (COMMAND_ACK recibido, '
                              f'modo {modo_arr["USV2"]})', flush=True)
                    elif sonda2 is None or (sonda2.done() and ahora - t_sonda2 > 1.0) or ahora - t_sonda2 > 6.0:
                        rc = CommandLong.Request()
                        rc.broadcast = False
                        rc.command = 512          # MAV_CMD_REQUEST_MESSAGE
                        rc.param1 = 1.0           # SYS_STATUS (sin efecto en el vehiculo)
                        sonda2 = nodo.cli2_cmd.call_async(rc)
                        t_sonda2 = ahora

            # 3. Comando de prueba simultaneo
            nodo.spin(0.5)
            print(f'3) Enviando {COMANDO}...', flush=True)
            res = {v: {'srv': None, 'ok': None, 'conf': None} for v in ('USV1', 'USV2')}
            t_cmd = time.monotonic()
            f1 = f2 = None
            if tc['USV1'] is not None:
                r1 = ModeSwitch.Request()
                r1.mode = 4
                f1 = nodo.cli1.call_async(r1)
            if tc['USV2'] is not None:
                r2 = SetMode.Request()
                r2.custom_mode = COMANDO
                f2 = nodo.cli2.call_async(r2)
            while time.monotonic() - t_cmd < MAX_CONFIRMACION_S:
                nodo.spin(0.002)
                dt = time.monotonic() - t_cmd
                if f1 and res['USV1']['srv'] is None and f1.done():
                    res['USV1']['srv'] = dt
                    res['USV1']['ok'] = bool(getattr(f1.result(), 'status', False))
                if f2 and res['USV2']['srv'] is None and f2.done():
                    res['USV2']['srv'] = dt
                    res['USV2']['ok'] = bool(getattr(f2.result(), 'mode_sent', False))
                if f1 and res['USV1']['conf'] is None and nodo.status1[0] >= t_cmd and nodo.status1[1] == COMANDO:
                    res['USV1']['conf'] = nodo.status1[0] - t_cmd
                if f2 and res['USV2']['conf'] is None and nodo.state2[0] >= t_cmd and nodo.state2[1] == COMANDO:
                    res['USV2']['conf'] = nodo.state2[0] - t_cmd
                if all((tc[v] is None) or (res[v]['conf'] is not None) for v in VEH):
                    break

            for v in VEH:
                if tc[v] is None:
                    resultado = 'FALLA'
                    detalle = (f'sin comunicación con ROS 2 en {MAX_ARRANQUE_S:.0f} s' if ttel[v] is None else
                               f'telemetría a los {ttel[v]:.1f} s, pero el servicio no respondió en {MAX_ARRANQUE_S:.0f} s')
                elif res[v]['conf'] is None:
                    resultado = 'FALLA'
                    detalle = ('sin respuesta del servicio' if res[v]['srv'] is None
                               else f'comando no confirmado en {MAX_CONFIRMACION_S:.0f} s')
                elif v == 'USV1' and recreado:
                    resultado, detalle = 'EXITO_CLIENTE_RECREADO', 'el servicio solo respondió tras recrear el cliente'
                else:
                    resultado, detalle = 'EXITO', ''
                if v == 'USV1' and diag_cli is not None:
                    detalle = (detalle + '; ' if detalle else '') + f'proceso nuevo: {diag_cli}'
                filas.append({
                    'ciclo': k, 'vehiculo': v, 'hora': hora,
                    't_telemetria_s': None if ttel[v] is None else round(ttel[v], 2),
                    't_comunicacion_s': None if tc[v] is None else round(tc[v], 2),
                    'modo_tras_arranque': modo_arr[v],
                    't_servicio_ms': None if res[v]['srv'] is None else round(res[v]['srv'] * 1000, 1),
                    'servicio_ok': res[v]['ok'],
                    't_confirmacion_ms': None if res[v]['conf'] is None else round(res[v]['conf'] * 1000, 1),
                    'resultado': resultado, 'detalle': detalle,
                    'diag_proceso_nuevo': diag_cli if v == 'USV1' else None,
                    'cliente_recreado': recreado if v == 'USV1' else None})
                txt = {'EXITO': 'ÉXITO', 'EXITO_CLIENTE_RECREADO': f'ÉXITO* ({detalle})'}.get(resultado, f'FALLA ({detalle})')
                conf = '' if res[v]['conf'] is None else f', confirmado en {res[v]["conf"]*1000:.0f} ms'
                print(f'   {v}: {txt}{conf}', flush=True)

            escribir_salidas(a, VEH, filas, fecha_ini, repetidos, False)
            print('   Acumulado: ' + '   '.join(
                f'{v} {sum(1 for f in filas if f["vehiculo"] == v and f["resultado"] == "EXITO")}/{k}' for v in VEH), flush=True)
            k += 1
        terminada = True
    except KeyboardInterrupt:
        print('\nPrueba interrumpida por el operador: se guardan los ciclos completados.', flush=True)
    finally:
        if filas:
            L = escribir_salidas(a, VEH, filas, fecha_ini, repetidos, terminada)
            print('\n' + '\n'.join(L), flush=True)
        nodo.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
