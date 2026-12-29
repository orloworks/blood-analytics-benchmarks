"""Validate that all workloads finished against the same inputs, then publish locally."""

from pathlib import Path
import json
import hashlib
import shutil
import statistics


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def validate(stats, native, wasm, bindings):
    meta = stats["meta"]
    require(meta["compiler"] == wasm["compilers"], "mismatched compilers")
    require(meta["rounds"] == wasm["rounds"] == native["rounds"], "mixed profiles")
    require(stats["cases"] and stats["timings"] and bindings, "empty results")
    for case in stats["cases"]:
        require(
            set(case["outputs"])
            == {"base_native", "next_native", "base_wasm", "next_wasm"},
            "missing stats target",
        )
    sizes = sorted(map(int, wasm["observations"]))
    expected = [252, 2520, 100000]
    if meta["profile"] != "quick":
        expected.append(1000000)
    if meta["profile"] == "large":
        expected.append(10000000)
    require(sizes == expected, "missing input sizes")
    paths = [
        "scalar-copy-each",
        "scalar-copy-once",
        "fused-copy-once",
        "fused-resident",
    ]
    slots = {(n, v, p) for n in sizes for v in (0, 1) for p in paths}
    for target in (native, wasm):
        rows = target["rows"]
        require(
            len(rows) == len(slots)
            and {(r["n"], r["version"], r["path"]) for r in rows} == slots,
            "incomplete report grid",
        )
        for r in rows:
            obs = wasm["observations"][str(r["n"])]
            require(
                len(obs["expected"]) == 24 and r["inputHash"] == obs["inputHash"],
                "different input bytes",
            )
            require(
                len(r["samplesMs"]) == meta["rounds"]
                and statistics.median(r["samplesMs"]) == r["medianMs"] > 0,
                "invalid timing samples",
            )
    for row in bindings:
        require(len(row["samplesMs"]) == meta["rounds"], "incomplete binding run")


def main():
    root = Path("build")
    out = Path("results")
    out.mkdir(exist_ok=True)
    files = ["stats.json", "native.json", "report24.json", "bindings.json"]
    stats, native, wasm, bindings = [json.loads((root / f).read_text()) for f in files]
    validate(stats, native, wasm, bindings)
    differences = [
        {"n": c["n"], "kind": c["kind"], "case": i}
        for i, c in enumerate(stats["cases"])
        if any(v != c["outputs"]["base_native"] for v in c["outputs"].values())
    ]
    data = dict(
        meta=stats["meta"],
        cases=len(stats["cases"]),
        differences=differences,
        timings=stats["timings"],
        native=native,
        wasm=wasm,
        bindings=bindings,
    )
    payload = json.dumps(data, allow_nan=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    )
    template = Path("report.html").read_text()
    require(template.count("__PAYLOAD__") == 1, "invalid report template")
    for f in files:
        shutil.copyfile(root / f, out / f)
    (out / "index.html").write_text(template.replace("__PAYLOAD__", payload))
    checks = [
        f"{hashlib.sha256((out / f).read_bytes()).hexdigest()}  {f}"
        for f in files + ["index.html"]
    ]
    (out / "SHA256SUMS").write_text("\n".join(checks) + "\n")
    print(
        f"Verified {data['cases']} cases. {len(differences)} differ within tolerance. Open results/index.html."
    )


if __name__ == "__main__":
    main()
