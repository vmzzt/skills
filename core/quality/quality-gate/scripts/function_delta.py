#!/usr/bin/env python3
"""Cognitive complexity of each function a change touches, base against now: seconds, before the commit and in review.

  function_delta.py --repo WORKTREE --base REF [--max 15] [--compiler NODE_MODULES] [--json]

Compares the working tree (committed or not, untracked files too) with the merge base of REF and HEAD, only in
the files that differ. Prints `file:line | function | base | now` for each function that is new and over --max,
or that existed and got worse above it. A function that improved or stayed equal is not printed.

Same function or new: (1) same file and name; (2) the same body anywhere in the change; (3) at least half of its
lines alike, closest pair first, among the functions that left their place. In doubt (nothing half alike) it is
new, the strict side, and the row names the closest one so a person decides.

Exit 0 `function delta: ok`, or `partial` when files of a language with no meter stayed out: each is named and
counted. Exit 1 at least one row. Exit 2 usage error, nothing measured, or no row and a meter that could not read
what it reads (no compiler, a file that does not parse).

TypeScript and JavaScript are read by the installed typescript, which is code. When the change touches what decides
the install (manifest, lockfile, configuration or patch of the package manager, node_modules), nothing installed is
loaded: --compiler names a node_modules installed from the base, outside the tree.
How the count works in each language: ../references/cognitive.md.
"""
import argparse
import difflib
import functools
import importlib.util
import json
import os
import re
import shlex
import stat
import subprocess
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("cognitive", os.path.join(HERE, "cognitive.py"))
cognitive = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cognitive)
ALIKE = 0.5
# formats with no function: everything else that has no meter is named, never skipped in silence
NO_FUNCTIONS = set(""".md .mdx .txt .rst .adoc .json .jsonc .jsonl .json5 .yaml .yml .toml .ini .cfg .conf .lock .xml .csv .tsv .css
    .scss .sass .less .svg .png .jpg .jpeg .gif .webp .avif .ico .bmp .pdf .woff .woff2 .ttf .otf .eot .mp3 .mp4 .wav .webm .zip .gz
    .tgz .csproj .sln .slnx .props .targets .resx .manifest .map .snap .patch .diff .log .pem .crt .sha256 .example .sum""".split())
NAMES_NO_FUNCTIONS = set("""LICENSE NOTICE README CHANGELOG AUTHORS CODEOWNERS VERSION Dockerfile Makefile .gitignore .gitattributes
    .gitmodules .gitkeep .editorconfig .dockerignore .npmrc .npmignore .nvmrc .node-version .python-version .prettierrc .prettierignore
    .eslintignore .eslintrc .env go.mod""".split())
# what decides which compiler an install puts in node_modules
INSTALL = set("""package.json package.json5 package.yaml package-lock.json npm-shrinkwrap.json .npmrc yarn.lock .yarnrc .yarnrc.yml .pnp.cjs .pnp.loader.mjs
    pnpm-lock.yaml pnpm-workspace.yaml .pnpmfile.cjs .pnpmfile.mjs pnpmfile.js bun.lock bun.lockb bunfig.toml""".split())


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


def decides_install(path):
    parts = path.split("/")
    return "node_modules" not in parts and (parts[-1].lower() in INSTALL or parts[-1].lower().endswith((".patch", ".tgz", ".tar.gz", ".tar")) or ".yarn" in parts)


def reaches(folder, file):
    """Is `file` in the package, or in a node_modules from it up, where node looks for what it loads?"""
    if file.startswith(folder + "/"):
        return True
    above, found, _rest = ("/" + file + "/").partition("/node_modules/")
    home = ("/" + folder + "/").partition("/node_modules/")[0]
    return bool(found) and (home + "/").startswith(above + "/")


def loaded_by(compiler, repo, files):
    """The first file of the change that the installed compiler is, or could load."""
    folders = {os.path.relpath(compiler, repo), os.path.relpath(os.path.realpath(compiler), os.path.realpath(repo))}
    return next((f for f in files for folder in folders if reaches(folder.replace(os.sep, "/"), f)), None)


def chosen_by_change(repo, files, paths):
    """Why the installed compiler may be the choice of the change under review; None when it is not."""
    found = next(filter(decides_install, sorted(files)), None)
    if found:
        return f"the change touches {found}, which decides the compiler that gets installed"
    for compiler in {cognitive.typescript_of(p, repo) for p in paths} - {None}:
        found = loaded_by(compiler, repo, sorted(files))
        if found:
            return f"the change touches {found}, which the installed compiler is or loads"
    return None


def base_locks_parser(repo, base):
    """Does the lockfile of the base install, at the root, a typescript with a parser API (version 6 or older)?"""
    if not git(repo, "ls-tree", "--name-only", base, "--", "package-lock.json"):
        return False
    try:
        lock = json.loads(git(repo, "show", f"{base}:package-lock.json"))
        found = [(lock.get("packages") or {}).get("node_modules/" + n) or (lock.get("dependencies") or {}).get(n) or {}
                 for n in ("typescript", "@typescript/typescript6")]
        return any(int(p["version"].split(".")[0]) <= 6 for p in found if "version" in p)
    except (ValueError, AttributeError, TypeError):
        return False


def recipe(repo, base):
    """One line that installs a compiler the change did not choose, outside the tree."""
    if base_locks_parser(repo, base):
        install = f'git -C {shlex.quote(repo)} archive {base} | tar -x -C "$d" && (cd "$d" && npm ci --ignore-scripts)'
    else:
        install = '(cd "$d" && npm install --prefix "$d" --ignore-scripts typescript@6.0.3)'
    return f'd=$(mktemp -d) && {install}, then run this again with --compiler "$d/node_modules"'


def trusted_compiler(repo, node_modules):
    """The typescript of a folder the caller vouches for; it and what it loads are outside the tree under review."""
    tree = os.path.realpath(repo)
    parts = [node_modules] + [os.path.join(node_modules, *n.split("/")) for n in
                              ("typescript", "@typescript", "@typescript/typescript6", "@typescript/old")]
    if any((os.path.realpath(p) + os.sep).startswith(tree + os.sep) for p in parts):
        die(f"--compiler {node_modules} is inside the tree under review: install it from the base, in another folder")
    found = next((folder for folder, _version, parser in cognitive.packages(os.path.abspath(node_modules)) if parser), None)
    return found or die(f"--compiler {node_modules} holds no typescript with a parser API (version 6 or older)")


def generated_list(repo, base):
    """`quality.generated` of the profile the base has: paths from the root. The change does not write its own list."""
    for name, heading in ((".agent/profile.md", ""), ("CLAUDE.md", "## Profile"), ("AGENTS.md", "## Profile")):
        if not git(repo, "ls-tree", "--name-only", base, "--", name):
            continue
        text = git(repo, "show", f"{base}:{name}").decode("utf-8", "replace")
        text = text.partition(heading)[2] if heading else text
        block = re.search(r"^quality:.*\n((?:[ \t]+.*\n?|\s*\n)*)", text, re.M)
        listed = block and re.search(r"^\s+generated:\s*\[(.*?)\]", block.group(1), re.M)
        if block or not heading:
            return [x.strip().strip("\"'") for x in listed.group(1).split(",") if x.strip().strip("\"'")] if listed else []
    return []


class Measured:
    """The functions of each side, and everything that has no number, by its reason."""

    def __init__(self, repo, base, files, compiler):
        self.repo, self.commit, self.files, self.compiler = repo, base, files, compiler
        self.base, self.head, self.missed, self.broken, self.skipped = [], [], [], {}, Counter()
        self.no_meter, self.read_files = [], 0          # files of a language with no meter; files that got a number
        for language, paths in self.by_language().items():
            self.read(language, paths)

    def by_language(self):
        found, generated = {}, generated_list(self.repo, self.commit)
        for path in sorted(self.files):
            name, extension = os.path.basename(path), os.path.splitext(path)[1].lower()
            language = cognitive.LANGUAGES.get(extension)
            if any(path == g or path.startswith(g.rstrip("/") + "/") for g in generated):
                self.skipped["generated"] += 1
            elif language:
                found.setdefault(language, []).append(path)
            elif extension in NO_FUNCTIONS or name in NAMES_NO_FUNCTIONS:
                self.skipped[extension or name] += 1
            elif self.files[path][0] != "D" and not os.path.islink(os.path.join(self.repo, path)):
                self.no_meter.append(f"{path}, no meter here for {extension or 'a file with no extension'}")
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

    def results(self, language, paths, sources):
        ours = language not in ("typescript", "javascript") or self.compiler
        refused = None if ours else chosen_by_change(self.repo, self.files, paths)
        try:
            if refused:
                raise cognitive.NoCompiler(language, refused)
            return cognitive.measure(language, [(path, text) for _now, path, text in sources], self.repo, self.compiler)
        except cognitive.NoCompiler as e:
            raise cognitive.NotMeasured(language, f"{e.args[1]}: {recipe(self.repo, self.commit)}") from None

    def read(self, language, paths):
        sources = self.sources(paths)
        try:
            results = self.results(language, paths, sources)
        except cognitive.NotMeasured as e:
            if any(now for now, _path, _text in sources):   # a deleted file judges nothing; it only holds the old
                self.missed.append(str(e))                  # functions of a file that changed language (.js to .ts)
            return
        for (now, path, text), result in zip(sources, results):
            if isinstance(result, list):
                self.read_files += now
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


def verdict(rows, measured):
    """(result, words of the last line). `ok` alone is only for a change measured whole."""
    out, read = len(measured.no_meter), measured.read_files
    if rows:
        return "fail", f"FAIL {len(rows)} function(s)" + (f", {out} file(s) NOT measured" if out else "")
    if measured.missed or out and not read:
        return "not measured", "not measured"
    if out:
        return "partial", f"partial, no worse function in {read} measured file(s), {out} NOT measured: read them by hand"
    return "ok", "ok"


def report(rows, missed, last):
    lines = ["file:line | function | base | now"] if rows else []
    lines += [line_of(r) for r in rows] + [f"not measured: {m}" for m in missed] + [last]
    print("\n".join(clean(x) for x in lines))


def main():
    ap = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    ap.add_argument("--repo", required=True, help="the worktree to measure")
    ap.add_argument("--base", required=True, help="the target branch, fetched (origin/main)")
    ap.add_argument("--max", type=int, default=15, help="limit per function (default 15, the default of the server)")
    ap.add_argument("--compiler", metavar="NODE_MODULES", help="a node_modules installed from the base, outside the tree")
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
    measured = Measured(repo, base, files, a.compiler and trusted_compiler(repo, a.compiler))
    rows = compare(measured, a.max)
    result, words = verdict(rows, measured)
    missed = measured.missed + measured.no_meter
    if a.json:
        print(json.dumps({"result": result, "base": base, "head": now, "limit": a.max, "functions": len(measured.head),
                          "files": len(files), "rows": rows, "not_measured": missed,
                          "not_counted": dict(measured.skipped)}, indent=2))
    else:
        left = ", ".join(f"{n} {k}" if k == "generated" else f"{k} {n}" for k, n in sorted(measured.skipped.items()))
        report(rows, missed,
               f"function delta: {words}; limit {a.max}, {len(measured.head)} functions, {len(files)} files against "
               f"{base[:12]} ({a.base} of {day})" + (f"; not counted: {left}" if left else ""))
    return {"ok": 0, "partial": 0, "fail": 1, "not measured": 2}[result]


if __name__ == "__main__":
    sys.exit(main())
