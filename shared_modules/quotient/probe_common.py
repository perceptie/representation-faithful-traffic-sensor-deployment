"""Round-1 probe. Physical graph inputs and site definitions come from the frozen PACE package."""
import hashlib
import json
import os
from functools import lru_cache
from pathlib import Path
from collections import defaultdict
from math import floor

from pace_opt.abstract_graph import Graph, blocked_ports, connected, reach_mask
from pace_opt.pp_kernel import tarjan, _remap
from pace_opt.port_graph import generate_sites, read_graphml
from pilot_five_cities import _aggregate_topology
from pilot_full_cities import ROOT, bounded
from pace_opt.workloads import costs_for, sample_grid
from production_evidence import digest

OUT = Path(__file__).resolve().parent
RESULT = OUT / "json"
SEED = 20261130
REGIMES = (("Esc", "Hetero"), ("Prox", "Hetero"), ("Unif", "Unit"))
CITIES = ("Winterswijk", "Manhattan", "Amsterdam", "Utrecht", "Rotterdam")
RADII = (15, 20, 30, 50)


def save(name, data):
    RESULT.mkdir(exist_ok=True)
    dst = RESULT / (name + ".json")
    tmp = dst.with_suffix(".part")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    tmp.replace(dst)


def filehash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@lru_cache(maxsize=1)
def road(city):
    entry = json.loads((ROOT / "data/cities/manifest.json").read_text())["cities"][city]
    src = ROOT / "data/cities" / entry["filename"]
    assert filehash(src) == entry["sha256"]
    return read_graphml(src)


@lru_cache(maxsize=1)
def physical(city, radius):
    net = road(city)
    sites = generate_sites(net, radius_m=radius, mode="full_road")
    g = _aggregate_topology(net, sites)
    assert not any(v < g.nroad for u in range(g.nroad) for v in g.adj[u])
    return g, sites


def private(g, domain=None):
    """Only the unlabelled forward closure of own ports can lie on their private return walks."""
    mask = None if domain is None else set(domain)
    portblocks, safe, partial, counts = [], [], [], []
    for a, group in enumerate(g.site_ports):
        ps = tuple(p for p in group if mask is None or p in mask)
        if len(ps) < 2:
            counts.append(len(ps))
            continue
        seen = set(ps)
        stack = list(ps)
        while stack:
            for v in g.adj[stack.pop()]:
                if v not in seen and (mask is None or v in mask) and not g.labels[v]:
                    seen.add(v)
                    stack.append(v)
        comps = [tuple(v for v in c if g.labels[v]) for c in tarjan(g.adj, seen)]
        parts = [c for c in comps if c]
        counts.append(len(parts))
        merges = [c for c in parts if len(c) > 1]
        portblocks.extend(merges)
        if len(parts) == 1:
            safe.append(ps)
        elif merges:
            partial.append(a)
    unlab = (v for v in (range(len(g.adj)) if mask is None else mask) if not g.labels[v])
    emptyblocks = [c for c in tarjan(g.adj, unlab) if len(c) > 1]
    return portblocks, safe, partial, counts, emptyblocks


def clusters(xy, radius):
    parent = list(range(len(xy)))
    cells = defaultdict(list)
    def root(u):
        while u != parent[u]:
            parent[u] = parent[parent[u]]
            u = parent[u]
        return u
    for u, (x, y) in enumerate(xy):
        i, j = floor(x/radius), floor(y/radius)
        for ci in range(i-1, i+2):
            for cj in range(j-1, j+2):
                for v in cells.get((ci, cj), ()):
                    xx, yy = xy[v]
                    if (xx-x)**2 + (yy-y)**2 <= radius**2:
                        parent[root(u)] = root(v)
        cells[i, j].append(u)
    ids = {}
    return tuple(ids.setdefault(root(v), len(ids)) for v in range(len(xy)))


def coarse(net, sites, cluster, sem):
    """Edge-drop retains ordered inter-cluster ports. Vertex marks both ends of every footprint road."""
    n = max(cluster) + 1
    groups = [set() for _ in sites.sites]
    chains = [[] for _ in net.roads]
    next_id = n
    dropped = 0
    for a, site in enumerate(sites.sites):
        for rid, offset in site.ports:
            rd = net.roads[rid]
            u, v = cluster[rd.u], cluster[rd.v]
            if sem == "vertex":
                groups[a].update((u, v))
            elif u != v:
                groups[a].add(next_id)
                chains[rid].append((offset, next_id))
                next_id += 1
            else:
                dropped += 1
    edges = []
    for rd, chain in zip(net.roads, chains):
        u, v = cluster[rd.u], cluster[rd.v]
        if u == v:
            continue
        nodes = [u, *(p for _,p in sorted(chain)), v]
        if 1 in rd.directions:
            edges.extend(zip(nodes, nodes[1:]))
        if -1 in rd.directions:
            edges.extend(zip(nodes[:0:-1], nodes[-2::-1]))
    return Graph.create(next_id, edges, groups), dict(road_vertices=len(cluster), clusters=n,
        collapsed_roads=sum(cluster[rd.u] == cluster[rd.v] for rd in net.roads),
        lost_ports=dropped, inactive_sites=sum(not p for p in groups))


def protect_endpoints(g, qs):
    """One-way protected terminals preserve interception at monitored origins/destinations."""
    sources = sorted({s for s,_,_ in qs})
    sinks = sorted({t for _,t,_ in qs})
    n = len(g.adj)
    src = {s:n+i for i,s in enumerate(sources)}
    dst = {t:n+len(src)+i for i,t in enumerate(sinks)}
    edges = list(g.edges()) + [(i,s) for s,i in src.items()] + list(dst.items())
    return Graph.create(n+len(src)+len(dst), edges, g.site_ports), [(src[s],dst[t],w) for s,t,w in qs]


@lru_cache(maxsize=15)
def settings(city, regime, cost):
    g,_ = physical(city, 20)
    qs, costs = sample_grid(g, regime, 25, SEED), costs_for(g, cost, SEED)
    archive = ROOT / "results/production/exp1_mincost.json"
    rows = json.loads(archive.read_text())["rows"]
    row, = [r for r in rows if (r["spec"]["city"], r["spec"]["regime"], r["spec"]["cost"],
        r["spec"]["seed"], r["spec"]["radius"], r["spec"]["queries"]) == (city, regime, cost, SEED, 20, 25)]
    assert row["query_hashes"]["min_cost"] == digest(qs) and row["costs_sha256"] == digest(costs)
    p,q = (row["runs"]["min_cost"][m] for m in ("PACE-Opt","Hub-Opt"))
    zp = row["min_reference"]["z_P"]
    assert zp is not None and q["status"] == "optimal" and q["physical_replay"]["covered"] == 25
    assert row["topology"]["P_arcs"] == g.arcs and row["topology"]["P_vertices"] == len(g.adj)
    base = dict(zP=zp,zQ=q["optimal_value"],Q_physical_leaks=25-q["physical_replay"]["covered"],
                physical_bounds=[row["min_reference"]["physical_lower_bound"],row["min_reference"]["best_physical_feasible"]],
                P_method_status=p["status"], cohort_sha256=digest(qs), costs_sha256=digest(costs),
                baseline_file_sha256=filehash(archive))
    return qs,costs,base


def solve(g, qs, costs):
    r, plan = bounded("PACE-Opt", g, g, qs, costs, "min_cost", None, 45)
    if r["status"] not in ("optimal","infeasible","time_limit"):
        raise ValueError(r["status"])
    if r["status"] == "optimal":
        assert r.get("certified_gap") == 0 and plan is not None
    return dict(status=r["status"], objective=r.get("objective"), lb=r.get("bound"),
                optimal=r.get("optimal_value"), seconds=r["wall_s"]), plan


def leaks(g, qs, plan):
    block = blocked_ports(g, plan)
    return [i for i,(s,t,_) in enumerate(qs) if connected(g, s, t, block)]


def repair(g, qs, costs, plan, escaped):
    if not escaped:
        return dict(status="optimal", optimal=0, objective=0, lb=0, seconds=0, verified=True)
    block = blocked_ports(g, plan)
    residual, ix = _remap(g, domain=[v for v,blocked in enumerate(block) if not blocked])
    rq = [(ix[qs[i][0]],ix[qs[i][1]],qs[i][2]) for i in escaped]
    r, added = solve(residual, rq, costs)
    if added is not None:
        assert set(plan).isdisjoint(added) and not leaks(g, qs, list(plan)+list(added))
    r["verified"] = added is not None
    return r

