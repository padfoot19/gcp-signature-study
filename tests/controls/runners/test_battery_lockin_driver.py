"""``scripts/study1_battery_lockin.py``: §9.4's lock-in battery driver, around the harnesses.

The decision itself (:mod:`gcpsig.controls.runners.battery_lockin`) is tested in
``test_battery_lockin.py``. Oracles here, by part:

- **Seeds**: ``SeedSequence(RNG_SEED, spawn_key=(stream,))``'s first word, a stream a reading.
- **The lock values**: the event-set and period-floors verdicts' own fields, and each refusal.
- **κ**: production's ``cohens_kappa`` on the tuning events alone, disagreements unclassifiable.
- **The plans**: each harness's own task table and design reader on what the driver writes.
- **Gathering**: records written in each harness's own format, read back in decide's shape.
- **Sizing owed**: the commands as each harness's files appear.
- **The egg-host file** (``plan --real``): §9.4's geometry is "from the egg-host locked file", the
  file the archive run reads under ``configs/auxiliary_manifest.yaml``'s sha256; a locked file
  built by ``scripts/study1_egghosts_lock.py``, its sha256 pinned in a planted manifest.
- **§6.9.9's validation** (``plan``, ``compose``): verdicts its records compose to, planted by
  ``tests/controls/runners/mask_family_records.py`` through production's ``compose_validation``;
  the battery plan by the sha256 of the file the step is given; the file the lock recorded by the
  sha256 of its bytes.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest

from gcpsig.alternatives import event_category as ec
from gcpsig.config import RNG_SEED
from gcpsig.controls.runners import battery_lockin as bl
from gcpsig.controls.runners import period_floors as pf
from gcpsig.registered import PROVISIONAL_MINIMUMS

_SCRIPT = Path(__file__).parents[3] / "scripts" / "study1_battery_lockin.py"
P = dict(PROVISIONAL_MINIMUMS)


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_battery_lockin", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_battery_lockin"] = module
    spec.loader.exec_module(module)
    return module


d = _load()
cal, period = d.cal, d.period


def _period_geometry() -> Any:
    from tests.controls.runners.test_period_battery_calibration_driver import _geometry

    return _geometry()


def _central_plan() -> dict[str, Any]:
    g = _period_geometry().geometry
    thinned = cal.geometry_to_json(g)
    upper = {**thinned, "name": "main_upper"}
    return {
        "seed": d.lock_seed("central"),
        "replicates": {"null": 2000, "power": 500},
        "block": 10,
        "threshold": cal.THRESHOLD,
        "c_phi": cal.C_PHI,
        "geometries": [upper, thinned],
        "cells": [c.name for c in cal.cells()],
        "sizing": "headline",
    }


VALUES = {"c_phi": 1.0, "threshold": 4e-4, "n_cal": 30, "keep_floor": 2e-6}


def _lock(tmp_path: Path, *, kappa: float | None = None) -> dict[str, Any]:
    lock = {
        "control_id": d.CONTROL_ID,
        "kind": d.STAND_IN,
        **VALUES,
        "seeds": {r: d.lock_seed(r) for r in d.STREAMS},
        "central_plan_sha256": "c" * 64,
        "calendar": str(tmp_path / "calendar.json"),
        "calendar_sha256": "a" * 64,
        "kappa": kappa,
        "mask_family": {"path": "m", "sha256": "m" * 64, "passed": True},
        "plan": d.lock_plan(_central_plan(), VALUES, None),
    }
    (tmp_path / d.LOCK_FILE).write_text(json.dumps(lock), encoding="utf-8")
    return lock


@pytest.fixture
def geometry(monkeypatch: pytest.MonkeyPatch) -> Any:
    g = _period_geometry()
    monkeypatch.setattr(d, "_period_geometry", lambda lock: g)
    return g


class TestTheSeeds:
    def test_each_reading_draws_from_rng_seed_on_its_own_stream(self) -> None:
        for reading, stream in d.STREAMS.items():
            want = int(np.random.SeedSequence(RNG_SEED, spawn_key=(stream,)).generate_state(1)[0])
            assert d.lock_seed(reading) == want
        assert d.lock_seed("central") != d.lock_seed("period")
        assert d.STREAMS == {"central": 9_401, "period": 9_402}


def _event_set(c: float = 1.0, n: int = 30) -> dict[str, Any]:
    return {
        "control_id": d.EVENT_SET_CONTROL_ID,
        "result": {
            "selection": {"selected_c": c},
            "threshold": {"median_mmd": 4e-4},
            "config_echo": {"n_eggs": n},
        },
    }


def _floors(c: float = 1.0, n: int = 30, passed: bool = True) -> dict[str, Any]:
    return {
        "control_id": pf.CONTROL_ID,
        "result": {
            "passed": passed,
            "config_echo": {"c_phi": c, "n_eggs": n},
            "floors": {"period_keep": 2e-6},
        },
    }


class TestTheLockValues:
    def test_they_are_the_verdicts_own(self) -> None:
        assert d.lock_values(_event_set(), _floors()) == VALUES

    @pytest.mark.parametrize(
        "floors",
        [_floors(c=0.5), _floors(n=65), _floors(passed=False), {**_floors(), "control_id": "x"}],
    )
    def test_floors_at_another_c_or_n_failing_or_not_the_floors_are_refused(
        self, floors: dict[str, Any]
    ) -> None:
        with pytest.raises(ValueError):
            d.lock_values(_event_set(), floors)

    def test_the_event_set_id_is_the_calibration_s_own(self) -> None:
        from gcpsig.controls.runners.event_set_calibration import CONTROL_ID

        assert d.EVENT_SET_CONTROL_ID == CONTROL_ID
        with pytest.raises(ValueError):
            d.lock_values({**_event_set(), "control_id": "x"}, _floors())


def _envelope(control_id: str, result: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": "1",
        "control_id": control_id,
        "timestamp": "2026-12-06T00:00:00+00:00",
        "git_commit": "a" * 40,
        "notes": "",
        "result": result,
    }


class TestTheValidationIsAudited:
    """``plan`` reads §6.9.9's validation as the gate reads it, on this battery's plan (2026-12-06).

    Driven through ``main``'s ``plan`` step, a dry run: the event-set and period-floors verdicts,
    the central plan at the lock's seed and a calendar file are the step's other inputs, each as it
    reads them. Each refusal exits 1 with nothing written; its mirror writes the lock, whose
    ``mask_family`` is the file's path, the sha256 of its bytes and the ``passed`` its records
    compose to.
    """

    @pytest.fixture
    def inputs(self, tmp_path: Path) -> dict[str, Path]:
        from tests.controls.runners import mask_family_records as records

        paths = {
            name: tmp_path / "in" / f"{name}.json"
            for name in ("event_set", "floors", "central", "calendar")
        }
        paths["event_set"].parent.mkdir()
        paths["event_set"].write_text(
            json.dumps(_envelope(d.EVENT_SET_CONTROL_ID, _event_set()["result"])), "utf-8"
        )
        paths["floors"].write_text(
            json.dumps(_envelope(pf.CONTROL_ID, _floors()["result"])), "utf-8"
        )
        paths["central"].write_text(json.dumps(_central_plan()), "utf-8")
        paths["calendar"].write_text("a calendar", "utf-8")
        paths["validation"] = self.validation(tmp_path, paths["central"], records.envelope())
        return paths

    @staticmethod
    def validation(tmp_path: Path, plan: Path, envelope: dict[str, Any]) -> Path:
        """``envelope`` run on ``plan``: its echo names the plan file's sha256."""
        envelope["result"]["config_echo"]["battery_plan_sha256"] = hashlib.sha256(
            plan.read_bytes()
        ).hexdigest()
        path = tmp_path / "in" / f"validation_{len(list(tmp_path.glob('in/validation_*')))}.json"
        path.write_text(json.dumps(envelope), "utf-8")
        return path

    @staticmethod
    def plan(inputs: dict[str, Path], out: Path, validation: Path | None = None) -> int:
        status: int = d.main(
            [
                "plan",
                "--synthetic-stand-in",
                "--event-set-verdict",
                str(inputs["event_set"]),
                "--period-floors-verdict",
                str(inputs["floors"]),
                "--mask-family-verdict",
                str(validation or inputs["validation"]),
                "--central-plan",
                str(inputs["central"]),
                "--calendar",
                str(inputs["calendar"]),
                "--out",
                str(out),
            ]
        )
        return status

    @pytest.mark.parametrize("instrumental", [330, 300], ids=["passing", "failing"])
    def test_a_validation_its_records_compose_to_is_recorded_with_its_bytes(
        self, inputs: dict[str, Path], tmp_path: Path, instrumental: int
    ) -> None:
        from tests.controls.runners import mask_family_records as records

        validation = self.validation(
            tmp_path, inputs["central"], records.envelope(instrumental=instrumental)
        )
        assert self.plan(inputs, tmp_path / "out", validation) == 0
        lock = json.loads((tmp_path / "out" / d.LOCK_FILE).read_text("utf-8"))
        assert lock["mask_family"] == {
            "path": str(validation.resolve()),
            "sha256": hashlib.sha256(validation.read_bytes()).hexdigest(),
            "passed": instrumental == 330,
        }

    @pytest.mark.parametrize(
        "broken", ["passed_edited", "passed_not_a_bool", "another_plan", "not_the_validation"]
    )
    def test_a_validation_that_does_not_read_or_is_of_another_plan_is_refused(
        self, inputs: dict[str, Path], tmp_path: Path, broken: str
    ) -> None:
        """``passed_edited``: a failing validation's ``passed`` set true by hand, which the lock
        read until 2026-12-06. ``passed_not_a_bool``: a passing one's as 1, which the reader's
        equality reads as true and the gate does not. ``another_plan``: run on another battery
        plan. ``not_the_validation``: another control's verdict."""
        from tests.controls.runners import mask_family_records as records

        envelope = records.envelope(instrumental=300 if broken == "passed_edited" else 330)
        validation = self.validation(tmp_path, inputs["central"], envelope)
        doc = json.loads(validation.read_text("utf-8"))
        if broken == "passed_edited":
            doc["result"]["passed"] = True
        elif broken == "passed_not_a_bool":
            doc["result"]["passed"] = 1
        elif broken == "another_plan":
            doc["result"]["config_echo"]["battery_plan_sha256"] = "0" * 64
        else:
            doc["control_id"] = pf.CONTROL_ID
        validation.write_text(json.dumps(doc), "utf-8")
        assert self.plan(inputs, tmp_path / "out", validation) == 1
        assert not (tmp_path / "out").exists()

    @pytest.mark.parametrize("moved", ["replaced", "removed"])
    def test_compose_refuses_a_validation_file_moved_since_the_plan(
        self, inputs: dict[str, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch, moved: str
    ) -> None:
        """The lock records the file's sha256; ``compose`` holds the file to it before it decides,
        so nothing is owed or written. The mirror, the file unmoved, is
        :class:`TestTheWholeLoop`."""

        def unreached(*a: Any, **kw: Any) -> Any:
            raise AssertionError("compose decided")

        assert self.plan(inputs, tmp_path / "out") == 0
        if moved == "replaced":
            inputs["validation"].write_text(inputs["validation"].read_text("utf-8") + " ", "utf-8")
        else:
            inputs["validation"].unlink()
        monkeypatch.setattr(d, "start_state", lambda driver: "a" * 40)
        monkeypatch.setattr(d, "gather", unreached)
        assert d.main(["compose", "--out", str(tmp_path / "out")]) == 1
        assert not (tmp_path / "out" / d.VERDICT_FILE).exists()
        assert not (tmp_path / "out" / bl.DEPOSIT_DIR).exists()


class TestTheCoding:
    def test_kappa_is_read_on_the_tuning_events_and_disagreements_go_unclassifiable(self) -> None:
        a, b, c = ec.CATEGORIES
        first = {1: a, 2: b, 3: c, 4: a, 10: a, 11: b}
        second = {1: a, 2: b, 3: a, 4: a, 10: b, 11: b}
        locked, kappa = d.coding_of(first, second, [1, 2, 3, 4])
        assert locked[3] == ec.UNCLASSIFIABLE and locked[10] == ec.UNCLASSIFIABLE
        assert locked[1] == a and locked[11] == b
        sub = [1, 2, 3, 4]
        assert kappa == ec.cohens_kappa({e: first[e] for e in sub}, {e: second[e] for e in sub})

    def test_an_uncoded_tuning_event_is_refused(self) -> None:
        a = ec.CATEGORIES[0]
        with pytest.raises(ValueError):
            d.coding_of({1: a}, {1: a}, [1, 2])


class TestTheLockPlan:
    def test_it_runs_every_lock_cell_at_the_locked_values(self) -> None:
        base = _central_plan()
        plan = d.lock_plan(base, VALUES, None)
        power = [f"family:{f}" for f in sorted(cal.df.FAMILIES)]
        assert set(power) <= set(plan["cells"])
        assert {f"category:{c}" for c in ec.CATEGORIES} <= set(plan["cells"])
        assert set(bl.NULL_CELLS) <= set(plan["cells"])
        assert {"population", "missing_cell", "missing_outage"} <= set(plan["cells"])
        assert (plan["c_phi"], plan["threshold"], plan["seed"]) == (
            1.0,
            4e-4,
            d.lock_seed("central"),
        )
        assert plan["replicates"] == {"null": 250, "power": 400}
        assert base["cells"] == [c.name for c in cal.cells()]  # the base is not changed

    def test_a_coding_s_categories_replace_the_random_split(self) -> None:
        base = _central_plan()
        ids = [e["event_id"] for e in base["geometries"][1]["events"]]
        coding = {ids[0]: ec.CATEGORIES[2]}
        plan = d.lock_plan(base, VALUES, coding)
        events = plan["geometries"][1]["events"]
        assert events[0]["category"] == ec.CATEGORIES[2]
        assert all(e["category"] == ec.UNCLASSIFIABLE for e in events[1:])

    def test_every_cell_the_lock_runs_has_a_seed_slot_in_both_harnesses(self) -> None:
        plan = d.lock_plan(_central_plan(), VALUES, None)
        for name in plan["cells"]:
            cal.cell_slot(cal.Cell.parse(name))
        period.cells_of(plan["cells"])


class TestTheStepPlans:
    def test_a_central_step_runs_each_owed_cell_to_its_count_at_its_minimums(
        self, tmp_path: Path
    ) -> None:
        lock = _lock(tmp_path)
        raised = bl.raise_step(P, "population_density")
        owed = [
            bl.Owed("central", "power", ("population",), raised, 400),
            bl.Owed("central", "null", ("null",), raised, 250),
        ]
        plan = d.central_step_plan(lock, owed)
        assert plan["replicates_by_cell"] == {"population": 400, "null": 250}
        assert plan["minimums"] == raised
        table = cal.tasks(plan)
        assert all(t["minimums"] == raised for t in table)
        assert len(table) == 2 * (400 // 10 + 250 // 10)  # both geometries, blocks of 10
        at_p = d.central_step_plan(lock, [bl.Owed("central", "power", ("population",), P, 400)])
        assert "minimums" not in at_p

    def test_a_period_step_design_reads_back_with_the_lock_values(
        self, tmp_path: Path, geometry: Any
    ) -> None:
        lock = _lock(tmp_path)
        design = d.period_step_design(lock, P, geometry)
        period.read_design(design)
        assert (design["c_phi"], design["keep_floor"], design["seed"]) == (
            1.0,
            2e-6,
            d.lock_seed("period"),
        )
        assert design["null_replicates"] == 2_000 and design["power_replicates"] == 400
        assert "minimums" not in design and design["cells"] == lock["plan"]["cells"]
        raised = bl.raise_step(P, "event_category")
        assert d.period_step_design(lock, raised, geometry)["minimums"] == raised

    def test_the_period_commands_run_only_the_owed_prefix_of_the_table(
        self, tmp_path: Path, geometry: Any
    ) -> None:
        lock = _lock(tmp_path)
        owed = [
            bl.Owed("period", "power", ("population",), P, 400),
            bl.Owed("period", "null", ("missing_null_outage~r0.2",), P, 2_000),
        ]
        commands = d._run_commands(tmp_path, lock, owed, _SCRIPT.parent)
        design = json.loads(
            (tmp_path / "runs" / "period" / bl.minimums_key(P) / "design.json").read_text("utf-8")
        )
        table = period.tasks(design, "main")
        indices = [int(c.split("--index ")[1].split()[0]) for c in commands]
        chosen = [table[i] for i in indices]
        assert sum(t.part == "shared" for t in chosen) == 400
        missing = [t for t in chosen if t.part == "missing"]
        assert {t.cell for t in missing} == {"missing_null_outage~r0.2"} and len(missing) == 2_000


class TestGathering:
    def test_central_rows_are_the_gate_geometry_s_in_replicate_order(self, tmp_path: Path) -> None:
        lock = _lock(tmp_path)
        records = tmp_path / "runs" / "central" / bl.minimums_key(P) / "records"
        records.mkdir(parents=True)
        for geometry in ("main_thinned", "main_upper"):
            for first in (10, 0):
                rows = [
                    {"replicate": r, "minimums": P, "g": geometry} for r in range(first, first + 10)
                ]
                (records / f"{geometry}__population__{first:05d}.json").write_text(
                    json.dumps(rows), encoding="utf-8"
                )
        got = d.gather(tmp_path, lock)
        rows = got["central"][bl.minimums_key(P)]["population"]
        assert [r["replicate"] for r in rows] == list(range(20))
        assert {r["g"] for r in rows} == {"main_thinned"}

    def test_period_rows_take_their_task_s_replicate(self, tmp_path: Path, geometry: Any) -> None:
        lock = _lock(tmp_path)
        key_dir = tmp_path / "runs" / "period" / bl.minimums_key(P)
        (key_dir / "records").mkdir(parents=True)
        design = d.period_step_design(lock, P, geometry)
        (key_dir / "design.json").write_text(json.dumps(design), encoding="utf-8")
        sized = {
            "cells": {
                c.name: {"magnitude": 0.1, "status": "sized"}
                for c in period.cells_of(design["cells"])["power"]
            }
        }
        (tmp_path / "runs" / "period" / "sized.json").write_text(
            json.dumps(sized), encoding="utf-8"
        )
        for r in (1, 0):
            doc = {
                "task": {"part": "missing", "replicate": r, "cell": "missing_null_cell~r0.01"},
                "design_sha256": period.design_digest(design),
                "sized_sha256": period.design_digest(sized),
                "cells": {"missing_null_cell~r0.01": {"minimums": P, "v": r}},
                "provenance": {"git_head": "abc"},
            }
            name = f"missing_r{r:04d}_missing_null_cell-r0.01.json"
            (key_dir / "records" / name).write_text(json.dumps(doc), encoding="utf-8")
        got = d.gather(tmp_path, lock)
        rows = got["period"][bl.minimums_key(P)]["missing_null_cell~r0.01"]
        assert [(r["replicate"], r["v"]) for r in rows] == [(0, 0), (1, 1)]


class TestSizingOwed:
    def test_it_owes_each_missing_file_then_the_period_composition_then_nothing(
        self, tmp_path: Path, geometry: Any
    ) -> None:
        lock = _lock(tmp_path)
        first = d.sizing_owed(tmp_path, lock, _SCRIPT.parent)
        power = [
            c for c in lock["plan"]["cells"] if c != "null" and not c.startswith("missing_null")
        ]
        central = [c for c in first if "study1_battery_calibration.py size" in c]
        assert len(central) == 2 * len(power)
        design = json.loads((tmp_path / "runs" / "base" / "design.json").read_text("utf-8"))
        size_tasks = [c for c in first if "--part size" in c]
        assert len(size_tasks) == len(period.tasks(design, "size"))
        # The period sizing is composed only once every sizing task is recorded.
        assert not [c for c in first if "study1_period_battery_calibration.py size " in c]
        sized = tmp_path / "runs" / "central" / "sized"
        sized.mkdir(parents=True)
        for g in ("main_thinned", "main_upper"):
            for cell in power:
                (sized / f"{g}__{cell.replace(':', '-')}.json").write_text("{}", encoding="utf-8")
        records = tmp_path / "runs" / "base" / "sizing_records"
        records.mkdir()
        for t in period.tasks(design, "size"):
            (records / f"{t.name}.json").write_text("{}", encoding="utf-8")
        second = d.sizing_owed(tmp_path, lock, _SCRIPT.parent)
        assert len(second) == 1 and " size --plan " in second[0] and "sized.json" in second[0]
        (tmp_path / "runs" / "period" / "sized.json").write_text("{}", encoding="utf-8")
        assert d.sizing_owed(tmp_path, lock, _SCRIPT.parent) == []


def _row(r: int, consistent: str | None) -> dict[str, Any]:
    tests = tuple(bl.SECTIONS)
    levels = {
        str(level): {t: "consistent" if t == consistent else "not_supported" for t in tests}
        for level in (bl.LEVEL, bl.FALLBACK_LEVEL)
    }
    return {"replicate": r, "minimums": dict(P), "levels": levels}


def _own_test(cell: str) -> str | None:
    kind = cell.split(":")[0]
    return {
        "family": "device_family",
        "population": "population_density",
        "category": "event_category",
        "missing_cell": "timing_archive",
        "missing_outage": "timing_archive",
    }.get(kind)


def _write_every_record(tmp_path: Path, lock: dict[str, Any], geometry: Any) -> None:
    """Every cell's records on both readings at the provisional minimums: each power cell's own
    test consistent in 360 of its 400 replicates, no null asserting a mechanism."""
    key = bl.minimums_key(P)
    central = tmp_path / "runs" / "central" / key / "records"
    central.mkdir(parents=True)
    for cell in lock["plan"]["cells"]:
        n = 250 if cell in bl.NULL_CELLS else 400
        own = _own_test(cell)
        for first in range(0, n, 50):
            rows = [_row(r, own if r < 360 else None) for r in range(first, first + 50)]
            name = f"main_thinned__{cell.replace(':', '-')}__{first:05d}.json"
            (central / name).write_text(json.dumps(rows), encoding="utf-8")
    key_dir = tmp_path / "runs" / "period" / key
    (key_dir / "records").mkdir(parents=True)
    design = d.period_step_design(lock, P, geometry)
    (key_dir / "design.json").write_text(json.dumps(design), encoding="utf-8")
    power = period.cells_of(design["cells"])["power"]
    sized = {"cells": {c.name: {"magnitude": 0.1, "status": "sized"} for c in power}}
    (tmp_path / "runs" / "period" / "sized.json").write_text(json.dumps(sized), encoding="utf-8")
    for t in period.tasks(design, "main"):
        if t.part == "shared" and t.replicate < 400:
            names = [c.name for c in power] + ["null"]
        elif t.part == "missing" and t.replicate < 250:
            names = [str(t.cell)]
        else:
            continue
        cells = {n: _row(t.replicate, _own_test(n) if t.replicate < 360 else None) for n in names}
        for row in cells.values():
            del row["replicate"]  # a period row carries no replicate: its task does
        doc = {
            "task": {"part": t.part, "replicate": t.replicate, "cell": t.cell},
            "design_sha256": period.design_digest(design),
            "sized_sha256": period.design_digest(sized),
            "cells": cells,
            "provenance": {"git_head": "abc"},
        }
        (key_dir / "records" / f"{t.name}.json").write_text(json.dumps(doc), encoding="utf-8")


class TestTheWholeLoop:
    def test_with_every_record_nothing_is_owed_and_compose_writes_the_verdict(
        self, tmp_path: Path, geometry: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from gcpsig.controls.runners._verdict import read_verdict_envelope

        lock = _lock(tmp_path)
        # The validation file the lock read, by its bytes, as ``plan`` records it; compose holds it.
        validation = tmp_path / "mask_family_validation.json"
        validation.write_text("a validation", encoding="utf-8")
        lock["mask_family"] = {
            "path": str(validation),
            "sha256": hashlib.sha256(validation.read_bytes()).hexdigest(),
            "passed": True,
        }
        # A gate geometry whose composition holds the provisional minimums: 120 events of 24 sited
        # eggs, 8 a family, the categories in turn (40 each), every egg in every event.
        eggs = list(range(1, 25))
        events = [
            {
                "event_id": 1000 + k,
                "t_start": "2005-01-01T00:00:00+00:00",
                "eggs": eggs,
                "families": ["Mindsong"] * 8 + ["Orion"] * 8 + ["PEAR_portable"] * 8,
                "units": [[e, 1.0 * e, 2.0] for e in eggs],
                "category": ec.CATEGORIES[k % 3],
            }
            for k in range(120)
        ]
        gate = next(g for g in lock["plan"]["geometries"] if g["name"] == d.GATE_GEOMETRY)
        gate["events"] = events
        (tmp_path / d.LOCK_FILE).write_text(json.dumps(lock), encoding="utf-8")
        assert not any(
            bl.underpowered_by_composition(d.composition(lock["plan"]), t, P) for t in bl.SECTIONS
        )
        monkeypatch.setattr(d, "sizing_owed", lambda out, lock, script: [])
        monkeypatch.setattr(d, "start_state", lambda driver: "a" * 40)
        with pytest.raises(ValueError):
            d.cmd_compose(type("A", (), {"out": str(tmp_path), "notes": ""})())
        _write_every_record(tmp_path, lock, geometry)
        assert d.main(["owed", "--out", str(tmp_path)]) == 0
        assert (tmp_path / d.OWED_FILE).read_text("utf-8") == ""
        assert d.main(["compose", "--out", str(tmp_path)]) == 0
        envelope = read_verdict_envelope(tmp_path / d.VERDICT_FILE)
        assert envelope["control_id"] == d.CONTROL_ID
        result = envelope["result"]
        assert result["surviving_tests"] == ["§6.9.1", "§6.9.2", "§6.9.3", "§6.9.4", "§6.9.9"]
        assert result["fallback_adopted"] is False and result["minimums"] == P
        assert result["config_echo"]["c_phi"] == 1.0
        assert result["config_echo"]["synthetic_stand_in"] is True
        # The deposit (2026-12-06): decide's inputs beside the verdict, each named by its sha256 in
        # the verdict; the records are what gather reads from the harness files, each of which is
        # named by its sha256; the lock is lock.json's bytes; and the gate's reading re-derives the
        # verdict from them, on the validation the lock read.
        deposit = result["deposit"]
        for key in ("records_sha256", "lock_sha256"):
            data = bl.deposit_path(tmp_path, deposit[key]).read_bytes()
            assert hashlib.sha256(data).hexdigest() == deposit[key]
        assert sorted(p.name for p in (tmp_path / bl.DEPOSIT_DIR).iterdir()) == sorted(
            f"{deposit[k]}.json" for k in ("records_sha256", "lock_sha256")
        )
        assert (
            bl.deposit_path(tmp_path, deposit["lock_sha256"]).read_bytes()
            == (tmp_path / d.LOCK_FILE).read_bytes()
        )
        held = json.loads(bl.deposit_path(tmp_path, deposit["records_sha256"]).read_bytes())
        assert held["records"] == json.loads(json.dumps(d.gather(tmp_path, lock)))
        assert held["sources"] and all(
            hashlib.sha256((tmp_path / s["path"]).read_bytes()).hexdigest() == s["sha256"]
            for s in held["sources"]
        )
        assert result["rules"] == bl.rule_constants()
        sha = lock["mask_family"]["sha256"]
        assert bl.verdict_failures(envelope, tmp_path, mask_family_sha256=sha) == []
        assert bl.verdict_failures(envelope, tmp_path, mask_family_sha256="0" * 64) != []
        # A deposit file altered under its name is kept and refused by the next compose, which
        # writes no verdict over it.
        records_file = bl.deposit_path(tmp_path, deposit["records_sha256"])
        records_file.write_bytes(records_file.read_bytes() + b" ")
        (tmp_path / d.VERDICT_FILE).unlink()
        assert d.main(["compose", "--out", str(tmp_path)]) == 1
        assert not (tmp_path / d.VERDICT_FILE).exists()
        assert records_file.read_bytes().endswith(b" ")


def test_the_job_runs_this_driver_and_its_harnesses_behind_the_lock_in_guards() -> None:
    """Static: the job pins R, guards src/, this driver and both harnesses it runs, imports gcpsig
    from its clone, and runs the owed commands with that clone's venv."""
    job = (_SCRIPT.parents[0] / "hpc" / "lockin" / "study1_battery_lockin.pbs").read_text(
        encoding="utf-8"
    )
    assert "set -euo pipefail" in job and 'PRECOMMIT_SHA="set-at-R"' in job
    assert "SCRIPT=scripts/study1_battery_lockin.py" in job
    for harness in ("study1_battery_calibration.py", "study1_period_battery_calibration.py"):
        assert harness in job.split("HARNESSES=")[1].split("\n")[0]
    assert 'git diff --quiet "$PRECOMMIT_SHA" HEAD -- src "$SCRIPT" $HARNESSES' in job
    assert "gcpsig.__file__" in job and 'PYTHONPATH="$REPO/src"' in job
    assert 'sed "s|^python |$PY |"' in job and "owed.txt" in job
    assert "plan --real --event-set-verdict" in job


# ------------------------------------------------------------------- the egg-host locked file


class _ReachedError(Exception):
    """The plan step got past the egg-host check to the verdicts it reads."""


class TestARealLockReadsTheLockedEggHostFile:
    """Round 8, S3. Oracle: §9.4, Geometry: "An event's roster is every egg with a period open at
    its start in the egg-host locked file (§6.9.1)", which the archive run reads only where its
    sha256 is the one ``configs/auxiliary_manifest.yaml`` pins, the rule §9.5's real plan is held
    to (:func:`gcpsig.controls.runners.e_calibration.egghosts_failures`). Here the owner corrects a
    row of the mapping after the locked file was built and pinned: a plan that read the snapshot
    under the corrected mapping, or a locked file rebuilt from it, is not the file the archive run
    reads. Until 2026-12-08 the harness read the snapshot under the mapping at run time, recorded
    only the snapshot's sha256, and the lock checked nothing."""

    def _plans(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
        from gcpsig.alternatives import egghosts as eh
        from gcpsig.controls.runners import e_calibration as ecal
        from tests.alternatives.test_egghosts_lock_driver import _driver, _inputs

        lock_driver = _driver()
        snapshot, mapping = _inputs(tmp_path)
        locked = lock_driver.build_locked(snapshot, mapping, tmp_path / "locked.csv")
        manifest = tmp_path / "auxiliary_manifest.yaml"
        manifest.write_text(
            "".join(
                f"{name}: {locked.sha256 if name == 'egghosts' else 'null'}\n"
                for name in (
                    "egghosts",
                    "raster",
                    "event_category",
                    "event_category_first",
                    "event_category_second",
                )
            ),
            encoding="utf-8",
        )
        monkeypatch.setattr(ecal, "AUXILIARY_MANIFEST", manifest)
        pinned = eh.read_plan_periods(egghosts=locked.path, snapshot=None, mapping_path=mapping)
        corrected = mapping.read_text(encoding="utf-8").replace(
            "{family: Mindsong, from: '2001-08-10'", "{family: Orion, from: '2001-08-10'"
        )
        assert corrected != mapping.read_text(encoding="utf-8")
        mapping.write_text(corrected, encoding="utf-8")
        draft = eh.read_plan_periods(egghosts=None, snapshot=snapshot, mapping_path=mapping)
        rebuilt = lock_driver.build_locked(snapshot, mapping, tmp_path / "rebuilt.csv")
        again = eh.read_plan_periods(egghosts=rebuilt.path, snapshot=None, mapping_path=mapping)
        # The correction moves an egg's family: the geometry the two files give differs.
        assert pinned[0] != again[0] and draft[0] == again[0]
        plans = {}
        for name, (_, source) in {"pinned": pinned, "draft": draft, "rebuilt": again}.items():
            path = tmp_path / f"central_plan_{name}.json"
            path.write_text(json.dumps({**_central_plan(), "egghosts": source}), encoding="utf-8")
            plans[name] = path
        return plans

    @staticmethod
    def _argv(plan: Path, out: Path) -> list[str]:
        given = ("--event-set-verdict", "--period-floors-verdict", "--mask-family-verdict")
        return [
            "plan",
            "--real",
            *(a for flag in given for a in (flag, str(out / "unread.json"))),
            "--central-plan", str(plan),
            "--calendar", str(out / "unread.json"),
            "--first-rater", str(out / "unread.csv"),
            "--second-rater", str(out / "unread.csv"),
            "--registry", str(out / "unread.html"),
            "--out", str(out),
        ]  # fmt: skip

    @pytest.mark.parametrize("plan", ["draft", "rebuilt"])
    def test_a_mapping_corrected_after_the_locked_file_was_built_is_refused(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, plan: str
    ) -> None:
        plans = self._plans(tmp_path, monkeypatch)
        reached: list[Any] = []
        monkeypatch.setattr(d, "read_verdict_envelope", lambda *a: reached.append(a))
        out = tmp_path / "lock"
        assert d.main(self._argv(plans[plan], out)) == 1
        assert reached == [] and not (out / d.LOCK_FILE).exists()

    def test_the_pinned_locked_file_s_plan_is_read_on(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The control: the plan from the file the manifest pins passes on to the verdicts."""
        plans = self._plans(tmp_path, monkeypatch)

        def reached(*a: Any) -> Any:
            raise _ReachedError

        monkeypatch.setattr(d, "read_verdict_envelope", reached)
        with pytest.raises(_ReachedError):
            d.main(self._argv(plans["pinned"], tmp_path / "lock"))
