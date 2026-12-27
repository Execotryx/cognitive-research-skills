"""The learning channel accepts only unaided, non-release records."""
from collections import Counter
from pinned import BANK, VIEWS, ORDERS, check, digest, dump, lr, _token, decision, saved, v2
from capture import unaided, strict_tally
from repair_reward import Reward

def learning_rows(bank,snap):
    check(snap.panel in ("archive","development","pilot"),"sealed testing panel")
    return unaided(bank,snap)

def analyze(bank,snap):
    rows=learning_rows(bank,snap)
    summary=strict_tally(bank,rows)
    summary.update(arm=snap.arm,channel="unaided",commit=snap.commit)
    totals=Counter()
    ledger=[]
    for c,g in bank.items():
        by={}
        for v,i in g.items():
            raw=rows[c][v]
            y={k:_token(t) for k,t in lr.targets(i).items()}
            pred=decision.answers(i,raw)
            hits={k for k in y if pred.get(k)==y[k]}
            ok=v2.score_response(i,raw)["valid"]
            changes={k for k in y if _token(lr.targets(g["base_plain"])[k])!=_token(lr.targets(g["edit_plain"])[k])}
            by[v]=dict(correct=hits,valid=ok)
            totals.update(fields=len(y),typed_hits=len(hits),valid_hits=len(hits)*ok,
                          changing_n=len(changes),changing_hits=len(hits & changes),
                          valid_changing=len(hits & changes)*ok)
            ledger.append(dict(arm=snap.arm,case=c,view=v,valid=ok,raw_sha256=digest(raw),
                               correct=sorted(hits),missed=sorted(set(y)-hits),missing=sorted(set(y)-set(pred)),
                               changing=sorted(changes),changed_target_hits=sorted(hits & changes)))
        for k in changes:
            both=0
            for order in ORDERS:
                pair=[by[s+"_"+order] for s in ("base","edit")]
                correct=all(k in q["correct"] for q in pair)
                usable=int(correct and all(q["valid"] for q in pair))
                both+=usable
                totals.update(paired_n=1,paired=int(correct),paired_valid=usable)
            totals.update(changing_fields=1,all_orders=int(both==len(ORDERS)))
    summary.update(totals)
    # A stand-alone answer is not an edit. No counterfactual reward from a different prompt.
    summary["revision_reward"]=None
    return summary,ledger

def compare(bank,old,new):
    a=learning_rows(bank,old)
    b=learning_rows(bank,new)
    check((old.run,old.panel)==(new.run,new.panel),"unmatched diagnostic comparison")
    counts=Counter()
    ledger=[]
    for c,g in bank.items():
        for v,i in g.items():
            truth={k:_token(y) for k,y in lr.targets(i).items()}
            def hits(raw):
                pred=decision.answers(i,raw)
                return {k for k in truth if pred.get(k)==truth[k]}
            before,after=hits(a[c][v]),hits(b[c][v])
            oldok,newok=[v2.score_response(i,r)["valid"] for r in (a[c][v],b[c][v])]
            gained,lost=after-before,before-after
            counts.update(gains=len(gained),losses=len(lost),preserved=len(before&after),
                          gained_valid=int(newok and not oldok),lost_valid=int(oldok and not newok))
            ledger.append(dict(case=c,view=v,gains=sorted(gained),losses=sorted(lost),
                               preserved=sorted(before&after),valid_before=oldok,valid_after=newok))
    return dict(counts),ledger

def archive_reward(parent,revision):
    """Preserve the frozen graded repair objective on explicitly paired unassisted edits only."""
    a,b=learning_rows(BANK,parent),learning_rows(BANK,revision)
    check(parent.panel==revision.panel=="archive" and parent.arm==revision.arm
          and parent.arm in ("plain","guided") and a==saved()[0][parent.arm],"wrong archived parent")
    check(parent.run==revision.run and revision.binding==digest(dump(["revision",parent.commit])),
          "unaided edit must be bound to this draft")
    scored=Reward.from_arm(parent.arm).compare(b)
    return {k:scored["summary"][k] for k in ("reward","gains","losses","missed","protected_rows")}
