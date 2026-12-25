"""Rebuild all 100 spatial cases and check every selected and augmented plan.

Use Python 3.12 with the core dependencies and the offline proj command.
The solve and repair bounds come from the released records. No optimisation
is performed and no output is written to the evidence directories.
"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
os.environ["PACE_BASE"]=str(ROOT)
sys.path.insert(0,str(ROOT/"suites"/"suite2_spatial"))
from public_case import build, replay, released, SPATIAL, m, sig


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json",action="store_true",help="include the per-case reports")
    args=parser.parse_args()
    matrix=released(SPATIAL+"spatial_matrix_v4.json")["rows"]
    assert len(matrix)==len(set(sig(r) for r in matrix))==len(m.SPECS)
    assert set(m.SPECS)==set(sig(r) for r in matrix)
    out=[]
    totals={}
    for spec in m.SPECS:
        row,inputs=build(spec)
        report=replay(row,inputs)
        assert sig(row)==spec and report["union_covered"]==row["queries"]
        report["case"]=spec
        out.append(report)
        summary=totals.setdefault(row["representation"],Counter())
        summary.update(plans=1,pairs=row["queries"],misses=len(report["physical_leak_od_indices"]),
                       restored=report["union_covered"],plans_with_misses=int(bool(row["physical_leaks"])),
                       higher_with_misses=int(row["physical_leaks"]>0 and report["submitted_cost"]>report["physical_optimum"]))
    result={"plans":len(out),"totals":totals}
    if args.json:
        result["details"]=out
    print(json.dumps(result,indent=2,sort_keys=True))


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    main()
