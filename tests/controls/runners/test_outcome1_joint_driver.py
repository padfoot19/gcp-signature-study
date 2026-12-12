"""The joint Outcome-1 run (``scripts/study1_outcome1_joint.py``).

Oracles, by part:

- **The archive**: each block drawn by hand from the seed the docstring names; Z_c = √(1 + a)·Z₀
  typed by hand; the eggs' sum against Z_c, and their correlation against generator (ii)'s ρ.
- **The plant**: the excess summed second by second over the segments, exactly zero off them.
- **Phase 4 against Phase 3**: production's ``monomial_block_sums`` on the network z a Phase-3 read
  derives its eggs from, block by block.
- **The geometry**: production's ``schedule_tile_starts``, ``centred_window_start`` and
  ``shadow_weeks`` called here on the test's own occupancy; every baseline week's read checked
  against the windows second by second; the plan refused where production's tiles move.
- **The source**: the archive read directly at the geometry's places; the baselines' features by
  the tree's own ``window_features`` on windows read here.
- **The reading rule**: counts worked by hand on hand-built records, the real 400-replicate task
  table written in the order its packs deal it; each V check failed by one fault of its own.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import math
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import timedelta
from functools import partial
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd
import pytest

from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.controls.phase4_control_run import MAIN_SET_START
from gcpsig.controls.phase4_knn_archives import monomial_block_sums
from gcpsig.controls.runners._verdict import blobs_at
from gcpsig.eventset.matching import Occupancy
from gcpsig.paths.polynomial_feature import feature_span
from gcpsig.paths.window import centred_window_start
from gcpsig.supervised import period_rule as pr
from tests._system_path import SYSTEM_PATH

_ROOT = Path(__file__).parents[3]
_PATH = _ROOT / "scripts" / "study1_outcome1_joint.py"

F64 = npt.NDArray[np.float64]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_outcome1_joint", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_outcome1_joint"] = module
    spec.loader.exec_module(module)
    return module


driver = _load()
ptree = driver.ptree
tree = driver.tree
N = driver.N_EGGS
DAY = 86_400
WEEK = 7 * DAY
N_DAYS = 380
T0 = pd.Timestamp(MAIN_SET_START)
LABELS = ("start-60s", "start+60s", "duration*0.75", "duration*1.25")


def _w(event: int, day: float, seconds: int) -> EventWindow:
    start = T0 + pd.Timedelta(seconds=round(day * DAY))
    return EventWindow(event, start, start + pd.Timedelta(seconds=seconds))


#: Events on the first 380 days, two calendar years (a gate leaves a year out): two that overlap
#: (1 and 2), one of two windows (3), a short one (4), one (5) whose nearer weeks the rejected
#: windows below fill, so it has four shadows, and two in 2001 (6 and 7).
CALENDAR = [
    _w(1, 50.5, 1_800),
    _w(2, 50.5 + 600 / DAY, 1_200),
    _w(3, 64.25, 2_000),
    _w(3, 65.25, 3_600),
    _w(4, 71.125, 600),
    _w(5, 85.75, 2_700),
    _w(6, 367.4, 1_800),
    _w(7, 371.6, 900),
]
REJECTED = [_w(90, 85.75 + 7 * k, 2_700) for k in (-4, -3, -2, -1, 1, 2, 3, 4)]


@pytest.fixture
def raw(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict[str, Any]:
    """The driver's plan on :data:`CALENDAR`, 380 days, four replicates, B = 199."""
    monkeypatch.setattr(driver, "load_main_set_calendar", lambda path: list(CALENDAR))
    monkeypatch.setattr(driver, "load_calendar", lambda path: (list(CALENDAR), list(REJECTED)))
    path = tmp_path / "calendar.json"
    path.write_text("{}", encoding="utf-8")
    plan: dict[str, Any] = driver.plan_json(path, replicates=4, n_days=N_DAYS)
    plan["geometry"]["B"] = 199
    return plan


def _s(t: Any) -> int:
    seconds: float = (t - T0).total_seconds()
    return round(seconds)


# --------------------------------------------------------------------------------------
# The archive and the plant
# --------------------------------------------------------------------------------------


def test_any_second_is_drawn_again_alike_from_its_block_s_own_seed() -> None:
    archive = driver.Archive(3)
    lead = driver.KEY_LEAD

    def block(tag: int, b: int, shape: Any) -> F64:
        seq = np.random.SeedSequence([2026120741, tag, 3, b + lead])
        out: F64 = np.random.default_rng(seq).standard_normal(shape)
        return out

    z = archive.z0(-2, 4)
    assert np.array_equal(z, np.concatenate([block(1, b, 300) for b in range(-2, 2)]))
    eps = archive.eps(7, 2)
    assert np.array_equal(eps, np.concatenate([block(2, b, (300, N)) for b in (7, 8)]))
    # A read across blocks is the same seconds as the blocks drawn whole.
    z_net, a = driver.network_z(archive, driver.Plant([]), 7 * 300 + 17, 450)
    assert np.array_equal(z_net, archive.z0(7, 2)[17:467]) and not a.any()
    assert archive.z0(-lead, 1).size == 300
    with pytest.raises(ValueError):
        archive.z0(-lead - 1, 1)


def test_a_plant_adds_where_segments_overlap_and_is_exactly_zero_off_them() -> None:
    segments = [(10, 400, 0.1), (300, 700, 0.2), (1_000, 1_650, 0.3), (1_600, 1_700, 0.7)]
    plant = driver.Plant(segments)
    t = np.arange(-50, 2_000)
    by_hand = np.array([sum(v for a, b, v in segments if a <= s < b) for s in t])
    got = plant.excess(-50, t.size)
    assert np.allclose(got, by_hand, rtol=1e-15, atol=0.0)
    assert np.all(got[by_hand == 0.0] == 0.0)
    assert set(plant.blocks(7).tolist()) == {
        int(s) // 300 for s in t[by_hand > 0] if 0 <= s < 2_100
    }
    assert plant.blocks(4).tolist() == [0, 1, 2, 3]
    with pytest.raises(ValueError):
        driver.Plant([(5, 5, 0.1)])


def test_the_eggs_sum_to_the_cell_s_network_z_and_correlate_at_its_rho() -> None:
    archive = driver.Archive(0)
    rho = 0.3
    first, n = 1_234, 60_000
    plant = driver.Plant([(first, first + n, (N - 1) * rho)])
    sums, miss = driver.egg_trial_sums(archive, plant, first, n)
    assert sums.dtype == np.float32 and sums.shape == (n, N)
    z0 = archive.z0(first // 300, (first + n - 1) // 300 - first // 300 + 1)
    z0 = z0[first % 300 : first % 300 + n]
    z_net = math.sqrt(1.0 + (N - 1) * rho) * z0
    z = (sums.astype(np.float64) - 100.0) / math.sqrt(50.0)
    assert miss < 1e-12
    assert np.max(np.abs(z.sum(axis=1) / math.sqrt(N) - z_net)) < 1e-4
    cov = np.cov(z.T)
    off = cov[~np.eye(N, dtype=bool)]
    assert abs(off.mean() - rho) < 0.01 and abs(np.diag(cov).mean() - 1.0) < 0.02
    # Off the plant the eggs are independent.
    null, _ = driver.egg_trial_sums(archive, driver.Plant([]), first, n)
    zn = (null.astype(np.float64) - 100.0) / math.sqrt(50.0)
    assert abs(np.cov(zn.T)[~np.eye(N, dtype=bool)].mean()) < 0.005


def test_phase_4_scans_the_network_z_phase_3_derives_its_eggs_from() -> None:
    archive = driver.Archive(1)
    plant = driver.Plant([(400, 1_000, 0.4), (900, 1_210, 0.2)])
    projection = feature_span().projection
    null = driver.null_coordinates(archive, 600)
    for b in (0, 3, 599):
        want = (monomial_block_sums(archive.z0(b, 1)) @ projection)[0]
        assert np.allclose(null[b], want, rtol=1e-12, atol=1e-10)
    planted, touched = driver.planted_coordinates(archive, plant, null)
    assert touched.tolist() == [1, 2, 3, 4]
    for b in range(6):
        z_net, _ = driver.network_z(archive, plant, 300 * b, 300)
        assert np.allclose(
            planted[b], (monomial_block_sums(z_net) @ projection)[0], rtol=1e-12, atol=1e-10
        )
        _, miss = driver.egg_trial_sums(archive, plant, 300 * b, 300)
        assert miss < 1e-12
    untouched = np.setdiff1d(np.arange(600), touched)
    assert np.array_equal(planted[untouched], null[untouched])
    assert not np.allclose(planted[touched], null[touched])


# --------------------------------------------------------------------------------------
# The geometry
# --------------------------------------------------------------------------------------


def _occupancy() -> Occupancy:
    return Occupancy(
        (round(w.start.timestamp()), round(w.end.timestamp())) for w in (*CALENDAR, *REJECTED)
    )


def test_the_blocks_are_production_s_tiles_and_the_shadows_its_weeks(raw: dict[str, Any]) -> None:
    geometry = driver.read_geometry(raw)
    events = driver.probe.by_event(CALENDAR)
    one = timedelta(seconds=1)
    origin = round(T0.timestamp())
    occupancy = _occupancy()
    for e, windows in enumerate(events.values()):
        registered = [(w.start, w.end - one) for w in windows]
        starts = pr.schedule_tile_starts(registered)
        ours = []
        for (first, n), block in zip(
            geometry.blocks[e], raw["schedules"][e]["blocks"], strict=True
        ):
            assert n == 900 * block["tiles"] + 240
            ours += [first + 120 + 900 * t for t in range(block["tiles"])]
        assert ours == [_s(t) for t in starts]
        assert geometry.central[e] == _s(centred_window_start(registered, 900))
        weeks = pr.shadow_weeks(starts, occupancy=occupancy, held_days=driver._EveryDay())
        assert geometry.shadow_weeks[e] == (None if weeks is None else tuple(weeks))
    assert geometry.shadow_weeks[4] is None and raw["absolute"]["events_without_five_shadows"] == [
        5
    ]
    assert geometry.period_events == (0, 1, 2, 3, 5, 6)
    # A baseline week's read lies in the main set and touches no window; a week left out does.
    admitted = rejected = 0
    for c, weeks in zip(geometry.central, geometry.baseline_weeks, strict=True):
        b = raw["absolute"]["baseline_weeks"][geometry.central.index(c)]
        for k in range(b["lo"] - 2, b["hi"] + 3):
            a, z = c - 120 + k * WEEK, c + 1_020 + k * WEEK
            inside = 0 <= a and z <= N_DAYS * DAY
            clear = not any(
                round(w.start.timestamp()) - origin < z and a < round(w.end.timestamp()) - origin
                for w in (*CALENDAR, *REJECTED)
            )
            assert (k in weeks) == (k != 0 and inside and clear)
            admitted += k in weeks
            rejected += inside and not clear
    assert admitted > 50 and rejected > 5


def test_a_plan_whose_tiles_or_window_are_not_production_s_is_refused(
    monkeypatch: pytest.MonkeyPatch, raw: dict[str, Any], tmp_path: Path
) -> None:
    path = tmp_path / "calendar.json"
    real = pr.schedule_tile_starts
    monkeypatch.setattr(
        driver.pr,
        "schedule_tile_starts",
        lambda r: tuple(t + timedelta(seconds=1) for t in real(r)),
    )
    with pytest.raises(ValueError):
        driver.plan_json(path, replicates=4, n_days=N_DAYS)
    monkeypatch.setattr(driver.pr, "schedule_tile_starts", real)
    monkeypatch.setattr(
        driver,
        "centred_window_start",
        lambda r, t: centred_window_start(r, t) + timedelta(seconds=1),
    )
    with pytest.raises(ValueError):
        driver.plan_json(path, replicates=4, n_days=N_DAYS)


# --------------------------------------------------------------------------------------
# The source
# --------------------------------------------------------------------------------------


def _source(raw: dict[str, Any], rep: int = 2) -> Any:
    plan = driver.tree_plan(raw)
    return driver.JointSource(
        driver.read_geometry(raw), plan.geometry, rep, driver.plants(driver.plan_calendar(raw))
    )


def test_the_source_reads_each_cell_s_archive_at_its_blocks_and_the_null_one_for_shadows(
    raw: dict[str, Any],
) -> None:
    source = _source(raw)
    geometry = driver.read_geometry(raw)
    archive = driver.Archive(2)
    cells = driver.plants(driver.plan_calendar(raw))
    for ci in range(len(driver.CELLS)):
        for e, k in ((0, 0), (2, 1), (4, 0)):
            first, n = geometry.blocks[e][k]
            want, _ = driver.egg_trial_sums(archive, cells[ci], first, n)
            assert np.array_equal(source.event(ci, e, k), want)
    # The plants differ: the window cell's block is not the null's.
    assert not np.array_equal(source.event(1, 0, 0), source.event(0, 0, 0))
    for j in range(5):
        first, n = geometry.blocks[2][1]
        week = geometry.shadow_weeks[2][j]
        want, _ = driver.egg_trial_sums(archive, driver.Plant([]), first + week * WEEK, n)
        assert np.array_equal(source.shadow(j, 2, 1), want)
    with pytest.raises(ValueError):
        source.shadow(0, 4, 0)
    assert source.period_events == (0, 1, 2, 3, 5, 6)
    assert source.index("spread_star") == 4
    assert source.max_miss < 1e-12 and source.seconds_read > 0


def test_the_baselines_are_ten_an_event_event_by_event_moved_as_test_d_asks(
    raw: dict[str, Any],
) -> None:
    source = _source(raw)
    geometry = driver.read_geometry(raw)
    archive = driver.Archive(2)
    for c, starts, weeks in zip(
        geometry.central, source.baseline_starts, geometry.baseline_weeks, strict=True
    ):
        assert len(set(starts)) == 10
        assert all((s - c) % WEEK == 0 and (s - c) // WEEK in weeks for s in starts)
    assert _source(raw, 3).baseline_starts != source.baseline_starts
    for offset, duration, triples in ((0, 900, True), (-112, 1_125, False), (60, 900, False)):
        x, t = source.baselines(offset, duration, np.random.SeedSequence(0), with_triples=triples)
        assert x.shape[0] == 10 * len(geometry.central) and (t is not None) == triples
        for e in (0, 3):
            windows = np.stack(
                [
                    driver.egg_trial_sums(archive, driver.Plant([]), s + offset, duration)[0]
                    for s in source.baseline_starts[e]
                ]
            )
            f, tri = tree.window_features(windows, source.tree_geometry, with_triples=triples)
            assert np.array_equal(x[10 * e : 10 * e + 10], f)
            if triples:
                assert np.array_equal(t[10 * e : 10 * e + 10], tri)


@pytest.mark.slow
def test_a_replicate_s_phase_3_is_the_tree_s_set_read_from_its_archive(
    monkeypatch: pytest.MonkeyPatch, raw: dict[str, Any]
) -> None:
    monkeypatch.setattr(
        ptree,
        "run_test_c_on_features",
        lambda x, y, **kw: SimpleNamespace(full_signature_auc=0.5 + 0.01 * float(x[0, 0] > 0)),
    )
    row = driver.run_phase3(raw, 1)
    assert row["replicate"] == 1 and tuple(row["cells"]) == driver.CELL_NAMES
    assert driver._P3_STEPS <= set(row["seconds"])
    assert row["derivation"]["max_miss"] <= driver.DERIVATION_TOL
    assert row["derivation"]["seconds_read"] > 0
    assert row["cells"]["window_1"]["central"] != row["cells"]["null"]["central"]
    json.dumps(row)


@pytest.mark.slow
def test_a_replicate_s_phase_4_scores_the_null_once_and_each_cell_both_ways(
    raw: dict[str, Any],
) -> None:
    row, scores = driver.run_phase4(raw, 0)
    assert tuple(row["cells"]) == driver.CELL_NAMES == tuple(scores)
    # Event 6 falls on 2 January, a date §6.6's headline leaves out with its whole event.
    assert row["n_windows"] == N_DAYS * 288 and row["headline_events"] == 6
    for name, cell in row["cells"].items():
        assert 0.0 < cell["exact"]["p"] <= 1.0
        assert ("shortcut" in cell) == (name != "null")
    assert row["cells"]["window_1"]["touched_blocks"] > 0
    keep = driver.keep_mask(0, row["n_windows"])
    g = driver.grid(raw)
    headline = driver.aggregate_event_arms(driver.plan_calendar(raw)).headline
    assert (
        driver.probe._p(g, scores["spread_1"], keep, headline) == row["cells"]["spread_1"]["exact"]
    )
    json.dumps(row)


# --------------------------------------------------------------------------------------
# Records and the reading rule
# --------------------------------------------------------------------------------------


def _cell(
    ready: bool, *, gate: str = "survived", locus: str = "correlation", p5: float = 0.001
) -> dict[str, Any]:
    """A Phase-3 cell: ``ready`` meets every Phase-3/5 conjunct of Outcome 1 (central-carried)."""
    p_c = 0.0004 if ready else 0.9
    return {
        "central": {
            "p": p_c,
            "statistic": 1.0,
            "test_b_p": 0.5,
            "phase5": {"p": p5, "statistic": 1.0},
            "test_c_auc": 0.5,
        },
        "period": {
            "p": {"whole": 0.9, "even": 0.9, "odd": 0.9, "maxt": 1.0},
            "statistic": {"whole": 1.0, "even": 1.0, "odd": 1.0},
            "test_b_p": 0.5,
            "phase5": {"p": 0.5, "statistic": 1.0},
            "test_c_auc": 0.5,
        },
        "test_d": {lab: {"central": 0.001, "period": None} for lab in LABELS} if ready else None,
        "gate": {"central": {"verdict": gate}} if ready else {},
        "locus": {"central": {"locus": locus}} if ready else {},
    }


def _p4(p: float) -> dict[str, Any]:
    return {
        "p": p,
        "significant": p < 0.01,
        "p_full": p,
        "p_central": 0.5,
        "t_full": 1.0,
        "t_central": 1.0,
        "n_shifts": 834,
    }


def _plan(replicates: int) -> dict[str, Any]:
    return {
        "driver": "study1_outcome1_joint",
        "seed": driver.SEED,
        "cells": [list(c) for c in driver.CELLS],
        "floors": dict(driver.PERIOD_FLOORS),
        "central_floors": dict(ptree.CENTRAL_FLOORS),
        "replicates": replicates,
        "n_days": N_DAYS,
        "calendar": [],
        "schedules": [],
        "extents": [],
        "absolute": {"blocks": []},
    }


def _write(
    records: Path,
    plan: dict[str, Any],
    kind: str,
    rep: int,
    row: dict[str, Any],
    commit: str = "abc123",
) -> None:
    records.mkdir(parents=True, exist_ok=True)
    doc = {
        "kind": kind,
        "plan_sha256": driver.digest(plan),
        "seed": driver.SEED,
        "row": {"replicate": rep, **row},
        "provenance": {"git_head": commit, "wall_s": 10.0, "peak_rss_self_gb": 1.0, "host": "h"},
    }
    (records / f"{driver.task_name(kind, rep)}.json").write_text(json.dumps(doc))


def _p3_row(cells: dict[str, dict[str, Any]], miss: float = 1e-15) -> dict[str, Any]:
    return {
        "family": "plain",
        "cells": cells,
        "seconds": dict.fromkeys(driver._P3_STEPS, 1.0),
        "derivation": {"max_miss": miss, "seconds_read": 100},
    }


def _p4_row(ps: dict[str, float], short: dict[str, float] | None = None) -> dict[str, Any]:
    """A Phase-4 row: each cell's exact p, and its shortcut's (the exact one unless given)."""
    cells = {name: {"exact": _p4(p)} for name, p in ps.items()}
    for name in cells:
        if name != "null":
            cells[name]["shortcut"] = _p4((short or {}).get(name, ps[name]))
    return {"cells": cells, "headline_events": 429, "seconds": {"exact": 1.0}}


@pytest.fixture
def task_code_held(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hand-built records name no real commit; the task-code check is driven on its own below."""
    monkeypatch.setattr(driver, "check_task_code", lambda commit: None)


@pytest.fixture
def cheap_v3(monkeypatch: pytest.MonkeyPatch) -> None:
    """V3 read on stored scores whose first value is the p: production's field is not ours."""

    def fake_p(grid: Any, scores: F64, keep: Any, headline: Any) -> dict[str, Any]:
        return _p4(float(scores[0]))

    monkeypatch.setattr(driver.probe, "_p", fake_p)
    monkeypatch.setattr(driver, "keep_mask", lambda rep, n: np.ones(n, dtype=bool))


def _scores(records: Path, rep: int, ps: dict[str, float]) -> None:
    arrays: dict[str, Any] = {name: np.array([p, 0.0]) for name, p in ps.items()}
    np.savez_compressed(records / f"{driver.task_name('p4', rep)}_scores.npz", **arrays)


def _design(r: int) -> tuple[dict[str, dict[str, Any]], dict[str, float]]:
    """Replicate r's hand-built cells: who meets Outcome 1's Phase-3/5 conjuncts, who enriches."""
    ready = {
        "null": r == 7,
        "window_1": r % 2 == 0,
        "spread_1": r % 3 == 0,
        "window_star": False,
        "spread_star": r % 8 == 0,
    }
    enriched = {
        "null": r == 7,
        "window_1": r % 4 == 0,
        "spread_1": r % 5 == 0,
        "window_star": r % 10 == 0,
        "spread_star": False,
    }
    cells = {name: _cell(ready[name]) for name in driver.CELL_NAMES}
    return cells, {name: 0.002 if enriched[name] else 0.4 for name in driver.CELL_NAMES}


def test_the_real_task_table_composes_whatever_order_its_packs_wrote_it(
    tmp_path: Path, cheap_v3: None, task_code_held: None
) -> None:
    """400 replicates, 800 tasks, written in the order four packs deal them, read by replicate.

    A pack's line runs its Phase-3 tasks first and is strided across replicates, so the files are
    written nowhere near replicate order (memory: compose the real task table). A Phase-4 row joined
    to the wrong replicate's Phase 3 would move every count below.
    """
    plan = _plan(driver.REPLICATES)
    records = tmp_path / "records"
    lines = driver.due_packs(driver.REPLICATES, set(), 4)
    assert sorted(i for line in lines for i in line) == list(range(800))
    for line in lines:
        kinds = [driver.task_of(i, 400)[0] for i in line]
        assert kinds == sorted(kinds)  # "p3" before "p4"
        for i in line:
            kind, r = driver.task_of(i, 400)
            cells, ps = _design(r)
            if kind == "p3":
                _write(records, plan, kind, r, _p3_row(cells))
            else:
                # The shortcut misses window_1's enrichment on every eighth replicate.
                short = {"window_1": 0.4} if r % 8 == 0 else {}
                _write(records, plan, kind, r, _p4_row(ps, short))
                if r < driver.SCORED_REPLICATES:
                    _scores(records, r, ps)
    doc = driver.compose(records, plan)
    assert doc["status"] == "read", doc["V"]
    assert doc["V"]["V3"] == {
        "checked": 15,
        "failures": [],
        "statistic_rtol": 1e-12,
        "largest_statistic_offset": 0.0,
        "held": True,
    }
    assert doc["V"]["V4"] == {"count": 1, "n": 400, "limit": 1, "held": True}
    cells = doc["cells"]
    # window_1: ready on even replicates, enriched on multiples of 4.
    w = cells["window_1"]
    assert (w["R1"]["count"], w["R2"]["count"], w["R3"]["count"]) == (100, 200, 100)
    assert w["R4"]["product"] == 0.5 * 0.25 and math.isclose(w["R4"]["delta"], 0.125)
    lo, hi = w["R4"]["bootstrap"]
    assert 0.07 < lo < 0.125 < hi < 0.18
    assert w["S2"] == "positively dependent" and w["S1"] == "fewer than half"
    assert w["R5"]["first_failing"] == {
        "verdict": 200,
        "gate": 0,
        "locus": 0,
        "phase5": 0,
        "phase4": 100,
    }
    # spread_1: ready on multiples of 3, enriched on multiples of 5: both on multiples of 15.
    s = cells["spread_1"]
    assert (s["R1"]["count"], s["R2"]["count"], s["R3"]["count"]) == (27, 134, 80)
    # window_star never ready, so never Outcome 1 however often Phase 4 enriches.
    assert (cells["window_star"]["R1"]["count"], cells["window_star"]["R3"]["count"]) == (0, 40)
    assert cells["spread_star"]["R1"]["count"] == 0 and cells["spread_star"]["R2"]["count"] == 50
    assert cells["spread_star"]["R5"]["first_failing"]["phase4"] == 50
    assert cells["null"]["R7"]["phase4_at_0.01"]["count"] == 1
    assert s["S3"]["r35"] == 329 / 400 and s["S3"]["flagged"] is True
    # R1 and R3 read the exact Phase 4; the shortcut only R6.
    assert cells["window_1"]["R6"] == {"disagree": 50, "n": 400}
    assert cells["spread_1"]["R6"] == {"disagree": 0, "n": 400}
    assert doc["cost"]["p3"]["n"] == 400


def _small(
    tmp_path: Path, n: int = 4, commit: str = "abc123", **overrides: Any
) -> tuple[Path, dict[str, Any]]:
    """Write n replicates of hand-built records naming ``commit``, with one field set per override."""
    plan = _plan(n)
    records = tmp_path / "records"
    for r in range(n):
        cells, ps = _design(r)
        p3 = _p3_row(cells, miss=overrides.get("miss", 1e-15) if r == 1 else 1e-15)
        p4 = _p4_row(ps)
        if "shifts" in overrides and r == 2:
            p4["cells"]["spread_1"]["exact"]["n_shifts"] = overrides["shifts"]
        if "headline" in overrides and r == 0:
            p4["headline_events"] = overrides["headline"]
        if "drop" in overrides and r == 3:
            del p3["cells"]["window_star"]
        _write(records, plan, "p3", r, p3, commit)
        _write(records, plan, "p4", r, p4, commit)
        if r < driver.SCORED_REPLICATES:
            stored = dict(ps)
            if overrides.get("stored") and r == 1:
                stored["window_1"] = 0.003
            _scores(records, r, stored)
    return records, plan


@pytest.mark.parametrize(
    ("override", "failed"),
    [
        ({"miss": 2e-9}, "V2"),
        ({"shifts": 833}, "V1"),
        ({"headline": 430}, "V1"),
        ({"drop": True}, "V1"),
        ({"stored": True}, "V3"),
    ],
)
def test_each_validity_check_fails_the_run_on_a_fault_of_its_own(
    tmp_path: Path, cheap_v3: None, task_code_held: None, override: dict[str, Any], failed: str
) -> None:
    records, plan = _small(tmp_path, **override)
    doc = driver.compose(records, plan)
    assert doc["status"] == "failed" and failed in doc["failed"]
    assert "cells" not in doc


def test_the_clean_records_are_read_and_v2_holds_at_its_tolerance(
    tmp_path: Path, cheap_v3: None, task_code_held: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The result names the records' commit and, beside it, the code that composed them."""
    asked: list[Any] = []

    def state(also: tuple[Path, ...]) -> tuple[str, bool]:
        asked.append(also)
        return "c" * 40, False

    monkeypatch.setattr(driver, "source_state", state)
    records, plan = _small(tmp_path, miss=1e-9)
    doc = driver.compose(records, plan)
    assert doc["status"] == "read" and doc["V"]["V2"]["max_miss"] == 1e-9
    assert (doc["commit"], doc["compose_commit"], doc["compose_dirty"]) == (
        "abc123",
        "c" * 40,
        False,
    )
    assert asked == [(_PATH,)]


# V3 under the design's rule (Part 4; Part 9.5, 2026-12-09): the p's, `significant` and `n_shifts`
# exactly, the statistics to relative 1e-12. Offsets are powers of two, exactly representable
# (testing_instructions §6): 2**-48 ≈ 3.6e-15 is the pilot's largest relative offset (3.0e-15),
# 2**-38 ≈ 3.6e-12 lies beyond the tolerance. Replicate 1's window_1 (stored p 0.4, statistics 1.0)
# is recomputed with one field planted; the last case plants a field V3 does not name in the stored
# record too, equal on both sides, since the rule names every field it reads.
_PLANTS = [
    ("t_full", 1.0 + 2**-48, True),
    ("t_central", 1.0 - 2**-49, True),
    ("t_full", 1.0 + 2**-38, False),
    ("t_central", 1.0 - 2**-38, False),
    ("p", float(np.nextafter(0.4, 1.0)), False),
    ("p_full", float(np.nextafter(0.4, 0.0)), False),
    ("p_central", float(np.nextafter(0.5, 1.0)), False),
    ("significant", True, False),
    ("n_shifts", 833, False),
    ("t_period", 1.0, False),
    ("t_period-on-both-sides", 1.0, False),
]


@pytest.mark.parametrize(
    ("field", "value", "held"),
    _PLANTS,
    ids=[f"{f}-{'held' if h else 'failed'}" for f, _, h in _PLANTS],
)
def test_v3_reads_the_p_s_exactly_and_the_statistics_to_one_in_a_trillion(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    task_code_held: None,
    field: str,
    value: Any,
    held: bool,
) -> None:
    """Driven through ``compose``. Oracle: the written rule, on hand-planted offsets.

    The mirror cases hold: a V3 that refused every difference fails the statistics' ulp plants,
    and one comparing everything loosely fails the p's one-ulp plants. ``n_shifts`` is planted in
    the recomputation only, so V1, which reads the stored 834, still holds.
    """

    both_sides = field.endswith("-on-both-sides")
    field = field.removesuffix("-on-both-sides")

    def fake_p(grid: Any, scores: F64, keep: Any, headline: Any) -> dict[str, Any]:
        out = _p4(float(scores[0]))
        return out | {field: value} if scores[1] == 1.0 else out

    monkeypatch.setattr(driver.probe, "_p", fake_p)
    monkeypatch.setattr(driver, "keep_mask", lambda rep, n: np.ones(n, dtype=bool))
    records, plan = _small(tmp_path)
    _, ps = _design(1)
    assert ps["window_1"] == 0.4
    marked: dict[str, Any] = {
        name: np.array([p, 1.0 if name == "window_1" else 0.0]) for name, p in ps.items()
    }
    np.savez_compressed(records / f"{driver.task_name('p4', 1)}_scores.npz", **marked)
    if both_sides:
        stored = records / f"{driver.task_name('p4', 1)}.json"
        record = json.loads(stored.read_text())
        record["row"]["cells"]["window_1"]["exact"][field] = value
        stored.write_text(json.dumps(record))
    doc = driver.compose(records, plan)
    v3 = doc["V"]["V3"]
    assert v3["checked"] == 15 and v3["statistic_rtol"] == 1e-12
    assert all(doc["V"][k]["held"] for k in ("V1", "V2", "V4"))
    if held:
        assert doc["status"] == "read" and v3["held"] and v3["failures"] == []
        assert v3["largest_statistic_offset"] == pytest.approx(abs(value - 1.0), rel=1e-6)
    else:
        assert doc["status"] == "failed" and doc["failed"] == ["V3"] and "cells" not in doc
        assert len(v3["failures"]) == 1


def test_v4_reads_the_null_cell_s_outcome_1_count_against_three_in_1100(
    tmp_path: Path, cheap_v3: None, task_code_held: None
) -> None:
    assert [driver.v4_limit(n) for n in (3, 366, 367, 400, 1_100)] == [0, 0, 1, 1, 3]
    plan = _plan(8)
    records = tmp_path / "records"
    for r in range(8):
        cells, ps = _design(r)
        # Replicate 7's null is Outcome 1 by design; at n = 8 the limit is 0.
        _write(records, plan, "p3", r, _p3_row(cells))
        _write(records, plan, "p4", r, _p4_row(ps))
        if r < 3:
            _scores(records, r, ps)
    doc = driver.compose(records, plan)
    assert doc["status"] == "failed" and doc["failed"] == ["V4"]
    assert doc["V"]["V4"] == {"count": 1, "n": 8, "limit": 0, "held": False}


def test_the_base_outcome_reads_phase_4_on_the_cell_s_own_archive(
    tmp_path: Path, cheap_v3: None, task_code_held: None
) -> None:
    """Outcome 1 where Phase 4 enriches, Outcome 4 where it does not, on one Phase-3 row."""
    plan = _plan(3)
    records = tmp_path / "records"
    for r in range(3):
        cells = {name: _cell(name == "window_1") for name in driver.CELL_NAMES}
        ps = dict.fromkeys(driver.CELL_NAMES, 0.4) | {"window_1": (0.002, 0.4, 0.01)[r]}
        _write(records, plan, "p3", r, _p3_row(cells))
        _write(records, plan, "p4", r, _p4_row(ps))
        _scores(records, r, ps)
    doc = driver.compose(records, plan)
    assert doc["cells"]["window_1"]["R5"]["outcomes"] == {"outcome_1": 1, "outcome_4": 2}
    assert doc["cells"]["window_1"]["R3"]["count"] == 1


def test_the_first_failing_conjunct_is_read_in_section_7_7_s_order() -> None:
    pools = {w: [0.5] * 50 for w in ptree.RULES}

    def first(cell: dict[str, Any], enriched: bool) -> str | None:
        read = ptree.classify(cell, pools, driver.PERIOD_FLOORS, reading=ptree.CANDIDATE)
        failing: str | None = driver.first_failing(cell, read, enriched)
        return failing

    assert first(_cell(True), True) is None
    assert first(_cell(True), False) == "phase4"
    assert first(_cell(True, p5=0.5), False) == "phase5"
    assert first(_cell(True, locus="directional", p5=0.5), False) == "locus"
    assert first(_cell(True, gate="triggered", locus="directional"), False) == "gate"
    assert first(_cell(False), True) == "verdict"


def test_the_statements_are_the_ones_fixed_before_the_run() -> None:
    assert driver.s1([0.501, 0.6]) == "most"
    assert driver.s1([0.4, 0.499]) == "fewer than half"
    assert driver.s1([0.45, 0.55]) == driver.s1([0.5, 0.6]) == "about half"
    assert driver.s2([0.001, 0.1]) == "positively dependent"
    assert driver.s2([-0.1, -0.001]) == "negatively dependent"
    assert driver.s2([-0.01, 0.01]) == driver.s2([0.0, 0.1]) == "no dependence resolved"
    # Three standard errors: R35's window_1 at 337 of 400 against a run's own.
    # 311 of 400 is 2.35 standard errors below 337 of 400: inside three, outside two.
    p, q = 311 / 400, 337 / 400
    se = math.sqrt(p * (1 - p) / 400 + q * (1 - q) / 400)
    assert 2 * se < q - p < 3 * se
    assert driver.s3(311, 400, "window_1")["flagged"] is False
    assert driver.s3(337, 400, "window_1")["flagged"] is False
    assert driver.s3(300, 400, "window_1")["flagged"] is True
    assert driver.s3(372, 400, "window_1")["flagged"] is True


def test_the_bootstrap_is_paired_and_its_seed_fixed() -> None:
    """Δ's interval resamples whole replicates together.

    With the three indicators one and the same, Δ = m − m², flat at m = 1/2: a paired resample
    moves it by a few thousandths, where resampling each indicator alone would spread it by a tenth.
    """
    o1 = [i % 2 == 0 for i in range(400)]
    a = driver.bootstrap_delta(o1, o1, o1, 1)
    assert a == driver.bootstrap_delta(o1, o1, o1, 1)
    assert 0.24 < a[0] <= a[1] <= 0.25 and a[1] - a[0] < 0.01
    # Independent halves: no dependence.
    e3 = [(i // 2) % 2 == 0 for i in range(400)]
    lo, hi = driver.bootstrap_delta([x and y for x, y in zip(o1, e3, strict=True)], o1, e3, 1)
    assert lo < 0.0 < hi


class _Repo:
    """A throwaway repository of ``src/`` and the task drivers: its first commit is the task pin."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.env = {"PATH": SYSTEM_PATH, "HOME": str(root.parent), "GIT_CONFIG_NOSYSTEM": "1"}

    def git(self, *args: str) -> str:
        done = subprocess.run(
            ["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@t", *args],
            env=self.env,
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
        )
        return done.stdout.strip()

    def commit(self, files: dict[str, str], *, at: str) -> str:
        """Return a commit made on ``at`` with ``files`` written."""
        self.git("checkout", "-q", at)
        for rel, text in files.items():
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_text(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")
        return self.git("rev-parse", "HEAD")


@pytest.fixture
def task_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[_Repo, str]:
    """The repository, read by the driver's ``blobs_at``, its pin standing in for ``TASK_CODE``."""
    repo = _Repo(tmp_path / "repo")
    repo.root.mkdir()
    repo.git("init", "-q")
    files = {"src/gcpsig/__init__.py": "", "src/gcpsig/a.py": "A = 1\n", "docs/note.md": "x\n"}
    files |= {rel: f"# {rel}\n" for rel in driver.TASK_DRIVERS}
    for rel, text in files.items():
        (repo.root / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo.root / rel).write_text(text)
    repo.git("add", "-A")
    repo.git("commit", "-q", "-m", "pin")
    pin = repo.git("rev-parse", "HEAD")
    monkeypatch.setattr(driver, "TASK_CODE", pin[:8])
    monkeypatch.setattr(driver, "blobs_at", partial(blobs_at, code_root=repo.root / "src"))
    return repo, pin


_CHANGES: dict[str, dict[str, str]] = {
    "src-module-moved": {"src/gcpsig/a.py": "A = 2\n"},
    "src-module-added": {"src/gcpsig/shadow.py": ""},
    "imported-driver-moved": {"scripts/study1_parity_rule.py": "# moved\n"},
    "this-driver-moved": {"scripts/study1_outcome1_joint.py": "# V3 changed\n"},
}


@pytest.mark.parametrize("change", sorted(_CHANGES))
def test_records_computed_by_other_task_code_are_refused(
    tmp_path: Path, cheap_v3: None, task_repo: tuple[_Repo, str], change: str
) -> None:
    """Driven through ``compose``. Oracle: the commits git made here, from the pin, each with one
    file of the task code changed; the pin's own records, and records at a commit changing only a
    file outside the task code, are read (the mirror cases)."""
    repo, pin = task_repo
    elsewhere = repo.commit({"docs/note.md": "y\n", "scripts/other.py": ""}, at=pin)
    for ok in (pin, elsewhere):
        records, plan = _small(tmp_path / ok, commit=ok)
        assert driver.compose(records, plan)["status"] == "read"
    other = repo.commit(_CHANGES[change], at=pin)
    records, plan = _small(tmp_path / other, commit=other)
    with pytest.raises(ValueError):
        driver.compose(records, plan)


def test_records_naming_no_full_commit_are_refused(
    tmp_path: Path, cheap_v3: None, task_repo: tuple[_Repo, str]
) -> None:
    """A symbolic or short name would be resolved in the composing clone, not the task's."""
    _, pin = task_repo
    for name in ("HEAD", pin[:12], "0" * 40):
        records, plan = _small(tmp_path / name, commit=name)
        with pytest.raises(ValueError):
            driver.compose(records, plan)


def test_the_pass_s_commit_holds_the_task_code_and_the_pin_s_parent_does_not() -> None:
    """Oracle: git's blobs in this checkout. The pilot and the 400 pass ran from a clone at
    ``49c97bac`` (the design note's Part 9.3), which added only the job and its tests to the pin;
    the pin's parent, ``c72e0f6c``, had no driver and the parity tree before its source seam."""
    has = subprocess.run(
        ["git", "-C", str(_ROOT), "cat-file", "-e", f"{driver.TASK_CODE}^{{commit}}"],
        capture_output=True,
        check=False,
    )
    if has.returncode != 0:
        pytest.skip(f"{driver.TASK_CODE} is not in this checkout's history")
    driver.check_task_code("49c97bacbb2819caeed0c4bba76cad9df9a5458a")
    with pytest.raises(ValueError):
        driver.check_task_code("c72e0f6c9d3826a1df09743c735870e5add5a777")


def test_records_off_the_plan_or_the_table_are_refused(
    tmp_path: Path, cheap_v3: None, task_code_held: None
) -> None:
    records, plan = _small(tmp_path)
    (records / "p3_r0009.json").write_text("{}")
    with pytest.raises(ValueError):
        driver.compose(records, plan)
    (records / "p3_r0009.json").unlink()
    other = {**plan, "replicates": 5}
    with pytest.raises(ValueError):
        driver.compose(records, other)
    doc = json.loads((records / "p4_r0002.json").read_text())
    doc["row"]["replicate"] = 1
    (records / "p4_r0002.json").write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        driver.compose(records, plan)


def test_a_pilot_reads_its_first_replicates_and_the_packs_deal_only_theirs(
    tmp_path: Path, cheap_v3: None, task_code_held: None
) -> None:
    records, plan = _small(tmp_path, n=4)
    for kind in ("p3", "p4"):
        (records / f"{driver.task_name(kind, 3)}.json").unlink()
    with pytest.raises(ValueError):
        driver.compose(records, plan)
    doc = driver.compose(records, plan, first=3)
    assert doc["pilot"] is True and doc["replicates"] == 3
    assert driver.due_packs(400, set(), 1, first=3) == [[0, 1, 2, 400, 401, 402]]
    done = {driver.task_name("p3", 0), driver.task_name("p4", 1)}
    assert driver.due_packs(400, done, 2, first=3) == [[1, 400], [2, 402]]


def test_a_task_writes_its_record_once_naming_its_commit_and_stores_scores_where_v3_reads(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    plan = _plan(5)
    monkeypatch.setattr(driver, "start_state", lambda d: "c0ffee")
    moved: list[Any] = []
    monkeypatch.setattr(driver, "unmoved", lambda commit, d: moved.append(commit))
    monkeypatch.setattr(driver, "run_phase3", lambda raw, rep: {"replicate": rep, "x": 1})
    monkeypatch.setattr(
        driver,
        "run_phase4",
        lambda raw, rep: ({"replicate": rep}, {"null": np.arange(3.0)}),
    )
    out = tmp_path / "records"
    assert driver.run_task(plan, 1, out) == out / "p3_r0001.json"
    assert driver.run_task(plan, 1, out) is None
    doc = json.loads((out / "p3_r0001.json").read_text())
    assert doc["kind"] == "p3" and doc["provenance"]["git_head"] == "c0ffee"
    assert doc["plan_sha256"] == driver.digest(plan) and set(moved) == {"c0ffee"}
    driver.run_task(plan, 5 + 2, out)
    driver.run_task(plan, 5 + 3, out)
    assert (out / "p4_r0002_scores.npz").exists() and not (out / "p4_r0003_scores.npz").exists()
    with pytest.raises(ValueError):
        driver.run_task(plan, 10, out)


# The Atlas job, at a stand-in pin.

_JOB = _ROOT / "scripts" / "hpc" / "calibration" / "study1_outcome1_joint.pbs"
_PIN = re.compile(r'^PRECOMMIT_SHA="([0-9a-f]{7,40})"$', re.M)
_COMPOSE = re.compile(r'^COMPOSE_SHA="([0-9a-f]{7,40})"$', re.M)
#: Every ``scripts/`` module the driver imports, transitively: what the job must refuse to run
#: against if any differs from the pin.
_IMPORTED = (
    "study1_outcome1_joint.py",
    "study1_outcome1_joint_probe.py",
    "study1_parity_tree.py",
    "study1_period_tree.py",
    "study1_period_rule.py",
    "study1_parity_rule.py",
    "study1_tree_power.py",
)


def test_the_listed_modules_are_the_driver_s_whole_import_graph() -> None:
    """Oracle: the import statements of the driver and of each module it reaches, parsed here."""
    seen: set[str] = set()
    todo = [_PATH.name]
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        parsed = ast.parse((_ROOT / "scripts" / name).read_text(encoding="utf-8"))
        for node in ast.walk(parsed):
            mods = [a.name for a in node.names] if isinstance(node, ast.Import) else []
            if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                mods = [node.module]
            todo += [
                f"{m.split('.')[0]}.py"
                for m in mods
                if (_ROOT / "scripts" / f"{m.split('.')[0]}.py").exists()
            ]
    assert seen == set(_IMPORTED)


def test_the_task_code_compose_checks_is_the_job_s_pin() -> None:
    """Oracle: the job file's text. ``TASK_CODE`` is its ``PRECOMMIT_SHA`` and ``TASK_DRIVERS``
    its ``SCRIPT`` and ``DRIVERS``, which are the import graph the test above parses."""
    text = _JOB.read_text(encoding="utf-8")
    (pin,) = _PIN.finditer(text)
    assert driver.TASK_CODE == pin.group(1)
    assert driver.TASK_DRIVERS == tuple(f"scripts/{name}" for name in _IMPORTED)
    script = re.search(r"^SCRIPT=(scripts/\w+\.py)$", text, re.M)
    block = re.search(r"^DRIVERS=\((.*?)^\)", text, re.M | re.S)
    assert script is not None and block is not None
    listed = {script.group(1), *re.findall(r"scripts/\w+\.py", block.group(1))}
    assert listed == set(driver.TASK_DRIVERS)


@dataclass
class _PinnedJob:
    """The job at stand-in pins: a repository holding ``src/`` and the driver's modules,
    ``PRECOMMIT_SHA`` set to its first commit and ``COMPOSE_SHA`` to a second that changes the
    driver alone, checked out at the first, and an interpreter that records each call."""

    job: Path
    calls: Path
    tmp: Path
    pin: str = ""
    compose: str = ""

    def git(self, *args: str) -> str:
        repo = str(self.tmp / "repo")
        return subprocess.run(
            ["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", *args],
            env={"PATH": SYSTEM_PATH, "HOME": str(self.tmp), "GIT_CONFIG_NOSYSTEM": "1"},
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
        ).stdout.strip()

    def run(self, **env: str) -> tuple[int, list[list[str]]]:
        base = {
            "PATH": SYSTEM_PATH,
            "HOME": str(self.tmp),
            "GIT_CONFIG_NOSYSTEM": "1",
            "REPO": str(self.tmp / "repo"),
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


@pytest.fixture
def pinned(tmp_path: Path) -> _PinnedJob:
    text = _JOB.read_text(encoding="utf-8")
    (pin,) = _PIN.finditer(text)
    repo = tmp_path / "repo"
    (repo / "src" / "gcpsig").mkdir(parents=True)
    (repo / "src" / "gcpsig" / "__init__.py").write_text("")
    (repo / "scripts").mkdir()
    for name in _IMPORTED:
        (repo / "scripts" / name).write_text("# stand-in\n")
    (compose,) = _COMPOSE.finditer(text)
    calls = tmp_path / "calls"
    job = _PinnedJob(job=tmp_path / "job.pbs", calls=calls, tmp=tmp_path)
    job.git("init", "-q")
    job.git("add", "-A")
    job.git("commit", "-q", "-m", "pin")
    job.pin = job.git("rev-parse", "HEAD")
    (repo / "scripts" / _IMPORTED[0]).write_text("# stand-in, its V3 changed\n")
    job.git("commit", "-qam", "compose")
    job.compose = job.git("rev-parse", "HEAD")
    job.git("checkout", "-q", job.pin)
    job.job.write_text(
        text.replace(pin.group(0), f'PRECOMMIT_SHA="{job.pin}"').replace(
            compose.group(0), f'COMPOSE_SHA="{job.compose}"'
        )
    )
    venv = tmp_path / "venv" / "bin"
    venv.mkdir(parents=True)
    (venv / "python").write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "-c" ]; then exit 0; fi\n'
        f"printf '%s\\n' \"$@\" >> {calls}\n"
        f"echo --- >> {calls}\n"
    )
    (venv / "python").chmod(0o755)
    return job


def _git_out(*args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(_ROOT), *args], capture_output=True, text=True, check=False, timeout=60
    )
    return done.stdout.strip() if done.returncode == 0 else ""


def _git_rc(*args: str) -> int:
    return subprocess.run(
        ["git", "-C", str(_ROOT), *args], capture_output=True, check=False, timeout=60
    ).returncode


#: The driver's top-level definitions the compose pin changed or added beside the task pin's.
_COMPOSE_ONLY = frozenset(
    {
        "__doc__",
        "import re",
        "from gcpsig.controls.runners._verdict import blobs_at, source_state",
        "V3_EXACT",
        "V3_STATISTICS",
        "V3_RTOL",
        "v3_misses",
        "check_v3",
        "TASK_CODE",
        "TASK_DRIVERS",
        "_FULL_SHA",
        "check_task_code",
        "compose",
    }
)


def _top_level(tree: ast.Module) -> dict[str, str]:
    """Each top-level statement by name (its source, for one that binds none), as its AST dump."""
    out: dict[str, str] = {}
    for i, node in enumerate(tree.body):
        if i == 0 and isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            key = "__doc__"
        elif isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            key = node.name
        elif isinstance(node, ast.Assign):
            key = ",".join(ast.unparse(t) for t in node.targets)
        elif isinstance(node, ast.AnnAssign):
            key = ast.unparse(node.target)
        else:
            key = ast.unparse(node)
        assert key not in out, key
        out[key] = ast.dump(node)
    return out


def _compose_reading(tree: ast.Module) -> str:
    """``compose`` without its docstring, the task-code check's call and the composing commit."""
    (fn,) = (n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "compose")
    added = {
        "check_task_code(commit)",
        "compose_commit, compose_dirty = source_state(also=(Path(__file__),))",
    }
    fn.body = [s for s in fn.body[1:] if ast.unparse(s) not in added]
    for node in ast.walk(fn):
        if isinstance(node, ast.Dict):
            kept = [
                (k, v)
                for k, v in zip(node.keys, node.values, strict=True)
                if not (
                    isinstance(k, ast.Constant) and k.value in {"compose_commit", "compose_dirty"}
                )
            ]
            node.keys, node.values = [k for k, _ in kept], [v for _, v in kept]
    return ast.dump(fn)


class TestTheJob:
    """The job's steps, under the calibration jobs' guards, at a stand-in clone. Oracle: the
    arguments a stand-in interpreter is given, and the driver's import graph."""

    def test_the_pin_holds_this_driver_and_its_seed(self) -> None:
        (pin,) = _PIN.finditer(_JOB.read_text(encoding="utf-8"))
        done = subprocess.run(
            ["git", "-C", str(_ROOT), "show", f"{pin.group(1)}:scripts/study1_outcome1_joint.py"],
            capture_output=True,
            text=True,
            check=False,
        )
        if done.returncode != 0:
            pytest.skip(f"the pin {pin.group(1)} is not in this checkout's history")
        assert "SEED: Final[int] = 2026120741" in done.stdout
        assert all(f'"{step}"' in done.stdout for step in ("plan", "packs", "task", "compose"))

    def test_the_compose_pin_differs_from_the_task_pin_only_in_what_compose_does(self) -> None:
        """Oracle: the two pinned commits' files, read from git and parsed here.

        ``src/`` and the six imported modules are the same blobs, so one clone can hold both pins.
        In the driver, the top-level definitions that differ are exactly :data:`_COMPOSE_ONLY`:
        V3's, the task-code check's, and ``compose``, whose body differs only by the check's call
        and the composing commit it records. Nothing a task ran or the rest of the reading reads
        moved; and a record the compose pin's driver wrote would be refused.
        """
        text = _JOB.read_text(encoding="utf-8")
        ((pin,), (comp,)) = (
            [m.group(1) for m in _PIN.finditer(text)],
            [m.group(1) for m in _COMPOSE.finditer(text)],
        )
        if _git_out("rev-parse", "--is-shallow-repository") != "false" or not _git_out(
            "rev-parse", "--verify", "-q", f"{pin}^{{commit}}"
        ):
            pytest.skip("this checkout has no history to read the pins in")
        assert _git_rc("merge-base", "--is-ancestor", pin, comp) == 0
        imported = [f"scripts/{n}" for n in _IMPORTED[1:]]
        assert _git_rc("diff", "--quiet", pin, comp, "--", "src", *imported) == 0
        old, new = (
            ast.parse(_git_out("show", f"{c}:scripts/study1_outcome1_joint.py"))
            for c in (pin, comp)
        )
        a, b = _top_level(old), _top_level(new)
        assert {k for k in a.keys() | b.keys() if a.get(k) != b.get(k)} == _COMPOSE_ONLY
        assert _compose_reading(old) == _compose_reading(new)
        with pytest.raises(ValueError):
            driver.check_task_code(_git_out("rev-parse", f"{comp}^{{commit}}"))

    def test_a_task_runs_under_the_memory_timer(self, pinned: _PinnedJob) -> None:
        code, calls = pinned.run(STEP="run", PBS_ARRAY_INDEX="799")
        out = pinned.tmp / "out"
        assert code == 0 and len(calls) == 1
        assert calls[0][1:] == [
            "task",
            "--plan",
            str(out / "plan.json"),
            "--index",
            "799",
            "--out",
            str(out / "records"),
        ]

    def test_the_plan_step_plans_on_the_calendar(self, pinned: _PinnedJob) -> None:
        code, calls = pinned.run(STEP="plan", CALENDAR="cal.json")
        out = pinned.tmp / "out"
        assert code == 0
        assert calls == [
            [calls[0][0], "plan", "--calendar", "cal.json", "--out", str(out / "plan.json")]
        ]

    @pytest.mark.parametrize(
        ("env", "tail"),
        [
            ({}, ["--out", "{out}/result.json"]),
            (
                {"FIRST": "3", "RESULT": "{out}/pilot.json"},
                ["--out", "{out}/pilot.json", "--first", "3"],
            ),
        ],
        ids=["the-pass", "the-pilot"],
    )
    def test_the_compose_step_reads_the_records(
        self, pinned: _PinnedJob, env: dict[str, str], tail: list[str]
    ) -> None:
        """At the compose pin, and at a later commit that moves no code (the compose clone)."""
        out = str(pinned.tmp / "out")
        head = ["compose", "--plan", f"{out}/plan.json", "--records", f"{out}/records"]
        pinned.git("checkout", "-q", pinned.compose)
        for later in (False, True):
            if later:
                (pinned.tmp / "repo" / "notes.md").write_text("later\n")
                pinned.git("add", "-A")
                pinned.git("commit", "-qm", "later")
                pinned.calls.unlink()
            code, calls = pinned.run(
                STEP="compose", **{k: v.format(out=out) for k, v in env.items()}
            )
            assert code == 0 and len(calls) == 1
            assert calls[0][1:] == head + [t.format(out=out) for t in tail]

    def test_the_compose_step_at_the_task_pin_composes_nothing(self, pinned: _PinnedJob) -> None:
        """The pass's clone keeps the task pin's driver, whose V3 is not the one decided."""
        assert pinned.run(STEP="compose") == (3, [])

    @pytest.mark.parametrize(
        "env", [{"STEP": "run", "PBS_ARRAY_INDEX": "0"}, {"STEP": "plan", "CALENDAR": "c.json"}]
    )
    def test_no_task_or_plan_runs_at_the_compose_pin(
        self, pinned: _PinnedJob, env: dict[str, str]
    ) -> None:
        """Every record is the task pin's code: the compose clone writes none. The mirror, the same
        step at the task pin, runs (the cases above)."""
        pinned.git("checkout", "-q", pinned.compose)
        assert pinned.run(**env) == (3, [])

    @pytest.mark.parametrize(
        "name", ["src/gcpsig/__init__.py", *(f"scripts/{n}" for n in _IMPORTED)]
    )
    def test_a_compose_clone_whose_code_moved_composes_nothing(
        self, pinned: _PinnedJob, name: str
    ) -> None:
        """``src/`` and the imported modules stay the task pin's at compose, and the driver the
        compose pin's: each in the working tree and once committed."""
        pinned.git("checkout", "-q", pinned.compose)
        assert pinned.run(STEP="compose")[0] == 0
        pinned.calls.unlink()
        (pinned.tmp / "repo" / name).write_text("# moved\n")
        assert pinned.run(STEP="compose") == (3, [])
        pinned.git("commit", "-qam", "moved")
        assert pinned.run(STEP="compose") == (3, [])

    @pytest.mark.parametrize(
        "env",
        [{"STEP": "run"}, {"STEP": "plan"}, {"STEP": "summary"}, {"PBS_ARRAY_INDEX": "0"}],
        ids=["run-without-a-task", "plan-without-a-calendar", "an-unknown-step", "no-step"],
    )
    def test_a_step_without_what_it_needs_runs_nothing(
        self, pinned: _PinnedJob, env: dict[str, str]
    ) -> None:
        code, calls = pinned.run(**env)
        assert code != 0 and calls == []

    @pytest.mark.parametrize("name", _IMPORTED)
    def test_a_clone_whose_driver_moved_runs_nothing(self, pinned: _PinnedJob, name: str) -> None:
        """Each module the driver imports is guarded, in the working tree and once committed."""
        assert pinned.run(STEP="run", PBS_ARRAY_INDEX="0")[0] == 0  # the clone at its pin runs
        pinned.calls.unlink()
        (pinned.tmp / "repo" / "scripts" / name).write_text("# moved\n")
        assert pinned.run(STEP="run", PBS_ARRAY_INDEX="0") == (3, [])
        pinned.git("commit", "-qam", "moved")
        assert pinned.run(STEP="run", PBS_ARRAY_INDEX="0") == (3, [])

    def test_a_clone_with_an_untracked_module_under_src_runs_nothing(
        self, pinned: _PinnedJob
    ) -> None:
        (pinned.tmp / "repo" / "src" / "gcpsig" / "shadow.py").write_text("")
        assert pinned.run(STEP="run", PBS_ARRAY_INDEX="0") == (3, [])
