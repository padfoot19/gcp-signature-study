"""The tree with the period rule read by its sign halves (``scripts/study1_parity_tree.py``).

Oracles, by part:

- **The draws**: a push's size typed by hand and its seconds against stage 2's spread; the bursts
  against stage 1's on the same seed, and against intervals drawn again here; a structured block
  against the plain draw scaled by hand.
- **The statistics**: stage 2's own functions on the same draws and seeds for the sums, the whole
  reading, Test B and the gate on the whole statistic; the parity driver's for the halves.
- **The classification**: stage 2's ``classify`` for the two readings it also makes, over rows
  that reach every branch; rows built so one conjunct decides for the two it does not.
- **The reading of a run**: counts and lines worked by hand on hand-built records.
"""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd
import pytest
from scipy.stats import binom

from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.controls.anchor import GCP_ANCHOR_Z0
from gcpsig.controls.phase4_fields import A_W, BURST_EXCESS

_ROOT = Path(__file__).parents[3]
_PATH = _ROOT / "scripts" / "study1_parity_tree.py"

F64 = npt.NDArray[np.float64]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_parity_tree", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_parity_tree"] = module
    spec.loader.exec_module(module)
    return module


driver = _load()
parity = driver.parity
period = driver.period
stage2 = driver.stage2
tree = driver.tree

T0 = pd.Timestamp("2003-06-01T12:00:00", tz="UTC")
#: Twelve one-window events 150 days apart, over 2003 to 2007, and one of two windows.
LENGTHS = (600, 900, 2_000, 2_700, 5_400, 10_800, 3_600, 7_200, 1_800, 900, 4_500, 2_000)
LABELS = ("start-60s", "start+60s", "duration*0.75", "duration*1.25")
NEW_FLOORS = {"test_a_even": 0.5, "test_a_odd": 0.25, "test_c": 0.6, "phase5": 0.5}


def _calendar() -> list[EventWindow]:
    windows = [
        EventWindow(
            event_id=i,
            start=T0 + pd.Timedelta(days=150 * i),
            end=T0 + pd.Timedelta(days=150 * i, seconds=length),
        )
        for i, length in enumerate(LENGTHS)
    ]
    for day, length in enumerate((1_800, 3_600)):
        start = T0 + pd.Timedelta(days=2_500 + day)
        windows.append(
            EventWindow(event_id=99, start=start, end=start + pd.Timedelta(seconds=length))
        )
    return windows


def _raw(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    stage: str,
    replicates: dict[str, tuple[int, int]],
    floors: dict[str, float] | None = None,
) -> dict[str, Any]:
    calendar = tmp_path / "calendar.json"
    calendar.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(driver, "load_main_set_calendar", lambda path: _calendar())
    raw: dict[str, Any] = driver.plan_json(
        stage,
        calendar,
        floors=({} if stage == "floors" else NEW_FLOORS) if floors is None else floors,
        replicates=replicates,
    )
    return raw


def _plans(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    stage: str = "tree",
    replicates: dict[str, tuple[int, int]] | None = None,
    b: int = 199,
) -> dict[str, Any]:
    raw = _raw(monkeypatch, tmp_path, stage, replicates or {"plain": (2, 1), "structured": (2, 1)})
    return {
        family: replace(plan, geometry=replace(plan.geometry, B=b))
        for family, plan in driver.read_plan(raw).items()
    }


@pytest.fixture
def plans(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict[str, Any]:
    return _plans(monkeypatch, tmp_path)


@pytest.fixture
def quick_c(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test C replaced by the share of the two samples' first coordinates: its cost is not ours."""

    def fake(x: F64, y: F64, **kwargs: Any) -> SimpleNamespace:
        return SimpleNamespace(full_signature_auc=0.5 + 0.01 * float(x.shape[0] > 0))

    monkeypatch.setattr(driver, "run_test_c_on_features", fake)


# --------------------------------------------------------------------------------------
# The design, as the docstring states it
# --------------------------------------------------------------------------------------


def test_the_cells_the_sets_and_the_floor_points_are_the_docstring_s() -> None:
    assert driver.SEED == 2026112304
    assert driver.TREE_CELLS == (
        ("null", "plain", "null", 0.0),
        ("spread_1", "plain", "spread", 1.0),
        ("window_1", "plain", "window", 1.0),
        ("hour_1", "plain", "hour", 1.0),
        ("push_spread", "plain", "push_spread", 0.45),
        ("null_structured", "structured", "null", 0.0),
        ("spread_1_structured", "structured", "spread", 1.0),
    )
    assert driver.FLOOR_CELLS == (
        ("spread_floor", "plain", "spread", 0.708),
        ("push_floor", "plain", "push_spread", 0.493),
    )
    # The push's point: 0.45 of Z0 read what the spread cells read at 0.646, and they reach 0.80
    # at 0.708.
    assert driver.PUSH_FLOOR_MULTIPLE == pytest.approx(0.45 * 0.708 / 0.6464, abs=5e-4)
    assert dict(driver.TREE_REPLICATES) == {"plain": (1_200, 400), "structured": (800, 400)}
    assert driver.FLOOR_REPLICATES == 200
    assert dict(driver.NULL_CELL) == {"plain": "null", "structured": "null_structured"}
    assert (driver.N_EGGS, driver.SHADOWS, driver.POWER, driver.TILE) == (30, 5, -0.5, 900)
    assert tree.REGISTERED.B == 10_000


def test_the_readings_the_floors_they_read_and_the_lines_are_the_docstring_s() -> None:
    assert driver.READINGS == ("central", "stage2b", "whole_d", "candidate")
    assert driver.CANDIDATE == "candidate"
    assert driver.FLOOR_KEYS == ("test_a_even", "test_a_odd", "test_c", "phase5")
    # Stage 2a's floors, as its entry of 2026-11-21 records them.
    assert dict(driver.STAGE_2A_FLOORS) == pytest.approx(
        {"test_a": 6.843e-6, "test_c": 0.5358, "phase5": 1.9375e-3}, rel=1e-4
    )
    assert dict(driver.CENTRAL_FLOORS) == {"test_a": 2.587e-4, "test_c": 0.540, "phase5": 2.239e-3}
    assert (driver.TAIL_FLOOR, driver.SPREAD_LINE) == (0.01, 0.80)
    assert (driver.WINDOW_SLACK, driver.DIRECTION_SLACK) == (0.05, 0.05)
    assert driver.POSITIVE == frozenset({"strong_rejection", "suggestive_confirmation"})


def test_a_cell_is_placed_by_its_stage() -> None:
    assert driver.cell_index("tree", "push_spread") == 4
    assert driver.cell_index("floors", "push_floor") == 1
    with pytest.raises(ValueError):
        driver.cell_index("floors", "spread_1")
    with pytest.raises(ValueError):
        driver.cells_of("stage_3")


# --------------------------------------------------------------------------------------
# The draws
# --------------------------------------------------------------------------------------


def test_a_push_is_parity_s_inside_the_block_and_goes_on_into_registered_margins(
    plans: dict[str, Any],
) -> None:
    plan = plans["plain"]
    for e, schedule in enumerate(plan.schedules):
        for k in range(len(schedule.blocks)):
            shift = driver.push_extended(0.45, schedule, k, plan.extents[e][k])
            inside = parity.push_block("push_spread", 0.45, schedule, k, 30)
            assert np.array_equal(shift[driver.MARGIN : driver.MARGIN + inside.size], inside)
            first, end = plan.extents[e][k]
            seconds = np.arange(shift.size) - driver.MARGIN
            registered = (seconds >= first) & (seconds < end)
            # Every egg raised by s moves the network z by s √30; over the S registered seconds
            # the event's mean z is 0.45 Z0.
            size = 0.45 * GCP_ANCHOR_Z0 / math.sqrt(30 * schedule.registered_seconds)
            assert np.allclose(shift[registered], size) and np.all(shift[~registered] == 0.0)
    # The 600-s event's one tile is longer than it: its margins are not registered.
    assert plan.schedules[0].registered_seconds == 600
    assert (
        np.count_nonzero(driver.push_extended(1.0, plan.schedules[0], 0, plan.extents[0][0])) == 600
    )


def test_the_bursts_are_stage_1_s_where_there_is_no_margin(
    monkeypatch: pytest.MonkeyPatch, plans: dict[str, Any]
) -> None:
    # Twenty a day, so every schedule holds some.
    monkeypatch.setattr(driver, "BURST_RATE_PER_DAY", 20.0)
    monkeypatch.setattr(period, "BURST_RATE_PER_DAY", 20.0)
    held = 0
    for seed, schedule in enumerate(plans["plain"].schedules):
        theirs = period.burst_seconds(schedule, np.random.default_rng(seed))
        last = schedule.blocks[-1]
        for block, mask in zip(schedule.blocks, theirs, strict=True):
            mine = driver.burst_mask(
                block.offset,
                900 * block.tiles,
                last.offset + 900 * last.tiles,
                np.random.default_rng(seed),
            )
            assert np.array_equal(mine, mask)
            held += int(mask.sum())
    assert held > 0


def test_a_block_s_multiplier_is_its_year_term_and_the_bursts_of_its_schedule_s_line(
    monkeypatch: pytest.MonkeyPatch, plans: dict[str, Any]
) -> None:
    # Three a day of six hours each: about half of all seconds lie in one.
    monkeypatch.setattr(driver, "BURST_RATE_PER_DAY", 3.0)
    schedule = plans["plain"].schedules[-1]
    assert len(schedule.blocks) == 2
    last = schedule.blocks[-1]
    horizon = 7 * 86_400 + last.offset + 900 * last.tiles + driver.MARGIN
    seen: set[bool] = set()
    masks = []
    for seed in range(12):
        seq = np.random.SeedSequence(seed)
        # The line's bursts, drawn again here in the order the driver draws them.
        rng = np.random.default_rng(seq)
        count = int(rng.poisson(horizon * 3.0 / 86_400.0))
        starts = rng.integers(0, horizon, size=count) - 7 * 86_400
        ends = starts + rng.exponential(6 * 3_600.0, size=count).astype(np.int64) + 1
        for k, block in enumerate(schedule.blocks):
            got = driver.structure_multiplier(schedule, k, 2.0, seq)
            assert got.shape == (900 * block.tiles + 2 * driver.MARGIN,)
            line = block.offset - driver.MARGIN + np.arange(got.size)
            inside = np.zeros(got.size, dtype=bool)
            for start, end in zip(starts.tolist(), ends.tolist(), strict=True):
                inside |= (line >= start) & (line < end)
            expected = (1.0 + 2.0 * A_W) * np.where(inside, 1.0 + BURST_EXCESS, 1.0)
            assert np.allclose(got, expected)
            seen |= {bool(v) for v in np.unique(inside)}
            masks.append(inside)
    # Both states occur, and the two blocks of one line do not always share one.
    assert seen == {False, True}
    assert any(a.all() != b.all() for a, b in zip(masks[0::2], masks[1::2], strict=True))
    # Another year term scales it; another seed moves its bursts.
    seq = np.random.SeedSequence(0)
    other = driver.structure_multiplier(schedule, 0, -1.0, seq)
    assert np.allclose(
        other / (1.0 - A_W), driver.structure_multiplier(schedule, 0, 2.0, seq) / (1.0 + 2.0 * A_W)
    )
    assert any(
        not np.array_equal(
            driver.structure_multiplier(schedule, 0, 2.0, np.random.SeedSequence(seed)),
            driver.structure_multiplier(schedule, 0, 2.0, seq),
        )
        for seed in range(1, 12)
    )


def test_a_year_s_term_is_one_draw_a_set() -> None:
    assert driver.year_term(2, 1, 0, 2004) == driver.year_term(2, 1, 0, 2004)
    terms = [driver.year_term(2, 1, s, year) for s in range(40) for year in range(2000, 2016)]
    assert len(set(terms)) == len(terms)
    assert abs(float(np.mean(terms))) < 0.15 and 0.85 < float(np.std(terms)) < 1.15


def test_a_block_drawn_twice_is_the_same_and_a_shadow_is_every_cell_s(
    plans: dict[str, Any],
) -> None:
    for family, plan in plans.items():
        a = driver.block_stream(plan, family, 0, "event", 1, 2, 0)
        assert a.shape == (900 * plan.schedules[2].blocks[0].tiles + 2 * driver.MARGIN, 30)
        assert np.array_equal(a, driver.block_stream(plan, family, 0, "event", 1, 2, 0))
        assert not np.array_equal(a, driver.block_stream(plan, family, 1, "event", 1, 2, 0))
        shadow = driver.block_stream(plan, family, 0, "shadow", 0, 2, 0, 3)
        assert np.array_equal(shadow, driver.block_stream(plan, family, 0, "shadow", 0, 2, 0, 3))
        assert not np.array_equal(
            shadow, driver.block_stream(plan, family, 0, "shadow", 0, 2, 0, 4)
        )
    assert not np.array_equal(
        driver.block_stream(plans["plain"], "plain", 0, "shadow", 0, 2, 0, 3),
        driver.block_stream(plans["structured"], "structured", 0, "shadow", 0, 2, 0, 3),
    )
    with pytest.raises(ValueError):
        driver.block_stream(plans["plain"], "eggs_65", 0, "event", 0, 0, 0)


def test_a_structured_block_is_the_plain_draw_scaled_at_its_event_s_year(
    monkeypatch: pytest.MonkeyPatch, plans: dict[str, Any]
) -> None:
    # A hundred bursts a day of five minutes each, so every block holds some and a burst drawn
    # from another seed would show.
    monkeypatch.setattr(driver, "BURST_RATE_PER_DAY", 100.0)
    monkeypatch.setattr(driver, "BURST_MEAN_SECONDS", 300.0)
    plan = plans["structured"]
    stage, fam, s, e, k = 2, 1, 1, 12, 1
    schedule = plan.schedules[e]
    seconds = 900 * schedule.blocks[k].tiles + 2 * driver.MARGIN
    term = driver.year_term(stage, fam, s, schedule.year)
    # A shadow: the null draw, its own bursts whichever cell reads it.
    raw = period.null_seconds(seconds, 30, driver._seq(stage, fam, s, 2, 0, e, k, 4))
    multiplier = driver.structure_multiplier(
        schedule, k, term, driver._seq(stage, fam, s, 11, 2, 0, 4, e)
    )
    assert np.array_equal(
        driver.block_stream(plan, "structured", s, "shadow", 0, e, k, 4),
        period.scaled(raw, multiplier),
    )
    # An event of the null cell (cell 5), and of the effect cell (cell 6): bursts of its cell's.
    raw = period.null_seconds(seconds, 30, driver._seq(stage, fam, s, 1, 5, e, k, 0))
    multiplier = driver.structure_multiplier(
        schedule, k, term, driver._seq(stage, fam, s, 11, 1, 5, 0, e)
    )
    assert np.array_equal(
        driver.block_stream(plan, "structured", s, "event", 5, e, k), period.scaled(raw, multiplier)
    )
    rho = stage2.rho_extended("spread", 1.0, schedule, k, plan.extents[e][k])
    raw = tree.event_span(rho, 30, driver._int_seed(stage, fam, s, 1, 6, e, k, 0))
    multiplier = driver.structure_multiplier(
        schedule, k, term, driver._seq(stage, fam, s, 11, 1, 6, 0, e)
    )
    assert np.array_equal(
        driver.block_stream(plan, "structured", s, "event", 6, e, k), period.scaled(raw, multiplier)
    )
    # The checks above have power: the seeds of the two cells' events and of the shadow give
    # bursts in different places, so a block scaled by another draw's would not match.
    multipliers = [
        driver.structure_multiplier(schedule, k, term, driver._seq(stage, fam, s, 11, *own, e))
        for own in ((1, 5, 0), (1, 6, 0), (2, 0, 4), (1, 0, 0))
    ]
    for i in range(4):
        for j in range(i):
            assert not np.array_equal(multipliers[i], multipliers[j])


def test_a_plain_block_is_unscaled_and_a_push_cell_draws_its_shift(
    monkeypatch: pytest.MonkeyPatch, plans: dict[str, Any]
) -> None:
    plan = plans["plain"]
    monkeypatch.setattr(period, "scaled", lambda sums, multiplier: sums + np.float32(1_000.0))
    null = driver.block_stream(plan, "plain", 0, "event", 0, 3, 0)
    assert float(null.mean()) == pytest.approx(100.0, abs=1.0)
    marked = driver.block_stream(plans["structured"], "structured", 0, "event", 5, 3, 0)
    assert float(marked.mean()) == pytest.approx(1_100.0, abs=1.0)
    seen: list[F64] = []
    real = parity.push_span

    def spy(shift: F64, n_eggs: int, seed_seq: Any) -> Any:
        seen.append(shift.copy())
        return real(shift, n_eggs, seed_seq)

    monkeypatch.setattr(parity, "push_span", spy)
    driver.block_stream(plan, "plain", 0, "event", 4, 3, 0)
    assert len(seen) == 1
    assert np.array_equal(
        seen[0], driver.push_extended(0.45, plan.schedules[3], 0, plan.extents[3][0])
    )
    driver.block_stream(plan, "plain", 0, "event", 1, 3, 0)
    driver.block_stream(plan, "plain", 0, "shadow", 4, 3, 0)
    assert len(seen) == 1


def test_plain_baselines_are_stage_2_s_and_structured_ones_are_scaled_event_by_event(
    monkeypatch: pytest.MonkeyPatch, plans: dict[str, Any]
) -> None:
    plain = plans["plain"]

    def seq() -> np.random.SeedSequence:
        # Spawning advances a SeedSequence, so each call is given a fresh one.
        return np.random.SeedSequence(21)

    mine, tri = driver.baselines(plain, "plain", 675, seq(), with_triples=True)
    theirs, their_tri = tree.baselines(plain.geometry, 675, seq(), with_triples=True)
    assert np.array_equal(mine, theirs) and np.array_equal(tri, their_tri)

    calls: list[tuple[tuple[int, ...], F64]] = []

    def marked(sums: Any, multiplier: F64) -> Any:
        calls.append((sums.shape, multiplier.copy()))
        return np.asarray(sums + np.float32(1_000.0), dtype=np.float32)

    def features(sums: Any, geometry: Any, *, with_triples: bool) -> Any:
        # Each window's feature is its place in its draw, so the row order can be read.
        out = np.zeros((sums.shape[0], 1_364))
        out[:, 0] = np.arange(sums.shape[0])
        out[:, 1] = sums.mean(axis=(1, 2))
        return out, (np.tile(out[:, :1], (1, 3)) if with_triples else None)

    monkeypatch.setattr(period, "scaled", marked)
    monkeypatch.setattr(tree, "window_features", features)
    structured = plans["structured"]
    y, tri = driver.baselines(structured, "structured", 1_125, seq(), with_triples=True)
    m = structured.geometry.m_events
    assert y.shape == (10 * m, 1_364) and tri is not None and tri.shape == (10 * m, 3)
    # Event i's ten baselines are rows 10 i to 10 i + 9: one from each draw, each window i.
    assert y[:, 0].tolist() == [float(i) for i in range(m) for _ in range(10)]
    assert tri[:, 0].tolist() == y[:, 0].tolist()
    assert np.all(y[:, 1] > 1_090.0) and np.all(y[:, 1] < 1_110.0)
    assert len(calls) == 10 and all(shape == (m, 1_125, 30) for shape, _ in calls)
    multipliers = np.concatenate([multiplier for _, multiplier in calls])
    assert multipliers.shape == (10 * m, 1_125)
    # Each baseline has a year term of its own: its first second's value over the burst factor.
    base = np.unique(np.round(multipliers.min(axis=1), 12))
    assert base.size > 9 * m
    # Their median, a year term's, is a standard normal's: a burst over a whole window is rare.
    assert abs(float(np.median((multipliers.min(axis=1) - 1.0) / A_W))) < 0.35
    assert driver.baselines(structured, "structured", 900, seq(), with_triples=False)[1] is None
    # A hundred bursts a day of five minutes each put an edge inside most windows of 1,125 s: a
    # row's seconds then differ by exactly the excess.
    monkeypatch.setattr(driver, "BURST_RATE_PER_DAY", 100.0)
    monkeypatch.setattr(driver, "BURST_MEAN_SECONDS", 300.0)
    calls.clear()
    driver.baselines(structured, "structured", 1_125, seq(), with_triples=False)
    rows = np.concatenate([multiplier for _, multiplier in calls])
    ratio = rows.max(axis=1) / rows.min(axis=1)
    assert np.mean(np.isclose(ratio, 1.0 + BURST_EXCESS)) > 0.5
    assert np.all(np.isclose(ratio, 1.0) | np.isclose(ratio, 1.0 + BURST_EXCESS))


# --------------------------------------------------------------------------------------
# The statistics
# --------------------------------------------------------------------------------------


#: The plan and event draw the last :func:`_stats` call read, for checks made by hand.
_STATS_PLAN: dict[str, Any] = {}


def _stats(
    plan: Any, family: str, s: int = 0, cell: int = 1
) -> tuple[Any, list[Any], Any, list[Any]]:
    """One set's event and shadow statistics, by this driver and by stage 2 on the same draws."""

    def event(e: int, k: int) -> Any:
        return driver.block_stream(plan, family, s, "event", cell, e, k)

    def shadow(j: int) -> Callable[[int, int], Any]:
        return lambda e, k: driver.block_stream(plan, family, s, "shadow", 0, e, k, j)

    mine = driver.schedule_stats(plan, event, with_triples=True)
    theirs = stage2.schedule_stats(plan, event, with_triples=True)
    _STATS_PLAN.update(plan=plan, draw=event)
    return (
        mine,
        [driver.schedule_stats(plan, shadow(j)) for j in range(5)],
        theirs,
        [stage2.schedule_stats(plan, shadow(j)) for j in range(5)],
    )


@pytest.fixture
def stats(plans: dict[str, Any]) -> tuple[Any, list[Any], Any, list[Any]]:
    return _stats(plans["plain"], "plain")


def test_a_schedule_s_sums_are_stage_2_s_and_its_squares_are_kept_by_group(
    stats: tuple[Any, list[Any], Any, list[Any]],
) -> None:
    mine, _, theirs, _ = stats
    assert np.array_equal(mine.sums, theirs.sums) and np.array_equal(mine.means, theirs.means)
    assert all(np.array_equal(a, b) for a, b in zip(mine.triples, theirs.triples, strict=True))
    assert mine.squares.shape == (13, 10)
    # A schedule's squares by group, by hand: its tiles' features reordered by the parity
    # driver's order, each group's squared norm summed over the tiles.
    plan, draw = _STATS_PLAN["plan"], _STATS_PLAN["draw"]
    for e in (0, 12):
        tiles = np.concatenate(
            [
                stage2.tile_windows(draw(e, k), block.tiles)
                for k, block in enumerate(plan.schedules[e].blocks)
            ]
        )
        features = tree.window_features(tiles, plan.geometry, with_triples=False)[0]
        features = features[:, driver.ORDER]
        by_hand = [float((features[:, a:b] ** 2).sum()) for a, b in driver.SLICES]
        assert mine.squares[e] == pytest.approx(by_hand, rel=1e-12)
    # A level's two groups add to stage 2's square for the level.
    assert np.allclose(mine.squares[:, 0::2] + mine.squares[:, 1::2], theirs.squares, rtol=1e-12)
    assert np.all(mine.squares[:, 2:] > 0.0)


def test_the_period_reading_is_stage_2_s_whole_and_the_parity_driver_s_halves(
    plans: dict[str, Any], stats: tuple[Any, list[Any], Any, list[Any]]
) -> None:
    plan = plans["plain"]
    events, shadows, their_events, their_shadows = stats
    obs, perm = driver.period_groups(events, shadows, plan, seed=7, n_perm=199)
    assert perm is not None and obs.shape == (10,) and perm.shape == (199, 10)
    mine = driver.period_reading(obs, perm)
    their_obs, their_perm = stage2.period_levels(
        their_events, their_shadows, plan, seed=7, n_perm=199
    )
    whole = stage2.read_a_b(their_obs, their_perm, 5)
    assert mine["p"]["whole"] == whole["p"] and mine["test_b_p"] == whole["test_b_p"]
    assert mine["statistic"]["whole"] == pytest.approx(whole["statistic"], rel=1e-9)
    stack = np.stack([events.sums, *(s.sums for s in shadows)], axis=1)[:, :, driver.ORDER]
    stack_sq = np.stack([events.squares, *(s.squares for s in shadows)], axis=1)
    tiles = np.asarray([s.n_tiles for s in plan.schedules], dtype=np.int64)
    halves = parity.period_parity(stack, stack_sq, tiles, driver.SLICES, n_perm=199, seed=7)
    assert mine["p"] == halves["p"] and mine["statistic"] == halves["statistic"]
    assert driver.part_statistics(obs) == pytest.approx(mine["statistic"])
    # Without permutations only the observed groups come back; a kept subset reads fewer events.
    assert driver.period_groups(events, shadows, plan, seed=7)[1] is None
    keep = np.arange(13) != 5
    fewer = driver.period_groups(events, shadows, plan, seed=7, keep=keep)[0]
    their_fewer = stage2.period_levels(their_events, their_shadows, plan, seed=7, keep=keep)[0]
    assert fewer[0::2] + fewer[1::2] == pytest.approx(their_fewer, rel=1e-9)


def test_the_parts_are_the_groups_at_their_level_s_weight() -> None:
    groups = np.array([4.0, 8.0, 16.0, 32.0, 64.0, 128.0, 256.0, 512.0, 1024.0, 2048.0])
    # c²ⁿ at c = 0.5: 1/4, 1/16, 1/64, 1/256, 1/1024.
    assert driver.part_statistics(groups) == {"whole": 15.0, "even": 5.0, "odd": 10.0}


def test_the_gate_on_the_whole_statistic_is_stage_2_s_and_each_half_reads_its_own_floor(
    plans: dict[str, Any], stats: tuple[Any, list[Any], Any, list[Any]]
) -> None:
    plan = plans["plain"]
    events, shadows, their_events, their_shadows = stats

    def without(make: Any, egg: int) -> Any:
        return make(
            plan, lambda e, k: driver.block_stream(plan, "plain", 0, "event", 1, e, k), drop_egg=egg
        )

    floors = {"whole": 1e-9, "even": 2e-9, "odd": 3e-9}
    reports = driver.period_gate(
        plan,
        events,
        shadows,
        [without(driver.schedule_stats, egg) for egg in range(30)],
        floors=floors,
        rng=np.random.default_rng(9),
    )
    theirs = stage2.period_gate(
        plan,
        their_events,
        their_shadows,
        [without(stage2.schedule_stats, egg) for egg in range(30)],
        floor=1e-9,
        rng=np.random.default_rng(9),
    )
    mine = stage2.gate_row(reports["whole"])
    assert mine["verdict"] == stage2.gate_row(theirs)["verdict"]
    assert mine["es_full"] == pytest.approx(theirs.es_full, rel=1e-9)
    assert [(s.family, s.name, s.event_window_share) for s in reports["whole"].subsets] == [
        (s.family, s.name, s.event_window_share) for s in theirs.subsets
    ]
    assert [s.es_without for s in reports["whole"].subsets] == pytest.approx(
        [s.es_without for s in theirs.subsets], rel=1e-9, abs=1e-18
    )
    full = driver.part_statistics(driver.period_groups(events, shadows, plan, seed=0)[0])
    assert set(reports) == {"whole", "even", "odd"}
    for part, report in reports.items():
        assert report.es_full == pytest.approx(full[part]) and report.es_floor == floors[part]
    # A subset's parts add as the whole's do.
    for whole, even, odd in zip(
        reports["whole"].subsets, reports["even"].subsets, reports["odd"].subsets, strict=True
    ):
        assert even.es_without + odd.es_without == pytest.approx(
            whole.es_without, rel=1e-9, abs=1e-18
        )
        assert even.name == odd.name == whole.name


# --------------------------------------------------------------------------------------
# A set
# --------------------------------------------------------------------------------------


def _strong(monkeypatch: pytest.MonkeyPatch) -> None:
    """Effects large enough to reject on thirteen events, at the cells' own places and shapes."""
    monkeypatch.setattr(
        driver,
        "TREE_CELLS",
        (
            ("null", "plain", "null", 0.0),
            ("spread_1", "plain", "spread", 60.0),
            ("window_1", "plain", "window", 60.0),
            ("hour_1", "plain", "hour", 1.0),
            ("push_spread", "plain", "push_spread", 40.0),
            ("null_structured", "structured", "null", 0.0),
            ("spread_1_structured", "structured", "spread", 60.0),
        ),
    )


def test_a_floors_set_holds_both_cells_readings_and_nothing_of_the_tree(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, quick_c: None
) -> None:
    plan = _plans(monkeypatch, tmp_path, "floors", {"plain": (2, 2)})["plain"]
    row = driver.run_set(plan, "plain", 1)
    assert (row["family"], row["set"]) == ("plain", 1)
    assert list(row["cells"]) == ["spread_floor", "push_floor"]
    for cell in row["cells"].values():
        assert set(cell) == {"central", "period"}
        assert set(cell["period"]["p"]) == {"whole", "even", "odd", "maxt"}
        assert set(cell["period"]["statistic"]) == {"whole", "even", "odd"}
        assert {"test_b_p", "phase5", "test_c_auc"} <= set(cell["period"])
        assert {"p", "statistic", "test_b_p", "phase5", "test_c_auc"} <= set(cell["central"])
    json.dumps(row)


#: The flow test's p-values by cell: the central rule's, and the period rule's (whole, even, odd);
#: then the same under every perturbation.
FLOW_P: dict[int, tuple[float, tuple[float, float, float]]] = {
    0: (0.9, (0.9, 0.9, 0.9)),  # null: nothing rejects
    1: (0.9, (0.9, 0.001, 0.9)),  # spread_1: the pair carries on the even half
    2: (0.001, (0.9, 0.9, 0.9)),  # window_1: the central rule carries; the combination rejects
    3: (0.03, (0.9, 0.9, 0.9)),  # hour_1: the central rule alone rejects, at 0.06 combined
    4: (0.9, (0.004, 0.9, 0.9)),  # push_spread: the whole carries, the pair does not reject
    5: (0.004, (0.9, 0.002, 0.9)),  # null_structured: a tie at 0.004, the central rule carries
    6: (0.02, (0.9, 0.9, 0.001)),  # spread_1_structured: both reject; the pair carries, odd
}
FLOW_MOVED: dict[int, tuple[float, tuple[float, float, float]]] = {
    cell: (min(1.0, 3.0 * c), (min(1.0, 3.0 * w), min(1.0, 3.0 * e), min(1.0, 3.0 * o)))
    for cell, (c, (w, e, o)) in FLOW_P.items()
}


def _flow_set(
    monkeypatch: pytest.MonkeyPatch, plan: Any, family: str, source: Any = None
) -> tuple[dict[str, Any], dict[str, list[Any]]]:
    """Run a set with every test replaced by one reading its p-values from :data:`FLOW_P`.

    An event's stream holds its cell's index plus one at every second and a shadow's zero, and a
    window's feature is its mean, so each replaced test can tell which cell it reads. A baseline's
    feature is its seed's tag, 3 for the unperturbed contrast and 4 for a perturbation's: the two
    start shifts keep 900 s, so the duration cannot tell them apart.
    """
    seen: dict[str, list[Any]] = {"dropped": [], "central_gate": [], "period_gate": []}

    def stream(
        plan: Any, family: str, s: int, kind: str, cell: int, e: int, k: int, j: int = 0
    ) -> Any:
        seconds = 900 * plan.schedules[e].blocks[k].tiles + 2 * driver.MARGIN
        return np.full((seconds, 30), 0.0 if kind == "shadow" else float(cell + 1), np.float32)

    def features(sums: Any, geometry: Any, *, with_triples: bool) -> Any:
        out = np.zeros((sums.shape[0], 1_364))
        out[:, 0] = sums.astype(np.float64).mean(axis=(1, 2))
        return out, (np.zeros((sums.shape[0], 3)) if with_triples else None)

    def baselines(
        plan: Any, family: str, duration: int, seed_seq: Any, *, with_triples: bool
    ) -> Any:
        seen.setdefault("baselines", []).append((duration, int(seed_seq.entropy[4])))
        y = np.zeros((10 * len(plan.schedules), 1_364))
        y[:, 0] = float(seed_seq.entropy[4])
        return y, (np.zeros((y.shape[0], 3)) if with_triples else None)

    def central(x: F64, y: F64, plan: Any, seed: int) -> dict[str, Any]:
        cell = round(float(x[0, 0])) - 1
        p = FLOW_P[cell][0] if y[0, 0] == 3.0 else FLOW_MOVED[cell][0]
        return {"p": p, "statistic": 1.0, "levels": [0.2] * 5, "test_b_p": 0.5}

    def groups(
        events: Any, shadows: Any, plan: Any, *, seed: int, keep: Any = None, n_perm: Any = None
    ) -> Any:
        cell = round(float(events.sums[0, 0]) / plan.schedules[0].n_tiles) - 1
        return np.full(10, float(cell)), (np.zeros((3, 10)) if n_perm else None)

    def reading(observed: F64, permuted: F64) -> dict[str, Any]:
        whole, even, odd = FLOW_P[int(observed[0])][1]
        return {
            "p": {"whole": whole, "even": even, "odd": odd, "maxt": min(1.0, 2 * min(even, odd))},
            "statistic": {"whole": 1.0, "even": 1.0, "odd": 1.0},
            "groups": [0.1] * 10,
            "test_b_p": 0.5,
        }

    def moved(observed: F64, permuted: F64) -> dict[str, Any]:
        whole, even, odd = FLOW_MOVED[int(observed[0])][1]
        return {"p": {"whole": whole, "even": even, "odd": odd}}

    real_stats = driver.schedule_stats

    def stats(plan: Any, draw: Any, **kwargs: Any) -> Any:
        if kwargs.get("drop_egg") is not None:
            seen["dropped"].append(kwargs["drop_egg"])
        seen.setdefault("stats_schedules", []).append(len(plan.schedules))
        return real_stats(plan, draw, **kwargs)

    def central_gate(x: Any, y: Any, sums: Any, **kwargs: Any) -> dict[str, Any]:
        seen["central_gate"].append(kwargs["floor"])
        return {"floor": kwargs["floor"]}

    def period_gate(
        plan: Any, events: Any, shadows: Any, without: Any, *, floors: Any, rng: Any
    ) -> Any:
        seen["period_gate"].append((len(without), dict(floors)))
        seen.setdefault("period_gate_schedules", []).append(len(plan.schedules))
        return {part: {"floor": floor} for part, floor in floors.items()}

    monkeypatch.setattr(driver, "block_stream", stream)
    monkeypatch.setattr(tree, "window_features", features)
    monkeypatch.setattr(driver, "baselines", baselines)
    monkeypatch.setattr(stage2, "central_a_b", central)
    monkeypatch.setattr(driver, "period_groups", groups)
    monkeypatch.setattr(driver, "period_reading", reading)
    monkeypatch.setattr(parity, "read_parity", moved)
    monkeypatch.setattr(driver, "schedule_stats", stats)
    monkeypatch.setattr(stage2, "central_phase5", lambda *a: {"p": 0.5, "statistic": 1.0})
    monkeypatch.setattr(stage2, "period_phase5", lambda *a: {"p": 0.5, "statistic": 1.0})
    monkeypatch.setattr(
        driver, "run_test_c_on_features", lambda *a, **kw: SimpleNamespace(full_signature_auc=0.5)
    )
    monkeypatch.setattr(tree, "gate", central_gate)
    monkeypatch.setattr(driver, "period_gate", period_gate)
    monkeypatch.setattr(stage2, "gate_row", lambda report: {"verdict": "survived", **report})
    monkeypatch.setattr(
        stage2,
        "locus_row",
        lambda *a: {"locus": "correlation", "level_2_share": 0.6, "level_5_share": 0.0},
    )
    return driver.run_set(plan, family, 0, source=source), seen


class _Recording:
    """The default source, recording every read it is asked for; its period rule on ``rows``."""

    def __init__(self, plan: Any, family: str, s: int, rows: Any = None) -> None:
        self.inner = driver.TreeSource(plan, family, s)
        self.period_events = rows
        self.events: list[tuple[int, int, int]] = []
        self.shadows: list[tuple[int, int, int]] = []
        self.asked: list[tuple[int, int]] = []

    def index(self, name: str) -> int:
        return int(self.inner.index(name))

    def seq(self, *parts: int) -> Any:
        return self.inner.seq(*parts)

    def event(self, cell: int, e: int, k: int) -> Any:
        self.events.append((cell, e, k))
        return self.inner.event(cell, e, k)

    def shadow(self, j: int, e: int, k: int) -> Any:
        self.shadows.append((j, e, k))
        return self.inner.shadow(j, e, k)

    def baselines(self, offset: int, duration: int, seed_seq: Any, *, with_triples: bool) -> Any:
        self.asked.append((offset, duration))
        return self.inner.baselines(offset, duration, seed_seq, with_triples=with_triples)


def test_the_seam_reads_every_draw_through_the_source_and_moves_the_baselines_it_asks_for(
    monkeypatch: pytest.MonkeyPatch, plans: dict[str, Any]
) -> None:
    """A source passed in is read for every block and baseline, and the default is the same set.

    Oracle: the set read with no source; the baselines a perturbation reads are asked for at its
    own (offset, duration), production's ``test_d._perturbed_span`` through stage 2, once each.
    """
    plan = plans["plain"]
    default, _ = _flow_set(monkeypatch, plan, "plain")
    source = _Recording(plan, "plain", 0)
    passed, _ = _flow_set(monkeypatch, plan, "plain", source)
    assert passed["cells"] == default["cells"]
    assert source.asked == [(0, 900), *stage2.perturbations().values()]
    n = len(plan.schedules)
    assert {e for _, e, _ in source.shadows} == set(range(n))
    assert {e for _, e, _ in source.events} == set(range(n))


def test_a_source_s_period_events_are_the_only_schedules_the_period_rule_reads(
    monkeypatch: pytest.MonkeyPatch, plans: dict[str, Any]
) -> None:
    """With one schedule left out of the period rule, every period reading reads the others only.

    Its events, shadows, moved schedules and leave-one-egg-out rosters hold one schedule fewer and
    never read the one left out, which the central rule still reads, at its central block only.
    """
    plan = plans["plain"]
    n, out = len(plan.schedules), 5
    rows = tuple(e for e in range(n) if e != out)
    source = _Recording(plan, "plain", 0, rows)
    row, seen = _flow_set(monkeypatch, plan, "plain", source)
    assert seen["stats_schedules"] and set(seen["stats_schedules"]) == {n - 1}
    assert seen["period_gate_schedules"] and set(seen["period_gate_schedules"]) == {n - 1}
    assert {e for _, e, _ in source.shadows} == set(rows)
    central = plan.schedules[out].central_block
    assert {k for _, e, k in source.events if e == out} == {central}
    assert {e for _, e, _ in source.events} == set(range(n))
    # Every cell's period reading, Test D and gate are still made.
    assert row["cells"]["spread_1"]["gate"]["period"]
    assert row["cells"]["spread_1"]["test_d"]["start-60s"]["period"] is not None


#: The parity tree's set before the seam (``run_set`` at d17d4f41) on :func:`_seam_plans`' plans.
_PRESEAM = _ROOT / "tests" / "fixtures" / "parity_tree_preseam_cells.json"


def _same(a: Any, b: Any, path: str = "") -> list[str]:
    """Return where two records differ: exactly, but a float to 1e-9 of its size."""
    if isinstance(a, dict) and isinstance(b, dict):
        if set(a) != set(b):
            return [f"{path}: keys {sorted(set(a) ^ set(b))}"]
        return [d for k in a for d in _same(a[k], b[k], f"{path}/{k}")]
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{path}: lengths {len(a)} and {len(b)}"]
        return [
            d
            for i, (x, y) in enumerate(zip(a, b, strict=True))
            for d in _same(x, y, f"{path}[{i}]")
        ]
    if isinstance(a, float) and isinstance(b, float) and not isinstance(a, bool):
        return [] if math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-15) else [f"{path}: {a} != {b}"]
    return [] if a == b else [f"{path}: {a!r} != {b!r}"]


@pytest.mark.slow
def test_the_default_source_draws_what_run_set_drew_before_the_seam(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``run_set`` with no source against its own output before the seam was cut.

    Oracle: the fixture, written by ``run_set`` at d17d4f41 (the commit before the seam) on this
    plan: :func:`_strong`'s cells, so Test D, the central gate and the locus run, one set a family,
    B = 199, and Test C replaced by a fixed function of its two samples' first coordinate. On the
    machine that wrote it the output after the cut was byte-identical. A stored R35 record (set
    560, written on Vanda) was re-run through the cut driver too, outside the suite, since records
    live under ``results/``; its result is in ``docs/drafts/outcome1_joint_reach_design.md``. Read
    here exactly, but a float to 1e-9 of its size: another BLAS kernel may move a last bit.
    """
    _strong(monkeypatch)

    def fake_c(x: F64, y: F64, **kwargs: Any) -> SimpleNamespace:
        auc = 0.5 + 1e-3 * float(x[:, 0].sum() - y[:, 0].mean() * x.shape[0])
        return SimpleNamespace(full_signature_auc=auc)

    monkeypatch.setattr(driver, "run_test_c_on_features", fake_c)
    plans = _plans(monkeypatch, tmp_path, "tree", {"plain": (1, 1), "structured": (1, 1)})
    expected = json.loads(_PRESEAM.read_text(encoding="utf-8"))
    for family in ("plain", "structured"):
        cells = json.loads(json.dumps(driver.run_set(plans[family], family, 0)["cells"]))
        assert not _same(cells, expected[family]), _same(cells, expected[family])[:10]


def test_each_rejection_is_followed_by_test_d_and_the_gate_of_the_rule_that_carries_it(
    monkeypatch: pytest.MonkeyPatch, plans: dict[str, Any]
) -> None:
    for family, carried in (
        ("plain", ("spread_1", "push_spread")),
        ("structured", ("spread_1_structured",)),
    ):
        row, seen = _flow_set(monkeypatch, plans[family], family)
        cells = row["cells"]
        names = [c[0] for c in driver.TREE_CELLS if c[1] == family]
        assert list(cells) == names
        for name, cell in cells.items():
            index = driver.cell_index("tree", name)
            p_c, (whole, even, odd) = FLOW_P[index]
            assert cell["central"]["p"] == p_c and cell["period"]["p"]["even"] == even
            combinations = [
                period.combined(p_c, whole),
                period.combined(p_c, parity.pair(even, odd)),
            ]
            rejects = min(combinations) < 0.05
            # Test D runs where either rule's rejection would be read; the period rule is moved
            # only where a combination rejects, and every value is the perturbation's own.
            if p_c >= 0.05 and not rejects:
                assert cell["test_d"] is None
            else:
                assert list(cell["test_d"]) == list(LABELS)
                c, (w, e, o) = FLOW_MOVED[index]
                for values in cell["test_d"].values():
                    assert values["central"] == c
                    assert values["period"] == (
                        {"whole": w, "even": e, "odd": o} if rejects else None
                    )
            assert ("central" in cell["gate"]) is (p_c < 0.05) is ("central" in cell["locus"])
            assert ("period" in cell["gate"]) is (name in carried) is ("period" in cell["locus"])
            if name in carried:
                assert cell["gate"]["period"] == {
                    "whole": {"verdict": "survived", "floor": driver.STAGE_2A_FLOORS["test_a"]},
                    "even": {"verdict": "survived", "floor": NEW_FLOORS["test_a_even"]},
                    "odd": {"verdict": "survived", "floor": NEW_FLOORS["test_a_odd"]},
                }
            if "central" in cell["gate"]:
                assert cell["gate"]["central"]["floor"] == driver.CENTRAL_FLOORS["test_a"]
            # The record holds what every reading reads.
            for reading in driver.READINGS:
                driver.classify(
                    cell, {w: [0.5] * 200 for w in driver.RULES}, NEW_FLOORS, reading=reading
                )
        # The unperturbed contrast's baselines are 900 s; a perturbation's its own duration.
        drawn = seen["baselines"]
        assert [d for d, tag in drawn if tag == 3] == [900]
        assert sorted(d for d, tag in drawn if tag == 4) == [675, 900, 900, 1_125]
        # Thirty eggs are dropped once for each rejection the period rule carries, and only then.
        assert seen["dropped"] == list(range(30)) * len(carried)
        assert [n for n, _ in seen["period_gate"]] == [30] * len(carried)
        assert len(seen["central_gate"]) == sum(
            FLOW_P[driver.cell_index("tree", n)][0] < 0.05 for n in names
        )
    # The readings that carry, as the table above sets them.
    pools = {w: [0.5] * 200 for w in driver.RULES}
    row, _ = _flow_set(monkeypatch, plans["plain"], "plain")
    spread = driver.classify(row["cells"]["spread_1"], pools, NEW_FLOORS, reading="candidate")
    assert (spread["carrier"], spread["part"], spread["rejects"]) == ("period", "even", True)
    push = row["cells"]["push_spread"]
    assert driver.classify(push, pools, NEW_FLOORS, reading="candidate")["rejects"] is False
    assert driver.classify(push, pools, NEW_FLOORS, reading="whole_d")["carrier"] == "period"
    row, _ = _flow_set(monkeypatch, plans["structured"], "structured")
    both = driver.classify(
        row["cells"]["spread_1_structured"], pools, NEW_FLOORS, reading="candidate"
    )
    assert (both["carrier"], both["part"]) == ("period", "odd")


@pytest.mark.slow
def test_a_real_tree_set_records_what_every_reading_reads(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, quick_c: None
) -> None:
    _strong(monkeypatch)
    plan = _plans(monkeypatch, tmp_path, "tree", {"plain": (1, 1)})["plain"]
    row = driver.run_set(plan, "plain", 0)
    followed = 0
    for cell in row["cells"].values():
        p_c, per = cell["central"]["p"], cell["period"]["p"]
        pair = parity.pair(per["even"], per["odd"])
        combined = min(period.combined(p_c, per["whole"]), period.combined(p_c, pair))
        assert (cell["test_d"] is not None) == (p_c < 0.05 or combined < 0.05)
        if cell["test_d"] is not None:
            followed += 1
            for values in cell["test_d"].values():
                assert 0.0 < values["central"] <= 1.0
                assert (values["period"] is not None) == (combined < 0.05)
        assert ("central" in cell["gate"]) == (p_c < 0.05)
        carries = any(period.combined(p_c, p) < 0.05 and p < p_c for p in (per["whole"], pair))
        assert ("period" in cell["gate"]) == carries
        for reading in driver.READINGS:
            driver.classify(
                cell, {w: [0.5] * 300 for w in driver.RULES}, NEW_FLOORS, reading=reading
            )
    # The effects at sixty times their size reject on thirteen events.
    assert followed >= 3
    json.dumps(row)


def test_a_set_follows_its_seed_and_its_family(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, quick_c: None
) -> None:
    plans = _plans(monkeypatch, tmp_path, "tree", {"plain": (2, 0), "structured": (2, 2)})
    a = driver.run_set(plans["plain"], "plain", 0)
    assert a["cells"] == driver.run_set(plans["plain"], "plain", 0)["cells"]
    assert a["cells"] != driver.run_set(plans["plain"], "plain", 1)["cells"]
    assert list(a["cells"]) == ["null"]
    structured = driver.run_set(plans["structured"], "structured", 0)
    assert list(structured["cells"]) == ["null_structured", "spread_1_structured"]
    assert structured["cells"]["null_structured"]["central"] != a["cells"]["null"]["central"]


@pytest.mark.slow
def test_a_real_set_with_test_c_runs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    plan = _plans(monkeypatch, tmp_path, "floors", {"plain": (1, 1)})["plain"]
    row = driver.run_set(plan, "plain", 0)
    for cell in row["cells"].values():
        assert 0.0 <= cell["central"]["test_c_auc"] <= 1.0
        assert 0.0 <= cell["period"]["test_c_auc"] <= 1.0


# --------------------------------------------------------------------------------------
# The classification
# --------------------------------------------------------------------------------------

POOLS = {rule: [0.5] * 996 + [0.62, 0.7, 0.8] for rule in ("central", "period")}


def _row(
    p_c: float,
    even: float,
    odd: float = 0.9,
    whole: float = 0.9,
    *,
    stat_c: float = 1.0,
    stats: tuple[float, float, float] = (1.0, 1.0, 1.0),
    b_c: float = 0.5,
    b_p: float = 0.5,
    auc: tuple[float, float] = (0.5, 0.5),
    p5: tuple[float, float] = (0.5, 0.5),
    moved: dict[str, tuple[float, tuple[float, float, float]]] | None = None,
    gates: dict[str, str] | None = None,
) -> dict[str, Any]:
    """A tree row. ``stats`` and a perturbation's period p's are (whole, even, odd)."""
    pair = min(1.0, 2.0 * min(even, odd))
    any_combination = min(period.combined(p_c, whole), period.combined(p_c, pair)) < 0.05
    test_d = None
    if p_c < 0.05 or any_combination:
        test_d = {}
        for label in LABELS:
            c, (w, e, o) = (moved or {}).get(label, (0.001, (0.001, 0.001, 0.001)))
            test_d[label] = {
                "central": c,
                "period": {"whole": w, "even": e, "odd": o} if any_combination else None,
            }
    verdicts = {"whole": "survived", "even": "survived", "odd": "survived"} | (gates or {})
    return {
        "central": {
            "p": p_c,
            "statistic": stat_c,
            "test_b_p": b_c,
            "phase5": {"p": p5[0], "statistic": 1.0},
            "test_c_auc": auc[0],
        },
        "period": {
            "p": {"whole": whole, "even": even, "odd": odd, "maxt": pair},
            "statistic": dict(zip(("whole", "even", "odd"), stats, strict=True)),
            "test_b_p": b_p,
            "phase5": {"p": p5[1], "statistic": 1.0},
            "test_c_auc": auc[1],
        },
        "test_d": test_d,
        "gate": {
            "central": {"verdict": "survived"},
            "period": {part: {"verdict": v} for part, v in verdicts.items()},
        },
        "locus": {w: {"locus": "correlation"} for w in ("central", "period")},
    }


def _stage2_row(row: dict[str, Any]) -> dict[str, Any]:
    """The same set as stage 2 records it: the period rule's whole reading."""
    p_c, whole = row["central"]["p"], row["period"]["p"]["whole"]
    test_d = None
    if row["test_d"] is not None:
        test_d = {
            label: {
                "central": v["central"],
                "period": None if v["period"] is None else v["period"]["whole"],
                "combined": None
                if v["period"] is None
                else period.combined(v["central"], v["period"]["whole"]),
            }
            for label, v in row["test_d"].items()
        }
    return {
        "central": row["central"],
        "period": {**row["period"], "p": whole, "statistic": row["period"]["statistic"]["whole"]},
        "combined_p": period.combined(p_c, whole),
        "carrier": "central" if p_c <= whole else "period",
        "test_d": test_d,
        "gate": {"central": row["gate"]["central"], "period": row["gate"]["period"]["whole"]},
        "locus": row["locus"],
    }


def _read(row: dict[str, Any], reading: str, own: int | None = None) -> dict[str, Any]:
    out: dict[str, Any] = driver.classify(row, POOLS, NEW_FLOORS, reading=reading, own=own)
    return out


def test_the_two_readings_stage_2_also_makes_are_stage_2_s() -> None:
    rng = np.random.default_rng(41)
    grid = [0.0004, 0.002, 0.004, 0.012, 0.03, 0.2, 0.7]

    def pick(values: list[float]) -> float:
        return float(rng.choice(values))

    seen: dict[str, int] = {}
    for _ in range(600):
        moved = {
            label: (pick(grid), (pick(grid), pick(grid), pick(grid)))
            for label in LABELS
            if rng.random() < 0.3
        }
        row = _row(
            pick(grid),
            pick(grid),
            pick(grid),
            pick(grid),
            stat_c=pick([1e-4, 5e-4]),
            stats=(pick([1e-6, 1e-5]), 1.0, 1.0),
            b_c=pick([0.001, 0.02, 0.5]),
            b_p=pick([0.001, 0.02, 0.5]),
            auc=(pick([0.5, 0.65, 0.9]), pick([0.5, 0.65, 0.9])),
            p5=(pick(grid), pick(grid)),
            moved=moved,
        )
        own = {"central": None, "period": None}
        for mine, theirs in (("central", "central"), ("stage2b", "combined")):
            a = _read(row, mine)
            b = stage2.classify(
                _stage2_row(row), POOLS, dict(driver.STAGE_2A_FLOORS), reading=theirs, own=own
            )
            assert {k: a[k] for k in b} == b
            seen[a["verdict"]] = seen.get(a["verdict"], 0) + 1
    assert {"no_rejection", "strong_rejection", "suggestive_confirmation", "fragile_signal"} <= set(
        seen
    )


def test_whole_d_reads_test_d_on_the_carrying_rule_s_own_p() -> None:
    # The central rule carries and holds 0.03 under one perturbation: 0.06 doubled.
    by_central = _row(0.0004, 0.9, moved={"duration*1.25": (0.03, (0.9, 0.9, 0.9))})
    assert _read(by_central, "stage2b")["robust"] is False
    assert _read(by_central, "whole_d")["robust"] is True
    assert _read(by_central, "whole_d")["verdict"] in driver.POSITIVE
    # The period rule carries on its whole and loses a perturbation the central rule passes.
    by_period = _row(0.9, 0.9, 0.9, 0.0004, moved={"start+60s": (0.001, (0.2, 0.001, 0.001))})
    assert _read(by_period, "stage2b")["robust"] is True
    assert _read(by_period, "whole_d")["robust"] is False
    assert _read(by_period, "whole_d")["carrier"] == "period"
    assert _read(by_period, "whole_d")["part"] == "whole"


def test_the_candidate_reads_the_period_rule_by_its_pair_and_the_central_rule_whole() -> None:
    # The even half at 0.0004: the pair is 0.0008, the combination 0.0016, the period rule carries.
    row = _row(0.9, 0.0004)
    out = _read(row, "candidate")
    assert (out["carrier"], out["part"], out["rejects"]) == ("period", "even", True)
    assert out["zones"][0] == "clean_rejection" and out["verdict"] in driver.POSITIVE
    # The whole reading of the same set does not reject: its p is 0.9.
    assert _read(row, "whole_d")["rejects"] is False and _read(row, "stage2b")["rejects"] is False
    # The pair at 0.03 is 0.06 combined: no rejection; the central rule at 0.02 carries at 0.04.
    assert _read(_row(0.9, 0.015), "candidate")["rejects"] is False
    central = _read(_row(0.02, 0.015), "candidate")
    assert (central["carrier"], central["part"], central["rejects"]) == ("central", None, True)
    # A tie between the rules goes to the central rule, and between the halves to the even one.
    assert _read(_row(0.0008, 0.0004), "candidate")["carrier"] == "central"
    assert _read(_row(0.9, 0.0004, 0.0004), "candidate")["part"] == "even"
    assert _read(_row(0.9, 0.0004, 0.0003), "candidate")["part"] == "odd"


def test_the_candidate_reads_the_carrying_half_against_its_own_floor() -> None:
    # Floors 0.5 (even) and 0.25 (odd). The even half carries at 0.4: under its floor, marginal.
    under = _read(_row(0.9, 0.0004, stats=(9.0, 0.4, 9.0)), "candidate")
    assert under["zones"][0] == "marginal"
    # The odd half carries at 0.4: over its floor, clean, whatever the even half holds.
    over = _read(_row(0.9, 0.9, 0.0004, stats=(0.0, 0.0, 0.4)), "candidate")
    assert over["zones"][0] == "clean_rejection" and over["part"] == "odd"
    # Test B's effect conjunct is the same one: a clean family-wise p under the floor is marginal.
    assert _read(_row(0.9, 0.0004, stats=(9.0, 0.4, 9.0), b_p=0.001), "candidate")["zones"][1] == (
        "marginal"
    )
    assert _read(_row(0.9, 0.0004, b_p=0.001), "candidate")["zones"][1] == "clean_rejection"
    # The period readings of Test C read the new floor (0.6), stage 2b's reading its own (0.536).
    c = _row(0.9, 0.0004, 0.9, 0.0004, auc=(0.5, 0.58))
    c["period"]["test_c_auc"] = 0.58
    pools = {rule: [0.5] * 999 for rule in ("central", "period")}
    assert driver.classify(c, pools, NEW_FLOORS, reading="candidate")["zones"][2] == "marginal"
    assert driver.classify(c, pools, NEW_FLOORS, reading="stage2b")["zones"][2] == "clean_rejection"


def test_the_candidate_s_test_d_reads_the_pair_at_each_perturbation() -> None:
    # Halves at 0.02 and 0.9 under a perturbation: the pair is 0.04.
    held = _row(0.9, 0.0004, moved={"duration*0.75": (0.9, (0.9, 0.02, 0.9))})
    assert _read(held, "candidate")["robust"] is True
    # At 0.03 the pair is 0.06, though the half itself is under 0.05.
    lost = _row(0.9, 0.0004, moved={"duration*0.75": (0.9, (0.001, 0.03, 0.9))})
    assert _read(lost, "candidate")["robust"] is False
    assert _read(lost, "candidate")["verdict"] == "fragile_signal"
    # The other half may hold a perturbation: the pair reads the smaller of the two there.
    other = _row(0.9, 0.0004, moved={"duration*0.75": (0.9, (0.9, 0.9, 0.02))})
    assert _read(other, "candidate")["robust"] is True
    # A pair of exactly 0.05 does not hold: §7.1's bands are half-open.
    at_cut = _row(0.9, 0.0004, moved={"duration*0.75": (0.9, (0.9, 0.025, 0.9))})
    assert _read(at_cut, "candidate")["robust"] is False
    # A central-carried rejection reads the central rule's p alone.
    central = _row(0.0004, 0.9, moved={"start-60s": (0.03, (0.9, 0.9, 0.9))})
    assert _read(central, "candidate")["robust"] is True
    assert driver.moved_p({"central": 0.01, "period": None}, "period", "candidate") is None
    assert driver.moved_p({"central": 0.01, "period": None}, "period", "central") == 0.01


def test_phase_5_is_read_against_the_floor_of_the_reading_it_comes_from() -> None:
    def outcomes(statistic: float, reading: str) -> Any:
        row = _row(0.9, 0.0004, b_p=0.001, p5=(0.5, 0.001))
        row["period"]["phase5"]["statistic"] = statistic
        return _read(row, reading)["outcomes"]

    # The candidate's period floor for Phase 5 is 0.5: 0.3 is under it and 0.7 over it.
    assert outcomes(0.3, "candidate") != outcomes(0.7, "candidate")
    # Stage 2a's is 0.0019, under both, and the central rule's 0.0022.
    assert outcomes(0.3, "whole_d") == outcomes(0.7, "whole_d")


def test_the_gate_read_is_the_carrier_s_and_the_carrying_half_s() -> None:
    # A verdict that is not the gate's would be refused where it is read.
    even = _row(0.9, 0.0004, gates={"odd": "unheard_of", "whole": "unheard_of"})
    assert _read(even, "candidate")["outcomes"]["enriched"] is not None
    odd = _row(0.9, 0.9, 0.0004, gates={"even": "unheard_of", "whole": "unheard_of"})
    assert _read(odd, "candidate")["outcomes"]["enriched"] is not None
    whole = _row(0.9, 0.9, 0.9, 0.0004, gates={"even": "unheard_of", "odd": "unheard_of"})
    assert _read(whole, "whole_d")["outcomes"]["enriched"] is not None
    with pytest.raises(ValueError):
        _read(_row(0.9, 0.0004, gates={"even": "unheard_of"}), "candidate")
    # The gate's verdict reaches the outcome: one triggered is not one survived.
    survived = _read(_row(0.9, 0.0004, b_p=0.001), "candidate")["outcomes"]
    triggered = _read(_row(0.9, 0.0004, b_p=0.001, gates={"even": "triggered"}), "candidate")
    assert triggered["outcomes"] != survived


def test_a_reading_that_rejects_without_its_test_d_is_refused_and_so_is_an_unknown_one() -> None:
    row = _row(0.9, 0.0004)
    for label in LABELS:
        row["test_d"][label]["period"] = None
    with pytest.raises(ValueError):
        _read(row, "candidate")
    with pytest.raises(ValueError):
        _read(_row(0.9, 0.0004) | {"test_d": None}, "candidate")
    with pytest.raises(ValueError):
        _read(_row(0.9, 0.0004), "combined")
    # A null row's own AUC leaves its pool. Five of 1,100 at 0.9: with its own row the p is
    # 6/1,101 = 0.0054, marginal; without it 5/1,100 = 0.0045, clean.
    pools = {rule: [0.5] * 1_095 + [0.9] * 5 for rule in ("central", "period")}
    row = _row(0.0004, 0.9, auc=(0.9, 0.5), stat_c=1e-5)
    assert driver.classify(row, pools, NEW_FLOORS, reading="central")["zones"][2] == "marginal"
    kept = driver.classify(row, pools, NEW_FLOORS, reading="central", own=1_095)
    assert kept["zones"][2] == "clean_rejection"


# --------------------------------------------------------------------------------------
# The plan and its tasks
# --------------------------------------------------------------------------------------


def test_a_plan_holds_each_family_s_sets_and_reads_back(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    raw = _raw(monkeypatch, tmp_path, "tree", {"plain": (3, 1), "structured": (2, 2)})
    assert raw["seed"] == 2026112304 and raw["floors"] == NEW_FLOORS
    assert raw["floor_multiples"] == {"spread": 0.708, "push": 0.493}
    assert raw["sets"]["plain"] == [
        ["null", "spread_1", "window_1", "hour_1", "push_spread"],
        ["null"],
        ["null"],
    ]
    assert raw["sets"]["structured"] == [["null_structured", "spread_1_structured"]] * 2
    plans = driver.read_plan(json.loads(json.dumps(raw)))
    assert set(plans) == {"plain", "structured"}
    assert plans["plain"].stage == "tree" and len(plans["plain"].schedules) == 13
    assert plans["plain"].schedules == period.schedules(_calendar())
    assert plans["plain"].extents == stage2.extents(_calendar())
    assert plans["structured"].floors == NEW_FLOORS and plans["plain"].geometry.m_events == 13
    floors = _raw(monkeypatch, tmp_path, "floors", {"plain": (2, 2)})
    assert (
        floors["sets"] == {"plain": [["spread_floor", "push_floor"]] * 2} and floors["floors"] == {}
    )
    assert driver.digest(raw) != driver.digest(floors)


def test_a_plan_that_cannot_be_this_driver_s_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    with pytest.raises(ValueError):
        _raw(monkeypatch, tmp_path, "tree", {"plain": (1, 1)}, floors={"test_c": 0.5})
    with pytest.raises(ValueError):
        _raw(monkeypatch, tmp_path, "floors", {"structured": (1, 1)})
    edits: tuple[Callable[[dict[str, Any]], Any], ...] = (
        lambda d: d.__setitem__("seed", 1),
        lambda d: d.__setitem__("stage", "stage_3"),
        lambda d: d["cells"][4].__setitem__(3, 1.0),
        lambda d: d["floors"].pop("test_a_odd"),
        lambda d: d["stage_2a_floors"].__setitem__("test_a", 1.0),
        lambda d: d["central_floors"].__setitem__("test_c", 0.5),
        lambda d: d["floor_multiples"].__setitem__("push", 0.45),
        lambda d: d["sets"]["plain"][0].append("null_structured"),
        lambda d: d["sets"]["plain"].__setitem__(1, []),
        lambda d: d["sets"].__setitem__("eggs_65", [["null"]]),
        lambda d: d.__setitem__("sets", {}),
        lambda d: d["extents"].pop(),
        lambda d: d["schedules"][0].pop("year"),
        lambda d: d.pop("geometry"),
    )
    for edit in edits:
        raw = _raw(monkeypatch, tmp_path, "tree", {"plain": (2, 1), "structured": (1, 1)})
        edit(raw)
        with pytest.raises(ValueError):
            driver.read_plan(raw)


def test_the_whole_run_s_tasks_are_one_set_each_ordered_by_set(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    raw = _raw(monkeypatch, tmp_path, "tree", dict(driver.TREE_REPLICATES))
    table = driver.task_table(driver.read_plan(raw))
    assert len(table) == 2_000 and len(set(table)) == 2_000
    assert table[:3] == [("plain", 0), ("structured", 0), ("plain", 1)]
    assert [s for _, s in table] == sorted(s for _, s in table)
    assert table[-1] == ("plain", 1_199) and table[1_599] == ("structured", 799)
    assert driver.task_name(("structured", 7)) == "structured_s00007"
    # The first 400 sets of each family hold its effect cells.
    plans = driver.read_plan(raw)
    assert [len(c) for c in plans["plain"].sets[398:402]] == [5, 5, 1, 1]
    assert [len(c) for c in plans["structured"].sets[398:402]] == [2, 2, 1, 1]
    assert driver.set_cells("tree", "structured", 3, 1) == (
        ("null_structured", "spread_1_structured"),
        ("null_structured",),
        ("null_structured",),
    )


# --------------------------------------------------------------------------------------
# The reading of a run
# --------------------------------------------------------------------------------------


def _floor_cell(
    even: float, odd: float, stats: tuple[float, float, float], auc: float, p5: float
) -> dict[str, Any]:
    return {
        "central": {},
        "period": {
            "p": {"whole": 0.5, "even": even, "odd": odd, "maxt": 0.5},
            "statistic": dict(zip(("whole", "even", "odd"), stats, strict=True)),
            "test_c_auc": auc,
            "phase5": {"p": 0.5, "statistic": p5},
        },
    }


def test_the_floors_are_medians_at_their_own_points_and_the_pair_s_rate_is_read_there() -> None:
    rows = [
        {
            "cells": {
                # The even half's statistic is 10 + i on the spread, the odd half's 100 + i on the push.
                "spread_floor": _floor_cell(
                    0.02 if i < 4 else 0.03, 0.9, (1.0, 10.0 + i, -1.0), 0.5 + 0.01 * i, 2.0 * i
                ),
                "push_floor": _floor_cell(
                    0.9, 0.02 if i < 3 else 0.9, (2.0, -2.0, 100.0 + i), 0.9, 99.0
                ),
            }
        }
        for i in range(5)
    ]
    out = driver.compose_floors(rows)
    assert out["floors"] == {
        "test_a_even": 12.0,
        "test_a_odd": 102.0,
        "test_c": pytest.approx(0.52),
        "phase5": 4.0,
    }
    # The pair is twice the smaller half: 0.04 rejects, 0.06 does not.
    assert out["pair_power_at_floor"]["spread_floor"]["count"] == 4
    assert out["pair_power_at_floor"]["push_floor"]["count"] == 3
    assert out["carried_by"] == {
        "spread_floor": {"even": 5, "odd": 0},
        "push_floor": {"even": 2, "odd": 3},
    }
    assert out["median_statistic"]["push_floor"] == {"whole": 2.0, "even": -2.0, "odd": 102.0}


Maker = Callable[[str, int], dict[str, Any]]


def _quiet(name: str, s: int) -> dict[str, Any]:
    return _row(0.9, 0.9)


def _sets(plans: dict[str, Any], make: Maker) -> dict[str, list[dict[str, Any]]]:
    return {
        family: [
            {
                "family": family,
                "set": s,
                "cells": {name: make(name, s) for name in cells},
                "seconds": {"events": 3_600.0},
            }
            for s, cells in enumerate(plan.sets)
        ]
        for family, plan in plans.items()
    }


def test_every_cell_is_counted_under_the_four_readings_and_set_against_the_candidate(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    plans = _plans(monkeypatch, tmp_path, "tree", {"plain": (40, 20), "structured": (20, 20)})

    def make(name: str, s: int) -> dict[str, Any]:
        if name == "spread_1":
            # Carried by the even half in sets 0 to 15; the whole reading sees sets 0 to 9.
            return _row(0.9, 0.0004 if s < 16 else 0.9, 0.9, 0.0004 if s < 10 else 0.9)
        if name == "window_1":
            # The central rule carries all 20; in set 3 it holds 0.03 under a perturbation.
            lost = {"start-60s": (0.03, (0.9, 0.9, 0.9))} if s == 3 else None
            return _row(0.0004, 0.9, moved=lost)
        if name == "push_spread":
            # The odd half at 0.0004 in sets 0 to 8; the whole in sets 0 to 9.
            return _row(0.9, 0.9, 0.0004 if s < 9 else 0.9, 0.0004 if s < 10 else 0.9)
        if name == "null" and s == 7:
            return _row(0.9, 0.0004)
        return _row(0.9, 0.9)

    out = driver.compose_tree(_sets(plans, make), NEW_FLOORS)
    positive = {
        name: {r: v["positive"]["count"] for r, v in cell.items()}
        for name, cell in out["cells"].items()
    }
    assert positive["spread_1"] == {"central": 0, "stage2b": 10, "whole_d": 10, "candidate": 16}
    assert positive["window_1"] == {"central": 20, "stage2b": 19, "whole_d": 20, "candidate": 20}
    assert positive["push_spread"] == {"central": 0, "stage2b": 10, "whole_d": 10, "candidate": 9}
    assert positive["null"] == {"central": 0, "stage2b": 0, "whole_d": 0, "candidate": 1}
    assert positive["null_structured"]["candidate"] == 0
    assert {name: cell["candidate"]["positive"]["n"] for name, cell in out["cells"].items()} == {
        "null": 40,
        "spread_1": 20,
        "window_1": 20,
        "hour_1": 20,
        "push_spread": 20,
        "null_structured": 20,
        "spread_1_structured": 20,
    }
    spread = out["cells"]["spread_1"]["candidate"]
    assert spread["carriers"] == {"central": 4, "period": 16}
    assert spread["parts"] == {"whole": 0, "even": 16, "odd": 0}
    assert out["cells"]["push_spread"]["candidate"]["parts"]["odd"] == 9
    assert out["cells"]["window_1"]["stage2b"]["robust_of_rejections"]["count"] == 19
    assert out["paired"]["spread_1"]["whole_d"] == {"lost": 0, "gained": 6, "n": 20}
    assert out["paired"]["push_spread"]["whole_d"] == {"lost": 1, "gained": 0, "n": 20}
    assert out["paired"]["window_1"]["stage2b"] == {"lost": 0, "gained": 1, "n": 20}
    assert set(out["paired"]["null"]) == {"central", "stage2b", "whole_d"}

    lines = out["lines"]
    assert lines["level"]["null"]["count"] == 1 and lines["level"]["null"]["held"] is True
    assert lines["level"]["null"]["upper_tail"] == pytest.approx(float(binom.sf(0, 40, 0.05)))
    assert lines["level"]["null_structured"]["held"] is True
    assert lines["spread"]["rate"] == 0.8 and lines["spread"]["held"] is True
    assert lines["window"] == {"lost": 0, "gained": 0, "n": 20, "allowed": 0.05, "held": True}
    # One set of twenty below the whole reading: exactly the 0.05 allowed.
    assert (
        lines["direction"]["below_by"] == pytest.approx(0.05) and lines["direction"]["held"] is True
    )


def test_each_line_fails_one_set_past_its_cut(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    plans = _plans(monkeypatch, tmp_path, "tree", {"plain": (40, 20), "structured": (20, 20)})

    def make(name: str, s: int) -> dict[str, Any]:
        if name == "spread_1":
            return _row(0.9, 0.0004 if s < 15 else 0.9)
        if name == "window_1":
            # Positive by the central rule alone; the period rule's pair carries sets 0 and 1
            # and loses a perturbation there.
            lost = {"start-60s": (0.001, (0.9, 0.9, 0.9))} if s < 2 else None
            return _row(0.0004, 0.0001 if s < 2 else 0.9, moved=lost)
        if name == "push_spread":
            # Sets 0 and 1 hold 0.03 on the whole under a perturbation: 0.06 doubled, so stage
            # 2b's reading loses them where whole_d's and the pair keep them.
            moved = {"duration*0.75": (0.9, (0.03, 0.001, 0.001))} if s < 2 else None
            return _row(0.9, 0.9, 0.0004 if s < 8 else 0.9, 0.0004 if s < 10 else 0.9, moved=moved)
        if name == "null":
            return _row(0.9, 0.0004 if s < 7 else 0.9)
        if name == "null_structured":
            return _row(0.9, 0.0004 if s < 4 else 0.9)
        return _row(0.9, 0.9)

    lines = driver.compose_tree(_sets(plans, make), NEW_FLOORS)["lines"]
    # 7 of 40 and 4 of 20 at a level of 0.05: tails 0.0034 and 0.0159.
    assert lines["level"]["null"]["held"] is False
    assert lines["level"]["null_structured"]["held"] is True
    assert lines["spread"]["rate"] == 0.75 and lines["spread"]["held"] is False
    assert lines["window"]["lost"] == 2 and lines["window"]["held"] is False
    assert (
        lines["direction"]["below_by"] == pytest.approx(0.10)
        and lines["direction"]["held"] is False
    )
    # Against stage 2b's reading, which lost sets 0 and 1, the pair would read level with it.
    push = driver.compose_tree(_sets(plans, make), NEW_FLOORS)["cells"]["push_spread"]
    assert push["stage2b"]["positive"]["count"] == 8 == push["candidate"]["positive"]["count"]
    assert push["whole_d"]["positive"]["count"] == 10


def test_the_window_line_holds_at_exactly_its_cut() -> None:
    at = driver.lines({}, {"window_1": {"central": {"lost": 1, "gained": 0, "n": 20}}})
    assert at["window"]["held"] is True
    past = driver.lines({}, {"window_1": {"central": {"lost": 2, "gained": 0, "n": 20}}})
    assert past["window"]["held"] is False
    assert driver.lines({}, {})["window"] is None


def test_a_null_set_s_own_auc_leaves_the_pool_it_is_read_against(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    plans = _plans(monkeypatch, tmp_path, "tree", {"plain": (250, 0)})

    def make(name: str, s: int) -> dict[str, Any]:
        # Set 0: the central rule rejects under its floor, Test C's AUC the pool's only 0.9.
        if s == 0:
            return _row(0.0004, 0.9, stat_c=1e-5, auc=(0.9, 0.5))
        return _row(0.9, 0.9)

    out = driver.compose_tree(_sets(plans, make), NEW_FLOORS)
    # Without its own row Test C's p is 1/250, clean, which makes a suggestive confirmation; with
    # it 2/251, marginal, and the verdict is inconclusive.
    assert out["cells"]["null"]["central"]["positive"]["count"] == 1


def test_a_line_whose_cell_is_not_held_is_not_read(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    plans = _plans(monkeypatch, tmp_path, "tree", {"structured": (3, 0)})
    out = driver.compose_tree(_sets(plans, _quiet), NEW_FLOORS)
    assert list(out["cells"]) == ["null_structured"]
    assert out["lines"]["spread"] is None and out["lines"]["window"] is None
    assert out["lines"]["direction"] is None and set(out["lines"]["level"]) == {"null_structured"}


def _write(
    records: Path, raw: dict[str, Any], make: Maker = _quiet, commit: str = "abc1234"
) -> None:
    records.mkdir(parents=True, exist_ok=True)
    plans = driver.read_plan(raw)
    for family, sets in _sets(plans, make).items():
        for row in sets:
            doc = {
                "plan_sha256": driver.digest(raw),
                "set": row,
                "provenance": {"git_head": commit, "peak_rss_self_gb": 1.5},
            }
            name = driver.task_name((family, row["set"]))
            (records / f"{name}.json").write_text(json.dumps(doc), encoding="utf-8")


def test_the_whole_run_s_table_composes_with_every_cell_at_its_family_s_count(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    raw = _raw(monkeypatch, tmp_path, "tree", dict(driver.TREE_REPLICATES))
    _write(
        tmp_path / "records", raw, lambda name, s: _row(0.9, 0.0004 if name == "spread_1" else 0.9)
    )
    doc = driver.compose(tmp_path / "records", raw)
    assert doc["stage"] == "tree" and doc["commit"] == "abc1234" and doc["seed"] == 2026112304
    assert doc["sets"] == {"plain": 1_200, "structured": 800}
    assert {name: cell["candidate"]["positive"]["n"] for name, cell in doc["cells"].items()} == {
        "null": 1_200,
        "spread_1": 400,
        "window_1": 400,
        "hour_1": 400,
        "push_spread": 400,
        "null_structured": 800,
        "spread_1_structured": 400,
    }
    assert doc["lines"]["spread"]["rate"] == 1.0 and doc["lines"]["level"]["null"]["held"] is True
    assert doc["core_hours"]["plain"]["total"] == 1_200.0 and doc["plan_sha256"] == driver.digest(
        raw
    )
    assert doc["peak_rss_gb"] == 1.5


def test_the_floors_stage_composes_to_the_floors_a_tree_plan_reads(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    raw = _raw(monkeypatch, tmp_path, "floors", {"plain": (3, 3)})

    def make(name: str, s: int) -> dict[str, Any]:
        return _floor_cell(0.02, 0.9, (1.0, 2.0 + s, 3.0 + s), 0.55, 0.002)

    _write(tmp_path / "records", raw, make)
    doc = driver.compose(tmp_path / "records", raw)
    assert doc["stage"] == "floors" and set(doc["floors"]) == set(driver.FLOOR_KEYS)
    assert doc["floors"]["test_a_even"] == 3.0 and doc["floors"]["test_a_odd"] == 4.0
    tree_raw = _raw(monkeypatch, tmp_path, "tree", {"plain": (1, 1)}, floors=doc["floors"])
    assert driver.read_plan(tree_raw)["plain"].floors == doc["floors"]


def test_incomplete_or_foreign_records_are_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    raw = _raw(monkeypatch, tmp_path, "tree", {"plain": (3, 1), "structured": (2, 1)})
    records = tmp_path / "records"
    _write(records, raw)
    victim = records / "plain_s00001.json"
    kept = victim.read_text(encoding="utf-8")
    victim.unlink()
    with pytest.raises(ValueError):
        driver.compose(records, raw)
    victim.write_text(kept, encoding="utf-8")
    (records / "plain_s00099.json").write_text(kept, encoding="utf-8")
    with pytest.raises(ValueError):
        driver.compose(records, raw)
    (records / "plain_s00099.json").unlink()
    edits: tuple[Callable[[dict[str, Any]], Any], ...] = (
        lambda d: d.__setitem__("plan_sha256", "other"),
        lambda d: d["set"].__setitem__("set", 0),
        lambda d: d["set"].__setitem__("family", "structured"),
        lambda d: d["set"]["cells"].__setitem__("spread_1", _row(0.9, 0.9)),
        lambda d: d["set"].__setitem__("cells", {}),
        lambda d: d["provenance"].__setitem__("git_head", "fff0000"),
        lambda d: d["provenance"].__setitem__("git_head", None),
    )
    for edit in edits:
        doc = json.loads(kept)
        edit(doc)
        victim.write_text(json.dumps(doc), encoding="utf-8")
        with pytest.raises(ValueError):
            driver.compose(records, raw)
    victim.write_text(kept, encoding="utf-8")
    assert driver.compose(records, raw)["sets"] == {"plain": 3, "structured": 2}


# --------------------------------------------------------------------------------------
# The steps
# --------------------------------------------------------------------------------------


def _run(monkeypatch: pytest.MonkeyPatch, *argv: str) -> int:
    monkeypatch.setattr(sys, "argv", ["study1_parity_tree.py", *argv])
    result: int = driver.main()
    return result


@pytest.fixture
def staged(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A floors pilot of two sets on the small calendar, with the code checks stubbed."""
    calendar = tmp_path / "calendar.json"
    calendar.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(driver, "load_main_set_calendar", lambda path: _calendar())
    monkeypatch.setattr(driver, "start_state", lambda path: "abc1234")
    monkeypatch.setattr(driver, "unmoved", lambda commit, path: None)
    args = ("plan", "--calendar", str(calendar), "--stage", "floors", "--pilot", "2")
    assert _run(monkeypatch, *args, "--out", str(tmp_path / "plan.json")) == 0
    return tmp_path


def test_the_plan_step_writes_once_and_a_tree_plan_needs_this_driver_s_floors(
    monkeypatch: pytest.MonkeyPatch, staged: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raw = json.loads((staged / "plan.json").read_text(encoding="utf-8"))
    assert raw["stage"] == "floors" and len(raw["sets"]["plain"]) == 2
    capsys.readouterr()
    assert _run(monkeypatch, "count", "--plan", str(staged / "plan.json")) == 0
    assert capsys.readouterr().out.strip() == "2"
    calendar = ("--calendar", str(staged / "calendar.json"))
    with pytest.raises(SystemExit):
        _run(
            monkeypatch, "plan", *calendar, "--stage", "floors", "--out", str(staged / "plan.json")
        )
    with pytest.raises(SystemExit):
        _run(
            monkeypatch,
            "plan",
            *calendar,
            "--stage",
            "floors",
            "--pilot",
            "0",
            "--out",
            str(staged / "p0.json"),
        )
    # Without --pilot the floors plan is 200 sets holding both cells.
    assert (
        _run(
            monkeypatch, "plan", *calendar, "--stage", "floors", "--out", str(staged / "full.json")
        )
        == 0
    )
    assert (
        len(json.loads((staged / "full.json").read_text(encoding="utf-8"))["sets"]["plain"]) == 200
    )
    tree_args = ("plan", *calendar, "--stage", "tree", "--out", str(staged / "tree.json"))
    with pytest.raises(SystemExit):
        _run(monkeypatch, *tree_args)
    stranger = staged / "stranger.json"
    stranger.write_text(
        json.dumps({"stage": "floors", "seed": 1, "floors": NEW_FLOORS}), encoding="utf-8"
    )
    with pytest.raises(SystemExit):
        _run(monkeypatch, *tree_args, "--floors", str(stranger))
    stranger.write_text(
        json.dumps({"stage": "tree", "seed": driver.SEED, "floors": NEW_FLOORS}), encoding="utf-8"
    )
    with pytest.raises(SystemExit):
        _run(monkeypatch, *tree_args, "--floors", str(stranger))
    assert not (staged / "tree.json").exists()
    floors = staged / "floors.json"
    floors.write_text(
        json.dumps({"stage": "floors", "seed": driver.SEED, "floors": NEW_FLOORS}), encoding="utf-8"
    )
    assert _run(monkeypatch, *tree_args, "--floors", str(floors), "--pilot", "1") == 0
    tree_raw = json.loads((staged / "tree.json").read_text(encoding="utf-8"))
    assert tree_raw["floors"] == NEW_FLOORS
    assert {family: len(rows) for family, rows in tree_raw["sets"].items()} == {
        "plain": 1,
        "structured": 1,
    }
    assert len(tree_raw["sets"]["plain"][0]) == 5
    assert (
        _run(monkeypatch, *tree_args[:-1], str(staged / "whole.json"), "--floors", str(floors)) == 0
    )
    whole = json.loads((staged / "whole.json").read_text(encoding="utf-8"))
    assert {family: len(rows) for family, rows in whole["sets"].items()} == {
        "plain": 1_200,
        "structured": 800,
    }


def test_the_task_step_writes_once_names_its_commit_and_refuses_an_index_off_the_table(
    monkeypatch: pytest.MonkeyPatch, staged: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ran: list[tuple[str, int]] = []

    def fake_set(plan: Any, family: str, s: int) -> dict[str, Any]:
        ran.append((family, s))
        return {"family": family, "set": s, "cells": {}, "seconds": {}}

    monkeypatch.setattr(driver, "run_set", fake_set)
    args = ("task", "--plan", str(staged / "plan.json"), "--out", str(staged / "records"))
    assert _run(monkeypatch, *args, "--index", "1") == 0
    doc = json.loads((staged / "records" / "plain_s00001.json").read_text(encoding="utf-8"))
    assert ran == [("plain", 1)] and doc["provenance"]["git_head"] == "abc1234"
    assert doc["plan_sha256"] == driver.digest(
        json.loads((staged / "plan.json").read_text(encoding="utf-8"))
    )
    assert _run(monkeypatch, *args, "--index", "1") == 0
    assert ran == [("plain", 1)] and "already recorded" in capsys.readouterr().out
    for index in ("2", "-1"):
        with pytest.raises(SystemExit):
            _run(monkeypatch, *args, "--index", index)


def test_all_five_drivers_are_checked_and_a_task_whose_code_moved_writes_nothing(
    monkeypatch: pytest.MonkeyPatch, staged: Path
) -> None:
    names = [
        "study1_parity_tree.py",
        "study1_parity_rule.py",
        "study1_period_tree.py",
        "study1_period_rule.py",
        "study1_tree_power.py",
    ]
    monkeypatch.setattr(
        driver,
        "run_set",
        lambda plan, family, s: {"family": family, "set": s, "cells": {}, "seconds": {}},
    )
    args = (
        "task",
        "--plan",
        str(staged / "plan.json"),
        "--out",
        str(staged / "records"),
        "--index",
        "0",
    )
    for odd_one in names:
        checked: list[str] = []

        def state(path: Path, odd_one: str = odd_one, checked: list[str] = checked) -> str:
            checked.append(path.name)
            return "fff0000" if path.name == odd_one else "abc1234"

        monkeypatch.setattr(driver, "start_state", state)
        with pytest.raises(SystemExit):
            _run(monkeypatch, *args)
        assert sorted(checked) == sorted(names)
    monkeypatch.setattr(driver, "start_state", lambda path: "abc1234")
    moved_for: list[str] = []

    def moved(commit: str, path: Path) -> None:
        moved_for.append(path.name)
        if path.name == "study1_tree_power.py":
            raise RuntimeError("the driver changed")

    monkeypatch.setattr(driver, "unmoved", moved)
    with pytest.raises(SystemExit):
        _run(monkeypatch, *args)
    assert moved_for == names and not (staged / "records").exists()


def test_the_compose_step_refuses_a_foreign_plan_missing_records_and_an_existing_output(
    monkeypatch: pytest.MonkeyPatch, staged: Path
) -> None:
    raw = json.loads((staged / "plan.json").read_text(encoding="utf-8"))
    out = staged / "floors.json"
    args = (
        "compose",
        "--plan",
        str(staged / "plan.json"),
        "--records",
        str(staged / "records"),
        "--out",
        str(out),
    )
    with pytest.raises(SystemExit):
        _run(monkeypatch, *args)
    assert not out.exists()
    _write(
        staged / "records",
        raw,
        lambda name, s: _floor_cell(0.02, 0.9, (1.0, 2.0, 3.0), 0.55, 0.002),
    )
    assert _run(monkeypatch, *args) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["floors"]["test_a_even"] == 2.0
    with pytest.raises(SystemExit):
        _run(monkeypatch, *args)
    raw["seed"] = 5
    (staged / "foreign.json").write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(SystemExit):
        _run(monkeypatch, "count", "--plan", str(staged / "foreign.json"))
