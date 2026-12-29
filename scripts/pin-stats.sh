#!/usr/bin/env bash
# Keep a reviewable source snapshot so CI needs no cross-repository token.
set -euo pipefail
cd "$(dirname "$0")/.."
source_dir=${1:?path to blood-stats checkout}
rev=$(git -C "$source_dir" rev-parse --verify "${2:-HEAD}^{commit}")
mkdir -p subjects
temp=$(mktemp -d subjects/pin.XXXXXX)
trap 'rm -rf "$temp"' EXIT
git -C "$source_dir" archive "$rev" stats bridge workspace.blood bindings LICENSE NOTICE licenses | tar -xf - -C "$temp"
echo "$rev" >"$temp/REVISION"
(cd "$temp" && find . -type f | LC_ALL=C sort | xargs shasum -a 256) >"$temp.sha"
mv "$temp.sha" "$temp/SHA256SUMS"
rm -rf subjects/blood-stats
mv "$temp" subjects/blood-stats
