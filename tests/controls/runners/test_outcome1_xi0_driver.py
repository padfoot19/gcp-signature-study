"""Outcome 1 at ξ₀ with read-once (``scripts/study1_outcome1_xi0.py``), and the joint driver's field
cell, selector and read-once switch (``scripts/study1_outcome1_joint.py``).

Oracles, by part:

- **(a) The field plant**: ξ₀ = 4.26 × 10⁻⁵ as Bancel 2015 measured it (the anchor's documented
  value, typed here), and the calendar's rows marked second by second here; the budget shape
  (``spread``) adding where events overlap, as the field must not.
- **(b) The keys**: the five cells' own source, and the default paths at the commit whose code
  every stored record ran (``TASK_CODE``, read from git), byte for byte; and a cell read alone
  against itself read among the five.
- **(c) Read-once**: ``ptree.run_set`` itself, which the read-once reading must be byte for byte
  with every position kept; the harness's own functions on a plan of the kept tiles alone, each a
  block of its own drawn with its true margins (the null diagnosis's oracle, here over the whole
  period reading); the reviewed arms AA and AA_RO (the null diagnosis's own run); and the call site
  reverted (testing_instructions §2.5).
- **(d) The checks**: each of X1-X5 failed through ``compose`` by one fault of its own, its
  mirror read; the host rule at its boundaries (an exactly representable offset either side).
- **(e) The reading**: counts and statements worked by hand on hand-built rows.
- **(f) The job**: its text and a stand-in clone's runs, as the joint run's job is tested.
"""

from __future__ import annotations

import ast
import copy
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
_PATH = _ROOT / "scripts" / "study1_outcome1_xi0.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_outcome1_xi0", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_outcome1_xi0"] = module
    spec.loader.exec_module(module)
    return module


xi0 = _load()
joint = xi0.joint
diag = xi0.diag
ptree = joint.ptree
stage2 = joint.stage2
N = joint.N_EGGS
DAY = 86_400
WEEK = 7 * DAY
N_DAYS = 380
T0 = pd.Timestamp(MAIN_SET_START)
#: Bancel 2015's measured ξ₀, p. 11 (``gcpsig.controls.anchor``'s docstring), typed here.
XI0 = 4.26e-5


def _w(event: int, day: float, seconds: int) -> EventWindow:
    start = T0 + pd.Timedelta(seconds=round(day * DAY))
    return EventWindow(event, start, start + pd.Timedelta(seconds=seconds))


def _s(t: Any) -> int:
    seconds: float = (t - T0).total_seconds()
    return round(seconds)


#: The joint run's test calendar: two events that overlap (1 and 2), one of two windows (3), a
#: short one (4), one whose nearer weeks the rejected windows fill (5), and two in 2001 (6, 7), so a
#: gate can leave a year out. Read-once takes nothing out of it.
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
#: The null diagnosis's shared calendar (its test, worked by hand there: 11 and 12 register from one
#: instant, 13 is filled by their shadows and emptied, 14 shares nothing), with two events in 2001
#: so a gate can leave a year out. Read-once takes 3 of its 13 positions and empties block 13.
SHARED = [
    _w(11, 50.5, 1_800),
    _w(12, 50.5, 2_700),
    _w(13, 64.5, 900),
    _w(14, 120.25, 1_800),
    _w(15, 367.4, 1_800),
    _w(16, 371.6, 2_700),
]


def _plan(
    tmp: Path, calendar: Sequence[EventWindow], rejected: Sequence[EventWindow]
) -> dict[str, Any]:
    path = tmp / "calendar.json"
    path.write_text("{}", encoding="utf-8")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(joint, "load_main_set_calendar", lambda p: list(calendar))
        mp.setattr(joint, "load_calendar", lambda p: (list(calendar), list(rejected)))
        plan: dict[str, Any] = joint.plan_json(path, replicates=4, n_days=N_DAYS)
    plan["geometry"]["B"] = 199
    normalised: dict[str, Any] = json.loads(json.dumps(plan))
    return normalised


@pytest.fixture(scope="module")
def raw(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """The joint driver's plan on :data:`CALENDAR`, 380 days, four replicates, B = 199."""
    return _plan(tmp_path_factory.mktemp("plan"), CALENDAR, REJECTED)


@pytest.fixture(scope="module")
def shared(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """The joint driver's plan on :data:`SHARED`, 380 days, four replicates, B = 199."""
    return _plan(tmp_path_factory.mktemp("shared"), SHARED, [])


def _auc(x: Any, y: Any, **kw: Any) -> SimpleNamespace:
    """Test C stood in for: an AUC that reads its inputs, so a wrong contrast moves it."""
    return SimpleNamespace(full_signature_auc=0.5 + 1e-6 * float(np.sum(x) - np.mean(y) * len(x)))


@pytest.fixture
def stub_c(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ptree, "run_test_c_on_features", _auc)


def _drop_seconds(row: Mapping[str, Any]) -> dict[str, Any]:
    """A row without its process-time laps, which no two runs share."""
    return {k: v for k, v in row.items() if k != "seconds"}


# --------------------------------------------------------------------------------------
# (a) The field plant
# --------------------------------------------------------------------------------------


def test_the_field_is_xi0_once_at_every_registered_second_and_zero_elsewhere(
    raw: dict[str, Any],
) -> None:
    """Oracle: Bancel's ξ₀ typed here, and the calendar's rows marked here second by second.

    Events 1 and 2 overlap for 1,200 s: the field is ξ₀ there once, where ``spread`` adds the two
    events' budgets."""
    assert XI0 == joint.GCP_ANCHOR_XI0
    calendar = joint.plan_calendar(raw)
    (plant,) = joint.plants(calendar, joint.EXTRA_CELLS)
    n = N_DAYS * DAY
    marked = np.zeros(n, dtype=bool)
    for w in CALENDAR:
        marked[_s(w.start) : _s(w.end)] = True
    for c0 in range(0, n, 4_000_000):
        rho = plant.excess(c0, min(4_000_000, n - c0)) / (N - 1)
        here = marked[c0 : c0 + rho.size]
        assert np.allclose(rho[here], XI0, rtol=1e-14, atol=0.0)
        assert not rho[~here].any()
    assert plant.excess(-WEEK, WEEK).sum() == 0.0 and plant.excess(n, WEEK).sum() == 0.0
    # The overlap of events 1 and 2: the field once; the budget shape adds the two events' levels.
    lap = _s(CALENDAR[1].start)
    spread = joint.Plant(joint.probe.effect_segments(calendar, "spread", 1.0, MAIN_SET_START))
    one = joint.Plant(joint.probe.effect_segments(CALENDAR[:1], "spread", 1.0, MAIN_SET_START))
    assert spread.excess(lap, 1)[0] > one.excess(lap, 1)[0]
    assert plant.excess(lap, 1)[0] / (N - 1) == pytest.approx(XI0, rel=1e-14)
    # The field is the joint driver's sixth cell, after the five, at multiple one.
    assert joint.ALL_CELL_NAMES == (*joint.CELL_NAMES, "field_xi0")
    assert joint.EXTRA_CELLS == (("field_xi0", "field", 1.0),)


def test_x2_reads_the_plant_at_every_second_and_fails_one_that_adds_or_leaks(
    raw: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Oracle: the registered seconds counted here from the rows; the plant check through its real
    entry point on the field the tasks build, then on a field that adds where events overlap and on
    one that leaks one second past a window."""
    marked: set[int] = set()
    for w in CALENDAR:
        marked.update(range(_s(w.start), _s(w.end)))
    blocks = {t // joint.STRIDE for t in marked}
    check = xi0.plant_check(raw)
    assert check["held"] and check["registered_seconds"] == len(marked)
    assert check["touched_blocks"] == len(blocks)
    assert check["digest"] == xi0.field_plant(raw).digest()
    level = (N - 1) * XI0

    def adds(calendar: Sequence[EventWindow], multiple: float) -> list[tuple[int, int, float]]:
        return [(_s(w.start), _s(w.end), level) for w in calendar]

    monkeypatch.setattr(joint, "field_segments", adds)
    added = xi0.plant_check(raw)
    assert not added["held"] and added["largest_relative_offset_inside"] == pytest.approx(1.0)

    def leaks(calendar: Sequence[EventWindow], multiple: float) -> list[tuple[int, int, float]]:
        (a, b, v), *rest = xi0_field
        return [(a, b + 1, v), *rest]

    monkeypatch.undo()
    xi0_field = joint.field_segments(joint.plan_calendar(raw), 1.0)
    monkeypatch.setattr(joint, "field_segments", leaks)
    leaked = xi0.plant_check(raw)
    assert not leaked["held"] and leaked["largest_outside"] == pytest.approx(XI0, rel=1e-14)


# --------------------------------------------------------------------------------------
# (b) The keys: adding the cell moves no other cell's draws
# --------------------------------------------------------------------------------------


def _source(raw: dict[str, Any], every: bool, rep: int = 2) -> Any:
    plan = joint.tree_plan(raw)
    calendar = joint.plan_calendar(raw)
    cells = joint.plants(calendar, joint.ALL_CELLS) if every else joint.plants(calendar)
    return joint.JointSource(joint.read_geometry(raw), plan.geometry, rep, cells)


def test_the_field_reads_the_five_cells_archive_and_moves_none_of_their_draws(
    raw: dict[str, Any],
) -> None:
    """Oracle: the five cells' own source, the one every stored record read through."""
    five, six = _source(raw, False), _source(raw, True)
    geometry = joint.read_geometry(raw)
    for ci in range(len(joint.CELLS)):
        for e, k in ((0, 0), (2, 1), (4, 0)):
            assert np.array_equal(six.event(ci, e, k), five.event(ci, e, k))
        assert np.array_equal(
            six.seq(5, ci, 1).generate_state(4), five.seq(5, ci, 1).generate_state(4)
        )
        assert six.index(joint.CELL_NAMES[ci]) == five.index(joint.CELL_NAMES[ci]) == ci
    assert np.array_equal(six.shadow(3, 2, 1), five.shadow(3, 2, 1))
    assert six.baseline_starts == five.baseline_starts
    # The field is index 5: its seeds are its own, its archive the null one off the registered
    # seconds and planted on them.
    assert six.index(joint.FIELD) == 5
    (s5,) = six.seq(5, 5, 1).generate_state(1)
    assert all(s5 != six.seq(5, ci, 1).generate_state(1)[0] for ci in range(5))
    first, n = geometry.blocks[0][0]
    field, null = six.event(5, 0, 0), six.event(0, 0, 0)
    registered = np.zeros(n, dtype=bool)
    for w in CALENDAR:
        a, b = _s(w.start) - first, _s(w.end) - first
        registered[max(a, 0) : max(min(b, n), 0)] = True
    assert registered.any() and (~registered).any()
    assert np.array_equal(field[~registered], null[~registered])
    assert not np.array_equal(field[registered], null[registered])


def test_a_selection_is_each_named_cell_once_in_the_cells_order() -> None:
    assert joint.selected(None) == joint.CELL_NAMES
    assert joint.selected(("field_xi0", "null")) == ("null", "field_xi0")
    for bad in (("nothing",), ("null", "null"), ()):
        with pytest.raises(ValueError):
            joint.selected(bad)


def test_a_period_only_cell_is_read_by_the_read_once_reading_alone(raw: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        joint.run_phase3(raw, 0, cells=("field_xi0",), period_only=("null",))


def _task_code_driver(tmp: Path) -> ModuleType:
    """The joint driver at ``TASK_CODE``, the commit whose code every stored record ran, from git."""
    done = subprocess.run(
        ["git", "-C", str(_ROOT), "show", f"{joint.TASK_CODE}:scripts/study1_outcome1_joint.py"],
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        pytest.skip(f"{joint.TASK_CODE} is not in this checkout's history")
    path = tmp / "study1_outcome1_joint_at_task_code.py"
    path.write_text(done.stdout, encoding="utf-8")
    name = "study1_outcome1_joint_at_task_code"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # its dataclasses resolve their annotations through it
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def default3(raw: dict[str, Any]) -> dict[str, Any]:
    """Replicate 1's Phase 3 by the default path, the five cells, Test C stood in for."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(ptree, "run_test_c_on_features", _auc)
        row: dict[str, Any] = joint.run_phase3(raw, 1)
    return row


@pytest.fixture(scope="module")
def default4(raw: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Replicate 0's Phase 4 by the default path, the five cells, with their scores."""
    out: tuple[dict[str, Any], dict[str, Any]] = joint.run_phase4(raw, 0)
    return out


@pytest.mark.slow
def test_the_default_paths_are_the_task_code_s_byte_for_byte(
    raw: dict[str, Any],
    tmp_path: Path,
    stub_c: None,
    default3: dict[str, Any],
    default4: tuple[dict[str, Any], dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A change detector, labelled as one: the five cells' Phase 3 and Phase 4 by the default paths
    against the same functions at ``TASK_CODE``, which wrote every stored record. It establishes
    that the field, the selector and the switch, each off, change nothing those records hold; it
    says nothing of whether the records are right."""
    old = _task_code_driver(tmp_path)
    # Its parity tree is whichever module the import system holds now, which another test file may
    # have loaded afresh: Test C is stood in for there too.
    monkeypatch.setattr(old.ptree, "run_test_c_on_features", _auc)
    assert json.dumps(_drop_seconds(default3)) == json.dumps(_drop_seconds(old.run_phase3(raw, 1)))
    (new4, new_scores), (old4, old_scores) = default4, old.run_phase4(raw, 0)
    assert json.dumps(_drop_seconds(new4)) == json.dumps(_drop_seconds(old4))
    assert new_scores.keys() == old_scores.keys()
    # A window not scored (the holdout, and the last windows of the span) is NaN in both.
    assert all(np.array_equal(new_scores[k], old_scores[k], equal_nan=True) for k in new_scores)


@pytest.mark.slow
def test_a_cell_read_alone_reads_as_it_does_among_the_five(
    raw: dict[str, Any],
    stub_c: None,
    default3: dict[str, Any],
    default4: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """Oracle: the default paths. Phase 3's shared reads (shadows, baselines) are drawn again from
    the same keys; Phase 4's null is scored, and its shortcut read, only where the null is
    selected, and the field's row names its plant."""
    among = default3
    alone = joint.run_phase3(raw, 1, cells=("spread_1",))
    assert list(alone["cells"]) == ["spread_1"]
    assert alone["cells"]["spread_1"] == among["cells"]["spread_1"]
    plants = joint.plants(joint.plan_calendar(raw), joint.ALL_CELLS)
    assert alone["plants"] == {"spread_1": plants[2].digest()}
    default, scores = default4
    picked, picked_scores = joint.run_phase4(raw, 0, cells=("spread_1", "null"))
    assert picked["cells"] == {k: default["cells"][k] for k in ("null", "spread_1")}
    assert np.array_equal(picked_scores["spread_1"], scores["spread_1"], equal_nan=True)
    field, _ = joint.run_phase4(raw, 0, cells=("field_xi0",))
    assert list(field["cells"]) == ["field_xi0"] and "shortcut" not in field["cells"]["field_xi0"]
    assert field["plants"] == {"field_xi0": plants[5].digest()}
    assert field["cells"]["field_xi0"]["touched_blocks"] == xi0.plant_check(raw)["touched_blocks"]
    assert {k: field[k] for k in xi0._P4_FIELDS} == {k: default[k] for k in xi0._P4_FIELDS}


# --------------------------------------------------------------------------------------
# (c) Read-once
# --------------------------------------------------------------------------------------


@pytest.fixture
def every_branch(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test A's level at 1, so every Test A rejects and Test D, the central gate and locus run; and
    the field at 30 ξ₀, where the period rule's p falls below the central rule's in the replicates
    the tests below read, so the period gate and locus run too."""
    monkeypatch.setattr(ptree, "ALPHA", 1.0)
    monkeypatch.setattr(joint, "ALL_CELLS", (*joint.CELLS, ("field_xi0", "field", 30.0)))


@pytest.mark.slow
def test_with_every_position_kept_the_read_once_reading_is_run_set_s_byte_for_byte(
    raw: dict[str, Any], stub_c: None, every_branch: None
) -> None:
    """Oracle: ``ptree.run_set``, the reading every stored record ran, through every branch."""
    kept = xi0.every_position(raw)
    ran = set()
    for cell in ("null", "field_xi0"):
        mine = joint.run_phase3(raw, 1, cells=(cell,), kept=kept)
        theirs = joint.run_phase3(raw, 1, cells=(cell,))
        assert json.dumps(mine["cells"]) == json.dumps(theirs["cells"])
        ran |= {f"gate.{k}" for k in mine["cells"][cell]["gate"]}
        ran |= {"test_d.period"} if mine["cells"][cell]["test_d"]["start-60s"]["period"] else set()
        # Over every tile the period reading is the read-once one, nothing being taken out.
        every = mine["every_tile"][cell]
        assert every == {k: mine["cells"][cell]["period"][k] for k in every}
    assert ran == {"gate.central", "gate.period", "test_d.period"}


def _harness_reading_of_kept_tiles(
    raw: dict[str, Any], rep: int, kept: Sequence[np.ndarray], cell: str
) -> dict[str, Any]:
    """The harness's own period reading of the kept tiles alone, built here.

    Each kept tile is made a block of its own (``period.Block``, one tile) and drawn as the slice of
    its block's archive read that holds it with its true margins, so ``ptree.schedule_stats`` reads
    exactly the kept tiles, Test D's moved windows their true neighbouring seconds, and a schedule's
    weight is its kept count; a schedule with none is left out. Read by the harness's own Test A,
    Test B, Phase 5, Test D, gate and locus, on the read-once reading's seeds.
    """
    plan = joint.tree_plan(raw, (cell,))
    geometry = joint.read_geometry(raw)
    calendar = joint.plan_calendar(raw)
    source = joint.JointSource(
        geometry, plan.geometry, rep, joint.plants(calendar, joint.ALL_CELLS)
    )
    rows = geometry.period_events
    live = [i for i, m in enumerate(kept) if m.any()]
    tile, margin = joint.TILE, joint.MARGIN
    where: list[list[tuple[int, int]]] = []
    schedules = []
    for i in live:
        schedule = plan.schedules[rows[i]]
        places = [(k, t) for k, b in enumerate(schedule.blocks) for t in range(b.tiles)]
        where.append([p for p, keep in zip(places, kept[i], strict=True) if keep])
        one = joint.period.Block(1, 0, (0, tile))
        schedules.append(replace(schedule, blocks=tuple(one for _ in where[-1]), central_block=0))
    tplan = replace(
        plan, schedules=tuple(schedules), extents=tuple(plan.extents[rows[i]] for i in live)
    )

    def sliced(read: Any) -> Any:
        def draw(e: int, i: int) -> np.ndarray:
            k, t = where[e][i]
            out: np.ndarray = read(rows[live[e]], k)[tile * t : tile * t + tile + 2 * margin]
            return out

        return draw

    ci = source.index(cell)

    def seed(*parts: int) -> int:
        return int(source.seq(*parts).generate_state(1, dtype=np.uint32)[0])

    def event(e: int, k: int) -> np.ndarray:
        out: np.ndarray = source.event(ci, e, k)
        return out

    def shadow(j: int) -> Any:
        return sliced(lambda e, k: source.shadow(j, e, k))

    n_perm = plan.geometry.B
    events = ptree.schedule_stats(tplan, sliced(event), with_triples=True)
    shadows = [ptree.schedule_stats(tplan, shadow(j), with_triples=True) for j in range(5)]
    obs, perm = ptree.period_groups(events, shadows, tplan, seed=seed(5, ci, 1), n_perm=n_perm)
    reading = ptree.period_reading(obs, perm)
    reading["phase5"] = stage2.period_phase5(events, shadows, tplan, seed(5, ci, 3))
    xp, yp, _ = stage2.schedule_rows(events, shadows)
    reading["test_c_auc"] = _auc(xp, yp).full_signature_auc
    moved = {}
    for label, (offset, duration) in stage2.perturbations().items():
        ev = ptree.schedule_stats(tplan, sliced(event), offset=offset, duration=duration)
        sh = [
            ptree.schedule_stats(tplan, shadow(j), offset=offset, duration=duration)
            for j in range(5)
        ]
        o, pm = ptree.period_groups(ev, sh, tplan, seed=seed(8, ci, 1), n_perm=n_perm)
        at = joint.parity.read_parity(o, pm)["p"]
        moved[label] = {part: float(at[part]) for part in ptree.PARTS}
    without = [ptree.schedule_stats(tplan, sliced(event), drop_egg=egg) for egg in range(N)]
    reports = ptree.period_gate(
        tplan,
        events,
        shadows,
        without,
        floors={
            "whole": ptree.STAGE_2A_FLOORS["test_a"],
            "even": plan.floors["test_a_even"],
            "odd": plan.floors["test_a_odd"],
        },
        rng=np.random.default_rng(source.seq(6, ci, 1)),
    )
    return {
        "period": reading,
        "moved": moved,
        "gate": {part: stage2.gate_row(r) for part, r in reports.items()},
        "locus": stage2.locus_row(xp, yp, tplan, seed(9, ci, 1), tile),
    }


def _close(ours: Any, want: Any) -> None:
    """Equal, every float to a relative 1e-10 (a tile's features computed one at a time, not a block's)."""
    if isinstance(want, Mapping):
        assert set(ours) == set(want)
        for k in want:
            _close(ours[k], want[k])
    elif isinstance(want, list | tuple):
        assert len(ours) == len(want)
        for a, b in zip(ours, want, strict=True):
            _close(a, b)
    elif isinstance(want, float):
        assert ours == pytest.approx(want, rel=1e-10, abs=1e-300)
    else:
        assert ours == want


@pytest.fixture(scope="module")
def field_ro(shared: dict[str, Any]) -> dict[str, Any]:
    """Replicate 1's field-cell task on the shared plan, every branch run (see ``every_branch``)."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(ptree, "run_test_c_on_features", _auc)
        mp.setattr(ptree, "ALPHA", 1.0)
        mp.setattr(joint, "ALL_CELLS", (*joint.CELLS, ("field_xi0", "field", 30.0)))
        row, passed = xi0.run_field_p3(shared, 1)
        want = _harness_reading_of_kept_tiles(shared, 1, xi0.read_once(shared).kept, "field_xi0")
        central = joint.run_phase3(shared, 1, cells=("field_xi0",))["cells"]["field_xi0"]
    return {"row": row, "pass": passed, "want": want, "central": central}


@pytest.mark.slow
def test_the_field_reads_the_kept_tiles_as_the_harness_reads_a_plan_of_them(
    shared: dict[str, Any], field_ro: dict[str, Any]
) -> None:
    """Oracle: :func:`_harness_reading_of_kept_tiles`, on the masks production's ``read_once``
    gives. Every period reading of the cell is the kept tiles': Test A's p's, statistic and Test B,
    Phase 5, Test C's contrast, Test D's moved p's, the gate's three parts and the locus. The
    central rule is the one without read-once."""
    cell = field_ro["row"]["cells"]["field_xi0"]
    want = field_ro["want"]
    _close({k: cell["period"][k] for k in want["period"]}, want["period"])
    assert {label: m["period"] for label, m in cell["test_d"].items()} == want["moved"]
    _close(cell["gate"]["period"], want["gate"])
    _close(cell["locus"]["period"], want["locus"])
    assert cell["central"] == field_ro["central"]["central"]
    assert {k: m["central"] for k, m in cell["test_d"].items()} == {
        k: m["central"] for k, m in field_ro["central"]["test_d"].items()
    }
    assert cell["gate"]["central"] == field_ro["central"]["gate"]["central"]
    # The rule took positions out here: the read-once reading is not the one over every tile.
    assert field_ro["pass"]["taken_out"] == 3 and field_ro["pass"]["emptied"] == 1
    every = field_ro["row"]["every_tile"]["field_xi0"]
    assert every["statistic"]["whole"] != cell["period"]["statistic"]["whole"]
    assert field_ro["row"]["read_once_schedules"] == {"period": 6, "kept": 5}


@pytest.mark.slow
def test_the_null_cell_s_period_reading_is_the_reviewed_arms_aa_ro_and_aa(
    shared: dict[str, Any], field_ro: dict[str, Any]
) -> None:
    """Oracle: the null diagnosis's own read-once run (``run_arms``, arm set ``read_once``), the
    reviewed arms X5 and X1 read the stored records of: the p's exactly, the statistic to a relative
    1e-10."""
    arms, steps = diag.run_arms(shared, 1, "read_once")
    null = field_ro["row"]["period_only"]["null"]
    for ours, arm in ((null["read_once"], arms[diag.RO_ARM]), (null["every_tile"], arms["AA"])):
        assert ours["p"] == arm["p"] and ours["test_b_p"] == arm["test_b_p"]
        _close(ours["statistic"], arm["statistic"])
    assert field_ro["pass"] == steps["reads"]["read_once"]
    assert isinstance(null["read_once"]["test_c_auc"], float)


@pytest.mark.slow
def test_read_once_reaches_the_reading_through_its_call_site(
    shared: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stub_c: None
) -> None:
    """The call site, reverted (testing_instructions §2.5): the field task through its real entry
    point, then with production's ``read_once`` replaced by one that keeps every position. Kept,
    the read-once reading is the one over every tile; the rule's, it is not."""
    monkeypatch.setattr(xi0, "start_state", lambda d: "c0ffee")
    monkeypatch.setattr(xi0, "unmoved", lambda commit, d: None)
    real = diag.pr.read_once

    def reading(out: Path) -> tuple[dict[str, Any], dict[str, Any]]:
        path = xi0.run_task(shared, 1, out)
        assert path == out / "p3_r0001.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        row = doc["row"]
        return row["cells"]["field_xi0"]["period"], row["every_tile"]["field_xi0"] | {
            "pass": doc["read_once"]
        }

    ruled, every = reading(tmp_path / "rule")
    assert ruled["p"] != every["p"] and every["pass"]["taken_out"] == 3

    def keep_all(ids: Any, schedules: Any, spans: Any) -> Any:
        out = real(ids, schedules, spans)
        return replace(out, kept=tuple(np.asarray(s, dtype=bool) for s in spans), taken_out=())

    monkeypatch.setattr(diag.pr, "read_once", keep_all)
    kept, every_kept = reading(tmp_path / "kept")
    assert every_kept["pass"]["taken_out"] == 0
    assert {k: kept[k] for k in ("p", "statistic", "test_b_p")} == {
        k: every_kept[k] for k in ("p", "statistic", "test_b_p")
    }
    assert every_kept["p"] == every["p"]


def test_read_tiles_refuses_masks_off_the_schedules(shared: dict[str, Any]) -> None:
    kept = list(xi0.read_once(shared).kept)
    with pytest.raises(ValueError):
        joint.run_phase3(shared, 0, cells=("field_xi0",), kept=[k[:-1] for k in kept])
    with pytest.raises(ValueError):
        joint.run_phase3(shared, 0, cells=("field_xi0",), kept=kept[:-1])


# --------------------------------------------------------------------------------------
# (d) The checks, through compose
# --------------------------------------------------------------------------------------

LABELS = ("start-60s", "start+60s", "duration*0.75", "duration*1.25")


def _reading(p: float, *, auc: bool = False) -> dict[str, Any]:
    out: dict[str, Any] = {
        "p": {"whole": p, "even": p, "odd": p, "maxt": p},
        "statistic": {"whole": 1.0e-6, "even": 5.0e-7, "odd": 5.0e-7},
        "groups": [1.0e-7] * 10,
        "test_b_p": p,
    }
    if auc:
        out["test_c_auc"] = 0.5
    return out


def _cell(ready: bool) -> dict[str, Any]:
    """A field Phase-3 cell: ``ready`` meets every Phase-3/5 conjunct of Outcome 1, central-carried."""
    p_c = 0.0004 if ready else 0.9
    return {
        "central": {
            "p": p_c,
            "statistic": 1.0,
            "levels": [0.1] * 5,
            "test_b_p": 0.5,
            "phase5": {"p": 0.001, "statistic": 1.0},
            "test_c_auc": 0.5,
        },
        "period": {**_reading(0.9), "phase5": {"p": 0.5, "statistic": 1.0}, "test_c_auc": 0.5},
        "test_d": {
            lab: {"central": 0.001, "period": {"whole": 0.9, "even": 0.9, "odd": 0.9}}
            for lab in LABELS
        }
        if ready
        else None,
        "gate": {"central": {"verdict": "survived", "es_full": 1.0}} if ready else {},
        "locus": {"central": {"locus": "correlation", "level_2_share": 0.3}} if ready else {},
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


class _Records(SimpleNamespace):
    """A complete, consistent record set on the small plan: this run's, the joint run's stored
    ones and the read-once diagnosis's, every host an IN node."""

    def write(self, directory: Path, name: str, doc: Mapping[str, Any]) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        (directory / f"{name}.json").write_text(json.dumps(doc), encoding="utf-8")

    def read(self, directory: Path, name: str) -> dict[str, Any]:
        out: dict[str, Any] = json.loads((directory / f"{name}.json").read_text(encoding="utf-8"))
        return out

    def compose(self, first: int | None = None) -> dict[str, Any]:
        out: dict[str, Any] = xi0.compose(self.raw, self.records, self.joint, self.ro, first)
        return out


@pytest.fixture
def records(raw: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Records:
    monkeypatch.setattr(diag, "JOINT_PLAN_DIGEST", joint.digest(raw))
    passed = xi0.read_once(raw).record()
    monkeypatch.setattr(xi0, "X3_COUNTS", {k: passed[k] for k in xi0.X3_COUNTS})
    monkeypatch.setattr(xi0, "X3_KEPT_SHA256", passed["kept_sha256"])
    monkeypatch.setattr(xi0, "source_state", lambda also: ("compose", False))
    plant = xi0.plant_check(raw)
    out = _Records(
        raw=raw, records=tmp_path / "records", joint=tmp_path / "joint", ro=tmp_path / "ro"
    )
    digest = joint.digest(raw)
    prov = {"git_head": "a" * 40, "host": "IN-001", "wall_s": 3600.0, "peak_rss_self_gb": 3.0}
    stored_prov = {**prov, "host": "IN-002"}
    for r in range(4):
        ready, enriched = r % 2 == 0, r != 3
        base = {"measurement": xi0.MEASUREMENT, "plan_sha256": digest, "replicate": r}
        row3 = {
            "family": "plain",
            "cells": {"field_xi0": _cell(ready)},
            "seconds": {"events": 10.0},
            "every_tile": {"field_xi0": _reading(0.03 if r < 2 else 0.6)},
            "period_only": {
                "null": {"read_once": _reading(0.4, auc=True), "every_tile": _reading(0.3)}
            },
            "replicate": r,
            "derivation": {"max_miss": 1e-15, "seconds_read": 100},
            "plants": {"field_xi0": plant["digest"], "null": "x"},
        }
        out.write(
            out.records,
            f"p3_r{r:04d}",
            {**base, "kind": "p3", "row": row3, "read_once": passed, "provenance": prov},
        )
        row4 = {
            "replicate": r,
            "cells": {
                "field_xi0": {
                    "exact": _p4(0.002 if enriched else 0.4),
                    "touched_blocks": plant["touched_blocks"],
                    "rescored_windows": 1,
                }
            },
            "n_windows": 1,
            "n_scored": 1,
            "n_holdout": 1,
            "headline_events": 429,
            "seconds": {"exact": 10.0},
            "plants": {"field_xi0": plant["digest"]},
        }
        out.write(
            out.records, f"p4_r{r:04d}", {**base, "kind": "p4", "row": row4, "provenance": prov}
        )
        stored_cells = {name: _cell(False) for name in joint.CELL_NAMES}
        stored_cells["null"]["period"] = {
            **_reading(0.3),
            "phase5": {"p": 0.5, "statistic": 1.0},
            "test_c_auc": 0.5,
        }
        stored4 = {
            "replicate": r,
            "cells": {name: {"exact": _p4(0.5)} for name in joint.CELL_NAMES},
            "n_windows": 1,
            "n_scored": 1,
            "n_holdout": 1,
            "headline_events": 429,
            "seconds": {"exact": 1.0},
        }
        out.write(
            out.joint,
            f"p3_r{r:04d}",
            {
                "kind": "p3",
                "plan_sha256": digest,
                "row": {"cells": stored_cells, "replicate": r},
                "provenance": stored_prov,
            },
        )
        out.write(
            out.joint,
            f"p4_r{r:04d}",
            {"kind": "p4", "plan_sha256": digest, "row": stored4, "provenance": stored_prov},
        )
        for part in xi0.X1_PARTS:
            if part == "p4":
                row = {**stored4, "seconds": {"exact": 2.0}}
            else:
                row = {
                    "cells": {part: copy.deepcopy(stored_cells[part])},
                    "replicate": r,
                    "seconds": {},
                }
            out.write(
                out.records,
                f"x1_{part}_r{r:04d}",
                {**base, "kind": "x1", "part": part, "row": row, "provenance": prov},
            )
        out.write(
            out.ro,
            f"r{r:04d}",
            {
                "plan_sha256": digest,
                "arm_set": "read_once",
                "replicate": r,
                "arms": {"AA_RO": _reading(0.4)},
                "provenance": stored_prov,
            },
        )
    return out


def test_clean_records_are_read_and_a_pilot_reads_the_checks_alone(records: _Records) -> None:
    """Oracle: the hand-built design. Replicates 0 and 2 meet every Phase-3/5 conjunct, 0-2 enrich,
    so Outcome 1 is reached in 0 and 2; the period rule rejects at 0.05 over every tile in 0 and 1
    and under read-once in none."""
    doc = records.compose()
    assert doc["status"] == "read", doc.get("failed")
    reading = doc["reading"]
    assert reading["R1"]["count"] == 2 and reading["R2"]["conjuncts"]["count"] == 2
    assert reading["R3"]["count"] == 3
    paired = reading["R6"]["period"]["whole"]["paired_at_0.05"]
    assert (
        paired["both"],
        paired["read_once_only"],
        paired["every_tile_only"],
        paired["neither"],
    ) == (0, 0, 2, 2)
    assert doc["X"]["X1"]["checked"] == 4 * 6 + 4
    assert records.compose(first=3)["status"] == "pilot"
    assert "reading" not in records.compose(first=3)


def _fault(records: _Records, directory: str, name: str, path: Sequence[Any], value: Any) -> None:
    where = getattr(records, directory)
    doc = records.read(where, name)
    node = doc
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    records.write(where, name, doc)


@pytest.mark.parametrize(
    ("check", "fault"),
    [
        (
            "X1",
            (
                "records",
                "x1_spread_1_r0002",
                ("row", "cells", "spread_1", "central", "p"),
                0.9 + 2**-40,
            ),
        ),
        (
            "X1",
            ("records", "x1_p4_r0003", ("row", "cells", "null", "exact", "t_full"), 1.0 + 2**-30),
        ),
        (
            "X1",
            ("records", "p3_r0001", ("row", "period_only", "null", "every_tile", "test_b_p"), 0.31),
        ),
        ("X2", ("records", "p3_r0002", ("row", "plants", "field_xi0"), "another")),
        ("X2", ("records", "p4_r0001", ("row", "cells", "field_xi0", "touched_blocks"), 1)),
        ("X2", ("records", "p3_r0003", ("row", "derivation", "max_miss"), 1e-6)),
        ("X3", ("records", "p3_r0000", ("read_once", "taken_out"), 99)),
        ("X4", ("records", "p3_r0001", ("row", "every_tile", "field_xi0", "test_b_p"), None)),
        ("X4", ("records", "p4_r0002", ("row", "cells", "field_xi0", "exact", "n_shifts"), 833)),
        ("X5", ("ro", "r0003", ("arms", "AA_RO", "p", "odd"), 0.41)),
    ],
    ids=[
        "x1-a-p",
        "x1-a-statistic-between-in-nodes",
        "x1-the-null-every-tile",
        "x2-another-plant",
        "x2-touched-blocks",
        "x2-the-derivation",
        "x3-another-pass",
        "x4-a-missing-p",
        "x4-the-shifts",
        "x5-arm-aa-ro",
    ],
)
def test_each_check_fails_the_run_on_a_fault_of_its_own(
    records: _Records, check: str, fault: tuple[str, str, Sequence[Any], Any]
) -> None:
    _fault(records, *fault)
    doc = records.compose()
    assert doc["status"] == "failed" and doc["failed"] == [check] and "reading" not in doc


def test_x5_reads_an_ulp_as_the_pilot_showed_it_and_fails_past_its_bound(records: _Records) -> None:
    """Oracle: Part 10.9's restated rule, worked by hand. The pilot's offsets: a group of 1e-7 off by
    4.4e-16 absolute (4.4e-9 relative, which X1's 1e-12 would fail) and a statistic off by the same
    hold. 2e-14 absolute, twice the bound, fails on a group and on a statistic alike."""
    path = ("arms", "AA_RO")
    _fault(records, "ro", "r0001", (*path, "groups", 4), 1.0e-7 + 4.4e-16)
    _fault(records, "ro", "r0002", (*path, "statistic", "even"), 5.0e-7 + 4.4e-16)
    doc = records.compose()
    assert doc["status"] == "read", doc.get("failed")
    x5 = doc["X"]["X5"]
    assert x5["held"] and x5["largest"]["group_absolute"] == pytest.approx(4.4e-16, rel=0.05)
    assert x5["largest"]["statistic_relative"] > 1e-12
    _fault(records, "ro", "r0001", (*path, "groups", 4), 1.0e-7 + 2e-14)
    assert records.compose()["failed"] == ["X5"]
    _fault(records, "ro", "r0001", (*path, "groups", 4), 1.0e-7)
    _fault(records, "ro", "r0002", (*path, "statistic", "even"), 5.0e-7 + 2e-14)
    assert records.compose()["failed"] == ["X5"]
    _fault(records, "ro", "r0002", (*path, "statistic", "even"), 5.0e-7)
    _fault(records, "ro", "r0003", (*path, "groups"), [1.0e-7] * 9)
    assert records.compose()["failed"] == ["X5"]


def test_the_host_rule_gates_a_statistic_only_between_in_nodes(records: _Records) -> None:
    """Oracle: the null diagnosis's rule (its §5): a statistic off by a relative 2⁻³⁰ fails where
    both records name IN nodes and is reported elsewhere; off by 2⁻⁴⁵ (≈ 2.8e-14, under 1e-12)
    it holds on both; a p off by one ulp fails on any host."""
    _fault(
        records,
        "records",
        "x1_window_1_r0001",
        ("row", "cells", "window_1", "central", "statistic"),
        1.0 + 2**-45,
    )
    assert records.compose()["status"] == "read"
    _fault(
        records,
        "records",
        "x1_window_1_r0001",
        ("row", "cells", "window_1", "central", "statistic"),
        1.0 + 2**-30,
    )
    assert records.compose()["failed"] == ["X1"]
    _fault(records, "records", "x1_window_1_r0001", ("provenance", "host"), "CN-159")
    doc = records.compose()
    assert doc["status"] == "read"
    offsets = doc["X"]["X1"]["x1_offsets"]["r1 window_1"]
    assert offsets["gated"] is False and offsets["largest_statistic_offset"] == pytest.approx(
        2**-30, rel=1e-6
    )
    _fault(
        records,
        "records",
        "x1_window_1_r0001",
        ("row", "cells", "window_1", "central", "p"),
        math.nextafter(0.9, 1.0),
    )
    assert records.compose()["failed"] == ["X1"]


def test_records_off_the_table_or_naming_two_commits_are_refused(records: _Records) -> None:
    records.write(records.records, "p3_r0099", {"row": {}})
    with pytest.raises(ValueError):
        records.compose()
    (records.records / "p3_r0099.json").unlink()
    _fault(records, "records", "p4_r0002", ("provenance", "git_head"), "b" * 40)
    with pytest.raises(ValueError):
        records.compose()
    _fault(records, "records", "p4_r0002", ("provenance", "git_head"), "a" * 40)
    (records.records / "x1_p4_r0003.json").unlink()
    with pytest.raises(ValueError):
        records.compose(first=3)


def test_compare_reads_ps_exactly_and_keys_and_lengths_whole() -> None:
    stored = {"p": 0.5, "statistic": 1.0, "levels": [1.0, 2.0], "test_d": {"x": {"central": 0.1}}}
    assert xi0.compare(copy.deepcopy(stored), stored, gated=True) == ([], 0.0)
    for path, value in (
        (("levels",), [1.0]),
        (("test_d", "x", "central"), 0.1 + 2**-50),
        (("extra",), 1),
    ):
        ours = copy.deepcopy(stored)
        node: Any = ours
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = value
        assert xi0.compare(ours, stored, gated=False)[0], path


# --------------------------------------------------------------------------------------
# (e) The reading worked by hand
# --------------------------------------------------------------------------------------


def _row(o1: bool, c2: bool, e3: bool, ro: float, every: float) -> dict[str, Any]:
    return {
        "verdict": "rejection" if c2 else "no_rejection",
        "outcome": "outcome_1" if o1 else "none",
        "candidate": c2,
        "p4": e3,
        "p4_carrier": "full",
        "failing": None if o1 else "verdict",
        "central": 0.5,
        "combined": 0.5,
        "read_once": {"whole": ro, "pair": ro, "test_b": ro},
        "every_tile": {"whole": every, "pair": every, "test_b": every},
    }


def test_s3_reads_the_paired_difference_s_interval_against_zero() -> None:
    """Oracle: counts by hand. With read-once rejecting in 10 of 40 fewer replicates and never
    where every tile does not, every resample's difference is at most 0, and below it unless it
    misses all ten, a chance of (30/40)^40 ≈ 1e-5 a resample; and the mirror."""
    lowers = [_row(False, False, False, 0.5 if i < 10 else 0.01, 0.01) for i in range(40)]
    assert xi0.read_cell(lowers)["S3"] == xi0.S3_LOWERS
    raises = [_row(False, False, False, 0.01, 0.5 if i < 10 else 0.01) for i in range(40)]
    assert xi0.read_cell(raises)["S3"] == xi0.S3_RAISES
    same = [_row(False, False, False, 0.01, 0.01) for _ in range(40)]
    assert xi0.read_cell(same)["S3"] == xi0.S3_NONE
    reading = xi0.read_cell(lowers)
    paired = reading["R6"]["period"]["whole"]["paired_at_0.05"]
    assert (paired["both"], paired["every_tile_only"]) == (30, 10)
    assert paired["difference"] == pytest.approx(-0.25)
    assert reading["R6"]["period"]["whole"]["0.01"]["every_tile"]["count"] == 0


def test_r1_to_r4_are_counted_by_hand_and_s1_s2_are_the_joint_run_s() -> None:
    rows = [_row(i < 30, i < 36, i < 32, 0.5, 0.5) for i in range(40)]
    reading = xi0.read_cell(rows)
    assert reading["R1"]["count"] == 30 and reading["R2"]["conjuncts"]["count"] == 36
    assert reading["R3"]["count"] == 32 and reading["R4"]["product"] == pytest.approx(0.9 * 0.8)
    assert reading["R4"]["delta"] == pytest.approx(0.75 - 0.72)
    assert reading["S1"] == joint.s1(reading["R1"]["wilson"]) == "most"
    assert reading["S2"] == joint.s2(reading["R4"]["bootstrap"])


def test_the_bootstrap_draws_once_from_its_own_seed() -> None:
    a, b = xi0.bootstrap_indices(50), xi0.bootstrap_indices(50)
    assert np.array_equal(a, b) and a.shape == (xi0.BOOTSTRAP, 50)
    rng = np.random.default_rng(np.random.SeedSequence([2026121241, 1]))
    assert np.array_equal(a, rng.integers(0, 50, size=(10_000, 50)))


# --------------------------------------------------------------------------------------
# The task table
# --------------------------------------------------------------------------------------


def test_the_real_task_table_deals_every_task_once_and_reads_back_by_name() -> None:
    """The real table: 400 replicates, 800 field tasks and X1's 24, every index one name; the pilot's
    packs deal the field's first three replicates and X1's, the pass's every field task left."""
    raw = {"replicates": 400}
    names = [xi0.task_name(*xi0.task_of(i, raw)) for i in range(xi0.n_tasks(raw))]
    assert len(names) == len(set(names)) == 824
    assert names[0] == "p3_r0000" and names[400] == "p4_r0000"
    assert names[800] == "x1_null_r0000" and names[823] == "x1_p4_r0003"
    pilot = xi0.due_packs(raw, set(), 1, 3, x1=True)
    assert sorted(i for line in pilot for i in line) == [0, 1, 2, 400, 401, 402, *range(800, 824)]
    (line,) = pilot

    def rank(i: int) -> int:
        kind, _, part = xi0.task_of(i, raw)
        return 0 if kind == "x1" and part != "p4" else 1 if kind == "p3" else 2

    assert [rank(i) for i in line] == sorted(rank(i) for i in line) and rank(line[0]) == 0
    done = {names[i] for i in (0, 1, 2, 400, 401, 402)}
    packs = xi0.due_packs(raw, done, 10)
    dealt = sorted(i for line in packs for i in line)
    assert dealt == sorted(set(range(800)) - {0, 1, 2, 400, 401, 402})
    with pytest.raises(ValueError):
        xi0.task_of(824, raw)


# --------------------------------------------------------------------------------------
# (f) The job
# --------------------------------------------------------------------------------------

_JOB = _ROOT / "scripts" / "hpc" / "calibration" / "study1_outcome1_xi0.pbs"
_PIN = re.compile(r'^PRECOMMIT_SHA="([0-9a-f]{7,40})"$', re.M)
#: Every ``scripts/`` module the driver imports, transitively.
_IMPORTED = (
    "study1_outcome1_xi0.py",
    "study1_outcome1_joint.py",
    "study1_outcome1_null_diag.py",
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
    assert {p.name for p in xi0._drivers()} == set(_IMPORTED)


def test_the_pin_holds_this_driver_and_its_seed() -> None:
    (pin,) = _PIN.finditer(_JOB.read_text(encoding="utf-8"))
    done = subprocess.run(
        ["git", "-C", str(_ROOT), "show", f"{pin.group(1)}:scripts/study1_outcome1_xi0.py"],
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        pytest.skip(f"the pin {pin.group(1)} is not in this checkout's history")
    assert "SEED: Final[int] = 2026121241" in done.stdout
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
    """The job at a stand-in pin: a repository of ``src/`` and the driver's modules, checked out at
    its one commit, and an interpreter that records each call."""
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


def test_a_task_runs_its_index_under_the_memory_timer(clone: _Clone) -> None:
    code, calls = clone.run(STEP="run", PBS_ARRAY_INDEX="823")
    out, held = clone.tmp / "out", clone.tmp / "joint"
    assert code == 0 and len(calls) == 1
    assert calls[0][1:] == [
        "task",
        "--plan",
        str(held / "plan.json"),
        "--index",
        "823",
        "--out",
        str(out / "records"),
    ]


@pytest.mark.parametrize("first", [None, "3"])
def test_compose_reads_both_runs_stored_records_and_a_pilot_its_first(
    clone: _Clone, first: str | None
) -> None:
    ro = clone.tmp / "ro"
    env = {"STEP": "compose", "RO": str(ro)} | ({"FIRST": first} if first else {})
    code, calls = clone.run(**env)
    out, held = clone.tmp / "out", clone.tmp / "joint"
    assert code == 0 and len(calls) == 1
    assert calls[0][1:] == [
        "compose",
        "--plan",
        str(held / "plan.json"),
        "--records",
        str(out / "records"),
        "--joint-records",
        str(held / "records"),
        "--ro-records",
        str(ro / "records"),
        "--out",
        str(out / "result.json"),
        *(["--first", first] if first else []),
    ]


@pytest.mark.parametrize("name", _IMPORTED)
def test_a_clone_whose_driver_moved_runs_nothing(clone: _Clone, name: str) -> None:
    assert clone.run(STEP="run", PBS_ARRAY_INDEX="0")[0] == 0  # the clone at its pin runs
    clone.calls.unlink()
    (clone.tmp / "repo" / "scripts" / name).write_text("# moved\n")
    assert clone.run(STEP="run", PBS_ARRAY_INDEX="0") == (3, [])
    clone.git("commit", "-qam", "moved")
    assert clone.run(STEP="run", PBS_ARRAY_INDEX="0") == (3, [])


def test_a_clone_with_an_untracked_module_under_src_runs_nothing(clone: _Clone) -> None:
    (clone.tmp / "repo" / "src" / "gcpsig" / "shadowing.py").write_text("")
    assert clone.run(STEP="run", PBS_ARRAY_INDEX="0") == (3, [])


@pytest.mark.parametrize(
    "env",
    [{"STEP": "run"}, {"STEP": "compose"}, {"STEP": "plan", "RO": "x"}],
    ids=["run-without-a-task", "compose-without-the-read-once-run", "an-unknown-step"],
)
def test_a_step_without_what_it_needs_runs_nothing(clone: _Clone, env: dict[str, str]) -> None:
    code, calls = clone.run(**env)
    assert code != 0 and calls == []
