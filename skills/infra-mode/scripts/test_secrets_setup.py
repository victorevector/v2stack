"""Synthetic orchestration/CLI tests: never use Keychain, gh, or real values."""

from __future__ import annotations

import contextlib
import copy
import getpass
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
import warnings

import secrets_setup as setup


class FakeKeychainStore:
    def __init__(self):
        self.values = {}
        self.gets = []
        self.puts = []

    def get(self, service):
        self.gets.append(service)
        return self.values.get(service)

    def put(self, service, value):
        self.puts.append((service, value))
        if service in self.values and self.values[service] != value:
            raise setup.StoreError("Synthetic immutable reference conflict.")
        self.values[service] = value


class FakeGitHubSecrets:
    def __init__(self):
        self.values = {}
        self.verified = []
        self.metadata_reads = []
        self.attempts = []
        self.accepted = []
        self.fail_before = set()
        self.fail_after = set()
        self.on_upload = None

    def verify_repository(self, repository, repository_id):
        self.verified.append((repository, repository_id))
        if repository != "synthetic-owner/project" or repository_id != 123:
            raise setup.GitHubError("Synthetic repository identity mismatch.")

    def exists(self, repository, name):
        self.metadata_reads.append((repository, name))
        return name in self.values

    def upload(self, repository, name, value):
        self.attempts.append((repository, name))
        if self.on_upload:
            self.on_upload(name)
        if name in self.fail_before:
            self.fail_before.remove(name)
            raise setup.GitHubError("Synthetic upload unavailable.")
        self.values[name] = value
        self.accepted.append((repository, name))
        if name in self.fail_after:
            self.fail_after.remove(name)
            raise setup.GitHubError("Synthetic upload outcome unknown.")
        if not self.exists(repository, name):
            raise AssertionError("Synthetic upload must confirm metadata.")


class SecretsSetupTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="infra-setup-synthetic-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.root.chmod(0o700)
        self.receipt_dir = self.root / "receipts"
        self.manifest_path = self.root / "manifest.json"
        self.manifest = {
            "version": 1,
            "project": "synthetic-project",
            "environment": "test",
            "github": {"repository": "synthetic-owner/project", "repository_id": 123},
            "credentials": [
                {"name": "LOCAL_INSPECT", "purpose": "Read synthetic account",
                 "keychain_service": "infra/synthetic/test/local-inspect"},
                {"name": "CI_INFRA", "purpose": "Synthetic infrastructure CI",
                 "keychain_service": "infra/synthetic/test/ci-infra", "github_secret": "DO_INFRA"},
                {"name": "CI_RELEASE", "purpose": "Synthetic release CI",
                 "keychain_service": "infra/synthetic/test/ci-release", "github_secret": "DO_RELEASE"},
            ],
        }
        self.values = {
            "LOCAL_INSPECT": "synthetic-local-credential-78b32",
            "CI_INFRA": "synthetic-infra-credential-c8471",
            "CI_RELEASE": "synthetic-release-credential-90f12",
        }
        self.write_manifest()
        self.store = FakeKeychainStore()
        self.github = FakeGitHubSecrets()
        # Fail closed if a test accidentally forgets to supply fake adapters.
        for name in ("KeychainStore", "GitHubSecrets"):
            guard = patch.object(setup, name, side_effect=AssertionError("Real adapter forbidden in synthetic tests"))
            guard.start()
            self.addCleanup(guard.stop)

    def write_manifest(self):
        self.manifest_path.write_text(json.dumps(self.manifest))

    def private_file(self, name="input.json", *, values=None, raw=None, mode=0o600):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(raw if raw is not None else json.dumps(self.values if values is None else values))
        path.chmod(mode)
        return path

    def receipt(self):
        path = self.receipt_dir / (setup.digest(self.manifest) + ".json")
        return json.loads(path.read_text())

    def assert_no_values(self, text):
        for value in self.values.values():
            self.assertNotIn(value, text)

    def assert_no_secret_writes(self):
        self.assertEqual(self.store.puts, [])
        self.assertEqual(self.github.attempts, [])

    def cli(self, *arguments, answers=None):
        output = io.StringIO()
        prompts = list(self.values.values()) if answers is None else answers
        with patch.object(setup, "KeychainStore", return_value=self.store), \
                patch.object(setup, "GitHubSecrets", return_value=self.github), \
                patch.object(setup.getpass, "getpass", side_effect=prompts) as hidden, \
                contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = setup.main([*arguments, "--manifest", str(self.manifest_path),
                               "--receipt-dir", str(self.receipt_dir)])
        text = output.getvalue()
        self.assert_no_values(text)
        return code, text, hidden

    def test_bulk_hidden_prompt_stores_all_then_uploads_declared_destinations(self):
        def before_upload(name):
            self.assertEqual(len(self.store.values), 3)
            logical = "CI_INFRA" if name == "DO_INFRA" else "CI_RELEASE"
            self.assertIn(logical, self.receipt()["pending"])
        self.github.on_upload = before_upload
        code, output, hidden = self.cli("apply", "--yes")
        self.assertEqual(code, 0)
        self.assertEqual(hidden.call_count, 3)
        self.assertEqual(self.github.values, {"DO_INFRA": self.values["CI_INFRA"],
                                             "DO_RELEASE": self.values["CI_RELEASE"]})
        self.assertEqual(self.receipt()["pending"], [])
        self.assertEqual(self.receipt()["uploaded"], ["CI_INFRA", "CI_RELEASE"])
        self.assertIn("separate checks", output)
        for path in self.receipt_dir.iterdir():
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assert_no_values(path.read_text())

    def test_bulk_private_import_does_not_prompt_and_retains_file_by_default(self):
        source = self.private_file()
        code, _, hidden = self.cli("apply", "--yes", "--from-file", str(source))
        self.assertEqual(code, 0)
        hidden.assert_not_called()
        self.assertTrue(source.exists())
        self.assertEqual(len(self.store.values), 3)

    def test_missing_import_value_prevents_all_secret_writes(self):
        source = self.private_file(values={"LOCAL_INSPECT": self.values["LOCAL_INSPECT"],
                                           "CI_INFRA": self.values["CI_INFRA"]})
        code, output, hidden = self.cli("apply", "--yes", "--from-file", str(source))
        self.assertEqual(code, 1)
        self.assertIn("missing a required value", output)
        hidden.assert_not_called()
        self.assert_no_secret_writes()

    def test_import_can_omit_values_already_in_keychain(self):
        first = self.manifest["credentials"][0]
        self.store.values[first["keychain_service"]] = self.values[first["name"]]
        source = self.private_file(values={name: value for name, value in self.values.items()
                                           if name != "LOCAL_INSPECT"})
        code, _, hidden = self.cli("apply", "--yes", "--from-file", str(source))
        self.assertEqual(code, 0)
        hidden.assert_not_called()

    def test_unknown_and_duplicate_input_fields_rejected(self):
        for raw in ('{"UNKNOWN": "synthetic-unknown"}',
                    '{"CI_INFRA": "synthetic-one", "CI_INFRA": "synthetic-two"}'):
            with self.subTest(raw=raw):
                source = self.private_file(raw=raw)
                code, _, hidden = self.cli("apply", "--yes", "--from-file", str(source))
                self.assertEqual(code, 1)
                hidden.assert_not_called()
                self.assert_no_secret_writes()

    def test_invalid_last_value_prevents_earlier_writes(self):
        values = {**self.values, "CI_RELEASE": "synthetic\nmultiline"}
        source = self.private_file(values=values)
        code, _, _ = self.cli("apply", "--yes", "--from-file", str(source))
        self.assertEqual(code, 1)
        self.assert_no_secret_writes()

    def test_shared_file_permissions_rejected(self):
        for mode in (0o640, 0o644, 0o660):
            with self.subTest(mode=mode):
                source = self.private_file(mode=mode)
                code, _, _ = self.cli("apply", "--yes", "--from-file", str(source))
                self.assertEqual(code, 1)
                self.assert_no_secret_writes()

    def test_symlink_input_rejected_without_deleting_target(self):
        source = self.private_file()
        link = self.root / "link.json"
        link.symlink_to(source)
        code, _, _ = self.cli("apply", "--yes", "--from-file", str(link), "--delete-import")
        self.assertEqual(code, 1)
        self.assertTrue(source.exists())
        self.assertTrue(link.is_symlink())
        self.assert_no_secret_writes()

    def test_hardlinked_input_rejected(self):
        source = self.private_file()
        os.link(source, self.root / "linked.json")
        code, _, _ = self.cli("apply", "--yes", "--from-file", str(source))
        self.assertEqual(code, 1)
        self.assert_no_secret_writes()

    def test_input_inside_git_and_worktree_rejected(self):
        for marker_is_file in (False, True):
            with self.subTest(marker_is_file=marker_is_file):
                repo = self.root / ("worktree" if marker_is_file else "repo")
                repo.mkdir()
                if marker_is_file:
                    (repo / ".git").write_text("gitdir: synthetic\n")
                else:
                    (repo / ".git").mkdir()
                source = self.private_file(f"{repo.name}/nested/input.json")
                code, _, _ = self.cli("apply", "--yes", "--from-file", str(source))
                self.assertEqual(code, 1)
                self.assert_no_secret_writes()

    def test_input_inside_git_via_symlinked_parent_rejected(self):
        repo = self.root / "repo"
        (repo / "nested").mkdir(parents=True)
        (repo / ".git").mkdir()
        source = self.private_file("repo/nested/input.json")
        link = self.root / "alias"
        link.symlink_to(repo / "nested", target_is_directory=True)
        code, _, _ = self.cli("apply", "--yes", "--from-file", str(link / source.name))
        self.assertEqual(code, 1)
        self.assert_no_secret_writes()

    def test_unknown_existing_github_destination_rejected_before_any_secret_write(self):
        self.github.values["DO_RELEASE"] = "synthetic-unowned-existing"
        code, output, hidden = self.cli("apply", "--yes")
        self.assertEqual(code, 1)
        self.assertIn("without this setup's receipt", output)
        hidden.assert_not_called()
        self.assert_no_secret_writes()
        self.assertEqual(self.github.values["DO_RELEASE"], "synthetic-unowned-existing")

    def test_explicit_replace_existing_allows_reviewed_github_replacement(self):
        self.github.values["DO_RELEASE"] = "synthetic-unowned-existing"
        code, _, _ = self.cli("apply", "--yes", "--replace-existing")
        self.assertEqual(code, 0)
        self.assertEqual(self.github.values["DO_RELEASE"], self.values["CI_RELEASE"])

    def test_different_keychain_value_cannot_be_overwritten_even_with_replace_flag(self):
        service = self.manifest["credentials"][2]["keychain_service"]
        self.store.values[service] = "synthetic-existing-different"
        source = self.private_file()
        code, output, _ = self.cli("apply", "--yes", "--replace-existing", "--from-file", str(source))
        self.assertEqual(code, 1)
        self.assertIn("new versioned reference", output)
        self.assert_no_secret_writes()
        self.assertEqual(self.store.values[service], "synthetic-existing-different")

    def test_partial_upload_resume_skips_prior_accepted_destination_if_metadata_present(self):
        self.github.fail_before.add("DO_RELEASE")
        code, _, _ = self.cli("apply", "--yes")
        self.assertEqual(code, 1)
        self.assertEqual(self.receipt()["uploaded"], ["CI_INFRA"])
        self.assertEqual(self.receipt()["pending"], ["CI_RELEASE"])
        self.github.attempts.clear()
        code, output, hidden = self.cli("apply", "--yes", answers=AssertionError("Resume must use Keychain"))
        self.assertEqual(code, 0)
        hidden.assert_not_called()
        self.assertEqual(self.github.attempts, [("synthetic-owner/project", "DO_RELEASE")])
        self.assertIn("prior GitHub upload recorded; destination still present", output)
        self.assertEqual(self.receipt()["pending"], [])

    def test_unknown_remote_outcome_resume_reuploads_pending_destination_without_replace(self):
        self.github.fail_after.add("DO_INFRA")
        code, _, _ = self.cli("apply", "--yes")
        self.assertEqual(code, 1)
        self.assertIn("DO_INFRA", self.github.values)
        self.assertEqual(self.receipt()["uploaded"], [])
        self.assertEqual(self.receipt()["pending"], ["CI_INFRA"])
        self.github.attempts.clear()
        code, _, _ = self.cli("apply", "--yes")
        self.assertEqual(code, 0)
        self.assertEqual(self.github.attempts, [("synthetic-owner/project", "DO_INFRA"),
                                               ("synthetic-owner/project", "DO_RELEASE")])
        self.assertEqual(self.receipt()["pending"], [])

    def test_resume_recreates_previously_uploaded_destination_if_metadata_is_absent(self):
        self.assertEqual(self.cli("apply", "--yes")[0], 0)
        del self.github.values["DO_INFRA"]
        self.github.attempts.clear()
        self.assertEqual(self.cli("apply", "--yes")[0], 0)
        self.assertEqual(self.github.attempts, [("synthetic-owner/project", "DO_INFRA")])

    def test_recreated_missing_local_item_forces_upload_despite_prior_receipt(self):
        self.assertEqual(self.cli("apply", "--yes")[0], 0)
        service = self.manifest["credentials"][1]["keychain_service"]
        del self.store.values[service]
        self.github.attempts.clear()
        replacement = "synthetic-reentered-infra-9fd21"
        code, output, hidden = self.cli("apply", "--yes", answers=[replacement])
        self.assertEqual(code, 0)
        self.assertEqual(hidden.call_count, 1)
        self.assertNotIn(replacement, output)
        self.assertEqual(self.github.attempts, [("synthetic-owner/project", "DO_INFRA")])
        self.assertEqual(self.github.values["DO_INFRA"], replacement)

    def test_resume_reuses_local_items_without_duplicate_store_reads_or_writes(self):
        self.assertEqual(self.cli("apply", "--yes")[0], 0)
        self.store.gets.clear()
        self.store.puts.clear()
        code, _, hidden = self.cli("apply", "--yes", answers=AssertionError("Resume must use Keychain"))
        self.assertEqual(code, 0)
        hidden.assert_not_called()
        self.assertEqual(self.store.puts, [])
        self.assertEqual(self.store.gets, [entry["keychain_service"] for entry in self.manifest["credentials"]])

    def test_refresh_reuploads_both_recorded_destinations(self):
        self.assertEqual(self.cli("apply", "--yes")[0], 0)
        self.github.values["DO_INFRA"] = "synthetic-external-drift"
        self.github.attempts.clear()
        self.assertEqual(self.cli("apply", "--yes", "--refresh")[0], 0)
        self.assertEqual(len(self.github.attempts), 2)
        self.assertEqual(self.github.values["DO_INFRA"], self.values["CI_INFRA"])

    def test_failed_refresh_is_pending_and_retried_even_with_prior_uploaded_receipt(self):
        self.assertEqual(self.cli("apply", "--yes")[0], 0)
        self.github.fail_after.add("DO_INFRA")
        self.assertEqual(self.cli("apply", "--yes", "--refresh")[0], 1)
        self.assertIn("CI_INFRA", self.receipt()["uploaded"])
        self.assertIn("CI_INFRA", self.receipt()["pending"])
        self.github.attempts.clear()
        self.assertEqual(self.cli("apply", "--yes")[0], 0)
        self.assertEqual(self.github.attempts, [("synthetic-owner/project", "DO_INFRA")])

    def test_refresh_does_not_authorize_overwriting_an_unknown_destination(self):
        self.github.values["DO_INFRA"] = "synthetic-unowned-existing"
        self.assertEqual(self.cli("apply", "--yes", "--refresh")[0], 1)
        self.assert_no_secret_writes()

    def test_receipt_directory_inside_git_via_symlinked_parent_rejected(self):
        repo = self.root / "receipt-repo"
        (repo / "nested").mkdir(parents=True)
        (repo / ".git").mkdir()
        alias = self.root / "receipt-alias"
        alias.symlink_to(repo / "nested", target_is_directory=True)
        self.receipt_dir = alias / "receipts"
        self.assertEqual(self.cli("apply", "--yes")[0], 1)
        self.assert_no_secret_writes()

    def test_plan_reads_metadata_only_without_adapters_or_prompt(self):
        output = io.StringIO()
        with patch.object(setup.getpass, "getpass", side_effect=AssertionError("Plan cannot request secrets")), \
                contextlib.redirect_stdout(output):
            self.assertEqual(setup.main(["plan", "--manifest", str(self.manifest_path)]), 0)
        self.assertIn("synthetic-owner/project", output.getvalue())
        self.assertFalse(self.receipt_dir.exists())

    def test_declined_confirmation_does_not_prompt_or_write_secrets(self):
        with patch("builtins.input", return_value="n"):
            code, _, hidden = self.cli("apply")
        self.assertEqual(code, 0)
        hidden.assert_not_called()
        self.assert_no_secret_writes()
        self.assertFalse(self.receipt_dir.exists())

    def test_template_is_owner_only_empty_values_and_does_not_invoke_adapters(self):
        target = self.root / "template.json"
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = setup.main(["template", "--manifest", str(self.manifest_path), "--output", str(target)])
        self.assertEqual(code, 0)
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
        self.assertEqual(json.loads(target.read_text()), dict.fromkeys(self.values, ""))
        self.assertFalse(self.receipt_dir.exists())

    def test_template_refuses_existing_file_symlink_and_repository_path(self):
        existing = self.private_file("existing.json", raw="synthetic-original")
        link = self.root / "template-link.json"
        link.symlink_to(existing)
        repo = self.root / "template-repo"
        repo.mkdir()
        (repo / ".git").mkdir()
        for target in (existing, link, repo / "input.json"):
            with self.subTest(target=target):
                self.assertEqual(self.cli("template", "--output", str(target))[0], 1)
        self.assertEqual(existing.read_text(), "synthetic-original")
        self.assertFalse((repo / "input.json").exists())

    def test_template_requires_explicit_output(self):
        self.assertEqual(self.cli("template")[0], 1)

    def test_import_deleted_only_after_success_when_explicitly_requested(self):
        source = self.private_file()
        code, output, _ = self.cli("apply", "--yes", "--from-file", str(source), "--delete-import")
        self.assertEqual(code, 0)
        self.assertFalse(source.exists())
        self.assertIn("copies are not erased", output)
        self.assertEqual(self.receipt()["uploaded"], ["CI_INFRA", "CI_RELEASE"])

    def test_failed_upload_preserves_requested_import_for_resume(self):
        source = self.private_file()
        self.github.fail_after.add("DO_RELEASE")
        arguments = ("apply", "--yes", "--from-file", str(source), "--delete-import")
        self.assertEqual(self.cli(*arguments)[0], 1)
        self.assertTrue(source.exists())
        self.assertEqual(self.cli(*arguments)[0], 0)
        self.assertFalse(source.exists())

    def test_changed_import_preserved_after_successful_configuration(self):
        source = self.private_file()
        def change_source(name):
            if name == "DO_RELEASE":
                source.write_text("synthetic-replacement-document-longer-than-before" * 20)
        self.github.on_upload = change_source
        code, output, _ = self.cli("apply", "--yes", "--from-file", str(source), "--delete-import")
        self.assertEqual(code, 1)
        self.assertIn("import changed; it was not deleted", output)
        self.assertTrue(source.exists())
        self.assertEqual(len(self.github.accepted), 2)

    def test_replaced_import_symlink_preserved_after_success(self):
        source = self.private_file()
        other = self.private_file("other.json", raw="synthetic-unrelated")
        def replace_source(name):
            if name == "DO_RELEASE":
                source.unlink()
                source.symlink_to(other)
        self.github.on_upload = replace_source
        code, _, _ = self.cli("apply", "--yes", "--from-file", str(source), "--delete-import")
        self.assertEqual(code, 1)
        self.assertTrue(source.is_symlink())
        self.assertEqual(other.read_text(), "synthetic-unrelated")

    def test_delete_import_without_source_rejected_before_prompt(self):
        code, _, hidden = self.cli("apply", "--yes", "--delete-import")
        self.assertEqual(code, 1)
        hidden.assert_not_called()
        self.assert_no_secret_writes()

    def test_hidden_getpass_echo_fallback_fails_before_any_secret_write(self):
        def would_echo(prompt):
            warnings.warn("Synthetic echo fallback", getpass.GetPassWarning)
            self.fail("Fallback must not proceed after its warning")
        code, output, _ = self.cli("apply", "--yes", answers=would_echo)
        self.assertEqual(code, 1)
        self.assertIn("Hidden input is unavailable", output)
        self.assert_no_secret_writes()

    def test_hidden_input_eof_after_first_value_does_not_write_partial_credentials(self):
        code, _, _ = self.cli("apply", "--yes", answers=[self.values["LOCAL_INSPECT"], EOFError()])
        self.assertEqual(code, 1)
        self.assert_no_secret_writes()

    def test_invalid_manifest_duplicate_or_unknown_metadata_rejected_before_prompt(self):
        original = copy.deepcopy(self.manifest)
        for modification in ("duplicate-name", "duplicate-service", "duplicate-destination", "unknown-field"):
            with self.subTest(modification=modification):
                self.manifest = copy.deepcopy(original)
                entries = self.manifest["credentials"]
                if modification == "duplicate-name":
                    entries[2]["name"] = entries[1]["name"]
                elif modification == "duplicate-service":
                    entries[2]["keychain_service"] = entries[1]["keychain_service"]
                elif modification == "duplicate-destination":
                    entries[2]["github_secret"] = entries[1]["github_secret"]
                else:
                    entries[0]["value"] = self.values["LOCAL_INSPECT"]
                self.write_manifest()
                code, _, hidden = self.cli("apply", "--yes")
                self.assertEqual(code, 1)
                hidden.assert_not_called()
                self.assert_no_secret_writes()

    def test_local_only_manifest_never_constructs_github_adapter(self):
        self.manifest.pop("github")
        self.manifest["credentials"] = [self.manifest["credentials"][0]]
        self.write_manifest()
        output = io.StringIO()
        with patch.object(setup, "KeychainStore", return_value=self.store), \
                patch.object(setup.getpass, "getpass", return_value=self.values["LOCAL_INSPECT"]), \
                contextlib.redirect_stdout(output):
            code = setup.main(["apply", "--yes", "--manifest", str(self.manifest_path),
                               "--receipt-dir", str(self.receipt_dir)])
        self.assertEqual(code, 0)
        self.assertEqual(len(self.store.values), 1)


if __name__ == "__main__":
    unittest.main()
