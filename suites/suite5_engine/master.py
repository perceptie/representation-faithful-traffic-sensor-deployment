from fractions import Fraction
from pathlib import Path
import os
from time import monotonic

import pulp


def solve(rows, costs, forced, integer, cutoff, deadline, proof=None):
    start=monotonic()
    prob=pulp.LpProblem('PACEv3',pulp.LpMinimize)
    sites=sorted(set().union(*rows))
    x={a:pulp.LpVariable(f'x{a}',0,1 if integer else None,cat='Integer' if integer else 'Continuous')
       for a in sites}
    objective=pulp.lpSum(costs[a]*v for a,v in x.items())
    prob+=objective
    for row in rows: prob+=pulp.lpSum(x[a] for a in row)>=1
    constant=sum(costs[a] for a in forced)
    if integer: prob+=objective<=cutoff-1-constant
    log=Path(os.environ['PACE_CBC_TMPDIR'])/f'cbc-{os.getpid()}.log'
    if monotonic()>=deadline: return 'limit',{},None,monotonic()-start
    cbc=pulp.PULP_CBC_CMD(mip=integer,msg=False,threads=1,logPath=str(log),
                           timeLimit=max(.001,deadline-monotonic()),timeMode='elapsed')
    cbc.tmpDir=os.environ['PACE_CBC_TMPDIR']
    prob.solve(cbc)
    transcript=log.read_text()
    log.unlink()
    exact=prob.status==pulp.LpStatusOptimal and prob.sol_status==pulp.LpSolutionOptimal
    if not exact:
        phrases=('Problem is infeasible','Problem proven infeasible','infeasible or unbounded','Result - Linear relaxation infeasible')
        # A bounded binary model excludes unboundedness. Exclude CBC timeout
        # transcripts that happen to include the word 'infeasible'.
        infeasible=integer and prob.status==pulp.LpStatusInfeasible and any(s in transcript for s in phrases)
        status='infeasible' if infeasible and 'Stopped on time' not in transcript else 'limit'
        return status,{},None,monotonic()-start
    vals={a:min(1.,max(0.,v.value() or 0.)) for a,v in x.items()}
    bound=None
    if integer:
        chosen={a for a,v in vals.items() if v>.5}
        if not all(chosen.intersection(row) for row in rows): raise AssertionError('CBC binary witness')
        bound=constant+sum(costs[a] for a in chosen)
        if bound>=cutoff: raise AssertionError('strict cutoff violated')
    else:
        # Certify a dual lower bound using integer arithmetic. The LP needs
        # no upper bounds because clipping any primal coordinate to one is feasible.
        scale=10**8
        loads={a:0 for a in sites}
        total=0
        for row,con in zip(rows,prob.constraints.values(),strict=True):
            y=max(0,round((con.pi or 0)*scale))
            total+=y
            for a in row: loads[a]+=y
        factor=max([Fraction(scale),*(Fraction(v,int(costs[a])) for a,v in loads.items())])
        bound=Fraction(constant)+Fraction(total)/factor
        if proof is not None:
            assert all(Fraction(load)<=costs[a]*factor for a,load in loads.items())
            proof.update(g=constant,u_sum=total,rho_numerator=factor.numerator,
                         rho_denominator=factor.denominator,rows=len(rows),columns=len(sites))
    return 'optimal',vals,bound,monotonic()-start
