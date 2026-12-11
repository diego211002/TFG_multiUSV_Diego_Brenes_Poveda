"""ros_graph_panels: paneles de detalle del grafo de ROS 2 (misión del líder, coordinación del
seguidor, percepción, y medida y registro).

Lee g3.dot del directorio actual, que es figures/ros_graph/grafo_ros2_mision.dot (copiarlo con ese
nombre), selecciona los nodos y tópicos de cada panel y genera grafo_<panel>.pdf y grafo_<panel>.png
con Graphviz (dot). Requiere Graphviz instalado.

Uso:  cp ../../figures/ros_graph/grafo_ros2_mision.dot g3.dot && python3 ros_graph_panels.py
"""
import re, subprocess, sys
src=open('g3.dot').read().splitlines()
head=[l for l in src[:3]]
defs={}; edges=[]; extra=[]
for l in src[3:]:
    m=re.match(r'^(\w+) \[',l)
    if m and '->' not in l: defs[m.group(1)]=l; continue
    m=re.match(r'^(\w+) -> (\w+)',l)
    if m: edges.append((m.group(1),m.group(2),l))
def ID(x): return 'x'+''.join(ch if ch.isalnum() else '_' for ch in x)
P={
'a_lider':['AP1','/mision_usv1','/coordinador','/ap/cmd_gps_pose','/ap/geopose/filtered','/ap/status','/ap/goal_lla','/ap/navsat','/coordinador/presencia','#act'],
'b_seguidor':['/coordinador','/usv2/mavros','AP2','/usv2/mavros/setpoint_position/global','/usv2/mavros/state','/usv2/mavros/statustext/recv','/usv2/mavros/global_position/global','AP1','/ap/geopose/filtered','/ap/status'],
'c_percepcion':['/camera/camera','/camera/camera/color/image_raw','/camara_usv1','/usv1/camara/vivo/compressed','/visor_vivo','/usv1/camara/muestra','/receptor_muestras','/ap/navsat','AP1','/coordinador','/coordinador/mision','/coordinador/presencia','#act'],
'd_medida':['/medidor_m5','/usv1/latencia/ping','/eco_usv1','/usv1/latencia/pong','/usv2/mavros/timesync_status','/usv2/mavros','/vigilancia_datos_usv1','/ap/time','AP1','/registro_flota','#tel'],
}
for name,items in P.items():
    ids=set()
    for it in items:
        ids.add('xact' if it=='#act' else 'xtel' if it=='#tel' else ID(it))
    L=[h.replace('rankdir=LR','rankdir=TB').replace('ranksep=0.42','ranksep=0.35') for h in head]
    L+= [defs[i] for i in ids if i in defs]
    L+= [l for a,b,l in edges if a in ids and b in ids]
    L.append('}')
    open(f'p_{name}.dot','w').write('\n'.join(L)+'\n')
    subprocess.run(['dot','-Tpdf',f'p_{name}.dot','-o',f'grafo_{name}.pdf'],check=True)
    subprocess.run(['dot','-Tpng','-Gdpi=90',f'p_{name}.dot','-o',f'grafo_{name}.png'],check=True)
    missing=[i for i in ids if i not in defs]; print(name,'faltan',missing)
