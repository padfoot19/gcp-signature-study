r"""Phase 5's reading of §5.3's second window rule: the joint test on every tile against its shadows.

§6.7 as amended 2026-11-25: Phase 5's joint test is also read on the registered periods. Each tile
gives the M_b triple Phase 5 reads from a window (off-diagonal mean, spectral radius, participation
ratio); the triples of every event tile and every shadow tile are coordinate-standardised over the
set's tiles; and the statistic is the period Test A's event-weighted linear MMD² on them, under its
block null (:mod:`gcpsig.supervised.period_rule`). It is linear where the central joint test is RBF,
since an RBF over a set's tiles has no block-sum form. Its p combines with the central joint test's
by twice the smaller, at most 1 (:func:`phase5_two_rules`).

**Not wired.** No Phase-5 run on the archive exists yet for either reading; this is the period
reading's statistic and combination, for that run to call (``s1-period-rule-readings``). Which
tiles a block holds is the period rule's (:mod:`gcpsig.supervised.phase3.period`): the same kept
positions, the same five shadows. What §6.7 says of active-egg counts, its exact-active-set
preference and its coverage matching, was written for matched windows and is not restated for
tiles against shadows; the measurement held every egg count at thirty.

References
----------
- ``docs/pre_registration.md`` §5.3, §6.7, §7.1.
- ``docs/amendments.md`` 2026-11-25.
- ``docs/phase3_diagnostics.md`` 2026-11-21 (the period Phase 5 floor, stage 2a) and 2026-11-23
  (third entry: the floor at the spread point, provisional).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.mmd.bootstrap import interval_above_zero
from gcpsig.mmd.permutation import require_prereg_permutations
from gcpsig.network.phase5 import (
    NULL_DRAWS,
    NullTable,
    registered_triple,
    require_null_draws,
    require_null_table,
    standardised_triple,
)
from gcpsig.paths.window import Window
from gcpsig.supervised import period_rule as pr

#: The stream tag that keeps the period Phase 5 draws apart from the period Test A's.
PHASE5_STREAM: Final[int] = 5
_ALL: Final[tuple[npt.NDArray[np.intp], ...]] = (np.arange(3, dtype=np.intp),)


def tile_triple(
    window: Window,
    *,
    null_draws: int | None = NULL_DRAWS,
    exploratory_reason: str | None = None,
    null_table: NullTable | None = None,
) -> npt.NDArray[np.float64]:
    """Return a tile's M_b triple as Phase 5 reads one from a window (§6.7).

    Against its own null since amendment 2026-11-27
    (:func:`gcpsig.network.phase5.standardised_triple`); ``None`` reads the registered triple,
    which, like fewer than :data:`gcpsig.network.phase5.NULL_DRAWS` draws, needs a reason. A
    ``null_table`` replaces the tile's own draws with the table's, a calibration's limit for a
    tile with every second valid, and needs a reason too.

    Raises
    ------
    ProtocolViolationError
        As :func:`gcpsig.network.phase5.require_null_draws` and
        :func:`gcpsig.network.phase5.require_null_table`.
    """
    if null_table is not None:
        require_null_table(
            null_table,
            context="§6.7 period reading, one tile",
            exploratory_reason=exploratory_reason,
        )
        return standardised_triple(window, table=null_table)
    require_null_draws(
        null_draws, context="§6.7 period reading, one tile", exploratory_reason=exploratory_reason
    )
    if null_draws is None:
        return registered_triple(window)
    return standardised_triple(window, draws=null_draws)


def standardised_blocks(
    triples: Sequence[npt.NDArray[np.float64]],
) -> list[npt.NDArray[np.float64]]:
    """Return each block's ``(6, tiles, 3)`` triples standardised over the set's tiles.

    Each coordinate is centred and scaled by its mean and SD over every tile of every schedule of
    every block; a coordinate with no spread passes through unscaled, as
    :func:`gcpsig.network.phase5._standardise_pooled` passes one.

    Raises
    ------
    ValueError
        If a block is not ``(6, n ≥ 1, 3)``.
    """
    blocks = [np.asarray(t, dtype=np.float64) for t in triples]
    for b in blocks:
        if b.ndim != 3 or b.shape[0] != pr.SCHEDULES_PER_BLOCK or b.shape[1] < 1 or b.shape[2] != 3:
            raise ValueError(f"a block's triples are (6, n >= 1, 3); got {b.shape}")
    pooled = np.concatenate([b.reshape(-1, 3) for b in blocks])
    mean = pooled.mean(axis=0)
    std = pooled.std(axis=0)
    std = np.where(std > 0.0, std, 1.0)
    return [(b - mean) / std for b in blocks]


@dataclass(frozen=True)
class PeriodPhase5Result:
    """The period reading of Phase 5's joint test on one event set."""

    statistic: float
    p: float
    n_blocks: int
    n_permutations: int
    #: §7.1's interval for this reading, the permutation shift on its own block permutations,
    #: [S − q₉₇.₅, S − q₂.₅] (amendment 2026-11-29, sixth entry).
    interval: tuple[float, float]


def period_phase5_test(
    triples: Sequence[npt.NDArray[np.float64]],
    *,
    n_permutations: int,
    seed: int | None = None,
    exploratory_reason: str | None = None,
) -> PeriodPhase5Result:
    """Return the period Phase 5 joint test on each block's ``(6, tiles, 3)`` tile triples.

    The event-weighted linear MMD² on the standardised triples (:func:`standardised_blocks`),
    under the block null at B = 10,000, its p counted as §6.1 counts. Without a ``seed`` the
    draws are keyed on :data:`gcpsig.config.RNG_SEED`, the block count and :data:`PHASE5_STREAM`.

    Raises
    ------
    ValueError
        If fewer than two blocks are given, or the statistic is not finite.
    ProtocolViolationError
        If ``n_permutations`` is below the pre-registered B without a reason.
    """
    require_prereg_permutations(
        n_permutations, context="§6.7 period reading", exploratory_reason=exploratory_reason
    )
    if len(triples) < 2:
        raise ValueError(f"the period reading needs at least two blocks; got {len(triples)}")
    block = pr.block_sums(standardised_blocks(triples), _ALL)
    n_blocks = block.sums.shape[0]
    rng = np.random.default_rng(
        np.random.SeedSequence(entropy=[RNG_SEED, n_blocks, pr.SCHEDULES_PER_BLOCK, PHASE5_STREAM])
        if seed is None
        else seed
    )
    observed = float(
        pr.group_statistics(block, _ALL, np.zeros((1, n_blocks), dtype=np.int64))[0, 0]
    )
    permuted = pr.group_statistics(block, _ALL, pr.draw_choices(n_blocks, n_permutations, rng))[
        :, 0
    ]
    if not (np.isfinite(observed) and np.isfinite(permuted).all()):
        raise ValueError("non-finite period Phase 5 statistic: check the tile triples")
    p = float((1 + int(np.sum(permuted >= observed))) / (n_permutations + 1))
    q_lo, q_hi = np.percentile(permuted, [2.5, 97.5])
    return PeriodPhase5Result(
        observed, p, n_blocks, n_permutations, (float(observed - q_hi), float(observed - q_lo))
    )


@dataclass(frozen=True)
class Phase5Reading:
    """Phase 5's joint test read under the two window rules: what §7.1 and §7.4 zone."""

    p: float
    carrier: pr.Rule
    statistic: float
    #: The carrying reading's floor; ``None`` where §6.7's central floor does not exist, so the
    #: central reading has no clean-rejection zone (§6.8, "Replicate counts").
    floor: float | None
    #: The carrying reading's §7.1 interval: the central joint test's event bootstrap, or the
    #: period reading's permutation shift (amendment 2026-11-29, sixth entry); ``None`` where the
    #: central reading carries and no interval was computed.
    interval: tuple[float | None, float | None] | None = None

    @property
    def interval_excludes_null(self) -> bool:
        """Whether the interval lies wholly above 0, read on the side the p tests (§7.1).

        Tests A and B read theirs the same way (:func:`gcpsig.mmd.bootstrap.interval_above_zero`).

        Raises
        ------
        ValueError
            If there is no interval to read, it was withheld, or it is not two finite values in
            order.
        """
        if self.interval is None:
            raise ValueError("the carrying reading has no interval to read")
        return interval_above_zero(self.interval)


def phase5_two_rules(
    central_p: float,
    central_statistic: float,
    central_floor: float | None,
    period: PeriodPhase5Result,
    period_floor: float,
    central_interval: tuple[float | None, float | None] | None = None,
) -> Phase5Reading:
    """Return Phase 5's decision p and the reading carrying it (§6.7 as amended 2026-11-25).

    Twice the smaller of the central joint-RBF p and the period p, at most 1; the reading with the
    smaller p carries, the central one on a tie, and its statistic is read against its own floor:
    the joint-RBF MMD² against §6.7's floor, or the period statistic against its own (§9.2). The
    reading carries its interval: ``central_interval`` (the joint test's event bootstrap,
    :attr:`gcpsig.network.phase5.Phase5Result.joint_interval`) or the period reading's permutation
    shift.
    """
    p, carrier = pr.combined_p(central_p, period.p)
    if carrier == "central":
        return Phase5Reading(p, carrier, central_statistic, central_floor, central_interval)
    return Phase5Reading(p, carrier, period.statistic, period_floor, period.interval)


def _alone_p(p: float) -> float:
    if not 0.0 < p <= 1.0:
        raise ValueError(f"a p-value lies in (0, 1]; got {p}")
    return float(p)


def phase5_central_alone(
    central_p: float,
    central_statistic: float,
    central_floor: float | None,
    central_interval: tuple[float | None, float | None] | None = None,
) -> Phase5Reading:
    """Return Phase 5 read by its central reading alone, the period reading not run (§6.7).

    Amendment 2026-12-07 (second entry): "With one of the two readings not run, Phase 5 is read by
    the other alone, its p not doubled, as §5.3 reads an event with fewer than five admissible
    weeks by the central rule alone." The decision p is the central joint-RBF p itself, and the
    central reading carries with its own statistic, floor and interval, as
    :func:`phase5_two_rules` has it carry where it is the smaller.

    Raises
    ------
    ValueError
        If ``central_p`` is not in ``(0, 1]``.
    """
    return Phase5Reading(
        _alone_p(central_p), "central", central_statistic, central_floor, central_interval
    )


def phase5_period_alone(period: PeriodPhase5Result, period_floor: float) -> Phase5Reading:
    """Return Phase 5 read by its period reading alone, the central reading not run (§6.7).

    Amendment 2026-12-07 (second entry), as :func:`phase5_central_alone`: the decision p is the
    period reading's own block-null p, not doubled, and the period reading carries with its
    statistic, its floor (§9.2) and its permutation-shift interval.

    Raises
    ------
    ValueError
        If the period p is not in ``(0, 1]``.
    """
    return Phase5Reading(
        _alone_p(period.p), "period", period.statistic, period_floor, period.interval
    )
