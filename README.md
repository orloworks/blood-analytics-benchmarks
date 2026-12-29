# Blood Analytics Benchmarks

[![Compatibility](https://github.com/orloworks/blood-analytics-benchmarks/actions/workflows/check.yml/badge.svg)](https://github.com/orloworks/blood-analytics-benchmarks/actions/workflows/check.yml)

Measure what changes when you change a numerical algorithm, the compiler, or
the way an application calls it. Every run tests two Blood compilers on native
code and WebAssembly, checks results independently and produces a portable
HTML report with raw samples.

The first workloads are [Blood Stats](https://github.com/orloworks/blood-stats)
and [NanuQuant Blood](https://github.com/orloworks/nanuquant-blood). Both are
Orloworks projects. This repository owns the fixtures, reference calculations
and measurements separately from the code being timed.

![Median time per report with one shared input copy](examples/m1-pro/summary.svg)

[Inspect the example run, raw samples and limitations](examples/m1-pro/)
or [download the interactive report](https://raw.githubusercontent.com/orloworks/blood-analytics-benchmarks/main/examples/m1-pro/index.html)
and open it locally. This compares two ways of calling Blood with the same
data, on one laptop.

## Run it

Use macOS arm64 or Linux x86-64 with Bash, Python 3.13, Node 24+, curl, tar,
shasum, wasm-capable Clang and wasm-ld. Set BLOOD_WASM_LD to an absolute
linker path if needed. LLVM 19 is the Linux CI toolchain.

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 -m unittest discover tests
./run.sh quick
```

Open `results/index.html` directly. No server or external scripts are needed.
Four JSON files contain the raw results. Verify them with
`(cd results && shasum -a 256 -c SHA256SUMS)`. The last successful results
remain in place if a later check fails. CI publishes a downloadable artifact.

| Profile | Financial report sizes | Measured rounds | Use |
| --- | --- | ---: | --- |
| quick | 252, 2,520, 100k | 3 | Correctness and smoke tests |
| standard | Also 1M | 11 | Default local comparison |
| large | Also 1M and 10M | 11 | Dedicated performance run |

The 10M workload is for a local machine or an adequately sized runner. Each
Wasm instance needs about 160 MB just for the input and scratch at this size.
Native statistics run up to 100k in quick and 1M otherwise. The public
binding workload uses 2,520 observations. Run one profile per checkout at a
time. All sizes refer to observations, not bytes.

## What is compared

- **Numerical behavior.** [run.py](run.py) computes exact integer sums and
  sums of squares for binary64 values and rounds the sample variance once.
  Percentiles use independent full sorting and interpolation. Cases include
  ties, near-constant values, high offsets, order reversals, hidden inversions,
  missing values and sizes around reduction boundaries.
- **Compiler changes.** Both versions build the same staged sources. Native
  declarations must match [the ABI fixture](workloads/abi.txt). The runner
  rejects unexpected host imports, sentinel values, input mutation or errors
  outside tolerance. The report lists within-tolerance numerical differences.
- **Statistics performance.** Compare variance and paired percentiles with
  a simpler Blood implementation, NumPy and the optimized baseline compiler.
  Calls use prepared buffers, including Python dispatch. NumPy quantile gets a
  scratch copy with overwrite enabled. Each method has two warmup rounds.
- **Consumer bindings.** [Python](workloads/bindings.py) and
  [JavaScript](workloads/bindings.mjs) call eight published source interfaces
  from Blood Stats, including rolling analytics and normal probabilities.
  Separate JavaScript array and typed-array paths expose conversion costs.
- **Financial reports.** All 24 ordered outputs on every measured invocation
  must agree with [the NumPy and SciPy reference](workloads/finance.py).
  [Python via ctypes](workloads/native.py) and [Node Wasm](report24.mjs)
  exercise the raw NanuQuant exports. The four paths are repeated scalar
  calls with 24 copies, repeated scalar calls with one copy, one fused report
  with one copy and one fused report on resident data. Comparing the middle
  two changes both algorithm and dispatch count. This is a controlled test,
  not a measurement of installed NanuQuant packages or an edge deployment.

## Change one variable

The default run installs verified Blood 0.0.25 and 0.0.26 archives under
`.toolchains` without changing the machine default. The pinned
[Blood Stats snapshot](subjects/blood-stats/REVISION) includes its source and
notices so the workflow needs no cross-repository credentials. The runner
checks the snapshot manifest and downloads the pinned [NanuQuant
revision](https://github.com/orloworks/nanuquant-blood/tree/70586b5467a0f0887749b3395a48aaf207bc7918)
with an archive checksum. A local source override is marked local in the
results. Use absolute paths for the compiler overrides.

```sh
BASE=/path/to/blood-a NEXT=/path/to/blood-b ./run.sh standard
STATS_SRC=../blood-stats NANUQUANT_SRC=../nanuquant-blood ./run.sh quick
```

To refresh the checked-in subject, run
`scripts/pin-stats.sh ../blood-stats COMMIT` and review the diff. Do not edit
the snapshot directly. The NanuQuant preset expects the operation IDs and
report order recorded in [metrics.json](metrics.json). A new API needs an
explicit adapter and numerical checks.

## Read the results

The median is over per-call round means. Raw trials, input hashes, artifact
hashes, tool versions, and host information accompany the report. The runner
rotates methods within a session. Single-session wall-clock ratios can vary
with JIT compilation, thermal conditions and host load. Correctness is a hard
gate. Timing is evidence for investigation, with no automatic speed threshold.

Positive variance uses relative tolerance 1e-10. Exact zero and error codes
must match. Percentiles use relative 2e-13 or absolute 2e-16. Binding
comparisons use 1e-14 + 2e-12 times the reference magnitude. Report24 uses
1e-12 + 1e-9 times the reference magnitude. These workloads cover finite
synthetic series and explicit fallback tests. They do not certify general
numerical stability or production suitability.

See [NOTICE](NOTICE) for provenance. The runner is MIT licensed.
