"""The §9.4 battery-calibration harness (``scripts/study1_battery_calibration.py``).

Oracles, by part:

- **Geometry**: category counts and thinned roster sizes worked by hand.
- **Injections**: each generator's variance or correlation read back from long draws, the eggs it
  must leave alone left binomial, and the draws shared across magnitudes (common random numbers)
  checked by the exact ratio a scale gives.
- **§6.9.4's arms**: the masked window's missing share and roster against the rate.
- **The shortcut**: §6.9.4 run in full on an artefact-free replicate reads what the shortcut
  records.
- **Sizing**: a median known in closed form, m ↦ k·m², whose root is √(threshold / k).
- **Composition**: shares counted by hand on fake records.
"""

from __future__ import annotations

import importlib.util
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest

_PATH = Path(__file__).parents[2] / "scripts" / "study1_battery_calibration.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_battery_calibration", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_battery_calibration"] = module
    spec.loader.exec_module(module)
    return module


bc = _load()
T0 = datetime(2005, 1, 1, tzinfo=timezone.utc)
FAMILIES = ("PEAR_portable",) * 4 + ("Mindsong",) * 4 + ("Orion",) * 4
EGGS = tuple(range(1, 13))
UNITS = tuple((e, 10.0 + e, 20.0) for e in EGGS)


def _geometry(n_events: int = 40) -> Any:
    cats = bc.assign_categories(list(range(n_events)), 5)
    events = tuple(
        bc.EventSpec(i, T0 + timedelta(days=i), EGGS, FAMILIES, UNITS, cats[i])
        for i in range(n_events)
    )
    logpop = {r: {u: 5.0 + 0.1 * u[0] for u in UNITS} for r in bc.RADII_KM}
    return bc.Geometry("toy", events, logpop)


def test_the_categories_are_split_in_thirds_with_the_remainder_in_order() -> None:
    got = bc.assign_categories(list(range(10)), 1)
    counts = {c: sum(v == c for v in got.values()) for c in bc.CATEGORY_SPLIT}
    # 10 = 3 + 3 + 3, the one left over to the first category.
    assert counts == {"broadcast_synchronous": 4, "diffuse_onset": 3, "scheduled_low_broadcast": 3}
    assert (
        bc.assign_categories(list(range(10)), 1) == got != bc.assign_categories(list(range(10)), 2)
    )


def test_thinning_keeps_each_year_s_size_and_an_event_its_own_eggs_in_it() -> None:
    rosters = {1: (1, 2, 3, 4), 2: (3, 4, 5, 6), 3: (1, 2, 3)}
    years = {1: 2004, 2: 2004, 3: 2005}
    thinned = bc.thin_rosters(rosters, years, {2004: 3}, 9)
    kept_2004 = set(thinned[1]) | set(thinned[2])
    assert len(kept_2004) == 3 and kept_2004 <= {1, 2, 3, 4, 5, 6}
    assert set(thinned[1]) <= set(rosters[1]) and set(thinned[2]) <= set(rosters[2])
    # A year with no size keeps every egg.
    assert thinned[3] == (1, 2, 3)
    assert bc.thin_rosters(rosters, years, {2004: 99}, 9) == rosters


def _spec(category: str = "diffuse_onset") -> Any:
    return bc.EventSpec(0, T0, EGGS, FAMILIES, UNITS, category)


def test_a_family_injection_scales_its_family_s_variance_and_leaves_the_rest_binomial() -> None:
    seq = np.random.SeedSequence(4)
    sums = bc.event_trials(_spec(), bc.Cell("family", "Mindsong"), 0.5, [0.0] * 12, seq, 20_000)
    z = (sums.astype(np.float64) - 100.0) / math.sqrt(50.0)
    mindsong = np.asarray([f == "Mindsong" for f in FAMILIES])
    assert np.var(z[:, mindsong], axis=0) == pytest.approx([1.5] * 4, rel=0.04)
    assert np.var(z[:, ~mindsong], axis=0) == pytest.approx([1.0] * 8, rel=0.04)
    # The binomial eggs are whole numbers; the injected ones are not.
    assert np.all(sums[:, ~mindsong] == np.round(sums[:, ~mindsong]))
    assert not np.all(sums[:, mindsong] == np.round(sums[:, mindsong]))


def test_the_draws_are_shared_across_magnitudes() -> None:
    seq = np.random.SeedSequence(5)
    cell = bc.Cell("family", "Orion")
    low = bc.event_trials(_spec(), cell, 0.2, [0.0] * 12, seq, 300).astype(np.float64)
    high = bc.event_trials(_spec(), cell, 0.8, [0.0] * 12, seq, 300).astype(np.float64)
    orion = np.asarray([f == "Orion" for f in FAMILIES])
    # The sums are stored as float32, about 1e-5 at 100, so the departures are compared to that.
    scaled = math.sqrt(1.8 / 1.2) * (low[:, orion] - 100.0)
    assert np.allclose(high[:, orion] - 100.0, scaled, rtol=0.0, atol=5e-5)
    assert not np.allclose(high[:, orion] - 100.0, low[:, orion] - 100.0, rtol=0.0, atol=5e-5)
    assert np.array_equal(low[:, ~orion], high[:, ~orion])


def test_the_population_injection_scales_with_the_regressor_and_skips_an_egg_without_one() -> None:
    x = [0.0] + [4.0] * 5 + [6.0] * 6
    sums = bc.event_trials(
        _spec(), bc.Cell("population"), 0.05, x, np.random.SeedSequence(6), 20_000
    )
    var = np.var((sums.astype(np.float64) - 100.0) / math.sqrt(50.0), axis=0)
    assert var[0] == pytest.approx(1.0, rel=0.04) and sums[0, 0] == round(float(sums[0, 0]))
    assert var[1:6] == pytest.approx([1.2] * 5, rel=0.04)
    assert var[6:] == pytest.approx([1.3] * 6, rel=0.04)


def test_the_category_injection_correlates_its_category_s_events_only() -> None:
    cell = bc.Cell("category", "diffuse_onset")
    seq = np.random.SeedSequence(7)
    inside = bc.event_trials(_spec("diffuse_onset"), cell, 0.3, [0.0] * 12, seq, 20_000)
    outside = bc.event_trials(_spec("broadcast_synchronous"), cell, 0.3, [0.0] * 12, seq, 20_000)
    r_in = np.corrcoef(inside.T)[np.triu_indices(12, 1)]
    r_out = np.corrcoef(outside.T)[np.triu_indices(12, 1)]
    assert float(r_in.mean()) == pytest.approx(0.3, abs=0.01)
    assert abs(float(r_out.mean())) < 0.01


@pytest.mark.parametrize("kind", ["missing_cell", "missing_outage"])
def test_an_arm_knocks_out_cells_or_silences_eggs_and_keeps_the_roster(kind: str) -> None:
    spec = bc.EventSpec(0, T0, tuple(range(1, 201)), ("Orion",) * 200, (None,) * 200, "x")
    sums = bc.event_trials(spec, bc.Cell("null"), 0.0, [0.0] * 200, np.random.SeedSequence(8), 500)
    window = bc.make_window(spec, sums, 500)
    masked = bc.mask_window(window, bc.Cell(kind), 0.2, np.random.SeedSequence(9))
    assert masked.roster_egg_ids == spec.eggs
    if kind == "missing_cell":
        assert masked.egg_ids == spec.eggs
        assert 1.0 - float(masked.valid_mask.mean()) == pytest.approx(0.2, abs=0.01)
        assert np.all(np.isnan(masked.trial_sums[~masked.valid_mask]))
    else:
        assert len(masked.egg_ids) == pytest.approx(160, abs=20)
        assert bool(masked.valid_mask.all())
    unmasked = bc.mask_window(window, bc.Cell(kind), 0.0, np.random.SeedSequence(9))
    assert unmasked.egg_ids == spec.eggs and bool(unmasked.valid_mask.all())
    assert bc.ta.from_window(masked).roster_width == 200


def test_a_replicate_is_its_seed_s_and_its_baselines_do_not_see_the_magnitude() -> None:
    g = _geometry(6)
    cell = bc.Cell("family", "Orion")
    views = frozenset({"network"})
    a = bc.simulate(g, 0, cell, 0.3, 2, views=views, t_seconds=60)
    b = bc.simulate(g, 0, cell, 0.3, 2, views=views, t_seconds=60)
    c = bc.simulate(g, 0, cell, 0.9, 2, views=views, t_seconds=60)
    d = bc.simulate(g, 0, cell, 0.3, 3, views=views, t_seconds=60)
    assert np.array_equal(np.asarray(a.network_events), np.asarray(b.network_events))
    assert np.array_equal(np.asarray(a.network_baselines), np.asarray(c.network_baselines))
    assert not np.array_equal(np.asarray(a.network_events), np.asarray(c.network_events))
    assert not np.array_equal(np.asarray(a.network_baselines), np.asarray(d.network_baselines))


def test_the_shortcut_reads_what_a_full_section_6_9_4_run_reads() -> None:
    g = _geometry(3)
    data = bc.simulate(g, 0, bc.Cell("null"), 0.0, 0, views=frozenset({"artefacts"}), t_seconds=30)
    assert bc.artefact_free(data)
    full = bc.ta.run_timing_archive_test(data.artefact_events, data.artefact_baselines, seed=1)
    assert not full.rejected
    masked = bc.simulate(
        g, 0, bc.Cell("missing_cell"), 0.1, 0, views=frozenset({"artefacts"}), t_seconds=30
    )
    assert not bc.artefact_free(masked)
    # Silent eggs leave every cell valid; only the roster tells them apart.
    silent = bc.simulate(
        g, 0, bc.Cell("missing_outage"), 0.5, 0, views=frozenset({"artefacts"}), t_seconds=30
    )
    assert all(bool(w.valid_mask.all()) for w in silent.artefact_events)
    assert not bc.artefact_free(silent)


def test_a_battery_record_reads_its_verdicts_through_section_7_7(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(bc, "N_BOOT", 200)
    g = _geometry(40)
    data = bc.simulate(g, 0, bc.Cell("family", "Orion"), 0.3, 0, t_seconds=60)
    record = bc.evaluate(data, g, (0, 1, 0))
    assert set(record["device_family"]) == {
        "matched",
        "matched_corrected",
        "fixed",
        "fixed_corrected",
    }
    assert record["device_family_events"] == dict.fromkeys(
        ("PEAR_portable", "Mindsong", "Orion"), 40
    )
    # Thirds of 40 are under §6.9.3's minimum of 30; 12 units are under §6.9.2's 20.
    assert record["event_category"]["matched"] == "underpowered"
    assert record["population_density"] == "underpowered"
    assert record["timing_archive"] == "not_supported" and record["timing_p"] == 1.0
    verdicts = bc.BatteryVerdicts(
        bc._coordinate(record["device_family"]["matched"]),
        bc.Coordinate.UNDERPOWERED,
        bc.Coordinate.UNDERPOWERED,
        bc.Coordinate.NOT_SUPPORTED,
    )
    expected = bc.attribute(bc.BaseOutcome.STRONG_CONFIRMATION, verdicts)
    assert record["attribution"]["rule"] == expected.rule


def test_sizing_finds_the_root_of_a_known_median() -> None:
    k = 0.04  # median(m) = k·m², so the threshold's root is √(threshold / k)
    got = bc.size(lambda m: k * m * m, "family", threshold=1e-4, tolerance=0.01)
    assert got["status"] == "sized"
    assert got["magnitude"] == pytest.approx(math.sqrt(1e-4 / k), rel=0.01)
    capped = bc.size(lambda m: 1e-9 * m, "family", threshold=1e-4)
    assert capped["status"] == "unreachable"
    assert bc.size(lambda m: None, "family")["status"] == "unreadable"


def test_a_geometry_survives_its_json() -> None:
    g = _geometry(4)
    back = bc.geometry_from_json(bc.geometry_to_json(g))
    assert back == g


def test_the_tasks_cover_every_geometry_and_cell_in_blocks() -> None:
    plan = {"geometries": [{"name": "a"}, {"name": "b"}], "cells": ["null", "population"]}
    got = bc.tasks(plan, {"null": 250, "power": 100}, 100)
    # Null: 100, 100, 50 for each geometry; population: one block of 100.
    assert len(got) == 2 * (3 + 1)
    assert [t["last"] for t in got if t["geometry"] == "a" and t["cell"] == "null"] == [
        100,
        200,
        250,
    ]


def test_composition_counts_its_records_by_hand() -> None:
    def row(fam: str, cat: str, pop: str, mech: str | None) -> dict[str, Any]:
        return {
            "device_family": dict.fromkeys(("matched", "fixed"), fam),
            "event_category": dict.fromkeys(("matched", "fixed"), cat),
            "population_density": pop,
            "timing_archive": "not_supported",
            "attribution": {"mechanism": mech},
            "network_mmd2": 1.0,
            "cpu_seconds": 2.0,
        }

    rows = [
        row("consistent", "underpowered", "not_supported", "instrumental/hardware"),
        row("not_supported", "underpowered", "consistent", None),
        row("not_supported", "consistent", "consistent", None),
        {"replicate": 3, "skipped": "unreadable"},
    ]
    got = bc.compose({}, {}, {"g|null": rows})["g|null"]
    assert got["replicates"] == 3
    assert got["consistent"]["device_family"] == {"matched": 1 / 3, "fixed": 1 / 3}
    assert got["consistent"]["population_density"] == 2 / 3
    assert got["underpowered"]["event_category"] == 2 / 3
    assert got["mechanism_asserted"] == 1 / 3


@pytest.mark.parametrize("seed", [1, 2, 3])
@pytest.mark.parametrize("extra", [0.0, 0.03])
def test_the_fast_section_6_9_4_p_is_production_s(seed: int, extra: float) -> None:
    rng = np.random.default_rng(seed)

    def window(rate: float) -> Any:
        valid = rng.random((40, 8)) >= rate
        return bc.ta.ArtefactWindow(
            valid_mask=valid, out_of_bound=np.zeros_like(valid), roster_width=8
        )

    events = [window(0.02 + extra) for _ in range(15)]
    baselines = [window(0.02) for _ in range(45)]
    production = bc.ta.run_timing_archive_test(events, baselines, seed=seed)
    fast = bc.timing_joint_linear_p(events, baselines, seed=seed)
    assert abs(fast - production.joint_linear_p) <= 1.0 / (bc.B_TIMING + 1)
    if extra:
        assert production.rejected and fast < 0.05


def test_a_sizing_median_is_the_same_drawn_in_parallel() -> None:
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor

    g = _geometry(6)
    cell = bc.Cell("category", "diffuse_onset")
    # The geometry's own six events in thirds hold two of the category: enough for a statistic.
    serial = [bc.sizing_value(g, 0, cell, 0.2, r) for r in range(4)]
    with ProcessPoolExecutor(
        max_workers=2,
        mp_context=multiprocessing.get_context("fork"),
        initializer=bc._init_worker,
        initargs=(g, 0),
    ) as pool:
        parallel = list(pool.map(bc._worker_value, [(cell.name, 0.2, r) for r in range(4)]))
        median = bc.sizing_median(g, 0, cell, 0.2, 4, pool)
    assert parallel == serial
    assert median == bc.statistics.median(serial)


def test_the_task_table_reads_the_plan_s_counts_and_stays_below_the_sizing_draws() -> None:
    plan = {
        "geometries": [{"name": "a"}],
        "cells": ["null", "population"],
        "replicates": {"null": 3, "power": 2},
        "block": 2,
    }
    assert [(t["cell"], t["first"], t["last"]) for t in bc.tasks(plan)] == [
        ("null", 0, 2),
        ("null", 2, 3),
        ("population", 0, 2),
    ]
    with pytest.raises(ValueError):
        bc.tasks(plan | {"replicates": {"null": bc.SIZING_BASE, "power": 2}})


def test_an_event_an_arm_leaves_no_sub_path_is_left_out_as_admission_would() -> None:
    g = _geometry(20)
    # With every egg silent in most event windows, those windows have no complete sub-path.
    data = bc.simulate(g, 0, bc.Cell("missing_outage"), 0.95, 0, t_seconds=30)
    assert data.dropped and sorted(data.event_ids + data.dropped) == list(range(20))
    assert len(data.network_events) == len(data.event_ids)
    assert len(data.network_baselines) == bc.BASELINES_PER_EVENT * len(data.event_ids)
    assert bc.simulate(g, 0, bc.Cell("null"), 0.0, 0, t_seconds=30).dropped == []
