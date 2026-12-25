"""Join the original 180 s reliability study and the subsequent arithmetic proofs.

This is a standard-library comparison program, also used by the table generator.
Run check_reliability.py and independent_tree.py to verify the proofs themselves.
"""
from collections import Counter
from fractions import Fraction
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MATRIX = "results/suite3_reliability/reliability_matrix_v4.json"
SUMMARY = "verification/reliability/summary.json"
MODES = ("P_port", "P_site", "Q_site")


def read(key, signatures):
    raw = (ROOT / key).read_bytes()
    assert signatures[key] == hashlib.sha256(raw).hexdigest(), key
    if key.endswith(".gz"):
        raw = gzip.decompress(raw)
    return json.loads(raw)


def signature(row):
    return row["city"], row["radius"], row["regime"], row["target"]


def join():
    manifest = (ROOT / "SHA256SUMS").read_text().splitlines()
    signatures = {key: sha for sha, key in (s.split(None, 1) for s in manifest)}
    original = read(MATRIX, signatures)["rows"]
    extra = read(SUMMARY, signatures)
    assert len(original) == 24 and len(extra) == 17
    result = {}
    i = 0
    for r in original:
        key = signature(r)
        assert r["queries"] == 25 and key not in result
        x = dict(case=list(key), extension=[])
        for m in MODES:
            lo, hi = r["cost_bounds"][m]
            if r[m]["status"] == "time_limit":
                rec = extra[i]
                i += 1
                data = read(f"verification/reliability/case{i:02}.json.gz", signatures)
                assert data["input"] == r["input"] and rec["case"] == data["case"] == [*key, m]
                for item, field in [(data, "certificate_sha256"), (data["selected"], "selected_sha256")]:
                    value = json.dumps(item, sort_keys=True, separators=(",", ":")).encode()
                    assert hashlib.sha256(value).hexdigest() == rec[field]
                assert rec["lower"] == rec["arithmetic"] == data["lower"] >= lo
                assert rec["upper"] == data["upper"] and (hi is None or data["upper"] <= hi)
                lo, hi = rec["lower"], rec["upper"]
                x["extension"].append(m)
                audit = rec["replay"]
                assert not audit[m]
                if m == "P_port":
                    x["reading"] = len(audit["P_site"])
                    x["miss"] = audit.get("worst_escape")
                if m == "P_site":
                    x["movement"] = len(audit["Q_site"])
            else:
                assert lo == hi == r[m]["objective"]
                if m == "P_port":
                    a = r[m]["replay"]
                    assert a["cost"] == lo and a["port_leaks"] == 0
                    x["reading"] = a["site_leaks"]
                    x["miss"] = a.get("worst_escape")
                if m == "P_site":
                    a, q = r[m]["replay"], r["P_site_plan_on_Q"]
                    assert a["site_leaks"] == 0 and a["cost"] == lo
                    assert all(a[k] == q[k] for k in ("cost", "plan_sha256", "queries", "selected_count"))
                    x["movement"] = q["site_leaks"]
            assert 0 <= lo <= hi
            x[m] = [lo, hi]
        if r["target"] == "k2":
            x["miss"] = None
        else:
            prob = {k: Fraction(x["miss"][k]) for k in ("port", "site")}
            assert prob["port"] <= Fraction(1, 20) and prob["port"] <= prob["site"]
            assert (prob["site"] > Fraction(1, 20)) == (x["reading"] > 0)
            x["miss"] = {k: str(v) for k, v in prob.items()}
        assert x["P_port"][0] <= x["P_site"][1] and x["P_site"][0] <= x["Q_site"][1]
        for m in ("movement", "reading"):
            assert 0 <= x[m] <= 25
        result[key] = x
    assert i == len(extra)
    return result


def summarise(cases):
    rows = list(cases.values())
    counts = Counter()
    for r in rows:
        counts.update(certified=sum(r[m][0] == r[m][1] for m in MODES),
                      follow_up=sum(r[m][0] == r[m][1] for m in r["extension"]))
    assert counts["certified"] - counts["follow_up"] == 55
    for m, item in (("P_port", "reading"), ("P_site", "movement")):
        for tag, sub in (("timed", [r for r in rows if m not in r["extension"]]),
                         ("optima", [r for r in rows if r[m][0] == r[m][1]]), ("all", rows)):
            counts[m+"_"+tag] = dict(plans=len(sub), failing=sum(r[item] > 0 for r in sub),
                                     violations=sum(r[item] for r in sub), tested=25*len(sub))
    gaps = {}
    for (city, radius, regime, target), x in cases.items():
        if (radius, regime, target) == (20, "Prox", "p95"):
            lo = x["Q_site"][0] - x["P_site"][1]
            hi = x["Q_site"][1] - x["P_site"][0]
            assert 0 < lo <= hi
            gaps[city] = [lo, hi]
    assert len(gaps) == 5
    return dict(counts=counts, shared_outcome_hub_premium=gaps)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled.")
    print(json.dumps(summarise(join()), indent=2, sort_keys=True))
