"""The lock-in job that runs §6.8 item 3's generators (i), (iii) and (iv) at set level.

``scripts/hpc/lockin/study1_generator_battery.pbs`` runs ``scripts/study1_generator_battery.py``
once per generator, pinned at the registration commit R. The job file runs under bash with a
stand-in interpreter that records each call, in a stand-in repository at a stand-in R; the driver
itself is tested in ``test_generator_battery.py`` and the replicate table it composes there, at the
job's real counts (``TestTheRealTaskTable``).

Oracles: the arguments the interpreter is given, the exit code (3 for a refused pin or tree, 2 for
a request the job does not run), and the guards of the post-lock jobs
(``scripts/hpc/lockin/study1_directional_cells_trigger.pbs``).
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests._system_path import SYSTEM_PATH

_ROOT = Path(__file__).resolve().parents[3]
_JOB = _ROOT / "scripts" / "hpc" / "lockin" / "study1_generator_battery.pbs"
_DRIVER = "scripts/study1_generator_battery.py"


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
        exist, so the refusal is the pin's own, before the job looks for it."""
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
            "GENERATOR": "i",
            "C_PHI": "0.5",
        }
        done = subprocess.run(
            ["bash", str(_JOB)], env=env, capture_output=True, text=True, check=False, timeout=60
        )
        assert done.returncode == 3, done.stderr
        assert not marker.exists()

    def test_the_job_carries_the_guards(self) -> None:
        """The post-lock jobs' pattern (``study1_directional_cells_trigger.pbs``)."""
        code = _job_code()
        assert "set -euo pipefail" in code
        for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
            assert f"export {var}=1" in code
        assert "export PYTHONDONTWRITEBYTECODE=1" in code
        assert 'export PYTHONPATH="$REPO/src"' in code
        assert 'PRECOMMIT_SHA="set-at-R"' in code
        assert 'git merge-base --is-ancestor "$PRECOMMIT_SHA" HEAD' in code
        assert 'git diff --quiet "$PRECOMMIT_SHA" HEAD -- src "$SCRIPT"' in code
        assert 'git diff --quiet HEAD -- src "$SCRIPT"' in code
        assert 'git status --porcelain --untracked-files=all -- src "$SCRIPT"' in code
        assert "realpath('$REPO/src') + os.sep" in code
        assert f"SCRIPT={_DRIVER}" in code
        assert code.index('mkdir -p "$OUTDIR/logs"') < code.index("tee ")

    @pytest.mark.parametrize("generator", ["i", "iii", "iv"])
    def test_each_generator_runs_the_driver_for_itself_alone(
        self, pinned: PinnedJob, generator: str
    ) -> None:
        """One generator a job, at the c it is given and the node's 72 workers.

        Oracle: the driver's command line, which runs the generator's registered defaults
        (``test_generator_battery.py``'s ``TestTheDriverRecordsTheCodeThatRan``).
        """
        code, calls = pinned.run(GENERATOR=generator, C_PHI="0.5")
        assert code == 0 and len(calls) == 1
        assert calls[0] == [
            _DRIVER,
            "--out",
            str(pinned.tmp / "out"),
            "--c-phi",
            "0.5",
            "--workers",
            "72",
            "--only",
            generator,
        ]
        assert (pinned.tmp / "out" / "logs" / f"generator_{generator}.log").exists()

    @pytest.mark.parametrize(
        "env",
        [
            {"C_PHI": "0.5"},
            {"GENERATOR": "i"},
            {"GENERATOR": "ii", "C_PHI": "0.5"},
            {"GENERATOR": "v", "C_PHI": "0.5"},
            {"GENERATOR": "", "C_PHI": "0.5"},
        ],
        ids=["no_generator", "no_c", "generator_ii", "generator_v", "empty_generator"],
    )
    def test_a_request_without_what_it_needs_runs_nothing(
        self, pinned: PinnedJob, env: dict[str, str]
    ) -> None:
        code, calls = pinned.run(**env)
        assert code != 0 and calls == []

    def test_a_driver_moved_since_r_runs_nothing(self, pinned: PinnedJob) -> None:
        """The code that runs must be R's: an uncommitted edit to the driver is refused, exit 3."""
        (pinned.tmp / "repo" / _DRIVER).write_text("# edited after R\n")
        code, calls = pinned.run(GENERATOR="iii", C_PHI="0.5")
        assert code == 3 and calls == []

    def test_an_untracked_module_under_src_runs_nothing(self, pinned: PinnedJob) -> None:
        """A module shadowing a tracked one is invisible to ``git diff``; the status check sees it."""
        (pinned.tmp / "repo" / "src" / "gcpsig" / "shadow.py").write_text("")
        code, calls = pinned.run(GENERATOR="iv", C_PHI="0.5")
        assert code == 3 and calls == []
