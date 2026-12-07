import run_matrix as m
from pace_opt.abstract_graph import hub_graph
from pace_opt.pp_kernel import _remap
g,_=m.pc.physical('Amsterdam',20)
qs,costs,b=m.pc.settings('Amsterdam','Prox','Hetero')
blocks,_,_,_,unlabelled=m.pc.private(g)
pg,ix=_remap(g,merge=blocks+unlabelled)
qg=hub_graph(g)
physical=m.read(m.HERE/'tmp/figure_physical.json')
out={}
for name,gr,queries in [('P',g,qs),('Pi_PSCC',pg,[(ix[s],ix[t],w) for s,t,w in qs]),('Q',qg,qs)]:
    solve,plan=(physical['solve'],physical['plan']) if name=='P' else m.solve(gr,queries,costs,m._run_method)
    assert solve['optimal']==(b['zQ'] if name=='Q' else b['zP'])
    assert not m.independent(gr,queries,plan) and not m.independent(g,qs,plan)
    assert m.independent(gr,queries,physical['plan'])==(m.independent(qg,qs,physical['plan']) if name=='Q' else [])
    out[name]=dict(solve=solve,model_optimum=solve['optimal'],raw_cost=solve['optimal'],physical_leaks=0,minimum_repair=0,net_cost=solve['optimal'],physical_union_covered=25,selected_sites=sorted(plan),plan_sha256=m.pc.digest(sorted(plan)),shape=[len(gr.adj),gr.arcs],model_uncovered=0,physical_plan_model_uncovered=len(m.independent(gr,queries,physical['plan'])))
m.save(m.HERE/'tmp/figure_pq.json',out)
