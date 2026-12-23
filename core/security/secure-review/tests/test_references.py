"""The commands and pointers of the secure-review references hold: the reviewer's scans read the commits of
the branch, semgrep never sends metrics, a step number points at a step that exists, and no text or eval
names a removed in-house scanner (CONTRACT.md section 8).

Run: python3 -I core/security/secure-review/tests/test_references.py
"""
import glob
import os
import re
import subprocess
import tempfile
import unittest

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(SKILL)))
SECURITY = ("secure-coding", "secure-review", "agent-defense")
REMOVED = ("scan-diff", "scan_diff", "ci_workflow_scan", "instruction_scan.py", "dep_gate", "dep_inspect", "ci_trust")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def fast_lane():
    text = read(os.path.join(SKILL, "references", "tools.md"))
    return re.search(r"## Fast lane.*?```bash\n(.*?)```", text, re.S).group(1).replace("\\\n", " ")


class FastLane(unittest.TestCase):
    def test_gitleaks_reads_the_commits_of_the_branch(self):
        """With nothing staged, `--staged` prints "no leaks found" on a branch that holds a secret."""
        self.assertRegex(fast_lane(), r"(?m)^[^#\n]*gitleaks git .*--log-opts=")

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


class FastLaneRun(unittest.TestCase):
    """The block run in a throwaway repository with stub scanners: what the review trusts comes from the base."""

    def run_block(self, target="base", tmpdir=None):
        with tempfile.TemporaryDirectory(prefix="secrev-") as d:
            work, bin_dir = os.path.join(d, "w"), os.path.join(d, "bin")
            os.makedirs(bin_dir)
            env = dict(os.environ, PATH=bin_dir + os.pathsep + os.environ["PATH"], GIT_AUTHOR_NAME="t",
                       GIT_AUTHOR_EMAIL="t@example.com", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")

            def git(*args):
                return subprocess.run(["git", "-C", work, *args], check=True, capture_output=True, text=True,
                                      env=env).stdout.strip()

            def put(text):
                os.makedirs(os.path.join(work, ".semgrep"), exist_ok=True)
                for name in (".gitleaks.toml", ".semgrep/r.yml"):
                    with open(os.path.join(work, name), "w") as f:
                        f.write(text)
                git("add", "-A")
                git("commit", "-q", "-m", text)

            stub = ('#!/usr/bin/env python3\nimport os, sys\nprint(os.path.basename(sys.argv[0]), *sys.argv[1:])\nprint("cwd:", sorted(os.listdir()))\n'
                    'a = sys.argv\nif "--config" in a:\n    p = a[a.index("--config") + 1]\n'
                    '    p = os.path.join(p, "r.yml") if os.path.isdir(p) else p\n    print("config:", open(p).read())\n')
            for tool in ("gitleaks", "semgrep", "osv-scanner", "zizmor", "actionlint"):
                with open(os.path.join(bin_dir, tool), "w") as f:
                    f.write(stub)
                os.chmod(os.path.join(bin_dir, tool), 0o755)
            subprocess.run(["git", "init", "-q", "-b", "base", work], check=True, env=env)
            put("trusted")
            base = git("rev-parse", "HEAD")
            git("checkout", "-q", "-b", "feature")
            put("hostile")
            script = fast_lane().replace("target=origin/main", f"target={target}")
            r = subprocess.run(["bash", "-c", script], cwd=work, capture_output=True, text=True,
                               env=dict(env, TMPDIR=tmpdir) if tmpdir else env)
            return base, git("rev-parse", "HEAD"), r.stdout

    def test_review_scans_the_branch_with_the_config_of_the_base(self):
        base, head, out = self.run_block()
        self.assertEqual(out.count("config: trusted"), 2, out)
        self.assertNotIn("hostile", out)
        review = next(x for x in out.splitlines() if x.startswith("gitleaks") and "--log-opts" in x)
        for part in (f"--remerge-diff --text {base}..{head}", "--ignore-gitleaks-allow", "--gitleaks-ignore-path", "--redact", " -v "):
            self.assertIn(part, review)
        self.assertTrue(review.endswith("/.git"), review)
        self.assertIn("cwd: ['gitleaks.toml']", out, "an `extend` path is resolved from the current folder")
        semgrep = next(x for x in out.splitlines() if x.startswith("semgrep"))
        for part in (f"--baseline-commit {base}", "--metrics=off", "--disable-nosem", "--x-ignore-semgrepignore-files", "--error"):
            self.assertIn(part, semgrep)

    def test_no_temporary_folder_runs_no_scan(self):
        """With an empty `$trusted`, the scans of the review ran in the folder of the branch, not in the clean one."""
        _, _, out = self.run_block(tmpdir="/nonexistent/tmp")
        self.assertNotIn("--log-opts", out)
        self.assertNotIn("semgrep scan", out)

    def test_no_merge_base_runs_no_scan(self):
        _, _, out = self.run_block(target="nope")
        self.assertNotIn("--log-opts", out)
        self.assertNotIn("semgrep", out)

    def test_a_tool_that_read_nothing_is_not_covered(self):
        text = " ".join(read(os.path.join(SKILL, "references", "tools.md")).split())
        for needle in ("`0 commits scanned` on that line is `not covered: gitleaks",
                       "`Targets scanned: 0` in semgrep while code changed is `not covered: semgrep`",
                       "Exit 127 (error, for example no network) or 128 (no package source found) is `not covered: osv-scanner"):
            self.assertIn(needle, text)

    def test_changed_files_never_become_options_and_an_empty_list_scans_nothing(self):
        line = next(x for x in read(os.path.join(SKILL, "references", "static-analysis.md")).splitlines() if "xargs" in x)
        self.assertRegex(line, r"-z .*--no-renames .*\| xargs -0 -r semgrep scan .* --$")


class ToolsThatCannotRun(unittest.TestCase):
    """A tool with a condition is never a bare step of the R3 row: it has a condition, a trade and a line to copy."""

    def table(self):
        text = read(os.path.join(SKILL, "references", "tools.md"))
        rows = re.search(r"## When a tool cannot run\n(.*?)\n## ", text, re.S).group(1).splitlines()
        cells = [[c.strip() for c in r.strip("|").split("|")] for r in rows if r.startswith("|")]
        self.assertEqual(cells[0], ["Tool", "Runs only when", "Accepted trade", 'Line for "Not covered"'])
        return {c[0]: c[1:] for c in cells[2:]}

    def test_an_r3_tool_names_its_condition_trade_and_line(self):
        table = self.table()
        for tool, condition, trade in (("ZAP baseline", "127.0.0.1", "request matrix by hand"), ("CodeQL", "license", "semgrep with flow")):
            with self.subTest(tool=tool):
                self.assertIn(condition, table[tool][0])
                self.assertIn(trade, table[tool][1])
                self.assertRegex(table[tool][2], rf"^`not covered: {tool.split()[0]}, .+`$")
        self.assertIn("mutation of the security code", table["ZAP baseline"][1])
        self.assertRegex(next(v for k, v in table.items() if k.startswith("any other"))[2], r"^`not covered: <tool>, not installed")

    def test_the_r3_row_asks_for_no_tool_without_its_condition(self):
        row = next(x for x in read(os.path.join(SKILL, "SKILL.md")).splitlines() if x.startswith("| R3 |"))
        for step in row.split("|")[2].split(";"):
            if "ZAP" in step or "CodeQL" in step:
                self.assertIn("only when", step)
        self.assertIn("never a required step", " ".join(read(os.path.join(SKILL, "SKILL.md")).split()))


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
