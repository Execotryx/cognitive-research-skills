# BenchCT challenge record

28 December 2026 · [Starting revision](https://github.com/Execotryx/cognitive-research-skills/commit/aaac71916fca9771380d25f743e99ba7d2b01b29) · [Operating and upgrade guide](benchct.md)

**Round five found no new failure in the local checks. Automatic promotion stayed disabled.** The most consequential correction was to bind an audit to the trial the auditor requested. Two authentic results can share the same reviewer, policy and witness. A verifier that merely accepts either proof can report success for the wrong trial.

## Scope and stopping rule

For each round, identify a claim that could fail even with valid signatures, construct a counterexample or negative control, then test the corrected behavior alongside successful trials. Stop at the first round with no new actionable finding or at five rounds. The [evidence log](logs/benchct-challenge.log) preserves failure lines and rerun counts. Subtests can produce several failures in a single method. The [final suite](reward-separation/test_benchct.py) retains the regression tests.

| Round | Observation before the change | Correction and rerun |
|---|---|---|
| 1 · Public claims | An input-only history passed a result audit. A local diagnostic field could enter the signed export. A signed extra proof field and a wrong metric from a shared summary routine were accepted. | Export only named fields, validate both schemas, require a logged result and compare the public metric directly with the reviewer’s recomputation. Also test a changed value of the correct type. 23 passed. |
| 2 · State transitions | A synthetic witnessed checkpoint already containing a result allowed dispatch. A four-leaf test log admitted a third input. Whitespace in a signature changed the ticket ID. Reopening a store missed altered role bindings. | Reject completed draws, reserve result space for each input, require canonical signature encoding and verify the custodian’s signed enrollment on reopen. 27 passed. |
| 3 · Trial identity | A single proof could pass without an independently supplied trial identifier. The certificate lacked the edit arm. The full audit required a collection with a length. | Require the auditor’s saved ticket, sign and verify the arm, and read proofs incrementally. Swapping two genuine proofs fails. The correct older proof still passes against a later consistent checkpoint. 30 passed. |
| 4 · Endorsements | With the external command stubbed to succeed, the adapter accepted expired and future-dated test certificates in each endorsement position. Reference creation also accepted malformed and multi-certificate files. | Require exactly one certificate per file and check all three UTC validity intervals at reference creation and live verification. Keep both external verification commands mandatory. 32 passed. |
| 5 · Interleavings and replay | Five new checks passed on their first run. Concurrent release requests issued one dispatch. Reversed deliveries preserved the latest checkpoint. Reopened stores reproduced the decision. Invalid release claims and removal of imported exclusions were rejected. | No further change. 37 passed in the [BenchCT suite](logs/benchct.log). |

The first two rounds include deliberately inconsistent local records and simulated software defects. They demonstrate missing checks at particular interfaces. They do not establish that an outside relay could create those signed states. Round four tested the Python adapter in isolation. It says nothing about whether a particular real `snpguest` build accepts an expired chain.

## Reproduce the final checks

Run from `experiments/reward-function/` with the [local prerequisites](benchct.md#run-locally). This run used Linux x86-64, Python 3.12.16 and `cryptography` 50.0.0.

~~~bash
set -eu
sha256sum --quiet -c SHA256SUMS
python3 -B reward-separation/verify.py --parents
python3 -B check_migration.py
summaries="$(mktemp)"
trap 'rm -f "$summaries"' EXIT
for trial in "edit correct" "skill weak" "skill correct" "repair weak" "repair correct"; do
  python3 -I -B reward-separation/benchct_demo.py "${trial% *}" "${trial#* }" >> "$summaries"
done
cmp "$summaries" evidence/benchct-scripted.jsonl
~~~

- All 85 unit tests passed, including 37 BenchCT tests. Historical replay also passed 808 sensitivity combinations and 308 filter, case and arm checks. These combinations do not represent independent model trials.
- The [five scripted summaries](evidence/benchct-scripted.jsonl) matched byte for byte across 32,272 responses. Both weak candidates failed and both correct candidates passed the numerical checks. The edit reward was diagnostic. All five runs completed private rescoring and public audit. None qualified for human review.
- The history migration check preserved 3 imported, 206 abandoned and 206 approved observation IDs. The archived v2 enrollment still matched the pinned core. We did not run fresh inference.

## What remains unverified

All roles ran under one host administrator. No SEV-SNP guest device or `snpguest` executable was available. Protecting answers before capture still depends on a reviewed measured guest, independently controlled keys and stores, trustworthy clocks, approved endorsements and external rollback protection. The public auditor relies on the reviewer for private rescoring. A defect shared by both scoring implementations could persist.

The full audit covers logged results. An input without a result can still remain unmatched alongside completed trials. Aborted-run accounting remains deferred. Each proof still carries full checkpoint prefixes, so processing one proof at a time does not remove the cost of checking long histories.

The review used the [BenchCT protocol](https://arxiv.org/abs/2612.10314), [AMD report layout](https://www.amd.com/content/dam/amd/en/documents/developer/56860.pdf), [snpguest verification commands](https://github.com/virtee/snpguest#readme), [certificate validity definition](https://www.rfc-editor.org/rfc/rfc5280.html#section-4.1.2.5) and [Python X.509 API](https://cryptography.io/en/latest/x509/reference/). The observations above come from this repository’s tests.
