# Reward function experiments

The [reward-separation harness](reward-function/README.md) lives on the `research/reward-function` branch. Its code and tests run separately from the instruction-only plugin. **Automatic promotion is disabled.**

- [Run the review protocol](reward-function/reward-separation/README.md) to select cases, commit to an outcome and independently rescore complete traces.
- [Read the tested baseline](reward-function/reviewer-evaluation.md) for the 240-response development run, fixture comparisons and migration guidance.
- [Inspect the capture challenge](reward-function/audit/README.md) to see which changes the reviewer accepts, what a second execution can detect and where the remaining trust lies.

Keep operational ledgers, credentials, private case selections, traces and weights outside the checkout. The development evidence in this repository was prepared for public replay.
