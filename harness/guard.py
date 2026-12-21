#!/usr/bin/env python3
"""Optional Claude Code PreToolUse hook: block an obvious destructive command or a secret read.

Blocks (exit 2, the reason on stderr, which Claude Code shows to the agent):
  - everything the guard of main blocked (harness/guard_floor.py, kept as it was: rm -rf of the root or the
    home, force push to main or master, a read of a real .env, an SSH private key, ~/.aws/credentials or
    ~/.netrc, printenv with no argument or of a secret variable, a gate chained to a push or merge, a write to
    .git/hooks, .git/config, config.worktree or .gitmodules), except the named exceptions below
  - new rules, which block on their own:
      a test or gate command (also behind npx, uvx, uv run, poetry run, pnpm exec, pnpm vitest ...) followed
      anywhere later in the same command line by git push or gh pr merge (&&, ;, &, || or a new line, in a
      sub-shell or inside sh -c or eval; env, timeout, nice, command and sudo are looked through); a push or a
      merge BEFORE the gate is not chained
      git -c or git --config-env that sets core.hooksPath; git config that stores a key that makes git run a
      program (core.hooksPath, include.path, diff.*.textconv, filter.* always; core.pager, core.editor,
      sequence.editor, core.fsmonitor, core.sshCommand when the value is not a plain known program; alias.*
      with !)
      what the floor misses behind a wrapper: the command left after env, timeout, nice, sudo options, shell
      keywords (if, then, !) and the script text of sh -c or eval is judged by the floor again
  - an event it cannot read (not JSON, truncated, no tool_name, tool_input not an object): fail closed
  - a guard that runs out of time (3 s) or crashes answers exit 2, never a pass

Named exceptions. They only lift a block of the floor, never a block of a new rule. Each removes the excepted
piece of the command and asks the floor again about the rest, so a dangerous neighbour still blocks:
  1. the credential helper of git, `-c credential.<url>.helper=!...`
  2. text handed to a program that only stores it: the quoted arguments of git commit and of gh pr or issue
     create, edit, comment, review, close, and the body of a heredoc read by cat, tee, git commit or gh. Only
     when nothing on the line hands text to a shell (a shell, eval, source, ssh, su, sudo -i or -s, docker or
     kubectl exec, xargs), by pipe or by variable, and the line parses
  3. a token printed into base64 inside a substitution that is not itself printed, the way git is given a
     header: `-c http.extraheader="Authorization: Basic $(printf ... "$T" | base64)"`
Every other block of the floor stays, false positive or not: that is the behaviour of main.
A command nested deeper than 32 levels or longer than 100000 characters is left to the floor.
This is a seat belt for slips, not a sandbox: a determined command can avoid it. Install: harness/README.md.

Usage: guard.py   (reads the hook JSON on stdin)
"""
import importlib.util
import json
import os
import re
import shlex
import signal
import sys


def load_floor():
    here = os.path.dirname(os.path.realpath(__file__))  # realpath: the hook is installed as a link
    spec = importlib.util.spec_from_file_location("guard_floor", os.path.join(here, "guard_floor.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


try:
    FLOOR, FLOOR_ERROR = load_floor(), ""
except Exception as e:  # a missing or broken floor must block, never crash into a pass
    FLOOR, FLOOR_ERROR = None, type(e).__name__

GATE_HEAD = re.compile(
    r"^(pytest|py\.test|tox|nox|jest|vitest|mocha|phpunit|rspec|tsc|eslint|ruff|mypy|"
    r"verify\.sh|(\./)?gate(\.sh)?)$")
GATE_TOOLS = {"npm", "pnpm", "yarn", "bun", "make", "cargo", "go", "dotnet", "mvn", "gradle", "gradlew",
              "./gradlew", "mix", "bundle", "rake"}
GATE_SUBS = {"test", "tests", "check", "verify", "lint", "build", "ci", "gate", "vet", "clippy"}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
MAX_DEPTH = 32  # nesting of $( ), backticks, sh -c; deeper is left to the floor
MAX_SIZE = 100_000  # characters of one command; longer is left to the floor
KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "{", "!"}
SUDO_VALUE_OPTS = {"-u", "-g", "-h", "-p", "-C", "-D", "-R", "-T", "-U", "-r", "-t", "--user", "--group", "--host",
                   "--prompt", "--chdir", "--role", "--type"}
SUDO_VALUE_LETTERS = "ughpCDRTUrt"
SAFE_PROGRAMS = {"vim", "nvim", "vi", "nano", "emacs", "code", "less", "more", "cat", "true", "delta", "bat", "most",
                 "micro", "subl", "mate", "ed", "ssh"}
SHELLISH = SHELLS | {"eval", "source", "ssh", "su", "xargs"}  # a word that may hand text to a shell


# printf or echo of a variable piped to base64 and nothing else: how git is given a token in a header
ENCODED_TOKEN = re.compile(r"^\s*(?:set -a;\s*\.\s+\S+;\s*)?(?:printf|echo)\s[^;&|`()<>]*\|\s*base64(?:\s+-\w+)*\s*$")


class GuardTimeout(BaseException):
    """The alarm. A BaseException, so no `except OSError` or `except Exception` can eat it."""


class Unbalanced(Exception):
    """A quote, a substitution or a heredoc the scanner could not close."""


class TooComplex(Exception):
    """Nesting deeper than MAX_DEPTH or a command longer than MAX_SIZE: left to the floor."""


class Meta:
    """What a scan learned besides the statements."""

    def __init__(self):
        self.shellish = False   # something on the line may hand text to a shell
        self.wrapped = []       # commands left after a wrapper or a keyword was removed
        self.payloads = []      # the script text of sh -c and eval
        self.text_spans = []    # (start, end) of text that only a text holder reads
        self.safe_spans = []    # (start, end) of a substitution that only encodes a token for a header
        self.ok = True          # false when the text did not parse and the scan fell back


def words_of(text):
    try:
        return shlex.split(text)
    except ValueError:
        return text.split()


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
                break  # env with no command prints every variable: the floor judges it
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


def scan_expansions(text, k, stop_at_quote, depth, collect=True, ranges=None, meta=None, base=0):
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
                found.extend(split_statements(text[k + 2:j], depth + 1, meta, base + k + 2))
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
                found.extend(split_statements(text[k + 1:j], depth + 1, meta, base + k + 1))
            if ranges is not None:
                ranges.append((k, j + 1))
            k = j + 1
            continue
        k += 1
    if stop_at_quote:
        raise Unbalanced("double quote")
    return k, found


def raw_split(command, depth, meta):
    """Fail closed: split on every separator, quotes ignored, the way a hostile shell could read it."""
    out = []
    command = command.replace("\\\n", "")
    for part in re.split(r"\|\||&&|[;|&\n]|\$\(|`|\)|\(", command):
        words, payload = strip_prefix(words_of(part))
        if payload is not None:
            out.extend(split_statements(payload, depth + 1, meta, 0, False))
        elif words:
            out.append([words])
    return out


def split_statements(command, depth=0, meta=None, base=0, exact=True):
    """Split a command line into statements (separated by && || ; & or a new line, outside quotes);
    each statement is a list of pipe segments, each segment a list of words. Substitutions $(..) and
    `..`, sub-shells and the payload of `sh -c` or `eval` become statements of their own. A text the
    scanner cannot close falls back to raw_split, which never merges commands. meta, when given,
    collects what the exceptions and the wrapper rule need; exact tells that base is the offset of this
    text in the whole command, so the spans it notes are spans of the command."""
    if depth > MAX_DEPTH or len(command) > MAX_SIZE:
        raise TooComplex("nesting or size")
    try:
        return scan_statements(command, depth, meta, base, exact)
    except Unbalanced:
        if meta is not None:
            meta.ok = False
            meta.text_spans.clear()
        return raw_split(command, depth, meta)


def is_holder(words):
    """A command that only stores the text it is given: git commit, gh pr or issue create and the like,
    cat, tee."""
    if not words:
        return False
    name = os.path.basename(words[0])
    if name in ("cat", "tee"):
        return True
    if name == "git":
        return git_sub(words)[0] == "commit"
    return name == "gh" and len(words) > 2 and words[1] in ("pr", "issue") and words[2] in (
        "create", "edit", "comment", "review", "close")


def hands_to_shell(bare, words):
    """True when the segment may hand text to a shell: a shell word anywhere, eval, source, ssh, su, xargs,
    docker or kubectl exec, an interactive sudo."""
    names = [os.path.basename(w) for w in bare]
    if any(n in SHELLISH for n in names):
        return True
    if words and (words[0] == "." or (os.path.basename(words[0]) in ("docker", "kubectl") and "exec" in words)):
        return True
    return bool(bare) and os.path.basename(bare[0]) == "sudo" and any(
        a in ("--login", "--shell") or (a.startswith("-") and not a.startswith("--") and set(a[1:]) & set("is"))
        for a in bare[1:] if a.startswith("-"))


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


def scan_statements(command, depth, meta=None, base=0, exact=True):
    statements, pipes, buf, pending = [], [], [], []
    cur = {"holder": False}  # the statement being built: does a text holder read it?
    seg = {"word_done": False, "seen": False}  # the segment being built: its first word is complete
    seg_spans = []  # quoted text of the segment, kept when the segment turns out to be a text holder
    seg_safe = []   # substitutions of the segment that only encode a token, kept unless the segment prints
    i, n = 0, len(command)

    def note_quoted(a, b):
        if meta is not None and exact and b > a:
            seg_spans.append((base + a, base + b))

    def flush_statement():
        nonlocal pipes, cur
        if pipes:
            statements.append(pipes)
        pipes = []
        cur = {"holder": False}

    def flush_segment():
        raw = words_of("".join(buf))
        buf.clear()
        seg["word_done"] = seg["seen"] = False
        words, payload = strip_prefix(raw)
        if meta is not None:
            bare = raw
            while bare and re.fullmatch(r"\w+=.*", bare[0]):
                bare = bare[1:]
            if hands_to_shell(bare, words):
                meta.shellish = True
            if payload is not None:
                meta.shellish = True
                meta.payloads.append(payload)
            elif words and words != bare:
                meta.wrapped.append(shlex.join(words))
            if is_holder(words):
                cur["holder"] = True
                if os.path.basename(words[0]) not in ("cat", "tee"):  # a quoted path of cat or tee is a path
                    meta.text_spans.extend(seg_spans)
            if not words or os.path.basename(words[0]) not in ("echo", "printf", "cat", "tee"):
                meta.safe_spans.extend(seg_safe)
        seg_spans.clear()
        seg_safe.clear()
        if payload is not None:
            flush_statement()
            statements.extend(split_statements(payload, depth + 1, meta, 0, False))
        elif words:
            pipes.append(words)

    def append_text(text):
        """Add plain text to the segment and keep track of whether its first word is complete."""
        buf.append(text)
        if text.strip():
            seg["seen"] = True
        elif seg["seen"]:
            seg["word_done"] = True

    def read_heredocs(start):
        """Consume the bodies of the pending heredocs that start after the new line at start-1. The body
        is text for the exception only when a text holder reads it. A delimiter that never appears: refused."""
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
            if quoted:
                if meta is not None and exact and owner["holder"]:
                    meta.text_spans.append((base + body_start, base + body_end))
            else:
                ranges = []
                statements.extend(scan_expansions(text, 0, False, depth, True, ranges)[1])
                if meta is not None and exact and owner["holder"] and not joined:
                    cut = body_start  # offsets of the text are offsets of the command
                    for ra, rb in ranges + [(len(text), len(text))]:
                        if body_start + ra > cut:
                            meta.text_spans.append((base + cut, base + body_start + ra))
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
            i = n if j < 0 else j  # a comment ends at its first new line, a backslash or not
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
                note_quoted(i + 1, j)
            append_text(command[i:j + 1])
            i = j + 1
        elif c == '"':
            ranges = []
            j, found = scan_expansions(command, i + 1, True, depth, True, ranges, meta, base)
            statements.extend(found)
            if meta is not None and exact:
                for ra, rb in ranges:
                    if command.startswith("$(", ra) and ENCODED_TOKEN.match(command[ra + 2:rb - 1]):
                        seg_safe.append((base + ra, base + rb))
            if seg["word_done"]:
                cut = i + 1
                for ra, rb in ranges + [(j - 1, j)]:  # the text between the substitutions is quoted text
                    note_quoted(cut, ra)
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
            statements.extend(split_statements(command[i + 2:j], depth + 1, meta, base + i + 2, exact))
            if meta is not None and exact and ENCODED_TOKEN.match(command[i + 2:j]):
                seg_safe.append((base + i, base + j + 1))
            i = j + 1
        elif c == "`":
            j = i + 1
            while j < n and command[j] != "`":
                j += 2 if command[j] == "\\" else 1
            if j >= n:
                raise Unbalanced("backtick")
            statements.extend(split_statements(command[i + 1:j], depth + 1, meta, base + i + 1, exact))
            i = j + 1
        elif command.startswith("<<<", i):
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


def config_rule(words):
    """git -c, --config-env and git config that make git run a program."""
    if os.path.basename(words[0]) != "git":
        return ""
    if any(k.lower() == "core.hookspath" for k, _ in git_globals(words)):
        return "git -c or --config-env points core.hooksPath somewhere else"
    sub, args = git_sub(words)
    if sub == "config":
        written = config_write(args)
        if written and risky_config(*written):
            return "git config stores a key that makes git run a program (hooksPath, include, filter, textconv, or a pager, editor, fsmonitor, ssh command or alias that runs a shell or a path)"
    return ""


def ask_floor(event, command):
    """The floor's answer for the same event with another command text."""
    return FLOOR.verdict(dict(event, tool_input=dict(event.get("tool_input") or {}, command=command)))


def new_rule(event, command):
    """What blocks on its own, whatever the floor says: a gate before a push, a config key that makes git run
    a program, and what the floor misses behind a wrapper or a keyword or inside sh -c."""
    meta = Meta()
    try:
        statements = split_statements(command, meta=meta)
    except TooComplex:
        return ""  # too deep or too long to read: the floor decides
    why = chained_gate(statements)
    if why:
        return why
    for statement in statements:
        for words in statement:
            why = config_rule(words)
            if why:
                return why
    for text in meta.wrapped + meta.payloads:
        if not text.strip():
            continue  # a script that was only a substitution has no text of its own to judge
        why = ask_floor(event, text)
        if why:
            return why
    return ""


# the body ends at the closing quote. Single quotes have no escape in a shell; double quotes read \" as text.
_HELPER_BODIES = (("'", r"(?P<body>[^']*)'"), ('"', r'(?P<body>(?:\\.|[^"\\])*)"'))
# `-c 'credential.helper=!...'` and `-c credential.helper='!...'` (also with a host in the key, in single or
# double quotes, with \" inside), as an option or as a variable that is passed later
HELPERS = [re.compile(p % q + body, re.S) for q, body in _HELPER_BODIES for p in (
    r"""-c\s+%scredential[^'"]*?\.helper=!""",
    r"""-c\s+credential[^\s'"=]*\.helper=%s!""",
    r"""\b\w+=%scredential[^'"]*?\.helper=!""",
    r"""\b\w+=credential[^\s'"=]*\.helper=%s!""")]


def except_credential_helper(command):
    """Exception 1: the credential helper of git written with !. The helper is cut out of the command; the
    floor judges what is left, and helper_bodies makes the guard judge the helper itself."""
    for pattern in HELPERS:
        command = pattern.sub(" ", command)
    return command


# inside the helper, only what hands the name and the password to git, when it starts a command: no substitution,
# no separator, and not as an argument of another command
HELPER_PRINT = re.compile(r"(^|[;{&|(!\n]|\bthen|\bdo|\belse)(\s*)(?:echo|printf)\s+(?:\\?[\"'])?(?:username|password)=(?:(?!\$\(|\\?[;|&`<>()\n]).)*")


def helper_bodies(command):
    """The text of each credential helper without the echo or printf that hands the name and the password to
    git. The guard judges it with the floor and the new rules, always, so a helper that does anything else
    is not lifted."""
    bodies = []
    for pattern in HELPERS:
        for m in pattern.finditer(command):
            text = HELPER_PRINT.sub(r"\1 : ", m.group("body"))
            # f(){ cmd; }: the judge sees cmd first. Only a } that stands alone closes the function: ${HOME} stays
            bodies.append(re.sub(r"\b\w+\s*\(\)\s*\{|(?<![^;\s])\}", ";", text))
    return bodies


def except_text_holders(command):
    """Exception 2: text handed to a program that only stores it. The text is blanked out, the floor judges
    the rest. Nothing is blanked when any piece of the line may hand text to a shell, or the line did not parse."""
    meta = Meta()
    try:
        split_statements(command, meta=meta)
    except TooComplex:
        return command
    if not meta.ok or meta.shellish or not meta.text_spans:
        return command
    chars = list(command)
    for a, b in meta.text_spans:
        for k in range(a, min(b, len(chars))):
            if chars[k] != "\n":
                chars[k] = "_"
    return "".join(chars)


def except_encoded_token(command):
    """Exception 3: a token printed into base64 inside a substitution that is not itself printed, the way git
    is given a header (`-c http.extraheader="Authorization: Basic $(printf ... "$T" | base64)"`). The
    substitution is blanked out, the floor judges the rest."""
    meta = Meta()
    try:
        split_statements(command, meta=meta)
    except TooComplex:
        return command
    if not meta.ok or not meta.safe_spans:
        return command
    chars = list(command)
    for a, b in meta.safe_spans:
        for k in range(a, min(b, len(chars))):
            chars[k] = "_"
    return "".join(chars)


def verdict(event):
    """Block (a reason) or pass (empty): a new rule blocks; else the floor blocks unless an exception lifts it."""
    floor_why = FLOOR.verdict(event)
    data = event.get("tool_input") or {}
    command = data.get("command") if event.get("tool_name") == "Bash" else None
    if isinstance(command, str) and command.strip():
        for body in helper_bodies(command):  # a credential helper runs code: judged whatever the floor said
            if body.strip():
                why = ask_floor(event, body) or new_rule(event, body)
                if why:
                    return why
        why = new_rule(event, command)
        if why:
            return why
        if floor_why:
            rest = except_encoded_token(except_text_holders(except_credential_helper(command)))
            if rest != command and not ask_floor(event, rest):
                return ""
    return floor_why


def main():
    if sys.argv[1:] in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    if sys.argv[1:]:
        print("usage: guard.py   (reads the hook JSON on stdin)", file=sys.stderr)
        return 2
    if FLOOR is None:
        print(f"blocked by harness/guard.py: guard_floor.py could not be loaded ({FLOOR_ERROR}); it must sit next to guard.py.",
              file=sys.stderr)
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
        except GuardTimeout:
            why = "the guard ran out of time reading the command"
        except Exception as e:  # RecursionError too: only exit 2 blocks, so a guard that crashes fails closed
            why = f"the guard could not inspect the command ({type(e).__name__})"
        finally:
            if hasattr(signal, "SIGALRM"):
                signal.alarm(0)
    if why:
        print(f"blocked by harness/guard.py: {why}. Ask the owner to run it by hand if it is intended.",
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
