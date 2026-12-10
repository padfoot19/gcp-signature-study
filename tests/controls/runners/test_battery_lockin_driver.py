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
from datetime import UTC, datetime, timedelta
from fractions import Fraction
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
#: The pinned registry snapshot, where the repository's data holds it (event metadata only).
_SNAPSHOT = Path(__file__).parents[3] / "data" / "registry" / "pred_formal_2026-09-26.html"
P = dict(PROVISIONAL_MINIMUMS)
#: The commit the tests' ``start_state`` names, and every record and sizing here is drawn at.
COMMIT = "a" * 40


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
        # The windows' model the lock-in requires (model_failure): a stated background, and a
        # pool for each event.
        **cal.model_entries(
            cal.Model(
                cal.Background(0.01, 0.02),
                {"tuning": {}, "main": {e.event_id: 1800 for e in g.events}},
            )
        ),
    }


VALUES = {"c_phi": 1.0, "threshold": 4e-4, "n_cal": 30, "keep_floor": 2e-6, "flip_floor": 3e-6}


def _lock(tmp_path: Path, *, kappa: Fraction | None = None) -> dict[str, Any]:
    lock = {
        "control_id": d.CONTROL_ID,
        "kind": d.STAND_IN,
        **VALUES,
        "seeds": {r: d.lock_seed(r) for r in d.STREAMS},
        "central_plan_sha256": "c" * 64,
        "calendar": str(tmp_path / "calendar.json"),
        "calendar_sha256": "a" * 64,
        "kappa": None if kappa is None else float(kappa),
        "kappa_exact": None if kappa is None else str(kappa),
        "mask_family": {"path": "m", "sha256": "m" * 64, "passed": True},
        "plan": d.lock_plan(_central_plan(), VALUES, None),
    }
    (tmp_path / d.LOCK_FILE).write_text(json.dumps(lock), encoding="utf-8")
    return lock


def _unthinned(g: Any) -> Any:
    """The period geometry ``g`` under the unthinned geometry's name, as the lock plan's
    ``main_upper`` reads in these tests (:func:`_central_plan`)."""
    return period.PeriodGeometry(
        cal.Geometry(bl.UNTHINNED_GEOMETRY, g.geometry.events, g.geometry.log_population), g.tiles
    )


@pytest.fixture
def geometry(monkeypatch: pytest.MonkeyPatch) -> Any:
    g = _period_geometry()
    by_name = {bl.GATE_GEOMETRY: g, bl.UNTHINNED_GEOMETRY: _unthinned(g)}
    monkeypatch.setattr(d, "_period_geometry", lambda lock, name=bl.GATE_GEOMETRY: by_name[name])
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
            "floors": {"period_keep": 2e-6, "period_flip": 3e-6},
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


def _plan_inputs(
    tmp_path: Path, plan: dict[str, Any] | None = None, *, c: float = 1.0
) -> dict[str, Path]:
    """The ``plan`` step's inputs, as it reads them: the event-set and period-floors verdicts at
    ``c`` (N_cal 30), the central plan (:func:`_central_plan` unless given), a calendar, and a
    passing §6.9.9 validation run on that plan."""
    from tests.controls.runners import mask_family_records as records

    paths = {
        name: tmp_path / "in" / f"{name}.json"
        for name in ("event_set", "floors", "central", "calendar")
    }
    paths["event_set"].parent.mkdir(exist_ok=True)
    paths["event_set"].write_text(
        json.dumps(_envelope(d.EVENT_SET_CONTROL_ID, _event_set(c=c)["result"])), "utf-8"
    )
    paths["floors"].write_text(
        json.dumps(_envelope(pf.CONTROL_ID, _floors(c=c)["result"])), "utf-8"
    )
    paths["central"].write_text(json.dumps(_central_plan() if plan is None else plan), "utf-8")
    paths["calendar"].write_text("a calendar", "utf-8")
    paths["validation"] = TestTheValidationIsAudited.validation(
        tmp_path, paths["central"], records.envelope()
    )
    return paths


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
        return _plan_inputs(tmp_path)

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
        # By hand: 3 of 4 alike; rater 1 codes (a, b, c) as (2, 1, 1), rater 2 as (3, 1, 0), so
        # Σ n₁n₂ = 7 and κ = (4·3 − 7)/(16 − 7) = 5/9, exactly (round 10, I4).
        assert kappa == Fraction(5, 9)

    def test_an_uncoded_tuning_event_is_refused(self) -> None:
        a = ec.CATEGORIES[0]
        with pytest.raises(ValueError):
            d.coding_of({1: a}, {1: a}, [1, 2])

    @pytest.mark.skipif(
        not _SNAPSHOT.exists(), reason="GCP's registry page is not in the repository"
    )
    def test_the_lock_reads_kappa_over_the_tuning_windows_each_read_once(self) -> None:
        """The owner's decision of 2026-12-09, item 3 (a), through the lock's own reader of the
        pinned snapshot: §9.4's κ reads 41 tuning events, #44's window read once, through #43.
        Oracle: amendment 2026-12-08 (sixteenth entry)'s count of the snapshot's metadata (42
        events, 41 distinct windows). Two raters who agree on every event but the copy, #44, read κ
        = 1 by hand (every reading agrees, and more than one category is used, so p_o = 1 > p_e);
        read over the copy too, as before the decision, they would read below 1."""
        tuning = d.tuning_event_ids(_SNAPSHOT)
        assert len(tuning) == 41 and 43 in tuning and 44 not in tuning
        a, b, _ = ec.CATEGORIES
        first = {e: ec.CATEGORIES[e % 3] for e in (*tuning, 44)}
        second = {**first, 44: a if first[44] != a else b}
        _, kappa = d.coding_of(first, second, tuning)
        assert kappa == 1
        assert ec.cohens_kappa(first, second) < 1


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
        coding = {e: [*ec.CATEGORIES, ec.UNCLASSIFIABLE][k % 4] for k, e in enumerate(ids)}
        plan = d.lock_plan(base, VALUES, coding)
        for g in plan["geometries"]:
            assert [e["category"] for e in g["events"]] == [coding[e] for e in ids]

    @pytest.mark.parametrize("left_out", [1, 5, 6])
    def test_a_coding_that_leaves_out_an_event_the_plan_reads_is_refused(
        self, left_out: int
    ) -> None:
        """Review round 10, I3. Oracle: the archive run's own rule (``battery_run.coding_failure``):
        a coding must code every event the run reads, and §6.9.3's ``unclassifiable`` is an event
        coded so, not one never coded. 6 is every event: sheets holding the tuning stage alone. The
        mirror is the complete coding above."""
        base = _central_plan()
        ids = [e["event_id"] for e in base["geometries"][1]["events"]]
        coding = dict.fromkeys(ids[left_out:], ec.CATEGORIES[0])
        with pytest.raises(ValueError):
            d.lock_plan(base, VALUES, coding)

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
        # Amendment 2026-12-09, first entry: both halves, each sized to its own floor, the lock's.
        assert design["halves"] == ["keep", "flip"] and design["flip_floor"] == 3e-6
        assert "half" not in design
        assert design["null_replicates"] == 2_000 and design["power_replicates"] == 400
        assert "minimums" not in design and design["cells"] == lock["plan"]["cells"]
        raised = bl.raise_step(P, "event_category")
        assert d.period_step_design(lock, raised, geometry)["minimums"] == raised

    @staticmethod
    def _chosen(tmp_path: Path, lock: dict[str, Any], owed: list[bl.Owed]) -> list[Any]:
        commands = d._run_commands(tmp_path, lock, owed, _SCRIPT.parent)
        design = json.loads(
            (tmp_path / "runs" / "period" / bl.minimums_key(P) / "design.json").read_text("utf-8")
        )
        table = period.tasks(design, "main")
        return [table[int(c.split("--index ")[1].split()[0])] for c in commands]

    def test_the_period_commands_run_only_the_owed_prefix_of_the_table(
        self, tmp_path: Path, geometry: Any
    ) -> None:
        lock = _lock(tmp_path)
        owed = [
            bl.Owed("period_keep", "power", ("population",), P, 400),
            bl.Owed("period_keep", "null", ("missing_null_outage~r0.2",), P, 2_000),
        ]
        chosen = self._chosen(tmp_path, lock, owed)
        shared = [t for t in chosen if t.part == "shared"]
        assert {t.half for t in shared} == {"keep"} and len(shared) == 400
        missing = [t for t in chosen if t.part == "missing"]
        assert {t.cell for t in missing} == {"missing_null_outage~r0.2"} and len(missing) == 2_000

    def test_both_halves_runs_are_one_design_s_and_the_nulls_are_drawn_once(
        self, tmp_path: Path, geometry: Any
    ) -> None:
        """Amendment 2026-12-09, first entry: each half's power cells in its own shared tasks; the
        plain null in the sign-keeping half's, read on both; each missing null's task read on both.
        So the sign-flipping half owing its plain null to 2,000 runs the sign-keeping half's shared
        tasks on, and its power owes its own to 400; a missing null owed by one half runs once."""
        lock = _lock(tmp_path)
        owed = [
            bl.Owed("period_keep", "power", ("population",), P, 400),
            bl.Owed("period_flip", "power", ("population",), P, 400),
            bl.Owed("period_keep", "null", ("null",), P, 250),
            bl.Owed("period_flip", "null", ("null",), P, 2_000),
            bl.Owed("period_flip", "null", ("missing_null_cell~r0.05",), P, 2_000),
            bl.Owed("period_keep", "null", ("missing_null_cell~r0.05",), P, 250),
        ]
        chosen = self._chosen(tmp_path, lock, owed)
        assert not (tmp_path / "runs" / "period_keep").exists()
        assert not (tmp_path / "runs" / "period_flip").exists()
        shared = {h: sorted(t.replicate for t in chosen if t.half == h) for h in ("keep", "flip")}
        assert shared == {"keep": list(range(2_000)), "flip": list(range(400))}
        missing = [t for t in chosen if t.part == "missing"]
        assert sorted(t.replicate for t in missing) == list(range(2_000))
        assert {t.cell for t in missing} == {"missing_null_cell~r0.05"}

    def test_the_unthinned_geometry_s_nulls_are_drawn_to_250_and_no_further(
        self, tmp_path: Path
    ) -> None:
        """§9.4, Geometry (amendment 2026-12-10, fifth entry): "every power cell's 400 and each
        null's first 250, none of them running a second stage". Through ``central_step_plans`` and
        the central harness's own task table: the gate's null running on to 2,000 draws its
        unthinned twin to 250, and the unthinned rosters' own owed null to 250, while the gate
        geometry draws the gate's counts and no unthinned cell."""
        lock = _lock(tmp_path)
        missing = bl.NULL_CELLS[1]
        owed = [
            bl.Owed("central", "null", ("null",), P, 2_000),
            bl.Owed("central", "power", ("population",), P, 400),
            bl.Owed(bl.UNTHINNED_READINGS["central"], "null", (missing,), P, 250),
        ]
        gate, upper = d.central_step_plans(lock, owed)
        assert gate["task_geometries"] == [bl.GATE_GEOMETRY]
        assert gate["replicates_by_cell"] == {"null": 2_000, "population": 400}
        assert upper["task_geometries"] == [bl.UNTHINNED_GEOMETRY]
        assert upper["replicates_by_cell"] == {"null": 250, "population": 400, missing: 250}
        reach: dict[tuple[str, str], int] = {}
        for plan in (gate, upper):
            for t in cal.tasks(plan):
                key = (t["geometry"], t["cell"])
                reach[key] = max(reach.get(key, 0), int(t["last"]))
        assert reach == {
            (bl.GATE_GEOMETRY, "null"): 2_000,
            (bl.GATE_GEOMETRY, "population"): 400,
            (bl.UNTHINNED_GEOMETRY, "null"): 250,
            (bl.UNTHINNED_GEOMETRY, "population"): 400,
            (bl.UNTHINNED_GEOMETRY, missing): 250,
        }
        (only,) = d.central_step_plans(lock, owed[2:])
        assert only["task_geometries"] == [bl.UNTHINNED_GEOMETRY]

    def test_the_unthinned_period_design_draws_each_null_to_250_and_no_further(
        self, tmp_path: Path, geometry: Any
    ) -> None:
        """The period rule's unthinned design: its table's missing nulls end at 250, the gate
        design's at 2,000, both power halves at 400 (amendment 2026-12-10, fifth entry); and both
        compute the feature in the lock's form (sixth entry)."""
        lock = _lock(tmp_path)
        designs = {
            name: d.period_step_design(lock, P, g)
            for name, g in (
                (bl.GATE_GEOMETRY, geometry),
                (bl.UNTHINNED_GEOMETRY, _unthinned(geometry)),
            )
        }
        for name, nulls in ((bl.GATE_GEOMETRY, 2_000), (bl.UNTHINNED_GEOMETRY, 250)):
            design = designs[name]
            assert (design["null_replicates"], design["power_replicates"]) == (nulls, 400)
            assert design["feature_form"] == bl.FEATURE_FORM
            table = period.tasks(design, "main")
            assert 1 + max(t.replicate for t in table if t.part == "missing") == nulls
            # The shared replicates draw the plain null beside the power cells: to the larger.
            assert 1 + max(t.replicate for t in table if t.part == "shared") == max(nulls, 400)

    def test_a_plain_null_owed_alone_runs_no_sign_flipping_task(
        self, tmp_path: Path, geometry: Any
    ) -> None:
        """Amendment 2026-12-09, first entry: the plain null is drawn in the sign-keeping half's
        shared tasks alone. So its second stage, owed on the sign-flipping half with no power cell
        owed, runs those tasks to 2,000 and no sign-flipping task, which would draw power cells
        nothing owes."""
        lock = _lock(tmp_path)
        owed = [bl.Owed("period_flip", "null", ("null",), P, 2_000)]
        chosen = self._chosen(tmp_path, lock, owed)
        assert {(t.part, t.half) for t in chosen} == {("shared", "keep")}
        assert sorted(t.replicate for t in chosen) == list(range(2_000))


class TestGathering:
    def test_central_rows_are_the_gate_geometry_s_in_replicate_order(self, tmp_path: Path) -> None:
        lock = _lock(tmp_path)
        records = tmp_path / "runs" / "central" / bl.minimums_key(P) / "records"
        records.mkdir(parents=True)
        for geometry in ("main_thinned", "main_upper"):
            for first in (10, 0):
                rows = [
                    {
                        "replicate": r,
                        "minimums": P,
                        "g": geometry,
                        "c_phi": 1.0,
                        "commit": COMMIT,
                        **_drawn_under(lock),
                    }
                    for r in range(first, first + 10)
                ]
                (records / f"{geometry}__population__{first:05d}.json").write_text(
                    json.dumps(rows), encoding="utf-8"
                )
        got = d.gather(tmp_path, lock)
        rows = got["central"][bl.minimums_key(P)]["population"]
        assert [r["replicate"] for r in rows] == list(range(20))
        assert {r["g"] for r in rows} == {"main_thinned"}
        assert {r["commit"] for r in rows} == {COMMIT}

    def test_period_rows_take_their_task_s_replicate(self, tmp_path: Path, geometry: Any) -> None:
        lock = _lock(tmp_path)
        key_dir = tmp_path / "runs" / "period" / bl.minimums_key(P)
        (key_dir / "records").mkdir(parents=True)
        design = d.period_step_design(lock, P, geometry)
        (key_dir / "design.json").write_text(json.dumps(design), encoding="utf-8")
        sized = _period_sized(design)
        (tmp_path / "runs" / "period" / "sized.json").write_text(
            json.dumps(sized), encoding="utf-8"
        )
        for r in (1, 0):
            cell = "missing_null_cell~r0.01"
            doc = {
                "task": {"part": "missing", "replicate": r, "cell": cell},
                "design_sha256": period.design_digest(design),
                "sized_sha256": period.design_digest(sized),
                "background": design["background"],
                # One draw read on both halves (amendment 2026-12-09, first entry).
                "halves": {
                    "keep": {cell: {"minimums": P, "v": r}},
                    "flip": {cell: {"minimums": P, "v": 10 + r}},
                },
                "provenance": {"git_head": "b" * 40},
            }
            name = f"missing_r{r:04d}_missing_null_cell-r0.01.json"
            (key_dir / "records" / name).write_text(json.dumps(doc), encoding="utf-8")
        got = d.gather(tmp_path, lock)
        assert set(got) == {"period_keep", "period_flip"}
        rows = got["period_keep"][bl.minimums_key(P)]["missing_null_cell~r0.01"]
        assert [(r["replicate"], r["v"]) for r in rows] == [(0, 0), (1, 1)]
        flip = got["period_flip"][bl.minimums_key(P)]["missing_null_cell~r0.01"]
        assert [(r["replicate"], r["v"]) for r in flip] == [(0, 10), (1, 11)]
        # The records' one commit is kept on every row (round 10, I2; it was read and dropped).
        assert {r["commit"] for r in rows + flip} == {"b" * 40}

    def test_each_half_s_sizing_is_its_own_reading_s(self, tmp_path: Path, geometry: Any) -> None:
        """``sizing_of``, the compose step's reader: each half's cells in the two-half sizing are
        that half's reading's (amendment 2026-12-09, first entry)."""
        lock = _lock(tmp_path)
        design = d.period_step_design(lock, P, geometry)
        statuses = {("period_flip", "population"): "unreachable"}
        sized = _period_sized(design, commit=COMMIT, statuses=statuses)
        (tmp_path / "runs" / "period").mkdir(parents=True)
        (tmp_path / "runs" / "period" / "sized.json").write_text(json.dumps(sized), "utf-8")
        got = d.sizing_of(tmp_path, lock)
        twins = set(bl.UNTHINNED_READINGS.values())
        assert set(got) == {*bl.READINGS, *twins} and got["central"] == {}
        assert all(got[t] == {} for t in twins)
        keep, flip = got["period_keep"]["population"], got["period_flip"]["population"]
        assert keep == {"status": "sized", "magnitude": 0.1, "commit": COMMIT}
        assert flip == {"status": "unreachable", "magnitude": 0.15, "commit": COMMIT}
        # The unthinned rosters' sizing, its own file, is each half's twin's (review round 9, K6),
        # and leaves the gate's as it was.
        upper = _period_sized(
            d.period_step_design(lock, P, _unthinned(geometry)),
            commit=COMMIT,
            statuses={("period_keep", "population"): "unreachable"},
            magnitudes=(0.25, 0.35),
        )
        (tmp_path / "runs" / d.PERIOD_UNTHINNED).mkdir(parents=True)
        (tmp_path / "runs" / d.PERIOD_UNTHINNED / "sized.json").write_text(
            json.dumps(upper), "utf-8"
        )
        again = d.sizing_of(tmp_path, lock)
        assert {r: again[r] for r in bl.READINGS} == {r: got[r] for r in bl.READINGS}
        twin = bl.UNTHINNED_READINGS
        assert again[twin["period_keep"]]["population"] == {
            "status": "unreachable",
            "magnitude": 0.25,
            "commit": COMMIT,
        }
        assert again[twin["period_flip"]]["population"]["status"] == "sized"
        assert again[twin["central"]] == {}


class TestTheWindowsModelIsHeld:
    """The owner's decision of 2026-12-09, option 1: §9.4's lock run draws every window under a
    stated background and matches each event's baselines by §4.5. Oracle: the decision's terms,
    through ``main``'s ``plan`` step and :func:`gather`, the lock's two readers."""

    @pytest.mark.parametrize("stated", ["neither", "background_only"])
    def test_a_central_plan_without_the_model_cannot_gate_the_lock(
        self, tmp_path: Path, stated: str
    ) -> None:
        plan = _central_plan()
        del plan["candidate_pools"]
        if stated == "neither":
            del plan["background"]
        inputs = _plan_inputs(tmp_path, plan)
        assert TestTheValidationIsAudited.plan(inputs, tmp_path / "out") == 1
        assert not (tmp_path / "out").exists()

    def test_a_lock_s_period_design_carries_its_background(
        self, tmp_path: Path, geometry: Any
    ) -> None:
        lock = _lock(tmp_path)
        design = d.period_step_design(lock, P, geometry)
        assert design["background"] == lock["plan"]["background"] == {"cell": 0.01, "outage": 0.02}
        assert period.background_of(design) == cal.Background(0.01, 0.02)

    @pytest.mark.parametrize("moved", ["background", "pools", "neither_stated"])
    def test_a_central_row_drawn_under_another_model_is_refused(
        self, tmp_path: Path, moved: str
    ) -> None:
        lock = _lock(tmp_path)
        records = tmp_path / "runs" / "central" / bl.minimums_key(P) / "records"
        records.mkdir(parents=True)
        under = _drawn_under(lock)
        if moved == "background":
            under["background"] = {"cell": 0.0, "outage": 0.0}
        elif moved == "pools":
            under["candidate_pools_sha256"] = "0" * 64
        else:
            under = {}
        rows = [
            {"replicate": r, "minimums": P, "c_phi": 1.0, "commit": COMMIT, **_drawn_under(lock)}
            for r in range(3)
        ]
        rows[1] = {k: v for k, v in rows[1].items() if k not in _drawn_under(lock)} | under
        (records / "main_thinned__population__00000.json").write_text(
            json.dumps(rows), encoding="utf-8"
        )
        with pytest.raises(ValueError):
            d.gather(tmp_path, lock)

    def test_a_period_record_drawn_under_another_background_is_refused(
        self, tmp_path: Path, geometry: Any
    ) -> None:
        lock = _lock(tmp_path)
        key_dir = tmp_path / "runs" / "period" / bl.minimums_key(P)
        (key_dir / "records").mkdir(parents=True)
        design = d.period_step_design(lock, P, geometry)
        (key_dir / "design.json").write_text(json.dumps(design), encoding="utf-8")
        sized = _period_sized(design)
        (tmp_path / "runs" / "period" / "sized.json").write_text(
            json.dumps(sized), encoding="utf-8"
        )
        cell = {"missing_null_cell~r0.01": {"minimums": P}}
        doc = {
            "task": {"part": "missing", "replicate": 0, "cell": "missing_null_cell~r0.01"},
            "design_sha256": period.design_digest(design),
            "sized_sha256": period.design_digest(sized),
            "background": {"cell": 0.0, "outage": 0.0},
            "halves": {"keep": cell, "flip": cell},
            "provenance": {"git_head": "b" * 40},
        }
        name = "missing_r0000_missing_null_cell-r0.01.json"
        (key_dir / "records" / name).write_text(json.dumps(doc), encoding="utf-8")
        with pytest.raises(ValueError):
            d.gather(tmp_path, lock)
        doc["background"] = design["background"]
        (key_dir / "records" / name).write_text(json.dumps(doc), encoding="utf-8")
        got = d.gather(tmp_path, lock)
        assert got["period_keep"][bl.minimums_key(P)]["missing_null_cell~r0.01"]
        assert got["period_flip"][bl.minimums_key(P)]["missing_null_cell~r0.01"]


def _period_sized(
    design: dict[str, Any],
    *,
    commit: str | None = None,
    statuses: dict[tuple[str, str], str] | None = None,
    magnitudes: tuple[float, float] | None = None,
) -> dict[str, Any]:
    """A two-half period sizing as the harness's ``size`` step writes it (amendment 2026-12-09,
    first entry): each half's power cells at 0.1 on the sign-keeping half and 0.15 on the
    sign-flipping half (``magnitudes`` in their place), ``statuses`` giving a (reading, cell)
    another status."""
    power = period.cells_of(design["cells"])["power"]
    halves = {
        half: {
            "cells": {
                c.name: {
                    "magnitude": m,
                    "status": (statuses or {}).get((bl.PERIOD_READINGS[half], c.name), "sized"),
                }
                for c in power
            }
        }
        for half, m in zip(("keep", "flip"), magnitudes or (0.1, 0.15), strict=True)
    }
    head = {} if commit is None else {"commit": commit}
    return {**head, "halves": halves}


def _write_top(tmp_path: Path, top: float = 0.004, commit: str = COMMIT) -> dict[str, Any]:
    """The outage arm's central top as ``outage_top_owed`` writes it once its ladder stops."""
    from tests.controls.runners import battery_records as br

    record = br.outage_top(commit, top)
    directory = tmp_path / "runs" / d.OUTAGE_DIR
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "top.json").write_text(json.dumps(record), encoding="utf-8")
    return record


class TestSizingOwed:
    def test_it_owes_each_missing_file_then_the_period_composition_then_nothing(
        self, tmp_path: Path, geometry: Any
    ) -> None:
        lock = _lock(tmp_path)
        top = _write_top(tmp_path)
        first = d.sizing_owed(tmp_path, lock, _SCRIPT.parent)
        # The central sizing's plan is the lock plan stating the outage arm's top (amendment
        # 2026-12-09, eleventh entry).
        base_plan = json.loads((tmp_path / "runs" / "base" / "plan.json").read_text("utf-8"))
        assert base_plan == {**lock["plan"], "outage_top": top["top"]}
        power = [
            c for c in lock["plan"]["cells"] if c != "null" and not c.startswith("missing_null")
        ]
        central = [c for c in first if "study1_battery_calibration.py size" in c]
        assert len(central) == 2 * len(power)
        base = tmp_path / "runs" / "base"
        design = json.loads((base / "design.json").read_text("utf-8"))
        # The unthinned rosters are sized on their own design (review round 9, K6).
        upper = json.loads((base / "design_unthinned.json").read_text("utf-8"))
        table = period.tasks(design, "size")
        assert period.tasks(upper, "size") == table
        size_tasks = [c for c in first if "--part size" in c]
        assert len(size_tasks) == 2 * len(table)
        assert sum(f"--plan {base / 'design_unthinned.json'} " in c for c in size_tasks) == len(
            table
        )
        # The period sizing is composed only once every sizing task is recorded.
        assert not [c for c in first if "study1_period_battery_calibration.py size " in c]
        sized = tmp_path / "runs" / "central" / "sized"
        sized.mkdir(parents=True)
        for g in ("main_thinned", "main_upper"):
            for cell in power:
                (sized / f"{g}__{cell.replace(':', '-')}.json").write_text("{}", encoding="utf-8")
        for name in ("sizing_records", f"sizing_records_{d.PERIOD_UNTHINNED}"):
            (base / name).mkdir()
            for t in table:
                (base / name / f"{t.name}.json").write_text("{}", encoding="utf-8")
        second = d.sizing_owed(tmp_path, lock, _SCRIPT.parent)
        assert len(second) == 2 and all(" size --plan " in c for c in second)
        assert second[0].endswith(f"--out {tmp_path / 'runs' / 'period' / 'sized.json'}")
        assert second[1].endswith(f"--out {tmp_path / 'runs' / d.PERIOD_UNTHINNED / 'sized.json'}")
        (tmp_path / "runs" / "period" / "sized.json").write_text("{}", encoding="utf-8")
        assert d.sizing_owed(tmp_path, lock, _SCRIPT.parent) == second[1:]
        (tmp_path / "runs" / d.PERIOD_UNTHINNED / "sized.json").write_text("{}", "utf-8")
        assert d.sizing_owed(tmp_path, lock, _SCRIPT.parent) == []


def _share_doc(
    lock: dict[str, Any], level: float, r: int, full: int, *, events: int = 10, commit: str = COMMIT
) -> dict[str, Any]:
    """Replicate ``r``'s share at ``level`` as the central harness's ``matching`` step writes it:
    ``full`` of ``events`` event windows kept ten baselines."""
    windows = {"events": events, "events_full": full}
    return {
        "geometry": d.GATE_GEOMETRY,
        "cell": d.OUTAGE_CELL,
        "first": r,
        "replicates": 1,
        **_drawn_under(lock),
        "by_magnitude": {
            repr(level): {"events_full_share_mean": full / events, "windows": [windows]}
        },
        "commit": commit,
    }


def _write_shares(tmp_path: Path, lock: dict[str, Any], level: float, full: int, **kw: Any) -> None:
    shares = tmp_path / "runs" / d.OUTAGE_DIR / "shares"
    shares.mkdir(parents=True, exist_ok=True)
    for r in range(cal.OUTAGE_LADDER_REPLICATES):
        doc = _share_doc(lock, level, r, full, **kw)
        (shares / f"{d._level_name(level)}_r{r:04d}.json").write_text(json.dumps(doc), "utf-8")


class TestTheOutageArmsCentralTop:
    """Amendment 2026-12-09, eleventh entry, through ``sizing_owed``, the ``owed`` step's sizing.
    Oracle: the decided rule (the ladder read upward from 0.00025, a rung holding at 99% of the
    background's median share, the top the rung before the first that fails), and the central
    harness's own ``matching`` record for the file the ladder reads."""

    def _owed(self, tmp_path: Path, lock: dict[str, Any]) -> list[str]:
        owed: list[str] = d.sizing_owed(tmp_path, lock, _SCRIPT.parent)
        return owed

    def test_the_background_and_the_first_rung_are_owed_first_and_the_central_sizing_waits(
        self, tmp_path: Path, geometry: Any
    ) -> None:
        lock = _lock(tmp_path)
        owed = self._owed(tmp_path, lock)
        shares = [c for c in owed if "study1_battery_calibration.py matching " in c]
        n = cal.OUTAGE_LADDER_REPLICATES
        assert len(shares) == 2 * n
        assert sum(" --magnitudes 0.0 " in c for c in shares) == n
        assert sum(f" --magnitudes {cal.OUTAGE_LADDER[0]!r} " in c for c in shares) == n
        assert all(f"--geometry {d.GATE_GEOMETRY} --cell missing_outage" in c for c in shares)
        assert {c.split("--first ")[1].split()[0] for c in shares} == {str(r) for r in range(n)}
        # No central size run before the top, and no base plan to read one from; the period
        # reading's sizing does not wait.
        assert not [c for c in owed if "study1_battery_calibration.py size " in c]
        assert not (tmp_path / "runs" / "base" / "plan.json").exists()
        assert [c for c in owed if "--part size" in c]
        # The shares are drawn on the lock plan itself.
        held = tmp_path / "runs" / d.OUTAGE_DIR / "plan.json"
        assert json.loads(held.read_text("utf-8")) == lock["plan"]

    def test_each_rung_is_owed_once_the_one_below_holds_and_the_top_is_the_rung_before_the_first_failure(
        self, tmp_path: Path, geometry: Any
    ) -> None:
        lock = _lock(tmp_path)
        ladder = cal.OUTAGE_LADDER
        _write_shares(tmp_path, lock, 0.0, 10)
        for k in range(3):
            _write_shares(tmp_path, lock, ladder[k], 10)
            owed = [c for c in self._owed(tmp_path, lock) if " matching " in c]
            assert {c.split("--magnitudes ")[1].split()[0] for c in owed} == {repr(ladder[k + 1])}
            assert len(owed) == cal.OUTAGE_LADDER_REPLICATES
        # Rung 3 keeps a full ten in 9 of 10 events: 0.9 < 0.99 × 1.0, so the top is rung 2.
        _write_shares(tmp_path, lock, ladder[3], 9)
        owed = self._owed(tmp_path, lock)
        assert not [c for c in owed if " matching " in c]
        top = json.loads((tmp_path / "runs" / d.OUTAGE_DIR / "top.json").read_text("utf-8"))
        assert top["top"] == ladder[2] and top["commit"] == COMMIT
        assert [
            (r["magnitude"], r["median"], r["background_median"], r["holds"]) for r in top["rungs"]
        ] == [
            (ladder[0], 1.0, 1.0, True),
            (ladder[1], 1.0, 1.0, True),
            (ladder[2], 1.0, 1.0, True),
            (ladder[3], 0.9, 1.0, False),
        ]
        base_plan = json.loads((tmp_path / "runs" / "base" / "plan.json").read_text("utf-8"))
        assert base_plan["outage_top"] == ladder[2]
        assert [c for c in owed if "study1_battery_calibration.py size " in c]

    def test_compose_reads_the_top_beside_the_arm_s_central_sizing(
        self, tmp_path: Path, geometry: Any
    ) -> None:
        """``sizing_of``, the compose step's reader: the arm's central sizing carries the top
        ``top.json`` holds, and no other mechanism carries one."""
        lock = _lock(tmp_path)
        top = _write_top(tmp_path)
        sized = tmp_path / "runs" / "central" / "sized"
        sized.mkdir(parents=True)
        for cell in ("missing_outage", "missing_cell"):
            doc = {"status": "sized", "magnitude": 0.002, "commit": COMMIT, "cell": cell}
            (sized / f"{d.GATE_GEOMETRY}__{cell}.json").write_text(json.dumps(doc), "utf-8")
        central = d.sizing_of(tmp_path, lock)["central"]
        assert central["missing_outage"] == {
            "status": "sized",
            "magnitude": 0.002,
            "commit": COMMIT,
            "outage_top": top,
        }
        assert "outage_top" not in central["missing_cell"]

    def test_at_exactly_99_percent_a_rung_holds(self, tmp_path: Path, geometry: Any) -> None:
        lock = _lock(tmp_path)
        ladder = cal.OUTAGE_LADDER
        # 99 of 100 events keep ten at the rung against all 100 at the background: 0.99 × 1.0.
        _write_shares(tmp_path, lock, 0.0, 100, events=100)
        _write_shares(tmp_path, lock, ladder[0], 99, events=100)
        owed = [c for c in self._owed(tmp_path, lock) if " matching " in c]
        assert {c.split("--magnitudes ")[1].split()[0] for c in owed} == {repr(ladder[1])}

    def test_a_share_not_the_lock_s_is_refused(self, tmp_path: Path, geometry: Any) -> None:
        lock = _lock(tmp_path)
        _write_shares(tmp_path, lock, 0.0, 10)
        path = tmp_path / "runs" / d.OUTAGE_DIR / "shares" / "background_r0007.json"
        doc = json.loads(path.read_text("utf-8"))
        for change in (
            {"background": {"cell": 0.02, "outage": 0.02}},
            {"first": 8},
            {"cell": "missing_cell"},
            {"by_magnitude": {"0.00025": doc["by_magnitude"]["0.0"]}},
        ):
            path.write_text(json.dumps(doc | change), "utf-8")
            with pytest.raises(ValueError):
                self._owed(tmp_path, lock)

    def test_shares_drawn_at_two_commits_are_refused(self, tmp_path: Path, geometry: Any) -> None:
        lock = _lock(tmp_path)
        _write_shares(tmp_path, lock, 0.0, 10)
        _write_shares(tmp_path, lock, cal.OUTAGE_LADDER[0], 0, commit="b" * 40)
        with pytest.raises(ValueError):
            self._owed(tmp_path, lock)
        assert not (tmp_path / "runs" / d.OUTAGE_DIR / "top.json").exists()

    def test_the_file_the_harness_s_matching_step_writes_is_the_one_the_ladder_reads(
        self, tmp_path: Path, geometry: Any
    ) -> None:
        # The harness's own record for replicate 3 at the first rung, on the lock plan, with the
        # commit its step adds: the ladder reads its share as the harness's full_share.
        lock = _lock(tmp_path)
        level = cal.OUTAGE_LADDER[0]
        doc = cal.matching_shares(
            lock["plan"], d.GATE_GEOMETRY, cal.Cell("missing_outage"), [level], 1, first=3
        )
        doc |= {"commit": COMMIT}
        shares = tmp_path / "runs" / d.OUTAGE_DIR / "shares"
        shares.mkdir(parents=True)
        (shares / f"{d._level_name(level)}_r0003.json").write_text(json.dumps(doc), "utf-8")
        read = d._ladder_shares(shares, lock)
        windows = doc["by_magnitude"][repr(level)]["windows"][0]
        assert read == {level: {3: (cal.full_share(windows), COMMIT)}}


def _row(r: int, consistent: str | None) -> dict[str, Any]:
    tests = tuple(bl.SECTIONS)
    levels = {
        str(level): {t: "consistent" if t == consistent else "not_supported" for t in tests}
        for level in (bl.LEVEL, bl.FALLBACK_LEVEL)
    }
    return {"replicate": r, "minimums": dict(P), "levels": levels}


def _drawn_row_test(cell: str, r: int, k: int, nk: int) -> str | None:
    """The test a written row reads consistent: a power cell's own in its first ``k`` replicates,
    and §6.9.4, so that §7.7's rule 1 names a mechanism, in a null's first ``nk``."""
    if cell in bl.NULL_CELLS:
        return "timing_archive" if r < nk else None
    own = _own_test(cell)
    return own if r < k else None


def _own_test(cell: str) -> str | None:
    kind = cell.split(":")[0]
    return {
        "family": "device_family",
        "population": "population_density",
        "category": "event_category",
        "missing_cell": "timing_archive",
        "missing_outage": "timing_archive",
    }.get(kind)


def _drawn_under(lock: dict[str, Any]) -> dict[str, Any]:
    """The keys a central row states its windows' model by: the lock plan's, as the harness writes
    them (``record_entries``)."""
    entries: dict[str, Any] = cal.record_entries(cal.plan_model(lock["plan"]))
    return entries


def _write_every_record(
    tmp_path: Path,
    lock: dict[str, Any],
    geometry: Any,
    *,
    central_commit: str = COMMIT,
    period_commit: str = COMMIT,
    c_phi: float | None = None,
    statuses: dict[tuple[str, str], str] | None = None,
    unthinned: int = 360,
    unthinned_null: int = 0,
    unthinned_period: bool = True,
) -> None:
    """Every cell's records on every reading at the provisional minimums: each power cell's own
    test consistent in 360 of its 400 replicates, no null asserting a mechanism; every mechanism
    sized on every reading; all drawn at the lock's c and at :data:`COMMIT`, in a runs directory
    claimed for the lock as ``lock.json`` holds it (``period_commit`` and ``central_commit`` set
    either harness's commit, and ``statuses`` a (reading, cell)'s sizing status). The period
    records are both halves', as the harness writes them for the lock's two-half design (amendment
    2026-12-09, first entry). The unthinned rosters' alike, as the central harness draws them beside
    the gate geometry and the period harness on their own design (review round 9, K6), each power
    cell's own test consistent in ``unthinned`` of 400 and each sizing at magnitude 0.3 on the
    central reading, 0.25 and 0.35 on the period halves, and each of their nulls asserting a
    mechanism (§6.9.4 consistent) in its first ``unthinned_null`` replicates; ``unthinned_period``
    false leaves the period rule's unthinned runs undrawn and unsized."""
    d.runs_held(tmp_path, (tmp_path / d.LOCK_FILE).read_bytes(), claim=True)
    key = bl.minimums_key(P)
    central = tmp_path / "runs" / "central" / key / "records"
    central.mkdir(parents=True)
    for geometry_name, k, nk in (
        (bl.GATE_GEOMETRY, 360, 0),
        (bl.UNTHINNED_GEOMETRY, unthinned, unthinned_null),
    ):
        for cell in lock["plan"]["cells"]:
            n = 250 if cell in bl.NULL_CELLS else 400
            for first in range(0, n, 50):
                rows = [
                    {
                        **_row(r, _drawn_row_test(cell, r, k, nk)),
                        "c_phi": lock["c_phi"] if c_phi is None else c_phi,
                        "commit": central_commit,
                        **_drawn_under(lock),
                    }
                    for r in range(first, first + 50)
                ]
                name = f"{geometry_name}__{cell.replace(':', '-')}__{first:05d}.json"
                (central / name).write_text(json.dumps(rows), encoding="utf-8")
    sized_dir = tmp_path / "runs" / "central" / "sized"
    sized_dir.mkdir(parents=True)
    # The outage arm's central top, and its sizing within it (amendment 2026-12-09, eleventh entry).
    top = _write_top(tmp_path, commit=central_commit)["top"]
    for cell in bl.mechanism_cells():
        status = (statuses or {}).get(("central", cell), "sized")
        magnitude = top if cell == d.OUTAGE_CELL else 0.2
        doc = {"status": status, "magnitude": magnitude, "commit": central_commit, "cell": cell}
        (sized_dir / f"main_thinned__{cell.replace(':', '-')}.json").write_text(
            json.dumps(doc), encoding="utf-8"
        )
        upper = {"status": "sized", "magnitude": 0.3, "commit": central_commit, "cell": cell}
        (sized_dir / f"{bl.UNTHINNED_GEOMETRY}__{cell.replace(':', '-')}.json").write_text(
            json.dumps(upper), encoding="utf-8"
        )

    def period_rows(names: list[str], r: int, k: int, nk: int) -> dict[str, Any]:
        cells = {n: _row(r, _drawn_row_test(n, r, k, nk)) for n in names}
        for row in cells.values():
            del row["replicate"]  # a period row carries no replicate: its task does
        return cells

    for directory, g, k, nk in (
        ("period", geometry, 360, 0),
        *(
            ((d.PERIOD_UNTHINNED, _unthinned(geometry), unthinned, unthinned_null),)
            if unthinned_period
            else ()
        ),
    ):
        key_dir = tmp_path / "runs" / directory / key
        (key_dir / "records").mkdir(parents=True)
        design = d.period_step_design(lock, P, g)
        (key_dir / "design.json").write_text(json.dumps(design), encoding="utf-8")
        power = [c.name for c in period.cells_of(design["cells"])["power"]]
        sized = _period_sized(
            design,
            commit=period_commit,
            statuses=statuses if directory == "period" else None,
            magnitudes=None if directory == "period" else (0.25, 0.35),
        )
        (tmp_path / "runs" / directory / "sized.json").write_text(
            json.dumps(sized), encoding="utf-8"
        )
        for t in period.tasks(design, "main"):
            if t.part == "shared" and t.replicate < 400:
                # The sign-keeping half's task draws the plain null, read on both halves.
                halves = (
                    {
                        "keep": period_rows([*power, "null"], t.replicate, k, nk),
                        "flip": period_rows(["null"], t.replicate, k, nk),
                    }
                    if t.half == "keep"
                    else {"flip": period_rows(power, t.replicate, k, nk)}
                )
            elif t.part == "missing" and t.replicate < 250:
                halves = {
                    h: period_rows([str(t.cell)], t.replicate, k, nk) for h in ("keep", "flip")
                }
            else:
                continue
            doc = {
                "task": t.as_json(),
                "design_sha256": period.design_digest(design),
                "sized_sha256": period.design_digest(sized),
                "background": design["background"],
                "halves": halves,
                "provenance": {"git_head": period_commit},
            }
            (key_dir / "records" / f"{t.name}.json").write_text(json.dumps(doc), encoding="utf-8")


def _gate_lock(tmp_path: Path, values: dict[str, float] | None = None) -> dict[str, Any]:
    """A stand-in lock at ``values`` (:data:`VALUES` by default) whose gate geometry holds the
    provisional minimums, on a validation file it read by its bytes; written to ``lock.json``."""
    lock = _lock(tmp_path)
    if values is not None:
        lock |= values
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
    return lock


class TestTheWholeLoop:
    def test_with_every_record_nothing_is_owed_and_compose_writes_the_verdict(
        self, tmp_path: Path, geometry: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from gcpsig.controls.runners._verdict import read_verdict_envelope

        lock = _gate_lock(tmp_path)
        monkeypatch.setattr(d, "sizing_owed", lambda out, lock, script: [])
        monkeypatch.setattr(d, "start_state", lambda driver: COMMIT)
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
        # Round 10: the sources name the central sizing files and the runs directory's claim
        # (K4, I1); the deposit holds each mechanism's sizing as its harness wrote it, the verdict
        # states it on both readings (K4), and names the one commit every replicate was drawn at,
        # the commit compose ran at, whose import manifest records the harness scripts (I2).
        named = {s["path"] for s in held["sources"]}
        assert {
            f"runs/central/sized/{d.GATE_GEOMETRY}__{c.replace(':', '-')}.json"
            for c in bl.mechanism_cells()
        } <= named
        assert {"runs/lock.sha256", "runs/period/sized.json"} <= named
        assert held["sizing"] == d.sizing_of(tmp_path, lock)
        assert set(result["sizing"]) == set(bl.READINGS) and result["unreachable"] == []
        assert all(
            set(result["sizing"][r]) == set(bl.mechanism_cells())
            and {e["status"] for e in result["sizing"][r].values()} == {"sized"}
            for r in bl.READINGS
        )
        assert result["records_commit"] == envelope["git_commit"] == COMMIT
        assert set(bl.HARNESS_SCRIPTS) <= set(envelope["import_manifest"]["files"])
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


class TestTheUnthinnedRosters:
    """Review round 9, K6. §9.4, Geometry: "The rosters are thinned at random, year by year, to at
    most 65 eggs, … and this thinned geometry is the one every gate below reads. The unthinned
    rosters, an upper bound since the file's end dates are mostly absent, are run on the same
    replicates, every power cell's 400 and each null's first 250, none of them running a second
    stage, and reported beside it" (as amended 2026-12-10, fifth entry; the counts are held by
    TestTheStepPlans and TestTheGateHoldsTheUnthinnedNulls). Until 2026-12-10 the lock gathered no
    central unthinned row and the period rule's design read the thinned geometry alone. Oracles:
    that sentence, and the gate's verdict read with the unthinned rows at another count, which
    must not move it."""

    def test_the_period_design_on_the_unthinned_rosters_reads_the_plan_s_unthinned_events(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The lens's prediction, through ``sizing_owed`` and the calendar read
        (:func:`_period_geometry`, only the calendar file's read stubbed): the lock-in writes a
        period design on the plan's ``main_upper``, at the gate design's seed, values and cells,
        whose rosters are the plan's unthinned ones, two eggs wider here than the thinned, and whose
        nulls stop at their first 250 (amendment 2026-12-10, fifth entry)."""
        lock = _lock(tmp_path)
        upper = next(g for g in lock["plan"]["geometries"] if g["name"] == "main_upper")
        for e in upper["events"]:
            extra = [900 + 10 * int(e["event_id"]) + i for i in (0, 1)]
            e["eggs"] = [*e["eggs"], *extra]
            e["families"] = [*e["families"], "Orion", "Orion"]
            e["units"] = [*e["units"], *([x, 1.0 * x, 2.0] for x in extra)]
        (tmp_path / d.LOCK_FILE).write_text(json.dumps(lock), encoding="utf-8")
        tiles = {int(e["event_id"]): 1 + k % 2 for k, e in enumerate(upper["events"])}
        monkeypatch.setattr(d, "load_main_set_calendar", lambda path: "calendar")
        monkeypatch.setattr(
            d.period_rule,
            "schedules",
            lambda calendar: [
                type("S", (), {"event_id": e, "n_tiles": n})() for e, n in tiles.items()
            ],
        )
        _write_top(tmp_path)
        d.sizing_owed(tmp_path, lock, _SCRIPT.parent)
        base = tmp_path / "runs" / "base"
        gate = json.loads((base / "design.json").read_text("utf-8"))
        design = json.loads((base / "design_unthinned.json").read_text("utf-8"))
        assert design["geometry"]["name"] == bl.UNTHINNED_GEOMETRY
        assert [e["eggs"] for e in design["geometry"]["events"]] == [
            e["eggs"] for e in upper["events"]
        ]
        assert [len(e["eggs"]) for e in design["geometry"]["events"]] == [
            len(e["eggs"]) + 2 for e in gate["geometry"]["events"]
        ]
        assert design["tiles"] == gate["tiles"] == list(tiles.values())
        # Each null to its first 250 and no second stage (amendment 2026-12-10, fifth entry),
        # where the gate's design draws to the second stage's 2,000; nothing else differs.
        assert (design["null_replicates"], gate["null_replicates"]) == (250, 2000)
        assert {k: v for k, v in design.items() if k not in ("geometry", "null_replicates")} == {
            k: v for k, v in gate.items() if k not in ("geometry", "null_replicates")
        }

    def test_an_owed_unthinned_period_run_is_drawn_on_its_own_design(
        self, tmp_path: Path, geometry: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Through ``owed``: with every gate record drawn and the period rule's unthinned runs
        not, the gate's verdict is complete and the unthinned rows of every rate it read are owed,
        on a design of their own under ``runs/period_unthinned/``, read with their own sizing."""
        lock = _gate_lock(tmp_path)
        monkeypatch.setattr(d, "sizing_owed", lambda out, lock, script: [])
        _write_every_record(tmp_path, lock, geometry, unthinned_period=False)
        assert d.main(["owed", "--out", str(tmp_path)]) == 0
        owed = (tmp_path / d.OWED_FILE).read_text("utf-8").splitlines()
        key_dir = tmp_path / "runs" / d.PERIOD_UNTHINNED / bl.minimums_key(P)
        design = json.loads((key_dir / "design.json").read_text("utf-8"))
        assert design == json.loads(json.dumps(d.period_step_design(lock, P, _unthinned(geometry))))
        assert design["geometry"]["name"] == bl.UNTHINNED_GEOMETRY
        sized = tmp_path / "runs" / d.PERIOD_UNTHINNED / "sized.json"
        assert owed and all(
            f"--plan {key_dir / 'design.json'} --part main --sized {sized} " in c for c in owed
        )
        # The tasks a lock's period run draws: each half's power to 400, the nulls to 250.
        table = period.tasks(design, "main")
        drawn = {int(c.split(" --index ")[1].split()[0]) for c in owed}
        assert drawn == {
            i for i, t in enumerate(table) if t.replicate < (400 if t.part == "shared" else 250)
        }

    def test_gather_files_the_unthinned_rows_under_each_reading_s_twin(
        self, tmp_path: Path, geometry: Any
    ) -> None:
        lock = _gate_lock(tmp_path)
        _write_every_record(tmp_path, lock, geometry, unthinned=300)
        got = d.gather(tmp_path, lock)
        key = bl.minimums_key(P)
        assert set(got) == {*bl.READINGS, *bl.UNTHINNED_READINGS.values()}
        for reading, twin in bl.UNTHINNED_READINGS.items():
            for cell, own in (("population", "population_density"), ("null", None)):
                gate, upper = got[reading][key][cell], got[twin][key][cell]
                assert [r["replicate"] for r in upper] == [r["replicate"] for r in gate]
                if own is not None:
                    hits = [
                        sum(bl._consistent(r, own, bl.LEVEL) for r in rows)
                        for rows in (gate, upper)
                    ]
                    assert hits == [360, 300]

    def test_the_verdict_reports_the_unthinned_rates_beside_the_gate_s_and_decides_on_neither(
        self, tmp_path: Path, geometry: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Through ``compose`` and the lock-in gate's reading: the unthinned rosters read 300 of
        400 in every power cell where the gate geometry reads 360, and each null asserts a
        mechanism in 5 of its 250 where the gate's asserts none; the verdict reports 0.75 beside
        the gate's 0.9, 5 of 250 beside the gate's 0, and each mechanism's unthinned sizing as the
        harnesses wrote it; every other field is the verdict composed with the unthinned rows as
        the gate's. An edit to the report is refused by the gate."""
        from gcpsig.controls.runners._verdict import read_verdict_envelope

        monkeypatch.setattr(d, "sizing_owed", lambda out, lock, script: [])
        monkeypatch.setattr(d, "start_state", lambda driver: COMMIT)
        results = []
        for unthinned, nulls in ((300, 5), (360, 0)):
            out = tmp_path / str(unthinned)
            out.mkdir()
            lock = _gate_lock(out)
            _write_every_record(out, lock, geometry, unthinned=unthinned, unthinned_null=nulls)
            assert d.main(["owed", "--out", str(out)]) == 0
            assert (out / d.OWED_FILE).read_text("utf-8") == ""
            assert d.main(["compose", "--out", str(out)]) == 0
            results.append(read_verdict_envelope(out / d.VERDICT_FILE))
        envelope, same = results
        result = envelope["result"]
        report = result["unthinned"]
        assert report["geometry"] == bl.UNTHINNED_GEOMETRY
        for test, steps in result["power"].items():
            (gate_step,), (upper_step,) = steps, report["power"][test]
            assert set(upper_step["cells"]) == set(gate_step["cells"])
            assert {c["rate"] for c in gate_step["cells"].values()} == {0.9}
            assert {c["rate"] for c in upper_step["cells"].values()} == {0.75}
            assert (upper_step["minimums"], upper_step["level"]) == (P, bl.LEVEL)
        joint = report["joint_at_alpha"]
        assert set(joint["nulls"]) == set(bl.READINGS)
        gate_joint = result["joint_at_alpha"]
        for reading, nulls in joint["nulls"].items():
            assert {c: (v["count"], v["n"]) for c, v in nulls.items()} == dict.fromkeys(
                bl.NULL_CELLS, (5, 250)
            )
            assert {
                c: v["count"] for c, v in gate_joint["nulls"][reading].items()
            } == dict.fromkeys(bl.NULL_CELLS, 0)
        assert joint["by_reading"] == dict.fromkeys(bl.READINGS, 0.02) and joint["rate"] == 0.02
        assert gate_joint["rate"] == 0.0 and report["joint_under_fallback"] is None
        assert {
            r: {e["magnitude"] for e in cells.values()} for r, cells in report["sizing"].items()
        } == {"central": {0.3}, "period_keep": {0.25}, "period_flip": {0.35}}
        for key in set(result) - {"unthinned", "deposit"}:
            assert result[key] == same["result"][key], key
        assert same["result"]["unthinned"]["power"] != report["power"]
        sha = json.loads((tmp_path / "300" / d.LOCK_FILE).read_text("utf-8"))["mask_family"]
        assert (
            bl.verdict_failures(envelope, tmp_path / "300", mask_family_sha256=sha["sha256"]) == []
        )
        edited = json.loads(json.dumps(envelope))
        edited["result"]["unthinned"]["power"]["population_density"][0]["cells"][
            "central|population"
        ]["rate"] = 0.9
        assert bl.verdict_failures(edited, tmp_path / "300", mask_family_sha256=sha["sha256"]) != []


class TestTheGateHoldsTheUnthinnedNulls:
    """The lock-in gate's reading (:func:`~gcpsig.controls.runners.battery_lockin.verdict_failures`)
    refuses an unthinned null read over more than its first 250 (amendment 2026-12-10, fifth entry),
    on the verdict it is given and on the one its deposit recomposes to. Oracle: the guard's own
    output (``unthinned_null_failures``) reaching the gate's, through the real entry point."""

    @pytest.fixture
    def composed(
        self, tmp_path: Path, geometry: Any, monkeypatch: pytest.MonkeyPatch
    ) -> tuple[dict[str, Any], Path, str]:
        from gcpsig.controls.runners._verdict import read_verdict_envelope

        monkeypatch.setattr(d, "sizing_owed", lambda out, lock, script: [])
        monkeypatch.setattr(d, "start_state", lambda driver: COMMIT)
        lock = _gate_lock(tmp_path)
        _write_every_record(tmp_path, lock, geometry)
        assert d.main(["owed", "--out", str(tmp_path)]) == 0
        assert d.main(["compose", "--out", str(tmp_path)]) == 0
        envelope = read_verdict_envelope(tmp_path / d.VERDICT_FILE)
        sha = json.loads((tmp_path / d.LOCK_FILE).read_text("utf-8"))["mask_family"]["sha256"]
        assert bl.verdict_failures(envelope, tmp_path, mask_family_sha256=sha) == []
        return envelope, tmp_path, sha

    def test_a_verdict_reading_a_null_over_2000_is_refused(
        self, composed: tuple[dict[str, Any], Path, str]
    ) -> None:
        envelope, out, sha = composed
        edited = json.loads(json.dumps(envelope))
        edited["result"]["unthinned"]["joint_at_alpha"]["nulls"]["central"]["null"]["n"] = 2_000
        named = bl.unthinned_null_failures(edited["result"]["unthinned"])
        assert len(named) == 1
        assert set(named) <= set(bl.verdict_failures(edited, out, mask_family_sha256=sha))

    def test_a_deposit_recomposing_to_one_is_refused(
        self,
        composed: tuple[dict[str, Any], Path, str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """This code reading a null over more than 250 is refused on the recomposition alone: the
        verdict given reads 250, and the gate's recomposition, here made to read 2,000, is named."""
        envelope, out, sha = composed
        real = bl.unthinned_report

        def over(records: Any, verdict: Any) -> Any:
            owed, report = real(records, verdict)
            if report is not None:
                report = json.loads(json.dumps(report))
                report["joint_at_alpha"]["nulls"]["central"]["null"]["n"] = 2_000
            return owed, report

        monkeypatch.setattr(bl, "unthinned_report", over)
        recomposed = {"joint_at_alpha": {"nulls": {"central": {"null": {"n": 2_000}}}}}
        expected = {
            f"{f} (as its deposit recomposes)" for f in bl.unthinned_null_failures(recomposed)
        }
        assert len(expected) == 1
        assert bl.unthinned_null_failures(envelope["result"]["unthinned"]) == []
        assert expected <= set(bl.verdict_failures(envelope, out, mask_family_sha256=sha))

    def test_a_lock_whose_plan_computes_in_another_form_is_refused(
        self,
        composed: tuple[dict[str, Any], Path, str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Amendment 2026-12-10, sixth entry: the lock writes its form into the central plan, and
        the gate holds the plan to the registered form. The lock here computed in the polynomial
        form; with the registered form read as iisignature, as a harness whose check failed would
        set it, exactly one more failure is named, and it is the plan's."""
        envelope, out, sha = composed
        before = set(bl.verdict_failures(envelope, out, mask_family_sha256=sha))
        monkeypatch.setitem(bl.REGISTERED_ECHO, "feature_form", "iisignature")
        after = set(bl.verdict_failures(envelope, out, mask_family_sha256=sha))
        assert before == set() and len(after - before) == 1
        assert json.loads((out / d.LOCK_FILE).read_text("utf-8"))["plan"]["feature_form"] == (
            "polynomial"
        )


@pytest.mark.parametrize("step", ["owed", "compose"])
def test_central_rows_drawn_at_another_c_than_the_lock_s_are_refused(
    tmp_path: Path, geometry: Any, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    """Review round 10, I1: a central row records the c it ran at (``run_block``), and a battery
    whose rows ran at another c than its lock's was drawn under another lock, whatever directory
    holds it. The runs directory is this lock's here, so the refusal is the rows' own. Mirror:
    :class:`TestTheWholeLoop`, every row at the lock's c."""
    monkeypatch.setattr(d, "sizing_owed", lambda out, lock, script: [])
    monkeypatch.setattr(d, "start_state", lambda driver: COMMIT)
    lock = _gate_lock(tmp_path)
    _write_every_record(tmp_path, lock, geometry, c_phi=0.5)
    assert d.main([step, "--out", str(tmp_path)]) == 1
    assert not (tmp_path / d.VERDICT_FILE).exists()


@pytest.mark.parametrize("drawn_at", ["central", "period", "both"])
def test_compose_at_another_commit_than_the_draws_is_refused(
    tmp_path: Path, geometry: Any, monkeypatch: pytest.MonkeyPatch, drawn_at: str
) -> None:
    """Review round 10, I2: the verdict names the commit compose runs at, and its import manifest
    the harness scripts' blobs there, which the tie holds to R; replicates drawn at another commit
    were drawn by other code. Mirror: :class:`TestTheWholeLoop`, every draw at compose's commit."""
    monkeypatch.setattr(d, "sizing_owed", lambda out, lock, script: [])
    monkeypatch.setattr(d, "start_state", lambda driver: COMMIT)
    lock = _gate_lock(tmp_path)
    other = "b" * 40
    _write_every_record(
        tmp_path,
        lock,
        geometry,
        central_commit=other if drawn_at in ("central", "both") else COMMIT,
        period_commit=other if drawn_at in ("period", "both") else COMMIT,
    )
    assert d.main(["owed", "--out", str(tmp_path)]) == 0
    assert d.main(["compose", "--out", str(tmp_path)]) == 1
    assert not (tmp_path / d.VERDICT_FILE).exists()


class TestARePlannedBatteryRunsInAFreshDirectory:
    """Review round 10, I1. ``plan`` writes ``lock.json`` once, and a refusal at the gate is cured
    by planning again; in the same directory every harness file under ``runs/`` (the base plan the
    central sizing read, the sizing files, each step's plan and design, the records) was drawn at
    the first lock's values, and was reused while the verdict echoed the second's. Oracle: a lock's
    values are the ones its replicates were drawn at (§9.4's lock run). Lock B differs from A in
    its threshold alone, so its c is the c the central rows ran at and the rows' own check passes:
    the refusal is the directory's claim. Mirror: the same lock carries on, here and in
    :class:`TestTheWholeLoop`."""

    @pytest.fixture
    def drawn(self, tmp_path: Path, geometry: Any, monkeypatch: pytest.MonkeyPatch) -> Path:
        """Every record drawn and nothing owed under lock A; then ``plan`` re-run as lock B."""
        monkeypatch.setattr(d, "sizing_owed", lambda out, lock, script: [])
        monkeypatch.setattr(d, "start_state", lambda driver: COMMIT)
        lock = _gate_lock(tmp_path)
        _write_every_record(tmp_path, lock, geometry)
        assert d.main(["owed", "--out", str(tmp_path)]) == 0
        assert (tmp_path / "runs" / d.RUNS_LOCK).read_text("utf-8").strip() == hashlib.sha256(
            (tmp_path / d.LOCK_FILE).read_bytes()
        ).hexdigest()
        return tmp_path

    @staticmethod
    def replan(out: Path, threshold: float) -> None:
        lock = json.loads((out / d.LOCK_FILE).read_text("utf-8"))
        (out / d.LOCK_FILE).unlink()
        (out / d.LOCK_FILE).write_text(json.dumps(lock | {"threshold": threshold}), "utf-8")

    @pytest.mark.parametrize("step", ["owed", "compose"])
    def test_a_lock_planned_again_over_another_s_runs_is_refused(
        self, drawn: Path, step: str
    ) -> None:
        self.replan(drawn, 2.5866e-4)
        assert d.main([step, "--out", str(drawn)]) == 1
        assert not (drawn / d.VERDICT_FILE).exists()

    def test_runs_no_lock_has_claimed_are_refused(self, drawn: Path) -> None:
        """A directory drawn before the claim existed (2026-12-09) holds runs of no named lock."""
        (drawn / "runs" / d.RUNS_LOCK).unlink()
        assert d.main(["owed", "--out", str(drawn)]) == 1

    @pytest.mark.parametrize("step", ["owed", "compose"])
    def test_the_lock_that_claimed_them_carries_on(self, drawn: Path, step: str) -> None:
        self.replan(drawn, VALUES["threshold"])
        assert d.main([step, "--out", str(drawn)]) == 0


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
    # The scripts the job guards at R are the ones the verdict's import manifest records (round
    # 10, I2): the two harnesses and the period rule the period harness imports.
    assert job.split("HARNESSES=")[1].split("\n")[0].strip('"').split() == list(bl.HARNESS_SCRIPTS)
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


# ------------------------------------------------------- a real lock's inputs (review round 10)

#: The planted registry reading: 42 tuning-set events in 2004 and six main-set events over two
#: years, each at its headline-window start, as ``registry_starts`` gives them.
_TUNING = {e: datetime(2004, 1, 1, tzinfo=UTC) + timedelta(days=5 * e) for e in range(1, 43)}
_MAIN = {
    101 + k: datetime(2005 + k // 3, 3 * (k % 3) + 2, 1, tzinfo=UTC) for k in range(6)
}  # fmt: skip
#: §9.4's thinning, as the plan's ``--network-size`` gives it: every main-set year to 65 eggs.
_SIZES = {"2005": 65, "2006": 65}


class TestARealLockIsHeldToItsInputs:
    """Review round 10, K3, K5, K1, I3 and I4, each through ``main``'s ``plan --real``.

    Oracles: §9.4, Geometry: "Every parsed main-set event … The rosters are thinned at random, year
    by year, to at most 65 eggs, … and this thinned geometry is the one every gate below reads";
    §11, which freezes the population raster and both raters' sheets by sha256 in
    ``configs/auxiliary_manifest.yaml`` and has the archive run read them only through
    ``auxiliary.check``; §6.9.3's ``unclassifiable``, given to an event coded so or coded
    differently, not to one never coded; §10's "κ < 0.6".

    The central plan is the harness's own ``build_plan`` on a planted registry reading (42 tuning
    events, six main-set events over 2005 and 2006), a locked egg-host file of 70 eggs open
    throughout, pinned by the manifest, and a raster file; the raters' sheets code every event,
    the tuning stage as the 36-agreement table whose κ is 3/5 exactly. The control locks and
    records each input; each refusal exits 1 with no lock written.
    """

    @pytest.fixture
    def real(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
        import types

        import gcpsig.acquisition.phase1_run as phase1
        import gcpsig.acquisition.registry as registry_module
        import gcpsig.eventset.plan as eplan
        from gcpsig.alternatives import egghosts as eh
        from tests.alternatives.test_event_category import KAPPA_THREE_FIFTHS, codings_of

        windows = {
            s: [types.SimpleNamespace(event_id=e, t_start=t) for e, t in starts.items()]
            for s, starts in (("tuning", _TUNING), ("main", _MAIN))
        }
        monkeypatch.setattr(registry_module, "load_event_registry", lambda path: None)
        monkeypatch.setattr(
            eplan,
            "plan_event_windows",
            lambda reg: types.SimpleNamespace(of=lambda s, duration: windows[s]),
        )
        # The pools' reading of the registry (candidate_pools): nothing registered beside them.
        monkeypatch.setattr(
            cal.matching, "registered_occupancy", lambda reg: cal.matching.Occupancy()
        )
        registry = tmp_path / "registry.html"
        registry.write_text("the pinned registry snapshot", encoding="utf-8")
        monkeypatch.setattr(
            phase1, "REGISTRY_SNAPSHOT_SHA256", hashlib.sha256(registry.read_bytes()).hexdigest()
        )
        monkeypatch.setattr(d, "tuning_event_ids", lambda path: sorted(_TUNING))

        class _Raster:
            def __enter__(self) -> _Raster:
                return self

            def __exit__(self, *a: Any) -> None:
                return None

        monkeypatch.setitem(
            sys.modules, "rasterio", types.SimpleNamespace(open=lambda p: _Raster())
        )
        raster = tmp_path / "raster.tif"
        raster.write_bytes(b"the frozen raster")
        locked = tmp_path / "egghosts_locked.csv"
        eh.write_locked(
            [
                eh.Period(g, d.FAMILIES[g % 3], None, None, None, None, row=g, basis="planted")
                for g in range(1, 71)
            ],
            locked,
        )
        first, second = codings_of(KAPPA_THREE_FIFTHS[36])
        main_coding = {e: ec.CATEGORIES[k % 3] for k, e in enumerate(_MAIN)}
        sheets = {"first": tmp_path / "first.csv", "second": tmp_path / "second.csv"}
        for name, coding in (("first", first), ("second", second)):
            self.sheet(sheets[name], coding | main_coding)
        return {
            "tmp": tmp_path,
            "registry": registry,
            "raster": raster,
            "egghosts": locked,
            "sheets": sheets,
            "monkeypatch": monkeypatch,
        }

    @staticmethod
    def sheet(path: Path, coding: dict[int, str]) -> None:
        rows = "".join(f"{e},{c}\n" for e, c in sorted(coding.items()))
        path.write_text("event_id,category\n" + rows, encoding="utf-8")

    @staticmethod
    def build(real: dict[str, Any], sizes: dict[str, int] | None = _SIZES) -> dict[str, Any]:
        """The central plan, as the harness's ``plan`` step builds it at the lock's seed."""
        import argparse

        plan: dict[str, Any] = cal.build_plan(
            argparse.Namespace(
                registry=real["registry"],
                egghosts=real["egghosts"],
                raster=real["raster"],
                network_size="" if sizes is None else json.dumps(sizes),
                null_replicates=250,
                power_replicates=400,
                block=10,
                seed=d.lock_seed("central"),
                background_cell=0.01,
                background_outage=0.02,
            )
        )
        built: dict[str, Any] = json.loads(json.dumps(plan))
        return built

    @staticmethod
    def manifest(real: dict[str, Any], **frozen: str | None) -> None:
        """The auxiliary manifest freezing the files as they stand, or ``frozen`` in their place."""
        from gcpsig.controls.runners import e_calibration as ecal

        def sha(path: Path) -> str:
            return hashlib.sha256(path.read_bytes()).hexdigest()

        held: dict[str, str | None] = {
            "egghosts": sha(real["egghosts"]),
            "raster": sha(real["raster"]),
            "event_category": None,
            "event_category_first": sha(real["sheets"]["first"]),
            "event_category_second": sha(real["sheets"]["second"]),
        } | frozen
        path = real["tmp"] / "auxiliary_manifest.yaml"
        path.write_text(
            "".join(f"{k}: {'null' if v is None else v}\n" for k, v in held.items()), "utf-8"
        )
        real["monkeypatch"].setattr(ecal, "AUXILIARY_MANIFEST", path)

    @staticmethod
    def plan(real: dict[str, Any], central: dict[str, Any]) -> int:
        """``main``'s ``plan --real`` on ``central`` and the fixture's other inputs."""
        inputs = _plan_inputs(real["tmp"], central)
        status: int = d.main(
            [
                "plan", "--real",
                "--event-set-verdict", str(inputs["event_set"]),
                "--period-floors-verdict", str(inputs["floors"]),
                "--mask-family-verdict", str(inputs["validation"]),
                "--central-plan", str(inputs["central"]),
                "--calendar", str(inputs["calendar"]),
                "--first-rater", str(real["sheets"]["first"]),
                "--second-rater", str(real["sheets"]["second"]),
                "--registry", str(real["registry"]),
                "--out", str(real["tmp"] / "lock"),
            ]
        )  # fmt: skip
        return status

    def refused(self, real: dict[str, Any], central: dict[str, Any]) -> bool:
        return self.plan(real, central) == 1 and not (real["tmp"] / "lock" / d.LOCK_FILE).exists()

    def test_the_control_locks_and_records_each_input(self, real: dict[str, Any]) -> None:
        self.manifest(real)
        central = self.build(real)
        geometries = {g["name"]: g for g in central["geometries"]}
        # The control thins: 70 eggs a year, 65 kept, in each main-set event.
        assert {len(e["eggs"]) for e in geometries["main_upper"]["events"]} == {70}
        assert {len(e["eggs"]) for e in geometries[d.GATE_GEOMETRY]["events"]} == {65}
        assert self.plan(real, central) == 0
        lock = json.loads((real["tmp"] / "lock" / d.LOCK_FILE).read_text("utf-8"))

        def named(path: Path) -> dict[str, str]:
            return {
                "path": str(path.resolve()),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }

        assert lock["registry"] == named(real["registry"])
        assert lock["raster"] == named(real["raster"])
        assert lock["coding_sheets"] == {
            "event_category_first": named(real["sheets"]["first"]),
            "event_category_second": named(real["sheets"]["second"]),
        }
        # I4: the tuning κ is 3/5 exactly, which the float formula read as 0.5999999999999999;
        # the lock holds it as the fraction decide compares, and §10 keeps §6.9.3 at it.
        assert (lock["kappa"], lock["kappa_exact"]) == (0.6, "3/5")
        assert bl.lock_kappa(lock) == Fraction(3, 5)
        # Each main-set event's category is the one both raters gave it (I3).
        main_coding = {e: ec.CATEGORIES[k % 3] for k, e in enumerate(_MAIN)}
        for g in lock["plan"]["geometries"]:
            if g["name"] != "tuning":
                assert {e["event_id"]: e["category"] for e in g["events"]} == main_coding

    @pytest.mark.parametrize(
        "case",
        [
            "unthinned",
            "a year left out",
            "thinned to 500",
            "thinned to 65 as text",
            "an event left out",
            "an event moved",
            "thinned rosters redrawn",
            "no registry named",
            "another registry",
        ],
    )
    def test_a_plan_that_is_not_section_9_4_s_gate_geometry_is_refused(
        self, real: dict[str, Any], case: str
    ) -> None:
        """K3: each plan here held every egg in a real lock's gate geometry, or dropped one of
        the registry's main-set events, and was locked until 2026-12-09."""
        self.manifest(real)
        central = self.build(real, {"unthinned": None, "a year left out": {"2005": 65},
                                    "thinned to 500": {"2005": 500, "2006": 500}}.get(case, _SIZES))  # fmt: skip
        g = {x["name"]: x for x in central["geometries"]}
        if case == "thinned to 65 as text":
            central["network_size"] = {"2005": "65", "2006": 65}
        elif case == "an event left out":
            for name in ("main_upper", d.GATE_GEOMETRY):
                g[name]["events"] = g[name]["events"][1:]
        elif case == "an event moved":
            for name in ("main_upper", d.GATE_GEOMETRY):
                g[name]["events"][0]["t_start"] = "2005-02-02T00:00:00+00:00"
        elif case == "thinned rosters redrawn":
            # The unthinned rosters filed as the thinned geometry, sizes as §9.4's.
            g[d.GATE_GEOMETRY]["events"] = json.loads(json.dumps(g["main_upper"]["events"]))
        elif case == "no registry named":
            del central["registry"]
        elif case == "another registry":
            central["registry"]["sha256"] = "0" * 64
        assert self.refused(real, central)

    @pytest.mark.parametrize("eggs", [4, 5])
    def test_a_window_of_fewer_than_five_eggs_is_refused(
        self, real: dict[str, Any], eggs: int
    ) -> None:
        """Amendment 2026-12-09, fifth entry: "A real plan with a central event window of fewer than
        five eggs is refused, so a change to criterion 5 or to the geometry cannot leave the range
        stale." One event's window in both geometries holds ``eggs`` of the eggs its year keeps, so
        the thinning draw and every other check stand; at five it locks."""
        self.manifest(real)
        central = self.build(real)
        g = {x["name"]: x for x in central["geometries"]}
        keep = set(g[d.GATE_GEOMETRY]["events"][0]["eggs"][:eggs])
        for name in ("main_upper", d.GATE_GEOMETRY):
            event = g[name]["events"][0]
            held = [egg in keep for egg in event["eggs"]]
            for field in ("eggs", "families", "units"):
                event[field] = [v for v, k in zip(event[field], held, strict=True) if k]
        assert {len(g[n]["events"][0]["eggs"]) for n in ("main_upper", d.GATE_GEOMETRY)} == {eggs}
        if eggs < cal.COVERAGE_MIN_EGGS:
            assert self.refused(real, central)
        else:
            assert self.plan(real, central) == 0

    @pytest.mark.parametrize(
        "case", ["moved since the plan", "not frozen", "the plan read other bytes", "none named"]
    )
    def test_a_raster_that_is_not_the_frozen_one_the_plan_read_is_refused(
        self, real: dict[str, Any], case: str
    ) -> None:
        """K5: the plan's population raster, which §6.9.2's regressor was read from."""
        central = self.build(real)
        if case == "moved since the plan":
            self.manifest(real)
            real["raster"].write_bytes(b"another raster")
        elif case == "not frozen":
            self.manifest(real, raster=None)
        elif case == "the plan read other bytes":
            self.manifest(real)
            central["raster"]["sha256"] = "0" * 64
        else:
            self.manifest(real)
            del central["raster"]
        assert self.refused(real, central)

    @pytest.mark.parametrize(
        "case", ["first edited after freezing", "second not frozen", "first frozen as another's"]
    )
    def test_sheets_that_are_not_the_frozen_ones_are_refused(
        self, real: dict[str, Any], case: str
    ) -> None:
        """K1: the raters' sheets, from which κ and every category are read."""
        central = self.build(real)
        if case == "first edited after freezing":
            self.manifest(real)
            text = real["sheets"]["first"].read_text("utf-8")
            real["sheets"]["first"].write_text(text.replace(",", ", ", 1), "utf-8")
        elif case == "second not frozen":
            self.manifest(real, event_category_second=None)
        else:
            sha = hashlib.sha256(real["sheets"]["second"].read_bytes()).hexdigest()
            self.manifest(real, event_category_first=sha)
        assert self.refused(real, central)

    @pytest.mark.parametrize("left_out", ["the main stage", "one main-set event"])
    def test_frozen_sheets_that_leave_out_an_event_the_lock_reads_are_refused(
        self, real: dict[str, Any], left_out: str
    ) -> None:
        """I3: sheets holding the tuning stage alone, frozen as they stand (so §11's check passes
        and the refusal is the coding's), were locked with every main-set event calibrated as
        ``unclassifiable`` until 2026-12-09."""
        from gcpsig.alternatives import event_category as ec_

        drop = set(_MAIN) if left_out == "the main stage" else {min(_MAIN)}
        for path in real["sheets"].values():
            coding = ec_.read_coding_sheet(path)
            self.sheet(path, {e: c for e, c in coding.items() if e not in drop})
        self.manifest(real)
        assert self.refused(real, self.build(real))
