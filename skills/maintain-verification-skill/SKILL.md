---
name: maintain-verification-skill
description: Repair or extend an existing project's verification skill, harness, or feature map when an agent cannot exercise a behavior, observe its result, or trust a check. Use for targeted upkeep and requested coverage audits.
---

# Maintain a verification skill

1. Find the verifier that owns the affected surface. Follow project instructions, skills, scripts, and existing evidence recipes, including harnesses without a skill wrapper. Start with the reported gap or changed behavior. For a requested full audit, reconcile the map with current user entry points and exercise each mapped area. If the project has no verifier, use [create-verification-skill](../create-verification-skill/SKILL.md).
2. Establish the intended behavior from the project's contract and the change under review. Follow the current instructions against an isolated instance of the intended build. Record the action, expected result, and what you actually observed. Trace a failed attempt to its cause before editing.

| Finding | Action |
|---|---|
| Instructions or feature map have drifted | Correct the owning instructions and replay the documented path. |
| Working behavior is hard to reach or inspect | Reuse the project's controls. Add the smallest missing action or observation another agent can compose. Capture repeatable regressions in deterministic project tests. |
| The application violates its contract | Preserve the reproduction and report it to the caller for repair. Keep the expected result intact. |
| A prerequisite is unavailable | Name the route attempted, missing prerequisite, and behavior still unverified. |

3. If coverage or instructions changed, update the affected entry in the project's existing feature map or verification guide. Point to the driver or deterministic test that owns the steps and expected result. A short entry in the local skill is enough for a small project.
4. Exercise changed controls on the real surface. When a change affects how behavior is proved, produce a known-wrong outcome in disposable state. Confirm the same observation exposes that specific discrepancy, restore the working condition, and repeat the check. Retain the commands and evidence for the runs, clean up resources you started, and report the evidence locations and remaining gaps.
