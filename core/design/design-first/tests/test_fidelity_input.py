"""Input tests of scripts/fidelity.mjs that need no browser: the prototype opened is the approved one
(SKILL.md step 7: "it refuses another sha256"; references/fidelity.md), in every form the input takes.

Run: python3 -I core/design/design-first/tests/test_fidelity_input.py
"""
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIDELITY = os.path.join(HERE, "scripts", "fidelity.mjs")
TMP = tempfile.mkdtemp(prefix="fidelity-")
NODE = shutil.which("node")


def write(name, text):
    p = os.path.join(TMP, name)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    return p


APPROVED = "<h1>Title A</h1>\n"
SHA = hashlib.sha256(APPROVED.encode()).hexdigest()
# each prototype alone in its folder (spec.json and out/ live in TMP): the folder is part of the digest
os.makedirs(os.path.join(TMP, "edited"))
os.makedirs(os.path.join(TMP, "approved", "v1"))
PROTO = write("edited/proto.html", "<h1>Title B</h1>\n")  # edited after the approval


def run(prototype, sha=SHA):
    spec = {"url": "http://127.0.0.1:9/", "prototype": prototype,
            "elements": [{"name": "title", "selector": "h1", "props": ["font-size"]}]}
    if sha is not None:
        spec["prototypeSha256"] = sha
    r = subprocess.run([NODE, FIDELITY, "--spec", write("spec.json", json.dumps(spec)), "--out",
                        os.path.join(TMP, "out")], capture_output=True, text=True, cwd=TMP,
                       env=dict(os.environ, NODE_PATH=""), timeout=60)
    return r.returncode, r.stdout + r.stderr


@unittest.skipUnless(NODE, "node not installed")
class PrototypeHash(unittest.TestCase):
    def test_plain_path_of_an_edited_prototype_is_refused(self):
        code, out = run(PROTO)
        self.assertEqual(code, 2, out)
        self.assertIn("not the approved prototype", out)

    def test_file_url_of_an_edited_prototype_is_refused(self):
        code, out = run(pathlib.Path(PROTO).as_uri())
        self.assertEqual(code, 2, out)
        self.assertIn("not the approved prototype", out)

    def test_file_url_with_a_state_query_is_checked_too(self):
        code, out = run(pathlib.Path(PROTO).as_uri() + "?state=empty")
        self.assertEqual(code, 2, out)
        self.assertIn("not the approved prototype", out)

    def test_prototype_without_the_approved_hash_is_refused(self):
        code, out = run(PROTO, sha=None)
        self.assertEqual(code, 2, out)
        self.assertIn("prototypeSha256", out)

    def test_approved_file_passes_the_hash_check(self):
        ok = write("approved/v1/index.html", APPROVED)
        code, out = run(pathlib.Path(ok).as_uri() + "?state=empty")
        self.assertNotIn("not the approved prototype", out)
        self.assertNotIn("prototypeSha256", out)


@unittest.skipUnless(NODE, "node not installed")
class PrototypeBundle(unittest.TestCase):
    """fidelity.mjs and panel.py name one approved prototype by the same digest: the HTML and the
    local files it loads; an edit of a loaded CSS is another prototype."""

    def bundle(self):
        d = tempfile.mkdtemp(prefix="fidelity-bundle-")
        with open(os.path.join(d, "p.html"), "w") as f:
            f.write('<link rel="stylesheet" href="css/style.css"><h1>T</h1>\n')
        os.makedirs(os.path.join(d, "css"))
        with open(os.path.join(d, "css", "style.css"), "w") as f:
            f.write('h1 { font-size: 32px; background: url("../img/bg.png") }\n')
        os.makedirs(os.path.join(d, "img"))
        with open(os.path.join(d, "img", "bg.png"), "wb") as f:
            f.write(b"png")
        return os.path.join(d, "p.html")

    def test_same_digest_as_the_panel(self):
        import sys
        p = self.bundle()
        py = subprocess.run([sys.executable, "-I", os.path.join(HERE, "scripts", "panel.py"), "--digest", p],
                            capture_output=True, text=True)
        js = subprocess.run([NODE, FIDELITY, "--digest", p], capture_output=True, text=True)
        self.assertEqual((py.returncode, js.returncode), (0, 0), py.stderr + js.stderr)
        self.assertEqual(py.stdout.strip(), js.stdout.strip())

    def test_http_prototype_is_checked_with_the_same_digest(self):
        import functools
        import http.server
        import sys
        import threading
        p = self.bundle()
        dig = subprocess.run([sys.executable, "-I", os.path.join(HERE, "scripts", "panel.py"), "--digest", p],
                             capture_output=True, text=True).stdout.strip()
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=os.path.dirname(p))
        handler.log_message = lambda *a: None
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{srv.server_address[1]}/p.html"
            code, out = run(url, sha=dig)
            self.assertNotIn("not the approved prototype", out)
            self.assertNotIn("cannot be read", out)
            code, out = run(url, sha="0" * 64)
            self.assertIn("not the approved prototype", out)
        finally:
            srv.shutdown()

    def test_navigation_link_and_script_data_digest_like_the_panel(self):
        import sys
        d = tempfile.mkdtemp(prefix="fidelity-nav-")
        p = os.path.join(d, "p.html")
        with open(p, "w") as f:
            f.write('<a href="/orders">Orders</a><button id="b"></button><script src="app.js"></script>\n')
        with open(os.path.join(d, "app.js"), "w") as f:
            f.write("fetch('data/labels.json')\n")
        os.makedirs(os.path.join(d, "data"))
        with open(os.path.join(d, "data", "labels.json"), "w") as f:
            f.write('{"save": "Save"}\n')
        py = subprocess.run([sys.executable, "-I", os.path.join(HERE, "scripts", "panel.py"), "--digest", p],
                            capture_output=True, text=True)
        js = subprocess.run([NODE, FIDELITY, "--digest", p], capture_output=True, text=True)
        self.assertEqual((py.returncode, js.returncode), (0, 0), py.stderr + js.stderr)
        self.assertEqual(py.stdout.strip(), js.stdout.strip())

    def test_http_state_query_is_part_of_what_is_checked(self):
        # the server answers /p.html and /p.html?state=empty with different pages: the approved bytes
        # are the file, so the state the browser would open must be that file, or it is refused
        import http.server
        import sys
        import threading
        p = self.bundle()
        dig = subprocess.run([sys.executable, "-I", os.path.join(HERE, "scripts", "panel.py"), "--digest", p],
                             capture_output=True, text=True).stdout.strip()
        root = os.path.dirname(p)

        class H(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *a, **k):
                super().__init__(*a, directory=root, **k)

            def log_message(self, *a):
                pass

            def do_GET(self):
                if "state=empty" in self.path:
                    body = b"<h1>Nothing here</h1>"
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                super().do_GET()
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{srv.server_address[1]}/p.html"
            code, out = run(url + "?state=empty", sha=dig)
            self.assertIn("not the approved prototype", out)
        finally:
            srv.shutdown()

    def test_data_loaded_by_a_built_name_digests_like_the_panel_and_http_refuses_it(self):
        # the file digest takes the data under the folder; over HTTP the server lists nothing, so the
        # page that loads a file it never names is not the approved bytes: refused, never a smaller digest
        import functools
        import http.server
        import sys
        import threading
        d = tempfile.mkdtemp(prefix="fidelity-built-")
        p = os.path.join(d, "p.html")
        with open(p, "w") as f:
            f.write('<h1 id="t">T</h1><script>const s = "empty"; fetch("data/".concat(s, ".json"))</script>\n')
        os.makedirs(os.path.join(d, "data"))
        with open(os.path.join(d, "data", "empty.json"), "w") as f:
            f.write("{}\n")
        py = subprocess.run([sys.executable, "-I", os.path.join(HERE, "scripts", "panel.py"), "--digest", p],
                            capture_output=True, text=True)
        js = subprocess.run([NODE, FIDELITY, "--digest", p], capture_output=True, text=True)
        self.assertEqual((py.returncode, js.returncode), (0, 0), py.stderr + js.stderr)
        self.assertEqual(py.stdout.strip(), js.stdout.strip())
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=d)
        handler.log_message = lambda *a: None
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            code, out = run(f"http://127.0.0.1:{srv.server_address[1]}/p.html", sha=py.stdout.strip())
            self.assertEqual(code, 2, out)
            self.assertIn("not the approved prototype", out)
        finally:
            srv.shutdown()

    def test_edit_of_a_loaded_css_is_refused(self):
        import sys
        p = self.bundle()
        dig = subprocess.run([sys.executable, "-I", os.path.join(HERE, "scripts", "panel.py"), "--digest", p],
                             capture_output=True, text=True).stdout.strip()
        with open(os.path.join(os.path.dirname(p), "css", "style.css"), "a") as f:
            f.write("h1 { color: red }\n")
        code, out = run(p, sha=dig)
        self.assertEqual(code, 2, out)
        self.assertIn("not the approved prototype", out)


def has_playwright():
    if not NODE:
        return False
    r = subprocess.run([NODE, "-e", "require('playwright')"], capture_output=True, text=True, cwd=TMP)
    return r.returncode == 0


@unittest.skipUnless(has_playwright(), "playwright not resolvable (set NODE_PATH and a browser to run it)")
class PrototypeRenderedWithItsData(unittest.TestCase):
    """references/fidelity.md: a page that loads data by a built name is measured as a file. The
    measured prototype must be the approved render, data included: a wrong app never passes."""

    def serve(self, folder):
        import functools
        import http.server
        import threading
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=folder)
        handler.log_message = lambda *a: None
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        return f"http://127.0.0.1:{srv.server_address[1]}/"

    def test_file_prototype_is_measured_with_the_data_it_loads(self):
        import sys
        d = tempfile.mkdtemp(prefix="fidelity-data-")
        proto = os.path.join(d, "approved", "v1")
        os.makedirs(os.path.join(proto, "data"))
        page = os.path.join(proto, "index.html")
        with open(page, "w") as f:
            f.write('<button id="pay" style="color:#000">...</button><script>'
                    "const s = new URLSearchParams(location.search).get('state') || 'default';"
                    "fetch(`data/${s}.json`).then(r => r.json()).then(j => { pay.textContent = j.label;"
                    " pay.style.color = j.color; });</script>\n")
        with open(os.path.join(proto, "data", "default.json"), "w") as f:
            f.write('{"label": "Pay 49.00", "color": "#c00000"}\n')
        dig = subprocess.run([sys.executable, "-I", os.path.join(HERE, "scripts", "panel.py"), "--digest", page],
                             capture_output=True, text=True).stdout.strip()
        app = os.path.join(d, "app")
        os.makedirs(app)
        url = self.serve(app)
        for body, want in (('<button id="pay" style="color:#000">...</button>', 1),          # wrong app
                           ('<button id="pay" style="color:#c00000">Pay 49.00</button>', 0)):  # right app
            with open(os.path.join(app, "index.html"), "w") as f:
                f.write(body + "\n")
            spec = {"url": url, "prototype": page, "prototypeSha256": dig, "viewport": {"width": 400, "height": 200},
                    "elements": [{"name": "pay", "selector": "#pay", "props": ["color"]}]}
            sp = os.path.join(d, "spec.json")
            with open(sp, "w") as f:
                json.dump(spec, f)
            r = subprocess.run([NODE, FIDELITY, "--spec", sp, "--out", os.path.join(d, f"out{want}")],
                               capture_output=True, text=True, cwd=d, timeout=120)
            self.assertEqual(r.returncode, want, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=1)
