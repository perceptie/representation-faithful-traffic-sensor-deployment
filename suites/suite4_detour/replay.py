"""Independent exact physical replay on a length-preserving selected-event graph."""
from collections import Counter
from fractions import Fraction
from heapq import heappush,heappop
from graph import INF

MISS={3:Fraction(7,20),5:Fraction(1,5),7:Fraction(1,10)}

def event_graph(g,qs,plan):
    # Each arc is the minimum raw directed length with event-free interior.
    vs=sorted({v for a in plan for v in g.groups[a]}|{v for s,t,L in qs for v in (s,t)})
    ix={v:i for i,v in enumerate(vs)}
    rows=[]
    for s in vs:
        heap=[(0,s)];best={s:0};row=[]
        while heap:
            d,u=heappop(heap)
            if best[u]!=d:continue
            if u!=s and u in ix:
                row.append((ix[u],d));continue
            for v,l in g.adj[u]:
                nd=d+l
                if nd<best.get(v,INF):
                    best[v]=nd;heappush(heap,(nd,v))
        rows.append(row)
    labels=[tuple(a for a in g.labels[v] if a in plan) for v in vs]
    assert all(len(row)<=1 for row in labels)
    return rows,labels,[(ix[s],ix[t],L) for s,t,L in qs]

def reliability(g,qs,plan,score,tau,prob_weights):
    adj,labels,mapped=event_graph(g,qs,plan)
    freq=Counter(a for row in labels for a in row)
    repeats={a:1<<i for i,a in enumerate(a for a,n in freq.items() if n>1)}
    events=[(score[r[0]],MISS[prob_weights[r[0]]],repeats.get(r[0],0)) if r else (0,Fraction(1),0) for r in labels]
    out={"event_graph_vertices":len(adj),"event_graph_arcs":sum(map(len,adj)),"ODs":len(qs)}
    for distinct,mode in ((False,"port"),(True,"site")):
        initial=Fraction()
        for (s,t,L) in qs:
            walk=g.witness(s,t,L,g.zero,g.zero,1)
            counts=g.hits(walk,s,t);p=Fraction(1)
            for a,n in counts.items():
                if a in plan:p*=MISS[prob_weights[a]]**(1 if distinct else n)
            initial=max(initial,p)
        assert initial>0
        worst=initial
        score_flags=[];prob_flags=[]
        for s,t,L in mapped:
            assert not labels[s] and not labels[t]
            def explore(probability,bound,first=False):
                # Forward label setting. Keep the shortest prefix per exact score
                # (or rational product) and exact repeated-site mask.
                unit=Fraction(1) if probability else 0
                heap=[(0,s,0,unit)]
                best={(s,0,unit):0}
                answer=bound
                while heap:
                    d,u,mask,x=heappop(heap)
                    if d!=best[u,mask,x]:continue
                    if probability and x<=answer or not probability and x>=bound:continue
                    if u==t:
                        if first:return True
                        answer=x;continue
                    for v,w in adj[u]:
                        nd=d+w
                        if nd>L:continue
                        k,f,b=events[v];bm=b if distinct else 0
                        y=x if bm&mask else x*f if probability else x+k
                        if probability and y<=answer or not probability and y>=bound:continue
                        state=v,mask|bm,y
                        if nd<best.get(state,INF):
                            best[state]=nd;heappush(heap,(nd,*state))
                return False if first else answer
            score_flags.append(explore(False,tau,True))
            if tau==9:
                prob_flags.append(explore(True,Fraction(1,20),True))
            worst=explore(True,worst)
        assert tau!=9 or prob_flags==score_flags
        out[mode+"_leaks"]=sum(score_flags)
        out[mode+"_worst_escape"]=str(worst)
        out[mode+"_worst_escape_decimal"]=float(worst)
        if tau==9:out[mode+"_rational_95_leaks"]=sum(prob_flags)
    assert out["port_leaks"]==0 and Fraction(out["port_worst_escape"])<=Fraction(out["site_worst_escape"])
    return out

