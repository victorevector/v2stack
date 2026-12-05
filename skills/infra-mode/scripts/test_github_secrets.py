"""Synthetic subprocess responses only; no credential reads or GitHub writes."""

import contextlib
import io
import json
import os
import subprocess
import unittest
from unittest.mock import patch

from github_secrets import GitHubError, GitHubSecrets


REPO = "example/meal-planner"
REPO_ID = 12345
SECRET = "INFRA_TOKEN"
VALUE = "synthetic-sensitive-value"


def response(status=200, data=None, code=None):
    return subprocess.CompletedProcess(
        [], (0 if status == 200 else 1) if code is None else code,
        f"HTTP/2.0 {status} Status\nContent-Type: application/json\n\n{json.dumps(data)}",
        VALUE,
    )


def repository(**overrides):
    return response(data={"id": REPO_ID, "full_name": REPO,
                          "permissions": {"push": True}, **overrides})


class GitHubSecretsTests(unittest.TestCase):
    def setUp(self):
        self.client = GitHubSecrets("/trusted/bin/gh")
        self.mock = patch("github_secrets.subprocess.run")
        self.run = self.mock.start()
        self.addCleanup(self.mock.stop)

    def assert_safe_failure(self, operation):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            with self.assertRaises(GitHubError) as failure:
                operation()
        self.assertNotIn(VALUE, str(failure.exception))
        self.assertEqual(output.getvalue(), "")

    def test_cli_discovery_and_relative_paths(self):
        with patch("github_secrets.shutil.which", return_value="/trusted/bin/gh"):
            self.assertEqual(GitHubSecrets().gh_path, "/trusted/bin/gh")
        with patch("github_secrets.shutil.which", return_value=None):
            self.assert_safe_failure(GitHubSecrets)
        self.assert_safe_failure(lambda: GitHubSecrets("relative/gh"))
        self.run.assert_not_called()

    def test_invalid_repository_paths_fail_before_subprocess(self):
        for repo in ("https://github.com/a/b", "github.com/a/b", "a/b/c", "a/..",
                     "a/b?x=y", "a/b\n", "-owner/repo", "a/{repo}", None):
            with self.subTest(repo=repo):
                self.assert_safe_failure(lambda: self.client.verify_repository(repo, REPO_ID))
                self.assert_safe_failure(lambda: self.client.exists(repo, SECRET))
                self.assert_safe_failure(lambda: self.client.upload(repo, SECRET, VALUE))
        self.run.assert_not_called()

    def test_invalid_secret_names_fail_before_subprocess(self):
        for name in ("", "--body", "token", "1TOKEN", "GITHUB_TOKEN", "TOKEN/other",
                     "TOKEN\n", None):
            with self.subTest(name=name):
                self.assert_safe_failure(lambda: self.client.exists(REPO, name))
                self.assert_safe_failure(lambda: self.client.upload(REPO, name, VALUE))
        self.run.assert_not_called()

    def test_repository_identity_and_push_permission_are_required(self):
        for data in ({"id": 999}, {"id": str(REPO_ID)}, {"full_name": "example/other"},
                     {"permissions": {}}, {"permissions": {"push": False}},
                     {"permissions": {"push": "true"}}):
            with self.subTest(data=data):
                self.run.return_value = repository(**data)
                self.assert_safe_failure(lambda: self.client.verify_repository(REPO, REPO_ID))
        for expected_id in (True, 0, -1, "12345"):
            self.assert_safe_failure(lambda: self.client.verify_repository(REPO, expected_id))

    def test_verification_pins_host_and_only_uses_local_login(self):
        self.run.return_value = repository()
        with patch.dict(os.environ, {"HOME": "/operator", "GH_HOST": "other.invalid",
                                    "GH_DEBUG": "api", "GH_TOKEN": VALUE,
                                    "GITHUB_TOKEN": VALUE, "GH_ENTERPRISE_TOKEN": VALUE,
                                    "GH_CONFIG_DIR": "/other", "UNRELATED_SECRET": VALUE}):
            self.client.verify_repository(REPO, REPO_ID)
        args, kwargs = self.run.call_args
        self.assertEqual(args[0], ["/trusted/bin/gh", "api", "--hostname", "github.com",
                                  "--method", "GET", "--include", f"repos/{REPO}"])
        self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
        self.assertEqual(kwargs["env"]["HOME"], "/operator")
        self.assertEqual(kwargs["env"]["GH_PROMPT_DISABLED"], "1")
        self.assertNotIn(VALUE, str(kwargs["env"]))
        self.assertNotIn("GH_HOST", kwargs["env"])
        self.assertNotIn("GH_DEBUG", kwargs["env"])
        self.assertNotIn("GH_CONFIG_DIR", kwargs["env"])

    def test_metadata_presence_and_404_absence(self):
        self.run.side_effect = [response(data={"name": SECRET}), response(404)]
        self.assertTrue(self.client.exists(REPO, SECRET))
        self.assertFalse(self.client.exists(REPO, SECRET))
        self.assertEqual(self.run.call_args.args[0][-1], f"repos/{REPO}/actions/secrets/{SECRET}")

    def test_only_structured_404_means_absence(self):
        for status in (401, 403, 429, 500):
            self.run.return_value = response(status, {"message": VALUE})
            self.assert_safe_failure(lambda: self.client.exists(REPO, SECRET))
        self.run.return_value = subprocess.CompletedProcess([], 1, "", "HTTP 404 " + VALUE)
        self.assert_safe_failure(lambda: self.client.exists(REPO, SECRET))

    def test_invalid_metadata_is_suppressed(self):
        for result in (response(data=[]), response(data={"name": "OTHER"}),
                       subprocess.CompletedProcess([], 0, "HTTP/2.0 200 OK\n\n" + VALUE, VALUE)):
            self.run.return_value = result
            self.assert_safe_failure(lambda: self.client.exists(REPO, SECRET))

    def test_upload_requires_verified_repository_and_valid_value(self):
        self.assert_safe_failure(lambda: self.client.upload(REPO, SECRET, VALUE))
        for value in ("", None, "invalid\x00value"):
            self.assert_safe_failure(lambda: self.client.upload(REPO, SECRET, value))
        self.run.assert_not_called()

    def test_upload_uses_stdin_and_confirms_metadata_without_returning_output(self):
        self.run.side_effect = [repository(), repository(),
                                subprocess.CompletedProcess([], 0, VALUE, VALUE),
                                response(data={"name": SECRET})]
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            self.client.verify_repository(REPO, REPO_ID)
            self.assertIsNone(self.client.upload(REPO, SECRET, VALUE + "\n"))
        self.assertEqual(output.getvalue(), "")
        upload = self.run.call_args_list[2]
        self.assertEqual(upload.args[0], ["/trusted/bin/gh", "secret", "set", SECRET,
                                         "--app", "actions", "--repo", f"github.com/{REPO}"])
        self.assertEqual(upload.kwargs["input"], VALUE + "\n")
        self.assertIsNone(upload.kwargs["stdin"])
        self.assertEqual(upload.kwargs["stdout"], subprocess.PIPE)
        self.assertEqual(upload.kwargs["stderr"], subprocess.PIPE)
        self.assertNotIn(VALUE, str(upload.args[0]))
        self.assertNotIn(VALUE, str(upload.kwargs["env"]))

    def test_identity_change_prevents_upload(self):
        self.run.side_effect = [repository(), repository(id=999)]
        self.client.verify_repository(REPO, REPO_ID)
        self.assert_safe_failure(lambda: self.client.upload(REPO, SECRET, VALUE))
        self.assertEqual(self.run.call_count, 2)
        self.assert_safe_failure(lambda: self.client.upload(REPO, SECRET, VALUE))
        self.assertEqual(self.run.call_count, 2)

    def test_failed_upload_is_sanitized_and_does_not_claim_success(self):
        self.run.side_effect = [repository(), repository(),
                                subprocess.CompletedProcess([], 1, VALUE, VALUE)]
        self.client.verify_repository(REPO, REPO_ID)
        self.assert_safe_failure(lambda: self.client.upload(REPO, SECRET, VALUE))
        self.assertEqual(self.run.call_count, 3)

    def test_metadata_missing_after_write_is_a_failure(self):
        self.run.side_effect = [repository(), repository(),
                                subprocess.CompletedProcess([], 0, VALUE, VALUE), response(404)]
        self.client.verify_repository(REPO, REPO_ID)
        self.assert_safe_failure(lambda: self.client.upload(REPO, SECRET, VALUE))

    def test_process_errors_and_timeout_do_not_disclose_output(self):
        for error in (OSError(VALUE), UnicodeError(VALUE),
                      subprocess.TimeoutExpired([VALUE], 60, output=VALUE, stderr=VALUE)):
            self.run.side_effect = error
            self.assert_safe_failure(lambda: self.client.exists(REPO, SECRET))


if __name__ == "__main__":
    unittest.main()
