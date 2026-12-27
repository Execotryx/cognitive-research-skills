"""Generate private plans, bind rendered jobs, validate direct traces and compute scores."""
from collections import Counter
import hashlib
import math
from pathlib import Path
import sys
import os
import stat
from pinned import (HOME, BANK, V2, VIEWS, HISTORICAL, ORIGINAL, parse, dump, lines,
                    sha, check, bench, saved, verify_parent)
import develop
import release_gate as gate
import sandbox_runner as sb
from order_probes import draw, observations

SIZES = {"skill": 2616, "repair": 5392, "edit": 240}
FIXTURES = {"fixture:" + v for v in ("incumbent","correct","weak","copy","failure","interrupt")}
CORE = ("fresh.py","assignment.py", "evaluator.py", "reviewer.py", "receipts.py", "sandbox_runner.py",
        "prepare_cpu.py", "live-stream.cpp", "fixture_worker.py", "release_gate.py", "develop.py",
        "feedback.py", "performance.py", "capture.py", "pinned.py", "order_probes.py",
        "archive_test.py", "writeout.py", "evidence/spent.json", "evidence/plan.json",
        "source/public_result.py", "source/field-audit.zip")


def rawhash(buf):
    return hashlib.sha256(buf).hexdigest()


def stable(obj):
    import json
    return json.dumps(obj, sort_keys=True, ensure_ascii=True, separators=(",",":"), allow_nan=False).encode()


def identity(obj):
    return rawhash(stable(obj))


def code_id():
    return identity({name:sha(HOME/name) for name in CORE})


def file_bytes(path, cap=65536, *, dir_fd=None):
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=dir_fd)
    with os.fdopen(fd, "rb") as f:
        check(stat.S_ISREG(os.fstat(fd).st_mode), "regular files only")
        data = f.read(cap + 1)
    check(0 < len(data) <= cap, "file size")
    return data


def artifacts(paths, mode, profile):
    roles = ("editor",) if mode == "edit" else gate.ARMS
    check(len(paths) == len(roles), "wrong artifact count")
    result = {}
    for role, path in zip(roles, paths, strict=True):
        text = file_bytes(path).decode("utf8")
        check(text.strip() and all(v not in text for v in ("\0", "<|", "\nCASE\n")),
              "empty guide or reserved token")
        if profile == sb.FIXTURE:
            check(text in FIXTURES and (text != "fixture:copy" or mode != "skill"), "fixture identity")
        else:
            check(not text.strip().startswith("fixture:"), "scripted artifact in live profile")
        result[role] = text
    check(len(set(result.values())) == len(result), "identical artifacts")
    return result


def pins(texts):
    return {k:rawhash(v.encode()) for k,v in texts.items()}


def build(seed, excluded, mode, arm):
    check(mode in SIZES and ((mode == "edit" and arm in ("guided","plain")) or
                             (mode != "edit" and arm is None)), "invalid mode and archive arm")
    if mode == "edit":
        return None, []
    groups = draw(seed, set(excluded), mode, expanded=True)
    obs = sorted(observations(groups))
    check(len(obs) == 206 and not set(obs).intersection(excluded), "overlapping observations")
    return groups, obs


def work(groups, secret, stage, drafts=None):
    """Provide id and seed to the wrapper. Only the prompt is visible to the model."""
    mode, seed, texts = (secret[k] for k in ("mode","seed","texts"))
    if mode == "edit":
        check((stage == "edit" and drafts is None) or
              (stage in ("retry","assisted") and drafts is not None), "invalid edit stage")
        token = dict(run=seed, arm=secret["arm"], operator_pin=identity(pins(texts)))
        jobs,index = develop.jobs_for(token, stage, drafts)
        guide = texts["editor"]
    else:
        check(stage in gate.ARMS and drafts is None, "release is direct only")
        jobs,index = gate.emit(groups, seed, stage)
        guide = texts[stage]
    expected = {"id","seed","card"}
    instruction = ""
    if mode != "skill":
        expected.add("draft")
        instruction = "\nReview the supplied draft. Recompute the answer using the public card."
    if stage in ("retry","assisted"):
        expected.add("calculator_result")
        instruction += " A null result supplies no computation. Check every field."
    prefix = guide + "\n" + bench.CONTRACT + instruction + "\nCASE\n"
    work_rows = []
    for row in jobs:
        check(set(row) == expected and not {"key","split","state","family","view"} & row["card"].keys(),
              "unexpected job content")
        data = {k:v for k,v in row.items() if k not in ("id","seed")}
        prompt = prefix + dump(data).replace("<",r"\u003c").replace(">",r"\u003e")
        work_rows.append({"id":row["id"], "seed":row["seed"], "prompt":prompt})
    check(len(work_rows) == len(index) == SIZES[mode], "job count")
    return lines(work_rows).encode(), work_rows, index


def describe(secret, groups, obs, config):
    mode = secret["mode"]
    stages = ("edit",) if mode == "edit" else gate.ARMS
    scheduled = {stage: rawhash(work(groups, secret, stage)[0]) for stage in stages}
    parent = develop.capture(secret["arm"], saved()[0][secret["arm"]]).commit if mode == "edit" else None
    return dict(campaign=secret["campaign"], mode=mode, arm=secret["arm"],
                observations=obs, nonce=secret["nonce"], config=identity(config),
                scorer=V2, historical=HISTORICAL, parent=parent, profile=config["runtime"]["profile"],
                counts={stage:SIZES[mode] for stage in stages},
                jobs=scheduled, artifacts=pins(secret["texts"]), reservation=identity(secret),
                automatic_promotion=False)


def vocabulary(store):
    sys.path.insert(0,str(ORIGINAL))
    from verify_tokens import read_vocab
    vocab = read_vocab(store/"engine/q35.gguf")
    visible = set(range(33,127)) | set(range(161,173)) | set(range(174,256))
    lookup = {chr(i):i for i in visible}
    lookup.update({chr(256+i):b for i,b in enumerate(sorted(set(range(256))-visible))})
    def decode(ids):
        check(all(type(i) is int and 0 <= i < len(vocab) for i in ids), "token id")
        return bytes(lookup[c] for i in ids for c in vocab[i]).decode("utf8","replace")
    return decode


def validate(buf, jobs, index, profile, decode=None):
    """An observed empty answer counts. Missing evidence aborts the whole run."""
    check(type(buf) is bytes and buf.endswith(b"\n"), "truncated stream")
    records = buf[:-1].split(b"\n")
    check(len(records) == len(jobs) == len(index), "return coverage")
    expected = {"id","seed","raw","stop"}
    if profile == sb.REAL:
        check(decode is not None, "token verifier missing")
        expected |= {"block","slot","block_seconds","prefill_seconds","prompt_tokens",
                     "generated_ids","prefix_tokens"}
    else:
        check(profile == sb.FIXTURE and decode is None, "profile")
    rows = {}
    counts = Counter()
    for pos,(job,line) in enumerate(zip(jobs,records,strict=True)):
        check(0 < len(line) <= 16384, "trace line size")
        row = parse(line.decode("utf8"))
        check(type(row) is dict and set(row) == expected and row["id"] == job["id"] and
              type(row["seed"]) is int and row["seed"] == job["seed"] and type(row["raw"]) is str,
              "foreign, unordered or malformed return")
        row["raw"].encode("utf8")
        c,v = index[row["id"]]
        check(v not in rows.setdefault(c,{}), "repeated return")
        stop = row["stop"]
        if profile == sb.REAL:
            ids = row["generated_ids"]
            check(all(type(row[k]) is int for k in ("block","slot","prompt_tokens","prefix_tokens"))
                  and (row["block"],row["slot"]) == divmod(pos,sb.WIDTH)
                  and row["prefix_tokens"] == 0 and 1 <= row["prompt_tokens"] <= 8192-sb.CAP
                  and all(type(row[k]) in (int,float) and math.isfinite(row[k]) and row[k] >= 0
                          for k in ("block_seconds","prefill_seconds")), "trace layout")
            check(type(ids) is list and ((stop == "eog" and len(ids)<sb.CAP) or
                  (stop == "limit" and len(ids)==sb.CAP)) and decode(ids) == row["raw"],
                  "token or stop mismatch")
        else:
            check(stop == ("fixture" if row["raw"] else "error"), "scripted stop")
        counts[stop] += 1
        rows[c][v] = row["raw"]
    return rows, dict(counts)


def score(plan, groups, data):
    """Internal calculation. Only the reviewer can recognize a completed allocation."""
    if plan["mode"] == "edit":
        import feedback
        base,draft = develop.snapshot({"arm":plan["arm"]},data["edit"])
        check(base.commit == plan["parent"], "parent draft drift")
        analysis,_ = feedback.analyze(BANK,draft)
        delta,_ = feedback.compare(BANK,base,draft)
        return dict(unaided=analysis, change=delta, parent=base.commit,
                    edit_score=feedback.archive_reward(base,draft), snapshot=draft.commit)
    run = plan["nonce"]
    settings = {"assignment":identity(plan)}
    left,right = [gate.bind(groups,run,a,settings,data[a]) for a in gate.ARMS]
    result = gate.test_boundary(groups,run,settings,left,right)
    result["snapshot_commits"] = [left.commit,right.commit]
    return result
