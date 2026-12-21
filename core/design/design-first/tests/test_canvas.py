"""Tests of scripts/canvas.py: the annotated canvas is the design source a coding agent reads.

Expected values come from the rules of references/canvas.md (every screen x mandatory state has an
artboard or "n/a: <reason>", every artboard a page, a title and a note beside it, every note kind its
required fields, every visible string from the copy deck, every token from the sheet, contrast pairs
measured, open questions block approval), never from the script's output. Each test breaks one rule
of the worked example (templates/canvas/), which passes as shipped.

Run: python3 -I core/design/design-first/tests/test_canvas.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(HERE, "scripts", "canvas.py")
PANEL = os.path.join(HERE, "scripts", "panel.py")
EXAMPLE = os.path.join(HERE, "templates", "canvas")


def run(*args):
    r = subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.dir = os.path.join(self.tmp, "canvas")
        shutil.copytree(EXAMPLE, self.dir)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def edit(self, name, fn):
        p = os.path.join(self.dir, name)
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
        fn(data)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def replace(self, name, old, new):
        p = os.path.join(self.dir, name)
        with open(p, encoding="utf-8") as f:
            text = f.read()
        self.assertIn(old, text)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text.replace(old, new, 1))

    def check(self, *extra):
        return run("check", self.dir, *extra)

    def fails_with(self, *needles, extra=()):
        code, out = self.check(*extra)
        self.assertEqual(code, 1, out)
        for n in needles:
            self.assertIn(n, out)
        return out


class Example(Base):
    def test_worked_example_passes_and_prints_the_matrix(self):
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn("| orders | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok |", out)
        self.assertIn("| order-detail | ok | n/a | ok | n/a | ok | n/a | ok | ok | n/a | n/a |", out)
        self.assertIn("canvas: ok, sha256 ", out)

    def test_digest_equals_panel_digest_of_canvas_json(self):
        code, out = run("digest", self.dir)
        self.assertEqual(code, 0, out)
        p = subprocess.run([sys.executable, "-I", PANEL, "--digest", os.path.join(self.dir, "canvas.json")],
                           capture_output=True, text=True)
        self.assertEqual(out.strip(), p.stdout.strip())
        self.replace("orders-empty.html", "No orders yet", "No orders yet.")
        code2, out2 = run("digest", self.dir)
        self.assertNotEqual(out.strip(), out2.strip(), "an edit of one artboard changes the digest")

    def test_matrix_file_written(self):
        m = os.path.join(self.tmp, "matrix.md")
        code, out = self.check("--matrix", m)
        self.assertEqual(code, 0, out)
        with open(m, encoding="utf-8") as f:
            self.assertIn("### Screens x states", f.read())

    def test_render_writes_a_viewer_with_every_page(self):
        code, out = run("render", self.dir)
        self.assertEqual(code, 0, out)
        with open(os.path.join(self.dir, "index.html"), encoding="utf-8") as f:
            page = f.read()
        for name in ("Screens for development", "Flow", "Token sheet", "Components", "Handoff", "orders-empty.html"):
            self.assertIn(name, page)
        self.assertNotIn("http://", page.replace("http://www.w3.org", ""))

    def test_tokens_css_is_generated_from_the_sheet(self):
        with open(os.path.join(EXAMPLE, "tokens.css"), encoding="utf-8") as f:
            shipped = f.read()
        self.edit("spec.json", lambda d: d["tokens"]["space"]["--space-4"].update(value="18px"))
        self.fails_with("tokens.css: --space-4: 16px in theme light differs from the sheet (18px)")
        code, out = run("tokens", self.dir)
        self.assertEqual(code, 0, out)
        with open(os.path.join(self.dir, "tokens.css"), encoding="utf-8") as f:
            regen = f.read()
        self.assertEqual(regen, shipped.replace("--space-4: 16px;", "--space-4: 18px;"))
        self.assertEqual(self.check()[0], 0)

    def test_usage_errors_exit_2(self):
        self.assertEqual(run("check", os.path.join(self.tmp, "nope"))[0], 2)
        os.remove(os.path.join(self.dir, "spec.json"))
        self.assertEqual(self.check()[0], 2)


class Board(Base):
    def test_artboard_without_page(self):
        self.edit("canvas.json", lambda d: d["artboards"][1].pop("page"))
        self.fails_with("no page")

    def test_first_page_default_reads_a_platform_export(self):
        def drop(d):
            for a in d["artboards"] + d["annotations"]:
                if a.get("page") == "screens":
                    a.pop("page")
        self.edit("canvas.json", drop)
        self.fails_with("no page")
        code, out = self.check("--first-page-default")
        self.assertEqual(code, 0, out)

    def test_artboard_without_title(self):
        self.edit("canvas.json", lambda d: d["artboards"][1].update(title=""))
        self.fails_with("no title")

    def test_page_of_unknown_kind_and_missing_required_page(self):
        self.edit("canvas.json", lambda d: d["pages"][-1].update(kind="extras"))
        self.fails_with("kind 'extras'", "no page of kind 'handoff'")

    def test_artboard_without_a_note_beside_it(self):
        self.edit("canvas.json", lambda d: d.update(annotations=[n for n in d["annotations"]
                                                                  if n.get("for") != "tokens.html"]))
        self.fails_with("artboard tokens.html (tokens): no note beside it")

    def test_note_beside_by_position_when_no_for(self):
        def move(d):
            n = next(n for n in d["annotations"] if n.get("for") == "tokens.html")
            n.pop("for")
            n.update(x=1280 + 40, y=0)
        self.edit("canvas.json", move)
        self.assertEqual(self.check()[0], 0)

        def far(d):
            n = next(n for n in d["annotations"] if n.get("id") == "tokens-note")
            n.update(x=9000, y=9000)
        self.edit("canvas.json", far)
        self.fails_with("not beside any artboard")


class States(Base):
    def test_state_without_artboard_is_missing_in_the_matrix(self):
        self.edit("canvas.json", lambda d: d.update(
            artboards=[a for a in d["artboards"] if a["file"] != "orders-empty.html"],
            annotations=[n for n in d["annotations"] if n.get("for") != "orders-empty.html"]))
        out = self.fails_with("state 'empty' has no artboard 'orders / empty'")
        self.assertIn("| orders | ok | MISSING |", out)

    def test_mandatory_state_absent_from_the_table(self):
        self.edit("spec.json", lambda d: d["screens"][1]["states"].pop("offline"))
        self.fails_with("screen order-detail: state 'offline' is not in the state table")

    def test_na_needs_a_reason(self):
        self.edit("spec.json", lambda d: d["screens"][1]["states"].update(offline="n/a"))
        self.fails_with("state 'offline': n/a needs a reason")
        self.edit("spec.json", lambda d: d["screens"][1]["states"].update(offline="n/a:  "))
        self.fails_with("state 'offline': n/a needs a reason")

    def test_default_needs_every_viewport(self):
        self.edit("canvas.json", lambda d: d.update(
            artboards=[a for a in d["artboards"] if a["file"] != "orders-default-390.html"],
            annotations=[n for n in d["annotations"] if n.get("for") != "orders-default-390.html"]))
        self.fails_with("default state has no artboard at viewport 390")

    def test_existing_screen_needs_before_artboard_with_real_screenshot(self):
        self.replace("orders-before.html", "assets/before-default-1280.png", "assets/old-drawing.png")
        self.fails_with("the before artboard must show the real")


class Notes(Base):
    def note(self, d, file, kind):
        return next(n for n in d["annotations"] if n.get("for") == file and n["kind"] == kind)

    def test_required_fields_of_each_kind(self):
        self.edit("canvas.json", lambda d: self.note(d, "orders-error.html", "state").update(
            text="[state]\nTrigger: GET /api/orders fails\nCopy: orders.error.title"))
        self.fails_with("(state, orders / error)", "field 'recovery' missing or empty")

    def test_placeholder_value_is_empty(self):
        def tbd(d):
            n = self.note(d, "orders-default.html", "implementation")
            n["text"] = re.sub(r"(?m)^Validation: .*$", "Validation: TBD", n["text"])
        self.edit("canvas.json", tbd)
        self.fails_with("field 'validation' missing or empty")

    def test_implementation_names_must_exist(self):
        def bad(d):
            n = self.note(d, "orders-default.html", "implementation")
            n["text"] = (n["text"].replace("Component: OrderRow", "Component: OrderTable")
                         .replace("--surface-1, --surface-2", "--surface-1, --surface-9")
                         .replace("Data: orders.count", "Data: orders.page_size"))
        self.edit("canvas.json", bad)
        self.fails_with("component 'OrderTable' is not in spec.json components",
                        "token --surface-9 is not in the token sheet",
                        "data field 'orders.page_size' is not in spec.json data")

    def test_state_copy_keys_must_exist(self):
        def bad(d):
            n = self.note(d, "orders-empty.html", "state")
            n["text"] = n["text"].replace("orders.empty.cta", "orders.empty.button")
        self.edit("canvas.json", bad)
        self.fails_with("copy key 'orders.empty.button' is not in the copy deck")

    def test_measured_values_in_interaction_and_accessibility(self):
        def bad(d):
            n = self.note(d, "orders-default.html", "interaction")
            n["text"] = n["text"].replace("Transition: color 120 ms --motion-fast --ease-standard; reduced motion: none",
                                          "Transition: smooth fade")
            a = self.note(d, "orders-default.html", "accessibility")
            a["text"] = re.sub(r"(?m)^Contrast: .*$", "Contrast: good enough", a["text"])
        self.edit("canvas.json", bad)
        self.fails_with("transition: give the duration in ms", "contrast: give the measured ratio")

    def test_screen_artboard_needs_implementation_acceptance_and_state_notes(self):
        self.edit("canvas.json", lambda d: d.update(annotations=[
            n for n in d["annotations"] if not (n.get("for") == "orders-offline.html" and n["kind"] in ("state", "acceptance"))]))
        self.fails_with("artboard orders-offline.html: no acceptance note beside it",
                        "artboard orders-offline.html: no state note beside it")

    def test_open_question_blocks_only_final(self):
        self.edit("canvas.json", lambda d: d["annotations"].append({
            "id": "q1", "x": 0, "y": 0, "w": 300, "page": "screens", "for": "orders-empty.html", "kind": "question",
            "text": "[question]\nQuestion: does the empty state link to the store setup guide?\nOwner: product owner\nDue: 2027-01-10"}))
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn("open question: orders / empty", out)
        self.fails_with("open question: orders / empty", extra=("--final",))

    def test_unknown_note_kind(self):
        self.edit("canvas.json", lambda d: d["annotations"].append({
            "id": "x", "x": 0, "y": 0, "w": 300, "page": "screens", "for": "orders-empty.html", "text": "looks good"}))
        self.fails_with("note kind '(none)' unknown")


class Html(Base):
    def test_string_not_in_copy_deck(self):
        self.replace("orders-empty.html", '<h2 data-copy="orders.empty.title">No orders yet</h2>', "<h2>Nothing here</h2>")
        self.fails_with('string not in the copy deck: "Nothing here"')

    def test_copy_text_differs_from_deck(self):
        self.replace("orders-empty.html", ">No orders yet<", ">No orders<")
        self.fails_with('text of data-copy="orders.empty.title" is "No orders"')

    def test_slot_of_a_data_field_matches_the_deck(self):
        self.replace("orders-success.html", "</span> marked as shipped</span>", "</span> was shipped</span>")
        self.fails_with('text of data-copy="orders.toast.shipped" is "Order {number} was shipped"')

    def test_attribute_text_needs_a_copy_key(self):
        self.replace("orders-success.html", ' data-copy-aria-label="common.dismiss"', "")
        self.fails_with('aria-label="Dismiss" has no data-copy-aria-label key')

    def test_unknown_data_field(self):
        self.replace("orders-default.html", 'data-field="order.created_at"', 'data-field="order.date"')
        self.fails_with('data-field="order.date" is not a field of spec.json data')

    def test_undefined_token_and_literal_color(self):
        with open(os.path.join(self.dir, "components.css"), "a", encoding="utf-8") as f:
            f.write(".x { color: var(--brand-pink); }\n.y { border-color: #ff00aa; }\n")
        self.fails_with("var(--brand-pink) is not a token of the sheet", "literal color in 'border-color: #ff00aa'")

    def test_stylesheet_value_drift_from_the_sheet(self):
        self.replace("tokens.css", "--space-4: 16px;", "--space-4: 18px;")
        self.fails_with("tokens.css: --space-4: 18px in theme light differs from the sheet (16px)")


class Review(Base):
    """Findings of the independent review of the first version: each passed `canvas: ok` before the fix."""

    def test_named_color_is_a_literal_color(self):
        with open(os.path.join(self.dir, "components.css"), "a", encoding="utf-8") as f:
            f.write(".btn.primary { background: red; color: white; border-color: rebeccapurple; }\n")
        self.fails_with("literal color in 'background: red'", "literal color in 'color: white'",
                        "literal color in 'border-color: rebeccapurple'")

    def test_keywords_and_system_colors_are_not_literals(self):
        with open(os.path.join(self.dir, "components.css"), "a", encoding="utf-8") as f:
            f.write(".z { background: transparent; color: currentColor; border-color: inherit; outline-color: CanvasText; }\n")
        self.assertEqual(self.check()[0], 0)

    def test_contrast_min_cannot_go_below_the_floor(self):
        def low(d):
            d["contrast"].append({"fg": "--surface-2", "bg": "--surface-1", "min": 1})
        self.edit("spec.json", low)
        self.fails_with("contrast --surface-2 on --surface-1", "min 1 is below the floor 4.5")

    def test_ui_pair_floor_is_3(self):
        def ui(d):
            pair = next(p for p in d["contrast"] if p["fg"] == "--focus-ring")
            pair["min"] = 2
        self.edit("spec.json", ui)
        self.fails_with("min 2 is below the floor 3")

    def test_contrast_min_label_and_bad_value(self):
        def lab(d):
            d["contrast"][0]["min"] = "AAA"
            d["contrast"][1]["min"] = "high"
        self.edit("spec.json", lab)
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertNotIn("Traceback", out)
        self.assertIn("| --text-1 | --surface-1 | light | 16.56:1 | 7.0:1 |", out)
        self.assertIn("min 'high' is not a number or AA, AAA, AA-large, AAA-large", out)

    def test_interface_text_inside_a_data_field_fails(self):
        self.replace("orders-default.html", '<td class="mono" data-field="order.number">#1042</td>',
                     '<td class="mono" data-field="order.number">Delete every order now</td>')
        self.fails_with('data-field="order.number" holds "Delete every order now", not an example of the field')

    def test_data_field_title_must_be_an_example(self):
        self.replace("orders-default.html", 'title="Marina Duarte"', 'title="Click to delete"')
        self.fails_with('title="Click to delete" of data-field="order.customer_name" is not an example of the field')

    def test_token_value_of_another_theme_fails(self):
        self.replace("tokens.css", "--surface-1: #ffffff;", "--surface-1: #14171c;")
        self.fails_with("--surface-1: #14171c in theme light differs from the sheet (#ffffff)")

    def test_token_declared_outside_a_theme_block_fails(self):
        with open(os.path.join(self.dir, "components.css"), "a", encoding="utf-8") as f:
            f.write(".x { --space-4: 16px; }\n")
        self.fails_with("declares --space-4 in '.x'; tokens live only in :root and [data-theme=")

    def test_viewport_width_comes_from_the_artboard(self):
        self.edit("canvas.json", lambda d: next(a for a in d["artboards"]
                                                if a["file"] == "orders-default-390.html").update(w=1280))
        self.fails_with("title says width 390, the artboard is 1280 wide")


class Spec(Base):
    def test_contrast_pair_below_min(self):
        self.edit("spec.json", lambda d: d["tokens"]["color"]["--text-2"].update(light="#a0a6ae"))
        self.replace("tokens.css", "--text-2: #555d69;", "--text-2: #a0a6ae;")
        self.fails_with("contrast --text-2 on --surface-1", "theme light:", "below 4.5:1")

    def test_token_group_missing(self):
        def drop(d):
            d["tokens"]["motion"] = {}
        self.edit("spec.json", drop)
        self.fails_with("group 'motion' missing or empty")

    def test_component_state_shown_without_marker_and_key_without_redline(self):
        self.replace("c-button.html", ' data-state="disabled"', "")
        self.replace("c-confirm-dialog.html", ' data-redline="width 440 / padding 24 / gap 16"', "")
        self.fails_with("component Button: state 'disabled' shown but no data-state=\"disabled\"",
                        "component ConfirmDialog: key component: no data-redline")

    def test_flow_edge_to_a_missing_artboard_and_screen_off_the_flow(self):
        self.edit("spec.json", lambda d: d.update(flow=[{"from": "orders / default", "to": "orders / archived",
                                                         "label": "Archive"}]))
        self.fails_with("to 'orders / archived' is not an artboard title on the flow page",
                        "screen order-detail: not on the flow")

    def test_handoff_needs_route_file_and_fidelity(self):
        def bad(d):
            d["screens"][0]["route"] = ""
            d["handoff"]["fidelity"]["viewports"] = [1024]
        self.edit("spec.json", bad)
        self.fails_with("screen orders: no route", "fidelity.viewports missing or not in spec viewports")


def literal_deck(test):
    """Rewrites the worked example as an i18n deck whose keys are the literal source text: every key becomes
    its own text, the value becomes a translation that differs from the key."""
    spec_path = os.path.join(test.dir, "spec.json")
    with open(spec_path, encoding="utf-8") as f:
        spec = json.load(f)
    mapping = {k: v for k, v in spec["copy"].items()}
    spec["copy"] = {v: "T: " + v for v in mapping.values()}
    spec["literal_keys"] = True
    with open(spec_path, "w", encoding="utf-8") as f:
        json.dump(spec, f)
    import html as _h
    order = sorted(mapping, key=len, reverse=True)
    for name in sorted(os.listdir(test.dir)):
        p = os.path.join(test.dir, name)
        if name.endswith(".html"):
            with open(p, encoding="utf-8") as f:
                text = f.read()
            for k in order:
                text = re.sub(r'(data-copy(?:-[a-z-]+)?)="' + re.escape(k) + '"',
                              lambda m: m.group(1) + '="' + _h.escape(mapping[k], quote=True) + '"', text)
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)
    # state notes list their keys on a "Copy:" line; a literal key may hold a comma
    def notes(d):
        for n in d["annotations"]:
            n["text"] = re.sub(r"(?m)^Copy: (.*)$", lambda m: "Copy: " + ", ".join(
                mapping.get(x.strip(), x.strip()) for x in m.group(1).split(", ")), n["text"])
    test.edit("canvas.json", notes)


class Language(Base):
    def viewer(self):
        code, out = run("render", self.dir)
        self.assertEqual(code, 0, out)
        with open(os.path.join(self.dir, "index.html"), encoding="utf-8") as f:
            return f.read()

    def test_viewer_defaults_to_english_labels(self):
        page = self.viewer()
        self.assertIn('<html lang="en">', page)
        self.assertIn("Copy deck", page)
        self.assertIn("Redlines", page)

    def test_viewer_labels_follow_the_declared_language(self):
        self.edit("canvas.json", lambda d: d.update(lang="pt-BR"))
        page = self.viewer()
        self.assertIn('<html lang="pt-BR">', page)
        for label in ("Textos", "Medidas", "Tema", "Reduzir zoom", "Ampliar zoom", "chave", "texto"):
            self.assertIn(label, page)
        for english in ("Copy deck", "Redlines", "Zoom out", "Zoom in"):
            self.assertNotIn(english, page)

    def test_unknown_language_is_refused_not_shown_in_english(self):
        self.edit("canvas.json", lambda d: d.update(lang="xx"))
        code, out = run("render", self.dir)
        self.assertEqual(code, 2, out)
        self.assertIn("lang 'xx'", out)


class LiteralKeys(Base):
    def test_literal_deck_passes_when_the_key_is_the_visible_text(self):
        literal_deck(self)
        code, out = self.check()
        self.assertEqual(code, 0, out)

    def test_literal_deck_fails_when_the_text_differs_from_the_key(self):
        literal_deck(self)
        self.replace("orders-empty.html", ">No orders yet<", ">No orders yet.<")
        self.fails_with("text of data-copy=\"No orders yet\" is \"No orders yet.\", the key says")

    def test_literal_deck_key_missing_from_the_deck_fails(self):
        literal_deck(self)
        self.edit("spec.json", lambda d: d["copy"].pop("No orders yet"))
        self.fails_with("data-copy=\"No orders yet\" is not in the copy deck")

    def test_literal_deck_refuses_a_placeholder_translation(self):
        literal_deck(self)
        for bad in ("TODO", "", "  ", "tbd", "FIXME"):
            self.edit("spec.json", lambda d: d["copy"].update({"No orders yet": bad}))
            self.fails_with("copy[No orders yet]")

    def test_without_the_option_the_value_still_must_match_the_text(self):
        self.edit("spec.json", lambda d: d["copy"].update({"orders.title": "Orders list"}))
        self.fails_with("the deck says \"Orders list\"")

    def test_viewer_shows_key_and_translation(self):
        literal_deck(self)
        code, out = run("render", self.dir)
        self.assertEqual(code, 0, out)
        with open(os.path.join(self.dir, "index.html"), encoding="utf-8") as f:
            self.assertIn("T: No orders yet", f.read())


class Viewer(Base):
    """SKILL.md Step 5: the approver opens index.html, so approval needs the viewer of this canvas."""

    def test_the_template_ships_the_viewer_of_its_own_files(self):
        code, out = self.check("--final")
        self.assertEqual(code, 0, out)

    def test_a_missing_viewer_blocks_approval_and_warns_before(self):
        os.remove(os.path.join(self.dir, "index.html"))
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"warn: .*index\.html.*render")
        self.fails_with("index.html", "render", extra=("--final",))

    def test_an_old_viewer_blocks_approval(self):
        def rename(b):
            b["pages"][0]["name"] = "Screens, second round"
        self.edit("canvas.json", rename)
        self.fails_with("index.html", "render", extra=("--final",))
        self.assertEqual(run("render", self.dir)[0], 0)
        code, out = self.check("--final")
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
