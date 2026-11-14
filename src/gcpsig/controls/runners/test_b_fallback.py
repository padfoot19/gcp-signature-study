r"""§10's Test B fallback: its trigger, read on the §9 calibration's injections.

Implements ``docs/pre_registration.md`` §10's row "Test B's max-statistic FWER is dominated by one
level (measurable at §9)", as amendment 2026-11-14 (third entry) reads it. Test B's family-wise
control switches from §6.2's single-step max-statistic (on standardised level statistics,
amendment 2026-11-13) to Bonferroni on the per-level unadjusted p-values when, under an injection
whose mechanism sits at level n, level n's adjusted p cannot reach α although its unadjusted p
does.

Read per replicate, those words fire whenever one replicate lands between the two p-values, which
happens by construction, the flaw amendment 2026-09-01 removed from the old trigger. The owner's
reading (2026-11-14) is paired and comparative:

- **Where.** Each §9 injection: generator (ii)'s bracket curve at the selected c, read at its
  first grid point reaching the target Test-A power (the upper point of ρ\*'s interval), and each
  directional cell of §7.6's verification.
- **The level n.** The level with the largest median c-scaled share in that point's replicates,
  measured in the same replicates rather than assigned by mechanism.
- **The test.** Bonferroni localises level n (``L·p_n < α``) in significantly more replicates than
  the max-statistic does (``p_n^FWER < α``): an exact one-sided McNemar test on the discordant
  replicates, at :data:`MCNEMAR_LEVEL`.
- **The switch.** Bonferroni if any injection's reading fires.

The readings consume only what the replicates record, so they cost nothing beyond the runs.

References
----------
McNemar, Q. (1947). Note on the sampling error of the difference between correlated proportions
or percentages. *Psychometrika* 12(2), 153–157.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

import numpy as np
from scipy.stats import binomtest

from gcpsig.controls.runners.event_set_calibration import BracketCurveResult
from gcpsig.supervised.test_b import FamilyWiseControl, bonferroni_level_p_values

#: The exact McNemar test's level (amendment 2026-11-14, third entry).
MCNEMAR_LEVEL: Final[float] = 0.05


@dataclass(frozen=True)
class TriggerReading:
    """§10's trigger on one injection: its level n, the paired rejections and the McNemar test."""

    injection: str
    #: The bracket point read, or ``None`` for a fixed-size cell.
    rho: float | None
    level: int
    n_replicates: int
    max_statistic_rejections: int
    bonferroni_rejections: int
    bonferroni_only: int
    max_statistic_only: int
    mcnemar_p: float
    fired: bool


def mcnemar_one_sided_p(bonferroni_only: int, max_statistic_only: int) -> float:
    """Return the exact one-sided McNemar p that Bonferroni rejects more often than maxT.

    Under the null the ``bonferroni_only + max_statistic_only`` discordant replicates split as a
    fair coin; the p is the upper binomial tail at ``bonferroni_only``. With no discordant
    replicate the procedures agree everywhere and the p is 1.
    """
    if bonferroni_only < 0 or max_statistic_only < 0:
        raise ValueError("discordant counts must be non-negative")
    n = bonferroni_only + max_statistic_only
    if n == 0:
        return 1.0
    return float(binomtest(bonferroni_only, n, 0.5, alternative="greater").pvalue)


def mechanism_level(median_level_shares: Sequence[float]) -> int:
    """Return the 1-based level with the largest median c-scaled share.

    Raises
    ------
    ValueError
        If no share is finite and positive: such a point locates no mechanism.
    """
    shares = np.asarray(median_level_shares, dtype=np.float64)
    if shares.size == 0 or not np.all(np.isfinite(shares)) or not np.any(shares > 0.0):
        raise ValueError(f"no level carries a positive share: {median_level_shares!r}")
    return int(np.argmax(shares)) + 1


def _reading(
    *,
    injection: str,
    rho: float | None,
    level: int,
    n_replicates: int,
    counts: tuple[int, int, int, int],
) -> TriggerReading:
    k_max, k_bon, bon_only, max_only = counts
    p = mcnemar_one_sided_p(bon_only, max_only)
    return TriggerReading(
        injection=injection,
        rho=rho,
        level=level,
        n_replicates=n_replicates,
        max_statistic_rejections=k_max,
        bonferroni_rejections=k_bon,
        bonferroni_only=bon_only,
        max_statistic_only=max_only,
        mcnemar_p=p,
        fired=p < MCNEMAR_LEVEL,
    )


def read_curve_trigger(curve: BracketCurveResult, *, injection: str) -> TriggerReading | None:
    """Read the trigger on a §9 bracket curve, at its first point reaching the target power.

    Returns ``None`` when no point reaches the curve's target Test-A power: the injection has no
    crossing point to read, which the caller reports.

    Raises
    ------
    ValueError
        If the point read did not record Test B's p-values.
    """
    for point in curve.points:
        if point.test_a_power >= curve.target_power:
            if point.test_b_level_rejections is None:
                raise ValueError(
                    f"{injection}: the point at rho = {point.rho} recorded no Test B p-values"
                )
            level = mechanism_level(point.median_level_shares)
            return _reading(
                injection=injection,
                rho=point.rho,
                level=level,
                n_replicates=point.n_replicates,
                counts=point.test_b_level_rejections[level - 1],
            )
    return None


def read_cell_trigger(
    records: Sequence[Mapping[str, Any]], *, injection: str, alpha: float
) -> TriggerReading:
    """Read the trigger on one fixed-size cell's replicate records (§7.6's directional cells).

    Each record carries ``level_share`` (c-scaled, at the run's c), ``total``,
    ``test_b_p_unadjusted`` and ``test_b_p_fwer``. The level is read on the replicates with a
    positive total, as the cell's own summary reads shares; the paired counts on every replicate.

    Raises
    ------
    ValueError
        If there are no records, a record lacks Test B's p-values, or ``alpha`` is not in (0, 1).
    """
    if not records:
        raise ValueError(f"{injection}: no records")
    if not 0.0 < alpha < 1.0 or math.isnan(alpha):
        raise ValueError(f"alpha must lie in (0, 1); got {alpha}")
    live = [r for r in records if r["total"] > 0.0]
    if not live:
        raise ValueError(f"{injection}: every replicate's total is non-positive")
    shares = np.median(np.asarray([r["level_share"] for r in live], dtype=np.float64), axis=0)
    level = mechanism_level(shares.tolist())
    k_max = k_bon = bon_only = max_only = 0
    for r in records:
        unadjusted = r.get("test_b_p_unadjusted")
        adjusted = r.get("test_b_p_fwer")
        if unadjusted is None or adjusted is None:
            raise ValueError(f"{injection}: replicate {r.get('replicate')} has no Test B p-values")
        by_max = float(adjusted[level - 1]) < alpha
        bonferroni = bonferroni_level_p_values(dict(enumerate(unadjusted, start=1)))
        by_bon = bonferroni[level] < alpha
        k_max += by_max
        k_bon += by_bon
        bon_only += by_bon and not by_max
        max_only += by_max and not by_bon
    return _reading(
        injection=injection,
        rho=None,
        level=level,
        n_replicates=len(records),
        counts=(k_max, k_bon, bon_only, max_only),
    )


def fallback_control(readings: Sequence[TriggerReading]) -> FamilyWiseControl:
    """Return the family-wise control K registers: Bonferroni if any reading fired.

    Raises
    ------
    ValueError
        If there is no reading: the trigger was not read, which K cannot register as a pass.
    """
    if not readings:
        raise ValueError("§10's trigger was read on no injection")
    return "bonferroni" if any(r.fired for r in readings) else "max_statistic"
