"""The four-smallest reading's confirmation driver: its cells, criteria, plan, records and steps.

The readings, the plan's machinery and the steps are the first run's driver's, tested in
``test_test_d_rule_driver.py``. What is tested here is this run's own: what it draws, what it
holds the candidate to, and that every step it borrows runs under this run's seed, cells and
candidate and not the first run's.

Oracles, by part:

- **The cells**: the tree driver's own correlation profile, and totals and seconds by hand.
- **The task table**: counts by hand.
- **The criteria**: shares built by hand on either side of each target.
- **The records and steps**: rows built by hand that the two candidates read differently, so a
  step that read them under the first run's candidate gives another count.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pandas as pd
import pytest

from gcpsig.anomaly.enrichment import EventWindow

_ROOT = Path(__file__).parents[3]
_PATH = _ROOT / "scripts" / "study1_test_d_small.py"
_MODULES = ("study1_test_d_small", "study1_test_d_rule", "study1_tree_power")


def _load() -> ModuleType:
    """Load the driver with the two it imports loaded fresh, so the three are one set."""
    for name in _MODULES:
        sys.modules.pop(name, None)
    spec = importlib.util.spec_from_file_location(_MODULES[0], _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[_MODULES[0]] = module
    spec.loader.exec_module(module)
    return module


driver = _load()
rule = driver.rule
tree = driver.tree

SMALL_SET = tree.Geometry(m_events=12, n_baseline_per_event=3, n_eggs=12, T_seconds=900, B=300)
T0 = pd.Timestamp("2003-06-01T12:00:00", tz="UTC")
LABELS = tree.test_d.PERTURBATION_LABELS
BIG = 10 * tree.EFFECT_THRESHOLD
NULL = {"aucs": [0.40 + 0.001 * i for i in range(200)], "design_sha256": "t" * 64, "commit": "abc"}
SOME = {name: 40 if name == "null" else 20 for name, _, _ in driver.CELLS}
#: Three overlapping windows that are not among the four smallest: the first run's candidate
#: counts five of eight without them and calls the row fragile, and this run's calls it robust.
NOT_SMALL = ("start-300s", "start+300s", "duration*0.5")
#: One of the four smallest: this run's candidate calls the row fragile, and the first run's
#: counts seven of eight and calls it robust.
ONE_SMALL = ("start+60s",)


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


def _hand(*, a_p: float = 0.001, lost: tuple[str, ...] = (), replicate: int = 0) -> dict[str, Any]:
    """One replicate's row, by hand: everything clean, and the ``lost`` windows at p = 0.30."""
    rejects = a_p < tree.ALPHA
    perturbed = None
    if rejects:
        perturbed = {label: [0.30 if label in lost else 0.001, BIG] for label in LABELS}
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


# --- the design ----------------------------------------------------------------------------------


def test_the_three_drivers_are_one_set() -> None:
    """The steps are the first run's and the replicate the tree run's: one module object each."""
    assert driver.tree is driver.rule.tree


def test_the_design_is_the_one_fixed_on_2026_11_17() -> None:
    """The owner's request of 2026-11-17: the four-smallest reading on fresh replicates with
    spread shapes, the trailing edge and wider edges."""
    assert driver.CELLS == (
        ("null", "null", 0.0),
        ("window_1", "window", 1.0),
        ("span_1", "span", 1.0),
        ("event_4", "event", 4.0),
        ("edge_3", "edge", 3.0),
        ("trail_3", "trail", 3.0),
        ("lead120_3", "lead_120", 3.0),
        ("lead180_3", "lead_180", 3.0),
        ("lead300_3", "lead_300", 3.0),
        ("lead300_1", "lead_300", 1.0),
    )
    assert dict(driver.REPLICATES) == {
        "null": 2_000,
        "window_1": 800,
        "span_1": 800,
        "event_4": 400,
        "edge_3": 200,
        "trail_3": 200,
        "lead120_3": 200,
        "lead180_3": 200,
        "lead300_3": 200,
        "lead300_1": 200,
    }
    assert driver.PRIMARY == "four_small" and driver.PRIMARY in rule.rules(tree.REGISTERED)
    assert (rule.POWER_TARGET, driver.KEPT_TARGET, rule.FRAGILE_TARGET) == (0.80, 0.85, 0.90)
    assert driver.SEED == 2026111701
    assert len({driver.SEED, rule.SEED, tree.SEED}) == 3


def test_every_cell_is_read_by_exactly_one_part_of_the_reading() -> None:
    """A cell in no part would be drawn and never read; one in two would be read twice."""
    parts = (*driver.POWER, *driver.KEPT, *driver.ARTEFACT, *driver.REPORTED)
    assert sorted(parts) == sorted(name for name, _, _ in driver.CELLS)
    assert driver.REPORTED[0] == driver.CELLS[0][0] == "null"


def test_the_cells_hold_the_totals_and_the_seconds_the_docstring_gives() -> None:
    """Oracle: the tree driver's own profile, and by hand. The analysed window is seconds 1,800
    to 2,699 of the span. The edges hold three times the window cell's total, and the claimed
    five-minute edge once it; the sustained cell holds the window's level on all 4,500 s."""
    profile = PROFILES[0]
    rho = {
        name: tree.rho_profile(shape, multiple, profile, tree.REGISTERED)
        for name, shape, multiple in driver.CELLS
    }
    total = rho["window_1"].sum()
    assert rho["null"].sum() == 0.0
    assert rho["span_1"].sum() == pytest.approx(5 * total, rel=1e-12)
    assert rho["span_1"].min() == pytest.approx(rho["window_1"].max(), rel=1e-12)
    assert rho["event_4"].any()
    where = {
        "edge_3": (1_800, 1_860),
        "trail_3": (2_640, 2_700),
        "lead120_3": (1_800, 1_920),
        "lead180_3": (1_800, 1_980),
        "lead300_3": (1_800, 2_100),
        "lead300_1": (1_800, 2_100),
    }
    for name, (first, end) in where.items():
        multiple = 1 if name == "lead300_1" else 3
        assert rho[name].sum() == pytest.approx(multiple * total, rel=1e-12)
        assert rho[name][first:end].all()
        assert not rho[name][:first].any() and not rho[name][end:].any()


def test_the_task_table_is_eight_equal_parts_with_the_long_tasks_first() -> None:
    """By hand, in blocks of five: 160 + 160 + 80 + 6 × 40 = 640 effect blocks and 400 null. An
    eighth of each is 20 + 20 + 10 + 6 × 5 = 80, then 50 null: 130 tasks a part, 1,040 in all,
    so the job file's eight equal packs are the eight parts."""
    table = rule.tasks(spec=driver.SPEC)
    assert len({t.name for t in table}) == len(table) == 1_040
    assert sum(t.count for t in table) == 5_200
    for name, n in driver.REPLICATES.items():
        covered = sorted(
            r for t in table if t.cell == name for r in range(t.first, t.first + t.count)
        )
        assert covered == list(range(n))
    effect = (
        ["window_1"] * 20
        + ["span_1"] * 20
        + ["event_4"] * 10
        + [
            name
            for name in ("edge_3", "trail_3", "lead120_3", "lead180_3", "lead300_3")
            for _ in range(5)
        ]
        + ["lead300_1"] * 5
    )
    for part in range(8):
        cells = [t.cell for t in table[130 * part : 130 * (part + 1)]]
        assert cells[:80] == effect
        assert cells[80:] == ["null"] * 50


# --- the plan ------------------------------------------------------------------------------------


def _design(replicates: dict[str, int] | None = None) -> dict[str, Any]:
    design: dict[str, Any] = rule.design_record(
        PROFILES,
        SMALL_SET,
        replicates=replicates or SOME,
        calendar_sha256=None,
        null=NULL,
        spec=driver.SPEC,
    )
    return design


def test_the_plan_states_this_run_and_its_reading() -> None:
    design = _design()
    assert design["driver"] == "study1_test_d_small" and design["seed"] == 2026111701
    assert design["cells"] == [list(cell) for cell in driver.CELLS]
    assert design["quarters"] == 8 and design["rules"]["primary"] == "four_small"
    assert design["power_cells"] == ["window_1", "span_1"]
    assert design["kept_cells"] == ["event_4"] and design["kept_target"] == 0.85
    assert design["artefact_cells"] == ["edge_3", "trail_3"]
    assert design["reported_cells"] == ["null", "lead120_3", "lead180_3", "lead300_3", "lead300_1"]
    assert design["edges"] == {
        "edge": ["first", 60],
        "trail": ["last", 60],
        "lead_120": ["first", 120],
        "lead_180": ["first", 180],
        "lead_300": ["first", 300],
    }


def test_a_plan_reads_back_under_this_run_and_under_no_other() -> None:
    """A plan whose stated reading was edited is refused, and so is the first run's plan here and
    this run's plan there: neither run's records can be read under the other's criteria."""
    design = _design()
    profiles, geometry, replicates, aucs = rule.read_design(
        json.loads(json.dumps(design)), spec=driver.SPEC
    )
    assert (profiles, geometry, replicates, aucs) == (PROFILES, SMALL_SET, SOME, NULL["aucs"])
    edits: list[dict[str, Any]] = [
        {"seed": rule.SEED},
        {"kept_target": 0.5},
        {"power_cells": ["window_1"]},
        {"artefact_cells": ["edge_3"]},
        {"reported_cells": []},
        {"edges": {**design["edges"], "trail": ["first", 60]}},
        {"rules": {**design["rules"], "primary": "six_of_eight"}},
        {"quarters": 4},
    ]
    for edit in edits:
        with pytest.raises(ValueError):
            rule.read_design({**design, **edit}, spec=driver.SPEC)
    with pytest.raises(ValueError):
        rule.read_design(design)
    first = rule.design_record(
        PROFILES,
        SMALL_SET,
        replicates={"null": 40, "window_1": 20, "edge_1": 20, "edge_3": 20},
        calendar_sha256=None,
        null=NULL,
    )
    assert rule.read_design(first)[2]["edge_1"] == 20
    with pytest.raises(ValueError):
        rule.read_design(first, spec=driver.SPEC)


# --- a block -------------------------------------------------------------------------------------


def test_a_block_runs_under_this_run_s_seed_and_cells(monkeypatch: pytest.MonkeyPatch) -> None:
    """``trail_3`` is the sixth cell here. Under the first run's cells it does not exist, and
    under its seed the replicates would be that run's draws again."""
    calls: list[tuple[int, int, dict[str, Any]]] = []

    def spy(cell: int, replicate: int, **kwargs: Any) -> dict[str, Any]:
        calls.append((cell, replicate, kwargs))
        return _hand(replicate=replicate)

    monkeypatch.setattr(tree, "run_replicate", spy)
    design = _design()
    record = rule.run_task(tree.TreeTask("trail_3", 5, 2), design, git_head="abc", spec=driver.SPEC)
    assert [(cell, replicate) for cell, replicate, _ in calls] == [(5, 5), (5, 6)]
    for _, _, kwargs in calls:
        assert kwargs == {
            "profiles": PROFILES,
            "geometry": SMALL_SET,
            "seed": 2026111701,
            "cells": driver.CELLS,
            "unconditional_c": False,
        }
    assert record["design_sha256"] == tree.design_digest(design)


# --- the criteria --------------------------------------------------------------------------------


def _summaries(**shares: tuple[int, int]) -> dict[str, dict[str, Any]]:
    """Cell summaries holding only what the criteria read. A power cell is given its positive
    verdicts ``(count, of)`` and every other cell its robust readings ``(count, of rejections)``;
    a cell not named sits well inside its criterion."""
    inside = {
        "window_1": (800, 800),
        "span_1": (800, 800),
        "event_4": (400, 400),
        "edge_3": (0, 200),
        "trail_3": (0, 200),
    }
    cells = {}
    for name, _, _ in driver.CELLS:
        count, of = shares.get(name, inside.get(name, (1, 10)))
        positive = (count, of) if name in driver.POWER else (0, 10)
        robust = (of, of) if name in driver.POWER else (count, of)
        cells[name] = {
            "positive": tree._rate(*positive),
            "test_d": {"robust_given_rejection": tree._rate(*robust)},
        }
    return cells


def test_the_candidate_is_confirmed_at_every_target_and_not_one_replicate_short_of_any() -> None:
    """By hand: 0.80 of 800 is 640 positive; 0.85 of 400 is 340 robust; 0.90 of 200 fragile is
    180, which leaves 20 robust. At all five it is confirmed, and one short on any one it is not."""
    at = {
        "window_1": (640, 800),
        "span_1": (640, 800),
        "event_4": (340, 400),
        "edge_3": (20, 200),
        "trail_3": (20, 200),
    }
    read = driver.criteria(_summaries(**at))
    assert read["confirmed"] is True
    assert read["power"]["span_1"] == {
        "positive": tree._rate(640, 800),
        "target": 0.80,
        "met": True,
    }
    assert read["kept"]["event_4"]["robust_given_rejection"] == tree._rate(340, 400)
    assert read["artefact"]["trail_3"]["fragile_given_rejection"] == tree._rate(180, 200)
    short = {
        "window_1": (639, 800),
        "span_1": (639, 800),
        "event_4": (339, 400),
        "edge_3": (21, 200),
        "trail_3": (21, 200),
    }
    part = {"window_1": "power", "span_1": "power", "event_4": "kept"}
    for name, share in short.items():
        missed = driver.criteria(_summaries(**{**at, name: share}))
        assert missed["confirmed"] is False
        for part_name in ("power", "kept", "artefact"):
            for cell, held in missed[part_name].items():
                assert held["met"] is (cell != name)
        assert name in missed[part.get(name, "artefact")]


def test_a_cell_test_a_never_rejected_in_does_not_meet_its_criterion() -> None:
    for name in ("event_4", "edge_3", "trail_3"):
        read = driver.criteria(_summaries(**{name: (0, 0)}))
        part = "kept" if name == "event_4" else "artefact"
        assert read[part][name]["met"] is False and read["confirmed"] is False


def test_the_null_and_the_wider_edges_are_reported_and_decide_nothing() -> None:
    """Every reported cell read robust on all its rejections, the worst it can do: confirmed
    still, and each share is in the reading as it was given."""
    everything = dict.fromkeys(driver.REPORTED, (10, 10))
    read = driver.criteria(_summaries(**everything))
    assert read["confirmed"] is True
    assert list(read["reported"]) == list(driver.REPORTED)
    for name in driver.REPORTED:
        assert read["reported"][name]["robust_given_rejection"] == tree._rate(10, 10)
        assert read["reported"][name]["positive"] == tree._rate(0, 10)


# --- the records ---------------------------------------------------------------------------------


def _replicate(null_rejections: int = 2) -> Any:
    """A made-up replicate by cell, built so the two candidates read it differently.

    An effect cell: 18 of 20 lose three windows that are not among the four smallest, and 2 lose
    one that is. An artefact or wider-edge cell: 19 of 20 lose one of the four smallest, and 1
    loses nothing. ``null``: its first ``null_rejections`` reject, and lose one of the four.
    """
    effects = (*driver.POWER, *driver.KEPT)

    def fake(cell: int, replicate: int, **_: Any) -> dict[str, Any]:
        name = driver.CELLS[cell][0]
        if name == "null":
            if replicate < null_rejections:
                return _hand(lost=ONE_SMALL, replicate=replicate)
            return _hand(a_p=0.30, replicate=replicate)
        if name in effects:
            return _hand(lost=ONE_SMALL if replicate < 2 else NOT_SMALL, replicate=replicate)
        return _hand(lost=() if replicate == 0 else ONE_SMALL, replicate=replicate)

    return fake


def _write_records(tmp_path: Path, design: dict[str, Any], *, commit: str = "c0ffee") -> Path:
    records = tmp_path / "records"
    records.mkdir(parents=True)
    _, _, replicates, _ = rule.read_design(design, spec=driver.SPEC)
    for task in rule.tasks(replicates, spec=driver.SPEC):
        record = rule.run_task(task, design, git_head=commit, spec=driver.SPEC)
        (records / f"{task.name}.json").write_text(json.dumps(record), encoding="utf-8")
    return records


def test_the_records_compose_under_the_four_smallest_and_the_first_candidate_is_a_comparison(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Shares by hand from ``_replicate``. Under the four smallest: 18 of 20 positive and robust
    in each effect cell, 19 of 20 rejections fragile in each artefact cell: confirmed. Under six
    of eight the same rows read the other way round: 2 of 20 robust in an effect cell and 20 of
    20 in an artefact cell, which is where that reading is found, among the comparisons."""
    monkeypatch.setattr(tree, "run_replicate", _replicate())
    design = _design()
    doc = rule.compose(_write_records(tmp_path, design), design, spec=driver.SPEC)
    assert doc["primary"] == "four_small" and doc["seed"] == 2026111701
    assert set(doc["cells"]) == {name for name, _, _ in driver.CELLS}
    assert set(doc["comparisons"]) == {"six_of_eight", "seven_of_thirteen", "registered"}
    read = doc["criteria"]
    for name in driver.POWER:
        assert read["power"][name]["positive"]["count"] == 18 and read["power"][name]["met"]
    assert read["kept"]["event_4"]["robust_given_rejection"] == tree._rate(18, 20)
    for name in driver.ARTEFACT:
        assert read["artefact"][name]["fragile_given_rejection"]["count"] == 19
    assert read["reported"]["null"]["robust_given_rejection"] == tree._rate(0, 2)
    assert read["reported"]["lead180_3"]["robust_given_rejection"] == tree._rate(1, 20)
    assert read["confirmed"] is True
    six = doc["comparisons"]["six_of_eight"]
    assert six["span_1"]["robust_given_rejection"]["count"] == 2
    assert six["trail_3"]["robust_given_rejection"]["count"] == 20
    # The cell summaries the result carries are the candidate's own, not the comparison's.
    assert doc["cells"]["span_1"]["test_d"]["robust_given_rejection"] == tree._rate(18, 20)
    assert doc["cells"]["trail_3"]["verdicts"]["fragile_signal"]["count"] == 19
    assert doc["cells"]["null"]["test_a"]["rejects_at_alpha"]["count"] == 2


def test_the_instrument_s_check_reads_this_run_s_null_cell(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Of 40 null replicates, 7 rejections have binomial p above 0.001 against 0.05 and 8 below
    (the first driver's tests sum the tail): the records are composed, then refused."""
    monkeypatch.setattr(tree, "run_replicate", _replicate(null_rejections=7))
    design = _design()
    doc = rule.compose(_write_records(tmp_path / "a", design), design, spec=driver.SPEC)
    assert doc["cells"]["null"]["test_a"]["rejects_at_alpha"]["count"] == 7
    monkeypatch.setattr(tree, "run_replicate", _replicate(null_rejections=8))
    with pytest.raises(ValueError):
        rule.compose(_write_records(tmp_path / "b", design), design, spec=driver.SPEC)


# --- the steps -----------------------------------------------------------------------------------


def _main(monkeypatch: pytest.MonkeyPatch, *argv: str) -> int:
    monkeypatch.setattr(sys, "argv", ["study1_test_d_small.py", *argv])
    code: int = driver.main()
    return code


def _plan(tmp_path: Path) -> Path:
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(_design()), encoding="utf-8")
    return plan


def test_the_count_step_counts_this_run_s_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """40 null and nine cells of 20, in blocks of five: 8 + 9 × 4 = 44 tasks."""
    assert _main(monkeypatch, "count", "--plan", str(_plan(tmp_path))) == 0
    assert capsys.readouterr().out.split() == ["44"]


def test_the_task_step_answers_for_all_three_driver_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The steps are the first run's driver's and the replicate the tree driver's, so a record of
    this run answers for three files: each is checked before the task and after it."""
    started: list[str] = []
    ended: list[str] = []

    def start(path: Path) -> str:
        started.append(path.name)
        return "c0ffee"

    monkeypatch.setattr(tree, "run_replicate", _replicate())
    monkeypatch.setattr(rule, "start_state", start)
    monkeypatch.setattr(rule, "unmoved", lambda _commit, path: ended.append(path.name))
    out = tmp_path / "records"
    args = ("task", "--plan", str(_plan(tmp_path)), "--out", str(out), "--index", "0")
    assert _main(monkeypatch, *args) == 0
    three = ["study1_test_d_rule.py", "study1_test_d_small.py", "study1_tree_power.py"]
    assert sorted(started) == three and sorted(ended) == three
    written = json.loads((out / "window_1_r0000.json").read_text(encoding="utf-8"))
    assert written["provenance"]["git_head"] == "c0ffee"
    assert written["design_sha256"] == tree.design_digest(_design())


def test_the_compose_step_reads_under_the_four_smallest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The rows of ``_replicate`` are confirmed under this run's candidate and would not be under
    the first run's, so the step's verdict says which one it read them under."""
    monkeypatch.setattr(tree, "run_replicate", _replicate())
    plan = _plan(tmp_path)
    records = _write_records(tmp_path, json.loads(plan.read_text(encoding="utf-8")))
    out = tmp_path / "small.json"
    args = ("compose", "--plan", str(plan), "--records", str(records), "--out", str(out))
    assert _main(monkeypatch, *args) == 0
    assert "the candidate is confirmed" in capsys.readouterr().out
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["primary"] == "four_small" and doc["criteria"]["confirmed"] is True


def test_the_steps_refuse_the_first_run_s_plan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = rule.design_record(
        PROFILES,
        SMALL_SET,
        replicates={"null": 40, "window_1": 20, "edge_1": 20, "edge_3": 20},
        calendar_sha256=None,
        null=NULL,
    )
    foreign = tmp_path / "first.json"
    foreign.write_text(json.dumps(first), encoding="utf-8")
    for step in (("count",), ("task", "--out", str(tmp_path / "records"), "--index", "0")):
        with pytest.raises(SystemExit):
            _main(monkeypatch, step[0], "--plan", str(foreign), *step[1:])
    assert not (tmp_path / "records").exists()


def test_the_plan_step_writes_this_run_s_table_and_a_pilot_of_one_block_a_cell(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Through the step itself, on a tree run of made-up rows on the plan's own 467 events
    (§6.8.7's M since the owner's decision of 2026-12-08, item 20 (a), which the tree's
    geometry inherits; the real calendar's 465 are refused until the period geometry is
    decided): the full table is 1,040 tasks of 5,200 replicates, and a pilot of one is ten tasks."""
    events = tree.event_profiles(_calendar(467), tree.REGISTERED)

    def fake(cell: int, replicate: int, **_: Any) -> dict[str, Any]:
        row = _hand(a_p=0.30 if cell == 0 else 0.001, replicate=replicate)
        if cell == 0:
            row.update(test_c_auc=0.61, test_c_reason="null_cell")
        return row

    monkeypatch.setattr(tree, "run_replicate", fake)
    tree_design = tree.design_record(events, tree.REGISTERED, n_replicates=1, calendar_sha256=None)
    records = tmp_path / "tree_records"
    records.mkdir()
    for task in tree.tasks(1):
        record = tree.run_task(task, tree_design, git_head="7ree")
        (records / f"{task.name}.json").write_text(json.dumps(record), encoding="utf-8")
    tree_plan = tmp_path / "tree_plan.json"
    tree_plan.write_text(json.dumps(tree_design), encoding="utf-8")
    monkeypatch.setattr(rule, "load_main_set_calendar", lambda _path: _calendar(467))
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
    assert _main(monkeypatch, *args, "--out", str(tmp_path / "plan.json")) == 0
    assert capsys.readouterr().out.startswith("1040 tasks, 5200 replicates, 1 null AUCs")
    design = json.loads((tmp_path / "plan.json").read_text(encoding="utf-8"))
    _, geometry, replicates, aucs = rule.read_design(design, spec=driver.SPEC)
    assert (geometry, aucs) == (tree.REGISTERED, [0.61])
    assert replicates == dict(driver.REPLICATES)
    assert design["driver"] == "study1_test_d_small"
    assert _main(monkeypatch, *args, "--out", str(tmp_path / "pilot.json"), "--pilot", "1") == 0
    assert capsys.readouterr().out.startswith("10 tasks, 10 replicates")
