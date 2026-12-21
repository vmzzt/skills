#!/usr/bin/env python3
"""Summarize a Terraform or OpenTofu plan in JSON and flag what needs a human OK (deterministic).

Input: the machine-readable plan, produced from a saved plan file:
  terraform plan -out=tf.plan && terraform show -json tf.plan > plan.json
  tofu plan -out=tf.plan && tofu show -json tf.plan > plan.json

Prints counts per action (create, update, replace, delete, forget), drift found during refresh
(`resource_drift`) and one line per flag:
  destroy        delete or replace of a resource (data-store marks a store, a disk or a key)
  forget         resource removed from state without being destroyed (`removed` block)
  open-ingress   firewall or security group rule open to 0.0.0.0/0, ::/0, "*" or "Internet"
  open-egress    egress open to any address (information only, no exit 1; egress control is a
                 cloud-security decision)
  iam-wildcard   policy with Action "*" or "service:*", NotAction, or Resource "*" on a write
  iam-broad      primitive or owner role (roles/owner, roles/editor, Owner, Contributor) granted
  iam-change     any create, update or delete of an identity, role, policy or binding
  public         public access: public IP, public bucket or ACL, allUsers, public network access
  safety-net     an update that removes a safety net: force_destroy or skip_final_snapshot turned on;
                 deletion protection, versioning, backup, point-in-time recovery, key rotation,
                 encryption, audit or access logging, or TLS turned off or removed; a retention, backup
                 or key deletion window made shorter; HTTPS listener moved to HTTP; a new disk or store
                 created with encryption off; with --repo and --base, `prevent_destroy = true` removed
                 or set to false, in a .tf, .tofu, .tf.json or .tofu.json file (one that is not JSON is a
                 flag too), or a changed value of the variable or local its expression names
  override       with --repo and --base, an override file (override.tf, *_override.tf, and their
                 .tofu and .json forms) added, changed or deleted: Terraform merges it over the module;
                 or a .tofu file added or deleted beside a .tf of the same name: OpenTofu loads only the .tofu
  perimeter      a DNS record or zone, route, load balancer, forwarding rule, function URL, endpoint, WAF,
                 peering, internet or application gateway or CDN created, or updated in more than its tags;
                 a listener, a NAT, VPN, transit or API gateway and a security group with no open rule are
                 read by hand
Values are never printed: only resource addresses, attribute paths and the matched literal.

Without --repo and --base the summary prints `not covered: prevent_destroy` and exits 1. When the
.tf files did not change, it prints `note: ... no .tf file changed`. A prevent_destroy that is an
expression (OpenTofu) is a note: its variable is read in the files of the change, never in a -var of the
pipeline. A file deleted in the diff keeps its own path (a block moved to another file of the module is no flag; a block deleted with its file is).

Exit 0: no flag (open-egress alone is information) and every check ran; not a pass: a new store, a listener
or a public setting this list does not name is read by hand. Exit 1: at least one other
flag (the plan is R3 and needs the owner OK before apply), the plan has errors, or a check is not
covered. Exit 2: usage error (missing file, not a plan JSON: no `format_version` 1.x, no
`terraform_version` or `configuration`, no `resource_changes` nor `planned_values`, a change without
`actions` or with an action Terraform does not write, an update whose before equals its after or a
create with no after value, with nothing unknown until apply: the entry does not show the change).

Usage: plan_summary.py PLAN.json [--json] [--repo WT --base REV]
  --repo, --base  the worktree of the change and the base it is compared with: the script runs
             `git diff --text --no-textconv <base> -- '*.tf' '*.tofu'` itself (plus the untracked ones; no
             .gitattributes hides a hunk) and reads both sides of each changed .tf.json, since the plan JSON
             does not carry the lifecycle block; a removed prevent_destroy is read there, per file and
             resource address (an addition elsewhere never offsets a removal). A diff file is never
             taken: one from another revision would hide the removal. --tf-diff is exit 2.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter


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
        super().__init__(*args, **kwargs)
        self.register("action", None, Once)
        self.register("action", "store", Once)

OPEN_WORDS = {"*", "internet", "any"}
NET_TYPES = re.compile(r"security_group|firewall|network_security|network_acl|ingress|nsg", re.I)
ANY_ADDR = {"0.0.0.0/0", "::/0"}
SOURCE_KEY = re.compile(r"^source", re.I)
INFO = {"open-egress"}
IAM_TYPES = re.compile(r"iam|role|policy|binding|permission|service_account|identity|grant", re.I)
# an alarm or a scaling rule is named "policy" and grants nothing
NOT_IAM = re.compile(r"(alert|scaling)_?policy$", re.I)
PERIMETER = re.compile(r"(^|_)(route|route_table\w*|route53_(record|zone)|dns\w*|lb|alb|elb|forwarding_rule|function_url|"
                       r"vpc_endpoint|private_endpoint|waf\w*|web_acl|vpc_peering\w*|internet_gateway|"
                       r"application_gateway|frontdoor\w*|cloudfront_distribution|public_ip)$", re.I)
LABELS = {"tags", "tags_all", "labels", "effective_labels", "terraform_labels", "description"}
STORE_TYPES = re.compile(r"db|database|sql|bucket|storage|table|disk|volume|snapshot|kms|key_vault|"
                         r"crypto_key|backup|redis|cache|elasticsearch|opensearch|cosmos|dynamo|spanner|bigtable", re.I)
POLICY_KEYS = re.compile(r"policy|assume_role|statement", re.I)
BROAD_ROLES = {"roles/owner", "roles/editor", "owner", "contributor", "user access administrator",
               "arn:aws:iam::aws:policy/administratoraccess", "arn:aws:iam::aws:policy/poweruseraccess"}
PUBLIC_TRUE = re.compile(r"^(publicly_accessible|public_network_access_enabled|map_public_ip_on_launch|"
                         r"associate_public_ip_address|allow_blob_public_access|allow_nested_items_to_be_public|"
                         r"public_access_enabled|enable_public_ip)$")
PUBLIC_FALSE = re.compile(r"^(block_public_acls|block_public_policy|ignore_public_acls|restrict_public_buckets)$")
PUBLIC_MEMBERS = {"allusers", "allauthenticatedusers"}
# Safety nets: a boolean that must stay true, one that must stay false, retention numbers that must not
# shrink, blocks that must not disappear.
NET_ON = re.compile(r"^(deletion_protection(_enabled)?|purge_protection_enabled|termination_protection|"
                    r"disable_api_termination|enable_key_rotation|enable_logging|enable_log_file_validation|"
                    r"is_multi_region_trail|include_global_service_events|point_in_time_recovery_enabled|"
                    r"(storage_)?encrypted|encryption_enabled|enable_encryption|kms_encrypted|"
                    r"ssl_enforcement_enabled|require_ssl|https_only|enable_https_traffic_only|"
                    r"mfa_delete|object_lock_enabled|uniform_bucket_level_access|copy_tags_to_snapshot|"
                    r"backup_enabled|binary_log_enabled|versioning_enabled|soft_delete_enabled)$")
NET_ON_PATH = re.compile(r"(^|\.)(versioning|backup_configuration|backup|logging|access_logs?|audit_log|"
                         r"point_in_time_recovery|server_side_encryption\w*|encryption\w*|soft_delete\w*|"
                         r"blob_properties\.\w+|log_config)(\[\d+\])*\.(enabled|enable)$")
NET_OFF = re.compile(r"^(force_destroy|force_delete|skip_final_snapshot|delete_contents_on_destroy|"
                     r"delete_automated_backups|allow_force_delete|prevent_destroy_disabled)$")
NET_KEEP = re.compile(r"^(backup_retention_period|backup_retention_days|retention_in_days|retention_days|"
                      r"retention_period|deletion_window_in_days|soft_delete_retention_days|"
                      r"log_retention_days|transaction_log_retention_days|retention_period_in_days)$")
NET_BLOCKS = {"logging", "access_logs", "backup_configuration", "server_side_encryption_configuration",
              "point_in_time_recovery", "versioning", "versioning_configuration", "backup_policy", "backup",
              "kms_key_id", "kms_key_arn", "encryption_configuration", "log_config", "audit_log_config",
              "enabled_cloudwatch_logs_exports", "retention_policy", "object_lock_configuration"}
NET_CREATE_OFF = re.compile(r"^((storage_)?encrypted|encryption_enabled|enable_encryption)$")
TLS_ORDER = ["ssl3", "1.0", "1.1", "1.2", "1.3"]
READ_ONLY = re.compile(r":(get|list|describe|head)[a-z]*$|^[a-z0-9-]+:(get|list|describe)", re.I)


def die(msg):
    print(f"plan_summary: {msg}", file=sys.stderr)
    sys.exit(2)


def walk(value, path=""):
    """Yield (path, key, leaf) for every scalar leaf."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield from walk(v, f"{path}.{k}" if path else str(k))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from walk(v, f"{path}[{i}]")
    else:
        key = re.sub(r"\[\d+\]", "", path).rsplit(".", 1)[-1]
        yield path, key, value


def policy_findings(text):
    """Wildcards in an AWS-style policy document given as a JSON string."""
    try:
        doc = json.loads(text)
    except (TypeError, ValueError):
        return []
    stmts = doc.get("Statement", []) if isinstance(doc, dict) else []
    stmts = [stmts] if isinstance(stmts, dict) else stmts
    out = []
    for s in stmts:
        if not isinstance(s, dict) or s.get("Effect") != "Allow":
            continue
        acts = s.get("Action", [])
        acts = [acts] if isinstance(acts, str) else acts
        res = s.get("Resource", [])
        res = [res] if isinstance(res, str) else res
        if "NotAction" in s:
            out.append("Allow with NotAction")
        for a in acts:
            if a == "*" or a.endswith(":*"):
                out.append(f'Action "{a}"')
        if "*" in res and acts and not all(READ_ONLY.search(a) for a in acts):
            out.append('Resource "*" on a write action')
    return out


def tls_rank(v):
    """Order of a TLS version value (1.0, TLS1_2, TLSv1.2, VersionTLS12, SSLv3); None for anything else."""
    text = str(v).strip()
    if re.search(r"(?i)ssl\s*v?3", text):
        return 0
    m = re.search(r"(?:^|[A-Za-z])1[._]?([0-3])$", text)
    return TLS_ORDER.index(f"1.{m.group(1)}") if m else None


def safety_net(before, after, create):
    """Leaves and blocks where the change removes a safety net (see the safety-net flag)."""
    out = []
    old = {path: leaf for path, _, leaf in walk(before or {})}
    for path, key, leaf in walk(after or {}):
        was = old.get(path)
        if create:
            if NET_CREATE_OFF.match(key) and leaf is False:
                out.append(f"{path} = false on a new resource")
            continue
        if path not in old or was == leaf:
            continue
        if (NET_ON.match(key) or NET_ON_PATH.search(path)) and was is True and leaf is False:
            out.append(f"{path}: true -> false")
        elif NET_OFF.match(key) and leaf is True and was is not True:
            out.append(f"{path}: {str(was).lower()} -> true")
        elif NET_KEEP.match(key) and isinstance(was, (int, float)) and isinstance(leaf, (int, float)) and leaf < was:
            out.append(f"{path}: {was} -> {leaf}")
        elif re.search(r"(^|\.)(versioning\w*)(\[\d+\])*\.status$", path) and str(was).lower() == "enabled" \
                and str(leaf).lower() != "enabled":
            out.append(f"{path}: {was} -> {leaf}")
        elif key == "protocol" and str(was).upper() in ("HTTPS", "TLS", "SSL") and str(leaf).upper() in ("HTTP", "TCP"):
            out.append(f"{path}: {was} -> {leaf}")
        elif re.search(r"(min|minimum)_?(tls|ssl)_?version|ssl_policy|tls_policy", key, re.I):
            a, b = tls_rank(was), tls_rank(leaf)
            if (a is not None and b is not None and b < a) or (was and not leaf):
                out.append(f"{path}: {was} -> {leaf}")
    if not create and isinstance(before, dict) and isinstance(after, dict):
        for k in sorted(NET_BLOCKS):
            if before.get(k) not in (None, [], {}, "") and after.get(k) in (None, [], {}, ""):
                out.append(f"{k}: block removed")
    return out


ACTIONS = {"no-op", "create", "read", "update", "delete", "forget"}
# the line of its own or a one-line `lifecycle { prevent_destroy = ... }`; group 2 is the value as written
PREVENT = re.compile(r"^([+ -])\s*(?:lifecycle\s*\{\s*)?prevent_destroy\s*=\s*(.+)$")
RESOURCE = re.compile(r'^\s*resource\s+"([^"]+)"\s+"([^"]+)"')


OVERRIDE = re.compile(r"(^|_)override\.(tf|tofu)(\.json)?$")
HCL, JSON_CONF = ("*.tf", "*.tofu"), ("*.tf.json", "*.tofu.json")
REFERENCE = re.compile(r"\b(?:var|local)\.([A-Za-z_][\w-]*)")


def prevent_value(raw):
    """"true", "false" or the expression, from the text after `prevent_destroy =` or a JSON value."""
    if not isinstance(raw, str):
        return "true" if raw is True else "false"
    text = re.sub(r"\s*(#|//).*$", "", raw).strip()
    if text.count("}") > text.count("{"):   # the closing brace of a one-line lifecycle block
        text = text[:text.rindex("}")].strip()
    text = re.sub(r"\s+", " ", re.sub(r"^\$\{(.*)\}$", r"\1", re.sub(r'^"([^"]*)"$', r"\1", text))).strip()
    return text or "false"


def value_facts(name, path, text):
    """What a file says about the value of the variable or local `name`: its `variable` block and every
    assignment `name = ...` (module argument, local, tfvars), or the values under that key in JSON."""
    if not text:
        return []
    if path.endswith(".json"):
        def under(v):
            if isinstance(v, dict):
                for k, x in v.items():
                    if k == name:
                        yield json.dumps(x, sort_keys=True)
                    yield from under(x)
            elif isinstance(v, list):
                for x in v:
                    yield from under(x)
        try:
            return sorted(under(json.loads(text)))
        except ValueError:
            return [text]
    n = re.escape(name)
    starts = re.finditer(rf'variable\s+"{n}"\s*\{{|(?<![\w.-]){n}"?\s*[=:](?![=>])', text)
    return sorted(squash_lines(whole_value(text, m.start())) for m in starts)


# text whose brackets count for nothing: a heredoc, a quoted string, a comment
INERT = re.compile(r'<<-?\s*(\w+)[^\n]*\n.*?^\s*\1\b|"(?:\\.|[^"\\\n])*"|/\*.*?\*/|(?:#|//)[^\n]*', re.M | re.S)


def whole_value(text, start):
    """The text from `start` to the end of the line where every bracket opened since `start` is closed: a
    block with nested blocks, or a value written over several lines (map, list, parentheses)."""
    depth, i = 0, start
    while i < len(text):
        skip = INERT.match(text, i)
        if skip and skip.end() > i:
            i = skip.end()
            continue
        depth += (text[i] in "{[(") - (text[i] in "}])")
        if text[i] == "\n" and depth <= 0:
            break
        i += 1
    return text[start:i]


def squash_lines(text):
    return re.sub(r"\s+", " ", text).strip()


def json_prevent(data):
    """(resource address, prevent_destroy value) of a Terraform JSON configuration: resource -> type ->
    name -> body (object or list of objects) -> lifecycle (object or list) -> prevent_destroy."""
    out = []
    objs = lambda v: [x for x in (v if isinstance(v, list) else [v]) if isinstance(x, dict)]
    for res in objs(data.get("resource", {}) if isinstance(data, dict) else {}):
        for rtype, names in res.items():
            for named in objs(names):
                for name, bodies in named.items():
                    for body in objs(bodies):
                        for lc in objs(body.get("lifecycle", [])):
                            if "prevent_destroy" in lc:
                                out.append((f"{rtype}.{name}", lc["prevent_destroy"]))
    return out


def tf_diff_of(repo, base):
    """The unified diff of the .tf and .tofu files between `base` and the worktree, untracked .tf files included,
    read here from git (never from a file someone gives), plus the same lines written from the
    prevent_destroy values of each changed .tf.json file, a list of (path, detail) for a .tf.json that
    is not JSON, every changed Terraform path, the .tofu files that start or stop shadowing a .tf, and the
    expressions of prevent_destroy: (flags, notes). A git failure is exit 2."""
    def git(*args, ok=(0,)):
        try:
            r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, errors="replace")
        except OSError as e:
            die(f"git not runnable: {e.strerror}")
        if r.returncode not in ok:
            die(f"git {' '.join(args[:2])} failed in {repo}: {r.stderr.strip()[:200]}")
        return r.stdout
    git("rev-parse", "-q", "--verify", f"{base}^{{commit}}")
    # --text --no-textconv: a .gitattributes of the branch (`*.tf -diff`, a textconv driver) never turns
    # the hunk into "Binary files differ" or into converted text; the bytes are read as they are
    out = git("diff", "--no-renames", "--no-color", "--no-ext-diff", "--text", "--no-textconv", base, "--", *HCL)
    for f in git("ls-files", "--others", "--exclude-standard", "-z", "--", *HCL).split("\0"):
        if f:
            out += git("diff", "--no-index", "--no-color", "--no-ext-diff", "--text", "--no-textconv", "--",
                       "/dev/null", f, ok=(0, 1))
    # Terraform reads *.tf.json too: its prevent_destroy values become diff lines of the same form, so a
    # block moved between a .tf and a .tf.json of one module is no flag and a removal is
    def touched(*globs):
        found = git("diff", "--no-renames", "--name-only", "-z", base, "--", *globs).split("\0")
        found += git("ls-files", "--others", "--exclude-standard", "-z", "--", *globs).split("\0")
        return sorted({n for n in found if n})

    def both_sides(f):
        """(text in the base, text in the worktree); None where the file does not exist."""
        in_base = subprocess.run(["git", "-C", repo, "cat-file", "-e", f"{base}:{f}"], capture_output=True).returncode == 0
        here = os.path.join(repo, f)
        return (git("show", f"{base}:{f}") if in_base else None,
                open(here, encoding="utf-8", errors="replace").read() if os.path.isfile(here) else None)
    changed = touched(*HCL, *JSON_CONF)
    shadows = []
    for f in changed:
        twin = re.sub(r"\.tofu(\.json)?$", r".tf\1", f)
        if twin != f and os.path.isfile(os.path.join(repo, twin)) and None in both_sides(f):
            shadows.append((f, twin))
    broken = []
    for f in (n for n in changed if n.endswith(".json")):
        sides = []
        for text in both_sides(f):
            try:
                sides.append(json_prevent(json.loads(text)) if text is not None else [])
            except ValueError:
                broken.append((f, "not JSON; Terraform and OpenTofu read it, so read the lifecycle by hand"))
                sides = None
                break
        if sides is None:
            continue
        old, new = sides
        lines = [f"--- a/{f}", f"+++ b/{f}"]
        old_false = {a for a, v in old if prevent_value(v) == "false"}
        for sign, side in (("-", old), ("+", new)):
            for a, v in side:
                v = prevent_value(v)
                if v != "false" or (sign == "+" and a not in old_false):
                    lines += [f' resource "{a.split(".")[0]}" "{a.split(".", 1)[1]}" {{', f"{sign}  prevent_destroy = {v}"]
        if len(lines) > 2:
            out += "\n".join(lines) + "\n"
    # an expression (OpenTofu) follows a variable or a local: a changed value drops the protection with no
    # changed prevent_destroy line, so every changed file is read for the names the expressions use
    def expressions(f, text):
        if f.endswith(".json"):
            try:
                found = [prevent_value(v) for _, v in json_prevent(json.loads(text))]
            except ValueError:
                return []
        else:
            found, at = [], 0
            for line in text.splitlines(keepends=True):
                m = PREVENT.match(" " + line.rstrip())
                if m and prevent_value(m.group(2)) in ("true", "false"):
                    found.append(prevent_value(m.group(2)))
                elif m:
                    found.append(whole_value(text, at + line.index("prevent_destroy")).strip())
                at += len(line)
        return [v for v in found if v not in ("true", "false")]
    exprs, names = set(), set()    # files with an expression now; names the expressions of the base follow
    long, current = [], set()      # an expression over several lines shows only its first line to the diff
    for f in changed:
        found = expressions(f, both_sides(f)[0] or "")
        names.update(REFERENCE.findall(" ".join(found)))
        long += [(f, v) for v in found if "\n" in v]
    for f in git("ls-files", "--cached", "--others", "--exclude-standard", "-z", "--", *HCL, *JSON_CONF).split("\0"):
        if f and os.path.isfile(os.path.join(repo, f)):
            found = expressions(f, open(os.path.join(repo, f), encoding="utf-8", errors="replace").read())
            exprs.update([f] if found else [])
            current.update(map(squash_lines, found))
            names.update(REFERENCE.findall(" ".join(found)) if f not in changed else [])
    moved = [(f, "a prevent_destroy written over several lines changed or was removed; read the result")
             for f, v in long if squash_lines(v) not in current]
    for f in touched(*HCL, *JSON_CONF, "*.tfvars", "*.tfvars.json") if names else []:
        was, now = both_sides(f)
        moved += [(f, f"the value of {name} changes, and a prevent_destroy depends on it; read the result")
                  for name in sorted(names) if value_facts(name, f, was or "") != value_facts(name, f, now or "")]
    notes = [f"prevent_destroy is an expression in {f}; only its variables in the files of this change were read, "
             "never a -var, an environment variable or a value behind another local" for f in sorted(exprs)]
    return out, broken + moved, changed, shadows, notes


def tf_diff_flags(text):
    """prevent_destroy = true or an expression removed (and not added back, equal or true, in the SAME
    resource) or set to false in a .tf diff. Lines are keyed by module folder and resource address, so a block moved between files of one
    module is no flag, while an addition in another resource never offsets a removal. A line whose
    resource the diff does not show is keyed by its file and hunk (fail closed)."""
    removed, added, shown = {}, {}, {}
    where, old, block, out, n = "?", "?", None, [], 0
    for line in text.splitlines():
        if line.startswith("--- "):
            old = line[4:].strip()
            old = old[2:] if old.startswith("a/") else old
            continue
        if line.startswith("+++ "):
            where = line[4:].strip()
            where = where[2:] if where.startswith("b/") else where
            if where == "/dev/null":  # a deleted file: its lines belong to the path it had
                where = old
            block = None
            continue
        if line.startswith("@@"):
            n += 1
            m = RESOURCE.match(line.split("@@", 2)[-1]) if line.count("@@") >= 2 else None
            block = f"{m.group(1)}.{m.group(2)}" if m else f"hunk {n}"
            continue
        m = RESOURCE.match(line[1:]) if line[:1] in (" ", "+", "-") else None
        if m:
            block = f"{m.group(1)}.{m.group(2)}"
            continue
        m = PREVENT.match(line)
        if not m or m.group(1) == " ":
            continue
        block = block or f"hunk {n}"
        key = (where, block) if block.startswith("hunk ") else (os.path.dirname(where), block)
        shown.setdefault(key, f"{where} ({block})")
        value = prevent_value(m.group(2))
        if value != "false":
            (removed if m.group(1) == "-" else added).setdefault(key, Counter())[value] += 1
        elif m.group(1) == "+":
            out.append((shown[key], "prevent_destroy = false"))
    for key, gone in removed.items():
        back = added.get(key, Counter())
        stronger = (back - gone)["true"]     # an expression replaced by the literal true
        for value, count in (gone - back).items():
            kept = min(count, stronger)
            stronger -= kept
            if count > kept:
                out.append((shown[key], f"prevent_destroy = {value} removed ({count - kept} block(s))"))
    return out


def check_plan(plan, name):
    """Exit 2 unless the input has the shape of `terraform show -json <planfile>` (format 1.x)."""
    if not isinstance(plan, dict):
        die(f"{name} is not a plan JSON (not an object)")
    fv = plan.get("format_version")
    if not isinstance(fv, str) or not re.match(r"^1\.\d+$", fv):
        die(f"{name} is not a plan JSON: format_version {fv!r}, expected 1.x from `show -json <planfile>`")
    if "resource_changes" not in plan and not isinstance(plan.get("planned_values"), dict):
        die(f"{name} is not a plan JSON (no resource_changes, no planned_values); state JSON is not a plan")
    if not isinstance(plan.get("terraform_version"), str) or not isinstance(plan.get("configuration"), dict) \
            or not isinstance(plan["configuration"].get("root_module"), dict) \
            or ("planned_values" in plan and not isinstance((plan.get("planned_values") or {}).get("root_module"), dict)):
        die(f"{name} is not the output of `show -json <planfile>` (no terraform_version, or configuration or "
            "planned_values without root_module); a skeleton proves no plan")
    for key in ("resource_changes", "resource_drift"):
        items = plan.get(key, [])
        if not isinstance(items, list):
            die(f"{name}: {key} is not a list")
        for rc in items:
            if not isinstance(rc, dict) or not isinstance(rc.get("address"), str):
                die(f"{name}: an entry of {key} has no address; the plan is incomplete")
            change = rc.get("change")
            if key == "resource_changes" and (not isinstance(change, dict) or not isinstance(change.get("actions"), list)
                                              or not change["actions"]):
                die(f"{name}: an entry of {key} has no change.actions; the plan is incomplete")
            if key == "resource_changes":
                bad = [x for x in change["actions"] if x not in ACTIONS]
                if bad:
                    die(f"{name}: {rc['address']} has unknown actions {bad}; expected {sorted(ACTIONS)}")
                # the values the actions change: before of what goes, after of what comes (null otherwise)
                acts = set(change["actions"])
                need = (["before"] if acts & {"update", "delete", "forget"} else []) + \
                       (["after"] if acts & {"update", "create"} else [])
                if "before" not in change or "after" not in change or \
                        any(not isinstance(change.get(k), dict) for k in need):
                    die(f"{name}: {rc['address']} {sorted(acts)} without change.{' and change.'.join(need or ['before'])}"
                        " as objects; the plan is incomplete")
                # Terraform writes what the action changes: an entry that shows no change hides it
                unknown = any(v is True for _, _, v in walk(change.get("after_unknown") or {}))
                resens = change.get("before_sensitive") != change.get("after_sensitive")
                if acts == {"update"} and change["before"] == change["after"] and not unknown and not resens:
                    die(f"{name}: {rc['address']} update with the same before and after and nothing unknown; "
                        "the plan does not show what changes (incomplete or edited)")
                if "create" in acts and not change["after"] and not unknown:
                    die(f"{name}: {rc['address']} create with no value and nothing unknown; the plan does not "
                        "show what is created (incomplete or edited)")


def more_than_labels(change):
    """True when an update changes something other than tags, labels or a description."""
    before, after, unknown = (change.get(k) or {} for k in ("before", "after", "after_unknown"))
    keys = {k for k in {*before, *after} if before.get(k) != after.get(k)}
    keys |= {k for k, v in unknown.items() if any(leaf is True for _, _, leaf in walk(v))} if isinstance(unknown, dict) else set()
    return bool(keys - LABELS)


def flags_for(rc):
    addr, rtype = rc.get("address", "?"), rc.get("type", "")
    actions = rc.get("change", {}).get("actions", [])
    after = rc.get("change", {}).get("after") or {}
    found = []
    if "delete" in actions:
        kind = "replace" if "create" in actions else "delete"
        store = " (data-store)" if STORE_TYPES.search(rtype) else ""
        found.append(("destroy", f"{kind}{store}"))
    if "forget" in actions:
        found.append(("forget", "removed from state, still exists in the provider"))
    if actions in (["no-op"], ["read"]) or not after:
        return found
    if "delete" not in actions:
        for why in safety_net(rc.get("change", {}).get("before"), after, actions == ["create"]):
            found.append(("safety-net", why))
    is_net = bool(NET_TYPES.search(rtype))
    egress_resource = "egress" in rtype or str(after.get("type", "")).lower() == "egress" \
        or str(after.get("direction", "")).lower() in ("egress", "outbound")
    for path, key, leaf in walk(after):
        low = str(leaf).strip().lower() if isinstance(leaf, str) else None
        if is_net and (low in ANY_ADDR or (low in OPEN_WORDS and SOURCE_KEY.search(key))):
            egress = egress_resource or path.startswith("egress")
            found.append(("open-egress" if egress else "open-ingress", f"{path} = {leaf}"))
        if isinstance(leaf, str) and POLICY_KEYS.search(key) and leaf.lstrip().startswith("{"):
            for why in policy_findings(leaf):
                found.append(("iam-wildcard", f"{path}: {why}"))
        if low in BROAD_ROLES and re.search(r"role|policy_arn", key, re.I):
            found.append(("iam-broad", f"{path} = {leaf}"))
        if low in PUBLIC_MEMBERS:
            found.append(("public", f"{path} = {leaf}"))
        if PUBLIC_TRUE.match(key) and leaf is True:
            found.append(("public", f"{path} = true"))
        if PUBLIC_FALSE.match(key) and leaf is False:
            found.append(("public", f"{path} = false"))
        if key == "acl" and low in ("public-read", "public-read-write"):
            found.append(("public", f"{path} = {leaf}"))
    if IAM_TYPES.search(rtype) and not NOT_IAM.search(rtype) and set(actions) & {"create", "update", "delete"}:
        found.append(("iam-change", "/".join(actions)))
    if PERIMETER.search(rtype) and ("create" in actions or more_than_labels(rc["change"])):
        found.append(("perimeter", "/".join(actions)))
    return found


def summarize(plan):
    counts = {"create": 0, "update": 0, "replace": 0, "delete": 0, "forget": 0}
    flags = []
    for rc in plan.get("resource_changes", []):
        acts = rc.get("change", {}).get("actions", [])
        if "delete" in acts and "create" in acts:
            counts["replace"] += 1
        else:
            for a in acts:
                if a in counts:
                    counts[a] += 1
        for code, detail in flags_for(rc):
            flags.append({"flag": code, "address": rc.get("address", "?"), "detail": detail})
    drift = [d.get("address", "?") for d in plan.get("resource_drift", [])]
    return {"counts": counts, "drift": drift, "flags": flags, "errored": bool(plan.get("errored"))}


def main():
    ap = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan", help="output of `terraform show -json <planfile>` or `tofu show -json <planfile>`")
    ap.add_argument("--json", action="store_true", help="print the summary as JSON")
    ap.add_argument("--repo", help="worktree of the change (the .tf diff is read from it)")
    ap.add_argument("--base", help="base revision the .tf files are compared with")
    ap.add_argument("--tf-diff", help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.tf_diff is not None:
        die("--tf-diff is gone: pass --repo <worktree> --base <base>; the script reads the .tf diff itself")
    if bool(a.repo) != bool(a.base):
        die("--repo and --base go together")
    try:
        with open(a.plan, encoding="utf-8") as f:
            plan = json.load(f)
    except OSError as e:
        die(f"cannot read {a.plan}: {e.strerror}")
    except (ValueError, UnicodeDecodeError):
        die(f"{a.plan} is not JSON; run `terraform show -json <planfile> > plan.json`")
    check_plan(plan, a.plan)
    r = summarize(plan)
    r["not_covered"] = [] if a.repo else ["prevent_destroy: no --repo and --base, the plan JSON has no lifecycle block"]
    if a.repo:
        diff, broken, changed, shadows, notes = tf_diff_of(a.repo, a.base)
        for where, why in tf_diff_flags(diff) + broken:
            r["flags"].append({"flag": "safety-net", "address": where, "detail": why})
        for f in changed:
            if OVERRIDE.search(os.path.basename(f)):
                r["flags"].append({"flag": "override", "address": f, "detail": "override file added, changed or "
                                   "deleted: Terraform merges it over the module (lifecycle included); review the merge"})
        for f, twin in shadows:
            r["flags"].append({"flag": "override", "address": f, "detail": f"added or deleted beside {twin}: OpenTofu "
                               f"loads only the .tofu of the two (lifecycle included); compare them"})
        r["notes"] = notes if changed else notes + [
            f"no .tf file changed (.tofu and .json forms included) against {a.base} (check the base if the plan changes resources)"]
    if a.json:
        json.dump(r, sys.stdout, indent=2)
        print()
    else:
        c = r["counts"]
        print(f"Plan: {c['create']} create, {c['update']} update, {c['replace']} replace, "
              f"{c['delete']} delete, {c['forget']} forget")
        print(f"Drift: {len(r['drift'])} resource(s) changed outside the code" +
              (": " + ", ".join(r["drift"]) if r["drift"] else ""))
        for fl in r["flags"]:
            print(f"FLAG {fl['flag']:13s} {fl['address']}: {fl['detail']}")
        if r["errored"]:
            print("ERROR the plan has errors; it cannot be applied")
        for note in r.get("notes", []):
            print(f"note: {note}")
        for nc in r["not_covered"]:
            print(f"not covered: {nc}")
        kinds = sorted({fl["flag"] for fl in r["flags"] if fl["flag"] not in INFO})
        if kinds:
            print(f"Risk: R3 ({', '.join(kinds)}); owner OK and a proven way back before apply")
        elif r["not_covered"]:
            print("Risk: not every check ran (not covered above); the gate is not passed")
        else:
            print("Risk: no flag; the risk of the task still applies")
    return 1 if r["errored"] or r["not_covered"] or any(fl["flag"] not in INFO for fl in r["flags"]) else 0


if __name__ == "__main__":
    sys.exit(main())
