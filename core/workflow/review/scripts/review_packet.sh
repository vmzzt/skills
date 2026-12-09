#!/usr/bin/env bash
# Build the review packet for a worktree: merge-base, diff (untracked files included), file list,
# diff hash and hotspots. Read-only on the repository (does not fetch, does not touch the index).
#
# Usage: review_packet.sh <worktree> <base-ref> <out-dir>
#   base-ref: e.g. origin/dev. Fetch it yourself first and check the fetch exit code.
# Output files in <out-dir>: merge-base.txt head.txt diff.patch files.txt stat.txt diff.sha256 hotspots.txt
# diff.sha256 is the code-state hash from diff_hash.sh (stable across commit, changes with any code change).
case "${1:-}" in -h|--help) sed -n '2,/^[^#]/s/^# \{0,1\}//p' "$0"; exit 0 ;; esac
set -u
if [ "$#" -ne 3 ]; then
  echo "usage: $0 <worktree> <base-ref> <out-dir>" >&2
  exit 2
fi
wt=$1; base=$2; out=$3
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
git -C "$wt" diff --stat "$mb" >"$out/stat.txt"

"$(dirname "$0")/diff_hash.sh" "$wt" "$mb" >"$out/diff.sha256" || { echo "diff hash failed" >&2; exit 2; }

cut -f2- "$out/files.txt" | grep -Ei \
  -e '(^|/)(migrations?|schema|db)/' -e '\.sql$' \
  -e '^\.github/|\.gitlab-ci|Jenkinsfile|azure-pipelines' \
  -e '(package-lock\.json|pnpm-lock\.yaml|yarn\.lock|poetry\.lock|uv\.lock|Cargo\.lock|packages\.lock\.json)$' \
  -e '(^|/)\.env|env\.validation|config/' \
  -e 'auth|permission|policy|guard|middleware|session|token|crypto|sign' \
  -e 'Dockerfile|compose|k8s|helm|kustomiz|terraform|\.tf$|deploy|vercel\.json' \
  -e '(^|/)VERSION$|version\.' >"$out/hotspots.txt" || true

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
echo "packet:     $out"
