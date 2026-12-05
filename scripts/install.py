#!/usr/bin/env python3
"""Install V² Stack into the selected harnesses' user skills directories."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory


HARNESS_DIRS = {
    "codex": Path(".agents/skills"),
    "claude": Path(".claude/skills"),
    "antigravity": Path(".gemini/config/skills"),
    "gemini": Path(".gemini/skills"),
}
COPY_RECORD = ".v2stack-copy"
COPY_IGNORES = (COPY_RECORD, "__pycache__", ".DS_Store")


PREVIOUS_REPOS = {
    "architect": "swe-mode",
    "create-verification-skill": "swe-mode",
    "maintain-verification-skill": "swe-mode",
    "swe-mode": "swe-mode",
    "infra-mode": "infra-mode",
    "product-mode": "product-mode",
    "product-sketch": "product-mode",
    "shape": "product-mode",
    "shape-change": "product-mode",
}


def is_previous_link(link):
    repo = PREVIOUS_REPOS.get(link.name)
    if not repo or not link.is_symlink():
        return False
    source = link.resolve()
    root = source.parent.parent
    if source != root / "skills" / link.name or not (root / ".git").exists():
        return False
    remote = subprocess.run(
        ["git", "-C", str(root), "config", "--local", "--get", "remote.origin.url"],
        env={key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
        capture_output=True,
        text=True,
    )
    slug = f"github.com/victorevector/{repo}"
    url = remote.stdout.strip().lower().rstrip("/").removesuffix(".git")
    return remote.returncode == 0 and url in {
        f"https://{slug}", f"ssh://git@{slug}", f"git@github.com:victorevector/{repo}",
    }


def link_state(link, source):
    if link.is_symlink():
        if link.resolve() == source:
            return "current"
        if is_previous_link(link):
            return "previous"
    elif not link.exists():
        return "missing"
    raise ValueError(f"Existing installation was preserved: {link}")


def link_skills(directory, sources):
    directory.mkdir(parents=True, exist_ok=True)
    for source in sources:
        link = directory / source.name
        state = link_state(link, source)
        if state == "current":
            continue
        if state == "previous":
            with TemporaryDirectory(dir=directory, prefix=".v2stack-") as staging:
                replacement = Path(staging) / source.name
                replacement.symlink_to(source, target_is_directory=True)
                replacement.replace(link)
        else:
            link.symlink_to(source, target_is_directory=True)
        print(f"Linked {link} -> {source}")


def skill_digest(directory):
    digest = hashlib.sha256()
    for entry in sorted(directory.rglob("*")):
        relative = entry.relative_to(directory)
        if any(part in COPY_IGNORES for part in relative.parts):
            continue
        if entry.is_symlink():
            raise ValueError(f"Unexpected link in skill: {entry}")
        digest.update(os.fsencode(relative) + b"\0")
        if entry.is_dir():
            digest.update(b"directory\0")
        elif entry.is_file():
            digest.update(bytes([entry.stat().st_mode & 0o111]))
            digest.update(hashlib.sha256(entry.read_bytes()).digest())
        else:
            raise ValueError(f"Unexpected file type in skill: {entry}")
    return digest.hexdigest()


def copy_state(target, source):
    if target.is_symlink() or not target.is_dir():
        state = link_state(target, source)
        return "missing" if state == "missing" else "replace"
    record = target / COPY_RECORD
    if not record.is_symlink() and record.is_file():
        installed = record.read_text().strip()
        if installed == skill_digest(target):
            return "current" if installed == skill_digest(source) else "replace"
    raise ValueError(f"Existing installation was preserved: {target}")


def copy_skills(directory, sources):
    directory.mkdir(parents=True, exist_ok=True)
    for source in sources:
        target = directory / source.name
        if copy_state(target, source) == "current":
            continue
        with TemporaryDirectory(dir=directory, prefix=".v2stack-") as staging:
            replacement = Path(staging) / source.name
            shutil.copytree(source, replacement, ignore=shutil.ignore_patterns(*COPY_IGNORES))
            (replacement / COPY_RECORD).write_text(skill_digest(replacement) + "\n")
            state = copy_state(target, source)
            if state == "current":
                continue
            # Keep the old installation beside the target until the new copy is in place.
            backup = Path(staging) / "previous"
            try:
                if state == "replace":
                    target.rename(backup)
                replacement.rename(target)
            except BaseException:
                has_backup = backup.exists() or backup.is_symlink()
                target_missing = not (target.exists() or target.is_symlink())
                if has_backup and target_missing:
                    backup.rename(target)
                raise
        print(f"Copied {source} -> {target}")


def install(destinations, skills):
    sources = sorted(entry.parent for entry in skills.glob("*/SKILL.md") if entry.is_file())
    if not sources:
        raise ValueError(f"No skills found in {skills}")
    for directory, use_copies in destinations:
        check_state = copy_state if use_copies else link_state
        for source in sources:
            check_state(directory / source.name, source)
    for directory, use_copies in destinations:
        install_skills = copy_skills if use_copies else link_skills
        install_skills(directory, sources)
        previous = directory / "shape-change"
        if skills / "shape" in sources and is_previous_link(previous):
            previous.unlink()
            print(f"Removed superseded link {previous}")
        print(f"{len(sources)} skills installed in {directory}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    destination = parser.add_mutually_exclusive_group()
    destination.add_argument(
        "--harness", choices=[*HARNESS_DIRS, "all"], action="append",
        help="harness to install for (repeatable, default: codex)",
    )
    destination.add_argument("--skills-dir", type=Path, help="install to one custom directory")
    args = parser.parse_args(argv)
    if args.skills_dir is not None:
        destinations = [(args.skills_dir.expanduser().absolute(), False)]
    else:
        harnesses = args.harness or ["codex"]
        selected = list(HARNESS_DIRS) if "all" in harnesses else list(dict.fromkeys(harnesses))
        home = Path.home()
        destinations = [(home / HARNESS_DIRS[name], name == "antigravity") for name in selected]
    try:
        install(destinations, Path(__file__).resolve().parents[1] / "skills")
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
