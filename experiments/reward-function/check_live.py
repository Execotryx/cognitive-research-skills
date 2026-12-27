"""Negative controls on copies of this kit's public edit trace. No ledger is involved."""
import argparse
import json
from pathlib import Path
import tempfile
import shutil
import replay_trial as trial
import assignment as jobs
import sandbox_runner as sb
import reviewer as R
from receipts import read
from pinned import parse,check,lines


def run(weights):
    live=trial.ROOT/"evidence/live"
    expected=trial.replay(live,weights)
    _,_,_,_,plan,secret=trial.approved(live)
    traces=R.trace_files(live/"traces",plan)
    result=read(live/"outcome.json")["data"]
    raw=traces["edit"]
    rows=[parse(s) for s in raw.splitlines()]
    stream,work,index=jobs.work(None,secret,"edit")
    check(jobs.rawhash(stream)==trial.JOBS,"wrong order")
    blocked={}
    def reject(name,fn,*args):
        try:
            fn(*args)
        except ValueError as exc:
            blocked[name]=str(exc)
        else:
            raise RuntimeError("control accepted "+name)
    with tempfile.TemporaryDirectory() as tmp:
        store=Path(tmp)
        (store/"engine").mkdir()
        gguf=store/"engine/q35.gguf"
        gguf.write_bytes(b"wrong vocabulary")
        reject("wrong_vocabulary",R.rescore,store,plan,secret,None,result,traces,trial.EVALUATOR)
        shutil.copyfile(weights,gguf)
        check(jobs.sha(gguf)==sb.MODEL,"wrong weights")
        decode=jobs.vocabulary(store)
        def validate(blob):
            return jobs.validate(blob,work,index,sb.REAL,decode)
        _,stops=validate(raw)
        check(stops==expected["stops"],"wrong stops")
        def encode(entries):
            return lines(entries).encode()
        reject("truncated",validate,raw[:-1])
        reject("omitted_row",validate,encode(rows[:-1]))
        reject("reversed",validate,encode(rows[::-1]))
        reject("duplicate",validate,encode([rows[1]]+rows[1:]))
        for field,value in dict(raw=rows[0]["raw"]+" ",generated_ids=[-1],block=1,slot=1,
                                prefix_tokens=5,prompt_tokens=8192,seed=True,calculator_result=[]).items():
            reject("changed_"+field,validate,encode([dict(rows[0],**{field:value})]+rows[1:]))
        changed_stop="limit" if rows[0]["stop"]=="eog" else "eog"
        reject("wrong_stop",validate,encode([dict(rows[0],stop=changed_stop)]+rows[1:]))
        capped=[i for i,row in enumerate(rows) if row["stop"]=="limit"]
        if capped:
            i=capped[0]
            reject("omitted_capped_row",validate,encode(rows[:i]+rows[i+1:]))
        # A token-consistent answer from another row demonstrates the format-check limit.
        donor=next(row for row in rows[1:] if row["raw"]!=rows[0]["raw"] and row["stop"]==rows[0]["stop"])
        alternative=dict(rows[0],raw=donor["raw"],generated_ids=donor["generated_ids"])
        # Keep the byte representation of all other 239 returns intact.
        first,rest=raw.split(b"\n",1)
        check(encode([rows[0]])==first+b"\n","serialization of first row differs")
        substituted=encode([alternative])+rest
        check(validate(substituted)[1]==stops,"substitution should preserve stops")
        reject("consistent_post_capture_substitution",R.rescore,store,plan,secret,None,result,
               dict(edit=substituted),trial.EVALUATOR)
        check(blocked["consistent_post_capture_substitution"]=="capture or prompt bytes changed",
              "expected a byte commitment failure")
    return dict(control_reproduced=expected["same_score"],capped_rows_included=len(capped),
                token_consistent_substitute_passes_format=True,substituted_rows=1,rejected=blocked,
                new_credit_issued=False,automatic_promotion=False)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights",type=Path,required=True)
    print(json.dumps(run(parser.parse_args().weights),indent=2))
