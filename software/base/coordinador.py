#!/usr/bin/env python3
"""coordinador: nodo de la estacion base que dirige la flota en esquema lider-seguidor.

  - Lee la mision de un YAML (radio_aceptacion, waypoints [[lat, lon], ...]).
  - Comprueba que la flota esta lista: servidor /usv1/mision disponible; USV2 con MAVROS conectado
    y autopiloto aceptando comandos (COMMAND_ACK a MAV_CMD_REQUEST_MESSAGE, sin efecto).
  - Pone el USV2 en GUIDED (confirmado en /usv2/mavros/state) y envia la mision al USV1.
  - Lider-seguidor: cada waypoint que alcanza el USV1 se "libera" para el USV2 con una separacion de
    `separacion_tramos` tramos (1 = el USV2 va hacia el waypoint que el USV1 acaba de alcanzar).
    El USV2 recorre su ruta en orden: avanza al siguiente punto liberado al entrar en el radio.
  - Obstaculos (segun el feedback del USV1): PARADA_OBSTACULO -> USV2 en HOLD; DESVIO -> el punto de
    desvio se inserta en la ruta del USV2; al reanudar, USV2 vuelve a GUIDED.
  - Fin: si el USV1 completa la mision se liberan los waypoints restantes y el USV2 termina su ruta;
    despues, HOLD. Si el USV1 aborta o se cancela (Ctrl+C), toda la flota queda en HOLD.
  - Publica /coordinador/estado (usv_interfaces/EstadoFlota) a 1 Hz.

Supervision (v4, mecanismo 3 de recuperacion, M10):
  - Publica /coordinador/presencia (std_msgs/Header) cada `periodo_presencia` s; la Jetson del USV1 la
    vigila (5 s -> HOLD, 30 s -> RTL).
  - Durante la mision vigila a los dos vehiculos: telemetria (/ap/geopose/filtered y
    /usv2/mavros/global_position/global, `timeout_telemetria` s), servidor /usv1/mision y modo esperado
    (USV1 segun su feedback, USV2 segun lo ordenado), con `tolerancia_modo` s de margen.
  - Ante un fallo de un vehiculo detiene al otro: si falla el USV1, HOLD del USV2; si falla el USV2,
    cancela la mision del USV1 (mision_usv1 pasa a HOLD). Nunca cambia el modo del vehiculo que ha
    fallado: si esta en RTL (bateria) o MANUAL (operador), se respeta. La reanudacion no es automatica.

Novedades v5 (30/11/2026, diseño de la Sección 4.5):
  - Punto de espera: el USV1 termina en un punto de espera que el USV2 no visita, para que el seguidor
    no navegue hacia el lugar donde el líder queda detenido. Se indica con `punto_espera: [lat, lon]`
    en el YAML; si no se indica, el último waypoint de la lista es el punto de espera. Los demás son
    los puntos de muestreo, que recorren los dos vehículos.
  - Separación mínima entre vehículos (`separacion_minima`, 10 m): si la distancia entre el USV1 y el
    USV2 baja de ese valor, el USV2 pasa a HOLD; cuando supera `separacion_minima` + `histeresis_sep`,
    vuelve a GUIDED y se le reenvía su punto. La reanudación es automática (no es un fallo).
  - (v5.1) Publica el nombre de la misión en /coordinador/mision (String, persistente) para que la cámara
    del USV1 lo use en el nombre de su sesión. Parámetro `nombre_mision` (por defecto, el nombre del YAML).
  - Resumen al terminar: puntos de muestreo alcanzados por cada USV (M6), separación mínima observada
    y número de detenciones por separación.

Novedades v5.2 (30/11/2026): armado automático de la flota, «todo o nada».
  - Con `armar_usv1` y/o `armar_usv2`, tras comprobar la flota (servidores, MAVROS, GPS de los dos, USV2
    en GUIDED) se avisa con una cuenta atrás de `cuenta_atras_armado` s (Ctrl+C la cancela sin armar nada)
    y se arma primero el USV2 y después el USV1 (/ap/arm_motors), con `reintentos_armado` intentos
    separados `pausa_armado` s. El armado se confirma en /usv2/mavros/state y /ap/status.
  - Un vehículo que ya está armado se da por bueno (ArduPilot responde «no» a armar uno armado).
  - Si alguno no se arma, la flota pasa a HOLD, se DESARMAN los dos y la misión no empieza. Los
    mensajes PreArm del USV2 (/usv2/mavros/statustext/recv) se copian al log.
  - Si el USV1 rechaza la misión después de armar, también se desarman los dos.

Novedades v5.3 (30/11/2026): regreso al punto de salida.
  - `punto_espera` suele ser el WP H de Mission Planner (donde se armó): el USV1 vuelve allí.
  - `llegada_usv2: [lat, lon]` en el YAML (opcional): al terminar su ruta, el USV2 va a ese punto (cerca de
    H, para quedar junto al USV1). No cuenta como punto de muestreo.
  - Cuando el USV1 ya ha terminado (parado en H), la separación mínima pasa a `separacion_llegada` (6 m),
    para que el USV2 pueda acabar sus últimos puntos y aparcar cerca. Si el USV2 queda detenido por
    separación junto a su punto de llegada, se da por llegado.
  - Si la acción del USV1 termina sin éxito pero el USV1 ya había alcanzado todos los puntos de muestreo
    (p. ej. resultado vacío al llegar al punto de espera, 30/11 a las 12:25), se continúa con el USV2.

Lecciones de la Prueba 1 de la 3.4.1 (M1): el modo del USV2 se confirma en /usv2/mavros/state (no en
mode_sent) y, tras cada arranque, se espera un COMMAND_ACK antes de enviar ordenes.

Uso (en la base, dentro de base_jazzy; ver coordinador.sh):
  python3 coordinador.py mision.yaml [--ros-args -p separacion_tramos:=1 -p usv2:=real|ninguno]
"""
import math
import os
import sys
import time
import threading

import yaml
import rclpy
from rclpy.action import ActionClient
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from rclpy.qos import (qos_profile_sensor_data, QoSProfile, ReliabilityPolicy, DurabilityPolicy,
                       HistoryPolicy)
from rclpy.signals import SignalHandlerOptions

from ardupilot_msgs.msg import Status
from ardupilot_msgs.srv import ArmMotors
from geographic_msgs.msg import GeoPoint, GeoPoseStamped
from mavros_msgs.msg import State, StatusText
from mavros_msgs.srv import CommandBool, CommandLong, SetMode
from sensor_msgs.msg import NavSatFix, NavSatStatus
from std_msgs.msg import Header, String
from usv_interfaces.action import Mision
from usv_interfaces.msg import EstadoFlota

R_TIERRA = 6371000.0
QOS_BE = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT, history=HistoryPolicy.KEEP_LAST)
QOS_STATUS = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                        durability=DurabilityPolicy.TRANSIENT_LOCAL, history=HistoryPolicy.KEEP_LAST)
NOMBRE_MODO1 = {0: 'MANUAL', 4: 'HOLD', 10: 'AUTO', 11: 'RTL', 15: 'GUIDED'}


def distancia_m(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R_TIERRA * math.asin(math.sqrt(a))


class Coordinador(Node):
    def __init__(self, archivo):
        super().__init__('coordinador')
        p = self.declare_parameter
        p('separacion_tramos', 1)
        p('usv2', 'real')                # 'real' o 'ninguno' (solo el USV1, para probar la logica)
        p('armar_usv2', False)
        p('armar_usv1', False)           # armar el USV1 desde el coordinador (v5.2)
        p('cuenta_atras_armado', 5.0)    # s de aviso antes de armar (Ctrl+C cancela)
        p('reintentos_armado', 3)        # intentos de armado por vehículo
        p('pausa_armado', 3.0)           # s entre intentos (EKF/GPS que aún no pasan el PreArm)
        p('periodo_objetivo', 1.0)
        p('reintentos_modo', 5)
        p('timeout_confirmacion', 3.0)
        p('timeout_final_usv2', 600.0)   # s para que el USV2 termine su ruta al final
        p('exigir_gps', True)            # exigir fix y posicion valida del USV2 (false solo en banco)
        p('periodo_presencia', 0.5)      # s entre mensajes de presencia para la Jetson
        p('supervision', True)           # supervision de la flota durante la mision (M10)
        p('supervisar_usv1_tel', True)   # false si se usa el simulador del USV1 sin el Pixhawk 1
        p('timeout_telemetria', 5.0)     # s sin telemetria de un vehiculo -> fallo
        p('tolerancia_modo', 6.0)        # s con un modo distinto del esperado -> fallo
        p('separacion_minima', 10.0)     # m entre USV1 y USV2 por debajo de los cuales el USV2 pasa a HOLD
        p('histeresis_sep', 2.0)         # m adicionales para reanudar (evita oscilaciones)
        p('separacion_llegada', 6.0)     # m de separación mínima con el USV1 ya parado en H (v5.3)
        p('nombre_mision', '')           # nombre para la sesión de la cámara (vacío = nombre del YAML)
        self.P = lambda n: self.get_parameter(n).value

        with open(archivo) as f:
            cfg = yaml.safe_load(f)
        self.radio = float(cfg.get('radio_aceptacion', 3.0))
        self.wps = [(float(a), float(b)) for a, b in cfg['waypoints']]
        if cfg.get('punto_espera'):
            a, b = cfg['punto_espera']
            self.espera = (float(a), float(b))
            self.espera_implicita = False
        else:
            if len(self.wps) < 2:
                raise SystemExit('El YAML necesita al menos 2 waypoints (puntos de muestreo + punto de espera)')
            self.espera = self.wps.pop()       # el último waypoint hace de punto de espera
            self.espera_implicita = True
        self.llegada2 = tuple(float(x) for x in cfg['llegada_usv2']) if cfg.get('llegada_usv2') else None
        self.usv1_en_h = False   # el USV1 ha terminado y está parado en el punto de espera
        if 'separacion_tramos' in cfg:
            self.set_parameters([rclpy.parameter.Parameter('separacion_tramos', value=int(cfg['separacion_tramos']))])
        self.usv2_on = self.P('usv2') == 'real'

        cb = ReentrantCallbackGroup()
        self.st2 = None          # (instante, modo, conectado)
        self.pos2 = None         # (instante, lat, lon)
        self.fix2 = None         # (instante, estado NavSatStatus)
        self.st1 = None          # (instante, modo numerico, armado) del USV1
        self.textos2 = []        # (instante, texto) de los mensajes del autopiloto del USV2
        self.t_tel1 = None       # instante de la ultima telemetria del USV1
        self.pos1 = None         # (instante, lat, lon) del USV1
        self.parado_sep = False  # USV2 detenido por separacion insuficiente
        self.cambio_sep = False  # cambio de modo por separacion en curso
        self.sep_min = None      # separacion minima observada durante la mision (m)
        self.n_paradas_sep = 0
        self.alcanzados2 = set() # indices (de la lista de muestreo) alcanzados por el USV2
        self.en_transicion2 = False
        self.t_desajuste = {'USV1': None, 'USV2': None}
        self.t_servidor1 = None
        self.create_subscription(Status, '/ap/status', self.cb_st1, QOS_STATUS, callback_group=cb)
        self.create_subscription(GeoPoseStamped, '/ap/geopose/filtered', self.cb_tel1, QOS_BE, callback_group=cb)
        self.pub_presencia = self.create_publisher(Header, '/coordinador/presencia', QOS_BE)
        self.create_subscription(State, '/usv2/mavros/state', self.cb_st2, qos_profile_sensor_data, callback_group=cb)
        self.create_subscription(NavSatFix, '/usv2/mavros/global_position/global', self.cb_pos2,
                                 qos_profile_sensor_data, callback_group=cb)
        self.pub_sp2 = self.create_publisher(GeoPoseStamped, '/usv2/mavros/setpoint_position/global', 10)
        self.pub_est = self.create_publisher(EstadoFlota, '/coordinador/estado', 10)
        self.pub_nombre = self.create_publisher(String, '/coordinador/mision', QOS_STATUS)
        nombre = self.P('nombre_mision') or os.path.splitext(os.path.basename(archivo))[0]
        self.pub_nombre.publish(String(data=str(nombre)))
        self.cli_modo2 = self.create_client(SetMode, '/usv2/mavros/set_mode', callback_group=cb)
        self.cli_cmd2 = self.create_client(CommandLong, '/usv2/mavros/cmd/command', callback_group=cb)
        self.cli_arm2 = self.create_client(CommandBool, '/usv2/mavros/cmd/arming', callback_group=cb)
        self.cli_arm1 = self.create_client(ArmMotors, '/ap/arm_motors', callback_group=cb)
        self.create_subscription(StatusText, '/usv2/mavros/statustext/recv', self.cb_texto2, 10,
                                 callback_group=cb)
        self.ac1 = ActionClient(self, Mision, '/usv1/mision', callback_group=cb)

        # Estado de la flota
        self.fase = 'ESPERA'
        self.ind1 = 0                     # indice del waypoint hacia el que va el USV1
        self.estado1 = ''
        self.obstaculo = False
        self.ruta2 = [(la, lo, i) for i, (la, lo) in enumerate(self.wps)]   # (lat, lon, indice original o None)
        self.liberado2 = -1               # ultimo indice de ruta2 liberado para el USV2
        self.act2 = 0                     # indice de ruta2 hacia el que va el USV2
        self.usv2_parado = False
        self.desvio_insertado = set()
        self.fin1 = None                  # resultado de la mision del USV1
        self.lock = threading.Lock()
        self.create_timer(1.0, self.publicar_estado, callback_group=cb)
        self.create_timer(self.P('periodo_presencia'), self.publicar_presencia, callback_group=cb)

    # ------------- suscripciones -------------
    def cb_st1(self, m):
        self.st1 = (time.monotonic(), m.mode, bool(m.armed))

    def cb_tel1(self, m):
        self.t_tel1 = time.monotonic()
        la, lo = m.pose.position.latitude, m.pose.position.longitude
        if abs(la) > 1e-6 or abs(lo) > 1e-6:
            self.pos1 = (self.t_tel1, la, lo)

    def publicar_presencia(self):
        h = Header()
        h.stamp = self.get_clock().now().to_msg()
        h.frame_id = 'coordinador'
        self.pub_presencia.publish(h)

    def cb_st2(self, m):
        self.st2 = (time.monotonic(), m.mode, m.connected, bool(m.armed))

    def cb_texto2(self, m):
        self.textos2 = (self.textos2 + [(time.monotonic(), m.text)])[-30:]

    def cb_pos2(self, m):
        self.pos2 = (time.monotonic(), m.latitude, m.longitude)
        self.fix2 = (time.monotonic(), m.status.status)

    def gps_usv2_valido(self):
        ahora = time.monotonic()
        if self.pos2 is None or ahora - self.pos2[0] > 3.0:
            return False, 'sin posición reciente en /usv2/mavros/global_position/global'
        if abs(self.pos2[1]) < 1e-6 and abs(self.pos2[2]) < 1e-6:
            return False, 'posición (0, 0)'
        if self.fix2[1] < NavSatStatus.STATUS_FIX:
            return False, 'GPS sin fix'
        return True, ''

    def publicar_estado(self):
        e = EstadoFlota()
        e.header.stamp = self.get_clock().now().to_msg()
        e.fase = self.fase
        e.indice_usv1 = int(self.ind1)
        e.indice_usv2 = int(self.act2)
        e.obstaculo = bool(self.obstaculo)
        self.pub_est.publish(e)

    # ------------- utilidades -------------
    def log(self, txt, aviso=False):
        (self.get_logger().warn if aviso else self.get_logger().info)(txt)

    def esperar(self, fut, t):
        fin = time.monotonic() + t
        while time.monotonic() < fin:
            if fut.done():
                return fut.result()
            time.sleep(0.02)
        return None

    def usv2_listo(self, timeout=60.0):
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            if self.st2 and self.st2[2] and self.cli_cmd2.service_is_ready():
                r = CommandLong.Request()
                r.broadcast, r.command, r.param1 = False, 512, 1.0
                res = self.esperar(self.cli_cmd2.call_async(r), 5.0)
                if res is not None and res.success:
                    return True
            time.sleep(1.0)
        return False

    def modo_usv2(self, modo):
        self.en_transicion2 = True
        try:
            return self._modo_usv2(modo)
        finally:
            self.en_transicion2 = False

    def _modo_usv2(self, modo):
        for intento in range(1, self.P('reintentos_modo') + 1):
            t_pet = time.monotonic()
            r = SetMode.Request()
            r.custom_mode = modo
            res = self.esperar(self.cli_modo2.call_async(r), 3.0)
            if res is None or not res.mode_sent:
                self.log(f'USV2 {modo}: sin respuesta de MAVROS (intento {intento})', True)
                continue
            fin = time.monotonic() + self.P('timeout_confirmacion')
            while time.monotonic() < fin:
                if self.st2 and self.st2[0] >= t_pet and self.st2[1] == modo:
                    self.log(f'USV2 {modo} confirmado en /usv2/mavros/state (intento {intento})')
                    return True
                time.sleep(0.05)
            self.log(f'USV2 {modo}: no confirmado en /usv2/mavros/state (intento {intento})', True)
        return False

    def objetivo_usv2(self, lat, lon):
        m = GeoPoseStamped()
        m.header.stamp = self.get_clock().now().to_msg()
        m.pose.position.latitude, m.pose.position.longitude, m.pose.position.altitude = lat, lon, 0.0
        m.pose.orientation.w = 1.0
        self.pub_sp2.publish(m)

    def flota_hold(self, motivo):
        """Detiene el USV2 si sigue bajo control autonomo (GUIDED o modo desconocido). Si esta en otro
        modo (RTL por una accion de seguridad, MANUAL por el operador, HOLD) no se toca."""
        self.log(f'Flota en HOLD: {motivo}', True)
        if not self.usv2_on:
            return
        modo = self.st2[1] if self.st2 and time.monotonic() - self.st2[0] < 5.0 else None
        if modo in (None, 'GUIDED'):
            self.modo_usv2('HOLD')
        else:
            self.log(f'USV2 en {modo}: no se cambia su modo')

    # ------------- armado de la flota (v5.2) -------------
    def armado(self, quien):
        """True/False según el último estado recibido (< 5 s), o None si no hay estado reciente."""
        st = self.st1 if quien == 'USV1' else self.st2
        if st is None or time.monotonic() - st[0] > 5.0:
            return None
        return st[2] if quien == 'USV1' else st[3]

    def _orden_armado(self, quien, armar):
        if quien == 'USV1':
            r = ArmMotors.Request()
            r.arm = armar
            res = self.esperar(self.cli_arm1.call_async(r), 5.0)
            return res is not None and res.result
        r = CommandBool.Request()
        r.value = armar
        res = self.esperar(self.cli_arm2.call_async(r), 5.0)
        return res is not None and res.success

    def armar_vehiculo(self, quien):
        n = int(self.P('reintentos_armado'))
        for intento in range(1, n + 1):
            t_pet = time.monotonic()
            ok = self._orden_armado(quien, True)
            fin = time.monotonic() + self.P('timeout_confirmacion')
            while ok and time.monotonic() < fin:
                if self.armado(quien):
                    self.log(f'{quien} ARMADO (confirmado; intento {intento})')
                    return True
                time.sleep(0.05)
            textos = [t for (ti, t) in self.textos2 if ti >= t_pet - 0.2] if quien == 'USV2' else []
            self.log(f'{quien}: armado {"rechazado" if not ok else "no confirmado"} (intento {intento}/{n})'
                     + (f' -> {" | ".join(textos)}' if textos else ''), True)
            if intento < n:
                time.sleep(self.P('pausa_armado'))
        return False

    def desarmar_flota(self, motivo):
        for quien in (['USV2'] if self.usv2_on else []) + ['USV1']:
            if self.armado(quien) is False:
                continue
            ok = self._orden_armado(quien, False)
            self.log(f'{quien} desarmado ({motivo})' if ok else f'{quien}: no se pudo desarmar ({motivo})', not ok)

    def armar_flota(self):
        """Arma los vehículos indicados («todo o nada»). Devuelve True si la misión puede empezar."""
        quienes = (['USV2'] if self.usv2_on and self.P('armar_usv2') else []) + \
                  (['USV1'] if self.P('armar_usv1') else [])
        if not quienes:
            return True
        if 'USV1' in quienes:
            if not self.cli_arm1.wait_for_service(timeout_sec=10.0):
                self.log('No está el servicio /ap/arm_motors del USV1: no se puede armar', True)
                return False
            if self.P('exigir_gps') and (self.pos1 is None or time.monotonic() - self.pos1[0] > 3.0):
                self.log('USV1 sin posición GPS reciente: no se arma la flota', True)
                return False
        pendientes = []
        for q in quienes:
            if self.armado(q):
                self.log(f'{q} ya estaba armado: se continúa')
            else:
                pendientes.append(q)
        if not pendientes:
            return True
        try:
            t = int(round(self.P('cuenta_atras_armado')))
            for s in range(t, 0, -1):
                self.log(f'*** ARMANDO {" y ".join(pendientes)} en {s} s: manos fuera de las hélices '
                         f'(Ctrl+C para cancelar) ***', True)
                time.sleep(1.0)
            for q in pendientes:
                if not self.armar_vehiculo(q):
                    self.flota_hold(f'no se pudo armar el {q}')
                    self.desarmar_flota(f'el {q} no se armó: la misión no empieza')
                    self.log(f'no se pudo armar el {q} (revisar PreArm, emisora y GPS en Mission Planner)', True)
                    return False
        except KeyboardInterrupt:
            self.log('Armado cancelado por el operador', True)
            self.flota_hold('armado cancelado')
            self.desarmar_flota('armado cancelado')
            return False
        self.log('Flota ARMADA: ' + ', '.join(quienes))
        return True

    # ------------- supervision (M10) -------------
    def _desajuste(self, quien, hay):
        """Devuelve los segundos que dura un desajuste de modo (0 si no lo hay)."""
        if not hay:
            self.t_desajuste[quien] = None
            return 0.0
        if self.t_desajuste[quien] is None:
            self.t_desajuste[quien] = time.monotonic()
        return time.monotonic() - self.t_desajuste[quien]

    def supervisar(self, usv1=True):
        """Devuelve (vehiculo que falla, motivo) o None."""
        if not self.P('supervision'):
            return None
        ahora, tt, tm = time.monotonic(), self.P('timeout_telemetria'), self.P('tolerancia_modo')
        if usv1:
            if self.ac1.server_is_ready():
                self.t_servidor1 = ahora
            elif self.t_servidor1 is not None and ahora - self.t_servidor1 > tt:
                return 'USV1', (f'el servidor /usv1/mision ha desaparecido hace {ahora - self.t_servidor1:.0f} s '
                                f'(¿mision_usv1 o la Jetson caídos?)')
            if self.P('supervisar_usv1_tel'):
                if self.t_tel1 is None or ahora - self.t_tel1 > tt:
                    hace = '-' if self.t_tel1 is None else f'{ahora - self.t_tel1:.0f}'
                    return 'USV1', f'sin telemetría del USV1 desde hace {hace} s (¿red local, agente o Pixhawk 1?)'
                esperado = {'NAVEGANDO': 15, 'DESVIO': 15, 'PARADA_OBSTACULO': 4}.get(self.estado1)
                if esperado is not None and self.st1 is not None:
                    d = self._desajuste('USV1', self.st1[1] != esperado)
                    if d > tm:
                        return 'USV1', (f'el USV1 está en {NOMBRE_MODO1.get(self.st1[1], self.st1[1])} y debería '
                                        f'estar en {NOMBRE_MODO1[esperado]} (desde hace {d:.0f} s)')
        if self.usv2_on:
            if self.pos2 is None or ahora - self.pos2[0] > tt or not (self.st2 and self.st2[2]):
                hace = '-' if self.pos2 is None else f'{ahora - self.pos2[0]:.0f}'
                return 'USV2', f'sin telemetría del USV2 desde hace {hace} s o MAVROS desconectado'
            esperado2 = 'HOLD' if (self.usv2_parado or self.parado_sep) else 'GUIDED'
            d = self._desajuste('USV2', not self.en_transicion2 and self.st2[1] != esperado2)
            if d > tm:
                return 'USV2', f'el USV2 está en {self.st2[1]} y debería estar en {esperado2} (desde hace {d:.0f} s)'
        return None

    def gestionar_fallo(self, quien, motivo, gh):
        self.fase = 'ABORTADA'
        self.log(f'FALLO DEL {quien}: {motivo}', True)
        if quien == 'USV1':
            self.flota_hold(f'fallo del USV1 ({motivo})')   # primero detener al vehiculo sano
            if gh is not None:
                self.esperar(gh.cancel_goal_async(), 3.0)    # puede no llegar si el USV1 esta aislado
            self.log('El USV1 queda a cargo de su vigilancia (HOLD/RTL), de Mission Planner o de la emisora', True)
        else:
            self.log('Se cancela la misión del USV1 (mision_usv1 pasa a HOLD); no se cambia el modo del USV2', True)
            if gh is not None:
                self.esperar(gh.cancel_goal_async(), 5.0)
        self.log('Misión ABORTADA. La reanudación no es automática', True)

    # ------------- feedback del USV1 -------------
    def liberar_hasta_original(self, k):
        """El USV1 ha alcanzado el waypoint original k: se libera para el USV2 con la separacion."""
        sep = max(1, int(self.P('separacion_tramos')))
        pos_k = next((j for j, (_, _, o) in enumerate(self.ruta2) if o == k), None)
        if pos_k is None:
            return
        nuevo = pos_k - (sep - 1)
        if nuevo > self.liberado2:
            self.liberado2 = nuevo
            self.log(f'USV1 alcanzó el waypoint {k + 1}: liberado para el USV2 hasta el punto {nuevo + 1} '
                     f'de su ruta ({len(self.ruta2)} puntos)')

    def cb_feedback(self, msg):
        f = msg.feedback
        with self.lock:
            if f.indice_actual > self.ind1:
                for k in range(self.ind1, f.indice_actual):
                    self.liberar_hasta_original(k)
            self.ind1 = f.indice_actual
            if f.estado != self.estado1:
                self.log(f'USV1: {self.estado1 or "-"} -> {f.estado} (waypoint {f.indice_actual + 1}, {f.distancia_m:.1f} m)')
                if f.estado == 'PARADA_OBSTACULO':
                    self.obstaculo, self.fase = True, 'PAUSA_OBSTACULO'
                    if self.usv2_on and not self.usv2_parado:
                        threading.Thread(target=self.parar_usv2, daemon=True).start()
                elif f.estado == 'DESVIO':
                    clave = (round(f.punto_desvio.latitude, 7), round(f.punto_desvio.longitude, 7))
                    if clave not in self.desvio_insertado:
                        self.desvio_insertado.add(clave)
                        pos = next((j for j, (_, _, o) in enumerate(self.ruta2) if o == f.indice_actual),
                                   len(self.ruta2))
                        pos = max(pos, self.act2)
                        self.ruta2.insert(pos, (clave[0], clave[1], None))
                        if self.liberado2 >= pos:
                            self.liberado2 += 1
                        self.log(f'Punto de desvío insertado en la ruta del USV2 (posición {pos + 1})')
                    self.obstaculo, self.fase = False, 'EN_MISION'
                    if self.usv2_on and self.usv2_parado:
                        threading.Thread(target=self.reanudar_usv2, daemon=True).start()
                elif f.estado == 'NAVEGANDO':
                    self.obstaculo, self.fase = False, 'EN_MISION'
                    if self.usv2_on and self.usv2_parado:
                        threading.Thread(target=self.reanudar_usv2, daemon=True).start()
                self.estado1 = f.estado

    def parar_usv2(self):
        self.usv2_parado = True
        self.modo_usv2('HOLD')

    def reanudar_usv2(self):
        if self.modo_usv2('GUIDED'):
            self.usv2_parado = False

    # ------------- separacion entre vehiculos (Seccion 4.5.3) -------------
    def separacion(self):
        """Distancia USV1-USV2 en m con posiciones recientes (< 3 s), o None."""
        ahora = time.monotonic()
        if not (self.pos1 and self.pos2) or ahora - self.pos1[0] > 3.0 or ahora - self.pos2[0] > 3.0:
            return None
        if abs(self.pos2[1]) < 1e-6:
            return None
        return distancia_m(self.pos1[1], self.pos1[2], self.pos2[1], self.pos2[2])

    def comprobar_separacion(self):
        """Detiene el USV2 (HOLD) si esta demasiado cerca del USV1 y lo reanuda cuando se aleja."""
        if not self.usv2_on or self.cambio_sep:
            return
        d = self.separacion()
        if d is None:
            return
        en_ruta = self.liberado2 >= 0      # el USV2 ya tiene puntos (no cuenta la salida, juntos)
        if en_ruta and (self.sep_min is None or d < self.sep_min):
            self.sep_min = d
        smin = self.P('separacion_llegada') if self.usv1_en_h else self.P('separacion_minima')
        modo2 = self.st2[1] if self.st2 and time.monotonic() - self.st2[0] < 5.0 else None
        if not self.parado_sep and d < smin and modo2 == 'GUIDED' and not self.usv2_parado:
            self.parado_sep = True
            if en_ruta:
                self.n_paradas_sep += 1
            self.log(f'SEPARACIÓN: {d:.1f} m < {smin:.0f} m entre USV1 y USV2 -> USV2 en HOLD', True)
            self.cambio_sep = True
            threading.Thread(target=self._sep_modo, args=('HOLD',), daemon=True).start()
        elif self.parado_sep and d >= smin + self.P('histeresis_sep'):
            self.log(f'SEPARACIÓN recuperada ({d:.1f} m) -> USV2 vuelve a GUIDED')
            self.cambio_sep = True
            threading.Thread(target=self._sep_modo, args=('GUIDED',), daemon=True).start()

    def _sep_modo(self, modo):
        try:
            ok = self.modo_usv2(modo)
            if modo == 'GUIDED' and ok:
                self.parado_sep = False
            elif not ok:
                self.log(f'SEPARACIÓN: no se pudo poner el USV2 en {modo}', True)
        finally:
            self.cambio_sep = False

    def resumen(self):
        n = len(self.wps)
        a1 = min(self.ind1, n) if self.fase != 'COMPLETADA' else n
        sep = '-' if self.sep_min is None else f'{self.sep_min:.1f} m'
        self.log(f'RESUMEN M6: USV1 {a1}/{n} puntos de muestreo; '
                 f'USV2 {len(self.alcanzados2)}/{n if self.usv2_on else 0} '
                 f'({", ".join(str(k + 1) for k in sorted(self.alcanzados2)) or "ninguno"})')
        self.log(f'RESUMEN separación: mínima {sep}; detenciones del USV2 por separación: {self.n_paradas_sep}')

    # ------------- bucle del USV2 -------------
    def paso_usv2(self, t_pub):
        """Publica el objetivo actual del USV2 y avanza en su ruta. Devuelve el instante de publicacion."""
        if not self.usv2_on or self.usv2_parado or self.parado_sep or self.liberado2 < 0:
            return t_pub
        lat, lon, orig = self.ruta2[self.act2]
        if self.pos2 and abs(self.pos2[1]) > 1e-6:
            d = distancia_m(self.pos2[1], self.pos2[2], lat, lon)
            if d <= self.radio and orig is not None and orig not in self.alcanzados2:
                self.alcanzados2.add(orig)
            if d <= self.radio and self.act2 < self.liberado2:
                self.log(f'USV2 alcanzó el punto {self.act2 + 1} de su ruta')
                self.act2 += 1
                lat, lon, _ = self.ruta2[self.act2]
                t_pub = 0.0
        ahora = time.monotonic()
        if ahora - t_pub >= self.P('periodo_objetivo'):
            self.objetivo_usv2(lat, lon)
            t_pub = ahora
        return t_pub

    # ------------- mision -------------
    def ejecutar(self):
        try:
            return self._ejecutar_mision()
        finally:
            if self.fase in ('EN_MISION', 'COMPLETADA', 'ABORTADA') and self.ind1 is not None:
                self.resumen()

    def _ejecutar_mision(self):
        sep = self.P('separacion_tramos')
        self.log(f'Misión: {len(self.wps)} puntos de muestreo + punto de espera, radio {self.radio:.1f} m, '
                 f'separación {sep} tramo(s), separación mínima {self.P("separacion_minima"):.0f} m, '
                 f'USV2 {"real" if self.usv2_on else "desactivado"}')
        self.log(f'Punto de espera (solo USV1): {self.espera[0]:.7f}, {self.espera[1]:.7f}'
                 f'{" (último waypoint del YAML)" if self.espera_implicita else ""}')
        self.log('Comprobando la flota...')
        if not self.ac1.wait_for_server(timeout_sec=30.0):
            self.fase = 'ABORTADA'
            return self.log('USV1 no disponible: no hay servidor /usv1/mision', True)
        self.log('USV1 listo (servidor /usv1/mision)')
        if self.usv2_on:
            if not self.usv2_listo():
                self.fase = 'ABORTADA'
                return self.log('USV2 no listo: MAVROS sin conexión o sin COMMAND_ACK', True)
            self.log('USV2 listo (MAVROS conectado, COMMAND_ACK recibido)')
            if self.P('exigir_gps'):
                ok, motivo = self.gps_usv2_valido()
                if not ok:
                    self.fase = 'ABORTADA'
                    return self.log(f'USV2 sin posición GPS válida ({motivo}): la misión no empieza. '
                                    f'En banco, usar -p exigir_gps:=false', True)
                self.log('USV2 con posición GPS válida')
            else:
                self.log('AVISO: exigir_gps=false (modo banco): no se comprueba la posición del USV2', True)
            if not self.modo_usv2('GUIDED'):
                self.fase = 'ABORTADA'
                return self.log('No se pudo poner el USV2 en GUIDED: la misión no empieza', True)

        if not self.armar_flota():
            self.fase = 'ABORTADA'
            return self.log('Misión ABORTADA antes de empezar: la flota no se armó', True)

        goal = Mision.Goal()
        goal.radio_aceptacion = self.radio
        goal.waypoints = [GeoPoint(latitude=a, longitude=b, altitude=0.0) for a, b in self.wps + [self.espera]]
        self.log('Enviando la misión al USV1...')
        fut = self.ac1.send_goal_async(goal, feedback_callback=self.cb_feedback)
        gh = self.esperar(fut, 15.0)
        if gh is None or not gh.accepted:
            self.flota_hold('el USV1 rechazó la misión')
            self.desarmar_flota('el USV1 rechazó la misión')
            self.fase = 'ABORTADA'
            return
        self.fase = 'EN_MISION'
        self.log('Misión aceptada por el USV1: flota EN_MISION')
        res_fut = gh.get_result_async()

        t_pub = 0.0
        self.t_servidor1 = time.monotonic()
        try:
            while not res_fut.done():
                self.comprobar_separacion()
                with self.lock:
                    t_pub = self.paso_usv2(t_pub)
                fallo = self.supervisar()
                if fallo:
                    return self.gestionar_fallo(*fallo, gh)
                time.sleep(0.1)
        except KeyboardInterrupt:
            self.log('Cancelación por el operador', True)
            self.esperar(gh.cancel_goal_async(), 5.0)
            self.flota_hold('misión cancelada')
            self.fase = 'ABORTADA'
            return

        r = res_fut.result().result
        self.log(f'Resultado del USV1: éxito={r.exito}, waypoints={r.waypoints_completados}, '
                 f'desvíos={r.desvios_realizados}, "{r.mensaje}"', not r.exito)
        if not r.exito:
            if self.ind1 >= len(self.wps) and not self.fase == 'ABORTADA':
                self.log(f'El USV1 alcanzó los {len(self.wps)} puntos de muestreo pero su acción terminó sin éxito '
                         f'("{r.mensaje}"): se continúa con el USV2', True)
            else:
                self.flota_hold('el USV1 no completó la misión')
                self.fase = 'ABORTADA'
                return
        if self.usv2_on:
            self.usv1_en_h = True
            if self.llegada2:
                with self.lock:
                    self.ruta2.append((self.llegada2[0], self.llegada2[1], None))
                self.log(f'USV1 en el punto de espera: separación mínima reducida a '
                         f'{self.P("separacion_llegada"):.0f} m; el USV2 terminará en su punto de llegada')
            self.liberado2 = len(self.ruta2) - 1
            self.log('USV1 terminado: se libera el resto de la ruta del USV2')
            t0 = time.monotonic()
            while time.monotonic() - t0 < self.P('timeout_final_usv2'):
                self.comprobar_separacion()
                with self.lock:
                    t_pub = self.paso_usv2(t_pub)
                    ultimo = self.act2 == len(self.ruta2) - 1
                lat, lon, _ = self.ruta2[-1]
                if ultimo and self.pos2 and abs(self.pos2[1]) > 1e-6 and \
                        distancia_m(self.pos2[1], self.pos2[2], lat, lon) <= self.radio:
                    self.log('USV2 alcanzó el final de su ruta' + (' (punto de llegada)' if self.llegada2 else ''))
                    break
                if ultimo and self.llegada2 and self.parado_sep and self.pos2 and \
                        distancia_m(self.pos2[1], self.pos2[2], lat, lon) <= self.radio + 4.0:
                    d = self.separacion()
                    self.log(f'USV2 detenido junto a su punto de llegada, a {d:.1f} m del USV1: se da por llegado'
                             if d is not None else 'USV2 detenido junto a su punto de llegada: se da por llegado')
                    break
                fallo = self.supervisar(usv1=False)
                if fallo:
                    return self.gestionar_fallo(*fallo, None)
                time.sleep(0.1)
            else:
                self.log('Tiempo agotado esperando a que el USV2 termine su ruta', True)
            self.modo_usv2('HOLD')
        self.fase = 'COMPLETADA'
        self.log('Misión de la flota COMPLETADA')


def main():
    archivo = next((a for a in sys.argv[1:] if a.endswith(('.yaml', '.yml'))), None)
    if archivo is None:
        print(__doc__)
        return
    # El Ctrl+C lo gestiona el coordinador (no ROS 2): asi la comunicacion sigue activa para
    # cancelar la mision del USV1 y dejar la flota en HOLD antes de cerrar.
    rclpy.init(args=sys.argv, signal_handler_options=SignalHandlerOptions.NO)
    nodo = Coordinador(archivo)
    ex = MultiThreadedExecutor(num_threads=4)
    ex.add_node(nodo)
    hilo = threading.Thread(target=ex.spin, daemon=True)
    hilo.start()
    try:
        nodo.ejecutar()
        time.sleep(2.0)      # publicar el estado final
    except KeyboardInterrupt:
        try:
            nodo.flota_hold('interrumpido')
        except KeyboardInterrupt:
            pass
    finally:
        nodo.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
