"""One-machine CLI exercise. A relay transfers messages across four separate mount namespaces."""
import json
import secrets
from pathlib import Path
import subprocess as sp
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def demo(mode="edit", candidate="correct"):
    if mode not in ("edit", "skill", "repair") or candidate not in ("correct", "weak"):
        raise ValueError("scripted controls only")
    with tempfile.TemporaryDirectory() as d:
        return exercise(Path(d), mode, candidate)


def exercise(root, mode, candidate):
    roles = ("reviewer", "authority", "witness", "guest")
    for role in roles:
        (root / role).mkdir(mode=0o700)

    def cli(role, *args):
        wrapper = ["/usr/bin/bwrap", "--unshare-user", "--unshare-pid", "--unshare-ipc",
                   "--unshare-uts", "--die-with-parent", "--new-session", "--clearenv",
                   "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "LC_ALL", "C.UTF-8",
                   "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
                   "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
                   "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]
        if not Path(sys.prefix).is_relative_to("/usr"):
            wrapper.extend(["--ro-bind", sys.prefix, sys.prefix])
        return wrapper + ["--ro-bind", str(HERE), "/harness", "--bind", str(root / role), "/local",
                          "--chdir", "/local", "--remount-ro", "/", "--", sys.executable,
                          "-I", "-B", "/harness/benchct_cli.py", *args]

    def call(role, *args):
        return json.loads(sp.check_output(cli(role, *args), cwd="/", timeout=300))

    def transfer(role, name, data):
        with (root / role / name).open("x") as f:
            json.dump(data, f)
        return name

    def witness(head, name):
        return call("witness", "witness", "state", transfer("witness", name, head))

    def reviewer(action, *args):
        return call("reviewer", action, "state", "example", *args)

    keys = {r: call(r, "init", r, "state")[r] for r in roles[:-1]}
    policy = call("reviewer", "configure", "state", keys["authority"], keys["witness"])
    for role in roles[1:]:
        transfer(role, "policy", policy)
        if role != "guest":
            call(role, "enroll", role, "state", "policy", keys["reviewer"])
    (root / "reviewer/candidate").write_text("fixture:" + candidate)
    (root / "reviewer/incumbent").write_text("fixture:incumbent")
    artifacts = ["candidate", "--arm", "guided"] if mode == "edit" else ["incumbent", "candidate"]
    ticket = reviewer("issue", mode, *artifacts)
    head = call("authority", "register", "state", transfer("authority", "ticket", ticket))
    before = witness(head, "inputs")
    cmd = cli("guest", "guest", "policy", keys["reviewer"], transfer("guest", "ticket", ticket))
    with sp.Popen(cmd, stdin=sp.PIPE, stdout=sp.PIPE, cwd="/") as guest:
        try:
            offer = json.loads(guest.stdout.readline())
            dispatch = reviewer("release", transfer("reviewer", "offer", offer),
                                transfer("reviewer", "before", before))
            guest.stdin.write(json.dumps(dispatch).encode() + b"\n")
            guest.stdin.flush()
            notice = json.loads(guest.stdout.readline())
            if set(notice["data"]) != {"digest", "grant"}:
                raise RuntimeError("unexpected pre-disclosure data")
            head = call("authority", "append", "state", transfer("authority", "dispatch", dispatch),
                        transfer("authority", "notice", notice))
            after = witness(head, "result")
            guest.stdin.write(json.dumps(after).encode() + b"\n")
            guest.stdin.flush()
            delivery = json.loads(guest.stdout.readline())
            if guest.wait(timeout=30):
                raise RuntimeError("guest failed")
        finally:
            if guest.poll() is None:
                guest.kill()
    report = reviewer("verify", transfer("reviewer", "delivery", delivery))
    if reviewer("report") != report or report["graded_edit"] is not None or any(
            report[k] for k in ("automatic_promotion", "eligible_for_human_review")):
        raise RuntimeError("scripted decision gained authority or replay drifted")
    proof = reviewer("export")
    nonce = secrets.token_hex(32)
    latest = call("witness", "latest", "state", nonce)
    audit = call("authority", "audit", "policy", keys["reviewer"],
                 transfer("authority", "proof", proof), transfer("authority", "latest", latest), nonce,
                 "--ticket", "ticket")
    full = call("authority", "audit-all", "policy", keys["reviewer"], "latest", nonce, "proof")
    if full["checked_results"] != 1 or audit["result"] != report["result"] or audit["automatic_promotion"]:
        raise RuntimeError("independent public verification failed")
    return dict(mode=mode, candidate=candidate, counts=report["counts"], metric=audit["metric"],
                attestation=audit["attestation"], witnessed_leaves=len(after["leaves"]),
                results_verified=full["checked_results"],
                independently_rescored=report["independently_rescored"], public_proof_checked=True,
                automatic_promotion=False, eligible_for_human_review=False)


if __name__ == "__main__":
    print(json.dumps(demo(*sys.argv[1:]), sort_keys=True))
