#!/usr/bin/env python3
"""Role tables and the stage x risk policy: check them, and answer which role and model a stage gets.

Data (never a model id in a skill; CONTRACT section 3):
  roles.<tool>.yaml   role -> model of one tool (installed as _roles.<tool>.yaml); value `unset` = not
                      filled yet: --check warns, a lookup of that role exits 1
  stages.yaml         stage x R0..R3 -> role, none or ci-only; review-seats, other-family, human-merge,
                      families (installed as _stages.yaml)

The tables folder is --tables, else the skills folder this skill is installed in (it holds
_stages.yaml), else the install/ folder of the repository this script lives in.

Checks (--check, and before every lookup: an invalid table never answers):
  * every role table has exactly mechanical, standard, strong, frontier; a value is a model tag or unset
  * every stage has exactly R0..R3; a cell is none, ci-only, mechanical, standard or strong (never frontier)
  * no cell below its floor (FLOORS): a cell may ask for more, never for less
  * review-seats: R3 holds a security seat; other-family: R3 required; human-merge: R3 yes
  * no control character other than tab (a value cannot hide in the diff)

Usage:
  roles.py --check [--tables DIR]
  roles.py --tool TOOL --role ROLE [--tables DIR]                       prints the model
  roles.py --stage STAGE --level R2 --tool TOOL [--author-tool TOOL] [--profile-tools a,b]
           [--same-family tool=family,...] [--json] [--tables DIR]
  --profile-tools: roles.tools of the profile. Only those tools can fill an other-family seat; give it
  on every review lookup, or a table installed but never paid for looks like a reviewer.

Exit: 0 ok; 1 invalid table, model unset, or (review lookup) other-family required and no tool can
fill it (needs-human); 2 usage error (unknown tool, stage, level or role, a flag given twice).
Standard library only. No network.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import unicodedata

ROLES = ["mechanical", "standard", "strong", "frontier"]
STAGES = ["triage", "spec", "test-author", "implement", "review", "security-review"]
LEVELS = ["R0", "R1", "R2", "R3"]
ORDER = {"none": 0, "ci-only": 1, "mechanical": 2, "standard": 3, "strong": 4, "frontier": 5}
CELL_VALUES = ("none", "ci-only", "mechanical", "standard", "strong")
SEATS = {"spec-guard", "spec", "guard", "security", "data"}
# Floors: the least each stage may ask for at each level. They follow deliver-task Step 2 (gates per
# risk) and review Step 1 (reviewers per risk). A table may ask for more, never for less.
FLOORS = {
    "triage": ["mechanical", "mechanical", "mechanical", "strong"],
    "spec": ["none", "none", "strong", "strong"],
    "test-author": ["none", "standard", "standard", "strong"],
    "implement": ["mechanical", "standard", "standard", "strong"],
    "review": ["mechanical", "standard", "standard", "strong"],
    "security-review": ["ci-only", "ci-only", "ci-only", "strong"],
}
MODEL_TAG = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]*")
TOP = re.compile(r"([a-z][a-z0-9-]*):[ \t]*(?:#.*)?")
KV = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*):[ \t]+([^#]*?)[ \t]*(?:#.*)?")
NESTED = re.compile(r"  ([A-Za-z0-9][A-Za-z0-9._-]*):[ \t]+([^#]*?)[ \t]*(?:#.*)?")


class Invalid(Exception):
    """A table that breaks the contract: exit 1, no answer."""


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


def _lines(path):
    raw = open(path, "rb").read()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise Invalid(f"{path}: not UTF-8")
    text = text.replace("\r\n", "\n")
    for c in text:
        if c not in "\t\n" and unicodedata.category(c) in {"Cc", "Cf", "Zl", "Zp"}:
            raise Invalid(f"{path}: control or invisible character U+{ord(c):04X}")
    return text.split("\n")


def _meaningful(line):
    return line.strip() and not line.lstrip().startswith("#")


def read_role_table(path):
    roles = {}
    for n, line in enumerate(_lines(path), 1):
        if not _meaningful(line):
            continue
        m = KV.fullmatch(line)
        if not m or m[1] not in ROLES or m[1] in roles:
            raise Invalid(f"{path}:{n}: expected '<role>: <model>' with a role of {', '.join(ROLES)}, once each")
        value = m[2].strip()
        if value != "unset" and not MODEL_TAG.fullmatch(value):
            raise Invalid(f"{path}:{n}: '{value}' is not a model tag")
        roles[m[1]] = value
    missing = [r for r in ROLES if r not in roles]
    if missing:
        raise Invalid(f"{path}: missing role(s) {', '.join(missing)}")
    return roles


def read_stages(path):
    data, current = {}, None
    for n, line in enumerate(_lines(path), 1):
        if not _meaningful(line):
            continue
        top, nested = TOP.fullmatch(line), NESTED.fullmatch(line)
        if top:
            current = top[1]
            if current in data:
                raise Invalid(f"{path}:{n}: '{current}' given twice")
            data[current] = {}
        elif nested and current is not None:
            if nested[1] in data[current]:
                raise Invalid(f"{path}:{n}: '{current}.{nested[1]}' given twice")
            data[current][nested[1]] = nested[2].strip()
        else:
            raise Invalid(f"{path}:{n}: expected 'key:' or two-space '  key: value'")
    return data


def _levels(path, name, block):
    if sorted(block) != LEVELS:
        raise Invalid(f"{path}: '{name}' must have exactly {', '.join(LEVELS)} (has {', '.join(sorted(block)) or 'none'})")


def validate(stages_path, data, tools):
    known = set(STAGES) | {"review-seats", "other-family", "human-merge", "families"}
    for key in data:
        if key not in known:
            raise Invalid(f"{stages_path}: unknown key '{key}'")
    for stage in STAGES:
        if stage not in data:
            raise Invalid(f"{stages_path}: stage '{stage}' missing")
        _levels(stages_path, stage, data[stage])
        for i, level in enumerate(LEVELS):
            cell = data[stage][level]
            if cell == "frontier":
                raise Invalid(f"{stages_path}: {stage}.{level} is frontier; frontier is an escalation, never a cell")
            if cell not in CELL_VALUES:
                raise Invalid(f"{stages_path}: {stage}.{level} '{cell}' is not one of {', '.join(CELL_VALUES)}")
            floor = FLOORS[stage][i]
            if ORDER[cell] < ORDER[floor]:
                raise Invalid(f"{stages_path}: {stage}.{level} is {cell}, below the floor {floor}")
    for name in ("review-seats", "other-family", "human-merge"):
        if name not in data:
            raise Invalid(f"{stages_path}: '{name}' missing")
        _levels(stages_path, name, data[name])
    for level in LEVELS:
        seats = data["review-seats"][level].split()
        if not seats or any(s not in SEATS for s in seats) or len(set(seats)) != len(seats):
            raise Invalid(f"{stages_path}: review-seats.{level} '{data['review-seats'][level]}' (seats: {', '.join(sorted(SEATS))}, each once)")
        if data["other-family"][level] not in ("preferred", "required"):
            raise Invalid(f"{stages_path}: other-family.{level} must be preferred or required")
        if data["human-merge"][level] not in ("yes", "no"):
            raise Invalid(f"{stages_path}: human-merge.{level} must be yes or no")
    if "security" not in data["review-seats"]["R3"].split():
        raise Invalid(f"{stages_path}: review-seats.R3 must hold a security seat")
    if data["other-family"]["R3"] != "required":
        raise Invalid(f"{stages_path}: other-family.R3 must be required")
    if data["human-merge"]["R3"] != "yes":
        raise Invalid(f"{stages_path}: human-merge.R3 must be yes (the wave never merges R3)")
    for tool, fam in data.get("families", {}).items():  # a tool with no table here is simply not installed
        if not re.fullmatch(r"[a-z0-9-]+", fam):
            raise Invalid(f"{stages_path}: families.{tool} '{fam}' is not a family name")


def default_tables():
    here = os.path.dirname(os.path.abspath(__file__))  # path as called: the installed link, not resolved
    installed = os.path.dirname(os.path.dirname(here))
    if os.path.isfile(os.path.join(installed, "_stages.yaml")):
        return installed
    repo = os.path.realpath(__file__)
    for _ in range(5):  # scripts, ship-wave, workflow, core, repository root
        repo = os.path.dirname(repo)
    return os.path.join(repo, "install")


def load(folder):
    """Read and validate every table of the folder. Returns (tools, stages)."""
    if not os.path.isdir(folder):
        raise FileNotFoundError(folder)
    names = os.listdir(folder)
    stages_name = "_stages.yaml" if "_stages.yaml" in names else "stages.yaml"
    if stages_name not in names:
        raise FileNotFoundError(os.path.join(folder, "stages.yaml"))
    tools = {}
    for f in sorted(names):
        m = re.fullmatch(r"_?roles\.([a-z0-9-]+)\.ya?ml", f)
        if m:
            if m[1] in tools:
                raise Invalid(f"{folder}: two tables for tool '{m[1]}'")
            tools[m[1]] = read_role_table(os.path.join(folder, f))
    if not tools:
        raise Invalid(f"{folder}: no roles.<tool>.yaml")
    stages_path = os.path.join(folder, stages_name)
    stages = read_stages(stages_path)
    validate(stages_path, stages, tools)
    return tools, stages


def family(stages, tool, same_family=None):
    """Model family of a tool: the profile's same_family wins, then families of stages.yaml, else the tool."""
    if same_family and tool in same_family:
        return same_family[tool]
    return stages.get("families", {}).get(tool, tool)


def policy_hash(tools, stages):
    """Short sha256 of the PARSED tables (stage policy and every role table): a comment or spacing
    change keeps the hash, a changed cell, model or seat changes it. The wave log records it."""
    blob = json.dumps({"roles": tools, "stages": stages}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:12]


def lookup(tools, stages, stage, level, tool, author_tool=None, profile_tools=None, same_family=None):
    i = LEVELS.index(level)
    role = stages[stage][level]
    out = {"stage": stage, "level": level, "role": role, "tool": tool, "family": family(stages, tool, same_family),
           "model": None, "floor": FLOORS[stage][i], "human_merge": stages["human-merge"][level] == "yes",
           "needs_human": False, "errors": []}
    if role in ("mechanical", "standard", "strong"):
        model = tools[tool][role]
        if model == "unset":
            out["errors"].append(f"{tool}: role {role} is unset in its table")
        else:
            out["model"] = model
    if stage in ("review", "security-review"):
        author = author_tool or tool
        rule = stages["other-family"][level]
        # only tools the owner can dispatch (roles.tools of the profile) count; a table alone is not access
        usable = [t for t in sorted(tools) if profile_tools is None or t in profile_tools]
        other = [t for t in usable if family(stages, t, same_family) != family(stages, author, same_family)
                 and (role not in tools[t] or tools[t][role] != "unset")]
        out["review"] = {"seats": stages["review-seats"][level].split(), "other_family": rule,
                         "author_family": family(stages, author, same_family), "other_family_tools": other,
                         "if_unmet": "needs-human"}
        if rule == "required" and role not in ("none", "ci-only") and not other:
            out["needs_human"] = True
            out["errors"].append(f"other-family is required at {level} and no tool of another family can fill {role}")
    return out


def main(argv=None):
    ap = OnceParser(description="Check the role tables and the stage policy; look up a role.")
    ap.add_argument("--tables")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--tool")
    ap.add_argument("--role")
    ap.add_argument("--stage")
    ap.add_argument("--level")
    ap.add_argument("--author-tool")
    ap.add_argument("--profile-tools", help="roles.tools of the profile, comma separated: the tools the owner can dispatch")
    ap.add_argument("--same-family", help="roles.same_family of the profile, as tool=family,tool=family")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    folder = a.tables or default_tables()
    try:
        tools, stages = load(folder)
    except FileNotFoundError as e:
        print(f"roles.py: table folder or file not found: {e}", file=sys.stderr)
        return 2
    except Invalid as e:
        print(f"roles.py: invalid table: {e}", file=sys.stderr)
        return 1
    if a.check:
        if any([a.tool, a.role, a.stage, a.level, a.author_tool, a.profile_tools, a.same_family]):
            ap.error("--check takes no other option but --tables")
        for t in sorted(tools):
            unset = [r for r in ROLES if tools[t][r] == "unset"]
            print(f"{'warn' if unset else 'ok  '} roles.{t}.yaml" + (f": unset {', '.join(unset)}" if unset else ""))
        print(f"ok   stages: {len(STAGES)} stages x {len(LEVELS)} levels, no cell below its floor")
        print(f"policy: {policy_hash(tools, stages)}")
        print("roles: ok")
        return 0
    if not a.tool:
        ap.error("give --check, or --tool with --role or with --stage and --level")
    if a.tool not in tools:
        ap.error(f"unknown tool '{a.tool}' (tables: {', '.join(sorted(tools))})")
    if a.author_tool and a.author_tool not in tools:
        ap.error(f"unknown --author-tool '{a.author_tool}'")
    if a.role:
        if a.stage or a.level or a.author_tool:
            ap.error("--role takes only --tool")
        if a.role not in ROLES:
            ap.error(f"unknown role '{a.role}' ({', '.join(ROLES)})")
        model = tools[a.tool][a.role]
        if model == "unset":
            print(f"roles.py: {a.tool} role {a.role} is unset; fill install/roles.{a.tool}.yaml", file=sys.stderr)
            return 1
        print(model)
        return 0
    if not (a.stage and a.level):
        ap.error("a lookup needs --stage and --level (or --role)")
    if a.stage in ("review", "security-review") and a.profile_tools is None:
        ap.error("a review lookup needs --profile-tools (roles.tools of the profile): a table alone is not a reviewer")
    if a.stage not in STAGES:
        ap.error(f"unknown stage '{a.stage}' ({', '.join(STAGES)})")
    level = a.level.upper()
    if level not in LEVELS:
        ap.error(f"unknown level '{a.level}' (R0 to R3)")
    profile_tools = None
    if a.profile_tools is not None:
        profile_tools = [t for t in a.profile_tools.split(",") if t]
        unknown = [t for t in profile_tools if t not in tools]
        if unknown:
            ap.error(f"--profile-tools names {', '.join(unknown)}, which has no role table")
    same_family = {}
    for pair in (a.same_family or "").split(","):
        if pair:
            k, sep, v = pair.partition("=")
            if not sep or not re.fullmatch(r"[a-z0-9-]+", k) or not re.fullmatch(r"[a-z0-9-]+", v):
                ap.error("--same-family takes tool=family pairs, comma separated")
            same_family[k] = v
    out = lookup(tools, stages, a.stage, level, a.tool, a.author_tool, profile_tools, same_family)
    out["policy"] = policy_hash(tools, stages)
    if a.json:
        print(json.dumps(out, indent=2))
    else:
        print(f"{out['stage']} {out['level']}: {out['role']} -> {out['model'] or '(no model)'}"
              + (" [a person merges]" if out["human_merge"] else ""))
        if "review" in out:
            r = out["review"]
            print(f"seats: {' '.join(r['seats'])}; other family {r['other_family']}: "
                  f"{', '.join(r['other_family_tools']) or 'no tool'}")
        for e in out["errors"]:
            print(f"error: {e}", file=sys.stderr)
    return 1 if out["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
