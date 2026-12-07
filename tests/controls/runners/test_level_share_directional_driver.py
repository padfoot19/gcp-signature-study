"""``scripts/study1_level_share_directional.py`` through ``main``, its own entry point.

The script is the §7.6 recalibration's measurement of a directional effect's level shares. The
calibration job's stage 8 (``scripts/hpc/calibration/study1_calibration.pbs``) and the level-5
tail job (``study1_level_share_tail.pbs``) run it, and ``study1_level_locus_parity`` imports it.
It writes a dated measurement and gates nothing. This is a smoke test at the smallest real-shaped
input: the real geometry (T = 900 s, 30 eggs, τ_s = 3, depth 5), two replicates of one cell, a
handful of windows, and B = 20.

Oracles:

- the file ``main`` writes is the script's ``_run_cell`` on the cell its arguments name, built by
  hand here (its wall time aside);
- every replicate's level MMD² sum to its total, the decomposition's own identity (§5.1 Test B),
  and the shares of a replicate with a positive total sum to one.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

_PATH = Path(__file__).resolve().parents[3] / "scripts" / "study1_level_share_directional.py"
_LABEL = "(i)mean_shift_1.0sigma"
_SEED = 12_345  # not RNG_SEED, so a run that dropped --seed is told apart


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_level_share_directional_main", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # A dataclass resolves its module through sys.modules while it is built.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


script = _load()


@pytest.fixture(scope="module")
def written(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    out = tmp_path_factory.mktemp("directional") / "shares.json"
    argv = [str(_PATH), "--workers", "1", "--n-replicates", "2", "--n-event", "2"]
    argv += ["--n-baseline", "3", "--b", "20", "--seed", str(_SEED), "--only", _LABEL]
    argv += ["--emit-per-replicate", "--out", str(out)]
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(sys, "argv", argv)
        script.main()
    doc: dict[str, Any] = json.loads(out.read_text(encoding="utf-8"))
    return doc


def test_main_writes_the_cell_its_arguments_name(written: dict[str, Any]) -> None:
    cell = script._Cell(
        _LABEL, "mean_shift", 1.0, n_event=2, n_baseline=3, n_sim=2, b=20, seed=_SEED
    )
    want = script._run_cell(cell, 1, emit_per_replicate=True)
    (got,) = written["cells"]
    got.pop("wall_seconds")
    want.pop("wall_seconds")
    assert got == json.loads(json.dumps(want))


def test_each_replicate_s_levels_sum_to_its_total(written: dict[str, Any]) -> None:
    (cell,) = written["cells"]
    for c in script.C_VALUES:
        rows = cell[f"per_replicate_c{c}"]
        assert len(rows) == 2
        for row in rows:
            assert len(row["levels"]) == script.DEPTH
            assert sum(row["levels"]) == pytest.approx(row["total"], rel=1e-9, abs=1e-15)
            # A shift of one sigma keeps every replicate's total positive, so no share vector
            # is the all-zero one Test B returns for a degenerate total.
            assert row["total"] > 0.0
            assert sum(row["shares"]) == pytest.approx(1.0, rel=1e-9)
