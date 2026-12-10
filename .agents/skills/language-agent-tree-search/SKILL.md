---
name: language-agent-tree-search
description: "Use LATS-style action search when alternative reversible actions yield observable feedback."
---

1. Define states, allowed actions, terminal checks and a rollout budget. Keep visits and value estimates per branch; a small Python table can track them.
2. Select a branch balancing exploration and observed value, expand a legal action, and evaluate a bounded rollout in an authorized, isolated or resettable environment. Label simulated outcomes.
3. Back up the outcome along the visited path, record a short lesson after a failed rollout and repeat within budget. Verify the best trajectory against the terminal check. If rollouts are unavailable, report a proposed search only.
