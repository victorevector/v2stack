#!/usr/bin/env python3
"""Use named macOS Keychain items without returning values or child output.

This is an accidental-disclosure guard, not isolation from the invoked program
or other code running as the same user. Review the command before injecting keys.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import subprocess
import sys


class CredentialUnavailable(Exception):
    pass


def read_secret(service: str, account: str) -> str:
    try:
        result = subprocess.run(
            ["/usr/bin/security", "find-generic-password", "-a", account,
             "-s", service, "-w"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
    except OSError:
        raise CredentialUnavailable from None
    if result.returncode:
        raise CredentialUnavailable
    # security adds a line terminator; do not strip arbitrary token characters.
    try:
        value = result.stdout.removesuffix(b"\n").decode("utf-8")
    except UnicodeDecodeError:
        raise CredentialUnavailable from None
    if not value or any(c in value for c in "\x00\r\n"):
        raise CredentialUnavailable
    return value


def child_environment() -> dict[str, str]:
    # Do not inherit unrelated cloud keys, shell startup hooks, or debug flags.
    env = {key: os.environ[key] for key in ("HOME", "TMPDIR", "LANG", "LC_ALL")
           if key in os.environ}
    env["PATH"] = "/usr/bin:/bin:/usr/sbin:/sbin"
    return env


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="action", required=True)
    check = subparsers.add_parser("check", help="Check retrieval, not API access")
    check.add_argument("--service", required=True)
    check.add_argument("--account", default="infra-mode")
    run = subparsers.add_parser("run", help="Run with no child output returned")
    run.add_argument("--account", default="infra-mode")
    run.add_argument("--secret", nargs=2, action="append", required=True,
                     metavar=("ENV", "SERVICE"))
    run.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)

    if args.action == "check":
        try:
            read_secret(args.service, args.account)
        except CredentialUnavailable:
            print("Credential unavailable; check the item and Keychain access.",
                  file=sys.stderr)
            return 1
        print("Credential retrieval available; provider access is not verified.")
        return 0

    command = args.command
    if command[:1] == ["--"]:
        command = command[1:]
    if not command or not Path(command[0]).is_absolute():
        parser.error("Use -- followed by an absolute trusted executable path.")
    env = child_environment()
    names: set[str] = set()
    reserved = {"HOME", "PATH", "TMPDIR", "LANG", "LC_ALL", "ENV", "BASH_ENV",
                "PYTHONPATH", "PYTHONHOME", "TF_LOG", "TF_LOG_PATH"}
    for name, _ in args.secret:
        if (not re.fullmatch(r"[A-Z][A-Z0-9_]*", name) or name in reserved
                or name.startswith(("LD_", "DYLD_")) or name in names):
            parser.error("Secret bindings need unique credential variable names.")
        names.add(name)
    try:
        for name, service in args.secret:
            env[name] = read_secret(service, args.account)
    except CredentialUnavailable:
        print("Credential unavailable; command was not started.", file=sys.stderr)
        return 1
    try:
        result = subprocess.run(command, env=env, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, check=False)
    except OSError:
        print("Command could not start; no child output was returned.", file=sys.stderr)
        return 1
    # Neither the argv nor exception details are printed. Callers must also
    # protect any files/network output the trusted command itself creates.
    code = result.returncode if result.returncode >= 0 else 128 - result.returncode
    print(f"Command exit status: {code}; child output suppressed.")
    return code


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("Interrupted; no credential output returned.", file=sys.stderr)
        raise SystemExit(130) from None
