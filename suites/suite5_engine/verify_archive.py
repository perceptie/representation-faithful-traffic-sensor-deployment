"""Offline verification of the delivered manifest and the physical-screen and pricing evidence."""
from collections import Counter
from pathlib import Path
from common import OUT,read,sha

def main():
    hashes={name:h for h,name in (s.split(None,1) for s in (OUT/'SHA256SUMS').read_text().splitlines())}
    assert all(sha(OUT/name)==h for name,h in hashes.items())
    casefiles=[name for name in hashes if name.startswith('cases/') and name.endswith('.json')]
    assert len(casefiles)==279
    env=read(OUT/'host_load.json')['environment']
    schedule={(r['case_id'],r['method'],r['cap_s']) for r in env['schedule']}
    assert len(schedule)==279
    seen=set()
    for n in ('ablation_v4_30','scaling_v4_33'):
        d=read(OUT/(n+'.json'))
        assert d['batch_id']==env['batch_id']
        for row in d['rows']:
            for method,result in row['runs'].items():
                record=read(OUT/'cases'/(row['id']+'__'+method+'.json'))
                assert record['batch_id']==d['batch_id'] and record['cap_s']==row['cap_s']
                assert all(result[k]==v for k,v in record['result'].items())
                seen.add((row['id'],method,record['cap_s']))
                ev=result['independent_raw_replay']
                assert ev['cost']==result['objective'] and ev['covered']==ev['queries']==row['spec']['queries']
                assert result['bound']<=result['objective']
                if result['certified']: assert result['bound']==result['objective']
    assert seen==schedule
    audit=read(OUT/'polyhedral_pricing_audit_v4.json')
    root=OUT/'probe_evidence'
    assert sha(root/'remote.sha256')==audit['manifest_sha256']
    sealed={name:h for h,name in (s.split(None,1) for s in (root/'remote.sha256').read_text().splitlines())}
    assert all(sha(root/name)==h==sealed[name] for name,h in audit['source_sha256'].items())
    archived={r['case']:r for r in read(root/'outputs/smallrows.json')['rows']}
    fresh=audit['small_support']['rows']
    assert len(archived)==len(fresh)==51 and set(archived)=={r['case'] for r in fresh}
    for r in fresh:
        assert all(r[k]==archived[r['case']][k] for k in ('all_walks','minimal_paths','states'))
        assert not any(r['all_walks'][k] for k in ('odd_possible','triangles','triples_potential'))
    tally=Counter()
    records=audit['pricing']['runs']
    assert len({r['file'] for r in records})==len(records)==33
    for r in records:
        raw=read(root/r['file']).get('result',{}).get('misses',{})
        assert raw==r['counts']
        tally.update(raw)
    assert tally==Counter(audit['pricing']['total_counts'])
    n=[tally[k] for k in ('fractional_queries','additive_hit','oracle_violated','oracle_clear','oracle_unknown')]
    assert n==[2318,1728,37,94,9] and sum(n[2:])==140 and sum(n[1:])==1868
    print(f"{len(hashes)} SHA-256 values, 279 same-batch records, 51 screens and 33 pricing logs verified")

if __name__=='__main__': main()

