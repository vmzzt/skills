#!/usr/bin/env bash
# Generate the SBOM of a project folder (CycloneDX JSON by default) with syft: the local binary when
# installed, else the syft container image (read-only mount, no network needed for a lockfile scan).
#
# Usage: sbom.sh <project dir> [--out <file>] [--format cyclonedx-json|spdx-json]
#                [--image <syft image>]
#   --out    default sbom.cdx.json, or sbom.spdx.json with --format spdx-json
#   --image  default docker.io/anchore/syft:v1.57.2 (pin by digest in CI)
# Run it on the target branch and on the change and diff the two; the components the change adds are
# the ones to read (known vulnerabilities: osv-scanner scan source -L <file>).
# Exit: 0 written with at least one package, 4 NOT COVERED (no syft and no docker, syft failed, or no
# package read; the CI actions syft also lists do not count), 2 usage error.
set -uo pipefail
DIR=""; OUT=""; FORMAT="cyclonedx-json"; IMAGE="docker.io/anchore/syft:v1.57.2"
need() { [ $# -ge 2 ] && [ -n "$2" ] || { echo "sbom: $1 needs a value (see --help)" >&2; exit 2; }; }
while [ $# -gt 0 ]; do
  case "$1" in
    --out) need "$@"; OUT="$2"; shift 2 ;;
    --format) need "$@"; FORMAT="$2"; shift 2 ;;
    --image) need "$@"; IMAGE="$2"; shift 2 ;;
    -h|--help) sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    -*) echo "sbom: unknown option: $1 (see --help)" >&2; exit 2 ;;
    *) [ -z "$DIR" ] || { echo "sbom: only one <project dir>, got also: $1 (see --help)" >&2; exit 2; }
       DIR="$1"; shift ;;
  esac
done
[ -n "$DIR" ] || { echo "sbom: missing <project dir> (see --help)" >&2; exit 2; }
[ -d "$DIR" ] || { echo "sbom: not a folder: $DIR" >&2; exit 2; }
case "$FORMAT" in cyclonedx-json|spdx-json) ;; *) echo "sbom: --format must be cyclonedx-json or spdx-json" >&2; exit 2 ;; esac
[ -n "$OUT" ] || case "$FORMAT" in spdx-json) OUT="sbom.spdx.json" ;; *) OUT="sbom.cdx.json" ;; esac
DIR="$(cd "$DIR" && pwd)"
if command -v syft >/dev/null; then
  syft scan "dir:$DIR" -o "$FORMAT=$OUT" -q || { echo "sbom: syft failed" >&2; exit 4; }
elif command -v docker >/dev/null && docker info >/dev/null 2>&1; then
  OUTDIR="$(cd "$(dirname "$OUT")" && pwd)"; NAME="$(basename "$OUT")"
  docker run --rm --network none -v "$DIR:/src:ro" -v "$OUTDIR:/out" "$IMAGE" \
    scan dir:/src -o "$FORMAT=/out/$NAME" -q || { echo "sbom: syft container failed (image present? pull it once with network)" >&2; exit 4; }
else
  echo "verdict: NOT COVERED (no syft and no docker)" >&2; exit 4
fi
# every package of both formats carries a package URL (pkg:<type>/<name>); pkg:github is a CI action
# (count, never `grep -q`: it closes the pipe early and pipefail reads the SIGPIPE as a failure)
[ "$(grep -Eo '"pkg:[a-z0-9.+-]+/' "$OUT" | grep -cv '"pkg:github/')" -gt 0 ] || { echo "verdict: NOT COVERED (syft read no package in $DIR: no lockfile it knows?)" >&2; exit 4; }
echo "sbom: $OUT ($FORMAT)"
