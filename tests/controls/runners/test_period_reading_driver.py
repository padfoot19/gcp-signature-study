"""Tests for ``scripts/study1_period_reading.py`` and its job file.

The replicate itself (:func:`~gcpsig.controls.runners.period_reading.run_replicate`) is tested in
``test_period_reading.py``; here it is replaced at the call site by the planted records of
``reading_records``, so the driver's steps run the real task table, 3,200 tasks at four points of
800, to a verdict. The events are a small set with #223's shape, planted as the registry the
lock-in steps read (``period_registry``) and as the calendar the dated pilot's steps read, and read
by the real geometry (:func:`~gcpsig.controls.runners.period_reading.registry_event_layouts`; the
pilot's :func:`~gcpsig.controls.runners.period_reading.event_layouts`), which leaves #223. Oracles: the
amendment's counts, typed here; the gate's audit of the verdict written
(:func:`~gcpsig.controls.runners.period_reading.period_reading_verdict_failures`); and for the job,
the arguments a stand-in interpreter is given.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

import pandas as pd
import pytest

from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.config import RNG_SEED
from gcpsig.controls.runners import period_reading as reading
from gcpsig.controls.runners._verdict import VERDICT_SCHEMA_VERSION, read_verdict_envelope
from gcpsig.controls.runners.event_set_calibration import CONTROL_ID as EVENT_SET_CONTROL_ID
from tests._system_path import SYSTEM_PATH
from tests.controls.runners import reading_records
from tests.controls.runners.period_registry import plant, registry_of

_ROOT = Path(__file__).resolve().parents[3]
_SCRIPT = _ROOT / "scripts" / "study1_period_reading.py"
_JOB = _ROOT / "scripts" / "hpc" / "lockin" / "study1_period_reading.pbs"
COMMIT = "a" * 40


def _load() -> ModuleType:
    sys.modules.pop("study1_period_reading", None)
    spec = importlib.util.spec_from_file_location("study1_period_reading", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_period_reading"] = module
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


@dataclass
class Run:
    driver: ModuleType
    out: Path
    calendar: Path
    registry: Path
    drawn: list[tuple[str, int]]

    def main(self, *argv: str) -> int:
        try:
            return int(self.driver.main(list(argv)))
        except SystemExit as stop:
            return stop.code if isinstance(stop.code, int) else 1

    def plan(self) -> dict[str, Any]:
        doc: dict[str, Any] = json.loads((self.out / "plan.json").read_text(encoding="utf-8"))
        return doc


def _planted(name: str, replicate: int) -> dict[str, Any]:
    index = [p.name for p in reading.POINTS].index(name)
    return reading_records.record(name, replicate, *reading_records.pattern(index, replicate))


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
    state = Run(driver=driver, out=tmp_path / "out", calendar=calendar, registry=registry, drawn=[])

    def planted(
        layouts: Any, name: str, replicate: int, plan: reading.ReadingPlan
    ) -> dict[str, Any]:
        assert len(layouts) == plan.m_events
        state.drawn.append((name, replicate))
        return _planted(name, replicate)

    monkeypatch.setattr(reading, "run_replicate", planted)
    return state


def _provisional(run: Run) -> None:
    argv = ("plan", "--provisional", "--registry", str(run.registry), "--out", str(run.out))
    assert run.main(*argv) == 0


def _event_set(tmp_path: Path, **result: Any) -> Path:
    path = tmp_path / "event_set.json"
    body = {
        "selection": {"selected_c": 1.0},
        "config_echo": {"n_eggs": 30, "m_events": 4},
        "rho_star_final": 3.9e-4,
        **result,
    }
    envelope = {
        "schema_version": VERDICT_SCHEMA_VERSION,
        "control_id": EVENT_SET_CONTROL_ID,
        "timestamp": "2026-11-30T00:00:00+00:00",
        "git_commit": "b" * 40,
        "notes": "",
        "result": body,
    }
    path.write_text(json.dumps(envelope), encoding="utf-8")
    return path


def _plant(run: Run, names: tuple[str, ...], replicates: range) -> None:
    """Write planted records straight to disk, as finished tasks leave them."""
    _doc, sha = run.driver._plan_doc(run.out)
    folder = run.out / "records"
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        for r in replicates:
            line = {"git_commit": COMMIT, "plan_sha256": sha, "record": _planted(name, r)}
            (folder / f"{name}_{r:04d}.json").write_text(json.dumps(line), encoding="utf-8")


class TestThePlan:
    def test_a_provisional_plan_reads_the_events_the_rule_admits(self, run: Run) -> None:
        _provisional(run)
        echo = run.plan()["echo"]
        assert (echo["c_phi"], echo["n_eggs"], echo["rho_star"]) == (0.5, 30, 4.11e-4)
        assert (echo["m_events"], echo["period_events"]) == (4, 3)
        assert echo["left"] == {"223": "fewer_than_five_weeks"}
        assert echo["registry_sha256"] == hashlib.sha256(run.registry.read_bytes()).hexdigest()
        assert echo["calendar_sha256"] is None
        assert echo["n_replicates"] == 800

    def test_a_plan_is_written_once(self, run: Run) -> None:
        _provisional(run)
        argv = ("plan", "--provisional", "--registry", str(run.registry), "--out", str(run.out))
        assert run.main(*argv) == 1

    def test_a_plan_on_the_verdict_reads_its_c_n_rho_star_and_m(
        self, run: Run, tmp_path: Path
    ) -> None:
        verdict = _event_set(tmp_path)
        argv = ("--event-set-verdict", str(verdict), "--registry", str(run.registry))
        assert run.main("plan", *argv, "--out", str(run.out)) == 0
        echo = run.plan()["echo"]
        assert (echo["c_phi"], echo["n_eggs"], echo["rho_star"], echo["m_events"]) == (
            1.0,
            30,
            3.9e-4,
            4,
        )

    @pytest.mark.parametrize(
        "result",
        [
            {"config_echo": {"n_eggs": 30, "m_events": 465}},
            {"rho_star_final": None},
            {"selection": None},
        ],
        ids=["another-m", "no-rho-star", "no-selection"],
    )
    def test_a_verdict_the_run_cannot_read_at_is_refused(
        self, run: Run, tmp_path: Path, result: dict[str, Any]
    ) -> None:
        verdict = _event_set(tmp_path, **result)
        argv = ("--event-set-verdict", str(verdict), "--registry", str(run.registry))
        assert run.main("plan", *argv, "--out", str(run.out)) == 1
        assert not (run.out / "plan.json").exists()

    def test_another_verdict_is_refused(self, run: Run, tmp_path: Path) -> None:
        verdict = _event_set(tmp_path)
        doc = json.loads(verdict.read_text())
        doc["control_id"] = "§9.2 (period floors)"
        verdict.write_text(json.dumps(doc))
        argv = ("--event-set-verdict", str(verdict), "--registry", str(run.registry))
        assert run.main("plan", *argv, "--out", str(run.out)) == 1

    def test_a_plan_with_both_sources_or_none_is_refused(self, run: Run, tmp_path: Path) -> None:
        verdict = str(_event_set(tmp_path))
        both = ("--provisional", "--event-set-verdict", verdict)
        assert run.main("plan", *both, "--registry", str(run.registry), "--out", str(run.out)) == 1
        assert run.main("plan", "--registry", str(run.registry), "--out", str(run.out)) == 1

    def test_a_registry_that_no_longer_gives_the_plans_events_is_refused(
        self, run: Run, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _provisional(run)
        later = [*_calendar(), _w(4, "2013-01-01 00:00:00", 1_800)]
        plant(monkeypatch, lambda: registry_of(later))
        assert run.main("run", "--task", "0", "--out", str(run.out)) == 1
        assert run.drawn == []


class TestTheTable:
    def test_nothing_recorded_every_task_is_due_and_the_pilot_is_two_a_point(
        self, run: Run, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _provisional(run)
        capsys.readouterr()
        assert run.main("due", "--out", str(run.out)) == 0
        assert json.loads(capsys.readouterr().out)["due"] == 3_200
        assert run.main("packs", "--out", str(run.out), "--packs", "1", "--pilot") == 0
        pilot = [int(k) for k in capsys.readouterr().out.split()]
        assert pilot == [0, 1, 800, 801, 1_600, 1_601, 2_400, 2_401]

    def test_the_packs_deal_every_due_task_once(
        self, run: Run, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _provisional(run)
        capsys.readouterr()
        _plant(run, ("window_xi0",), range(800))
        assert run.main("packs", "--out", str(run.out), "--packs", "4") == 0
        lines = capsys.readouterr().out.strip().split("\n")
        assert len(lines) == 4
        dealt = sorted(int(k) for line in lines for k in line.split())
        assert dealt == list(range(800, 3_200))

    def test_a_run_writes_its_record_once_and_skips_a_recorded_task(self, run: Run) -> None:
        _provisional(run)
        assert run.main("run", "--task", "2401", "--out", str(run.out)) == 0
        assert run.drawn == [("field_xi0", 1)]
        record = json.loads((run.out / "records" / "field_xi0_0001.json").read_text())
        assert record["git_commit"] == COMMIT and record["record"] == _planted("field_xi0", 1)
        assert run.main("run", "--task", "2401", "--out", str(run.out)) == 0
        assert run.drawn == [("field_xi0", 1)]

    @pytest.mark.parametrize("task", [3_200, -1])
    def test_a_task_off_the_table_is_refused_before_it_draws(self, run: Run, task: int) -> None:
        _provisional(run)
        assert run.main("run", "--task", str(task), "--out", str(run.out)) == 1
        assert run.drawn == []

    def test_the_whole_table_composes_to_a_verdict_the_gate_reads(self, run: Run) -> None:
        """The run's own table: three points planted on disk, the fourth drawn through the run step
        save two, then those two through the run step too, and the verdict composed and read back."""
        _provisional(run)
        names = ("window_xi0", "window_rho_star", "window_rho_w")
        _plant(run, names, range(800))
        _plant(run, ("field_xi0",), range(798))
        assert run.main("compose", "--out", str(run.out)) == 1
        for task in (3_198, 3_199):
            assert run.main("run", "--task", str(task), "--out", str(run.out)) == 0
        assert run.drawn == [("field_xi0", 798), ("field_xi0", 799)]
        assert run.main("compose", "--out", str(run.out)) == 0
        envelope = read_verdict_envelope(run.out / reading.VERDICT_FILE)
        plan = reading.plan_of(run.plan()["echo"])
        cross: dict[str, Any] = {
            "c_phi": plan.c_phi,
            "n_eggs": plan.n_eggs,
            "rho_star": plan.rho_star,
            "m_events": plan.m_events,
            "period_events": plan.period_events,
            "registry_sha256": plan.registry_sha256,
            "calendar_sha256": plan.calendar_sha256,
            "left": plan.left,
        }
        assert reading.period_reading_verdict_failures(envelope, **cross) == []
        points = envelope["result"]["points"]
        for name, rows in envelope["result"]["records"].items():
            assert points[name]["replicates"] == 800
            assert points[name]["decision_rejections"] == reading_records.rejections_by_hand(rows)
        assert run.main("compose", "--out", str(run.out)) == 1  # written once

    def test_records_of_another_commit_or_plan_are_refused(self, run: Run) -> None:
        _provisional(run)
        _plant(run, ("window_xi0",), range(1))
        path = run.out / "records" / "window_xi0_0000.json"
        doc = json.loads(path.read_text())
        path.write_text(json.dumps({**doc, "git_commit": "c" * 40}))
        assert run.main("due", "--out", str(run.out)) == 1
        path.write_text(json.dumps({**doc, "plan_sha256": "0" * 64}))
        assert run.main("due", "--out", str(run.out)) == 1

    def test_the_status_reads_each_point(
        self, run: Run, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _provisional(run)
        capsys.readouterr()
        _plant(run, ("window_rho_w",), range(5))
        assert run.main("status", "--out", str(run.out)) == 0
        status = json.loads(capsys.readouterr().out)
        assert status["window_rho_w"] == 5 and status["due"] == 3_195 and status["verdict"] == 0


# ------------------------------------------------------------------------------- the dated pilot


def _measure_plan(run: Run) -> None:
    argv = ("measure-plan", "--calendar", str(run.calendar), "--out", str(run.out))
    assert run.main(*argv) == 0


class TestTheDatedPilot:
    """The pre-R pilot's steps on its real task table, eight tasks, with planted rows.

    Oracles: the design note of 2026-12-03 (two replicates a point, the pilot's seed, c = 0.5,
    N = 30 and the recorded ρ* = 4.11e-4), typed here; §5.3 items 5 and 6 by hand
    (``reading_records``) for the counts; and the envelope reader the gate uses.
    """

    def test_the_plan_is_at_the_pilots_seed_under_its_own_id(self, run: Run) -> None:
        _measure_plan(run)
        doc = run.plan()
        assert doc["control_id"] == reading.MEASUREMENT_ID != reading.CONTROL_ID
        echo = doc["echo"]
        assert echo["seed"] == 2026120302
        assert (echo["c_phi"], echo["n_eggs"], echo["rho_star"]) == (0.5, 30, 4.11e-4)
        assert (echo["m_events"], echo["period_events"], echo["n_replicates"]) == (4, 3, 800)
        argv = ("measure-plan", "--calendar", str(run.calendar), "--out", str(run.out))
        assert run.main(*argv) == 1, "a plan is written once"

    def test_the_real_task_table_runs_to_a_summary_the_verdict_s_audit_reads(
        self, run: Run, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Eight tasks, dealt into one pack; each recorded once with its seed, commit and cost;
        then summarised, and read back by the reader the gate uses."""
        _measure_plan(run)
        capsys.readouterr()
        assert run.main("measure-packs", "--out", str(run.out), "--packs", "1") == 0
        assert capsys.readouterr().out.split() == [str(k) for k in range(8)]
        for task in range(8):
            assert run.main("measure-run", "--task", str(task), "--out", str(run.out)) == 0
        assert run.drawn == list(reading.MEASUREMENT_TASKS)
        assert run.main("measure-run", "--task", "7", "--out", str(run.out)) == 0
        assert len(run.drawn) == 8, "a recorded task is skipped"
        assert run.main("measure-packs", "--out", str(run.out), "--packs", "1") == 1
        files = sorted((run.out / "records").glob("*.json"))
        assert len(files) == 8
        for path in files:
            row = json.loads(path.read_text())
            assert set(row) == reading.MEASUREMENT_ROW_KEYS
            assert (row["seed"], row["git_commit"]) == (2026120302, COMMIT)
            cost = row["provenance"]
            assert cost["git_head"] == COMMIT and cost["workers"] == 1
            assert cost["wall_s"] >= 0.0 and cost["peak_rss_self_gb"] > 0.0
        assert run.main("measure-summary", "--out", str(run.out)) == 0
        envelope = read_verdict_envelope(run.out / reading.MEASUREMENT_FILE)
        assert envelope["control_id"] == reading.MEASUREMENT_ID != reading.CONTROL_ID
        assert not (run.out / reading.VERDICT_FILE).exists()
        result = envelope["result"]
        assert result["seed"] == 2026120302 and result["record_failures"] == []
        assert [t["task"] for t in result["tasks"]] == list(range(8))
        for name, counts in result["counts"].items():
            rows = [_planted(name, r) for r in (0, 1)]
            assert counts["decision_rejections"] == reading_records.rejections_by_hand(rows)
        assert run.main("measure-summary", "--out", str(run.out)) == 1, "written once"

    def test_a_summary_is_refused_while_a_task_is_due(self, run: Run) -> None:
        _measure_plan(run)
        for task in range(7):
            assert run.main("measure-run", "--task", str(task), "--out", str(run.out)) == 0
        assert run.main("measure-summary", "--out", str(run.out)) == 1
        assert not (run.out / reading.MEASUREMENT_FILE).exists()

    @pytest.mark.parametrize("task", [-1, 8, 800])
    def test_a_task_off_the_pilots_table_draws_nothing(self, run: Run, task: int) -> None:
        _measure_plan(run)
        assert run.main("measure-run", "--task", str(task), "--out", str(run.out)) == 1
        assert run.drawn == []

    @pytest.mark.parametrize(
        "argv",
        [("due",), ("packs", "--packs", "1"), ("run", "--task", "0"), ("compose",), ("status",)],
        ids=["due", "packs", "run", "compose", "status"],
    )
    def test_the_lock_in_steps_refuse_the_pilots_directory(
        self, run: Run, argv: tuple[str, ...]
    ) -> None:
        _measure_plan(run)
        assert run.main(*argv, "--out", str(run.out)) == 1
        assert run.drawn == [] and not (run.out / reading.VERDICT_FILE).exists()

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
        assert run.drawn == [] and not (run.out / reading.MEASUREMENT_FILE).exists()

    def test_a_pilot_plan_moved_off_its_seed_is_refused(self, run: Run) -> None:
        _measure_plan(run)
        doc = run.plan()
        doc["echo"]["seed"] = RNG_SEED
        (run.out / "plan.json").write_text(json.dumps(doc), encoding="utf-8")
        assert run.main("measure-run", "--task", "0", "--out", str(run.out)) == 1
        assert run.drawn == []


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
    (repo / "scripts" / "study1_period_reading.py").write_text("# stand-in\n")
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
        """The lock-in jobs' pattern (``study1_genuineness_validation_period.pbs``)."""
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
        assert "SCRIPT=scripts/study1_period_reading.py" in code
        assert code.index('mkdir -p "$OUTDIR/logs"') < code.index("tee ")

    def test_the_header_packs_on_the_parallel_queue_within_the_caps(self) -> None:
        """Atlas's parallel queue: at least 12 cores a job, at most 96 cores and 4 running jobs a
        user (the 2026-10-30 caps). The header's pilot is one 12-core pack and its run four of 24."""
        text = _JOB.read_text(encoding="utf-8")
        assert "qsub -q parallel -l select=1:ncpus=12:mem=40gb" in text
        assert "qsub -J 0-3 -q parallel -l select=1:ncpus=24:mem=80gb" in text
        assert "--packs 4 >" in text and "--packs 1 --pilot" in text

    def test_a_task_runs_its_replicate_under_the_memory_timer(self, pinned: PinnedJob) -> None:
        code, calls = pinned.run(STEP="run", PBS_ARRAY_INDEX="2401")
        assert code == 0 and len(calls) == 1
        assert calls[0][1:] == ["run", "--task", "2401", "--out", str(pinned.tmp / "out")]
        assert "/usr/bin/time -v" in _job_code()

    def test_the_plan_step_reads_the_verdict_and_the_registry(self, pinned: PinnedJob) -> None:
        code, calls = pinned.run(STEP="plan", REGISTRY="reg.html", EVENT_SET_VERDICT="e.json")
        assert code == 0
        assert calls[0][1:] == [
            "plan",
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
        ids=["run-without-a-task", "plan-without-its-verdict", "another-step", "no-step"],
    )
    def test_a_step_without_what_it_needs_runs_nothing(
        self, pinned: PinnedJob, env: dict[str, str]
    ) -> None:
        code, calls = pinned.run(**env)
        assert code != 0 and calls == []


# ------------------------------------------------------------------------------- the pilot's job

_PILOT_JOB = _ROOT / "scripts" / "hpc" / "calibration" / "study1_period_reading_pilot.pbs"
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
    """``scripts/hpc/calibration/study1_period_reading_pilot.pbs``: the pilot's steps, under the
    calibration jobs' guards, at a stand-in clone. Oracle: the arguments a stand-in interpreter is
    given, and the pinned commit's own files."""

    def test_the_job_carries_the_guards(self) -> None:
        code = _pilot_code()
        assert "set -euo pipefail" in code
        for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
            assert f"export {var}=1" in code
        assert 'export PYTHONPATH="$REPO/src"' in code
        assert 'git merge-base --is-ancestor "$PRECOMMIT_SHA" HEAD' in code
        assert 'git diff --quiet "$PRECOMMIT_SHA" HEAD -- src "$SCRIPT"' in code
        assert 'git status --porcelain --untracked-files=all -- src "$SCRIPT"' in code
        assert "SCRIPT=scripts/study1_period_reading.py" in code
        assert code.index('mkdir -p "$OUTDIR/logs"') < code.index("tee ")

    def test_the_pin_holds_the_measurement_mode(self) -> None:
        """The pinned commit's module carries the pilot's seed and its driver the pilot's steps."""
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

        module = at_pin("src/gcpsig/controls/runners/period_reading.py")
        assert "MEASUREMENT_SEED: Final[int] = 2026120302" in module
        driver = at_pin("scripts/study1_period_reading.py")
        assert all(f'"{step}"' in driver for step in ("measure-plan", "measure-run"))

    def test_a_task_runs_its_pilot_replicate_under_the_memory_timer(self, pilot: PinnedJob) -> None:
        code, calls = pilot.run(STEP="run", PBS_ARRAY_INDEX="7")
        assert code == 0 and len(calls) == 1
        assert calls[0][1:] == ["measure-run", "--task", "7", "--out", str(pilot.tmp / "out")]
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
        [{"STEP": "run"}, {"STEP": "plan"}, {"STEP": "compose"}, {"PBS_ARRAY_INDEX": "0"}],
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
    def test_the_plan_reads_the_floors_read_once_positions(
        self, run: Run, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Amendment 2026-12-09, seventh entry (draft [D-7], point 7): §6.8.7's period reading is
        sized on the read-once geometry, as the floors are. Event 4, 10:00 for half an hour on event
        1's day, holds two of event 1's tiles in all six schedules (both take weeks (−1, 1, −2, 2,
        −3), by hand), so the period rule leaves it and the central rule still reads it."""
        calendar = [*_calendar(), _w(4, "2010-03-01 10:00:00", 1_800)]
        plant(monkeypatch, lambda: registry_of(calendar))
        _provisional(run)
        echo = run.plan()["echo"]
        assert (echo["m_events"], echo["period_events"]) == (5, 3)
        assert echo["left"] == {"223": "fewer_than_five_weeks", "4": "tiles_read_once"}
        layouts, _, _ = run.driver.registry_layouts_of(run.registry)
        four = next(lay for lay in layouts if lay.event_id == 4)
        assert four.tiles is None and four.kept is None
