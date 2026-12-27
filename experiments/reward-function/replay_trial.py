"""Read-only reproduction of the published v2 edit. Never enroll a peer or issue credit."""
from pathlib import Path
import argparse
import json
import shutil
import sys
import tempfile

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"reward-separation"))
import assignment as jobs
import feedback
import reviewer as R
import sandbox_runner as sb
from pinned import BANK,check,parse,sha
from receipts import binding,identity,token,equal,check_result,open_packet,read

# Public test identifiers fixed before the worker returned. These bundled identifiers
# are for reproducibility only. Operational enrollment authenticates keys separately.
REVIEWER="ad90821e0956e5176cf3555fa3fe89c6211d0064cdc6f1f8664195be36090418"
EVALUATOR="dea8765caea852c977ef85701c7aede0170d4a6ab6a579b734873943c1441e0a"
RUNTIME="0bb6414765054a4888aa848f42f6ad85a971cd7f03baf64068d22a7aeedf53d7"
JOBS="1aa2796c20362e02e523861d7c33f13e3d4e6d89722c13c27fe32cec5f5b3568"
CODE="c1f58d5181ba0a6a170ecc9d4efe25df1f9b5f82273558fcad8032566b64f2da"
NAME="local-reviewer-edit"
EDITOR="Review this draft independently using only the supplied observations."


def approved(folder):
    def get(label):
        return read(folder/(label+".json"))
    check(get("reviewer")==dict(reviewer=REVIEWER) and get("preflight")["key"]==EVALUATOR
          and read(folder.parent/"reference.json")==dict(runtime_pin=RUNTIME),"public identity")
    cfg=open_packet(get("identity"),"identity",EVALUATOR)
    check(cfg["code"]==jobs.code_id()==CODE and cfg["imported"]==identity([])
          and cfg["evaluator"]==EVALUATOR and cfg["reviewer"]==REVIEWER
          and get("preflight")==dict(key=EVALUATOR,profile=sb.REAL,runtime_pin=RUNTIME,
                                      sandbox=cfg["sandbox"])
          and get("enrollment")==dict(pinned=EVALUATOR,profile=sb.REAL,policy=identity(cfg)),
          "public configuration")
    R.check_policy(cfg,sb.REAL,RUNTIME)
    s,p,g,q,h=[get(x) for x in ("selection","proposal","approval","start","permit")]
    draw=open_packet(s,"selection",REVIEWER)
    plan=open_packet(p,"proposal",EVALUATOR)
    check(equal(draw,dict(plan=plan,seed=token(draw["seed"]),previous=[])), "unmatched draw")
    texts=jobs.artifacts([folder/"editor.txt"],"edit",sb.REAL)
    check(texts==dict(editor=EDITOR),"different editor")
    secret=dict(campaign=NAME,mode="edit",arm="guided",texts=texts,excluded=[],
                nonce=token(plan["nonce"]),seed=draw["seed"])
    check(equal(plan,jobs.describe(secret,None,[],cfg)) and plan["jobs"]==dict(edit=JOBS),
          "unexpected schedule")
    grant=open_packet(g,"approval",REVIEWER)
    check(equal(grant,dict(campaign=NAME,proposal=identity(p),selection=identity(s),
                           challenge=token(grant["challenge"]))),"incorrect approval")
    start=open_packet(q,"start",EVALUATOR)
    check(equal(start,dict(**binding(p,g),instance=token(start["instance"]))) and
          open_packet(h,"permit",REVIEWER)==dict(campaign=NAME,start=identity(q)),"incorrect start")
    return s,p,g,h,plan,secret


def replay(folder,weights):
    s,p,g,h,plan,secret=approved(folder)
    c,a,o,report,audit=[read(folder/(x+".json")) for x in ("commitment","ack","outcome","report","audit")]
    check(open_packet(a,"ack",REVIEWER)==dict(campaign=NAME,commitment=identity(c)),"wrong acknowledgement")
    result=check_result(EVALUATOR,o,p,g,c,h)
    check(result["status"]=="completed","no completed run")
    traces=R.trace_files(folder/"traces",plan)
    check(weights.is_file() and not weights.is_symlink(),"supply the pinned regular GGUF")
    with tempfile.TemporaryDirectory() as tmp:
        store=Path(tmp)
        (store/"engine").mkdir()
        shutil.copyfile(weights,store/"engine/q35.gguf")
        score=R.rescore(store,plan,secret,None,result,traces,EVALUATOR)
    expected=dict(campaign=NAME,mode="edit",arm="guided",profile=sb.REAL,status="completed",
                  proposal=identity(p),outcome=identity(o),selection=identity(s),artifacts=plan["artifacts"],
                  counts=dict(edit=240),independently_rescored=True,analysis=score,evidence="CPU trace",
                  graded_edit=score["edit_score"],eligible_for_human_review=False,automatic_promotion=False)
    check(equal(report,expected) and equal(score,result["score"]),"different score or decision")
    check(equal(audit,dict(campaign=NAME,outcome=identity(o),status="completed",reproduced=True,
                           automatic_promotion=False)),"different evaluator audit")
    rows=[parse(line) for line in traces["edit"].splitlines()]
    before=jobs.develop.capture("guided",jobs.saved()[0]["guided"])
    previous=feedback.analyze(BANK,before)[0]
    change=score["change"]
    after=score["unaided"]
    check(previous["typed_hits"]+change["gains"]-change["losses"]==after["typed_hits"] and
          previous["valid"]+change["gained_valid"]-change["lost_valid"]==after["valid"],
          "delta reconciliation")
    fields=("valid","exact_answers","typed_hits","fields","n")
    return dict(campaign=NAME,selection=identity(s),trace_sha256=jobs.rawhash(traces["edit"]),
                signatures_checked=True,ordered_prompts_verified=True,token_spelling_checked=True,
                blocks=len({r["block"] for r in rows}),responses=len(rows),
                generated_tokens=sum(len(r["generated_ids"]) for r in rows),
                prompt_tokens=sum(r["prompt_tokens"] for r in rows),
                stops=result["captures"]["edit"]["data"]["stops"],
                before={k:previous[k] for k in fields},after={k:after[k] for k in fields},
                change=change,edit_score=score["edit_score"],same_score=True,
                automatic_promotion=False,eligible_for_human_review=False,new_credit_issued=False)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights",type=Path,required=True)
    a=parser.parse_args()
    print(json.dumps(replay(ROOT/"evidence/live",a.weights),indent=2))
