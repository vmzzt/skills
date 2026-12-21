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


LINKS = "\n[Unreleased]: https://example.com/compare/v1.2.0...HEAD\n[1.2.0]: https://example.com/tag/v1.2.0\n"


class FormatsTeamsWrite(unittest.TestCase):
    """Keep a Changelog 1.1.0 ends with one compare link per version; versions also come without
    brackets and entries with `*`. What was not read is never clean (CONTRACT.md section 8 (a))."""

    def test_compare_links_at_the_end_belong_to_no_section(self):
        cut = BASE.replace("## [Unreleased]\n", "## [Unreleased]\n\n## [1.3.0] - 2026-12-01\n")
        links = LINKS.replace("v1.2.0...HEAD", "v1.3.0...HEAD") + "[1.3.0]: https://example.com/tag/v1.3.0\n"
        code, out = run(cut + links, BASE + LINKS)
        self.assertEqual(code, 0, out)

    def test_heading_without_brackets_is_read(self):
        plain = BASE.replace("[Unreleased]", "Unreleased").replace("[1.2.0]", "1.2.0")
        code, out = run(plain, plain)
        self.assertEqual(code, 0, out)
        self.assertIn("bump: minor", out)
        code, out = run(plain.replace("an old fix", "reworded"), plain)
        self.assertEqual(code, 1, out)
        code, out = run(plain + "\n## 1.2.0 - 2026-11-02\n")
        self.assertEqual(code, 1, out)

    def test_every_markdown_bullet_counts(self):
        for mark in "*+":
            code, out = run(BASE.replace("### Added\n\n- a new command", f"### Removed\n\n{mark} the old route"))
            self.assertEqual(code, 0, out)
            self.assertIn("bump: major", out)

    def test_deprecated_is_minor_by_semver_item_7(self):
        code, out = run(BASE.replace("### Added", "### Deprecated"))
        self.assertEqual(code, 0, out)
        self.assertIn("bump: minor", out)

    def test_breaking_heading_is_major(self):
        code, out = run(BASE.replace("### Added", "### Breaking changes"))
        self.assertEqual(code, 0, out)
        self.assertIn("bump: major", out)

    def test_category_written_as_a_table_counts(self):
        for body in ("| Change | Migrate |\n|---|---|\n| a | b |", "1. a numbered entry", "some prose"):
            code, out = run(BASE.replace("### Added\n\n- a new command", f"### Removed\n\n{body}"))
            self.assertEqual(code, 0, out)
            self.assertIn("bump: major", out)

    def test_file_without_a_version_heading_is_not_covered(self):
        for name, text in (("no version heading", "# Changelog\n\nsome text\n"), ("empty", "")):
            with self.subTest(name=name):
                code, out = run(text)
                self.assertEqual(code, 1, out)
                self.assertIn("not covered", out)

    def test_file_that_is_not_utf8_is_bad_input(self):
        p = os.path.join(tempfile.mkdtemp(prefix="chlog-"), "CHANGELOG.md")
        with open(p, "wb") as f:
            f.write(b"## [1.0.0]\n\xe7\xe3o\n")
        r = subprocess.run([sys.executable, "-I", SCRIPT, p], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertNotIn("Traceback", r.stderr)


if __name__ == "__main__":
    unittest.main()
