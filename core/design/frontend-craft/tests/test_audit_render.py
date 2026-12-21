"""Tests of scripts/audit-render.mjs on small pages.

Expected values come from WCAG 2.2 (1.4.3 text contrast and its exemption for inactive components,
2.5.8 target size and its exception for a target in a sentence) and from CONTRACT.md section 8 (what was
not measured is said, never "clean"), never from the script's output. The contrast ratios in the comments
are the WCAG formula applied by hand to the composited colors.

The page tests need node and playwright (skipped without them, as in a CI with no browser); the usage
tests need node only.

Run: python3 -I core/design/frontend-craft/tests/test_audit_render.py
"""
import http.server
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(HERE, "scripts", "audit-render.mjs")
NODE = shutil.which("node")
BROWSER = bool(NODE) and subprocess.run(
    [NODE, "-e", "process.exit(require('fs').existsSync(require('playwright').chromium.executablePath()) ? 0 : 1)"],
    capture_output=True).returncode == 0


def audit(*args):
    r = subprocess.run([NODE, SCRIPT, *args], capture_output=True, text=True, timeout=60)
    return r.returncode, r.stdout, r.stderr


class Polling(http.server.BaseHTTPRequestHandler):
    """An app that always has a request open (long polling): its network is never idle."""

    def do_GET(self):
        body = ("<!doctype html><html lang=en><title>t</title><body><p id=p style='color:#111111;font-size:16px'>Orders</p>"
                "<script>(async () => { for (;;) await fetch('/poll'); })();</script>")
        if self.path == "/poll":
            time.sleep(2)
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(body.encode())
        except OSError:
            pass   # the browser closed while the request was open

    def log_message(self, *args):
        pass


def polling_app(test):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Polling)
    server.daemon_threads = True
    test.addCleanup(server.server_close)
    test.addCleanup(server.shutdown)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_port}/"


@unittest.skipUnless(BROWSER, "node or playwright with a browser not installed")
class Page(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="audit-render-")
        self.addCleanup(shutil.rmtree, self.dir)

    def page(self, body, css="", *args):
        p = os.path.join(self.dir, "page.html")
        with open(p, "w", encoding="utf-8") as f:
            f.write(f"<!doctype html><html lang=en><title>t</title><style>body{{font:16px/1.5 sans-serif}}{css}</style><body>{body}")
        return audit("--url", pathlib.Path(p).as_uri(), *args)

    def test_faint_text_fails_in_every_color_notation(self):
        body = ('<p id="a" style="color:oklch(0.9 0 0)">one</p>'                       # 1.35:1
                '<p id="b" style="color:rgb(0 0 0 / .15)">two</p>'                     # 1.41:1
                '<p id="c" style="color:#000;opacity:.15">three</p>'                   # 1.41:1
                '<div style="opacity:.5;background:#000"><p id="d" style="color:#fff">four</p></div>'   # white on #808080, 3.95:1
                '<p id="e" style="color:color(display-p3 .9 .9 .9)">five</p>')
        code, out, err = self.page(body)
        self.assertEqual(code, 1, out + err)
        for i in "abcde":
            self.assertIn(f"p#{i} ", out)
        self.assertIn("## Text below contrast minimum (5)", out)

    def test_readable_text_on_a_non_rgb_or_translucent_background_passes(self):
        body = ('<p style="color:#fff;background:oklch(0.15 0 0)">one</p>'
                '<div style="background:#000"><p style="color:#fff;background:rgb(0 0 0 / .85)">two</p></div>'
                '<p style="color:#fff;background:rgb(0 0 0 / .85)">three</p>')          # white on #262626, 15.1:1
        code, out, err = self.page(body)
        self.assertEqual(code, 0, out + err)

    def test_an_inactive_control_and_hidden_text_are_not_contrast_failures(self):
        # WCAG 1.4.3: no contrast requirement for an inactive component; opacity 0 is not shown
        size = "min-width:60px;min-height:48px;"
        code, out, err = self.page(f'<p>Text</p><button disabled style="{size}color:#000;opacity:.3">Save</button>'
                                   f'<button aria-disabled="true" style="{size}color:#bbb;background:#fff"><span>Send</span></button>'
                                   '<p style="opacity:0">tooltip</p>')
        self.assertEqual(code, 0, out + err)

    def test_text_over_an_image_is_reported_as_not_measured(self):
        code, out, err = self.page('<p>Text</p><div id="hero" style="background:linear-gradient(#fff,#000)"><p id="over">Over</p></div>')
        self.assertEqual(code, 0, out + err)
        self.assertRegex(out, r"(?m)^OK.*not covered: contrast of 1 text")
        self.assertIn("p#over", out)

    def test_an_opaque_card_over_an_image_is_measured(self):
        code, out, _ = self.page('<div style="background:linear-gradient(#fff,#000)"><div style="background:#fff">'
                                 '<p id="card" style="color:#ccc">Card</p></div></div>')
        self.assertEqual(code, 1, out)
        self.assertIn("p#card ", out)

    def test_a_page_with_no_text_is_never_ok(self):
        code, out, err = self.page('<div id="root"></div>')
        self.assertEqual(code, 2, out + err)
        self.assertNotIn("OK", out)

    def test_a_link_in_a_sentence_is_exempt_from_the_target_size(self):
        for body in ('<p>Read the <a href="#x">terms</a> first.</p>', '<p>Read the <strong><a href="#x">terms</a></strong> first.</p>'):
            code, out, err = self.page(body)
            self.assertEqual(code, 0, body + out + err)

    def test_a_link_outside_a_sentence_still_needs_the_target_size(self):
        for body in ('<p>Text</p><a href="#x">terms</a>', '<nav><a href="#x">Home</a> | <a href="#y">Docs</a></nav>',
                     '<div><p>Text above</p><a href="#x">terms</a></div>', '<p>Text <button>go</button> here</p>'):
            code, out, err = self.page(body)
            self.assertEqual(code, 1, body + out + err)
            self.assertNotIn("Interactive targets below 44px (0)", out)

    def test_a_page_that_polls_is_audited_and_the_wait_is_said(self):
        code, out, err = audit("--url", polling_app(self))
        self.assertEqual(code, 0, out + err)
        self.assertIn("kept the network busy", err)

    def test_the_app_down_is_a_usage_error(self):
        code, out, err = audit("--url", "http://127.0.0.1:9/")
        self.assertEqual(code, 2, out + err)
        self.assertNotIn("    at ", err)
        self.assertIn("127.0.0.1:9", err)


@unittest.skipUnless(NODE, "node not installed")
class Usage(unittest.TestCase):
    def test_bad_input_exits_2_with_one_message(self):
        d = tempfile.mkdtemp(prefix="audit-usage-")
        self.addCleanup(shutil.rmtree, d)
        cases = [["--rules", os.path.join(d, "none.json")], ["--shceme", "dark"], ["--scheme", "drak"], ["--width", "wide"], ["--rules"]]
        for name, data in (("text", "{"), ("list", "[]"), ("null", "null"), ("typo", json.dumps({"minBodyContrst": 7}))):
            p = os.path.join(d, name + ".json")
            with open(p, "w", encoding="utf-8") as f:
                f.write(data)
            cases.append(["--rules", p])
        for args in cases:
            code, out, err = audit("--url", "http://127.0.0.1:9/", *args)
            self.assertEqual(code, 2, f"{args}: {out}{err}")
            self.assertIn("bad input", err, args)
            self.assertNotIn("    at ", err, args)


if __name__ == "__main__":
    unittest.main()
