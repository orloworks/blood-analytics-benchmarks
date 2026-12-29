import copy
import unittest
import numpy as np
from dashboard import validate
from workloads.finance import reference


class FinancialReference(unittest.TestCase):
    def test_order_matters(self):
        alternating = reference(np.array([0.1, -0.1, 0.1, -0.1]))
        grouped = reference(np.array([0.1, 0.1, -0.1, -0.1]))
        self.assertEqual(len(grouped), 24)
        self.assertAlmostEqual(alternating["max_drawdown"], -0.109)
        self.assertAlmostEqual(grouped["max_drawdown"], -0.19)
        self.assertAlmostEqual(grouped["tail_ratio"], 1)
        self.assertAlmostEqual(grouped["common_sense_ratio"], 1)

    def test_zeros_excluded_from_active_returns(self):
        result = reference(np.array([0.0, 0.1, -0.2, 0.2, 0.0]))
        self.assertAlmostEqual(result["avg_return"], 0.1 / 3)
        self.assertAlmostEqual(result["win_rate"], 2 / 3)

    def test_reject_ineligible(self):
        for x in ([0, 1, 2, 3], [-1, 2, 3, 4], [1, -0.1, float("nan"), 0.3]):
            with self.assertRaises(ValueError):
                reference(np.array(x))


class ReportChecks(unittest.TestCase):
    def setUp(self):
        self.stats = dict(
            meta=dict(compiler=["a", "b"], rounds=3, profile="quick"),
            cases=[
                dict(
                    outputs=dict.fromkeys(
                        ["base_native", "base_wasm", "next_native", "next_wasm"]
                    )
                )
            ],
            timings=[1],
        )
        sizes = [252, 2520, 100000]
        self.wasm = dict(
            compilers=["a", "b"],
            rounds=3,
            observations={
                str(n): dict(expected=[1] * 24, inputHash="x") for n in sizes
            },
            rows=[
                dict(
                    n=n,
                    version=v,
                    path=p,
                    inputHash="x",
                    samplesMs=[2, 1, 3],
                    medianMs=2,
                )
                for n in sizes
                for v in (0, 1)
                for p in (
                    "scalar-copy-each",
                    "scalar-copy-once",
                    "fused-copy-once",
                    "fused-resident",
                )
            ],
        )
        self.native = copy.deepcopy(self.wasm)
        self.bindings = [dict(samplesMs=[1, 2, 3])]

    def test_mixed_runs(self):
        validate(self.stats, self.native, self.wasm, self.bindings)
        for field, value in [
            ("inputHash", "other"),
            ("medianMs", 123),
            ("path", "other"),
        ]:
            broken = copy.deepcopy(self.native)
            broken["rows"][0][field] = value
            with self.assertRaises(ValueError):
                validate(self.stats, broken, self.wasm, self.bindings)

    def test_missing_path(self):
        self.native["rows"].pop()
        with self.assertRaises(ValueError):
            validate(self.stats, self.native, self.wasm, self.bindings)
