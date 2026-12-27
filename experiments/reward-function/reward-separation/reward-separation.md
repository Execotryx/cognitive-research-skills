# Which improvements belong to the agent?

**27 December 2026 · Research-investigator challenge · 5 rounds**

**Keep the incumbent. Automatic promotion stays disabled.** The learning channel now reads the answer captured before assistance. The performance channel measures what an additional attempt or a calculator changes. The release channel starts a separate, one-use evaluation and recomputes strict v2 from direct returns.

On the fresh local run, the calculator returned 96 correct result sets. Assisted review produced 9 correct sets in valid answers, compared with 6 on unaided review of the same drafts. Neither review produced a fully correct answer. The most useful next target is how the agent integrates verified results with the rest of its answer.

## 1. What changed

| Channel | Eligible input | Output | Boundary |
|---|---|---|---|
| Learning | Unaided answers from development, including a revision bound to a specific saved draft | Correct, missing, preserved, gained and lost fields, schema validity, evidence changes and the existing signed repair reward for eligible edits | A stand-alone answer gets diagnostics. Its revision reward is undefined. Tool and release records are rejected. |
| Performance | A copy of the original answer plus the harness request, calculator response and final answer, or a matched self-review | Correctness with and without assistance, tool coverage, errors and changes in the other blocks | Assisted v2 scores describe the system. Neither a calculator response nor a subsequent model revision can replace the original. |
| Release | A new, private, tools-off comparison of two frozen artifacts under common settings | Strict group scores, vetoes and possible eligibility for human review | No learning or performance total is accepted as evidence. A valid release record cannot install a skill. |

The original scorer’s SHA-256 remains `2f59121285bb3b8915c6679e5c281c3ee94dc1c106b158b9c40bdd64bfab95aa`. Every group contains two evidence states in four presentation orders. Only its original exact flag passes. All 20 equivalent duplicate-citation tests retained half credit and failed acceptance. An absent presentation invalidates the comparison. A recorded failure remains in its denominator.

## 2. Saved answers and controlled repairs

All 480 model returns matched the frozen v2 score records by original ID, item and group. The two arms share 30 underlying problems. These are historical generations. The calculator intervention was performed offline on copies.

| Measure | Plain | Investigator guidance |
|---|---:|---:|
| Answers | 240 | 240 |
| Schema-valid answers | 90 | 175 |
| Typed field hits, including partially readable answers / 1,440 | 255 | 303 |
| Field hits inside valid answers / 1,440 | 114 | 258 |
| Changed target correct in both states in the same order / 432 | 2 | 2 |
| Same measure with validity required / 432 | 0 | 2 |
| Correct result sets in valid answers, before → after calculator | 23 → 90 | 19 → 175 |
| Exact individual answers, before → after | 0 → 1 | 0 → 2 |
| Strict groups, before → after | 0 → 0 | 0 → 0 |

The fixed substitution policy recalculated only the result set of a valid response. The remaining 215 answers stayed in the denominator. The 223 corrected sets produced three exact answers and no new exact group. The other three output blocks agree with their originals under the scorer. For comparison, an evidence-blind family default plus this calculator passed all 88 paired changing-result checks and still passed zero complete groups.

The historical answers are separate prompt conditions. Neither is an actual revision of the other. The signed reward was tested separately on 2,286 **synthetic, isolated corrections** of readable drafts. The archived reward still recognized 716 of 1,185 plain repairs and 624 of 1,101 guided repairs. The remaining 946 tied and none was penalized. These numbers measure sensitivity to corrections. No model was trained.

## 3. Fresh local experiment

I used Qwen3.5-2B Q4_K_M with the archived CPU runner, llama.cpp b13714, greedy decoding, thinking disabled, four threads per process, a 192-token limit and batches of 24. Weights and runner digests matched the previous study. I chose one new problem per family and used the archived guidance and the earlier rule-focused wording variant. This variant replaces “from the qualifying items” with “by each stated rule” inside the proposed paragraph. It is an experimental prompt copy.

Each of the 96 initial completions branched into two additional model calls with the same draft, slot, seed, settings and output budget. One branch received a null calculator result and one received a set computed from the public data. Each branch was generated in a fresh context. The harness supplied the request. The experiment measures use of supplied assistance and says nothing about when an agent chooses to invoke a tool. The extra set can change prompt length. The separate substitution policy uses no additional model call.

| Guidance and stage | Valid / 48 | Correct sets in valid answers / 48 | Other correct blocks / 144 | Complete answers / 48 | Strict v2 / 6 |
|---|---:|---:|---:|---:|---:|
| Incumbent, original | 31 | 4 | 19 | 0 | 0 |
| Incumbent, unaided review | 30 | 4 | 14 | 0 | 0 |
| Incumbent, assisted review | 31 | 5 | 15 | 0 | 0 |
| Incumbent, direct substitution | 31 | 31 | 19 | 0 | 0 |
| Rule edit, original | 28 | 3 | 21 | 0 | 0 |
| Rule edit, unaided review | 28 | 2 | 14 | 0 | 0 |
| Rule edit, assisted review | 28 | 4 | 17 | 0 | 0 |
| Rule edit, direct substitution | 28 | 28 | 21 | 0 | 0 |

The three additional correct sets in valid answers all came from the workload problem with both record and menu order changed. The other blocks are the decision, the entire values object and the follow-up. They earned 32 hits with assistance versus 28 on unaided review and 40 before review. The gain against retry did not recover all of the original performance. The rule edit gained 15 fields and lost 15 in the initial comparison. Each prompt got 65/288 typed fields right, including partially readable answers.

**Why only nine usable sets?** Of 96 assisted answers, 9 had a correct result in a valid response, 8 more had a correct result in an invalid response, 65 supplied a well-typed wrong set, and 14 lacked a usable result field. Among the 68 drafts with a well-typed wrong result, 61 retained that same wrong set after assistance. In 60 of 96 cases the full assisted response repeated the original draft byte for byte. This is consistent with copying. It does not identify an internal mechanism. A useful next test would compare seeing the original draft with reconstructing the answer from the same public evidence and verified set, without showing that draft. All 20,157 generated tokens were checked against the pinned model vocabulary. Six generations reached the output cap and remained in the analysis.

For paired comparisons, 48 presentations per prompt represent six problems. Reorderings are correlated. The retry controls for an additional generation and the review prompt. It does not isolate a causal effect of reasoning from every difference in context. The two prompt conditions and the published test data have diagnostic status only.

## 4. Five research-investigator rounds

I used multiple working hypotheses and strong inference to distinguish genuine repairs from shortcuts, external verification to check the original scorer and model traces, and reflexion to turn observed failures into regression tests. I conducted these checks within one investigation. The final confirmation draw uses different observations with the same task contracts. The five-round limit was reached with a known provenance risk still open.

| Round | Discriminating check | Outcome and adjustment |
|---|---|---|
| 1 · Attribution | Feed the calculator’s edits into the old repair function as if a model wrote them. | The unsafe path gave +0.010995 plain and +0.027083 guided. The new path seals first answers, rejects post-tool inputs and computes any eligible reward before publishing tool work. |
| 2 · Selection and integrity | Drop invalid rows, change a tool input or return, cross arms, submit duplicates, simulate outages and retry after consumption. | Missing, forged and mismatched receipts were rejected. A simulated outage left all 480 answers in place with zero gains. The zero-retry and settings checks run at the release boundary. |
| 3 · Perfect assisted score | A scripted worker answers everything correctly except one result-set membership per response. | A calculator takes this worker from 0 to 327 exact groups out of 327 on each draw. Direct release fails. A separate blank-incumbent control revealed that a gain alone can pass without demonstrating regression protection. Each fresh lot now needs an incumbent success. |
| 4 · Position shortcuts | A script solves every case except workload tasks with flat listed first. | It passed all 96 core fresh groups on both draws. With all six decision permutations and independently varied result and follow-up lists, it passed 28/76 supplementary groups. The additional checks vetoed it. |
| 5 · Reuse and provenance | Memorize the disclosed draw, then present new observations. Separately let a privileged operator relabel assisted text before capture. | Lookup passed 96/96 core and 76/76 supplementary groups on the disclosed draw, then 0/96 and 0/76 on confirmation. New draws exclude past observations and scoring consumes the panel. Privileged relabeling still passed. The evaluator requires a trusted input boundary. |

### Coverage and limits

Each scripted skill comparison included 30 archived groups, 125 identifier rotations, 96 fresh core groups and 76 additional groups. The latter reuse seven underlying contrasts, including three workload pairs, two run audits and two timing problems. Each draw contained **206 distinct new observations**. Development, confirmation and the pilot’s reserved draw were disjoint. The scripted controls are neither new language-model answers nor independent trials for every ordering.

On both draws, the public rule solver passed all checks against an incumbent with controlled errors. A timing shortcut, an omitted follow-up, a tie with an already perfect incumbent and the position-specific failure were rejected. A default that ignored new evidence reached **192/192** paired changing-result successes after tool substitution on each core draw and **0/96** exact groups. An editor gets separate clean and damaged draft tests. The larger gate is a conservative engineering choice with no claimed statistical calibration.

**Residual risk.** The evaluator can detect a change after trusted capture and reject wrong-role receipts. It cannot infer from a text string how the worker produced it. The privileged relabeling control intentionally supplied repaired text at the unaided entry point. Restrict access to the operator, isolate workers, remove tools during release and keep confirmation cases private. If that boundary cannot be established, leave promotion disabled. Passing any published replay has no release authority.

## 5. Reproduction

The ZIP includes the unchanged parent evidence, new Python modules, live work files, raw token traces, separately attributed result tables and tests. Run `python3 -B verify.py` from the extracted directory. The optional weights check re-decodes all 288 completions with the pinned GGUF. The integrated transport tests cover both skill and repair submissions. No paid inference calls, repository changes, installed-skill changes or weight updates were made.

The archive totals and controlled repairs are in `results/archive.json`. Check the live counts in `results/live.json`, the matched changes in `results/live-matched.csv` and the post-hoc copying analysis in `results/review-uptake.csv`. The two independent scripted draws are recorded in `results/release-controls.csv` and `results/separation-tests.json`. The frozen run configuration is in `evidence/plan.json`.
