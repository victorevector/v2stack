import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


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

    def assert_installed(self):
        for entrypoint in SKILLS.glob("*/SKILL.md"):
            source = entrypoint.parent
            link = self.destination / source.name
            self.assertTrue(link.is_symlink(), link)
            self.assertEqual(link.resolve(), source)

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
