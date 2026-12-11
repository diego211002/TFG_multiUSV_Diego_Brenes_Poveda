#!/usr/bin/env python3
"""vigilancia_datos_usv1: comprueba que los datos del Pixhawk 1 llegan de verdad a la Jetson.

Caso que cubre (24/11): el agente DDS tiene la sesión completa (entidades creadas, nombres en el grafo),
pero no llega ningún dato del Pixhawk. Reiniciar solo el agente no lo arregló; reiniciar el contenedor sí.
La vigilancia v4 de agente_usb_auto.sh no lo detecta, porque solo mira si se crean entidades.

Funcionamiento:
  - Se suscribe a /ap/time (el Pixhawk lo publica siempre, con o sin GPS).
  - Solo actúa si se cumplen TODAS estas condiciones:
      1. el USB del Pixhawk lleva `gracia` s presente (90): no actúa al conectarlo ni si se desconecta
         a propósito;
      2. el descubrimiento funciona: el nodo ve a otros nodos del USV1 (mision_usv1, eco_usv1,
         camara_usv1). Si la base o su Discovery Server están caídos, no reinicia nada, porque el
         contenedor nuevo tampoco vería los datos;
      3. no ha llegado ningún /ap/time en `sin_datos` s (30).
  - Entonces registra el evento, marca /tmp/usv1_reinicio_datos y manda SIGTERM a servicios_usv1.sh
    (PID 1 del contenedor). Este cierra los nodos de forma ordenada (la cámara cierra vídeo y CSV) y sale
    con código 3; systemd (Restart=on-failure) relanza el contenedor en 10 s.
  - Como máximo `max_reinicios` (3) por hora, contados en el registro compartido; después solo avisa.
  - `simular_sin_datos:=true` descarta los mensajes recibidos (solo para la prueba de banco).

Registro: /root/usv1_shared/vigilancia_datos.log
"""
import os
import signal
import time
from datetime import datetime

import rclpy
import rclpy.executors
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from builtin_interfaces.msg import Time

D = '/root/usv1_shared'
REG = f'{D}/vigilancia_datos.log'
ESTADO = f'{D}/vigilancia_datos.reinicios'
MARCA = '/tmp/usv1_reinicio_datos'
NODOS_USV1 = {'mision_usv1', 'eco_usv1', 'camara_usv1'}


def log(txt):
    linea = f'[{datetime.now():%Y-%m-%d %H:%M:%S}] VIGILANCIA DATOS: {txt}'
    print(linea, flush=True)
    with open(REG, 'a') as f:
        f.write(linea + '\n')


class Vigilancia(Node):
    def __init__(self):
        super().__init__('vigilancia_datos_usv1')
        p = self.declare_parameter
        p('dispositivo', 'ttyACM1')
        p('gracia', 90.0)
        p('sin_datos', 30.0)
        p('max_reinicios', 3)
        p('simular_sin_datos', False)
        self.P = lambda n: self.get_parameter(n).value
        self.sysfs = f"/sys/class/tty/{self.P('dispositivo')}/device"
        self.t_usb = None              # desde cuándo está presente el USB
        self.t_dato = None             # último /ap/time recibido
        self.t_arranque = time.monotonic()
        self.n_datos = 0
        self.avisado = ''              # último aviso, para no repetirlo cada segundo
        self.disparado = False
        self.create_subscription(Time, '/ap/time', self.cb_time, qos_profile_sensor_data)
        self.create_timer(1.0, self.revisar)
        log(f"iniciada (gracia {self.P('gracia'):.0f} s, sin datos {self.P('sin_datos'):.0f} s, "
            f"máx. {self.P('max_reinicios')} reinicios/h"
            + (', MODO PRUEBA: se ignoran los datos' if self.P('simular_sin_datos') else '') + ')')

    def cb_time(self, _m):
        if self.P('simular_sin_datos'):
            return
        if self.t_dato is None:
            log(f'primer dato del Pixhawk ({time.monotonic() - self.t_arranque:.0f} s desde el arranque)')
        self.t_dato = time.monotonic()
        self.n_datos += 1

    def avisar(self, txt):
        if txt != self.avisado:
            log(txt)
            self.avisado = txt

    def reinicios_ultima_hora(self):
        ahora = time.time()
        try:
            with open(ESTADO) as f:
                t = [float(x) for x in f.read().split()]
        except (OSError, ValueError):
            t = []
        return [x for x in t if ahora - x < 3600]

    def revisar(self):
        if self.disparado:
            return
        ahora = time.monotonic()
        # 1. USB presente el tiempo suficiente
        if not os.path.exists(self.sysfs):
            if self.t_usb is not None:
                self.avisar('USB del Pixhawk desconectado: vigilancia en pausa')
            self.t_usb = None
            return
        if self.t_usb is None:
            self.t_usb = ahora
            self.t_dato = None     # tras reconectar, los datos se cuentan de nuevo
        if ahora - self.t_usb < self.P('gracia'):
            return
        # 2. descubrimiento funcionando (ve a los demás nodos del USV1)
        vistos = set(self.get_node_names()) & NODOS_USV1
        if not vistos:
            self.avisar('no se ve ningún otro nodo del USV1 (¿Discovery Server caído?): no se actúa')
            return
        # 3. datos recientes
        ref = self.t_dato if self.t_dato is not None else self.t_usb + self.P('gracia')
        sin = ahora - ref
        if sin < self.P('sin_datos'):
            if self.avisado:
                self.avisado = ''
            return
        hechos = self.reinicios_ultima_hora()
        pubs = self.count_publishers('/ap/time')
        if len(hechos) >= self.P('max_reinicios'):
            self.avisar(f'sin datos del Pixhawk ({sin:.0f} s, publicadores de /ap/time en el grafo: {pubs}), '
                        f'pero ya hubo {len(hechos)} reinicios en la última hora: NO se reinicia. '
                        'Revisar el Pixhawk (alimentación, DDS_ENABLE) o reiniciarlo a mano.')
            return
        self.disparado = True
        log(f'SIN DATOS del Pixhawk durante {sin:.0f} s con el USB presente y el descubrimiento '
            f'funcionando (nodos vistos: {", ".join(sorted(vistos))}; publicadores de /ap/time: {pubs}). '
            f'Se reinicia el contenedor (reinicio {len(hechos) + 1} en la última hora).')
        with open(ESTADO, 'w') as f:
            f.write(' '.join(f'{x:.0f}' for x in hechos + [time.time()]))
        open(MARCA, 'w').close()
        os.kill(1, signal.SIGTERM)


def main():
    rclpy.init()
    n = Vigilancia()
    try:
        rclpy.spin(n)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        try:
            n.destroy_node()
            rclpy.shutdown()
        except Exception:
            pass


if __name__ == '__main__':
    main()
