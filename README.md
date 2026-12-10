# V² Stack

V² Stack, short for Victor Vector Stack, is my opinionated toolkit for building software with AI. It brings together the skills and workflows I use to take a rough idea through design, implementation, and verification.

## Install the skills

Clone this repository and run the installer with Python 3.9 or newer. If you already have this checkout, pull the latest changes and run the installer there.

```sh
git clone https://github.com/victorevector/v2stack.git
cd v2stack
python3 scripts/install.py --harness all
```

Use `--harness all` for every harness below, or pass `--harness` once per harness you use. Running the installer without arguments selects Codex. Use `--skills-dir PATH` on its own to install into a custom directory.

| Harness | Value for `--harness` | User skills directory | Start the stack |
| --- | --- | --- | --- |
| [Codex](https://developers.openai.com/api/reference/cli#installation) | `codex` | `~/.agents/skills` | `$v2stack` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `claude` | `~/.claude/skills` | `/v2stack` |
| [Google Antigravity](https://antigravity.google/docs/skills/) (App, CLI, and IDE) | `antigravity` | `~/.gemini/config/skills` | `/v2stack` in the App or CLI, or ask to use `v2stack` |
| [Gemini CLI](https://geminicli.com/docs/cli/skills/) | `gemini` | `~/.gemini/skills` | Ask to use `v2stack` |

Codex, Claude Code, and Gemini CLI use links to this checkout. Antigravity gets regular skill folders so its scanner can discover them. The installer migrates recognized links from the original libraries and preserves unrelated skills and local edits to installed copies. Keep the checkout at the same path for linked skills. To update, run `git pull --ff-only` there and rerun the same installer command. Start a new harness session to see the skills.

## Use the stack

Invoke `v2stack` and describe the outcome you want. For example, ask “People abandon setup halfway through. What should we change?” to open a product discussion. You can also invoke any mode or specialist directly.

| Mode | What it does | Supporting skills and tools |
| --- | --- | --- |
| [`$product-mode`](skills/product-mode/SKILL.md) | Explore feedback and decide what to build. You choose which agreed briefs go to implementation. | [`$shape`](skills/shape/SKILL.md), [`$product-sketch`](skills/product-sketch/SKILL.md) |
| [`$swe-mode`](skills/swe-mode/SKILL.md) | Investigate, fix, or change application behavior. Project-specific verification and living feature maps live with the app. | [`$architect`](skills/architect/SKILL.md), [`$create-verification-skill`](skills/create-verification-skill/SKILL.md), [`$maintain-verification-skill`](skills/maintain-verification-skill/SKILL.md) |
| [`$infra-mode`](skills/infra-mode/SKILL.md) | Investigate deployments, restore service, and change infrastructure. | [OpenTofu automation](skills/infra-mode/references/opentofu-automation.md), [DigitalOcean hosting](skills/infra-mode/references/digitalocean-managed.md), [credential setup](skills/infra-mode/references/secrets-setup.md) |
