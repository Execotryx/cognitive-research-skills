"""Reviewer-side authority. Run with a separate store inaccessible to the evaluator and submitter."""
import argparse
import os
from pathlib import Path
import secrets
import sys
if __name__ == "__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parent))
import assignment as jobs
from pinned import check, parse, HOME
from receipts import (bootstrap, Store, open_packet, packet, token, equal, read, send,
                      identity, binding, check_result, label, stable, prior_history, base_exclusions, recover)
import sandbox_runner as sb
from sandbox_runner import FIXTURE, REAL


def check_policy(cfg,profile,runtime_pin):
    """Reject mixed profiles, including correctly signed, incorrectly labelled fixture jobs."""
    runtime=cfg["runtime"]
    check(equal(cfg["sandbox"],dict(no_sockets=True,key_hidden=True,no_host=True,
                                    no_writes=True,sealed_input=True)), "incomplete sandbox proof")
    common={"profile","tools","retries","network","bwrap","filter","launcher","width","cache",
            "timeout_seconds","decoder"}
    token(runtime["bwrap"])
    token(runtime["filter"])
    check(runtime["profile"]==profile and runtime["network"]=="socket-deny"
          and runtime["launcher"]==jobs.sha(HOME/"sandbox_runner.py")
          and runtime["width"]==sb.WIDTH and runtime["timeout_seconds"]==sb.TIMEOUT[profile]
          and runtime["cache"] is False and runtime["tools"] is False
          and type(runtime["retries"]) is int and runtime["retries"]==0, "execution policy")
    if profile==FIXTURE:
        check(set(runtime)==common | {"python","worker","rules"} and runtime["decoder"]=="scripted"
              and runtime["rules"]==jobs.sha(sb.SOLVERS)
              and runtime["worker"]==jobs.sha(HOME/"fixture_worker.py"),"fixture policy")
        token(runtime["python"])
    else:
        check(set(runtime)==common | {"files","model","tokenizer","thinking","cpu_threads",
                                      "max_tokens","source","context"} and
              runtime["model"]==runtime["tokenizer"]==sb.MODEL and runtime["decoder"]=="greedy"
              and runtime["source"]==jobs.sha(HOME/"live-stream.cpp") and runtime["thinking"] is False
              and runtime["cpu_threads"]==4 and runtime["context"]==8192
              and runtime["max_tokens"]==sb.CAP, "CPU policy")
        files=runtime["files"]
        check(files.get("q35.gguf")==sb.MODEL and any(k.startswith("libs/libllama.so") for k in files)
              and token(files.get("live-stream")), "missing CPU runtime pins")
        check(token(runtime_pin)==identity(runtime),"independently approved runtime required")



def enroll(book, offer, expected_key, profile, runtime_pin=None, history=None, weights=None):
    cfg = open_packet(offer, "identity", token(expected_key))
    check(book.peer is None and cfg["evaluator"] == expected_key and cfg["reviewer"] == book.own and
          cfg["runtime"]["profile"] == profile and profile in (FIXTURE,REAL) and
          cfg["code"] == jobs.code_id(), "identity or policy mismatch")
    check_policy(cfg,profile,runtime_pin)
    prior = prior_history(history)
    check(identity(sorted(prior)) == cfg["imported"],"different prior exclusions")
    if profile==REAL:
        # Keep a reviewer-owned copy. Never use a tokenizer supplied with a result.
        import shutil
        import tempfile
        check(weights is not None and weights.is_file() and not weights.is_symlink(),
              "provide an independent regular GGUF")
        with tempfile.TemporaryDirectory(dir=book.root) as tmp:
            dst=Path(tmp)/"q35.gguf"
            shutil.copyfile(weights,dst)
            check(jobs.sha(dst)==sb.MODEL,"unapproved reviewer vocabulary")
            engine=book.root/"engine"
            engine.mkdir(mode=0o700,exist_ok=True)
            os.replace(dst,engine/"q35.gguf")
    else:
        check(weights is None,"scripted enrollment needs no model")
    book.pin(expected_key,cfg,prior)
    return dict(pinned=expected_key,profile=profile,policy=identity(cfg))


def prior_draws(book):
    """Include every issued release, even if never delivered, failed or abandoned."""
    issued=set()
    for row in book.db.execute("SELECT campaign,selection FROM trials"):
        p=open_packet(parse(row["selection"]),"selection",book.own)["plan"]
        check(p["campaign"]==row["campaign"] and p["observations"]==book.reserved(row["campaign"]),
              "prior selection ledger drift")
        issued.update(p["observations"])
    check(issued=={r[0] for r in book.db.execute(
        "SELECT digest FROM observations WHERE campaign!='imported'")},"unknown prior draw")
    return sorted(issued)


def select(book, name, mode, arm, paths):
    """Freeze local artifacts and history before the draw. Commit before returning the ticket."""
    check(book.policy is not None and book.policy["reviewer"]==book.own and
          book.policy["evaluator"]==book.peer and jobs.code_id()==book.policy["code"],
          "reviewer enrollment or harness changed")
    check(mode in jobs.SIZES and label(name)!="imported", "unavailable mode or name")
    jobs.verify_parent()
    texts=jobs.artifacts(paths,mode,book.policy["runtime"]["profile"])
    with book.transaction():
        check(not book.db.execute("SELECT 1 FROM trials WHERE campaign=?", (name,)).fetchone(),
              "campaign already consumed")
        previous=prior_draws(book) if mode!="edit" else []
        excluded=sorted(base_exclusions(book).union(previous)) if mode!="edit" else []
        secret=dict(campaign=name,mode=mode,arm=arm,texts=texts,excluded=excluded,
                    seed=secrets.token_hex(32),nonce=secrets.token_hex(32))
        groups,obs=jobs.build(secret["seed"],excluded,mode,arm)
        plan=jobs.describe(secret,groups,obs,book.policy)
        selection=packet(book.key,"selection",dict(plan=plan,seed=secret["seed"],previous=previous))
        check(len(stable(selection))<4_000_000,"selection exceeds message limit")
        book.allocate(selection,secret)
    return selection


def approve(book, proposal, name, mode, arm, paths):
    p = open_packet(proposal, "proposal", book.peer)
    check((p["campaign"],p["mode"],p["arm"])==(label(name),mode,arm),"unexpected comparison")
    texts=jobs.artifacts(paths,mode,book.policy["runtime"]["profile"])
    with book.transaction():
        row=book.trial(name,"selected")
        expected,secret,_=recover(book,row)
        check(equal(p,expected) and texts==secret["texts"],"not the reviewer-selected jobs or artifacts")
        approval=packet(book.key,"approval",dict(campaign=name,proposal=identity(proposal),
                                                 selection=identity(parse(row["selection"])),
                                                 challenge=secrets.token_hex(32)))
        book.advance(name,"selected","approved",proposal=proposal,approval=approval)
    return approval


def checked_authorization(book,row):
    proposal,approval=parse(row["proposal"]),parse(row["approval"])
    grant=open_packet(approval,"approval",book.own)
    check(equal(grant,dict(campaign=row["campaign"],proposal=identity(proposal),
                           selection=identity(parse(row["selection"])),
                           challenge=token(grant["challenge"]))),"approval drift")
    return proposal,approval


def permit(book, request):
    """Issue only one permit, bound to the live process that asked for it."""
    data = open_packet(request,"start",book.peer)
    name = data["campaign"]
    with book.transaction():
        row = book.trial(name,"approved")
        expected = binding(*checked_authorization(book,row))
        # Last reviewer check before any authorized work can begin.
        recover(book,row)
        check(equal(data,dict(**expected,instance=token(data["instance"]))),"different start request")
        launch = packet(book.key,"permit",dict(campaign=name,start=identity(request)))
        book.advance(name,"approved","launched",start=request,permit=launch)
    return launch


def acknowledge(book, commitment):
    data = open_packet(commitment, "commitment",book.peer)
    name = data["campaign"]
    with book.transaction():
        row = book.trial(name,"launched")
        expected = binding(parse(row["proposal"]), parse(row["approval"]),parse(row["permit"]))
        check(equal(data, dict(**expected, outcome=token(data["outcome"]))), "wrong commitment")
        check(all(parse(row[0])["data"]["outcome"]!=data["outcome"] for row in
                  book.db.execute("SELECT commitment FROM trials WHERE commitment IS NOT NULL")),
              "outcome already committed")
        ack = packet(book.key,"ack",dict(campaign=name, commitment=identity(commitment)))
        book.advance(name,"launched","committed",commitment=commitment,acknowledgement=ack)
    return ack


def trace_files(directory, plan):
    """Accept just the expected regular files from one directory, with bounded reads."""
    check(directory is not None, "missing trace directory")
    fd=os.open(directory,os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        check(set(os.listdir(fd))=={k+".jsonl" for k in plan["jobs"]},"unexpected trace set")
        return {stage:jobs.file_bytes(stage+".jsonl",count*16385,dir_fd=fd)
                for stage,count in plan["counts"].items()}
    finally:
        os.close(fd)


def rescore(root, plan, secret, groups, result, traces, evaluator_key):
    """Reconstruct and grade every return locally, without reading the evaluator's score."""
    check(set(traces)==set(plan["jobs"])==set(result["captures"]),"incomplete trace coverage")
    decode=None
    if plan["profile"]==REAL:
        vocab=root/"engine"/"q35.gguf"
        check(vocab.is_file() and not vocab.is_symlink() and jobs.sha(vocab)==sb.MODEL,
              "reviewer vocabulary drift")
        decode=jobs.vocabulary(root)
    answers={}
    for stage,digest in plan["jobs"].items():
        raw=traces[stage]
        proof=open_packet(result["captures"][stage],"capture",evaluator_key)
        stream,work,index=jobs.work(groups,secret,stage)
        check(jobs.rawhash(raw)==proof["output"] and jobs.rawhash(stream)==digest,
              "capture or prompt bytes changed")
        answers[stage],stops=jobs.validate(raw,work,index,plan["profile"],decode)
        check(equal(proof,dict(binding=result["binding"],stage=stage,input=digest,
                               output=jobs.rawhash(raw),count=len(work),stops=stops)),
              "capture metadata differs from trace")
    # Share the frozen scoring rules, not the evaluator's assembly or cached grade.
    if plan["mode"]=="edit":
        import feedback
        parent,revision=jobs.develop.snapshot(secret,answers["edit"])
        check(parent.commit==plan["parent"], "historical draft changed")
        return dict(parent=parent.commit,snapshot=revision.commit,
                    unaided=feedback.analyze(jobs.BANK,revision)[0],
                    change=feedback.compare(jobs.BANK,parent,revision)[0],
                    edit_score=feedback.archive_reward(parent,revision))
    settings={"assignment":identity(plan)}
    left,right=[jobs.gate.bind(groups,plan["nonce"],stage,settings,answers[stage])
                for stage in jobs.gate.ARMS]
    score=jobs.gate.test_boundary(groups,plan["nonce"],settings,left,right)
    score["snapshot_commits"]=[left.commit,right.commit]
    return score


def check_chain(book, row, outcome):
    proposal,approval=checked_authorization(book,row)
    start,permit,commitment,ack = [parse(row[k]) for k in
        ("start","permit","commitment","acknowledgement")]
    name=row["campaign"]
    request=open_packet(start,"start",book.peer)
    check(equal(request,dict(**binding(proposal,approval),instance=token(request["instance"]))) and
          equal(open_packet(permit,"permit",book.own),dict(campaign=name,start=identity(start))) and
          equal(open_packet(ack,"ack",book.own),dict(campaign=name,commitment=identity(commitment))),
          "local authority record mismatch")
    return check_result(book.peer,outcome,proposal,approval,commitment,permit)


def decision(book,row,outcome,traces):
    result=check_chain(book,row,outcome)
    done=result["status"]=="completed"
    if done:
        p,secret,groups=recover(book,row)
        score=rescore(book.root,p,secret,groups,result,traces,book.peer)
        check(equal(score,result["score"]),"committed score differs from reviewer calculation")
    else:
        p=open_packet(parse(row["proposal"]),"proposal",book.peer)
        check(not traces,"aborted run has no reviewable traces")
        score=None
    live=done and p["profile"]==REAL
    release=p["mode"] in ("skill","repair")
    eligible=live and release and score["passes_checks"] is True
    return dict(campaign=p["campaign"],mode=p["mode"],arm=p["arm"],profile=p["profile"],
                status=result["status"],proposal=identity(parse(row["proposal"])),outcome=identity(outcome),
                selection=identity(parse(row["selection"])),artifacts=p["artifacts"],counts=p["counts"],
                independently_rescored=done,analysis=score,
                evidence="CPU trace" if live else ("scripted only" if done else "incomplete"),
                graded_edit=score["edit_score"] if live and not release else None,
                eligible_for_human_review=eligible,automatic_promotion=False)


def verify(book, outcome, directory=None):
    open_packet(outcome,"outcome",book.peer)
    digest=identity(outcome)
    failure=None
    with book.transaction():
        # Identify the prior commitment, even if a signed outcome omits its campaign.
        # An unrelated or damaged message cannot terminate a different trial.
        matches=[r["campaign"] for r in book.db.execute(
            "SELECT campaign,commitment FROM trials WHERE status='committed'")
            if open_packet(parse(r["commitment"]),"commitment",book.peer)["outcome"]==digest]
        check(len(matches)==1,"unknown or ambiguous committed outcome")
        name=matches[0]
        row=book.trial(name,"committed")
        try:
            plan=open_packet(parse(row["proposal"]),"proposal",book.peer)
            traces=trace_files(directory,plan) if outcome["data"]["status"]=="completed" else {}
            answer=decision(book,row,outcome,traces)
        except (ValueError,TypeError,KeyError,IndexError,OSError,OverflowError,RecursionError) as exc:
            # Authentic commitment, but no reproducible decision. Never try a different result.
            book.advance(name,"committed","rejected",outcome=outcome)
            failure=exc
        else:
            for stage,raw in traces.items():
                record=outcome["data"]["captures"][stage]
                book.db.execute("INSERT INTO traces VALUES(?,?,?,?)",(name,stage,raw,stable(record)))
            book.advance(name,"committed","verified" if answer["status"]=="completed" else "aborted",
                         outcome=outcome)
    if failure is not None:
        raise ValueError("rejected committed evidence, trial remains spent") from failure
    return answer


def report(book,name):
    with book.transaction():
        row=book.trial(name,"verified","aborted")
        outcome=parse(row["outcome"])
        traces={}
        for record in book.db.execute("SELECT * FROM traces WHERE campaign=?",(name,)):
            stage=record["stage"]
            check(equal(parse(record["receipt"]),outcome["data"]["captures"].get(stage)),
                  "reviewer receipt drift")
            traces[stage]=record["body"]
        answer=decision(book,row,outcome,traces)
        check((row["status"]=="verified")==answer["independently_rescored"],"status drift")
        return answer


def abandon(book,name):
    with book.transaction():
        row = book.trial(name,"selected","approved","launched","committed")
        book.advance(name,row["status"],"abandoned")
    return dict(campaign=name,status="abandoned",automatic_promotion=False)


def cli():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("store",type=Path)
    sub = parser.add_subparsers(dest="action",required=True)
    sub.add_parser("init")
    a = sub.add_parser("enroll")
    a.add_argument("identity",type=Path)
    a.add_argument("key")
    a.add_argument("profile",choices=(FIXTURE,REAL))
    a.add_argument("--runtime-pin")
    a.add_argument("--weights",type=Path)
    a.add_argument("--history",type=Path)
    sub.add_parser("reference").add_argument("assets",type=Path)
    for action in ("select","approve"):
        a = sub.add_parser(action)
        if action=="approve":
            a.add_argument("proposal",type=Path)
        a.add_argument("campaign")
        a.add_argument("mode",choices=jobs.SIZES)
        a.add_argument("files",type=Path,nargs="+")
        a.add_argument("--arm",choices=("plain","guided"))
    for action in ("permit","commit","verify"):
        sub.add_parser(action).add_argument("receipt",type=Path)
    sub.choices["verify"].add_argument("--evidence",type=Path)
    for action in ("report","abandon","resend"):
        sub.add_parser(action).add_argument("campaign")
    sub.add_parser("history")
    a = parser.parse_args()
    if a.action == "init":
        return {"reviewer":bootstrap(a.store,"reviewer")}
    with Store(a.store,"reviewer") as book:
        if a.action=="reference":
            import tempfile
            from prepare_cpu import install
            with tempfile.TemporaryDirectory(dir=book.root) as tmp:
                install(Path(tmp)/"engine",a.assets)
                return {"runtime_pin":identity(sb.runtime(REAL,Path(tmp)))}
        if a.action=="enroll":
            return enroll(book,read(a.identity),a.key,a.profile,a.runtime_pin,a.history,a.weights)
        if a.action=="select":
            return select(book,a.campaign,a.mode,a.arm,a.files)
        if a.action=="approve":
            return approve(book,read(a.proposal),a.campaign,a.mode,a.arm,a.files)
        if a.action=="permit":
            return permit(book,read(a.receipt))
        if a.action=="commit":
            return acknowledge(book,read(a.receipt))
        if a.action=="verify":
            return verify(book,read(a.receipt),a.evidence)
        if a.action=="abandon":
            return abandon(book,a.campaign)
        if a.action=="report":
            return report(book,a.campaign)
        if a.action=="resend":
            row=book.trial(a.campaign,"selected","approved","launched","committed")
            return parse(row["acknowledgement"] or row["permit"] or row["approval"] or row["selection"])
        return book.history()


if __name__=="__main__":
    send(cli())
