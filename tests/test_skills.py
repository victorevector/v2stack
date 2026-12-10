import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


def strip_fenced_code_blocks(text):
    lines = []
    fence = None
    for line in text.splitlines():
        stripped = line.lstrip()
        if fence is None:
            match = re.match(r"^(`{3,}|~{3,})", stripped)
            if match:
                fence = match.group(1)
                continue
            lines.append(line)
        else:
            if stripped.startswith(fence[0] * len(fence)) and stripped.strip(fence[0]) == "":
                fence = None
    return "\n".join(lines)


class SkillIntegrityTests(unittest.TestCase):
    def test_every_skill_has_matching_frontmatter(self):
        entrypoints = sorted(SKILLS.glob("*/SKILL.md"))
        self.assertTrue(entrypoints)
        for entrypoint in entrypoints:
            text = entrypoint.read_text()
            self.assertTrue(text.startswith("---\n"), entrypoint)
            _, frontmatter, _ = text.split("---\n", 2)
            fields = {}
            for line in frontmatter.splitlines():
                if ":" in line:
                    key, value = line.split(":", 1)
                    fields[key.strip()] = value.strip()
            self.assertEqual(fields.get("name"), entrypoint.parent.name, entrypoint)
            self.assertTrue(fields.get("description"), entrypoint)

    def test_relative_markdown_links_resolve(self):
        docs = [ROOT / "README.md", *sorted(SKILLS.rglob("*.md"))]
        for doc in docs:
            body = strip_fenced_code_blocks(doc.read_text())
            for raw_target in LINK_RE.findall(body):
                target = raw_target.strip()
                if target.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                path_part = target.split("#", 1)[0]
                if not path_part:
                    continue
                resolved = (doc.parent / path_part).resolve()
                self.assertTrue(resolved.exists(), f"Broken link {target!r} in {doc}")


if __name__ == "__main__":
    unittest.main()
