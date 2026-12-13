"""Independent finite checks for explicit hubs and economic dominance.

For each three-vertex directed topology and two-label assignment test all
original terminal pairs. Arc lengths are one, or zero in a second enumeration
with every arc present. A separate directed cycle distinguishes hub charges.
No optimizer or project graph code is needed. Run without Python's -O flag.
"""
from itertools import permutations, product
from math import inf

EDGES = tuple(permutations(range(3), 2))
PRICES = ((0, 0), (0, 1), (1, 0), (1, 2), (2, 1))
PLANS = range(4)


def paths(owners, edges, n):
    result = {(s,t): set() for s in range(n) for t in range(n)}
    adj = [[] for _ in owners]
    for u,v,length in edges:
        adj[u].append((v,length))

    def walk(s, u, seen, d, mask, a, b):
        label = owners[u]
        mask |= label
        a += label & 1
        b += label >> 1
        if u < n:
            result[s,u].add((d,mask,a,b))
        for v,w in adj[u]:
            if v not in seen:
                walk(s,v,seen|{v},d+w,mask,a,b)

    for s in range(n):
        walk(s,s,{s},0,0,0,0)
    return result


def verify(own, edges, zero):
    transfers = [(p,r,i) for p,r in EDGES for i in range(2)
                 if own[p] & own[r] & (1 << i)]
    if not transfers:
        return (True, True, True)
    links = [(u,v,0) for i in range(2) for p in range(3) if own[p] & (1<<i)
             for u,v in ((p,3+i),(3+i,p))]
    ref = paths(own,edges,3)
    # The hub label is already present at the two adjoining ports under
    # distinct-site scoring. For encounter scoring it can be priced or free.
    hu = [paths(own+(k,2*k),edges+links,3) for k in (0,1)]
    predicted = [True]*3
    for p,r,i in transfers:
        local = [row for row in ref[p,r] if not zero or row[0]==0]
        allowed = own[p] | own[r]
        predicted[0] &= any(mask|allowed == allowed for d,mask,a,b in local)
        for fee in (0,1):
            max_a = (own[p]&1)+(own[r]&1)+fee*(i==0)
            max_b = (own[p]>>1)+(own[r]>>1)+fee*(i==1)
            predicted[1+fee] &= any(a<=max_a and b<=max_b for d,m,a,b in local)
    observed = [True]*3
    for pair, entries in ref.items():
        for cap in ((0,1,2,inf) if zero else (inf,)):
            x,y,z = [[(m,a,b) for d,m,a,b in records if d<=cap]
                     for records in (entries,hu[0][pair],hu[1][pair])]
            if set(x)==set(y)==set(z):
                continue
            def hit(rows):
                return tuple(all(m&s for m,a,b in rows) for s in PLANS)
            def score(rows, once):
                return tuple(min((u*(m&1)+v*(m>>1) if once else u*a+v*b
                                  for m,a,b in rows),default=inf) for u,v in PRICES)
            eq = hit(x)==hit(y)
            assert eq == (score(x,True)==score(y,True))
            observed[0] &= eq
            original = score(x,False)
            observed[1] &= original==score(y,False)
            observed[2] &= original==score(z,False)
    assert predicted==observed, (own,edges,zero,predicted,observed)
    return tuple(observed)


def decision_check():
    # All possible path-support families over three sites. Each orientation
    # of a pair tests support containment, plan dominance and price order.
    import itertools
    sites = range(8)
    families = [tuple(h for h in sites if f>>h&1) for f in range(256)]
    prices = [tuple(sum((1 if s>>i&1 else 4) for i in range(3) if a>>i&1)
                    for a in sites) for s in sites]
    def vector(f):
        hit = [all(s&h for h in f) for s in sites]
        cheapest = [min((row[s] for s in sites if hit[s]),default=inf) for row in prices]
        return hit,cheapest
    vectors = [vector(f) for f in families]
    for (a,(fa,za)), (b,(fb,zb)) in itertools.product(zip(families,vectors),repeat=2):
        covers = all(any(k&h==k for k in a) for h in b)
        assert covers==all(i<=j for i,j in zip(fa,fb))==all(i>=j for i,j in zip(za,zb))
    print("ordered support-family pairs:", len(families)**2)


def main():
    decision_check()
    total = 0
    for zero in (False, True):
        count = [0]*3
        cases = 0
        # For the metric test, enumerate the zero-length subgraph, adding
        # unit arcs elsewhere so every ordered pair is reachable.
        for bits in product((0,1),repeat=6):
            edges = [(a,b,1-bit if zero else 1) for (a,b),bit in zip(EDGES,bits) if zero or bit]
            for labels in product(range(4), repeat=3):
                cases += 1
                for k,safe in enumerate(verify(labels,edges,zero)):
                    count[k] += safe
        print("all caps" if zero else "uncapped", cases, "safe (Boolean/II, I free, I charged):",count)
        total += cases
    cycle = [(i,(i+1)%4,1) for i in range(4)]
    links = [(u,v,0) for i in range(4) for u,v in ((i,4),(4,i))]
    scenarios = [paths((1,)*4,cycle,4)[0,3]] + [
        paths((1,)*4+(fee,),cycle+links,4)[0,3] for fee in (1,0)]
    scenarios.append(paths((1,),[],1)[0,0])
    assert [min(2*a for d,h,a,b in r) for r in scenarios]==[8,6,4,2]
    assert all({h for d,h,a,b in r}=={1} for r in scenarios)
    print("explicit hub configurations:",total,"cycle checks passed")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    main()
