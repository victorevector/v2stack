"""Synthetic-only tests; never access the user's Keychain or cloud accounts."""

import contextlib
import io
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

import keychain_exec


class KeychainExecutionTests(unittest.TestCase):
    def invoke(self, argv):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = keychain_exec.main(argv)
        return code, output.getvalue()

    def test_retrieval_captures_output_and_preserves_value(self):
        with patch.object(keychain_exec.subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, b"synthetic-token\n", b"")
            self.assertEqual(keychain_exec.read_secret("service", "account"), "synthetic-token")
            self.assertEqual(run.call_args.kwargs["stdout"], subprocess.PIPE)
            self.assertEqual(run.call_args.kwargs["stderr"], subprocess.PIPE)
            self.assertNotIn("synthetic-token", str(run.call_args))

    def test_lookup_errors_are_not_returned(self):
        with patch.object(keychain_exec.subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 44, b"", b"synthetic-sensitive-error")
            code, output = self.invoke(["check", "--service", "missing"])
        self.assertEqual(code, 1)
        self.assertNotIn("synthetic-sensitive-error", output)

    def test_invalid_values_are_unavailable_without_output(self):
        for value in (b"", b"\n", b"synthetic\x00token\n", b"synthetic\ntoken\n", b"\xff\n"):
            with self.subTest(value=value), patch.object(keychain_exec.subprocess, "run") as run:
                run.return_value = subprocess.CompletedProcess([], 0, value, b"")
                code, output = self.invoke(["check", "--service", "test"])
                self.assertEqual(code, 1)
                self.assertNotIn("synthetic", output)

    def test_check_does_not_claim_provider_access(self):
        with patch.object(keychain_exec, "read_secret", return_value="synthetic-token"):
            code, output = self.invoke(["check", "--service", "test"])
        self.assertEqual(code, 0)
        self.assertIn("provider access is not verified", output)
        self.assertNotIn("synthetic-token", output)

    def test_missing_secret_prevents_command_start(self):
        with patch.object(keychain_exec, "read_secret", side_effect=keychain_exec.CredentialUnavailable), \
                patch.object(keychain_exec.subprocess, "run") as run:
            code, _ = self.invoke(["run", "--secret", "TOKEN", "missing", "--", sys.executable])
        self.assertEqual(code, 1)
        run.assert_not_called()

    def test_actual_child_receives_only_bound_keys_and_no_output_returns(self):
        # Use a real child and synthetic credentials, including intentional leaks
        # on both streams. Fail the command to exercise the diagnostic path too.
        program = (
            "import os,sys; "
            "assert os.environ['TOKEN']=='synthetic-token'; "
            "assert 'UNRELATED_SECRET' not in os.environ; "
            "assert 'TF_LOG' not in os.environ; "
            "print(os.environ['TOKEN']); "
            "print(os.environ['TOKEN'],file=sys.stderr); sys.exit(7)"
        )
        with patch.object(keychain_exec, "read_secret", return_value="synthetic-token"), \
                patch.dict(os.environ, {"UNRELATED_SECRET": "unrelated", "TF_LOG": "TRACE"}):
            code, output = self.invoke(["run", "--secret", "TOKEN", "test", "--",
                                        sys.executable, "-c", program])
        self.assertEqual(code, 7)
        self.assertNotIn("synthetic-token", output)
        self.assertNotIn("unrelated", output)

    def test_invalid_command_and_binding_fail_before_retrieval(self):
        for tail in (["--", "relative-command"], ["--", sys.executable]):
            variable = "TOKEN" if tail[-1] == "relative-command" else "PATH"
            with self.subTest(variable=variable), \
                    patch.object(keychain_exec, "read_secret") as read, \
                    contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    keychain_exec.main(["run", "--secret", variable, "test", *tail])
                read.assert_not_called()

    def test_process_error_is_sanitized(self):
        with patch.object(keychain_exec, "read_secret", return_value="synthetic-token"), \
                patch.object(keychain_exec.subprocess, "run", side_effect=OSError("synthetic-token")):
            code, output = self.invoke(["run", "--secret", "TOKEN", "test", "--", sys.executable])
        self.assertEqual(code, 1)
        self.assertNotIn("synthetic-token", output)


if __name__ == "__main__":
    unittest.main()
