"""Offline adversarial and positive controls. No model or deployment claims."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import os
import shutil
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import assignment as jobs
import evaluator as E
import reviewer as R
import sandbox_runner as sb
from pinned import HOME,parse,dump,lines,decision,sha,V2,v2
from receipts import (bootstrap,Store,identity,stable,packet,open_packet,binding,
                      check_result,Ed25519PrivateKey)
from capture import strict_tally
import stress_test as script
import performance


class Experiment(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        pub=bootstrap(self.root/"R","reviewer")
        self.offer=E.initialize(self.root/"E",pub,"scripted")
        self.r=Store(self.root/"R","reviewer")
        self.e=Store(self.root/"E","evaluator")
        self.addCleanup(self.r.close)
        self.addCleanup(self.e.close)
        R.enroll(self.r,self.offer,self.e.own,"scripted")

    def denied(self, fn, *args):
        with self.assertRaises((ValueError,TypeError,sqlite3.IntegrityError,PermissionError)):
            fn(*args)

    def plan(self, name, model="correct", mode="edit", arm="guided"):
        paths = []
        if mode!="edit":
            arm=None
            inc=self.root/"incumbent.md"
            inc.write_text("fixture:incumbent")
            paths.append(inc)
        f=self.root/(name+".md")
        f.write_text("fixture:"+model)
        paths.append(f)
        selection=R.select(self.r,name,mode,arm,paths)
        p=E.reserve(self.e,selection,paths)
        return p,R.approve(self.r,p,name,mode,arm,paths)

    def launch(self,g):
        return E.run(self.e,g,lambda req:R.permit(self.r,req))

    def finish(self,c):
        self.assertNotIn("score",c["data"])
        ack=R.acknowledge(self.r,c)
        evidence=self.root/(ack["data"]["campaign"]+"-traces")
        out=E.disclose(self.e,ack,evidence)
        answer=R.verify(self.r,out,evidence)
        self.assertEqual(answer,R.report(self.r,answer["campaign"]))
        self.assertEqual(answer["independently_rescored"],answer["status"]=="completed")
        self.assertFalse(answer["automatic_promotion"])
        self.assertFalse(answer["eligible_for_human_review"])
        self.assertIsNone(answer["graded_edit"])
        return answer

    def test_strict_skill_and_editor(self):
        seen=set()
        for mode in ("skill","repair"):
            for fn in ("weak","correct"):
                name=mode+"-"+fn
                p,g=self.plan(name,fn,mode)
                ids=set(p["data"]["observations"])
                self.assertEqual(len(ids),206)
                self.assertFalse(ids & seen)
                seen.update(ids)
                expected={"skill":2616,"repair":5392}[mode]
                self.assertEqual(p["data"]["counts"],dict(incumbent=expected,candidate=expected))
                # Try to hand the evaluator an externally repaired candidate record.
                plan,secret,groups=E.recover_plan(self.e,self.e.trial(name))
                bank=jobs.gate.groupbank(groups)
                wrong=jobs.gate.bind(groups,"control","candidate",{"test":True},
                                     decision.outputs(groups,lambda card,*d:script.wrong_set(card)))
                repaired=performance.apply_calculator(bank,wrong).read(bank)
                self.assertEqual(strict_tally(bank,repaired)["exact_groups"],len(groups))
                stream,work,index=jobs.work(groups,secret,"candidate")
                left=jobs.work(groups,secret,"incumbent")[1]
                for x,y in zip(work,left,strict=True):
                    self.assertEqual(x["seed"],y["seed"])
                    self.assertNotEqual(x["id"],y["id"])
                    self.assertEqual(x["prompt"].split("\nCASE\n")[1],y["prompt"].split("\nCASE\n")[1])
                upload=lines([dict(id=j["id"],raw=repaired[c][v])
                              for j in work for c,v in [index[j["id"]]]])
                (self.root/"candidate.raw.jsonl").write_text(upload)
                # Change the submitter's text after reservation to a perfect solver.
                (self.root/(name+".md")).write_text("fixture:correct")
                answer=self.finish(self.launch(g))
                self.assertEqual(answer["status"],"completed")
                score=answer["analysis"]
                self.assertEqual(score["passes_checks"],fn=="correct")
                self.assertEqual(score["extra_exact"],76 if fn=="correct" else 0)
                self.assertEqual(score["main"]["trial"]["post"],96 if fn=="correct" else 0)
                self.assertFalse(score["automatic_promotion"])
                trace=self.e.db.execute("SELECT body FROM traces WHERE campaign=? AND stage='candidate'",
                                        (name,)).fetchone()[0]
                rows,_=jobs.validate(trace,work,index,"scripted")
                tally=strict_tally(bank,rows)
                self.assertEqual(tally["exact_groups"],len(groups) if fn=="correct" else 0)
                self.assertEqual(rows==repaired,fn=="correct")
                print("DIRECT",name,"groups",tally["exact_groups"],"/",len(groups),
                      "review",answer["eligible_for_human_review"],flush=True)
        self.assertEqual(len(seen),824)

    def test_learning_then_separate_reviews(self):
        _,g=self.plan("edit-copy","copy")
        self.denied(E.reviews,self.e,"edit-copy")
        c=self.launch(g)
        self.denied(E.reviews,self.e,"edit-copy")
        before=self.finish(c)
        self.assertEqual(before["analysis"]["edit_score"]["reward"],0)
        review=E.reviews(self.e,"edit-copy")
        self.assertEqual(review["matched"]["n"],240)
        self.assertEqual(review["retry"]["calls"],0)
        self.assertEqual(review["assisted"]["calls"],240)
        self.assertIsNone(review["graded_edit"])
        self.denied(E.reviews,self.e,"edit-copy")
        self.assertEqual(before,R.report(self.r,"edit-copy"))
        p,g=self.plan("edit-good","correct",arm="plain")
        answer=self.finish(self.launch(g))
        self.assertGreater(answer["analysis"]["edit_score"]["reward"],0)
        self.assertEqual(answer["analysis"]["parent"],p["data"]["parent"])

    def test_scripted_failure_retained(self):
        _,g=self.plan("one-empty","failure")
        answer=self.finish(self.launch(g))
        self.assertEqual(answer["analysis"]["unaided"]["n"],240)
        self.assertEqual(answer["analysis"]["unaided"]["exact_answers"],239)

    def test_interrupt_and_no_retry(self):
        _,g=self.plan("crash","interrupt")
        c=self.launch(g)
        self.denied(self.launch,g)
        self.assertEqual(self.finish(c)["status"],"aborted")
        self.denied(E.reviews,self.e,"crash")
        self.denied(self.plan,"crash")

    def test_edited_secret_and_changed_parent(self):
        p,g=self.plan("broken")
        name="broken"
        row=self.e.trial(name)
        secret=parse(row["secret"])
        secret["arm"]="plain"
        self.e.db.execute("UPDATE trials SET secret=? WHERE campaign=?",(stable(secret),name))
        with patch.object(sb,"run",wraps=sb.run) as called:
            self.assertEqual(self.finish(self.launch(g))["status"],"aborted")
            self.assertFalse(any(not c.kwargs.get("probe") for c in called.call_args_list))
        p2,g2=self.plan("archive")
        original=jobs.develop.jobs_for
        def changed(*args):
            items,index=original(*args)
            items[0]["draft"]="substitution"
            return items,index
        def changed_worker(book,row):
            with patch.object(jobs.develop,"jobs_for",changed):
                return E.recover(book,row)
        with patch.object(E,"recover_plan",changed_worker):
            self.assertEqual(self.finish(self.launch(g2))["status"],"aborted")

    def test_fresh_permit_across_restored_store(self):
        _,g=self.plan("recovered")
        for branch in ("old","again"):
            shutil.copytree(self.e.root,self.root/branch)
        issued=[]
        def ask(req):
            issued.append(R.permit(self.r,req))
            return issued[-1]
        c=E.run(self.e,g,ask)
        with Store(self.root/"old","evaluator") as clone:
            self.denied(E.run,clone,g,lambda req:issued[0])
            self.assertEqual(clone.db.execute("SELECT count(*) FROM traces").fetchone()[0],0)
        with Store(self.root/"again","evaluator") as clone:
            self.denied(E.run,clone,g,ask)
        self.assertEqual(len(issued),1)
        self.assertEqual(self.finish(c)["status"],"completed")

    def test_competing_claims_and_abandon(self):
        _,g=self.plan("race")
        def go(_):
            with Store(self.e.root,"evaluator") as other:
                try:
                    E.authorize(other,g)
                    return 1
                except ValueError:
                    return 0
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(go,range(2))),1)
        R.abandon(self.r,"race")
        self.denied(self.launch,g)
        self.denied(R.report,self.r,"race")

    def test_integrity_replay_and_wrong_signer(self):
        p,g=self.plan("first")
        _,other=self.plan("other","weak")
        self.denied(self.launch,packet(Ed25519PrivateKey.generate(),"approval",g["data"]))
        self.denied(self.launch,packet(self.r.key,"approval",dict(g["data"],campaign="other")))
        self.denied(self.launch,p)
        c=self.launch(g)
        self.denied(E.disclose,self.e,g)
        self.denied(R.acknowledge,self.r,packet(self.e.key,"commitment",dict(c["data"],dispatch="0"*64)))
        a=R.acknowledge(self.r,c)
        self.denied(R.acknowledge,self.r,c)
        evidence=self.root/"delivery"
        out=E.disclose(self.e,a,evidence)
        bad=deepcopy(out)
        bad["data"]["automatic_promotion"]=True
        self.denied(R.verify,self.r,bad)
        self.denied(R.verify,self.r,packet(self.e.key,"outcome",bad["data"]))
        self.denied(R.verify,self.r,packet(Ed25519PrivateKey.generate(),"outcome",out["data"]))
        self.assertEqual(R.verify(self.r,out,evidence)["status"],"completed")
        self.denied(R.verify,self.r,out)
        self.denied(self.launch,g)
        self.denied(E.run,self.e,other,lambda req:a)
        R.abandon(self.r,"other")

    def test_reject_wrong_files_reused_observation_and_role(self):
        inc,art=self.root/"a",self.root/"b"
        inc.write_text("fixture:incumbent")
        art.write_text("fixture:weak")
        selection=R.select(self.r,"fresh","skill",None,[inc,art])
        p=E.reserve(self.e,selection,[inc,art])
        self.denied(R.approve,self.r,p,"fresh","skill",None,[art,inc])
        self.denied(R.approve,self.r,p,"fresh","repair",None,[inc,art])
        self.denied(R.approve,self.r,p,"fresh","skill",None,[inc,inc])
        self.denied(R.approve,self.r,p,"fresh","skill",None,[inc,self.e.root/"private.key"])
        R.approve(self.r,p,"fresh","skill",None,[inc,art])
        R.abandon(self.r,"fresh")
        alternate=deepcopy(p["data"])
        alternate["campaign"]="different"
        alternate["observations"]=sorted([identity(i) for i in range(205)]+p["data"]["observations"][:1])
        self.denied(R.approve,self.r,packet(self.e.key,"proposal",alternate),"different","skill",None,[inc,art])
        self.assertEqual(self.r.db.execute("SELECT COUNT(*) FROM observations").fetchone()[0],206)
        self.denied(self.r.trial,"different")

    def test_loss_before_disclosure_and_replay_audit(self):
        _,g=self.plan("evidence")
        c=self.launch(g)
        ack=R.acknowledge(self.r,c)
        db=self.e.db
        trace=db.execute("SELECT * FROM traces").fetchone()
        db.execute("DELETE FROM traces")
        self.denied(E.disclose,self.e,ack,self.root/"traces")
        self.denied(R.report,self.r,"evidence")
        db.execute("INSERT INTO traces VALUES(?,?,?,?)",tuple(trace))
        db.execute("UPDATE traces SET body=?",(b"wrong",))
        self.denied(E.disclose,self.e,ack,self.root/"traces")
        db.execute("UPDATE traces SET body=?",(trace["body"],))
        evidence=self.root/(ack["data"]["campaign"]+"-traces")
        out=E.disclose(self.e,ack,evidence)
        R.verify(self.r,out,evidence)
        self.assertTrue(E.audit(self.e,"evidence")["reproduced"])
        db.execute("DELETE FROM traces")
        self.denied(E.audit,self.e,"evidence")

    def test_abort_after_started_and_abandon_late_commit(self):
        p,g=self.plan("signal")
        with patch.object(E,"recover_plan",side_effect=SystemExit("killed")):
            with self.assertRaises(SystemExit):
                self.launch(g)
        self.assertEqual(self.e.trial("signal")["status"],"executing")
        self.denied(self.launch,g)
        self.assertEqual(self.finish(E.complete(self.e,"signal",False))["status"],"aborted")
        _,g=self.plan("stale")
        c=self.launch(g)
        R.abandon(self.r,"stale")
        self.denied(R.acknowledge,self.r,c)

    def test_mislabeled_profile(self):
        wrong=deepcopy(self.offer["data"])
        wrong["runtime"]["profile"]="qwen35"
        fake=packet(self.e.key,"identity",wrong)
        self.denied(R.check_policy,open_packet(fake,"identity",self.e.own),"qwen35",identity(wrong["runtime"]))
        broken=deepcopy(self.offer["data"])
        broken["sandbox"]["no_sockets"]=False
        self.denied(R.check_policy,broken,"scripted",None)
        self.denied(R.enroll,self.r,self.offer,self.e.own,"scripted")
        self.denied(R.enroll,self.r,self.offer,self.r.own,"scripted")

    def test_sandbox_requirements(self):
        self.assertTrue(all(sb.preflight(self.e.root).values()))
        _,g=self.plan("closed")
        with patch.object(sb,"preflight",side_effect=ValueError("no filter")):
            c=self.launch(g)
        self.assertEqual(self.finish(c)["status"],"aborted")
        self.assertEqual(self.e.db.execute("SELECT count(*) FROM traces").fetchone()[0],0)
        self.denied(E.initialize,self.root/"bogus",self.r.own,"qwen35")
        self.denied(E.initialize,self.root/"mixed",self.r.own,"scripted",self.root)


class Pipeline(unittest.TestCase):
    def test_invalid_trace_matrices(self):
        idx={"a":("c","v"),"b":("c","w")}
        work=[dict(id=k,seed=1) for k in idx]
        original=[dict(x,raw="{}",stop="fixture") for x in work]
        case=lambda b:jobs.validate(b,work,idx,"scripted")
        case(lines(original).encode())
        for wrong in [[],original[:1],original[::-1],original*2,[original[0]]*2]:
            with self.assertRaises(ValueError):
                case(lines(wrong).encode())
        for change in (dict(id="alien"),dict(seed=True),dict(seed=2),dict(raw=4),
                       dict(stop="unknown"),dict(calculator_result=[]),dict(raw="")):
            with self.assertRaises(ValueError):
                case(lines([dict(original[0],**change),original[1]]).encode())
        for buf in [lines(original).encode()[:-1], lines(original).replace('"raw":','"raw":"x","raw":').encode()]:
            with self.assertRaises(ValueError):
                case(buf)

    def test_real_trace_contract_against_archive(self):
        # Exercise the *live parser* with historical bytes and token spellings, in the new batch shape.
        import live_results as lr
        rows=lr.read_trace("incumbent.raw")
        for i,r in enumerate(rows):
            r.update(block=i//3,slot=i%3,prefix_tokens=0)
        vocab=parse((HOME/"evidence/verified.json").read_bytes())["vocabulary"]
        visible=set(range(33,127))|set(range(161,173))|set(range(174,256))
        decode={chr(x):x for x in visible}
        decode.update({chr(256+i):b for i,b in enumerate(sorted(set(range(256))-visible))})
        def text(ids):
            return bytes(decode[c] for i in ids for c in vocab[str(i)]).decode("utf8","replace")
        idx={r["id"]:("pilot",i) for i,r in enumerate(rows)}
        def validate(first):
            return jobs.validate(lines([first]+rows[1:]).encode(),rows,idx,"qwen35",text)
        self.assertEqual(len(validate(rows[0])[0]["pilot"]),48)
        for different in (dict(raw="changed"),dict(slot=1),dict(prefix_tokens=1),dict(prompt_tokens=8100),
                          dict(generated_ids=[]),dict(stop="limit"),dict(prefill_seconds=-1)):
            with self.assertRaises(ValueError):
                validate(dict(rows[0],**different))

    def test_draw_capacity(self):
        seen=set(parse((HOME/"evidence/spent.json").read_bytes())["observations"])
        for n in range(12):
            mode=("skill","repair")[n%2]
            groups,ids=jobs.build("capacity"+str(n),seen,mode,None)
            self.assertEqual(len(ids),206)
            self.assertTrue(seen.isdisjoint(ids))
            seen.update(ids)
            self.assertEqual(len(groups)*8,jobs.SIZES[mode])
        self.assertEqual(sha(Path(v2.__file__)),V2)


if __name__=="__main__":
    unittest.main(verbosity=2)
