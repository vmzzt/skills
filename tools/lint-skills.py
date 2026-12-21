#!/usr/bin/env python3
"""Lint every house skill of this repository (and optional external profile folders).

Checks, per SKILL.md:
  frontmatter    parsed as YAML (PyYAML safe_load; without PyYAML a strict built-in parser), so a
                 value an agent cannot load fails here; `name` and `description` present; name is kebab-case and equals the folder name;
                 description says when to use it (trigger marker), fits 1024 characters (error) and the
                 routing budget of 600 characters (warning, core and adapters)
  size           body up to 250 lines (warning up to 300, error above)
  evals          evals/<name>/cases.md (repo) or <layer-root>/evals/<name>/cases.md, with at least
                 one "fires" case (row F1 or D1), one "does not fire" case (row N1) and one
                 "## Expected behavior" section
  references     every `references/<file>` and `scripts/<file>` cited in SKILL.md exists
  $SKILLS_DIR    SKILL.md, references/ and templates/: a command that runs `scripts/<file>` or
                 `<skill>/scripts/<file>` names "$SKILLS_DIR/<skill>/scripts/<file>" (CONTRACT 1), in a
                 code block, in inline code (one line or several, inside $( )), after run/with, or after
                 an interpreter in prose; every $SKILLS_DIR/<skill>/scripts/<file> exists; a skill that
                 uses $SKILLS_DIR carries the fallback line `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"` (exact form)
  scripts        every file in scripts/ is executable
  em dash        no em dash or en dash in any text file of the skill
  neutrality     core/ and adapters/ only: no fixed tracker and no personal path
Repository checks (every text file except .git and ignored folders, the LICENSE excepted where noted):
  ids: every id in core, adapters, templates and profiles belongs to a family of the closed list in
    CONTRACT.md ("Id families"), in its range and form; README.md and README.pt-BR.md list the same
    families; eval case ids (F, N, C) stay in evals/; a references/tools.md skips code (external rule ids)
  translations: README.pt-BR.md and CONTRACT.pt-BR.md keep the headings, code blocks and table rows
    of the English file; steps: core skills number sections `## Step N.`, whole and consecutive
  counts: README.md, README.pt-BR.md, START.md, AGENTS.md, CONTRACT*.md and docs/TEAM-GUIDE*.md each
    hold the family line "N skills in F families: workflow n, quality n, ..." (pt-BR "em F famílias")
    with the numbers of core/<family>/<skill>/SKILL.md, and every other "N skills" in them says N;
    tools/categories.json lists exactly the core skills, each once
  third party: every skill row of THIRD_PARTY.md is cited by a core skill and has an SPDX license id
  profile fields: a skill, reference or script reads only `section.key` fields that
    profiles/_template/profile.md offers, and the template offers only fields one of them reads
  public hygiene, with NO private list needed:
    H1 e-mail address outside example domains (example.com/org/net, *.example, *.test, *.invalid)
    H2 private IPv4 (10/8, 172.16/12, 192.168/16) or link-local address
    H3 personal path (/home/<user>, /Users/<user>, C:/Users/<user>, or a documents folder under ~ in any
       language) outside placeholder names
    H4 URL whose host is not example.*, localhost, *.test, or a public reference listed in
       tools/public-domains.txt (a company domain fails until reviewed and listed on purpose)
    H5 model name (agent or speech model) outside install/roles.*.yaml, install/speech.yaml, evals/RESULTS.md and evals/BEHAVIOR.md (core asks for a role: mechanical/standard/strong/frontier)
    H6 em dash or en dash
    H7 optional private terms list (companies, clients, people; one regex per line), read from
       $SKILLS_PRIVATE_TERMS or ~/.config/skills-repo/private-terms.txt; absent = only H1 to H6; a line
       that is not a regex is an error with its line number
    H8 a Portuguese file name the repository renamed (casos.md, trava.json, instalar.sh, ...)

Usage:
  tools/lint-skills.py                      # core, adapters, profiles, tools, plus repository checks
  tools/lint-skills.py --path DIR [...]     # also lint an external (private) profile folder
  tools/lint-skills.py --only core,profiles # restrict layers (repository checks run with "repo")
  tools/lint-skills.py --strict             # warnings also fail
Exit 0 when there is no error.
"""
import argparse
import json
import glob
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from markdown_fences import fenced_lines  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAYERS = ["core", "adapters", "profiles", "tools", "repo"]
NEUTRAL_LAYERS = {"core", "adapters"}
DASHES = re.compile("[\u2014\u2013]")
TRACKERS = re.compile(r"\b(clickup|jira|worktally|trello|asana|monday\.com)\b", re.I)
MODELS = re.compile(r"claude-?(opus|sonnet|haiku|fable)|\b(opus|sonnet|haiku|fable)[ -]?[0-9]|"
                    r"\b(opus|sonnet|haiku)\b|gpt-?[0-9]|gemini-?[0-9]|"
                    r"--model[ =](tiny|base|small|medium|large)\b|\blarge-v[0-9]|\bdistil-(large|medium|small)|\bparakeet\b|\bwhisper-(tiny|base|small|medium|large)\b", re.I)
# A personal path is the home folder of a user or a documents folder under it, in any language.
# Heuristic and generic on purpose: it names nobody; the private-terms list (outside git) covers names.
DOC_FOLDERS = ("Documents?|Documentos|Documentação|Documentacao|Dokumente|Documenti|Dokumenty|Dokument|"
               "Documentatie|Belgeler|Документы|Документи|文档|文件|書類|ドキュメント|문서|مستندات")
PERSONAL_PATH = re.compile(r"/home/[a-z]|/Users/[A-Za-z]|[A-Za-z]:\\Users\\|/root/|"
                           r"(?:~|\$HOME|\$\{HOME\})/(?:" + DOC_FOLDERS + r")(?![A-Za-z])", re.I)
TRIGGER = re.compile(r"\b(use when|use it when|use quando|use sempre|usar ao|usar quando|usar em|use ao|use antes|use em|use para|use no|use na|"
                     r"gatilhos?|triggers?|quando o|quando pedirem|use se)\b", re.I)
CITED = re.compile(r"(?<![\w./-])((?:[a-z0-9-]+/)?(?:references|scripts)/[A-Za-z0-9_.\-/]+[A-Za-z0-9_])")
DASH_MENTION = re.compile("`[\u2014\u2013]`|\\([\u2014\u2013]\\)|'[\u2014\u2013]'|\"[\u2014\u2013]\"")
TEXT_EXT = {".md", ".py", ".sh", ".mjs", ".cjs", ".js", ".ts", ".json", ".yaml", ".yml", ".toml", ".txt", ".cs", ""}
SKIP_DIRS = {"__pycache__", "node_modules", ".git"}
# A command that runs a script of a skill runs from the user's project: it names
# "$SKILLS_DIR/<skill>/scripts/<file>" (CONTRACT 1). A bare `scripts/x.py` or `<skill>/scripts/x.py` there
# runs a file of the project under review, or nothing. The check reads SKILL.md, references/ and
# templates, inside and outside code, and inline code that breaks over lines.
RUN_PATH = re.compile(r"(?<![\w/.$-])(?:\./)?(?:([a-z0-9][a-z0-9-]*)/)?scripts/([\w.-]+\.(?:sh|py|mjs|cjs|js))(?![\w.-])")
INTERP = r"(?:python3?|bash|sh|zsh|node|uv run|npx|sudo|nice|env(?:\s+[A-Za-z_]\w*=\S*)*)(?:\s+-[A-Za-z]+)*\s+(?:\./)?$"
CMD_POS = r"(?:^|&&|\|\||[;|(]|\$\(|\bthen|\bdo|\bxargs|\bexec|\btime)\s*(?:\./)?$"
ARG_AFTER = r"[ \t\n]+[^\s)#,.;:]"
RUN_WORD = re.compile(r"\b(?:[Rr]e)?(?:[Rr]uns?|[Ee]xecutes?|[Cc]alls?|[Tt]hen|with|using|via|through)\s+$")
SHELL_FENCE_LANGS = {"", "bash", "sh", "shell", "zsh", "console", "powershell", "ps1", "cmd"}
SDIR_PATH = re.compile(r"\$\{?SKILLS_DIR\}?/([\w.-]+)/scripts/([\w.-]+)")
BARE_SDIR = re.compile(r"\$\{?SKILLS_DIR(?::-[^}]*)?\}?")
SDIR_FALLBACK = 'SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"'
SPAN = re.compile(r"`([^`\n]*(?:\n(?![ \t]*\n)[^`\n]*)*)`")


def _is_run(code, m, line_start_runs=True):
    """True when the path matched in `code` sits where a shell runs it: after an interpreter (or sudo,
    env), at a command position (`&&`, `;`, `|`, `$(`, and the line start of a shell code block), or
    followed by an argument. In inline code a lone path is a citation, so its start is not a command
    position. A path in quotes counts as the bare path."""
    before, after = code[:m.start()], code[m.end():]
    if before.endswith(("\"", "'")) and after[:1] == before[-1]:
        before, after = before[:-1], after[1:]
    if not line_start_runs and not before.strip():
        before = "x "
    return bool(re.search(INTERP, before) or re.search(CMD_POS, before) or re.match(ARG_AFTER, after))


def bare_script_runs(text, own_scripts, skill_dir=None):
    """(line, written path, skill, file) of every command that runs a skill script without $SKILLS_DIR.

    own_scripts: file names in the skill's scripts/ (a bare `scripts/x`); skill_dir: to resolve a
    sibling `<skill>/scripts/x` (index of the repository, or the same parent folder)."""
    own_name = os.path.basename(skill_dir) if skill_dir else None

    def owner(m):
        sib, f = m.group(1), m.group(2)
        if sib is None:
            return own_name if f in own_scripts else None
        d = skill_index().get(sib) or (os.path.join(os.path.dirname(skill_dir), sib) if skill_dir else None)
        return sib if d and os.path.isfile(os.path.join(d, "scripts", f)) else None

    out, shell, prose_lines, prev_blank = [], False, [], True
    for i, (line, state, info) in enumerate(fenced_lines(text.splitlines()), 1):
        if state in ("open", "close"):
            shell = info in SHELL_FENCE_LANGS
            prose_lines.append("")
            continue
        fence = state == "code"
        indented = not fence and prev_blank and line.startswith("    ") and line.strip()
        prev_blank = not line.strip() or (prev_blank and bool(indented))
        if fence or indented:
            prose_lines.append("")
            if line.lstrip().startswith("#"):
                continue
            for m in RUN_PATH.finditer(line):  # a text fence (tree, template) needs an argument
                o = owner(m)
                if o and _is_run(line, m, shell or bool(indented)):
                    out.append((i, m.group(0), o, m.group(2)))
        else:
            prose_lines.append(line)
    prose = "\n".join(prose_lines)
    masked = list(prose)
    for s in SPAN.finditer(prose):
        code = s.group(1).replace("\n", " ")
        for m in RUN_PATH.finditer(code):
            o = owner(m)
            bare = code.strip() == m.group(0)
            if o and (_is_run(code, m, False) or (bare and RUN_WORD.search(prose[:s.start()][-40:]))):
                out.append((prose.count("\n", 0, s.start() + 1 + m.start()) + 1, m.group(0), o, m.group(2)))
        for k in range(s.start(), s.end()):
            if masked[k] != "\n":
                masked[k] = " "
    rest = "".join(masked)
    for m in RUN_PATH.finditer(rest):  # prose: an interpreter before, or "run" before and an argument after
        o = owner(m)
        before = rest[rest.rfind("\n", 0, m.start()) + 1:m.start()]
        if o and (re.search(INTERP, before) or (RUN_WORD.search(before) and re.match(ARG_AFTER, rest[m.end():]))):
            out.append((rest.count("\n", 0, m.start()) + 1, m.group(0), o, m.group(2)))
    return sorted(out)


def missing_sdir_scripts(text, skill_dir=None):
    """(line, path) of every $SKILLS_DIR/<skill>/scripts/<file> whose skill or file does not exist."""
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        for m in SDIR_PATH.finditer(line):
            sk, f = m.group(1), m.group(2)
            d = skill_index().get(sk) or (os.path.join(os.path.dirname(skill_dir), sk) if skill_dir else None)
            if not (d and os.path.isfile(os.path.join(d, "scripts", f))):
                out.append((i, m.group(0)))
    return out


def uses_bare_sdir(text):
    """True when the text writes $SKILLS_DIR (or ${SKILLS_DIR}) without a `:-` fallback."""
    return any(not m.group(0).startswith("${SKILLS_DIR:-") for m in BARE_SDIR.finditer(text))


def check_sdir_fallback(rep, path, skill_dir, skill_text):
    """A skill whose SKILL.md or references/templates run "$SKILLS_DIR/..." tells what to do when the variable
    is unset: SKILL.md carries the line `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`."""
    if SDIR_FALLBACK in skill_text:
        return
    texts = [skill_text]
    for sub in ("references", "templates"):
        for dirpath, dirnames, filenames in os.walk(os.path.join(skill_dir, sub)):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            texts += [open(os.path.join(dirpath, f), encoding="utf-8").read() for f in sorted(filenames) if f.endswith(".md")]
    if any(uses_bare_sdir(t) for t in texts):
        rep.add("ERROR", path, "uses $SKILLS_DIR with no fallback: add the line "
                "SKILLS_DIR=\"${SKILLS_DIR:-$(dirname \"<dir of this SKILL.md>\")}\" (CONTRACT 1, exact form: '/..' breaks "
                "through a symlink), scripts fail when it is unset")


def check_script_runs(rep, path, text, own_scripts, skill_dir=None):
    for ln, written, skill, f in bare_script_runs(text, own_scripts, skill_dir):
        rep.add("ERROR", f"{path}:{ln}", f"runs {written} without $SKILLS_DIR "
                f"(write \"$SKILLS_DIR/{skill}/scripts/{f}\": the command runs from the user's project)")
    for ln, written in missing_sdir_scripts(text, skill_dir):
        rep.add("ERROR", f"{path}:{ln}", f"{written} does not exist (CONTRACT 1: $SKILLS_DIR/<skill>/scripts/<file>)")


DESC_BUDGET = 600
OLD_NAMES = re.compile(r"\b(casos\.md|trava(\.exemplo)?\.json|instalar\.sh|verificar\.sh|eval-disparo\.py|"
                       r"gerar-(agents|catalogo)\.py|portao-requisitos\.py|regras-sempre\.sh|perfil_ativo\.py|"
                       r"CATALOGO\.md|sigilo-termos)\b")


class Report:
    def __init__(self):
        self.items = []

    def add(self, level, path, msg):
        self.items.append((level, os.path.relpath(path, ROOT) if path.startswith(ROOT) else path, msg))

    def errors(self):
        return [i for i in self.items if i[0] == "ERROR"]

    def warnings(self):
        return [i for i in self.items if i[0] == "WARN"]


def load_terms(bad=None):
    """(patterns, path); patterns is None when the list does not exist. A line that is not a regex is
    appended to `bad` as (line number, message): a broken term never drops out in silence."""
    path = os.environ.get("SKILLS_PRIVATE_TERMS", os.path.expanduser("~/.config/skills-repo/private-terms.txt"))
    if not os.path.isfile(path):
        return None, path
    pats = []
    for n, line in enumerate(open(path, encoding="utf-8"), 1):
        line = line.strip()
        if line and not line.startswith("#"):
            try:
                pats.append(re.compile(line, re.I))
            except re.error as e:
                if bad is not None:
                    bad.append((n, str(e)))
    return pats, path


class YamlError(ValueError):
    pass


def strict_yaml_mapping(raw):
    """Fallback when PyYAML is absent: a strict parser for a flat mapping of scalars.

    Accepts `key: plain`, `key: "double"`, `key: 'single'`, block scalars (`>`, `>-`, `|`, `|-`) and
    indented continuation lines of a plain scalar. Rejects what YAML rejects in that subset: `: ` or a
    trailing `:` inside a plain scalar, an unclosed or trailing-garbage quote, a plain scalar that
    starts with an indicator, a duplicate key, a line that is not `key: value`.
    """
    out, key, mode, lines, folded = {}, None, None, raw.splitlines(), set()
    for n, line in enumerate(lines, 1):
        if not line.strip() or line.lstrip().startswith("#"):
            if mode == "block" and key:
                out[key] += "\n"
            continue
        if line[0] in " \t":
            if key is None or mode == "quoted":
                raise YamlError(f"line {n}: indented line without an open value")
            part = line.strip()
            if mode == "plain" and (": " in part or part.endswith(":") or " #" in part):
                raise YamlError(f"line {n}: mapping values are not allowed here (quote the value)")
            out[key] = (out[key] + " " + part).strip() if mode == "plain" else out[key] + part + "\n"
            continue
        m = re.match(r"^([A-Za-z_][\w-]*):(?:\s+(.*))?$", line)
        if not m:
            raise YamlError(f"line {n}: expected 'key: value'")
        key, val = m.group(1), (m.group(2) or "").strip()
        if key in out:
            raise YamlError(f"line {n}: duplicate key '{key}'")
        if val in (">", ">-", "|", "|-", ""):
            out[key], mode = "", "block"
            if val.startswith(">"):
                folded.add(key)
        elif val[0] == '"':
            q = re.match(r'^"((?:[^"\\]|\\.)*)"\s*(#.*)?$', val)
            if not q:
                raise YamlError(f"line {n}: unclosed double quote or text after it")
            out[key], mode = q.group(1).encode().decode("unicode_escape"), "quoted"
        elif val[0] == "'":
            q = re.match(r"^'((?:[^']|'')*)'\s*(#.*)?$", val)
            if not q:
                raise YamlError(f"line {n}: unclosed single quote or text after it")
            out[key], mode = q.group(1).replace("''", "'"), "quoted"
        else:
            if val[0] in "[]{}>|*&!%@`" or val.startswith(("- ", "? ")):
                raise YamlError(f"line {n}: plain value starts with an indicator (quote it)")
            val = re.split(r"\s#", val, maxsplit=1)[0].rstrip()
            if ": " in val or val.endswith(":"):
                raise YamlError(f"line {n}: mapping values are not allowed here (quote the value)")
            out[key], mode = val, "plain"
    for k in folded:  # folded block: single line breaks become spaces, blank lines stay breaks
        out[k] = re.sub(r"(?<!\n)\n(?!\n)", " ", out[k]).replace("\n\n", "\n")
    return {k: v.strip() for k, v in out.items()}


def parse_yaml(raw):
    """Parse frontmatter text: PyYAML safe_load when installed, else the strict fallback.

    SKILLS_LINT_NO_PYYAML=1 forces the fallback (used by the tests)."""
    if os.environ.get("SKILLS_LINT_NO_PYYAML") != "1":
        try:
            import yaml
        except ImportError:
            yaml = None
        if yaml is not None:
            try:
                data = yaml.safe_load(raw)
            except yaml.YAMLError as e:
                raise YamlError(" ".join(str(e).split())) from None
            if not isinstance(data, dict):
                raise YamlError("frontmatter is not a mapping")
            return data
    return strict_yaml_mapping(raw)


def frontmatter(text):
    """Return (mapping, body, error). mapping is None when there is no frontmatter or it is invalid."""
    if not text.startswith("---"):
        return None, text, "no frontmatter (--- name/description ---)"
    end = text.find("\n---", 3)
    if end < 0:
        return None, text, "frontmatter not closed by ---"
    raw = text[3:end]
    body = text[end + 4:].lstrip("\n")
    try:
        data = parse_yaml(raw)
    except YamlError as e:
        return None, body, f"frontmatter is not valid YAML (agents would not load this skill): {e}"
    return {k: ("" if v is None else str(v)) for k, v in data.items()}, body, None


def find_skills(base):
    out = []
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and d != "evals"]
        if "SKILL.md" in filenames:
            out.append(dirpath)
            dirnames[:] = []
    return sorted(out)


def layer_of(skill_dir):
    rel = os.path.relpath(skill_dir, ROOT)
    return rel.split(os.sep)[0] if not rel.startswith("..") else "external"


def eval_candidates(skill_dir, name):
    cands = [os.path.join(ROOT, "evals", name, "cases.md")]
    parent = os.path.dirname(skill_dir)
    if os.path.basename(parent) == "skills":  # profiles/<p>/skills/<name> or <private profile>/skills/<name>
        cands.append(os.path.join(os.path.dirname(parent), "evals", name, "cases.md"))
    cands.append(os.path.join(os.path.dirname(parent), "evals", name, "cases.md"))  # <layer>/<name> with a sibling evals/ folder
    cands.append(os.path.join(skill_dir, "evals", "cases.md"))
    return cands


def check_evals(rep, skill_dir, name):
    path = next((c for c in eval_candidates(skill_dir, name) if os.path.isfile(c)), None)
    if not path:
        rep.add("ERROR", skill_dir, f"evals missing: evals/{name}/cases.md")
        return
    t = open(path, encoding="utf-8").read()
    fires = re.search(r"^\|\s*[DF]\d+\s*\|", t, re.M) or re.search(r"\b(fires|dispara)\b", t, re.I)
    nofire = re.search(r"^\|\s*N\d+\s*\|", t, re.M) or re.search(r"(does not|n[ãa]o) (fire|dispara)", t, re.I)
    behavior = re.search(r"^#+\s*(Comportamento|Behavior|Expected)", t, re.M | re.I)
    miss = [k for k, v in (("a case that fires", fires), ("a case that does not fire", nofire),
                           ("an expected behavior case", behavior)) if not v]
    if miss:
        rep.add("ERROR", path, "evals incomplete: missing " + ", ".join(miss))


_SKILL_INDEX = {}


def skill_index():
    if not _SKILL_INDEX:
        for layer in ("core", "personal", "profiles"):
            for d in find_skills(os.path.join(ROOT, layer)):
                _SKILL_INDEX.setdefault(os.path.basename(d), d)
    return _SKILL_INDEX


def resolve_cited(skill_dir, cited):
    """A cited path exists in the skill, or in the named sibling skill (`tdd/scripts/x.sh`)."""
    if os.path.exists(os.path.join(skill_dir, cited)):
        return True
    head, _, rest = cited.partition("/")
    if head not in ("references", "scripts"):
        if head == os.path.basename(skill_dir) and os.path.exists(os.path.join(skill_dir, rest)):
            return True
        other = skill_index().get(head) or os.path.join(os.path.dirname(skill_dir), head)
        return os.path.exists(os.path.join(other, rest))
    return False


def text_files(skill_dir):
    for dirpath, dirnames, filenames in os.walk(skill_dir):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for f in filenames:
            p = os.path.join(dirpath, f)
            if os.path.splitext(f)[1] in TEXT_EXT and os.path.getsize(p) < 2_000_000:
                yield p


def check_skill(rep, skill_dir, terms):
    layer = layer_of(skill_dir)
    path = os.path.join(skill_dir, "SKILL.md")
    text = open(path, encoding="utf-8").read()
    fm, body, fm_error = frontmatter(text)
    folder = os.path.basename(skill_dir)
    if fm is None:
        rep.add("ERROR", path, fm_error)
        fm = {}
    name, desc = fm.get("name", ""), fm.get("description", "")
    if not name:
        rep.add("ERROR", path, "frontmatter without name")
    elif not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name):
        rep.add("ERROR", path, f"name '{name}' is not kebab-case")
    elif name != folder:
        rep.add("ERROR", path, f"name '{name}' differs from the folder '{folder}'")
    if not desc:
        rep.add("ERROR", path, "frontmatter without description")
    else:
        # measured as the text the agent reads: parsed value, whitespace collapsed, no YAML quotes or
        # folding. The budget holds in characters and in UTF-8 bytes, so no tool counts it above.
        text_desc = " ".join(desc.split())
        n_chars, n_bytes = len(text_desc), len(text_desc.encode("utf-8"))
        if n_chars > 1024:
            rep.add("ERROR", path, f"description has {n_chars} characters (maximum 1024)")
        elif max(n_chars, n_bytes) > DESC_BUDGET and layer in NEUTRAL_LAYERS:
            rep.add("WARN", path, f"description has {n_chars} characters, {n_bytes} bytes (routing budget {DESC_BUDGET} for both)")
        if not TRIGGER.search(desc):
            rep.add("ERROR", path, "description does not say when to use it ('Use when', 'Gatilhos', 'Triggers')")
    n = len(body.splitlines())
    if n > 300:
        rep.add("ERROR", path, f"body has {n} lines (target ~250; detail goes to references/)")
    elif n > 250:
        rep.add("WARN", path, f"body has {n} lines (target ~250)")
    check_evals(rep, skill_dir, name or folder)
    for cited in sorted(set(CITED.findall(text))):
        if not resolve_cited(skill_dir, cited):
            # profile and personal skills may cite a script of the product repository they drive
            level = "ERROR" if layer in NEUTRAL_LAYERS or cited.split("/")[-2:-1] == ["references"] \
                or "references/" in cited else "WARN"
            rep.add(level, path, f"cites {cited}, which does not exist")
    sdir = os.path.join(skill_dir, "scripts")
    own = set(os.listdir(sdir)) if os.path.isdir(sdir) else set()
    check_script_runs(rep, path, text, own, skill_dir)
    check_sdir_fallback(rep, path, skill_dir, text)
    for sub in ("references", "templates"):
        for dirpath, dirnames, filenames in os.walk(os.path.join(skill_dir, sub)):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for f in sorted(filenames):
                if f.endswith(".md"):
                    p = os.path.join(dirpath, f)
                    check_script_runs(rep, p, open(p, encoding="utf-8").read(), own, skill_dir)
    if os.path.isdir(sdir):
        for dirpath, dirnames, filenames in os.walk(sdir):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for f in filenames:
                p = os.path.join(dirpath, f)
                if f.endswith((".py", ".sh", ".mjs", ".cjs", ".js")) or open(p, "rb").read(2) == b"#!":
                    if f.endswith((".json", ".md")) or f.startswith("_"):
                        continue
                    if not os.access(p, os.X_OK):
                        rep.add("ERROR", p, "script is not executable (chmod +x)")
    for p in text_files(skill_dir):
        check_text(rep, p, layer, terms)


def check_text(rep, p, layer, terms):
    try:
        lines = open(p, encoding="utf-8").read().splitlines()
    except UnicodeDecodeError:
        return
    for i, line in enumerate(lines, 1):
        if DASHES.search(DASH_MENTION.sub("", line)):
            rep.add("ERROR", f"{p}:{i}", "em dash or en dash")
        if layer in NEUTRAL_LAYERS:
            if TRACKERS.search(line):
                rep.add("ERROR", f"{p}:{i}", f"fixed tracker '{TRACKERS.search(line).group(0)}' (say 'the tracker of the profile')")
            if PERSONAL_PATH.search(line):
                rep.add("ERROR", f"{p}:{i}", "personal path in core/adapters")


def check_adapters_text(rep, terms):
    base = os.path.join(ROOT, "adapters")
    if not os.path.isdir(base):
        return
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        if "SKILL.md" in filenames:
            continue
        for f in filenames:
            p = os.path.join(dirpath, f)
            if os.path.splitext(f)[1] in TEXT_EXT:
                check_text(rep, p, "adapters", terms)
            if f.endswith(".md"):  # an adapter names sibling scripts only: <skill>/scripts/<file>
                check_script_runs(rep, p, open(p, encoding="utf-8").read(), set())


def check_templates(rep):
    """templates/*.md of the repository: a command that runs <skill>/scripts/<file> names $SKILLS_DIR."""
    base = os.path.join(ROOT, "templates")
    for f in sorted(os.listdir(base)) if os.path.isdir(base) else []:
        if f.endswith(".md"):
            p = os.path.join(base, f)
            check_script_runs(rep, p, open(p, encoding="utf-8").read(), set())


def check_tools(rep):
    base = os.path.join(ROOT, "tools")
    libraries = {"jev.py", "eval_support.py", "markdown_fences.py"}
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for f in filenames:
            p = os.path.join(dirpath, f)
            if f.endswith((".py", ".sh")) and f not in libraries and not os.access(p, os.X_OK):
                rep.add("ERROR", p, "script is not executable (chmod +x)")
            if os.path.splitext(f)[1] in TEXT_EXT and f != "lint-skills.py":
                try:
                    for i, line in enumerate(open(p, encoding="utf-8"), 1):
                        if DASHES.search(line):
                            rep.add("ERROR", f"{p}:{i}", "em dash or en dash")
                except UnicodeDecodeError:
                    pass


# ---- public hygiene (H1 to H7) -------------------------------------------------------------------
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})\b")
EMAIL_OK = re.compile(r"(^|\.)(example\.(com|org|net)|example|test|invalid|localhost)$", re.I)
EMAIL_ALLOWED_LOCAL = {"git@github.com", "git@gitlab.com", "noreply@github.com"}
PRIVATE_IP = re.compile(r"(?<![\d.])(10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|"
                        r"172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|169\.254\.\d{1,3}\.\d{1,3})(?![\d.]*\d)")
USER_PATH = re.compile(r"(/home/|/Users/|[A-Za-z]:[\\/]+Users[\\/]+)([A-Za-z0-9._-]+)")
DOC_PATH = re.compile(r"(?:~|\$HOME|\$\{HOME\})/(?:" + DOC_FOLDERS + r")(?![A-Za-z])", re.I)
USER_OK = {"user", "username", "you", "me", "runner", "<user>", "name", "example", "dev", "ubuntu", "node", "app"}
URL = re.compile(r"https?://([A-Za-z0-9.-]+)")
HOST_OK = re.compile(r"(^|\.)(example\.(com|org|net)|example|test|invalid|localhost|local)$|^(\d+\.){3}\d+$|^localhost$", re.I)
SKIP_REPO = {".git", "__pycache__", "node_modules"}
MODEL_FILES = re.compile(r"^(install/roles\.[a-z0-9-]+\.ya?ml|install/speech\.yaml|evals/RESULTS\.md|evals/BEHAVIOR\.md)$")  # a result record names its model
SELF = {"tools/lint-skills.py", "tools/public-domains.txt", "tools/private-terms.example.txt"}
OLD_NAMES_OK = {"CHANGELOG.md"}  # the changelog records the renames


def public_domains():
    path = os.path.join(ROOT, "tools", "public-domains.txt")
    out = set()
    if os.path.isfile(path):
        for line in open(path, encoding="utf-8"):
            line = line.split("#", 1)[0].strip().lower()
            if line:
                out.add(line)
    return out


def host_allowed(host, allowed):
    host = host.lower().rstrip(".")
    if HOST_OK.search(host):
        return True
    return any(host == d or host.endswith("." + d) for d in allowed)


def repo_files():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_REPO]
        for f in filenames:
            if f == ".git":  # the pointer file of a git worktree (gitdir: <abs path>), not repository content
                continue
            p = os.path.join(dirpath, f)
            rel = os.path.relpath(p, ROOT).replace(os.sep, "/")
            if os.path.splitext(f)[1] in TEXT_EXT or f in ("LICENSE", ".gitignore", ".gitleaksignore"):
                if os.path.getsize(p) < 2_000_000:
                    yield p, rel


def check_repo_hygiene(rep, terms):
    allowed = public_domains()
    for p, rel in repo_files():
        if rel in SELF:
            continue
        try:
            lines = open(p, encoding="utf-8").read().splitlines()
        except UnicodeDecodeError:
            continue
        for i, line in enumerate(lines, 1):
            where = f"{p}:{i}"
            for m in EMAIL.finditer(line):
                whole = m.group(0).lower()
                if whole not in EMAIL_ALLOWED_LOCAL and not EMAIL_OK.search(m.group(1)):
                    rep.add("ERROR", where, f"H1 e-mail address outside example domains: {m.group(0)}")
            m = PRIVATE_IP.search(line)
            if m:
                rep.add("ERROR", where, f"H2 private IP address: {m.group(0)}")
            for m in USER_PATH.finditer(line):
                if m.group(2).lower() not in USER_OK and not m.group(2).startswith("<"):
                    rep.add("ERROR", where, f"H3 personal path: {m.group(0)}")
            m = DOC_PATH.search(line)
            if m:
                rep.add("ERROR", where, f"H3 personal path (a documents folder under home): {m.group(0)}")
            for m in URL.finditer(line):
                if not host_allowed(m.group(1), allowed):
                    rep.add("ERROR", where, f"H4 URL host not public-listed (tools/public-domains.txt): {m.group(1)}")
            if not MODEL_FILES.match(rel) and MODELS.search(line):
                rep.add("ERROR", where, f"H5 model name '{MODELS.search(line).group(0)}' outside install/roles.*.yaml, install/speech.yaml and evals/RESULTS.md")
            if rel not in OLD_NAMES_OK and OLD_NAMES.search(line):
                rep.add("ERROR", where, f"H8 old Portuguese file name: {OLD_NAMES.search(line).group(0)}")
            if rel != "LICENSE" and DASHES.search(DASH_MENTION.sub("", line)):
                rep.add("ERROR", where, "H6 em dash or en dash")
            for pat in terms or []:
                m = pat.search(line)
                if m and rel != "LICENSE":
                    rep.add("ERROR", where, f"H7 term of the private list: '{m.group(0)}'")


# ---- id families (CONTRACT.md section 4, "Id families") ------------------------------------------
ID_TOKEN = re.compile(r"(?<![\w./#-])([A-Z]{1,4})(-?)(\d+)(?![\w]|-[A-Za-z])")
RULE_TOKEN = re.compile(r"(?<![\w./#-])R-([a-zA-Z][\w-]*)")
RULE_ID = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*-[1-9][0-9]*")
ID_EXTERNAL = re.compile(r"^(A0[1-9]|A10|CWE-\d+|CVE-\d+|RFC-?\d+|AIP-\d+|TRK-\d+|N-1|U0|SHA-?\d+|UTF-?8|ES\d+|ISO-?\d+|TLS-?\d+|HTTP-?\d|OAUTH-?\d|IPV[46]|P\d\d)$")
ID_SCAN = ("core", "adapters", "templates", "profiles")
ID_DOCS = ("README.md", "README.pt-BR.md", "CONTRACT.pt-BR.md")


def id_table(path):
    """Rows of the first table after a heading that names id families: {prefix: (dash, lo, hi, owner)}."""
    text = open(path, encoding="utf-8").read()
    h = re.search(r"^#+ .*(Id families|Famílias de id).*$", text, re.M | re.I)
    if not h:
        return None, []
    rows, dup = {}, []
    for line in text[h.end():].splitlines()[1:]:
        if line.startswith("#"):
            break
        m = re.match(r"^\|\s*`([A-Z]+(?:-<module>)?)(-?)`\s*\|([^|]*)\|[^|]*\|([^|]*)\|", line)
        if not m:
            continue
        nums = [int(x) for x in re.findall(r"\d+", m.group(3))]
        lo, hi = (nums[0], nums[-1]) if " to " in m.group(3) or " a " in m.group(3) else (min(nums or [0]), None)
        if m.group(1) in rows:
            dup.append(m.group(1))
        rows[m.group(1)] = (m.group(2) == "-", lo, hi, m.group(4).strip())
    return rows, dup


def check_ids(rep):
    contract = os.path.join(ROOT, "CONTRACT.md")
    fam, dup = id_table(contract)
    if not fam:
        rep.add("ERROR", contract, "ids: no 'Id families' table")
        return
    for d in dup:
        rep.add("ERROR", contract, f"ids: prefix {d} listed twice (collision)")
    for doc in ID_DOCS:
        p = os.path.join(ROOT, doc)
        if os.path.isfile(p):
            other, _ = id_table(p)
            if other is None:
                rep.add("ERROR", p, "ids: no id families table (copy of CONTRACT.md section 4)")
            elif set(other) != set(fam):
                rep.add("ERROR", p, f"ids: families differ from CONTRACT.md: missing {sorted(set(fam) - set(other))}, "
                                    f"extra {sorted(set(other) - set(fam))}")
    for layer in ID_SCAN:
        for dirpath, dirnames, filenames in os.walk(os.path.join(ROOT, layer)):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and d != "evals"]
            for f in filenames:
                p = os.path.join(dirpath, f)
                if os.path.splitext(f)[1] not in TEXT_EXT:
                    continue
                try:
                    lines = open(p, encoding="utf-8").read().splitlines()
                except UnicodeDecodeError:
                    continue
                tools_page = f == "tools.md"  # rule ids of external tools (DL3008, C901) in code
                for i, (line, state, _) in enumerate(fenced_lines(lines), 1):
                    if tools_page:
                        if state != "prose":
                            continue
                        line = re.sub(r"`[^`]*`", "", line)
                    for rule in RULE_TOKEN.finditer(line):
                        if "R-<module>" not in fam or not RULE_ID.fullmatch(rule[1]):
                            rep.add("ERROR", f"{p}:{i}", f"ids: {rule[0]} must use R-<module>-<n>")
                    for m in ID_TOKEN.finditer(line):
                        tok, pre, dash, num = m.group(0), m.group(1), m.group(2) == "-", int(m.group(3))
                        if ID_EXTERNAL.match(tok):
                            continue
                        where = f"{p}:{i}"
                        if pre not in fam:
                            rep.add("ERROR", where, f"ids: {tok}: family '{pre}' is not in the closed list of CONTRACT.md")
                            continue
                        fdash, lo, hi, owner = fam[pre]
                        if owner == "evals":
                            rep.add("ERROR", where, f"ids: {tok} is an eval case id; a skill uses its own family")
                        elif dash != fdash:
                            rep.add("ERROR", where, f"ids: {tok} must be written {pre}{'-' if fdash else ''}{num}")
                        elif num < lo or (hi is not None and num > hi):
                            rep.add("ERROR", where, f"ids: {tok} outside {pre}{lo} to {pre}{hi}")


def check_third_party(rep):
    """Every skill listed in THIRD_PARTY.md is cited by name in a core skill, with an exact license."""
    p = os.path.join(ROOT, "THIRD_PARTY.md")
    if not os.path.isfile(p):
        return
    core_text = ""
    for dirpath, dirnames, filenames in os.walk(os.path.join(ROOT, "core")):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for f in filenames:
            if f.endswith(".md"):
                core_text += open(os.path.join(dirpath, f), encoding="utf-8").read()
    for i, line in enumerate(open(p, encoding="utf-8").read().splitlines(), 1):
        m = re.match(r"^\|\s*`([a-z0-9-]+)`\s*\|", line)
        if not m:
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if not re.search(r"`" + re.escape(m.group(1)) + r"`", core_text):
            rep.add("ERROR", f"{p}:{i}", f"third party: `{m.group(1)}` is not cited by any core skill (remove it or cite it)")
        if not any(re.fullmatch(r"(MIT|Apache-2\.0|BSD-[23]-Clause|ISC|MPL-2\.0|CC-BY(-SA)?-4\.0|CC0-1\.0|GPL-3\.0|LGPL-3\.0)", c) for c in cells):
            rep.add("ERROR", f"{p}:{i}", "third party: no exact SPDX license id in the row")


def check_profile_tighten(rep):
    """Every profile of profiles/ only tightens the template (CONTRACT section 2); the tool does the comparing."""
    template = os.path.join(ROOT, "profiles", "_template", "profile.md")
    tool = os.path.join(ROOT, "tools", "profile-tighten.py")
    if not (os.path.isfile(template) and os.path.isfile(tool)):
        return
    for name in sorted(os.listdir(os.path.join(ROOT, "profiles"))):
        prof = os.path.join(ROOT, "profiles", name, "profile.md")
        if name == "_template" or not os.path.isfile(prof):
            continue
        r = subprocess.run([sys.executable, "-I", tool, template, prof], capture_output=True, text=True)
        if r.returncode == 1:
            for line in r.stdout.splitlines():
                rep.add("ERROR", prof, f"CONTRACT section 2: {line}")
        elif r.returncode != 0:
            rep.add("WARN", prof, f"profile-tighten could not run: {r.stderr.strip()}")


# ---- profile fields (CONTRACT.md section 2) ------------------------------------------------------
# `section.key` that looks like a profile field and is a field of another file.
NOT_PROFILE = {"review.seats": "cell of install/stages.yaml", "review.other_family": "cell of install/stages.yaml",
               "limits.memory": "Kubernetes resource"}
FILE_EXT = {"md", "json", "jsonl", "yaml", "yml", "py", "sh", "mjs", "cjs", "js", "ts", "csv", "txt", "html", "png",
            "toml", "xml", "log", "patch"}
FIELD = re.compile(r"(?<![\w./$-])([a-z][a-z_]*)((?:\.[A-Za-z][A-Za-z_]*)+)(?![\w(/-]|\.\w)")
NEAR_PROFILE = (re.compile(r"\bprofile\b[^`.\n]{0,20}`([a-z_]+(?:\.[a-z_]+)+)`"),
                re.compile(r"`([a-z_]+(?:\.[a-z_]+)+)`[^`.\n]{0,20}\bprofile\b"))
SECTION_LIST = re.compile(r"`([a-z_]+)`: ")
PROFILE_ITEM = re.compile(r"^\d+\. (?:Project profile\b|Profile[,:])")
CODE_READ = (re.compile(r"""\bval\(p, (['"])(\w+)\1, (['"])(\w+)\3"""),
             re.compile(r"""\bprofile_value\([\w.]+, (['"])(\w+)\.(\w+)\1"""))


def md_items(lines):
    """(first line number, text) of each paragraph or list item, prose only."""
    start, buf = 0, []
    for i, (line, state, _) in enumerate(fenced_lines(lines), 1):
        new = re.match(r"\s*(?:[-*]|\d+\.) |\||#", line)
        if buf and (state != "prose" or not line.strip() or new):
            yield start, "\n".join(buf)
            buf = []
        if state == "prose" and line.strip():
            start, buf = (start, buf) if buf else (i, [])
            buf.append(line)
    if buf:
        yield start, "\n".join(buf)


def profile_reads(root, sections):
    """(path, line, field) of every profile field that core/, adapters/, START.md or a script reads, and
    (path, line) of every "Project profile:" input that names none."""
    reads, vague, files = [], [], [os.path.join(root, "START.md")]
    for top in ("core", "adapters", "tools"):
        for dirpath, dirnames, filenames in os.walk(os.path.join(root, top)):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and d != "tests"]
            files += [os.path.join(dirpath, f) for f in sorted(filenames)]
    for p in files:
        if not os.path.isfile(p) or os.path.basename(p) in ("lint-skills.py", "test-profile-tighten.py"):
            continue
        if p.endswith(".py"):
            for i, line in enumerate(open(p, encoding="utf-8"), 1):
                for rx in CODE_READ:
                    reads += [(p, i, ".".join(g for g in m.groups() if g not in "'\"")) for m in rx.finditer(line)]
        if not p.endswith(".md"):
            continue
        lines = open(p, encoding="utf-8").read().splitlines()
        for i, (line, state, _) in enumerate(fenced_lines(lines), 1):
            if state == "code":
                reads += [(p, i, m.group(0)) for m in FIELD.finditer(line) if m.group(1) in sections
                          and (m.group(0).rsplit(".", 1)[-1] not in FILE_EXT
                               or m.group(0).split(".")[1] in (sections.get(m.group(1)) or {}))]
        for start, text in md_items(lines):
            found = []
            for s in SPAN.finditer(text):
                found += [(s.start(1) + m.start(), m.group(0)) for m in FIELD.finditer(s.group(1))
                          if m.group(1) in sections]
                if s.group(1) in sections and not isinstance(sections[s.group(1)], dict):
                    found.append((s.start(1), s.group(1)))
            for rx in NEAR_PROFILE:
                found += [(m.start(1), m.group(1)) for m in rx.finditer(text) if m.group(1).split(".")[0] not in sections]
            for m in SECTION_LIST.finditer(text):
                if isinstance(sections.get(m.group(1)), dict):
                    tail = re.split(r"\.\s", text[m.end():] + " ", maxsplit=1)[0]
                    found += [(m.end() + k.start(1), f"{m.group(1)}.{k.group(1)}")
                              for k in re.finditer(r"`([a-z_]+)`", tail) if k.group(1) not in sections]
            found = [(at, f) for at, f in found if f not in NOT_PROFILE
                     and (f.rsplit(".", 1)[-1] not in FILE_EXT or f.split(".")[1] in (sections.get(f.split(".")[0]) or {}))]
            reads += [(p, start + text.count("\n", 0, at), f) for at, f in found]
            if PROFILE_ITEM.match(text) and not found:
                vague.append((p, start))
    return reads, vague


def check_profile_fields(rep, root=None):
    """CONTRACT section 2: every profile field a skill, reference or script reads exists in
    profiles/_template/profile.md, every field of the template is read by one of them, a "Project
    profile:" input names its fields, and no other profile of profiles/ holds a field outside the
    template. A field is written `section.key`; a section named alone reads none of its keys."""
    root = root or ROOT
    folder = os.path.join(root, "profiles")
    template = os.path.join(folder, "_template", "profile.md")
    try:
        import yaml
    except ImportError:
        rep.add("WARN", template, "profile fields: not checked, PyYAML is not installed")
        return

    def load(path):
        m = re.search(r"```yaml\n(.*?)\n```", open(path, encoding="utf-8").read(), re.S)
        data = yaml.safe_load(m.group(1)) if m else None
        if not isinstance(data, dict):
            raise ValueError("no ```yaml block with a mapping")
        return data

    def known(field):
        node = offered
        for part in field.split("."):
            if node == {}:
                return True  # a free map: the house names its keys
            if not isinstance(node, dict) or part not in node:
                return False
            node = node[part]
        return True

    try:
        offered = load(template)
    except (OSError, ValueError, yaml.YAMLError) as e:
        rep.add("ERROR", template, f"profile fields: cannot read the template: {' '.join(str(e).split())}")
        return
    reads, vague = profile_reads(root, offered)
    for p, i, field in sorted(set(reads)):
        if not known(field):
            rep.add("ERROR", f"{p}:{i}", f"profile fields: reads {field}, which profiles/_template/profile.md does "
                    "not offer (use a field it has, or write the default and \"ask once\")")
    for p, i in vague:
        rep.add("ERROR", f"{p}:{i}", "profile fields: this input names no field; write each one as `section.key`")
    seen = {".".join(f.split(".")[:2]) for _, _, f in reads}
    for section, keys in offered.items():
        for f in ([f"{section}.{k}" for k in keys] if isinstance(keys, dict) else [section]):
            if f not in seen:
                rep.add("ERROR", template, f"profile fields: offers {f}, which no skill, reference or script reads "
                        "(remove it, or name it where it is used)")
    for name in sorted(os.listdir(folder)):
        for base in ("profile.md", "minimal.md"):
            p = os.path.join(folder, name, base)
            if p == template or not os.path.isfile(p):
                continue
            try:
                data = load(p)
            except (ValueError, yaml.YAMLError) as e:
                rep.add("ERROR", p, f"profile fields: cannot read it: {' '.join(str(e).split())}")
                continue
            for section, keys in data.items():
                for f in ([f"{section}.{k}" for k in keys] if isinstance(keys, dict) else [section]):
                    if not known(f):
                        rep.add("ERROR", p, f"profile fields: {f} is not in profiles/_template/profile.md")


def check_translations(rep):
    """README.pt-BR.md and CONTRACT.pt-BR.md mirror the English file: same headings, code blocks and table rows."""
    adoption = sorted(os.path.relpath(p, ROOT) for p in glob.glob(os.path.join(ROOT, "docs", "adoption", "*.md"))
                      if not p.endswith(".pt-BR.md"))
    for en in adoption:
        if not os.path.isfile(os.path.join(ROOT, en[:-3] + ".pt-BR.md")):
            rep.add("ERROR", en, "an adoption guide needs its translation " + os.path.basename(en[:-3]) + ".pt-BR.md")
    for en, pt in (("README.md", "README.pt-BR.md"), ("CONTRACT.md", "CONTRACT.pt-BR.md"),
                   ("docs/TEAM-GUIDE.md", "docs/TEAM-GUIDE.pt-BR.md"),
                   *((en, en[:-3] + ".pt-BR.md") for en in adoption)):
        pe, pp = os.path.join(ROOT, en), os.path.join(ROOT, pt)
        if not (os.path.isfile(pe) and os.path.isfile(pp)):
            continue
        h2 = lambda path: len(re.findall(r"^## ", open(path, encoding="utf-8").read(), re.M))
        if h2(pe) != h2(pp):
            rep.add("ERROR", pp, f"translation has {h2(pp)} '##' sections, the English source {en} has {h2(pe)}")
        def shape(path):
            text = open(path, encoding="utf-8").read()
            lines = list(fenced_lines(text.splitlines()))
            prose = [line for line, state, _ in lines if state == "prose"]
            return (sum(bool(re.match(r"^#{2,3} ", line)) for line in prose),
                    sum(state == "open" for _, state, _ in lines),
                    sum(line.startswith("|") for line in prose))
        se, sp = shape(pe), shape(pp)
        if se != sp:
            rep.add("ERROR", pp, f"translation differs from {en} (headings, code blocks, table rows): {sp} vs {se}")


LINK = re.compile(r"(?<!\!)\[[^\]]*\]\(([^)\s]+?)(?:\s+\"[^\"]*\")?\)")


def check_links(rep):
    """Every relative link to a .md file in core/, adapters/, docs/, templates/, profiles/ and the root resolves in the repository."""
    for p, rel in repo_files():
        if not rel.endswith(".md") or rel.startswith(("evals/", ".git/")):
            continue
        if "/" in rel and rel.split("/")[0] not in ("core", "adapters", "docs", "templates", "profiles"):
            continue
        with open(p, encoding="utf-8") as f:
            for i, (line, state, _) in enumerate(fenced_lines(f), 1):
                if state != "prose":
                    continue
                for m in LINK.finditer(re.sub(r"`[^`]*`", "", line)):
                    target = m.group(1).split("#", 1)[0]
                    if not target.endswith(".md") or re.match(r"^[a-z][a-z0-9+.-]*:", target):
                        continue
                    if not os.path.isfile(os.path.normpath(os.path.join(os.path.dirname(p), target))):
                        rep.add("ERROR", f"{rel}:{i}", f"relative link does not resolve in the repository: {target}")


COUNT_FILES = ("README.md", "README.pt-BR.md", "START.md", "AGENTS.md", "CONTRACT.md", "CONTRACT.pt-BR.md",
               "docs/TEAM-GUIDE.md", "docs/TEAM-GUIDE.pt-BR.md")
FAMILY_LINE = re.compile(r"(\d+) skills (?:in|em) (\d+) (?:families|famílias): ((?:[a-z]+ \d+(?:, )?)+)")


def core_families():
    fams = {}
    core = os.path.join(ROOT, "core")
    for fam in sorted(os.listdir(core)) if os.path.isdir(core) else []:
        d = os.path.join(core, fam)
        if os.path.isdir(d):
            n = [x for x in sorted(os.listdir(d)) if os.path.isfile(os.path.join(d, x, "SKILL.md"))]
            if n:
                fams[fam] = n
    return fams


def check_counts(rep):
    """The skill count and the family tree in the docs match core/, and categories.json lists every core skill."""
    fams = core_families()
    total = sum(len(v) for v in fams.values())
    want = {k: len(v) for k, v in fams.items()}
    for rel in COUNT_FILES:
        p = os.path.join(ROOT, rel)
        if not os.path.isfile(p):
            continue
        text = open(p, encoding="utf-8").read()
        lines = FAMILY_LINE.findall(text)
        if not lines:
            rep.add("ERROR", rel, f"counts: no family line ('{total} skills in {len(want)} families: "
                    + ", ".join(f"{k} {v}" for k, v in want.items()) + "')")
        for n, f, body in lines:
            got = {k: int(v) for k, v in re.findall(r"([a-z]+) (\d+)", body)}
            if int(n) != total or int(f) != len(want) or got != want:
                rep.add("ERROR", rel, f"counts: family line says {n} skills in {f} families {got}; core has "
                        f"{total} in {len(want)} {want}")
        for i, line in enumerate(text.splitlines(), 1):
            for m in re.finditer(r"\b(\d+) (?:core )?skills\b", line):
                if int(m.group(1)) != total:
                    rep.add("ERROR", f"{rel}:{i}", f"counts: says {m.group(1)} skills; core has {total}")
    cat = os.path.join(ROOT, "tools", "categories.json")
    if os.path.isfile(cat):
        try:
            listed = [x for v in json.load(open(cat, encoding="utf-8")).values() for x in v.get("skills", [])]
        except (ValueError, AttributeError):
            rep.add("ERROR", "tools/categories.json", "counts: not a JSON object of {desc, skills}")
            return
        names = {x for v in fams.values() for x in v}
        dup = sorted({x for x in listed if listed.count(x) > 1})
        if dup or set(listed) != names:
            rep.add("ERROR", "tools/categories.json", f"counts: missing {sorted(names - set(listed))}, unknown "
                    f"{sorted(set(listed) - names)}, duplicated {dup}")


def check_steps(rep):
    """Every core SKILL.md numbers sections as `## Step N.` with whole numbers in order."""
    for d in find_skills(os.path.join(ROOT, "core")):
        p = os.path.join(d, "SKILL.md")
        nums = []
        for i, line in enumerate(open(p, encoding="utf-8"), 1):
            if re.match(r"^## \d", line) or re.match(r"^## Step \d+[a-z]", line):
                rep.add("ERROR", f"{p}:{i}", "steps: use '## Step N.' with a whole number (no 4b, no bare '## 5.')")
            m = re.match(r"^## Step (\d+)\. ", line)
            if m:
                nums.append(int(m.group(1)))
        if nums and nums != list(range(nums[0], nums[0] + len(nums))):
            rep.add("ERROR", p, f"steps: numbers not consecutive: {nums}")


def ship_item_names(root=None):
    """Names of the items of `ship` Step 1 (`N. Name: ...`), in order."""
    p = os.path.join(root or ROOT, "core", "workflow", "ship", "SKILL.md")
    text = open(p, encoding="utf-8").read()
    step = text.split("## Step 1.", 1)[1].split("\n## ", 1)[0]
    return [m.group(1) for m in re.finditer(r"^\d+\. ([A-Z][^:`]*):", step, re.M)]


SHIP_NUM = re.compile(r"`?ship`? Step 1,? items? \d")
SHIP_NUM_WRAPPED = re.compile(r"`ship`\s+Step\s+1,?\s+items?\s+\d")   # the citation broken over two lines
SHIP_NAME = re.compile(r"`ship` Step 1 \"([^\"]+)\"")


def check_ship_items(rep, root=None):
    """`ship` Step 1 items are cited by name: a number breaks without a warning when the list is
    reordered, and a name must be one of the items."""
    root = root or ROOT
    names = set(ship_item_names(root))
    files = ([f for f, _ in repo_files()] if root == ROOT
             else [os.path.join(dp, f) for dp, _, fs in os.walk(root) for f in fs])
    for p in files:   # records of past runs keep the numbers of their day
        if not p.endswith(".md") or os.path.basename(p) in ("CHANGELOG.md", "BEHAVIOR-LOG.md", "RESULTS.md", "BEHAVIOR.md"):
            continue
        in_ship = "/core/workflow/ship/" in p.replace(os.sep, "/")
        text = open(p, encoding="utf-8", errors="replace").read()
        lines = text.split("\n")
        wrapped = {text.count("\n", 0, m.end()) + 1 for m in SHIP_NUM_WRAPPED.finditer(text) if "\n" in m.group(0)}
        for i, line in enumerate(lines, 1):
            # "item N" in the sentence that cites `ship` Step 1 (that line and the two after it)
            near = any("`ship` Step 1" in x for x in lines[max(0, i - 3):i])
            if (i in wrapped or SHIP_NUM.search(line) or (in_ship and re.search(r"\bStep 1,? items? \d", line))
                    or (near and re.search(r"\bitems? \d", line))):
                rep.add("ERROR", f"{p}:{i}", "ship items: cite `ship` Step 1 items by name (\"Finish line\"), not by number")
            cited = [m.group(1) for m in SHIP_NAME.finditer(line)]
            # a capitalized quoted name in the same paragraph, up to 2 lines after the citation (blank
            # line, list item or table row ends it) is an item name too: "Matrix ready" becomes ...
            for back in range(0, 3):
                j = i - 1 - back
                if j < 0 or (back and (not lines[j + 1].strip() or re.match(r"\s*(\||- |\d+\. )", lines[j + 1]))):
                    break
                if "`ship` Step 1" in lines[j]:
                    tail = line.split("`ship` Step 1", 1)[1] if back == 0 else line
                    cited += [m.group(1) for m in re.finditer(r'"([A-Z][^"]*)"', tail) if m.group(1) not in cited]
                    break
            for name in cited:
                if name not in names:
                    rep.add("ERROR", f"{p}:{i}", f"ship items: \"{name}\" is not an item of `ship` Step 1 {sorted(names)}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", default=",".join(LAYERS), help="comma separated layers")
    ap.add_argument("--path", action="append", default=[], help="external folder with skills (private profile)")
    ap.add_argument("--strict", action="store_true", help="warnings also fail")
    ap.add_argument("--quiet", action="store_true", help="only the summary and the errors")
    a = ap.parse_args(argv)
    rep = Report()
    bad_terms = []
    terms, terms_path = load_terms(bad_terms)
    if terms is None:
        print(f"note: no private terms list at {terms_path}; heuristics H1 to H6 still run")
    for n, err in bad_terms:
        rep.add("ERROR", f"{terms_path}:{n}", f"H7: not a valid regex ({err}); fix the line or the term is not checked")
    layers = [x.strip() for x in a.only.split(",") if x.strip()]
    skills = []
    for layer in layers:
        base = os.path.join(ROOT, layer)
        if layer == "tools":
            check_tools(rep)
        elif os.path.isdir(base):
            skills += find_skills(base)
    if "adapters" in layers:
        check_adapters_text(rep, terms)
    for extra in a.path:
        skills += find_skills(os.path.abspath(extra))
    for s in skills:
        check_skill(rep, s, terms)
    if "repo" in layers:
        check_repo_hygiene(rep, terms)
        check_ids(rep)
        check_third_party(rep)
        check_profile_tighten(rep)
        check_profile_fields(rep)
        check_templates(rep)
        check_translations(rep)
        check_links(rep)
        check_steps(rep)
        check_ship_items(rep)
        check_counts(rep)
    for level, path, msg in rep.items:
        if a.quiet and level != "ERROR":
            continue
        print(f"{level} {path}: {msg}")
    errs, warns = len(rep.errors()), len(rep.warnings())
    print(f"lint-skills: {len(skills)} skills, {errs} errors, {warns} warnings")
    return 1 if errs or (a.strict and warns) else 0


if __name__ == "__main__":
    sys.exit(main())
