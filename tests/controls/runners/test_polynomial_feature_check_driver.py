"""Amendment 2026-12-10 ([G-2])'s check driver (``scripts/study1_polynomial_feature_check.py``).

The check runs each in-memory harness's replicate in both forms and reads every verdict equal. Its
two instruments must fire, and its comparison must catch what it says it catches; those are what is
tested here. The harnesses' own agreement at their small test geometries is
``test_polynomial_feature_harnesses.py``.

**Oracles.**
- *The comparison*: records planted by hand, each with one known difference.
- *The summary*: rows planted by hand, a harness's 20, one property broken at a time.
- *The instruments*: a toy harness computing its features through the bridges, and one that ignores
  the form it is given; the first must be counted both ways and read equal, the second read as not
  instrumented. The features compared are counted by hand from the windows drawn.
- *The task table*: the amendment's 20 a harness, the XOR ablation's one task of 20 simulations.
- *§9.4's period inputs* (:class:`TestThePeriodInputs`): ``study1_period_battery_calibration``'s own
  plan step, run in this process, for the plan the check writes; ``read_design`` for a plan this
  code writes; the 2026-11-28 design run's plan, read on Vanda (sha256 ``432b0ee9…``), for the stale
  shape, which differs from what the plan step writes on its own inputs in one leaf,
  ``grid_range["missing_cell"]``, and for that design's seed (2026112650) and tiles (23,291 of 465
  events). Each guard is driven through the step that calls it, with a spy standing for the work it
  guards, so a guard removed from its call site fails here.
- *The summary across runs* (:class:`TestTheSummaryReadsEachHarnessFromItsRun`): rows planted by
  hand in two run directories; ``git diff --name-only`` between two fixed commits of this
  repository's history for the code check; a source written by hand for the walk.
"""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import subprocess
import sys
import tarfile
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any, ClassVar

import numpy as np
import pytest

from gcpsig.controls.runners.phase4_enrichment_control import (
    MAIN_SET_CALENDAR_SHA256,
    load_main_set_calendar,
)
from gcpsig.controls.runners.power_sweep import _windows_from_trial_sums
from gcpsig.paths import polynomial_feature as poly
from gcpsig.paths.features import stack_window_features

_SCRIPT = Path(__file__).parents[3] / "scripts" / "study1_polynomial_feature_check.py"


def _load() -> ModuleType:
    name = "study1_polynomial_feature_check"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


chk = _load()
II, P = poly.FEATURE_FORM_IISIGNATURE, poly.FEATURE_FORM_POLYNOMIAL


class TestTheComparison:
    BASE: ClassVar[dict[str, Any]] = {
        "rejects": True,
        "carrier": "keep",
        "count": 3,
        "statistic": 2.0e-4,
        "p_keep": 0.04,
        "level_p_values": [0.5, 0.01],
        "subsets": [["a", "b"]],
        "feature_form": "iisignature",
        "provenance": {"host": "x"},
    }

    def _with(self, **changes: Any) -> dict[str, Any]:
        out: dict[str, Any] = json.loads(json.dumps({**self.BASE, **changes}))
        return out

    def test_equal_records_have_no_unequal_leaf(self) -> None:
        c = chk.compare(self.BASE, self._with())
        assert c.unequal == [] and c.floats == 4 and c.floats_unequal == 0
        assert c.p_values == 3 and c.p_values_unequal == 0

    @pytest.mark.parametrize(
        ("change", "path"),
        [
            ({"rejects": False}, ".rejects"),
            ({"carrier": "flip"}, ".carrier"),
            ({"count": 4}, ".count"),
            ({"subsets": [["a", "c"]]}, ".subsets[0][1]"),
            ({"subsets": [["a", "b"], ["c"]]}, ".subsets"),
        ],
    )
    def test_a_verdict_count_or_subset_that_moved_is_unequal(
        self, change: dict[str, Any], path: str
    ) -> None:
        c = chk.compare(self.BASE, self._with(**change))
        assert [u["path"] for u in c.unequal] == [path]

    def test_a_key_only_one_record_has_is_unequal(self) -> None:
        other = self._with()
        del other["carrier"]
        assert [u["path"] for u in chk.compare(self.BASE, other).unequal] == [".carrier"]

    def test_a_statistic_that_moved_is_measured_not_unequal(self) -> None:
        c = chk.compare(self.BASE, self._with(statistic=2.0e-4 * (1 + 1e-12)))
        assert c.unequal == [] and c.floats_unequal == 1
        assert c.max_relative == pytest.approx(1e-12, rel=1e-3)
        assert c.max_relative_at == ".statistic"

    def test_a_p_that_moved_is_counted_with_both_values(self) -> None:
        c = chk.compare(self.BASE, self._with(level_p_values=[0.5, 0.02]))
        assert c.unequal == [] and c.p_values_unequal == 1
        assert c.p_unequal == [{"path": ".level_p_values[1]", "a": 0.01, "b": 0.02}]

    def test_the_form_and_provenance_are_not_compared(self) -> None:
        other = self._with(feature_form="polynomial", provenance={"host": "y"})
        assert chk.compare(self.BASE, other).unequal == []

    def test_a_bool_is_a_verdict_not_a_float_and_nan_strings_are_floats(self) -> None:
        assert chk.compare({"x": 1.0}, {"x": True}).unequal != []
        c = chk.compare({"x": "nan"}, {"x": "nan"})
        assert c.unequal == [] and c.floats == 1 and c.floats_unequal == 0


def _row(harness: str, replicate: int, **changes: Any) -> dict[str, Any]:
    record = {"rejects": True, "statistic": 1.0, "p": 0.02}
    other = {**record, **changes.pop("other", {})}
    row: dict[str, Any] = {
        "harness": harness,
        "replicate": replicate,
        "records": {II: record, P: other},
        "features": {"vectors": 5, "calls": 1, "by_depth": {}},
        "polynomial_run": {"polynomial_rows": 5, "iisignature_calls": 0},
        "wall_s_by_form": {II: 2.0, P: 1.0},
    }
    row.update(changes)
    return row


class TestTheSummary:
    NAME = "directional_cells"

    def _rows(self, n: int = 20, **broken: Any) -> list[dict[str, Any]]:
        rows = [_row(self.NAME, r) for r in range(n)]
        if broken:
            rows[7] = _row(self.NAME, 7, **broken)
        return rows

    def _read(self, rows: list[dict[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = chk.summarise(rows)["harnesses"][self.NAME]
        return out

    def test_twenty_equal_instrumented_replicates_read_equal(self) -> None:
        h = self._read(self._rows())
        assert (h["tasks"], h["complete"], h["instrumented"], h["verdicts_equal"]) == (
            20,
            True,
            True,
            True,
        )
        assert h["features"]["vectors"] == 100 and h["wall_s_by_form"][II]["total"] == 40.0

    def test_one_verdict_apart_is_not_equal(self) -> None:
        h = self._read(self._rows(other={"rejects": False}))
        assert h["verdicts_equal"] is False
        assert h["unequal_leaves"] == [{"replicate": 7, "path": ".rejects", "a": True, "b": False}]

    def test_nineteen_replicates_are_not_the_check(self) -> None:
        h = self._read(self._rows(19))
        assert (h["complete"], h["verdicts_equal"]) == (False, False)

    @pytest.mark.parametrize(
        "broken",
        [
            {"features": {"vectors": 0, "calls": 0, "by_depth": {}}},
            {"polynomial_run": {"polynomial_rows": 0, "iisignature_calls": 3}},
        ],
    )
    def test_a_harness_neither_form_reached_is_not_instrumented(
        self, broken: dict[str, Any]
    ) -> None:
        rows = [_row(self.NAME, r, **broken) for r in range(20)]
        h = self._read(rows)
        assert (h["instrumented"], h["verdicts_equal"]) == (False, False)

    def test_a_p_apart_is_reported_and_leaves_the_verdicts_equal(self) -> None:
        h = self._read(self._rows(other={"p": 0.03}))
        assert h["verdicts_equal"] is True
        assert (h["p_values"], h["p_values_unequal"]) == (20, 1)
        assert h["p_unequal"] == [{"replicate": 7, "path": ".p", "a": 0.02, "b": 0.03}]

    def test_the_check_passes_only_when_every_harness_does(self) -> None:
        rows = [_row(h.name, r) for h in chk.HARNESSES for r in range(h.replicates)]
        assert chk.summarise(rows)["every_harness_equal"] is True
        assert chk.summarise(rows[1:])["every_harness_equal"] is False


def test_the_table_is_twenty_replicates_a_harness_and_one_xor_task() -> None:
    table = chk.task_table()
    assert len(table) == 10 * 20 + 1
    for h in chk.HARNESSES:
        assert [r for name, r in table if name == h.name] == list(range(h.replicates))
    assert chk._BY_NAME["xor_ablation"].replicates == 1
    assert len({h.name for h in chk.HARNESSES}) == len(chk.SLOT) == 11
    assert set(chk.SLOT) == {h.name for h in chk.HARNESSES}
    assert len(set(chk.SLOT.values())) == 11


class TestTheInstrumentsFire:
    """Through ``run_one``: a toy harness drawing windows of two durations and computing their
    features through the window bridge in the form it is given."""

    SHAPES = ((60, 3), (300, 2))

    @staticmethod
    def _windows(r: int) -> list[Any]:
        out: list[Any] = []
        for i, (seconds, n) in enumerate(TestTheInstrumentsFire.SHAPES):
            sums = np.random.default_rng([r, i]).binomial(200, 0.5, (seconds, n, 6))
            out.extend(_windows_from_trial_sums(sums.astype(np.float32)))
        return out

    def _harness(self, *, honours_form: bool) -> Any:
        def run(r: int, form: str, inputs: Any) -> dict[str, Any]:
            windows = self._windows(r)
            features = poly.stack_features(
                windows, tau=3, depth=5, form=form if honours_form else II
            )
            return {"rejects": bool(features[0, 1] > 0), "statistic": float(features.sum())}

        return chk.Harness("toy", "§0 toy", run, replicates=1)

    def _run(self, monkeypatch: pytest.MonkeyPatch, *, honours_form: bool) -> dict[str, Any]:
        harness = self._harness(honours_form=honours_form)
        monkeypatch.setattr(chk, "_BY_NAME", {"toy": harness})
        monkeypatch.setattr(chk, "task_table", lambda: [("toy", 0)])
        row: dict[str, Any] = chk.run_one(0, None)
        return row

    def test_a_harness_reaching_the_form_is_compared_and_counted(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        row = self._run(monkeypatch, honours_form=True)
        n = sum(k for _, k in self.SHAPES)
        assert row["features"]["vectors"] == n and row["features"]["calls"] == 1
        assert row["polynomial_run"] == {"polynomial_rows": n, "iisignature_calls": 0}
        worst = row["features"]["by_depth"]["5"]
        assert worst["compared"] == n * (4**6 - 4) // 3
        assert 0 < worst["term_scale_relative"] < 1e-11
        assert chk.compare(row["records"][II], row["records"][P]).unequal == []

    def test_a_harness_ignoring_the_form_is_read_as_not_instrumented(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        row = self._run(monkeypatch, honours_form=False)
        assert row["polynomial_run"]["polynomial_rows"] == 0
        assert row["polynomial_run"]["iisignature_calls"] > 0
        assert row["features"]["vectors"] == sum(k for _, k in self.SHAPES)

    def test_the_instruments_leave_the_bridges_as_they_were(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def bridges() -> tuple[Any, ...]:
            return tuple(
                vars(poly)[name]
                for name in (
                    "stack_window_features",
                    "window_feature",
                    "subpath_expected_signature",
                    "polynomial_features",
                )
            )

        before = bridges()
        self._run(monkeypatch, honours_form=True)
        assert bridges() == before
        assert before[0] is stack_window_features


# ---------------------------------------------------------------------------
# §9.4's period inputs
# ---------------------------------------------------------------------------

pbc = chk.pbc
cal = pbc.cal
_ROOT = Path(__file__).resolve().parents[3]
#: The 2026-11-28 period design run's ``grid_range``, read from its plan on Vanda (sha256
#: ``432b0ee9…``): the one leaf in which that plan differs from what the plan step writes now.
_GRID_RANGE_2026_11_28: dict[str, list[float]] = {
    "family": [0.001, 4.0],
    "population": [0.0002, 1.0],
    "category": [1e-06, 0.5],
    "missing_cell": [0.001, 0.95],
    "missing_outage": [0.005, 0.95],
}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _toy_geometry() -> Any:
    """Three events of eight eggs, a tile each, both families and every category: the period
    driver's own test geometry, cut to three events as its cell-top tests cut it."""
    categories = ("synchronous_broadcast", "diffuse_onset", "low_broadcast")
    events = []
    for k in range(3):
        eggs = tuple(range(10 * k + 1, 10 * k + 9))
        events.append(
            cal.EventSpec(
                event_id=100 + k,
                t_start=datetime(2006, 3, 1 + k, 12, tzinfo=UTC),
                eggs=eggs,
                families=("Mindsong",) * 4 + ("Orion",) * 4,
                units=tuple((e, 1.0 * e, 2.0) for e in eggs),
                category=categories[k],
            )
        )
    units = {u: 0.5 + 0.01 * u[0] for e in events for u in e.units}
    return pbc.PeriodGeometry(
        cal.Geometry("main_thinned", tuple(events), {100.0: units, 50.0: units, 200.0: units}),
        (1, 1, 1),
    )


def _design() -> dict[str, Any]:
    """A plan the period driver's own ``design_record`` writes, as its plan step does."""
    design: dict[str, Any] = pbc.design_record(
        _toy_geometry(),
        central_sha256="c" * 64,
        calendar_sha256=None,
        sizing_replicates=2,
        power_replicates=4,
        null_replicates=4,
    )
    return design


def _stale(design: dict[str, Any]) -> dict[str, Any]:
    """``design`` in the 2026-11-28 shape: its ``grid_range`` that design's."""
    stale: dict[str, Any] = json.loads(json.dumps(design))
    stale["grid_range"] = json.loads(json.dumps(_GRID_RANGE_2026_11_28))
    return stale


def _sized(design: dict[str, Any], *, drop: str | None = None) -> dict[str, Any]:
    """A sizing naming ``design`` by its digest, as the ``size`` step writes it; ``drop`` leaves a
    power cell out."""
    return {
        "commit": "c" * 40,
        "design_sha256": pbc.design_digest(design),
        "cells": {
            c.name: {"magnitude": 0.05, "status": "sized", "grid": [], "medians": []}
            for c in pbc.cells_of(design["cells"])["power"]
            if c.name != drop
        },
    }


def _write(path: Path, doc: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def _inputs(tmp_path: Path, design: dict[str, Any], sized: dict[str, Any]) -> Any:
    other = _write(tmp_path / "in" / "other.json", {})
    return chk.Inputs(
        calendar=other,
        battery_plan=other,
        battery_sized=other,
        period_battery_plan=_write(tmp_path / "in" / "period_plan.json", design),
        period_battery_sized=_write(tmp_path / "in" / "period_sized.json", sized),
    )


@pytest.fixture
def fresh(monkeypatch: pytest.MonkeyPatch) -> None:
    """A fresh process's period driver and check: ``configure`` updates the first's state in place,
    and the check caches what it reads."""
    monkeypatch.setattr(
        pbc, "RUN", {"c_phi": pbc.C_PHI, "keep_floor": pbc.KEEP_FLOOR, "seed": pbc.SEED}
    )
    monkeypatch.setattr(pbc, "CELLS", {"power": pbc.POWER_CELLS, "null": pbc.NULL_CELLS})
    monkeypatch.setattr(pbc, "FEATURE", {"form": II})
    monkeypatch.setattr(chk, "_CACHE", {})


def _spy_on_the_replicate(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, ...]]:
    """Stand a spy for the period driver's ``run_task``: what a guard before it would spare."""
    calls: list[tuple[Any, ...]] = []

    def run_task(task: Any, design: Any, sized: Any) -> dict[str, Any]:
        calls.append((task, dict(design), sized))
        return {"task": task.as_json()}

    monkeypatch.setattr(pbc, "run_task", run_task)
    return calls


@pytest.mark.usefixtures("fresh")
class TestThePeriodInputs:
    """§9.4's period harness reads only a plan and sizing this code wrote for each other.

    The first run's 20 tasks of the harness failed in ``read_design`` on the 2026-11-28 plan (Vanda
    job 1736497). The guard now runs where the plan is recorded and where a replicate starts, each
    driven here through its own step against what it must refuse, with a spy for the work behind it
    so that removing it from its call site fails the test (``docs/testing_instructions.md`` §2.5).
    """

    def test_a_plan_this_code_writes_and_its_sizing_run_both_forms_through_the_task_path(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Through ``run_one``, as a task runs: ``read_design`` accepts the plan in both forms, the
        shared replicate holds every power cell and the null, every verdict is equal, and both
        instruments fire. The bootstrap count is cut for speed (the design's, read back by
        ``read_design`` from the same module); the timing test's B is the floor, which it enforces."""
        monkeypatch.setattr(pbc, "N_BOOT", 200)
        design = _design()
        inputs = _inputs(tmp_path, design, _sized(design))
        row = chk.run_one(chk.task_table().index(("battery_period", 0)), inputs)
        through_ii, through_poly = row["records"][II], row["records"][P]
        assert through_ii["task"] == {"part": "shared", "replicate": 0, "cell": None}
        assert set(through_ii["cells"]) == {c.name for c in pbc.POWER_CELLS} | {"null"}
        assert (through_ii["feature_form"], through_poly["feature_form"]) == (II, P)
        assert chk.compare(through_ii, through_poly).unequal == []
        assert row["features"]["vectors"] > 0 and row["polynomial_run"]["polynomial_rows"] > 0

    def test_the_pair_this_code_wrote_reaches_the_replicate_at_the_check_s_seed_and_form(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The mirror of the refusals below: the guard passes what it should."""
        calls = _spy_on_the_replicate(monkeypatch)
        design = _design()
        sized = _sized(design)
        chk.run_battery_period(3, P, _inputs(tmp_path, design, sized))
        expected = design | {"seed": chk.SEED + chk.SLOT["battery_period"], "feature_form": P}
        assert calls == [(pbc.Task("shared", 3), expected, sized)]

    @pytest.mark.parametrize(
        "pair", ["the_2026_11_28_plan", "a_sizing_of_another_plan", "a_cell_unsized"]
    )
    def test_a_pair_this_code_did_not_write_for_each_other_is_refused_before_any_draw(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pair: str
    ) -> None:
        """``the_2026_11_28_plan``: the stale plan beside a sizing naming it, as the first run read
        them. ``a_sizing_of_another_plan``: a plan written now beside that sizing, whose digest names
        the old plan. ``a_cell_unsized``: a sizing of this plan lacking a power cell."""
        calls = _spy_on_the_replicate(monkeypatch)
        design = _design()
        if pair == "the_2026_11_28_plan":
            design, sized = _stale(design), _sized(_stale(design))
        elif pair == "a_sizing_of_another_plan":
            sized = _sized(_stale(design))
        else:
            sized = _sized(design, drop="missing_outage")
        with pytest.raises(ValueError):
            chk.run_battery_period(0, II, _inputs(tmp_path, design, sized))
        assert calls == []

    def _plan_argv(self, tmp_path: Path, design: Any, sized: Any, *extra: str) -> list[str]:
        calendar = _write(tmp_path / "in" / "calendar.json", {"events": []})
        other = _write(tmp_path / "in" / "other.json", {})
        return [
            "plan",
            "--out",
            str(tmp_path / "run"),
            "--calendar",
            str(calendar),
            "--battery-plan",
            str(other),
            "--battery-sized",
            str(other),
            "--period-battery-plan",
            str(_write(tmp_path / "in" / "period_plan.json", design)),
            "--period-battery-sized",
            str(_write(tmp_path / "in" / "period_sized.json", sized)),
            *extra,
        ]

    @pytest.mark.parametrize("pair", ["the_2026_11_28_plan", "a_sizing_of_another_plan"])
    def test_the_plan_step_refuses_a_pair_this_code_did_not_write_and_writes_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pair: str
    ) -> None:
        monkeypatch.setattr(
            chk, "MAIN_SET_CALENDAR_SHA256", hashlib.sha256(b'{"events": []}').hexdigest()
        )
        design = _design()
        stale = _stale(design)
        plan, sized = (
            (stale, _sized(stale)) if pair == "the_2026_11_28_plan" else (design, _sized(stale))
        )
        with pytest.raises(ValueError):
            chk.main(self._plan_argv(tmp_path, plan, sized))
        assert not (tmp_path / "run" / chk.PLAN_FILE).exists()

    def test_the_plan_step_records_a_current_pair_by_sha256_and_the_harnesses_it_runs(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.setattr(
            chk, "MAIN_SET_CALENDAR_SHA256", hashlib.sha256(b'{"events": []}').hexdigest()
        )
        design = _design()
        argv = self._plan_argv(tmp_path, design, _sized(design), "--harness", "battery_period")
        assert chk.main(argv) == 0
        doc = json.loads((tmp_path / "run" / chk.PLAN_FILE).read_text(encoding="utf-8"))
        for name in ("period_battery_plan", "period_battery_sized"):
            entry = doc["inputs"][name]
            assert entry["sha256"] == _sha(Path(entry["path"]))
        assert (doc["harnesses"], doc["tasks"]) == (["battery_period"], 20)
        capsys.readouterr()
        assert chk.main(["indices", "--out", str(tmp_path / "run")]) == 0
        assert capsys.readouterr().out.split() == [str(k) for k in range(20, 40)]

    def test_period_plan_refuses_another_central_plan_before_the_plan_step_runs(
        self, tmp_path: Path
    ) -> None:
        """With the pin removed, the period driver's own step would run and refuse the calendar,
        a ``CalledProcessError``: the two refusals differ by type (§2.6)."""
        central = _write(tmp_path / "central.json", {"geometries": []})
        calendar = _write(tmp_path / "calendar.json", {"events": []})
        argv = ["period-plan", "--out", str(tmp_path / "run")]
        with pytest.raises(ValueError):
            chk.main([*argv, "--central-plan", str(central), "--calendar", str(calendar)])
        assert not (tmp_path / "run" / chk.PERIOD_DIR / chk.PLAN_FILE).exists()

    def test_the_pinned_central_plan_reaches_the_period_battery_s_own_step(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The mirror: a central plan holding the pin is handed to the step, which then refuses
        this calendar, not the pinned one, and writes nothing."""
        central = _write(tmp_path / "central.json", {"geometries": []})
        calendar = _write(tmp_path / "calendar.json", {"events": []})
        monkeypatch.setattr(chk, "PERIOD_CENTRAL_PLAN_SHA256", _sha(central))
        argv = ["period-plan", "--out", str(tmp_path / "run")]
        with pytest.raises(subprocess.CalledProcessError):
            chk.main([*argv, "--central-plan", str(central), "--calendar", str(calendar)])
        assert not (tmp_path / "run" / chk.PERIOD_DIR / chk.PLAN_FILE).exists()


_SNAPSHOT = _ROOT / "data" / "registry" / "pred_formal_2026-09-26.html"
_SIZING = _ROOT / "scripts" / "study1_phase4_control_sizing.py"


@pytest.fixture(scope="module")
def registered_calendar(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The calendar file the calendar step writes from the pinned snapshot, at this code: the
    twin of ``test_period_reading.py``'s, skipped where the snapshot is absent, as in CI."""
    import argparse

    if not _SNAPSHOT.exists():
        pytest.skip("GCP's registry page is not in the repository")
    spec = importlib.util.spec_from_file_location("study1_phase4_control_sizing", _SIZING)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_phase4_control_sizing"] = module
    spec.loader.exec_module(module)
    out = tmp_path_factory.mktemp("calendar")
    assert module.cmd_calendar(argparse.Namespace(html=str(_SNAPSHOT), out=str(out))) == 0
    path = out / "calendar.json"
    assert _sha(path) == MAIN_SET_CALENDAR_SHA256
    return path


@pytest.mark.usefixtures("fresh")
def test_the_plan_the_check_writes_is_the_period_battery_s_own(
    registered_calendar: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``period-plan`` on the pinned calendar against the period driver's own ``plan`` step, run in
    this process on the same inputs: the same bytes. The central plan is a stand-in naming every
    calendar event (the real one, sha256 ``41a61b5f…``, lives on Vanda), so its pin is set to it.
    What the plan carries from the 2026-11-28 design that a stand-in cannot change, read from that
    design's plan on Vanda: the seed, 2026112650, and 23,291 tiles over 465 events; and what it
    now writes in place of that plan's 0.95: the per-cell arm's top at §4.2's bar."""
    events = sorted(
        {w.event_id: w for w in load_main_set_calendar(registered_calendar)}.values(),
        key=lambda w: w.event_id,
    )
    specs = tuple(
        cal.EventSpec(
            event_id=w.event_id,
            t_start=w.start.to_pydatetime(),
            eggs=(1, 2),
            families=("Mindsong", "Orion"),
            units=(None, None),
            category="diffuse_onset",
        )
        for w in events
    )
    central = _write(
        tmp_path / "central.json",
        {"geometries": [cal.geometry_to_json(cal.Geometry("main_thinned", specs, {}))]},
    )
    monkeypatch.setattr(chk, "PERIOD_CENTRAL_PLAN_SHA256", _sha(central))
    out = tmp_path / "run"
    inputs = ["--central-plan", str(central), "--calendar", str(registered_calendar)]
    assert chk.main(["period-plan", "--out", str(out), *inputs]) == 0
    reference = tmp_path / "reference.json"
    monkeypatch.setattr(
        sys,
        "argv",
        ["study1_period_battery_calibration.py", "plan", *inputs, "--out", str(reference)],
    )
    assert pbc.main() == 0
    written = out / chk.PERIOD_DIR / chk.PLAN_FILE
    assert written.read_bytes() == reference.read_bytes()
    design = json.loads(written.read_bytes())
    pbc.read_design(design)
    assert design["seed"] == 2026112650
    assert (len(design["tiles"]), sum(design["tiles"])) == (465, 23_291)
    assert design["grid_range"]["missing_cell"] == [0.001, 0.3]
    assert "background" not in design and "flip_floor" not in design


# ---------------------------------------------------------------------------
# The harnesses a run runs
# ---------------------------------------------------------------------------


def _check_plan(out: Path, harnesses: list[str] | None) -> Path:
    """A check plan as ``plan`` writes it, its inputs stand-ins."""
    names = (
        "calendar",
        "battery_plan",
        "battery_sized",
        "period_battery_plan",
        "period_battery_sized",
    )
    for name in names:
        _write(out / "in" / f"{name}.json", {"name": name})
    doc: dict[str, Any] = {
        "kind": chk.KIND,
        "seed": chk.SEED,
        "inputs": {
            n: {"path": str(out / "in" / f"{n}.json"), "sha256": _sha(out / "in" / f"{n}.json")}
            for n in names
        },
    }
    if harnesses is not None:
        doc["harnesses"] = harnesses
    return _write(out / chk.PLAN_FILE, doc)


def test_a_plan_naming_no_harness_runs_every_task() -> None:
    """The first run's plan names none, and ran all 201."""
    assert chk.run_indices({}) == list(range(len(chk.task_table())))
    assert chk.harnesses_of({"harnesses": ["xor_ablation", "event_set"]}) == (
        "event_set",
        "xor_ablation",
    )
    for bad in ([], ["no_such_harness"]):
        with pytest.raises(ValueError):
            chk.harnesses_of({"harnesses": bad})


def test_a_task_of_a_harness_the_run_does_not_run_is_refused_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Through ``task``, with a spy for the replicate: index 0 is §6.8.6's period arm's, which a
    run of §9.4's period harness does not run; index 20 is that harness's first, the mirror."""
    out = tmp_path / "run"
    _check_plan(out, ["battery_period"])
    ran: list[int] = []

    def run_one(index: int, inputs: Any) -> dict[str, Any]:
        ran.append(index)
        name, r = chk.task_table()[index]
        return {"harness": name, "replicate": r, "wall_s_by_form": {}, "features": {"vectors": 0}}

    monkeypatch.setattr(chk, "start_state", lambda path: "c" * 40)
    monkeypatch.setattr(chk, "unmoved", lambda commit, path: None)
    monkeypatch.setattr(chk, "run_one", run_one)
    for index in (0, 200, -1, 201):
        with pytest.raises(ValueError):
            chk.main(["task", "--out", str(out), "--index", str(index)])
    assert ran == [] and not (out / chk.RECORDS).exists()
    assert chk.main(["task", "--out", str(out), "--index", "20"]) == 0
    assert ran == [20] and (out / chk.RECORDS / "task_0020.json").exists()


# ---------------------------------------------------------------------------
# The summary across runs
# ---------------------------------------------------------------------------

#: The first run's records' commit (Vanda job 1736497), and this branch's base.
_FIRST_RUN = "5f68cdcfdf1d9418f28b2cd4866d493b46f39bfc"
_BASE = "42860030e2c30f2b50dcb6de34f75ace0bc8d162"


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(_ROOT), *args], check=True, capture_output=True, text=True
    ).stdout


def _rows(directory: Path, name: str, n: int, head: str, start: int = 0, **changes: Any) -> None:
    """Write ``n`` records of a harness into a run's directory, at its table indices from ``start``."""
    first = chk.task_table().index((name, 0))
    for r in range(start, start + n):
        row = _row(name, r, **changes) | {"provenance": {"git_head": head}}
        _write(directory / chk.RECORDS / f"task_{first + r:04d}.json", row)


class TestTheSummaryReadsEachHarnessFromItsRun:
    def test_each_harness_names_its_run_inputs_records_and_commit_and_the_earlier_run_is_only_read(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The first run's 181 records beside a run of §9.4's period harness alone. A stray record
        of that harness in the first run (planted with a verdict apart) is not read: a harness's
        records come from the first run that runs it. Every record names this checkout's commit,
        so every harness's code reads unchanged by construction; the readings against another
        commit are the next class's."""
        head = _git("rev-parse", "HEAD").strip()
        earlier, new = tmp_path / "earlier", tmp_path / "new"
        _check_plan(earlier, None)
        for h in chk.HARNESSES:
            if h.name != "battery_period":
                _rows(earlier, h.name, h.replicates, head)
        _rows(earlier, "battery_period", 1, head, other={"rejects": False})
        _check_plan(new, ["battery_period"])
        _rows(new, "battery_period", 20, head)
        before = {p: p.read_bytes() for p in earlier.rglob("*") if p.is_file()}
        monkeypatch.setattr(chk, "start_state", lambda path: head)
        assert chk.main(["summary", "--out", str(new), "--earlier", str(earlier)]) == 0
        assert {p: p.read_bytes() for p in earlier.rglob("*") if p.is_file()} == before
        s = json.loads((new / chk.SUMMARY_FILE).read_text(encoding="utf-8"))
        assert (s["tasks"], s["every_harness_equal"], s["commit"]) == (201, True, head)
        assert s["every_harness_code_unchanged"] is True
        reads = {
            "battery_period": {"period_battery_plan", "period_battery_sized"},
            "battery_central": {"battery_plan", "battery_sized"},
            "genuineness_period": {"calendar"},
            "period_reading": {"calendar"},
            "period_floors": {"calendar"},
        }
        for h in chk.HARNESSES:
            got = s["harnesses"][h.name]
            run = new if h.name == "battery_period" else earlier
            assert got["run"]["directory"] == str(run.resolve())
            assert got["run"]["plan_sha256"] == _sha(run / chk.PLAN_FILE)
            assert set(got["run"]["inputs"]) == reads.get(h.name, set())
            assert len(got["run"]["records"]) == got["tasks"] == h.replicates
            assert got["run"]["commits"] == [head]
            assert got["verdicts_equal"] is True
            assert got["code"]["by_commit"] == {
                head: {"unchanged": True, "direct_unchanged": True, "same_commit": True}
            }
        assert [r["read_for"] for r in s["runs"]] == [
            ["battery_period"],
            [h.name for h in chk.HARNESSES if h.name != "battery_period"],
        ]


@pytest.fixture(scope="module")
def base_tree(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """This branch's base, checked out from history: the code check's closure is taken there."""
    for commit in (_FIRST_RUN, _BASE):
        if subprocess.run(
            ["git", "-C", str(_ROOT), "cat-file", "-e", f"{commit}^{{commit}}"], check=False
        ).returncode:
            pytest.skip(f"{commit} is not in this clone's history")
    archive = subprocess.run(
        ["git", "-C", str(_ROOT), "archive", "--format=tar", _BASE, "src", "scripts"],
        check=True,
        capture_output=True,
    ).stdout
    out = tmp_path_factory.mktemp("base")
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(out, filter="data")
    return out


class TestTheCodeCheck:
    """The first run's commit against this branch's base, two fixed points of history, so what is
    asserted cannot move. Oracle: ``git diff --name-only`` between them, a list git computes
    without the check's blob reading."""

    def test_a_harness_whose_own_modules_changed_is_named_with_them(self, base_tree: Path) -> None:
        changed = set(_git("diff", "--name-only", _FIRST_RUN, _BASE).split())
        c = chk.code_check(_ROOT, "run_period_floors", [_FIRST_RUN], _BASE, tree=base_tree)
        diff = c["by_commit"][_FIRST_RUN]
        assert set(diff["direct_files_differing"]) == set(c["direct_files"]) & changed
        assert {
            "scripts/study1_period_floors.py",
            "src/gcpsig/controls/runners/period_floors.py",
        } <= set(diff["direct_files_differing"])
        assert (c["unchanged"], c["direct_unchanged"]) == (False, False)
        assert set(diff["files_differing"]) <= changed

    def test_a_harness_whose_own_modules_did_not_change_reads_so_and_its_closure_did(
        self, base_tree: Path
    ) -> None:
        """The XOR ablation: its driver code and the modules it imports by name are the same at the
        two commits; the static closure reaches modules that changed, and says so."""
        changed = set(_git("diff", "--name-only", _FIRST_RUN, _BASE).split())
        c = chk.code_check(_ROOT, "run_xor_ablation", [_FIRST_RUN], _BASE, tree=base_tree)
        diff = c["by_commit"][_FIRST_RUN]
        assert "src/gcpsig/controls/runners/xor_ablation.py" in c["direct_files"]
        assert set(c["direct_files"]) & changed == set()
        assert diff["driver_definitions_differing"] == [] and diff["direct_files_differing"] == []
        assert c["direct_unchanged"] is True
        assert diff["files_differing"] and set(diff["files_differing"]) <= changed
        assert c["unchanged"] is False

    def test_a_commit_the_repository_lacks_reads_changed(self) -> None:
        head = _git("rev-parse", "HEAD").strip()
        c = chk.code_check(_ROOT, "run_xor_ablation", ["0" * 40], head)
        assert c["by_commit"]["0" * 40]["unknown_commit"] is True
        assert (c["unchanged"], c["direct_unchanged"]) == (False, False)
        assert chk.code_check(_ROOT, "run_xor_ablation", [], head)["unchanged"] is False


_SOURCE = '''
import pkg.mod as m
from pkg import sub
from pkg.other import CONST

K = 1


def helper():
    """Doc."""
    return K


def run_a(r: int, form: str, inputs: Typed) -> dict:
    return {"x": helper(), "c": inputs.calendar, "table": HARNESSES}


def run_b(r, form, inputs):
    return m.f(sub.g(CONST))


def run_one(index, inputs):
    return jsonable(index)


def jsonable(x):
    return x


class Typed:
    pass


HARNESSES = (run_a, run_b)
'''


class TestTheWalk:
    """A source written by hand: what each runner reaches is countable by reading it."""

    def test_a_runner_reaches_its_helpers_imports_and_inputs_and_stops_at_the_table(self) -> None:
        a = chk.reached(_SOURCE, "run_a")
        assert set(a.definitions) == {"run_a", "helper", "K", "run_one", "jsonable"}
        assert (a.inputs, a.modules) == (frozenset({"calendar"}), ())
        b = chk.reached(_SOURCE, "run_b")
        assert set(b.definitions) == {"run_b", "m", "sub", "CONST", "run_one", "jsonable"}
        assert set(b.modules) == {("pkg.mod", None), ("pkg", "sub"), ("pkg.other", "CONST")}

    def test_a_definition_that_moved_is_seen_by_the_runners_that_reach_it_and_a_docstring_is_not(
        self,
    ) -> None:
        moved = _SOURCE.replace("K = 1", "K = 2")
        assert chk.reached(moved, "run_a").definitions != chk.reached(_SOURCE, "run_a").definitions
        assert chk.reached(moved, "run_b").definitions == chk.reached(_SOURCE, "run_b").definitions
        redoc = _SOURCE.replace('"""Doc."""', '"""Another doc."""')
        assert chk.reached(redoc, "run_a").definitions == chk.reached(_SOURCE, "run_a").definitions

    def test_the_real_driver_s_runners_read_the_inputs_they_name(self) -> None:
        """§2.8: the walk on this driver itself. The runners read, by name: §9.4's two harnesses
        their plans and sizings, and §6.8.6's period arm, §6.8.7's reading and §9.2's floors the
        calendar (through ``_period_events`` and the ``_cached`` lambdas, in part)."""
        source = (_ROOT / chk.DRIVER).read_text(encoding="utf-8")
        got = {h.name: set(chk.reached(source, h.run.__name__).inputs) for h in chk.HARNESSES}
        assert got == {
            "genuineness_period": {"calendar"},
            "battery_period": {"period_battery_plan", "period_battery_sized"},
            "period_reading": {"calendar"},
            "period_floors": {"calendar"},
            "battery_central": {"battery_plan", "battery_sized"},
            "generator_routing": set(),
            "event_set": set(),
            "generator_battery": set(),
            "genuineness_central": set(),
            "directional_cells": set(),
            "xor_ablation": set(),
        }
