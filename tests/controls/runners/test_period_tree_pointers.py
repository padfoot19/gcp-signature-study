"""The pointers read on stage 2b's records: the readings it varies and its window-level calculation.

Oracles, by part:

- **The readings**: stage 2's own classification (``study1_period_tree.classify``) for the
  reading with no option, over rows that reach every branch; each option on a row built so that
  it alone decides.
- **The levels**: deflections, shares and quantile rates worked by hand on small arrays.
- **The window-level calculation**: μᵀWμ and tr((ΣW)²) summed pair by pair, and the identity
  that a half's signal shares add to one.
"""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.paths.features import sign_flip_odd_mask

_ROOT = Path(__file__).parents[3]
_PATH = _ROOT / "scripts" / "study1_period_tree_pointers.py"

F64 = npt.NDArray[np.float64]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_period_tree_pointers", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_period_tree_pointers"] = module
    spec.loader.exec_module(module)
    return module


driver = _load()
stage2 = driver.stage2

LABELS = ("start-60s", "start+60s", "duration*0.75", "duration*1.25")
#: Period floors, and null AUCs that put an AUC of 0.9 at p = 0.001, 0.65 at 0.003, 0.5 at 1.
PERIOD_FLOORS = {"test_a": 0.5, "test_c": 0.6, "phase5": 0.5}
POOLS = {rule: [0.5] * 996 + [0.62, 0.7, 0.8] for rule in ("central", "period")}
FLOORS = {"central": dict(stage2.CENTRAL_FLOORS), "period": PERIOD_FLOORS}
OWN = {"central": None, "period": None}


def _row(
    p_c: float,
    p_p: float,
    *,
    stat_c: float = 1.0,
    stat_p: float = 1.0,
    b_p: float = 0.5,
    auc: tuple[float, float] = (0.5, 0.5),
    moved: dict[str, tuple[float, float]] | None = None,
) -> dict[str, Any]:
    """A stage 2b row: ``moved`` gives a perturbation's (central, period) p, 0.001 elsewhere."""

    def rule(p: float, stat: float, a: float) -> dict[str, Any]:
        return {
            "p": p,
            "statistic": stat,
            "test_b_p": b_p,
            "phase5": {"p": 0.5, "statistic": 1.0},
            "test_c_auc": a,
        }

    combined = stage2.period.combined(p_c, p_p)
    test_d = None
    if combined < 0.05 or p_c < 0.05:
        test_d = {}
        for label in LABELS:
            c, p = (moved or {}).get(label, (0.001, 0.001))
            held = combined < 0.05
            test_d[label] = {
                "central": c,
                "period": p if held else None,
                "combined": stage2.period.combined(c, p) if held else None,
            }
    return {
        "central": rule(p_c, stat_c, auc[0]),
        "period": rule(p_p, stat_p, auc[1]),
        "combined_p": combined,
        "carrier": "central" if p_c <= p_p else "period",
        "test_d": test_d,
        "gate": {w: {"verdict": "survived"} for w in ("central", "period")},
        "locus": {w: {"locus": "correlation"} for w in ("central", "period")},
    }


def _read(row: dict[str, Any], **options: Any) -> str:
    out: str = driver.verdict(row, POOLS, FLOORS, **options)
    return out


# --------------------------------------------------------------------------------------
# The readings
# --------------------------------------------------------------------------------------


def test_with_no_option_the_reading_is_stage_2_s_combined_classification() -> None:
    rng = np.random.default_rng(31)
    grid = [0.0004, 0.002, 0.004, 0.012, 0.03, 0.2, 0.7]
    seen = {"positive": 0, "negative": 0}
    for _ in range(800):
        moved = {
            label: (float(rng.choice(grid)), float(rng.choice(grid)))
            for label in LABELS
            if rng.random() < 0.25
        }
        row = _row(
            float(rng.choice(grid)),
            float(rng.choice(grid)),
            stat_c=float(rng.choice([1e-4, 5e-4])),
            stat_p=float(rng.choice([0.2, 0.9])),
            b_p=float(rng.choice([0.001, 0.02, 0.5])),
            auc=(float(rng.choice([0.5, 0.65, 0.9])), float(rng.choice([0.5, 0.65, 0.9]))),
            moved=moved,
        )
        theirs = stage2.classify(row, POOLS, PERIOD_FLOORS, reading="combined", own=OWN)
        mine = _read(row)
        assert (mine == "positive") == (theirs["verdict"] in stage2.POSITIVE)
        seen[mine] += 1
    assert min(seen.values()) > 100


def test_test_d_on_the_carrier_reads_its_own_p_at_each_perturbation() -> None:
    # The central rule holds 0.03 under one perturbation: 0.06 doubled.
    row = _row(0.0004, 0.7, moved={"duration*1.25": (0.03, 0.7)})
    assert _read(row) == "negative" and _read(row, d_read="carrier") == "positive"
    # The carrier is the period rule, which loses a perturbation the central rule passes.
    lost = _row(0.7, 0.0004, moved={"start+60s": (0.001, 0.2)})
    assert _read(lost) == "positive" and _read(lost, d_read="carrier") == "negative"
    assert _read(lost, d_read="none") == "positive"
    with pytest.raises(ValueError):
        _read(row, d_read="central")


def test_a_dropped_perturbation_is_skipped_by_a_period_carried_rejection_alone() -> None:
    by_period = _row(0.7, 0.0004, moved={"duration*0.75": (0.7, 0.2)})
    assert _read(by_period, d_read="carrier") == "negative"
    assert _read(by_period, d_read="carrier", d_drop=("duration*0.75",)) == "positive"
    assert _read(by_period, d_read="carrier", d_drop=("duration*1.25",)) == "negative"
    assert _read(by_period, d_drop=("duration*0.75",)) == "positive"
    by_central = _row(0.0004, 0.7, moved={"duration*0.75": (0.2, 0.7)})
    assert _read(by_central, d_read="carrier", d_drop=("duration*0.75",)) == "negative"


def test_the_floor_scale_moves_the_period_floor_and_not_the_central_one() -> None:
    # Under its floor a rejection is marginal, and with no clean B or C it is not positive.
    by_period = _row(0.7, 0.0004, stat_p=0.2, b_p=0.001)
    assert _read(by_period) == "negative" and _read(by_period, floor_scale=0.0) == "positive"
    assert _read(by_period, floor_scale=0.5) == "negative"
    assert _read(by_period, floor_scale=0.3) == "positive"
    by_central = _row(0.0004, 0.7, stat_c=1e-4, b_p=0.001)
    assert _read(by_central) == "negative" and _read(by_central, floor_scale=0.0) == "negative"


def test_test_c_undoubled_is_clean_at_a_p_the_doubling_takes_out() -> None:
    # A marginal Test A at 0.03, 0.06 doubled... 0.02 doubled is 0.04. Test C at 0.003 on one rule.
    row = _row(0.7, 0.02, b_p=0.5, auc=(0.5, 0.65))
    assert _read(row) == "negative" and _read(row, c_double=False) == "positive"
    # At 0.001 it is clean either way, and under its AUC floor it is clean neither way.
    assert _read(_row(0.7, 0.02, auc=(0.5, 0.9))) == "positive"
    assert _read(_row(0.7, 0.02, auc=(0.65, 0.5)), c_double=False) == "positive"
    low = dict(FLOORS, period={**PERIOD_FLOORS, "test_c": 0.7})
    assert driver.verdict(row, POOLS, low, c_double=False) == "negative"


def test_a_null_set_s_own_auc_leaves_its_pool() -> None:
    pools = {rule: [0.5] * 498 + [0.9] for rule in ("central", "period")}
    row = _row(0.7, 0.02, auc=(0.5, 0.9))
    # With its own 0.9 in the pool the p is 2/500, 0.008 doubled; without it 1/499.
    assert driver.verdict(row, pools, FLOORS) == "negative"
    assert driver.verdict(row, pools, FLOORS, 498) == "positive"


def test_unequal_weights_divide_each_rule_s_p_and_name_the_carrier() -> None:
    # 0.03 by the period rule is 0.06 doubled, and 0.0375 at a share of 0.8.
    row = _row(0.7, 0.03, auc=(0.5, 0.9))
    assert row["test_d"] is None and _read(row) == "negative"
    # It rejects, and the records hold no Test D for it.
    assert _read(row, weights=(0.2, 0.8)) == "unknown"
    assert _read(row, weights=(0.2, 0.8), d_read="none") == "positive"
    # The central rule at 0.02 against the period rule at 0.03: the weights change the carrier,
    # and with it the floor that is read. Each rule's Test D value is 0.001.
    both = _row(0.02, 0.03, stat_c=5e-4, stat_p=0.2, b_p=0.001)
    assert _read(both) == "positive"  # central: 0.04, above its floor, B clean
    assert _read(both, weights=(0.2, 0.8)) == "negative"  # period: under its floor
    assert _read(both, weights=(0.2, 0.8), floor_scale=0.0) == "positive"
    # Test D under the weights: the period rule's 0.03 is 0.0375, the central's 0.02 is 0.1.
    moved = _row(0.02, 0.0004, moved={"start-60s": (0.02, 0.03)})
    assert _read(moved) == "positive"  # as run: twice 0.02
    assert _read(moved, weights=(0.2, 0.8)) == "positive"
    assert _read(moved, weights=(0.5, 0.5), d_read="carrier") == "positive"
    worse = _row(0.02, 0.0004, moved={"start-60s": (0.02, 0.045)})
    assert _read(worse) == "positive" and _read(worse, weights=(0.2, 0.8)) == "negative"
    with pytest.raises(ValueError):
        _read(row, weights=(0.0, 1.0))


def _cells() -> dict[str, list[dict[str, Any]]]:
    quiet = _row(0.7, 0.7)
    return {
        "null": [quiet] * 5 + [_row(0.7, 0.0004)],
        "spread_1": [
            _row(0.7, 0.0004),
            _row(0.7, 0.0004, moved={"duration*0.75": (0.7, 0.03)}),  # lost to the doubling
            _row(0.7, 0.0004, moved={"duration*0.75": (0.7, 0.2)}),  # lost on its own p
            _row(0.7, 0.0004, stat_p=0.2),  # under the floor
            _row(0.7, 0.03, b_p=0.001),  # no rejection at the combination
        ],
        "window_1": [
            _row(0.0004, 0.7),
            _row(0.0004, 0.7, moved={"start+60s": (0.03, 0.7)}),  # lost to the doubling
            quiet,
        ],
        "hour_1": [quiet],
    }


def test_the_table_counts_every_reading_in_every_cell_and_the_window_loss() -> None:
    table = driver.readings_table(_cells(), PERIOD_FLOORS)
    assert [row["reading"] for row in table] == [label for label, _ in driver.READINGS]
    assert len(table) == 17 and table[0]["reading"] == "as run"
    by = {row["reading"]: row for row in table}
    positive = {
        name: {c: v["positive"] for c, v in row["cells"].items()} for name, row in by.items()
    }
    assert positive["as run"] == {"null": 1, "spread_1": 1, "window_1": 1, "hour_1": 0}
    assert by["as run"]["cells"]["null"]["n"] == 6 and by["as run"]["window_lost"] == 1
    carrier = "Test D: the carrying rule's own p"
    assert positive[carrier]["spread_1"] == 2 and positive[carrier]["window_1"] == 2
    assert by[carrier]["window_lost"] == 0
    assert positive["the same, the period rule skipping duration*0.75"]["spread_1"] == 3
    assert positive["no Test D"]["spread_1"] == 3
    assert positive["no floor on the period reading"]["spread_1"] == 2
    assert positive["no Test D, no period floor, Test C not doubled"]["spread_1"] == 4
    # At a share of 0.8 the period rule's 0.03 is 0.0375: the set lost to the doubling passes
    # Test D, and the last set rejects with no Test D value in the records.
    weighted = by["weights central 0.2 / period 0.8"]["cells"]["spread_1"]
    assert weighted == {"positive": 2, "unknown": 1, "n": 5}


def test_the_conjuncts_are_counted_on_the_spread_cell_as_run() -> None:
    out = driver.conjuncts(_cells(), PERIOD_FLOORS)
    assert out["sets"] == 5 and out["reject_at_the_combination"] == 4
    assert out["period_carried"] == 4 and out["above_the_floor"] == 3
    assert out["period_p_under"] == {"0.05": 5, "0.025": 4, "0.005": 4, "0.0025": 4}
    assert out["test_d"]["duration*0.75"] == {"combined": 2, "period": 3}
    assert out["test_d"]["start-60s"] == {"combined": 4, "period": 4}
    assert out["test_d_all_four"] == {"combined": 2, "period": 3}


# --------------------------------------------------------------------------------------
# The levels
# --------------------------------------------------------------------------------------


def test_a_weighting_s_deflection_and_rate_are_read_against_the_null_cell() -> None:
    null = np.array([[0.0, 0.0], [2.0, 0.0], [0.0, 4.0], [2.0, 4.0]])
    effect = np.array([[4.0, 1.0], [6.0, 5.0], [8.0, 3.0]])
    first = np.array([1.0, 0.0])
    # Level 1 alone: the null is 0, 2, 0, 2 (mean 1, SD 1) and the effect's mean is 6.
    assert driver.deflection(null, effect, first) == pytest.approx(5.0)
    both = np.array([1.0, 0.5])
    t0 = np.array([0.0, 2.0, 2.0, 4.0])
    assert driver.deflection(null, effect, both) == pytest.approx(
        (np.mean([4.5, 8.5, 9.5]) - 2.0) / t0.std()
    )
    # The null's 0.75 quantile under ``both`` is 2.5: every effect set is above it.
    assert driver.rate(null, effect, both, 0.25) == 1.0
    assert driver.rate(null, null, both, 0.25) == 0.25


def test_the_levels_are_unweighted_from_the_records_and_each_weighting_is_tabled() -> None:
    weights = np.array([0.25**n for n in range(1, 6)])
    rng = np.random.default_rng(5)
    raw = {"null": rng.normal(size=(40, 5)), "spread_1": rng.normal(size=(30, 5)) + 3.0}

    def rows(cell: str) -> list[dict[str, Any]]:
        return [
            {"period": {"levels": list(v * weights), "p": 0.01 * (i % 7)}}
            for i, v in enumerate(raw[cell])
        ]

    by_cell = {cell: rows(cell) for cell in raw}
    assert np.allclose(driver.level_statistics(by_cell["null"], "period"), raw["null"])
    table = driver.levels_table(by_cell, "period")
    assert table["effect_cell"] == "spread_1"
    assert sum(table["share_of_null_variance"]) == pytest.approx(1.0)
    variance = (raw["null"] * weights).var(axis=0)
    assert table["share_of_null_variance"] == pytest.approx(list(variance / variance.sum()))
    assert set(table["weightings"]) == {
        *(f"c = {c}" for c in (0.25, 0.5, 1.0, 1.5, 2.0, 3.0)),
        *(f"level {n} alone" for n in range(1, 6)),
        "levels 2 and 4 at c = 0.5",
    }
    alone = table["weightings"]["level 2 alone"]["deflection"]
    assert alone == pytest.approx(
        (raw["spread_1"][:, 1].mean() - raw["null"][:, 1].mean()) / raw["null"][:, 1].std()
    )
    pair = weights * np.array([0.0, 1.0, 0.0, 1.0, 0.0])
    assert table["weightings"]["levels 2 and 4 at c = 0.5"]["deflection"] == pytest.approx(
        driver.deflection(raw["null"], raw["spread_1"], pair)
    )
    assert table["weightings"]["c = 0.5"]["deflection"] == pytest.approx(
        driver.deflection(raw["null"], raw["spread_1"], weights)
    )
    # Recorded p under 0.05: i % 7 in 0..4 of 30 sets.
    assert table["recorded_p_under"]["0.05"] == pytest.approx(22 / 30)


def test_the_records_are_read_cell_by_cell_in_set_order(tmp_path: Path) -> None:
    for s in (1, 0):
        cells = {"null": {"set": s}} | ({"spread_1": {"set": 10 + s}} if s == 0 else {})
        (tmp_path / f"set_{s:05d}.json").write_text(json.dumps({"set": {"cells": cells}}))
    (tmp_path / "other.json").write_text("{}")
    assert driver.load_cells(tmp_path) == {
        "null": [{"set": 0}, {"set": 1}],
        "spread_1": [{"set": 10}],
    }


# --------------------------------------------------------------------------------------
# The window-level calculation
# --------------------------------------------------------------------------------------


def test_the_masks_are_the_levels_and_the_two_sign_halves() -> None:
    level = driver.coordinate_levels()
    assert [int(np.sum(level == n)) for n in range(1, 6)] == [4, 16, 64, 256, 1024]
    assert np.all(np.diff(level) >= 0)
    everything = driver.masks()
    assert set(everything) == {
        "whole",
        *(f"level {n}" for n in range(1, 6)),
        "levels 2 and 4",
        "odd",
        "even",
    }
    assert everything["whole"].all() and int(everything["levels 2 and 4"].sum()) == 272
    assert np.array_equal(everything["odd"], sign_flip_odd_mask(depth=5))
    assert np.array_equal(everything["even"], ~everything["odd"])
    assert int(everything["odd"].sum()) == int(everything["even"].sum()) == 682


def _by_pairs(null: F64, effect: F64, mask: npt.NDArray[np.bool_], c: float) -> tuple[float, float]:
    """μᵀWμ from the two halves and tr((ΣW)²) over ordered pairs of distinct null windows."""
    w = np.where(mask, c ** (2.0 * driver.coordinate_levels()), 0.0)
    half = null.shape[0] // 2
    a = effect[:half].mean(axis=0) - null[:half].mean(axis=0)
    b = effect[half:].mean(axis=0) - null[half:].mean(axis=0)
    centred = null - null.mean(axis=0)
    total = 0.0
    for i in range(null.shape[0]):
        for j in range(null.shape[0]):
            if i != j:
                total += float(np.sum(w * centred[i] * centred[j])) ** 2
    return float(np.sum(w * a * b)), total / (null.shape[0] * (null.shape[0] - 1))


def test_signal_and_noise_are_the_quadratic_forms_summed_pair_by_pair() -> None:
    rng = np.random.default_rng(9)
    null = rng.normal(size=(12, 1_364))
    even = ~sign_flip_odd_mask(depth=5)
    # A shift on the even coordinates alone, the same in both halves of the windows.
    effect = rng.normal(size=(12, 1_364)) + np.where(even, 2.0, 0.0)
    for mask, c in ((np.ones(1_364, dtype=bool), 0.5), (even, 0.5), (~even, 1.0)):
        signal, noise = driver.signal_and_noise(null, effect, mask, c)
        by_hand = _by_pairs(null, effect, mask, c)
        assert signal == pytest.approx(by_hand[0], rel=1e-9)
        assert noise == pytest.approx(by_hand[1], rel=1e-9)
    # The planted shift is in the even half: 4 a coordinate at its level's weight, plus noise.
    planted = float(np.sum(np.where(even, 0.5 ** (2.0 * driver.coordinate_levels()), 0.0) * 4.0))
    assert driver.signal_and_noise(null, effect, even)[0] == pytest.approx(planted, rel=0.2)
    assert abs(driver.signal_and_noise(null, effect, ~even)[0]) < 0.1 * planted


@pytest.fixture(scope="module")
def windows() -> dict[str, F64]:
    kinds = ("null", "rho", "push")
    return {kind: driver.draw_features(kind, 40, 77, tag) for tag, kind in enumerate(kinds, 1)}


def test_the_windows_are_drawn_by_kind_and_follow_the_seed(windows: dict[str, F64]) -> None:
    assert all(f.shape == (40, 1_364) for f in windows.values())
    assert np.array_equal(windows["null"][:3], driver.draw_features("null", 3, 77, 1))
    assert not np.array_equal(windows["null"][:3], driver.draw_features("null", 3, 78, 1))
    assert not np.array_equal(windows["null"][:3], driver.draw_features("null", 3, 77, 2))
    with pytest.raises(ValueError):
        driver.draw_features("field", 2, 77, 1)

    # The lead-lag area, words (S_lead, S_lag) minus (S_lag, S_lead), is a sub-path's summed
    # squared steps. Four times rho_w raises the network z's variance by 29 times 4 rho_w, 6.3%,
    # against about 1% of noise in the ratio of two means of 40 windows.
    def area(features: F64) -> float:
        return float((features[:, 4 + 4 * 1 + 3] - features[:, 4 + 4 * 3 + 1]).mean())

    assert 1.03 < area(windows["rho"]) / area(windows["null"]) < 1.10
    assert 0.97 < area(windows["push"]) / area(windows["null"]) < 1.03
    # A push of four times Z0 moves a sub-path's summed z, the level-1 word S_lead, by 0.134;
    # 40 windows of 300 sub-paths hold it to 0.016.
    step = {kind: float(f[:, 1].mean()) for kind, f in windows.items()}
    assert step["push"] == pytest.approx(3 * 4 * 0.334 / 30.0, abs=0.05)
    assert abs(step["null"]) < 0.05 and abs(step["rho"]) < 0.05


def test_the_halves_table_holds_each_mask_against_the_whole(windows: dict[str, F64]) -> None:
    table = driver.halves_table(windows["null"], windows["rho"])
    assert set(table["masks"]) == set(driver.masks()) and set(table["by_c"]) == {
        "0.25",
        "0.5",
        "1.0",
        "1.5",
        "2.0",
        "3.0",
    }
    whole = table["masks"]["whole"]
    assert whole["signal_share"] == whole["null_variance_share"] == whole["deflection_ratio"] == 1.0
    assert whole["coordinates"] == 1_364 and table["masks"]["even"]["coordinates"] == 682
    # The signal is a sum over coordinates, so the two halves' shares add to one, and the levels'.
    assert table["masks"]["even"]["signal_share"] + table["masks"]["odd"]["signal_share"] == (
        pytest.approx(1.0)
    )
    assert sum(table["masks"][f"level {n}"]["signal_share"] for n in range(1, 6)) == (
        pytest.approx(1.0)
    )
    assert table["by_c"]["0.5"]["whole"] == pytest.approx(1.0)
    assert table["by_c"]["0.5"]["even"] == pytest.approx(table["masks"]["even"]["deflection_ratio"])
    even = table["masks"]["even"]
    assert even["deflection_ratio"] == pytest.approx(
        even["signal_share"] / math.sqrt(even["null_variance_share"])
    )


def test_the_push_table_scales_stage_2b_s_deflection_by_the_ratio_and_the_multiple_squared(
    windows: dict[str, F64],
) -> None:
    table = driver.push_table(windows["null"], windows["rho"], windows["push"])
    everything = driver.masks()["whole"]
    of_rho = driver.signal_and_noise(windows["null"], windows["rho"], everything)[0]
    of_push = driver.signal_and_noise(windows["null"], windows["push"], everything)[0]
    assert table["push_over_correlation"] == pytest.approx(of_push / of_rho)
    assert set(table["predicted"]) == {"central", "period"}
    assert dict(driver.SET_DEFLECTION) == {"central": 8.49, "period": 6.62}
    assert table["predicted"]["central"]["0.4"] == pytest.approx(8.49 * of_push / of_rho * 0.16)
    assert table["predicted"]["period"]["1.0"] == pytest.approx(6.62 * of_push / of_rho)
    assert table["masks"]["odd"]["signal_share"] + table["masks"]["even"]["signal_share"] == (
        pytest.approx(1.0)
    )


# --------------------------------------------------------------------------------------
# The steps
# --------------------------------------------------------------------------------------


def test_each_step_prints_its_table(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    windows: dict[str, F64],
) -> None:
    records = tmp_path / "records"
    records.mkdir()
    cells = _cells()
    for s in range(6):
        row = {name: rows[s] for name, rows in cells.items() if s < len(rows)}
        for cell in row.values():
            for rule in ("central", "period"):
                cell[rule].setdefault("levels", [0.1 * (s + 1)] * 5)
        (records / f"set_{s:05d}.json").write_text(json.dumps({"set": {"cells": row}}))
    plan = tmp_path / "plan.json"
    plan.write_text("{}")

    class Plan:
        floors = PERIOD_FLOORS

    monkeypatch.setattr(stage2, "read_plan", lambda raw: Plan())
    drawn: list[tuple[str, int, int, int]] = []

    def draw(kind: str, n: int, seed: int, tag: int) -> F64:
        drawn.append((kind, n, seed, tag))
        return windows[kind]

    monkeypatch.setattr(driver, "draw_features", draw)

    def run(*argv: str) -> Any:
        monkeypatch.setattr(sys, "argv", ["study1_period_tree_pointers.py", *argv])
        assert driver.main() == 0
        return json.loads(capsys.readouterr().out)

    out = run("readings", "--plan", str(plan), "--records", str(records))
    assert out["readings"][0]["cells"]["spread_1"] == {"positive": 1, "unknown": 0, "n": 5}
    assert out["spread_1"]["period_carried"] == 4
    assert set(run("levels", "--records", str(records))) == {"central", "period"}
    assert set(run("halves", "--windows", "6")) == {"masks", "by_c"}
    assert drawn == [("null", 6, 2026112301, 1), ("rho", 6, 2026112301, 2)]
    drawn.clear()
    assert set(run("push")) == {"push_over_correlation", "masks", "predicted"}
    assert drawn == [
        ("null", 4_000, 2026112302, 1),
        ("rho", 4_000, 2026112302, 2),
        ("push", 4_000, 2026112302, 3),
    ]
