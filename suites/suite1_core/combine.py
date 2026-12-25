"""Retain all timed runs. Close only replayed primal values meeting valid fresh upper bounds."""
import json
from pathlib import Path

def recompute(row):
    p,q=[row['runs'][m] for m in ('PACE-Opt','Hub-Opt')]
    certified=all(v['status']=='optimal' for v in (p,q))
    observed=q['physical_replay']['coverage']
    loss=p['objective']-observed if certified else None
    row.update(jointly_certified=certified,hub_physical_coverage=observed,coverage_loss=loss,
               coverage_loss_pct=100*loss/p['objective'] if certified and p['objective'] else None)
    assert loss is None or loss>=0

def combine(parts):
    expected=0; supplement_plans=0; supplementary_hub=0
    direct={}; after={}
    max_key=('PACE-Opt','Hub-Opt')
    for s,rows in parts.items():
        direct[s]=dict(joint=sum(r['jointly_certified'] for r in rows),
                       physical=sum(r['runs'][max_key[0]]['status']=='optimal' for r in rows),
                       hub=sum(r['runs'][max_key[1]]['status']=='optimal' for r in rows))
        after[s]=dict(directly_certified_supplemental_models=0,added_joint_from_supplemental_solves=0,
                      added_joint_from_valid_bound_combination=0)
        if s not in ('equal','gravity'):continue
        for row in rows:
            row['primary_jointly_certified']=row['jointly_certified']
            first_joint=row['jointly_certified']
            if first_joint: continue
            row['primary_runs']={k:dict(v) for k,v in row['runs'].items()}
            row['supplemental_runs']={}
            for n in max_key:
                v=row['primary_runs'][n]
                if v['status']=='optimal': continue
                expected+=1
                f=Path('supplement')/(s+'_'+row['case_id']+'_'+n+'.json')
                rr=json.loads(f.read_bytes())
                row['supplemental_runs'][n]=rr
                ev=rr['physical_replay']; own=rr.get('hub_replay',ev)
                assert rr['objective']==own['coverage']<=rr['bound']
                assert ev['cost']<=row['budget']['value'] and ev['coverage']>=own['coverage']
                if rr['status']=='optimal': assert rr['bound']==rr['objective']
                supplement_plans+=1; supplementary_hub+=int(n=='Hub-Opt')
                if rr['status']=='optimal':
                    row['runs'][n]=dict(rr,certificate_source='separate_180s_path_cut_solve')
                    after[s]['directly_certified_supplemental_models']+=1
                else:
                    winner=rr if rr['objective']>v['objective'] else v
                    bound=min(rr['bound'],v['bound'])
                    assert winner['objective']<=bound
                    both=dict(winner,bound=bound,status='optimal' if bound==winner['objective'] else 'time_limit',
                              certificate_source='two_attempt_interval_intersection',selected_incumbent_attempt='supplement' if winner is rr else 'primary')
                    row['runs'][n]=both
            recompute(row)
            if row['jointly_certified']:
                after[s]['added_joint_from_supplemental_solves']+=1
                continue
            # Q has additional arcs. Any fixed plan covers at least as much on P as on Q.
            p,q=[row['runs'][n] for n in max_key]
            if q['physical_replay']['coverage']>p['objective']:
                p.update(objective=q['physical_replay']['coverage'],physical_replay=q['physical_replay'],
                         certificate_source='physical_bound_and_raw_replay_of_hub_incumbent')
            if p['bound']<q['bound']:
                q.update(bound=p['bound'],certificate_source='fresh_physical_upper_bound_and_hub_replay')
            for v in (p,q):
                assert v['objective']<=v['bound']
                v['status']='optimal' if v['objective']==v['bound'] else 'time_limit'
            recompute(row)
            if row['jointly_certified']:after[s]['added_joint_from_valid_bound_combination']+=1
            else:
                row['deployment_loss_interval_for_returned_incumbent']=[max(0,p['objective']-row['hub_physical_coverage']),p['bound']-row['hub_physical_coverage']]
    assert expected==len(list(Path('supplement').glob('*.json')))
    return dict(primary_180s_certified_counts=direct,supplemental_certification=after,
                supplemental_bounded_solves=expected,supplemental_physical_replays=supplement_plans,supplemental_hub_replays=supplementary_hub)

def combine_enumeration(parts):
    counts=dict(enumeration_bounded_solves=0,enumeration_direct_certificates=0,enumeration_physical_replays=0,
                enumeration_hub_replays=0,additional_joint_after_enumeration={})
    for s in ('equal','gravity'):
        added=0
        for row in parts[s]:
            if row['jointly_certified']:continue
            row['pre_enumeration_runs']={k:dict(v) for k,v in row['runs'].items()}
            row['enumeration_runs']={}
            for name in ('PACE-Opt','Hub-Opt'):
                v=row['runs'][name]
                if v['status']=='optimal':continue
                file=Path('enumerated')/(s+'_'+row['case_id']+'_'+name+'.json')
                rr=json.loads(file.read_bytes())
                row['enumeration_runs'][name]=rr
                counts['enumeration_bounded_solves']+=1
                counts['enumeration_direct_certificates']+=int(rr['status']=='optimal')
                counts['enumeration_physical_replays']+=1
                counts['enumeration_hub_replays']+=int(name=='Hub-Opt')
                own=rr.get('hub_replay',rr['physical_replay'])
                assert own['coverage']==rr['objective']<=rr['bound']
                assert rr['physical_replay']['coverage']>=own['coverage'] and own['cost']<=row['budget']['value']
                bound=min(v['bound'],rr['bound'])
                winner=rr if rr['status']=='optimal' or rr['objective']>v['objective'] else v
                assert winner['objective']<=bound
                row['runs'][name]=dict(winner,bound=bound,status='optimal' if winner['objective']==bound else 'time_limit',
                    certificate_source='separate_180s_complete_separator_enumeration' if rr['status']=='optimal' else 'fresh_time_bounded_interval_intersection')
            p,q=(row['runs'][k] for k in ('PACE-Opt','Hub-Opt'))
            if q['physical_replay']['coverage']>p['objective']:
                p.update(objective=q['physical_replay']['coverage'],physical_replay=q['physical_replay'],certificate_source='hub_incumbent_replayed_against_physical_bound')
            if p['bound']<q['bound']:
                q.update(bound=p['bound'],certificate_source='physical_upper_bound_and_hub_incumbent')
            for v in (p,q): 
                assert v['objective']<=v['bound']
                v['status']='optimal' if v['objective']==v['bound'] else 'time_limit'
            recompute(row)
            added+=int(row['jointly_certified'])
            if row['jointly_certified']:row.pop('deployment_loss_interval_for_returned_incumbent',None)
            else:row['deployment_loss_interval_for_returned_incumbent']=[max(0,p['objective']-row['hub_physical_coverage']),p['bound']-row['hub_physical_coverage']]
        counts['additional_joint_after_enumeration'][s]=added
    assert counts['enumeration_bounded_solves']==len(list(Path('enumerated').glob('*.json')))
    return counts
