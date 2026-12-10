"""Tests for ``scripts/study1_genuineness_validation_period.py`` and its job file.

The replicate itself (:func:`~gcpsig.controls.runners.genuineness_validation_period.run_replicate`)
is tested in ``test_genuineness_validation_period.py``; here it is replaced at the call site by the
planted records of ``period_arm_records``, so the driver's steps run the real task table, 3,800
tasks at 200 and 1,900 a half, to a verdict. The events are a small set with #223's shape, planted
as the registry the lock-in steps read (``period_registry``) and as the calendar the dated pilot's
steps read, and read by the real geometry (:func:`~gcpsig.controls.runners.period_floors.
registry_read_once_tiles`; the pilot's :func:`~gcpsig.controls.runners.period_floors.
read_once_tiles`), which leaves #223.
Oracles: the amendment's counts, typed here; the gate's audit of the verdict written
(:func:`~gcpsig.controls.runners.genuineness_validation_period.period_validation_verdict_failures`);
and for the job, the arguments a stand-in interpreter is given.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

import pandas as pd
import pytest

from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.config import RNG_SEED
from gcpsig.controls.runners import genuineness_validation_period as gv
from gcpsig.controls.runners import period_floors as pf
from gcpsig.controls.runners._verdict import VERDICT_SCHEMA_VERSION, read_verdict_envelope
from gcpsig.controls.runners.event_set_calibration import CONTROL_ID as EVENT_SET_CONTROL_ID
from tests._system_path import SYSTEM_PATH
from tests.controls.runners import floors_records
from tests.controls.runners import period_arm_records as par
from tests.controls.runners.period_registry import plant, registry_of

_ROOT = Path(__file__).resolve().parents[3]
_SCRIPT = _ROOT / "scripts" / "study1_genuineness_validation_period.py"
_JOB = _ROOT / "scripts" / "hpc" / "lockin" / "study1_genuineness_validation_period.pbs"
COMMIT = "a" * 40


def _load() -> ModuleType:
    sys.modules.pop("study1_genuineness_validation_period", None)
    spec = importlib.util.spec_from_file_location("study1_genuineness_validation_period", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_genuineness_validation_period"] = module
    spec.loader.exec_module(module)
    return module


def _w(event_id: int, start: Any, seconds: int) -> EventWindow:
    t = pd.Timestamp(start, tz="UTC") if isinstance(start, str) else start
    return EventWindow(event_id=event_id, start=t, end=t + pd.Timedelta(seconds=seconds))


def _calendar() -> list[EventWindow]:
    """#223's shape, two sessions on seven consecutive Saturdays, and three events it admits."""
    sessions = [
        _w(223, d + pd.Timedelta(hours=h), 3_600)
        for d in pd.date_range("2006-07-29", periods=7, freq="7D", tz="UTC")
        for h in (10, 15)
    ]
    return [
        *sessions,
        _w(1, "2010-03-01 10:00:00", 3_600),
        _w(2, "2011-05-04 09:00:00", 1_800),
        _w(3, "2012-08-01 12:00:00", 900),
    ]


#: Each replicate's hold, by half, that the planted replicate returns.
Holds = dict[str, Callable[[int], bool]]


@dataclass
class Run:
    driver: ModuleType
    out: Path
    calendar: Path
    registry: Path
    drawn: list[tuple[str, int]]
    holds: Holds

    def main(self, *argv: str) -> int:
        try:
            return int(self.driver.main(list(argv)))
        except SystemExit as stop:
            return stop.code if isinstance(stop.code, int) else 1

    def plan(self) -> dict[str, Any]:
        doc: dict[str, Any] = json.loads((self.out / "plan.json").read_text(encoding="utf-8"))
        return doc


@pytest.fixture
def run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Run:
    driver = _load()
    monkeypatch.setattr(driver, "load_main_set_calendar", lambda path: _calendar())
    monkeypatch.setattr(driver, "load_calendar", lambda path: (_calendar(), []))
    plant(monkeypatch, lambda: registry_of(_calendar()))
    monkeypatch.setattr(driver, "start_state", lambda _driver: COMMIT)
    monkeypatch.setattr(driver, "unmoved", lambda _commit, _driver: None)
    calendar = tmp_path / "calendar.json"
    calendar.write_text("a planted calendar", encoding="utf-8")
    registry = tmp_path / "registry.json"
    registry.write_text("a planted registry", encoding="utf-8")
    state = Run(
        driver=driver,
        out=tmp_path / "out",
        calendar=calendar,
        registry=registry,
        drawn=[],
        holds={"uniform": lambda r: True, "carrier": lambda r: True},
    )

    def planted(
        events: Any, years: Any, half: str, replicate: int, plan: gv.PeriodValidationPlan
    ) -> dict[str, Any]:
        state.drawn.append((half, replicate))
        return par.record(half, replicate, state.holds[half](replicate), plan=plan, years=years)

    monkeypatch.setattr(gv, "run_replicate", planted)
    return state


def _provisional(run: Run) -> None:
    assert (
        run.main("plan", "--provisional", "--registry", str(run.registry), "--out", str(run.out))
        == 0
    )


def _plant(run: Run, half: str, replicates: range, held: Callable[[int], bool]) -> None:
    """Write planted records straight to disk, as finished tasks leave them."""
    doc, sha = run.driver._plan_doc(run.out)
    plan = gv.plan_of(doc["echo"])
    _, years = run.driver._events(doc)
    folder = run.out / "records"
    folder.mkdir(parents=True, exist_ok=True)
    for r in replicates:
        record = par.record(half, r, held(r), plan=plan, years=years)
        line = {"git_commit": COMMIT, "plan_sha256": sha, "record": record}
        (folder / f"{half}_{r:04d}.json").write_text(json.dumps(line), encoding="utf-8")


def _due(run: Run, capsys: pytest.CaptureFixture[str]) -> list[int]:
    capsys.readouterr()
    assert run.main("due", "--out", str(run.out)) == 0
    tasks: list[int] = json.loads(capsys.readouterr().out)["tasks"]
    return tasks


# ------------------------------------------------------------------------------------------ the plan


class TestThePlan:
    def test_a_provisional_plan_reads_the_events_the_rule_admits(self, run: Run) -> None:
        """Oracle: #223's seven Saturdays admit no week (the floors' own oracle), so three events
        are read and #223 is left; the provisional floors are §9.2's."""
        _provisional(run)
        echo = run.plan()["echo"]
        assert echo["m_events"] == 3 and echo["left"] == {"223": pf.FEWER_THAN_FIVE_WEEKS}
        assert (echo["floor_keep"], echo["floor_flip"], echo["c_phi"], echo["n_eggs"]) == (
            4.528e-6,
            7.403e-6,
            0.5,
            30,
        )
        events, years = run.driver._events(run.plan())
        assert [e.event_id for e in events] == [1, 2, 3] and years == (2010, 2011, 2012)

    def test_a_plan_is_written_once(self, run: Run) -> None:
        _provisional(run)
        assert (
            run.main(
                "plan", "--provisional", "--registry", str(run.registry), "--out", str(run.out)
            )
            == 1
        )

    @staticmethod
    def _verdicts(run: Run, tmp_path: Path, **edit: Any) -> tuple[Path, Path]:
        floors = floors_records.passing_envelope()
        echo = floors["result"]["config_echo"]
        echo["m_events"], echo["left"] = 3, {"223": pf.FEWER_THAN_FIVE_WEEKS}
        echo["registry_sha256"] = hashlib.sha256(run.registry.read_bytes()).hexdigest()
        for key, value in edit.items():
            if key == "passed":
                floors["result"]["passed"] = value
            else:
                echo[key] = value
        event_set = {
            "schema_version": VERDICT_SCHEMA_VERSION,
            "control_id": EVENT_SET_CONTROL_ID,
            "timestamp": "2026-11-30T00:00:00+00:00",
            "git_commit": COMMIT,
            "notes": "",
            "result": {"selection": {"selected_c": 0.5}, "config_echo": {"n_eggs": 30}},
        }
        paths = (tmp_path / "floors.json", tmp_path / "event_set.json")
        for path, doc in zip(paths, (floors, event_set), strict=True):
            path.write_text(json.dumps(doc), encoding="utf-8")
        return paths

    def test_a_plan_on_the_verdicts_reads_the_floors_and_their_events(
        self, run: Run, tmp_path: Path
    ) -> None:
        floors_path, event_set_path = self._verdicts(run, tmp_path)
        argv = ["--registry", str(run.registry), "--out", str(run.out)]
        code = run.main(
            "plan",
            "--period-floors-verdict",
            str(floors_path),
            "--event-set-verdict",
            str(event_set_path),
            *argv,
        )
        assert code == 0
        floors = json.loads(floors_path.read_text())["result"]["floors"]
        echo = run.plan()["echo"]
        assert (echo["floor_keep"], echo["floor_flip"]) == (
            floors["period_keep"],
            floors["period_flip"],
        )
        assert echo["left"] == {"223": pf.FEWER_THAN_FIVE_WEEKS} and echo["m_events"] == 3

    @pytest.mark.parametrize(
        "edit",
        [
            {"c_phi": 1.0},
            {"n_eggs": 12},
            {"m_events": 4},
            {"left": {}},
            {"registry_sha256": "0" * 64},
            {"registry_sha256": None, "calendar_sha256": "0" * 64},
            {"passed": False},
        ],
        ids=[
            "another-c",
            "another-n",
            "other-events",
            "223-kept",
            "other-registry",
            "floors-on-a-calendar",
            "not-passed",
        ],
    )
    def test_a_plan_the_verdicts_do_not_agree_on_is_refused(
        self, run: Run, tmp_path: Path, edit: dict[str, Any]
    ) -> None:
        floors_path, event_set_path = self._verdicts(run, tmp_path, **edit)
        code = run.main(
            "plan",
            "--period-floors-verdict",
            str(floors_path),
            "--event-set-verdict",
            str(event_set_path),
            "--registry",
            str(run.registry),
            "--out",
            str(run.out),
        )
        assert code == 1 and not (run.out / "plan.json").exists()

    def test_a_plan_with_one_verdict_or_both_sources_is_refused(
        self, run: Run, tmp_path: Path
    ) -> None:
        floors_path, _ = self._verdicts(run, tmp_path)
        argv = ["--registry", str(run.registry), "--out", str(run.out)]
        assert run.main("plan", "--period-floors-verdict", str(floors_path), *argv) == 1
        assert (
            run.main("plan", "--provisional", "--period-floors-verdict", str(floors_path), *argv)
            == 1
        )
        assert run.main("plan", *argv) == 1

    def test_a_registry_that_no_longer_gives_the_plans_events_is_refused(
        self, run: Run, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _provisional(run)
        kept = [w for w in _calendar() if w.event_id != 223]
        plant(monkeypatch, lambda: registry_of(kept))
        with pytest.raises(ValueError):
            run.driver._events(run.plan())


# ------------------------------------------------------------------------- the real task table


class TestTheRealTaskTable:
    """The run's own table, at the registered counts: 3,800 tasks, a first stage of 400."""

    def test_nothing_recorded_the_first_stage_is_due_and_the_pilot_is_its_first_two(
        self, run: Run, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _provisional(run)
        assert _due(run, capsys) == [*range(200), *range(1900, 2100)]
        assert run.main("packs", "--out", str(run.out), "--packs", "1", "--pilot") == 0
        assert capsys.readouterr().out.split("\n")[0].split() == ["0", "1", "1900", "1901"]

    def test_the_packs_deal_every_due_task_once(
        self, run: Run, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _provisional(run)
        _plant(run, "uniform", range(2), lambda r: True)
        _plant(run, "carrier", range(2), lambda r: True)
        capsys.readouterr()
        assert run.main("packs", "--out", str(run.out), "--packs", "4") == 0
        lines = [line.split() for line in capsys.readouterr().out.strip().split("\n")]
        assert len(lines) == 4 and [len(line) for line in lines] == [99, 99, 99, 99]
        dealt = sorted(int(k) for line in lines for k in line)
        assert dealt == [*range(2, 200), *range(1902, 2100)]

    def test_a_run_writes_its_record_once_and_skips_a_recorded_task(self, run: Run) -> None:
        _provisional(run)
        assert run.main("run", "--task", "1901", "--out", str(run.out)) == 0
        line = json.loads((run.out / "records" / "carrier_0001.json").read_text())
        assert line["git_commit"] == COMMIT and line["record"]["replicate"] == 1
        assert line["plan_sha256"] == run.driver._plan_doc(run.out)[1]
        assert run.main("run", "--task", "1901", "--out", str(run.out)) == 0
        assert run.drawn == [("carrier", 1)]

    @pytest.mark.parametrize("task", [200, 1899, 2100, 3800], ids=str)
    def test_a_task_not_due_is_refused_before_it_draws(self, run: Run, task: int) -> None:
        """A second-stage task before its first stage reads between the cuts, or one off the
        table, draws nothing."""
        _provisional(run)
        assert run.main("run", "--task", str(task), "--out", str(run.out)) == 1
        assert run.drawn == []

    def test_the_whole_table_runs_on_and_composes_to_a_verdict_the_gate_reads(
        self, run: Run, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The uniform half reads 190 of its first 200, between the cuts: only its 1,700 more are
        due. Run on to 1,900 holding in 1,805, it passes; the carrier half passes at 197."""
        _provisional(run)
        uniform = par.holds_of(190, 1805)
        carrier = par.holds_of(197)
        run.holds["uniform"] = lambda r: uniform[r]
        run.holds["carrier"] = lambda r: carrier[r]
        for task in (0, 1, 1900, 1901):  # the pilot, through the run step
            assert run.main("run", "--task", str(task), "--out", str(run.out)) == 0
        _plant(run, "uniform", range(2, 200), lambda r: uniform[r])
        _plant(run, "carrier", range(2, 200), lambda r: carrier[r])
        assert _due(run, capsys) == list(range(200, 1900))
        assert run.main("compose", "--out", str(run.out)) == 1, "stage 2 is due"
        assert run.main("run", "--task", "200", "--out", str(run.out)) == 0
        _plant(run, "uniform", range(201, 1900), lambda r: uniform[r])
        assert _due(run, capsys) == []
        assert run.main("compose", "--out", str(run.out)) == 0
        envelope = read_verdict_envelope(run.out / gv.VERDICT_FILE)
        echo = envelope["result"]["config_echo"]
        context = {
            "c_phi": echo["c_phi"],
            "n_eggs": echo["n_eggs"],
            "floors": {"period_keep": echo["floor_keep"], "period_flip": echo["floor_flip"]},
            "m_events": 3,
            "registry_sha256": echo["registry_sha256"],
            "calendar_sha256": None,
            "left": {"223": pf.FEWER_THAN_FIVE_WEEKS},
        }
        assert gv.period_validation_verdict_failures(envelope, **context) == []
        halves = envelope["result"]["halves"]
        assert (halves["uniform"]["replicates"], halves["uniform"]["held"]) == (1900, 1805)
        assert (halves["carrier"]["replicates"], halves["carrier"]["held"]) == (200, 197)
        assert envelope["result"]["passed"] is True and envelope["git_commit"] == COMMIT
        assert run.main("compose", "--out", str(run.out)) == 1, "the verdict is written once"

    def test_records_of_another_commit_or_plan_are_refused(self, run: Run) -> None:
        _provisional(run)
        assert run.main("run", "--task", "0", "--out", str(run.out)) == 0
        path = run.out / "records" / "uniform_0000.json"
        line = json.loads(path.read_text())
        for key, value in (("git_commit", "b" * 40), ("plan_sha256", "0" * 64)):
            path.write_text(json.dumps({**line, key: value}))
            assert run.main("run", "--task", "1", "--out", str(run.out)) == 1
        moved = copy.deepcopy(line)
        moved["record"]["replicate"] = 7
        path.write_text(json.dumps(moved))
        assert run.main("run", "--task", "1", "--out", str(run.out)) == 1

    def test_a_tree_that_cannot_vouch_draws_nothing(
        self, run: Run, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _provisional(run)

        def refuse(_driver: Path) -> str:
            raise RuntimeError("src/ is dirty")

        monkeypatch.setattr(run.driver, "start_state", refuse)
        assert run.main("run", "--task", "0", "--out", str(run.out)) != 0
        assert run.drawn == [] and not (run.out / "records").exists()

    def test_code_that_moved_records_nothing(
        self, run: Run, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _provisional(run)

        def moved(_commit: str, _driver: Path) -> None:
            raise RuntimeError("HEAD moved")

        monkeypatch.setattr(run.driver, "unmoved", moved)
        assert run.main("run", "--task", "0", "--out", str(run.out)) == 1
        assert not list((run.out / "records").glob("*.json"))

    def test_the_status_reads_each_half(self, run: Run, capsys: pytest.CaptureFixture[str]) -> None:
        _provisional(run)
        _plant(run, "uniform", range(200), lambda r: r < 190)
        capsys.readouterr()
        assert run.main("status", "--out", str(run.out)) == 0
        status = json.loads(capsys.readouterr().out)
        assert status["uniform"] == {"recorded": 200, "first_stage_held": 190, "of": 200}
        assert status["due"] == 1700 + 200 and status["verdict"] == 0


# ------------------------------------------------------------------------------- the dated pilot


def _measure_plan(run: Run) -> None:
    argv = ("measure-plan", "--calendar", str(run.calendar), "--out", str(run.out))
    assert run.main(*argv) == 0


class TestTheDatedPilot:
    """The pre-R pilot's steps on its real task table, four tasks, with planted rows.

    Oracles: the design note of 2026-12-03 (two replicates a half, the pilot's seed, §9.2's
    provisional floors, c = 0.5 and N = 30), typed here; the verdict's audit, which the summary
    reports; and the envelope reader the gate uses (``read_verdict_envelope``).
    """

    def test_the_plan_is_at_the_pilots_seed_under_its_own_id(self, run: Run) -> None:
        _measure_plan(run)
        doc = run.plan()
        assert doc["control_id"] == gv.MEASUREMENT_ID != gv.CONTROL_ID
        echo = doc["echo"]
        assert echo["seed"] == 2026120301
        assert (echo["floor_keep"], echo["floor_flip"], echo["c_phi"], echo["n_eggs"]) == (
            4.528e-6,
            7.403e-6,
            0.5,
            30,
        )
        assert echo["m_events"] == 3 and echo["left"] == {"223": pf.FEWER_THAN_FIVE_WEEKS}
        assert echo["count"] == floors_records_count()
        argv = ("measure-plan", "--calendar", str(run.calendar), "--out", str(run.out))
        assert run.main(*argv) == 1, "a plan is written once"

    def test_the_real_task_table_runs_to_a_summary_the_gate_s_audit_reads(
        self, run: Run, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Four tasks, dealt into one pack; each recorded once with its seed, commit and cost;
        then summarised, and read back by the reader the gate uses."""
        _measure_plan(run)
        run.holds["uniform"] = lambda r: r == 0
        capsys.readouterr()
        assert run.main("measure-packs", "--out", str(run.out), "--packs", "1") == 0
        assert capsys.readouterr().out.split() == ["0", "1", "2", "3"]
        for task in range(4):
            assert run.main("measure-run", "--task", str(task), "--out", str(run.out)) == 0
        assert run.drawn == list(gv.MEASUREMENT_TASKS)
        assert run.main("measure-run", "--task", "3", "--out", str(run.out)) == 0
        assert len(run.drawn) == 4, "a recorded task is skipped"
        assert run.main("measure-packs", "--out", str(run.out), "--packs", "1") == 1
        files = sorted((run.out / "records").glob("*.json"))
        assert [f.name for f in files] == [
            "carrier_0000.json",
            "carrier_0001.json",
            "uniform_0000.json",
            "uniform_0001.json",
        ]
        for path in files:
            row = json.loads(path.read_text())
            assert set(row) == gv.MEASUREMENT_ROW_KEYS
            assert (row["seed"], row["git_commit"]) == (2026120301, COMMIT)
            cost = row["provenance"]
            assert cost["git_head"] == COMMIT and cost["workers"] == 1
            assert cost["wall_s"] >= 0.0 and cost["peak_rss_self_gb"] > 0.0
        assert run.main("measure-summary", "--out", str(run.out)) == 0
        envelope = read_verdict_envelope(run.out / gv.MEASUREMENT_FILE)
        assert envelope["control_id"] == gv.MEASUREMENT_ID
        assert envelope["control_id"] != gv.CONTROL_ID
        assert not (run.out / gv.VERDICT_FILE).exists()
        result = envelope["result"]
        assert result["seed"] == 2026120301 and result["record_failures"] == []
        assert result["held"] == {"uniform": [1, 2], "carrier": [2, 2]}
        assert [t["task"] for t in result["tasks"]] == [0, 1, 2, 3]
        assert result["cost"]["tasks"] == 4
        assert run.main("measure-summary", "--out", str(run.out)) == 1, "written once"

    def test_a_summary_is_refused_while_a_task_is_due(self, run: Run) -> None:
        _measure_plan(run)
        for task in (0, 1, 2):
            assert run.main("measure-run", "--task", str(task), "--out", str(run.out)) == 0
        assert run.main("measure-summary", "--out", str(run.out)) == 1
        assert not (run.out / gv.MEASUREMENT_FILE).exists()

    @pytest.mark.parametrize("task", [-1, 4, 1900])
    def test_a_task_off_the_pilots_table_draws_nothing(self, run: Run, task: int) -> None:
        _measure_plan(run)
        assert run.main("measure-run", "--task", str(task), "--out", str(run.out)) == 1
        assert run.drawn == []

    @pytest.mark.parametrize(
        "argv",
        [
            ("due",),
            ("packs", "--packs", "1"),
            ("run", "--task", "0"),
            ("compose",),
            ("status",),
        ],
        ids=["due", "packs", "run", "compose", "status"],
    )
    def test_the_lock_in_steps_refuse_the_pilots_directory(
        self, run: Run, argv: tuple[str, ...]
    ) -> None:
        """The pilot's plan is not the arm's: no lock-in step reads it or draws on it."""
        _measure_plan(run)
        assert run.main(*argv, "--out", str(run.out)) == 1
        assert run.drawn == [] and not (run.out / gv.VERDICT_FILE).exists()

    @pytest.mark.parametrize(
        "argv",
        [("measure-packs", "--packs", "1"), ("measure-run", "--task", "0"), ("measure-summary",)],
        ids=["packs", "run", "summary"],
    )
    def test_the_pilots_steps_refuse_a_lock_in_directory(
        self, run: Run, argv: tuple[str, ...]
    ) -> None:
        _provisional(run)
        assert run.main(*argv, "--out", str(run.out)) == 1
        assert run.drawn == [] and not (run.out / gv.MEASUREMENT_FILE).exists()

    def test_a_pilot_plan_moved_off_its_seed_is_refused(self, run: Run) -> None:
        _measure_plan(run)
        doc = run.plan()
        doc["echo"]["seed"] = RNG_SEED
        (run.out / "plan.json").write_text(json.dumps(doc), encoding="utf-8")
        assert run.main("measure-run", "--task", "0", "--out", str(run.out)) == 1
        assert run.drawn == []

    def test_a_row_of_another_commit_is_refused(self, run: Run) -> None:
        _measure_plan(run)
        assert run.main("measure-run", "--task", "0", "--out", str(run.out)) == 0
        path = run.out / "records" / "uniform_0000.json"
        row = json.loads(path.read_text())
        path.write_text(json.dumps({**row, "git_commit": "b" * 40}))
        assert run.main("measure-run", "--task", "1", "--out", str(run.out)) == 1
        assert run.drawn == [("uniform", 0)]


def floors_records_count() -> dict[str, int]:
    """The registered two-stage count, typed from amendment 2026-11-30 (third entry)."""
    return {"first": 200, "pass_at": 197, "fail_at": 181, "second": 1900, "second_pass_at": 1805}


# ------------------------------------------------------------------------------------- the job file


def _job_code() -> str:
    return "\n".join(
        line for line in _JOB.read_text(encoding="utf-8").splitlines() if not line.startswith("#")
    )


@dataclass
class PinnedJob:
    """The job at a stand-in R: a repository holding ``src/`` and the driver, ``PRECOMMIT_SHA``
    set to its commit, and an interpreter that records each call."""

    job: Path
    calls: Path
    tmp: Path

    def run(self, **env: str) -> tuple[int, list[list[str]]]:
        base = {
            "PATH": SYSTEM_PATH,
            "HOME": str(self.tmp),
            "GIT_CONFIG_NOSYSTEM": "1",
            "REPO": str(self.tmp / "repo"),
            "OUTDIR": str(self.tmp / "out"),
            "CAL_VENV": str(self.tmp / "venv"),
        }
        done = subprocess.run(
            ["bash", str(self.job)],
            env={**base, **env},
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        text = self.calls.read_text() if self.calls.exists() else ""
        return done.returncode, [
            c.strip("\n").split("\n") for c in text.split("---\n") if c.strip()
        ]


@pytest.fixture
def pinned(tmp_path: Path) -> PinnedJob:
    text = _JOB.read_text(encoding="utf-8")
    assert text.count('PRECOMMIT_SHA="set-at-R"') == 1
    return _pinned_at_a_stand_in(tmp_path, text, 'PRECOMMIT_SHA="set-at-R"')


def _pinned_at_a_stand_in(tmp_path: Path, text: str, pin: str) -> PinnedJob:
    """``text``'s job with ``pin`` replaced by a stand-in repository's commit."""
    repo = tmp_path / "repo"
    (repo / "src" / "gcpsig").mkdir(parents=True)
    (repo / "src" / "gcpsig" / "__init__.py").write_text("")
    (repo / "scripts").mkdir()
    (repo / "scripts" / "study1_genuineness_validation_period.py").write_text("# stand-in\n")
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    env = {"PATH": SYSTEM_PATH, "HOME": str(tmp_path), "GIT_CONFIG_NOSYSTEM": "1"}
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "R"]):
        subprocess.run([*git, *args], env=env, check=True, capture_output=True, timeout=60)
    sha = subprocess.run(
        [*git, "rev-parse", "HEAD"], env=env, check=True, capture_output=True, text=True
    ).stdout.strip()
    job = tmp_path / "job.pbs"
    job.write_text(text.replace(pin, f'PRECOMMIT_SHA="{sha}"'))
    calls = tmp_path / "calls"
    venv = tmp_path / "venv" / "bin"
    venv.mkdir(parents=True)
    (venv / "python").write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "-c" ]; then exit 0; fi\n'
        f"printf '%s\\n' \"$@\" >> {calls}\n"
        f"echo --- >> {calls}\n"
    )
    (venv / "python").chmod(0o755)
    return PinnedJob(job=job, calls=calls, tmp=tmp_path)


class TestTheJob:
    def test_an_unpinned_job_runs_nothing(self, tmp_path: Path) -> None:
        """``PRECOMMIT_SHA`` is set by editing the file at R; until then the job exits 3 before the
        interpreter starts. Oracle: a stand-in interpreter that records any call."""
        venv = tmp_path / "venv" / "bin"
        venv.mkdir(parents=True)
        marker = tmp_path / "python_ran"
        (venv / "python").write_text(f"#!/bin/sh\ntouch {marker}\n")
        (venv / "python").chmod(0o755)
        env = {
            "PATH": SYSTEM_PATH,
            "HOME": str(tmp_path),
            "REPO": str(tmp_path / "repo"),
            "OUTDIR": str(tmp_path / "out"),
            "CAL_VENV": str(tmp_path / "venv"),
            "STEP": "run",
            "PBS_ARRAY_INDEX": "0",
        }
        done = subprocess.run(
            ["bash", str(_JOB)], env=env, capture_output=True, text=True, check=False, timeout=60
        )
        assert done.returncode == 3, done.stderr
        assert not marker.exists()

    def test_the_job_carries_the_guards(self) -> None:
        """The lock-in jobs' pattern (``study1_period_floors.pbs``)."""
        code = _job_code()
        assert "set -euo pipefail" in code
        for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
            assert f"export {var}=1" in code
        assert 'export PYTHONPATH="$REPO/src"' in code
        assert 'PRECOMMIT_SHA="set-at-R"' in code
        assert 'git merge-base --is-ancestor "$PRECOMMIT_SHA" HEAD' in code
        assert 'git diff --quiet "$PRECOMMIT_SHA" HEAD -- src "$SCRIPT"' in code
        assert 'git diff --quiet HEAD -- src "$SCRIPT"' in code
        assert 'git status --porcelain --untracked-files=all -- src "$SCRIPT"' in code
        assert "realpath('$REPO/src') + os.sep" in code
        assert "SCRIPT=scripts/study1_genuineness_validation_period.py" in code
        assert code.index('mkdir -p "$OUTDIR/logs"') < code.index("tee ")

    def test_a_task_runs_its_replicate_under_the_memory_timer(self, pinned: PinnedJob) -> None:
        code, calls = pinned.run(STEP="run", PBS_ARRAY_INDEX="1901")
        assert code == 0 and len(calls) == 1
        assert calls[0][1:] == ["run", "--task", "1901", "--out", str(pinned.tmp / "out")]
        assert "/usr/bin/time -v" in _job_code()

    def test_the_plan_step_reads_both_verdicts_and_the_registry(self, pinned: PinnedJob) -> None:
        code, calls = pinned.run(
            STEP="plan",
            REGISTRY="reg.html",
            PERIOD_FLOORS_VERDICT="f.json",
            EVENT_SET_VERDICT="e.json",
        )
        assert code == 0
        assert calls[0][1:] == [
            "plan",
            "--period-floors-verdict",
            "f.json",
            "--event-set-verdict",
            "e.json",
            "--registry",
            "reg.html",
            "--out",
            str(pinned.tmp / "out"),
        ]

    def test_the_compose_step_reads_the_status_then_composes(self, pinned: PinnedJob) -> None:
        code, calls = pinned.run(STEP="compose")
        assert code == 0 and [c[1] for c in calls] == ["status", "compose"]
        assert calls[1][1:4] == ["compose", "--out", str(pinned.tmp / "out")]

    @pytest.mark.parametrize(
        "env",
        [
            {"STEP": "run"},
            {"STEP": "plan", "REGISTRY": "r"},
            {"STEP": "fit", "PBS_ARRAY_INDEX": "0"},
            {"PBS_ARRAY_INDEX": "0"},
        ],
        ids=["run-without-a-task", "plan-without-its-verdicts", "another-step", "no-step"],
    )
    def test_a_step_without_what_it_needs_runs_nothing(
        self, pinned: PinnedJob, env: dict[str, str]
    ) -> None:
        code, calls = pinned.run(**env)
        assert code != 0 and calls == []


# ------------------------------------------------------------------------------- the pilot's job

_PILOT_JOB = (
    _ROOT / "scripts" / "hpc" / "calibration" / "study1_genuineness_validation_period_pilot.pbs"
)
_PIN = re.compile(r'^PRECOMMIT_SHA="([0-9a-f]{7,40})"$', re.M)


def _pilot_code() -> str:
    return "\n".join(
        line
        for line in _PILOT_JOB.read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith("#")
    )


@pytest.fixture
def pilot(tmp_path: Path) -> PinnedJob:
    text = _PILOT_JOB.read_text(encoding="utf-8")
    (pin,) = _PIN.finditer(text)
    return _pinned_at_a_stand_in(tmp_path, text, pin.group(0))


class TestThePilotsJob:
    """``scripts/hpc/calibration/study1_genuineness_validation_period_pilot.pbs``: the pilot's
    steps, under the calibration jobs' guards, at a stand-in clone. Oracle: the arguments a
    stand-in interpreter is given, and the pinned commit's own files."""

    def test_the_job_carries_the_guards(self) -> None:
        code = _pilot_code()
        assert "set -euo pipefail" in code
        for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
            assert f"export {var}=1" in code
        assert 'export PYTHONPATH="$REPO/src"' in code
        assert 'git merge-base --is-ancestor "$PRECOMMIT_SHA" HEAD' in code
        assert 'git diff --quiet "$PRECOMMIT_SHA" HEAD -- src "$SCRIPT"' in code
        assert 'git status --porcelain --untracked-files=all -- src "$SCRIPT"' in code
        assert "SCRIPT=scripts/study1_genuineness_validation_period.py" in code
        assert code.index('mkdir -p "$OUTDIR/logs"') < code.index("tee ")

    def test_the_pin_holds_the_measurement_mode(self) -> None:
        """The pinned commit's module carries the pilot's seed and its driver the pilot's steps,
        so a clone at the pin runs this construction and nothing earlier."""
        (pin,) = _PIN.finditer(_PILOT_JOB.read_text(encoding="utf-8"))

        def at_pin(path: str) -> str:
            done = subprocess.run(
                ["git", "-C", str(_ROOT), "show", f"{pin.group(1)}:{path}"],
                capture_output=True,
                text=True,
                check=False,
            )
            if done.returncode != 0:
                pytest.skip(f"the pin {pin.group(1)} is not in this checkout's history")
            return done.stdout

        module = at_pin("src/gcpsig/controls/runners/genuineness_validation_period.py")
        assert "MEASUREMENT_SEED: Final[int] = 2026120301" in module
        driver = at_pin("scripts/study1_genuineness_validation_period.py")
        assert all(f'"{step}"' in driver for step in ("measure-plan", "measure-run"))

    def test_a_task_runs_its_pilot_replicate_under_the_memory_timer(self, pilot: PinnedJob) -> None:
        code, calls = pilot.run(STEP="run", PBS_ARRAY_INDEX="3")
        assert code == 0 and len(calls) == 1
        assert calls[0][1:] == ["measure-run", "--task", "3", "--out", str(pilot.tmp / "out")]
        assert '/usr/bin/time -v "$PY" "$SCRIPT" measure-run' in _pilot_code()

    def test_the_plan_step_plans_the_pilot_on_the_calendar(self, pilot: PinnedJob) -> None:
        code, calls = pilot.run(STEP="plan", CALENDAR="cal.json")
        assert code == 0
        assert calls == [
            [calls[0][0], "measure-plan", "--calendar", "cal.json", "--out", str(pilot.tmp / "out")]
        ]

    def test_the_summary_step_summarises(self, pilot: PinnedJob) -> None:
        code, calls = pilot.run(STEP="summary")
        assert code == 0 and len(calls) == 1
        assert calls[0][1:3] == ["measure-summary", "--out"]

    @pytest.mark.parametrize(
        "env",
        [
            {"STEP": "run"},
            {"STEP": "plan"},
            {"STEP": "compose"},
            {"PBS_ARRAY_INDEX": "0"},
        ],
        ids=["run-without-a-task", "plan-without-a-calendar", "a-lock-in-step", "no-step"],
    )
    def test_a_step_without_what_it_needs_runs_nothing(
        self, pilot: PinnedJob, env: dict[str, str]
    ) -> None:
        code, calls = pilot.run(**env)
        assert code != 0 and calls == []

    def test_a_clone_whose_src_moved_runs_nothing(self, pilot: PinnedJob) -> None:
        (pilot.tmp / "repo" / "src" / "gcpsig" / "shadow.py").write_text("")
        code, calls = pilot.run(STEP="run", PBS_ARRAY_INDEX="0")
        assert code == 3 and calls == []


class TestTheReadOnceGeometry:
    def test_the_plan_reads_the_floors_read_once_tiles(
        self, run: Run, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Amendment 2026-12-09, seventh entry (draft [D-7], point 7): §6.8.6's period arm is sized
        on the read-once geometry, as the floors are. Event 4, 10:00 for half an hour on event 1's
        day, holds two of event 1's tiles in all six schedules (event 1, 10:00 for an hour, takes
        weeks (−1, 1, −2, 2, −3), and so does event 4, by hand), so it leaves; the other events read
        as before."""
        calendar = [*_calendar(), _w(4, "2010-03-01 10:00:00", 1_800)]
        plant(monkeypatch, lambda: registry_of(calendar))
        _provisional(run)
        echo = run.plan()["echo"]
        assert echo["m_events"] == 3
        assert echo["left"] == {"223": pf.FEWER_THAN_FIVE_WEEKS, "4": pf.TILES_READ_ONCE}
        events, years = run.driver._events(run.plan())
        assert [(e.event_id, len(e.starts)) for e in events] == [(1, 4), (2, 2), (3, 1)]
        assert years == (2010, 2011, 2012)
