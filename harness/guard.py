#!/usr/bin/env python3
"""Optional Claude Code PreToolUse hook: block an obvious destructive command or a secret read.

Blocks (exit 2, the reason on stderr, which Claude Code shows to the agent):
  - rm with recursive and force flags on /, /*, ~, ~/, $HOME or with --no-preserve-root
  - git push with --force, -f or a +refspec to main or master (also when the current branch is one)
  - a read of a real .env file (not .example, .sample, .template, .dist), an SSH private key,
    ~/.aws/credentials or ~/.netrc, by a shell command or by the Read tool
  - printenv or env with no argument (dumps every variable), and printenv, echo or printf of a
    variable whose name has TOKEN, SECRET, PASSWORD, PASSWD, API_KEY, PRIVATE_KEY or CREDENTIAL
  - a test or gate command (also behind npx, uv run, poetry run, pnpm exec ...) chained with git push
    or gh pr merge by &&, ;, or a new line (run the gate in its own step, read its exit code, then push
    or merge in a separate action). Separators inside quotes (a commit message with ;) do not count, and
    only the git subcommand push is a push (git stash push is not)
  - a write to .git/hooks, .git/config or config.worktree, by Write, Edit, NotebookEdit or a shell
    command (redirect, tee, cp or install to it as the destination, mv, sed -i, chmod ...); a read such as
    cp .git/config /tmp/x passes, and so does .gitmodules (a tracked file that git does not run)
  - git config (or git -c) that sets core.hooksPath, core.fsmonitor or a *.sshCommand key: they run code
  - an event it cannot read (not JSON, truncated, no tool_name or a blank or padded one, tool_input
    not an object): it fails closed, so a malformed event never passes unchecked
Everything else passes (exit 0), including a well-formed event of a tool it has no rule for (the
hook matcher of settings.example.json sends it Bash, Read, Edit, Write and NotebookEdit). This is a seat belt for slips, not a sandbox: a determined command
can avoid it. Install: harness/README.md.

Usage: guard.py   (reads the hook JSON on stdin)
"""
import json
import os
import re
import shlex
import subprocess
import sys

TEMPLATE_ENV = re.compile(r"\.env\.(example|sample|template|dist)$")
REAL_ENV = re.compile(r"(^|/)\.env(\.[\w.-]+)?$")
SECRET_FILE = re.compile(r"(^|/)(id_(rsa|dsa|ecdsa|ed25519)|\.aws/credentials|\.netrc)$")
SECRET_VAR = re.compile(r"TOKEN|SECRET|PASSWORD|PASSWD|API_?KEY|PRIVATE_?KEY|CREDENTIAL", re.I)
READERS = {"cat", "less", "more", "head", "tail", "bat", "batcat", "grep", "rg", "sed", "awk", "strings",
           "xxd", "od", "hexdump", "base64", "cp", "scp", "curl", "nl", "tac", "sort", "uniq", "diff"}
DANGER_RM = {"/", "/*", "~", "~/", "~/*", "$HOME", "$HOME/", "${HOME}", "/home", "/root"}


GIT_GUARDED = re.compile(r"(^|/)\.git/(.*/)?(hooks/.*|config|config\.worktree)$")
RISKY_CONFIG = re.compile(r"^(core\.(hookspath|fsmonitor|sshcommand)|[^=\s]*\.sshcommand)$", re.I)
DEST_ONLY = {"cp", "install", "rsync", "scp", "ln"}  # a read of the source is not a write
WRITERS = {"tee", "cp", "mv", "install", "ln", "touch", "chmod", "chown", "dd", "truncate", "rsync",
           "rm", "unlink", "patch", "ex", "vi", "vim", "nano"}
REDIRECT_GIT = re.compile(
    r">>?\s*['\"]?[^\s;&|'\"]*(\.git/(.*/)?(hooks/[^\s;&|'\"]+|config|config\.worktree))(?=$|[\s;&|'\"])")
GATE_HEAD = re.compile(
    r"^(pytest|py\.test|tox|nox|jest|vitest|mocha|phpunit|rspec|tsc|eslint|ruff|mypy|"
    r"verify\.sh|(\./)?gate(\.sh)?)$")
GATE_TOOLS = {"npm", "pnpm", "yarn", "bun", "make", "cargo", "go", "dotnet", "mvn", "gradle", "gradlew",
              "./gradlew", "mix", "bundle", "rake"}
GATE_SUBS = {"test", "tests", "check", "verify", "lint", "build", "ci", "gate", "vet", "clippy"}


def secret_path(arg):
    arg = arg.split("=", 1)[-1] if arg.startswith("-") else arg
    if REAL_ENV.search(arg) and not TEMPLATE_ENV.search(arg):
        return True
    return bool(SECRET_FILE.search(arg))


def split_statements(command):
    """Split a command line into statements (separated by && ; or a new line, outside quotes); each
    statement is a list of pipe segments, each segment a list of words. Sub-shells and backticks open
    a new segment. A quote that never closes falls back to a plain word split."""
    statements, pipes, buf = [], [], []
    quote = ""
    i, n = 0, len(command)

    def flush_segment():
        text = "".join(buf)
        buf.clear()
        try:
            words = shlex.split(text, comments=True)
        except ValueError:
            words = text.split()
        while words and re.fullmatch(r"\w+=.*", words[0]):  # FOO=bar cmd
            words = words[1:]
        while words and words[0] in ("sudo", "command", "exec", "nohup", "time", "xargs"):
            words = words[1:]
        if words:
            pipes.append(words)

    def flush_statement():
        nonlocal pipes
        if pipes:
            statements.append(pipes)
        pipes = []

    while i < n:
        c = command[i]
        if quote:
            buf.append(c)
            if c == "\\" and quote == '"' and i + 1 < n:
                buf.append(command[i + 1])
                i += 1
            elif c == quote:
                quote = ""
        elif c == "\\" and i + 1 < n:
            buf.append(c + command[i + 1])
            i += 1
        elif c in "'\"":
            quote = c
            buf.append(c)
        elif command.startswith("&&", i) or c in ";\n":
            flush_segment()
            flush_statement()
            i += 0 if c in ";\n" else 1
        elif command.startswith("||", i):
            flush_segment()
            flush_statement()
            i += 1
        elif c in "|&" or c in "`)" or command.startswith("$(", i):
            flush_segment()
            if command.startswith("$(", i):
                i += 1
        else:
            buf.append(c)
        i += 1
    flush_segment()
    flush_statement()
    return statements


def segments(command):
    for statement in split_statements(command):
        yield from statement


RUNNERS = {"npx", "bunx", "pnpx"}
RUN_SUB = {"uv": {"run"}, "poetry": {"run"}, "pipenv": {"run"}, "pdm": {"run"}, "hatch": {"run"},
           "pnpm": {"exec", "dlx"}, "npm": {"exec"}, "yarn": {"exec", "dlx"}, "bun": {"x"}}


def unwrap(words):
    """Drop a runner prefix (npx, uv run, poetry run, pnpm exec ...) and its flags."""
    name = os.path.basename(words[0])
    rest = words[1:]
    if name in RUNNERS or (name in RUN_SUB and rest and rest[0] in RUN_SUB[name]):
        if name not in RUNNERS:
            rest = rest[1:]
        while rest and rest[0].startswith("-"):
            rest = rest[1:]
        return rest or None
    return None


def is_gate(words):
    """True when the words run a test, lint or gate command (the head, after env and wrappers)."""
    inner = unwrap(words)
    if inner and is_gate(inner):
        return True
    name = os.path.basename(words[0])
    if GATE_HEAD.match(name) or (name in ("bash", "sh", "zsh", "python3", "python") and any(
            os.path.basename(a) in ("verify.sh", "gate.sh") or a in ("pytest", "unittest") for a in words[1:4])):
        return True
    if name in GATE_TOOLS:
        rest = [a for a in words[1:] if not a.startswith("-")]
        if name in ("npm", "pnpm", "yarn", "bun") and rest and rest[0] == "run":
            rest = rest[1:]
        return bool(rest) and (rest[0] in GATE_SUBS or rest[0].startswith(("test", "lint", "check", "verify")))
    return False


def git_sub(words):
    """(subcommand, args after it) of a git command, skipping the global options; ('', []) otherwise."""
    if os.path.basename(words[0]) != "git":
        return "", []
    i = 1
    while i < len(words) and words[i].startswith("-"):
        i += 2 if words[i] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") else 1
    return (words[i], words[i + 1:]) if i < len(words) else ("", [])


def is_publish(words):
    name = os.path.basename(words[0])
    if name == "git":
        return git_sub(words)[0] == "push"
    return name == "gh" and "pr" in words[1:] and "merge" in words[1:]


def chained_gate(command):
    """A gate joined to a push or merge by &&, ; or a new line (the push must be its own action)."""
    statements = split_statements(command)
    for left, right in zip(statements, statements[1:]):
        if is_publish(right[0]) and any(is_gate(w) for w in left):
            return "a gate chained with git push or gh pr merge: run the gate alone, read its exit code, then push or merge as a separate action"
    return ""


def git_guarded(arg):
    arg = arg.split("=", 1)[-1] if arg.startswith("-") else arg
    return bool(GIT_GUARDED.search(arg.strip("'\"")))


def git_write(command, words):
    """A shell command that writes to a guarded git path."""
    name = os.path.basename(words[0])
    args = words[1:]
    if name in DEST_ONLY:
        operands = [a for a in args if not a.startswith("-")]
        target = [a.split("=", 1)[1] for a in args if a.startswith("--target-directory=")]
        if "-t" in args and args.index("-t") + 1 < len(args):
            target.append(args[args.index("-t") + 1])
        dest = target or operands[-1:]
        return any(git_guarded(a) for a in dest)
    if not any(git_guarded(a) for a in args):
        return False
    if name in WRITERS:
        return True
    if name in ("sed", "perl") and any(a.startswith("-") and not a.startswith("--") and "i" in a or a == "--in-place" for a in args):
        return True
    return False


def current_branch(cwd):
    try:
        r = subprocess.run(["git", "-C", cwd or ".", "symbolic-ref", "--short", "-q", "HEAD"],
                           capture_output=True, text=True, timeout=3)
        return r.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def check_words(w, cwd):
    name = os.path.basename(w[0])
    args = w[1:]
    if name == "rm":
        flags = "".join(a.lstrip("-") for a in args if a.startswith("-") and not a.startswith("--"))
        recursive = "r" in flags.lower() or "--recursive" in args
        force = "f" in flags or "--force" in args
        if "--no-preserve-root" in args or (recursive and force and any(a.rstrip() in DANGER_RM for a in args)):
            return "rm -rf on the root or the home folder"
    sub, sub_args = git_sub(w)
    if name == "git":
        for i, a in enumerate(w[1:-1]):
            if a == "-c" and RISKY_CONFIG.match(w[i + 2].split("=", 1)[0]):
                return "git -c sets a config key that runs code (hooksPath, fsmonitor, sshCommand)"
        if sub == "config" and not any(a.startswith(("--get", "--list", "-l", "--unset", "--show", "--name-only")) for a in sub_args):
            positional = [a for a in sub_args if not a.startswith("-")]
            if len(positional) >= 2 and RISKY_CONFIG.match(positional[0]):
                return "git config sets a key that runs code (hooksPath, fsmonitor, sshCommand)"
    if sub == "push":
        rest = sub_args
        force = any(a in ("-f", "--force") or a.startswith("--force-with-lease") or
                    (a.startswith("-") and not a.startswith("--") and "f" in a) for a in rest)
        refs = [a for a in rest if not a.startswith("-")]
        plus = [r for r in refs if r.startswith("+")]
        targets = [r.lstrip("+").split(":")[-1] for r in refs[1:]] if len(refs) > 1 else []
        protected = {"main", "master", "refs/heads/main", "refs/heads/master"}
        if plus and any(r.lstrip("+").split(":")[-1] in protected for r in plus):
            return "force push to main or master"
        if force and (any(t in protected for t in targets) or (not targets and current_branch(cwd) in ("main", "master"))):
            return "force push to main or master"
    if git_write("", w):
        return "write to .git/hooks, .git/config, config.worktree or .gitmodules"
    if name in READERS and any(secret_path(a) for a in args):
        return "read of a secret file (.env, private key, credentials)"
    if name in ("printenv", "env") and not [a for a in args if not a.startswith("-")]:
        return f"{name} with no argument prints every variable, tokens included"
    if name in ("printenv", "echo", "printf") and any(
            SECRET_VAR.search(a if name == "printenv" else " ".join(re.findall(r"\$\{?(\w+)", a))) for a in args):
        return "print of a secret variable"
    return ""


REQUIRED = {"Bash": "command", "Read": "file_path", "Edit": "file_path", "Write": "file_path",
            "NotebookEdit": "notebook_path"}


def verdict(event):
    tool = event.get("tool_name", "")
    data = event.get("tool_input") or {}
    field = REQUIRED.get(tool)
    if field and (not isinstance(data.get(field), str) or not data[field].strip()):
        return f"the {tool} event has no {field} text to judge"
    if tool == "Grep" and "path" in data and not isinstance(data["path"], str):
        return "the Grep event has a path that is not text"
    if tool == "Bash":
        if REDIRECT_GIT.search(data["command"]):
            return "write to .git/hooks, .git/config, config.worktree or .gitmodules"
        why = chained_gate(data["command"])
        if why:
            return why
        for words in segments(data["command"]):
            why = check_words(words, event.get("cwd", ""))
            if why:
                return why
    elif tool in ("Read", "Edit", "Write", "Grep", "NotebookEdit"):
        path = str(data.get("file_path") or data.get("path") or data.get("notebook_path") or "")
        if tool == "Read" and path and secret_path(path):
            return "read of a secret file (.env, private key, credentials)"
        if tool in ("Edit", "Write", "NotebookEdit") and path and git_guarded(path):
            return "write to .git/hooks, .git/config, config.worktree or .gitmodules"
    return ""


def main():
    if sys.argv[1:] in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    if sys.argv[1:]:
        print("usage: guard.py   (reads the hook JSON on stdin)", file=sys.stderr)
        return 2
    try:
        event = json.load(sys.stdin)
    except ValueError:
        event = None
    if not isinstance(event, dict):
        why = "the hook event is not a JSON object"
    elif not isinstance(event.get("tool_name"), str) or not re.fullmatch(r"[A-Za-z_][\w.-]*", event["tool_name"]):
        why = "the hook event has no tool_name (blank, padded or not a tool name)"
    elif not isinstance(event.get("tool_input"), dict):
        why = "the tool_input of the hook event is not an object"
    elif not isinstance(event.get("cwd", ""), str):
        why = "the cwd of the hook event is not text"
    else:
        why = verdict(event)
    if why:
        print(f"blocked by harness/guard.py: {why}. Ask the owner to run it by hand if it is intended.",
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
