#!/usr/bin/env python3
"""Test plan of a change from its list of changed files (deterministic, offline).

Maps each changed path to an area by glob rules and prints the test types each area requires, with
the owner skill and the pass criterion. The default rules cover common layouts; a profile file
(--rules) adds areas and adds tests to a default area with the same name. It never removes a default
test type: a file a profile area takes keeps the tests of the default area it matches too.

Input:
  --files FILE   one path per line (`git diff --name-only <base>...HEAD > FILE`); "-" reads stdin
  --risk R0..R3  risk of the change, given once (R3 adds mutation on changed files and a second reviewer type)
  --rules FILE   optional JSON: {"areas": [{"name": "...", "globs": ["..."], "tests": [["type",
                 "owner skill", "criterion"], ...]}]}; globs and tests never empty; an area with a
                 default name adds its tests to the default ones
  --base-rules FILE|none  required: the rules file of the target branch (git show), or
                 none when it has no rules file; its areas and tests stay in the plan whatever the
                 change does to its own copy of the rules
  --strict       exit 1 when a source file matched no area (classify it by hand)
  --json         machine output

Output: one block per area with its files and the required test types, then the unclassified files.
Exit 0: plan printed. Exit 1: --strict and an unclassified source file. Exit 2: usage error.

Usage: test_plan.py --files changed.txt --base-rules base.json|none [--risk R2] [--rules rules.json] [--strict] [--json]
"""
import argparse
import fnmatch
import json
import re
import sys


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

DEFAULT_AREAS = [
    {"name": "migration", "globs": ["*migrations/*", "*migration/*", "*.sql", "*alembic/versions/*",
                                     "*prisma/migrations/*", "*db/migrate/*", "*flyway/*", "*liquibase/*"],
     "tests": [["migration on data of the previous version", "data-evolution", "migrates N-1 data, backfill run twice is idempotent"],
               ["rollback rehearsal on a copy", "data-evolution", "down path or restore measured against the window"],
               ["integration with the real engine", "test-strategy", "same major version as production, in a container"]]},
    {"name": "contract", "globs": ["*openapi*.json", "*openapi*.yaml", "*openapi*.yml", "*swagger*.[!mr]*", "*swagger*.rb", "*.proto",
                                    "*asyncapi*.[!mr]*", "*.avsc", "*schemas/*.json", "*.graphql"],
     "tests": [["breaking diff of the spec", "api-contract", "openapi_diff.py exit 0, a not covered line read by hand with its verdict in the PR, or a decision record"],
               ["consumer-driven contract verification", "api-contract", "every deployed consumer verified, can-i-deploy green"]]},
    {"name": "auth", "globs": ["*auth*", "*permission*", "*guard*", "*/policies/*", "*policy.*", "*rbac*", "*session*", "*oauth*"],
     "tests": [["deny test per role without credential", "tdd", "the gate DENIES without the credential, per real role"],
               ["authorization tests per actor", "api-security-testing", "actor B never reads actor A data"],
               ["threat table rows", "threat-model", "each row of the touched boundary has its test"]]},
    {"name": "route", "globs": ["*controllers/*", "*controller.*", "*routes/*", "*router*", "*handlers/*",
                                 "*endpoints/*", "*resolvers/*", "*views.py", "*api/*"],
     "tests": [["e2e of the route per real role", "tdd", "status, body, audit and event per role; 20 of 20 green on rerun"],
               ["request and response validated against the spec", "api-contract", "schema validation in the API tests"],
               ["error-state table, one test per row", "tdd", "every row of spec-bdd step 3"]]},
    {"name": "job-or-consumer", "globs": ["*consumers/*", "*consumer*", "*workers/*", "*worker*", "*jobs/*",
                                           "*job*", "*queue*", "*subscriber*", "*listener*", "*cron*", "*tasks/*"],
     "tests": [["integration with the real broker", "test-strategy", "redelivery, ordering and dead letter on the real engine"],
               ["idempotency: same message twice", "distributed-systems", "one effect for two deliveries"],
               ["chaos: broker down and slow consumer", "test-strategy", "queue drains after recovery; alert fired"]]},
    {"name": "repository", "globs": ["*repositor*", "*dao/*", "*models/*", "*entities/*", "*persistence/*", "*store/*"],
     "tests": [["integration with the real database engine", "test-strategy", "query, index, lock or constraint fails when wrong"]]},
    {"name": "external-client", "globs": ["*clients/*", "*client.ts", "*client.js", "*client.py", "*client.go", "*client.cs", "*client.java",
                                           "*client.kt", "*client.rb", "*integrations/*", "*gateway*", "*sdk/*"],
     "tests": [["failure modes at the boundary", "distributed-systems", "timeout, 429, 5xx, malformed 200 each have a test"],
               ["chaos: dependency latency and errors", "test-strategy", "steady state held or degraded as designed"],
               ["staging smoke against the real provider", "test-strategy", "one call per release, no side effect"]]},
    {"name": "ui", "globs": ["*.tsx", "*.jsx", "*.vue", "*.svelte", "*.css", "*.scss", "*.html", "*components/*",
                              "*pages/*", "*screens/*", "*views/*"],
     "tests": [["visual regression per state, theme and width", "test-strategy", "diff under the plan threshold, reviewed as image"],
               ["axe in the e2e plus manual keyboard walk", "frontend-craft", "zero serious or critical violations"],
               ["component and integration tests of the states", "tdd", "each state of the state table"]]},
    {"name": "i18n", "globs": ["*locales/*", "*locale/*", "*i18n/*", "*.po", "*.pot", "*messages/*", "*translations/*", "*.xliff"],
     "tests": [["missing keys per locale", "tdd", "a test lists missing keys; zero"],
               ["pseudo-locale pass on changed screens", "test-strategy", "no truncation, no hardcoded string"]]},
    {"name": "dependency", "globs": ["package.json", "*/package.json", "*lock.json", "*.lock", "*lock.yaml",
                                      "*requirements*.txt", "CMakeLists.txt", "pyproject.toml", "*/pyproject.toml", "go.mod", "go.sum",
                                      "Cargo.toml", "*.csproj", "*packages.lock.json", "Gemfile", "pom.xml", "build.gradle*"],
     "tests": [["dependency gate", "supply-chain", "osv-scanner green, license list, human OK (supply-chain references/tools.md)"],
               ["full suite once and a smoke on the built artifact", "dependency-upgrade", "summary line read"]]},
    {"name": "ci", "globs": [".github/workflows/*", ".gitlab-ci.yml", "*.gitlab-ci.yml", "Jenkinsfile", "azure-pipelines*", ".circleci/*"],
     "tests": [["workflow scan", "secure-review", "zizmor and actionlint green"],
               ["one real run of the changed workflow", "delivery-pipeline", "run read, not only the file"]]},
    {"name": "infra", "globs": ["*.tf", "*.tfvars", "*.hcl", "*Dockerfile*", "*helm/*", "*charts/*", "*k8s/*",
                                 "*kubernetes/*", "*manifests/*", "*kustomization*", "*compose*.y*ml"],
     "tests": [["plan review and policy as code", "infrastructure-as-code", "plan_summary.py read; policy tests green"],
               ["smoke after apply in a lower environment", "infrastructure-as-code", "the real endpoint answers"]]},
    {"name": "mobile", "globs": ["android/*", "*/android/*", "ios/*", "*/ios/*", "*.kt", "*.swift", "*.dart", "*.m", "*.xcodeproj/*"],
     "tests": [["device and OS matrix of the profile", "test-strategy", "core journeys green on every row"],
               ["MASVS checks that apply", "test-strategy", "storage, network and deep link checks pass"],
               ["update from the previous store version", "release-install", "local data kept after update"]]},
    {"name": "tests", "globs": ["test/*", "tests/*", "*/test/*", "*/tests/*", "*[._-]test/*", "*[._-]tests/*", "*__tests__/*",
                                 "spec/*.rb", "*/spec/*.rb", "spec/*.[jt]s", "*/spec/*.[jt]s", "spec/*.php", "*/spec/*.php",
                                 "spec/support/*", "spec/fixtures/*", "spec/cassettes/*",
                                 "*_test.[!t]*", "*_test.ts*", "*.test.*", "*_spec.rb", "*.spec.*", "test_*.py"],
     "tests": [["changed tests rerun for stability", "tdd", "N of N green (flaky.sh)"],
               ["no weakened assertion, skip or lowered count", "review", "diff of the tests read"]]},
    {"name": "docs", "globs": ["*.md", "*.rst", "*.adoc", "docs/*", "*/docs/*", "LICENSE*", "*.txt"],
     "tests": [["commands in the docs run as written", "clear-writing", "each copy-paste command run once"]]},
    {"name": "domain-logic", "globs": ["*domain/*", "*services/*", "*service.*", "*usecases/*", "*use_cases/*",
                                        "*core/*", "*lib/*", "*utils/*", "*src/*"],
     "tests": [["unit tests at the seam, red first", "tdd", "each rule fails without it"],
               ["property-based test when the pattern fits", "tdd", "round trip, idempotence or invariant"]]},
]

# First match wins: specific areas before broad ones (a spec file is "tests", not "route"; a manifest or
# an API description is never "docs", whatever its extension or folder).
ORDER = ["tests", "dependency", "contract", "docs", "migration", "ci", "infra", "i18n", "mobile", "auth",
         "external-client", "job-or-consumer", "repository", "route", "ui", "domain-logic"]
DEFAULT_AREAS.sort(key=lambda a: ORDER.index(a["name"]))

RISK_EXTRA = {
    "R2": [["exploratory charter on the main risk", "test-strategy", "charter notes and bugs recorded"]],
    "R3": [["exploratory charter on the main risk", "test-strategy", "charter notes and bugs recorded"],
           ["mutation on changed files", "tdd", "every survivor on a changed line triaged"],
           ["rollback rehearsed", "delivery-pipeline", "time to roll back measured"]],
}

SOURCE_EXT = (".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".go", ".rs", ".java", ".kt", ".cs",
              ".rb", ".php", ".swift", ".dart", ".scala", ".c", ".cc", ".cpp", ".h", ".vue", ".svelte", ".sql", ".sh")


def die(msg):
    print(f"test_plan.py: {msg}", file=sys.stderr)
    sys.exit(2)


def load_rules(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except OSError as e:
        die(f"cannot read rules {path}: {e.strerror}")
    except json.JSONDecodeError as e:
        die(f"rules {path} is not JSON: line {e.lineno}")
    areas = data.get("areas") if isinstance(data, dict) else None
    if not isinstance(areas, list):
        die(f"rules {path}: expected an object with a list 'areas'")
    for a in areas:
        ok = (isinstance(a, dict) and isinstance(a.get("name"), str) and a["name"]
              and isinstance(a.get("globs"), list) and a["globs"] and all(isinstance(g, str) and g.strip() for g in a["globs"])
              and isinstance(a.get("tests"), list) and a["tests"]
              and all(isinstance(t, list) and len(t) == 3 and all(isinstance(x, str) and x.strip() for x in t)
                      for t in a["tests"]))
        if not ok:
            die(f"rules {path}: each area needs name (text), globs (non-empty list of text) and tests "
                "(non-empty list of [type, owner, criterion], no blank field)")
    return areas


def merge(defaults, extra):
    """Profile areas first; an area with a default name adds globs and tests, never removes one."""
    by_name = {a["name"]: dict(a) for a in defaults}
    order = [a["name"] for a in extra if a["name"] not in by_name] + [a["name"] for a in defaults]
    for a in extra:
        if a["name"] in by_name:
            d = by_name[a["name"]]
            types = {t[0] for t in d["tests"]}
            d["globs"] = list(a["globs"]) + [g for g in d["globs"] if g not in a["globs"]]
            d["tests"] = d["tests"] + [t for t in a["tests"] if t[0] not in types]
        else:
            by_name[a["name"]] = a
    return [by_name[n] for n in order]


def classify(path, areas):
    p = path.replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    low = p.lower()
    # MyAppTests/ and src/integrationTest/ are test folders, src/latest/ is not: only the case tells them apart
    words = re.sub(r"(?<=[a-z0-9])(?=Tests?/)|(?<=[A-Z])(?=Tests?/)", "-", p).lower()
    for a in areas:
        for g in a["globs"]:
            if fnmatch.fnmatchcase(low, g.lower()) or fnmatch.fnmatchcase(low.rsplit("/", 1)[-1], g.lower()) or (
                    a["name"] == "tests" and fnmatch.fnmatchcase(words, g.lower())):
                return a["name"]
    return None


def main(argv=None):
    ap = OnceParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                 usage="test_plan.py --files FILE --base-rules FILE|none [--risk R0..R3] [--rules FILE] [--strict] [--json]")
    ap.add_argument("--files", required=True)
    ap.add_argument("--risk", action="append")
    ap.add_argument("--rules")
    ap.add_argument("--base-rules")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.risk and len(a.risk) > 1:
        die(f"--risk given {len(a.risk)} times ({', '.join(a.risk)}); give it once")
    a.risk = a.risk[0] if a.risk else "R1"
    if a.risk not in ("R0", "R1", "R2", "R3"):
        die(f"--risk must be R0, R1, R2 or R3, got {a.risk!r}")
    try:
        text = sys.stdin.read() if a.files == "-" else open(a.files, encoding="utf-8").read()
    except OSError as e:
        die(f"cannot read {a.files}: {e.strerror}")
    except UnicodeDecodeError:
        die(f"{a.files} is not UTF-8 text")
    files = sorted({line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#")})
    if not files:
        die("no changed file in the input (empty list)")
    if not a.base_rules:
        die("--base-rules is required: the rules file of the target branch (git show origin/<target>:<rules>), "
            "or 'none' when the target branch has none; a branch that deleted its own copy still gets the "
            "areas of the target")
    base_areas = DEFAULT_AREAS
    if a.base_rules and a.base_rules != "none":
        base_areas = merge(DEFAULT_AREAS, load_rules(a.base_rules))
    areas = merge(base_areas, load_rules(a.rules)) if a.rules else base_areas
    found, unclassified = {}, []
    for f in files:
        # the area of the target rules and the default area of a file always keep their tests
        names = [n for n in dict.fromkeys((classify(f, areas), classify(f, base_areas),
                                           classify(f, DEFAULT_AREAS))) if n]
        for name in names:  # the default area of a file always keeps its tests
            found.setdefault(name, []).append(f)
        if not names:
            unclassified.append(f)
    tests_by_area = {ar["name"]: ar["tests"] for ar in areas}
    extra = RISK_EXTRA.get(a.risk, [])
    plan = [{"area": n, "files": found[n], "tests": [dict(zip(("type", "owner", "criterion"), t)) for t in tests_by_area[n]]}
            for n in [ar["name"] for ar in areas] if n in found]
    source_unclassified = [f for f in unclassified if f.lower().endswith(SOURCE_EXT)]
    if a.json:
        print(json.dumps({"risk": a.risk, "plan": plan,
                          "risk_extra": [dict(zip(("type", "owner", "criterion"), t)) for t in extra],
                          "unclassified": unclassified}, indent=2))
    else:
        print(f"Test plan: {len(files)} changed files, {len(plan)} areas, risk {a.risk}")
        for blk in plan:
            print(f"\n## {blk['area']} ({len(blk['files'])} files)")
            for f in blk["files"][:8]:
                print(f"   {f}")
            if len(blk["files"]) > 8:
                print(f"   ... {len(blk['files']) - 8} more")
            print("   | test type | owner | criterion |")
            for t in blk["tests"]:
                print(f"   | {t['type']} | {t['owner']} | {t['criterion']} |")
        if extra:
            print(f"\n## risk {a.risk} adds")
            for t in extra:
                print(f"   | {t[0]} | {t[1]} | {t[2]} |")
        if unclassified:
            print(f"\n## unclassified ({len(unclassified)}): decide by hand")
            for f in unclassified:
                print(f"   {f}")
    if a.strict and source_unclassified:
        print(f"strict: {len(source_unclassified)} source file(s) matched no area", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
