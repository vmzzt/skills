#!/usr/bin/env python3
"""Cognitive complexity per function, on the syntax tree of the compiler each project already has.

  python      `ast` of the running Python            typescript, javascript  the project's own `typescript`
  csharp      Roslyn of the installed .NET SDK       rust                    `rustc -Zunpretty=ast-tree`

The count is the one of rule S3776 in the analyzer a quality server runs for that language; what adds a
point and where it departs from the paper: ../references/cognitive.md. Nothing is downloaded or installed.

Usage: cognitive.py FILE...     one line per function: file:line | function | score
Exit 0 measured, 2 usage error or something not measured ("not measured: <language>, <what to install>").
As a module (function_delta.py): measure(language, [(path, text)], repo) returns, per source, the list of
functions or "<line>, <message>" when it does not parse; NotMeasured says what to install.
"""
import ast
import functools
import glob
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import warnings

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
LANGUAGES = {".py": "python", ".pyi": "python", ".ts": "typescript", ".tsx": "typescript", ".mts": "typescript",
             ".cts": "typescript", ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript",
             ".cjs": "javascript", ".cs": "csharp", ".rs": "rust"}


class NotMeasured(Exception):
    """No meter reads this language here. args: language, what to install."""

    def __str__(self):
        return ", ".join(self.args)


def run(language, install, cmd, stdin=None, env=None, cwd=None):
    """A meter that is missing or crashed measured nothing: never an empty result."""
    try:
        r = subprocess.run(cmd, input=stdin, capture_output=True, encoding="utf-8", errors="replace", env=env,
                           cwd=cwd, timeout=600)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise NotMeasured(language, f"{install} ({os.path.basename(cmd[0])}: {e.__class__.__name__})") from None
    if r.returncode != 0:
        said = (r.stderr or r.stdout).strip().splitlines() or ["no message"]
        why = next((x for x in said if re.search(r"\berror\b|Error:", x)), said[0]).strip()
        raise NotMeasured(language, f"{install} (exit {r.returncode}: {why[:160]})")
    return r.stdout


# Python: the standard library ------------------------------------------------------------------------

FUNCTION = (ast.FunctionDef, ast.AsyncFunctionDef)
LOOP = (ast.For, ast.AsyncFor, ast.While)
TRY = (ast.Try, getattr(ast, "TryStar", ast.Try))


class PythonFunction:
    """Score of one outer function; the functions inside it add to it, one level deeper."""

    def __init__(self, node, lines):
        self.lines, self.total, self.joined = lines, 0, set()
        self.children(node, 0, node)

    def children(self, node, nest, holder):
        for child in ast.iter_child_nodes(node):
            self.visit(child, nest, holder)

    def all(self, nodes, nest, holder):
        for node in nodes:
            self.visit(node, nest, holder)

    def otherwise(self, nodes, nest, holder):
        """The `else` of an if, a loop or a try: one point, one level deeper."""
        if nodes:
            self.total += 1
            self.all(nodes, nest + 1, holder)

    def visit(self, node, nest, holder):
        for kinds, count in self.RULES:
            if isinstance(node, kinds):
                return count(self, node, nest, holder)
        self.children(node, nest, holder)

    def function(self, node, nest, holder):
        if not isinstance(holder, FUNCTION):
            nest = 0                                    # a method of a class inside the function
        elif not self.only_wraps(holder, node):
            nest += 1
        self.children(node, nest, node)

    def class_(self, node, _nest, _holder):
        self.children(node, 0, node)

    def condition(self, node, nest, holder):
        self.total += 1 + nest
        self.branches(node, nest, holder)

    def loop(self, node, nest, holder):
        self.total += 1 + nest
        self.all([node.test] if isinstance(node, ast.While) else [node.target, node.iter], nest, holder)
        self.all(node.body, nest + 1, holder)
        self.otherwise(node.orelse, nest, holder)

    def attempt(self, node, nest, holder):
        self.all(node.body, nest, holder)
        for handler in node.handlers:
            self.total += 1 + nest
            self.children(handler, nest + 1, holder)
        self.otherwise(node.orelse, nest, holder)
        self.all(node.finalbody, nest, holder)

    def ternary(self, node, nest, holder):
        self.total += 1 + nest
        self.children(node, nest + 1, holder)

    def case(self, node, nest, holder):
        self.all([node.guard] if node.guard else [], nest, holder)
        self.all(node.body, nest + 1, holder)

    def sequence(self, node, nest, holder):
        if node not in self.joined:
            operators = self.operators(node)
            self.total += sum(1 for i, op in enumerate(operators) if i == 0 or operators[i - 1] != op)
        self.children(node, nest, holder)

    def branches(self, node, nest, holder):
        self.visit(node.test, nest, holder)
        self.all(node.body, nest + 1, holder)
        first = node.orelse[0] if node.orelse else None
        if isinstance(first, ast.If) and self.lines[first.lineno - 1][first.col_offset:].startswith(b"elif"):
            self.total += 1
            self.branches(first, nest, holder)
        else:
            self.otherwise(node.orelse, nest, holder)

    @staticmethod
    def only_wraps(holder, inner):
        """A decorator: the function holds nothing but the inner one and `return <name>`."""
        return all(s is inner or isinstance(s, ast.Return) and isinstance(s.value, ast.Name) for s in holder.body)

    def operators(self, node):
        """`and`/`or` from left to right; parentheses start a sequence of their own."""
        found = []
        for i, value in enumerate(node.values):
            if i:
                found.append(type(node.op))
            if isinstance(value, ast.BoolOp) and not self.grouped(node, i):
                self.joined.add(value)
                found += self.operators(value)
        return found

    def grouped(self, node, i):
        value = node.values[i]
        if i == 0:
            return (value.lineno, value.col_offset) != (node.lineno, node.col_offset)
        before = node.values[i - 1]
        between = list(self.lines[before.end_lineno - 1:value.lineno])
        between[-1] = between[-1][:value.col_offset]
        between[0] = between[0][before.end_col_offset:]
        return any(b"(" in line.split(b"#")[0] for line in between)

    RULES = ((FUNCTION, function), (ast.ClassDef, class_), (ast.If, condition), (LOOP, loop), (TRY, attempt),
             (ast.IfExp, ternary), (getattr(ast, "match_case", ()), case), (ast.BoolOp, sequence))


def python(sources, _repo):
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 20000))
    return [python_file(text) for _path, text in sources]


def python_file(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(text)
    except SyntaxError as e:
        return f"{e.lineno or 1}, {e.msg} (Python {sys.version_info[0]}.{sys.version_info[1]})"
    except (ValueError, RecursionError, MemoryError) as e:
        return f"1, {e.__class__.__name__}"
    lines = [line.encode("utf-8", "replace") for line in text.split("\n")]
    found = []

    def outer(node, names):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, FUNCTION):
                found.append({"name": ".".join([*names, child.name]), "line": child.lineno, "end": child.end_lineno,
                              "score": PythonFunction(child, lines).total})
            else:
                outer(child, [*names, child.name] if isinstance(child, ast.ClassDef) else names)

    outer(tree, [])
    return found


# TypeScript and JavaScript: the project's own compiler ------------------------------------------------

@functools.lru_cache(maxsize=None)
def main_checkout(repo):
    """The checkout a linked worktree came from: its node_modules serve the worktree that has none."""
    r = subprocess.run(["git", "-C", repo, "rev-parse", "--path-format=absolute", "--git-common-dir"],
                       capture_output=True, text=True)
    return os.path.dirname(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else repo


def compilers(path, repo):
    """Every typescript from the file up, as node looks for it, in the worktree and then in its main checkout:
    (folder, version, has the parser API). Version 7 is a native program without it; its publisher offers
    version 6 beside it as @typescript/typescript6."""
    folders = [os.path.dirname(path)]
    while folders[-1]:
        folders.append(os.path.dirname(folders[-1]))
    for root in dict.fromkeys((repo, main_checkout(repo))):
        for folder in folders:
            for name in ("typescript", os.path.join("@typescript", "typescript6")):
                found = os.path.join(root, folder, "node_modules", name)
                try:
                    with open(os.path.join(found, "package.json"), encoding="utf-8") as f:
                        package = json.load(f)
                except (OSError, ValueError):
                    continue
                yield found, package.get("version", "of unknown version"), bool(package.get("main"))


def typescript_of(path, repo):
    """The nearest one that this script can read with."""
    return next((folder for folder, _version, parser in compilers(path, repo) if parser), None)


def typescript(sources, repo, language="typescript"):
    install = "install node, and typescript in the project (npm ci, or npm install --save-dev typescript)"
    if not shutil.which("node"):
        raise NotMeasured(language, install)
    by_compiler = {}
    for i, (path, _text) in enumerate(sources):
        by_compiler.setdefault(typescript_of(path, repo), []).append(i)
    if None in by_compiler:
        path = sources[by_compiler[None][0]][0]
        native = next((version for _folder, version, _parser in compilers(path, repo)), None)
        raise NotMeasured(language, f"typescript {native} has no parser API for node; add version 6 beside it "
                                    f"(npm install --save-dev @typescript/typescript6)" if native
                          else f"{install}; none found for {path}")
    results = [None] * len(sources)
    for compiler, items in by_compiler.items():
        given = json.dumps([{"path": sources[i][0], "text": sources[i][1]} for i in items])
        out = run(language, install, ["node", os.path.join(HERE, "cognitive_ts.cjs"), compiler], given,
                  cwd=tempfile.gettempdir())
        for i, result in zip(items, json.loads(out), strict=True):
            results[i] = result.get("error") or result["functions"]
    return results


def javascript(sources, repo):
    return typescript(sources, repo, "javascript")


# C#: Roslyn of the .NET SDK ---------------------------------------------------------------------------

def newest(pattern):
    """The path with the highest version number in it."""
    return max(glob.glob(pattern), key=lambda p: [int(n) for n in re.findall(r"\d+", p)], default=None)


def csharp(sources, _repo):
    install = "install the .NET SDK (dotnet, 8 or newer)"
    on_path = shutil.which("dotnet")                # a system SDK is here too: the link leads to its folder
    roots = [os.environ.get("DOTNET_ROOT"), on_path and os.path.dirname(os.path.realpath(on_path)),
             os.path.join(HOME, ".dotnet")]
    exe = "dotnet.exe" if os.name == "nt" else "dotnet"
    for root in filter(None, roots):
        csc = newest(os.path.join(root, "sdk", "*", "Roslyn", "bincore", "csc.dll"))
        if csc and os.path.isfile(os.path.join(root, exe)):
            break
    else:
        raise NotMeasured("csharp", install)
    dotnet, roslyn = os.path.join(root, exe), os.path.dirname(csc)
    major = re.search(r"[\\/]sdk[\\/](\d+)\.", csc).group(1)
    runtime = newest(os.path.join(root, "shared", "Microsoft.NETCore.App", f"{major}.*"))
    if not runtime:
        raise NotMeasured("csharp", f"{install} (the SDK {major} has no runtime {major} beside it)")
    parts = ("System.Private.CoreLib", "System.Runtime", "System.Collections", "System.Collections.Immutable",
             "System.Console", "System.Linq", "System.Memory", "System.Text.Json", "System.Threading", "System.Threading.Thread",
             "System.Text.Encoding.Extensions", "netstandard")
    refs = [os.path.join(runtime, p + ".dll") for p in parts]
    refs += [os.path.join(roslyn, p) for p in ("Microsoft.CodeAnalysis.dll", "Microsoft.CodeAnalysis.CSharp.dll")]
    env = dict(os.environ, DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1")
    with tempfile.TemporaryDirectory(prefix="cognitive-cs-") as d:
        dll = os.path.join(d, "cognitive_cs.dll")
        run("csharp", install, [dotnet, "exec", csc, "-nologo", "-noconfig", "-nostdlib", "-optimize", f"-out:{dll}",
                                *(f"-r:{r}" for r in refs if os.path.isfile(r)), os.path.join(HERE, "cognitive_cs.cs")],
            env=env, cwd=d)
        given = json.dumps([{"path": p, "text": t} for p, t in sources])
        out = run("csharp", install, [dotnet, "exec", "--runtimeconfig", os.path.join(roslyn, "csc.runtimeconfig.json"),
                                      dll, roslyn], given, env=env, cwd=d)
    return [r.get("error") or r["functions"] for r in json.loads(out)]


# Rust: the tree rustc prints --------------------------------------------------------------------------

def rust(sources, repo):
    spec = importlib.util.spec_from_file_location("cognitive_rs", os.path.join(HERE, "cognitive_rs.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    install = "install the Rust toolchain (rustup)"
    exe = next(filter(None, [shutil.which("rustc"), *glob.glob(os.path.join(HOME, ".cargo", "bin", "rustc*")),
                             *glob.glob(os.path.join(HOME, ".rustup", "toolchains", "*", "bin", "rustc*"))]), None)
    if not exe:
        raise NotMeasured("rust", install)
    try:
        return module.measure(exe, sources, repo)
    except module.Unreadable as e:
        raise NotMeasured("rust", f"{install}: {e}") from None


METERS = {"python": python, "typescript": typescript, "javascript": javascript, "csharp": csharp, "rust": rust}


def measure(language, sources, repo):
    return METERS[language](sources, repo) if sources else []


def decode(data):
    """Source bytes as text: two bytes per character when the mark says so, else UTF-8 (a stray byte stops no count)."""
    return data.decode("utf-16", "replace") if data[:2] in (b"\xff\xfe", b"\xfe\xff") else data.decode("utf-8-sig", "replace")


def score_file(path):
    """The functions of one file; OSError or NotMeasured when there is no number."""
    extension = os.path.splitext(path)[1].lower()
    with open(path, "rb") as f:
        text = decode(f.read())
    if extension not in LANGUAGES:
        raise NotMeasured(extension or "no extension", "no meter for it")
    result = measure(LANGUAGES[extension], [(os.path.basename(path), text)], os.path.dirname(os.path.abspath(path)))[0]
    if isinstance(result, str):
        raise NotMeasured(LANGUAGES[extension], f"line {result}")
    return result


def main(paths):
    asked = paths[:1] in (["-h"], ["--help"])
    if asked or not paths or paths[0].startswith("-"):
        print(__doc__.strip(), file=sys.stdout if asked else sys.stderr)
        return 0 if asked else 2
    code = 0
    for path in paths:
        try:
            for f in score_file(path):
                print(f"{path}:{f['line']} | {f['name']} | {f['score']}")
        except (OSError, NotMeasured) as e:
            print(f"not measured: {path}: {e}", file=sys.stderr)
            code = 2
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
