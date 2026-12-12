"""Rebuild figures 4-9 from the released, read-only solver records."""
from collections import Counter
from fractions import Fraction
from style import *


def premiums():
    f=canvas(64)
    a=f.add_axes([.105,.198,.883,.598])
    data=rows("exp1_mincost")
    for i,c in enumerate(CITIES):
        pairs=[]
        for r in data:
            if r["spec"]["city"]!=c:
                continue
            p=r["runs"]["PACE-Opt"]["objective"]
            q=r["runs"]["Hub-Opt"]["objective"]
            v=r["recourse"]["v_P"]
            pairs.append((100*(q-p)/p,100*(v-p)/p))
        assert len(pairs)==18
        top,base=np.array(sorted(pairs)).T
        x=20*i+np.arange(18)
        a.bar(x,base,width=.88,color=ORANGE,label="Requires other sites" if not i else None)
        a.bar(x,top-base,bottom=base,width=.88,color="#9FD6CC",edgecolor=TEAL,lw=.31,label="Saved by deletion" if not i else None)
        a.scatter(x[top==0],top[top==0],s=6,color=GREY,clip_on=False,zorder=5,
                  label="No premium" if not i else None)
        if i:
            a.axvline(20*i-1.5,c=FAINT,lw=.8)
        if c=="Amsterdam":
            a.annotate("28 extra units\n17 remain",xy=(x[-1],top[-1]),xytext=(x[-1]-6,64),
                       ha="right",va="center",arrowprops=dict(arrowstyle="-",color=GREY,lw=.75))
    a.set_xticks(np.arange(5)*20+8.5,CITIES)
    a.tick_params(axis="x",length=0,pad=7)
    a.set(xlim=(-1.5,98.5),ylim=(0,81),yticks=range(0,81,20),ylabel="Premium over physical cost (%)")
    grid(a)
    f.legend(loc="upper center",ncol=3,bbox_to_anchor=(.54,.996))
    finish(f,"fig04_premiums")


def budget():
    f=canvas(78)
    head(f,.004,.985,"a   Loss under each weighting")
    head(f,.53,.985,"b   Change in loss")
    eq={r["case_id"]:r for r in rows("exp2_maxcov_equal")}
    gr={r["case_id"]:r for r in rows("exp2_maxcov_gravity")}
    assert eq.keys()==gr.keys() and len(gr)==80
    for k in eq:
        for col in ("od_sha256","costs_sha256","budget"):
            assert eq[k][col]==gr[k][col]
    x,y=np.array([(eq[k]["coverage_loss_pct"],gr[k]["coverage_loss_pct"]) for k in eq]).T
    a=f.add_axes([.111,.188,.36,.68])
    a.set_aspect("equal")
    a.plot([0,90],[0,90],ls="--",lw=.8,color=GREY)
    detail=a.inset_axes([.11,.598,.325,.325],zorder=5)
    detail.set(xlim=(-2,15),ylim=(-2,15),xticks=[0,15],yticks=[0,15])
    detail.tick_params(labelsize=8.2,pad=1)
    for side in detail.spines.values():
        side.set_visible(True)
    detail.plot([0,15],[0,15],ls="--",lw=.65,color=GREY)
    for (u,v),n in Counter(zip(x,y)).items():
        for ax in (a,detail):
            if u==v==0:
                ax.scatter(u,v,s=36,fc="white",ec=INK,lw=.9,zorder=3)
            else:
                ax.scatter(u,v,s=11+n*3,fc=BLUE if u>=v else ORANGE,ec="white",lw=.45,alpha=.84,zorder=3)
    a.text(88,6,f"{sum((x==0)&(y==0))} at zero",ha="right",color=GREY,fontsize=8.25)
    a.set(xlim=(-7,92),ylim=(-7,92),xticks=[0,30,60,90],yticks=[0,30,60,90],
          xlabel="Equal weights (%)",ylabel="Gravity weights (%)")
    grid(a,"both")
    b=f.add_axes([.628,.198,.359,.664])
    diff=np.sort(y-x)
    b.bar(range(len(x)),diff,width=.94,color=[ORANGE if k>0 else BLUE for k in diff])
    b.axhline(0,lw=.75,c=GREY)
    b.set(ylabel="Gravity minus equal (pp)",xlabel="Matched inputs, sorted",
          xlim=(-1,80),xticks=[0,39,79],xticklabels=[1,40,80],ylim=(-13,13),yticks=[-10,-5,0,5,10])
    for i,(k,c,t) in enumerate([((diff<0).sum(),BLUE,7),((diff==0).sum(),GREY,1.4),((diff>0).sum(),ORANGE,-7)]):
        b.text([13,36,64][i],t,str(k)+" inputs",ha="center",color=c,fontsize=8.2)
    grid(b)
    finish(f,"fig05_budget")


def spatial():
    f=canvas(84)
    d=rows("spatial_matrix")
    head(f,.004,.99,"a   Cost and coverage before repair")
    head(f,.586,.99,"b   Tied quotes, new sites")
    a=f.add_axes([.093,.186,.414,.60])
    grid(a)
    a.axvline(1,lw=.85,ls="--",c=GREY)
    for op,m,c,name in [("cluster-absorb","o",ORANGE,"Absorb"),("edge-drop","|",GREY,"Drop"),
                        ("snap-nearest","^",BLUE,"Nearest"),("snap-both","s",TEAL,"Both")]:
        pts=Counter((r["model_optimum"]/r["baseline"]["zP"],r["physical_leaks"]) for r in d
                    if r["representation"]==op and r["selected_plan_optimality_certified"])
        a.scatter(*zip(*pts),s=[15+7*k for k in pts.values()],marker=m,c=c,lw=1 if m=="|" else .45,
                  edgecolors=None if m=="|" else "white",alpha=.83,label=name,zorder=4)
    a.set(xlabel="Quoted cost / physical optimum",ylabel="Missed OD pairs",xlim=(.25,2.32),
          ylim=(-1.3,26.3),xticks=[.5,1,1.5,2],yticks=[0,5,10,15,20,25])
    a.text(2.28,23.2,"Absorb 21/40",ha="right",color=ORANGE,fontsize=8.25,weight="bold")
    a.annotate("3 absorb, 5 drop",xy=(1,0),xytext=(2.29,2.85),ha="right",
               arrowprops=dict(arrowstyle="-",lw=.62,shrinkB=3,color=GREY),color=GREY,fontsize=8.2)
    a.legend(ncol=2,loc="lower left",bbox_to_anchor=(-.105,.985),borderaxespad=0)
    dm=rows("detour_matrix")
    other={(r["city"],r["workload"].split("-")[0],r["representation"]):r for r in dm if r["theta"]=="inf"}
    changes=[]
    for r in d:
        if (r["R"]==20 and r["kind"] in ("absorb","edge")) or r["representation"]=="snap-nearest":
            key=(r["city"],r["regime"],{"edge-drop":"edge","cluster-absorb":"absorb","snap-nearest":"snap"}[r["representation"]])
            rr=other[key]
            assert r["model_optimum"]==rr["solve"]["optimal"]
            if r["net_cost"]!=rr["net_cost"]:
                changes.append((r["net_cost"],rr["net_cost"],key))
    assert len(changes)==9
    b=f.add_axes([.688,.186,.299,.60])
    labels=[]
    for i,(u,v,k) in enumerate(sorted(changes,key=lambda e:e[1]-e[0])):
        labels.append(k[0][:3]+" "+k[1][0]+("A" if k[2]=="absorb" else "N"))
        b.plot([0,v-u],[i,i],color=GREY,lw=1.15,zorder=2)
        b.scatter(v-u,i,c=ORANGE if v>u else BLUE,s=18,zorder=3)
    b.axvline(0,color=INK,lw=.8)
    b.set(yticks=np.arange(len(labels)),yticklabels=labels,ylim=(-.65,len(labels)-.35),
          xlabel="Repaired cost, S4 minus S2", xticks=[-5,-3,0,3], xlim=(-5.5,3.5))
    b.tick_params(axis="y",length=0)
    b.spines["left"].set_visible(False)
    grid(b,"x")
    b.set_title("9 changed totals out of 30",fontsize=8.4,pad=8)
    finish(f,"fig06_spatial")


def caps():
    f=canvas(82)
    a=f.add_axes([.26,.035,.726,.835])
    d={(r["city"],r["workload"].split("-")[0],r["theta"],r["representation"]):r["solve"]["optimal"]
       for r in rows("detour_matrix")}
    ts=["1.15","1.30","1.50","2.00","inf"]
    keys=[(c,r) for c in CITIES for r in ["Esc","Prox"]]
    mat=[[d[c,r,t,"Q"]/d[c,r,t,"P"] for t in ts] for c,r in keys]
    matrix(a,mat,1,1.8,lambda x:f"{x:.2f}",True)
    a.set_yticks(np.arange(10)+.5,[c+"   "+r for c,r in keys])
    a.set_xticks([.5,1.5,2.5,3.5,4.66],["+15%","+30%","+50%","+100%","Uncapped"])
    for i in range(2,10,2):
        a.axhline(i,lw=1.8,color="white")
    head(f,.005,.99,"Hub cost / physical cost at each distance allowance")
    finish(f,"fig07_detour")

def reliability():
    f=canvas(107)
    head(f,.005,.986,"a   Worst miss probability at the same sites")
    head(f,.838,.986,"OD failures")
    a=f.add_axes([.287,.604,.533,.305])
    d=[r for r in rows("reliability_matrix") if r["radius"]==20 and r["target"]=="p95"
       and r["P_port"]["status"]=="optimal"]
    assert len(d)==6
    a.axvline(5,c=GREY,lw=.9,ls="--")
    labels=[]
    for i,r in enumerate(d):
        rep=r["P_port"]["replay"]
        labels.append(r["city"]+" "+r["regime"])
        u,v=[float(Fraction(rep["worst_escape"][k]))*100 for k in ("port","site")]
        a.plot([u,v],[i,i],c=GREY,lw=.9)
        a.scatter(v,i,s=34,c=ORANGE,marker="D",zorder=3,label="Shared outcome" if not i else None)
        a.scatter(u,i,s=19,fc=BLUE,ec="white",lw=.65,zorder=4,label="Independent readings" if not i else None)
        a.text(43,i,str(rep["site_leaks"])+"/25",va="center",ha="center",c=INK)
    a.spines["left"].set_visible(False)
    a.set(xlim=(0,36),xticks=[0,5,10,15,20,25,30,35],xticklabels=[str(i)+"%" for i in range(0,36,5)],
          ylim=(-.55,5.55),yticks=range(6),yticklabels=labels)
    a.tick_params(axis="y",length=0)
    a.legend(ncol=2,loc="upper center",bbox_to_anchor=(.49,-.13))
    grid(a,"x")
    head(f,.005,.449,"b   Two-site violations")
    head(f,.585,.449,"c   95% target violations")
    q={(r["city"],r["representation"],r["theta"]):r["audit"]["site_leaks"] for r in rows("detour_reliability")}
    for j,target in enumerate(("k2","p95")):
        b=f.add_axes([.155+j*.427,.019,.401,.315])
        mat=[[q[c,target,t] for t in ("1.15","1.30","1.50","inf")] for c in CITIES]
        matrix(b,mat,0,25,str,True)
        b.set_yticks(np.arange(5)+.5,CITIES if not j else [""]*5)
        b.set_xticks([.5,1.5,2.5,3.66],["+15%","+30%","+50%","Uncapped"])
    finish(f,"fig08_reliability")


def computation():
    f=canvas(76)
    head(f,.004,.991,"a   Time to certification")
    head(f,.532,.991,"b   Unresolved cost intervals")
    a=f.add_axes([.101,.205,.361,.594])
    d=rows("ablation_v4_30")
    for name,col,ls in [("V0",GREY,":"),("V4",BLUE,"--"),("V5",ORANGE,"-")]:
        times=sorted(r["runs"][name]["wall_s"] for r in d if r["runs"][name]["certified"])
        a.step([0]+times+[180],[0]+list(range(1,len(times)+1))+[len(times)],
               where="post",color=col,lw=1.3,ls=ls,label=name)
    a.set(xlim=(0,180),ylim=(0,31),xticks=[0,60,120,180],yticks=[0,10,20,30],
          xlabel="Elapsed time (s)",ylabel="Certified cases out of 30")
    grid(a)
    a.legend(ncol=3,loc="lower center",bbox_to_anchor=(.49,1.01),columnspacing=.78)
    b=f.add_axes([.689,.205,.29,.594])
    labels=[]
    for r in rows("scaling_v4_33"):
        g=r["spec"]
        x,y=r["runs"]["V4"],r["runs"]["V5"]
        if x["certified"] or y["certified"]:
            continue
        i=len(labels)
        if g["city"]=="Grid":
            labels.append("Grid "+("p="+str(g["avg_ports"]) if g["regime"]=="Prox" else "N="+str(g["grid_n"])))
        else:
            labels.append(g["city"][:3]+" "+str(g["queries"]))
        for j,w in enumerate((x,y)):
            c=(BLUE,ORANGE)[j]
            b.plot([w["bound"],w["objective"]],[i+.13-j*.26]*2,c=c,marker="|",ms=3.6,lw=1.35,
                   ls="--" if j==0 else "-",label=("V4","V5")[j] if not i else None)
    assert len(labels)==8
    b.set(yticks=range(8),yticklabels=labels,ylim=(-.55,7.55),xlabel="Objective bounds",
          xticks=[0,50,100,150],xlim=(0,165))
    b.spines["left"].set_visible(False)
    b.tick_params(axis="y",length=0)
    b.legend(ncol=2,loc="lower center",bbox_to_anchor=(.45,1.01))
    grid(b,"x")
    finish(f,"fig09_certificates")


if __name__=="__main__":
    for plot in (premiums,budget,spatial,caps,reliability,computation):
        plot()
