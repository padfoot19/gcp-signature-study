"""Tests for ``scripts/study1_period_floors.py`` — the period floors' command line, end to end.

The set itself (:func:`gcpsig.controls.runners.period_floors.run_set`) is tested in
``test_period_floors.py``; here it is replaced at the call site by planted records whose rate is a
logistic in the multiple, so the driver's own steps run the rule to its verdict quickly. Oracles:
the rule's schedule (:func:`next_runs`), and the gate's reading of the verdict written
(:func:`period_floors_verdict_failures`).
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pandas as pd
import pytest

from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.controls.runners import period_floors as pf
from gcpsig.controls.runners._verdict import read_verdict_envelope

_SCRIPT = Path(__file__).parents[3] / "scripts" / "study1_period_floors.py"
COMMIT = "a" * 40


def _driver() -> ModuleType:
    sys.modules.pop("study1_period_floors", None)
    spec = importlib.util.spec_from_file_location("study1_period_floors", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_period_floors"] = module
    spec.loader.exec_module(module)
    return module


def _calendar() -> list[EventWindow]:
    t = pd.Timestamp("2010-03-01 10:00:00", tz="UTC")
    return [EventWindow(event_id=1, start=t, end=t + pd.Timedelta(seconds=3_600))]


def _planted(events: Any, injection: str, multiple: float, **kw: Any) -> dict[str, Any]:
    """A set whose pair rejects with probability logistic in log(multiple / provisional point)."""
    rng = np.random.default_rng(kw["seed"])
    centre = pf.PROVISIONAL_POINTS[injection]
    rate = 1.0 / (1.0 + math.exp(-6.0 * math.log(multiple / centre))) * 0.95 + 0.04
    return {
        "injection": injection,
        "multiple": float(multiple),
        "p_pair": 0.01 if rng.random() < rate else 0.5,
        "p_keep": 0.5,
        "p_flip": 0.5,
        "carrying_half": "keep",
        "statistic_keep": float(rng.normal(5e-6, 2e-7)),
        "statistic_flip": float(rng.normal(7e-6, 2e-7)),
        "test_c_auc": float(rng.normal(0.52, 0.002)),
        "phase5_statistic": float(rng.normal(1.4e-3, 2e-5)),
    }


@pytest.fixture
def driver(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    module = _driver()
    monkeypatch.setattr(module, "load_main_set_calendar", lambda path: _calendar())
    monkeypatch.setattr(module, "load_calendar", lambda path: (_calendar(), []))
    monkeypatch.setattr(module, "start_state", lambda driver: COMMIT)
    monkeypatch.setattr(module, "unmoved", lambda commit, driver: None)
    monkeypatch.setattr(pf, "run_set", _planted)
    (tmp_path / "calendar.csv").write_text("a planted calendar", encoding="utf-8")
    return module


def _main(module: ModuleType, *argv: str) -> int:
    return int(module.main(list(argv)))


def _plan_sha(out: Path) -> str:
    """The digest a record line names, read off the plan file's bytes, not the driver's reader."""
    return hashlib.sha256((out / "plan.json").read_bytes()).hexdigest()


def test_the_rule_runs_to_a_verdict_the_gate_reads(driver: ModuleType, tmp_path: Path) -> None:
    out, cal = str(tmp_path / "run"), str(tmp_path / "calendar.csv")
    assert _main(driver, "plan", "--provisional", "--calendar", cal, "--out", out) == 0
    for _ in range(6):
        due = pf.next_runs(driver.completed_runs(Path(out), COMMIT, _plan_sha(Path(out))))
        if not due:
            break
        for spec in due:
            assert _main(driver, "run", "--name", spec.name, "--out", out) == 0
    else:
        raise AssertionError("the rule did not end")
    assert _main(driver, "compose", "--out", out) == 0
    envelope = read_verdict_envelope(Path(out) / driver.VERDICT_FILE)
    assert envelope["control_id"] == pf.CONTROL_ID and envelope["git_commit"] == COMMIT
    assert pf.period_floors_verdict_failures(envelope, c_phi=0.5, n_eggs=30) == []
    runs = set(envelope["result"]["runs"])
    assert {f"search_{i}_{k:+d}" for i in pf.INJECTIONS for k in pf.grid_exponents()} <= runs
    assert {f"final_{i}_+0" for i in pf.INJECTIONS} <= runs
    assert _main(driver, "compose", "--out", out) == 1  # written once


def test_a_run_that_is_not_due_is_refused(driver: ModuleType, tmp_path: Path) -> None:
    out, cal = str(tmp_path / "run"), str(tmp_path / "calendar.csv")
    assert _main(driver, "plan", "--provisional", "--calendar", cal, "--out", out) == 0
    assert _main(driver, "run", "--name", "final_spread_+0", "--out", out) == 1
    assert _main(driver, "plan", "--provisional", "--calendar", cal, "--out", out) == 1


def test_records_of_another_commit_are_refused(driver: ModuleType, tmp_path: Path) -> None:
    """The line names this plan, so the commit is the one thing that differs."""
    out, cal = tmp_path / "run", str(tmp_path / "calendar.csv")
    assert _main(driver, "plan", "--provisional", "--calendar", cal, "--out", str(out)) == 0
    line = {"git_commit": "b" * 40, "plan_sha256": _plan_sha(out), "record": {"replicate": 0}}
    (out / "search_spread_+0.jsonl").write_text(json.dumps(line) + "\n", encoding="utf-8")
    assert _main(driver, "due", "--out", str(out)) == 1


def test_a_plan_on_the_event_set_verdict_takes_its_c_and_n(
    driver: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from gcpsig.controls.runners.event_set_calibration import CONTROL_ID

    envelope = {
        "control_id": CONTROL_ID,
        "result": {"selection": {"selected_c": 1.5}, "config_echo": {"n_eggs": 40}},
    }
    monkeypatch.setattr(driver, "read_verdict_envelope", lambda path: envelope)
    out, cal = tmp_path / "run", str(tmp_path / "calendar.csv")
    assert (
        _main(driver, "plan", "--event-set-verdict", "v.json", "--calendar", cal, "--out", str(out))
        == 0
    )
    plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    assert (plan["c_phi"], plan["n_eggs"], plan["m_events"]) == (1.5, 40, 1)
    monkeypatch.setattr(
        driver, "read_verdict_envelope", lambda path: {**envelope, "control_id": "x"}
    )
    assert (
        _main(
            driver,
            "plan",
            "--event-set-verdict",
            "v",
            "--calendar",
            cal,
            "--out",
            str(tmp_path / "r2"),
        )
        == 1
    )


def test_an_index_runs_the_k_th_run_due_and_one_outside_is_refused(
    driver: ModuleType, tmp_path: Path
) -> None:
    out, cal = tmp_path / "run", str(tmp_path / "calendar.csv")
    assert _main(driver, "plan", "--provisional", "--calendar", cal, "--out", str(out)) == 0
    due = pf.next_runs({})
    assert _main(driver, "run", "--index", "3", "--out", str(out)) == 0
    assert [p.stem for p in out.glob("*.jsonl")] == [due[3].name]
    assert _main(driver, "run", "--index", str(len(due)), "--out", str(out)) == 1


def _with_223() -> list[EventWindow]:
    """#223's shape, two sessions on seven consecutive Saturdays, beside the planted event."""
    sessions = [
        EventWindow(event_id=223, start=t, end=t + pd.Timedelta(hours=1))
        for d in pd.date_range("2006-07-29", periods=7, freq="7D", tz="UTC")
        for t in (d + pd.Timedelta(hours=10), d + pd.Timedelta(hours=15))
    ]
    return [*sessions, *_calendar()]


def test_the_plan_records_the_event_the_rule_leaves_and_the_sets_read_without_it(
    driver: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Oracle: the rule leaves #223's shape (``test_period_floors.TestTheAdmittedCalendar``)."""
    monkeypatch.setattr(driver, "load_main_set_calendar", lambda path: _with_223())
    monkeypatch.setattr(driver, "load_calendar", lambda path: (_with_223(), []))
    out, cal = tmp_path / "run", str(tmp_path / "calendar.csv")
    assert _main(driver, "plan", "--provisional", "--calendar", cal, "--out", str(out)) == 0
    plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    assert plan["m_events"] == 1 and plan["left"] == {"223": pf.FEWER_THAN_FIVE_WEEKS}
    assert [e.event_id for e in driver._events(plan)] == [1]


def _two() -> list[EventWindow]:
    """The planted event and one more, both admitted."""
    t = pd.Timestamp("2011-05-04 09:00:00", tz="UTC")
    return [*_calendar(), EventWindow(event_id=2, start=t, end=t + pd.Timedelta(seconds=1_800))]


@pytest.mark.parametrize("later", [_with_223, _two], ids=["one-more-left", "one-more-kept"])
def test_a_calendar_that_no_longer_gives_the_plans_events_is_refused(
    driver: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, later: Any
) -> None:
    """Either half of the plan's record moving refuses: the events left, or the events kept."""
    out, cal = tmp_path / "run", str(tmp_path / "calendar.csv")
    assert _main(driver, "plan", "--provisional", "--calendar", cal, "--out", str(out)) == 0
    plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    monkeypatch.setattr(driver, "load_main_set_calendar", lambda path: later())
    monkeypatch.setattr(driver, "load_calendar", lambda path: (later(), []))
    with pytest.raises(ValueError):
        driver._events(plan)


# ---------------------------------------------------------------------------
# A record line names its plan (round 6, I1)
# ---------------------------------------------------------------------------
#
# A set is read at the plan's c and N (``run_set(..., c_phi=plan["c_phi"], ...)``), and neither its
# record nor its seed (``RunSpec.seed``) names them. Before the fix a plan re-made in the same
# ``--out`` resumed on the earlier plan's lines and composed them under the new c, and the gate's
# audit, which reads only the echo, passed the verdict (``.review-wip/R6/review_behaviour.md`` I1).
# Every case drives ``main``, the entry point the job calls; none calls ``completed_runs`` itself.


def _re_plan_at(
    driver: ModuleType, out: Path, cal: str, monkeypatch: pytest.MonkeyPatch, c_phi: float
) -> None:
    """The operator's act: delete the plan and plan again on an event-set verdict selecting c."""
    from gcpsig.controls.runners.event_set_calibration import CONTROL_ID

    envelope = {
        "control_id": CONTROL_ID,
        "result": {"selection": {"selected_c": c_phi}, "config_echo": {"n_eggs": 30}},
    }
    real = driver.read_verdict_envelope
    (out / "plan.json").unlink()
    monkeypatch.setattr(driver, "read_verdict_envelope", lambda path: envelope)
    argv = ("plan", "--event-set-verdict", "v.json", "--calendar", cal, "--out", str(out))
    assert _main(driver, *argv) == 0
    monkeypatch.setattr(driver, "read_verdict_envelope", real)  # compose reads its verdict back
    assert json.loads((out / "plan.json").read_text(encoding="utf-8"))["c_phi"] == c_phi


def _due(driver: ModuleType, out: Path, capsys: pytest.CaptureFixture[str]) -> list[str]:
    capsys.readouterr()
    assert _main(driver, "due", "--out", str(out)) == 0
    return [run["name"] for run in json.loads(capsys.readouterr().out)]


def _lines(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_each_line_names_the_plan_file_by_its_sha256(driver: ModuleType, tmp_path: Path) -> None:
    """Oracle: the plan file's bytes, hashed here."""
    out, cal = tmp_path / "run", str(tmp_path / "calendar.csv")
    assert _main(driver, "plan", "--provisional", "--calendar", cal, "--out", str(out)) == 0
    assert _main(driver, "run", "--name", "search_spread_+0", "--sets", "3", "--out", str(out)) == 0
    lines = _lines(out / "search_spread_+0.jsonl")
    assert len(lines) == 3
    assert {line["plan_sha256"] for line in lines} == {_plan_sha(out)}


def test_a_pilot_re_planned_at_another_c_does_not_resume_on_its_sets(
    driver: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The route I1 names: a provisional timing pilot at c = 0.5, then the plan at the selected c.

    Without the check, ``run`` reads the pilot's three sets as recorded and draws the other 197
    at c = 1.0 beside them, and ``due`` reads the file as the run's.
    """
    out, cal = tmp_path / "run", str(tmp_path / "calendar.csv")
    assert _main(driver, "plan", "--provisional", "--calendar", cal, "--out", str(out)) == 0
    assert _main(driver, "run", "--name", "search_spread_+0", "--sets", "3", "--out", str(out)) == 0
    _re_plan_at(driver, out, cal, monkeypatch, c_phi=1.0)
    assert _main(driver, "run", "--name", "search_spread_+0", "--out", str(out)) == 1
    assert len(_lines(out / "search_spread_+0.jsonl")) == 3  # nothing drawn beside them
    assert _main(driver, "due", "--out", str(out)) == 1


def test_a_re_plan_at_another_c_does_not_compose_the_earlier_plans_sets(
    driver: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The probe's scenario (``plan_tie.py``): a whole rule's sets at c = 0.5, composed under 1.0.

    The mirror case: the same plan made again, byte for byte, is the same plan, and its sets
    compose to a verdict the gate reads, so the check refuses another plan and not a re-plan.
    """
    out, cal = tmp_path / "run", str(tmp_path / "calendar.csv")
    assert _main(driver, "plan", "--provisional", "--calendar", cal, "--out", str(out)) == 0
    for _ in range(40):
        due = _due(driver, out, capsys)
        if not due:
            break
        assert _main(driver, "run", "--name", due[0], "--out", str(out)) == 0
    else:
        raise AssertionError("the rule did not end")
    first = _plan_sha(out)
    _re_plan_at(driver, out, cal, monkeypatch, c_phi=1.0)
    assert _main(driver, "compose", "--out", str(out)) == 1
    assert not (out / driver.VERDICT_FILE).exists()
    (out / "plan.json").unlink()
    assert _main(driver, "plan", "--provisional", "--calendar", cal, "--out", str(out)) == 0
    assert _plan_sha(out) == first
    assert _main(driver, "compose", "--out", str(out)) == 0
    envelope = read_verdict_envelope(out / driver.VERDICT_FILE)
    assert envelope["result"]["config_echo"]["c_phi"] == 0.5
    assert pf.period_floors_verdict_failures(envelope, c_phi=0.5, n_eggs=30) == []


def _sharing() -> list[EventWindow]:
    """Event 1, 10:00 for an hour; event 2, 10:30 for an hour, its first two tiles event 1's last
    two in all six schedules; event 3, 10:00 for half an hour, both its tiles event 1's (by hand,
    :class:`test_period_floors.TestTheReadOnceTiles`)."""
    t = pd.Timestamp("2010-03-01 10:00:00", tz="UTC")
    return [
        EventWindow(event_id=1, start=t, end=t + pd.Timedelta(hours=1)),
        EventWindow(
            event_id=2, start=t + pd.Timedelta(minutes=30), end=t + pd.Timedelta(minutes=90)
        ),
        EventWindow(event_id=3, start=t, end=t + pd.Timedelta(minutes=30)),
    ]


def test_the_plan_and_its_sets_read_each_tile_once(
    driver: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Amendment 2026-12-09, seventh entry (draft [D-7], point 7): the floors are sized on the
    read-once geometry. The plan leaves event 3, whose tiles event 1 reads, and the sets read event
    2's last two tiles alone."""
    monkeypatch.setattr(driver, "load_main_set_calendar", lambda path: _sharing())
    monkeypatch.setattr(driver, "load_calendar", lambda path: (_sharing(), []))
    out, cal = tmp_path / "run", str(tmp_path / "calendar.csv")
    assert _main(driver, "plan", "--provisional", "--calendar", cal, "--out", str(out)) == 0
    plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    assert plan["m_events"] == 2 and plan["left"] == {"3": pf.TILES_READ_ONCE}
    events = driver._events(plan)
    assert [(e.event_id, len(e.starts)) for e in events] == [(1, 4), (2, 2)]
