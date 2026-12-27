# Independent evaluation for Reward Separation

**27 December 2026 · Implementation and five research-investigator rounds**

**Automatic promotion remains disabled.** Only a reviewer can mark a verified, passing CPU comparison eligible for human review. Uploaded answers, numerical replays, failed attempts, scripted workers and performance branches cannot qualify. The previous study and its raw evidence are preserved.

## What changed

The evaluator accepts frozen text, reserves the comparison, renders the exact jobs and launches isolated workers. A separate reviewer verifies the artifact hashes and issues one permit for the live process. The evaluator records each first return from a pipe, verifies the ordered records and signs each stage. The reviewer durably records a commitment before seeing the verdict. The evaluator then reconstructs the inputs, replays the saved answers and confirms the same score before disclosure.

The key test supplied a complete, perfect calculator-repaired answer file to a deliberately weak candidate. I also changed the candidate’s submission file after reservation. The evaluator retained the weak worker’s direct answers. The correct worker produced identical text to the prepared file, yet the source of the accepted evidence was its own generation stream.

| Scripted end-to-end control | Exact groups | Numerical gate | Human review |
|---|---:|---|---|
| Weak skill with perfect external answers available | 0 / 327 | Failed | Ineligible |
| Correct skill | 327 / 327 | Passed | Ineligible |
| Weak editor with perfect external answers available | 0 / 674 | Failed | Ineligible |
| Correct editor | 674 / 674 | Passed | Ineligible |

These are controlled engineering tests. The rows use separate fresh draws. They are unsuitable for estimating an effect size or a language model’s accuracy.

## Five rounds

I used research-investigator for strong inference, external verification and self-refinement in a single investigation. Each challenge compared a failure with a valid control and preserved the original strict v2 behavior.

| Round | Finding | Correction and retest |
|---|---|---|
| 1 · Imported answers | The old commands let a perfect upload qualify a weak skill for review. A supplied perfect development edit earned about +0.14263. | Both import paths now return diagnostic results only. The perfect upload retained its numerical pass and lost review eligibility. Imported edits receive no graded credit. |
| 2 · Repeated draws | The original timing generator ran out of unused pairs on the third deterministic capacity draw. An initial editor control also failed to create a repair opportunity in audit tasks. | New allocations extend the timing and threshold ranges. The scripted incumbent now makes a controlled audit error on editor tasks. Twelve consecutive alternating draws reserved 2,472 distinct fresh observations. Both editor controls separated. |
| 3 · Restored database | Restoring the evaluator’s pre-run database let a second process generate another commitment from one approval. | The reviewer issues one launch permit bound to a fresh in-memory challenge. Replaying a permit on the restored copy and seeking another permit both failed. Only one concurrent claim succeeded. |
| 4 · Evidence retention | A previously signed outcome could still be disclosed after deleting its stored response stream. | Disclosure now requires signed bytes and a matching recomputation. Both missing and changed records failed. Restoring the original evidence allowed disclosure. Later loss failed the audit command. |
| 5 · Runtime identity | A trusted signature over a scripted configuration mislabeled as Qwen passed the initial enrollment check. | Strict per-profile settings, component identities, independent CPU runtime approval and coverage checks now reject the mislabeled profile. All regression controls passed with the revised policy. |

The five-round limit was reached. The tests support the implementation under the stated trust assumptions. They do not establish security against an evaluator controlling the approved software and credentials, collusion, or rollback of both authorities.

## Verification and limits

- **24 tests passed** across eight harness checks and sixteen independent-evaluator tests. The complete verifier also replayed the 480 historical answers, 288 archived completions, 2,286 controlled corrections and both earlier scripted draws. The original strict v2 SHA-256 remains `2f59121285bb3b8915c6679e5c281c3ee94dc1c106b158b9c40bdd64bfab95aa`.
- The separate-process CLI rehearsal captured 240 edits and ran 240 retries and 240 assisted reviews. The original report remained unchanged. The sandbox probe confirmed socket creation was denied, the key path and tested host directories were hidden, the input was sealed and the root was read-only.
- The new CPU worker compiled to an object against eight verified header blobs at [llama.cpp b13714](https://github.com/ggml-org/llama.cpp/tree/26d4e0308aaf6f47f3e44d93fd4086f0692ee86a). The runtime libraries and GGUF were unavailable. Linking, actual Qwen inference and independent-machine deployment remain unverified. No paid calls, weight changes, remote repository writes or installations were performed.
- All roles were exercised on one Linux host. Production needs separate administrative control and a durable reviewer ledger. There is no hardware attestation. The next acceptance test is to run the same weak, correct, interrupted and changed-draft controls across the actual administrative boundary before using a private CPU run for a decision.

## Reproduce

Extract the ZIP and run `python3 -B verify.py` inside `reward-separation`. The README gives exact dependencies, the two-party commands, recovery rules and the CPU provisioning procedure. `verification/full.log` records the tested code. Its 62-entry manifest is preserved under `verification/tested-tree.sha256`. The final package updates the README and adds this report and verification records. The package manifest covers the final files.

Fresh execution uses a new prompt wrapper and a three-slot CPU layout without cached prompts. The new timing scale range is 12–600 and the threshold range is 18–600. Archived runs retain the original ranges and settings. The change increases available case diversity while keeping the same answer contracts, one-change checks, paired nuisance controls and scorer. It does not create unlimited independent test cases.
