# Reward separation with reviewer-controlled cases

## Witnessed execution

The [BenchCT guide](benchct.md) covers the encrypted case handoff, SEV-SNP requirements, independent witness, signed result certificates and offline checks. Run `python3 -I -B reward-separation/benchct_demo.py` for a disposable scripted trial. A live trial requires an approved confidential guest. **Automatic promotion remains disabled.**

## Earlier two-role evaluation

The [results and challenge record](reviewer-evaluation.md) describe the checks executed on this machine. The [operating guide](reward-separation/README.md) covers the new handoff, role separation, recovery and migration. The working harness is in `reward-separation/`. **Automatic promotion is disabled.**

## Reproduce the offline tests

Run from the extracted kit root. The full suite uses Linux x86-64, Python 3.12 with `cryptography`, Node, SQLite, Bubblewrap, libseccomp and unprivileged user namespaces. The inner verifier runs historical tests, the execution tests, the new reviewer controls and a CLI demonstration. The roles test uses separate read-only harness mounts and private stores. Expect deliberate abort messages in negative controls.

```bash
sha256sum --quiet -c SHA256SUMS
python3 -B reward-separation/verify.py --parents
python3 -B roles.py
python3 -B check_migration.py
```

Run only the reviewer challenges using the following commands.

```bash
cd reward-separation
python3 -B -m unittest -v test_reviewer.Selection
python3 -B -m unittest -v test_reviewer.Rescoring
python3 -B -m unittest -v test_reviewer.Lifecycle
```

The old initial test failures in `logs/r1-initial.log` and `logs/r2-shape.log` record the findings before fixes. The full suite and the final control runs use the corrected code. Old material under `reward-separation/verification/` belongs to the previous implementation. The optional archived patch below only installs v2. Use the complete branch for witnessed runs.

## Reproduce the public Qwen edit

The included example uses published historical drafts and a neutral instruction. This one-host test discloses the completed edit's seed, receipts, output trace and public keys for replay. Never publish operational release selections, traces or private stores. The verifier uses the public test identifiers pinned in `replay_trial.py`. Independent enrollment requires authenticating the keys outside this package.

Use your own local directory containing the pinned `q35.gguf`, `llama.tar.gz` and `src.tar.gz`. Alternatively, `python3 -B get_assets.py` downloads the three public assets into `assets/` using curl and checks their digests. The download is optional and approximately 1.35 GB. The following replay commands need only the exact GGUF and space for a temporary copy. They never invoke the model or award new credit.

```bash
export ASSETS="$PWD/assets"
python3 -B replay_trial.py --weights "$ASSETS/q35.gguf"
python3 -B check_live.py --weights "$ASSETS/q35.gguf"
python3 -B reward-separation/verify.py --parents --weights "$ASSETS/q35.gguf"
```

To exercise a fresh CPU run with all three local assets and `/usr/bin/g++`, use the following command. This creates a separate private folder containing two builds, keys, logs and outputs. The helper orchestrates both roles for local testing. Real oversight should separate the two administrators and protect the reviewer ledger from rollback. A new run will use a fresh draw, keys and timestamps.

```bash
bash rehearse.sh "$ASSETS"
```

## Apply to an earlier tested copy

The full updated source is already included. The optional `reviewer.patch` applies from inside a clean copy of `reward-separation-tested/reward-separation/` from `reward-separation-tested.zip` with SHA-256 `e449633c6701c89e538cfc34fd6ce7934b3d5940eec94fa4fb4f7bd2065e9318`. The patch changes only the inner harness. The outer scripts from the earlier kit use an older protocol. Use the scripts in this kit for the new handoff.

```bash
patch --batch --fuzz=0 -p1 -i /absolute/path/to/reviewer.patch
sha256sum --quiet -c SHA256SUMS
```

## Preserve previously spent release observations

Close previous runs and keep the original ledgers intact. On each role’s own machine, supply any combination of prior SQLite ledgers and one-ID-per-line lists using repeated `--ledger` and `--history` arguments. The helper opens ledgers read-only and writes a new private file. It reads observation digests only. Keep the two stores and signing keys separate. If the two lists differ, share the digest lists confidentially and combine both with repeated `--history`. Use the same reviewed union as `--history` for evaluator initialization and reviewer enrollment. If no prior private observations exist, omit the option on both sides. Retain prior campaign labels and terminal status in their original records.

```bash
python3 -B export_history.py --ledger /path/to/old/ledger.sqlite --out local-ids.txt
python3 -B export_history.py --history local-ids.txt --history peer-ids.txt --out combined-ids.txt
```

The migration helper cannot recover omitted or deleted history. It transfers neither old authority nor live pending runs. A new enrollment uses protocol v2 and fresh stores.

## Compare the two public edit orders

If the earlier tested archive is available, the optional alignment check matches the editor, historical parent, rendered prompts and outputs by draft and presentation. It checks the original archive digest. Run the signed replay above for the full verification of this kit’s trace.

```bash
python3 -B compare_order.py /path/to/reward-separation-tested.zip
```
