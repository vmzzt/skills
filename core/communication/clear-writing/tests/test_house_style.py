"""Tests of templates/vale/: the house style the skill tells the agent to run exists, is switched on and
sees the marks the skill says it sees. Expected values come from SKILL.md Step 3 and references/ai-tells.md
and references/rules.md (the marks and their before and after pairs), never from the output of Vale.

The Style tests need the vale binary (skipped without it, as in a CI that does not install it); the Files
tests need nothing.

Run: python3 -I core/communication/clear-writing/tests/test_house_style.py
"""
import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(HERE, "templates", "vale", "vale.ini")
STYLE = os.path.join(HERE, "templates", "vale", "House")
WORK = os.path.join(os.path.dirname(HERE), "work-communication")
VALE = shutil.which("vale")
BY_PROJECT = {"term-drift"}   # written from the terms file of the profile (references/tools.md)


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return f.read()


class Files(unittest.TestCase):
    def test_every_rule_the_text_names_is_in_the_style(self):
        named = set()
        for line in read(HERE, "SKILL.md").splitlines() + read(HERE, "references", "ai-tells.md").splitlines():
            cells = line.split("|")
            if line.startswith("|") and len(cells) >= 4:
                # the rule column: the last one in SKILL.md Step 3, the second one in ai-tells.md
                named |= set(re.findall(r"`([a-z]+(?:-[a-z]+)+)`", cells[-2] if len(cells) == 5 and "limit" not in line else cells[2]))
        named |= set(re.findall(r"(?m)^## .*\(`([a-z-]+)`\)$", read(HERE, "references", "rules.md")))
        self.assertGreater(len(named), 8, named)
        have = {os.path.basename(p)[:-4] for p in glob.glob(os.path.join(STYLE, "*.yml"))}
        self.assertEqual(named - have - BY_PROJECT, set())

    def test_the_documented_config_turns_the_house_style_on(self):
        for text in (read(CONFIG), read(HERE, "references", "tools.md"), read(WORK, "references", "tools.md")):
            self.assertRegex(text, r"(?m)^BasedOnStyles = House$")

    def test_step_7_says_what_the_shared_config_does_not_check(self):
        step = read(HERE, "SKILL.md").split("## Step 7.")[1].split("\n2. ")[0]
        self.assertIn("vale.ini", step)
        for name in BY_PROJECT | {"max_sentence_words"}:
            self.assertIn(name, step)

    def test_no_reference_names_an_option_of_the_removed_checker(self):
        for folder in (HERE, WORK):
            for p in glob.glob(os.path.join(folder, "**", "*.md"), recursive=True):
                self.assertNotRegex(read(p), r"--(extract|max-age|lang)\b", p)


@unittest.skipUnless(VALE, "vale not installed")
class Style(unittest.TestCase):
    def vale(self, text, config=CONFIG):
        d = tempfile.mkdtemp(prefix="house-")
        self.addCleanup(shutil.rmtree, d)
        p = os.path.join(d, "draft.md")
        with open(p, "w", encoding="utf-8") as f:
            f.write(text + "\n")
        r = subprocess.run([VALE, "--config", config, "--output", "JSON", p], capture_output=True, text=True)
        self.assertIn(r.returncode, (0, 1), r.stdout + r.stderr)
        found = [x for v in json.loads(r.stdout or "{}").values() for x in v]
        return r.returncode, {x["Check"].removeprefix("House.") for x in found}, {x["Match"].lower() for x in found}

    def test_each_mark_is_seen_and_an_error_exits_1(self):
        long = "The job reads " + "one more row of the table and " * 4 + "stops at the end."
        for rule, texts in {
            "dash": ["The fix is live \u2014 check it.", "Três PRs abertos - dois esperam revisão."],
            "ai-mark": ["Co-Authored-By: someone", "Generated with [a tool](https://example.com)", "Generated with Some Tool"],
            "bare-ref": ["Merged PR #85.", "Falta o merge do #85.", "See PR 31."],
            "long-sentence": [long],
            "ai-tell": ["The new cache is robust.", "Em resumo, a correção está no ar.", "Ótima pergunta! O cache guarda 500 itens.",
                        "This PR not only fixes the crash but also cuts the load."],
            "ai-tell-layout": ["The \u201cfix\u201d is live.", "Deploy feito \U0001F680"],
        }.items():
            for text in texts:
                code, rules, _ = self.vale(text)
                self.assertIn(rule, rules, text)
                self.assertEqual(code, 1, text)

    def test_a_pattern_that_guesses_is_a_warning(self):
        for rule, texts in {
            "passive": ["The token was rotated.", "O bug foi corrigido."],
            "hedge": ["I think the cache is the cause.", "Talvez seja o cache."],
            "vague-word": ["Several users saw it.", "Vários usuários viram."],
            "no-measure": ["The list is much faster now.", "A tela ficou mais leve."],
            "many-ideas": ["I ran the migration and staging failed because the seed was old so I reran it but it failed."],
            "result-late": ["As you know, we looked at the errors.", "Conforme conversado, olhei a exportação."],
        }.items():
            for text in texts:
                code, rules, _ = self.vale(text)
                self.assertIn(rule, rules, text)
                self.assertEqual(code, 0, text)

    def test_correct_text_in_both_languages_passes(self):
        for text in ("Em revisão: a nota duplicada parou de sair. O worker repetia o envio quando o gateway passava de 10 s.\n\n"
                     "- Correção: https://git.example.com/acme/pay/pull/212\n- Falta a revisão da `invoice-sender`, quinta às 14:00.",
                     "The order list loads in 0.8 s, was 3.1 s (staging, 500 orders). Tested on staging, build 812.",
                     "The report generated by Postgres has 3 rows.",
                     "A busca ficou mais rápida: 120 ms, antes 900 ms.",
                     "Keep `a \u2014 b` and `#85` in code."):
            self.assertEqual(self.vale(text)[:2], (0, set()), text)

    def test_the_marks_of_case_c5(self):
        code, rules, words = self.vale("Ótima pergunta! Segue abaixo o resumo. Em resumo, a busca nova é robusta, muito mais rápida e "
                                       "100% testada \U0001F680.")
        self.assertEqual(code, 1)
        self.assertLessEqual({"ótima pergunta", "segue abaixo", "em resumo", "robusta", "100% testada", "mais rápida"}, words)
        self.assertIn("ai-tell-layout", rules)

    def test_the_project_setup_of_tools_md_works_as_written(self):
        tools = read(HERE, "references", "tools.md")
        ini = re.search(r"```ini\n(.*?)```", tools, re.S).group(1)
        terms = re.search(r"```yaml\n(.*?)```", tools, re.S).group(1)
        d = tempfile.mkdtemp(prefix="house-project-")
        self.addCleanup(shutil.rmtree, d)
        shutil.copytree(STYLE, os.path.join(d, "styles", "House"))
        for name, text in ((".vale.ini", ini), ("styles/House/term-drift.yml", terms)):
            with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                f.write(text)
        code, rules, _ = self.vale("The ticket is open.", os.path.join(d, ".vale.ini"))
        self.assertEqual((code, rules), (1, {"term-drift"}))


if __name__ == "__main__":
    unittest.main()
