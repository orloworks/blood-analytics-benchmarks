#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export BLOOD_TOOLCHAIN=local
case "$(uname -s)" in
  Darwin) ext=dylib ;;
  Linux) ext=so ;;
  *) echo "Native tests require macOS or Linux" >&2; exit 1 ;;
esac
for key in base next; do
  if [[ "$key" == base ]]; then
    compiler=${BASE:-$(scripts/compiler.sh 0.0.25)}
  else
    compiler=${NEXT:-$(scripts/compiler.sh 0.0.26)}
  fi
  out="$PWD/build/$key"
  mkdir -p "$out"
  "$compiler" --version | tee "$out/version.txt"
  (
    cd build/stats-src
    "$compiler" check
    "$compiler" test --release
    "$compiler" build bridge --release --emit cdylib -o "$out/stats.$ext" --emit-header "$out/stats.h"
    "$compiler" build bridge --release --emit cdylib --target wasm32-unknown-unknown -o "$out/stats.wasm"
    grep -E '^extern .+ (variance_|tails_|bs_)' "$out/stats.h" | LC_ALL=C sort >"$out/abi.txt"
    diff -u ../../workloads/abi.txt "$out/abi.txt"
  )
  (
    cd build/risk
    "$compiler" test --release
    "$compiler" build risk --release --emit cdylib --emit-header "$out/nq.h" -o "$out/nq.$ext"
    "$compiler" build risk --release --emit cdylib --target wasm32-unknown-unknown -o "$out/nq.wasm"
  )
done
