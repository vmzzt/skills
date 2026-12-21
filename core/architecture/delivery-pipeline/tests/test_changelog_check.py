"""changelog_check.py is the gate of the changelog (versioning.md V3 and V7).

Source: versioning.md ("the category of the entry decides patch, minor or major"; notes come from the
sections; a released section is frozen) and AGENTS.md (bad input exits 2, no traceback). Expected values
come from those rules, not from the script.

Run: python3 -I core/architecture/delivery-pipeline/tests/test_changelog_check.py
"""
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "changelog_check.py")

BASE = """# Changelog

## [Unreleased]

### Added

- a new command

## [1.2.0] - 2026-11-01

### Fixed

- an old fix
"""


def run(new, previous=None, *extra):
    d = tempfile.mkdtemp(prefix="chlog-")
    p = os.path.join(d, "CHANGELOG.md")
    with open(p, "w", encoding="utf-8") as f:
        f.write(new)
    args = [p]
    if previous is not None:
        q = os.path.join(d, "previous.md")
        with open(q, "w", encoding="utf-8") as f:
            f.write(previous)
        args += ["--previous", q]
    r = subprocess.run([sys.executable, "-I", SCRIPT, *args, *extra], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


class Changelog(unittest.TestCase):
    def test_clean_file_passes_and_proposes_minor_for_added(self):
        code, out = run(BASE, BASE)
        self.assertEqual(code, 0, out)
        self.assertIn("bump: minor", out)

    def test_fixed_only_proposes_patch(self):
        text = BASE.replace("### Added\n\n- a new command", "### Fixed\n\n- a repair")
        code, out = run(text, BASE.replace("### Added\n\n- a new command", ""))
        self.assertEqual(code, 0, out)
        self.assertIn("bump: patch", out)

    def test_removed_or_breaking_proposes_major(self):
        for body in ("### Removed\n\n- the old flag", "### Changed\n\n- BREAKING: renamed the key"):
            code, out = run(BASE.replace("### Added\n\n- a new command", body))
            self.assertEqual(code, 0, out)
            self.assertIn("bump: major", out)

    def test_duplicate_section_is_refused(self):
        text = BASE + "\n## [1.2.0] - 2026-11-02\n\n### Fixed\n\n- again\n"
        code, out = run(text)
        self.assertEqual(code, 1, out)
        self.assertIn("duplicate section", out)

    def test_two_unreleased_sections_are_refused(self):
        code, out = run(BASE + "\n## [Unreleased]\n\n### Fixed\n\n- x\n")
        self.assertEqual(code, 1, out)
        self.assertIn("duplicate section", out)

    def test_edit_inside_a_released_section_is_refused(self):
        code, out = run(BASE.replace("an old fix", "an old fix, reworded"), BASE)
        self.assertEqual(code, 1, out)
        self.assertIn("released section", out)

    def test_entry_added_to_a_released_section_is_refused(self):
        code, out = run(BASE.replace("- an old fix", "- an old fix\n- a late entry"), BASE)
        self.assertEqual(code, 1, out)
        self.assertIn("released section", out)

    def test_released_section_removed_is_refused(self):
        code, out = run(BASE.split("## [1.2.0]")[0], BASE)
        self.assertEqual(code, 1, out)
        self.assertIn("released section", out)

    def test_new_release_cut_from_unreleased_is_allowed(self):
        cut = BASE.replace("## [Unreleased]\n\n### Added\n\n- a new command",
                           "## [Unreleased]\n\n## [1.3.0] - 2026-12-01\n\n### Added\n\n- a new command")
        code, out = run(cut, BASE)
        self.assertEqual(code, 0, out)

    def test_conflict_markers_are_refused(self):
        for marker in ("<<<<<<< HEAD", "=======", ">>>>>>> branch", "||||||| base"):
            code, out = run(BASE.replace("- a new command", f"- a new command\n{marker}"))
            self.assertEqual(code, 1, (marker, out))
            self.assertIn("conflict marker", out)

    def test_entry_outside_a_category_is_refused(self):
        code, out = run(BASE.replace("### Added\n\n", ""))
        self.assertEqual(code, 1, out)
        self.assertIn("category", out)

    def test_missing_file_is_usage_error(self):
        r = subprocess.run([sys.executable, "-I", SCRIPT, "/nonexistent/CHANGELOG.md"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)


if __name__ == "__main__":
    unittest.main()
