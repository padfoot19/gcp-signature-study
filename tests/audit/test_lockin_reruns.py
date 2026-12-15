"""The calibration-folder jobs that run again at the registration commit R, run under bash.

Six jobs in ``scripts/hpc/calibration/`` compute verdicts the lock-in gate reads
(``test_calibration_guards.SET_AT_R``). The gate refuses a verdict whose source files are not R's, so
each waits for R: ``PRECOMMIT_SHA`` is ``set-at-R`` until the file is edited. ``test_calibration_guards``
reads the files; here each runs with a stand-in interpreter that records its calls, as it stands and
pinned to a stand-in R.

Oracles: exit 3 and no call before R; the calls at a stand-in R, where each job's guards must pass;
and, for the two real-scan jobs, the block table the production script prints.
"""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests._system_path import SYSTEM_PATH
from tests.audit.test_calibration_guards import SET_AT_R

_ROOT = Path(__file__).resolve().parents[2]
_CAL = _ROOT / "scripts" / "hpc" / "calibration"
_SCAN = "scripts/study1_phase4_scan_run.py"

#: Each job's driver, and the variables its own header passes it.
JOBS: dict[str, tuple[str, dict[str, str]]] = {
    "study1_genuineness_validation.pbs": (
        "scripts/study1_genuineness_validation.py",
        {"EVENT_SET": "event_set.json"},
    ),
    "study1_mask_family_validation_vanda.pbs": (
        "scripts/study1_mask_family_validation.py",
        {"STEP": "compose"},
    ),
    "study1_phase4_control_run.pbs": (
        "scripts/study1_phase4_control_run.py",
        {"STAGE": "1", "INDEX": "0"},
    ),
    "study1_phase4_recall_run.pbs": (_SCAN, {"STEP": "emitfit", "ARCHIVES": "archives"}),
    "study1_phase4_scan_run.pbs": (_SCAN, {"STEP": "emitfit", "ARCHIVES": "archives"}),
    "study1_xor_verdict.pbs": ("scripts/study1_xor_verdict.py", {}),
}


def _git(repo: Path, home: Path, *args: str) -> str:
    env = {"PATH": SYSTEM_PATH, "HOME": str(home), "GIT_CONFIG_NOSYSTEM": "1"}
    base = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    done = subprocess.run(
        [*base, *args], env=env, check=True, capture_output=True, text=True, timeout=60
    )
    return done.stdout.strip()


@dataclass
class Host:
    """A stand-in clone with ``src/`` and the drivers, and an interpreter that records each call and
    prints the real block table for ``blocks``."""

    tmp: Path
    sha: str

    def run(self, name: str, *, pin: str | None = None, **env: str) -> tuple[int, list[list[str]]]:
        """Run the job, ``set-at-R`` replaced by ``pin`` if given: its status and the calls."""
        calls = self.tmp / "calls"
        calls.unlink(missing_ok=True)
        text = (_CAL / name).read_text(encoding="utf-8")
        if pin is not None:
            assert text.count('PRECOMMIT_SHA="set-at-R"') == 1
            text = text.replace('PRECOMMIT_SHA="set-at-R"', f'PRECOMMIT_SHA="{pin}"')
        job = self.tmp / name
        # `time` and Vanda's `module` are the host's; a minimal one has neither.
        job.write_text("module () { :; }\n" + text.replace("/usr/bin/time -v ", ""))
        done = subprocess.run(
            ["bash", str(job)],
            env={
                "PATH": SYSTEM_PATH,
                "HOME": str(self.tmp),
                "GIT_CONFIG_NOSYSTEM": "1",
                "REPO": str(self.tmp / "repo"),
                "OUTDIR": str(self.tmp / "out"),
                "OUT": str(self.tmp / "out"),
                "CAL_VENV": str(self.tmp / "venv"),
                "PY": str(self.tmp / "venv" / "bin" / "python"),
                **env,
            },
            cwd=self.tmp,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        text = calls.read_text() if calls.exists() else ""
        return done.returncode, [
            c.strip("\n").split("\n") for c in text.split("---\n") if c.strip()
        ]


@pytest.fixture(scope="module")
def block_table() -> str:
    """The table the production script prints for the registered main set."""
    done = subprocess.run(
        [sys.executable, str(_ROOT / _SCAN), "blocks"],
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    return done.stdout


@pytest.fixture
def host(tmp_path: Path, block_table: str) -> Host:
    repo = tmp_path / "repo"
    (repo / "src" / "gcpsig").mkdir(parents=True)
    (repo / "src" / "gcpsig" / "__init__.py").write_text("")
    (repo / "scripts").mkdir()
    for driver, _ in JOBS.values():
        (repo / driver).write_text("# stand-in\n")
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "R"]):
        _git(repo, tmp_path, *args)
    (tmp_path / "blocks.txt").write_text(block_table)
    venv = tmp_path / "venv" / "bin"
    venv.mkdir(parents=True)
    (venv / "python").write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "-c" ]; then exit 0; fi\n'
        f'if [ "$2" = blocks ]; then cat "{tmp_path}/blocks.txt"; exit 0; fi\n'
        f'printf \'%s\\n\' "$@" >> "{tmp_path}/calls"\n'
        f'echo --- >> "{tmp_path}/calls"\n'
    )
    (venv / "python").chmod(0o755)
    return Host(tmp_path, _git(repo, tmp_path, "rev-parse", "HEAD"))


def test_every_rerun_is_run_here() -> None:
    assert set(JOBS) == SET_AT_R


@pytest.mark.parametrize("name", sorted(JOBS))
def test_before_r_the_job_runs_nothing(host: Host, name: str) -> None:
    """The file as committed. Its mirror is the next test, the same request at a stand-in R."""
    if 'PRECOMMIT_SHA="set-at-R"' not in (_CAL / name).read_text(encoding="utf-8"):
        pytest.skip(f"{name} is pinned: R has been set")
    assert host.run(name, **JOBS[name][1]) == (3, [])


@pytest.mark.parametrize("name", sorted(JOBS))
def test_a_pin_that_is_a_name_runs_nothing(host: Host, name: str) -> None:
    """``HEAD`` is every clone's ancestor and equals its code, so git's own guards would pass any
    commit: only the pin's form refuses it."""
    assert host.run(name, pin="HEAD", **JOBS[name][1]) == (3, [])


@pytest.mark.parametrize("name", sorted(JOBS))
def test_at_r_the_job_runs_its_driver(host: Host, name: str) -> None:
    driver, env = JOBS[name]
    code, calls = host.run(name, pin=host.sha, **env)
    assert code == 0 and calls and {c[0] for c in calls} == {driver}


@pytest.mark.parametrize("name", sorted(JOBS))
def test_at_r_an_edited_driver_runs_nothing(host: Host, name: str) -> None:
    driver, env = JOBS[name]
    (host.tmp / "repo" / driver).write_text("# edited after R\n")
    assert host.run(name, pin=host.sha, **env) == (3, [])


class TestTheScanBlocks:
    """Which of the scan array's blocks each job takes. Both typed the 5,479-day main set's indices
    until 2026-12-15: on today's table the fidelity job refused most of its third replicate, and the
    recall job scanned that replicate's blocks and left most of its own."""

    @staticmethod
    def _replicate_of(table: str) -> dict[int, int]:
        rows = [line.split() for line in table.splitlines() if " rep " in line]
        return {int(row[0]): int(row[2]) for row in rows}

    def test_the_two_jobs_take_every_block_once(self, host: Host, block_table: str) -> None:
        """Oracle: the production script's table. Replicates 0-2 are (a-iv)'s and 3 the recall
        replicate (``phase4_scan_run``), and every block is one job's."""
        replicate = self._replicate_of(block_table)
        assert sorted(replicate) == list(range(len(replicate))) and len(replicate) >= 4
        taken: dict[str, set[int]] = {}
        for name in ("study1_phase4_scan_run.pbs", "study1_phase4_recall_run.pbs"):
            taken[name] = set()
            for index in (*replicate, len(replicate)):
                env = {"STEP": "scan", "ARCHIVES": "archives", "PBS_ARRAY_INDEX": str(index)}
                code, calls = host.run(name, pin=host.sha, **env)
                scans = [c for c in calls if c[1] == "scan"]
                assert (code, len(scans)) in {(0, 1), (2, 0)}
                if scans:
                    assert scans[0][scans[0].index("--index") + 1] == str(index)
                    taken[name].add(index)
        assert taken["study1_phase4_scan_run.pbs"] == {i for i, r in replicate.items() if r < 3}
        assert taken["study1_phase4_recall_run.pbs"] == {i for i, r in replicate.items() if r == 3}

    @pytest.mark.parametrize(
        ("index", "code", "replicates"),
        [(None, 0, ["0", "1", "2"]), ("0", 0, ["0"]), ("2", 0, ["2"]), ("3", 2, None)],
    )
    def test_emitting_as_an_array_takes_one_replicate_a_subjob(
        self, host: Host, index: str | None, code: int, replicates: list[str] | None
    ) -> None:
        """Without an index the step does (a-iv)'s three; with one, that one; and never the recall
        replicate, whose plants need the calendar this job does not pass."""
        env = {"STEP": "emitfit", "ARCHIVES": "archives"}
        if index is not None:
            env["PBS_ARRAY_INDEX"] = index
        status, calls = host.run("study1_phase4_scan_run.pbs", pin=host.sha, **env)
        done = {c[1]: c[c.index("--replicates") + 1 :] for c in calls if "--replicates" in c}
        expected = {} if replicates is None else {"emit": replicates, "fit": replicates}
        assert (status, done) == (code, expected)

    @pytest.mark.parametrize(
        ("name", "replicates"),
        [("study1_phase4_scan_run.pbs", {0, 1, 2}), ("study1_phase4_recall_run.pbs", {3})],
    )
    def test_the_header_submits_those_blocks(
        self, block_table: str, name: str, replicates: set[int]
    ) -> None:
        """The array a person copies from the header is the job's blocks on today's table."""
        own = [i for i, r in self._replicate_of(block_table).items() if r in replicates]
        assert f"qsub -J {min(own)}-{max(own)} -v STEP=scan" in (_CAL / name).read_text("utf-8")
