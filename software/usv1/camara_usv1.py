#!/usr/bin/env python3
"""camara_usv1: percepcion del USV1 (bloque C). Se ejecuta en la Jetson.

Grabacion (sesion):
  - Empieza AUTOMATICAMENTE cuando mision_usv1 tiene una mision en ejecucion (lo lee en la propia Jetson,
    /usv1/mision/_action/status, asi que sigue grabando aunque se corte el enlace) y termina con ella.
  - Tambien a mano con el servicio /usv1/camara/grabar (std_srvs/SetBool), p. ej. en la P2 de la 3.4.1,
    que se hace sin mision.
Durante la sesion:
  - Video MP4 a `fps_video` en <dir_datos>/sesion_<fecha>/video.mp4.
  - Captura de 1 imagen cada `periodo_captura` s (0,5 s = 2 Hz -> M9, con margen sobre 1 Hz), en JPEG,
    con su hora y posicion GPS.
  - Cada `periodo_envio` s (20) publica la ultima captura en /usv1/camara/muestra (CompressedImage,
    reducida a `ancho_envio`) para la base. Es lo unico que viaja por la radio durante la mision.
  - capturas.csv, una fila por captura: si habia imagen valida (M2 de la camara), su latencia de
    adquisicion (stamp de captura -> recepcion en este nodo, mismo reloj; M3) y la posicion.
    Imagen valida = recibida en el ultimo periodo, con el tamano declarado y no degenerada (ni negra,
    ni saturada, ni uniforme).
Vista en vivo (v2, 24/11; funcionalidad añadida, no es un requisito de la 3.4):
  - Publica la última imagen, reducida (`vivo_ancho`, `vivo_calidad`), a `vivo_fps` en
    /usv1/camara/vivo/compressed con QoS BEST_EFFORT y profundidad 1: si se pierde una imagen no se
    reenvía, así que no retrasa las muestras (RELIABLE) ni el mando.
  - Solo codifica y publica si hay alguien suscrito (la base mirando): sin espectadores no gasta CPU ni radio.
  - Independiente de la grabación: funciona con o sin misión. Se enciende/apaga con el servicio
    /usv1/camara/vivo (std_srvs/SetBool); al arrancar vale `vivo` (True).
Novedades v3 (30/11/2026):
  - Nombre de la misión en la sesión: el coordinador publica /coordinador/mision (String, persistente) y la
    sesión se llama sesion_<fecha_hora>_<misión>, para cruzarla con el bag y el log de la base.
  - Hora de la base: con /coordinador/presencia (Header con el reloj de la base) se calcula el desfase del
    reloj de la Jetson (no tiene pila). La fecha del nombre de la sesión es la de la base, y resumen.json
    guarda el desfase para convertir cualquier marca de capturas.csv a hora de la base.
  - Vídeo configurable: `codec_video` (mp4v, avc1, MJPG, XVID; si no abre, vuelve a mp4v), `calidad_video`
    (MJPG) y `fps_video`. Resolución: la del controlador de la cámara (CAMARA_PERFIL en usv1.conf).

Fuente: `fuente:=topico` (controlador de la camara, `topico_imagen`) o `fuente:=prueba` (imagen
sintetica generada aqui, para probar todo sin la camara).

Uso (dentro de usv1_jazzy): bash /root/usv1_shared/lanza_camara_usv1.sh [prueba]
"""
import csv
import json
import os
import threading
import time
from datetime import datetime

import cv2
import numpy as np
import rclpy
from rclpy.executors import MultiThreadedExecutor
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.node import Node
from rclpy.qos import (QoSProfile, ReliabilityPolicy, DurabilityPolicy, HistoryPolicy,
                       qos_profile_sensor_data)
from action_msgs.msg import GoalStatus, GoalStatusArray
from sensor_msgs.msg import CompressedImage, Image, NavSatFix
from std_msgs.msg import Header, String
from std_srvs.srv import SetBool

QOS_REL = QoSProfile(depth=5, reliability=ReliabilityPolicy.RELIABLE, history=HistoryPolicy.KEEP_LAST)
QOS_ACCION = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                        durability=DurabilityPolicy.TRANSIENT_LOCAL, history=HistoryPolicy.KEEP_LAST)
QOS_BE = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT, history=HistoryPolicy.KEEP_LAST)


def a_bgr(m):
    """sensor_msgs/Image -> array BGR (sin cv_bridge). Devuelve None si el formato no es valido."""
    canales = {'rgb8': 3, 'bgr8': 3, 'mono8': 1, 'rgba8': 4, 'bgra8': 4}.get(m.encoding)
    if canales is None or m.height == 0 or m.width == 0 or len(m.data) < m.step * m.height:
        return None
    a = np.frombuffer(m.data, dtype=np.uint8).reshape(m.height, m.step)[:, :m.width * canales]
    a = a.reshape(m.height, m.width, canales)
    conv = {'rgb8': cv2.COLOR_RGB2BGR, 'mono8': cv2.COLOR_GRAY2BGR, 'rgba8': cv2.COLOR_RGBA2BGR,
            'bgra8': cv2.COLOR_BGRA2BGR}.get(m.encoding)
    return cv2.cvtColor(a, conv) if conv is not None else a.copy()


def degenerada(img):
    """Motivo si la imagen no es util (negra, saturada o uniforme); '' si es valida."""
    p = cv2.resize(img, (64, 48))
    media, desv = float(p.mean()), float(p.std())
    if media < 5:
        return 'negra'
    if media > 250:
        return 'saturada'
    if desv < 2:
        return 'uniforme'
    return ''


class CamaraUSV1(Node):
    def __init__(self):
        super().__init__('camara_usv1')
        p = self.declare_parameter
        p('fuente', 'topico')                              # 'topico' o 'prueba'
        p('topico_imagen', '/camera/camera/color/image_raw')
        p('dir_datos', '/root/usv1_shared/datos_camara')
        p('periodo_captura', 0.5)                          # s -> M9 (2 Hz: margen sobre el criterio de 1 Hz)
        p('periodo_envio', 20.0)                           # s entre muestras enviadas a la base
        p('fps_video', 10.0)
        p('codec_video', 'mp4v')                           # mp4v | avc1 | MJPG | XVID
        p('calidad_video', 85)                             # solo MJPG (0-100)
        p('calidad_jpeg', 90)
        p('ancho_envio', 640)                              # px de la muestra enviada (0 = original)
        p('calidad_envio', 75)
        p('auto_mision', True)                             # grabar mientras haya mision en ejecucion
        p('vivo', True)                                    # vista en vivo activa al arrancar
        p('vivo_fps', 2.0)                                 # imagenes/s de la vista en vivo
        p('vivo_ancho', 320)                               # px de ancho de la vista en vivo
        p('vivo_calidad', 60)                              # calidad JPEG de la vista en vivo
        self.P = lambda n: self.get_parameter(n).value

        cb = ReentrantCallbackGroup()
        self.lock = threading.Lock()
        self.ult = None              # (t_recepcion_s, stamp_s, img_bgr, motivo_invalida)
        self.fix = None              # (lat, lon, estado)
        self.grabando = False
        self.manual = False
        self.mision = False
        self.ses = None              # dict de la sesion en curso
        self.t_video = 0.0
        self.vivo = bool(self.P('vivo'))
        self.vivo_enviadas = 0
        self.nombre_mision = ''      # lo publica el coordinador en /coordinador/mision
        self.desfase = None          # reloj de la base - reloj de la Jetson (s)

        if self.P('fuente') == 'prueba':
            self.create_timer(1.0 / 15.0, self.generar_prueba, callback_group=cb)
            self.get_logger().warn('FUENTE DE PRUEBA: imagen sintética generada en el nodo (sin cámara)')
        else:
            self.create_subscription(Image, self.P('topico_imagen'), self.cb_imagen, qos_profile_sensor_data,
                                     callback_group=cb)
        self.create_subscription(NavSatFix, '/ap/navsat', self.cb_fix, QOS_BE, callback_group=cb)
        self.create_subscription(String, '/coordinador/mision', self.cb_nombre, QOS_ACCION, callback_group=cb)
        self.create_subscription(Header, '/coordinador/presencia', self.cb_presencia, QOS_BE, callback_group=cb)
        self.create_subscription(GoalStatusArray, '/usv1/mision/_action/status', self.cb_accion, QOS_ACCION,
                                 callback_group=cb)
        self.pub_muestra = self.create_publisher(CompressedImage, '/usv1/camara/muestra', QOS_REL)
        self.pub_estado = self.create_publisher(String, '/usv1/camara/estado', 10)
        self.create_service(SetBool, '/usv1/camara/grabar', self.srv_grabar, callback_group=cb)
        self.pub_vivo = self.create_publisher(CompressedImage, '/usv1/camara/vivo/compressed', QOS_BE)
        self.create_service(SetBool, '/usv1/camara/vivo', self.srv_vivo, callback_group=cb)
        self.create_timer(1.0 / max(0.1, float(self.P('vivo_fps'))), self.publicar_vivo, callback_group=cb)
        self.create_timer(self.P('periodo_captura'), self.capturar, callback_group=cb)
        self.create_timer(self.P('periodo_envio'), self.enviar, callback_group=cb)
        self.create_timer(1.0, self.publicar_estado, callback_group=cb)
        self.get_logger().info(f'camara_usv1 listo: captura cada {self.P("periodo_captura"):.1f} s, envío cada '
                               f'{self.P("periodo_envio"):.0f} s, vídeo a {self.P("fps_video"):.0f} fps. '
                               f'Grabación {"automática con la misión y " if self.P("auto_mision") else ""}'
                               f'a mano con /usv1/camara/grabar. Vista en vivo '
                               f'{"ACTIVA" if self.vivo else "apagada"} ({self.P("vivo_fps"):.0f} img/s, '
                               f'{self.P("vivo_ancho")} px; /usv1/camara/vivo)')

    # ---------------- entradas ----------------
    def cb_fix(self, m):
        self.fix = (m.latitude, m.longitude, m.status.status)

    def cb_nombre(self, m):
        limpio = ''.join(c if c.isalnum() or c in '-_' else '_' for c in m.data.strip())[:40].strip('_')
        if limpio and limpio != self.nombre_mision:
            self.nombre_mision = limpio
            self.get_logger().info(f'Nombre de la misión recibido de la base: {limpio}')

    def cb_presencia(self, m):
        d = (m.stamp.sec + m.stamp.nanosec * 1e-9) - time.time()
        self.desfase = d if self.desfase is None else 0.9 * self.desfase + 0.1 * d   # suavizado

    def nueva_imagen(self, img, stamp_s):
        t = time.time()
        motivo = '' if img is not None else 'formato'
        if img is not None:
            motivo = degenerada(img)
        with self.lock:
            self.ult = (t, stamp_s, img, motivo)
            ses = self.ses
        if ses and img is not None and t - self.t_video >= 1.0 / self.P('fps_video'):
            self.t_video = t
            self.escribir_video(ses, img)

    def cb_imagen(self, m):
        self.nueva_imagen(a_bgr(m), m.header.stamp.sec + m.header.stamp.nanosec * 1e-9)

    def generar_prueba(self):
        t = time.time()
        img = np.zeros((480, 640, 3), np.uint8)
        img[:] = (60, 90, 40)
        x = int((t * 80) % 640)
        cv2.rectangle(img, (x, 180), (x + 80, 300), (30, 160, 230), -1)
        cv2.putText(img, datetime.now().strftime('%H:%M:%S.%f')[:-3], (20, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.4,
                    (255, 255, 255), 3)
        cv2.putText(img, 'PRUEBA camara_usv1', (20, 440), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
        self.nueva_imagen(img, t - 0.030)        # latencia simulada de 30 ms

    def cb_accion(self, m):
        activa = any(s.status in (GoalStatus.STATUS_EXECUTING, GoalStatus.STATUS_CANCELING) for s in m.status_list)
        if activa != self.mision:
            self.mision = activa
            self.get_logger().info(f'Misión {"EN EJECUCIÓN" if activa else "terminada"} (/usv1/mision)')
            self.actualizar()

    def srv_grabar(self, req, res):
        self.manual = bool(req.data)
        self.actualizar()
        res.success = True
        res.message = (f'grabación {"activa" if self.grabando else "detenida"}'
                       + (f' en {self.ses["dir"]}' if self.ses else ''))
        return res

    def srv_vivo(self, req, res):
        self.vivo = bool(req.data)
        res.success = True
        res.message = f'vista en vivo {"activa" if self.vivo else "apagada"}'
        self.get_logger().info(res.message)
        return res

    # ---------------- sesion ----------------
    def actualizar(self):
        quiere = self.manual or (self.P('auto_mision') and self.mision)
        if quiere and not self.grabando:
            self.iniciar()
        elif not quiere and self.grabando:
            self.terminar()

    def iniciar(self):
        t0 = time.time()
        des = self.desfase if self.desfase is not None else 0.0
        nombre = 'sesion_' + datetime.fromtimestamp(t0 + des).strftime('%Y%m%d_%H%M%S')
        if self.nombre_mision and not self.manual:
            nombre += '_' + self.nombre_mision
        d = os.path.join(self.P('dir_datos'), nombre)
        os.makedirs(os.path.join(d, 'imagenes'), exist_ok=True)
        f = open(os.path.join(d, 'capturas.csv'), 'w', newline='')
        w = csv.writer(f)
        w.writerow(['n', 'hora', 't_epoch', 'stamp_captura', 'latencia_ms', 'valida', 'motivo', 'lat', 'lon',
                    'fix', 'archivo'])
        with self.lock:
            self.ses = {'dir': d, 'nombre': nombre, 'csv': f, 'w': w, 'n': 0, 'validas': 0, 'video': None,
                        'ult_jpeg': None, 'enviadas': 0, 't0': t0, 'desfase': self.desfase,
                        'mision': self.nombre_mision if not self.manual else '',
                        'origen': 'manual' if self.manual else 'misión'}
            self.grabando = True
        self.get_logger().info(f'GRABACIÓN INICIADA ({self.ses["origen"]}): {d}')

    def escribir_video(self, ses, img):
        with self.lock:
            if ses['video'] is None:
                ses['video'], ses['codec'] = self.abrir_video(ses['dir'], img.shape[1], img.shape[0])
                ses['res'] = f'{img.shape[1]}x{img.shape[0]}'
            ses['video'].write(img)

    def abrir_video(self, d, w, h):
        """VideoWriter con el códec pedido; si no se puede abrir, vuelve a mp4v."""
        fps = float(self.P('fps_video'))
        for codec in (str(self.P('codec_video')), 'mp4v'):
            ext = 'avi' if codec in ('MJPG', 'XVID') else 'mp4'
            v = cv2.VideoWriter(os.path.join(d, f'video.{ext}'), cv2.VideoWriter_fourcc(*codec), fps, (w, h))
            if v.isOpened():
                if codec == 'MJPG':
                    v.set(cv2.VIDEOWRITER_PROP_QUALITY, float(self.P('calidad_video')))
                self.get_logger().info(f'Vídeo {w}x{h} a {fps:.0f} fps con el códec {codec} (video.{ext})')
                return v, codec
            self.get_logger().warn(f'No se pudo abrir el vídeo con el códec {codec}')
        return v, 'mp4v'

    def terminar(self):
        with self.lock:
            ses, self.ses, self.grabando = self.ses, None, False
        if ses is None:
            return
        if ses['video'] is not None:
            ses['video'].release()
        ses['csv'].close()
        dur = time.time() - ses['t0']
        n, v = ses['n'], ses['validas']
        if n == 0:      # sesion sin ninguna captura (p. ej. mision abortada al empezar): no se conserva
            import shutil
            shutil.rmtree(ses['dir'], ignore_errors=True)
            self.get_logger().info(f'Sesión sin capturas ({dur:.1f} s): se descarta {ses["nombre"]}')
            return
        resumen = {'sesion': ses['nombre'], 'origen': ses['origen'], 'duracion_s': round(dur, 1),
                   'capturas': n, 'validas': v, 'enviadas': ses['enviadas'],
                   'periodo_captura_s': self.P('periodo_captura'), 'periodo_envio_s': self.P('periodo_envio'),
                   'fuente': self.P('fuente'), 'mision': ses.get('mision', ''),
                   'resolucion': ses.get('res', ''), 'codec_video': ses.get('codec', ''),
                   'fps_video': self.P('fps_video'),
                   'hora_inicio_jetson': datetime.fromtimestamp(ses['t0']).strftime('%Y-%m-%d %H:%M:%S'),
                   'desfase_reloj_s': None if ses.get('desfase') is None else round(ses['desfase'], 3),
                   'hora_inicio_base': (None if ses.get('desfase') is None else datetime.fromtimestamp(
                       ses['t0'] + ses['desfase']).strftime('%Y-%m-%d %H:%M:%S')),
                   'nota_desfase': 'hora de la base = t_epoch de capturas.csv + desfase_reloj_s'}
        with open(os.path.join(ses['dir'], 'resumen.json'), 'w') as f:
            json.dump(resumen, f, indent=2, ensure_ascii=False)
        self.get_logger().info(f'GRABACIÓN TERMINADA: {dur:.0f} s, {n} capturas ({v} válidas), '
                               f'{ses["enviadas"]} muestras enviadas. Datos en {ses["dir"]}')

    # ---------------- temporizadores ----------------
    def capturar(self):
        with self.lock:
            ses, ult = self.ses, self.ult
        if ses is None:
            return
        ahora = time.time()
        ses['n'] += 1
        n = ses['n']
        lat = lon = ''
        fix = ''
        if self.fix:
            lat, lon, fix = f'{self.fix[0]:.7f}', f'{self.fix[1]:.7f}', self.fix[2]
        if ult is None or ahora - ult[0] > self.P('periodo_captura'):
            ses['w'].writerow([n, datetime.now().strftime('%H:%M:%S.%f')[:-3], f'{ahora:.3f}', '', '', 0,
                               'sin imagen reciente', lat, lon, fix, ''])
            return
        t_rx, stamp, img, motivo = ult
        lat_ms = (t_rx - stamp) * 1000.0
        archivo = ''
        if img is not None:
            archivo = f'img_{n:05d}_{datetime.fromtimestamp(stamp).strftime("%H%M%S")}.jpg'
            ok, jpg = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, int(self.P('calidad_jpeg'))])
            if ok:
                with open(os.path.join(ses['dir'], 'imagenes', archivo), 'wb') as f:
                    f.write(jpg.tobytes())
                ses['ult_jpeg'] = (img, stamp)
            else:
                archivo, motivo = '', 'error JPEG'
        valida = int(motivo == '')
        ses['validas'] += valida
        ses['w'].writerow([n, datetime.fromtimestamp(stamp).strftime('%H:%M:%S.%f')[:-3], f'{t_rx:.3f}',
                           f'{stamp:.3f}', f'{lat_ms:.1f}', valida, motivo, lat, lon, fix, archivo])
        if n % 30 == 0:
            ses['csv'].flush()

    def enviar(self):
        with self.lock:
            ses = self.ses
        if ses is None or ses['ult_jpeg'] is None:
            return
        img, stamp = ses['ult_jpeg']
        a = int(self.P('ancho_envio'))
        if a > 0 and img.shape[1] > a:
            img = cv2.resize(img, (a, int(img.shape[0] * a / img.shape[1])))
        ok, jpg = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, int(self.P('calidad_envio'))])
        if not ok:
            return
        m = CompressedImage()
        m.header.stamp.sec = int(stamp)
        m.header.stamp.nanosec = int((stamp % 1) * 1e9)
        m.header.frame_id = 'camara_usv1'
        m.format = 'jpeg'
        m.data = jpg.tobytes()
        self.pub_muestra.publish(m)
        ses['enviadas'] += 1
        self.get_logger().info(f'Muestra {ses["enviadas"]} enviada a la base ({len(m.data) / 1024:.0f} KB)')

    def publicar_vivo(self):
        if not self.vivo or self.pub_vivo.get_subscription_count() == 0:
            return
        with self.lock:
            ult = self.ult
        if ult is None or ult[2] is None or time.time() - ult[0] > 2.0:
            return
        _, stamp, img, _ = ult
        a = int(self.P('vivo_ancho'))
        if a > 0 and img.shape[1] > a:
            img = cv2.resize(img, (a, int(img.shape[0] * a / img.shape[1])), interpolation=cv2.INTER_AREA)
        ok, jpg = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, int(self.P('vivo_calidad'))])
        if not ok:
            return
        m = CompressedImage()
        m.header.stamp.sec = int(stamp)
        m.header.stamp.nanosec = int((stamp % 1) * 1e9)
        m.header.frame_id = 'camara_usv1'
        m.format = 'jpeg'
        m.data = jpg.tobytes()
        self.pub_vivo.publish(m)
        self.vivo_enviadas += 1

    def publicar_estado(self):
        with self.lock:
            ses, ult = self.ses, self.ult
        e = {'grabando': self.grabando, 'mision': self.mision, 'manual': self.manual,
             'imagen_hace_s': None if ult is None else round(time.time() - ult[0], 2),
             'vivo': self.vivo, 'vivo_espectadores': self.pub_vivo.get_subscription_count(),
             'vivo_enviadas': self.vivo_enviadas}
        if ses:
            e.update({'sesion': ses['nombre'], 'capturas': ses['n'], 'validas': ses['validas'],
                      'enviadas': ses['enviadas']})
        self.pub_estado.publish(String(data=json.dumps(e)))


def main():
    rclpy.init()
    n = CamaraUSV1()
    ex = MultiThreadedExecutor(num_threads=4)
    ex.add_node(n)
    try:
        ex.spin()
    except KeyboardInterrupt:
        pass
    finally:
        n.terminar()       # cierra el video y el CSV aunque se interrumpa
        n.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
