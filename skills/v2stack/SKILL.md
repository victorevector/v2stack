---
name: v2stack
description: Entry point for V² Stack. Route a software project request to the installed product, software engineering, or infrastructure mode based on the outcome the user wants.
---

# V² Stack

Choose the mode that owns the user's next requested outcome. Honor a mode the user explicitly chose. If the outcome is unclear from the request and conversation, ask what they'd like to accomplish.

| What the user wants | Mode to follow |
| --- | --- |
| Decide what is worth building or how a proposed experience should work | [`product-mode`](../product-mode/SKILL.md) |
| Understand, fix, or change application code or behavior | [`swe-mode`](../swe-mode/SKILL.md) |
| Investigate or operate a deployed environment, or change infrastructure or the release process | [`infra-mode`](../infra-mode/SKILL.md) |

For example, “Which customers would benefit most from early access?” is a product decision. “Why did the rollout stall?” calls for infrastructure investigation. “Fix the crash when I open the new version” calls for software engineering.

Read the selected mode's linked instructions and follow them in this conversation. Carry forward the request, constraints, and any brief or evidence already supplied. If the link is missing in a partial installation, look up the mode in the session's skill list. If it is missing there too, point the user to the stack's installer.

For work spanning modes, start with the first requested outcome and hand the result to the next mode when the user has asked for that work. In particular, an agreed product brief is ready for the user to select for implementation. A request to diagnose a deployment authorizes investigation only.
