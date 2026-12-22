#!/usr/bin/env python3
"""Our own measure of the house style when Vale is not installed (clear-writing Step 7).

Usage: text_check.py <file.md> [<file.md> ...] [--max-sentence-words N] [--max-paragraph-sentences N]
                     [--terms FILE] [--forbid WORD ...] [--no-vale]

Rule names are the names of templates/vale/House/*.yml (dash, long-sentence, many-ideas, passive, hedge,
vague-word, no-measure, ai-tell, ai-tell-layout, ai-mark, bare-ref, result-late, term-drift), with the same
level (error or warning). Three rules exist only here: long-paragraph, unexplained-acronym, forbidden-word.
English and Portuguese in one run. Code (fenced and inline) and front matter are never read.

With `vale` on the PATH, Vale runs the shared rules (its output is shown as it is; --terms and --max-sentence-words are
written into a temporary copy of the style) and this script adds the three rules Vale does not have. A file Vale does not
read (not .md or .txt) is measured here with every rule. `--no-vale` forces the own measure. Output: file:line:col  level  message  House.rule.
Exit 0 no error (warnings may exist), 1 an error, 2 usage or unreadable file.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

class Once(argparse.Action):
    """An option given twice is a usage error, never a silent "the last one wins"."""

    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, "_seen_" + self.dest, False):
            parser.error(f"{option_string} given more than once; pass one value")
        if isinstance(values, float) and (values != values or values in (float("inf"), float("-inf"))):
            parser.error(f"{option_string} must be a finite number, got {values}")
        setattr(namespace, "_seen_" + self.dest, True)
        setattr(namespace, self.dest, values)


class OnceParser(argparse.ArgumentParser):
    """ArgumentParser whose value options (action store) each accept one occurrence."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.register("action", None, Once)
        self.register("action", "store", Once)


L = r"[^\W\d_]"          # a letter (Python re has no \p{L})
ERROR, WARNING = "error", "warning"
VALE_INI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates", "vale", "vale.ini")
DEFAULT_MAX_WORDS = 25
DEFAULT_MAX_PARAGRAPH = 5   # clear-writing Step 5: 5 sentences in a document (3 in a message: pass 3)

# Token rules: (name, level, message, scope, flags, patterns). Same patterns as templates/vale/House/*.yml.
TOKEN_RULES = [
    ("dash", ERROR, "dash: '{m}'; use a period, a comma or a colon", "raw", 0,
     [r"[\u2013\u2014]", rf"(?<={L}) - (?={L})"]),
    ("ai-mark", ERROR, "ai-mark: '{m}'; no mark of a tool in delivered text", "raw", re.I,
     [r"co-authored-by:", r"generated (with|by) (an? )?(ai|agent|assistant|\[)",
      r"(?m)^[^\w\n]*generated (with|by) (?-i:[A-ZÀ-ÖØ-Þ])",
      r"(gerado|escrito) (com|por) (ia|intelig[êe]ncia artificial)\b"]),
    ("bare-ref", ERROR, "bare-ref: '{m}'; use the full URL", "text", 0,
     [r"(?<![\w/#&])#\d+\b", r"\b(PR|MR|issue) \d+\b(?!\.\d)"]),
    ("ai-tell", ERROR, "ai-tell: '{m}'; say the fact with its number (references/ai-tells.md)", "text", re.I,
     [r"\b(robust|seamless(ly)?|comprehensive|leverag(e|es|ed|ing)|crucial|pivotal|cutting-edge|holistic)\b",
      r"\b(robust[oa]s?|abrangentes?|cruciais|alavanc(ar|a|ou|ando)|sinergias?|disruptiv[oa]s?|primordia(l|is)|incr[íi]ve(l|is)|excelentes?)\b",
      r"\b(great|good) question\b", r"\b(boa|[óo]tima) pergunta\b", r"\bsegue(m)? abaixo\b",
      r"\b(let me explain|here's (a|the) (summary|overview|breakdown))\b", r"\bvou explicar\b",
      r"\bin (summary|conclusion)\b", r"\bem (resumo|conclus[ãa]o)\b",
      r"\b(hope this helps|feel free to)\b", r"\b(fico|estou) [àa] disposi[çc][ãa]o\b", r"\bqualquer d[úu]vida\b",
      r"\b(ensures|guarantees) a (better|smooth|great)\b", r"\bgarante uma (melhor )?experi[êe]ncia\b",
      r"\bnot only\b[^.!?]{1,80}\bbut\b", r"\bn[ãa]o (s[óo]|apenas|somente)\b[^.!?]{1,80}\bmas\b",
      r"\b(100% (tested|testad[oa])|fully tested|zero bugs)\b", r"\b(as requested|reviewed by an agent)\b",
      r"\b(conforme solicitado|revisado por (um )?agente)\b"]),
    ("hedge", WARNING, "hedge: '{m}'; state the fact with its evidence, or the test that settles it", "text", re.I,
     [r"\b(i think|i guess|maybe|perhaps|possibly|probably maybe|it seems|kind of|sort of)\b",
      r"\b(acho que|talvez|possivelmente|parece que|quem sabe)\b"]),
    ("vague-word", WARNING, "vague-word: '{m}'; give the number, the name or the date", "text", re.I,
     [r"\b(some|several|many|various) (users|errors|files|times|cases|clients|customers|people)\b",
      r"\b(soon|asap|properly|very (slow|fast|large|small))\b",
      r"\b(algun|alguma|v[áa]ri[oa]|muit[oa]|divers[oa])s (usu[áa]rios|erros|arquivos|vezes|casos|clientes|pessoas)\b",
      r"\b(em breve|adequadamente|muito (lent|r[áa]pid|grande|pequen)[oae]?s?)\b"]),
    ("no-measure", WARNING, "no-measure: '{m}'; give the number before and after, or drop the comparison", "text", re.I,
     [r"\b(faster|slower|lighter|quicker|more (efficient|performant|stable))\b(?![^.!?]*(?!100%)\b\d)",
      r"\bmais (r[áa]pid[oa]|lent[oa]|leve|eficiente|est[áa]vel|perform[áa]tic[oa])s?\b(?![^.!?]*(?!100%)\b\d)"]),
    ("passive", WARNING, "passive: '{m}'; name who acts", "text", re.I,
     [r"\b(was|were|been|being|is|are) (\w+ly )?(\w{3,}ed|done|made|sent|built|written|found|broken|given|taken|shown|run)\b(?! to)",
      rf"\b(foi|foram|será|serão|sendo) ({L}{{3,}}(ad|id)[oa]s?|feit[oa]s?|abert[oa]s?|escrit[oa]s?)\b"]),
    ("result-late", WARNING, "result-late: the paragraph opens with '{m}'; open with what happened, changed or is needed", "paragraph", re.I,
     [r"^(as you know|as discussed|following (our|up)|regarding|just wanted to)\b",
      r"^(conforme|gostaria de|como (voc[êe] sabe|combinado|falamos)|seguindo o que|a respeito d[aeo])\b"]),
]
NAMES = {r[0] for r in TOKEN_RULES} | {"ai-tell-layout", "long-sentence", "many-ideas", "term-drift"}
SCRIPT_ONLY = {"long-paragraph", "unexplained-acronym", "forbidden-word"}
JOINERS = re.compile(r"\b(and|but|because|e|mas|porque)\b", re.I)
WORD = re.compile(r"[^\W_][^\s]*")
URL = re.compile(r"https?://\S+")
ACRONYM = re.compile(r"(?<![\w/.#-])[A-Z]{2,6}s?(?![\w/-])")
# Acronyms every technical reader at work knows: measured on the good texts of the repository (clear-writing/tests).
KNOWN = set("""PR PRs API APIs URL URLs CI CD ID IDs OK HTTP HTTPS JSON SQL CSS HTML CPU GPU RAM UI UX QA SLO SLA CLI SDK PDF SHA
TLS SSL DNS SSH TCP UDP IP JWT CSV XML YAML AWS GCP VM OS UTC README TODO FAQ MCP LLM AI IA MD ASCII UTF USB LTS CRUD REST
RPC SMTP IMAP OAuth SSO MFA CVE CVSS CWE TDD BDD ADR RFC DOM SPA SSR PNG JPG SVG GIT NPM PIP JS TS PM BR EN PT USD BRL
RGB LGPD GDPR PII CORS CSRF XSS SSRF SQLi CLI GUI IDE ISO IEC ASD STE ETA FIFO LIFO DB DBA SaaS VPN LAN WAN
CPF CNPJ PIX RH TI RG CEP SP RJ MG RS PR SC BA PE CE DF GO ES PA AM MT MS KB MB GB TB HEAD GET POST PUT PATCH DELETE TRUE FALSE NULL NONE""".split())
# Capitals for emphasis or a label, not an acronym (measured on the repository docs: ONE, EACH, BOTH, WHY, WARN).
EMPHASIS = set("""ONE EACH BOTH OLD NEW WHY WARN SET UNSET NOT AND OR ALL ANY NEVER ALWAYS NOTE DONE FAIL PASS STOP WAIT SKIP BLOCKED
SUPPORTED UNSUPPORTED RULE CONTRADICTED BEFORE AFTER TEXT DRAFT READY MUST SHALL USE BLOCK REVIEW RED EVERY BASE WITH THE
SKILL REAL ONCE FIRST ERROR WHAT WELL VALID TYPE THIS THAT TABLE START SIGNED SAME NAME MEDIUM IT IS INDEX HOW HIGH FIX EXACT
DESIGN DATA CREATE COLUMN BY ADDS ADD ACTIVE US ALTER INFO RENAME REQ UM UMA SIM NAO TODO TODA TODOS NUNCA SEMPRE SO OU""".split())


def is_symbol_other(ch):
    return unicodedata.category(ch) == "So" and not (0x00A0 <= ord(ch) <= 0x25FF)


def blank(m):
    return re.sub(r"[^\n]", " ", m.group(0))


def strip_code(text):
    """Front matter, fenced code and inline code become spaces: line and column numbers stay true."""
    text = re.sub(r"\A---\n.*?\n---\n", blank, text, flags=re.S)
    text = re.sub(r"^[ \t>]*(?:(?:[-*+]|\d+[.)])[ \t]+)?(```+|~~~+).*?^[ \t>]*(?:(?:[-*+]|\d+[.)])[ \t]+)?\1[^\n]*$", blank, text, flags=re.S | re.M)   # also inside a list item
    text = re.sub(r"`[^`\n]*`", blank, text)
    return re.sub(r"<[^<>\n]{1,80}>", blank, text)   # a slot of a mold: <full URL of the PR>


def position(text, offset):
    line = text.count("\n", 0, offset) + 1
    return line, offset - (text.rfind("\n", 0, offset) + 1) + 1


def paragraphs(text):
    """(offset, text) of each prose paragraph or list item: no table row, no heading, no rule line."""
    out, cur, off = [], [], 0
    pos = 0

    def flush():
        nonlocal cur
        if cur:
            out.append((cur[0][0], " ".join(t for _, t in cur)))
        cur = []
    for line in text.split("\n"):
        s = line.strip()
        start = pos + (len(line) - len(line.lstrip()))
        pos += len(line) + 1
        if not s or s.startswith("|") or s.startswith("#") or re.fullmatch(r"[-*_=]{3,}", s) or s.startswith("<!--"):
            flush()
            continue
        item = re.match(r"([-*+]|\d+[.)])\s+(.*)", s)
        if re.match(rf"{L}[\w ]{{0,35}}:\s", s) and not item:   # a field line ("Tested: ...") is its own unit
            flush()
        if item:
            flush()
            cur.append((start + (len(s) - len(item.group(2))), item.group(2)))
            continue
        cur.append((start, s))
    flush()
    return out


def sentences(par):
    return [x.strip() for x in re.split(r"(?<=[.!?])\s+", URL.sub("u", par)) if x.strip()]


def where(clean, off, sentence):
    """Offset in the text of a sentence of the paragraph that starts at `off` (its first words, any whitespace between)."""
    words = [re.escape(w) for w in sentence.split()[:4]]
    m = re.compile(r"\s+".join(words)).search(clean, off) if words else None
    return m.start() if m else off


def check(path, text, max_words, max_par, terms, forbid, only=None):
    """Findings (line, col, level, message, rule) of one text; `only` limits the rules to run."""
    raw, clean, found = text, strip_code(text), []

    def want(rule):
        return only is None or rule in only

    def add(offset, level, msg, rule):
        found.append((*position(raw, offset), level, msg, rule))
    for name, level, msg, scope, flags, pats in TOKEN_RULES:
        if not want(name):
            continue
        if scope == "paragraph":
            for off, par in paragraphs(clean):
                for pat in pats:
                    m = re.search(pat, par, flags)
                    if m:
                        add(off + m.start(), level, msg.format(m=m.group(0)), name)
            continue
        for pat in pats:
            for m in re.finditer(pat, clean, flags):
                add(m.start(), level, msg.format(m=m.group(0)), name)
    if want("ai-tell-layout"):
        for m in re.finditer(r"[\u201C\u201D\u2018\u2019]", clean):
            add(m.start(), ERROR, f"ai-tell: '{m.group(0)}'; straight quotes, no decorative emoji", "ai-tell-layout")
        for i, ch in enumerate(clean):
            if is_symbol_other(ch):
                add(i, ERROR, f"ai-tell: '{ch}'; straight quotes, no decorative emoji", "ai-tell-layout")
    for off, par in paragraphs(clean):
        sents = sentences(par)
        if want("long-sentence"):
            for s in sents:
                n = len(WORD.findall(s))
                if n > max_words:
                    add(where(clean, off, s), ERROR, f"long-sentence: {n} words, more than {max_words}; split where a new subject or verb starts",
                        "long-sentence")
        if want("many-ideas"):
            for s in sents:
                if len(JOINERS.findall(s)) > 2:
                    add(where(clean, off, s), WARNING, "many-ideas: more than 2 joiners; one idea per sentence", "many-ideas")
        if want("long-paragraph") and len(sents) > max_par:
            add(off, WARNING, f"long-paragraph: {len(sents)} sentences, more than {max_par}; one topic per paragraph", "long-paragraph")
    if want("unexplained-acronym"):
        prose = "\n".join(p for _, p in paragraphs(clean))
        seen = set()
        for m in ACRONYM.finditer(prose):
            a = m.group(0).rstrip("s") if m.group(0).endswith("s") and m.group(0)[:-1] in KNOWN else m.group(0)
            if a in KNOWN or a in EMPHASIS or a in seen or re.fullmatch(r"[IVXLC]+", a):   # a roman numeral is no acronym
                continue
            seen.add(a)
            defined = re.search(rf"\({re.escape(a)}\)|\b{re.escape(a)}\s*\(|\b{re.escape(a)}\s+(means|stands for|significa|é a|é o)\b|{re.escape(a)}:", prose)
            if not defined:
                at = re.search(rf"(?<![\w/.#-]){re.escape(a)}\b", clean)
                add(at.start() if at else 0, WARNING, f"unexplained-acronym: '{a}'; write it out once, or define it in parentheses",
                    "unexplained-acronym")
    for w in forbid if want("forbidden-word") else []:
        for m in re.finditer(rf"(?<!\w){re.escape(w)}(?!\w)", clean, re.I):
            add(m.start(), ERROR, f"forbidden-word: '{m.group(0)}'; the profile bans it", "forbidden-word")
    for wrong, right in terms.items() if want("term-drift") else []:
        for m in re.finditer(rf"\b{re.escape(wrong)}\b", clean, re.I):
            add(m.start(), ERROR, f"term-drift: use '{right}' instead of '{m.group(0)}'", "term-drift")
    return sorted(set(found))


def read_terms(path):
    """Synonym -> canonical term, from either format the skill documents (references/rules.md and tools.md):
    a terms file, `term: synonym, synonym` per line (`#` comments), or the `swap:` block of a term-drift.yml,
    `synonym: term` per line. The yaml header (extends, message, level, ignorecase) names no term."""
    terms, swap = {}, False
    for raw in open(path, encoding="utf-8"):
        line = raw.split("#", 1)[0].rstrip()
        if re.match(r"^swap:\s*$", line):
            swap = True
            continue
        m = re.match(r"^\s*(\S[^:]*?)\s*:\s*(.+?)\s*$", line)
        if not m:
            continue
        if swap and raw[:1] in " \t":
            terms[m.group(1).strip("'\"")] = m.group(2).strip("'\"")
        elif not swap and not re.match(r"^(extends|message|level|ignorecase|scope|action)$", m.group(1)):
            for syn in m.group(2).split(","):
                if syn.strip():
                    terms[syn.strip()] = m.group(1)
    return terms


def vale_config(tmp, max_words, terms):
    """A copy of the house style for this run, with the profile values: long-sentence max and term-drift.yml
    (references/tools.md says how a project does it by hand). Returns the path of its vale.ini."""
    style = os.path.join(tmp, "House")
    shutil.copytree(os.path.join(os.path.dirname(VALE_INI), "House"), style)
    path = os.path.join(style, "long-sentence.yml")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    with open(path, "w", encoding="utf-8") as f:
        f.write(re.sub(r"(?m)^max: \d+", f"max: {max_words}", text))
    if terms:
        with open(os.path.join(style, "term-drift.yml"), "w", encoding="utf-8") as f:
            f.write("extends: substitution\nmessage: \"term-drift: use '%s' instead of '%s'\"\nlevel: error\nignorecase: true\nswap:\n"
                    + "".join(f"  {w}: {t}\n" for w, t in terms.items()))
    ini = os.path.join(tmp, "vale.ini")
    with open(ini, "w", encoding="utf-8") as f:
        f.write(f"StylesPath = {tmp}\nMinAlertLevel = suggestion\n\n[*.{{md,txt}}]\nBasedOnStyles = House\n")
    return ini


def main(argv=None):
    p = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="+")
    p.add_argument("--max-sentence-words", type=int, default=DEFAULT_MAX_WORDS)
    p.add_argument("--max-paragraph-sentences", type=int, default=DEFAULT_MAX_PARAGRAPH)
    p.add_argument("--terms", help="file of `synonym: canonical term` lines (the term-drift of the profile)")
    p.add_argument("--forbid", action="append", default=[])
    p.add_argument("--no-vale", action="store_true")
    a = p.parse_args(argv)
    terms = {}
    try:
        if a.terms:
            terms = read_terms(a.terms)
        texts = {f: open(f, encoding="utf-8").read() for f in a.files}
    except (OSError, UnicodeDecodeError) as e:
        print(f"text_check: cannot read: {getattr(e, 'strerror', None) or e}", file=sys.stderr)
        return 2
    vale = None if a.no_vale else shutil.which("vale")
    errors = warnings = 0
    code = 0
    own_all = list(texts)             # files measured by this script with every rule
    if vale:
        # Vale reads only what the config globs: .md and .txt. Any other file is measured here, never skipped.
        readable = [f for f in a.files if f.lower().endswith((".md", ".txt"))]
        own_all = [f for f in a.files if f not in readable]
        if readable:
            tmp = tempfile.mkdtemp(prefix="text-check-vale-")
            try:
                config = vale_config(tmp, a.max_sentence_words, terms)
                r = subprocess.run([vale, "--config", config, *readable], text=True)
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
            print("text_check: Vale ran the shared rules (house style, with your --terms and --max-sentence-words); "
                  "the own measure adds only: " + ", ".join(sorted(SCRIPT_ONLY)))
            code = r.returncode
            if code not in (0, 1):
                return code
        if own_all:
            print("text_check: Vale reads only .md and .txt; measured by this script, every rule: " + ", ".join(own_all))
    else:
        print("text_check: Vale is not installed: house style measured by this script (same rule names as Vale).")
    for f, text in texts.items():
        only = SCRIPT_ONLY if vale and f not in own_all else None
        for line, col, level, msg, rule in check(f, text, a.max_sentence_words, a.max_paragraph_sentences, terms, a.forbid, only):
            print(f"{f}:{line}:{col}  {level}  {msg}  House.{rule}")
            errors += level == ERROR
            warnings += level == WARNING
    print(f"text_check: {errors} error(s), {warnings} warning(s) in {len(texts)} file(s)")
    return 1 if errors or code == 1 else 0


if __name__ == "__main__":
    sys.exit(main())
