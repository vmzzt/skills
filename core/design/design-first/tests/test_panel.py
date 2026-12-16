"""Tests of scripts/panel.py: the verdict is tied to the bytes of the prototype under review
(SKILL.md steps 4 and 5: evaluators get the prototype with its sha256; the approval records it), and
two problems in different states are two problems (references/usability-panel.md prompt asks the state).

Run: python3 -I core/design/design-first/tests/test_panel.py
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PANEL = os.path.join(HERE, "scripts", "panel.py")
FIDELITY = os.path.join(HERE, "scripts", "fidelity.mjs")
TMP = tempfile.mkdtemp(prefix="panel-")


def write(name, text):
    p = os.path.join(TMP, name)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    return p


os.makedirs(os.path.join(TMP, "proto"))
PROTO = write("proto/p.html", "<button>Save</button>\n")  # alone in its folder: the folder is digested
SHA = hashlib.sha256(open(PROTO, "rb").read()).hexdigest()


def ev(name, issues, sha=SHA):
    return write(f"{name}.json", json.dumps({"evaluator": name, "role": "mechanical", "prototype": "p.html",
                                             "prototype_sha256": sha, "issues": issues}))


def iss(state, heuristic, sev=3, law="fitts"):
    return {"screen": "settings", "element": "save", "state": state, "heuristic": heuristic, "law": law,
            "severity": sev, "fails": f"cannot save in {state}", "why": "small target", "alternative": "bigger"}


def panel(*args):
    r = subprocess.run([sys.executable, "-I", PANEL, *args], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def digest_both(test, page):
    """panel.py --digest, checked equal to fidelity.mjs --digest when node is installed."""
    code, out = panel("--digest", page)
    test.assertEqual(code, 0, out)
    if shutil.which("node"):
        r = subprocess.run(["node", FIDELITY, "--digest", page], capture_output=True, text=True)
        test.assertEqual((r.returncode, r.stdout), (0, out), r.stderr)
    return out


class PanelBoundToPrototype(unittest.TestCase):
    def test_clean_panel_on_the_reviewed_file_passes(self):
        code, out = panel("--prototype", PROTO, ev("a1", []), ev("a2", []), ev("a3", []))
        self.assertEqual(code, 0, out)
        self.assertIn(SHA, out)

    def test_verdict_is_refused_after_the_prototype_changed(self):
        edited = write("edited.html", "<p>no button</p>\n")
        code, out = panel("--prototype", edited, ev("b1", []), ev("b2", []), ev("b3", []))
        self.assertEqual(code, 2, out)
        self.assertNotIn("Verdict: OK", out)

    def test_prototype_is_required(self):
        code, out = panel(ev("c1", []), ev("c2", []), ev("c3", []))
        self.assertEqual(code, 2, out)
        self.assertIn("--prototype", out)


class PanelBoundToTheRenderedBundle(unittest.TestCase):
    """The reviewed prototype is the page as rendered: its HTML and the local files it loads."""

    def bundle(self, css):
        d = tempfile.mkdtemp(prefix="panel-bundle-")
        with open(os.path.join(d, "p.html"), "w") as f:
            f.write('<link rel="stylesheet" href="style.css"><button>Save</button>\n')
        with open(os.path.join(d, "style.css"), "w") as f:
            f.write(css)
        return os.path.join(d, "p.html")

    def test_edit_of_a_loaded_css_makes_the_verdict_stale(self):
        p = self.bundle("button { width: 120px }\n")
        code, dig = panel("--digest", p)
        self.assertEqual(code, 0, dig)
        dig = dig.strip()
        self.assertNotEqual(dig, hashlib.sha256(open(p, "rb").read()).hexdigest())
        evs = [ev(f"g{i}", [], sha=dig) for i in range(3)]
        code, out = panel("--prototype", p, *evs)
        self.assertEqual(code, 0, out)
        with open(os.path.join(os.path.dirname(p), "style.css"), "w") as f:
            f.write("button { width: 12px }\n")
        code, out = panel("--prototype", p, *evs)
        self.assertEqual(code, 2, out)

    def test_missing_local_resource_is_refused(self):
        p = self.bundle("x{}\n")
        os.remove(os.path.join(os.path.dirname(p), "style.css"))
        code, out = panel("--digest", p)
        self.assertEqual(code, 2, out)

    def test_a_navigation_link_is_not_a_loaded_resource(self):
        # <a href="/orders"> opens another page when clicked; the render never loads it
        d = tempfile.mkdtemp(prefix="panel-nav-")
        p = os.path.join(d, "p.html")
        with open(p, "w") as f:
            f.write('<nav><a href="/orders">Orders</a><a href="details.html#x">More</a></nav><h1>T</h1>\n')
        code, dig = panel("--digest", p)
        self.assertEqual((code, dig.strip()), (0, hashlib.sha256(open(p, "rb").read()).hexdigest()), dig)

    def test_data_a_script_reads_is_part_of_the_digest(self):
        # a static script fills the button label from labels.json: an edit of the JSON changes the render
        d = tempfile.mkdtemp(prefix="panel-js-")
        p = os.path.join(d, "p.html")
        with open(p, "w") as f:
            f.write('<button id="b"></button><script src="app.js"></script>\n')
        with open(os.path.join(d, "app.js"), "w") as f:
            f.write("fetch('data/labels.json').then(r => r.json()).then(j => { b.textContent = j.save })\n")
        os.makedirs(os.path.join(d, "data"))
        with open(os.path.join(d, "data", "labels.json"), "w") as f:
            f.write('{"save": "Save"}\n')
        code, before = panel("--digest", p)
        self.assertEqual(code, 0, before)
        with open(os.path.join(d, "data", "labels.json"), "w") as f:
            f.write('{"save": "Delete"}\n')
        code, after = panel("--digest", p)
        self.assertEqual(code, 0, after)
        self.assertNotEqual(before, after)

    def proto(self, js, data=None):
        d = tempfile.mkdtemp(prefix="panel-run-")
        p = os.path.join(d, "p.html")
        with open(p, "w") as f:
            f.write('<button id="b"></button><script src="app.js"></script>\n')
        with open(os.path.join(d, "app.js"), "w") as f:
            f.write(js)
        if data is not None:
            os.makedirs(os.path.join(d, "data"), exist_ok=True)
            with open(os.path.join(d, "data", "empty.json"), "w") as f:
                f.write(data)
        return p

    def test_data_a_script_loads_by_a_built_name_is_part_of_the_digest(self):
        # SKILL step 4: the verdict is tied to the bytes the render uses. A script may build the name
        # in any spelling; every data file in the folder of the prototype is in the digest, so an edit
        # of that data makes the verdict stale, whatever the spelling
        for js in ("const s = 'empty'; fetch(`data/${s}.json`)\n",
                   "const s = 'empty'; fetch('data/' + s + '.json')\n",
                   "const s = 'empty'; fetch('data/'.concat(s, '.json'))\n",
                   "const s = 'empty'; fetch(['data', s + 'X'].join('/').replace('X', '.json'))\n",
                   "const f = 'data'; const s = 'empty'; fetch(`${f}/${s}.json`)\n"):
            p = self.proto(js, '{"save": "Save"}\n')
            code, before = panel("--digest", p)
            self.assertEqual(code, 0, (js, before))
            with open(os.path.join(os.path.dirname(p), "data", "empty.json"), "w") as f:
                f.write('{"save": "Delete everything"}\n')
            code, after = panel("--digest", p)
            self.assertEqual(code, 0, (js, after))
            self.assertNotEqual(before, after, js)
            if __import__("shutil").which("node"):
                r = subprocess.run(["node", os.path.join(HERE, "scripts", "fidelity.mjs"), "--digest", p],
                                   capture_output=True, text=True)
                self.assertEqual((r.returncode, r.stdout), (0, after), (js, r.stderr))

    def test_a_prototype_that_only_formats_text_is_digested(self):
        # a date, a page counter or a price built with / or .00 loads no file: never refused
        for js in ("const d = 1, m = 2, a = 2026; b.textContent = `${d}/${m}/${a}`\n",
                   "const p = 1, total = 3; b.textContent = `Página ${p}/${total}`\n",
                   "const d = 1, m = 2; b.textContent = d + '/' + m\n",
                   "const reais = 10; b.textContent = reais + '.00'\n"):
            code, out = panel("--digest", self.proto(js))
            self.assertEqual(code, 0, (js, out))
            self.assertRegex(out.strip(), r"^[0-9a-f]{64}$")

    def test_two_directions_in_their_own_folders_have_their_own_digest(self):
        # references/prototype.md: one folder per prototype (directions/a/, directions/b/); an edit of b
        # never makes a stale, and an evaluation of b is never taken for a
        d = tempfile.mkdtemp(prefix="panel-dirs-")
        for n in ("a", "b"):
            os.makedirs(os.path.join(d, "directions", n))
            with open(os.path.join(d, "directions", n, "index.html"), "w") as f:
                f.write(f'<link rel="stylesheet" href="s.css"><h1>{n}</h1>\n')
            with open(os.path.join(d, "directions", n, "s.css"), "w") as f:
                f.write("h1{}\n")
        a1 = panel("--digest", os.path.join(d, "directions", "a", "index.html"))
        b1 = panel("--digest", os.path.join(d, "directions", "b", "index.html"))
        self.assertEqual((a1[0], b1[0]), (0, 0), a1[1] + b1[1])
        self.assertNotEqual(a1[1], b1[1])
        with open(os.path.join(d, "directions", "b", "index.html"), "a") as f:
            f.write("<p>new</p>\n")
        self.assertEqual(panel("--digest", os.path.join(d, "directions", "a", "index.html")), a1)

    def test_a_partial_page_loaded_by_a_built_name_is_part_of_the_digest(self):
        # prototype.md "Frozen when approved": every file of the folder, pages included. A script that
        # loads parts/<state>.html into the page changes the render when that part changes
        d = tempfile.mkdtemp(prefix="panel-part-")
        os.makedirs(os.path.join(d, "parts"))
        p = os.path.join(d, "index.html")
        with open(p, "w") as f:
            f.write('<div id="b"></div><script src="app.js"></script>\n')
        with open(os.path.join(d, "app.js"), "w") as f:
            f.write("const s='empty'; fetch('parts/'+s+'.html').then(r=>r.text()).then(t=>b.innerHTML=t)\n")
        with open(os.path.join(d, "parts", "empty.html"), "w") as f:
            f.write("<button>Save</button>\n")
        before = digest_both(self, p)
        with open(os.path.join(d, "parts", "empty.html"), "w") as f:
            f.write("<button>Delete everything</button>\n")
        self.assertNotEqual(before, digest_both(self, p))

    def test_old_layout_is_refused_with_the_way_out(self):
        # prototype.md: one folder per prototype. A page next to panel/ (or approval.md, panel.md,
        # before-*.png), or directly in directions/ or approved/, is the old layout: the panel input
        # would enter the digest and every new round would change it again
        for layout in ("design/checkout/a.html", "design/checkout/directions/a.html",
                       "design/checkout/approved/checkout-v1.html"):
            d = tempfile.mkdtemp(prefix="panel-old-")
            p = os.path.join(d, layout)
            os.makedirs(os.path.dirname(p))
            with open(p, "w") as f:
                f.write("<button>Pay</button>\n")
            if layout.count("/") == 2:
                os.makedirs(os.path.join(os.path.dirname(p), "panel"))
            for args in (("--digest", p), ("--prototype", p, ev("o1", []), ev("o2", []), ev("o3", []))):
                code, out = panel(*args)
                self.assertEqual(code, 2, (layout, out))
                self.assertIn("move the page to directions/", out)

    def test_hidden_files_are_not_part_of_the_digest(self):
        # a .DS_Store the file manager writes never changes the approved prototype
        d = tempfile.mkdtemp(prefix="panel-hidden-")
        p = os.path.join(d, "index.html")
        with open(p, "w") as f:
            f.write('<link rel="stylesheet" href="s.css"><h1>x</h1>\n')
        with open(os.path.join(d, "s.css"), "w") as f:
            f.write("h1{}\n")
        before = digest_both(self, p)
        with open(os.path.join(d, ".DS_Store"), "wb") as f:
            f.write(b"Bud1")
        self.assertEqual(before, digest_both(self, p))

    def test_a_symlink_in_the_folder_is_refused_by_both_scripts(self):
        # panel.py and fidelity.mjs must read the same bytes: a link is refused by both, never skipped
        # by one and followed by the other
        for kind in ("dir", "file"):
            d = tempfile.mkdtemp(prefix="panel-link-")
            os.makedirs(os.path.join(d, "shared"))
            with open(os.path.join(d, "shared", "f.txt"), "w") as f:
                f.write("x\n")
            os.makedirs(os.path.join(d, "a"))
            p = os.path.join(d, "a", "index.html")
            with open(p, "w") as f:
                f.write("<h1>a</h1>\n")
            os.symlink("../shared" if kind == "dir" else "../shared/f.txt", os.path.join(d, "a", "vendor"))
            code, out = panel("--digest", p)
            self.assertEqual(code, 2, (kind, out))
            self.assertIn("symlink", out)
            if shutil.which("node"):
                r = subprocess.run(["node", FIDELITY, "--digest", p], capture_output=True, text=True)
                self.assertEqual(r.returncode, 2, (kind, r.stdout + r.stderr))
                self.assertIn("symlink", r.stderr)

    def test_a_template_literal_that_names_no_file_is_fine(self):
        d = tempfile.mkdtemp(prefix="panel-tpl-")
        p = os.path.join(d, "p.html")
        with open(p, "w") as f:
            f.write('<h1 id="t"></h1><script>const n = 2; t.textContent = `Hello ${n} items`</script>\n')
        code, dig = panel("--digest", p)
        self.assertEqual(code, 0, dig)

    def test_self_contained_file_digest_is_its_sha256(self):
        code, dig = panel("--digest", PROTO)
        self.assertEqual((code, dig.strip()), (0, SHA))


class PanelGroupsByState(unittest.TestCase):
    def test_same_law_in_two_states_is_two_problems(self):
        code, out = panel("--prototype", PROTO, ev("d1", [iss("empty", "error-prevention")]),
                          ev("d2", [iss("loading", "user-control")]), ev("d3", []))
        self.assertEqual(code, 1, out)
        self.assertIn("divergent 2", out)
        self.assertNotIn("agreed 1", out)

    def test_issue_without_state_is_refused(self):
        bad = iss("x", "fitts")
        del bad["state"]
        code, out = panel("--prototype", PROTO, ev("f1", [bad]), ev("f2", []), ev("f3", []))
        self.assertEqual(code, 2, out)
        self.assertIn("state", out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
