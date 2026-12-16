"""retry_budget.py refuses values with no physical meaning.

Source: AGENTS.md (a bad input is a usage error: short message on stderr, exit 2, no traceback) and the
script docstring (worst case = every attempt times out and every sleep hits its cap). A time cannot be
negative, so a negative cap must never cancel the time of the attempts (3 x 200 ms = 600 ms against a
500 ms deadline used to print OK).

Run: python3 -I core/architecture/distributed-systems/tests/test_retry_budget.py
"""
import os
import subprocess
import sys
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "retry_budget.py")
GOOD = {"--attempts": "3", "--per-try-ms": "200", "--base-ms": "100", "--cap-ms": "300", "--deadline-ms": "5000"}


def run(**over):
    args = dict(GOOD, **{("--" + k.replace("_", "-")): v for k, v in over.items()})
    r = subprocess.run([sys.executable, "-I", SCRIPT, *[x for kv in args.items() for x in kv]],
                       capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


class Bounds(unittest.TestCase):
    def test_negative_or_zero_times_are_usage_errors(self):
        for field, value in (("cap_ms", "-300"), ("base_ms", "-1"), ("per_try_ms", "-200"), ("per_try_ms", "0"),
                             ("deadline_ms", "0"), ("deadline_ms", "-5"), ("layers", "0"), ("attempts", "0")):
            with self.subTest(field=field, value=value):
                code, out, err = run(**{field: value})
                self.assertEqual(code, 2, out + err)
                self.assertNotIn("OK", out)
                self.assertNotIn("Traceback", err)

    def test_finding_case_negative_cap_never_fits(self):
        code, out, err = run(per_try_ms="200", cap_ms="-300", deadline_ms="500")
        self.assertNotEqual(code, 0, out)

    def test_three_tries_of_200_over_500_fail(self):
        code, out, _ = run(per_try_ms="200", cap_ms="0", base_ms="0", deadline_ms="500")
        self.assertEqual(code, 1, out)
        self.assertIn("600 ms", out)

    def test_valid_policy_fits(self):
        code, out, _ = run()
        self.assertEqual(code, 0, out)
        self.assertIn("OK: policy fits the deadline", out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
