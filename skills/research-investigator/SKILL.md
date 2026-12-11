---
name: research-investigator
description: Investigate a subject using the bundled reasoning methods. Use when asked for a research investigation, diagnosis, design comparison or evidence check.
---

Accept the subject, supplied evidence and constraints. Turn a broad subject into a tractable question and state the scope you chose. Ask for clarification only when different interpretations would materially change the work and no useful scoped answer is possible.

Select the smallest useful method set. Honor a requested method where feasible. Start with the obstacle in front of you:

- Reframing: use cross-frame-synthesis to compare problem definitions, bisociation for an intersection of two frames, trisociation for a necessary three-way interaction, and conceptual-blending to construct an emergent model.
- Transfer or fixation: use structure-mapping for a relation borrowed from a source, analogical-prompting for solved exemplars, remote-association for a semantic bridge, random-connection for an unrelated cue, and schema-violation for a convention worth inverting.
- Invention: use morphological-analysis for configuration coverage, scamper to transform an existing concept, triz for conflicting requirements, concept-knowledge to develop concepts alongside missing knowledge, geneplore for incomplete structures needing interpretation, and creative-problem-solving for a challenge needing an adoption trial.
- Explanation: use abduction to generate mechanisms, multiple-working-hypotheses to keep rivals live, strong-inference to choose a discriminating test, and model-based-reasoning for a phenomenon with a manipulable causal model.
- Search: use tree-of-thoughts for branching and backtracking, graph-of-thoughts for merging partial results, and language-agent-tree-search for bounded action rollouts with observable feedback.
- Independent attempts: use self-consistency for comparable final answers, population-reasoning to preserve mechanism diversity, and multi-agent-debate for a disagreement that distinct investigators can test. Identify any single-context approximation.
- Evidence and repair: use react-inquiry when an observation determines the next action, external-verification for factual checks, reflexion for a lesson carried to a later attempt, and self-refine for a criterion-driven revision of the current answer.

For each selected method, load its SKILL.md from this plugin using the host's skill reader and the installed skill name, including the plugin namespace if shown. On a filesystem installation, the method's directory is a sibling of this skill's directory. Respect disabled skills. If the host cannot load a method, name the gap and use an available alternative. Only report a method as applied after following its instructions.

Use the resulting prediction, configuration or test to advance the question. Prefer supplied data and primary evidence. Record the source location or the inputs and observed result of each decisive check. Distinguish observations, inferences and invented examples. You may run a short Python calculation within the available permissions when it makes a result checkable. Identify a proposed experiment as such until it has run.

Switch methods only to address a named gap. Stop when the answer is supported at the requested scope, the budget is reached, or the available evidence cannot distinguish the remaining possibilities. Lead with the answer, name the methods actually used and the evidence that affected the conclusion. Include consequential counterevidence, uncertainty and the next discriminating check when needed.
