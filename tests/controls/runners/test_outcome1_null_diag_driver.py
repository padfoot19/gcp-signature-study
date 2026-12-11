"""The period rule's null diagnosis, tier B (``scripts/study1_outcome1_null_diag.py``).

Oracles, by part:

- **(a) Arm AA** is the joint run's own code path: ``ptree.run_set`` reading through the joint
  run's ``JointSource``, its null cell's period output compared byte for byte.
- **(b) The fresh generator** is the joint run's: under the joint run's own key it reproduces
  ``joint.Archive`` and ``egg_trial_sums`` exactly.
- **(c), (d) Sharing**: the blocks' absolute places from the plan's geometry, read here; seconds
  two schedules share read equal from the archive and unequal from fresh archives, and seconds one
  schedule shares with itself (adjacent blocks' margins) read equal from its fresh archive.
- **(e) The statements**: the design note's wording, at boundaries worked by hand: a bootstrap's
  lower end at 0 from the chance (1 − k/n)ⁿ that a resample misses every differing replicate;
  Wilson's score interval computed here; KS on a uniform grid, D = 1/(2n).
- **(f) D1** through ``compose``'s real entry point, on records constructed to miss by one ulp or by
  a relative offset either side of the note's 10⁻¹², and, for where the statistic is gated, the
  owner's rule of 2026-12-11 as relayed: gated only where both records' hosts match ``^IN-\\d+$``,
  reported elsewhere, the p's and a missing statistic gated on every host. The reported offsets'
  oracle is the planted factor, (1 + 2⁻³⁰), worked by hand.
- **The job**: its text and a stand-in clone's runs, as the joint run's job is tested.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import math
import re
import subprocess
import sys
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import numpy as np
import pandas as pd
import pytest

from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.controls.phase4_control_run import MAIN_SET_START
from tests._system_path import SYSTEM_PATH

_ROOT = Path(__file__).parents[3]
_PATH = _ROOT / "scripts" / "study1_outcome1_null_diag.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_outcome1_null_diag", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_outcome1_null_diag"] = module
    spec.loader.exec_module(module)
    return module


diag = _load()
joint = diag.joint
ptree = diag.ptree
N = joint.N_EGGS
DAY = 86_400
WEEK = 7 * DAY
N_DAYS = 380
T0 = pd.Timestamp(MAIN_SET_START)
REP = 1


def _w(event: int, day: float, seconds: int) -> EventWindow:
    start = T0 + pd.Timedelta(seconds=round(day * DAY))
    return EventWindow(event, start, start + pd.Timedelta(seconds=seconds))


#: Two events that overlap (1 and 2, whose shadows then share their weeks too), one (3) of two
#: 900-s windows 100 s apart, so its two blocks share 140 margin seconds, a short one (4), one (5)
#: whose nearer weeks the rejected windows fill, so the period rule leaves it out, and one in 2001.
CALENDAR = [
    _w(1, 50.5, 1_800),
    _w(2, 50.5 + 600 / DAY, 1_200),
    _w(3, 64.25, 900),
    _w(3, 64.25 + 1_000 / DAY, 900),
    _w(4, 71.125, 600),
    _w(5, 85.75, 2_700),
    _w(6, 367.4, 1_800),
]
REJECTED = [_w(90, 85.75 + 7 * k, 2_700) for k in (-4, -3, -2, -1, 1, 2, 3, 4)]


@pytest.fixture(scope="module")
def raw(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """The joint driver's plan on :data:`CALENDAR`, 380 days, three replicates, B = 199."""
    calendar = tmp_path_factory.mktemp("plan") / "calendar.json"
    calendar.write_text("{}", encoding="utf-8")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(joint, "load_main_set_calendar", lambda path: list(CALENDAR))
        mp.setattr(joint, "load_calendar", lambda path: (list(CALENDAR), list(REJECTED)))
        plan: dict[str, Any] = joint.plan_json(calendar, replicates=3, n_days=N_DAYS)
    plan["geometry"]["B"] = 199
    normalised: dict[str, Any] = json.loads(json.dumps(plan))
    return normalised


@pytest.fixture(scope="module")
def arms(raw: dict[str, Any]) -> dict[str, Any]:
    """Replicate :data:`REP`'s four arms on the small plan."""
    out, _ = diag.run_arms(raw, REP)
    result: dict[str, Any] = out
    return result


def _span(first: int, n: int) -> set[int]:
    return set(range(first, first + n))


def _at(stream: np.ndarray, first: int, seconds: Sequence[int]) -> np.ndarray:
    return stream[[s - first for s in seconds]]


# --------------------------------------------------------------------------------------
# (a) Arm AA is the joint run's own period reading
# --------------------------------------------------------------------------------------


@pytest.mark.slow
def test_arm_aa_is_the_joint_run_s_period_reading_byte_for_byte(
    monkeypatch: pytest.MonkeyPatch, raw: dict[str, Any], arms: dict[str, Any]
) -> None:
    """Oracle: ``ptree.run_set`` through ``JointSource``, the path every joint record ran.

    The plan holds the null cell alone; Test C's classifier is stood in for, as the joint run's
    own Phase-3 test does, since it reads nothing the period rule reads.
    """
    monkeypatch.setattr(
        ptree,
        "run_test_c_on_features",
        lambda x, y, **kw: SimpleNamespace(full_signature_auc=0.5),
    )
    plan = joint.tree_plan(raw)
    plan = replace(plan, sets=tuple((joint.NULL,) for _ in plan.sets))
    source = joint.JointSource(
        joint.read_geometry(raw), plan.geometry, REP, joint.plants(joint.plan_calendar(raw))
    )
    row = ptree.run_set(plan, "plain", REP, source=source)
    stored = json.loads(json.dumps(row["cells"][joint.NULL]["period"]))
    aa = arms["AA"]
    assert aa["p"] == {k: stored["p"][k] for k in diag.P_PARTS}
    assert aa["test_b_p"] == stored["test_b_p"]
    assert aa["statistic"] == stored["statistic"]
    assert aa["groups"] == stored["groups"]
    assert diag.d1_misses(aa, stored) == ([], 0.0)
    # D1 is not vacuous on this pair: an arm that reads fresh seconds misses the stored record.
    for name in ("AF", "FA", "FF"):
        misses, offset = diag.d1_misses(arms[name], stored)
        assert "statistic.whole" in misses and offset > 1e-3


def test_each_arm_s_null_summary_is_of_the_draws_its_p_counts(
    raw: dict[str, Any], arms: dict[str, Any]
) -> None:
    """Oracle: the B permuted wholes rebuilt here from ``period_groups``' draws, each group at
    c^{2n}, and the p counted from them by (1 + #{≥}) / (B + 1)."""
    plan = joint.tree_plan(raw)
    geometry = joint.read_geometry(raw)
    rows = geometry.period_events
    pplan = replace(
        plan,
        schedules=tuple(plan.schedules[e] for e in rows),
        extents=tuple(plan.extents[e] for e in rows),
    )
    source = joint.JointSource(geometry, plan.geometry, REP, joint.plants(joint.plan_calendar(raw)))
    seed = int(source.seq(5, 0, 1).generate_state(1, dtype=np.uint32)[0])
    shadows = [
        ptree.schedule_stats(pplan, lambda e, k, j=j: source.shadow(j, rows[e], k))
        for j in range(5)
    ]
    events = ptree.schedule_stats(pplan, lambda e, k: source.event(0, rows[e], k))
    obs, perm = ptree.period_groups(events, shadows, pplan, seed=seed, n_perm=199)
    c = ptree.C_PHI
    weights = np.repeat([c ** (2 * n) for n in range(1, obs.size // 2 + 1)], 2)
    draws = (perm * weights).sum(axis=1)
    whole = float((obs * weights).sum())
    summary = arms["AA"]["null_whole"]
    assert summary["B"] == 199
    assert summary["mean"] == pytest.approx(float(draws.mean()), rel=1e-12)
    assert summary["sd"] == pytest.approx(float(np.std(draws, ddof=1)), rel=1e-12)
    assert arms["AA"]["statistic"]["whole"] == pytest.approx(whole, rel=1e-12)
    assert arms["AA"]["p"]["whole"] == (1 + int(np.sum(draws >= whole))) / 200
    assert arms["AA"]["pair"] == min(1.0, 2 * min(arms["AA"]["p"]["even"], arms["AA"]["p"]["odd"]))


def test_an_arm_whose_draws_do_not_give_its_p_back_is_refused(
    monkeypatch: pytest.MonkeyPatch, raw: dict[str, Any]
) -> None:
    """R3's summary must be of the draws the p counts: a reading whose whole p is not theirs
    (here moved by one permutation, 1/(B + 1)) stops the replicate, through ``run_arms``."""
    real = ptree.period_reading

    def moved(observed: Any, permuted: Any) -> dict[str, Any]:
        out: dict[str, Any] = real(observed, permuted)
        out["p"]["whole"] += 1 / 200
        return out

    monkeypatch.setattr(ptree, "period_reading", moved)
    with pytest.raises(RuntimeError):
        diag.run_arms(raw, REP)


# --------------------------------------------------------------------------------------
# (b) The fresh archive is the joint run's generator
# --------------------------------------------------------------------------------------


def test_the_joint_run_s_own_key_reproduces_its_archive() -> None:
    """Oracle: ``joint.Archive``, the generator every joint record read, at the same blocks."""
    for rep in (0, 3):
        ours, theirs = diag.KeyedArchive.of_joint_run(rep), joint.Archive(rep)
        for first, n in ((-joint.KEY_LEAD, 2), (-3, 5), (0, 1), (14_543, 3)):
            assert np.array_equal(ours.z0(first, n), theirs.z0(first, n))
            assert np.array_equal(ours.eps(first, n), theirs.eps(first, n))
        null = joint.Plant([])
        for first, n in ((1_234, 1_140), (-joint.KEY_LEAD * 300 + 5, 700)):
            a, miss_a = joint.egg_trial_sums(ours, null, first, n)
            b, miss_b = joint.egg_trial_sums(theirs, null, first, n)
            assert np.array_equal(a, b) and miss_a == miss_b
    # The mirror: a fresh key is not the joint run's, at the same blocks.
    fresh = diag.KeyedArchive.fresh(0, diag.KIND_EVENT, 0, 0)
    assert not np.array_equal(fresh.z0(0, 2), joint.Archive(0).z0(0, 2))
    assert fresh.z_key[0] == 2026121141 != joint.SEED
    with pytest.raises(ValueError):
        fresh.z0(-joint.KEY_LEAD - 1, 1)


def test_each_fresh_schedule_reads_an_archive_of_its_own() -> None:
    """Oracle: the key the docstring names, ``[SEED, tag, replicate, kind, e, j, block]``, drawn
    here by hand; and every (replicate, kind, e, j) a different archive."""
    archive = diag.KeyedArchive.fresh(2, diag.KIND_SHADOW, 4, 3)
    lead = joint.KEY_LEAD
    seq = np.random.SeedSequence([2026121141, 21, 2, 1, 4, 3, 7 + lead])
    assert np.array_equal(archive.z0(7, 1), np.random.default_rng(seq).standard_normal(300))
    seq = np.random.SeedSequence([2026121141, 22, 2, 1, 4, 3, 7 + lead])
    assert np.array_equal(archive.eps(7, 1), np.random.default_rng(seq).standard_normal((300, N)))
    keys = [(2, 1, 4, 3), (3, 1, 4, 3), (2, 0, 4, 3), (2, 1, 5, 3), (2, 1, 4, 2)]
    blocks = [diag.KeyedArchive.fresh(*k).z0(7, 1) for k in keys]
    assert all(not np.array_equal(a, b) for i, a in enumerate(blocks) for b in blocks[i + 1 :])


# --------------------------------------------------------------------------------------
# (c), (d) What fresh reads share
# --------------------------------------------------------------------------------------


def test_a_fresh_read_is_its_block_at_its_true_place(raw: dict[str, Any]) -> None:
    """Oracle: the joint run's ``egg_trial_sums`` under the null plant, on the schedule's own
    archive, at the place ``JointSource`` reads the same block: an event's at its block, a
    shadow's moved by its week."""
    geometry = joint.read_geometry(raw)
    fresh = diag.FreshSource(geometry, REP)
    null = joint.Plant([])
    for e, k in ((0, 0), (2, 1), (5, 0)):
        first, n = geometry.blocks[e][k]
        archive = diag.KeyedArchive.fresh(REP, diag.KIND_EVENT, e, 0)
        assert np.array_equal(fresh.event(e, k), joint.egg_trial_sums(archive, null, first, n)[0])
        for j, week in enumerate(geometry.shadow_weeks[e]):
            archive = diag.KeyedArchive.fresh(REP, diag.KIND_SHADOW, e, j)
            want, _ = joint.egg_trial_sums(archive, null, first + WEEK * week, n)
            assert np.array_equal(fresh.shadow(j, e, k), want)
    assert fresh.max_miss < 1e-12 and fresh.seconds_read > 0


def test_two_schedules_sharing_seconds_in_the_archive_read_apart_when_fresh(
    raw: dict[str, Any],
) -> None:
    """Events 1 and 2 overlap, and so do their shadows, which take the same weeks."""
    geometry = joint.read_geometry(raw)
    source = joint.JointSource(
        geometry, joint.tree_plan(raw).geometry, REP, joint.plants(joint.plan_calendar(raw))
    )
    fresh = diag.FreshSource(geometry, REP)
    (f1, n1), (f2, n2) = geometry.blocks[0][0], geometry.blocks[1][0]
    shared = sorted(_span(f1, n1) & _span(f2, n2))
    assert len(shared) == 1_140
    a1, a2 = (_at(source.event(0, e, 0), f, shared) for e, f in ((0, f1), (1, f2)))
    assert np.array_equal(a1, a2)
    x1, x2 = (_at(fresh.event(e, 0), f, shared) for e, f in ((0, f1), (1, f2)))
    assert np.mean(x1 == x2) < 0.01
    assert np.mean(x1 == a1) < 0.01
    weeks1, weeks2 = geometry.shadow_weeks[0], geometry.shadow_weeks[1]
    pairs = [(i, j) for i, w in enumerate(weeks1) for j, v in enumerate(weeks2) if w == v]
    assert len(pairs) == 5
    for i, j in pairs:
        s1, s2 = f1 + WEEK * weeks1[i], f2 + WEEK * weeks2[j]
        moved = sorted(_span(s1, n1) & _span(s2, n2))
        assert len(moved) == 1_140
        assert np.array_equal(
            _at(source.shadow(i, 0, 0), s1, moved), _at(source.shadow(j, 1, 0), s2, moved)
        )
        y1, y2 = _at(fresh.shadow(i, 0, 0), s1, moved), _at(fresh.shadow(j, 1, 0), s2, moved)
        assert np.mean(y1 == y2) < 0.01
    with pytest.raises(ValueError):
        fresh.shadow(0, 4, 0)


def test_a_fresh_schedule_keeps_the_seconds_its_adjacent_blocks_share(
    raw: dict[str, Any],
) -> None:
    """Event 3's two blocks share 140 margin seconds: one fresh archive reads them once."""
    geometry = joint.read_geometry(raw)
    fresh = diag.FreshSource(geometry, REP)
    (f0, n0), (f1, n1) = geometry.blocks[2]
    shared = sorted(_span(f0, n0) & _span(f1, n1))
    assert len(shared) == 140
    assert np.array_equal(_at(fresh.event(2, 0), f0, shared), _at(fresh.event(2, 1), f1, shared))
    for j, week in enumerate(geometry.shadow_weeks[2]):
        a, b = fresh.shadow(j, 2, 0), fresh.shadow(j, 2, 1)
        moved = [s + WEEK * week for s in shared]
        assert np.array_equal(_at(a, f0 + WEEK * week, moved), _at(b, f1 + WEEK * week, moved))
    # The mirror: another schedule, or another replicate, reads other seconds at the same places.
    other = diag.FreshSource(geometry, REP + 1)
    assert np.mean(other.event(2, 0) == fresh.event(2, 0)) < 0.01
    assert np.mean(fresh.shadow(0, 2, 0) == fresh.shadow(1, 2, 0)) < 0.01


# --------------------------------------------------------------------------------------
# Constructed records
# --------------------------------------------------------------------------------------


def _small_raw(n: int) -> dict[str, Any]:
    """A plan ``joint.check_plan`` accepts, with ``n`` replicates and no schedule."""
    return {
        "driver": "study1_outcome1_joint",
        "seed": joint.SEED,
        "cells": [list(c) for c in joint.CELLS],
        "floors": dict(joint.PERIOD_FLOORS),
        "central_floors": dict(ptree.CENTRAL_FLOORS),
        "replicates": n,
        "n_days": 2,
        "schedules": [],
        "absolute": {"blocks": []},
        "extents": [],
    }


def _arm(
    whole: float = 0.5, *, stat: float = 1e-6, mean: float = 0.0, sd: float = 1e-6
) -> dict[str, Any]:
    return {
        "p": {"whole": whole, "even": 0.5, "odd": 0.25, "maxt": 0.4},
        "pair": 0.5,
        "test_b_p": 0.3,
        "statistic": {"whole": stat, "even": stat / 4, "odd": 3 * stat / 4},
        "groups": [stat],
        "null_whole": {"mean": mean, "sd": sd, "B": 10_000},
    }


#: The hosts a record pair names unless a test gives its own: (the joint run's, the diagnosis's),
#: both Vanda IN nodes, so the statistic is gated.
_IN_PAIR: tuple[object, object] = ("IN-004", "IN-003")


def _write(
    tmp: Path,
    rows: Sequence[Mapping[str, Mapping[str, Any]]],
    *,
    stored: Mapping[int, Mapping[str, Any]] | None = None,
    hosts: Mapping[int, tuple[object, object]] | None = None,
) -> tuple[dict[str, Any], Path, Path]:
    """Write each replicate's record and the joint run's stored record of it.

    The stored reading is arm AA's unless ``stored`` gives replicate r's own; the hosts are
    :data:`_IN_PAIR` unless ``hosts`` gives replicate r's (stored, diagnosis) pair, ``None`` for a
    record naming no host.
    """
    raw = _small_raw(len(rows))
    records, joint_records = tmp / "records", tmp / "joint"
    records.mkdir()
    joint_records.mkdir()
    for r, arms in enumerate(rows):
        held_host, diag_host = (hosts or {}).get(r, _IN_PAIR)
        doc = {
            "measurement": "study1_outcome1_null_diag",
            "plan_sha256": joint.digest(raw),
            "seed": diag.SEED,
            "joint_seed": joint.SEED,
            "replicate": r,
            "arms": arms,
            "seconds": {"archive_shadows": 1.0, "test_AA": 0.5},
            "provenance": {
                "git_head": "c0ffee",
                "host": diag_host,
                "wall_s": 3.0,
                "peak_rss_self_gb": 4.0,
            },
        }
        (records / diag.record_name(r)).write_text(json.dumps(doc))
        period = dict((stored or {}).get(r, arms["AA"]))
        held = {
            "kind": "p3",
            "plan_sha256": joint.digest(raw),
            "row": {"replicate": r, "cells": {"null": {"period": period}}},
            "provenance": {"git_head": "d93510a1", "host": held_host},
        }
        (joint_records / f"p3_r{r:04d}.json").write_text(json.dumps(held))
    return raw, records, joint_records


def _rows(whole: Mapping[str, Sequence[float]]) -> list[dict[str, dict[str, Any]]]:
    n = len(whole["AA"])
    return [{a: _arm(whole[a][r]) for a in diag.ARM_NAMES} for r in range(n)]


def _compose(
    tmp: Path, rows: Sequence[Mapping[str, Mapping[str, Any]]], **kw: Any
) -> dict[str, Any]:
    raw, records, joint_records = _write(tmp, rows, **kw)
    doc: dict[str, Any] = diag.compose(records, joint_records, raw)
    return doc


def _rejecting(n: int, k: int) -> list[float]:
    """Whole p's of n replicates, the first k under 0.05."""
    return [0.01] * k + [0.5] * (n - k)


# --------------------------------------------------------------------------------------
# (e) The statements at their boundaries
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(("statement", "against"), [("S1", "AF"), ("S2", "FA")])
@pytest.mark.parametrize("k", [3, 4])
def test_a_difference_is_resolved_only_when_its_interval_clears_zero(
    tmp_path: Path, statement: str, against: str, k: int
) -> None:
    """AA rejects on k replicates more than the arm it is read against, nowhere else.

    Oracle: a resample misses all k with chance (1 − k/n)ⁿ, 0.049 at k = 3 and 0.018 at k = 4
    for n = 400. Above 0.025 the interval's lower end sits at 0 ("Not resolved"); below, at 1/n.
    """
    n = 400
    assert ((1 - 3 / n) ** n > 0.025) and ((1 - 4 / n) ** n < 0.025)
    whole = {a: _rejecting(n, 0) for a in diag.ARM_NAMES}
    whole["AA"] = _rejecting(n, k)
    other = {"AF": "FA", "FA": "AF"}[against]
    whole[other] = _rejecting(n, k)  # the other difference is read at zero
    doc = _compose(tmp_path, _rows(whole))
    assert doc["status"] == "read"
    pair = doc["R2"][f"AA-{against}"]
    assert pair["delta"] == k / n
    assert (pair["bootstrap"][0] > 0.0) == (k == 4)
    assert pair["bootstrap"][0] in (0.0, 1 / n)
    resolved = {"S1": diag.S1_RESOLVED, "S2": diag.S2_RESOLVED}[statement]
    assert doc[statement] == (resolved if k == 4 else diag.NOT_RESOLVED)
    assert doc["S2" if statement == "S1" else "S1"] == diag.NOT_RESOLVED
    assert doc["R2"][f"AA-{other}"]["bootstrap"] == [0.0, 0.0]


def _wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """Wilson's score interval, from its formula (Wilson 1927), not the driver's helper."""
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z / (1 + z * z / n) * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return centre - half, centre + half


def _s3_counts(n: int) -> tuple[int, int]:
    """The largest count whose interval lies below 0.05, and the smallest whose lies above it."""
    below = max(k for k in range(n) if _wilson(k, n)[1] < 0.05)
    above = min(k for k in range(n) if _wilson(k, n)[0] > 0.05)
    return below, above


def test_s3_reads_r_ff_s_wilson_interval_against_the_level(tmp_path: Path) -> None:
    n = 400
    below, above = _s3_counts(n)
    assert below < 20 < above
    cases = {
        below: None,
        below + 1: diag.S3_HOLDS,
        20: diag.S3_HOLDS,
        above - 1: diag.S3_HOLDS,
        above: diag.S3_EXCESS,
    }
    for i, (k, want) in enumerate(cases.items()):
        whole = {a: _rejecting(n, 0) for a in diag.ARM_NAMES}
        whole["FF"] = _rejecting(n, k)
        tmp = tmp_path / str(i)
        tmp.mkdir()
        doc = _compose(tmp, _rows(whole))
        wilson = doc["R1"]["FF"]["whole"]["0.05"]["wilson"]
        assert wilson == pytest.approx(list(_wilson(k, n)), rel=1e-12)
        assert doc["S3"] == want, k


def test_the_statements_hold_at_their_exact_boundaries() -> None:
    """The interval's ends are read as the note words them: "above 0" excludes 0, "contains
    0.05" includes its ends. Offsets of 2⁻⁴⁰ are exactly representable beside both."""
    tiny = 2.0**-40
    assert diag.s1([0.0, 0.5]) == diag.NOT_RESOLVED
    assert diag.s1([tiny, 0.5]) == diag.S1_RESOLVED
    assert diag.s2([-0.1, 0.5]) == diag.NOT_RESOLVED and diag.s2([tiny, 1.0]) == diag.S2_RESOLVED
    assert diag.s3([0.05, 0.2]) == diag.S3_HOLDS
    assert diag.s3([0.01, 0.05]) == diag.S3_HOLDS
    assert diag.s3([0.05 + tiny, 0.2]) == diag.S3_EXCESS
    assert diag.s3([0.01, 0.05 - tiny]) is None


def test_a_rejection_is_a_p_below_the_level(tmp_path: Path) -> None:
    """p = 0.05 does not reject at 0.05, the next float below does; likewise at 0.01, and the
    pair and Test B are read the same way."""
    below5, below1 = np.nextafter(0.05, 0.0), np.nextafter(0.01, 0.0)
    whole = {a: [0.05, float(below5), 0.01, float(below1)] for a in diag.ARM_NAMES}
    doc = _compose(tmp_path, _rows(whole))
    r1 = doc["R1"]["AA"]["whole"]
    assert (r1["0.05"]["count"], r1["0.01"]["count"]) == (3, 1)
    assert doc["R1"]["AA"]["pair"]["0.05"]["count"] == 0  # every pair is 0.5
    assert doc["R1"]["AA"]["test_b"]["0.05"]["count"] == 0  # every Test B is 0.3


def test_r1_reads_the_joint_run_s_figure_and_the_p_s_against_uniform(tmp_path: Path) -> None:
    """Oracle: the design note's own figure, 37 of 400 at 0.05 in Wilson [0.068, 0.125]; and on
    the grid p_i = (i + 1/2)/n the KS distance from uniform is exactly 1/(2n), the mean 1/2."""
    n = 400
    grid = [(i + 0.5) / n for i in range(n)]
    whole = dict.fromkeys(diag.ARM_NAMES, grid)
    whole["AA"] = _rejecting(n, 37)
    doc = _compose(tmp_path, _rows(whole))
    r1 = doc["R1"]["AA"]["whole"]["0.05"]
    assert r1["count"] == 37 and r1["rate"] == 0.0925
    assert [round(v, 3) for v in r1["wilson"]] == [0.068, 0.125]
    ks = doc["R1"]["FF"]["whole_p"]
    assert ks["ks_distance"] == pytest.approx(1 / (2 * n), rel=1e-12)
    assert ks["mean"] == pytest.approx(0.5, rel=1e-12) and ks["ks_p"] > 0.99
    assert doc["R1"]["AA"]["whole_p"]["ks_p"] < 1e-6


def test_r3_is_the_mean_standardised_excess_with_its_bootstrap(tmp_path: Path) -> None:
    """Oracle: (observed − mean) / SD typed by hand per replicate, and their mean."""
    rows = []
    by_hand = []
    for r in range(10):
        stat, mean, sd = 1e-6 * (r + 1), 2e-7 * r, 1e-7 * (1 + r % 3)
        row = {a: _arm() for a in diag.ARM_NAMES}
        row["FA"] = _arm(stat=stat, mean=mean, sd=sd)
        rows.append(row)
        by_hand.append((stat - mean) / sd)
    doc = _compose(tmp_path, rows)
    r3 = doc["R3"]["FA"]
    assert r3["mean"] == pytest.approx(float(np.mean(by_hand)), rel=1e-12)
    assert r3["bootstrap"][0] < r3["mean"] < r3["bootstrap"][1]
    assert doc["R3"]["AA"]["mean"] == 1.0 and doc["R3"]["AA"]["bootstrap"] == [1.0, 1.0]


def test_the_bootstrap_is_paired_and_its_seed_fixed(tmp_path: Path) -> None:
    """Arms rejecting on the same replicates differ by exactly 0 in every resample, which an
    unpaired resample would not give; the same records give the same intervals."""
    n = 200
    rng = np.random.default_rng(5)
    p = [float(v) for v in rng.uniform(0, 0.2, n)]
    whole = {"AA": p, "AF": p, "FA": [0.5] * n, "FF": p}
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    doc = _compose(a, _rows(whole))
    assert doc["R2"]["AF-FF"]["bootstrap"] == [0.0, 0.0]
    assert doc["R2"]["AA-AF"]["bootstrap"] == [0.0, 0.0]
    low, high = doc["R2"]["AA-FA"]["bootstrap"]
    assert low > 0.0 and low < doc["R2"]["AA-FA"]["delta"] < high
    assert doc["R2"]["resamples"] == 10_000
    assert _compose(b, _rows(whole))["R2"] == doc["R2"]
    idx = diag.bootstrap_indices(n)
    want = np.random.default_rng(np.random.SeedSequence([2026121141, 23])).integers(
        0, n, size=(10_000, n)
    )
    assert np.array_equal(idx, want)


# --------------------------------------------------------------------------------------
# (f) D1, and D2, through compose
# --------------------------------------------------------------------------------------


def _one_ulp(x: float) -> float:
    return float(np.nextafter(x, 1.0))


@pytest.mark.parametrize(
    "fault",
    ["p_whole", "p_even", "p_odd", "p_maxt", "test_b", "statistic_far", "statistic_missing"],
)
def test_d1_refuses_a_replicate_whose_arm_aa_misses_its_stored_record(
    tmp_path: Path, fault: str
) -> None:
    """One replicate of three is off, by one ulp in a p or by 2⁻³⁰ ≈ 9.3 × 10⁻¹⁰ relative in the
    statistic; compose then reads no rate."""
    rows = _rows({a: [0.3, 0.02, 0.6] for a in diag.ARM_NAMES})
    stored = json.loads(json.dumps(rows[1]["AA"]))
    if fault.startswith("p_"):
        part = fault[2:]
        stored["p"][part] = _one_ulp(stored["p"][part])
    elif fault == "test_b":
        stored["test_b_p"] = _one_ulp(stored["test_b_p"])
    elif fault == "statistic_far":
        stored["statistic"]["odd"] *= 1 + 2.0**-30
    else:
        del stored["statistic"]["whole"]
    doc = _compose(tmp_path, rows, stored={1: stored})
    assert doc["status"] == "failed" and doc["failed"] == ["D1"]
    assert doc["D"]["D1"]["n_failures"] == 1
    assert doc["D"]["D1"]["failures"][0].startswith("r1 (IN/IN):")
    assert "R1" not in doc and "S1" not in doc


def test_d1_reads_the_statistic_to_one_in_a_trillion_and_the_rest_exactly(tmp_path: Path) -> None:
    """The mirror: a statistic 2⁻⁴⁵ ≈ 2.8 × 10⁻¹⁴ off, inside the note's 10⁻¹², is read."""
    rows = _rows({a: [0.3, 0.02, 0.6] for a in diag.ARM_NAMES})
    stored = json.loads(json.dumps(rows[2]["AA"]))
    stored["statistic"]["whole"] *= 1 + 2.0**-45
    doc = _compose(tmp_path, rows, stored={2: stored})
    assert doc["status"] == "read"
    assert 0.0 < doc["D"]["D1"]["by_host_class"]["IN/IN"]["largest_relative"] < 1e-12
    assert doc["D"]["D1"]["checked"] == doc["D"]["D1"]["statistic_gated"] == 3


#: The pilot's offset scale (3e-10 to 1.1e-8 relative against Atlas's records): 2⁻³⁰ ≈ 9.3e-10.
_FAR = 2.0**-30


def _off_in_even(rows: Sequence[Mapping[str, Mapping[str, Any]]], r: int) -> dict[str, Any]:
    """Replicate r's arm AA as stored, its even statistic (1 + 2⁻³⁰) times arm AA's."""
    stored: dict[str, Any] = json.loads(json.dumps(rows[r]["AA"]))
    stored["statistic"]["even"] *= 1 + _FAR
    return stored


@pytest.mark.parametrize(
    ("held_host", "diag_host", "gated"),
    [
        ("IN-004", "IN-003", True),
        ("IN-10", "IN-020", True),
        ("cnode-33-43-36", "IN-004", False),
        ("CN-159", "IN-003", False),
        ("IN-004", "CN-159", False),
        ("IN-004", "cnode-33-43-36", False),
        ("in-004", "IN-003", False),
        ("IN-004x", "IN-003", False),
        ("IN-004\n", "IN-003", False),
        (None, "IN-003", False),
        ("IN-004", None, False),
    ],
)
def test_d1_gates_the_statistic_only_where_in_nodes_wrote_both_records(
    tmp_path: Path, held_host: object, diag_host: object, gated: bool
) -> None:
    """Oracle: the owner's rule of 2026-12-11, as relayed: the statistic is gated at 10⁻¹² only
    where both hosts match ``^IN-\\d+$`` as a whole name; any other pair, a CN or Atlas node on
    either side or a record naming none, is reported. The offset is 2⁻³⁰ of the stored value,
    outside 10⁻¹²; reported, it reads (1 + 2⁻³⁰) worked by hand."""
    rows = _rows({a: [0.3, 0.02, 0.6] for a in diag.ARM_NAMES})
    doc = _compose(
        tmp_path, rows, stored={1: _off_in_even(rows, 1)}, hosts={1: (held_host, diag_host)}
    )
    d1 = doc["D"]["D1"]
    assert d1["checked"] == 3 and d1["rule"] == diag.D1_RULE and d1["statistic_rtol"] == 1e-12
    if gated:
        assert doc["status"] == "failed" and doc["failed"] == ["D1"]
        assert d1["failures"] == ["r1 (IN/IN): statistic.even"]
        assert d1["statistic_gated"] == 3 and d1["reported"] == []
        return
    assert doc["status"] == "read" and d1["held"] and d1["failures"] == []
    assert d1["statistic_gated"] == 2 and d1["statistic_reported"] == 1
    (row,) = d1["reported"]
    even = 0.25e-6  # _arm's even statistic
    assert row["replicate"] == 1 and row["stored_host"] == held_host
    assert row["diagnosis_host"] == diag_host
    assert row["offsets"]["even"]["relative"] == pytest.approx(_FAR / (1 + _FAR), rel=1e-9)
    assert row["offsets"]["even"]["absolute"] == pytest.approx(even * _FAR, rel=1e-6)
    assert row["offsets"]["whole"] == {"relative": 0.0, "absolute": 0.0}
    tally = d1["by_host_class"][row["host_class"]]
    assert tally["gated"] is False and tally["count"] == 1
    assert tally["largest_relative"] == row["offsets"]["even"]["relative"]
    assert d1["by_host_class"]["IN/IN"] == {
        "gated": True,
        "count": 2,
        "largest_relative": 0.0,
        "largest_absolute": 0.0,
    }


def test_d1_reads_the_pilot_s_hosts_by_class(tmp_path: Path) -> None:
    """The pilot's shape: Atlas wrote replicate 0's stored record, CN-159 replicate 1's, an IN node
    replicate 2's, every diagnosis on an IN node, the first two off by 2⁻³⁰. Oracle: the rule,
    by host-class pair: two reported, one gated, read."""
    rows = _rows({a: [0.3, 0.02, 0.6] for a in diag.ARM_NAMES})
    hosts = {0: ("cnode-33-43-36", "IN-004"), 1: ("CN-159", "IN-001"), 2: ("IN-010", "IN-003")}
    stored = {0: _off_in_even(rows, 0), 1: _off_in_even(rows, 1)}
    doc = _compose(tmp_path, rows, stored=stored, hosts=hosts)
    d1 = doc["D"]["D1"]
    assert doc["status"] == "read" and d1["held"]
    assert {k: v["count"] for k, v in d1["by_host_class"].items()} == {
        "CN/IN": 1,
        "IN/IN": 1,
        "cnode/IN": 1,
    }
    assert [r["replicate"] for r in d1["reported"]] == [0, 1]
    assert (d1["statistic_gated"], d1["statistic_reported"]) == (1, 2)


_HOST_PAIRS = [
    ("IN-004", "IN-003"),
    ("cnode-33-43-36", "IN-004"),
    ("CN-159", "IN-003"),
    ("IN-004", "CN-159"),
    (None, None),
]


@pytest.mark.parametrize("hosts", _HOST_PAIRS)
@pytest.mark.parametrize("field", ["whole", "even", "odd", "maxt", "test_b_p"])
def test_d1_gates_every_p_exactly_on_every_host(
    tmp_path: Path, hosts: tuple[object, object], field: str
) -> None:
    """Oracle: the rule's first clause, every p exact on every replicate: one ulp off fails."""
    rows = _rows({a: [0.3, 0.02, 0.6] for a in diag.ARM_NAMES})
    stored: dict[str, Any] = json.loads(json.dumps(rows[1]["AA"]))
    if field == "test_b_p":
        stored["test_b_p"] = _one_ulp(stored["test_b_p"])
    else:
        stored["p"][field] = _one_ulp(stored["p"][field])
    doc = _compose(tmp_path, rows, stored={1: stored}, hosts={1: hosts})
    name = field if field == "test_b_p" else f"p.{field}"
    assert doc["status"] == "failed" and doc["failed"] == ["D1"]
    assert doc["D"]["D1"]["failures"] == [f"r1 ({'/'.join(map(diag.host_class, hosts))}): {name}"]


@pytest.mark.parametrize("hosts", _HOST_PAIRS)
@pytest.mark.parametrize(("side", "fault"), [("stored", "del"), ("stored", "nan"), ("arm", "str")])
def test_d1_fails_a_missing_statistic_on_every_host(
    tmp_path: Path, hosts: tuple[object, object], side: str, fault: str
) -> None:
    """Oracle: the rule's last clause, a statistic missing or not a finite number fails anywhere.

    A NaN stored or a string in the record are faults D2 does not see on the stored side.
    """
    rows = _rows({a: [0.3, 0.02, 0.6] for a in diag.ARM_NAMES})
    stored: dict[str, Any] = json.loads(json.dumps(rows[1]["AA"]))
    if fault == "del":
        del stored["statistic"]["odd"]
    elif fault == "nan":
        stored["statistic"]["odd"] = math.nan
    raw, records, joint_records = _write(tmp_path, rows, stored={1: stored}, hosts={1: hosts})
    if side == "arm":
        path = records / diag.record_name(1)
        doc = json.loads(path.read_text())
        doc["arms"]["AA"]["statistic"]["odd"] = "0.75e-6"
        path.write_text(json.dumps(doc))
    d1 = diag.check_d1(*diag.read_docs(records, raw)[:2], joint_records, raw)
    assert not d1["held"]
    assert d1["failures"] == [f"r1 ({'/'.join(map(diag.host_class, hosts))}): statistic.odd"]
    assert diag.compose(records, joint_records, raw)["status"] == "failed"


def test_d1_refuses_a_stored_record_of_another_plan_or_none(tmp_path: Path) -> None:
    rows = _rows({a: [0.3, 0.02, 0.6] for a in diag.ARM_NAMES})
    raw, records, joint_records = _write(tmp_path, rows)
    path = joint_records / "p3_r0000.json"
    held = json.loads(path.read_text())
    path.write_text(json.dumps({**held, "plan_sha256": "0" * 64}))
    (joint_records / "p3_r0002.json").unlink()
    doc = diag.compose(records, joint_records, raw)
    assert doc["status"] == "failed" and doc["failed"] == ["D1"]
    assert doc["D"]["D1"]["n_failures"] == 2 and doc["D"]["D1"]["checked"] == 1


@pytest.mark.parametrize("fault", ["no_record", "no_arm", "no_sd", "zero_sd", "pair", "p_range"])
def test_d2_refuses_a_record_short_of_an_arm_or_a_summary(tmp_path: Path, fault: str) -> None:
    rows = _rows({a: [0.3, 0.02, 0.6] for a in diag.ARM_NAMES})
    if fault == "no_arm":
        del rows[1]["FF"]
    elif fault == "no_sd":
        del rows[1]["AF"]["null_whole"]["sd"]
    elif fault == "zero_sd":
        rows[1]["FA"]["null_whole"]["sd"] = 0.0
    elif fault == "pair":
        rows[1]["FF"]["pair"] = 0.25
    elif fault == "p_range":
        rows[1]["AF"]["p"]["maxt"] = 0.0
    raw, records, joint_records = _write(tmp_path, rows)
    if fault == "no_record":
        (records / diag.record_name(1)).unlink()
    doc = diag.compose(records, joint_records, raw)
    assert doc["status"] == "failed" and "D2" in doc["failed"]
    assert doc["D"]["D2"]["n_failures"] == 1 and doc["D"]["D2"]["failures"][0].startswith("r1")
    assert "R1" not in doc


def test_clean_records_are_read_and_name_their_seed_and_commit(tmp_path: Path) -> None:
    rows = _rows({a: [0.3, 0.02, 0.6] for a in diag.ARM_NAMES})
    doc = _compose(tmp_path, rows)
    assert doc["status"] == "read" and doc["seed"] == 2026121141
    assert doc["commit"] == "c0ffee" and doc["replicates"] == 3 and doc["pilot"] is False
    assert doc["D"]["D1"]["held"] and doc["D"]["D2"]["held"]
    assert doc["cost"]["wall_s"]["max"] == 3.0 and doc["cost"]["by_step_mean_s"]["test_AA"] == 0.5
    assert set(doc["R1"]) == set(diag.ARM_NAMES)


def test_records_off_the_plan_or_naming_two_commits_are_refused(tmp_path: Path) -> None:
    rows = _rows({a: [0.3, 0.02, 0.6] for a in diag.ARM_NAMES})
    raw, records, joint_records = _write(tmp_path, rows)
    path = records / diag.record_name(0)
    doc = json.loads(path.read_text())
    path.write_text(json.dumps({**doc, "provenance": {**doc["provenance"], "git_head": "beef"}}))
    with pytest.raises(ValueError):
        diag.compose(records, joint_records, raw)
    path.write_text(json.dumps({**doc, "seed": joint.SEED}))
    with pytest.raises(ValueError):
        diag.compose(records, joint_records, raw)
    path.write_text(json.dumps(doc))
    (records / diag.record_name(3)).write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        diag.compose(records, joint_records, raw)
    (records / diag.record_name(3)).unlink()
    assert diag.compose(records, joint_records, raw)["status"] == "read"
    # A pilot reads its first replicates only.
    pilot = diag.compose(records, joint_records, raw, first=2)
    assert pilot["pilot"] is True and pilot["replicates"] == 2 and pilot["status"] == "read"


# --------------------------------------------------------------------------------------
# The task and the command line
# --------------------------------------------------------------------------------------


def _held(tmp: Path, raw: Mapping[str, Any], rep: int, period: Mapping[str, Any]) -> Path:
    out = tmp / "joint"
    out.mkdir(exist_ok=True)
    doc = {
        "kind": "p3",
        "plan_sha256": joint.digest(raw),
        "row": {"replicate": rep, "cells": {"null": {"period": period}}},
    }
    (out / f"p3_r{rep:04d}.json").write_text(json.dumps(doc))
    return out


def test_a_task_writes_its_record_once_with_d1_its_seed_and_its_commit(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    raw = _small_raw(5)
    arms = {a: _arm(0.2) for a in diag.ARM_NAMES}
    called: list[int] = []

    def run_arms(plan: Any, rep: int) -> tuple[dict[str, Any], dict[str, Any]]:
        called.append(rep)
        return arms, {"seconds": {"test_AA": 1.0}, "reads": {"fresh_max_miss": 0.0}}

    monkeypatch.setattr(diag, "start_state", lambda d: "c0ffee")
    moved: list[str] = []
    monkeypatch.setattr(diag, "unmoved", lambda commit, d: moved.append(commit))
    monkeypatch.setattr(diag, "run_arms", run_arms)
    stored = json.loads(json.dumps(arms["AA"]))
    joint_records = _held(tmp_path, raw, 2, stored)
    out = tmp_path / "records"
    assert diag.run_task(raw, joint_records, 2, out) == out / "r0002.json"
    assert diag.run_task(raw, joint_records, 2, out) is None
    doc = json.loads((out / "r0002.json").read_text())
    assert doc["seed"] == 2026121141 and doc["replicate"] == 2 and doc["arms"] == arms
    assert doc["d1"] == {"held": True, "misses": [], "largest_statistic_offset": 0.0}
    assert doc["provenance"]["git_head"] == "c0ffee" and set(moved) == {"c0ffee"}
    assert doc["seconds"] == {"test_AA": 1.0} and doc["plan_sha256"] == joint.digest(raw)
    assert len(moved) == len(diag._drivers()) == 8
    # A stored record that misses is recorded as such.
    _held(tmp_path, raw, 3, {**stored, "test_b_p": _one_ulp(stored["test_b_p"])})
    diag.run_task(raw, joint_records, 3, out)
    assert json.loads((out / "r0003.json").read_text())["d1"]["misses"] == ["test_b_p"]
    # A replicate the joint run did not record, or off the plan, computes nothing.
    with pytest.raises(ValueError):
        diag.run_task(raw, joint_records, 4, out)
    with pytest.raises(ValueError):
        diag.run_task(raw, joint_records, 5, out)
    assert called == [2, 3]


def test_the_command_line_reads_only_the_joint_run_s_plan(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raw = _small_raw(7)
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(raw))
    monkeypatch.setattr(sys, "argv", ["diag", "count", "--plan", str(plan)])
    with pytest.raises(SystemExit) as refused:
        diag.main()
    assert str(refused.value).startswith("refused")
    monkeypatch.setattr(diag, "JOINT_PLAN_DIGEST", joint.digest(raw))
    assert diag.main() == 0 and capsys.readouterr().out.strip() == "7"
    (tmp_path / "records").mkdir()
    (tmp_path / "records" / "r0001.json").write_text("{}")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "diag",
            "packs",
            "--plan",
            str(plan),
            "--records",
            str(tmp_path / "records"),
            "--packs",
            "2",
        ],
    )
    assert diag.main() == 0 and capsys.readouterr().out.split("\n")[:2] == ["0 3 5", "2 4 6"]
    assert diag.due_packs(400, set(), 1, first=3) == [[0, 1, 2]]


def test_the_joint_run_s_plan_digest_is_its_records(tmp_path: Path) -> None:
    """Oracle: the design note's Part 2, which names the plan by ``f3c6c023…``."""
    assert diag.JOINT_PLAN_DIGEST.startswith("f3c6c023") and len(diag.JOINT_PLAN_DIGEST) == 64
    assert diag.due_packs(3, {"r0000.json"}, 4) == [[1], [2]]
    with pytest.raises(ValueError):
        diag.due_packs(3, set(), 0)


# --------------------------------------------------------------------------------------
# The job
# --------------------------------------------------------------------------------------

_JOB = _ROOT / "scripts" / "hpc" / "calibration" / "study1_outcome1_null_diag.pbs"
_PIN = re.compile(r'^PRECOMMIT_SHA="([0-9a-f]{7,40})"$', re.M)
#: Every ``scripts/`` module the driver imports, transitively.
_IMPORTED = (
    "study1_outcome1_null_diag.py",
    "study1_outcome1_joint.py",
    "study1_outcome1_joint_probe.py",
    "study1_parity_tree.py",
    "study1_period_tree.py",
    "study1_period_rule.py",
    "study1_parity_rule.py",
    "study1_tree_power.py",
)


def test_the_job_guards_the_driver_s_whole_import_graph() -> None:
    """Oracle: the import statements of the driver and of each module it reaches, parsed here;
    the job's ``SCRIPT`` and ``DRIVERS``, and the task's own end check (``_drivers``)."""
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
    text = _JOB.read_text(encoding="utf-8")
    script = re.search(r"^SCRIPT=(scripts/\w+\.py)$", text, re.M)
    block = re.search(r"^DRIVERS=\((.*?)^\)", text, re.M | re.S)
    assert script is not None and block is not None
    listed = {script.group(1), *re.findall(r"scripts/\w+\.py", block.group(1))}
    assert listed == {f"scripts/{n}" for n in _IMPORTED}
    assert {p.name for p in diag._drivers()} == set(_IMPORTED)


def test_the_pin_holds_this_driver_and_its_seed() -> None:
    (pin,) = _PIN.finditer(_JOB.read_text(encoding="utf-8"))
    done = subprocess.run(
        ["git", "-C", str(_ROOT), "show", f"{pin.group(1)}:scripts/study1_outcome1_null_diag.py"],
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        pytest.skip(f"the pin {pin.group(1)} is not in this checkout's history")
    assert "SEED: Final[int] = 2026121141" in done.stdout
    assert all(f'"{step}"' in done.stdout for step in ("count", "packs", "task", "compose"))


class _Clone(SimpleNamespace):
    def git(self, *args: str) -> str:
        return subprocess.run(
            [
                "git",
                "-C",
                str(self.tmp / "repo"),
                "-c",
                "user.name=t",
                "-c",
                "user.email=t@t",
                *args,
            ],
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
            "JOINT": str(self.tmp / "joint"),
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
def clone(tmp_path: Path) -> Iterator[_Clone]:
    """The job at a stand-in pin: a repository of ``src/`` and the driver's modules, checked out
    at its one commit, and an interpreter that records each call."""
    text = _JOB.read_text(encoding="utf-8")
    (pin,) = _PIN.finditer(text)
    repo = tmp_path / "repo"
    (repo / "src" / "gcpsig").mkdir(parents=True)
    (repo / "src" / "gcpsig" / "__init__.py").write_text("")
    (repo / "scripts").mkdir()
    for name in _IMPORTED:
        (repo / "scripts" / name).write_text("# stand-in\n")
    calls = tmp_path / "calls"
    job = _Clone(job=tmp_path / "job.pbs", calls=calls, tmp=tmp_path)
    job.git("init", "-q")
    job.git("add", "-A")
    job.git("commit", "-q", "-m", "pin")
    job.job.write_text(
        text.replace(pin.group(0), f'PRECOMMIT_SHA="{job.git("rev-parse", "HEAD")}"')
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
    yield job


def test_a_task_reads_its_replicate_under_the_memory_timer(clone: _Clone) -> None:
    code, calls = clone.run(STEP="run", PBS_ARRAY_INDEX="399")
    out, held = clone.tmp / "out", clone.tmp / "joint"
    assert code == 0 and len(calls) == 1
    assert calls[0][1:] == [
        "task",
        "--plan",
        str(held / "plan.json"),
        "--joint-records",
        str(held / "records"),
        "--index",
        "399",
        "--out",
        str(out / "records"),
    ]


@pytest.mark.parametrize("first", [None, "3"])
def test_compose_reads_the_records_and_a_pilot_its_first(clone: _Clone, first: str | None) -> None:
    env = {"STEP": "compose"} | ({"FIRST": first} if first else {})
    code, calls = clone.run(**env)
    out, held = clone.tmp / "out", clone.tmp / "joint"
    assert code == 0 and len(calls) == 1
    assert calls[0][1:] == [
        "compose",
        "--plan",
        str(held / "plan.json"),
        "--joint-records",
        str(held / "records"),
        "--records",
        str(out / "records"),
        "--out",
        str(out / "result.json"),
        *(["--first", first] if first else []),
    ]


@pytest.mark.parametrize("name", _IMPORTED)
def test_a_clone_whose_driver_moved_runs_nothing(clone: _Clone, name: str) -> None:
    (clone.tmp / "repo" / "scripts" / name).write_text("# moved\n")
    code, calls = clone.run(STEP="run", PBS_ARRAY_INDEX="0")
    assert code == 3 and calls == []
    clone.git("commit", "-qam", "moved")
    code, calls = clone.run(STEP="run", PBS_ARRAY_INDEX="0")
    assert code == 3 and calls == []


def test_a_clone_with_an_untracked_module_under_src_runs_nothing(clone: _Clone) -> None:
    (clone.tmp / "repo" / "src" / "gcpsig" / "shadowing.py").write_text("")
    code, calls = clone.run(STEP="run", PBS_ARRAY_INDEX="0")
    assert code == 3 and calls == []


@pytest.mark.parametrize("env", [{"STEP": "run"}, {"STEP": "plan"}])
def test_a_step_without_what_it_needs_runs_nothing(clone: _Clone, env: dict[str, str]) -> None:
    code, calls = clone.run(**env)
    assert code != 0 and calls == []
