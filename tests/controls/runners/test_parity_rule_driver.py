"""The parity reading's measurement driver: its halves, its readings, its push cells and records.

Oracles, by part:

- **The halves**: the identity itself on the real feature map. A window mirrored about the
  trial-sum mean has its network z-series negated, so its even coordinates are unchanged and its
  odd ones negated; and a correlation lands in the even half, a push in the odd.
- **The readings**: stage 1's Test A, as registered, run on features whose other half is zeroed,
  on the same permutations; counts and the max-statistic worked by hand.
- **A push**: the event's mean network z, Σ shift · √N / √S, typed here.
- **A set**: streams whose values are their own second, so what each rule read can be counted.
- **The reading of a run**: shares, tails, crossings and the direction line on hand-built sets.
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
from gcpsig.controls.anchor import GCP_ANCHOR_Z0
from gcpsig.paths.signature import _level_offsets

_ROOT = Path(__file__).parents[3]
_PATH = _ROOT / "scripts" / "study1_parity_rule.py"

F64 = npt.NDArray[np.float64]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_parity_rule", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_parity_rule"] = module
    spec.loader.exec_module(module)
    return module


driver = _load()
period = driver.period
tree = driver.tree

T0 = pd.Timestamp("2003-06-01T12:00:00", tz="UTC")
#: Registered seconds of six one-window events, and a seventh with two windows a day apart.
LENGTHS = (600, 900, 2_000, 2_700, 5_400, 10_800)
TWO_WINDOWS = (1_800, 3_600)
QUICK = replace(tree.REGISTERED, B=199)
ORDER, SLICES = driver.group_order(5)
EVEN = np.concatenate([np.arange(a, b) for a, b in SLICES[0::2]])
ODD = np.concatenate([np.arange(a, b) for a, b in SLICES[1::2]])
#: Where the driver's order puts the registered feature's second coordinate (S_lead).
MARK = int(np.flatnonzero(ORDER == 1)[0])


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
    schedules: tuple[Any, ...] = period.schedules(_calendar())
    return schedules


# --------------------------------------------------------------------------------------
# The design, as the docstring states it
# --------------------------------------------------------------------------------------


def test_the_families_cells_and_sets_are_the_docstring_s() -> None:
    assert {f.name: (f.n_eggs, f.structured, f.replicates) for f in driver.FAMILIES} == {
        "plain": (30, False, 600),
        "structured": (30, True, 400),
    }
    assert list(driver.FAMILIES[0].cells) == [
        ("null", "null", 0.0),
        ("spread_0.5", "spread", 0.5),
        ("spread_0.625", "spread", 0.625),
        ("spread_0.75", "spread", 0.75),
        ("spread_1", "spread", 1.0),
        ("window_0.5", "window", 0.5),
        ("window_0.625", "window", 0.625),
        ("window_0.75", "window", 0.75),
        ("window_1", "window", 1.0),
        ("hour_1", "hour", 1.0),
        ("push_window", "push_window", 0.4),
        ("push_spread", "push_spread", 0.45),
    ]
    assert list(driver.FAMILIES[1].cells) == [
        ("null_structured", "null", 0.0),
        ("spread_1_structured", "spread", 1.0),
    ]


def test_the_candidate_the_readings_and_the_lines_are_the_docstring_s() -> None:
    assert driver.SEED == 2026112303
    assert driver.CANDIDATE == "pair" and driver.REGISTERED_READING == "whole"
    assert driver.READINGS == ("whole", "even", "odd", "pair", "maxt")
    assert (driver.SHADOWS, driver.POWER, driver.CENTRAL_BASELINES) == (5, -0.5, 10)
    assert (driver.TILE, driver.ALPHA, driver.STRICT, driver.C_PHI) == (900, 0.05, 0.005, 0.5)
    assert (driver.SPREAD_LINE, driver.WINDOW_LINE, driver.TAIL_FLOOR) == (0.80, 0.95, 0.01)
    assert driver.DIRECTION_SLACK == 0.05 and driver.TARGET == 0.80
    assert dict(driver.PUSH_CELLS) == {
        "push_window": ("window", "central"),
        "push_spread": ("spread", "period"),
    }
    assert tree.REGISTERED.B == 10_000


# --------------------------------------------------------------------------------------
# The halves
# --------------------------------------------------------------------------------------


def test_the_order_keeps_every_coordinate_and_puts_two_halves_a_level() -> None:
    assert sorted(ORDER.tolist()) == list(range(1_364))
    # Half of each level's 4ⁿ words have an odd number of path letters.
    assert [b - a for a, b in SLICES] == [2, 2, 8, 8, 32, 32, 128, 128, 512, 512]
    assert SLICES[0][0] == 0 and all(
        SLICES[i][1] == SLICES[i + 1][0] for i in range(len(SLICES) - 1)
    )
    for level, (first, end) in enumerate(_level_offsets(4, 5)):
        both = ORDER[SLICES[2 * level][0] : SLICES[2 * level + 1][1]]
        assert sorted(both.tolist()) == list(range(first, end))
    # Level 1's even pair is the two time channels and its odd pair the two path channels.
    assert ORDER[:4].tolist() == [0, 2, 1, 3]


def _features(sums: npt.NDArray[np.float32], n_eggs: int) -> F64:
    raw: F64 = tree.window_features(sums, replace(QUICK, n_eggs=n_eggs), with_triples=False)[0]
    return raw[:, ORDER]


def test_negating_the_series_keeps_the_even_groups_and_flips_the_odd_ones() -> None:
    sums = np.stack(
        [period.null_seconds(900, 12, np.random.SeedSequence([7, i])) for i in range(4)]
    )
    # 200 − x mirrors a trial sum about its mean of 100, which negates every egg's z.
    f, mirrored = _features(sums, 12), _features(np.float32(200.0) - sums, 12)
    scale = np.abs(f).max(axis=0) + 1e-300
    assert np.all(np.abs(mirrored[:, EVEN] - f[:, EVEN]) <= 1e-9 * scale[EVEN])
    assert np.all(np.abs(mirrored[:, ODD] + f[:, ODD]) <= 1e-9 * scale[ODD])
    # The check has something to read: every odd group moves, and every even one is not zero.
    for first, end in SLICES:
        assert np.abs(f[:, first:end]).max() > 0.0


@pytest.fixture(scope="module")
def contrasts() -> dict[str, F64]:
    """Null windows, windows under a strong correlation, and windows under a push.

    The push is 0.01 SD an egg: a window's summed network z moves by about its own SD, and the
    second moment by a thousandth, so what a push adds to the even half is under its noise.
    """
    n, eggs = 60, 12
    null = np.stack(
        [period.null_seconds(900, eggs, np.random.SeedSequence([11, i])) for i in range(2 * n)]
    )
    rho = np.stack([tree.event_span(np.full(900, 0.05), eggs, 100 + i) for i in range(n)])
    push = np.stack(
        [
            driver.push_span(np.full(900, 0.01), eggs, np.random.SeedSequence([12, i]))
            for i in range(n)
        ]
    )
    return {
        "baseline": _features(null[:n], eggs),
        "null": _features(null[n:], eggs),
        "rho": _features(rho, eggs),
        "push": _features(push, eggs),
    }


def test_a_correlation_lands_in_the_even_half_and_a_push_in_the_odd(
    contrasts: dict[str, F64],
) -> None:
    y = contrasts["baseline"]
    rho = driver.central_parity(contrasts["rho"], y, SLICES, n_perm=199, seed=3)
    push = driver.central_parity(contrasts["push"], y, SLICES, n_perm=199, seed=3)
    assert rho["p"]["even"] == 1 / 200 and rho["p"]["odd"] > 0.05
    assert rho["statistic"]["even"] > 50 * abs(rho["statistic"]["odd"])
    assert push["p"]["odd"] == 1 / 200 and push["p"]["even"] > 0.05
    assert push["statistic"]["odd"] > 10 * abs(push["statistic"]["even"])


# --------------------------------------------------------------------------------------
# The readings
# --------------------------------------------------------------------------------------


def test_the_readings_are_the_weighted_groups_counted_on_one_set_of_permutations() -> None:
    # Two levels, four groups; weights c²ⁿ at c = 0.5 are 0.25 and 0.0625.
    observed = np.array([4.0, 8.0, 16.0, 32.0])
    permuted = np.array(
        [
            [4.0, 0.0, 16.0, 0.0],  # even 2.0 (ties the observed), odd 0
            [0.0, 8.0, 0.0, 32.0],  # even 0, odd 4.0 (ties)
            [8.0, 8.0, 16.0, 32.0],  # even 3.0, odd 4.0 (ties): the whole is above
            [0.0, 0.0, 0.0, 0.0],
        ]
    )
    out = driver.read_parity(observed, permuted, 0.5)
    assert out["groups"] == [1.0, 2.0, 1.0, 2.0]
    assert out["statistic"] == {"whole": 6.0, "even": 2.0, "odd": 4.0}
    # A permutation that ties the observed statistic counts against it.
    assert out["p"]["even"] == (1 + 2) / 5
    assert out["p"]["odd"] == (1 + 2) / 5
    assert out["p"]["whole"] == (1 + 1) / 5
    # The max-statistic by hand: each half standardised by its permuted mean and SD (ddof = 1).
    even, odd = np.array([2.0, 0.0, 3.0, 0.0]), np.array([0.0, 4.0, 4.0, 0.0])
    z = [(h - h.mean()) / h.std(ddof=1) for h in (even, odd)]
    largest = np.maximum(*z)
    z_obs = [(2.0 - even.mean()) / even.std(ddof=1), (4.0 - odd.mean()) / odd.std(ddof=1)]
    by_hand = min((1 + int(np.sum(largest >= v))) / 5 for v in z_obs)
    assert out["p"]["maxt"] == pytest.approx(by_hand)


def test_groups_that_are_not_two_a_level_are_refused() -> None:
    with pytest.raises(ValueError):
        driver.read_parity(np.ones(3), np.ones((4, 3)))
    with pytest.raises(ValueError):
        driver.read_parity(np.ones(4), np.ones((4, 6)))
    with pytest.raises(ValueError):
        driver.read_parity(np.ones((2, 2)), np.ones((4, 4)))


def test_the_pair_is_twice_the_smaller_half_and_at_most_one() -> None:
    assert driver.pair(0.01, 0.3) == 0.02 and driver.pair(0.3, 0.01) == 0.02
    assert driver.pair(0.7, 0.9) == 1.0
    result = {"p": {"whole": 0.2, "even": 0.004, "odd": 0.6, "maxt": 0.007}}
    assert [driver.reading_p(result, r) for r in driver.READINGS] == [0.2, 0.004, 0.6, 0.008, 0.007]
    with pytest.raises(ValueError):
        driver.reading_p(result, "level_2")


def _zeroed(features: F64, keep: npt.NDArray[np.int64]) -> F64:
    """Features in the registered column order, every coordinate outside ``keep`` set to zero."""
    out = np.zeros_like(features)
    out[:, ORDER[keep]] = features[:, keep]
    return out


def test_the_central_readings_are_stage_1_s_test_a_on_each_half(
    contrasts: dict[str, F64],
) -> None:
    x, y = contrasts["rho"][:25], contrasts["baseline"]
    mine = driver.central_parity(x, y, SLICES, n_perm=199, seed=5)
    everything = np.arange(1_364)
    for reading, keep in (("whole", everything), ("even", EVEN), ("odd", ODD)):
        registered = period.central_test(
            _zeroed(x, keep), _zeroed(y, keep), c=0.5, n_perm=199, seed=5
        )
        assert mine["p"][reading] == registered["p"]
        assert mine["statistic"][reading] == pytest.approx(registered["statistic"], rel=1e-9)
    # The groups are each level's two halves at its weight, so a level's pair adds to stage 1's.
    levels = period.central_test(
        _zeroed(x, everything), _zeroed(y, everything), c=0.5, n_perm=9, seed=5
    )["levels"]
    assert [a + b for a, b in zip(mine["groups"][0::2], mine["groups"][1::2], strict=True)] == (
        pytest.approx(levels, rel=1e-9)
    )


def test_the_period_readings_are_stage_1_s_block_test_on_each_half(
    contrasts: dict[str, F64],
) -> None:
    # Four blocks of 3, 1, 5 and 2 tiles, an event and five shadows each, from real features.
    tiles = np.array([3, 1, 5, 2], dtype=np.int64)
    pool = np.concatenate([contrasts["null"], contrasts["baseline"], contrasts["rho"]])
    rng = np.random.default_rng(8)
    rows = [
        [pool[rng.choice(pool.shape[0], size=int(t), replace=False)] for _ in range(6)]
        for t in tiles
    ]

    def stacks(keep: npt.NDArray[np.int64] | None) -> tuple[F64, F64]:
        offsets = SLICES if keep is None else _level_offsets(4, 5)
        sums = np.empty((4, 6, 1_364))
        squares = np.empty((4, 6, len(offsets)))
        for b, block in enumerate(rows):
            for j, features in enumerate(block):
                f = features if keep is None else _zeroed(features, keep)
                sums[b, j] = f.sum(axis=0)
                squares[b, j] = period.level_squares(f, offsets)
        return sums, squares

    mine = driver.period_parity(*stacks(None), tiles, SLICES, n_perm=199, seed=6)
    for reading, keep in (("whole", np.arange(1_364)), ("even", EVEN), ("odd", ODD)):
        registered = period.period_test(*stacks(keep), tiles, power=-0.5, c=0.5, n_perm=199, seed=6)
        assert mine["p"][reading] == registered["p"]
        assert mine["statistic"][reading] == pytest.approx(registered["statistic"], rel=1e-9)


# --------------------------------------------------------------------------------------
# A push
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize("multiple", [0.4, 1.0])
def test_a_push_holds_the_multiple_of_z0_as_the_event_s_mean_network_z(
    plan: tuple[Any, ...], multiple: float
) -> None:
    for schedule in plan:
        for cell, seconds in (("push_spread", schedule.registered_seconds), ("push_window", 900)):
            blocks = [
                driver.push_block(cell, multiple, schedule, i, 30)
                for i in range(len(schedule.blocks))
            ]
            level = {float(v) for shift in blocks for v in shift[shift != 0]}
            assert len(level) == 1
            # Every egg raised by s SD moves the network z by s √N a second; over S seconds the
            # mean z is s √N · S / √S.
            z = level.pop() * math.sqrt(30) * seconds / math.sqrt(seconds)
            assert z == pytest.approx(multiple * GCP_ANCHOR_Z0, rel=1e-12)
            shape = "spread" if cell == "push_spread" else "window"
            for i, shift in enumerate(blocks):
                carried = period.rho_block(shape, 1.0, schedule, i, 30) > 0
                assert np.array_equal(shift != 0, carried)
            held = sum(int(np.count_nonzero(shift)) for shift in blocks)
            assert held == 900 if cell == "push_window" else held <= seconds


def test_a_cell_that_is_not_a_push_is_refused(plan: tuple[Any, ...]) -> None:
    with pytest.raises(ValueError):
        driver.push_block("spread_1", 1.0, plan[0], 0, 30)


def test_the_push_draw_is_the_binomial_with_its_rate_raised_second_by_second() -> None:
    shift = np.concatenate([np.zeros(30_000), np.full(30_000, 0.5)])
    sums = driver.push_span(shift, 3, np.random.SeedSequence(4))
    assert sums.shape == (60_000, 3) and sums.dtype == np.float32
    assert np.array_equal(sums, np.round(sums))
    # A shift of s SD is a mean of 100 + s √50; the variance stays 200 p (1 − p), about 50.
    assert float(sums[:30_000].mean()) == pytest.approx(100.0, abs=0.1)
    assert float(sums[30_000:].mean()) == pytest.approx(100.0 + 0.5 * math.sqrt(50.0), abs=0.1)
    assert float(sums[30_000:].var()) == pytest.approx(50.0, rel=0.03)
    again = driver.push_span(shift, 3, np.random.SeedSequence(4))
    other = driver.push_span(shift, 3, np.random.SeedSequence(5))
    assert np.array_equal(sums, again) and not np.array_equal(sums, other)


# --------------------------------------------------------------------------------------
# A set
# --------------------------------------------------------------------------------------


def _counting_set(
    monkeypatch: pytest.MonkeyPatch, plan: tuple[Any, ...], family: Any, carrying: float = 0.0
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run a set whose event streams hold their own second and whose features are window means.

    The mean sits in the registered feature's second coordinate, an odd one, which the driver's
    order moves to :data:`MARK`: a set that forgot to reorder would leave it where it was.
    """
    seen: dict[str, Any] = {"central": [], "period": [], "push": []}

    def stream(rho: F64, n_eggs: int, seed: int) -> npt.NDArray[np.float32]:
        # ``carrying`` is added to every second of a block that carries any of the effect.
        mark = np.float32(carrying if np.any(rho) else 0.0)
        return np.repeat(np.arange(rho.size, dtype=np.float32)[:, None], n_eggs, axis=1) + mark

    def pushed(shift: F64, n_eggs: int, seed_seq: Any) -> npt.NDArray[np.float32]:
        seen["push"].append(shift.copy())
        return stream(shift, n_eggs, 0) + np.float32(50_000.0)

    def features(sums: npt.NDArray[np.float32], geometry: Any, *, with_triples: bool) -> Any:
        out = np.zeros((sums.shape[0], 1_364), dtype=np.float64)
        out[:, 1] = sums.astype(np.float64).mean(axis=(1, 2))
        return out, None

    def central(x: F64, y: F64, slices: Any, **kwargs: Any) -> dict[str, Any]:
        seen["central"].append((x.copy(), y.copy(), slices, kwargs))
        return {"rule": "central"}

    def by_period(
        sums: F64, squares: F64, tiles: Any, slices: Any, **kwargs: Any
    ) -> dict[str, Any]:
        seen["period"].append((sums.copy(), squares.copy(), tiles.copy(), slices, kwargs))
        return {"rule": "period"}

    monkeypatch.setattr(tree, "event_span", stream)
    monkeypatch.setattr(driver, "push_span", pushed)
    monkeypatch.setattr(tree, "window_features", features)
    monkeypatch.setattr(driver, "central_parity", central)
    monkeypatch.setattr(driver, "period_parity", by_period)
    row = driver.run_set(family, 0, plan, geometry=QUICK)
    return row, seen


def test_each_rule_reads_its_own_seconds_of_one_event_stream(
    monkeypatch: pytest.MonkeyPatch, plan: tuple[Any, ...]
) -> None:
    family = driver.family_named("plain")
    row, seen = _counting_set(monkeypatch, plan, family)
    cells = [name for name, _, _ in family.cells]
    assert list(row["cells"]) == cells and len(seen["central"]) == len(seen["period"]) == 12
    assert all(
        cell == {"central": {"rule": "central"}, "period": {"rule": "period"}}
        for cell in row["cells"].values()
    )
    at = cells.index("spread_1")
    x, y, slices, kwargs = seen["central"][at]
    # The central window's mean second is its first second plus 449.5, in the block that holds it.
    assert x[:, MARK].tolist() == [s.central_first + 449.5 for s in plan]
    assert y.shape == (10 * len(plan), 1_364)
    assert slices == SLICES and kwargs["n_perm"] == 199
    # A block of n tiles sums their mean seconds: Σ (900 i + 449.5), over the event's blocks.
    expected = [sum(sum(900 * i + 449.5 for i in range(b.tiles)) for b in s.blocks) for s in plan]
    sums, squares, tiles, slices, kwargs = seen["period"][at]
    assert sums[:, 0, MARK].tolist() == expected
    assert tiles.tolist() == [s.n_tiles for s in plan]
    # An event and its five near shadows, and a square for each of the ten groups.
    assert sums.shape == (len(plan), 6, 1_364) and squares.shape == (len(plan), 6, 10)
    assert slices == SLICES and kwargs["n_perm"] == 199
    # One draw of shadows and of baselines serves every cell; the two rules' seeds differ.
    for other in range(12):
        assert np.array_equal(seen["period"][other][0][:, 1:], sums[:, 1:])
        assert np.array_equal(seen["central"][other][1], y)
        assert seen["central"][other][3]["seed"] == kwargs_seed(seen, "central")
        assert seen["period"][other][4]["seed"] == kwargs_seed(seen, "period")
    assert kwargs_seed(seen, "central") != kwargs_seed(seen, "period")
    # The null cell's events are null draws about 100, not the streams that count seconds.
    null_x = seen["central"][0][0]
    assert np.all(null_x[:, MARK] > 95.0) and np.all(null_x[:, MARK] < 105.0)


def test_the_central_window_is_read_from_the_block_that_holds_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # An hour, then half an hour a day on: the 5,400 registered seconds centre in the first.
    day = pd.Timedelta(days=1)
    first_holds = period.schedules(
        [
            EventWindow(event_id=1, start=T0, end=T0 + pd.Timedelta(seconds=3_600)),
            EventWindow(event_id=1, start=T0 + day, end=T0 + day + pd.Timedelta(seconds=1_800)),
            EventWindow(
                event_id=2, start=T0 + 9 * day, end=T0 + 9 * day + pd.Timedelta(seconds=900)
            ),
        ]
    )
    assert [len(s.blocks) for s in first_holds] == [2, 1] and first_holds[0].central_block == 0
    family = driver.family_named("plain")
    _, seen = _counting_set(monkeypatch, first_holds, family, carrying=100_000.0)
    # A window effect is in the central block alone, so the mark says which block was read.
    x = seen["central"][[name for name, _, _ in family.cells].index("window_1")][0]
    assert x[:, MARK].tolist() == [s.central_first + 449.5 + 100_000.0 for s in first_holds]


def kwargs_seed(seen: dict[str, Any], rule: str) -> int:
    seed: int = seen[rule][0][-1]["seed"]
    return seed


def test_a_push_cell_draws_its_own_shift_and_no_other_cell_does(
    monkeypatch: pytest.MonkeyPatch, plan: tuple[Any, ...]
) -> None:
    family = driver.family_named("plain")
    _, seen = _counting_set(monkeypatch, plan, family)
    cells = [name for name, _, _ in family.cells]
    blocks = [(s, i) for s in plan for i in range(len(s.blocks))]
    # Two push cells, one draw a block each, in the cells' order.
    assert len(seen["push"]) == 2 * len(blocks)
    for at, (cell, multiple) in enumerate((("push_window", 0.4), ("push_spread", 0.45))):
        for (schedule, i), shift in zip(
            blocks, seen["push"][at * len(blocks) : (at + 1) * len(blocks)], strict=True
        ):
            assert np.array_equal(shift, driver.push_block(cell, multiple, schedule, i, 30))
        # Its streams carry the push draw's mark; the cells before it do not.
        x = seen["central"][cells.index(cell)][0]
        assert x[:, MARK].tolist() == [s.central_first + 449.5 + 50_000.0 for s in plan]
    assert np.all(seen["central"][cells.index("hour_1")][0][:, MARK] < 50_000.0)


def test_a_structured_set_scales_every_draw_by_its_year_s_term_and_a_plain_one_none(
    monkeypatch: pytest.MonkeyPatch, plan: tuple[Any, ...]
) -> None:
    terms: list[tuple[int, float]] = []
    real = period.variance_multipliers

    def spy(schedule: Any, year_term: float, rng: Any) -> Any:
        terms.append((schedule.event_id, year_term))
        return real(schedule, year_term, rng)

    calls: list[tuple[tuple[int, ...], tuple[int, ...]]] = []

    def marked(trial_sums: npt.NDArray[np.float32], multiplier: F64) -> npt.NDArray[np.float32]:
        calls.append((trial_sums.shape, multiplier.shape))
        return np.asarray(trial_sums + np.float32(1_000.0), dtype=np.float32)

    monkeypatch.setattr(period, "variance_multipliers", spy)
    monkeypatch.setattr(period, "scaled", marked)
    _, seen = _counting_set(monkeypatch, plan, driver.family_named("structured"))
    n = len(plan)
    # Ten baselines an event with terms of their own, then five shadows an event, then the cells.
    shadows = terms[10 * n : 15 * n]
    year_term: dict[int, float] = {}
    for i, schedule in enumerate(plan):
        mine = shadows[5 * i : 5 * i + 5]
        assert {event_id for event_id, _ in mine} == {schedule.event_id}
        assert len({term for _, term in mine}) == 1
        assert year_term.setdefault(schedule.year, mine[0][1]) == mine[0][1]
    assert len(set(year_term.values())) == len(year_term) == 5
    events = terms[15 * n :]
    assert len(events) == 2 * n
    assert all(term == year_term[plan[i % n].year] for i, (_, term) in enumerate(events))
    # Every draw is scaled once: a scaled window's mean carries the mark of 1,000.
    null_x, y, _, _ = seen["central"][0]
    assert np.all(null_x[:, MARK] > 1_050.0) and np.all(null_x[:, MARK] < 1_150.0)
    assert np.all(y[:, MARK] > 1_050.0) and np.all(y[:, MARK] < 1_150.0)
    x = seen["central"][1][0]
    assert x[:, MARK].tolist() == [s.central_first + 449.5 + 1_000.0 for s in plan]
    sums, _, tiles, _, _ = seen["period"][1]
    assert np.all(sums[:, 1:, MARK] > 1_050.0 * tiles[:, None])
    assert np.all(sums[:, 1:, MARK] < 1_150.0 * tiles[:, None])
    assert all(sums_shape[:-1] == multiplier_shape for sums_shape, multiplier_shape in calls)
    blocks = sum(len(s.blocks) for s in plan)
    assert len(calls) == 10 + 5 * n + 2 * blocks

    calls.clear()
    _counting_set(monkeypatch, plan, driver.family_named("plain"))
    assert calls == []


@pytest.mark.slow
def test_a_real_set_holds_every_reading_and_follows_its_seed(plan: tuple[Any, ...]) -> None:
    family = driver.family_named("structured")
    a = driver.run_set(family, 3, plan, geometry=QUICK)
    b = driver.run_set(family, 3, plan, geometry=QUICK)
    other = driver.run_set(family, 4, plan, geometry=QUICK)
    assert a["cells"] == b["cells"] and a["cells"] != other["cells"]
    assert (a["family"], a["replicate"]) == ("structured", 3)
    for cell in a["cells"].values():
        for result in (cell["central"], cell["period"]):
            assert set(result["p"]) == {"whole", "even", "odd", "maxt"}
            assert all(0.0 < p <= 1.0 for p in result["p"].values())
            assert len(result["groups"]) == 10
            assert sum(result["groups"]) == pytest.approx(result["statistic"]["whole"])
            assert sum(result["groups"][0::2]) == pytest.approx(result["statistic"]["even"])
            assert sum(result["groups"][1::2]) == pytest.approx(result["statistic"]["odd"])
    json.dumps(a)


# --------------------------------------------------------------------------------------
# The plan and its tasks
# --------------------------------------------------------------------------------------

FULL = {"plain": 600, "structured": 400}


def _design(plan: tuple[Any, ...], replicates: dict[str, int] | None = None) -> dict[str, Any]:
    design: dict[str, Any] = driver.design_record(
        plan, replicates=replicates or {"plain": 3, "structured": 2}, calendar_sha256="abc"
    )
    return design


def test_the_plan_records_the_design_and_reads_back(plan: tuple[Any, ...]) -> None:
    design = _design(plan)
    assert design["seed"] == 2026112303 and design["candidate"] == "pair"
    assert design["shadows"] == 5 and design["weighting_power"] == -0.5
    assert design["readings"] == ["whole", "even", "odd", "pair", "maxt"]
    assert design["families"][0]["cells"][-1] == ["push_spread", "push_spread", 0.45]
    assert design["schedules"][0] == json.loads(json.dumps(asdict(plan[0])))
    read, geometry, replicates = driver.read_design(json.loads(json.dumps(design)))
    assert read == plan and geometry == tree.REGISTERED
    assert replicates == {"plain": 3, "structured": 2}


@pytest.mark.parametrize(
    "edit",
    [
        lambda d: d.__setitem__("seed", 1),
        lambda d: d.__setitem__("candidate", "even"),
        lambda d: d.__setitem__("shadows", 10),
        lambda d: d.__setitem__("direction_slack", 0.5),
        lambda d: d["schedules"][0].pop("year"),
        lambda d: d["replicates"].__setitem__("plain", 0),
        lambda d: d["replicates"].pop("structured"),
        lambda d: d.pop("geometry"),
        lambda d: d["families"][0]["cells"][-1].__setitem__(2, 1.0),
    ],
)
def test_an_edited_plan_is_refused(plan: tuple[Any, ...], edit: Any) -> None:
    design = _design(plan)
    edit(design)
    with pytest.raises(ValueError):
        driver.read_design(design)


def test_the_task_table_is_one_set_a_task_ordered_by_replicate(plan: tuple[Any, ...]) -> None:
    table = driver.task_table(_design(plan, FULL))
    assert len(table) == 1_000 and len({t.name for t in table}) == 1_000
    assert [t.name for t in table[:3]] == ["plain_r0000", "structured_r0000", "plain_r0001"]
    assert [t.replicate for t in table] == sorted(t.replicate for t in table)
    assert table[-1].name == "plain_r0599"


def test_a_task_off_the_plan_is_refused(plan: tuple[Any, ...]) -> None:
    with pytest.raises(ValueError):
        driver.run_task(period.PeriodTask("plain", 3), _design(plan))
    with pytest.raises(ValueError):
        driver.family_named("eggs_65")


# --------------------------------------------------------------------------------------
# The reading of a run
# --------------------------------------------------------------------------------------


def _result(p_even: float, p_odd: float = 0.9, p_whole: float = 0.9) -> dict[str, Any]:
    return {
        "p": {"whole": p_whole, "even": p_even, "odd": p_odd, "maxt": min(p_even, p_odd) * 1.5},
        "statistic": {"whole": 3.0, "even": 2.0, "odd": 1.0},
        "groups": [0.0, 0.0, 2.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    }


Cell = Callable[[str, int], dict[str, Any]]


def _quiet(name: str, r: int) -> dict[str, Any]:
    return {"central": _result(0.9), "period": _result(0.9)}


def _write(records: Path, design: dict[str, Any], cell_of: Cell, commit: str = "abc1234") -> None:
    records.mkdir(parents=True, exist_ok=True)
    digest = driver.design_digest(design)
    for task in driver.task_table(design):
        family = driver.family_named(task.family)
        row = {
            "family": task.family,
            "replicate": task.replicate,
            "cells": {name: cell_of(name, task.replicate) for name, _, _ in family.cells},
            "seconds": {"events": 2.0 + task.replicate},
        }
        doc = {
            "task": asdict(task),
            "design_sha256": digest,
            "set": row,
            "provenance": {"git_head": commit, "peak_rss_self_gb": 1.5},
        }
        (records / f"{task.name}.json").write_text(json.dumps(doc), encoding="utf-8")


def _rows(
    n: int, cell_of: Callable[[int], dict[str, Any]], name: str = "c"
) -> list[dict[str, Any]]:
    return [{"cells": {name: cell_of(r)}} for r in range(n)]


def test_a_cell_s_shares_are_counted_under_every_reading() -> None:
    # 40 sets. Central: the even half at 0.002 in the first 10, at 0.02 in the next 10.
    # Period: the odd half at 0.02 in the last 4. The whole rejects in sets 5 to 14, centrally.
    def cell(r: int) -> dict[str, Any]:
        even = 0.002 if r < 10 else 0.02 if r < 20 else 0.9
        whole = 0.001 if 5 <= r < 15 else 0.9
        return {
            "central": _result(even, 0.9, whole),
            "period": _result(0.9, 0.02 if r >= 36 else 0.9),
        }

    out = driver.cell_summary(_rows(40, cell), "c")
    assert out["n"] == 40
    central = out["central"]["rejects"]
    assert [central["even"][a]["count"] for a in ("0.05", "0.025", "0.005", "0.0025")] == [
        20,
        20,
        10,
        10,
    ]
    # The pair doubles the smaller half: 0.004 and 0.04.
    assert [central["pair"][a]["count"] for a in ("0.05", "0.025", "0.005", "0.0025")] == [
        20,
        10,
        10,
        0,
    ]
    assert central["whole"]["0.05"]["count"] == 10 and central["odd"]["0.05"]["count"] == 0
    assert central["maxt"]["0.005"]["count"] == 10  # 0.003 and 0.03
    assert out["period"]["rejects"]["pair"]["0.05"]["count"] == 4
    assert out["central"]["median_statistic"] == {"whole": 3.0, "even": 2.0, "odd": 1.0}
    # The combination doubles the smaller rule's pair: 0.008, 0.08 centrally, 0.08 by the period.
    assert [out["combination"]["pair"][a]["count"] for a in ("0.05", "0.005")] == [10, 0]
    assert [out["combination"]["whole"][a]["count"] for a in ("0.05", "0.005")] == [10, 10]
    # Set by set at 0.05: the pair has sets 0 to 19 centrally, the whole 5 to 14.
    assert out["parts"]["central"]["0.05"] == {"gained": 10, "lost": 0}
    assert out["parts"]["central"]["0.005"] == {"gained": 5, "lost": 5}
    assert out["parts"]["combination"]["0.05"] == {"gained": 5, "lost": 5}
    assert out["parts"]["period"]["0.05"] == {"gained": 4, "lost": 0}
    with pytest.raises(ValueError):
        driver.cell_summary(_rows(3, cell), "missing")
    with pytest.raises(ValueError):
        driver.cell_summary([{"cells": {"c": {"central": _result(0.5)}}}], "c")


def _summary(n: int, counts: dict[tuple[str, str], int]) -> dict[str, Any]:
    """A cell's summary holding given counts at 0.05 by (rule, reading); zero where not given."""

    def node(rule: str, reading: str) -> dict[str, Any]:
        count = counts.get((rule, reading), 0)
        return {"0.05": {"count": count, "n": n, "rate": count / n, "wilson": None}}

    out: dict[str, Any] = {
        rule: {"rejects": {r: node(rule, r) for r in driver.READINGS}}
        for rule in ("central", "period")
    }
    out["combination"] = {r: node("combination", r) for r in driver.READINGS}
    return out


def _line_cells(**over: dict[tuple[str, str], int]) -> dict[str, Any]:
    cells = {name: _summary(200, {}) for f in driver.FAMILIES for name, _, _ in f.cells}
    for name, counts in over.items():
        cells[name.replace("__", ".")] = _summary(200, counts)
    return cells


def test_the_level_line_reads_the_pair_s_tail_in_both_null_cells() -> None:
    held = driver.lines(
        _line_cells(
            null={
                ("central", "pair"): 17,
                ("period", "pair"): 10,
                ("combination", "pair"): 3,
                ("central", "whole"): 60,
            },
            null_structured={("period", "pair"): 17, ("central", "pair"): 90},
        )
    )["level"]
    assert set(held) == {
        "null central",
        "null period",
        "null combination",
        "null_structured period",
    }
    assert all(v["held"] for v in held.values())
    assert held["null central"]["upper_tail"] == pytest.approx(float(binom.sf(16, 200, 0.05)))
    # 19 of 200 has a tail under one in a hundred.
    off = driver.lines(_line_cells(null={("period", "pair"): 19}))["level"]
    assert off["null period"]["held"] is False and off["null central"]["held"] is True
    assert float(binom.sf(17, 200, 0.05)) > 0.01 > float(binom.sf(18, 200, 0.05))


def test_the_spread_and_window_lines_read_the_combination_under_the_pair() -> None:
    at = driver.lines(
        _line_cells(
            spread_1={("combination", "pair"): 160, ("combination", "whole"): 10},
            window_1={("combination", "pair"): 190, ("combination", "even"): 10},
        )
    )
    assert at["spread"]["held"] is True and at["spread"]["needed"] == 0.80
    assert at["window"]["held"] is True and at["window"]["needed"] == 0.95
    under = driver.lines(
        _line_cells(
            spread_1={
                ("combination", "pair"): 159,
                ("combination", "whole"): 200,
                ("period", "pair"): 200,
            },
            window_1={
                ("combination", "pair"): 189,
                ("combination", "whole"): 200,
                ("central", "pair"): 200,
            },
        )
    )
    assert under["spread"]["held"] is False and under["window"]["held"] is False


def test_the_direction_line_allows_the_pair_five_points_under_the_whole() -> None:
    cells = _line_cells(
        push_window={
            ("central", "whole"): 160,
            ("central", "pair"): 150,  # 0.05 under: held
            ("combination", "whole"): 150,
            ("combination", "pair"): 139,  # 0.055 under: not held
            ("period", "whole"): 200,  # not the rule this cell is built for
        },
        push_spread={
            ("period", "whole"): 100,
            ("period", "pair"): 180,
            ("combination", "whole"): 100,
            ("combination", "pair"): 90,
            ("central", "whole"): 200,
        },
    )
    direction = driver.lines(cells)["direction"]
    assert set(direction) == {
        "push_window central",
        "push_window combination",
        "push_spread period",
        "push_spread combination",
    }
    assert direction["push_window central"]["held"] is True
    assert direction["push_window central"]["below_by"] == pytest.approx(0.05)
    assert direction["push_window combination"]["held"] is False
    assert direction["push_spread period"]["held"] is True
    assert direction["push_spread period"]["below_by"] == pytest.approx(-0.4)
    assert direction["push_spread combination"]["held"] is True


def test_each_curve_s_crossing_is_read_on_its_own_cells_and_rule() -> None:
    cells = _line_cells(
        spread_0__5={("period", "pair"): 100, ("combination", "pair"): 40},
        spread_0__625={("period", "pair"): 140, ("combination", "pair"): 100},
        spread_0__75={("period", "pair"): 180, ("combination", "pair"): 150},
        spread_1={("period", "pair"): 200, ("combination", "pair"): 170, ("period", "whole"): 160},
        window_0__5={("central", "pair"): 170},
        window_1={("central", "pair"): 200},
    )
    out = driver.curves(cells)
    # 0.80 lies half way from 0.70 at 0.625 to 0.90 at 0.75, in the log of the multiple.
    assert out["spread"]["period"]["pair"] == pytest.approx(math.sqrt(0.625 * 0.75))
    # 0.80 lies two fifths of the way from 0.75 at 0.75 to 0.85 at 1... one half.
    assert out["spread"]["combination"]["pair"] == pytest.approx(math.sqrt(0.75 * 1.0))
    assert out["spread"]["period"]["whole"] == 1.0
    assert out["spread"]["period"]["even"] is None
    # A first point already at the target is the crossing.
    assert out["window"]["central"]["pair"] == 0.5
    assert set(out) == {"spread", "window"}
    assert set(out["spread"]) == {"period", "combination"}
    assert set(out["window"]) == {"central", "combination"}


def test_the_whole_run_s_table_composes_with_every_cell_at_its_family_s_count(
    plan: tuple[Any, ...], tmp_path: Path
) -> None:
    design = _design(plan, FULL)

    # The period rule's even half carries every spread cell: at 0.001 in ``spread_1``, and in 19
    # sets of 20 of the others at 0.02, which its pair rejects and the combination does not.
    def cell(name: str, r: int) -> dict[str, Any]:
        if name == "spread_1":
            carried = 0.001
        else:
            carried = 0.02 if name.startswith("spread") and r % 20 != 0 else 0.9
        return {"central": _result(0.9), "period": _result(carried)}

    _write(tmp_path, design, cell)
    doc = driver.compose(tmp_path, design)
    counts = {name: c["n"] for name, c in doc["cells"].items()}
    assert counts == {
        **{name: 600 for name, _, _ in driver.FAMILIES[0].cells},
        "null_structured": 400,
        "spread_1_structured": 400,
    }
    assert len(counts) == 14
    assert doc["cells"]["spread_0.5"]["period"]["rejects"]["pair"]["0.05"]["count"] == 570
    assert doc["cells"]["spread_1"]["combination"]["pair"]["0.05"]["count"] == 600
    assert doc["lines"]["spread"]["held"] is True and doc["lines"]["window"]["held"] is False
    assert all(v["held"] for v in doc["lines"]["level"].values())
    assert all(v["held"] for v in doc["lines"]["direction"].values())
    # The floors' multiples are each rule's own pair: the period rule's on the spread cells.
    assert doc["floor_multiples"] == {"period": 0.5, "central": None}
    assert doc["cells"]["spread_0.75"]["combination"]["pair"]["0.05"]["count"] == 0
    # The combination's own crossing lies four fifths of the way from 0.75 to 1, in the log.
    assert doc["reaches_target_at"]["spread"]["combination"]["pair"] == pytest.approx(
        0.75 * (1.0 / 0.75) ** 0.8
    )
    assert doc["reaches_target_at"]["spread"]["period"]["whole"] is None
    assert doc["commit"] == "abc1234" and doc["sets"] == FULL and doc["candidate"] == "pair"
    assert doc["core_seconds_per_set"]["structured"]["events"]["max"] == 2.0 + 399


def test_incomplete_or_foreign_records_are_refused(plan: tuple[Any, ...], tmp_path: Path) -> None:
    design = _design(plan)
    _write(tmp_path, design, _quiet)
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
        lambda d: d["set"]["cells"]["null"].pop("period"),
    )
    for edit in edits:
        doc = json.loads(kept)
        edit(doc)
        victim.write_text(json.dumps(doc), encoding="utf-8")
        with pytest.raises(ValueError):
            driver.compose(tmp_path, design)
    victim.write_text(kept, encoding="utf-8")
    assert driver.compose(tmp_path, design)["sets"] == {"plain": 3, "structured": 2}


# --------------------------------------------------------------------------------------
# The steps
# --------------------------------------------------------------------------------------


def _run(monkeypatch: pytest.MonkeyPatch, *argv: str) -> int:
    monkeypatch.setattr(sys, "argv", ["study1_parity_rule.py", *argv])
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
    plan_args = ("plan", "--calendar", str(calendar), "--out", str(tmp_path / "plan.json"))
    assert _run(monkeypatch, *plan_args, "--pilot", "1") == 0
    return tmp_path


def test_the_plan_step_writes_once_and_the_count_step_prints_its_tasks(
    monkeypatch: pytest.MonkeyPatch, staged: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    design = json.loads((staged / "plan.json").read_text(encoding="utf-8"))
    assert design["replicates"] == {"plain": 1, "structured": 1}
    assert (
        design["calendar_sha256"]
        == "44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a"
    )
    capsys.readouterr()
    assert _run(monkeypatch, "count", "--plan", str(staged / "plan.json")) == 0
    assert capsys.readouterr().out.strip() == "2"
    calendar = str(staged / "calendar.json")
    with pytest.raises(SystemExit):
        _run(monkeypatch, "plan", "--calendar", calendar, "--out", str(staged / "plan.json"))
    with pytest.raises(SystemExit):
        _run(
            monkeypatch,
            "plan",
            "--calendar",
            calendar,
            "--out",
            str(staged / "p2.json"),
            "--pilot",
            "0",
        )
    # Without --pilot the plan holds each family's full count.
    assert (
        _run(monkeypatch, "plan", "--calendar", calendar, "--out", str(staged / "full.json")) == 0
    )
    assert json.loads((staged / "full.json").read_text(encoding="utf-8"))["replicates"] == FULL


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
    assert doc["design_sha256"] == driver.design_digest(
        json.loads((staged / "plan.json").read_text(encoding="utf-8"))
    )
    assert _run(monkeypatch, *args, "--index", "1") == 0
    assert ran == [("structured", 0)] and "already recorded" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        _run(monkeypatch, *args, "--index", "2")
    with pytest.raises(SystemExit):
        _run(monkeypatch, *args, "--index", "-1")


def test_a_task_whose_code_moved_writes_nothing(
    monkeypatch: pytest.MonkeyPatch, staged: Path
) -> None:
    moved_for: list[str] = []

    def moved(commit: str, path: Path) -> None:
        moved_for.append(path.name)
        if path.name == "study1_tree_power.py":
            raise RuntimeError("the driver changed")

    monkeypatch.setattr(driver, "unmoved", moved)
    monkeypatch.setattr(
        driver,
        "run_set",
        lambda family, replicate, plan, **kw: {"family": family.name, "replicate": replicate},
    )
    args = ("task", "--plan", str(staged / "plan.json"), "--out", str(staged / "records"))
    with pytest.raises(SystemExit):
        _run(monkeypatch, *args, "--index", "0")
    assert not (staged / "records").exists()
    # The last of the three files is the one that moved, so each was looked at.
    assert moved_for == ["study1_parity_rule.py", "study1_period_rule.py", "study1_tree_power.py"]


def test_the_three_drivers_are_checked_and_must_name_one_commit(
    monkeypatch: pytest.MonkeyPatch, staged: Path
) -> None:
    checked: list[str] = []

    def state(path: Path) -> str:
        checked.append(path.name)
        return "fff0000" if path.name == "study1_tree_power.py" else "abc1234"

    monkeypatch.setattr(driver, "start_state", state)
    args = ("task", "--plan", str(staged / "plan.json"), "--out", str(staged / "records"))
    with pytest.raises(SystemExit):
        _run(monkeypatch, *args, "--index", "0")
    assert sorted(checked) == [
        "study1_parity_rule.py",
        "study1_period_rule.py",
        "study1_tree_power.py",
    ]
    assert not (staged / "records").exists()


def test_the_compose_step_refuses_a_foreign_plan_missing_records_and_an_existing_output(
    monkeypatch: pytest.MonkeyPatch, staged: Path
) -> None:
    design = json.loads((staged / "plan.json").read_text(encoding="utf-8"))
    out = staged / "parity.json"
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
    _write(staged / "records", design, _quiet)
    assert _run(monkeypatch, *args) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["candidate"] == "pair"
    with pytest.raises(SystemExit):
        _run(monkeypatch, *args)
    design["seed"] = 5
    (staged / "foreign.json").write_text(json.dumps(design), encoding="utf-8")
    with pytest.raises(SystemExit):
        _run(monkeypatch, "count", "--plan", str(staged / "foreign.json"))
