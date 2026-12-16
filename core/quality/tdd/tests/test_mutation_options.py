"""The mutation helpers accept each option once, even with help or JSON output."""
from pathlib import Path
import subprocess
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


class MutationOptions(unittest.TestCase):
    def test_repeated_options_are_usage_errors(self):
        for script, required, repeats in (
            ("fix_history.py", ["--paths", "."], ["--paths=."]),
            ("mutation_budget.py", ["--mutants", "3", "--test-seconds", "1", "--budget-min", "1"],
             ["--mutants=4"]),
        ):
            for args in (required + repeats, required + ["--json", "--json"],
                         ["--help", "-h"], ["--help", "--unknown"]):
                with self.subTest(script=script, args=args):
                    result = subprocess.run([SCRIPTS / script, *args], capture_output=True, text=True)
                    self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                    self.assertIn("error:", result.stderr)

    def test_single_help_is_successful(self):
        for script in ("fix_history.py", "mutation_budget.py"):
            result = subprocess.run([SCRIPTS / script, "-h"], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("usage:", result.stdout)


if __name__ == "__main__":
    unittest.main()
