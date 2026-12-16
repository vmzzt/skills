#!/usr/bin/env python3
"""env_parity.py: every environment variable the diff starts reading must exist in every environment.

Usage: env_parity.py <repo> <base-ref> --env NAME=PATH [--env NAME=PATH ...] [--ignore VAR ...]

Reads the added lines of `git diff <merge-base>..HEAD`, collects variable names read through common
APIs (process.env, os.environ, os.getenv, getenv, env::var, GetEnvironmentVariable, config get),
and looks for a DEFINITION of each name in every PATH (file or directory, read recursively, without
example or template files such as `.env.example` or `deploy.sample.yaml`): a line
`NAME=`, `export NAME=`, `NAME:` or `NAME =` (env, yaml, toml, tfvars), `"NAME":` (json), `- name: NAME`
(Kubernetes env) or `ENV NAME` (Dockerfile). A comment (#, //, ;), text that spans lines (a YAML
block scalar `note: |` with or without a tag or anchor, a quoted string over several lines in YAML or
.env, a TOML multi-line string) or any other mention defines nothing.
PATH may live in another repository (the deploy or config repo). Exit 0: every name defined in every
environment. Exit 1: a name is missing somewhere (table printed). Exit 2: usage error or a file under
PATH that cannot be read (an environment not read is not covered, never ok).
"""
import argparse, os, re, subprocess, sys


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

PATTERNS = [
    r"process\.env\.([A-Z][A-Z0-9_]+)", r"process\.env\[['\"]([A-Z][A-Z0-9_]+)['\"]\]",
    r"os\.environ\[['\"]([A-Z][A-Z0-9_]+)['\"]\]", r"os\.environ\.get\(\s*['\"]([A-Z][A-Z0-9_]+)['\"]",
    r"os\.getenv\(\s*['\"]([A-Z][A-Z0-9_]+)['\"]", r"\bgetenv\(\s*['\"]([A-Z][A-Z0-9_]+)['\"]",
    r"env::var\(\s*\"([A-Z][A-Z0-9_]+)\"", r"GetEnvironmentVariable\(\s*\"([A-Z][A-Z0-9_]+)\"",
    r"config(?:Service)?\.get(?:<[^>]*>)?\(\s*['\"]([A-Z][A-Z0-9_]+)['\"]",
]
RX = [re.compile(p) for p in PATTERNS]


def git(repo, *args):
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    if r.returncode:
        print(f"env_parity: git {' '.join(args)} failed: {r.stderr.strip()}", file=sys.stderr)
        sys.exit(2)
    return r.stdout


def names_in_diff(repo, base):
    mb = git(repo, "merge-base", base, "HEAD").strip()
    diff = git(repo, "diff", "-U0", f"{mb}..HEAD")
    found = set()
    for line in diff.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            for rx in RX:
                found.update(rx.findall(line))
    return found


EXAMPLE = re.compile(r"(^|[._-])(example|sample|template|dist|tmpl)([._-]|$)", re.I)


def text_of(path):
    """Text of the effective configuration: a file, or every file of a folder except examples and
    templates (deploy.example.yaml, .env.example, values.sample.yaml, app.env.template, *.dist),
    which are listed on stderr as not read: they define nothing that is deployed."""
    if os.path.isfile(path):
        paths = [path]
    else:
        paths = []
        for d, _, fs in os.walk(path):
            if "/.git" in d:
                continue
            for f in fs:
                if EXAMPLE.search(f):
                    print(f"env_parity: {os.path.join(d, f)} is an example or template; not read", file=sys.stderr)
                else:
                    paths.append(os.path.join(d, f))
    out = []
    for p in paths:
        try:
            with open(p, errors="ignore") as fh:
                out.append(fh.read())
        except OSError as e:
            print(f"env_parity: cannot read {p}: {e.strerror}; that environment is not covered", file=sys.stderr)
            sys.exit(2)
    return SEP.join(out)


SEP = "\n\0file\0\n"  # between two files: a string left open in one never swallows the next
COMMENT = re.compile(r"^\s*(#|//|;)")


def defined(name, text):
    """True when a non-comment line defines the name (assignment, key, k8s env name, Dockerfile ENV)."""
    n = re.escape(name)
    rx = re.compile(rf"^\s*(?:export\s+)?{n}\s*[=:]|(?:^|[{{,])\s*[\"']{n}[\"']\s*:|"
                    rf"^\s*-?\s*name\s*:\s*[\"']?{n}[\"']?\s*$|^\s*ENV\s+{n}(?:[\s=]|$)")
    return any(rx.search(line) for line in config_lines(text) if not COMMENT.match(line))


BLOCK = re.compile(r"""^(\s*)(?:-\s+)*(?:(?:"[^"]*"|'[^']*'|[^\s#'"-][^#]*?|-[^\s#][^#]*?)\s*:\s*)?"""
                   r"""(?:(?:!\S*|&\S+)\s+)*[|>][-+0-9]*\s*(?:#.*)?$""")
OPENS = re.compile(r"""(?:[:=]\s*|^\s*(?:-\s+)+)("{3}|'{3}|"|')""")


def open_quote(line):
    """The quote a value of this line opens and leaves open at its end, or None."""
    m = OPENS.search(line)
    if not m:
        return None
    return None if closes(line[m.end():], m.group(1)) else m.group(1)


def closes(rest, q):
    """True when `rest` holds the end of a string opened by q (backslash escapes in "", '' in '')."""
    if len(q) == 3:
        return q in rest
    i = 0
    while i < len(rest):
        c = rest[i]
        if q == '"' and c == "\\":
            i += 2
            continue
        if c == q:
            if q == "'" and rest[i + 1:i + 2] == "'":
                i += 2
                continue
            return True
        i += 1
    return False


def config_lines(text):
    """Lines that can define config. Text that spans lines is data such as an annotation, never a key:
    a YAML block scalar (`key: |`, `key: !!str >-`, `key: &a |`, `- |`: the more indented lines under
    it) and a string left open at the end of its line (YAML or .env quotes, TOML triple quotes: the
    lines up to its end)."""
    out, block, quote = [], None, None
    for line in text.splitlines():
        if line == "\0file\0":
            block = quote = None
            continue
        if quote is not None:
            if closes(line, quote):
                quote = None
            continue
        indent = len(line) - len(line.lstrip())
        if block is not None:
            if not line.strip() or indent > block:
                continue
            block = None
        out.append(line)
        if COMMENT.match(line):
            continue
        m = BLOCK.match(line)
        if m:
            block = len(m.group(1))
            continue
        quote = open_quote(line)
    return out


def main():
    ap = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("repo"); ap.add_argument("base")
    ap.add_argument("--env", action="append", default=[], metavar="NAME=PATH")
    ap.add_argument("--ignore", action="append", default=[])
    a = ap.parse_args()
    if not os.path.isdir(a.repo):
        ap.error(f"repository not found: {a.repo}")
    envs = []
    for e in a.env:
        if "=" not in e:
            ap.error(f"--env needs NAME=PATH, got {e!r}")
        n, p = e.split("=", 1)
        if not os.path.exists(p):
            ap.error(f"path not found for {n}: {p}")
        envs.append((n, text_of(p)))
    if not envs:
        ap.error("at least one --env NAME=PATH")
    names = sorted(names_in_diff(a.repo, a.base) - set(a.ignore))
    if not names:
        print("no new environment variable read in the diff"); return 0
    missing = 0
    print("| variable | " + " | ".join(n for n, _ in envs) + " |")
    for v in names:
        row = []
        for _, txt in envs:
            ok = defined(v, txt)
            missing += not ok
            row.append("ok" if ok else "MISSING")
        print(f"| {v} | " + " | ".join(row) + " |")
    print(f"missing={missing}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
