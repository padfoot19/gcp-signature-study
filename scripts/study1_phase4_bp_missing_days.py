r"""Measure how Outcome 5's Box–Pierce Q reads a daily series with whole days missing.

Why this exists
---------------
The ``scripts/`` round's chunk 2, lens 3, finding I1 (2026-10-21): ``box_pierce`` left a day with
no scored window out of each lag sum but kept the scale ``D`` and the denominator of the days that
had one, so scattered missing days pushed Q toward "no structure", and nine scattered valued days
of a strong drift read Q = 0. No band or recorded Q is affected: every synthetic field the bands
were sized on, and the four stored scan fields of the 2026-10-16 §6.8.5 run, have no empty day.
The real archive's Outcome 5 scan may. This measures the estimator before the fix (transcribed
here as ``sized_q``) against production's pair-normalised one (amendment 2026-10-21, fourth entry)
on synthetic day series. It changes no part of the control and no cut.

What it runs
------------
On series of the main set's 5,479 days, seed ``SEED``:

- **Gap-free:** both estimators on stationary and AR(0.9) series, compared bit for bit.
- **Missing days:** 10% and 30% of days removed, scattered at random or in 30-day outages; on
  stationary series the mean and 99th percentile of Q and its rate above Outcome 5's band 18.42
  (``N_NULL`` series), and on a drift (AR(0.99) at 0.3 SD under unit noise) the ratio of Q with the
  gaps to Q without (``N_DRIFT`` series). The outages are ``int(share · 5,479 / 30)`` windows whose
  starts may fall within 30 days of each other, so they remove 9.42% and 25.75% of days in
  expectation, not 10% and 30% (the ``scripts/`` round, chunk 2, lens 8, L4).
- **Nine valued days 600 apart:** what each estimator returns.

``words`` (added 2026-10-22, the ``scripts/`` round, chunk 2, lens 6, F1): amendment 2026-10-21
(fourth entry) said each lag's *sum* is scaled by (D − l)/pairs, where ``box_pierce`` scales its
squared correlation. ``words`` compares the two on 3,000 stationary series per condition, 0%, 10% and
30% of days missing at random, seed ``WORDS_SEED``. The default run's output is unchanged by it.

Usage::

    python scripts/study1_phase4_bp_missing_days.py
    python scripts/study1_phase4_bp_missing_days.py words

References
----------
- ``docs/phase4_diagnostics.md`` 2026-10-21 (third entry): this measurement.
- ``docs/amendments.md`` 2026-10-21 (fourth entry): the owner's decision on I1.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

from gcpsig.anomaly.enrichment import STRUCTURE_MAX_LAG_DAYS, STRUCTURE_Q_BAND, box_pierce

F64 = npt.NDArray[np.float64]

#: Fixed before any series was drawn.
SEED = 20261021
N_DAYS = 5_479
N_NULL = 5_000
N_DRIFT = 30
OUTAGE_DAYS = 30


def sized_q(daily: F64, max_lag: int = STRUCTURE_MAX_LAG_DAYS) -> float:
    """Return Q by the estimator the bands were sized with: each lag's sum unscaled."""
    finite = np.isfinite(daily)
    d = int(finite.sum())
    x = np.where(finite, daily - daily[finite].mean(), np.nan)
    denom = float(np.nansum(x * x))
    q = 0.0
    for lag in range(1, max_lag + 1):
        q += (float(np.nansum(x[lag:] * x[:-lag])) / denom) ** 2
    return d * q


def _ar(rng: np.random.Generator, phi: float) -> F64:
    x = np.empty(N_DAYS)
    x[0] = rng.standard_normal()
    shocks = rng.standard_normal(N_DAYS) * np.sqrt(1 - phi * phi)
    for t in range(1, N_DAYS):
        x[t] = phi * x[t - 1] + shocks[t]
    return x


def _gaps(rng: np.random.Generator, x: F64, share: float, kind: str) -> F64:
    out = x.copy()
    if kind == "scattered":
        out[rng.choice(N_DAYS, int(share * N_DAYS), replace=False)] = np.nan
    else:
        for s in rng.choice(N_DAYS - OUTAGE_DAYS, int(share * N_DAYS / OUTAGE_DAYS), replace=False):
            out[s : s + OUTAGE_DAYS] = np.nan
    return out


#: Fixed before the ``words`` comparison drew any series.
WORDS_SEED = 20261022
N_WORDS = 3_000


def words_q(daily: F64, max_lag: int = STRUCTURE_MAX_LAG_DAYS) -> float:
    """Return Q as the 2026-10-21 (fourth entry) words read: each lag's sum scaled, then squared."""
    finite = np.isfinite(daily)
    d = int(finite.sum())
    x = np.where(finite, daily - daily[finite].mean(), np.nan)
    denom = float(np.nansum(x * x))
    q = 0.0
    for lag in range(1, max_lag + 1):
        products = x[lag:] * x[:-lag]
        pairs = int(np.count_nonzero(np.isfinite(products)))
        q += (((d - lag) / pairs) * float(np.nansum(products)) / denom) ** 2
    return d * q


def words() -> None:
    """Compare the words' estimator with ``box_pierce`` under scattered missing days."""
    rng = np.random.default_rng(WORDS_SEED)
    for share in (0.0, 0.1, 0.3):
        a, b = [], []
        for _ in range(N_WORDS):
            z = rng.standard_normal(N_DAYS)
            if share:
                z[rng.choice(N_DAYS, int(share * N_DAYS), replace=False)] = np.nan
            a.append(words_q(z))
            b.append(box_pierce(z))
        wa, wb = np.array(a), np.array(b)
        print(
            f"{share:.0%} scattered: words mean {wa.mean():.2f} rate {np.mean(wa > STRUCTURE_Q_BAND):.4f}"
            f" | code mean {wb.mean():.2f} rate {np.mean(wb > STRUCTURE_Q_BAND):.4f}"
        )


def main() -> None:
    """Run the three readings and print them."""
    rng = np.random.default_rng(SEED)
    series = [rng.standard_normal(N_DAYS) for _ in range(N_NULL)] + [
        _ar(rng, 0.9) for _ in range(20)
    ]
    band = STRUCTURE_Q_BAND
    same = sum(box_pierce(s) == sized_q(s) for s in series)
    print(f"gap-free: {same} of {len(series)} series bit-identical")
    gap_free = np.array([box_pierce(s) for s in series[:N_NULL]])
    print(
        f"gap-free stationary: mean Q {gap_free.mean():.3f}, 99th {np.quantile(gap_free, 0.99):.2f}, "
        f"above {band} {np.mean(gap_free > band):.4f}"
    )
    for kind in ("scattered", "clustered"):
        for share in (0.1, 0.3):
            nulls = [_gaps(rng, rng.standard_normal(N_DAYS), share, kind) for _ in range(N_NULL)]
            old = np.array([sized_q(s) for s in nulls])
            new = np.array([box_pierce(s) for s in nulls])
            ratios = []
            for _ in range(N_DRIFT):
                drift = 0.3 * _ar(rng, 0.99) + rng.standard_normal(N_DAYS)
                gapped = _gaps(rng, drift, share, kind)
                ratios.append(
                    (sized_q(gapped) / sized_q(drift), box_pierce(gapped) / box_pierce(drift))
                )
            r = np.array(ratios).mean(axis=0)
            print(
                f"{kind} {share:.0%}: null mean Q {old.mean():.3f} -> {new.mean():.3f}, "
                f"99th {np.quantile(old, 0.99):.2f} -> {np.quantile(new, 0.99):.2f}, "
                f"above {band} {np.mean(old > band):.4f} -> {np.mean(new > band):.4f}; "
                f"drift Q kept {r[0]:.3f} -> {r[1]:.3f}"
            )
    nine = np.full(N_DAYS, np.nan)
    nine[np.arange(0, 5_400, 600)] = np.arange(9.0)
    try:
        reading = f"{box_pierce(nine)}"
    except ValueError as exc:
        reading = f"unread ({exc})"
    print(f"nine valued days 600 apart: before {sized_q(nine)}, now {reading}")


if __name__ == "__main__":
    import sys

    words() if sys.argv[1:] == ["words"] else main()
