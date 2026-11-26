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

**Not built here, stated:** §6.9.4's RBF companion on the block null; the out-of-bound rate ratio
diagnostic on tiles; and §9.4's calibration of each reading, owed before a main-set file is read.

References
----------
- ``docs/pre_registration.md`` §5.3, §6.9 (which reading the battery stratifies), §6.9.1–§6.9.4.
- ``docs/amendments.md`` 2026-11-26, second entry.
- Efron & Tibshirani (1993), *An Introduction to the Bootstrap*: the percentile interval.
- Gretton, Borgwardt, Rasch, Schölkopf & Smola (2012), *A kernel two-sample test*, JMLR 13: the
  unbiased MMD² estimator.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt

from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS
from gcpsig.alternatives.device_family import (
    FAMILIES,
    MIN_FAMILY_EGGS,
    FamilyOf,
    restrict_to_family,
)
from gcpsig.alternatives.egghosts import EggSite
from gcpsig.alternatives.population_density import EggEffect, SiteOf, window_mean_squares
from gcpsig.alternatives.stratified import (
    MIN_EVENTS,
    N_BOOT,
    StratifiedResult,
    bootstrap_counts,
    compose_stratified,
)
from gcpsig.alternatives.timing_archive import data_handling_feature, from_window
from gcpsig.config import RNG_SEED
from gcpsig.mmd.permutation import require_prereg_permutations
from gcpsig.network.period import standardised_blocks
from gcpsig.paths.features import NoCompleteSubpathError, window_feature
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
#: The data-handling metrics, in §6.9.4's order.
TIMING_METRICS: Final[tuple[str, ...]] = ("missing_trial_rate", "out_of_bound_rate", "churn")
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
) -> StratifiedResult:
    """Run §6.9.1's or §6.9.3's statistic on the period reading (amendment 2026-11-26, second entry).

    ``n_blocks`` is the set's blocks, the event set the bootstrap resamples; a stratum's
    ``positions`` are among them, and a block a stratum lacks contributes nothing to it when
    drawn. ``half`` is the carrying half.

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
        control_id=control_id,
        min_events=min_events,
        n_boot=n_boot,
        depth=depth,
        c_phi=c_phi,
        baselines=SHADOW_BASELINES,
        tie_corrected=False,
        resampled=RESAMPLED,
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
    groups = pr.feature_groups(depth)
    sums: dict[str, dict[int, npt.NDArray[np.float64]]] = {f: {} for f in families}
    squares: dict[str, dict[int, npt.NDArray[np.float64]]] = {f: {} for f in families}
    tiles: dict[str, dict[int, int]] = {f: {} for f in families}
    under = dict.fromkeys(families, 0)
    no_subpath = dict.fromkeys(families, 0)
    for b, windows in kept_tiles(blocks, processed_dir, excluded_eggs=excluded_eggs):
        for family in families:
            features = []
            for window in windows:
                restricted = restrict_to_family(window, family, family_of, min_eggs=min_eggs)
                if restricted is None:
                    under[family] += 1
                    break
                try:
                    features.append(window_feature(restricted, tau=tau, depth=depth))
                except NoCompleteSubpathError:
                    no_subpath[family] += 1
                    break
            if len(features) != pr.SCHEDULES_PER_BLOCK:
                continue
            f = np.stack(features)
            sq = np.asarray([[float(row[g] @ row[g]) for g in groups] for row in f])
            sums[family][b] = sums[family].get(b, 0.0) + f
            squares[family][b] = squares[family].get(b, 0.0) + sq
            tiles[family][b] = tiles[family].get(b, 0) + 1
    strata = []
    exclusions = {}
    for family in families:
        positions = tuple(sorted(tiles[family]))
        width = blocks.sums.sums.shape[2]
        raw = pr.BlockSums(
            sums=np.asarray([sums[family][b] for b in positions]).reshape(-1, 6, width),
            squares=np.asarray([squares[family][b] for b in positions]).reshape(-1, 6, len(groups)),
            n_tiles=np.asarray([tiles[family][b] for b in positions], dtype=np.int64),
        )
        strata.append(PeriodStratum(family, positions, raw.at_c(c_phi, depth=depth)))
        exclusions[family] = PeriodFamilyExclusions(
            positions_under_minimum=under[family],
            positions_without_subpath=no_subpath[family],
            events_left=tuple(e for b, e in enumerate(blocks.event_ids) if b not in tiles[family]),
        )
    return strata, exclusions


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
    weights = blocks.sums.n_tiles.astype(np.float64) ** pr.TILE_WEIGHT_POWER
    total: dict[str, dict[EggSite, float]] = {"event": {}, "shadow": {}}
    weight: dict[str, dict[EggSite, float]] = {"event": {}, "shadow": {}}
    events: dict[str, dict[EggSite, set[int]]] = {"event": {}, "shadow": {}}
    unsited: dict[int, int] = {}
    for b, windows in kept_tiles(blocks, processed_dir, excluded_eggs=excluded_eggs):
        w = float(weights[b])
        for j, window in enumerate(windows):
            arm = "event" if j == 0 else "shadow"
            for egg, value in window_mean_squares(window).items():
                unit = site_of(egg, window.t_start)
                if unit is None:
                    unsited[egg] = unsited.get(egg, 0) + 1
                    continue
                total[arm][unit] = total[arm].get(unit, 0.0) + w * value
                weight[arm][unit] = weight[arm].get(unit, 0.0) + w
                events[arm].setdefault(unit, set()).add(b)
    effects = {
        unit: EggEffect(
            egg_id=unit[0],
            delta=total["event"][unit] / weight["event"][unit]
            - total["shadow"][unit] / weight["shadow"][unit],
            event_windows=len(events["event"][unit]),
            baseline_windows=len(events["shadow"][unit]),
            site=unit,
        )
        for unit in sorted(set(weight["event"]) & set(weight["shadow"]))
    }
    return effects, dict(sorted(unsited.items()))


def period_timing_vectors(
    blocks: PeriodBlocks,
    processed_dir: Path | str,
    *,
    excluded_eggs: frozenset[int] = UNSYNCHRONISED_EGGS,
) -> list[F64]:
    """Return each block's ``(6, kept positions, 3)`` data-handling 3-vectors (§6.9.4's metrics)."""
    rows: dict[int, list[F64]] = {}
    for b, windows in kept_tiles(blocks, processed_dir, excluded_eggs=excluded_eggs):
        rows.setdefault(b, []).append(
            np.stack([data_handling_feature(from_window(w)) for w in windows])
        )
    return [np.stack(rows[b], axis=1) for b in range(len(blocks.event_ids))]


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
) -> PeriodTimingResult:
    """Run §6.9.4 on each block's ``(6, tiles, 3)`` data-handling 3-vectors under the block null.

    Each metric is standardised over every tile of the set (:func:`gcpsig.network.period.
    standardised_blocks`); the joint statistic is the event-weighted unbiased linear MMD² of the
    3-vectors and each metric's the same on its coordinate alone, all on one set of draws of which
    schedule of each block is the event; each p counted as §6.1 counts. Without a ``seed`` the
    draws are keyed on :data:`gcpsig.config.RNG_SEED`, the block count and
    :data:`TIMING_STREAM`.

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
    rejected = bool(p[0] < TIMING_ALPHA)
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
    )
