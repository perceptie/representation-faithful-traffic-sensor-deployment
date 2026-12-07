from pace_opt.pp_kernel import _remap, tarjan, kernelize


def private_quotient(graph):
    if any(len(group)>1 for group in graph.labels):
        raise ValueError("coarsest quotient requires disjoint site footprints")
    unlabelled = (v for v, a in enumerate(graph.labels) if not a)
    blocks = [group for group in tarjan(graph.adj, unlabelled) if len(group)>1]
    unlabelled_removed = sum(len(group)-1 for group in blocks)
    partial = removed = extra = 0
    for ports in graph.site_ports:
        if len(ports)<2: continue
        seen,stack = set(ports),list(ports)
        while stack:
            for v in graph.adj[stack.pop()]:
                if not graph.labels[v] and v not in seen:
                    seen.add(v)
                    stack.append(v)
        groups = [[v for v in component if graph.labels[v]] for component in tarjan(graph.adj,seen)]
        merges = [g for g in groups if len(g)>1]
        blocks.extend(merges)
        drop = sum(len(g)-1 for g in merges)
        removed += drop
        if drop and drop<len(ports)-1:
            partial+=1
            extra+=drop
    if blocks: qg,ix = _remap(graph,merge=blocks)
    else: qg,ix = graph,range(len(graph.adj))
    return qg,ix,dict(raw_vertices=len(graph.adj), quotient_vertices=len(qg.adj),
                      port_removed=removed, partial_sites=partial, partial_extra_ports=extra,
                      unlabelled_removed=unlabelled_removed)


def prepare(graph, queries, costs):
    g,ix,info=private_quotient(graph)
    mapped=[(ix[s],ix[t],w) for s,t,w in queries]
    kernel=kernelize(g,mapped,costs,'min_cost')
    if kernel.infeasible: raise ValueError("benchmark input is physically uncuttable")
    return kernel,info
