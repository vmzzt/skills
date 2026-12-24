#!/usr/bin/env bash
# Links this repository into agent tools by symlink (a git pull updates every agent).
# Already installed and updating? Read install/UPGRADING.md (stale links, --prune, compatibility rules).
#
# Usage:
#   install/install.sh --dry-run                       show the full plan, write nothing
#   install/install.sh --root /tmp/x                   install under a fake HOME (/tmp/x/.claude/skills, /tmp/x/.agents/skills)
#   install/install.sh --confirm                       install for real in $HOME (only with the owner OK)
# Options:
#   --tool claude-code|codex           repeatable; default: both. claude-code -> ~/.claude/skills
#                                      (or $CLAUDE_CONFIG_DIR/skills), codex -> ~/.agents/skills (the
#                                      user skills folder Codex scans; checked against the official
#                                      docs on 2026-12-08, see README "Where agents look")
#   --target DIR                       repeatable; any other skills folder (for example of another
#                                      agent). With --root, DIR is taken relative to the root
#   --profile-skills DIR               repeatable; also link DIR/skills/* (a profile folder, in this
#                                      repository or private, outside git)
#   --hooks                            also link the optional Claude Code hooks of harness/ (guard, prompt log, skill gates) into
#                                      <claude config dir>/hooks (merge harness/settings.example.json by hand)
#   --project REPO --profile NAME|DIR  link a project profile into REPO/.agent/ (profile.md, skills/);
#                                      NAME is a folder of profiles/, DIR any profile folder
#   --agents-md                        with --project: also write REPO/AGENTS.md from the profile
#                                      (tools/generate-agents.py), only if REPO/AGENTS.md does not exist
#                                      (created with O_EXCL|O_NOFOLLOW: never written through a link)
#   --entry REPO                       write the lane entry block (install/lane-entry.md, at most 15
#                                      lines) into REPO/CLAUDE.md (tool claude-code) and REPO/AGENTS.md
#                                      (tool codex), between its begin and end markers: a rerun replaces
#                                      the block, the rest of the file is kept, a missing file is created.
#                                      Without it an agent rarely loads a skill for a small task
#   --prefix P                         install every skill as P<name> (for example --prefix sk- gives
#                                      sk-review). Use it when the skills folder already has a skill
#                                      with a core name. Each installed SKILL.md is then a generated
#                                      copy that says the prefix, and every file that runs
#                                      "$SKILLS_DIR/<skill>/..." (SKILL.md, references, _adapters) is a
#                                      copy with "$SKILLS_DIR/P<skill>/"; rerun the installer after git pull
#   --roles TOOL                       with --target: which role table (install/roles.TOOL.yaml) to link as _roles.yaml
#   --prune                            remove stale entries of this repository: a link (or generated prefixed
#                                      copy) whose skill was renamed or removed. Without it a rerun only reports
#                                      them as "stale". A foreign entry is never touched
#   --allow-collision                  finish with exit 0 even when a name is taken by a foreign skill
#
# Built-in command collision: a core skill named like a built-in command of Claude Code (today: ship) may not
# load. With --confirm, the installer writes "skillOverrides": {"ship-local": "off"} in the settings.json of
# the Claude Code config folder and says what it wrote (the file is created 0600); with --dry-run, or with
# --root and no --confirm, it only prints the line. A rule that
# already exists is never changed or removed (tools/builtin-override.py, list in install/builtin-commands.txt).
#
# What goes where: every target gets core/*/* and adapters/ as <target>/_adapters, the role table of
# the tool as <target>/_roles.yaml (read by deliver-task), every role table as <target>/_roles.<tool>.yaml
# and the stage policy as <target>/_stages.yaml (read by ship-wave), the speech model table as
# <target>/_speech.yaml (read by audio-transcription), plus the skills of each --profile-skills
# folder. Two targets that are the same folder (symlink) are installed once.
# Rule: an entry that did not come from this repository (or a given profile folder) is never removed:
# it is reported as "skip" and left alone. A skipped skill name is a COLLISION: other skills call it by
# name and would load the foreign one, so the run ends with exit 3 and the fix (--prefix).
# With --root, every write stays inside the root: the final resolved path of each write (skills folder,
# hooks, REPO/.agent, REPO/.git/info/exclude, REPO/AGENTS.md) is checked, so a symlink in the
# project cannot carry a write outside. In any mode, a project destination that is a symlink the kit did
# not create (REPO/.agent, .agent/<entry>, .git/info, .git/info/exclude, AGENTS.md) is refused (exit 2).
# Needs bash 4 or newer (associative arrays, mapfile): macOS ships bash 3.2 as /bin/bash, so there run it
# as `bash install/install.sh` with a newer bash first on the PATH (Homebrew bash).
if [ -z "${BASH_VERSINFO:-}" ] || [ "${BASH_VERSINFO[0]}" -lt 4 ]; then
  echo "install.sh: needs bash 4 or newer (this is ${BASH_VERSION:-not bash}); on macOS install a newer bash (Homebrew) and run: bash install/install.sh ..." >&2
  exit 2
fi
set -euo pipefail
here="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
dry=0; root=""; confirm=0; hooks=0; agents_md=0; project=""; entry=""; profile=""; prefix=""; roles=""; allow_collision=0; prune=0
declare -a tools=() targets=() pskills=()
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) dry=1 ;;
    --root) shift; root="${1:?--root needs a folder}" ;;
    --confirm) confirm=1 ;;
    --tool) shift; tools+=("${1:?--tool needs a name}") ;;
    --target) shift; targets+=("${1:?--target needs a folder}") ;;
    --profile-skills) shift; pskills+=("$(readlink -f "${1:?--profile-skills needs a folder}")") ;;
    --hooks) hooks=1 ;;
    --project) shift; project="${1:?--project needs a folder}" ;;
    --profile) shift; profile="${1:?--profile needs a name or folder}" ;;
    --agents-md) agents_md=1 ;;
    --entry) shift; entry="${1:?--entry needs a project folder}" ;;
    --prefix) shift; prefix="${1:?--prefix needs a text, for example sk-}" ;;
    --roles) shift; roles="${1:?--roles needs a tool with a table in install/roles.<tool>.yaml}" ;;
    --prune) prune=1 ;;
    --allow-collision) allow_collision=1 ;;
    -h|--help) sed -n '2,/^set /s/^# \{0,1\}//p' "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done
if [ -n "$prefix" ] && ! [[ "$prefix" =~ ^[a-z0-9][a-z0-9-]*$ ]]; then
  echo "bad --prefix '$prefix': lowercase letters, digits and '-' only (for example sk-)" >&2; exit 2
fi
[ -z "$roles" ] || { [[ "$roles" =~ ^[a-z0-9-]+$ ]] && [ -f "$here/install/roles.$roles.yaml" ]; } || { echo "bad --roles '$roles' (a tool with install/roles.<tool>.yaml)" >&2; exit 2; }
if [ "$dry" = 0 ] && [ -z "$root" ] && [ "$confirm" = 0 ]; then
  echo "refused: real install needs --confirm (owner OK). Use --dry-run or --root DIR to test." >&2; exit 2
fi
if [ -n "$root" ]; then
  [ "$dry" = 1 ] || mkdir -p "$root"
  root="$(readlink -m "$root")"
fi
base="${root:-$HOME}"
inside_root() {  # with --root, a path must resolve inside it
  [ -z "$root" ] && return 0
  local p; p="$(readlink -m "$1")"
  [[ "$p" == "$root" || "$p" == "$root"/* ]]
}
safe_write() {  # safe_write PATH WHAT: refuse (exit 2) a write whose final path (the folder resolved, plus
  # the entry name) is outside --root. The entry itself is not followed: a link the kit made stays valid.
  local f; f="$(readlink -m "$(dirname "$1")")/$(basename "$1")"
  [ -z "$root" ] || [[ "$f" == "$root"/* ]] || { echo "refused: $2 $1 resolves to $f, outside --root $root" >&2; exit 2; }
}
no_link() {  # no_link PATH WHAT: refuse (exit 2) a destination that is a symlink
  if [ -L "$1" ]; then echo "refused: $2 $1 is a symlink the kit did not create (-> $(readlink "$1"))" >&2; exit 2; fi
}
is_type() {  # is_type PATH d|f WHAT: an existing PATH must be a folder (d) or a regular file (f), else exit 2
  [ -e "$1" ] || [ -L "$1" ] || return 0
  if [ "$2" = d ] && [ ! -d "$1" ]; then echo "refused: $3 $1 exists and is not a folder (nothing was installed)" >&2; exit 2; fi
  if [ "$2" = f ] && [ ! -f "$1" ]; then echo "refused: $3 $1 exists and is not a regular file (nothing was installed)" >&2; exit 2; fi
  return 0
}
[ ${#tools[@]} -gt 0 ] || [ ${#targets[@]} -gt 0 ] || tools=(claude-code codex)
claude_dir="${CLAUDE_CONFIG_DIR:-$base/.claude}"
agents_dir="$base/.agents"
if [ -n "$root" ]; then claude_dir="$base/.claude"; fi
declare -a dests=()
declare -A dest_roles=()
for t in "${tools[@]}"; do
  case "$t" in
    claude-code) dests+=("$claude_dir/skills"); dest_roles["$claude_dir/skills"]=claude-code ;;
    codex) dests+=("$agents_dir/skills"); dest_roles["$agents_dir/skills"]=codex ;;
    *) echo "unknown tool: $t (claude-code or codex; use --target for others)" >&2; exit 2 ;;
  esac
done
for d in "${targets[@]}"; do
  if [ -n "$root" ] && [[ "$d" != "$root"/* ]]; then d="$root/${d#/}"; fi
  dests+=("$d"); [ -n "$roles" ] && dest_roles["$d"]="$roles"
done
for d in "${dests[@]}"; do inside_root "$d" || { echo "refused: $d is outside --root $root" >&2; exit 2; }; done

profile_dir() {  # name or path -> profile folder
  case "$1" in
    /*|./*|../*|~*) readlink -m "$1" ;;
    *) echo "$here/profiles/$1" ;;
  esac
}
skills_of() {  # skill folders (one level, with SKILL.md) under each argument
  local d s
  for d in "$@"; do for s in "$d"/*/; do [ -f "$s/SKILL.md" ] && echo "${s%/}"; done; done
}
MARK=".skills-repo-source"  # inside a generated (prefixed) skill folder: the source folder it copies
from_us() {  # is this existing entry a link into the repository or a given profile folder?
  local t p
  if [ -d "$1" ] && [ ! -L "$1" ] && [ -f "$1/$MARK" ]; then t="$(cat "$1/$MARK")"
  else [ -L "$1" ] || return 1; t="$(readlink -f "$1" 2>/dev/null || true)"; fi
  [[ "$t" == "$here"/* ]] && return 0
  for p in "${pskills[@]}"; do [[ "$t" == "$p"/* ]] && return 0; done
  return 1
}
n_new=0; n_same=0; n_skip=0
declare -a collisions=(); track=0  # track=1 while installing skills: a skip there is a name collision
verb() { [ "$dry" = 1 ] && echo "to link" || echo "linked"; }
link() {  # link SRC DEST
  local src="$1" dest="$2"
  if [ -L "$dest" ] && [ "$(readlink -f "$dest")" = "$(readlink -f "$src")" ]; then
    n_same=$((n_same+1)); return
  fi
  if [ -e "$dest" ] || [ -L "$dest" ]; then
    if from_us "$dest"; then
      if [ "$dry" = 1 ]; then echo "  relink $(basename "$dest") -> $src"; else rm "$dest"; ln -s "$src" "$dest"; fi
      n_new=$((n_new+1)); return
    fi
    echo "  skip $dest: exists and did not come from this repository"; n_skip=$((n_skip+1))
    if [ "$track" = 1 ]; then collisions+=("$dest"); fi
    return 0
  fi
  if [ "$dry" = 1 ]; then echo "  link $(basename "$dest") -> $src"
  else mkdir -p "$(dirname "$dest")"; ln -s "$src" "$dest"; fi
  n_new=$((n_new+1))
}

stale_entries() {  # stale_entries DEST: entries of ours whose skill the repository renamed or removed (upgrade path)
  local e t n=0
  for e in "$1"/*; do
    if [ -L "$e" ] && [ ! -e "$e" ]; then t="$(readlink "$e")"; [[ "$t" == "$here"/* ]] || continue
    elif [ -d "$e" ] && [ ! -L "$e" ] && [ -f "$e/$MARK" ]; then t="$(cat "$e/$MARK")"; [[ "$t" == "$here"/* ]] && [ ! -d "$t" ] || continue
    else continue; fi
    n=$((n+1))
    if [ "$prune" = 1 ] && [ "$dry" = 1 ]; then echo "  would remove stale $(basename "$e") (was $t)"
    elif [ "$prune" = 1 ]; then rm -rf -- "$e"; echo "  removed stale $(basename "$e") (was $t)"
    else echo "  stale: $(basename "$e") (its skill is gone from this repository; --prune removes it)"; fi
  done
  return 0
}

prefixed() {  # prefixed SRC DEST: a real folder that mirrors SRC; files that name "$SKILLS_DIR/<skill>/"
  # are copied with the prefix (P<skill>), the rest are links; SKILL.md also gets the prefix note
  local src="$1" dest="$2"
  if [ -e "$dest" ] || [ -L "$dest" ]; then
    if [ -d "$dest" ] && [ ! -L "$dest" ] && [ -f "$dest/$MARK" ] && from_us "$dest"; then
      [ "$dry" = 1 ] || rm -rf "$dest"
    elif from_us "$dest"; then [ "$dry" = 1 ] || rm "$dest"
    else echo "  skip $dest: exists and did not come from this repository"; n_skip=$((n_skip+1)); collisions+=("$dest"); return 0; fi
  fi
  n_new=$((n_new+1))
  if [ "$dry" = 1 ]; then echo "  generate $(basename "$dest") from $src"; return 0; fi
  python3 -I - "$src" "$dest" "$prefix" "$MARK" "${skill_names[@]}" <<'PY'
import os, re, shutil, sys
src, dest, prefix, mark, *names = sys.argv[1:]
pat = re.compile(r"\$SKILLS_DIR/(" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True)) + r")/")
NOTE = ["> Installed with the prefix `{p}`: every skill this text names (for example `review`) is",
        "> installed as `{p}<name>` (`{p}review`), and a path `<skill>/scripts/<file>` is",
        "> `../{p}<skill>/scripts/<file>` from this folder. Generated copy: edit the repository, not this file."]


def text(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except (UnicodeDecodeError, OSError):
        return None


def needs(path, seen=()):  # a file or folder that names "$SKILLS_DIR/<skill>/" needs a prefixed copy
    if os.path.isdir(path):
        real = os.path.realpath(path)
        if real in seen:
            return False  # a loop: copy() refuses it before anything is published
        return any(needs(os.path.join(path, e), seen + (real,)) for e in os.listdir(path))
    t = text(path)
    return t is not None and bool(pat.search(t))


def rewrite(t):
    return pat.sub(lambda m: "$SKILLS_DIR/" + prefix + m.group(1) + "/", t)


def skill_md(t):
    out, fm = [], False
    for i, line in enumerate(t.split("\n")):
        if i == 0 and line.startswith("---"):
            fm = True
        elif fm and re.match(r"^name:[ ]*", line):
            line = re.sub(r"^name:[ ]*", "name: " + prefix, line)
        elif fm and line.startswith("---"):
            fm = False
            out += [line, ""] + [n.format(p=prefix) for n in NOTE]
            continue
        out.append(line)
    return "\n".join(out)


def copy(s, d, top, seen=()):
    """A folder (or a link to one) that holds a file to rewrite is copied; a linked folder is followed
    once (a link back to a folder above is a loop and stops the install before anything is published)."""
    real = os.path.realpath(s)
    if real in seen:
        sys.exit(f"prefixed install: {s} links back to {real}; a loop is not copied")
    os.makedirs(d)
    for e in sorted(os.listdir(s)):
        sp, dp = os.path.join(s, e), os.path.join(d, e)
        if top and e == "SKILL.md":
            with open(dp, "w", encoding="utf-8") as fh:
                fh.write(rewrite(skill_md(text(sp))))
        elif needs(sp) and os.path.isdir(sp):
            copy(sp, dp, False, seen + (real,))
        elif needs(sp):
            with open(dp, "w", encoding="utf-8") as fh:
                fh.write(rewrite(text(sp)))
            shutil.copymode(sp, dp)
        else:
            os.symlink(os.path.realpath(sp), dp)


# build in a temporary folder next to dest, then publish it with one rename: a failure never leaves a
# half-written skill folder (without the mark, a rerun would take it for a foreign folder)
tmp = f"{dest}.tmp-{os.getpid()}"
try:
    copy(src, tmp, True)
    with open(os.path.join(tmp, mark), "w", encoding="utf-8") as fh:
        fh.write(os.path.realpath(src) + "\n")
    os.rename(tmp, dest)
except BaseException:
    shutil.rmtree(tmp, ignore_errors=True)
    raise
PY
}

# Every destination check runs here, before the first write: a refused project or hooks folder
# never leaves a partial install (skills linked, then exit 2) behind.
if [ "$hooks" = 1 ]; then
  inside_root "$claude_dir/hooks" || { echo "refused: $claude_dir/hooks is outside --root $root" >&2; exit 2; }
fi
if [ -n "$project" ]; then
  [ -n "$profile" ] || { echo "--project needs --profile" >&2; exit 2; }
  inside_root "$project" || { echo "refused: --project $project is outside --root $root" >&2; exit 2; }
  pre_pd="$(profile_dir "$profile")"
  [ -f "$pre_pd/profile.md" ] || { echo "profile.md not found in $pre_pd" >&2; exit 2; }
  no_link "$project/.agent" "project folder"; safe_write "$project/.agent" "project folder"
  is_type "$project" d "project"; is_type "$project/.agent" d "project folder"
  saved=("${pskills[@]}"); pskills+=("$(readlink -f "$pre_pd")")   # the profile folder counts as ours here
  for e in profile.md skills; do
    d="$project/.agent/$e"; safe_write "$d" "project entry"
    if [ -L "$d" ] && ! from_us "$d"; then no_link "$d" "project entry"; fi
    if [ -e "$pre_pd/$e" ] && [ -e "$d" ] && [ ! -L "$d" ]; then
      echo "refused: $d exists and did not come from this repository; move it aside and rerun (nothing was installed)" >&2; exit 2
    fi
  done
  pskills=("${saved[@]}")
  if [ -d "$project/.git" ]; then
    safe_write "$project/.git/info" "git folder"; no_link "$project/.git/info" "git folder"
    no_link "$project/.git/info/exclude" "exclude file"; safe_write "$project/.git/info/exclude" "exclude file"
    is_type "$project/.git/info" d "git folder"; is_type "$project/.git/info/exclude" f "exclude file"
  fi
  if [ "$agents_md" = 1 ]; then
    no_link "$project/AGENTS.md" "AGENTS.md"; safe_write "$project/AGENTS.md" "AGENTS.md"; is_type "$project/AGENTS.md" f "AGENTS.md"
  fi
fi

declare -a entry_files=()
if [ -n "$entry" ]; then
  inside_root "$entry" || { echo "refused: --entry $entry is outside --root $root" >&2; exit 2; }
  [ -d "$entry" ] || { echo "--entry: $entry is not a folder" >&2; exit 2; }
  for t in "${tools[@]}"; do
    case "$t" in claude-code) entry_files+=("$entry/CLAUDE.md") ;; codex) entry_files+=("$entry/AGENTS.md") ;; esac
  done
  [ ${#entry_files[@]} -gt 0 ] || entry_files=("$entry/AGENTS.md")
  for f in "${entry_files[@]}"; do no_link "$f" "entry file"; safe_write "$f" "entry file"; is_type "$f" f "entry file"; done
fi

mapfile -t sources < <(skills_of "$here"/core/*; for p in "${pskills[@]}"; do skills_of "$p/skills"; done)
dup="$(for f in "${sources[@]}"; do basename "$f"; done | sort | uniq -d)"
mapfile -t skill_names < <(for f in "${sources[@]}"; do basename "$f"; done)
if [ -n "$dup" ]; then echo "name collision: $dup" >&2; exit 1; fi
if [ -n "$prefix" ]; then  # every linked folder a prefixed copy follows is checked before the first write
  python3 -I - "${sources[@]}" <<'PY' || { echo "refused: a skill folder links back into itself (nothing was installed)" >&2; exit 2; }
import os, sys
def walk(p, seen):
    real = os.path.realpath(p)
    if real in seen:
        print(f"loop: {p} -> {real}", file=sys.stderr)
        return False
    return all(walk(os.path.join(p, e), seen + (real,)) for e in os.listdir(p)
               if os.path.isdir(os.path.join(p, e)))
sys.exit(0 if all(walk(s, ()) for s in sys.argv[1:]) else 1)
PY
fi
for t in "${tools[@]}"; do  # before the first write: a settings.json that is a link out of --root is refused
  if [ "$t" = claude-code ]; then
    safe_write "$claude_dir/settings.json" "settings.json"
    inside_root "$(readlink -m "$claude_dir/settings.json")" || { echo "refused: settings.json $claude_dir/settings.json resolves to $(readlink -m "$claude_dir/settings.json"), outside --root $root (nothing was installed)" >&2; exit 2; }
  fi
done
for t in "${tools[@]}"; do  # before the first link: a settings.json that cannot be read or written installs nothing
  if [ "$t" = claude-code ] && [ -z "$prefix" ]; then
    flag=(); [ "$confirm" = 1 ] && [ "$dry" = 0 ] && { flag=(--confirm); mkdir -p "$claude_dir"; }
    rootflag=(); [ -n "$root" ] && rootflag=(--root "$root")
    python3 -I "$here/tools/builtin-override.py" --settings "$claude_dir/settings.json" --repo "$here" ${rootflag[@]+"${rootflag[@]}"} ${flag[@]+"${flag[@]}"} \
      || { echo "refused or failed: the built-in command line was not written (see above; nothing was installed)" >&2; exit 2; }
  fi
done
declare -A done_dirs=()
for dest in "${dests[@]}"; do
  real="$(readlink -m "$dest")"
  [ -L "$dest" ] && real="$(readlink -f "$dest")"
  if [ -n "${done_dirs[$real]:-}" ]; then echo "$dest is the same folder as ${done_dirs[$real]}; skipped"; continue; fi
  n_new=0; n_same=0; n_skip=0; track=1
  echo "-> $dest"
  for f in "${sources[@]}"; do
    if [ -n "$prefix" ]; then prefixed "$f" "$dest/$prefix$(basename "$f")"; else link "$f" "$dest/$(basename "$f")"; fi
  done
  if [ -n "$prefix" ]; then prefixed "$here/adapters" "$dest/_adapters"; else link "$here/adapters" "$dest/_adapters"; fi
  r="${dest_roles[$dest]:-}"; [ -n "$r" ] && link "$here/install/roles.$r.yaml" "$dest/_roles.yaml"
  link "$here/install/stages.yaml" "$dest/_stages.yaml"   # stage x risk policy (ship-wave scripts/roles.py)
  link "$here/install/speech.yaml" "$dest/_speech.yaml"   # speech model table (audio-transcription)
  for rt in "$here"/install/roles.*.yaml; do t="${rt##*/roles.}"; link "$rt" "$dest/_roles.${t%.yaml}.yaml"; done
  echo "$dest: $n_new $(verb), $n_same already linked, $n_skip skipped (not from this repository)"; track=0
  stale_entries "$dest"
  done_dirs[$real]="$dest"
done

if [ "$hooks" = 1 ]; then
  hd="$claude_dir/hooks"
  inside_root "$hd" || { echo "refused: $hd is outside --root $root" >&2; exit 2; }
  echo "hooks -> $hd"
  for h in guard prompt_log original_requests skill_reminder entry_gate exit_gate merge_gate promise; do link "$here/harness/$h.py" "$hd/$h.py"; done
  echo "note: settings.json is not edited; merge harness/settings.example.json by hand"
fi
if [ -n "$project" ]; then
  [ -n "$profile" ] || { echo "--project needs --profile" >&2; exit 2; }
  inside_root "$project" || { echo "refused: --project $project is outside --root $root" >&2; exit 2; }
  pd="$(profile_dir "$profile")"
  [ -f "$pd/profile.md" ] || { echo "profile.md not found in $pd" >&2; exit 2; }
  pskills+=("$(readlink -f "$pd")")
  echo "project $project/.agent -> $pd"
  # Every write below is checked on its final resolved path, and a destination symlink that the kit did
  # not create is refused: a link planted in the project (.agent, .git, AGENTS.md) never moves a write.
  no_link "$project/.agent" "project folder"; safe_write "$project/.agent" "project folder"
  for e in profile.md skills; do
    [ -e "$pd/$e" ] || continue
    d="$project/.agent/$e"; safe_write "$d" "project entry"
    if [ -L "$d" ] && ! from_us "$d"; then no_link "$d" "project entry"; fi
    link "$pd/$e" "$d"
  done
  # .agent/ holds local links: never committed. A profile outside this repository is private: AGENTS.md stays out too.
  excl="$project/.git/info/exclude"; patterns=(".agent/")
  [[ "$(readlink -f "$pd")" == "$here"/* ]] || patterns+=("AGENTS.md")
  if [ -d "$project/.git" ]; then
    safe_write "$project/.git/info" "git folder"; no_link "$project/.git/info" "git folder"; no_link "$excl" "exclude file"
    safe_write "$excl" "exclude file"
    for x in "${patterns[@]}"; do
      if ! grep -qxF "$x" "$excl" 2>/dev/null; then
        if [ "$dry" = 1 ]; then echo "  would add $x to $excl"; else mkdir -p "$(dirname "$excl")"; echo "$x" >> "$excl"; fi
      fi
    done
  fi
  if [ "$agents_md" = 1 ]; then
    am="$project/AGENTS.md"; no_link "$am" "AGENTS.md"; safe_write "$am" "AGENTS.md"
    if [ -e "$am" ]; then echo "  AGENTS.md exists in $project, left alone (run tools/generate-agents.py --stdout to compare)"
    elif [ "$dry" = 1 ]; then echo "  would write $am from $pd/profile.md"
    else
      # generate to stdout (source path relative to the project), then create the file with
      # O_EXCL|O_NOFOLLOW: a link planted between the check and the write makes it fail, never follow.
      text="$(cd "$project" && python3 -I "$here/tools/generate-agents.py" --profile "$pd" --stdout)" || exit 1
      python3 -I -c 'import os,sys
fd = os.open(sys.argv[1], os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
os.write(fd, (sys.argv[2] + "\n").encode()); os.close(fd); print("wrote", sys.argv[1])' "$am" "$text"
    fi
  fi
fi
for f in "${entry_files[@]}"; do
  if [ "$dry" = 1 ]; then echo "  would write the lane block into $f"; continue; fi
  # Replace the marked block or append it; the file is opened with O_NOFOLLOW, so a link planted
  # after the check above makes the write fail instead of following it.
  python3 -I - "$here/install/lane-entry.md" "$f" "$prefix" <<'PY' || exit 1
import os, re, sys
block = open(sys.argv[1], encoding="utf-8").read().strip("\n")
prefix = sys.argv[3]
if prefix:
    block = re.sub(r"`(fast-lane|deliver-task)`", lambda m: "`" + prefix + m.group(1) + "`", block)
path = sys.argv[2]
try:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, encoding="utf-8") as fh:
        text = fh.read()
except FileNotFoundError:
    text = ""
pat = re.compile(r"<!-- skills-repo:lanes begin.*?<!-- skills-repo:lanes end -->", re.S)
if pat.search(text):
    new = pat.sub(lambda m: block, text, count=1)
else:
    new = (text.rstrip("\n") + "\n\n" if text.strip() else "") + block + "\n"
fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o644)
with os.fdopen(fd, "w", encoding="utf-8") as fh:
    fh.write(new)
print("lane block ->", path)
PY
done
echo
for dest in "${dests[@]}"; do
  echo "export SKILLS_DIR=\"$dest\"   # adapter commands use it (adapters/<language>/README.md)"
  echo "  or, for an agent that reads a settings file (merge by hand, like the hook): {\"env\": {\"SKILLS_DIR\": \"$dest\"}}"
done
[ -n "$prefix" ] && echo "note: --prefix $prefix installs generated SKILL.md copies; rerun this command after git pull"
if [ ${#collisions[@]} -gt 0 ]; then
  {
    echo
    echo "WARNING: NAME COLLISION. These entries already exist and did not come from this repository, so"
    echo "they were NOT installed:"
    for c in "${collisions[@]}"; do echo "  - $c"; done
    echo "The core skills call each other by name: an agent would load the foreign skill in their place."
    echo "Fix: rerun with --prefix sk- (every skill becomes sk-<name>), or remove the foreign entries."
  } >&2
  [ "$allow_collision" = 1 ] || exit 3
fi
exit 0
