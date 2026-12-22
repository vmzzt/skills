#!/usr/bin/env python3
"""Cognitive complexity of each function a change touches, base against now: seconds, before the commit and in review.

  function_delta.py --repo WORKTREE --base REF [--max 15] [--json]

Compares the working tree (committed or not, untracked files too) with the merge base of REF and HEAD, only in
the files that differ. Prints `file:line | function | base | now` for each function that is new and over --max,
or that existed and got worse above it. A function that improved or stayed equal is not printed.

Same function or new: (1) same file and name; (2) the same body anywhere in the change; (3) at least half of its
lines alike, closest pair first, among the functions that left their place. In doubt (nothing half alike) it is
new, the strict side, and the row names the closest one so a person decides.

Exit 0 `function delta: ok`; 1 at least one row; 2 usage error, or something not measured and no row. A language
with no meter, a compiler that is missing and a file that does not parse print `not measured: ...`: never ok.
How the count works in each language: ../references/cognitive.md.
"""
import argparse
import difflib
import functools
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("cognitive", os.path.join(HERE, "cognitive.py"))
cognitive = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cognitive)
ALIKE = 0.5
# languages with functions and no meter here: said, never skipped in silence
NO_METER = {".go": "go", ".java": "java", ".kt": "kotlin", ".kts": "kotlin", ".swift": "swift", ".c": "c", ".h": "c",
            ".cc": "c++", ".cpp": "c++", ".cxx": "c++", ".hpp": "c++", ".m": "objective-c", ".mm": "objective-c",
            ".php": "php", ".rb": "ruby", ".scala": "scala", ".dart": "dart", ".vb": "visual basic", ".vue": "vue",
            ".svelte": "svelte", ".astro": "astro", ".razor": "razor", ".cshtml": "razor", ".fs": "f#", ".lua": "lua",
            ".ex": "elixir", ".exs": "elixir"}
GENERATED = {"node_modules", "vendor", ".venv", "venv", "dist", ".next", "coverage"}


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


def clean(text):
    """A file name or a message may carry a line break or an escape: it never writes a line of the report."""
    return re.sub(r"[\x00-\x1f\x7f-\x9f]", "?", str(text))


def die(message):
    print(f"function_delta.py: {clean(message)}", file=sys.stderr)
    sys.exit(2)


def git(repo, *args, failed="failed"):
    """Reads only: no lock on a worktree someone else is using, no password prompt."""
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0")
    try:
        r = subprocess.run(["git", "-C", repo, *args], capture_output=True, env=env)
    except OSError as e:
        die(f"cannot run git: {e.strerror}")
    if r.returncode != 0:
        die(f"git {args[0]}: {(r.stderr.decode(errors='replace').strip().splitlines() or [failed])[0]}")
    return r.stdout


class Function:
    """One function of one side."""

    def __init__(self, path, source, name, line, end, score):
        self.path, self.name, self.line, self.score = path, name, line, score
        self.short = re.split(r"::|\.", name)[-1]
        self.source, self.end = source, end

    @functools.cached_property
    def lines(self):
        """Its text without indentation, lines with no word and its own name: what a move or a rename keeps."""
        own = re.compile(rf"\b{re.escape(self.short)}\b")
        body = (own.sub("_", " ".join(x.split())) for x in self.source[self.line - 1:self.end])
        return [x for x in body if re.search(r"\w", x)]


def alike(a, b, floor=ALIKE):
    """Share of equal lines, 0 to 1; 0 when the cheap upper bounds already put it under the floor."""
    m = difflib.SequenceMatcher(None, a.lines, b.lines, autojunk=False)
    return m.ratio() if m.real_quick_ratio() >= floor and m.quick_ratio() >= floor else 0.0


class Pairs:
    """Which function of the base each function of now is. What finds none is new."""

    def __init__(self, base, head, limit):
        self.base, self.head, self.old, self.taken = base, head, {}, set()
        place = lambda f: (f.path, f.name)
        self.one_to_one(place)                                       # (1) the only one with that name in its file
        self.same_body(lambda f: (f.path, f.name, tuple(f.lines)))   #     several with one name: untouched ones first
        self.same_body(lambda f: tuple(f.lines))                     # (2) moved or renamed as it was; (3) finds it
        self.one_to_one(place)                                       #     too, but slowly for a folder that moved
        self.closest(limit)

    def match(self, h, b):
        self.old[h] = b
        self.taken.add(b)

    def free(self, functions, done, key=None):
        """The functions not paired yet, by key."""
        groups = {}
        for f in functions:
            if f not in done:
                groups.setdefault(key(f) if key else None, []).append(f)
        return groups

    def one_to_one(self, key):
        """Pairs what has the same key on both sides, when neither side leaves a choice."""
        before = self.free(self.base, self.taken, key)
        for k, found in self.free(self.head, self.old, key).items():
            if len(found) == 1 and len(before.get(k, [])) == 1:
                self.match(found[0], before[k][0])

    def same_body(self, key):
        before = self.free(self.base, self.taken, key)
        for k, found in self.free(self.head, self.old, key).items():
            for h, b in zip(found, before.get(k, [])):
                self.match(h, b)

    def closest(self, limit):
        """(3) Only a function over the limit can fail, but the old one goes to whoever is closest to it."""
        left = self.free(self.head, self.old).get(None, [])
        over = [h for h in left if h.score > limit]
        near = [b for b in self.free(self.base, self.taken).get(None, []) if any(alike(h, b) >= ALIKE for h in over)]
        ranked = sorted(((alike(h, b), h.short == b.short, h.path == b.path, -b.score, i, j)
                         for i, h in enumerate(left) for j, b in enumerate(near)), reverse=True)
        for ratio, _name, _path, _score, i, j in ranked:
            if ratio >= ALIKE and left[i] not in self.old and near[j] not in self.taken:
                self.match(left[i], near[j])


def changed_files(repo, base):
    """{path: (status, blob in the base)} between the merge base and the working tree, untracked files included."""
    fields = git(repo, "diff", "--raw", "--no-abbrev", "--no-renames", "-z", base).decode("utf-8", "surrogateescape").split("\0")
    files = {}
    for entry, path in zip(fields[::2], fields[1::2]):
        mode, _mode_now, blob, _blob_now, status = entry.lstrip(":").split()
        files[path] = (status[0], blob if mode.startswith("100") else None)     # a link or a submodule has no source
    for path in git(repo, "ls-files", "-z", "--others", "--exclude-standard").decode("utf-8", "surrogateescape").split("\0"):
        if path:
            files[path] = ("M", files[path][1]) if path in files else ("A", None)
    return files


def on_disk(repo, path):
    """Text of the file in the working tree; None for a link or a submodule, which have no source of their own."""
    full = os.path.join(repo, path)
    if not stat.S_ISREG(os.lstat(full).st_mode):
        return None
    with open(full, "rb") as f:
        return cognitive.decode(f.read())


def compiler_in_change(repo, files, path):
    """A change that brings its own compiler would have the review run code of the change."""
    compiler = cognitive.typescript_of(path, repo)
    if not compiler:
        return None
    root = os.path.realpath(repo)
    for folder in (os.path.relpath(compiler, repo), os.path.relpath(os.path.realpath(compiler), root)):
        folder = folder.replace(os.sep, "/")
        if any(f == folder or f.startswith(folder + "/") or folder.startswith(f + "/") for f in files):
            return folder
    return None


class Measured:
    """The functions of each side, and everything that has no number, by its reason."""

    def __init__(self, repo, files):
        self.repo, self.files = repo, files
        self.base, self.head, self.missed, self.broken, self.skipped = [], [], [], {}, Counter()
        for language, paths in self.by_language().items():
            self.read(language, paths)

    def by_language(self):
        found = {}
        for path in sorted(self.files):
            extension = os.path.splitext(path)[1].lower()
            language = cognitive.LANGUAGES.get(extension) or NO_METER.get(extension)
            if GENERATED & set(path.split("/")[:-1]) or path.endswith(".min.js"):
                self.skipped["generated or vendored"] += 1
            elif language:
                found.setdefault(language, []).append(path)
            else:
                self.skipped[extension or "no extension"] += 1
        return found

    def sources(self, paths):
        """[(is it the working tree, path, text)] of both sides."""
        found = []
        for path in paths:
            status, blob = self.files[path]
            if blob:
                found.append((False, path, cognitive.decode(git(self.repo, "cat-file", "blob", blob))))
            try:
                text = on_disk(self.repo, path) if status != "D" else None
            except OSError as e:
                self.missed.append(f"{path}, cannot read it ({e.strerror})")
                continue
            if text is not None:
                found.append((True, path, text))
        return found

    def check_meter(self, language, paths):
        if language not in cognitive.METERS:
            raise cognitive.NotMeasured(language, f"no meter here reads it ({paths[0]}): run the analyzer of the project "
                                                  "on it and compare by hand")
        if language in ("typescript", "javascript"):
            inside = next(filter(None, (compiler_in_change(self.repo, self.files, p) for p in paths)), None)
            if inside:
                raise cognitive.NotMeasured(language, f"the change brings the compiler itself ({inside}), which would run "
                                                      "here: install typescript outside the change")

    def read(self, language, paths):
        sources = self.sources(paths)
        try:
            self.check_meter(language, paths)
            results = cognitive.measure(language, [(path, text) for _now, path, text in sources], self.repo)
        except cognitive.NotMeasured as e:
            if any(now for now, _path, _text in sources):   # a deleted file judges nothing; it only holds the old
                self.missed.append(str(e))                  # functions of a file that changed language (.js to .ts)
            return
        for (now, path, text), result in zip(sources, results):
            if isinstance(result, list):
                lines = re.split(r"\r\n|\r|\n", text)
                (self.head if now else self.base).extend(
                    Function(path, lines, f["name"], f["line"], f["end"], f["score"]) for f in result)
            elif now:
                self.missed.append(f"{path}:{result.replace(', ', ', does not parse: ', 1)}")
            else:
                self.broken[path] = result


def row_of(h, old, base):
    row = {"file": h.path, "line": h.line, "function": h.name, "base": old.score if old else None, "now": h.score}
    if old and (old.path, old.name) != (h.path, h.name):
        row["was"] = f"{old.path} {old.name}"
    ratio, near = max(((alike(h, b, 0.25), b) for b in base), key=lambda x: x[0], default=(0, None)) if not old else (0, None)
    if ratio >= 0.25:
        row["closest"] = f"{near.path} {near.name}, {near.score}, {round(100 * ratio)}% alike"
    return row


def compare(measured, limit):
    """The rows that fail; a new function in a file whose base does not parse goes to what was not measured."""
    old = Pairs(measured.base, measured.head, limit).old
    rows = []
    for h in measured.head:
        if h.score <= limit or h in old and h.score <= old[h].score:
            continue
        if h not in old and h.path in measured.broken:
            measured.missed.append(f"{h.path}, its base does not parse (line {measured.broken[h.path]}) and {h.name} is {h.score}")
        else:
            rows.append(row_of(h, old.get(h), measured.base))
    return sorted(rows, key=lambda r: (r["file"], r["line"]))


def revisions(repo, ref):
    """(merge base, day of the tip of ref, HEAD)"""
    tip = git(repo, "rev-parse", "--verify", "--quiet", "--end-of-options", ref + "^{commit}",
              failed=f"--base {ref} is not a commit here: fetch it first").decode().strip()
    base = git(repo, "merge-base", tip, "HEAD",
               failed=f"no common commit with {ref} (a shallow clone: git fetch --unshallow)").decode().strip()
    day = git(repo, "show", "-s", "--format=%cs", tip).decode().strip()
    return base, day, git(repo, "rev-parse", "HEAD").decode().strip()


def line_of(row):
    old = "new" if row["base"] is None else row["base"]
    note = f" (was {row['was']})" if "was" in row else f" (closest: {row['closest']})" if "closest" in row else ""
    return f"{row['file']}:{row['line']} | {row['function'].replace('|', '/')} | {old}{note} | {row['now']}"


def report(rows, missed, last):
    lines = ["file:line | function | base | now"] if rows else []
    lines += [line_of(r) for r in rows] + [f"not measured: {m}" for m in missed] + [last]
    print("\n".join(clean(x) for x in lines))


def main():
    ap = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True, help="the worktree to measure")
    ap.add_argument("--base", required=True, help="the target branch, fetched (origin/main)")
    ap.add_argument("--max", type=int, default=15, help="limit per function (default 15, the default of the server)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")            # a file name in another encoding is printed with a mark
    if a.base.startswith("-") or not os.path.isdir(a.repo):
        die(f"--base {a.base} is not a revision, or --repo {a.repo} is not a folder")
    repo = git(a.repo, "rev-parse", "--show-toplevel").decode().rstrip("\n")
    base, day, now = revisions(repo, a.base)
    files = changed_files(repo, base)
    if not files:
        die(f"no file differs from {a.base} ({base[:12]}): check --base and the checkout; nothing was measured")
    measured = Measured(repo, files)
    rows = compare(measured, a.max)
    result = "fail" if rows else "not measured" if measured.missed else "ok"
    if a.json:
        print(json.dumps({"result": result, "base": base, "head": now, "limit": a.max, "functions": len(measured.head),
                          "files": len(files), "rows": rows, "not_measured": measured.missed,
                          "not_counted": dict(measured.skipped)}, indent=2))
    else:
        left = ", ".join(f"{k} {n}" for k, n in sorted(measured.skipped.items()))
        report(rows, measured.missed,
               f"function delta: {f'FAIL {len(rows)} function(s)' if rows else result}; limit {a.max}, "
               f"{len(measured.head)} functions, {len(files)} files against {base[:12]} ({a.base} of {day})"
               + (f"; not counted: {left}" if left else ""))
    return {"ok": 0, "fail": 1, "not measured": 2}[result]


if __name__ == "__main__":
    sys.exit(main())
