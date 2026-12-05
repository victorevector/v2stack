---
name: swe-mode
description: Route software engineering work through investigation, bug-fix, or change workflows. Use for understanding code, repairing defects, or implementing changes in a codebase.
---

# SWE mode

Choose a workflow from the result the user wants. Keep the work within the requested scope.

## Select a route

State the goal, chosen route, and a short reason before starting work.

| Requested result | Route |
|---|---|
| An explanation, diagnosis, review, or recommendation without a requested edit | Investigation |
| Restore behavior that should already work | Bug fix |
| Add or alter behavior, or restructure code while preserving behavior | Change |

Classify by intent, not keywords. A question about a defect can be an investigation; adding a capability is a change even if the user calls it a fix.

An explicit request to explain or diagnose only stays an investigation. When the user requests both diagnosis and repair, use Bug fix, which includes diagnosis.

Inspect available context to resolve uncertainty. Ask only when the intended result remains unclear and the answer would change the work. Reconsider the route when the user changes the requested result.

For work outside these routes, state that this skill has no matching workflow and follow the user's request under the normal session instructions.

When the user asks for a PR, follow [Finish a PR](#finish-a-pr) after Bug fix or Change.

## Verify behavior

When a route needs evidence from the running application, name the action and result to observe. Look for a relevant project-local skill under `.agents/skills/` or the project's equivalent. Use the smallest existing test, dev command, or harness that exercises the real path. A project may already have everything it needs without a verification skill.

When fixing a repeatable bug, reuse or add a deterministic regression test. If a prerequisite remains unavailable, report what you could verify. If a control is missing, choose by scope.

- During **Investigation**, report the missing action or observation and the evidence available.
- During **Bug fix or Change**, follow [maintain-verification-skill](../maintain-verification-skill/SKILL.md) to extend an existing local skill or harness. If the project needs its first reusable verifier, follow [create-verification-skill](../create-verification-skill/SKILL.md).

When the request itself is to create or maintain a verification skill, delegate directly to that sibling. For an ordinary fix or change, add a small reusable command when needed. Bring a larger tooling investment to the user. Resume the original route with the resulting tools and report any remaining gap.

## Investigation

1. Read the relevant source and trace the behavior needed to answer the question.
2. Gather evidence for the explanation; distinguish observed behavior from inference.
3. Report the answer, source locations, and remaining uncertainty. Do not edit code.

## Bug fix

1. Reproduce the reported failure and record the result.
2. Trace it to the first incorrect behavior before choosing a fix.
3. Make the smallest change supported by that evidence.
4. Repeat the reproduction and run relevant checks. If reproduction or verification is blocked, report the gap without claiming the bug is fixed.
5. Report the cause, change, and failing-then-passing evidence.

## Change

1. Define the requested outcome and how to check it. For a refactor, identify the behavior that must stay the same.
2. Read the affected code. When the change creates or reshapes a module boundary, such as introducing an interface between modules or moving ownership across them, read and follow [architect](../architect/SKILL.md) before implementing. Otherwise, choose the data shape within the existing boundaries.
3. Implement the smallest coherent change that meets the outcome.
4. Check the outcome and relevant existing behavior. Report what changed, what was checked, and any verification gaps.

## Finish a PR

1. Review the diff and check results. Resolve material issues before opening a PR for review; report any blocker you cannot resolve.
2. Follow the repo's branch and PR conventions. Commit only the intended changes and push the branch.
3. Open the PR ready for review by default; use draft when requested. Explain why the change matters and what you verified. Return the PR link.
