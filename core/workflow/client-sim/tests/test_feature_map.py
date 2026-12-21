#!/usr/bin/env python3
"""client-sim feature map (references/feature-map.md): the map is the standing checklist of what a user
can do. Rules under test, from the reference and not from the script: every map file has the four
sections and a Proof line; the index lists every file; the journeys of the packet cover every touched
entry and name only entries that exist; the packet lists the touched entries in user words; each
touched entry has a screenshot or a video as proof. A usage error exits 2, never a traceback.
check_packet.py accepts `features.txt` and still refuses unknown files.

Run: python3 -I core/workflow/client-sim/tests/test_feature_map.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
CHECK = os.path.join(SCRIPTS, "check_feature_map.py")
SECTIONS = ["Sub-features", "How to reach it", "How to drive it", "Gotchas"]


def run(script, *args):
    r = subprocess.run([sys.executable, "-I", script, *args], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def feature(path, sections=SECTIONS, proof=True):
    body = "# Export report\n\n"
    for s in sections:
        body += f"## {s}\n\n- something\n"
        if s == "How to drive it" and proof:
            body += "Proof: the file downloads and opens\n"
        body += "\n"
    with open(path, "w") as f:
        f.write(body)


class FeatureMap(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        r = self.t.name
        self.map = os.path.join(r, "map")
        self.pkt = os.path.join(r, "packet")
        self.ev = os.path.join(r, "evidence")
        for d in (self.map, os.path.join(self.pkt, "journeys"), os.path.join(self.ev, "export")):
            os.makedirs(d)
        feature(os.path.join(self.map, "export.md"))
        feature(os.path.join(self.map, "login.md"))
        with open(os.path.join(self.map, "README.md"), "w") as f:
            f.write("# Features\n\n- [export](export.md)\n- [login](login.md)\n")
        self.journey("j1", ["export"])
        with open(os.path.join(self.pkt, "features.txt"), "w") as f:
            f.write("export: the user downloads a report\n")
        with open(os.path.join(self.ev, "export", "01.png"), "wb") as f:
            f.write(b"png")

    def tearDown(self):
        self.t.cleanup()

    def journey(self, name, features):
        with open(os.path.join(self.pkt, "journeys", name + ".json"), "w") as f:
            json.dump({"name": name, "features": features, "steps": [{"do": "run", "cmd": ["true"]}]}, f)

    def check(self, *extra):
        return run(CHECK, "--map", self.map, "--packet", self.pkt, "--evidence", self.ev, *extra)

    def test_clean_map_and_coverage_pass(self):
        code, out = self.check("--touched", "export")
        self.assertEqual(code, 0, out)

    def test_map_file_without_a_section_fails(self):
        feature(os.path.join(self.map, "login.md"), sections=SECTIONS[:3])
        code, out = self.check("--touched", "export")
        self.assertEqual(code, 1, out)
        self.assertIn("login.md", out)
        self.assertIn("Gotchas", out)

    def test_map_file_without_proof_line_fails(self):
        feature(os.path.join(self.map, "login.md"), proof=False)
        code, out = self.check("--touched", "export")
        self.assertEqual(code, 1, out)
        self.assertIn("Proof:", out)

    def test_file_missing_from_the_index_fails(self):
        feature(os.path.join(self.map, "search.md"))
        code, out = self.check("--touched", "export")
        self.assertEqual(code, 1, out)
        self.assertIn("search", out)

    def test_touched_entry_without_a_journey_fails(self):
        code, out = self.check("--touched", "export,login")
        self.assertEqual(code, 1, out)
        self.assertIn("login: no journey", out)

    def test_journey_naming_an_unknown_entry_fails(self):
        self.journey("j2", ["ghost"])
        code, out = self.check("--touched", "export")
        self.assertEqual(code, 1, out)
        self.assertIn("ghost", out)

    def test_touched_entry_missing_from_features_txt_fails(self):
        self.journey("j2", ["login"])
        os.makedirs(os.path.join(self.ev, "login"))
        with open(os.path.join(self.ev, "login", "a.webm"), "wb") as f:
            f.write(b"v")
        code, out = self.check("--touched", "export,login")
        self.assertEqual(code, 1, out)
        self.assertIn("features.txt", out)

    def test_entry_without_screenshot_or_video_fails(self):
        os.remove(os.path.join(self.ev, "export", "01.png"))
        with open(os.path.join(self.ev, "export", "notes.txt"), "w") as f:
            f.write("it worked")
        code, out = self.check("--touched", "export")
        self.assertEqual(code, 1, out)
        self.assertIn("screenshot or video", out)

    def test_all_means_every_entry_of_the_map(self):
        code, out = self.check("--all")
        self.assertEqual(code, 1, out)
        self.assertIn("login: no journey", out)

    def test_usage_errors_exit_2(self):
        for args in (("--map", "/nonexistent", "--packet", self.pkt, "--evidence", self.ev, "--all"),
                     ("--map", self.map, "--packet", self.pkt, "--evidence", self.ev),
                     ("--map", self.map, "--packet", self.pkt, "--evidence", self.ev,
                      "--touched", "export", "--all")):
            code, out = run(CHECK, *args)
            self.assertEqual(code, 2, (args, out))
            self.assertNotIn("Traceback", out)


class PacketAllowsFeatures(unittest.TestCase):
    def test_features_txt_is_allowed_other_files_are_not(self):
        with tempfile.TemporaryDirectory() as r:
            os.makedirs(os.path.join(r, "journeys"))
            with open(os.path.join(r, "journeys", "j.json"), "w") as f:
                json.dump({"name": "j", "steps": [{"do": "run", "cmd": ["true"]}]}, f)
            with open(os.path.join(r, "build.txt"), "w") as f:
                f.write("target: lab-vm-1\nbuild_id: 2.0.0+abcdef1.0123456789ab\nversion: 2.0.0\nprobe_cmd: echo app 2.0.0+abcdef1.0123456789ab\n")
            rc = os.path.join(r, "receipt.json")
            with open(rc, "w") as f:
                json.dump({"build_id": "2.0.0+abcdef1.0123456789ab", "version": "2.0.0"}, f)
            with open(os.path.join(r, "features.txt"), "w") as f:
                f.write("export: the user downloads a report\n")
            code, out = run(os.path.join(SCRIPTS, "check_packet.py"), r, "--receipt", rc)
            self.assertNotIn("features.txt", out, out)
            with open(os.path.join(r, "map.txt"), "w") as f:
                f.write("x\n")
            code, out = run(os.path.join(SCRIPTS, "check_packet.py"), r, "--receipt", rc)
            self.assertIn("map.txt", out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
