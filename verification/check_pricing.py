"""Verify the pricing log counts, rebuild the 63 timed inputs and rerun the
small-support search on the 51 configurations (37 on urban networks and 14 on synthetic grids). This does not rerun
the original timed solver or fractional oracles. Run in a fresh interpreter.
"""
from collections import Counter, deque
from hashlib import sha256
import json
from pathlib import Path
import sys

DIR=Path(__file__).resolve().parent
ROOT=DIR.parent
SUITE=ROOT/"suites"/"suite5_engine"
sys.path[:0]=[str(SUITE),str(ROOT)]
from functools import lru_cache
from production_matrix import Case
from production_evidence import digest
from pilot_full_cities import graphs
from pace_opt.workloads import costs_for, sample_grid
from production_cases import case_inputs
from screen_support import signature


def load(p):
    return json.loads(p.read_bytes())


def recount(data):
    files={p.name:p for p in (DIR/"pricing_records").glob("*.json")}
    expected={k.split("/")[1]:v for k,v in data["source_sha256"].items() if k.startswith("outputs/")}
    assert expected.keys()==files.keys()
    for name,file in files.items():
        assert sha256(file.read_bytes()).hexdigest()==expected[name]
    counts=Counter()
    run=data["pricing"]
    assert load(files.pop("verification.json"))==run["archived_oracle_verification"]
    report=load(files.pop("smallrows.json"))["rows"]
    assert len(run["runs"])==len(files)==run["logs"]
    for row in run["runs"]:
        record=load(files.pop(Path(row["file"]).name))
        assert all(record[k]==row[k] for k in ("kind","case","state"))
        c=record.get("result",{}).get("misses",{})
        assert c==row["counts"]
        counts.update(c)
    assert not files and counts==Counter(run["total_counts"])
    cleaned=counts["oracle_clear"]
    missed=counts["oracle_violated"]
    undecided=counts["oracle_unknown"]
    follows=cleaned+missed+undecided
    hits=counts["additive_hit"]
    summary=dict(fractional_records=counts["fractional_queries"],tested=hits+follows,hits=hits,
                 followups=follows,missed=missed,cleared=cleaned,unresolved=undecided)
    assert all(run[k]==v for k,v in summary.items())
    print("Pricing records",run["logs"],summary,flush=True)
    return report


def small_supports(g,qs):
    # Compare a queue-based traversal to the released stack-based traversal.
    # Track each reachable (vertex, set of owners) separately for each origin.
    states=0
    supports=set()
    for source in sorted({s for s,_,_ in qs}):
        ends={t for s,t,_ in qs if s==source}
        assert not g.labels[source]
        start=source,frozenset()
        queue=deque([start])
        visited={start}
        while queue:
            v,H=queue.popleft()
            if v in ends:
                supports.add(H)
            for w in g.adj[v]:
                K=H.union(g.labels[w]) if g.labels[w] else H
                new=w,K
                if len(K)<=3 and new not in visited:
                    visited.add(new)
                    queue.append(new)
        states+=len(visited)
    minimal={K for K in supports if not any(L<K for L in supports)}
    return {"all_walks":signature(supports),"minimal_paths":signature(minimal),"states":states}


@lru_cache(maxsize=5)
def urban_network(city,radius):
    graph,_,info=graphs(city,radius,"full_road")
    return graph,info


def make_input(c):
    if c.grid_n is not None:
        g,_,q,_,prices,top=case_inputs(c)
        return g,q,prices,top
    g,top=urban_network(c.city,c.radius)
    return g,sample_grid(g,c.regime,c.queries,c.seed),costs_for(g,c.cost,c.seed),top


def check_input(rec):
    c=Case(**rec["spec"])
    g,q,prices,top=make_input(c)
    for key in ("nodes","ports","sites","P_arcs","P_vertices","graphml_sha256"):
        assert top.get(key)==rec["topology"].get(key),(c.key,key)
    assert digest(q)==rec["od_sha256"] and digest(prices)==rec["costs_sha256"]
    return c.key,g,q


def main():
    data=load(ROOT/"results/suite5_engine/polyhedral_pricing_audit_v4.json")
    records=recount(data)
    timed=load(SUITE/"inputs.json")["rows"]
    def mix(rows):
        counts = Counter(bool(r["spec"].get("grid_n")) for r in rows)
        assert all((r["spec"]["city"]=="Grid")==bool(r["spec"].get("grid_n")) for r in rows)
        return counts[False],counts[True]
    assert mix(timed)==(54,9)
    assert len(set(r["id"] for r in timed))==len(timed)
    for r in timed:
        key,_,_=check_input(r)
        assert key==r["id"]
    print("Timed solver inputs rebuilt",len(timed),flush=True)
    audit=load(SUITE/"audit_inputs.json")["inputs"]
    assert mix(audit.values())==(37,14)
    print("Small-support sample, urban and grid inputs",*mix(audit.values()),flush=True)
    result=data["small_support"]
    rows={r["case"]:r for r in result["rows"]}
    assert len(records)==len(audit)==len(rows)==result["configurations"]
    assert set(rows)==set(audit)=={r["case"] for r in records}
    states=0
    positives=Counter()
    for old in records:
        key=old["case"]
        name,g,q=check_input(audit[key])
        assert name==key
        values=small_supports(g,q)
        for k,value in values.items():
            assert value==old[k]==rows[key][k],(key,k)
        states+=values["states"]
        positives.update({k:int(bool(values["all_walks"][k])) for k in result["positive_configurations"]})
    assert states==result["states"] and positives==Counter(result["positive_configurations"])
    print("Small supports",len(rows),"inputs,",states,"states,",dict(positives))


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    main()
