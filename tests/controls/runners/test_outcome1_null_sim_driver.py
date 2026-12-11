"""Tier A of the period null-excess diagnosis (``scripts/study1_outcome1_null_sim.py``).

Oracles, by part:

- **The tiles**: production's ``schedule_tile_starts`` for an event's tiles, and the joint run's
  own reads (``JointSource.event`` / ``.shadow``) for where every tile's seconds come from.
- **The sharing**: overlaps and covered seconds worked by hand on a hand-built layout.
- **The contributions**: the model's definition, worked analytically. A tile's ζ is Σ √(ℓ/900) z
  over the pieces its seconds cover, so two tiles' covariance is (shared seconds)/900 exactly,
  identical tiles have identical rows, and disjoint tiles share no z. An empirical correlation is
  checked against shared/900 at a tolerance a mis-weighted construction fails.
- **The form**: the measured covariance itself, on null tiles computed here through the production
  feature path; its rank against production's ``SPAN_RANK``. A form dropping one direction, or
  rescaling one group, fails the same check.
- **The statistic**: ``block_statistics``' docstring formula (§6.1's weighted unbiased MMD²), typed
  here tile by tile, at the level weights c²ⁿ, c = 0.5, typed by hand.
- **The reading rule**: counts worked by hand on hand-built records; A1's refusal driven through
  ``compose`` and ``main``.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd
import pytest

from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.controls.phase4_control_run import MAIN_SET_START
from gcpsig.paths.polynomial_feature import SPAN_RANK
from gcpsig.supervised import period_rule as pr

_ROOT = Path(__file__).parents[3]
_PATH = _ROOT / "scripts" / "study1_outcome1_null_sim.py"

F64 = npt.NDArray[np.float64]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_outcome1_null_sim", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_outcome1_null_sim"] = module
    spec.loader.exec_module(module)
    return module


sim = _load()
joint = sim.joint
ptree = sim.ptree
period = sim.period
stage2 = sim.stage2
tree = sim.tree
DAY = 86_400
WEEK = 7 * DAY
TILE = 900
T0 = pd.Timestamp(MAIN_SET_START)


def _w(event: int, day: float, seconds: int) -> EventWindow:
    start = T0 + pd.Timedelta(seconds=round(day * DAY))
    return EventWindow(event, start, start + pd.Timedelta(seconds=seconds))


#: Events on the first 380 days: 2 overlaps 1 at an offset of 750 s (aligned), 8 is 1 exactly
#: (identical tiles, and so identical shadows), 9 starts one second before 6 (a 1-s offset), 3 has
#: two windows, and 5 has four shadows (the rejected windows fill its nearer weeks), so the period
#: rule leaves it out.
CALENDAR = [
    _w(1, 50.5, 1_800),
    _w(2, 50.5 + 600 / DAY, 1_200),
    _w(3, 64.25, 2_000),
    _w(3, 65.25, 3_600),
    _w(4, 71.125, 600),
    _w(5, 85.75, 2_700),
    _w(6, 367.4, 1_800),
    _w(7, 371.6, 900),
    _w(8, 50.5, 1_800),
    _w(9, 367.4 - 1 / DAY, 1_800),
]
REJECTED = [_w(90, 85.75 + 7 * k, 2_700) for k in (-4, -3, -2, -1, 1, 2, 3, 4)]


@pytest.fixture(scope="module")
def raw(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """The joint driver's plan on :data:`CALENDAR`, 380 days."""
    path = tmp_path_factory.mktemp("cal") / "calendar.json"
    path.write_text("{}", encoding="utf-8")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(joint, "load_main_set_calendar", lambda p: list(CALENDAR))
        mp.setattr(joint, "load_calendar", lambda p: (list(CALENDAR), list(REJECTED)))
        plan: dict[str, Any] = joint.plan_json(path, replicates=4, n_days=380)
    return plan


@pytest.fixture(scope="module")
def moments(raw: dict[str, Any]) -> dict[str, Any]:
    """The model's moments measured on 300 null tiles through the production feature path."""
    out: dict[str, Any] = sim.measure_moments(raw, n_tiles=300, n_pairs=40)
    return out


def _sec(t: Any) -> int:
    seconds: float = (t - T0).total_seconds()
    return round(seconds)


def _event_rows(raw: dict[str, Any]) -> dict[int, int]:
    """Each period event's id → its row in the layout."""
    layout = sim.tile_layout(raw)
    ids = [s["event_id"] for s in raw["schedules"]]
    return {ids[e]: r for r, e in enumerate(layout.rows)}


def _tiles_of(layout: Any, s: int) -> Any:
    return layout.starts[layout.schedule == s]


# --------------------------------------------------------------------------------------
# The tiles and the sharing
# --------------------------------------------------------------------------------------


def test_the_tiles_are_production_s_and_read_where_the_joint_run_reads_them(
    raw: dict[str, Any],
) -> None:
    layout = sim.tile_layout(raw)
    geometry = joint.read_geometry(raw)
    plan = joint.tree_plan(raw)
    ids = [s["event_id"] for s in raw["schedules"]]
    assert layout.rows == geometry.period_events
    assert 5 not in {ids[e] for e in layout.rows}  # four shadows: the period rule leaves it out
    n = layout.n_rows
    one = pd.Timedelta(seconds=1)
    for r, e in enumerate(layout.rows):
        windows = sorted((w for w in CALENDAR if w.event_id == ids[e]), key=lambda w: w.start)
        want = [_sec(t) for t in pr.schedule_tile_starts([(w.start, w.end - one) for w in windows])]
        assert _tiles_of(layout, r).tolist() == want
        assert layout.tiles[r] == plan.schedules[e].n_tiles == len(want)
        for j in range(5):
            shadow = _tiles_of(layout, (j + 1) * n + r)
            assert shadow.tolist() == [t + WEEK * geometry.shadow_weeks[e][j] for t in want]
    # Every tile's seconds are the joint run's reads: its block with the margins cut off.
    source = joint.JointSource(geometry, plan.geometry, 1, joint.plants(joint.plan_calendar(raw)))
    archive = joint.Archive(1)
    for r, e in list(enumerate(layout.rows))[:3]:
        blocks = [source.event(0, e, k) for k in range(len(geometry.blocks[e]))]
        shadows = [source.shadow(2, e, k) for k in range(len(geometry.blocks[e]))]
        for stream_list, s in ((blocks, r), (shadows, 3 * n + r)):
            cut = [
                b[joint.MARGIN + TILE * t : joint.MARGIN + TILE * (t + 1)]
                for b, block in zip(stream_list, plan.schedules[e].blocks, strict=True)
                for t in range(block.tiles)
            ]
            for start, read in zip(_tiles_of(layout, s), cut, strict=True):
                again, _ = joint.egg_trial_sums(archive, joint.Plant([]), int(start), TILE)
                assert np.array_equal(again, read)


def test_the_sharing_is_counted_as_worked_by_hand() -> None:
    """Two events, five shadows each; 0 and 1 identical, shadow 0's at 60 s, shadow 1's at 1 s."""
    starts = [0, 0, 10_000, 10_060, 20_000, 20_001, *(30_000 + 1_000 * i for i in range(6))]
    layout = sim.Layout(
        rows=(0, 1),
        starts=np.asarray(starts, dtype=np.int64),
        schedule=np.arange(12, dtype=np.int64),
        tiles=np.ones(12, dtype=np.int64),
    )
    out = sim.sharing(layout)
    ee, ss = out["event_event"], out["shadow_shadow"]
    assert ee["identical"] == {"pairs": 1, "seconds": 900} and ee["pair_seconds"] == 900
    assert ss["identical"]["pairs"] == 0
    assert ss["aligned_partial"] == {"pairs": 1, "seconds": 840}
    assert ss["misaligned_partial"] == {"pairs": 1, "seconds": 899}
    assert out["event_shadow"]["pairs"] == 0 and out["within_schedule"]["pairs"] == 0
    assert out["between_schedules"]["offset_gcd"] == 1 and ss["offset_gcd"] == 1
    assert out["event_tiles"] == {"union": 900, "covered_twice": 900}
    assert out["shadow_tiles"] == {"union": 960 + 901 + 6 * 900, "covered_twice": 840 + 899}
    # 0, 0, 20,001, 30,000, 33,000; 10,000, 10,060, 31,000, 34,000; 20,000, 32,000, 35,000.
    assert out["start_residues_mod_3"] == {"0": 5, "1": 4, "2": 3}


def test_the_small_plan_shares_seconds_in_every_way_the_real_one_does(raw: dict[str, Any]) -> None:
    """The fixture's purpose: identical, aligned and misaligned sharing, events and shadows."""
    out = sim.sharing(sim.tile_layout(raw))
    assert out["event_event"]["identical"]["pairs"] == 2  # 8's two tiles are 1's
    assert out["event_event"]["aligned_partial"]["pairs"] == 4  # 2's tile on 1's and 8's
    # 9 against 6: each tile 1 s before its twin (899 s each), and 9's second on 6's first (1 s).
    assert out["event_event"]["misaligned_partial"]["seconds"] == 899 + 899 + 1
    assert out["shadow_shadow"]["identical"]["pairs"] == 10  # 1's and 8's, five weeks
    assert out["shadow_shadow"]["misaligned_partial"]["seconds"] == 5 * (899 + 899 + 1)
    assert out["event_shadow"]["pairs"] == 0


# --------------------------------------------------------------------------------------
# The contributions
# --------------------------------------------------------------------------------------


def _gram(starts: list[int]) -> F64:
    w = sim.contributions(np.asarray(starts, dtype=np.int64))
    out: F64 = np.asarray((w @ w.T).todense())
    return out


def test_each_tile_has_unit_variance_and_two_share_in_proportion_to_their_seconds() -> None:
    """Oracle: Σ over shared pieces of ℓ/900 is the shared seconds over 900."""
    offsets = (0, 1, 60, 450, 840, 899, 900, 5_000)
    starts = [0, *offsets]
    gram = _gram(starts)
    assert np.allclose(np.diag(gram), 1.0, rtol=0, atol=1e-12)
    for i, d in enumerate(offsets, 1):
        assert gram[0, i] == pytest.approx(max(0, TILE - d) / TILE, abs=1e-12)


def test_identical_tiles_give_identical_features() -> None:
    """Oracle: identity. Two tiles at one start cover the same pieces with the same weights, so
    their ζ and features are one. Five tiles and a 44-column factor, the model's own rank: the
    workstation's BLAS gives the first and last of five equal rows different last bits when it
    multiplies them in one product (2026-12-11), so this fails a model that computes every tile's
    feature separately."""
    starts = np.asarray([3_000, 0, 450, 7_000, 3_000], dtype=np.int64)
    w = sim.contributions(starts)
    rows = w.toarray()
    assert np.array_equal(rows[0], rows[4]) and not np.array_equal(rows[0], rows[2])
    rng = np.random.default_rng(5)
    model = sim.Model(mu=rng.normal(size=1364), factor=rng.normal(size=(1364, 44)), sha256="")
    zeta = np.asarray(w @ rng.standard_normal((w.shape[1], 44)))
    assert np.array_equal(zeta[0], zeta[4])
    sums, squares = sim.schedule_sums(zeta, model, np.ones(5, dtype=np.int64))
    assert np.array_equal(sums[0], sums[4]) and np.array_equal(squares[0], squares[4])
    assert not np.array_equal(sums[0], sums[2])
    # Each single-tile schedule's sum is its tile's feature, μ + A ζ.
    assert sums == pytest.approx(model.mu + zeta @ model.factor.T, rel=1e-12)


def test_disjoint_tiles_share_no_draw_and_are_uncorrelated() -> None:
    """Oracle: disjoint tiles cover no common piece, so their ζ are built of different z's."""
    starts = np.asarray([0, 900, 1_800, 50_000], dtype=np.int64)
    w = sim.contributions(starts).toarray()
    supports = [set(np.flatnonzero(row)) for row in w]
    for i in range(4):
        for j in range(i + 1, 4):
            assert not supports[i] & supports[j]
    n = 20_000
    zeta = w @ np.random.default_rng(11).standard_normal((w.shape[1], n))
    r = np.corrcoef(zeta)
    assert np.all(np.abs(r[np.triu_indices(4, 1)]) < 4.0 / np.sqrt(n))


def _corr_by_offset(weights: Any, n: int, seed: int) -> F64:
    zeta = weights @ np.random.default_rng(seed).standard_normal((weights.shape[1], n))
    out: F64 = np.corrcoef(zeta)[0, 1:]
    return out


def test_an_empirical_correlation_tracks_the_shared_fraction_at_a_tolerance_with_power() -> None:
    """Each pair at offset d against tile 0: correlation (900 − d)/900, within 4 SE of Pearson's r.

    Power: the same tolerance fails a construction weighted ℓ/900 rather than √(ℓ/900), whose
    correlation at d = 60 is 840²/(840² + 60²) = 0.995 against 0.933. Tiles are far apart so the
    pairs are separate draws.
    """
    offsets = np.asarray([1, 60, 300, 840], dtype=np.int64)
    starts = np.concatenate([[0], offsets])
    n = 40_000
    right = sim.contributions(starts)
    got = _corr_by_offset(right, n, 3)
    want = (TILE - offsets) / TILE
    tol = 4.0 * (1.0 - want**2) / np.sqrt(n) + 1e-4
    assert np.all(np.abs(got - want) < tol), (got, want, tol)
    wrong = right.copy()
    wrong.data = wrong.data**2
    bad = _corr_by_offset(wrong, n, 3)
    assert np.any(np.abs(bad - want) > tol), (bad, want, tol)


def test_a_fresh_read_shares_nothing_between_schedules_and_keeps_its_own() -> None:
    starts = np.asarray([0, 0, 600, 5_000], dtype=np.int64)
    layout = sim.Layout(
        rows=(0,),
        starts=starts,
        schedule=np.asarray([0, 1, 1, 2], dtype=np.int64),
        tiles=np.asarray([1, 2, 1], dtype=np.int64),
    )
    archive = _gram(starts.tolist())
    fresh_w = sim.contributions(sim.fresh_starts(layout))
    fresh = np.asarray((fresh_w @ fresh_w.T).todense())
    assert archive[0, 1] == pytest.approx(1.0) and fresh[0, 1] == 0.0
    # Schedule 1's own two tiles overlap by 300 s, fresh or not.
    assert archive[1, 2] == pytest.approx(300 / TILE) and fresh[1, 2] == pytest.approx(300 / TILE)
    assert fresh[0, 3] == fresh[1, 3] == fresh[2, 3] == 0.0


# --------------------------------------------------------------------------------------
# The form
# --------------------------------------------------------------------------------------


def test_the_measured_covariance_has_the_feature_span_s_rank(moments: dict[str, Any]) -> None:
    factor = sim.model_form(moments["sigma"])
    assert factor.shape == (1364, SPAN_RANK)
    assert moments["max_miss"] < 1e-9


def test_the_form_keeps_each_part_s_trace_and_effective_rank(moments: dict[str, Any]) -> None:
    """Oracle: the measured covariance's own traces and effective ranks, read part by part."""
    sigma = moments["sigma"]
    factor = sim.model_form(sigma)
    assert sim.form_misses(sigma, factor) == []
    measured, model = sim._summary(sigma), sim._summary(factor @ factor.T)
    for w, h in zip(measured["groups"], model["groups"], strict=True):
        assert h["trace"] == pytest.approx(w["trace"], rel=1e-9, abs=1e-15)
        if w["effective_rank"] is not None:
            assert h["effective_rank"] == pytest.approx(w["effective_rank"], rel=1e-9)
    # Group 0 (level 1's time coordinates) is constant; the others carry variance.
    assert measured["groups"][0]["trace"] == 0.0
    assert all(g["trace"] > 0 for g in measured["groups"][1:])


def test_the_form_check_refuses_a_form_that_drops_a_direction_or_rescales_a_group(
    moments: dict[str, Any],
) -> None:
    sigma = moments["sigma"]
    factor = sim.model_form(sigma)
    values = np.einsum("ij,ij->j", factor, factor)
    dropped = np.delete(factor, int(np.argmin(values)), axis=1)
    assert sim.form_misses(sigma, dropped) != []
    rescaled = factor.copy()
    a, b = ptree.SLICES[9]
    rescaled[ptree.ORDER[a:b]] *= 1.0 + 1e-6
    misses = sim.form_misses(sigma, rescaled)
    assert "group 9 trace" in misses and "group 0 trace" not in misses
    with pytest.raises(ValueError):
        sim.check_form(sigma, dropped)


def _write_covariance(out: Path, raw: dict[str, Any], mu: F64, sigma: F64, factor: F64) -> None:
    out.mkdir(parents=True, exist_ok=True)
    record_path, arrays_path = sim.covariance_paths(out)
    data = sim._npz_bytes(mu, sigma, factor)
    arrays_path.write_bytes(data)
    record = {
        "plan_sha256": joint.digest(raw),
        "seed": sim.SEED,
        "arrays_sha256": hashlib.sha256(data).hexdigest(),
    }
    record_path.write_text(json.dumps(record), encoding="utf-8")


@pytest.fixture
def clean_code(monkeypatch: pytest.MonkeyPatch) -> None:
    """A task's start and end checks of the commit, held: the tests run in a dirty tree."""
    monkeypatch.setattr(sim, "_commit", lambda: "f" * 40)
    monkeypatch.setattr(sim, "unmoved", lambda commit, driver: None)


@pytest.mark.usefixtures("clean_code")
def test_a_task_refuses_a_model_whose_form_slips_and_runs_on_one_that_keeps_it(
    tmp_path: Path, raw: dict[str, Any], moments: dict[str, Any]
) -> None:
    """Through the task's entry point: a record whose plan, seed and arrays all check, and whose
    factor drops one direction, is refused before any draw; the same record with the measured
    factor runs and writes its record."""
    sigma = moments["sigma"]
    factor = sim.model_form(sigma)
    values = np.einsum("ij,ij->j", factor, factor)
    dropped = np.delete(factor, int(np.argmin(values)), axis=1)
    bad, good = tmp_path / "bad", tmp_path / "good"
    _write_covariance(bad, raw, moments["mu"], sigma, dropped)
    _write_covariance(good, raw, moments["mu"], sigma, factor)
    with pytest.raises(ValueError):
        sim.run_task(raw, bad, 0, n_perm=99)
    assert not (bad / "records").exists()
    path = sim.run_task(raw, good, 0, n_perm=99)
    assert path is not None and path.exists()
    doc = json.loads(path.read_text(encoding="utf-8"))
    assert set(doc["row"]["arms"]) == set(sim.ARMS) and doc["seed"] == sim.SEED
    assert sim.run_task(raw, good, 0, n_perm=99) is None  # recorded once


def test_a_covariance_of_another_plan_or_with_other_arrays_is_refused(
    tmp_path: Path, raw: dict[str, Any], moments: dict[str, Any]
) -> None:
    factor = sim.model_form(moments["sigma"])
    _write_covariance(tmp_path, raw, moments["mu"], moments["sigma"], factor)
    assert sim.load_model(tmp_path, raw).factor.shape == factor.shape
    other = {**raw, "n_days": 381}
    with pytest.raises(ValueError):
        sim.load_model(tmp_path, other)
    _, arrays_path = sim.covariance_paths(tmp_path)
    arrays_path.write_bytes(sim._npz_bytes(moments["mu"] + 1.0, moments["sigma"], factor))
    with pytest.raises(ValueError):
        sim.load_model(tmp_path, raw)


# --------------------------------------------------------------------------------------
# The statistic
# --------------------------------------------------------------------------------------


def _formula(xs: list[list[F64]], choice: list[int]) -> F64:
    """``block_statistics``' docstring formula, tile by tile, for one labelling, group by group.

    ``xs[b][j]`` holds schedule j of block b's tiles' features; ``choice[b]`` is block b's event.
    A tile weighs its block's tile count to the power −0.5, over its sample's total.
    """
    k = len(xs[0]) - 1
    w = [x[0].shape[0] ** -0.5 for x in xs]
    total = sum(wb * x[0].shape[0] for wb, x in zip(w, xs, strict=True))
    out = []
    for lo, hi in ptree.SLICES:
        cols = ptree.ORDER[lo:hi]
        sample_x = [(w[b] / total, t[cols]) for b in range(len(xs)) for t in xs[b][choice[b]]]
        sample_y = [
            (w[b] / (k * total), t[cols])
            for b in range(len(xs))
            for j in range(k + 1)
            if j != choice[b]
            for t in xs[b][j]
        ]

        def side(sample: list[tuple[float, F64]]) -> tuple[F64, float]:
            mean = sum(a * t for a, t in sample)
            own = sum(a * a for a, _ in sample)
            sq = sum(a * a * float(t @ t) for a, t in sample)
            assert isinstance(mean, np.ndarray)
            return mean, (float(mean @ mean) - sq) / (1.0 - own)

        mx, tx = side(sample_x)
        my, ty = side(sample_y)
        out.append(tx + ty - 2.0 * float(mx @ my))
    return np.asarray(out)


def test_the_statistic_path_is_block_statistics_formula_worked_tile_by_tile() -> None:
    """Three blocks of 1, 2 and 3 tiles, an event and five shadows each, read through
    ``schedule_sums``, ``arm_stats`` and ``arm_reading``; the observed whole, its groups and the
    permutation null's mean and SD against the formula at c = 0.5 under the same draws."""
    counts = [1, 2, 3]
    n = len(counts)
    rng = np.random.default_rng(7)
    model = sim.Model(mu=rng.normal(size=1364), factor=0.1 * rng.normal(size=(1364, 9)), sha256="")
    tiles = np.asarray(counts * 6, dtype=np.int64)
    zeta = rng.standard_normal((int(tiles.sum()), 9))
    features = model.mu + zeta @ model.factor.T
    edges = np.concatenate([[0], np.cumsum(tiles)])
    xs = [[features[edges[j * n + b] : edges[j * n + b + 1]] for j in range(6)] for b in range(n)]
    layout = sim.Layout(
        rows=(0, 1, 2), starts=np.zeros(0, np.int64), schedule=np.zeros(0, np.int64), tiles=tiles
    )
    schedules = tuple(
        period.Schedule(
            event_id=b,
            year=2000,
            registered_seconds=TILE * c,
            blocks=(period.Block(tiles=c, offset=0, registered=(0, TILE * c)),),
            central_block=0,
        )
        for b, c in enumerate(counts)
    )
    pplan = stage2.Plan(
        stage="tree",
        schedules=schedules,
        extents=tuple(((0, TILE * c),) for c in counts),
        sets=(),
        floors={},
        geometry=tree.Geometry(),
    )
    sources = {"A": sim.schedule_sums(zeta, model, tiles)}
    events, shadows = sim.arm_stats(sources, layout, "AA")
    n_perm, seed = 25, 99
    got = sim.arm_reading(events, shadows, pplan, seed=seed, n_perm=n_perm)
    level_weight = np.asarray([0.5 ** (2 * (g // 2 + 1)) for g in range(10)])
    observed = _formula(xs, [0, 0, 0]) * level_weight
    assert got["groups"] == pytest.approx(observed.tolist(), rel=1e-9, abs=1e-15)
    assert got["statistic"]["whole"] == pytest.approx(observed.sum(), rel=1e-9)
    assert got["statistic"]["even"] == pytest.approx(observed[0::2].sum(), rel=1e-9)
    choices = np.random.default_rng(seed).integers(0, 6, size=(n_perm, n))
    null = np.asarray([(_formula(xs, list(c)) * level_weight).sum() for c in choices])
    assert got["null_whole"]["mean"] == pytest.approx(null.mean(), rel=1e-9)
    assert got["null_whole"]["sd"] == pytest.approx(null.std(ddof=1), rel=1e-9)
    assert got["p"]["whole"] == (1 + int(np.sum(null >= observed.sum()))) / (n_perm + 1)


def test_every_arm_reads_its_own_sources_under_one_permutation_seed(
    monkeypatch: pytest.MonkeyPatch, raw: dict[str, Any]
) -> None:
    """AA and AF read the same archive events, AA and FA the same archive shadows; identical tiles
    (events 1 and 8) are identical read from the archive and differ read fresh."""
    layout = sim.tile_layout(raw)
    pplan = sim.period_plan(raw, layout)
    rng = np.random.default_rng(1)
    model = sim.Model(mu=rng.normal(size=1364), factor=rng.normal(size=(1364, 4)), sha256="")
    calls: dict[str, Any] = {}

    def capture(events: Any, shadows: Any, plan: Any, *, seed: int, n_perm: int) -> dict[str, Any]:
        calls[str(len(calls))] = (events, shadows, seed)
        return {}

    monkeypatch.setattr(sim, "arm_reading", capture)
    row = sim.run_replicate(layout, pplan, model, 6, n_perm=9)
    sources = sim.draw_sources(layout, model, 6)
    n = layout.n_rows
    for i, arm in enumerate(sim.ARMS):
        events, shadows, seed = calls[str(i)]
        assert seed == row["permutation_seed"] == sim.permutation_seed(6)
        assert np.array_equal(events.sums, sources[arm[0]][0][:n])
        assert np.array_equal(events.squares, sources[arm[0]][1][:n])
        for j, shadow in enumerate(shadows):
            assert np.array_equal(shadow.sums, sources[arm[1]][0][(j + 1) * n : (j + 2) * n])
    assert not np.array_equal(sources["A"][0], sources["F"][0])
    rows = _event_rows(raw)
    one, eight = rows[1], rows[8]
    assert np.array_equal(sources["A"][0][one], sources["A"][0][eight])
    assert not np.array_equal(sources["F"][0][one], sources["F"][0][eight])
    for j in range(1, 6):
        assert np.array_equal(sources["A"][0][j * n + one], sources["A"][0][j * n + eight])


# --------------------------------------------------------------------------------------
# The reading rule
# --------------------------------------------------------------------------------------


def _arm(
    whole: float, pair: float = 0.5, test_b: float = 0.5, excess: float = 0.0
) -> dict[str, Any]:
    return {
        "p": {"whole": whole, "even": 0.5, "odd": 0.5, "maxt": 0.5},
        "pair": pair,
        "test_b_p": test_b,
        "statistic": {"whole": excess, "even": 0.0, "odd": 0.0},
        "groups": [0.0] * 10,
        "null_whole": {"mean": 0.0, "sd": 1.0},
    }


def _records(
    out: Path,
    raw: dict[str, Any],
    arms: list[dict[str, dict[str, Any]]],
    *,
    commit: str = "a" * 40,
) -> None:
    records = out / "records"
    records.mkdir(parents=True, exist_ok=True)
    for r, row_arms in enumerate(arms):
        doc = {
            "plan_sha256": joint.digest(raw),
            "covariance_sha256": "c" * 64,
            "seed": sim.SEED,
            "row": {"replicate": r, "arms": row_arms, "seconds": {"sources": 1.0}},
            "provenance": {"git_head": commit, "wall_s": 2.0, "peak_rss_self_gb": 0.5, "host": "h"},
        }
        (records / f"{sim.task_name(r)}.json").write_text(json.dumps(doc), encoding="utf-8")


def _set(n: int, aa_rejecting: int, other_rejecting: int) -> list[dict[str, dict[str, Any]]]:
    """``n`` replicates: AA's whole rejects in the first ``aa_rejecting``, its pair and the other
    arms' whole in the first ``other_rejecting``."""
    return [
        {
            "AA": _arm(
                0.01 if r < aa_rejecting else 0.5, pair=0.01 if r < other_rejecting else 0.5
            ),
            **{a: _arm(0.01 if r < other_rejecting else 0.5) for a in ("AF", "FA", "FF")},
        }
        for r in range(n)
    ]


@pytest.mark.parametrize(
    ("n", "aa", "held"),
    [(250, 17, True), (250, 16, False), (200, 25, True), (200, 26, False)],
    ids=["0.068 held", "0.064 failed", "0.125 held", "0.130 failed"],
)
def test_a1_reads_arm_aa_s_whole_against_the_note_s_interval_inclusive(
    tmp_path: Path, raw: dict[str, Any], n: int, aa: int, held: bool
) -> None:
    """The other arms and AA's pair reject in 10% of replicates, inside the interval, so a compose
    reading any of them would hold A1 at every row of the table."""
    _records(tmp_path, raw, _set(n, aa, n // 10))
    doc = sim.compose(tmp_path, raw, replicates=n)
    assert doc["A1"]["held"] is held and doc["A1"]["count"] == aa
    assert doc["status"] == ("read" if held else "failed")
    assert ("R1" in doc) is held and ("R2" in doc) is held and ("R3" in doc) is held


def test_a_failed_a1_is_refused_through_the_command_line(
    tmp_path: Path, raw: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """``main``'s compose writes a failed result holding A1 and no arm's reading."""
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(json.dumps(raw), encoding="utf-8")
    monkeypatch.setattr(sim, "PLAN_SHA256", joint.digest(raw))
    monkeypatch.setattr(sim, "REPLICATES", 20)
    _records(tmp_path, raw, _set(20, 1, 2))
    result = tmp_path / "result.json"
    argv = [
        "x",
        "compose",
        "--plan",
        str(plan_path),
        "--out",
        str(tmp_path),
        "--result",
        str(result),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    assert sim.main() == 0
    doc = json.loads(result.read_text(encoding="utf-8"))
    assert doc["status"] == "failed" and doc["A1"]["share"] == 0.05
    assert not {"R1", "R2", "R3"} & set(doc)


def test_r1_to_r3_are_counted_and_bootstrapped_as_worked_by_hand(
    tmp_path: Path, raw: dict[str, Any]
) -> None:
    n = 20
    arms = []
    for r in range(n):
        arms.append(
            {
                # AA: two rejections at 0.05, one at 0.01; pair rejects three; Test B none.
                "AA": _arm(
                    [0.005, 0.03][r] if r < 2 else 0.5,
                    pair=0.04 if r < 3 else 0.5,
                    test_b=0.2,
                    excess=float(r),
                ),
                "AF": _arm(0.02 if r < 1 else 0.5, excess=1.0),
                "FA": _arm(0.5, excess=-1.0),
                "FF": _arm(0.5, excess=0.0),
            }
        )
    _records(tmp_path, raw, arms)
    doc = sim.compose(tmp_path, raw, replicates=n)
    assert doc["status"] == "read" and doc["A1"]["count"] == 2
    r1 = doc["R1"]["AA"]
    assert r1["whole"]["at_0.05"]["count"] == 2 and r1["whole"]["at_0.01"]["count"] == 1
    assert r1["pair"]["at_0.05"]["count"] == 3 and r1["test_b"]["at_0.05"]["count"] == 0
    assert r1["whole"]["at_0.05"]["wilson"] == pytest.approx(list(sim.wilson_ci(2, 20)))
    assert r1["whole_ks"]["mean_p"] == pytest.approx((0.005 + 0.03 + 18 * 0.5) / 20)
    assert doc["R2"]["AA-AF"]["difference"] == pytest.approx(0.05)
    assert doc["R2"]["AA-FA"]["difference"] == pytest.approx(0.10)
    assert doc["R2"]["FA-FF"] == {"difference": 0.0, "bootstrap": [0.0, 0.0], "resamples": 10_000}
    assert doc["R3"]["AA"]["mean"] == pytest.approx(9.5)
    assert doc["R3"]["AF"]["mean"] == 1.0 and doc["R3"]["FA"]["mean"] == -1.0
    # The bootstrap: the replicates resampled 10,000 times under [SEED, 41005, i].
    diff = np.asarray([1.0 if r < 2 else 0.0 for r in range(n)]) - np.asarray(
        [1.0 if r < 1 else 0.0 for r in range(n)]
    )
    idx = np.random.default_rng(np.random.SeedSequence([2026121141, 41005, 0])).integers(
        0, n, size=(10_000, n)
    )
    want = np.quantile(diff[idx].mean(axis=1), [0.025, 0.975])
    assert doc["R2"]["AA-AF"]["bootstrap"] == pytest.approx(want.tolist())


def test_records_off_the_table_another_plan_or_two_commits_are_refused(
    tmp_path: Path, raw: dict[str, Any]
) -> None:
    _records(tmp_path, raw, _set(5, 1, 1))
    assert sim.read_records(tmp_path, raw, 5)[1] == "a" * 40
    with pytest.raises(ValueError):
        sim.read_records(tmp_path, raw, 6)  # one has no record
    with pytest.raises(ValueError):
        sim.read_records(tmp_path, raw, 4)  # one is off the table
    with pytest.raises(ValueError):
        sim.read_records(tmp_path, {**raw, "n_days": 381}, 5)
    _records(tmp_path / "two", raw, _set(5, 1, 1))
    last = tmp_path / "two" / "records" / "rep_0004.json"
    doc = json.loads(last.read_text(encoding="utf-8"))
    doc["provenance"]["git_head"] = "b" * 40
    last.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ValueError):
        sim.read_records(tmp_path / "two", raw, 5)
    incomplete = _set(3, 1, 1)
    del incomplete[2]["FF"]["null_whole"]
    _records(tmp_path / "three", raw, incomplete)
    with pytest.raises(ValueError):
        sim.read_records(tmp_path / "three", raw, 3)


def test_the_packs_deal_only_what_is_not_recorded(tmp_path: Path, raw: dict[str, Any]) -> None:
    _records(tmp_path, raw, _set(3, 1, 1))
    packs = sim.due_packs(tmp_path, 4, first=10)
    assert sorted(i for p in packs for i in p) == list(range(3, 10)) and len(packs) == 4
    assert sim.due_packs(tmp_path, 2, first=3) == []
    with pytest.raises(ValueError):
        sim.due_packs(tmp_path, 0)


def test_the_command_line_refuses_a_plan_other_than_the_joint_run_s(
    tmp_path: Path, raw: dict[str, Any]
) -> None:
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError):
        sim.read_plan(path)


def test_the_seeds_are_this_tier_s_own() -> None:
    """Fixed before any replicate: 2026121141 under tags 41001-41005, the covariance's archive at a
    replicate slot no joint replicate used."""
    assert sim.SEED == 2026121141
    tags = (
        sim.TAG_COVARIANCE,
        sim.TAG_ARCHIVE,
        sim.TAG_FRESH,
        sim.TAG_PERMUTATION,
        sim.TAG_BOOTSTRAP,
    )
    assert tags == (41_001, 41_002, 41_003, 41_004, 41_005)
    assert sim.COVARIANCE_REP >= joint.REPLICATES
    want = np.random.SeedSequence([2026121141, 41_004, 3]).generate_state(1, np.uint32)[0]
    assert sim.permutation_seed(3) == int(want)
