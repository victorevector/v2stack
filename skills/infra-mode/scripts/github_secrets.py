"""Repository-only Actions secret uploads through an existing local gh login.

Values travel only over stdin. Captured child output is never returned, including
errors. A successful upload confirms metadata presence, not secret readback.
This adapter trusts the selected gh executable and the operator's local login.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess


class GitHubError(Exception):
    """A safe-to-display failure without API bodies or credential values."""


def _repository(repo: str) -> None:
    owner = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?"
    if (not isinstance(repo, str)
            or not re.fullmatch(owner + r"/[A-Za-z0-9_.-]{1,100}", repo)
            or repo.split("/")[-1] in {".", ".."}):
        raise GitHubError("Use an exact OWNER/REPO repository name.")


def _secret_name(name: str) -> None:
    if (not isinstance(name, str) or not re.fullmatch(r"[A-Z_][A-Z0-9_]*", name)
            or name.startswith("GITHUB_")):
        raise GitHubError("Use an uppercase Actions secret name without the GITHUB_ prefix.")


def _environment() -> dict[str, str]:
    # Use gh's default local configuration/keychain, never ambient tokens or hosts.
    env = {key: os.environ[key] for key in ("HOME", "TMPDIR", "LANG", "LC_ALL")
           if key in os.environ}
    env.update(PATH="/usr/bin:/bin:/usr/sbin:/sbin", GH_PROMPT_DISABLED="1",
               GH_NO_UPDATE_NOTIFIER="1", GH_NO_EXTENSION_UPDATE_NOTIFIER="1")
    return env


class GitHubSecrets:
    def __init__(self, gh_path: str | None = None) -> None:
        candidate = gh_path if gh_path is not None else shutil.which("gh")
        if not isinstance(candidate, str) or not Path(candidate).is_absolute():
            raise GitHubError("GitHub CLI needs an absolute executable path and local login.")
        self.gh_path = candidate
        self._verified: dict[str, int] = {}

    def _run(self, arguments: list[str], value: str | None = None) -> subprocess.CompletedProcess:
        try:
            return subprocess.run(
                [self.gh_path, *arguments], input=value,
                stdin=subprocess.DEVNULL if value is None else None,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                env=_environment(), check=False, timeout=60,
            )
        except (OSError, ValueError, UnicodeError):
            raise GitHubError("GitHub command failed; child output was suppressed.") from None
        except subprocess.TimeoutExpired:
            raise GitHubError("GitHub command timed out; its outcome may be unknown.") from None

    def _get(self, endpoint: str, *, missing_ok: bool = False) -> dict | None:
        result = self._run(["api", "--hostname", "github.com", "--method", "GET",
                            "--include", endpoint])
        # --include supplies an HTTP status even when gh exits nonzero for a 404.
        headers, separator, body = result.stdout.partition("\n\n")
        status_line = headers.split("\n", 1)[0].removesuffix("\r")
        match = re.fullmatch(r"HTTP/\d(?:\.\d)? ([1-5]\d\d)(?: [^\r\n]*)?", status_line)
        if not separator or not match:
            raise GitHubError("GitHub returned an unrecognized response; output was suppressed.")
        status = int(match[1])
        if status == 404 and missing_ok:
            return None
        if result.returncode != 0 or status != 200:
            raise GitHubError(f"GitHub API request failed (HTTP {status}); output was suppressed.")
        try:
            data = json.loads(body)
        except (ValueError, TypeError):
            raise GitHubError("GitHub returned invalid metadata; output was suppressed.") from None
        if not isinstance(data, dict):
            raise GitHubError("GitHub returned invalid metadata; output was suppressed.")
        return data

    def verify_repository(self, repo: str, expected_id: int) -> None:
        _repository(repo)
        self._verified.pop(repo, None)
        if type(expected_id) is not int or expected_id <= 0:
            raise GitHubError("Repository identity requires a positive numeric ID.")
        data = self._get(f"repos/{repo}")
        permissions = data.get("permissions") if data else None
        if (not data or type(data.get("id")) is not int or data["id"] != expected_id
                or data.get("full_name") != repo or not isinstance(permissions, dict)
                or permissions.get("push") is not True):
            raise GitHubError("Exact repository identity and write access were not verified.")
        self._verified[repo] = expected_id

    def exists(self, repo: str, name: str) -> bool:
        _repository(repo)
        _secret_name(name)
        data = self._get(f"repos/{repo}/actions/secrets/{name}", missing_ok=True)
        if data is None:
            return False
        if data.get("name") != name:
            raise GitHubError("GitHub secret metadata did not match the requested name.")
        return True

    def upload(self, repo: str, name: str, value: str) -> None:
        _repository(repo)
        _secret_name(name)
        if not isinstance(value, str) or not value or "\x00" in value:
            raise GitHubError("Secret value is unavailable or invalid.")
        expected_id = self._verified.get(repo)
        if expected_id is None:
            raise GitHubError("Verify the repository ID before uploading a secret.")
        # Recheck identity just before the write, including after earlier uploads.
        self.verify_repository(repo, expected_id)
        # gh reads stdin when --body is omitted; it has no --stdin option.
        result = self._run(["secret", "set", name, "--app", "actions", "--repo",
                            f"github.com/{repo}"], value)
        if result.returncode != 0:
            raise GitHubError("GitHub secret upload failed; child output was suppressed.")
        if not self.exists(repo, name):
            raise GitHubError("Upload finished, but secret metadata could not be confirmed.")
