#!/usr/bin/env python3
"""A delivery outside git (folder or zip) as a throwaway repository with two commits, for the review scripts.

Usage: snapshot_repo.py <before> <after> <out> [--max-mb 500]
  <before>, <after>  a folder or a zip; <before> is `-` when nothing was delivered before
  <out>              a new folder: branch `before` holds the first commit, `after` (checked out) the second

Prints the SHA-256 of what was delivered (a zip: of the file; a folder: of its list of files, with the command
that repeats it) and the commands of the review on <out>. Every byte is committed as delivered: ignored files too,
and no attribute of the delivery converts a file or hides its diff.

The delivery is untrusted data. It is refused whole, before anything is written, when an entry leaves the folder,
is a link, a device or a `.git`, repeats a name, has a control character or a password, does not match its
checksum, or passes 20000 files or --max-mb unpacked. Files are written with mode 0644: a mode is told, never kept.
Exit 0 ready; 1 delivery refused; 2 usage error.
"""
import argparse
import hashlib
import os
import re
import shlex
import stat
import subprocess
import sys
import zipfile
import zlib

class Once(argparse.Action):
    """An option given twice is a usage error, never a silent "the last one wins"."""

    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, "_seen_" + self.dest, False):
            parser.error(f"{option_string} given more than once; pass one value")
        if isinstance(values, float) and (values != values or values in (float("inf"), float("-inf"))):
            parser.error(f"{option_string} must be a finite number, got {values}")
        setattr(namespace, "_seen_" + self.dest, True)
        setattr(namespace, self.dest, values)


class OnceParser(argparse.ArgumentParser):
    """ArgumentParser whose value options (action store) each accept one occurrence."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, allow_abbrev=False, **kwargs)
        self.register("action", None, Once)
        self.register("action", "store", Once)


MAX_FILES = 20000
WHO = "snapshot <snapshot@example.invalid> 946684800 +0000"  # fixed: the same delivery gives the same commits
RAW = "* !diff !merge -text -filter -ident -working-tree-encoding\n"  # over any .gitattributes of the delivery


class Refused(Exception):
    """The delivery has an entry that a review must not unpack."""


def fault(name):
    """Why this name cannot be written under a folder, or an empty string."""
    parts = name.split("/")
    if re.search(r"[\x00-\x1f\x7f]", name):
        return "control character in the name"
    if name.startswith("/") or re.match(r"[A-Za-z]:", name):
        return "absolute path"
    if any(p in ("", ".", "..") for p in parts):
        return "path that leaves the folder"
    if any(re.fullmatch(r"\.git[. ]*", p, re.I) or re.match(r"git~\d", p, re.I) for p in parts):
        return "git folder: its hooks and settings would run; review that repository directly"
    return ""


def from_zip(path, limit):
    """name -> (bytes, mode told) of a zip; every entry is checked before the first one is read."""
    faults, names, size = [], [], 0
    with zipfile.ZipFile(path) as z:
        entries = z.infolist()
        for e in entries:
            name = e.orig_filename.replace("\\", "/")
            kind = stat.S_IFMT(e.external_attr >> 16)
            folder = name.endswith("/")
            why = fault(name[:-1] if folder else name)
            if kind not in (0, stat.S_IFREG, stat.S_IFDIR):
                why = why or "link or device"
            if e.flag_bits & 0x1:
                why = why or "protected by a password"
            if why:
                faults.append(f"{name!r}: {why}")
            size += e.file_size
            names.append((name, e, folder))
        judge([n for n, _, folder in names if not folder], size, faults, limit)
        try:
            return {n: (z.read(e), stat.S_IMODE(e.external_attr >> 16)) for n, e, folder in names if not folder}
        except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError) as err:
            raise Refused(f"cannot be read whole: {err}")


def from_folder(path, limit):
    """name -> (bytes, mode told) of a folder; a link is never followed."""
    faults, found, size = [], [], 0
    for top, folders, files in os.walk(path, onerror=stop):
        for name in folders + files:
            full = os.path.join(top, name)
            rel = os.path.relpath(full, path)
            at = os.lstat(full)
            why = fault(rel)
            if not (stat.S_ISREG(at.st_mode) or stat.S_ISDIR(at.st_mode)):
                why = why or "link or device"
            if why:
                faults.append(f"{rel!r}: {why}")
            elif stat.S_ISREG(at.st_mode):
                found.append((rel, full, stat.S_IMODE(at.st_mode)))
                size += at.st_size
    judge([rel for rel, _, _ in found], size, faults, limit)
    out = {}
    for rel, full, mode in found:
        with open(full, "rb") as f:
            out[rel] = (f.read(), mode)
    return out


def stop(error):
    raise error


def judge(names, size, faults, limit):
    folders = {n[:i] for n in names for i, c in enumerate(n) if c == "/"}
    seen = set()
    for n in names:
        if n in seen or n in folders:
            faults.append(f"{n!r}: the same name twice, or a file and a folder")
        seen.add(n)
    if len(names) > MAX_FILES:
        faults.append(f"{len(names)} files, more than {MAX_FILES}")
    if size > limit:
        faults.append(f"{size >> 20} MB unpacked, more than {limit >> 20} MB (--max-mb)")
    if faults:
        raise Refused("\n".join(faults[:20] + [f"and {len(faults) - 20} more"] * (len(faults) > 20)))


def unpack(path, limit):
    try:
        return from_folder(path, limit) if os.path.isdir(path) else from_zip(path, limit)
    except Refused as e:
        raise Refused(f"{path}\n{e}")


def read(path, limit):
    """(files, the line with the SHA-256 of what was delivered) of a folder or a zip."""
    if path == "-":
        return {}, ""
    files = unpack(path, limit)
    if os.path.isdir(path):
        listed = "".join(f"{hashlib.sha256(files[n][0]).hexdigest()}  ./{n}\n" for n in sorted(files, key=os.fsencode))
        return files, (f"sha256 {hashlib.sha256(os.fsencode(listed)).hexdigest()}  {path} (list of {len(files)} files)\nrepeat: "
                       f"cd {shlex.quote(os.path.abspath(path))} && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 -r sha256sum | sha256sum")
    with open(path, "rb") as f:
        return files, f"sha256 {hashlib.file_digest(f, 'sha256').hexdigest()}  {path}"


def git(out, *args, stdin=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", LC_ALL="C")
    r = subprocess.run(["git", "-C", out, *args], capture_output=True, input=stdin, env=env)
    if r.returncode != 0:
        raise OSError(f"git {args[0]}: {r.stderr.decode('utf-8', 'replace').strip()}")
    return r.stdout


def commit(out, files, branch, parent):
    """One commit from the bytes themselves: no `git add`, so no ignore rule, filter or hook has a say."""
    git(out, "read-tree", "--empty")
    index = b"".join(b"100644 %s\t%s\0" % (git(out, "hash-object", "-w", "--stdin", stdin=data).strip(), os.fsencode(n))
                     for n, (data, _) in files.items())
    git(out, "update-index", "-z", "--index-info", stdin=index)
    tree = git(out, "write-tree").decode().strip()
    text = f"tree {tree}\n" + (f"parent {parent}\n" if parent else "") + f"author {WHO}\ncommitter {WHO}\n\nchore: {branch}\n"
    sha = git(out, "hash-object", "-t", "commit", "-w", "--stdin", stdin=text.encode()).decode().strip()
    git(out, "update-ref", f"refs/heads/{branch}", sha)
    return sha


def check_place(out, *given):
    if os.path.lexists(out):
        raise ValueError(f"{out} exists: give a new folder, nothing is overwritten")
    for path in map(os.path.realpath, (g for g in given if os.path.isdir(g))):
        if os.path.commonpath([os.path.realpath(out), path]) == path:
            raise ValueError(f"{out} is inside {path}: the snapshot would be part of the delivery")


def build(out, old, new):
    """The repository of two commits, with the second one checked out."""
    if {n: d for n, (d, _) in old.items()} == {n: d for n, (d, _) in new.items()}:
        raise ValueError("before and after are the same files: there is nothing to review")
    os.makedirs(out)
    git(out, "init", "-q", "-b", "after")
    for key, value in (("core.autocrlf", "false"), ("core.hooksPath", os.devnull), ("core.fsmonitor", "false")):
        git(out, "config", key, value)
    with open(os.path.join(out, ".git", "info", "attributes"), "w", encoding="ascii") as f:
        f.write(RAW)
    commit(out, new, "after", commit(out, old, "before", ""))
    for name, (data, _) in new.items():
        full = os.path.join(out, name)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(os.open(full, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644), "wb") as f:
            f.write(data)
    git(out, "update-index", "-q", "--refresh")


def main(argv=None):
    p = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("before", "after", "out"):
        p.add_argument(name)
    p.add_argument("--max-mb", type=int, default=500)
    a = p.parse_args(argv)
    out = os.path.realpath(a.out)
    try:
        check_place(a.out, a.before, a.after)
        (old, old_sha), (new, new_sha) = (read(given, a.max_mb << 20) for given in (a.before, a.after))
        build(out, old, new)
    except Refused as e:
        print(f"delivery refused: {e}")
        return 1
    except (ValueError, OSError, zipfile.BadZipFile) as e:
        print(f"snapshot_repo: {e}", file=sys.stderr)
        return 2
    for label, sha in (("before", old_sha), ("after", new_sha)):
        if sha:
            print(f"{label}: {sha}")
    for name, (_, mode) in new.items():
        if mode & 0o7111:
            print(f"mode {mode:04o} of {name!r} was not kept: ask why it runs")
    print(f'review with --repo {shlex.quote(out)} --base before (review_packet.sh {shlex.quote(out)} before <packet>)')
    return 0


if __name__ == "__main__":
    sys.exit(main())
