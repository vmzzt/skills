"""Usage tests of scripts/shot.mjs and scripts/board.mjs: an option the script does not know is bad
input (exit 2, AGENTS.md), never a capture that is not the one asked. No browser: the check comes first.
One capture of a page that polls needs node and playwright (skipped without them, as in a CI with no browser).

Run: python3 -I core/communication/work-communication/tests/test_capture_args.py
"""
import http.server
import os
import shutil
import subprocess
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")
SHOT = ["--url", "http://127.0.0.1:9/", "--name", "before", "--build", "abc1234", "--build-url", "/version"]
BOARD = ["--dir", "none", "--title", "t", "--left", "a.png", "--left-label", "BEFORE"]
BROWSER = bool(NODE) and subprocess.run(
    [NODE, "-e", "process.exit(require('fs').existsSync(require('playwright').chromium.executablePath()) ? 0 : 1)"],
    capture_output=True).returncode == 0


class Polling(http.server.BaseHTTPRequestHandler):
    """An app that always has a request open (long polling): its network is never idle."""

    def do_GET(self):
        body = "build abc1234" if self.path == "/version" else ("<!doctype html><html lang=en><title>t</title><body><p id=p style='color:#111111;font-size:16px'>Orders</p>"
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


@unittest.skipUnless(NODE, "node not installed")
class Options(unittest.TestCase):
    def test_unknown_repeated_or_empty_option_is_refused(self):
        out = os.path.join(tempfile.mkdtemp(prefix="capture-args-"), "out")
        for script, base in (("shot.mjs", SHOT), ("board.mjs", BOARD)):
            for extra, name in ((["--theme", "light"], "--theme"), (["--Out", "x"], "--Out"), (["--out", out], "--out"), (["light"], "light")):
                r = subprocess.run([NODE, os.path.join(HERE, "scripts", script), *base, "--out", out, *extra],
                                   capture_output=True, text=True, timeout=60)
                self.assertEqual(r.returncode, 2, f"{script} {extra}: {r.stdout}{r.stderr}")
                self.assertIn(name, r.stderr.splitlines()[0], script)
            r = subprocess.run([NODE, os.path.join(HERE, "scripts", script), *base, "--out"], capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 2, r.stderr)


@unittest.skipUnless(BROWSER, "node or playwright with a browser not installed")
class Capture(unittest.TestCase):
    def test_a_page_that_polls_is_captured_and_the_wait_is_said(self):
        url, out = polling_app(self), tempfile.mkdtemp(prefix="capture-poll-")
        self.addCleanup(shutil.rmtree, out)
        r = subprocess.run([NODE, os.path.join(HERE, "scripts", "shot.mjs"), "--url", url, "--name", "after", "--build", "abc1234",
                            "--build-url", url + "version", "--out", out, "--themes", "light"], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("kept the network busy", r.stderr)
        self.assertTrue(os.path.exists(os.path.join(out, "after-light.png")))


if __name__ == "__main__":
    unittest.main()
