"""The lock-in job that runs §9's event-set calibration.

``scripts/hpc/lockin/study1_event_set_calibration.pbs`` runs
``scripts/study1_event_set_calibration.py`` one step a job, pinned at the registration commit R. The
job file runs under bash with a stand-in interpreter that records each call, in a stand-in repository
at a stand-in R; the driver's stages are tested in ``test_event_set_calibration.py``.

Oracles: the arguments the interpreter is given, read back through the driver's own parser against
the registered floors; the exit code (3 for a refused pin, tree or checkpoint, 2 for a request the
job does not run); and the guards of the post-lock jobs (``study1_generator_battery.pbs``).
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

import pytest

from gcpsig.config import RNG_SEED
from gcpsig.controls.runners import event_set_calibration as esc
from gcpsig.mmd.permutation import B_PREREG
from tests._system_path import SYSTEM_PATH

_ROOT = Path(__file__).resolve().parents[3]
_JOB = _ROOT / "scripts" / "hpc" / "lockin" / "study1_event_set_calibration.pbs"
_DRIVER = "scripts/study1_event_set_calibration.py"


def _job_code() -> str:
    return "\n".join(
        line for line in _JOB.read_text(encoding="utf-8").splitlines() if not line.startswith("#")
    )


@dataclass
class PinnedJob:
    """The job at a stand-in R: a repository holding ``src/`` and the driver, ``PRECOMMIT_SHA`` set
    to its commit, and an interpreter that records each call and exits ``exits[stage]`` (0 unless
    given)."""

    job: Path
    calls: Path
    tmp: Path
    sha: str

    @property
    def out(self) -> Path:
        return self.tmp / "out"

    def exits(self, stage: str, status: int) -> None:
        (self.tmp / f"exit_{stage}").write_text(str(status))

    def checkpoint(self, name: str, commit: str) -> None:
        """A stage's file as the driver writes it (``_write``: indented JSON, its commit)."""
        self.out.mkdir(exist_ok=True)
        (self.out / name).write_text(f'{{\n  "stage": "x",\n  "git_commit": "{commit}"\n}}')

    def run(self, **env: str) -> tuple[int, list[list[str]]]:
        base = {
            "PATH": SYSTEM_PATH,
            "HOME": str(self.tmp),
            "GIT_CONFIG_NOSYSTEM": "1",
            "REPO": str(self.tmp / "repo"),
            "OUTDIR": str(self.out),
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


def _git(repo: Path, tmp: Path, *args: str) -> str:
    env = {"PATH": SYSTEM_PATH, "HOME": str(tmp), "GIT_CONFIG_NOSYSTEM": "1"}
    base = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    done = subprocess.run(
        [*base, *args], env=env, check=True, capture_output=True, text=True, timeout=60
    )
    return done.stdout.strip()


@pytest.fixture
def pinned(tmp_path: Path) -> PinnedJob:
    repo = tmp_path / "repo"
    (repo / "src" / "gcpsig").mkdir(parents=True)
    (repo / "src" / "gcpsig" / "__init__.py").write_text("")
    (repo / "scripts").mkdir()
    (repo / _DRIVER).write_text("# stand-in\n")
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "R"]):
        _git(repo, tmp_path, *args)
    sha = _git(repo, tmp_path, "rev-parse", "HEAD")
    text = _JOB.read_text(encoding="utf-8")
    assert text.count('PRECOMMIT_SHA="set-at-R"') == 1
    # The stand-in interpreter stands in for `time` too, which a minimal host may not have.
    assert text.count('/usr/bin/time -v "$PY"') == 1
    job = tmp_path / "job.pbs"
    job.write_text(
        text.replace('PRECOMMIT_SHA="set-at-R"', f'PRECOMMIT_SHA="{sha}"').replace(
            '/usr/bin/time -v "$PY"', '"$PY"'
        )
    )
    calls = tmp_path / "calls"
    venv = tmp_path / "venv" / "bin"
    venv.mkdir(parents=True)
    (venv / "python").write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "-c" ]; then exit 0; fi\n'
        f"printf '%s\\n' \"$@\" >> {calls}\n"
        f"echo --- >> {calls}\n"
        f'if [ -f "{tmp_path}/exit_$3" ]; then exit "$(cat "{tmp_path}/exit_$3")"; fi\n'
    )
    (venv / "python").chmod(0o755)
    return PinnedJob(job=job, calls=calls, tmp=tmp_path, sha=sha)


def _stages(calls: list[list[str]]) -> list[str]:
    return [c[c.index("--stage") + 1] for c in calls]


@pytest.fixture(scope="module")
def driver() -> ModuleType:
    spec = importlib.util.spec_from_file_location("_event_set_job_driver", _ROOT / _DRIVER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class TestTheJob:
    def test_an_unpinned_job_runs_nothing(self, pinned: PinnedJob) -> None:
        """``PRECOMMIT_SHA`` is set by editing the file at R; until then the job exits 3 before the
        interpreter starts."""
        pinned.job.write_text(_JOB.read_text(encoding="utf-8"))
        code, calls = pinned.run(STEP="calibrate")
        assert code == 3 and calls == []

    def test_a_pin_that_is_a_name_runs_nothing(self, pinned: PinnedJob) -> None:
        """``HEAD`` is every clone's ancestor and equals its code, so git's own guards would pass
        any commit: only the pin's form refuses it."""
        text = _JOB.read_text(encoding="utf-8").replace('/usr/bin/time -v "$PY"', '"$PY"')
        pinned.job.write_text(text.replace('PRECOMMIT_SHA="set-at-R"', 'PRECOMMIT_SHA="HEAD"'))
        code, calls = pinned.run(STEP="calibrate")
        assert code == 3 and calls == []

    def test_the_job_carries_the_guards(self) -> None:
        """The post-lock jobs' pattern (``study1_generator_battery.pbs``)."""
        code = _job_code()
        assert "set -euo pipefail" in code
        for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
            assert f"export {var}=1" in code
        assert "export PYTHONDONTWRITEBYTECODE=1" in code
        assert 'export PYTHONPATH="$REPO/src"' in code
        assert "realpath('$REPO/src') + os.sep" in code
        assert f"SCRIPT={_DRIVER}" in code
        assert code.index('mkdir -p "$OUTDIR/logs"') < code.index("tee ")

    @pytest.mark.parametrize(
        ("step", "stage", "workers"),
        [
            ("calibrate", "all", "72"),
            ("testc", "testc-floor", "1"),
            ("o8", "o8-verdict", "72"),
            ("write", "write-verdicts", "1"),
        ],
    )
    def test_each_step_runs_its_stage_at_the_registered_construction(
        self, pinned: PinnedJob, driver: ModuleType, step: str, stage: str, workers: str
    ) -> None:
        """Oracle: the driver's own parser on the recorded command, against the registered values:
        §6.8.7's geometry, Appendix A's grid and B, and each stage's replicate floor."""
        pinned.checkpoint("o8_verdict.json", pinned.sha)
        code, calls = pinned.run(STEP=step)
        assert code == 0 and len(calls) == 1
        assert calls[0][0] == _DRIVER
        args = driver._parser().parse_args(calls[0][1:])
        assert (args.stage, str(args.workers), args.out_dir) == (stage, workers, pinned.out)
        assert (args.m_events, args.n_baseline, args.n_eggs, args.t_seconds) == (467, 10, 30, 900)
        assert (args.b, args.seed, args.tau) == (B_PREREG, RNG_SEED, 3)
        assert [float(c) for c in args.c_grid.split(",")] == [0.25, 0.5, 1.0, 1.5, 2.0, 3.0]
        assert args.n_replicates_curve == esc.CURVE_REPLICATE_FLOOR
        assert args.n_replicates_selection == esc.SELECTION_REPLICATE_FLOOR
        assert args.n_replicates_threshold == esc.THRESHOLD_REPLICATE_FLOOR
        assert args.n_replicates_phase5_floor == esc.PHASE5_FLOOR_REPLICATE_FLOOR
        assert args.n_replicates_o8 == esc.OUTCOME8_REPLICATE_FLOOR
        assert args.n_replicates_testc == esc.TESTC_FLOOR_REPLICATE_FLOOR
        assert (pinned.out / "logs" / f"event_set_{step}.log").exists()

    @pytest.mark.parametrize("writer", [0, 1], ids=["a_finding", "a_crash"])
    def test_a_calibration_that_fails_is_recorded_and_still_fails(
        self, pinned: PinnedJob, writer: int
    ) -> None:
        """No rho*, or no admissible c, exits non-zero by design and its verdict records why; the
        step must still fail, so PBS's ``afterok`` holds the steps that need a c. After a crash the
        writer refuses (``writer`` 1) and the step fails with the driver's status all the same."""
        pinned.exits("all", 7)
        pinned.exits("write-verdicts", writer)
        code, calls = pinned.run(STEP="calibrate")
        assert code == 7 and _stages(calls) == ["all", "write-verdicts"]

    @pytest.mark.parametrize("step", ["testc", "o8", "write"])
    def test_a_later_step_fails_with_its_driver(self, pinned: PinnedJob, step: str) -> None:
        pinned.checkpoint("o8_verdict.json", pinned.sha)
        for stage in ("testc-floor", "o8-verdict", "write-verdicts"):
            pinned.exits(stage, 5)
        code, calls = pinned.run(STEP=step)
        assert code == 5 and len(calls) == 1

    def test_writing_without_outcome_8s_stage_is_refused(self, pinned: PinnedJob) -> None:
        """The driver writes the event-set verdict alone and says so in its log; the lock-in gate
        then demotes Outcome 8 for a missing file. The mirror is the ``write`` case above."""
        code, calls = pinned.run(STEP="write")
        assert code == 2 and calls == []

    @pytest.mark.parametrize("step", ["", "all", "o8-verdict"])
    def test_a_step_the_job_does_not_have_runs_nothing(self, pinned: PinnedJob, step: str) -> None:
        code, calls = pinned.run(STEP=step)
        assert code != 0 and calls == []

    def test_another_commits_checkpoint_runs_nothing(self, pinned: PinnedJob) -> None:
        """The driver skips a stage whose file exists, whatever commit wrote it, and refuses the
        mixture only at ``write-verdicts``, after the run. The mirror: this commit's is resumed."""
        pinned.checkpoint("curve_pass1_c1.json", pinned.sha)
        assert pinned.run(STEP="calibrate")[0] == 0
        pinned.calls.unlink()
        pinned.checkpoint("selection.json", "f" * 40)
        code, calls = pinned.run(STEP="calibrate")
        assert code == 3 and calls == []

    def test_a_driver_moved_since_r_runs_nothing(self, pinned: PinnedJob) -> None:
        """The code that runs must be R's: an uncommitted edit to the driver is refused, exit 3."""
        (pinned.tmp / "repo" / _DRIVER).write_text("# edited after R\n")
        code, calls = pinned.run(STEP="calibrate")
        assert code == 3 and calls == []

    def test_a_driver_committed_since_r_runs_nothing(self, pinned: PinnedJob) -> None:
        repo = pinned.tmp / "repo"
        (repo / _DRIVER).write_text("# committed after R\n")
        _git(repo, pinned.tmp, "commit", "-q", "-am", "after R")
        code, calls = pinned.run(STEP="calibrate")
        assert code == 3 and calls == []

    def test_an_untracked_module_under_src_runs_nothing(self, pinned: PinnedJob) -> None:
        """A module shadowing a tracked one is invisible to ``git diff``; the status check sees it."""
        (pinned.tmp / "repo" / "src" / "gcpsig" / "shadow.py").write_text("")
        code, calls = pinned.run(STEP="o8")
        assert code == 3 and calls == []
