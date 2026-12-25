"""Paired differences, conditional sign-rank inference, and pair bootstrap."""
from collections import defaultdict
from hashlib import sha256
from math import erfc, sqrt
from statistics import median

from pace_opt import runtime_limits
import numpy as np

REPS = 10_000
BASE_SEED = 20261130


def signed_rank(differences):
    values = sorted((d for d in differences if d), key=abs)
    ranks2 = []
    pos2 = 0
    start = 0
    while start < len(values):
        end = start + 1
        while end < len(values) and abs(values[end]) == abs(values[start]):
            end += 1
        rank2 = start + 1 + end
        ranks2.extend([rank2] * (end-start))
        pos2 += rank2 * sum(d > 0 for d in values[start:end])
        start = end
    neg2 = sum(ranks2) - pos2
    n = len(values)
    if not n:
        method, p, effect = "all_zero", 1., 0.
    else:
        effect = (pos2-neg2)/(pos2+neg2)
        if n <= 50:
            # The lower tail suffices by sign symmetry, even with tied midranks.
            tail = min(pos2, neg2)
            counts = [1] + [0]*tail
            for rank in ranks2:
                for t in range(tail, rank-1, -1):
                    counts[t] += counts[t-rank]
            p = min(1., 2*sum(counts)/2**n)
            method = "exact_conditional"
        else:
            # Var(W+) = sum(midrank**2)/4. Standard 0.5 continuity correction.
            sd = sqrt(sum(r*r for r in ranks2))/4
            displacement = abs((pos2-neg2)/4)
            p = erfc(max(0., displacement-.5)/(sd*sqrt(2)))
            method = "tie_corrected_normal"
    return dict(n=len(differences), nonzero=n, zero=len(differences)-n,
                W_plus=pos2/2, W_minus=neg2/2, W=min(pos2,neg2)/2,
                p=p, method=method, rank_biserial=effect)


def bootstrap(differences, seed):
    values=np.asarray(differences,dtype=float)
    rng=np.random.default_rng(seed)
    unique,counts=np.unique(values,return_counts=True)
    groups=np.unique(abs(unique[unique!=0]))
    group_index=np.searchsorted(groups,abs(unique))
    pos,neg=unique>0,unique<0
    medians=[]
    effects=[]
    n=len(values)
    # Multinomial counts are an exact representation of resampling complete pairs.
    for _ in range(REPS//250):
        mass=rng.multinomial(n,counts/n,size=250)
        cdf=np.cumsum(mass,axis=1)
        left=np.argmax(cdf>(n-1)//2,axis=1)
        right=np.argmax(cdf>n//2,axis=1)
        medians.extend((unique[left]+unique[right])/2)
        plus=np.zeros((250,len(groups)),dtype=int)
        minus=np.zeros_like(plus)
        plus[:,group_index[pos]]=mass[:,pos]
        minus[:,group_index[neg]]=mass[:,neg]
        total=plus+minus
        rank2=2*np.cumsum(total,axis=1)-total+1
        num=((plus-minus)*rank2).sum(axis=1)
        den=(total*rank2).sum(axis=1)
        effects.extend(np.divide(num,den,out=np.zeros_like(num,dtype=float),where=den>0))
    return dict(median_difference_ci95=np.quantile(medians,[.025,.975]).tolist(),
                rank_biserial_ci95=np.quantile(effects,[.025,.975]).tolist())


def holm(rows):
    ordered=sorted((r for r in rows if r.get("p") is not None),key=lambda r:r["p"])
    previous=0
    for i,r in enumerate(ordered):
        previous=max(previous,min(1.,(len(ordered)-i)*r["p"]))
        r["p_holm"]=previous
        r["family_size"]=len(ordered)


def compare(datasets):
    groups=defaultdict(list)
    def add(family,stage,mode,metric,city,d):
        groups[(family,stage,mode,metric)].append((city,d))
    for stage,report in datasets.items():
        for row in report["rows"]:
            c=row["spec"]
            scope="exp"+c["part"]
            for mode,runs in row["runs"].items():
                pace=runs.get("PACE-Opt",runs.get("V4"))
                naive=runs.get("Naive-Benders",runs.get("V0"))
                hub=runs.get("Hub-Opt")
                city=c["city"]
                if scope in ("exp1","exp2","exp4","exp5a") and pace and naive:
                    lim=120 if scope=="exp5a" else 90
                    def restricted(r):
                        return min(lim,r["wall_s"]) if r["status"]=="optimal" else lim
                    add("runtime",scope,mode,"naive_minus_pace_capped_time_to_proof_s",city,restricted(naive)-restricted(pace))
                    add("observed_runtime",scope,mode,"naive_minus_pace_elapsed_s",city,naive["wall_s"]-pace["wall_s"])
                    ok=naive["status"]==pace["status"]=="optimal"
                    add("joint_proof_time",scope,mode,"naive_minus_pace_wall_joint_s",city,naive["wall_s"]-pace["wall_s"] if ok else None)
                if scope in ("exp1","exp2","exp3a","exp3c") and pace and hub:
                    d=None
                    if pace["status"]==hub["status"]=="optimal":
                        d=(hub["optimal_value"]-pace["optimal_value"] if mode=="min_cost" else
                           pace["optimal_value"]-hub["physical_replay"]["coverage"])
                    label="zQ_minus_zP" if mode=="min_cost" else "PhiP_minus_hub_physical_coverage"
                    add("hub_quality",scope,mode,label,city,d)
                if not pace:
                    continue
                for name in ("PACE-Greedy","Degree","OD-Freq"):
                    if name not in runs:
                        continue
                    h=runs[name]
                    d=None
                    if pace["status"]=="optimal" and h.get("replay_valid"):
                        d=h["objective"]-pace["optimal_value"]
                        if mode=="max_cov":
                            d=-d
                    add("heuristic_quality",scope,mode,name+"_quality_loss",city,d)
    results=[]
    for (family,scope,mode,metric),rows in sorted(groups.items()):
        observed=[d for _,d in rows if d is not None]
        by_city=defaultdict(list)
        for city,d in rows:
            if d is not None:
                by_city[city].append(d)
        for unit,values in (("instance",observed),("city_median",[median(v) for v in by_city.values()])):
            key="|".join((family,scope,mode,metric,unit))
            seed=BASE_SEED+int.from_bytes(sha256(key.encode()).digest()[:4],"big")
            res=dict(family=family,stage=scope,mode=mode,metric=metric,unit=unit,
                     scheduled_pairs=len(rows),eligible_pairs=len(observed),cities=len(by_city),seed=seed,
                     n=len(values),p=None,p_holm=None)
            if values:
                res.update(signed_rank(values),**bootstrap(values,seed),
                           median_difference=median(values),positive=sum(v>0 for v in values),
                           negative=sum(v<0 for v in values))
            results.append(res)
    for family,unit in {(r["family"],r["unit"]) for r in results}:
        holm([r for r in results if (r["family"],r["unit"])==(family,unit)])
    return results

