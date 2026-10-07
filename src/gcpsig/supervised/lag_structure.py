"""§7.8-C2 — whether the persistent part of a detected difference lasts across the second.

Status — adopted 2026-09-19
---------------------------
Adopted by ``docs/amendments.md`` 2026-09-19 (second entry). That followed the verification
pre-committed in ``docs/preregistration_design_notes.md`` 2026-09-18 (second entry), which passed
at the production geometry (Atlas array 1009207[], ``docs/phase6_diagnostics.md`` 2026-09-19).
The reading adds to §7.8-C2's disambiguation. It moves no §7.4 outcome and no §7.6 region.

**Not yet on the confirmatory path.** Its only callers are the verification runner and the tests.
The Phase-3 reporting layer that will read it off Test B's result is owed with the rest of that
layer (``docs/commitment_registry.yaml``, ``s1-lag-structure-reading``).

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
from enum import Enum
from typing import Final

import numpy as np

from gcpsig.supervised.test_b import TestBResult

#: The persistent part is flat when at least this fraction of the lag-1 excess survives one more
#: second (``γ_2 ≥ LAG_DECAY_THRESHOLD · γ_1``) — fixed by argument: "halves within a second".
LAG_DECAY_THRESHOLD: Final[float] = 0.5
#: The resolution z for both: one-sided at 2.5% for the lag-1 excess, two-sided at 5% for the
#: contrast (amendment 2026-10-01, sixth entry).
LAG_RESOLUTION_Z: Final[float] = 1.96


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
    _require_lag_readout(result)
    weights = np.zeros(len(result.lag_excess), dtype=np.float64)
    weights[1], weights[2] = -LAG_DECAY_THRESHOLD, 1.0
    contrast = result.lag_excess[2] - LAG_DECAY_THRESHOLD * result.lag_excess[1]
    variance = float(weights @ result.lag_excess_covariance @ weights)
    return contrast, math.sqrt(max(variance, 0.0))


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
        comparison against ``nan`` is false and would pass as a verdict.
    """
    _require_lag_readout(result)
    gamma1 = result.lag_excess[1]
    se1 = math.sqrt(max(float(result.lag_excess_covariance[1, 1]), 0.0))
    if not gamma1 > LAG_RESOLUTION_Z * se1:
        return LagStructure.UNRESOLVED
    contrast, se = lag_contrast(result)
    if contrast > LAG_RESOLUTION_Z * se:
        return LagStructure.FLAT
    if contrast < -LAG_RESOLUTION_Z * se:
        return LagStructure.DECAYING
    return LagStructure.UNRESOLVED


def _require_lag_readout(result: TestBResult) -> None:
    n_lags = len(result.lag_excess)
    if n_lags == 0:
        raise ValueError(
            "result carries no lag readout — pass the sub-path scale (tau) to "
            "run_test_b_on_features"
        )
    if n_lags < 3:
        raise ValueError(
            f"the lag reading needs lags 1 and 2; the readout has lags 0..{n_lags - 1}"
        )
    if result.lag_excess_covariance.shape != (n_lags, n_lags):
        raise ValueError(
            f"lag covariance has shape {result.lag_excess_covariance.shape}; expected "
            f"({n_lags}, {n_lags})"
        )
    values = np.asarray(list(result.lag_excess.values()), dtype=np.float64)
    if not (np.isfinite(values).all() and np.isfinite(result.lag_excess_covariance).all()):
        raise ValueError("lag readout is not finite")
