"""Frozen matched local pilot. No sampling, no retries and no release authority."""
import sys, random, secrets
from pathlib import Path
from pinned import (HOME, newfile, parse, dump, lines, fresh, check, sha, digest, saved, panels, V2, VIEWS,
                    canonical, propose, render, ALTERNATES, ADDED, task, RESULT, HISTORICAL)
sys.path.insert(0,str(HOME/"source"))
from public_result import compute

EV=HOME/"evidence"
WEIGHTS="aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223"
RUNNER="3222773022c932fb64533327059a872b8f6433a3b5af2571a58b44665be89b0e"
TESTS={"audit":"duplicate","drop":"inclusive","mix":"balanced","notes":"tie_ram",
       "probe":"budget","time":"missing"}
ARMS=("incumbent","rule")
STAGES=("raw","retry","assist")
def guides():
    _,a,_=propose(saved()[0]["guided"])
    check(a["candidate"].count(ADDED)==1,"missing proposed edit")
    return {"incumbent":a["incumbent"],"rule":a["candidate"].replace(ADDED,ALTERNATES["rule"])}
def spec(seed):
    return dict(seed=seed,arms={k:digest(v) for k,v in guides().items()},tests=TESTS,
                guide_change=ALTERNATES["rule"],pretool="raw",retry_control="same raw draft with result unavailable",
                assist="same raw draft with automatic public result set",budget=192,
                paid_calls=0,mode="greedy, thinking disabled, no tools in worker",width=24,threads=4,
                model=WEIGHTS,runner=RUNNER,v2=V2,parent=HISTORICAL,calculator=RESULT,
                sources={f:sha(HOME/f) for f in ("pinned.py","live_trial.py")})
def cohort(seed):
    allgroups=fresh(seed)
    selected=[x for x in allgroups if x.kind=="trial" and x.lot=="A" and x.twin==0 and TESTS[x.family]==x.test]
    check(len(selected)==6 and set(x.family for x in selected)==set(TESTS),"pilot selection")
    return {x.family:x.g for x in selected},panels.test_observations(allgroups)
def rows(bank,seed,arm,stage,raw=None):
    guide=guides()[arm]
    index=[]
    for c,g in bank.items():
        for v in VIEWS:
            index.append((c,v))
    random.Random(seed+"/matched").shuffle(index)
    jobs=[]
    for c,v in index:
        i=bank[c][v]
        prompt=render(i,guide)
        if stage!="raw":
            f=task(i.card)
            packet={"draft":raw[c][v],"calculator_result":None if stage=="retry" else compute(f,i.card["data"])}
            prompt += ("\nReview this draft against the case. A null calculator_result means no calculation is supplied. "
                      "Otherwise the supplied array is a calculation of the result set only. "
                      "Verify every field independently, correct errors and return the final four-key JSON object only.\n"
                      +dump(packet).replace("<",r"\u003c").replace(">",r"\u003e"))
        x=digest(dump([seed,c,v]))
        jobs.append(dict(id=digest(dump([arm,stage,x,prompt]))[:24],seed=int(x[:7],16),prompt=prompt))
    check(len({x["id"] for x in jobs})==len(index)==48,"job coverage")
    return jobs,index
def rawmap(jobs,index,path):
    traces=[parse(z) for z in path.read_bytes().splitlines()]
    check(len(traces)==len(index)==len(jobs)==48,"missing completions")
    raw={}
    for n,(r,j,(c,v)) in enumerate(zip(traces,jobs,index,strict=True)):
        check(r["id"]==j["id"] and r["seed"]==j["seed"] and type(r["raw"]) is str,"trace id")
        check((r["block"],r["slot"])==divmod(n,24) and len(r["generated_ids"])<=192 and
              r["stop"] in ("limit","eog") and (r["stop"]!="limit" or len(r["generated_ids"])==192),"trace shape")
        raw.setdefault(c,{})[v]=r["raw"]
    return raw
def run(action,arm=None):
    p=EV/"plan.json"
    if action=="plan":
        newfile(p,dump(spec(secrets.token_hex(24)))+"\n")
    plan=parse(p.read_bytes())
    seed=plan["seed"]
    check(plan==spec(seed),"pilot plan drift")
    bank,_=cohort(seed)
    for a in ARMS if arm is None else [arm]:
        raw=None
        for stage in STAGES[:1] if action=="plan" else STAGES:
            prefix=a+"."+stage
            jobs,index=rows(bank,seed,a,stage,raw)
            work=EV/(prefix+".work.jsonl")
            if action=="plan" or action=="branch" and stage!="raw":
                newfile(work,lines(jobs))
            check(work.read_bytes()==lines(jobs).encode(),"work drift")
            if action=="check" or action=="branch" and stage=="raw":
                t=EV/(prefix+".trace.jsonl")
                observed=rawmap(jobs,index,t)
                if stage=="raw":
                    raw=observed
                    receipt=EV/(a+".before-tools")
                    if action=="branch":
                        newfile(receipt,sha(t)+"\n")
                    check(receipt.read_text().strip()==sha(t),"draft changed after tool access")
            print(prefix,sha(work),flush=True)
if __name__=="__main__":
    run(*sys.argv[1:])
