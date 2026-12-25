"""Measure this release directly from the exported PDF paths; require a complete --trace build.
Run with Python assertions enabled. Result is JSON on stdout.
"""
from pathlib import Path
import sys,hashlib,json,zipfile,math,re,csv,statistics,itertools,io
from collections import Counter
from fractions import Fraction
import numpy as np
import pymupdf as fitz
from PIL import Image
from scipy.spatial import cKDTree
if not __debug__:raise RuntimeError("Enable Python assertions.")
here=Path(__file__).resolve().parent
src=here.parent
out=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(src))
import build
journal=build.journal
spec=build.spec
paper=src/journal
meta=json.loads((here/'edition.json').read_bytes())
def data(n):return json.loads((paper/'data'/(n+'.json')).read_bytes())
def filepath(n):return out/spec[str(n)][1]
def tracefile(n,name='positions.json'):return out/'trace'/filepath(n).stem/name
def trace(n):return json.loads(tracefile(n).read_bytes())
def page(n):return fitz.open(filepath(n))[0]
def mid(d,i=0):
 r=d['rect'];return (r[i]+r[i+2])/2
def col(d,name='color'):return ''.join(f'{round(v*255):02X}'for v in d[name] or ())
def axis(a,b,va,vb):return lambda v:a+(b-a)*(v-va)/(vb-va)
def vertices(d):
 items=d['items']
 assert all(q[0]=='l'for q in items)
 return np.array([tuple(items[0][1])]+[tuple(q[2])for q in items])
def hashfile(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def spans(p):
 for b in p.get_text("dict",flags=0)['blocks']:
    for l in b.get('lines',[]):
        for s in l['spans']:
            if s['text'].strip():yield s
err=[]
def near(x,y):
 v=float(np.max(np.abs(np.array(x,dtype=float)-np.array(y,dtype=float))))
 assert v<.04,(x,y,v)
 err.append(v)
def check_trace(n,p,draw):
 if not tracefile(n).exists():return {}
 tr=trace(n);w,h=tr['w'],tr['h']
 near([p.rect.width,p.rect.height],[w,h])
 expected=[];tags=[]
 for x,y,r,shape in tr['marks']:
    t,b=r,r
    if shape=='^':t,b=1.08*r,.78*r
    if shape=='v':t,b=.78*r,1.08*r
    expected.append([x-r,y-t,x+r,y+b]);tags.append('mark')
 for tag,a in tr['axes'].items():
    l,u,w,h=a['rect_bp']
    X=axis(l,l+w,*a['x']);Y=axis(u+h,u,*a['y'])
    offsets=iter(a.get('cap_offsets_bp',[]))
    for kind,coords in a['points']:
        if kind=='mark':continue
        if kind=='cap':
            dx,dy=next(offsets);x,y=coords[0]
            rect=(X(x)-dx,Y(y)-dy,X(x)+dx,Y(y)+dy)
        else:
            xx,yy=zip(*((X(x),Y(y))for x,y in coords))
            rect=[min(xx),min(yy),max(xx),max(yy)]
        tags.append(kind);expected.append(rect)
 if not expected:return {}
 dt=cKDTree(np.array([list(d['rect'])for d in draw]))
 dist,ii=dt.query(expected,p=np.inf)
 if np.max(dist)>=.04:
    bad=np.where(dist>=.04)[0]
    raise ValueError((journal,n,'mismatch',len(bad),[(tags[i],list(np.round(expected[i],3)),list(np.round(list(draw[ii[i]]['rect']),3))) for i in bad[:2]]))
 return dict(check='Data path and glyph bounds vs PGFPlots export trace. Separate source-data tests below.',objects=dict(Counter(tags)),max_delta_bp=round(float(max(dist)),6),distinct_pdf_paths=len(set(ii)))
def inspect(n):
 fn=filepath(n);pdf=fitz.open(fn);assert len(pdf)==1
 pg=pdf[0];dr=pg.get_drawings()
 assert pg.rotation==0 and len(dr)>0
 fonts=pg.get_fonts(full=True)
 assert all(f[2]!='Type3'and pdf.extract_font(f[0])[3]for f in fonts)
 names=sorted({f[3].split('+')[-1] for f in fonts})
 if journal=='AEI':assert all(name.startswith('STIX')for name in names)
 scal=meta[n]['mm']*72/25.4/pg.rect.width
 ts=list(spans(pg))
 ordinary=[s for s in ts if s['size']*scal>=8]
 small=Counter(s['text'].strip() for s in ts if s['size']*scal<8)
 assert set(small)<=set(meta[n]['scripts']),small
 smallest=min(s['size']for s in ts)*scal
 body=min(s['size']for s in ordinary)*scal
 assert smallest>=6.5 and body*.9>=7.2
 oob=[i for i,d in enumerate(dr)if d['rect'].x0<-.1 or d['rect'].y0<-.1 or d['rect'].x1>pg.rect.width+.1 or d['rect'].y1>pg.rect.height+.1]
 assert not oob,(n,oob)
 widths=[d['width']*scal for d in dr if d['type']in ('fs','s')]
 assert min(widths)>0 and (journal!='TA'or min(widths)>.3-1e-4)
 imgs=[];seen=set()
 for i in pg.get_images():
    if i[0]in seen:continue
    seen.add(i[0]);dig=hashlib.sha256(pdf.xref_stream_raw(i[0])).hexdigest()
    if i[8]=='DCTDecode':assert dig in meta[n]['jpegs']
    rr=pg.get_image_rects(i[0])
    imgs.append(dict(size_px=i[2:4],compression=i[8],stream_sha256=dig,decode=pdf.xref_get_key(i[0],'Decode')[1],effective_ppi=[round(min(i[2]*72/(r.width*scal),i[3]*72/(r.height*scal)),2)for r in rr]))
 assert sorted(q['stream_sha256']for q in imgs if q['compression']=='DCTDecode')==meta[n]['jpegs']
 # Open a fresh page for rendering. In MuPDF, inspecting image hashes can cache a decoded color-mapped source at full size.
 png=fn.with_suffix('.png');pix=fitz.open(fn)[0].get_pixmap(dpi=300,alpha=False)
 with Image.open(png) as im:
    assert all(abs(x-300)<.02 for x in im.info['dpi'])
    assert im.size==(pix.width,pix.height)and im.mode=='RGB' and im.tobytes()==pix.samples
 if journal=='TA':
    for i in range(1,pdf.xref_length()):
        t=pdf.xref_object(i)
        assert not re.search(r'/SMask\s+(?!/None)|/S\s*/Transparency\b|/OCProperties|/BM\s*/(?!Normal)',t)
        assert all(float(a)==1 for a in re.findall(r'/(?:ca|CA)\s+([\d.]+)',t))
 return dict(filename=fn.name,pdf_sha256=hashfile(fn),png_sha256=hashfile(png),mm=meta[n]['mm'],artwork_bp=list(pg.rect)[2:],image_pixels=(pix.width,pix.height),png_dpi=300,png_pixel_match=True,images=imgs,fonts=names,embedded=len(fonts),type3=0,body_pt=round(body,4),body90=round(body*.9,4),min_pt=round(smallest,4),min90=round(smallest*.9,4),under8=dict(small),min_stroke=round(min(widths),5),draw_paths=len(dr),oob_draw=len(oob),trace=check_trace(n,pg,dr))
art={n:inspect(n)for n in spec}
tests={}
# Use archived result tables, without reading any plotting arrays.
sys.path.insert(0,str(paper))
import series
for file,h in data('source')['derived_inputs'].items():assert hashfile(paper/'data'/file)==h
# Opaque PDOK crops: compressed bytes, transform, color function, credits.
manifest=json.loads((paper/'layer/manifest.json').read_bytes())
assert {m['sha256']for m in manifest.values()}==set(meta['1']['jpegs']+meta['2']['jpegs'])
for n,coefficient in [('1',.115),('2',.13)]:
 p=page(n);txt=p.get_text()
 assert all(credit in txt for credit in ['PDOK','CC BY 4.0','OpenStreetMap contributors','ODbL 1.0'])
 seen=[]
 for image in art[n]['images']:
    values=[float(x)for x in image['decode'][1:-1].split()]
    # The duplicated clipped hull is an opaque composition of the original layers.
    white=.08 if n=='2'and values[0]>.08 else 0
    expect=[(1-white)*((1-coefficient)*v+coefficient*c/255)+white for c in (24,44,76)for v in (0,1)]
    assert max(abs(a-b)for a,b in zip(values,expect,strict=True))<1e-6
    seen.append(white)
 assert sum(w>0 for w in seen)==int(n=='2')
 tests[n]=dict(credits=True,decode_verified=True,transparent_objects=0,white_overlay=seen)
assert 'Haarlemmermeer' in page(1).get_text()
assert 'Junction group hull' in page(2).get_text()
scripts=[s['text']for s in spans(page(3)) if s['size']<8]
assert scripts.count('1')==scripts.count('2')==4
tests['3']=dict(port_numerals=8,point_size=art['3']['min_pt'])
# Registration sites and actual pen widths include both path and marker objects.
dc=page(5).get_drawings()
roads=[q for q in dc if col(q)=='7A8F9E'];circles=[q for q in dc if col(q)=='697E12' and mid(q,1)>12 and q['items'][0][0]=='c']
assert roads and len(circles)==20 and min(q['width']for q in roads+circles)>.35
assert not [q for q in dc if q['type'] in ['s','fs'] and q['width']<.34999]
rows=series.data('pscc_five_cities')['rows']
pairs=[(x['global_r3_ports_removed'],x['global_pscc_ports_removed'])for x in rows]
idx=next(i for i,r in enumerate(rows)if r['city']=='Amsterdam' and r['radius']==30)
assert pairs[idx]==(1,3)and len(pairs)==20 and sum(x<y for x,y in pairs)==17
tests['5']=dict(amsterdam_30m=dict(counts=pairs[idx],denominator=rows[idx]['ports']),partial_strictly_better=17,road_paths=len(roads),segments=sum(len(q['items'])for q in roads),circular_markers=len(circles),road_pen=roads[0]['width'],marker_pen=circles[0]['width'])
# Same-price pairs and all 100 returned lists have separate denominators.
def tab(name):return list(csv.DictReader((paper/'data'/name).read_text().splitlines()))
plans=tab('plans.csv');pairs=tab('ties.csv')
assert len(plans)==100 and sum(r['operation']=='absorb'for r in plans)==40 and len(pairs)==30
delta=sorted(int(r['cost_s4'])-int(r['cost_s2'])for r in pairs if r['cost_s4']!=r['cost_s2'])
ds=page(7).get_drawings()
Y=axis(mid(ds[338],1),mid(ds[340],1),-6,4)
assert len(delta)==9
for p,v in enumerate(delta):
 r=ds[359+2*p]['rect'];near([r.y0,r.y1],sorted([Y(0),Y(v)]))
assert [f'{v:+}'.replace('-','−')for v in delta]==[w[4]for w in page(7).get_text('words')if w[0]>75 and w[1]>164 and re.match('[+−][0-9]',w[4])]
tests['7']=dict(plans=len(plans),pairs=len(pairs),final_s4_minus_s2=delta)
# Check all 50 reoptimized ratios. The x categories on this figure are ordinal.
ds=page(8).get_drawings()
markers=[v for v in ds if v['type']=='fs' and abs(v['width']-.89)<.001]
assert len(markers)==50
records=series.data('detour_matrix')['rows']
cost={(r['city'],r['workload'].split('-')[0],r['theta'],r['representation']):r['solve']['optimal'] for r in records if r['representation']in('P','Q') and r['solve']['status']=='optimal'}
for i,j in enumerate(['Winterswijk','Manhattan','Amsterdam','Utrecht','Rotterdam']):
 for ii,reg in enumerate(['Esc','Prox']):
    Y=axis(mid(ds[[3,20][ii]],1),mid(ds[[7,29][ii]],1),1,1.8)
    for k,t in enumerate(['1.15','1.30','1.50','2.00','inf']):
        v=Fraction(cost[j,reg,t,'Q'],cost[j,reg,t,'P'])
        m=markers[i*10+ii*5+k];near(mid(m,1),Y(float(v)))
        assert (m['items'][0][0]=='re')==(k==4)
tests['8']=dict(ratios=len(markers),upper_limit=1.9)
# Use the calibrated log ticks, including the two middle ticks, to check all times.
ds=page(10).get_drawings()
ax=[[mid(ds[j]) for j in pp]for pp in [[6,8,10,12],[52,54,56,58]]]
for t in ax:
    fit=axis(t[0],t[-1],0,math.log10(180))
    near(t,[fit(math.log10(v)) for v in [1,10,30,180]])
near(np.diff(ax[0]),np.diff(ax[1]))
cases=sorted(series.data('ablation_v4_30')['rows'],key=lambda r:r['runs']['V4']['wall_s'])
series_marks=[ds[19:49]]+[[r for r in ds[65:154] if r['type']=='fs' and r['items'][0][0]==sym]for sym in ['re','c']]
cert=[]
for k,label in enumerate(['V0','V4','V5']):
    t=ax[int(k>0)];fit=axis(t[0],t[-1],0,math.log10(180));n=0
    for row,obj in zip(cases,series_marks[k],strict=True):
        rec=row['runs'][label]
        if rec['certified']:
            near(mid(obj),fit(math.log10(rec['wall_s'])));n+=1
        else:assert mid(obj)>t[-1]
    cert.append(n)
assert cert==[19,30,29]
open_cases=[r for r in series.data('scaling_v4_33')['rows'] if not r['runs']['V4']['certified']]
assert len(open_cases)==8
X=axis(mid(ds[162]),mid(ds[170]),0,160)
gaps=[]
for i,r in enumerate(open_cases):
 values=[]
 for k,v in enumerate(['V4','V5']):
    runs=r['runs'][v]
    assert not runs['certified']
    left,right=[int(runs[t])for t in ['bound','objective']]
    where=171+8*i+4*k
    line,a,b=ds[where:where+3]
    assert (line['dashes']!='[] 0')==bool(k)
    near(vertices(line)[:,0],[X(left),X(right)])
    for mark,x in [(a,left),(b,right)]:
        near(mid(mark),X(x))
        assert mark['items'][0][0]==['re','c'][k] and col(mark,'fill')==['FFFFFF','697E12'][k]
    if k:
        dl,gl,ph=map(float,re.findall(r'\d+(?:\.\d+)?|\.\d+',line['dashes']))
        assert dl>0 and gl>0 and ph==0 and line['lineCap'][0]==0
        assert line['rect'].width>=dl+gl
    values.append([left,right])
 gaps.append(values)
shortest=min((b-a,i)for i,(_, (a,b))in enumerate(gaps))
assert shortest==(2,1) and gaps[1][1]==[59,61]
near(ds[236]['rect'].width,20*ds[183]['rect'].width)
assert ds[236]['dashes']!='[] 0' and ds[157]['dashes']!='[] 0'
time_ticks=[[x,mid(ds[i])] for x,i in zip([1,10,30,180],[52,54,56,58])]
rank_ticks=[[j*5-.5,mid(ds[65-j],1)]for j in range(1,6)]
cols=[]
for j,method in enumerate(['V4','V5']):
 order=sorted((row['runs'][method]['wall_s'],i) for i,row in enumerate(cases)if row['runs'][method]['certified'])
 cols.append(dict(name=method,points=[[x,y] for x,y in order],markers=[ds.index(series_marks[j+1][y])for x,y in order]))
ta10=[dict(name='a certification times by V4 rank (zero based)',x=dict(kind='log',ticks=time_ticks),y=dict(kind='linear',ticks=rank_ticks),series=cols)]
# Independent vertical row pitch. Use the two outer intervals as vertical registration.
bx=[[i*40,mid(ds[162+i*2])]for i in range(5)]
by=[[0,mid(ds[171],1)],[7.47,mid(ds[231],1)]]
segs=[]
for i,pair in enumerate(gaps):
 for j,(lo,hi)in enumerate(pair):
    line=171+8*i+j*4; level=i+.47*j
    segs.append(dict(name=('V4'if not j else 'V5')+' row '+str(i+1),points=[[lo,level],[hi,level]],line=line,markers=[line+1,line+2]))
ta10.append(dict(name='b bounds, row pitch = 1',x=dict(kind='linear',ticks=bx),y=dict(kind='linear',ticks=by),series=segs))
tests['10']=dict(atlas=ta10,certified=cert,mm_per_decade=[(a[1]-a[0])*meta['10']['mm']/art['10']['artwork_bp'][0] for a in ax],bounds=gaps,solid_V4=8,dashed_V5=8,inset=[59,61],magnification=ds[236]['rect'].width/ds[183]['rect'].width)
# Independently match the nominal half-budget instances in the raw record archive.
def key(r):return (r['graphml_sha256'],r['od_sha256'],r['costs_sha256'],r['spec']['radius'])
def index(r):return (key(r),r['budget']['ratio'],r['budget']['value'])
main={key(r):r for r in series.data('exp1_mincost')['rows']}
a,b=[{index(r):r for r in series.data('exp2_maxcov_'+w)['rows']} for w in ['equal','gravity']]
assert a.keys()==b.keys() and len(a)==80
groups=[[],[]]
for name in a:
 if name[1]!=.5:continue
 x=main[name[0]]['runs']
 valid=int(x['PACE-Opt']['objective']==x['Hub-Opt']['objective'])
 vals=[]
 for m in [a,b]:
    rr=m[name]['runs'];cost=rr['PACE-Opt']['objective'];covered=rr['Hub-Opt']['physical_replay']['coverage']
    vals.append(Fraction(100*(cost-covered),cost))
 groups[valid].append(max(vals))
ds=page('S1').get_drawings()
xt=[[5*i,mid(ds[114+i])]for i in range(8)]
yt=[[25*i,mid(ds[122+2*i],1)]for i in range(5)]
X=axis(xt[0][1],xt[-1][1],0,35);Y=axis(yt[0][1],yt[-1][1],0,100)
lines=[];tail=[]
for j,(subset,p)in enumerate(zip(groups,[131,136],strict=True)):
 def count(v):return sum(x>v for x in subset)
 def rate(v):return count(v)*100/len(subset)
 assert (count(0),len(subset))==[(29,33),(7,27)][j]
 tail.append([count(z)for z in [25,30,35]])
 line=[[0,rate(0)]]
 for val in sorted(set(subset)-{0}):
    line.extend([[float(val),line[-1][1]],[float(val),rate(val)]])
 line.append([35,0])
 near(vertices(ds[p]),[[X(x),Y(y)]for x,y in line])
 lines.append(dict(name=['different','equal'][j],line=p,points=line))
tests['S1']=dict(denominators=list(map(len,groups)),exceed_25_30_35=tail,exact_step_paths=[dict(name='b',x=dict(kind='linear',ticks=xt),y=dict(kind='linear',ticks=yt),series=lines)])

print(json.dumps(dict(figures=art,tests=tests,readback_max_delta=max(err),readback_checks=len(err)),ensure_ascii=False,indent=2))
