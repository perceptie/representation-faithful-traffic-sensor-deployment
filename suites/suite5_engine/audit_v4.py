"""Repeat raw physical small-support enumeration and recount all pinned pricing logs."""
from collections import Counter
from pathlib import Path
import shutil
from time import monotonic
from common import HERE,OUT,PROBE,sha,read,write
from batch import make_input
from production_evidence import digest
from production_matrix import Case
from screen_support import signature,walk_supports

def main():
    reference=read(HERE/'audit_inputs.json')
    path=PROBE/'remote.sha256'
    assert sha(path)==reference['probe_manifest_sha256']
    hashes={rel:h for h,rel in (s.split(None,1) for s in path.read_text().splitlines())}
    archive=OUT/'probe_evidence'
    (archive/'outputs').mkdir(parents=True,exist_ok=True)
    shutil.copyfile(path,archive/'remote.sha256')
    sources={}
    def copy(name):
        src=PROBE/name
        assert sha(src)==hashes[name]
        shutil.copyfile(src,archive/name)
        sources[name]=sha(archive/name)
        assert sources[name]==hashes[name]
        return archive/name
    copy('smallrows.py')
    # Verify the enumeration and signature bodies against the sealed original source.
    import ast
    def bodies(src):
        return {n.name:ast.dump(n) for n in ast.parse(src.read_text()).body if isinstance(n,ast.FunctionDef)}
    assert bodies(archive/'smallrows.py')==bodies(HERE/'screen_support.py')
    old=read(copy('outputs/smallrows.json'))['rows']
    assert len({r['case'] for r in old})==len(old)==51
    screen=[]
    for r in old:
        item=reference['inputs'][r['case']]
        g,q,c,meta=make_input(Case(**item['spec']))
        assert digest(q)==item['od_sha256'] and digest(c)==item['costs_sha256']
        assert all(meta.get(k)==item['topology'].get(k) for k in ('nodes','ports','sites','P_arcs','P_vertices','graphml_sha256'))
        start=monotonic()
        found,states=walk_supports(g,q)
        minimal=[]
        for support in sorted(map(frozenset,found),key=len):
            if not any(s<support for s in minimal): minimal.append(support)
        rec=dict(case=r['case'],states=states,all_walks=signature(found),minimal_paths=signature(minimal),wall_s=monotonic()-start)
        assert all(rec[k]==r[k] for k in ('states','all_walks','minimal_paths')),r['case']
        screen.append(rec)
    positives={k:sum(bool(r['all_walks'][k]) for r in screen) for k in ('odd_possible','triangles','triples_potential')}
    assert not any(positives.values())
    logs=sorted(s for s in hashes if s.startswith(('outputs/screen_','outputs/target_','outputs/paired_')) and s.endswith('.json'))
    assert len(logs)==33
    total=Counter()
    records=[]
    for name in logs:
        d=read(copy(name))
        m=d.get('result',{}).get('misses',{})
        total.update(m)
        records.append(dict(file=name,case=d['case'],counts=m,state=d['state'],kind=d['kind']))
    follow=sum(total['oracle_'+k] for k in ('violated','clear','unknown'))
    matched=follow+total['additive_hit']
    assert [total['fractional_queries'],matched,total['additive_hit'],follow,total['v2_pricing_miss_witness'],
            total['oracle_violated'],total['oracle_clear'],total['oracle_unknown']]==[2318,1868,1728,140,37,37,94,9]
    verification=read(copy('outputs/verification.json'))
    out=dict(manifest_sha256=sha(path),source_sha256=sources,small_support=dict(method='fresh raw physical walk-support enumeration',
             max_support=3,configurations=len(screen),states=sum(s['states'] for s in screen),positive_configurations=positives,
             archive_discrepancies=0,rows=screen),pricing=dict(method='recount of byte-verified archived Probe 3 logs',
             logs=len(logs),fractional_records=total['fractional_queries'],tested=matched,hits=total['additive_hit'],followups=follow,
             missed=total['oracle_violated'],cleared=total['oracle_clear'],unresolved=total['oracle_unknown'],runs=records,
             total_counts=dict(total),archived_oracle_verification=verification))
    write(OUT/'polyhedral_pricing_audit_v4.json',out)

if __name__=='__main__': main()

