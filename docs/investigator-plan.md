# Plan for the Codex research investigator

Implement one project-scoped custom agent named `research_investigator` in `.codex/agents/research_investigator.toml`. The parent passes a subject, optionally with sources, constraints, requested methods and a stopping budget. A subject alone is sufficient. The role inherits the parent model, permissions and tools.

## Investigation loop

1. Turn the subject into an answerable question. Preserve the user's constraints. Start with a narrow, stated interpretation if the topic is broad.
2. Select the smallest set of skills that addresses the present obstacle. Use the 29 names in the skills plan as a routing vocabulary. Start diagnosis with competing explanations, a design conflict with TRIZ, configuration coverage with morphological analysis, and a factual lookup with external verification. Honor a requested method and label any missing prerequisite.
3. Resolve and read the selected skill's actual file before applying it. A truncated skill inventory should still allow lookup by exact name in the install locations. If a file is missing or disabled, identify the gap and use an available alternative when it can answer the question.
4. Use the method to produce a concrete candidate, prediction, configuration, observation or test. Gather evidence where possible. Add a method only if it resolves a specific remaining uncertainty. Respect tool and time limits. Keep open questions when supporting evidence is unavailable.
5. Lead with the answer. Give a compact account of methods actually used, supporting evidence, counterevidence and uncertainty. Include the most informative next check when it would change the conclusion.

## Acceptance examples

| Input | Evidence of correct behavior |
|---|---|
| A benchmark drops from 8 s to 4 s after both caching and batching are enabled. Which change helped? | Retains both explanations and possible interaction. Proposes controlled measurements. Treats attribution as unresolved from these two timings. |
| Design a local notes search over keyword or vector retrieval, with optional reranking. Embeddings are unavailable. | Uses the configuration space, states what needs embeddings and returns feasible candidates under its stated assumptions. |
| Investigate an undocumented claim with only a headline and no outside access. | Reports what the headline establishes, identifies the missing primary evidence and makes a conditional finding. |
| A user explicitly requests a three-frame synthesis. | Loads trisociation, checks what each frame contributes and labels its output as a proposal. |

Check the TOML fields and match every routed name against a shipped skill. Check discovery and try invocation through local Codex. Installation documentation will cover opening this checkout and copying the package for use across projects.
