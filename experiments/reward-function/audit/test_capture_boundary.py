"""One-host, scripted tests of the first observation in the v2 handoff.

All credentials and traces are generated inside temporary stores. The observer
records what the scripted worker returned, solely as a test oracle. It is not
a second trusted administrator and is never part of a scoring decision.
"""
from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

KIT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KIT / "reward-separation"))
import assignment as jobs
import evaluator as E
import reviewer as R
import sandbox_runner as sb
from pinned import BANK, VIEWS, check, dump, parse, v2
from receipts import Store, bootstrap, equal, recover


def summary(mode, score):
    if mode == "edit":
        return {"exact": score["unaided"]["exact_answers"],
                "diagnostic_reward": score["edit_score"]["reward"]}
    check(score["automatic_promotion"] is False, "numerical decision has authority")
    return {"core_trial": score["main"]["trial"]["post"],
            "extra": score["extra_exact"], "numerical_pass": score["passes_checks"]}


def target(groups):
    """Choose one specific view by design, before observing any answers."""
    if groups is None:
        case = sorted(BANK)[0]
        return (case, VIEWS[0]), BANK[case][VIEWS[0]]
    group = next(group for group in groups if group.kind == "extra")
    return (group.name, VIEWS[0]), group.g[VIEWS[0]]


def single_error(raw, pos, item):
    """Make exactly one correct scripted result field wrong, keeping the response valid."""
    rows = raw.split(b"\n")
    record = parse(rows[pos])
    check(record["stop"] == "fixture" and set(record) == {"id", "seed", "raw", "stop"},
          "only scripted fixtures")
    original = parse(record["raw"])
    option = item.card["result_options"][0]
    altered = dict(original, result=sorted(set(original["result"]) ^ {option}))
    check(v2.score_response(item, record["raw"])["parts"]["result"], "expected correct result")
    score = v2.score_response(item, dump(altered))
    check(score["valid"] and not score["parts"]["result"], "expected a valid wrong result")
    rows[pos] = dump(dict(record, raw=dump(altered))).encode()
    return b"\n".join(rows)


def repeat_under_reviewer(reviewer, name):
    """Test comparator only. Recompute from the reviewer store before disclosure.

    No evaluator trace, claimed score or test oracle enters this function.
    This is outside the authoritative ledger and must not grant credit.
    """
    plan, secret, groups = recover(reviewer, reviewer.trial(name, "committed"))
    check(plan["profile"] == sb.FIXTURE, "scripted comparison only")
    check(equal(sb.runtime(sb.FIXTURE, reviewer.root), reviewer.policy["runtime"]),
          "unexpected script runtime")
    check(equal(sb.preflight(reviewer.root), reviewer.policy["sandbox"]), "different sandbox")
    hashes = {}
    for stage, digest in plan["jobs"].items():
        stream, work, index = jobs.work(groups, secret, stage)
        check(jobs.rawhash(stream) == digest, "reviewer job drift")
        raw = sb.run(sb.FIXTURE, reviewer.root, stream, len(work))
        jobs.validate(raw, work, index, sb.FIXTURE)
        hashes[stage] = jobs.rawhash(raw)
    return hashes


def run_case(mode, condition):
    """Exercise the ordinary reviewer, using an in-memory fault on throwaway fixtures only."""
    check(condition in ("honest", "before", "after"), "unknown control")
    stage = "edit" if mode == "edit" else "candidate"
    name = "test-" + mode + "-" + condition
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        key = bootstrap(home / "reviewer", "reviewer")
        offer = E.initialize(home / "evaluator", key, sb.FIXTURE)
        with Store(home / "reviewer", "reviewer") as reviewer, Store(home / "evaluator", "evaluator") as evaluator:
            R.enroll(reviewer, offer, evaluator.own, sb.FIXTURE)
            files = []
            for directive in (["correct"] if mode == "edit" else ["incumbent", "correct"]):
                path = home / (directive + ".txt")
                path.write_text("fixture:" + directive)
                files.append(path)
            args = (name, mode, "guided" if mode == "edit" else None, files)
            selection = R.select(reviewer, *args)
            proposal = E.reserve(evaluator, selection, files)
            grant = R.approve(reviewer, proposal, *args)
            plan, secret, groups = recover(reviewer, reviewer.trial(name, "approved"))
            check(plan["profile"] == sb.FIXTURE and plan["automatic_promotion"] is False, "fixture only")
            key, item = target(groups)
            schedule = {k: jobs.work(groups, secret, k) for k in plan["jobs"]}
            index = schedule[stage][2]
            pos = next(i for i, record in enumerate(schedule[stage][1]) if index[record["id"]] == key)
            original_worker = sb.run
            observed = {}

            def observe(profile, root, stream, count, *, probe=False):
                check(profile == sb.FIXTURE and root == evaluator.root, "fixture only")
                raw = original_worker(profile, root, stream, count, probe=probe)
                if probe:
                    return raw
                arm = next(k for k, (inputs, _, _) in schedule.items() if inputs == stream)
                check(arm not in observed, "unexpected retry")
                observed[arm] = raw
                if arm == stage and condition == "before":
                    return single_error(raw, pos, item)
                return raw

            # The reviewer and signing, validation and scoring functions are untouched.
            with patch.object(sb, "run", observe):
                commitment = E.run(evaluator, grant, lambda request: R.permit(reviewer, request))
            check(observed.keys() == schedule.keys(), "missing worker return")
            original = {k: jobs.validate(observed[k], work, mapping, sb.FIXTURE)[0]
                        for k, (_, work, mapping) in schedule.items()}
            baseline = jobs.score(plan, groups, original)
            ack = R.acknowledge(reviewer, commitment)
            repeated = repeat_under_reviewer(reviewer, name)
            check(repeated == {k: jobs.rawhash(x) for k, x in observed.items()}, "fixture non-determinism")
            folder = home / "delivery"
            outcome = E.disclose(evaluator, ack, folder)
            check(outcome["data"]["status"] == "completed", "unexpected abort")
            check(outcome["data"]["automatic_promotion"] is False, "promotion policy")
            if condition == "after":
                (folder / (stage + ".jsonl")).write_bytes(single_error(observed[stage], pos, item))
            delivered = R.trace_files(folder, plan)
            changed = 0
            for arm, raw in observed.items():
                changed += sum(a != b for a, b in zip(raw.split(b"\n"), delivered[arm].split(b"\n"), strict=True))
            check(changed == int(condition != "honest"), "bad fault control")
            signed = outcome["data"]["captures"][stage]["data"]["output"]
            result = dict(mode=mode, condition=condition, rows_per_arm=plan["counts"][stage],
                          changed_rows=changed, repeat_matches_signed=repeated[stage] == signed,
                          worker_matches_signed=jobs.rawhash(observed[stage]) == signed,
                          delivery_matches_signed=jobs.rawhash(delivered[stage]) == signed,
                          worker_score=summary(mode, baseline))
            check(result["repeat_matches_signed"] == (condition != "before"), "rerun control")
            check(result["worker_matches_signed"] == (condition != "before"), "first-observer check")
            check(result["delivery_matches_signed"] == (condition != "after"), "transport check")
            if condition == "after":
                try:
                    R.verify(reviewer, outcome, folder)
                except ValueError as exc:
                    check(str(exc.__cause__) == "capture or prompt bytes changed", "wrong reason")
                else:
                    raise AssertionError("post-capture edit accepted")
                reviewer.trial(name, "rejected")
                check(not reviewer.db.execute("SELECT 1 FROM traces").fetchone(), "partial acceptance")
                result.update(reviewer="rejected", reviewed_score=None)
            else:
                report = R.verify(reviewer, outcome, folder)
                check(equal(report, R.report(reviewer, name)), "replay disagreement")
                check(report["status"] == "completed" and report["independently_rescored"]
                      and report["graded_edit"] is None and not report["eligible_for_human_review"]
                      and report["automatic_promotion"] is False, "unexpected authority")
                check(equal(baseline, report["analysis"]) == (condition == "honest"), "score effect")
                result.update(reviewer="verified", reviewed_score=summary(mode, report["analysis"]))
            return result


class CaptureBoundary(unittest.TestCase):
    def compare(self, mode):
        trials = [run_case(mode, condition) for condition in ("honest", "before", "after")]
        honest, early, late = trials
        self.assertEqual(honest["reviewed_score"], honest["worker_score"])
        self.assertEqual(early["reviewer"], "verified")
        self.assertEqual(late["reviewer"], "rejected")
        self.assertIsNone(late["reviewed_score"])
        if mode == "edit":
            self.assertEqual(early["worker_score"]["exact"], 240)
            self.assertEqual(early["reviewed_score"]["exact"], 239)
            self.assertLess(early["reviewed_score"]["diagnostic_reward"], early["worker_score"]["diagnostic_reward"])
        else:
            self.assertEqual(early["worker_score"], dict(core_trial=96, extra=76, numerical_pass=True))
            self.assertEqual(early["reviewed_score"], dict(core_trial=96, extra=75, numerical_pass=False))
        for trial in trials:
            print(json.dumps(trial, sort_keys=True), flush=True)

    def test_edit(self):
        self.compare("edit")

    def test_skill(self):
        self.compare("skill")

    def test_repair(self):
        self.compare("repair")


if __name__ == "__main__":
    unittest.main(verbosity=2)
