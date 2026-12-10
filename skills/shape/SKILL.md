---
name: shape
description: Shape a specific product or development-workflow change into an agreed brief with observable examples. Use for “let’s shape this.” During swe-mode or infra-mode, suggest shaping when plausible choices would materially change the outcome for a user or operator.
---

# Shape a change

When someone asks what an idea could look like, lead the first reply with one plausible experience from start to finish. Use the project's verification feature map (`verify-*/features/`, if present) and codebase to confirm how the product works today rather than trusting older design memos. Show what the person sees, what they do, and what the product handles for them. Show where your recommended approach costs them effort and where it pays off. A few sentences or a small sketch can be enough.

Whenever seeing the experience would make an open product decision easier, use [product-sketch](../product-sketch/SKILL.md) on your own initiative and show the sketch in that reply. Look for choices that turn on what someone notices, when they have to act, or what changes after their action. Use the scenario already in play and invite feedback on the choice the sketch reveals. Also sketch on request. When words make the decision just as clear, keep the conversation in prose.

When the starting point is feedback, ground the discussion in the moment that prompted it. What was the person trying to do, what happened, and how did they handle it? Use what they have already shared. A small adjustment, keeping the current behavior, or deferring can be a good outcome.

Invite a reaction to the choice most likely to change the experience. If two approaches are plausible, show how the same moment plays out under each and explain which you favor. Keep reported experience distinct from assumptions, especially when the person giving feedback is absent.

Follow the user's lead on whether to keep exploring or settle the change. Routine clarifications belong in the active engineering or infrastructure workflow. Once intended behavior is clear, leave module boundaries and interfaces to `architect` when needed.

## Capture the agreement

During exploration, keep the proposal in the conversation until the user has reacted to a direction and there is something worth capturing. If they ask for a brief up front, draft it there and then. Save the brief in the repo that owns the change, following its convention or using `docs/briefs/<change>.md`. Include enough context for a coding agent opening it without the chat.

- **Problem and value.** Who encounters it, what happens today, and why changing it is worthwhile.
- **Agreed behavior.** Describe the result in terms the user or operator can observe.
- **Scope.** Name the smallest useful change and any nearby case you agreed to defer.
- **Examples.** Give a concrete starting state, action through the real user or operator entry point, and expected observable result. Include a realistic failure, edge, or contrasting case when it would catch a plausible misreading.

Use the examples to check your understanding with the user. Mark a saved proposal as a draft while a material choice is open. Mark it agreed when the user endorses the behavior and scope, including agreement already given in the conversation. If they choose to drop the idea, delete any saved draft brief and close the discussion without manufacturing a build brief.

Brief files are temporary handoff contracts for open work—not permanent product documentation, and permanent docs should not link to them. Agreement makes a brief eligible for a future batch, and the user selects which briefs run. Close with the brief's path and its status. When the user selects a brief, pass that path to `swe-mode` or `infra-mode` with the requested action and use the examples as acceptance criteria; retire the brief when the implementing change ships so stale briefs do not linger in the repo.
