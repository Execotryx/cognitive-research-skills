# Cognitive Research

**Cognitive Research** packages one investigator and 29 reasoning methods as instruction-only skills. Give the investigator a subject and it chooses methods, checks the available evidence and reports what is still uncertain. Python is optional. The plugin needs no API key or MCP server.

| Where you want to investigate | How to start |
|---|---|
| Google Antigravity CLI (`agy`) | [Install the plugin from the checkout](#google-antigravity-cli), then start a session with `agy --agent research-investigator`. |
| Claude Code | [Install the Claude Code plugin](#claude-code), then delegate to its investigator or invoke the skill directly. |
| Desktop Codex | [Install from the GitHub marketplace](#desktop-codex), then select the plugin’s `research-investigator` skill. |
| ChatGPT Work | [Download the plugin ZIP](https://github.com/Execotryx/cognitive-research-skills/raw/refs/heads/main/dist/cognitive-research.zip) and follow the [workspace upload instructions](#chatgpt-work). |
| GitHub Copilot | [Install in Copilot CLI or VS Code](#github-copilot), then select the research investigator. |
| A delegated Codex session | [Open the checkout](#use-in-this-checkout) and ask Codex to delegate to `research_investigator`. |

## Install the plugin

### Google Antigravity CLI

From the root of the checkout containing [the Antigravity manifest](plugin.json), run:

```sh
agy plugin install .
agy plugin list --json
agy agents
```

The inventory should show `cognitive-research` enabled with 30 skills and one agent. In the project you want to investigate, start a session using your usual Antigravity authentication:

```sh
agy --agent research-investigator
```

> Use strong-inference. A job took 8 seconds with caching and batching off and 4 seconds with both on. What do those timings establish, and which measurements would separate the effects?

The investigator should identify the combined 2× speedup and propose measuring caching alone and batching alone. You can also ask an existing Antigravity session to delegate a question to `research-investigator`.

Verified with `agy` 1.5.29 in a clean profile outside the checkout. The CLI discovered all 30 skills and the named agent. A local test endpoint confirmed that the CLI sent the agent instructions and successfully read both the investigator and strong-inference skill files. The endpoint supplied scripted responses for this check.

The [Antigravity bundle](dist/cognitive-research-antigravity.zip) contains the native manifest, the agent and all 30 skills under the standard top-level `skills/` directory. To install from the ZIP, extract it and run `agy plugin install .` in the extracted directory. To check both distributions from the checkout, run:

```sh
agy plugin validate --strict .
agy plugin validate --strict dist/cognitive-research-antigravity.zip
```

Both reports should show 30 skills and one agent. See the [Antigravity plugin guide](https://antigravity.google/docs/build-plugins/).

### Claude Code

Run these commands in your terminal to install the plugin from the repository marketplace.

```sh
claude plugin marketplace add Execotryx/cognitive-research-skills
claude plugin install cognitive-research@research-skills
claude plugin details cognitive-research@research-skills
```

The inventory should list 30 skills and one agent. In a fresh Claude Code session in any project, try:

> Delegate to the cognitive-research:research-investigator agent. A job took 8 seconds with caching and batching off and 4 seconds with both on. Use only those timings. What can we conclude, and which measurement would distinguish the explanations?

To run the same procedure in the current conversation, enter `/cognitive-research:research-investigator` followed by your question. To run an individual method, use its slash command, such as `/cognitive-research:strong-inference`.

Verified with Claude Code 2.1.337 from outside the repository. A marketplace install exposed one agent and all 30 skills. A local test endpoint exercised delegation and confirmed that Claude sent both the subagent instructions and the preloaded investigator skill.

The [marketplace](.claude-plugin/marketplace.json) points to the existing `.agents` directory. Its [Claude Code subagent](.agents/agents/research-investigator.md) preloads the investigator skill and loads individual reasoning methods as needed. See the [Claude Code plugin manifest reference](https://code.claude.com/docs/en/plugins/manifest-reference) and [subagent guide](https://code.claude.com/docs/en/sub-agents).

### Desktop Codex

Using a recent Codex CLI under the same user configuration as your desktop client, run:

```sh
codex plugin marketplace add Execotryx/cognitive-research-skills --ref main
codex plugin add cognitive-research@research-skills
```

Open a new desktop Codex session. Select **Cognitive Research** from Plugins and ask it to use the **research-investigator** skill.

### ChatGPT Work

Download [cognitive-research.zip](https://github.com/Execotryx/cognitive-research-skills/raw/refs/heads/main/dist/cognitive-research.zip). In a workspace with plugin upload enabled, an authorized owner or administrator can open **Admin console → Plugins → Add → Upload plugin**. Install or enable **Cognitive Research** for the intended account. In a fresh Work chat, type `@`, select the plugin and use a prompt like this:

> Use the research investigator to determine what caused an offline search benchmark to fall from 8 s to 4 s when both caching and batching were enabled. Use only those timings. What measurement would distinguish the explanations?

A successful investigation identifies the joint speedup, leaves individual attribution open, and suggests measuring each optimization separately. Work performs the investigation in the current chat. The checkout below also provides a named Codex subagent for explicit delegation.

A local Codex installation covers the local client. Cloud Work requires the plugin to be available to that account or workspace. Upload access depends on the plan and workspace permissions. See [OpenAI's plugin installation and upload guidance](https://help.openai.com/en/articles/20001256-plugins-in-chatgpt).

### What has been verified

For version **1.0.0**, the Codex CLI installed the plugin from this GitHub marketplace. Codex discovered all 30 enabled skills outside the checkout, including `cognitive-research:research-investigator`. The packaged manifest and skill files matched the download ZIP byte for byte. End-to-end invocation in the desktop UI and in a hosted ChatGPT Work workspace remains unverified.

### GitHub Copilot

Run these commands in your terminal to install the plugin in Copilot CLI from the repository marketplace.

```sh
copilot plugin marketplace add Execotryx/cognitive-research-skills
copilot plugin install cognitive-research@research-skills
copilot skill list
```

From the project you want to investigate, start a session with the named agent:

```sh
copilot --agent cognitive-research:research-investigator
```

> A job took 8 seconds with caching and batching off and 4 seconds with both on. Use only those timings. Which effect can you measure, and which experiment would separate the two causes?

The investigator should identify the combined 2× speedup, explain the limits on individual attribution, and propose the caching-only and batching-only measurements. In an existing Copilot CLI session, use `/agent` to select the investigator.

For **VS Code** with the Copilot harness, clone the repository:

```sh
git clone https://github.com/Execotryx/cognitive-research-skills.git
```

Run **Chat: Install Plugin from Source** in the Command Palette and enter the absolute path to the checkout’s `.agents` directory. Open a fresh Copilot chat in your target project, select **research-investigator** from the agent picker, and use the sample prompt above.

Verified with Copilot CLI 1.0.124 from outside the repository. A marketplace install exposed 30 enabled skills and one user-selectable plugin agent. A local test endpoint confirmed that the CLI sent the selected investigator’s instructions. The VS Code installation steps follow its published plugin guide and have not been exercised in the editor.

The [Copilot marketplace](.github/plugin/marketplace.json) installs the [Agent Plugins 1.0 manifest](.agents/plugin.json) alongside the shared skills. The [custom agent](.agents/com.github.copilot/agents/research-investigator.agent.md) loads the investigator skill by name. See the [Copilot CLI plugin reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference) and [VS Code plugin guide](https://code.visualstudio.com/docs/agent-customization/agent-plugins).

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

## Use the delegated Codex agent in other projects

Choose project scope for one target repository or user scope for all your local projects. In the table, `~` is your user home directory (on Windows, `$HOME` in PowerShell). For the user agent directory, substitute your configured `CODEX_HOME` for `~/.codex` if you use a custom location.

| Copy from this checkout | One target repository | All local projects |
|---|---|---|
| `.codex/agents/research_investigator.toml` | `<repo>/.codex/agents/research_investigator.toml` | `~/.codex/agents/research_investigator.toml` |
| All 30 skill directories (investigator + methods) **inside** `.agents/skills/` | `<repo>/.agents/skills/<method>/SKILL.md` | `~/.agents/skills/<method>/SKILL.md` |

1. Create the destination directories if needed. Copy the agent file and each method folder into its indicated destination, preserving the skill folder names. In a file manager, enable hidden files to see the dot-prefixed source directories.
2. Preserve existing agents and skills. If a same-named item exists, compare its contents before replacing it. A single copy per scope avoids duplicate names in the picker.
3. Open a fresh Codex session in the target project. Use `/skills` to find `strong-inference`, then try the delegation prompt above. If skills appear but delegation fails, check that the TOML is in the **agents** directory for the same scope and that the parent session has subagents enabled.
4. To update a checkout installation, run `git pull --ff-only` there. For copied installations, then repeat the copy and check for method renames or removals in the diff. To uninstall a copied installation, remove the agent file and the individual skill folders you copied. Other installed skills can share the parent directory.

## Automatic upload ZIP builds

The [Package plugin workflow](.github/workflows/package-plugin.yml) builds both ZIPs on branch pushes and merges. It validates the ChatGPT Work listing metadata, compares the packaged skills byte for byte, and commits changed archives to `dist/` on the same branch. The workflow needs permission to write repository contents and push that commit under the branch's rules.

Edit shared skills in `.agents/skills/`. Mirror additions, edits and removals into the top-level `skills/` directory before committing (for example, `rsync -a --delete .agents/skills/ skills/` from the checkout root). The build rejects any difference between the two committed trees.

Version **1.0.1** fixes the missing `interface.longDescription` in the 1.0.0 upload ZIP. If you received that validation error, download a fresh ZIP from the link above.

To build both ZIPs locally, commit the source changes first, then run the following command with Python 3 and a Git version that supports `git archive --mtime`:

```sh
python scripts/build_plugin.py
```

## Coverage and design

The skills plan maps every method to its directory and expected result. The investigator plan includes routing criteria and example investigations.

- [Method inventory and implementation plan](docs/skills-plan.md)
- [Investigator plan](docs/investigator-plan.md)
- [Agent definition](.codex/agents/research_investigator.toml)
- [All skill files](.agents/skills)

Codex reference: [Skill discovery and invocation](https://developers.openai.com/codex/skills/) · [Custom agent configuration and delegation](https://developers.openai.com/codex/subagents/).
