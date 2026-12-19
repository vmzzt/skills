"""Tests of scripts/transcribe.py helpers and its usage errors, without a model.

Expected values come from the rules of the skill (audio-transcription Steps 2 and 3: a filler phrase is
dropped only when no_speech or energy says nobody spoke; language chosen only from the expected list;
timestamps on every segment; local files only), never from the script's output.

Run: python3 -I core/communication/audio-transcription/tests/test_transcribe.py
"""
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(HERE, "scripts", "transcribe.py")
spec = importlib.util.spec_from_file_location("transcribe", SCRIPT)
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)
FILLERS = t.load_fillers(t.FILLERS)


def run(*args):
    r = subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


class Filter(unittest.TestCase):
    def test_filler_over_silence_is_dropped(self):
        self.assertIsNotNone(t.drop_reason(" Obrigado por assistir!", FILLERS, no_speech_prob=0.82))
        self.assertIsNotNone(t.drop_reason("Thanks for watching.", FILLERS, energy_dbfs=-60.0))

    def test_filler_over_real_speech_is_kept(self):
        # someone really said "obrigado" at the end of a meeting: speech probability high, energy normal
        self.assertIsNone(t.drop_reason("Obrigado.", FILLERS, no_speech_prob=0.05, energy_dbfs=-22.0))

    def test_silence_without_a_filler_is_kept(self):
        self.assertIsNone(t.drop_reason("O prazo é sexta.", FILLERS, no_speech_prob=0.9, energy_dbfs=-70.0))

    def test_accents_and_punctuation_do_not_hide_a_filler(self):
        self.assertIn(t.normalize("Inscreva-se no canal!!!"), FILLERS)
        self.assertEqual(t.normalize("Música"), "musica")
        self.assertIn("musica", FILLERS)

    def test_energy_of_silence_and_of_a_tone(self):
        self.assertEqual(t.dbfs([0.0] * 100), float("-inf"))
        self.assertAlmostEqual(t.dbfs([0.5, -0.5] * 50), 20 * __import__("math").log10(0.5), places=6)


class Language(unittest.TestCase):
    def test_single_language_is_forced(self):
        self.assertEqual(t.pick_language([("es", 0.9)], ["pt"])[0], "pt")

    def test_choice_only_from_expected(self):
        lang, p, warn = t.pick_language([("gl", 0.55), ("pt", 0.30), ("en", 0.10)], ["pt", "en"])
        self.assertEqual(lang, "pt")
        self.assertIn("outside the expected", warn)

    def test_no_warning_when_top_is_expected(self):
        lang, _, warn = t.pick_language([("en", 0.7), ("pt", 0.2)], ["pt", "en"])
        self.assertEqual(lang, "en")
        self.assertIsNone(warn)


class Output(unittest.TestCase):
    def test_timestamps_and_dropped_segments(self):
        segs = [{"start": 0.0, "end": 2.5, "text": " Bom dia."},
                {"start": 3661.25, "end": 3662.0, "text": " Obrigado por assistir.", "dropped": "filler"}]
        plain, stamped = t.render(segs)
        self.assertEqual(plain, "Bom dia.\n")
        self.assertEqual(stamped, "[00:00:00.000 --> 00:00:02.500] Bom dia.\n")
        self.assertEqual(t.stamp(3661.25), "01:01:01.250")

    def test_loop_is_marked_suspect_not_dropped(self):
        segs = [{"start": i, "end": i + 1, "text": "ok então"} for i in range(3)]
        out = t.mark_suspects(segs)
        self.assertTrue(all("suspect" in s for s in out))
        self.assertTrue(all(not s.get("dropped") for s in out))


class Usage(unittest.TestCase):
    def test_url_is_refused(self):
        code, out = run("--outdir", "/tmp", "--model", "m", "--languages", "pt", "https://example.com/a.mp3")
        self.assertEqual(code, 2, out)
        self.assertIn("never leaves the machine", out)

    def test_missing_file_and_bad_language(self):
        self.assertEqual(run("--outdir", "/tmp", "--model", "m", "--languages", "pt", "/nonexistent.ogg")[0], 2)
        with tempfile.NamedTemporaryFile(suffix=".ogg") as f:
            self.assertEqual(run("--outdir", "/tmp", "--model", "m", "--languages", "portuguese", f.name)[0], 2)
            self.assertEqual(run("--outdir", "/tmp", "--model", "m", "--languages", "pt", "--languages", "en", f.name)[0], 2)


class Inputs(unittest.TestCase):
    def test_same_name_in_two_folders_is_refused(self):
        with tempfile.TemporaryDirectory() as t:
            for d in ("a", "b"):
                os.makedirs(os.path.join(t, d))
                open(os.path.join(t, d, "call.ogg"), "wb").close()
            code, out = run("--outdir", t, "--model", "m", "--languages", "pt",
                            os.path.join(t, "a", "call.ogg"), os.path.join(t, "b", "call.ogg"))
        self.assertEqual(code, 2, out)
        self.assertIn("same outputs (call)", out)

    def test_model_is_required_for_faster_whisper(self):
        with tempfile.NamedTemporaryFile(suffix=".ogg") as f:
            code, out = run("--outdir", "/tmp", "--languages", "pt", f.name)
        self.assertEqual(code, 2, out)
        self.assertIn("--model is required", out)

    def test_no_model_name_in_the_skill_text(self):
        # CONTRACT: the core names no model; the reviewed default lives in references/tools.md only
        # Partial 11: CONTRACT allows model names only in install/roles.*.yaml and install/speech.yaml,
        # so references/tools.md and the profile text do not name the default either
        for rel in ("SKILL.md", os.path.join("scripts", "transcribe.py"), os.path.join("references", "tools.md")):
            with open(os.path.join(HERE, rel), encoding="utf-8") as f:
                text = f.read()
            self.assertNotIn("large-" + "v3", text, rel)
            self.assertNotIn("Whisper model", text, rel)

    def test_default_model_lives_in_the_speech_table(self):
        root = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
        with open(os.path.join(root, "install", "speech.yaml"), encoding="utf-8") as f:
            keys = {l.split(":")[0] for l in f if l.strip() and not l.startswith("#")}
        self.assertEqual(keys, {"default", "draft"})
        with open(os.path.join(HERE, "SKILL.md"), encoding="utf-8") as f:
            self.assertIn("_speech.yaml", f.read())


if __name__ == "__main__":
    unittest.main(verbosity=1)
