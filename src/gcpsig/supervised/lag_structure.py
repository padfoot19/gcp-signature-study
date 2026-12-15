"""§7.8-C2 — whether the persistent part of a detected difference lasts across the second.

Status — adopted 2026-09-19
---------------------------
Adopted by ``docs/amendments.md`` 2026-09-19 (second entry). That followed the verification
pre-committed in ``docs/preregistration_design_notes.md`` 2026-09-18 (second entry), which passed
at the production geometry (Atlas array 1009207[], ``docs/phase6_diagnostics.md`` 2026-09-19).
The reading adds to §7.8-C2's disambiguation. It moves no §7.4 outcome and no §7.6 region.

**On the confirmatory path since 2026-12-04.** The Phase-3 record carries the carrying rule's
readout (the excesses and their covariance), and the post-lock outcome report reads it after a
Test-A rejection through :func:`classify_lag_readout`
(:func:`gcpsig.supervised.main_set_outcome.lag_reading`; ``docs/commitment_registry.yaml``,
``s1-lag-structure-reading``). The verification runner reads :func:`classify_lag_structure`, which
is that function on a result object.

The gap it closes
-----------------
§7.6's persistence conjunct removes a profile from the correlation locus when most of its
level-2 second-moment excess is carried by products of *different* seconds. Two different
mechanisms do that and the conjunct cannot tell them apart (§7.8-C2, as adopted 2026-09-18): a
**window-long push** of mixed sign — every product ``x_i x_j`` in the window gains the same
``μ²``, whatever the separation — and **temporal correlation**, whose products decay with
separation, by ``φ`` per second for an AR(1). Level 2 cannot separate them because it sees only
the *total* of the cross products (``docs/phase6_diagnostics.md`` 2026-09-18, third entry: the
level-2 quadratic coordinates have rank 2 over the six sub-path moments). The quadratic
coordinates of levels 2–4 recover the whole sub-path second-moment matrix exactly, and with it
the lag-1 and lag-2 excesses separately (:attr:`TestBResult.lag_excess`).

The reading
-----------
With ``γ_1``, ``γ_2`` the lag-1 and lag-2 excesses, the persistent part is **flat** when at least
half of the lag-1 excess survives one more second, ``γ_2 ≥ γ_1/2``, and **decaying** when it
does not. A push of either sign is flat (``γ_2 = γ_1``); AR(1) temporal correlation decays at its
own ``φ``. The threshold is fixed by what the question means — "halves within a second", a
correlation time of ``1/ln 2 ≈ 1.44`` s, the same one-second timescale the correlation label
was given on 2026-09-17 — not selected from a calibration run.

It is read as a test, not as a point cut, because the error depends on the size: the linear
contrast ``d = γ̂_2 − γ̂_1/2`` has a standard error from
:attr:`TestBResult.lag_excess_covariance`, and the reading is

- ``FLAT`` when ``γ̂_1`` is positive and resolved and ``d`` is resolved above 0;
- ``DECAYING`` when ``γ̂_1`` is positive and resolved and ``d`` is resolved below 0;
- ``UNRESOLVED`` otherwise — no resolved lag-1 excess, or ``d`` within its interval of 0.

"Resolved" is ``z = 1.96`` either way: one-sided at 2.5% for ``γ̂_1``, which must be resolved
*above* zero, and two-sided at 5% for the contrast (amendment 2026-10-01, sixth entry; this read
"a two-sided 95% interval" for both, the wording that amendment corrected in §7.8). A ``γ̂_1``
resolved below zero, anti-persistence, reads ``UNRESOLVED``. A reading that can say "not
resolved" is the honest form for a quantity whose precision grows with the effect: a point cut on
the ratio ``γ̂_2/γ̂_1`` reads a push whose lag-1 excess is three standard errors as decaying about
one time in six, where this reading does so about one time in 650 — and says ``UNRESOLVED``
for most of the rest (``docs/phase6_diagnostics.md`` 2026-09-18, third entry).

What it cannot separate
-----------------------
- A push from **slowly decaying** correlation: a shared factor with ``φ = 0.9`` loses 10% per
  second and reads flat, as it should under the definition. The headline sub-path carries lags 1
  and 2 only (§7.8-A5), and the τ_s = 15 rung does not help — its quadratic coordinates span 14 of
  the 120 moments, so no lag readout exists there.
- **Within-egg** from **inter-egg** temporal correlation: both decay. (The lag-0 excess differs —
  zero variance excess for a variance-preserving within-egg AR(1), ``(N−1)ρ`` for a correlated
  factor — but no reading is built on that here.)
- A push's **sign structure**: mixed and consistent pushes are both flat. The §7.6 sign-breaking
  share separates those.

References
----------
- ``docs/pre_registration.md`` §7.8-C2 (the disambiguation this reading adds to), §7.8-A5 (the
  lags the headline sub-path carries), §7.6 (the persistence conjunct whose two mechanisms it
  separates).
- ``docs/preregistration_design_notes.md`` 2026-09-18, second entry (the argument).
- ``docs/phase6_diagnostics.md`` 2026-09-18, third entry (the measurements), and 2026-09-19 (the
  pre-committed verification: PASS, one misread criterion met exactly on its bound).
- ``docs/amendments.md`` 2026-09-19, second entry (the adoption).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from enum import Enum
from typing import Final

import numpy as np
import numpy.typing as npt

from gcpsig.supervised.test_b import TestBResult

#: The persistent part is flat when at least this fraction of the lag-1 excess survives one more
#: second (``γ_2 ≥ LAG_DECAY_THRESHOLD · γ_1``) — fixed by argument: "halves within a second".
LAG_DECAY_THRESHOLD: Final[float] = 0.5
#: The resolution z for both: one-sided at 2.5% for the lag-1 excess, two-sided at 5% for the
#: contrast (amendment 2026-10-01, sixth entry).
LAG_RESOLUTION_Z: Final[float] = 1.96

#: How far below zero the contrast's variance may round, as a share of its terms' size
#: (:func:`_contrast_variance`). Nothing is decided at it: rounding is near 1e-16 of the terms.
_VARIANCE_ROUNDING: Final[float] = 1e-9


class LagStructure(str, Enum):
    """The three readings of the persistent part's lag structure."""

    #: At least half the lag-1 excess survives one more second — a window-long push, or
    #: correlation decaying more slowly than that.
    FLAT = "flat"
    #: Less than half survives — temporal correlation on the one-second scale.
    DECAYING = "decaying"
    #: No resolved lag-1 excess, or the contrast is within its interval of the threshold.
    UNRESOLVED = "unresolved"


def lag_contrast(result: TestBResult) -> tuple[float, float]:
    """Return ``d = γ̂_2 − LAG_DECAY_THRESHOLD · γ̂_1`` and its standard error.

    Raises
    ------
    ValueError
        As :func:`classify_lag_structure`.
    """
    return lag_readout_contrast(result.lag_excess, result.lag_excess_covariance)


def lag_readout_contrast(
    lag_excess: Mapping[int, float], covariance: npt.NDArray[np.float64]
) -> tuple[float, float]:
    """:func:`lag_contrast` on the readout itself: the excesses by lag and their covariance.

    Raises
    ------
    ValueError
        As :func:`classify_lag_readout`.
    """
    excess, cov = _require_lag_readout(lag_excess, covariance)
    contrast = excess[2] - LAG_DECAY_THRESHOLD * excess[1]
    return float(contrast), math.sqrt(_contrast_variance(cov))


def _contrast_variance(cov: npt.NDArray[np.float64]) -> float:
    """Return the variance of ``d = γ̂_2 − γ̂_1/2`` under ``cov``, refusing one below zero.

    A covariance matrix gives no negative variance, but the sum can round below zero where the two
    lags move together, by at most a few ulps of its terms. That reads as zero. A value further
    below is a matrix that is no covariance, and reading it as zero would make the contrast certain.
    """
    weights = np.zeros(cov.shape[0], dtype=np.float64)
    weights[1], weights[2] = -LAG_DECAY_THRESHOLD, 1.0
    variance = float(weights @ cov @ weights)
    terms = float(np.abs(weights) @ np.abs(cov) @ np.abs(weights))
    if variance < -_VARIANCE_ROUNDING * terms:
        raise ValueError(f"the lag contrast's variance is negative: {variance}")
    return max(variance, 0.0)


def classify_lag_structure(result: TestBResult) -> LagStructure:
    """Return the §7.8-C2 lag reading of a Test-B result.

    Read only after a Test-A rejection, like the §7.6 locus; this function does not check that.

    Parameters
    ----------
    result
        A Test-B result computed with a sub-path scale (``tau`` passed to
        :func:`gcpsig.supervised.test_b.run_test_b_on_features`) of at least 3.

    Returns
    -------
    LagStructure
        See the module docstring.

    Raises
    ------
    ValueError
        If ``result`` carries no lag readout, carries fewer than three lags, or carries a
        non-finite excess or covariance — refused rather than read as ``UNRESOLVED``, since a
        comparison against ``nan`` is false and would pass as a verdict. Or if a variance is
        negative (:func:`classify_lag_readout`).
    """
    return classify_lag_readout(result.lag_excess, result.lag_excess_covariance)


def classify_lag_readout(
    lag_excess: Mapping[int, float], covariance: npt.NDArray[np.float64]
) -> LagStructure:
    """Return the §7.8-C2 lag reading of a lag readout: :func:`classify_lag_structure`'s reading.

    The readout is :attr:`TestBResult.lag_excess` and :attr:`TestBResult.lag_excess_covariance`
    as a record carries them (the Phase-3 record's ``test_b_carrying_locus`` block), so the
    post-lock reading can read it without the result object. :func:`classify_lag_structure` is
    this on a result, so the two cannot read differently.

    Raises
    ------
    ValueError
        If the readout is empty, carries fewer than three lags, its lags are not ``0 … n − 1``,
        the covariance is not ``n × n``, any value is not finite, or a variance is negative: one
        of the covariance's diagonal, or the contrast's (:func:`_contrast_variance`).
    """
    excess, cov = _require_lag_readout(lag_excess, covariance)
    gamma1 = excess[1]
    se1 = math.sqrt(float(cov[1, 1]))
    if not gamma1 > LAG_RESOLUTION_Z * se1:
        return LagStructure.UNRESOLVED
    contrast, se = lag_readout_contrast(lag_excess, covariance)
    if contrast > LAG_RESOLUTION_Z * se:
        return LagStructure.FLAT
    if contrast < -LAG_RESOLUTION_Z * se:
        return LagStructure.DECAYING
    return LagStructure.UNRESOLVED


def _require_lag_readout(
    lag_excess: Mapping[int, float], covariance: npt.NDArray[np.float64]
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """Return the readout as a vector indexed by lag and its covariance, refusing one not readable."""
    n_lags = len(lag_excess)
    if n_lags == 0:
        raise ValueError(
            "result carries no lag readout — pass the sub-path scale (tau) to "
            "run_test_b_on_features"
        )
    if n_lags < 3:
        raise ValueError(
            f"the lag reading needs lags 1 and 2; the readout has lags 0..{n_lags - 1}"
        )
    if sorted(lag_excess) != list(range(n_lags)):
        raise ValueError(f"the readout's lags are {sorted(lag_excess)}, not 0..{n_lags - 1}")
    cov = np.asarray(covariance, dtype=np.float64)
    if cov.shape != (n_lags, n_lags):
        raise ValueError(f"lag covariance has shape {cov.shape}; expected ({n_lags}, {n_lags})")
    excess = np.asarray([lag_excess[k] for k in range(n_lags)], dtype=np.float64)
    if not (np.isfinite(excess).all() and np.isfinite(cov).all()):
        raise ValueError("lag readout is not finite")
    if np.any(np.diag(cov) < 0.0):
        raise ValueError(f"the lag covariance has a negative variance: {np.diag(cov)}")
    _contrast_variance(cov)
    return excess, cov
