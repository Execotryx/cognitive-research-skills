# Who observed the first answer?

**Source review and evidence log · 27 December 2026**  
[Audited commit 5eeb636](https://github.com/Execotryx/cognitive-research-skills/commit/5eeb6365d6aa17c5888f1768a220df516ef80970) · [Original investigation](README.md) · [Source register](sources.csv) · [Reproduction](#reproduction)

**For a decision, give an independently administered runner the first and only authorized execution of the private panel.** Keep the submitter’s environment for development. The reviewer should still select cases and rescore every response. Register the authorization outside the runner before releasing the cases. A missing result must remain visible and consume the draw. Keep automatic promotion disabled.

This answers a narrower, testable question. Did the designated runner produce this response from the authorized inputs, under a policy that withheld assistance until capture? A later reviewer cannot establish the history of the old run from its transcript alone. If the original host must produce the official evidence and its administrator is untrusted, the alternative is to protect and independently verify the entire execution path on that host. Neither new arrangement has been tested here.

## What the evidence distinguishes

The alternatives make different predictions. If rescoring establishes origin, the reviewer should refuse both early and late substitutions. If it establishes consistency with signed evidence, the reviewer should accept a well-formed error already present at capture and refuse a later change. If identical output establishes identical exposure, two different exposure conditions should never produce the same recorded answer, token IDs and stop.

| Evidence and check | Result | What follows |
|---|---|---|
| [Scripted test](test_capture_boundary.py) and [nine summaries](scripted.jsonl), rerun for this review | All three honest controls agreed. All three early changes were accepted. All three post-disclosure changes were rejected. | Consistency explains the observed pattern. The test deliberately controlled the in-memory handoff and changed one valid field. It demonstrates the consequence of that privilege. |
| Same campaigns, scores before and after the early change | Edit exact answers fell from 240 to 239. Diagnostic reward fell from 0.142627 to 0.141933. Skill and repair each kept 96/96 core groups but fell from 76/76 to 75/76 extra groups. Both numerical gates flipped from pass to fail. | One changed response matters. These are downward changes in scripted data. No unauthorized live pass, reward or promotion was demonstrated. |
| Reviewer-side scripted computation in the [same test](test_capture_boundary.py) | A new worker using the reviewer’s committed work disagreed with the signed result in all three early cases and agreed with the other six captures. | Re-execution detects these discrepancies. Both processes shared an administrator and implementation. The repeat had no decision authority. |
| [Historical exposure pairs](public.json) reconstructed with [the pairing program](check_public_run.py) | The retry and calculator-visible inputs differed. Answers, generated token IDs and stops were identical in 56/96 pairs, 28/48 in each arm, across six problems. | One such match refutes the proposed output-only inference. These are repeated views of a small panel and cannot estimate a cheating rate. The files establish exposure. They cannot establish use. |
| [Public edit](../evidence/live/report.json), [reordered runs](../evidence/order-comparison.json), [negative controls](../evidence/live-controls.json) and [fresh-batch record](public.json), archived | The original reviewer reproduced −0.0696759259 over 240 answers. The earlier order comparison matched 240/240 aligned outputs despite zero unchanged positions. All 16 negative controls were rejected. A separate fresh run covered just the first three requests and matched all 244 generated IDs. | The archive supports reproducibility on one host. The three-request run covered a fixed disclosed batch. The separate 240-row replay checked existing records. |

The distinction is the one [Everitt et al.][S10] draw between manipulating a reward function and changing its inputs. [Uesato et al.][S11] show why decoupling approval can change learning incentives in specific corruption models. Neither result makes an operator-controlled input trustworthy. Keep the frozen rules and check how each observation reaches them.

## Two points where the design must change

### 1. The private draw leaves the reviewer before launch

[Selection and permit](../reward-separation/reviewer.py) and [reconstruction](../reward-separation/receipts.py) show that the signed selection carries the seed. An evaluator with the pinned inputs can reconstruct the work before it asks for a process-bound permit. The existing reviewer already spends the selected identities and records a single launch. This controls accepted campaigns in that ledger. A permit issued later cannot undo the earlier disclosure of the schedule.

**Consequence.** Checking an execution environment only at the current permit step is too late to keep a private schedule from its host. Keep early reservation. If the host is untrusted, send only a hiding commitment through it. Release the actual selection directly to a verified execution session after durable authorization. This matters for private release panels. The public edit uses known drafts and serves as a calibration workload.

### 2. A worker flush and an evaluator capture are different events

The [CPU worker](../reward-separation/live-stream.cpp) emits and flushes groups of three. The [runner](../reward-separation/sandbox_runner.py) collects the whole stage before returning bytes. The [evaluator](../reward-separation/evaluator.py) validates those bytes, signs a capture, computes the grade and commits the outcome. The [reviewer](../reward-separation/reviewer.py) acknowledges that commitment before export. By then the evaluator already has the plaintext answers and score. The [validator](../reward-separation/assignment.py) checks that the supplied IDs decode to the text. [Raw ingestion](../reward-separation/capture.py) relies on the caller to know the answer preceded tool exposure.

**New timing calculation.** The [evaluator history](../evidence/live/evaluator-history.json) contains one `captured-edit` event for the [240-row trace](../evidence/live/traces/edit.jsonl). Each batch duration is repeated in three rows. Counting each once gives the following measurements.

| Quantity | Result |
|---|---:|
| From `executing` to `captured-edit` on the evaluator clock | 2,363.059 s |
| Sum of the 80 worker batch durations | 2,354.509 s |
| Generation work in the 79 batches after the first flush | 2,312.794 s (38 min 33 s) |
| Median amount of later batch work after a flush | 1,152.432 s (19 min 12 s) |
| Rows already emitted with at least 30 minutes of later batch work | 57/240 |

The worker durations include prefill and decoding. The calculation sums subsequent batches only. It excludes time spent finishing the current batch, transferring bytes, validating and signing. There is no independent timestamp on each flush. These numbers measure the recorded delay before capture. They supply no evidence of interference. Both clocks are within the host’s control.

[Paccagnella et al.][S07] distinguish the event from its later protection in system audit logs. [Gandhi et al.][S08] address coverage and synchronous availability together. Applied here, earlier protected recording can shorten the period in which answers are buffered. Signing each batch with the same evaluator after the same unobserved handoff still leaves the first observation under its control.

## Which designs transfer?

### Run decisions under independent custody

[TIRA][S12] accepts an instruction file and performs execution under the organizer’s control. [ARC Prize][S13] distinguishes evaluation conditions and describes the exposure when an organizer sends tasks to an outside API. For this harness, the smallest change in trust is to deliver the frozen candidate to a separate administrator. That administrator runs the pinned local worker. Only that execution is eligible for a decision. A development run does not have to see the private draw at all.

A second run is useful if the goal is to detect disagreement. [PeerReview][S09] explains the limit of replay when a fault has no observable consequence. [in-toto][S14] requires multiple participants to perform a threshold step. Two signatures over one party’s trace give no independent computation. To preserve a blind comparison, require both designated runners to commit before either learns the other’s outputs. Do not select the better score.

[BOINC][S15] supplies a useful precaution for numerical comparisons. Qualify the actual pair of machines. A [llama.cpp issue report][S16] describes divergence with CPU flash attention when thread count changed. The reporter used a different build and model and could not reproduce it even at 260 tokens. Our worker pins four threads, enables flash attention and caps output at 192. That report motivates a control, with no evidence of divergence here. A mismatch should suspend a comparison pending diagnosis. It cannot by itself establish misconduct.

### If the original host must be used

**[BenchCT][S01] is the closest end-to-end prototype.** Its confidential virtual machine receives keys after attestation and checks inclusion of the result commitment under a witness-confirmed log root before releasing the certificate. That protects against seeing a score and then deciding whether to log it. Section 7 qualifies this claim. A run stopped before logging can lack a certificate, and timing can hint at the outcome. The harness therefore needs a record that exists before a result does.

The paper reports 7.9–32.1% runtime overhead for its CPU experiments, excluding 87 seconds of boot, attestation and publication. The authors used 32 threads, averaged three runs per side and simulated the participants with separate accounts. [Attestable Audits][S02] reports another CPU implementation, four-core Nitro Enclaves running a 4-bit Llama-3.1-8B-Instruct through llama.cpp, with 500 prompts per benchmark. Its protocol description omits replay prevention and key rotation. These prototypes establish feasibility for their configurations. Neither measures this Qwen worker, the full release arms or the administrative separation needed here.

A [freshness challenge in RFC 9334][S19] establishes a bound on signing time. It cannot date an answer supplied to the signer. An [individual IETF draft on inference][S20] distinguishes linking a result to evidence from establishing the computation. [APEX][S21] illustrates the latter property on small embedded devices. For this project the approved path would have to cover prompt construction, policy enforcement, input and weight loading, token selection, stop handling and first recording. Protecting only the key leaves the original question unanswered.

If testing Nitro, [AWS documents][S25] the lack of persistent storage and direct external networking. Its [attestation fields][S26] can carry a session key, nonce and application data. Reject [debug or console measurements][S27]. The approved application must generate and retain the key, check dynamically loaded assets, and communicate with the independent store over an authenticated channel through the parent. Verify the current worker restrictions still work inside that environment. If any of those prerequisites fail, withhold the panel.

### What survives a hostile or unavailable recorder?

| Proposed shortcut | Evidence that limits it | Operational implication |
|---|---|---|
| Accept a remote signature on whatever the evaluator submits | [OWASP][S05] asks who controls the source of each fact. [NEAR AI’s service documentation][S04] explicitly distinguishes the model-service signer from an intermediary that can transform the response. | Pin the expected role and key. Require the signer to observe the authorized computation directly. This is a protocol example, with no recommendation to move private data to a service. |
| Treat software provenance as proof of the first generation | [SLSA’s control-plane requirement][S17] is useful. Its [output-digest exception][S18] allows a build that could simply copy an input artifact. | A supplied answer could be copied too. Treat a trusted build as one input to the execution policy. |
| Infer completeness from a valid trace or log | [VET §10][S03] describes selective disclosure and freshness limits. [RFC 9943 §§9.2–9.3][S06] separates an issuer’s accuracy from its willingness to register every statement. | Maintain an independent expected-attempt list, then reconcile each entry. A complete record of submitted claims can omit a run. |
| Use an append-only log as the decision maker | [RFC 9162][S22] distinguishes inclusion from consistency. [Transparency.dev][S24] describes checkpoint witnesses. [Nimble][S23] addresses stale persistent state. | An outside witness should retain history across restores. A separate policy check must enforce who can run, how often and what happens on timeout. |
| Verify the math for one selected output | [FlashProve][S29] reports a different model and execution path. [AFTUNE][S28] samples internal computation blocks. | Neither cited result demonstrates the exact pinned local path or accounts for all official attempts. Sampling output rows has a different detection probability. |

### How much would random re-execution cover?

Suppose exactly one batch position contains a discrepancy when the runner commits. Suppose a repeat always exposes it when sampled. Draw `k` of `B` positions uniformly without replacement, after commitment and independently of the runner. The chance of including that position is exactly `k/B`. For a paired comparison, re-execute both arms at a sampled position, with original slot membership. A partial last batch counts as one position.

| Mode | Rows per arm | Positions | Minimum positions for at least 95% inclusion |
|---|---:|---:|---:|
| Edit | 240 | 80 | 76 |
| Skill | 2,616 | 872 | 829 paired |
| Repair | 5,392 | 1,798 | 1,709 paired |

One randomly chosen edit batch would give 1.25% under these assumptions. The 95% column illustrates coverage and sets no policy threshold. The archived batch was fixed in advance, so that probability does not describe the actual check. Even checking all positions cannot detect different exposures when the compared values coincide. Use sampling for diagnostics. A decision sensitive to a single response needs coverage of all responses in the authoritative run.

## Proposed pilot and rejection criteria

No part of this pilot is enabled by the review. The [current decision function](../reward-separation/reviewer.py) can issue a live edit grade or allow human review of a passing live release using the present evidence chain. Until the trust condition is met, treat a result controlled by a single untrusted administrator as diagnostic.

1. **Identify the candidate before testing.** Bind the reviewed candidate and parent, comparison mode, release policy, build, model, tokenizer, prompt template, arm ordering, permitted inputs and attempt budget to one review request. Use a stable candidate identity across campaign names. Allow one official attempt in this pilot. A replacement after an outage requires an explicit new review record linked to the failed one. Keep failed attempts in the denominator.
2. **Reserve before release.** The reviewer keeps the private draw and spent observation IDs. An independent durable record accepts a unique reservation, the intended runner identity, deadline and a randomized commitment to the schedule. With an untrusted host, first verify fresh measurements, production mode and a key generated by the approved workload. Send the draw only to that session after authorization. A retry of the message must never start new work.
3. **Observe at the source.** The authorized runner renders the exact ordered prompts, verifies model and runtime artifacts, enforces the closed input policy and records each original batch in sequence. Preserve raw bytes, generated IDs, capped or empty answers and stop reasons. Keep retry and calculator-assisted channels unavailable until first answers for all required arms are sealed. The log should expose only opaque identifiers, commitments and status. Retain the actual private trace under separate access controls.
4. **Reconcile before revealing results.** Require durable trace recovery and an independently retained completion commitment before disclosing results to the interested party. The reviewer checks receipts, input coverage and the entire score as today. For every reservation, retain one final state such as verified, rejected, aborted or expired. A missing terminal remains outstanding until explicit closure and blocks a decision. A late reply cannot revive a closed attempt. Monitor externally for overdue records even if the worker vanishes.

| Challenge before adoption | Required observation |
|---|---|
| Wrong workload, debug session, changed artifact, stale challenge, repeated launch or renamed campaign for the same attempt | Private cases stay withheld from unapproved sessions. No second accepted execution or additional credit. |
| Interrupt before the first answer, mid-batch, between arms or after commit but before disclosure | An outside observer can account for the reservation in every case. Only a previously sealed complete result may be recovered, with no new inference. |
| Change a valid answer before evaluator capture, or present the evaluator’s signature in place of the authorized recorder’s | The independent record disagrees or is missing. No decision. The unchanged nine-campaign test is a baseline to compare against. |
| Change calculator visibility without changing the answer | Input or policy evidence distinguishes the conditions even when output bytes match. If that path is unobserved, report exposure as unknown. |
| Restore an older ledger, lose the witness or present conflicting terminals | Independent retained state detects the conflict or verification remains pending. No new panel or result is accepted on that history. |
| Run the 240 public jobs on two separately administered hosts before a private trial | Preserve batch membership, slots and order. Verify each complete raw trace independently. Compare all fields except `block_seconds` and `prefill_seconds` across hosts. Report mismatches by response, stop and token. Never resolve a disagreement by taking the higher score. |

**Residual assumptions.** The reviewer must control the candidate registry and question release, the authorized runner must enforce the designated input policy, and at least one independent observer must retain current state. Common grader errors, colluding custodians, unobserved inputs upstream of capture, timing leakage and private computations outside the official protocol remain possible. A single accepted attempt is a policy property. It does not prove that no physical computation occurred elsewhere. Automatic promotion stays disabled even for a fully verified result.

## Search and evidence quality

The search started from the [full audit](README.md), [reviewer study](../reviewer-evaluation.md), [role results](../evidence/roles.json), [reviewer history](../evidence/live/reviewer-history.json) and underlying traces. I used strong inference to discriminate the origin and consistency claims, then external verification to check the logs, designs and their limitations.

I searched the public web and research literature through 27 December 2026. Search families included *attestable ML benchmark selective disclosure aborted runs*, *verifiable agent execution host independence*, *event to commitment synchronous logging*, *witness rollback state continuity*, *inference result binding freshness*, *organizer controlled evaluation* and *llama.cpp CPU determinism*. I followed primary papers, standards, maintainer materials and service documentation. I checked the limitations of designs that appeared to solve the problem, including the scope of what each signer observes.

The [29-entry source register](sources.csv) gives a locator, evidence type, observation, limitation and project use for each selected source. Related documents do not constitute independent replications. Different presentations of the same paper count once. The AWS pages describe one platform and the SLSA pages one framework. The agent prototype and hardware benchmark papers have different trust models. Abstract-only readings are labeled in the register. A draft, an issue report and a provider’s documentation carry different weight from a reproduced local result. The review targets the mechanisms relevant to the audit. It makes no claim of exhaustive coverage.

## Reproduction

All 126 local files under `experiments/reward-function/` matched the Git blobs at the audited commit. The original 119-entry checksum manifest also passed. From that directory, the following commands reproduce the local checks. The scripted test uses temporary campaigns and fresh draws. Its nine summary lines matched the archived file byte for byte. The public check without assets reproduced the historical exposure counts only. See the [operating guide](../reward-separation/README.md) for the Linux sandbox requirements. There was no new model inference, hardware attestation, paid API call or second host in this review.

```bash
sha256sum --quiet -c SHA256SUMS
python3 -I -B audit/test_capture_boundary.py
python3 -I -B audit/check_public_run.py
```

This calculation was executed against the same snapshot. The batch sizes for the hypothetical release comparison come from the [study](../reviewer-evaluation.md) and the [three-slot runner](../reward-separation/live-stream.cpp).

```python
import json
from decimal import Decimal
from pathlib import Path
from statistics import median

base = Path("evidence/live")
history = json.loads((base / "evaluator-history.json").read_text())
assert [event["status"] for event in history] == [
    "reserved", "running", "executing", "captured-edit", "completed", "disclosed"
]
elapsed = Decimal(history[3]["t"] - history[2]["t"]) / 10**9
trace = (base / "traces/edit.jsonl").read_text().splitlines()
rows = [json.loads(line, parse_float=Decimal) for line in trace]
assert len(rows) == 240
seconds = []
for i, row in enumerate(rows):
    assert (row["block"], row["slot"]) == divmod(i, 3)
    if row["slot"] == 0:
        seconds.append(row["block_seconds"])
    assert seconds[-1] == row["block_seconds"]
remaining = [sum(seconds[b+1:]) for b in range(len(seconds))]
print("stage, total blocks, first block", elapsed, sum(seconds), seconds[0])
print("later seconds, first and median", remaining[0], median(remaining))
print("rows with >= 30 min of later work", 3 * sum(t >= 1800 for t in remaining))
print("tokens, caps", sum(len(r["generated_ids"]) for r in rows),
      sum(r["stop"] == "limit" for r in rows))
for n in (240, 2616, 5392):
    b = (n + 2) // 3
    k = (95 * b + 99) // 100
    assert 100 * (k - 1) < 95 * b <= 100 * k
    print("rows per arm, batch positions, 95% sample", n, b, k)
```

[S01]: https://arxiv.org/abs/2612.10314
[S02]: https://arxiv.org/html/2506.23706v1
[S03]: https://arxiv.org/abs/2512.15892
[S04]: https://docs.near.ai/cloud/verification/faq
[S05]: https://cheatsheetseries.owasp.org/cheatsheets/Verifying_Third_Party_Agent_Execution_Evidence_Cheat_Sheet.html
[S06]: https://www.rfc-editor.org/rfc/rfc9943.html#section-9.2
[S07]: https://sts.cs.illinois.edu/papers/paper/LoggingtotheDangerZo20201109.html
[S08]: https://www.usenix.org/conference/usenixsecurity23/presentation/gandhi
[S09]: https://haeberlen.cis.upenn.edu/papers/peerreview-sosp2007.pdf
[S10]: https://arxiv.org/abs/1908.04734
[S11]: https://arxiv.org/abs/2011.08827
[S12]: https://docs.tira.io/organizers/coding-agent-tasks.html
[S13]: https://arcprize.org/policy
[S14]: https://github.com/in-toto/specification/blob/master/in-toto-spec.md
[S15]: https://github.com/BOINC/boinc/wiki/Homogeneous-Redundancy
[S16]: https://github.com/ggml-org/llama.cpp/issues/35693
[S17]: https://slsa.dev/spec/v1.2/build-requirements
[S18]: https://slsa.dev/spec/v1.2/threats
[S19]: https://www.rfc-editor.org/rfc/rfc9334.html#section-10.2
[S20]: https://datatracker.ietf.org/doc/html/draft-elekula-rats-ai-inference-binding-00
[S21]: https://www.usenix.org/conference/usenixsecurity20/presentation/nunes
[S22]: https://www.rfc-editor.org/rfc/rfc9162.html#section-2.1.3
[S23]: https://www.usenix.org/conference/osdi23/presentation/angel
[S24]: https://blog.transparency.dev/hardening-witnesses-with-confidential-computing
[S25]: https://docs.aws.amazon.com/enclaves/latest/user/nitro-enclave-concepts.html
[S26]: https://docs.aws.amazon.com/enclaves/latest/user/verify-root.html
[S27]: https://docs.aws.amazon.com/enclaves/latest/user/set-up-attestation.html
[S28]: https://arxiv.org/abs/2603.07466
[S29]: https://www.anthropic.com/research/provable-inference
