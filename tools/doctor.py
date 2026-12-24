#!/usr/bin/env python3
"""Doctor: are the skills standing on this machine? One command, read only, one line per check.

Usage: doctor.py [--repo DIR] [--home DIR] [--claude-dir DIR] [--agents-dir DIR] [--project DIR] [--prefix P]
                 [--builtins FILE] [--strict-tools] [--json] [--call SKILL [--claude-bin PATH] [--model ID] [--timeout S]]

The truth is the list the program itself gives. Claude Code starts on a throwaway copy of the profile: only the
SKILL.md files, the commands and the settings that shape the list, in an empty folder, with a closed environment (no
credential) and the model address on a closed local port; it is stopped when the list is read. Codex answers
`codex debug prompt-input` the same way. A core skill missing from the list, or listed without its whole
description, is FAIL; the files only explain the cause and the fix. Three states: OK, FAIL, NOT CHECKED (what could
not be seen: never OK, never a failure); the last line counts them. Exit 0 with no FAIL, 1 with one, 2 when a path
given on the command line does not exist.

  skills.claude  every core skill in the list with its whole description, from this repository, not hidden by
                 `skillOverrides`, and the built-in command of the same name turned off
  skills.codex   every core skill in the list of Codex, from this repository
  hooks          the path in each hook command exists and is ours; `disableAllHooks` is FAIL
  project        with --project: skills its instruction files cite (references followed) that a setting hides
  tools          optional tools: version, or the install line and the gate that does not exist without it
  repo           on main, no modified tracked file, at the head of origin/main (no lock, no write)
  --call SKILL   one real call (model cost, never default): the text that comes back is ours

The profile asked reaches every program called and every fix printed; nothing is written in it. --json for a watcher.
"""
import argparse
import glob
import importlib.util
import json
import mmap
import os
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from typing import NamedTuple

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("skill_listing", os.path.join(HERE, "skill-listing.py"))
sl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sl)
OK, FAIL, NC = "OK", "FAIL", "NOT CHECKED"
HOOKS = ("guard", "prompt_log", "original_requests", "skill_reminder", "entry_gate", "exit_gate", "merge_gate", "promise")
OPTIONAL_HOOKS = ("prompt_log", "original_requests", "promise")
REFUSAL = ("isn't loaded", "Nothing started", "built-in command of that name")
BUILTIN_NAMES = re.compile(rb"turns off both built-in commands, /([\w-]+) and /([\w-]+)")
# With skillOverrides, all that the copy of settings.json holds: the keys that shape the list, each with its type.
LIST_KEYS = {"disableBundledSkills": bool, "skillListingBudgetFraction": (int, float), "skillListingMaxDescChars": int}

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


class NotRead(OSError):
    """The doctor could not ask, or could not read the answer: NOT CHECKED with this reason, as any OSError."""


class Check(NamedTuple):
    id: str
    status: str
    summary: str
    fix: str = ""


q = shlex.quote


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


def closed_env(c, tmp, **extra):
    """The whole environment of a program the doctor starts: a closed list, so no credential and no address of
    the user gets in, and a throwaway HOME, so nothing is written in the profile."""
    os.makedirs(os.path.join(tmp, "home"), exist_ok=True)
    return {"PATH": c.path or "", "HOME": os.path.join(tmp, "home"), "LANG": "C.UTF-8", "TMPDIR": tmp, **extra}


def copy_texts(src, dst, pattern):
    """Copies the files the list needs, never a link: what the program writes stays in the copy."""
    for rel in glob.glob(pattern, root_dir=src, recursive=True):
        if os.path.isfile(os.path.join(src, rel)):
            os.makedirs(os.path.dirname(os.path.join(dst, rel)), exist_ok=True)
            shutil.copyfile(os.path.join(src, rel), os.path.join(dst, rel))


def same(a, b):
    """The same file or folder, by any path: a bind mount has another real path."""
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def our(c, name, folder):
    mark = os.path.join(folder, ".skills-repo-source")  # a copy install.sh --prefix generated names its source
    if c.prefix and os.path.isfile(mark):
        with open(mark, encoding="utf-8") as f:
            folder = f.read().strip()
    return same(folder, c.core[name])


def json_lines(text):
    for line in text.splitlines():
        try:
            yield json.loads(line)
        except ValueError:
            pass


def install_cmd(c, *more):
    return " ".join([f"CLAUDE_CONFIG_DIR={q(c.claude_dir)} HOME={q(c.home)} bash {q(c.repo + '/install/install.sh')} --tool claude-code", *more, "--confirm"])


def merged_settings(c):
    """(skillOverrides, env, unreadable files, the keys that shape the list), the project over the profile."""
    over, env, errors, keys = {}, {}, [], {}
    files = [os.path.join(c.claude_dir, "settings.json")]  # the program reads no settings.local.json here
    files += [os.path.join(c.project, ".claude", x) for x in ("settings.json", "settings.local.json") if c.project]
    for path in files:
        data, err = read_json(path)
        errors += [err] if err else []
        for part, into in (("skillOverrides", over), ("env", env)):
            into.update(data[part] if isinstance(data.get(part), dict) else {})
        keys.update({k: data[k] for k, kind in LIST_KEYS.items() if isinstance(data.get(k), kind)})
    keys["skillOverrides"] = {k: v for k, v in over.items() if v in sl.TIERS}
    return over, env, errors, keys


def program(c, name):
    found = shutil.which(name, path=c.path)
    if not found:
        raise NotRead(f"`{name}` is not installed or not on PATH")
    return os.path.abspath(found)


def start_claude(c, binary):
    """(init event, listing with the descriptions or None when the program ended before it)."""
    _, env, _, keys = merged_settings(c)
    # the one number of `env` that shapes the list; in the shell of an agent session it is the one of that session
    budget = str(env.get(sl.BUDGET) or ("" if c.environ.get("CLAUDECODE") else c.environ.get(sl.BUDGET, "")))
    init, listing, text = None, None, ""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, socket.socket() as closed:
        closed.bind(("127.0.0.1", 0))  # held and never listening: a call to the model is refused here
        cfg, cwd, log = (os.path.join(tmp, x) for x in ("cfg", "cwd", "log"))
        os.makedirs(cwd)
        os.makedirs(cfg)
        copy_texts(c.skills_claude, os.path.join(cfg, "skills"), "*/SKILL.md")
        copy_texts(os.path.join(c.claude_dir, "commands"), os.path.join(cfg, "commands"), "**/*.md")
        with open(os.path.join(cfg, "settings.json"), "w", encoding="utf-8") as f:
            json.dump(keys, f)
        env = closed_env(c, tmp, CLAUDE_CONFIG_DIR=cfg, ANTHROPIC_BASE_URL=f"http://127.0.0.1:{closed.getsockname()[1]}",
                         CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1", DISABLE_AUTOUPDATER="1",
                         **({sl.BUDGET: budget} if re.fullmatch("[0-9]+", budget) else {}))
        with open(log, "w", encoding="utf-8") as f:
            p = subprocess.Popen([binary, "-p", "x", "--output-format", "stream-json", "--verbose"], cwd=cwd, env=env,
                                 stdin=subprocess.DEVNULL, stdout=f, stderr=f, start_new_session=True)
        try:
            end, ended = time.monotonic() + 60, False
            while not (init and listing) and not ended and time.monotonic() < end:
                time.sleep(0.05)
                ended = p.poll() is not None  # read once more after the end
                with open(log, encoding="utf-8", errors="replace") as f:
                    text = f.read()
                init = next((o for o in json_lines(text) if isinstance(o, dict) and isinstance(o.get("skills"), list)), None)
                for path in glob.glob(os.path.join(cfg, "projects", "*", "*.jsonl")):
                    with open(path, encoding="utf-8", errors="replace") as f:
                        listing = sl.read_transcript(f)[0] or listing
        finally:  # the program and what it started
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGKILL)
            p.wait()
    if not init:
        raise NotRead(f"no init event (exit {p.returncode}): {text.strip()[:100]}")
    return init, listing


def builtin_file(c):
    """{name: (override key, environment switch)} of the dated file; {} when it cannot be read."""
    try:
        with open(c.builtins, encoding="utf-8") as f:
            rows = [x.split() for x in f if x.strip() and not x.startswith("#")]
    except OSError:
        return {}
    return {p[0]: (p[1] if len(p) > 1 else p[0], p[2] if len(p) > 2 else "") for p in rows}


def builtin_names(binary, rows):
    """From the program when it says them, else from the dated file, else None."""
    try:
        with open(binary, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
            found = BUILTIN_NAMES.search(m)
            return {x.decode() for x in found.groups()} if found else set(rows) or None
    except (OSError, ValueError):
        return set(rows) or None


def check_claude(c):
    binary = program(c, c.claude_bin)
    init, listing = start_claude(c, binary)
    over, env, errors, _ = merged_settings(c)
    keys, causes = builtin_file(c), []
    names = builtin_names(binary, keys)
    for name in c.core:
        path = os.path.join(c.skills_claude, name)
        key, switch = keys.get(name, (name, ""))
        state = sl.state(listing.entries.get(name)) if listing else sl.WHOLE
        unhide = f'delete "{name}" from skillOverrides in {c.claude_dir}/settings.json'
        cause, fix = None, install_cmd(c)
        if over.get(name) in sl.HIDDEN:
            cause, fix = f'skillOverrides sets it to "{over[name]}": the model cannot call it', unhide
        elif not os.path.lexists(path):
            cause = "not linked"
        elif not os.path.exists(path):
            cause, fix = "broken link", install_cmd(c, "--prune")
        elif not our(c, name, path):
            cause, fix = f"not ours: it resolves to {os.path.realpath(path)}, not to {c.core[name]}", f"remove {q(path)} and rerun {fix} (or --prefix sk-)"
        elif name not in init["skills"]:
            cause = "not in the list of the program"
        elif names and name in names and over.get(key) != "off" and "1" not in (switch and c.environ.get(switch), switch and env.get(switch)):
            cause, fix = f'the built-in /{name} of the program wins: the call answers "Nothing started"', f'{fix}   (writes "{key}": "off" in skillOverrides)'
        elif state != sl.WHOLE:
            cause = f"the agent cannot choose it: description {state} in the list"
            fix = unhide if over.get(name) == "name-only" else f"raise {sl.BUDGET}: `plan`, then `apply`, of python3 {q(c.repo + '/tools/skill-listing.py')} (--help)"
        if cause:
            causes.append(Check(f"skills.claude.{name}", FAIL, f"{name}: {cause}", fix))
    good = f"{len(c.core) - len(causes)}/{len(c.core)} core skills in the list of Claude Code {init.get('claude_code_version', '?')}, ours, none hidden"
    out = [Check("settings", FAIL, f"unreadable settings file: {e}") for e in errors]
    out.append(Check("skills.claude", FAIL if causes else OK, good + (", whole descriptions" if listing else "") + ("; the others are below" if causes else "")))
    if not listing:
        out.append(Check("skills.claude.text", NC, "the program ended before it wrote the descriptions"))
    out.append(Check("skills.claude.others", NC, "skills of plugins, of the account (they need the login) and of MCP servers: not in this list, and they share its space"))
    if names is None:
        out.append(Check("builtin", NC, f"names of built-in commands: neither the program nor {c.builtins} could be read"))
    return out + causes


def strings_of(o):
    """Every string inside a JSON value, as a list."""
    if isinstance(o, str):
        return [o]
    return [t for x in (o if isinstance(o, list) else o.values() if isinstance(o, dict) else []) for t in strings_of(x)]


def codex_list(c):
    """{name: (its folder in the profile, description)}: `codex debug prompt-input` on a copy."""
    binary = program(c, "codex")
    try:
        import tomllib  # Python 3.11
        with open(os.path.join(c.codex_home, "config.toml"), "rb") as f:
            conf = tomllib.load(f).get("skills", {})
    except FileNotFoundError:
        conf = {}
    except (ImportError, ValueError) as e:
        raise NotRead(f"config.toml: {e}") from None
    if conf.get("include_instructions") is False:
        return {}  # the program shows no skill at all
    off = [e.get("name") or os.path.basename(e.get("path", "").removesuffix("/SKILL.md")) for e in conf.get("config", []) if e.get("enabled") is False]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp = os.path.realpath(tmp)
        pairs = {os.path.join(tmp, "codex", "skills"): os.path.join(c.codex_home, "skills"),
                 os.path.join(tmp, "home", ".agents", "skills"): os.path.join(c.agents_dir, "skills")}
        for copy, src in pairs.items():
            os.makedirs(copy)
            copy_texts(src, copy, "*/SKILL.md")
        flags = ['openai_base_url="http://127.0.0.1:9/v1"', 'chatgpt_base_url="http://127.0.0.1:9/"',
                 "skills.config=[" + ",".join("{name=%s,enabled=false}" % json.dumps(n) for n in off) + "]"]
        code, out, err = run([binary, *(x for f in flags for x in ("-c", f)), "debug", "prompt-input", "x"], cwd=tmp,
                             timeout=40, env=closed_env(c, tmp, CODEX_HOME=os.path.join(tmp, "codex")))
    try:
        text = "\n".join(t for t in strings_of(json.loads(out)) if "### Available skills" in t)
    except ValueError:
        text = ""
    if not text:
        raise NotRead(f"no list of skills in the answer (exit {code}): {err.strip()[:80]}")
    roots = {m[0]: m[1] for m in re.findall(r"`(r\d+)` = `([^`]+)`", text)}
    found = {}
    for line in text.splitlines():
        m = re.match(r"- ([^:]+): (.*?)\(file: (r\d+)/(.+?)/SKILL\.md\)\s*$", line)
        if m and m[3] in roots:
            root = os.path.realpath(roots[m[3]])
            found.setdefault(m[1], (os.path.join(pairs.get(root, root), m[4]), m[2].strip()))
    return found


def check_codex(c):
    found = codex_list(c)
    shown = any(text for _, text in found.values())  # without a login it shows no description of any skill
    wrong = {"absent": [n for n in c.core if n not in found],
             "not ours": [n for n in c.core if n in found and not our(c, n, found[n][0])],
             "with no description": [n for n in c.core if n in found and shown and not found[n][1]]}
    good = len(c.core) - len(set().union(*wrong.values()))
    parts = "".join(f"; {len(names)} {what} ({', '.join(names)})" for what, names in wrong.items() if names)
    fix = f"bash {q(c.repo + '/install/install.sh')} --target {q(os.path.join(c.codex_home, 'skills'))} --roles codex --confirm"
    return [Check("skills.codex", FAIL if parts else OK, f"{good}/{len(c.core)} core skills in the list of Codex, ours{parts}", fix)] + \
        ([] if shown else [Check("skills.codex.text", NC, "Codex showed no description of any skill: `debug prompt-input` gives only names here")])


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
        if not paths:
            off = os.path.exists(os.path.join(c.claude_dir, "hooks", f"{h}.py")) and h not in OPTIONAL_HOOKS
            text = "the file is linked, but no hook command calls it: the rule is off" if off else "no hook command calls it (hooks are optional)"
            out.append(Check(f"hooks.{h}", FAIL if off else NC, f"{h}: {text}",
                             f"merge the {h} entry of {c.repo}/harness/settings.example.json into {c.claude_dir}/settings.json"))
            continue
        gone = [p for p in sorted(paths) if not os.path.exists(p)]
        foreign = [p for p in sorted(paths) if not same(p, mine)]
        text = f"{gone[0]}, which does not exist: the hook exits 2 on every call" if gone else \
            f"{foreign[0]}, which is not {mine}" if foreign else f"{sorted(paths)[0]}, which is ours"
        out.append(Check(f"hooks.{h}", FAIL if foreign else OK, f"{h}: the command calls {text}", install_cmd(c, "--hooks")))
    return out


def project_files(project, home):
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
            ref = re.sub(r"^~(?=/)", lambda _: home, ref)
            todo.append(ref if os.path.isabs(ref) else os.path.join(os.path.dirname(real), ref))
    return order, bool(todo)


def check_project(c):
    hidden = {n: t for n, t in merged_settings(c)[0].items() if t in sl.HIDDEN}
    files, more = project_files(c.project, c.home)
    shown = ", ".join(os.path.relpath(p, c.project) for p in files) or "none"
    cited = []
    for path in files:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
        for n, line in enumerate(lines, 1):
            for name, tier in hidden.items():
                e = re.escape(name)
                if re.search(rf"`/?{e}`|(?<![\w`-])/{e}(?![\w-])|SKILLS_DIR/{e}/", line):
                    rel = os.path.relpath(path, c.project)
                    cited.append(Check(f"project.{name}", FAIL, f'{rel}:{n} cites `{name}`, which skillOverrides sets to "{tier}" (files read: {shown})',
                                       f'remove `{name}` from {rel}, or delete "{name}" from skillOverrides in {c.claude_dir}/settings.json'))
    return cited or [Check("project", NC if more else OK, ("reading stopped at 60 files; " if more else "") +
                           f"{len(files)} file(s) read ({shown}): none cites a skill that a setting hides ({len(hidden)} hidden)")]


def check_tools(c):
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        env = closed_env(c, tmp)
        for name, bins, skills, gate, install in TOOLS:
            found = next((b for b in (shutil.which(x, path=c.path) for x in bins) if b), None)
            if not found:
                out.append(Check(f"tools.{name}", FAIL if c.strict_tools else NC, f"{name}: absent. Without it this gate does not exist: {gate} ({skills})", install))
                continue
            answers = (run([found, x], cwd=tmp, timeout=8, env=env) for x in ("--version", "version"))
            version = next((line for code, text, err in answers if code == 0 and (line := (text or err).strip().split("\n")[0][:60])), "version not read")
            out.append(Check(f"tools.{name}", OK, f"{name}: {version} ({skills})"))
    return out


def check_repo(c):
    def g(*a):
        return run(["git", "--no-optional-locks", "-C", c.repo, *a], timeout=20, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})

    code, head, _ = g("rev-parse", "HEAD")
    if code != 0:
        return [Check("repo", NC, f"{c.repo} is not a git checkout: freshness not read")]
    head, out = head.strip(), []
    branch = g("rev-parse", "--abbrev-ref", "HEAD")[1].strip()
    dirty = g("status", "--porcelain", "--untracked-files=no")[1].splitlines()
    code, text, err = g("ls-remote", "origin", "refs/heads/main")
    if code != 0 or not text.split():
        why = (err.strip().splitlines() or ["no answer"])[-1][:80]
        out.append(Check("repo.main", NC, f"origin/main could not be read ({why})"))
    else:
        remote = text.split()[0]
        if g("merge-base", "--is-ancestor", remote, head)[0] == 0:
            out.append(Check("repo.main", OK, f"{c.repo} at {head[:10]} contains the head of origin/main ({remote[:10]})"))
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
    cmd = [program(c, c.claude_bin), "-p", f'Call the Skill tool exactly once with skill "{skill}". Then reply with the single word ok and nothing else.',
           "--output-format", "stream-json", "--verbose", "--allowedTools", "Skill"] + (["--model", c.model] if c.model else [])
    with tempfile.TemporaryDirectory() as cwd:
        env = {**os.environ, "CLAUDE_CONFIG_DIR": c.claude_dir, "HOME": c.home}  # the profile asked, with its login
        code, out, err = run(cmd, cwd=cwd, timeout=c.timeout, env=env)
    if code != 0 and not out:
        return [Check(cid, FAIL, f"the call failed (exit {code}): {err.strip()[:120]}")]
    flat = "\n".join(strings_of(list(json_lines(out))))
    refused = next((r for r in REFUSAL if r in flat), None)
    missing = next((m for m in marks if m not in flat), None)
    if refused or missing:
        why = f'did not load our text: the answer says "{refused}"' if refused else f"came back, but the text is not the one of {c.repo} (not found: {missing[:60]!r})"
        return [Check(cid, FAIL, f"the call to {skill} {why}", install_cmd(c))]
    return [Check(cid, OK, f"the real call to {skill} loaded the text of {c.repo}")]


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
    c.agents_dir = os.path.abspath(a.agents_dir or os.path.join(c.home, ".agents"))
    c.codex_home = os.path.abspath((os.environ.get("CODEX_HOME") if not a.home else "") or os.path.join(c.home, ".codex"))
    c.project = os.path.abspath(a.project) if a.project else ""
    c.prefix, c.strict_tools, c.claude_bin, c.model, c.timeout = a.prefix, a.strict_tools, a.claude_bin, a.model, a.timeout
    c.repo = os.path.abspath(a.repo or os.path.dirname(HERE))
    found = glob.glob(os.path.join(glob.escape(c.repo), "core", "*", "*", "SKILL.md"))
    c.core = {a.prefix + os.path.basename(d): d for d in sorted(map(os.path.dirname, found), key=os.path.basename)}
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
    steps = [("skills.claude", check_claude), ("skills.codex", check_codex), ("hooks", check_hooks), ("tools", check_tools), ("repo", check_repo)]
    steps += [("project", check_project)] * bool(c.project) + [(f"call.{a.call}", lambda c: check_call(c, a.call))] * bool(a.call)
    for cid, step in steps:
        try:
            checks += step(c)
        except OSError as e:
            checks.append(Check(cid, NC, f"not read: {e}"))
        except Exception as e:  # a broken check is a visible FAIL, never a silent skip
            checks.append(Check(cid, FAIL, f"the check itself failed: {type(e).__name__}: {e}"))
    n = {s: sum(x.status == s for x in checks) for s in (OK, FAIL, NC)}
    code = 1 if n[FAIL] else 0
    if a.json:
        print(json.dumps({"exit": code, "repo": c.repo, "counts": n, "checks": [x._asdict() for x in checks]}, indent=2, ensure_ascii=False))
        return code
    for x in checks:
        print(f"{x.status:<11} {x.id:<26} {x.summary}")
        if x.fix and x.status != OK:
            print(f"{'':<11} fix: {x.fix}")
    print(f"doctor: {n[OK]} OK, {n[FAIL]} FAIL, {n[NC]} NOT CHECKED -> exit {code}")
    return code


if __name__ == "__main__":
    sys.exit(main())
