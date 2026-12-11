"""ros_graph_render: grafo de ROS 2 simplificado de la flota a partir de la captura de grafo_ros.py.

Lee grafo_mision.json (nodos con sus publicadores, suscriptores, clientes de servicio y acciones),
agrupa los nodos por equipo (Jetson del USV1 o estación base), añade los dos autopilotos, omite los
tópicos auxiliares (tf, diagnósticos, mavlink, metadatos de la cámara) y escribe un archivo DOT.
La versión del informe (Sección 6.1) es figures/ros_graph/grafo_ros2_mision.dot, ajustada a mano después
(nodo de telemetría del registro de la flota). Render:  dot -Tpng grafo.dot -o grafo.png

Uso:  python3 ros_graph_render.py grafo_mision.json grafo.dot
"""
import json, sys, collections
g = json.load(open(sys.argv[1]))['nodos']; out=sys.argv[2]
def canon(n): return '/usv2/mavros' if n.startswith('/usv2/mavros') else n
EXCL=('/rosbag2_recorder','/usv2/transform_listener')
HOST={'/coordinador':'base','/registro_flota':'base','/medidor_m5':'base','/receptor_muestras':'base',
 '/visor_vivo':'base','/usv2/mavros':'base','/mision_usv1':'usv1','/camara_usv1':'usv1','/eco_usv1':'usv1',
 '/vigilancia_datos_usv1':'usv1','/camera/camera':'usv1'}
AP1,AP2='AP1','AP2'
TOPX=('/tf','/tf_static','/diagnostics','/uas2/mavlink_sink','/uas2/mavlink_source','/events/write_split',
 '/camera/camera/color/camera_info','/camera/camera/color/metadata','/camera/camera/extrinsics/depth_to_color')
pubs,subs=collections.defaultdict(set),collections.defaultdict(set); srv=collections.defaultdict(set); acli=set(); asrv=set()
for n,d in g.items():
    if n.startswith(EXCL): continue
    c=canon(n)
    for t,_ in d['pub']:
        if t not in TOPX: pubs[t].add(c)
    for t,_ in d['sub']:
        if t not in TOPX: subs[t].add(c)
    for s,_ in d['cli']:
        b=AP1 if s.startswith('/ap/') else '/usv2/mavros'
        if b!=c: srv[(c,b)].add(s.split('/')[-1])
    if '/usv1/mision' in d['acc_srv']: asrv.add(c)
    if '/usv1/mision' in d['acc_cli']: acli.add(c)
for t in list(subs):
    if t.startswith('/ap/') and not pubs[t]: pubs[t].add(AP1)
for t in list(pubs):
    if t.startswith('/ap/') and not subs[t]: subs[t].add(AP1)
for t in subs: subs[t]-=pubs[t]
topics=sorted(t for t in set(pubs)|set(subs) if pubs[t] and subs[t])
ID=lambda x:'x'+''.join(ch if ch.isalnum() else '_' for ch in x)
C={'usv1':'#DCE8F7','base':'#F3E9D2'}
L=['digraph ros {','rankdir=LR; newrank=true; nodesep=0.10; ranksep=0.42; splines=true;',
 'node [fontname="DejaVu Sans", fontsize=11]; edge [color="#4d4d4d", arrowsize=0.55, penwidth=0.8];']
def node(n):
    h=HOST[n]; return f'{ID(n)} [label="{n}", shape=ellipse, style=filled, fillcolor="{C[h]}", penwidth=1.2];'
for n in HOST: L.append(node(n))
L.append(f'{ID(AP1)} [label="Pixhawk 6X (USV1)\\nArduPilot · AP_DDS por USB", shape=box3d, style=filled, fillcolor="#E6E6E6"];')
L.append(f'{ID(AP2)} [label="Pixhawk 6X (USV2)\\nArduPilot · MAVLink por UDP", shape=box3d, style=filled, fillcolor="#E6E6E6"];')
for t in topics:
    p=next(iter(pubs[t])); h='usv1' if p==AP1 else HOST[p]
    L.append(f'{ID(t)} [label="{t}", shape=box, fontsize=9.5, style=filled, fillcolor=white, color="{"#5B7FB0" if h=="usv1" else "#B08B4A"}"];')
L.append('xact [label="/usv1/mision\\n(acción)", shape=box, style="rounded,dashed,filled", fillcolor=white, fontsize=9.5];')
for t in topics:
    for p in pubs[t]: L.append(f'{ID(p)} -> {ID(t)};')
    for s in subs[t]: L.append(f'{ID(t)} -> {ID(s)};')
for c in acli: L.append(f'{ID(c)} -> xact [style=dashed];')
for s in asrv: L.append(f'xact -> {ID(s)} [style=dashed];')
for (a,b),ss in srv.items():
    lab='\\n'.join(sorted(ss))
    L.append(f'{ID(a)} -> {ID(b)} [style=dotted, color="#B0453A", fontcolor="#B0453A", fontsize=8.5, label="{lab}", constraint=false];')
L.append(f'{ID(AP2)} -> {ID("/usv2/mavros")} [dir=both, penwidth=2, color="#888888", label="MAVLink", fontsize=8.5];')
R=[[AP1,'/camera/camera'],
   ['/mision_usv1','/camara_usv1','/vigilancia_datos_usv1','/eco_usv1'],
   ['/coordinador','/receptor_muestras','/visor_vivo','/medidor_m5'],
   ['/usv2/mavros'],['/registro_flota']]
for r in R: L.append('{rank=same; '+' '.join(ID(x) for x in r)+';}')
L.append(f'{{rank=same; {ID(AP2)}; {ID("/usv2/mavros")};}}'.replace(f'{{rank=same; {ID(AP2)}; {ID("/usv2/mavros")};}}', ''))
# leyenda
L.append('subgraph cluster_ley { label="Leyenda"; fontname="DejaVu Sans Bold"; fontsize=10; color="#aaaaaa"; style=rounded;')
L.append(' l1 [label="Nodo en la Jetson del USV1", shape=ellipse, style=filled, fillcolor="#DCE8F7", fontsize=9];')
L.append(' l2 [label="Nodo en la estación base", shape=ellipse, style=filled, fillcolor="#F3E9D2", fontsize=9];')
L.append(' l3 [label="Tópico", shape=box, fontsize=9];')
L.append(' l4 [label="Servicio (cliente → servidor)", shape=plaintext, fontsize=9, fontcolor="#B0453A"];')
L.append(' l1 -> l2 -> l3 -> l4 [style=invis]; }')
L.append('}')
open(out,'w').write('\n'.join(L)+'\n'); print(len(topics),'tópicos')
