r"""The §6.9 battery on the period rule's windows, for a rejection the period rule carries.

§6.9.1–§6.9.4 stratify Test A's carrying reading (amendment 2026-11-26, second entry). Where the
period rule carries, each is computed on its windows: an event's kept tiles are its event
windows, its five shadow schedules' tiles its baselines, each tile weighted by 1/√(its event's
tiles) as the carrying half weights it, and §5.3's block null stands in for each permutation of
event and baseline labels. This module holds those readings; the central window's are the
modules beside it.

- **§6.9.1 and §6.9.3** (:func:`run_period_stratified_test`): each stratum's carrying-half
  statistic, and each pair's difference with a 95% interval from a **paired bootstrap over
  blocks**, the event and its five shadows drawn together, one resample for every stratum. The
  decision rule and the result are the central reading's
  (:func:`gcpsig.alternatives.stratified.compose_stratified`). A stratum is a family's eggs
  (:func:`family_period_strata`, which rebuilds the tiles from the archive) or a category's events
  (:func:`category_period_strata`, a subset of the blocks).
- **§6.9.2** (:func:`period_site_effects`): each egg-at-a-site's Δ, the tile-weighted mean of its
  ⟨z²⟩ over its event tiles less that over its shadow tiles, regressed by §6.9.2's own entry point.
  An effect's ``event_windows`` counts the events the unit reports in, which §6.9.2's minimum
  of contributing events reads.
- **§6.9.4** (:func:`run_period_timing_test`): each tile's data-handling 3-vector, standardised
  over the set's tiles, under the block null: the joint statistic and one a metric, from the same
  permutations.

**The bootstrap from sums.** The carrying half's statistic is a fixed function of block
aggregates: each block's weighted event sum and all-schedule sum, their squared norms, and its
tiles. A block drawn c times enters each aggregate c times, as a block repeated c times does, so a
replicate is a few matrix products (:func:`resampled_group_statistics`); with every count one it
is :func:`gcpsig.supervised.period_rule.group_statistics`' observed row. A block drawn twice is two
blocks, as an event drawn twice is two events in the central reading's default bootstrap
(``baselines="matched"``, no tie correction).

**§6.9.4's Reporting on the period rule's windows** (the owner's decision of 2026-12-09, item
18 (a)): the out-of-bound rate ratio is reported on the kept tiles, event schedules against shadow
schedules (:meth:`PeriodAccumulator.out_of_bound_diagnostic`), and decides nothing. The RBF
companion is not owed on the block null, as §6.7 exempts its own period reading from its RBF.

**Not built here, stated:** §9.4's calibration of each reading, owed before a main-set file is
read.

References
----------
- ``docs/pre_registration.md`` §5.3, §6.9 (which reading the battery stratifies), §6.9.1–§6.9.4.
- ``docs/amendments.md`` 2026-11-26, second entry.
- Efron & Tibshirani (1993), *An Introduction to the Bootstrap*: the percentile interval.
- Gretton, Borgwardt, Rasch, Schölkopf & Smola (2012), *A kernel two-sample test*, JMLR 13: the
  unbiased MMD² estimator.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from itertools import groupby
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS
from gcpsig.alternatives.device_family import (
    FAMILIES,
    MIN_FAMILY_EGGS,
    N_CHANNELS,
    OTHER,
    FamilyOf,
    restrict_to_family,
)
from gcpsig.alternatives.egghosts import EggSite
from gcpsig.alternatives.population_density import EggEffect, SiteOf, sited, window_squares
from gcpsig.alternatives.stratified import ALPHA as STRATIFIED_ALPHA
from gcpsig.alternatives.stratified import (
    MIN_EVENTS,
    N_BOOT,
    StratifiedResult,
    bootstrap_counts,
    compose_stratified,
)
from gcpsig.alternatives.timing_archive import (
    SilentCounts,
    data_handling_feature,
    from_window,
    out_of_bound_counts,
    out_of_bound_rate_ratio,
    silent_eggs,
)
from gcpsig.config import RNG_SEED
from gcpsig.mmd.permutation import require_prereg_permutations
from gcpsig.network.period import standardised_blocks
from gcpsig.paths.features import NoCompleteSubpathError
from gcpsig.paths.polynomial_feature import FEATURE_FORM_IISIGNATURE, window_feature_in
from gcpsig.paths.signature import truncated_signature_dim
from gcpsig.paths.window import Window, build_window
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised.phase3.period import PeriodBlocks

F64 = npt.NDArray[np.float64]

#: The depth the carrying half is read at (§5.3: the headline's).
PERIOD_DEPTH: Final[int] = 5
#: What the period bootstrap draws, for the criterion.
RESAMPLED: Final[str] = "blocks, an event with its five shadows"
#: The baselines the period reading reads, recorded in the result.
SHADOW_BASELINES: Final[str] = "shadow_schedules"
#: §6.9.4's per-test level, as its central reading has it.
TIMING_ALPHA: Final[float] = 0.05
#: The stream §6.9.4's block null draws from, beside the period rule's own.
TIMING_STREAM: Final[int] = 694


def resampled_group_statistics(
    block: pr.BlockSums,
    groups: Sequence[npt.NDArray[np.intp]],
    counts: F64,
) -> F64:
    """Return each group's statistic on each resample, a block entering as often as it is drawn.

    ``counts`` is ``(R, blocks)``: row r draws block b ``counts[r, b]`` times. The event of each
    block is its schedule 0. A row of ones is
    :func:`gcpsig.supervised.period_rule.group_statistics`' observed row.

    Raises
    ------
    ValueError
        If ``counts`` is not ``(R, blocks)`` and non-negative, or the sums and squares disagree.
    """
    n_blocks, n_schedules, _ = block.sums.shape
    k = n_schedules - 1
    c = np.asarray(counts, dtype=np.float64)
    if c.ndim != 2 or c.shape[1] != n_blocks or (c < 0).any():
        raise ValueError(f"counts must be (R, {n_blocks}) and non-negative; got {c.shape}")
    if n_schedules != pr.SCHEDULES_PER_BLOCK or block.squares.shape != (
        n_blocks,
        n_schedules,
        len(groups),
    ):
        raise ValueError(f"sums {block.sums.shape} and squares {block.squares.shape} disagree")
    tiles = block.n_tiles.astype(np.float64)
    w = tiles**pr.TILE_WEIGHT_POWER
    order = np.concatenate(groups)
    bounds = np.cumsum([0, *(g.size for g in groups)])
    event = (block.sums[:, 0, :] * w[:, None])[:, order]
    every = (block.sums.sum(axis=1) * w[:, None])[:, order]
    event_squares = block.squares[:, 0, :] * (w**2)[:, None]
    every_squares = block.squares.sum(axis=1) * (w**2)[:, None]
    total = c @ (w * tiles)
    own_x = (c @ (w**2 * tiles)) / total**2
    own_y = own_x / k
    x_sum = c @ event
    mean_x = x_sum / total[:, None]
    mean_y = (c @ every - x_sum) / (k * total)[:, None]
    x_squares = c @ event_squares
    squares_x = x_squares / (total**2)[:, None]
    squares_y = (c @ every_squares - x_squares) / ((k * total) ** 2)[:, None]
    out = np.empty((c.shape[0], len(groups)), dtype=np.float64)
    for g in range(len(groups)):
        a, b = int(bounds[g]), int(bounds[g + 1])
        xx = np.einsum("ij,ij->i", mean_x[:, a:b], mean_x[:, a:b])
        yy = np.einsum("ij,ij->i", mean_y[:, a:b], mean_y[:, a:b])
        xy = np.einsum("ij,ij->i", mean_x[:, a:b], mean_y[:, a:b])
        out[:, g] = (
            (xx - squares_x[:, g]) / (1.0 - own_x)
            + (yy - squares_y[:, g]) / (1.0 - own_y)
            - 2.0 * xy
        )
    return out


def resampled_half(block: pr.BlockSums, half: pr.Half, counts: F64, *, depth: int) -> F64:
    """Return one half's statistic on each resample; ``nan`` where fewer than two blocks are drawn.

    Raises
    ------
    ValueError
        As :func:`resampled_group_statistics`, or if ``half`` is neither ``"keep"`` nor ``"flip"``.
    """
    if half not in ("keep", "flip"):
        raise ValueError(f"a half is 'keep' or 'flip'; got {half!r}")
    c = np.asarray(counts, dtype=np.float64)
    drawn = (c > 0).sum(axis=1)
    out = np.full(c.shape[0], np.nan)
    ok = drawn >= 2
    if ok.any():
        groups = pr.feature_groups(depth)
        values = resampled_group_statistics(block, groups, c[ok])
        out[ok] = values[:, 0::2].sum(axis=1) if half == "keep" else values[:, 1::2].sum(axis=1)
    return out


def short_block_resamples(counts: F64) -> int:
    """Return how many resamples draw fewer than two of a stratum's blocks, leaving it unread.

    ``counts`` is ``(R, the stratum's blocks)``: row r draws block b ``counts[r, b]`` times. A
    period stratum's rows are its blocks (:class:`PeriodStratum`), an event with its five shadows,
    and the carrying half's statistic needs two of them: :func:`resampled_half` reads a resample
    drawing fewer than two distinct blocks as ``nan``, and :func:`period_stratum_statistic` a
    stratum of fewer than two as ``None``. A stratum at the minimum with any such resample has a
    bootstrap that cannot be read, and §6.9.1 and §6.9.3 read it as one under the minimum on the
    period rule as on the central (amendment 2026-12-08, twenty-third entry;
    :func:`gcpsig.alternatives.stratified.compose_stratified`). Counted on the draws themselves,
    so a ``nan`` from any other cause is not read so.
    """
    c = np.asarray(counts, dtype=np.float64)
    return int(np.count_nonzero((c > 0).sum(axis=1) < 2))


@dataclass(frozen=True, eq=False)
class PeriodStratum:
    """One stratum of the period reading: its blocks, by place in the set, and their sums.

    ``blocks`` are φ-weighted at the locked c (:meth:`~gcpsig.supervised.period_rule.BlockSums.
    at_c`), one row a contributing block, in the order of ``positions``. ``eq=False`` because it
    carries arrays.
    """

    name: str
    #: Each contributing block's place in the set's blocks, ascending.
    positions: tuple[int, ...]
    blocks: pr.BlockSums


def period_stratum_statistic(stratum: PeriodStratum, half: pr.Half, *, depth: int) -> float | None:
    """Return a stratum's carrying-half statistic, or ``None`` with fewer than two blocks."""
    n = len(stratum.positions)
    if n < 2:
        return None
    return float(resampled_half(stratum.blocks, half, np.ones((1, n)), depth=depth)[0])


def period_term_scale(blocks: pr.BlockSums, half: pr.Half) -> float:
    """Return a bound on the terms of one half's statistic: the larger arm's mean squared norm.

    The half's statistic (:func:`gcpsig.supervised.period_rule.group_statistics`) sums over the
    half's groups the squared norms of the event schedules' and the shadows' weighted means, their
    inner product, and the tiles' own squared norms, each tile of block b weighing
    w_b = n_b^(−½). By Cauchy–Schwarz each is at most its arm's tile-weighted mean squared norm on
    the half's groups, Σ_b w_b Q_b / Σ_b w_b n_b over the event schedules and the same over the
    shadows with k times the weight (Q_b the block's squared norms summed over its tiles), and the
    unbiased correction 1/(1 − own) is at most 2 with two blocks or more. The statistic is their
    difference, and its rounding error scales with them, not with it: the unit a tie between two
    computations of one half's statistic is read in
    (:func:`gcpsig.alternatives.battery_run.period_network_tie_failure`), as
    :func:`gcpsig.alternatives.stratified.stratum_term_scale` is the central statistic's.

    Raises
    ------
    ValueError
        If ``half`` is neither ``"keep"`` nor ``"flip"``, or no block holds a tile.

    References
    ----------
    - ``docs/alternatives_diagnostics.md`` 2026-12-09, second entry: Phase 3's and the battery's
      computations of one half's statistic, in this unit, at the main set's size.
    """
    if half not in ("keep", "flip"):
        raise ValueError(f"a half is 'keep' or 'flip'; got {half!r}")
    tiles = blocks.n_tiles.astype(np.float64)
    weights = tiles**pr.TILE_WEIGHT_POWER
    total = float(weights @ tiles)
    if not total > 0.0:
        raise ValueError("no block holds a tile")
    groups = slice(0, None, 2) if half == "keep" else slice(1, None, 2)
    squares = blocks.squares[:, :, groups].sum(axis=2)
    shadows = int(blocks.sums.shape[1]) - 1
    event = float(weights @ squares[:, 0]) / total
    shadow = float(weights @ squares[:, 1:].sum(axis=1)) / (shadows * total)
    return max(event, shadow)


def run_period_stratified_test(
    strata: Sequence[PeriodStratum],
    n_blocks: int,
    *,
    control_id: str,
    half: pr.Half,
    c_phi: float,
    seed: int,
    depth: int = PERIOD_DEPTH,
    n_boot: int = N_BOOT,
    min_events: int = MIN_EVENTS,
    alpha: float = STRATIFIED_ALPHA,
) -> StratifiedResult:
    """Run §6.9.1's or §6.9.3's statistic on the period reading (amendment 2026-11-26, second entry).

    ``n_blocks`` is the set's blocks, the event set the bootstrap resamples; a stratum's
    ``positions`` are among them, and a block a stratum lacks contributes nothing to it when
    drawn. ``half`` is the carrying half. A stratum at the minimum that some resample draws in
    fewer than two blocks (:func:`short_block_resamples`) is read as one under the minimum
    (amendment 2026-12-08, twenty-third entry).

    Raises
    ------
    ValueError
        If two strata share a name, a stratum's positions repeat or fall outside the set, its
        sums do not hold one row a position, or ``n_boot`` is not positive; or as
        :func:`gcpsig.alternatives.stratified.compose_stratified`.
    """
    if n_boot < 1:
        raise ValueError(f"n_boot must be positive; got {n_boot}")
    if len({s.name for s in strata}) != len(strata):
        raise ValueError("two strata share a name")
    for s in strata:
        p = s.positions
        if len(set(p)) != len(p) or any(not 0 <= i < n_blocks for i in p):
            raise ValueError(f"stratum {s.name}'s positions repeat or leave the set")
        if s.blocks.sums.shape[0] != len(p):
            raise ValueError(
                f"stratum {s.name} holds {s.blocks.sums.shape[0]} blocks, not {len(p)}"
            )
    counts = bootstrap_counts(n_blocks, n_boot, seed)
    replicates = {
        s.name: resampled_half(s.blocks, half, counts[:, list(s.positions)], depth=depth)
        if s.positions
        else np.full(n_boot, np.nan)
        for s in strata
    }
    return compose_stratified(
        [s.name for s in strata],
        {s.name: len(s.positions) for s in strata},
        {s.name: period_stratum_statistic(s, half, depth=depth) for s in strata},
        replicates,
        short_resamples={
            s.name: short_block_resamples(counts[:, list(s.positions)]) for s in strata
        },
        control_id=control_id,
        min_events=min_events,
        n_boot=n_boot,
        depth=depth,
        c_phi=c_phi,
        baselines=SHADOW_BASELINES,
        tie_corrected=False,
        resampled=RESAMPLED,
        alpha=alpha,
    )


def category_period_strata(
    event_ids: Sequence[int],
    blocks: pr.BlockSums,
    coding: Mapping[int, str],
    categories: Sequence[str],
) -> list[PeriodStratum]:
    """Return each category's stratum: the set's blocks whose event the coding puts in it (§6.9.3).

    ``blocks`` are the set's φ-weighted sums, one row an event of ``event_ids``. An event the
    coding leaves out is in no stratum.

    Raises
    ------
    ValueError
        If the blocks do not hold one row an event.
    """
    if blocks.sums.shape[0] != len(event_ids):
        raise ValueError(f"{blocks.sums.shape[0]} blocks for {len(event_ids)} events")
    out = []
    for category in categories:
        positions = tuple(i for i, e in enumerate(event_ids) if coding.get(e) == category)
        idx = np.asarray(positions, dtype=np.int64)
        out.append(
            PeriodStratum(
                name=category,
                positions=positions,
                blocks=pr.BlockSums(
                    sums=blocks.sums[idx], squares=blocks.squares[idx], n_tiles=blocks.n_tiles[idx]
                ),
            )
        )
    return out


# --- the tiles, from the archive ----------------------------------------------------------------


def kept_tiles(
    blocks: PeriodBlocks,
    processed_dir: Path | str,
    *,
    excluded_eggs: frozenset[int] = UNSYNCHRONISED_EGGS,
) -> Iterator[tuple[int, list[Window]]]:
    """Yield each kept position's six tiles, the event's first, with its block's place in the set.

    One position at a time, built from the archive as the rule built its blocks
    (:func:`gcpsig.supervised.phase3.period.prepare_period_blocks`), so memory holds six windows.
    """
    directory = Path(processed_dir)
    for b, (starts, weeks, keep) in enumerate(
        zip(blocks.tile_starts, blocks.weeks, blocks.kept, strict=True)
    ):
        schedules = [starts, *(pr.moved(starts, k) for k in weeks)]
        for i, kept in enumerate(keep):
            if kept:
                yield (
                    b,
                    [
                        build_window(directory, s[i], pr.TILE_SECONDS, excluded_eggs=excluded_eggs)
                        for s in schedules
                    ],
                )


@dataclass(frozen=True)
class PeriodFamilyExclusions:
    """What left one family's period stratum, and why."""

    #: Positions where some schedule's tile has fewer than the minimum of the family's eggs.
    positions_under_minimum: int
    #: Positions where some schedule's tile has the family's eggs but no complete sub-path.
    positions_without_subpath: int
    #: Blocks with no position left, by their event.
    events_left: tuple[int, ...]


@dataclass(frozen=True, eq=False)
class TileReading:
    """What the battery reads from one tile of one schedule.

    ``network`` is the tile's raw §5.1 feature on every egg, ``None`` where it has no complete
    sub-path; ``network_read`` is ``False`` where it was not read. ``family`` holds each family's
    raw feature on its eggs, and ``failed`` each family that has none, ``"minimum"`` or
    ``"subpath"``. ``squares`` is §6.9.2's ⟨z²⟩ by egg and ``metrics`` §6.9.4's 3-vector, ``None``
    where not read; ``out_of_bound`` is the tile's out-of-bound count and its non-null trials,
    which §6.9.4's rate ratio reads (:func:`gcpsig.alternatives.timing_archive.
    out_of_bound_counts`), and ``silent`` its roster eggs silent through it and its roster's size,
    which §6.9.4's silent share reads (:func:`gcpsig.alternatives.timing_archive.silent_eggs`;
    amendment 2026-12-09, tenth entry), each ``None`` where not read. ``eq=False`` because it
    carries arrays.
    """

    start: datetime
    network: F64 | None
    network_read: bool
    family: Mapping[str, F64]
    failed: Mapping[str, str]
    squares: Mapping[int, float]
    metrics: F64 | None
    out_of_bound: tuple[int, int] | None = None
    silent: tuple[int, int] | None = None


def read_tile(
    window: Window,
    family_of: FamilyOf,
    *,
    tau: int,
    depth: int = PERIOD_DEPTH,
    families: Sequence[str] = FAMILIES,
    min_eggs: int = MIN_FAMILY_EGGS,
    network: bool = True,
    battery: bool = True,
    feature_form: str = FEATURE_FORM_IISIGNATURE,
) -> TileReading:
    """Read one tile for the battery: what :class:`PeriodAccumulator` aggregates.

    Each family's eggs are those ``family_of`` puts in it at the tile's start
    (:func:`gcpsig.alternatives.device_family.restrict_to_family`). ``network`` reads the all-egg
    feature, which decides whether the position is kept; ``battery`` reads ⟨z²⟩ and the metrics.
    The features are computed in ``feature_form`` (amendment 2026-12-10, sixth entry), routed per
    caller: the archive's readings keep the default, iisignature, and §9.4's in-memory
    calibration passes the polynomial form.
    """
    net: F64 | None = None
    if network:
        try:
            net = window_feature_in(window, tau=tau, depth=depth, form=feature_form)
        except NoCompleteSubpathError:
            net = None
    features: dict[str, F64] = {}
    failed: dict[str, str] = {}
    for family in families:
        restricted = restrict_to_family(window, family, family_of, min_eggs=min_eggs)
        if restricted is None:
            failed[family] = "minimum"
            continue
        try:
            features[family] = window_feature_in(
                restricted, tau=tau, depth=depth, form=feature_form
            )
        except NoCompleteSubpathError:
            failed[family] = "subpath"
    # §6.9.2's squares at the tile's own start, by the builder the central route shares.
    start, squares = window_squares(window) if battery else (window.t_start, {})
    artefact = from_window(window) if battery else None
    return TileReading(
        start=start,
        network=net,
        network_read=network,
        family=features,
        failed=failed,
        squares=squares,
        metrics=None if artefact is None else data_handling_feature(artefact),
        out_of_bound=None if artefact is None else out_of_bound_counts(artefact),
        silent=None if artefact is None else silent_eggs(artefact),
    )


class PeriodAccumulator:
    """Aggregate the battery's tile readings one block at a time: the period readings' inputs.

    :meth:`add_block` takes one event's positions, each its six schedules' readings, the event's
    first. A position is kept where every reading that read the network feature has one: a tile
    with no complete sub-path takes its position out of the block, as §5.3's rule does, and a
    block with no position left leaves the set. Within a kept position, a family whose eggs fail
    in some schedule takes that position out of the family's block, the first failing schedule's
    reason counted (§6.9.1 on the period rule's windows). Memory holds a block's sums, not its
    tiles.
    """

    def __init__(
        self,
        *,
        depth: int = PERIOD_DEPTH,
        families: Sequence[str] = FAMILIES,
        site_of: SiteOf | None = None,
    ) -> None:
        """Start an empty set."""
        self.depth = depth
        self.families = tuple(families)
        self.site_of = site_of
        self.groups = pr.feature_groups(depth)
        self.width = truncated_signature_dim(N_CHANNELS, depth)
        self.event_ids: list[int] = []
        self.left: list[int] = []
        self._n_tiles: list[int] = []
        self._network: list[tuple[F64, F64]] = []
        self._family: dict[str, list[tuple[int, F64, F64, int]]] = {f: [] for f in self.families}
        self._under = dict.fromkeys(self.families, 0)
        self._no_subpath = dict.fromkeys(self.families, 0)
        self._site: dict[str, dict[EggSite, list[float]]] = {"event": {}, "shadow": {}}
        self._site_events: dict[str, dict[EggSite, set[int]]] = {"event": {}, "shadow": {}}
        self._unsited: dict[int, int] = {}
        self._vectors: list[F64] = []
        self._out_of_bound: list[npt.NDArray[np.int64]] = []
        self._silent: list[npt.NDArray[np.int64]] = []

    def _sums(self, rows: Sequence[F64]) -> tuple[F64, F64]:
        f = np.stack(rows, axis=1)
        squares = np.stack(
            [np.einsum("jtd,jtd->j", f[:, :, g], f[:, :, g]) for g in self.groups], axis=1
        )
        return f.sum(axis=1), squares

    def add_block(self, event_id: int, positions: Sequence[Sequence[TileReading]]) -> None:
        """Add one event's positions, each its six schedules' readings, the event's first.

        Raises
        ------
        ValueError
            If a position does not hold six readings.
        """
        if any(len(p) != pr.SCHEDULES_PER_BLOCK for p in positions):
            raise ValueError("a position holds its six schedules' readings")
        kept = [p for p in positions if all(not r.network_read or r.network is not None for r in p)]
        if not kept:
            self.left.append(event_id)
            return
        b = len(self.event_ids)
        self.event_ids.append(event_id)
        self._n_tiles.append(len(kept))
        if all(r.network is not None for p in kept for r in p):
            self._network.append(
                self._sums([np.stack([r.network for r in p]) for p in kept])  # type: ignore[misc]
            )
        for family in self.families:
            rows = []
            for p in kept:
                reason = next((r.failed[family] for r in p if family in r.failed), None)
                if reason is not None:
                    if reason == "minimum":
                        self._under[family] += 1
                    else:
                        self._no_subpath[family] += 1
                    continue
                rows.append(np.stack([r.family[family] for r in p]))
            if rows:
                sums, squares = self._sums(rows)
                self._family[family].append((b, sums, squares, len(rows)))
        weight = len(kept) ** pr.TILE_WEIGHT_POWER
        if self.site_of is not None:
            for p in kept:
                for j, reading in enumerate(p):
                    arm = "event" if j == 0 else "shadow"
                    # Each tile's eggs at the tile's own start, as the central route sites a
                    # window's (gcpsig.alternatives.population_density.sited).
                    units, lost = sited(reading.start, reading.squares, self.site_of)
                    for egg in lost:
                        self._unsited[egg] = self._unsited.get(egg, 0) + 1
                    for unit, value in units:
                        held = self._site[arm].setdefault(unit, [0.0, 0.0])
                        held[0] += weight * value
                        held[1] += weight
                        self._site_events[arm].setdefault(unit, set()).add(b)
        if all(r.metrics is not None for p in kept for r in p):
            self._vectors.append(
                np.stack([np.stack([r.metrics for r in p]) for p in kept], axis=1)  # type: ignore[misc]
            )
        if all(r.out_of_bound is not None for p in kept for r in p):
            # Each schedule's out-of-bound count and non-null trials over the kept positions.
            self._out_of_bound.append(
                np.asarray([[r.out_of_bound for r in p] for p in kept], dtype=np.int64).sum(axis=0)
            )
        if all(r.silent is not None for p in kept for r in p):
            # Each schedule's silent roster eggs and roster eggs over the kept positions, every
            # tile a window counted once (§6.9.4's silent share, amendment 2026-12-09, tenth entry).
            self._silent.append(
                np.asarray([[r.silent for r in p] for p in kept], dtype=np.int64).sum(axis=0)
            )

    def network(self, c_phi: float) -> pr.BlockSums:
        """Return the set's all-egg block sums, φ-weighted at ``c_phi``.

        Raises
        ------
        ValueError
            If a kept block's network feature was not read.
        """
        if len(self._network) != len(self.event_ids):
            raise ValueError("the network feature was not read for every kept block")
        raw = pr.BlockSums(
            sums=np.asarray([s for s, _ in self._network]).reshape(-1, 6, self.width),
            squares=np.asarray([q for _, q in self._network]).reshape(-1, 6, len(self.groups)),
            n_tiles=np.asarray(self._n_tiles, dtype=np.int64),
        )
        return raw.at_c(c_phi, depth=self.depth)

    def family_strata(
        self, c_phi: float
    ) -> tuple[list[PeriodStratum], dict[str, PeriodFamilyExclusions]]:
        """Return each family's stratum, φ-weighted at ``c_phi``, and what left it."""
        strata = []
        exclusions = {}
        for family in self.families:
            held = self._family[family]
            positions = tuple(b for b, _, _, _ in held)
            raw = pr.BlockSums(
                sums=np.asarray([s for _, s, _, _ in held]).reshape(-1, 6, self.width),
                squares=np.asarray([q for _, _, q, _ in held]).reshape(-1, 6, len(self.groups)),
                n_tiles=np.asarray([n for _, _, _, n in held], dtype=np.int64),
            )
            strata.append(PeriodStratum(family, positions, raw.at_c(c_phi, depth=self.depth)))
            exclusions[family] = PeriodFamilyExclusions(
                positions_under_minimum=self._under[family],
                positions_without_subpath=self._no_subpath[family],
                events_left=tuple(
                    e for b, e in enumerate(self.event_ids) if b not in set(positions)
                ),
            )
        return strata, exclusions

    def site_effects(self) -> tuple[dict[EggSite, EggEffect], dict[int, int]]:
        """Return each egg-at-a-site's Δ and, per egg, the tiles unsited (§6.9.2's inputs)."""
        event, shadow = self._site["event"], self._site["shadow"]
        effects = {
            unit: EggEffect(
                egg_id=unit[0],
                delta=event[unit][0] / event[unit][1] - shadow[unit][0] / shadow[unit][1],
                event_windows=len(self._site_events["event"][unit]),
                baseline_windows=len(self._site_events["shadow"][unit]),
                site=unit,
            )
            for unit in sorted(set(event) & set(shadow))
        }
        return effects, dict(sorted(self._unsited.items()))

    def timing_vectors(self) -> list[F64]:
        """Return each kept block's ``(6, kept positions, 3)`` data-handling 3-vectors.

        Raises
        ------
        ValueError
            If a kept block's metrics were not read.
        """
        if len(self._vectors) != len(self.event_ids):
            raise ValueError("the metrics were not read for every kept block")
        return list(self._vectors)

    def silent_counts(self) -> SilentCounts | None:
        """Return §6.9.4's silent-egg counts on the kept tiles, event schedules against shadows.

        §6.9.4, Reporting (amendment 2026-12-09, tenth entry): "Where the period rule carries they
        are the shadow schedules' kept tiles and the event schedules' kept tiles, each tile a window
        with its own roster and every tile counted once, unweighted." ``None`` where a kept
        block's tiles carry no counts: read without the battery, or built by hand without them.
        """
        if not self.event_ids or len(self._silent) != len(self.event_ids):
            return None
        held = np.asarray(self._silent, dtype=np.int64)
        return SilentCounts(
            event_silent=int(held[:, 0, 0].sum()),
            event_roster=int(held[:, 0, 1].sum()),
            baseline_silent=int(held[:, 1:, 0].sum()),
            baseline_roster=int(held[:, 1:, 1].sum()),
        )

    def out_of_bound_diagnostic(self) -> dict[str, Any]:
        """Return §6.9.4's out-of-bound rate ratio on the kept tiles, events against shadows.

        The owner's decision of 2026-12-09, item 18 (a). The central route's ratio (:func:`gcpsig.alternatives.timing_archive.
        out_of_bound_rate_ratio`), each unit a block: its event schedule's kept tiles on the event
        arm and its five shadow schedules' kept tiles together on the shadow arm. The ratio and its
        Poisson interval read the arms' totals, every kept tile's count and non-null trials,
        unweighted, as the central route sums its windows'. The bootstrap resamples blocks, a
        block's six schedules together (``paired``): §6.9.4's Reporting, as amended 2026-12-09
        (third entry, decided as drafted), since a block is the period rule's exchangeable unit, the
        one its block null moves, and a fault persists across seconds, so across adjacent tiles; a
        tile alone would split it between replicates, the clustering the interval exists to carry
        (§6.9.4, Reporting, as amended 2026-09-07). Until 2026-12-10 each schedule was its own
        unit, the event's and each shadow's resampled apart (review round 9's fixer, found in its
        first phase). Descriptive: it decides nothing.

        Raises
        ------
        ValueError
            If a kept block's out-of-bound counts were not read.
        """
        if len(self._out_of_bound) != len(self.event_ids):
            raise ValueError("the out-of-bound counts were not read for every kept block")
        events = [(int(b[0, 0]), int(b[0, 1])) for b in self._out_of_bound]
        shadows = [(int(b[1:, 0].sum()), int(b[1:, 1].sum())) for b in self._out_of_bound]
        return out_of_bound_rate_ratio(events, shadows, paired=True)


def _blocks_read(
    blocks: PeriodBlocks,
    processed_dir: Path | str,
    read: Callable[[Window], TileReading],
    excluded_eggs: frozenset[int],
) -> Iterator[tuple[int, list[list[TileReading]]]]:
    """Yield each block's event and its kept positions' readings, from the archive."""
    for b, group in groupby(
        kept_tiles(blocks, processed_dir, excluded_eggs=excluded_eggs), key=lambda t: t[0]
    ):
        yield blocks.event_ids[b], [[read(w) for w in windows] for _, windows in group]


def family_period_strata(
    blocks: PeriodBlocks,
    processed_dir: Path | str,
    family_of: FamilyOf,
    *,
    c_phi: float,
    tau: int,
    depth: int = PERIOD_DEPTH,
    families: Sequence[str] = FAMILIES,
    min_eggs: int = MIN_FAMILY_EGGS,
    excluded_eggs: frozenset[int] = UNSYNCHRONISED_EGGS,
) -> tuple[list[PeriodStratum], dict[str, PeriodFamilyExclusions]]:
    """Return each hardware family's period stratum (§6.9.1 on the period rule's windows).

    Every kept tile of every schedule is read on the family's eggs alone
    (:func:`gcpsig.alternatives.device_family.restrict_to_family`, at the tile's start). A tile
    under the minimum of the family's eggs, or with no complete sub-path on them, takes its
    position out of the family's block, as a failing tile does (§5.3); a block with no position
    left leaves the family's stratum. The sums are φ-weighted at ``c_phi``.
    """
    acc = PeriodAccumulator(depth=depth, families=families)

    def read(w: Window) -> TileReading:
        return read_tile(
            w,
            family_of,
            tau=tau,
            depth=depth,
            families=families,
            min_eggs=min_eggs,
            network=False,
            battery=False,
        )

    for event_id, positions in _blocks_read(blocks, processed_dir, read, excluded_eggs):
        acc.add_block(event_id, positions)
    return acc.family_strata(c_phi)


def period_site_effects(
    blocks: PeriodBlocks,
    processed_dir: Path | str,
    site_of: SiteOf,
    *,
    excluded_eggs: frozenset[int] = UNSYNCHRONISED_EGGS,
) -> tuple[dict[EggSite, EggEffect], dict[int, int]]:
    """Return each egg-at-a-site's Δ on the period rule's tiles, and per egg the tiles unsited.

    An egg's event mean is the tile-weighted mean of its ⟨z²⟩ over the event tiles it reported
    in, each tile weighing 1/√(its event's kept positions), and its baseline mean the same over
    the shadow tiles; Δ is their difference (§6.9.2). ``event_windows`` counts the events whose
    event tiles the unit reported in, the contributing events §6.9.2's minimum reads, and
    ``baseline_windows`` the events whose shadows it reported in. A unit with no event or no
    shadow tile has no Δ.
    """
    acc = PeriodAccumulator(families=(), site_of=site_of)

    def read(w: Window) -> TileReading:
        return read_tile(w, _no_family, tau=1, families=(), network=False)

    for event_id, positions in _blocks_read(blocks, processed_dir, read, excluded_eggs):
        acc.add_block(event_id, positions)
    return acc.site_effects()


def period_timing_vectors(
    blocks: PeriodBlocks,
    processed_dir: Path | str,
    *,
    excluded_eggs: frozenset[int] = UNSYNCHRONISED_EGGS,
) -> list[F64]:
    """Return each block's ``(6, kept positions, 3)`` data-handling 3-vectors (§6.9.4's metrics)."""
    acc = PeriodAccumulator(families=())

    def read(w: Window) -> TileReading:
        return read_tile(w, _no_family, tau=1, families=(), network=False)

    for event_id, positions in _blocks_read(blocks, processed_dir, read, excluded_eggs):
        acc.add_block(event_id, positions)
    return acc.timing_vectors()


def _no_family(egg: int, when: datetime) -> str:
    return OTHER


@dataclass(frozen=True)
class PeriodTimingResult:
    """§6.9.4 on the period reading: the joint block statistic, one a metric, and the verdict.

    ``rejected`` is ``True`` iff the joint p is below :data:`TIMING_ALPHA`: consistent with a
    data-handling artefact, as the central reading reads its own.
    """

    control_id: str
    rejected: bool
    verdict: str
    joint_statistic: float
    joint_p: float
    per_metric_statistic: tuple[float, float, float]
    per_metric_p: tuple[float, float, float]
    #: The event schedules' and the shadows' tile-weighted metric means, unstandardised.
    event_metric_means: tuple[float, float, float]
    shadow_metric_means: tuple[float, float, float]
    n_blocks: int
    n_permutations: int
    #: The level the joint p was read at (§7.7's fallback reads α/4).
    alpha: float = TIMING_ALPHA
    #: The share of eggs silent through a window on the event and shadow schedules' kept tiles,
    #: unweighted (:meth:`PeriodAccumulator.silent_counts`; amendment 2026-12-09, tenth entry), as
    #: the caller read them; ``None`` where it read none. Reported; it decides nothing.
    silent_counts: SilentCounts | None = None


def _weighted_means(vectors: Sequence[F64]) -> tuple[F64, F64]:
    w = np.asarray([v.shape[1] ** pr.TILE_WEIGHT_POWER for v in vectors])
    event = sum(wi * v[0].sum(axis=0) for wi, v in zip(w, vectors, strict=True))
    shadow = sum(wi * v[1:].sum(axis=(0, 1)) for wi, v in zip(w, vectors, strict=True))
    tiles = np.asarray([v.shape[1] for v in vectors], dtype=np.float64)
    weight = float(w @ tiles)
    return (
        np.asarray(event, dtype=np.float64) / weight,
        np.asarray(shadow, dtype=np.float64) / (weight * pr.N_SHADOWS),
    )


def run_period_timing_test(
    vectors: Sequence[F64],
    *,
    n_permutations: int,
    seed: int | None = None,
    exploratory_reason: str | None = None,
    alpha: float = TIMING_ALPHA,
    silent_counts: SilentCounts | None = None,
) -> PeriodTimingResult:
    """Run §6.9.4 on each block's ``(6, tiles, 3)`` data-handling 3-vectors under the block null.

    Each metric is standardised over every tile of the set (:func:`gcpsig.network.period.
    standardised_blocks`); the joint statistic is the event-weighted unbiased linear MMD² of the
    3-vectors and each metric's the same on its coordinate alone, all on one set of draws of which
    schedule of each block is the event; each p counted as §6.1 counts. Without a ``seed`` the
    draws are keyed on :data:`gcpsig.config.RNG_SEED`, the block count and
    :data:`TIMING_STREAM`. ``silent_counts`` are the same tiles' silent-egg counts
    (:meth:`PeriodAccumulator.silent_counts`), which the 3-vectors do not carry; the result holds
    them for §6.9.4's Reporting, and no statistic reads them.

    Raises
    ------
    ValueError
        If fewer than two blocks are given, a block is not ``(6, n ≥ 1, 3)``, or a statistic is
        not finite.
    ProtocolViolationError
        If ``n_permutations`` is below the pre-registered B without a reason.
    """
    require_prereg_permutations(
        n_permutations, context="§6.9.4 period reading", exploratory_reason=exploratory_reason
    )
    if len(vectors) < 2:
        raise ValueError(f"the period reading needs at least two blocks; got {len(vectors)}")
    raw = [np.asarray(v, dtype=np.float64) for v in vectors]
    standard = standardised_blocks(raw)
    groups = [np.arange(3, dtype=np.intp), *(np.asarray([i], dtype=np.intp) for i in range(3))]
    block = pr.block_sums(standard, groups)
    n = block.sums.shape[0]
    rng = np.random.default_rng(
        np.random.SeedSequence(entropy=[RNG_SEED, n, pr.SCHEDULES_PER_BLOCK, TIMING_STREAM])
        if seed is None
        else seed
    )
    observed = pr.group_statistics(block, groups, np.zeros((1, n), dtype=np.int64))[0]
    permuted = pr.group_statistics(block, groups, pr.draw_choices(n, n_permutations, rng))
    if not (np.isfinite(observed).all() and np.isfinite(permuted).all()):
        raise ValueError("non-finite §6.9.4 period statistic: check the tiles' metrics")
    p = (1 + (permuted >= observed[None, :]).sum(axis=0)) / (n_permutations + 1)
    event_means, shadow_means = _weighted_means(raw)
    if not 0.0 < alpha < 1.0:
        raise ValueError(f"alpha must lie in (0, 1); got {alpha}")
    rejected = bool(p[0] < alpha)
    return PeriodTimingResult(
        control_id="§6.9.4",
        rejected=rejected,
        verdict=(
            "consistent with data-handling artefact (joint MMD rejects)"
            if rejected
            else "not supported (joint MMD null)"
        ),
        joint_statistic=float(observed[0]),
        joint_p=float(p[0]),
        per_metric_statistic=(float(observed[1]), float(observed[2]), float(observed[3])),
        per_metric_p=(float(p[1]), float(p[2]), float(p[3])),
        event_metric_means=(float(event_means[0]), float(event_means[1]), float(event_means[2])),
        shadow_metric_means=(
            float(shadow_means[0]),
            float(shadow_means[1]),
            float(shadow_means[2]),
        ),
        n_blocks=n,
        n_permutations=n_permutations,
        alpha=float(alpha),
        silent_counts=silent_counts,
    )
