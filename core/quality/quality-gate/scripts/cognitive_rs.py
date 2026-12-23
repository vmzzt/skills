#!/usr/bin/env python3
"""Cognitive complexity per function of Rust, on the tree `rustc -Zunpretty=ast-tree` prints (cognitive.py calls it).

The option is not stable: RUSTC_BOOTSTRAP=1 opens it on the toolchain the project already has, and the text it
prints may change with a release. So every run first measures SAMPLE, whose value is known: another value, or a
line this file does not understand, is Unreadable (not measured), never a wrong number.
rustc runs in an empty folder: a rust-toolchain.toml of the change under review does not choose what runs.
"""
import os
import re
import subprocess
import sys
import tempfile

# [paper] sumOfPrimes, 7 (p. 10); a closure that holds an `if`, 2 (p. 9); two operators, 2 (p. 8)
SAMPLE = ("""fn known(max: i32, a: bool, b: bool) {
    'out: for i in 1..=max { for j in 2..i { if i % j == 0 { continue 'out; } } }
    let f = || { if a { } };
    let g = a && b || a;
}
""", 11)
OPEN = re.compile(r"^(?:([\w#]+): )?([\w:]*) ?([{(\[])$")
SPAN = re.compile(r":(\d+):\d+: (\d+):\d+")
NESTS = {"While", "ForLoop", "Loop", "Match"}


class Unreadable(Exception):
    pass


class Node:
    """`Name {field: value}`, `Name(value)` or `[value]` of the dump; a leaf is its text."""
    __slots__ = ("name", "kind", "items")

    def __init__(self, name, kind):
        self.name, self.kind, self.items = name, kind, []

    def get(self, field):
        return next((v for f, v in self.items if f == field), None)

    def values(self):
        return [v for _f, v in self.items]


def parse(dump):
    root = Node("", "")
    stack = [root]
    for line in dump.splitlines():
        text = line.strip()
        opened = OPEN.match(text)
        if text.rstrip(",") in ("}", ")", "]") and len(stack) > 1:
            stack.pop()
        elif opened:
            node = Node(opened.group(2), opened.group(3))
            stack[-1].items.append((opened.group(1), node))
            stack.append(node)
        elif text.endswith(","):
            field, colon, value = text[:-1].partition(": ")
            stack[-1].items.append((field, value) if colon else (None, text[:-1]))
        elif text:
            raise Unreadable(f"line not understood: {text[:80]}")
    if len(stack) != 1 or len(root.items) != 1:
        raise Unreadable("the tree does not close")
    return root.items[0][1]


def expression(node):
    """(name, node) of an expression: `Expr {kind: If(...)}` gives ("If", the If node)."""
    if not (isinstance(node, Node) and node.name == "Expr" and node.kind == "{"):
        return None, None
    kind = node.get("kind")
    return (kind.name, kind) if isinstance(kind, Node) else (kind, None)


def logical(node):
    """`&&` or `||` between two values; the `&&` of a let chain joins patterns and gives no point."""
    name, kind = expression(node)
    if name != "Binary":
        return None
    operator, left, right = kind.values()
    operator = operator.get("node")
    chain = operator == "And" and (expression(right)[0] == "Let" or let_chain(left))
    return operator if operator in ("And", "Or") and not chain else None


def let_chain(node):
    name, kind = expression(node)
    if name == "Let":
        return True
    if name != "Binary" or kind.values()[0].get("node") != "And":
        return False
    return any(let_chain(side) for side in kind.values()[1:])


class Score:
    def __init__(self, function):
        self.total, self.joined = 0, set()
        self.visit(function.get("body"), 0)

    def children(self, node, nest):
        for value in node.values():
            self.visit(value, nest)

    def visit(self, node, nest):
        if not isinstance(node, Node):
            return
        if node.name == "Fn" and node.kind == "{":      # a function inside the function: one level deeper
            return self.children(node, nest + 1)
        name, kind = expression(node)
        if name == "If":
            self.total += 1 + nest
            return self.branches(kind, nest)
        if name in NESTS:
            self.total += 1 + nest
            nest += 1
        elif name == "Closure":
            nest += 1
        elif name in ("Break", "Continue") and isinstance(kind, Node):
            jump = kind.values()[0] if kind.values() else None
            self.total += isinstance(jump, Node) and jump.name == "Some" and "label(" in str(jump.values()[0])
        elif id(node) not in self.joined and logical(node):
            operators = self.sequence(node)
            self.total += sum(1 for i, op in enumerate(operators) if i == 0 or operators[i - 1] != op)
        self.children(node, nest)

    def branches(self, kind, nest):
        condition, then, other = kind.values()
        self.visit(condition, nest + 1)
        self.visit(then, nest + 1)
        if isinstance(other, Node):
            self.total += 1
            other = other.values()[0]
            name, chained = expression(other)
            if name == "If":
                self.branches(chained, nest)
            else:
                self.visit(other, nest + 1)

    def sequence(self, node):
        """Operators from left to right; parentheses are a node of their own, so they start another sequence."""
        operator = logical(node)
        if not operator:
            return []
        self.joined.add(id(node))
        _operator, left, right = expression(node)[1].values()
        return [*self.sequence(left), operator, *self.sequence(right)]


def last_ident(node):
    """The name in a type or a path: the last `ident` in it, not one of its generic arguments."""
    found = None
    for field, value in ((f, v) for f, v in node.items if f != "args") if isinstance(node, Node) else []:
        found = (bare(value) if field == "ident" and isinstance(value, str) else last_ident(value)) or found
    return found


def bare(ident):
    """`name#0` of the dump is `name`."""
    return re.sub(r"#\d+$", "", ident)


def item(node):
    """(kind, inner) of an item: `Item {kind: Fn(Fn {...})}` gives the Fn( node and the Fn { node in it."""
    kind = node.get("kind") if node.kind == "{" else None
    if not isinstance(kind, Node):
        return None, None
    return kind, next((v for v in kind.values() if isinstance(v, Node)), None)


def holder(node):
    """Name an `impl`, a trait or a module gives to what it holds."""
    kind, inner = item(node)
    if not kind or kind.name not in ("Impl", "Trait", "Mod"):
        return None
    if kind.name == "Impl" and inner:
        return last_ident(inner.get("self_ty"))
    names = [v for n in (inner, kind, node) if n for f, v in n.items
             if isinstance(v, str) and (f == "ident" or f is None and re.search(r"\w#\d+$", v))]  # `Mod(Default, name#0, ...)`
    return bare(names[0]) if names else None


def function(node, inner, holders):
    span = SPAN.search(node.get("span") or "")
    if not span:
        raise Unreadable("a function with no position")
    name = bare(inner.get("ident") or node.get("ident") or "?")
    return {"name": "::".join([*holders, name]), "line": int(span.group(1)), "end": int(span.group(2)),
            "score": Score(inner).total}


def functions(tree, holders=()):
    """The outer functions of the file; what a function holds is in its own score."""
    found = []
    for node in (v for v in tree.values() if isinstance(v, Node)):
        kind, inner = item(node)
        if kind and kind.name == "Fn" and inner:
            found += [function(node, inner, holders)] if isinstance(inner.get("body"), Node) else []
        else:
            name = holder(node)
            found += functions(node, (*holders, name) if name else holders)
    return found


def edition(path, repo):
    """`edition` of the nearest Cargo.toml that names one; 2021 when none does."""
    folder = os.path.dirname(path)
    while True:
        try:
            with open(os.path.join(repo, folder, "Cargo.toml"), encoding="utf-8", errors="replace") as f:
                named = re.search(r'^\s*edition\s*=\s*"(20\d\d)"', f.read(), re.M)
        except OSError:
            named = None
        if named or not folder:
            return named.group(1) if named else "2021"
        folder = os.path.dirname(folder)


def measure(rustc, sources, repo):
    env = dict(os.environ, RUSTC_BOOTSTRAP="1")
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 20000))
    with tempfile.TemporaryDirectory(prefix="cognitive-rs-") as folder:
        file = os.path.join(folder, "m.rs")

        def one(text, year):
            with open(file, "w", encoding="utf-8") as f:
                f.write(text)
            r = subprocess.run([rustc, "-Zunpretty=ast-tree", "--edition", year, "m.rs"], capture_output=True,
                               encoding="utf-8", errors="replace", env=env, cwd=folder)
            if r.returncode != 0:
                at = re.search(r"m\.rs:(\d+):", r.stderr)
                first = next((x for x in r.stderr.splitlines() if x.startswith("error")), "rustc failed")
                return f"{at.group(1)}, {first[:160]}" if at else Unreadable(first[:160])
            try:
                return functions(parse(r.stdout))
            except (AttributeError, IndexError, TypeError, ValueError, StopIteration):
                raise Unreadable("the tree has another shape") from None

        try:
            sample = one(SAMPLE[0], "2021")
        except OSError as e:
            raise Unreadable(e.strerror) from None
        if isinstance(sample, Unreadable):
            raise sample
        if not isinstance(sample, list) or [f["score"] for f in sample] != [SAMPLE[1]]:
            raise Unreadable("this rustc prints a syntax tree this script does not read (the known sample came out wrong)")
        results = [one(text, edition(path, repo)) for path, text in sources]
    failed = next((r for r in results if isinstance(r, Unreadable)), None)
    if failed:
        raise failed
    return results


if __name__ == "__main__":
    print("cognitive_rs.py is a part of cognitive.py: run function_delta.py --repo WORKTREE --base REF", file=sys.stderr)
    sys.exit(2)
