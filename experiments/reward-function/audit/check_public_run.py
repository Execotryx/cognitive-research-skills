"""Read-only public evidence checks. Optional fresh three-request CPU diagnostic."""
import argparse
from collections import Counter
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile

KIT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KIT))
import replay_trial as trial
import assignment as jobs
import live_trial as pilot
import live_results as pilot_results
import sandbox_runner as sb
from pinned import check, parse, lines
from receipts import bootstrap, identity


def matched_exposures():
    """Pair the historical pilot by model arm, case, view, draft, seed and batch position."""
    with contextlib.redirect_stdout(io.StringIO()):
        pilot.run("check")
    pilot_results.token_checks()
    seed = parse((pilot.EV / "plan.json").read_bytes())["seed"]
    bank, _ = pilot.cohort(seed)
    arms = {}
    total = Counter()
    for arm in pilot.ARMS:
        work, index = pilot.rows(bank, seed, arm, "raw")
        raw = pilot.rawmap(work, index, pilot.EV / (arm + ".raw.trace.jsonl"))
        retry, order = pilot.rows(bank, seed, arm, "retry", raw)
        assisted, other = pilot.rows(bank, seed, arm, "assist", raw)
        check(index == order == other, "different order")
        left = pilot_results.read_trace(arm + ".retry")
        right = pilot_results.read_trace(arm + ".assist")
        counts = Counter()
        for (case, view), a, b, x, y in zip(index, retry, assisted, left, right, strict=True):
            check(all(x[k] == y[k] for k in ("seed", "block", "slot")), "different assignment")
            p, q = (parse(job["prompt"].splitlines()[-1]) for job in (a, b))
            check(p["draft"] == q["draft"] == raw[case][view] and p["calculator_result"] is None
                  and type(q["calculator_result"]) is list and a["prompt"] != b["prompt"],
                  "expected different exposure")
            same = all(x[k] == y[k] for k in ("raw", "generated_ids", "stop"))
            counts.update(pairs=1, same_answer_tokens_stop=int(same))
        total.update(counts)
        arms[arm] = dict(counts)
    check(total["pairs"] == 96 and total["same_answer_tokens_stop"] == 56, "pilot result drift")
    return dict(arms=arms, total=dict(total), underlying_problems=len(bank))


def repeat_first_batch(assets):
    """Check repeatability of a fixed, disclosed batch. Never open a live ledger."""
    from prepare_cpu import install
    folder = KIT / "evidence/live"
    live = trial.replay(folder, assets / "q35.gguf")
    _, _, _, _, plan, secret = trial.approved(folder)
    _, work, index = jobs.work(None, secret, "edit")
    check(plan["profile"] == sb.REAL and sb.WIDTH == 3, "unexpected profile")
    work = work[:sb.WIDTH]
    batch = {job["id"]: index[job["id"]] for job in work}
    prior = [parse(line) for line in (folder / "traces/edit.jsonl").read_bytes().splitlines()[:sb.WIDTH]]
    check(len(prior) == len(work) and all(t["block"] == 0 for t in prior), "incomplete first batch")
    with tempfile.TemporaryDirectory() as tmp:
        store = Path(tmp) / "probe"
        bootstrap(store, "reviewer")
        install(store / "engine", assets)
        check(identity(sb.runtime(sb.REAL, store)) == trial.RUNTIME, "different runtime")
        check(all(sb.preflight(store).values()), "isolation check failed")
        raw = sb.run(sb.REAL, store, lines(work).encode(), len(work))
        jobs.validate(raw, work, batch, sb.REAL, jobs.vocabulary(store))
        current = [parse(line) for line in raw.splitlines()]
    ignored = {"block_seconds", "prefill_seconds"}
    def visible(row):
        return {k: v for k, v in row.items() if k not in ignored}
    matched = sum(visible(a) == visible(b) for a, b in zip(prior, current, strict=True))
    return dict(verified_archive_responses=live["responses"], fresh_responses=len(current),
                fresh_generated_tokens=sum(len(t["generated_ids"]) for t in current),
                same_except_timing=matched, batch=0, issued_credit=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=Path, help="Optional directory of all three pinned CPU assets")
    options = parser.parse_args()
    evidence = {"historical_exposure": matched_exposures(), "automatic_promotion": False}
    if options.assets:
        evidence["public_edit"] = repeat_first_batch(options.assets.resolve())
    print(json.dumps(evidence, indent=2, sort_keys=True))
