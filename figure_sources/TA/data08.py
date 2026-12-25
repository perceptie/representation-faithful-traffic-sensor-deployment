"""Plan ordering uses exact ratios. The two studies have separate selection rules."""
from fractions import Fraction
import csv
from pathlib import Path
def rows(tag):
    with open('data/'+tag+'.csv') as z:
        for r in csv.DictReader(z):
            yield {k:int(v) if v.isnumeric() else v for k,v in r.items()}
raw=list(rows('plans'))
def ratio(r):return Fraction(r['initial'],r['physical'])
def ident(r):return r['city'],r['pattern'],r['operation'],r['radius']
assert len({ident(t)for t in raw})==len(raw)==100
groups=[]
labels=['Lower','Equal','Higher','Nearest','Both ends','Edge drop']
for op in ('absorb','nearest','both','edge'):
    li=sorted([r for r in raw if r['operation']==op],key=lambda r:(ratio(r),r['misses'],r['initial'],r['final'],ident(r)))
    if op=='absorb':
        groups.extend([[r for r in li if (ratio(r)>1)-(ratio(r)<1)==k] for k in (-1,0,1)])
        assert len(li)==40 and len(set((ratio(s),s['misses'])for s in li))==36
    else:groups.append(li)
covered=[sum(r['misses']>0 for r in g) for g in groups]
assert [len(g)for g in groups]==[10,7,23,10,10,40] and covered==[10,4,21,10,10,0]
assert sum(r['misses']for g in groups[:3]for r in g)==516
assert [sum(r['misses']for r in g)for g in groups[3:]]==[195,219,0]
segments=[(0,40.5),(40.5,68.85),(68.85,162),(172,212.5),(222.5,263),(273,374)]
defs=[]
def macro(s,v): defs.append('\\def\\'+s+'{'+v+'}')
maps=[];plots=[];strips=[]
for i,((l,u),g,label) in enumerate(zip(segments,groups,labels)):
    color=['olive','lead','navy','olive','olive','lead'][i]
    title='{}/{}'.format(covered[i],len(g))
    strips.append(f'{l}/{u}/{(l+u)/2}/{label}/{{{title}}}/{color}/{i}')
    for j,r in enumerate(g):
        x=l+(j+.5)*(u-l)/len(g)
        assert 0<ratio(r)<2.5 and r['misses'] in range(26)
        plots.append(f"{x:.6f}/{float(ratio(r)):.9f}/{r['misses']}/{color}/{i}")
        maps.append([len(maps)+1,label,*ident(r),r['initial'],r['physical'],r['misses'],r['final']])
with open('order.dat','w',newline='')as f:
    out=csv.writer(f);out.writerow('column class city pattern operation radius initial physical misses final'.split())
    out.writerows(maps)
macro('groupsTA',','.join(strips));macro('priceTA',','.join(plots))
ties=list(rows('ties'))
change=lambda r:r['cost_s4']-r['cost_s2']
mt=lambda r:r['miss_s4']-r['miss_s2']
assert len(ties)==30 and len({ident({**t,'radius':0})for t in ties})==30
assert sum(mt(t)!=0 for t in ties)==6 and not any(mt(t)and not change(t)for t in ties)
vis=sorted([t for t in ties if change(t)],key=lambda t:(change(t),mt(t),t['city']))
assert len(vis)==9
k=[]
for i,t in enumerate(vis):
    name=t['city'][:3]+' '+t['pattern'][0]+' '+t['operation'][0].upper()
    a,b,c,d=[t[v]for v in ['miss_s2','miss_s4','cost_s2','cost_s4']]
    col='navy' if c<d else 'olive'
    assert -5<=change(t)<=3
    k.append(f'{i+1}/{name}/{a}/{b}/{c}/{d}/{change(t)}/{col}')
macro('tiedTA',','.join(k))
Path('plans.tex').write_text('\n'.join(defs)+'\n')
