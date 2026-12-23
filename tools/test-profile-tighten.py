#!/usr/bin/env python3
"""Tests of the project profile (CONTRACT section 2): tools/profile-tighten.py (a project profile may
only tighten) and the lint check "profile fields" (a skill reads only fields the template offers, and
the template offers only fields something reads).

Expected values come from CONTRACT section 2, not from the script: more human OK points is tighter, a
smaller cap is tighter, a switch from forbidden to allowed is looser.

Run: python3 -I tools/test-profile-tighten.py
"""
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "profile-tighten.py")
BASE = """# base
```yaml
human_ok: [spec, push, pr, merge_r3, destructive]
limits: {local_subagents: 2, remote_agents: 0, open_prs_max: 5, stall_min: 15, test_case_max_s: 5}
finish_line: {max_rounds: 6}
commit: {ai_marks: forbidden}
pr: {stacking: false, text_verifier: true}
knowledge: {write: ask}
status: {forbidden_words: [done, almost]}
```
"""


ROOT = os.path.dirname(HERE)


def load_tool(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), os.path.join(HERE, name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def run(base, project):
    d = tempfile.mkdtemp(prefix="tighten-")
    paths = []
    for name, text in (("base.md", base), ("project.md", project)):
        p = os.path.join(d, name)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        paths.append(p)
    r = subprocess.run([sys.executable, "-I", SCRIPT, *paths], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


class Tighten(unittest.TestCase):
    def test_same_profile_passes(self):
        self.assertEqual(run(BASE, BASE)[0], 0)

    def test_tighter_profile_passes(self):
        text = BASE.replace("[spec, push, pr, merge_r3, destructive]", "[spec, push, pr, merge_r3, destructive, deploy]") \
                   .replace("local_subagents: 2", "local_subagents: 1").replace("max_rounds: 6", "max_rounds: 3") \
                   .replace("[done, almost]", "[done, almost, soon]")
        code, out = run(BASE, text)
        self.assertEqual(code, 0, out)

    def test_dropping_a_human_ok_point_is_refused(self):
        code, out = run(BASE, BASE.replace("push, ", ""))
        self.assertEqual(code, 1, out)
        self.assertIn("human_ok", out)
        self.assertIn("push", out)

    def test_raising_a_cap_is_refused(self):
        for old, new, key in (("local_subagents: 2", "local_subagents: 6", "limits.local_subagents"),
                              ("remote_agents: 0", "remote_agents: 2", "limits.remote_agents"),
                              ("stall_min: 15", "stall_min: 60", "limits.stall_min"),
                              ("test_case_max_s: 5", "test_case_max_s: 30", "limits.test_case_max_s"),
                              ("max_rounds: 6", "max_rounds: 20", "finish_line.max_rounds")):
            code, out = run(BASE, BASE.replace(old, new))
            self.assertEqual(code, 1, (key, out))
            self.assertIn(key, out)

    def test_switching_a_guard_off_is_refused(self):
        for old, new, key in (("ai_marks: forbidden", "ai_marks: required", "commit.ai_marks"),
                              ("stacking: false", "stacking: true", "pr.stacking"),
                              ("text_verifier: true", "text_verifier: false", "pr.text_verifier"),
                              ("write: ask", "write: auto", "knowledge.write")):
            code, out = run(BASE, BASE.replace(old, new))
            self.assertEqual(code, 1, (key, out))
            self.assertIn(key, out)

    def test_dropping_a_forbidden_word_is_refused(self):
        code, out = run(BASE, BASE.replace("[done, almost]", "[done]"))
        self.assertEqual(code, 1, out)
        self.assertIn("status.forbidden_words", out)

    def test_a_draft_preference_is_not_a_guard(self):
        # a draft PR loosens nothing (22/12): pr.draft is a preference of format, never | always
        base = BASE.replace("pr: {stacking: false, text_verifier: true}", "pr: {stacking: false, text_verifier: true, draft: never}")
        code, out = run(base, base.replace("draft: never", "draft: always"))
        self.assertEqual(code, 0, out)
        self.assertNotIn("pr.draft", open(os.path.join(HERE, "profile-tighten.py"), encoding="utf-8").read().split("GUARDS = ", 1)[1].split("}", 1)[0])

    def test_a_field_absent_in_the_project_inherits_the_base(self):
        code, out = run(BASE, "```yaml\nproject: {name: app}\n```\n")
        self.assertEqual(code, 0, out)

    def test_repository_profiles_only_tighten_the_template(self):
        template = os.path.join(os.path.dirname(HERE), "profiles", "_template", "profile.md")
        example = os.path.join(os.path.dirname(HERE), "profiles", "example", "profile.md")
        r = subprocess.run([sys.executable, "-I", SCRIPT, template, example], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_lowering_a_security_floor_is_refused_and_raising_it_passes(self):
        base = BASE.replace("knowledge:", "security: {scorecard_min: 5, cooldown_days: 7, "
                            "licenses: {allow: [mit], deny: [sspl-1.0]}}\nknowledge:")
        for old, new, key in (("scorecard_min: 5", "scorecard_min: 2", "security.scorecard_min"),
                              ("cooldown_days: 7", "cooldown_days: 0", "security.cooldown_days"),
                              ("deny: [sspl-1.0]", "deny: [busl-1.1]", "security.licenses.deny"),
                              ("allow: [mit]", "allow: [mit, sspl-1.0]", "security.licenses.allow")):
            code, out = run(base, base.replace(old, new))
            self.assertEqual(code, 1, (key, out))
            self.assertIn(key, out)
        code, out = run(base, base.replace("scorecard_min: 5", "scorecard_min: 8")
                        .replace("deny: [sspl-1.0]", "deny: [sspl-1.0, busl-1.1]"))
        self.assertEqual(code, 0, out)

    # source: supply-chain Step 0 and references/sbom-license.md: an empty list is the written default
    def test_a_base_with_the_default_license_lists_still_refuses_a_looser_project(self):
        base = BASE.replace("knowledge:", "security: {licenses: {allow: [], deny: []}}\nknowledge:")
        for project, key in (("security: {licenses: {allow: [gpl-3.0-only]}}", "security.licenses.allow"),
                             ("security: {licenses: {deny: [wtfpl]}}", "security.licenses.deny"),
                             ("security: {scorecard_min: 0}", "security.scorecard_min")):
            for b in (base, BASE):  # BASE has no security section at all
                code, out = run(b, BASE.replace("knowledge:", project + "\nknowledge:"))
                self.assertEqual(code, 1, (key, out))
                self.assertIn(key, out)
        same = "security: {licenses: {allow: [MIT], deny: [AGPL-1.0-only, agpl-3.0-only, AGPL-3.0-or-later, " \
               "SSPL-1.0, BUSL-1.1, Commons-Clause, wtfpl]}, scorecard_min: 5}"
        code, out = run(base, BASE.replace("knowledge:", same + "\nknowledge:"))
        self.assertEqual(code, 0, out)  # fewer allowed, more denied, ids in another case

    def test_the_default_license_lists_are_the_ones_of_the_reference(self):
        t = load_tool("profile-tighten")
        with open(os.path.join(ROOT, "core", "security", "supply-chain", "references", "sbom-license.md"),
                  encoding="utf-8") as f:
            text = f.read()
        for kind, ids in t.LICENSES.items():
            row = re.search(rf"^\| {kind} \| ([^|]+) \|", text, re.M)
            self.assertEqual(tuple(x.strip() for x in row.group(1).split(",")), ids, kind)

    def test_every_key_the_tool_compares_exists_in_the_template(self):
        t = load_tool("profile-tighten")
        template = t.load(os.path.join(ROOT, "profiles", "_template", "profile.md"))
        keys = (*t.LISTS_ONLY_GROW, *(f"security.licenses.{k}" for k in t.LICENSES), *t.CAPS_ONLY_FALL,
                *t.FLOORS_ONLY_RISE, *t.GUARDS)
        self.assertEqual([k for k in keys if t.get(template, k) is None], [])

    def test_bad_input_is_usage_error_not_traceback(self):
        r = subprocess.run([sys.executable, "-I", SCRIPT, "/nonexistent/a.md", "/nonexistent/b.md"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)
        d = tempfile.mkdtemp(prefix="tighten-")
        p = os.path.join(d, "no-yaml.md")
        open(p, "w").write("# no block\n")
        r = subprocess.run([sys.executable, "-I", SCRIPT, p, p], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)


TEMPLATE = """# t
```yaml
tracker:
  tool: ""
  read_cmd: ""
quality:
  limits:
    ccn: 10
roles: {accounts: {}}
targets: []
human_ok: [push]
```
"""
SKILL = """# demo

## Step 0. Inputs

1. Project profile: `tracker.tool`, `tracker.read_cmd`, `quality.limits.ccn`, `roles.accounts`, `targets`
   and `human_ok`.
2. Other input.
"""


class ProfileFields(unittest.TestCase):
    """CONTRACT section 2: both directions of the same rule, on a throwaway repository."""

    def lint(self, skill=SKILL, template=TEMPLATE, profile=None, files=None):
        root = tempfile.mkdtemp(prefix="fields-")
        tree = {"profiles/_template/profile.md": template, "core/workflow/demo/SKILL.md": skill,
                "profiles/house/profile.md": profile, **(files or {})}
        for rel, text in tree.items():
            if text is not None:
                os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
                with open(os.path.join(root, rel), "w", encoding="utf-8") as f:
                    f.write(text)
        lint = load_tool("lint-skills")
        rep = lint.Report()
        lint.check_profile_fields(rep, root)
        return [f"{level} {os.path.relpath(path, root)}: {msg}" for level, path, msg in rep.items]

    def one(self, out, *parts):
        self.assertEqual(len(out), 1, out)
        for p in parts:
            self.assertIn(p, out[0])

    def test_fields_that_match_pass(self):
        self.assertEqual(self.lint(), [])

    def test_a_field_the_template_does_not_have_fails_with_its_line(self):
        self.one(self.lint(SKILL + "\nRead `tracker.fake_field`.\n"), "SKILL.md:9", "tracker.fake_field")

    def test_a_nested_field_that_does_not_exist_fails(self):
        self.one(self.lint(SKILL + "\nRead `quality.limits.fake`.\n"), "quality.limits.fake")

    def test_a_key_under_a_free_map_passes(self):
        self.assertEqual(self.lint(SKILL + "\nRead `roles.accounts.team`.\n"), [])

    def test_a_section_the_template_does_not_have_fails(self):
        for text in ("Policy (profile `licensing.allow`).", "Read `licensing.allow` of the profile."):
            self.one(self.lint(SKILL + "\n" + text + "\n"), "licensing.allow")

    def test_a_reference_and_a_command_are_read_too(self):
        self.one(self.lint(files={"core/workflow/demo/references/x.md": "```bash\nrun <tracker.fake>\n```\n"}),
                 "references/x.md:2", "tracker.fake")

    def test_the_section_list_form_is_read(self):
        text = SKILL.replace("`tracker.tool`, `tracker.read_cmd`, ", "") + "\n- `tracker`: `tool`, `read_cmd`.\n"
        self.assertEqual(self.lint(text), [])
        self.one(self.lint(text.replace("`read_cmd`.", "`read_cmd`, `fake`.")), "tracker.fake")

    def test_a_file_name_is_not_a_field(self):
        self.assertEqual(self.lint(SKILL + "\nWrite `tracker.md` and `tracker.json`; the profile stays.\n"), [])
        self.assertEqual(self.lint(SKILL + "\n```bash\njq .state tracker.json > tracker.md\n```\n"), [])

    def test_a_field_nobody_reads_fails(self):
        self.one(self.lint(template=TEMPLATE.replace('  tool: ""', '  tool: ""\n  orphan: ""')),
                 "_template/profile.md", "tracker.orphan")

    def test_a_section_named_alone_does_not_count_as_reading_its_fields(self):
        out = self.lint(SKILL.replace("`tracker.tool`, `tracker.read_cmd`", "`tracker`"))
        self.assertEqual(len(out), 2, out)

    def test_a_script_reader_counts_and_its_unknown_field_fails(self):
        skill = SKILL.replace("`tracker.tool`, ", "")
        script = {"core/workflow/demo/scripts/a.py": 'x = profile_value(p, "tracker.tool")\n'}
        self.assertEqual(self.lint(skill, files=script), [])
        self.one(self.lint(files={"tools/generate-agents.py": 'val(p, "tracker", "fake")\n'}), "tracker.fake")

    def test_a_profile_input_that_names_no_field_fails(self):
        out = self.lint(SKILL + "\n1. Project profile: provider, accounts and\n   the vault.\n2. Next.\n")
        self.one(out, "SKILL.md:9", "names no field")

    def test_a_house_profile_with_a_field_outside_the_template_fails(self):
        house = "# h\n```yaml\ntracker: {tool: x, moved: y}\n```\n"
        self.one(self.lint(profile=house), "house/profile.md", "tracker.moved")

    def test_a_template_that_cannot_be_read_is_never_clean(self):
        self.assertTrue(self.lint(template="# no block\n"))

    def test_the_repository_is_clean(self):
        lint = load_tool("lint-skills")
        rep = lint.Report()
        lint.check_profile_fields(rep)
        self.assertEqual(rep.items, [])

    def test_records_fields_the_skills_read_are_under_records(self):
        t = load_tool("profile-tighten").load(os.path.join(ROOT, "profiles", "_template", "profile.md"))
        self.assertLessEqual({"rules_index", "reviews", "studies"}, set(t["records"]))
        self.assertEqual(set(t["transcription"]), {"model", "languages"})


if __name__ == "__main__":
    unittest.main()
