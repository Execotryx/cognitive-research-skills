"""Reviewer-side controls using isolated scripted ledgers and deliberately inconsistent receipts."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import shutil
import unittest
from unittest.mock import patch

import assignment as jobs
import evaluator as E
import reviewer as R
import sandbox_runner as sb
import test_independent as original
from pinned import parse, lines
from receipts import (Store, bootstrap, packet, identity, stable, binding, check_result,
                      open_packet, recover)


class Case(unittest.TestCase):
    setUp=original.Experiment.setUp
    denied=original.Experiment.denied
    plan=original.Experiment.plan
    launch=original.Experiment.launch

    def files(self,*texts):
        paths=[]
        for i,text in enumerate(texts):
            path=self.root/("input-"+str(i))
            path.write_text("fixture:"+text)
            paths.append(path)
        return paths

    def delivery(self,name="delivered",mode="edit",model="correct"):
        _,g=self.plan(name,model,mode)
        c=self.launch(g)
        a=R.acknowledge(self.r,c)
        folder=self.root/(name+"-delivery")
        return E.disclose(self.e,a,folder),folder

    def rejected(self,out,folder,why):
        name=out["data"]["binding"]["campaign"]
        with self.assertRaisesRegex(ValueError,"remains spent") as err:
            R.verify(self.r,out,folder)
        self.assertIn(why,str(err.exception.__cause__))
        self.r.trial(name,"rejected")
        self.denied(R.report,self.r,name)
        self.denied(R.verify,self.r,out,folder)
        self.assertFalse(self.r.db.execute("SELECT 1 FROM traces WHERE campaign=?",(name,)).fetchone())


class Selection(Case):
    def test_signed_alternative_draw(self):
        files=self.files("incumbent","correct")
        args=("draw","skill",None,files)
        s=R.select(self.r,*args)
        self.assertEqual(self.r.reserved("draw"),s["data"]["plan"]["observations"])
        self.assertEqual(len(self.r.reserved("draw")),206)
        self.assertFalse(self.e.reserved("draw"))
        self.denied(E.reserve,self.e,packet(self.e.key,"selection",s["data"]),files)
        self.denied(E.reserve,self.e,s,files[::-1])
        with patch.object(E.secrets,"token_hex",side_effect=AssertionError("evaluator draw")):
            p=E.reserve(self.e,s,files)
        self.assertEqual(p["data"],s["data"]["plan"])
        self.denied(E.reserve,self.e,s,files)
        secret=parse(self.e.trial("draw")["secret"])
        secret["seed"]=identity(secret["seed"])
        gs,obs=jobs.build(secret["seed"],secret["excluded"],"skill",None)
        alt=jobs.describe(secret,gs,obs,self.e.policy)
        self.assertNotEqual(alt["jobs"],p["data"]["jobs"])
        self.denied(R.approve,self.r,packet(self.e.key,"proposal",alt),*args)
        for k,value in [("jobs",alt["jobs"]),("observations",obs),("automatic_promotion",True),
                        ("scorer","0"*64),("counts",dict(candidate=2616.0,incumbent=2616))]:
            self.denied(R.approve,self.r,packet(self.e.key,"proposal",dict(p["data"],**{k:value})),*args)
        R.approve(self.r,p,*args)
        self.denied(R.approve,self.r,p,*args)

    def test_missing_ticket_and_concurrent_selection(self):
        files=self.files("incumbent","weak")
        def select(_):
            with Store(self.r.root,"reviewer") as book:
                try:
                    return R.select(book,"once","skill",None,files)
                except ValueError as exc:
                    self.assertIn("already consumed",str(exc))
        with ThreadPoolExecutor(2) as pool:
            issued=[x for x in pool.map(select,range(2)) if x]
        self.assertEqual(len(issued),1)
        R.abandon(self.r,"once")
        self.denied(R.select,self.r,"once","skill",None,files)
        s=R.select(self.r,"next","repair",None,files)
        self.assertEqual(s["data"]["previous"],self.r.reserved("once"))
        self.assertTrue(set(self.r.reserved("next")).isdisjoint(self.r.reserved("once")))
        p=E.reserve(self.e,s,files)
        R.approve(self.r,p,"next","repair",None,files)
        self.assertFalse(self.e.reserved("once"))
        self.assertEqual(self.r.reserved("next"),self.e.reserved("next"))

    def test_import_mismatch_and_drift(self):
        hist=self.root/"prior"
        hist.write_text(identity("spent")+"\n")
        key=bootstrap(self.root/"R2","reviewer")
        offer=E.initialize(self.root/"E2",key,"scripted",history=hist)
        with Store(self.root/"R2","reviewer") as r,Store(self.root/"E2","evaluator") as e:
            self.denied(R.enroll,r,offer,e.own,"scripted")
            R.enroll(r,offer,e.own,"scripted",history=hist)
            files=self.files("incumbent","weak")
            s=R.select(r,"draw","skill",None,files)
            E.reserve(e,s,files)
            self.assertIn(identity("spent"),recover(r,r.trial("draw"))[1]["excluded"])
            r.db.execute("DELETE FROM observations WHERE campaign='draw'")
            self.denied(R.select,r,"new","skill",None,files)

    def test_changed_local_draw_before_permit(self):
        p,g=self.plan("before")
        request=packet(self.e.key,"start",dict(**binding(p,g),instance=identity("instance")))
        secret=parse(self.r.trial("before")["secret"])
        secret["seed"]=identity("altered")
        self.r.db.execute("UPDATE trials SET secret=?",(stable(secret),))
        self.denied(R.permit,self.r,request)
        self.r.trial("before","approved")
        R.abandon(self.r,"before")


class Rescoring(Case):
    def altered_commitment(self,name,change,mode="edit",model="correct"):
        # Simulate the peer signing a consistent commitment to an unsupported result.
        # This is deliberately separate from evaluator.disclose, which has its own replay.
        p,g=self.plan(name,model,mode)
        self.launch(g)
        row=self.e.trial(name,"completed")
        data=parse(row["outcome"])["data"]
        folder=self.root/(name+"-delivery")
        folder.mkdir()
        for rec in self.e.db.execute("SELECT * FROM traces WHERE campaign=?",(name,)):
            (folder/(rec["stage"]+".jsonl")).write_bytes(rec["body"])
        change(data,folder)
        out=packet(self.e.key,"outcome",data)
        commitment=packet(self.e.key,"commitment",dict(**data["binding"],outcome=identity(out)))
        # Signed, schema-valid receipts alone are insufficient.
        check_result(self.e.own,out,p,g,commitment,parse(row["permit"]))
        R.acknowledge(self.r,commitment)
        return out,folder

    def test_signed_edit_reward_and_non_decision_statistic(self):
        for field in ("reward","gains"):
            def change(data,folder):
                if field=="reward":
                    data["score"]["edit_score"]["reward"]+=0.1
                else:
                    data["score"]["change"]["gains"]+=1
            out,folder=self.altered_commitment("wrong-"+field,change)
            self.rejected(out,folder,"committed score differs")

    def test_signed_release_summary(self):
        def change(data,folder):
            score=data["score"]
            self.assertFalse(score["passes_checks"])
            score.update(passes_checks=True,parent_checks=True,failures=[],extra_exact=76,
                         extra_misses={},prior_exact=dict(A=1,B=1))
            score["main"]["trial"]["post"]=96
        out,folder=self.altered_commitment("unsupported",change,"skill","weak")
        self.rejected(out,folder,"committed score differs")
        self.assertEqual(len(self.r.reserved("unsupported")),206)

    def test_signed_repair_statistic_and_arm_substitution(self):
        def change(data,folder):
            data["score"]["snapshot_commits"].reverse()
        out,folder=self.altered_commitment("changed-snapshots",change,"repair")
        self.rejected(out,folder,"committed score differs")

    def test_signed_stops_and_signed_reordered_returns(self):
        for kind in ("stops","order","coverage","role"):
            def change(data,folder):
                proof=data["captures"]["edit"]["data"]
                path=folder/"edit.jsonl"
                if kind=="stops":
                    proof["stops"]={"fixture":239,"error":1}
                else:
                    rows=[parse(s) for s in path.read_bytes().splitlines()]
                    if kind=="order":
                        rows[0],rows[1]=rows[1],rows[0]
                    elif kind=="coverage":
                        rows.pop()
                    else:
                        rows[0]["calculator_result"]=[]
                    path.write_bytes(lines(rows).encode())
                    proof["output"]=jobs.sha(path)
                data["captures"]["edit"]=packet(self.e.key,"capture",proof)
            out,folder=self.altered_commitment("bad-"+kind,change)
            self.rejected(out,folder,{"stops":"metadata","order":"unordered",
                                      "coverage":"coverage","role":"malformed"}[kind])

    def test_no_evaluator_dependency_and_loss_after_verification(self):
        out,folder=self.delivery(model="failure")
        with patch.object(jobs,"score",side_effect=AssertionError("evaluator scoring")), \
             patch.object(E,"replay",side_effect=AssertionError("evaluator replay")):
            answer=R.verify(self.r,out,folder)
            self.assertEqual(answer["analysis"]["unaided"]["exact_answers"],239)
            self.assertTrue(answer["independently_rescored"])
            self.assertFalse(answer["automatic_promotion"])
            shutil.rmtree(folder)
            self.e.db.execute("DELETE FROM traces")
            self.assertEqual(R.report(self.r,"delivered"),answer)
            rec=self.r.db.execute("SELECT * FROM traces").fetchone()
            for field,value in (("body",b"bad"),("receipt",b"{}")):
                self.r.db.execute("UPDATE traces SET "+field+"=?",(value,))
                self.denied(R.report,self.r,"delivered")
                self.r.db.execute("UPDATE traces SET "+field+"=?",(rec[field],))
            self.r.db.execute("DELETE FROM traces")
            self.denied(R.report,self.r,"delivered")

    def test_missing_extra_and_wrong_trace_directory(self):
        for kind in ("missing","extra","short","link","absent"):
            out,folder=self.delivery("transport-"+kind)
            path=folder/"edit.jsonl"
            if kind=="missing":
                path.unlink()
            if kind=="extra":
                (folder/"assisted.jsonl").write_bytes(path.read_bytes())
            if kind=="short":
                path.write_bytes(path.read_bytes()[:-1])
            if kind=="link":
                other=self.root/"other.jsonl"
                path.rename(other)
                path.symlink_to(other)
            if kind=="absent":
                folder=None
            self.rejected(out,folder,{"missing":"trace set","extra":"trace set","short":"bytes changed",
                                      "link":"symbolic links","absent":"missing trace"}[kind])

    def test_swapped_arms(self):
        out,folder=self.delivery("swap","skill")
        left,right=[folder/(k+".jsonl") for k in jobs.gate.ARMS]
        a,b=left.read_bytes(),right.read_bytes()
        left.write_bytes(b)
        right.write_bytes(a)
        self.rejected(out,folder,"bytes changed")

    def test_signed_invalid_capture_shape_is_terminal(self):
        p,g=self.plan("shape")
        self.launch(g)
        row=self.e.trial("shape","completed")
        data=parse(row["outcome"])["data"]
        data["captures"]=["edit"]  # valid names in the wrong container
        out=packet(self.e.key,"outcome",data)
        R.acknowledge(self.r,packet(self.e.key,"commitment",
                                  dict(**data["binding"],outcome=identity(out))))
        folder=self.root/"delivery"
        folder.mkdir()
        (folder/"edit.jsonl").write_bytes(self.e.db.execute("SELECT body FROM traces").fetchone()[0])
        self.rejected(out,folder,"capture map")

    def test_signed_missing_binding_and_duplicate_commitment(self):
        p,g=self.plan("bad-binding")
        self.launch(g)
        row=self.e.trial("bad-binding","completed")
        data=parse(row["outcome"])["data"]
        tags=data.pop("binding")
        out=packet(self.e.key,"outcome",data)
        R.acknowledge(self.r,packet(self.e.key,"commitment",
                                  dict(**tags,outcome=identity(out))))
        _,g2=self.plan("valid")
        legitimate=self.launch(g2)
        duplicate=packet(self.e.key,"commitment",dict(legitimate["data"],outcome=identity(out)))
        self.denied(R.acknowledge,self.r,duplicate)
        ack=R.acknowledge(self.r,legitimate)
        folder=self.root/"delivery"
        folder.mkdir()
        (folder/"edit.jsonl").write_bytes(self.e.db.execute(
            "SELECT body FROM traces WHERE campaign='bad-binding'").fetchone()[0])
        with self.assertRaisesRegex(ValueError,"remains spent"):
            R.verify(self.r,out,folder)
        self.r.trial("bad-binding","rejected")
        self.r.trial("valid","committed")
        other=self.root/"other"
        v=E.disclose(self.e,ack,other)
        self.assertTrue(R.verify(self.r,v,other)["independently_rescored"])


class Lifecycle(Case):
    def test_two_verifiers_one_transition(self):
        out,folder=self.delivery()
        def verify_once(_):
            with Store(self.r.root,"reviewer") as book:
                try:
                    return R.verify(book,out,folder)
                except ValueError as exc:
                    self.assertIn("unknown or ambiguous committed outcome",str(exc))
        with ThreadPoolExecutor(2) as pool:
            reports=[x for x in pool.map(verify_once,range(2)) if x]
        self.assertEqual(reports,[R.report(self.r,"delivered")])
        self.assertEqual(self.r.db.execute("SELECT COUNT(*) FROM traces").fetchone()[0],1)
        self.assertEqual([x["status"] for x in self.r.history()],
                         ["selected","approved","launched","committed","verified"])

    def test_redelivery_only_originals(self):
        out,folder=self.delivery(model="copy")
        ack=parse(self.r.trial("delivered")["acknowledgement"])
        E.reviews(self.e,"delivered")
        copy=self.root/"redelivered"
        self.assertEqual(E.disclose(self.e,ack,copy),out)
        self.assertEqual([f.name for f in copy.iterdir()],["edit.jsonl"])
        self.assertEqual((copy/"edit.jsonl").read_bytes(),(folder/"edit.jsonl").read_bytes())
        report=R.verify(self.r,out,copy)
        self.assertEqual(report["analysis"]["edit_score"]["reward"],0)
        self.assertIsNone(report["graded_edit"])
        self.assertFalse(report["eligible_for_human_review"])
        self.assertFalse(report["automatic_promotion"])

    def test_changed_reviewer_authority_and_selection_after_replay(self):
        out,folder=self.delivery()
        answer=R.verify(self.r,out,folder)
        old=self.r.trial("delivered")
        for field in ("selection","proposal","approval","start","permit","commitment",
                      "acknowledgement","outcome"):
            data=parse(old[field])
            data["signature"]="0"*128
            sql="UPDATE trials SET "+field+"=? WHERE campaign='delivered'"
            self.r.db.execute(sql,(stable(data),))
            self.denied(R.report,self.r,"delivered")
            self.r.db.execute(sql,(old[field],))
        self.assertEqual(R.report(self.r,"delivered"),answer)
        with patch.object(jobs,"code_id",return_value="0"*64):
            self.denied(R.report,self.r,"delivered")

    def test_lost_release_delivery_stays_spent(self):
        out,folder=self.delivery("lost","skill")
        lost=set(self.r.reserved("lost"))
        self.assertEqual(len(lost),206)
        (folder/"candidate.jsonl").unlink()
        self.rejected(out,folder,"trace set")
        files=self.files("incumbent","correct")
        self.denied(R.select,self.r,"lost","skill",None,files)
        issued=R.select(self.r,"future","repair",None,files)
        self.assertEqual(set(issued["data"]["previous"]),lost)
        self.assertTrue(lost.isdisjoint(self.r.reserved("future")))
        self.assertFalse(issued["data"]["plan"]["automatic_promotion"])


if __name__=="__main__":
    unittest.main(verbosity=2)
