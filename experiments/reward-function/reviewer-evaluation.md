# Reviewer-controlled case selection and independent rescoring

**Implemented and tested on 27 December 2026. Automatic promotion remains disabled.** The reviewer selected the work, independently scored all 240 answers from a fresh Qwen CPU run and reproduced the evaluator’s full result. The edit earned **−0.0696759259**. The skill and repair release paths passed scripted checks. No live release candidate was evaluated or promoted.

## What the reviewer now controls

1. **Before sharing the draw**, the reviewer reads its own copies of the artifacts, pins the enrollment and imported history, and chooses the seed and nonce. A transaction stores the signed selection, the texts, the exact schedule commitments and the spent observation IDs. For skill and repair each allocation uses 206 fresh observation identities across the paired comparison. For an edit the reviewer names a historical arm and shuffles its fixed 240 draft presentations.
2. **Before the worker starts**, the evaluator must reconstruct the selected plan from the ticket and its own files. The reviewer regenerates the jobs when approving the proposal and again before issuing the single process-bound permit. A new ticket, a different proposal, or a repeated launch cannot replace an accepted campaign.
3. **After the evaluator commits**, the reviewer acknowledges the outcome digest. The evaluator replays its own retained evidence before exporting original capture files. The reviewer checks the signed chain, renders the ordered inputs, checks every returned ID, seed, stage, byte digest, coverage count and stop histogram, and verifies token spelling for the live profile using its own pinned GGUF. Capped responses count.
4. **Before issuing a decision**, the reviewer constructs its own snapshots and runs the pinned edit or release rules. The canonical representation of the entire result must match the commitment. The reviewer saves the evidence and terminal status atomically. Every subsequent report checks the reviewer’s own records again. Missing or inconsistent evidence for an authenticated committed completion ends in rejection. An unrelated message cannot consume a valid outstanding result. A failed, rejected or abandoned draw remains spent.

The reviewer reuses the established strict v2 grader, historical reward function and release rules. The two sides execute the grading separately and share those definitions. A common error in those rules can affect both. Retry and calculator-assisted answers remain performance diagnostics and cannot change the first score.

## What ran on this machine

The full verifier passed **48 unit tests** across 8 channel tests, 16 evaluator tests, 17 new reviewer tests and 7 parent-study tests. It also checked the archived comparisons, 808 and 308 parent-study combinations, and decoded 288 earlier completions with the pinned vocabulary. These counts describe different checks and are not independent samples.

A separate CLI exercise gave each role a private filesystem view and a read-only harness mount. Neither process could see the other role’s key or host store in that exercise. The two interrupted or changed-parent controls aborted without credit. The four completed scripted comparisons covered 32,032 first responses across both arms. Each produced the expected result.

| Scripted candidate | Responses per arm | Trial groups correct | Extra groups correct | Numerical gate | Human review eligible |
|---|---:|---:|---:|---|---|
| Weak skill | 2,616 | 0/96 | 0/76 | Fail | No |
| Correct skill | 2,616 | 96/96 | 76/76 | Pass | No |
| Weak repair | 5,392 | 0/96 | 0/76 | Fail | No |
| Correct repair | 5,392 | 96/96 | 76/76 | Pass | No |

### Fresh CPU edit

The local test used the earlier public neutral editor text and the guided historical drafts. The model was Qwen3.5-2B Q4_K_M under the pinned llama.cpp b13714 CPU runner on Linux x86-64. Both builds produced the same runtime digest. The handoff took 39 minutes 56 seconds after enrollment, including 39 minutes 26 seconds from the permit to the worker’s return. There were no paid API calls.

| Observation | Result |
|---|---:|
| Reviewer-selected presentations | 240 in 80 batches |
| Generated token IDs checked | 17,176 |
| Normal stops / capped stops | 236 / 4 |
| Valid responses before / after | 175 / 191 |
| Correct fields before / after | 303 / 320 out of 1,440 |
| Fields gained / lost | 27 / 10 |
| Fully exact answers before / after | 0 / 0 |
| Signed edit reward reproduced by reviewer | −0.06967592592592593 |

The editor gained correct fields but still earned a negative reward under the frozen objective. A separate replay of the public evidence without either role’s database reproduced the same result. All 16 negative controls on that evidence were rejected. A token-consistent substitution of one answer passed the format check and failed the signed byte comparison.

Compared with the earlier tested package, every draft moved to a different position. After alignment by draft and view, all 240 rendered prompts, raw answers, generated token sequences and stop reasons matched. This comparison checks repeatability on one host. It cannot certify what happened before the original capture.

## Research-investigator challenge record

I used strong inference to distinguish a reviewer that trusts signed summaries from one that reproduces the evidence. I used external verification against commands, traces and ledger transitions, then self-refinement to fix and retest each observed gap. I set a five-round ceiling and stopped when a full challenge round found no new actionable failure and the accumulated regressions passed.

| Round | Discriminating check | Observation and action |
|---|---|---|
| 1 · Selection | A reviewer that only checked the draw at approval could still launch after local reservation drift. A fresh check should refuse the permit. | The initial code issued a permit after the stored seed changed. Added reconstruction and approval verification at permit time. The same test then refused launch. All six selection and retained execution controls passed, including an alternate signed draw, concurrent selection and changed history. |
| 2 · Rescoring | A summary-only reviewer could accept a signed false pass or an altered non-decision statistic. A validating reviewer should reject both and close malformed committed results. | False scores were rejected. A signed list in place of a capture map raised an error and left the attempt pending. Added strict map and count checks, located the attempt by its unique committed digest before interpreting the result, and blocked duplicate commitments. All nine tests passed. |
| 3 · Final verification | Two verifiers racing should produce one durable decision. Removing evidence, substituting a receipt or adding assisted answers should never yield a new grade. Correct controls must still pass. | One transition won. The reviewer reproduced its score after removing the evaluator and delivery copies. Loss of its own evidence blocked reporting. Redelivery contained only original answers. The isolated CLI runs, full regression suite, fresh CPU edit, public replay and negative controls passed. No new in-scope defect was found. |

**Converged in three rounds within the tested scope.** The challenge was a structured review with executed controls on one machine. It provided no independent administrator, remote attestation or external rollback witness. A privileged operator who can alter answers before capture and produce a self-consistent signed transcript remains a trust assumption. The evaluator learns the draw when it receives the private ticket. Keep operational selections and traces confidential. A real decision needs a separately controlled reviewer and an execution environment trusted for first-answer provenance.

## Use the kit

Start with the included `README.md` and `reward-separation/README.md`. The tested implementation uses a new receipt domain and SQLite schema. Keep old evidence read-only, set up fresh v2 stores and carry forward prior observation digests on both sides. The migration test preserved 3 imported, 206 abandoned and 206 approved identities. The included patch was reapplied with zero fuzz to the tested base and matched all 68 harness files byte for byte.

| Evidence in the package | What to inspect |
|---|---|
| `logs/full.log` and `evidence/roles.json` | Unit tests, historical checks and role separation |
| `logs/r1-initial.log`, `logs/r2-shape.log` and final round logs | The two observed faults and their retests |
| `evidence/live/` | Completed public development selection, receipts, output, histories and report |
| `evidence/replay.json` and `evidence/live-controls.json` | Independent replay, token checks and changes rejected |
| `evidence/order-comparison.json` | Matched comparison with the earlier public edit |
| `logs/migration.log` and `logs/patch.log` | Observation carryover and clean patch reproduction |

The package includes the runnable harness, source patch, reproduction scripts, historical sources and the public development trace. It excludes private keys, live databases, held-out release selections and model weights. The previous tested archive and the separate cognitive-research-skills repository were left unchanged.
