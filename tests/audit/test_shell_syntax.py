"""Every shell job under ``scripts/`` parses.

**Why this file exists.** On 2026-11-12 the second study's §15 roster-estimator measurement's
array job (Atlas ``1040436[]``) waited about an hour in the queue and then failed in one second on
all four subjobs: ``line 65: unexpected EOF while looking for matching `"'``. The cause was an apostrophe in a guard's message,
``: "${N_SUBJOBS:?N_SUBJOBS not set (the array's size)}"``. Inside double quotes, bash's parser still
reads a single quote in a ``${VAR:?word}`` word as opening a quoted string, so it read to the end of
the file looking for the match. ``tests/audit/test_calibration_guards.py`` reads these files with
regular expressions and passed; nothing had asked bash itself. Of 118 job files at the time, this
was the only one that failed to parse.

**The oracle is bash's own parser** (``bash -n``: read and parse, execute nothing). The
control case below is the exact shape of the 2026-11-12 defect, so the gate cannot go green by never
running bash.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
_JOBS = sorted(
    p.relative_to(_ROOT).as_posix()
    for pattern in ("*.pbs", "*.sh")
    for p in (_ROOT / "scripts").rglob(pattern)
)
_BASH = shutil.which("bash")

pytestmark = pytest.mark.skipif(_BASH is None, reason="bash is not on PATH")


def _parses(source: str) -> subprocess.CompletedProcess[str]:
    assert _BASH is not None
    return subprocess.run(
        [_BASH, "-n"], input=source, capture_output=True, text=True, check=False, timeout=30
    )


def test_the_job_list_holds_study_one_s_jobs() -> None:
    """The glob found the job files; an empty parametrisation would pass vacuously.

    Its member was the job of the 2026-11-12 defect until 2026-12-06, when that pin moved to a
    private test file with the job (the repository split, step 1); measured that day, 123 of the
    183 job files are Study 1's or shared.
    """
    assert len(_JOBS) >= 100
    assert "scripts/hpc/calibration/study1_calibration.pbs" in _JOBS


@pytest.mark.parametrize("job", _JOBS)
def test_job_parses(job: str) -> None:
    """``bash -n`` accepts the job file."""
    result = _parses((_ROOT / job).read_text(encoding="utf-8"))
    assert result.returncode == 0, result.stderr


def test_the_2026_11_12_defect_fails_to_parse() -> None:
    """Control: an apostrophe inside a double-quoted ``${VAR:?word}`` is rejected by the oracle."""
    broken = ': "${N:?N not set (the array\'s size)}"\necho done\n'
    assert _parses(broken).returncode != 0
    assert _parses(broken.replace("array's size", "size of the array")).returncode == 0
