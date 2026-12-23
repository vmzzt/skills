#!/usr/bin/env bash
# Regenerates every file in outputs/ by running the real scripts of the core on this walkthrough.
# Usage: bash profiles/example/walkthrough/regenerate.sh [--check]
#   --check: regenerate into a temporary folder and fail when outputs/ differs (used by CI).
# Starts demo_server.py twice on 127.0.0.1 (build b1, then b2); never touches anything outside a
# temporary folder except outputs/ (and only without --check).
case "${1:-}" in -h|--help) sed -n '2,/^[^#]/s/^# \{0,1\}//p' "$0"; exit 0 ;; esac
case "${1:-}" in ""|--check) ;; *) echo "usage: regenerate.sh [--check]" >&2; exit 2 ;; esac
set -uo pipefail
here="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
repo="$(cd "$here/../../.." && pwd)"
check=0; [ "${1:-}" = "--check" ] && check=1
tmp="$(mktemp -d "${TMPDIR:-/tmp}/walkthrough-XXXXXX")" || exit 2
pid=""
trap '[ -n "$pid" ] && kill "$pid" 2>/dev/null; rm -rf "$tmp"' EXIT
out="$tmp/outputs"; mkdir -p "$out"
cd "$here" || exit 2
core="$repo/core"

run() {  # run FILE COMMAND...: write "$ COMMAND" (repo-relative), the output and the exit code
  local file="$1"; shift
  { printf '$ %s\n' "$*" | sed "s#$repo/##g; s#$tmp/##g"; "$@" 2>&1 | sed "s#$repo/##g; s#$tmp/##g"; printf 'exit %s\n' "${PIPESTATUS[0]}"; } >> "$out/$file"
}

run check_matrix.txt python3 "$core/workflow/deliver-task/scripts/check_matrix.py" requirements.md --stage code --spec spec.md
run check_matrix.txt python3 "$core/workflow/deliver-task/scripts/check_matrix.py" requirements.md --stage ship --spec spec.md
run check_spec.txt python3 "$core/workflow/spec-bdd/scripts/check_spec.py" spec.md --matrix requirements.md --finish-line finish-line.md
run check_plan.txt python3 "$core/workflow/plan-and-execute/scripts/check_plan.py" plan.md --spec spec.md

port="$(python3 -I -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')"
export DEMO_API_URL="http://127.0.0.1:$port" DEMO_TOKEN="walkthrough-demo" DEMO_IDEM_KEY="k-001"
ledger="$tmp/ledger.json"
L="$core/workflow/finish-line/scripts/loop_ledger.py"
python3 "$L" "$ledger" init --max-rounds 5 --max-cost 60 --cost-unit min >/dev/null
round() {  # round N BUILD COST
  python3 "$here/demo_server.py" --port "$port" --build "$2" & pid=$!
  for _ in $(seq 50); do python3 -I -c "import socket; socket.create_connection(('127.0.0.1',$port),0.2)" 2>/dev/null && break; sleep 0.1; done
  run "round-$1.txt" python3 "$core/workflow/client-sim/scripts/run_journey.py" journey.json --out "$tmp/evidence/$2" --all
  local rc; rc="$(tail -1 "$out/round-$1.txt" | awk '{print $2}')"
  kill "$pid"; wait "$pid" 2>/dev/null; pid=""
  if [ "$rc" = 0 ]; then
    python3 "$L" "$ledger" record --build "$2" --result pass --cost "$3" --evidence "outputs/round-$1.txt" >/dev/null
  else
    python3 "$L" "$ledger" record --build "$2" --result fail --cost "$3" --evidence "outputs/round-$1.txt" \
      --signature "$(grep -c '^FAIL step' "$out/round-$1.txt") steps fail: no idempotency" >/dev/null
  fi
  run ledger-status.txt python3 "$L" "$ledger" status
}
round 1 b1 12
round 2 b2 9

# ---- case 2: invoice rounding bug (R3, pure logic), outputs in invoice-rounding/outputs ----
inv="$here/invoice-rounding"; out2="$tmp/outputs-invoice"; mkdir -p "$out2"
sub() { ( out="$out2"; cd "$1" && shift && run "$@" ); }   # sub DIR FILE COMMAND...: run in DIR, write to out2
sub "$inv" check_matrix.txt python3 "$core/workflow/deliver-task/scripts/check_matrix.py" requirements.md --stage code --spec spec.md
sub "$inv" check_matrix.txt python3 "$core/workflow/deliver-task/scripts/check_matrix.py" requirements.md --stage ship --spec spec.md
sub "$inv" check_spec.txt python3 "$core/workflow/spec-bdd/scripts/check_spec.py" spec.md --matrix requirements.md

# a throwaway repository: the buggy file is the base commit, the fix and the tests are uncommitted
repo2="$tmp/invoice"; mkdir -p "$repo2"
export GIT_AUTHOR_NAME=walkthrough GIT_AUTHOR_EMAIL=walkthrough@example.com GIT_AUTHOR_DATE="2026-12-08T09:00:00-0300"
export GIT_COMMITTER_NAME=walkthrough GIT_COMMITTER_EMAIL=walkthrough@example.com GIT_COMMITTER_DATE="2026-12-08T09:00:00-0300"
git -C "$repo2" init -q -b main
cp "$inv/buggy/invoice.py" "$repo2/invoice.py"
git -C "$repo2" add invoice.py && git -C "$repo2" -c commit.gpgsign=false commit -q -m "feat: invoice total"
base2="$(git -C "$repo2" rev-parse HEAD)"
cp "$inv/fixed/invoice.py" "$repo2/invoice.py"; cp "$inv/test_invoice.py" "$repo2/test_invoice.py"
# red without the fix, green with it (tdd references/tools.md): only the production file is reverted
export PYTHONDONTWRITEBYTECODE=1   # no __pycache__ in the throwaway repository (the review hash reads it)
git -C "$repo2" diff -- invoice.py > "$tmp/fix.patch"
git -C "$repo2" apply -R "$tmp/fix.patch"
sub "$repo2" regression_proof.txt python3 test_invoice.py
git -C "$repo2" apply "$tmp/fix.patch"
sub "$repo2" regression_proof.txt python3 test_invoice.py

# mutation on the changed file: each mutant is a one-line change; a surviving mutant is a missing test
mutate() {  # mutate LABEL SED-EXPRESSION
  local d="$tmp/mut-$1"; mkdir -p "$d"; cp "$repo2/invoice.py" "$repo2/test_invoice.py" "$d/"
  sed -i "$2" "$d/invoice.py"
  if cmp -s "$d/invoice.py" "$repo2/invoice.py"; then echo "mutant $1: NOT APPLIED"; return; fi
  if ( cd "$d" && python3 test_invoice.py >/dev/null 2>&1 ); then echo "mutant $1: SURVIVED"; else echo "mutant $1: killed"; fi
}
{
  python3 "$core/quality/tdd/scripts/mutation_budget.py" --mutants 5 --test-seconds 1 --budget-min 30
  echo "---"
  mutate half-down 's/+ 5000/+ 4999/'
  mutate floor 's/+ 5000) \/\/ 10000/) \/\/ 10000/'
  mutate wrong-scale 's/\/\/ 10000/\/\/ 1000/'
  mutate no-tax 's/return subtotal + tax/return subtotal/'
  mutate zero-price-refused 's/unit < 0/unit <= 0/'
} > "$out2/mutants.txt" 2>&1

# review bound to the diff hash: commit the fix, record it, then check it as ship does
git -C "$repo2" add -A && git -C "$repo2" -c commit.gpgsign=false commit -q -m "fix: round the tax half up"
h2="$(bash "$core/workflow/review/scripts/diff_hash.sh" "$repo2" "$base2")"
sub "$repo2" review.txt bash "$core/workflow/review/scripts/diff_hash.sh" "$repo2" "$base2"
sub "$repo2" review.txt python3 "$core/workflow/review/scripts/review_record.py" "$tmp/reviews" record --hash "$h2" \
  --verdict merge --round 1 --risk R3 --reviewers "spec,guard,security" --repo . --base "$base2" --owner-ok "08/12 11:00"
sub "$repo2" review.txt python3 "$core/workflow/review/scripts/review_record.py" "$tmp/reviews" check --hash "$h2"
sed -i -e "s#$base2#<merge-base>#g" -e "s#logs: /[^ ]*#logs: <tmp>#" "$out2"/*.txt

if [ "$check" = 1 ]; then
  if diff -ru "$here/outputs" "$out" && diff -ru "$here/invoice-rounding/outputs" "$out2"; then echo "walkthrough: outputs match"; exit 0; fi
  echo "walkthrough: outputs/ is stale; run regenerate.sh without --check"; exit 1
fi
rm -rf "$here/outputs" "$here/invoice-rounding/outputs"; cp -r "$out" "$here/outputs"; cp -r "$out2" "$here/invoice-rounding/outputs"
python3 - "$ledger" "$here/ledger.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
for r in d["rounds"]:
    r["at"] = "(time of the run)"
json.dump(d, open(sys.argv[2], "w"), indent=2)
open(sys.argv[2], "a").write("\n")
PY
echo "walkthrough: outputs regenerated"
