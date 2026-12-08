"""The robustness-grid measurement's driver: its windows, its 24 tests, its reading and records.

Oracles, by part:

- **The grid**: §6.1 as written (four windows, three depths, two kernels, one headline).
- **Placement**: production's ``centred_window_start``, which §5.3's analysis uses.
- **The 24 tests**: production's public Test A on the same features and seed, cell by cell.
- **Depths**: production's feature at each depth on the same windows.
- **A set**: constructions whose answer is known (an effect placed where one window reads it and
  another does not), and the design's own statements about what is drawn once.
- **The reading**: shares counted by hand on hand-built sets.
- **The null follow-up**: the whole set, for what a part of it holds; the driver's docstring, typed
  here by hand, for its part and its sets; the binomial tail from its closed form.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pandas as pd
import pytest

from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.controls.runners import event_set_calibration as esc
from gcpsig.controls.runners.event_set_calibration import wilson_ci
from gcpsig.controls.runners.power_sweep import (
    _generate_window_trial_sums,
    _windows_from_trial_sums,
)
from gcpsig.paths.features import stack_window_features
from gcpsig.paths.window import centred_window_start
from gcpsig.supervised.test_a import run_test_a_on_features

_ROOT = Path(__file__).parents[3]
_PATH = _ROOT / "scripts" / "study1_robustness_grid.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_robustness_grid", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_robustness_grid"] = module  # dataclass annotations are read through it
    spec.loader.exec_module(module)
    return module


driver = _load()
tree = driver.tree

#: Ten events against thirty baselines of six eggs, drawn about a 60-s window.
TINY = tree.Geometry(m_events=10, n_baseline_per_event=3, n_eggs=6, T_seconds=60, B=199)
TINY_FEATURES = replace(TINY, depth=6)
T0 = pd.Timestamp("2003-06-01T12:00:00", tz="UTC")
REASON = "unit test of the robustness-grid driver"


def _calendar(n: int = 12) -> list[EventWindow]:
    """Events 200 days apart, registered for 30 s, 10 min, 2 h and 24 h in turn."""
    lengths = (30, 600, 7_200, 86_400)
    return [
        EventWindow(
            event_id=i,
            start=T0 + pd.Timedelta(days=200 * i),
            end=T0 + pd.Timedelta(days=200 * i, seconds=lengths[i % 4]),
        )
        for i in range(n)
    ]


PROFILES = tree.event_profiles(_calendar(), TINY)


def _features(rho: float, n: int, seed: int, *, duration: int = 60) -> np.ndarray:
    """Depth-6 features of ``n`` windows of six eggs, by the set-level engine."""
    features, _, _ = esc._simulate_group(
        rho=rho,
        n_windows=n,
        T_seconds=duration,
        n_eggs=6,
        depth=6,
        seed_seq=np.random.SeedSequence(seed),
        chunk_size=50,
        with_triples=False,
        sub_window_tau=3,
    )
    return np.asarray(features, dtype=np.float64)


# --- the grid ------------------------------------------------------------------------------------


def test_the_grid_is_section_6_1_s() -> None:
    """Oracle: §6.1 by hand. T ∈ {60, 300, 900, 3600}, L ∈ {4, 5, 6}, two kernels, 24 in all,
    and the headline T = 900 s, L = 5, linear."""
    assert driver.DURATIONS == (60, 300, 900, 3_600)
    assert driver.DEPTHS == (4, 5, 6)
    assert set(driver.KERNELS) == {"linear", "rbf"}
    names = driver.combinations()
    assert len(names) == len(set(names)) == 24
    assert driver.HEADLINE == (900, 5, "linear")
    assert driver.combination(*driver.HEADLINE) in names


def test_the_cells_are_the_tree_measurement_s() -> None:
    """Every cell is one the tree measurement runs, by name, shape and multiple."""
    assert set(driver.CELLS) <= set(tree.CELLS)
    assert driver.CELLS[0] == ("null", "null", 0.0)
    assert {name for name, _, _ in driver.CELLS} == {
        "null",
        "window_1",
        "event_1",
        "span_1",
        "span_1.5",
        "span_2",
    }


def test_the_design_is_the_registered_geometry_at_depth_six() -> None:
    # §6.8.7's M = 467 (the owner's decision of 2026-12-08, item 20 (a); 465 from amendment
    # 2026-11-30, third entry, and the nominal 450 before).
    assert (driver.DRAW.m_events, driver.DRAW.n_baseline_per_event) == (467, 10)
    assert (driver.DRAW.n_eggs, driver.DRAW.T_seconds, driver.DRAW.tau) == (30, 900, 3)
    assert driver.FEATURES == replace(driver.DRAW, depth=6)
    assert driver.DRAW.B == 10_000 and driver.C_PHI == 0.5
    assert (driver.ALPHA, driver.STRICT, driver.REPLICATES) == (0.05, 0.005, 400)


# --- placement -----------------------------------------------------------------------------------


@pytest.mark.parametrize("registered_seconds", [7_200, 7_201, 301])
def test_every_window_is_centred_where_production_centres_it(registered_seconds: int) -> None:
    """Oracle: ``centred_window_start`` on one registered window. The T-windows start as far from
    the 900-s window as production's do, whatever the registered length."""
    start = T0.to_pydatetime()
    registered = [(start, start + timedelta(seconds=registered_seconds - 1))]
    reference = centred_window_start(registered, 900)
    for duration in driver.DURATIONS:
        offset = (centred_window_start(registered, duration) - reference).total_seconds()
        assert driver.window_first(duration, driver.DRAW) - tree.REACH == offset


def test_the_windows_sit_inside_the_drawn_span() -> None:
    """Oracle: §5.3 by hand, ⌊900/2⌋ − ⌊T/2⌋ after the 900-s window, which starts 1,800 s in."""
    assert {t: driver.window_first(t, driver.DRAW) for t in driver.DURATIONS} == {
        60: 1_800 + 450 - 30,
        300: 1_800 + 450 - 150,
        900: 1_800,
        3_600: 1_800 + 450 - 1_800,
    }


def test_a_window_off_the_span_or_off_the_sub_path_scale_is_refused() -> None:
    with pytest.raises(ValueError):
        driver.window_first(4_502, driver.DRAW)  # 4,502 s do not fit in the 4,500 drawn
    with pytest.raises(ValueError):
        driver.window_first(61, driver.DRAW)  # τ_s = 3 does not divide 61
    # 4,501 s start at second 0 and end one past the span; at τ_s = 1 only the span refuses them.
    by_the_second = replace(driver.DRAW, tau=1)
    assert driver.window_first(4_499, by_the_second) == 1
    with pytest.raises(ValueError):
        driver.window_first(4_501, by_the_second)
    with pytest.raises(ValueError):  # and through the path that calls it
        driver.run_set(0, profiles=PROFILES, draw=TINY, features=TINY_FEATURES, durations=(61,))


# --- the 24 tests --------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def sample() -> tuple[np.ndarray, np.ndarray]:
    """Eight windows carrying a strong correlation against twenty null ones, at depth 6."""
    return _features(0.3, 8, 11), _features(0.0, 20, 12)


@pytest.mark.parametrize("kernel", ["linear", "rbf"])
def test_each_cell_is_production_s_test_a_at_its_depth_and_kernel(
    sample: tuple[np.ndarray, np.ndarray], kernel: str
) -> None:
    """Oracle: ``run_test_a_on_features`` at each depth, on that depth's coordinates and the same
    seed. The statistics differ between depths, so a cell read at another depth fails here."""
    x, y = sample
    cells = (driver.linear_cells if kernel == "linear" else driver.rbf_cells)(
        x, y, c=0.5, n_perm=199, seed=7
    )
    statistics = []
    for depth, columns in ((4, 340), (5, 1_364), (6, 5_460)):
        production = run_test_a_on_features(
            x[:, :columns],
            y[:, :columns],
            depth=depth,
            T_seconds=60,
            c_phi=0.5,
            kernel=kernel,  # type: ignore[arg-type]
            B=199,
            seed=7,
            exploratory_reason=REASON,
        )
        p, statistic = cells[depth]
        assert p == production.p_value
        assert statistic == pytest.approx(production.mmd_squared, rel=1e-9)
        statistics.append(production.mmd_squared)
    assert len({round(s, 12) for s in statistics}) == 3


def test_the_cells_follow_c() -> None:
    """Oracle: production's Test A at another c. The linear cell reads the c it is given."""
    x, y = _features(0.3, 8, 21), _features(0.0, 20, 22)
    production = run_test_a_on_features(
        x[:, :1_364],
        y[:, :1_364],
        depth=5,
        T_seconds=60,
        c_phi=1.5,
        kernel="linear",
        B=199,
        seed=3,
        exploratory_reason=REASON,
    )
    at_c = driver.linear_cells(x, y, c=1.5, n_perm=199, seed=3)[5]
    at_half = driver.linear_cells(x, y, c=0.5, n_perm=199, seed=3)[5]
    assert at_c[1] == pytest.approx(production.mmd_squared, rel=1e-9)
    assert at_c[0] == production.p_value
    assert at_half[1] != pytest.approx(at_c[1], rel=1e-3)


def test_features_that_are_not_at_depth_six_are_refused() -> None:
    x, y = _features(0.0, 6, 31), _features(0.0, 8, 32)
    with pytest.raises(ValueError):
        driver.linear_cells(x[:, :1_364], y[:, :1_364], c=0.5, n_perm=19, seed=1)
    with pytest.raises(ValueError):
        driver.rbf_cells(x[:, :1_364], y[:, :1_364], c=0.5, n_perm=19, seed=1)


def test_a_permutation_that_ties_the_observed_statistic_counts_against_it() -> None:
    """Oracle: production's Test A. Identical windows of small integers make every statistic an
    exact zero, so every permutation ties and p is 1; counted strictly it would be the floor."""
    window = (np.arange(5_460) % 7).astype(np.float64)
    x, y = np.tile(window, (4, 1)), np.tile(window, (6, 1))
    production = run_test_a_on_features(
        x,
        y,
        depth=6,
        T_seconds=60,
        c_phi=0.5,
        kernel="linear",
        B=19,
        seed=5,
        exploratory_reason=REASON,
    )
    assert production.p_value == 1.0
    cells = driver.linear_cells(x, y, c=0.5, n_perm=19, seed=5)
    assert [cells[depth][0] for depth in (4, 5, 6)] == [1.0, 1.0, 1.0]


def test_depths_four_and_five_are_the_leading_coordinates_of_depth_six() -> None:
    """Oracle: production's feature at each depth, on the same windows."""
    sums = _generate_window_trial_sums(
        injection="inter_egg_correlation",
        magnitude=0.2,
        n_paths=5,
        T_seconds=60,
        n_eggs_per_window=6,
        seed_seq=np.random.SeedSequence(41),
    )
    windows = _windows_from_trial_sums(sums)
    deepest = np.asarray(stack_window_features(windows, tau=3, depth=6))
    for depth, columns in ((4, 340), (5, 1_364), (6, 5_460)):
        assert driver._depth_columns(depth) == columns
        at_depth = np.asarray(stack_window_features(windows, tau=3, depth=depth))
        np.testing.assert_allclose(deepest[:, :columns], at_depth, rtol=1e-12, atol=1e-15)


# --- a set ---------------------------------------------------------------------------------------


def _early_profiles() -> tuple[Any, ...]:
    """Events registered only in the 120 s the 300-s window holds before the 60-s window starts."""
    inner = driver.window_first(60, TINY)
    outer = driver.window_first(300, TINY)
    return tuple(
        tree.EventProfile(event_id=i, year=2001, registered_seconds=120, segments=((outer, inner),))
        for i in range(TINY.m_events)
    )


def test_each_window_reads_its_own_seconds() -> None:
    """A strong effect in seconds the 300-s window holds and the 60-s window does not, all of them
    before the 60-s window: the wide window rejects at the floor and the narrow one reads the
    null. A 300-s window started with the 60-s one would miss the effect whole."""
    row = driver.run_set(
        0,
        profiles=_early_profiles(),
        draw=TINY,
        features=TINY_FEATURES,
        cells=(("early", "event", 40.0),),
        durations=(60, 300),
    )
    floor = 1.0 / (TINY.B + 1)
    wide = row["cells"]["early"]["300"]
    narrow = row["cells"]["early"]["60"]
    assert wide["linear"]["5"][0] == floor
    assert wide["rbf"]["5"][0] == floor
    assert narrow["linear"]["5"][0] > 0.05
    assert narrow["rbf"]["5"][0] > 0.05


def test_a_set_files_each_test_under_its_kernel_depth_window_and_cell(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Stand-ins that return what they were asked: the row must file each answer where it belongs,
    at the provisional c and the geometry's permutation count."""
    asked: list[tuple[str, float, int]] = []

    def linear(x: Any, y: Any, *, c: float, n_perm: int, seed: int) -> dict[int, list[float]]:
        asked.append(("linear", c, n_perm))
        return {d: [0.1 * d, float(x.shape[0])] for d in driver.DEPTHS}

    def rbf(x: Any, y: Any, *, c: float, n_perm: int, seed: int) -> dict[int, list[float]]:
        asked.append(("rbf", c, n_perm))
        return {d: [0.01 * d, float(y.shape[0])] for d in driver.DEPTHS}

    monkeypatch.setattr(driver, "linear_cells", linear)
    monkeypatch.setattr(driver, "rbf_cells", rbf)
    row = driver.run_set(
        0,
        profiles=PROFILES,
        draw=TINY,
        features=TINY_FEATURES,
        cells=(("null", "null", 0.0), ("span", "span", 30.0)),
        durations=(60, 300),
    )
    n_events, n_baselines = TINY.m_events, TINY.m_events * TINY.n_baseline_per_event
    for name in ("null", "span"):
        for duration in ("60", "300"):
            assert row["cells"][name][duration] == {
                "linear": {str(d): [0.1 * d, float(n_events)] for d in driver.DEPTHS},
                "rbf": {str(d): [0.01 * d, float(n_baselines)] for d in driver.DEPTHS},
            }
    assert set(asked) == {("linear", driver.C_PHI, TINY.B), ("rbf", driver.C_PHI, TINY.B)}
    assert len(asked) == 2 * 2 * 2


def test_a_set_holds_every_cell_s_combinations_and_follows_its_seed() -> None:
    cells = (("null", "null", 0.0), ("span", "span", 30.0))
    kwargs: dict[str, Any] = {
        "profiles": PROFILES,
        "draw": TINY,
        "features": TINY_FEATURES,
        "cells": cells,
        "durations": (60, 300),
    }
    first = driver.run_set(0, **kwargs)
    again = driver.run_set(0, **kwargs)
    other = driver.run_set(1, **kwargs)
    assert first["replicate"] == 0 and first["cells"] == again["cells"]
    assert other["cells"] != first["cells"]
    for name in ("null", "span"):
        assert set(first["cells"][name]) == {"60", "300"}
        for by_kernel in first["cells"][name].values():
            assert set(by_kernel) == {"linear", "rbf"}
            assert all(set(by_depth) == {"4", "5", "6"} for by_depth in by_kernel.values())
    assert first["cells"]["span"]["300"]["linear"]["5"][0] == 1.0 / (TINY.B + 1)
    assert json.loads(json.dumps(first)) == first


def test_the_baselines_are_drawn_once_a_window_and_serve_every_cell(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The design: one draw of baselines for each T, whatever the number of cells."""
    drawn: list[int] = []
    original = tree.baselines

    def spy(geometry: Any, duration: int, seed_seq: Any, *, with_triples: bool) -> Any:
        drawn.append(duration)
        return original(geometry, duration, seed_seq, with_triples=with_triples)

    monkeypatch.setattr(tree, "baselines", spy)
    driver.run_set(
        0,
        profiles=PROFILES,
        draw=TINY,
        features=TINY_FEATURES,
        cells=(("null", "null", 0.0), ("span", "span", 30.0), ("window", "window", 30.0)),
        durations=(60, 300),
    )
    assert drawn == [60, 300]


def test_one_permutation_seed_serves_a_set_and_another_the_next(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The design: every test of a set draws one index stream, as production's grid does."""
    seeds: list[int] = []
    linear, rbf = driver.fast_linear_level_permutation_test, driver.fast_rbf_permutation_test

    def spy_linear(x: Any, y: Any, **kwargs: Any) -> Any:
        seeds.append(kwargs["seed"])
        return linear(x, y, **kwargs)

    def spy_rbf(x: Any, y: Any, **kwargs: Any) -> Any:
        seeds.append(kwargs["seed"])
        return rbf(x, y, **kwargs)

    monkeypatch.setattr(driver, "fast_linear_level_permutation_test", spy_linear)
    monkeypatch.setattr(driver, "fast_rbf_permutation_test", spy_rbf)
    kwargs: dict[str, Any] = {
        "profiles": PROFILES,
        "draw": TINY,
        "features": TINY_FEATURES,
        "cells": (("null", "null", 0.0), ("span", "span", 30.0)),
        "durations": (60, 300),
    }
    driver.run_set(0, **kwargs)
    of_first = set(seeds)
    assert len(seeds) == 2 * 2 * 4 and len(of_first) == 1  # one linear pass, three RBF, a cell
    seeds.clear()
    driver.run_set(1, **kwargs)
    assert len(set(seeds)) == 1 and set(seeds) != of_first


# --- the reading ---------------------------------------------------------------------------------

HEAD = "T900_L5_linear"
OTHER = "T60_L4_rbf"


def _hand(replicate: int, p_values: dict[str, dict[str, float]] | None = None) -> dict[str, Any]:
    """A set whose p-values are 0.9 and statistics 1.0 except where ``p_values`` says."""
    given = p_values or {}
    cells: dict[str, Any] = {}
    for name, _, _ in driver.CELLS:
        cells[name] = {
            str(t): {
                k: {
                    str(d): [given.get(name, {}).get(driver.combination(t, d, k), 0.9), 1.0]
                    for d in driver.DEPTHS
                }
                for k in driver.KERNELS
            }
            for t in driver.DURATIONS
        }
    return {"replicate": replicate, "cells": cells, "seconds": {"events": 2.0, "rbf": 4.0}}


def test_a_cell_s_shares_are_counted_over_the_right_denominators() -> None:
    """Oracle: counted by hand. Four sets of one cell; the headline reads 0.01, 0.2, 0.04 and
    exactly 0.05, and one other combination 0.001, 0.001, 0.3 and exactly 0.005."""
    rows = [
        _hand(0, {"span_1": {HEAD: 0.01, OTHER: 0.001}}),
        _hand(1, {"span_1": {HEAD: 0.2, OTHER: 0.001}}),
        _hand(2, {"span_1": {HEAD: 0.04, OTHER: 0.3}}),
        _hand(3, {"span_1": {HEAD: 0.05, OTHER: 0.005}}),
    ]
    summary = driver.cell_summary(rows, "span_1")
    assert summary["n"] == 4
    # p = 0.05 is not below 0.05: two headline rejections, not three.
    assert summary["rejects_at_alpha"][HEAD]["count"] == 2
    assert summary["rejects_at_alpha"][HEAD]["wilson"] == list(wilson_ci(2, 4))
    assert summary["rejects_at_strict"][HEAD]["count"] == 0
    assert summary["rejects_at_alpha"][OTHER]["count"] == 3
    # p = 0.005 is not below 0.005 either.
    assert summary["rejects_at_strict"][OTHER]["count"] == 2
    # Of the two sets whose headline rejects (0 and 2), the other combination rejects in one.
    assert summary["given_headline_rejects"][OTHER] == {
        "count": 1,
        "n": 2,
        "rate": 0.5,
        "wilson": list(wilson_ci(1, 2)),
    }
    assert HEAD not in summary["given_headline_rejects"]
    assert len(summary["given_headline_rejects"]) == 23
    # Combinations rejecting at 0.05: two in set 0, one in sets 1, 2 and 3.
    assert {k: v["count"] for k, v in summary["combinations_rejecting"].items()} == {
        "1": 3,
        "2": 1,
    }
    assert summary["rejects_at_alpha"]["T300_L6_linear"]["count"] == 0
    assert summary["median_statistic"][HEAD] == 1.0
    # The cells are read apart: nothing of span_1's reaches the null cell.
    assert driver.cell_summary(rows, "null")["rejects_at_alpha"][HEAD]["count"] == 0


def test_a_cell_with_no_headline_rejection_has_no_conditional_share() -> None:
    summary = driver.cell_summary([_hand(0), _hand(1)], "null")
    assert summary["given_headline_rejects"][OTHER] == {
        "count": 0,
        "n": 0,
        "rate": None,
        "wilson": None,
    }


def test_a_set_missing_a_combination_is_refused() -> None:
    row = _hand(0)
    del row["cells"]["span_2"]["300"]["rbf"]["6"]
    with pytest.raises(ValueError):
        driver.cell_summary([row], "span_2")


# --- the plan and the records --------------------------------------------------------------------


def _design(n_replicates: int = 1) -> dict[str, Any]:
    design: dict[str, Any] = driver.design_record(
        PROFILES, n_replicates=n_replicates, calendar_sha256=None, draw=TINY, features=TINY_FEATURES
    )
    return design


def test_the_plan_records_the_design() -> None:
    """Oracle: the design as the driver's docstring states it, typed here by hand."""
    profiles = tree.event_profiles(_calendar(467), driver.DRAW)
    design = driver.design_record(profiles, n_replicates=400, calendar_sha256="abc")
    assert design["seed"] == 2026111602 and design["events_seed"] == tree.SEED
    assert (design["c_phi"], design["alpha"], design["strict"]) == (0.5, 0.05, 0.005)
    assert design["replicates"] == 400
    assert design["cells"] == [
        ["null", "null", 0.0],
        ["window_1", "window", 1.0],
        ["event_1", "event", 1.0],
        ["span_1", "span", 1.0],
        ["span_1.5", "span", 1.5],
        ["span_2", "span", 2.0],
    ]
    assert design["durations"] == [60, 300, 900, 3_600]
    assert design["depths"] == [4, 5, 6]
    assert design["kernels"] == ["linear", "rbf"]
    assert design["headline"] == [900, 5, "linear"]
    assert design["feature_depth"] == 6
    assert design["window_first"] == {"60": 2_220, "300": 2_100, "900": 1_800, "3600": 450}
    assert (design["geometry"]["m_events"], design["geometry"]["B"]) == (467, 10_000)
    assert design["calendar_sha256"] == "abc" and len(design["profiles"]) == 467


def test_a_plan_reads_back_and_an_edited_one_is_refused() -> None:
    design = _design(3)
    profiles, draw, features, n = driver.read_design(json.loads(json.dumps(design)))
    assert (profiles, draw, features, n) == (PROFILES, TINY, TINY_FEATURES, 3)
    edits: list[dict[str, Any]] = [
        {"seed": 7},
        {"c_phi": 1.0},
        {"cells": [["null", "null", 0.0]]},
        {"durations": [900]},
        {"depths": [5]},
        {"feature_depth": 5},
        {"window_first": {}},
        {"geometry": {**design["geometry"], "m_events": 11}},
    ]
    for edit in edits:
        with pytest.raises(ValueError):
            driver.read_design({**design, **edit})
    with pytest.raises(ValueError):
        driver.read_design({k: v for k, v in design.items() if k != "profiles"})


def test_the_task_table_is_one_set_a_task() -> None:
    table = driver.tasks(5)
    assert [t.replicate for t in table] == [0, 1, 2, 3, 4]
    assert [t.name for t in table][:2] == ["set_r0000", "set_r0001"]
    assert len(driver.tasks()) == 400


def _fake_set(replicate: int, **_: Any) -> dict[str, Any]:
    """A cheap set: the null cell rejects nowhere, span_2's headline rejects everywhere."""
    return _hand(replicate, {"span_2": {HEAD: 0.001}})


def _write_records(tmp_path: Path, design: dict[str, Any], *, commit: str = "c0ffee") -> Path:
    records = tmp_path / "records"
    records.mkdir()
    for task in driver.task_table(design):
        record = driver.run_task(task, design, git_head=commit)
        (records / f"{task.name}.json").write_text(json.dumps(record), encoding="utf-8")
    return records


def test_the_records_compose_and_name_one_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(driver, "run_set", _fake_set)
    design = _design(6)
    doc = driver.compose(_write_records(tmp_path, design), design)
    assert doc["commit"] == "c0ffee"
    assert doc["design_sha256"] == driver.design_digest(design)
    assert (doc["sets"], doc["headline"]) == (6, HEAD)
    assert set(doc["cells"]) == {name for name, _, _ in driver.CELLS}
    assert doc["cells"]["null"]["rejects_at_alpha"][HEAD]["count"] == 0
    assert doc["cells"]["span_2"]["rejects_at_strict"][HEAD]["count"] == 6
    assert doc["core_seconds_per_set"] == {
        "events": {"mean": 2.0, "max": 2.0},
        "rbf": {"mean": 4.0, "max": 4.0},
    }


def test_incomplete_or_foreign_records_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(driver, "run_set", _fake_set)
    design = _design(3)
    records = _write_records(tmp_path, design)
    whole = {p.name: p.read_text(encoding="utf-8") for p in records.glob("*.json")}

    def restore() -> None:
        for stale in records.glob("*.json"):
            stale.unlink()
        for name, text in whole.items():
            (records / name).write_text(text, encoding="utf-8")

    (records / "set_r0001.json").unlink()
    with pytest.raises(ValueError):
        driver.compose(records, design)
    restore()
    (records / "set_r0009.json").write_text(whole["set_r0000.json"], encoding="utf-8")
    with pytest.raises(ValueError):
        driver.compose(records, design)
    restore()
    foreign = json.loads(whole["set_r0002.json"])
    foreign["design_sha256"] = "0" * 64
    (records / "set_r0002.json").write_text(json.dumps(foreign), encoding="utf-8")
    with pytest.raises(ValueError):
        driver.compose(records, design)
    restore()
    swapped = json.loads(whole["set_r0002.json"])
    swapped["set"]["replicate"] = 0
    (records / "set_r0002.json").write_text(json.dumps(swapped), encoding="utf-8")
    with pytest.raises(ValueError):
        driver.compose(records, design)
    restore()
    moved = json.loads(whole["set_r0002.json"])
    moved["provenance"]["git_head"] = "deadbeef"
    (records / "set_r0002.json").write_text(json.dumps(moved), encoding="utf-8")
    with pytest.raises(ValueError):
        driver.compose(records, design)
    restore()
    assert driver.compose(records, design)["commit"] == "c0ffee"


def test_a_null_cell_off_its_level_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Six null sets all rejecting on the headline: an interval of [0.61, 1], which 0.05 is not in."""

    def rejecting(replicate: int, **_: Any) -> dict[str, Any]:
        return _hand(replicate, {"null": {HEAD: 0.01}})

    monkeypatch.setattr(driver, "run_set", rejecting)
    design = _design(6)
    with pytest.raises(ValueError):
        driver.compose(_write_records(tmp_path, design), design)


@pytest.mark.slow
def test_a_real_set_runs_at_the_four_windows_and_records_what_it_ran_under() -> None:
    """One real set through ``run_task`` at the tiny geometry: six cells, 24 combinations each."""
    design = _design(1)
    record = driver.run_task(driver.GridTask(replicate=0), design, git_head="abc")
    assert record["task"] == {"replicate": 0}
    assert record["design_sha256"] == driver.design_digest(design)
    assert record["provenance"]["git_head"] == "abc"
    row = record["set"]
    for name, _, _ in driver.CELLS:
        p_values = driver.set_values(row, name, 0)
        assert set(p_values) == set(driver.combinations())
        assert all(0.0 < p <= 1.0 for p in p_values.values())
    assert set(row["seconds"]) == {"events", "baselines", "linear", "rbf"}
    assert json.loads(json.dumps(record)) == record


# --- the command line ----------------------------------------------------------------------------


def _main(monkeypatch: pytest.MonkeyPatch, *argv: str) -> int:
    monkeypatch.setattr(sys, "argv", ["study1_robustness_grid.py", *argv])
    code: int = driver.main()
    return code


def test_the_task_step_writes_once_and_refuses_an_index_off_the_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(_design(2)), encoding="utf-8")
    monkeypatch.setattr(driver, "run_set", _fake_set)
    monkeypatch.setattr(driver, "start_state", lambda _driver: "c0ffee")
    monkeypatch.setattr(driver, "unmoved", lambda _commit, _driver: None)
    out = tmp_path / "records"
    args = ("task", "--plan", str(plan), "--out", str(out))
    assert _main(monkeypatch, *args, "--index", "1") == 0
    written = json.loads((out / "set_r0001.json").read_text(encoding="utf-8"))
    assert written["provenance"]["git_head"] == "c0ffee"
    assert written["set"]["replicate"] == 1
    assert _main(monkeypatch, *args, "--index", "1") == 0
    assert "already recorded" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        _main(monkeypatch, *args, "--index", "2")


def test_the_count_step_prints_the_plan_s_tasks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(_design(12)), encoding="utf-8")
    assert _main(monkeypatch, "count", "--plan", str(plan)) == 0
    assert capsys.readouterr().out.split() == ["12"]


def test_a_task_whose_code_moved_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(_design(1)), encoding="utf-8")

    def moved(_commit: str, _driver: Path) -> None:
        raise RuntimeError("the code moved")

    monkeypatch.setattr(driver, "run_set", _fake_set)
    monkeypatch.setattr(driver, "start_state", lambda _driver: "c0ffee")
    monkeypatch.setattr(driver, "unmoved", moved)
    out = tmp_path / "records"
    with pytest.raises(SystemExit):
        _main(monkeypatch, "task", "--plan", str(plan), "--out", str(out), "--index", "0")
    assert not out.exists()


def test_both_drivers_are_checked_and_must_name_one_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The draws are the tree measurement's, so its file is checked beside this driver's, at the
    start and at the end, and a task whose two files name two commits writes nothing."""
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(_design(1)), encoding="utf-8")
    started: list[str] = []
    ended: list[str] = []

    def start(path: Path) -> str:
        started.append(path.name)
        return "c0ffee"

    monkeypatch.setattr(driver, "run_set", _fake_set)
    monkeypatch.setattr(driver, "start_state", start)
    monkeypatch.setattr(driver, "unmoved", lambda _commit, path: ended.append(path.name))
    out = tmp_path / "records"
    args = ("task", "--plan", str(plan), "--out", str(out), "--index", "0")
    assert _main(monkeypatch, *args) == 0
    both = ["study1_robustness_grid.py", "study1_tree_power.py"]
    assert sorted(started) == both and sorted(ended) == both

    (out / "set_r0000.json").unlink()
    monkeypatch.setattr(driver, "start_state", lambda path: path.name)  # two files, two commits
    with pytest.raises(SystemExit):
        _main(monkeypatch, *args)
    assert not (out / "set_r0000.json").exists()


def test_the_steps_refuse_a_foreign_plan_and_an_existing_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    foreign = tmp_path / "foreign.json"
    foreign.write_text(json.dumps({**_design(1), "alpha": 0.10}), encoding="utf-8")
    with pytest.raises(SystemExit):
        _main(monkeypatch, "task", "--plan", str(foreign), "--out", str(tmp_path), "--index", "0")
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(_design(1)), encoding="utf-8")
    taken = tmp_path / "grid.json"
    taken.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit):
        _main(
            monkeypatch,
            "compose",
            "--plan",
            str(plan),
            "--records",
            str(tmp_path),
            "--out",
            str(taken),
        )
    with pytest.raises(SystemExit):
        _main(monkeypatch, "plan", "--calendar", str(plan), "--out", str(taken))
    assert taken.read_text(encoding="utf-8") == "{}"


# --- the null follow-up --------------------------------------------------------------------------

TWO_CELLS = (("null", "null", 0.0), ("span", "span", 30.0))


def _part_kwargs() -> dict[str, Any]:
    return {
        "profiles": PROFILES,
        "draw": TINY,
        "features": TINY_FEATURES,
        "cells": TWO_CELLS,
        "durations": (60, 300),
    }


def test_a_part_of_a_set_holds_what_the_whole_set_holds_for_it() -> None:
    """Oracle: the whole set. A part seeded by its own size would draw other baselines, other
    events and another index stream, and every value below would differ."""
    whole = driver.run_set(3, **_part_kwargs())
    for cell, duration in (("null", 300), ("span", 60), ("null", 60)):
        part = driver.run_set(3, **_part_kwargs(), only_cells=(cell,), only_durations=(duration,))
        assert part["replicate"] == 3
        assert part["cells"] == {cell: {str(duration): whole["cells"][cell][str(duration)]}}
    both = driver.run_set(3, **_part_kwargs(), only_cells=("span", "null"))
    assert both["cells"] == whole["cells"] and list(both["cells"]) == ["null", "span"]


def test_a_part_draws_only_what_it_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    """The follow-up's cost: one cell's events and one window's baselines, not the set's."""
    events: list[str] = []
    baselines: list[int] = []
    draw_events, draw_baselines = tree.event_spans, tree.baselines

    def spy_events(shape: str, *args: Any) -> Any:
        events.append(shape)
        return draw_events(shape, *args)

    def spy_baselines(geometry: Any, duration: int, seed_seq: Any, *, with_triples: bool) -> Any:
        baselines.append(duration)
        return draw_baselines(geometry, duration, seed_seq, with_triples=with_triples)

    featured: list[int] = []
    compute = tree.window_features

    def spy_features(trial_sums: Any, geometry: Any, *, with_triples: bool) -> Any:
        featured.append(trial_sums.shape[1])
        return compute(trial_sums, geometry, with_triples=with_triples)

    monkeypatch.setattr(tree, "event_spans", spy_events)
    monkeypatch.setattr(tree, "baselines", spy_baselines)
    monkeypatch.setattr(tree, "window_features", spy_features)
    driver.run_set(0, **_part_kwargs(), only_cells=("null",), only_durations=(300,))
    assert events == ["null"] and baselines == [300] and featured == [300]


@pytest.mark.parametrize(
    "part",
    [
        {"only_cells": ()},
        {"only_cells": ("null", "stranger")},
        {"only_durations": ()},
        {"only_durations": (300, 900)},
    ],
)
def test_a_part_that_names_nothing_or_a_stranger_is_refused(part: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        driver.run_set(0, **_part_kwargs(), **part)


def _follow_up(n_replicates: int = 1) -> dict[str, Any]:
    design: dict[str, Any] = driver.design_record(
        PROFILES,
        n_replicates=n_replicates,
        calendar_sha256=None,
        draw=TINY,
        features=TINY_FEATURES,
        follow_up=True,
    )
    return design


def test_the_follow_up_is_the_null_cell_at_two_windows_on_sets_the_run_did_not_draw() -> None:
    """Oracle: the driver's docstring, typed here by hand."""
    design = _follow_up(3)
    assert design["follow_up"] == {"cells": ["null"], "durations": [900, 3_600], "first": 400}
    assert {k: v for k, v in design.items() if k != "follow_up"} == _design(3)
    assert [t.replicate for t in driver.task_table(design)] == [400, 401, 402]
    assert driver.task_table(design)[0].name == "set_r0400"
    assert driver.part_of(design) == driver.FOLLOW_UP
    assert driver.FOLLOW_UP_REPLICATES == 800
    assert driver.FOLLOW_UP.first == len(driver.tasks())  # the run's own sets end where it starts


def test_the_measurement_s_own_plan_is_as_it_was_written() -> None:
    """The run's plan and records must read under this code: no entry added, every set from 0."""
    design = _design(2)
    assert set(design) == {
        "seed",
        "events_seed",
        "c_phi",
        "alpha",
        "strict",
        "replicates",
        "cells",
        "durations",
        "depths",
        "kernels",
        "headline",
        "geometry",
        "feature_depth",
        "window_first",
        "calendar_sha256",
        "profiles",
    }
    assert [t.replicate for t in driver.task_table(design)] == [0, 1]
    whole = driver.part_of(design)
    assert whole.cells == tuple(name for name, _, _ in driver.CELLS)
    assert (whole.durations, whole.first) == (driver.DURATIONS, 0)


def test_a_follow_up_plan_reads_back_and_an_edited_part_is_refused() -> None:
    design = _follow_up(2)
    assert driver.read_design(json.loads(json.dumps(design)))[3] == 2
    block = design["follow_up"]
    for edit in (
        {**block, "first": 0},
        {**block, "durations": [3_600]},
        {**block, "cells": ["null", "span_1"]},
        {},
    ):
        with pytest.raises(ValueError):
            driver.read_design({**design, "follow_up": edit})


def test_a_task_runs_its_plan_s_part_of_its_own_set(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[tuple[int, Any, Any]] = []

    def spy(replicate: int, **kwargs: Any) -> dict[str, Any]:
        asked.append((replicate, kwargs["only_cells"], kwargs["only_durations"]))
        return _hand(replicate)

    monkeypatch.setattr(driver, "run_set", spy)
    record = driver.run_task(driver.GridTask(replicate=400), _follow_up(2), git_head="abc")
    assert record["task"] == {"replicate": 400}
    driver.run_task(driver.GridTask(replicate=1), _design(2), git_head="abc")
    every_cell = tuple(name for name, _, _ in driver.CELLS)
    assert asked == [(400, ("null",), (900, 3_600)), (1, every_cell, (60, 300, 900, 3_600))]
    for task, design in (
        (driver.GridTask(replicate=0), _follow_up(2)),  # the run's own set
        (driver.GridTask(replicate=402), _follow_up(2)),  # past the plan's last
        (driver.GridTask(replicate=2), _design(2)),
    ):
        with pytest.raises(ValueError):
            driver.run_task(task, design, git_head="abc")
    assert len(asked) == 2


def _hand_part(replicate: int, rejecting: tuple[str, ...]) -> dict[str, Any]:
    """A follow-up set: the null cell at 900 and 3,600 s, p = 0.01 at ``rejecting`` and 0.9 else."""
    cell = {
        str(t): {
            k: {
                str(d): [0.01 if driver.combination(t, d, k) in rejecting else 0.9, 1.0]
                for d in driver.DEPTHS
            }
            for k in driver.KERNELS
        }
        for t in driver.FOLLOW_UP.durations
    }
    return {"replicate": replicate, "cells": {"null": cell}, "seconds": {"events": 2.0}}


def test_a_follow_up_composes_whatever_its_null_cell_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Six sets, every one rejecting on the headline, which the measurement's compose refuses.
    Oracle for the tails: P(X ≥ k) for X binomial(6, 0.05), from its closed form."""

    def fake(replicate: int, **_: Any) -> dict[str, Any]:
        once = ("T900_L5_rbf",) if replicate == 400 else ()
        return _hand_part(replicate, (HEAD, "T3600_L5_linear", *once))

    monkeypatch.setattr(driver, "run_set", fake)
    design = _follow_up(6)
    doc = driver.compose(_write_records(tmp_path, design), design)
    assert set(doc["cells"]) == {"null"} and (doc["sets"], doc["first_set"]) == (6, 400)
    null = doc["cells"]["null"]
    assert set(null["rejects_at_alpha"]) == set(driver.combinations((900, 3_600)))
    assert len(null["rejects_at_alpha"]) == 12
    assert null["rejects_at_alpha"]["T3600_L5_linear"]["count"] == 6
    assert null["given_headline_rejects"]["T900_L5_rbf"] == {
        "count": 1,
        "n": 6,
        "rate": 1 / 6,
        "wilson": list(wilson_ci(1, 6)),
    }
    tail = doc["null_upper_tail"]
    assert set(tail) == set(null["rejects_at_alpha"])
    assert tail["T3600_L5_linear"] == pytest.approx(0.05**6, rel=1e-9)
    assert tail["T900_L5_rbf"] == pytest.approx(1.0 - 0.95**6, rel=1e-9)
    assert tail["T900_L4_linear"] == 1.0


def test_the_measurement_s_result_carries_no_follow_up_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(driver, "run_set", _fake_set)
    design = _design(6)
    doc = driver.compose(_write_records(tmp_path, design), design)
    assert "first_set" not in doc and "null_upper_tail" not in doc


def test_the_plan_step_writes_the_follow_up_and_the_other_steps_read_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``plan --follow-up`` on a stand-in calendar; ``count`` and ``task`` then read its table."""
    profiles = tree.event_profiles(_calendar(467), driver.DRAW)
    monkeypatch.setattr(driver, "load_main_set_calendar", lambda _path: "calendar")
    monkeypatch.setattr(tree, "event_profiles", lambda _calendar, _draw: profiles)
    calendar = tmp_path / "calendar.json"
    calendar.write_text("[]", encoding="utf-8")
    plan = tmp_path / "plan.json"
    assert _main(monkeypatch, "plan", "--calendar", str(calendar), "--out", str(plan)) == 0
    assert "follow_up" not in json.loads(plan.read_text(encoding="utf-8"))
    assert capsys.readouterr().out.split()[0] == "400"
    plan.unlink()
    args = ("plan", "--calendar", str(calendar), "--out", str(plan), "--follow-up")
    assert _main(monkeypatch, *args) == 0
    design = json.loads(plan.read_text(encoding="utf-8"))
    assert design["follow_up"]["first"] == 400 and design["replicates"] == 800
    assert capsys.readouterr().out.split()[0] == "800"
    plan.unlink()
    assert _main(monkeypatch, *args, "--pilot", "2") == 0
    assert _main(monkeypatch, "count", "--plan", str(plan)) == 0
    assert capsys.readouterr().out.split()[-1] == "2"

    monkeypatch.setattr(driver, "run_set", lambda replicate, **_: _hand_part(replicate, ()))
    monkeypatch.setattr(driver, "start_state", lambda _driver: "c0ffee")
    monkeypatch.setattr(driver, "unmoved", lambda _commit, _driver: None)
    out = tmp_path / "records"
    task = ("task", "--plan", str(plan), "--out", str(out))
    assert _main(monkeypatch, *task, "--index", "1") == 0
    assert (
        json.loads((out / "set_r0401.json").read_text(encoding="utf-8"))["set"]["replicate"] == 401
    )
    with pytest.raises(SystemExit):
        _main(monkeypatch, *task, "--index", "2")
