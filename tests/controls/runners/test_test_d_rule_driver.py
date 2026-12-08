"""The Test D candidate's confirmation driver: its readings, cells, tasks, criteria and records.

Oracles, by part:

- **The overlapping perturbations**: §6.4's windows, placed by hand.
- **The four readings**: rows built by hand, the kept windows counted by hand.
- **The cells**: the tree driver's own correlation profile, and totals worked by hand.
- **The task table**: counts by hand.
- **The criteria**: shares built by hand on either side of each target.
- **The instrument's check**: the binomial tail, summed here from its terms.
- **The records and steps**: the tree driver's reader, which this driver reads through.
"""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from dataclasses import replace
from pathlib import Path
from types import ModuleType
from typing import Any

import pandas as pd
import pytest

from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.controls.runners.event_set_calibration import wilson_ci

_ROOT = Path(__file__).parents[3]
_PATH = _ROOT / "scripts" / "study1_test_d_rule.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_test_d_rule", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_test_d_rule"] = module
    spec.loader.exec_module(module)
    return module


driver = _load()
tree = driver.tree

#: Twelve events at the registered window length, which the candidate's eight perturbations need.
SMALL_SET = tree.Geometry(m_events=12, n_baseline_per_event=3, n_eggs=12, T_seconds=900, B=300)
T0 = pd.Timestamp("2003-06-01T12:00:00", tz="UTC")
LABELS = tree.test_d.PERTURBATION_LABELS
OFF_WINDOW = ("start-1800s", "start-900s", "start+900s", "start+1800s")
INSIDE = tuple(label for label in LABELS if label not in OFF_WINDOW)
BIG = 10 * tree.EFFECT_THRESHOLD
LOST = 0.30
NULL = {"aucs": [0.40 + 0.001 * i for i in range(200)], "design_sha256": "t" * 64, "commit": "abc"}
SOME = {"null": 40, "window_1": 20, "edge_1": 20, "edge_3": 20}


def _calendar(n: int = 14) -> list[EventWindow]:
    """Events 200 days apart, registered for 30 s, 10 min, 2 h and 24 h in turn."""
    lengths = (30, 600, 7_200, 86_400)
    return [
        EventWindow(
            event_id=i,
            start=T0 + pd.Timedelta(days=200 * i),
            end=T0 + pd.Timedelta(days=200 * i, seconds=lengths[i % 4]),
        )
        for i in range(n)
    ]


PROFILES = tree.event_profiles(_calendar(), SMALL_SET)


def _hand(
    *,
    a_p: float = 0.001,
    lost: tuple[str, ...] = (),
    at: dict[str, float] | None = None,
    replicate: int = 0,
) -> dict[str, Any]:
    """One replicate's row, by hand: everything clean, the ``lost`` windows at p = 0.30 and the
    windows of ``at`` at the p it gives."""
    rejects = a_p < tree.ALPHA
    perturbed = None
    if rejects:
        perturbed = {label: [LOST if label in lost else 0.001, BIG] for label in LABELS}
        for label, p in (at or {}).items():
            perturbed[label] = [p, BIG]
    return {
        "replicate": replicate,
        "test_a_p": a_p,
        "test_a_mmd": BIG,
        "test_b_p": 0.001,
        "p5_joint_p": 0.001,
        "p5_joint_mmd": 10 * tree.P5_FLOOR,
        "test_d": perturbed,
        "gate": {"verdict": "survived", "trigger": []} if rejects else None,
        "locus": {"locus": "correlation"} if rejects else None,
        "test_c_auc": None,
        "test_c_reason": None,
        "seconds": {"base": 1.0, **({"test_d": 12.0} if rejects else {})},
    }


# --- the readings --------------------------------------------------------------------------------


def test_the_overlapping_perturbations_are_the_eight_that_leave_part_of_the_window() -> None:
    """Oracle: §6.4 by hand. A 900-s window shifted by 900 s or 1,800 s shares no second with
    itself; shifted by 60 s or 300 s, or resized about its centre, it does. At T = 60 s every
    shift moves it wholly off, and only the four duration changes are left."""
    assert driver.overlapping(tree.REGISTERED) == INSIDE
    assert len(INSIDE) == 8 and set(OFF_WINDOW).isdisjoint(INSIDE)
    assert driver.overlapping(replace(SMALL_SET, T_seconds=60)) == tuple(
        label for label in LABELS if label.startswith("duration")
    )


def test_the_candidate_counts_six_of_the_eight_overlapping_windows() -> None:
    """By hand: eight kept, six kept, five kept. The four shifts off the window count neither
    way: all four lost beside eight kept is robust, all four kept beside five is fragile."""
    six_of_eight = driver.rules(tree.REGISTERED)[driver.PRIMARY]
    assert driver.PRIMARY == "six_of_eight"
    assert six_of_eight(_hand())
    assert six_of_eight(_hand(lost=INSIDE[:2]))
    assert not six_of_eight(_hand(lost=INSIDE[:3]))
    assert six_of_eight(_hand(lost=OFF_WINDOW))
    assert six_of_eight(_hand(lost=(*OFF_WINDOW, *INSIDE[-2:])))
    assert not six_of_eight(_hand(lost=INSIDE[2:5]))
    for trio in (INSIDE[:3], INSIDE[5:], (INSIDE[0], INSIDE[3], INSIDE[7])):
        assert not six_of_eight(_hand(lost=trio))


def test_a_window_is_kept_strictly_under_alpha() -> None:
    """p = 0.05 exactly is §7.1's indeterminate zone, not a rejection."""
    six_of_eight = driver.rules(tree.REGISTERED)[driver.PRIMARY]
    two = INSIDE[:2]
    assert six_of_eight(_hand(lost=two, at={"duration*0.5": 0.0499}))
    assert not six_of_eight(_hand(lost=two, at={"duration*0.5": 0.05}))


def test_the_first_comparison_counts_seven_of_the_thirteen_windows() -> None:
    """By hand: the unperturbed window is one of the thirteen, so six of the twelve are enough
    and five are not, wherever among the twelve they lie."""
    majority = driver.rules(tree.REGISTERED)["seven_of_thirteen"]
    assert majority(_hand(lost=LABELS[:6]))
    assert majority(_hand(lost=LABELS[6:]))
    assert not majority(_hand(lost=LABELS[:7]))
    assert not majority(_hand(lost=LABELS[5:]))


def test_the_second_comparison_asks_for_each_of_the_four_smallest() -> None:
    """±1 minute and ±25%: all four kept is robust whatever else is lost, one lost is not."""
    small = driver.rules(tree.REGISTERED)["four_small"]
    assert set(driver.SMALL) == {"start-60s", "start+60s", "duration*0.75", "duration*1.25"}
    assert small(_hand(lost=tuple(label for label in LABELS if label not in driver.SMALL)))
    for label in driver.SMALL:
        assert not small(_hand(lost=(label,)))


def test_the_registered_criterion_is_read_beside_them() -> None:
    readings = driver.rules(tree.REGISTERED)
    assert list(readings) == ["six_of_eight", "seven_of_thirteen", "four_small", "registered"]
    assert readings["registered"] is tree.is_robust
    one_out = _hand(lost=("start+900s",))
    assert readings["six_of_eight"](one_out) and not readings["registered"](one_out)


def test_a_geometry_without_the_eight_windows_is_refused() -> None:
    with pytest.raises(ValueError):
        driver.rules(replace(SMALL_SET, T_seconds=60))


# --- the design ----------------------------------------------------------------------------------


def test_the_design_is_the_one_the_owner_approved() -> None:
    """2026-11-16: the claimed effect on fresh replicates, the edge at once and three times its
    total, a null of 4,000; six of eight at 0.05; 0.80 and 0.90."""
    assert driver.CELLS == (
        ("null", "null", 0.0),
        ("window_1", "window", 1.0),
        ("edge_1", "edge", 1.0),
        ("edge_3", "edge", 3.0),
    )
    assert dict(driver.REPLICATES) == {"null": 4_000, "window_1": 400, "edge_1": 200, "edge_3": 200}
    assert (driver.PRIMARY_NEED, driver.N_OVERLAPPING, driver.MAJORITY_NEED) == (6, 8, 7)
    assert (driver.ALPHA, driver.POWER_TARGET, driver.FRAGILE_TARGET) == (0.05, 0.80, 0.90)
    assert driver.SEED == 2026111603 and driver.SEED != tree.SEED


def test_every_cell_is_a_shape_the_tree_driver_draws_and_the_edges_hold_the_claimed_total() -> None:
    """Oracle: the tree driver's own profile. The edge cells' correlation sums to once and three
    times the window cell's, on the analysed window's first 60 s."""
    profile = PROFILES[0]
    totals = {
        name: tree.rho_profile(shape, multiple, profile, tree.REGISTERED).sum()
        for name, shape, multiple in driver.CELLS
    }
    assert totals["null"] == 0.0
    assert totals["edge_1"] == pytest.approx(totals["window_1"], rel=1e-12)
    assert totals["edge_3"] == pytest.approx(3 * totals["window_1"], rel=1e-12)
    edge = tree.rho_profile("edge", 1.0, profile, tree.REGISTERED)
    assert edge[tree.REACH : tree.REACH + 60].all() and not edge[tree.REACH + 60 :].any()


def test_the_task_table_covers_each_cell_s_replicates_once() -> None:
    table = driver.tasks()
    assert len({t.name for t in table}) == len(table) == 800 + 80 + 40 + 40
    assert sum(t.count for t in table) == 4_800
    for name, n in driver.REPLICATES.items():
        covered = sorted(
            r for t in table if t.cell == name for r in range(t.first, t.first + t.count)
        )
        assert covered == list(range(n))


def test_each_quarter_holds_a_quarter_of_every_cell_with_the_long_tasks_first() -> None:
    """By hand: 20 + 10 + 10 effect blocks, then 200 null blocks, in each 240."""
    table = driver.tasks()
    for quarter in range(4):
        part = table[240 * quarter : 240 * (quarter + 1)]
        cells = [t.cell for t in part]
        assert cells[:40] == ["window_1"] * 20 + ["edge_1"] * 10 + ["edge_3"] * 10
        assert cells[40:] == ["null"] * 200


def test_a_pilot_s_table_is_one_block_a_cell() -> None:
    table = driver.tasks(dict.fromkeys(driver.REPLICATES, 1))
    assert [(t.cell, t.first, t.count) for t in table] == [
        ("window_1", 0, 1),
        ("edge_1", 0, 1),
        ("edge_3", 0, 1),
        ("null", 0, 1),
    ]


# --- the plan ------------------------------------------------------------------------------------


def _design(replicates: dict[str, int] | None = None) -> dict[str, Any]:
    design: dict[str, Any] = driver.design_record(
        PROFILES, SMALL_SET, replicates=replicates or SOME, calendar_sha256=None, null=NULL
    )
    return design


def test_a_plan_reads_back_and_an_edited_one_is_refused() -> None:
    design = _design()
    profiles, geometry, replicates, aucs = driver.read_design(json.loads(json.dumps(design)))
    assert (profiles, geometry, replicates, aucs) == (PROFILES, SMALL_SET, SOME, NULL["aucs"])
    edits: list[dict[str, Any]] = [
        {"seed": 7},
        {"cells": [["null", "null", 0.0]]},
        {"replicates": {**SOME, "null": 0}},
        {"rules": {**design["rules"], "primary_need": 5}},
        {"rules": {**design["rules"], "alpha": 0.10}},
        {"criteria": {**design["criteria"], "fragile_target": 0.5}},
        {"null": {**NULL, "aucs": []}},
        {"effect_threshold": 1e-4},
        {"edge_seconds": 30},
        {"geometry": {**design["geometry"], "m_events": 11}},
    ]
    for edit in edits:
        with pytest.raises(ValueError):
            driver.read_design({**design, **edit})
    with pytest.raises(ValueError):
        driver.read_design({k: v for k, v in design.items() if k != "null"})
    changed = {**design, "null": {**NULL, "aucs": NULL["aucs"][:-1]}}
    assert driver.read_design(changed)[3] == NULL["aucs"][:-1]
    assert tree.design_digest(changed) != tree.design_digest(design)


def test_the_plan_states_the_reading_it_was_written_under() -> None:
    design = _design()
    assert design["rules"] == {
        "primary": "six_of_eight",
        "alpha": 0.05,
        "overlapping": list(INSIDE),
        "primary_need": 6,
        "majority_need": 7,
        "small": list(driver.SMALL),
    }
    assert design["criteria"] == {
        "power_target": 0.80,
        "fragile_target": 0.90,
        "level_check_p": 0.001,
    }
    assert design["effect_threshold"] == tree.EFFECT_THRESHOLD and design["seed"] == driver.SEED


def test_a_run_s_own_declarations_are_part_of_its_plan_and_cannot_overwrite_it() -> None:
    """A second run reads through this driver's steps under its own specification. What it
    declares is in its plan, so a plan read under other declarations is refused; a declaration
    under a key the plan already holds, the seed say, is refused when the plan is written."""
    declaring = replace(driver.FIRST, declared={"kept_target": 0.85})
    design = driver.design_record(
        PROFILES, SMALL_SET, replicates=SOME, calendar_sha256=None, null=NULL, spec=declaring
    )
    assert design == {**_design(), "kept_target": 0.85}
    assert driver.read_design(design, spec=declaring)[2] == SOME
    with pytest.raises(ValueError):
        driver.read_design(design)
    with pytest.raises(ValueError):
        driver.read_design({**design, "kept_target": 0.5}, spec=declaring)
    with pytest.raises(ValueError):
        driver.design_record(
            PROFILES,
            SMALL_SET,
            replicates=SOME,
            calendar_sha256=None,
            null=NULL,
            spec=replace(driver.FIRST, declared={"seed": 7}),
        )


def _tree_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, missing: int | None = None
) -> Any:
    """A tree run of three replicates a cell at the small geometry, with made-up rows."""

    def fake(cell: int, replicate: int, **_: Any) -> dict[str, Any]:
        row = _hand(a_p=0.30 if cell == 0 else 0.001, replicate=replicate)
        if cell == 0 and replicate != missing:
            row.update(test_c_auc=0.50 + 0.01 * replicate, test_c_reason="null_cell")
        return row

    monkeypatch.setattr(tree, "run_replicate", fake)
    design = tree.design_record(PROFILES, SMALL_SET, n_replicates=3, calendar_sha256=None)
    records = tmp_path / "tree_records"
    records.mkdir()
    for task in tree.tasks(3):
        record = tree.run_task(task, design, git_head="7ree")
        (records / f"{task.name}.json").write_text(json.dumps(record), encoding="utf-8")
    return design, records


def test_the_null_aucs_are_the_tree_run_s_null_cell_in_replicate_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tree_design, records = _tree_run(tmp_path, monkeypatch)
    pool = driver.null_pool(tree_design, records, profiles=PROFILES, geometry=SMALL_SET)
    assert pool == {
        "aucs": [0.50 + 0.01 * replicate for replicate in range(3)],
        "design_sha256": tree.design_digest(tree_design),
        "commit": "7ree",
    }


def test_a_tree_run_at_another_geometry_or_on_other_events_gives_no_null(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tree_design, records = _tree_run(tmp_path, monkeypatch)
    with pytest.raises(ValueError):
        driver.null_pool(
            tree_design, records, profiles=PROFILES, geometry=replace(SMALL_SET, n_eggs=30)
        )
    with pytest.raises(ValueError):
        driver.null_pool(tree_design, records, profiles=PROFILES[::-1], geometry=SMALL_SET)
    (records / "null_r0000.json").unlink()
    with pytest.raises(ValueError):
        driver.null_pool(tree_design, records, profiles=PROFILES, geometry=SMALL_SET)


def test_a_null_cell_without_an_auc_on_every_replicate_gives_no_null(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tree_design, records = _tree_run(tmp_path, monkeypatch, missing=1)
    with pytest.raises(ValueError):
        driver.null_pool(tree_design, records, profiles=PROFILES, geometry=SMALL_SET)


# --- a block -------------------------------------------------------------------------------------


def test_a_block_runs_the_tree_replicate_under_this_run_s_seed_and_cells(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[int, int, dict[str, Any]]] = []

    def spy(cell: int, replicate: int, **kwargs: Any) -> dict[str, Any]:
        calls.append((cell, replicate, kwargs))
        return _hand(replicate=replicate)

    monkeypatch.setattr(tree, "run_replicate", spy)
    design = _design()
    record = driver.run_task(tree.TreeTask("edge_3", 5, 3), design, git_head="abc")
    assert [(cell, replicate) for cell, replicate, _ in calls] == [(3, 5), (3, 6), (3, 7)]
    for _, _, kwargs in calls:
        assert kwargs == {
            "profiles": PROFILES,
            "geometry": SMALL_SET,
            "seed": driver.SEED,
            "cells": driver.CELLS,
            "unconditional_c": False,
        }
    assert record["task"] == {"cell": "edge_3", "first": 5, "count": 3}
    assert record["design_sha256"] == tree.design_digest(design)
    assert record["provenance"]["git_head"] == "abc"
    assert [row["replicate"] for row in record["replicates"]] == [5, 6, 7]


# --- the criteria --------------------------------------------------------------------------------


def _summaries(
    *, positive: tuple[int, int], fragile: dict[str, tuple[int, int]]
) -> dict[str, dict[str, Any]]:
    """Cell summaries holding only what the criteria read: ``(count, of)`` by hand."""

    def cell(pos: tuple[int, int], frag: tuple[int, int]) -> dict[str, Any]:
        return {
            "positive": tree._rate(*pos),
            "test_d": {"robust_given_rejection": tree._rate(frag[1] - frag[0], frag[1])},
        }

    return {
        "null": cell((0, 40), (2, 2)),
        "window_1": cell(positive, (0, positive[1])),
        "edge_1": cell((0, 20), fragile["edge_1"]),
        "edge_3": cell((0, 20), fragile["edge_3"]),
    }


def test_the_candidate_is_confirmed_at_its_targets_and_not_a_replicate_short() -> None:
    """0.80 of 400 is 320 and 0.90 of 200 is 180, by hand: at them it is confirmed, and one short
    on the power, or on either edge cell, it is not."""
    at = {"edge_1": (180, 200), "edge_3": (180, 200)}
    read = driver.criteria(_summaries(positive=(320, 400), fragile=at))
    assert read["power"]["met"] is True and read["confirmed"] is True
    assert read["power"]["positive"] == tree._rate(320, 400)
    assert read["artefact"]["edge_1"]["fragile_given_rejection"] == {
        "count": 180,
        "n": 200,
        "rate": 0.9,
        "wilson": list(wilson_ci(180, 200)),
    }
    short = driver.criteria(_summaries(positive=(319, 400), fragile=at))
    assert short["power"]["met"] is False and short["confirmed"] is False
    for cell in ("edge_1", "edge_3"):
        fragile = {**at, cell: (179, 200)}
        leaky = driver.criteria(_summaries(positive=(320, 400), fragile=fragile))
        assert leaky["power"]["met"] is True
        assert leaky["artefact"][cell]["met"] is False and leaky["confirmed"] is False


def test_an_edge_cell_test_a_never_rejected_in_does_not_meet_its_criterion() -> None:
    read = driver.criteria(
        _summaries(positive=(400, 400), fragile={"edge_1": (0, 0), "edge_3": (200, 200)})
    )
    assert read["artefact"]["edge_1"]["met"] is False and read["confirmed"] is False


def test_the_null_cell_is_reported_and_decides_nothing() -> None:
    cells = _summaries(positive=(400, 400), fragile={"edge_1": (200, 200), "edge_3": (200, 200)})
    cells["null"] = {
        "positive": tree._rate(40, 40),
        "test_d": {"robust_given_rejection": tree._rate(40, 40)},
    }
    read = driver.criteria(cells)
    assert read["null"]["robust_given_rejection"]["rate"] == 1.0
    assert read["confirmed"] is True


# --- the records ---------------------------------------------------------------------------------


def _replicate(null_rejections: int = 2) -> Any:
    """A made-up replicate by cell.

    ``window_1``: 17 of 20 keep every window, and 3 lose three overlapping ones. An edge cell: 19
    of 20 lose three overlapping windows. ``null``: its first ``null_rejections`` reject, and
    lose three.
    """
    three = INSIDE[:3]

    def fake(cell: int, replicate: int, **_: Any) -> dict[str, Any]:
        name = driver.CELLS[cell][0]
        if name == "null":
            if replicate < null_rejections:
                return _hand(lost=three, replicate=replicate)
            return _hand(a_p=0.30, replicate=replicate)
        if name == "window_1":
            return _hand(lost=three if replicate < 3 else (), replicate=replicate)
        return _hand(lost=() if replicate == 0 else three, replicate=replicate)

    return fake


def _write_records(tmp_path: Path, design: dict[str, Any], *, commit: str = "c0ffee") -> Path:
    records = tmp_path / "records"
    records.mkdir(parents=True)
    _, _, replicates, _ = driver.read_design(design)
    for task in driver.tasks(replicates):
        record = driver.run_task(task, design, git_head=commit)
        (records / f"{task.name}.json").write_text(json.dumps(record), encoding="utf-8")
    return records


def test_the_records_compose_into_the_reading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Shares by hand from ``_replicate``: 17 of 20 positive at ``window_1``, 19 of 20 rejections
    fragile in each edge cell, 2 of the null's 40 rejecting and neither robust."""
    monkeypatch.setattr(tree, "run_replicate", _replicate())
    design = _design()
    doc = driver.compose(_write_records(tmp_path, design), design)
    assert doc["commit"] == "c0ffee" and doc["primary"] == "six_of_eight"
    assert doc["design_sha256"] == tree.design_digest(design)
    assert doc["null_auc_count"] == 200 and doc["replicates"] == SOME
    read = doc["criteria"]
    assert read["power"]["positive"]["count"] == 17 and read["power"]["met"] is True
    for cell in ("edge_1", "edge_3"):
        assert read["artefact"][cell]["fragile_given_rejection"]["count"] == 19
        assert read["artefact"][cell]["met"] is True
    assert read["null"]["robust_given_rejection"] == tree._rate(0, 2)
    assert read["null"]["positive"]["count"] == 0
    assert read["confirmed"] is True
    assert doc["cells"]["window_1"]["verdicts"]["fragile_signal"]["count"] == 3
    assert doc["cells"]["null"]["test_a"]["rejects_at_alpha"]["count"] == 2


def test_the_comparisons_read_the_same_rows_their_own_way(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Three of the overlapping windows lost, two of them the shifts of one minute: seven of
    thirteen still holds, the four smallest do not, and §6.4 does not."""
    monkeypatch.setattr(tree, "run_replicate", _replicate())
    design = _design()
    doc = driver.compose(_write_records(tmp_path, design), design)
    assert set(doc["comparisons"]) == {"seven_of_thirteen", "four_small", "registered"}
    assert set(INSIDE[:3]) & set(driver.SMALL) == {"start-60s", "start+60s"}
    edge = {rule: by_cell["edge_1"] for rule, by_cell in doc["comparisons"].items()}
    assert edge["seven_of_thirteen"]["robust_given_rejection"]["count"] == 20
    assert edge["four_small"]["robust_given_rejection"]["count"] == 1
    assert edge["registered"]["fragile_given_rejection"]["count"] == 19
    assert doc["comparisons"]["seven_of_thirteen"]["window_1"]["positive"]["count"] == 20


def test_every_cell_is_read_against_the_whole_null_it_carries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The null AUCs are another run's, so no replicate of this one is among them to leave out:
    the null cell is read as every other cell is, under each of the four readings."""
    monkeypatch.setattr(tree, "run_replicate", _replicate())
    design = _design()
    records = _write_records(tmp_path, design)
    real = tree.cell_summary
    calls: list[tuple[int, list[float], dict[str, Any]]] = []

    def spy(rows: Any, null_aucs: Any, **kwargs: Any) -> Any:
        calls.append((len(rows), list(null_aucs), kwargs))
        return real(rows, null_aucs, **kwargs)

    monkeypatch.setattr(tree, "cell_summary", spy)
    driver.compose(records, design)
    readings = driver.rules(SMALL_SET)
    assert len(calls) == len(readings) * len(driver.CELLS) == 16
    assert all(kwargs["null_cell"] is False for _, _, kwargs in calls)
    assert all(aucs == NULL["aucs"] for _, aucs, _ in calls)
    assert [n for n, _, _ in calls] == [40, 20, 20, 20] * 4
    names = [kwargs["robust"].__name__ for _, _, kwargs in calls]
    assert names == [fn.__name__ for fn in readings.values() for _ in driver.CELLS]


def test_a_run_short_of_its_power_is_composed_and_not_confirmed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def weak(cell: int, replicate: int, **kwargs: Any) -> dict[str, Any]:
        if driver.CELLS[cell][0] == "window_1":
            return _hand(lost=INSIDE[:3] if replicate < 5 else (), replicate=replicate)
        row: dict[str, Any] = _replicate()(cell, replicate, **kwargs)
        return row

    monkeypatch.setattr(tree, "run_replicate", weak)
    design = _design()
    doc = driver.compose(_write_records(tmp_path, design), design)
    assert doc["criteria"]["power"]["positive"]["count"] == 15
    assert doc["criteria"]["power"]["met"] is False and doc["criteria"]["confirmed"] is False


def _upper_tail(k: int, n: int, p: float = 0.05) -> float:
    return sum(math.comb(n, j) * p**j * (1 - p) ** (n - j) for j in range(k, n + 1))


def test_a_null_cell_off_its_level_is_refused_and_one_a_95_percent_interval_would_fail_is_not(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Oracle: the binomial tail, summed from its terms. Of 40 at 0.05, seven or more has
    probability 0.0034 and eight or more 0.0007: either side of 0.001. No count below the mean
    is as improbable as either, so the two-sided p is the tail. Seven is refused by the Wilson
    interval the tree run used, [0.087, 0.320], and is not refused here."""
    assert _upper_tail(7, 40) > driver.LEVEL_CHECK_P > _upper_tail(8, 40)
    assert 0.95**40 > math.comb(40, 7) * 0.05**7 * 0.95**33
    assert wilson_ci(7, 40)[0] > 0.05
    design = _design()
    monkeypatch.setattr(tree, "run_replicate", _replicate(null_rejections=7))
    doc = driver.compose(_write_records(tmp_path / "seven", design), design)
    assert doc["null_level_binomial_p"] == pytest.approx(_upper_tail(7, 40), rel=1e-9)
    monkeypatch.setattr(tree, "run_replicate", _replicate(null_rejections=8))
    with pytest.raises(ValueError):
        driver.compose(_write_records(tmp_path / "eight", design), design)


def test_incomplete_or_foreign_records_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tree, "run_replicate", _replicate())
    design = _design()
    records = _write_records(tmp_path, design)
    driver.compose(records, design)
    other = _design({**SOME, "edge_3": 25})
    with pytest.raises(ValueError):
        driver.compose(records, other)  # another design: a task without a record
    first = records / "window_1_r0000.json"
    original = first.read_text(encoding="utf-8")
    doc = json.loads(original)
    first.write_text(
        json.dumps({**doc, "provenance": {**doc["provenance"], "git_head": "other"}}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        driver.compose(records, design)  # two commits
    first.write_text(original, encoding="utf-8")
    (records / "window_1_r0000.json").unlink()
    with pytest.raises(ValueError):
        driver.compose(records, design)


def test_a_candidate_that_is_not_one_of_the_readings_is_refused_at_compose(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A run names its candidate among the four readings. One it misnames has no summaries to
    hold to its criteria, and the records are refused rather than read under some other."""
    monkeypatch.setattr(tree, "run_replicate", _replicate())
    misnamed = replace(driver.FIRST, primary="five_of_eight")
    design = driver.design_record(
        PROFILES, SMALL_SET, replicates=SOME, calendar_sha256=None, null=NULL, spec=misnamed
    )
    records = tmp_path / "records"
    records.mkdir()
    for task in driver.tasks(SOME, spec=misnamed):
        record = driver.run_task(task, design, git_head="c0ffee", spec=misnamed)
        (records / f"{task.name}.json").write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError):
        driver.compose(records, design, spec=misnamed)
    named = replace(driver.FIRST, primary="four_small")
    renamed = {**design, "rules": {**design["rules"], "primary": "four_small"}}
    for path in records.iterdir():
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc["design_sha256"] = tree.design_digest(renamed)
        path.write_text(json.dumps(doc), encoding="utf-8")
    assert driver.compose(records, renamed, spec=named)["primary"] == "four_small"


# --- the steps -----------------------------------------------------------------------------------


def _main(monkeypatch: pytest.MonkeyPatch, *argv: str) -> int:
    monkeypatch.setattr(sys, "argv", ["study1_test_d_rule.py", *argv])
    code: int = driver.main()
    return code


def _plan(tmp_path: Path, replicates: dict[str, int] | None = None) -> Path:
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(_design(replicates)), encoding="utf-8")
    return plan


def test_the_count_step_prints_the_plan_s_tasks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """40, 20, 20 and 20 replicates in blocks of five: 8 + 4 + 4 + 4 tasks."""
    assert _main(monkeypatch, "count", "--plan", str(_plan(tmp_path))) == 0
    assert capsys.readouterr().out.split() == ["20"]


def test_the_task_step_checks_both_drivers_writes_once_and_refuses_an_index_off_the_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The replicate is the tree measurement's, so its file is checked beside this driver's, at
    the start and at the end, and a task whose two files name two commits writes nothing."""
    plan = _plan(tmp_path)
    started: list[str] = []
    ended: list[str] = []

    def start(path: Path) -> str:
        started.append(path.name)
        return "c0ffee"

    monkeypatch.setattr(tree, "run_replicate", _replicate())
    monkeypatch.setattr(driver, "start_state", start)
    monkeypatch.setattr(driver, "unmoved", lambda _commit, path: ended.append(path.name))
    out = tmp_path / "records"
    args = ("task", "--plan", str(plan), "--out", str(out))
    assert _main(monkeypatch, *args, "--index", "0") == 0
    both = ["study1_test_d_rule.py", "study1_tree_power.py"]
    assert sorted(started) == both and sorted(ended) == both
    written = json.loads((out / "window_1_r0000.json").read_text(encoding="utf-8"))
    assert written["provenance"]["git_head"] == "c0ffee"
    assert _main(monkeypatch, *args, "--index", "0") == 0
    assert "already recorded" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        _main(monkeypatch, *args, "--index", "20")

    monkeypatch.setattr(driver, "start_state", lambda path: path.name)  # two files, two commits
    with pytest.raises(SystemExit):
        _main(monkeypatch, *args, "--index", "1")
    assert sorted(p.name for p in out.iterdir()) == ["window_1_r0000.json"]


def test_a_task_whose_code_moved_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def moved(_commit: str, _driver: Path) -> None:
        raise RuntimeError("the code moved")

    monkeypatch.setattr(tree, "run_replicate", _replicate())
    monkeypatch.setattr(driver, "start_state", lambda _driver: "c0ffee")
    monkeypatch.setattr(driver, "unmoved", moved)
    out = tmp_path / "records"
    with pytest.raises(SystemExit):
        _main(
            monkeypatch, "task", "--plan", str(_plan(tmp_path)), "--out", str(out), "--index", "0"
        )
    assert not out.exists()


def test_the_compose_step_writes_the_result_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(tree, "run_replicate", _replicate())
    plan = _plan(tmp_path)
    records = _write_records(tmp_path, json.loads(plan.read_text(encoding="utf-8")))
    out = tmp_path / "rule.json"
    args = ("compose", "--plan", str(plan), "--records", str(records), "--out", str(out))
    assert _main(monkeypatch, *args) == 0
    assert "the candidate is confirmed" in capsys.readouterr().out
    assert json.loads(out.read_text(encoding="utf-8"))["criteria"]["confirmed"] is True
    with pytest.raises(SystemExit):
        _main(monkeypatch, *args)


def test_a_world_the_replicate_cannot_be_drawn_under_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A later run hands a cell's world to the tree replicate through this step: an egg count,
    a share of missing seconds, a count of leading Test C runs. A key that is none of those
    would be dropped without a word, so it is refused before any replicate."""
    ran: list[int] = []
    monkeypatch.setattr(tree, "run_replicate", lambda cell, replicate, **_: ran.append(cell))
    odd = replace(driver.FIRST, worlds={"edge_3": {"missing": 0.08, "gravity": 2}})
    with pytest.raises(ValueError):
        driver.run_task(tree.TreeTask("edge_3", 0, 1), _design(), git_head="abc", spec=odd)
    assert ran == []


def test_a_run_with_a_composer_of_its_own_is_composed_by_it_and_says_its_own_headline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A run that draws lines of its own composes its records itself. The step writes what its
    composer returns and prints the composer's headline, not this file's verdict on a candidate."""
    seen: list[tuple[Path, str]] = []

    def composer(records: Path, design: Any, spec: Any) -> dict[str, Any]:
        seen.append((records, spec.driver))
        return {
            "commit": "c0ffee",
            "criteria": {"confirmed": False},
            "headline": "three of the four lines held",
        }

    own = replace(driver.FIRST, composer=composer)
    plan = _plan(tmp_path)
    out = tmp_path / "own.json"
    monkeypatch.setattr(
        sys,
        "argv",
        ["own.py", "compose", "--plan", str(plan), "--records", str(tmp_path), "--out", str(out)],
    )
    assert driver.main(own) == 0
    printed = capsys.readouterr().out
    assert "three of the four lines held" in printed and "the candidate is" not in printed
    assert seen == [(tmp_path, "study1_test_d_rule")]
    assert json.loads(out.read_text(encoding="utf-8"))["headline"] == "three of the four lines held"


def test_the_steps_refuse_a_foreign_plan(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    foreign = tmp_path / "foreign.json"
    foreign.write_text(json.dumps({**_design(), "alpha": 0.10}), encoding="utf-8")
    for step in (("count",), ("task", "--out", str(tmp_path), "--index", "0")):
        with pytest.raises(SystemExit):
            _main(monkeypatch, step[0], "--plan", str(foreign), *step[1:])


def _registered_tree_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, geometry: Any
) -> tuple[Any, tuple[str, ...]]:
    """A tree run on the plan's own 467 events, with made-up rows, and the plan step's arguments
    for it. The calendar the step loads is the one the events were drawn from.

    467 is §6.8.7's M since the owner's decision of 2026-12-08 (item 20 (a)), which the tree's
    registered geometry inherits; the real calendar holds 465, so a real plan step is refused until
    the owner decides the period geometry (465 here until then)."""
    events = tree.event_profiles(_calendar(467), tree.REGISTERED)

    def fake(cell: int, replicate: int, **_: Any) -> dict[str, Any]:
        row = _hand(a_p=0.30 if cell == 0 else 0.001, replicate=replicate)
        if cell == 0:
            row.update(test_c_auc=0.61, test_c_reason="null_cell")
        return row

    monkeypatch.setattr(tree, "run_replicate", fake)
    tree_design = tree.design_record(events, geometry, n_replicates=1, calendar_sha256=None)
    records = tmp_path / "tree_records"
    records.mkdir()
    for task in tree.tasks(1):
        record = tree.run_task(task, tree_design, git_head="7ree")
        (records / f"{task.name}.json").write_text(json.dumps(record), encoding="utf-8")
    tree_plan = tmp_path / "tree_plan.json"
    tree_plan.write_text(json.dumps(tree_design), encoding="utf-8")
    monkeypatch.setattr(driver, "load_main_set_calendar", lambda _path: _calendar(467))
    calendar = tmp_path / "calendar.json"
    calendar.write_text("{}", encoding="utf-8")
    args = (
        "plan",
        "--calendar",
        str(calendar),
        "--tree-plan",
        str(tree_plan),
        "--tree-records",
        str(records),
    )
    return tree_design, args


def test_the_plan_step_writes_the_full_table_and_carries_the_tree_run_s_null(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Through the step itself: a tree run on the plan's own events and geometry gives the plan
    its null AUCs; the full table is 960 tasks and a pilot of two is four."""
    tree_design, args = _registered_tree_run(tmp_path, monkeypatch, tree.REGISTERED)
    assert _main(monkeypatch, *args, "--out", str(tmp_path / "plan.json")) == 0
    assert capsys.readouterr().out.startswith("960 tasks, 4800 replicates, 1 null AUCs")
    design = json.loads((tmp_path / "plan.json").read_text(encoding="utf-8"))
    profiles, geometry, replicates, aucs = driver.read_design(design)
    events = tree.event_profiles(_calendar(467), tree.REGISTERED)
    assert (profiles, geometry, aucs) == (events, tree.REGISTERED, [0.61])
    assert replicates == dict(driver.REPLICATES)
    assert design["null"]["design_sha256"] == tree.design_digest(tree_design)
    assert design["null"]["commit"] == "7ree"
    assert _main(monkeypatch, *args, "--out", str(tmp_path / "pilot.json"), "--pilot", "2") == 0
    assert capsys.readouterr().out.startswith("4 tasks, 8 replicates")


def test_the_plan_step_refuses_a_tree_run_on_its_events_at_another_geometry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same 467 events against three baselines an event, not ten: its null AUCs are another
    geometry's, and the plan is written at the registered one whatever the tree run used."""
    other = replace(tree.REGISTERED, n_baseline_per_event=3)
    _, args = _registered_tree_run(tmp_path, monkeypatch, other)
    with pytest.raises(SystemExit):
        _main(monkeypatch, *args, "--out", str(tmp_path / "plan.json"))
    assert not (tmp_path / "plan.json").exists()


def test_the_plan_step_refuses_an_existing_output_and_a_tree_run_that_is_not_this_run_s(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A tree run at the small geometry is not the registered one the plan is written at."""
    tree_design, records = _tree_run(tmp_path, monkeypatch)
    tree_plan = tmp_path / "tree_plan.json"
    tree_plan.write_text(json.dumps(tree_design), encoding="utf-8")
    monkeypatch.setattr(driver, "load_main_set_calendar", lambda _path: _calendar(467))
    calendar = tmp_path / "calendar.json"
    calendar.write_text("{}", encoding="utf-8")
    args = (
        "plan",
        "--calendar",
        str(calendar),
        "--tree-plan",
        str(tree_plan),
        "--tree-records",
        str(records),
    )
    out = tmp_path / "plan.json"
    with pytest.raises(SystemExit):
        _main(monkeypatch, *args, "--out", str(out))
    assert not out.exists()
    taken = tmp_path / "taken.json"
    taken.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit):
        _main(monkeypatch, *args, "--out", str(taken))
    with pytest.raises(SystemExit):
        _main(monkeypatch, *args, "--out", str(out), "--pilot", "0")
    assert taken.read_text(encoding="utf-8") == "{}"
