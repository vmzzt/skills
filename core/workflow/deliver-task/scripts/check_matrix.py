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
                                              # when a row came from QA or after G2, or N > 0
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
                          unless --g2-skipped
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


def g2_skip_errors(text):
    """Why the matrix itself forbids skipping G2 (SKILL.md Step 2: G2 is skipped only at R0 and R1).
    The highest filled `Risk: Rn` wins; a template placeholder (`R0|R1|...`) is no risk."""
    risks = [m.group(1) for m in re.finditer(r"\bRisk:[ \t]*(R[0-3])\b(?![ \t]*\|)", text)]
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


def approval(text, label):
    """(time, digest, count) of the approval line: its own line, not quoted, not a table row, not inside
    a fenced or indented code block (4 spaces or a tab) or an HTML comment. count > 1 is an error of the caller (which OK counts?)."""
    rx = re.compile(r"^ {0,3}" + re.escape(label) + r"[ \t]*:?[ \t]*(\d{2}/\d{2}[ \t]+\d{2}:\d{2})\b([^\n]*)$")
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
    if not found:
        return None, None, 0
    m = found[0]
    d = re.search(r"sha256:[0-9a-f]{12}\b", m.group(2))
    return m.group(1), d.group(0) if d else None, len(found)


def main(argv=None):
    p = OnceParser()
    p.add_argument("matrix")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--stage", choices=["spec", "code", "ship", "close"], action=Once)
    g.add_argument("--digest", action="store_true")
    p.add_argument("--deliveries")
    p.add_argument("--incidents")
    p.add_argument("--g2-skipped", action="store_true")
    p.add_argument("--money", action="store_true")
    p.add_argument("--approval-label")
    p.add_argument("--profile")
    p.add_argument("--base")
    p.add_argument("--spec")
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
    needs_spec = a.digest or (a.stage in ("code", "ship", "close") and not a.g2_skipped)
    if needs_spec and not a.spec:
        return usage("--spec <spec file> is required: the owner OK covers the matrix rows and the spec")
    try:
        text = open(a.matrix, encoding="utf-8").read()
        spec_text = open(a.spec, encoding="utf-8").read() if a.spec else ""
    except (OSError, UnicodeDecodeError) as e:
        return usage(f"cannot read {e.filename or a.matrix}: {getattr(e, 'strerror', None) or e}")
    errors = []

    if "\u2014" in text:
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
            if a.stage in ("spec", "code") and not a.g2_skipped and not cell("Scenario(s)"):
                errors.append(f"{r[0]}: no scenario linked")
            if a.stage in ("ship", "close") and not cell("Evidence"):
                errors.append(f"{r[0]}: no evidence link")

    found = {}
    for line in text.splitlines():
        m = re.match(r"\|\s*(D\d+)\s*\|([^|]*)\|([^|]*)\|", line)
        if m:
            found[m.group(1)] = m.group(3).strip()
    for d in DISCOVERY_IDS:
        if d not in found:
            errors.append(f"{d}: discovery row missing")
        elif not found[d] or re.fullmatch(r"<[^>]*>", found[d]):
            errors.append(f"{d}: unanswered (answer or 'not applicable: reason, source')")
        elif found[d].lower().startswith("not applicable") and ":" not in found[d]:
            errors.append(f"{d}: 'not applicable' without reason and source")

    for line in text.splitlines():
        m = re.match(r"\|\s*\d+\s*\|([^|]*)\|\s*(yes|sim)\s*\|([^|]*)\|([^|]*)\|", line, re.I)
        if m and not m.group(4).strip():
            errors.append(f"blocking open question without answer: {m.group(1).strip()}")

    if a.money:
        errors.extend(f"money: {g}" for g in money_row_gaps(text))

    if a.stage == "close":
        errors.extend(close_errors(text, req_rows, header, a))

    if a.g2_skipped and a.stage in ("code", "ship", "close"):
        errors.extend(g2_skip_errors(text))

    if a.stage in ("code", "ship", "close") and not a.g2_skipped:
        try:
            label, source = approval_label(a)
        except (OSError, ValueError) as e:
            return usage(str(e))
        label = label.rstrip().rstrip(":").rstrip()
        when, signed, count = approval(text, label)
        now = spec_digest(header, req_rows, spec_text)
        if not when:
            errors.append(f"'{label}: dd/mm hh:mm {now}' missing, an own line (label from {source}; "
                          "--g2-skipped only when the matrix reads Risk R0 or R1 and its Gates line has no G2)")
        elif count > 1:
            errors.append(f"'{label}' appears {count} times; keep one approval line (the current OK)")
        elif not signed:
            errors.append(f"'{label}' has no digest; after the OK write '{label}: {when} {now}' (--digest)")
        elif signed != now:
            errors.append(f"approval is stale: approved {signed}, requirements are now {now}; "
                          "show the change to the owner again")

    if errors:
        print(f"matrix NOT ready for stage '{a.stage}':")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(f"matrix ready for stage '{a.stage}': {len(req_rows)} requirements, 11 discovery rows answered")
    return 0


if __name__ == "__main__":
    sys.exit(main())
