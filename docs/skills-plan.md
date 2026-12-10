# Reasoning skills implementation plan

Source: *Beyond Bisociation and Trisociation: Reusable Reasoning Methods for AI Agents and Harnesses* (supplied research, December 2026). Implement its named methods, including the two starting heuristics and the distinct methods grouped under shared headings. The table identifies what successful application produces. These are instruction-level adaptations. A search pattern described in prose does not supply a search engine or establish its benchmark performance.

| Method in the research | Skill directory | Observable result |
|---|---|---|
| Bisociation | `bisociation` | One implication at the intersection of two frames |
| Trisociation | `trisociation` | A synthesis whose three inputs each change the result |
| Cross-frame synthesis | `cross-frame-synthesis` | Reframed problem and a consequence to check |
| Structure mapping, cross-domain and distance-controlled analogy | `structure-mapping` | Relational transfer with a target-domain boundary |
| Analogical prompting | `analogical-prompting` | A reusable exemplar principle checked on the target |
| Conceptual integration / blending | `conceptual-blending` | An emergent property with a feasibility check |
| Mednick-style remote association | `remote-association` | A bridge between distant associations and a use |
| Random connection / forced association | `random-connection` | A useful change prompted by an unrelated cue |
| Morphological analysis / exploration | `morphological-analysis` | Feasible configurations and the scope sampled |
| SCAMPER | `scamper` | Concrete transformations of an existing design |
| Schema violation | `schema-violation` | A reversible assumption and a feasible alternative |
| TRIZ / contradiction resolution | `triz` | A mechanism and tests for both sides of the conflict |
| Concept–Knowledge theory | `concept-knowledge` | A concept partition and the knowledge needed to decide it |
| Geneplore / generate–explore–evaluate cycling | `geneplore` | A selected interpretation of a preinventive structure |
| Osborn–Parnes Creative Problem Solving | `creative-problem-solving` | A reframed challenge, selected idea and adoption test |
| Abduction | `abduction` | Possible mechanisms for an anomaly and predictions |
| Multiple working hypotheses | `multiple-working-hypotheses` | Live rivals with evidence for and against each |
| Strong inference | `strong-inference` | A discriminating test and conditional update |
| Model-based reasoning | `model-based-reasoning` | A simplified model, prediction and mismatch check |
| Tree of Thoughts | `tree-of-thoughts` | A checked candidate reached by branching and backtracking |
| Graph of Thoughts | `graph-of-thoughts` | A checked merge with traceable parent contributions |
| Self-consistency | `self-consistency` | Comparable answers, agreement and a correctness check |
| Population reasoning / independent branches | `population-reasoning` | Distinct mechanism families, including viable minorities |
| ReAct / epistemic action | `react-inquiry` | An actual observation that changes the next action |
| Reflexion | `reflexion` | A feedback-based lesson tested on a later attempt |
| Self-Refine | `self-refine` | A targeted revision checked against a criterion |
| Multi-agent debate | `multi-agent-debate` | Evidence-adjudicated disagreement with independence labeled |
| Language Agent Tree Search (LATS) | `language-agent-tree-search` | A bounded action search with feedback and backed-up values |
| Externalized search and verification | `external-verification` | A claim tied to a source, executed check or unresolved gap |

The report's *structured analogy transfer*, *morphological exploration*, *generate–explore–evaluate cycling* and *contradiction resolution* map to the corresponding rows above. Compose *competing-hypothesis reasoning* from multiple working hypotheses and strong inference. Couple external verification to ReAct or a search method when an investigation needs new evidence. Generic operations mentioned as comparisons or implementation details (such as greedy decoding, deduction and beam pruning) belong in the relevant workflow when applicable.

## Implementation and acceptance

1. Ship one file per method at `.agents/skills/<name>/SKILL.md`. Use Codex frontmatter with a unique name and a trigger description. Write a short imperative procedure, its expected result and a method-specific check.
2. Keep Python optional. Use bounded, reproducible calculations for enumeration, model predictions or checking when they add evidence. Ship no runtime dependencies or model-specific settings.
3. Compare the directory inventory with the table, parse every frontmatter, and check discovery with the available local Codex client. Exercise contrasting prompts covering investigation, design and insufficient evidence.
4. Commit the skills as one checkpoint. Plan and implement the investigator in separate later checkpoints. Finish with installation and invocation instructions.
