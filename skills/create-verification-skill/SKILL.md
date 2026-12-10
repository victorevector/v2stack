---
name: create-verification-skill
description: Build and validate a project's first local verification skill and living feature map for driving and observing its running application. Use when that skill is requested, when a project needs a feature map, or when a needed runtime check has no existing verifier.
---

# Create a verification skill

Every project needs a scripted, repeatable way for a cold agent to launch the real app, exercise user-facing behavior, capture independent proof, and clean up. Generate this as a project-local skill (`verify-<project>/`) paired with a living `features/` map.

1. **Interview the repo, not the user.** Inspect project instructions, local skills, build manifests, tests, and dev scripts to establish:
   - **Surface:** what a user or client actually touches (web UI, mobile/Simulator, desktop app, CLI/TUI, API). Pick the primary surface and note any secondary ones.
   - **Launch and readiness:** how to start the app in a disposable environment from empty state (including migrations and seed data) and how to confirm it is usable—not merely listening.
   - **Drive:** existing test harnesses, runners, and scripts first; only then add a minimal control helper. Prefer stable user-facing handles (accessibility/ARIA names, CLI flags, routes) over brittle coordinates or internal setters.
   - **Observe and isolate:** independent evidence (UI snapshots/screenshots, command/HTTP output, DB or file side effects, restart/second-client reads) and isolation boundaries (ports, data dirs, owned simulator/instance). Never double-drive or clobber a shared user session.

   Ask the user only what cannot be observed from the repo. If a local verification skill already exists for this surface, switch to [maintain-verification-skill](../maintain-verification-skill/SKILL.md) instead of creating a duplicate. If the checkout does not build or start as-is, fix or report that precisely before writing a skill against a broken base.

2. **Assemble the smallest working controls.** Pick the behavior that prompted this work (or the primary user journey when bootstrapping). Let callers choose inputs, drive the real entry point in disposable state, and observe the resulting state independently. Add a helper script only for a missing operation; make it executable and document its exact invocation. Put repeatable pass/fail assertions in executable deterministic tests alongside the live recipe.

3. **Write `verify-<project>/SKILL.md`.** Place it under the project's existing local skills directory; if the project has no convention, use a project-level skills directory supported by the intended harness (such as `.agents/skills/`). Include YAML frontmatter (`name: verify-<project>` and a `description` naming the app, surface, and when to use it) and ground every section in verified repo commands (no placeholders):
   - **Launch:** exact disposable startup command, readiness check, and isolation rules.
   - **Doctor:** one read-only check answering whether this target is worth driving (runtime/process healthy, intended build, disposable data/port owned by this run, prerequisites met).
   - **Drive:** real harness commands, stable handles, or test entry points, plus literal invocations for any bundled helpers.
   - **Evidence:** what to capture, where it is saved, and proof standards (exercise the real user path; capture action, resulting state, and side effects—not mocks, compilation, or a final screenshot alone).
   - **Cleanup:** tear down only resources started by this run (never kill globally by process name) while **preserving** proof artifacts at their named location.
   - **Feature map:** point readers to `features/README.md` as the maintained user-facing map of the app.

4. **Seed the living feature map (`verify-<project>/features/`).** Follow [the feature map reference](references/feature-map.md) to create `features/README.md` plus one file per user-facing feature (`features/<feature>.md`)—start with the behavior under verification, or the top 3–5 primary user-facing features when bootstrapping a repo's map. Document only **current** user-facing behavior from the user's point of view (entry points, preconditions, driving/verifying steps, observable results, and gotchas/gaps). Keep implementation trivia, PR history, and planned/unbuilt features out of the map. If the repo already has a verification guide, avoid duplicating launch details—keep `features/` as the single user-POV map and link the guide only for shared harness mechanics.

5. **Prove the skill before handing it over.** Run the documented instructions end to end against a real disposable instance: launch, doctor, drive at least one mapped feature with fresh input, capture evidence, and clean up. Confirm evidence still exists at its named location after cleanup, and run cleanup after failed attempts too so broken tries do not strand processes or ports. A generated skill that has never run is a draft, not a deliverable.

   Run a **negative control**: introduce a known, reversible fault in the disposable run, repeat the same check, confirm it exposes that specific discrepancy, restore the healthy state, and rerun to pass (for example, remove a persisted record before an independent read to prove the persistence check catches it).

6. **Hand off honestly.** If the app already exhibits a reported bug, return the failing reproduction to the caller and replay it after repair. If you proved the skill in a stand-in environment (such as local fixtures instead of a physical phone or live provider), name every unverified prerequisite explicitly. Report the skill path, feature map path, evidence locations, and remaining gaps, and point to [maintain-verification-skill](../maintain-verification-skill/SKILL.md) for keeping the map honest as the app changes.
