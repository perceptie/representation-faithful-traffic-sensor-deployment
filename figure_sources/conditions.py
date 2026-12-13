"""Length limits, reading outcomes and computational certificates (Figures 9–11)."""
from fractions import Fraction
from matplotlib.ticker import NullLocator
from style import (BLUE,RED,TEAL,INK,GREY,GRID,PALE,CITIES,Line2D,Rectangle,LinearSegmentedColormap,
                   dataset,sheet,axes,head,note,grid,clean,legend,dot,np,save)


def ratios():
    rows=dataset("detour_matrix")["rows"]
    d={(r["city"],r["workload"],r["theta"],r["representation"]):r["solve"]["optimal"]
       for r in rows if r["representation"] in ("P","Q") and r["solve"]["status"]=="optimal"}
    assert len(d)==100
    f=sheet(158)
    caps=["1.15","1.30","1.50","2.00","inf"]
    # Discrete cap settings. The uncapped observation is separate.
    x=[0,1,2,3,4]
    for i,city in enumerate(CITIES):
        a=axes(f,33+75.2*i,39,70,84)
        a.set(xlim=(-.44,4.4),ylim=(.948,1.84),yticks=[1,1.2,1.4,1.6,1.8])
        a.set_xticks(x,["15","30","50","100","∞"])
        a.tick_params(axis="x",length=0,pad=3,labelsize=8.2)
        a.set_title(city,size=8.9,pad=5,weight="bold")
        a.axvspan(3.61,4.4,color=PALE,lw=0,zorder=-1)
        a.spines["bottom"].set_visible(False)
        if not i:
            a.set_ylabel("Hub / physical cost")
        else:
            a.spines["left"].set_visible(False)
            a.set_yticklabels([])
            a.tick_params(axis="y",length=0)
        grid(a)
        for w,col,m,ls in [("Esc-Hetero",BLUE,"o","-"),("Prox-Hetero",RED,"s","--")]:
            y=[d[city,w,t,"Q"]/d[city,w,t,"P"] for t in caps]
            assert min(y)>=1 and max(y)<=1.8
            a.plot(x[:4],y[:4],color=col,ls=ls,lw=1.22)
            a.scatter(x,y,marker=m,s=16,fc=col if m=="o" else "white",ec=col,lw=.98,zorder=4)
    legend(f,211,9,[dot(BLUE,"o",True,3.7,"-"),dot(RED,"s",False,4,"--")],["Esc","Prox"])
    note(f,219,149,"Allowance above shortest distance (%)",ha="center")
    save(f,"fig09_limits")


def readings():
    f=sheet(277)
    head(f,2,8,"a   Worst route miss probability (%)")
    head(f,340,8,"Violations")
    a=axes(f,92,20,234,78)
    a.set(ylim=(5.55,-.55),xlim=(0,37.3),xticks=range(0,36,5))
    a.axvline(5,c=GREY,lw=.9,ls=(0,(2.8,2)))
    grid(a,"x")
    a.spines["left"].set_visible(False)
    a.tick_params(axis="y",length=0)
    d=[r for r in dataset("reliability_matrix")["rows"] if r["radius"]==20 and r["target"]=="p95"
       and r["P_port"]["status"]=="optimal"]
    assert len(d)==6
    a.set_yticks(range(6),[r["city"]+"  "+r["regime"] for r in d])
    for i,r in enumerate(d):
        rep=r["P_port"]["replay"]
        u,v=[float(Fraction(rep["worst_escape"][k]))*100 for k in ("port","site")]
        assert u<=5 and u<=v and r["queries"]==25
        a.plot([u,v],[i,i],color=GREY,lw=.9)
        a.scatter(v,i,s=30,fc="white",ec=RED,lw=1.15,marker="D",zorder=3)
        a.scatter(u,i,s=12,fc=BLUE,lw=0,zorder=4)
        a.text(42.9,i,str(rep["site_leaks"])+"/25",va="center",ha="center",c=INK)
    legend(f,204,125,[dot(BLUE,"o",True,3.35),dot(RED,"D",False,4.1),Line2D([],[],ls="--",lw=.9,c=GREY)],
           ["Independent readings","Shared site outcome","5% limit"])
    head(f,2,146,"b   Two distinct sites")
    head(f,242,146,"c   95% detection")
    rows=dataset("detour_reliability")["rows"]
    d={(r["city"],r["representation"],r["theta"]):r["audit"]["site_leaks"]
       for r in rows if r["solve"]["status"]=="optimal" and r["workload"]=="Esc-Unit"}
    assert len(d)==40
    scale=LinearSegmentedColormap.from_list("fail",[PALE,"#B7D6DC","#558DA4","#184775"])
    for j,key in enumerate(["k2","p95"]):
        b=axes(f,63+j*177,174,163,82)
        for i,c in enumerate(CITIES):
            for k,t in enumerate(["1.15","1.30","1.50","inf"]):
                z=d[c,key,t]
                assert 0<=z<=25
                x=k+.5+.175*(k==3)
                b.add_patch(Rectangle((x-.484,i+.038),.968,.924,fc=scale(z/25),lw=0))
                b.text(x,i+.5,str(z),ha="center",va="center",color="white" if z>=19 else INK,fontsize=8.55)
        b.set(xlim=(0,4.175),ylim=(5,0))
        b.set_yticks(np.arange(5)+.5,CITIES if j==0 else [""]*5)
        b.xaxis.tick_top()
        b.set_xticks([.5,1.5,2.5,3.675],["+15%","+30%","+50%","No cap"])
        clean(b)
    note(f,225,268,"OD pairs below target out of 25",ha="center")
    save(f,"fig10_readings")


def engine():
    f=sheet(205)
    head(f,2,8,"a   Time to optimality")
    head(f,208,8,"b   Bounds at the time limit")
    a=axes(f,32,44,154,126)
    rows=dataset("ablation_v4_30")["rows"]
    assert len(rows)==30
    a.set_xscale("log")
    handles=[]
    for key,col,ls in (("V0",GREY,":"),("V4",BLUE,"--"),("V5",RED,"-")):
        times=sorted(r["runs"][key]["wall_s"] for r in rows if r["runs"][key]["certified"])
        assert .5<min(times) and max(times)<=180
        line,=a.step([.5,*times,180],[0,*range(1,len(times)+1),len(times)],
                     where="post",color=col,ls=ls,lw=1.35)
        handles.append(line)
    a.set(xlim=(.5,180),ylim=(0,31),yticks=range(0,31,5),
          xlabel="Elapsed time (s, log scale)",ylabel="Certified cases")
    a.set_xticks([1,3,10,30,60,180],["1","3","10","30","60","180"])
    a.xaxis.set_minor_locator(NullLocator())
    grid(a)
    legend(f,102,27,handles,["V0","V4","V5"],columnspacing=1.1)
    b=axes(f,267,44,134,126)
    labels=[]
    for r in dataset("scaling_v4_33")["rows"]:
        g=r["spec"]
        runs=[r["runs"][k] for k in ("V4","V5")]
        if any(w["certified"] for w in runs):
            continue
        if g["city"]=="Grid":
            label="Grid "+("ports "+str(g["avg_ports"]) if g["regime"]=="Prox" else "side "+str(g["grid_n"]))
        else:
            label=g["city"][:3]+"  "+str(g["queries"])
        i=len(labels)
        labels.append(label)  # Each case receives one row.
        for j,w in enumerate(runs):
            col=(BLUE,RED)[j]
            assert 0<=w["bound"]<w["objective"]<=165
            b.plot([w["bound"],w["objective"]],[i-.15+j*.30]*2,c=col,marker="|",
                   ms=3.7,mew=.85,lw=1.04,ls="--" if not j else "-")
    assert len(labels)==len(set(labels))==8
    b.set(xlim=(0,165),xticks=[0,50,100,150],ylim=(7.5,-.5),xlabel="Lower and upper costs")
    b.set_yticks(range(8),labels)
    b.spines["left"].set_visible(False)
    b.tick_params(axis="y",length=0)
    grid(b,"x")
    legend(f,325,27,[dot(BLUE,"|",True,4.2,"--"),dot(RED,"|",True,4.2,"-")],["V4","V5"])
    save(f,"fig11_computation")


if __name__=="__main__":
    ratios()
    readings()
    engine()
