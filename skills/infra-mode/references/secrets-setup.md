# One-command credential setup

Use the owner's Terminal for hidden input, or let the agent run an authorized private-file import. The agent prepares the non-secret manifest; the owner enters values once. The helper uses native macOS Keychain APIs and pipes only the selected CI values to `gh secret set`. It never puts values in argv, logs, receipts, or Git. Existing local `gh auth login` is required for GitHub destinations; ambient `GH_TOKEN`/`GITHUB_TOKEN` overrides are deliberately ignored. Python 3.9+ and macOS are required; there is no additional Python dependency.

## Supporting workflow: Credential onboarding

Use this workflow from infra-mode for standalone credential setup or as a dependency of an authorized infrastructure change/recovery. It starts with the intended task, environment and existing access, and returns usable references plus verification evidence or a concrete owner action. For replacement credentials, apply the rotation/revocation rules in [the architecture](secret-handling.md); onboarding does not silently overwrite an existing key.

1. **Establish access needs.** Identify the account/environment, operation and required consumers. Inspect existing authenticated connections and non-secret configuration first. Resolve the minimum permissions and actual destination identities before asking the owner to create keys; collect only credentials needed for the current step.
2. **Prepare the owner's handoff.** Create or update the project's non-secret destination manifest and, for a file handoff, an empty private template. Give the owner the key names, where to create them, permissions/expiry, and one short handoff instruction. The owner uses hidden Terminal prompts or fills the template locally and sends only its path, selected manifest and intended cleanup. Do not make them design the manifest or copy each key between stores.
3. **Configure the declared stores.** Use the setup helper below. For an already-authorized file import, run `apply --yes --from-file PATH` and add `--delete-import` when requested, without repeating permission. Never inspect the input with a tool that returns its contents to the conversation. Preserve completed progress and retry pending destinations after resolving a failure; don't broaden privileges or replace unrelated keys as a generic fix.
4. **Verify and report.** Report **Configured** (names, destinations, accepted uploads/readback and cleanup), **Verified** (provider/workflow/deployment checks actually run), **Needs your help** (one concrete owner action per blocker with its reason), and **Next** (independent work continuing or the resume point). Use only enough structure for the result; a successful one-key handoff may need a sentence. Stored credentials and GitHub metadata alone do not prove provider access, pipeline operation or deployment success.
5. **Return to the infrastructure task.** Record only non-secret references/status in its runbook and continue the original work within existing authorization. If an owner action is still needed, specify the affected step and exact action, continue independent work, and resume after the condition is resolved. Standalone onboarding ends with its configured references and explicitly remaining checks.

Use sanitized status and non-secret receipts to diagnose failures. Distinguish observed failure from an inferred cause; a generic access denial does not prove token expiry. Ask for Keychain permission, provider login/MFA or credential replacement only when evidence supports that action. Never ask for raw keys, environment dumps or screenshots of secret-entry screens. The owner should always know what completed, what remains unverified and whether their input file was retained.

## Interface and ownership

Use `python3 /path/to/infra-mode/scripts/secrets_setup.py apply --manifest /path/to/project/infra/secrets.json`. It displays exact destinations once, asks for confirmation unless `--yes` supplies existing authorization, and prompts only for values not already stored. macOS may separately request Keychain access. No per-destination copy/paste is required. For an agent-executed import with established authorization, use `--yes`; don't ask the owner to approve the same mapping again.

`plan --manifest ...` validates and displays references without reading credentials or contacting GitHub. `template --manifest ... --output /private/path/keys.json` creates an empty owner-only input file. `apply --manifest ... --from-file /private/path/keys.json --delete-import` imports all supplied values and removes the unchanged source file only after every declared destination finishes successfully. Omit `--delete-import` to retain it. Never read this file into the conversation, run `cat` on it, or upload it as an attachment. Use an unsynced location outside Git repositories; editor/backup copies remain an additional exposure compared with hidden input, and unlinking is not secure erasure.

The application repo owns a manifest with logical names, purposes, immutable Keychain references, and an exact GitHub repository identity. The library owns orchestration and the two store adapters. Native Keychain APIs were chosen over automating `security -w VALUE`, which would put the value in argv; a private file is parsed as JSON data, never sourced as a shell script. GitHub receives locally encrypted values through its CLI's stdin interface. Account scopes/expiry remain issuer metadata; a successful storage/upload operation does not verify cloud permissions or run the deployment.

Example manifest (references only):

```json
{
  "version": 1,
  "project": "example-app",
  "environment": "production",
  "github": {"repository": "owner/repository", "repository_id": 12345},
  "credentials": [
    {
      "name": "LOCAL_DO_TOKEN",
      "purpose": "Local inspection of the selected DigitalOcean account",
      "keychain_service": "infra/example-app/production/local-inspect-v1"
    },
    {
      "name": "CI_DO_TOKEN",
      "purpose": "Infrastructure workflow in the selected repository",
      "keychain_service": "infra/example-app/production/ci-infra-v1",
      "github_secret": "PRODUCTION_DIGITALOCEAN_TOKEN"
    }
  ]
}
```

Omit `github` entirely for a local-only bootstrap manifest. Obtain the numeric repository ID from verified GitHub metadata. All declared GitHub destinations are **repository-level Actions secrets on github.com**, compatible with a private GitHub Free repo. The tool does not configure environment/org secrets, create API keys, provision cloud resources, or change runtime app settings. Those operations stay in the deployment workflow. Prefer separate bootstrap and CI manifests when CI credentials cannot exist until state/resources have been created; don't collect future keys prematurely.

The optional private input is a JSON object keyed by the manifest's credential names:

```json
{
  "LOCAL_DO_TOKEN": "paste-the-local-token-here",
  "CI_DO_TOKEN": "paste-the-separate-ci-token-here"
}
```

Template creation refuses existing files and writes mode `0600`. Imports require an owned regular file with no symlink/hard links, no group/other permissions, and a location outside Git. Duplicate JSON keys, undeclared names, empty or multiline values, and values over 16 KiB fail before destination writes. A file can omit values already available in Keychain. Hidden input aborts if the terminal would fall back to echoing. Do not store keys in the manifest itself.

## Recovery and reruns

Keychain references are immutable for this tool: an existing identical value is reused, and a different value is refused. Rotate through a new versioned reference, validate consumers, and revoke the old provider credential through the architecture's rotation workflow. Native writes use an explicit empty trusted-application ACL, so the tool does not silently grant arbitrary applications permanent access.

Progress receipts contain only a manifest digest, credential names and destination status, under the private `~/Library/Application Support/infra-mode/setup` directory. The directory and receipts are owner-only; a local lock prevents overlapping setup runs using that directory. All values are validated before writes, Keychain writes are read back, and each GitHub write is preceded by exact name/ID/write-access checks. After a failed upload, rerun the same command: previously stored values are reused, accepted uploads whose metadata is still present are skipped, and missing/pending uploads are retried. A pending intent is recorded before upload, so an ambiguous timeout can be retried without pretending the write never happened.

Receipts are **execution history, not drift detection**. GitHub does not return secret values. Metadata existence cannot prove the current value matches a previous upload, and external edits of a Keychain item are not detected on a no-input retry. Use `--refresh` to re-upload recorded destinations after an external edit; prefer versioned rotation over editing Keychain items in place. A changed manifest has a separate receipt. Replacing an existing GitHub secret not owned by that receipt requires explicit `--replace-existing` after reviewing the displayed targets; no unrelated secret is silently overwritten.

No automatic retry loop or rollback deletes successful stores. On failure, the import is retained and progress remains available. Fix the reported condition and rerun. If an import changes during execution, setup preserves it even with `--delete-import`. Don't delete a receipt to resolve an error without inspecting its non-secret status: losing the receipt can require `--replace-existing` for an otherwise legitimate retry.

Coordinate any external writers to the same GitHub secret names. The local lock covers only setup runs using that receipt directory; GitHub secret updates do not offer a conditional create/update operation, so a remote writer can race the initial existence check.

## Verification

Run the synthetic suite with `python3 -m unittest discover -s scripts -p 'test_*.py' -v` from the skill directory. Tests cover input handling, exact destinations, secret-free subprocess argv/output, partial failure and retry, replacement refusal and deletion rules. Real GitHub uploads, provider access and subsequent CI consumers require separate authorized integration verification; never describe storage-only tests as a deployed system. See [the architecture](secret-handling.md) for same-user trust limitations, scope selection, protected infrastructure state and incident handling.
