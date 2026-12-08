"""Tests for ``scripts/study1_level_locus_followup.py`` and its job file.

The replicates themselves are tested in ``test_level_locus_followup.py``; here they are replaced
at the driver's call site (``followup.run_task``) or planted on disk as finished tasks leave them,
so the driver's steps run the real task table, 5,000 tasks over 25 cells of 200, to a summary. The
calendar is a small one with #223's shape, read by the real
:func:`~gcpsig.controls.runners.period_floors.admitted_calendar`, which leaves #223. Oracles: the
counts of the planted pattern, worked out by hand in :func:`_planted`'s docstring; the 1009207[]
criteria, applied by hand to that pattern; and for the job, the arguments a stand-in interpreter
is given.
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
from gcpsig.controls.runners import level_locus_followup as f
from gcpsig.controls.runners._verdict import read_verdict_envelope
from tests._system_path import SYSTEM_PATH

_ROOT = Path(__file__).resolve().parents[3]
_SCRIPT = _ROOT / "scripts" / "study1_level_locus_followup.py"
_JOB = _ROOT / "scripts" / "hpc" / "calibration" / "study1_level_locus_followup.pbs"
COMMIT = "a" * 40
_PIN = re.compile(r'^PRECOMMIT_SHA="([0-9a-f]{7,40})"$', re.M)


def _load() -> ModuleType:
    sys.modules.pop("study1_level_locus_followup", None)
    spec = importlib.util.spec_from_file_location("study1_level_locus_followup", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_level_locus_followup"] = module
    spec.loader.exec_module(module)
    return module


def _w(event_id: int, start: str, seconds: int) -> EventWindow:
    t = pd.Timestamp(start, tz="UTC")
    return EventWindow(event_id=event_id, start=t, end=t + pd.Timedelta(seconds=seconds))


def _calendar() -> list[EventWindow]:
    """#223's shape, two sessions on seven consecutive Saturdays, and three events it admits."""
    sessions = [
        EventWindow(
            event_id=223,
            start=d + pd.Timedelta(hours=h),
            end=d + pd.Timedelta(hours=h, seconds=3_600),
        )
        for d in pd.date_range("2006-07-29", periods=7, freq="7D", tz="UTC")
        for h in (10, 15)
    ]
    return [
        *sessions,
        _w(1, "2010-03-01 10:00:00", 3_600),
        _w(2, "2011-05-04 09:00:00", 1_800),
        _w(3, "2012-08-01 12:00:00", 900),
    ]


def _planted(task: int) -> dict[str, Any]:
    """A record of the real shape for task ``task``, its fields a pattern in the replicate r.

    The pattern's counts in a cell of 200, worked by hand:

    - Test A's p: 0.03 at c = 0.25 where r % 4 ≠ 0 (150 reject at α = 0.05, none at 0.025); 0.01
      at c = 0.5 to 2.0 where r % 4 ≠ 0 (150 at both α); 0.01 at c = 3 where r is odd (100).
    - locus directional where r % 10 = 1: 20, every one odd, so 20 of the 150 at c = 0.5 and 20 of
      the 100 at c = 3. The total is −1 at r = 7 alone: 199 live, 20 of them directional.
    - the 2026-08-24 region is correlation where r % 3 = 0 and the persistence share 0.5 where r is
      even, so the conjunct removes r % 6 = 0: 34. Persistent (share ≥ 0.5): 100.
    - the lag reading: decaying where r % 12 = 0 (17), flat where r is even otherwise (83),
      unresolved where r is odd (100); so among the removed 17 decaying and 17 flat.
    """
    cell, r = f.task_of(task)
    record: dict[str, Any] = {
        "arm": cell.arm,
        "cell": cell.label,
        "replicate": r,
        "entropy": [f.SEED, f.ARM_CODE[cell.arm], f.label_word(cell.label), r],
        "n_event": 467,
        "n_baseline": 4_670,
        "level_share": [0.2] * 5,
        "locus": "directional" if r % 10 == 1 else "neither",
        "directional_region": r % 10 == 1,
        "retired_region": "correlation" if r % 3 == 0 else "neither",
        "reading": "decaying" if r % 12 == 0 else ("flat" if r % 2 == 0 else "unresolved"),
        "lag_excess": [0.0, 0.0, 0.0],
        "lag_se": [1.0, 1.0, 1.0],
        "lag12_corr": 0.0,
        "lag_decay_ratio": 0.5,
        "contrast": 0.1,
        "contrast_se": 1.0,
        "total": -1.0 if r == 7 else 1.0,
        "persistence_share": 0.5 if r % 2 == 0 else 0.4,
        "odd_share": 0.0,
        "correlation_region": False,
        "level_share_region": r % 3 == 0,
    }
    if cell.arm == "central":
        low = 0.01 if r % 4 else 0.5
        record["test_a_p"] = [
            0.03 if r % 4 else 0.5,
            low,
            low,
            low,
            low,
            0.01 if r % 2 else 0.5,
        ]
        record["n_up"] = 230 + r % 7 if cell.label == f.RANDOM_SIGN_LABEL else None
    else:
        record["n_tiles"] = 7
    return record


def _provenance(task: int) -> dict[str, Any]:
    central = f.task_of(task)[0].arm == "central"
    return {
        "git_head": COMMIT,
        "host": "h",
        "started": "2026-12-05T00:00:00+00:00",
        "wall_s": 100.0 if central else 3_000.0,
        "workers": 1,
        "peak_rss_self_gb": 1.5 if central else 2.0,
        "peak_rss_worker_gb": 0.0,
    }


@dataclass
class Run:
    driver: ModuleType
    out: Path
    calendar: Path
    drawn: list[int]

    def main(self, *argv: str) -> int:
        try:
            return int(self.driver.main(list(argv)))
        except SystemExit as stop:
            return stop.code if isinstance(stop.code, int) else 1

    def plan(self) -> dict[str, Any]:
        assert self.main("plan", "--calendar", str(self.calendar), "--out", str(self.out)) == 0
        doc: dict[str, Any] = json.loads((self.out / "plan.json").read_text(encoding="utf-8"))
        return doc

    def plant(self, tasks: range | list[int], **over: Any) -> None:
        """Write record files for ``tasks`` straight to disk, as finished tasks leave them."""
        _doc, sha = self.driver._plan_doc(self.out)
        folder = self.out / "records"
        folder.mkdir(parents=True, exist_ok=True)
        for k in tasks:
            row = {
                "git_commit": COMMIT,
                "plan_sha256": sha,
                "seed": f.SEED,
                "task": k,
                "provenance": _provenance(k),
                "record": _planted(k),
                **over,
            }
            (folder / self.driver.record_name(k)).write_text(json.dumps(row), encoding="utf-8")


@pytest.fixture
def run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Run:
    driver = _load()
    monkeypatch.setattr(driver, "load_main_set_calendar", lambda path: _calendar())
    monkeypatch.setattr(driver, "load_calendar", lambda path: (_calendar(), []))
    monkeypatch.setattr(driver, "start_state", lambda _driver: COMMIT)
    monkeypatch.setattr(driver, "unmoved", lambda _commit, _driver: None)
    calendar = tmp_path / "calendar.json"
    calendar.write_text("a planted calendar", encoding="utf-8")
    state = Run(driver=driver, out=tmp_path / "out", calendar=calendar, drawn=[])

    def planted(task: int, tile_counts: list[int]) -> dict[str, Any]:
        assert tile_counts == [4, 2, 1]
        state.drawn.append(task)
        return _planted(task)

    monkeypatch.setattr(f, "run_task", planted)
    return state


class TestThePlan:
    def test_the_plan_reads_the_tiles_of_the_events_the_rule_admits(self, run: Run) -> None:
        """Events 1, 2, 3 hold 3,600, 1,800 and 900 s: 4, 2 and 1 tiles; #223 is left."""
        echo = run.plan()["echo"]
        assert echo["tile_counts"] == [4, 2, 1]
        assert echo["left"] == {"223": "fewer_than_five_weeks"}
        assert echo["calendar_sha256"] == hashlib.sha256(run.calendar.read_bytes()).hexdigest()
        assert (echo["seed"], echo["n_sim"], echo["n_tasks"]) == (2026120501, 200, 5_000)

    def test_a_plan_is_written_once(self, run: Run) -> None:
        run.plan()
        assert run.main("plan", "--calendar", str(run.calendar), "--out", str(run.out)) == 1

    def test_a_plan_this_code_would_not_write_is_refused(self, run: Run) -> None:
        doc = run.plan()
        doc["echo"]["n_sim"] = 100
        (run.out / "plan.json").write_text(json.dumps(doc), encoding="utf-8")
        assert run.main("run", "--task", "0", "--out", str(run.out)) == 1
        assert run.drawn == []

    def test_a_calendar_that_moved_is_refused_before_a_draw(self, run: Run) -> None:
        run.plan()
        run.calendar.write_text("another calendar", encoding="utf-8")
        assert run.main("run", "--task", "1800", "--out", str(run.out)) == 1
        assert run.drawn == []

    def test_a_calendar_that_gives_other_tiles_is_refused_before_a_draw(
        self, run: Run, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        run.plan()
        later = [*_calendar(), _w(4, "2013-01-01 00:00:00", 1_800)]
        monkeypatch.setattr(run.driver, "load_main_set_calendar", lambda path: later)
        monkeypatch.setattr(run.driver, "load_calendar", lambda path: (later, []))
        assert run.main("run", "--task", "0", "--out", str(run.out)) == 1
        assert run.drawn == []


class TestTheTable:
    def test_the_packs_deal_every_due_task_once_and_an_arm_its_own(
        self, run: Run, capsys: pytest.CaptureFixture[str]
    ) -> None:
        run.plan()
        run.plant(range(0, 900))
        capsys.readouterr()
        assert run.main("packs", "--out", str(run.out), "--packs", "4") == 0
        lines = capsys.readouterr().out.strip().split("\n")
        assert len(lines) == 4
        assert sorted(int(k) for line in lines for k in line.split()) == list(range(900, 5_000))
        assert run.main("packs", "--out", str(run.out), "--packs", "2", "--arm", "central") == 0
        dealt = sorted(int(k) for k in capsys.readouterr().out.split())
        assert dealt == list(range(900, 1_800))
        assert run.main("packs", "--out", str(run.out), "--packs", "1", "--arm", "period") == 0
        assert [int(k) for k in capsys.readouterr().out.split()] == list(range(1_800, 5_000))

    def test_packs_refuse_when_nothing_is_due_or_none_are_asked(self, run: Run) -> None:
        run.plan()
        assert run.main("packs", "--out", str(run.out), "--packs", "0") == 1
        run.plant(range(5_000))
        assert run.main("packs", "--out", str(run.out), "--packs", "1") == 1

    def test_a_run_writes_its_record_once_and_skips_a_recorded_task(self, run: Run) -> None:
        run.plan()
        assert run.main("run", "--task", "1801", "--out", str(run.out)) == 0
        assert run.drawn == [1801]
        row = json.loads(
            (run.out / "records" / "period_mixed_push_netvar_matched_0001.json").read_text()
        )
        assert (row["git_commit"], row["seed"], row["task"]) == (COMMIT, 2026120501, 1801)
        assert row["record"] == _planted(1801)
        assert row["provenance"]["git_head"] == COMMIT
        assert run.main("run", "--task", "1801", "--out", str(run.out)) == 0
        assert run.drawn == [1801]

    @pytest.mark.parametrize("task", ["5000", "-1"])
    def test_a_task_off_the_table_is_refused_before_it_draws(self, run: Run, task: str) -> None:
        run.plan()
        assert run.main("run", "--task", task, "--out", str(run.out)) == 1
        assert run.drawn == []

    def test_a_record_that_does_not_read_is_not_written(
        self, run: Run, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        run.plan()
        monkeypatch.setattr(f, "run_task", lambda task, tiles: {**_planted(task), "locus": "up"})
        assert run.main("run", "--task", "3", "--out", str(run.out)) == 1
        assert not (run.out / "records").exists() or not any((run.out / "records").iterdir())

    @pytest.mark.parametrize(
        "over",
        [{"git_commit": "b" * 40}, {"plan_sha256": "0" * 64}, {"seed": 2026091805}],
        ids=["another-commit", "another-plan", "another-seed"],
    )
    def test_a_record_of_another_run_stops_the_next_task(
        self, run: Run, over: dict[str, Any]
    ) -> None:
        run.plan()
        run.plant([0], **over)
        assert run.main("run", "--task", "1", "--out", str(run.out)) == 1
        assert run.drawn == []

    def test_a_file_holding_another_task_s_record_is_refused(self, run: Run) -> None:
        run.plan()
        run.plant([0])
        folder = run.out / "records"
        (folder / run.driver.record_name(0)).rename(folder / run.driver.record_name(1))
        assert run.main("run", "--task", "2", "--out", str(run.out)) == 1


class TestTheSummary:
    def test_the_real_task_table_composes_to_the_pattern_s_counts(self, run: Run) -> None:
        run.plan()
        run.plant(range(5_000))
        assert run.main("summary", "--out", str(run.out), "--notes", "test") == 0
        envelope = read_verdict_envelope(run.out / f.SUMMARY_FILE)
        assert envelope["control_id"] == f.MEASUREMENT_ID
        s = envelope["result"]
        assert (s["seed"], s["n_sim"]) == (2026120501, 200)

        conditional = s["conditional_specificity"]
        assert set(conditional) == {"coherence_rho_star", "mixed_push_rho_star_equivalent"}
        for rates in conditional.values():
            assert (rates["n"], rates["n_live"]) == (200, 199)
            assert (rates["directional_live"]["k"], rates["directional_live"]["n"]) == (20, 199)
            head = rates["headline"]
            assert (head["c"], head["alpha"], head["k"], head["n"]) == (0.5, 0.05, 20, 150)
            by = {(e["c"], e["alpha"]): (e["k"], e["n"]) for e in rates["by_c"]}
            assert by[(0.25, 0.05)] == (20, 150) and by[(0.25, 0.025)] == (0, 0)
            assert by[(3.0, 0.05)] == (20, 100) and by[(3.0, 0.025)] == (20, 100)
            assert by[(2.0, 0.025)] == (20, 150)

        random_sign = s["random_sign_push"]
        assert random_sign["headline"]["k"] == 20 and random_sign["headline"]["n"] == 150
        assert (
            random_sign["n_up_quantiles"]["0"] == 230 and random_sign["n_up_quantiles"]["1"] == 236
        )

        removed = s["removed_population"]
        # The verdict writer sorts an object's keys, so the cells are compared as a set.
        assert set(removed["cells"]) == {
            "mixed_push_netvar_matched",
            "push_netvar_matched",
            "push_0.1",
            "coherence_rho_w_plus_mixed_push_equal",
            "coherence_rho_w_plus_mixed_push_double",
            "coherence_rho_w_plus_mixed_push_half",
            "mixed_push_rho_star_equivalent",
        }
        for cell in removed["cells"].values():
            assert (cell["n"], cell["n_removed"], cell["n_persistent"]) == (200, 34, 100)
            assert cell["reading_when_removed"] == {"flat": 17, "decaying": 17, "unresolved": 0}
            assert cell["region_predicates_disagree"] == 0
        pooled = removed["pooled_when_removed"]
        assert (pooled["decaying"]["k"], pooled["decaying"]["n"]) == (119, 238)
        assert (pooled["unresolved"]["k"], pooled["flat"]["k"]) == (0, 119)

        period = s["period_lag_reading"]
        assert len(period["cells"]) == 16
        for cell in period["cells"].values():
            assert cell["reading"] == {"flat": 83, "decaying": 17, "unresolved": 100}
            assert cell["n_persistent"] == 100
            assert cell["removed"]["n_removed"] == 34
            assert cell["locus"] == {"correlation": 0, "directional": 20, "neither": 180}
        # By hand, on the 1009207[] criteria: the 7 flat cells misread (17 > 2), the 5
        # resolution-gated ones short (83 < 100), the 3 decaying cells misread (83 > 2), the one
        # resolution-gated decaying cell short (17 < 100), the 4 fresh cells labelled (100 > 10).
        criteria = period["criteria_as_1009207_read_them"]
        assert criteria["would_pass"] is False and len(criteria["failures"]) == 20

        cost = s["cost"]
        assert cost["central"]["tasks"] == 1_800 and cost["period"]["tasks"] == 3_200
        assert cost["central"]["core_hours"] == pytest.approx(50.0)
        assert cost["period"]["core_hours"] == pytest.approx(3_200 * 3_000 / 3_600)
        peaks = (cost["central"]["peak_rss_self_gb"], cost["period"]["peak_rss_self_gb"])
        assert (peaks[0]["max"], peaks[1]["max"]) == (1.5, 2.0)

    def test_a_summary_is_written_once(self, run: Run) -> None:
        run.plan()
        run.plant(range(5_000))
        assert run.main("summary", "--out", str(run.out)) == 0
        assert run.main("summary", "--out", str(run.out)) == 1

    def test_an_incomplete_run_is_refused(self, run: Run) -> None:
        run.plan()
        run.plant([k for k in range(5_000) if k != 4_321])
        assert run.main("summary", "--out", str(run.out)) == 1
        assert not (run.out / f.SUMMARY_FILE).exists()

    def test_a_record_whose_seed_tree_is_not_its_task_s_is_refused(self, run: Run) -> None:
        """The file names its task; the record inside it must be that task's replicate."""
        run.plan()
        run.plant(range(5_000))
        path = run.out / "records" / run.driver.record_name(17)
        row = json.loads(path.read_text())
        row["record"] = _planted(18)
        path.write_text(json.dumps(row))
        assert run.main("summary", "--out", str(run.out)) == 1
        assert not (run.out / f.SUMMARY_FILE).exists()

    @pytest.mark.parametrize(
        "corrupt",
        [{"entropy": [2026091805, 1, 0, 17]}, {"locus": "up"}],
        ids=["another-seed-tree", "not-a-locus"],
    )
    def test_a_record_at_its_place_that_does_not_read_is_refused(
        self, run: Run, corrupt: dict[str, Any]
    ) -> None:
        """At its own index and replicate, so only the summary's audit of each record
        (``record_failures``) can refuse it: the run step's audit is not the last (mutant F20)."""
        run.plan()
        run.plant(range(5_000))
        path = run.out / "records" / run.driver.record_name(17)
        row = json.loads(path.read_text())
        row["record"] = {**row["record"], **corrupt}
        path.write_text(json.dumps(row))
        assert run.main("summary", "--out", str(run.out)) == 1
        assert not (run.out / f.SUMMARY_FILE).exists()


# ------------------------------------------------------------------------------ the job


def _code() -> str:
    return "\n".join(
        line
        for line in _JOB.read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith("#")
    )


@dataclass
class PinnedJob:
    """The job at a stand-in pin: a repository holding ``src/`` and the driver, ``PRECOMMIT_SHA``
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
    (pin,) = _PIN.finditer(text)
    repo = tmp_path / "repo"
    (repo / "src" / "gcpsig").mkdir(parents=True)
    (repo / "src" / "gcpsig" / "__init__.py").write_text("")
    (repo / "scripts").mkdir()
    (repo / "scripts" / "study1_level_locus_followup.py").write_text("# stand-in\n")
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    env = {"PATH": SYSTEM_PATH, "HOME": str(tmp_path), "GIT_CONFIG_NOSYSTEM": "1"}
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "pin"]):
        subprocess.run([*git, *args], env=env, check=True, capture_output=True, timeout=60)
    sha = subprocess.run(
        [*git, "rev-parse", "HEAD"], env=env, check=True, capture_output=True, text=True
    ).stdout.strip()
    job = tmp_path / "job.pbs"
    job.write_text(text.replace(pin.group(0), f'PRECOMMIT_SHA="{sha}"'))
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
    """The job's steps, under the calibration jobs' guards, at a stand-in clone. Oracle: the
    arguments a stand-in interpreter is given, and the pinned commit's own files."""

    def test_the_job_carries_the_guards(self) -> None:
        code = _code()
        assert "set -euo pipefail" in code
        for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
            assert f"export {var}=1" in code
        assert 'export PYTHONPATH="$REPO/src"' in code
        assert 'git merge-base --is-ancestor "$PRECOMMIT_SHA" HEAD' in code
        assert 'git diff --quiet "$PRECOMMIT_SHA" HEAD -- src "$SCRIPT"' in code
        assert 'git status --porcelain --untracked-files=all -- src "$SCRIPT"' in code
        assert "SCRIPT=scripts/study1_level_locus_followup.py" in code
        assert code.index('mkdir -p "$OUTDIR/logs"') < code.index("tee ")

    def test_the_pin_holds_the_measurement(self) -> None:
        """The pinned commit's module carries this run's seed and plan, and its driver the steps."""
        (pin,) = _PIN.finditer(_JOB.read_text(encoding="utf-8"))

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

        module = at_pin("src/gcpsig/controls/runners/level_locus_followup.py")
        assert "SEED: Final[int] = 2026120501" in module
        driver = at_pin("scripts/study1_level_locus_followup.py")
        assert all(f'"{step}"' in driver for step in ("plan", "packs", "run", "summary"))

    def test_a_task_runs_its_replicate_under_the_memory_timer(self, pinned: PinnedJob) -> None:
        code, calls = pinned.run(STEP="run", PBS_ARRAY_INDEX="4999")
        assert code == 0 and len(calls) == 1
        assert calls[0][1:] == ["run", "--task", "4999", "--out", str(pinned.tmp / "out")]
        assert '/usr/bin/time -v "$PY" "$SCRIPT" run' in _code()

    def test_the_plan_step_plans_on_the_calendar(self, pinned: PinnedJob) -> None:
        code, calls = pinned.run(STEP="plan", CALENDAR="cal.json")
        assert code == 0
        assert calls == [
            [calls[0][0], "plan", "--calendar", "cal.json", "--out", str(pinned.tmp / "out")]
        ]

    def test_the_summary_step_summarises(self, pinned: PinnedJob) -> None:
        code, calls = pinned.run(STEP="summary")
        assert code == 0 and len(calls) == 1
        assert calls[0][1:3] == ["summary", "--out"]

    @pytest.mark.parametrize(
        "env",
        [{"STEP": "run"}, {"STEP": "plan"}, {"STEP": "compose"}, {"PBS_ARRAY_INDEX": "0"}],
        ids=["run-without-a-task", "plan-without-a-calendar", "an-unknown-step", "no-step"],
    )
    def test_a_step_without_what_it_needs_runs_nothing(
        self, pinned: PinnedJob, env: dict[str, str]
    ) -> None:
        code, calls = pinned.run(**env)
        assert code != 0 and calls == []

    def test_a_clone_whose_src_moved_runs_nothing(self, pinned: PinnedJob) -> None:
        (pinned.tmp / "repo" / "src" / "gcpsig" / "shadow.py").write_text("")
        code, calls = pinned.run(STEP="run", PBS_ARRAY_INDEX="0")
        assert code == 3 and calls == []
