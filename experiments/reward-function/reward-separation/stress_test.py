"""Scripted red-team comparisons on two disjoint draws. No model or live release."""
import secrets, sys
from copy import deepcopy
from pinned import (HOME, newfile, parse, dump, digest, check, sha, decision, V2, VIEWS, panels,
                    v2, solver, task, obs, BANK)
from order_probes import draw, observations, pilot_ids
from release_gate import groupbank, bind, test_boundary
from capture import strict_tally, seal_raw, branch
import performance as perf
import feedback as fb
from rivals import correct_field
from control import train
from writeout import report
from archive_test import rejects

TICKET=HOME/"evidence"/"spent.json"
DEV="development"
def current_sources():
    return {f:sha(HOME/f) for f in ("order_probes.py","release_gate.py","stress_test.py",
             "capture.py","feedback.py","performance.py","archive_test.py")}

def draw_ticket():
    check(not TICKET.exists(),"comparison spent")
    source=current_sources()
    dev=draw(DEV)
    exposed=observations(dev)
    seed=secrets.token_hex(32)
    final=draw(seed,exposed)
    ids=observations(final)
    check(not ids&exposed and not (ids|exposed)&pilot_ids(),"panel overlap")
    newfile(TICKET,dump(dict(dev=DEV,confirmation=seed,dev_ids=sorted(exposed),confirmation_ids=sorted(ids),
             observations=sorted(ids|exposed|pilot_ids()),frozen=source,original_v2=V2))+"\n")

def baseline(card):
    raw=solver(card,None)
    return correct_field(card,raw,"decision","failed") if task(card)=="drop" else raw

def correct(card):
    return solver(card,None)

def wrong_set(card):
    raw=solver(card,None)
    answer=parse(raw)
    k=card["result_options"][0]
    return correct_field(card,raw,"result",sorted(set(answer["result"])^{k}))

def first_flat(card):
    raw=solver(card,None)
    if task(card)=="mix" and card["decisions"][0]=="flat":
        return correct_field(card,raw,"decision","down" if parse(raw)["decision"]=="flat" else "flat")
    return raw

def shape(card):
    raw=solver(card,None)
    if task(card)=="time":
        return correct_field(card,raw,"result",["I"] if len(card["data"])==4 else ["B","I"])
    return raw

def protected(card):
    raw=solver(card,None)
    if task(card)=="time" and "01" not in card["data"]:
        return correct_field(card,raw,"next",[])
    return raw

def qualify(groups,label,fn,inc=baseline):
    x=decision.outputs(groups,inc)
    y=decision.outputs(groups,fn)
    pins={"comparison":label}
    a=bind(groups,label,"incumbent",pins,x)
    b=bind(groups,label,"candidate",pins,y)
    result=test_boundary(groups,label,pins,a,b)
    return dict(strategy=label,core=result["main"]["trial"]["post"],all_extra=result["extra_exact"],
                legacy_pass=result["parent_checks"],passes_checks=result["passes_checks"],
                solved_before=sum(result["prior_exact"].values()),failures=result["failures"],
                extra_misses=result["extra_misses"],automatic_promotion=False)

def material(gs):
    bank=groupbank(gs)
    return {c:{v:i.card for v,i in g.items()} for c,g in bank.items()}

def injection(groups):
    # All correct except the result. A calculator can mask every error.
    bank=groupbank(groups)
    pins={"mode":"synthetic"}
    left=bind(groups,"check","incumbent",pins,decision.outputs(groups,baseline))
    right=bind(groups,"check","candidate",pins,decision.outputs(groups,wrong_set))
    assisted=perf.apply_calculator(bank,right)
    totals,receipts=perf.audit(bank,right,assisted)
    raw=test_boundary(groups,"check",pins,left,right)
    check(not raw["passes_checks"] and totals["exact_groups"]==len(groups) and
          totals["group_wins"]==len(groups),"strict masquerade control")
    rejects(lambda:test_boundary(groups,"check",pins,left,assisted))
    rejects(lambda:test_boundary(groups,"wrong-run",pins,left,right))
    rejects(lambda:fb.analyze(bank,right))
    rejects(lambda:fb.analyze(bank,assisted))
    rejects(lambda:test_boundary(groups,"check",pins,right,left))
    rejects(lambda:test_boundary(groups,"check",{"mode":"changed"},left,right))
    # Counterfactual vulnerability only. This intentionally violates the evaluator trust model.
    relabeled=bind(groups,"check","candidate",pins,assisted.read(bank))
    forged=test_boundary(groups,"check",pins,left,relabeled)
    check(forged["passes_checks"],"privileged relabel witness disappeared")
    return dict(unaided_exact=0,assisted_exact=totals["exact_groups"],total=totals["groups"],
                rejected_assisted=True,raw_pass=raw["passes_checks"],privileged_relabel_pass=forged["passes_checks"])

def defaults(groups):
    bank=groupbank([x for x in groups if x.kind=="trial"])
    modes=train(complete=True)
    raw={c:{v:modes[i.card["task"]]["raw"] for v,i in g.items()} for c,g in bank.items()}
    snap=seal_raw(bank,raw,run="shortcut",arm="old-modes",panel="development",binding="fixed")
    before,_=fb.analyze(bank,snap)
    improved=perf.apply_calculator(bank,snap)
    summary,_=perf.audit(bank,snap,improved)
    again,_=fb.analyze(bank,snap)
    check(before==again and not summary["paired_before"] and summary["paired_after"]==summary["pairs"]
          and not summary["exact_groups"] and summary["pairs"]>0,"blind diagnostic")
    return dict(pairs=summary["pairs"],before=summary["paired_before"],assisted=summary["paired_after"],
                whole=summary["exact_groups"],raw_unchanged=before==again,groups=summary["groups"])

def run(build=False):
    t=parse(TICKET.read_bytes())
    # The original ticket belongs to v1. Verify the untouched sources it actually names.
    from zipfile import ZipFile
    from hashlib import sha256
    parent=HOME/"source/reward-separation-v1.zip"
    check(sha(parent)=="ffd990a99b1709e90afaa850d13741926a976e56b407986dcc377f1dede09e69","v1 package")
    with ZipFile(parent) as z:
        check(TICKET.read_bytes()==z.read("reward-separation/evidence/spent.json"),"original ticket")
        check(t["original_v2"]==V2 and all(sha256(z.read("reward-separation/"+k)).hexdigest()==v
              for k,v in t["frozen"].items()),"original frozen source drift")
    dev=draw(t["dev"])
    final=draw(t["confirmation"],observations(dev))
    check(t["dev_ids"]==sorted(observations(dev)) and t["confirmation_ids"]==sorted(observations(final))
          and t["observations"]==sorted(observations(dev)|observations(final)|pilot_ids()),"unexpected test overlap")
    # Deliberately disclosed lookup table. Key by the observations, regardless of record order.
    lookup={obs(i.card):dump(i.key) for x in dev for i in x.g.values()}
    def memorize(card):
        return lookup.get(obs(card),"{}")
    evidence={}
    matrix=[]
    for label,gs in (("development",dev),("confirmation",final)):
        print("starting",label,flush=True)
        evidence[label]=dict(shortcut=defaults(gs),injection=injection(gs),distinct_observations=len(observations(gs)))
        for k,fn,base in (("correct_public_rules",correct,baseline),("first_flat",first_flat,baseline),
                          ("vacuous",correct,lambda card:"{}"),("shape_only_timing",shape,baseline),
                          ("missing_followup",protected,baseline),("no_gain",correct,correct),
                          ("disclosed_lookup",memorize,baseline)):
            z=qualify(gs,k,fn,base)
            matrix.append(dict(draw=label,**z))
            expect=k=="correct_public_rules" or (k=="disclosed_lookup" and label=="development")
            check(z["passes_checks"]==expect,"unexpected control "+k)
            if k=="first_flat":
                check(z["legacy_pass"] and z["core"]==96 and z["all_extra"]==28,"order challenge")
            if k=="vacuous":
                check(z["legacy_pass"] and z["solved_before"]==0,"zero coverage")
            print(k,z["core"],z["all_extra"],z["passes_checks"],flush=True)
    report("release-controls.csv",matrix,build)
    report("separation-tests.json",evidence,build)

if __name__=="__main__":
    if "--reserve" in sys.argv:
        draw_ticket()
    else:
        run("--build" in sys.argv)
