"""Plot two Amsterdam witnesses for the same OD using the archived road geometry.

The two detailed records have different local metric origins. The full routes
and underlying OSM road network are aligned in UTM zone 31N. No basemap tiles
or online services are used. The grey road layer shows the network supplied
with the benchmark, not a survey of other local streets.
"""
import hashlib
from itertools import pairwise
from matplotlib.collections import LineCollection
from matplotlib.patches import Polygon, Circle
from matplotlib import patheffects as pe
import networkx as nx
from pyproj import Transformer
from shapely import wkt
from shapely.geometry import LineString
from scipy.spatial import ConvexHull
from style import (ROOT,BLUE,RED,TEAL,INK,GREY,PALE,Line2D,dataset,sheet,head,
                   axes,clean,np,save,legend,dot,note)

data=dataset("fig1_amsterdam")
h=data["same_OD_hub_control"]
c=data["cluster_absorption_witness"]
assert h["od"]==c["od"] and c["od"]["number_one_based"]==12
assert not h["physical_OD_reachable"] and h["with_only_this_hub_reachable"]
assert c["physical_reachable"] and not c["absorb_reachable"]
assert c["only_one_cluster_label_removed_reachable"]
assert set(c["physical_walk"]).isdisjoint(c["absorbed_selected_ports"])
assert h["site"]==2018 and c["selected_site_on_cluster"]==136
assert h["geometry"]["crs"]==c["geometry"]["crs"]=="EPSG:32631"
file=ROOT/"data"/"cities"/"Amsterdam.graph.graphml"
assert hashlib.sha256(file.read_bytes()).hexdigest()==data["graphml_sha256"]
net=nx.read_graphml(file)
project=Transformer.from_crs(4326,32631,always_xy=True).transform
roads=[]
for u,v,attr in net.edges(data=True):
    if attr.get("geometry"):
        xy=np.array(wkt.loads(attr["geometry"]).coords)
    else:
        xy=np.array([[float(net.nodes[w][k]) for k in ("x","y")] for w in (u,v)])
    roads.append(np.array(project(*xy.T)).T)
back=dict(facecolor="white",edgecolor="none",pad=.25)
halo=[pe.withStroke(foreground="white",linewidth=2.8)]


def geometry(r):
    g=r["geometry"]
    offset=np.asarray(g["local_origin_utm_m"])
    p={v["vertex"]:np.asarray(v["xy_m"]) for v in g["road_vertices_and_ports"]}
    arcs={(t["u"],t["v"]):np.array(t["geometry_xy_m"]) for t in g["physical_arcs"]}
    legs=[r["physical_walk"]] if "physical_walk" in r else [r["physical_prefix"],r["physical_suffix"]]
    traces=[]
    for leg in legs:
        for u,v in pairwise(leg):
            assert np.allclose(arcs[u,v][[0,-1]],[p[u],p[v]],atol=.002,rtol=0)
        traces.append(np.concatenate([arcs[k] for k in pairwise(leg)]))
    return offset,p,arcs,traces


oh,ph,ah,th=geometry(h)
oc,pc,ac,tc=geometry(c)
s,t=c["od"]["s"],c["od"]["t"]
for code,key in ((s,"source_graphml_node"),(t,"target_graphml_node")):
    node=net.nodes[c["od"][key]]
    assert np.linalg.norm(oh+ph[code]-oc-pc[code])<.002
    assert np.linalg.norm(oh+ph[code]-project(float(node["x"]),float(node["y"])))<.002
p,q=ph[h["in_port"]],ph[h["out_port"]]
assert abs(np.linalg.norm(p-q)-h["port_gap_m"])<.001
assert round(np.linalg.norm(pc[1261]-pc[3481]),2)==.27
assert (3490,1261) in pairwise(c["physical_walk"]) and (1261,14825) in pairwise(c["physical_walk"])


def window(box,centre,width):
    a=axes(f,*box)
    x,y=centre
    height=width*box[3]/box[2]
    a.set(xlim=(x-width/2,x+width/2),ylim=(y-height/2,y+height/2),aspect="equal",
          xticks=[],yticks=[],facecolor=PALE)
    clean(a)
    return a


def layer(a,lines,colour,lw,z):
    bounds=np.array([a.get_xlim(),a.get_ylim()])
    visible=[l for l in lines if (l.min(0)<=bounds[:,1]).all() and (l.max(0)>=bounds[:,0]).all()]
    a.add_collection(LineCollection(visible,colors=colour,linewidths=lw,
                                   capstyle="round",joinstyle="round",zorder=z))


def bar(a,metres,label,x=.045,y=.075):
    left,right=a.get_xlim()
    bottom,top=a.get_ylim()
    at=left+(right-left)*x
    up=bottom+(top-bottom)*y
    a.plot([at,at+metres],[up,up],lw=1.45,c=INK,zorder=10,path_effects=halo,solid_capstyle="butt")
    a.annotate(label,(at+metres/2,up),(0,2.4),textcoords="offset points",ha="center",va="bottom",
               fontsize=8.25,zorder=10,bbox=back)


def terminal(a,xy,letter,delta):
    a.scatter(*xy,s=28,marker="o" if letter=="s" else "D",fc="white",ec=INK,lw=1.15,zorder=7)
    a.annotate(letter,xy,delta,textcoords="offset points",ha="center",va="center",weight="bold",
               style="italic",fontsize=9,bbox=back,zorder=8)


def trace(a,lines,width=1.75):
    layer(a,lines,"white",width+1.55,3)
    layer(a,lines,BLUE,width,4)


def direction(a,points,near):
    # Interpolate along the ordered trace, never across a discontinuity.
    from shapely.geometry import Point
    path=LineString(points)
    u=path.project(Point(near))
    d=np.diff(a.get_xlim())[0]/(a.get_position().width*f.get_figwidth()*72)
    assert 4*d<u<path.length-4*d
    p,q=[path.interpolate(u+v*d).coords[0] for v in (-3.8,3.8)]
    a.annotate("",q,p,arrowprops=dict(arrowstyle="-|>",color=BLUE,lw=1.3,mutation_scale=11,
                                      shrinkA=0,shrinkB=0),zorder=6)


def local(a,d,lines):
    layer(a,[np.array(k["polyline_xy_m"]) for k in d["geometry"]["roads"]],"#BCCAD6",1.75,1)
    trace(a,lines,2)
    bar(a,10,"10 m")


f=sheet(321)
head(f,2,8,"a   Physical plan, cost 37")
head(f,267,8,"b   Absorption plan, cost 54")
a=window((2,19,256,122),oh+[2360,-119],7240)
b=window((267,19,137,122),oc+[316,238],1010)
for axis,origin,points,lines in [(a,oh,ph,th),(b,oc,pc,tc)]:
    layer(axis,roads,"#C4D1DC",.55,1)
    trace(axis,[line+origin for line in lines])
    terminal(axis,origin+points[s],"s",(-8,-3) if axis==a else (7,-5))
    terminal(axis,origin+points[t],"t",(-9,6) if axis==a else (8,3))
    axis.annotate("N",(.935,.82),xycoords="axes fraction",ha="center",va="top",
                  fontsize=8.3,bbox=back)
    axis.annotate("",(.935,.97),(.935,.815),xycoords="axes fraction",
                  arrowprops=dict(arrowstyle="-|>",color=INK,lw=1.05,mutation_scale=10))
# At the projected crossing there is no common road vertex. Leave a
# narrow gap in one stroke so that the two directions stay traceable.
crossing=LineString(ah[751,10866]).intersection(LineString(ah[1255,3462]))
assert crossing.geom_type=="Point"
trace1=LineString(ah[751,10866])
u=trace1.project(crossing)
from shapely.ops import substring
assert 40<u<trace1.length-40
bridge=np.array(substring(trace1,u-38,u+38).coords)+oh
layer(a,[bridge],"white",4.3,4.1)
layer(a,[ah[751,10866]+oh],BLUE,1.75,4.2)
for xy in [(380,-1370),(4300,530),(1400,1090)]:
    direction(a,th[0]+oh,np.array(xy)+oh)
direction(b,tc[0]+oc,oc+[240,201])
bar(a,1000,"1 km",.78)
bar(b,200,"200 m",.69)
a.add_patch(Circle(oh,221,ec=RED,fc="none",lw=1.35,zorder=5))
b.add_patch(Circle(oc,57,ec=RED,fc="none",lw=1.35,zorder=5))
head(f,2,155,"c   Site 2018, Spoorlaan")
head(f,208,155,"d   Site 136, cluster 3")
d=window((2,166,196,120),(0,0),100)
e=window((208,166,196,120),(2,-3),100)
local(d,h,th)
local(e,c,tc)
direction(d,th[0],(-7,12))
direction(e,tc[0],(32,-3))
direction(e,tc[0],(11,20))
d.add_patch(Circle((0,0),20,ec=TEAL,fc="none",ls=(0,(2,2)),lw=1.1,zorder=2))
d.annotate("",q,p,arrowprops=dict(arrowstyle="-|>",color=RED,lw=1.75,mutation_scale=10,
                                  shrinkA=2,shrinkB=3),zorder=6)
d.scatter(*np.array([p,q]).T,marker="o",s=21,fc="white",ec=RED,lw=1.2,zorder=7)
d.annotate("10.18 m",(p+q)/2,(-47,-19),textcoords="offset points",ha="center",
           color=RED,arrowprops=dict(arrowstyle="-",lw=.75,color=RED),bbox=back,zorder=8)
d.annotate("t",ph[t],(25,-20),textcoords="offset points",style="italic",weight="bold",
           arrowprops=dict(arrowstyle="-",lw=.8,color=INK),bbox=back,zorder=8)
members=np.array([pc[v] for v in c["member_nodes"]])
e.add_patch(Polygon(members[ConvexHull(members).vertices],ec=GREY,fc="#D8E5EB",alpha=.7,lw=.85,zorder=1.8))
e.scatter(*np.array([pc[v] for v in c["absorbed_selected_ports"]]).T,s=18,marker="s",
          fc="white",ec=RED,lw=1.1,zorder=5)
x,y=pc[1261]
e.add_patch(Circle((x,y),3.35,ec=INK,fc="none",lw=.9,zorder=6))
e.plot([x+3,19],[y-1.7,-7],color=INK,lw=.65,zorder=6)
z=e.inset_axes([.605,.022,.38,.405],zorder=11)
z.set(xlim=(x-.62,x+.76),ylim=(y-.52,y+.38),aspect="equal",xticks=[],yticks=[])
for sp in z.spines.values():
    sp.set_visible(True)
    sp.set_edgecolor(GREY)
assert (3481,1261) in ac and (1261,3481) not in ac
layer(z,[ac[7691,3481],ac[3481,1261],ac[1261,3472]],"#A1B2C0",1.55,1)
trace(z,tc)
# On road 132 the traffic direction is into the junction. The blue
# trajectory enters on another approach and never traverses port 3481.
z.annotate("",pc[1261],pc[3481],arrowprops=dict(arrowstyle="-|>",lw=1,mutation_scale=7,
           shrinkA=2.9,shrinkB=2.9,color="#647D92"),zorder=4.6)
z.annotate("",pc[1261],pc[3490],arrowprops=dict(arrowstyle="-|>",lw=1.3,mutation_scale=8.7,
           shrinkA=2,shrinkB=9,color=BLUE),zorder=5)
z.scatter(x,y,s=16,fc=BLUE,zorder=5)
z.scatter(*pc[3481],s=22,marker="s",fc="white",ec=RED,lw=1.1,zorder=5)
z.annotate("1261",(x,y),(-27,6),textcoords="offset points",color=BLUE,fontsize=8.3,bbox=back)
z.annotate("3481",pc[3481],(6,-4),textcoords="offset points",color=RED,fontsize=8.3,bbox=back)
legend(f,203,299,[Line2D([],[],c=BLUE,lw=1.8),dot(RED,'o',False,4,"-"),
       dot(TEAL,"",False,4,(0,(2,2))),dot(RED,'s',False,4)],
       ["Road segment","Hub transfer","Footprint","Absorbed port"])
note(f,203,313,"Map data © OpenStreetMap contributors   ·   openstreetmap.org/copyright",
     ha="center",color="#415669",size=8.25)
save(f,"fig02_amsterdam")
