#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PROFILE=${1:-standard}
case "$PROFILE" in
  quick|standard|large) ;;
  *) echo 'Usage: ./run.sh [quick|standard|large]' >&2; exit 2 ;;
esac
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
scripts/prepare.sh
scripts/compile.sh
python3 run.py
python3 workloads/bindings.py
python3 workloads/finance.py "$PROFILE"
python3 workloads/native.py
node report24.mjs
python3 dashboard.py
