#!/usr/bin/env python3
"""Doctor: are the skills standing on this machine? One command, read only, one line per check.

Usage:
  doctor.py [--project DIR] [--repo DIR] [--home DIR] [--claude-dir DIR] [--agents-dir DIR]
            [--builtins FILE] [--prefix P] [--strict-tools] [--json]
            [--call SKILL [--claude-bin PATH] [--model ID] [--timeout S]]

Checks (each line: OK, WARN or FAIL; a FAIL line is followed by the fix):
  links      every core skill is linked in the skills folder of each profile (Claude Code, Codex): missing,
             broken link, or a folder with no SKILL.md. Codex: asked to `codex debug prompt-input` when the
             program is installed (no quota spent), else the folders ~/.codex/skills, $CODEX_HOME/skills and
             ~/.agents/skills (it passes when all are in one). A tool that is not installed here is skipped
  builtin    a core skill whose name is also a built-in command of the program (the built-in wins and the
             skill never loads) and whether the setting that turns the built-in off is on. The names come
             from install/builtin-commands.txt (dated); the installed program is probed for its version
             and for the collision message, and a version newer than the file says so
  listing    every core skill reaches the session list with its whole description (reads the newest
             session transcripts of the profile through tools/skill-listing.py; a model call is never made)
  project    with --project: a skill the instruction files of the project cite (CLAUDE.md, AGENTS.md,
             .agent/profile.md) and a setting turns off or hides
  tools      optional tools (Vale, lizard, gitleaks, semgrep, osv-scanner and the others the skills cite):
             present with the version, or absent with the gate that does not exist without it. Absent is
             WARN (exit stays 0); --strict-tools makes it FAIL
  hooks      each hook of harness/: the file linked and wired in settings.json (one without the other is FAIL,
             except prompt_log, which is optional: WARN; both absent is WARN, because hooks are optional)
  repo       the checkout the links point to is on main, clean, and at the head of origin/main
             (git ls-remote: nothing is fetched or written)
  --call     one real call (costs model use, never on by default): runs `claude -p` once, asks it to load
             the skill, and checks that the text that came back is the one of this repository and not the
             refusal of a built-in command

--json prints {"exit": N, "checks": [{"id", "status", "summary", "fix"}]} for a watcher.
Exit 0 when no line is FAIL, 1 when one is, 2 on a usage error. Writes nothing. Standard library only.
"""
import argparse
import glob
import importlib.util
import json
import mmap
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
OK, WARN, FAIL = "OK", "WARN", "FAIL"
HOOKS = ("guard", "prompt_log", "skill_reminder", "entry_gate", "exit_gate", "merge_gate")
REFUSAL = ("isn't loaded", "Nothing started", "built-in command of that name")
MESSAGE = b"has a built-in command of that name"

# name, binaries, skills that use it, the gate or measure that does not exist without it
TOOLS = (
    ("vale", ("vale",), "clear-writing, work-communication", "the prose measure (sentence length, passive voice, banned words): text is only read, never measured"),
    ("lizard", ("lizard",), "quality-gate", "the complexity ratchet (metrics.py --run-lizard): max_ccn cannot be measured"),
    ("gitleaks", ("gitleaks",), "secure-review, ship, deliver-task", "the secret scan of the diff in the pre-PR check"),
    ("semgrep", ("semgrep",), "secure-review", "the SAST pass of secure-review"),
    ("osv-scanner", ("osv-scanner",), "supply-chain, secure-review, vulnerability-management", "the known-vulnerability and license scan of dependencies"),
    ("grype", ("grype",), "vulnerability-management, containers", "the scan of images and SBOMs with EPSS and KEV"),
    ("trivy", ("trivy",), "containers, infrastructure-as-code", "the config and image scan of Dockerfiles, Kubernetes and Terraform"),
    ("checkov", ("checkov",), "infrastructure-as-code, containers, cloud-security", "the policy scan of IaC"),
    ("conftest", ("conftest",), "infrastructure-as-code", "the house rules over the plan JSON"),
    ("hadolint", ("hadolint",), "containers", "the Dockerfile rules"),
    ("cosign", ("cosign",), "containers", "the check of the signature of a shipped digest"),
    ("zizmor", ("zizmor",), "review, secure-review", "the security scan of GitHub Actions workflows"),
    ("actionlint", ("actionlint",), "review, secure-review", "the syntax check of GitHub Actions workflows"),
    ("markdownlint-cli2", ("markdownlint-cli2",), "clear-writing, work-communication", "the Markdown structure check"),
    ("lychee", ("lychee",), "clear-writing, work-communication", "the broken-link check"),
    ("ruff", ("ruff",), "implement", "the Python complexity and blind-except rules"),
    ("squawk", ("squawk",), "data-evolution", "the PostgreSQL migration lint"),
    ("dependency-cruiser", ("depcruise",), "software-architecture", "the import-cycle and layer rule for TypeScript"),
    ("import-linter", ("lint-imports",), "software-architecture", "the layer contracts for Python"),
    ("infracost", ("infracost",), "capacity-and-cost", "the monthly cost of a Terraform change"),
    ("k6", ("k6",), "observability", "the load test with thresholds"),
    ("hyperfine", ("hyperfine",), "observability", "the benchmark samples of a command"),
    ("uv", ("uv",), "audio-transcription", "running the transcription script with its pinned dependencies"),
    ("ffmpeg", ("ffmpeg",), "audio-transcription", "the conversion of audio for whisper.cpp"),
    ("gh", ("gh",), "ship, review, deliver-task", "reading and opening PRs"),
)


class Check:
    def __init__(self, id, status, summary, fix=""):
        self.id, self.status, self.summary, self.fix = id, status, summary, fix

    def as_dict(self):
        return {"id": self.id, "status": self.status, "summary": self.summary, "fix": self.fix}


def load_listing_module(repo):
    path = os.path.join(HERE, "skill-listing.py")
    spec = importlib.util.spec_from_file_location("skill_listing", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def core_names(repo, prefix=""):
    found = glob.glob(os.path.join(glob.escape(repo), "core", "*", "*", "SKILL.md"))
    return sorted(prefix + os.path.basename(os.path.dirname(p)) for p in found)


def read_json(path):
    """(data, error): a settings file that is missing is ({}, None); one that is broken carries the reason."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}, None
    except (OSError, ValueError) as e:
        return {}, f"{path}: {getattr(e, 'msg', e)}"
    return (data, None) if isinstance(data, dict) else ({}, f"{path}: not a JSON object")


def run(cmd, cwd=None, timeout=10, env=None):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 127, "", str(e)
    return r.returncode, r.stdout, r.stderr


# ---- links -------------------------------------------------------------------------------------------

def folder_state(c, folder):
    missing, broken, no_file = [], [], []
    for name in c.core:
        p = os.path.join(folder, name)
        if os.path.islink(p) and not os.path.exists(p):
            broken.append(name)
        elif not os.path.exists(p):
            missing.append(name)
        elif not os.path.isfile(os.path.join(p, "SKILL.md")):
            no_file.append(name)
    return missing, broken, no_file


def describe_bad(missing, broken, no_file):
    parts = []
    for label, names in (("missing", missing), ("broken link", broken), ("no SKILL.md", no_file)):
        if names:
            parts.append(f"{len(names)} {label} ({', '.join(names)})")
    return "; ".join(parts)


def check_links(c):
    out = []
    folder, tool, cid = c.skills_claude, "claude-code", "links.claude-code"
    if not os.path.isdir(folder) and not os.path.exists(c.claude_dir):
        out.append(Check(cid, OK, f"{tool} is not installed on this machine (no {folder}): skipped"))
    else:
        missing, broken, no_file = folder_state(c, folder)
        bad = missing + broken + no_file
        if not bad:
            out.append(Check(cid, OK, f"{len(c.core)}/{len(c.core)} core skills linked in {folder}"))
        else:
            pre = f" --prefix {c.prefix}" if c.prefix else ""
            out.append(Check(cid, FAIL, f"{len(c.core) - len(bad)}/{len(c.core)} linked in {folder}: " + describe_bad(missing, broken, no_file),
                             f"bash {c.repo}/install/install.sh --tool {tool}{pre} --confirm   (add --prune to drop stale links)"))
    return out + check_codex(c)


def codex_listed(c):
    """Names Codex lists for a session, asked to the program (`codex debug prompt-input`, which spends no
    quota): (names, error). None when the program is not installed."""
    binary = shutil.which("codex", path=c.path)
    if not binary:
        return None, ""
    with tempfile.TemporaryDirectory() as cwd:
        code, text, err = run([binary, "debug", "prompt-input", "x"], cwd=cwd, timeout=40)
    if code != 0 or "(file: " not in text:
        return None, (err or "no skill list in the answer").strip()[:100]
    return set(re.findall(r"- ([^\\\n:][^\\\n]*?): \(file: r\d+/", text)), ""


def check_codex(c):
    cid = "links.codex"
    names, why = codex_listed(c)
    if names is not None:
        absent = [n for n in c.core if n not in names]
        if not absent:
            return [Check(cid, OK, f"{len(c.core)}/{len(c.core)} core skills in the list that `codex debug prompt-input` shows")]
        return [Check(cid, FAIL, f"{len(c.core) - len(absent)}/{len(c.core)} in the list of `codex debug prompt-input`: {len(absent)} absent ({', '.join(absent)})",
                      f"bash {c.repo}/install/install.sh --target {c.skills_codex_home} --roles codex --confirm   (Codex reads {c.skills_codex_home})")]
    folders = [c.skills_codex_home, c.skills_codex_env, c.skills_codex] if c.skills_codex_env else [c.skills_codex_home, c.skills_codex]
    folders = list(dict.fromkeys(folders))
    best = None
    for folder in folders:
        if not os.path.isdir(folder):
            continue
        missing, broken, no_file = folder_state(c, folder)
        bad = missing + broken + no_file
        if not bad:
            return [Check(cid, OK, f"{len(c.core)}/{len(c.core)} core skills linked in {folder}" + (f" (`codex debug prompt-input` not read: {why})" if why else ""))]
        if best is None or len(bad) < len(best[1]):
            best = (folder, bad, (missing, broken, no_file))
    if best is None:
        return [Check(cid, OK, "codex is not installed on this machine (no " + ", ".join(folders) + "): skipped")]
    folder, bad, parts = best
    return [Check(cid, FAIL, f"{len(c.core) - len(bad)}/{len(c.core)} linked in {folder}, the best of {len(folders)} folders Codex may read: " + describe_bad(*parts),
                  f"bash {c.repo}/install/install.sh --target {c.skills_codex_home} --roles codex --confirm")]


# ---- built-in command collision ----------------------------------------------------------------------

def read_builtins(path):
    """(rows, checked text): rows are (name, override key, env switch) of install/builtin-commands.txt."""
    rows, stamp = [], ""
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line.startswith("# checked"):
                stamp = line[2:].strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            rows.append((parts[0], parts[1] if len(parts) > 1 else parts[0], parts[2] if len(parts) > 2 else ""))
    return rows, stamp


def program_probe(c):
    """(version or '', whether the installed program still has the collision message)."""
    binary = shutil.which("claude", path=c.path)
    if not binary:
        return "", None
    code, text, _ = run([binary, "--version"], timeout=10)
    version = text.split()[0] if code == 0 and text.split() else ""
    try:
        with open(os.path.realpath(binary), "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
            return version, m.find(MESSAGE) >= 0
    except (OSError, ValueError):
        return version, None


def settings_files(c):
    files = [os.path.join(c.claude_dir, "settings.json"), os.path.join(c.claude_dir, "settings.local.json")]
    if c.project:
        files += [os.path.join(c.project, ".claude", "settings.json"), os.path.join(c.project, ".claude", "settings.local.json")]
    return files


def merged_settings(c):
    over, env, errors = {}, {}, []
    for path in settings_files(c):
        data, err = read_json(path)
        if err:
            errors.append(err)
        over.update(data.get("skillOverrides") if isinstance(data.get("skillOverrides"), dict) else {})
        env.update(data.get("env") if isinstance(data.get("env"), dict) else {})
    return over, env, errors


def check_builtin(c):
    try:
        rows, stamp = read_builtins(c.builtins)
    except OSError as e:
        return [Check("builtin", FAIL, f"cannot read the list of built-in commands ({e.strerror}): {c.builtins}")]
    over, env, errors = merged_settings(c)
    out = [Check("settings", WARN, f"unreadable settings file, its rules are not counted: {e}") for e in errors]
    version, has_message = program_probe(c)
    clash = [r for r in rows if r[0] in c.core]
    if not clash:
        out.append(Check("builtin", OK, "no core skill has the name of a built-in command (" + (stamp or "list undated") + ")"))
    for name, key, switch in clash:
        state = over.get(key)
        switched = switch and (c.environ.get(switch) == "1" or env.get(switch) == "1")
        if state == "off" or switched:
            how = f'skillOverrides "{key}": "off"' if state == "off" else f"{switch}=1"
            out.append(Check(f"builtin.{name}", OK, f"/{name} collides with a built-in command, and it is turned off ({how})"))
        elif state is not None:
            out.append(Check(f"builtin.{name}", FAIL, f'/{name} collides with a built-in command; skillOverrides "{key}" is "{state}", not "off"',
                             f'set "{key}": "off" in skillOverrides of {os.path.join(c.claude_dir, "settings.json")}'))
        else:
            out.append(Check(f"builtin.{name}", FAIL, f"/{name} collides with a built-in command: the call answers \"Nothing started\" and the skill never loads",
                             f'bash {c.repo}/install/install.sh --tool claude-code --confirm   (writes "{key}": "off" in skillOverrides; the line is: "skillOverrides": {{"{key}": "off"}})'))
    m = re.search(r"claude (\d[\w.]*\d)", stamp)
    if version and m and version != m.group(1):
        out.append(Check("builtin.list", WARN, f"the list of built-in names was checked against claude {m.group(1)}; installed is {version}",
                         f"check the new version for a built-in with the name of a skill, then update {c.builtins}"))
    if has_message is False:
        out.append(Check("builtin.probe", WARN, "the installed program has no collision message any more: the list of built-in names may be stale",
                         f"re-check {c.builtins}"))
    return out


# ---- listing -----------------------------------------------------------------------------------------

def check_listing(c):
    sl = load_listing_module(c.repo)
    files = sorted(glob.glob(os.path.join(c.claude_dir, "projects", "*", "*.jsonl")), key=os.path.getmtime, reverse=True)[:6]
    for path in files:
        try:
            listing, subagent = sl.load(path)
        except ValueError:
            continue
        if listing is None or subagent:
            continue
        row = sl.measure(os.path.basename(path), listing, subagent, c.core)
        age = int((time.time() - os.path.getmtime(path)) / 60)
        where = f"session of {age} min ago" if age < 120 else f"session of {age // 60} h ago"
        if sl.passed(row):
            return [Check("listing", OK, f"{row['core_with_description']}/{row['core']} core skills with whole description in the session list ({where})")]
        bad = row["core_cut"] + row["core_name_only"] + row["core_absent"]
        return [Check("listing", FAIL,
                      f"{row['core_with_description']}/{row['core']} with whole description ({where}): cut {len(row['core_cut'])}, name only {len(row['core_name_only'])}, absent {len(row['core_absent'])} ({', '.join(bad)})",
                      f"python3 {c.repo}/tools/skill-listing.py plan --help   (a budget and tiers that keep the core whole), then apply --confirm")]
    return [Check("listing", WARN, f"no session transcript with a skill list under {c.claude_dir}/projects: not measured",
                  f"python3 {c.repo}/tools/skill-listing.py check --run   (one short model call)")]


# ---- project instructions ----------------------------------------------------------------------------

def check_project(c):
    if not c.project:
        return [Check("project", OK, "no --project given: instruction files not read")]
    over, _, _ = merged_settings(c)
    hidden = {n: t for n, t in over.items() if t in ("off", "user-invocable-only")}
    cited, scanned = [], 0
    for rel in ("CLAUDE.md", "AGENTS.md", os.path.join(".agent", "profile.md"), os.path.join(".claude", "CLAUDE.md")):
        path = os.path.join(c.project, rel)
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                lines = f.read().splitlines()
        except OSError:
            continue
        scanned += 1
        for n, line in enumerate(lines, 1):
            for name, tier in hidden.items():
                e = re.escape(name)
                if re.search(rf"`{e}`|(?<![\w`-])/{e}(?![\w-])|SKILLS_DIR/{e}/", line):
                    cited.append((rel, n, name, tier))
    if not cited:
        return [Check("project", OK, f"{scanned} instruction file(s) read: no cited skill is turned off or hidden ({len(hidden)} off/hidden in settings)")]
    return [Check(f"project.{name}", FAIL, f'{rel}:{n} cites `{name}`, which skillOverrides sets to "{tier}"',
                  f'remove `{name}` from {rel}, or delete "{name}" from skillOverrides in {os.path.join(c.claude_dir, "settings.json")}')
            for rel, n, name, tier in cited]


# ---- optional tools ----------------------------------------------------------------------------------

def tool_version(binary):
    for args in (["--version"], ["version"], ["-version"]):
        code, text, err = run([binary, *args], timeout=8)
        line = next((x.strip() for x in (text or err).splitlines() if x.strip()), "")
        if code == 0 and line:
            return line[:60]
    return "version not read"


def check_tools(c):
    out = []
    for name, bins, skills, gate in TOOLS:
        found = next((b for b in (shutil.which(x, path=c.path) for x in bins) if b), None)
        if found:
            out.append(Check(f"tools.{name}", OK, f"{name}: {tool_version(found)} ({skills})"))
        else:
            out.append(Check(f"tools.{name}", FAIL if c.strict_tools else WARN,
                             f"{name}: absent. Without it, this gate does not exist: {gate} ({skills})",
                             f"see core/*/{skills.split(',')[0].strip()}/references/tools.md for the install line"))
    return out


# ---- hooks -------------------------------------------------------------------------------------------

def check_hooks(c):
    data, err = read_json(os.path.join(c.claude_dir, "settings.json"))
    if err:
        return [Check("hooks", WARN, f"settings.json unreadable, hooks not checked: {err}")]
    wired_text = json.dumps(data.get("hooks", {}))
    out = []
    for h in HOOKS:
        linked = os.path.exists(os.path.join(c.claude_dir, "hooks", f"{h}.py"))
        wired = f"{h}.py" in wired_text
        cid = f"hooks.{h}"
        if linked and wired:
            out.append(Check(cid, OK, f"{h}: linked and wired in settings.json"))
        elif not linked and not wired:
            out.append(Check(cid, WARN, f"{h}: not installed (hooks are optional)",
                             f"bash {c.repo}/install/install.sh --hooks --confirm, then merge harness/settings.example.json"))
        elif wired:
            out.append(Check(cid, FAIL, f"{h}: wired in settings.json, but {c.claude_dir}/hooks/{h}.py is missing: the hook fails on every call",
                             f"bash {c.repo}/install/install.sh --hooks --confirm"))
        elif h == "prompt_log":
            out.append(Check(cid, WARN, f"{h}: file linked, but settings.json does not call it (optional hook: only the prompt log is off)",
                             f"merge the {h} entry of {c.repo}/harness/settings.example.json into settings.json"))
        else:
            out.append(Check(cid, FAIL, f"{h}: file linked, but settings.json does not call it: the rule is off",
                             f"merge the {h} entry of {c.repo}/harness/settings.example.json into settings.json"))
    return out


# ---- repository copy ---------------------------------------------------------------------------------

def check_repo(c):
    g = lambda *a, t=10: run(["git", "-C", c.repo, *a], timeout=t)  # noqa: E731
    code, head, _ = g("rev-parse", "HEAD")
    if code != 0:
        return [Check("repo", WARN, f"{c.repo} is not a git checkout: freshness not checked")]
    head = head.strip()
    branch = g("rev-parse", "--abbrev-ref", "HEAD")[1].strip()
    dirty = [x for x in g("status", "--porcelain")[1].splitlines() if x.strip()]
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    code, text, err = run(["git", "-C", c.repo, "ls-remote", "origin", "refs/heads/main"], timeout=20, env=env)
    out = []
    if code != 0 or not text.split():
        out.append(Check("repo.main", WARN, f"cannot read origin/main ({(err or 'no answer').strip().splitlines()[-1][:80] if (err or '').strip() else 'no answer'}): freshness not checked"))
    else:
        remote = text.split()[0]
        if remote == head:
            out.append(Check("repo.main", OK, f"{c.repo} is at the head of origin/main ({head[:10]})"))
        elif g("cat-file", "-e", remote)[0] == 0 and g("merge-base", "--is-ancestor", remote, head)[0] == 0:
            out.append(Check("repo.main", OK, f"{c.repo} contains origin/main ({remote[:10]}) and is ahead of it"))
        else:
            out.append(Check("repo.main", FAIL, f"{c.repo} is behind origin/main: local {head[:10]}, main {remote[:10]}",
                             f"git -C {c.repo} pull --ff-only   (from the branch main)"))
    if branch != "main":
        out.append(Check("repo.branch", WARN, f"{c.repo} is on branch {branch}, not main: the skills in use are that branch",
                         f"git -C {c.repo} switch main"))
    if dirty:
        out.append(Check("repo.clean", WARN, f"{c.repo} has {len(dirty)} uncommitted change(s): the skills in use are not what main holds"))
    return out


# ---- real call ---------------------------------------------------------------------------------------

def marker_lines(repo, skill):
    for path in glob.glob(os.path.join(glob.escape(repo), "core", "*", glob.escape(skill), "SKILL.md")):
        with open(path, encoding="utf-8") as f:
            text = f.read()
        body = text.split("\n---", 1)[-1].lstrip("-\n") if text.startswith("---") else text
        lines = [x.strip() for x in body.splitlines() if x.strip()]
        picks = [x for x in lines if not x.startswith("Commands here run as") and len(x) > 25 and not x.startswith("#")]
        return [f"# {skill}"] + picks[:1]
    return []


def check_call(c, skill):
    cid = f"call.{skill}"
    marks = marker_lines(c.repo, skill)
    if not marks:
        return [Check(cid, FAIL, f"{skill} is not a core skill of {c.repo}", "give the name of a skill under core/")]
    binary = shutil.which(c.claude_bin, path=c.path) if os.sep not in c.claude_bin else c.claude_bin
    if not binary:
        return [Check(cid, FAIL, "the program `claude` is not on PATH: no real call possible", "install it, or give --claude-bin")]
    prompt = f"Call the Skill tool exactly once with skill \"{skill}\". Then reply with the single word ok and nothing else."
    cmd = [binary, "-p", prompt, "--output-format", "stream-json", "--verbose", "--allowedTools", "Skill"]
    if c.model:
        cmd += ["--model", c.model]
    with tempfile.TemporaryDirectory() as cwd:
        code, text, err = run(cmd, cwd=cwd, timeout=c.timeout)
    if code != 0 and not text:
        return [Check(cid, FAIL, f"the call failed (exit {code}): {(err or '').strip()[:120]}", f"run `{os.path.basename(binary)} -p ok` to see why")]
    flat = text.replace("\\n", "\n")
    refused = next((r for r in REFUSAL if r in flat), None)
    if refused:
        return [Check(cid, FAIL, f"the call to {skill} did not load our text: the answer says \"{refused}\"",
                      f"bash {c.repo}/install/install.sh --tool claude-code --confirm   (turns off the built-in command of that name)")]
    missing = [m for m in marks if m not in flat]
    if missing:
        return [Check(cid, FAIL, f"the call to {skill} came back, but the text is not the one of {c.repo} (not found: {missing[0][:60]!r})",
                      f"bash {c.repo}/install/install.sh --tool claude-code --confirm; then check which folder the profile links to")]
    return [Check(cid, OK, f"the real call to {skill} loaded the text of {c.repo}")]


# ---- main --------------------------------------------------------------------------------------------

class Context:
    pass


def build_context(a):
    c = Context()
    c.environ = os.environ
    c.path = os.environ.get("PATH")
    c.home = os.path.abspath(a.home or os.path.expanduser("~"))
    c.claude_dir = os.path.abspath(a.claude_dir or os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(c.home, ".claude"))
    if a.home and not a.claude_dir:
        c.claude_dir = os.path.join(c.home, ".claude")
    agents = os.path.abspath(a.agents_dir or os.path.join(c.home, ".agents"))
    c.skills_claude = os.path.join(c.claude_dir, "skills")
    c.skills_codex = os.path.join(agents, "skills")  # the folder install.sh --tool codex links into
    c.skills_codex_home = os.path.join(c.home, ".codex", "skills")  # the root `codex debug prompt-input` reports on our machines
    ce = os.environ.get("CODEX_HOME") if not a.home else ""
    c.skills_codex_env = os.path.join(os.path.abspath(ce), "skills") if ce else ""
    c.prefix = a.prefix
    c.project = os.path.abspath(a.project) if a.project else ""
    c.strict_tools, c.claude_bin, c.model, c.timeout = a.strict_tools, a.claude_bin, a.model, a.timeout
    c.repo = os.path.abspath(a.repo) if a.repo else repo_from_links(c) or os.path.dirname(HERE)
    c.core = core_names(c.repo, a.prefix)
    own = os.path.join(c.repo, "install", "builtin-commands.txt")  # a checkout older than this file: use ours
    c.builtins = os.path.abspath(a.builtins or (own if os.path.exists(own) else os.path.join(os.path.dirname(HERE), "install", "builtin-commands.txt")))
    return c


def repo_from_links(c):
    """The checkout the installed links point to: it is the copy in use, which may not be the one running this."""
    for folder in (c.skills_claude, c.skills_codex):
        for p in sorted(glob.glob(os.path.join(glob.escape(folder), "*"))):
            if os.path.islink(p) and os.path.isfile(os.path.join(p, "SKILL.md")):
                real = os.path.realpath(p)
                root = os.path.dirname(os.path.dirname(os.path.dirname(real)))
                if os.path.isdir(os.path.join(root, "core")):
                    return root
    return ""


def parser():
    p = argparse.ArgumentParser(description="Are the skills standing on this machine? Read only.", add_help=True)
    p.add_argument("--project", help="a project folder: its instruction files are read for skills that are turned off")
    p.add_argument("--repo", help="the skills repository (default: the checkout the links point to, else this one)")
    p.add_argument("--home", help="read this folder as HOME (tests, or another account)")
    p.add_argument("--claude-dir", help="the Claude Code config folder (default: $CLAUDE_CONFIG_DIR or ~/.claude)")
    p.add_argument("--agents-dir", help="the folder that holds skills/ for Codex (default: ~/.agents)")
    p.add_argument("--builtins", help="list of built-in command names (default: install/builtin-commands.txt)")
    p.add_argument("--prefix", default="", help="the core was installed as P<name> (install.sh --prefix)")
    p.add_argument("--strict-tools", action="store_true", help="an absent optional tool is FAIL, not WARN")
    p.add_argument("--call", metavar="SKILL", help="one real call that loads SKILL (costs model use)")
    p.add_argument("--claude-bin", default="claude", help="the program for --call")
    p.add_argument("--model", help="model for --call")
    p.add_argument("--timeout", type=int, default=180, help="seconds for --call")
    p.add_argument("--json", action="store_true", help="print JSON for a watcher")
    return p


def main(argv=None):
    a = parser().parse_args(argv)
    c = build_context(a)
    if not c.core:
        print(f"no core skill under {c.repo} (core/<family>/<skill>/SKILL.md)", file=sys.stderr)
        return 2
    checks = []
    steps = [check_links, check_builtin, check_listing, check_project, check_tools, check_hooks, check_repo]
    for step in steps:
        try:
            checks += step(c)
        except Exception as e:  # a broken check is a visible FAIL, never a silent skip
            checks.append(Check(step.__name__.replace("check_", ""), FAIL, f"the check itself failed: {type(e).__name__}: {e}"))
    if a.call:
        checks += check_call(c, a.call)
    code = 1 if any(x.status == FAIL for x in checks) else 0
    if a.json:
        print(json.dumps({"exit": code, "repo": c.repo, "checks": [x.as_dict() for x in checks]}, indent=2, ensure_ascii=False))
        return code
    for x in checks:
        print(f"{x.status:<4} {x.id:<22} {x.summary}")
        if x.status == FAIL and x.fix:
            print(f"     fix: {x.fix}")
        elif x.status == WARN and x.fix:
            print(f"     to fix: {x.fix}")
    n = {s: sum(x.status == s for x in checks) for s in (OK, WARN, FAIL)}
    print(f"doctor: {n[OK]} ok, {n[WARN]} warn, {n[FAIL]} fail -> exit {code}")
    return code


if __name__ == "__main__":
    sys.exit(main())
