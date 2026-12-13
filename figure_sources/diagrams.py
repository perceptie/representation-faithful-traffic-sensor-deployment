"""Build the three editable PowerPoint plates, then export using LibreOffice."""
from math import hypot, sin, cos, pi
from drawingml import Plate, DIR, WIDTH, export

NAVY='22558A'
INK='172837'
TEAL='087A71'
RED='C0452B'
GREY='637386'
LIGHT='DCE6EC'
WHITE='FFFFFF'
SEA='E0F3EE'
ROSE='FFEAE0'


def label(d,x,y,w,text):
    d.text(x,y,w,14,text,9.5,True,align='l',name="Panel heading")


def arrow(d,x,y,u,v,c=NAVY,lw=1.3,length=5,indent=0,dash=None,both=False):
    r=hypot(u-x,v-y)
    dx,dy=(u-x)/r,(v-y)/r
    a,b=x+indent*dx,y+indent*dy
    m,n=u-indent*dx,v-indent*dy
    size='med' if length>=4 else 'sm'
    d.path([(a,b),(m,n)],c,lw,dash=dash,name='Directed link',tip=(size,both))


def point(d,x,y,s='',c=NAVY,fill=WHITE,r=7,form='ellipse'):
    d.shape(s or 'Junction',(x-r,y-r,2*r,2*r),form,fill,c,1.2)
    if s:
        d.text(x-r,y-6,2*r,12,s,9,False,c if fill!=c else WHITE,italic=True)


def scene():
    d=Plate(149)
    with d.panel("Divided road",0,0,183,149):
        label(d,2,1,175,'a   Shared installation')
        d.image(.3,11,182.4,133,DIR/'gantry.png','Gantry and observation areas')
    for i,x in enumerate((187,300)):
        with d.panel(("Ports","Hub")[i],x,0,105,149):
            label(d,x,1,105,("b   Physical roads","c   Site hub")[i])
            mid=x+51
            for y,direction in [(44,-1),(111,1)]:
                d.shape("Carriageway",(x+1,y-12,101,24),'rect','ECF1F5')
                d.shape("Observation area",(mid-9,y-12,18,24),'rect','C9EBE5')
                d.path([(x+3,y),(x+100,y)],NAVY,1.8,name="Road centreline")
                for dx in [-32,32]:
                    arrow(d,mid+dx-4*direction,y,mid+dx+4*direction,y,NAVY,1.8,6.4)
            if i:
                for a,b in [(52,68.4),(86.5,103)]:
                    arrow(d,mid,a,mid,b,RED,1.4,4,0,None,True)
                point(d,mid,77.5,'',RED,ROSE,8,'diamond')
                d.text(mid+12,70,30,14,'Hub',8.5,False,RED,'l')
            for y,s in [(44,'p'),(111,'r')]:
                point(d,mid,y,s,TEAL,WHITE,7)
            d.text(x,128,104,14,("Separate ports","Free transfer")[i],9,False,(TEAL,RED)[i])
    return d.save('fig01_site')


def contraction():
    d=Plate(129)
    with d.panel("Private connectors",0,0,128,129):
        label(d,1,1,129,'a   Private connections')
        ring=[(15,72),(62,33),(109,72),(62,111)]
        for p,q in zip(ring,ring[1:]+ring[:1]):
            arrow(d,*p,*q,NAVY,1.55,6,9)
        for i,(x,y) in enumerate(ring):
            if i in [0,2]:
                point(d,x,y,"a",TEAL,SEA,8.5)
            else:
                point(d,x,y,'',GREY,WHITE,4.5)
        d.text(4,84,21,12,'p',9,False,INK,italic=True)
        d.text(98,84,21,12,'r',9,False,INK,italic=True)
    with d.panel("Single and combined merges",135,0,271,129):
        label(d,135,1,269,'b   Two merges on the same route')
        # Two intact short branches and one branch with two candidate merges.
        left,right=149,392
        for y,name in ((31,'g'),(57,'h')):
            bend=149 if name=='g' else 177
            d.path([(left,91),(bend,y),(259,y)],GREY,1,name='Short branch')
            d.path([(259,y),(541-bend,y),(right,91)],GREY,1,name='Branch to destination')
            arrow(d,225,y,238,y,GREY,1,4.7)
            arrow(d,311,y,324,y,GREY,1,4.7)
            point(d,270,y,name,GREY,'F4F6F8',7.4)
            d.path([(272.5,y-2.5),(278.3,y-8.3)],RED,1.4,name='Removed port')
            d.path([(272.5,y-8.3),(278.3,y-2.5)],RED,1.4,name='Removed port')
        xs=[left,181,215,249,292,326,360,right]
        for i,(x,u) in enumerate(zip(xs,xs[1:])):
            c=NAVY if i in (0,3,6) else GREY
            arrow(d,x,91,u,91,c,1.95 if c==NAVY else 1,5,8.5)
        for x in (181,292):
            pts=[(x+34-34*cos(pi*t/32),92+31*sin(pi*t/32)) for t in range(33)]
            d.path(pts,RED,1.6,dash='dash',name='Identification')
        for x,s in zip(xs,'sagabhbt'):
            if s in 'st':
                point(d,x,91,s,INK,WHITE,7.5)
            elif s in 'gh':
                point(d,x,91,s,GREY,'F4F6F8',7.4)
                d.path([(x+2.5,88.5),(x+8.3,82.7)],RED,1.4,name='Removed port')
                d.path([(x+2.5,82.7),(x+8.3,88.5)],RED,1.4,name='Removed port')
            else:
                point(d,x,91,s,TEAL,SEA,8)
    return d.save('fig03_contraction')


def verification():
    d=Plate(136)
    with d.panel("Absorption",0,0,101,132):
        label(d,2,0,98,"a   Cluster plan")
        d.shape('Combined junction',(38,34,32,64),'roundRect',ROSE,RED,1)
        for p,q in [((9,66),(54,43)),((9,66),(54,88)),((54,43),(93,66))]:
            arrow(d,*p,*q,GREY,1.25,5,7.5)
        point(d,9,66,'s',INK)
        point(d,93,66,'t',INK)
        point(d,29,55.7,'A',NAVY,WHITE,7)
        point(d,54,66,'B',RED,RED,8.5,'rect')
        d.text(7,103,85,14,"Cost 2",9,True)
    arrow(d,102,66,116,66,GREY,1,4.8)
    with d.panel("Uncovered path",118,0,114,132):
        label(d,119,0,109,"b   Physical replay")
        s,x,y,t=(128,66),(180,37),(180,94),(221,66)
        for p,q,c in ((s,x,NAVY),(x,t,NAVY),(s,y,GREY),(x,y,GREY)):
            arrow(d,*p,*q,c,2.1 if c==NAVY else 1,5,8)
        for p,h in zip([s,x,y,t],'sxyt'):
            point(d,*p,h,INK)
        point(d,152,52.6,'A',NAVY,WHITE,7.5)
        point(d,180,65.5,'B',RED,RED,8.5,'rect')
        d.text(120,104,108,14,"s → A → x → t",9,True,NAVY)
    with d.panel("Covering inequality",235,0,68,125):
        label(d,237,0,66,'c   Path cut')
        arrow(d,230,66,242,66,GREY,1,4.9)
        d.text(248,55,10,19,"x",11,False,NAVY,italic=True)
        d.text(256,62,8,14,"A",8.5,False,NAVY,italic=True)
        d.text(264,55,24,19,"≥ 1",11,False,NAVY)
        d.path([(292,66),(300,66)],GREY,1)
        for v in (39,94):
            d.path([(300,66),(300,v)],GREY,1)
            arrow(d,300,v,312,v,GREY,1,4.8)
    with d.panel("Revised decisions",309,0,97,131):
        label(d,312,0,94,'d   Site selection')
        for yy,keep in [(39,False),(94,True)]:
            # The same verification step certifies both outcomes.
            point(d,324,yy,'A',TEAL,TEAL,8,'rect')
            point(d,346,yy,'B',RED if keep else GREY,RED if keep else WHITE,8,'rect' if keep else 'ellipse')
            d.text(359,yy-7,46,14,"Total 3" if keep else "Total 1",9,True)
            d.text(310,yy+11,74,12,"Retain B" if keep else "Reselect",8.5)
    d.path([(395,49),(403,49),(403,129)],GREY,.85,dash="dash",name="Alternative check")
    d.path([(395,104),(403,104)],GREY,.85,dash='dash',name='Alternative check')
    d.path([(403,129),(217,129),(217,107)],GREY,.85,dash="dash",name="Replay candidates")
    arrow(d,217,107,217,86,GREY,.9,4.8,dash='dash')
    return d.save('fig04_separation')


if __name__=='__main__':
    export([scene(),contraction(),verification()])
