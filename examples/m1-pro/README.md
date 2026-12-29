# M1 Pro example run

[Download the self-contained report](https://raw.githubusercontent.com/orloworks/blood-analytics-benchmarks/main/examples/m1-pro/index.html) and open the saved file locally. The JSON files are the evidence behind it. To verify the files, run `shasum -a 256 -c SHA256SUMS` in this directory.

This is one exploratory session on a working Apple M1 Pro laptop, not an isolated performance lab. Other work, including a smoke test, overlapped part of the run. Native and Wasm timing passes ran separately. The Wasm pass was rerun after correcting a buffer-slice checksum error. Both passes used the same input hashes. The absolute timings and small differences between versions can vary. Use the within-runtime paths to compare different ways of calling the same calculation.

| Blood 0.0.26, 10 million observations | Scalar, copy each | Scalar, copy once | Fused, copy once | Fused, resident |
| --- | ---: | ---: | ---: | ---: |
| Native via ctypes | 945.16 ms | 866.21 ms | 159.90 ms | 163.99 ms |
| Wasm via Node | 860.86 ms | 817.83 ms | 183.67 ms | 188.27 ms |

These are median per-report times over 11 measured rounds after two warmups. All paths returned the same 24 fields within tolerance against the NumPy/SciPy reference. Keeping a single copy in both paths isolates the combined effect of sharing work and making fewer calls. The faster results are comparisons between Blood entry points. They do not establish speedups over Python or JavaScript implementations of those metrics.

For a counterexample to a universal speed claim, inspect the repeated-outlier fixture. With 100,000 values the optimized Blood variance took 121 µs, while NumPy took 76 µs. The optimized algorithm needs another pass when the anchor leads to cancellation.

- [Stats input cases, outputs and paired timings](stats.json)
- [Public binding samples](bindings.json)
- [Native financial samples](native.json)
- [Wasm financial samples, input hashes and expected values](report24.json)

Reproduce with `./run.sh large` from the repository root. The source revision for this run is [cb17280](https://github.com/orloworks/blood-analytics-benchmarks/tree/cb172800d8b8dcc22eaf276593c341c9b381f50b). Apple Clang 21 and Zig 0.15.2's wasm-ld were used. Toolchain and subject identifiers are recorded in the raw results.
