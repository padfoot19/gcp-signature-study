"""The job that runs the floor's re-measurement (``scripts/hpc/calibration/study1_bootstrap_floor_vanda.pbs``).

One submission runs ``scripts/study1_bootstrap_floor.py`` end to end: ``run`` on the node's cores,
then ``summarise``. It runs here under bash with a stand-in interpreter that records each call, in
a stand-in repository at a stand-in pin; the driver itself is tested in
``test_bootstrap_floor_driver.py``.

Oracles: the exit code (3 for a refused pin or tree, 1 for a step the driver refuses), the
interpreter's recorded calls (none where the job refuses; the driver's command lines in order where
it runs), the log's ``finished:`` line, and the pinned commit's own driver. The shared guards of
every calibration job are ``tests/audit/test_calibration_guards.py``'s.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests._system_path import SYSTEM_PATH

_ROOT = Path(__file__).resolve().parents[2]
_JOB = _ROOT / "scripts" / "hpc" / "calibration" / "study1_bootstrap_floor_vanda.pbs"
_DRIVER = "scripts/study1_bootstrap_floor.py"
_PIN = re.compile(r'^PRECOMMIT_SHA="([0-9a-f]{7,40})"$', re.M)


def _git(repo: Path, tmp: Path, *args: str) -> str:
    env = {"PATH": SYSTEM_PATH, "HOME": str(tmp), "GIT_CONFIG_NOSYSTEM": "1"}
    base = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    done = subprocess.run(
        [*base, *args], env=env, check=True, capture_output=True, text=True, timeout=60
    )
    return done.stdout.strip()


def _interpreter(calls: Path, *, refuses: str | None = None) -> str:
    """A stand-in python: the import check passes; each driver call is recorded, then exits 1 on
    the step ``refuses`` names."""
    lines = [
        "#!/bin/sh",
        'if [ "$1" = "-c" ]; then exit 0; fi',
        f"printf '%s\\n' \"$@\" >> {calls}",
        f"echo --- >> {calls}",
    ]
    if refuses is not None:
        lines.append(f'if [ "$2" = "{refuses}" ]; then echo "refused: a stand-in" >&2; exit 1; fi')
    return "\n".join(lines) + "\n"


@dataclass
class FloorJob:
    """The job at a stand-in pin: a repository holding ``src/`` and the driver, ``PRECOMMIT_SHA``
    set to its commit, and an interpreter that records each call."""

    job: Path
    calls: Path
    repo: Path
    tmp: Path

    def interpreter(self, refuses: str | None = None) -> FloorJob:
        python = self.tmp / "venv" / "bin" / "python"
        python.write_text(_interpreter(self.calls, refuses=refuses))
        python.chmod(0o755)
        return self

    def log(self) -> str:
        return (self.tmp / "out" / "logs" / "bootstrap_floor.log").read_text()

    def run(self, **env: str) -> tuple[int, list[list[str]]]:
        base = {
            "PATH": SYSTEM_PATH,
            "HOME": str(self.tmp),
            "GIT_CONFIG_NOSYSTEM": "1",
            "REPO": str(self.repo),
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
def floor_job(tmp_path: Path) -> FloorJob:
    repo = tmp_path / "repo"
    (repo / "src" / "gcpsig").mkdir(parents=True)
    (repo / "src" / "gcpsig" / "__init__.py").write_text("")
    (repo / "scripts").mkdir()
    (repo / _DRIVER).write_text("# stand-in\n")
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "pin"]):
        _git(repo, tmp_path, *args)
    sha = _git(repo, tmp_path, "rev-parse", "HEAD")
    text = _JOB.read_text(encoding="utf-8")
    assert len(_PIN.findall(text)) == 1
    job = tmp_path / "job.pbs"
    job.write_text(_PIN.sub(f'PRECOMMIT_SHA="{sha}"', text))
    (tmp_path / "venv" / "bin").mkdir(parents=True)
    return FloorJob(job=job, calls=tmp_path / "calls", repo=repo, tmp=tmp_path).interpreter()


class TestTheJobRunsEndToEnd:
    def test_run_on_sixteen_workers_then_summarise(self, floor_job: FloorJob) -> None:
        code, calls = floor_job.run()
        out = str(floor_job.tmp / "out")
        assert code == 0 and calls == [
            [_DRIVER, "run", "--out", out, "--workers", "16"],
            [_DRIVER, "summarise", "--out", out],
        ]
        assert "finished:" in floor_job.log()

    @pytest.mark.parametrize("missing", ["REPO", "OUTDIR"])
    def test_without_its_directories_it_runs_nothing(
        self, floor_job: FloorJob, missing: str
    ) -> None:
        code, calls = floor_job.run(**{missing: ""})
        assert code != 0 and calls == []


class TestARefusalStopsTheJob:
    """Under ``set -o pipefail`` a refusal survives ``tee``: the job exits 1, logs no ``finished:``
    and runs no later step. Mirror: ``TestTheJobRunsEndToEnd``."""

    def test_a_refused_run_is_not_summarised(self, floor_job: FloorJob) -> None:
        code, calls = floor_job.interpreter(refuses="run").run()
        assert code == 1 and [c[1] for c in calls] == ["run"]
        assert "finished:" not in floor_job.log()

    def test_a_refused_summary_logs_no_finish(self, floor_job: FloorJob) -> None:
        code, calls = floor_job.interpreter(refuses="summarise").run()
        assert code == 1 and [c[1] for c in calls] == ["run", "summarise"]
        assert "finished:" not in floor_job.log()


class TestThePin:
    def test_the_pinned_driver_carries_the_measurement(self) -> None:
        """The pin's driver holds this run's seed, grid and replicate count."""
        (pin,) = _PIN.findall(_JOB.read_text(encoding="utf-8"))
        done = subprocess.run(
            ["git", "-C", str(_ROOT), "show", f"{pin}:{_DRIVER}"],
            capture_output=True,
            text=True,
            check=False,
        )
        if done.returncode != 0:
            pytest.skip(f"the pin {pin} is not in this checkout's history")
        assert "SEED: Final[int] = 2026120901" in done.stdout
        assert "N_GRID: Final[tuple[int, ...]] = (4, 5, 6, 7, 8, 10, 12, 20)" in done.stdout
        assert "N_REPLICATES: Final[int] = replicates_for_cut(NOMINAL_TAIL)" in done.stdout

    @pytest.mark.parametrize("rel", [_DRIVER, "src/gcpsig/__init__.py"])
    def test_code_moved_since_the_pin_runs_nothing(self, floor_job: FloorJob, rel: str) -> None:
        (floor_job.repo / rel).write_text("# edited after the pin\n")
        code, calls = floor_job.run()
        assert code == 3 and calls == []

    def test_an_untracked_module_under_src_runs_nothing(self, floor_job: FloorJob) -> None:
        (floor_job.repo / "src" / "gcpsig" / "shadow.py").write_text("")
        code, calls = floor_job.run()
        assert code == 3 and calls == []
