"""D²'s coverage dependence under amendment 2026-12-04 (third entry), at the geometry it was found at.

The amendment makes §6.7's D² a pairwise-complete correlation: each egg pair normalised over the
seconds both eggs measured. It owes one measurement before it lands, because the reference that
``docs/phase5_diagnostics.md`` 2026-09-08 (fourth entry) found flat in coverage did not record
whether it de-meaned each egg over its own seconds or over the pair's. This construction keeps the
per-egg de-meaning, so its own flatness is measured here, at that entry's geometry: N = 65,
T = 900, independent per-cell gaps, real coupling (generator (iv)). The earlier, marginal-
denominator estimator is computed on the same windows beside it, so a run that could not tell the
two apart would show it.

Two readings:

1. **Flatness.** The mean D² over 60 windows at coverage 1.00, 0.95, 0.9171 (the one real day's),
   0.85 and 0.70; the same 60 trial draws at every coverage, only the masks differ.
2. **Separation.** Two arms of 12 windows, N = 30, T = 900, with identical true coupling and
   coverage 0.82 against 0.92 (a gap of 0.10, §4.5 criterion 5's bound), each estimator, under the
   pure null and under generator (iv); the separation in sd of the arm means, over 20 repetitions.

The seed is fixed here before any replicate (amendment 2026-10-08). The result is recorded in
``docs/phase5_diagnostics.md`` 2026-12-04.

Usage::

    uv run python scripts/diagnostics/d2_pairwise_flatness.py
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from typing import Final

import numpy as np
import numpy.typing as npt

from gcpsig.controls.synthetic import (
    BinomialNullGenerator,
    SharedVolatilityGenerator,
    TrialSumGenerator,
)
from gcpsig.network.phase5 import _second_moment, _second_moment_offdiag
from gcpsig.network.statistics import cosine_normalise, offdiagonal_mean
from gcpsig.paths.transforms import z_score
from gcpsig.paths.window import Window

SEED: Final[int] = 2026120403
_DT: Final[datetime] = datetime(2000, 1, 1, tzinfo=timezone.utc)
COVERAGES: Final[tuple[float, ...]] = (1.0, 0.95, 0.9171, 0.85, 0.70)


def _window(
    generator: TrialSumGenerator,
    n_eggs: int,
    seconds: int,
    coverage: float,
    seed: int,
    rng: np.random.Generator,
) -> Window:
    """Return a window of ``generator``'s trials, each egg-second missing independently."""
    # float32, as the cleaned archive stores trial sums and as ``Window`` declares them.
    trial = np.asarray(generator.generate(seconds, n_eggs, seed=seed), dtype=np.float32)
    missing = rng.random((seconds, n_eggs)) > coverage
    trial[missing] = np.nan
    return Window(
        t_start=_DT,
        duration_seconds=seconds,
        egg_ids=tuple(range(1, n_eggs + 1)),
        trial_sums=trial,
        valid_mask=~missing,
    )


def earlier_estimator(window: Window) -> float:
    """D² as it was until amendment 2026-12-04 (third entry): ``uᵀu`` by its own diagonal."""
    z = z_score(window.trial_sums)
    valid = window.valid_mask
    squared = z * z
    u = np.where(valid, squared - (squared * valid).sum(axis=0) / valid.sum(axis=0), 0.0)
    return offdiagonal_mean(cosine_normalise(u.T @ u))


def pairwise_complete(window: Window) -> float:
    """D² as §6.7 reads it since amendment 2026-12-04 (third entry).

    A window with no valued pair has no D² since amendment 2026-12-06 (sixth entry); the reader
    returning a number refuses one, which none of this script's windows is.
    """
    return _second_moment_offdiag(window)


def _separation(
    generator: TrialSumGenerator,
    estimator: Callable[[Window], float],
    rng: np.random.Generator,
) -> npt.NDArray[np.float64]:
    """Arm-mean separation in sd, coverage 0.82 against 0.92, over 20 repetitions."""
    out = []
    for rep in range(20):
        event = np.array(
            [
                estimator(_window(generator, 30, 900, 0.82, 100_000 + 1000 * rep + k, rng))
                for k in range(12)
            ]
        )
        baseline = np.array(
            [
                estimator(_window(generator, 30, 900, 0.92, 500_000 + 1000 * rep + k, rng))
                for k in range(12)
            ]
        )
        sd = np.sqrt((event.std() ** 2 + baseline.std() ** 2) / 2)
        out.append((event.mean() - baseline.mean()) / (sd * np.sqrt(2 / 12)))
    return np.asarray(out, dtype=np.float64)


def main() -> None:
    """Print both readings."""
    rng = np.random.default_rng(SEED)
    coupled = SharedVolatilityGenerator(sigma_log_sd=0.5)
    print(f"seed {SEED}")
    print("flatness: N = 65, T = 900, 60 windows per coverage, the same trial draws at each")
    print("coverage | pairwise-complete mean (se) | earlier mean | earlier / pairwise | left out")
    for coverage in COVERAGES:
        new, old, left_out = [], [], 0
        for k in range(60):
            window = _window(coupled, 65, 900, coverage, 10_000 + k, rng)
            value, left = _second_moment(window)
            new.append(value)
            old.append(earlier_estimator(window))
            left_out += left
        a, b = np.array(new), np.array(old)
        se = a.std(ddof=1) / np.sqrt(len(a))
        print(
            f"{coverage:.4f} | {a.mean():.5f} ({se:.5f}) | {b.mean():.5f} | "
            f"{b.mean() / a.mean():.4f} | {left_out}"
        )
    print("separation: N = 30, T = 900, 12 windows an arm, coverage 0.82 against 0.92")
    generators: tuple[tuple[str, TrialSumGenerator], ...] = (
        ("pure null", BinomialNullGenerator()),
        ("generator (iv), sigma 0.5", coupled),
    )
    estimators: tuple[tuple[str, Callable[[Window], float]], ...] = (
        ("pairwise-complete", pairwise_complete),
        ("earlier", earlier_estimator),
    )
    for name, generator in generators:
        for which, estimator in estimators:
            seps = _separation(generator, estimator, rng)
            print(
                f"{name:26s} {which:18s} mean {seps.mean():+.2f} sd "
                f"(sd over 20 repetitions {seps.std(ddof=1):.2f})"
            )


if __name__ == "__main__":
    main()
