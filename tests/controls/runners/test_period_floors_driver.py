"""Tests for ``scripts/study1_period_floors.py`` — the period floors' command line, end to end.

The set itself (:func:`gcpsig.controls.runners.period_floors.run_set`) is tested in
``test_period_floors.py``; here it is replaced at the call site by planted records whose rate is a
logistic in the multiple, so the driver's own steps run the rule to its verdict quickly. Oracles:
the rule's schedule (:func:`next_runs`), and the gate's reading of the verdict written
(:func:`period_floors_verdict_failures`).
"""

from __future__ import annotations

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


def test_the_rule_runs_to_a_verdict_the_gate_reads(driver: ModuleType, tmp_path: Path) -> None:
    out, cal = str(tmp_path / "run"), str(tmp_path / "calendar.csv")
    assert _main(driver, "plan", "--provisional", "--calendar", cal, "--out", out) == 0
    for _ in range(6):
        due = pf.next_runs(driver.completed_runs(Path(out), COMMIT))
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
    out, cal = tmp_path / "run", str(tmp_path / "calendar.csv")
    assert _main(driver, "plan", "--provisional", "--calendar", cal, "--out", str(out)) == 0
    line = {"git_commit": "b" * 40, "record": {"replicate": 0}}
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
