"""Strict scoring core and diagnostic file import. Only reviewer.py grants review eligibility."""
from pathlib import Path
import argparse, secrets, random
from pinned import (HOME, HISTORICAL, V2, VIEWS, panels, release_cli, verify_parent,
                    digest, dump, parse, lines, newfile, sha, check, decision, v2)
from capture import seal_raw, unaided, strict_tally
from order_probes import draw, observations

ARMS=("incumbent","candidate")
def groupbank(gs):
    bank={x.name:x.g for x in gs}
    check(len(bank)==len(gs),"duplicate panel row")
    return bank

def binding(gs,run,arm,pins):
    return digest(dump([run,arm,pins,[(x.name,digest(dump([panels.request(x,v) for v in VIEWS]))) for x in gs]]))

def bind(gs,run,arm,pins,answers):
    return seal_raw(groupbank(gs),answers,run=run,arm=arm,panel="release",
                    binding=binding(gs,run,arm,pins))

def test_boundary(gs,run,pins,left,right):
    """Pure checks. A numerical pass in this function has no release authority."""
    bank=groupbank(gs)
    rows=[]
    for arm,s in zip(ARMS,(left,right),strict=True):
        check((s.run,s.arm,s.panel)==(run,arm,"release") and s.binding==binding(gs,run,arm,pins),
              "wrong project, panel, candidate or settings")
        rows.append(unaided(bank,s))
    a,b=rows
    core=[x for x in gs if x.kind!="extra"]
    plus=[x for x in gs if x.kind=="extra"]
    mode="repair" if any(x.kind=="fault" for x in gs) else "skill"
    check(len(core)=={"skill":251,"repair":598}[mode] and len(plus)==76 and len(observations(gs))==206,
          "incomplete release suite")
    base=decision.assess(core,*({x.name:r[x.name] for x in core} for r in rows))
    fail=list(base["failures"])
    ok=0
    qualified={}
    for lot in ("A","B"):
        # Ensure there is genuinely solved baseline work to protect in each lot.
        q=sum(v2.score_group(x.g,a[x.name])["exact"] for x in core if x.kind=="trial" and x.lot==lot)
        qualified[lot]=q
        if not q:
            fail.append("no_solved_regression_group_"+lot)
    misses={}
    for x in plus:
        c=x.name
        exact=v2.score_group(x.g,b[c])["exact"]
        ok+=int(exact)
        if not exact:
            misses[x.test]=misses.get(x.test,0)+1
        stats,_=decision.compare(x,a[c],b[c])
        if stats["protected"] or stats["lost"] or stats["silent"]:
            fail.append("additional_regression")
    if ok!=len(plus):
        fail.append("additional_conformance")
    return dict(passes_checks=not fail,failures=sorted(set(fail)),parent_checks=base["passed"],
                prior_exact=qualified,main=base["counts"],extra_exact=ok,extra_total=len(plus),
                extra_misses=misses,automatic_promotion=False)

def source_ids():
    verify_parent()
    return dict(historical=HISTORICAL,v2=V2,original=release_cli.source_ids(),
                modules={f:sha(HOME/f) for f in ("release_gate.py","capture.py","pinned.py","order_probes.py",
                         "evidence/plan.json","evidence/spent.json")})

def pins(paths):
    codes=release_cli.frozen_files(paths)
    settings=parse(paths[2].read_bytes())
    check(type(settings) is dict and settings.get("tools") is False and
          type(settings.get("retries")) is int and settings["retries"]==0 and
          all(settings.get(k) for k in ("model","runner","decoding","wrapper","budget")),
          "supply frozen tools-off, zero-retry settings with model, runner, decoding, wrapper and budget")
    return {"artifacts":codes,"evaluator":source_ids()}

def emit(groups,seed,arm):
    jobs,index=release_cli.emit(groups,seed+"/raw-only/v1",arm)
    check(len(index)==len(groups)*8,"work coverage")
    return jobs,index

def registry(p):
    return set(p.read_text().splitlines()) if p.is_file() else set()

def reserve(root,paths,mode):
    bound=pins(paths)
    root=root.resolve()
    root.mkdir(exist_ok=False,parents=True,mode=0o700)
    history=root.parent/".release-history"
    lock=root.parent/".release-reserving"
    lock.touch(exist_ok=False)
    excluded=registry(history)|set(parse((HOME/"evidence/spent.json").read_bytes())["observations"])
    seed=secrets.token_hex(32)
    groups=draw(seed,excluded,mode)
    ids=observations(groups)
    with history.open("a") as out:
        out.writelines(k+"\n" for k in sorted(ids))
    lock.unlink()
    manifest=dict(pins=bound,mode=mode,seed=seed,excluded=sorted(excluded),ids=sorted(ids),work={})
    for a in ARMS:
        jobs,_=emit(groups,seed,a)
        p=root/(a+".work.jsonl")
        newfile(p,lines(jobs))
        manifest["work"][a]=sha(p)
    newfile(root/"private.json",dump(manifest)+"\n")
    newfile(root/"private.sha256",sha(root/"private.json")+"\n")
    return len(groups)*8

def freeze(root,paths):
    # First attempt consumes the panel, including interruptions and malformed submissions.
    newfile(root/"SPENT","One-use comparison. Keep this panel out of future selection.\n")
    check(sha(root/"private.json")==(root/"private.sha256").read_text().strip(),"ticket drift")
    t=parse((root/"private.json").read_bytes())
    check(pins(paths)==t["pins"],"settings, artifact or evaluator changed")
    groups=draw(t["seed"],t["excluded"],t["mode"])
    ids=observations(groups)
    check(sorted(ids)==t["ids"] and ids<=registry(root.parent/".release-history"),"reservation drift")
    sealed=[]
    for a in ARMS:
        jobs,index=emit(groups,t["seed"],a)
        p=root/(a+".work.jsonl")
        check(sha(p)==t["work"][a] and p.read_bytes()==lines(jobs).encode(),"worker input drift")
        raw_file=root/(a+".raw.jsonl")
        buf=raw_file.read_bytes()
        rows=release_cli.ingest(buf.decode("utf8"),index)
        snapshot=bind(groups,t["seed"],a,t["pins"],rows)
        newfile(root/(a+".sealed.jsonl"),buf.decode("utf8"))
        sealed.append(snapshot)
    newfile(root/"commits.json",dump([s.commit for s in sealed])+"\n")
    return t,groups,sealed

def score(root,paths):
    t,groups,sealed=freeze(root,paths)
    verdict=test_boundary(groups,t["seed"],t["pins"],*sealed)
    verdict.update(eligible_for_human_review=False,mode=t["mode"],
                   evidence="unverified file import",diagnostic_only=True,
                   raw_commits=[s.commit for s in sealed],tool_access=None,automatic_promotion=False)
    newfile(root/"private-report.json",dump(verdict)+"\n")
    return verdict

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command",choices=["new-skill","new-repair","score"])
    cli.add_argument("dir",type=Path)
    cli.add_argument("files",type=Path,nargs=3,metavar="ARTIFACT")
    a=cli.parse_args()
    if a.command=="score":
        v=score(a.dir.resolve(),a.files)
        print("Diagnostic only. Imported files cannot qualify for human review.")
        raise SystemExit(1)
    print(reserve(a.dir,a.files,a.command[4:]),"requests per worker")
