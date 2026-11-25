"""Stage 2 of the registered-period rule (``scripts/study1_period_tree.py``).

Oracles, by part:

- **Perturbations**: §6.4's four smallest, worked by hand from its rule (start ±60 s; ⌊900/2⌋ −
  ⌊T′/2⌋ for a duration change about the centre).
- **The draws**: a spread effect's ρ against ``rho_window_equivalent`` on registered seconds and
  zero elsewhere; a block drawn twice is the same block.
- **The statistics**: the period rule's Test A against stage 1's ``period_test`` on the same
  stack and seed; the central rule's against stage 1's ``central_test``; the period Phase 5
  statistic against the block statistic on triples standardised by hand.
- **The classification**: rows built by hand through §7.2's table and the combination rule.
"""

from __future__ import annotations

import importlib.util
import math
import sys
from dataclasses import replace
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest

from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.paths.signature import _level_offsets

_PATH = Path(__file__).parents[3] / "scripts" / "study1_period_tree.py"


def _load() -> ModuleType:
    # By path, as the other driver tests load theirs: `mypy src tests` does not see scripts/.
    spec = importlib.util.spec_from_file_location("study1_period_tree", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_period_tree"] = module  # dataclass annotations are read through it
    spec.loader.exec_module(module)
    return module


pt = _load()
period = pt.period
tree = pt.tree

CALENDAR = (
    Path("/home/prayas/projects/gcp-signature-reanalysis")
    / "results"
    / "scratch_tree_model_2026-11-16"
    / "calendar_465_events.json"
)
needs_calendar = pytest.mark.skipif(
    not CALENDAR.exists(), reason="the 465-event calendar is not here"
)


def _small(n: int = 8, *, shortest: bool = True) -> Any:
    raw = pt.plan_json("floors", CALENDAR, floors={}, n_null=1, n_effect=0)
    full = pt.read_plan(raw)
    order = sorted(range(len(full.schedules)), key=lambda i: full.schedules[i].n_tiles)
    pick = order[:n] if shortest else order[-n:]
    return replace(
        full,
        schedules=tuple(full.schedules[i] for i in pick),
        extents=tuple(full.extents[i] for i in pick),
        geometry=replace(full.geometry, m_events=n),
    )


def test_the_perturbations_are_section_6_4_s_four_smallest() -> None:
    assert pt.perturbations() == {
        "start-60s": (-60, 900),
        "start+60s": (60, 900),
        "duration*0.75": (450 - 337, 675),
        "duration*1.25": (450 - 562, 1125),
    }
    # Every perturbed tile stays inside the margin the blocks are drawn with.
    assert all(
        -pt.MARGIN <= o and o + d <= pt.TILE + pt.MARGIN for o, d in pt.perturbations().values()
    )


def test_the_extents_are_each_block_s_registered_seconds_unclipped() -> None:
    class W:
        def __init__(self, event_id: int, start: int, end: int) -> None:
            from datetime import datetime, timedelta, timezone

            t0 = datetime(2005, 1, 1, tzinfo=timezone.utc)
            self.event_id, self.start, self.end = (
                event_id,
                t0 + timedelta(seconds=start),
                t0 + timedelta(seconds=end),
            )

    # 2,000 s: two tiles, lead 1,000 − 900 = 100. 600 s: one tile, lead 300 − 450 = −150.
    got = pt.extents([W(1, 0, 2_000), W(2, 0, 600)])
    assert got == (((-100, 1_900),), ((150, 750),))


@needs_calendar
def test_a_spread_effect_continues_into_registered_margins_only() -> None:
    plan = _small(40, shortest=False)
    for e, schedule in enumerate(plan.schedules):
        for k, _block in enumerate(schedule.blocks):
            rho = pt.rho_extended("spread", 1.0, schedule, k, plan.extents[e][k])
            level = rho_window_equivalent(pt.N_EGGS, float(schedule.registered_seconds))
            first, end = plan.extents[e][k]
            seconds = np.arange(rho.size) - pt.MARGIN
            registered = (seconds >= first) & (seconds < end)
            assert np.allclose(rho[registered], level) and np.all(rho[~registered] == 0.0)
            inside = period.rho_block("spread", 1.0, schedule, k, pt.N_EGGS)
            assert np.array_equal(rho[pt.MARGIN : pt.MARGIN + inside.size], inside)


@needs_calendar
def test_a_block_drawn_twice_is_the_same_and_a_shadow_is_every_cell_s() -> None:
    plan = replace(_small(4), stage="tree", sets=(("null", "spread_1"),))
    a = pt.block_stream(plan, 2, 0, "event", 1, 0, 0)
    assert np.array_equal(a, pt.block_stream(plan, 2, 0, "event", 1, 0, 0))
    assert not np.array_equal(a, pt.block_stream(plan, 2, 1, "event", 1, 0, 0))
    assert np.array_equal(
        pt.block_stream(plan, 2, 0, "shadow", 0, 0, 0, 2),
        pt.block_stream(plan, 2, 0, "shadow", 0, 0, 0, 2),
    )


@needs_calendar
def _varied(n: int = 6) -> Any:
    """A plan of events with two to five tiles, so the weighting differs from tile to tile."""
    raw = pt.plan_json("floors", CALENDAR, floors={}, n_null=1, n_effect=0)
    full = pt.read_plan(raw)
    pick = [i for i, s in enumerate(full.schedules) if 2 <= s.n_tiles <= 5][:n]
    assert len({full.schedules[i].n_tiles for i in pick}) > 1
    return replace(
        full,
        schedules=tuple(full.schedules[i] for i in pick),
        extents=tuple(full.extents[i] for i in pick),
        geometry=replace(full.geometry, m_events=n),
    )


@needs_calendar
def test_the_period_test_a_is_stage_1_s_on_the_same_stack_and_seed() -> None:
    plan = _varied()

    def draw(e: int, k: int) -> Any:
        return pt.block_stream(plan, 1, 0, "event", 0, e, k)

    events = pt.schedule_stats(plan, draw)

    def shadow(j: int) -> Any:
        return lambda e, k: pt.block_stream(plan, 1, 0, "shadow", 0, e, k, j)

    shadows = [pt.schedule_stats(plan, shadow(j)) for j in range(pt.SHADOWS)]
    obs, perm = pt.period_levels(events, shadows, plan, seed=7, n_perm=999)
    assert perm is not None
    ours = pt.read_a_b(obs, perm, plan.geometry.depth)
    stack = np.stack([events.sums, *(s.sums for s in shadows)], axis=1)
    stack_sq = np.stack([events.squares, *(s.squares for s in shadows)], axis=1)
    stage1 = period.period_test(
        stack, stack_sq, pt._tiles(plan), power=pt.POWER, c=pt.C_PHI, n_perm=999, seed=7
    )
    assert ours["p"] == stage1["p"]
    assert ours["statistic"] == pytest.approx(stage1["statistic"], rel=1e-12)
    # A schedule's mean is its sum over its tiles.
    assert np.allclose(events.means * pt._tiles(plan)[:, None], events.sums)


def test_the_central_test_a_is_the_engine_s_and_test_b_its_smallest_adjusted_p() -> None:
    rng = np.random.default_rng(3)
    dim = _level_offsets(4, 5)[-1][1]
    x, y = rng.standard_normal((30, dim)), rng.standard_normal((300, dim))
    plan = pt.Plan("tree", (), (), (), {}, tree.Geometry(m_events=30, B=999))
    ours = pt.central_a_b(x, y, plan, seed=11)
    stage1 = period.central_test(x, y, c=pt.C_PHI, n_perm=999, seed=11)
    assert ours["p"] == stage1["p"] and ours["statistic"] == pytest.approx(stage1["statistic"])
    assert 0.0 < ours["test_b_p"] <= 1.0


@needs_calendar
def test_the_period_phase5_statistic_is_the_block_statistic_on_standardised_triples() -> None:
    plan = replace(_small(8), geometry=replace(_small(8).geometry, B=199))

    def stats(kind: str, j: int = 0) -> Any:
        return pt.schedule_stats(
            plan, lambda e, k: pt.block_stream(plan, 1, 0, kind, 0, e, k, j), with_triples=True
        )

    events, shadows = stats("event"), [stats("shadow", j) for j in range(pt.SHADOWS)]
    got = pt.period_phase5(events, shadows, plan, seed=5)
    pooled = np.concatenate([*events.triples, *(t for s in shadows for t in s.triples)])
    mean, std = pooled.mean(axis=0), pooled.std(axis=0)
    sums = np.stack(
        [
            np.asarray([((t - mean) / std).sum(axis=0) for t in s.triples])
            for s in (events, *shadows)
        ],
        axis=1,
    )
    squares = np.stack(
        [
            np.asarray([[float((((t - mean) / std) ** 2).sum())] for t in s.triples])
            for s in (events, *shadows)
        ],
        axis=1,
    )
    tiles = pt._tiles(plan)
    expected = period.block_statistics(
        sums,
        squares,
        tiles,
        tiles.astype(float) ** pt.POWER,
        [(0, 3)],
        np.zeros((1, 8), dtype=np.int64),
    )[0, 0]
    assert got["statistic"] == pytest.approx(expected, rel=1e-10)
    assert 0.0 < got["p"] <= 1.0


def test_schedule_rows_group_each_shadow_with_its_event() -> None:
    def stats(rows: np.ndarray) -> Any:
        return pt.ScheduleStats(rows, rows, rows, [])

    events = stats(np.arange(6.0).reshape(3, 2))
    shadows = [stats(np.full((3, 2), float(j))) for j in range(2)]
    x, y, groups = pt.schedule_rows(events, shadows)
    assert x.shape == (3, 2) and y.shape == (6, 2)
    assert groups.tolist() == [0, 1, 2, 0, 1, 2]


def _row(
    p_c: float,
    p_p: float,
    *,
    stat_c: float = 1.0,
    stat_p: float = 1.0,
    moved: float = 0.001,
    auc: float = 0.9,
    gate: str = "survived",
    locus: str = "correlation",
) -> dict[str, Any]:
    def rule(p: float, stat: float) -> dict[str, Any]:
        return {
            "p": p,
            "statistic": stat,
            "test_b_p": p,
            "phase5": {"p": p, "statistic": 1.0},
            "test_c_auc": auc,
        }

    rejects = period.combined(p_c, p_p) < pt.ALPHA
    return {
        "central": rule(p_c, stat_c),
        "period": rule(p_p, stat_p),
        "combined_p": period.combined(p_c, p_p),
        "carrier": "central" if p_c <= p_p else "period",
        "test_d": {
            label: {"central": moved, "period": moved, "combined": moved}
            for label in pt.perturbations()
        }
        if rejects or p_c < pt.ALPHA
        else None,
        "gate": {w: {"verdict": gate} for w in ("central", "period")},
        "locus": {w: {"locus": locus} for w in ("central", "period")},
    }


FLOORS = {"test_a": 0.5, "test_c": 0.6, "phase5": 0.5}
POOLS = {"central": [0.5] * 99, "period": [0.5] * 99}
OWN = {"central": None, "period": None}


def test_a_period_carried_effect_is_positive_combined_and_not_by_the_central_rule_alone() -> None:
    row = _row(0.4, 0.0001)
    alone = pt.classify(row, POOLS, FLOORS, reading="central", own=OWN)
    both = pt.classify(row, POOLS, FLOORS, reading="combined", own=OWN)
    assert alone["verdict"] == "no_rejection" and alone["carrier"] == "central"
    assert both["carrier"] == "period" and both["verdict"] in pt.POSITIVE
    assert both["outcomes"]["enriched"] is not None


def test_the_period_floor_decides_its_effect_conjunct() -> None:
    # The same p, a statistic under the period floor: Test A is not clean.
    under = pt.classify(_row(0.4, 0.0001, stat_p=0.1), POOLS, FLOORS, reading="combined", own=OWN)
    over = pt.classify(_row(0.4, 0.0001, stat_p=0.9), POOLS, FLOORS, reading="combined", own=OWN)
    assert under["zones"][0] != over["zones"][0] and over["zones"][0] == "clean_rejection"


def test_test_d_reads_the_combination_and_its_absence_where_test_a_rejects_is_refused() -> None:
    fragile = _row(0.4, 0.0001, moved=0.2)
    assert pt.classify(fragile, POOLS, FLOORS, reading="combined", own=OWN)["robust"] is False
    broken = _row(0.4, 0.0001) | {"test_d": None}
    with pytest.raises(ValueError):
        pt.classify(broken, POOLS, FLOORS, reading="combined", own=OWN)


def test_composition_counts_lines_by_hand() -> None:
    raw = {
        "stage": "tree",
        "seed": pt.SEED,
        "floors": FLOORS,
        "geometry": {},
        "schedules": [],
        "extents": [],
        "sets": [],
    }

    def record(s: int, cells: dict[str, Any]) -> dict[str, Any]:
        return {"set": {"set": s, "cells": cells}}

    records = [
        record(
            0,
            {"null": _row(0.6, 0.7), "spread_1": _row(0.4, 0.0001), "window_1": _row(0.0001, 0.6)},
        ),
        record(
            1,
            {"null": _row(0.5, 0.8), "spread_1": _row(0.4, 0.0001), "window_1": _row(0.0001, 0.6)},
        ),
    ]
    got = pt.compose(records, raw)
    assert got["lines"]["level"]["count"] == 0 and got["lines"]["level"]["held"]
    assert got["lines"]["spread"]["rate"] == 1.0 and got["lines"]["spread"]["held"]
    assert got["paired"]["spread_1"] == {"lost": 0, "gained": 2, "n": 2}
    assert got["lines"]["window_lost"]["lost"] == 0
    assert math.isclose(got["cells"]["window_1"]["central"]["positive"]["rate"], 1.0)


@needs_calendar
def test_dropping_an_egg_takes_its_column_out_of_every_tile() -> None:
    plan = _varied(3)

    def draw(e: int, k: int) -> Any:
        return pt.block_stream(plan, 1, 0, "event", 0, e, k)

    kept, dropped = pt.schedule_stats(plan, draw), pt.schedule_stats(plan, draw, drop_egg=4)
    assert not np.allclose(kept.sums, dropped.sums)
    e, schedule = 0, plan.schedules[0]
    windows = np.concatenate(
        [pt.tile_windows(draw(e, k), b.tiles) for k, b in enumerate(schedule.blocks)]
    )
    by_hand, _ = tree.window_features(
        np.ascontiguousarray(np.delete(windows, 4, axis=2)), plan.geometry, with_triples=False
    )
    assert np.allclose(dropped.sums[0], by_hand.sum(axis=0))


def test_test_d_reads_the_combined_p_not_the_central_rule_s() -> None:
    row = _row(0.4, 0.0001)
    for label in row["test_d"]:
        row["test_d"][label] = {
            "central": 0.001,
            "period": 0.2,
            "combined": 0.002 if label != "start+60s" else 0.4,
        }
    assert pt.classify(row, POOLS, FLOORS, reading="combined", own=OWN)["robust"] is False
    carried = _row(0.0001, 0.6)
    for label in carried["test_d"]:
        carried["test_d"][label] = {"central": 0.001, "period": 0.9, "combined": 0.06}
    assert pt.classify(carried, POOLS, FLOORS, reading="central", own=OWN)["robust"] is True
    assert pt.classify(carried, POOLS, FLOORS, reading="combined", own=OWN)["robust"] is False


def test_the_combined_p_is_twice_the_smaller_and_does_not_reject_at_0_03() -> None:
    row = _row(0.03, 0.9)
    assert row["combined_p"] == pytest.approx(0.06)
    assert pt.classify(row, POOLS, FLOORS, reading="combined", own=OWN)["rejects"] is False
    assert pt.classify(row, POOLS, FLOORS, reading="central", own=OWN)["rejects"] is True


@needs_calendar
def test_an_event_of_several_windows_has_one_row_of_sums_and_one_array_of_triples() -> None:
    raw = pt.plan_json("floors", CALENDAR, floors={}, n_null=1, n_effect=0)
    full = pt.read_plan(raw)
    pick = [i for i, s in enumerate(full.schedules) if len(s.blocks) > 1 and s.n_tiles <= 8][:3]
    assert len(pick) == 3
    plan = replace(
        full,
        schedules=tuple(full.schedules[i] for i in pick),
        extents=tuple(full.extents[i] for i in pick),
        geometry=replace(full.geometry, m_events=3, B=99),
    )

    def draw(e: int, k: int) -> Any:
        return pt.block_stream(plan, 1, 0, "event", 0, e, k)

    stats = pt.schedule_stats(plan, draw, with_triples=True)
    assert stats.sums.shape[0] == len(stats.triples) == 3
    assert [t.shape[0] for t in stats.triples] == [s.n_tiles for s in plan.schedules]

    def shadow(j: int) -> Any:
        return lambda e, k: pt.block_stream(plan, 1, 0, "shadow", 0, e, k, j)

    shadows = [pt.schedule_stats(plan, shadow(j), with_triples=True) for j in range(pt.SHADOWS)]
    assert 0.0 < pt.period_phase5(stats, shadows, plan, seed=3)["p"] <= 1.0
