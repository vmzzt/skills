#!/usr/bin/env python3
"""After a green full run, does the change since then ask for the full run again? (`ship` Step 1, "Pre-PR check")

Usage: rerun_scope.py --repo WORKTREE --base REMOTE/BRANCH --gate NAME -- COMMAND [ARG ...]

NAME and COMMAND are the ones the full run has in heavy_run.py (COMMAND: `gate.pre_pr` of the profile). The green commit
comes from the register of heavy_run.py, never from the caller, and a run of another command under that name does not count. The change is everything between that commit and HEAD, plus what the base gained since that run.

full   (exit 1) run the whole gate again. A file of the change is one of these:
         production code in a risk path (the globs of fast-lane/scripts/risk_scan.py, hints too, its names of money,
         access and infrastructure, and the .agent/risk-paths.json of the base); a dependency or a lockfile; a migration; build, test or CI
         configuration, also when it is written as code; a type that is not known as code or text; a link or a binary.
       Or: a test or a check got weaker (a skip, fewer tests, fewer assertions), a line that may delete data, 300 changed lines or more, a base that moved in
       such a file or in a file of this branch. In doubt too: no green run on record, a later run that was not
       green, uncommitted work, an old base, rules that cannot be read.
delta  (exit 0) the tests of the area, the local linter on the files it lists and, at most, a read of the quality
       server that starts no suite. The CI of the PR still runs whole.

Exit 0 delta, 1 full, 2 usage error.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# Files that decide how the code is built, tested or checked: a change there may move the result of any test.
CONFIG = [f"**/{n}" for n in (
    "bun.lock*", "deno.*", "composer.*", "*.gradle*", "gradle*", "pom.xml", "*.props", "*.targets", "*.sln", "global.json",
    "nuget.config", "go.work*", "rust-toolchain*", "build.rs", ".cargo", "Makefile", "*.mk", "CMakeLists.txt", "*.cmake", "justfile",
    "Taskfile*", "*.config.*", ".*rc", ".*rc.*", "tsconfig*", "jsconfig*", "babel*", "webpack*", "rollup*", "setup.py", "setup.cfg",
    "tox.ini", "noxfile.py", "conftest.py", "pytest.ini", ".coveragerc", "ruff.toml", "mypy.ini", "jest*.js", "jest*.ts",
    "setupTests.*", "karma*", ".pre-commit-config*", ".editorconfig", ".tool-versions", ".*-version", "Pipfile", "constraints*.txt",
    "nx.json", "turbo.json", "lerna.json", "pnpm-workspace.yaml", "sonar-project.properties", "Jenkinsfile*", ".circleci",
    "gulpfile*", "Gruntfile*", "esbuild*", "Rakefile", "build", "build.*", "build-*", "build_*", "setup*", "global-setup*", "*.setup.*", "*.conf.*", "*test-setup*", "*testSetup*",
    "settings.*", "settings_*", "ci", "ci.*", "run_test*", "run-test*", "tasks.py", "dodo.py",
    "*.workspace.*", "cypress/support", "cypress/plugins", "mix.exs", "rebar*", "Package.swift", "Podfile*", "*.podspec", "*.gemspec",
    "conanfile*", "vcpkg*", "*.sbt", "vendor", "third_party", "third-party", "buildSrc", "node_modules", "schema.*", "*migration*", "azure-pipelines*", "bitbucket-pipelines*", ".gitlab*")]
MORE_CODE = [f"**/*.{e}" for e in ("vue", "svelte", "dart", "c", "cc", "cpp", "h", "hpp", "sass", "less")]
# Data of a test only where a folder says so: the configuration of a runner is JSON too.
TEST_DATA = re.compile(r"(^|/)(_*fixtures?_*|testdata|test-data|golden|_*snapshots?_*|_*mocks?_*|data)/.*\.(json|txt|csv|xml|snap)", re.IGNORECASE)
LICENCE = re.compile(r"(.*/)?LICENSE(\.(md|txt))?")
ASSERTION = re.compile(r"\bassert|\bexpect\w*\s*\(|\bshould\b|\brequire\.|\bverify\w*\s*\(|\bt\.(Error|Fatal|Fail)", re.IGNORECASE)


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


class Full(Exception):
    """The answer is `full`, with this reason."""


class Bad(Exception):
    """Usage error."""


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def risk_scan():
    """risk_scan.py of the sibling skill: beside this one as called (installed, any prefix) or in the repository."""
    for me in (os.path.abspath(__file__), os.path.realpath(__file__)):
        skill = os.path.dirname(os.path.dirname(me))
        prefix = os.path.basename(skill).removesuffix("plan-and-execute")
        path = os.path.join(os.path.dirname(skill), prefix + "fast-lane", "scripts", "risk_scan.py")
        if os.path.isfile(path):
            return load("risk_scan", path)
    raise Full("risk_scan.py was not found: install fast-lane beside plan-and-execute")


def green_run(hr, repo, gate, command):
    """The last run of the gate in this worktree, when it is a green full run of a known commit."""
    runs = [r for r in hr.read_runs(hr.state_dir()) if r.get("name") == gate and r.get("worktree") == repo]
    if not runs:
        raise Full(f"no run of {gate} on record in this worktree")
    last = runs[-1]
    if last.get("exit") != 0 or last.get("moved"):
        raise Full(f"the last run of {gate} was not green")
    if last.get("command") != hashlib.sha256(json.dumps(command).encode()).hexdigest():
        raise Full(f"the last run of {gate} was another command, not the one given here")
    for key in ("commit", "base"):
        sha = str(last.get(key, ""))
        if not re.fullmatch(r"[0-9a-f]{40,64}", sha) or hr.git(repo, "cat-file", "-e", sha + "^{commit}").returncode:
            raise Full(f"the record of the last green {gate} has no {key} that is still a commit here")
    return last


class Rules:
    """What a changed file asks for, with the globs of risk_scan.py and the paths the base of the repository adds."""

    def __init__(self, rs, repo, base):
        self.rs, self.repo = rs, repo
        cfg = rs.load_config(repo, base)
        dropped = set(cfg.get("exclude_defaults", []))
        self.risk = {}
        for source in (rs.DEFAULTS, rs.HINTS, cfg.get("paths", {})):
            for row, globs in source.items():
                self.risk.setdefault(row, []).extend(g for g in globs if source is cfg.get("paths") or g not in dropped)
        self.risk["T6"] = list(cfg.get("pii_paths", []))
        self.config = CONFIG + rs.LOCKFILES + rs.HINTS["T8"]
        self.always = [g for g in rs.DEFAULTS["T7"] if g in rs.PROTECTED or g in ("skills/**", "**/prompts/**", ".gitlab-ci.yml", "**/Dockerfile*",
                                                                                   "**/docker-compose*")]
        self.large = cfg.get("large_lines", 300)

    def of_path(self, path, modes):
        """Why this path asks for the full run, or None."""
        rs = self.rs
        if modes - {"100644", "100755", None}:
            return "is a link or a submodule"
        for globs, what in ((self.config, "is a dependency file or build, test or CI configuration"), (self.always, "is CI, container or agent configuration")):
            if g := rs.matches(path, globs):
                return f"{what} ({g})"
        if rs.matches(path, rs.TEXT) or LICENCE.fullmatch(path):
            return None
        if rs.matches(path, rs.TESTS):
            return None if TEST_DATA.search(path) or rs.matches(path, rs.PLAIN + MORE_CODE) else "is of a type not known as test code or data"
        for row, globs in self.risk.items():
            if g := rs.matches(path, globs):
                return f"is production code in a risk path (row {row[1:]}, {g})"
        if row := rs.kept_by_name(path, "-", False):
            return f"has the name of a risk path (row {row[1:]})"
        return None if rs.matches(path, rs.PLAIN + MORE_CODE) else "is of a type not known as code or text"

    def of_lines(self, old, new):
        """{path: why} of what the changed lines say: a weaker test or check, a line that may delete data."""
        rs, found, tests, asserts = self.rs, {}, {}, {}
        deletes = (rs.IRREVERSIBLE, rs.TRUNCATE_IN_STRING, rs.DATA_LOSS_FLAG, rs.BULK_DELETE)
        for path, sign, text in rs.changed_lines(self.repo, old, new):
            if rs.matches(path, rs.TEXT):
                continue
            in_test = bool(rs.matches(path, rs.TESTS))
            if in_test and rs.TEST_DEF.search(text):
                tests[path] = tests.get(path, 0) + (1 if sign == "+" else -1)
            if in_test and ASSERTION.search(text):
                asserts[path] = asserts.get(path, 0) + (1 if sign == "+" else -1)
            if sign == "+" and rs.WEAKEN.search(text):
                found.setdefault(path, "turns a test or a check off")
            if not in_test and rs.THRESHOLD.search(text):
                found.setdefault(path, "changes a coverage threshold")
            if sign == "+" and not in_test and any(x.search(text) for x in deletes):
                found.setdefault(path, "adds a line that may delete data")
        found.update({p: "has fewer assertions than before" for p, n in asserts.items() if n < 0})
        found.update({p: "has fewer tests than before" for p, n in tests.items() if n < 0})
        return found

    def reasons(self, old, new):
        """([(path, lines)], {path: why}) of the change between two commits."""
        rs, repo = self.rs, self.repo
        files, before, after = rs.changed(repo, old, new), rs.tree(repo, old), rs.tree(repo, new)
        why = {p: w for p, _ in files if (w := self.of_path(p, {before.get(p), after.get(p)}))}
        for path, lines in files:
            if lines is None:
                why.setdefault(path, "is a binary, so its change cannot be read")
        for path, text in self.of_lines(old, new).items():
            why.setdefault(path, text)
        return files, why


def shown(names, limit=5):
    return ", ".join(names[:limit]) + (f" and {len(names) - limit} more" if len(names) > limit else "")


def refuse(why, where=""):
    if why:
        first = [f"{p} {w}" for p, w in list(why.items())[:3]]
        raise Full(where + "; ".join(first) + (f"; and {len(why) - 3} more" if len(why) > 3 else ""))


def answer(hr, repo, base, gate, command):
    """The text of `delta`. Raises Full."""
    try:
        hr.refuse_open_code(repo)
        tip = hr.base_tip(repo, base)
    except hr.Refused as e:
        raise Full(str(e)) from None
    last = green_run(hr, repo, gate, command)
    green, head = last["commit"], hr.snapshot(repo)[0]
    rs = risk_scan()
    rules = Rules(rs, repo, tip)
    files, why = rules.reasons(green, head)
    refuse(why)
    lines = sum(n or 0 for p, n in files if not rs.matches(p, rs.TEXT))
    if lines >= rules.large:
        raise Full(f"{lines} changed lines since the green run, {rules.large} or more")
    if tip != last["base"]:
        if hr.git(repo, "merge-base", "--is-ancestor", last["base"], tip).returncode:
            raise Full(f"{base} was rewritten since the green run")
        moved, why = rules.reasons(last["base"], tip)
        refuse(why, f"{base} moved: ")
        ours = {p for p, _ in rs.changed(repo, rs.git(repo, "merge-base", tip, head).strip(), head)}
        both = [p for p, _ in moved if p in ours]
        if both:
            raise Full(f"{base} moved in files this branch changes: {shown(both)}")
    where = f"{gate} was green at {green[:9]} ({last.get('end', '')[:16]})"
    if not files:
        return f"nothing changed since then; {where}. Nothing to run."
    names = [p for p, _ in files]
    return (f"{len(files)} file(s) since then, none that asks for the full run; {where}.\n"
            f"run: the tests of the area; the local linter on {' '.join(names)}; at most a read of the quality server, with no new suite.\n"
            f"say: full run at {green[:9]}; only the delta after it: {shown(names)}.")


def main():
    hr = load("heavy_run", os.path.join(HERE, "heavy_run.py"))
    p = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("repo", "base", "gate"):
        p.add_argument("--" + name, required=True)
    argv = sys.argv[1:]
    cut = argv.index("--") if "--" in argv else len(argv)
    a, command = p.parse_args(argv[:cut]), argv[cut + 1:]
    try:
        if not command:
            raise Bad("give the command of the full run after --")
        if not a.gate.strip():
            raise Bad("--gate is the name of the full run in heavy_run.py")
        repo = hr.worktree(a.repo)
        hr.remote_branch(repo, a.base)
    except (Bad, hr.Bad) as e:
        print(f"rerun_scope: {e}", file=sys.stderr)
        return 2
    try:
        print("delta: " + answer(hr, repo, a.base, a.gate, command))
        return 0
    except Full as e:
        print(f"full: {e}")
    except Exception as e:  # what cannot be read is never a delta
        print(f"full: the change could not be read ({type(e).__name__}: {str(e)[:200]})")
    return 1


if __name__ == "__main__":
    sys.exit(main())
