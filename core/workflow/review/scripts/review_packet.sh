#!/usr/bin/env bash
# Build the review packet for a worktree: merge-base, diff (untracked files included), file list,
# diff hash and hotspots. Read-only on the repository (does not fetch, does not touch the index).
#
# Usage: review_packet.sh <worktree> <base-ref> <out-dir> [records-dir]
#   base-ref: e.g. origin/dev. Fetch it yourself first and check the fetch exit code.
#   records-dir: folder of the record line this script prints last (default: <git common dir>/review-records).
#     Nothing may be written in the .git: a folder outside the repository.
# Output files in <out-dir>: merge-base.txt head.txt diff.patch files.txt stat.txt diff.sha256 hotspots.txt
#   modes-and-hidden.txt
# modes-and-hidden.txt is the static inventory of the whole diff, read before any checkout or run:
# executable bit, symlink, submodule, binary blob, bidi and zero-width controls, Greek or Cyrillic
# look-alikes, git filters, and platform hotspots (path, CRLF, file lock). Only added lines count.
# It says `none` when nothing matched; each line is a lead for the reviewer, not a verdict.
# diff.sha256 is the code-state hash from diff_hash.sh (stable across commit, changes with any code change).
case "${1:-}" in -h|--help) sed -n '2,/^[^#]/s/^# \{0,1\}//p' "$0"; exit 0 ;; esac
set -u
if [ "$#" -ne 3 ] && [ "$#" -ne 4 ]; then
  echo "usage: $0 <worktree> <base-ref> <out-dir> [records-dir]" >&2
  exit 2
fi
wt=$1; base=$2; out=$3
# git refreshes .git/index on a diff or a status, also in the hash script below: off, so read-only is true
n=${GIT_CONFIG_COUNT:-0}
export GIT_OPTIONAL_LOCKS=0 GIT_CONFIG_COUNT=$((n + 1)) "GIT_CONFIG_KEY_$n=diff.autoRefreshIndex" "GIT_CONFIG_VALUE_$n=false"
git -C "$wt" rev-parse --is-inside-work-tree >/dev/null 2>&1 || { echo "not a git worktree: $wt" >&2; exit 2; }
git -C "$wt" rev-parse --verify --quiet "$base" >/dev/null || { echo "base ref not found: $base (fetch it first)" >&2; exit 2; }
mkdir -p "$out"

mb=$(git -C "$wt" merge-base HEAD "$base") || { echo "no merge-base with $base" >&2; exit 2; }
echo "$mb" >"$out/merge-base.txt"
git -C "$wt" rev-parse HEAD >"$out/head.txt"

# tracked changes against the merge-base (committed and uncommitted)
git -C "$wt" diff --no-color --no-ext-diff "$mb" >"$out/diff.patch"
# untracked files (not ignored), appended as new-file diffs without touching the index
git -C "$wt" ls-files --others --exclude-standard -z | while IFS= read -r -d '' f; do
  (cd "$wt" && git diff --no-color --no-index -- /dev/null "$f") >>"$out/diff.patch"
done

{
  git -C "$wt" diff --name-status "$mb"
  git -C "$wt" ls-files --others --exclude-standard | sed 's/^/A\t/'
} | sort -u -k2 >"$out/files.txt"
# counted from the patch, so the untracked files of files.txt are in the size too
# (from /: inside a subfolder of a repository git apply drops the paths outside that folder)
: >"$out/stat.txt"
if [ -s "$out/diff.patch" ] && ! git -C / apply --stat <"$out/diff.patch" >"$out/stat.txt"; then
  git -C "$wt" diff --stat "$mb" >"$out/stat.txt"
  echo "not covered: untracked files are not counted here" >>"$out/stat.txt"
fi

"$(dirname "$0")/diff_hash.sh" "$wt" "$mb" >"$out/diff.sha256" || { echo "diff hash failed" >&2; exit 2; }

cut -f2- "$out/files.txt" | grep -Ei \
  -e '(^|/)(migrations?|schema|db)/' -e '\.sql$' \
  -e '^\.github/|\.gitlab-ci|Jenkinsfile|azure-pipelines' \
  -e '(package-lock\.json|pnpm-lock\.yaml|yarn\.lock|poetry\.lock|uv\.lock|Cargo\.lock|packages\.lock\.json)$' \
  -e '(^|/)\.env|env\.validation|config/' \
  -e 'auth|permission|policy|guard|middleware|session|token|crypto|sign' \
  -e 'Dockerfile|compose|k8s|helm|kustomiz|terraform|\.tf$|deploy|vercel\.json' \
  -e '(^|/)VERSION$|version\.' >"$out/hotspots.txt" || true

# static inventory of the whole diff (modes, hidden content, filters, platform hotspots)
export LC_ALL=C.UTF-8
mh="$out/modes-and-hidden.txt"
: >"$mh"
added=$(grep -a '^+' "$out/diff.patch" | grep -av '^+++ ' || true)
{
  grep -aE '^(new file mode|new mode|old mode) (100755|120000|160000)$' "$out/diff.patch" | sed 's/^/mode: /'
  grep -aE '^\+Subproject commit ' "$out/diff.patch" | sed 's/^/submodule: /'
  grep -aE '^Binary files .* differ$|^GIT binary patch$' "$out/diff.patch" | sed 's/^/binary: /'
  printf '%s\n' "$added" | grep -aP '[\x{202A}-\x{202E}\x{2066}-\x{2069}]' | cut -c1-120 | sed 's/^/bidi control: /'
  printf '%s\n' "$added" | grep -aP '[\x{200B}-\x{200D}\x{2060}\x{FEFF}]' | cut -c1-120 | sed 's/^/zero-width: /'
  printf '%s\n' "$added" | grep -aP '[\x{0370}-\x{03FF}\x{0400}-\x{04FF}]' | cut -c1-120 | sed 's/^/homoglyph candidate: /'
  cut -f2- "$out/files.txt" | grep -E '(^|/)(\.gitattributes|\.gitmodules)$' | sed 's/^/git config file: /'
  grep -aE '^\+.*(filter|diff|merge)[ ]*=' "$out/diff.patch" | grep -a -B0 -E 'filter|textconv|driver' | sed 's/^/filter: /'
  # a path with a backslash (drive, quoted separator, UNC, dir\\file), never an escaped regex such as "\\d+"
  printf '%s\n' "$added" | grep -aE -e 'canonicaliz|realpath|os\.sep|path\.sep|PathSeparator|flock|lockf|LockFile' \
    -e '(^|[^A-Za-z])[A-Za-z]:\\' -e "[\"'\`]\\\\\\\\[\"'\`]" -e '\\\\\\\\[A-Za-z0-9]' -e '[A-Za-z0-9_.-]{2,}\\\\[A-Za-z0-9_.-]{2,}' | cut -c1-120 | sed 's/^/platform: /'
  printf '%s\n' "$added" | grep -aP '\r$' | cut -c1-60 | sed 's/^/platform: CRLF line ending: /'
} >>"$mh" || true
[ -s "$mh" ] || echo "none" >"$mh"

deleted_tests=$(grep -E '^D' "$out/files.txt" | grep -Ei 'test|spec' || true)
if [ -n "$deleted_tests" ]; then
  echo "deleted test files:" >>"$out/hotspots.txt"
  echo "$deleted_tests" >>"$out/hotspots.txt"
fi

echo "merge-base: $mb"
echo "head:       $(cat "$out/head.txt")"
echo "files:      $(wc -l <"$out/files.txt")"
echo "diff hash:  $(cat "$out/diff.sha256")"
echo "hotspots:   $(grep -vc '^deleted test files:' "$out/hotspots.txt" || true)"
echo "hidden:     $(grep -vc '^none$' "$out/modes-and-hidden.txt" || true) lead(s) in modes-and-hidden.txt"
echo "packet:     $out"
[ -z "$(git -C "$wt" status --porcelain --ignore-submodules=none)" ] || echo "commit first (no push): the record refuses uncommitted work"
records=${4:-$(git -C "$wt" rev-parse --path-format=absolute --git-common-dir)/review-records}
echo "record: fill VERDICT (block, merge-with-fixes, merge), ROUND (1, 2), RISK (R0 to R3) and NAMES (one per reviewer, by comma);"
echo "one --follow-up per finding left for later, with its severity and owner, in one of these forms (a merge takes Important only in round 2):"
echo "later: 'Important: ITEM - OWNER'"
echo "later: 'Optional: ITEM - OWNER'"
printf '%q %q record --hash %s --verdict VERDICT --round ROUND --risk RISK --reviewers NAMES --repo %q --base %q --except %s --except %s\n' \
  "$(cd "$(dirname "$0")" && pwd)/review_record.py" "$records" "$(cat "$out/diff.sha256")" "$(cd "$wt" && pwd)" "$base" "'tests/**'" "'docs/**'"
