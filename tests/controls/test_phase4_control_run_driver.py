"""``scripts/study1_phase4_control_run.py`` through ``main``, its own entry point.

The §6.8.5 control's production arrays run this script one array index at a time, and its
``compose`` writes the verdict the lock-in gate reads. Its subcommands' bodies are driven in
``test_phase4_control_run.py`` (``TestTheDriversStampTheStartCommit``) with an argument namespace
built by hand. These tests drive ``main``: the parser, the dispatch, and each step's reading of its
own arguments. They run at the smallest real-shaped input, the library tests' ``SMALL`` plan on
their synthetic calendar, with the git state stubbed.

Oracles:

- ``plan`` prints the production table: the amendment's counts, 75 and 8 tasks
  (``TestTaskTable.test_production_sizes``), named as ``tasks`` names them;
- a task's record is the library's ``run_task`` on the task at that index;
- ``fit-response`` writes the fit of the stage-1 statistics it reads, which
  ``TestFitResponse`` pins against known quadratics;
- ``compose`` writes ``compose``'s verdict on the same records.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from dataclasses import asdict
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from gcpsig.controls.phase4_control_run import compose, production_plan, run_task, tasks
from gcpsig.controls.runners._verdict import read_verdict_envelope
from tests.controls.test_phase4_control_run import EVENTS, SMALL, _minimal, _response_record

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "study1_phase4_control_run.py"
_HEAD = "a" * 40
_CALENDAR = "/pinned/main_set_calendar.json"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_phase4_control_run_main", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


script = _load()


def _main(monkeypatch: pytest.MonkeyPatch, *argv: str) -> int:
    monkeypatch.setattr(sys, "argv", [str(_PATH), *argv])
    return int(script.main())


@pytest.fixture
def small(monkeypatch: pytest.MonkeyPatch) -> None:
    """The script at ``SMALL`` on the synthetic calendar, with the git state stubbed.

    The calendar loader answers only the path it was given, as the pinned loader refuses any other
    file (``FATAL``).
    """
    from gcpsig.controls.runners import _verdict

    def calendar(path: Path) -> list[Any]:
        if str(path) != _CALENDAR:
            raise ValueError(f"{path} is not the pinned calendar")
        return list(EVENTS)

    monkeypatch.setattr(script, "production_plan", lambda: SMALL)
    monkeypatch.setattr(script, "load_main_set_calendar", calendar)
    monkeypatch.setattr(script, "start_state", lambda driver: _HEAD)
    monkeypatch.setattr(script, "unmoved", lambda commit, driver: None)
    monkeypatch.setattr(_verdict, "code_commit", lambda: "b" * 40)


def _record(path: Path) -> dict[str, Any]:
    doc: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return doc


class TestThePlan:
    @pytest.mark.parametrize(("stage", "count"), [(1, 75), (2, 8)])
    def test_it_prints_the_production_table(
        self,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        stage: int,
        count: int,
    ) -> None:
        assert _main(monkeypatch, "plan", "--stage", str(stage)) == 0
        lines = capsys.readouterr().out.splitlines()
        assert lines[-1] == f"stage {stage}: {count} tasks, array indices 0-{count - 1}"
        table = tasks(production_plan(), stage)
        assert [line.split()[1] for line in lines[:-1]] == [t.name for t in table]
        assert [int(line.split()[2]) for line in lines[:-1]] == [t.count for t in table]


@pytest.mark.usefixtures("small")
class TestATask:
    def test_a_stage_one_task_is_its_index_s_task(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        task = tasks(SMALL, 1)[1]
        assert task.name == "type_i_null_substrate_00000"
        out = tmp_path / "records"
        argv = ["task", "--stage", "1", "--index", "1", "--calendar", _CALENDAR, "--out", str(out)]
        assert _main(monkeypatch, *argv) == 0
        assert sorted(p.name for p in out.iterdir()) == [f"{task.name}.json"]
        got = _record(out / f"{task.name}.json")
        assert got.pop("provenance")["git_head"] == _HEAD
        want = run_task(task, SMALL, list(EVENTS), response=None, workers=1, fields_dir=None)
        assert got == json.loads(json.dumps(want))

    def test_an_index_off_the_table_or_another_calendar_is_refused_and_writes_nothing(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        out = tmp_path / "records"
        n = len(tasks(SMALL, 1))
        for index in (n, -1):
            argv = ["task", "--stage", "1", "--index", str(index), "--calendar", _CALENDAR]
            with pytest.raises(SystemExit):
                _main(monkeypatch, *argv, "--out", str(out))
        other = ["task", "--stage", "1", "--index", "1", "--calendar", "/elsewhere.json"]
        with pytest.raises(SystemExit):
            _main(monkeypatch, *other, "--out", str(out))
        assert not out.exists()

    def test_stage_two_runs_on_the_response_fit_response_wrote(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        out = tmp_path / "records"
        out.mkdir()
        fitted = _response_record(out)
        assert _main(monkeypatch, "fit-response", "--calendar", _CALENDAR, "--out", str(out)) == 0
        response = _record(out / "response.json")
        assert response["response"] == json.loads(json.dumps(asdict(fitted)))
        assert response["provenance"]["git_head"] == _HEAD
        task = tasks(SMALL, 2)[4]
        assert task.name == "type_i_weekly_1_00000"
        argv = ["task", "--stage", "2", "--index", "4", "--calendar", _CALENDAR, "--out", str(out)]
        assert _main(monkeypatch, *argv) == 0
        got = _record(out / f"{task.name}.json")
        got.pop("provenance")
        want = run_task(task, SMALL, list(EVENTS), response=fitted, workers=1, fields_dir=None)
        assert got == json.loads(json.dumps(want))


@pytest.mark.usefixtures("small")
class TestCompose:
    def test_it_writes_compose_s_verdict_on_the_records(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        out = tmp_path / "records"
        _minimal(out)
        verdict = tmp_path / "verdict.json"
        argv = ["compose", "--calendar", _CALENDAR, "--out", str(out), "--verdict", str(verdict)]
        assert _main(monkeypatch, *argv) == 0
        want = compose(out, SMALL, EVENTS, response=None)
        envelope = read_verdict_envelope(verdict)
        assert envelope["git_commit"] == _HEAD
        # A partial run: a stand-in, and not a pass, whatever its parts read.
        assert want.synthetic_stand_in is True and want.passed is False
        assert envelope["result"] == json.loads(json.dumps(asdict(want)))

    def test_it_reads_the_response_file_and_refuses_one_off_the_refit(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """``compose`` re-fits the response from stage 1's statistics and refuses a
        ``response.json`` that differs (amendment 2026-10-02, sixth entry)."""
        out = tmp_path / "records"
        _minimal(out)
        fitted = _response_record(out)
        assert _main(monkeypatch, "fit-response", "--calendar", _CALENDAR, "--out", str(out)) == 0
        # Positive control: the file as fit-response wrote it composes.
        verdict = tmp_path / "verdict.json"
        argv = ["compose", "--calendar", _CALENDAR, "--out", str(out), "--verdict"]
        assert _main(monkeypatch, *argv, str(verdict)) == 0
        want = compose(out, SMALL, EVENTS, response=fitted)
        assert read_verdict_envelope(verdict)["result"] == json.loads(json.dumps(asdict(want)))
        path = out / "response.json"
        doc = _record(path)
        doc["response"]["mean_sq"] = 0.0
        path.write_text(json.dumps(doc), encoding="utf-8")
        other = tmp_path / "other.json"
        with pytest.raises(ValueError):
            _main(monkeypatch, *argv, str(other))
        assert not other.exists()
