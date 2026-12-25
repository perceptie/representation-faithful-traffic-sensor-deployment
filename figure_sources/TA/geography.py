"""Orthophoto with benchmark overlays, and five city networks from the archived GraphML."""
from plates import *
from ortho import photo
from series import *
from pyproj import Transformer
from shapely.geometry import LineString,Point
from shapely import wkt
from pathlib import Path
def attribution(d,y,photo=False):
    d.rule(0,y-10,406.47,y-10,'rulegrey',.42)
    if photo:d.label(0,y,r'2024 \textcopyright\ Samenwerkingsverband Beeldmateriaal / PDOK (CC BY 4.0)','base west','s','lead')
    d.label(406.47,y,r'\textcopyright\ OpenStreetMap contributors / ODbL 1.0'+('' if photo else r' \enspace openstreetmap.org/copyright'),'base east','s','lead')
def street():
    d=Board(199)
    w=json.loads(Path('data/witness.json').read_bytes())['routes'][0]
    meta=json.loads(Path('layer/manifest.json').read_bytes())['spoorlaan']
    assert hashlib.sha256(Path('layer/spoorlaan.jpg').read_bytes()).hexdigest()==meta['sha256']
    g=w['geometry'];origin=np.array(g['local_origin_utm_m'])
    v={t['vertex']:t for t in g['road_vertices_and_ports']}
    arcs={(a['u'],a['v']):np.array(a['geometry_xy_m'])for a in g['physical_arcs']}
    roads={r['road_id']:r for r in g['roads']}
    seq=[7858,7861,14512,3166,7862,14513,7859]
    assert [v[k]['site'] for k in [7858,14512,14513,7859]]==[2018,4500,4500,2018]
    assert w['added_model_only_arcs']==[[7858,17872],[17872,7859]] and 4500 in w['selected_P_sites']and 2018 not in w['selected_P_sites']
    assert all(roads[k]['directions']==[1] for k in (2021,4503))
    xy=lambda i:np.array(v[i]['xy_m'])
    walk=[]
    for a,b in itertools.pairwise(seq):
        e=arcs[a,b];assert max(math.dist(e[0],xy(a)),math.dist(e[-1],xy(b)))<.002
        walk.extend(e[:-1])
    walk.append(xy(7859))
    gap=math.dist(xy(7858),xy(7859))
    length=roads[2021]['length_m']-v[7858]['offset_m']+v[7859]['offset_m']
    assert abs(LineString(walk).length-length)<.002 and round(length,2)==58.61 and round(gap,2)==10.18
    assert g['crs']=='EPSG:32631'and meta['crs']=='EPSG:25831'
    tr=Transformer.from_crs(32631,25831,always_xy=True)
    scale=2.98
    def project(p):
        u,r=tr.transform(*(p+origin))
        return 110+scale*(u-614657),98-scale*(r-5794073)
    l,b,r,t=meta['bbox'];ix=110+scale*(l-614657);iy=98-scale*(t-5794073)
    assert ix<0 and iy<15 and iy+(t-b)*scale>181 and ix+(r-l)*scale>221
    d.head(0,9,r'(a) Spoorlaan, Haarlemmermeer\enspace{\subfont (Amsterdam regional network)}')
    d.label(406.47,9,'Site 2018','base east','','lead')
    d.head(246,9,'(b) Directed paths')
    d.label(406.47,9,'','base east','','lead')
    p,a,j,z,q=[project(xy(i))for i in [7858,14512,3166,14513,7859]]
    d.put(r'\begin{scope}\clip(0,15) rectangle (220,180.5);')
    d.put(r'\node[anchor=north west] at '+coord(ix,iy)+' {'+photo('spoorlaan',(r-l)*scale,.115)+'};')
    track=[project(e)for e in walk]
    d.put(r'\draw[evade] '+trace(track)+';')
    line=LineString(track)
    for at in [.125,.374,.615,.89]:
        s0=at*line.length
        p0,p1=map(lambda n:np.array(line.interpolate(n).coords[0]),(s0-2,s0+2))
        h=(p0+p1)*.5;e=(p1-p0)/np.linalg.norm(p1-p0);r=np.array([-e[1],e[0]])
        d.poly([h+e*4,h-e*3.3+r*2.76,h-e*2,h-e*3.3-r*2.76],'lime','navy',.63)
    d.line([p,q],'white',.98,opt(dash,'preaction={draw=navy,line width=2.55bp,solid}'))
    def label(x,y,t,a='center',f='b'):
        d.label(x,y,r'\glow{'+t+'}',a,f,'white')
    d.put(r'\draw[rim] '+trace([(np.array(p)+q)*.5,(156,47),(195,47)])+';')
    label(176,40.2,f'{gap:.2f} m')
    for t in (p,q):d.put(r'\handoff{'+','.join(map(num,t))+'}')
    for t in (a,z):d.put(r'\portat'+coord(*t)+';')
    d.mark(*j,1.94,'navy','o','white',.84)
    label(p[0]-9,p[1]-2,'$p$');label(q[0]+8,q[1]-1,'$r$')
    label(a[0]-8,a[1],'4500','east');label(j[0]-7,j[1],'3166','east')
    d.put(r'\coordinate (north) at (13,28);\compass{north}\scalebar(180,171){29.8}{10 m}')
    d.put(r'\end{scope}')
    # In the abstract view the physical passing points belong to one selected site.
    x0=251;x1=389;y=53;cx=320
    d.label(cx,24,r'Hub transfer $Q$','center','b','navy')
    d.label(cx,37,'0 m','center','','navy')
    d.rule(x0,y,x1,y,'navy',.96,dash)
    for x in (282,358):d.rule(x-4,y,x+3,y,'navy',.85,arrow)
    d.mark(cx,y,4.17,'navy','d','white',.92)
    d.label(cx,66,'Hub 2018','center','s','lead')
    d.line([(x0,y),(x0,145),(x1,145),(x1,y)],'olive',1.73,'rounded corners=16bp')
    for x,c in ((x0,1),(x1,-1)):
        for u in (75,119):
            d.rule(x,u-c*4.5,x,u+c*3.1,'olive',.87,'-{Stealth[length=5.1bp,width=5.1bp]}')
        d.rule(x,96,x+26*c,96,'lead',.56)
        d.put(r'\portat'+coord(x,96)+';')
        d.mark(x,y,7,'navy','o','white',.85)
        d.label(x,y-.3,'$p$'if c>0 else'$r$')
    d.label(cx,95,'Site 4500','center','b')
    d.label(cx,107,r'Selected on $P$','center','s','lead')
    d.mark(cx,145,2.58,'navy','o','white',1.06)
    d.label(cx,135,'Junction 3166','center','s','lead')
    d.label(cx,161,r'Road path $P$','center','b')
    d.label(cx,173,f'{length:.2f} m')
    attribution(d,196,True)
    return d

def network(city):
    import networkx as nx,io,pymupdf as f
    src=raw(f'data/cities/{city}.graph.graphml')
    sha=hashlib.sha256(src).hexdigest()
    assert {r['graphml_sha256']for r in data('exp1_mincost')['rows']if r['spec']['city']==city}=={sha}
    assert json.loads(raw('data/cities/manifest.json'))['cities'][city]['sha256']==sha
    g=nx.read_graphml(io.BytesIO(src))
    xy={i:(float(t['x']),float(t['y']))for i,t in g.nodes(data=True)}
    tr=Transformer.from_crs(4326,32618 if city=='Manhattan'else 32631,always_xy=True)
    seen=set();geo=[];segments=[]
    for a,b,row in g.edges(data=True):
        line=tuple(wkt.loads(row['geometry']).coords)if 'geometry'in row else (xy[a],xy[b])
        if line in seen or line[::-1]in seen:continue
        seen.add(line)
        segments.append((len(line),int(any(k in row['highway']for k in ('primary','motorway','trunk')))))
        geo.extend(line)
    points=np.array(tr.transform(*np.transpose(geo))).T
    extent=np.ptp(points,axis=0)
    scale=67.5/max(extent)
    points=(points-(points.min(axis=0)+points.max(axis=0))*.5)*scale+35
    # True vectors for local roads, then higher road classes. Unlabelled map, text set in TikZ.
    streams=[[],[]]
    idx=0
    for n,level in segments:
        ls=LineString(points[idx:idx+n]).simplify(.054,preserve_topology=False)
        idx+=n
        if ls.is_empty:continue
        v=list(ls.coords)
        if math.dist(*[v[i]for i in (0,-1)])<.002 and len(v)<=2:continue
        for j,(x,y)in enumerate(v):
            streams[level].append('%.3f %.3f %s'%(x,y,'l'if j else 'm'))
        streams[level].append('S')
    assert idx==len(points)
    buf='q\n1 J 1 j\n0.37 w 0.48 0.56 0.62 RG\n'+'\n'.join(streams[0])+'\n0.48 w 0.093 0.17 0.29 RG\n'+'\n'.join(streams[1])+'\nQ\n'
    with f.open()as pdf:
        page=pdf.new_page(width=70,height=70)
        t=pdf.get_new_xref()
        pdf.update_object(t,'<<>>');pdf.update_stream(t,buf.encode('ascii'))
        page.set_contents(t)
        pdf.save(city+'.pdf',no_new_id=True,deflate=True)
    return scale
def reductions():
    r=data('pscc_five_cities')['rows']
    pairs={(t['city'],t['radius']):(t['global_r3_ports_removed'],t['global_pscc_ports_removed'],t['ports']) for t in r}
    assert len(pairs)==len(r)==20 and sum(a<b for a,b,n in pairs.values())==17
    assert np.array_equal(np.sum([pairs[c,20]for c in cities],axis=0),[1022,1259,52598])
    d=Board(211);d.head(0,9,r'Ports removed (\%)')
    d.mark(111,6,2.59,'navy','s','white',.86)
    d.label(118,6,'Whole sites only','west')
    d.mark(215,6,1.99,'olive','o',None,.61)
    d.label(222,6,'Partial merges allowed','west')
    d.label(406,6,'North up','east','s','lead')
    for k,city in enumerate(cities):
        x=37.3+74.6*k
        scale=network(city)
        d.put(r'\node[anchor=north west] at '+coord(x,14)+r' {\includegraphics[width=70bp]{'+city+'.pdf}};')
        n=max(u for u in [.2,.5,1,2,5,10,20]if 1e3*u*scale<34)
        e=1000*n*scale;r=x+(70-e-21)*.5
        for z in [r,r+e]:d.rule(z,87,z,91,'navy',.78)
        d.rule(r,89,r+e,89,'navy',.89)
        d.label(r+e+4,89,str(n)+' km','west','s','lead')
        d.label(x+35,101,city,'center','b')
        with d.axes(city,x+.5,109,69,48.5,(-.48,3.48),(0,12)) as a:
            a.box(.55,0,1.45,12,'pale!69',data=False)
            a.frame([(j,'')for j in range(4)],[(v,str(v) if not k else '')for v in [0,4,8,12]],sides='b' if k else 'lb',ticks=1.64 if not k else 0,sep=2)
            for j,radius in enumerate([15,20,30,50]):
                u,v,n=pairs[city,radius]
                a.rule(j,100*u/n,j,100*v/n,'lead',.82,data=True)
                a.mark(j,100*u/n,2.86,'navy','s','white',.85)
                a.mark(j,100*v/n,1.72,'olive','o',None,.40)
                a.label(j,0,str(radius),'center','bs'if j==1 else 's','ink',dy=9)
            if city=='Amsterdam':
                whole,part,den=pairs[city,30]
                assert part>whole and den==14266
                a.label(1.5,9.62,r'30 m: $%d\to%d$'%(whole,part),'center','bs','navy')
                a.rule(2,7.38,2,100*part/den+1.15,'lead',.56,arrow)
        u,v,n=pairs[city,20]
        d.label(x+35,182,f'{u:,}'+r'\,$\rightarrow$\,'+f'{v:,}','center','b')
        d.label(x+35,194,f'{n:,}','center','s','lead')
    d.label(0,166.5,'Radius (m)','west','s')
    d.label(0,182,'At 20 m','west','bs')
    d.label(0,194,'All ports','west','s','lead')
    d.rule(0,174,406.47,174,'rulegrey',.44)
    attribution(d,208.4)
    return d
