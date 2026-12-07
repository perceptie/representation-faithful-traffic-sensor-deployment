"""Independent reachability checks and the two-road Figure 1 detail."""
from bisect import bisect_left
from collections import deque
import fcntl
import hashlib
import json

from pace_opt.abstract_graph import path
from pace_opt.port_graph import read_graphml, generate_sites
from pace_opt.provenance import save_report


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def closure(graph, source, blocked):
    seen = {source}
    queue = deque([source])
    while queue:
        for v in graph.adj[queue.popleft()]:
            if v not in blocked and v not in seen:
                seen.add(v)
                queue.append(v)
    return seen


def replay(graph, queries, costs, plan):
    if len(set(plan)) != len(plan) or any(not 0 <= a < len(costs) for a in plan):
        raise ValueError("Invalid selected sites")
    blocked = {p for a in plan for p in graph.site_ports[a]}
    by_source = {}
    for s, t, w in queries:
        by_source.setdefault(s, []).append((t, w))
    weight = 0
    hits = 0
    for source, targets in by_source.items():
        seen = closure(graph, source, blocked)
        for t, w in targets:
            if t not in seen:
                hits += 1
                weight += w
    return dict(n_selected=len(plan), cost=sum(costs[a] for a in plan), covered=hits,
                coverage=weight, queries=len(queries), plan_sha256=digest(sorted(plan)))


def anonymous_sets(sets):
    # Publish membership and overlaps in case-local role order. Equal-role members are interchangeable.
    members = sorted(set().union(*sets.values()), key=lambda a: tuple(a in s for s in sets.values()))
    return {k: [i+1 for i, a in enumerate(members) if a in s] for k, s in sets.items()}


def point_at(road, offset):
    i = min(len(road.coords)-1, max(1, bisect_left(road.cumulative, offset)))
    d = road.cumulative[i] - road.cumulative[i-1]
    f = (offset-road.cumulative[i-1])/d if d else 0
    return [x+f*(y-x) for x,y in zip(road.coords[i-1], road.coords[i])]


def figure_candidate(root, state, case, row, g, h, qs, costs, plans, sets):
    if case.part not in ("1", "3a") or case.grid_n:
        return
    z_p, z_q = row["min_reference"]["z_P"], row["min_reference"]["z_Q"]
    rec = row["recourse"]
    if z_p is None or z_q is None or z_q <= z_p or not (sets["E"] or rec["delta_subst"] > 0):
        return
    score = [int(rec["delta_subst"] > 0 and bool(sets["E"])), z_q-z_p,
             rec["delta_subst"], len(sets["E"])]
    file = state / "figure_candidate.json"
    with (state/"figure.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if file.exists():
            old = json.loads(file.read_text())
            if (old["selection_score"], old["case_id"]) >= (score, case.key):
                return
        phys = set(plans["physical"])
        blocked = {p for a in phys for p in g.site_ports[a]}
        candidates = []
        for i, (s, t, _) in enumerate(qs):
            walk = path(h, s, t, phys)
            if walk:
                candidates.append((len(walk), i, walk))
        if not candidates:
            raise AssertionError("Strict price gap lacks a hub-only path")
        _, i, walk = min(candidates)
        s, t, _ = qs[i]
        reach = closure(g, s, blocked)
        if t in reach:
            raise AssertionError("Invalid physical closure")
        hub_steps = [j for j,v in enumerate(walk) if v >= len(g.adj)]
        j = hub_steps[0]
        a = walk[j] - len(g.adj)
        if a in phys or not all(v in g.site_ports[a] for v in (walk[j-1], walk[j+1])):
            raise AssertionError("Invalid artificial transfer")
        manifest = json.loads((root/"data/cities/manifest.json").read_text())["cities"][case.city]
        road = read_graphml(root/"data/cities"/manifest["filename"])
        sites = generate_sites(road, case.radius, mode="full_road").sites
        detail = []
        for v in (walk[j-1], walk[j+1]):
            rid, offset = sites[a].ports[g.site_ports[a].index(v)]
            link = road.roads[rid]
            detail.append(dict(polyline_utm_m=link.coords, port_utm_m=point_at(link, offset),
                               directions_relative_to_polyline=sorted(link.directions)))
        # The map shows one unselected modeled transfer. Full plans, OD and closure have
        # case-local abstract labels, independent of road/geographic identifiers.
        alias = anonymous_sets(dict(S_P_star=phys, S_Q_star=set(plans["hub"]), **sets))
        closed_path_positions = [k for k, v in enumerate(walk) if v in reach]
        figure = dict(case_id=case.key, spec=row["spec"], graphml_sha256=manifest["sha256"],
                      selection_score=score, z_P=z_p, z_Q=z_q, projection=road.projection,
                      query_ordinal=i, local_transfer=detail, local_site_center_utm_m=road.roads[sites[a].host].midpoint(),
                      plan_membership=alias, site_labels="Anonymous labels shared only within this case",
                      price_decomposition={k:v for k,v in rec.items() if k.startswith("delta") or k=="v_P"},
                      phantom_path=dict(length_arcs=len(walk)-1, real_source_label="s", real_target_label="t",
                          synthetic_hub_positions=hub_steps, mapped_hub_position=j,
                          ordered_vertex_roles=["source" if k==0 else "destination" if k==len(walk)-1
                            else "hub" if v>=len(g.adj) else "port" if g.labels[v] else "road_vertex"
                            for k,v in enumerate(walk)]),
                      physical_closure=dict(vertex_count=len(reach), includes_source=s in reach,
                          includes_destination=t in reach, closed_under_surviving_arcs=all(
                              v in blocked or v in reach for u in reach for v in g.adj[u]),
                          witness_positions_in_closure=closed_path_positions),
                      caption="Real road geometry for one hypothetical, unselected hub transfer. "
                              "The ordered path exists only in the hub graph under the physical plan.")
        save_report(file, figure)

