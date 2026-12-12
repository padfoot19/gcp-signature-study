"""Netvar on the joint Outcome-1 run's archives (``scripts/study1_outcome1_template.py``).

Oracles, by part:

- **The per-event Z**: the χ² upper tail in closed form at one and two df (``erfc(√(x/2))`` and
  ``exp(−x/2)``), and Wilson and Hilferty's cube-root normal approximation at a three-hour event's
  df, against which a conversion that took (χ² − df)/√(2 df) for the Z misses by about 0.1 at
  Z = 5.
- **The χ²**: Recipe #1 as the reproduction module implements it (``validate._recipe_1_chi2``),
  on the eggs the joint run derives from the same network z, in float32 trial sums: an independent
  path through GCP's per-second Stouffer.
- **The regeneration**: each second drawn by hand from its 300-s block's seed, as the joint run's
  docstring names it, scaled by √(1 + a), a typed from the anchor's ρ_w formula; and the joint
  run's ``network_z`` one second at a time, matched exactly.
- **The analytic value**: an isolated spread event's Z is Z₀ by the anchor's construction, a
  window event's Z₀√(900/S); overlapping events' excesses and the null SD worked by hand.
- **The reading rule**: counts worked by hand on hand-built records, written out of order; each V
  check failed by one fault of its own through ``compose``; V3 either side of four standard errors.
- **The job**: its text and a stand-in clone's runs, as the joint run's jobs are tested.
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
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import numpy as np
import pandas as pd
import pytest
from scipy import special, stats

from gcpsig.acquisition.validate import _recipe_1_chi2
from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.controls.anchor import GCP_ANCHOR_Z0
from gcpsig.controls.phase4_control_run import MAIN_SET_START
from tests._system_path import SYSTEM_PATH

_ROOT = Path(__file__).parents[3]
_PATH = _ROOT / "scripts" / "study1_outcome1_template.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_outcome1_template", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_outcome1_template"] = module
    spec.loader.exec_module(module)
    return module


tpl = _load()
joint = tpl.joint
ptree = tpl.ptree
DAY = 86_400
T0 = pd.Timestamp(MAIN_SET_START)
REP = 2
LABELS = ("start-60s", "start+60s", "duration*0.75", "duration*1.25")


def _w(event: int, day: float, seconds: int) -> EventWindow:
    start = T0 + pd.Timedelta(seconds=round(day * DAY))
    return EventWindow(event, start, start + pd.Timedelta(seconds=seconds))


#: Event 1 (one hour) and event 2 (half an hour) share 1,800 s; event 3's two windows overlap by
#: 600 s; event 4's two lie an hour apart; event 5 is shorter than §5.3's 900 s; event 6 touches
#: 29 December, so Phase 4's headline arm leaves it out.
CALENDAR = [
    _w(1, 50.5, 3_600),
    _w(2, 50.5 + 1_800 / DAY, 1_800),
    _w(3, 64.25, 1_800),
    _w(3, 64.25 + 1_200 / DAY, 1_800),
    _w(4, 70.0, 900),
    _w(4, 70.0 + 3_600 / DAY, 900),
    _w(5, 85.75, 600),
    _w(6, 363.5, 1_200),
]


def _plan(replicates: int, calendar: Sequence[EventWindow] = CALENDAR) -> dict[str, Any]:
    """The joint driver's plan fields its checks and the calendar read, on ``calendar``."""
    plan = {
        "driver": "study1_outcome1_joint",
        "seed": joint.SEED,
        "cells": [list(c) for c in joint.CELLS],
        "floors": dict(joint.PERIOD_FLOORS),
        "central_floors": dict(ptree.CENTRAL_FLOORS),
        "replicates": replicates,
        "n_days": 380,
        "calendar": [[w.event_id, w.start.isoformat(), w.end.isoformat()] for w in calendar],
        "schedules": [],
        "extents": [],
        "absolute": {"blocks": []},
    }
    normalised: dict[str, Any] = json.loads(json.dumps(plan))
    return normalised


def _s(t: Any) -> int:
    seconds: float = (t - T0).total_seconds()
    return round(seconds)


def _cell_plant(name: str) -> Any:
    return joint.plants(CALENDAR)[joint.CELL_NAMES.index(name)]


# --------------------------------------------------------------------------------------
# The per-event Z
# --------------------------------------------------------------------------------------


_TAIL_POINTS = (0.01, 0.5, 2 * math.log(2), 3.0, 10.0, 40.0, 200.0, 1_200.0)


def _normal_score(upper: float, lower: float) -> float:
    """The normal score of an upper-tail p, read through whichever tail is the small one."""
    return float(stats.norm.isf(upper)) if upper <= 0.5 else float(stats.norm.ppf(lower))


@pytest.mark.parametrize("x", _TAIL_POINTS)
def test_event_z_is_the_normal_score_of_the_chi2_tail_at_one_and_two_df(x: float) -> None:
    """Oracle: χ²₂'s survival is exp(−x/2) and χ²₁'s is erfc(√(x/2)), in closed form."""
    two = math.exp(-x / 2)
    assert tpl.event_z(x, 2) == pytest.approx(_normal_score(two, -math.expm1(-x / 2)), abs=1e-9)
    one = float(special.erfc(math.sqrt(x / 2)))
    assert tpl.event_z(x, 1) == pytest.approx(
        _normal_score(one, float(special.erf(math.sqrt(x / 2)))), abs=1e-9
    )


@pytest.mark.parametrize("k", [-5.0, -3.0, -1.0, 0.0, 0.5, 2.0, 5.0])
def test_event_z_meets_wilson_hilferty_at_a_three_hour_event_s_df(k: float) -> None:
    """Oracle: (χ²/df)^(1/3) is close to normal, mean 1 − 2/(9df), variance 2/(9df) (Wilson and
    Hilferty 1931); at df = 10,800 its Z is good to 2e-4 for |Z| ≤ 5. The naive (χ² − df)/√(2df)
    misses k = 5 by 0.11, so the tolerance tells the two apart."""
    df = 10_800
    x = df * (1 - 2 / (9 * df) + k * math.sqrt(2 / (9 * df))) ** 3
    assert tpl.event_z(x, df) == pytest.approx(k, abs=5e-4)
    if k == 5.0:
        assert abs((x - df) / math.sqrt(2 * df) - k) > 0.1


@pytest.mark.parametrize(("chi2", "df"), [(1.0, 0), (math.nan, 10), (math.inf, 10), (-1.0, 10)])
def test_event_z_refuses_what_it_cannot_read(chi2: float, df: int) -> None:
    with pytest.raises(ValueError):
        tpl.event_z(chi2, df)


# --------------------------------------------------------------------------------------
# The periods and the regeneration
# --------------------------------------------------------------------------------------


def test_a_period_is_the_union_of_an_event_s_windows() -> None:
    assert tpl.union([(5, 9), (0, 3), (3, 4), (8, 12)]) == ((0, 4), (5, 12))
    with pytest.raises(ValueError):
        tpl.union([(0, 3), (4, 4)])
    events, spans = tpl.periods(CALENDAR)
    assert events == (1, 2, 3, 4, 5, 6)
    s3, s4 = _s(CALENDAR[2].start), _s(CALENDAR[4].start)
    assert spans[2] == ((s3, s3 + 3_000),)
    assert spans[3] == ((s4, s4 + 900), (s4 + 3_600, s4 + 4_500))
    assert [tpl.seconds_of(p) for p in spans] == [3_600, 1_800, 3_000, 1_800, 600, 1_200]


def _hand_z(rep: int, t: int) -> float:
    """Second ``t``'s null network z, drawn from its block's seed as the joint docstring names it."""
    block = t // 300
    seq = np.random.SeedSequence([joint.SEED, 1, rep, block + 7 * DAY // 300])
    return float(np.random.default_rng(seq).standard_normal(300)[t % 300])


def test_the_regenerated_network_z_is_the_joint_run_s_at_every_second_read() -> None:
    """Event 1's period, at the spread cell: alone in its first half, shared with event 2's plant
    in its second. a is typed from ρ_w(N, S) = Z₀/((N − 1)√(S/2)): (N − 1)ρ_w = Z₀√(2/S)."""
    _, spans = tpl.periods(CALENDAR)
    plant = _cell_plant("spread_1")
    archive = joint.Archive(REP)
    z = tpl.period_z(archive, plant, spans[0])
    assert z.shape == (3_600,)
    first = spans[0][0][0]
    a1, a2 = GCP_ANCHOR_Z0 * math.sqrt(2 / 3_600), GCP_ANCHOR_Z0 * math.sqrt(2 / 1_800)
    for i in (0, 299, 300, 1_799, 1_800, 2_500, 3_599):
        t = first + i
        a = a1 + (a2 if i >= 1_800 else 0.0)
        assert z[i] == pytest.approx(math.sqrt(1 + a) * _hand_z(REP, t), rel=1e-12)
        assert z[i] == joint.network_z(archive, plant, t, 1)[0][0]
    # Event 3's period reads its 600 shared seconds once, in order.
    z3 = tpl.period_z(archive, plant, spans[2])
    s3 = spans[2][0][0]
    assert z3.shape == (3_000,)
    assert z3[2_999] == joint.network_z(archive, plant, s3 + 2_999, 1)[0][0]
    # Event 4's two windows, an hour apart: its 901st second read is the second window's first.
    z4 = tpl.period_z(archive, plant, spans[3])
    assert z4[900] == joint.network_z(archive, plant, spans[3][1][0], 1)[0][0]


@pytest.mark.parametrize("cell", ["null", "spread_1", "window_1"])
def test_netvar_s_chi2_is_recipe_1_on_the_eggs_derived_from_the_same_network_z(cell: str) -> None:
    """Oracle: ``validate._recipe_1_chi2``, GCP's Recipe #1 on per-egg trial sums, here the joint
    run's float32 eggs over event 3's period (a 600-s overlap read once) and event 1's (whose
    second half carries event 2's plant too). Float32 sums agree to about 1e-8 relative."""
    _, spans = tpl.periods(CALENDAR)
    plant = _cell_plant(cell)
    archive = joint.Archive(REP)
    for span in (spans[0], spans[2]):
        sums = np.concatenate(
            [joint.egg_trial_sums(archive, plant, a, b - a)[0] for a, b in span]
        ).astype(np.float64)
        chi2, df = _recipe_1_chi2(sums)
        assert df == tpl.seconds_of(span)
        assert tpl.event_chi2(archive, plant, span) == pytest.approx(chi2, rel=1e-6)


def test_the_headline_mask_leaves_out_the_new_year_event_and_refuses_a_split(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Through ``analytic``, the real entry point: an arm holding one of event 4's two windows."""
    events, _ = tpl.periods(CALENDAR)
    assert tpl.headline_mask(CALENDAR, events).tolist() == [True] * 5 + [False]
    split = SimpleNamespace(headline=tuple(w for i, w in enumerate(CALENDAR) if i != 5))
    monkeypatch.setattr(tpl, "aggregate_event_arms", lambda calendar: split)
    with pytest.raises(ValueError):
        tpl.analytic(_plan(1))


# --------------------------------------------------------------------------------------
# The analytic value
# --------------------------------------------------------------------------------------


def test_the_analytic_value_is_z0_an_isolated_spread_event_and_adds_where_events_overlap() -> None:
    """Oracle: the anchor's construction, typed here. Spread: an event of S seconds carries
    a = Z₀√(2/S), so its Z is aS/√(2S) = Z₀, and where it shares s seconds with an event of S′ it
    gains Z₀√(2/S′)·s/√(2S). Event 3's two windows (1,800 s each, 3,000 in union) plant
    a = Z₀√(2/3600) on each, so 3,600 seconds of excess over a period of 3,000. Window: 900 s at
    a = Z₀√(2/900) inside the period, Z₀√(900/S); event 5 (600 s) holds 600 of its plant's 900 s."""
    out = tpl.analytic(_plan(1))
    z0 = GCP_ANCHOR_Z0
    spread = [
        z0 + z0 * math.sqrt(2 / 1_800) * 1_800 / math.sqrt(2 * 3_600),
        z0 + z0 * math.sqrt(2 / 3_600) * 1_800 / math.sqrt(2 * 1_800),
        z0 * math.sqrt(2 / 3_600) * 3_600 / math.sqrt(2 * 3_000),
        z0,
        z0,
        z0,
    ]
    own = [z0, z0, spread[2], z0, z0, z0]
    assert out["spread_1"]["all"]["planted"] == pytest.approx(sum(spread) / math.sqrt(6), rel=1e-12)
    assert out["spread_1"]["all"]["own"] == pytest.approx(sum(own) / math.sqrt(6), rel=1e-12)
    assert out["spread_star"]["headline"]["planted"] == pytest.approx(
        joint.M_STAR * sum(spread[:5]) / math.sqrt(5), rel=1e-12
    )
    assert out["null"]["all"]["planted"] == 0.0 and out["null"]["all"]["own"] == 0.0
    # Event 4's plant is §5.3's 900 s in its median-second window, its first; event 5's runs past
    # its 600 s; event 6's (1,200 s) lies inside it. Event 2's plant sits in its centre, inside
    # event 1's second half, so both read it; event 1's own sits across their boundary.
    a_w = z0 * math.sqrt(2 / 900)
    e1_plant_first = _s(CALENDAR[0].start) + 1_800 - 450
    e2_plant_first = _s(CALENDAR[1].start) + 900 - 450
    e1_end = _s(CALENDAR[0].end)
    e1 = (900 + min(900, e1_end - e2_plant_first)) * a_w / math.sqrt(2 * 3_600)
    e2_in = min(e1_plant_first + 900, _s(CALENDAR[1].end)) - _s(CALENDAR[1].start)
    e2 = (900 + e2_in) * a_w / math.sqrt(2 * 1_800)
    window = [
        e1,
        e2,
        z0 * math.sqrt(900 / 3_000),
        900 * a_w / math.sqrt(2 * 1_800),
        600 * a_w / math.sqrt(2 * 600),
        900 * a_w / math.sqrt(2 * 1_200),
    ]
    assert e1 > z0 * math.sqrt(900 / 3_600)
    assert out["window_1"]["all"]["planted"] == pytest.approx(sum(window) / math.sqrt(6), rel=1e-12)


def test_the_null_sd_counts_the_seconds_events_share() -> None:
    """Oracle: two null Z's sharing s seconds of S and S′ covary as s/√(SS′) to first order; here
    events 1 and 2 share 1,800 s of 3,600 and 1,800, the others nothing."""
    out = tpl.analytic(_plan(1))
    c = 1_800 / math.sqrt(3_600 * 1_800)
    assert out["null"]["all"]["null_sd"] == pytest.approx(math.sqrt((6 + 2 * c) / 6), rel=1e-12)
    assert out["null"]["all"]["power"]["0.05"] == pytest.approx(
        stats.norm.sf(stats.norm.isf(0.05) / math.sqrt((6 + 2 * c) / 6)), rel=1e-12
    )
    shared = tpl.shared_seconds([((0, 10), (20, 30)), ((5, 25),), ((40, 50),)])
    assert shared.tolist() == [[20, 10, 0], [10, 20, 0], [0, 0, 10]]


# --------------------------------------------------------------------------------------
# The task
# --------------------------------------------------------------------------------------


def test_a_task_writes_its_record_once_naming_its_commit(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    raw = _plan(4)
    monkeypatch.setattr(tpl, "start_state", lambda d: "c0ffee")
    moved: list[str] = []
    monkeypatch.setattr(tpl, "unmoved", lambda commit, d: moved.append(commit))
    out = tmp_path / "records"
    assert tpl.run_task(raw, REP, out) == out / "r0002.json"
    assert tpl.run_task(raw, REP, out) is None
    doc = json.loads((out / "r0002.json").read_text())
    assert doc["joint_seed"] == 2026120741 and doc["replicate"] == REP
    assert doc["plan_sha256"] == joint.digest(raw) and doc["measurement"] == tpl.MEASUREMENT
    assert doc["events"] == [1, 2, 3, 4, 5, 6] and doc["df"] == [
        3_600,
        1_800,
        3_000,
        1_800,
        600,
        1_200,
    ]
    _, spans = tpl.periods(CALENDAR)
    archive = joint.Archive(REP)
    for name, plant in zip(joint.CELL_NAMES, joint.plants(CALENDAR), strict=True):
        assert doc["cells"][name]["chi2"] == [tpl.event_chi2(archive, plant, p) for p in spans]
    assert doc["provenance"]["git_head"] == "c0ffee" and set(moved) == {"c0ffee"}
    assert len(moved) == len(tpl._drivers()) == 8
    with pytest.raises(ValueError):
        tpl.run_task(raw, 4, out)


def test_the_command_line_reads_only_the_joint_run_s_plan(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raw = _plan(7)
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(raw))
    monkeypatch.setattr(sys, "argv", ["tpl", "count", "--plan", str(plan)])
    with pytest.raises(SystemExit) as refused:
        tpl.main()
    assert str(refused.value).startswith("refused")
    monkeypatch.setattr(tpl, "JOINT_PLAN_DIGEST", joint.digest(raw))
    assert tpl.main() == 0 and capsys.readouterr().out.strip() == "7"
    (tmp_path / "records").mkdir()
    (tmp_path / "records" / "r0001.json").write_text("{}")
    argv = ["tpl", "packs", "--plan", str(plan), "--records", str(tmp_path / "records")]
    monkeypatch.setattr(sys, "argv", [*argv, "--packs", "2"])
    assert tpl.main() == 0 and capsys.readouterr().out.split("\n")[:2] == ["0 3 5", "2 4 6"]
    assert tpl.due_packs(400, set(), 1, first=3) == [[0, 1, 2]]
    with pytest.raises(ValueError):
        tpl.due_packs(3, set(), 0)


def test_the_joint_run_s_plan_digest_and_counts_are_its_recorded_ones() -> None:
    """Oracle: ``docs/phase6_diagnostics.md`` 2026-12-11, the joint run's result table (R1, R2,
    R3 counts of 400) and its plan ``f3c6c023…``, as the null diagnosis pins it."""
    assert tpl.JOINT_PLAN_DIGEST.startswith("f3c6c023") and len(tpl.JOINT_PLAN_DIGEST) == 64
    assert dict(tpl.JOINT_COUNTS) == {
        "null": (0, 0, 3),
        "window_1": (215, 323, 240),
        "spread_1": (280, 349, 312),
        "window_star": (85, 161, 136),
        "spread_star": (131, 203, 209),
    }
    assert tuple(tpl.JOINT_COUNTS) == joint.CELL_NAMES


# --------------------------------------------------------------------------------------
# The reading rule
# --------------------------------------------------------------------------------------

N_REPS = 8
#: Netvar rejects (every cell) where its Stouffer is planted 10 above the analytic value, and not
#: where it is 6 below: three of eight, so the deviations sum to zero and V3's mean is the value.
NETVAR_REJECTS = (0, 1, 4)
#: The joint run's decisions by hand, per cell: (meets every Phase-3/5 conjunct, Phase 4 enriches).
READY = {
    "null": set(),
    "window_1": {0, 2, 4, 6},
    "spread_1": {0, 1, 2, 3, 4, 5},
    "window_star": set(),
    "spread_star": {0, 1},
}
ENRICHED = {
    "null": {5},
    "window_1": {0, 4},
    "spread_1": {1, 2, 3},
    "window_star": {7},
    "spread_star": set(range(N_REPS)),
}
COUNTS = {
    name: (len(READY[name] & ENRICHED[name]), len(READY[name]), len(ENRICHED[name]))
    for name in joint.CELL_NAMES
}


def _jcell(ready: bool) -> dict[str, Any]:
    """A joint Phase-3 cell: ``ready`` meets every Phase-3/5 conjunct of Outcome 1 (central)."""
    return {
        "central": {
            "p": 0.0004 if ready else 0.9,
            "statistic": 1.0,
            "test_b_p": 0.5,
            "phase5": {"p": 0.001, "statistic": 1.0},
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
        "gate": {"central": {"verdict": "survived"}} if ready else {},
        "locus": {"central": {"locus": "correlation"}} if ready else {},
    }


def _jp4(p: float) -> dict[str, Any]:
    return {"p": p, "p_full": p, "p_central": 0.5, "n_shifts": 834}


def _joint_records(root: Path, raw: Mapping[str, Any]) -> Path:
    """The joint run's records of every replicate of ``raw``, by :data:`READY` and :data:`ENRICHED`."""
    records = root / "joint"
    records.mkdir(parents=True)
    for r in range(int(raw["replicates"])):
        rows = {
            "p3": {"cells": {n: _jcell(r in READY[n]) for n in joint.CELL_NAMES}},
            "p4": {
                "cells": {
                    n: {"exact": _jp4(0.002 if r in ENRICHED[n] else 0.4)} for n in joint.CELL_NAMES
                }
            },
        }
        for kind, row in rows.items():
            doc = {
                "kind": kind,
                "plan_sha256": joint.digest(raw),
                "row": {"replicate": r, **row},
                "provenance": {"git_head": "abc123"},
            }
            (records / f"{kind}_r{r:04d}.json").write_text(json.dumps(doc))
    return records


def _chi2_for(z: float, df: int) -> float:
    """The χ² on ``df`` whose upper-tail p is the normal score ``z``'s."""
    return float(stats.chi2.isf(stats.norm.sf(z), df))


def _netvar_records(
    root: Path,
    raw: Mapping[str, Any],
    stouffer: Mapping[str, Sequence[float]],
    order: Sequence[int],
    commit: str = "def456",
) -> Path:
    """Netvar's records whose Stouffer over every event is ``stouffer[cell][r]``: each event's Z
    is the Stouffer over √n, its χ² the one of that p. Written in ``order``."""
    events, spans = tpl.periods(joint.plan_calendar(raw))
    df = [tpl.seconds_of(p) for p in spans]
    records = root / "records"
    records.mkdir(parents=True)
    for r in order:
        cells = {
            name: {"chi2": [_chi2_for(stouffer[name][r] / math.sqrt(len(df)), d) for d in df]}
            for name in joint.CELL_NAMES
        }
        doc = {
            "measurement": tpl.MEASUREMENT,
            "plan_sha256": joint.digest(raw),
            "joint_seed": joint.SEED,
            "replicate": r,
            "events": list(events),
            "df": df,
            "cells": cells,
            "seconds": dict.fromkeys(joint.CELL_NAMES, 1.0),
            "provenance": {
                "git_head": commit,
                "wall_s": 5.0,
                "peak_rss_self_gb": 0.25,
                "host": "h",
            },
        }
        (records / tpl.record_name(r)).write_text(json.dumps(doc))
    return records


@pytest.fixture
def held(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Hand-built joint records name no real commit: the task-code check records what it is
    asked, and V2 reads the hand-built counts."""
    asked: list[str] = []
    monkeypatch.setattr(joint, "check_task_code", asked.append)
    monkeypatch.setattr(tpl, "JOINT_COUNTS", COUNTS)
    return asked


def _planted(raw: Mapping[str, Any], deviation: Sequence[float]) -> dict[str, list[float]]:
    """Each cell's Stouffers: its analytic value plus ``deviation`` replicate by replicate."""
    expected = tpl.analytic(raw)
    return {
        name: [expected[name]["all"]["planted"] + d for d in deviation] for name in joint.CELL_NAMES
    }


def _design() -> list[float]:
    return [10.0 if r in NETVAR_REJECTS else -6.0 for r in range(N_REPS)]


def test_compose_joins_each_replicate_to_the_joint_decision_on_its_own_archive(
    tmp_path: Path, held: list[str]
) -> None:
    """Every table worked by hand from :data:`NETVAR_REJECTS`, :data:`READY` and
    :data:`ENRICHED`; the records written in reverse, so a join by file order would move them."""
    raw = _plan(N_REPS)
    joint_records = _joint_records(tmp_path, raw)
    records = _netvar_records(tmp_path, raw, _planted(raw, _design()), range(N_REPS)[::-1])
    doc = tpl.compose(records, joint_records, raw)
    assert doc["status"] == "read", doc["V"]
    assert held == ["abc123"] and doc["joint_commit"] == "abc123" and doc["commit"] == "def456"
    assert doc["plan_sha256"] == joint.digest(raw) and doc["replicates"] == N_REPS
    w = doc["cells"]["window_1"]
    assert w["joint"]["outcome_1"]["count"] == 2 and w["joint"]["phase3_5"]["count"] == 4
    for key in tpl.SETS:
        for level in ("0.05", "0.01"):
            read = w[key]["levels"][level]
            assert read["power"]["count"] == 3
            # netvar {0, 1, 4} against Outcome 1 {0, 4}, every conjunct {0, 2, 4, 6}, Phase 4 {0, 4}.
            assert read["tables"]["outcome_1"] == {
                "both": 2,
                "netvar_only": 1,
                "other_only": 0,
                "neither": 5,
            }
            assert read["tables"]["phase3_5"] == {
                "both": 2,
                "netvar_only": 1,
                "other_only": 2,
                "neither": 3,
            }
            assert read["tables"]["phase4"] == read["tables"]["outcome_1"]
    # spread_1: Outcome 1 on {1, 2, 3}.
    assert doc["cells"]["spread_1"]["all"]["levels"]["0.05"]["tables"]["outcome_1"] == {
        "both": 1,
        "netvar_only": 2,
        "other_only": 2,
        "neither": 3,
    }
    assert doc["cells"]["null"]["joint"]["phase4"]["count"] == 1
    assert doc["V"]["V2"]["held"] and doc["V"]["V3"]["held"]
    for name in joint.CELL_NAMES:
        assert doc["cells"][name]["all"]["mean"] == pytest.approx(
            doc["cells"][name]["all"]["analytic"]["planted"], abs=1e-8
        )
    # The headline Stouffer reads five of the six events, each at the same Z: √(5/6) of the whole.
    assert doc["cells"]["spread_1"]["headline"]["mean"] == pytest.approx(
        doc["cells"]["spread_1"]["all"]["mean"] * math.sqrt(5 / 6), rel=1e-9
    )


def test_a_pilot_joins_its_first_replicates_to_decisions_read_over_every_replicate(
    tmp_path: Path, held: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The joint reading's Test C pool is every replicate's null AUC, so a pilot reads all eight."""
    raw = _plan(N_REPS)
    joint_records = _joint_records(tmp_path, raw)
    records = _netvar_records(tmp_path, raw, _planted(raw, _design()), range(3))
    seen: list[int] = []
    classify = joint.classify_cells

    def spy(p3: Sequence[Any], p4: Sequence[Any]) -> Any:
        seen.append(len(p3))
        return classify(p3, p4)

    monkeypatch.setattr(joint, "classify_cells", spy)
    doc = tpl.compose(records, joint_records, raw, first=3)
    assert seen == [N_REPS] and doc["pilot"] is True and doc["replicates"] == 3
    assert doc["V"]["V2"]["replicates"] == [N_REPS] and doc["V"]["V2"]["held"]
    # netvar {0, 1} against every conjunct {0, 2}, on replicates 0-2.
    tables = doc["cells"]["window_1"]["all"]["levels"]["0.05"]["tables"]
    assert tables["phase3_5"] == {"both": 1, "netvar_only": 1, "other_only": 1, "neither": 0}
    # Without --first the same records leave five replicates unrecorded.
    assert tpl.compose(records, joint_records, raw)["failed"] == ["V1"]


def _fault(doc: dict[str, Any], fault: str) -> None:
    if fault == "cell":
        del doc["cells"]["window_star"]
    elif fault == "df":
        doc["df"][1] += 1
    elif fault == "short":
        doc["cells"]["spread_1"]["chi2"].pop()
    elif fault == "negative":
        doc["cells"]["null"]["chi2"][0] = -1.0
    elif fault == "nan":
        doc["cells"]["null"]["chi2"][0] = math.nan
    elif fault == "events":
        doc["events"] = doc["events"][::-1]


@pytest.mark.parametrize("fault", ["cell", "df", "short", "negative", "nan", "events", "missing"])
def test_v1_fails_the_run_on_a_fault_of_its_own(
    tmp_path: Path, held: list[str], fault: str
) -> None:
    raw = _plan(N_REPS)
    joint_records = _joint_records(tmp_path, raw)
    records = _netvar_records(tmp_path, raw, _planted(raw, _design()), range(N_REPS))
    path = records / tpl.record_name(3)
    if fault == "missing":
        path.unlink()
    else:
        doc = json.loads(path.read_text())
        _fault(doc, fault)
        path.write_text(json.dumps(doc))
    doc = tpl.compose(records, joint_records, raw)
    assert doc["status"] == "failed" and doc["failed"] == ["V1"] and "cells" not in doc


def test_v2_fails_where_the_joint_decisions_are_not_the_recorded_counts(
    tmp_path: Path, held: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The mirror of the clean case above: one count off by one, in one cell."""
    raw = _plan(N_REPS)
    joint_records = _joint_records(tmp_path, raw)
    records = _netvar_records(tmp_path, raw, _planted(raw, _design()), range(N_REPS))
    off = dict(COUNTS)
    off["spread_star"] = (2, 2, 7)
    monkeypatch.setattr(tpl, "JOINT_COUNTS", off)
    doc = tpl.compose(records, joint_records, raw)
    assert doc["status"] == "failed" and doc["failed"] == ["V2"] and "cells" not in doc
    assert doc["V"]["V2"]["counts"]["spread_star"] == [2, 2, 8]


@pytest.mark.parametrize(("shift", "held_v3"), [(3.5, True), (4.5, False), (-4.5, False)])
def test_v3_reads_each_cell_s_mean_against_its_analytic_value_to_four_standard_errors(
    tmp_path: Path, held: list[str], shift: float, held_v3: bool
) -> None:
    """The Stouffers are the analytic value plus ±1 alternately, then one cell's shifted by
    ``shift`` standard errors (the sample SD of ±1 over eight, √(8/7), over √8). A failure is
    reported with the readings kept beside it."""
    raw = _plan(N_REPS)
    joint_records = _joint_records(tmp_path, raw)
    deviation = [1.0 if r % 2 else -1.0 for r in range(N_REPS)]
    stouffer = _planted(raw, deviation)
    se = math.sqrt(8 / 7) / math.sqrt(N_REPS)
    stouffer["window_1"] = [s + shift * se for s in stouffer["window_1"]]
    records = _netvar_records(tmp_path, raw, stouffer, range(N_REPS))
    doc = tpl.compose(records, joint_records, raw)
    v3 = doc["V"]["V3"]
    assert v3["cells"]["window_1"]["standard_errors"] == pytest.approx(abs(shift), rel=1e-6)
    assert v3["cells"]["window_1"]["held"] is held_v3
    assert all(v3["cells"][n]["held"] for n in joint.CELL_NAMES if n != "window_1")
    assert doc["status"] == ("read" if held_v3 else "failed")
    assert set(doc["cells"]) == set(joint.CELL_NAMES)
    if not held_v3:
        assert doc["failed"] == ["V3"]


def test_compose_refuses_joint_records_the_task_code_did_not_compute(
    tmp_path: Path, held: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The call site of the joint run's own check: a refusal there is a refusal here."""
    raw = _plan(N_REPS)
    joint_records = _joint_records(tmp_path, raw)
    records = _netvar_records(tmp_path, raw, _planted(raw, _design()), range(N_REPS))

    def refuse(commit: str) -> None:
        raise ValueError(f"{commit} ran other code")

    monkeypatch.setattr(joint, "check_task_code", refuse)
    with pytest.raises(ValueError):
        tpl.compose(records, joint_records, raw)


def test_records_off_the_plan_or_naming_two_commits_are_refused(
    tmp_path: Path, held: list[str]
) -> None:
    raw = _plan(N_REPS)
    joint_records = _joint_records(tmp_path, raw)
    records = _netvar_records(tmp_path, raw, _planted(raw, _design()), range(N_REPS))
    other = _netvar_records(tmp_path / "o", raw, _planted(raw, _design()), [5], commit="ffff")
    original = (records / "r0005.json").read_text()
    (records / "r0005.json").write_text((other / "r0005.json").read_text())
    with pytest.raises(ValueError):
        tpl.compose(records, joint_records, raw)
    (records / "r0005.json").write_text(original)
    (records / "r0008.json").write_text("{}")
    with pytest.raises(ValueError):
        tpl.compose(records, joint_records, raw)
    (records / "r0008.json").unlink()
    doc = json.loads(original)
    doc["joint_seed"] = 1
    (records / "r0005.json").write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        tpl.compose(records, joint_records, raw)


# --------------------------------------------------------------------------------------
# The job
# --------------------------------------------------------------------------------------

_JOB = _ROOT / "scripts" / "hpc" / "calibration" / "study1_outcome1_template.pbs"
_PIN = re.compile(r'^PRECOMMIT_SHA="([0-9a-f]{7,40})"$', re.M)
#: Every ``scripts/`` module the driver imports, transitively.
_IMPORTED = (
    "study1_outcome1_template.py",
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
    assert {p.name for p in tpl._drivers()} == set(_IMPORTED)


def test_the_pin_holds_this_driver() -> None:
    (pin,) = _PIN.finditer(_JOB.read_text(encoding="utf-8"))
    done = subprocess.run(
        ["git", "-C", str(_ROOT), "show", f"{pin.group(1)}:scripts/study1_outcome1_template.py"],
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        pytest.skip(f"the pin {pin.group(1)} is not in this checkout's history")
    assert f'JOINT_PLAN_DIGEST: Final[str] = "{tpl.JOINT_PLAN_DIGEST}"' in done.stdout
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
