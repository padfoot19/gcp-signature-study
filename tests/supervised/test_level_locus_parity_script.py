"""Tests for ``scripts/study1_level_locus_parity.py``'s output — the basis of §7.6's rebuild
(``docs/phase6_diagnostics.md`` 2026-09-17, its second entry, 2026-09-18 third entry).

The script wrote ``results/level_locus_parity_2026-09-17/<subcommand>.json`` under the working
directory with no existence check. Those files are the dated record and its only copy
(``results/`` is ignored), and at HEAD three of the five no longer reproduce (its "Runs at"
block), so a re-run from the repository root replaced the record with different numbers. The
``scripts/`` round, chunk 4a, lens 3, I3.
"""

from __future__ import annotations

import hashlib
import importlib.util
import math
import os
import subprocess
import sys
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "study1_level_locus_parity.py"
_RECORD = Path("results") / "level_locus_parity_2026-09-17" / "xor.json"


def _xor(cwd: Path) -> int:
    """``xor`` is the cheapest subcommand (about 3 s): pure NumPy, no ``gcpsig`` call."""
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "OMP_NUM_THREADS": "1"}
    argv = [sys.executable, str(_SCRIPT), "xor"]
    return subprocess.run(argv, cwd=cwd, capture_output=True, env=env, check=False).returncode


def test_a_re_run_does_not_replace_the_dated_record(tmp_path: Path) -> None:
    """The control first: with no record, ``xor`` writes one. Then the same command refuses,
    with the refusal's status (not a crash's 1), and the record's bytes are unchanged."""
    assert _xor(tmp_path) == 0
    record = tmp_path / _RECORD
    before = hashlib.md5(record.read_bytes()).hexdigest()
    assert _xor(tmp_path) == 4
    assert hashlib.md5(record.read_bytes()).hexdigest() == before


def test_an_odd_event_count_is_refused_before_the_harness_runs(tmp_path: Path) -> None:
    """The sign-mixed push splits the events half up, half down with ``//``: at 451 it pulled 450
    windows where the record states 451 (lens 8, L7). Refused at once, with the CLI's status."""
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "OMP_NUM_THREADS": "1"}
    argv = [sys.executable, str(_SCRIPT), "harness", "--n-event", "451", "--workers", "1"]
    done = subprocess.run(argv, cwd=tmp_path, capture_output=True, env=env, timeout=60, check=False)
    assert done.returncode == 2
    assert not (tmp_path / "results").exists()


def test_the_pushes_are_sized_off_the_anchor(monkeypatch: pytest.MonkeyPatch) -> None:
    """The GCP-scale pushes follow Z₀ where the anchor defines it (the ``controls/`` round, R4).

    The script re-typed ``Z0 = 0.334`` beside its import of the anchor, so an amendment of Z₀ would
    have moved the runner's pushes and ρ_w here but not this split's two pushes. Oracle: the
    relations the docstrings state, ``√N·δ·√T = Z₀`` and ``m²·√(T/2) = Z₀`` at N = 30, T = 900.
    """
    import gcpsig.controls.anchor as anchor

    monkeypatch.setattr(anchor, "GCP_ANCHOR_Z0", 0.30)
    monkeypatch.setattr(sys, "path", list(sys.path))
    spec = importlib.util.spec_from_file_location("_level_locus_parity_under_test", _SCRIPT)
    assert spec is not None and spec.loader is not None
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    assert script.delta_mean_z_matched() == pytest.approx(0.30 / (math.sqrt(30) * 30.0), rel=1e-14)
    assert script.delta_netvar_matched() == pytest.approx(
        math.sqrt(0.30 / math.sqrt(450.0)) / math.sqrt(30), rel=1e-14
    )
