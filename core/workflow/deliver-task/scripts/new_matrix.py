#!/usr/bin/env python3
"""Create the requirements matrix of a task from the template (references/matrix-template.md).

Usage:
  new_matrix.py <task-id> [--title TEXT] [--profile PATH] [--out PATH]

Where the file goes (first that applies):
  --out PATH       exactly this file
  --profile PATH   `records.matrix` of that profile (a pattern; `<task>`, `{task}` and `{card}` become the task id)
  otherwise        .agent/matrix/<task-id>.md under the current directory
The first heading becomes "# <task-id>: <title>" (the title defaults to "<title>", to be filled).
The script never overwrites a file: an existing matrix is an error (exit 1). The folder is created.
Exit 0 created, 1 the file exists or the template is missing, 2 usage error.
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "..", "references", "matrix-template.md")
TASK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print(f"new_matrix.py: {message}\nusage: new_matrix.py <task-id> [--title TEXT] [--profile PATH] [--out PATH]",
              file=sys.stderr)
        sys.exit(2)


def matrix_pattern(profile):
    try:
        text = open(profile, encoding="utf-8").read()
    except (OSError, ValueError) as e:
        Parser().error(f"cannot read profile {profile}: {getattr(e, 'strerror', None) or 'not a text file'}")
    m = re.search(r"^\s*matrix:\s*(\"([^\"]*)\"|'([^']*)'|([^#\n]*))", text, re.M)
    value = next((g for g in m.groups()[1:] if g is not None), "").strip() if m else ""
    return value or None


def main(argv=None):
    p = Parser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("task")
    p.add_argument("--title", default="<title>")
    p.add_argument("--profile")
    p.add_argument("--out")
    a = p.parse_args(argv)
    if not TASK.match(a.task):
        p.error(f"bad task id '{a.task}': letters, digits, '.', '_' and '-' only")
    if "\n" in a.title:
        p.error("the title is one line")
    if a.out:
        path = a.out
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
