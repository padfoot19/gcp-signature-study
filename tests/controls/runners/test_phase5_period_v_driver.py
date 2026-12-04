"""``scripts/study1_phase5_period_v.py``: Phase 5's period reading against period-wide generator (v).

Oracles: generator (v)'s covariance, unit variances and pair correlations sᵢ·sⱼ·ρ, read back from
long draws; a set run through production's readers on three events of a calendar built here, its
record's counts against the events' own tiles and its p a p; and the seed, the same set drawn twice.
"""

from __future__ import annotations

import importlib.util
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest

from gcpsig.controls.runners import period_floors as pf

_SCRIPT = Path(__file__).parents[3] / "scripts" / "study1_phase5_period_v.py"


def _driver() -> ModuleType:
    name = "study1_phase5_period_v"
    spec = importlib.util.spec_from_file_location(name, _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


pv = _driver()


def test_generator_v_has_unit_variances_and_sign_balanced_pair_correlations() -> None:
    rng = np.random.default_rng(3)
    signs = np.array([1.0, 1.0, -1.0, -1.0, 0.0])
    rho = 0.3
    z = pv.draw_v(np.full(200_000, rho), signs, rng)
    corr = np.corrcoef(z.T)
    want = np.outer(signs, signs) * rho
    np.fill_diagonal(want, 1.0)
    assert np.allclose(z.var(axis=0), 1.0, atol=0.01)
    assert np.allclose(corr, want, atol=0.01)
    # Balanced signs: the egg sum carries no common factor, the aggregate's variance is N(1 − ρ) + 1·ρ·0.
    total = z[:, :4].sum(axis=1)
    assert total.var() == pytest.approx(4 * (1 - rho), rel=0.02)


def test_at_rho_zero_the_draw_is_independent_standard_normal() -> None:
    z = pv.draw_v(np.zeros(100_000), np.array([1.0, -1.0, 1.0]), np.random.default_rng(4))
    assert np.allclose(np.corrcoef(z.T), np.eye(3), atol=0.01)


def _events(n: int = 3) -> tuple[pf.EventTiles, ...]:
    out = []
    for k in range(n):
        tiles = 2 + k
        registered = np.zeros((tiles, pf.TILE), dtype=np.bool_)
        registered[:, : pf.TILE // 2] = True
        start = datetime(2005, 1, 1 + 7 * k, tzinfo=UTC)
        out.append(
            pf.EventTiles(
                event_id=k + 1,
                registered_seconds=int(registered.sum()),
                starts=tuple(start + timedelta(seconds=pf.TILE * i) for i in range(tiles)),
                registered=registered,
            )
        )
    return tuple(out)


def test_a_set_runs_through_production_s_readers_and_is_its_seed_s(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events = _events()
    monkeypatch.setitem(pv._WORKER, "events", events)
    monkeypatch.setitem(pv._WORKER, "n", 8)
    monkeypatch.setitem(pv._WORKER, "b", 99)
    record = pv.run_set(9.0, 0)
    assert record["blocks"] == 3 and record["tiles"] == 2 + 3 + 4
    assert 0.0 < record["p"] <= 1.0
    again = pv.run_set(9.0, 0)
    assert (again["p"], again["statistic"]) == (record["p"], record["statistic"])
    other = pv.run_set(9.0, 1)
    assert other["statistic"] != record["statistic"]


def test_provenance_names_the_script_and_the_gcpsig_it_imported() -> None:
    import hashlib

    import gcpsig

    got = pv.provenance()
    assert got["script_sha256"] == hashlib.sha256(_SCRIPT.read_bytes()).hexdigest()
    assert got["gcpsig"] == str(Path(gcpsig.__file__).resolve().parent)
    assert got["seed"] == pv.SEED
