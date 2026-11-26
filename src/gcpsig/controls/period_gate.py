r"""§6.8.6's gate on a rejection §5.3's second window rule carries (amendment 2026-11-25).

The gate reads the carrying reading: the carrying half's statistic, against that half's own floor
(§9.2). The rule weighs every event the same, so a subset is a set of events and its share is its
share of the events. Removing an egg takes it out of every tile of every schedule, the event's and
its shadows'. The leverage decile is the tenth of events whose removal changes the statistic most,
and an event's §6.9.4 metrics are read over its tiles. The axes, the cut of a third and the 10%
admissibility are :mod:`gcpsig.controls.genuineness`'s, which decides.

What this module computes is the period-specific part: the carrying half's statistic without each
subset of events, from the blocks' sums (:mod:`gcpsig.supervised.period_rule`), and the roster the
gate reads. What needs the archive comes from the caller: each event's calendar year and active-egg
count, its three §6.9.4 metrics over its tiles, and the blocks' sums recomputed without each egg,
with each egg's share. *(In the measurement an egg was removed from the event tiles only, which its
null eggs make equivalent: ``docs/phase3_diagnostics.md`` 2026-11-25.)*

**Not wired.** The gate is not yet composed on the archive for either rule
(``s1-genuineness-gate``, ``s1-period-rule-readings``).

References
----------
- ``docs/pre_registration.md`` §6.8.6, §5.3.
- ``docs/amendments.md`` 2026-11-25.
- ``scripts/study1_period_tree.py`` and ``scripts/study1_parity_tree.py``, ``period_gate``: the
  measured composition this follows.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
import numpy.typing as npt

from gcpsig.controls.genuineness import (
    N_TERTILES,
    GenuinenessReport,
    SubsetFamily,
    SubsetResult,
    genuineness_gate,
    integrity_subsets,
    leverage_decile,
)
from gcpsig.supervised import period_rule as pr


def half_statistic(block: pr.BlockSums, half: pr.Half, *, depth: int) -> float:
    """Return one half's statistic on φ-weighted block sums (the gate's effect size)."""
    groups = pr.feature_groups(depth)
    observed = pr.group_statistics(
        block, groups, np.zeros((1, block.sums.shape[0]), dtype=np.int64)
    )[0]
    return float(observed[0::2].sum() if half == "keep" else observed[1::2].sum())


def without_blocks(block: pr.BlockSums, drop: npt.NDArray[np.int64]) -> pr.BlockSums:
    """Return the blocks' sums with the blocks ``drop`` names left out.

    Raises
    ------
    ValueError
        If fewer than two blocks would remain.
    """
    keep = np.ones(block.sums.shape[0], dtype=bool)
    keep[np.asarray(drop, dtype=np.int64)] = False
    if keep.sum() < 2:
        raise ValueError(f"a leave-out must leave two blocks; {int(keep.sum())} remain")
    return pr.BlockSums(
        sums=block.sums[keep], squares=block.squares[keep], n_tiles=block.n_tiles[keep]
    )


def count_tertiles(active_eggs: Sequence[float]) -> tuple[npt.NDArray[np.int64], ...]:
    """Return the events split into three by active-egg count, fewest first, ties in event order."""
    order = np.argsort(np.asarray(active_eggs), kind="stable").astype(np.int64)
    return tuple(np.array_split(order, N_TERTILES))


def period_gate(
    block: pr.BlockSums,
    half: pr.Half,
    *,
    depth: int,
    floor: float,
    years: Sequence[int],
    active_eggs: Sequence[float],
    integrity: npt.NDArray[np.float64],
    without_egg: Mapping[str, tuple[pr.BlockSums, float]],
) -> GenuinenessReport:
    """Run §6.8.6's gate on the carrying half of a period-carried rejection.

    Parameters
    ----------
    block
        The blocks' sums, φ-weighted at the locked c, as the rule read them.
    half
        The half that carried the rule's p.
    depth, floor
        The rule's depth, and the carrying half's §9.2 floor.
    years, active_eggs, integrity
        Each block's event's calendar year, its active-egg count, and its three §6.9.4 metrics over
        its tiles (``(blocks, 3)``, larger worse), in block order.
    without_egg
        For each egg contributing to an event tile, the blocks' sums with it removed from every
        tile of every schedule, and its share of the evidence.

    Raises
    ------
    ValueError
        If the per-block inputs do not have one entry a block, or the gate refuses its roster.
    """
    n = block.sums.shape[0]
    if len(years) != n or len(active_eggs) != n or integrity.shape != (n, 3):
        raise ValueError("years, active eggs and integrity metrics need one entry a block")

    def es(sums: pr.BlockSums) -> float:
        return half_statistic(sums, half, depth=depth)

    rows: list[SubsetResult] = []

    def leave_out(family: SubsetFamily, name: str, ids: npt.NDArray[np.int64]) -> None:
        # A leave-out leaving fewer than two events has no statistic: nothing is left of the
        # effect. Its share is over a half, so it cannot trigger; it is reported.
        left = n - np.unique(ids).size
        value = es(without_blocks(block, ids)) if left >= 2 else 0.0
        rows.append(SubsetResult(family, name, float(ids.size / n), value))

    for egg, (sums, share) in sorted(without_egg.items()):
        rows.append(SubsetResult(SubsetFamily.SINGLE_EGG, egg, float(share), es(sums)))
    year_of = np.asarray(years, dtype=np.int64)
    year_names = [f"year-{int(y)}" for y in np.unique(year_of)]
    for year, name in zip(np.unique(year_of), year_names, strict=True):
        leave_out(
            SubsetFamily.CALENDAR_YEAR, name, np.flatnonzero(year_of == year).astype(np.int64)
        )
    means = block.schedule_means()
    shadows = means[:, 1:, :].reshape(-1, means.shape[2])
    leave_out(
        SubsetFamily.LEVERAGE_DECILE, "leverage-decile", leverage_decile(means[:, 0, :], shadows)
    )
    for i, ids in enumerate(count_tertiles(active_eggs), 1):
        leave_out(SubsetFamily.COUNT_TERTILE, f"count-tertile-{i}", ids)
    tertiles, sliver = integrity_subsets(np.asarray(integrity, dtype=np.float64))
    for i, ids in enumerate(tertiles, 1):
        leave_out(SubsetFamily.INTEGRITY_TERTILE, f"integrity-tertile-{i}", ids)
    # An empty sliver holds no evidence: its share is 0, so it cannot trigger (§6.8.6).
    leave_out(SubsetFamily.INTEGRITY_SLIVER, "integrity-sliver", sliver)
    return genuineness_gate(
        tuple(rows),
        es_full=es(block),
        es_floor=floor,
        eggs=sorted(without_egg),
        years=year_names,
    )
