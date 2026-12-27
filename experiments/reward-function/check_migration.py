"""Exercise the digest-only migration helper on throwaway old and new stores."""
from pathlib import Path
import tempfile
import sys
import sqlite3
from contextlib import closing

import export_history as migrate
sys.path.insert(0,str(Path(__file__).resolve().parent/"reward-separation"))
import evaluator as E
import reviewer as R
from receipts import bootstrap,Store,recover,identity
from pinned import check,sha

def expect_refusal(fn,*args):
    try:
        fn(*args)
    except (ValueError,FileExistsError):
        return
    raise AssertionError("expected refusal")

def run(tmp):
    old=tmp/"old.sqlite"
    # Minimal v1-compatible observations table, with both reserved and imported identities.
    with closing(sqlite3.connect(old)) as db,db:
        db.execute("CREATE TABLE observations(digest TEXT PRIMARY KEY,campaign TEXT NOT NULL)")
        db.executemany("INSERT INTO observations VALUES(?,?)",
                       [(identity(1),"allocated"),(identity(2),"imported")])
    before=sha(old)
    more=tmp/"additional"
    more.write_text(identity(2)+"\n"+identity(3)+"\n")
    combined=migrate.collect([old],[more])
    check(combined==sorted(map(identity,[1,2,3])) and sha(old)==before,"old history changed")
    path=tmp/"combined"
    migrate.export(path,combined)
    expect_refusal(migrate.export,path,combined)
    check(path.stat().st_mode & 0o077==0,"private history")
    more.write_text("invalid\n")
    expect_refusal(migrate.collect,[],[more])
    expect_refusal(migrate.export,tmp/"blank",[])
    k=bootstrap(tmp/"reviewer","reviewer")
    offer=E.initialize(tmp/"evaluator",k,"scripted",history=path)
    files=[tmp/"a",tmp/"b"]
    files[0].write_text("fixture:incumbent")
    files[1].write_text("fixture:correct")
    with Store(tmp/"reviewer","reviewer") as r,Store(tmp/"evaluator","evaluator") as e:
        R.enroll(r,offer,e.own,"scripted",history=path)
        selected=R.select(r,"lost","skill",None,files)
        R.abandon(r,"lost")
        second=R.select(r,"active","skill",None,files)
        proposal=E.reserve(e,second,files)
        R.approve(r,proposal,"active","skill",None,files)
        check(set(combined)<=set(recover(r,r.trial("active"))[1]["excluded"]),"missing exclusions")
        history=migrate.collect([r.root/"ledger.sqlite",e.root/"ledger.sqlite"],[path])
        check(len(history)==3+206*2 and set(selected["data"]["plan"]["observations"])<=set(history),
              "lost prior allocation")
        print("Migration passed. Preserved 3 imported, 206 abandoned and 206 approved identities.")

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp))
