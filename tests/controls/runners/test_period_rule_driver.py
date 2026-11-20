"""The registered-period rule's measurement driver: its tiles, its null, its readings and records.

Oracles, by part:

- **The tiles**: §5.3's whole-second centring worked by hand, and production's
  ``centred_window_start`` for where §5.3's own window sits among them.
- **The effects**: §6.8.7's relation Z = (N − 1) ρ √(T/2), typed here, for each shape's total.
- **The statistic**: the weighted unbiased estimator summed pair by pair, and production's
  unbiased linear MMD² where the weights are equal.
- **The null**: a construction whose answer is known (schedules that carry effects of their own),
  on which a permutation of whole schedules holds its level and one of single tiles does not.
- **A set**: streams whose values are their own second, so what each rule read can be counted.
- **The reading**: shares, tails and crossings worked by hand on hand-built sets.
"""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from collections.abc import Callable
from dataclasses import asdict, replace
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd
import pytest
from scipy.stats import binom

from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.controls.anchor import GCP_ANCHOR_XI0, GCP_ANCHOR_Z0
from gcpsig.controls.phase4_fields import A_W, BURST_EXCESS
from gcpsig.controls.runners.event_set_calibration import scale_levels
from gcpsig.mmd import linear_mmd_squared
from gcpsig.paths.signature import _level_offsets
from gcpsig.paths.window import centred_window_start

_ROOT = Path(__file__).parents[3]
_PATH = _ROOT / "scripts" / "study1_period_rule.py"

F64 = npt.NDArray[np.float64]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_period_rule", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_period_rule"] = module  # dataclass annotations are read through it
    spec.loader.exec_module(module)
    return module


driver = _load()
tree = driver.tree

T0 = pd.Timestamp("2003-06-01T12:00:00", tz="UTC")
#: Registered seconds of six one-window events, and a seventh with two windows a day apart.
LENGTHS = (600, 900, 2_000, 2_700, 5_400, 10_800)
TWO_WINDOWS = (1_800, 3_600)
QUICK = replace(tree.REGISTERED, B=199)
OFFSETS = _level_offsets(4, 2)


def _calendar() -> list[EventWindow]:
    windows = [
        EventWindow(
            event_id=i,
            start=T0 + pd.Timedelta(days=200 * i),
            end=T0 + pd.Timedelta(days=200 * i, seconds=length),
        )
        for i, length in enumerate(LENGTHS)
    ]
    for day, length in enumerate(TWO_WINDOWS):
        start = T0 + pd.Timedelta(days=1_500 + day)
        windows.append(
            EventWindow(event_id=9, start=start, end=start + pd.Timedelta(seconds=length))
        )
    return windows


@pytest.fixture(scope="module")
def plan() -> tuple[Any, ...]:
    schedules: tuple[Any, ...] = driver.schedules(_calendar())
    return schedules


# --------------------------------------------------------------------------------------
# The design, as the docstring states it
# --------------------------------------------------------------------------------------


def test_the_families_cells_and_sets_are_the_docstring_s() -> None:
    assert {f.name: (f.n_eggs, f.structured, f.replicates) for f in driver.FAMILIES} == {
        "plain": (30, False, 600),
        "structured": (30, True, 400),
        "eggs_65": (65, False, 200),
    }
    assert [name for name, _, _ in driver.FAMILIES[0].cells] == [
        "null",
        "spread_0.5",
        "spread_0.75",
        "spread_1",
        "spread_1.5",
        "window_1",
        "hour_1",
        "field_30",
    ]
    assert [cell for f in driver.FAMILIES[1:] for cell in f.cells] == [
        ("null_structured", "null", 0.0),
        ("spread_1_structured", "spread", 1.0),
        ("field_65", "field", 1.0),
    ]


def test_the_candidate_the_readings_and_the_lines_are_the_docstring_s() -> None:
    assert driver.CANDIDATE == "near_5"
    assert dict(driver.READINGS) == {
        "near_2": (0, 1),
        "near_5": (0, 1, 2, 3, 4),
        "all_10": tuple(range(10)),
    }
    assert driver.FAR_READING == ("far_5", (5, 6, 7, 8, 9))
    assert dict(driver.WEIGHTINGS) == {"tile": 0.0, "event": -0.5}
    assert (driver.TILE, driver.ALPHA, driver.STRICT) == (900, 0.05, 0.005)
    assert (driver.SPREAD_LINE, driver.WINDOW_LINE, driver.TAIL_FLOOR) == (0.80, 0.95, 0.01)
    assert driver.TILE_LEVEL_PERMUTATIONS == 2_000
    assert tree.REGISTERED.B == 10_000 and driver.CENTRAL_BASELINES == 10


# --------------------------------------------------------------------------------------
# The tiles
# --------------------------------------------------------------------------------------


def test_a_window_holds_whole_tiles_centred_in_it(plan: tuple[Any, ...]) -> None:
    # Worked by hand: ⌊L / 900⌋ tiles, at least one; a window under 900 s is registered for its
    # middle L seconds of the one tile, which starts ⌊L/2⌋ − 450 seconds after it.
    by_id = {s.event_id: s for s in plan}
    assert [by_id[i].n_tiles for i in range(6)] == [1, 1, 2, 3, 6, 12]
    assert by_id[0].blocks[0].registered == (150, 750)
    assert by_id[2].blocks[0].registered == (0, 1_800)
    assert all(by_id[i].blocks[0].offset == 0 for i in range(6))
    assert [by_id[i].registered_seconds for i in range(6)] == list(LENGTHS)
    assert [by_id[i].year for i in range(6)] == [2003, 2003, 2004, 2005, 2005, 2006]


def test_an_event_with_two_windows_has_a_block_for_each(plan: tuple[Any, ...]) -> None:
    two = {s.event_id: s for s in plan}[9]
    assert [b.tiles for b in two.blocks] == [2, 4]
    assert [b.offset for b in two.blocks] == [0, 86_400]
    assert two.registered_seconds == 5_400 and two.n_tiles == 6
    # The 2,700th of its 5,400 registered seconds is in the second window, so §5.3 reads there.
    assert two.central_block == 1


def test_the_central_window_is_where_production_centres_it(plan: tuple[Any, ...]) -> None:
    calendar = _calendar()
    one = pd.Timedelta(seconds=1)
    for schedule in plan:
        windows = sorted(
            (w for w in calendar if w.event_id == schedule.event_id), key=lambda w: w.start
        )
        expected = centred_window_start([(w.start, w.end - one) for w in windows], 900)
        window = windows[schedule.central_block]
        length = round((window.end - window.start).total_seconds())
        block = schedule.blocks[schedule.central_block]
        block_start = window.start + pd.Timedelta(seconds=length // 2 - (900 * block.tiles) // 2)
        assert block_start + pd.Timedelta(seconds=schedule.central_first) == expected
        assert 0 <= schedule.central_first <= 900 * block.tiles - 900


def test_an_event_whose_central_window_is_in_no_block_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(driver, "centred_window_start", lambda windows, duration: T0)
    with pytest.raises(ValueError):
        driver.schedules(_calendar()[2:3])


# --------------------------------------------------------------------------------------
# The effects
# --------------------------------------------------------------------------------------


def _event_z(rho: F64, n_eggs: int) -> float:
    """§6.8.7's event Z for a correlation held over ``rho``'s non-zero seconds."""
    held = rho[rho > 0]
    return float((n_eggs - 1) * held[0] * math.sqrt(held.size / 2.0)) if held.size else 0.0


@pytest.mark.parametrize("multiple", [0.5, 1.0, 1.5])
def test_a_spread_effect_holds_the_claimed_total_over_the_registered_seconds(
    plan: tuple[Any, ...], multiple: float
) -> None:
    for schedule in plan:
        blocks = [
            driver.rho_block("spread", multiple, schedule, i, 30)
            for i in range(len(schedule.blocks))
        ]
        level = {float(v) for rho in blocks for v in rho[rho > 0]}
        assert len(level) == 1
        # Z = (N − 1) ρ √(S/2) over the event's S registered seconds is the claimed Z₀.
        z = 29 * level.pop() * math.sqrt(schedule.registered_seconds / 2.0)
        assert z == pytest.approx(multiple * GCP_ANCHOR_Z0, rel=1e-12)
        for rho, block in zip(blocks, schedule.blocks, strict=True):
            first, end = block.registered
            assert np.all(rho[first:end] > 0) and rho[:first].sum() == 0 and rho[end:].sum() == 0


def test_a_window_effect_is_rho_w_in_the_central_900_s_and_nowhere_else(
    plan: tuple[Any, ...],
) -> None:
    for schedule in plan:
        for index, block in enumerate(schedule.blocks):
            rho = driver.rho_block("window", 1.0, schedule, index, 30)
            assert rho.size == 900 * block.tiles
            if index != schedule.central_block:
                assert not rho.any()
                continue
            first = schedule.central_first
            assert not rho[:first].any() and not rho[first + 900 :].any()
            assert np.all(rho[first : first + 900] == rho[first])
            assert _event_z(rho, 30) == pytest.approx(GCP_ANCHOR_Z0, rel=1e-12)


def test_an_hour_effect_is_the_claimed_total_in_the_hour_about_the_centre(
    plan: tuple[Any, ...],
) -> None:
    for schedule in plan:
        rho = driver.rho_block("hour", 1.0, schedule, schedule.central_block, 30)
        held = np.flatnonzero(rho)
        seconds = min(3_600, rho.size)
        assert held.size == seconds and held[-1] - held[0] == seconds - 1
        # Centred where §5.3's window is centred.
        assert held[0] + seconds // 2 == schedule.central_first + 450
        assert _event_z(rho, 30) == pytest.approx(GCP_ANCHOR_Z0, rel=1e-12)
    other = driver.rho_block("hour", 1.0, plan[-1], 0, 30)
    assert not other.any()


def test_a_field_effect_is_xi_0_at_every_registered_second(plan: tuple[Any, ...]) -> None:
    short = driver.rho_block("field", 1.0, plan[0], 0, 65)
    assert (
        set(short[150:750]) == {GCP_ANCHOR_XI0} and not short[:150].any() and not short[750:].any()
    )
    long = driver.rho_block("field", 2.0, plan[5], 0, 30)
    assert set(long) == {2.0 * GCP_ANCHOR_XI0}


def test_the_null_shape_is_zero_and_an_unknown_shape_is_refused(plan: tuple[Any, ...]) -> None:
    assert not driver.rho_block("null", 1.0, plan[3], 0, 30).any()
    with pytest.raises(ValueError):
        driver.rho_block("span", 1.0, plan[3], 0, 30)


# --------------------------------------------------------------------------------------
# The structured background
# --------------------------------------------------------------------------------------


def test_a_structured_variance_is_the_year_term_and_the_burst_excess(plan: tuple[Any, ...]) -> None:
    rng = np.random.default_rng(5)
    seen: set[float] = set()
    for _ in range(300):
        for block in driver.variance_multipliers(plan[5], 0.7, rng):
            seen.update(np.unique(block).tolist())
    quiet = 1.0 + A_W * 0.7
    assert seen == {quiet, quiet * (1.0 + BURST_EXCESS)}


def test_bursts_cover_the_share_of_seconds_their_rate_and_length_give() -> None:
    # One burst in 30 days of mean 6 h: a second is inside one with probability 1 − exp(−1/120).
    long = driver.Schedule(1, 2005, 864_000, (driver.Block(960, 0, (0, 864_000)),), 0)
    rng = np.random.default_rng(11)
    share = float(np.mean([driver.burst_seconds(long, rng)[0].mean() for _ in range(400)]))
    assert share == pytest.approx(1.0 - math.exp(-1.0 / 120.0), rel=0.25)


def test_a_burst_is_placed_on_the_schedule_s_own_time_line(monkeypatch: pytest.MonkeyPatch) -> None:
    two = driver.Schedule(
        9, 2007, 5_400, (driver.Block(2, 0, (0, 1_800)), driver.Block(4, 86_400, (0, 3_600))), 1
    )

    class OneBurst:
        """A generator that draws one burst, from second 86,000 to second 87,000."""

        def poisson(self, mean: float) -> int:
            return 1

        def integers(self, low: int, high: int, size: int) -> npt.NDArray[np.int64]:
            return np.asarray([86_000 + driver._BURST_LEAD_SECONDS], dtype=np.int64)

        def exponential(self, mean: float, size: int) -> F64:
            return np.asarray([999.5], dtype=np.float64)

    first, second = driver.burst_seconds(two, OneBurst())
    assert not first.any()
    # The second block starts at second 86,400, so the burst covers its first 600 seconds.
    assert second[:600].all() and not second[600:].any()


def test_scaling_multiplies_each_egg_s_variance() -> None:
    sums = np.asarray([[[90.0, 104.0]], [[100.0, 113.0]]], dtype=np.float32)
    out = driver.scaled(sums, np.asarray([[4.0], [0.25]]))
    assert out.tolist() == [[[80.0, 108.0]], [[100.0, 106.5]]]


# --------------------------------------------------------------------------------------
# The statistic
# --------------------------------------------------------------------------------------


def _tiles(rng: np.random.Generator, counts: tuple[int, ...], k: int) -> list[list[F64]]:
    """Per block, per schedule, the rows of ``counts[b]`` tiles in 20 coordinates."""
    return [
        [rng.standard_normal((n, OFFSETS[-1][1])) + 0.3 * j for j in range(k + 1)] for n in counts
    ]


def _sums(rows: list[list[F64]]) -> tuple[F64, F64]:
    sums = np.asarray([[tile.sum(axis=0) for tile in block] for block in rows])
    squares = np.asarray(
        [
            [[float((tile[:, a:b] ** 2).sum()) for a, b in OFFSETS] for tile in block]
            for block in rows
        ]
    )
    return sums, squares


def _pairwise(x: list[tuple[float, F64]], y: list[tuple[float, F64]]) -> float:
    """The weighted unbiased estimator, every pair of rows summed in turn."""
    wx, wy = sum(a for a, _ in x), sum(a for a, _ in y)
    ax = [(a / wx, v) for a, v in x]
    ay = [(a / wy, v) for a, v in y]

    def within(sample: list[tuple[float, F64]]) -> float:
        cross = sum(
            a * b * float(u @ v)
            for i, (a, u) in enumerate(sample)
            for j, (b, v) in enumerate(sample)
            if i != j
        )
        return cross / (1.0 - sum(a * a for a, _ in sample))

    between = sum(a * b * float(u @ v) for a, u in ax for b, v in ay)
    return within(ax) + within(ay) - 2.0 * between


@pytest.mark.parametrize("power", [0.0, -0.5, 1.0])
def test_each_level_is_the_weighted_unbiased_estimator_summed_pair_by_pair(power: float) -> None:
    rng = np.random.default_rng(3)
    counts = (1, 2, 3, 1, 4)
    rows = _tiles(rng, counts, 2)
    sums, squares = _sums(rows)
    tiles = np.asarray(counts, dtype=np.int64)
    weights = tiles.astype(np.float64) ** power
    choices = rng.integers(0, 3, size=(7, len(counts)))
    choices[0] = 0
    got = driver.block_statistics(sums, squares, tiles, weights, OFFSETS, choices)
    for row, choice in zip(got, choices, strict=True):
        for level, (a, b) in enumerate(OFFSETS):
            x = [(weights[i], t[a:b]) for i, c in enumerate(choice) for t in rows[i][c]]
            y = [
                (weights[i], t[a:b])
                for i, c in enumerate(choice)
                for j in range(3)
                if j != c
                for t in rows[i][j]
            ]
            assert row[level] == pytest.approx(_pairwise(x, y), rel=1e-9, abs=1e-12)


def test_with_equal_weights_a_level_is_production_s_unbiased_linear_mmd() -> None:
    rng = np.random.default_rng(4)
    counts = (2, 3, 5)
    rows = _tiles(rng, counts, 3)
    sums, squares = _sums(rows)
    tiles = np.asarray(counts, dtype=np.int64)
    choice = np.asarray([[1, 0, 3]], dtype=np.int64)
    got = driver.block_statistics(sums, squares, tiles, np.ones(3), OFFSETS, choice)[0]
    x = np.vstack([rows[i][c] for i, c in enumerate(choice[0])])
    y = np.vstack([rows[i][j] for i, c in enumerate(choice[0]) for j in range(4) if j != c])
    for level, (a, b) in enumerate(OFFSETS):
        assert got[level] == pytest.approx(linear_mmd_squared(x[:, a:b], y[:, a:b]), rel=1e-9)


def test_arrays_that_disagree_or_a_block_with_no_baseline_are_refused() -> None:
    rows = _tiles(np.random.default_rng(1), (2, 2), 2)
    sums, squares = _sums(rows)
    tiles = np.asarray([2, 2], dtype=np.int64)
    zero = np.zeros((1, 2), dtype=np.int64)
    with pytest.raises(ValueError):
        driver.block_statistics(sums[:, :1], squares[:, :1], tiles, np.ones(2), OFFSETS, zero)
    with pytest.raises(ValueError):
        driver.block_statistics(sums, squares[:, :, :1], tiles, np.ones(2), OFFSETS, zero)
    with pytest.raises(ValueError):
        driver.block_statistics(sums, squares, tiles[:1], np.ones(2), OFFSETS, zero)
    with pytest.raises(ValueError):
        driver.block_statistics(sums, squares, tiles, np.ones(2), OFFSETS, zero[:, :1])


def test_the_choices_are_uniform_over_a_block_s_schedules_and_follow_the_seed() -> None:
    a = driver.draw_choices(40, 3, 6_000, seed=7)
    assert a.shape == (6_000, 40) and set(np.unique(a)) == {0, 1, 2}
    assert np.bincount(a.ravel()) / a.size == pytest.approx([1 / 3] * 3, abs=0.01)
    assert np.array_equal(a, driver.draw_choices(40, 3, 6_000, seed=7))
    assert not np.array_equal(a, driver.draw_choices(40, 3, 6_000, seed=8))


def test_the_period_test_reads_the_observed_labels_against_the_permuted_ones() -> None:
    rng = np.random.default_rng(6)
    counts = (3,) * 12
    rows = _tiles(rng, counts, 2)
    for block in rows:
        block[0] += 25.0  # the event's schedule stands far from its two shadows in every block
    sums, squares = _sums(rows)
    tiles = np.asarray(counts, dtype=np.int64)
    result = driver.period_test(sums, squares, tiles, power=0.0, c=0.5, n_perm=199, seed=2)
    weights = np.asarray([0.5**2, 0.5**4])
    observed = driver.block_statistics(
        sums, squares, tiles, np.ones(12), OFFSETS, np.zeros((1, 12), dtype=np.int64)
    )[0]
    assert result["levels"] == pytest.approx(list(observed * weights))
    assert result["statistic"] == pytest.approx(float(observed @ weights))
    choices = driver.draw_choices(12, 3, 199, 2)
    permuted = (
        driver.block_statistics(sums, squares, tiles, np.ones(12), OFFSETS, choices) @ weights
    )
    assert result["p"] == (1 + int(np.sum(permuted >= result["statistic"]))) / 200
    assert result["p"] == 1 / 200  # no relabelling of twelve blocks reaches the observed one


def test_a_permutation_that_ties_the_observed_statistic_counts_against_it() -> None:
    block = [np.ones((2, OFFSETS[-1][1]))] * 3
    sums, squares = _sums([block] * 4)
    tiles = np.asarray([2] * 4, dtype=np.int64)
    assert driver.period_test(sums, squares, tiles, power=0.0, c=0.5, n_perm=50, seed=1)["p"] == 1.0


def test_the_weighting_is_a_power_of_the_event_s_tile_count() -> None:
    rng = np.random.default_rng(8)
    counts = (1, 4, 9, 16)
    sums, squares = _sums(_tiles(rng, counts, 2))
    tiles = np.asarray(counts, dtype=np.int64)
    got = driver.period_test(sums, squares, tiles, power=-0.5, c=1.0, n_perm=20, seed=3)
    by_hand = driver.block_statistics(
        sums,
        squares,
        tiles,
        np.asarray([1.0, 0.5, 1 / 3, 0.25]),
        OFFSETS,
        np.zeros((1, 4), dtype=np.int64),
    )[0]
    assert got["levels"] == pytest.approx(list(by_hand))


# --------------------------------------------------------------------------------------
# The null: whole schedules against single tiles
# --------------------------------------------------------------------------------------


def test_schedules_with_effects_of_their_own_keep_the_block_null_at_its_level_and_break_the_tile_one() -> (
    None
):
    # Every schedule, event or shadow, carries a shift of its own shared by its tiles: no schedule
    # is an event, so the null is true, and tiles of one schedule are not independent draws.
    rng = np.random.default_rng(20261120)
    n_blocks, n_tiles, k, sets = 30, 8, 2, 150
    tiles = np.full(n_blocks, n_tiles, dtype=np.int64)
    dim = OFFSETS[-1][1]
    block_rejects = tile_rejects = 0
    for index in range(sets):
        shift = rng.standard_normal((n_blocks, k + 1, 1, dim))
        rows = shift + rng.standard_normal((n_blocks, k + 1, n_tiles, dim))
        sums = rows.sum(axis=2)
        squares = np.stack([(rows[..., a:b] ** 2).sum(axis=(2, 3)) for a, b in OFFSETS], axis=-1)
        by_block = driver.period_test(
            sums, squares, tiles, power=0.0, c=1.0, n_perm=199, seed=index
        )
        by_tile = driver.tile_level_test(
            rows[:, 0].reshape(-1, dim), rows[:, 1:].reshape(-1, dim), n_perm=199, seed=index
        )
        block_rejects += by_block["p"] < 0.05
        tile_rejects += by_tile["p"] < 0.05
    assert binom.sf(block_rejects - 1, sets, 0.05) > 0.01
    assert binom.cdf(block_rejects, sets, 0.05) > 0.01
    assert tile_rejects > sets // 2


def test_the_tile_level_statistic_is_production_s_and_its_p_counts_ties_against_it() -> None:
    rng = np.random.default_rng(9)
    x, y = rng.standard_normal((6, 5)) + 4.0, rng.standard_normal((30, 5))
    got = driver.tile_level_test(x, y, n_perm=300, seed=1)
    assert got["statistic"] == pytest.approx(linear_mmd_squared(x, y), rel=1e-10)
    assert got["p"] == 1 / 301 and got["n_perm"] == 300
    same = np.ones((4, 3))
    assert driver.tile_level_test(same, np.ones((9, 3)), n_perm=40, seed=1)["p"] == 1.0


@pytest.fixture(scope="module")
def real_features() -> F64:
    sums = np.stack(
        [driver.null_seconds(900, 12, np.random.SeedSequence([1, i])) for i in range(90)]
    )
    features: F64 = tree.window_features(sums, replace(QUICK, n_eggs=12), with_triples=False)[0]
    return features


def test_the_span_s_coordinates_keep_the_statistic_at_c(real_features: F64) -> None:
    basis = driver.span_basis(real_features[:70], 0.5)
    # §6.6: the 1,364 coordinates are 44 monomials of a sub-path's steps, and the constant.
    assert basis.shape == (1_364, 45)
    x, y = real_features[70:78], real_features[78:]
    weighted = [scale_levels(part, 0.5, d=4, depth=5) for part in (x, y)]
    reduced = [driver.in_span(part, basis, 0.5) for part in (x, y)]
    assert linear_mmd_squared(*reduced) == pytest.approx(linear_mmd_squared(*weighted), rel=1e-7)


def test_a_feature_outside_the_span_is_refused(real_features: F64) -> None:
    basis = driver.span_basis(real_features, 0.5)
    stranger = np.random.default_rng(2).standard_normal((1, 1_364))
    with pytest.raises(ValueError):
        driver.in_span(stranger, basis, 0.5)


def test_the_null_draw_is_the_binomial_null() -> None:
    sums = driver.null_seconds(40_000, 3, np.random.SeedSequence(12))
    assert sums.shape == (40_000, 3) and sums.dtype == np.float32
    assert np.array_equal(sums, np.round(sums))
    assert float(sums.mean()) == pytest.approx(100.0, abs=0.1)
    assert float(sums.var()) == pytest.approx(50.0, rel=0.03)


# --------------------------------------------------------------------------------------
# A set
# --------------------------------------------------------------------------------------


def _counting_set(
    monkeypatch: pytest.MonkeyPatch, plan: tuple[Any, ...], family: Any
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run a set whose event streams hold their own second and whose features are window means."""
    seen: dict[str, Any] = {"central": [], "period": []}

    def stream(rho: F64, n_eggs: int, seed: int) -> npt.NDArray[np.float32]:
        return np.repeat(np.arange(rho.size, dtype=np.float32)[:, None], n_eggs, axis=1)

    def features(sums: npt.NDArray[np.float32], geometry: Any, *, with_triples: bool) -> Any:
        out = np.zeros((sums.shape[0], 1_364), dtype=np.float64)
        out[:, 0] = sums.astype(np.float64).mean(axis=(1, 2))
        return out, None

    def central(x: F64, y: F64, **kwargs: Any) -> dict[str, Any]:
        seen["central"].append((x.copy(), y.copy(), kwargs))
        return {"p": 0.5, "statistic": 0.0, "levels": [0.0] * 5}

    def period(sums: F64, squares: F64, tiles: Any, **kwargs: Any) -> dict[str, Any]:
        seen["period"].append((sums.copy(), squares.copy(), tiles.copy(), kwargs))
        return {"p": 0.5, "statistic": 0.0, "levels": [0.0] * 5}

    monkeypatch.setattr(tree, "event_span", stream)
    monkeypatch.setattr(tree, "window_features", features)
    monkeypatch.setattr(driver, "central_test", central)
    monkeypatch.setattr(driver, "period_test", period)
    monkeypatch.setattr(driver, "span_basis", lambda features, c: np.eye(1_364)[:, :1])
    monkeypatch.setattr(driver, "in_span", lambda features, basis, c: features[:, :1])
    monkeypatch.setattr(
        driver, "tile_level_test", lambda x, y, **kw: {"p": 0.5, "shape": (x.shape, y.shape)}
    )
    row = driver.run_set(family, 0, plan, geometry=QUICK)
    return row, seen


def test_each_rule_reads_its_own_seconds_of_one_event_stream(
    monkeypatch: pytest.MonkeyPatch, plan: tuple[Any, ...]
) -> None:
    family = driver.family_named("eggs_65")
    _, seen = _counting_set(monkeypatch, plan, family)
    ((x, y, kwargs),) = seen["central"]
    # The central window's mean second is its first second plus 449.5, in the block that holds it.
    assert x[:, 0].tolist() == [s.central_first + 449.5 for s in plan]
    assert y.shape == (10 * len(plan), 1_364)
    assert kwargs["c"] == 0.5 and kwargs["n_perm"] == 199
    # A block of n tiles sums their mean seconds: Σ (900 i + 449.5), over the event's blocks.
    expected = [sum(sum(900 * i + 449.5 for i in range(b.tiles)) for b in s.blocks) for s in plan]
    for sums, squares, tiles, kwargs in seen["period"]:
        assert sums[:, 0, 0].tolist() == expected
        assert tiles.tolist() == [s.n_tiles for s in plan]
        assert squares.shape == (*sums.shape[:2], 5)
        assert kwargs["c"] == 0.5 and kwargs["n_perm"] == 199


def test_each_reading_takes_its_shadows_under_both_weightings(
    monkeypatch: pytest.MonkeyPatch, plan: tuple[Any, ...]
) -> None:
    family = driver.family_named("structured")
    row, seen = _counting_set(monkeypatch, plan, family)
    cells = [name for name, _, _ in family.cells]
    assert list(row["cells"]) == cells
    per_cell = len(seen["period"]) // len(cells)
    assert per_cell == 4 * 2  # near_2, near_5, all_10 and far_5, under two weightings
    stacks = [sums for sums, _, _, _ in seen["period"][:per_cell]]
    powers = [kwargs["power"] for _, _, _, kwargs in seen["period"][:per_cell]]
    assert [s.shape[1] - 1 for s in stacks] == [2, 2, 5, 5, 10, 10, 5, 5]
    assert powers == [0.0, -0.5] * 4
    whole = stacks[4]
    assert np.array_equal(stacks[0][:, 1:], whole[:, 1:3])
    assert np.array_equal(stacks[2][:, 1:], whole[:, 1:6])
    assert np.array_equal(stacks[6][:, 1:], whole[:, 6:11])
    # One draw of shadows serves the family's cells.
    assert np.array_equal(seen["period"][per_cell][0][:, 1:], stacks[0][:, 1:])
    for name in cells:
        assert set(row["cells"][name]["period"]) == {"near_2", "near_5", "all_10", "far_5"}
        assert set(row["cells"][name]["period"]["near_5"]) == {"tile", "event"}
    # The comparison is read in the null cell alone, on the event's tiles against five shadows'.
    n_tiles = sum(s.n_tiles for s in plan)
    assert row["cells"]["null_structured"]["tile_level"]["shape"] == (
        (n_tiles, 1),
        (5 * n_tiles, 1),
    )
    assert "tile_level" not in row["cells"]["spread_1_structured"]


def test_near_shadows_carry_the_event_s_year_term_and_far_ones_their_own(
    monkeypatch: pytest.MonkeyPatch, plan: tuple[Any, ...]
) -> None:
    terms: list[tuple[int, float]] = []
    real = driver.variance_multipliers

    def spy(schedule: Any, year_term: float, rng: Any) -> Any:
        terms.append((schedule.event_id, year_term))
        return real(schedule, year_term, rng)

    monkeypatch.setattr(driver, "variance_multipliers", spy)
    _counting_set(monkeypatch, plan, driver.family_named("structured"))
    n = len(plan)
    shadows = terms[10 * n : 10 * n + 10 * n]
    by_event: dict[int, list[float]] = {}
    for event_id, term in shadows:
        by_event.setdefault(event_id, []).append(term)
    year_term: dict[int, float] = {}
    for schedule in plan:
        near, far = by_event[schedule.event_id][:5], by_event[schedule.event_id][5:]
        assert len(set(near)) == 1 and len(set(far)) == 5 and near[0] not in far
        assert year_term.setdefault(schedule.year, near[0]) == near[0]
    # Two events of 2003 and two of 2005 share their year's term; the years differ.
    assert len(set(year_term.values())) == len(year_term) == 5
    # Each cell's events carry their year's term too.
    events = terms[20 * n :]
    assert all(term == year_term[plan[i % n].year] for i, (_, term) in enumerate(events))


def test_a_structured_set_scales_every_draw_and_a_plain_one_none(
    monkeypatch: pytest.MonkeyPatch, plan: tuple[Any, ...]
) -> None:
    calls: list[tuple[tuple[int, ...], tuple[int, ...]]] = []

    def marked(trial_sums: npt.NDArray[np.float32], multiplier: F64) -> npt.NDArray[np.float32]:
        calls.append((trial_sums.shape, multiplier.shape))
        return np.asarray(trial_sums + np.float32(1_000.0), dtype=np.float32)

    monkeypatch.setattr(driver, "scaled", marked)
    _, seen = _counting_set(monkeypatch, plan, driver.family_named("structured"))
    # A scaled draw is marked by 1,000 a second, so a window's mean carries it once. The null
    # cell's events are null draws about 100; the effect cell's hold their own second.
    null_x, y, _ = seen["central"][0]
    assert np.all(null_x[:, 0] > 1_050.0) and np.all(null_x[:, 0] < 1_150.0)
    assert np.all(y[:, 0] > 1_050.0) and np.all(y[:, 0] < 1_150.0)
    x, _, _ = seen["central"][1]
    assert x[:, 0].tolist() == [s.central_first + 449.5 + 1_000.0 for s in plan]
    per_cell = len(seen["period"]) // 2
    sums, _, tiles, _ = seen["period"][per_cell + 4]
    marked_events = [
        sum(sum(900 * i + 449.5 + 1_000.0 for i in range(b.tiles)) for b in s.blocks) for s in plan
    ]
    assert sums[:, 0, 0].tolist() == marked_events
    assert np.all(sums[:, 1:, 0] > 1_050.0 * tiles[:, None])
    assert np.all(sums[:, 1:, 0] < 1_150.0 * tiles[:, None])
    null_sums = seen["period"][4][0]
    assert np.all(null_sums[:, 0, 0] > 1_050.0 * tiles) and np.all(
        null_sums[:, 0, 0] < 1_150.0 * tiles
    )
    # Every multiplier matches its draw: a second of every window, tile and block.
    assert all(sums_shape[:-1] == multiplier_shape for sums_shape, multiplier_shape in calls)
    blocks = sum(len(s.blocks) for s in plan)
    assert len(calls) == 10 + 10 * len(plan) + 2 * blocks

    calls.clear()
    _counting_set(monkeypatch, plan, driver.family_named("eggs_65"))
    assert calls == []


@pytest.mark.slow
def test_a_real_set_holds_every_reading_and_follows_its_seed(plan: tuple[Any, ...]) -> None:
    family = driver.family_named("structured")
    a = driver.run_set(family, 3, plan, geometry=QUICK, tile_level_permutations=49)
    b = driver.run_set(family, 3, plan, geometry=QUICK, tile_level_permutations=49)
    other = driver.run_set(family, 4, plan, geometry=QUICK, tile_level_permutations=49)
    assert a["cells"] == b["cells"] and a["cells"] != other["cells"]
    assert (a["family"], a["replicate"]) == ("structured", 3)
    for cell in a["cells"].values():
        for result in [cell["central"], *[r for w in cell["period"].values() for r in w.values()]]:
            assert 0.0 < result["p"] <= 1.0 and len(result["levels"]) == 5
            assert sum(result["levels"]) == pytest.approx(result["statistic"])
    assert a["cells"]["null_structured"]["tile_level"]["n_perm"] == 49
    json.dumps(a)


# --------------------------------------------------------------------------------------
# The plan and its tasks
# --------------------------------------------------------------------------------------

FULL = {"plain": 600, "structured": 400, "eggs_65": 200}


def _design(plan: tuple[Any, ...], replicates: dict[str, int] | None = None) -> dict[str, Any]:
    design: dict[str, Any] = driver.design_record(
        plan,
        replicates=replicates or {"plain": 3, "structured": 2, "eggs_65": 2},
        calendar_sha256="abc",
    )
    return design


def test_the_plan_records_the_design_and_reads_back(plan: tuple[Any, ...]) -> None:
    design = _design(plan)
    assert design["seed"] == driver.SEED == 2026112001
    assert design["candidate"] == "near_5" and design["shadows"] == 10 and design["near"] == 5
    assert design["schedules"][0] == json.loads(json.dumps(asdict(plan[0])))
    read, geometry, replicates = driver.read_design(json.loads(json.dumps(design)))
    assert read == plan and geometry == tree.REGISTERED
    assert replicates == {"plain": 3, "structured": 2, "eggs_65": 2}


@pytest.mark.parametrize(
    "edit",
    [
        lambda d: d.__setitem__("seed", 1),
        lambda d: d.__setitem__("candidate", "all_10"),
        lambda d: d.__setitem__("tile_seconds", 600),
        lambda d: d["schedules"][0].pop("year"),
        lambda d: d["replicates"].__setitem__("plain", 0),
        lambda d: d["replicates"].pop("eggs_65"),
        lambda d: d.pop("geometry"),
        lambda d: d["families"][0].__setitem__("replicates", 5),
    ],
)
def test_an_edited_plan_is_refused(plan: tuple[Any, ...], edit: Any) -> None:
    design = _design(plan)
    edit(design)
    with pytest.raises(ValueError):
        driver.read_design(design)


def test_the_task_table_is_one_set_a_task_ordered_by_replicate(plan: tuple[Any, ...]) -> None:
    table = driver.task_table(_design(plan, FULL))
    assert len(table) == 1_200 and len({t.name for t in table}) == 1_200
    assert [t.name for t in table[:4]] == [
        "plain_r0000",
        "structured_r0000",
        "eggs_65_r0000",
        "plain_r0001",
    ]
    assert [t.replicate for t in table] == sorted(t.replicate for t in table)
    assert table[-1].name == "plain_r0599"


def test_a_task_off_the_plan_is_refused(plan: tuple[Any, ...]) -> None:
    with pytest.raises(ValueError):
        driver.run_task(driver.PeriodTask("plain", 3), _design(plan))
    with pytest.raises(ValueError):
        driver.family_named("nowhere")


# --------------------------------------------------------------------------------------
# The reading
# --------------------------------------------------------------------------------------


def _result(p: float, levels: tuple[float, ...] = (0.0, 0.5, 0.1, 0.35, 0.05)) -> dict[str, Any]:
    return {"p": p, "statistic": sum(levels), "levels": list(levels)}


def _cell(p_values: tuple[float, float], family: Any, name: str) -> dict[str, Any]:
    central, period = p_values
    readings = ["near_2", "near_5", "all_10"] + (["far_5"] if family.structured else [])
    cell: dict[str, Any] = {
        "central": _result(central),
        "period": {r: {"tile": _result(period), "event": _result(period / 2)} for r in readings},
    }
    if name.startswith("null"):
        cell["tile_level"] = {"p": period, "statistic": 0.0, "n_perm": 2_000}
    return cell


def _write(records: Path, design: dict[str, Any], p_of: Any, commit: str = "abc1234") -> None:
    records.mkdir(parents=True, exist_ok=True)
    digest = driver.design_digest(design)
    for task in driver.task_table(design):
        family = driver.family_named(task.family)
        row = {
            "family": task.family,
            "replicate": task.replicate,
            "cells": {
                name: _cell(p_of(name, task.replicate), family, name) for name, _, _ in family.cells
            },
            "seconds": {"events": 2.0 + task.replicate},
        }
        doc = {
            "task": asdict(task),
            "design_sha256": digest,
            "set": row,
            "provenance": {"git_head": commit, "peak_rss_self_gb": 1.5},
        }
        (records / f"{task.name}.json").write_text(json.dumps(doc), encoding="utf-8")


def test_the_combination_is_twice_the_smaller_p_and_at_most_one() -> None:
    assert driver.combined(0.01, 0.2) == 0.02
    assert driver.combined(0.3, 0.004) == 0.008
    assert driver.combined(0.7, 0.6) == 1.0


def test_the_level_share_region_is_section_7_6_s() -> None:
    assert driver.in_level_share_region([0.0, 0.25, 0.3, 0.3, 0.15])
    assert not driver.in_level_share_region([0.0, 0.24, 0.31, 0.3, 0.15])
    assert not driver.in_level_share_region([0.0, 0.3, 0.3, 0.24, 0.16])
    assert not driver.in_level_share_region([0.0, -0.5, 0.1, 0.1, 0.1])


def test_the_upper_tail_is_the_exact_binomial_s() -> None:
    by_hand = sum(math.comb(20, k) * 0.05**k * 0.95 ** (20 - k) for k in range(3, 21))
    assert driver.upper_tail({"count": 3, "n": 20}) == pytest.approx(by_hand, rel=1e-12)
    assert driver.upper_tail({"count": 0, "n": 20}) == 1.0


def test_a_crossing_is_interpolated_in_the_log_of_the_multiple() -> None:
    # Between 0.75 (0.6) and 1 (0.9), 0.80 is two thirds of the way in log₁₀.
    points = [(0.5, 0.2), (0.75, 0.6), (1.0, 0.9), (1.5, 1.0)]
    assert driver.crossing(points) == pytest.approx(0.75 * (1.0 / 0.75) ** (2 / 3), rel=1e-12)
    assert driver.crossing([(0.5, 0.85), (1.0, 0.9)]) == 0.5
    assert driver.crossing([(0.5, 0.1), (1.0, 0.79)]) is None


def test_a_cell_s_shares_are_counted_over_its_family_s_sets(
    plan: tuple[Any, ...], tmp_path: Path
) -> None:
    design = _design(plan, {"plain": 4, "structured": 2, "eggs_65": 2})
    # Central p 0.02 in sets 0 and 1; period p 0.04 (tile) and 0.02 (event) in sets 1 and 2.
    _write(
        tmp_path,
        design,
        lambda name, r: (0.02 if r < 2 else 0.5, 0.04 if r in (1, 2) else 0.9),
    )
    doc = driver.compose(tmp_path, design)
    cell = doc["cells"]["spread_1"]
    assert cell["n"] == 4
    assert cell["central"]["rejects"]["0.05"]["count"] == 2
    assert cell["central"]["rejects"]["0.025"]["count"] == 2
    assert cell["central"]["rejects"]["0.005"]["count"] == 0
    assert cell["period"]["near_5"]["tile"]["rejects"]["0.05"]["count"] == 2
    assert cell["period"]["near_5"]["tile"]["rejects"]["0.025"]["count"] == 0
    assert cell["period"]["near_5"]["event"]["rejects"]["0.025"]["count"] == 2
    # Twice the smaller p: 0.04, 0.04, 0.08 and 1 under tile; 0.04, 0.04, 0.04 and 0.9 under event.
    assert cell["combination"]["near_5"]["tile"]["0.05"]["count"] == 2
    assert cell["combination"]["near_5"]["event"]["0.05"]["count"] == 3
    assert cell["central"]["in_level_share_region"]["count"] == 4
    assert cell["central"]["in_level_share_region_given_rejects"]["n"] == 2
    assert cell["central"]["median_statistic"] == pytest.approx(1.0)
    assert "tile_level" not in cell and doc["cells"]["null"]["tile_level"]["0.05"]["count"] == 2
    assert set(doc["cells"]["null_structured"]["period"]) == {"near_2", "near_5", "all_10", "far_5"}
    assert doc["cells"]["field_65"]["n"] == 2
    assert doc["commit"] == "abc1234" and doc["peak_rss_gb"] == 1.5
    assert doc["core_seconds_per_set"]["plain"]["events"] == {"mean": 3.5, "max": 5.0}


def _lines_cells(rates: dict[str, tuple[float, float]], null_count: int = 5) -> dict[str, Any]:
    """Cells whose combination rejects at ``rates[cell] = (tile, event)`` of 200 sets."""

    def rate(share: float, n: int = 200) -> dict[str, Any]:
        return {"count": round(share * n), "n": n, "rate": round(share * n) / n}

    cells: dict[str, Any] = {}
    for name, (tile, event) in rates.items():
        cells[name] = {
            "combination": {
                "near_5": {"tile": {"0.05": rate(tile)}, "event": {"0.05": rate(event)}}
            }
        }
    level = {"0.05": rate(null_count / 200)}
    for name in ("null", "null_structured"):
        cells[name] = {
            "central": {"rejects": level},
            "period": {"near_5": {"tile": {"rejects": level}, "event": {"rejects": level}}},
            "combination": {"near_5": {"tile": level, "event": level}},
        }
    return cells


def test_the_weighting_adopted_is_the_one_with_the_higher_lower_rate() -> None:
    # Tile: 0.70 and 0.95, lower 0.70. Event: 0.90 and 0.85, lower 0.85. The gap is over two SE.
    clear = _lines_cells(
        {"spread_1": (0.70, 0.90), "field_65": (0.95, 0.85), "window_1": (0.97, 0.99)}
    )
    got = driver.weighting_adopted(clear)
    assert got["adopted"] == "event"
    assert got["lower_rate"]["tile"]["rate"] == 0.70 and got["lower_rate"]["event"]["rate"] == 0.85
    assert got["standard_error"] == pytest.approx(math.sqrt(0.7 * 0.3 / 200 + 0.85 * 0.15 / 200))
    # A gap of 0.04 against a standard error of about 0.04 is not over two of them.
    close = _lines_cells(
        {"spread_1": (0.80, 0.84), "field_65": (0.95, 0.95), "window_1": (0.97, 0.99)}
    )
    assert driver.weighting_adopted(close)["adopted"] == "tile"
    # The tile weighting is kept where it is the higher.
    behind = _lines_cells(
        {"spread_1": (0.90, 0.60), "field_65": (0.95, 0.95), "window_1": (0.97, 0.99)}
    )
    assert driver.weighting_adopted(behind)["adopted"] == "tile"


def test_the_lines_are_read_on_the_weighting_adopted() -> None:
    cells = _lines_cells(
        {"spread_1": (0.70, 0.90), "field_65": (0.95, 0.85), "window_1": (0.99, 0.94)}
    )
    got = driver.lines(cells)
    assert got["weighting"]["adopted"] == "event"
    assert got["spread"]["rate"] == 0.90 and got["spread"]["held"] is True
    assert got["window"]["rate"] == 0.94 and got["window"]["held"] is False
    assert set(got["level"]) == {
        "null central",
        "null period tile",
        "null period event",
        "null combination tile",
        "null combination event",
        "null_structured period tile",
        "null_structured period event",
    }
    assert all(v["held"] for v in got["level"].values())


def test_a_null_count_whose_tail_is_under_one_in_a_hundred_does_not_hold() -> None:
    rates = {"spread_1": (0.9, 0.9), "field_65": (0.9, 0.9), "window_1": (0.99, 0.99)}
    # Of 200 at 0.05, 18 or more has probability 0.0117 and 19 or more 0.0054.
    assert all(v["held"] for v in driver.lines(_lines_cells(rates, 18))["level"].values())
    off = driver.lines(_lines_cells(rates, 19))["level"]
    assert not any(v["held"] for v in off.values())
    assert off["null central"]["upper_tail"] == pytest.approx(float(binom.sf(18, 200, 0.05)))


def test_the_whole_run_s_table_composes_with_every_cell_at_its_family_s_count(
    plan: tuple[Any, ...], tmp_path: Path
) -> None:
    design = _design(plan, FULL)
    # Each cell's central rule rejects in the sets whose replicate divides by 20.
    _write(tmp_path, design, lambda name, r: (0.01 if r % 20 == 0 else 0.6, 0.6))
    doc = driver.compose(tmp_path, design)
    counts = {name: cell["n"] for name, cell in doc["cells"].items()}
    assert counts == {
        "null": 600,
        "spread_0.5": 600,
        "spread_0.75": 600,
        "spread_1": 600,
        "spread_1.5": 600,
        "window_1": 600,
        "hour_1": 600,
        "field_30": 600,
        "null_structured": 400,
        "spread_1_structured": 400,
        "field_65": 200,
    }
    assert doc["cells"]["null"]["central"]["rejects"]["0.05"]["count"] == 30
    assert doc["cells"]["field_65"]["central"]["rejects"]["0.05"]["count"] == 10
    assert doc["lines"]["level"]["null central"]["held"] is True
    assert (
        doc["lines"]["spread"]["held"] is False and doc["lines"]["weighting"]["adopted"] == "tile"
    )
    assert doc["spread_curve"]["near_5"]["tile"]["combination_reaches_target_at"] is None
    assert set(doc["spread_curve"]["near_5"]["tile"]["median_statistic"]) == {
        "spread_0.5",
        "spread_0.75",
        "spread_1",
        "spread_1.5",
    }


def test_incomplete_or_foreign_records_are_refused(plan: tuple[Any, ...], tmp_path: Path) -> None:
    design = _design(plan)
    _write(tmp_path, design, lambda name, r: (0.5, 0.5))
    victim = tmp_path / "plain_r0001.json"
    kept = victim.read_text(encoding="utf-8")
    victim.unlink()
    with pytest.raises(ValueError):
        driver.compose(tmp_path, design)
    victim.write_text(kept, encoding="utf-8")
    (tmp_path / "plain_r0099.json").write_text(kept, encoding="utf-8")
    with pytest.raises(ValueError):
        driver.compose(tmp_path, design)
    (tmp_path / "plain_r0099.json").unlink()
    edits: tuple[Callable[[dict[str, Any]], Any], ...] = (
        lambda d: d.__setitem__("design_sha256", "other"),
        lambda d: d["set"].__setitem__("replicate", 0),
        lambda d: d["set"].__setitem__("family", "structured"),
        lambda d: d["provenance"].__setitem__("git_head", "fff0000"),
        lambda d: d["provenance"].__setitem__("git_head", None),
        lambda d: d["set"]["cells"].pop("null"),
    )
    for edit in edits:
        doc = json.loads(kept)
        edit(doc)
        victim.write_text(json.dumps(doc), encoding="utf-8")
        with pytest.raises(ValueError):
            driver.compose(tmp_path, design)
    victim.write_text(kept, encoding="utf-8")
    assert driver.compose(tmp_path, design)["sets"] == {"plain": 3, "structured": 2, "eggs_65": 2}


# --------------------------------------------------------------------------------------
# The steps
# --------------------------------------------------------------------------------------


def _run(monkeypatch: pytest.MonkeyPatch, *argv: str) -> int:
    monkeypatch.setattr(sys, "argv", ["study1_period_rule.py", *argv])
    result: int = driver.main()
    return result


@pytest.fixture
def staged(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A pilot plan of one set a family on the small calendar, with the code checks stubbed."""
    calendar = tmp_path / "calendar.json"
    calendar.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(driver, "load_main_set_calendar", lambda path: _calendar())
    monkeypatch.setattr(driver, "start_state", lambda path: "abc1234")
    monkeypatch.setattr(driver, "unmoved", lambda commit, path: None)
    assert (
        _run(
            monkeypatch,
            "plan",
            "--calendar",
            str(calendar),
            "--out",
            str(tmp_path / "plan.json"),
            "--pilot",
            "1",
        )
        == 0
    )
    return tmp_path


def test_the_plan_step_writes_once_and_the_count_step_prints_its_tasks(
    monkeypatch: pytest.MonkeyPatch, staged: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    design = json.loads((staged / "plan.json").read_text(encoding="utf-8"))
    assert design["replicates"] == {"plain": 1, "structured": 1, "eggs_65": 1}
    assert (
        design["calendar_sha256"]
        == "44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a"
    )
    capsys.readouterr()
    assert _run(monkeypatch, "count", "--plan", str(staged / "plan.json")) == 0
    assert capsys.readouterr().out.strip() == "3"
    with pytest.raises(SystemExit):
        _run(
            monkeypatch,
            "plan",
            "--calendar",
            str(staged / "calendar.json"),
            "--out",
            str(staged / "plan.json"),
        )
    with pytest.raises(SystemExit):
        _run(
            monkeypatch,
            "plan",
            "--calendar",
            str(staged / "calendar.json"),
            "--out",
            str(staged / "p2.json"),
            "--pilot",
            "0",
        )


def test_the_task_step_writes_once_names_its_commit_and_refuses_an_index_off_the_table(
    monkeypatch: pytest.MonkeyPatch, staged: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ran: list[tuple[str, int]] = []

    def fake_set(family: Any, replicate: int, plan: Any, **kwargs: Any) -> dict[str, Any]:
        ran.append((family.name, replicate))
        return {"family": family.name, "replicate": replicate, "cells": {}, "seconds": {}}

    monkeypatch.setattr(driver, "run_set", fake_set)
    args = ("task", "--plan", str(staged / "plan.json"), "--out", str(staged / "records"))
    assert _run(monkeypatch, *args, "--index", "1") == 0
    doc = json.loads((staged / "records" / "structured_r0000.json").read_text(encoding="utf-8"))
    assert ran == [("structured", 0)] and doc["provenance"]["git_head"] == "abc1234"
    assert doc["task"] == {"family": "structured", "replicate": 0}
    assert _run(monkeypatch, *args, "--index", "1") == 0
    assert ran == [("structured", 0)] and "already recorded" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        _run(monkeypatch, *args, "--index", "3")


def test_a_task_whose_code_moved_writes_nothing(
    monkeypatch: pytest.MonkeyPatch, staged: Path
) -> None:
    def moved(commit: str, path: Path) -> None:
        raise RuntimeError("the driver changed")

    monkeypatch.setattr(driver, "unmoved", moved)
    monkeypatch.setattr(
        driver,
        "run_set",
        lambda family, replicate, plan, **kw: {"family": family.name, "replicate": replicate},
    )
    with pytest.raises(SystemExit):
        _run(
            monkeypatch,
            "task",
            "--plan",
            str(staged / "plan.json"),
            "--out",
            str(staged / "records"),
            "--index",
            "0",
        )
    assert not (staged / "records").exists()


def test_both_drivers_are_checked_and_must_name_one_commit(
    monkeypatch: pytest.MonkeyPatch, staged: Path
) -> None:
    checked: list[str] = []

    def state(path: Path) -> str:
        checked.append(path.name)
        return "abc1234" if path.name == "study1_period_rule.py" else "fff0000"

    monkeypatch.setattr(driver, "start_state", state)
    with pytest.raises(SystemExit):
        _run(
            monkeypatch,
            "task",
            "--plan",
            str(staged / "plan.json"),
            "--out",
            str(staged / "records"),
            "--index",
            "0",
        )
    assert sorted(checked) == ["study1_period_rule.py", "study1_tree_power.py"]


def test_the_compose_step_refuses_a_foreign_plan_missing_records_and_an_existing_output(
    monkeypatch: pytest.MonkeyPatch, staged: Path, plan: tuple[Any, ...]
) -> None:
    design = json.loads((staged / "plan.json").read_text(encoding="utf-8"))
    out = staged / "rule.json"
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
    _write(staged / "records", design, lambda name, r: (0.5, 0.5))
    assert _run(monkeypatch, *args) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["candidate"] == "near_5"
    with pytest.raises(SystemExit):
        _run(monkeypatch, *args)
    design["seed"] = 5
    (staged / "foreign.json").write_text(json.dumps(design), encoding="utf-8")
    with pytest.raises(SystemExit):
        _run(monkeypatch, "count", "--plan", str(staged / "foreign.json"))
