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
- **Provenance** (review round 10, I2): each record names the commit its start check gave, and a
  draw the end check finds moved writes nothing; the checks are the verdict drivers' own,
  stood in here as the period harness's tests stand them in.
"""

from __future__ import annotations

import hashlib
import importlib.util
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest

import gcpsig.alternatives.battery_eval as be
import gcpsig.alternatives.population_density as pd_
from gcpsig.alternatives.attribution import BatteryVerdicts, Coordinate, attribute
from gcpsig.alternatives.stratified import run_stratified_test
from gcpsig.registered import PROVISIONAL_MINIMUMS
from gcpsig.supervised.outcome import BaseOutcome

_PATH = Path(__file__).parents[2] / "scripts" / "study1_battery_calibration.py"


def _load() -> ModuleType:
    # One module object per process, whoever loads it first (as the ranges and lock-in tests do).
    # ``tests/controls/runners/test_polynomial_feature_harnesses.py`` imports this file's ``bc``, so
    # a loader that replaced the registered module left ``bc`` unregistered, and a fork pool, which
    # pickles ``bc._worker_value`` by name, refused it: the end mutation campaign ran the
    # controls/runners tests first and scored eight mutants killed by that PicklingError (2026-12-14).
    if "study1_battery_calibration" in sys.modules:
        return sys.modules["study1_battery_calibration"]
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


#: The commit the harness's start check names in these tests.
COMMIT = "c" * 40


def _at_a_commit(monkeypatch: pytest.MonkeyPatch, *, moved: bool = False) -> list[Path]:
    """The harness's start and end checks stood in: the tree clean at :data:`COMMIT` before a draw,
    and moved after it if ``moved``. Returns the drivers the start check was given."""
    started: list[Path] = []

    def start(driver: Path) -> str:
        started.append(driver)
        return COMMIT

    def end(commit: str, driver: Path) -> None:
        assert commit == COMMIT and driver == started[-1]
        if moved:
            raise RuntimeError("the tree moved during the draw")

    monkeypatch.setattr(bc, "start_state", start)
    monkeypatch.setattr(bc, "unmoved", end)
    return started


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
    verdicts = BatteryVerdicts(
        bc._coordinate(record["device_family"]["matched"]),
        Coordinate.UNDERPOWERED,
        Coordinate.UNDERPOWERED,
        Coordinate.NOT_SUPPORTED,
    )
    expected = attribute(BaseOutcome.STRONG_CONFIRMATION, verdicts)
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


# ---------------------------------------------------------------------------
# The follow-up (the owner's decisions of 2026-11-21)
# ---------------------------------------------------------------------------

#: The base run's cells in its plan's order (results/study1_battery_calibration_2026-11-20/
#: plan.json): each one's place is its seed coordinate, which the follow-up must not move.
BASE_CELLS = (
    "null",
    "family:PEAR_portable",
    "family:Mindsong",
    "family:Orion",
    "population",
    "category:diffuse_onset",
    "missing_cell",
    "missing_outage",
)


def test_a_scaled_cell_s_name_reads_back_and_names_its_base() -> None:
    curve = bc.Cell("family", "Orion", multiple=1.25)
    null = bc.Cell("missing_null_outage", rate=0.05)
    assert curve.name == "family:Orion~x1.25" and null.name == "missing_null_outage~r0.05"
    assert bc.Cell.parse(curve.name) == curve and bc.Cell.parse(null.name) == null
    assert curve.base == bc.Cell("family", "Orion") and null.base == bc.Cell("missing_null_outage")
    assert bc.Cell.parse("category:diffuse_onset") == bc.Cell("category", "diffuse_onset")


def test_no_base_cell_s_seed_slot_moved_and_a_curve_point_takes_its_base_s() -> None:
    assert [bc.cell_slot(bc.Cell.parse(c)) for c in BASE_CELLS] == list(range(8))
    assert bc.cell_slot(bc.Cell("family", "Orion", multiple=3.0)) == 3
    assert bc.cell_slot(bc.Cell("category", "diffuse_onset", multiple=6.0)) == 5
    assert bc.cell_slot(bc.Cell("missing_null_cell", rate=0.2)) == 8
    assert bc.cell_slot(bc.Cell("missing_null_outage", rate=0.01)) == 9


def test_a_magnitude_is_the_base_s_sizing_times_its_multiple_or_a_null_s_rate() -> None:
    sized = {"g|family:Orion": {"magnitude": 0.012, "status": "sized"}}
    assert bc.cell_magnitude(sized, "g", bc.Cell("family", "Orion", multiple=2.5)) == (
        pytest.approx(0.03),
        "sized",
    )
    assert bc.cell_magnitude(sized, "g", bc.Cell("family", "Orion")) == (0.012, "sized")
    assert bc.cell_magnitude(sized, "g", bc.Cell("missing_null_cell", rate=0.05)) == (0.05, "fixed")
    assert bc.cell_magnitude(sized, "g", bc.Cell("family", "Mindsong", multiple=2.0))[1] == "null"


@pytest.mark.parametrize("kind", ["missing_null_cell", "missing_null_outage"])
def test_a_missing_data_null_masks_events_and_baselines_alike(kind: str) -> None:
    g = _geometry(6)
    views = frozenset({"artefacts"})
    data = bc.simulate(g, 0, bc.Cell(kind, rate=0.2), 0.2, 0, views=views, t_seconds=60)
    if kind == "missing_null_cell":
        for windows in (data.artefact_events, data.artefact_baselines):
            missing = 1.0 - float(np.mean([w.valid_mask.mean() for w in windows]))
            assert missing == pytest.approx(0.2, abs=0.03)
    else:
        for windows in (data.artefact_events, data.artefact_baselines):
            kept = np.mean([w.valid_mask.shape[1] / w.roster_width for w in windows])
            assert kept == pytest.approx(0.8, abs=0.06)
    # §6.9.4's own arm, at the same rate, leaves the baselines whole.
    arm = "missing_cell" if kind == "missing_null_cell" else "missing_outage"
    own = bc.simulate(g, 0, bc.Cell(arm), 0.2, 0, views=views, t_seconds=60)
    assert all(
        bool(w.valid_mask.all()) and w.valid_mask.shape[1] == w.roster_width
        for w in own.artefact_baselines
    )


def test_a_window_a_missing_data_null_leaves_no_sub_path_is_left_out_and_counted() -> None:
    g = _geometry(3)
    views = frozenset({"artefacts"})
    gone = bc.simulate(
        g, 0, bc.Cell("missing_null_outage", rate=1.0), 1.0, 0, views=views, t_seconds=30
    )
    # Every egg silent everywhere: ten baselines an event go, and then the events.
    assert gone.baselines_dropped == 3 * bc.BASELINES_PER_EVENT and len(gone.dropped) == 3
    kept = bc.simulate(
        g, 0, bc.Cell("missing_null_outage", rate=0.0), 0.0, 0, views=views, t_seconds=30
    )
    assert kept.baselines_dropped == 0 and kept.dropped == []
    assert len(kept.artefact_baselines) == 3 * bc.BASELINES_PER_EVENT


def test_a_stratum_s_own_test_a_is_the_reference_permutation_test() -> None:
    from gcpsig.mmd import linear_mmd_squared, permutation_test
    from gcpsig.paths.features import phi_weight

    g = _geometry(8)
    data = bc.simulate(
        g, 0, bc.Cell("family", "Orion"), 0.5, 0, views=frozenset({"families"}), t_seconds=60
    )
    stratum = next(s for s in bc.family_strata(data) if s.name == "Orion")
    got = bc.target_test_a(stratum, seed=17, B=99)
    ref = permutation_test(
        phi_weight(stratum.events, c=bc.C_PHI, depth=bc.DEPTH),
        phi_weight(stratum.baselines, c=bc.C_PHI, depth=bc.DEPTH),
        linear_mmd_squared,
        B=99,
        seed=17,
    )
    assert got["p"] == pytest.approx(ref.p_value, abs=1e-12)
    assert got["mmd2"] == pytest.approx(
        bc.stratum_mmd2(stratum, depth=bc.DEPTH, c_phi=bc.C_PHI), rel=1e-9
    )


def _toy_plan(n_events: int) -> dict[str, Any]:
    return {"geometries": [bc.geometry_to_json(_geometry(n_events))], "cells": []}


def test_a_curve_point_through_run_block_is_its_base_cell_at_the_multiple(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(bc, "N_BOOT", 100)
    monkeypatch.setattr(bc, "TARGET_B", 49)
    plan = _toy_plan(4)
    sized = {"toy|family:Orion": {"magnitude": 0.3, "status": "sized"}}

    def task(cell: str) -> dict[str, Any]:
        return {"geometry": "toy", "cell": cell, "first": 0, "last": 1}

    doubled = bc.run_block(plan, sized, task("family:Orion~x2"))[0]
    base = bc.run_block(plan, sized, task("family:Orion"))[0]
    once = bc.run_block(plan, sized, task("family:Orion~x1"))[0]
    # The oracle: the base cell drawn directly at twice its sized magnitude, 0.3 · 2.
    g = bc.geometry_from_json(plan["geometries"][0])
    direct = bc.evaluate(bc.simulate(g, 0, bc.Cell("family", "Orion"), 0.6, 0), g, (0, 3, 0))
    assert doubled["network_mmd2"] == direct["network_mmd2"]
    assert doubled["device_family_mmd2"] == direct["device_family_mmd2"]
    # ×1 is the base cell's record on every key the base carries, but the time; and only a
    # curve point carries its stratum's own Test A, of the stratum it injects.
    assert all(once[k] == base[k] for k in base if k != "cpu_seconds")
    assert "target" not in base and once["target"]["stratum"] == "Orion"
    orion = next(
        s
        for s in bc.family_strata(bc.simulate(g, 0, bc.Cell("family", "Orion"), 0.3, 0))
        if s.name == "Orion"
    )
    assert once["target"]["mmd2"] == pytest.approx(
        bc.stratum_mmd2(orion, depth=bc.DEPTH, c_phi=bc.C_PHI), rel=1e-9
    )
    assert [q[:2] for q in once["device_family_pairs"]] == [
        ["PEAR_portable", "Mindsong"],
        ["PEAR_portable", "Orion"],
        ["Mindsong", "Orion"],
    ]


def test_the_tasks_read_a_follow_up_plan_s_counts_and_geometries() -> None:
    plan = {
        "geometries": [{"name": "a"}, {"name": "b"}, {"name": "c"}],
        "cells": ["family:Orion~x2", "missing_null_cell~r0.05"],
        "replicates": {"null": 2000, "power": 500},
        "replicates_by_cell": {"family:Orion~x2": 25, "missing_null_cell~r0.05": 10},
        "task_geometries": ["b"],
        "block": 10,
    }
    got = bc.tasks(plan)
    assert {t["geometry"] for t in got} == {"b"}
    assert [(t["first"], t["last"]) for t in got if t["cell"] == "family:Orion~x2"] == [
        (0, 10),
        (10, 20),
        (20, 25),
    ]
    assert [(t["first"], t["last"]) for t in got if t["cell"] == "missing_null_cell~r0.05"] == [
        (0, 10)
    ]


def test_the_follow_up_plan_keeps_the_base_geometries_whole() -> None:
    base = {
        "geometries": [{"name": "tuning"}, {"name": "main_upper"}, {"name": "main_thinned"}],
        "cells": list(BASE_CELLS),
        "replicates": {"null": 2000, "power": 500},
        "block": 10,
    }
    plan = bc.build_followup_plan(base, "abc")
    assert plan["geometries"] == base["geometries"] and plan["task_geometries"] == ["main_thinned"]
    # Four curve bases at eight multiples, and two arms at three rates.
    assert len(plan["cells"]) == 4 * 8 + 2 * 3
    assert plan["replicates_by_cell"]["category:diffuse_onset~x6"] == 300
    assert plan["replicates_by_cell"]["missing_null_outage~r0.2"] == 1000
    assert plan["followup"]["base_plan_sha256"] == "abc"


def test_the_crossing_follows_the_rho_star_rule() -> None:
    # (2, 0.6) to (4, 0.9): 0.8 lies two thirds of the way in log₁₀, at 2 · 2^(2/3).
    assert bc.crossing([(1.0, 0.2), (2.0, 0.6), (4.0, 0.9)]) == pytest.approx(2.0 * 2.0 ** (2 / 3))
    assert bc.crossing([(1.0, 0.85), (2.0, 0.95)]) == 1.0
    assert bc.crossing([(1.0, 0.1), (2.0, 0.5)]) is None


def _row(test: str, verdict: str, stratum: str, mmd2: float, p: float | None) -> dict[str, Any]:
    other = "Mindsong" if test == "device_family" else "scheduled_low_broadcast"
    return {
        test: {"matched": verdict, "fixed": verdict},
        f"{test}_mmd2": {stratum: mmd2},
        f"{test}_pairs": [[stratum, other, mmd2, [mmd2 - 1e-4, mmd2 + 1e-4], "ok"]],
        "target": {"stratum": stratum, "p": p, "mmd2": mmd2},
    }


def test_the_follow_up_composition_counts_its_records_by_hand() -> None:
    t = bc.THRESHOLD
    hit = [_row("device_family", "consistent", "Orion", 2 * t, 0.01) for _ in range(3)]
    # p = 0.07 is a miss at §6.1's α of 0.05 and would be a hit at 0.10.
    miss = [_row("device_family", "not_supported", "Orion", 4 * t, 0.07)]
    records = {
        "main_thinned|family:Orion~x1": miss * 3 + hit,  # power 3/6, own Test A 3/6
        "main_thinned|family:Orion~x2": hit * 3,  # power 1
    }
    null_rows = [
        {
            "timing_archive": "consistent" if i < 3 else "not_supported",
            "attribution": {"mechanism": "archive handling" if i < 2 else None},
            "device_family": {"matched": "not_supported"},
            "event_category": {"matched": "underpowered"},
            "population_density": "consistent" if i == 0 else "not_supported",
            "events_dropped": 1,
            "baselines_dropped": 2,
        }
        for i in range(20)
    ]
    records["main_thinned|missing_null_cell~r0.05"] = null_rows
    got = bc.compose_followup(records)
    orion = got["curves"]["family:Orion"]
    assert [p["power"]["rate"] for p in orion["points"]] == [0.5, 1.0]
    assert orion["points"][0]["own_test_a_power"]["rate"] == 0.5
    # Medians by hand: statistics 4t, 4t, 4t, 2t, 2t, 2t → 3t; half-widths all 1e-4.
    assert orion["points"][0]["median_statistic_over_threshold"] == pytest.approx(3.0)
    assert orion["points"][0]["median_half_width_over_threshold"] == pytest.approx(1e-4 / t)
    # 0.5 at ×1 to 1.0 at ×2: 0.8 at 10^(0.6 · log₁₀ 2) = 2^0.6.
    assert orion["k80"] == pytest.approx(2.0**0.6) and orion["monotone"]
    assert (
        "category:diffuse_onset" in got["curves"]
        and got["curves"]["category:diffuse_onset"]["points"] == []
    )
    null = got["null_missing"]["missing_null_cell~r0.05"]
    # P(X ≥ 3) for X ~ Binomial(20, 0.05), by hand.
    tail = 1.0 - sum(math.comb(20, j) * 0.05**j * 0.95 ** (20 - j) for j in range(3))
    assert null["timing_archive"]["count"] == 3 and null["upper_tail"] == pytest.approx(tail)
    assert null["level_held"] == (tail >= 0.01)
    assert null["joint_false_positive"]["rate"] == 0.1 and null["joint_fp_held"]
    assert null["mechanisms"] == {"archive handling": 2}
    assert null["consistent"]["population_density"] == 0.05
    assert (null["events_dropped"], null["baselines_dropped"]) == (20, 40)


def test_the_common_draws_check_flags_a_replicate_that_differs_but_not_its_time() -> None:
    base = {
        "main_thinned|family:Orion": [
            {"replicate": r, "x": r, "cpu_seconds": 1.0} for r in range(3)
        ]
    }
    same = [{"replicate": r, "x": r, "cpu_seconds": 9.0, "target": {}} for r in range(3)]
    got = bc.crn_check({"main_thinned|family:Orion~x1": same}, base)
    assert got["family:Orion"] == {"compared": 3, "differ": [], "held": True}
    same[1]["x"] = 7
    got = bc.crn_check({"main_thinned|family:Orion~x1": same}, base)
    assert got["family:Orion"]["differ"] == [1] and not got["family:Orion"]["held"]
    # A base with nothing to compare does not hold.
    assert not got["family:Mindsong"]["held"]


def test_an_event_a_missing_data_null_leaves_no_baseline_is_left_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Silence every baseline wholly and leave each event whole: the event keeps its sub-paths,
    # so only the want of a baseline can leave it out. Each window's missingness is drawn by
    # _missing, the event's first and then its ten baselines' (the design runs' model).
    calls = iter(range(10**6))

    def baselines_only(
        seq: Any, shape: Any, cell: Any, magnitude: float, arm: bool, model: Any
    ) -> Any:
        if next(calls) % (1 + bc.BASELINES_PER_EVENT) == 0:
            return None
        return np.ones(shape[1], dtype=bool), np.zeros(shape, dtype=bool)

    monkeypatch.setattr(bc, "_missing", baselines_only)
    g = _geometry(2)
    data = bc.simulate(
        g,
        0,
        bc.Cell("missing_null_outage", rate=0.5),
        0.5,
        0,
        views=frozenset({"artefacts"}),
        t_seconds=30,
    )
    assert data.baselines_dropped == 2 * bc.BASELINES_PER_EVENT
    assert data.dropped == [0, 1] and data.event_ids == []


# ---------------------------------------------------------------------------
# The headline sizing (amendment 2026-11-22, first entry)
# ---------------------------------------------------------------------------


def test_a_plan_s_sizing_rule_is_the_stratum_s_unless_it_names_one() -> None:
    # The 2026-11-20 plan names none, and must size as it ran.
    assert bc.sizing_rule({}) == "stratum"
    assert bc.sizing_rule({"sizing": "headline"}) == "headline"
    with pytest.raises(ValueError):
        bc.sizing_rule({"sizing": "network"})


def test_the_headline_rule_sizes_a_family_on_the_network_s_statistic() -> None:
    g = _geometry(6)
    cell = bc.Cell("family", "Orion")
    # The oracle: the network stratum's statistic on the sizing replicate drawn directly.
    drawn = bc.simulate(g, 0, cell, 0.4, bc.SIZING_BASE + 1, views=frozenset({"network"}))
    network = bc.stratum_mmd2(bc.network_stratum(drawn), depth=bc.DEPTH, c_phi=bc.C_PHI)
    assert bc.sizing_value(g, 0, cell, 0.4, 1, "headline") == network
    # The stratum rule is the family's own, and differs.
    fam = bc.simulate(g, 0, cell, 0.4, bc.SIZING_BASE + 1, views=frozenset({"families"}))
    own = bc.stratum_mmd2(
        next(s for s in bc.family_strata(fam) if s.name == "Orion"), depth=bc.DEPTH, c_phi=bc.C_PHI
    )
    assert bc.sizing_value(g, 0, cell, 0.4, 1) == own != network


def test_the_headline_rule_reaches_the_workers_of_a_parallel_search() -> None:
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor

    g = _geometry(6)
    cell = bc.Cell("family", "Orion")
    serial = [bc.sizing_value(g, 0, cell, 0.4, r, "headline") for r in range(3)]
    with ProcessPoolExecutor(
        max_workers=2,
        mp_context=multiprocessing.get_context("fork"),
        initializer=bc._init_worker,
        initargs=(g, 0, "headline"),
    ) as pool:
        median = bc.sizing_median(g, 0, cell, 0.4, 3, pool, "headline")
    assert median == bc.statistics.median(serial)
    # Through the search's own entry point, a pool's search is the serial one.
    rule = "headline"
    assert (
        bc.size_cell(g, 0, cell, 3, 2, rule)["path"][0]
        == bc.size_cell(g, 0, cell, 3, 1, rule)["path"][0]
    )


def test_the_resize_plan_runs_the_four_cells_on_both_main_geometries_by_the_headline() -> None:
    base = {
        "geometries": [{"name": "tuning"}, {"name": "main_upper"}, {"name": "main_thinned"}],
        "cells": list(BASE_CELLS),
        "replicates": {"null": 2000, "power": 500},
        "block": 10,
    }
    plan = bc.build_resize_plan(base, "abc")
    assert plan["geometries"] == base["geometries"] and plan["sizing"] == "headline"
    assert plan["cells"] == [
        "family:PEAR_portable",
        "family:Mindsong",
        "family:Orion",
        "category:diffuse_onset",
    ]
    got = bc.tasks(plan)
    assert {t["geometry"] for t in got} == {"main_thinned", "main_upper"}
    assert len(got) == 2 * 4 * 50  # 500 replicates a cell in blocks of 10


def test_the_nulls_plan_extends_only_the_nulls_on_the_same_seeds() -> None:
    base = {
        "geometries": [{"name": "tuning"}, {"name": "main_upper"}, {"name": "main_thinned"}],
        "cells": list(BASE_CELLS),
        "replicates": {"null": 2000, "power": 500},
        "block": 10,
    }
    plan = bc.build_followup_plan(base, "abc", part="nulls", null_replicates=2000)
    assert all(bc.Cell.parse(c).rate is not None for c in plan["cells"]) and len(plan["cells"]) == 6
    got = bc.tasks(plan)
    assert len(got) == 6 * 200 and {t["geometry"] for t in got} == {"main_thinned"}
    # The follow-up's own 1,000 are the first half, under the same names, so its task files skip.
    first = bc.tasks(bc.build_followup_plan(base, "abc"))
    names = {(t["cell"], t["first"]) for t in first if bc.Cell.parse(t["cell"]).rate is not None}
    assert names < {(t["cell"], t["first"]) for t in got}
    curve = bc.build_followup_plan(base, "abc", part="curve")
    assert all(bc.Cell.parse(c).multiple is not None for c in curve["cells"])
    with pytest.raises(ValueError):
        bc.build_followup_plan(base, "abc", part="some")


def test_the_replication_plan_holds_the_outage_nulls_only_at_4000() -> None:
    base = {
        "geometries": [{"name": "tuning"}, {"name": "main_upper"}, {"name": "main_thinned"}],
        "cells": list(BASE_CELLS),
        "replicates": {"null": 2000, "power": 500},
        "block": 10,
    }
    plan = bc.build_followup_plan(
        base, "abc", part="nulls", null_replicates=4000, null_kinds=("missing_null_outage",)
    )
    assert plan["cells"] == [
        "missing_null_outage~r0.01",
        "missing_null_outage~r0.05",
        "missing_null_outage~r0.2",
    ]
    got = bc.tasks(plan)
    assert len(got) == 3 * 400 and max(t["last"] for t in got) == 4000
    # The fresh half starts where the 2,000 recorded stop, under the same task names.
    assert sum(t["first"] >= 2000 for t in got) == 3 * 200
    with pytest.raises(ValueError):
        bc.build_followup_plan(base, "abc", part="nulls", null_kinds=("missing_cell",))


class TestTheLevelsAndMinimums:
    """Amendment 2026-11-30 (second entry): a record reads every primary test at α and at §7.7's
    α/4, and runs at the minimums a ladder step gives. Oracles: production's tests at 0.0125 on the
    same replicate's strata; the provisional minimums from registered.yaml's table."""

    def _record(
        self, monkeypatch: pytest.MonkeyPatch, **kw: Any
    ) -> tuple[Any, Any, dict[str, Any]]:
        monkeypatch.setattr(bc, "N_BOOT", 200)
        g = _geometry(40)
        data = bc.simulate(g, 0, bc.Cell("family", "Orion"), 0.3, 0, t_seconds=60)
        return g, data, bc.evaluate(data, g, (0, 1, 0), **kw)

    def test_the_levels_are_alpha_and_its_quarter(self) -> None:
        assert bc.LEVELS == (0.05, 0.0125)

    def test_at_alpha_the_levels_are_the_record_s_own_verdicts(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _, _, record = self._record(monkeypatch)
        assert record["levels"]["0.05"] == {
            "device_family": record["device_family"]["matched"],
            "population_density": record["population_density"],
            "event_category": record["event_category"]["matched"],
            "timing_archive": record["timing_archive"],
        }
        assert record["minimums"] == dict(PROVISIONAL_MINIMUMS)

    def test_at_the_fallback_level_each_test_is_production_s_at_0_0125(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        g, data, record = self._record(monkeypatch)
        boot = int(bc._seed(0, 1, 0, 1).generate_state(1)[0])
        want = run_stratified_test(
            bc.family_strata(data),
            data.event_ids,
            control_id="§6.9.1",
            depth=bc.DEPTH,
            c_phi=bc.C_PHI,
            seed=boot,
            n_boot=200,
            alpha=0.0125,
        )
        assert record["levels"]["0.0125"]["device_family"] == want.verdict
        effects, _ = pd_.site_effects_from_squares(data.squares, g.site_of())
        population = pd_.run_population_density_test(effects, g.log_population, alpha=0.0125)
        assert record["levels"]["0.0125"]["population_density"] == population.verdict
        assert record["levels"]["0.0125"]["timing_archive"] == "not_supported"

    def test_raised_minimums_reach_the_tests(self, monkeypatch: pytest.MonkeyPatch) -> None:
        raised = {**PROVISIONAL_MINIMUMS, "events_per_family": 41}
        _, _, record = self._record(monkeypatch, minimums=raised)
        # Every family holds 40 events: at 41 each is under the minimum, at both levels.
        assert record["device_family"]["matched"] == "underpowered"
        assert record["levels"]["0.0125"]["device_family"] == "underpowered"
        assert record["minimums"] == raised

    def test_a_task_s_minimums_reach_the_draw_and_the_record(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(bc, "N_BOOT", 100)
        seen: list[int] = []
        real = bc.simulate

        def spy(*a: Any, **kw: Any) -> Any:
            seen.append(kw["min_family_eggs"])
            return real(*a, **kw)

        monkeypatch.setattr(bc, "simulate", spy)
        raised = {**PROVISIONAL_MINIMUMS, "eggs_per_family_per_event": 5}
        task = {"geometry": "toy", "cell": "null", "first": 0, "last": 1, "minimums": raised}
        record = bc.run_block(_toy_plan(4), {}, task)[0]
        assert seen == [5] and record["minimums"] == raised


class TestTheLevelsAtTheCallSite:
    """The tests stood in by verdicts tagged with the level and minimum they were called at, and a
    timing p of 0.03 between the levels: the small geometries read the same verdict at both levels,
    so only this tells which level each record field was read at."""

    def test_each_level_s_verdict_is_read_at_that_level(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from types import SimpleNamespace

        def stratified(*a: Any, **kw: Any) -> Any:
            verdict = f"a{kw.get('alpha', 0.05)}e{kw['min_events']}"
            return SimpleNamespace(
                verdict=verdict,
                mmd2={},
                mmd2_interval={},
                unreadable={},
                contributing_events={},
                pairs=(),
            )

        def population(*a: Any, **kw: Any) -> Any:
            verdict = f"a{kw.get('alpha', 0.05)}e{kw['min_events']}g{kw['min_eggs']}"
            # No slope, so no residual (§7.7's, amendment 2026-12-06, fifth entry), and nothing
            # at another radius or left out (round 8, K3: the record keeps both).
            return SimpleNamespace(
                verdict=verdict,
                slope=None,
                contributing_eggs=(),
                residual=None,
                radius_km=100.0,
                robustness={},
                excluded_eggs={},
                regressor=(),
                delta=(),
            )

        monkeypatch.setattr(bc, "N_BOOT", 50)
        monkeypatch.setattr(be, "run_stratified_test", stratified)
        monkeypatch.setattr(pd_, "run_population_density_test", population)
        monkeypatch.setattr(be, "artefact_free", lambda data: False)
        monkeypatch.setattr(bc, "timing_joint_linear_p", lambda *a, **kw: 0.03)
        monkeypatch.setattr(be, "coordinate", lambda v: Coordinate.NOT_SUPPORTED)
        g = _geometry(40)
        data = bc.simulate(g, 0, bc.Cell("null"), 0.0, 0, t_seconds=60)
        mins = {
            **PROVISIONAL_MINIMUMS,
            "events_per_family": 31,
            "events_per_category": 32,
            "events_per_egg": 33,
            "contributing_eggs": 21,
        }
        record = bc.evaluate(data, g, (0, 1, 0), minimums=mins)
        assert record["levels"]["0.05"] == {
            "device_family": "a0.05e31",
            "population_density": "a0.05e33g21",
            "event_category": "a0.05e32",
            "timing_archive": "consistent",
        }
        assert record["levels"]["0.0125"] == {
            "device_family": "a0.0125e31",
            "population_density": "a0.0125e33g21",
            "event_category": "a0.0125e32",
            "timing_archive": "not_supported",
        }


class TestAStepRunsAtItsPlansValues:
    """§9.4's lock-in run reads c and §9.2's threshold from its plan, not the module's provisional
    constants (scripts/study1_battery_lockin.py). Oracles: production's statistic at the plan's c
    on the same replicate; the closed-form root √(threshold / k); and a record written through
    ``main``'s task step, the real entry point."""

    @pytest.fixture(autouse=True)
    def _restore(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(bc, "RUN", dict(bc.RUN))
        monkeypatch.setattr(bc, "N_BOOT", 200)

    def test_a_plan_without_values_runs_at_the_constants(self) -> None:
        bc.configure({})
        assert bc.RUN == {"c_phi": bc.C_PHI, "threshold": bc.THRESHOLD, "seed": bc.SEED}

    def test_every_draw_is_spread_from_the_plan_s_seed(self) -> None:
        from gcpsig.config import RNG_SEED

        g = _geometry(4)
        bc.configure({"seed": RNG_SEED})
        assert bc._seed(1, 2).entropy == [RNG_SEED, 1, 2]
        lock = bc.simulate(g, 0, bc.Cell("null"), 0.0, 0, t_seconds=60)
        bc.configure({})
        design = bc.simulate(g, 0, bc.Cell("null"), 0.0, 0, t_seconds=60)
        assert not np.array_equal(lock.network_events[0], design.network_events[0])

    def test_the_network_statistic_is_production_s_at_the_plan_s_c(self) -> None:
        from gcpsig.alternatives.stratified import stratum_mmd2

        g = _geometry(40)
        data = bc.simulate(g, 0, bc.Cell("family", "Orion"), 0.3, 0, t_seconds=60)
        bc.configure({"c_phi": 2.0, "threshold": 1e-3})
        got = bc.evaluate(data, g, (0, 1, 0))["network_mmd2"]
        want = stratum_mmd2(bc.network_stratum(data), depth=bc.DEPTH, c_phi=2.0)
        at_provisional = stratum_mmd2(bc.network_stratum(data), depth=bc.DEPTH, c_phi=bc.C_PHI)
        assert got == want and want != at_provisional

    def test_the_sizing_statistic_is_production_s_at_the_plan_s_c(self) -> None:
        from gcpsig.alternatives.stratified import stratum_mmd2

        g = _geometry(40)
        data = bc.simulate(g, 0, bc.Cell("family", "Orion"), 0.3, 0, t_seconds=60)
        bc.configure({"c_phi": 2.0})
        cell = bc.Cell("family", "Orion")
        headline = bc.target_statistic(data, g, cell, "headline")
        stratum = next(s for s in bc.family_strata(data) if s.name == "Orion")
        own = bc.target_statistic(data, g, cell, "stratum")
        assert headline == stratum_mmd2(bc.network_stratum(data), depth=bc.DEPTH, c_phi=2.0)
        assert own == stratum_mmd2(stratum, depth=bc.DEPTH, c_phi=2.0)
        assert own != stratum_mmd2(stratum, depth=bc.DEPTH, c_phi=bc.C_PHI)

    def test_a_stratum_s_own_test_a_reads_the_plan_s_c(self) -> None:
        from gcpsig.alternatives.stratified import stratum_mmd2

        g = _geometry(40)
        data = bc.simulate(g, 0, bc.Cell("family", "Orion"), 0.3, 0, t_seconds=60)
        stratum = next(s for s in bc.family_strata(data) if s.name == "Orion")
        bc.configure({"c_phi": 2.0})
        got = bc.target_test_a(stratum, 3, 99)
        assert got["mmd2"] == pytest.approx(
            stratum_mmd2(stratum, depth=bc.DEPTH, c_phi=2.0), rel=1e-12
        )
        assert got["mmd2"] != pytest.approx(
            stratum_mmd2(stratum, depth=bc.DEPTH, c_phi=bc.C_PHI), rel=1e-6
        )

    def test_sizing_seeks_the_plan_s_threshold(self) -> None:
        k = 0.04
        bc.configure({"c_phi": 0.5, "threshold": 4e-4})
        got = bc.size(lambda m: k * m * m, "family", tolerance=0.01)
        assert got["magnitude"] == pytest.approx(math.sqrt(4e-4 / k), rel=0.01)

    def test_main_s_task_step_runs_at_the_plan_s_c_and_its_records_say_so(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import json

        g = _geometry(40)
        plan = {
            "geometries": [bc.geometry_to_json(g)],
            "cells": ["null"],
            "replicates": {"null": 1, "power": 1},
            "block": 1,
            "c_phi": 2.0,
            "threshold": 1e-3,
        }
        (tmp_path / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
        (tmp_path / "sized").mkdir()
        seen: list[float] = []
        real = bc.stratum_mmd2

        def recording(stratum: Any, *, depth: int, c_phi: float) -> float:
            seen.append(c_phi)
            return float(real(stratum, depth=depth, c_phi=c_phi))

        monkeypatch.setattr(be, "stratum_mmd2", recording)
        started = _at_a_commit(monkeypatch)
        argv = ["x", "task", "--plan", str(tmp_path / "plan.json"), "--sized"]
        monkeypatch.setattr(
            sys,
            "argv",
            [*argv, str(tmp_path / "sized"), "--index", "0", "--out", str(tmp_path / "rec")],
        )
        bc.main()
        (record,) = json.loads(next((tmp_path / "rec").glob("*.json")).read_text("utf-8"))
        assert record["c_phi"] == 2.0 and seen and set(seen) == {2.0}
        # Round 10, I2: the record names the commit the start check gave on this script.
        assert record["commit"] == COMMIT
        assert [path.resolve() for path in started] == [_PATH.resolve()]


#: A ladder step's minimums: every provisional one raised a step (amendment 2026-11-30, second entry).
_RAISED: dict[str, int] = {
    "eggs_per_family_per_event": 5,
    "events_per_family": 40,
    "events_per_egg": 40,
    "contributing_eggs": 25,
    "events_per_category": 40,
}


class TestALadderStepPlanRunsAtItsMinimums:
    """Amendment 2026-11-30 (second entry): a ladder step re-reads the same replicates at raised
    minimums. A plan naming minimums hands them to every task, and each record says what it ran
    at; a plan without them hands none, as the design runs ran."""

    def test_a_plan_without_minimums_gives_its_tasks_none(self) -> None:
        plan = {
            "geometries": [{"name": "a"}],
            "cells": ["null"],
            "replicates": {"null": 2, "power": 2},
            "block": 1,
        }
        assert all("minimums" not in t for t in bc.tasks(plan))

    def test_a_ladder_plan_s_tasks_run_at_its_minimums_through_main(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import json

        monkeypatch.setattr(bc, "RUN", dict(bc.RUN))
        monkeypatch.setattr(bc, "N_BOOT", 200)
        g = _geometry(40)
        plan = {
            "geometries": [bc.geometry_to_json(g)],
            "cells": ["null"],
            "replicates": {"null": 1, "power": 1},
            "block": 1,
            "minimums": _RAISED,
        }
        assert [t["minimums"] for t in bc.tasks(plan)] == [_RAISED]
        (tmp_path / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
        (tmp_path / "sized").mkdir()
        argv = ["x", "task", "--plan", str(tmp_path / "plan.json"), "--sized"]
        argv += [str(tmp_path / "sized"), "--index", "0", "--out", str(tmp_path / "rec")]
        monkeypatch.setattr(sys, "argv", argv)
        _at_a_commit(monkeypatch)
        bc.main()
        (record,) = json.loads(next((tmp_path / "rec").glob("*.json")).read_text("utf-8"))
        assert record["minimums"] == _RAISED


class TestACellPerCategory:
    """Amendment 2026-12-04: each of §6.9.3's categories is a power cell of its own. The two the
    design runs did not have take seed slots after every cell they did, so no design-run draw
    moves; oracle, each existing cell's slot as the list stood before."""

    def test_no_existing_cell_s_seed_slot_moves(self) -> None:
        before = [*(c.name for c in bc.cells()), *bc.NULL_MISSING_KINDS]
        for cell in bc.cells():
            assert bc.cell_slot(cell) == before.index(cell.name)
        for kind in bc.NULL_MISSING_KINDS:
            assert bc.cell_slot(bc.Cell(kind, rate=0.05)) == before.index(kind)

    def test_the_other_categories_take_the_next_slots(self) -> None:
        from gcpsig.alternatives import event_category as ec

        others = [c for c in ec.CATEGORIES if c != "diffuse_onset"]
        assert [c.stratum for c in bc.EXTRA_CATEGORY_CELLS] == others
        n = len(bc.cells()) + len(bc.NULL_MISSING_KINDS)
        assert [bc.cell_slot(c) for c in bc.EXTRA_CATEGORY_CELLS] == [n, n + 1]

    def test_a_plan_s_other_category_cell_runs_through_main(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import json

        monkeypatch.setattr(bc, "RUN", dict(bc.RUN))
        monkeypatch.setattr(bc, "N_BOOT", 200)
        g = _geometry(40)
        cell = bc.EXTRA_CATEGORY_CELLS[0]
        plan = {
            "geometries": [bc.geometry_to_json(g)],
            "cells": [cell.name],
            "replicates": {"null": 1, "power": 1},
            "block": 1,
        }
        sized = tmp_path / "sized"
        sized.mkdir()
        (sized / f"toy__{cell.name.replace(':', '-')}.json").write_text(
            json.dumps({"geometry": "toy", "cell": cell.name, "status": "sized", "magnitude": 0.1}),
            encoding="utf-8",
        )
        (tmp_path / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
        argv = ["x", "task", "--plan", str(tmp_path / "plan.json"), "--sized", str(sized)]
        monkeypatch.setattr(sys, "argv", [*argv, "--index", "0", "--out", str(tmp_path / "rec")])
        _at_a_commit(monkeypatch)
        bc.main()
        (record,) = json.loads(next((tmp_path / "rec").glob("*.json")).read_text("utf-8"))
        assert record["replicate"] == 0 and "skipped" not in record


class TestEachDrawNamesItsCommit:
    """Review round 10, I2. Oracle: the Lock-in clause ties a lock-in verdict to R by the code it
    ran; §9.4's replicates are drawn by this harness in processes of their own, so each record
    must name the commit it was drawn at, as the period harness's do, and a draw during which the
    code moved must leave nothing behind. Until 2026-12-09 this harness's records named no commit
    and it ran on any tree."""

    @staticmethod
    def _task(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        import json

        monkeypatch.setattr(bc, "RUN", dict(bc.RUN))
        monkeypatch.setattr(bc, "N_BOOT", 200)
        plan = {
            "geometries": [bc.geometry_to_json(_geometry(40))],
            "cells": ["null"],
            "replicates": {"null": 2, "power": 1},
            "block": 2,
        }
        (tmp_path / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
        (tmp_path / "sized").mkdir()
        argv = ["x", "task", "--plan", str(tmp_path / "plan.json"), "--sized"]
        argv += [str(tmp_path / "sized"), "--index", "0", "--out", str(tmp_path / "rec")]
        monkeypatch.setattr(sys, "argv", argv)
        return tmp_path / "rec"

    def test_every_row_of_a_task_names_the_commit_it_was_drawn_at(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import json

        out = self._task(tmp_path, monkeypatch)
        _at_a_commit(monkeypatch)
        bc.main()
        rows = json.loads(next(out.glob("*.json")).read_text("utf-8"))
        assert len(rows) == 2 and {r["commit"] for r in rows} == {COMMIT}

    def test_a_task_drawn_while_the_code_moved_writes_no_record(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        out = self._task(tmp_path, monkeypatch)
        _at_a_commit(monkeypatch, moved=True)
        with pytest.raises(SystemExit):
            bc.main()
        assert not out.exists() or not any(out.iterdir())

    @pytest.mark.parametrize("moved", [False, True])
    def test_a_sizing_names_its_commit_and_one_drawn_while_the_code_moved_is_not_written(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, moved: bool
    ) -> None:
        """The draw itself stood in (``size_cell``): what is under test is the checks around it."""
        import json

        plan = {
            "geometries": [bc.geometry_to_json(_geometry(40))],
            "cells": ["population"],
            "replicates": {"null": 1, "power": 1},
            "block": 1,
        }
        (tmp_path / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
        monkeypatch.setattr(bc, "size_cell", lambda *a, **k: {"status": "sized", "magnitude": 0.25})
        _at_a_commit(monkeypatch, moved=moved)
        argv = ["x", "size", "--plan", str(tmp_path / "plan.json"), "--geometry", "toy"]
        argv += ["--cell", "population", "--out", str(tmp_path / "sized")]
        monkeypatch.setattr(sys, "argv", argv)
        if moved:
            with pytest.raises(SystemExit):
                bc.main()
            assert not (tmp_path / "sized").exists()
            return
        bc.main()
        doc = json.loads((tmp_path / "sized" / "toy__population.json").read_text("utf-8"))
        assert (doc["status"], doc["magnitude"], doc["commit"]) == ("sized", 0.25, COMMIT)


def _plan_step_readers(monkeypatch: pytest.MonkeyPatch) -> None:
    """build_plan's registry, window plan and raster stood in: one event, 1 June 2005."""
    import types
    from datetime import UTC, datetime

    import gcpsig.acquisition.registry as registry
    import gcpsig.eventset.plan as eplan

    t = datetime(2005, 6, 1, tzinfo=UTC)
    windows = [types.SimpleNamespace(event_id=1, t_start=t)]
    monkeypatch.setattr(registry, "load_event_registry", lambda path: None)
    monkeypatch.setattr(
        eplan,
        "plan_event_windows",
        lambda reg: types.SimpleNamespace(of=lambda s, duration: windows),
    )
    # The pools' reading of the registry (candidate_pools): nothing registered beside the event.
    monkeypatch.setattr(bc.matching, "registered_occupancy", lambda reg: bc.matching.Occupancy())

    class _Raster:
        def __enter__(self) -> _Raster:
            return self

        def __exit__(self, *a: Any) -> None:
            return None

    monkeypatch.setitem(sys.modules, "rasterio", types.SimpleNamespace(open=lambda p: _Raster()))


_PLAN_ARGS: dict[str, Any] = {
    "network_size": "",
    "null_replicates": 250,
    "power_replicates": 400,
    "block": 10,
    "background_cell": 0.01,
    "background_outage": 0.02,
}


def test_the_plan_step_thins_and_splits_on_its_own_seed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """build_plan, its readers stood in: the rosters are thinned and the categories split on the
    plan's seed, which the plan records, the design runs' own by default (§9.4's lock run names
    RNG_SEED's)."""
    import argparse
    import types

    from gcpsig.alternatives import egghosts as eh

    period = types.SimpleNamespace(egg_id=7, covers=lambda when: True)
    monkeypatch.setattr(eh, "load_mapping", lambda path: types.SimpleNamespace(snapshot_sha256="s"))
    monkeypatch.setattr(eh, "snapshot_sha256", lambda path: "s")
    monkeypatch.setattr(eh, "parse_markers", lambda text: [])
    monkeypatch.setattr(eh, "build_periods", lambda markers, mapping: [period])
    monkeypatch.setattr(eh, "family_of", lambda periods: lambda g, when: "Orion")
    monkeypatch.setattr(eh, "site_of", lambda periods: lambda g, when: None)
    _plan_step_readers(monkeypatch)
    seen: dict[str, list[int]] = {"thin": [], "split": []}
    real_thin, real_split = bc.thin_rosters, bc.assign_categories

    def thin(rosters: Any, years: Any, sizes: Any, seed: int) -> Any:
        seen["thin"].append(seed)
        return real_thin(rosters, years, sizes, seed)

    def split(ids: Any, seed: int) -> Any:
        seen["split"].append(seed)
        return real_split(ids, seed)

    monkeypatch.setattr(bc, "thin_rosters", thin)
    monkeypatch.setattr(bc, "assign_categories", split)
    snapshot = tmp_path / "snapshot.txt"
    snapshot.write_text("", encoding="utf-8")
    (tmp_path / "r").write_text("a registry", encoding="utf-8")
    (tmp_path / "g").write_bytes(b"a raster")
    common = {
        "registry": tmp_path / "r",
        "snapshot": snapshot,
        "raster": tmp_path / "g",
        **_PLAN_ARGS,
    }
    plan = bc.build_plan(argparse.Namespace(**common, seed=12345))
    assert plan["seed"] == 12345
    assert seen == {"thin": [12345 + 7], "split": [12345 + 11] * 3}
    default = bc.build_plan(argparse.Namespace(**common))
    assert default["seed"] == bc.SEED
    # A snapshot under the mapping is a draft, and the plan says so (round 8, S3).
    assert plan["egghosts"]["draft"] is True
    assert plan["egghosts"]["egghosts_snapshot"] == str(snapshot)


def test_the_plan_step_reads_the_locked_file_and_names_it_by_its_sha256(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Round 8, S3. Oracle: §9.4, Geometry: "every egg with a period open at its start in the
    egg-host locked file"; the file is named by the sha256 of its bytes, recomputed here, which is
    what a real lock holds to the auxiliary manifest's. Planted: egg 7, an Orion, open throughout,
    and egg 9, a Mindsong whose period closed in 2004, before the one event (1 June 2005)."""
    import argparse
    from datetime import UTC, datetime

    from gcpsig.alternatives import egghosts as eh

    _plan_step_readers(monkeypatch)
    locked = tmp_path / "egghosts_locked.csv"
    closed = datetime(2004, 1, 1, tzinfo=UTC)
    eh.write_locked(
        [
            eh.Period(7, "Orion", None, None, None, None, row=1, basis="planted"),
            eh.Period(9, "Mindsong", None, closed, None, None, row=2, basis="planted"),
        ],
        locked,
    )
    (tmp_path / "r").write_text("a registry", encoding="utf-8")
    (tmp_path / "g").write_bytes(b"a raster")
    plan = bc.build_plan(
        argparse.Namespace(
            registry=tmp_path / "r", egghosts=locked, raster=tmp_path / "g", **_PLAN_ARGS
        )
    )
    sha = hashlib.sha256(locked.read_bytes()).hexdigest()
    assert plan["egghosts"] == {"egghosts_locked": str(locked), "sha256": sha}
    # Round 10, K3 and K5: the registry and the raster the plan read, by path and the sha256 of
    # their bytes, recomputed here, which a real lock holds to the pinned snapshot and to §11's.
    for key, name in (("registry", "r"), ("raster", "g")):
        path = tmp_path / name
        assert plan[key] == {
            "path": str(path.resolve()),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
    for geometry in plan["geometries"]:
        (event,) = geometry["events"]
        assert (event["eggs"], event["families"]) == ([7], ["Orion"])
