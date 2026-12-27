# Witnessed reward evaluation

The [BenchCT paper, §§5.1–5.5 and 7](https://arxiv.org/abs/2612.10314) describes a confidential benchmark machine that withholds the certificate until a witness confirms its inclusion in a log. This implementation applies that order to a private, reviewer-selected reward experiment. **Automatic promotion is disabled.**

Use [benchct_cli.py](reward-separation/benchct_cli.py) for every step of a witnessed campaign. The earlier v2 tools still reproduce the [published baseline](audit/README.md) under a trusted evaluator assumption. They cannot open these stores or produce a witnessed result. Keep the protocols and their decisions separate.

## Run locally

From `experiments/reward-function/`, use the [existing Linux dependencies](reward-separation/README.md) and Python `cryptography` 42 or later for the UTC certificate checks. The test guest runs only the sandboxed scripted worker. It cannot grant an edit grade, qualify a candidate for human review or claim hardware protection.

```bash
sha256sum --quiet -c SHA256SUMS
python3 -I -B reward-separation/test_benchct.py
python3 -I -B reward-separation/benchct_demo.py
python3 -I -B reward-separation/benchct_demo.py skill weak
python3 -I -B reward-separation/benchct_demo.py skill correct
python3 -I -B reward-separation/benchct_demo.py repair weak
python3 -I -B reward-separation/benchct_demo.py repair correct
python3 -B reward-separation/verify.py --parents
```

The [demo relay](reward-separation/benchct_demo.py) uses four separate filesystem and PID namespaces on one host. It checks private replay, exports a certificate and verifies it against a fresh witness reply. Each invocation uses a disposable, independent log and fresh keys. The relay can see all stores at the host level in this demonstration. It cannot stand in for independent administration.

### Local evidence from 28 December 2026

| Trial | Responses | Scripted outcome | Witnessed result certificates |
|---|---:|---|---:|
| Edit, correct | 240 | Diagnostic reward 0.142627 | 1 |
| Skill, weak | 2 × 2,616 | Fail | 1 |
| Skill, correct | 2 × 2,616 | Pass | 1 |
| Repair, weak | 2 × 5,392 | Fail | 1 |
| Repair, correct | 2 × 5,392 | Pass | 1 |

The [five CLI summaries](evidence/benchct-scripted.jsonl) cover 32,272 scripted responses. All five completed independent rescoring and public proof checks. The [37 BenchCT tests](logs/benchct.log) cover disclosure order, enrollment, concurrent releases, stale sessions, substituted inputs and returns, score disagreement, interrupted work, proof coverage and attestation rejection. See the [five-round challenge record](benchct-challenge.md) for the failures and fixes. This machine had no SEV-SNP guest device or `snpguest` binary. It provided no live attestation, Qwen result or independent-host test.

### Upgrading an existing installation

The protocol digest and store schema changed after [aaac719](https://github.com/Execotryx/cognitive-research-skills/commit/aaac71916fca9771380d25f743e99ba7d2b01b29). Keep earlier stores and proofs read-only. Use the matching old checkout and a private working copy for historical replay. Provision fresh stores, keys and a newly approved policy for all three roles. On each reopen the custodian verifies a signed local record of its role, key, peer and policy. This check depends on the security of the local keys and retained state.

Before drawing new cases, preserve the campaign register and carry forward every private observation, including those from abandoned campaigns. On the reviewer machine, run `python3 -B export_history.py --ledger OLD_REVIEWER/ledger.sqlite --out exclusions.txt` for a nonempty history. Supply additional `--ledger` and `--history` inputs for other prior sources. Pass the resulting private file to `configure --history`. Do not reuse campaign names or edit old databases in place.

## What is protected

1. **Commit inputs.** The reviewer fixes the candidate text, model and worker policy, prior observation list, rendering, scorer and schedule. The [existing selector](reward-separation/reviewer.py) reserves the campaign and spends its private draw. Only a signed ticket containing a commitment to the randomized selection, a challenge, the policy identity and a one-use reply key leaves the reviewer. The log authority appends an input leaf. The witness verifies the signed tree and its entire prior prefix.
2. **Verify the guest before revealing cases.** The guest generates two fresh keys internally. The attestation report binds its signing and transport keys to the exact ticket. The reviewer checks the hardware evidence, ticket and witnessed input inclusion before sending any cases. The signed grant names that session and checkpoint. The encrypted package contains the private selection, instructions and exclusions. A restarted guest has different keys and cannot use an old grant.
3. **Run inside the approved environment.** The [guest](reward-separation/benchct.py) reconstructs the schedule, renders prompts locally and invokes the isolated worker. The complete worker pipe, validation, first capture, scoring and signing remain inside the trusted guest. No relay command accepts returned answers. Stage capture covers the ordered prompt bytes, raw returns, counts, stops and session. The first score excludes retries and calculator assistance. The trust boundary surrounds the whole stage, including the buffer identified by the [earlier timing analysis](audit/source-review.md).
4. **Commit before disclosure.** The only post-execution message initially emitted is a signed certificate digest bound to the grant. The authority appends the result. The witness independently checks append-only progression and countersigns the root. The guest verifies both signatures, the policy, prefix and specific result leaf before it emits a reviewer-encrypted opening. Jobs and results use distinct directional keys with the grant as authenticated context.
5. **Verify and rescore.** The reviewer checks the certificate and salted private body, authenticates every capture, renders the jobs again, verifies coverage including caps, checks live token spelling with its own GGUF and recomputes the entire score. Only a matching result is retained as verified. Every `report` and `export` repeats those checks. A live numerical success can qualify only for human review.
6. **Check publication.** An auditor can check a reviewer-signed export without learning the prompts, seed, private trace or full score breakdown. The export reveals the aggregate metric, mode, historical edit arm, artifact commitment, environment evidence and log history. Limit distribution accordingly. A fresh independent challenge to the witness prevents accepting a replayed checkpoint. A single audit checks the retained input ticket. `audit-all` requires at least one result and exactly one authentic export per logged result. It reads proofs one at a time and rejects duplicate, missing or extra openings.

The [log](reward-separation/benchct_log.py) uses the [RFC 9162 §2.1 tree hash](https://www.rfc-editor.org/rfc/rfc9162.html#section-2.1) over canonical JSON leaves. Each checkpoint carries the entire sequence of opaque commitments, so clients can recompute inclusion and compare prefixes directly. The 16,384-leaf limit allows at most 8,192 inputs, reserving a result slot for each one, including unfinished draws. The reviewer rejects a pre-release checkpoint that already contains that draw’s result. This offline implementation uses one typed tree and its own wire format. The experiment uses fixed public model weights and a private reviewer panel. It needs one encrypted case handoff and pins the model by digest.

## Live deployment prerequisites

The live profile is intentionally restricted to the existing Qwen3.5-2B GGUF and the pinned CPU engine. It requires a real AMD SEV-SNP guest. There is no live switch to trust a simulated quote. The [adapter](reward-separation/benchct_snp.py) uses the [AMD report layout](https://www.amd.com/content/dam/amd/en/documents/developer/56860.pdf) and [snpguest commands](https://github.com/virtee/snpguest#readme). This branch supplies application code. It does not provision hardware, a measured guest image, an AMD trust store or a production service.

- Deploy a reviewed, immutable guest with the fixed entry point below. Its approved launch measurement must cover the boot configuration, kernel and a trusted root for the system, harness, dependencies and guest launcher. Disable administrative access, debugging, dynamic code, host-controlled command overrides, swap, core dumps and writes to the executable or weight directories. Use guest-private temporary storage. The report authenticates the measured launch. Any component allowed to request arbitrary reports or inspect guest memory would defeat the intended assurance.
- Prepare the reference engine independently with [prepare_cpu.install](reward-separation/prepare_cpu.py) using the [three pinned assets](README.md#reproduce-the-public-qwen-edit). Provide identical `engine/` directories under the reviewer’s reference root and the guest root. Include the same sandbox tools. The guest recomputes runtime hashes before and after generation. The reviewer keeps an independently hashed GGUF for token checks.
- Install the reviewed `/usr/bin/snpguest` binary on the guest, reviewer and independent verifier. Use the same binary digest on each. Independently validate the current AMD trust root, chip endorsement, revocation status and platform patch level. Provision the reviewer and verifier with the approved `ark.pem`, `ask.pem` and `vcek.pem` in a private local directory, one certificate per file. Never take trust roots or reference measurements from the relay. The adapter pins these bytes, checks the chain with `verify certs` and runs `verify attestation` with the default signature and TCB checks.
- Maintain a trusted UTC clock on each verifier. At reference creation and each live evidence check, all three certificates must be valid at verification time. An expired endorsement blocks even a later report, export or audit of an earlier execution. Preserve the signed evidence. Endorsement renewal or a changed platform requires fresh approval for future runs.
- Pin a reviewed launch measurement as 96 lowercase hex characters, the exact guest policy as an integer, the approved 8-byte TCB as 16 lowercase hex characters in report byte order and the expected report version (2–5). The supported profile requires VMPL 0, unmasked VCEK, no debugging or migration and equal launch, reported, current and committed TCB values. A stale report, a different ticket or session key, missing endorsements, a failed verifier or a mismatched measurement prevents case release.
- Place the reviewer, authority and witness stores under separate administration. Authenticate their public keys out of band. Protect reviewer and witness state against rollback and retain checkpoints independently. Full simultaneous rollback or collusion is outside this guarantee. Export prior private exclusions with [export_history.py](export_history.py) before selecting a fresh release panel. A fresh key cannot restore spent observations.

### Prepare the reference engine

With the three digest-pinned assets in `assets/`, prepare the reviewer’s independent reference on an approved build machine. The command creates a new engine directory. Produce the measured guest copy from the same frozen inputs. The guest root must include `engine/q35.gguf`, `engine/live-stream` and `engine/libs/`. The host must have no write access to this tree.

~~~bash
umask 077
export REFERENCE_ROOT="$PWD/private/reference"
mkdir -p -m 700 "$REFERENCE_ROOT"
python3 -I -B - "$REFERENCE_ROOT" "$PWD/assets" <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, str(Path("reward-separation").resolve()))
from prepare_cpu import install
install(Path(sys.argv[1]) / "engine", Path(sys.argv[2]))
PY
~~~

### Provision each role

Use `python3 -I -B reward-separation/benchct_cli.py` as the command prefix from this directory. The examples below use a shell function for that prefix. Paths represent files local to the indicated role. Exchange only the named protocol messages. Never transfer a store, an SQLite database, an enrollment history or a private key. Use fresh directories and keep private outputs owner-only.

~~~bash
umask 077
mkdir -p -m 700 private
reward_benchct() { python3 -I -B reward-separation/benchct_cli.py "$@"; }

# Run one command per custodian. Save and independently authenticate the public keys.
reward_benchct init reviewer private/reviewer > reviewer-key.json
reward_benchct init authority private/authority > authority-key.json
reward_benchct init witness private/witness > witness-key.json

# Reviewer only. The values come from the approved deployment reference.
reward_benchct reference "$CERTS" "$MEASUREMENT" "$GUEST_POLICY" "$TCB" "$VERSION" > hardware.json
reward_benchct configure private/reviewer "$AUTHORITY_KEY" "$WITNESS_KEY" \
  --hardware hardware.json --reference "$REFERENCE_ROOT" --history "$EXCLUSIONS" > policy.json

# Each other custodian pins the signed policy using the authenticated reviewer public key.
reward_benchct enroll authority private/authority policy.json "$REVIEWER_KEY"
reward_benchct enroll witness private/witness policy.json "$REVIEWER_KEY"
~~~

The key variables contain the 64-character public key values, without JSON wrappers. Omit `--history` only if there are no earlier private exclusions. Omitting both `--hardware` and `--reference` selects the scripted profile. Never use that profile to make a release decision.

### Exchange messages

Run each command with the same prefix at the named role. Redirect its standard output to the named file. For the interactive guest, relay exactly one JSON line at a time as in the demo. This example uses a live skill comparison named `trial-01`. Add `--certs "$CERTS"` to each live `release`, `verify`, `report`, `export`, `audit` and `audit-all` command as shown. Any failed step blocks the decision. For an edit, supply one editor file and `--arm guided` or `--arm plain`. Repair uses the same two-file form as skill.

| Role | Command after the prefix | Output |
|---|---|---|
| Reviewer | `issue private/reviewer trial-01 skill incumbent.txt candidate.txt` | `ticket.json` |
| Authority | `register private/authority ticket.json` | `inputs.json` |
| Witness | `witness private/witness inputs.json` | `before.json` |
| Guest | `guest policy.json "$REVIEWER_KEY" ticket.json --root "$GUEST_ROOT"` | First line, `offer.json`. Keep this process alive. |
| Reviewer | `release private/reviewer trial-01 offer.json before.json --certs "$CERTS"` | `dispatch.json` |
| Guest | Feed the single dispatch line into the same process’s standard input. | Second line, `notice.json` |
| Authority | `append private/authority dispatch.json notice.json` | `results.json` |
| Witness | `witness private/witness results.json` | `after.json` |
| Guest | Feed the single checkpoint line into the same process’s standard input. | Final line, `delivery.json` |
| Reviewer | `verify private/reviewer trial-01 delivery.json --certs "$CERTS"` | Private decision |
| Reviewer | `report private/reviewer trial-01 --certs "$CERTS"` | Rechecked decision |
| Reviewer | `export private/reviewer trial-01 --certs "$CERTS"` | `proof.json` containing only the public proof |

At registration, give the auditor an authenticated copy of the reviewer’s `ticket.json` for the intended trial. Retain it independently. Taking the ticket from the submitted proof would let a different valid trial stand in for the requested one.

Generate `CHALLENGE` at the auditor with `python3 -I -c 'import secrets; print(secrets.token_hex(32))'`. Send it directly to the witness and obtain a fresh reply from `latest private/witness "$CHALLENGE"` as `latest.json`. The auditor uses the authenticated policy and reviewer key. Compare the signed artifact commitment, mode and arm with the intended experiment. The arm is `guided` or `plain` for an edit and `null` otherwise. Verify the whole log when completeness matters.

~~~bash
reward_benchct audit policy.json "$REVIEWER_KEY" proof.json latest.json "$CHALLENGE" --ticket ticket.json --certs "$CERTS"
reward_benchct audit-all policy.json "$REVIEWER_KEY" latest.json "$CHALLENGE" proofs/*.json --certs "$CERTS"
~~~

## Limits

The public verifier checks the guest and reviewer signatures, session, commitments and independently witnessed history. It cannot recompute the private score without the protected evidence. A valid certificate refers to a particular authorized execution. It does not establish that no other private computation ever occurred, or that the common grader is correct.

The registered input can remain unmatched after a crash. There is no separate aborted-run log, timeout reconciliation or crash recovery key. Lost results cannot be regenerated under the same authorization. If a result was logged but its certificate was withheld or lost, a full-log audit fails. A run that stops before logging a result contributes no result to that audit. Timing and traffic volume can still reveal information. Keep the private stores and one-use guest state confidential and treat unavailable evidence as grounds to withhold a decision.
