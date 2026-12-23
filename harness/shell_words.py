"""Which commands does a Bash line run, and in which folder? Shared by entry_gate.py and merge_gate.py.

`commands(text, cwd)` returns one Command(words, cwd, writes, fed) per simple command, wrappers removed (sudo, env,
timeout, `bash -c` ...). `writes` has the files it is redirected to, `fed` the heredocs and here-strings of its pipeline;
a redirect with no command of its own (`{ ...; } > x`) is a `:`. Quoted text, comments and heredoc bodies are data, not commands; `$(...)`,
backticks and a script fed to a shell are commands. `cwd` follows the `cd` of the line and is None when
only the shell knows the folder (`cd "$(mktemp -d)"`).

This serves reminders, not a sandbox: text it cannot close ends the scan and nothing is guessed. The
blocking rules for destructive commands are in guard.py.
"""
import collections
import os
import re

Command = collections.namedtuple("Command", "words cwd writes fed", defaults=((), ()))
MAX_DEPTH = 40
MAX_SIZE = 400_000
SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
KEYWORDS = {"if", "then", "else", "elif", "fi", "do", "done", "while", "until", "esac", "{", "}", "!"}
# wrapper -> options that take a value; the words after the options are the real command
WRAPPERS = {"sudo": {"-u", "-g", "-h", "-p", "-C", "-D", "-R", "-T", "-U", "-r", "-t"}, "env": {"-u", "-C"},
            "timeout": {"-s", "-k", "--signal", "--kill-after"}, "nice": {"-n", "--adjustment"},
            "flock": {"-w", "-E", "--timeout"}, "xargs": {"-I", "-n", "-P", "-L", "-d", "-a", "-s"},
            "nohup": set(), "time": set(), "command": set(), "exec": set(), "builtin": set(), "setsid": set()}
FIRST_ARG = {"timeout", "flock"}  # their first plain word is a duration or a lock file, not the command
ASSIGN = re.compile(r"([A-Za-z_]\w*)=(.*)", re.S)
VAR = re.compile(r"\$(?:(\w+)|\{(\w+)\})")
REDIRECT = re.compile(r"<<<|<<-|<<|<>|[<>]\(|<&|<|&>>|&>|>>|>&|>\||>")
PLAIN = re.compile(r"[^\s\\'\"`$#;&|()<>]+")
QUOTED_PLAIN = re.compile(r"[^\\\"`$]+")


class _Stop(Exception):
    """Nesting too deep: keep what was read."""


class _Scan:
    def __init__(self, text, cwd, names, depth, out):
        self.text, self.i, self.n = text, 0, len(text)
        self.cwd, self.names, self.depth, self.out = cwd, names, depth, out

    # --- pieces of a word -----------------------------------------------------------------------
    def dollar(self):
        """At a `$`: a substitution runs its commands; a known variable gives its value."""
        t, i = self.text, self.i
        if t.startswith("$((", i):
            end = t.find("))", i)
            end = self.n if end < 0 else end + 2
            self.i = end
            return t[i:end]
        if t.startswith("$(", i):
            self.i = i + 2
            self.scoped(")")
            return "$()"
        m = VAR.match(t, i)
        if m:
            self.i = m.end()
            return self.names.get(m.group(1) or m.group(2), m.group(0))
        self.i = i + 1
        return "$"

    def backtick(self):
        t, j = self.text, self.i + 1
        while j < self.n and t[j] != "`":
            j += 2 if t[j] == "\\" else 1
        self.sub(re.sub(r"\\([`\\$])", r"\1", t[self.i + 1:j]))
        self.i = min(j + 1, self.n)
        return "$()"

    def double_quoted(self, closed=True):
        """Text where only $, backtick and backslash act: inside "..." or an unquoted heredoc body."""
        t, out = self.text, []
        while self.i < self.n:
            m = QUOTED_PLAIN.match(t, self.i) if closed else None
            c = t[self.i]
            if m:
                out.append(m.group(0))
                self.i = m.end()
            elif c == "\\":
                out.append("" if t.startswith("\\\n", self.i) else t[self.i + 1:self.i + 2])
                self.i += 2
            elif c == "$":
                out.append(self.dollar())
            elif c == "`":
                out.append(self.backtick())
            elif c == '"' and closed:
                self.i += 1
                break
            else:
                out.append(c)
                self.i += 1
        return "".join(out)

    def ansi_quoted(self):
        t, j, out = self.text, self.i + 2, []
        while j < self.n and t[j] != "'":
            if t[j] == "\\":
                j += 1
                out.append({"n": "\n", "t": "\t"}.get(t[j:j + 1], t[j:j + 1]))
            else:
                out.append(t[j])
            j += 1
        self.i = j + 1
        return "".join(out)

    # --- scopes ---------------------------------------------------------------------------------
    def scoped(self, end):
        """A sub-shell: its cd and variables end with it."""
        if self.depth > MAX_DEPTH:
            raise _Stop
        saved = self.cwd, self.names
        self.names, self.depth = dict(self.names), self.depth + 1
        self.script(end)
        (self.cwd, self.names), self.depth = saved, self.depth - 1

    def sub(self, text, keep=False):
        """Scan another text (the argument of `sh -c`, a script heredoc); keep: eval, same shell."""
        if self.depth > MAX_DEPTH:
            raise _Stop
        inner = _Scan(text, self.cwd, self.names if keep else dict(self.names), self.depth + 1, self.out)
        inner.script("")
        if keep:
            self.cwd = inner.cwd

    # --- statements -----------------------------------------------------------------------------
    def script(self, end):
        t = self.text
        words, writes, cur, quoted = [], [], None, False
        target = None        # what the next word is: "file", "out", "heredoc", "heredoc-", "string"
        pipeline = {"shell": False, "fed": []}
        heredocs, strings = [], []

        def end_word():
            nonlocal cur, quoted, target
            if cur is None:
                return
            word = "".join(cur)
            if target in ("heredoc", "heredoc-"):
                heredocs.append((word, target == "heredoc-", quoted, pipeline))
            elif target == "string":
                strings.append((word, pipeline))
                pipeline["fed"].append(word)
            elif target == "out":
                writes.append(word)
            elif target is None:
                words.append(word)
            cur, quoted, target = None, False, None

        def end_command(joined=False):
            nonlocal words, writes, pipeline
            end_word()
            if words or writes:
                self.emit(words, pipeline, writes)
                words, writes = [], []
            if not joined:
                for word, owner in strings:
                    if owner["shell"]:
                        self.sub(word)
                strings.clear()
                pipeline = {"shell": False, "fed": []}

        while self.i < self.n:
            c = t[self.i]
            m = PLAIN.match(t, self.i)
            if m:
                cur = cur or []
                cur.append(m.group(0))
                self.i = m.end()
            elif c in " \t\r":
                end_word()
                self.i += 1
            elif c == "\\":
                if not t.startswith("\\\n", self.i):
                    cur = cur or []
                    cur.append(t[self.i + 1:self.i + 2])
                    quoted = True
                self.i += 2
            elif c == "'":
                j = t.find("'", self.i + 1)
                j = self.n if j < 0 else j
                cur, quoted = cur or [], True
                cur.append(t[self.i + 1:j])
                self.i = j + 1
            elif c == '"':
                cur, quoted = cur or [], True
                self.i += 1
                cur.append(self.double_quoted())
            elif t.startswith("$'", self.i):
                cur, quoted = cur or [], True
                cur.append(self.ansi_quoted())
            elif c == "$":
                cur = cur or []
                cur.append(self.dollar())
            elif c == "`":
                cur = cur or []
                cur.append(self.backtick())
            elif c == "#":
                if cur is None:
                    j = t.find("\n", self.i)
                    self.i = self.n if j < 0 else j
                else:
                    cur.append(c)
                    self.i += 1
            elif c == "\n":
                end_command()
                self.i += 1
                for item in heredocs:
                    self.heredoc(*item)
                heredocs.clear()
            elif c in "<>" or t.startswith("&>", self.i):
                if cur is not None and not quoted and "".join(cur).isdigit():
                    cur = None  # the file descriptor of 2>
                end_word()
                op = REDIRECT.match(t, self.i).group(0)
                self.i += len(op)
                if op.endswith("("):
                    self.scoped(")")
                else:
                    target = {"<<<": "string", "<<": "heredoc", "<<-": "heredoc-"}.get(op, "file" if op[0] == "<" else "out")
            elif c == "(":
                self.i += 1
                if cur and "".join(cur).endswith("="):  # an array: A=(x y)
                    j = t.find(")", self.i)
                    self.i = self.n if j < 0 else j + 1
                    cur.append("$()")
                else:
                    end_command()
                    self.scoped(")")
            elif c == ")":
                self.i += 1
                if end == ")":
                    break
                end_command()
            else:  # ; & |
                pipe = c == "|" and not t.startswith("||", self.i)
                self.i += 1
                end_command(joined=pipe)
        end_command()

    def heredoc(self, delim, strip_tabs, quoted, pipeline):
        t, start = self.text, self.i
        while True:
            j = t.find("\n", self.i)
            j = self.n if j < 0 else j
            line, line_start = t[self.i:j], self.i
            self.i = min(j + 1, self.n)
            if (line.lstrip("\t") if strip_tabs else line) == delim:
                body = t[start:line_start]
                break
            if self.i >= self.n:
                body = t[start:]
                break
        pipeline["fed"].append(body)
        if pipeline["shell"]:
            self.sub(body)
        elif not quoted and ("$(" in body or "`" in body):
            inner = _Scan(body, self.cwd, dict(self.names), self.depth + 1, self.out)
            inner.double_quoted(closed=False)

    def emit(self, words, pipeline, writes):
        words, seen = list(words), len(self.out)
        self.emit_words(words, pipeline, writes)
        if writes and not any(c.writes is writes for c in self.out[seen:]):
            self.out.append(Command([":"], self.cwd, writes, pipeline["fed"]))

    def emit_words(self, words, pipeline, writes):
        while words:
            head = words[0]
            m = ASSIGN.fullmatch(head)
            name = os.path.basename(head)
            if m:
                if all(ASSIGN.fullmatch(w) for w in words):
                    self.names[m.group(1)] = m.group(2)
                words = words[1:]
            elif head in KEYWORDS:
                words = words[1:]
            elif name in WRAPPERS:
                rest = words[1:]
                while rest and (rest[0].startswith("-") or (name == "env" and ASSIGN.fullmatch(rest[0]))):
                    rest = rest[2:] if rest[0] in WRAPPERS[name] else rest[1:]
                words = rest[1:] if name in FIRST_ARG else rest
            else:
                break
        if not words:
            return
        name = os.path.basename(words[0])
        if name in ("export", "local", "declare", "readonly"):
            for m in filter(None, map(ASSIGN.fullmatch, words[1:])):
                self.names[m.group(1)] = m.group(2)
        if name == "eval":
            self.sub(" ".join(words[1:]), keep=True)
            return
        if name in SHELLS:
            pipeline["shell"] = True
            for k, w in enumerate(words[1:], 1):
                if w.startswith("-") and not w.startswith("--") and "c" in w and k + 1 < len(words):
                    self.sub(words[k + 1])
                    return
        self.out.append(Command(words, self.cwd, writes, pipeline["fed"]))
        if name in ("cd", "pushd"):
            args = [w for w in words[1:] if w not in ("-P", "-L", "--")]
            self.cwd = self.resolve(args[0] if args else "~")
        elif name == "popd":
            self.cwd = None

    def resolve(self, path):
        path = os.path.expanduser(path)
        if "$" in path or path == "-" or (not os.path.isabs(path) and self.cwd is None):
            return None
        return os.path.normpath(os.path.join(self.cwd or "/", path))


def commands(text, cwd):
    """The simple commands of a Bash line, in the order the scan meets them."""
    out = []
    if len(text) <= MAX_SIZE:
        try:
            _Scan(text, cwd, {"HOME": os.path.expanduser("~"), "PWD": cwd or "$PWD"}, 0, out).script("")
        except _Stop:
            pass
    return out
