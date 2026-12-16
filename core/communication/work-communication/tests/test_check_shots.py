"""Regression tests of scripts/check_shots.py (no browser: the PNG files are built here).

Run: python3 -I core/communication/work-communication/tests/test_check_shots.py
"""
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(HERE, "scripts", "check_shots.py")


def png(w, h, shade=255):
    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + bytes([shade]) * w for _ in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


class Shots(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="shots-")
        self.manifest = []

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def add(self, name, theme, w=40, h=30, url="http://localhost:3000/orders?tab=1", steps="abc", record=True,
            **extra):
        data = png(w, h, 200 if name == "after" else 100)
        f = f"{name}-{theme}.png"
        with open(os.path.join(self.dir, f), "wb") as fh:
            fh.write(data)
        if record:
            e = {"file": f, "name": name, "theme": theme, "url": url, "width": w, "height": h, "scale": 1,
                 "fullPage": False, "stepsSha256": steps, "sha256": hashlib.sha256(data).hexdigest(),
                 "build": "base-1a2b3c" if name.startswith("before") else "pr-4d5e6f"}
            e["buildObserved"] = e["build"]          # what the running app reported at capture
            e["buildUrl"] = url.split("/orders")[0] + "/version"   # read on the origin of the capture
            e.update(extra)
            self.manifest.append(e)
        return f

    def run_check(self, *args):
        with open(os.path.join(self.dir, "shots.json"), "w", encoding="utf-8") as fh:
            json.dump(self.manifest, fh)
        r = subprocess.run([sys.executable, "-I", SCRIPT, self.dir, *args], capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    def full_pair(self):
        for t in ("light", "dark"):
            self.add("before", t, url="http://localhost:3000/orders?tab=1")
            self.add("after", t, url="http://localhost:4000/orders?tab=1")

    def test_good_pair_prints_the_table(self):
        self.full_pair()
        code, out = self.run_check("--pair", "before:after")
        self.assertEqual(code, 0, out)
        self.assertIn("| before / after, light | `before-light.png` | `after-light.png` |", out)
        self.assertIn("| before / after, dark |", out)

    def test_base_url_makes_image_links(self):
        self.full_pair()
        code, out = self.run_check("--pair", "before:after", "--base-url", "https://example.com/files/")
        self.assertEqual(code, 0, out)
        self.assertIn("![before-light.png](https://example.com/files/before-light.png)", out)

    def same_bytes(self):
        for e in self.manifest:
            if e["name"] == "after":
                b = next(x for x in self.manifest if x["name"] == "before" and x["theme"] == e["theme"])
                with open(os.path.join(self.dir, b["file"]), "rb") as fh:
                    data = fh.read()
                with open(os.path.join(self.dir, e["file"]), "wb") as fh:
                    fh.write(data)
                e["sha256"] = b["sha256"]

    def test_control_pair_of_a_screen_that_must_not_change_passes_with_equal_pixels(self):
        # two builds, a role whose screen must stay the same: equal pixels ARE the proof
        self.full_pair()
        self.same_bytes()
        code, out = self.run_check("--same", "before:after")
        self.assertEqual(code, 0, out)

    def test_control_pair_whose_screen_changed_fails(self):
        self.full_pair()
        code, out = self.run_check("--same", "before:after")
        self.assertEqual(code, 1, out)
        self.assertIn("control", out)

    def test_build_not_observed_on_the_running_app_is_refused(self):
        # a label from rev-parse while the server kept the old build: what the app reports decides
        self.full_pair()
        for e in self.manifest:
            if e["name"] == "after":
                e["buildObserved"] = "base-1a2b3c"
        code, out = self.run_check("--pair", "before:after")
        self.assertEqual(code, 1, out)
        self.assertIn("observed", out)
        for e in self.manifest:
            e.pop("buildObserved", None)
        code, out = self.run_check("--pair", "before:after")
        self.assertEqual(code, 1, out)
        self.assertIn("observed", out)

    def test_one_file_under_two_entries_is_refused(self):
        # the same PNG recorded as before and after proves no change, whatever the names say
        self.full_pair()
        for e in self.manifest:
            if e["name"] == "after":
                b = next(x for x in self.manifest if x["name"] == "before" and x["theme"] == e["theme"])
                os.remove(os.path.join(self.dir, e["file"]))
                e["file"], e["sha256"] = b["file"], b["sha256"]
        code, out = self.run_check("--pair", "before:after")
        self.assertEqual(code, 1, out)
        self.assertIn("same image", out)

    def test_identical_bytes_on_both_sides_are_refused(self):
        self.full_pair()
        for e in self.manifest:
            if e["name"] == "after":
                b = next(x for x in self.manifest if x["name"] == "before" and x["theme"] == e["theme"])
                with open(os.path.join(self.dir, b["file"]), "rb") as fh:
                    data = fh.read()
                with open(os.path.join(self.dir, e["file"]), "wb") as fh:
                    fh.write(data)
                e["sha256"] = b["sha256"]
        code, out = self.run_check("--pair", "before:after")
        self.assertEqual(code, 1, out)
        self.assertIn("same image", out)

    def test_build_read_on_another_origin_is_refused(self):
        # the build of a side is what the app under capture reports: its build page shares the origin of
        # the captured url (work-communication: "a page of the running app that prints its build")
        self.full_pair()
        for e in self.manifest:
            if e["name"] == "before":
                e["buildUrl"] = "http://127.0.0.1:9999/version"
        code, out = self.run_check("--pair", "before:after")
        self.assertEqual(code, 1, out)
        self.assertIn("another origin", out)

    def test_build_without_its_build_page_is_refused(self):
        self.full_pair()
        for e in self.manifest:
            e.pop("buildUrl")
        code, out = self.run_check("--pair", "before:after")
        self.assertEqual(code, 1, out)
        self.assertIn("buildUrl", out)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_shot_refuses_a_build_page_or_a_step_on_another_origin(self):
        shot = os.path.join(HERE, "scripts", "shot.mjs")
        base = ["node", shot, "--url", "http://127.0.0.1:3000/orders", "--name", "before", "--build", "aaa1111",
                "--out", self.dir]
        r = subprocess.run(base + ["--build-url", "http://127.0.0.1:4000/version"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("same origin", r.stderr)
        steps = os.path.join(self.dir, "steps.json")
        with open(steps, "w", encoding="utf-8") as fh:
            json.dump([{"goto": "https://other.example.com/orders"}], fh)
        r = subprocess.run(base + ["--build-url", "/version", "--steps", steps], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("same origin", r.stderr)

    @unittest.skipUnless(shutil.which("node") and subprocess.run(
        ["node", "-e", "try{require('playwright')}catch{require('playwright-core')}"], capture_output=True).returncode == 0,
        "playwright not installed (NODE_PATH)")
    def test_a_build_page_that_redirects_is_not_the_build_of_the_app(self):
        # the build of a side is what the app under capture reports (work-communication): a /go route on
        # the same origin that answers 302 to another server is never that report
        import http.server
        import threading
        other_dir = tempfile.mkdtemp(prefix="shots-other-")
        with open(os.path.join(other_dir, "version"), "w") as fh:
            fh.write("build: bbb2222\n")
        other = http.server.ThreadingHTTPServer(("127.0.0.1", 0), lambda *a: http.server.SimpleHTTPRequestHandler(
            *a, directory=other_dir))
        to = f"http://127.0.0.1:{other.server_address[1]}/version"

        class App(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path.startswith("/go"):
                    self.send_response(302)
                    self.send_header("Location", to)
                    self.end_headers()
                    return
                body = b"<h1>old</h1>" if self.path == "/" else b"build: aaa1111\n"
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        app = http.server.ThreadingHTTPServer(("127.0.0.1", 0), App)
        for srv in (other, app):
            threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            r = subprocess.run(["node", os.path.join(HERE, "scripts", "shot.mjs"), "--url",
                                f"http://127.0.0.1:{app.server_address[1]}/", "--name", "after", "--build", "bbb2222",
                                "--build-url", "/go", "--out", self.dir, "--themes", "light"],
                               capture_output=True, text=True, timeout=120)
            entry = json.load(open(os.path.join(self.dir, "shots.json")))[0] if r.returncode == 0 else {}
            self.assertNotEqual(entry.get("buildObserved"), "bbb2222", r.stdout + r.stderr)
            self.assertIn("redirect", r.stderr)
        finally:
            other.shutdown()
            app.shutdown()

    def test_every_capture_recipe_names_its_build(self):
        # shot.mjs exits 2 without --build and --build-url: every recipe in the skill passes both
        root = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
        bad = []
        for dp, _, fs in os.walk(root):
            for f in fs:
                if f.endswith(".md"):
                    for n, line in enumerate(open(os.path.join(dp, f), encoding="utf-8"), 1):
                        if "shot.mjs" in line and "--url" in line and not (
                                "--build " in line and "--build-url" in line):
                            bad.append(f"{os.path.relpath(os.path.join(dp, f), root)}:{n}")
        self.assertEqual(bad, [])

    def test_image_not_captured_by_shot_is_refused(self):
        self.full_pair()
        self.add("mockup", "light", record=False)
        code, out = self.run_check("--pair", "before:after")
        self.assertEqual(code, 1)
        self.assertIn("error untracked: mockup-light.png", out)

    def test_edited_after_capture_is_refused(self):
        self.full_pair()
        with open(os.path.join(self.dir, "after-light.png"), "ab") as fh:
            fh.write(b"x")
        code, out = self.run_check("--pair", "before:after")
        self.assertEqual(code, 1)
        self.assertIn("error edited: after-light.png changed after capture", out)

    def test_cropped_image_is_refused(self):
        self.full_pair()
        self.manifest[0]["width"] = 80
        code, out = self.run_check("--pair", "before:after", "--themes", "dark")
        self.assertEqual(code, 1)
        self.assertIn("error size: before-light.png is 40x30, viewport says 80x30", out)

    def test_different_viewport_or_state_is_refused(self):
        self.add("before", "light")
        self.add("after", "light", steps="other")
        code, out = self.run_check("--pair", "before:after", "--themes", "light")
        self.assertEqual(code, 1)
        self.assertIn("error state", out)
        self.manifest, _ = [], None
        self.add("before", "light", w=40)
        self.add("after", "light", w=50)
        code, out = self.run_check("--pair", "before:after", "--themes", "light")
        self.assertIn("error viewport: before/after light: width 40 vs 50", out)

    def test_same_capture_on_both_sides_is_refused(self):
        # front-pr.md step 2: before is the base build, after is the PR build
        self.add("before", "light")
        code, out = self.run_check("--pair", "before:before", "--themes", "light")
        self.assertEqual(code, 1, out)
        self.assertIn("error build", out)

    def test_same_build_on_both_sides_is_refused(self):
        self.add("before", "light")
        self.add("after", "light", build="base-1a2b3c")
        code, out = self.run_check("--pair", "before:after", "--themes", "light")
        self.assertEqual(code, 1, out)
        self.assertIn("error build", out)

    def test_capture_without_build_is_refused(self):
        self.add("before", "light", build="")
        self.add("after", "light")
        code, out = self.run_check("--pair", "before:after", "--themes", "light")
        self.assertEqual(code, 1, out)
        self.assertIn("error build", out)

    def test_missing_dark_theme_is_refused(self):
        self.add("before", "light")
        self.add("after", "light")
        code, out = self.run_check("--pair", "before:after")
        self.assertEqual(code, 1)
        self.assertIn("error theme: no dark capture for before, after", out)


class Usage(unittest.TestCase):
    def call(self, *args):
        return subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True)

    def test_missing_folder_and_bad_pair(self):
        r = self.call("/nonexistent-skills-check/dir", "--pair", "a:b")
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)
        d = tempfile.mkdtemp()
        try:
            self.assertEqual(self.call(d, "--pair", "only-one").returncode, 2)
            with open(os.path.join(d, "shots.json"), "w") as fh:
                fh.write("{not json")
            r = self.call(d, "--pair", "a:b")
            self.assertEqual(r.returncode, 2)
            self.assertNotIn("Traceback", r.stderr)
        finally:
            shutil.rmtree(d)

    def test_help(self):
        r = self.call("--help")
        self.assertEqual(r.returncode, 0)
        self.assertIn("usage", r.stdout.lower())


if __name__ == "__main__":
    unittest.main()
