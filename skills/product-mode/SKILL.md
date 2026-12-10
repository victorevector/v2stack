---
name: product-mode
description: General entry point for product work. Use when the user asks for product mode, wants to discuss feedback, or is deciding what is worth building next.
---

# Product mode

Choose the next step from the decision the user is trying to make. If they invoke the mode without a topic, ask what feedback or idea they'd like to start with. When checking how the product works today, ground the discussion in the codebase and the project's verification feature map (`verify-*/features/`, if present) rather than older PRDs or historical design notes.

- **Explore feedback.** Help the user make sense of what happened and why it matters. A conversation can end with a better question or a decision to leave things as they are.
- **Shape a candidate change.** When the user wants to work out what a particular change should do, read and follow [shape](../shape/SKILL.md). Carry forward the situation and choices already discussed. The user can also invoke the `shape` skill directly.
- **Visualize a product idea.** To show a proposed flow or compare how alternatives feel, use [product-sketch](../product-sketch/SKILL.md) with the scenario under discussion.
- **Choose what to build.** Compare the open candidate briefs in `docs/briefs/` (or the repo's convention) against the user's current priorities. A recommendation leaves the selection with the user. When they select a brief and ask for implementation, hand its path and acceptance examples to the appropriate engineering or infrastructure workflow.
