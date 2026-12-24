#!/usr/bin/env python3
"""Optional Claude Code UserPromptSubmit hook: record what the owner asked, without the agent's help.

After a context compaction the agent keeps a summary, and a summary drops the constraints of the start of
the task. This hook writes each prompt of the owner, secrets removed, to a private file outside the
repository. It only stores: original_requests.py is what gives the requests back to the agent.

Writes `<state>/prompts-<session id>.md`, mode 600, where <state> is $SKILLS_STATE_DIR, else
$XDG_STATE_HOME/skills-harness, else ~/.local/state/skills-harness. It never blocks and never fails a
prompt: it always exits 0 and prints nothing (UserPromptSubmit adds stdout to the context). A prompt
longer than 4000 characters is cut. This is a convenience, not an audit log: a pattern list removes
common secret shapes, not every secret.

Usage: prompt_log.py   (reads the hook JSON on stdin)
"""
import datetime as dt
import json
import os
import re
import sys

LIMIT = 4000
SECRET_NAME = r"password|passwd|senha|secret|token|(?:api|access|secret)[_-]?key"
# "the secret: never publish it" is a limit, not a value: a plain word with more words behind it, or a word that forbids. Without
# this the filter would give the agent the opposite of the request.
SENTENCE = r"[ \t]*(?:[^\W\d_]+[,;]?[ \t]+\S|(?:n[ãa]o|nunca|jamais|nem|sem|never|not|no|don't|do|without)\b)"
SECRETS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(-----END [A-Z ]*PRIVATE KEY-----|$)"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"\b(?:glpat-|AIza|[sr]k_(?:live|test)_|npm_)[A-Za-z0-9_-]{16,}"),
    re.compile(r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]*"),
    re.compile(r"\bA(?:KIA|SIA)[0-9A-Z]{16}\b"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"(?i)\b(?:Bearer\s+|Basic\s+(?=[A-Za-z+/]*[0-9=]))[A-Za-z0-9._~+/=-]{16,}"),
    re.compile(r"(?<=://)[^\s/:@]{0,200}:[^\s/@]{1,200}@"),  # user:password@ of an address
    # a name that ends in password, senha, token ..., in a file, in JSON or in a sentence, and its value on the same line
    re.compile(r"""(?i)["']?(?<![\w.-])[\w.-]{0,200}?(?:""" + SECRET_NAME + r""")["']?[ \t]*(?:=|:(?!""" + SENTENCE + r"""))[ \t]*"""
               r"""(?:"[^"\n]*"|'[^'\n]*'|\S+)"""),
    re.compile(r"(?i)(?<!\S)--?(?:password|senha|secret|token)[ \t](?!" + SENTENCE + r")[ \t]*\S+"),
]


def state_dir():
    base = os.environ.get("SKILLS_STATE_DIR")
    if base:
        return base
    root = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.path.join(root, "skills-harness")


def clean(text):
    for rx in SECRETS:
        text = rx.sub("<REDACTED>", text)
    if len(text) > LIMIT:
        text = text[:LIMIT] + f"\n[cut: {len(text) - LIMIT} more characters]"
    return text


def main():
    try:
        event = json.loads(sys.stdin.read())
        prompt, session = event["prompt"], event["session_id"]
        if not isinstance(prompt, str) or not isinstance(session, str) or not prompt.strip():
            return 0
        name = re.sub(r"[^A-Za-z0-9_-]", "_", session)[:80] or "session"
        folder = state_dir()
        os.makedirs(folder, mode=0o700, exist_ok=True)
        path = os.path.join(folder, f"prompts-{name}.md")
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(f"## {dt.datetime.now().isoformat(timespec='seconds')}\n\n{clean(prompt)}\n\n")
    except Exception:  # never break a prompt
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
