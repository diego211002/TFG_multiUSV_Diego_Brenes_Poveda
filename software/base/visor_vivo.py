#!/usr/bin/env python3
"""Visor en la base de la vista en vivo del USV1 (/usv1/camara/vivo/compressed).

Se suscribe con BEST_EFFORT (igual que publica la Jetson) y sirve las imágenes como vídeo MJPEG en una
página web local: se abre en el navegador de Windows en http://localhost:<puerto> (8080).
Debajo de la imagen muestra la hora de captura, la edad al llegar a la base (relojes de la Jetson y de la
base: orientativa) y las imágenes/s recibidas. v2: sin OpenCV (la base no lo tiene): reenvía el JPEG tal cual. Cada 10 s imprime un resumen en la terminal.
No guarda nada: las imágenes de las métricas son las capturas de la Jetson y las muestras cada 20 s.

Uso (dentro de base_jazzy): python3 visor_vivo.py [--puerto 8080]
"""
import argparse
import threading
import time
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import json
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy
from sensor_msgs.msg import CompressedImage

QOS_BE = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT, history=HistoryPolicy.KEEP_LAST)
TOPICO = '/usv1/camara/vivo/compressed'

PAGINA = b"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>USV1 - vista en vivo</title>
<style>body{background:#111;color:#ddd;font-family:sans-serif;text-align:center}
img{width:min(95vw,960px);border:1px solid #444}#e{font-size:1.2em;margin:8px}</style></head>
<body><h3>USV1 &mdash; vista en vivo</h3><img src="/video"><div id="e">esperando im&aacute;genes...</div>
<script>setInterval(async()=>{try{const r=await(await fetch('/estado')).json();
document.getElementById('e').textContent=r.texto}catch(x){}},500)</script><p>Fuente: /usv1/camara/vivo/compressed
(BEST_EFFORT). Si la imagen se congela, el enlace o la c&aacute;mara no entregan datos.</p></body></html>"""


class Visor(Node):
    def __init__(self):
        super().__init__('visor_vivo')
        self.lock = threading.Condition()
        self.jpg = None
        self.n = 0
        self.llegadas = deque(maxlen=50)
        self.edades = deque(maxlen=50)
        self.kb = deque(maxlen=50)
        self.texto = 'esperando imágenes...'
        self.create_subscription(CompressedImage, TOPICO, self.cb, QOS_BE)
        self.create_timer(10.0, self.resumen)

    def cb(self, m):
        t = time.time()
        st = m.header.stamp.sec + m.header.stamp.nanosec * 1e-9
        datos = bytes(m.data)
        if not datos.startswith(b'\xff\xd8'):      # no es un JPEG
            return
        self.llegadas.append(t)
        self.edades.append(t - st)
        self.kb.append(len(m.data) / 1024)
        fps = (len(self.llegadas) - 1) / (self.llegadas[-1] - self.llegadas[0]) if len(self.llegadas) > 1 else 0
        with self.lock:
            self.texto = (f'captura {datetime.fromtimestamp(st):%H:%M:%S}  ·  edad {t - st:.2f} s  ·  '
                          f'{fps:.1f} img/s  ·  {len(datos) / 1024:.0f} KB')
            self.jpg = datos
            self.n += 1
            self.lock.notify_all()

    def resumen(self):
        if not self.llegadas or time.time() - self.llegadas[-1] > 10:
            print(f'[{datetime.now():%H:%M:%S}] sin imágenes en los últimos 10 s '
                  f'(¿vista apagada, cámara sin imagen o enlace caído?)', flush=True)
            return
        dt = self.llegadas[-1] - self.llegadas[0]
        fps = (len(self.llegadas) - 1) / dt if dt > 0 else 0
        kbs = sum(self.kb) / dt if dt > 0 else 0
        print(f'[{datetime.now():%H:%M:%S}] {self.n} imágenes  {fps:.1f} img/s  '
              f'edad media {sum(self.edades) / len(self.edades):.2f} s  '
              f'{sum(self.kb) / len(self.kb):.0f} KB/img  ~{kbs * 8 / 1000:.2f} Mbit/s', flush=True)


def servidor(visor, puerto):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            if self.path == '/video':
                self.send_response(200)
                self.send_header('Content-Type', 'multipart/x-mixed-replace; boundary=frame')
                self.send_header('Cache-Control', 'no-cache')
                self.end_headers()
                ultimo = -1
                try:
                    while True:
                        with visor.lock:
                            visor.lock.wait_for(lambda: visor.n != ultimo, timeout=5)
                            jpg, ultimo = visor.jpg, visor.n
                        if jpg is None:
                            continue
                        self.wfile.write(b'--frame\r\nContent-Type: image/jpeg\r\nContent-Length: '
                                         + str(len(jpg)).encode() + b'\r\n\r\n' + jpg + b'\r\n')
                except (BrokenPipeError, ConnectionResetError):
                    return
            elif self.path == '/estado':
                txt = visor.texto
                if visor.llegadas and time.time() - visor.llegadas[-1] > 3:
                    txt = f'SIN IMÁGENES desde hace {time.time() - visor.llegadas[-1]:.0f} s  ·  última: ' + txt
                cuerpo = json.dumps({'texto': txt}).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(cuerpo)
            else:
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.end_headers()
                self.wfile.write(PAGINA)

    srv = ThreadingHTTPServer(('0.0.0.0', puerto), H)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--puerto', type=int, default=8080)
    a = ap.parse_args()
    rclpy.init()
    v = Visor()
    servidor(v, a.puerto)
    print(f'== Vista en vivo del USV1: abre http://localhost:{a.puerto} en el navegador (Ctrl+C termina) ==',
          flush=True)
    try:
        rclpy.spin(v)
    except KeyboardInterrupt:
        pass
    finally:
        v.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
