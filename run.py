"""Cross-target oracle checks and paired native timing. Run from this directory."""

import ctypes as ct
import os
import scipy
import hashlib
import json
import math
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path
import numpy as np

if not __debug__ or sys.byteorder != "little":
    raise RuntimeError("Use normal Python on a little-endian host")
build = Path("build")
keys = ("base", "next")
profile = os.environ.get("PROFILE", "standard")
rounds = 3 if profile == "quick" else 11
sizes = [100_000] if profile == "quick" else [100_000, 1_000_000]
names = ("variance_two_pass", "variance_fast", "tails_sort", "tails_select")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cases():
    rng = np.random.default_rng(72)
    for n in [
        0,
        1,
        2,
        3,
        4,
        5,
        11,
        12,
        15,
        16,
        17,
        19,
        20,
        21,
        22,
        31,
        32,
        33,
        63,
        64,
        65,
        127,
        128,
        129,
        251,
        252,
        253,
        256,
        257,
        1000,
        2520,
        4097,
    ]:
        yield "constant", np.full(n, 0.01)
        yield "ties", rng.integers(-3, 4, n).astype(float)
        yield "offset", 1e12 + rng.normal(0, 0.002, n)
        yield "near-constant", 0.01 + np.spacing(0.01) * rng.integers(-2, 3, n)
        yield "sorted", np.arange(n, dtype=float)
        yield "reverse", np.arange(n, dtype=float)[::-1].copy()
        yield "outlier", np.where(np.arange(n) == 0, 1e5, 1.0).astype(float)
        yield "returns", rng.normal(0, 0.02, n)
    for item in [math.nan, math.inf, -math.inf, -1000.0, 1000.0]:
        x = np.arange(129, dtype=float)
        x[37] = item
        yield "hidden-inversion", x
        yield "hidden-inversion-desc", x[::-1].copy()
    for item in (math.nan, math.inf, -math.inf):
        yield "nonfinite", np.array([0.1, item, -0.2, 0.5])
    for n in sizes:
        yield "returns", rng.normal(0, 0.02, n)
    for label, x in [
        ("reverse", np.arange(100000, dtype=float)[::-1].copy()),
        ("alternating", np.tile(np.array([-1.0, 1.0]), 50000)),
        ("repeated-outliers", np.r_[1e5, np.ones(49999), 1e5, np.ones(49998), 1e5]),
        ("sorted", np.arange(100000, dtype=float)),
        ("constant", np.zeros(100000)),
        ("ties", rng.integers(-2, 3, 100000).astype(float)),
        ("outlier", np.r_[1e7, np.ones(99999)]),
    ]:
        yield label, x


def oracle(x):
    n = len(x)
    if n < 2:
        return [-1, -1]
    if not np.isfinite(x).all():
        return [-2, -2]
    # Exact sample variance for binary64 inputs. Power-of-two denominators
    # let us align the integers without storing n rational objects.
    den = 1
    total = squares = 0
    for value in x:
        num, d = float(value).as_integer_ratio()
        if d > den:
            ratio = d // den
            total *= ratio
            squares *= ratio * ratio
            den = d
        v = num * (den // d)
        total += v
        squares += v * v
    var = (n * squares - total * total) / (n * (n - 1) * den * den)
    ordered = np.sort(x)

    def quant(p):
        k = (n - 1) * p
        i = int(k)
        return math.fsum(
            [float(ordered[i]) * (1 - (k - i)), float(ordered[i + 1]) * (k - i)]
        )

    return [var, [quant(0.05), quant(0.95)]]


def bind(key):
    path = build / key / ("stats.dylib" if sys.platform == "darwin" else "stats.so")
    lib = ct.CDLL(str(path.resolve()))
    assert lib.bs_abi_version() == 1
    for j, name in enumerate(names):
        f = getattr(lib, name)
        f.argtypes = [ct.c_void_p, ct.c_size_t] * (1 if j < 2 else 2)
        f.restype = ct.c_double if j < 2 else ct.c_int32
    return lib


def calls(lib, x, work):
    p, n, w = x.ctypes.data, len(x), work.ctypes.data

    def tails(f):
        status = f(p, n, w, n)
        return work[:2].tolist() if status == 1 else status

    return [
        lambda: lib.variance_two_pass(p, n),
        lambda: lib.variance_fast(p, n),
        lambda: tails(lib.tails_sort),
        lambda: tails(lib.tails_select),
    ]


def check(actual, expected, label):
    if isinstance(expected, list):
        assert isinstance(actual, list) and len(actual) == 2, (label, actual, expected)
        for a, b in zip(actual, expected):
            assert math.isclose(a, b, rel_tol=2e-13, abs_tol=2e-16), (label, a, b)
    elif expected <= 0:
        assert actual == expected, (label, actual, expected)
    else:
        assert math.isclose(actual, expected, rel_tol=1e-10, abs_tol=0), (
            label,
            actual,
            expected,
        )


all_cases = list(cases())
manifest = [dict(kind=kind, n=len(x)) for kind, x in all_cases]
(build / "cases.json").write_text(json.dumps(manifest))
with (build / "inputs.bin").open("wb") as file:
    for _, x in all_cases:
        file.write(x.tobytes())
wasm = json.loads(subprocess.check_output(["node", "check-wasm.mjs"]))
libs = {k: bind(k) for k in keys}
rows = []
for i, (kind, x) in enumerate(all_cases):
    expected = oracle(x)
    work = np.empty_like(x)
    before = x.tobytes()
    results = {}
    for key, lib in libs.items():
        native = [fn() for fn in calls(lib, x, work)]
        assert not lib.blood_last_trap_code()
        assert x.tobytes() == before
        for target, actual in [("native", native), ("wasm", wasm[key][i])]:
            for j, value in enumerate(actual):
                check(value, expected[j // 2], (key, target, kind, len(x), names[j]))
            results[key + "_" + target] = actual
    rows.append(dict(**manifest[i], expected=expected, outputs=results))
print(len(rows), "cases passed on both targets and both compilers", flush=True)
measurements = []
for i, (kind, x) in enumerate(all_cases):
    n = len(x)
    if not (
        kind == "returns"
        and n in (252, 2520, 100000, 1000000)
        or n == 100000
        and kind != "returns"
    ):
        continue
    work = np.empty_like(x)
    base = libs["base"]
    lib = libs["next"]
    variants = calls(lib, x, work)
    prior = calls(base, x, work)
    for group in [0, 2]:
        repeats = max(1, min(200, (100000 if group == 0 else 20000) // n))

        def np_tails():
            np.copyto(work, x)
            return np.quantile(
                work, [0.05, 0.95], method="linear", overwrite_input=True
            ).tolist()

        reference = np_tails if group == 2 else lambda: float(np.var(x, ddof=1))
        methods = variants[group : group + 2] + [reference, prior[group + 1]]
        labels = names[group : group + 2] + (
            "numpy_quantile" if group == 2 else "numpy_var",
            "baseline_" + names[group + 1],
        )
        times = [[] for _ in methods]
        for r in range(rounds + 2):
            for j in ((r + t) % len(methods) for t in range(len(methods))):
                fn = methods[j]
                t = time.perf_counter_ns()
                for _ in range(repeats):
                    value = fn()
                ms = (time.perf_counter_ns() - t) * 1e-6 / repeats
                # NumPy can leave tiny positive variance on constant input.
                if j == 2 and group == 0 and kind == "constant":
                    assert abs(value) < 1e-30
                else:
                    check(value, rows[i]["expected"][group // 2], (kind, n, labels[j]))
                assert not (base if j == 3 else lib).blood_last_trap_code()
                if r >= 2:
                    times[j].append(ms)
        medians = list(map(statistics.median, times))
        measurements.append(
            dict(
                kind=kind,
                n=n,
                methods=labels,
                repeats=repeats,
                samplesMs=times,
                medianMs=medians,
            )
        )
        print(
            kind,
            n,
            names[group + 1],
            *[round(t, 6) for t in medians],
            round(medians[0] / medians[1], 2),
            flush=True,
        )
meta = dict(
    platform=platform.platform(),
    rounds=rounds,
    profile=profile,
    source=(build / "stats-revision").read_text().strip(),
    scipy=scipy.__version__,
    python=sys.version,
    numpy=np.__version__,
    compiler=[(build / k / "version.txt").read_text().strip() for k in keys],
    sha256={
        str(p): sha(p)
        for p in [
            *(
                p
                for p in sorted((build / "stats-src").rglob("*"))
                if p.suffix in {".blood", ".mjs", ".py"}
            ),
            build / "inputs.bin",
            *(p for k in keys for p in (build / k).glob("stats.*")),
        ]
    },
)
Path("build/stats.json").write_text(
    json.dumps(
        dict(meta=meta, cases=rows, timings=measurements), allow_nan=False, indent=2
    )
    + "\n"
)
