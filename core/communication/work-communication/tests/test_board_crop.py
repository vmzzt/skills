"""board.mjs: a crop with an outline beside the whole capture, the capture left intact with its sha256 written,
and one board per theme chosen by the profile (delivery.board_themes; no profile: both).
Expected values come from the brief of the lot (SKILL.md Step 5 and references/front-pr.md): the capture file keeps the
same sha256 before and after the board, the sha256 is written in the output, themes default to light and dark.
The bad-input tests need only node; the render tests need node and playwright with a browser (skipped without them).

The geometry, the HTML of the board and the refusal of an output over a capture are tested with node alone (the pure
parts live in scripts/board_layout.mjs, and `--html-out` writes the board without a browser): the CI has no browser, so a
test that needs one never runs there. The render tests say why they were skipped.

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


LAYOUT = os.path.join(os.path.dirname(BOARD), "board_layout.mjs")


def layout(expr):
    """Evaluate a JS expression that uses the pure module; returns the JSON it prints."""
    code = f"import * as m from {json.dumps('file://' + LAYOUT)}; console.log(JSON.stringify({expr}));"
    r = subprocess.run([NODE, "--input-type=module", "-e", code], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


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


@unittest.skipUnless(NODE, "node not installed")
class Geometry(unittest.TestCase):
    """Expected values are worked out by hand from the definition: a crop x,y,w,h in pixels of the capture sits at
    x/W, y/H, w/W, h/H of the whole capture, and the cut is drawn 380 px wide, so the zoom is 380/w."""

    def test_the_cut_sits_in_the_right_place_at_1x_and_at_2x(self):
        one = layout("m.cropLayout(400, 300, [40, 60, 120, 80])")
        two = layout("m.cropLayout(800, 600, [80, 120, 240, 160])")   # the same region, in the pixels of a 2x capture
        for got in (one, two):
            self.assertAlmostEqual(got["box"]["left"], 10)
            self.assertAlmostEqual(got["box"]["top"], 20)
            self.assertAlmostEqual(got["box"]["width"], 30)
            self.assertAlmostEqual(got["box"]["height"], 80 / 300 * 100)
        # 1x: zoom 380/120; whole capture 400x300 is drawn 1267x950; the cut starts at (-127, -190)
        self.assertEqual(one["cut"], {"width": 380, "height": 253, "bgWidth": 1267, "bgHeight": 950, "bgX": -127, "bgY": -190})
        # 2x: zoom 380/240; the whole capture is 800x600, drawn 1267x950: the same picture
        self.assertEqual(two["cut"], one["cut"])

    def test_a_crop_outside_the_capture_is_an_error(self):
        r = subprocess.run([NODE, "--input-type=module", "-e",
                            f"import * as m from {json.dumps('file://' + LAYOUT)}; m.cropLayout(400, 300, [350, 0, 100, 10]);"],
                           capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("outside the capture", r.stderr)

    def test_themes_pick_the_files_of_their_own_theme(self):
        jobs = layout("m.boardJobs({out: 'shots/board-1.png', title: 'T', leftName: 'before', rightName: 'after', themes: ['light', 'dark']})")
        self.assertEqual([(j["out"], j["left"], j["right"]) for j in jobs],
                         [("shots/board-1-light.png", "before-light.png", "after-light.png"),
                          ("shots/board-1-dark.png", "before-dark.png", "after-dark.png")])
        self.assertEqual(layout("m.boardJobs({out: 'b.png', title: 'T', left: 'a.png', themes: []})"),
                         [{"out": "b.png", "heading": "T", "left": "a.png", "suffix": ""}])

    def test_the_html_has_the_outline_the_frame_the_zoom_and_the_hash(self):
        html = layout("m.boardHtml([m.panelHtml({file: 'a.png', sha: 'ab'.repeat(32), label: 'BEFORE', color: '#b45309', suffix: '', "
                      "caption: 'x|y', src: 'data:image/png;base64,AAAA', W: 400, H: 300, crop: [40, 60, 120, 80]})], 'Title')")
        self.assertIn(".box{position:absolute;border:4px solid #e11d48", html)       # the outline on the whole capture
        self.assertIn(".cut{border:4px solid #e11d48", html)                          # the frame of the zoomed cut
        self.assertIn("img{display:block;width:100%;border:2px solid #9ca3af", html)   # the frame of the capture
        self.assertIn("left:10%;top:20%;width:30%;", html)
        self.assertIn("width:380px;height:253px;background-image:url(data:image/png;base64,AAAA)", html)
        self.assertIn("background-size:1267px 950px;background-position:-127px -190px", html)
        self.assertIn("a.png sha256 " + "ab" * 32, html)
        self.assertEqual(html.count('src="data:image/png;base64,AAAA"'), 1)             # the whole capture, never replaced by the cut

    def test_a_panel_with_no_crop_has_no_outline_box(self):
        html = layout("m.panelHtml({file: 'a.png', sha: 'cd'.repeat(32), label: 'L', color: '#000', suffix: '', caption: '', "
                      "src: 'data:x', W: 0, H: 0, crop: null}).html")
        self.assertNotIn('class="box"', html)
        self.assertNotIn('class="cut"', html)
        self.assertIn("cd" * 32, html)


@unittest.skipUnless(NODE, "node not installed")
class WithoutBrowser(unittest.TestCase):
    """The whole board as HTML (--html-out), so the wiring of board.mjs is tested with no browser."""

    def make(self):
        return shots_dir(self)

    def html(self, d, *args):
        out = os.path.join(d, "board.html")
        r = board(d, "--out", os.path.join(d, "board-1.png"), "--html-out", out, *args)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(out, encoding="utf-8") as f:
            return f.read(), r.stdout

    def b64(self, d, name):
        import base64
        with open(os.path.join(d, name), "rb") as f:
            return base64.b64encode(f.read()).decode()

    def test_the_dark_board_carries_the_dark_captures(self):
        d = self.make()
        html, _ = self.html(d, "--left-name", "before", "--left-label", "BEFORE", "--right-name", "after", "--right-label", "AFTER")
        light, dark = html.split("<!-- next board -->")
        self.assertIn(self.b64(d, "before-light.png"), light)
        self.assertIn(self.b64(d, "after-light.png"), light)
        self.assertNotIn(self.b64(d, "before-dark.png"), light)
        self.assertIn(self.b64(d, "before-dark.png"), dark)
        self.assertIn(self.b64(d, "after-dark.png"), dark)
        self.assertNotIn(self.b64(d, "before-light.png"), dark)
        self.assertIn("[light]", light)
        self.assertIn("[dark]", dark)

    def test_the_board_shows_the_crop_the_outline_and_the_hash_of_each_capture(self):
        d = self.make()
        html, out = self.html(d, "--left", "before-light.png", "--left-label", "BEFORE", "--left-crop", "40,60,120,80",
                              "--right", "after-light.png", "--right-label", "AFTER", "--right-crop", "40,60,120,80")
        self.assertEqual(html.count('class="box"'), 2)
        self.assertEqual(html.count('class="cut"'), 2)
        self.assertIn("left:10%;top:20%;width:30%;", html)
        self.assertIn("background-position:-127px -190px", html)
        for n in ("before-light.png", "after-light.png"):
            self.assertIn(f"{n} sha256 {sha(os.path.join(d, n))}", html)   # written on the board
            self.assertIn(f"{n} sha256 {sha(os.path.join(d, n))}", out)    # and printed

    def test_no_crop_means_no_box(self):
        d = self.make()
        html, _ = self.html(d, "--left", "before-light.png", "--left-label", "BEFORE")
        self.assertNotIn('class="box"', html)

    def test_a_crop_for_a_missing_right_panel_is_refused(self):
        d = self.make()
        r = board(d, "--out", os.path.join(d, "b.png"), "--left", "before-light.png", "--left-label", "BEFORE", "--right-crop", "0,0,10,10")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("--right-crop", r.stderr)

    def test_an_output_over_a_capture_is_refused_and_nothing_is_touched(self):
        d = self.make()
        before = {n: sha(os.path.join(d, n)) for n in os.listdir(d)}
        cases = (
            ("--out", os.path.join(d, "before.png"), "--left-name", "before", "--left-label", "B"),            # becomes before-light.png
            ("--out", os.path.join(d, "before-light.png"), "--left", "before-light.png", "--left-label", "B"),
            ("--out", os.path.join(d, "shots.json"), "--left", "before-light.png", "--left-label", "B"),
            ("--out", os.path.join(d, ".", "after-dark.png"), "--left", "before-light.png", "--left-label", "B"),
        )
        for args in cases:
            r = board(d, *args)
            self.assertEqual(r.returncode, 2, f"{args}: {r.stdout}{r.stderr}")
            self.assertIn("nothing was written", r.stderr)
            self.assertEqual({n: sha(os.path.join(d, n)) for n in os.listdir(d)}, before, args)
        link = os.path.join(d, "link.png")
        os.symlink(os.path.join(d, "after-light.png"), link)
        r = board(d, "--out", link, "--left", "before-light.png", "--left-label", "B")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertEqual(sha(os.path.join(d, "after-light.png")), before["after-light.png"])

    def test_html_out_over_a_capture_is_refused_too(self):
        d = self.make()
        r = board(d, "--out", os.path.join(d, "b.png"), "--html-out", os.path.join(d, "before-light.png"), "--left", "before-light.png", "--left-label", "B")
        self.assertEqual(r.returncode, 2, r.stderr)


@unittest.skipUnless(BROWSER, "SKIPPED: no node with playwright and a browser here (the CI has none); the geometry and the HTML are tested above without one")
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
