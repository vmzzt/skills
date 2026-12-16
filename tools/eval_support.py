"""Input, output and judge configuration shared by the two eval runners."""
import argparse
import contextlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import unicodedata
import uuid


class InputError(ValueError):
    pass


class Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        seen = getattr(namespace, "_seen_options", set())
        if self.dest in seen:
            parser.error(f"{option_string} given more than once")
        seen.add(self.dest)
        namespace._seen_options = seen
        setattr(namespace, self.dest, values if self.nargs != 0 else True)


class OnceFlag(Once):
    def __init__(self, option_strings, dest, **kwargs):
        super().__init__(option_strings, dest, nargs=0, **kwargs)


class OnceParser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, add_help=False, allow_abbrev=False, **kwargs)
        for action in (None, "store"):
            self.register("action", action, Once)
        self.register("action", "store_true", OnceFlag)
        self.add_argument("-h", "--help", action="store_true", help="show this help message and exit")

    def parse_args(self, args=None, namespace=None):
        parsed = super().parse_args(args, namespace)
        if "help" in getattr(parsed, "_seen_options", ()):
            self.print_help()
            self.exit()
        return parsed


@contextlib.contextmanager
def directory(path, create=False):
    """Walk the absolute path using directory descriptors, without following links."""
    parts = Path(os.path.abspath(path)).parts
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(parts[0], flags)
    try:
        for part in parts[1:]:
            if create:
                try:
                    os.mkdir(part, mode=0o700, dir_fd=fd)
                except FileExistsError:
                    pass
            next_fd = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        yield fd
    except OSError as e:
        if isinstance(e, FileNotFoundError):
            raise
        raise InputError(f"{path}: cannot access ({e.strerror}); directory symlink refused") from e
    finally:
        os.close(fd)


def regular(info, path):
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise InputError(f"{path}: expected a regular file without symlinks or hard links")


def read_bytes(path):
    p = Path(path)
    with directory(p.parent) as parent:
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        try:
            fd = os.open(p.name, flags, dir_fd=parent)
        except OSError as e:
            if isinstance(e, FileNotFoundError):
                raise
            raise InputError(f"{path}: cannot read ({e.strerror}); symlink refused") from e
        with os.fdopen(fd, "rb") as f:
            regular(os.fstat(f.fileno()), path)
            return f.read()


def read_text(path):
    return read_bytes(path).decode("utf-8").replace("\r\n", "\n")


def check_destination(path, parent):
    try:
        info = os.stat(Path(path).name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return
    regular(info, path)


def validate_output(path, create_parent=False):
    try:
        with directory(Path(path).parent, create=create_parent) as parent:
            check_destination(path, parent)
    except FileNotFoundError:
        if not create_parent:
            raise


def write_output(path, text):
    """Publish complete output by replacing a directory entry. Never write through a link."""
    p = Path(path)
    with directory(p.parent) as parent:
        check_destination(path, parent)
        name = f".eval-{uuid.uuid4().hex}"
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        fd = os.open(name, flags, 0o600, dir_fd=parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
            os.replace(name, p.name, src_dir_fd=parent, dst_dir_fd=parent)
        finally:
            try:
                os.unlink(name, dir_fd=parent)
            except FileNotFoundError:
                pass


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


ROLE_ROW = re.compile(r"^(mechanical|standard|strong|frontier):[ \t]+([\w.-]+)[ \t]*(?:#.*)?$")
ROLE_PATH = "install/roles.claude-code.yaml"


def read_roles(root, relative=ROLE_PATH):
    """Parse one snapshot and compare tracked policy to HEAD by content, bypassing index flags."""
    path = os.path.join(root, relative)
    try:
        raw = read_bytes(path)
    except FileNotFoundError:
        return {}
    text = raw.decode("utf-8").replace("\r\n", "\n")
    if any(unicodedata.category(c) in {"Cc", "Cf", "Zl", "Zp"} for c in text if c not in "\t\n"):
        raise InputError(f"{relative}: control character in role table")
    roles = {}
    for line in text.split("\n"):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = ROLE_ROW.fullmatch(line)
        if not match or match[1] in roles:
            raise InputError(f"{relative}: invalid or repeated role")
        roles[match[1]] = match[2]

    # Exported trees have no Git policy to compare. A repository root with Git metadata does.
    if os.path.lexists(os.path.join(root, ".git")):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        git = ["git", "--no-replace-objects", "-C", root]
        head = subprocess.run([*git, "ls-tree", "-z", "HEAD", "--", relative],
                              capture_output=True, env=env)
        if head.returncode:
            raise InputError(f"{relative}: cannot verify role table against HEAD")
        if head.stdout:
            mode, kind, oid = head.stdout.split(b"\t", 1)[0].split()
            if kind != b"blob" or mode not in (b"100644", b"100755"):
                raise InputError(f"{relative}: expected a regular file in HEAD")
            blob = subprocess.run([*git, "cat-file", "blob", oid.decode("ascii")],
                                  capture_output=True, env=env)
            if blob.returncode or blob.stdout.replace(b"\r\n", b"\n") != text.encode("utf-8"):
                raise InputError(f"{relative}: role table differs from HEAD")
    return roles


ENDPOINT = re.compile(
    r"^(ANTHROPIC_\w*BASE_URL|ANTHROPIC_(BEDROCK|VERTEX|FOUNDRY)_\w+|ANTHROPIC_UNIX_SOCKET"
    r"|CLAUDE_CODE_USE_\w+|CLAUDE_CODE_SKIP_\w*AUTH|CLAUDE_CODE_PROVIDER)$"
)
MANAGED_SETTINGS = (
    Path("/etc/claude-code/managed-settings.json"),
    Path("/Library/Application Support/ClaudeCode/managed-settings.json"),
)


def endpoint_override():
    keys = {k for k, v in os.environ.items() if v and ENDPOINT.fullmatch(k)}
    for base in MANAGED_SETTINGS:
        drop_ins = base.parent / "managed-settings.d"
        files = [base]
        if os.path.lexists(drop_ins):
            try:
                files.extend(sorted(drop_ins / f for f in os.listdir(drop_ins) if f.endswith(".json")))
            except OSError:
                raise InputError("managed settings folder unreadable; cannot verify judge endpoint") from None
        for path in files:
            try:
                with path.open(encoding="utf-8") as f:
                    data = json.load(f, object_pairs_hook=unique_object)
            except FileNotFoundError:
                if path == base and not os.path.lexists(path):
                    continue
                raise InputError("managed settings unavailable; cannot verify judge endpoint")
            except (OSError, ValueError):
                raise InputError("managed settings unreadable; cannot verify judge endpoint") from None
            if not isinstance(data, dict) or not isinstance(data.get("env", {}), dict):
                raise InputError("managed settings invalid; cannot verify judge endpoint")
            keys.update(k for k in data.get("env", {}) if ENDPOINT.fullmatch(k))
    if keys:
        raise InputError(f"judge endpoint override: {', '.join(sorted(keys))}")
