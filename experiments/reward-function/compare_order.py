"""Diagnostic comparison with the previous public development capture, aligned by draft and view."""
import argparse
import json
from pathlib import Path
from zipfile import ZipFile
from replay_trial import ROOT,EDITOR,approved
import assignment as jobs
from pinned import parse,check,sha
from receipts import read

BASE="e449633c6701c89e538cfc34fd6ce7934b3d5940eec94fa4fb4f7bd2065e9318"


def aligned(secret,plan,trace,proof):
    stream,work,index=jobs.work(None,secret,"edit")
    check(jobs.rawhash(stream)==plan["jobs"]["edit"]==proof["input"] and
          jobs.rawhash(trace)==proof["output"],"input or answer drift")
    rows=[parse(line) for line in trace.splitlines()]
    result={}
    for i,(job,row) in enumerate(zip(work,rows,strict=True)):
        check(row["id"]==job["id"] and row["seed"]==job["seed"],"changed assignment")
        key=index[row["id"]]
        check(key not in result,"duplicate observation")
        result[key]=(i,job["prompt"],row["raw"],row["generated_ids"],row["stop"])
    check(len(result)==240,"coverage")
    return result


def compare(archive):
    check(sha(archive)==BASE,"different earlier public package")
    with ZipFile(archive) as z:
        def old(filename):
            return z.read("reward-separation-tested/evidence/live/"+filename)
        check(old("editor.txt").decode()==EDITOR,"editor changed")
        prior=parse(old("proposal.json"))["data"]
        before=aligned(dict(mode="edit",arm=prior["arm"],seed=parse(old("order.json"))["seed"],
                            texts={"editor":EDITOR}),prior,old("edit.trace.jsonl"),
                       parse(old("outcome.json"))["data"]["captures"]["edit"]["data"])
    folder=ROOT/"evidence/live"
    _,_,_,_,plan,secret=approved(folder)
    after=aligned(secret,plan,(folder/"traces/edit.jsonl").read_bytes(),
                  read(folder/"outcome.json")["data"]["captures"]["edit"]["data"])
    check(before.keys()==after.keys() and prior["parent"]==plan["parent"],"different drafts")
    names=["index","rendered_prompt","raw_answer","generated_ids","stop"]
    return dict(observations=len(after),same_parent=True,
                different_job_stream=plan["jobs"]!=prior["jobs"],
                matching={name:sum(before[k][i]==after[k][i] for k in before)
                          for i,name in enumerate(names)},
                matching_answer_ids_stop=sum(before[k][2:]==after[k][2:] for k in before),
                automatic_promotion=False,new_credit_issued=False)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("earlier_zip",type=Path)
    print(json.dumps(compare(parser.parse_args().earlier_zip),indent=2))
