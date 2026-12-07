#!/usr/bin/env python3
"""Vuelca el grafo de ROS 2 (nodos, tópicos, servicios y acciones) a JSON y DOT.
Uso (en base_jazzy): ROS_SUPER_CLIENT=TRUE python3 grafo_ros.py <salida_sin_extension> [segundos]
"""
import json, sys, time
import rclpy

OCULTAR_TOP = ('/rosout', '/parameter_events')
OCULTAR_SRV = ('/describe_parameters', '/get_parameter_types', '/get_parameters',
               '/list_parameters', '/set_parameters', '/set_parameters_atomically',
               '/get_type_description')
OCULTAR_NODO = ('/_ros2cli', '/grafo_ros', '/launch_ros', '/transform_listener_impl')


def accion(nombre):
    for suf in ('/_action/feedback', '/_action/status', '/_action/send_goal',
                '/_action/cancel_goal', '/_action/get_result'):
        if nombre.endswith(suf):
            return nombre[:-len(suf)]
    return None


def main():
    salida = sys.argv[1] if len(sys.argv) > 1 else 'grafo'
    espera = float(sys.argv[2]) if len(sys.argv) > 2 else 8.0
    rclpy.init()
    n = rclpy.create_node('grafo_ros')
    t0 = time.time()
    while time.time() - t0 < espera:
        rclpy.spin_once(n, timeout_sec=0.2)

    g = {'hora': time.strftime('%Y-%m-%d %H:%M:%S'), 'nodos': {}}
    for nombre, ns in n.get_node_names_and_namespaces():
        full = (ns.rstrip('/') + '/' + nombre) if ns != '/' else '/' + nombre
        if any(full.startswith(o) for o in OCULTAR_NODO):
            continue
        d = {'pub': [], 'sub': [], 'srv': [], 'cli': [], 'acc_srv': set(), 'acc_cli': set()}
        try:
            pubs = n.get_publisher_names_and_types_by_node(nombre, ns)
            subs = n.get_subscriber_names_and_types_by_node(nombre, ns)
            srvs = n.get_service_names_and_types_by_node(nombre, ns)
            clis = n.get_client_names_and_types_by_node(nombre, ns)
        except Exception as e:  # nodo que desaparece durante la lectura
            print('aviso:', full, e)
            continue
        for t, ty in pubs:
            a = accion(t)
            if a: d['acc_srv'].add(a); continue
            if t not in OCULTAR_TOP: d['pub'].append([t, ty[0]])
        for t, ty in subs:
            a = accion(t)
            if a: d['acc_cli'].add(a); continue
            if t not in OCULTAR_TOP: d['sub'].append([t, ty[0]])
        for s, ty in srvs:
            a = accion(s)
            if a: d['acc_srv'].add(a); continue
            if not s.endswith(OCULTAR_SRV): d['srv'].append([s, ty[0]])
        for s, ty in clis:
            a = accion(s)
            if a: d['acc_cli'].add(a); continue
            if not s.endswith(OCULTAR_SRV): d['cli'].append([s, ty[0]])
        d['acc_srv'] = sorted(d['acc_srv']); d['acc_cli'] = sorted(d['acc_cli'])
        g['nodos'][full] = d
    n.destroy_node(); rclpy.shutdown()

    with open(salida + '.json', 'w') as f:
        json.dump(g, f, indent=1, ensure_ascii=False)

    # DOT al estilo de rqt_graph (Nodes/Topics): nodos = elipses, tópicos = cajas
    L = ['digraph ros {', ' rankdir=LR; node [fontname="Helvetica"];']
    tops = set()
    for nd, d in g['nodos'].items():
        L.append(f' "{nd}" [shape=ellipse];')
        for t, _ in d['pub']:
            tops.add(t); L.append(f' "{nd}" -> "T:{t}";')
        for t, _ in d['sub']:
            tops.add(t); L.append(f' "T:{t}" -> "{nd}";')
        for a in d['acc_cli']:
            tops.add('A:' + a); L.append(f' "{nd}" -> "T:A:{a}" [style=dashed];')
        for a in d['acc_srv']:
            tops.add('A:' + a); L.append(f' "T:A:{a}" -> "{nd}" [style=dashed];')
    for t in sorted(tops):
        if t.startswith('A:'):
            L.append(f' "T:{t}" [shape=box, style="rounded,dashed", label="{t[2:]} (acción)"];')
        else:
            L.append(f' "T:{t}" [shape=box, label="{t}"];')
    L.append('}')
    with open(salida + '.dot', 'w') as f:
        f.write('\n'.join(L) + '\n')
    print(f'{len(g["nodos"])} nodos, {len([t for t in tops if not t.startswith("A:")])} tópicos, '
          f'{len([t for t in tops if t.startswith("A:")])} acciones -> {salida}.json / {salida}.dot')


if __name__ == '__main__':
    main()
