"""An end-to-end lane through the public Python and JavaScript interfaces."""

import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time

import numpy as np
from scipy import special

sys.path.insert(0, str(Path("build/stats-src/bindings").resolve()))
from blood_stats import Stats  # noqa: E402


def main():
    rng = np.random.default_rng(193)
    n = 2520
    x = rng.normal(0, 0.01, n)
    y = rng.normal(0, 0.01, n)
    w = 30
    windows = np.lib.stride_tricks.sliding_window_view(x, w)
    p = np.r_[
        np.geomspace(1e-300, 0.1, 1260),
        np.linspace(0.1001, np.nextafter(1.0, 0.0), 1260),
    ]
    vectors = [
        (
            "describe",
            [x],
            [x.sum(), x.mean(), x.min(), x.max(), x.var(ddof=1), x.std(ddof=1)],
        ),
        ("variance", [x], [x.var(ddof=1)]),
        ("pair", [x, y], [np.cov(x, y)[0, 1], np.corrcoef(x, y)[0, 1]]),
        ("quantile", [x, 0.5], [np.median(x)]),
        ("tails", [x], np.quantile(x, [0.05, 0.95])),
        (
            "rolling",
            [x, w],
            np.column_stack([windows.mean(axis=1), windows.var(axis=1, ddof=1)]),
        ),
        ("normal_ppf", [p], special.ndtri(p)),
        ("normal_cdf", [-6.0], [special.ndtr(-6.0)]),
    ]
    rounds = 3 if os.environ.get("PROFILE") == "quick" else 11
    manifest = []
    results = []
    for name, inputs, ref in vectors:
        expected = np.asarray(ref).reshape(-1)
        manifest.append(
            dict(
                name=name,
                args=[np.asarray(v).tolist() for v in inputs],
                expected=expected.tolist(),
            )
        )
    for key in ("base", "next"):
        ext = "dylib" if sys.platform == "darwin" else "so"
        stats = Stats(f"build/{key}/stats.{ext}")
        for name, args, ref in vectors:
            fn = getattr(stats, name)
            times = []
            for i in range(rounds + 2):
                t = time.perf_counter_ns()
                out = fn(*args)
                elapsed = (time.perf_counter_ns() - t) * 1e-6
                if isinstance(out, dict):
                    out = list(out.values())
                np.testing.assert_allclose(
                    np.asarray(out).reshape(-1),
                    np.asarray(ref).reshape(-1),
                    rtol=2e-12,
                    atol=1e-14,
                    equal_nan=False,
                )
                if i >= 2:
                    times.append(elapsed)
            results.append(
                dict(
                    target="Python",
                    version=key,
                    name=name,
                    values=np.size(ref),
                    medianMs=statistics.median(times),
                    samplesMs=times,
                )
            )
    js = json.loads(
        subprocess.check_output(
            ["node", "workloads/bindings.mjs"],
            input=json.dumps(dict(rounds=rounds, vectors=manifest), allow_nan=False),
            text=True,
        )
    )
    results.extend(js)
    Path("build/bindings.json").write_text(
        json.dumps(results, indent=2, allow_nan=False) + "\n"
    )
    print(f"{len(results)} public binding paths passed")


if __name__ == "__main__":
    main()
