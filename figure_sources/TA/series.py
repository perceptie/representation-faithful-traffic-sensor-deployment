"""Read and check only the archived optimum, recourse, replay and timing records."""
from pathlib import Path
from fractions import Fraction as Fr
from statistics import median
from collections import Counter,defaultdict
import re,math,numpy as np,itertools,functools,json,hashlib,zipfile
ARCH=Path(__file__).parent/'data/records.zip'
cities=['Winterswijk','Manhattan','Amsterdam','Utrecht','Rotterdam']
def raw(file):
 with zipfile.ZipFile(ARCH)as z:return z.read(file)
@functools.lru_cache(6)
def data(key):
 with zipfile.ZipFile(ARCH)as z:
  p,=[s for s in z.namelist() if re.match('results/[^/]+/'+key+'[^/]*[.]json$',s)]
  return json.loads(z.read(p))
def portfolios():
 emp={c:[] for c in cities}
 pool=np.zeros(2)
 for r in data('exp1_mincost')['rows']:
  p,q=(r["runs"][k]["objective"]for k in ("PACE-Opt","Hub-Opt"))
  v=r["recourse"]["v_P"]
  assert p<=v<=q and r["jointly_certified"]and r["recourse"]["status"]=='optimal'
  kind=0 if p==q else 1 if v==p else 3 if v==q else 2
  emp[r["spec"]["city"]].append((kind,100*(q-p)/p,100*(v-p)/p))
  pool+=q-p,v-p
 for seq in emp.values(): seq.sort();assert len(seq)==18
 classes=[[r for k in cities for r in emp[k] if r[0]==j]for j in range(4)]
 assert [len(g)for g in classes]==[39,9,22,20]and list(pool)==[354,250]
 return emp,classes
def matched():
 def key(r):return (r['graphml_sha256'],r['od_sha256'],r['costs_sha256'],r['spec']['radius'])
 def inst(r):return (key(r),r['budget']['ratio'],r['budget']['value'])
 main={key(r):r for r in data("exp1_mincost")["rows"]}
 a,b=({inst(r):r for r in data("exp2_maxcov_"+w)["rows"]}for w in ["equal","gravity"])
 assert len(main)==90 and len(a)==80 and a.keys()==b.keys()
 for k in sorted(a):
  t=main[k[0]]
  p,q=(t["runs"][s]["objective"]for s in ("PACE-Opt","Hub-Opt"))
  assert t['jointly_certified'] and p<=q and a[k]['budget']==b[k]['budget'] and a[k]['spec']==b[k]['spec']
  xy=[]
  for r in [a[k],b[k]]:
   assert r['jointly_certified']and r['budget']['z_P_ref']==p
   hub=r['runs']['Hub-Opt'];op=r['runs']['PACE-Opt']['objective']
   v=hub['physical_replay']['coverage']
   assert op>=v>=hub["objective"] and r["coverage_loss"]==op-v
   xy.append(100*(op-v)/op)
  yield (*xy,k[1],p==q)
caps=['1.15','1.30','1.50','2.00','inf']
def costs():
 rows=data('detour_matrix')['rows']
 v={(r['city'],r['workload'].split('-')[0],r['theta'],r['representation']):r['solve']['optimal'] for r in rows if r['representation']in('P','Q')and r['solve']['status']=='optimal'}
 assert len(v)==100
 pool={(c,g):[(v[c,g,t,'Q'],v[c,g,t,'P'])for t in caps]for c in cities for g in ['Esc','Prox']}
 assert all(1<=a/b<=1.8 for seq in pool.values()for a,b in seq)
 assert pool['Rotterdam','Prox'][:3]==[(47,28),(60,34),(71,51)]
 return pool
def run_bounds():
 trials=data('ablation_v4_30')['rows']
 scaling=data('scaling_v4_33')['rows']
 assert len(trials)==30 and len(scaling)==33
 res=[]
 for r in sorted(trials,key=lambda x:x['runs']['V4']['wall_s']):
  row=r['runs']
  t=[row[k]['wall_s']if row[k]['certified']else None for k in ('V0','V4','V5')]
  if t[2]is None:
   assert r['spec']['city']=='Manhattan' and r['spec']['regime']=='Unif'
   assert row['V4']['objective']==row['V5']['bound']==33 and row['V5']['objective']==36
  assert all(v==None or .5<v<180 for v in t)
  res.append(t)
 assert [sum(t[i]is not None for t in res)for i in range(3)]==[19,30,29]
 assert sum(y<z for _,z,y in res if y)!=0 and sum(y<z for _,z,y in res if y is not None)==23
 pairs=[]
 for r in scaling:
  s=r['spec']
  a,b=[r['runs'][k]for k in ['V4','V5']]
  assert a['certified']==b['certified']
  if a['certified']:continue
  tag=s['city'][:3]+' '+str(s['queries']) if s['city']!='Grid'else 'Grid '+('ports '+str(s['avg_ports'])if s['regime']=='Prox'else 'side '+str(s['grid_n']))
  a0,a1,b0,b1=[int(h[k])for h in (a,b)for k in ('bound','objective')]
  assert (a0,a1,b0,b1)==(a['bound'],a['objective'],b['bound'],b['objective'])
  assert 0<b1-b0<a1-a0 and b1<a1<=165
  pairs.append((tag,a0,a1,b0,b1))
 assert len(pairs)==8 and pairs[0]==('Utr 100',70,114,68,73)
 return res,pairs
