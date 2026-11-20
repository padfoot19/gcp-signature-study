r"""Stage 2 of the registered-period rule: the confirmatory tree with Test A read by two rules.

**Why.** Stage 1 (``docs/phase3_diagnostics.md`` 2026-11-20) measured the rule that reads Test A on
every 900-s tile of the registered periods beside §5.3's central window, decided with it by
p = min(1, 2·min(p_central, p_period)). The owner adopted it on 2026-11-21 (five near shadows, the
event weighting) and asked for stage 2 before any amendment: the tree around the rule, with
Test D, the genuineness gate, Phase 5 and Test C read for a rejection it carries.

**The owner's readings, 2026-11-21, fixed here before any replicate.**

- *Test D.* Under each of §6.4's four smallest perturbations (start ±60 s; duration ×0.75 and
  ×1.25 about the centre, by production's ``test_d._perturbed_span``) the central window moves as
  §6.4 says, against fresh baselines of its own duration, and every event tile and shadow tile
  moves the same way. The combination is robust iff its p stays under 0.05 under all four.
- *The gate and §7.6's locus* read the rule that carried the rejection, the one with the smaller
  p: its effect size, its floor, and its Test B readout. The gate's subsets are §6.8.6's (each egg,
  each calendar year, the leverage decile, the count and integrity tertiles, the sliver). For the
  period rule a subset is a set of events, its share their share of the events (the event
  weighting weighs each event equally); an egg leaves every event tile and the shadows are kept
  (29 null eggs have the law of 30, the tree measurement's choice); the locus reads one row a
  schedule, each schedule's mean tile feature.
- *Phase 5* gets a period reading: its joint test on the pooled-standardised M_b triples of every
  tile against its shadows' tiles, with the period Test A's weighted linear MMD and block null
  ("exactly as Test A's"; an RBF over a set's ~140,000 tiles has no block-sum form, so the period
  joint is linear where the central joint is RBF). Combined with the central reading by min-p × 2.
- *Test C* gets a period reading on one row a schedule (each event's mean tile feature against
  each shadow's), its folds grouped by event so no event is split, combined by min-p × 2. Its p is
  read against the null cell's AUCs, as the tree measurement reads Test C's.
- *Floors.* Each period reading gets its own, by §9.2's rule: the median of its statistic at the
  period Test A's own 80%-power point on spread effects. Stage 2a measures them on
  :data:`FLOOR_REPLICATES` sets at :data:`FLOOR_MULTIPLE` times the claimed total (stage 1's
  crossing of the period rule's power, 0.825, interpolated between its 0.75 and 1 cells); stage 2b
  reads its zones on them. The central floors are the tree measurement's.
- *§7.2's zones.* Test A's zone is the combined p with the carrying rule's statistic against its
  floor; Test B's is the carrying rule's family-wise p with the same effect conjunct (as the tree
  measurement reads Test B against Test A's MMD²); Test C's and Phase 5's are their combined p with
  the smaller-p reading's statistic against that reading's floor.

**Two readings on every set.** Each set is classified twice: by the central rule alone, as §5.3
registers it now, and by the combined rule. The comparison is paired, on the same draws.

**Cells** (stage 2b). Every set draws one set of null baselines and shadows, which its cells share
(the central rule's ten baselines an event, fresh ones of each perturbed duration, five near
shadows an event at every tiling). Sets 0-399 hold all five cells; sets 400-1,999 the null only.

- ``null``, 2,000 sets; ``spread_1`` and ``spread_2``, that multiple of the claimed per-event total
  spread evenly over the event's registered seconds; ``window_1``, ρ_w in §5.3's 900 s and nowhere
  else; ``hour_1``, the claimed total in the hour about §5.3's centre; 400 sets each, all at stage
  1's definitions (``study1_period_rule.rho_block``), on the main set's 465-event calendar, 30 eggs.

**Lines, fixed here.** A positive verdict is §7.2's strong rejection or suggestive confirmation.

1. *Level.* The combined rule's positive-verdict rate on ``null`` passes an exact binomial
   upper-tail test at 0.01 against 0.05.
2. *Spread.* The combined rule gives ``spread_1`` a positive verdict in at least 0.80 of sets.
3. *Window.* Of ``window_1``'s sets, those the central rule alone gives a positive verdict and the
   combined rule does not are at most 0.05.

Each cell's §7.4 outcomes are reported for both readings, with §6.6's enrichment present and absent
(no synthetic set has an archive to scan, amendment 2026-11-14, third entry).

**Model choices, stated.** The stage-1 world: 30 eggs, events Gaussian (generator (ii)) in an
effect cell and binomial in the null cell, baselines and shadows the binomial null; each block of
tiles is drawn with :data:`MARGIN` seconds either side for the perturbations, a spread effect
continuing into those that are registered; the integrity metrics are uniform draws; the count
tertiles split the events by number (every window has 30 eggs).

Seed 2026112101, spread by ``SeedSequence([SEED, stage, set, …])`` so a cell's draws do not depend
on the task holding it or on which other cells its set holds.

Usage::

    plan --calendar C --stage floors|tree [--floors F] [--pilot N] --out plan.json
    count --plan plan.json
    task --plan plan.json --index k --out records/
    compose --plan plan.json --records records/ --out result.json

References
----------
- ``docs/pre_registration.md`` §5.3, §6.1-§6.4, §6.7, §6.8.6, §7.1, §7.2, §7.4, §7.6, §9.2.
- ``scripts/study1_period_rule.py`` (stage 1: tiles, shadows, the block statistic) and
  ``scripts/study1_tree_power.py`` (the tree, its gate, its floors).
- ``docs/phase3_diagnostics.md`` 2026-11-20 (stage 1's record).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_period_rule as period
import study1_tree_power as tree

from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.genuineness import (
    N_INTEGRITY_METRICS,
    N_TERTILES,
    GenuinenessReport,
    SubsetFamily,
    SubsetResult,
    genuineness_gate,
    integrity_subsets,
    leverage_decile,
)
from gcpsig.controls.phase4_control_run import load_main_set_calendar
from gcpsig.controls.runners.event_set_calibration import (
    fast_linear_level_permutation_test,
    fast_rbf_permutation_test,
    scale_levels,
    wilson_ci,
)
from gcpsig.controls.runners.power_sweep import _windows_from_trial_sums
from gcpsig.network.phase5 import _child_seeds, _standardise_pooled
from gcpsig.paths.signature import _level_offsets
from gcpsig.supervised import test_d
from gcpsig.supervised.combination import combined_verdict, zone_of
from gcpsig.supervised.level_locus import LevelLocus, classify_level_locus
from gcpsig.supervised.outcome import (
    GenuinenessGate,
    OutcomeInputs,
    assemble_base_outcome,
    read_phase5,
)
from gcpsig.supervised.test_b import (
    level_permutation_p_values,
    run_test_b_on_features,
)
from gcpsig.supervised.test_c import run_test_c_on_features

F32 = npt.NDArray[np.float32]
F64 = npt.NDArray[np.float64]
I64 = npt.NDArray[np.int64]

SEED: Final[int] = 2026112101
ALPHA: Final[float] = 0.05
TILE: Final[int] = period.TILE
N_EGGS: Final[int] = 30
SHADOWS: Final[int] = period.NEAR
CENTRAL_BASELINES: Final[int] = period.CENTRAL_BASELINES
C_PHI: Final[float] = period.C_PHI
#: The event weighting's power: a tile weighs its event's tile count to it.
POWER: Final[float] = period.WEIGHTINGS["event"]
#: Seconds drawn either side of a block, for the perturbed tiles (they reach 113 s out).
MARGIN: Final[int] = 120
#: (cell, shape, multiple), in the order the seeds are spawned in.
CELLS: Final[tuple[tuple[str, str, float], ...]] = (
    ("null", "null", 0.0),
    ("spread_1", "spread", 1.0),
    ("spread_2", "spread", 2.0),
    ("window_1", "window", 1.0),
    ("hour_1", "hour", 1.0),
)
NULL_REPLICATES: Final[int] = 2_000
EFFECT_REPLICATES: Final[int] = 400
#: Stage 1's 80%-power crossing of the period rule (event weighting, five near shadows):
#: 0.75 + (0.80 − 0.730) / (0.962 − 0.730) · 0.25.
FLOOR_MULTIPLE: Final[float] = 0.825
FLOOR_CELL: Final[tuple[str, str, float]] = ("spread_floor", "spread", FLOOR_MULTIPLE)
FLOOR_REPLICATES: Final[int] = 200
#: The central readings' floors: the tree measurement's (§9.2's provisional values).
CENTRAL_FLOORS: Final[Mapping[str, float]] = {
    "test_a": tree.EFFECT_THRESHOLD,
    "test_c": tree.AUC_FLOOR,
    "phase5": tree.P5_FLOOR,
}
GEOMETRY_FIELDS: Final[tuple[str, ...]] = ("depth", "B", "tau", "chunk_size")
STAGES: Final[dict[str, int]] = {"floors": 1, "tree": 2}
POSITIVE: Final[frozenset[str]] = frozenset({"strong_rejection", "suggestive_confirmation"})


# ---------------------------------------------------------------------------
# The plan's geometry: schedules with each block's registered seconds, unclipped
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Plan:
    """What a run reads: the stage, the schedules, each block's registered extent, the sets."""

    stage: str
    schedules: tuple[period.Schedule, ...]
    #: For each schedule, each block's registered seconds as [first, end) in block seconds,
    #: unclipped: they may start before the block and end after it.
    extents: tuple[tuple[tuple[int, int], ...], ...]
    #: Set index → the cells it holds.
    sets: tuple[tuple[str, ...], ...]
    floors: Mapping[str, float]
    geometry: tree.Geometry


def extents(calendar: Sequence[Any]) -> tuple[tuple[tuple[int, int], ...], ...]:
    """Return each event's blocks' registered seconds unclipped, in ``period.schedules``' order.

    A window of L seconds holds n = max(1, ⌊L/900⌋) tiles starting ⌊L/2⌋ − ⌊900n/2⌋ after it, so in
    block seconds its registered seconds are [−lead, L − lead).
    """
    by_event: dict[int, list[Any]] = {}
    for window in calendar:
        by_event.setdefault(window.event_id, []).append(window)
    out = []
    for event_id in sorted(by_event):
        windows = sorted(by_event[event_id], key=lambda w: (w.start, w.end))
        spans = []
        for window in windows:
            length = round((window.end - window.start).total_seconds())
            tiles = max(1, length // TILE)
            lead = length // 2 - (TILE * tiles) // 2
            spans.append((-lead, length - lead))
        out.append(tuple(spans))
    return tuple(out)


def perturbations() -> dict[str, tuple[int, int]]:
    """Return §6.4's four smallest perturbations as (offset, duration) of a 900-s window.

    Read from production's ``test_d._perturbed_span``, so this script holds no copy of the rule.
    """
    blank = np.full((TILE, 1, 1), 100.0, dtype=np.float32)
    (window,) = _windows_from_trial_sums(blank)
    out = {}
    for label in test_d.ROBUSTNESS_LABELS:
        kind, magnitude = test_d._PERTURBATIONS[label]
        start, duration = test_d._perturbed_span(window, kind, magnitude)
        offset = round((start - window.t_start).total_seconds())
        if not -MARGIN <= offset <= MARGIN or offset + duration > TILE + MARGIN:
            raise ValueError(f"{label} reads outside the drawn margin")
        out[label] = (offset, int(duration))
    return out


def rho_extended(
    shape: str, multiple: float, schedule: period.Schedule, index: int, extent: tuple[int, int]
) -> F64:
    """Return the per-second correlation over one block and its margins.

    Inside the block it is stage 1's (``period.rho_block``). A spread effect continues into the
    margin seconds that are registered; the other shapes are stage 1's, inside the block alone.
    """
    block = schedule.blocks[index]
    inside = period.rho_block(shape, multiple, schedule, index, N_EGGS)
    rho = np.zeros(TILE * block.tiles + 2 * MARGIN, dtype=np.float64)
    rho[MARGIN : MARGIN + inside.size] = inside
    if shape == "spread":
        level = multiple * rho_window_equivalent(N_EGGS, float(schedule.registered_seconds))
        lo, hi = max(0, MARGIN + extent[0]), min(rho.size, MARGIN + extent[1])
        rho[lo:MARGIN] = level if lo < MARGIN else 0.0
        rho[MARGIN + inside.size : hi] = level if hi > MARGIN + inside.size else 0.0
    return rho


# ---------------------------------------------------------------------------
# Draws
# ---------------------------------------------------------------------------


def _seq(*parts: int) -> np.random.SeedSequence:
    return np.random.SeedSequence([SEED, *parts])


def _int_seed(*parts: int) -> int:
    return int(_seq(*parts).generate_state(1, dtype=np.uint32)[0])


def block_stream(
    plan: Plan, stage: int, s: int, kind: str, cell: int, e: int, k: int, j: int = 0
) -> F32:
    """Draw one block of one schedule with its margins: an event's in a cell, or a shadow's.

    ``kind`` is ``"event"`` or ``"shadow"``; a shadow (index ``j``) and a null-cell event are the
    binomial null, an effect-cell event generator (ii) at :func:`rho_extended`'s ρ. The same
    arguments always draw the same seconds, so a block can be drawn again rather than held.
    """
    schedule = plan.schedules[e]
    seconds = TILE * schedule.blocks[k].tiles + 2 * MARGIN
    _, shape, multiple = cell_spec(plan, cell)
    if kind == "shadow" or shape == "null":
        tag = 2 if kind == "shadow" else 1
        return period.null_seconds(seconds, N_EGGS, _seq(stage, s, tag, cell, e, k, j))
    rho = rho_extended(shape, multiple, schedule, k, plan.extents[e][k])
    return tree.event_span(rho, N_EGGS, _int_seed(stage, s, 1, cell, e, k, j))


def cell_spec(plan: Plan, cell: int) -> tuple[str, str, float]:
    """Return a cell's (name, shape, multiple) by its seed index."""
    return FLOOR_CELL if plan.stage == "floors" else CELLS[cell]


def tile_windows(stream: F32, tiles: int, offset: int = 0, duration: int = TILE) -> F32:
    """Return a block's tiles from its stream, each moved by ``offset`` and ``duration`` long."""
    starts = [MARGIN + TILE * t + offset for t in range(tiles)]
    return np.ascontiguousarray(np.stack([stream[a : a + duration] for a in starts]))


def central_window(
    stream: F32, schedule: period.Schedule, offset: int = 0, duration: int = TILE
) -> F32:
    """Return §5.3's window, moved by ``offset`` and ``duration`` long, from the central block."""
    first = MARGIN + schedule.central_first + offset
    return np.ascontiguousarray(stream[None, first : first + duration])


@dataclass
class ScheduleStats:
    """One tiling's sufficient sums for one sample of schedules (events, or shadow j)."""

    sums: F64
    squares: F64
    means: F64
    triples: list[F64]


def schedule_stats(
    plan: Plan,
    draw: Callable[[int, int], F32],
    *,
    offset: int = 0,
    duration: int = TILE,
    with_triples: bool = False,
    drop_egg: int | None = None,
) -> ScheduleStats:
    """Return, for every schedule, its tiles' feature sum, level squares and mean.

    ``draw(e, k)`` gives schedule e's block k with its margins. With ``drop_egg`` the egg's column
    leaves every tile.
    """
    offsets = _level_offsets(period.N_CHANNELS, plan.geometry.depth)
    dim = offsets[-1][1]
    n = len(plan.schedules)
    sums = np.zeros((n, dim))
    squares = np.zeros((n, len(offsets)))
    triples: list[F64] = []
    for e, schedule in enumerate(plan.schedules):
        rows = []
        tris = []
        for k, block in enumerate(schedule.blocks):
            windows = tile_windows(draw(e, k), block.tiles, offset, duration)
            if drop_egg is not None:
                windows = np.ascontiguousarray(np.delete(windows, drop_egg, axis=2))
            features, tri = tree.window_features(windows, plan.geometry, with_triples=with_triples)
            rows.append(features)
            if tri is not None:
                tris.append(tri)
        if tris:
            # One array an event, over all its blocks, as the sums are (found by the pilot
            # 1599670: an array a block gave Phase 5's period reading more rows than events).
            triples.append(np.concatenate(tris))
        stacked = np.concatenate(rows)
        sums[e] = stacked.sum(axis=0)
        squares[e] = period.level_squares(stacked, offsets)
    tiles = np.asarray([s.n_tiles for s in plan.schedules], dtype=np.float64)
    return ScheduleStats(sums, squares, sums / tiles[:, None], triples)


# ---------------------------------------------------------------------------
# The two rules' tests
# ---------------------------------------------------------------------------


def _tiles(plan: Plan) -> I64:
    return np.asarray([s.n_tiles for s in plan.schedules], dtype=np.int64)


def period_levels(
    events: ScheduleStats,
    shadows: Sequence[ScheduleStats],
    plan: Plan,
    *,
    seed: int,
    keep: npt.NDArray[np.bool_] | None = None,
    n_perm: int | None = None,
) -> tuple[F64, F64 | None]:
    """Return the period statistic's observed levels and, with ``n_perm``, its permuted levels."""
    offsets = _level_offsets(period.N_CHANNELS, plan.geometry.depth)
    stack = np.stack([events.sums, *(s.sums for s in shadows)], axis=1)
    stack_sq = np.stack([events.squares, *(s.squares for s in shadows)], axis=1)
    tiles = _tiles(plan)
    if keep is not None:
        stack, stack_sq, tiles = stack[keep], stack_sq[keep], tiles[keep]
    weights = np.asarray(tiles, dtype=np.float64) ** POWER
    observed = period.block_statistics(
        stack, stack_sq, tiles, weights, offsets, np.zeros((1, stack.shape[0]), dtype=np.int64)
    )[0]
    if n_perm is None:
        return observed, None
    choices = period.draw_choices(stack.shape[0], stack.shape[1], n_perm, seed)
    return observed, period.block_statistics(stack, stack_sq, tiles, weights, offsets, choices)


def _c_weights(depth: int) -> F64:
    return np.asarray([C_PHI ** (2 * n) for n in range(1, depth + 1)], dtype=np.float64)


def read_a_b(observed: F64, permuted: F64, depth: int) -> dict[str, Any]:
    """Return Test A's p and statistic at c, and Test B's family-wise p, from level statistics."""
    w = _c_weights(depth)
    stat = float(observed @ w)
    perm = permuted @ w
    _, adjusted = level_permutation_p_values(observed, permuted)
    return {
        "p": (1.0 + int(np.sum(perm >= stat))) / (perm.size + 1.0),
        "statistic": stat,
        "levels": [float(v) for v in observed * w],
        "test_b_p": float(min(adjusted.values())),
    }


def central_a_b(x: F64, y: F64, plan: Plan, seed: int) -> dict[str, Any]:
    """Return the central rule's Test A and B, by the engine's level permutation test."""
    offsets = _level_offsets(period.N_CHANNELS, plan.geometry.depth)
    lev = fast_linear_level_permutation_test(x, y, offsets=offsets, B=plan.geometry.B, seed=seed)
    out = read_a_b(lev.level_observed, lev.level_permuted, plan.geometry.depth)
    out["p"] = float(lev.p_value_at_c(C_PHI))
    out["statistic"] = float(lev.statistic_at_c(C_PHI))
    return out


def central_phase5(ev_triples: F64, bl_triples: F64, plan: Plan, seed: int) -> dict[str, float]:
    """Return the central Phase 5 joint test: the RBF MMD on pooled-standardised triples."""
    seeds = _child_seeds(seed, 5)
    ev_std, bl_std = _standardise_pooled(ev_triples, bl_triples)
    joint = fast_rbf_permutation_test(ev_std, bl_std, B=plan.geometry.B, seed=seeds[3])
    return {"p": float(joint.p_value), "statistic": float(joint.observed)}


def period_phase5(
    events: ScheduleStats, shadows: Sequence[ScheduleStats], plan: Plan, seed: int
) -> dict[str, float]:
    """Return the period Phase 5 joint test: the block statistic on pooled-standardised triples."""
    pooled = np.concatenate([*events.triples, *(t for s in shadows for t in s.triples)])
    mean = pooled.mean(axis=0)
    std = np.where(pooled.std(axis=0) > 0.0, pooled.std(axis=0), 1.0)
    one = [(0, 3)]

    def sums_of(stats: ScheduleStats) -> tuple[F64, F64]:
        z = [(t - mean) / std for t in stats.triples]
        return (
            np.asarray([t.sum(axis=0) for t in z]),
            np.asarray([[float(np.einsum("ij,ij->", t, t))] for t in z]),
        )

    parts = [sums_of(events), *(sums_of(s) for s in shadows)]
    stack = np.stack([p[0] for p in parts], axis=1)
    stack_sq = np.stack([p[1] for p in parts], axis=1)
    tiles = _tiles(plan)
    weights = np.asarray(tiles, dtype=np.float64) ** POWER
    observed = float(
        period.block_statistics(
            stack, stack_sq, tiles, weights, one, np.zeros((1, stack.shape[0]), dtype=np.int64)
        )[0, 0]
    )
    choices = period.draw_choices(stack.shape[0], stack.shape[1], plan.geometry.B, seed)
    perm = period.block_statistics(stack, stack_sq, tiles, weights, one, choices)[:, 0]
    return {"p": (1.0 + int(np.sum(perm >= observed))) / (perm.size + 1.0), "statistic": observed}


def schedule_rows(events: ScheduleStats, shadows: Sequence[ScheduleStats]) -> tuple[F64, F64, I64]:
    """Return one row a schedule (event, shadows) and each shadow row's event, for Test C."""
    y = np.concatenate([s.means for s in shadows])
    groups = np.tile(np.arange(events.means.shape[0], dtype=np.int64), len(shadows))
    return events.means, y, groups


# ---------------------------------------------------------------------------
# The gate on the period rule
# ---------------------------------------------------------------------------


def period_gate(
    plan: Plan,
    events: ScheduleStats,
    shadows: Sequence[ScheduleStats],
    without_egg: Sequence[ScheduleStats],
    *,
    floor: float,
    rng: np.random.Generator,
) -> GenuinenessReport:
    """Run production's §6.8.6 gate on the period rule's statistic over the pre-named subsets."""
    w = _c_weights(plan.geometry.depth)
    n = len(plan.schedules)

    def es(stats: ScheduleStats = events, keep: npt.NDArray[np.bool_] | None = None) -> float:
        return float(period_levels(stats, shadows, plan, seed=0, keep=keep)[0] @ w)

    subsets: list[SubsetResult] = []

    def add(family: SubsetFamily, name: str, ids: I64) -> None:
        keep = np.ones(n, dtype=bool)
        keep[ids] = False
        subsets.append(SubsetResult(family, name, float(ids.size / n), es(keep=keep)))

    egg_names = [f"egg-{egg}" for egg in range(N_EGGS)]
    for name, stats in zip(egg_names, without_egg, strict=True):
        subsets.append(SubsetResult(SubsetFamily.SINGLE_EGG, name, 1.0 / N_EGGS, es(stats)))
    years = np.asarray([s.year for s in plan.schedules], dtype=np.int64)
    year_names = [f"year-{int(y)}" for y in np.unique(years)]
    for year, name in zip(np.unique(years), year_names, strict=True):
        add(SubsetFamily.CALENDAR_YEAR, name, np.flatnonzero(years == year))
    xs = np.asarray(scale_levels(events.means, C_PHI, d=4, depth=plan.geometry.depth))
    ys = np.asarray(
        scale_levels(
            np.concatenate([s.means for s in shadows]), C_PHI, d=4, depth=plan.geometry.depth
        )
    )
    order = np.arange(n * len(shadows)).reshape(len(shadows), n).T.ravel()
    add(SubsetFamily.LEVERAGE_DECILE, "leverage-decile", leverage_decile(xs, ys[order]))
    for i, ids in enumerate(np.array_split(np.arange(n, dtype=np.int64), N_TERTILES), 1):
        add(SubsetFamily.COUNT_TERTILE, f"count-tertile-{i}", ids)
    tertiles, sliver = integrity_subsets(rng.random((n, N_INTEGRITY_METRICS)))
    for i, ids in enumerate(tertiles, 1):
        add(SubsetFamily.INTEGRITY_TERTILE, f"integrity-tertile-{i}", ids)
    add(SubsetFamily.INTEGRITY_SLIVER, "integrity-sliver", sliver)
    return genuineness_gate(
        tuple(subsets), es_full=es(), es_floor=floor, eggs=egg_names, years=year_names
    )


def gate_row(report: GenuinenessReport) -> dict[str, Any]:
    """Return the gate's verdict as production reads it now, and what decided it."""
    weakest = report.weakest_admissible
    return {
        "verdict": report.verdict.value,
        "es_full": report.es_full,
        "es_floor": report.es_floor,
        "weakest": None
        if weakest is None
        else [weakest.family.value, weakest.name, weakest.es_without],
    }


def locus_row(x: F64, y: F64, plan: Plan, seed: int, t_seconds: int) -> dict[str, Any]:
    """Return §7.6's locus on a contrast, by production's Test B readout."""
    decomposition = run_test_b_on_features(
        x,
        y,
        depth=plan.geometry.depth,
        T_seconds=t_seconds,
        c_phi=C_PHI,
        B=tree.LOCUS_B,
        seed=seed,
        tau=plan.geometry.tau,
        exploratory_reason=tree.LOCUS_REASON,
    )
    return {
        "locus": classify_level_locus(decomposition).value,
        "level_2_share": float(decomposition.level_share[2]),
        "level_5_share": float(decomposition.level_share[5]),
    }


# ---------------------------------------------------------------------------
# One set
# ---------------------------------------------------------------------------


def central_stats(
    plan: Plan,
    draw: Callable[[int, int], F32],
    *,
    offset: int = 0,
    duration: int = TILE,
    with_triples: bool = False,
) -> tuple[F64, F64 | None, F32]:
    """Return §5.3's window's features (and triples) for every event, and its trial sums."""
    sums = np.concatenate(
        [
            central_window(draw(e, s.central_block), s, offset, duration)
            for e, s in enumerate(plan.schedules)
        ]
    )
    features, triples = tree.window_features(sums, plan.geometry, with_triples=with_triples)
    return features, triples, sums


def _cell_index(plan: Plan, name: str) -> int:
    return 0 if plan.stage == "floors" else [c[0] for c in CELLS].index(name)


def run_set(plan: Plan, s: int) -> dict[str, Any]:
    """Run one set: every cell it holds, both rules, and what follows a rejection."""
    stage = STAGES[plan.stage]
    geometry = plan.geometry
    depth = geometry.depth
    clock = time.process_time()
    seconds: dict[str, float] = {}

    def lap(key: str) -> None:
        nonlocal clock
        now = time.process_time()
        seconds[key] = seconds.get(key, 0.0) + now - clock
        clock = now

    y_c, y_c_tri = tree.baselines(geometry, TILE, _seq(stage, s, 3), with_triples=True)
    assert y_c_tri is not None
    lap("central_baselines")

    def shadow_draw(j: int) -> Callable[[int, int], F32]:
        def draw_shadow(e: int, k: int) -> F32:
            return block_stream(plan, stage, s, "shadow", 0, e, k, j)

        return draw_shadow

    shadows = [schedule_stats(plan, shadow_draw(j), with_triples=True) for j in range(SHADOWS)]
    lap("shadows")
    labels = perturbations()
    moved_baselines: dict[str, F64] = {}
    moved_shadows: dict[str, list[ScheduleStats]] = {}

    def baselines_moved(label: str) -> F64:
        if label not in moved_baselines:
            moved_baselines[label] = tree.baselines(
                geometry,
                labels[label][1],
                _seq(stage, s, 4, list(labels).index(label)),
                with_triples=False,
            )[0]
        return moved_baselines[label]

    def shadows_moved(label: str) -> list[ScheduleStats]:
        if label not in moved_shadows:
            offset, duration = labels[label]
            moved_shadows[label] = [
                schedule_stats(plan, shadow_draw(j), offset=offset, duration=duration)
                for j in range(SHADOWS)
            ]
        return moved_shadows[label]

    cells: dict[str, Any] = {}
    for name in plan.sets[s]:
        ci = _cell_index(plan, name)

        def draw(e: int, k: int, ci: int = ci) -> F32:
            return block_stream(plan, stage, s, "event", ci, e, k)

        events = schedule_stats(plan, draw, with_triples=True)
        x_c, x_c_tri, _ = central_stats(plan, draw, with_triples=True)
        assert x_c_tri is not None
        lap("events")
        central = central_a_b(x_c, y_c, plan, _int_seed(stage, s, 5, ci, 0))
        obs, perm = period_levels(
            events, shadows, plan, seed=_int_seed(stage, s, 5, ci, 1), n_perm=geometry.B
        )
        assert perm is not None
        per = read_a_b(obs, perm, depth)
        central["phase5"] = central_phase5(x_c_tri, y_c_tri, plan, _int_seed(stage, s, 5, ci, 2))
        per["phase5"] = period_phase5(events, shadows, plan, _int_seed(stage, s, 5, ci, 3))
        lap("tests")
        central["test_c_auc"] = float(
            run_test_c_on_features(
                x_c, y_c, depth=depth, seed=_int_seed(stage, s, 7, ci, 0)
            ).full_signature_auc
        )
        xp, yp, groups = schedule_rows(events, shadows)
        per["test_c_auc"] = float(
            run_test_c_on_features(
                xp,
                yp,
                depth=depth,
                seed=_int_seed(stage, s, 7, ci, 1),
                groups=(np.arange(xp.shape[0]), groups),
            ).full_signature_auc
        )
        lap("test_c")
        row: dict[str, Any] = {"central": central, "period": per}
        if plan.stage == "floors":
            cells[name] = row
            continue
        p_comb = period.combined(central["p"], per["p"])
        carrier = "central" if central["p"] <= per["p"] else "period"
        row |= {"combined_p": p_comb, "carrier": carrier, "test_d": None, "gate": {}, "locus": {}}
        moves_central = central["p"] < ALPHA or p_comb < ALPHA
        moves_period = p_comb < ALPHA
        if moves_central or moves_period:
            row["test_d"] = {}
            for label, (offset, duration) in labels.items():
                x_d, _, _ = central_stats(plan, draw, offset=offset, duration=duration)
                p_c = central_a_b(x_d, baselines_moved(label), plan, _int_seed(stage, s, 8, ci, 0))[
                    "p"
                ]
                p_p = None
                if moves_period:
                    ev_d = schedule_stats(plan, draw, offset=offset, duration=duration)
                    o, pm = period_levels(
                        ev_d,
                        shadows_moved(label),
                        plan,
                        seed=_int_seed(stage, s, 8, ci, 1),
                        n_perm=geometry.B,
                    )
                    assert pm is not None
                    p_p = read_a_b(o, pm, depth)["p"]
                row["test_d"][label] = {
                    "central": p_c,
                    "period": p_p,
                    "combined": None if p_p is None else period.combined(p_c, p_p),
                }
            lap("test_d")
        years = [sch.year for sch in plan.schedules]
        if central["p"] < ALPHA or (p_comb < ALPHA and carrier == "central"):
            _, _, sums = central_stats(plan, draw)
            report = tree.gate(
                x_c,
                y_c,
                sums,
                years=years,
                geometry=geometry,
                rng=np.random.default_rng(_seq(stage, s, 6, ci, 0)),
                floor=CENTRAL_FLOORS["test_a"],
            )
            row["gate"]["central"] = gate_row(report)
            row["locus"]["central"] = locus_row(x_c, y_c, plan, _int_seed(stage, s, 9, ci, 0), TILE)
            lap("gate_central")
        if p_comb < ALPHA and carrier == "period":
            without = [schedule_stats(plan, draw, drop_egg=egg) for egg in range(N_EGGS)]
            report = period_gate(
                plan,
                events,
                shadows,
                without,
                floor=plan.floors["test_a"],
                rng=np.random.default_rng(_seq(stage, s, 6, ci, 1)),
            )
            row["gate"]["period"] = gate_row(report)
            row["locus"]["period"] = locus_row(xp, yp, plan, _int_seed(stage, s, 9, ci, 1), TILE)
            lap("gate_period")
        cells[name] = row
    return {"set": s, "cells": cells, "seconds": seconds}


# ---------------------------------------------------------------------------
# The plan
# ---------------------------------------------------------------------------


def set_cells(stage: str, n_null: int, n_effect: int) -> tuple[tuple[str, ...], ...]:
    """Return each set's cells: every cell in the first ``n_effect`` sets, the null after."""
    if stage == "floors":
        return tuple((FLOOR_CELL[0],) for _ in range(n_null))
    names = tuple(c[0] for c in CELLS)
    return tuple(names if s < n_effect else ("null",) for s in range(max(n_null, n_effect)))


def plan_json(
    stage: str,
    calendar_path: Path,
    *,
    floors: Mapping[str, float],
    n_null: int,
    n_effect: int,
) -> dict[str, Any]:
    """Return a plan's record, from the calendar, as JSON reads it."""
    calendar = load_main_set_calendar(calendar_path)
    schedules = period.schedules(calendar)
    geometry = tree.Geometry(m_events=len(schedules), n_eggs=N_EGGS)
    record = {
        "stage": stage,
        "seed": SEED,
        "calendar_sha256": hashlib.sha256(calendar_path.read_bytes()).hexdigest(),
        "floors": dict(floors),
        "central_floors": dict(CENTRAL_FLOORS),
        "floor_multiple": FLOOR_MULTIPLE,
        "geometry": asdict(geometry),
        "schedules": [asdict(x) for x in schedules],
        "extents": [[list(e) for e in event] for event in extents(calendar)],
        "sets": [list(cells) for cells in set_cells(stage, n_null, n_effect)],
    }
    normalised: dict[str, Any] = json.loads(json.dumps(record))
    return normalised


def read_plan(raw: Mapping[str, Any]) -> Plan:
    """Read a plan's record.

    Raises
    ------
    ValueError
        If it is not this driver's, at this seed.
    """
    if raw.get("seed") != SEED or raw.get("stage") not in STAGES:
        raise ValueError("the plan was not written by this driver at this seed")
    schedules = tuple(
        period.Schedule(
            event_id=int(x["event_id"]),
            year=int(x["year"]),
            registered_seconds=int(x["registered_seconds"]),
            blocks=tuple(
                period.Block(
                    int(b["tiles"]),
                    int(b["offset"]),
                    (int(b["registered"][0]), int(b["registered"][1])),
                )
                for b in x["blocks"]
            ),
            central_block=int(x["central_block"]),
        )
        for x in raw["schedules"]
    )
    spans = tuple(tuple((int(a), int(b)) for a, b in event) for event in raw["extents"])
    if len(spans) != len(schedules) or any(
        len(sp) != len(sc.blocks) for sp, sc in zip(spans, schedules, strict=True)
    ):
        raise ValueError("the plan's extents do not match its schedules")
    return Plan(
        stage=str(raw["stage"]),
        schedules=schedules,
        extents=spans,
        sets=tuple(tuple(cells) for cells in raw["sets"]),
        floors={str(k): float(v) for k, v in raw["floors"].items()},
        geometry=tree.Geometry(**raw["geometry"]),
    )


def digest(raw: Mapping[str, Any]) -> str:
    """Return the sha256 a record names its plan by."""
    return hashlib.sha256(json.dumps(raw, sort_keys=True).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Reading the records
# ---------------------------------------------------------------------------


def classify(
    row: Mapping[str, Any],
    pools: Mapping[str, Sequence[float]],
    floors: Mapping[str, float],
    *,
    reading: str,
    own: Mapping[str, int | None],
) -> dict[str, Any]:
    """Return one cell's §7.2 verdict and §7.4 outcomes under one reading.

    ``reading`` is ``"central"``, the central rule alone, or ``"combined"``. ``pools`` holds the
    null cell's Test C AUCs by reading; ``own`` a null row's place in each pool, left out of it.
    """
    thresholds = {"central": CENTRAL_FLOORS, "period": floors}

    def auc_p(which: str) -> float:
        pool = [a for i, a in enumerate(pools[which]) if i != own[which]]
        return tree.auc_p(row[which]["test_c_auc"], pool)

    if reading == "central":
        c = row["central"]
        p_a, carrier = c["p"], "central"
        p_c, c_from = auc_p("central"), "central"
        p_5, p5_from = c["phase5"]["p"], "central"
        moved = None if row["test_d"] is None else [v["central"] for v in row["test_d"].values()]
    else:
        p_a, carrier = row["combined_p"], row["carrier"]
        pcs = {w: auc_p(w) for w in ("central", "period")}
        c_from = min(pcs, key=lambda w: pcs[w])
        p_c = period.combined(pcs["central"], pcs["period"])
        p5s = {w: row[w]["phase5"]["p"] for w in ("central", "period")}
        p5_from = min(p5s, key=lambda w: p5s[w])
        p_5 = period.combined(p5s["central"], p5s["period"])
        moved = None if row["test_d"] is None else [v["combined"] for v in row["test_d"].values()]
    rule = row[carrier]
    above = rule["statistic"] > thresholds[carrier]["test_a"]
    zone_a = zone_of(p_a, effect_exceeds_threshold=above, effect_ci_excludes_null=False)
    zone_b = zone_of(
        rule["test_b_p"], effect_exceeds_threshold=above, effect_ci_excludes_null=False
    )
    zone_c = zone_of(
        p_c,
        effect_exceeds_threshold=row[c_from]["test_c_auc"] > thresholds[c_from]["test_c"],
        effect_ci_excludes_null=False,
    )
    rejects = p_a < ALPHA
    robust = True
    if rejects:
        if moved is None or any(m is None for m in moved):
            raise ValueError("Test D was not run where Test A rejects")
        robust = all(m < ALPHA for m in moved)
    verdict = combined_verdict(zone_a, zone_b, zone_c, window_robust=robust)
    name = verdict.value if verdict in tree.REJECTIONS else tree.NO_REJECTION
    outcomes: dict[str, str | None] = {"enriched": None, "not_enriched": None}
    if name != tree.NO_REJECTION:
        phase5 = read_phase5(
            p_5,
            row[p5_from]["phase5"]["statistic"],
            effect_floor=thresholds[p5_from]["phase5"],
            effect_ci_excludes_null=False,
        ).resolution
        gate = row["gate"][carrier]
        locus = row["locus"][carrier]
        for key, enriched in (("enriched", True), ("not_enriched", False)):
            result = assemble_base_outcome(
                OutcomeInputs(
                    verdict=verdict,
                    test_a_zone=zone_a,
                    test_b_zone=zone_b,
                    test_c_zone=zone_c,
                    locus=LevelLocus(locus["locus"]),
                    phase4_enrichment=enriched,
                    phase4_event_independent_anomalies=False,
                    phase5=phase5,
                    genuineness_gate=GenuinenessGate(gate["verdict"]),
                    phase1_integrity_reproduced=True,
                )
            )
            outcomes[key] = (
                f"outcome_{result.outcome.value}"
                if result.outcome is not None
                else "section_7_5"
                if result.section_7_5 is not None
                else "undetermined"
            )
    return {
        "zones": [zone_a.value, zone_b.value, zone_c.value],
        "carrier": carrier,
        "rejects": rejects,
        "robust": robust if rejects else None,
        "verdict": name,
        "outcomes": outcomes,
    }


def _rate(count: int, n: int) -> dict[str, Any]:
    """Return a share with its Wilson interval; a share of nothing has neither."""
    if n == 0:
        return {"count": count, "n": 0, "rate": None, "wilson": None}
    low, high = wilson_ci(count, n)
    return {"count": count, "n": n, "rate": count / n, "wilson": [low, high]}


def upper_tail(count: int, n: int, level: float = ALPHA) -> float:
    """Return P(X ≥ count) for X ~ Binomial(n, level): the level line's test."""
    from scipy.stats import binom

    return float(binom.sf(count - 1, n, level))


def compose(records: Sequence[Mapping[str, Any]], raw_plan: Mapping[str, Any]) -> dict[str, Any]:
    """Return the floors (stage 2a) or each cell's verdicts and outcomes and the lines (2b)."""
    plan = read_plan(raw_plan)
    by_cell: dict[str, list[Mapping[str, Any]]] = {}
    for record in sorted(records, key=lambda r: r["set"]["set"]):
        for name, row in record["set"]["cells"].items():
            by_cell.setdefault(name, []).append(row)
    if plan.stage == "floors":
        rows = by_cell[FLOOR_CELL[0]]
        return {
            "stage": "floors",
            "sets": len(rows),
            "floors": {
                "test_a": float(statistics.median(r["period"]["statistic"] for r in rows)),
                "test_c": float(statistics.median(r["period"]["test_c_auc"] for r in rows)),
                "phase5": float(
                    statistics.median(r["period"]["phase5"]["statistic"] for r in rows)
                ),
            },
            "period_power_at_floor": _rate(sum(r["period"]["p"] < ALPHA for r in rows), len(rows)),
            "central_at_floor": {
                "power": _rate(sum(r["central"]["p"] < ALPHA for r in rows), len(rows)),
                "median_statistic": float(
                    statistics.median(r["central"]["statistic"] for r in rows)
                ),
            },
        }
    nulls = by_cell["null"]
    pools = {w: [r[w]["test_c_auc"] for r in nulls] for w in ("central", "period")}
    cells: dict[str, Any] = {}
    paired: dict[str, dict[str, int]] = {}
    for name, rows in by_cell.items():
        reads: dict[str, dict[str, Any]] = {}
        kept: dict[str, list[dict[str, Any]]] = {}
        for reading in ("central", "combined"):
            classes = [
                classify(
                    r,
                    pools,
                    plan.floors,
                    reading=reading,
                    own=dict.fromkeys(("central", "period"), i if name == "null" else None),
                )
                for i, r in enumerate(rows)
            ]
            n = len(classes)
            verdicts: dict[str, int] = {}
            outcomes: dict[str, dict[str, int]] = {"enriched": {}, "not_enriched": {}}
            for c in classes:
                verdicts[c["verdict"]] = verdicts.get(c["verdict"], 0) + 1
                for key in outcomes:
                    o = c["outcomes"][key] or "none"
                    outcomes[key][o] = outcomes[key].get(o, 0) + 1
            positive = sum(c["verdict"] in POSITIVE for c in classes)
            reads[reading] = {
                "positive": _rate(positive, n),
                "verdicts": verdicts,
                "outcomes": outcomes,
                "carriers": {
                    w: sum(c["carrier"] == w for c in classes) for w in ("central", "period")
                },
                "robust_of_rejections": _rate(
                    sum(bool(c["robust"]) for c in classes if c["rejects"]),
                    sum(c["rejects"] for c in classes),
                ),
            }
            kept[reading] = classes
        lost = sum(
            a["verdict"] in POSITIVE and b["verdict"] not in POSITIVE
            for a, b in zip(kept["central"], kept["combined"], strict=True)
        )
        gained = sum(
            b["verdict"] in POSITIVE and a["verdict"] not in POSITIVE
            for a, b in zip(kept["central"], kept["combined"], strict=True)
        )
        paired[name] = {"lost": lost, "gained": gained, "n": len(rows)}
        cells[name] = reads
    level = cells["null"]["combined"]["positive"]
    lines: dict[str, Any] = {
        "level": {**level, "upper_tail": upper_tail(level["count"], level["n"])},
        "spread": cells["spread_1"]["combined"]["positive"] if "spread_1" in cells else None,
        "window_lost": paired.get("window_1"),
    }
    lines["level"]["held"] = lines["level"]["upper_tail"] >= 0.01
    if lines["spread"] is not None:
        lines["spread"]["held"] = lines["spread"]["rate"] >= 0.80
    if lines["window_lost"] is not None:
        w = lines["window_lost"]
        w["held"] = w["lost"] / w["n"] <= 0.05
    return {
        "stage": "tree",
        "floors": dict(plan.floors),
        "cells": cells,
        "paired": paired,
        "lines": lines,
    }


# ---------------------------------------------------------------------------
# The command line
# ---------------------------------------------------------------------------


def main() -> int:
    """Write the plan, count its tasks, run one, or compose the records."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    steps = parser.add_subparsers(dest="step", required=True)
    p = steps.add_parser("plan")
    p.add_argument("--calendar", type=Path, required=True)
    p.add_argument("--stage", choices=sorted(STAGES), required=True)
    p.add_argument("--floors", type=Path, default=None, help="stage 2a's composed result")
    p.add_argument("--pilot", type=int, default=None)
    p.add_argument("--out", type=Path, required=True)
    c = steps.add_parser("count")
    c.add_argument("--plan", type=Path, required=True)
    t = steps.add_parser("task")
    t.add_argument("--plan", type=Path, required=True)
    t.add_argument("--index", type=int, required=True)
    t.add_argument("--out", type=Path, required=True)
    m = steps.add_parser("compose")
    m.add_argument("--plan", type=Path, required=True)
    m.add_argument("--records", type=Path, required=True)
    m.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.step == "plan":
        if args.stage == "tree":
            if args.floors is None:
                sys.exit("refused: the tree stage reads its period floors from stage 2a's result")
            floors = json.loads(args.floors.read_text(encoding="utf-8"))["floors"]
            n_null, n_effect = NULL_REPLICATES, EFFECT_REPLICATES
        else:
            floors, n_null, n_effect = {}, FLOOR_REPLICATES, 0
        if args.pilot is not None:
            n_null, n_effect = args.pilot, min(args.pilot, n_effect) if n_effect else 0
        raw = plan_json(args.stage, args.calendar, floors=floors, n_null=n_null, n_effect=n_effect)
        args.out.write_text(json.dumps(raw) + "\n", encoding="utf-8")
        print(f"{len(raw['sets'])} sets, plan {digest(raw)[:16]}")
        return 0
    raw = json.loads(args.plan.read_text(encoding="utf-8"))
    plan = read_plan(raw)
    if args.step == "count":
        print(len(plan.sets))
        return 0
    if args.step == "task":
        target = args.out / f"set_{args.index:05d}.json"
        if target.exists():
            return 0
        started = datetime.now(UTC)
        wall = time.perf_counter()
        row = run_set(plan, args.index)
        record = {
            "plan_sha256": digest(raw),
            "set": row,
            "started": started.isoformat(),
            "wall_seconds": time.perf_counter() - wall,
        }
        args.out.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(".part")
        partial.write_text(json.dumps(record) + "\n", encoding="utf-8")
        partial.rename(target)
        return 0
    records = [
        json.loads(f.read_text(encoding="utf-8")) for f in sorted(args.records.glob("set_*.json"))
    ]
    if any(r["plan_sha256"] != digest(raw) for r in records):
        sys.exit("refused: a record was written under another plan")
    args.out.write_text(json.dumps(compose(records, raw), indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
