"""Draw only measured geometry. Keep all input orthophotos intact. Coordinates for
the plate are in big points, with a north-west origin. Routes are ordered directed arcs;
a hub transfer is not appended to the physical road list. No map matching is performed.
"""
from pathlib import Path
from ortho import photo
import json,math,hashlib,itertools
import numpy as np
from pyproj import Transformer
from shapely.geometry import LineString,Point,MultiPoint,box
from shapely.ops import substring
from shapely import get_parts
w=json.loads(Path('data/witness.json').read_bytes())
manifest=json.loads(Path('layer/manifest.json').read_bytes())
tr=Transformer.from_crs(32631,25831,always_xy=True)
def txt(p):return '(%.6f,%.6f)'%(p[0],p[1])
def path(a):return '--'.join(txt(v) for v in a)
def key(f):return chr(65+f)
out=[]
def coord(s,p):out.append(r'\coordinate ('+s+') at '+txt(p)+';')
def macro(s,v):out.append('\\def\\'+s+'{'+v+'}')
class Model:
    def __init__(self,r):
        self.raw=r
        self.o=np.array(r['geometry']['local_origin_utm_m'])
        assert r['geometry']['crs']=='EPSG:32631'
        self.pts={p['vertex']:p['xy_m']+self.o for p in r['geometry']['road_vertices_and_ports']}
        self.arc={(c['u'],c['v']):self.o+c['geometry_xy_m'] for c in r['geometry']['physical_arcs']}
        self.legs=[r['physical_walk']]if 'physical_walk'in r else [r['physical_prefix'],r['physical_suffix']]
        def route(leg):
            buf=[]
            for a,b in itertools.pairwise(leg):
                arc=self.arc[a,b]
                assert max(math.dist(self.pts[x],pt)for x,pt in [(a,arc[0]),(b,arc[-1])])<.002
                buf.extend(arc[:-1])
            return np.array(buf+[arc[-1]])
        self.lines=[route(q)for q in self.legs]
        assert self.legs[0][0]==1257 and self.legs[-1][-1]==1267
        self.mm=sum(round(LineString(self.arc[k]).length*1000)for q in self.legs for k in itertools.pairwise(q))
h,c=map(Model,w['routes'])
assert (h.mm,c.mm)==(14871184,1058820)
assert h.raw['od']==c.raw['od'] and h.raw['od']['number_one_based']==12
assert h.raw['added_model_only_arcs']==[[7858,17872],[17872,7859]]
assert (h.legs[0][-1],h.legs[1][0])==(7858,7859) and not h.raw['selected_on_P']
assert h.raw['no_direct_physical_port_transfer'] and not h.raw['physical_OD_reachable'] and h.raw['with_only_this_hub_reachable']
assert c.raw['physical_reachable'] and not c.raw['absorb_reachable'] and c.raw['only_one_cluster_label_removed_reachable']
q=c.legs[0];i=q.index(1261);assert q[i-1:i+2]==[3490,1261,14825]
assert (3481,1261)in c.arc and (1261,3481)not in c.arc
ports=c.raw['absorbed_selected_ports'];assert len(ports)==6 and set(ports).isdisjoint(q)
hub=math.dist(h.pts[7858],h.pts[7859])
gap=math.dist(c.pts[1261],c.pts[3481])
assert round(hub,2)==10.18 and round(gap,2)==.27
for a,b in [(1257,1257),(1267,1267)]:assert math.dist(h.pts[a],c.pts[b])<.002
for name,v in [('WideCost',w['physical']),('NearCost',w['absorption']),('HubSite',h.raw['site']),('AbsSite',c.raw['selected_site_on_cluster']),('ClusterID',c.raw['cluster'])]:
    macro(name,str(v))
for name,v in [('LongKm',h.mm/1e6),('ShortKm',c.mm/1e6),('HubGap',hub),('PortGap',gap)]:macro(name,'%.2f'%v)
class Frame:
    def __init__(self,name,tag,x,y,width,height,scale,dx=0,dy=0):
        self.tag=tag;self.x=x;self.y=y;self.width=width;self.height=height
        self.clip=box(max(0,x-3),y-3,min(406.475,x+width+3),y+height+3)
        l,b,r,t=manifest[name]['bbox'];fw,fh=manifest[name]['size']
        assert hashlib.sha256(Path('layer/'+name+'.jpg').read_bytes()).hexdigest()==manifest[name]['sha256']
        assert abs(fw/fh-(r-l)/(t-b))<.0001 and manifest[name]['crs']=='EPSG:25831'
        self.u=max(width/(r-l),height/(t-b))
        self.t=np.array([x+width/2-self.u*((r+l)/2+dx),y+height/2+self.u*((t+b)/2+dy)])
        ix,iy=self.t+np.array([l,-t])*self.u
        iw=(r-l)*self.u;ih=(t-b)*self.u
        assert ix<=x+.001 and iy<=y+.001 and ix+iw>=x+width-.001 and iy+ih>=y+height-.001
        draw=r'\node[anchor=north west] at '+txt((ix,iy))
        macro('frame'+tag,r'\clip '+txt((x,y))+' rectangle '+txt((x+width,y+height))+';'+draw+'{'+photo(name,iw,.13)+'};')
        if tag=='D':macro('hullwash', draw+'{'+photo(name,iw,.13,.08)+'};')
        right=scale!=10
        x0=x+width-8-scale*self.u if right else x+9
        y0=y+height-6.9
        macro('scale'+tag,r'\scalebar'+txt((x0,y0))+'{%.6f}{%s}'%(scale*self.u,'1~km' if scale==1000 else str(scale)+'~m'))
        if right:coord('north'+tag,(x+width-10,y+13))
    def xy(self,pt):
        u,v=tr.transform(*np.array(pt).T)
        return self.t+np.stack((u,-np.asarray(v)),axis=-1)*self.u
    def shape(self,poly):return path(self.xy(poly))
    def road(self,m):
        group=[]
        for v in m.lines:
            a=self.xy(v)
            if self.tag in 'AB':
                assert all(self.x+4<x<self.x+self.width-4 and self.y+4<y<self.y+self.height-4 for x,y in a)
                paths=[a]
            else:paths=[a.coords for a in get_parts(self.clip.intersection(LineString(a)))if a.geom_type=='LineString']
            group+=[r'\draw[evade] '+path(a)+';'for a in paths]
        macro('run'+self.tag,'\n'.join(group))
    def bearing(self,m,offsets):
        a=LineString(self.xy(m.lines[0]))
        b=[]
        for u,v in offsets:
            q=a.project(Point(self.xy(m.o+[u,v])))
            assert q>4 and q<a.length-4
            z=np.array(a.interpolate(q).coords[0])
            assert self.x+3<z[0]<self.x+self.width-3 and self.y+3<z[1]<self.y+self.height-3
            b.append(arrow(a,q))
        macro('arrow'+self.tag,''.join(b))
def arrow(a,q,lenbp=8.2):
    center=np.array(a.interpolate(q).coords[0])
    vec=np.array(a.interpolate(q+2).coords[0])-a.interpolate(q-2).coords[0]
    v=lenbp*vec/np.linalg.norm(vec)
    n=np.array([-v[1],v[0]])
    return r'\path[dirarrow] '+path([center+.60*v,center-.5*v+n*.34,center-.26*v,center-.5*v-n*.34])+'--cycle;'
big=Frame('long','A',0,14,244,128,1000)
small=Frame('short','B',250,14,156.475,128,200)
zoom=Frame('spoorlaan','C',0,161,200.25,147,10)
site=Frame('junction','D',206.225,161,200.25,147,10)
for f,m in [(big,h),(small,c),(zoom,h),(site,c)]:
    f.road(m);coord('center'+f.tag,f.xy(m.o))
    if f in (big,small):
        for k,n in [('s',1257),('t',1267)]:coord(k+f.tag,f.xy(m.pts[n]))
a=LineString(h.arc[751,10866]);b=LineString(h.arc[1255,3462])
joint=a.intersection(b)
assert joint.geom_type=='Point'
u=a.project(joint);margin=2.7/big.u
macro('overpass',r'\draw[white,line width=5.6bp] '+big.shape(substring(a,u-margin,u+margin).coords)+';'
                 +r'\draw[evade] '+big.shape(h.arc[751,10866])+';')
big.bearing(h,[(380,-1370),(4300,530),(1400,1090),(2865,-510)])
small.bearing(c,[(240,201)])
zoom.bearing(h,[(-6,12)])
site.bearing(c,[(30,-3),(11,18)])
for name,v in [('pC',7858),('rC',7859),('tC',1267)]:coord(name,zoom.xy(h.pts[v]))
macro('footRadius','%.6f'%(w['footprint']*zoom.u))
macro('mesh',path(MultiPoint([site.xy(c.pts[k])for k in c.raw['member_nodes']]).convex_hull.exterior.coords)+'--cycle')
coord('junction',site.xy(c.pts[1261]))
macro('ports',''.join(r'\portat'+txt(site.xy(c.pts[k]))+';'for k in ports if k!=3481))
# Show a sub-metre vector-only detail at a different scale with the same north-up orientation.
cx,cy,mag=365.4,272.9,67
def detail(a):
    return (np.asarray(a)-c.pts[1261])*[mag,-mag]+[cx,cy]
coord('joinM',(cx,cy));coord('lostM',detail(c.pts[3481]))
macro('arms',''.join(r'\draw[road] '+path(detail(c.arc[u,v]))+';'for u,v in [(7691,3481),(3481,1261),(1261,3472)]))
micro=LineString(detail(np.vstack([c.arc[3490,1261],c.arc[1261,14825][1:]])))
macro('microPath',r'\draw[evade] '+path(micro.coords)+';'+arrow(micro,18))
Path('projection.tex').write_text('\n'.join(out)+'\n')
Path('register.txt').write_text(json.dumps(dict(geometry_m=[hub,gap],model_walk_lengths_mm=[h.mm,c.mm],
   units_bp_per_m=[u.u for u in (big,small,zoom,site)]+[mag],crs=tr.description,od=c.raw['od'],sites=ports),indent=2))

