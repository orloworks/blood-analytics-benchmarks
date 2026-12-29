"""Create deterministic report inputs and an independent 24-field reference."""

import json
import sys
from pathlib import Path

import numpy as np
from scipy import stats
from scipy.special import ndtri


def reference(x):
    gain = x[x > 0]
    loss = x[x < 0]
    active = x[x != 0]
    if not (len(gain) and len(loss) and np.isfinite(x).all() and x.min() > -1):
        raise ValueError("ineligible financial fixture")
    mean = x.mean()
    sd = np.std(x, ddof=1)
    cutoff = mean + sd * ndtri(0.05)
    adverse = x[x <= cutoff]
    curve = np.cumprod(1 + x)
    high = np.maximum(1, np.maximum.accumulate(curve))
    drawdown = np.min(curve / high - 1)
    low, upper = np.quantile(x, [0.05, 0.95], method="linear")
    tail = abs(upper / low)
    cagr = np.expm1(np.log1p(x).mean() * 252)
    pf = -gain.sum() / loss.sum()
    payoff = -gain.mean() / loss.mean()
    rate = len(gain) / len(active)
    return {
        "comp": curve[-1] - 1,
        "cagr": cagr,
        "avg_return": active.mean(),
        "avg_win": gain.mean(),
        "avg_loss": loss.mean(),
        "best": x.max(),
        "worst": x.min(),
        "win_rate": rate,
        "profit_factor": pf,
        "payoff_ratio": payoff,
        "volatility": sd * np.sqrt(252),
        "var": cutoff,
        "cvar": adverse.mean() if adverse.size else x.min(),
        "max_drawdown": drawdown,
        "sharpe": mean / sd * np.sqrt(252),
        "sortino": mean * np.sqrt(252 * x.size / (loss @ loss)),
        "calmar": cagr / -drawdown,
        "omega": pf,
        "gain_to_pain_ratio": -x.sum() / loss.sum(),
        "tail_ratio": tail,
        "common_sense_ratio": pf * tail,
        "kelly_criterion": rate - (1 - rate) / payoff,
        "skewness": stats.skew(x, bias=False),
        "kurtosis": stats.kurtosis(x, bias=False),
    }


def main(profile):
    sizes = [252, 2520, 100_000]
    if profile != "quick":
        sizes.append(1_000_000)
    if profile == "large":
        sizes.append(10_000_000)
    refs = {}
    for n in sizes:
        # Center log returns to avoid the eligibility guard on complete ruin.
        r = np.random.default_rng(72).normal(0, 0.01, n)
        x = np.expm1(r - r.mean() + 0.15 / n)
        x.astype("<f8").tofile(f"build/returns-{n}.bin")
        refs[n] = reference(x)
    Path("build/reports.json").write_text(json.dumps(refs, allow_nan=False))


if __name__ == "__main__":
    main(sys.argv[1])
