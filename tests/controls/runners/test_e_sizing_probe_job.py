"""The job that runs §9.5's sizing reach probe (``scripts/hpc/calibration/study1_e_sizing_probe.pbs``).

One submission runs ``scripts/study1_e_calibration.py``'s probe end to end: ``plan --sizing-probe``
once, the sizing round on the node's cores, then ``compose``. It runs here under bash with a
stand-in interpreter that records each call, in a stand-in repository at a stand-in pin; the driver
itself is tested in ``test_e_calibration_driver.py`` (``TestTheSizingReachProbe``).

Oracles: the exit code (3 for a refused pin or tree, 1 for a step the driver refuses), the
interpreter's recorded calls (none where the job refuses; the driver's command lines in order
where it runs), and the log's ``finished:`` line. The shared guards of every calibration job are
``tests/audit/test_calibration_guards.py``'s.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests._system_path import SYSTEM_PATH

_ROOT = Path(__file__).resolve().parents[3]
_JOB = _ROOT / "scripts" / "hpc" / "calibration" / "study1_e_sizing_probe.pbs"
_DRIVER = "scripts/study1_e_calibration.py"
_IMPORTED = (
    "scripts/study1_battery_calibration.py",
    "scripts/study1_battery_lockin.py",
    "scripts/study1_period_battery_calibration.py",
    "scripts/study1_period_rule.py",
    "scripts/study1_tree_power.py",
)
_INPUTS = {"REGISTRY": "/snapshot.html", "SNAPSHOT": "/markers.xml"}
_PIN = re.compile(r'^PRECOMMIT_SHA="([0-9a-f]{7,40})"$', re.M)


def _git(repo: Path, tmp: Path, *args: str) -> str:
    env = {"PATH": SYSTEM_PATH, "HOME": str(tmp), "GIT_CONFIG_NOSYSTEM": "1"}
    base = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    done = subprocess.run(
        [*base, *args], env=env, check=True, capture_output=True, text=True, timeout=60
    )
    return done.stdout.strip()


def _interpreter(calls: Path, *, refuses: str | None = None, pending: str | None = None) -> str:
    """A stand-in python: the import check passes; each driver call is recorded, then exits 1 on
    the step ``refuses`` names, or 4 (another round owed) on the step ``pending`` names."""
    lines = [
        "#!/bin/sh",
        'if [ "$1" = "-c" ]; then exit 0; fi',
        f"printf '%s\\n' \"$@\" >> {calls}",
        f"echo --- >> {calls}",
    ]
    if refuses is not None:
        lines.append(f'if [ "$2" = "{refuses}" ]; then echo "refused: a stand-in" >&2; exit 1; fi')
    if pending is not None:
        lines.append(f'if [ "$2" = "{pending}" ]; then exit 4; fi')
    return "\n".join(lines) + "\n"


@dataclass
class ProbeJob:
    """The job at a stand-in pin: a repository holding ``src/``, the driver and the scripts it
    imports, ``PRECOMMIT_SHA`` set to its commit, and an interpreter that records each call."""

    job: Path
    calls: Path
    repo: Path
    tmp: Path

    def interpreter(self, **behaviour: str) -> ProbeJob:
        python = self.tmp / "venv" / "bin" / "python"
        python.write_text(_interpreter(self.calls, **behaviour))
        python.chmod(0o755)
        return self

    def log(self) -> str:
        return (self.tmp / "out" / "logs" / "e_sizing_probe.log").read_text()

    def run(self, **env: str) -> tuple[int, list[list[str]]]:
        base = {
            "PATH": SYSTEM_PATH,
            "HOME": str(self.tmp),
            "GIT_CONFIG_NOSYSTEM": "1",
            "REPO": str(self.repo),
            "OUTDIR": str(self.tmp / "out"),
            "CAL_VENV": str(self.tmp / "venv"),
            **_INPUTS,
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
def probe_job(tmp_path: Path) -> ProbeJob:
    repo = tmp_path / "repo"
    (repo / "src" / "gcpsig").mkdir(parents=True)
    (repo / "src" / "gcpsig" / "__init__.py").write_text("")
    (repo / "scripts").mkdir()
    for rel in (_DRIVER, *_IMPORTED):
        (repo / rel).write_text("# stand-in\n")
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "pin"]):
        _git(repo, tmp_path, *args)
    sha = _git(repo, tmp_path, "rev-parse", "HEAD")
    text = _JOB.read_text(encoding="utf-8")
    assert len(_PIN.findall(text)) == 1
    job = tmp_path / "job.pbs"
    job.write_text(_PIN.sub(f'PRECOMMIT_SHA="{sha}"', text))
    (tmp_path / "venv" / "bin").mkdir(parents=True)
    return ProbeJob(job=job, calls=tmp_path / "calls", repo=repo, tmp=tmp_path).interpreter()


def _out(job: ProbeJob) -> str:
    return str(job.tmp / "out")


class TestTheProbeRunsEndToEnd:
    def test_plan_then_the_sizing_then_compose(self, probe_job: ProbeJob) -> None:
        code, calls = probe_job.run()
        out = _out(probe_job)
        assert code == 0 and calls == [
            [
                _DRIVER,
                "plan",
                "--sizing-probe",
                "--registry",
                "/snapshot.html",
                "--snapshot",
                "/markers.xml",
                "--out",
                out,
            ],
            [_DRIVER, "size", "--workers", "72", "--out", out],
            [_DRIVER, "compose", "--out", out],
        ]
        assert "finished:" in probe_job.log()

    def test_a_plan_already_written_is_not_planned_again(self, probe_job: ProbeJob) -> None:
        """A resubmitted job resumes: the plan is written once, and the sizing skips what is
        recorded (the driver's ``size``)."""
        (probe_job.tmp / "out").mkdir()
        (probe_job.tmp / "out" / "plan.json").write_text("{}")
        code, calls = probe_job.run()
        assert code == 0 and [c[1] for c in calls] == ["size", "compose"]

    @pytest.mark.parametrize("missing", sorted(_INPUTS))
    def test_without_its_inputs_it_runs_nothing(self, probe_job: ProbeJob, missing: str) -> None:
        code, calls = probe_job.run(**{missing: ""})
        assert code != 0 and calls == []


class TestARefusalStopsTheJob:
    """The job runs under ``set -o pipefail``, so a driver's refusal survives ``tee``: the job exits
    1, never logs ``finished:``, and runs no later step. Mirror: ``TestTheProbeRunsEndToEnd``."""

    @pytest.mark.parametrize(
        ("step", "ran"), [("plan", ["plan"]), ("size", ["plan", "size"])], ids=["plan", "size"]
    )
    def test_a_refused_step_exits_1(self, probe_job: ProbeJob, step: str, ran: list[str]) -> None:
        code, calls = probe_job.interpreter(refuses=step).run()
        assert code == 1 and [c[1] for c in calls] == ran
        assert "finished:" not in probe_job.log()

    def test_a_sizing_still_owing_a_read_does_not_compose(self, probe_job: ProbeJob) -> None:
        """The probe's one read leaves nothing owed; a size that keeps exiting 4 stops the job
        after three rounds, before compose."""
        code, calls = probe_job.interpreter(pending="size").run()
        assert code == 1 and [c[1] for c in calls] == ["plan", "size", "size", "size"]


class TestThePin:
    def test_the_committed_pin_is_a_commit(self) -> None:
        """The job is pinned to the commit holding the probe's driver
        (``tests/audit/test_calibration_guards.py`` checks it is in the history)."""
        assert len(_PIN.findall(_JOB.read_text(encoding="utf-8"))) == 1

    @pytest.mark.parametrize("rel", [_DRIVER, _IMPORTED[1], "src/gcpsig/__init__.py"])
    def test_code_moved_since_the_pin_runs_nothing(self, probe_job: ProbeJob, rel: str) -> None:
        (probe_job.repo / rel).write_text("# edited after the pin\n")
        code, calls = probe_job.run()
        assert code == 3 and calls == []

    def test_an_untracked_module_under_src_runs_nothing(self, probe_job: ProbeJob) -> None:
        (probe_job.repo / "src" / "gcpsig" / "shadow.py").write_text("")
        code, calls = probe_job.run()
        assert code == 3 and calls == []
