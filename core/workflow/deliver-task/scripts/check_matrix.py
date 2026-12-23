#!/usr/bin/env python3
"""Check a requirements matrix (deliver-task/references/requirements-matrix.md format).

Exit 0 when the matrix is structurally ready for the requested stage, 1 otherwise.

Usage:
  check_matrix.py <matrix.md> --stage spec    # before asking the owner to approve the spec
  check_matrix.py <matrix.md> --stage spec --money
                                              # money change: the double spend and replay rows are in
                                              # scope, have a State and name the test
  check_matrix.py <matrix.md> --stage code    # before the first commit
  check_matrix.py <matrix.md> --stage ship    # before the exit package
  check_matrix.py <matrix.md> --digest --spec <spec.md>
                                              # sha256:<12 hex> of the requirement rows and the spec
  check_matrix.py <matrix.md> --stage close --deliveries PATH [--incidents PATH]
                                              # at close: the ship checks, "Missed by internal review: N",
                                              # the task id in records.deliveries, and in records.incidents
                                              # when a row came from QA or after G2, or N > 0. With
                                              # `estimates.history` in the profile (or --history CSV), the real
                                              # time of the task is there (record_actual.py --check)
Options:
  --money                 the change moves money (slow lane): check the two required rows
  --g2-skipped            G2 was not selected: no spec approval line is required. Holds only when the
                          matrix reads `Risk: R0` or `R1`, its `Gates:` line does not list G2, and
                          --money is absent (money is R3); otherwise exit 1 (exit 2 with --money)
  --approval-label TEXT   label of the approval line (default "Spec approved by owner at")
  --base REV              read records.matrix_approval_line of the profile as REV has it, in the
                          order of deliver-task Step 0: REV:.agent/profile.md; the private profile
                          the installer linked at .agent outside the repository; the `## Profile`
                          section of REV:CLAUDE.md, then REV:AGENTS.md. Never the branch copy.
  --profile PATH          a profile file OUTSIDE the repository (a path inside it is exit 2: use --base)
  --spec FILE             the spec of G2; required by --digest and by stages code, ship and close
                          unless --g2-skipped or the written request is the spec. A written request frees the second OK
                          and nothing else: with Risk: R3, money or another system (D3) the file is required, with its
                          `External effect:` line and `## Writes` closed (writes_table.py of spec-bdd)
  --scan FILE             output of fast-lane/scripts/risk_scan.py on the commit checked out, with a written request:
                          when "size_only" is true, the discovery rows are not required
The written request of the owner is the spec when the matrix holds, in place of the approval line, its own line
"Request is the spec: src N sha256:<12 hex>", the line check_brief.py of task-intake reads: the hash of the text quoted
after "> src N, verbatim:", with the link and the author role "owner" in row N of "## Sources". Each row of
"## Request items" (# | Rule | Value | Proof) holds words of that text; every sentence of the text, title and prose too,
is quoted whole in a row or in "## Out of PR" with its reason; each REQ row names in Source its "request <item>", and in 'How
I prove' a test or a `command`. A row that a review or QA comment adds later starts its Source with "review" or "QA".
An item with no rule, value or proof is vague: it takes the spec and the owner OK.
Label precedence: --approval-label, --base or --profile, default. The approval is one own line (not
quoted, not a table row, not in a code block or comment):
"<label>: dd/mm hh:mm sha256:<12 hex>", the digest that --digest prints for the ID, Source (quote),
Requirement, Scenario(s) and How I prove columns plus the whole spec text. A change of those after
the OK makes the approval stale; Evidence and State move freely.
PATH of --deliveries and --incidents is a file or a folder (searched recursively for the task id, the
text before ':' in the first '# ' heading).
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys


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

DISCOVERY_IDS = [f"D{i}" for i in range(1, 12)]
DEFAULT_LABEL = "Spec approved by owner at"

MONEY_ROWS = (("double spend", re.compile(r"double[- ]spend|parallel spends?\b", re.I), "race"),
              ("replay", re.compile(r"\breplay|idempoten", re.I), "idempotency"))
NOT_DONE = re.compile(r"out[- ]of[- ]scope|not applicable|\bn/a\b|descoped|deferred|won'?t (do|fix)|"
                      r"fora do escopo|n[ãa]o se aplica|adiad[oa]", re.I)
# a named test: path::name, test_name, file.spec.ts, file.test.js, name_test.go, TestName; the bare word
# "test" names nothing
TEST_REF = re.compile(r"\S::\S|\btest_\w|\w\.(spec|test)\.\w|\w_test\.\w|\bTest[A-Z_]\w*")
# the test a proof names (to tell two rows that share one test): path::name up to ';' or '(', or a bare name
TEST_NAME = re.compile(r"[\w./-]+::[^;(|]+|[\w./-]+\.(?:spec|test)\.\w+|\btest_\w+|\w+_test\.\w+|\bTest[A-Z_]\w*")


def same_test(name):
    """One identity per test: './a/../tests/x.py::t' and 'tests/x.py::t' name the same test."""
    name = name.strip()
    path, sep, rest = name.partition("::")
    if "/" in path or sep or "." in path:
        path = os.path.normpath(path)
    return path + sep + rest.strip()


def money_row_gaps(text):
    """The two required money rows (double spend, replay) of a requirements matrix. A row counts only
    when it is in scope (no 'out of scope', 'not applicable', 'deferred'), its State is filled when the
    table has one, and it names the test that proves it: in 'How I prove' and 'Evidence' when the table
    has them, else anywhere in the row."""
    header, rows = None, []
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and cells[0].lower() == "id":
            header = [c.lower() for c in cells]
        elif cells and re.fullmatch(r"REQ-\d+", cells[0]):
            rows.append((cells, header))

    def problem(cells, head, kind):
        def col(name):
            if not head or name not in head:
                return None
            i = head.index(name)
            v = cells[i] if i < len(cells) else ""
            return "" if re.fullmatch(r"<[^>]*>", v) else v
        if NOT_DONE.search(" | ".join(cells[1:])):
            return "is out of scope or deferred; a money change keeps it in scope"
        state = col("state")
        if state is not None and not state:
            return "has no State"
        prove = col("how i prove")
        if prove is not None and not prove:
            return "has an empty 'How I prove'"
        where = " | ".join(v for v in (prove, col("evidence")) if v) if prove is not None else " | ".join(cells[1:])
        if not TEST_REF.search(where):
            return f"does not name the test (a {kind} test)"
        if not re.search(r"\bprobe\b[^|]*\b" + kind + r"\b", where, re.I):
            return f"does not name its probe (probe {kind} in G7)"
        return ""

    def tests_of(cells, head):
        prove = " | ".join(cells[i] for i, h in enumerate(head or []) if h in ("how i prove", "evidence")
                           and i < len(cells)) if head else " | ".join(cells[1:])
        return {same_test(t) for t in TEST_NAME.findall(prove)}

    def subject(cells, head):  # what the row is about: not the proof columns
        if not head:
            return cells[1] if len(cells) > 1 else ""
        skip = {"how i prove", "evidence", "state"}
        return " | ".join(v for i, v in enumerate(cells[1:], 1) if i >= len(head) or head[i] not in skip)

    gaps, usable = [], []
    for label, rx, kind in MONEY_ROWS:
        cands = [(c, h) for c, h in rows if rx.search(subject(c, h))]
        if not cands:
            gaps.append(f"no REQ row for {label} (a money change needs it)")
            continue
        why = [(c[0], problem(c, h, kind)) for c, h in cands]
        if all(w for _, w in why):
            gaps.append(f"REQ row for {label} not usable: " + "; ".join(f"{i} {w}" for i, w in why))
        usable.append({c[0]: tests_of(c, h) for c, h in cands if not problem(c, h, kind)})
    if not gaps and len(usable) == 2 and not any(x != y for x in usable[0] for y in usable[1]):
        gaps.append("double spend and replay need two REQ rows, each with its own test; "
                    f"one row ({', '.join(sorted(set(usable[0]) | set(usable[1])))}) cannot be both")
    elif not gaps and len(usable) == 2 and not any(
            x != y and not (usable[0][x] & usable[1][y]) for x in usable[0] for y in usable[1]):
        gaps.append("double spend and replay rows name the same test; each needs its own test and probe")
    return gaps


def label_from_text(text):
    """records.matrix_approval_line from a profile (.agent/profile.md or a ## Profile section)."""
    m = re.search(r"^\s*matrix_approval_line:\s*(\"([^\"]*)\"|'([^']*)'|([^#\n]*))", text, re.M)
    if not m:
        return None
    value = next((g for g in m.groups()[1:] if g is not None), "").strip()
    return value or None


def risks_of(text):
    """The filled `Risk: Rn` of the matrix; a template placeholder (`R0|R1|...`) is no risk."""
    return [m.group(1) for m in re.finditer(r"\bRisk:[ \t]*(R[0-3])\b(?![ \t]*\|)", text)]


def g2_skip_errors(text):
    """Why the matrix itself forbids skipping G2 (SKILL.md Step 2: G2 is skipped only at R0 and R1).
    The highest one wins."""
    risks = risks_of(text)
    errs = []
    if not risks:
        errs.append("--g2-skipped needs a filled 'Risk: R0' or 'Risk: R1' line in the matrix (none found)")
    elif max(risks) > "R1":
        errs.append(f"--g2-skipped with Risk {max(risks)}: G2 is skipped only at R0 or R1; "
                    "give --spec and the owner approval line")
    for line in text.splitlines():
        m = re.search(r"\bGates:(.*)", line)
        if m and re.search(r"\bG2\b", m.group(1)):
            errs.append("--g2-skipped but the Gates line lists G2: the plan of gates needs the spec approval")
            break
    return errs


def git_out(*args):
    r = subprocess.run(["git", *args], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def inside_worktree(path):
    top = git_out("rev-parse", "--show-toplevel")
    if not top:
        return False
    top, real = os.path.realpath(top.strip()), os.path.realpath(path)
    return real == top or real.startswith(top + os.sep)


def profile_section(text):
    """The `## Profile` section of a CLAUDE.md or AGENTS.md, or None."""
    m = re.search(r"^##[ \t]+Profile[ \t]*$(.*?)(?=^##[ \t]|\Z)", text, re.M | re.S)
    return m.group(1) if m else None


def profile_at_base(base):
    """(text, source) of the trusted profile, in the order of deliver-task Step 0: .agent/profile.md
    as the base has it; else, when the installer linked .agent to a private folder outside the
    repository, that file; else the `## Profile` section of the root CLAUDE.md, then AGENTS.md, as
    the base has them; else (None, why)."""
    if git_out("rev-parse", "-q", "--verify", base + "^{commit}") is None:
        raise ValueError(f"--base {base} is not a commit of this repository")
    text = git_out("show", f"{base}:.agent/profile.md")
    if text is not None:
        return text, f"{base}:.agent/profile.md"
    top = git_out("rev-parse", "--show-toplevel").strip()
    local = os.path.join(top, ".agent", "profile.md")
    if os.path.isfile(local) and not inside_worktree(local):
        return open(local, encoding="utf-8").read(), "private profile linked at .agent/profile.md"
    for name in ("CLAUDE.md", "AGENTS.md"):
        text = git_out("show", f"{base}:{name}")
        section = profile_section(text) if text is not None else None
        if section is not None:
            return section, f"{base}:{name} (## Profile)"
    return None, "no profile at the base"


def approval_label(a):
    if a.approval_label:
        return a.approval_label, "--approval-label"
    text, source = None, "default"
    if a.base:
        text, source = profile_at_base(a.base)
    elif a.profile:
        text, source = open(a.profile, encoding="utf-8").read(), a.profile
    v = label_from_text(text) if text else None
    return (v, source) if v else (DEFAULT_LABEL, "default")


def table_rows(text, header_first_cell):
    """Return rows (list of cells) of the first markdown table whose header starts with the cell."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.strip().startswith("|") and cells and cells[0] == header_first_cell:
            rows = []
            for nxt in lines[i + 2:]:
                if not nxt.strip().startswith("|"):
                    break
                rows.append([c.strip() for c in nxt.strip().strip("|").split("|")])
            return cells, rows
    return None, []


def contains(path, needle):
    """True when the file, or any text file under the folder, contains the needle."""
    paths = [path] if os.path.isfile(path) else [
        os.path.join(d, f) for d, _, fs in os.walk(path) for f in fs]
    for f in paths:
        try:
            if needle in open(f, encoding="utf-8", errors="ignore").read():
                return True
        except OSError:
            continue
    return False


def sibling_script(name):
    """A script of plan-and-execute, beside this skill as called (installed, any prefix) or in the repository."""
    for me in (os.path.abspath(__file__), os.path.realpath(__file__)):
        skill = os.path.dirname(os.path.dirname(me))
        prefix = os.path.basename(skill).removesuffix("deliver-task")
        script = os.path.join(os.path.dirname(skill), prefix + "plan-and-execute", "scripts", name)
        if os.path.isfile(script):
            return script
    return None


def real_time_errors(a, task):
    """The next estimate of the class learns from this delivery, so its real time is recorded before the close. The
    history is --history, else `estimates.history` of the trusted profile, read by the parser of estimate.py."""
    text = profile_at_base(a.base)[0] if a.base else open(a.profile, encoding="utf-8").read() if a.profile else ""
    script, reader = sibling_script("record_actual.py"), sibling_script("estimate.py")
    if not script or not reader:
        named = a.history or re.search(r"(?<!\w)history:\s*[\"']?[^\"'\s#]", text or "")
        return ["estimates.history is set and record_actual.py was not found: install plan-and-execute beside deliver-task"] if named else []
    spec = importlib.util.spec_from_file_location("estimate", reader)
    estimate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(estimate)
    path = a.history or estimate.text_value(text or "", "estimates.history")
    if not path or not task:
        if not (a.base or a.profile):
            print("note: the real time was not checked: pass --base, so the profile is read", file=sys.stderr)
        return []
    r = subprocess.run([sys.executable, "-I", script, "--check", "--history", path, "--id", task], capture_output=True, text=True)
    return [] if r.returncode == 0 else [(r.stdout or r.stderr).strip()]


def close_errors(text, req_rows, header, a):
    errs = []
    m = re.search(r"^#\s+([^:\n]+):", text, re.M)
    task = m.group(1).strip() if m else ""
    if not task:
        errs.append("no task id: the first heading must read '# <task id>: <title>'")
    mm = re.search(r"Missed by internal review:\s*(\d+)", text)
    if not mm:
        errs.append("'Missed by internal review: <N>' missing")
    missed = int(mm.group(1)) if mm else 0
    src = header.index("Source (quote)") if header and "Source (quote)" in header else 1
    from_qa = any(len(r) > src and re.match(r"(QA|.*after G2)", r[src], re.I) for r in req_rows)
    if not a.deliveries:
        errs.append("--deliveries <records.deliveries> is required at close")
    elif not os.path.exists(a.deliveries):
        errs.append(f"records.deliveries not found: {a.deliveries}")
    elif task and not contains(a.deliveries, task):
        errs.append(f"{task}: no estimated vs real line in {a.deliveries}")
    errs += real_time_errors(a, task)
    if from_qa or missed:
        why = "a row came from QA or after G2" if from_qa else f"{missed} defects missed by internal review"
        if not a.incidents or not os.path.exists(a.incidents):
            errs.append(f"{why}: --incidents <records.incidents> is required and must exist")
        elif task and not contains(a.incidents, task):
            errs.append(f"{why}: {task} has no line in {a.incidents}")
    return errs


SPEC_COLUMNS = ("ID", "Source (quote)", "Requirement", "Scenario(s)", "How I prove")


def spec_digest(header, req_rows, spec_text):
    """Digest of what the owner approved: the requirement columns and the whole spec text."""
    idx = {name: n for n, name in enumerate(header or [])}
    lines = ["\t".join(r[idx[c]] if c in idx and idx[c] < len(r) else "" for c in SPEC_COLUMNS) for r in req_rows]
    spec = hashlib.sha256(spec_text.replace("\r\n", "\n").encode("utf-8")).hexdigest()
    return "sha256:" + hashlib.sha256(("\n".join(lines) + "\nspec\t" + spec).encode("utf-8")).hexdigest()[:12]


def own_lines(text, rx):
    """Matches of rx on the document's own lines: not quoted, not a table row, not inside a fenced or
    indented code block (4 spaces or a tab) or an HTML comment."""
    found, fence, comment = [], None, False
    for line in text.splitlines():
        s = line.strip()
        if comment:
            comment = "-->" not in s
            continue
        if fence:
            fence = None if s.startswith(fence) else fence
            continue
        if s.startswith("```") or s.startswith("~~~"):
            fence = s[:3]
            continue
        if s.startswith("<!--"):
            comment = "-->" not in s[4:]
            continue
        m = rx.match(line)
        if m:
            found.append(m)
    return found


def approval(text, label):
    """(time, digest, count) of the approval line. count > 1 is an error of the caller (which OK counts?)."""
    found = own_lines(text, re.compile(
        r"^ {0,3}" + re.escape(label) + r"[ \t]*:?[ \t]*(\d{2}/\d{2}[ \t]+\d{2}:\d{2})\b([^\n]*)$"))
    if not found:
        return None, None, 0
    m = found[0]
    d = re.search(r"sha256:[0-9a-f]{12}\b", m.group(2))
    return m.group(1), d.group(0) if d else None, len(found)


REQUEST_LINE = re.compile(r"^ {0,3}Request is the spec:(.*)$")
LOOSE = 2   # words in a row that may stay out of a quote: "proven by"
VAGUE = re.compile(r"(unknown|\?+|-+|<[^>]*>)?", re.I)
# how a proof says it is checked: a value, a quoted text, a path, then a command, a state and a measure in words
CHECKED = re.compile(
    r"""\d|"[^"]+"|`[^`]+`|\u201c[^\u201d]+\u201d|\w/\w|\w\.[a-z]\w{0,4}\b|\b(?:run|runs|roda[r]?|test\w*|exit|"""
    r"""green|red|verde|vermelh[oa]|pass(?:es|a)?|fails?|falha|opens?|abre|closed|fechad[oa]|shows?|mostra|appears?|aparece|"""
    r"""returns?|devolve|prints?|imprime|says|diz|equals?|igual|match(?:es)?|bate|empty|vazi[oa]|"""
    r"""(?:second|minute|hour|segundo|minuto|hora|line|linha|row|page)s?|p[a\u00e1]ginas?)\b""", re.I)
ITEM = re.compile(r" {0,3}(?:[-*+]|\d{1,3}[.)])[ \t]+(?=\S)")
ADDED_LATER = re.compile(r"(QA|review|.*after G2)\b", re.I)


def clean(text):
    """Text in single spaces, with no emphasis or code marks."""
    return " ".join(re.sub(r"[*`]", "", text).split())


def plain(words):
    return " ".join(re.sub(r"[`*\"\u201c\u201d]", "", words).lower().split())


def quoted(text, n):
    """The words of source `n`, quoted in the brief after `> src N, verbatim:`; "" when it is not."""
    m = re.search(r"^>[ \t]*src " + str(n) + r"\b[^\n]*verbatim[^\n]*\n((?:>[^\n]*(?:\n|\Z))+)", text, re.M | re.I)
    return "\n".join(re.sub(r"^> ?", "", l).rstrip() for l in m.group(1).splitlines()).strip() if m else ""


def text_digest(words):
    return "sha256:" + hashlib.sha256(words.encode("utf-8")).hexdigest()[:12]


def rows_under(text, heading):
    """Rows of the table under '## <heading>', without its header."""
    m = re.search(rf"^##[ \t]+{heading}[ \t]*$(.*?)(?=^##[ \t]|\Z)", text, re.M | re.S)
    rows = [[c.strip() for c in line.strip().strip("|").split("|")]
            for line in (m.group(1) if m else "").splitlines() if line.lstrip().startswith("|")]
    return [r for r in rows[1:] if not set(r[0]) <= set("-: ")]


def list_items(text):
    """Each top-level list item with its continuation lines, nested items and code blocks."""
    items, fence, inside, blank = [], False, 0, False   # inside: the column where the text of the open item starts
    for line in text.splitlines():
        marker = None if fence else ITEM.match(line)
        if marker and inside and len(line) - len(line.lstrip()) >= inside:
            marker = None   # nested: part of the open item
        if line.strip().startswith(("```", "~~~")):
            fence = not fence
        if marker:
            items.append(line[marker.end():])
            inside = marker.end()
        elif inside and (fence or not line.strip() or line[0] in " \t" or not (blank or line.startswith("#"))):
            items[-1] += "\n" + line
        else:
            inside = 0
        blank = not line.strip()
    return items


def sentences(text):
    """Every sentence of the text: of a paragraph, a title, a list item (nested too), a table line or a code block."""
    blocks, joined, fence = [], False, False
    for line in text.splitlines():
        if line.strip().startswith(("```", "~~~")):
            fence, joined = not fence, False
            continue
        alone = not fence and line.lstrip().startswith(("#", "|"))
        marker = None if fence else re.match(r"[ \t]*(?:[-*+]|\d{1,3}[.)])[ \t]+(?=\S)", line)
        if joined and line.strip() and not alone and not marker:
            blocks[-1] += "\n" + line
        else:
            blocks.append(line[marker.end():] if marker else line.lstrip("# \t") if alone else line)
        joined = bool(line.strip()) and not alone
    return [s for block in blocks for s in re.split(r"(?<=[.!?])\s+", clean(block)) if tokens(s)]


def tokens(text):
    """The words of a text, without case, quotes, marks and punctuation."""
    return [w for w in (re.sub(r"^\W+|\W+$", "", w) for w in plain(text).split()) if w]


def request_items(text):
    """What the request asks, in words: its list items or, with no list, each sentence outside a heading."""
    prose = "\n".join("" if line.startswith("#") else line for line in text.splitlines())
    return [words for words in map(clean, list_items(text) or sentences(prose)) if words]


def cell_errors(item, words):
    """What one row of '## Request items' lacks: a rule, a value and a proof in the words of the request, and a proof
    that says how it is checked. check_matrix.py of deliver-task holds the same function (tools/check-twins.py)."""
    errors = []
    for name, cell in zip(("rule", "value", "proof"), item[1:]):
        if VAGUE.fullmatch(cell):
            errors.append(f"item {item[0]} has no {name}")
        elif plain(cell) not in plain(words):
            errors.append(f"item {item[0]}: the request does not say this {name}: {cell}")
        elif name == "proof" and (not CHECKED.search(cell) or any(plain(cell) in plain(other) for other in item[1:3])):
            errors.append(f"item {item[0]}: the proof does not say how it is checked: {cell} (a value, a quoted text, a path, a "
                          "state, a command or a measure, and not a piece of the rule or of the value)")
    return errors


def row_errors(req, source, prove, known):
    """What keeps one REQ row from serving the request."""
    errs = []
    if prove and not TEST_REF.search(prove) and not re.search(r"`[^`]+`", prove):
        errs.append(f"{req}: 'How I prove' names no test and no command")
    cited = set(re.findall(r"\brequest (\d+)", source))
    if not ADDED_LATER.match(source) and (not cited or cited - known):
        errs.append(f"{req}: names no item of the request (write 'request <item>', a row of '## Request items')")
    return errs


def places(cell, sentence):
    """Positions of the words of the sentence that the cell quotes, or that quote the sentence whole."""
    a, b = tokens(cell), tokens(sentence)
    if len(a) >= len(b):
        return set(range(len(b))) if any(a[k:k + len(b)] == b for k in range(len(a) - len(b) + 1)) else set()
    return {k + n for k in range(len(b) - len(a) + 1) if a and b[k:k + len(a)] == a for n in range(len(a))}


def is_quoted(sentence, items, out):
    """True when rows of '## Request items' or a line out of the PR quote the sentence: half of its words or more, and
    never more than LOOSE words in a row left out. A rule of one or two words quotes only a sentence of that size, and
    the value and the proof count only beside the rule of their row or with more than two words."""
    size, held = len(tokens(sentence)), set()
    for cell in out:
        held |= places(cell, sentence) if len(tokens(cell)) > 2 or len(tokens(cell)) == size else set()
    for rule, value, proof in items:
        by_rule = places(rule, sentence) if len(tokens(rule)) > 2 or len(tokens(rule)) == size else set()
        held |= by_rule
        for cell in (value, proof):
            held |= places(cell, sentence) if by_rule or len(tokens(cell)) > 2 else set()
    gaps = "".join("x" if n in held else "." for n in range(size)).split("x")
    return 2 * len(held) >= size and max(map(len, gaps)) <= LOOSE


def coverage_errors(text, items, req_rows, sources, words):
    """Items with no REQ row, and every sentence of the request in no item and not out of the PR with its reason."""
    cited = {n for source in sources for n in re.findall(r"\brequest (\d+)", source)}
    errs = [f"item {item[0]} of the request has no REQ row" for item in items if item[0] not in cited]
    rows = [["" if VAGUE.fullmatch(c) else c for c in (item[1:4] + [""] * 3)[:3]] for item in items]
    out = [row[0] for row in rows_under(text, "Out of PR") if len(row) > 1 and not VAGUE.fullmatch(row[1])]
    return errs + [f"not in a row nor in \"## Out of PR\" with its reason: \"{asked[:80]}\" (quote the whole sentence)"
                   for asked in sentences(words) if not is_quoted(asked, rows, out)]


def request_errors(text, header, req_rows, line):
    """What keeps the written request from being the spec."""
    m = re.fullmatch(r"[ \t]*src (\d+)[ \t]+(sha256:[0-9a-f]{12})[ \t]*", line)
    words = quoted(text, m.group(1)) if m else ""
    if not words.strip():
        return ["the line is 'Request is the spec: src N sha256:<12 hex>', with the text of the request quoted after "
                "'> src N, verbatim:'"]
    n, signed, now = m.group(1), m.group(2), text_digest(words)
    source = next((r for r in rows_under(text, "Sources") if r[0] == n), []) + [""] * 5
    items, errs = rows_under(text, "Request items"), []
    if signed != now:
        errs.append(f"the text of the request changed: signed {signed}, the quoted text is now {now}; a changed request is a "
                    "new decision of the owner")
    if "/" not in source[2] or VAGUE.fullmatch(source[2]):
        errs.append(f"src {n} has no link in the Where column of '## Sources'")
    if not re.search(r"\b(owner|dono|dona)\b", source[4], re.I):
        errs.append(f"src {n} is not of the owner (Author role: {source[4] or 'empty'})")
    for item in items:
        errs += cell_errors((item + [""] * 3)[:4], words)
    if errs:
        errs.append("a request with a gap is not the spec: ask the owner once and add the answer to the text, or write the spec "
                    "with spec-bdd and ask the owner OK")
    sources = []
    for r in req_rows:
        cells = dict(zip(header, r))
        sources.append(cells.get("Source (quote)", ""))
        errs += row_errors(r[0], sources[-1], cells.get("How I prove", ""), {item[0] for item in items})
    return errs + coverage_errors(text, items, req_rows, sources, words)


def approval_errors(text, label, source, now):
    """What is wrong with the owner approval line: missing, twice, with no digest or stale."""
    when, signed, count = approval(text, label)
    if not when:
        return [f"'{label}: dd/mm hh:mm {now}' missing, an own line (label from {source}; "
                "--g2-skipped only when the matrix reads Risk R0 or R1 and its Gates line has no G2)"]
    if count > 1:
        return [f"'{label}' appears {count} times; keep one approval line (the current OK)"]
    if not signed:
        return [f"'{label}' has no digest; after the OK write '{label}: {when} {now}' (--digest)"]
    if signed != now:
        return [f"approval is stale: approved {signed}, requirements are now {now}; show the change to the owner again"]
    return []


def load_scan(path):
    """The output of risk_scan.py. ValueError: unreadable, or not that output."""
    try:
        with open(path, encoding="utf-8") as f:
            scan = json.load(f)
    except (OSError, ValueError) as e:
        raise ValueError(f"cannot read the scan {path}: {e}")
    if not isinstance(scan, dict) or not isinstance(scan.get("size_only"), bool) or not isinstance(scan.get("signals"), list):
        raise ValueError(f"{path} is not the output of fast-lane/scripts/risk_scan.py")
    return scan


def scan_errors(path, base=None):
    """Why the scan does not prove, for the commit checked out, that the size is the only trigger."""
    scan = load_scan(path)
    if not scan["size_only"]:
        found = sorted({str(s.get("trigger")) for s in scan["signals"] if isinstance(s, dict) and s.get("origin") == "verified"})
        return [f"the size is not the only trigger ({', '.join(found) or 'none, or the scan is incomplete'}): "
                "take the normal path of deliver-task, discovery rows included"]
    head = (git_out("rev-parse", "HEAD") or "").strip()
    if not head or scan.get("head_sha") != head:
        return [f"the scan is of {str(scan.get('head_sha'))[:12]} and the branch is at {head[:12] or 'no commit'}: scan again"]
    tip = (git_out("rev-parse", "-q", "--verify", f"{base}^{{commit}}") or "").strip() if base else None
    if base and (not tip or tip not in (scan.get("base_sha"), scan.get("merge_base_sha"))):
        return [f"the scan used another base ({str(scan.get('base_sha'))[:12]}, not {base}): scan again with --base {base}"]
    return []


def writes_table():
    """writes_table.py of the sibling spec-bdd (same prefix), None when it is not installed."""
    skill = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(os.path.dirname(skill), os.path.basename(skill).replace("deliver-task", "spec-bdd"), "scripts", "writes_table.py")
    if not os.path.isfile(path):
        return None
    spec = importlib.util.spec_from_file_location("writes_table", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def effect_named(a, text, table):
    """Why the writes are declared before the code, or "": the risk, money, or another system."""
    if "R3" in risks_of(text):
        return "the matrix reads Risk: R3"
    if a.money:
        return "the change moves money (--money)"
    return table and (table.matrix_money(text) or table.other_system(text)) or ""


def writes_gaps(a, text, spec_text, asked):
    """(errors, lines to print) on the external effect of the spec. An approved spec is in work: it is never refused here."""
    table = writes_table()
    why = "" if a.g2_skipped else effect_named(a, text, table)
    if not why:
        return [], []
    if not a.spec:
        return [], [f"next: {why}, so --stage code needs --spec: {SPEC_OF_REQUEST}"] if asked else []
    if table is None:
        said = f"{why}, and the external effect was not checked: `spec-bdd` is not installed beside this skill"
        return ([said], []) if asked else ([], ["WARNING: " + said])
    errors, question, note = table.check(spec_text, text, base=a.base)
    found = errors + ([" ".join(question)] if question else [])
    return (found, [note] if note else []) if asked else ([], [f"WARNING: {e}" for e in found] + ([note] if note else []))


SPEC_OF_REQUEST = ("a file with `External effect: none` under the title, or the effects and `## Writes` closed (spec-bdd step 3); "
                   "the written request frees only the second OK of the owner")


def read_origin(a, text):
    """(lines that make a written request the spec, what the scan does not prove or None with no scan).
    ValueError: the options do not go with the matrix."""
    asked = [] if a.g2_skipped else own_lines(text, REQUEST_LINE)
    if a.stage in ("code", "ship", "close") and not (a.g2_skipped or asked or a.spec):
        raise ValueError("--spec <spec file> is required: the owner OK covers the matrix rows and the spec")
    why = effect_named(a, text, writes_table()) if a.stage in ("code", "ship", "close") and asked and not a.spec else ""
    if why:
        raise ValueError(f"--spec <spec file> is required, {why}: {SPEC_OF_REQUEST}")
    if a.scan and not asked:
        raise ValueError("--scan goes with a written request: the matrix has no line 'Request is the spec: src N sha256:<12 hex>'")
    return asked, scan_errors(a.scan, a.base) if a.scan else None


def discovery_errors(text):
    """D1 to D11: missing, unanswered, or 'not applicable' with no reason."""
    found, errs = {}, []
    for line in text.splitlines():
        m = re.match(r"\|\s*(D\d+)\s*\|([^|]*)\|([^|]*)\|", line)
        if m:
            found[m.group(1)] = m.group(3).strip()
    for d in DISCOVERY_IDS:
        if d not in found:
            errs.append(f"{d}: discovery row missing")
        elif not found[d] or re.fullmatch(r"<[^>]*>", found[d]):
            errs.append(f"{d}: unanswered (answer or 'not applicable: reason, source')")
        elif found[d].lower().startswith("not applicable") and ":" not in found[d]:
            errs.append(f"{d}: 'not applicable' without reason and source")
    return errs


def main(argv=None):
    p = OnceParser()
    p.add_argument("matrix")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--stage", choices=["spec", "code", "ship", "close"], action=Once)
    g.add_argument("--digest", action="store_true")
    p.add_argument("--deliveries")
    p.add_argument("--incidents")
    p.add_argument("--history")
    p.add_argument("--g2-skipped", action="store_true")
    p.add_argument("--money", action="store_true")
    p.add_argument("--approval-label")
    p.add_argument("--profile")
    p.add_argument("--base")
    p.add_argument("--spec")
    p.add_argument("--scan")
    a = p.parse_args(argv)

    def usage(msg):
        print(f"check_matrix: {msg}", file=sys.stderr)
        return 2
    if a.profile and a.base:
        return usage("give --base or --profile, not both")
    if a.g2_skipped and a.money:
        return usage("--g2-skipped with --money: a money change is R3 and G2 applies; give --spec")
    if a.profile and inside_worktree(a.profile):
        return usage(f"{a.profile} is inside the repository: read the profile of the base with --base <base>")
    if a.digest and not a.spec:
        return usage("--spec <spec file> is required: the owner OK covers the matrix rows and the spec")
    try:
        text = open(a.matrix, encoding="utf-8").read()
        spec_text = open(a.spec, encoding="utf-8").read() if a.spec else ""
    except (OSError, UnicodeDecodeError) as e:
        return usage(f"cannot read {e.filename or a.matrix}: {getattr(e, 'strerror', None) or e}")
    try:
        asked, sized = read_origin(a, text)
    except ValueError as e:
        return usage(str(e))
    errors = list(sized or [])

    if any("\u2014" in line for line in text.splitlines() if not line.startswith(">")):  # a source is quoted unedited
        errors.append("em dash found; rewrite the sentence")

    header, reqs = table_rows(text, "ID")
    req_rows = [r for r in reqs if r and re.fullmatch(r"REQ-\d+", r[0])]
    if a.digest:
        print(spec_digest(header, req_rows, spec_text))
        return 0
    if not req_rows:
        errors.append("no requirement rows (REQ-1, REQ-2, ...)")
    else:
        idx = {name: n for n, name in enumerate(header)}
        for r in req_rows:
            def cell(name):
                n = idx.get(name)
                v = r[n] if n is not None and n < len(r) else ""
                return "" if re.fullmatch(r"<[^>]*>", v) else v
            if not cell("Source (quote)"):
                errors.append(f"{r[0]}: source quote empty")
            if not cell("How I prove"):
                errors.append(f"{r[0]}: 'How I prove' empty")
            if a.stage in ("spec", "code") and not a.g2_skipped and not asked and not cell("Scenario(s)"):
                errors.append(f"{r[0]}: no scenario linked")
            if a.stage in ("ship", "close") and not cell("Evidence"):
                errors.append(f"{r[0]}: no evidence link")

    if sized != []:   # [] is a scan that proved the size is the only trigger
        errors.extend(discovery_errors(text))

    for line in text.splitlines():
        m = re.match(r"\|\s*\d+\s*\|([^|]*)\|\s*(yes|sim)\s*\|([^|]*)\|([^|]*)\|", line, re.I)
        if m and not m.group(4).strip():
            errors.append(f"blocking open question without answer: {m.group(1).strip()}")

    if a.money:
        errors.extend(f"money: {g}" for g in money_row_gaps(text))

    if a.stage == "close":
        errors.extend(close_errors(text, req_rows, header, a))

    if a.g2_skipped:
        errors.extend(g2_skip_errors(text))

    if asked or (a.stage in ("code", "ship", "close") and not a.g2_skipped):
        try:
            label, source = approval_label(a)
        except (OSError, ValueError) as e:
            return usage(str(e))
        label = label.rstrip().rstrip(":").rstrip()
        if asked:
            if len(asked) > 1 or approval(text, label)[2]:
                errors.append("one origin for the spec: keep one line, 'Request is the spec' or the owner approval")
            errors.extend(request_errors(text, header, req_rows, asked[0].group(1)))
        else:
            errors.extend(approval_errors(text, label, source, spec_digest(header, req_rows, spec_text)))
    gaps, notes = writes_gaps(a, text, spec_text, asked)
    errors.extend(gaps)

    if errors:
        print(f"matrix NOT ready for stage '{a.stage}':")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(f"matrix ready for stage '{a.stage}': {len(req_rows)} requirements, "
          + ("size only, no discovery rows" if sized == [] else "11 discovery rows answered")
          + (", the spec is the written request" if asked else ""), *notes, sep="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
