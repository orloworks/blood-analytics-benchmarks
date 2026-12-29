#!/usr/bin/env bash
# Stage source files only. No project installers or untracked local artifacts.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build
rev=70586b5467a0f0887749b3395a48aaf207bc7918
if [[ -z ${NANUQUANT_SRC:-} ]]; then
  file="build/nanuquant-$rev.tar.gz"
  if [[ ! -f "$file" ]]; then
    curl -fsSL --retry 3 "https://codeload.github.com/orloworks/nanuquant-blood/tar.gz/$rev" -o "$file.part"
    mv "$file.part" "$file"
  fi
  echo "088f302c8cd5017566da975b465df4c5d5149be558b7cc223ae26c3b7388926b  $file" | shasum -a 256 -c -
  rm -rf build/nanuquant
  mkdir build/nanuquant
  tar -xzf "$file" --strip-components=1 -C build/nanuquant
  NANUQUANT_SRC=build/nanuquant
else
  rev="local"
fi
if [[ -z ${STATS_SRC:-} ]]; then
  STATS_SRC=subjects/blood-stats
  (cd "$STATS_SRC" && shasum -a 256 -c SHA256SUMS >/dev/null)
  stats_rev=$(cat "$STATS_SRC/REVISION")
else
  stats_rev="local"
fi
rm -rf build/stats-src build/risk
mkdir -p build/stats-src build/risk
cp -R "$STATS_SRC"/{stats,bridge,bindings,workspace.blood} build/stats-src/
cp "$NANUQUANT_SRC"/library/*.blood "$NANUQUANT_SRC/risk/lib.blood" build/risk/
echo "$rev" >build/nanuquant-revision
echo "$stats_rev" >build/stats-revision
