# Reward separation with reviewer-controlled selection and rescoring

For witnessed execution, follow the [BenchCT guide](../benchct.md). The new path uses separate stores, a measured guest for live work and an independent log witness. Running the v2 commands below still assumes a trusted evaluator administrator. A v2 report cannot serve as a witnessed certificate.

The reviewer freezes the instruction text, history, mode and scoring policy, chooses the case draw and spends the campaign before releasing a signed selection. The evaluator reconstructs the exact jobs and generates the first answers. A reviewer with separately retained inputs and traces rebuilds and scores every job. The only authoritative readout is the local reviewer’s `report` command. **Automatic promotion is always disabled.**

- [Assignment and scoring](assignment.py), [reviewer](reviewer.py), [evaluator](evaluator.py), [ledger and receipts](receipts.py) and [launcher](sandbox_runner.py)
- [Reviewer tests](test_reviewer.py), [existing execution checks](test_independent.py) and [command-line handoff](demo.py)
- Historical background includes [the previous evaluator](independent-evaluator.md), [the earlier study](reward-separation.md) and [the original package](source/reward-separation-v1.zip). The earlier reports and records in `verification/` predate protocol v2.

## Compatibility and migration

The receipt domain and SQLite schema changed. Keep older installations and their evidence read-only for historical replay. Provision fresh v2 stores and independently authenticate the two new public keys. Finish or close old outstanding runs first. Do not copy private keys or open old databases as v2.

Before another release draw, consolidate the complete prior list of observation digests, including failed, reserved and abandoned campaigns. The parent and pilot exclusions are built in. Include any earlier private `.release-history` files and either role’s unmatched allocations. The earlier SQLite stores expose digests via `SELECT digest FROM observations ORDER BY digest`. Each administrator can export their own prior digests privately and compare the union. Keep the lists private. Use the same nonempty, deduplicated, one-lowercase-SHA-256-per-line file with `--history FILE` at evaluator initialization and reviewer enrollment. Omit the option on both sides when no private history exists. Mismatching lists block enrollment. A common omission cannot be detected by these stores. Continue to enforce historical campaign labels in the external register across upgrades.

## Run the offline checks

The full suite uses Linux x86-64, Python 3.12, `cryptography` with Ed25519 raw key support, SQLite, `libseccomp.so.2`, `/usr/bin/bwrap` with unprivileged user namespaces and `/usr/bin/python3` for the scripted worker. See [Bubblewrap options](https://manpages.debian.org/trixie/bubblewrap/bwrap.1.en.html) and [libseccomp filter export](https://man7.org/linux/man-pages/man3/seccomp_export_bpf.3.html). The worker uses a private read-only filesystem, separate process and IPC namespaces, sealed input and a syscall filter that denies sockets. A failed isolation check stops the experiment. No network service, paid API, model or compiler is needed for scripted checks.

```bash
python3 -B verify.py
python3 -I -B demo.py
```

The first command includes the second. The demo runs the actual handoff in separate processes with temporary stores. It is a one-host rehearsal. A fixture score cannot qualify for human review or learning credit. The verifier also runs adversarial tests that deliberately print abort notices. Use `python3 -B verify.py --archive-only` for standard-library replay without the independent execution tests, including on macOS. An M4 can be the submission machine. Native macOS is outside the tested Linux worker profile.

## Set up an independent evaluation

Give the submitting operator access only to their own artifacts. Keep the evaluator’s trusted code, runtime, private store and console inaccessible to the submitter. The reviewer keeps a different private store outside both their control and the evaluator’s control. Each role runs its own verified checkout. Use separate administrative accounts or machines with independently protected storage and backups. Prevent rollback of the reviewer’s store. Exchange keys, signed messages and original trace files through an authenticated and confidential handoff. Keep selections, proposals, outputs and both stores away from the submitter. A signed selection contains a private seed that allows reconstruction of the cases. Signatures provide no confidentiality. The commands below run from the extracted harness directory on each side.

**Reviewer.** Choose a fresh private path outside the source tree. Exchange the reviewer key over a channel whose identity the evaluator can verify.

```bash
umask 077
R="$HOME/reward-reviewer"
python3 -I -B reviewer.py "$R" init > reviewer.json
```

**Evaluator.** Choose a fresh store and the scripted profile to rehearse. If migrating an earlier private release history, append `--history /path/to/.release-history` to the initialization command. The archived and pilot exclusions are built in.

```bash
umask 077
E="$HOME/reward-evaluator"
python3 -I -B evaluator.py "$E" init reviewer.json scripted > identity.json
python3 -I -B evaluator.py "$E" preflight
```

**Reviewer.** Authenticate the evaluator key shown by preflight separately from the received identity file. Set `EVALUATOR_KEY` to that 64-character hexadecimal value. Enrollment pins the key and execution policy once.

```bash
python3 -I -B reviewer.py "$R" enroll identity.json "$EVALUATOR_KEY" scripted
```

**Both parties.** For the example only, prepare these exact files independently. Actual submissions are frozen UTF-8 text up to 65,536 bytes per file. Use a new reviewer-selected campaign label for each authorized decision.

```bash
printf %s fixture:incumbent > incumbent.md
printf %s fixture:correct > candidate.md
```

**Reviewer.** Select the comparison using your independently retained files. This command spends the name and all 206 fresh observation identities, even if the evaluator never receives the selection. Both arms share the same ordered panel. Development edits use a fixed historical arm and a new reviewer-chosen order.

```bash
python3 -I -B reviewer.py "$R" select trial-01 skill incumbent.md candidate.md > selection.json
```

**Evaluator.** Provide the reviewer’s selection and your frozen copies of the artifacts. The evaluator reconstructs the schedule and countersigns the plan. There is no evaluator seed or case choice.

```bash
python3 -I -B evaluator.py "$E" reserve selection.json incumbent.md candidate.md > proposal.json
```

**Reviewer.** Check the proposal against the expected campaign, mode and independent copies of both files.

```bash
python3 -I -B reviewer.py "$R" approve proposal.json trial-01 skill incumbent.md candidate.md > approval.json
```

**Evaluator.** Run this in a private terminal. Wait for the start request notice and transfer `start.json` to the reviewer. Leave this exact process running. It expects one line of JSON on standard input.

```bash
python3 -I -B evaluator.py "$E" run approval.json start.json > commitment.json
```

**Reviewer.** Send the one-line output to the waiting evaluator for entry on its standard input. A second start request cannot consume the same approval.

```bash
python3 -I -B reviewer.py "$R" permit start.json
```

**After the evaluator exits**, deliver its commitment to the reviewer and exchange the following messages in order. Each command runs on the machine that owns the indicated store.

```bash
python3 -I -B reviewer.py "$R" commit commitment.json > acknowledgement.json
python3 -I -B evaluator.py "$E" reveal acknowledgement.json --evidence trial-01-traces > outcome.json
python3 -I -B reviewer.py "$R" verify outcome.json --evidence trial-01-traces > report.json
```

The evaluator writes to a new directory. Transfer that whole directory and the outcome privately to the reviewer before verification. A successful edit requires only `edit.jsonl`. A release requires both `incumbent.jsonl` and `candidate.jsonl`. Preserve bytes exactly. Extra files, symlinks, missing rows, altered stop counts, reordered observations or inconsistent scores fail verification. With a matching signed completed outcome, missing or invalid evidence closes the attempt as `rejected`. An aborted run needs no trace directory and produces no grade. An unrelated or altered message does not consume an outstanding commitment.

The reviewer persists validated bytes and receipts together with the terminal transition. Every `report` reopens these records and independently reruns the same pinned scoring rules. Keep the reviewer’s complete store and matching code available. A missing evidence record prevents reproduction of the report. A copied JSON report has no independent authority. The evaluator can audit retained bytes and recompute the verdict without another generation.

```bash
python3 -I -B reviewer.py "$R" report trial-01
python3 -I -B evaluator.py "$E" audit trial-01
```

## Modes and evidence

| Mode for reviewer select and approve | Artifacts in order | First returns | Authorized use |
|---|---|---:|---|
| `skill` | `incumbent.md candidate.md` | 2,616 per arm | Human review only after an eligible CPU run passes all strict checks |
| `repair` | `incumbent.md candidate.md` | 5,392 per arm | Same, including clean, damaged and unrelated draft controls |
| `edit` | `editor.md --arm guided` or `editor.md --arm plain` | 240 | Development credit for the verified CPU edit against the named historical drafts |

On the evaluator, use `reserve selection.json editor.md` for an edit. The historical arm is already in the selection. For an edit, `python3 -I -B evaluator.py "$E" reviews trial-01` starts the optional matched retry and calculator branches after disclosure. They use independent workers and cannot update the original result. Historical drafts retain their historical status. Only the new edit is observed directly.

`develop.py` and `release_gate.py` retain file-import diagnostics. Imported files receive no graded edit or review eligibility. The release import command exits nonzero even on a numerical pass. Pure scoring functions and published replays have no authority. The original signed repair objective and strict v2 grader remain unchanged.

## CPU profile

For real Qwen3.5-2B Q4_K_M runs, both administrators should use fresh stores and the same approved Linux build environment. The reviewer can independently compute the expected runtime digest. The assets are external and must already be available locally. [The installer](prepare_cpu.py) checks their exact SHA-256 values before use. The original package documents the asset locations.

- `q35.gguf` contains the weights and tokenizer.
- `llama.tar.gz` contains the Ubuntu x64 b13714 runtime.
- `src.tar.gz` contains the matching b13714 source headers.

Set `ASSETS` to the containing directory on each side. The compiler is `/usr/bin/g++`. Substitute these steps for the scripted initialization and enrollment. The reviewer initializes its store as before. Use the authenticated public key and the reviewer’s independently approved runtime pin.

```bash
python3 -I -B evaluator.py "$E" init reviewer.json qwen35 --engine "$ASSETS" > identity.json
python3 -I -B evaluator.py "$E" preflight
python3 -I -B reviewer.py "$R" reference "$ASSETS"
python3 -I -B reviewer.py "$R" enroll identity.json "$EVALUATOR_KEY" qwen35 --runtime-pin "$RUNTIME_PIN" --weights "$ASSETS/q35.gguf"
```

The reviewer stores its own validated GGUF at enrollment and rechecks its digest before each rescore. The reviewer never needs access to the evaluator’s store. Every token spelling and cap is checked, and all capped answers count. A shared error in the pinned rules can affect both scores.

The CPU runner reads prompts from sealed standard input and writes records to a pipe. It uses greedy decoding, four threads, width three, an 8,192-token context per request, a 192-token output cap and no shared prompt cache. Input templates and batch layout differ from the historical pilot. The bundled code verifies token spelling against the GGUF. A context overflow, worker timeout, malformed stream or failed token check aborts the allocation. The time limit is seven days per CPU worker. A successful fixture rehearsal cannot validate model behavior.

## Operations and failure recovery

Use `history` on either store to inspect events. If delivery fails, `resend CAMPAIGN` returns the available signed proposal or commitment on the evaluator and the existing selection, approval, permit or acknowledgement on the reviewer. Repeating `reveal` with the same acknowledgement and a new private destination or using `report` is read-only with respect to the original score. Never start a second worker to recover an interrupted run.

If the live process dies after permit acceptance, confirm termination and use `evaluator.py "$E" abort CAMPAIGN` to create an abort commitment. Follow the normal commitment exchange. If the permit exchange itself fails, or the evaluator loses the evidence, use `reviewer.py "$R" abandon CAMPAIGN`. Abandonment permanently excludes that campaign and its reserved cases. A worker error can still return a valid commitment to an aborted result. Check `status` in the verified report. If the finite case pool is exhausted, stop and review the test design. Never reset history to obtain another draw.

The reviewer trusts its local code, enrollment and retained history. Independent scoring checks consistency of evidence with that policy. It cannot observe assistance or replacement before the first capture. First-answer provenance still requires trustworthy evaluator execution. It does not attest physical isolation, enforce security against their collusion or identify a model’s internal reasoning. A compromised administrator with the keys and control of the trusted programs can manufacture false statements. Do not rely on a workstation controlled by the submitter for an independent decision.
