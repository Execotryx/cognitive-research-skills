"""Independent accounting for a fixed calculator and matched reviews.
The trusted harness automatically supplies tool inputs. The model never chooses them.
"""
from collections import Counter
import sys
from pinned import HOME, VIEWS, ORDERS, check, digest, dump, task, lr, _token, decision, v2, RESULT
from capture import branch, unaided, linked, strict_tally
sys.path.insert(0,str(HOME/"source"))
from public_result import compute

def event(item,raw,mode):
    family=task(item.card)
    query={"family":family,"data":item.card["data"]}
    valid=v2.score_response(item,raw)["valid"]
    if mode=="retry":
        status="not_requested"
    elif mode=="failed_tool":
        status="error"
    elif mode=="result_only" and not valid:
        status="invalid_draft"
    else:
        status="ok"
    returned=compute(family,query["data"]) if status=="ok" else None
    return dict(provider="harness",program=RESULT,request=query if status in ("ok","error") else None,
                status=status,result=returned)

def replacement(item,old,ev):
    if ev["status"]!="ok":
        return old
    original,fenced=v2.decode(item.card,old)
    text=dump(dict(original,result=ev["result"]))
    return chr(96)*3+"json\n"+text+"\n"+chr(96)*3 if fenced else text

def apply_calculator(bank,snap,failed=False):
    data=unaided(bank,snap)
    mode="failed_tool" if failed else "result_only"
    rows={c:{v:replacement(i,data[c][v],event(i,data[c][v],mode)) for v,i in g.items()} for c,g in bank.items()}
    return branch(bank,snap,rows,mode)

def audit(bank,raw,after):
    a=unaided(bank,raw)
    b=linked(bank,raw,after)
    mode=after.channel
    stat=Counter()
    log=[]
    for c,g in bank.items():
        old,new=(v2.score_group(g,z[c]) for z in (a,b))
        stat.update(group_wins=int(new["exact"] and not old["exact"]),group_losses=int(old["exact"] and not new["exact"]))
        for v,i in g.items():
            first,last=a[c][v],b[c][v]
            ev=event(i,first,mode)
            p,q=old["items"][v],new["items"][v]
            if mode in ("result_only","failed_tool"):
                check(last==replacement(i,first,ev),"unexplained change in tool-only output")
                check(p["valid"]==q["valid"] and all(p["parts"][k]==q["parts"][k]
                     for k in ("next","decision","values")),"calculator modified another block")
            other=["decision","values","next"]
            prior=sum(p["parts"][k] for k in other)
            later=sum(q["parts"][k] for k in other)
            stat.update(calls=int(ev["status"] in ("ok","error")),returned=int(ev["status"]=="ok"),
                        failed=int(ev["status"]=="error"),skipped=int(ev["status"]=="invalid_draft"),
                        result_before=int(p["parts"]["result"]),result_after=int(q["parts"]["result"]),
                        result_wins=int(q["parts"]["result"] and not p["parts"]["result"]),
                        result_losses=int(p["parts"]["result"] and not q["parts"]["result"]),
                        exact_wins=int(q["exact"] and not p["exact"]),exact_losses=int(p["exact"] and not q["exact"]),
                        other_blocks_before=prior,other_blocks_after=later,
                        returned_correct=int(ev["status"]=="ok" and ev["result"]==sorted(i.key["result"])))
            log.append(dict(case=c,view=v,arm=raw.arm,mode=mode,parent=raw.commit,derived=after.commit,
                            input_id=digest(dump(i.card)),draft=first,tool=ev,final=last,
                            valid_before=p["valid"],valid_after=q["valid"],exact_before=p["exact"],exact_after=q["exact"],
                            result_before=p["parts"]["result"],result_after=q["parts"]["result"]))
        if g["base_plain"].key["result"]!=g["edit_plain"].key["result"]:
            for o in ORDERS:
                def pair(t):
                    return int(all(t["items"][s+"_"+o]["parts"]["result"] for s in ("base","edit")))
                stat.update(pairs=1,paired_before=pair(old),paired_after=pair(new))
    return dict(arm=raw.arm,channel=mode,parent=raw.commit,derived=after.commit,
                **strict_tally(bank,b),**stat),log

def verify_log(bank,raw,after,receipts):
    result,expected=audit(bank,raw,after)
    check(dump(receipts)==dump(expected),"unbound or altered tool receipt")
    return result

def matched(bank,raw,retry,assisted):
    check(retry.channel=="retry" and assisted.channel=="assisted","review roles")
    b,c=(linked(bank,raw,s) for s in (retry,assisted))
    counts=Counter()
    for name,g in bank.items():
        for v,i in g.items():
            p,q=[v2.score_response(i,s[name][v]) for s in (b,c)]
            counts["n"]+=1
            for key in ("valid","exact","decision","values","next","result"):
                def ok(rec):
                    return rec[key] if key in ("exact","valid") else rec["parts"][key]
                x,y=ok(p),ok(q)
                counts[key+"_retry"]+=int(x)
                counts[key+"_assist"]+=int(y)
                counts[key+"_wins"]+=int(y and not x)
                counts[key+"_losses"]+=int(x and not y)
    return dict(arm=raw.arm,**counts)
