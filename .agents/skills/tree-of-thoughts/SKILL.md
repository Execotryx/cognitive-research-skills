---
name: tree-of-thoughts
description: "Use Tree of Thoughts for problems with several partial solutions, cheap checks and a need to backtrack."
---

1. Define a partial state, allowed extension, success check and expansion budget. Start from distinct candidate moves.
2. Expand promising states, compare them against the constraints and keep a viable alternative when the evaluator is uncertain. Backtrack when a branch fails.
3. Return the best complete candidate that passes the success check, or the best partial result with its missing check.
