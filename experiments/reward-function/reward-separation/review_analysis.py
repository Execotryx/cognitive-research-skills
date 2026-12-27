"""Post-hoc descriptive audit. These diagnostics have no authority over either gate."""
import sys
from collections import Counter
import live_trial as pilot
from pinned import HOME, VIEWS, parse, dump, check, decision, v2, _token
from writeout import report

def summarize(bank,arm,data):
    counts=Counter()
    records=[]
    for c,group in bank.items():
        for v,i in group.items():
            first,repeat,assist=(data[k][c][v] for k in pilot.STAGES)
            rows={"draft":first,"retry":repeat,"assisted":assist}
            target=_token(i.key["result"])
            values={}
            row=dict(arm=arm,case=c,view=v)
            counts["n"]+=1
            for k,raw in rows.items():
                values[k]=val=decision.answers(i,raw).get("result")
                ok=v2.score_response(i,raw)["valid"]
                status=("absent_or_invalid_field" if val is None else "wrong_set" if val!=target
                        else "valid_correct" if ok else "correct_in_invalid_answer")
                counts[k+"_"+status]+=1
                row[k]=status
            x,y,z=values.values()
            indicators=dict(same_text_as_draft=first==assist,same_text_as_retry=repeat==assist,
                            same_wrong_set_as_draft=x is not None and x==z and z!=target,
                            same_wrong_set_as_retry=y is not None and y==z and z!=target,
                            draft_wrong_typed=x is not None and x!=target,
                            changed_to_correct_from_draft=x!=target and z==target,
                            changed_to_correct_from_retry=y!=target and z==target,
                            lost_correct_from_retry=y==target and z!=target,
                            lost_correct_from_draft=x==target and z!=target)
            counts.update({k:int(b) for k,b in indicators.items()})
            row.update(indicators)
            records.append(row)
    for k in ("draft","retry","assisted"):
        for suffix in ("valid_correct","correct_in_invalid_answer","wrong_set","absent_or_invalid_field"):
            counts[k+"_"+suffix]+=0
    return dict(arm=arm,**counts),records

def run(build=False):
    ev=pilot.EV
    seed=parse((ev/"plan.json").read_bytes())["seed"]
    bank,_=pilot.cohort(seed)
    metrics=[];rows=[]
    for a in pilot.ARMS:
        data={}
        for k in pilot.STAGES:
            w,idx=pilot.rows(bank,seed,a,k,data.get("raw"))
            data[k]=pilot.rawmap(w,idx,ev/(a+"."+k+".trace.jsonl"))
        counts,r=summarize(bank,a,data)
        check(counts["n"]==48,"broken pairing")
        metrics.append(counts);rows.extend(r)
    report("review-uptake.json",metrics,build)
    report("review-uptake.csv",rows,build)
if __name__=="__main__":
    run("--build" in sys.argv)
