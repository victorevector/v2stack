# Secret handling architecture

Use this for infrastructure credential setup, execution, rotation, and exposure recovery. The skill owns the operating rules; the application repository owns non-secret credential references and the deployment implementation. This architecture does not grant account access or authorize a cloud change.

## Decision and trust boundary

Default to the operator's existing secret manager when available. Otherwise use macOS Keychain for local credentials, GitHub Actions secrets for CI, and the hosting platform's runtime secret bindings for the application. Do not add a vault server merely to run OpenTofu.

Two designs were considered: store-specific injection into trusted tools, or a separately operated credential broker with fixed API operations. Choose store-specific injection for a small, trusted operator/repository because it reuses existing stores without another service to secure and recover. Choose a broker if the agent must be technically unable to read credentials or invoke arbitrary credential-bearing operations; a centrally managed vault alone does not establish that boundary.

The local data flow is:

```text
Human enters value -> Keychain -> captured retrieval -> one trusted process
Agent supplies reference and authorized operation ----^       |
Agent receives only safe status / reviewed evidence <---------+
```

This prevents routine disclosure into chat, tool transcripts, shell history, and source files. It is not isolation from arbitrary code running as the same user, a malicious provider, or someone who can modify the launcher. The invoked process and its descendants can read their credentials; suppressing stdout does not stop file or network disclosure. Review the operation, executable, provider versions, and any code it will execute before injecting a key. A read-only OpenTofu plan still executes provider/configuration code and can read sensitive state; do not give it credentials on untrusted PR revisions.

## Ownership and stores

| Material | Authoritative location | Consumers |
| --- | --- | --- |
| Local inspection/change credentials | Keychain or selected operator vault | Explicitly authorized local tools |
| CI infrastructure, release and state credentials | CI secret store, separated by purpose/environment where supported | Selected trusted jobs/steps |
| Database/application credentials | Hosting runtime secret bindings | The application component needing them |
| Database migration credentials, when privileges differ | Separate runtime/CI secret | Serialized migration job |
| State/plan encryption key, when application-level encryption is enabled | Separate secret store plus tested recovery copy | OpenTofu execution and recovery |
| Names, scopes, owner, expiry, resource/account identity, consumers | Application repository's runbook/inventory | Human and agent |

Use distinct credentials for local inspection, local changes, CI infrastructure, release promotion, and state access when those capabilities are needed. A token copied into multiple stores is still one credential: document every consumer and rotate them together. Do not copy a human bootstrap/admin token into CI as the permanent deployment identity. The app never receives cloud provisioning or state-store credentials. Do not embed infrastructure secrets in mobile apps or container layers.

Record a compact non-secret inventory: logical name, purpose, environment/account, store reference, required permissions and their actual isolation limits, authorized consumers, owner, expiry/rotation date, and recovery/revocation procedure. Mark unconfigured consumers as pending. Secret values, screenshots of values, authorization headers and raw credential responses do not belong in the inventory, chat, issues, artifacts, or Git. Account/project identifiers belong in the application repository, not this library.

## Local macOS handoff

Prefer [one-command setup](secrets-setup.md) to automate Keychain entry and declared GitHub uploads from a non-secret project manifest. Hidden input is the default; an owner-only local JSON import is supported when the owner prefers a file. The importer reads values internally without returning them to the agent. The per-item command below remains a manual fallback, not a required human step for every key/store.

1. Establish the intended account and operation; derive the minimum token scopes from the provider's current API. Prefer a short-lived credential or workload identity where the provider actually supports it. Otherwise choose an explicit token expiry and record it. Do not assume a scoped token is limited to a particular project or resource.
2. Give the owner a non-secret Keychain service name such as `infra/<project>/<environment>/local-inspect`, and use account `infra-mode`. The owner creates the token in the provider's own UI and runs the following in their own Terminal, replacing only the service-name placeholders:

   ```sh
   /usr/bin/security add-generic-password \
     -a infra-mode \
     -s 'infra/<project>/<environment>/local-inspect' \
     -T '' -w
   ```

   Keep `-w` last with **no value after it**: macOS prompts for the password without placing it in command arguments. Paste the token at that prompt. Do not paste it into chat, a shell assignment, `-w TOKEN`, or a command argument. `-T ''` removes the creating application's default trusted access; a later read can prompt for Keychain permission. Do not enable access for all applications. This command intentionally does not overwrite an existing item; choose a replacement reference for rotation.
3. The owner reports only the service name and that entry succeeded. Do not watch/screenshare secret-entry screens or ask them to show the password. If clipboard use is necessary, clear the current clipboard afterward and account for any enabled clipboard-history/sync service.
4. Use `python3 scripts/keychain_exec.py check --service SERVICE` from this skill to confirm retrieval. It captures the Keychain response and emits availability only; it does not validate the provider account, scopes, or API access. If the OS asks, the owner can allow that access. Missing/denied/locked access remains unavailable; never fall back to asking for the value in chat or dumping the keychain.
5. Use `python3 scripts/keychain_exec.py run --secret DIGITALOCEAN_TOKEN SERVICE -- /absolute/path/to/trusted-tool ...` for an authorized operation. Repeat `--secret ENV SERVICE` only for other credentials needed by that operation. The launcher supplies a small environment, disables inherited stdin, suppresses all child stdout/stderr, and returns the child's exit status. It has no print-secret or plaintext-export operation. Commands must use an absolute executable path. This launcher supports single-line UTF-8 tokens; use appropriate native mechanisms for certificates or multiline signing keys.
6. Verify the intended provider account/resource with a non-mutating, purpose-built operation. Return only allowlisted non-secret evidence such as account ID, resource ID, status, and revision; obtain it through a separately reviewed report path or operation adapter. The launcher itself returns no API result and cannot establish those identities. These project-specific adapters are not supplied by the generic launcher. A successful request does not prove least privilege or expiry: also inspect issuer permission/expiry metadata without retrieving values, and do not attempt destructive operations merely to test their denial. Document the actual check before authorizing a change.

Paths above are relative to the installed skill directory. For an existing authenticated connector that safely supplies the required operation, use it instead of copying its credentials into Keychain. The concrete store/secret names and launcher invocation belong in the project's runbook.

The bundled launcher is deliberately small, not a general secret manager or API broker. It never returns child output, even on failure. Diagnose failures through separate safe status/log operations; do not bypass it with a top-level `security ... -w` call whose output enters the conversation. It cannot prevent a command from writing a plan, crash dump, or other file, so protect those outputs separately. Do not use `env`, `printenv`, shell tracing, HTTP debug dumps, or verbose provider logs with production credentials. Do not enable core dumps for credential-bearing operations.

## CI and runtime

- Prefer the [setup command](secrets-setup.md) to transfer declared CI values from Keychain or hidden input via captured stdin to the verified repository. The owner may instead use the provider's secret UI or `gh secret set NAME --repo OWNER/REPO` interactively. The agent records names only. Setup verifies the exact repository name/ID and reports upload acceptance plus metadata presence; it cannot read back a GitHub secret. Merely creating a local item outside setup does not configure CI.
- Inject secrets at the narrowest job/step scope. Use a separate, minimal `GITHUB_TOKEN` permission set per job. Pin external actions and provider versions used by credential-bearing jobs. Exclude untrusted PR code, dependencies, scripts and artifacts from those jobs, including unsafe `pull_request_target` checkout patterns. A workflow trigger or masking feature is not a substitute for reviewing what executes with credentials.
- Verify the actual repository plan and visibility before choosing controls. GitHub Free private repositories can use repository secrets but cannot use environment secrets or environment deployment branch restrictions. Repository secrets are accessible to repository writers through workflows; naming secrets by purpose does not enforce isolation between those writers. Pro/Team enables private-repository environment secrets and branch restrictions, but required reviewers/wait timers on those plans remain public-only. Do not claim a manual `workflow_dispatch` or an `if` expression is a protected approval boundary. If enforced separation is needed, use a suitably restricted execution repository/runner, supported plan, or broker; disclose any convention-only boundary.
- For a small trusted private repository, repository secrets are a supported starting point when their writer-access boundary is acceptable. Keep PR validation credential-free and execute credential-bearing deployments from a reviewed revision under the project's authorization. Do not add a new approval step when existing authorization already covers the operation.
- Prefer provider-native runtime bindings for database values and component-level runtime-only secrets. Avoid build-time secrets, Docker build arguments and app-wide scope unless the operation needs them. Platform masking is defense in depth; the application can still disclose what it reads. The mobile app receives only its own scoped device credential through its existing onboarding, never a cloud API key.

## DigitalOcean specifics

Use custom PAT scopes selected for the actual API calls. Scopes constrain resource types/actions and the creator's team role, not a documented single-app/project selector. For example, an app-update capability is broader than updating one image digest; enforce the target in reviewed tooling and use separate provider teams when stronger account isolation is needed. Read operations that return credentials require separate scrutiny. Do not escalate to full access merely to work around a missing permission; inspect the failing endpoint and add only a justified scope within the task's authority.

Spaces uses separate S3 access/secret key pairs. Scope state credentials to the selected state bucket and verify lock read/write/delete operations; a plan needing state locking is not necessarily read-only at the storage layer. Limited bucket keys and bucket policies have compatibility limits. Keep the bucket bootstrap/admin identity separate from normal state access. Creating an access key with IaC may persist its secret in state; assess that exposure before choosing that creation route. Native GitHub OIDC-to-DigitalOcean federation is not assumed: use a scoped PAT unless an official, supported exchange has been verified.

## State, plans, output and recovery

Provider authentication belongs in the provider's supported environment/credential mechanism, not ordinary resource variables, `tfvars`, or backend arguments containing secret literals. Some resource attributes still contain credentials even with this separation. Marking a value `sensitive` only controls presentation; assume state, saved plans, JSON exports and provider diagnostics can contain values.

Use private remote state with encryption, TLS, locking and restricted access. If using OpenTofu state/plan encryption, keep its key outside the encrypted state and define a tested recovery copy; lost keys can make the state unrecoverable. A backend's encryption at rest does not establish encryption of a locally saved plan. Use restricted temporary storage for unavoidable local sensitive files, verify artifact access/retention, and remove temporary copies when no longer required; do not claim secure erasure on SSDs. Routine CI artifacts and `.artifacts/` evidence contain only non-secret summaries. Masking exact secret strings does not reliably protect transformed values or credentials returned later by an API.

For planned rotation: issue replacement -> store under a new version/reference -> update every consumer -> verify authenticated operation -> revoke the old credential -> verify revocation and retire references. If the provider only supports immediate regeneration, plan the consumer update and expected interruption instead of assuming overlap. Separate issuance from runtime deployment so neither silently reverts the other's desired value.

On suspected exposure: stop the leaking path, identify the credential and consumers without repeating the value, revoke/rotate promptly within incident authorization, restore and verify consumers, then address logs/history/artifacts and audit relevant provider activity. Removing a string from a document does not revoke it. If revocation or downstream changes exceed authorization, report the concrete exposure and required action immediately rather than continuing credential-bearing operations.

## Acceptance and verification

Before using this architecture in a project, demonstrate with synthetic values that handoff does not put values in chat/argv/files, unavailable access prevents execution, the intended child receives only its configured credentials, and even a child that prints them has no stdout/stderr returned. Validate each provider's actual identity, scope, expiry and target independently. Then verify one authorized credential-backed operation without displaying the credential; exercise CI/runtime injection and rotation separately before claiming those paths work. Verify backup/key recovery when encryption is enabled.

Launcher tests establish the process boundary using synthetic credentials; they do not prove access to a real macOS Keychain or a provider account. Check `security help add-generic-password` on the target Mac before using the interactive command. No real keys, CI secrets, runtime bindings, or state backends are created by installing this skill.

## Primary references

- [DigitalOcean token scopes and expiry](https://docs.digitalocean.com/reference/api/create-personal-access-token/) and [scope catalog](https://docs.digitalocean.com/reference/api/scopes/)
- [DigitalOcean App Platform environment variables](https://docs.digitalocean.com/products/app-platform/how-to/use-environment-variables/)
- [Spaces access controls](https://docs.digitalocean.com/products/spaces/how-to/manage-access/) and [current Spaces keys API](https://docs.digitalocean.com/products/spaces/reference/api/spaces-keys/) (API support can be newer than the access-control guide)
- [GitHub secret setup](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets), [environment feature availability](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments), and [secure use](https://docs.github.com/en/actions/reference/security/secure-use)
- [OpenTofu sensitive state](https://opentofu.org/docs/language/state/sensitive-data/) and [state/plan encryption](https://opentofu.org/docs/language/state/encryption/)

Provider and GitHub constraints were checked on 2026-11-14; verify them again when configuring a deployment.
