r"""Test A read by sign parity: the two halves of the §5.1 feature, on both window rules.

**Why.** Stage 2b of the registered-period rule gave a positive verdict on 0.7125 of effects spread
over the registered periods, against a line of 0.80 (``docs/phase3_diagnostics.md`` 2026-11-22).
Read on its records afterwards (2026-11-23 entry): no change to how the tree reads the rule clears
the line, because Test A's statistic is noisy at that size, and §7.6's identity says where the
noise is. Negating the network z-series flips the sign of every coordinate whose word has an odd
number of path letters, so an effect with no preferred direction has expectation zero on them.
They are half of the 1,364 coordinates and hold about three quarters of the statistic's null
variance. On 2026-11-23 the owner asked for the measurements before any decision. This is the
first of them: Test A alone, on both window rules. The tree under the reading is a second stage.

**The reading measured.**

1. *The halves.* A coordinate is *odd* if its word has an odd number of path letters
   (``sign_flip_odd_mask``) and *even* otherwise: 682 each at L = 5.
2. *Each half's statistic.* The unbiased linear MMD² over the half's coordinates, level n weighted
   c²ⁿ. The two add to Test A's statistic as registered, the *whole*.
3. *Each half's p.* Counted on the whole's own permutations, as §6.1 counts.
4. *The pair.* A rule's p is twice the smaller of its two halves' p, at most 1.
5. *The two rules.* As stage 1 combined them: twice the smaller of the two rules' p, at most 1.
   The period rule is stage 1's adopted one, five near shadows and every event equal.

Read beside the pair, with no line: the whole (stage 1's reading), each half alone, and the two
halves by Test B's standardised max-statistic in place of the doubling.

**Design.** Two families of replicate sets on the calendar's 465 schedules, thirty eggs. A
family's cells share one draw of shadows and of central baselines, as stage 1's do.

- ``plain``, 600 sets: ``null``; ``spread_0.5``, ``spread_0.625``, ``spread_0.75`` and
  ``spread_1``, that multiple of the claimed per-event total spread evenly over the event's
  registered seconds; ``window_0.5``, ``window_0.625``, ``window_0.75`` and ``window_1``, that
  multiple of ρ_w in §5.3's 900 s and nowhere else; ``hour_1``, the claimed total in the hour
  about §5.3's centre; and two cells of a consistent push, every egg's mean raised so that the
  event's mean network z over the seconds that carry it is the multiple of Z₀:
  ``push_window``, in §5.3's 900 s, and ``push_spread``, over the registered seconds. Their
  multiples (:data:`PUSH_WINDOW_MULTIPLE`, :data:`PUSH_SPREAD_MULTIPLE`) put the whole reading
  near 0.8 by a window-level calculation made before the run, so a change of power shows.
- ``structured``, 400 sets: ``null_structured`` and ``spread_1_structured``, stage 1's year terms
  and bursts at 1×, every near shadow carrying its event's year term.

**Reading, fixed here before any replicate.** The candidate is the pair. Four lines:

1. *Level.* On ``null`` the central rule, the period rule and their combination, and on
   ``null_structured`` the period rule, each under the pair, reject at 0.05 in a count whose exact
   binomial upper tail against 0.05 is at least 0.01.
2. *A spread effect.* On ``spread_1`` the combination under the pair rejects at 0.05 in at least
   0.80 of sets.
3. *A concentrated effect.* On ``window_1`` it rejects at 0.05 in at least 0.95 of sets.
4. *Direction.* On each push cell, the rule the cell is built for (the central rule on
   ``push_window``, the period rule on ``push_spread``) and the combination each reject at 0.05
   under the pair in a share no more than 0.05 below the whole reading's on the same sets.

Reported, with no line: every rate at 0.025, 0.005 and 0.0025 under each reading; each half's
median statistic; set by set, where the pair and the whole part at 0.05 and at 0.005; the
structured effect and ``hour_1``; and the multiple at which each rule's pair reaches 0.80, the
period rule's on the spread cells and the central rule's on the window cells, by §6.8.7's
interpolation. Those two multiples are what a second stage would measure its floors at. This
measures. It gates nothing and moves no registered value.

**Modelling choices.** Stage 1's, stated there: events Gaussian in a correlation cell, the
binomial null elsewhere; every schedule of a block has all its tiles; c = 0.5 and thirty eggs. A
push cell's events are generator (i)'s binomial draw with the shift a function of the second.

It does not measure Tests B, C or D, the gate or Phase 5 under the reading, a variance that drifts
between an event and its shadows, a push whose sign differs by event, or the archive.

The seed is this measurement's own (amendment 2026-10-08), fixed here before any replicate.

Usage::

    python scripts/study1_parity_rule.py plan --calendar calendar.json --out plan.json
    python scripts/study1_parity_rule.py count --plan plan.json
    python scripts/study1_parity_rule.py task --plan plan.json --index 0 --out records/
    python scripts/study1_parity_rule.py compose --plan plan.json --records records/ --out parity.json

``plan --pilot N`` writes a plan of N sets a family.

References
----------
- ``docs/pre_registration.md`` §5.1, §5.3, §6.1, §6.2, §6.8.7, §7.6.
- ``scripts/study1_period_rule.py`` (stage 1: tiles, shadows, the block statistic and null) and
  ``scripts/study1_tree_power.py`` (the generator and the features).
- ``docs/phase3_diagnostics.md`` 2026-11-20 (stage 1), 2026-11-22 (stage 2b) and 2026-11-23 (the
  readings of stage 2b's records this measurement follows from).
- ``docs/phase6_diagnostics.md`` 2026-09-17 and 2026-09-18 (the sign-flip identity on the real
  feature map, and the push at the GCP scale).
- Westfall & Young (1993), the max-statistic of several tests; Bonferroni's bound is what the
  pair and the combination use.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import asdict, replace
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_period_rule as period
import study1_tree_power as tree

from gcpsig.acquisition._gcp_format import TRIAL_SIZE, TRIAL_THEORETICAL_VARIANCE
from gcpsig.controls.anchor import GCP_ANCHOR_Z0
from gcpsig.controls.phase4_control_run import (
    load_main_set_calendar,
    run_provenance,
    start_state,
    unmoved,
)
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners.event_set_calibration import (
    EVENT_SET_INJECTION,
    _c_weights,
    fast_linear_level_permutation_test,
    wilson_ci,
)
from gcpsig.controls.runners.power_sweep import _generate_window_trial_sums
from gcpsig.paths.features import sign_flip_odd_mask
from gcpsig.paths.signature import _level_offsets
from gcpsig.supervised.test_b import level_permutation_p_values

F32 = npt.NDArray[np.float32]
F64 = npt.NDArray[np.float64]
I64 = npt.NDArray[np.int64]
Row = Mapping[str, Any]

#: Fixed here before any replicate, and recorded with the result (amendment 2026-10-08).
SEED: Final[int] = 2026112303
C_PHI: Final[float] = period.C_PHI
ALPHA: Final[float] = period.ALPHA
STRICT: Final[float] = period.STRICT
TILE: Final[int] = period.TILE
N_CHANNELS: Final[int] = period.N_CHANNELS
#: The period rule as stage 1 adopted it: five near shadows, every event equal.
SHADOWS: Final[int] = period.NEAR
POWER: Final[float] = period.WEIGHTINGS["event"]
CENTRAL_BASELINES: Final[int] = period.CENTRAL_BASELINES
#: The halves, in the order a level's two groups are stored in.
HALVES: Final[tuple[str, str]] = ("even", "odd")
#: Every reading of one rule, and the one the lines read.
READINGS: Final[tuple[str, ...]] = ("whole", "even", "odd", "pair", "maxt")
CANDIDATE: Final[str] = "pair"
REGISTERED_READING: Final[str] = "whole"
#: The push cells' multiples of Z₀. A window-level calculation before the run put the whole
#: reading's set-level deflection (its mean under the effect over its null SD) at 23.5 (central,
#: in the window) and 18.3 (period, spread) times the multiple squared, and a deflection near 3.4
#: read 0.8 in stage 2b's records: 3.8 and 3.7 at these (``docs/phase3_diagnostics.md``
#: 2026-11-23).
PUSH_WINDOW_MULTIPLE: Final[float] = 0.4
PUSH_SPREAD_MULTIPLE: Final[float] = 0.45
SPREAD_CURVE: Final[tuple[tuple[float, str], ...]] = (
    (0.5, "spread_0.5"),
    (0.625, "spread_0.625"),
    (0.75, "spread_0.75"),
    (1.0, "spread_1"),
)
WINDOW_CURVE: Final[tuple[tuple[float, str], ...]] = (
    (0.5, "window_0.5"),
    (0.625, "window_0.625"),
    (0.75, "window_0.75"),
    (1.0, "window_1"),
)
FAMILIES: Final[tuple[period.Family, ...]] = (
    period.Family(
        name="plain",
        n_eggs=30,
        structured=False,
        cells=(
            ("null", "null", 0.0),
            *((name, "spread", multiple) for multiple, name in SPREAD_CURVE),
            *((name, "window", multiple) for multiple, name in WINDOW_CURVE),
            ("hour_1", "hour", 1.0),
            ("push_window", "push_window", PUSH_WINDOW_MULTIPLE),
            ("push_spread", "push_spread", PUSH_SPREAD_MULTIPLE),
        ),
        replicates=600,
    ),
    period.Family(
        name="structured",
        n_eggs=30,
        structured=True,
        cells=(("null_structured", "null", 0.0), ("spread_1_structured", "spread", 1.0)),
        replicates=400,
    ),
)
NULL_CELL: Final[str] = "null"
STRUCTURED_NULL_CELL: Final[str] = "null_structured"
SPREAD_CELL: Final[str] = "spread_1"
WINDOW_CELL: Final[str] = "window_1"
#: Each push cell, the shape its seconds are laid out as, and the rule it is built for.
PUSH_CELLS: Final[Mapping[str, tuple[str, str]]] = {
    "push_window": ("window", "central"),
    "push_spread": ("spread", "period"),
}
#: The lines.
TAIL_FLOOR: Final[float] = period.TAIL_FLOOR
SPREAD_LINE: Final[float] = period.SPREAD_LINE
WINDOW_LINE: Final[float] = period.WINDOW_LINE
DIRECTION_SLACK: Final[float] = 0.05
TARGET: Final[float] = period.TARGET
_TRIAL_STD: Final[float] = math.sqrt(TRIAL_THEORETICAL_VARIANCE)


# ---------------------------------------------------------------------------
# The halves
# ---------------------------------------------------------------------------


def group_order(depth: int) -> tuple[I64, tuple[tuple[int, int], ...]]:
    """Return the column order that makes each level's halves contiguous, and their slices.

    The reordered feature holds level 1's even coordinates, then its odd ones, then level 2's, and
    so on: group ``2 (n − 1)`` is level n's even half and group ``2 (n − 1) + 1`` its odd half. A
    coordinate is odd where production's ``sign_flip_odd_mask`` says its sign flips.
    """
    odd = sign_flip_odd_mask(depth=depth, n_channels=N_CHANNELS)
    order: list[I64] = []
    slices: list[tuple[int, int]] = []
    at = 0
    for first, end in _level_offsets(N_CHANNELS, depth):
        index = np.arange(first, end, dtype=np.int64)
        for flips in (False, True):
            part = index[odd[first:end] == flips]
            order.append(part)
            slices.append((at, at + int(part.size)))
            at += int(part.size)
    return np.concatenate(order), tuple(slices)


def pair(p_even: float, p_odd: float) -> float:
    """Return the pair's p: twice the smaller of the two halves', at most 1."""
    return min(1.0, 2.0 * min(p_even, p_odd))


def read_parity(observed: F64, permuted: F64, c: float = C_PHI) -> dict[str, Any]:
    """Return one rule's readings from its group statistics, observed and under each permutation.

    ``observed[g]`` and ``permuted[b, g]`` are :func:`group_order`'s groups, unweighted. The whole
    is every group at its level's weight c²ⁿ, a half every second group. Each p counts as §6.1
    counts, (1 + #{permuted ≥ observed}) / (B + 1); ``maxt`` is the smaller of the two halves'
    p adjusted by Test B's standardised max-statistic over the pair.

    Raises
    ------
    ValueError
        If the groups are not two a level, or the two arrays disagree.
    """
    obs = np.asarray(observed, dtype=np.float64)
    perm = np.asarray(permuted, dtype=np.float64)
    if obs.ndim != 1 or obs.size % 2 or perm.ndim != 2 or perm.shape[1] != obs.size:
        raise ValueError(f"need two groups a level; got {obs.shape} and {perm.shape}")
    weights = np.repeat(_c_weights(c, obs.size // 2), 2)
    obs, perm = obs * weights, perm * weights
    statistic = {"whole": float(obs.sum())}
    draws = {"whole": perm.sum(axis=1)}
    for i, half in enumerate(HALVES):
        statistic[half] = float(obs[i::2].sum())
        draws[half] = perm[:, i::2].sum(axis=1)
    b = perm.shape[0]
    p = {name: (1.0 + int(np.sum(draws[name] >= statistic[name]))) / (b + 1.0) for name in draws}
    _, adjusted = level_permutation_p_values(
        np.asarray([statistic[half] for half in HALVES]),
        np.stack([draws[half] for half in HALVES], axis=1),
    )
    p["maxt"] = float(min(adjusted.values()))
    return {"p": p, "statistic": statistic, "groups": [float(v) for v in obs]}


def reading_p(result: Row, reading: str) -> float:
    """Return one rule's p under a reading; the pair is derived from the two halves'.

    Raises
    ------
    ValueError
        If the reading is not one of :data:`READINGS`.
    """
    if reading not in READINGS:
        raise ValueError(f"unknown reading {reading!r}")
    if reading == "pair":
        return pair(float(result["p"]["even"]), float(result["p"]["odd"]))
    return float(result["p"][reading])


def central_parity(
    x: F64, y: F64, slices: Sequence[tuple[int, int]], *, n_perm: int, seed: int
) -> dict[str, Any]:
    """Return the central rule's readings: the engine's Test A, its statistic kept by group."""
    groups = fast_linear_level_permutation_test(x, y, offsets=slices, B=n_perm, seed=seed)
    return read_parity(groups.level_observed, groups.level_permuted)


def period_parity(
    sums: F64,
    squares: F64,
    tiles: I64,
    slices: Sequence[tuple[int, int]],
    *,
    n_perm: int,
    seed: int,
) -> dict[str, Any]:
    """Return the period rule's readings: stage 1's block statistic and null, kept by group.

    ``sums[:, 0]`` is the event's schedule and ``sums[:, 1:]`` its shadows.
    """
    weights = np.asarray(tiles, dtype=np.float64) ** POWER
    observed = period.block_statistics(
        sums, squares, tiles, weights, slices, np.zeros((1, sums.shape[0]), dtype=np.int64)
    )[0]
    choices = period.draw_choices(sums.shape[0], sums.shape[1], n_perm, seed)
    permuted = period.block_statistics(sums, squares, tiles, weights, slices, choices)
    return read_parity(observed, permuted)


# ---------------------------------------------------------------------------
# A push
# ---------------------------------------------------------------------------


def push_block(
    cell: str, multiple: float, schedule: period.Schedule, index: int, n_eggs: int
) -> F64:
    """Return each egg's mean shift, in trial-sum SD, at each second of one block.

    The seconds are those the cell's shape carries an effect at (``period.rho_block``). Every egg
    is raised by multiple · Z₀ / √(N · S) over the S seconds the push is spread over, the event's
    registered seconds or §5.3's 900, so the event's mean network z over them is multiple · Z₀.

    Raises
    ------
    ValueError
        If the cell is not a push cell.
    """
    if cell not in PUSH_CELLS:
        raise ValueError(f"{cell!r} is not a push cell")
    shape = PUSH_CELLS[cell][0]
    carried = period.rho_block(shape, 1.0, schedule, index, n_eggs) > 0.0
    seconds = schedule.registered_seconds if shape == "spread" else TILE
    return np.where(carried, multiple * GCP_ANCHOR_Z0 / math.sqrt(n_eggs * seconds), 0.0)


def push_span(shift: F64, n_eggs: int, seed_seq: np.random.SeedSequence) -> F32:
    """Draw ``(seconds, eggs)`` trial sums with every egg's mean raised by ``shift`` SD a second.

    Generator (i)'s construction with the shift a function of the second: Binomial(200, p) at
    p = 0.5 + shift · √50 / 200.
    """
    rate = 0.5 + np.asarray(shift, dtype=np.float64) * _TRIAL_STD / TRIAL_SIZE
    rng = np.random.default_rng(seed_seq)
    sums = rng.binomial(TRIAL_SIZE, np.repeat(rate[:, None], n_eggs, axis=1))
    return np.asarray(sums, dtype=np.float32)


# ---------------------------------------------------------------------------
# One set
# ---------------------------------------------------------------------------


def family_named(name: str) -> period.Family:
    """Return the family of that name.

    Raises
    ------
    ValueError
        If there is none.
    """
    for family in FAMILIES:
        if family.name == name:
            return family
    raise ValueError(f"unknown family {name!r}")


def run_set(
    family: period.Family,
    replicate: int,
    plan: Sequence[period.Schedule],
    *,
    geometry: tree.Geometry = tree.REGISTERED,
    seed: int = SEED,
) -> dict[str, Any]:
    """Run one replicate set of a family and return its row: both rules' readings in every cell.

    The seeds are spawned from the family's place among :data:`FAMILIES` and the replicate, in a
    fixed order: the shadows, the central baselines, the structure, the permutations, each cell.
    """
    geometry = replace(geometry, n_eggs=family.n_eggs)
    order, slices = group_order(geometry.depth)
    dim = slices[-1][1]
    n_blocks = len(plan)
    root = np.random.SeedSequence([seed, FAMILIES.index(family), replicate])
    shadow_seq, baseline_seq, structure_seq, perm_seq, *cell_seqs = root.spawn(
        4 + len(family.cells)
    )
    central_seed, block_seed = (int(v) for v in perm_seq.generate_state(2, dtype=np.uint32))
    structure = np.random.default_rng(structure_seq)
    years = sorted({schedule.year for schedule in plan})
    year_terms = dict(zip(years, structure.standard_normal(len(years)).tolist(), strict=True))
    clock = time.process_time()
    seconds: dict[str, float] = {}

    def lap(key: str) -> None:
        nonlocal clock
        now = time.process_time()
        seconds[key] = seconds.get(key, 0.0) + now - clock
        clock = now

    def features_of(trial_sums: F32) -> F64:
        features = tree.window_features(trial_sums, geometry, with_triples=False)[0]
        return np.asarray(features[:, order], dtype=np.float64)

    def null_windows(n_windows: int, child: np.random.SeedSequence) -> F32:
        return np.ascontiguousarray(
            _generate_window_trial_sums(
                injection=EVENT_SET_INJECTION,
                magnitude=0.0,
                n_paths=n_windows,
                T_seconds=TILE,
                n_eggs_per_window=family.n_eggs,
                seed_seq=child,
            ).transpose(1, 0, 2)
        )

    # The central rule's baselines, null windows of 900 s, in ten draws of one an event.
    baselines = []
    for child in baseline_seq.spawn(CENTRAL_BASELINES):
        sums = null_windows(n_blocks, child)
        if family.structured:
            lone = period.Schedule(0, 0, TILE, (period.Block(1, 0, (0, TILE)),), 0)
            multiplier = np.stack(
                [
                    period.variance_multipliers(
                        lone, float(structure.standard_normal()), structure
                    )[0]
                    for _ in range(n_blocks)
                ]
            )
            sums = period.scaled(sums, multiplier)
        baselines.append(features_of(sums))
    y_central = np.concatenate(baselines)
    del baselines
    lap("central_baselines")

    # Each event's five near shadows; in a structured set they carry the event's year term.
    shadow_sums = np.empty((n_blocks, SHADOWS, dim), dtype=np.float64)
    shadow_squares = np.empty((n_blocks, SHADOWS, len(slices)), dtype=np.float64)
    for b, (schedule, event_seq) in enumerate(zip(plan, shadow_seq.spawn(n_blocks), strict=True)):
        for j, child in enumerate(event_seq.spawn(SHADOWS)):
            sums = null_windows(schedule.n_tiles, child)
            if family.structured:
                multiplier = np.concatenate(
                    period.variance_multipliers(schedule, year_terms[schedule.year], structure)
                ).reshape(schedule.n_tiles, TILE)
                sums = period.scaled(sums, multiplier)
            features = features_of(sums)
            shadow_sums[b, j] = features.sum(axis=0)
            shadow_squares[b, j] = period.level_squares(features, slices)
    lap("shadows")

    tiles = np.asarray([schedule.n_tiles for schedule in plan], dtype=np.int64)
    rows: dict[str, dict[str, Any]] = {}
    for (name, shape, multiple), cell_seq in zip(family.cells, cell_seqs, strict=True):
        event_sums = np.empty((n_blocks, dim), dtype=np.float64)
        event_squares = np.empty((n_blocks, len(slices)), dtype=np.float64)
        x_central = np.empty((n_blocks, dim), dtype=np.float64)
        for b, (schedule, event_seq) in enumerate(zip(plan, cell_seq.spawn(n_blocks), strict=True)):
            multipliers = (
                period.variance_multipliers(schedule, year_terms[schedule.year], structure)
                if family.structured
                else None
            )
            total = np.zeros(dim, dtype=np.float64)
            squares = np.zeros(len(slices), dtype=np.float64)
            for index, (block, child) in enumerate(
                zip(schedule.blocks, event_seq.spawn(len(schedule.blocks)), strict=True)
            ):
                if shape == "null":
                    stream = period.null_seconds(TILE * block.tiles, family.n_eggs, child)
                elif shape in PUSH_CELLS:
                    stream = push_span(
                        push_block(shape, multiple, schedule, index, family.n_eggs),
                        family.n_eggs,
                        child,
                    )
                else:
                    stream = tree.event_span(
                        period.rho_block(shape, multiple, schedule, index, family.n_eggs),
                        family.n_eggs,
                        int(child.generate_state(1, dtype=np.uint32)[0]),
                    )
                if multipliers is not None:
                    stream = period.scaled(stream, multipliers[index])
                features = features_of(
                    np.ascontiguousarray(stream.reshape(block.tiles, TILE, family.n_eggs))
                )
                total += features.sum(axis=0)
                squares += period.level_squares(features, slices)
                if index == schedule.central_block:
                    first = schedule.central_first
                    x_central[b] = features_of(
                        np.ascontiguousarray(stream[None, first : first + TILE])
                    )[0]
            event_sums[b] = total
            event_squares[b] = squares
        lap("events")
        stack = np.concatenate([event_sums[:, None, :], shadow_sums], axis=1)
        stack_squares = np.concatenate([event_squares[:, None, :], shadow_squares], axis=1)
        rows[name] = {
            "central": central_parity(
                x_central, y_central, slices, n_perm=geometry.B, seed=central_seed
            ),
            "period": period_parity(
                stack, stack_squares, tiles, slices, n_perm=geometry.B, seed=block_seed
            ),
        }
        lap("tests")
    return {"family": family.name, "replicate": replicate, "cells": rows, "seconds": seconds}


# ---------------------------------------------------------------------------
# The plan and its tasks
# ---------------------------------------------------------------------------


def tasks(replicates: Mapping[str, int]) -> list[period.PeriodTask]:
    """Return the task table: one set a task, ordered by replicate and then by family."""
    table = [
        period.PeriodTask(family=family.name, replicate=r)
        for family in FAMILIES
        for r in range(replicates[family.name])
    ]
    order = {family.name: i for i, family in enumerate(FAMILIES)}
    return sorted(table, key=lambda task: (task.replicate, order[task.family]))


def design_record(
    plan: Sequence[period.Schedule],
    *,
    replicates: Mapping[str, int],
    calendar_sha256: str | None,
    seed: int = SEED,
    geometry: tree.Geometry = tree.REGISTERED,
) -> dict[str, Any]:
    """Return what every record of a run is computed under, as JSON reads it."""
    record = {
        "seed": seed,
        "c_phi": C_PHI,
        "alpha": ALPHA,
        "strict": STRICT,
        "tile_seconds": TILE,
        "shadows": SHADOWS,
        "weighting_power": POWER,
        "central_baselines": CENTRAL_BASELINES,
        "readings": list(READINGS),
        "candidate": CANDIDATE,
        "direction_slack": DIRECTION_SLACK,
        "families": [asdict(family) for family in FAMILIES],
        "replicates": dict(replicates),
        "geometry": asdict(geometry),
        "calendar_sha256": calendar_sha256,
        "schedules": [asdict(schedule) for schedule in plan],
    }
    normalised: dict[str, Any] = json.loads(json.dumps(record))
    return normalised


def design_digest(design: Mapping[str, Any]) -> str:
    """Return the sha256 a record names its design by."""
    return hashlib.sha256(json.dumps(design, sort_keys=True).encode("utf-8")).hexdigest()


def read_design(
    design: Mapping[str, Any],
) -> tuple[tuple[period.Schedule, ...], tree.Geometry, dict[str, int]]:
    """Return a plan's schedules, its geometry and its sets a family, refusing a foreign plan.

    Raises
    ------
    ValueError
        If the plan differs from the record this code writes for its own schedules.
    """
    try:
        geometry = tree.Geometry(**design["geometry"])
        plan = tuple(
            period.Schedule(
                event_id=int(s["event_id"]),
                year=int(s["year"]),
                registered_seconds=int(s["registered_seconds"]),
                blocks=tuple(
                    period.Block(
                        tiles=int(b["tiles"]),
                        offset=int(b["offset"]),
                        registered=(int(b["registered"][0]), int(b["registered"][1])),
                    )
                    for b in s["blocks"]
                ),
                central_block=int(s["central_block"]),
            )
            for s in design["schedules"]
        )
        replicates = {str(name): int(count) for name, count in design["replicates"].items()}
        expected = design_record(
            plan,
            replicates=replicates,
            calendar_sha256=design["calendar_sha256"],
            seed=int(design["seed"]),
            geometry=geometry,
        )
    except (KeyError, TypeError, IndexError) as malformed:
        raise ValueError(f"not a plan of this driver: {malformed!r}") from malformed
    if expected != dict(design) or int(design["seed"]) != SEED:
        raise ValueError("the plan was not written by this code at this seed")
    if set(replicates) != {family.name for family in FAMILIES} or min(replicates.values()) < 1:
        raise ValueError(f"the plan's sets {replicates} are not one count a family")
    return plan, geometry, replicates


def task_table(design: Mapping[str, Any]) -> list[period.PeriodTask]:
    """Return a plan's tasks."""
    return tasks(read_design(design)[2])


def run_task(
    task: period.PeriodTask, design: Mapping[str, Any], *, git_head: str | None = None
) -> dict[str, Any]:
    """Run one replicate set and return its record.

    Raises
    ------
    ValueError
        If the task is not one of the plan's.
    """
    plan, geometry, _ = read_design(design)
    if task not in task_table(design):
        raise ValueError(f"{task.name} is not a task of this plan")
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    row = run_set(family_named(task.family), task.replicate, plan, geometry=geometry)
    return {
        "task": asdict(task),
        "design_sha256": design_digest(design),
        "set": row,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=git_head
        ),
    }


# ---------------------------------------------------------------------------
# Reading the records
# ---------------------------------------------------------------------------


def read_records(
    records: Path, design: Mapping[str, Any]
) -> tuple[dict[str, list[Row]], str, float]:
    """Return each family's sets in replicate order, the one commit they name, and peak memory.

    Raises
    ------
    ValueError
        If a task has no record, a record is off the table, ran under another design or holds
        another set or not its family's cells, or the records name more than one commit.
    """
    table = task_table(design)
    missing = [t.name for t in table if not (records / f"{t.name}.json").exists()]
    if missing:
        raise ValueError(f"{len(missing)} of {len(table)} tasks have no record: {missing[:5]}")
    strays = sorted(p.stem for p in records.glob("*.json") if p.stem not in {t.name for t in table})
    if strays:
        raise ValueError(f"records off the task table: {strays[:5]}")
    digest = design_digest(design)
    rows: dict[str, list[Row]] = {family.name: [] for family in FAMILIES}
    commits = set()
    peak = 0.0
    for task in sorted(table, key=lambda t: (t.family, t.replicate)):
        doc = json.loads((records / f"{task.name}.json").read_text(encoding="utf-8"))
        if doc.get("task") != asdict(task) or doc.get("design_sha256") != digest:
            raise ValueError(f"{task.name} ran under another task or design")
        row = doc.get("set")
        if (
            not isinstance(row, dict)
            or row.get("replicate") != task.replicate
            or row.get("family") != task.family
            or list(row.get("cells") or {}) != [c[0] for c in family_named(task.family).cells]
        ):
            raise ValueError(f"{task.name} does not hold its own set")
        rows[task.family].append(row)
        provenance = doc.get("provenance") or {}
        commits.add(provenance.get("git_head"))
        peak = max(peak, float(provenance.get("peak_rss_self_gb") or 0.0))
    if len(commits) != 1 or None in commits:
        raise ValueError(f"the records name commits {sorted(map(str, commits))}, not one")
    return rows, str(commits.pop()), peak


def _rate(count: int, n: int) -> dict[str, Any]:
    return {
        "count": count,
        "n": n,
        "rate": count / n if n else None,
        "wilson": list(wilson_ci(count, n)) if n else None,
    }


def _rates(p_values: Sequence[float]) -> dict[str, Any]:
    """Return the shares of ``p_values`` under 0.05, 0.005 and half of each."""
    n = len(p_values)
    return {
        str(level): _rate(sum(p < level for p in p_values), n)
        for level in (ALPHA, ALPHA / 2, STRICT, STRICT / 2)
    }


def combination_p(cell: Row, reading: str) -> float:
    """Return the two rules' combined p in one set's cell, each rule read by ``reading``."""
    return period.combined(reading_p(cell["central"], reading), reading_p(cell["period"], reading))


def cell_summary(rows: Sequence[Row], cell: str) -> dict[str, Any]:
    """Return one cell's reading: each rule and the combination under every reading.

    ``parts`` counts, for each rule and the combination, the sets the pair rejects and the whole
    does not (``gained``) and the reverse (``lost``), at 0.05 and at 0.005.

    Raises
    ------
    ValueError
        If a set lacks the cell or one of its readings.
    """
    try:
        cells = [row["cells"][cell] for row in rows]
        summary: dict[str, Any] = {"n": len(cells), "parts": {}}
        p_of: dict[str, dict[str, list[float]]] = {}
        for rule in ("central", "period"):
            p_of[rule] = {r: [reading_p(c[rule], r) for c in cells] for r in READINGS}
            summary[rule] = {
                "rejects": {r: _rates(p_of[rule][r]) for r in READINGS},
                "median_statistic": {
                    part: float(np.median([float(c[rule]["statistic"][part]) for c in cells]))
                    for part in ("whole", *HALVES)
                },
            }
        p_of["combination"] = {r: [combination_p(c, r) for c in cells] for r in READINGS}
        summary["combination"] = {r: _rates(p_of["combination"][r]) for r in READINGS}
        for name, by_reading in p_of.items():
            summary["parts"][name] = {}
            for level in (ALPHA, STRICT):
                new = [p < level for p in by_reading[CANDIDATE]]
                old = [p < level for p in by_reading[REGISTERED_READING]]
                summary["parts"][name][str(level)] = {
                    "gained": sum(a and not b for a, b in zip(new, old, strict=True)),
                    "lost": sum(b and not a for a, b in zip(new, old, strict=True)),
                }
    except (KeyError, IndexError, TypeError) as missing:
        raise ValueError(f"a set lacks a reading of {cell}") from missing
    return summary


def _reads(summary: Row, rule: str, reading: str, level: float = ALPHA) -> dict[str, Any]:
    """Return one rule's (or the combination's) rate under a reading at a level."""
    node = summary[rule] if rule == "combination" else summary[rule]["rejects"]
    rate: dict[str, Any] = node[reading][str(level)]
    return rate


def lines(cells: Mapping[str, Any]) -> dict[str, Any]:
    """Return the four lines' readings, each with whether it held."""
    level: dict[str, Any] = {}
    readings = {
        f"{NULL_CELL} {rule}": _reads(cells[NULL_CELL], rule, CANDIDATE)
        for rule in ("central", "period", "combination")
    }
    readings[f"{STRUCTURED_NULL_CELL} period"] = _reads(
        cells[STRUCTURED_NULL_CELL], "period", CANDIDATE
    )
    for name, rate in readings.items():
        tail = period.upper_tail(rate)
        level[name] = {**rate, "upper_tail": tail, "held": tail >= TAIL_FLOOR}
    spread = _reads(cells[SPREAD_CELL], "combination", CANDIDATE)
    window = _reads(cells[WINDOW_CELL], "combination", CANDIDATE)
    direction: dict[str, Any] = {}
    for cell, (_, rule) in PUSH_CELLS.items():
        for reader in (rule, "combination"):
            new = _reads(cells[cell], reader, CANDIDATE)
            old = _reads(cells[cell], reader, REGISTERED_READING)
            # Counted in whole sets: a difference of rates of exactly 0.05 is not one in floats.
            below = Fraction(int(old["count"]) - int(new["count"]), int(old["n"]))
            direction[f"{cell} {reader}"] = {
                CANDIDATE: new,
                REGISTERED_READING: old,
                "below_by": float(below),
                "allowed": DIRECTION_SLACK,
                "held": below <= Fraction(DIRECTION_SLACK).limit_denominator(1_000),
            }
    return {
        "level": level,
        "spread": {**spread, "needed": SPREAD_LINE, "held": spread["rate"] >= SPREAD_LINE},
        "window": {**window, "needed": WINDOW_LINE, "held": window["rate"] >= WINDOW_LINE},
        "direction": direction,
    }


def curves(cells: Mapping[str, Any]) -> dict[str, Any]:
    """Return, for each curve, rule and reading, the multiple at which the rate reaches 0.80."""
    out: dict[str, Any] = {}
    for curve, points, rules in (
        ("spread", SPREAD_CURVE, ("period", "combination")),
        ("window", WINDOW_CURVE, ("central", "combination")),
    ):
        out[curve] = {
            rule: {
                reading: period.crossing(
                    [(m, _reads(cells[c], rule, reading)["rate"]) for m, c in points], TARGET
                )
                for reading in READINGS
            }
            for rule in rules
        }
    return out


def compose(records: Path, design: Mapping[str, Any]) -> dict[str, Any]:
    """Compose the records into the result: every cell, the curves and the four lines.

    Raises
    ------
    ValueError
        If the records are incomplete (:func:`read_records`).
    """
    rows, commit, peak = read_records(records, design)
    cells = {
        name: cell_summary(rows[family.name], name)
        for family in FAMILIES
        for name, _, _ in family.cells
    }
    reached = curves(cells)
    seconds: dict[str, dict[str, list[float]]] = {}
    for family, sets in rows.items():
        for row in sets:
            for key, value in row["seconds"].items():
                seconds.setdefault(family, {}).setdefault(key, []).append(float(value))
    return {
        "commit": commit,
        "design_sha256": design_digest(design),
        "seed": design["seed"],
        "sets": design["replicates"],
        "candidate": CANDIDATE,
        "alpha": ALPHA,
        "strict": STRICT,
        "peak_rss_gb": peak,
        "lines": lines(cells),
        "reaches_target_at": reached,
        #: What a second stage would measure its floors at: each rule's own pair, on its own cells.
        "floor_multiples": {
            "period": reached["spread"]["period"][CANDIDATE],
            "central": reached["window"]["central"][CANDIDATE],
        },
        "cells": cells,
        "core_seconds_per_set": {
            family: {
                key: {"mean": float(np.mean(v)), "max": float(np.max(v))}
                for key, v in sorted(parts.items())
            }
            for family, parts in sorted(seconds.items())
        },
    }


def main() -> int:
    """Write the plan, count its tasks, run one, or compose the records."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    plan = steps.add_parser("plan")
    plan.add_argument("--calendar", type=Path, required=True)
    plan.add_argument("--out", type=Path, required=True)
    plan.add_argument("--pilot", type=int, default=None)
    count = steps.add_parser("count")
    count.add_argument("--plan", type=Path, required=True)
    task = steps.add_parser("task")
    task.add_argument("--plan", type=Path, required=True)
    task.add_argument("--index", type=int, required=True)
    task.add_argument("--out", type=Path, required=True)
    composed = steps.add_parser("compose")
    composed.add_argument("--plan", type=Path, required=True)
    composed.add_argument("--records", type=Path, required=True)
    composed.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    if args.step == "plan":
        if args.out.exists():
            sys.exit(f"refused: {args.out} already exists")
        if args.pilot is not None and args.pilot < 1:
            sys.exit("refused: a pilot needs at least one set a family")
        replicates = {
            family.name: family.replicates if args.pilot is None else args.pilot
            for family in FAMILIES
        }
        try:
            calendar = load_main_set_calendar(args.calendar)
            design = design_record(
                period.schedules(calendar),
                replicates=replicates,
                calendar_sha256=hashlib.sha256(args.calendar.read_bytes()).hexdigest(),
            )
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        write_exclusive(args.out, json.dumps(design, indent=1).encode("utf-8"))
        print(f"{len(task_table(design))} tasks, design {design_digest(design)} -> {args.out}")
        return 0

    design = json.loads(args.plan.read_text(encoding="utf-8"))
    try:
        table = task_table(design)
    except ValueError as refused:
        sys.exit(f"refused: {refused}")
    if args.step == "count":
        print(len(table))
        return 0
    if args.step == "compose":
        if args.out.exists():
            sys.exit(f"refused before reading: {args.out} already exists")
        try:
            doc = compose(args.records, design)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        write_exclusive(args.out, json.dumps(doc, indent=2).encode("utf-8"))
        held = doc["lines"]
        print(
            f"composed {len(doc['cells'])} cells at {doc['commit']} -> {args.out}; "
            f"level {all(v['held'] for v in held['level'].values())}, "
            f"spread {held['spread']['held']}, window {held['window']['held']}, "
            f"direction {all(v['held'] for v in held['direction'].values())}"
        )
        return 0

    if not 0 <= args.index < len(table):
        sys.exit(f"refused: --index {args.index} is outside the {len(table)} tasks")
    target = table[args.index]
    path = args.out / f"{target.name}.json"
    if path.exists():
        print(f"{target.name} is already recorded; skipped")
        return 0
    # This driver runs stage 1's tiles, null and statistic and the tree measurement's generator
    # and features, so all three files must be the commit's.
    drivers = (Path(__file__), Path(period.__file__), Path(tree.__file__))
    try:
        commits = {start_state(driver) for driver in drivers}
        if len(commits) != 1:
            raise RuntimeError(f"the three drivers name commits {sorted(commits)}")
        (commit,) = commits
        record = run_task(target, design, git_head=commit)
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
