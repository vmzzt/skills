"""The commands and pointers of the secure-review references hold: the reviewer's scans read the commits of
the branch, semgrep never sends metrics, a step number points at a step that exists, and no text or eval
names a removed in-house scanner (CONTRACT.md section 8).

Run: python3 -I core/security/secure-review/tests/test_references.py
"""
import glob
import os
import re
import unittest

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(SKILL)))
SECURITY = ("secure-coding", "secure-review", "agent-defense")
REMOVED = ("scan-diff", "scan_diff", "ci_workflow_scan", "instruction_scan", "dep_gate", "dep_inspect", "ci_trust")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def fast_lane():
    text = read(os.path.join(SKILL, "references", "tools.md"))
    return re.search(r"## Fast lane.*?```bash\n(.*?)```", text, re.S).group(1).replace("\\\n", " ")


class FastLane(unittest.TestCase):
    def test_gitleaks_reads_the_commits_of_the_branch(self):
        """With nothing staged, `--staged` prints "no leaks found" on a branch that holds a secret."""
        self.assertRegex(fast_lane(), r"(?m)^gitleaks git .*--log-opts=")

    def test_an_empty_merge_base_stops_the_scan(self):
        """`..HEAD` is an empty range: gitleaks reads 0 commits and exits 0."""
        for line in fast_lane().splitlines():
            if "--log-opts=" in line or "--baseline-commit" in line:
                self.assertIn("${base:?", line)

    def test_no_placeholder_that_the_shell_reads_as_a_redirect(self):
        code = "\n".join(line.split("#")[0] for line in fast_lane().splitlines())
        self.assertNotRegex(code, r"<[a-z]")

    def test_every_semgrep_scan_is_without_metrics(self):
        seen = 0
        for path in glob.glob(os.path.join(SKILL, "references", "*.md")):
            for line in read(path).splitlines():
                if re.search(r"semgrep scan -", line):
                    seen += 1
                    self.assertIn("--metrics=off", line, os.path.basename(path))
        self.assertGreater(seen, 0)


class Pointers(unittest.TestCase):
    def test_a_step_of_this_skill_exists_and_is_the_right_one(self):
        steps = dict(re.findall(r"(?m)^## Step (\d+)\. (.*)$", read(os.path.join(SKILL, "SKILL.md"))))
        expected = {("llm-top10.md", r"This skill \(step (\d+)\)"): "Fail-open",
                    ("llm-top10.md", r"grep list of step (\d+)"): "Mechanical pass",
                    ("ssdf-slsa.md", r"this skill's step (\d+) table"): "Mechanical pass",
                    ("ssdf-slsa.md", r"step (\d+) of this skill: no fail-open"): "Fail-open",
                    ("ssdf-slsa.md", r"variant hunt \(step (\d+)\)"): "Variant hunt",
                    ("variant-hunt.md", r"`secure-review` \(step (\d+)\)"): "Variant hunt",
                    ("dependencies.md", r"reading the diff \(step (\d+)\)"): "Dependencies"}
        for (name, pattern), title in expected.items():
            with self.subTest(file=name, pattern=pattern):
                found = re.search(pattern, " ".join(read(os.path.join(SKILL, "references", name)).split()))
                self.assertIsNotNone(found)
                self.assertTrue(steps.get(found.group(1), "").startswith(title), steps.get(found.group(1)))

    def test_no_removed_scanner_is_named(self):
        hits = []
        for skill in SECURITY:
            for path in (glob.glob(os.path.join(ROOT, "core", "security", skill, "**", "*.md"), recursive=True)
                         + glob.glob(os.path.join(ROOT, "evals", skill, "*.md"))):
                hits += [f"{os.path.relpath(path, ROOT)}: {name}" for name in REMOVED if name in read(path)]
        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main(verbosity=1)
