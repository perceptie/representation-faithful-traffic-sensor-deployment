"""Structural reductions, prices, fixed budgets and tied portfolios (Figures 5–8)."""
from collections import Counter
import sys
from matplotlib.patches import Patch
from style import (ROOT, BLUE, RED, TEAL, INK, GREY, GRID, PALE, CITIES, Line2D,
                   dataset,sheet,axes,head,note,grid,legend,dot,np,save)

sys.path.insert(0,str(ROOT/"verification"))
from matched_replays import comparisons
from check_spatial_bound import certificate, for_display


def reductions():
    f=sheet(166)
    rows=dataset('pscc_five_cities')["rows"]
    d={(r["city"],r["radius"]):r for r in rows}
    radii=[15,20,30,50]
    assert len(rows)==len(d)==20
    for i,city in enumerate(CITIES):
        a=axes(f,34+74.9*i,37,68.6,95)
        a.set(xlim=(-.63,3.63),ylim=(0,13.15),yticks=[0,3,6,9,12])
        a.set_xticks(range(4),radii)
        a.tick_params(axis='x',length=0)
        a.set_title(city,size=8.9,pad=4,weight='bold')
        if not i:
            a.set_ylabel("Ports removed (%)")
        else:
            a.set_yticklabels([])
            a.spines["left"].set_visible(False)
            a.tick_params(axis="y",length=0)
        grid(a)
        for j,r in enumerate(radii):
            z=d[city,r]
            whole,total,n=z["global_r3_ports_removed"],z["global_pscc_ports_removed"],z["ports"]
            assert whole<=total<=n
            u,v=100*whole/n,100*total/n
            a.bar(j,u,width=.77,color=BLUE)
            if v>u:
                a.bar(j,v-u,bottom=u,width=.77,color="#7CC7B8",ec=TEAL,lw=.38)
            a.text(j,v+.34,str(total),size=8.2,ha="center",va="bottom")
    note(f,216,158,"Footprint radius (m)",ha="center")
    legend(f,214,9,[Patch(fc=BLUE),Patch(fc="#7CC7B8",ec=TEAL,lw=.38)],["Whole sites","Additional ports"])
    save(f,"fig05_reductions")


def premiums():
    rows=dataset("exp1_mincost")["rows"]
    f=sheet(159)
    a=axes(f,36,25,368,111)
    a.set(xlim=(-1.4,98.5),ylim=(-3,81),yticks=range(0,81,20),ylabel="Excess cost (%)")
    a.set_xticks(20*np.arange(5)+8.5,CITIES)
    a.tick_params(axis="x",length=0,pad=6)
    a.spines["bottom"].set_visible(False)
    grid(a)
    for i,city in enumerate(CITIES):
        pairs=[]
        for r in rows:
            if r["spec"]["city"]!=city:
                continue
            assert r["jointly_certified"]
            p,q=(r["runs"][k]["objective"] for k in ("PACE-Opt","Hub-Opt"))
            v=r["recourse"]["v_P"]
            assert p<=v<=q
            pairs.append((100*(q-p)/p,100*(v-p)/p))
        assert len(pairs)==18
        x=20*i+np.arange(18)
        u,v=np.array(sorted(pairs)).T
        if i:
            a.axvline(x[0]-1.5,c=GRID,lw=.7)
        a.vlines(x,v,u,color=GREY,lw=.98)
        a.scatter(x,u,s=12,facecolor="white",edgecolor=BLUE,lw=.87,zorder=3)
        a.scatter(x,v,s=5.5,c=RED,marker='o',lw=0,zorder=4)
    legend(f,216,10,[dot(BLUE,'o',False,4.7),dot(RED,'o',True,2.6)],
           ["Hub optimum","After optimal deletion"])
    save(f,"fig06_costs")


def budgets(rows):
    f=sheet(197)
    head(f,2,8,"a   Matched budget cases")
    head(f,210,8,"b   Nominal 50% budget")
    a=axes(f,36,27,135,135)
    a.set(xlim=(-5,92),ylim=(-5,92),xticks=[0,30,60,90],yticks=[0,30,60,90],
          xlabel="Equal-weight loss (%)",ylabel="Gravity-weight loss (%)",aspect="equal")
    def loss(r,w):
        return 100*r[w]["loss"]/r[w]["optimum"]
    pairs=Counter((loss(r,"equal"),loss(r,"gravity")) for r in rows)
    assert sum(pairs.values())==80
    grid(a,"both")
    a.plot([0,90],[0,90],lw=.75,c=GREY,ls="--")
    greater=sum(v for (x,y),v in pairs.items() if y>x)
    less=sum(v for (x,y),v in pairs.items() if y<x)
    assert greater+less+pairs[(0,0)]==80
    print("Loss larger with gravity weights, larger with equal weights, both zero:",
          greater,less,pairs[(0,0)])
    assert sum(n for (x,y),n in pairs.items() if x==0 and 0<y<.3)==4
    for k,(name,c,total) in enumerate([("Gravity higher",RED,greater),("Equal higher",BLUE,less),
                                      ("Both zero",GREY,pairs[(0,0)])]):
        a.scatter([37],[23-7*k],marker="D" if k==0 else "o",s=[11,14,30][k],
                  fc=RED if k==0 else "white",ec="white" if k==0 else c,
                  lw=.3 if k==0 else .8,zorder=5)
        a.text(79,23-7*k,name,ha="right",va="center",color=c,size=8.25)
        a.text(90,23-7*k,str(total),ha="right",va="center",color=c,size=8.25,weight="bold")
    # Magnify the dense origin without moving any observation.
    z=a.inset_axes([.131,.615,.334,.334],zorder=8)
    z.set(xlim=(-1.5,12),ylim=(-1.5,12),xticks=[0,12],yticks=[0,12])
    for sp in z.spines.values():
        sp.set_visible(True)
    z.tick_params(labelsize=8.2,pad=1.5)
    z.plot([0,12],[0,12],lw=.7,c=GREY,ls="--")
    for (x,y),n in pairs.items():
        for ax in (a,z):
            if ax==z and max(x,y)>12:
                continue
            if x==y==0:
                ax.scatter(x,y,s=30,fc="none",ec=GREY,lw=.75,zorder=3)
            else:
                ax.scatter(x,y,marker="o" if y<x else "D",s=11 if y>x else 14,
                           fc=RED if y>x else "white",ec="white" if y>x else BLUE,
                           lw=.3 if y>x else .8,zorder=4)
    b=axes(f,227,46,176,116)
    b.set(xlim=(-1,62.6),ylim=(-2,37),yticks=[0,10,20,30],ylabel="Loss (%)")
    b.set_xticks([13,44.5],["Equal cost","Hub cost higher"])
    b.tick_params(axis="x",length=0,pad=6)
    b.spines["bottom"].set_visible(False)
    grid(b)
    b.axvline(27.5,c=GRID,lw=.8)
    for same,start in ((True,0),(False,29)):
        items=[r for r in rows if r["fraction"]==.5 and (r["physical"]==r["hub"])==same]
        xy=sorted(((loss(r,"equal"),loss(r,"gravity")) for r in items),key=lambda k:(max(k),min(k)))
        u,v=np.array(xy).T
        assert max(max(u),max(v))<=35
        x=start+np.arange(len(xy))
        b.vlines(x,np.minimum(u,v),np.maximum(u,v),color=GREY,lw=.72)
        b.scatter(x,u,marker='o',s=8,fc="white",ec=BLUE,lw=.8,zorder=3)
        b.scatter(x,v,marker='D',s=4.6,fc=RED,ec="none",zorder=4)
        b.text(x.mean(),33.9,f"{sum(max(w)>0 for w in xy)}/{len(xy)}",ha="center",size=8.6)
    legend(f,311,26,[dot(BLUE,'o',False,4.1),dot(RED,"D",True,3.2)],["Equal weights","Gravity weights"])
    note(f,316,188,"Full-coverage comparison",ha="center")
    save(f,"fig07_budgets")


def spatial(rows):
    f=sheet(216)
    head(f,2,8,"a   Before repair")
    head(f,206,8,"b   Changes between tied solutions")
    a=axes(f,34,49,142,131)
    a.set(xlim=(.22,2.38),ylim=(-6.7,27.3),yticks=range(0,26,5),xticks=[.5,1,1.5,2],
          xlabel="Initial cost / physical optimum",ylabel="Missed OD pairs")
    grid(a)
    a.axvline(1,ls="--",c=GREY,lw=.8)
    records=dataset("spatial_matrix")["rows"]
    proof=certificate()
    assert len(records)==100
    points={}
    for item in records:
        value,loss,final=for_display(item,proof)
        points.setdefault(item["kind"],[]).append((value/item["baseline"]["zP"],loss))
    a.axhspan(-6.6,-1.9,lw=0,color=PALE,zorder=-1)
    a.text(.27,-4.25,"Drop (40)",color=GREY,ha="left",va="center",size=8.2)
    assert len(points["edge"])==40 and all(y==0 for x,y in points["edge"])
    for x,k in Counter(v for v,y in points["edge"]).items():
        a.vlines(x,-5.6,-2.9,color=GREY,lw=.76)
    # Nest the one common nearest/both point, retaining its exact coordinates.
    for op,m,c,name,size in [("both","s",TEAL,"Both",28),("absorb","o",RED,"Absorb",19),
                            ("nearest","^",BLUE,"Nearest",15)]:
        xy=sorted(set(points[op]))
        assert all(.22<x<2.38 and 0<=y<=25 for x,y in xy)
        a.scatter(*zip(*xy),s=size,marker=m,facecolor="none" if op=="both" else c,
                  linewidths=.83 if op=="both" else .36,edgecolors=c if op=="both" else "white",
                  zorder=4,label=name)
    legend(f,105,26,[dot(RED,"o",True,3.85),dot(BLUE,"^",True,4.35),dot(TEAL,"s",False,4.3)],
           ["Absorb","Nearest","Both"],columnspacing=.6,handletextpad=.25)
    seq=[r for r in rows if r["final"][0]!=r["final"][1]]
    assert len(seq)==9 and len(rows)==30
    labels=[r["city"][:3]+"  "+r["workload"][0]+"  "+{"absorb":"A","snap":"N"}[r["operator"]] for r in seq]
    y=np.arange(len(seq))
    for i,(key,x,ticks,title) in enumerate([("misses",246,[-15,0,5],"OD misses"),
                                           ("final",337,[-5,0,3],"Final cost")]):
        b=axes(f,x,50,66,130)
        b.spines["left"].set_visible(False)
        b.tick_params(axis="y",length=0,pad=5)
        b.set(ylim=(8.5,-.5),xlim=(ticks[0]-.9,ticks[-1]+.86),xticks=ticks)
        b.set_yticks(y,labels if not i else [""]*9)
        b.set_title(title,size=8.7,pad=7)
        for j in range(0,9,2):
            b.axhspan(j-.5,j+.5,color=PALE,lw=0)
        b.axvline(0,c=GREY,lw=.7)
        for j,r in enumerate(seq):
            u,v=r[key]
            col=RED if v>u else BLUE if v<u else GREY
            b.plot([0,v-u],[j,j],lw=1.25,c=col)
            b.scatter(v-u,j,c=col if v!=u else "white",ec=col,lw=.9,s=12,zorder=4)
    note(f,319,204,"Detour study (∞) minus spatial study",ha="center")
    save(f,"fig08_repairs")


if __name__=="__main__":
    d=comparisons()
    reductions()
    premiums()
    budgets(d["budgets"])
    spatial(d["ties"])
