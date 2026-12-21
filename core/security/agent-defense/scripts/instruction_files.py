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
Exit 0 nothing to read, 1 at least one line to read, 2 usage error or `not covered` (never "nothing to do").
"""
import argparse
import os
import re
import subprocess
import sys
import unicodedata

# Every path of trigger T7 of the fast-lane risk scan, at any depth, plus local variants of the same files.
INSTRUCTION = re.compile(
    r"(^|/)(AGENTS|CLAUDE|GEMINI)(\.local|\.override)?\.md$|(^|/)SKILL\.md$|^skills(/|$)|(^|/)\.mcp\.json$|"
    r"(^|/)\.(claude|claude-plugin|cursor|gemini|codex|vscode|devcontainer|agents?|windsurf|opencode|roo|amazonq|kiro|junie|continue)(/|$)|(^|/)(\.devcontainer|opencode|hooks/hooks)\.json$|"
    r"(^|/)\.(cursorrules|windsurfrules|clinerules)(/|$)|(^|/)\.agent-guard\.json$|^scripts/agent_guard(/|$)|"
    r"(^|/)prompts(/|$)|^\.github/(copilot-instructions\.md$|(instructions|prompts|agents)(/|$))", re.I)
# Unicode property Default_Ignorable_Code_Point; category Cf (format, bidirectional) is added in hidden().
IGNORABLE = ((0xAD, 0xAD), (0x34F, 0x34F), (0x61C, 0x61C), (0x115F, 0x1160), (0x17B4, 0x17B5), (0x180B, 0x180F),
             (0x200B, 0x200F), (0x202A, 0x202E), (0x2060, 0x206F), (0x3164, 0x3164), (0xFE00, 0xFE0F),
             (0xFEFF, 0xFEFF), (0xFFA0, 0xFFA0), (0xFFF0, 0xFFF8), (0x1BCA0, 0x1BCA3), (0x1D173, 0x1D17A),
             (0xE0000, 0xE0FFF))
LINK, SUBMODULE = "120000", "160000"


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
    """The path with every symlink of the repository followed, as the system does; None when it leaves the
    repository or loops."""
    out, todo, followed = [], path.split("/")[::-1], 0
    while todo:
        part = todo.pop()
        if part in ("", "."):
            continue
        if part == "..":
            if not out:
                return None
            out.pop()
            continue
        target = links.get("/".join(out + [part]))
        if target is None:
            out.append(part)
            continue
        followed += 1
        if target.startswith("/") or followed > 40:
            return None
        todo += target.split("/")[::-1]
    return "/".join(out) or "."


def under(path, folder):
    return folder == "." or path == folder or path.startswith(folder + "/")


class Names:
    """Every name a file of the repository has: its own path and the ones symlinks give it."""

    def __init__(self, links):
        self.links, self.real, self.by_target = links, {}, {}
        for link in links:
            self.real[link] = real = resolve(link, links)
            if real is not None:
                self.by_target.setdefault(real, []).append(link)

    def steers(self, path):
        """True when one of the names of the path is an instruction file."""
        todo, seen = [(path, frozenset())], {path}
        while todo:
            name, used = todo.pop()
            if INSTRUCTION.search(name):
                return True
            if len(seen) > 20000:
                raise NotCovered(f"too many symlinks lead to {shown(path)}")
            parts = name.split("/")
            for n in range(len(parts) + 1):
                rest = "/".join(parts[n:])
                for link in self.by_target.get("/".join(parts[:n]) or ".", ()):
                    alias = link + "/" + rest if rest else link
                    if link not in used and alias not in seen:
                        seen.add(alias)
                        todo.append((alias, used | {link}))
        return False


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
    staged = names(*diff, "--cached", "HEAD") if local else set()
    here = staged | names(*diff, "HEAD") | names("ls-files", "-z", "--others", "--exclude-standard") if local else set()
    index = {}
    if staged:
        for row in git("ls-files", "-s", "-z").split(b"\0"):
            if row and row.split(b" ", 1)[0].decode() != SUBMODULE:
                meta, path = row.split(b"\t", 1)
                index[os.fsdecode(path)] = meta.decode().split()[1]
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

    views = []   # the names each tree gives: what is under review, then the base
    for i, t in enumerate(trees):
        links = {p: os.fsdecode(git("cat-file", "blob", oid)) for p, (mode, oid) in t.items() if mode == LINK}
        if i == 0:
            for p in here:
                links.pop(p, None)
                if os.path.islink(p):
                    links[p] = os.readlink(p)
        views.append(Names(links))
    now = views[0]
    outside = {p for p, real in now.real.items() if real is None and (p in changed or now.steers(p))}
    listed = {p for p in changed if any(v.steers(p) for v in views)}
    for link in changed & set(now.real):   # a new link gives instruction names to files that did not change
        real = now.real[link]
        found = {p for p in set(entries) | here if real is not None and under(p, real)
                 and INSTRUCTION.search(link + p[len(real):] if real != "." else link + "/" + p)}
        listed |= found | ({link} if found else set())
    modules = {p for p, (mode, _) in entries.items() if mode == SUBMODULE} | {p for p in here if read(p)[0] == "submodule"}
    unread = {m for m in modules if m in changed | listed and (m in listed or any(
        real is not None and under(real, m) and now.steers(link) for link, real in now.real.items()))}
    for path in sorted(listed - unread):
        kind, data = read(path)
        print(f"{kind}: {shown(path)}" + (f" -> {shown(os.fsdecode(data))}" if kind == "symlink" else ""))
        copies = [("", data)]
        if path in staged and path in index:
            copies.append((" staged", git("cat-file", "blob", index[path])))
        for label, content in copies[:1] if copies[-1][1] == data else copies:
            for n, count, points in hidden(content):
                print(f"invisible: {shown(path)}:{n} {count} ({points}){label}")
    for path in sorted(outside):
        print(f"symlink: {shown(path)} leaves the repository or loops")
    others = (modules & changed) - unread
    for path in sorted(others):
        print(f"submodule: {shown(path)} (its files are not read)")
    if unread:
        raise NotCovered("instruction files inside a submodule: " + ", ".join(map(shown, sorted(unread))))
    print(f"total: {len(listed)} instruction file(s) {scope}, at {head[:12]}")
    return 1 if listed or outside or others else 0


def main(argv=None):
    ap = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ref", nargs="?")
    ap.add_argument("--base", action=Once)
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
