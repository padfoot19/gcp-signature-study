"""The directional cells' lock-in run through its command line, and its job file.

``scripts/study1_directional_cells_trigger.py`` is driven through ``main`` with its commit checks
(``start_state``, ``unmoved``) substituted, and the replicate itself
(``measure_trigger_replicate``) by the synthetic record of ``tests/controls/runners/
cells_records.py``, so a cell's 200 replicates take milliseconds; the replicate is tested on real
draws in ``test_directional_cells_trigger.py``. The composed verdict is read by the gate's own
audit. The job file runs under bash with a stand-in interpreter that records each call.

Oracles: the records the substituted replicate returns, read back from disk; the gate's audit
(:func:`~gcpsig.controls.runners.directional_cells_trigger.directional_cells_verdict_failures`);
and for the job, the arguments the interpreter is given.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from gcpsig.controls.runners._verdict import read_verdict_envelope
from gcpsig.controls.runners.directional_cells_trigger import (
    VERDICT_FILE,
    directional_cells_verdict_failures,
    trigger_cells,
)
from gcpsig.controls.runners.level_locus_verification import Cell
from tests._system_path import SYSTEM_PATH
from tests.controls.runners.cells_records import record

_ROOT = Path(__file__).resolve().parents[3]
_SCRIPT = _ROOT / "scripts" / "study1_directional_cells_trigger.py"
_JOB = _ROOT / "scripts" / "hpc" / "lockin" / "study1_directional_cells_trigger.pbs"
HEAD = "c0ffee" * 6 + "abcd"
CELLS = trigger_cells()


def _load() -> ModuleType:
    sys.modules.pop("study1_directional_cells_trigger", None)
    spec = importlib.util.spec_from_file_location("study1_directional_cells_trigger", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_directional_cells_trigger"] = module
    spec.loader.exec_module(module)
    return module


drv = _load()


@dataclass
class Calls:
    drawn: list[tuple[str, int]]


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> Calls:
    seen = Calls(drawn=[])

    def measured(cell: Cell, replicate: int, **_kwargs: Any) -> dict[str, Any]:
        seen.drawn.append((cell.label, replicate))
        return record(cell, replicate)

    monkeypatch.setattr(drv, "start_state", lambda _driver: HEAD)
    monkeypatch.setattr(drv, "unmoved", lambda _commit, _driver: None)
    monkeypatch.setattr(drv, "measure_trigger_replicate", measured)
    return seen


def _code(argv: list[str]) -> int:
    try:
        return int(drv.main(argv))
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else 1


def _run_all(out: Path) -> None:
    for i in range(len(CELLS)):
        assert _code(["run", "--cell-index", str(i), "--out", str(out)]) == 0


def _lines(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines()]


class TestTheRunStep:
    def test_each_replicate_is_recorded_at_this_commit(self, calls: Calls, tmp_path: Path) -> None:
        assert _code(["run", "--cell-index", "2", "--out", str(tmp_path)]) == 0
        lines = _lines(tmp_path / f"{CELLS[2].label}.jsonl")
        assert [line["record"] for line in lines] == [record(CELLS[2], i) for i in range(200)]
        assert {line["git_commit"] for line in lines} == {HEAD}

    def test_a_resubmitted_cell_draws_only_what_is_missing(
        self, calls: Calls, tmp_path: Path
    ) -> None:
        assert _code(["run", "--cell-index", "0", "--out", str(tmp_path), "--n-sim", "5"]) == 0
        assert _code(["run", "--cell-index", "0", "--out", str(tmp_path)]) == 0
        assert [r for _, r in calls.drawn] == [*range(5), *range(5, 200)]
        assert _code(["run", "--cell-index", "0", "--out", str(tmp_path)]) == 0
        assert len(calls.drawn) == 200

    def test_an_unfinished_last_line_is_cut_and_drawn_again(
        self, calls: Calls, tmp_path: Path
    ) -> None:
        assert _code(["run", "--cell-index", "1", "--out", str(tmp_path), "--n-sim", "3"]) == 0
        path = tmp_path / f"{CELLS[1].label}.jsonl"
        text = path.read_text()
        path.write_text(text + text.splitlines()[0][:40])  # a killed write
        assert _code(["run", "--cell-index", "1", "--out", str(tmp_path), "--n-sim", "4"]) == 0
        assert [line["record"]["replicate"] for line in _lines(path)] == [0, 1, 2, 3]

    def test_a_file_of_another_commit_is_refused(self, calls: Calls, tmp_path: Path) -> None:
        path = tmp_path / f"{CELLS[3].label}.jsonl"
        path.write_text(json.dumps({"git_commit": "d" * 40, "record": record(CELLS[3], 0)}) + "\n")
        assert _code(["run", "--cell-index", "3", "--out", str(tmp_path)]) == 1
        assert calls.drawn == [] and len(_lines(path)) == 1

    def test_a_tree_that_cannot_vouch_for_a_run_draws_nothing(
        self, calls: Calls, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        def dirty(_driver: Path) -> str:
            raise RuntimeError("dirty")

        monkeypatch.setattr(drv, "start_state", dirty)
        assert _code(["run", "--cell-index", "0", "--out", str(tmp_path)]) == 1
        assert calls.drawn == []

    def test_code_that_moved_records_nothing(
        self, calls: Calls, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        def moved(_commit: str, _driver: Path) -> None:
            raise RuntimeError("moved")

        monkeypatch.setattr(drv, "unmoved", moved)
        assert _code(["run", "--cell-index", "0", "--out", str(tmp_path)]) == 1
        path = tmp_path / f"{CELLS[0].label}.jsonl"
        assert not path.exists() and calls.drawn == [("push_mean_z_matched", 0)]

    @pytest.mark.parametrize(
        "argv", [["--cell-index", "6"], ["--cell-index", "0", "--n-sim", "201"]]
    )
    def test_a_request_outside_the_plan_is_refused(
        self, calls: Calls, tmp_path: Path, argv: list[str]
    ) -> None:
        assert _code(["run", *argv, "--out", str(tmp_path)]) == 1
        assert calls.drawn == []


class TestTheComposeStep:
    def test_the_verdict_is_written_once_and_reads_as_the_gate_reads_it(
        self, calls: Calls, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _run_all(tmp_path)
        capsys.readouterr()
        assert _code(["compose", "--out", str(tmp_path)]) == 0
        envelope = read_verdict_envelope(tmp_path / VERDICT_FILE)
        assert envelope["git_commit"] == HEAD
        assert directional_cells_verdict_failures(envelope) == []
        assert len(capsys.readouterr().out.splitlines()) == len(CELLS) + 1
        kept = (tmp_path / VERDICT_FILE).read_bytes()
        assert _code(["compose", "--out", str(tmp_path)]) == 1
        assert (tmp_path / VERDICT_FILE).read_bytes() == kept

    def test_a_cell_short_of_its_replicates_is_refused(self, calls: Calls, tmp_path: Path) -> None:
        _run_all(tmp_path)
        path = tmp_path / f"{CELLS[4].label}.jsonl"
        path.write_text("".join(path.read_text().splitlines(keepends=True)[:-1]))
        assert _code(["compose", "--out", str(tmp_path)]) == 1
        assert not (tmp_path / VERDICT_FILE).exists()

    def test_a_line_of_another_commit_is_refused(self, calls: Calls, tmp_path: Path) -> None:
        _run_all(tmp_path)
        path = tmp_path / f"{CELLS[5].label}.jsonl"
        lines = _lines(path)
        lines[7]["git_commit"] = "d" * 40
        path.write_text("".join(json.dumps(line) + "\n" for line in lines))
        assert _code(["compose", "--out", str(tmp_path)]) == 1
        assert not (tmp_path / VERDICT_FILE).exists()

    def test_code_that_moved_while_composing_writes_no_verdict(
        self, calls: Calls, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        _run_all(tmp_path)

        def moved(_commit: str, _driver: Path) -> None:
            raise RuntimeError("moved")

        monkeypatch.setattr(drv, "unmoved", moved)
        assert _code(["compose", "--out", str(tmp_path)]) == 1
        assert not (tmp_path / VERDICT_FILE).exists()

    def test_the_status_reads_the_counts(
        self, calls: Calls, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert _code(["run", "--cell-index", "0", "--out", str(tmp_path), "--n-sim", "3"]) == 0
        capsys.readouterr()
        assert _code(["status", "--out", str(tmp_path)]) == 0
        status = json.loads(capsys.readouterr().out)
        assert status[CELLS[0].label] == 3 and status[CELLS[1].label] == 0
        assert status["verdict"] == 0


# ------------------------------------------------------------------------------------ the job file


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
    repo = tmp_path / "repo"
    (repo / "src" / "gcpsig").mkdir(parents=True)
    (repo / "src" / "gcpsig" / "__init__.py").write_text("")
    (repo / "scripts").mkdir()
    (repo / "scripts" / "study1_directional_cells_trigger.py").write_text("# stand-in\n")
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    env = {"PATH": SYSTEM_PATH, "HOME": str(tmp_path), "GIT_CONFIG_NOSYSTEM": "1"}
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "R"]):
        subprocess.run([*git, *args], env=env, check=True, capture_output=True, timeout=60)
    sha = subprocess.run(
        [*git, "rev-parse", "HEAD"], env=env, check=True, capture_output=True, text=True
    ).stdout.strip()
    text = _JOB.read_text(encoding="utf-8")
    assert text.count('PRECOMMIT_SHA="set-at-R"') == 1
    job = tmp_path / "job.pbs"
    job.write_text(text.replace('PRECOMMIT_SHA="set-at-R"', f'PRECOMMIT_SHA="{sha}"'))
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
        interpreter starts. Oracle: a stand-in interpreter that records any call. The clone does not
        exist, so the refusal is the pin's own, before the job looks for it: without that check `cd`
        would fail under `set -e`, exit 1."""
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
        """The post-lock jobs' pattern (``scripts/hpc/phase4/study1_phase4_run.pbs``)."""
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
        assert "SCRIPT=scripts/study1_directional_cells_trigger.py" in code
        assert code.index('mkdir -p "$OUTDIR/logs"') < code.index("tee ")

    def test_a_run_subjob_draws_its_cell(self, pinned: PinnedJob) -> None:
        code, calls = pinned.run(STEP="run", PBS_ARRAY_INDEX="4")
        assert code == 0 and len(calls) == 1
        assert calls[0][1:] == [
            "run",
            "--cell-index",
            "4",
            "--workers",
            "12",
            "--out",
            str(pinned.tmp / "out"),
        ]

    def test_a_pilot_names_its_replicates(self, pinned: PinnedJob) -> None:
        code, calls = pinned.run(STEP="run", PBS_ARRAY_INDEX="0", N_SIM_PILOT="5")
        assert code == 0 and calls[0][calls[0].index("--n-sim") + 1] == "5"

    def test_the_compose_step_reads_the_status_then_composes(self, pinned: PinnedJob) -> None:
        code, calls = pinned.run(STEP="compose")
        assert code == 0 and [c[1] for c in calls] == ["status", "compose"]
        assert calls[1][1:4] == ["compose", "--out", str(pinned.tmp / "out")]

    @pytest.mark.parametrize(
        "env",
        [{"STEP": "run"}, {"STEP": "fit", "PBS_ARRAY_INDEX": "0"}, {"PBS_ARRAY_INDEX": "0"}],
        ids=["run_not_an_array", "another_step", "no_step"],
    )
    def test_a_step_without_what_it_needs_runs_nothing(
        self, pinned: PinnedJob, env: dict[str, str]
    ) -> None:
        code, calls = pinned.run(**env)
        assert code != 0 and calls == []
