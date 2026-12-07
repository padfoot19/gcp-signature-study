"""The lock-in job that runs §9.5's calibration of E (``scripts/hpc/lockin/study1_e_calibration.pbs``).

The job runs ``scripts/study1_e_calibration.py --real`` one step a submission, pinned at the
registration commit R, before K, at the G and R the owner has not decided yet (the design note's
Q1 and Q7). It runs here under bash with a stand-in interpreter that records each call, in a
stand-in repository at a stand-in R; the driver itself is tested in
``test_e_calibration_driver.py``.

Oracles: the exit code (3 for a refused pin, count, tree or order, 2 for a step the job does not
run), and the interpreter's recorded calls (none where the job refuses; the driver's command line
where it runs). G and R are set as the owner will set them, by editing the file, and the
unedited file is run as committed.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests._system_path import SYSTEM_PATH

_ROOT = Path(__file__).resolve().parents[3]
_JOB = _ROOT / "scripts" / "hpc" / "lockin" / "study1_e_calibration.pbs"
_DRIVER = "scripts/study1_e_calibration.py"
_IMPORTED = (
    "scripts/study1_battery_calibration.py",
    "scripts/study1_battery_lockin.py",
    "scripts/study1_period_battery_calibration.py",
    "scripts/study1_period_rule.py",
    "scripts/study1_tree_power.py",
)
_UNSET_G, _UNSET_R = 'E_CAL_G="owner-decides"', 'E_CAL_R="owner-decides"'
PLAN_ENV = {
    "STEP": "plan",
    "REGISTRY": "/snapshot.html",
    "EGGHOSTS": "/egghosts_locked.csv",
    "CENTRAL_PLAN": "/central_plan.json",
    "EVENT_SET_VERDICT": "/event_set.json",
}


def _job_code() -> str:
    return "\n".join(
        line for line in _JOB.read_text(encoding="utf-8").splitlines() if not line.startswith("#")
    )


@dataclass
class PinnedJob:
    """The job at a stand-in R: a repository holding ``src/``, the driver and the scripts it
    imports, ``PRECOMMIT_SHA`` set to its commit, and an interpreter that records each call."""

    job: Path
    calls: Path
    repo: Path
    tmp: Path

    def with_counts(self, g: str, r: str) -> PinnedJob:
        """The job with G and R set as the owner will set them: by editing the file."""
        text = self.job.read_text(encoding="utf-8")
        edited = text.replace(_UNSET_G, f'E_CAL_G="{g}"').replace(_UNSET_R, f'E_CAL_R="{r}"')
        job = self.tmp / f"job_{g}_{r}.pbs"
        job.write_text(edited, encoding="utf-8")
        return PinnedJob(job=job, calls=self.calls, repo=self.repo, tmp=self.tmp)

    def refusing(self, step: str) -> PinnedJob:
        """The job with its interpreter exiting 1 on the driver's ``step``, after recording the
        call, as the driver's ``main`` exits on a refusal."""
        (self.tmp / "venv" / "bin" / "python").write_text(
            "#!/bin/sh\n"
            'if [ "$1" = "-c" ]; then exit 0; fi\n'
            f"printf '%s\\n' \"$@\" >> {self.calls}\n"
            f"echo --- >> {self.calls}\n"
            f'if [ "$2" = "{step}" ]; then echo "refused: a stand-in" >&2; exit 1; fi\n'
        )
        return self

    def log(self, step: str) -> str:
        """The step's log, as the job writes it under OUTDIR for its index 0."""
        return (self.tmp / "out" / "logs" / f"e_calibration_{step}_00.log").read_text()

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
    for rel in (_DRIVER, *_IMPORTED):
        (repo / rel).write_text("# stand-in\n")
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
    return PinnedJob(job=job, calls=calls, repo=repo, tmp=tmp_path)


class TestTheCountsAreTheOwners:
    """G and R are open (Q1, Q7): the committed file refuses every step until both are set."""

    def test_the_committed_file_leaves_them_unset(self) -> None:
        text = _JOB.read_text(encoding="utf-8")
        assert text.count(_UNSET_G) == 1 and text.count(_UNSET_R) == 1

    @pytest.mark.parametrize("step", ["plan", "size", "place", "run", "compose"])
    def test_pinned_but_unset_every_step_exits_3_and_runs_nothing(
        self, pinned: PinnedJob, step: str
    ) -> None:
        """Mirror: ``test_set_the_plan_runs_with_them``, the same pinned job with them set."""
        code, calls = pinned.run(**{**PLAN_ENV, "STEP": step, "TASK": "0", "TASKS": "1"})
        assert code == 3 and calls == []

    @pytest.mark.parametrize(
        ("g", "r"),
        [("4", "owner-decides"), ("owner-decides", "400"), ("0", "400"), ("4", "0"), ("4", "4.5")],
        ids=["r_unset", "g_unset", "g_zero", "r_zero", "r_not_an_integer"],
    )
    def test_either_unset_or_not_a_count_exits_3(self, pinned: PinnedJob, g: str, r: str) -> None:
        code, calls = pinned.with_counts(g, r).run(**PLAN_ENV)
        assert code == 3 and calls == []

    def test_an_r_that_is_not_a_multiple_of_g_exits_3(self, pinned: PinnedJob) -> None:
        code, calls = pinned.with_counts("4", "402").run(**PLAN_ENV)
        assert code == 3 and calls == []

    @pytest.mark.parametrize(("g", "r", "redraws"), [("4", "400", "100"), ("1", "100", "100")])
    def test_set_the_plan_runs_with_them(
        self, pinned: PinnedJob, g: str, r: str, redraws: str
    ) -> None:
        """The plan is a real one on its four inputs, at G sets and R / G redraws a set."""
        code, calls = pinned.with_counts(g, r).run(**PLAN_ENV)
        assert code == 0 and len(calls) == 1
        call = calls[0]
        assert call[:3] == [_DRIVER, "plan", "--real"]
        for flag, value in (
            ("--registry", "/snapshot.html"),
            ("--egghosts", "/egghosts_locked.csv"),
            ("--central-plan", "/central_plan.json"),
            ("--event-set-verdict", "/event_set.json"),
            ("--sets", g),
            ("--redraws", redraws),
            ("--out", str(pinned.tmp / "out")),
        ):
            assert call[call.index(flag) + 1] == value
        # The bracket and the sizing's replicates are the driver's own (Q6), never the job's.
        assert not {"--a-max", "--sizing-steps", "--magnitude", "--c-phi"} & set(call)


class TestARefusedPlanFailsTheJob:
    """A real plan the driver refuses fails the job (2026-12-07): the egg-host file off the
    auxiliary manifest's pin, the manifest pinning none, or another sizing count, each an exit 1 of
    the driver's ``plan`` (``test_e_calibration_driver.py``, ``TestARealRunOutOfReach``). The job
    runs under ``set -o pipefail``, so the driver's status survives ``tee``: the job exits 1 and
    never logs ``finished:``, and no later step is submitted on a plan that was never written."""

    @pytest.mark.parametrize("refuses", [True, False], ids=["refused", "mirror"])
    def test_a_refused_plan_exits_1_and_does_not_finish(
        self, pinned: PinnedJob, refuses: bool
    ) -> None:
        """Mirror: the same pinned job with the driver exiting 0 exits 0 and logs ``finished:``."""
        job = pinned.with_counts("4", "400")
        if refuses:
            job = job.refusing("plan")
        code, calls = job.run(**PLAN_ENV)
        assert len(calls) == 1 and calls[0][:3] == [_DRIVER, "plan", "--real"]
        assert (code, "finished:" in job.log("plan")) == ((1, False) if refuses else (0, True))


class TestThePin:
    def test_an_unpinned_job_runs_nothing(self, pinned: PinnedJob) -> None:
        """``PRECOMMIT_SHA`` is set by editing the file at R; until then the job exits 3."""
        unpinned = PinnedJob(job=_JOB, calls=pinned.calls, repo=pinned.repo, tmp=pinned.tmp)
        code, calls = unpinned.with_counts("4", "400").run(**PLAN_ENV)
        assert code == 3 and calls == []

    @pytest.mark.parametrize("rel", [_DRIVER, _IMPORTED[1], "src/gcpsig/__init__.py"])
    def test_code_moved_since_r_runs_nothing(self, pinned: PinnedJob, rel: str) -> None:
        (pinned.repo / rel).write_text("# edited after R\n")
        code, calls = pinned.with_counts("4", "400").run(**PLAN_ENV)
        assert code == 3 and calls == []

    def test_an_untracked_module_under_src_runs_nothing(self, pinned: PinnedJob) -> None:
        (pinned.repo / "src" / "gcpsig" / "shadow.py").write_text("")
        code, calls = pinned.with_counts("4", "400").run(**PLAN_ENV)
        assert code == 3 and calls == []

    @pytest.mark.parametrize("committed", [True, False], ids=["committed", "on_disk"])
    def test_a_clone_holding_k_s_file_runs_nothing(
        self, pinned: PinnedJob, committed: bool
    ) -> None:
        """§9.5 runs before K, which writes the E it selects."""
        (pinned.repo / "configs").mkdir()
        (pinned.repo / "configs" / "registered.yaml").write_text("# K's file\n")
        if committed:
            _git(pinned.repo, pinned.tmp, "add", "-A")
            _git(pinned.repo, pinned.tmp, "commit", "-q", "-m", "K")
        code, calls = pinned.with_counts("4", "400").run(**PLAN_ENV)
        assert code == 3 and calls == []


class TestTheSteps:
    @pytest.mark.parametrize("step", ["size", "place"])
    def test_a_round_step_runs_the_driver_on_the_node_s_workers(
        self, pinned: PinnedJob, step: str
    ) -> None:
        code, calls = pinned.with_counts("4", "400").run(STEP=step)
        assert code == 0 and calls == [
            [_DRIVER, step, "--workers", "72", "--out", str(pinned.tmp / "out")]
        ]

    def test_run_needs_its_task(self, pinned: PinnedJob) -> None:
        job = pinned.with_counts("4", "400")
        code, calls = job.run(STEP="run", TASKS="4")
        assert code != 0 and calls == []
        code, calls = job.run(STEP="run", TASK="1", TASKS="4")
        assert code == 0
        call = calls[0]
        assert call[1] == "run" and call[call.index("--task") + 1] == "1"
        assert call[call.index("--tasks") + 1] == "4"

    def test_compose_reads_the_status_then_composes(self, pinned: PinnedJob) -> None:
        code, calls = pinned.with_counts("4", "400").run(STEP="compose")
        out = str(pinned.tmp / "out")
        assert code == 0 and calls == [
            [_DRIVER, "status", "--out", out],
            [_DRIVER, "compose", "--out", out],
        ]

    def test_another_step_exits_2(self, pinned: PinnedJob) -> None:
        code, calls = pinned.with_counts("4", "400").run(STEP="merge")
        assert code == 2 and calls == []

    def test_the_job_carries_the_lock_in_jobs_guards(self) -> None:
        code = _job_code()
        assert "set -euo pipefail" in code
        for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
            assert f"export {var}=1" in code
        assert "export PYTHONDONTWRITEBYTECODE=1" in code
        assert 'export PYTHONPATH="$REPO/src"' in code
        assert "realpath('$REPO/src') + os.sep" in code
        assert code.index('mkdir -p "$OUTDIR/logs"') < code.index("tee ")
