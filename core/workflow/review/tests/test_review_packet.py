#!/usr/bin/env python3
"""review_packet.sh writes modes-and-hidden.txt: the static hostile-change inventory of the whole diff
(executable bit, symlink, submodule, binary blob, bidi and zero-width controls, Greek and Cyrillic
look-alikes, git filters, platform hotspots). A clean diff says `none`; a read error exits 2."""
import os
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SH = os.path.join(os.path.dirname(HERE), "scripts", "review_packet.sh")
fails = []
os.environ.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
                  GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")


def git(wt, *a):
    return subprocess.run(["git", "-C", wt, *a], check=True, capture_output=True, text=True).stdout.strip()


def repo():
    wt = tempfile.mkdtemp(prefix="packet-")
    git(wt, "init", "-q", "-b", "main")
    git(wt, "config", "core.fileMode", "true")
    with open(os.path.join(wt, "a.txt"), "w") as f:
        f.write("base\n")
    git(wt, "add", "-A")
    git(wt, "commit", "-qm", "base")
    return wt


def write(wt, name, data, mode=None):
    p = os.path.join(wt, name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode())
    if mode:
        os.chmod(p, mode)


def packet(wt):
    out = tempfile.mkdtemp(prefix="packet-out-")
    r = subprocess.run(["bash", SH, wt, "HEAD", out], capture_output=True, text=True)
    p = os.path.join(out, "modes-and-hidden.txt")
    return r, (open(p, encoding="utf-8").read() if os.path.exists(p) else None)


def check(name, ok, detail=""):
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else f" ({detail})"))
    if not ok:
        fails.append(name)


# clean diff: the section exists and says none
wt = repo()
write(wt, "a.txt", "base\nmore\n")
r, txt = packet(wt)
check("clean diff writes the file with 'none'", r.returncode == 0 and txt is not None and "none" in txt, (r.stderr, txt))

cases = [
    ("executable bit", "run.sh", "#!/bin/sh\n", 0o755, "100755"),
    ("binary blob", "lib/x.dll", b"MZ\x00\x01\x02\x00", None, "binary"),
    ("bidi control", "src/a.py", "x = 1  # \u202e evil\n", None, "bidi"),
    ("zero-width", "src/b.py", "ab\u200bc = 1\n", None, "zero-width"),
    ("homoglyph", "src/c.py", "p\u0430ss = 1\n", None, "homoglyph"),
    ("git filter", ".gitattributes", "*.bin filter=lfs diff=lfs\n", None, "filter"),
    ("platform path hotspot", "src/paths.py", "p = path.replace('\\\\', '/')\n", None, "platform"),
    ("drive path in a raw string", "src/drive.py", 'A = r"C:\\temp"\n', None, "platform"),
    ("UNC path", "src/unc.py", 'A = "\\\\\\\\server\\\\share"\n', None, "platform"),
    ("escaped relative path", "src/rel.cs", 'var a = "bin\\\\tools";\n', None, "platform"),
    ("CRLF added", "src/crlf.py", b"x = 1\r\ny = 2\r\n", None, "platform"),
]
for name, f, data, mode, needle in cases:
    wt = repo()
    write(wt, f, data, mode)
    r, txt = packet(wt)
    check(f"{name} is listed", r.returncode == 0 and txt is not None and needle in txt and "none" not in txt.splitlines()[0:1],
          (r.stderr, txt))

# an escaped regex or a "Name:\\n" string is not a path: a `platform:` line asks for a platform job
for f, data in (("src/re.py", 'A = re.compile("\\\\d+\\\\s")\n'), ("src/msg.py", 'print("Error:\\n")\n')):
    wt = repo()
    write(wt, f, data)
    r, txt = packet(wt)
    check(f"{f} is no platform hotspot", r.returncode == 0 and "platform" not in (txt or "platform"), txt)

# stat.txt sizes the review (by_size): it counts every file of files.txt, untracked ones included
wt = repo()
write(wt, "a.txt", "base\nmore\n")
write(wt, "new.py", "x = 1\ny = 2\n")
out = tempfile.mkdtemp(prefix="packet-out-")
write(wt, "sub/bin.dat", b"\x00\x01")
os.chmod(os.path.join(wt, "a.txt"), 0o755)
# run from a subfolder of the repository, where `git apply` alone would drop the files outside it
subprocess.run(["bash", SH, wt, "HEAD", out], check=True, capture_output=True, cwd=os.path.join(wt, "sub"))
stat = open(os.path.join(out, "stat.txt")).read()
check("stat.txt counts the untracked file", "new.py" in stat and "3 files changed, 3 insertions" in stat and "not covered" not in stat, stat)

# symlink
wt = repo()
os.symlink("/etc/passwd", os.path.join(wt, "link"))
r, txt = packet(wt)
check("symlink is listed", r.returncode == 0 and txt and "120000" in txt, (r.stderr, txt))

# submodule (gitlink) committed
wt = repo()
git(wt, "update-index", "--add", "--cacheinfo", "160000,1111111111111111111111111111111111111111,sub")
git(wt, "commit", "-qm", "sub")
os.makedirs(os.path.join(wt, "sub"))
out = tempfile.mkdtemp(prefix="packet-out-")
base = git(wt, "rev-parse", "HEAD~1")
r = subprocess.run(["bash", SH, wt, base, out], capture_output=True, text=True)
txt = open(os.path.join(out, "modes-and-hidden.txt")).read() if r.returncode == 0 else ""
check("submodule is listed", "160000" in txt, (r.stderr, txt))

# a removed bidi char is not a finding (only added lines count)
wt = repo()
write(wt, "s.py", "x = 1  # \u202e\n")
git(wt, "add", "-A"); git(wt, "commit", "-qm", "with bidi")
write(wt, "s.py", "x = 1\n")
r, txt = packet(wt)
check("removed bidi control is not flagged", r.returncode == 0 and "bidi" not in (txt or ""), txt)

# read-only work: nothing under .git changes, not even an index git would refresh (a touched file, same content)
wt = repo()
write(wt, "b.txt", "more\n")
git(wt, "add", "-A"); git(wt, "commit", "-qm", "more")
os.utime(os.path.join(wt, "a.txt"), (1000000000, 1000000000))


def git_folder(top):
    return {os.path.join(d, n): open(os.path.join(d, n), "rb").read() for d, _, names in os.walk(os.path.join(top, ".git")) for n in names}


before = git_folder(wt)
r = subprocess.run(["bash", SH, wt, "HEAD~1", tempfile.mkdtemp(prefix="packet-out-")], capture_output=True, text=True)
check("the packet writes nothing in .git", r.returncode == 0 and git_folder(wt) == before,
      [k for k, v in git_folder(wt).items() if before.get(k) != v])

# the last line is the record command with the values of this packet: the reviewer fills four words, nothing else
RECORD = os.path.join(os.path.dirname(SH), "review_record.py")
wt = repo()
write(wt, "a.txt", "base\nmore\n")
git(wt, "add", "-A"); git(wt, "commit", "-qm", "more")
for records in (None, os.path.join(tempfile.mkdtemp(prefix="packet-rec-"), "my records")):
    out = tempfile.mkdtemp(prefix="packet-out-")
    r = subprocess.run(["bash", SH, wt, "HEAD~1", out, *([records] if records else [])], capture_output=True, text=True)
    line = r.stdout.rstrip("\n").splitlines()[-1]
    blank = subprocess.run(["bash", "-c", line], capture_output=True, text=True, cwd="/")
    for word, value in (("VERDICT", "merge"), ("ROUND", "1"), ("RISK", "R1"), ("NAMES", "r1")):
        line = line.replace(word, value)
    done = subprocess.run(["bash", "-c", line], capture_output=True, text=True, cwd="/")
    folder = records or os.path.join(wt, ".git", "review-records")
    sha = open(os.path.join(out, "diff.sha256")).read().strip()
    valid = subprocess.run(["python3", "-I", RECORD, folder, "check", "--hash", sha], capture_output=True, text=True)
    check(f"the printed record line works ({'given' if records else 'default'} folder)",
          (blank.returncode, done.returncode, valid.returncode) == (2, 0, 0), (r.stdout, blank.stderr, done.stderr, valid.stdout))
later = [x.split("'")[1] for x in r.stdout.splitlines() if x.startswith("later: ")]
check("the packet says when an Important may wait", "(a merge takes Important only in round 2)" in r.stdout, r.stdout)
line = line.replace("--round 1", "--round 2")
done = subprocess.run(["bash", "-c", line + "".join(f" --follow-up '{x}'" for x in later)], capture_output=True, text=True, cwd="/")
check("the printed follow-up has a form the record accepts", later and done.returncode == 0, (later, done.stdout, done.stderr))
write(wt, "a.txt", "edited\n")
r = subprocess.run(["bash", SH, wt, "HEAD~1", tempfile.mkdtemp(prefix="packet-out-")], capture_output=True, text=True)
check("uncommitted work is told before the record refuses it", "commit first" in r.stdout, r.stdout)

# usage error stays exit 2 with no traceback
r = subprocess.run(["bash", SH], capture_output=True, text=True)
check("usage error exits 2", r.returncode == 2 and "Traceback" not in r.stderr)

if fails:
    print(f"{len(fails)} failed")
    raise SystemExit(1)
print("review_packet: ok")
