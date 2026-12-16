#!/usr/bin/env python3
"""env_parity.py (impact-map and ship copies): a variable the diff starts reading counts as present in an
environment only when that environment DEFINES it (impact-map: config per environment; ship Step 1:
every key exists in every environment). A comment that mentions the key defines nothing, and an
environment file that cannot be read fails closed (exit 2), never "ok"."""
import os
import subprocess
import sys
import tempfile

WF = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = [os.path.join(WF, s, "scripts", "env_parity.py") for s in ("impact-map", "ship")]
fails = []


def git(wt, *a):
    subprocess.run(["git", "-C", wt, *a], check=True, capture_output=True)


def repo():
    wt = tempfile.mkdtemp(prefix="env-parity-")
    git(wt, "init", "-q", "-b", "main")
    git(wt, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "--allow-empty", "-m", "base")
    with open(os.path.join(wt, "app.py"), "w") as f:
        f.write('import os\nmode = os.getenv("DISPLAY_MODE")\n')
    git(wt, "add", "-A")
    git(wt, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "read")
    return wt


def env(text, name):
    d = tempfile.mkdtemp(prefix="env-")
    p = os.path.join(d, name)
    with open(p, "w") as f:
        f.write(text)
    return p


def check(name, ok, detail=""):
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else f" ({detail.strip()[:300]})"))
    if not ok:
        fails.append(name)


wt = repo()
for sh in SCRIPTS:
    tag = os.path.basename(os.path.dirname(os.path.dirname(sh)))

    def run(path):
        r = subprocess.run([sys.executable, "-I", sh, wt, "main~1", "--env", f"homol={path}"], capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr
    code, out = run(env("# DISPLAY_MODE reserved, still to define here\nOTHER=1\n", "homol.env"))
    check(f"{tag}: a key only in a comment is MISSING", code == 1 and "MISSING" in out, out)
    code, out = run(env("// DISPLAY_MODE later\n", "homol.js"))
    check(f"{tag}: a key only in a // comment is MISSING", code == 1, out)
    code, out = run(env("DISPLAY_MODE=compact\n", "homol.env"))
    check(f"{tag}: KEY=value defines it", code == 0, out)
    code, out = run(env("export DISPLAY_MODE=compact\n", "homol.sh"))
    check(f"{tag}: export KEY=value defines it", code == 0, out)
    code, out = run(env("env:\n  DISPLAY_MODE: compact\n", "homol.yaml"))
    check(f"{tag}: yaml KEY: value defines it", code == 0, out)
    code, out = run(env("env:\n  - name: DISPLAY_MODE\n    value: compact\n", "deploy.yaml"))
    check(f"{tag}: k8s - name: KEY defines it", code == 0, out)
    code, out = run(env('{"DISPLAY_MODE": "compact"}\n', "homol.json"))
    check(f"{tag}: json \"KEY\": defines it", code == 0, out)
    # the key inside the text of a block scalar (an annotation, a description) is data, not config
    code, out = run(env("metadata:\n  annotations:\n    note: |\n      DISPLAY_MODE: compact\n      set it later\n"
                        "spec:\n  env:\n    - name: OTHER\n      value: x\n", "homol.yaml"))
    check(f"{tag}: a key inside a yaml block scalar is MISSING", code == 1 and "MISSING" in out, out)
    code, out = run(env("note: >-\n  text\nenv:\n  DISPLAY_MODE: compact\n", "homol2.yaml"))
    check(f"{tag}: a key after a block scalar ends still defines it", code == 0, out)
    # every text that spans lines (a block scalar with a tag or an anchor, a block scalar of a list item,
    # a quoted string over several lines in yaml or .env, a toml multi-line string) is data, never a key
    for label, text, name in (
            ("block scalar with a tag", "metadata:\n  annotations:\n    note: !!str |\n      DISPLAY_MODE: later\n", "a.yaml"),
            ("block scalar with an anchor", "note: &n >-\n  DISPLAY_MODE: later\n", "b.yaml"),
            ("block scalar of a list item", "notes:\n  - |\n    DISPLAY_MODE: later\n", "c.yaml"),
            ("double-quoted yaml over lines", 'note: "pending:\n  DISPLAY_MODE: later"\n', "d.yaml"),
            ("single-quoted yaml over lines", "note: 'it''s pending\n  DISPLAY_MODE: later'\n", "e.yaml"),
            ("quoted .env value over lines", 'NOTE="pending\nDISPLAY_MODE=later"\n', "f.env"),
            ("toml multi-line string", 'note = """\nDISPLAY_MODE = 1\n"""\n', "g.toml")):
        code, out = run(env(text, name))
        check(f"{tag}: a key inside a {label} is MISSING", code == 1 and "MISSING" in out, out)
    code, out = run(env('note: "one line"\nDISPLAY_MODE: compact\n', "h.yaml"))
    check(f"{tag}: a key after a closed one-line string still defines it", code == 0, out)
    code, out = run(env('note: "pending:\n  more"\nDISPLAY_MODE: compact\n', "i.yaml"))
    check(f"{tag}: a key after a closed multi-line string still defines it", code == 0, out)
    # a folder holds the effective manifest and an example: the example defines nothing deployed
    d = tempfile.mkdtemp(prefix="env-dir-")
    for name, text in (("deploy.yaml", "env:\n  - name: OTHER\n    value: x\n"),
                       ("deploy.example.yaml", "env:\n  - name: DISPLAY_MODE\n    value: compact\n"),
                       (".env.example", "DISPLAY_MODE=compact\n"), ("values.sample.yaml", "DISPLAY_MODE: x\n"),
                       ("app.env.template", "DISPLAY_MODE=\n"), ("settings.dist", "DISPLAY_MODE=1\n")):
        with open(os.path.join(d, name), "w") as f:
            f.write(text)
    code, out = run(d)
    check(f"{tag}: a key only in example or template files of the folder is MISSING", code == 1 and "MISSING" in out, out)
    if os.geteuid() != 0:
        p = env("DISPLAY_MODE=compact\n", "locked.env")
        os.chmod(p, 0)
        code, out = run(os.path.dirname(p))
        os.chmod(p, 0o644)
        check(f"{tag}: an unreadable environment file exits 2", code == 2, out)
sys.exit(1 if fails else 0)
