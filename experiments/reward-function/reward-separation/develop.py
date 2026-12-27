"""Diagnostic import. Only a verified evaluator run can earn development credit.
Only the operator can read the working folder. Workers see stage-specific jobs and return id + raw.
"""
from pathlib import Path
import random,secrets,argparse
from pinned import (BANK, VIEWS, public, saved, check, digest, dump, lines, newfile, parse, sha,
                    HISTORICAL, RESULT, V2, release_cli)
from capture import seal_raw,branch
from feedback import analyze,compare
from performance import audit,event,matched
from archive_test import capture

def jobs_for(t,stage,drafts=None):
    rows=[]
    index={}
    originals=saved()[0][t["arm"]]
    for c,g in BANK.items():
        for v,i in g.items():
            first=originals[c][v] if stage=="edit" else drafts[c][v]
            payload=dict(card=public(i.card),draft=first)
            if stage!="edit":
                payload["calculator_result"]=event(i,first,stage)["result"]
            slot=digest(dump([t["run"],c,v]))
            nonce=digest(dump([t["operator_pin"],slot,stage,payload]))
            index[nonce]=(c,v)
            rows.append(dict(id=nonce,seed=int(slot[:7],16),**payload))
    check(len(index)==len(rows)==240,"work IDs")
    random.Random(t["run"]).shuffle(rows)
    return rows,index

def freeze_inputs(editor,settings):
    env=parse(settings.read_bytes())
    check(env.get("tools") is False and type(env.get("retries")) is int and env["retries"]==0,
          "operator must disable worker tools and retries")
    return digest(dump([sha(editor),sha(settings),V2,RESULT,HISTORICAL]))

def start(root,arm,editor,settings):
    check(arm in ("plain","guided"),"choose a saved arm")
    pins=freeze_inputs(editor,settings)
    root.mkdir(mode=0o700,parents=True,exist_ok=False)
    t=dict(run=secrets.token_hex(32),arm=arm,operator_pin=pins)
    newfile(root/"private.json",dump(t)+"\n")
    newfile(root/"edit.work.jsonl",lines(jobs_for(t,"edit")[0]))

def load(root,t,stage,drafts=None,locked=False):
    jobs,index=jobs_for(t,stage,drafts)
    check((root/(stage+".work.jsonl")).read_bytes()==lines(jobs).encode(),"changed work file")
    path=root/(stage+(".sealed.jsonl" if locked else ".out.jsonl"))
    text=path.read_bytes().decode("utf8")
    outputs=release_cli.ingest(text,index)
    if not locked:
        newfile(root/(stage+".sealed.jsonl"),text)
    return outputs

def snapshot(t,rows):
    parent=capture(t["arm"],saved()[0][t["arm"]])
    edits=seal_raw(BANK,rows,run=parent.run,arm=parent.arm,panel="archive",
                   binding=digest(dump(["revision",parent.commit])))
    return parent,edits

def open_stage(root,editor,settings,review):
    marker=root/("REVIEWED" if review else "CAPTURED")
    newfile(marker,"single-use\n")
    t=parse((root/"private.json").read_bytes())
    check(freeze_inputs(editor,settings)==t["operator_pin"],"changed worker or settings")
    raw=load(root,t,"edit",locked=review)
    base,draft=snapshot(t,raw)
    commitment=digest(dump([t,draft.commit,sha(root/"edit.sealed.jsonl")]))
    if not review:
        # The edit is frozen before either calculator or review job can be created.
        newfile(root/"raw.commit",commitment+"\n")
        scores,individual=analyze(BANK,draft)
        delta,per_view=compare(BANK,base,draft)
        scores["channel"]="unverified"
        learning=dict(diagnostics=scores,diagnostic_changes=delta,graded_edit=None,
                      diagnostic_only=True,automatic_promotion=False,
                      views=individual,transitions=per_view,commitment=commitment)
        newfile(root/"learning.json",dump(learning)+"\n")
        for stage in ("retry","assisted"):
            newfile(root/(stage+".work.jsonl"),lines(jobs_for(t,stage,raw)[0]))
    else:
        check((root/"raw.commit").read_text().strip()==commitment,"changed pre-tool draft")
        outcomes={}
        stages={}
        for stage in ("retry","assisted"):
            result=load(root,t,stage,raw)
            new=branch(BANK,draft,result,stage)
            stages[stage]=new
            outcomes[stage],log=audit(BANK,draft,new)
            newfile(root/(stage+".audit.jsonl"),lines(log))
        outcomes["matched"]=matched(BANK,draft,stages["retry"],stages["assisted"])
        newfile(root/"performance.json",dump(outcomes)+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("command",choices=["new","capture","review"])
    p.add_argument("root",type=Path)
    p.add_argument("editor",type=Path)
    p.add_argument("settings",type=Path)
    p.add_argument("--arm",choices=["plain","guided"])
    a=p.parse_args()
    if a.command=="new":
        start(a.root,a.arm,a.editor,a.settings)
    else:
        open_stage(a.root,a.editor,a.settings,a.command=="review")
    print("File import is diagnostic only. No learning credit or release decision.")
