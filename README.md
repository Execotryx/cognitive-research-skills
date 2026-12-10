# Cognitive Research Skills for Codex

Give `research_investigator` a subject and it selects from 29 short reasoning skills. Each skill is a single Markdown file. The investigator can use evidence and tools available in its parent session, including Python when a calculation helps. The package itself has no Python dependency.

## Use in this checkout

Use a local Codex client that supports standalone custom-agent TOML files and project skills. With Git and an authenticated Codex CLI installed, run these commands in Terminal or PowerShell:

```sh
git clone https://github.com/Execotryx/cognitive-research-skills.git
cd cognitive-research-skills
codex
```

If you already have the checkout, open Codex in its root. Review and trust the project when Codex prompts you. The checkout supplies the agent under `.codex/agents/` and the methods under `.agents/skills/`.

Paste this prompt into Codex:

> Delegate to research_investigator and wait for its findings. Investigate which optimization helped. A job took 8 seconds with caching and batching both off and 4 seconds with both on. Use only those readings. Name the skills you used and the next measurement that would distinguish the explanations.

The two timings establish the observed difference between configurations. Individual attribution requires additional measurements, such as caching-only and batching-only on the same workload. Use `/subagents` in the CLI to inspect the delegated session. For another subject, replace the benchmark and its constraints in the prompt.

To use a skill directly, type `$` to open the skill picker or try this in the Codex chat:

> Use $triz to investigate whether an offline notes app can keep search results fresh while limiting background indexing on battery power.

## Make the package available in other projects

Choose project scope for one target repository or user scope for all your local projects. In the table, `~` is your user home directory (on Windows, `$HOME` in PowerShell). For the user agent directory, substitute your configured `CODEX_HOME` for `~/.codex` if you use a custom location.

| Copy from this checkout | One target repository | All local projects |
|---|---|---|
| `.codex/agents/research_investigator.toml` | `<repo>/.codex/agents/research_investigator.toml` | `~/.codex/agents/research_investigator.toml` |
| All 29 method directories **inside** `.agents/skills/` | `<repo>/.agents/skills/<method>/SKILL.md` | `~/.agents/skills/<method>/SKILL.md` |

1. Create the destination directories if needed. Copy the agent file and each method folder into its indicated destination, preserving the method folder names. In a file manager, enable hidden files to see the dot-prefixed source directories.
2. Preserve existing agents and skills. If a same-named item exists, compare its contents before replacing it. A single copy per scope avoids duplicate names in the picker.
3. Open a fresh Codex session in the target project. Use `/skills` to find `strong-inference`, then try the delegation prompt above. If skills appear but delegation fails, check that the TOML is in the **agents** directory for the same scope and that the parent session has subagents enabled.
4. To update a checkout installation, run `git pull --ff-only` there. For copied installations, then repeat the copy and check for method renames or removals in the diff. To uninstall a copied installation, remove the agent file and the individual method folders you copied. Other installed skills can share the parent directory.

## Coverage and design

The skills plan maps every method to its directory and expected result. The investigator plan includes routing criteria and example investigations.

- [Method inventory and implementation plan](docs/skills-plan.md)
- [Investigator plan](docs/investigator-plan.md)
- [Agent definition](.codex/agents/research_investigator.toml)
- [All skill files](.agents/skills)

Codex reference: [Skill discovery and invocation](https://developers.openai.com/codex/skills/) · [Custom agent configuration and delegation](https://developers.openai.com/codex/subagents/).
