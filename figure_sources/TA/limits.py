"""Trip allowances, deployment-level reliability and bounded computation."""
from plates import *
from series import *
from math import log10 as lg
def detour():
    obs=costs()
    d=Board(159)
    d.head(0,9,'Hub / physical cost')
    d.label(110,6,r'Allowance above shortest distance (\%)','west','s')
    for i,t in enumerate(['Finite','Uncapped']):
        x=301+50*i
        d.mark(x,6,2.33,'navy','o' if not i else's','navy' if i else 'white',.91)
        d.label(x+7,6,t,'west','s')
    for k,name in enumerate(cities):
        x=34+75.5*k;w=70
        d.label(x+w/2,23,name,'center','b')
        for j,reg in enumerate(['Esc','Prox']):
            y=32+j*63;c='navy' if not j else 'olive'
            if k==0:d.label(4,y+26,reg,'center','b','ink','rotate=90')
            xt=[(q,s)for q,s in enumerate(['15','30','50','100',r'$\infty$'])]if j else []
            with d.axes(reg+name,x,y,w,49,(-.42,4.44),(1,1.90)) as a:
                a.frame(xt,[(z,str(z)if k==0 else '')for z in [1.,1.4,1.8]],sides='lb' if k==0 else 'b',ticks=1.63 if k==0 else 0,sep=2.25 if not k else 3.88)
                for i,(q,p)in enumerate(obs[name,reg]):
                    v=q/p
                    if v!=1:a.rule(i,1,i,v,c,1.95 if i<4 else .9,''if i<4 else dash,data=True)
                    a.mark(i,v,2.35,c,'o' if i<4 else's','white' if i<4 else c,.89)
                    if reg=='Prox' and name=='Rotterdam'and i<3:
                        if i==0:a.label(i,v,'47/28','south','s',dy=-4.3,ex='fill=white,inner sep=.52bp')
                        elif i==1:a.label(i,v,'60/34','west','s',dx=4,ex='fill=white,inner sep=.65bp')
                        else:a.label(i,v,'71/51','south','s',dx=0,dy=-5.0,ex='fill=white,inner sep=.52bp')
    return d
def safety():
    rows=[r for r in data('reliability_matrix')['rows'] if r['radius']==20]
    block={(r['city'],r['regime']):r for r in rows if r['target']=='p95'and r['P_port']['status']=='optimal'}
    assert set(block)=={(k,'Esc')for k in cities}|{('Amsterdam','Prox')}
    d=Board(231)
    d.head(0,9,'(a) S3')
    d.head(84,9,'Worst miss probability')
    d.head(266,9,'Failed pairs under sharing')
    for k,(t,x)in enumerate([('Independent',87),('Shared',157)]):
        c=['navy','olive'][k];d.mark(x,21,2.65 if k==0 else 1.95,c,['s','o'][k],'white'if k==0 else c,.82)
        d.label(x+6,21,t,'west','s')
    d.rule(201,21,214,21,'lead',.77,dash);d.label(218,21,r'5\% limit','west','s')
    d.label(266,21,'0','west','s','lead');d.label(369,21,'25','east','s','lead')
    rows3=[(cities[k],'Esc')for k in (0,3,2,4,1)]+[('Amsterdam','Prox')]
    with d.axes('S3',84,39,163,84,(0,36),(-.5,5.5))as a:
        a.frame([(n,str(n)if n!=35 else r'35\%')for n in range(0,36,5)],[],sides='',ticks=0,grid='x',top=True,sep=3.4)
        a.rule(5,-.5,5,5.5,'lead',.61,dash)
        for i,key in enumerate(rows3):
            r=block[key];s=r['P_port']['replay'];u,v=[float(Fr(s['worst_escape'][k])*100)for k in ('port','site')]
            n=s['site_leaks']
            assert u<=5 and u<=v and r['queries']==25 and (v<=5)==(n==0)
            y=5-i
            if u!=v:a.rule(u,y,v,y,'lead',.78,data=True)
            a.mark(u,y,2.68,'navy','s','white',.82)
            a.mark(v,y,1.66 if v==u else 2.05,'olive','o',None,.52)
            a.label(0,y,key[0],'west','',dx=-84)
            a.label(0,y,key[1],'east','s','lead',dx=-9)
    with d.axes('S3_failures',267,39,102,84,(0,25),(-.5,5.5))as a:
        for i,key in enumerate(rows3):
            n=block[key]['P_port']['replay']['site_leaks'];y=5-i
            a.box(0,y-.275,25,y+.275,'pale!45','roadgrey',.38,data=False)
            if n:a.box(0,y-.275,n,y+.275,'olive')
            for x in range(5,25,5):a.rule(x,y-.275,x,y+.275,'white' if x<n else 'rulegrey',.48)
            a.label(25,y,str(n)+' / 25','east','bs',dx=36)
    d.rule(0,128,406,128,'rulegrey',.56)
    d.head(0,141,'(b) S4, Esc')
    d.label(84,141,r'Shared: failures out of 25','base west')
    d.label(406,141,r'Allowance above shortest distance','base east','s','lead')
    keep=[r for r in data('detour_reliability')['rows'] if r['solve']['status']=='optimal'and r['workload']=='Esc-Unit']
    val={(r['city'],r['representation'],r['theta']):r['audit']['site_leaks'] for r in keep}
    assert len(val)==len(keep)==40
    s3={(r['city'],r['target']):r['P_port']['replay']for r in rows if r['regime']=='Esc'}
    for r in keep:
        assert r['queries']==25 and r['radius_m']==20
        if r['theta']=='inf':
            old=s3[r['city'],r['representation']]
            assert old['plan_sha256']!=r['plan_sha256']
            assert (old['site_leaks']!=r['audit']['site_leaks'])==(r['city']=='Winterswijk'and r['representation']=='k2')
    assert sum(val[n,'p95','1.15']for n in cities)==36
    for i,name in enumerate(cities):
        x=44+73.4*i
        d.label(x+34,154,name,'center','b')
        with d.axes('S4_'+name,x,171,68,38,(-.48,3.48),(-25,25))as a:
            a.box(2.54,-40,3.46,40,'pale!57',data=False)
            a.rule(-.48,0,3.48,0,'lead',.5)
            for j,theta in enumerate(['1.15','1.30','1.50','inf']):
                for label,sign,c in [('k2',1,'navy'),('p95',-1,'olive')]:
                    h=val[name,label,theta]
                    if h:
                        if sign>0:a.box(j-.28,0,j+.28,h,'pale','olive',.47)
                        else:a.box(j-.28,0,j+.28,-h,'olive')
                    a.label(j,sign*33,str(h),'center','s')
                a.label(j,-25,[r'15\%',r'30\%',r'50\%',r'$\infty$'][j],'center','s',dy=16)
    d.box(.6,175.1,6.7,181.2,'pale','olive',.56)
    d.label(9.6,178,'Two sites','west','s','ink')
    d.box(.6,199.1,6.7,205.2,'olive','olive',.56)
    d.label(9.6,202,r'95\% test','west','s','ink')
    return d
def computation():
    obs,gaps=run_bounds()
    d=Board(225)
    d.head(0,9,'(a) Urban cases');d.label(190,9,'Certification time (s)','base east','s')
    d.head(211,9,'(b) Scaling at 240 s');d.label(406,9,'8 of 33 open','base east','s')
    for i,(x,t,m,c)in enumerate([(4,'V0 19/30','^','lead'),(86,'V4 30/30','s','navy'),(140,'V5 29/30','o','olive')]):
        d.mark(x,23,2.15,c,m,'white' if i<2 else c,.76)
        d.label(x+6,23,t,'west','s')
    for j,x in enumerate([6,104]):
        w=68
        d.box(x+w+6,37,x+w+17,193,'rulegrey!38')
        d.label(x+w+11.5,33,'Open','center','s','lead')
        with d.axes('V0' if j==0 else 'V4V5',x,37,w,156,(lg(.52),lg(180)),(-.5,29.5)) as a:
            a.frame([(lg(t),str(t))for t in [1,10,30,180]],[],sides='b',grid='x',ticks=1.76,sep=2.6)
            a.rule(lg(180),-.5,lg(180),29.5,'lead',.53,dash)
            for i in range(5,30,5):a.rule(a.xb[0],i-.5,a.xb[1]+16*(a.xb[1]-a.xb[0])/w,i-.5,'rulegrey',.34)
            for i,(a0,t,u)in enumerate(obs):
                y=29-i
                off=lg(180)+11.5*(a.xb[1]-a.xb[0])/w
                if j==0:a.mark(off if a0 is None else lg(a0),y,1.82,'lead','^','white',.74)
                else:
                    if u is not None:a.rule(lg(t),y,lg(u),y,'lead',.52,data=True)
                    a.mark(lg(t),y,1.98,'navy','s','white',.64)
                    a.mark(off if u is None else lg(u),y,1.18,'olive','o',None,.38)
    d.label(98,218,'One row per case, ordered by V4 time','center','s')
    # Use whole periods plus a final on-segment, even at the two-unit span.
    # A round cap can close the central gap on paper, so each dash uses butt caps.
    def dashes(length):
        n=max(2,round((length+1.)/2.35))
        gap=min(1.,length/(2*n-1))
        on=(length-(n-1)*gap)/n
        assert on>=.45 and gap>=.45
        return 'line cap=butt,dash pattern=on %.5fbp off %.5fbp'%(on,gap)
    for j,c in enumerate(['navy','olive']):
        x=289+58*j
        d.rule(x,23,x+18,23,c,.94 if j else .99,dashes(18) if j else '')
        for q in (x,x+18):d.mark(q,23,1.06 if j else 1.56,c,'o' if j else 's',c if j else 'white',.47 if j else .72)
        d.label(x+24,23,'V'+str(4+j),'west','s')
    with d.axes('bounds',269,37,132,156,(0,165),(-.5,7.5))as a:
        a.frame([0,40,80,120,160],[],grid='x',sides='b',ticks=1.76,sep=2.6)
        for i,(lab,l,h,u,v)in enumerate(gaps):
            y=7-i
            a.label(0,y,lab,'west','s',dx=-58)
            for j,(p,r,c)in enumerate([(l,h,'navy'),(u,v,'olive')]):
                z=y+(.235 if j==0 else -.235)
                length=a.X(r)-a.X(p)
                a.rule(p,z,r,z,c,.92 if j else .99,dashes(length) if j else '',data=True)
                for x in (p,r):
                    if j:a.mark(x,z,min(1.06,length*.222),c,'o',c,.4)
                    else:a.mark(x,z,1.56,c,'s','white',.72)
                # Print all lower and upper bounds, so the two-unit interval is unambiguous.
                to_right=r<126
                a.label(r if to_right else p,z,f'{p}--{r}','west' if to_right else 'east','s','ink',dx=4.2 if to_right else -4.2,ex='fill=white,inner sep=.2bp')
    # A separate, labeled magnification of the shortest original V5 span.
    lab,_,_,lo,hi=min(gaps,key=lambda row:row[-1]-row[-2])
    zoom=20
    assert lab=='Rot 50' and hi-lo==2
    width=(a.X(hi)-a.X(lo))*zoom
    center=371
    d.box(341,102,401,149,'white','rulegrey',.55,'rounded corners=1.3bp')
    d.label(center,112,lab+r' $\cdot$ V5','base','b','ink')
    d.label(center,122,r'$%d\times$ detail'%zoom,'base','s','lead')
    with d.axes('Rot50_detail',center-width/2,126,width,7,(lo,hi),(-1,1))as inset:
        inset.rule(lo,0,hi,0,'olive',1,dashes(width),data=True)
        for r in (lo,hi):inset.mark(r,0,1.29,'olive','o','olive',.52)
        for r in range(lo,hi+1):inset.label(r,0,r,'north','s','ink',dy=5.4)
        inset.rule((lo+hi)/2,-.93,(lo+hi)/2,-.44,'lead',.45)
    d.label(334,218,'Lower bound to feasible cost','center','s')
    return d
