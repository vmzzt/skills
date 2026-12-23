#!/usr/bin/env python3
"""snapshot_repo.py: a delivery outside git (folder or zip) becomes a throwaway repository with two commits,
so review_packet.sh, risk_scan.py and review_record.py run on it unchanged. The zip is untrusted: no path that
leaves the folder, no link, no inherited mode, and nothing is written when an entry is refused.

The hostile names below are only strings of this file. Run: python3 -I core/workflow/review/tests/test_snapshot_repo.py
"""
import hashlib
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
SNAPSHOT = os.path.join(SCRIPTS, "snapshot_repo.py")
SCAN = os.path.join(SCRIPTS, "..", "..", "fast-lane", "scripts", "risk_scan.py")
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}  # the snapshot needs no identity of the user
ENV.update(GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")
BEFORE = {"app.py": "row = 1\n", "old.txt": "gone\n"}
AFTER = {"app.py": "row = 2\n", ".gitignore": "*.cfg\n", "site.cfg": "rows=9\n", ".gitattributes": "*.py -diff\n*.txt text eol=crlf\n",
         "sub/note.txt": "one\n"}


class Snapshot(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.before, self.after, self.out = (os.path.join(self.t.name, "in", x) for x in ("before", "after", "out"))
        self.folder(self.before, BEFORE)
        self.folder(self.after, AFTER)

    def folder(self, top, files):
        for name, text in files.items():
            path = os.path.join(top, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)

    def zip(self, entries, name="after.zip"):
        """entries: (name, text) or (name, text, mode, or a function that edits the ZipInfo)."""
        path = os.path.join(self.t.name, "in", name)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for item in entries:
                info = zipfile.ZipInfo("x")
                info.filename = item[0]     # the constructor would clean the name
                info.external_attr = (item[2] if len(item) > 2 else stat.S_IFREG | 0o644) << 16
                z.writestr(info, item[1])
        return path

    def run_it(self, *args, script=(sys.executable, "-I", SNAPSHOT)):
        r = subprocess.run([*script, *args], capture_output=True, text=True, env=ENV)
        self.assertNotIn("Traceback", r.stderr)
        return r.returncode, r.stdout + r.stderr

    def git(self, *args):
        return subprocess.run(["git", "-C", self.out, *args], check=True, capture_output=True, text=True, env=ENV).stdout

    def test_the_three_tools_run_on_the_snapshot(self):
        for after in (self.after, self.zip(AFTER.items())):
            with self.subTest(after=after):
                self.out = os.path.join(self.t.name, "out-" + os.path.basename(after))
                code, out = self.run_it(self.before, after, self.out)
                self.assertEqual(code, 0, out)
                self.assertEqual(self.git("rev-list", "--count", "HEAD").strip(), "2")
                packet = os.path.join(self.t.name, "packet-" + os.path.basename(after))
                code, out = self.run_it(self.out, "before", packet, script=("bash", os.path.join(SCRIPTS, "review_packet.sh")))
                self.assertEqual(code, 0, out)
                with open(os.path.join(packet, "files.txt"), encoding="utf-8") as f:
                    files = f.read()
                for name in (*AFTER, "old.txt"):
                    self.assertIn(name, files)          # the ignored file too: it was delivered
                with open(os.path.join(packet, "diff.patch"), encoding="utf-8") as f:
                    self.assertIn("+row = 2", f.read())  # an attribute of the delivery hides nothing
                code, out = self.run_it("--repo", self.out, "--base", "before", script=(sys.executable, "-I", SCAN))
                self.assertEqual((code, json.loads(out)["files"]), (0, 6), out)
                code, out = self.run_it("--repo", self.out, "--base", "before",
                                        script=(sys.executable, "-I", os.path.join(SCRIPTS, "review_seats.py")))
                self.assertEqual(code, 1, out)          # measured: code changed, so three seats
                where = (os.path.join(self.t.name, "records"), "--hash", "h1", "--repo", self.out, "--base", "before")
                record = (sys.executable, "-I", os.path.join(SCRIPTS, "review_record.py"))
                self.assertEqual(self.run_it(where[0], "record", *where[1:], "--verdict", "merge", "--round", "1", "--risk", "R1",
                                             script=record)[0], 0)
                self.assertEqual(self.run_it(where[0], "check", *where[1:], script=record)[0], 0)

    def test_every_byte_is_the_one_delivered(self):
        self.folder(self.after, {"crlf.txt": "a\r\nb\r\n"})
        self.assertEqual(self.run_it(self.before, self.after, self.out)[0], 0)
        for name in ("crlf.txt", "sub/note.txt"):
            with open(os.path.join(self.after, name), "rb") as f:
                blob = subprocess.run(["git", "-C", self.out, "show", f"HEAD:{name}"], check=True, capture_output=True, env=ENV).stdout
                self.assertEqual(blob, f.read())

    def test_a_first_delivery_has_no_before(self):
        code, out = self.run_it("-", self.after, self.out)
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.git("diff", "--name-only", "before", "HEAD").split()), len(AFTER))

    def test_a_hostile_zip_is_refused_and_writes_nothing(self):
        dev = stat.S_IFCHR | 0o666
        hostile = {
            "leaves the folder": [("../evil.txt", "x")], "leaves from inside": [("a/../../evil.txt", "x")],
            "absolute": [("/abs.txt", "x")], "windows drive": [("C:\\evil.txt", "x")], "windows up": [("..\\evil.txt", "x")],
            "windows share": [("\\\\host\\evil.txt", "x")],
            "link": [("evil-link", "/etc/passwd", stat.S_IFLNK | 0o777)], "device": [("evil-dev", "", dev)],
            "git folder": [(".git/hooks/pre-commit", "x")], "git folder in capitals": [("sub/.GIT/config", "x")],
            "git folder with a dot": [("sub/.git./config", "x")],
            "same name twice": [("evil.txt", "good"), ("evil.txt", "bad")], "file and folder": [("evil", "x"), ("evil/a.txt", "x")],
            "control character": [("evil\n.txt", "x")], "empty name": [("a//evil.txt", "x")],
        }
        for why, entries in hostile.items():
            with self.subTest(why=why):
                code, out = self.run_it(self.before, self.zip([("good.txt", "x"), *entries]), self.out)
                self.assertEqual(code, 1, out)
                self.assertIn("evil" if "evil" in entries[0][0] else entries[0][0].split("/")[-1], out)
                self.assertFalse(os.path.exists(self.out))
                self.assertEqual(sorted(os.listdir(self.t.name)), ["in"])
                self.assertEqual(sorted(os.listdir(os.path.dirname(self.out))), ["after", "after.zip", "before"])
        good = self.zip([("good.txt", "x"), ("sub/", "", stat.S_IFDIR | 0o755), ("sub/a.txt", "y")])
        self.assertEqual(self.run_it(self.before, good, self.out)[0], 0, "the control: a plain zip passes")

    def test_a_zip_that_cannot_be_read_whole_is_refused(self):
        path = self.zip([("evil.txt", "abcdefgh" * 50)])
        with open(path, "rb") as f:
            data = bytearray(f.read())
        locked, broken = bytearray(data), bytearray(data)
        for at in (locked.find(b"PK\x03\x04") + 6, locked.find(b"PK\x01\x02") + 8):
            locked[at] |= 1                                     # the flag of a password
        broken[broken.find(b"evil.txt") + 12] ^= 0xFF           # one byte of the content
        for why, raw in (("password", locked), ("content", broken), ("not a zip", b"PK nothing")):
            with self.subTest(why=why):
                with open(path, "wb") as f:
                    f.write(raw)
                code, out = self.run_it(self.before, path, self.out)
                self.assertEqual(code, 2 if why == "not a zip" else 1, out)
                self.assertFalse(os.path.exists(self.out))
        big = self.zip([("evil.bin", "0" * (3 << 20))])
        code, out = self.run_it(self.before, big, self.out, "--max-mb", "2")
        self.assertEqual(code, 1, out)
        self.assertFalse(os.path.exists(self.out))
        self.assertEqual(self.run_it(self.before, big, self.out, "--max-mb", "4")[0], 0)

    def test_no_mode_is_inherited_and_the_lost_one_is_told(self):
        path = self.zip([("run.sh", "x", stat.S_IFREG | 0o6755), ("a.txt", "x")])
        code, out = self.run_it(self.before, path, self.out)
        self.assertEqual(code, 0, out)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.out, "run.sh")).st_mode) & 0o6111, 0)
        self.assertIn("100644", self.git("ls-tree", "HEAD", "run.sh"))
        self.assertIn("run.sh", out)
        self.assertNotIn("a.txt", out)

    def test_a_link_or_a_repository_in_a_folder_is_refused(self):
        os.symlink("/etc/hostname", os.path.join(self.after, "evil-link"))
        code, out = self.run_it(self.before, self.after, self.out)
        self.assertEqual(code, 1, out)
        self.assertIn("evil-link", out)
        os.remove(os.path.join(self.after, "evil-link"))
        self.folder(self.after, {".git/config": "x\n"})
        code, out = self.run_it(self.before, self.after, self.out)
        self.assertEqual(code, 1, out)
        self.assertFalse(os.path.exists(self.out))

    def test_the_sha_can_be_repeated_by_hand(self):
        path = self.zip(AFTER.items())
        with open(path, "rb") as f:
            want = hashlib.sha256(f.read()).hexdigest()
        code, out = self.run_it(self.before, path, self.out)
        self.assertEqual(code, 0, out)
        self.assertIn(want, out)
        code, out = self.run_it(self.before, self.after, self.out + "2")
        after, line = out[out.index("after: "):].splitlines()[:2]     # the hash, then the command that repeats it
        r = subprocess.run(["bash", "-c", line[len("repeat: "):]], capture_output=True, text=True, check=True)
        self.assertIn(r.stdout.split()[0], after)
        self.folder(self.after, {"app.py": "row = 3\n"})
        self.assertNotIn(r.stdout.split()[0], self.run_it(self.before, self.after, self.out + "3")[1])

    def test_usage_errors_are_short(self):
        os.makedirs(self.out)
        with open(os.path.join(self.out, "mine.txt"), "w") as f:
            f.write("keep\n")
        for args in ((self.before, self.after, self.out), (self.before, self.t.name + "/none", self.out + "2"),
                     (self.before, self.after, os.path.join(self.after, "out")), (self.before, self.before, self.out + "2"), ()):
            with self.subTest(args=args):
                code, out = self.run_it(*args)
                self.assertEqual(code, 2, out)
        self.assertEqual(os.listdir(self.out), ["mine.txt"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
