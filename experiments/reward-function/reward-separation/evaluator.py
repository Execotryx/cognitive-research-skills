"""Evaluator side of the offline handoff. No command accepts answer files or a signing request."""
import argparse
import os
from pathlib import Path
import secrets
import sys
if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parent))
import assignment as jobs
import sandbox_runner as sb
from pinned import HOME, parse, check, sha, BANK
from receipts import (bootstrap, Store, packet, open_packet, equal, token, label, stable, identity,
                      binding, check_result, read, send, prior_history, reconstruct, recover)


def initialize(path, reviewer, profile, engine=None, history=None):
    check(profile in (sb.REAL,sb.FIXTURE) and (engine is not None)==(profile==sb.REAL),
          "Qwen requires the pinned assets. Scripted runs cannot take an engine.")
    token(reviewer)
    own = bootstrap(path,"evaluator")
    with Store(path,"evaluator") as book:
        if profile==sb.REAL:
            from prepare_cpu import install
            install(book.root/"engine",engine)
        checks = sb.preflight(book.root)
        prior = prior_history(history)
        config = dict(code=jobs.code_id(),evaluator=own,reviewer=reviewer,
                      runtime=sb.runtime(profile,book.root), sandbox=checks, imported=identity(sorted(prior)))
        book.pin(reviewer,config,prior)
        return packet(book.key, "identity", config)


def environment(book):
    check(book.policy is not None and book.policy["evaluator"]==book.own and
          book.policy["reviewer"]==book.peer and jobs.code_id()==book.policy["code"],
          "authority or evaluator changed")
    current = sb.runtime(book.policy["runtime"]["profile"],book.root)
    check(equal(current,book.policy["runtime"]), "runtime drift")
    check(equal(sb.preflight(book.root),book.policy["sandbox"]), "sandbox changed")
    return current["profile"]


def reserve(book, selection, paths):
    profile = environment(book)
    plan = open_packet(selection,"selection",book.peer)["plan"]
    jobs.verify_parent()
    guide = jobs.artifacts(paths,plan["mode"],profile)
    with book.transaction():
        plan,secret,_ = reconstruct(book,selection,guide)
        signed = packet(book.key,"proposal",plan)
        book.allocate(selection,secret,signed)
    return signed


def recover_plan(book,row):
    return recover(book,row)


def authorize(book, grant):
    approval = open_packet(grant, "approval",book.peer)
    name = label(approval["campaign"])
    token(approval["challenge"])
    with book.transaction():
        row = book.trial(name,"reserved")
        proposal = parse(row["proposal"])
        p = open_packet(proposal,"proposal",book.own)
        check(approval["proposal"] == identity(proposal) and name == p["campaign"] and
              approval.get("selection")==identity(parse(row["selection"])), "wrong authorization")
        book.advance(name,"reserved","running",approval=grant)
    return name,proposal


def complete(book,name,success,score=None,captures=None):
    with book.transaction():
        row = book.trial(name,"executing")
        proposal,grant = parse(row["proposal"]),parse(row["approval"])
        p = proposal["data"]
        launch = parse(row["permit"]) if row["permit"] else None
        tags = binding(proposal,grant,launch)
        status = "completed" if success else "aborted"
        result = dict(binding=tags,mode=p["mode"],profile=p["profile"],status=status,
                      automatic_promotion=False,salt=secrets.token_hex(32))
        if success:
            check(score is not None and set(captures)==set(p["jobs"]), "partial run")
            result.update(score=score,captures=captures)
        outcome = packet(book.key,"outcome",result)
        commitment = packet(book.key,"commitment",dict(**tags,outcome=identity(outcome)))
        check_result(book.own,outcome,proposal,grant,commitment,launch)
        book.advance(name,"executing",status,commitment=commitment,outcome=outcome)
    return commitment


def capture_stage(book, tags, stage, prompt_hash, raw, count, stops, review=False):
    data = dict(binding=tags,stage=stage,input=prompt_hash,output=jobs.rawhash(raw),count=count,stops=stops)
    receipt = packet(book.key,"performance" if review else "capture",data)
    with book.transaction():
        book.trial(tags["campaign"],"disclosed" if review else "executing")
        book.db.execute("INSERT INTO traces VALUES(?,?,?,?)",(tags["campaign"],stage,raw,stable(receipt)))
        book.log(tags["campaign"],"captured-"+stage,receipt)
    return receipt


def read_trace(book,tags,stage,prompt_hash,work,index,profile,decode):
    row = book.db.execute("SELECT body,receipt FROM traces WHERE campaign=? AND stage=?",
                          (tags["campaign"],stage)).fetchone()
    check(row is not None, "trace unavailable")
    receipt = parse(row["receipt"])
    proof = open_packet(receipt,"capture",book.own)
    raw = row["body"]
    data,stops = jobs.validate(raw,work,index,profile,decode)
    check(equal(proof,dict(binding=tags,stage=stage,input=prompt_hash,output=jobs.rawhash(raw),
                           count=len(work),stops=stops)), "captured bytes or role changed")
    return data,receipt


def run(book,grant,witness):
    name,proposal = authorize(book,grant)
    # Never recover a start nonce from durable storage. A restored allocation must ask again.
    request = packet(book.key,"start",dict(**binding(proposal,grant),instance=secrets.token_hex(32)))
    launch = witness(request)
    answer = open_packet(launch,"permit",book.peer)
    check(equal(answer,dict(campaign=name,start=identity(request))),"stale launch permit")
    with book.transaction():
        book.advance(name,"running","executing",start=request,permit=launch)
    tags = binding(proposal,grant,launch)
    try:
        profile = environment(book)
        plan,secret,groups = recover_plan(book,book.trial(name,"executing"))
        decode = jobs.vocabulary(book.root) if profile==sb.REAL else None
        # Both release arms receive identical case ordering and paired seeds.
        stages = ("edit",) if plan["mode"]=="edit" else jobs.gate.ARMS
        for stage in stages:
            book.trial(name,"executing")
            stream,work,index = jobs.work(groups,secret,stage)
            digest = jobs.rawhash(stream)
            check(plan["jobs"][stage]==digest, "changed prompt")
            raw = sb.run(profile,book.root,stream,len(work))
            _,stops = jobs.validate(raw,work,index,profile,decode)
            capture_stage(book,tags,stage,digest,raw,len(work),stops)
        score,captures = replay(book,plan,secret,groups,tags,decode)
        check(environment(book)==profile, "runtime changed")
        return complete(book,name,True,score,captures)
    except (Exception,KeyboardInterrupt) as exc:
        # Even a failed dispatch consumes the trial. A killed process leaves an unclaimable
        # executing entry which must be closed via abort. Do not retry failed generation.
        print("Trial aborted. Cause class: "+type(exc).__name__, file=sys.stderr)
        return complete(book,name,False)


def replay(book,plan,secret,groups,tags,decode):
    # Reconstruct the job bytes, check signed streams, then score the same returns.
    data,captures = {},{}
    for stage in plan["jobs"]:
        stream,work,index = jobs.work(groups,secret,stage)
        check(jobs.rawhash(stream)==plan["jobs"][stage],"prompt drift")
        data[stage],captures[stage] = read_trace(book,tags,stage,plan["jobs"][stage],
                                                 work,index,plan["profile"],decode)
    return jobs.score(plan,groups,data),captures


def check_retention(book,row):
    proposal,grant,commitment,permit,outcome=[parse(row[k]) for k in
        ("proposal","approval","commitment","permit","outcome")]
    result=check_result(book.own,outcome,proposal,grant,commitment,permit)
    if result["status"]=="completed":
        check(jobs.code_id()==book.policy["code"],"replay requires the approved harness")
        plan,secret,groups=recover_plan(book,row)
        decode=None
        if plan["profile"]==sb.REAL:
            check(sha(book.root/"engine/q35.gguf")==sb.MODEL,"model drift")
            decode=jobs.vocabulary(book.root)
        score,captures=replay(book,plan,secret,groups,result["binding"],decode)
        check(equal(captures,result["captures"]) and equal(score,result["score"]),
              "retained evidence no longer reproduces verdict")
    return outcome


def audit(book, name):
    with book.transaction():
        row=book.trial(name,"disclosed")
        result=check_retention(book,row)
    return dict(campaign=name,outcome=identity(result),status=result["data"]["status"],
                reproduced=result["data"]["status"]=="completed",automatic_promotion=False)


def disclose(book, ack, directory=None):
    data = open_packet(ack,"ack",book.peer)
    name = data["campaign"]
    with book.transaction():
        row = book.trial(name,"completed","aborted","disclosed")
        c = parse(row["commitment"])
        check(data["commitment"]==identity(c), "wrong acknowledgement")
        outcome = check_retention(book,row)
        if row["status"]!="disclosed":
            book.advance(name,row["status"],"disclosed",acknowledgement=ack)
        else:
            check(equal(parse(row["acknowledgement"]),ack),"changed acknowledgement")
        # No delivery before a valid acknowledgement and a full retention check.
        # Export only the original signed stages, never post-disclosure reviews.
        if outcome["data"]["status"]=="completed":
            check(directory is not None,"provide a new private trace directory")
            directory=Path(directory)
            directory.mkdir(mode=0o700,exist_ok=False)
            for stage in outcome["data"]["captures"]:
                body=book.db.execute("SELECT body FROM traces WHERE campaign=? AND stage=?",
                                     (name,stage)).fetchone()["body"]
                with (directory/(stage+".jsonl")).open("xb") as f:
                    f.write(body)
                    f.flush()
                    os.fsync(f.fileno())
    return outcome


def reviews(book,name):
    """Optional matched post-capture analysis. Cannot change the signed learning result."""
    import performance
    from capture import branch
    with book.transaction():
        row = book.trial(name,"disclosed")
        outcome = check_result(book.own,parse(row["outcome"]),parse(row["proposal"]),
                               parse(row["approval"]),parse(row["commitment"]),parse(row["permit"]))
        check(outcome["status"]=="completed" and outcome["mode"]=="edit","edit required")
        book.db.execute("INSERT INTO reviews(campaign,status) VALUES(?,'running')",(name,))
    try:
        profile = environment(book)
        plan,secret,groups = recover_plan(book,row)
        tags = outcome["binding"]
        decode = jobs.vocabulary(book.root) if profile==sb.REAL else None
        stream,work,index = jobs.work(groups,secret,"edit")
        drafts,record = read_trace(book,tags,"edit",jobs.rawhash(stream),work,index,profile,decode)
        check(equal(record,outcome["captures"]["edit"]),"wrong parent receipt")
        _,base = jobs.develop.snapshot(secret,drafts)
        check(base.commit == outcome["score"]["snapshot"], "parent changed")
        result = dict(campaign=name,role="performance",parent=base.commit,
                      automatic_promotion=False,graded_edit=None,eligible_for_human_review=False)
        after = {}
        for stage in ("retry","assisted"):
            stream,work,index = jobs.work(None,secret,stage,drafts)
            raw = sb.run(profile,book.root,stream,len(work))
            returns,stops = jobs.validate(raw,work,index,profile,decode)
            capture_stage(book,tags,stage,jobs.rawhash(stream),raw,len(work),stops,review=True)
            after[stage]=branch(BANK,base,returns,stage)
            result[stage]=performance.audit(BANK,base,after[stage])[0]
        result["matched"]=performance.matched(BANK,base,after["retry"],after["assisted"])
        with book.transaction():
            book.db.execute("UPDATE reviews SET status='completed',summary=? WHERE campaign=?",
                            (stable(result),name))
        return result
    except BaseException:
        with book.transaction():
            book.db.execute("UPDATE reviews SET status='failed' WHERE campaign=?",(name,))
        raise


def exchange(start_file, request):
    # This file contains only a signed challenge. The permit comes back on stdin.
    with start_file.open("xb") as f:
        f.write(stable(request)+b"\n")
        f.flush()
        os.fsync(f.fileno())
    print("Start request ready. Waiting for one reviewer permit on stdin.",file=sys.stderr)
    return parse(sys.stdin.buffer.readline(4096))


def cli():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("store",type=Path)
    sub = parser.add_subparsers(dest="action",required=True)
    a=sub.add_parser("init")
    a.add_argument("reviewer",type=Path)
    a.add_argument("profile",choices=(sb.FIXTURE,sb.REAL))
    a.add_argument("--engine",type=Path)
    a.add_argument("--history",type=Path)
    sub.add_parser("identity")
    sub.add_parser("preflight")
    a=sub.add_parser("reserve")
    a.add_argument("selection",type=Path)
    a.add_argument("files",type=Path,nargs="+")
    for action in ("run","reveal"):
        sub.add_parser(action).add_argument("receipt",type=Path)
    sub.choices["reveal"].add_argument("--evidence",type=Path,required=True)
    sub.choices["run"].add_argument("start_file",type=Path)
    for action in ("reviews","abort","resend","audit"):
        sub.add_parser(action).add_argument("campaign")
    sub.add_parser("history")
    a=parser.parse_args()
    if a.action=="init":
        return initialize(a.store,read(a.reviewer)["reviewer"],a.profile,a.engine,a.history)
    with Store(a.store,"evaluator") as book:
        if a.action=="identity":
            return packet(book.key,"identity",book.policy)
        if a.action=="preflight":
            return dict(key=book.own,profile=environment(book),runtime_pin=identity(book.policy["runtime"]),
                        sandbox=book.policy["sandbox"])
        if a.action=="reserve":
            return reserve(book,read(a.selection),a.files)
        if a.action=="run":
            return run(book,read(a.receipt),lambda request: exchange(a.start_file,request))
        if a.action=="reveal":
            return disclose(book,read(a.receipt),a.evidence)
        if a.action=="reviews":
            return reviews(book,a.campaign)
        if a.action=="audit":
            return audit(book,a.campaign)
        if a.action=="abort":
            return complete(book,a.campaign,False)
        if a.action=="resend":
            row=book.trial(a.campaign,"reserved","completed","aborted","disclosed")
            return parse(row["commitment"] or row["proposal"])
        return book.history()


if __name__=="__main__":
    send(cli())
