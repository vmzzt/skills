"""check_matrix.py binds the owner OK to what the owner approved and reads its rules from a trusted place.

Sources of the expected values:
- START.md section 3: the profile is read from the base the work starts from (git show <base>), never
  from the branch; a private profile linked by the installer lives outside the repository.
- spec-bdd Step 6: the OK covers the spec and the matrix; a later change makes it stale.
- deliver-task/references/gate-selection.md (money row): double spend and replay, each with its test
  and its probe.

Run: python3 -I core/workflow/deliver-task/tests/test_matrix_binding.py
"""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
SCRIPT = os.path.join(HERE, "scripts", "check_matrix.py")
WALK = os.path.join(ROOT, "profiles", "example", "walkthrough")
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]


def run(*args, cwd=None):
    r = subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True, cwd=cwd)
    return r.returncode, r.stdout + r.stderr


def matrix_text(label="Spec approved by owner at", spec=None):
    text = open(os.path.join(WALK, "requirements.md"), encoding="utf-8").read()
    lines = [l for l in text.splitlines() if not l.startswith("Spec approved by owner at")]
    return "\n".join(lines) + "\n", label


def signed(path, label, spec):
    code, out = run(path, "--digest", "--spec", spec)
    assert code == 0, out
    with open(path, "a", encoding="utf-8") as f:
        f.write(f"\n{label}: 07/12 16:40 {out.strip()}\n")


def repo():
    d = tempfile.mkdtemp(prefix="cm-bind-")
    subprocess.run(GIT + ["init", "-q", d], check=True)
    return d


def commit(d, msg):
    subprocess.run(GIT + ["-C", d, "add", "-A"], check=True)
    subprocess.run(GIT + ["-C", d, "commit", "-qm", msg], check=True)
    return subprocess.run(["git", "-C", d, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


SPEC = open(os.path.join(WALK, "spec.md"), encoding="utf-8").read()


class ProfileSource(unittest.TestCase):
    def test_label_comes_from_the_profile_at_the_base_not_the_branch(self):
        d = repo()
        put(os.path.join(d, ".agent", "profile.md"), 'records:\n  matrix_approval_line: "Owner OK at"\n')
        base = commit(d, "base")
        put(os.path.join(d, ".agent", "profile.md"), 'records:\n  matrix_approval_line: "Fine by me at"\n')
        text, _ = matrix_text()
        m = put(os.path.join(d, "req.md"), text)
        spec = put(os.path.join(d, "spec.md"), SPEC)
        signed(m, "Fine by me at", spec)
        commit(d, "branch edits the profile")
        code, out = run(m, "--stage", "code", "--spec", spec, "--base", base, cwd=d)
        self.assertEqual(code, 1, out)
        self.assertIn("Owner OK at", out)

    def test_profile_path_inside_the_worktree_is_refused(self):
        d = repo()
        prof = put(os.path.join(d, ".agent", "profile.md"), 'records:\n  matrix_approval_line: "Owner OK at"\n')
        commit(d, "base")
        text, _ = matrix_text()
        m = put(os.path.join(d, "req.md"), text)
        code, out = run(m, "--stage", "code", "--spec", put(os.path.join(d, "spec.md"), SPEC), "--profile", prof, cwd=d)
        self.assertEqual(code, 2, out)
        self.assertIn("--base", out)

    def test_private_profile_linked_outside_the_repository_is_read(self):
        d = repo()
        private = tempfile.mkdtemp(prefix="cm-private-")
        put(os.path.join(private, "profile.md"), 'records:\n  matrix_approval_line: "Owner OK at"\n')
        os.symlink(private, os.path.join(d, ".agent"))
        put(os.path.join(d, ".git", "info", "exclude"), ".agent/\n")
        put(os.path.join(d, "README.md"), "x\n")
        base = commit(d, "base")
        text, _ = matrix_text()
        m = put(os.path.join(d, "req.md"), text)
        spec = put(os.path.join(d, "spec.md"), SPEC)
        signed(m, "Owner OK at", spec)
        code, out = run(m, "--stage", "code", "--spec", spec, "--base", base, cwd=d)
        self.assertEqual(code, 0, out)

    def test_untracked_profile_file_inside_the_repository_is_not_trusted(self):
        d = repo()
        put(os.path.join(d, "README.md"), "x\n")
        base = commit(d, "base")
        put(os.path.join(d, ".agent", "profile.md"), 'records:\n  matrix_approval_line: "Fine by me at"\n')
        text, _ = matrix_text()
        m = put(os.path.join(d, "req.md"), text)
        spec = put(os.path.join(d, "spec.md"), SPEC)
        signed(m, "Fine by me at", spec)
        code, out = run(m, "--stage", "code", "--spec", spec, "--base", base, cwd=d)
        self.assertEqual(code, 1, out)


class ApprovalBinding(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="cm-ok-")
        text, _ = matrix_text()
        self.m = put(os.path.join(self.d, "req.md"), text)
        self.spec = put(os.path.join(self.d, "spec.md"), SPEC)

    def test_edit_of_the_spec_alone_makes_the_ok_stale(self):
        signed(self.m, "Spec approved by owner at", self.spec)
        code, out = run(self.m, "--stage", "code", "--spec", self.spec)
        self.assertEqual(code, 0, out)
        put(self.spec, SPEC.replace("Scenario", "Scenario (edited)", 1))
        code, out = run(self.m, "--stage", "code", "--spec", self.spec)
        self.assertEqual(code, 1, out)
        self.assertIn("stale", out)

    def test_code_stage_needs_the_spec(self):
        signed(self.m, "Spec approved by owner at", self.spec)
        code, out = run(self.m, "--stage", "code")
        self.assertEqual(code, 2, out)
        self.assertIn("--spec", out)

    def test_approval_inside_a_code_block_does_not_count(self):
        code, digest = run(self.m, "--digest", "--spec", self.spec)
        with open(self.m, "a", encoding="utf-8") as f:
            f.write(f"\n```text\nSpec approved by owner at: 07/12 16:40 {digest.strip()}\n```\n")
        code, out = run(self.m, "--stage", "code", "--spec", self.spec)
        self.assertEqual(code, 1, out)
        self.assertIn("missing", out)

    def test_two_approval_lines_are_refused(self):
        signed(self.m, "Spec approved by owner at", self.spec)
        with open(self.m, "a", encoding="utf-8") as f:
            f.write("\nSpec approved by owner at: 08/12 09:00 sha256:000000000000\n")
        code, out = run(self.m, "--stage", "code", "--spec", self.spec)
        self.assertEqual(code, 1, out)
        self.assertIn("one approval line", out)


MONEY_OK = [
    "| REQ-6 | money change | double spend: 10 parallel spends of one balance give one success | S6 | "
    "test: tests/transfer/race.spec.ts::one debit for 10 parallel spends; probe race on the balance (G7) "
    "| ledger | pending | planned |",
    "| REQ-7 | money change | replay: the same idempotency key in parallel gives one effect | S7 | "
    "test: tests/transfer/idem.spec.ts::one effect per key; probe idempotency with a conflict body (G7) "
    "| ledger | pending | planned |",
]


def money_matrix(rows):
    text, _ = matrix_text()
    lines = text.splitlines()
    last = max(i for i, l in enumerate(lines) if l.startswith("| REQ-"))
    d = tempfile.mkdtemp(prefix="cm-money2-")
    return put(os.path.join(d, "req.md"), "\n".join(lines[:last + 1] + rows + lines[last + 1:]) + "\n")


class MoneyRows(unittest.TestCase):
    def test_two_rows_with_their_tests_and_probes_pass(self):
        code, out = run(money_matrix(MONEY_OK), "--stage", "spec", "--money")
        self.assertEqual(code, 0, out)

    def test_two_rows_that_share_one_test_fail(self):
        same = [MONEY_OK[0], MONEY_OK[1].replace("tests/transfer/idem.spec.ts::one effect per key",
                                                   "tests/transfer/race.spec.ts::one debit for 10 parallel spends")]
        code, out = run(money_matrix(same), "--stage", "spec", "--money")
        self.assertEqual(code, 1, out)
        self.assertIn("same test", out)

    def test_row_without_its_probe_fails(self):
        rows = [MONEY_OK[0].replace("probe race on the balance (G7)", "checked by hand"), MONEY_OK[1]]
        code, out = run(money_matrix(rows), "--stage", "spec", "--money")
        self.assertEqual(code, 1, out)
        self.assertIn("probe", out)


class ProfileSectionAtTheBase(unittest.TestCase):
    """deliver-task Step 0: .agent/profile.md, else `## Profile` in the root CLAUDE.md or AGENTS.md,
    as the base has them. The CLI reads the same sources in the same order."""

    def case(self, name):
        d = repo()
        put(os.path.join(d, name), "# Agents\n\n## Profile\n\n```yaml\nrecords:\n"
            '  matrix_approval_line: "Owner accepted at"\n```\n\n## Other\n\nx\n')
        base = commit(d, "base")
        text, _ = matrix_text()
        m = put(os.path.join(d, "req.md"), text)
        spec = put(os.path.join(d, "spec.md"), SPEC)
        signed(m, "Owner accepted at", spec)
        return run(m, "--stage", "code", "--spec", spec, "--base", base, cwd=d)

    def test_profile_section_of_agents_md_at_the_base(self):
        code, out = self.case("AGENTS.md")
        self.assertEqual(code, 0, out)

    def test_profile_section_of_claude_md_at_the_base(self):
        code, out = self.case("CLAUDE.md")
        self.assertEqual(code, 0, out)


class IndentedApprovalIsCode(unittest.TestCase):
    """An approval line is its own line, never in a code block; 4 spaces after a blank line is one."""

    def test_indented_code_block_line_does_not_count(self):
        d = tempfile.mkdtemp(prefix="cm-indent-")
        text, _ = matrix_text()
        m = put(os.path.join(d, "req.md"), text)
        spec = put(os.path.join(d, "spec.md"), SPEC)
        code, digest = run(m, "--digest", "--spec", spec)
        with open(m, "a", encoding="utf-8") as f:
            f.write(f"\nSome paragraph.\n\n    Spec approved by owner at: 07/12 16:40 {digest.strip()}\n")
        code, out = run(m, "--stage", "code", "--spec", spec)
        self.assertEqual(code, 1, out)
        self.assertIn("missing", out)


class MoneyTestIdentity(unittest.TestCase):
    def test_same_test_written_with_dot_slash_is_one_test(self):
        same = [MONEY_OK[0].replace("tests/transfer/race.spec.ts::", "tests/transfer/x.spec.ts::"),
                MONEY_OK[1].replace("tests/transfer/idem.spec.ts::one effect per key",
                                    "./tests/transfer/x.spec.ts::one debit for 10 parallel spends")]
        code, out = run(money_matrix(same), "--stage", "spec", "--money")
        self.assertEqual(code, 1, out)
        self.assertIn("same test", out)


class CloseRecipeOfTheSkill(unittest.TestCase):
    """SKILL.md Step 5 writes the close command for both plans of gates: with G2 (--spec) and
    without it (--g2-skipped, no spec to invent). Each one written there runs on its fixture."""

    def recipes(self):
        import re
        text = open(os.path.join(HERE, "SKILL.md"), encoding="utf-8").read()
        return [c for c in re.findall(r"`([^`]*check_matrix\.py[^`]*--stage close[^`]*)`", text)]

    def test_a_close_recipe_without_g2_exists_and_runs(self):
        rec = [c for c in self.recipes() if "--g2-skipped" in c]
        self.assertTrue(rec, self.recipes())
        self.assertNotIn("--spec", rec[0])
        d = repo()
        put(os.path.join(d, "README.md"), "x\n")
        base = commit(d, "base")
        text, _ = matrix_text()
        # G2 is out of the plan only at R0 or R1 (SKILL.md Step 2): the fixture is an R1 plan
        text = "\n".join("Size: S   Risk: R1   Gates: G0 G1 G4 G5 G7 G8" if l.startswith("Size:") else l
                         for l in text.splitlines()) + "\n"
        task = __import__("re").search(r"^#\s+([^:\n]+):", text, __import__("re").M).group(1).strip()
        m = put(os.path.join(d, "req.md"), text + "\nMissed by internal review: 0\n")
        deliveries = put(os.path.join(d, "deliveries.md"), f"{task}: estimated 2 h, real 2 h\n")
        incidents = put(os.path.join(d, "incidents.md"), "none\n")
        cmd = rec[0].replace('"$SKILLS_DIR/deliver-task/scripts/check_matrix.py"', "").split()
        args = {"<matrix>": m, "<base>": base, "<records.deliveries>": deliveries, "<records.incidents>": incidents}
        cmd = [args.get(x, x) for x in cmd]
        code, out = run(*cmd, cwd=d)
        self.assertEqual(code, 0, out)


class CloseNeedsTheRealTime(unittest.TestCase):
    """With `estimates.history` in the profile of the base, the close fails until the real time is there."""

    def test_the_close_fails_with_the_line_that_solves_it_until_the_delivery_is_recorded(self):
        import re
        for profile in ('estimates:\n# a comment\n  # history: "/other.csv"\n  wave_history: "" # not the history: see docs\n  history: "%s"\n',
                        'estimates:\n  wave_history: "/none"\n  history: "%s"   # CSV\n', 'estimates: {wave_history: x, history: "%s"}\n'):
            d, out_of_git = repo(), repo()
            h = os.path.join(out_of_git, "history.csv")
            put(os.path.join(d, ".agent", "profile.md"), "```yaml\n" + profile % h + "output:\n  history: x\n```\n")
            base = commit(d, "base")
            text = "\n".join("Size: S   Risk: R1   Gates: G0 G1 G4 G5 G7 G8" if l.startswith("Size:") else l
                             for l in matrix_text()[0].splitlines()) + "\n\nMissed by internal review: 0\n"
            task = re.search(r"^#\s+([^:\n]+):", text, re.M).group(1).strip()
            m = put(os.path.join(d, "req.md"), text)
            close = (m, "--stage", "close", "--g2-skipped", "--deliveries", put(os.path.join(d, "deliveries.md"), task + ": 2 h\n"))
            code, out = run(*close, "--base", base, cwd=d)
            self.assertEqual(code, 1, out)
            self.assertIn("record_actual.py", out)
            self.assertIn(h, out)
            put(h, f"id,class,risk,agent_h,active_h\n{task},bugfix,R1,2,1\n")
            code, out = run(*close, "--base", base, cwd=d)
            self.assertEqual(code, 0, out)
            code, out = run(*close, "--history", h + ".none", cwd=d)
            self.assertEqual(code, 1, out)


class G2SkippedFollowsThePlan(unittest.TestCase):
    """SKILL.md Step 2: G2 is skipped only at R0 and R1; gate-selection.md: money is R3 and its two
    rows do not pass G2 without the spec. So --g2-skipped holds only when the matrix itself reads
    Risk R0 or R1, its Gates line does not list G2, and the change moves no money."""

    def matrix(self, risk_line, extra=""):
        text, _ = matrix_text()
        text = "\n".join(l if not l.startswith("Size:") else risk_line for l in text.splitlines()) + "\n"
        d = tempfile.mkdtemp(prefix="cm-g2-")
        m = put(os.path.join(d, "req.md"), text + extra + "\nMissed by internal review: 0\n")
        task = __import__("re").search(r"^#\s+([^:\n]+):", text, __import__("re").M).group(1).strip()
        dl = put(os.path.join(d, "deliveries.md"), f"{task}: estimated 2 h, real 2 h\n")
        return m, dl

    def stages(self, m, dl, *extra):
        out = []
        for st in ("code", "ship", "close"):
            more = ["--deliveries", dl, "--incidents", dl] if st == "close" else []
            out.append((st,) + run(m, "--stage", st, "--g2-skipped", *more, *extra))
        return out

    def test_money_refuses_g2_skipped(self):
        m, dl = self.matrix("Size: M   Risk: R3   Gates: G0 G1 G2 G4 G5 G7 G8 (money)")
        for st, code, out in self.stages(m, dl, "--money"):
            self.assertEqual(code, 2, (st, out))
            self.assertIn("--money", out)

    def test_risk_r2_or_r3_refuses_g2_skipped(self):
        for risk in ("R2", "R3"):
            m, dl = self.matrix(f"Size: M   Risk: {risk}   Gates: G0 G1 G4 G5 G7 G8")
            for st, code, out in self.stages(m, dl):
                self.assertEqual(code, 1, (risk, st, out))
                self.assertIn("G2", out)

    def test_g2_in_the_plan_refuses_g2_skipped_at_any_risk(self):
        m, dl = self.matrix("Size: S   Risk: R1   Gates: G0 G1 G2 G4 G5 G7 G8 (threat-model: new route)")
        for st, code, out in self.stages(m, dl):
            self.assertEqual(code, 1, (st, out))
            self.assertIn("G2", out)

    def test_matrix_without_a_risk_refuses_g2_skipped(self):
        for line in ("Size: S", "Size: S|M|L   Risk: R0|R1|R2|R3   Gates: <base gates>"):
            m, dl = self.matrix(line)
            for st, code, out in self.stages(m, dl):
                self.assertEqual(code, 1, (line, st, out))
                self.assertIn("Risk", out)

    def test_r1_without_g2_in_the_plan_passes(self):
        m, dl = self.matrix("Size: S   Risk: R1   Gates: G0 G1 G4 G5 G7 G8")
        for st, code, out in self.stages(m, dl):
            self.assertEqual(code, 0, (st, out))

    def test_the_missing_approval_message_names_the_rule(self):
        m, _ = self.matrix("Size: M   Risk: R3   Gates: G0 G1 G2 G4 G5 G7 G8")
        code, out = run(m, "--stage", "code", "--spec", put(os.path.join(os.path.dirname(m), "spec.md"), SPEC))
        self.assertEqual(code, 1, out)
        self.assertNotIn("use --g2-skipped when G2 does not apply", out)
        self.assertIn("R0 or R1", out)


class SpecStageRecipe(unittest.TestCase):
    """check_matrix.py --stage spec needs the scenarios of G2, so with G2 in the plan it runs at the
    end of `spec-bdd`, before the owner OK; deliver-task Step 1 runs it only with --g2-skipped."""

    def recipes(self, skill):
        import re
        text = open(os.path.join(os.path.dirname(HERE), skill, "SKILL.md"), encoding="utf-8").read()
        return re.findall(r"`([^`]*check_matrix\.py[^`]*--stage spec[^`]*)`", text)

    def test_intake_never_asks_for_scenarios_that_do_not_exist_yet(self):
        rec = self.recipes("deliver-task")
        self.assertTrue(rec)
        for c in rec:
            self.assertIn("--g2-skipped", c)

    def test_spec_bdd_runs_it_before_the_owner_ok(self):
        rec = self.recipes("spec-bdd")
        self.assertEqual(len(rec), 1, rec)
        self.assertNotIn("--g2-skipped", rec[0])
        text = open(os.path.join(os.path.dirname(HERE), "spec-bdd", "SKILL.md"), encoding="utf-8").read()
        self.assertLess(text.index("check_spec.py\" spec.md"), text.index(rec[0]))
        self.assertLess(text.index(rec[0]), text.index("Send the owner: state"))

    def test_intake_check_refuses_a_plan_that_needs_g2(self):
        text, _ = matrix_text()
        for risk, code in (("Size: S   Risk: R1   Gates: G0 G1 G4", 0), ("Size: S   Risk: R3   Gates: G0 G1 G4", 1),
                           ("Size: S   Risk: R1   Gates: G0 G1 G2", 1)):
            body = "\n".join(risk if l.startswith("Size:") else l for l in text.splitlines()) + "\n"
            m = put(os.path.join(tempfile.mkdtemp(prefix="cm-spec-"), "req.md"), body)
            got, out = run(m, "--stage", "spec", "--g2-skipped")
            self.assertEqual(got, code, (risk, out))


if __name__ == "__main__":
    unittest.main(verbosity=1)
