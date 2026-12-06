"""The battery run's job file (``scripts/hpc/battery/study1_battery_run.pbs``).

Oracles: the post-lock jobs' guards, as the supplementaries' job carries them
(``tests/supervised/test_supplementaries_run.py``); and the job's own refusals, by running it under
``bash`` with the scheduler's variables set and nothing else of a node: the shipped file refuses
before anything (its commit is not pinned), and a pinned copy refuses one rater's sheet without the
other's before it reaches the clone, while both or neither reach it.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

JOB = Path(__file__).parents[2] / "scripts" / "hpc" / "battery" / "study1_battery_run.pbs"


def _code() -> str:
    text = JOB.read_text(encoding="utf-8")
    return "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))


def test_the_job_carries_the_post_lock_guards() -> None:
    code = _code()
    assert "set -euo pipefail" in code and "DRIVER=scripts/study1_battery_run.py" in code
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        assert f"export {var}=1" in code
    assert 'export PYTHONPATH="$REPO/src"' in code
    assert 'PRECOMMIT_SHA="set-at-R"' in code
    assert 'git merge-base --is-ancestor "$PRECOMMIT_SHA" HEAD' in code
    assert 'git diff --quiet "$PRECOMMIT_SHA" HEAD -- src "$DRIVER"' in code
    assert 'git diff --quiet HEAD -- src "$DRIVER"' in code
    assert 'REGISTERED="${REGISTERED:-configs/registered.yaml}"' in code
    assert "git ls-files --error-unmatch configs/registered.yaml" in code
    assert "git diff --quiet HEAD -- configs/registered.yaml" in code
    assert '--registered "$REGISTERED"' in code
    assert ': "${PHASE1_VERDICT:?set PHASE1_VERDICT' in code
    assert '--phase3-record "$PHASE3_RECORD"' in code
    assert ': "${PHASE5_RECORD:?set PHASE5_RECORD' in code
    assert '--phase5-record "$PHASE5_RECORD"' in code
    assert '--egghosts "$EGGHOSTS"' in code and '--raster "$RASTER"' in code
    assert ': "${ERA_VERDICT:?set ERA_VERDICT' in code
    assert (
        'KIND_ARGS=(--real --phase1-verdict "$PHASE1_VERDICT" --era-verdict "$ERA_VERDICT")' in code
    )
    assert "KIND_ARGS=(--synthetic-stand-in)" in code and '"${KIND_ARGS[@]}"' in code


def _run(job: Path, tmp_path: Path, **extra: str) -> subprocess.CompletedProcess[str]:
    env = {
        "PATH": os.environ["PATH"],
        "REPO": str(tmp_path / "no-clone"),
        "PROCESSED": "p",
        "REGISTRY": "r",
        "PHASE3_RECORD": "p3",
        "PHASE5_RECORD": "p5",
        "EGGHOSTS": "e",
        "RASTER": "g",
        "KIND": "dry",
        **extra,
    }
    return subprocess.run(
        ["bash", str(job)], env=env, cwd=tmp_path, capture_output=True, text=True, timeout=60
    )


def test_the_shipped_job_refuses_before_anything_until_r_is_pinned(tmp_path: Path) -> None:
    run = _run(JOB, tmp_path)
    assert run.returncode == 3 and "PRECOMMIT_SHA" in run.stdout


@pytest.fixture
def pinned(tmp_path: Path) -> Path:
    """The job with a commit pinned, as R's edit pins it."""
    job = tmp_path / "pinned.pbs"
    text = JOB.read_text(encoding="utf-8")
    assert text.count('PRECOMMIT_SHA="set-at-R"') == 1
    job.write_text(text.replace('PRECOMMIT_SHA="set-at-R"', f'PRECOMMIT_SHA="{"a" * 40}"'), "utf-8")
    return job


_ALL_THREE = {"CODING_LOCKED": "l.csv", "CODING_FIRST": "a.csv", "CODING_SECOND": "b.csv"}


def test_a_coding_file_without_the_other_two_is_refused_before_the_clone(
    pinned: Path, tmp_path: Path
) -> None:
    # Each one alone, and each pair without the third.
    some = [{k: v} for k, v in _ALL_THREE.items()]
    some += [{k: v for k, v in _ALL_THREE.items() if k != left} for left in _ALL_THREE]
    for given in some:
        run = _run(pinned, tmp_path, **given)
        # The job's own refusal (exit 3), not a shell error on the way past it.
        assert run.returncode == 3 and "no-clone" not in run.stderr


@pytest.mark.parametrize("unset", ["PHASE3_RECORD", "PHASE5_RECORD", "EGGHOSTS", "RASTER"])
def test_each_record_and_input_is_required_before_the_clone(
    pinned: Path, tmp_path: Path, unset: str
) -> None:
    run = _run(pinned, tmp_path, **{unset: ""})
    assert run.returncode != 0 and unset in run.stderr and "no-clone" not in run.stderr


@pytest.mark.parametrize("coding", [{}, _ALL_THREE], ids=["none", "all three"])
def test_all_three_coding_files_or_none_reach_the_clone(
    pinned: Path, tmp_path: Path, coding: dict[str, str]
) -> None:
    run = _run(pinned, tmp_path, **coding)
    assert run.returncode not in (0, 3) and "no-clone" in run.stderr
