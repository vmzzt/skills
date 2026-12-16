#!/usr/bin/env python3
"""diff_hash.sh is the identity of the reviewed code state (review and ship records bind to it).
Rule (CONTRACT section 1, review step 7): any change of what runs gives a new value, the value is bound
to the evaluated base, and a read error fails closed (exit 2), never a hash of partial input."""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SCRIPTS = [os.path.join(SKILL, "scripts", "diff_hash.sh"),
           os.path.join(os.path.dirname(SKILL), "ship", "scripts", "diff_hash.sh")]
fails = []
# every commit in a throwaway repo, submodule clones included, carries its own identity: a runner with
# no global user.name (CI) must give the same result as a developer machine
os.environ.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
                  GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")


def git(wt, *args):
    return subprocess.run(["git", "-C", wt, *args], check=True, capture_output=True, text=True).stdout.strip()


def repo():
    wt = tempfile.mkdtemp(prefix="diff-hash-")
    git(wt, "init", "-q")
    git(wt, "config", "user.email", "t@example.com")
    git(wt, "config", "user.name", "t")
    git(wt, "config", "core.fileMode", "true")
    return wt


def commit(wt, name, text, msg):
    with open(os.path.join(wt, name), "w") as f:
        f.write(text)
    git(wt, "add", "-A")
    git(wt, "commit", "-qm", msg)
    return git(wt, "rev-parse", "HEAD")


def run(sh, wt, base):
    return subprocess.run(["bash", sh, wt, base], capture_output=True, text=True)


def check(name, ok, detail=""):
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else f" ({detail})"))
    if not ok:
        fails.append(name)


for sh in SCRIPTS:
    tag = os.path.basename(os.path.dirname(os.path.dirname(sh)))
    # 1. the executable bit is part of what runs
    wt = repo()
    base = commit(wt, "run.sh", "#!/bin/sh\necho a\n", "base")
    with open(os.path.join(wt, "run.sh"), "w") as f:
        f.write("#!/bin/sh\necho b\n")
    os.chmod(os.path.join(wt, "run.sh"), 0o644)
    h644 = run(sh, wt, base)
    os.chmod(os.path.join(wt, "run.sh"), 0o755)
    h755 = run(sh, wt, base)
    check(f"{tag}: mode 644 and 755 give different hashes", h644.returncode == 0 and h755.returncode == 0
          and h644.stdout != h755.stdout, f"{h644.stdout.strip()} vs {h755.stdout.strip()}")
    # 2. bound to the base: same final content against two different bases is a different review
    wt = repo()
    b1 = commit(wt, "a.txt", "1\n", "b1")
    b2 = commit(wt, "a.txt", "2\n", "b2")
    with open(os.path.join(wt, "a.txt"), "w") as f:
        f.write("3\n")
    r1, r2 = run(sh, wt, b1), run(sh, wt, b2)
    check(f"{tag}: same worktree against two bases gives different hashes",
          r1.returncode == 0 and r2.returncode == 0 and r1.stdout != r2.stdout)
    # 3. an unreadable changed file fails closed
    if os.geteuid() != 0:
        wt = repo()
        base = commit(wt, "a.txt", "1\n", "base")
        p = os.path.join(wt, "new.txt")
        with open(p, "w") as f:
            f.write("x\n")
        os.chmod(p, 0)
        r = run(sh, wt, base)
        os.chmod(p, 0o644)
        check(f"{tag}: unreadable file exits 2 with no hash", r.returncode == 2 and not r.stdout.strip(),
              f"exit {r.returncode}, out {r.stdout.strip()}")
    # 4. stable: same code before and after commit (the documented property)
    wt = repo()
    base = commit(wt, "a.txt", "1\n", "base")
    with open(os.path.join(wt, "a.txt"), "w") as f:
        f.write("2\n")
    before = run(sh, wt, base).stdout
    git(wt, "commit", "-qam", "c")
    after = run(sh, wt, base).stdout
    check(f"{tag}: same code before and after commit gives the same hash", before == after and len(before.strip()) == 64)

    # 5. a symlink is its target bytes, all of them: two targets that differ only by a trailing
    # newline are two git objects, so two code states
    wt = repo()
    base = commit(wt, "a.txt", "1\n", "base")
    os.symlink("target", os.path.join(wt, "link"))
    plain = run(sh, wt, base).stdout
    os.remove(os.path.join(wt, "link"))
    os.symlink("target\n", os.path.join(wt, "link"))
    newline = run(sh, wt, base).stdout
    check(f"{tag}: link targets that differ by a trailing newline give different hashes",
          plain.strip() and newline.strip() and plain != newline, f"{plain.strip()} vs {newline.strip()}")
    git(wt, "add", "link")
    git(wt, "commit", "-qm", "link")
    check(f"{tag}: the link with a newline hashes the same after commit", run(sh, wt, base).stdout == newline)

    # 6. a submodule is what runs from it: its HEAD and, when its tree is dirty, the edits inside it
    sub = repo()
    commit(sub, "lib.sh", "echo 1\n", "lib")
    wt = repo()
    base = commit(wt, "a.txt", "1\n", "base")
    subprocess.run(["git", "-C", wt, "-c", "protocol.file.allow=always", "submodule", "add", "-q", sub, "vendor"],
                   check=True, capture_output=True)
    clean = run(sh, wt, base).stdout
    with open(os.path.join(wt, "vendor", "lib.sh"), "w") as f:
        f.write("echo 2\n")
    dirty = run(sh, wt, base).stdout
    check(f"{tag}: an edit inside a submodule with the same HEAD gives another hash",
          clean.strip() and dirty.strip() and clean != dirty, f"{clean.strip()} vs {dirty.strip()}")
    with open(os.path.join(wt, "vendor", "new.sh"), "w") as f:
        f.write("echo 3\n")
    check(f"{tag}: a new file inside a submodule gives another hash", run(sh, wt, base).stdout not in (dirty, ""))

    # 7. no setting the branch or the clone controls hides a submodule: `ignore = all` in .gitmodules,
    # submodule.<name>.ignore and diff.ignoreSubmodules in the local config
    for how in ("gitmodules", "submodule-config", "diff-config"):
        sub = repo()
        commit(sub, "lib.sh", "echo 1\n", "lib")
        wt = repo()
        base = commit(wt, "a.txt", "1\n", "base")
        subprocess.run(["git", "-C", wt, "-c", "protocol.file.allow=always", "submodule", "add", "-q", sub, "vendor"],
                       check=True, capture_output=True)
        git(wt, "commit", "-qm", "sub")
        if how == "gitmodules":
            with open(os.path.join(wt, ".gitmodules"), "a") as f:
                f.write("\tignore = all\n")
        elif how == "submodule-config":
            git(wt, "config", "submodule.vendor.ignore", "all")
        else:
            git(wt, "config", "diff.ignoreSubmodules", "all")
        reviewed = run(sh, wt, base).stdout
        with open(os.path.join(wt, "vendor", "lib.sh"), "w") as f:
            f.write("echo 2\n")
        edited = run(sh, wt, base).stdout
        check(f"{tag}: {how} ignore=all: an edit inside the submodule gives another hash",
              reviewed.strip() and edited.strip() and reviewed != edited, f"{reviewed.strip()} vs {edited.strip()}")
        git(os.path.join(wt, "vendor"), "commit", "-qam", "v2")
        moved = run(sh, wt, base).stdout
        check(f"{tag}: {how} ignore=all: a new submodule HEAD gives another hash",
              moved.strip() and moved not in (reviewed, edited), f"{moved.strip()}")

    # 8. a submodule that is not initialized (`git worktree add` leaves it empty) is its gitlink of the
    # index: never the superproject HEAD that `git -C <empty dir>` answers, never a recursion
    sub = repo()
    commit(sub, "lib.sh", "echo 1\n", "lib")
    app = repo()
    commit(app, "a.txt", "1\n", "a")
    subprocess.run(["git", "-C", app, "-c", "protocol.file.allow=always", "submodule", "add", "-q", sub, "lib"],
                   check=True, capture_output=True)
    git(app, "commit", "-qm", "sub")
    base = git(app, "rev-parse", "HEAD")
    wt = tempfile.mkdtemp(prefix="diff-hash-wt-")
    os.rmdir(wt)
    git(app, "worktree", "add", "-q", wt, "-b", "task")
    with open(os.path.join(wt, "b.txt"), "w") as f:
        f.write("task\n")
    before = run(sh, wt, base)
    git(wt, "add", "b.txt")
    git(wt, "commit", "-qm", "task")
    after = run(sh, wt, base)
    git(wt, "commit", "-q", "--allow-empty", "-m", "empty")
    empty = run(sh, wt, base)
    check(f"{tag}: uninitialized submodule: same code before and after commit gives the same hash",
          before.returncode == 0 and before.stdout.strip() and before.stdout == after.stdout == empty.stdout
          and "level" not in before.stderr + after.stderr,
          f"{before.stdout.strip()} / {after.stdout.strip()} / {empty.stdout.strip()} {after.stderr[-200:]}")

    # 9. the same commit with the submodule clean at its gitlink gives one hash whether the submodule is
    # initialized (the author's checkout) or not (a fresh `git worktree add` of the reviewer or of ship):
    # the code is the same, so the review record holds in both
    task_head = git(wt, "rev-parse", "HEAD")
    wt2 = tempfile.mkdtemp(prefix="diff-hash-wt2-")
    os.rmdir(wt2)
    git(app, "worktree", "add", "-q", "--detach", wt2, task_head)
    subprocess.run(["git", "-C", wt, "-c", "protocol.file.allow=always", "submodule", "update", "-q", "--init"],
                   check=True, capture_output=True)
    inited = run(sh, wt, base)
    fresh = run(sh, wt2, base)
    check(f"{tag}: submodule clean at its gitlink: initialized and not initialized give the same hash",
          inited.returncode == 0 and inited.stdout.strip() and inited.stdout == fresh.stdout,
          f"{inited.stdout.strip()} vs {fresh.stdout.strip()} {inited.stderr[-200:]}")
    with open(os.path.join(wt, "lib", "lib.sh"), "w") as f:
        f.write("echo edited\n")
    edited = run(sh, wt, base)
    check(f"{tag}: an edit inside the initialized submodule still gives another hash",
          edited.returncode == 0 and edited.stdout.strip() and edited.stdout != fresh.stdout, edited.stdout.strip())

sys.exit(1 if fails else 0)
