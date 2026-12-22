#!/usr/bin/env python3
"""How many reviewers an R3 diff needs: one that covers the three seats (compact) or three.

Usage: review_seats.py --repo WORKTREE --base REF [--head REF]

Compact needs both, measured on the commits since the merge base:
  * at most 60 logic lines, added plus removed. Not logic: a blank line, a line of brackets, a whole-line
    comment of that language, and the files that are not product code (tests, prose, lockfiles, `generated` of
    .agent/risk-paths.json at the base). A moved file counts its edits. Prose an agent obeys (AGENTS.md,
    SKILL.md, prompts/) is code here. What the script cannot tell apart counts.
  * no logic line (added or removed) about money, login, permission, a secret, stored data or a third-party
    action in CI (a line that calls it, or that downloads or installs a program there), and no path that fast-lane/scripts/risk_scan.py reads as one of them. A CI or infra folder
    alone blocks nothing. Words decide, so a false alarm costs two reviewers; the way out is three seats.
Prints the count, the files left out, one `blocks compact: <path>:<line>: <effect>` per reason (never the
text of the line: it may hold a secret) and the seats. review_record.py runs the same count at R3.
Exit 0 compact; 1 three seats; 2 not measured (uncommitted work, empty diff, bad ref): three seats.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import unicodedata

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


LIMIT = 60
SEATS = 3  # Spec, Guard, Security
TEST = re.compile(r"(^|/)(tests?|__tests__)/|(^|/)test_[^/]*\.py$|_test\.(py|go)$|\.(test|spec)\.[^/]+$|Tests\.cs$", re.I)
PROSE = re.compile(r"\.(md|mdx|rst)$|(^|/)LICENSE[^/]*$", re.I)
OBEYED = re.compile(r"(^|/)(CLAUDE|AGENTS|GEMINI|SKILL)(\.\w+)*\.md$|(^|/)(prompts|skills|\.claude|\.agents?|\.codex|\.cursor|\.gemini|\.github)/", re.I)
LOCK = re.compile(r"(^|/)(package-lock\.json|yarn\.lock|pnpm-lock\.yaml|poetry\.lock|uv\.lock|Pipfile\.lock|Cargo\.lock|go\.sum"
                  r"|Gemfile\.lock|packages\.lock\.json)$", re.I)
CI = re.compile(r"^\.github/(workflows|actions)/|(^|/)action\.ya?ml$|\.gitlab-ci|(^|/)Jenkinsfile|azure-pipelines|(^|/)\.circleci/"
                r"|bitbucket-pipelines|(^|/)\.drone\.ya?ml$|(^|/)\.buildkite/")
HASH = set("py pyi sh bash zsh rb pl r yaml yml toml tf hcl ex exs mk ps1 conf properties env dockerfile makefile".split())
SLASH = set("js jsx ts tsx mjs cjs mts cts cs rs go java kt kts swift c h cc cpp hpp scala dart php proto scss less gradle".split())
DASH = {"sql", "lua"}
NO_WORDS = re.compile(r"[\s{}()\[\];,]*")


def words(text):
    """`_` is a space between two words; a final s is optional."""
    return re.compile(r"\b(?:" + "|".join(text.split()).replace("_", " ") + r")s?\b")


# searched in the words of a line, in lower case and split at camelCase and snake_case
EFFECTS = (
    ("money", words("price priced pricing cost amount refund refunded charge charged pay paid payable payment payout bill billed"
                    " billing invoice currency currencie cent balance tax taxe taxable discount wallet checkout subscription credit"
                    " debit fee coupon commission salary salarie payroll money pix preco saldo reembolso estorno cobrar cobranca"
                    " pagar pago pagamento fatura boleto imposto juro multa desconto comissao centavo moeda dinheiro fiscal assinatura")),
    ("login", words("login logout log_in log_out signin signout signup sign_in sign_out sign_up password passwd pwd senha auth authn"
                    " authenticate authenticated authenticator authentication autenticar autenticacao oauth oidc saml sso jwt"
                    " session sessao cookie csrf mfa otp totp bearer credential credencial credenciai token passkey")),
    ("permission", words("permission permissao permissoe permit permitted deny denied role acl rbac policy policie authorize"
                         " authorized authorization autorizar autorizado autorizacao authz unauthorized forbidden access_control"
                         " acesso scope tenant tenancy grant revoke admin sudo privilege privilegio impersonate allowlist denylist"
                         " whitelist blacklist guard chmod chown pull_request_target workflow_run")),
    ("secret", words("secret segredo vault apikey api_key private_key access_key signing_key master_key encrypt encryption decrypt"
                     " decryption criptografar criptografia cipher hmac salt nonce crypto kms keystore certificate certificado"
                     " signature signing")),
    ("stored data", words("alter_table create_(table|index|unique|schema) drop_(table|column|index|schema|database|constraint|view"
                          "|collection|type) truncate_table delete_from insert_into update_\\w+_set migration migrate migracao"
                          " backfill add_column rename_column rename_to delete_many update_many bulk_write delete_all purge")),
)
THIRD_PARTY = re.compile(r"\buses:\s*[\"']?(?!\.{1,2}/)\S|docker://|\b(image|container|remote|orbs?):|\b(curl|wget|npx|bunx|pipx|uvx)\b"
                         r"|\b(pip3?|npm|pnpm|yarn|go|cargo|gem|brew|apt|apt-get|apk|dotnet)\s+(\S+\s+)*?(install|add|ci|i|get|dlx)\b"
                         r"|\bdocker\s+(run|pull)\b")
SIGNALS = {"T3": "stored data", "T4": "login, permission or secret", "T5": "money", "T6": "personal data", "T13": "stored data"}


def git(repo, *args):
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", LC_ALL="C")
    r = subprocess.run(["git", "-C", repo, "-c", "core.quotepath=off", *args], capture_output=True, env=env)
    if r.returncode != 0:
        err = r.stderr.decode("utf-8", "replace").strip().splitlines()
        raise ValueError(f"git {args[0]} failed: {err[-1] if err else 'unknown error'}")
    return r.stdout.decode("utf-8", "surrogateescape")


def paths(repo, *args):
    return [p for p in git(repo, *args, "-z").split("\0") if p]


def generated(repo, base, merge_base, head):
    """Changed files that the base declares as generated (.agent/risk-paths.json)."""
    if not git(repo, "ls-tree", base, "--", ".agent/risk-paths.json"):
        return set()
    config = json.loads(git(repo, "show", f"{base}:.agent/risk-paths.json"))
    globs = config.get("generated", []) if isinstance(config, dict) else []
    return set(paths(repo, "diff", "--name-only", merge_base, head, "--", *[f":(glob,icase){g}" for g in globs])) if globs else set()


def kind(path):
    if TEST.search(path):
        return "test"
    if PROSE.search(path) and not OBEYED.search(path):
        return "prose"
    return "lockfile" if LOCK.search(path) else ""


def changed_runs(repo, merge_base, head, path, old):
    """(sign, first line number, texts) of each run of changed lines; None for a binary or a submodule."""
    diff = git(repo, "diff", "--no-ext-diff", "--no-textconv", "--no-color", "-U0", "-M", merge_base, head, "--",
               *{f":(literal){path}", f":(literal){old}"})
    if re.search(r"^Binary files |^[+-]Subproject commit ", diff, re.M):
        return None
    runs = []
    for hunk in re.split(r"^(?=@@ -)", diff, flags=re.M)[1:]:
        top, body = hunk.split("\n", 1)
        a, b = (int(x) for x in re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)", top).groups())
        texts = body.split("\n")
        for sign, start in (("-", a), ("+", b)):
            runs.append((sign, start, [t[1:] for t in texts if t[:1] == sign]))
    return runs


def idle(ext, s):
    """True for a line with no logic: blank, brackets alone, or a whole-line comment of that language."""
    comment = {**dict.fromkeys(HASH, r"#(?!!).*"), **dict.fromkeys(DASH, r"--(\s.*)?"),
               **dict.fromkeys(SLASH, r"//.*|/\*((?!\*/).)*\*/")}.get(ext)
    return bool(NO_WORDS.fullmatch(s) or comment and re.fullmatch(comment, s))


def comment_block(texts):
    """Positions of the lines of each /* */ that this run opens. A lone `* x` may be a product: it is not one."""
    inside, found = False, set()
    for i, s in enumerate(t.strip() for t in texts):
        goes_on = inside and s.startswith("*") and s.find("*/") in (-1, len(s) - 2)
        inside = "*/" not in s and (goes_on or s.startswith("/*"))
        if goes_on or inside:
            found.add(i)
    return found


def logic(path, runs):
    """(sign, line number, text) of each logic line."""
    name = path.rsplit("/", 1)[-1].lower()
    ext = "dockerfile" if name.startswith("dockerfile") else name.rsplit(".", 1)[-1]
    for sign, start, texts in runs:
        hidden = comment_block(texts) if ext in SLASH else set()
        for i, text in enumerate(texts):
            if i not in hidden and not idle(ext, text.strip()):
                yield sign, start + i, text


def effects(path, text):
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    said = " ".join(re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+", plain)).lower()
    found = [name for name, rx in EFFECTS if rx.search(said)]
    if CI.search(path) and THIRD_PARTY.search(text):
        found.append("third-party code in CI")
    return found


def scan(repo, base, head):
    """Reasons that fast-lane's router gives by path or by a destructive statement."""
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "fast-lane", "scripts", "risk_scan.py")
    if not os.path.isfile(script):
        return ["the paths were not judged: fast-lane/scripts/risk_scan.py is not beside this skill"]
    r = subprocess.run([sys.executable, "-I", script, "--repo", repo, "--base", base, "--head", head],
                       capture_output=True, text=True)
    try:
        out = json.loads(r.stdout)
        if r.returncode == 2 or "signals" not in out:
            raise ValueError(out.get("error", "no signals"))
    except ValueError as e:
        return [f"the paths were not judged: risk_scan.py: {e}"]
    found = [f"{re.split('[:;] confirm', s['evidence'])[0]}: {SIGNALS[s['trigger']]} (risk_scan {s['trigger']})"
             for s in out["signals"] if s["trigger"] in SIGNALS]
    return found + ([f"risk_scan.py is incomplete: {w}" for w in out["warnings"]] if out["incomplete"] else [])


def changed_files(repo, merge_base, head):
    """(path, its path at the base) of each changed file; they differ only when the file moved."""
    raw = iter(git(repo, "diff", "--name-status", "-M", "-z", merge_base, head).split("\0")[:-1])
    files = []
    for status in raw:
        old = next(raw)
        files.append((next(raw) if status[0] in "RC" else old, old))
    return files


def read_file(repo, merge_base, head, path, old):
    """(logic lines, reasons that block the compact form) of one product file."""
    runs = changed_runs(repo, merge_base, head, path, old)
    if runs is None:
        return 0, [f"{path}: binary or submodule, its change cannot be counted"]
    found = list(logic(path, runs))
    return len(found), [f"{path}:{n}{' (removed)' if sign == '-' else ''}: {e}" for sign, n, text in found for e in effects(path, text)]


def measure(repo, base, head="HEAD"):
    """{lines, files, left_out, blocks}; ValueError when there is nothing to count or the tree is not committed."""
    if git(repo, "status", "--porcelain", "--untracked-files=normal", "--ignore-submodules=none"):
        raise ValueError("uncommitted work in the tree: commit it locally (no push), then count")
    merge_base = git(repo, "merge-base", base, head).strip()
    files = changed_files(repo, merge_base, head)
    if not files:
        raise ValueError("empty diff: nothing committed between the merge base and the head")
    made = generated(repo, base, merge_base, head)
    counted, left_out, blocks = {}, [], []
    for path, old in files:
        why = "generated" if path in made else kind(path)
        if why:
            left_out.append(f"{path} ({why})")
            continue
        counted[path], reasons = read_file(repo, merge_base, head, path, old)
        blocks += reasons
    total = sum(counted.values())
    if total > LIMIT:
        blocks.insert(0, f"{total} logic lines, more than {LIMIT}")
    return {"lines": total, "files": counted, "left_out": left_out, "blocks": blocks + scan(repo, base, head)}


def compact(m):
    """The reason to write in the record when one reviewer may cover the three seats, else an empty string."""
    return "" if m["blocks"] else (f"compact: {m['lines']} logic lines, at most {LIMIT}; no money, login, permission, secret, "
                                   "stored data or third-party CI code")


def shown(blocks, most=20):
    """The reasons to print: the first ones, and how many are left."""
    return [f"blocks compact: {b}" for b in blocks[:most]] + ([f"and {len(blocks) - most} more"] if len(blocks) > most else [])


def main(argv=None):
    p = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--repo", required=True)
    p.add_argument("--base", required=True)
    p.add_argument("--head", default="HEAD")
    a = p.parse_args(argv)
    try:
        m = measure(a.repo, a.base, a.head)
    except (ValueError, OSError) as e:
        print(f"review_seats: not measured, so {SEATS} seats: {e}", file=sys.stderr)
        return 2
    print(f"{m['lines']} logic lines (limit {LIMIT}): " + (", ".join(f"{f} {n}" for f, n in m["files"].items()) or "none"))
    if m["left_out"]:
        print("not counted, still read: " + ", ".join(m["left_out"]))
    why = compact(m)
    print("\n".join(shown(m["blocks"]) + [f"seats: 1 ({why})" if why else f"seats: {SEATS} (Spec, Guard, Security)"]))
    return 0 if why else 1


if __name__ == "__main__":
    sys.exit(main())
