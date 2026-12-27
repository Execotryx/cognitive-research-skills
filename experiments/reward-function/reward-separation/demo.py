"""One-host rehearsal of the offline handoff, with separate CLI processes and ephemeral keys."""
from pathlib import Path
import tempfile
import subprocess
import json
import sys
import time

HOME=Path(__file__).resolve().parent


def check(ok):
    if not ok:
        raise ValueError("unexpected handoff behavior")


def demonstration(d):
    def command(role,*args):
        return [sys.executable,"-I","-B",HOME/(role+".py"),d/role,*args]
    def invoke(role,*args):
        return json.loads(subprocess.check_output(command(role,*args),cwd=d,timeout=120))
    def save(name,data):
        path=d/name
        with path.open("x") as f:
            json.dump(data,f)
        return path
    def reviewer(*args):
        return invoke("reviewer",*args)
    def evaluator(*args):
        return invoke("evaluator",*args)

    key=save("reviewer.json",reviewer("init"))
    identity=save("identity.json",evaluator("init",key,"scripted"))
    setup=evaluator("preflight")
    reviewer("enroll",identity,setup["key"],"scripted")
    case="local-example"
    artifact=d/"editor.md"
    artifact.write_text("fixture:correct")
    plan=[case,"edit",artifact,"--arm","guided"]
    selection=save("selection.json",reviewer("select",*plan))
    check(reviewer("resend",case)==json.loads(selection.read_text()))
    proposal=save("proposal.json",evaluator("reserve",selection,artifact))
    grant=save("approval.json",reviewer("approve",proposal,*plan))
    start=d/"start.json"
    with subprocess.Popen(command("evaluator","run",grant,start),cwd=d,stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE) as proc:
        try:
            end=time.monotonic()+30
            while not (start.exists() and start.read_bytes().endswith(b"\n")):
                check(time.monotonic()<end and proc.poll() is None)
                time.sleep(.02)
            permit=reviewer("permit",start)
            raw,err=proc.communicate(json.dumps(permit).encode()+b"\n",timeout=120)
            if proc.returncode:
                raise ValueError(err.decode())
        finally:
            if proc.poll() is None:
                proc.kill()
    commitment=save("commitment.json",json.loads(raw))
    ack=save("ack.json",reviewer("commit",commitment))
    result=save("outcome.json",evaluator("reveal",ack,"--evidence",d/"delivery"))
    report=reviewer("verify",result,"--evidence",d/"delivery")
    check(report["independently_rescored"])
    check(report==reviewer("report",case) and report["graded_edit"] is None
          and report["status"]=="completed" and not report["automatic_promotion"]
          and not report["eligible_for_human_review"])
    after=evaluator("reviews",case)
    check(after["matched"]["n"]==240 and after["assisted"]["calls"]==240)
    check(evaluator("audit",case)["reproduced"] and report==reviewer("report",case))
    history=[e["status"] for e in reviewer("history")]
    check(history==["selected","approved","launched","committed","verified"])
    return dict(steps=history,profile=report["profile"],direct=report["counts"]["edit"],
                assisted=after["assisted"]["calls"],retry=after["matched"]["n"],
                replay=True,independently_rescored=True,sandbox=setup["sandbox"],graded_edit=None,
                automatic_promotion=False,eligible_for_human_review=False)


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as d:
        print(json.dumps(demonstration(Path(d)),sort_keys=True))
