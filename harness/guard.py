#!/usr/bin/env python3
"""Optional Claude Code PreToolUse hook: block an obvious destructive command or a secret read.

Blocks (exit 2, the reason on stderr, which Claude Code shows to the agent):
  - rm with recursive and force flags on /, /*, ~, ~/, $HOME or with --no-preserve-root
  - git push with --force, -f or a +refspec to main or master (also when the current branch is one)
  - a read of a real .env file (not .example, .sample, .template, .dist), an SSH private key,
    ~/.aws/credentials or ~/.netrc, by a shell command or by the Read tool
  - printenv or env with no argument (dumps every variable), and printenv, echo or printf of a
    variable whose name has TOKEN, SECRET, PASSWORD, PASSWD, API_KEY, PRIVATE_KEY or CREDENTIAL
  - a test or gate command (also behind npx, uvx, uv run, poetry run, pnpm exec, pnpm vitest ...) followed
    anywhere later in the same command line by git push or gh pr merge (&&, ;, &, || or a new line, in a
    sub-shell or inside sh -c, bash -c, eval; env, timeout, nice, command and sudo are looked through).
    Run the gate in its own step, read its exit code, then push or merge in a separate action. Separators
    inside quotes (a commit message with ;) do not count, and only the git subcommand push is a push
  - a raw-text backstop: the whole command string is searched for a force push to main or master, rm -rf of
    the root, the home or a top-level system folder, a write of core.hooksPath, a write into .git/hooks,
    and a gate before a push, whatever the parser made of the text. Only text the parser proved literal is
    skipped: a comment, the body of a quoted heredoc that no shell reads, or a quoted argument of a command
    line where no shell, eval or source runs. The parser can make the verdict stricter, never looser
  - $(...) and backticks are commands everywhere, also inside double quotes and unquoted heredocs; comments
    and quoted heredoc bodies are ignored, except a body that a shell reads (bash <<EOF, ssh host bash
    <<EOF, cat <<EOF | bash, bash <<< text), which is a script and is checked; a heredoc delimiter is read
    the way bash reads it (<<\\EOF, <<'E'OF); a quote or a heredoc that never closes is split on every
    separator (fail closed); a command nested deeper than 32 levels or longer than 100000 characters, or
    any internal error, is blocked (exit 2), never let through
  - a heredoc or here-string handed to ssh (with no remote command), su or sudo -i or -s is a script and is
    checked; redirection words (2>&1, > file) are dropped before any destination is read
  - a write to .git/hooks, .git/config or config.worktree, by Write, Edit, NotebookEdit or a shell
    command (redirect, tee, cp, install or ln with the guarded path as destination (also -t DIR), mv,
    sed -i, chmod ...); a read such as cp .git/config /tmp/x passes, and so does .gitmodules (a tracked
    file that git does not run)
  - git -c or git --config-env that sets core.hooksPath (the other keys of -c do not persist)
  - git config that stores a key that makes git run a program: core.hooksPath, include.path,
    includeIf.*.path, diff.*.textconv, filter.* always; core.pager, core.editor, sequence.editor,
    core.fsmonitor, core.sshCommand only when the value runs a shell, a path or a pipe (vim, less and
    code --wait pass); alias.* when the value starts with !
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
import signal
import subprocess
import sys

TEMPLATE_ENV = re.compile(r"\.env\.(example|sample|template|dist)$")
REAL_ENV = re.compile(r"(^|/)\.env(\.[\w.-]+)?$")
SECRET_FILE = re.compile(r"(^|/)(id_(rsa|dsa|ecdsa|ed25519)|\.aws/credentials|\.netrc)$")
SECRET_VAR = re.compile(r"TOKEN|SECRET|PASSWORD|PASSWD|API_?KEY|PRIVATE_?KEY|CREDENTIAL", re.I)
READERS = {"cat", "less", "more", "head", "tail", "bat", "batcat", "grep", "rg", "sed", "awk", "strings",
           "xxd", "od", "hexdump", "base64", "cp", "scp", "curl", "nl", "tac", "sort", "uniq", "diff"}
DANGER_RM = {"/", "/*", "~", "~/", "~/*", "$HOME", "$HOME/", "${HOME}", "/home", "/root", "/etc", "/usr", "/var",
             "/bin", "/sbin", "/lib", "/boot", "/opt", "/srv", "/dev", "/proc", "/sys", "/mnt"}


GIT_GUARDED = re.compile(r"(^|/)\.git/(.*/)?(hooks(/.*)?|config|config\.worktree)$")
WRITERS = {"tee", "cp", "mv", "install", "ln", "touch", "chmod", "chown", "dd", "truncate", "rsync",
           "rm", "unlink", "patch", "ex", "vi", "vim", "nano"}
DEST_ONLY = {"cp", "install", "rsync", "scp", "ln"}  # a read of the source is not a write
TARGET_T = {"cp", "install", "ln"}  # -t DIR names the destination
GUARDED_MSG = "write to .git/hooks, .git/config or config.worktree"
REDIRECT_GIT = re.compile(
    r">>?\s*['\"]?[^\s;&|'\"]*(\.git/(.*/)?(hooks(/[^\s;&|'\"]*)?|config|config\.worktree))(?=$|[\s;&|'\"])")
GATE_HEAD = re.compile(
    r"^(pytest|py\.test|tox|nox|jest|vitest|mocha|phpunit|rspec|tsc|eslint|ruff|mypy|"
    r"verify\.sh|(\./)?gate(\.sh)?)$")
GATE_TOOLS = {"npm", "pnpm", "yarn", "bun", "make", "cargo", "go", "dotnet", "mvn", "gradle", "gradlew",
              "./gradlew", "mix", "bundle", "rake"}
GATE_SUBS = {"test", "tests", "check", "verify", "lint", "build", "ci", "gate", "vet", "clippy"}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
MAX_DEPTH = 32  # nesting of $( ), backticks, sh -c; deeper is refused (fail closed)
MAX_SIZE = 100_000  # characters of one command; the scan is linear per level, so size times depth stays small
KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "{", "!"}
SUDO_VALUE_OPTS = {"-u", "-g", "-h", "-p", "-C", "-D", "-R", "-T", "-U", "-r", "-t", "--user", "--group", "--host",
                   "--prompt", "--chdir", "--role", "--type"}
SUDO_VALUE_LETTERS = "ughpCDRTUrt"
SAFE_PROGRAMS = {"vim", "nvim", "vi", "nano", "emacs", "code", "less", "more", "cat", "true", "delta", "bat", "most",
                 "micro", "subl", "mate", "ed", "ssh"}


def secret_path(arg):
    arg = arg.split("=", 1)[-1] if arg.startswith("-") else arg
    if REAL_ENV.search(arg) and not TEMPLATE_ENV.search(arg):
        return True
    return bool(SECRET_FILE.search(arg))


class Unbalanced(Exception):
    """A quote, a substitution or a heredoc the scanner could not close."""


class GuardTimeout(BaseException):
    """The alarm. A BaseException, so no `except OSError` or `except Exception` in the guard can eat it."""


class TooComplex(Exception):
    """Nesting deeper than MAX_DEPTH or a command longer than MAX_SIZE: refused, never guessed."""


def words_of(text):
    try:
        return shlex.split(text)
    except ValueError:
        return text.split()


REDIRECT_WORD = re.compile(r"^(\d*|&)(>>?|<<?<?)(.*)$")


def strip_redirections(words):
    """Drop redirection words and their targets (2>/dev/null, 2>&1, > file, >> file, &> file, < file): a
    redirection is never an operand, so it is never a destination."""
    out, skip = [], False
    for w in words:
        if skip:
            skip = False
            continue
        m = REDIRECT_WORD.match(w)
        if not m:
            out.append(w)
        elif not m.group(3):
            skip = True  # the operator stands alone: its target is the next word
    return out


def stdin_shell(words):
    """ssh, su and an interactive sudo (-i, -s) run what arrives on stdin as a script."""
    i = 0
    while i < len(words) and re.fullmatch(r"\w+=.*", words[i]):
        i += 1
    if i >= len(words):
        return False
    name = os.path.basename(words[i])
    if name == "ssh":
        # a remote command takes the stdin as its own input; without one, a shell reads it
        k, value_opts = i + 1, ("-p", "-i", "-l", "-o", "-F", "-J", "-L", "-R", "-D", "-b", "-c", "-e", "-m", "-S", "-W", "-w")
        while k < len(words) and words[k].startswith("-"):
            k += 2 if words[k] in value_opts else 1
        return k + 1 >= len(words)
    if name == "su":
        return "-c" not in words[i + 1:] and "--command" not in words[i + 1:]
    return name == "sudo" and any(
        a in ("--login", "--shell") or (a.startswith("-") and not a.startswith("--") and set(a[1:]) & set("is"))
        for a in words[i + 1:] if a.startswith("-"))


def strip_prefix(words):
    """Drop env assignments and wrappers (sudo, env, timeout, nice ...). Returns (words, payload):
    payload is the script text of `sh -c TEXT` or `eval TEXT`, else None."""
    while words:
        while words and re.fullmatch(r"\w+=.*", words[0]):  # FOO=bar cmd
            words = words[1:]
        if not words:
            break
        name, rest = os.path.basename(words[0]), words[1:]
        if words[0] in KEYWORDS:
            words = rest
        elif name == "sudo":
            while rest and (rest[0].startswith("-") or re.fullmatch(r"\w+=.*", rest[0])):
                takes_value = rest[0] in SUDO_VALUE_OPTS or (
                    re.fullmatch(r"-[A-Za-z]+", rest[0]) and rest[0][-1] in SUDO_VALUE_LETTERS)
                rest = rest[2:] if takes_value else rest[1:]
            words = rest
        elif name == "time":
            while rest and rest[0].startswith("-"):
                rest = rest[1:]
            words = rest
        elif name in ("command", "exec", "nohup", "xargs", "coproc"):
            words = rest
        elif name == "env":
            while rest and (rest[0].startswith("-") or re.fullmatch(r"\w+=.*", rest[0])):
                rest = rest[2:] if rest[0] in ("-u", "-C", "-S") else rest[1:]
            if not rest:
                break  # env with no command prints every variable: check_words judges it
            words = rest
        elif name == "timeout":
            while rest and rest[0].startswith("-"):
                rest = rest[2:] if rest[0] in ("-s", "-k", "--signal", "--kill-after") else rest[1:]
            words = rest[1:]  # the duration
        elif name == "nice":
            while rest and rest[0].startswith("-"):
                rest = rest[2:] if rest[0] in ("-n", "--adjustment") else rest[1:]
            words = rest
        else:
            break
    if not words:
        return words, None
    name = os.path.basename(words[0])
    if name == "eval":
        return [], " ".join(words[1:])
    if name in SHELLS:
        for i, a in enumerate(words[1:], 1):
            if a.startswith("-") and not a.startswith("--") and "c" in a:
                return ([], words[i + 1]) if i + 1 < len(words) else (words, None)
            if not a.startswith("-"):
                break
    return words, None


def match_paren(text, k, depth):
    """Index of the ) that closes the ( at text[k], skipping quotes and nested substitutions. It only
    finds the end; the caller splits the inside, so every level reads its text once."""
    if depth > MAX_DEPTH:
        raise TooComplex("nesting")
    level = 0
    while k < len(text):
        c = text[k]
        if c == "\\":
            k += 2
            continue
        if c == "'":
            k = text.find("'", k + 1)
            if k < 0:
                raise Unbalanced("single quote")
        elif c == '"':
            k, _ = scan_expansions(text, k + 1, True, depth, False)
            continue
        elif c == "(":
            level += 1
        elif c == ")":
            level -= 1
            if level == 0:
                return k
        k += 1
    raise Unbalanced("substitution")


def scan_expansions(text, k, stop_at_quote, depth, collect=True, ranges=None, spans=None, base=0):
    """Walk text from k (inside double quotes or a heredoc body) and find the $(...) and `...`
    commands. Returns (index after the closing quote or the end of text, [statements]); the
    statements are collected only when collect is true."""
    found = []
    while k < len(text):
        c = text[k]
        if c == "\\":
            k += 2
            continue
        if stop_at_quote and c == '"':
            return k + 1, found
        if text.startswith("$(", k):
            j = match_paren(text, k + 1, depth + 1)
            if collect:
                found.extend(split_statements(text[k + 2:j], depth + 1, spans, base + k + 2))
            if ranges is not None:
                ranges.append((k, j + 1))
            k = j + 1
            continue
        if c == "`":
            j = k + 1
            while j < len(text) and text[j] != "`":
                j += 2 if text[j] == "\\" else 1
            if j >= len(text):
                raise Unbalanced("backtick")
            if collect:
                found.extend(split_statements(text[k + 1:j], depth + 1, spans, base + k + 1))
            if ranges is not None:
                ranges.append((k, j + 1))
            k = j + 1
            continue
        k += 1
    if stop_at_quote:
        raise Unbalanced("double quote")
    return k, found


def raw_split(command, depth):
    """Fail closed: split on every separator, quotes ignored, the way a hostile shell could read it."""
    out = []
    command = command.replace("\\\n", "")
    for part in re.split(r"\|\||&&|[;|&\n]|\$\(|`|\)|\(", command):
        words, payload = strip_prefix(words_of(part))
        if payload is not None:
            out.extend(split_statements(payload, depth + 1))
        elif words:
            out.append([words])
    return out


def split_statements(command, depth=0, spans=None, base=0):
    """Split a command line into statements (separated by && || ; & or a new line, outside quotes);
    each statement is a list of pipe segments, each segment a list of words. Substitutions $(..) and
    `..` (also inside double quotes and unquoted heredocs), sub-shells and the payload of `sh -c` or
    `eval` become statements of their own. Comments and quoted heredoc bodies are dropped. A quote
    the scanner cannot close falls back to raw_split, which never merges commands. When spans is a
    list, the scan of the top level fills it with (start, end, kind) of the text it proved to be
    literal: kind "q" a quoted argument, "c" a comment or the body of a quoted heredoc."""
    if depth > MAX_DEPTH or len(command) > MAX_SIZE:
        raise TooComplex("nesting or size")
    try:
        return scan_statements(command, depth, spans, base)
    except Unbalanced:
        if spans is not None:
            spans.clear()  # nothing is proven literal when the text does not parse
        return raw_split(command, depth)


def is_shell(words):
    """True when a shell reads a script from this command: bash, sh -s, ssh -p 22 host bash,
    docker exec -i c bash, busybox sh, xargs sh. Every word counts, so a false alarm costs a block, not a miss."""
    return any(os.path.basename(x) in SHELLS for x in words) or bool(words) and words[0] in ("source", ".", "eval")


def read_word(text, j):
    """The shell word at text[j] with quotes and backslashes removed, like bash does for a heredoc
    delimiter. Returns (word, quoted, index after the word); quoted is true when any quoting was seen."""
    n, out, quoted = len(text), [], False
    while j < n and text[j] in " \t":
        j += 1
    while j < n and text[j] not in " \t\n;&|<>()":
        c = text[j]
        if c == "$" and text.startswith(("$'", '$"'), j):
            close = j + 2
            while close < n and text[close] != text[j + 1]:
                close += 2 if text[close] == "\\" else 1
            if close >= n:
                raise Unbalanced("quote in a word")
            inner = text[j + 2:close]
            if text[j + 1] == "'":
                try:
                    inner = inner.encode("latin-1", "backslashreplace").decode("unicode_escape")
                except (UnicodeError, ValueError):
                    pass
            out.append(inner)
            quoted = True
            j = close + 1
        elif c == "\\" and j + 1 < n:
            out.append(text[j + 1])
            quoted = True
            j += 2
        elif c in "'\"":
            close = text.find(c, j + 1)
            if close < 0:
                raise Unbalanced("quote in a word")
            out.append(text[j + 1:close])
            quoted = True
            j = close + 1
        else:
            out.append(c)
            j += 1
    return "".join(out), quoted, j


def scan_statements(command, depth, spans=None, base=0):
    statements, pipes, buf, pending, here_strings = [], [], [], [], []
    cur = {"shell": False}  # the statement being built: does a shell read from it?
    seg = {"word_done": False, "seen": False}  # the segment being built: a first word is complete
    top = spans is not None
    i, n = 0, len(command)

    def note(kind, a, b):
        if top and b > a:
            spans.append((base + a, base + b, kind))

    def flush_statement():
        nonlocal pipes, cur
        for word, owner in here_strings:
            if owner is cur and cur["shell"]:
                statements.extend(split_statements(word, depth + 1))
        here_strings.clear()
        if pipes:
            statements.append(pipes)
        pipes = []
        cur = {"shell": False}

    def flush_segment():
        raw = strip_redirections(words_of("".join(buf)))
        words, payload = strip_prefix(raw)
        if stdin_shell(raw):
            cur["shell"] = True
        buf.clear()
        seg["word_done"] = seg["seen"] = False
        if payload is not None:
            cur["shell"] = True
            flush_statement()
            statements.append([["sh"]])  # marker: a shell ran something here, quotes prove nothing
            statements.extend(split_statements(payload, depth + 1))
        elif words:
            if is_shell(words):
                cur["shell"] = True
            pipes.append(words)

    def append_text(text):
        """Add plain text to the segment and keep track of whether its first word is complete."""
        buf.append(text)
        if text.strip():
            seg["seen"] = True
        elif seg["seen"]:
            seg["word_done"] = True

    def read_heredocs(start):
        """Consume the bodies of the pending heredocs that start after the new line at start-1.
        A body is a script when a shell reads it (bash <<EOF, ssh host bash <<EOF, cat <<EOF | bash,
        also with more commands on the line); else its $(...) count when the delimiter was unquoted.
        A delimiter that never appears: refused."""
        k = start

        def take_line():
            nonlocal k
            end = command.find("\n", k)
            end = n if end < 0 else end
            line = command[k:end]
            k = min(end + 1, n)
            return line

        for delim, strip_tabs, quoted, owner in pending:
            body, closed, body_start, body_end, joined = [], False, k, k, False
            while k < n:
                line_start = k
                line = take_line()
                while not quoted and k < n and (len(line) - len(line.rstrip("\\"))) % 2 == 1:
                    line = line[:-1] + take_line()  # an unquoted body joins a line that ends in a backslash
                    joined = True
                if (line.lstrip("\t") if strip_tabs else line) == delim:
                    closed, body_end = True, line_start
                    break
                body.append(line)
            if not closed:
                raise Unbalanced("heredoc delimiter never appears")
            text = "\n".join(body)
            if owner["shell"]:
                statements.extend(split_statements(text, depth + 1))
            else:
                if quoted:
                    note("c", body_start, body_end)
                else:
                    ranges = []
                    statements.extend(scan_expansions(text, 0, False, depth, True, ranges)[1])
                    if not joined:  # offsets of the text are the offsets of the command
                        cut = body_start
                        for ra, rb in ranges + [(len(text), len(text))]:
                            note("c", cut, body_start + ra)
                            cut = body_start + rb
        pending.clear()
        return k

    while i < n:
        c = command[i]
        if c == "\\" and i + 1 < n:
            if command[i + 1] != "\n":  # a backslash before a new line joins the lines: nothing to keep
                append_text(command[i:i + 2])
            i += 2
        elif c == "#" and (not buf or buf[-1][-1:] in " \t"):
            j = command.find("\n", i)
            j = n if j < 0 else j
            note("c", i, j)  # a comment ends at its first new line, a backslash or not
            i = j
        elif command.startswith("$'", i):
            j = i + 2
            while j < n and command[j] != "'":
                j += 2 if command[j] == "\\" else 1
            if j >= n:
                raise Unbalanced("single quote")
            word, _, _ = read_word(command, i)
            append_text("'" + word.replace("'", "'\"'\"'") + "'")
            i = j + 1
        elif c == "'":
            j = command.find("'", i + 1)
            if j < 0:
                raise Unbalanced("single quote")
            if seg["word_done"]:
                note("q", i + 1, j)
            append_text(command[i:j + 1])
            i = j + 1
        elif c == '"':
            ranges = []
            j, found = scan_expansions(command, i + 1, True, depth, True, ranges, spans, base + 0)
            statements.extend(found)
            if top and seg["word_done"]:
                cut = i + 1
                for ra, rb in ranges + [(j - 1, j)]:  # the text between the substitutions is literal
                    note("q", cut, ra)
                    cut = rb
            text, cut = [], i  # the words read the quoted text without the commands inside it
            for ra, rb in ranges:
                text.append(command[cut:ra])
                cut = rb
            text.append(command[cut:j])
            append_text("".join(text))
            i = j
        elif command.startswith("$(", i):
            j = match_paren(command, i + 1, depth + 1)
            statements.extend(split_statements(command[i + 2:j], depth + 1, spans, base + i + 2))
            i = j + 1
        elif c == "`":
            j = i + 1
            while j < n and command[j] != "`":
                j += 2 if command[j] == "\\" else 1
            if j >= n:
                raise Unbalanced("backtick")
            statements.extend(split_statements(command[i + 1:j], depth + 1, spans, base + i + 1))
            i = j + 1
        elif command.startswith("<<<", i):
            word, _, _ = read_word(command, i + 3)  # decided when the statement ends: linear
            here_strings.append((word, cur))
            append_text("<<<")
            i += 3
        elif command.startswith("<<", i):
            j = i + 2
            strip_tabs = command.startswith("-", j)
            j += strip_tabs
            delim, quoted, j = read_word(command, j)
            pending.append((delim, strip_tabs, quoted, cur))
            i = j
        elif command.startswith(("&&", "||"), i):
            flush_segment()
            flush_statement()
            i += 2
        elif c in ";\n":
            flush_segment()
            flush_statement()
            i += 1
            if c == "\n" and pending:
                i = read_heredocs(i)
        elif c == "|":
            flush_segment()
            i += 2 if command.startswith("|&", i) else 1
        elif c == "&":
            if command.startswith(">", i + 1) or (i and command[i - 1] in "<>"):
                append_text(c)  # &> 2>&1 <&3 are redirections
            else:
                flush_segment()
                flush_statement()
            i += 1
        elif c in "()":
            flush_segment()
            i += 1
        else:
            append_text(c)
            i += 1
    flush_segment()
    flush_statement()
    if pending:
        read_heredocs(n)
    return statements


RUNNERS = {"npx", "bunx", "pnpx", "uvx"}
RUN_SUB = {"uv": {"run"}, "poetry": {"run"}, "pipenv": {"run"}, "pdm": {"run"}, "hatch": {"run"},
           "pnpm": {"exec", "dlx"}, "npm": {"exec"}, "yarn": {"exec", "dlx"}, "bun": {"x"}}
VALUE_OPTS = {"--with", "--with-editable", "--with-requirements", "--python", "-p", "--project", "--directory",
              "--extra", "--group", "--env-file", "--package", "--from", "--index", "-c", "--call", "-w",
              "--workspace", "--prefix"}


def unwrap(words):
    """Drop a runner prefix (npx, uvx, uv run, poetry run, pnpm exec ...) and its options."""
    name = os.path.basename(words[0])
    rest = words[1:]
    if name in RUNNERS or (name in RUN_SUB and rest and rest[0] in RUN_SUB[name]):
        if name not in RUNNERS:
            rest = rest[1:]
        while rest and rest[0].startswith("-"):
            rest = rest[2:] if rest[0] in VALUE_OPTS else rest[1:]
        return rest or None
    return None


def is_gate(words):
    """True when the words run a test, lint or gate command (the head, after env and wrappers)."""
    name = os.path.basename(words[0])
    inner = unwrap(words)
    if inner and (is_gate(inner) or (name in RUN_SUB and inner[0] in GATE_SUBS)):
        return True
    if GATE_HEAD.match(name) or (name in ("bash", "sh", "zsh", "python3", "python") and any(
            os.path.basename(a) in ("verify.sh", "gate.sh") or a in ("pytest", "unittest") for a in words[1:4])):
        return True
    if name in GATE_TOOLS:
        rest = [a for a in words[1:] if not a.startswith("-")]
        if name in ("npm", "pnpm", "yarn", "bun") and rest and rest[0] == "run":
            rest = rest[1:]
        return bool(rest) and (rest[0] in GATE_SUBS or rest[0].startswith(("test", "lint", "check", "verify"))
                               or (name in ("pnpm", "yarn", "bun") and bool(GATE_HEAD.match(rest[0]))))
    return False


GIT_VALUE_OPTS = ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env", "--exec-path")


def git_sub(words):
    """(subcommand, args after it) of a git command, skipping the global options; ('', []) otherwise."""
    if os.path.basename(words[0]) != "git":
        return "", []
    i = 1
    while i < len(words) and words[i].startswith("-"):
        i += 2 if words[i] in GIT_VALUE_OPTS else 1
    return (words[i], words[i + 1:]) if i < len(words) else ("", [])


def git_globals(words):
    """(key, value) of every config the global options of a git command set (-c, --config-env)."""
    out, i = [], 1
    while i < len(words) and words[i].startswith("-"):
        a = words[i]
        if a == "-c" and i + 1 < len(words):
            key, _, value = words[i + 1].partition("=")
            out.append((key, value))
        elif a == "--config-env" and i + 1 < len(words):
            out.append((words[i + 1].split("=", 1)[0], "!env"))
        elif a.startswith("--config-env="):
            out.append((a.split("=", 2)[1], "!env"))
        i += 2 if a in GIT_VALUE_OPTS else 1
    return out


def value_runs_code(value):
    """A config value that is not a known program with plain options. vim, less, code --wait pass;
    a shell, a script, a path, a pipe, a substitution or any program not on the list does not."""
    words = value.split()
    if not words:
        return False
    if re.search(r"[/!$`;|&<>()\\]", value) or os.path.basename(words[0]) not in SAFE_PROGRAMS:
        return True
    return words[0] == "ssh" and bool(re.search(r"ProxyCommand|LocalCommand", value, re.I))


def risky_config(key, value):
    """A key written to a config file that makes git run a program later. Always: hook path, include,
    textconv, filter. By value: pager, editors, fsmonitor, ssh command. Alias: a value with !."""
    k = key.lower()
    if re.fullmatch(r"core\.hookspath|include\.path|includeif\..+\.path|diff\..+\.textconv|filter\..+", k):
        return True
    if re.fullmatch(r"core\.(pager|editor|fsmonitor|sshcommand)|sequence\.editor|.*\.sshcommand", k):
        return value_runs_code(value)
    return k.startswith("alias.") and value.lstrip().startswith("!")


CONFIG_VALUE_OPTS = {"-f", "--file", "--blob", "--type", "--default", "--comment"}
CONFIG_READ_FLAGS = ("--get", "--list", "-l", "--unset", "--remove-section", "--rename-section", "--show",
                     "--name-only", "--edit", "-e")


def config_write(args):
    """(key, value) when the args of `git config` write a key, else None."""
    flags, pos, i = [], [], 0
    while i < len(args):
        a = args[i]
        if a in CONFIG_VALUE_OPTS:
            i += 2
            continue
        (flags if a.startswith("-") else pos).append(a)
        i += 1
    if any(f.startswith(CONFIG_READ_FLAGS) for f in flags) or not pos:
        return None
    if pos[0] == "set":
        pos = pos[1:]
    elif pos[0] in ("get", "list", "unset", "edit", "remove-section", "rename-section"):
        return None
    return (pos[0], pos[1]) if len(pos) >= 2 else None


def is_publish(words):
    name = os.path.basename(words[0])
    if name == "git":
        return git_sub(words)[0] == "push"
    return name == "gh" and "pr" in words[1:] and "merge" in words[1:]


def chained_gate(statements):
    """A gate before a push or merge in the same command line (any distance, by &&, ;, &, || or a new
    line, in a sub-shell or inside sh -c): the push must be its own action."""
    seen_gate = False
    for statement in statements:
        if seen_gate and any(is_publish(w) for w in statement):
            return "a gate chained with git push or gh pr merge: run the gate alone, read its exit code, then push or merge as a separate action"
        seen_gate = seen_gate or any(is_gate(w) for w in statement)
    return ""


def git_guarded(arg):
    arg = arg.split("=", 1)[-1] if arg.startswith("-") else arg
    return bool(GIT_GUARDED.search(arg.strip("'\"")))


def dest_args(name, args):
    """The destination operands of cp, install, ln, rsync or scp (-t DIR, grouped -vt DIR,
    --target-directory DIR or =DIR, else the last operand)."""
    dest, operands, i = [], [], 0
    while i < len(args):
        a = args[i]
        if a.startswith("--target-directory="):
            dest.append(a.split("=", 1)[1])
        elif a == "--target-directory":
            dest.extend(args[i + 1:i + 2])
            i += 1
        elif name in TARGET_T and a.startswith("-") and not a.startswith("--") and "t" in a[1:]:
            j = a.index("t", 1)
            if a[j + 1:]:
                dest.append(a[j + 1:])
            else:
                dest.extend(args[i + 1:i + 2])
                i += 1
        elif not a.startswith("-"):
            operands.append(a)
        i += 1
    return dest or operands[-1:]


def git_write(command, words):
    """A shell command that writes to a guarded git path."""
    name = os.path.basename(words[0])
    args = words[1:]
    if name in DEST_ONLY:
        return any(git_guarded(a) for a in dest_args(name, args))
    if not any(git_guarded(a) for a in args):
        return False
    if name in WRITERS:
        return True
    if name in ("sed", "perl") and any(a.startswith("-") and not a.startswith("--") and "i" in a or a == "--in-place" for a in args):
        return True
    return False


BRANCH = {}


def current_branch(cwd):
    """The branch of cwd, asked of git once per event; None when git does not answer in time."""
    if cwd not in BRANCH:
        try:
            r = subprocess.run(["git", "-C", cwd or ".", "symbolic-ref", "--short", "-q", "HEAD"],
                               capture_output=True, text=True, timeout=1)
            BRANCH[cwd] = r.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            BRANCH[cwd] = None
    return BRANCH[cwd]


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
        if any(k.lower() == "core.hookspath" for k, _ in git_globals(w)):
            return "git -c or --config-env points core.hooksPath somewhere else"
        if sub == "config":
            written = config_write(sub_args)
            if written and risky_config(*written):
                return "git config stores a key that makes git run a program (hooksPath, include, filter, textconv, or a pager, editor, fsmonitor, ssh command or alias that runs a shell or a path)"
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
        if force and any(t in protected for t in targets):
            return "force push to main or master"
        if force and not targets:
            branch = current_branch(cwd)
            if branch is None or branch in ("main", "master"):
                return "force push to main or master, or to a branch that could not be read"
    if git_write("", w):
        return GUARDED_MSG
    if name in READERS and any(secret_path(a) for a in args):
        return "read of a secret file (.env, private key, credentials)"
    if name in ("printenv", "env") and not [a for a in args if not a.startswith("-")]:
        return f"{name} with no argument prints every variable, tokens included"
    if name in ("printenv", "echo", "printf") and any(
            SECRET_VAR.search(a if name == "printenv" else " ".join(re.findall(r"\$\{?(\w+)", a))) for a in args):
        return "print of a secret variable"
    return ""


def mask_literals(command, spans, statements):
    """The command text with the proven literal text blanked: comments, bodies of quoted heredocs read by
    no shell, and quoted arguments (kind q) of a command line where no shell, eval or source runs. Anything
    the parser did not prove stays visible."""
    shellish = any(is_shell(w) for st in statements for w in st)
    chars = list(command)
    for a, b, kind in spans:
        if kind == "c" or not shellish:
            for k in range(a, b):
                if chars[k] != "\n":
                    chars[k] = "_"
    return "".join(chars)


PROTECTED = {"main", "master", "refs/heads/main", "refs/heads/master"}
CONFIG_READ = ("--get", "--list", "-l", "--unset", "--show", "--name-only")


def backstop(command, statements=None, spans=None):
    """A check on the raw text of the whole command, whatever the parser made of it. It sees a dangerous
    verb anywhere (also in a region the parser could not read) and looks past it only where the parser
    proved the text is a quoted argument or a comment. The parser can make the verdict stricter, never
    looser than this."""
    if statements is None:
        spans = []
        statements = split_statements(command, spans=spans)
    text = mask_literals(command, spans or [], statements)
    if REDIRECT_GIT.search(text):
        return GUARDED_MSG
    for variant in dict.fromkeys((text, text.replace("\\\n", ""))):
        seen_gate = False
        for region in re.split(r"\|\||&&|[;|&\n()`]|\$\(", variant):
            plain = re.sub(r"['\"]", " ", region)
            toks = strip_redirections(re.sub(r"[=\\]", " ", plain).split())
            why = backstop_region(toks)
            if why:
                return why
            words = strip_prefix(strip_redirections(plain.split()))[0]
            if words:
                if seen_gate and is_publish(words):
                    return "a gate chained with git push or gh pr merge: run the gate alone, read its exit code, then push or merge as a separate action"
                seen_gate = seen_gate or is_gate(words)
    return ""


def backstop_region(toks):
    for i, t in enumerate(toks):
        name = os.path.basename(t)
        rest = toks[i + 1:]
        if name == "git" and "push" in rest:
            args = rest[rest.index("push") + 1:]
            force = any(a in ("-f", "--force") or a.startswith("--force") or a.startswith("+") or
                        (a.startswith("-") and not a.startswith("--") and "f" in a) for a in args)
            if force and any(a.lstrip("+").split(":")[-1] in PROTECTED for a in args):
                return "force push to main or master"
        if name == "rm":
            flags = "".join(a.lstrip("-") for a in rest if a.startswith("-") and not a.startswith("--"))
            recursive = "r" in flags.lower() or "--recursive" in rest
            force = "f" in flags or "--force" in rest
            if "--no-preserve-root" in rest or (recursive and force and any(a.rstrip() in DANGER_RM for a in rest)):
                return "rm -rf on the root or the home folder"
        if t.lower() == "core.hookspath" and "git" in map(os.path.basename, toks[:i]):
            if i + 1 < len(toks) and not any(a.startswith(CONFIG_READ) for a in toks):
                return "git points core.hooksPath somewhere else"
        if name in WRITERS or name in ("sed", "perl", "scp"):
            if name in DEST_ONLY:
                if any(git_guarded(a) for a in dest_args(name, rest)):
                    return GUARDED_MSG
            elif any(git_guarded(a) for a in rest):
                return GUARDED_MSG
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
            return GUARDED_MSG
        spans = []
        statements = split_statements(data["command"], spans=spans)
        why = backstop(data["command"], statements, spans) or chained_gate(statements)
        if why:
            return why
        for statement in statements:
            for words in statement:
                why = check_words(words, event.get("cwd", ""))
                if why:
                    return why
    elif tool in ("Read", "Edit", "Write", "Grep", "NotebookEdit"):
        path = str(data.get("file_path") or data.get("path") or data.get("notebook_path") or "")
        if tool == "Read" and path and secret_path(path):
            return "read of a secret file (.env, private key, credentials)"
        if tool in ("Edit", "Write", "NotebookEdit") and path and git_guarded(path):
            return GUARDED_MSG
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
    except (ValueError, RecursionError):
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
        if hasattr(signal, "SIGALRM"):
            signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(GuardTimeout()))
            signal.alarm(3)  # the hook has a 5 s timeout and only exit 2 blocks: answer before it
        try:
            why = verdict(event)
        except TooComplex:
            why = f"the command is nested deeper than {MAX_DEPTH} levels or longer than {MAX_SIZE} characters, too much to inspect"
        except GuardTimeout:
            why = "the guard ran out of time reading the command"
        except Exception as e:  # RecursionError too: only exit 2 blocks, so a guard that crashes fails closed
            why = f"the guard could not inspect the command ({type(e).__name__})"
    if why:
        print(f"blocked by harness/guard.py: {why}. Ask the owner to run it by hand if it is intended.",
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
