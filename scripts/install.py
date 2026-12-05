#!/usr/bin/env python3
"""Link the skills in this checkout into Codex's user skills directory."""

import argparse
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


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


def install(directory):
    skills = Path(__file__).resolve().parents[1] / "skills"
    sources = sorted(entry.parent for entry in skills.glob("*/SKILL.md") if entry.is_file())
    if not sources:
        raise ValueError(f"No skills found in {skills}")
    for source in sources:
        link_state(directory / source.name, source)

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

    previous = directory / "shape-change"
    if skills / "shape" in sources and is_previous_link(previous):
        previous.unlink()
        print(f"Removed superseded link {previous}")
    print(f"{len(sources)} skills installed in {directory}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skills-dir", type=Path, default=Path.home() / ".agents" / "skills")
    try:
        install(parser.parse_args().skills_dir.expanduser().absolute())
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"{error}\n")
