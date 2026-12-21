#!/usr/bin/env python3
"""List the agent instruction files a branch changes, and the invisible characters in them.

It reads git objects (and, with no REF, the working tree). It checks nothing out, runs nothing from the
repository and gives no verdict: every listed file is read by hand.

Usage:
  instruction_files.py [REF] [--base BASE]   files REF changes against BASE (default: the remote's default
                                             branch); no REF = the checked-out branch plus its uncommitted
                                             and new files
  instruction_files.py [REF] --all           every instruction file REF holds (a repository opened cold)
Output: `file:` one per instruction file, `invisible: <file>:<line> <count> (<code points>)`, `deleted:`,
`symlink:`, `submodule:` (its files are not read), and a last line with the total.
Exit 0 no instruction file, 1 at least one listed, 2 usage error or `not covered` (never "nothing to do").
"""
import argparse
import os
import posixpath
import re
import subprocess
import sys
import unicodedata

# Every path of trigger T7 of the fast-lane risk scan, at any depth, plus local variants of the same files.
INSTRUCTION = re.compile(
    r"(^|/)(AGENTS|CLAUDE|GEMINI)(\.local|\.override)?\.md$|(^|/)SKILL\.md$|^skills(/|$)|(^|/)\.mcp\.json$|"
    r"(^|/)\.(claude|cursor|gemini|codex|vscode|devcontainer|agents?)(/|$)|(^|/)\.devcontainer\.json$|"
    r"(^|/)\.(cursorrules|windsurfrules|clinerules)(/|$)|(^|/)\.agent-guard\.json$|^scripts/agent_guard(/|$)|"
    r"(^|/)prompts(/|$)|^\.github/(copilot-instructions\.md$|(instructions|prompts|agents)(/|$))", re.I)
# Unicode property Default_Ignorable_Code_Point; category Cf (format, bidirectional) is added in hidden().
IGNORABLE = ((0xAD, 0xAD), (0x34F, 0x34F), (0x61C, 0x61C), (0x115F, 0x1160), (0x17B4, 0x17B5), (0x180B, 0x180F),
             (0x200B, 0x200F), (0x202A, 0x202E), (0x2060, 0x206F), (0x3164, 0x3164), (0xFE00, 0xFE0F),
             (0xFEFF, 0xFEFF), (0xFFA0, 0xFFA0), (0xFFF0, 0xFFF8), (0x1BCA0, 0x1BCA3), (0x1D173, 0x1D17A),
             (0xE0000, 0xE0FFF))
LINK, SUBMODULE = "120000", "160000"


class NotCovered(Exception):
    pass


def git(*args):
    try:
        r = subprocess.run(["git", *args], capture_output=True)
    except OSError as e:
        raise NotCovered(f"git did not run: {e}")
    if r.returncode:
        line = r.stderr.decode("utf-8", "replace").strip().splitlines()
        raise NotCovered(f"git {args[0]} failed: {line[0] if line else r.returncode}")
    return r.stdout


def names(*args):
    return {os.fsdecode(n) for n in git(*args).split(b"\0") if n}


def commit(ref):
    try:
        return git("rev-parse", "-q", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()
    except NotCovered:
        raise NotCovered(f"no ref {ref} (fetch it first)")


def default_branch():
    try:
        return git("symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD").decode().strip()
    except NotCovered:
        pass
    try:
        r = subprocess.run(["gh", "repo", "view", "--json", "defaultBranchRef", "-q", ".defaultBranchRef.name"],
                           capture_output=True, text=True, timeout=30)
        if r.returncode == 0 and r.stdout.strip():
            return "origin/" + r.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    raise NotCovered("the default branch of origin is unknown; pass --base")


def tree(ref):
    """path -> (mode, object id) of every entry of the ref."""
    out = {}
    for row in git("ls-tree", "-r", "-z", "--full-tree", ref).split(b"\0"):
        if row:
            meta, path = row.split(b"\t", 1)
            mode, _, oid = meta.decode().split()
            out[os.fsdecode(path)] = (mode, oid)
    return out


def resolve(path, links):
    """The path with every symlink of the repository followed; None when it leaves the repository."""
    for _ in range(40):
        parts = path.split("/")
        for i in range(1, len(parts) + 1):
            head = "/".join(parts[:i])
            if head in links:
                target = links[head]
                if target.startswith("/"):
                    return None
                path = posixpath.normpath(posixpath.join(posixpath.dirname(head), target, *parts[i:]))
                break
        else:
            return path
        if path == ".." or path.startswith("../"):
            return None
    return None


def under(path, folder):
    return folder == "." or path == folder or path.startswith(folder + "/")


def linked(links):
    """Real paths an agent reads through an instruction symlink, and the links that leave the repository."""
    todo, seen, targets, outside = [p for p in links if INSTRUCTION.search(p)], set(), set(), set()
    while todo:
        link = todo.pop()
        if link in seen:
            continue
        seen.add(link)
        real = resolve(link, links)
        if real is None:
            outside.add(link)
            continue
        targets.add(real)
        todo += [p for p in links if under(p, real)]
    return targets, outside


def hidden(data):
    for n, line in enumerate(data.decode("utf-8", "replace").split("\n"), 1):
        hits = [c for c in line if unicodedata.category(c) == "Cf" or any(a <= ord(c) <= b for a, b in IGNORABLE)]
        if hits:
            yield n, len(hits), " ".join(f"U+{ord(c):04X}" for c in hits[:8])


def shown(path):
    """A path safe to print on one line: control, invisible and undecodable characters are escaped."""
    return "".join(c if c.isprintable() else c.encode("unicode_escape", "surrogatepass").decode() for c in path)


def run(ref, base, everything):
    os.chdir(os.fsdecode(git("rev-parse", "--show-toplevel").rstrip(b"\n")))
    local = ref is None
    head = commit(ref or "HEAD")
    entries = tree(head)
    diff = ("diff", "-z", "--name-only", "--no-renames", "--no-ext-diff", "--ignore-submodules=none")
    here = names(*diff, "HEAD") | names("ls-files", "-z", "--others", "--exclude-standard") if local else set()
    trees = [entries]
    if everything:
        changed, scope = set(entries) | here, "in " + (ref or "the checked-out branch")
    else:
        base = base or default_branch()
        tip = commit(base)
        changed, scope = names(*diff, f"{tip}...{head}") | here, f"changed against {base}"
        trees.append(tree(tip))

    def read(path):
        """(kind, bytes) as the ref, or the working tree when it differs, has the path."""
        if path in here:
            if os.path.islink(path):
                return "symlink", os.fsencode(os.readlink(path))
            if not os.path.lexists(path):
                return "deleted", b""
            if os.path.isdir(path):
                return "submodule", b""
            try:
                with open(path, "rb") as f:
                    return "file", f.read()
            except OSError as e:
                raise NotCovered(f"cannot read {shown(path)}: {e.strerror}")
        if path not in entries:
            return "deleted", b""
        mode, oid = entries[path]
        if mode == SUBMODULE:
            return "submodule", b""
        return ("symlink" if mode == LINK else "file"), git("cat-file", "blob", oid)

    targets, outside = set(), set()
    for i, t in enumerate(trees):
        links = {p: os.fsdecode(git("cat-file", "blob", oid)) for p, (mode, oid) in t.items() if mode == LINK}
        if i == 0:
            for p in here:
                links.pop(p, None)
                if os.path.islink(p):
                    links[p] = os.readlink(p)
        found, out = linked(links)
        targets |= found
        if i == 0:
            outside = out
    total, unread = 0, []
    for path in sorted(changed):
        steers = bool(INSTRUCTION.search(path)) or any(under(path, t) for t in targets)
        kind, data = read(path) if steers or path in here or entries.get(path, ("",))[0] == SUBMODULE else ("file", b"")
        if kind == "submodule" and steers:
            unread.append(path)
        elif kind == "submodule":
            print(f"submodule: {shown(path)} (its files are not read)")
        if not steers:
            continue
        total += 1
        print(f"{kind}: {shown(path)}" + (f" -> {shown(os.fsdecode(data))}" if kind == "symlink" else ""))
        for n, count, points in hidden(data):
            print(f"invisible: {shown(path)}:{n} {count} ({points})")
    for path in sorted(outside):
        print(f"symlink: {shown(path)} leaves the repository")
    if unread:
        raise NotCovered("instruction files inside a submodule: " + ", ".join(map(shown, unread)))
    print(f"total: {total} instruction file(s) {scope}, at {head[:12]}")
    return 1 if total or outside else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ref", nargs="?")
    ap.add_argument("--base")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args(argv)
    if a.all and a.base:
        ap.error("--all lists every file; it takes no --base")
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    try:
        return run(a.ref, a.base, a.all)
    except NotCovered as e:
        print(f"not covered: {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
