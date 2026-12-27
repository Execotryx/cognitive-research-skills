"""Black-box and mutation checks for trusted orchestration and unaided release."""
from pathlib import Path
import tempfile,unittest,random,json
from copy import deepcopy
from dataclasses import replace
from pinned import (BANK, VIEWS, panels, decision, release_cli, verify_parent,
                    digest, dump, parse, lines, newfile, sha, check, v2, saved, V2, solver, task, public)
from capture import seal_raw,unaided,branch,strict_tally
import release_gate as gate
import develop
import performance
import feedback
from rivals import correct_field
from order_probes import draw,observations
from stress_test import baseline,correct
from archive_test import capture

class Channels(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.editor=self.root/"edit.md"
        self.old=self.root/"baseline.md"
        self.env=self.root/"settings.json"
        newfile(self.editor,"scripted rule solver fixture")
        newfile(self.old,"scripted incumbent with a known drop error")
        newfile(self.env,dump(dict(model="scripted",runner="test",tools=False,retries=0,
                                  wrapper="public inputs",decoding="deterministic",budget=1)))
        self.paths=[self.old,self.editor,self.env]

    def test_hash_and_replay(self):
        self.assertEqual(sha(Path(v2.__file__)),V2)
        _,m,o=verify_parent()
        self.assertEqual(len(m),480)
        self.assertEqual(len(o["details"]),60)

    def test_no_alias_acceptance(self):
        total=0
        for g in BANK.values():
            if g["base_plain"].card["family"]!="audit":
                continue
            correct={v:dump(i.key) for v,i in g.items()}
            self.assertTrue(v2.score_group(g,correct)["exact"])
            for v,i in g.items():
                for label in i.card["result_options"]:
                    ref=v2.canonical_result(i.card,[label])[0]
                    if label!=ref and ref in i.key["result"]:
                        change=dict(i.key,result=[label if t==ref else t for t in i.key["result"]])
                        result=v2.score_group(g,{**correct,v:dump(change)})
                        self.assertEqual(result["reward"],.5)
                        self.assertFalse(result["exact"])
                        total+=1
        self.assertEqual(total,20)

    def test_one_missing_view_fails(self):
        g=BANK["time1"]
        good={v:dump(i.key) for v,i in g.items()}
        for v in VIEWS:
            self.assertFalse(v2.score_group(g,{**good,v:""})["exact"])
            bad=good.copy();bad.pop(v)
            with self.assertRaises(ValueError):
                v2.score_group(g,bad)

    def test_frozen_copies_and_roles(self):
        d=deepcopy(saved()[0]["plain"])
        s=capture("plain",d)
        copy=s.read(BANK)
        v=VIEWS[0]
        d["time1"][v]="post hoc"
        self.assertNotEqual(d,copy)
        self.assertEqual(copy,s.read(BANK))
        with self.assertRaises(ValueError):
            feedback.analyze(BANK,replace(s,payload=s.payload+" "))
        with self.assertRaises(ValueError):
            feedback.analyze(BANK,replace(s,channel="assisted"))
        with self.assertRaises(ValueError):
            feedback.analyze(BANK,replace(s,panel="release"))
        altered=deepcopy(BANK)
        altered["time1"][v].card["decisions"].reverse()
        with self.assertRaises(ValueError):
            unaided(altered,s)
        alt=capture("guided",saved()[0]["guided"])
        r=branch(BANK,s,copy,"retry")
        t=branch(BANK,s,copy,"assisted")
        with self.assertRaises(ValueError):
            performance.audit(BANK,alt,r)
        with self.assertRaises(ValueError):
            performance.matched(BANK,s,t,r)

    def test_development_transport(self):
        root=self.root/"dev"
        develop.start(root,"guided",self.editor,self.env)
        def return_edit(stage,transform):
            jobs=list(map(parse,(root/(stage+".work.jsonl")).read_bytes().splitlines()))
            self.assertEqual(len(jobs),240)
            for x in jobs:
                self.assertEqual(set(x),{"id","seed","card","draft"} | ({"calculator_result"} if stage!="edit" else set()))
                self.assertFalse({"key","family","split","state","view"}&x["card"].keys())
            newfile(root/(stage+".out.jsonl"),lines([{"id":x["id"],"raw":transform(x)} for x in jobs]))
            return jobs
        self.assertFalse((root/"assisted.work.jsonl").exists())
        return_edit("edit",lambda x:x["draft"])
        develop.open_stage(root,self.editor,self.env,False)
        prior=sha(root/"learning.json")
        self.assertIsNone(parse((root/"learning.json").read_bytes())["graded_edit"])
        a=return_edit("retry",lambda x:x["draft"])
        b=return_edit("assisted",lambda x:solver(x["card"],None))
        self.assertTrue(all(x["id"]!=y["id"] and x["seed"]==y["seed"] and x["draft"]==y["draft"] and
                            x["calculator_result"] is None and type(y["calculator_result"]) is list for x,y in zip(a,b)))
        (root/"edit.out.jsonl").write_text("replaced after freeze")
        develop.open_stage(root,self.editor,self.env,True)
        perf=parse((root/"performance.json").read_bytes())
        self.assertEqual(perf["retry"]["exact_groups"],0)
        self.assertEqual(perf["assisted"]["exact_groups"],30)
        self.assertEqual(prior,sha(root/"learning.json"))
        self.assertFalse((root/"private-report.json").exists())
        with self.assertRaises(FileExistsError):
            develop.open_stage(root,self.editor,self.env,False)
        with self.assertRaises(FileExistsError):
            develop.open_stage(root,self.editor,self.env,True)

    def test_receipt_identity(self):
        valid='{"id":"a","raw":"answer"}'
        index={"a":("g","v")}
        for wrong in ("",valid+"\n"+valid,'{"id":"a","id":"a","raw":""}',
                      '{"id":"a","raw":1}','{"id":"b","raw":"answer"}',
                      '{"id":"a","raw":"","tool":"none"}'):
            with self.assertRaises(ValueError):
                release_cli.ingest(wrong,index)

    def test_private_cli(self):
        root=self.root/"one"
        self.assertEqual(gate.reserve(root,self.paths,"skill"),2616)
        raws=[]
        for a,policy in (("incumbent",baseline),("candidate",correct)):
            jobs=list(map(parse,(root/(a+".work.jsonl")).read_bytes().splitlines()))
            for x in jobs:
                self.assertEqual(set(x),{"card","id","seed"})
                self.assertFalse(set(x["card"])&{"key","family","view","split","state"})
            raws.append(jobs)
            newfile(root/(a+".raw.jsonl"),lines(dict(id=x["id"],raw=policy(x["card"])) for x in reversed(jobs)))
            newfile(root/(a+".assisted.jsonl"),"deliberately malformed extraneous file")
        self.assertTrue(all(x["id"]!=y["id"] and x["seed"]==y["seed"] and dump(x["card"])==dump(y["card"])
                            for x,y in zip(*raws,strict=True)))
        v=gate.score(root,self.paths)
        self.assertTrue(v["passes_checks"])
        self.assertTrue(v["diagnostic_only"])
        self.assertFalse(v["eligible_for_human_review"])
        self.assertIsNone(v["tool_access"])
        self.assertFalse(v["automatic_promotion"])
        with self.assertRaises(FileExistsError):
            gate.score(root,self.paths)
        # Second draw tests both modes, fresh reservation and mode separation.
        other=self.root/"two"
        self.assertEqual(gate.reserve(other,self.paths,"repair"),5392)
        ids=[set(parse((p/"private.json").read_bytes())["ids"]) for p in (root,other)]
        self.assertFalse(ids[0]&ids[1])
        self.assertEqual(len(gate.registry(self.root/".release-history")),412)
        for a in gate.ARMS:
            jobs=list(map(parse,(other/(a+".work.jsonl")).read_bytes().splitlines()))
            self.assertTrue(all(set(x)=={"card","id","seed","draft"} for x in jobs))
            newfile(other/(a+".raw.jsonl"),lines(dict(id=x["id"],raw=x["draft"] if a=="incumbent" else correct(x["card"])) for x in jobs))
        v=gate.score(other,self.paths)
        self.assertIn("no_solved_regression_group_A",v["failures"])
        self.assertFalse(v["eligible_for_human_review"])

    def test_drift_consumes_before_scoring(self):
        r=self.root/"aborted"
        gate.reserve(r,self.paths,"skill")
        self.env.write_text(self.env.read_text()+" ")
        with self.assertRaises(ValueError):
            gate.score(r,self.paths)
        with self.assertRaises(FileExistsError):
            gate.score(r,self.paths)
        self.assertFalse((r/"private-report.json").exists())
        self.env.write_text(dump(dict(tools=True,retries=0)))
        with self.assertRaises(ValueError):
            gate.reserve(self.root/"wrong",self.paths,"skill")

if __name__=="__main__":
    unittest.main(verbosity=2)
