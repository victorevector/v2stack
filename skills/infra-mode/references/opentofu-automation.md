# OpenTofu with GitHub Actions

Use this reference for infrastructure plan/apply automation. OpenTofu is the CLI; GitHub Actions can execute it, while a remote backend coordinates shared state. A separate managed execution service is optional.

## Discover and pin the existing stack

Inspect the selected OpenTofu version, provider constraints and dependency lockfile, module revisions, backend, and environment inputs. Preserve the project's tool choice and version pins unless updating them is part of the task. An existing Terraform stack needs an explicit, tested migration decision before using OpenTofu against its live state.

Confirm provider support for the requested resources with the actual pinned tool and provider. Do not invent an OpenTofu-specific provider name or infer compatibility from similar CLI syntax. Commit dependency locks and reproducible module references; keep credentials in the configured secret mechanism.

## State and bootstrap

Each environment needs an unambiguous state location and access scope. Use shared state with encryption, restricted access, and a locking mechanism supported by the selected backend. Treat state and saved plans as sensitive even when CLI output marks values as sensitive.

Establish how the backend is created and recovered before the first shared apply. If initial bootstrap uses local state, protect it and deliberately migrate it to the established backend before enabling additional writers. Record backend ownership so ordinary app teardown cannot accidentally remove the state needed to manage it.

GitHub workflow concurrency is useful but does not coordinate local runs or other workflows. All writers must use the same locking backend. Verify lock acquisition, contention, and release in an isolated test before relying on a new backend/tool combination for live automation. Do not disable locking or force-unlock an apparent stale lock until its owner and absence of an active writer are established.

For S3-compatible storage, verify the required API behavior rather than assuming all S3 features are supported. OpenTofu documents native S3 lockfiles; DigitalOcean documents `use_lockfile` for Terraform on Spaces. These documents alone do not establish that a particular OpenTofu version works correctly with Spaces.

- [OpenTofu S3 backend](https://opentofu.org/docs/language/settings/backends/s3/)
- [DigitalOcean Spaces as a Terraform backend](https://docs.digitalocean.com/products/spaces/reference/terraform-backend/)

## Plan and apply

Adapt the repository's CI workflow instead of adding an independent path with different state or inputs.

1. Run the project's formatting, validation, and relevant checks. Planning live infrastructure requires appropriately scoped credentials; do not expose them to untrusted pull-request code.
2. Create a saved plan for the selected commit and environment. Review its resource changes, including replacements, deletions, and recurring cost changes. Protect the full plan artifact and expose only an appropriately redacted review summary.
3. Bind the plan to its source revision, environment/backend, tool and provider versions, input set, and artifact integrity. Apply the exact reviewed saved plan, with authorization already established for its effects. Do not regenerate a different plan inside an approved apply job.
4. Reject a plan when its identity, inputs, target, state, or relevant live resources have changed, or when it exceeds the project's freshness limit. Replan and review the resulting differences. A saved plan is not proof that the provider remained unchanged while it waited.
5. Apply with state locking and the selected environment's credentials. If application fails partway, inspect state and actual resources before replanning; do not blindly retry destructive operations or restore an old state file to hide the failure.
6. Verify the application behavior affected by the resource changes and retain the plan/apply identity and non-secret evidence. A no-change plan or successful apply alone does not prove availability or recoverability.

Infrastructure definitions and application releases can have separate workflows. Decide which owns each app-spec field before enabling both. If a release workflow updates image revisions outside OpenTofu, document the narrowly scoped ownership arrangement and verify that future plans preserve it; do not broadly ignore changes to conceal drift.

Use provider consoles and CI logs for human visibility, with runbook links to the resource IDs, current artifact, alerts, and recovery procedure. Monitoring detects operational failures; OpenTofu state records managed resources. Neither substitutes for the other.
