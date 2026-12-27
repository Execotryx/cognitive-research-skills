"""Scripted control only. Runs inside an empty mount namespace with public rules."""
import sys
import json


def probe():
    import socket
    import os
    import errno
    private = json.loads(sys.stdin.buffer.read())
    def denied(fn):
        try:
            fn()
        except OSError as exc:
            return exc.errno in {errno.EPERM, errno.EACCES, errno.EROFS}
        return False

    print(json.dumps(dict(no_sockets=denied(lambda: socket.socket()),
                          no_host=all(not os.path.exists(p) for p in ("/proc","/home","/tmp","/etc")),
                          key_hidden=not os.path.exists(private),
                          no_writes=denied(lambda: open("/write-probe", "xb")),
                          sealed_input=denied(lambda: os.write(0, b"tamper")))))


def execute():
    import runpy
    solvers = runpy.run_path("/rules.py")["SOLVERS"]
    for i, line in enumerate(sys.stdin.buffer):
        row = json.loads(line)
        assert set(row) == {"prompt", "id", "seed"}
        prompt = row["prompt"]
        directive = prompt.splitlines()[0]
        body = json.loads(prompt.split("\nCASE\n", 1)[1])
        card = body["card"]
        data = card["data"]
        family = next(v for k,v in (("00","time"),("error","probe"),("ram_limit","notes"),
                      ("records_type_run_version_workload_state_seconds","audit"),
                      ("successes_and_total","mix"),("ABC","drop")) if k in data)
        ans = solvers[family](data, False)
        if directive == "fixture:incumbent" and (family == "drop" or
                ("draft" in body and family == "audit" and len(data[next(iter(data))]) > 4)):
            ans["decision"] = "failed"
        if directive == "fixture:weak":
            ans["result"] = sorted(set(ans["result"]) ^ {card["result_options"][0]})
        raw = json.dumps(ans, separators=(",",":"))
        if directive == "fixture:copy":
            raw = body["draft"]
        if directive == "fixture:failure" and i == 0:
            raw = ""
        if directive == "fixture:interrupt" and i == 2:
            sys.exit(7)
        print(json.dumps(dict(id=row["id"], seed=row["seed"], raw=raw,
                              stop="fixture" if raw else "error"), separators=(",",":")))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        probe()
    else:
        execute()
