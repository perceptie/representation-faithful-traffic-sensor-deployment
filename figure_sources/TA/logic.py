"""Explicit geometry for the two counterexamples. Test possible walks and the two costs."""
from plates import *
import itertools,math
def vertex(d,x,y,s,r=7.35,c='navy',fill='white',square=False):
    d.put(r'\node['+('rectangle,minimum height=12bp,minimum width=16bp' if square else 'circle,minimum size='+num(2*r)+'bp')+
          ',draw='+c+',text='+('white' if fill=='navy' else 'navy')+',fill='+fill+',line width=.82bp] at '+coord(x,y)+' {$'+s+'$};')
def oriented(d,p,q,c='navy',w=.77,k=.55,ex=''):
    d.line([p,q],c,w,ex)
    x,y=p;a,b=q
    d.rule(x+(a-x)*(k-.14),y+(b-y)*(k-.14),x+(a-x)*k,y+(b-y)*k,c,.62,'-{Stealth[length=4.55bp,width=4.38bp]}')
def contraction():
    d=Board(174)
    d.head(0,9,'(a) Private paths')
    d.head(112,9,r'(b) Selecting $g$ and $h$')
    d.rule(102,1,102,171,'rulegrey',.47)
    d.rule(222,6,238,6,'olive',1.03,'dash pattern=on 3.5bp off 2.3bp')
    d.label(243,6,'Merge','west','s','ink')
    d.mark(310,6,3.27,'navy','s','navy')
    d.label(319,6,'Intercepted port','west')
    pts=[(10,60),(48,33),(86,60),(48,87)]
    for p,q in itertools.pairwise(pts+pts[:1]):oriented(d,p,q,'navy',.79,.63)
    for i,(x,y)in enumerate(pts):
        if i%2:d.mark(x,y,2.68,'navy','o','white',.8)
        else:
            vertex(d,x,y,'a',8,'olive','pale')
            d.label(x,y+16,'$'+('p'if not i else'r')+'$')
    d.label(48,60,r'$P[U\cup V_a]$')
    d.rule(48,95,48,119,'lead',.78,arrow)
    d.put(r'\node[rounded corners=6bp,draw=olive,fill=pale,line width=.83bp,inner sep=3.3bp] at (48,131) {$\{p,r\}$};')
    d.label(48,160,r'$a$ unselected','center','','lead')
    xs=[122,159,195,231,284,320,356,395]
    y=74
    for a,b,g,x in [(153,359,'g_1',195),(163,365,'h_1',320)]:
        h=26 if g[0]=='g'else 49
        d.line([(122,y),(a,h),(b,h),(395,y)],'lead',.77,'rounded corners=5bp')
        for w in [175,277 if g[0]=='g'else 344]:
            d.rule(w-5,h,w+3,h,'lead',.67,arrow)
        vertex(d,x,h,g,7,'navy','navy',True)
    for i,(x,z)in enumerate(itertools.pairwise(xs)):
        active=i in (0,3,6)
        oriented(d,(x,y),(z,y),'olive'if active else'lead',1.4 if active else .75,.61)
    for q in [1,4]:
        x,z=xs[q],xs[q+2]
        d.put(r'\draw[olive,dash pattern=on 3.5bp off 2.3bp,line width=1.03bp] '+coord(x,y)+' .. controls '+coord(x,y+29)+' and '+coord(z,y+29)+' .. '+coord(z,y)+';')
    for i,(x,t) in enumerate(zip(xs,['s','a_1','g_2','a_2','b_1','h_2','b_2','t'])):
        active=i in (2,5);port=i not in (0,7)
        vertex(d,x,y,t,7.4,'navy'if active or not port else'olive','navy' if active else'pale'if port else'white',active)
    d.rule(112,104,405,104,'rulegrey')
    for i,lab in enumerate(['Merge','Branch','Hit by']):d.label(112,[116,139,162][i],lab,'west','s','lead')
    for k,l in enumerate(['None','$a$ only','$b$ only','Both']):
        x=175+k*67
        path=('a'if k%2 else 'aga')+('b' if k>=2 else 'bhb')
        hit=[h for h in 'gh'if h in path]
        assert [path,hit]==[('agabhb','abhb','agab','ab')[k],[['g','h'],['h'],['g'],[]][k]]
        if k==3:d.box(x-26,108,x+26,171,'pale')
        d.label(x,116,l,'center','b')
        d.label(x,132,'$'+r'\,'.join(path)+'$','center')
        d.rule(x-26,145,x+26,145,'navy',.58)
        for j,s in enumerate(path):
            t=x+(j-(len(path)-1)/2)*8.5
            d.mark(t,145,2.86,'navy'if s in hit else'olive','s'if s in hit else 'o','navy' if s in hit else 'white',.75)
        d.label(x,162,'$'+','.join(hit)+'$' if hit else 'Neither','center','b' if not hit else '')
    return d
def repair():
    d=Board(137)
    for x,paint,name in [(279,'white','Unselected'),(347,'navy','Selected')]:
        d.mark(x,20.5,3.08,'navy','s',paint,.84)
        d.label(x+8,20.5,name,'west','s')
    for j,msg in enumerate(['(a) Grouped junctions','(b) Physical replay',r'(c) Cover $sxt$']):
        x=[0,135,274][j]
        d.head(x,9,msg)
        s=(x+10,45);v=(x+62,45);t=(x+114,45);y=(x+62,98)
        if j==0:d.box(v[0]-16,29,v[0]+16,114,'pale','olive',.73,'rounded corners=14bp')
        if j<2:
            oriented(d,s,y,'lead',.79,.62)
            if j:oriented(d,v,y,'lead',.82,.35)
        if j:d.rule(*s,*t,'pale',4.3)
        for m,(a,b)in enumerate([(s,v),(v,t)]):
            oriented(d,a,b,'olive' if j else'navy',1.15 if j else .85,.773 if not m else .57)
        if j<2:
            vertex(d,*y,'y')
            d.mark(v[0],71.5,3.54,'navy','s','navy',.85)
            d.label(v[0]+(20 if not j else 9),71.5,'$B$ (2)','west')
            d.label(v[0],129,r'$B$ covers the group' if not j else r'$sxt$ misses $B$')
        for p,key in zip([s,v,t],'sxt'):vertex(d,*p,key)
        d.mark(s[0]+26,s[1],3.54,'navy','s','navy'if j==2 else'white',.85)
        d.label(s[0]+26,30,'$A$ (1)' if j<2 else '$A$')
        if j==2:
            d.rule(x+36,49,x+36,58,'lead',.63)
            d.label(x+36,65,r'$x_A\ge 1$','center','','navy')
            d.rule(x,77,405,77,'rulegrey',.6)
            d.label(x,85,'Decision','west','s','lead');d.label(405,85,'Total','east','s','lead')
            for k,(yy,lab)in enumerate([(101,'Reselect'),(122,r'Keep $B$')]):
                d.label(x,yy,lab,'west')
                u=x+42
                d.box(u,yy-6,u+21,yy+6,'navy')
                d.label(u+10.5,yy,'$A$','center','','white')
                total=min(a+2*b for a,b in itertools.product([0,1],repeat=2)if a>=1 and b>=k)
                if k:
                    d.box(u+21,yy-6,u+63,yy+6,'pale','olive',.55)
                    d.label(u+42,yy,'$B$')
                d.label(401,yy,str(total),'east','b')
                assert total==(1,3)[k]
    return d
