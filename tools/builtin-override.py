#!/usr/bin/env python3
"""Turns off the built-in command a core skill collides with, in the settings of Claude Code.

Usage: builtin-override.py --settings FILE [--repo DIR] [--builtins FILE] [--prefix P] [--root DIR] [--confirm]

Reads install/builtin-commands.txt. For each built-in whose name is also a core skill, and whose key is not
in `skillOverrides` yet, prints the line ("skillOverrides": {"<key>": "off"}); with --confirm it writes that
one key. A key that exists (whatever its value) is never changed and no rule is removed or reordered; the
block `skillOverrides` may be reindented (a copy .bak-<date>-<time> is left first). A missing file is created
with only that key, mode 0600. The same run twice gives the same file. With --root, a settings path whose real
file is outside DIR is refused (exit 2) before any write, and the message names the real file.
Exit 0 when nothing is left to do or it was done, 2 on a settings file that cannot be read or written.
"""
import argparse
import glob
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("skill_listing", os.path.join(HERE, "skill-listing.py"))
sl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sl)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--settings", required=True)
    p.add_argument("--repo", default=os.path.dirname(HERE))
    p.add_argument("--builtins")
    p.add_argument("--prefix", default="")
    p.add_argument("--root", help="every write must stay inside this folder")
    p.add_argument("--confirm", action="store_true")
    a = p.parse_args(argv)
    names = {os.path.basename(os.path.dirname(x)) for x in glob.glob(os.path.join(glob.escape(a.repo), "core", "*", "*", "SKILL.md"))}
    path = a.builtins or os.path.join(a.repo, "install", "builtin-commands.txt")
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            parts = line.split()
            if parts and not parts[0].startswith("#") and parts[0] in names and not a.prefix:
                rows.append((parts[0], parts[1] if len(parts) > 1 else parts[0]))
    if not rows:
        print("built-in commands: no core skill has the name of one")
        return 0
    real = os.path.realpath(a.settings)
    if a.root and not (real == os.path.realpath(a.root) or real.startswith(os.path.realpath(a.root) + os.sep)):
        print(f"built-in commands: refused: {a.settings} resolves to {real}, outside --root {a.root}; nothing written", file=sys.stderr)
        return 2
    try:
        exists = os.path.exists(a.settings)
        old, data = sl.read_settings(a.settings) if exists else ("", {})
    except ValueError as e:
        print(f"built-in commands: {e}; nothing written. Add by hand: " + ", ".join(f'"{k}": "off"' for _, k in rows), file=sys.stderr)
        return 2
    have = data.get("skillOverrides", {})
    todo = [(n, k) for n, k in rows if k not in have]
    for n, k in rows:
        if k in have:
            print(f'built-in /{n}: skillOverrides "{k}" is already "{have[k]}"; left as it is')
    if not todo:
        return 0
    line = '"skillOverrides": {' + ", ".join(f'"{k}": "off"' for _, k in todo) + "}"
    names_txt = ", ".join("/" + n for n, _ in todo)
    if not a.confirm:
        print(f"built-in {names_txt}: a core skill has the same name, so it may not load. Add to {a.settings}:\n  {line}\n"
              "or rerun with --confirm to write it.")
        return 0
    after = {**have, **{k: "off" for _, k in todo}}
    try:
        if not exists:
            text = json.dumps({"skillOverrides": after}, indent=2) + "\n"
            fd = os.open(a.settings, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
            copy = "none (new file)"
        else:
            start = sl.SPACE.match(old).end()
            text = sl.with_member(old, start, "skillOverrides", after)
            if json.loads(text) != {**data, "skillOverrides": after}:
                raise sl.support.InputError("cannot change only skillOverrides")
            target = sl.settings_target(a.settings, True)
            copy = sl.write_settings(target, old, text)
    except (OSError, ValueError) as e:
        print(f"built-in commands: cannot write {a.settings}: {e}; nothing written. Add by hand: {line}", file=sys.stderr)
        return 2
    print(f"built-in {names_txt}: wrote {line} in {real} (copy: {copy}); no other rule changed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
