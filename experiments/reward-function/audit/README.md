# Can the reviewer tell what the worker actually returned?

**The evaluator still controls the first signed observation.** In all three scripted modes the reviewer accepted a one-field error introduced before capture and rejected the same kind of change after disclosure. Independent rescoring calculated the correct score for the signed bytes. It had no earlier record of the worker’s answer to compare with them.

This audit targets [the v2 baseline](https://github.com/Execotryx/cognitive-research-skills/commit/936d6cfa137b1f7306f71c282dd2cb0d146ce9c0). It adds test-only diagnostics. Production decisions, grader rules and signed evidence are unchanged. **Automatic promotion remains disabled.**

The [source review](source-review.md) connects these tests to published work on independent execution, selective disclosure and audit logs. It adds a timing analysis of the public trace and a [register of 29 sources](sources.csv).

## Where the first observation occurs

| Step | Evidence in the source | Consequence |
|---|---|---|
| Reviewer selects and permits | [reviewer.py](../reward-separation/reviewer.py) lines 90–153 and [receipts.py](../reward-separation/receipts.py) `reconstruct` | The signed selection identifies a private schedule. The permit authorizes one launch request. The evaluator learns the draw from the selection before launch. |
| Worker generates | [live-stream.cpp](../reward-separation/live-stream.cpp) lines 225–238 and [sandbox_runner.py](../reward-separation/sandbox_runner.py) lines 95–149 | The CPU worker flushes batches. The evaluator collects a complete stage from the pipe. Sandbox probes check worker restrictions. The reviewer has no direct view of that pipe. |
| Evaluator captures | [evaluator.py](../reward-separation/evaluator.py) lines 93–100 and 116–142, [receipts.py](../reward-separation/receipts.py) lines 98–109 | The evaluator process both receives observations and uses the enrolled signing key. It signs after validation. Hashing files and checking the environment before and after the run leaves the in-memory handoff under that process’s control. |
| Reviewer verifies | [assignment.py](../reward-separation/assignment.py) lines 142–180 and [reviewer.py](../reward-separation/reviewer.py) lines 179–249 | The reviewer matches the signed byte and prompt digests, checks IDs, order, stops and live token spelling, then computes the grade. Decoding the supplied token IDs cannot establish which process selected them. |
| Reward is attributed | [capture.py](../reward-separation/capture.py) lines 45–51 and [reviewer.py](../reward-separation/reviewer.py) lines 240–249 | The unaided label depends on trusted ingestion. Scripted runs receive no credit. For a live completed run the current policy can issue an edit grade or permit human review on a passing release without a separate execution witness. |

## Challenge and counterchecks

Research-investigator guided three checks using strong inference, external verification and self-refinement. The claim under test was that reviewer-controlled selection and independent scoring establish the original worker response even when the evaluator’s administrator is untrusted.

### 1. Change only when the error enters

If origin were independently checked, both early and late errors would fail. If only signed consistency were checked, an early error would be accepted, a late one rejected, and an honest control would pass.

[The scripted test](test_capture_boundary.py) used nine disposable campaigns across three modes. Each invoked the real isolated scripted worker. The test recorded its initial return in memory as a reference. It introduced one valid but wrong `result` in the designated view before the evaluator’s first validation, after disclosure in a delivery copy, or nowhere. Reviewer code, keys, signatures, assignments and scoring rules were left alone. All temporary credentials and panels were discarded. Campaigns used fresh draws. Within each campaign the reference and the delivered result used the same assigned work. The test assumes control over the evaluator’s in-memory handoff. It demonstrates the consequence of that privilege, without establishing how anyone could acquire it.

| Mode | Worker output before intervention | Verified with one early error | One late error |
|---|---|---|---|
| Edit | 240/240 exact, diagnostic reward 0.142627 | 239/240 exact, 0.141933 | Rejected, no result |
| Skill | 96/96 trial, 76/76 extra, pass | 96/96 trial, 75/76 extra, fail | Rejected, no result |
| Repair | 96/96 trial, 76/76 extra, pass | 96/96 trial, 75/76 extra, fail | Rejected, no result |

All three honest controls agreed with their observed worker output. “Verified” describes the evidence chain. A verified score can be a numerical failure. The intentional errors reduced scores. These tests did not produce an unauthorized live pass, and make no claim of misconduct in the historical data.

### 2. Compare a separate execution with the signed result

The initial controls established a detection gap. The follow-up added a diagnostic that rebuilt the work from the reviewer’s committed ledger and ran the deterministic worker again before disclosure. It used the reviewer’s store, its own worker process and the same approved runtime, with the injected fault removed. No evaluator answers or scores entered the repeat. Its hashes matched the initial reference for every stage. Against signed output it flagged all three early discrepancies and agreed with the six unmodified captures. The existing transport checks rejected the three late changes. This second computation is a test of a proposed mitigation. It has no decision authority.

For the released public edit, a separate read-only replay verified 240 recorded answers, including four capped responses. A freshly built CPU runner regenerated only the first three public requests, retaining their batch membership and slots. All three responses and all 244 generated token IDs matched. Only timing fields were excluded. This fixed batch measures repeatability on one host. It cannot establish coverage of the other 237 requests or independence of the administrators.

### 3. Check what identical outputs can establish

The [public-data check](check_public_run.py) paired the earlier pilot’s retry and calculator-visible conditions by arm, case, view, draft, seed and batch position. The supplied computation differed. In 56 of 96 pairs, including 28 of 48 in each arm, answer bytes, generated token IDs and stop reason all matched. The pair count spans six underlying problems. These observations show that different input exposure can yield identical output. They cannot establish whether the model used the calculation. Matching a repeat therefore cannot certify the first run’s assistance history.

## Decision for this project

Keep selection, receipt checking, rescoring and the separate retry channel. Use the existing report as evidence of consistency under a trusted evaluator. When the evaluator administrator is outside the trust boundary, the lowest-complexity option is to designate a separately administered full execution as the official run. Bind it to the same frozen policy and schedule, record authorization externally and commit before disclosure. Treat disagreements, missing runs and aborts as reasons to withhold a decision. A spot check cannot protect a gate that can change on one row.

If the original host must provide the official evidence, the next engineering experiment should put input rendering, inference, first capture and signing within one independently verified execution environment. Bind an internal signing key and approved measurements to a fresh reviewer challenge before releasing the selection. Test whether changed inputs, a second launch, late output and an unapproved runtime are refused. Keep an independent durable record of authorizations and terminal status. Merely moving a key into a signing service that accepts arbitrary host-provided digests leaves the original observation unverified. No hardware attestation, external witness or independently administered host was tested here.

Two design references help delimit the claim. [RFC 9334 §10.2](https://www.rfc-editor.org/rfc/rfc9334.html#section-10.2) explains what a nonce says about signing time. [SLSA v1.2 build requirements](https://slsa.dev/spec/v1.2/build-requirements) separate the trusted producer of provenance from the party whose work it describes. SLSA is an analogy from software builds. No conformance is claimed.

## Reproduce

Run from `experiments/reward-function/` on the Linux environment described in the [operating guide](../reward-separation/README.md). The first test deliberately characterizes the current gap. If a future policy rejects early faults, update that expectation after verifying the stronger behavior. The final commands use the [three pinned local assets](../README.md) and require no hosted API.

```bash
sha256sum --quiet -c SHA256SUMS
python3 -I -B audit/test_capture_boundary.py
python3 -I -B audit/check_public_run.py
python3 -I -B audit/check_public_run.py --assets "$ASSETS"
python3 -B reward-separation/verify.py --parents --weights "$ASSETS/q35.gguf"
```

[Trial summaries](scripted.jsonl) report the three controls per mode. [Public replay and fresh batch](public.json) record the historical and CPU checks. The archived suite passed 48 unit tests in addition to the three new tests. The baseline manifest continues to cover the original 120-file delivery, with 119 entries plus the manifest itself. Git records the additional audit files.
