---
name: infra-mode
description: Investigate, restore, or change deployed infrastructure and delivery workflows. Use for provisioning, deployment, credential onboarding, resource health, database operations, and infrastructure incidents; application behavior changes belong to the software engineering workflow.
---

# Infrastructure mode

Choose the workflow from the requested outcome. State the goal, route, and target environment when applicable. Do not infer permission to change a live environment from a request to explain or diagnose it.

| Requested outcome | Route |
| --- | --- |
| Explain options, inspect cost or health, diagnose a failure, or propose a plan | Investigate |
| Recover service or data that should already be available | Restore |
| Provision, deploy, resize, migrate, or change operational configuration | Change |

An investigation stays read-only. A request to diagnose and repair uses Restore. A proposed design stays a proposal until implementation is requested. Reuse authorization already established in the conversation; ask only when the concrete next action exceeds it or the intended target remains ambiguous.

## Establish the operating context

For work on an existing deployment, read the repository's deployment configuration and runbook, then inspect the owning provider when current state matters. Identify the account/project, environment, resource IDs, source revision or deployed artifact, and relevant dependencies. Resolve conflicting identities before mutation; a resource name alone is insufficient evidence that it is the intended production target. For a new design, establish the application's operational requirements without requiring resources to exist first.

Keep project facts in the project's existing infrastructure configuration and runbook: resource ownership, environment mapping, runtime commands, state backend, deployment and migration commands, health checks, logs/metrics, and recovery procedure. Do not put account identifiers, secrets, live status, or project-specific defaults into this global skill. Record only the operational detail needed for the requested outcome.

- Use the selected provider and existing infrastructure tool unless the task includes changing them. OpenTofu plus GitHub Actions is the reference automation path, not a requirement to migrate an existing stack.
- Read [OpenTofu automation](references/opentofu-automation.md) when planning or changing OpenTofu state, infrastructure definitions, or plan/apply workflows.
- Read [DigitalOcean managed hosting](references/digitalocean-managed.md) when DigitalOcean App Platform or Managed PostgreSQL is the selected target. This reference does not choose the provider for the user.
- Read [Secret handling](references/secret-handling.md) before requesting, configuring, using, rotating, or recovering infrastructure credentials. Route new access and setup through the supporting [Credential onboarding](#credential-onboarding) workflow. Use the bundled Keychain launcher for existing local macOS credentials when that store is selected; it suppresses command output and does not isolate credentials from the executing process.
- Use available MCP, API, or CLI tools for the required capability. Discover what is actually connected; a documented integration is not an available or authenticated tool.

## Supporting workflows

### Credential onboarding

Use [Credential onboarding](references/secrets-setup.md#supporting-workflow-credential-onboarding) when the user requests credential handoff/setup, or an authorized Change/Restore needs credentials that are missing or must be replaced. It can run on its own or support the active infrastructure task. Reuse working access instead of collecting keys again. During an Investigate-only task, stay read-only: diagnose access and explain the proposed handoff without preparing files, configuring stores or changing credentials.

The workflow owns the owner-facing instructions, destination manifest/template, authorized import, verification and actionable feedback. Keep project-specific files in the application repository. Complete it with the configured references, checks actually performed and any precise owner action still needed; then resume the original task within its existing authorization. An imported key does not itself authorize provisioning or establish a successful deployment.

## Investigate

1. Trace the symptom or question through the relevant application, deployment, network, and data dependencies. Correlate timestamps and resource IDs with recent releases and infrastructure changes.
2. Gather the smallest useful evidence: application requests, deployment events, logs, metrics, configuration, or state differences. Distinguish observations from hypotheses and missing access from healthy service.
3. Return the finding, affected scope, evidence, and the next discriminating check or bounded intervention. Do not restart, resize, rotate credentials, or restore data merely to test a hypothesis without authorization for that change.

For a bounded watch, follow the requested interval or stopping condition and report meaningful changes. Persistent monitoring requires deployed checks, metrics, and an alert destination; a skill is not a continuously running monitor. Configure those only within the requested scope.

## Restore

1. Establish the failure and its impact without destructive reproduction. Preserve useful logs, release identifiers, and data evidence before taking recovery actions.
2. Choose a recovery supported by the evidence and existing authorization. Prefer the smallest intervention that restores the required behavior. Bound retries; stop repeating an ineffective mutation when its result adds no new evidence.
3. Check the recovery's data implications. An older application image may not accept a newer schema, and restoring a database may discard valid newer writes. Establish the recovery point, affected writes, compatible application version, and cutover before a data restore.
4. Apply the bounded recovery, then verify the original failed behavior and relevant dependencies. If the fix requires application code, use the repository's software engineering workflow and coordinate its release with the infrastructure work.
5. Reconcile authorized emergency provider changes into the declared configuration or explicitly undo them. Record the cause, recovery, remaining uncertainty, and any separate preventive work.

## Change

1. Define the resulting behavior, target resources, cost change when relevant, and observable acceptance check. Inspect what already exists before creating replacements or duplicate resources.
2. Prepare a reviewable change in the project's source of truth. Use infrastructure-as-code for owned resources and provider tools to inspect or carry out its declared workflow. If importing existing resources, establish their identities and inspect the resulting plan before allowing changes.
3. Review the actual proposed additions, updates, replacements, and deletions. Establish recovery appropriate to the change, including database compatibility and preservation of data where applicable. If additional authorization is needed, present this concrete result before requesting it; do not repeat permission requests already resolved by the user.
4. Execute the reviewed change in the identified environment. For OpenTofu, follow the saved-plan and locking requirements in its reference. On partial failure, inspect provider and state results before retrying; do not assume nothing happened.
5. Verify the deployed outcome, preserve non-secret evidence, and update the project's configuration/runbook when implementation changes them. Report what actually ran, what passed, and any verification gaps.

## Ownership and verification

Keep infrastructure changes and application releases independently runnable. Assign one owner to each mutable field, especially an app's image version, environment configuration, and deployment trigger. An infrastructure apply and an application release must not silently overwrite each other's desired state.

A provider's successful operation is not an application check. Verify the scope that changed: routing/TLS and readiness, an authenticated application request when the app uses authentication, and relevant database reads/writes or persistence. Use disposable data or another authorized probe; do not mutate live user data just to prove deployment. For backup work, demonstrate a restore into an isolated target and inspect its data before claiming recovery works.

Record the environment/resource IDs, source/artifact or applied plan identity, observed checks, and remaining gaps. Keep credentials, raw state, sensitive plans, and unredacted data out of public reports and ordinary CI artifacts. Follow the project's existing review and release conventions; completing a code change does not itself imply a live rollout.
