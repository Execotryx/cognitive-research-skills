"""Replay all 480 answers, with partial repairs and provenance controls."""
import sys
from pinned import (HOME, BANK, VIEWS, saved, check, digest, dump, HISTORICAL, v2, lr, verify_parent,
                    V2, ORDERS, sha)
from capture import seal_raw, unaided, branch, strict_tally
import feedback as fb
import performance as perf
from writeout import report
from field_eval import keyless_rows
from inputs import corrections
from repair_reward import Reward
from copy import deepcopy
from dataclasses import replace
from collections import Counter

def rejects(fn):
    try:
        fn()
    except (ValueError,TypeError):
        return True
    raise AssertionError("invalid test input was accepted")

def capture(arm,rows):
    return seal_raw(BANK,rows,run="archive",arm=arm,panel="archive",binding=HISTORICAL)

def run(build=False):
    source,meta,original=verify_parent()
    strict={(row["case"],row["arm"]):row for row in original["details"]}
    learned=[]; fields=[]; performance=[]; tools=[]; challenges={}; arms={}; ids=set()
    repaired=[]
    for arm,raw in source.items():
        s=capture(arm,raw)
        arms[arm]=s
        a,log=fb.analyze(BANK,s)
        learned.append(a)
        fields.extend(log)
        for row in log:
            c,v=row["case"],row["view"]
            m=meta[c,arm,v]
            row.update(id=m["id"],seed=m["seed"],stop=m["stop"])
            ids.add(m["id"])
        # Exact response-level comparison with the frozen source, including aliases/fences.
        for c,g in BANK.items():
            current=v2.score_group(g,raw[c])
            old=strict[c,arm]
            check(all(current[k]==old[k] for k in current if k!="items"),"old group score")
            for v,out in current["items"].items():
                prior=old["items"][v]
                check(prior["id"]==meta[c,arm,v]["id"] and all(prior[k]==out[k] for k in out),"old item score")
        val=perf.apply_calculator(BANK,s)
        t,receipts=perf.audit(BANK,s,val)
        tools.extend(receipts)
        performance.append(t)
        check(t["calls"]==a["valid"]==t["returned_correct"] and t["other_blocks_before"]==t["other_blocks_after"],
              "unexpected calculator effect")
        # A vulnerable call is run solely to reproduce the leakage. Never output this as feedback.
        r=Reward.from_arm(arm)
        leaked=r.compare(val.read(BANK))["summary"]
        check(leaked["reward"]>0,"challenge no longer discriminates")
        rejects(lambda:fb.archive_reward(s,val))
        rejects(lambda:fb.analyze(BANK,val))
        rejects(lambda:fb.compare(BANK,s,val))
        rejects(lambda:fb.analyze(BANK,replace(val,channel="unaided",parent="")))
        none=perf.apply_calculator(BANK,s,failed=True)
        outage,failed=perf.audit(BANK,s,none)
        check(outage["n"]==outage["failed"]==240 and outage["result_wins"]==0 and
              outage["exact_answers"]==a["exact_answers"],"outage changed denominator")
        for stage in ("retry","assisted"):
            after=branch(BANK,s,raw,stage)
            rejects(lambda:fb.analyze(BANK,after))
            rejects(lambda:fb.archive_reward(s,after))
        rejects(lambda:perf.verify_log(BANK,s,val,receipts[1:]))
        rejects(lambda:perf.verify_log(BANK,s,val,receipts+[receipts[0]]))
        bad=deepcopy(receipts)
        entries=[z for z in bad if z["tool"]["status"]=="ok"]
        entries[0]["tool"]["request"]["data"]={}
        rejects(lambda:perf.verify_log(BANK,s,val,bad))
        bad=deepcopy(receipts);bad[0]["tool"]["result"]=["fabricated"]
        rejects(lambda:perf.verify_log(BANK,s,val,bad))
        rejects(lambda:perf.audit(BANK,s,branch(BANK,s,raw,"result_only")))
        # The operational revision endpoint requires the exact parent and an unaided receipt.
        def revision(rows):
            return seal_raw(BANK,rows,run=s.run,arm=s.arm,panel=s.panel,binding=digest(dump(["revision",s.commit])))
        check(fb.archive_reward(s,revision(raw))["reward"]==0,"unchanged answer rewarded")
        fixes=Counter()
        example=None
        for c,g in BANK.items():
            for v,i in g.items():
                if lr.envelope(raw[c][v]) is None:
                    fixes["unreadable"]+=1
                    continue
                for _,fix in corrections.fixes(i,raw[c][v]):
                    z=r.patch(c,v,fix)
                    fixes.update(tested=1,positive=int(z["reward"]>0),negative=int(z["reward"]<0))
                    if z["reward"]>0 and example is None:
                        example=deepcopy(raw)
                        example[c][v]=fix
                    repaired.append(dict(arm=arm,id=meta[c,arm,v]["id"],case=c,view=v,field=z["gains"][0],
                                         reward=z["reward"],label="synthetic isolated correction"))
        check(fb.archive_reward(s,revision(example))["reward"]>0,"positive repair control not recognized")
        check(fixes["negative"]==0,"repair sign")
        check(fb.analyze(BANK,s)[0]==a and raw==unaided(BANK,s),"learning changed")
        challenges[arm]=dict(unsafe_assisted_reward=leaked["reward"],corrected_answers=leaked["gains"],
                              actual_assisted_reward=None,failed_tool_rows=outage["failed"],
                              outage_gains=outage["exact_wins"],synthetic=dict(fixes))
    check(len(ids)==len(fields)==480 and len(repaired)==2286,"saved panel coverage")
    check(sum(r["reward"]>0 for r in repaired)==1340,"old repair objective changed")
    check(sum(x["result_wins"] for x in performance)==223 and sum(x["exact_wins"] for x in performance)==3,
          "counterfactual replay drift")
    check([x["valid"] for x in learned]==[90,175] and [x["typed_hits"] for x in learned]==[255,303],
          "typed hit replay")
    check(not any(x["exact_groups"] for x in learned+performance),"v2 drift")
    delta,changes=fb.compare(BANK,arms["plain"],arms["guided"])
    rejects(lambda:perf.audit(BANK,arms["plain"],perf.apply_calculator(BANK,arms["guided"])))
    blind=capture("heldout_default",keyless_rows())
    baseline,_=fb.analyze(BANK,blind)
    bperf,_=perf.audit(BANK,blind,perf.apply_calculator(BANK,blind))
    check(baseline["typed_hits"]==392 and baseline["paired_valid"]==0 and
          bperf["paired_after"]==bperf["pairs"]==88 and bperf["exact_groups"]==0,"blind comparison drift")
    bundle=dict(strict_scorer=V2,learning=learned,performance=performance,cross_arm_diagnostics=delta,
                shortcut=dict(raw=baseline,performance=bperf),challenge=challenges,
                archived_decision="replay only",review_eligible=False,automatic_promotion=False)
    report("archive.json",bundle,build)
    report("archive-learning.csv",fields,build)
    report("archive-comparison.csv",changes,build)
    report("archive-tool.jsonl",tools,build)
    report("repair-controls.csv",repaired,build)

if __name__=="__main__":
    run("--build" in sys.argv)
