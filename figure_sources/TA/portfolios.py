"""Physical-plan premiums and differences between the two coverage objectives."""
from plates import *
from series import *
def premium():
    emp,cl=portfolios()
    d=Board(144);d.head(0,9,'(a) Premium on hub plans')
    d.head(198,9,r'(b) Premium above physical optimum (\%)')
    style=[('white','roadgrey'),('olive','olive'),('pale','olive'),('navy','navy')]
    for k,(name,(c,line))in enumerate(zip(['No premium','Eliminated','Reduced','Unchanged'],style)):
        x=[21,69,112.5,158][k];y=21
        d.box(x-10,y-3.35,x-3,y+3.35,c,line,.62)
        d.label(x,34.5,name,'center','s')
        d.label(x+2,y,str(len(cl[k])),'west','b')
    d.label(182,9,'90 plans','base east','s','lead')
    for i,city in enumerate(cities):
        y=54+i*17.4
        d.label(0,y,city,'west')
        x=52.5
        for k,(c,line)in enumerate(style):
            z=sum(v[0]==k for v in emp[city])
            w=z*7
            d.box(x,y-6,x+w,y+6,c,line,.55)
            d.label(x+w/2,y,str(z),'center','s','white'if k in (1,3)else'ink')
            x+=w
        assert x==178.5
    d.label(52.5,138,'18 plans per city','west','s','lead')
    d.label(198,25,'51 initial premiums','west','s')
    for x,c,t in [(287,'olive','Saved'),(344,'navy','Remaining')]:
        d.box(x,21.5,x+7,28.5,c);d.label(x+12,25,t,'west','s')
    with d.axes('premium_over_optimum',214,38,191,91,(0,55.5),(0,80))as a:
        a.frame([],[0,20,40,60,80],grid='y',sides='lb',ticks=1.86,sep=1.85)
        x=.8
        for i,(k,label)in enumerate(zip([1,2,3],['Eliminated','Reduced','Unchanged'])):
            start=x
            for _,initial,rest in sorted(cl[k]):
                if rest>0:a.box(x,0,x+.87,rest,'navy')
                if rest<initial:a.box(x,rest,x+.87,initial,'olive')
                x+=1
            a.rule(start,-3,x-.13,-3,'navy',.52)
            a.label((start+x-.13)/2,-3,label,'north','s',dy=3.2)
            x+=1.55
    return d
def budget():
    rows=list(matched())
    diff=sorted([y-x for x,y,_,_ in rows]);zero=sum(t==0 for t in diff)
    assert len(diff)==80 and zero==30==sum(x==y==0 for x,y,_,_ in rows)
    assert sum(v>0 for v in diff)==29 and sum(v<0 for v in diff)==21
    assert sum(0<v<.3 for v in diff)==4
    d=Board(158)
    d.head(0,9,'(a) All 80 matched budgets')
    d.head(218,9,'(b) Nominal half budgets')
    d.label(0,22,'Gravity loss minus equal-weight loss (pp)','west','s')
    d.label(218,22,r'Inputs above threshold (\%)','west','s')
    # Position along x always retains the unrounded difference, even near zero.
    for x,t,m in [(3,'Equal higher (21)','o'),(110,'Gravity higher (29)','d')]:
        c='navy' if m=='o' else 'olive'
        d.mark(x,38,2.39,c,m,'white' if m=='o'else c,.85)
        d.label(x+7,38,t,'west','bs','ink')
    with d.axes('loss_difference',3,46,197,64,(-12,12),(0,64))as a:
        a.frame([-10,-5,0,5,10],[],sides='b',ticks=2,sep=2.5)
        a.rule(0,0,0,59,'roadgrey',.52,dash)
        used=[];near=[]
        for v in sorted((v for v in diff if v),key=abs):
            x=a.X(v);h=5
            if 0<v<.3:
                h=37.35+len(near)*6.47;near.append(110-h)
            while any(math.hypot(x-u,h-b)<6.43 for u,b in used):h+=6.47
            used.append((x,h))
            assert h<=60
            a.mark(v,h,2.35 if v<0 else 2.68,'navy'if v<0 else'olive','o'if v<0 else'd','white'if v<0 else 'olive',.7,ex='preaction={draw=white,line width=1.58bp}')
    d.label(119,63,'4 below 0.3 pp','west','s','ink')
    d.line([(108,near[0]+2.5),(111,near[0]+2.5),(111,near[-1]-2.5),(108,near[-1]-2.5)],'olive',.72)
    d.rule(111,63,115,63,'olive',.72)
    d.label(363,43,'At zero threshold','center','s','lead')
    d.rule(4,132,198,132,'rulegrey',.45)
    d.label(3,145,'Zero under both weights','west','s')
    d.label(196,145,'30 / 80','east','b')
    with d.axes('max_exceeds',237,35,165,91,(-.7,35),(0,100))as a:
        a.frame([0,5,10,15,20,25,30,35],[0,25,50,75,100],ticks=1.85,sep=2.4)
        for i,(same,c,ex,sh)in enumerate([(False,'navy','','o'),(True,'olive',dash,'s')]):
            subset=[max(r,s) for r,s,k,b in rows if k==.5 and b==same]
            total=len(subset)
            def rate(t):return sum(v>t for v in subset)*100/total
            n=sum(v>0 for v in subset);assert (n,total)==[(29,33),(7,27)][i]
            line=[(0,rate(0))]
            for z in sorted(set(subset)-{0}):
                line.extend([(z,line[-1][1]),(z,rate(z))])
            line.append((35,0));assert line[-2][1]==0 and max(subset)<35
            a.line(line,c,1.17,ex)
            a.mark(0,rate(0),2.2,c,sh,'white',.86)
            h=[78,63][i]
            a.rule(14,h,18,h,c,1,ex)
            a.mark(16,h,2,c,sh,'white',.78)
            a.label(18.7,h,('$z_Q=z_P$' if i else '$z_Q>z_P$')+r'\quad %d/%d'%(n,total),'west','b','ink',ex='fill=white,inner sep=1.2bp')
    d.label(318,151,r'Larger loss, threshold (\%)','center','s')
    return d
