#!/usr/bin/env python3
"""Deterministic risk scan of a diff for the fast-lane skill.

Reads `git diff <merge-base>..<head>` of a local repo, matches changed paths against default
sensitive globs plus the repo's `.agent/risk-paths.json`, counts changed lines (without lockfiles and
generated files) and prints JSON with verified signals and the minimum level (R0 to R3) they force.

The config is read from the BASE ref, never from the head: a branch cannot change the rules
that judge it. A change to `.agent/risk-paths.json` itself is a T7 signal.

Standard library only. No network.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys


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

LEVELS = ["R0", "R1", "R2", "R3"]

DEFAULTS: dict[str, list[str]] = {
    "T5": ["**/billing/**"],
    "T3": [
        "**/migrations/**", "**/migrate/**", "**/alembic/**", "**/*.sql",
        "**/schema.prisma", "**/models.py", "**/models/**", "**/entities/**",
    ],
    "T4": [
        "**/auth/**", "**/*auth*.*", "**/security/**", "**/permission*", "**/polic*",
        "**/guard*", "**/session*", "**/crypto*", "**/rbac*", "**/tenant*",
        "**/secret*", "**/.env*", "**/vault*", "**/*.pem", "**/*.key",
    ],
    "T7": [
        ".github/**", "**/Dockerfile*", "**/docker-compose*", "**/*.tf", "**/terraform/**",
        "**/k8s/**", "**/helm/**", "**/deploy/**", "**/infra/**", ".gitlab-ci.yml",
        "**/CLAUDE.md", "**/AGENTS.md", "**/GEMINI.md", ".claude/**", ".agent-guard.json", ".agent/**",
        "scripts/agent_guard/**", "skills/**", "**/SKILL.md", "**/prompts/**", ".agents/**",
        ".codex/**", ".cursor/**", ".gemini/**", ".vscode/**", ".devcontainer/**", "**/.mcp.json",
    ],
}
HINTS: dict[str, list[str]] = {
    "T5": ["**/payment*", "**/invoice*", "**/pricing*"],
    "T8": [
        "**/package.json", "**/pyproject.toml", "**/requirements*.txt", "**/go.mod",
        "**/Cargo.toml", "**/*.csproj", "**/Gemfile",
    ],
    "T11": ["**/webhook*", "**/jobs/**", "**/tasks/**", "**/celery*", "**/cron*", "**/consumers/**"],
}
FORCES = {"T3": "R3", "T4": "R3", "T5": "R3", "T7": "R3", "T8": "R3", "T10": "R2", "T11": "R2",
          "T13": "R3", "T14": "R2", "T6": "R2"}
# Agent and harness config: never excludable, or a merged config could hide later edits to itself.
PROTECTED = {".github/**", "**/CLAUDE.md", "**/AGENTS.md", "**/GEMINI.md", ".claude/**", ".agent-guard.json",
             ".agent/**", "scripts/agent_guard/**", "**/SKILL.md", ".agents/**", ".codex/**", ".cursor/**",
             ".gemini/**", ".vscode/**", ".devcontainer/**", "**/.mcp.json"}
LOCKFILES = [
    "**/package-lock.json", "**/yarn.lock", "**/pnpm-lock.yaml", "**/poetry.lock", "**/uv.lock",
    "**/Pipfile.lock", "**/Cargo.lock", "**/go.sum", "**/Gemfile.lock", "**/packages.lock.json",
]
DOCS = ["**/*.md", "**/*.mdx", "**/*.rst", "docs/**", "**/LICENSE*"]
CONFIG_KEYS = {"version", "paths", "pii_paths", "services", "generated", "large_lines",
               "exclude_defaults"}
PATH_TRIGGERS = {"T3", "T4", "T5", "T7", "T8", "T11"}
SPLIT_LINES = 400  # above this many changed lines the work is split before review
TESTS = ["**/tests/**", "**/test/**", "**/__tests__/**", "**/test_*.py", "**/*_test.py",
         "**/*.test.*", "**/*.spec.*", "**/*Tests.cs", "**/*_test.go"]
# Added lines that weaken a test or a check (trigger 14, floor R2).
WEAKEN = re.compile(
    r"pytest\.mark\.(skip|xfail)|pytest\.(skip|xfail)\(|unittest\.skip|\.skipTest\("
    r"|\b(it|test|describe)\.(skip|only|todo)\(|\b[xf](it|describe)\("
    r"|#\s*noqa|type:\s*ignore|pragma:\s*no\s*cover|istanbul\s+ignore|c8\s+ignore"
    r"|@ts-(ignore|expect-error|nocheck)|eslint-disable|\[(Ignore|Skip)\b|Skip\s*=\s*\""
    r"|@Disabled\b|\bt\.Skip(f|Now)?\(")
# Added lines that are hard to reverse (trigger 13, forces R3).
IRREVERSIBLE = re.compile(
    r"\bDROP\s+(TABLE|COLUMN|SCHEMA|DATABASE)\b"
    r"|\bTRUNCATE\s+TABLE\b"
    r"|^\s*TRUNCATE\s+(ONLY\s+)?[\w.\"`]+(\s*,\s*[\w.\"`]+)*\s*(;|\bCASCADE\b|\bRESTART\b|\bCONTINUE\b)",
    re.IGNORECASE)
# SQL in a string inside code: upper-case TRUNCATE right after a quote (a CSS class is lower case).
TRUNCATE_IN_STRING = re.compile(r"[\"'`]\s*TRUNCATE\s+(ONLY\s+)?[\w.\"`{$%]")
TRUNCATE_HINT = re.compile(r"\bTRUNCATE\s+\S")
SQL_TRUNCATE = re.compile(r"\s*TRUNCATE\s+\w", re.IGNORECASE)  # in a .sql file, a statement
BULK_DELETE = re.compile(
    r"\bDELETE\s+FROM\b|\.delete\(\)|\.deleteMany\(|\.delete_many\(|\.remove\(\{\s*\}\)"
    r"|op\.drop_|drop_column|drop_table|drop_collection|\.drop\(\)|dropDatabase|dropCollection"
    r"|\bDROP\s+(INDEX|CONSTRAINT|VIEW|TYPE|SEQUENCE)\b|\brm\s+-[a-z]*r[a-z]*f|\bflushall\b",
    re.IGNORECASE)
# Data loss accepted on purpose by a tool flag: verified.
DATA_LOSS_FLAG = re.compile(r"--accept-data-loss|--force-reset|\bmigrate\s+reset\b")
# A coverage threshold or a test gate changed: the session checks if it went down.
THRESHOLD = re.compile(
    r"fail_under|cov-fail-under|coverageThreshold|minimum_coverage|min_coverage|--cov-fail"
    r"|coverage\.(branches|lines|functions|statements)|\b(branches|lines|functions|statements)\s*:\s*\d")
# A test function removed from a test file that stays: the session checks it was not a weakening.
TEST_DEF = re.compile(r"^\s*(async\s+)?def\s+test_|\b(it|test|describe)\s*\(|\[(Fact|Test|Theory)\b"
                      r"|^\s*func\s+Test|@Test\b")
# A whole added line that is a comment: a destructive SQL word there is not a statement.
COMMENT_LINE = re.compile(r"^\s*(#|//|--(\s|$)|/\*|\*(?!/)(\s|$)|<!--|REM\s)", re.IGNORECASE)
UNSUPPORTED = re.compile(r"[{}]|^\.?/")


def glob_to_regex(pattern: str) -> re.Pattern[str]:
    """Glob with `**` (any depth, also zero dirs), `*` and `?` (never across `/`)."""
    out = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("^" + "".join(out) + "$", re.IGNORECASE)


def matches(path: str, patterns: list[str]) -> str | None:
    """First pattern that matches the path or one of its parent folders."""
    parts = path.split("/")
    candidates = [path] + ["/".join(parts[:i]) for i in range(len(parts) - 1, 0, -1)]
    for p in patterns:
        rx = glob_to_regex(p)
        if any(rx.match(c) for c in candidates):
            return p
    return None


def git(repo: str, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", repo, *args], check=True, capture_output=True, text=True
    ).stdout


def git_exact(repo: str, *args: str) -> str:
    """Output decoded byte for byte: no newline translation, so a lone CR stays inside its line."""
    out = subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True).stdout
    return out.decode("utf-8", "surrogateescape")


def load_config(repo: str, base: str) -> dict:
    # Absent only when the base tree does not list it; a listed file that cannot be read is an error.
    listed = git(repo, "ls-tree", "--name-only", base, "--", ".agent/risk-paths.json").strip()
    if not listed:
        return {}
    raw = git(repo, "show", f"{base}:.agent/risk-paths.json")
    cfg = json.loads(raw)
    if not isinstance(cfg, dict):
        raise ValueError(".agent/risk-paths.json: must be a JSON object")
    if set(cfg) - CONFIG_KEYS:
        raise ValueError(f".agent/risk-paths.json: unknown keys {sorted(set(cfg) - CONFIG_KEYS)}")
    if cfg.get("version", 1) != 1:
        raise ValueError(".agent/risk-paths.json: version must be 1")
    paths = cfg.get("paths", {})
    if not isinstance(paths, dict):
        raise ValueError(".agent/risk-paths.json: paths must be an object of trigger -> globs")
    for trig, globs in paths.items():
        if trig not in PATH_TRIGGERS:
            raise ValueError(f".agent/risk-paths.json: paths.{trig} is not a path trigger")
        check_globs(f"paths.{trig}", globs)
    for key in ("services", "generated", "pii_paths"):
        check_globs(key, cfg.get(key, []))
    check_globs("exclude_defaults", cfg.get("exclude_defaults", []))
    known = {g for v in (*DEFAULTS.values(), *HINTS.values()) for g in v}
    for g in cfg.get("exclude_defaults", []):
        if g not in known:
            raise ValueError(f".agent/risk-paths.json: exclude_defaults: {g!r} is not a default glob")
        if g in PROTECTED:
            raise ValueError(f".agent/risk-paths.json: exclude_defaults: {g!r} is agent config and"
                             " cannot be excluded")
    lines = cfg.get("large_lines", 300)
    if not isinstance(lines, int) or isinstance(lines, bool) or lines < 1:
        raise ValueError(".agent/risk-paths.json: large_lines must be a positive integer")
    return cfg


def check_globs(name: str, globs: object) -> None:
    if not isinstance(globs, list) or not all(isinstance(g, str) and g for g in globs):
        raise ValueError(f".agent/risk-paths.json: {name} must be a list of non-empty globs")
    for g in globs:
        if UNSUPPORTED.search(g):
            raise ValueError(f".agent/risk-paths.json: {name}: {g!r} uses braces or a leading / or ./,"
                             " which this scan does not support; list each path")


def changed(repo: str, base: str, head: str) -> list[tuple[str, int | None]]:
    mb = git(repo, "merge-base", base, head).strip()
    out = git(repo, "diff", "--numstat", "--no-renames", "-z", f"{mb}..{head}")
    files = []
    for rec in out.split("\0"):
        if not rec:
            continue
        added, deleted, path = rec.split("\t", 2)
        lines = None if added == "-" else int(added) + int(deleted)
        files.append((path, lines))
    return files


def changed_lines(repo: str, base: str, head: str) -> list[tuple[str, str, str]]:
    """(path, '+' or '-', text) of every changed line in the diff, without the sign.

    Prefixes and quoting are pinned so user config (diff.noprefix, core.quotepath) cannot hide
    a file. A header the parser does not understand raises, which fails the scan closed.
    """
    mb = git(repo, "merge-base", base, head).strip()
    out = git_exact(repo, "-c", "core.quotepath=off", "diff", "-U0", "--no-renames", "--no-color",
                    "--no-ext-diff", "--src-prefix=a/", "--dst-prefix=b/", f"{mb}..{head}")
    return list(diff_lines(out))


def unquote(name: str) -> str:
    """Undo git's C-style quoting of a path ("b/odd\\tname.py")."""
    if not (name.startswith('"') and name.endswith('"')):
        return name
    raw = name[1:-1].encode("latin-1", "backslashreplace").decode("unicode_escape")
    return raw.encode("latin-1").decode("utf-8")


def diff_lines(out: str):
    """Yield (path, '+' or '-', text) for each changed line of a `git diff -U0` output.

    A file header is read only between `diff --git` and the first `@@`, so a content line that
    starts with `++` or `--` is never taken for a header. A header the parser does not
    understand, or a changed line outside a known file, raises, which fails the scan closed.
    """
    old = new = None
    in_header = False
    for line in out.split("\n"):
        if line.startswith("diff --git "):
            old = new = None
            in_header = True
        elif in_header and line.startswith("@@"):
            in_header = False
        elif in_header and line.startswith(("--- ", "+++ ")):
            target = unquote(line[4:].rstrip("\t"))
            if target == "/dev/null":
                value = None
            elif target[:2] in ("a/", "b/"):
                value = target[2:]
            else:
                raise ValueError(f"unexpected diff header: {line[:120]}")
            if line.startswith("--- "):
                old = value
            else:
                new = value
        elif not in_header and line[:1] in ("+", "-"):
            path = new if line[0] == "+" else old
            if path is None:
                raise ValueError(f"changed line outside a known file: {line[:120]}")
            yield path, line[0], line[1:]


def dep_kind(path: str) -> str | None:
    name = path.rsplit("/", 1)[-1]
    if name.startswith("requirements") and name.endswith(".txt"):
        return "requirements"
    if name.endswith(".csproj"):
        return "csproj"
    return {"package.json": "npm", "pyproject.toml": "pyproject", "go.mod": "go",
            "Cargo.toml": "cargo", "Gemfile": "gem"}.get(name)


# PEP 508: name, optional extras, then a direct reference `@ <url>` (the URL is the spec) or a version.
REQ = re.compile(r"^\s*([A-Za-z0-9][\w.-]*)\s*(?:\[[^\]]*\])?\s*(?:@\s*(\S+)|(?:[<>=~!]=?|===)?\s*([\w.*]*))")


def req_spec(m: re.Match[str]) -> str:
    return m.group(2) or m.group(3) or ""


def spec_version(ver: object) -> str:
    """Version of a TOML dependency value: "^1", {version = "^1"} or a list of those (Poetry)."""
    if isinstance(ver, str):
        return ver
    if isinstance(ver, dict):
        return str(ver.get("version", ""))
    if isinstance(ver, list):
        return next((spec_version(v) for v in ver if spec_version(v)), "")
    return ""


def parse_deps(kind: str, text: str) -> dict[str, str]:
    """Dependency name -> version spec of one manifest. Unknown layout raises (fail closed)."""
    deps: dict[str, str] = {}
    if kind == "npm":
        data = json.loads(text or "{}")
        for key in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
            for name, ver in (data.get(key) or {}).items():
                deps[name.lower()] = str(ver)
    elif kind == "requirements":
        for line in text.splitlines():
            line = line.split("#", 1)[0].strip()
            if line and not line.startswith(("-", "git+", "http")):
                m = REQ.match(line)
                if m:
                    deps[m.group(1).lower()] = req_spec(m)
    elif kind in ("pyproject", "cargo"):
        import tomllib
        data = tomllib.loads(text or "")
        if kind == "pyproject":
            project = data.get("project", {})
            lists = [project.get("dependencies", [])]
            lists += list((project.get("optional-dependencies") or {}).values())
            lists += [v for v in (data.get("dependency-groups") or {}).values()]
            for spec in (s for lst in lists for s in lst if isinstance(s, str)):
                m = REQ.match(spec)
                if m:
                    deps[m.group(1).lower()] = req_spec(m)
            poetry = data.get("tool", {}).get("poetry", {})
            tables = [poetry.get("dependencies", {})]
            tables += [g.get("dependencies", {}) for g in (poetry.get("group") or {}).values()]
        else:
            dep_keys = ("dependencies", "dev-dependencies", "build-dependencies")
            tables = [data.get(k, {}) for k in dep_keys]
            tables.append((data.get("workspace") or {}).get("dependencies", {}))
            for target in (data.get("target") or {}).values():
                tables += [target.get(k, {}) for k in dep_keys]
        for table in tables:
            for name, ver in table.items():
                if name.lower() != "python":
                    deps[name.lower()] = spec_version(ver)
    elif kind == "go":
        for m in re.finditer(r"^\s*(?:require\s+)?([\w.-]+\.[\w./-]+)\s+(v[\w.+-]+)", text, re.M):
            deps[m.group(1).lower()] = m.group(2)
    elif kind == "csproj":
        for m in re.finditer(r'PackageReference\s+Include="([^"]+)"(?:\s+Version="([^"]*)")?', text):
            deps[m.group(1).lower()] = m.group(2) or ""
    elif kind == "gem":
        for m in re.finditer(r"""^\s*gem\s+['"]([^'"]+)['"](?:\s*,\s*['"]([^'"]*)['"])?""", text, re.M):
            deps[m.group(1).lower()] = m.group(2) or ""
    return deps


def major(ver: str | None) -> str | None:
    m = re.search(r"\d+", ver or "")
    return m.group(0) if m else None


# A spec that points somewhere else than a registry version: alias, git, URL, file, workspace.
SOURCE_SPEC = re.compile(r"[:/@#\\]|^\s*(git|file|link|workspace|npm|https?|github)\b", re.IGNORECASE)


def risky_change(old: str | None, new: str | None) -> bool:
    """A new major, or a spec that is not a plain version (alias, git, url, file) and changed."""
    if old == new:
        return False
    if SOURCE_SPEC.search(old or "") or SOURCE_SPEC.search(new or ""):
        return True
    return major(old) != major(new)


INSTALL_SCRIPTS = ("preinstall", "install", "postinstall", "prepare", "prepublish")


def npm_install_scripts(text: str) -> dict[str, str]:
    data = json.loads(text or "{}")
    scripts = data.get("scripts") or {}
    return {k: str(v) for k, v in scripts.items() if k in INSTALL_SCRIPTS}


def show(repo: str, ref: str, path: str) -> str:
    try:
        return git(repo, "show", f"{ref}:{path}")
    except subprocess.CalledProcessError:
        return ""


def dependency_changes(repo: str, base: str, head: str,
                       files: list[tuple[str, int | None]]) -> list[tuple[str, str, str]]:
    """(path, name, 'new' | 'major') for each added or major-bumped dependency in a manifest."""
    mb = git(repo, "merge-base", base, head).strip()
    found: list[tuple[str, str, str]] = []
    for path, _ in files:
        kind = dep_kind(path)
        if not kind:
            continue
        before = parse_deps(kind, show(repo, mb, path))
        after = parse_deps(kind, show(repo, head, path))
        for name, ver in after.items():
            if name not in before:
                found.append((path, name, "new"))
            elif risky_change(before[name], ver):
                found.append((path, name, "major"))
        if kind == "npm":
            old = npm_install_scripts(show(repo, mb, path))
            for name, cmd in npm_install_scripts(show(repo, head, path)).items():
                if old.get(name) != cmd:
                    found.append((path, f"scripts.{name}", "install"))
    return found


DEP_LABEL = {"new": "new dependency", "major": "major version or source change",
             "install": "install script changed, runs on every install"}


def deleted(repo: str, base: str, head: str) -> list[str]:
    mb = git(repo, "merge-base", base, head).strip()
    out = git(repo, "diff", "--name-only", "-z", "--no-renames", "--diff-filter=D", f"{mb}..{head}")
    return [p for p in out.split("\0") if p]


def scan(repo: str, base: str, head: str) -> dict:
    cfg = load_config(repo, base)
    files = changed(repo, base, head)
    signals = []
    dropped = set(cfg.get("exclude_defaults", []))
    verified = {k: [g for g in v if g not in dropped] for k, v in DEFAULTS.items()}
    pii = list(cfg.get("pii_paths", []))
    for trig, globs in cfg.get("paths", {}).items():
        verified.setdefault(trig, []).extend(globs)
    hints = {k: [g for g in v if g not in dropped] for k, v in HINTS.items()}
    skip_lines = LOCKFILES + list(cfg.get("generated", []))

    floor = "R0"
    counted = 0
    binaries = []
    for path, lines in files:
        hinted = any(matches(path, g) for g in hints.values())
        if hinted or not matches(path, DOCS):
            floor = max(floor, "R1", key=LEVELS.index)
        if matches(path, skip_lines):
            pass
        elif lines is None:
            binaries.append(path)
        else:
            counted += lines
        for trig, globs in verified.items():
            g = matches(path, globs)
            if g:
                signals.append({"trigger": trig, "origin": "verified", "evidence": f"{path} ({g})"})
        for trig, globs in hints.items():
            if trig in verified and matches(path, verified[trig]):
                continue
            g = matches(path, globs)
            if g:
                signals.append({"trigger": trig, "origin": "hint",
                                "evidence": f"{path} ({g}): confirm by reading the change"})
        g = matches(path, pii)
        if g:
            floor = max(floor, "R1", key=LEVELS.index)
            signals.append({"trigger": "T6", "origin": "hint",
                            "evidence": f"{path} ({g}): pii_paths, personal data file touched (floor R1);"
                                        " confirm by reading who sees it and where it goes: a new"
                                        " audience or sink is a row 6 trigger, a person editing their"
                                        " own contact field is not"})

    skip_content = LOCKFILES + DOCS + list(cfg.get("generated", []))
    for path, sign, text in changed_lines(repo, base, head):
        if matches(path, skip_content):
            continue
        in_test = matches(path, TESTS)  # a fixture string in a test does not touch real data
        if sign == "-":
            if in_test and TEST_DEF.search(text):
                signals.append({"trigger": "T14", "origin": "hint",
                                "evidence": f"{path}: test removed: {text.strip()[:70]}: confirm it"
                                            " moved or was replaced, not dropped"})
            continue
        if THRESHOLD.search(text):
            signals.append({"trigger": "T14", "origin": "hint",
                            "evidence": f"{path}: {text.strip()[:70]}: confirm the threshold did not go down"})
        sql_statement = matches(path, ["**/*.sql"]) and SQL_TRUNCATE.match(text)
        sql_words = IRREVERSIBLE.search(text) or TRUNCATE_IN_STRING.search(text) or sql_statement
        flag = DATA_LOSS_FLAG.search(text)
        irreversible = sql_words or flag
        if not in_test and (flag or (sql_words and not COMMENT_LINE.match(text))):
            signals.append({"trigger": "T13", "origin": "verified",
                            "evidence": f"{path}: {text.strip()[:80]}"})
        elif irreversible or BULK_DELETE.search(text) or TRUNCATE_HINT.search(text):
            signals.append({"trigger": "T13", "origin": "hint",
                            "evidence": f"{path}: {text.strip()[:80]}: confirm it removes stored data"})
        if WEAKEN.search(text):
            signals.append({"trigger": "T14", "origin": "verified",
                            "evidence": f"{path}: {text.strip()[:80]}"})
    for path, name, kind in dependency_changes(repo, base, head, files):
        signals.append({"trigger": "T8", "origin": "verified",
                        "evidence": f"{path}: {name} ({DEP_LABEL[kind]})"})
    for path in deleted(repo, base, head):
        if matches(path, TESTS):
            signals.append({"trigger": "T14", "origin": "verified",
                            "evidence": f"{path}: test file removed"})

    threshold = cfg.get("large_lines", 300)
    if counted >= threshold:
        signals.append({"trigger": "T10", "origin": "verified",
                        "evidence": f"{counted} changed lines >= {threshold}"})
    services = cfg.get("services", [])
    touched = sorted({s for s in services for p, _ in files if matches(p, [s])})
    if len(touched) >= 2:
        signals.append({"trigger": "T10", "origin": "verified", "forces": "R3",
                        "evidence": f"more than one service: {', '.join(touched)}"})

    level = floor
    for s in signals:
        if s["origin"] == "hint":
            continue
        level = max(level, s.get("forces", FORCES.get(s["trigger"], "R1")), key=LEVELS.index)
    warnings = []
    incomplete = False
    if not files:
        incomplete = True
        warnings.append("empty diff: nothing committed between the merge-base and head; commit the"
                        " work first, or this is triage and the scan does not apply")
    if head == "HEAD":
        if git(repo, "status", "--porcelain", "--untracked-files=no").strip():
            incomplete = True
            warnings.append("uncommitted changes to tracked files are NOT scanned; commit them and"
                            " scan again")
        untracked = git(repo, "ls-files", "--others", "--exclude-standard").split("\n")
        untracked = [u for u in untracked if u]
        code_files = [u for u in untracked if not matches(u, DOCS)]
        if code_files:
            incomplete = True
            warnings.append(f"untracked file(s) that are not docs are NOT scanned:"
                            f" {', '.join(code_files[:5])}; commit them and scan again")
        elif untracked:
            warnings.append(f"{len(untracked)} untracked file(s) are NOT scanned:"
                            f" {', '.join(untracked[:5])}; commit them if they belong to the work")
    if counted > SPLIT_LINES:
        warnings.append(f"{counted} changed lines > {SPLIT_LINES}: split the work before review")
    if binaries:
        warnings.append(f"{len(binaries)} binary file(s) not counted in lines: {', '.join(binaries[:5])}")
    return {
        "base": base,
        "head": head,
        "head_sha": git(repo, "rev-parse", head).strip(),
        "files": len(files),
        "lines_changed": counted,
        "binary_files": len(binaries),
        "signals": signals,
        "warnings": warnings,
        "incomplete": incomplete,
        "minimum": "R3" if incomplete else level,
        "note": "Hints and inferred triggers are not in `minimum`; the session resolves them.",
    }


def main(argv: list[str] | None = None) -> int:
    ap = OnceParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", required=True, help="base ref, e.g. origin/homol")
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--repo", default=".")
    a = ap.parse_args(argv)
    try:
        result = scan(a.repo, a.base, a.head)
    except Exception as e:  # fail closed on anything: a broken scan must never read as low risk
        if isinstance(e, subprocess.CalledProcessError):
            detail = (e.stderr or "").strip() or str(e)
        else:
            detail = f"{type(e).__name__}: {e}"
        print(json.dumps({"error": detail, "minimum": "R3",
                          "note": "scan failed: treat as unknown, which counts as the highest level"}))
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 3 if result["incomplete"] else 0


if __name__ == "__main__":
    sys.exit(main())
