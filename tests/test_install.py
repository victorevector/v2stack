import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from scripts.install import install, main


ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"


class InstallTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.destination = self.temp / "installed skills"

    def install(self, *, expect_success=True):
        result = subprocess.run(
            [sys.executable, ROOT / "scripts/install.py", "--skills-dir", self.destination],
            cwd=self.temp,
            capture_output=True,
            text=True,
        )
        if expect_success:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)

    def checkout(self, name, origin, *skills):
        path = self.temp / name
        subprocess.run(["git", "init", "--quiet", path], check=True)
        subprocess.run(["git", "-C", path, "remote", "add", "origin", origin], check=True)
        for skill in skills:
            entrypoint = path / "skills" / skill / "SKILL.md"
            entrypoint.parent.mkdir(parents=True)
            entrypoint.write_text(f"# {skill}\n")
        return path / "skills"

    def assert_installed(self, destination=None, *, copied=False):
        destination = destination or self.destination
        for entrypoint in SKILLS.glob("*/SKILL.md"):
            source = entrypoint.parent
            target = destination / source.name
            if copied:
                self.assertFalse(target.is_symlink(), target)
                self.assertEqual((target / "SKILL.md").read_bytes(), entrypoint.read_bytes())
            else:
                self.assertTrue(target.is_symlink(), target)
                self.assertEqual(target.resolve(), source)

    def install_for_harnesses(self, *args):
        with patch.object(Path, "home", return_value=self.temp), redirect_stdout(StringIO()):
            main(args)

    def test_default_installs_for_codex(self):
        self.install_for_harnesses()
        self.assert_installed(self.temp / ".agents/skills")
        self.assertEqual({path.name for path in self.temp.iterdir()}, {".agents"})

    def test_installs_only_selected_harnesses(self):
        self.install_for_harnesses("--harness", "claude", "--harness", "antigravity")
        self.assert_installed(self.temp / ".claude/skills")
        self.assert_installed(self.temp / ".gemini/config/skills", copied=True)
        self.assertTrue((self.temp / ".gemini/config/skills/infra-mode/scripts/secret_store.py").is_file())
        self.assertTrue(
            (self.temp / ".gemini/config/skills/create-verification-skill/references/feature-map.md").is_file()
        )
        self.assertFalse((self.temp / ".agents/skills").exists())
        self.assertFalse((self.temp / ".gemini/skills").exists())

    def test_all_installs_for_every_harness_and_can_be_repeated(self):
        for _ in range(2):
            self.install_for_harnesses("--harness", "all")
            for path in (".agents/skills", ".claude/skills", ".gemini/skills"):
                self.assert_installed(self.temp / path)
            self.assert_installed(self.temp / ".gemini/config/skills", copied=True)

    def test_antigravity_updates_its_copies_and_preserves_local_edits(self):
        skills = self.temp / "source"
        source = skills / "example/SKILL.md"
        source.parent.mkdir(parents=True)
        target = self.destination / "example/SKILL.md"
        destinations = [(self.destination, True)]
        with redirect_stdout(StringIO()):
            source.write_text("First version\n")
            install(destinations, skills)
            source.write_text("Second version\n")
            install(destinations, skills)
            self.assertEqual(target.read_text(), "Second version\n")
            target.write_text("Local edit\n")
            source.write_text("Third version\n")
            with self.assertRaisesRegex(ValueError, "Existing installation was preserved"):
                install(destinations, skills)
        self.assertEqual(target.read_text(), "Local edit\n")

    def test_all_checks_every_destination_before_linking(self):
        existing = self.temp / ".gemini/skills/v2stack"
        existing.mkdir(parents=True)
        entrypoint = existing / "SKILL.md"
        entrypoint.write_text("Personal skill\n")
        with redirect_stderr(StringIO()) as stderr, self.assertRaises(SystemExit) as failure:
            self.install_for_harnesses("--harness", "all")
        self.assertEqual(failure.exception.code, 1)
        self.assertIn(str(existing), stderr.getvalue())
        self.assertEqual(entrypoint.read_text(), "Personal skill\n")
        self.assertFalse((self.temp / ".agents").exists())
        self.assertFalse((self.temp / ".claude").exists())
        self.assertFalse((self.temp / ".gemini/config").exists())

    def test_fresh_and_repeated_install(self):
        self.install()
        self.assert_installed()
        self.install()
        self.assert_installed()

    def test_migrates_legacy_links(self):
        self.destination.mkdir()
        for repo, origin, skills in [
            (
                "product",
                "https://github.com/victorevector/product-mode.git",
                ["product-mode", "shape", "product-sketch"],
            ),
            (
                "swe",
                "git@github.com:victorevector/swe-mode.git",
                ["swe-mode", "architect", "create-verification-skill", "maintain-verification-skill"],
            ),
            (
                "infra",
                "https://github.com/victorevector/infra-mode.git",
                ["infra-mode"],
            ),
        ]:
            sources = self.checkout(repo, origin, *skills)
            for skill in skills:
                (self.destination / skill).symlink_to(sources / skill)
            if repo == "product":
                (self.destination / "shape-change").symlink_to(sources / "shape-change")
        self.install()
        self.assert_installed()
        self.assertFalse((self.destination / "shape-change").is_symlink())

    def test_conflict_preserves_entire_destination(self):
        self.destination.mkdir()
        owned = self.checkout("swe", "https://github.com/victorevector/swe-mode.git", "architect")
        foreign = self.checkout("custom", "https://github.com/example/product-mode.git", "shape")
        (self.destination / "architect").symlink_to(owned / "architect")
        (self.destination / "shape").symlink_to(foreign / "shape")
        self.install(expect_success=False)
        self.assertEqual({p.name for p in self.destination.iterdir()}, {"architect", "shape"})
        self.assertEqual((self.destination / "architect").resolve(), (owned / "architect").resolve())
        self.assertEqual((self.destination / "shape").resolve(), (foreign / "shape").resolve())


if __name__ == "__main__":
    unittest.main()
