"""§9.4's battery calibration on the period rule's windows (``scripts/study1_period_battery_calibration.py``).

Oracles: the exact binomial for the two-stage rule; the central calibration's draws for the tiles'
common random numbers; a power law for the sizing interpolation; an independent loop over the
production primitives for one replicate; and the real task table composed from fake records.
"""

from __future__ import annotations

import importlib.util
import json
import math
import shlex
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest

import gcpsig.alternatives.battery_eval as be
import gcpsig.alternatives.population_density as pd_
from gcpsig.alternatives import period_battery as pb
from gcpsig.alternatives.attribution import Coordinate
from gcpsig.registered import PROVISIONAL_MINIMUMS

_PATH = Path(__file__).parents[3] / "scripts" / "study1_period_battery_calibration.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_period_battery_calibration", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_period_battery_calibration"] = module
    spec.loader.exec_module(module)
    return module


driver = _load()
cal = driver.cal
#: The objects a step's ``configure`` would mutate in place, as this module imported them.
_IMPORTED_RUN = driver.RUN
_IMPORTED_CELLS = driver.CELLS


def _fresh(monkeypatch: pytest.MonkeyPatch, *modules: ModuleType) -> None:
    """Give each harness module a fresh process's ``RUN`` and ``CELLS``: its constants.

    ``configure`` updates both in place. Copying the current dicts would carry an earlier step's
    cells and floor into the next one.
    """
    for module in modules:
        monkeypatch.setattr(
            module,
            "RUN",
            {"c_phi": module.C_PHI, "keep_floor": module.KEEP_FLOOR, "seed": module.SEED},
        )
        monkeypatch.setattr(
            module, "CELLS", {"power": module.POWER_CELLS, "null": module.NULL_CELLS}
        )


@pytest.fixture(autouse=True)
def _fresh_state(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every test starts as a fresh process: a test that configures a step leaves nothing behind."""
    _fresh(monkeypatch, driver)


def _geometry() -> Any:
    events = []
    categories = ("synchronous_broadcast", "diffuse_onset", "low_broadcast")
    for k in range(6):
        eggs = tuple(range(10 * k + 1, 10 * k + 9))
        events.append(
            cal.EventSpec(
                event_id=100 + k,
                t_start=datetime(2006, 3, 1 + k, 12, tzinfo=UTC),
                eggs=eggs,
                families=("Mindsong",) * 4 + ("Orion",) * 4,
                units=tuple((e, 1.0 * e, 2.0) for e in eggs),
                category=categories[k % 3],
            )
        )
    units = {u: 0.5 + 0.01 * u[0] for e in events for u in e.units}
    return driver.PeriodGeometry(
        cal.Geometry("main_thinned", tuple(events), {100.0: units, 50.0: units, 200.0: units}),
        (1, 2, 1, 1, 2, 1),
    )


class TestTheTwoStages:
    def test_fourteen_of_250_pass_at_the_first_stage_and_fifteen_do_not(self) -> None:
        assert driver.stage_one_pass() == driver.STAGE_ONE_PASS == 14
        assert driver.upper_bound(14, 250) < 0.10 <= driver.upper_bound(15, 250)

    def test_the_bound_is_the_exact_binomials(self) -> None:
        from scipy.stats import binom

        # The 99% upper bound u at k = 14 has P(X <= 14 | u) = 0.01.
        u = driver.upper_bound(14, 250)
        assert binom.cdf(14, 250, u) == pytest.approx(0.01, abs=1e-9)


class TestTheTiles:
    def test_an_injection_leaves_the_other_eggs_draws_at_every_magnitude(self) -> None:
        geometry = _geometry()
        spec = geometry.events[0]
        x100 = driver._x100(geometry, spec)
        cell = cal.Cell("family", "Mindsong")
        seq = driver._seed(driver.slot(cell), 0, 0, 0, 0)
        a = driver.tile_window(spec, cell, 0.1, x100, seq)
        b = driver.tile_window(spec, cell, 0.9, x100, seq)
        null = driver.tile_window(spec, cal.Cell("null"), 0.0, x100, seq)
        np.testing.assert_array_equal(a.trial_sums[:, 4:], b.trial_sums[:, 4:])
        np.testing.assert_array_equal(a.trial_sums[:, 4:], null.trial_sums[:, 4:])
        assert not np.array_equal(a.trial_sums[:, :4], b.trial_sums[:, :4])

    def test_a_missing_nulls_shadow_is_the_shared_shadows_trials_under_its_own_mask(self) -> None:
        geometry = _geometry()
        spec = geometry.events[0]
        x100 = driver._x100(geometry, spec)
        seq = driver._seed(driver.SHADOW_SLOT, 0, 0, 0, 1)
        shared = driver.tile_window(spec, cal.Cell("null"), 0.0, x100, seq)
        cell = cal.Cell("missing_null_cell", rate=0.2)
        masked = driver.tile_window(
            spec, cell, 0.2, x100, seq, mask=driver._seed(driver.slot(cell), 0, 0, 0, 1, 1)
        )
        valid = masked.valid_mask
        assert 0.7 < valid.mean() < 0.9
        np.testing.assert_array_equal(masked.trial_sums[valid], shared.trial_sums[valid])


class TestSizing:
    def test_a_power_law_is_recovered_exactly(self) -> None:
        points = list(np.geomspace(1e-3, 1.0, 12))
        m_star = 0.037
        medians = [driver.KEEP_FLOOR * (m / m_star) ** 2 for m in points]
        got = driver.size_from_medians(points, medians)
        assert got["status"] == "sized"
        assert got["magnitude"] == pytest.approx(m_star, rel=1e-9)

    def test_out_of_range_and_non_positive_medians(self) -> None:
        points = [0.1, 0.2, 0.4]
        assert driver.size_from_medians(points, [0.0, 1e-7, 1e-6])["status"] == "unreachable"
        assert driver.size_from_medians(points, [0.0, 1e-7, 1e-6])["magnitude"] == 0.4
        assert driver.size_from_medians(points, [1e-5, 2e-5, 3e-5])["status"] == "at_or_below_range"
        linear = driver.size_from_medians(points, [-1e-6, driver.KEEP_FLOOR * 3, 1e-4])
        t = (driver.KEEP_FLOOR + 1e-6) / (driver.KEEP_FLOOR * 3 + 1e-6)
        assert linear["magnitude"] == pytest.approx(0.1 + t * 0.1, rel=1e-12)

    def test_the_sizing_reads_each_points_median(self) -> None:
        records = []
        for r in range(3):
            values = {
                c.name: [
                    driver.KEEP_FLOOR * (1 + r) * (g + 1) / 6 for g in range(driver.GRID_POINTS)
                ]
                for c in driver.POWER_CELLS
            }
            records.append({"values": values})
        sized = driver.compose_sizing(records, background=None)
        name = driver.POWER_CELLS[0].name
        assert sized[name]["medians"][0] == pytest.approx(driver.KEEP_FLOOR * 2 / 6)


def _independent_null(geometry: Any, replicate: int) -> dict[str, Any]:
    """The plain null's record from the production primitives, by a loop of the test's own."""
    null = cal.Cell("null")
    return driver.evaluate(_null_acc(geometry, replicate), geometry, (driver.slot(null), replicate))  # type: ignore[no-any-return]


def _null_acc(geometry: Any, replicate: int) -> Any:
    """The plain null's accumulator, built by the test's own loop over production's primitives."""
    read = driver._reader(geometry, battery=True)
    acc = pb.PeriodAccumulator(site_of=geometry.geometry.site_of())
    null = cal.Cell("null")
    for k, (spec, n) in enumerate(zip(geometry.events, geometry.tiles, strict=True)):
        x100 = driver._x100(geometry, spec)
        positions = []
        for i in range(n):
            event = read(
                driver.tile_window(
                    spec, null, 0.0, x100, driver._seed(driver.slot(null), replicate, k, i, 0)
                )
            )
            shadows = [
                read(
                    driver.tile_window(
                        spec, null, 0.0, x100, driver._seed(driver.SHADOW_SLOT, replicate, k, i, j)
                    )
                )
                for j in range(1, 6)
            ]
            positions.append([event, *shadows])
        acc.add_block(spec.event_id, positions)
    return acc


class TestOneReplicate:
    def test_the_shared_replicate_holds_every_cell_and_its_null_is_the_primitives(self) -> None:
        geometry = _geometry()
        magnitudes = {c.name: 0.05 for c in driver.POWER_CELLS}
        out = driver.run_shared(geometry, magnitudes, 0)["keep"]
        assert set(out) == {c.name for c in driver.POWER_CELLS} | {"null"}
        assert out["null"] == _independent_null(geometry, 0)
        assert out["null"]["blocks"] == 6
        assert out["null"]["timing_archive"] == "not_supported"

    def test_a_missing_arm_can_leave_positions_and_reads_its_metrics(self) -> None:
        geometry = _geometry()
        out = driver.run_missing(geometry, cal.Cell("missing_null_outage", rate=0.2), 0)["keep"]
        row = out["missing_null_outage~r0.2"]
        assert row["blocks"] + row["events_left"] == 6
        assert 0.0 < row["timing_p"] <= 1.0


def _design(tmp_path: Path) -> dict[str, Any]:
    design: dict[str, Any] = driver.design_record(
        _geometry(), central_sha256="x" * 64, calendar_sha256=None
    )
    return design


def _fake_main(design: dict[str, Any], out: Path, *, asserted: int, power_hits: int) -> None:
    sized = {"cells": {c.name: {"magnitude": 0.1, "status": "sized"} for c in driver.POWER_CELLS}}
    for task in driver.tasks(design, "main"):
        r = task.replicate
        names = (
            [c.name for c in driver.POWER_CELLS] + ["null"]
            if task.part == "shared"
            else [task.cell]
        )
        cells = {}
        for name in names:
            power = cal.Cell.parse(name).kind != "null" and not name.startswith("missing_null")
            verdict = "consistent" if (power and r < power_hits) else "not_supported"
            cells[name] = {
                "blocks": 465,
                "events_left": 0,
                "network_keep": 1e-6,
                "device_family": verdict,
                "event_category": verdict,
                "population_density": verdict,
                "timing_archive": verdict,
                "timing_p": 0.5,
                "attribution": {
                    "rule": None,
                    "outcome": None,
                    "mechanism": "x" if (not power and r < asserted) else None,
                },
            }
        doc = {
            "task": {"part": task.part, "replicate": r, "cell": task.cell},
            "design_sha256": driver.design_digest(design),
            "sized_sha256": driver.design_digest(sized),
            "cells": cells,
            "provenance": {"git_head": "abc"},
        }
        (out / f"{task.name}.json").write_text(json.dumps(doc), encoding="utf-8")


class TestTheTable:
    def test_the_real_tables_are_their_counts(self, tmp_path: Path) -> None:
        design = _design(tmp_path)
        assert len(driver.tasks(design, "size")) == 100
        main = driver.tasks(design, "main")
        assert len(main) == 250 + 6 * 250
        assert len({t.name for t in main}) == len(main)

    @pytest.mark.parametrize(
        ("asserted", "stage"), [(14, "within target at 250"), (15, "runs to 2,000")]
    )
    def test_the_real_table_composes_and_reads_its_lines(
        self, tmp_path: Path, asserted: int, stage: str
    ) -> None:
        design = _design(tmp_path)
        _fake_main(design, tmp_path, asserted=asserted, power_hits=200)
        sized = {
            "cells": {c.name: {"magnitude": 0.1, "status": "sized"} for c in driver.POWER_CELLS}
        }
        docs, commit = driver.read_records(tmp_path, design, "main", sized)
        doc = driver.compose(docs, design, sized)
        assert commit == "abc"
        assert all(v["held"] and math.isclose(v["rate"], 0.8) for v in doc["power"].values())
        assert {v["stage"] for v in doc["nulls"].values()} == {stage}
        assert doc["joint_false_positive"]["final"] is (asserted == 14)
        assert doc["joint_false_positive"]["held"] is (asserted == 14)
        assert doc["joint_false_positive"]["rate"] == pytest.approx(asserted / 250)

    def test_a_record_from_another_sizing_is_refused(self, tmp_path: Path) -> None:
        design = _design(tmp_path)
        _fake_main(design, tmp_path, asserted=0, power_hits=0)
        other = {
            "cells": {c.name: {"magnitude": 0.2, "status": "sized"} for c in driver.POWER_CELLS}
        }
        with pytest.raises(ValueError):
            driver.read_records(tmp_path, design, "main", other)

    def test_a_foreign_plan_is_refused(self, tmp_path: Path) -> None:
        """A field the design fixes, changed by hand, is refused. The seed, c and the keep floor
        are the design's own since §9.4's lock-in run names the locked values; the lock-in driver
        checks those against their verdicts."""
        design = _design(tmp_path)
        driver.read_design(design)
        for field, value in (("n_boot", 4_000), ("tau", 5), ("half", "flip")):
            with pytest.raises(ValueError):
                driver.read_design(dict(design, **{field: value}))

    def test_the_geometry_is_the_calendars_events(self) -> None:
        raw = cal.geometry_to_json(_geometry().geometry)
        central = {"geometries": [raw]}
        got = driver.period_geometry(central, {103: 4, 101: 2})
        assert [e.event_id for e in got.events] == [101, 103] and got.tiles == (2, 4)
        with pytest.raises(ValueError):
            driver.period_geometry(central, {999: 1})


class TestTheLevelsAndMinimums:
    """Amendment 2026-11-30 (second entry), on the period reading. Oracles: production's period
    tests at 0.0125 on the same accumulator; the provisional minimums from registered.yaml's table."""

    def test_at_alpha_the_levels_are_the_record_s_own_verdicts(self) -> None:
        record = _independent_null(_geometry(), 0)
        assert record["levels"]["0.05"] == {
            t: record[t]
            for t in ("device_family", "population_density", "event_category", "timing_archive")
        }
        assert record["minimums"] == dict(PROVISIONAL_MINIMUMS)

    def test_at_the_fallback_level_each_test_is_production_s_at_0_0125(self) -> None:
        geometry = _geometry()
        acc = _null_acc(geometry, 0)
        null = cal.Cell("null")
        record = driver.evaluate(acc, geometry, (driver.slot(null), 0))
        boot = int(driver._seed(driver.slot(null), 0, 1).generate_state(1)[0])
        timing_seed = int(driver._seed(driver.slot(null), 0, 2).generate_state(1)[0])
        families, _ = acc.family_strata(driver.C_PHI)
        device = pb.run_period_stratified_test(
            families,
            len(acc.event_ids),
            control_id="§6.9.1",
            half=driver.HALF,
            c_phi=driver.C_PHI,
            seed=boot,
            n_boot=driver.N_BOOT,
            alpha=0.0125,
        )
        effects, _ = acc.site_effects()
        population = pd_.run_population_density_test(
            effects, geometry.geometry.log_population, alpha=0.0125
        )
        timing = pb.run_period_timing_test(
            acc.timing_vectors(), n_permutations=driver.B_TIMING, seed=timing_seed
        )
        at = record["levels"]["0.0125"]
        assert at["device_family"] == device.verdict
        assert at["population_density"] == population.verdict
        assert at["timing_archive"] == (
            "consistent" if timing.joint_p < 0.0125 else "not_supported"
        )

    def test_raised_minimums_reach_the_tests_and_the_tiles(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        geometry = _geometry()
        seen: list[int] = []
        real = driver._reader

        def spy(*a: Any, **kw: Any) -> Any:
            seen.append(kw.get("min_eggs", -1))
            return real(*a, **kw)

        monkeypatch.setattr(driver, "_reader", spy)
        raised = {
            **PROVISIONAL_MINIMUMS,
            "events_per_family": 7,
            "eggs_per_family_per_event": 5,
        }
        out = driver.run_missing(
            geometry, cal.Cell("missing_null_outage", rate=0.2), 0, minimums=raised
        )["keep"]
        row = out["missing_null_outage~r0.2"]
        assert seen == [5] and row["minimums"] == raised
        # Six blocks at most, so every family is under a minimum of 7 events, at both levels.
        assert row["device_family"] == "underpowered"
        assert row["levels"]["0.0125"]["device_family"] == "underpowered"


class TestTheLevelsAtTheCallSite:
    """As the central driver's: tagged stand-ins, and a timing p of 0.03 between the levels."""

    def test_each_level_s_verdict_is_read_at_that_level(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from types import SimpleNamespace

        def stratified(*a: Any, **kw: Any) -> Any:
            verdict = f"a{kw['alpha']}e{kw['min_events']}"
            return SimpleNamespace(
                verdict=verdict,
                contributing_events={},
                mmd2={},
                mmd2_interval={},
                unreadable={},
                pairs=(),
            )

        def population(*a: Any, **kw: Any) -> Any:
            verdict = f"a{kw['alpha']}e{kw['min_events']}g{kw['min_eggs']}"
            # No slope, so no residual (§7.7's, amendment 2026-12-06, fifth entry).
            return SimpleNamespace(
                verdict=verdict,
                contributing_eggs=(),
                slope=None,
                residual=None,
                radius_km=100.0,
                robustness={},
                excluded_eggs={},
                regressor=(),
                delta=(),
            )

        def timing(*a: Any, n_permutations: int, **kw: Any) -> Any:
            return SimpleNamespace(
                joint_p=0.03,
                rejected=True,
                joint_statistic=0.25,
                per_metric_p=(0.5, 0.5, 0.5),
                per_metric_statistic=(0.0, 0.0, 0.0),
                event_metric_means=(0.0, 0.0, 0.0),
                shadow_metric_means=(0.0, 0.0, 0.0),
                n_permutations=n_permutations,
                silent_counts=kw.get("silent_counts"),
            )

        geometry = _geometry()
        acc = _null_acc(geometry, 0)
        monkeypatch.setattr(pb, "run_period_stratified_test", stratified)
        monkeypatch.setattr(pd_, "run_population_density_test", population)
        monkeypatch.setattr(pb, "run_period_timing_test", timing)
        monkeypatch.setattr(be, "coordinate", lambda v: Coordinate.NOT_SUPPORTED)
        mins = {
            **PROVISIONAL_MINIMUMS,
            "events_per_family": 31,
            "events_per_category": 32,
            "events_per_egg": 33,
            "contributing_eggs": 21,
        }
        record = driver.evaluate(acc, geometry, (driver.slot(cal.Cell("null")), 0), minimums=mins)
        assert record["levels"]["0.05"]["device_family"] == "a0.05e31"
        assert record["levels"]["0.0125"] == {
            "device_family": "a0.0125e31",
            "population_density": "a0.0125e33g21",
            "event_category": "a0.0125e32",
            "timing_archive": "not_supported",
        }
        assert record["levels"]["0.05"]["timing_archive"] == "consistent"


class TestALockDesignRunsAtItsOwnValues:
    """§9.4's lock-in design names RNG_SEED, the locked c and the period floors' keep floor
    (scripts/study1_battery_lockin.py); the harness reads them from the design, not its constants.
    Oracles: the closed-form power-law root at the design's floor; the SeedSequence entropy; and
    ``main``, the real entry point, configuring itself from the design it reads."""

    @pytest.fixture(autouse=True)
    def _restore(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(driver, "RUN", dict(driver.RUN))

    def _lock(self) -> dict[str, Any]:
        from gcpsig.config import RNG_SEED

        design: dict[str, Any] = driver.design_record(
            _geometry(),
            central_sha256="x" * 64,
            calendar_sha256=None,
            power_replicates=400,
            seed=RNG_SEED,
            c_phi=1.0,
            keep_floor=2e-6,
        )
        return design

    def test_a_design_run_s_design_is_unchanged(self, tmp_path: Path) -> None:
        design = _design(tmp_path)
        assert (design["seed"], design["c_phi"], design["keep_floor"]) == (
            driver.SEED,
            driver.C_PHI,
            driver.KEEP_FLOOR,
        )

    def test_it_reads_back_and_configures_the_run(self) -> None:
        from gcpsig.config import RNG_SEED

        design = self._lock()
        driver.read_design(design)
        driver.configure(design)
        assert driver.RUN == {"c_phi": 1.0, "keep_floor": 2e-6, "seed": RNG_SEED}
        assert driver._seed(3, 4).entropy == [RNG_SEED, 3, 4]

    def test_sizing_reaches_the_design_s_floor(self) -> None:
        driver.configure(self._lock())
        points = list(np.geomspace(1e-3, 1.0, 12))
        m_star = 0.037
        medians = [2e-6 * (m / m_star) ** 2 for m in points]
        got = driver.size_from_medians(points, medians)
        assert got["status"] == "sized"
        assert got["magnitude"] == pytest.approx(m_star, rel=1e-9)

    def test_a_replicate_s_network_and_families_are_read_at_the_design_s_c(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The network's sign-keeping statistic is production's at the design's c, and the family
        strata §6.9.1 reads are the accumulator's at that c, not at the constant's."""
        geometry = _geometry()
        acc = _null_acc(geometry, 0)
        seen: list[Any] = []
        real = pb.run_period_stratified_test

        def recording(strata: Any, *a: Any, **kw: Any) -> Any:
            seen.append(strata)
            return real(strata, *a, **kw)

        monkeypatch.setattr(pb, "run_period_stratified_test", recording)
        driver.configure(self._lock())
        record = driver.evaluate(acc, geometry, (driver.slot(cal.Cell("null")), 0))
        n = len(acc.event_ids)
        want = pb.period_stratum_statistic(
            pb.PeriodStratum("network", tuple(range(n)), acc.network(1.0)), driver.HALF, depth=5
        )
        provisional = pb.period_stratum_statistic(
            pb.PeriodStratum("network", tuple(range(n)), acc.network(0.5)), driver.HALF, depth=5
        )
        assert record["network_keep"] == want and want != provisional
        families, _ = acc.family_strata(1.0)
        at_provisional, _ = acc.family_strata(0.5)
        got = seen[0]
        assert [f.name for f in got] == [f.name for f in families]

        def stat(stratum: Any) -> Any:
            return pb.period_stratum_statistic(stratum, driver.HALF, depth=5)

        assert [stat(f) for f in got] == [stat(f) for f in families]
        assert [stat(f) for f in got] != [stat(f) for f in at_provisional]

    def test_main_configures_itself_from_the_design_it_reads(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import json

        from gcpsig.config import RNG_SEED

        path = tmp_path / "design.json"
        path.write_text(json.dumps(self._lock()), encoding="utf-8")
        monkeypatch.setattr(sys, "argv", ["x", "count", "--plan", str(path), "--part", "main"])
        assert driver.main() == 0
        assert driver.RUN == {"c_phi": 1.0, "keep_floor": 2e-6, "seed": RNG_SEED}


#: A ladder step's minimums: every provisional one raised a step (amendment 2026-11-30, second entry).
_RAISED: dict[str, int] = {
    "eggs_per_family_per_event": 5,
    "events_per_family": 40,
    "events_per_egg": 40,
    "contributing_eggs": 25,
    "events_per_category": 40,
}


class TestALadderStepDesignRunsAtItsMinimums:
    """Amendment 2026-11-30 (second entry): a ladder step's design names raised minimums, and every
    replicate run under it reads them; a design without them carries no such key, as the design
    runs' did."""

    def test_a_design_without_minimums_carries_none(self, tmp_path: Path) -> None:
        assert "minimums" not in _design(tmp_path)

    def test_it_reads_back_and_its_tasks_run_at_them(self) -> None:
        design: dict[str, Any] = driver.design_record(
            _geometry(), central_sha256="x" * 64, calendar_sha256=None, minimums=_RAISED
        )
        driver.read_design(design)
        sized = {
            "cells": {c.name: {"magnitude": 0.05, "status": "sized"} for c in driver.POWER_CELLS}
        }
        shared = driver.run_task(driver.Task("shared", 0), design, sized)
        assert {row["minimums"]["contributing_eggs"] for row in shared["cells"].values()} == {25}
        missing = next(t for t in driver.tasks(design, "main") if t.part == "missing")
        row = driver.run_task(missing, design, sized)
        assert [r["minimums"] for r in row["cells"].values()] == [_RAISED]


class TestADesignNamesItsCells:
    """Amendment 2026-12-04: §9.4's lock-in design runs a power cell per category. A design names
    its cells; the design runs' default list is unchanged, and every cell keeps its seed slot."""

    @pytest.fixture(autouse=True)
    def _restore(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(driver, "RUN", dict(driver.RUN))
        monkeypatch.setattr(driver, "CELLS", dict(driver.CELLS))

    def test_a_design_run_s_cells_and_slots_are_unchanged(self, tmp_path: Path) -> None:
        assert _design(tmp_path)["cells"] == [c.name for c in driver.ALL_CELLS]
        for i, cell in enumerate(driver.ALL_CELLS):
            assert driver.slot(cell) == i

    def test_a_lock_design_s_categories_are_read_and_run(self) -> None:
        names = [c.name for c in driver.POWER_CELLS] + [c.name for c in cal.EXTRA_CATEGORY_CELLS]
        names += [c.name for c in driver.NULL_CELLS]
        design: dict[str, Any] = driver.design_record(
            _geometry(), central_sha256="x" * 64, calendar_sha256=None, cells=names
        )
        driver.read_design(design)
        driver.configure(design)
        assert set(cal.EXTRA_CATEGORY_CELLS) <= set(driver.CELLS["power"])
        assert driver.CELLS["null"] == driver.NULL_CELLS
        out = driver.run_shared(_geometry(), {c.name: 0.05 for c in driver.CELLS["power"]}, 0)[
            "keep"
        ]
        assert {c.name for c in cal.EXTRA_CATEGORY_CELLS} <= set(out)

    def test_a_lock_design_sizes_and_composes_its_extra_categories(self) -> None:
        """Sizing reads every power cell the design names, and the composition reports each."""
        names = [c.name for c in driver.POWER_CELLS] + [c.name for c in cal.EXTRA_CATEGORY_CELLS]
        names += [c.name for c in driver.NULL_CELLS]
        design: dict[str, Any] = driver.design_record(
            _geometry(), central_sha256="x" * 64, calendar_sha256=None, cells=names
        )
        driver.configure(design)
        extras = {c.name for c in cal.EXTRA_CATEGORY_CELLS}
        record = driver.run_sizing(_geometry(), 0)["keep"]
        assert extras <= set(record)
        # As main writes it, under the design's background: none.
        sized = {"cells": driver.compose_sizing([{"values": record}], background=None)}
        assert extras <= set(sized["cells"])
        assert extras <= set(driver.sized_magnitudes(sized))
        row = {
            "network_keep": 1e-6,
            "device_family": "not_supported",
            "event_category": "consistent",
            "population_density": "not_supported",
            "timing_archive": "not_supported",
            "attribution": {"rule": None, "outcome": None, "mechanism": None},
        }
        every = [*driver.CELLS["power"], *driver.CELLS["null"]]
        doc = {"task": {"replicate": 0}, "cells": {c.name: row for c in every}}
        composed = driver.compose([doc], design, sized)
        for name in extras:
            assert composed["power"][name]["test"] == "event_category"
            assert composed["power"][name]["rate"] == 1.0

    def test_a_design_naming_an_unknown_cell_is_refused(self) -> None:
        design: dict[str, Any] = driver.design_record(
            _geometry(), central_sha256="x" * 64, calendar_sha256=None, cells=["category:nowhere"]
        )
        with pytest.raises(ValueError):
            driver.read_design(design)


class TestReadingAStageAtATime:
    """§9.4's lock-in run records a fixed design's tasks a stage at a time; ``complete=False``
    reads what is recorded, and every other refusal stands."""

    def test_a_partial_table_reads_with_complete_false_only(self, tmp_path: Path) -> None:
        design = _design(tmp_path)
        _fake_main(design, tmp_path, asserted=0, power_hits=0)
        sized = {
            "cells": {c.name: {"magnitude": 0.1, "status": "sized"} for c in driver.POWER_CELLS}
        }
        table = driver.tasks(design, "main")
        for t in table[3:]:
            (tmp_path / f"{t.name}.json").unlink()
        with pytest.raises(ValueError):
            driver.read_records(tmp_path, design, "main", sized)
        docs, commit = driver.read_records(tmp_path, design, "main", sized, complete=False)
        assert [doc["task"]["replicate"] for doc in docs] == [t.replicate for t in table[:3]]
        assert commit == "abc"

    def test_a_partial_table_still_refuses_another_sizing_and_a_stray(self, tmp_path: Path) -> None:
        design = _design(tmp_path)
        _fake_main(design, tmp_path, asserted=0, power_hits=0)
        sized = {
            "cells": {c.name: {"magnitude": 0.1, "status": "sized"} for c in driver.POWER_CELLS}
        }
        other = {"cells": {k: {**v, "magnitude": 0.2} for k, v in sized["cells"].items()}}
        with pytest.raises(ValueError):
            driver.read_records(tmp_path, design, "main", other, complete=False)
        (tmp_path / "stray_r9999.json").write_text("{}", encoding="utf-8")
        with pytest.raises(ValueError):
            driver.read_records(tmp_path, design, "main", sized, complete=False)


class TestEachTestStartsFresh:
    """``configure`` updates ``RUN`` and ``CELLS`` in place, so a test that ran ``main`` under a lock
    design would leave the lock's cells and floor to the next test. Oracle: the module's constants."""

    def test_no_test_reaches_the_objects_the_module_imported(self) -> None:
        assert driver.RUN is not _IMPORTED_RUN and driver.CELLS is not _IMPORTED_CELLS
        assert _IMPORTED_RUN == {
            "c_phi": driver.C_PHI,
            "keep_floor": driver.KEEP_FLOOR,
            "seed": driver.SEED,
        }
        assert _IMPORTED_CELLS == {"power": driver.POWER_CELLS, "null": driver.NULL_CELLS}

    def test_a_configured_step_does_not_reach_the_next(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        names = [c.name for c in driver.POWER_CELLS] + [c.name for c in cal.EXTRA_CATEGORY_CELLS]
        names += [c.name for c in driver.NULL_CELLS]
        design: dict[str, Any] = driver.design_record(
            _geometry(), central_sha256="x" * 64, calendar_sha256=None, keep_floor=2e-6, cells=names
        )
        driver.configure(design)
        # Positive control: the step did change the state it shares.
        assert driver.RUN["keep_floor"] == 2e-6
        assert set(cal.EXTRA_CATEGORY_CELLS) <= set(driver.CELLS["power"])
        _fresh(monkeypatch, driver)  # what the next test's fixture does
        assert driver.RUN == {
            "c_phi": driver.C_PHI,
            "keep_floor": driver.KEEP_FLOOR,
            "seed": driver.SEED,
        }
        assert driver.CELLS == {"power": driver.POWER_CELLS, "null": driver.NULL_CELLS}


# --- §9.4's lock-in drives ``task`` and ``size`` through ``main`` -------------------------------

_HEAD = "abc1234"
_SCRIPT_NAME = "study1_period_battery_calibration.py"


def _lockin() -> ModuleType:
    """The lock-in driver's test module, for its lock and its driver (imported late: it imports
    :func:`_geometry` from here)."""
    from tests.controls.runners import test_battery_lockin_driver as lt

    return lt


def _m_star(offset: float = 0.23) -> dict[str, float]:
    """Each power cell's true crossing: a distinct point inside its grid, on no grid point."""
    power = [c for c in driver.SLOTTED_CELLS if c not in driver.NULL_CELLS]
    out: dict[str, float] = {}
    for k, cell in enumerate(power):
        lo, hi = driver.GRID_RANGE[cell.kind]
        out[cell.name] = lo * (hi / lo) ** (offset + 0.5 * (k + 0.5) / len(power))
    return out


#: Each half's crossings sit apart, so a half sized at the other's floor or crossing is wrong.
_OFFSET = {"keep": 0.23, "flip": 0.19}


class TestTheLockInDrivesTask:
    """§9.4's lock-in job runs this harness's ``task`` and ``size`` steps as the lines its ``owed``
    step emits (``scripts/study1_battery_lockin.py``, ``sizing_owed`` and ``_run_commands``). These
    tests run those lines through ``main`` on the real task table, with fake rows. The table is the
    lock's: 100 sizing tasks, then 400 power and 2,000 null replicates, 14,000 main tasks.

    Oracles:

    - the sizing's magnitudes are the closed-form roots of a power law that the fake rows follow
      exactly, at the lock's floor;
    - the records the main lines write are those the lock-in's own ``gather`` reads back, each at
      its task's replicate and the sized magnitude.

    Each line runs as a fresh process would, with ``RUN`` and ``CELLS`` at the modules' defaults.
    The lock-in therefore reads the table with the harness's default cells while ``main``
    configures them from the design, and ``gather`` refuses a record off its own table.
    """

    @pytest.fixture
    def lock(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
        lt = _lockin()
        geometry = _geometry()
        # The gate geometry's, and the unthinned rosters' under their own name, which the lock-in
        # sizes and draws on a design of their own (review round 9, K6).
        by_name = {
            lt.d.GATE_GEOMETRY: geometry,
            lt.d.UNTHINNED_GEOMETRY: driver.PeriodGeometry(
                cal.Geometry(
                    lt.d.UNTHINNED_GEOMETRY,
                    geometry.geometry.events,
                    geometry.geometry.log_population,
                ),
                geometry.tiles,
            ),
        }
        monkeypatch.setattr(
            lt.d, "_period_geometry", lambda lock, name=lt.d.GATE_GEOMETRY: by_name[name]
        )
        monkeypatch.setattr(driver, "start_state", lambda path: _HEAD)
        monkeypatch.setattr(driver, "unmoved", lambda commit, path: None)
        floors = {h: float(lt.VALUES[f"{h}_floor"]) for h in driver.HALVES}
        m_star = {h: _m_star(_OFFSET[h]) for h in driver.HALVES}

        def sizing(
            geometry: Any, replicate: int, *, halves: Any = ("keep",), background: Any = None
        ) -> dict[str, dict[str, list[float | None]]]:
            spread = 1.0 + (replicate - 49.5) * 2.0**-10  # the median over 0-99 is exactly 1
            return {
                h: {
                    c.name: [
                        floors[h] * (g / m_star[h][c.name]) ** 2 * spread
                        # The points run_sizing draws: the cell's grid under the design's
                        # background (amendment 2026-12-11, second entry).
                        for g in driver.grid(c.kind, background)
                    ]
                    for c in driver.CELLS["power"]
                }
                for h in halves
            }

        def shared(
            geometry: Any,
            magnitudes: dict[str, float],
            replicate: int,
            *,
            half: str = "keep",
            null_halves: Any = ("keep",),
            minimums: dict[str, int] | None = None,
            background: Any = None,
        ) -> dict[str, Any]:
            out: dict[str, Any] = {
                half: {
                    c.name: {"echo": replicate, "m": magnitudes[c.name], "half": half}
                    for c in driver.CELLS["power"]
                }
            }
            for h in null_halves:
                out.setdefault(h, {})["null"] = {"echo": replicate, "half": h}
            return out

        def missing(
            geometry: Any,
            cell: Any,
            replicate: int,
            *,
            halves: Any = ("keep",),
            minimums: dict[str, int] | None = None,
            background: Any = None,
        ) -> dict[str, Any]:
            return {
                h: {cell.name: {"echo": replicate, "rate": cell.rate, "half": h}} for h in halves
            }

        monkeypatch.setattr(driver, "run_sizing", sizing)
        monkeypatch.setattr(driver, "run_shared", shared)
        monkeypatch.setattr(driver, "run_missing", missing)
        lock: dict[str, Any] = lt._lock(tmp_path)
        return lock

    def _owed(self, out: Path, lock: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> list[str]:
        lt = _lockin()
        _fresh(monkeypatch, lt.d.period)
        lines: list[str] = lt.d.sizing_owed(out, lock, Path(lt.d.__file__).parent)
        return [line for line in lines if _SCRIPT_NAME in line]

    def _run(self, line: str, monkeypatch: pytest.MonkeyPatch) -> int:
        argv = shlex.split(line)
        assert argv[0] == "python" and Path(argv[1]).name == _SCRIPT_NAME
        _fresh(monkeypatch, driver)
        monkeypatch.setattr(sys, "argv", argv[1:])
        return int(driver.main())

    def _size(
        self, out: Path, lock: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> dict[str, Any]:
        # The gate design's sizing tasks, then the unthinned rosters' on their own design (review
        # round 9, K6), each table the lock's.
        base = out / "runs" / "base"
        first = self._owed(out, lock, monkeypatch)
        assert len(first) == 2 * driver.SIZING_REPLICATES
        assert all(" task " in line and "--part size" in line for line in first)
        plans = [line.split("--plan ")[1].split()[0] for line in first]
        assert (
            plans
            == [str(base / "design.json")] * driver.SIZING_REPLICATES
            + [str(base / "design_unthinned.json")] * driver.SIZING_REPLICATES
        )
        for line in first:
            assert self._run(line, monkeypatch) == 0
        second = self._owed(out, lock, monkeypatch)
        assert len(second) == 2 and all(" size --plan " in line for line in second)
        for line in second:
            assert self._run(line, monkeypatch) == 0
        assert self._owed(out, lock, monkeypatch) == []
        sized: dict[str, Any] = json.loads(
            (out / "runs" / "period" / "sized.json").read_text(encoding="utf-8")
        )
        return sized

    def test_the_sizing_lines_size_each_cell_to_its_root_at_the_lock_s_floor(
        self, tmp_path: Path, lock: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Amendment 2026-12-09, first entry: each half sized on its own statistic against its own
        floor, from one sizing draw; the fake rows put each half's root apart and at its own
        floor."""
        sized = self._size(tmp_path, lock, monkeypatch)
        design = json.loads((tmp_path / "runs" / "base" / "design.json").read_text("utf-8"))
        assert sized["commit"] == _HEAD
        assert sized["design_sha256"] == driver.design_digest(design)
        assert set(sized) == {"commit", "design_sha256", "halves"}
        # The unthinned rosters' sizing is its own design's; the fake rows' law does not read the
        # geometry, so its roots are the gate's (review round 9, K6).
        lt = _lockin()
        upper_design = json.loads(
            (tmp_path / "runs" / "base" / "design_unthinned.json").read_text("utf-8")
        )
        upper = json.loads(
            (tmp_path / "runs" / lt.d.PERIOD_UNTHINNED / "sized.json").read_text("utf-8")
        )
        assert upper_design["geometry"]["name"] == lt.d.UNTHINNED_GEOMETRY
        assert upper["design_sha256"] == driver.design_digest(upper_design)
        assert upper["design_sha256"] != sized["design_sha256"]
        assert upper["halves"] == sized["halves"] and upper["commit"] == _HEAD
        power = driver.cells_of(lock["plan"]["cells"])["power"]
        assert set(cal.EXTRA_CATEGORY_CELLS) <= set(power)
        for half in driver.HALVES:
            cells = sized["halves"][half]["cells"]
            assert set(cells) == {c.name for c in power}
            m_star = _m_star(_OFFSET[half])
            for cell in power:
                assert cells[cell.name]["status"] == "sized"
                assert cells[cell.name]["magnitude"] == pytest.approx(m_star[cell.name], rel=1e-9)

    def test_the_lock_s_per_cell_arm_is_sized_on_the_top_its_background_leaves(
        self, tmp_path: Path, lock: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Amendment 2026-12-11, second entry: under the lock plan's 1% cell background the period
        per-cell arm's range ends at (0.30 − 0.01)/0.99, where 1 − (1 − m)(0.99) reaches §4.2's
        bar. Read where the lock's sizing writes it: each design's ``grid_range`` and the grid the
        ``size`` step composed each half on. Oracle: the decided text's 0.29/0.99 and the identity."""
        assert lock["plan"]["background"]["cell"] == 0.01
        sized = self._size(tmp_path, lock, monkeypatch)
        lt = _lockin()
        for name, directory in (("design", "period"), ("design_unthinned", lt.d.PERIOD_UNTHINNED)):
            design = json.loads((tmp_path / "runs" / "base" / f"{name}.json").read_text("utf-8"))
            low, top = design["grid_range"]["missing_cell"]
            assert low == 1e-3
            assert top == pytest.approx(0.29 / 0.99, abs=1e-15)
            assert 1.0 - (1.0 - top) * (1.0 - 0.01) == pytest.approx(0.30, abs=1e-15)
            # The outage arm's period range stands.
            assert design["grid_range"]["missing_outage"] == [5e-3, 0.95]
            doc = json.loads((tmp_path / "runs" / directory / "sized.json").read_text("utf-8"))
            for half in driver.HALVES:
                points = doc["halves"][half]["cells"]["missing_cell"]["grid"]
                assert len(points) == driver.GRID_POINTS
                assert points[0] == pytest.approx(1e-3, rel=1e-12)
                assert points[-1] == pytest.approx(0.29 / 0.99, abs=1e-15)
        assert sized["halves"]["keep"]["cells"]["missing_cell"]["grid"][-1] < 0.2930

    def test_the_main_lines_land_where_the_lock_in_reads_them(
        self, tmp_path: Path, lock: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from gcpsig.controls.runners import battery_lockin as bl

        lt = _lockin()
        sized = self._size(tmp_path, lock, monkeypatch)
        power = [c.name for c in driver.cells_of(lock["plan"]["cells"])["power"]]
        p = dict(PROVISIONAL_MINIMUMS)
        owed = [
            bl.Owed(reading, kind, cells, p, 3)
            for reading in bl.PERIOD_READINGS.values()
            for kind, cells in (("power", tuple(power)), ("null", bl.NULL_CELLS))
        ]
        _fresh(monkeypatch, lt.d.period)
        lines = [
            line
            for line in lt.d._run_commands(tmp_path, lock, owed, Path(lt.d.__file__).parent)
            if _SCRIPT_NAME in line
        ]
        key_dir = tmp_path / "runs" / "period" / bl.minimums_key(p)
        design = json.loads((key_dir / "design.json").read_text("utf-8"))
        # The real table (amendment 2026-12-09, first entry): 2,000 of the sign-keeping half's
        # shared replicates, 400 of the sign-flipping half's, then 2,000 of each of the six missing
        # nulls.
        assert (design["power_replicates"], design["null_replicates"]) == (400, 2_000)
        nulls = [n for n in bl.NULL_CELLS if n != "null"]
        assert len(driver.tasks(design, "main")) == 2_400 + 2_000 * len(nulls) == 14_400
        indices = sorted(int(line.split("--index ")[1].split()[0]) for line in lines)
        strided = [2_400 + 2_000 * k + r for k in range(len(nulls)) for r in range(3)]
        assert indices == [0, 1, 2, 2_000, 2_001, 2_002, *strided]
        for line in lines:
            assert self._run(line, monkeypatch) == 0
        _fresh(monkeypatch, lt.d.period)
        gathered = lt.d.gather(tmp_path, lock)
        assert set(gathered) == {"period_keep", "period_flip"}
        for half, reading in bl.PERIOD_READINGS.items():
            got = gathered[reading][bl.minimums_key(p)]
            assert set(got) == {*power, *bl.NULL_CELLS}
            for name in (*power, *bl.NULL_CELLS):
                assert [(r["replicate"], r["echo"], r["half"]) for r in got[name]] == [
                    (r, r, half) for r in range(3)
                ]
            # Each half's cells drawn at its own sized magnitude.
            for name in power:
                want = sized["halves"][half]["cells"][name]["magnitude"]
                assert {r["m"] for r in got[name]} == {want}
            for name in nulls:
                assert {r["rate"] for r in got[name]} == {float(name.split("~r")[1])}

    def test_a_task_outside_the_table_or_under_two_commits_is_refused_and_writes_nothing(
        self, tmp_path: Path, lock: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        line = self._owed(tmp_path, lock, monkeypatch)[0]
        assert "--index 0 " in line
        records = Path(line.split("--out ")[1].split()[0])

        def written() -> list[str]:
            return sorted(p.name for p in records.iterdir()) if records.exists() else []

        for index in (driver.SIZING_REPLICATES, -1):
            with pytest.raises(SystemExit):
                self._run(line.replace("--index 0 ", f"--index {index} "), monkeypatch)
            assert written() == []

        def two(path: Path) -> str:
            return "def5678" if path.name == "study1_period_rule.py" else _HEAD

        monkeypatch.setattr(driver, "start_state", two)
        with pytest.raises(SystemExit):
            self._run(line, monkeypatch)
        assert written() == []
        monkeypatch.setattr(driver, "start_state", lambda path: _HEAD)
        # Round 10, I2: a draw during which a driver's code moved names no commit: the end check
        # refuses it and nothing is written.
        ended: list[tuple[str, str]] = []

        def moved(commit: str, path: Path) -> None:
            ended.append((commit, path.name))
            if path.name == "study1_period_rule.py":
                raise RuntimeError("the code moved during the draw")

        monkeypatch.setattr(driver, "unmoved", moved)
        with pytest.raises(SystemExit):
            self._run(line, monkeypatch)
        # Each driver the start check read is checked at the end, at the commit it named.
        assert written() == [] and {commit for commit, _ in ended} == {_HEAD}
        assert {name for _, name in ended} == {
            "study1_period_battery_calibration.py",
            "study1_battery_calibration.py",
            "study1_period_rule.py",
        }
        # Positive control: the same line under one commit, unmoved, writes its record.
        monkeypatch.setattr(driver, "unmoved", lambda commit, path: None)
        assert self._run(line, monkeypatch) == 0
        assert written() == ["size_r0000.json"]


# ---------------------------------------------------------------------------
# The background and the admission (the owner's decision of 2026-12-09, option 1; amendment
# 2026-12-09 (fourth entry))
# ---------------------------------------------------------------------------


def _old_tile_window(spec: Any, cell: Any, magnitude: float, x100: Any, seq: Any) -> Any:
    """The harness's tile at ``0fe13c8d``, verbatim but for its module prefix, its arm's mask
    inlined as ``mask_window`` drew it there."""
    sums = cal.event_trials(spec, cell, magnitude, x100, cal._child(seq, 0))
    window = cal.make_window(spec, sums)
    if cell.kind in cal.ARM:
        rng = np.random.default_rng(cal._child(seq, 1))
        n = window.trial_sums.shape[1]
        arm = cal.ARM[cell.kind]
        silent = rng.random((n,)) < (magnitude if arm == "outage" else 0.0)
        knock = rng.random(window.trial_sums.shape) < (magnitude if arm == "cell" else 0.0)
        keep = ~silent
        valid = ~knock[:, keep]
        window = cal.Window(
            t_start=window.t_start,
            duration_seconds=window.duration_seconds,
            egg_ids=tuple(e for e, k in zip(window.egg_ids, keep, strict=True) if k),
            trial_sums=np.where(valid, window.trial_sums[:, keep], np.nan).astype(np.float32),
            valid_mask=valid,
            out_of_bound=np.zeros_like(valid),
            roster_egg_ids=window.roster_egg_ids,
        )
    return window


def _sixty_five() -> Any:
    """Amendment 2026-12-09 (fourth entry)'s [V] probe's event: 65 eggs, the thinned geometry's cap,
    the families in turn."""
    eggs = tuple(range(1001, 1066))
    families = tuple(("PEAR_portable", "Mindsong", "Orion")[i % 3] for i in range(65))
    spec = cal.EventSpec(
        1, datetime(2005, 6, 1, 12, tzinfo=UTC), eggs, families, (None,) * 65, "diffuse_onset"
    )
    return spec, driver.PeriodGeometry(cal.Geometry("main_thinned", (spec,), {}), (1,))


class TestTheBackgroundAndTheAdmission:
    @pytest.mark.parametrize(
        ("name", "magnitude"),
        [
            ("null", 0.0),
            ("family:Orion", 0.3),
            ("missing_cell", 0.2),
            ("missing_outage", 0.5),
            ("missing_null_cell~r0.05", 0.05),
            ("missing_null_outage~r0.2", 0.2),
        ],
    )
    def test_a_tile_with_no_background_is_the_old_tile(self, name: str, magnitude: float) -> None:
        """Oracle: the harness's tile at ``0fe13c8d`` (:func:`_old_tile_window`)."""
        geometry = _geometry()
        spec = geometry.events[0]
        cell = cal.Cell.parse(name)
        seq = driver._seed(driver.slot(cell), 0, 0, 2, 0)
        new = driver.tile_window(spec, cell, magnitude, driver._x100(geometry, spec), seq)
        old = _old_tile_window(spec, cell, magnitude, driver._x100(geometry, spec), seq)
        assert new.egg_ids == old.egg_ids
        np.testing.assert_array_equal(new.valid_mask, old.valid_mask)
        np.testing.assert_array_equal(new.trial_sums, old.trial_sums)

    def test_the_built_admission_keeps_what_production_s_tile_rule_keeps(self) -> None:
        """Oracle: amendment 2026-12-09 (fourth entry)'s [V] measurement (2026-12-09) of
        production's ``period_rule.tile_passes`` on one 65-egg event of the thinned geometry, 20
        tiles a row at ``SeedSequence([7, rep])``: the per-cell arm at 0.20, 0.30, 0.35 and 0.95
        keeps 1.00, 0.55, 0.00 and 0.00 of them, the outage arm at 0.95 keeps 0.95. Each tile here
        goes through the harness's own reading and :func:`kept_block`, every schedule holding it."""
        from gcpsig.supervised import period_rule as pr

        spec, geometry = _sixty_five()
        read = driver._reader(geometry, battery=True)

        def keeps(kind: str, m: float) -> float:
            tiles = [
                driver._tile(
                    read,
                    driver.tile_window(
                        spec, cal.Cell(kind), m, [0.0] * 65, np.random.SeedSequence([7, rep])
                    ),
                )
                for rep in range(20)
            ]
            kept, out = driver.kept_block([[t] * pr.SCHEDULES_PER_BLOCK for t in tiles])
            assert len(kept) + out == 20
            return len(kept) / 20

        assert [keeps("missing_cell", m) for m in (0.20, 0.30, 0.35, 0.95)] == [
            1.0,
            0.55,
            0.0,
            0.0,
        ]
        assert keeps("missing_outage", 0.95) == 0.95

    def test_the_per_cell_arm_over_the_bar_leaves_every_block(self) -> None:
        # Amendment 2026-12-09 (fourth entry): an event tile over §4.2's 30% bar takes its position
        # out of every schedule; until 2026-12-09 the accumulator kept it, read on the network
        # feature alone.
        geometry = _geometry()
        magnitudes = {c.name: 0.05 for c in driver.POWER_CELLS} | {"missing_cell": 0.4}
        out = driver.run_shared(geometry, magnitudes, 0)["keep"]
        record = out["missing_cell"]
        assert record["blocks"] == 0 and record["events_left"] == 6
        assert "positions_left_out" not in record
        assert out["null"]["blocks"] == 6
        # With fewer than two blocks the battery's §6.9.4 refuses the set, so the replicate is
        # recorded unread, not read as a verdict (the coordinator's ruling of 2026-12-09): every
        # test unread at every level, nothing named, and evaluate_period's keys, so every reader
        # reads it; until 2026-12-09 such a set raised.
        assert record["timing_unread"] is True
        assert set(record) == set(out["null"]) | {"timing_unread"}
        assert {v for at in record["levels"].values() for v in at.values()} == {cal.UNREAD}
        assert record["timing_p"] is None and record["network_keep"] is None
        assert record["attribution"] == {"rule": None, "outcome": None, "mechanism": None}
        assert "timing_unread" not in out["null"]

    def test_the_threshold_is_where_the_battery_s_period_test_refuses(self) -> None:
        # Oracle: production's own refusal (period_battery.run_period_timing_test), which the
        # battery still raises on (battery_eval.evaluate_period is not changed).
        from gcpsig.supervised import period_rule as pr

        rng = np.random.default_rng(3)
        blocks = [rng.normal(size=(pr.SCHEDULES_PER_BLOCK, 4, 3)) for _ in range(3)]
        n = cal.TIMING_MIN_WINDOWS
        why = "unit test: the refusal of fewer than two blocks"
        with pytest.raises(ValueError):
            pb.run_period_timing_test(
                blocks[: n - 1], n_permutations=50, seed=1, exploratory_reason=why
            )
        pb.run_period_timing_test(blocks[:n], n_permutations=50, seed=1, exploratory_reason=why)

    def test_a_cell_of_unread_replicates_reads_no_power_and_says_how_many(self) -> None:
        geometry = _geometry()
        magnitudes = {c.name: 0.05 for c in driver.POWER_CELLS} | {"missing_cell": 0.4}
        rows = driver.run_shared(geometry, magnitudes, 0)["keep"]
        design = {"power_replicates": 2, "null_replicates": 2}
        sized = {"cells": {c.name: {"status": "sized"} for c in driver.POWER_CELLS}}
        # Each replicate's power rows as run_shared wrote them, and its null cells read as the
        # shared null row, so the null side has rows that do not carry the mark.
        power = {k: v for k, v in rows.items() if k != "null"}
        nulls = {c.name: rows["null"] for c in driver.CELLS["null"]}
        records = [{"task": {"replicate": r}, "cells": power | nulls} for r in range(2)]
        out = driver.compose(records, design, sized)
        cell = out["cells"]["missing_cell"]
        assert cell["timing_unread"] == {"count": 2, "n": 2, "rate": 1.0}
        assert cell["median_network_keep"] is None
        assert out["power"]["missing_cell"]["rate"] == 0.0
        assert "timing_unread" not in out["cells"]["null"]

    def test_a_background_reaches_the_event_and_shadow_tiles_and_counts_what_it_takes_out(
        self,
    ) -> None:
        geometry = _geometry()
        magnitudes = {c.name: 0.05 for c in driver.POWER_CELLS}
        bare = driver.run_shared(geometry, magnitudes, 0)["keep"]
        none = driver.run_shared(geometry, magnitudes, 0, background=cal.Background(0.0, 0.0))[
            "keep"
        ]
        # A stated background of nothing draws the design run's tiles, and counts nothing out.
        assert {
            c: {k: v for k, v in r.items() if k != "positions_left_out"} for c, r in none.items()
        } == bare
        assert {r["positions_left_out"] for r in none.values()} == {0}
        # A background over the bar on every tile takes every position out, the shadows' too:
        # the null cell's event tiles carry none of an arm, so only the background can.
        heavy = driver.run_shared(geometry, magnitudes, 0, background=cal.Background(0.4, 0.0))[
            "keep"
        ]
        assert heavy["null"]["blocks"] == 0
        assert heavy["null"]["positions_left_out"] == sum(geometry.tiles)
        # A light one reaches §6.9.4, which reads the null's missing trials.
        light = driver.run_shared(geometry, magnitudes, 0, background=cal.Background(0.02, 0.0))[
            "keep"
        ]
        assert light["null"]["blocks"] == 6 and light["null"]["positions_left_out"] == 0
        assert light["null"]["timing_p"] != bare["null"]["timing_p"]

    def test_a_design_s_background_reaches_its_tasks_records(self) -> None:
        design: dict[str, Any] = driver.design_record(
            _geometry(),
            central_sha256="x" * 64,
            calendar_sha256=None,
            background=cal.Background(0.01, 0.02),
        )
        assert driver.background_of(design) == cal.Background(0.01, 0.02)
        assert "background" not in driver.design_record(
            _geometry(), central_sha256="x" * 64, calendar_sha256=None
        )
        driver.read_design(design)
        sized = {
            "cells": {c.name: {"magnitude": 0.05, "status": "sized"} for c in driver.POWER_CELLS}
        }
        missing = next(t for t in driver.tasks(design, "main") if t.part == "missing")
        doc = driver.run_task(missing, design, sized)
        assert doc["background"] == {"cell": 0.01, "outage": 0.02}
        assert all("positions_left_out" in r for r in doc["cells"].values())


# --- amendment 2026-12-09, first entry: the period rule's two halves, each on its own statistic
# ------------


def _two_half_design(**counts: int) -> dict[str, Any]:
    """A design naming both halves' floors, as §9.4's lock-in writes it."""
    design: dict[str, Any] = driver.design_record(
        _geometry(),
        central_sha256="x" * 64,
        calendar_sha256=None,
        keep_floor=2e-6,
        flip_floor=3e-6,
        **counts,
    )
    return design


def _two_half_sized() -> dict[str, Any]:
    """A two-half sizing as the ``size`` step writes it: 0.05 on the sign-keeping half, 0.07 on
    the sign-flipping half."""
    return {
        "halves": {
            h: {"cells": {c.name: {"magnitude": m, "status": "sized"} for c in driver.POWER_CELLS}}
            for h, m in (("keep", 0.05), ("flip", 0.07))
        }
    }


def _row(verdict: str) -> dict[str, Any]:
    """A period record's row, every test at ``verdict`` and no mechanism named."""
    return {
        "blocks": 6,
        "events_left": 0,
        "network_keep": 1e-6,
        **dict.fromkeys(driver.TESTS, verdict),
        "timing_p": 0.5,
        "attribution": {"rule": None, "outcome": None, "mechanism": None},
    }


class TestEachHalfIsReadOnItsOwnStatistic:
    """Amendment 2026-12-09 (first entry): where the period rule carries, the archive run
    reads the battery on the half that carries, so "each half is calibrated on its own statistic,
    its injections sized to its own floor", and "The nulls are drawn once and read on both
    halves." Oracles: the decided text, read through ``run_task``, the step the lock-in's task
    lines run. The battery is spied on at its one call (``evaluate``), so which half each record
    reads and on which accumulator is seen directly, and ``tile_window`` at the draw, so each
    cell's magnitude is seen. A design naming no sign-flipping floor is a design run's, its records
    as they were."""

    @pytest.fixture
    def spied(self, monkeypatch: pytest.MonkeyPatch) -> dict[str, list[Any]]:
        seen: dict[str, list[Any]] = {"evaluate": [], "draw": []}
        real_tile = driver.tile_window

        def evaluate(
            acc: Any,
            geometry: Any,
            seed_parts: Any,
            *,
            half: str = "keep",
            minimums: Any = None,
        ) -> dict[str, Any]:
            seen["evaluate"].append((half, id(acc), tuple(seed_parts)))
            return {"half": half, "acc": id(acc)}

        def tile(spec: Any, cell: Any, m: float, *args: Any, **kwargs: Any) -> Any:
            seen["draw"].append((cell.name, m))
            return real_tile(spec, cell, m, *args, **kwargs)

        monkeypatch.setattr(driver, "evaluate", evaluate)
        monkeypatch.setattr(driver, "tile_window", tile)
        return seen

    def test_a_design_naming_the_flip_floor_reads_both_halves(self) -> None:
        one: dict[str, Any] = driver.design_record(
            _geometry(), central_sha256="x" * 64, calendar_sha256=None
        )
        assert one["half"] == "keep" and "halves" not in one and "flip_floor" not in one
        two = _two_half_design()
        assert two["halves"] == ["keep", "flip"] and two["flip_floor"] == 3e-6
        assert "half" not in two
        driver.read_design(two)
        assert driver.halves_of(one) == ("keep",) and driver.halves_of(two) == ("keep", "flip")
        # A design whose halves are not its floors' is not this code's.
        for edited in ({**two, "flip_floor": None}, {**one, "halves": ["keep", "flip"]}):
            with pytest.raises(ValueError):
                driver.read_design(edited)
        driver.configure(two)
        assert driver.RUN["flip_floor"] == 3e-6
        driver.configure(one)
        assert "flip_floor" not in driver.RUN

    def test_the_table_runs_each_half_s_shared_tasks_and_each_null_once(self) -> None:
        table = driver.tasks(_two_half_design(power_replicates=3, null_replicates=5), "main")
        shared = [(t.half, t.replicate) for t in table if t.part == "shared"]
        assert shared == [("keep", r) for r in range(5)] + [("flip", r) for r in range(3)]
        missing = [t for t in table if t.part == "missing"]
        assert {t.half for t in missing} == {None} and len(missing) == 5 * 6
        assert len({t.name for t in table}) == len(table)
        # A one-half design's tasks are named and recorded as the design runs' were.
        assert driver.Task("shared", 7).name == "shared_r0007"
        assert driver.Task("shared", 7).as_json() == {
            "part": "shared",
            "replicate": 7,
            "cell": None,
        }
        assert driver.Task("shared", 7, half="flip").name == "shared_r0007_flip"

    def test_the_sign_keeping_half_s_task_reads_the_plain_null_on_both_halves(
        self, spied: dict[str, list[Any]]
    ) -> None:
        design = _two_half_design()
        driver.configure(design)
        record = driver.run_task(driver.Task("shared", 0, half="keep"), design, _two_half_sized())
        halves = record["halves"]
        power = {c.name for c in driver.POWER_CELLS}
        assert set(halves) == {"keep", "flip"} and "cells" not in record
        assert set(halves["keep"]) == power | {"null"} and set(halves["flip"]) == {"null"}
        assert {r["half"] for r in halves["keep"].values()} == {"keep"}
        # One draw, read on both halves: the flip half's null is the keep half's accumulator.
        assert halves["flip"]["null"] == {"half": "flip", "acc": halves["keep"]["null"]["acc"]}
        assert {m for name, m in spied["draw"] if name in power} == {0.05}
        assert record["task"] == {"part": "shared", "replicate": 0, "cell": None, "half": "keep"}

    def test_the_sign_flipping_half_s_task_draws_its_own_magnitudes_and_no_null(
        self, spied: dict[str, list[Any]]
    ) -> None:
        design = _two_half_design()
        driver.configure(design)
        record = driver.run_task(driver.Task("shared", 0, half="flip"), design, _two_half_sized())
        power = {c.name for c in driver.POWER_CELLS}
        assert set(record["halves"]) == {"flip"} and set(record["halves"]["flip"]) == power
        assert {r["half"] for r in record["halves"]["flip"].values()} == {"flip"}
        assert {m for name, m in spied["draw"] if name in power} == {0.07}
        null_slot = (driver.slot(cal.Cell("null")), 0)
        assert null_slot not in {parts for _, _, parts in spied["evaluate"]}

    def test_a_missing_null_is_drawn_once_and_read_on_both_halves(
        self, spied: dict[str, list[Any]]
    ) -> None:
        design = _two_half_design()
        driver.configure(design)
        cell = "missing_null_outage~r0.2"
        record = driver.run_task(driver.Task("missing", 0, cell), design, _two_half_sized())
        halves = record["halves"]
        assert set(halves) == {"keep", "flip"}
        assert halves["keep"][cell]["acc"] == halves["flip"][cell]["acc"]
        assert [h for h, _, _ in spied["evaluate"]] == ["keep", "flip"]

    def test_a_one_half_design_s_records_are_the_design_runs(
        self, spied: dict[str, list[Any]]
    ) -> None:
        design = driver.design_record(_geometry(), central_sha256="x" * 64, calendar_sha256=None)
        sized = {"cells": _two_half_sized()["halves"]["keep"]["cells"]}
        record = driver.run_task(driver.Task("shared", 0), design, sized)
        assert "halves" not in record
        assert set(record["cells"]) == {c.name for c in driver.POWER_CELLS} | {"null"}
        assert record["task"] == {"part": "shared", "replicate": 0, "cell": None}
        assert {h for h, _, _ in spied["evaluate"]} == {"keep"}

    def test_the_battery_is_run_on_the_half_it_is_given(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        seen: list[str] = []

        def battery(acc: Any, **kwargs: Any) -> dict[str, Any]:
            seen.append(kwargs["half"])
            return {}

        class Blocks:
            def timing_vectors(self) -> list[int]:
                return [0, 1]

        monkeypatch.setattr(driver.be, "evaluate_period", battery)
        for half in ("keep", "flip"):
            driver.evaluate(Blocks(), _geometry(), (0, 0), half=half)
        assert seen == ["keep", "flip"]

    def test_one_sizing_draw_serves_both_halves(self, monkeypatch: pytest.MonkeyPatch) -> None:
        seen: list[tuple[str, int]] = []
        real = pb.period_stratum_statistic

        def statistic(stratum: Any, half: Any, *, depth: int) -> float | None:
            seen.append((half, id(stratum)))
            return real(stratum, half, depth=depth)

        monkeypatch.setattr(driver.pb, "period_stratum_statistic", statistic)
        design = _two_half_design()
        driver.configure(design)
        record = driver.run_task(driver.Task("size", 0), design, None)
        by_half = record["values_by_half"]
        assert set(by_half) == {"keep", "flip"} and "values" not in record
        # Every (cell, grid point) read on both halves, from the one stratum of the one draw.
        assert [h for h, _ in seen] == ["keep", "flip"] * (len(seen) // 2)
        assert all(seen[i][1] == seen[i + 1][1] for i in range(0, len(seen), 2))
        assert len(seen) == 2 * len(driver.POWER_CELLS) * driver.GRID_POINTS
        assert by_half["keep"] != by_half["flip"]

    def test_compose_reads_the_half_it_is_asked_for(self) -> None:
        design = _two_half_design(power_replicates=2, null_replicates=2)
        driver.configure(design)
        sized = _two_half_sized()
        power = [c.name for c in driver.POWER_CELLS]
        docs = []
        for t in driver.tasks(design, "main"):
            halves: dict[str, Any]
            if t.half == "flip":  # every power cell detected on the flip half only
                halves = {"flip": {n: _row("consistent") for n in power}}
            elif t.half == "keep":
                null = {"null": _row("not_supported")}
                halves = {"keep": {**{n: _row("not_supported") for n in power}, **null}}
                halves["flip"] = null
            else:
                halves = {h: {str(t.cell): _row("not_supported")} for h in driver.HALVES}
            docs.append({"task": t.as_json(), "halves": halves})
        keep = driver.compose(docs, design, sized, half="keep")
        flip = driver.compose(docs, design, sized, half="flip")
        assert {v["rate"] for v in keep["power"].values()} == {0.0}
        assert {v["rate"] for v in flip["power"].values()} == {1.0}
        assert flip["cells"]["null"]["replicates"] == 2
        assert flip["sizing"] == sized["halves"]["flip"]["cells"]
