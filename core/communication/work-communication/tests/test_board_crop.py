"""board.mjs: a crop with an outline beside the whole capture, the capture left intact with its sha256 written,
and one board per theme chosen by the profile (delivery.board_themes; no profile: both).
Expected values come from the brief of the lot (SKILL.md Step 5 and references/front-pr.md): the capture file keeps the
same sha256 before and after the board, the sha256 is written in the output, themes default to light and dark.
The bad-input tests need only node; the render tests need node and playwright with a browser (skipped without them).

Run: python3 -I core/communication/work-communication/tests/test_board_crop.py
"""
import hashlib
import json
import os
import shutil
import struct
import subprocess
import tempfile
import unittest
import zlib

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOARD = os.environ.get("BOARD_MJS", os.path.join(HERE, "scripts", "board.mjs"))
NODE = shutil.which("node")
BROWSER = bool(NODE) and subprocess.run(
    [NODE, "-e", "process.exit(require('fs').existsSync(require('playwright').chromium.executablePath()) ? 0 : 1)"],
    capture_output=True).returncode == 0


def png(width, height, shade):
    """A real PNG, with a pattern so that a crop is not the same as the whole."""
    rows = b"".join(b"\x00" + bytes((shade + x * 3 // 4 + y // 3) % 256 for x in range(width) for _ in range(3)) for y in range(height))

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def shots_dir(test, names=("before-light", "after-light", "before-dark", "after-dark")):
    d = tempfile.mkdtemp(prefix="board-crop-")
    test.addCleanup(shutil.rmtree, d)
    manifest = []
    for n, name in enumerate(names):
        with open(os.path.join(d, f"{name}.png"), "wb") as f:
            f.write(png(400, 300, 40 * n))
        manifest.append({"file": f"{name}.png", "sha256": sha(os.path.join(d, f"{name}.png"))})
    with open(os.path.join(d, "shots.json"), "w") as f:
        json.dump(manifest, f)
    return d


def board(d, *args):
    env = dict(os.environ)
    env.setdefault("NODE_PATH", "")
    return subprocess.run([NODE, BOARD, "--dir", d, "--title", "1. Stock alerts", *args], capture_output=True, text=True, timeout=120, env=env)


@unittest.skipUnless(NODE, "node not installed")
class Input(unittest.TestCase):
    def test_a_crop_outside_the_capture_or_malformed_is_exit_2(self):
        d = shots_dir(self)
        for crop in ("10,10,500,50", "1,2,3", "a,b,c,d", "0,0,0,10", "-1,0,5,5"):
            r = board(d, "--out", os.path.join(d, "b.png"), "--left", "before-light.png", "--left-label", "BEFORE", "--left-crop", crop)
            self.assertEqual(r.returncode, 2, crop + r.stdout + r.stderr)
            self.assertIn("crop", r.stderr.splitlines()[0])

    def test_names_and_files_exclude_each_other_and_themes_are_checked(self):
        d = shots_dir(self)
        r = board(d, "--out", os.path.join(d, "b.png"), "--left", "before-light.png", "--left-label", "BEFORE", "--left-name", "before")
        self.assertEqual(r.returncode, 2, r.stderr)
        r = board(d, "--out", os.path.join(d, "b.png"), "--left-name", "before", "--left-label", "BEFORE", "--themes", "sepia")
        self.assertEqual(r.returncode, 2, r.stderr)


@unittest.skipUnless(BROWSER, "node or playwright with a browser not installed")
class Render(unittest.TestCase):
    def test_the_crop_board_is_wider_and_the_capture_stays_the_same_file(self):
        d = shots_dir(self)
        before = {n: sha(os.path.join(d, n)) for n in os.listdir(d) if n.endswith(".png")}
        plain = os.path.join(d, "plain.png")
        crop = os.path.join(d, "crop.png")
        a = board(d, "--out", plain, "--left", "before-light.png", "--left-label", "BEFORE")
        b = board(d, "--out", crop, "--left", "before-light.png", "--left-label", "BEFORE", "--left-crop", "40,60,120,80")
        self.assertEqual((a.returncode, b.returncode), (0, 0), a.stderr + b.stderr)
        def width(p):
            with open(p, "rb") as f:
                return struct.unpack(">I", f.read()[16:20])[0]
        self.assertGreater(width(crop), width(plain))
        after = {n: sha(os.path.join(d, n)) for n in os.listdir(d) if n.endswith(".png") and n not in ("plain.png", "crop.png")}
        self.assertEqual(after, before)   # the capture is intact: same sha256 before and after the board
        self.assertIn(f"before-light.png sha256 {before['before-light.png']}", b.stdout)

    def test_the_sha256_of_each_capture_is_written(self):
        d = shots_dir(self)
        r = board(d, "--out", os.path.join(d, "b.png"), "--left", "before-light.png", "--left-label", "BEFORE",
                  "--right", "after-light.png", "--right-label", "AFTER", "--right-crop", "10,10,100,100")
        self.assertEqual(r.returncode, 0, r.stderr)
        for n in ("before-light.png", "after-light.png"):
            self.assertIn(f"{n} sha256 {sha(os.path.join(d, n))}", r.stdout)

    def test_a_changed_capture_is_still_refused(self):
        d = shots_dir(self)
        with open(os.path.join(d, "before-light.png"), "ab") as f:
            f.write(b"x")
        r = board(d, "--out", os.path.join(d, "b.png"), "--left", "before-light.png", "--left-label", "BEFORE", "--left-crop", "0,0,50,50")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("sha256 differs", r.stderr)

    def test_no_profile_means_both_themes_and_the_profile_picks_one(self):
        d = shots_dir(self)
        names = ("--left-name", "before", "--left-label", "BEFORE", "--right-name", "after", "--right-label", "AFTER")
        r = board(d, "--out", os.path.join(d, "board-1.png"), *names)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.exists(os.path.join(d, "board-1-light.png")) and os.path.exists(os.path.join(d, "board-1-dark.png")))
        os.remove(os.path.join(d, "board-1-light.png"))
        os.remove(os.path.join(d, "board-1-dark.png"))
        r = board(d, "--out", os.path.join(d, "board-1.png"), *names, "--themes", "dark")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.exists(os.path.join(d, "board-1-dark.png")))
        self.assertFalse(os.path.exists(os.path.join(d, "board-1-light.png")))


if __name__ == "__main__":
    unittest.main()
