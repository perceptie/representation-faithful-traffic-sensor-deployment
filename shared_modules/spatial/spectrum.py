"""Anonymous road-graph experiments. The frozen package and Round 1 are read-only."""
from bisect import bisect_left
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import sys

OUT = Path(__file__).resolve().parent
ROUND1 = OUT.parent / "probe1_quotient"
sys.path.insert(0, str(ROUND1))
from probe_common import (CITIES, RADII, ROOT, SEED, Graph, bounded, clusters, digest,
                          filehash, leaks, physical, protect_endpoints, road, settings)
from pace_opt.abstract_graph import blocked_ports, connected
from pace_opt.pp_kernel import _remap


def save(name, value):
    target = OUT / "json" / (name + ".json")
    target.parent.mkdir(exist_ok=True)
    temp = target.with_suffix(".part")
    temp.write_text(json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n")
    temp.replace(target)


def nearest(net, rd, offset):
    i = bisect_left(rd.cumulative, offset)
    a, b = rd.coords[i-1:i+1]
    f = (offset-rd.cumulative[i-1]) / (rd.cumulative[i]-rd.cumulative[i-1])
    p = tuple(x + f*(y-x) for x, y in zip(a, b))
    du, dv = (math.dist(p, net.nodes[v]) for v in (rd.u, rd.v))
    tie = abs(du-dv) <= 1e-8
    return (min(rd.u, rd.v) if tie else rd.u if du < dv else rd.v), tie


def construct(net, sites, kind, radius, mapping):
    n = max(mapping) + 1
    groups = [set() for _ in sites.sites]
    chains = [[] for _ in net.roads]
    retained = absorbed = ties = 0
    collapse = [radius > 0 and mapping[rd.u] == mapping[rd.v] for rd in net.roads]
    for a, site in enumerate(sites.sites):
        for rid, offset in site.ports:
            rd = net.roads[rid]
            if kind == "nearest":
                v, tie = nearest(net, rd, offset)
                groups[a].add(v)
                ties += tie
            elif kind == "both":
                groups[a].update((rd.u, rd.v))
            elif collapse[rid]:
                groups[a].add(mapping[rd.u])
                absorbed += 1
            else:
                groups[a].add(n+retained)
                chains[rid].append((offset,n+retained))
                retained += 1
    edges = []
    for rid, rd in enumerate(net.roads):
        if collapse[rid]:
            continue
        chain = [mapping[rd.u], *(p for _, p in sorted(chains[rid])), mapping[rd.v]]
        for direction in sorted(rd.directions):
            seq = chain if direction == 1 else chain[::-1]
            edges.extend(zip(seq, seq[1:]))
    graph = Graph.create(n+retained, edges, groups)
    return graph, dict(clusters=n, road_vertices=len(mapping), collapsed_roads=sum(collapse),
                       original_self_loops=sum(rd.u == rd.v for rd in net.roads),
                       retained_ports=retained, absorbed_ports=absorbed, tied_nearest=ties)


def bypass(g, qs):
    # One-way source and sink copies cannot be visited in transit by another query.
    sources = sorted({s for s,t,w in qs})
    sinks = sorted({t for s,t,w in qs})
    n = len(g.adj)
    src = {s:n+i for i,s in enumerate(sources)}
    dst = {t:n+len(src)+i for i,t in enumerate(sinks)}
    edges = list(g.edges())
    edges.extend((copy,v) for s,copy in src.items() for v in g.adj[s])
    edges.extend((v,copy) for t,copy in dst.items() for v in g.rev[t])
    edges.extend((src[s],dst[t]) for s in src for t in dst if s == t or t in g.adj[s])
    return Graph.create(n+len(src)+len(dst), edges, g.site_ports), [(src[s],dst[t],w) for s,t,w in qs]


def replay_exempt(g, qs, plan):
    block = blocked_ports(g, plan)
    escaped = []
    for i,(s,t,_) in enumerate(qs):
        bs,bt = block[s],block[t]
        block[s] = block[t] = 0
        if connected(g,s,t,block):
            escaped.append(i)
        block[s],block[t] = bs,bt
    return escaped


@lru_cache(maxsize=3)
def mapped_graph(city, kind, radius):
    g, sites = physical(city,20)
    net = road(city)
    mapping = clusters(net.nodes,radius) if radius else tuple(range(g.nroad))
    coarse, stats = construct(net, sites, kind, radius, mapping)
    if kind == "absorb" and not radius:
        assert coarse.adj == g.adj and coarse.site_ports == g.site_ports
    if radius:
        edge = reference(city,radius,"Esc")
        assert (stats["clusters"],stats["collapsed_roads"],stats["absorbed_ports"]) == tuple(
            edge["geometry"][k] for k in ("clusters","collapsed_roads","lost_ports"))
    return coarse,mapping,stats


def reference(city, radius, regime):
    return json.loads((ROUND1/"json"/f"spatial_{city}_{radius}_edge_{regime}.json").read_text())


def experiment(city,kind,radius,regime,solve):
    g,_ = physical(city,20)
    v,mapping,stats = mapped_graph(city,kind,radius)
    qs,costs,base = settings(city,regime,"Hetero")
    mapped = [(mapping[s],mapping[t],w) for s,t,w in qs]
    strict = kind == "absorb"
    model,mq = (bypass if strict else protect_endpoints)(v,mapped)
    # A surviving path even after selecting all sites is a direct infeasibility certificate.
    all_sites = list(range(len(costs)))
    unconditional = leaks(model,mq,all_sites)
    assert unconditional == (replay_exempt if strict else leaks)(v,mapped,all_sites)
    if unconditional:
        result,plan = dict(status="infeasible",objective=None,lb=None,optimal=None,seconds=0),None
    else:
        result,plan = solve(model,mq,costs)
    row = dict(city=city,kind=kind,R=radius,regime=regime,endpoint="exempt" if strict else "inclusive",
               geometry=stats,baseline=base,shape=[len(v.adj),v.arcs],solve=result,
               drawn_queries=len(qs),same_cluster=sum(s==t for s,t,w in mapped),
               unavoidable_under_all_sites=len(unconditional))
    if plan is not None:
        physical_misses = leaks(g,qs,plan)
        inclusive = leaks(v,mapped,plan)
        exempt = replay_exempt(v,mapped,plan)
        assert not (exempt if strict else inclusive) and set(inclusive) <= set(exempt)
        assert sum(costs[a] for a in plan) == result["objective"]
        row.update(selected_sha256=digest(sorted(plan)),leaks=len(physical_misses),
                   inclusive_coarse_uncovered=len(inclusive),exempt_coarse_uncovered=len(exempt),
                   endpoint_dependent_false_secure=len(set(physical_misses) & (set(exempt)-set(inclusive))),
                   exempt_false_secure=len(set(physical_misses)-set(exempt)))
        if physical_misses:
            block = blocked_ports(g,plan)
            residual,ix = _remap(g,domain=[i for i,b in enumerate(block) if not b])
            rq = [(ix[qs[i][0]],ix[qs[i][1]],qs[i][2]) for i in physical_misses]
            repair,add = solve(residual,rq,costs)
            if add is not None:
                shared = set(plan).intersection(add)
                assert not shared or repair["status"] != "optimal"
                add = sorted(set(add)-set(plan))
                repair["objective"] = sum(costs[a] for a in add)
                assert not leaks(g,qs,[*plan,*add])
            repair["verified"] = add is not None
            if add is not None:
                repair["add_sha256"] = digest(sorted(add))
        else:
            repair = dict(status="optimal",optimal=0,lb=0,objective=0,seconds=0,verified=True)
        cost = result["objective"]
        lo = max(repair["lb"] or 0, base["zP"]-cost)
        hi = min(base["zP"], repair["objective"] if repair["objective"] is not None else base["zP"])
        assert lo <= hi
        row.update(repair=repair,repair_interval=[lo,hi],net_interval=[cost+lo,cost+hi])
    return row
