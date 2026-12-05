#!/usr/bin/env python3
"""Configure named credentials once, through hidden input or a private JSON file.

Values stay inside this process, native Keychain calls, and GitHub CLI stdin.
This is trusted local tooling, not isolation from arbitrary same-user code.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import fcntl
import getpass
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import warnings

from github_secrets import GitHubError, GitHubSecrets
from secret_store import KeychainStore, StoreError

LIMIT = 1024 * 1024
NAME = r"[A-Z][A-Z0-9_]{0,99}"
REFERENCE = r"[A-Za-z0-9][A-Za-z0-9._/-]{0,199}"


class SetupError(Exception):
    """Messages are safe to return; never include input values or raw errors."""


def unique_object(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise SetupError("Duplicate JSON fields are not allowed.")
        result[name] = value
    return result


def decode_json(data):
    try:
        return json.loads(data, object_pairs_hook=unique_object)
    except (ValueError, UnicodeError):
        raise SetupError("Invalid JSON; contents were not displayed.") from None


def load_manifest(path):
    with open(path, "rb") as stream:
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise SetupError("Manifest exceeds the size limit.")
    manifest = decode_json(data)
    if (not isinstance(manifest, dict) or manifest.get("version") != 1
            or set(manifest) - {"version", "project", "environment", "github", "credentials"}):
        raise SetupError("Unsupported manifest schema; manifests contain references only.")
    for field in ("project", "environment"):
        if not isinstance(manifest.get(field), str) or not re.fullmatch(REFERENCE, manifest[field]):
            raise SetupError("Invalid project or environment reference.")
    entries = manifest.get("credentials")
    if not isinstance(entries, list) or not 1 <= len(entries) <= 32:
        raise SetupError("Manifest must declare 1 to 32 credentials.")
    names, services, destinations = set(), set(), set()
    for entry in entries:
        if (not isinstance(entry, dict) or set(entry) - {"name", "purpose", "keychain_service", "github_secret"}
                or not isinstance(entry.get("name"), str) or not re.fullmatch(NAME, entry["name"])
                or not isinstance(entry.get("keychain_service"), str)
                or not re.fullmatch(REFERENCE, entry["keychain_service"])
                or not isinstance(entry.get("purpose"), str) or not 1 <= len(entry["purpose"]) <= 240
                or not entry["purpose"].isascii() or not entry["purpose"].isprintable()):
            raise SetupError("Invalid credential metadata; values do not belong in the manifest.")
        if entry["name"] in names or entry["keychain_service"] in services:
            raise SetupError("Credential names and Keychain references must be unique.")
        names.add(entry["name"])
        services.add(entry["keychain_service"])
        if "github_secret" in entry:
            secret = entry["github_secret"]
            if not isinstance(secret, str) or not re.fullmatch(NAME, secret) or secret.startswith("GITHUB_") or secret in destinations:
                raise SetupError("Invalid or repeated GitHub secret destination.")
            destinations.add(secret)
    github = manifest.get("github")
    if destinations:
        if (not isinstance(github, dict) or set(github) != {"repository", "repository_id"}
                or not isinstance(github["repository"], str)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+", github["repository"])
                or type(github["repository_id"]) is not int or github["repository_id"] <= 0):
            raise SetupError("GitHub destinations require the exact repository name and numeric ID.")
    elif github is not None:
        raise SetupError("Remove the unused GitHub destination.")
    return manifest


def digest(manifest):
    return hashlib.sha256(json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def in_repository(path):
    return any((parent / ".git").exists() for parent in [path.parent, *path.parents])


def check_private_file(info):
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or info.st_mode & 0o077 or info.st_nlink != 1):
        raise SetupError("Use an owned regular file with mode 0600 and no hard links.")


def private_read(path):
    if in_repository(path.resolve()):
        raise SetupError("Private input and receipts must be outside Git repositories.")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        check_private_file(info)
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise SetupError("Private file exceeds the size limit.")
    return data, (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)


def valid_value(value):
    if (not isinstance(value, str) or not value or len(value.encode("utf-8")) > 16384
            or any(c in value for c in "\x00\r\n")):
        raise SetupError("Each value must be a nonempty single-line UTF-8 token of at most 16 KiB.")
    return value


def load_values(path, manifest):
    data, identity = private_read(path)
    values = decode_json(data)
    names = {entry["name"] for entry in manifest["credentials"]}
    if not isinstance(values, dict) or set(values) - names:
        raise SetupError("Input contains undeclared credential names.")
    for value in values.values():
        valid_value(value)
    return values, identity


def hidden_value(name):
    # getpass otherwise falls back to echoing input on some terminals.
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            return valid_value(getpass.getpass(f"{name} (hidden): "))
        except (getpass.GetPassWarning, EOFError):
            raise SetupError("Hidden input is unavailable; use your own Terminal or a private import file.") from None


def show_plan(manifest):
    print(f"Configure {manifest['project']} / {manifest['environment']}")
    for entry in manifest["credentials"]:
        destination = f"Keychain: {entry['keychain_service']}"
        if "github_secret" in entry:
            destination += f"; GitHub Actions: {manifest['github']['repository']} / {entry['github_secret']}"
        print(f"  {entry['name']}: {entry['purpose']}\n    {destination}")


def private_directory(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = path.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or info.st_mode & 0o077 or in_repository(path.resolve() / "receipt.json")):
        raise SetupError("Receipt directory must be private, owned, and outside Git repositories.")


@contextmanager
def receipt_lock(directory):
    private_directory(directory)
    fd = os.open(directory / ".setup.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as lock:
        check_private_file(os.fstat(lock.fileno()))
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SetupError("Another setup is running; retry after it finishes.") from None
        yield


def save_receipt(path, state):
    fd, temporary = tempfile.mkstemp(prefix=".receipt-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(state, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_receipt(path, manifest):
    if not path.exists() and not path.is_symlink():
        return {"manifest_sha256": digest(manifest), "stored": [], "uploaded": [], "pending": []}
    data, _ = private_read(path)
    state = decode_json(data)
    if (not isinstance(state, dict) or set(state) != {"manifest_sha256", "stored", "uploaded", "pending"}
            or state["manifest_sha256"] != digest(manifest)
            or any(not isinstance(state[k], list) or any(not isinstance(v, str) for v in state[k])
                   for k in ("stored", "uploaded", "pending"))):
        raise SetupError("Receipt is invalid; inspect its non-secret metadata before retrying.")
    allowed = {entry["name"] for entry in manifest["credentials"]}
    if set(state["stored"] + state["uploaded"] + state["pending"]) - allowed:
        raise SetupError("Receipt contains unknown references.")
    return state


def configure(manifest, *, store, github, receipt_dir, supplied=None, prompt=hidden_value,
              replace_existing=False, refresh=False):
    """Resume immutable Keychain references; receipts contain names/status only."""
    with receipt_lock(receipt_dir):
        receipt = receipt_dir / (digest(manifest) + ".json")
        state = read_receipt(receipt, manifest)
        repo = manifest.get("github", {}).get("repository")
        present = {}
        if repo:
            github.verify_repository(repo, manifest["github"]["repository_id"])
            for entry in manifest["credentials"]:
                if "github_secret" in entry:
                    exists = github.exists(repo, entry["github_secret"])
                    present[entry["name"]] = exists
                    if (exists and entry["name"] not in state["uploaded"]
                            and entry["name"] not in state["pending"] and not replace_existing):
                        raise SetupError("A destination secret already exists without this setup's receipt. Use --replace-existing only after reviewing the plan.")
        values, existing_items = {}, set()
        for entry in manifest["credentials"]:
            name = entry["name"]
            existing = store.get(entry["keychain_service"])
            if existing is not None:
                valid_value(existing)
                existing_items.add(name)
            provided = (supplied or {}).get(name)
            if existing is not None and provided is not None and not hmac.compare_digest(existing.encode(), provided.encode()):
                raise SetupError("A Keychain item has a different value; use a new versioned reference for rotation.")
            if provided is not None:
                value = provided
            elif existing is not None:
                value = existing
            elif supplied is not None:
                raise SetupError("Import is missing a required value not already stored in Keychain.")
            else:
                value = prompt(name)
            values[name] = valid_value(value)
        # Validate all input before starting writes. Save progress after every
        # destination; never undo a successful secret write after partial failure.
        for entry in manifest["credentials"]:
            name = entry["name"]
            if name not in existing_items:
                store.put(entry["keychain_service"], values[name])
                if store.get(entry["keychain_service"]) != values[name]:
                    raise SetupError("Keychain verification failed; setup remains incomplete.")
            if name not in state["stored"]:
                state["stored"].append(name)
            save_receipt(receipt, state)
            print(f"{name}: Keychain verified")
        for entry in manifest["credentials"]:
            name = entry["name"]
            if "github_secret" not in entry:
                continue
            if (name in state["uploaded"] and present[name] and name in existing_items
                    and name not in state["pending"] and not refresh):
                print(f"{name}: prior GitHub upload recorded; destination still present")
                continue
            if name not in state["pending"]:
                state["pending"].append(name)
            save_receipt(receipt, state)
            github.upload(repo, entry["github_secret"], values[name])
            if name not in state["uploaded"]:
                state["uploaded"].append(name)
            state["pending"].remove(name)
            save_receipt(receipt, state)
            print(f"{name}: GitHub upload accepted; metadata present")
        print("Setup complete. Provider authentication and workflow use are separate checks.")


def create_template(path, manifest):
    if in_repository(path.resolve()):
        raise SetupError("Create the private import file outside Git repositories.")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump({entry["name"]: "" for entry in manifest["credentials"]}, stream, indent=2)
        stream.write("\n")
    print("Created an owner-only JSON template. Fill it locally; do not upload its contents.")


def remove_import(path, expected):
    info = path.lstat()
    identity = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
    if identity != expected or not stat.S_ISREG(info.st_mode):
        raise SetupError("Setup completed, but the import changed; it was not deleted.")
    path.unlink()
    print("Import file removed; editor, backup, and clipboard copies are not erased.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "apply", "template"))
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--from-file", type=Path)
    parser.add_argument("--delete-import", action="store_true")
    parser.add_argument("--output", type=Path, help="Private template output path")
    parser.add_argument("--yes", action="store_true", help="Configure the displayed destinations without another confirmation")
    parser.add_argument("--replace-existing", action="store_true", help="Allow replacing pre-existing GitHub destinations")
    parser.add_argument("--refresh", action="store_true", help="Re-upload previously recorded destinations")
    parser.add_argument("--receipt-dir", type=Path, default=Path.home() / "Library/Application Support/infra-mode/setup")
    args = parser.parse_args(argv)
    try:
        manifest = load_manifest(args.manifest)
        if args.action == "template":
            if args.output is None:
                raise SetupError("Template creation needs --output outside the repository.")
            create_template(args.output.expanduser(), manifest)
            return 0
        show_plan(manifest)
        if args.action == "plan":
            return 0
        if args.delete_import and not args.from_file:
            raise SetupError("--delete-import requires --from-file.")
        if args.replace_existing:
            print("Existing GitHub secrets at these destinations may be replaced.")
        if not args.yes and input("Configure these destinations? [y/N] ").lower() != "y":
            print("No credentials configured.")
            return 0
        supplied, identity = (None, None)
        if args.from_file:
            args.from_file = args.from_file.expanduser()
            supplied, identity = load_values(args.from_file, manifest)
        configure(manifest, store=KeychainStore(),
                  github=GitHubSecrets() if manifest.get("github") else None,
                  receipt_dir=args.receipt_dir.expanduser(), supplied=supplied,
                  replace_existing=args.replace_existing, refresh=args.refresh)
        if args.delete_import:
            remove_import(args.from_file, identity)
        return 0
    except (SetupError, StoreError, GitHubError) as error:
        print(str(error), file=sys.stderr)
        return 1
    except (OSError, ValueError, EOFError):
        print("Setup could not complete; check local file access and configuration. No raw error or value was displayed.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("Interrupted; rerun to resume recorded setup.", file=sys.stderr)
        raise SystemExit(130) from None
    except Exception:
        # Native/CLI error objects must not turn into credential-bearing traces.
        print("Setup failed unexpectedly; raw diagnostics were suppressed.", file=sys.stderr)
        raise SystemExit(1) from None
