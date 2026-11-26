"""§9.4's battery calibration on the period rule's windows (``scripts/study1_period_battery_calibration.py``).

Oracles: the exact binomial for the two-stage rule; the central calibration's draws for the tiles'
common random numbers; a power law for the sizing interpolation; an independent loop over the
production primitives for one replicate; and the real task table composed from fake records.
"""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest

from gcpsig.alternatives import period_battery as pb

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
        sized = driver.compose_sizing(records)
        name = driver.POWER_CELLS[0].name
        assert sized[name]["medians"][0] == pytest.approx(driver.KEEP_FLOOR * 2 / 6)


def _independent_null(geometry: Any, replicate: int) -> dict[str, Any]:
    """The plain null's record from the production primitives, by a loop of the test's own."""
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
    return driver.evaluate(acc, geometry, (driver.slot(null), replicate))  # type: ignore[no-any-return]


class TestOneReplicate:
    def test_the_shared_replicate_holds_every_cell_and_its_null_is_the_primitives(self) -> None:
        geometry = _geometry()
        magnitudes = {c.name: 0.05 for c in driver.POWER_CELLS}
        out = driver.run_shared(geometry, magnitudes, 0)
        assert set(out) == {c.name for c in driver.POWER_CELLS} | {"null"}
        assert out["null"] == _independent_null(geometry, 0)
        assert out["null"]["blocks"] == 6
        assert out["null"]["timing_archive"] == "not_supported"

    def test_a_missing_arm_can_leave_positions_and_reads_its_metrics(self) -> None:
        geometry = _geometry()
        out = driver.run_missing(geometry, cal.Cell("missing_null_outage", rate=0.2), 0)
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
        design = _design(tmp_path)
        driver.read_design(design)
        with pytest.raises(ValueError):
            driver.read_design(dict(design, keep_floor=1e-5))

    def test_the_geometry_is_the_calendars_events(self) -> None:
        raw = cal.geometry_to_json(_geometry().geometry)
        central = {"geometries": [raw]}
        got = driver.period_geometry(central, {103: 4, 101: 2})
        assert [e.event_id for e in got.events] == [101, 103] and got.tiles == (2, 4)
        with pytest.raises(ValueError):
            driver.period_geometry(central, {999: 1})
