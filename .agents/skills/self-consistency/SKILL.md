---
name: self-consistency
description: "Use self-consistency when independently obtained answers can be normalized and compared."
---

1. Set a small sample budget and a rule for equivalent final answers. Obtain separate samples without exposing earlier answers when the host supports this.
2. Tally normalized answers and identify shared assumptions that may correlate the samples. If only one context is available, label the comparison as a single-context approximation.
3. Check the leading answer independently. Report disagreement or ties when the check cannot resolve them.
