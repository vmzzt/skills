"""sbom.sh: a usage error exits 2, and a scan that read no package is NOT COVERED (exit 4).

Source: the script header ("Exit: ... 2 usage error") and AGENTS.md (usage error: short message on
stderr, exit 2). `sbom.sh . --out` used to loop forever: `shift 2` fails with one word left.
CONTRACT.md section 8 (a): a tool that read nothing is `not covered`, never clean. syft is a fake here.

Run: python3 -I core/security/supply-chain/tests/test_sbom_usage.py
"""
import os
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "sbom.sh")


def run(*args):
    d = tempfile.mkdtemp(prefix="sbom-")
    try:
        r = subprocess.run(["bash", SCRIPT, *args], capture_output=True, text=True, timeout=5, cwd=d)
    except subprocess.TimeoutExpired:
        return None, "timeout"
    return r.returncode, r.stdout + r.stderr


class Usage(unittest.TestCase):
    def test_option_without_value_exits_2(self):
        for opt in ("--out", "--format", "--image"):
            with self.subTest(opt=opt):
                code, out = run(".", opt)
                self.assertEqual(code, 2, out)
                self.assertIn(opt, out)

    def test_option_with_empty_value_exits_2(self):
        for opt in ("--out", "--image"):
            with self.subTest(opt=opt):
                code, out = run(".", opt, "")
                self.assertEqual(code, 2, out)

    def test_unknown_option_exits_2(self):
        code, _ = run(".", "--nope")
        self.assertEqual(code, 2)

    def test_second_folder_exits_2(self):
        # each folder is valid alone: the second one must not replace the first in silence
        code, out = run(".", ".")
        self.assertEqual(code, 2, out)
        self.assertIn("one <project dir>", out)


class Coverage(unittest.TestCase):
    def scan(self, sbom, fmt="cyclonedx-json", out="o.json"):
        """Run sbom.sh with a fake syft that writes `sbom` (None: no syft and no docker on PATH)."""
        with tempfile.TemporaryDirectory(prefix="sbom-") as d:
            bindir = os.path.join(d, "bin")
            os.mkdir(bindir)
            for tool in ("bash", "basename", "dirname", "grep", "cat"):
                os.symlink(shutil.which(tool), os.path.join(bindir, tool))
            if sbom is not None:
                with open(os.path.join(d, "fixture.json"), "w", encoding="utf-8") as f:
                    f.write(sbom)
                fake = os.path.join(bindir, "syft")
                with open(fake, "w", encoding="utf-8") as f:
                    f.write(f'#!/bin/sh\nfor a in "$@"; do case "$a" in *-json=*) cat "{d}/fixture.json" > "${{a#*=}}";; esac; done\n')
                os.chmod(fake, 0o755)
            return subprocess.run([os.path.join(bindir, "bash"), SCRIPT, d, "--format", fmt, *(["--out", out] if out else [])],
                                  cwd=d, capture_output=True, text=True, timeout=5, env={"PATH": bindir})

    def test_sbom_with_a_package_exits_0(self):
        for fmt, body in (("cyclonedx-json", '{"components":[{"purl":"pkg:npm/left-pad@1.3.0"}]}'),
                          ("spdx-json", '{"packages":[{"externalRefs":[{"referenceLocator": "pkg:npm/left-pad@1.3.0"}]}]}')):
            with self.subTest(fmt=fmt):
                r = self.scan(body, fmt)
                self.assertEqual(r.returncode, 0, r.stderr)

    def test_large_sbom_exits_0(self):
        # the check must read the whole file: a `grep -q` that stops at the first match kills the grep
        # before it with SIGPIPE, and pipefail turned that into a false NOT COVERED
        body = '{"components":[' + ",".join(f'{{"purl":"pkg:npm/p{i}@1.0.0"}}' for i in range(3000)) + "]}"
        for _ in range(5):
            r = self.scan(body)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_sbom_with_no_package_is_not_covered(self):
        r = self.scan('{"bomFormat":"CycloneDX","metadata":{"component":{"type":"file","name":"/src"}}}')
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("NOT COVERED", r.stderr)

    def test_sbom_with_only_ci_actions_is_not_covered(self):
        # syft lists the actions of .github/workflows even when it read no lockfile of the project
        r = self.scan('{"components":[{"purl":"pkg:github/actions/checkout@v4"}]}')
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("NOT COVERED", r.stderr)

    def test_default_name_follows_the_format(self):
        # osv-scanner -L picks the parser by the file name: *.cdx.json or *.spdx.json
        for fmt, name in (("cyclonedx-json", "sbom.cdx.json"), ("spdx-json", "sbom.spdx.json")):
            with self.subTest(fmt=fmt):
                r = self.scan('{"x":[{"purl":"pkg:npm/left-pad@1.3.0"}]}', fmt, out=None)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIn(f"sbom: {name} ", r.stdout)

    def test_no_generator_is_not_covered_on_stderr(self):
        r = self.scan(None)
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("NOT COVERED", r.stderr)



class Texts(unittest.TestCase):
    def test_no_command_shares_a_fixed_folder_of_tmp(self):
        """A tarball left there by another run is installed with, or in place of, the package under check."""
        folder = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "references")
        for name in sorted(os.listdir(folder)):
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                self.assertNotRegex(f.read(), r"/tmp/\w", name)


if __name__ == "__main__":
    unittest.main(verbosity=1)
