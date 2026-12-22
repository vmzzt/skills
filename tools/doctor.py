#!/usr/bin/env python3
"""Doctor: are the skills standing on this machine? One command, read only, one line per check.

Usage: doctor.py [--repo DIR] [--home DIR] [--claude-dir DIR] [--agents-dir DIR] [--project DIR] [--prefix P]
                 [--builtins FILE] [--strict-tools] [--json] [--call SKILL [--claude-bin PATH] [--model ID] [--timeout S]]

The truth is the list the program itself gives: Claude Code is started on a throwaway copy of the profile under
test, with no login and no model, and its first event (`init`, field `skills`) is read; Codex is asked with
`codex debug prompt-input`. A core skill missing from that list is FAIL, whatever the cause; the files only
explain the cause and the fix. Three states: OK, FAIL, NOT CHECKED (a program not installed, a failed question,
an absent optional hook or tool: never OK, never a failure); the last line counts them. Exit 0 with no FAIL, 1
with one, 2 when a path given on the command line does not exist.

  skills.claude  every core skill in the list, pointing at this repository (real path), not hidden by
                 `skillOverrides`, and the built-in command of the same name turned off
  skills.codex   every core skill in the list of Codex, from this repository
  hooks          the path written in each hook command (`$HOME`, `~` resolved) exists and is ours;
                 `disableAllHooks` is FAIL
  project        with --project: skills the instruction files cite (`@file` and `.md` references followed) that a
                 setting hides; the files read are shown
  tools          optional tools: version, or the install line and the gate that does not exist without it
  repo           on main, no modified tracked file, at the head of origin/main (no lock, no write)
  --call SKILL   one real call (model cost, never default): the text that comes back is ours

The profile asked (--claude-dir, --home, CODEX_HOME) reaches every program called and every fix printed. Programs
run in a throwaway HOME and config folder: nothing is written in the profile. --json: {"exit", "counts", "checks"}.
"""
import argparse
import glob
import json
import mmap
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
OK, FAIL, NC = "OK", "FAIL", "NOT CHECKED"
HOOKS = ("guard", "prompt_log", "skill_reminder", "entry_gate", "exit_gate", "merge_gate")
OPTIONAL_HOOKS = ("prompt_log",)
HIDDEN = ("off", "user-invocable-only")
REFUSAL = ("isn't loaded", "Nothing started", "built-in command of that name")
BUILTIN_NAMES = re.compile(rb"turns off both built-in commands, /([\w-]+) and /([\w-]+)")
SECRET_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN", "OPENAI_API_KEY")

# name, binaries, skills, the gate that does not exist without it, install line
TOOLS = (
    ("vale", ("vale",), "clear-writing, work-communication", "the prose measure (sentence length, passive voice, banned words)", "download vale_3.30.0_Linux_64-bit.tar.gz from github.com/vale-cli/vale/releases, check its sha256, put vale on PATH"),
    ("lizard", ("lizard",), "quality-gate", "the complexity ratchet (metrics.py --run-lizard)", "pip install --only-binary :all: lizard==1.26.1"),
    ("gitleaks", ("gitleaks",), "secure-review, ship, deliver-task", "the secret scan of the diff", "download v8.30.1 from github.com/gitleaks/gitleaks/releases and check its sha256"),
    ("semgrep", ("semgrep",), "secure-review", "the SAST pass", "pipx install semgrep==1.188.0"),
    ("osv-scanner", ("osv-scanner",), "supply-chain, secure-review, vulnerability-management", "the known-vulnerability and license scan", "go install github.com/google/osv-scanner/v2/cmd/osv-scanner@v2.7.1"),
    ("grype", ("grype",), "vulnerability-management, containers", "the scan of images and SBOMs with EPSS and KEV", "download v0.122.1 from github.com/anchore/grype/releases and check its sha256"),
    ("trivy", ("trivy",), "containers, infrastructure-as-code", "the config and image scan", "download v0.77.0 from github.com/aquasecurity/trivy/releases and check its sha256"),
    ("checkov", ("checkov",), "infrastructure-as-code, containers, cloud-security", "the policy scan of IaC", "pipx install checkov==3.4.14"),
    ("conftest", ("conftest",), "infrastructure-as-code", "the house rules over the plan JSON", "download the release the project pins from github.com/open-policy-agent/conftest/releases and check its sha256"),
    ("hadolint", ("hadolint",), "containers", "the Dockerfile rules", "download v2.16.1 from github.com/hadolint/hadolint/releases and check its sha256"),
    ("cosign", ("cosign",), "containers", "the check of the signature of a shipped digest", "download the release the project pins from github.com/sigstore/cosign/releases and check its sha256"),
    ("zizmor", ("zizmor",), "review, secure-review", "the security scan of workflows", "pipx install zizmor==1.33.1"),
    ("actionlint", ("actionlint",), "review, secure-review", "the syntax check of workflows", "go install github.com/rhysd/actionlint/cmd/actionlint@v1.7.12"),
    ("markdownlint-cli2", ("markdownlint-cli2",), "clear-writing, work-communication", "the Markdown structure check", "npm install -g markdownlint-cli2"),
    ("lychee", ("lychee",), "clear-writing, work-communication", "the broken-link check", "cargo install lychee --version 0.24.2 --locked"),
    ("ruff", ("ruff",), "implement", "the Python complexity and blind-except rules", "pipx install ruff"),
    ("squawk", ("squawk",), "data-evolution", "the PostgreSQL migration lint", "npm install -g squawk-cli@2.75.0"),
    ("dependency-cruiser", ("depcruise",), "software-architecture", "the import-cycle and layer rule for TypeScript", "npm install -g dependency-cruiser@18.9.1"),
    ("import-linter", ("lint-imports",), "software-architecture", "the layer contracts for Python", "pipx install import-linter"),
    ("infracost", ("infracost",), "capacity-and-cost", "the monthly cost of a Terraform change", "download v0.10.54 from github.com/infracost/infracost/releases and check its sha256"),
    ("k6", ("k6",), "observability", "the load test with thresholds", "download v2.4.0 from github.com/grafana/k6/releases and check its sha256"),
    ("hyperfine", ("hyperfine",), "observability", "the benchmark samples of a command", "cargo install hyperfine --version 1.19.0 --locked"),
    ("uv", ("uv",), "audio-transcription", "running the transcription script with its pinned dependencies", "pipx install uv"),
    ("ffmpeg", ("ffmpeg",), "audio-transcription", "the audio conversion for whisper.cpp", "apt install ffmpeg"),
    ("gh", ("gh",), "ship, review, deliver-task", "reading and opening PRs", "apt install gh"),
)


class Check:
    def __init__(self, id, status, summary, fix=""):
        self.id, self.status, self.summary, self.fix = id, status, summary, fix

    def as_dict(self):
        return {"id": self.id, "status": self.status, "summary": self.summary, "fix": self.fix}


def q(path):
    return shlex.quote(str(path))


def run(cmd, cwd=None, timeout=15, env=None):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 127, "", str(e)
    return r.returncode, r.stdout, r.stderr


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}, None
    except (OSError, ValueError) as e:
        return {}, f"{path}: {getattr(e, 'msg', e)}"
    return (data, None) if isinstance(data, dict) else ({}, f"{path}: not a JSON object")


def clean_env(c, tmp, **extra):
    """The environment of every program the doctor starts: a throwaway HOME, no credential, so nothing is
    written in the profile and no model is called."""
    env = {k: v for k, v in os.environ.items() if k not in SECRET_ENV and not k.startswith("XDG_")}
    env.update(PATH=c.path or "", HOME=os.path.join(tmp, "home"), **extra)
    os.makedirs(env["HOME"], exist_ok=True)
    return env


def our(c, path):
    real = os.path.realpath(path)
    return real == c.repo_real or real.startswith(c.repo_real + os.sep)


def install_cmd(c, tool, *more):
    parts = [f"CLAUDE_CONFIG_DIR={q(c.claude_dir)}" if tool == "claude-code" else "", f"HOME={q(c.home)}",
             f"bash {q(c.repo + '/install/install.sh')} --tool {tool}", *more, "--confirm"]
    return " ".join(x for x in parts if x)


# ---- Claude Code: the list the program gives ---------------------------------------------------------

def settings_files(c):
    files = [os.path.join(c.claude_dir, "settings.json")]  # the program reads no settings.local.json here
    if c.project:
        files += [os.path.join(c.project, ".claude", "settings.json"), os.path.join(c.project, ".claude", "settings.local.json")]
    return files


def merged_settings(c):
    over, env, errors, data0 = {}, {}, [], {}
    for i, path in enumerate(settings_files(c)):
        data, err = read_json(path)
        if err:
            errors.append(err)
        if i == 0:
            data0 = data
        over.update(data.get("skillOverrides") if isinstance(data.get("skillOverrides"), dict) else {})
        env.update(data.get("env") if isinstance(data.get("env"), dict) else {})
    return over, env, errors, data0


def start_claude(c):
    """(init event or None, why not): the program is started on a copy of the profile and stopped by the
    missing login; the event it prints first carries the list of skills."""
    binary = shutil.which(c.claude_bin, path=c.path) if os.sep not in c.claude_bin else c.claude_bin
    if not binary or not os.access(binary, os.X_OK):
        return None, f"`{c.claude_bin}` is not installed or not on PATH"
    with tempfile.TemporaryDirectory() as tmp:
        cfg = os.path.join(tmp, "cfg")
        os.makedirs(cfg)
        for sub in ("skills", "plugins"):
            src = os.path.join(c.claude_dir, sub)
            if os.path.isdir(src):
                os.symlink(src, os.path.join(cfg, sub))
        data, _ = read_json(os.path.join(c.claude_dir, "settings.json"))
        data.pop("hooks", None)  # hooks do not change the list, and they would run
        with open(os.path.join(cfg, "settings.json"), "w", encoding="utf-8") as f:
            json.dump(data, f)
        cwd = c.project or os.path.join(tmp, "cwd")
        os.makedirs(cwd, exist_ok=True)
        code, out, err = run([binary, "-p", "x", "--output-format", "stream-json", "--verbose"], cwd=cwd, timeout=60,
                             env=clean_env(c, tmp, CLAUDE_CONFIG_DIR=cfg))
    for line in out.splitlines():
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if isinstance(o, dict) and o.get("subtype") == "init" and isinstance(o.get("skills"), list):
            return o, ""
    return None, f"no init event (exit {code}): {(err or out).strip()[:100]}"


def builtin_file(c):
    """{name: (override key, environment switch)} of the dated file; {} when it cannot be read."""
    rows = {}
    try:
        with open(c.builtins, encoding="utf-8") as f:
            for line in f:
                p = line.split()
                if p and not line.startswith("#"):
                    rows[p[0]] = (p[1] if len(p) > 1 else p[0], p[2] if len(p) > 2 else "")
    except OSError:
        pass
    return rows


def builtin_names(c, binary, rows):
    """(names, source): from the program when it says them, else from the dated file, else (None, "")."""
    if binary:
        try:
            with open(os.path.realpath(binary), "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
                found = BUILTIN_NAMES.search(m)
                got = {x.decode() for x in found.groups()} if found else None
            if got:
                return got, "the program"
        except (OSError, ValueError):
            pass
    return (set(rows), "install/builtin-commands.txt") if rows else (None, "")


def check_claude(c):
    init, why = start_claude(c)
    if init is None:
        return [Check("skills.claude", NC, f"the list of skills of Claude Code was not read: {why}")]
    over, env, errors, _ = merged_settings(c)
    binary = shutil.which(c.claude_bin, path=c.path)
    keys = builtin_file(c)
    names, source = builtin_names(c, binary, keys)
    listed = set(init["skills"])
    out = [Check("settings", FAIL, f"unreadable settings file: {e}") for e in errors]
    bad, causes = [], []
    for name in c.core:
        path = os.path.join(c.skills_claude, name)
        cause = None
        if name not in listed:
            if over.get(name) in HIDDEN:
                cause = f'skillOverrides sets it to "{over[name]}"'
                fix = f'delete "{name}" from skillOverrides in {c.claude_dir}/settings.json'
            elif not os.path.lexists(path):
                cause, fix = "not linked", install_cmd(c, "claude-code")
            elif not os.path.exists(path):
                cause, fix = "broken link", install_cmd(c, "claude-code", "--prune")
            else:
                cause, fix = "not in the list of the program", install_cmd(c, "claude-code")
        elif not our(c, path):
            cause = f"not ours: it resolves to {os.path.realpath(path)}, outside {c.repo}"
            fix = f"remove {q(path)} and rerun {install_cmd(c, 'claude-code')} (or --prefix sk-)"
        elif over.get(name) == "user-invocable-only":
            cause = 'skillOverrides sets it to "user-invocable-only": the model cannot call it'
            fix = f'delete "{name}" from skillOverrides in {c.claude_dir}/settings.json'
        elif names and name in names:
            key, switch = keys.get(name, (name, ""))
            if over.get(key) != "off" and not (switch and (c.environ.get(switch) == "1" or env.get(switch) == "1")):
                cause = f'the built-in /{name} of the program wins: the call answers "Nothing started"'
                fix = install_cmd(c, "claude-code") + f'   (writes "{key}": "off" in skillOverrides)'
        if cause:
            bad.append(name)
            causes.append(Check(f"skills.claude.{name}", FAIL, f"{name}: {cause}", fix))
    ver = init.get("claude_code_version", "?")
    if not bad:
        out.append(Check("skills.claude", OK, f"{len(c.core)}/{len(c.core)} core skills in the list of Claude Code {ver}, ours, none hidden"))
    else:
        out.append(Check("skills.claude", FAIL, f"{len(c.core) - len(bad)}/{len(c.core)} in the list of Claude Code {ver}; missing or wrong: {', '.join(bad)}"))
    if names is None:
        out.append(Check("builtin", NC, f"names of built-in commands: neither the program nor {c.builtins} could be read"))
    return out + causes


# ---- Codex -------------------------------------------------------------------------------------------

def strings_of(o):
    """Every string inside a JSON value, as a list."""
    if isinstance(o, str):
        return [o]
    return [t for x in (o if isinstance(o, list) else o.values() if isinstance(o, dict) else []) for t in strings_of(x)]


def codex_list(c):
    """({name: real path of its SKILL.md}, why not): `codex debug prompt-input`, with or without descriptions."""
    binary = shutil.which("codex", path=c.path)
    if not binary:
        return None, "`codex` is not installed or not on PATH"
    with tempfile.TemporaryDirectory() as tmp:
        home = os.path.join(tmp, "codex")
        os.makedirs(home)
        src = os.path.join(c.codex_home, "skills")
        if os.path.isdir(src):
            os.symlink(src, os.path.join(home, "skills"))
        for f in ("config.toml",):
            if os.path.isfile(os.path.join(c.codex_home, f)):
                shutil.copy(os.path.join(c.codex_home, f), home)
        env = clean_env(c, tmp, CODEX_HOME=home)
        env["HOME"] = c.home  # read only: `~/.agents/skills` is under it
        code, out, err = run([binary, "debug", "prompt-input", "x"], cwd=tmp, timeout=40, env=env)
    try:
        texts = strings_of(json.loads(out))
    except ValueError:
        return None, f"the answer is not JSON (exit {code}): {(err or out).strip()[:80]}"
    text = "\n".join(t for t in texts if "### Available skills" in t)
    if not text:
        return None, "no list of skills in the answer"
    roots = {m[0]: m[1] for m in re.findall(r"`(r\d+)` = `([^`]+)`", text)}
    found = {}
    for line in text.splitlines():
        m = re.match(r"- ([^:]+): .*?\(file: (r\d+)/(.+?)\)\s*$", line)
        if m and m[2] in roots:
            found.setdefault(m[1], os.path.join(roots[m[2]], m[3]))
    return found, ""


def check_codex(c):
    found, why = codex_list(c)
    if found is None:
        return [Check("skills.codex", NC, f"the list of skills of Codex was not read: {why}")]
    absent = [n for n in c.core if n not in found]
    foreign = [n for n in c.core if n in found and not our(c, found[n])]
    if not absent and not foreign:
        return [Check("skills.codex", OK, f"{len(c.core)}/{len(c.core)} core skills in the list of Codex, ours")]
    parts = ([f"{len(absent)} absent ({', '.join(absent)})"] if absent else []) + ([f"{len(foreign)} not ours ({', '.join(foreign)})"] if foreign else [])
    target = os.path.join(c.codex_home, "skills")
    return [Check("skills.codex", FAIL, f"{len(c.core) - len(absent) - len(foreign)}/{len(c.core)} in the list of Codex: " + "; ".join(parts),
                  f"bash {q(c.repo + '/install/install.sh')} --target {q(target)} --roles codex --confirm")]


# ---- hooks -------------------------------------------------------------------------------------------

def expand(c, text):
    for var in ("${CLAUDE_CONFIG_DIR:-$HOME/.claude}", "${CLAUDE_CONFIG_DIR:-${HOME}/.claude}", "${CLAUDE_CONFIG_DIR}", "$CLAUDE_CONFIG_DIR"):
        text = text.replace(var, c.claude_dir)
    for var in ("${HOME}", "$HOME"):
        text = text.replace(var, c.home)
    return re.sub(r"(?<![\w$])~(?=/|\s|$)", c.home, text)


def check_hooks(c):
    data, err = read_json(os.path.join(c.claude_dir, "settings.json"))
    if err:
        return [Check("hooks", NC, f"settings.json unreadable, hooks not checked: {err}")]
    if data.get("disableAllHooks") is True:
        return [Check("hooks", FAIL, "disableAllHooks is true in settings.json: no hook runs, ours included",
                      f'remove "disableAllHooks" from {c.claude_dir}/settings.json')]
    commands = [expand(c, x) for x in strings_of(data.get("hooks", {}))]
    out = []
    for h in HOOKS:
        mine = os.path.join(c.repo, "harness", f"{h}.py")
        paths = {p for cmd in commands for p in re.findall(rf"[^\s\"'`;|&()=]*/{h}\.py", cmd)}
        fix_wire = f"merge the {h} entry of {c.repo}/harness/settings.example.json into {c.claude_dir}/settings.json"
        if not paths:
            if os.path.exists(os.path.join(c.claude_dir, "hooks", f"{h}.py")) and h not in OPTIONAL_HOOKS:
                out.append(Check(f"hooks.{h}", FAIL, f"{h}: the file is linked, but no hook command calls it: the rule is off", fix_wire))
            else:
                out.append(Check(f"hooks.{h}", NC, f"{h}: no hook command calls it (hooks are optional)", fix_wire))
            continue
        wrong = [p for p in sorted(paths) if not os.path.exists(p)]
        foreign = [p for p in sorted(paths) if os.path.exists(p) and os.path.realpath(p) != os.path.realpath(mine)]
        if wrong:
            out.append(Check(f"hooks.{h}", FAIL, f"{h}: the command calls {wrong[0]}, which does not exist: the hook exits 2 on every call",
                             install_cmd(c, "claude-code", "--hooks")))
        elif foreign:
            out.append(Check(f"hooks.{h}", FAIL, f"{h}: the command calls {foreign[0]}, which is not {mine}", install_cmd(c, "claude-code", "--hooks")))
        else:
            out.append(Check(f"hooks.{h}", OK, f"{h}: the command calls {sorted(paths)[0]}, which is ours"))
    return out


# ---- project instructions ----------------------------------------------------------------------------

def project_files(project):
    start = ["CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", ".agent/profile.md", ".claude/CLAUDE.md"] + \
        sorted(os.path.relpath(p, project) for p in glob.glob(os.path.join(glob.escape(project), ".claude", "rules", "**", "*.md"), recursive=True))
    seen, order, todo = set(), [], [os.path.join(project, x) for x in start]
    while todo and len(order) < 60:
        path = todo.pop(0)
        real = os.path.realpath(path)
        if real in seen or not os.path.isfile(real):
            continue
        seen.add(real)
        order.append(path)
        try:
            with open(real, encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        for ref in re.findall(r"(?<![\w@])@(\S+?\.md)\b", text) + re.findall(r"\]\(([^)#\s]+\.md)\)", text) + re.findall(r"`([^`\s]+\.md)`", text):
            ref = re.sub(r"^~(?=/)", os.path.expanduser("~"), ref)
            todo.append(ref if os.path.isabs(ref) else os.path.join(os.path.dirname(real), ref))
    return order


def check_project(c):
    over, _, _, _ = merged_settings(c)
    hidden = {n: t for n, t in over.items() if t in HIDDEN}
    files = project_files(c.project)
    shown = ", ".join(os.path.relpath(p, c.project) for p in files) or "none"
    cited = []
    for path in files:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
        for n, line in enumerate(lines, 1):
            for name, tier in hidden.items():
                e = re.escape(name)
                if re.search(rf"`/?{e}`|(?<![\w`-])/{e}(?![\w-])|SKILLS_DIR/{e}/", line):
                    cited.append((os.path.relpath(path, c.project), n, name, tier))
    if not cited:
        return [Check("project", OK, f"{len(files)} file(s) read ({shown}): none cites a skill that a setting hides ({len(hidden)} hidden)")]
    return [Check(f"project.{name}", FAIL, f'{rel}:{n} cites `{name}`, which skillOverrides sets to "{tier}" (files read: {shown})',
                  f'remove `{name}` from {rel}, or delete "{name}" from skillOverrides in {c.claude_dir}/settings.json')
            for rel, n, name, tier in cited]


# ---- tools, repository, real call --------------------------------------------------------------------

def check_tools(c):
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        env = clean_env(c, tmp)
        for name, bins, skills, gate, install in TOOLS:
            found = next((b for b in (shutil.which(x, path=c.path) for x in bins) if b), None)
            if not found:
                out.append(Check(f"tools.{name}", FAIL if c.strict_tools else NC, f"{name}: absent. Without it this gate does not exist: {gate} ({skills})", install))
                continue
            version = "version not read"
            for args in (["--version"], ["version"]):
                code, text, err = run([found, *args], cwd=tmp, timeout=8, env=env)
                line = next((x.strip() for x in (text or err).splitlines() if x.strip()), "")
                if code == 0 and line:
                    version = line[:60]
                    break
            out.append(Check(f"tools.{name}", OK, f"{name}: {version} ({skills})"))
    return out


def check_repo(c):
    g = lambda *a: run(["git", "--no-optional-locks", "-C", c.repo, *a], timeout=15)  # noqa: E731
    code, head, _ = g("rev-parse", "HEAD")
    if code != 0:
        return [Check("repo", NC, f"{c.repo} is not a git checkout: freshness not read")]
    head, out = head.strip(), []
    branch = g("rev-parse", "--abbrev-ref", "HEAD")[1].strip()
    dirty = [x for x in g("status", "--porcelain", "--untracked-files=no")[1].splitlines() if x.strip()]
    code, text, err = run(["git", "--no-optional-locks", "-C", c.repo, "ls-remote", "origin", "refs/heads/main"], timeout=20,
                          env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if code != 0 or not text.split():
        why = (err.strip().splitlines() or ["no answer"])[-1][:80]
        out.append(Check("repo.main", NC, f"origin/main could not be read ({why})"))
    else:
        remote = text.split()[0]
        if remote == head:
            out.append(Check("repo.main", OK, f"{c.repo} is at the head of origin/main ({head[:10]})"))
        elif g("cat-file", "-e", remote)[0] == 0 and g("merge-base", "--is-ancestor", remote, head)[0] == 0:
            out.append(Check("repo.main", OK, f"{c.repo} contains origin/main ({remote[:10]}) and is ahead of it"))
        else:
            out.append(Check("repo.main", FAIL, f"{c.repo} is behind origin/main: local {head[:10]}, main {remote[:10]}", f"git -C {q(c.repo)} pull --ff-only"))
    if branch != "main":
        out.append(Check("repo.branch", FAIL, f"{c.repo} is on branch {branch}, not main: the skills in use are that branch", f"git -C {q(c.repo)} switch main"))
    if dirty:
        out.append(Check("repo.clean", FAIL, f"{c.repo} has {len(dirty)} modified tracked file(s): the skills in use are not what main holds"))
    return out


def check_call(c, skill):
    cid = f"call.{skill}"
    paths = glob.glob(os.path.join(glob.escape(c.repo), "core", "*", glob.escape(skill), "SKILL.md"))
    if not paths:
        return [Check(cid, FAIL, f"{skill} is not a core skill of {c.repo}", "give the name of a skill under core/")]
    with open(paths[0], encoding="utf-8") as f:
        text = f.read()
    body = text.split("\n---", 1)[-1].lstrip("-\n") if text.startswith("---") else text
    picks = [x.strip() for x in body.splitlines() if len(x.strip()) > 25 and not x.startswith(("#", "Commands here run as"))]
    marks = [f"# {skill}"] + picks[:1]
    binary = shutil.which(c.claude_bin, path=c.path) if os.sep not in c.claude_bin else c.claude_bin
    if not binary:
        return [Check(cid, NC, f"`{c.claude_bin}` is not installed or not on PATH: no real call")]
    cmd = [binary, "-p", f'Call the Skill tool exactly once with skill "{skill}". Then reply with the single word ok and nothing else.',
           "--output-format", "stream-json", "--verbose", "--allowedTools", "Skill"] + (["--model", c.model] if c.model else [])
    with tempfile.TemporaryDirectory() as cwd:
        env = {**os.environ, "CLAUDE_CONFIG_DIR": c.claude_dir, "HOME": c.home}  # the profile asked, with its login
        code, out, err = run(cmd, cwd=cwd, timeout=c.timeout, env=env)
    if code != 0 and not out:
        return [Check(cid, FAIL, f"the call failed (exit {code}): {err.strip()[:120]}")]
    flat = []
    for line in out.splitlines():
        try:
            flat += strings_of(json.loads(line))
        except ValueError:
            flat.append(line)
    flat = "\n".join(flat)
    refused = next((r for r in REFUSAL if r in flat), None)
    if refused:
        return [Check(cid, FAIL, f'the call to {skill} did not load our text: the answer says "{refused}"', install_cmd(c, "claude-code"))]
    missing = [m for m in marks if m not in flat]
    if missing:
        return [Check(cid, FAIL, f"the call to {skill} came back, but the text is not the one of {c.repo} (not found: {missing[0][:60]!r})", install_cmd(c, "claude-code"))]
    return [Check(cid, OK, f"the real call to {skill} loaded the text of {c.repo}")]


# ---- main --------------------------------------------------------------------------------------------

def parser():
    p = argparse.ArgumentParser(description="Are the skills standing on this machine? Read only.")
    p.add_argument("--project", help="a project folder: its instruction files are read")
    p.add_argument("--repo", help="the skills repository the links must point to (default: the one this script is in)")
    p.add_argument("--home", help="read this folder as HOME (another account)")
    p.add_argument("--claude-dir", help="the Claude Code config folder (default: $CLAUDE_CONFIG_DIR or HOME/.claude)")
    p.add_argument("--agents-dir", help="the folder that holds skills/ for Codex installs (default: HOME/.agents)")
    p.add_argument("--builtins", help="list of built-in command names (default: install/builtin-commands.txt)")
    p.add_argument("--prefix", default="", help="the core was installed as P<name> (install.sh --prefix)")
    p.add_argument("--strict-tools", action="store_true", help="an absent optional tool is FAIL")
    p.add_argument("--call", metavar="SKILL", help="one real call that loads SKILL (model cost)")
    p.add_argument("--claude-bin", default="claude", help="the program of Claude Code")
    p.add_argument("--model", help="model for --call")
    p.add_argument("--timeout", type=int, default=180, help="seconds for --call")
    p.add_argument("--json", action="store_true", help="print JSON for a watcher")
    return p


def build_context(a):
    for opt, path in (("--home", a.home), ("--claude-dir", a.claude_dir), ("--agents-dir", a.agents_dir), ("--repo", a.repo), ("--project", a.project)):
        if path and not os.path.isdir(path):
            print(f"doctor: {opt} {path}: no such folder", file=sys.stderr)
            sys.exit(2)
    c = argparse.Namespace()
    c.environ, c.path = os.environ, os.environ.get("PATH")
    c.home = os.path.abspath(a.home or os.path.expanduser("~"))
    c.claude_dir = os.path.abspath(a.claude_dir or (os.environ.get("CLAUDE_CONFIG_DIR") if not a.home else "") or os.path.join(c.home, ".claude"))
    c.skills_claude = os.path.join(c.claude_dir, "skills")
    c.codex_home = os.path.abspath((os.environ.get("CODEX_HOME") if not a.home else "") or os.path.join(c.home, ".codex"))
    c.project = os.path.abspath(a.project) if a.project else ""
    c.prefix, c.strict_tools, c.claude_bin, c.model, c.timeout = a.prefix, a.strict_tools, a.claude_bin, a.model, a.timeout
    c.repo = os.path.abspath(a.repo or os.path.dirname(HERE))
    c.repo_real = os.path.realpath(c.repo)
    found = glob.glob(os.path.join(glob.escape(c.repo), "core", "*", "*", "SKILL.md"))
    c.core = sorted(a.prefix + os.path.basename(os.path.dirname(p)) for p in found)
    own = os.path.join(c.repo, "install", "builtin-commands.txt")  # a checkout older than this file: use ours
    c.builtins = os.path.abspath(a.builtins or (own if os.path.exists(own) else os.path.join(os.path.dirname(HERE), "install", "builtin-commands.txt")))
    if not c.core:
        print(f"doctor: no core skill under {c.repo} (core/<family>/<skill>/SKILL.md)", file=sys.stderr)
        sys.exit(2)
    return c


def main(argv=None):
    a = parser().parse_args(argv)
    c = build_context(a)
    checks = []
    steps = [check_claude, check_codex, check_hooks, check_tools, check_repo] + ([check_project] if c.project else [])
    for step in steps:
        try:
            checks += step(c)
        except Exception as e:  # a broken check is a visible FAIL, never a silent skip
            checks.append(Check(step.__name__.replace("check_", ""), FAIL, f"the check itself failed: {type(e).__name__}: {e}"))
    if a.call:
        checks += check_call(c, a.call)
    n = {s: sum(x.status == s for x in checks) for s in (OK, FAIL, NC)}
    code = 1 if n[FAIL] else 0
    if a.json:
        print(json.dumps({"exit": code, "repo": c.repo, "counts": n, "checks": [x.as_dict() for x in checks]}, indent=2, ensure_ascii=False))
        return code
    for x in checks:
        print(f"{x.status:<11} {x.id:<26} {x.summary}")
        if x.fix and x.status != OK:
            print(f"{'':<11} fix: {x.fix}")
    print(f"doctor: {n[OK]} OK, {n[FAIL]} FAIL, {n[NC]} NOT CHECKED -> exit {code}")
    return code


if __name__ == "__main__":
    sys.exit(main())
