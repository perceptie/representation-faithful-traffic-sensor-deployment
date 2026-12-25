"""Directed connectivity of the distance groups at R=20 m, not a causal split of misses.
Use Python with NetworkX, SciPy and the matching package dependencies. Requires proj on PATH.
"""

import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

import networkx as nx
from scipy.spatial import cKDTree

if not __debug__:
    raise RuntimeError("Run without -O")
sys.dont_write_bytecode = True
root = Path(__file__).resolve().parents[1]
os.environ["PACE_BASE"] = str(root)
sys.path.insert(0, str(root / "suites/suite2_spatial"))
from public_case import m

counts = Counter()
output = {}
for city, row in json.loads((root / "data/cities/manifest.json").read_bytes())["cities"].items():
    net = m.pc.road(city)
    # Use raw GraphML directions independent of the port construction.
    doc = ET.parse(root / "data/cities" / row["filename"]).find("{*}graph")
    ids = {k: i for i, k in enumerate(sorted(v.get("id") for v in doc.findall("{*}node")))}
    assert len(ids) == len(net.nodes)
    G = nx.DiGraph()
    G.add_nodes_from(ids.values())
    G.add_edges_from((ids[e.get("source")], ids[e.get("target")]) for e in doc.findall("{*}edge"))
    assert set(G.edges) == {
        (r.u, r.v) if d == 1 else (r.v, r.u) for r in net.roads for d in r.directions
    }
    # KD-tree radius search, checked against the cell-based algorithm used by S2.
    H = nx.Graph()
    H.add_nodes_from(ids.values())
    H.add_edges_from(cKDTree(net.nodes).query_pairs(20.0))
    groups = {frozenset(s) for s in nx.connected_components(H)}
    baseline = defaultdict(set)
    for i, g in enumerate(m.pc.clusters(net.nodes, 20)):
        baseline[g].add(i)
    assert {frozenset(s) for s in baseline.values()} == groups
    ns = Counter()
    for members in groups:
        if len(members) < 2:
            continue
        view = G.subgraph(members)
        if not nx.is_weakly_connected(view):
            ns["disconnected ignoring direction"] += 1
        elif nx.is_strongly_connected(view):
            ns["strongly connected"] += 1
        else:
            ns["weak only"] += 1
    output[city] = {"multiple_junctions": sum(ns.values()), "classification": ns}
    counts += ns
print(
    json.dumps(
        {
            "rule": "20 m geometric components; connectivity in the induced subgraphs of the supplied directed road networks",
            "cities": output,
            "total": sum(counts.values()),
            "classification": counts,
        },
        indent=2,
        sort_keys=True,
    )
)
