"""Tests for ``scripts/study1_splice_visibility.py``'s output — the basis of generator (ii)'s use
against §9's tests (``docs/phase6_diagnostics.md`` 2026-09-28).

The script's write was exclusive, so its record could not be replaced, but the refusal came after
both curves, about 175 core-hours lost on a re-run into the record's directory. The ``scripts/``
round, chunk 4a, lens 8, L6.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "study1_splice_visibility.py"


def test_the_splice_measurement_refuses_before_its_curves(tmp_path: Path) -> None:
    """``splice_visibility`` wrote exclusively, but only after both curves, about 175 core-hours
    (lens 8, L6). With its record present it now refuses before the first; were the check gone,
    the first curve would run past the timeout and the test would fail."""
    (tmp_path / "splice_visibility.json").write_text("{}")
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "OMP_NUM_THREADS": "1"}
    argv = [sys.executable, str(_SCRIPT), "--out", str(tmp_path), "--replicates", "1"]
    done = subprocess.run(argv, capture_output=True, env=env, timeout=60, check=False)
    assert done.returncode == 4
    assert (tmp_path / "splice_visibility.json").read_text() == "{}"
