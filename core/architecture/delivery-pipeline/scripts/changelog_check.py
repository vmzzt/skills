#!/usr/bin/env python3
"""Gate of a Keep a Changelog file (deterministic).

Usage: changelog_check.py CHANGELOG.md [--previous CHANGELOG-AT-THE-BASE.md]
Fails (exit 1) on: a duplicate section heading (two `## [Unreleased]` or two `## [1.2.0]`); a
conflict marker left by a merge (`<<<<<<<`, `=======`, `>>>>>>>`, and the diff3 base marker `|||||||`);
an entry under Unreleased that sits outside a `###` category; with --previous (the file as it was at
the base, `git show <base>:CHANGELOG.md`), a released section that changed or vanished (an entry stuck
in a frozen section after a clean merge shows up here; the link references at the end of the file belong
to no section); a file with no version heading to read (`not covered`). Headings read: `## [1.2.0]`,
`## 1.2.0`, `## v1.2.0`, `## Unreleased`, with or without a date. A released section is frozen: the next
release is cut from Unreleased, never edited in place.
Prints `bump: patch|minor|major` from the categories under Unreleased: Removed, a Breaking
category or a line with BREAKING is major; Added, Changed or Deprecated is minor; Fixed, Security or a
category outside Keep a Changelog is patch (versioning.md V3 proposes it; the version owner confirms).
Exit 2 on bad input (file missing or unreadable).
"""
import argparse
import re
import sys

HEAD = re.compile(r"^## +(?:\[([^\]]+)\]|(v?\d[^\s(]*|unreleased\b))", re.I)
LINK = re.compile(r"^\[[^\]]+\]:\s")
CATEGORY = re.compile(r"^### \W*(\w+)")
ENTRY = re.compile(r"^ {0,3}[-*+]\s")
MARKER = re.compile(r"^(<{7}|={7}|>{7}|\|{7})(\s|$)")
MAJOR, MINOR = {"removed", "breaking"}, {"added", "changed", "deprecated"}  # any other category: patch


class Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, "_seen_" + self.dest, False):
            parser.error(f"{option_string} given more than once; pass one value")
        if isinstance(values, float) and (values != values or values in (float("inf"), float("-inf"))):
            parser.error(f"{option_string} must be a finite number, got {values}")
        setattr(namespace, "_seen_" + self.dest, True)
        setattr(namespace, self.dest, values)


class OnceParser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.register("action", None, Once)
        self.register("action", "store", Once)


def sections(text):
    """[(name, [lines])] in file order; lines before the first heading belong to the name ''."""
    out = [("", [])]
    for line in text.splitlines():
        if LINK.match(line):
            continue
        m = HEAD.match(line)
        if m:
            out.append(((m.group(1) or m.group(2)).strip(), []))
        else:
            out[-1][1].append(line)
    return out


def released(text):
    return {n: "\n".join(l).strip() for n, l in sections(text) if n and n.lower() != "unreleased"}


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError as e:
        print(f"bad input: cannot read {path}: {e.strerror}", file=sys.stderr)
        sys.exit(2)
    except UnicodeDecodeError:
        print(f"bad input: {path} is not UTF-8 text", file=sys.stderr)
        sys.exit(2)


def main():
    p = OnceParser()
    p.add_argument("changelog")
    p.add_argument("--previous")
    a = p.parse_args()
    text = read(a.changelog)
    problems, seen = [], set()
    for n, line in enumerate(text.splitlines(), 1):
        if MARKER.match(line):
            problems.append(f"line {n}: conflict marker '{line[:7]}'")
    for name, _ in sections(text):
        if name and name.lower() in seen:
            problems.append(f"duplicate section [{name}]")
        seen.add(name.lower())
    if seen == {""}:
        problems.append("not covered: no version heading (`## [1.2.0]` or `## 1.2.0`) was read")
    bump = None
    for name, lines in sections(text):
        if name.lower() != "unreleased":
            continue
        cat = None
        for line in lines:
            m = CATEGORY.match(line)
            if m:
                cat = m.group(1).lower()
            elif cat is None:
                if ENTRY.match(line):
                    problems.append(f"entry outside a category under Unreleased: {line[:60]}")
            elif line.strip() and not line.lstrip().startswith("<!--"):  # a list, a table or prose: all count
                level = "major" if (cat in MAJOR or "BREAKING" in line) else "minor" if cat in MINOR else "patch"
                bump = max(bump, level, key=("patch", "minor", "major").index) if bump else level
    if a.previous:
        before, now = released(read(a.previous)), released(text)
        for name, body in before.items():
            if name not in now:
                problems.append(f"released section [{name}] vanished")
            elif now[name] != body:
                problems.append(f"released section [{name}] changed: an entry belongs under Unreleased")
    for line in problems:
        print(f"changelog_check: {line}")
    if problems:
        return 1
    print(f"changelog_check: ok\nbump: {bump or 'none (nothing under Unreleased)'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
