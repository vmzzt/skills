#!/usr/bin/env python3
"""Create the requirements matrix of a task from the template (references/matrix-template.md).

Usage:
  new_matrix.py <task-id> [--title TEXT] [--base REV | --profile PATH] [--out PATH]
                [--request FILE --link PLACE [--scan FILE]]

The written request of the owner is the spec (rules: check_matrix.py --help):
  --request FILE   the text of the request, unedited: the matrix is born with the text as source 1, the line
                   "Request is the spec: src 1 sha256:<12 hex>", one row of "## Request items" and one REQ row per
                   item; you write the value, the proof and the test of each one
  --link PLACE     where the owner wrote it: a URL or a path
  --scan FILE      output of risk_scan.py with "size_only": true: the short matrix, with no brief and no discovery
                   (any other trigger is exit 1 and nothing is created)
Where the file goes (first that applies):
  --out PATH       exactly this file
  --base REV       `records.matrix` of the profile as REV has it, read like check_matrix.py --base:
                   REV:.agent/profile.md, the private profile linked at .agent outside the repository,
                   the `## Profile` section of REV:CLAUDE.md, then REV:AGENTS.md. Never the branch copy.
  --profile PATH   `records.matrix` of a profile OUTSIDE the repository (inside it is exit 2: use
                   --base), block or inline `records: {matrix: ...}` form, in a profile file or the
                   `## Profile` section of CLAUDE.md or AGENTS.md (a pattern; `<task>`, `{task}` and
                   `{card}` become the task id)
  otherwise        .agent/matrix/<task-id>.md under the current directory
The first heading becomes "# <task-id>: <title>" (the title defaults to "<title>", to be filled).
The script never overwrites a file: an existing matrix is an error (exit 1). The folder is created.
A profile that cannot be read (missing, not text, no `## Profile` section) is exit 2, never a silent default.
Exit 0 created, 1 the file exists or the template is missing, 2 usage error.
"""
import argparse
import os
import re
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

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "..", "references", "matrix-template.md")
TASK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


class Parser(OnceParser):
    def error(self, message):
        print(f"new_matrix.py: {message}\nusage: new_matrix.py <task-id> [--title TEXT] [--base REV | --profile PATH] [--out PATH]",
              file=sys.stderr)
        sys.exit(2)


SCALAR = r"""(?:"([^"]*)"|'([^']*)'|([^#\n,}]*))"""
INLINE = re.compile(r"^[ \t]*records:[ \t]*\{((?:[^{}\n]|\{[^{}\n]*\})*)\}", re.M)
BLOCK = re.compile(r"^[ \t]*matrix:[ \t]*" + SCALAR, re.M)
INLINE_KEY = re.compile(r"(?:^|[{,])\s*matrix:\s*" + SCALAR)


def check_matrix():
    """check_matrix.py of this folder: one reader of the profile at the base for both scripts."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("check_matrix", os.path.join(HERE, "check_matrix.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def profile_text(profile):
    """The profile YAML text: the whole file, or the `## Profile` section of CLAUDE.md or AGENTS.md."""
    try:
        text = open(profile, encoding="utf-8").read()
    except (OSError, ValueError) as e:
        Parser().error(f"cannot read profile {profile}: {getattr(e, 'strerror', None) or 'not a text file'}")
    if os.path.basename(profile).upper() in ("CLAUDE.MD", "AGENTS.MD"):
        m = re.search(r"^##[ \t]+Profile[ \t]*$(.*?)(?=^##[ \t]|\Z)", text, re.M | re.S)
        if not m:
            Parser().error(f"{profile} has no '## Profile' section; cannot read records.matrix")
        return m.group(1)
    return text


def first(match):
    return next((g for g in match.groups() if g is not None), "").strip()


def matrix_pattern(profile=None, text=None):
    """records.matrix of the profile: block form, inline form (`records: {matrix: ...}`) or None."""
    text = profile_text(profile) if text is None else text
    inline = INLINE.search(text)
    if inline:
        key = INLINE_KEY.search(inline.group(1))
        return first(key) or None if key else None
    m = BLOCK.search(text)
    return first(m) or None if m else None


def quote_free(quote):
    return "\n".join(re.sub(r"^> ?", "", line) for line in quote.splitlines())


def from_request(template, cm, request, link, short):
    """The template with the request as the spec: its line, its source and one row per item."""
    def rule(item):  # up to a character that would break the table or the dash rule
        return next((w.strip() for w in re.split("[|\u2014]", item) if re.search(r"\w", w)), "")
    asked = [rule(i) for i in cm.request_items(request)]
    quote = "\n".join(f"> {line}".rstrip() for line in request.strip("\n").splitlines())
    items = "\n".join(f"| {n} | {words} | <exact words> | <exact words> |" for n, words in enumerate(asked, 1))
    rows = "\n".join(f"| REQ-{n} | request {n} | <one testable sentence> | | <test name or `command`> | <file:line or system> "
                     "| | in code |" for n in range(1, len(asked) + 1))
    rest = [s for s in cm.sentences(request) if not any(cm.places(words, s) for words in asked if len(cm.tokens(words)) > 2)]
    out = "\n".join(f"| {re.sub('[|\u2014]', ' ', s)} | <why it is not a requirement, or where it went> | |" for s in rest)
    steps = [(r"^\| 1 \| <tracker card.*$", f"| 1 | written request | {link} | dd/mm | owner |"),
             (r"^> <the text of the source, unedited>$", quote),
             (r"^Spec approved by owner at:.*$", f"Request is the spec: src 1 {cm.request_hash(quote_free(quote))}"),
             (r"^## Requirements$", f"## Request items\n\n| # | Rule | Value | Proof |\n|---|---|---|---|\n{items}\n\n## Requirements"),
             (r"^\| REQ-1 \|.*$", rows),
             (r"^## Out of PR\n\n.*\n\|---\|---\|---\|$", None)]
    steps[-1] = (steps[-1][0], re.search(steps[-1][0], template, re.M).group(0) + ("\n" + out if out else ""))
    if short:
        steps += [(rf"^## {name}\n.*?(?=^## |\Z)", "") for name in ("Questions for the owner", "Discovery", "Open questions")]
        steps += [(r"^## Brief\n.*?(?=^Size:|^## )", ""),
                  (r"^Size:.*$", "Size: S|M|L   Risk: R2   Gates: G4 G5 G7 G8 (row 10 by size, found after the diff)")]
        # the line of the size stood under the questions: it opens the short matrix
        size = re.search(r"^Size:.*?(?=^## )", template, re.M | re.S).group(0)
        template = template.replace(size, "", 1).replace("## Brief\n", size + "## Brief\n", 1)
    for pattern, text in steps:
        template, n = re.subn(pattern, lambda _: text, template, count=1, flags=re.M | re.S if ".*?" in pattern else re.M)
        if n != 1:
            raise ValueError(f"the template has no line for {pattern}")
    return template


def read_request(p, cm, a):
    """(text of the request, why the short matrix is refused). A file that cannot be read is a usage error."""
    if bool(a.request) != bool(a.link) or (a.scan and not a.request):
        p.error("--request and --link go together, and --scan goes with them")
    if not a.request:
        return None, []
    if re.search(r"[|<>\n]", a.link) or "/" not in a.link:
        p.error("the link is a URL or a path, on one line, with no '|', '<' or '>'")
    try:
        with open(a.request, encoding="utf-8") as f:
            request = f.read()
        refused = cm.scan_errors(a.scan, a.base) if a.scan else []
    except (OSError, ValueError) as e:
        p.error(f"cannot read the request or the scan: {e}")
    if not cm.request_items(request):
        p.error(f"{a.request} asks nothing: no list item and no sentence")
    return request, refused


def main(argv=None):
    p = Parser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("task")
    p.add_argument("--title", default="<title>")
    p.add_argument("--profile")
    p.add_argument("--base")
    p.add_argument("--out")
    p.add_argument("--request")
    p.add_argument("--link")
    p.add_argument("--scan")
    a = p.parse_args(argv)
    if a.profile and a.base:
        p.error("give --base or --profile, not both")
    cm = check_matrix()
    request, refused = read_request(p, cm, a)
    if a.profile and cm.inside_worktree(a.profile):
        p.error(f"{a.profile} is inside the repository: read the profile of the base with --base <base>")
    if not TASK.match(a.task):
        p.error(f"bad task id '{a.task}': letters, digits, '.', '_' and '-' only")
    if "\n" in a.title:
        p.error("the title is one line")
    if a.out:
        path = a.out
    else:
        if a.base:
            try:
                text, _ = cm.profile_at_base(a.base)
            except ValueError as e:
                p.error(str(e))
            pattern = matrix_pattern(text=text) if text else None
        else:
            pattern = matrix_pattern(a.profile) if a.profile else None
        pattern = pattern or ".agent/matrix/<task>.md"
        path = re.sub(r"<task>|\{task\}|\{card\}", a.task, pattern)
    try:
        template = open(TEMPLATE, encoding="utf-8").read()
    except OSError:
        print(f"new_matrix.py: template not found: {os.path.normpath(TEMPLATE)}", file=sys.stderr)
        return 1
    if os.path.exists(path):
        print(f"new_matrix.py: {path} already exists; it is not overwritten", file=sys.stderr)
        return 1
    if refused:
        print(f"new_matrix.py: no short matrix: {refused[0]}", file=sys.stderr)
        return 1
    template = template.replace("# <task id>: <title>", f"# {a.task}: {a.title}", 1)
    if request is not None:
        template = from_request(template, cm, request, a.link, bool(a.scan))
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(template)
    except OSError as e:
        print(f"new_matrix.py: cannot write {path}: {e.strerror}", file=sys.stderr)
        return 1
    print(f"matrix created: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
