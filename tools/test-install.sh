#!/usr/bin/env bash
# Install tests in throwaway folders (never the real HOME):
#  1) plain install: every core skill, _adapters, _roles.yaml, _stages.yaml and every _roles.<tool>.yaml
#     linked, ship-wave roles.py --check passes from the install; second run links nothing new
#  2) the command of profiles/example/README.md (project inside --root, AGENTS.md written)
#  3) a foreign skill named like a core skill: WARNING NAME COLLISION and exit 3
#  4) the same folder with --prefix sk-: exit 0, sk-review has the prefix note and name sk-review,
#     and every "$SKILLS_DIR/<skill>/" file a prefixed text runs exists under the sk- name
#  5) --project rerun keeps the links; --dry-run writes nothing; --hooks links harness/guard.py
#  6) symlinks planted in the project (.agent, .git, .git/info/exclude, AGENTS.md, dangling or not)
#     are refused with exit 2 and nothing is written outside --root
#  7) --entry: the lane block (at most 15 lines) lands in CLAUDE.md, a rerun replaces it (one block,
#     house text kept), a planted CLAUDE.md symlink is refused
#  8) a regular .agent/profile.md already in the project is refused before any write
#  9) the lane block works for an agent with no Skill tool (load the skill by its SKILL.md)
# 10) a project path of the wrong type (.agent file, exclude folder, AGENTS.md folder) is refused first
# 11) --prefix copies a linked references folder whole, refuses a looping link, leaves no partial folder
# 12) upgrade path: a skill the repository renamed or removed leaves a dangling link of ours; a rerun reports
#     it as stale and keeps it, --prune removes it (--dry-run does not), a foreign dangling link and a
#     live link are never touched
#
# Usage: tools/test-install.sh   (exit 0 when every case passes)
case "${1:-}" in -h|--help) sed -n '2,/^[^#]/s/^# \{0,1\}//p' "$0"; exit 0 ;; esac
[ "$#" -eq 0 ] || { echo "usage: $(basename "$0")   (no arguments; see --help)" >&2; exit 2; }
set -uo pipefail
cd "$(dirname "$0")/.."
fails=0
ok() { echo "ok   $1"; }
bad() { echo "FAIL $1"; fails=$((fails+1)); }
n_core=$(find core -mindepth 3 -maxdepth 3 -name SKILL.md | wc -l)
n_tables=$(find install -maxdepth 1 -name "roles.*.yaml" | wc -l)   # each linked as _roles.<tool>.yaml
n_extra=$((2 + 1 + 1 + n_tables))   # _adapters, _roles.yaml, _stages.yaml, _speech.yaml, the role tables
w="$(mktemp -d)" || exit 2; trap 'rm -rf "$w"' EXIT

out="$(bash install/install.sh --root "$w/h1" --tool claude-code 2>&1)"; rc=$?
d="$w/h1/.claude/skills"
links=$(find "$d" -mindepth 1 -maxdepth 1 -type l | wc -l)
[ $rc = 0 ] && [ "$links" = $((n_core + n_extra)) ] && [ -L "$d/_adapters" ] && [ -L "$d/_roles.yaml" ] \
  && [ -L "$d/_stages.yaml" ] && [ -L "$d/_speech.yaml" ] && [ -L "$d/_roles.codex.yaml" ] \
  && python3 -I "$d/ship-wave/scripts/roles.py" --check >/dev/null \
  && ok "plain install: $n_core skills + _adapters + _roles.yaml + _stages.yaml + $n_tables role tables (roles.py --check passes installed)" || bad "plain install (exit $rc, $links links): $out"
out="$(bash install/install.sh --root "$w/h1" --tool claude-code 2>&1)"
grep -q "0 linked, $((n_core + n_extra)) already linked" <<<"$out" && ok "second run is idempotent" || bad "idempotent: $out"

h="$w/h2"; mkdir -p "$h"; git init -q "$h/acme-ledger"
out="$(bash install/install.sh --root "$h" --project "$h/acme-ledger" --profile example --agents-md 2>&1)"; rc=$?
[ $rc = 0 ] && [ -L "$h/acme-ledger/.agent/profile.md" ] && grep -q "^## Roles" "$h/acme-ledger/AGENTS.md" \
  && grep -qx ".agent/" "$h/acme-ledger/.git/info/exclude" \
  && ok "profiles/example/README.md command" || bad "example README command (exit $rc): $out"

t="$w/h3/skills"; mkdir -p "$t/review"; printf -- '---\nname: review\ndescription: foreign\n---\n' > "$t/review/SKILL.md"
out="$(bash install/install.sh --root "$w/h3" --target /skills 2>&1)"; rc=$?
[ $rc = 3 ] && grep -q "WARNING: NAME COLLISION" <<<"$out" && grep -q -- "--prefix sk-" <<<"$out" \
  && ok "collision: warning and exit 3" || bad "collision (exit $rc): $out"
out="$(bash install/install.sh --root "$w/h3" --target /skills --prefix sk- 2>&1)"; rc=$?
[ $rc = 0 ] && grep -q "^name: sk-review$" "$t/sk-review/SKILL.md" && grep -q "Installed with the prefix" "$t/sk-review/SKILL.md" \
  && [ -L "$t/sk-review/scripts" ] && [ "$(cat "$t/review/SKILL.md" | sed -n 2p)" = "name: review" ] \
  && ok "--prefix sk-: generated SKILL.md, links for the rest, foreign skill untouched" || bad "prefix (exit $rc): $out"
# every "$SKILLS_DIR/<skill>/..." file a prefixed install tells the agent to run must exist there
missing="$(python3 -I - "$t" <<'PY'
import os, re, sys
t = sys.argv[1]
pat = re.compile(r"\$SKILLS_DIR/([a-z0-9-]+/(?:scripts|references)/[A-Za-z0-9_.-]+)")
bad = set()
tops = [os.path.join(t, e) for e in os.listdir(t) if e.startswith("sk-") or e == "_adapters"]
for d, _, files in (w for top in tops for w in os.walk(top, followlinks=True)):
    for f in files:
        if f.endswith(".md"):
            for m in pat.finditer(open(os.path.join(d, f), encoding="utf-8", errors="replace").read()):
                if not os.path.exists(os.path.join(t, m.group(1))):
                    bad.add(m.group(1))
print(" ".join(sorted(bad)[:5]))
PY
)"
[ -z "$missing" ] && grep -q 'SKILLS_DIR/sk-tdd/scripts/flaky.sh' "$t/sk-tdd/SKILL.md" \
  && ok "--prefix sk-: every \$SKILLS_DIR command points to an installed file" || bad "--prefix commands point to missing files: $missing"
python3 -I tools/lint-skills.py --only none --path "$t/sk-review" 2>&1 | grep -q "not valid YAML" \
  && bad "prefixed SKILL.md is not valid YAML" || ok "prefixed SKILL.md frontmatter parses"

out="$(bash install/install.sh --root "$h" --project "$h/acme-ledger" --profile example --agents-md 2>&1)"; rc=$?
[ $rc = 0 ] && [ -L "$h/acme-ledger/.agent/profile.md" ] && ok "--project rerun: links kept" || bad "--project rerun (exit $rc): $out"
out="$(bash install/install.sh --dry-run --root "$w/dry" 2>&1)"; rc=$?
[ $rc = 0 ] && [ ! -e "$w/dry" ] && grep -q "  link review -> " <<<"$out" && ok "--dry-run prints the plan and writes nothing" || bad "--dry-run (exit $rc): $out"
out="$(bash install/install.sh --root "$w/hk" --tool claude-code --hooks 2>&1)"; rc=$?
hk_bad=""; for h in guard prompt_log original_requests skill_reminder entry_gate exit_gate merge_gate promise; do
  [ "$(readlink -f "$w/hk/.claude/hooks/$h.py")" = "$(readlink -f "harness/$h.py")" ] || hk_bad="$hk_bad $h"; done
# a linked gate finds its modules and the skill chain through its real path
echo '{"hook_event_name":"SubagentStart"}' | python3 -I "$w/hk/.claude/hooks/skill_reminder.py" | grep -q deliver-task || hk_bad="$hk_bad run"
# each gate command of the example finds the link of the profile, and exits 0 in silence without it
python3 -c 'import json; [print(h["command"]) for ms in json.load(open("harness/settings.example.json"))["hooks"].values() for m in ms for h in m["hooks"] if "CLAUDE_CONFIG_DIR" in h["command"]]' > "$w/gates"
[ "$(wc -l < "$w/gates")" = 8 ] || hk_bad="$hk_bad example"
while IFS= read -r cmd; do
  echo '{}' | CLAUDE_CONFIG_DIR="$w/hk/.claude" sh -c "$cmd" 2>/dev/null | grep -Eq "not checked|could not re-read" || hk_bad="$hk_bad linked"
  none="$(echo '{}' | CLAUDE_CONFIG_DIR="$w/none" sh -c "$cmd" 2>&1)" && [ -z "$none" ] || hk_bad="$hk_bad unlinked"
done < "$w/gates"
[ $rc = 0 ] && [ -z "$hk_bad" ] && ok "--hooks links every hook and a linked one runs" || bad "--hooks (exit $rc, wrong:$hk_bad): $out"

r="$w/h5/root"; o="$w/h5/outside"; mkdir -p "$r" "$o/agentdir" "$o/gitdir/info"
mkdir -p "$r/p1"; ln -s "$o/agentdir" "$r/p1/.agent"
mkdir -p "$r/p2"; ln -s "$o/gitdir" "$r/p2/.git"
git init -q "$r/p3"; rm -f "$r/p3/.git/info/exclude"; ln -s "$o/exclude" "$r/p3/.git/info/exclude"
git init -q "$r/p4"; ln -s "$o/AGENTS-written.md" "$r/p4/AGENTS.md"
git init -q "$r/p5"; touch "$o/AGENTS-real.md"; ln -s "$o/AGENTS-real.md" "$r/p5/AGENTS.md"
for p in p1 p2 p3 p4 p5; do
  out="$(bash install/install.sh --root "$r" --tool claude-code --project "$r/$p" --profile example --agents-md 2>&1)"; rc=$?
  [ $rc = 2 ] && grep -q "^refused: " <<<"$out" && ok "planted symlink in $p refused (exit 2)" || bad "planted symlink $p (exit $rc): $out"
done
left="$(cd "$o" && find . -mindepth 1 ! -path ./agentdir ! -path ./gitdir ! -path ./gitdir/info ! -name AGENTS-real.md | sort | tr '\n' ' ')"
[ -z "$left" ] && [ ! -s "$o/AGENTS-real.md" ] && ok "nothing written outside --root through a symlink" || bad "written outside --root: $left"

# Cycle 1 review (B3): a refused project destination is found before any skill is linked (no partial install).
r6="$w/h6"; mkdir -p "$r6/p" "$w/h6-out"; ln -s "$w/h6-out" "$r6/p/.agent"
out="$(bash install/install.sh --root "$r6" --tool claude-code --hooks --project "$r6/p" --profile example 2>&1)"; rc=$?
[ $rc = 2 ] && [ ! -e "$r6/.claude/skills" ] && [ ! -e "$r6/.claude/hooks" ] \
  && ok "refused project: nothing installed before the refusal" || bad "partial install before the refusal (exit $rc): $(ls -A "$r6" "$r6/.claude" 2>&1)"
out="$(bash install/install.sh --root "$w/h7" --tool claude-code --project "$w/h7/missing" 2>&1)"; rc=$?
[ $rc = 2 ] && [ ! -e "$w/h7/.claude/skills" ] && ok "--project without --profile: refused before any write" || bad "--project without --profile (exit $rc)"

# a regular profile.md already in the project is a conflict found before the first write
r10="$w/h10"; mkdir -p "$r10/p/.agent"; printf '# house profile\n' > "$r10/p/.agent/profile.md"
out="$(bash install/install.sh --root "$r10" --tool claude-code --project "$r10/p" --profile example --agents-md 2>&1)"; rc=$?
[ $rc = 2 ] && grep -q "profile.md" <<<"$out" && [ ! -e "$r10/.claude/skills" ] && [ "$(cat "$r10/p/.agent/profile.md")" = "# house profile" ] \
  && ok "regular profile.md in the project: refused before any write" || bad "profile conflict (exit $rc): $out"

# a project path of the wrong type (.agent a regular file, .git/info/exclude a folder, AGENTS.md a
# folder) is refused before any write, like a planted link
r11="$w/h11"
mkdir -p "$r11/pa"; printf 'x\n' > "$r11/pa/.agent"
git init -q "$r11/pb"; rm -f "$r11/pb/.git/info/exclude"; mkdir -p "$r11/pb/.git/info/exclude"
git init -q "$r11/pc"; mkdir -p "$r11/pc/AGENTS.md"
for p in pa pb pc; do
  out="$(bash install/install.sh --root "$r11" --tool claude-code --project "$r11/$p" --profile example --agents-md 2>&1)"; rc=$?
  [ $rc = 2 ] && grep -q "^refused: " <<<"$out" && [ ! -e "$r11/.claude/skills" ] \
    && ok "wrong type in project $p: refused before any write" || bad "wrong type $p (exit $rc): $out"
done

# a house skill whose references folder is a link to a shared folder installs whole with --prefix
r12="$w/h12"; mkdir -p "$r12/house/skills/ledger-rules" "$r12/shared"
printf -- '---\nname: ledger-rules\ndescription: House ledger rules. Use when testing.\n---\n# x\n' > "$r12/house/skills/ledger-rules/SKILL.md"
printf 'Run "$SKILLS_DIR/review/scripts/diff_hash.sh" first.\n' > "$r12/shared/commands.md"
ln -s "$r12/shared" "$r12/house/skills/ledger-rules/references"
out="$(bash install/install.sh --root "$r12" --target /skills --prefix sk- --profile-skills "$r12/house" 2>&1)"; rc=$?
lr="$r12/skills/sk-ledger-rules"
[ $rc = 0 ] && [ -f "$lr/.skills-repo-source" ] && [ -d "$lr/references" ] && [ ! -L "$lr/references" ] \
  && grep -q 'SKILLS_DIR/sk-review/' "$lr/references/commands.md" \
  && ok "--prefix with a linked references folder: copied and rewritten" || bad "prefix with linked folder (exit $rc): $out $(ls -la "$lr" 2>&1)"
# a linked folder that loops back is refused, and no half-written skill folder is left
mkdir -p "$r12/house2/skills/loop-rules/docs"
printf -- '---\nname: loop-rules\ndescription: Loop. Use when testing.\n---\n# x\n' > "$r12/house2/skills/loop-rules/SKILL.md"
printf 'Run "$SKILLS_DIR/review/scripts/diff_hash.sh".\n' > "$r12/house2/skills/loop-rules/docs/a.md"
ln -s "$r12/house2/skills/loop-rules" "$r12/house2/skills/loop-rules/docs/back"
out="$(bash install/install.sh --root "$r12" --target /skills2 --prefix sk- --profile-skills "$r12/house2" 2>&1)"; rc=$?
[ $rc = 2 ] && [ ! -e "$r12/skills/sk-loop-rules" ] && [ ! -e "$r12/skills2" ] && ok "--prefix with a looping link: refused, no partial folder" \
  || bad "looping link (exit $rc): $out"
left="$(find "$r12/skills" -maxdepth 1 -name '*.tmp*' | wc -l)"
[ "$left" = 0 ] && ok "--prefix leaves no temporary folder" || bad "temporary folders left: $left"

# Lane entry block: the agent loads a lane skill only when the project instruction file says so.
lines=$(wc -l < install/lane-entry.md)
[ "$lines" -le 15 ] && ok "lane block has $lines lines (at most 15)" || bad "lane block has $lines lines"
# an agent without a Skill tool can still comply: the block says how to load the skill by its SKILL.md
grep -q 'SKILL.md' install/lane-entry.md && ! grep -q 'without that Skill call' install/lane-entry.md \
  && ok "lane block: load the skill by the Skill tool or by its SKILL.md" || bad "lane block demands a Skill tool only"
e="$w/h8/p"; mkdir -p "$e"; printf '# House rules\n\nkeep me\n' > "$e/CLAUDE.md"
bash install/install.sh --root "$w/h8" --tool claude-code --entry "$e" >/dev/null 2>&1
out="$(bash install/install.sh --root "$w/h8" --tool claude-code --entry "$e" 2>&1)"; rc=$?
[ $rc = 0 ] && [ "$(grep -c 'skills-repo:lanes begin' "$e/CLAUDE.md")" = 1 ] && grep -q "^keep me$" "$e/CLAUDE.md" \
  && grep -q '`fast-lane`' "$e/CLAUDE.md" && ok "--entry: one block after a rerun, house text kept" || bad "--entry (exit $rc): $out"
e9="$w/h9/p"; mkdir -p "$e9" "$w/h9-out"; ln -s "$w/h9-out/C.md" "$e9/CLAUDE.md"
out="$(bash install/install.sh --root "$w/h9" --tool claude-code --entry "$e9" 2>&1)"; rc=$?
[ $rc = 2 ] && [ ! -e "$w/h9-out/C.md" ] && [ ! -e "$w/h9/.claude/skills" ] && ok "--entry: planted CLAUDE.md symlink refused" || bad "--entry symlink (exit $rc): $out"
# a CLAUDE.md that is a folder: refused before any write, so no skill is left installed
e10="$w/h10/repo"; mkdir -p "$e10/CLAUDE.md"
out="$(bash install/install.sh --root "$w/h10" --tool claude-code --entry "$e10" 2>&1)"; rc=$?
[ $rc = 2 ] && [ ! -e "$w/h10/.claude/skills" ] && ok "--entry: CLAUDE.md folder refused before install" || bad "--entry folder (exit $rc): $out"

# 12) the SKILLS_DIR fallback line of every installed SKILL.md, evaluated with the variable unset and the folder
#     path as the agent loaded it (a symlink into core/<group>/<skill>), finds the scripts of a skill of ANOTHER group
fb="$w/h12"; iout="$(bash install/install.sh --root "$fb" --tool claude-code 2>&1)"
grep -q '"env": {"SKILLS_DIR": "' <<<"$iout" && grep -q '^export SKILLS_DIR=' <<<"$iout" \
  && ok "installer prints the export and the settings env snippet" || bad "installer SKILLS_DIR output: $iout"
out="$(python3 -I - "$fb/.claude/skills" <<'PY' 2>&1
import os, re, subprocess, sys
d, bad, n = sys.argv[1], [], 0
pat = re.compile(r"\$SKILLS_DIR/([a-z0-9-]+/(?:scripts|references)/[A-Za-z0-9_.-]+)")
for skill in sorted(os.listdir(d)):
    f = os.path.join(d, skill, "SKILL.md")
    if skill.startswith("_") or not os.path.isfile(f):
        continue
    text = open(f, encoding="utf-8").read()
    m = re.search(r'^.*(SKILLS_DIR="\$\{SKILLS_DIR:-.*\}").*$', text, re.M)
    if not m:
        continue
    line = m.group(1).replace("<dir of this SKILL.md>", os.path.join(d, skill))
    got = subprocess.run(["bash", "-c", "unset SKILLS_DIR; " + line + '; printf %s "$SKILLS_DIR"'],
                         capture_output=True, text=True).stdout
    n += 1
    for rel in sorted(set(pat.findall(text))):
        if not os.path.exists(os.path.join(got, rel)):
            bad.append(f"{skill}: {rel} not under {got}")
print(f"{n} skills" if not bad else "; ".join(bad[:4]))
sys.exit(1 if bad or n < 30 else 0)
PY
)"; rc=$?
[ $rc = 0 ] && ok "SKILLS_DIR fallback line resolves across groups through the install symlinks ($out)" || bad "SKILLS_DIR fallback across groups: $out"

# 12) upgrade path of an install made by an older version of the repository
u="$w/h13"; bash install/install.sh --root "$u" --tool claude-code >/dev/null 2>&1
us="$u/.claude/skills"
ln -s "$PWD/core/workflow/old-renamed-skill" "$us/old-renamed-skill"      # ours (points into this repository), target gone
ln -s "$u/nowhere/foreign-skill" "$us/foreign-skill"                         # not ours, dangling
out="$(bash install/install.sh --root "$u" --tool claude-code 2>&1)"; rc=$?
[ $rc = 0 ] && grep -q "stale: .*old-renamed-skill" <<<"$out" && ! grep -q "stale: .*foreign-skill" <<<"$out" && [ -L "$us/old-renamed-skill" ] \
  && ok "rerun reports a stale link of ours and keeps it" || bad "stale report (exit $rc): $out"
out="$(bash install/install.sh --root "$u" --tool claude-code --prune --dry-run 2>&1)"
[ -L "$us/old-renamed-skill" ] && grep -q "would remove stale" <<<"$out" && ok "--prune --dry-run removes nothing" || bad "prune dry-run: $out"
out="$(bash install/install.sh --root "$u" --tool claude-code --prune 2>&1)"; rc=$?
[ $rc = 0 ] && [ ! -e "$us/old-renamed-skill" ] && [ ! -L "$us/old-renamed-skill" ] && [ -L "$us/foreign-skill" ] && [ -L "$us/review" ] \
  && ok "--prune removes only the stale link of ours" || bad "prune (exit $rc): $out"

[ $fails = 0 ] && echo "test-install: ok" || { echo "test-install: $fails failed"; exit 1; }
