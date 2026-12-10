# Feature map structure

A project's feature map lives inside its local verification skill at `verify-<project>/features/`. It is the maintained, user-facing map of what the application does **today** and how an agent proves it works.

## Layout

```text
verify-<project>/
  SKILL.md
  features/
    README.md
    <feature>.md
```

Keep one file per user-facing feature or experience (not per backend module or PR). Keep implementation trivia, historical PR numbers, and planned/unbuilt features out of the map—those belong in PR descriptions, architecture decision notes, or temporary briefs.

## `features/README.md` template

```markdown
# <Project> feature map

Maintained source for current user-facing behavior and verification. Read this index before driving the app, then open the matching feature file.

## Baseline preconditions

- Launch command and isolated target (disposable database/data dir, port, or owned simulator).
- Seed data or fixture state assumed by recipes.
- Required tools on `PATH` and the `doctor` check that confirms readiness.
- Isolation rule: never drive an instance this run did not start unless explicitly configured.

## Driving and proof conventions

- Start each recipe from baseline state unless its preconditions say otherwise.
- Prefer stable user-facing handles (accessibility/ARIA labels, CLI flags, routes) over brittle selectors or coordinates.
- Capture the user action, the resulting UI/CLI/API state, and independent side effects (persisted record, reload/restart, or second client).
- Retain proof artifacts at the named evidence path through cleanup.
- Report an unreachable path with the attempted route and missing prerequisite; never claim it passed via a different path.

## Feature entry contract

Each feature file starts with an `# H1` title and one short paragraph describing the current user-visible behavior, followed by four `## H2` sections in order:

1. `Sub-features` — short IDs with one line per user-visible behavior.
2. `How to get to it (user POV)` — every real user entry point.
3. `Driving and verifying` — `Preconditions:` followed by labeled steps pairing user actions with exact commands/tests and observable expected results.
4. `Gotchas and gaps` — traps that invalidate runs, standing prerequisites for unreachable paths, and known unverified behaviors.

## Features

- [<Feature name>](./<feature>.md) — one-line summary of the user experience covered.
```

## Feature file example

Adapt `Driving and verifying` to the repo's real controls: interactive harness commands (browser, CLI, API) or executable live journeys (such as UI tests against a real local backend). In both cases, pair the user action with the exact command or test owner and what must be observed.

```markdown
# Create and edit a task

Lets a user add a titled task with an optional due date, cancel an unfinished draft without saving, and confirm the saved task survives reload and appears on a second view.

## Sub-features

- `task-create` creates a new task from the main screen or CLI.
- `task-cancel` discards an unsaved draft and leaves stored tasks unchanged.
- `task-edit` updates a saved task's title and due date.
- `task-persist` preserves saved changes across restart and second-client reads.

## How to get to it (user POV)

- Tap **New task** in the main toolbar (or press `n` outside a text field).
- Tap any existing task row to open the task editor.
- Run `tasks add --title <title> --due <YYYY-MM-DD>` from the terminal.

## Driving and verifying

Preconditions:

- Run `scripts/doctor` and require a healthy local toolchain and isolated target.
- Start from the baseline disposable state with no task titled `Prepare release`.

- **Deterministic rules and storage.** Run `scripts/verify --component backend`. `test_tasks.py` passes with zero skips, covering validation, persistence, and restart recovery.
- **Interactive / live UI flow.** Launch the isolated app, open **New task**, enter `Prepare release`, and choose **Save** (or run the live journey `scripts/verify --full --filter TaskCreateLiveTests`). Confirm `Prepare release` appears in the task list, survives app/server restart, and reads back from a second client or independent database check.
- **Cancel draft.** Open **New task**, enter `Discard me`, and choose **Cancel**. Confirm `Discard me` does not appear in the list and the database row count is unchanged.
- **Proof.** Inspect `.artifacts/verify/<run-id>/summary.json`, persistence comparison output, and screenshots/snapshots confirming the action and saved state.

## Gotchas and gaps

- Pressing `n` while focus is inside a text field types `n` instead of opening a new task.
- A toast or HTTP `200` alone is not proof; confirm the saved task after reload or from an independent read.
- Push notifications and physical-device gestures are outside local `scripts/verify --full` and require a separate device check.
```
