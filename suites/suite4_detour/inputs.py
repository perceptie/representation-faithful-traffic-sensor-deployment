"""Prepare length-weighted copies of the five frozen representations in the suite directory."""
import hashlib
import json
import math
import os
from pathlib import Path
import pickle
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache

HERE = Path(__file__).resolve().parent
WORK = HERE
BASE = Path(os.environ.get("PACE_BASE") or HERE.parents[1]).resolve()
sys.path.insert(0, str(BASE))
from shared_modules.quotient.probe_common import physical, road, clusters, coarse, digest, CITIES, SEED
from shared_modules.spatial.spectrum import nearest, construct
from pace_opt.abstract_graph import hub_graph
from pace_opt.workloads import costs_for, sample_grid

SPATIAL_MATRIX = BASE / "results/suite2_spatial/spatial_matrix_v4.json"
# Suite 4 representation -> Suite 2 operator, consolidation radius, endpoint rule.
SPATIAL_CASES = {
    "edge": ("edge", 20, "inclusive"),
    "absorb": ("absorb", 20, "exempt"),
    "snap": ("nearest", 0, "inclusive"),
}

@lru_cache(maxsize=1)
def _spatial_matrix():
    raw = SPATIAL_MATRIX.read_bytes()
    matrix = json.loads(raw)
    assert (matrix["seed"], matrix["costs"], matrix["footprint_radius_m"],
            matrix["od_per_workload"]) == (SEED, "Hetero", 20, 25)
    return matrix, hashlib.sha256(raw).hexdigest()

def spatial_row(city, work, representation):
    """Locate a unique published case, retaining each operator's actual plan."""
    matrix, source_hash = _spatial_matrix()
    kind, radius, endpoint = SPATIAL_CASES[representation]
    row, = (r for r in matrix["rows"]
            if (r["city"], r["regime"], r["kind"], r["R"]) == (city, work, kind, radius))
    assert (row["r"], row["cost"], row["queries"], row["endpoint"]) == (20, "Hetero", 25, endpoint)
    assert row["baseline_id"] == f"{city}_{work}"
    base = matrix["baselines"][row["baseline_id"]]
    assert all(base[k] == v for k, v in row["baseline"].items())
    selected = row["selected_sites"]
    assert selected == sorted(set(selected)) and all(0 <= a < base["sites"] for a in selected)
    assert digest(selected) == row["plan_sha256"]
    return row, source_hash

def write(p, obj):
    tmp = p.with_suffix(".part")
    tmp.write_text(json.dumps(obj, sort_keys=True, indent=2, allow_nan=False)+"\n")
    tmp.replace(p)

def weighted(net, sites, mapping, kind):
    n = max(mapping)+1
    groups = [set() for _ in sites.sites]
    chains = [[] for _ in net.roads]
    for a, site in enumerate(sites.sites):
        for rid, offset in site.ports:
            rd = net.roads[rid]
            if kind == "snap":
                groups[a].add(nearest(net,rd,offset)[0])
            elif kind in ("edge","absorb") and mapping[rd.u] == mapping[rd.v]:
                if kind == "absorb":
                    groups[a].add(mapping[rd.u])
            else:
                groups[a].add(n)
                chains[rid].append((offset,n))
                n+=1
    adj = [dict() for _ in range(n)]
    max_err=0.; min_m=math.inf; count=Counter(); max_round=0
    for rd, ports in zip(net.roads, chains):
        u,v=mapping[rd.u],mapping[rd.v]
        if kind in ("absorb","edge") and u==v:
            count["collapsed_roads"]+=1
            continue
        chain=sorted(ports)
        nodes=[u,*(p for d,p in chain),v]
        offs=[0.,*(d for d,p in chain),rd.length]
        pieces=[b-a for a,b in zip(offs,offs[1:])]
        err=abs(math.fsum(pieces)-rd.length)
        assert err <= max(1e-12,2*math.ulp(rd.length))
        max_err=max(max_err,err)
        lens=[round(m*1000) for m in pieces]
        delta=sum(lens)-round(rd.length*1000)
        max_round=max(max_round,abs(delta))
        count["road_with_mm_rounding_difference"]+=int(delta!=0)
        for x,y,m,w in zip(nodes,nodes[1:],pieces,lens):
            if x==y:
                count["irrelevant_selfloop_segments"]+=1
                continue
            assert m>0 and w>=0
            min_m=min(min_m,m)
            count["submillimeter_rounded_zero"]+=int(w==0)
            for src,dst in ((x,y) if k==1 else (y,x) for k in rd.directions):
                adj[src][dst]=min(w,adj[src].get(dst,w))
    return [tuple(sorted(r.items())) for r in adj], [tuple(sorted(g)) for g in groups], dict(count,max_float_reconstruction_error_m=max_err,minimum_raw_subsegment_m=min_m,max_whole_road_rounding_difference_mm=max_round)

def materialize(city):
    net=road(city)
    g,sites=physical(city,20)
    ident=tuple(range(g.nroad))
    cl=clusters(net.nodes,20)
    expected={k:(coarse(net,sites,cl,"edge")[0] if k=="edge" else construct(net,sites,kind,r,mp)[0]) for k,kind,r,mp in [("edge","edge",20,cl),("absorb","absorb",20,cl),("snap","nearest",0,ident)]}
    expected.update(P=g,Q=hub_graph(g))
    refs=json.loads((BASE/"suites/suite3_reliability/city_screen.json").read_text())["rows"]
    inputs={}
    for work in ("Prox","Esc"):
        qs=sample_grid(g,work,25,SEED)
        costs=costs_for(g,"Hetero",SEED)
        ref=spatial_row(city,work,"edge")[0]["baseline"]
        assert digest(qs)==ref["cohort_sha256"] and digest(costs)==ref["costs_sha256"]
        inputs[work]={"qs":qs,"costs":costs,"OD_sha256":digest(qs),"costs_sha256":digest(costs),"legacy":ref}
    rel=next(r for r in refs if (r["city"],r["radius"],r["regime"])==(city,20,"Esc"))
    weights=[(3,5,7)[int.from_bytes(hashlib.sha256(f"read:{SEED}:{a}".encode()).digest(),"big")%3] for a in range(len(sites.sites))]
    assert digest(weights)==rel["score_sha256"] and rel["OD_sha256"]==inputs["Esc"]["OD_sha256"] and digest([1]*len(weights))==rel["costs_sha256"]
    meta={"city":city,"graphml_sha256":rel["graphml_sha256"],"UTM":net.projection,"rel_input":rel,"geometry":{}}
    for kind,mp in [("P",ident),("Q",ident),("edge",cl),("absorb",cl),("snap",ident)]:
        adj,groups,report=weighted(net,sites,mp,kind)
        if kind=="Q":
            adj=[dict(r) for r in adj]
            for a,ports in enumerate(groups):
                h=len(adj)
                adj.append({v:0 for v in ports})
                for v in ports:
                    adj[v][h]=0
                groups[a]=(*ports,h)
            adj=[tuple(sorted(r.items())) for r in adj]
        ref=expected[kind]
        assert tuple(tuple(v for v,l in row) for row in adj)==ref.adj
        assert tuple(groups)==ref.site_ports
        meta["geometry"][kind]=dict(report,vertices=len(adj),arcs=ref.arcs,sites=len(groups),frozen_topology_and_owners_equal=True)
        with (WORK/"cache"/f"{city}_{kind}.pkl").open("wb") as f:
            pickle.dump((adj,ref.labels,groups,mp),f,protocol=5)
    with (WORK/"cache"/f"{city}_inputs.pkl").open("wb") as f:
        pickle.dump((inputs,weights,meta),f,protocol=5)
    write(WORK/"cache"/f"{city}.json",meta)
    return city

if __name__=="__main__":
    (WORK/"cache").mkdir(exist_ok=True)
    with ProcessPoolExecutor(5) as pool:
        for city in pool.map(materialize,CITIES):
            print(city,flush=True)

