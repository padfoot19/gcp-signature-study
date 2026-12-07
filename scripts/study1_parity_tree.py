r"""The confirmatory tree with the period rule read by its two sign halves, on two backgrounds.

**Why.** Stage 2b ran the tree with Test A decided by §5.3's central rule and the registered-period
rule together, and missed its spread line: 0.7125 against 0.80 (``docs/phase3_diagnostics.md``
2026-11-22). Test A read by sign parity was then measured alone (2026-11-23, second entry). On a
plain background it finds a spread effect far more often; on a structured one it gains nothing,
and read by the central rule it sharpens that rule's known excess there. On 2026-11-23 the owner
chose to go on to the tree with the parity reading on the period rule alone, the central rule left
as §5.3 registers it, Test D read on the carrying rule's own p, and a structured background in
the run. That reading was picked after the parity run, so this run fixes it before any replicate
and measures it on fresh sets.

**The candidate, fixed here.**

- *Test A.* The central rule's p is §6.1's, as registered. The period rule's is its *pair*: twice
  the smaller of its sign-keeping and sign-flipping halves' p (``study1_parity_rule``). The two
  rules combine as before, twice the smaller p, and the rule with the smaller p carries.
- *Test D.* Under each of §6.4's four smallest perturbations the carrying rule's own p stays under
  0.05: the central rule's p, or the period rule's pair. The combination is not doubled again.
- *The effect conjunct, the gate and the floors.* A period-carried rejection is read on the half
  that carried it: that half's statistic against that half's floor, in §7.1's zones and in
  §6.8.6's gate. Each floor is §9.2's, the median of the statistic at the reading's own 80%-power
  point: the even half's on a spread correlation at :data:`FLOOR_MULTIPLE` of the claimed total,
  the odd half's on a spread push at :data:`PUSH_FLOOR_MULTIPLE` of Z₀. The period readings of
  Test C and Phase 5 take their floors at the spread point too. The central rule's floors are
  the tree measurement's.
- *Everything else* is stage 2's: Test B's family-wise p over the levels, the period readings of
  Test C and Phase 5 combined with the central ones by twice the smaller p, §7.6's locus on one
  row a schedule, §7.2's verdicts. A positive verdict is a strong rejection or a suggestive
  confirmation.

**Four readings of every set**, on the same draws: ``central``, the central rule alone; ``stage2b``,
the combination as stage 2b ran it (both rules whole, Test D on the doubled combination, stage
2a's floors); ``whole_d``, the same with Test D on the carrying rule's own p; and ``candidate``.

**Stage ``floors``.** 200 plain sets, each holding ``spread_floor`` and ``push_floor``, the two
effects at the multiples above. The parity run put the period rule's pair at 0.80 on the spread
cells at 0.708. Its one push cell read 0.692 at 0.45 of Z₀, the rate the spread cells reach at
0.646, so the push's own 80% point is taken at 0.45 · 0.708 / 0.646 = 0.493. The stage reports
the pair's rate on each cell, which should sit near 0.80.

**Stage ``tree``.** Two families on the 465-event calendar, thirty eggs.

- ``plain``, 1,200 sets under no effect (``null``); the first 400 also hold ``spread_1``,
  ``window_1``, ``hour_1`` (stage 2's cells) and ``push_spread``, a consistent push spread over
  the registered seconds at 0.45 of Z₀.
- ``structured``, 800 sets under no effect (``null_structured``); the first 400 also hold
  ``spread_1_structured``. The background is stage 1's: each egg's variance is multiplied by
  1 + A_W·g for its calendar year, g a standard normal drawn once a year a set, and by 1 + 10·A_W
  inside a burst (one in 30 days, six hours on average). An event and its five shadows carry the
  event's year term and bursts of their own; each central baseline a year term and bursts of its
  own, as a baseline from another year would.

**Lines, fixed here**, read on the candidate.

1. *Level.* Its positive-verdict rate on ``null`` and on ``null_structured`` each pass an exact
   binomial upper-tail test at 0.01 against 0.05.
2. *Spread.* It gives ``spread_1`` a positive verdict in at least 0.80 of sets.
3. *Window.* Of ``window_1``'s sets, those positive under the central rule alone and not under it
   are at most 0.05.
4. *Direction.* On ``push_spread`` its positive verdicts are no more than 0.05 of the sets below
   ``whole_d``'s, the reading that differs from it only in how the period rule is read.

Reported, with no line: every cell under every reading, with §7.4's outcomes; the structured
effect; the hour; set by set, what the candidate gains and loses against each other reading.

**Model choices, stated.** Stage 2's world: events Gaussian in a correlation cell, the binomial
null elsewhere, a push generator (i)'s binomial draw; each block drawn with a margin for the
perturbations, a spread effect or push continuing into the margin seconds that are registered;
the integrity metrics uniform draws. Test C's p is read against its family's null cell's AUCs.

It does not measure structure at sizes other than 1×, a variance that drifts between an event
and its shadows, a push whose sign differs by event, egg counts other than thirty, or the archive.

Seed 2026112304, fixed here before any replicate, spread by
``SeedSequence([SEED, stage, family, set, …])``.

Usage::

    plan --calendar C --stage floors|tree [--floors F] [--pilot N] --out plan.json
    count --plan plan.json
    task --plan plan.json --index k --out records/
    compose --plan plan.json --records records/ --out result.json

References
----------
- ``docs/pre_registration.md`` §5.3, §6.1-§6.4, §6.7, §6.8.6, §7.1, §7.2, §7.4, §7.6, §9.2.
- ``scripts/study1_period_tree.py`` (stage 2: the tree around the two rules),
  ``scripts/study1_parity_rule.py`` (the halves and the pair), ``scripts/study1_period_rule.py``
  (tiles, shadows, the block statistic, the structured background) and
  ``scripts/study1_tree_power.py`` (the generator, the features, the central gate).
- ``docs/phase3_diagnostics.md`` 2026-11-21 and 2026-11-22 (stage 2), 2026-11-23, both entries
  (what led here, and the parity run this run's reading and floor multiples come from).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, replace
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
from typing import Any, Final, Protocol

import numpy as np
import numpy.typing as npt

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_parity_rule as parity
import study1_period_rule as period
import study1_period_tree as stage2
import study1_tree_power as tree

from gcpsig.controls.anchor import GCP_ANCHOR_Z0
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
from gcpsig.controls.phase4_control_run import (
    load_main_set_calendar,
    run_provenance,
    start_state,
    unmoved,
)
from gcpsig.controls.phase4_fields import (
    A_W,
    BURST_EXCESS,
    BURST_MEAN_SECONDS,
    BURST_RATE_PER_DAY,
)
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners.event_set_calibration import (
    EVENT_SET_INJECTION,
    _c_weights,
    scale_levels,
    wilson_ci,
)
from gcpsig.controls.runners.power_sweep import _generate_window_trial_sums
from gcpsig.supervised.combination import combined_verdict, zone_of
from gcpsig.supervised.level_locus import LevelLocus
from gcpsig.supervised.outcome import (
    GenuinenessGate,
    OutcomeInputs,
    assemble_base_outcome,
    read_phase5,
)
from gcpsig.supervised.test_b import level_permutation_p_values
from gcpsig.supervised.test_c import run_test_c_on_features

F32 = npt.NDArray[np.float32]
F64 = npt.NDArray[np.float64]
I64 = npt.NDArray[np.int64]
Row = Mapping[str, Any]

#: Fixed here before any replicate, and recorded with the result (amendment 2026-10-08).
SEED: Final[int] = 2026112304
ALPHA: Final[float] = stage2.ALPHA
TILE: Final[int] = stage2.TILE
N_EGGS: Final[int] = stage2.N_EGGS
SHADOWS: Final[int] = stage2.SHADOWS
POWER: Final[float] = stage2.POWER
MARGIN: Final[int] = stage2.MARGIN
C_PHI: Final[float] = stage2.C_PHI
ORDER, SLICES = parity.group_order(tree.REGISTERED.depth)
HALVES: Final[tuple[str, str]] = parity.HALVES
PARTS: Final[tuple[str, ...]] = ("whole", *HALVES)
RULES: Final[tuple[str, str]] = ("central", "period")
FAMILIES: Final[tuple[str, str]] = ("plain", "structured")
STAGES: Final[dict[str, int]] = {"floors": 1, "tree": 2}
#: The multiples the floors are read at: the parity run's crossing of the period rule's pair on
#: the spread cells, and 0.45 · 0.708 / 0.646 for a spread push (module docstring).
FLOOR_MULTIPLE: Final[float] = 0.708
PUSH_FLOOR_MULTIPLE: Final[float] = 0.493
#: (cell, family, shape, multiple), in the order the seeds are spawned in.
TREE_CELLS: Final[tuple[tuple[str, str, str, float], ...]] = (
    ("null", "plain", "null", 0.0),
    ("spread_1", "plain", "spread", 1.0),
    ("window_1", "plain", "window", 1.0),
    ("hour_1", "plain", "hour", 1.0),
    ("push_spread", "plain", "push_spread", parity.PUSH_SPREAD_MULTIPLE),
    ("null_structured", "structured", "null", 0.0),
    ("spread_1_structured", "structured", "spread", 1.0),
)
FLOOR_CELLS: Final[tuple[tuple[str, str, str, float], ...]] = (
    ("spread_floor", "plain", "spread", FLOOR_MULTIPLE),
    ("push_floor", "plain", "push_spread", PUSH_FLOOR_MULTIPLE),
)
NULL_CELL: Final[Mapping[str, str]] = {"plain": "null", "structured": "null_structured"}
#: A family's sets under no effect, and how many of the first also hold its effect cells.
TREE_REPLICATES: Final[Mapping[str, tuple[int, int]]] = {
    "plain": (1_200, 400),
    "structured": (800, 400),
}
FLOOR_REPLICATES: Final[int] = 200
#: Stage 2a's floors for the period rule's whole statistic, which ``stage2b`` and ``whole_d`` read
#: (``results/study1_period_tree_2026-11-21/plan_tree.json``; 2026-11-21 entry).
STAGE_2A_FLOORS: Final[Mapping[str, float]] = {
    "test_a": 6.843409022516678e-06,
    "test_c": 0.535814545034108,
    "phase5": 0.0019375020340947138,
}
CENTRAL_FLOORS: Final[Mapping[str, float]] = stage2.CENTRAL_FLOORS
#: The period floors a tree plan holds, from the ``floors`` stage.
FLOOR_KEYS: Final[tuple[str, ...]] = ("test_a_even", "test_a_odd", "test_c", "phase5")
READINGS: Final[tuple[str, ...]] = ("central", "stage2b", "whole_d", "candidate")
CANDIDATE: Final[str] = "candidate"
POSITIVE: Final[frozenset[str]] = stage2.POSITIVE
#: The lines.
TAIL_FLOOR: Final[float] = 0.01
SPREAD_LINE: Final[float] = 0.80
WINDOW_SLACK: Final[float] = 0.05
DIRECTION_SLACK: Final[float] = 0.05
_BURST_LEAD_SECONDS: Final[int] = 7 * 86_400
_TAG_YEAR: Final[int] = 10
_TAG_BURST: Final[int] = 11


# ---------------------------------------------------------------------------
# Draws
# ---------------------------------------------------------------------------


def _seq(*parts: int) -> np.random.SeedSequence:
    return np.random.SeedSequence([SEED, *parts])


def _int_seed(*parts: int) -> int:
    return int(_seq(*parts).generate_state(1, dtype=np.uint32)[0])


def cells_of(stage: str) -> tuple[tuple[str, str, str, float], ...]:
    """Return a stage's cells, in seed order.

    Raises
    ------
    ValueError
        If the stage is not one of the two.
    """
    if stage not in STAGES:
        raise ValueError(f"unknown stage {stage!r}")
    return FLOOR_CELLS if stage == "floors" else TREE_CELLS


def cell_index(stage: str, name: str) -> int:
    """Return a cell's place among its stage's cells.

    Raises
    ------
    ValueError
        If the stage has no such cell.
    """
    names = [cell[0] for cell in cells_of(stage)]
    if name not in names:
        raise ValueError(f"stage {stage!r} has no cell {name!r}")
    return names.index(name)


def push_extended(
    multiple: float, schedule: period.Schedule, index: int, extent: tuple[int, int]
) -> F64:
    """Return each egg's mean shift, in trial-sum SD, over one block and its margins.

    A push spread over the event's registered seconds, the margin seconds that are registered
    among them, at the size ``parity.push_block`` gives inside the block.
    """
    carried = stage2.rho_extended("spread", 1.0, schedule, index, extent) > 0.0
    size = multiple * GCP_ANCHOR_Z0 / math.sqrt(N_EGGS * schedule.registered_seconds)
    return np.where(carried, size, 0.0)


def burst_mask(
    first: int, seconds: int, horizon_end: int, rng: np.random.Generator
) -> npt.NDArray[np.bool_]:
    """Return which of ``seconds`` seconds from ``first`` on a time line lie in a burst.

    §6.8.5 (a-ii)'s bursts, as stage 1 draws them: starts a Poisson process over the line from
    :data:`_BURST_LEAD_SECONDS` before its origin to ``horizon_end``, durations exponential,
    counted once where two overlap.
    """
    horizon = _BURST_LEAD_SECONDS + horizon_end
    count = int(rng.poisson(horizon * BURST_RATE_PER_DAY / 86_400.0))
    starts = rng.integers(0, horizon, size=count) - _BURST_LEAD_SECONDS
    ends = starts + rng.exponential(BURST_MEAN_SECONDS, size=count).astype(np.int64) + 1
    inside = np.zeros(seconds, dtype=np.bool_)
    for start, end in zip(starts.tolist(), ends.tolist(), strict=True):
        lo, hi = max(0, start - first), min(seconds, end - first)
        if lo < hi:
            inside[lo:hi] = True
    return inside


def structure_multiplier(
    schedule: period.Schedule, index: int, year_term: float, seed_seq: np.random.SeedSequence
) -> F64:
    """Return one block's per-second variance multiplier, margins included.

    ``(1 + A_W · year_term)`` at every second, times ``(1 + 10 A_W)`` inside a burst. The
    schedule's bursts are drawn from ``seed_seq`` on its own time line, so each of its blocks,
    drawn in its own call, sees the same ones.
    """
    block, last = schedule.blocks[index], schedule.blocks[-1]
    inside = burst_mask(
        block.offset - MARGIN,
        TILE * block.tiles + 2 * MARGIN,
        last.offset + TILE * last.tiles + MARGIN,
        np.random.default_rng(seed_seq),
    )
    return np.asarray(
        (1.0 + A_W * year_term) * np.where(inside, 1.0 + BURST_EXCESS, 1.0), dtype=np.float64
    )


def year_term(stage: int, family: int, s: int, year: int) -> float:
    """Return a set's variance term for a calendar year: a standard normal, the same each call."""
    return float(np.random.default_rng(_seq(stage, family, s, _TAG_YEAR, year)).standard_normal())


def block_stream(
    plan: stage2.Plan, family: str, s: int, kind: str, cell: int, e: int, k: int, j: int = 0
) -> F32:
    """Draw one block of one schedule with its margins: an event's in a cell, or a shadow's.

    ``kind`` is ``"event"`` or ``"shadow"``. A shadow (index ``j``) and a null cell's event are the
    binomial null; a correlation cell's event is generator (ii) at stage 2's ρ, a push cell's
    generator (i) at :func:`push_extended`'s shift. In the structured family every draw is scaled
    by :func:`structure_multiplier` at the event's year term, with bursts of the schedule's own.
    The same arguments always draw the same seconds.

    Raises
    ------
    ValueError
        If the family is not one of the two.
    """
    if family not in FAMILIES:
        raise ValueError(f"unknown family {family!r}")
    stage, fam = STAGES[plan.stage], FAMILIES.index(family)
    schedule = plan.schedules[e]
    seconds = TILE * schedule.blocks[k].tiles + 2 * MARGIN
    _, _, shape, multiple = cells_of(plan.stage)[cell]
    if kind == "shadow" or shape == "null":
        tag = 2 if kind == "shadow" else 1
        stream = period.null_seconds(seconds, N_EGGS, _seq(stage, fam, s, tag, cell, e, k, j))
    elif shape == "push_spread":
        stream = parity.push_span(
            push_extended(multiple, schedule, k, plan.extents[e][k]),
            N_EGGS,
            _seq(stage, fam, s, 1, cell, e, k, j),
        )
    else:
        rho = stage2.rho_extended(shape, multiple, schedule, k, plan.extents[e][k])
        stream = tree.event_span(rho, N_EGGS, _int_seed(stage, fam, s, 1, cell, e, k, j))
    if family == "structured":
        # A shadow's bursts are its own whichever cell reads it; an event's are its cell's.
        own = (2, 0, j) if kind == "shadow" else (1, cell, 0)
        multiplier = structure_multiplier(
            schedule,
            k,
            year_term(stage, fam, s, schedule.year),
            _seq(stage, fam, s, _TAG_BURST, *own, e),
        )
        stream = period.scaled(stream, multiplier)
    return stream


def baselines(
    plan: stage2.Plan,
    family: str,
    duration: int,
    seed_seq: np.random.SeedSequence,
    *,
    with_triples: bool,
) -> tuple[F64, F64 | None]:
    """Draw the central rule's baselines of ``duration`` seconds: ten an event, event by event.

    The plain family's are the engine's own group, as stage 2 draws them. A structured baseline
    is a null window scaled by a year term and bursts of its own.
    """
    geometry = plan.geometry
    if family == "plain":
        return tree.baselines(geometry, duration, seed_seq, with_triples=with_triples)
    m, per = geometry.m_events, geometry.n_baseline_per_event
    features, triples = [], []
    for child in seed_seq.spawn(per):
        draws, structure = child.spawn(2)
        sums = np.ascontiguousarray(
            _generate_window_trial_sums(
                injection=EVENT_SET_INJECTION,
                magnitude=0.0,
                n_paths=m,
                T_seconds=duration,
                n_eggs_per_window=N_EGGS,
                seed_seq=draws,
            ).transpose(1, 0, 2)
        )
        rng = np.random.default_rng(structure)
        multiplier = np.stack(
            [
                (1.0 + A_W * float(rng.standard_normal()))
                * np.where(burst_mask(0, duration, duration, rng), 1.0 + BURST_EXCESS, 1.0)
                for _ in range(m)
            ]
        )
        f, t = tree.window_features(
            period.scaled(sums, multiplier), geometry, with_triples=with_triples
        )
        features.append(f)
        triples.append(t)
    # Event i's baselines are rows i·per to (i + 1)·per − 1, as the central gate reads them.
    y = np.stack(features, axis=1).reshape(m * per, -1)
    if not with_triples:
        return y, None
    return y, np.stack([t for t in triples if t is not None], axis=1).reshape(m * per, -1)


def schedule_stats(
    plan: stage2.Plan,
    draw: Callable[[int, int], F32],
    *,
    offset: int = 0,
    duration: int = TILE,
    with_triples: bool = False,
    drop_egg: int | None = None,
) -> stage2.ScheduleStats:
    """Return, for every schedule, its tiles' feature sum, its squares by group, and its mean.

    Stage 2's, with the squares kept for each of ``parity.group_order``'s ten groups. The sums
    and means stay in the registered column order, which Test C and the locus read.
    """
    dim = SLICES[-1][1]
    n = len(plan.schedules)
    sums = np.zeros((n, dim))
    squares = np.zeros((n, len(SLICES)))
    triples: list[F64] = []
    for e, schedule in enumerate(plan.schedules):
        rows, tris = [], []
        for k, block in enumerate(schedule.blocks):
            windows = stage2.tile_windows(draw(e, k), block.tiles, offset, duration)
            if drop_egg is not None:
                windows = np.ascontiguousarray(np.delete(windows, drop_egg, axis=2))
            features, tri = tree.window_features(windows, plan.geometry, with_triples=with_triples)
            rows.append(features)
            if tri is not None:
                tris.append(tri)
        if tris:
            triples.append(np.concatenate(tris))
        stacked = np.concatenate(rows)
        sums[e] = stacked.sum(axis=0)
        squares[e] = period.level_squares(stacked[:, ORDER], SLICES)
    tiles = np.asarray([s.n_tiles for s in plan.schedules], dtype=np.float64)
    return stage2.ScheduleStats(sums, squares, sums / tiles[:, None], triples)


# ---------------------------------------------------------------------------
# The period rule's readings
# ---------------------------------------------------------------------------


def period_groups(
    events: stage2.ScheduleStats,
    shadows: Sequence[stage2.ScheduleStats],
    plan: stage2.Plan,
    *,
    seed: int,
    keep: npt.NDArray[np.bool_] | None = None,
    n_perm: int | None = None,
) -> tuple[F64, F64 | None]:
    """Return the period statistic's observed groups and, with ``n_perm``, its permuted groups."""
    stack = np.stack([events.sums, *(s.sums for s in shadows)], axis=1)[:, :, ORDER]
    stack_sq = np.stack([events.squares, *(s.squares for s in shadows)], axis=1)
    tiles = np.asarray([s.n_tiles for s in plan.schedules], dtype=np.int64)
    if keep is not None:
        stack, stack_sq, tiles = stack[keep], stack_sq[keep], tiles[keep]
    weights = np.asarray(tiles, dtype=np.float64) ** POWER
    observed = period.block_statistics(
        stack, stack_sq, tiles, weights, SLICES, np.zeros((1, stack.shape[0]), dtype=np.int64)
    )[0]
    if n_perm is None:
        return observed, None
    choices = period.draw_choices(stack.shape[0], stack.shape[1], n_perm, seed)
    return observed, period.block_statistics(stack, stack_sq, tiles, weights, SLICES, choices)


def period_reading(observed: F64, permuted: F64) -> dict[str, Any]:
    """Return the period rule's Test A by part and its Test B, from its group statistics.

    The parts are ``parity.read_parity``'s. Test B's family-wise p is stage 2's, over the five
    levels, each a level's two groups added.
    """
    out = parity.read_parity(observed, permuted)
    _, adjusted = level_permutation_p_values(
        observed[0::2] + observed[1::2], permuted[:, 0::2] + permuted[:, 1::2]
    )
    out["test_b_p"] = float(min(adjusted.values()))
    return out


def part_statistics(observed: F64) -> dict[str, float]:
    """Return the whole's and each half's statistic at c from unweighted group statistics."""
    weighted = np.asarray(observed, dtype=np.float64) * np.repeat(
        _c_weights(C_PHI, len(SLICES) // 2), 2
    )
    out = {"whole": float(weighted.sum())}
    for i, half in enumerate(HALVES):
        out[half] = float(weighted[i::2].sum())
    return out


def period_gate(
    plan: stage2.Plan,
    events: stage2.ScheduleStats,
    shadows: Sequence[stage2.ScheduleStats],
    without_egg: Sequence[stage2.ScheduleStats],
    *,
    floors: Mapping[str, float],
    rng: np.random.Generator,
) -> dict[str, GenuinenessReport]:
    """Run production's §6.8.6 gate on each part of the period statistic, over one roster.

    Stage 2's subsets (each egg, each calendar year, the leverage decile, the count and integrity
    tertiles, the sliver), drawn once; a part's effect sizes are its statistic without each subset,
    read against ``floors[part]``.
    """
    n = len(plan.schedules)

    def parts(
        stats: stage2.ScheduleStats = events, keep: npt.NDArray[np.bool_] | None = None
    ) -> dict[str, float]:
        return part_statistics(period_groups(stats, shadows, plan, seed=0, keep=keep)[0])

    rows: list[tuple[SubsetFamily, str, float, dict[str, float]]] = []

    def add(family: SubsetFamily, name: str, ids: I64) -> None:
        keep = np.ones(n, dtype=bool)
        keep[ids] = False
        rows.append((family, name, float(ids.size / n), parts(keep=keep)))

    egg_names = [f"egg-{egg}" for egg in range(N_EGGS)]
    for name, stats in zip(egg_names, without_egg, strict=True):
        rows.append((SubsetFamily.SINGLE_EGG, name, 1.0 / N_EGGS, parts(stats)))
    years = np.asarray([s.year for s in plan.schedules], dtype=np.int64)
    year_names = [f"year-{int(y)}" for y in np.unique(years)]
    for year, name in zip(np.unique(years), year_names, strict=True):
        add(SubsetFamily.CALENDAR_YEAR, name, np.flatnonzero(years == year))
    depth = plan.geometry.depth
    xs = np.asarray(scale_levels(events.means, C_PHI, d=4, depth=depth))
    ys = np.asarray(
        scale_levels(np.concatenate([s.means for s in shadows]), C_PHI, d=4, depth=depth)
    )
    order = np.arange(n * len(shadows)).reshape(len(shadows), n).T.ravel()
    add(SubsetFamily.LEVERAGE_DECILE, "leverage-decile", leverage_decile(xs, ys[order]))
    for i, ids in enumerate(np.array_split(np.arange(n, dtype=np.int64), N_TERTILES), 1):
        add(SubsetFamily.COUNT_TERTILE, f"count-tertile-{i}", ids)
    tertiles, sliver = integrity_subsets(rng.random((n, N_INTEGRITY_METRICS)))
    for i, ids in enumerate(tertiles, 1):
        add(SubsetFamily.INTEGRITY_TERTILE, f"integrity-tertile-{i}", ids)
    add(SubsetFamily.INTEGRITY_SLIVER, "integrity-sliver", sliver)
    full = parts()
    return {
        part: genuineness_gate(
            tuple(SubsetResult(family, name, share, es[part]) for family, name, share, es in rows),
            es_full=full[part],
            es_floor=floors[part],
            eggs=egg_names,
            years=year_names,
        )
        for part in PARTS
    }


# ---------------------------------------------------------------------------
# One set
# ---------------------------------------------------------------------------


class Source(Protocol):
    """Where :func:`run_set` reads its seconds and its seeds: a set's draws.

    :class:`TreeSource`, the default, is this driver's own: fresh blocks from :func:`block_stream`
    and fresh baselines from :func:`baselines`, seeded by the set. Another source may read the same
    blocks from elsewhere (the joint Outcome-1 run reads them from one archive a replicate,
    ``scripts/study1_outcome1_joint.py``); :func:`run_set` reads every second and seed through it.
    """

    #: The schedules the period rule reads, as indices into ``plan.schedules``; ``None`` is all.
    period_events: tuple[int, ...] | None

    def index(self, name: str) -> int:
        """Return a cell's index, which keys its draws and seeds."""
        ...

    def seq(self, *parts: int) -> np.random.SeedSequence:
        """Return the seed sequence of one of the set's tests."""
        ...

    def event(self, cell: int, e: int, k: int) -> F32:
        """Return schedule ``e``'s block ``k`` in a cell, with its margins."""
        ...

    def shadow(self, j: int, e: int, k: int) -> F32:
        """Return shadow ``j`` of schedule ``e``'s block ``k``, with its margins."""
        ...

    def baselines(
        self,
        offset: int,
        duration: int,
        seed_seq: np.random.SeedSequence,
        *,
        with_triples: bool,
    ) -> tuple[F64, F64 | None]:
        """Return the central rule's baselines, each moved by ``offset`` and ``duration`` long.

        Ten an event, event by event: event i's are rows 10·i to 10·i + 9.
        """
        ...


class TreeSource:
    """The driver's own draws for set ``s`` of a family, as :func:`run_set` read them before the seam."""

    period_events: tuple[int, ...] | None = None

    def __init__(self, plan: stage2.Plan, family: str, s: int) -> None:
        self.plan, self.family, self.s = plan, family, s
        self._key = (STAGES[plan.stage], FAMILIES.index(family), s)

    def index(self, name: str) -> int:
        """Return the cell's place among its stage's cells."""
        return cell_index(self.plan.stage, name)

    def seq(self, *parts: int) -> np.random.SeedSequence:
        """Return ``SeedSequence([SEED, stage, family, set, *parts])``."""
        return _seq(*self._key, *parts)

    def event(self, cell: int, e: int, k: int) -> F32:
        """Draw the block fresh, by :func:`block_stream`."""
        return block_stream(self.plan, self.family, self.s, "event", cell, e, k)

    def shadow(self, j: int, e: int, k: int) -> F32:
        """Draw the shadow fresh, by :func:`block_stream`."""
        return block_stream(self.plan, self.family, self.s, "shadow", 0, e, k, j)

    def baselines(
        self,
        offset: int,
        duration: int,
        seed_seq: np.random.SeedSequence,
        *,
        with_triples: bool,
    ) -> tuple[F64, F64 | None]:
        """Draw fresh baselines of ``duration`` seconds; a fresh draw has no place to move from."""
        return baselines(self.plan, self.family, duration, seed_seq, with_triples=with_triples)


def run_set(
    plan: stage2.Plan, family: str, s: int, *, source: Source | None = None
) -> dict[str, Any]:
    """Run one set of a family: every cell it holds, both rules, and what follows a rejection.

    ``source`` gives every second and seed the set reads; by default :class:`TreeSource`, this
    driver's own draws. Its ``period_events``, where set, are the schedules the period rule reads
    (production leaves an event without five admissible shadows out of the rule); the central rule
    reads them all.
    """
    src: Source = TreeSource(plan, family, s) if source is None else source
    geometry = plan.geometry
    depth = geometry.depth
    clock = time.process_time()
    seconds: dict[str, float] = {}

    def lap(key: str) -> None:
        nonlocal clock
        now = time.process_time()
        seconds[key] = seconds.get(key, 0.0) + now - clock
        clock = now

    def int_seed(*parts: int) -> int:
        return int(src.seq(*parts).generate_state(1, dtype=np.uint32)[0])

    # The period rule's schedules, and each one's index among the plan's.
    rows = tuple(range(len(plan.schedules))) if src.period_events is None else src.period_events
    pplan = (
        plan
        if src.period_events is None
        else replace(
            plan,
            schedules=tuple(plan.schedules[e] for e in rows),
            extents=tuple(plan.extents[e] for e in rows),
        )
    )
    y_c, y_c_tri = src.baselines(0, TILE, src.seq(3), with_triples=True)
    assert y_c_tri is not None
    lap("central_baselines")

    def shadow_draw(j: int) -> Callable[[int, int], F32]:
        def draw_shadow(e: int, k: int) -> F32:
            return src.shadow(j, rows[e], k)

        return draw_shadow

    shadows = [schedule_stats(pplan, shadow_draw(j), with_triples=True) for j in range(SHADOWS)]
    lap("shadows")
    labels = stage2.perturbations()
    moved_baselines: dict[str, F64] = {}
    moved_shadows: dict[str, list[stage2.ScheduleStats]] = {}

    def baselines_moved(label: str) -> F64:
        if label not in moved_baselines:
            offset, duration = labels[label]
            moved_baselines[label] = src.baselines(
                offset,
                duration,
                src.seq(4, list(labels).index(label)),
                with_triples=False,
            )[0]
        return moved_baselines[label]

    def shadows_moved(label: str) -> list[stage2.ScheduleStats]:
        if label not in moved_shadows:
            offset, duration = labels[label]
            moved_shadows[label] = [
                schedule_stats(pplan, shadow_draw(j), offset=offset, duration=duration)
                for j in range(SHADOWS)
            ]
        return moved_shadows[label]

    cells: dict[str, Any] = {}
    for name in plan.sets[s]:
        ci = src.index(name)

        def draw(e: int, k: int, ci: int = ci) -> F32:
            return src.event(ci, e, k)

        def pdraw(e: int, k: int, ci: int = ci) -> F32:
            return src.event(ci, rows[e], k)

        events = schedule_stats(pplan, pdraw, with_triples=True)
        x_c, x_c_tri, _ = stage2.central_stats(plan, draw, with_triples=True)
        assert x_c_tri is not None
        lap("events")
        central = stage2.central_a_b(x_c, y_c, plan, int_seed(5, ci, 0))
        obs, perm = period_groups(
            events, shadows, pplan, seed=int_seed(5, ci, 1), n_perm=geometry.B
        )
        assert perm is not None
        per = period_reading(obs, perm)
        central["phase5"] = stage2.central_phase5(x_c_tri, y_c_tri, plan, int_seed(5, ci, 2))
        per["phase5"] = stage2.period_phase5(events, shadows, pplan, int_seed(5, ci, 3))
        lap("tests")
        central["test_c_auc"] = float(
            run_test_c_on_features(
                x_c, y_c, depth=depth, seed=int_seed(7, ci, 0)
            ).full_signature_auc
        )
        xp, yp, groups = stage2.schedule_rows(events, shadows)
        per["test_c_auc"] = float(
            run_test_c_on_features(
                xp,
                yp,
                depth=depth,
                seed=int_seed(7, ci, 1),
                groups=(np.arange(xp.shape[0]), groups),
            ).full_signature_auc
        )
        lap("test_c")
        row: dict[str, Any] = {"central": central, "period": per}
        if plan.stage == "floors":
            cells[name] = row
            continue
        p_c = float(central["p"])
        by_reading = {
            "whole": float(per["p"]["whole"]),
            "pair": parity.pair(float(per["p"]["even"]), float(per["p"]["odd"])),
        }
        # The period rule carries a reading's rejection where its p there is the smaller.
        carries = {r: period.combined(p_c, p) < ALPHA and p < p_c for r, p in by_reading.items()}
        moves_period = any(period.combined(p_c, p) < ALPHA for p in by_reading.values())
        row |= {"test_d": None, "gate": {}, "locus": {}}
        if p_c < ALPHA or moves_period:
            row["test_d"] = {}
            for label, (offset, duration) in labels.items():
                x_d, _, _ = stage2.central_stats(plan, draw, offset=offset, duration=duration)
                moved: dict[str, Any] = {
                    "central": stage2.central_a_b(
                        x_d, baselines_moved(label), plan, int_seed(8, ci, 0)
                    )["p"],
                    "period": None,
                }
                if moves_period:
                    ev_d = schedule_stats(pplan, pdraw, offset=offset, duration=duration)
                    o, pm = period_groups(
                        ev_d,
                        shadows_moved(label),
                        pplan,
                        seed=int_seed(8, ci, 1),
                        n_perm=geometry.B,
                    )
                    assert pm is not None
                    at = parity.read_parity(o, pm)["p"]
                    moved["period"] = {part: float(at[part]) for part in PARTS}
                row["test_d"][label] = moved
            lap("test_d")
        years = [schedule.year for schedule in plan.schedules]
        if p_c < ALPHA:
            _, _, sums = stage2.central_stats(plan, draw)
            report = tree.gate(
                x_c,
                y_c,
                sums,
                years=years,
                geometry=geometry,
                rng=np.random.default_rng(src.seq(6, ci, 0)),
                floor=CENTRAL_FLOORS["test_a"],
            )
            row["gate"]["central"] = stage2.gate_row(report)
            row["locus"]["central"] = stage2.locus_row(x_c, y_c, plan, int_seed(9, ci, 0), TILE)
            lap("gate_central")
        if any(carries.values()):
            without = [schedule_stats(pplan, pdraw, drop_egg=egg) for egg in range(N_EGGS)]
            reports = period_gate(
                pplan,
                events,
                shadows,
                without,
                floors={
                    "whole": STAGE_2A_FLOORS["test_a"],
                    "even": plan.floors["test_a_even"],
                    "odd": plan.floors["test_a_odd"],
                },
                rng=np.random.default_rng(src.seq(6, ci, 1)),
            )
            row["gate"]["period"] = {part: stage2.gate_row(r) for part, r in reports.items()}
            row["locus"]["period"] = stage2.locus_row(xp, yp, pplan, int_seed(9, ci, 1), TILE)
            lap("gate_period")
        cells[name] = row
    return {"family": family, "set": s, "cells": cells, "seconds": seconds}


# ---------------------------------------------------------------------------
# The plan and its tasks
# ---------------------------------------------------------------------------


def set_cells(stage: str, family: str, n_null: int, n_effect: int) -> tuple[tuple[str, ...], ...]:
    """Return each set's cells for one family: every cell in the first ``n_effect``, the null after.

    A ``floors`` plan holds both floor cells in every set.
    """
    names = tuple(cell[0] for cell in cells_of(stage) if cell[1] == family)
    if stage == "floors":
        return tuple(names for _ in range(n_null))
    return tuple(names if s < n_effect else (NULL_CELL[family],) for s in range(n_null))


def plan_json(
    stage: str,
    calendar_path: Path,
    *,
    floors: Mapping[str, float],
    replicates: Mapping[str, tuple[int, int]],
) -> dict[str, Any]:
    """Return a plan's record, from the calendar, as JSON reads it.

    ``replicates`` gives each family its sets and how many of the first hold its effect cells; a
    family left out has none.

    Raises
    ------
    ValueError
        If a tree plan lacks one of the period floors, or a family has no cell at the stage.
    """
    if stage == "tree" and set(floors) != set(FLOOR_KEYS):
        raise ValueError(f"a tree plan reads the floors {FLOOR_KEYS}; got {sorted(floors)}")
    calendar = load_main_set_calendar(calendar_path)
    schedules = period.schedules(calendar)
    geometry = tree.Geometry(m_events=len(schedules), n_eggs=N_EGGS)
    sets = {}
    for family, (n_null, n_effect) in replicates.items():
        if not any(cell[1] == family for cell in cells_of(stage)):
            raise ValueError(f"stage {stage!r} has no cell in the family {family!r}")
        sets[family] = [list(cells) for cells in set_cells(stage, family, n_null, n_effect)]
    record = {
        "stage": stage,
        "seed": SEED,
        "calendar_sha256": hashlib.sha256(calendar_path.read_bytes()).hexdigest(),
        "floors": dict(floors),
        "stage_2a_floors": dict(STAGE_2A_FLOORS),
        "central_floors": dict(CENTRAL_FLOORS),
        "floor_multiples": {"spread": FLOOR_MULTIPLE, "push": PUSH_FLOOR_MULTIPLE},
        "cells": [list(cell) for cell in cells_of(stage)],
        "geometry": asdict(geometry),
        "schedules": [asdict(x) for x in schedules],
        "extents": [[list(e) for e in event] for event in stage2.extents(calendar)],
        "sets": sets,
    }
    normalised: dict[str, Any] = json.loads(json.dumps(record))
    return normalised


def read_plan(raw: Mapping[str, Any]) -> dict[str, stage2.Plan]:
    """Read a plan's record: one plan a family, each with that family's sets.

    Raises
    ------
    ValueError
        If it is not this driver's, at this seed and with these cells and floors.
    """
    try:
        stage = str(raw["stage"])
        if raw["seed"] != SEED or stage not in STAGES:
            raise ValueError("the plan was not written by this driver at this seed")
        if [tuple(cell) for cell in raw["cells"]] != [tuple(cell) for cell in cells_of(stage)]:
            raise ValueError("the plan's cells are not this driver's")
        if (
            raw["stage_2a_floors"] != dict(STAGE_2A_FLOORS)
            or raw["central_floors"] != dict(CENTRAL_FLOORS)
            or raw["floor_multiples"] != {"spread": FLOOR_MULTIPLE, "push": PUSH_FLOOR_MULTIPLE}
        ):
            raise ValueError("the plan's fixed floors or floor multiples are not this driver's")
        floors = {str(k): float(v) for k, v in raw["floors"].items()}
        if stage == "tree" and set(floors) != set(FLOOR_KEYS):
            raise ValueError(f"a tree plan reads the floors {FLOOR_KEYS}")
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
        geometry = tree.Geometry(**raw["geometry"])
        sets = {
            str(family): tuple(tuple(str(c) for c in cells) for cells in rows)
            for family, rows in raw["sets"].items()
        }
    except (KeyError, TypeError, IndexError) as malformed:
        raise ValueError(f"not a plan of this driver: {malformed!r}") from malformed
    if len(spans) != len(schedules) or any(
        len(sp) != len(sc.blocks) for sp, sc in zip(spans, schedules, strict=True)
    ):
        raise ValueError("the plan's extents do not match its schedules")
    if not sets or not set(sets) <= set(FAMILIES) or any(not rows for rows in sets.values()):
        raise ValueError(f"the plan's families {sorted(sets)} are not this driver's")
    for family, rows in sets.items():
        allowed = {cell[0] for cell in cells_of(stage) if cell[1] == family}
        if any(not cells or not set(cells) <= allowed for cells in rows):
            raise ValueError(f"a set of the family {family!r} holds a cell that is not its own")
    return {
        family: stage2.Plan(
            stage=stage,
            schedules=schedules,
            extents=spans,
            sets=rows,
            floors=floors,
            geometry=geometry,
        )
        for family, rows in sets.items()
    }


def digest(raw: Mapping[str, Any]) -> str:
    """Return the sha256 a record names its plan by."""
    return hashlib.sha256(json.dumps(raw, sort_keys=True).encode("utf-8")).hexdigest()


def task_table(plans: Mapping[str, stage2.Plan]) -> list[tuple[str, int]]:
    """Return the tasks, one set a task, ordered by set and then by family."""
    table = [
        (family, s)
        for family in FAMILIES
        if family in plans
        for s in range(len(plans[family].sets))
    ]
    return sorted(table, key=lambda task: (task[1], FAMILIES.index(task[0])))


def task_name(task: tuple[str, int]) -> str:
    """Return a task's record stem."""
    return f"{task[0]}_s{task[1]:05d}"


# ---------------------------------------------------------------------------
# Reading the records
# ---------------------------------------------------------------------------


def period_p(period_row: Row, reading: str) -> float:
    """Return the period rule's Test A p under a reading: its pair, or its whole."""
    p = period_row["p"]
    if reading == CANDIDATE:
        return parity.pair(float(p["even"]), float(p["odd"]))
    return float(p["whole"])


def carrying_part(period_row: Row, reading: str) -> str:
    """Return the part of the period statistic a reading reads: the half with the smaller p."""
    if reading != CANDIDATE:
        return "whole"
    p = period_row["p"]
    return "even" if float(p["even"]) <= float(p["odd"]) else "odd"


def period_floors(floors: Mapping[str, float], reading: str, part: str) -> dict[str, float]:
    """Return the period readings' floors under a reading: Test A's, Test C's and Phase 5's."""
    if reading != CANDIDATE:
        return dict(STAGE_2A_FLOORS)
    return {
        "test_a": floors[f"test_a_{part}"],
        "test_c": floors["test_c"],
        "phase5": floors["phase5"],
    }


def moved_p(values: Row, carrier: str, reading: str) -> float | None:
    """Return the p Test D reads at one perturbation under a reading, or ``None`` if not recorded.

    ``central`` reads the central rule's; ``stage2b`` twice the smaller of the two rules' whole p;
    ``whole_d`` and the candidate the carrying rule's own, the period rule's being its whole p or
    its pair.
    """
    central = float(values["central"])
    if reading == "central" or (reading != "stage2b" and carrier == "central"):
        return central
    at = values["period"]
    if at is None:
        return None
    if reading == "stage2b":
        return period.combined(central, float(at["whole"]))
    if reading == "whole_d":
        return float(at["whole"])
    return parity.pair(float(at["even"]), float(at["odd"]))


def classify(
    row: Row,
    pools: Mapping[str, Sequence[float]],
    floors: Mapping[str, float],
    *,
    reading: str,
    own: int | None = None,
) -> dict[str, Any]:
    """Return one cell's §7.2 verdict and §7.4 outcomes under one of :data:`READINGS`.

    ``pools`` holds the family's null cell's Test C AUCs by rule and ``own`` a null row's place in
    them, left out of its pool; ``floors`` the plan's period floors.

    Raises
    ------
    ValueError
        If the reading is not one of the four, or Test A rejects and a Test D value it reads is
        not in the record.
    """
    if reading not in READINGS:
        raise ValueError(f"unknown reading {reading!r}")
    central, per = row["central"], row["period"]

    def auc_p(which: str) -> float:
        pool = [a for i, a in enumerate(pools[which]) if i != own]
        return tree.auc_p(float(row[which]["test_c_auc"]), pool)

    part = carrying_part(per, reading)
    at_period = period_floors(floors, reading, part)
    thresholds = {"central": dict(CENTRAL_FLOORS), "period": at_period}
    if reading == "central":
        p_a, carrier = float(central["p"]), "central"
        p_c, c_from = auc_p("central"), "central"
        p_5, p5_from = float(central["phase5"]["p"]), "central"
    else:
        p_period = period_p(per, reading)
        p_a = period.combined(float(central["p"]), p_period)
        carrier = "central" if float(central["p"]) <= p_period else "period"
        pcs = {w: auc_p(w) for w in RULES}
        c_from = min(pcs, key=lambda w: pcs[w])
        p_c = period.combined(pcs["central"], pcs["period"])
        p5s = {w: float(row[w]["phase5"]["p"]) for w in RULES}
        p5_from = min(p5s, key=lambda w: p5s[w])
        p_5 = period.combined(p5s["central"], p5s["period"])
    statistic = (
        float(central["statistic"]) if carrier == "central" else float(per["statistic"][part])
    )
    above = statistic > thresholds[carrier]["test_a"]
    zone_a = zone_of(p_a, effect_exceeds_threshold=above, effect_ci_excludes_null=False)
    zone_b = zone_of(
        float(row[carrier]["test_b_p"]),
        effect_exceeds_threshold=above,
        effect_ci_excludes_null=False,
    )
    zone_c = zone_of(
        p_c,
        effect_exceeds_threshold=float(row[c_from]["test_c_auc"]) > thresholds[c_from]["test_c"],
        effect_ci_excludes_null=False,
    )
    rejects = p_a < ALPHA
    robust = True
    if rejects:
        moved = (
            None
            if row["test_d"] is None
            else [moved_p(v, carrier, reading) for v in row["test_d"].values()]
        )
        if moved is None or any(m is None for m in moved):
            raise ValueError("Test D was not run where Test A rejects")
        robust = all(m is not None and m < ALPHA for m in moved)
    verdict = combined_verdict(zone_a, zone_b, zone_c, window_robust=robust)
    name = verdict.value if verdict in tree.REJECTIONS else tree.NO_REJECTION
    outcomes: dict[str, str | None] = {"enriched": None, "not_enriched": None}
    if name != tree.NO_REJECTION:
        phase5 = read_phase5(
            p_5,
            float(row[p5_from]["phase5"]["statistic"]),
            effect_floor=thresholds[p5_from]["phase5"],
            effect_ci_excludes_null=False,
        ).resolution
        gate = row["gate"]["central"] if carrier == "central" else row["gate"]["period"][part]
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
        "part": part if carrier == "period" else None,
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


def read_records(
    records: Path, raw_plan: Mapping[str, Any]
) -> tuple[dict[str, list[Row]], str, float]:
    """Return each family's sets in order, the one commit they name, and peak memory.

    Raises
    ------
    ValueError
        If a task has no record, a record is off the table, was written under another plan or
        holds another set or other cells, or the records name more than one commit.
    """
    plans = read_plan(raw_plan)
    table = task_table(plans)
    names = {task_name(task) for task in table}
    missing = [task_name(t) for t in table if not (records / f"{task_name(t)}.json").exists()]
    if missing:
        raise ValueError(f"{len(missing)} of {len(table)} tasks have no record: {missing[:5]}")
    strays = sorted(p.stem for p in records.glob("*.json") if p.stem not in names)
    if strays:
        raise ValueError(f"records off the task table: {strays[:5]}")
    plan_digest = digest(raw_plan)
    rows: dict[str, list[Row]] = {family: [] for family in plans}
    commits = set()
    peak = 0.0
    for family, s in sorted(table):
        doc = json.loads((records / f"{task_name((family, s))}.json").read_text(encoding="utf-8"))
        row = doc.get("set")
        if doc.get("plan_sha256") != plan_digest:
            raise ValueError(f"{task_name((family, s))} was written under another plan")
        if (
            not isinstance(row, dict)
            or row.get("family") != family
            or row.get("set") != s
            or tuple(row.get("cells") or {}) != plans[family].sets[s]
        ):
            raise ValueError(f"{task_name((family, s))} does not hold its own set")
        rows[family].append(row)
        provenance = doc.get("provenance") or {}
        commits.add(provenance.get("git_head"))
        peak = max(peak, float(provenance.get("peak_rss_self_gb") or 0.0))
    if len(commits) != 1 or None in commits:
        raise ValueError(f"the records name commits {sorted(map(str, commits))}, not one")
    return rows, str(commits.pop()), peak


def compose_floors(rows: Sequence[Row]) -> dict[str, Any]:
    """Return the period floors, and the pair's rate at each of the two points they are read at."""
    spread = [row["cells"]["spread_floor"] for row in rows]
    push = [row["cells"]["push_floor"] for row in rows]

    def power(cells: Sequence[Row]) -> dict[str, Any]:
        return _rate(sum(period_p(c["period"], CANDIDATE) < ALPHA for c in cells), len(cells))

    def median(cells: Sequence[Row], part: str) -> float:
        return float(statistics.median(float(c["period"]["statistic"][part]) for c in cells))

    return {
        "floors": {
            "test_a_even": median(spread, "even"),
            "test_a_odd": median(push, "odd"),
            "test_c": float(statistics.median(float(c["period"]["test_c_auc"]) for c in spread)),
            "phase5": float(
                statistics.median(float(c["period"]["phase5"]["statistic"]) for c in spread)
            ),
        },
        "pair_power_at_floor": {"spread_floor": power(spread), "push_floor": power(push)},
        "carried_by": {
            name: {
                half: sum(carrying_part(c["period"], CANDIDATE) == half for c in cells)
                for half in HALVES
            }
            for name, cells in (("spread_floor", spread), ("push_floor", push))
        },
        "median_statistic": {
            name: {part: median(cells, part) for part in PARTS}
            for name, cells in (("spread_floor", spread), ("push_floor", push))
        },
    }


def compose_tree(rows: Mapping[str, Sequence[Row]], floors: Mapping[str, float]) -> dict[str, Any]:
    """Return every cell's verdicts and outcomes under the four readings, and the lines."""
    cells: dict[str, Any] = {}
    paired: dict[str, Any] = {}
    for family, sets in rows.items():
        null = NULL_CELL[family]
        pools = {w: [float(r["cells"][null][w]["test_c_auc"]) for r in sets] for w in RULES}
        names = [cell[0] for cell in TREE_CELLS if cell[1] == family]
        for name in names:
            held = [r["cells"][name] for r in sets if name in r["cells"]]
            if not held:
                continue
            classes = {
                reading: [
                    classify(c, pools, floors, reading=reading, own=i if name == null else None)
                    for i, c in enumerate(held)
                ]
                for reading in READINGS
            }
            n = len(held)
            reads: dict[str, Any] = {}
            for reading, out in classes.items():
                verdicts: dict[str, int] = {}
                outcomes: dict[str, dict[str, int]] = {"enriched": {}, "not_enriched": {}}
                for c in out:
                    verdicts[c["verdict"]] = verdicts.get(c["verdict"], 0) + 1
                    for key in outcomes:
                        o = c["outcomes"][key] or "none"
                        outcomes[key][o] = outcomes[key].get(o, 0) + 1
                reads[reading] = {
                    "positive": _rate(sum(c["verdict"] in POSITIVE for c in out), n),
                    "rejects": _rate(sum(c["rejects"] for c in out), n),
                    "verdicts": verdicts,
                    "outcomes": outcomes,
                    "carriers": {w: sum(c["carrier"] == w for c in out) for w in RULES},
                    "parts": {h: sum(c["part"] == h for c in out) for h in PARTS},
                    "robust_of_rejections": _rate(
                        sum(bool(c["robust"]) for c in out if c["rejects"]),
                        sum(c["rejects"] for c in out),
                    ),
                }
            cells[name] = reads
            paired[name] = {}
            for other in READINGS:
                if other == CANDIDATE:
                    continue
                was = [c["verdict"] in POSITIVE for c in classes[other]]
                now = [c["verdict"] in POSITIVE for c in classes[CANDIDATE]]
                paired[name][other] = {
                    "lost": sum(a and not b for a, b in zip(was, now, strict=True)),
                    "gained": sum(b and not a for a, b in zip(was, now, strict=True)),
                    "n": n,
                }
    return {"cells": cells, "paired": paired, "lines": lines(cells, paired)}


def lines(cells: Mapping[str, Any], paired: Mapping[str, Any]) -> dict[str, Any]:
    """Return the four lines' readings on the candidate, each with whether it held.

    A line whose cell the records do not hold is ``None``.
    """
    out: dict[str, Any] = {"level": {}, "spread": None, "window": None, "direction": None}
    for name in NULL_CELL.values():
        if name in cells:
            rate = cells[name][CANDIDATE]["positive"]
            tail = stage2.upper_tail(rate["count"], rate["n"])
            out["level"][name] = {**rate, "upper_tail": tail, "held": tail >= TAIL_FLOOR}
    if "spread_1" in cells:
        rate = cells["spread_1"][CANDIDATE]["positive"]
        out["spread"] = {**rate, "needed": SPREAD_LINE, "held": rate["rate"] >= SPREAD_LINE}
    if "window_1" in paired:
        lost = paired["window_1"]["central"]
        share = Fraction(int(lost["lost"]), int(lost["n"]))
        out["window"] = {
            **lost,
            "allowed": WINDOW_SLACK,
            "held": share <= Fraction(WINDOW_SLACK).limit_denominator(1_000),
        }
    if "push_spread" in cells:
        new = cells["push_spread"][CANDIDATE]["positive"]
        old = cells["push_spread"]["whole_d"]["positive"]
        below = Fraction(int(old["count"]) - int(new["count"]), int(old["n"]))
        out["direction"] = {
            CANDIDATE: new,
            "whole_d": old,
            "below_by": float(below),
            "allowed": DIRECTION_SLACK,
            "held": below <= Fraction(DIRECTION_SLACK).limit_denominator(1_000),
        }
    return out


def compose(records: Path, raw_plan: Mapping[str, Any]) -> dict[str, Any]:
    """Compose the records: the floors (stage ``floors``) or the cells and the lines (``tree``).

    Raises
    ------
    ValueError
        If the records are incomplete (:func:`read_records`).
    """
    rows, commit, peak = read_records(records, raw_plan)
    stage = str(raw_plan["stage"])
    body = (
        compose_floors(rows["plain"])
        if stage == "floors"
        else compose_tree(rows, {str(k): float(v) for k, v in raw_plan["floors"].items()})
    )
    seconds: dict[str, dict[str, list[float]]] = {}
    for family, sets in rows.items():
        for row in sets:
            for key, value in row["seconds"].items():
                seconds.setdefault(family, {}).setdefault(key, []).append(float(value))
    return {
        "stage": stage,
        "commit": commit,
        "plan_sha256": digest(raw_plan),
        "seed": raw_plan["seed"],
        "sets": {family: len(sets) for family, sets in rows.items()},
        "peak_rss_gb": peak,
        **body,
        "core_hours": {
            family: {
                "total": float(sum(sum(v) for v in parts.values()) / 3600.0),
                "by_step": {key: float(sum(v) / 3600.0) for key, v in sorted(parts.items())},
            }
            for family, parts in sorted(seconds.items())
        },
    }


# ---------------------------------------------------------------------------
# The command line
# ---------------------------------------------------------------------------


def main() -> int:
    """Write the plan, count its tasks, run one, or compose the records."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    p = steps.add_parser("plan")
    p.add_argument("--calendar", type=Path, required=True)
    p.add_argument("--stage", choices=sorted(STAGES), required=True)
    p.add_argument("--floors", type=Path, default=None, help="the floors stage's composed result")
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
        if args.out.exists():
            sys.exit(f"refused: {args.out} already exists")
        if args.pilot is not None and args.pilot < 1:
            sys.exit("refused: a pilot needs at least one set a family")
        if args.stage == "tree":
            if args.floors is None:
                sys.exit("refused: the tree stage reads its period floors from the floors stage")
            composed = json.loads(args.floors.read_text(encoding="utf-8"))
            if composed.get("stage") != "floors" or composed.get("seed") != SEED:
                sys.exit("refused: --floors is not this driver's floors stage")
            floors = composed["floors"]
            replicates = dict(TREE_REPLICATES)
        else:
            floors = {}
            replicates = {"plain": (FLOOR_REPLICATES, FLOOR_REPLICATES)}
        if args.pilot is not None:
            replicates = dict.fromkeys(replicates, (args.pilot, args.pilot))
        try:
            raw = plan_json(args.stage, args.calendar, floors=floors, replicates=replicates)
            n_tasks = len(task_table(read_plan(raw)))
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        write_exclusive(args.out, json.dumps(raw).encode("utf-8"))
        print(f"{n_tasks} tasks, plan {digest(raw)} -> {args.out}")
        return 0

    raw = json.loads(args.plan.read_text(encoding="utf-8"))
    try:
        plans = read_plan(raw)
    except ValueError as refused:
        sys.exit(f"refused: {refused}")
    table = task_table(plans)
    if args.step == "count":
        print(len(table))
        return 0
    if args.step == "compose":
        if args.out.exists():
            sys.exit(f"refused before reading: {args.out} already exists")
        try:
            doc = compose(args.records, raw)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        write_exclusive(args.out, json.dumps(doc, indent=1).encode("utf-8"))
        print(f"composed {sum(doc['sets'].values())} sets at {doc['commit']} -> {args.out}")
        return 0

    if not 0 <= args.index < len(table):
        sys.exit(f"refused: --index {args.index} is outside the {len(table)} tasks")
    family, s = table[args.index]
    path = args.out / f"{task_name((family, s))}.json"
    if path.exists():
        print(f"{task_name((family, s))} is already recorded; skipped")
        return 0
    # This driver runs the code of four others, so all five files must be the commit's.
    drivers = (
        Path(__file__),
        *(Path(str(module.__file__)) for module in (parity, stage2, period, tree)),
    )
    try:
        commits = {start_state(driver) for driver in drivers}
        if len(commits) != 1:
            raise RuntimeError(f"the five drivers name commits {sorted(commits)}")
        (commit,) = commits
        started = datetime.now(timezone.utc)
        clock = time.perf_counter()
        row = run_set(plans[family], family, s)
        record = {
            "plan_sha256": digest(raw),
            "set": row,
            "provenance": run_provenance(
                started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=commit
            ),
        }
        for driver in drivers:
            unmoved(commit, driver)
    except RuntimeError as refused:
        sys.exit(f"refused: {refused}")
    args.out.mkdir(parents=True, exist_ok=True)
    write_exclusive(path, json.dumps(record).encode("utf-8"))
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
