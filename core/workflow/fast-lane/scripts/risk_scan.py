#!/usr/bin/env python3
"""Deterministic risk scan of a diff for the fast-lane skill.

Reads `git diff <merge-base>..<head>` of a local repo, matches changed paths against default
sensitive globs plus the repo's `.agent/risk-paths.json`, counts changed lines (without lockfiles and
generated files) and prints JSON with verified signals and the minimum level (R0 to R3) they force.

The config is read from the BASE ref, never from the head: a branch cannot change the rules
that judge it. A change to `.agent/risk-paths.json` itself is a T7 signal.

A default infrastructure folder that holds 80% of the base files is a warning, not a signal: money, login,
secrets and what is infrastructure by type inside it stay signals. A workflow whose parsed YAML changed
only the name of a step or a `timeout-minutes` is a warning too. `size_only` is true when the changed lines of row 10
are the only verified signal.

Standard library only, plus PyYAML when it is installed (without it a workflow change keeps its signal).
No network.
"""

from __future__ import annotations

import argparse
import json
import os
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
        super().__init__(*args, allow_abbrev=False, **kwargs)
        self.register("action", None, Once)
        self.register("action", "store", Once)

LEVELS = ["R0", "R1", "R2", "R3"]

# Files that steer an agent, at any depth: the names agent-defense scripts/instruction_files.py lists (the
# test compares both). A glob with no `/**` also matches a link of that name and everything below the folder.
AGENT_FILES = [
    *(f"**/{n}{v}.md" for n in ("CLAUDE", "AGENTS", "GEMINI") for v in ("", ".local", ".override")),
    "**/SKILL.md", "**/.mcp.json", "**/.agent-guard.json", "**/.devcontainer.json", "**/opencode.json",
    "**/hooks/hooks.json", "**/.cursorrules", "**/.windsurfrules", "**/.clinerules", "scripts/agent_guard/**",
    *(f"**/.{n}" for n in ("claude", "claude-plugin", "agent", "agents", "codex", "cursor", "gemini", "vscode",
                           "devcontainer", "windsurf", "opencode", "roo", "amazonq", "kiro", "junie", "continue")),
]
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
        "skills/**", "**/prompts/**", *AGENT_FILES,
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
PROTECTED = {".github/**", *AGENT_FILES}
# The only globs that may become a warning, when they cover BROAD_SHARE of a base with BROAD_MIN files or more:
# there the folder says where the repository lives, not what changed. Schema, money, access and agent files never do.
BROAD_GLOBS = ["**/terraform/**", "**/k8s/**", "**/helm/**", "**/deploy/**", "**/infra/**"]
BROAD_SHARE, BROAD_MIN = 0.80, 20
# Inside a broad folder only these types lose the signal: text, image and application code. The list is closed: every
# other type (JSON and YAML of any kind, CSV, .txt, shell, no extension, one nobody listed) is infrastructure there.
TEXT = [f"**/*.{e}" for e in ("md", "mdx", "rst")]
PLAIN = TEXT + [f"**/*.{e}" for e in ("svg", "png", "jpg", "jpeg", "gif", "webp", "ico", "py", "ts", "tsx", "js", "jsx",
                                      "mjs", "cjs", "go", "rs", "java", "kt", "cs", "rb", "php", "html", "css", "scss")]
# A name that keeps the signal of a plain file there, and the trigger it keeps.
KEPT = {
    "T5": re.compile(r"payment|payout|invoice|pric(e|ing)|billing|refund|coupon|credit|wallet|balance(?!r)", re.IGNORECASE),
    "T4": re.compile(r"login|logon|sign-?in|password|credential|oauth|secret|vault|crypto|session|permission|polic(y|ies)"
                     r"|tenant|rbac|guard|(?<![a-z])(jwt|sso|keys?|tokens?|certs?)(?![a-z])", re.IGNORECASE),
    "T7": re.compile(r"deploy|provision|bootstrap|rollback|firewall|network|ingress|cloudformation|cluster|balancer"
                     r"|(?<![a-z])(iam|roles?|trust|dns|stacks?|task-?def)(?![a-z])", re.IGNORECASE),
}
# Infrastructure written in a programming language: there code is infrastructure, so no folder is broad.
INFRA_CODE = re.compile(r"(^|/)((cdk|cdktf)\.json|Pulumi\.ya?ml|(sst\.config|serverless)\.[cm]?[jt]s)$", re.IGNORECASE)
WORKFLOW = re.compile(r"\.github/workflows/[^/]+\.ya?ml")
# The only values of a workflow that may change without a signal: where they stand and how they must be written.
NAME, DEADLINE = re.compile(r"(?!.*\$\{\{).*"), re.compile(r"[1-9]\d*")
# The name of a job is what a required check matches, and the name of a workflow is what workflow_run reads: not free.
FREE_VALUES = {"job": {"timeout-minutes": DEADLINE}, "step": {"name": NAME, "timeout-minutes": DEADLINE}}
# A comment that switches a scanner off is not in the parsed YAML, so an added one keeps the signal.
SCANNER_OFF = re.compile(r"#.*(ignore|skip|disable|allow|nosemgrep|noqa)", re.IGNORECASE)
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
# Added lines that depend on the platform (paths, line endings, file locks, git plumbing): Linux green
# is not proof for a product that installs elsewhere. A hint: the profile platform job must be green.
PLATFORM = re.compile(
    r"canonicaliz|realpath|os\.sep|path\.sep|PathSeparator|\bflock\b|lockf|LockFile"
    r"|git\W+(update-ref|hash-object|cat-file|read-tree|write-tree|symbolic-ref|rev-list|ls-tree)\b")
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


def git_run(repo: str, *args: str, stdin: bytes | None = None) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="", GIT_GRAFT_FILE=os.devnull, LC_ALL="C",
               GIT_OPTIONAL_LOCKS="0")  # a scan never writes the index
    return subprocess.run(["git", "--no-replace-objects", "-c", "advice.graftFileDeprecated=false",
                           "-c", "core.fsmonitor=false", "-C", repo, *args],
                          check=True, capture_output=True, env=env, input=stdin)


def git(repo: str, *args: str) -> str:
    return git_run(repo, *args).stdout.decode("utf-8", "surrogateescape")


def commit_sha(repo: str, ref: str) -> str:
    result = git_run(repo, "-c", "core.warnAmbiguousRefs=true", "rev-parse", "--verify",
                     "--end-of-options", f"{ref}^{{commit}}")
    if result.stderr:
        raise ValueError("ambiguous or invalid commit reference")
    return result.stdout.decode("ascii").strip()


def show(repo: str, ref: str, path: str) -> str | None:
    entry = git(repo, "ls-tree", "-z", ref, "--", f":(literal){path}")
    if not entry:
        return None
    mode, kind, _ = entry.split("\t", 1)[0].split()
    if kind != "blob" or mode not in ("100644", "100755"):
        raise ValueError(f"{path}: expected a regular file")
    return git(repo, "show", f"{ref}:{path}")


def json_object(text: str) -> dict:
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    data = json.loads(text, object_pairs_hook=unique)
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    return data


def load_config(repo: str, base: str) -> dict:
    raw = show(repo, base, ".agent/risk-paths.json")
    if raw is None:
        return {}
    cfg = json_object(raw)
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


DIFF_FLAGS = ("--no-ext-diff", "--no-textconv", "--no-relative", "--no-renames",
              "--ignore-submodules=none")


def changed(repo: str, mb: str, head: str) -> list[tuple[str, int | None]]:
    out = git(repo, "diff", *DIFF_FLAGS, "--numstat", "-z", f"{mb}..{head}")
    files = []
    for rec in out.split("\0"):
        if not rec:
            continue
        added, deleted, path = rec.split("\t", 2)
        lines = None if added == "-" else int(added) + int(deleted)
        files.append((path, lines))
    return files


def changed_lines(repo: str, mb: str, head: str) -> list[tuple[str, str, str]]:
    """(path, '+' or '-', text) of every changed line in the diff, without the sign.

    Prefixes and quoting are pinned so user config (diff.noprefix, core.quotepath) cannot hide
    a file. A header the parser does not understand raises, which fails the scan closed.
    """
    out = git(repo, "-c", "core.quotepath=on", "diff", *DIFF_FLAGS, "-U0", "--no-color",
              "--src-prefix=a/", "--dst-prefix=b/", f"{mb}..{head}")
    return list(diff_lines(out))


def unquote(name: str) -> str:
    """Undo git's C-style quoting of a path ("b/odd\\tname.py")."""
    if not (name.startswith('"') and name.endswith('"')):
        return name
    raw = name[1:-1].encode("latin-1", "backslashreplace").decode("unicode_escape")
    return raw.encode("latin-1").decode("utf-8", "surrogateescape")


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


def parse_deps(kind: str, text: str | None) -> dict[str, str]:
    """Dependency name -> version spec of one manifest. Unknown layout raises (fail closed)."""
    deps: dict[str, str] = {}
    if text is None:
        return deps
    if kind == "npm":
        data = json_object(text)
        for key in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
            table = data.get(key, {})
            if not isinstance(table, dict) or any(not isinstance(v, str) for v in table.values()):
                raise ValueError(f"package.json: invalid {key} table")
            for name, ver in table.items():
                deps[name.lower()] = ver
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


def npm_install_scripts(text: str | None) -> dict[str, str]:
    if text is None:
        return {}
    scripts = json_object(text).get("scripts", {})
    if not isinstance(scripts, dict) or any(not isinstance(v, str) for v in scripts.values()):
        raise ValueError("package.json: invalid scripts table")
    return {k: v for k, v in scripts.items() if k in INSTALL_SCRIPTS}


def dependency_changes(repo: str, mb: str, head: str,
                       files: list[tuple[str, int | None]]) -> list[tuple[str, str, str]]:
    """(path, name, 'new' | 'major') for each added or major-bumped dependency in a manifest."""
    found: list[tuple[str, str, str]] = []
    for path, _ in files:
        kind = dep_kind(path)
        if not kind:
            continue
        old_text, new_text = show(repo, mb, path), show(repo, head, path)
        before = parse_deps(kind, old_text)
        after = parse_deps(kind, new_text)
        for name, ver in after.items():
            if name not in before:
                found.append((path, name, "new"))
            elif risky_change(before[name], ver):
                found.append((path, name, "major"))
        if kind == "npm":
            old = npm_install_scripts(old_text)
            new = npm_install_scripts(new_text)
            for name in sorted(old.keys() | new.keys()):
                if old.get(name) != new.get(name):
                    found.append((path, f"scripts.{name}", "install"))
    return found


def tree(repo: str, ref: str) -> dict[str, str]:
    """path -> mode of every file of the commit."""
    rows = (r.split("\t", 1) for r in git(repo, "ls-tree", "-r", "-z", "--full-tree", ref).split("\0") if r)
    return {path: meta.split()[0] for meta, path in rows}


def free_value(node, place: str, label: str, hidden: bool) -> bool:
    """True for a plain name or deadline of FREE_VALUES; a deadline is none where a failure is hidden."""
    rule = FREE_VALUES.get(place, {}).get(label)
    return bool(rule) and node.id == "scalar" and bool(rule.fullmatch(node.value)) and not (hidden and label == "timeout-minutes")


def hides_failure(node, place: str) -> bool:
    """True for a job or a step with `continue-on-error`, unless it is written `false`."""
    return place in FREE_VALUES and any(getattr(k, "value", "") == "continue-on-error" and str(v.value).lower() != "false" for k, v in node.value)


def workflow_shape(text: str):
    """The parsed workflow with the plain names and deadlines of FREE_VALUES left out.

    A deadline under `continue-on-error` stays in: a shorter one switches the check off and the job is green.
    Nodes are compared (type and written value), so `on` and `yes`, or `true` and "true", stay different.
    A repeated key, or aliases that expand without end, raise."""
    import yaml
    budget = [20000]
    below = {"workflow": {"jobs": "jobs"}, "job": {"steps": "steps"}}

    def shape(node, place, hidden=False):   # hidden: a failure here, a deadline too, leaves the job green
        budget[0] -= 1
        if budget[0] < 0:
            raise ValueError("workflow too large to compare")
        if isinstance(node, yaml.ScalarNode):
            return node.tag, node.value
        if isinstance(node, yaml.SequenceNode):
            return node.tag, tuple(shape(n, "step" if place == "steps" else "", hidden) for n in node.value)
        pairs, seen, hidden = [], set(), hidden | hides_failure(node, place)
        for key, value in node.value:
            name = shape(key, "")
            if name in seen:
                raise ValueError("repeated key")
            seen.add(name)
            label = key.value if isinstance(key, yaml.ScalarNode) else ""
            if free_value(value, place, label, hidden):
                continue
            pairs.append((name, shape(value, "job" if place == "jobs" else below.get(place, {}).get(label, ""), hidden)))
        return node.tag, tuple(pairs)
    root = yaml.compose(text, Loader=yaml.SafeLoader)
    if not isinstance(root, yaml.MappingNode):
        raise ValueError("not a workflow")
    return shape(root, "workflow")


class Snapshot:
    """The two commits a scan compares: the mode of every file, the changed lines and the text of a file."""

    def __init__(self, repo: str, mb: str, head: str):
        self.repo, self.mb, self.head = repo, mb, head
        self.before, self.after = tree(repo, mb), tree(repo, head)
        self.lines = changed_lines(repo, mb, head)

    def behind(self, ref: str, link: str) -> bytes:
        """What git finds behind a link in one commit: the object, or that it leaves the repository or leads nowhere."""
        return git_run(self.repo, "cat-file", "--batch-check", "--follow-symlinks",
                       stdin=f"{ref}:{link}\n".encode("utf-8", "surrogateescape")).stdout.replace(ref.encode(), b"")

    def changed_agent_links(self, globs: list[str]) -> list[str]:
        """Links with the name of an agent file or folder whose content changed. Git follows the link inside each
        commit, so a link to a link, a new, moved or removed link and an edit of the real file all count."""
        links = sorted({p for t in (self.before, self.after) for p, mode in t.items()
                        if mode == "120000" and matches(p + "/x", globs)})
        if any("\n" in link for link in links):
            raise ValueError("a link with a line break in its name cannot be read")
        return [link for link in links if self.behind(self.mb, link) != self.behind(self.head, link)]

    def quiet_workflow(self, path: str) -> bool:
        """True for a workflow whose parsed YAML changed only step names and deadlines. Any doubt keeps the signal."""
        if not WORKFLOW.fullmatch(path) or any(p == path and sign == "+" and SCANNER_OFF.search(text)
                                               for p, sign, text in self.lines):
            return False
        try:
            old, new = show(self.repo, self.mb, path), show(self.repo, self.head, path)
            return None not in (old, new) and workflow_shape(old) == workflow_shape(new)
        except Exception:  # a link, no parser, invalid YAML, a repeated key: read as a full change
            return False

    def plain_file(self, path: str) -> bool:
        """True for a regular file whose mode says so in both commits: not a link, not a submodule."""
        return {self.before.get(path), self.after.get(path)} <= {"100644", "100755", None}


def kept_by_name(path: str, folder: str, in_test: bool) -> str | None:
    """The trigger the name of a file keeps inside a broad folder. A test named after a deploy deploys nothing."""
    words = re.sub(rf"(?i)(^|/){re.escape(folder)}/", r"\1", path, count=1)  # the folder's own name says nothing
    words = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "-", words)
    found = [trigger for trigger, rx in KEPT.items() if rx.search(words) and not (trigger == "T7" and in_test)]
    return found[0] if found else None


def kept_inside(snap: Snapshot, path: str, folder: str) -> str | None:
    """The trigger a file keeps inside a broad folder, or None for the closed list of types in PLAIN."""
    if not snap.plain_file(path):  # what a link or a submodule brings is not known
        return "T7"
    if matches(path, TEXT):
        return None
    return kept_by_name(path, folder, bool(matches(path, TESTS))) or (None if matches(path, PLAIN) else "T7")


def broad_folders(snap: Snapshot, base: str, globs: list[str], own: list[str]) -> dict[str, tuple[float, list[str]]]:
    """{glob: (share of the base, [])} of the infrastructure folders that hold almost the whole repository.
    The share comes from the base, so a branch never moves it, and a glob the repository wrote is never one."""
    base_files = tree(snap.repo, base)
    if len(base_files) < BROAD_MIN or any(INFRA_CODE.search(p) for p in (*base_files, *snap.after)):
        return {}
    share = {g: sum(1 for p in base_files if glob_to_regex(g).match(p)) / len(base_files)
             for g in BROAD_GLOBS if g in globs and g not in own}
    return {g: (part, []) for g, part in share.items() if part >= BROAD_SHARE}


def path_signal(snap: Snapshot, path: str, trigger: str, globs: list[str], own: list[str], broad: dict,
                warnings: list[str]) -> list[dict]:
    """The verified signal of one path for one trigger. What is only a warning goes to `warnings` or to `broad`."""
    if trigger == "T7" and not matches(path, own) and snap.quiet_workflow(path):
        warnings.append(f"{path}: the parsed workflow changed only the name of a step or a timeout-minutes, so it is"
                        " not a row 7 signal")
        return []
    g, why = matches(path, [x for x in globs if x not in broad]), ""
    folder = matches(path, list(broad)) if trigger == "T7" and not g else None
    if folder:
        kept = kept_inside(snap, path, folder.strip("*/"))
        if not kept:
            broad[folder][1].append(path)
            return []
        trigger, g, why = kept, folder, ": broad folder, kept by the name or the type of the file; .agent/risk-paths.json settles it"
    return [{"trigger": trigger, "origin": "verified", "evidence": f"{path} ({g}){why}"}] if g else []


def link_signals(snap: Snapshot, globs: list[str]) -> list[dict]:
    """One signal per link named as an agent file or folder whose content changed."""
    steer = [g for g in globs if g in PROTECTED or g in ("skills/**", "**/prompts/**")]
    return [{"trigger": "T7", "origin": "verified", "evidence": f"{link} (link): what it points to changed"}
            for link in snap.changed_agent_links(steer)]


def broad_warnings(broad: dict) -> list[str]:
    return [f"{g} covers {share:.0%} of the files of the base, so the folder alone is not a signal here:"
            f" {', '.join(freed[:5])}{' and more' if len(freed) > 5 else ''}. Read row 7 for them: code that creates or changes a cloud resource is infrastructure. To settle it, the"
            f" owner writes .agent/risk-paths.json on the base, for example"
            f' {{"version": 1, "exclude_defaults": ["{g}"], "paths": {{"T7": ["<folder that is really infrastructure>/**"]}}}}'
            for g, (share, freed) in broad.items() if freed]


def only_size(signals: list[dict]) -> bool:
    """True when the changed lines of row 10 are the only verified signal (two services are more than size)."""
    hard = [s for s in signals if s["origin"] == "verified"]
    return bool(hard) and all(s["trigger"] == "T10" and "forces" not in s for s in hard)


DEP_LABEL = {"new": "new dependency", "major": "major version or source change",
             "install": "install script changed, runs on every install"}


def deleted(repo: str, mb: str, head: str) -> list[str]:
    out = git(repo, "diff", *DIFF_FLAGS, "--name-only", "-z", "--diff-filter=D", f"{mb}..{head}")
    return [p for p in out.split("\0") if p]


def scan(repo: str, base: str, head: str) -> dict:
    if not repo or not base or not head:
        raise ValueError("--repo, --base and --head must be nonempty")
    repo = git(repo, "rev-parse", "--show-toplevel").rstrip("\n")
    base_sha, head_sha = commit_sha(repo, base), commit_sha(repo, head)
    checks_worktree = head == "HEAD" or head_sha == commit_sha(repo, "HEAD")
    mb = git(repo, "merge-base", base_sha, head_sha).strip()
    cfg = load_config(repo, base_sha)
    files = changed(repo, mb, head_sha)
    snap = Snapshot(repo, mb, head_sha)
    signals, warnings = [], []
    dropped = set(cfg.get("exclude_defaults", []))
    verified = {k: [g for g in v if g not in dropped] for k, v in DEFAULTS.items()}
    pii = list(cfg.get("pii_paths", []))
    for trig, globs in cfg.get("paths", {}).items():
        verified.setdefault(trig, []).extend(globs)
    hints = {k: [g for g in v if g not in dropped] for k, v in HINTS.items()}
    own = sum(cfg.get("paths", {}).values(), [])
    broad = broad_folders(snap, base_sha, verified["T7"], own)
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
            signals += path_signal(snap, path, trig, globs, own, broad, warnings)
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

    signals += link_signals(snap, verified["T7"])
    warnings += broad_warnings(broad)

    skip_content = LOCKFILES + DOCS + list(cfg.get("generated", []))
    platform_seen = set()
    for path, sign, text in snap.lines:
        if matches(path, skip_content):
            continue
        in_test = matches(path, TESTS)  # a fixture string in a test does not touch real data
        if sign == "-":
            if in_test and TEST_DEF.search(text):
                signals.append({"trigger": "T14", "origin": "hint",
                                "evidence": f"{path}: test declaration removed; confirm where it moved"
                                            " or what replaced it"})
            continue
        if sign == "+" and not in_test and path not in platform_seen and (PLATFORM.search(text) or text.endswith("\r")):
            platform_seen.add(path)
            signals.append({"trigger": "PLATFORM", "origin": "hint",
                            "evidence": f"{path}: path, line ending, file lock or git plumbing touched; the"
                                        " platform job of the profile (not Linux alone) must be green before merge"})
        if THRESHOLD.search(text):
            signals.append({"trigger": "T14", "origin": "hint",
                            "evidence": f"{path}: coverage threshold changed; confirm the threshold did not go down"})
        sql_statement = matches(path, ["**/*.sql"]) and SQL_TRUNCATE.match(text)
        sql_words = IRREVERSIBLE.search(text) or TRUNCATE_IN_STRING.search(text) or sql_statement
        flag = DATA_LOSS_FLAG.search(text)
        irreversible = sql_words or flag
        if not in_test and (flag or (sql_words and not COMMENT_LINE.match(text))):
            signals.append({"trigger": "T13", "origin": "verified",
                            "evidence": f"{path}: destructive statement or flag added"})
        elif irreversible or BULK_DELETE.search(text) or TRUNCATE_HINT.search(text):
            signals.append({"trigger": "T13", "origin": "hint",
                            "evidence": f"{path}: possible deletion; confirm whether it removes stored data"})
        if WEAKEN.search(text):
            signals.append({"trigger": "T14", "origin": "verified",
                            "evidence": f"{path}: test or check exemption added"})
    for path, name, kind in dependency_changes(repo, mb, head_sha, files):
        signals.append({"trigger": "T8", "origin": "verified",
                        "evidence": f"{path}: {name} ({DEP_LABEL[kind]})"})
    for path in deleted(repo, mb, head_sha):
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
    incomplete = False
    if not files:
        incomplete = True
        warnings.append("empty diff: nothing committed between the merge-base and head; commit the"
                        " work first, or this is triage and the scan does not apply")
    if checks_worktree:
        flags = git(repo, "ls-files", "-v", "-z").split("\0")
        if any(f.startswith("S ") or f[:1].islower() for f in flags):
            incomplete = True
            warnings.append("index has assume-unchanged or skip-worktree paths; scan cannot verify the worktree")
        if git(repo, "status", "--porcelain", "--ignore-submodules=none", "--untracked-files=no").strip():
            incomplete = True
            warnings.append("uncommitted changes to tracked files are NOT scanned; commit them and"
                            " scan again")
        untracked = git(repo, "ls-files", "-z", "--others", "--exclude-standard").split("\0")
        untracked = [u for u in untracked if u]
        code_files = [u for u in untracked if not matches(u, DOCS)]
        if code_files:
            incomplete = True
            warnings.append(f"untracked file(s) that are not docs are NOT scanned:"
                            f" {', '.join(code_files[:5])}; commit them and scan again")
        elif untracked:
            warnings.append(f"{len(untracked)} untracked file(s) are NOT scanned:"
                            f" {', '.join(untracked[:5])}; commit them if they belong to the work")
        if commit_sha(repo, "HEAD") != head_sha:
            incomplete = True
            warnings.append("HEAD changed during the scan; scan again")
    if counted > SPLIT_LINES:
        warnings.append(f"{counted} changed lines > {SPLIT_LINES}: split the work before review")
    if binaries:
        incomplete = True
        warnings.append(f"{len(binaries)} binary file(s) could not be scanned: {', '.join(binaries[:5])}")
    return {
        "base": base,
        "head": head,
        "base_sha": base_sha,
        "merge_base_sha": mb,
        "head_sha": head_sha,
        "files": len(files),
        "lines_changed": counted,
        "binary_files": len(binaries),
        "signals": signals,
        "warnings": warnings,
        "incomplete": incomplete,
        "size_only": only_size(signals) and not incomplete,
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
            detail = f"Git could not read the requested snapshot (exit {e.returncode})"
        else:
            detail = f"{type(e).__name__}: {e}"
        print(json.dumps({"error": detail, "minimum": "R3",
                          "note": "scan failed: treat as unknown, which counts as the highest level"}))
        return 2
    print(json.dumps(result, indent=2))
    return 3 if result["incomplete"] else 0


if __name__ == "__main__":
    sys.exit(main())
