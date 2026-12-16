#!/usr/bin/env python3
"""Create the requirements matrix of a task from the template (references/matrix-template.md).

Usage:
  new_matrix.py <task-id> [--title TEXT] [--base REV | --profile PATH] [--out PATH]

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


class Parser(argparse.ArgumentParser):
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


def main(argv=None):
    p = Parser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("task")
    p.add_argument("--title", default="<title>")
    p.add_argument("--profile")
    p.add_argument("--base")
    p.add_argument("--out")
    a = p.parse_args(argv)
    if a.profile and a.base:
        p.error("give --base or --profile, not both")
    cm = check_matrix() if (a.profile or a.base) else None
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
    template = template.replace("# <task id>: <title>", f"# {a.task}: {a.title}", 1)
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
