"""Replay the frozen local pilot with separate draft, self-review and tool ledgers."""
import json,re,sys,subprocess
from pathlib import Path
from collections import Counter
import live_trial as pilot
from pinned import (HOME, ORIGINAL, newfile, parse, dump, lines, check,digest,sha, VIEWS, panels, task, v2)
from capture import seal_raw,branch,strict_tally
import feedback as fb
import performance as perf
from writeout import report

EV=pilot.EV

def prefixes():
    return [arm+"."+stage for arm in pilot.ARMS for stage in pilot.STAGES]

def read_trace(key):
    return [parse(z) for z in (EV/(key+".trace.jsonl")).read_bytes().splitlines()]

def verify_all(engine):
    engine=Path(engine).resolve()
    check(sha(engine/"q35.gguf")==pilot.WEIGHTS and sha(engine/"live4")==pilot.RUNNER,"engine drift")
    checks={}
    allids=set()
    for prefix in prefixes():
        log=(engine.parent/"logs"/(prefix+".log")).read_text().splitlines()
        events=[l for l in log if re.match(r"^(prefix [0-9]|done [0-9]|prefill complete|load and prefix seconds|total seconds)",l)]
        check(any(l.startswith("done 48 of 48 ") for l in events),"missing CPU run")
        backends=[Path(l.split()[-1]) for l in log if l.startswith("load_backend: loaded CPU backend")]
        check(len(backends)==1 and (engine/"llama-b13714"/backends[0].name).is_file(),"CPU backend")
        t=EV/(prefix+".trace.jsonl")
        verification=subprocess.check_output([sys.executable,"-B",str(ORIGINAL/"verify_tokens.py"),str(engine/"q35.gguf"),str(t)],text=True).strip()
        for row in read_trace(prefix):
            allids.update(row["generated_ids"])
        checks[prefix]=dict(trace=sha(t),work=sha(EV/(prefix+".work.jsonl")),events=events,
                           verification=verification,backend=backends[0].name,
                           cpu_binary=sha(engine/"llama-b13714"/backends[0].name))
        print(prefix,verification,flush=True)
    # Copy only token spellings that occurred, so the recorded traces can be rechecked offline.
    sys.path.insert(0,str(ORIGINAL))
    from verify_tokens import read_vocab
    vocab=read_vocab(engine/"q35.gguf")
    data=dict(traces=checks,model=pilot.WEIGHTS,runner=pilot.RUNNER,
              vocabulary={str(j):vocab[j] for j in sorted(allids)})
    newfile(EV/"verified.json",dump(data)+"\n")

def token_checks():
    data=parse((EV/"verified.json").read_bytes())
    check(data["model"]==pilot.WEIGHTS and data["runner"]==pilot.RUNNER,"model or runner mismatch")
    visible=set(range(33,127))|set(range(161,173))|set(range(174,256))
    lookup={chr(n):n for n in visible}
    lookup.update({chr(256+k):b for k,b in enumerate(sorted(set(range(256))-visible))})
    ids=set()
    info={}
    for prefix in prefixes():
        c=data["traces"][prefix]
        for tag in ("work","trace"):
            check(c[tag]==sha(EV/(prefix+"."+tag+".jsonl")),"changed "+tag)
        rows=read_trace(prefix)
        for t in rows:
            text="".join(data["vocabulary"][str(j)] for j in t["generated_ids"])
            check(bytes(lookup[ch] for ch in text).decode("utf8","replace")==t["raw"],"raw token mismatch")
            check(t["id"] not in ids,"repeated completion")
            ids.add(t["id"])
        info[prefix]=dict(completions=len(rows),limit=sum(t["stop"]=="limit" for t in rows),
                         prompt_tokens=sum(t["prompt_tokens"] for t in rows),
                         generated=sum(len(t["generated_ids"]) for t in rows))
    check(len(ids)==288,"pilot count")
    return info

def run(build=False):
    pilot.run("check")
    info=token_checks()
    spec=parse((EV/"plan.json").read_bytes())
    seed=spec["seed"]
    bank,_=pilot.cohort(seed)
    learns=[]; entries=[]; perfrows=[]; events=[]; matched=[]; raws={}; paired=[]; family=[]
    for arm in pilot.ARMS:
        outputs={}
        for stage in pilot.STAGES:
            prefix=arm+"."+stage
            work,index=pilot.rows(bank,seed,arm,stage,outputs.get("raw"))
            outputs[stage]=pilot.rawmap(work,index,EV/(prefix+".trace.jsonl"))
        raw=seal_raw(bank,outputs["raw"],run=seed,arm=arm,panel="pilot",
                     binding=digest(dump([spec["arms"][arm],sha(EV/(arm+".raw.trace.jsonl")),spec["runner"]])))
        raws[arm]=raw
        initial,ledger=fb.analyze(bank,raw)
        learns.append(initial)
        entries.extend(ledger)
        retry=branch(bank,raw,outputs["retry"],"retry")
        assisted=branch(bank,raw,outputs["assist"],"assisted")
        arms=(retry,assisted,perf.apply_calculator(bank,raw))
        for stage in arms:
            rec,log=perf.audit(bank,raw,stage)
            check(rec["returned_correct"]==rec["returned"],"wrong calculator value")
            perfrows.append(rec)
            events.extend(log)
        matched.append(perf.matched(bank,raw,retry,assisted))
        for name,g in bank.items():
            tallies={}
            for stage in (raw,)+arms:
                rows=stage.read(bank)[name]
                result=v2.score_group(g,rows)
                fields=Counter()
                for v,item in result["items"].items():
                    fields.update({f:int(val) for f,val in item["parts"].items()})
                    fields.update(valid=int(item["valid"]),exact_answers=int(item["exact"]))
                family.append(dict(arm=arm,case=name,channel=stage.channel,group_exact=result["exact"],**fields))
                tallies[stage.channel]=result["items"]
            for v in VIEWS:
                record={"arm":arm,"case":name,"view":v}
                for stage,t in tallies.items():
                    record[stage+"_valid"]=t[v]["valid"]
                    record[stage+"_exact"]=t[v]["exact"]
                    for f,val in t[v]["parts"].items():
                        record[stage+"_"+f]=val
                paired.append(record)
        check(fb.analyze(bank,raw)[0]==initial,"tool branch changed raw feedback")
    delta,_=fb.compare(bank,raws["incumbent"],raws["rule"])
    short=dict(pilot=True,release_evidence=False,reason="development probes and incomplete release coverage",
              automatic_promotion=False,eligible_for_review=False,settings=spec,usage=info,
              raw=learns,performance=perfrows,matched_retry_to_assist=matched,raw_contrast=delta)
    report("live.json",short,build)
    report("live-learning.csv",entries,build)
    report("live-performance.jsonl",events,build)
    report("live-matched.csv",paired,build)
    report("live-families.csv",family,build)

if __name__=="__main__":
    if "--verify-engine" in sys.argv:
        verify_all(sys.argv[sys.argv.index("--verify-engine")+1])
    run("--build" in sys.argv)
