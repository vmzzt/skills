"""Size of every core SKILL.md: the whole file (frontmatter included) stays within 250 lines.

CONTRACT section 4 says "body up to about 250 lines"; reviewers count the file, so the file is the
measure here. Detail goes to references/.

Run: python3 -I core/security/secure-review/tests/test_skill_size.py
"""
import glob
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
LIMIT = 250


class SkillSize(unittest.TestCase):
    def test_every_core_skill_within_limit(self):
        files = sorted(glob.glob(os.path.join(ROOT, "core", "*", "*", "SKILL.md")))
        self.assertGreater(len(files), 0)
        over = []
        for p in files:
            with open(p, encoding="utf-8") as f:
                n = sum(1 for _ in f)
            if n > LIMIT:
                over.append(f"{os.path.relpath(p, ROOT)}: {n} lines")
        self.assertEqual(over, [], "over %d lines; move detail to references/" % LIMIT)


if __name__ == "__main__":
    unittest.main(verbosity=1)
