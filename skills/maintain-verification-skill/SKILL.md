---
name: maintain-verification-skill
description: Keep a project's verification skill, harness, and living feature map honest against the real codebase and running app. Use for targeted mid-task upkeep when a check or behavior changes, or for a full feature-map and verification audit.
---

# Maintain a verification skill

A feature map rots the moment the app changes. Keep the project's local verification skill (`verify-<project>/`) and its `features/` map accurate through two modes: **targeted upkeep** during active engineering work, and a **full audit** that reconciles every feature against source code and a live run.

## Locate the target

Find the project-local verification skill (`verify-*/SKILL.md` under `.agents/skills/`, `.claude/skills/`, `.gemini/skills/`, `.cursor/skills/`, or the repo's convention) along with its `features/` map and any linked harness or verification guide. If multiple verifiers own different surfaces, pick the one owning the affected surface (or ask which to audit). If no verifier exists, switch to [create-verification-skill](../create-verification-skill/SKILL.md) instead of inventing one ad hoc.

## Triage rules

Apply the same classification in both modes:

| Finding | Action |
|---|---|
| Instructions or feature map have drifted (wrong, stale, or missing user-POV behavior, entry point, or prerequisite) | Fix the owning entry in `SKILL.md`, `features/README.md`, or `features/<feature>.md` and replay the documented path. |
| Working behavior cannot be reached or observed reliably (harness gap) | Reuse project controls; add the smallest missing action, observation, or deterministic test, document executable helpers, and re-drive it live. |
| The application violates intended behavior (product regression) | Preserve the reproduction and evidence, and report it to the user or calling workflow for repair. Keep the expected behavior intact—never weaken assertions or paper over broken behavior in the map. |
| A prerequisite is unavailable (auth, physical device, external credential, OS entitlement) | Record `verified-unreachable` with the route attempted, missing prerequisite, and unverified behavior. If the feature file omitted that standing prerequisite, document it under `Gotchas and gaps`. |

## Targeted upkeep (mid-task)

Use this when fixing or extending verification for a specific bug, change, or missing control:

1. Establish intended behavior from the project's contract and the change under review. Run `doctor` and follow the existing instructions against an isolated instance of the intended build. Record the action, expected result, and observed result; trace failures to their cause before editing.
2. Apply the triage table above. Update the affected file in `features/` (and `features/README.md` if a user-facing feature was added, split, or retired) following [the feature map reference](../create-verification-skill/references/feature-map.md). Point to the driver or deterministic test that owns the steps and observable result.
3. Re-drive changed controls on the real surface. When a change affects how behavior is proved, run a **negative control** in disposable state: introduce a known, reversible fault, confirm the same observation exposes that discrepancy, restore the working condition, and rerun to pass. Verify evidence survives cleanup, clean up resources you started, and report evidence locations and remaining gaps.

## Full audit (feature-map upkeep pass)

Use this when asked to audit the verification skill or feature map, or as periodic upkeep after several changes have landed.

**Edit scope:** Only edit the verification skill's own directory (`SKILL.md`, `features/`, and harness helpers it owns—plus cleaning up stale duplicate entries if migrating a legacy verification guide into `features/`). **Never edit product code during an audit.**

**Outcomes:** End every full audit by stating one outcome:

- **clean** — every mapped feature received source and live coverage; nothing worth shipping (no branch or PR).
- **changed** — one focused change/PR ships proven doc, feature-map, or harness corrections.
- **blocked** — coverage could not finish or a proven fix could not land safely; state the exact blocker and remaining unverified scope.

### Audit pass

1. **Index hygiene.** Read `features/README.md` and list all sibling files under `features/`. Fix missing, extra, duplicate, or dead links, and strip references to retired briefs or removed surfaces. If an existing verifier does not yet have a `features/` directory, structure its current user-facing behaviors into `features/` using [the feature map reference](../create-verification-skill/references/feature-map.md).
2. **Source wave.** Verify every feature file against the real codebase. When your harness supports subagents, launch one read-only subagent per feature file concurrently; otherwise inspect each feature systematically from source. Each reader answers from code alone: *how does this user-facing feature work today?* Return: user-POV summary, concrete source entry points, likely map drift with file/symbol citations (or none), and one concise live-verification recipe. Readers never drive the app and never edit files.
3. **Reconcile and sweep recent churn.** Merge overlapping live recipes into as few app states as practical, and spot-check cited drift without re-proving clean claims. Sweep recent git history (changes since the map was last updated) and current user entry points (routes, screens, tabs, CLI commands, APIs) for **new or materially changed user-facing features missing from the map**—require a concrete source path before calling a surface missing.
4. **Live pass.** Required even when source looks clean. Follow the verification skill's own launch model and exercise every mapped feature at least once while holding three invariants throughout:
   - **Health before driving:** run `doctor` before the first drive, on each fresh isolated session, and after any failed drive. When `doctor` cannot see a failure (such as wedged UI state on a healthy process), reset to a known state or relaunch. If `doctor` fails due to skill drift, fix it under edit scope and retry once before calling the pass `blocked`.
   - **Evidence survives cleanup:** verify captured proof exists at its named location after teardown rather than assuming it survived.
   - **No leaked residue:** clean up failed iterations immediately and run final teardown after the last drive (including re-proofs of any harness fixes).
5. **Triage and re-prove.** Apply the triage rules above to every discrepancy from the source wave, churn sweep, and live pass. Re-drive any harness fix live before finishing (including a negative control when proof mechanics changed).
6. **Report and ship.** Re-read every modified file. For `changed`, prepare one clean reviewable change or PR of proven corrections. For `clean` or `blocked`, make no PR and report coverage honestly. Keep scratch run notes out of git, and report: outcome, features covered (source and live), confirmed drift fixed, harness fixes, product regressions found, `verified-unreachable` paths with prerequisites, and evidence locations.
