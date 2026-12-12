"""Local metric road geometry, two fixed-plan controls and a Blender illustration."""
from style import *
from scipy.spatial import ConvexHull
from PIL import Image
from matplotlib.patches import Circle, Polygon

d = json.loads((ROOT / "results/suite2_spatial/fig1_amsterdam_v4.json").read_text())
f = canvas(109)
head(f,.007,.994,"a   One gantry, two directions")
head(f,.54,.994,"b   S115, trip 20")
head(f,.007,.537,"c   A new crossing, trip 12")
head(f,.54,.537,"d   A missed route, trip 12")
a = f.add_axes([.004,.611,.49,.336])
im = Image.open(Path(__file__).with_name("fig1a_gantry_blender.png"))
a.imshow(im)
a.axis("off")


def panel(bounds,key,centre):
    r = d[key]
    g = r["geometry"]
    a = f.add_axes(bounds)
    x,y = centre
    a.set(xlim=(x-46,x+46),ylim=(y-27.5,y+27.5),aspect="equal",facecolor="#F5F7F9")
    a.set_xticks([])
    a.set_yticks([])
    for sp in a.spines.values():
        sp.set_visible(False)
    for road in g["roads"]:
        a.plot(*np.asarray(road["polyline_xy_m"]).T, color="#BBC6D0",lw=1.8,zorder=1)
    arcs = {(t["u"],t["v"]):t["geometry_xy_m"] for t in g["physical_arcs"]}
    points = {p["vertex"]:p["xy_m"] for p in g["road_vertices_and_ports"]}
    def trace(ids):
        for u,v in zip(ids,ids[1:]):
            a.plot(*np.array(arcs[u,v]).T, color=BLUE, solid_capstyle="round",lw=2,zorder=4)
    if "in_port" in r:
        trace(r["physical_prefix"])
        trace(r["physical_suffix"])
        code = "Origin" if r["site"] == 1164 else "Destination"
        anchor = r["physical_prefix"][0] if code == "Origin" else r["physical_suffix"][-1]
        a.annotate(code,xy=points[anchor],xytext=(24,18 if code=="Origin" else -18),
                   ha="center",color=BLUE,fontsize=8.4,zorder=8,
                   arrowprops=dict(arrowstyle="-",color=BLUE,lw=.7))
        p,q = [np.array(points[r[k]]) for k in ("in_port","out_port")]
        a.annotate("",xy=q,xytext=p,arrowprops=dict(arrowstyle="-|>",color=ORANGE,
                  lw=1.55,ls=(0,(2,1.6)),mutation_scale=11,shrinkA=1,shrinkB=2),zorder=6)
        a.scatter(*np.array([p,q]).T,marker="o",s=24,c="white",edgecolors=ORANGE,lw=1.2,zorder=7)
        a.add_patch(Circle((0,0),20,edgecolor=TEAL,fc="none",linestyle=":",lw=.95,zorder=3))
    else:
        members = np.asarray([points[v] for v in r["member_nodes"]])
        hull = members[ConvexHull(members).vertices]
        a.add_patch(Polygon(hull, fc="#F6DABF", ec=ORANGE, alpha=.82, lw=.8,zorder=2))
        trace(r["physical_walk"])
        a.scatter(*np.asarray([points[v] for v in r["absorbed_selected_ports"]]).T,
                  s=18,marker="s",facecolor="white",ec=ORANGE,lw=1,zorder=3.5)
        # The selected port is on another branch only 0.266 m from the turn.
        x0,y0 = points[1261]
        a.add_patch(Circle((x0,y0),3.15,ec=INK,fc="none",lw=.8,zorder=8))
        a.plot([x0+1.9,17],[y0-2.5,-12],color=INK,lw=.65,zorder=7)
        zoom=a.inset_axes([.567,.016,.428,.414],zorder=9)
        zoom.set(xlim=(x0-.59,x0+.83),ylim=(y0-.46,y0+.36),aspect="equal",xticks=[],yticks=[])
        for sp in zoom.spines.values():
            sp.set_visible(True)
            sp.set_linewidth(.65)
        assert 3481 in r["absorbed_selected_ports"] and set(r["physical_walk"]).isdisjoint(r["absorbed_selected_ports"])
        assert [3490,1261,14825] in [r["physical_walk"][i:i+3] for i in range(len(r["physical_walk"])-2)]
        for u,v in [(3481,1261),(1261,3472),(3490,1261),(1261,14825)]:
            zoom.plot(*np.array(arcs[u,v]).T,lw=1.8,c=BLUE if 3490 in (u,v) or v==14825 else "#BBC6D0")
        zoom.scatter(x0,y0,s=15,fc=BLUE,zorder=4)
        zoom.scatter(*points[3481],s=19,marker="s",fc="white",ec=ORANGE,lw=1,zorder=4)
        zoom.text(x0-.54,y0+.11,"1261",color=BLUE,fontsize=8.2)
        zoom.text(x0+.055,y0-.33,"3481",color=ORANGE,fontsize=8.2)
    a.plot([x-42,x-32],[y-23,y-23],color=INK,lw=1.3,zorder=10)
    a.text(x-37,y-21.5,"10 m",ha="center",va="bottom",fontsize=8.25,
           bbox=dict(facecolor="white",ec="none",pad=.5),zorder=9)


panel([.54,.604,.45,.35],"divided_arterial_witness",(0,0))
panel([.007,.147,.45,.35],"same_OD_hub_control",(0,0))
panel([.54,.147,.45,.35],"cluster_absorption_witness",(1,-4))
for x,y,s in [(.007,.592,"Illustrative installation"),(.54,.592,"Ports 9.87 m apart at site 1164"),
              (.007,.131,"Site 2018 links two physical paths"),(.54,.131,"Site 136 is assigned to cluster 3")]:
    f.text(x,y,s,va="top",fontsize=8.45,color=GREY)
for x,c,s,marker,ls in [(.012,BLUE,"Physical route",None,"-"),(.272,ORANGE,"Hub transfer","o","--"),
                        (.516,TEAL,"Footprint",None,":"),(.718,ORANGE,"Absorbed port","s","")]:
    f.add_artist(plt.Line2D([x,x+.041],[.043,.043],transform=f.transFigure,ls=ls,lw=1.4,c=c,
                            marker=marker,markevery=[0],ms=4,mfc="white"))
    f.text(x+.052,.043,s,va="center",fontsize=8.25)
finish(f,"fig01_amsterdam_gantry")
