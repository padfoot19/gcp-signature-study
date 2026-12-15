"""Each job that runs after the registration commit R finds git on both kinds of Vanda node.

Every such job checks its clone against R with git before it computes, and stops without it. The
paid nodes take git from the module ``git/2.40.0`` (2026-11-14); every job that has run on the
free-queue nodes, which have none of their own, took it from ``git/2.45.1-GCCcore-13.3.0``. Until
2026-12-16 eighteen of these jobs tried the first alone, and one of them stopped if it was missing.

Oracle: whether git is found. The job's own lines, from the first that names git to the one that
gives up without it, run here under bash on a stand-in node that has no git and holds one module.
``module`` is a shell function, as the cluster's is. Two jobs name no module: they run on Atlas,
whose nodes have git.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tests._system_path import SYSTEM_PATH

_HPC = Path(__file__).resolve().parents[2] / "scripts" / "hpc"
_PAID = "git/2.40.0"
_FREE = "git/2.45.1-GCCcore-13.3.0"
_ATLAS = {"study1_genuineness_validation.pbs", "study1_xor_verdict.pbs"}
_GIT_LINE = re.compile(r"^(module load git|command -v git)")


def _jobs() -> dict[str, str]:
    texts = {p.name: p.read_text(encoding="utf-8") for p in sorted(_HPC.rglob("*.pbs"))}
    return {n: t for n, t in texts.items() if 'PRECOMMIT_SHA="set-at-R"' in t}


JOBS = _jobs()
VANDA = sorted(set(JOBS) - _ATLAS)


def _finds_git(name: str, held: str, tmp: Path) -> bool:
    """Whether ``name``'s git lines leave git on PATH where ``held`` is the one module there is."""
    lines = [x for x in JOBS[name].splitlines() if _GIT_LINE.match(x)]
    assert lines and "FATAL" in lines[-1], f"{name} does not stop without git"
    tools, module = tmp / "tools", tmp / "module"
    for directory, programs in ((tools, ("bash", "tee")), (module, ("git",))):
        directory.mkdir()
        for program in programs:
            found = shutil.which(program, path=SYSTEM_PATH)
            assert found is not None
            (directory / program).symlink_to(found)
    script = "\n".join(
        [
            "set -euo pipefail",
            f'module() {{ [ "$2" = "{held}" ] && export PATH="$PATH:{module}"; }}',
            "LOG=/dev/null",
            *lines,
            "git --version",
        ]
    )
    done = subprocess.run(
        [str(tools / "bash"), "-c", script],
        env={"PATH": str(tools)},
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    return done.returncode == 0 and done.stdout.startswith("git version")


def test_the_jobs_are_the_ones_that_wait_for_r() -> None:
    assert set(JOBS) >= _ATLAS
    assert len(VANDA) >= 22
    assert {"study1_battery_lockin.pbs", "study1_phase3_run.pbs"} <= set(VANDA)


@pytest.mark.parametrize("name", VANDA)
def test_a_free_queue_node_gives_the_job_git(name: str, tmp_path: Path) -> None:
    assert _finds_git(name, _FREE, tmp_path)


@pytest.mark.parametrize("name", [n for n in VANDA if _PAID in JOBS[n]])
def test_a_paid_node_gives_the_job_git(name: str, tmp_path: Path) -> None:
    assert _finds_git(name, _PAID, tmp_path)


@pytest.mark.parametrize("name", VANDA)
def test_a_node_whose_modules_hold_no_git_stops_the_job(name: str, tmp_path: Path) -> None:
    assert not _finds_git(name, "git/0.0", tmp_path)
