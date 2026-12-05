# V² Stack

V² Stack, short for Victor Vector Stack, is my opinionated toolkit for building software with AI. It brings together the skills and workflows I use to take a rough idea through design, implementation, and verification.

## Install in Codex

Clone this repository and run the installer with Python 3.9 or newer. If you already have this checkout, pull the latest changes and run the installer there.

```sh
git clone https://github.com/victorevector/v2stack.git
cd v2stack
python3 scripts/install.py
```

The installer links all nine skills into `~/.agents/skills`. It migrates links from the original SWE, product, and infra libraries and preserves unrelated installations. Keep this checkout at the same path. To update, run these commands from the checkout.

```sh
git pull --ff-only
python3 scripts/install.py
```

## Use the stack

Start with `$v2stack` and describe the outcome you want. For example, `$v2stack People abandon setup halfway through. What should we change?` opens a product discussion. You can also invoke any mode or specialist directly.

| Mode | What it does | Supporting skills and tools |
| --- | --- | --- |
| [`$product-mode`](skills/product-mode/SKILL.md) | Explore feedback and decide what to build. You choose which agreed briefs go to implementation. | [`$shape`](skills/shape/SKILL.md), [`$product-sketch`](skills/product-sketch/SKILL.md) |
| [`$swe-mode`](skills/swe-mode/SKILL.md) | Investigate, fix, or change application behavior. Project-specific verification lives with the app. | [`$architect`](skills/architect/SKILL.md), [`$create-verification-skill`](skills/create-verification-skill/SKILL.md), [`$maintain-verification-skill`](skills/maintain-verification-skill/SKILL.md) |
| [`$infra-mode`](skills/infra-mode/SKILL.md) | Investigate deployments, restore service, and change infrastructure. | [OpenTofu automation](skills/infra-mode/references/opentofu-automation.md), [DigitalOcean hosting](skills/infra-mode/references/digitalocean-managed.md), [credential setup](skills/infra-mode/references/secrets-setup.md) |
