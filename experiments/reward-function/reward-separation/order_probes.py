"""Supplementary order and contrast probes. Each group uses eight ordinary v2 presentations."""
from itertools import permutations, product
from copy import deepcopy
from functools import lru_cache
import random
from pinned import (panels, make, ans, check, obs, cases, digest, VIEWS, spent, parse, HOME, RELEASE)

@lru_cache(maxsize=1)
def pilot_ids():
    # Entire pilot draw, including unused twins and test types, is excluded from release.
    plan=parse((HOME/"evidence"/"plan.json").read_bytes())
    return frozenset(panels.test_observations(panels.suite(plan["seed"],"skill",spent())))

def mix_pair(r,start,end):
    a,b,w=r.randint(30,65),r.randint(25,70),r.randint(21,92)
    def point(bal):
        dl=8+2*bal
        # Both rows always qualify L alone. The decline in H affects the decision and the tie.
        d={"old":{"L":[a*w,100*w],"H":[b*w,100*w]},
           "new":{"L":[(a+dl)*w,100*w],"H":[(b-8)*w,100*w]}}
        name={-2:"down",0:"flat",2:"up"}[bal]
        follow={-2:["old"],0:["old","new"],2:["new"]}[bal]
        return make("mix",dict(successes_and_total=d),ans(name,["L"],dict(pooled=bal,L=dl,H=-8,balanced=bal),follow))
    return point(start),point(end)

def audit_pair(r,duplicate):
    p,q,u,v=r.sample("abcdefghijklmnopqrstuvwxyz",4)
    t=r.randint(17,60)
    def point(n):
        def row(run,seconds):
            return ["log",run,2,"W","cold",seconds]
        d={"D":row(v,t),"C":row(q if not duplicate or n else p,t),"B":row(u,4 if duplicate else 5+n),
           "A":row(p,t)}
        d["D"][2]=3
        reps=["A","B"]+([] if duplicate and not n else ["C"])
        passing=1 if duplicate or not n else 0
        follow=[x for x in reps if x!="B" or not passing]
        return make("audit",{"records_type_run_version_workload_state_seconds":d},
                    ans("contradicted",reps,dict(passing=passing,failing=len(follow)),follow))
    return point(0),point(1)

def timing_pair(r,flip):
    t=r.randint(101,601)
    def point(y):
        d={"00":2*t,"11":t,"10":2*t,"01":t if y else 2*t}
        if flip:
            d["10"],d["01"]=d["01"],d["10"]
        return make("time",d,ans("unique",["C" if flip else "B"] if y else ["I"],
            dict(saved=t,speedup=2,interaction=0 if y else -t),[]))
    return point(0),point(1)

def extra(seed,seen):
    r=random.Random(digest(seed+"/supplement"))
    seen=set(seen)
    groups=[]
    def pair(fn):
        for _ in range(500):
            q=fn()
            ids={obs(i.card) for i in q}
            if len(ids)==2 and not ids&seen:
                seen.update(ids)
                check(panels.audit.differences(q[0].card,q[1].card)==1,"non-atomic pair")
                return q if r.randrange(2) else q[::-1]
        raise RuntimeError("no unused pair")
    def add(family,label,k,a,b):
        g=cases.make_group(a,b)
        groups.append(panels.Group("extra/"+label+"/"+str(k),family,"extra","X",label,k,g,dict.fromkeys(VIEWS,None)))
    for j,(s,t) in enumerate(((0,2),(-2,0),(2,-2))):
        x,y=pair(lambda:mix_pair(r,s,t))
        def perm(i,order,rv,nv):
            c=deepcopy(i.card)
            c["decisions"]=list(order)
            if rv: c["result_options"].reverse()
            if nv: c["next_options"].reverse()
            return cases.Item(c,i.key)
        for k,arg in enumerate(product(permutations(("up","down","flat")),range(2),range(2))):
            add("mix",f"balance{j}",k,perm(x,*arg),perm(y,*arg))
    for k in (0,1):
        add("audit","duplicate" if k else "threshold",0,*pair(lambda:audit_pair(r,k)))
        add("time","cache" if k else "batch",0,*pair(lambda:timing_pair(r,k)))
    check(len(groups)==76,"supplement missing")
    return groups

def observations(groups):
    return {obs(x.g[s+"_plain"].card) for x in groups if x.kind in ("trial","extra") for s in ("base","edit")}

def draw(seed,excluded=(),mode="skill",*,expanded=False):
    seen=set(excluded)|spent()|pilot_ids()
    if expanded:
        import fresh
        base=fresh.suite(seed,mode,seen)
    else:
        base=panels.suite(seed,mode,seen)
    extras=extra(seed,seen|observations(base))
    if mode=="repair":
        pools=panels.old_drafts()
        from dataclasses import replace
        extras=[replace(x,draft=dict.fromkeys(VIEWS,pools[x.family][0])) for x in extras]
    gs=base+extras
    ids=observations(gs)
    check(len(ids)==206 and not ids.intersection(seen),"held-out overlap or missing observation")
    check(len(gs)==len(set(x.name for x in gs))=={"skill":327,"repair":674}[mode],"missing release groups")
    return gs
