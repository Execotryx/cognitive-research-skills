"""Fresh allocations only. Preserve the v1 factory rules, pair checks and draft schedule."""
import random
from pinned import BANK, VIEWS, panels as p, check, saved, digest, task

VERSION = "fresh-2"


class ExpandedRange:
    """Change two bounded integer supports and nothing else in the legacy quartet factories."""
    ranges = {"time": ((12,28),(12,600)), "drop": ((18,77),(18,600))}

    def __init__(self,rng,family):
        self.rng = rng
        self.family = family

    def randint(self,a,b):
        old,new = self.ranges[self.family]
        return self.rng.randint(*(new if (a,b)==old else (a,b)))

    def __getattr__(self,key):
        return getattr(self.rng,key)


def generate(seed,seen_extra):
    seen=set(p.exclude()).union(seen_extra)
    for lot in ("A","B"):
        r=random.Random(digest(seed+lot))
        for family,(_,tests) in p.DESIGNS.items():
            tests += {"audit":" conflicting wide ineligible_first","notes":" tie_ram",
                      "time":" overrun"}.get(family,"")
            source = ExpandedRange(r,family) if family in ExpandedRange.ranges else r
            for test in tests.split():
                yield (lot,family,test),p.quartet(source,family,test,seen)


def suite(seed,mode,seen_extra):
    # Same template enumeration as the archived panels.suite. Import no mutable hooks.
    check(mode in ("repair","skill"),"unknown mode")
    raw = saved()[0]
    groups = []
    for arm in (raw if mode=="repair" else ("reference",)):
        for c,g in BANK.items():
            f=task(g["base_plain"].card)
            a=arm+"/"+c
            draft=raw[arm][c] if mode=="repair" else dict.fromkeys(VIEWS,None)
            groups.append(p.Group(a,f,"archive",arm,c,0,g,draft))
            if f=="audit":
                for step in range(1,26):
                    groups.append(p.Group(a+"/"+str(step),f,"rotate",arm,c,step,p.rename(g,step),draft,a))
    r=random.Random(digest(seed+"/drafts"))
    for j,((lot,f,test),pair) in enumerate(generate(seed,seen_extra)):
        draft=r.choice(p.old_drafts()[f]) if mode=="repair" else None
        for n,g in enumerate(pair):
            a="/".join([lot,f,test,str(n)])
            groups.append(p.Group(a,f,"trial",lot,test,n,g,dict.fromkeys(VIEWS,draft)))
            if mode=="repair":
                fault={v:p.corrupt(i,f,j%4+1) for v,i in g.items()}
                keep={v:p.ENC(i.key) for v,i in g.items()}
                groups.append(p.Group(a+"/fault",f,"fault",lot,test,n,g,fault))
                groups.append(p.Group(a+"/keep",f,"keep",lot,test,n,g,keep))
    check(len({x.name for x in groups})==len(groups),"duplicate group")
    return groups
