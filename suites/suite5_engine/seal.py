"""Seal all final JSONs, immutable execution records, the report and its reproduction sources."""
from pathlib import Path
import os
from common import HERE,OUT,CASES,sha,read

def main():
    expected=['ablation_v4_30.json','scaling_v4_33.json','stats_engine_v4.json',
              'polyhedral_pricing_audit_v4.json','host_load.json','verification.json',
              'summary_suite5_engine.md','batch.log']
    assert read(OUT/expected[0])['completed']==180 and read(OUT/expected[1])['completed']==99
    assert len(list(CASES.glob('*.json')))==279
    assert 'finished' in (OUT/'batch.log').read_text().splitlines()[-1]
    files={OUT/n for n in expected}
    for d in (HERE,CASES,OUT/'probe_evidence'):
        files.update(p for p in d.rglob('*') if p.is_file() and p.suffix not in ('.pyc','.part') and p.name!='.DS_Store')
    for p in OUT.rglob('*.json'):
        if 'scratch' not in p.relative_to(OUT).parts: assert p in files,p
    manifest=OUT/'SHA256SUMS'
    data=''.join(sha(p)+'  '+str(p.relative_to(OUT))+'\n' for p in sorted(files))
    temp=manifest.with_suffix('.part')
    temp.write_text(data)
    os.replace(temp,manifest)
    print('sealed',len(files),'files')

if __name__=='__main__': main()

