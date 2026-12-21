"""Tests of scripts/fidelity.mjs on a rendered page: the steps that reach a state and the theme of the
prototype. Expected values come from SKILL.md step 7 (each viewport, both themes, every state of the
approved prototype) and AGENTS.md (a usage error is exit 2, never a traceback).

The render tests need node and playwright (skipped without them, as in a CI with no browser).

Run: python3 -I core/design/design-first/tests/test_fidelity_render.py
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
FIDELITY = os.path.join(HERE, "scripts", "fidelity.mjs")
CANVAS = os.path.join(HERE, "templates", "canvas")
NODE = shutil.which("node")
BROWSER = bool(NODE) and subprocess.run(
    [NODE, "-e", "process.exit(require('fs').existsSync(require('playwright').chromium.executablePath()) ? 0 : 1)"],
    capture_output=True).returncode == 0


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


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fidelity-render-")
        self.addCleanup(shutil.rmtree, self.dir)

    def write(self, name, text):
        p = os.path.join(self.dir, name)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        return p

    def run_spec(self, spec, *args):
        p = self.write("spec.json", json.dumps(spec))
        r = subprocess.run([NODE, FIDELITY, "--spec", p, "--out", os.path.join(self.dir, "out"), *args],
                           capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout + r.stderr


@unittest.skipUnless(BROWSER, "node or playwright with a browser not installed")
class Render(Base):
    FORM = ('<!doctype html><title>t</title><input id="q" value="old"><p id="out" style="color:#111111">x</p><script>'
            'q.onkeydown = (e) => { if (e.key === "Enter" && q.value === "42") out.style.color = "#ff0000"; };</script>')

    def test_fill_and_press_reach_the_state(self):
        url = pathlib.Path(self.write("app.html", self.FORM)).as_uri()
        spec = {"url": url, "elements": [{"name": "out", "selector": "#out", "expect": {"color": "#ff0000"}}],
                "before": [{"action": "fill", "selector": "#q", "value": 42}, {"action": "press", "value": "Enter"}]}
        code, out = self.run_spec(spec)
        self.assertEqual(code, 0, out)

    def test_a_page_that_polls_is_measured_and_the_wait_is_said(self):
        code, out = self.run_spec({"url": polling_app(self), "elements": [{"name": "p", "selector": "#p", "expect": {"color": "#111111"}}]})
        self.assertEqual(code, 0, out)
        self.assertIn("kept the network busy", out)

    def test_a_state_that_cannot_be_reached_or_an_app_down_is_exit_2(self):
        el = [{"name": "out", "selector": "#out", "expect": {"color": "#ff0000"}}]
        code, out = self.run_spec({"url": "http://127.0.0.1:9/", "elements": el})
        self.assertEqual(code, 2, out)
        self.assertNotIn("    at ", out)
        self.assertIn("127.0.0.1:9", out)

    def dark(self, query, scheme="dark"):
        """An app that follows the system theme against an artboard of the canvas template."""
        page = os.path.join(CANVAS, "orders-default.html")
        sha = subprocess.run([NODE, FIDELITY, "--digest", page], capture_output=True, text=True).stdout.strip()
        with open(page, encoding="utf-8") as f:
            app = f.read().replace("<script src=\"canvas.js\"></script>", "")
        self.assertNotIn("canvas.js", app)
        app_dir = os.path.join(self.dir, "app")
        shutil.copytree(CANVAS, app_dir)
        follow = ("<script>document.documentElement.setAttribute('data-theme', "
                  "matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')</script></head>")
        with open(os.path.join(app_dir, "orders-default.html"), "w", encoding="utf-8") as f:
            f.write(app.replace("</head>", follow))
        spec = {"url": pathlib.Path(app_dir, "orders-default.html").as_uri(), "prototypeSha256": sha,
                "elements": [{"name": "page", "selector": "body", "props": ["background-color", "color"]}]}
        if scheme:
            spec["colorScheme"] = scheme
        return self.run_spec(spec, "--prototype", page + query)

    def test_a_mismatch_with_no_scheme_in_the_spec_names_the_theme(self):
        code, out = self.dark("?theme=dark", scheme=None)
        self.assertEqual(code, 1, out)
        self.assertIn("colorScheme", out)

    def test_dark_spec_against_a_light_artboard_names_the_switch(self):
        code, out = self.dark("")
        self.assertEqual(code, 2, out)
        self.assertIn("?theme=dark", out)

    def test_dark_spec_against_the_dark_artboard_passes(self):
        code, out = self.dark("?theme=dark")
        self.assertEqual(code, 0, out)


@unittest.skipUnless(NODE, "node not installed")
class Usage(Base):
    def test_a_step_the_script_does_not_run_is_refused(self):
        el = [{"name": "h", "selector": "h1", "expect": {"color": "#000000"}}]
        for before in ([{"action": "type", "selector": "#q", "value": "x"}], [{"selector": "#q"}], [{"action": "click"}],
                       [{"action": "fill", "selector": "#q"}], [{"action": "press"}], [None], {"action": "click", "selector": "#q"}):
            code, out = self.run_spec({"url": "http://127.0.0.1:9/", "elements": el, "before": before})
            self.assertEqual(code, 2, f"{before}: {out}")
            self.assertIn("bad input: before", out, before)

    def test_an_unknown_option_is_refused(self):
        el = [{"name": "h", "selector": "h1", "expect": {"color": "#000000"}}]
        code, out = self.run_spec({"url": "http://127.0.0.1:9/", "elements": el}, "--protoype", "x.html")
        self.assertEqual(code, 2, out)
        self.assertIn("--protoype", out)


if __name__ == "__main__":
    unittest.main()
