"""Compare repeated copies, shared preparation and the fused native report."""

import ctypes as ct
import hashlib
import json
import os
import statistics
import sys
import time
from pathlib import Path
import numpy as np

BUILD = Path("build")
SLICE = [ct.c_void_p, ct.c_size_t]
OPS = json.loads(Path("metrics.json").read_text())
LABELS = ("scalar-copy-each", "scalar-copy-once", "fused-copy-once", "fused-resident")


def load(path):
    lib = ct.CDLL(str(path.resolve()))
    lib.metrics.argtypes = SLICE + [ct.c_uint64, ct.c_uint32] + SLICE
    lib.nq.argtypes = (
        SLICE * 2 + [ct.c_uint32, ct.c_double, ct.c_double, ct.c_double] + SLICE
    )
    lib.nq_report24.argtypes = SLICE * 2
    return lib


class Session:
    def __init__(self, lib, x):
        self.lib, self.x = lib, x
        self.buffer = x.copy()
        self.work = np.empty_like(x)
        n = x.size
        p = self.buffer.ctypes.data
        out = self.work.ctypes.data
        self.fused = (p, n, out, n)
        self.bound = []
        for op, *args in OPS.values():
            if op <= 5:
                self.bound.append((lib.metrics, (p, n, n, op, out, 1)))
            else:
                self.bound.append(
                    (
                        lib.nq,
                        (
                            p,
                            n,
                            None,
                            0,
                            op,
                            252.0,
                            args[0] if args else 0.0,
                            0.0,
                            out,
                            n,
                        ),
                    )
                )

    def run(self, method):
        if method in (1, 2):
            np.copyto(self.buffer, self.x)
        if method >= 2:
            if (
                self.lib.nq_report24(*self.fused) != 1
                or self.lib.blood_last_trap_code()
            ):
                raise RuntimeError("unexpected fusion fallback or trap")
            return self.work[:24].copy()
        out = np.empty(24)
        for i, (fn, args) in enumerate(self.bound):
            if method == 0:
                np.copyto(self.buffer, self.x)
            if fn(*args) != 1 or self.lib.blood_last_trap_code():
                raise RuntimeError(f"scalar dispatch failed for slot {i}")
            out[i] = self.work[0]
        return out

    def verify(self):
        np.testing.assert_array_equal(self.buffer, self.x)
        for v in (0.0, float("nan"), -1.0):
            self.buffer[:] = self.x
            if v == 0:
                self.buffer.fill(0.0)
            else:
                self.buffer[0] = v
            if (
                self.lib.nq_report24(*self.fused) != 0
                or self.lib.blood_last_trap_code()
            ):
                raise RuntimeError("incorrect eligibility result")


def main():
    oracle = json.loads((BUILD / "reports.json").read_text())
    paths = [
        BUILD / k / ("nq.dylib" if sys.platform == "darwin" else "nq.so")
        for k in ("base", "next")
    ]
    libs = [load(p) for p in paths]
    rounds = 3 if os.getenv("PROFILE") == "quick" else 11
    rows = []
    for key, values in oracle.items():
        x = np.fromfile(BUILD / f"returns-{key}.bin", dtype="<f8")
        n = x.size
        if n != int(key):
            raise ValueError("incorrect size")
        expected = np.array([values[k] for k in OPS])
        sessions = [Session(lib, x) for lib in libs]
        samples = [[] for _ in range(8)]
        repeats = 20 if n < 1000 else 4 if n < 10000 else 1
        for r in range(rounds + 2):
            for offset in range(8):
                idx = (r + (offset if r % 2 == 0 else 7 - offset)) % 8
                session = sessions[idx // 4]
                method = idx % 4
                start = time.perf_counter_ns()
                results = [session.run(method) for _ in range(repeats)]
                elapsed = (time.perf_counter_ns() - start) * 1e-6 / repeats
                for result in results:
                    np.testing.assert_allclose(
                        result, expected, rtol=1e-9, atol=1e-12, equal_nan=False
                    )
                if r >= 2:
                    samples[idx].append(elapsed)
        for session in sessions:
            session.verify()
        digest = hashlib.sha256(x).hexdigest()
        for i, times in enumerate(samples):
            rows.append(
                dict(
                    version=i // 4,
                    path=LABELS[i % 4],
                    n=n,
                    copiedInputBytes=[24, 1, 1, 0][i % 4] * x.nbytes,
                    calls=24 if i % 4 < 2 else 1,
                    inputHash=digest,
                    reps=repeats,
                    medianMs=statistics.median(times),
                    samplesMs=times,
                )
            )
        print("native", n, [round(row["medianMs"], 5) for row in rows[-8:]], flush=True)
    data = dict(
        rows=rows,
        rounds=rounds,
        modules=[
            dict(file=str(p), sha256=hashlib.sha256(p.read_bytes()).hexdigest())
            for p in paths
        ],
    )
    (BUILD / "native.json").write_text(
        json.dumps(data, indent=2, allow_nan=False) + "\n"
    )


if __name__ == "__main__":
    main()
