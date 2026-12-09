"""The stress run's driver: its cells and worlds, its readings of the gate, its lines and its records.

The readings of Test D, the plan's machinery and the steps are the first confirmation run's
driver's, and the replicate and every world it draws are the tree driver's; both are tested in
their own files. What is tested here is this run's own: what each cell is drawn under, the three
readings of the gate, the four lines, and that every step it borrows runs under this run's worlds.

Oracles, by part:

- **The cells and worlds**: the tree driver's own draw, and counts and seconds by hand.
- **The task table**: counts by hand.
- **The readings of the gate**: effect sizes chosen by hand on either side of each cut.
- **The level**: the binomial tail, summed here from its terms.
- **The lines**: shares built by hand at each target and one short of it.
- **The records and steps**: rows built by hand that the readings read differently.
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

_ROOT = Path(__file__).parents[3]
_PATH = _ROOT / "scripts" / "study1_tree_stress.py"
_MODULES = ("study1_tree_stress", "study1_test_d_rule", "study1_tree_power")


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
FLOOR = tree.EFFECT_THRESHOLD
NULL = {"aucs": [0.40 + 0.001 * i for i in range(200)], "design_sha256": "t" * 64, "commit": "abc"}
NAMES = [name for name, _, _ in driver.CELLS]
SOME = {name: 40 if name in driver.NULLS else 20 for name in NAMES}
#: Three overlapping windows that are not among the four smallest: six of eight calls the row
#: fragile and the four smallest call it robust.
NOT_SMALL = ("start-300s", "start+300s", "duration*0.5")
#: One of the four smallest: the four smallest call the row fragile and six of eight robust.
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


def _gate(es: float, lowest: dict[str, float], verdict: str) -> dict[str, Any]:
    """A row's gate, by hand: effect sizes in units of the floor, and the verdict they give."""
    return {
        "verdict": verdict,
        "es_full": es * FLOOR,
        "es_floor": FLOOR,
        "lowest_admissible": {family: value * FLOOR for family, value in lowest.items()},
        "trigger": None,
        "inadmissible_years": [],
    }


#: An even effect well above the floor: the worst egg leaves 2.5 of its 3 floors.
SURVIVES = _gate(3.0, {"single_egg": 2.5, "calendar_year": 2.8}, "survived")
#: An even effect near the floor: the worst egg leaves 0.9 of its 1.2 floors, three quarters.
NEAR_FLOOR = _gate(1.2, {"single_egg": 0.9, "calendar_year": 1.1}, "triggered")
#: A carrier: its removal leaves a twentieth of a floor of the effect's 3.
CARRIED = _gate(3.0, {"single_egg": 0.05, "calendar_year": 2.8}, "triggered")


def _hand(
    *,
    a_p: float = 0.001,
    lost: tuple[str, ...] = (),
    replicate: int = 0,
    gate: dict[str, Any] | None = None,
    auc: float | None = None,
) -> dict[str, Any]:
    """One replicate's row, by hand: everything clean, and the ``lost`` windows at p = 0.30."""
    rejects = a_p < tree.ALPHA
    chosen = (gate or SURVIVES) if rejects else None
    return {
        "replicate": replicate,
        "test_a_p": a_p,
        "test_a_mmd": chosen["es_full"] if chosen else 0.1 * FLOOR,
        "test_b_p": 0.001,
        "p5_joint_p": 0.001,
        "p5_joint_mmd": 10 * tree.P5_FLOOR,
        "test_d": (
            {label: [0.30 if label in lost else 0.001, 3 * FLOOR] for label in LABELS}
            if rejects
            else None
        ),
        "gate": chosen,
        "locus": {"locus": "correlation"} if rejects else None,
        "test_c_auc": auc,
        "test_c_reason": None if auc is None else "leading",
        "seconds": {"base": 1.0, **({"test_d": 12.0} if rejects else {})},
    }


# --- the design ----------------------------------------------------------------------------------


def test_the_three_drivers_are_one_set() -> None:
    assert driver.tree is driver.rule.tree


def test_the_design_is_the_one_the_owner_approved_on_2026_11_18() -> None:
    """The full run: a benchmark, ten and sixty-five eggs, uneven events, missing data and the
    four carriers; 8,300 replicates."""
    assert driver.CELLS == (
        ("null", "null", 0.0),
        ("n65_window", "window", 1.0),
        ("n65_edge", "edge", 3.0),
        ("window", "window", 1.0),
        ("half", "window@every_2", 1.0),
        ("quarter", "window@every_4", 1.0),
        ("missing_window", "window", 1.0),
        ("missing_edge", "edge", 3.0),
        ("egg_04", "carrier", 0.04),
        ("egg_05", "carrier", 0.05),
        ("year_12", "window@year_2009", 12.0),
        ("year_15", "window@year_2009", 15.0),
        ("n10_window", "window", 1.0),
        ("n10_edge", "edge", 3.0),
        ("n65_null", "null", 0.0),
        ("n10_null", "null", 0.0),
        ("missing_null", "null", 0.0),
    )
    counts = dict(driver.REPLICATES)
    assert sum(counts.values()) == 8_300 and set(counts) == set(NAMES)
    assert (counts["null"], counts["missing_null"]) == (2_000, 2_000)
    assert {counts[name] for name in ("n10_null", "n65_null", "window", *driver.KEPT)} == {400}
    assert {counts[name] for name in driver.REFUSED} == {100}
    assert {counts[name] for name in driver.CARRIERS} == {200}
    assert driver.SEED == 2026111801
    assert len({driver.SEED, rule.SEED, tree.SEED}) == 3
    assert (driver.KEPT_TARGET, driver.FRAGILE_TARGET) == (0.85, 0.90)
    assert (driver.LEVEL_TAIL, driver.SHARE_CUT) == (0.01, 0.5)
    assert (driver.EVEN_MAX, driver.CARRIER_MIN) == (0.05, 0.90)
    assert driver.CANDIDATES == ("four_small", "six_of_eight")
    assert set(driver.CANDIDATES) <= set(rule.rules(tree.REGISTERED))


def test_every_cell_is_a_null_the_benchmark_or_one_line_s() -> None:
    """A cell in no part would be drawn and never read; one in two would be read twice."""
    parts = (*driver.NULLS, driver.EVEN, *driver.KEPT, *driver.REFUSED, *driver.CARRIERS)
    assert sorted(parts) == sorted(NAMES) and len(parts) == 17
    assert driver.CELLS[0][0] == driver.NULLS[0] == "null"


def test_a_block_s_cells_share_its_egg_count_its_gaps_and_its_pool() -> None:
    """Oracle: by hand, from the cell's name. A ten-egg cell is drawn at ten eggs and a
    sixty-five-egg cell at sixty-five; a missing-data cell loses 8% of its events' seconds; a
    block's null runs Test C on its first 400 replicates and is its cells' pool. The benchmark,
    the uneven events and the carriers are drawn at the plan's own geometry and read against the
    tree run's null."""
    for name in NAMES:
        world = dict(driver.WORLDS.get(name, {}))
        block = name.split("_")[0]
        if block in ("n10", "n65"):
            assert world.pop("n_eggs") == int(block[1:])
            assert driver.POOLS[name] == f"{block}_null"
        elif block == "missing":
            assert world.pop("missing") == 0.08
            assert driver.POOLS[name] == "missing_null"
        else:
            assert name not in driver.WORLDS and name not in driver.POOLS
        if name in ("n10_null", "n65_null", "missing_null"):
            assert world.pop("c_leading") == 400
        assert world == {}


def test_the_cells_hold_the_effects_the_docstring_gives() -> None:
    """Oracle: the tree driver's own profile and weights, and ρ_w(N) by hand, 0.334 over
    (N − 1)·√450. Each edge holds three times its own egg count's window total. Half the events
    carry twice the window's level and a quarter about four times, the set's total each time; the
    year cells put 12 and 15 times it in 2009's events alone."""
    profile = PROFILES[0]
    shapes = {name: (shape, multiple) for name, shape, multiple in driver.CELLS}
    for name, n_eggs in (("n10", 10), ("n65", 65), ("missing", 30)):
        geometry = replace(tree.REGISTERED, n_eggs=n_eggs)
        window = tree.rho_profile(*shapes[f"{name}_window"], profile, geometry)
        edge = tree.rho_profile(*shapes[f"{name}_edge"], profile, geometry)
        assert window.max() == pytest.approx(0.334 / ((n_eggs - 1) * 450**0.5), rel=1e-12)
        assert edge.sum() == pytest.approx(3 * window.sum(), rel=1e-12)
        assert edge[1_800:1_860].all() and not edge[1_860:].any()
    for name, pattern, carrying, each in (
        ("half", "every_2", 6, 2.0),
        ("quarter", "every_4", 3, 4.0),
    ):
        shape, multiple = shapes[name]
        assert (shape, multiple) == (f"window@{pattern}", 1.0)
        weights = tree.event_weights(pattern, PROFILES)
        assert (weights > 0).sum() == carrying and set(weights[weights > 0]) == {each}
    for name, multiple in (("year_12", 12.0), ("year_15", 15.0)):
        assert shapes[name] == ("window@year_2009", multiple)
    assert [p.year for p in PROFILES].count(2009) == tree.event_weights("year_2009", PROFILES).sum()
    assert shapes["egg_04"] == ("carrier", 0.04) and shapes["egg_05"] == ("carrier", 0.05)


def test_the_task_table_is_ten_equal_parts_with_the_long_blocks_first() -> None:
    """By hand, in blocks of five. A tenth of each cell: 8 blocks of a 400-replicate cell, 2 of a
    100, 4 of a 200 and 40 of a 2,000. That is 70 long blocks, the sixty-five-egg ones first,
    then 96 of the null cells', 166 tasks a part and 1,660 in all, so the job file's ten equal
    packs are the ten parts."""
    table = rule.tasks(spec=driver.SPEC)
    assert len({t.name for t in table}) == len(table) == 1_660
    assert sum(t.count for t in table) == 8_300
    for name, n in driver.REPLICATES.items():
        covered = sorted(
            r for t in table if t.cell == name for r in range(t.first, t.first + t.count)
        )
        assert covered == list(range(n))
    long_blocks = [
        ("n65_window", 8),
        ("n65_edge", 2),
        ("window", 8),
        ("half", 8),
        ("quarter", 8),
        ("missing_window", 8),
        ("missing_edge", 2),
        ("egg_04", 4),
        ("egg_05", 4),
        ("year_12", 4),
        ("year_15", 4),
        ("n10_window", 8),
        ("n10_edge", 2),
    ]
    short_blocks = [("n65_null", 8), ("n10_null", 8), ("missing_null", 40), ("null", 40)]
    expected = [name for name, count in (*long_blocks, *short_blocks) for _ in range(count)]
    assert len(expected) == 166 and sum(count for _, count in long_blocks) == 70
    for part in range(10):
        assert [t.cell for t in table[166 * part : 166 * (part + 1)]] == expected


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


def test_the_plan_states_this_run_its_worlds_and_its_lines() -> None:
    design = _design()
    assert design["driver"] == "study1_tree_stress" and design["seed"] == 2026111801
    assert design["cells"] == [list(cell) for cell in driver.CELLS]
    assert design["quarters"] == 10
    assert design["worlds"]["n65_null"] == {"n_eggs": 65, "c_leading": 400}
    assert design["worlds"]["missing_edge"] == {"missing": 0.08}
    assert design["pools"]["n10_edge"] == "n10_null"
    assert design["candidates"] == ["four_small", "six_of_eight"]
    assert design["gates"] == ["registered", "half", "both"]
    assert design["lines"] == {
        "kept": ["n10_window", "n65_window", "half", "quarter", "missing_window"],
        "refused": ["n10_edge", "n65_edge", "missing_edge"],
        "nulls": ["null", "n10_null", "n65_null", "missing_null"],
        "carriers": ["egg_04", "egg_05", "year_12", "year_15"],
        "even": "window",
        "kept_target": 0.85,
        "fragile_target": 0.90,
        "level_tail": 0.01,
        "share_cut": 0.5,
        "even_max": 0.05,
        "carrier_min": 0.90,
    }
    assert design["edges"] == {"edge": ["first", 60]}


def test_a_plan_reads_back_under_this_run_and_under_no_other() -> None:
    """A plan whose worlds or lines were edited is refused, and so is this run's plan under the
    first run's reading."""
    design = _design()
    read = rule.read_design(json.loads(json.dumps(design)), spec=driver.SPEC)
    assert read == (PROFILES, SMALL_SET, SOME, NULL["aucs"])
    edits: list[dict[str, Any]] = [
        {"seed": rule.SEED},
        {"worlds": {**design["worlds"], "n65_null": {"n_eggs": 30, "c_leading": 400}}},
        {"worlds": {**design["worlds"], "missing_window": {"missing": 0.5}}},
        {"pools": {**design["pools"], "n10_edge": "n65_null"}},
        {"lines": {**design["lines"], "share_cut": 0.6}},
        {"lines": {**design["lines"], "kept": ["half"]}},
        {"gates": ["registered"]},
        {"quarters": 8},
    ]
    for edit in edits:
        with pytest.raises(ValueError):
            rule.read_design({**design, **edit}, spec=driver.SPEC)
    with pytest.raises(ValueError):
        rule.read_design(design)


# --- a block -------------------------------------------------------------------------------------


def test_a_block_is_drawn_under_its_cell_s_world(monkeypatch: pytest.MonkeyPatch) -> None:
    """Oracle: by hand, from the cell. A sixty-five-egg block runs at the plan's geometry with
    the egg count replaced; a missing-data null block loses 8% of its seconds and runs Test C on
    its leading replicates; a benchmark block gets neither, and exactly the first run's
    arguments."""
    calls: dict[str, dict[str, Any]] = {}

    def spy(cell: int, replicate: int, **kwargs: Any) -> dict[str, Any]:
        calls[NAMES[cell]] = kwargs
        return _hand(replicate=replicate)

    monkeypatch.setattr(tree, "run_replicate", spy)
    design = _design()
    for name in ("n65_window", "n10_null", "missing_null", "missing_edge", "window", "year_12"):
        rule.run_task(tree.TreeTask(name, 0, 1), design, git_head="abc", spec=driver.SPEC)
    plain = {
        "profiles": PROFILES,
        "geometry": SMALL_SET,
        "seed": 2026111801,
        "cells": driver.CELLS,
        "unconditional_c": False,
    }
    assert calls["window"] == plain and calls["year_12"] == plain
    assert calls["n65_window"] == {**plain, "geometry": replace(SMALL_SET, n_eggs=65)}
    assert calls["n10_null"] == {
        **plain,
        "geometry": replace(SMALL_SET, n_eggs=10),
        "c_leading": 400,
    }
    assert calls["missing_null"] == {**plain, "missing": 0.08, "c_leading": 400}
    assert calls["missing_edge"] == {**plain, "missing": 0.08}


@pytest.mark.parametrize(
    "name", ["n10_null", "n65_edge", "missing_window", "half", "egg_05", "year_12"]
)
def test_a_block_of_each_world_runs_through_the_real_replicate(
    name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One real replicate a world, at twelve events: the tree driver takes every argument this
    run hands it and returns a row. Test C is stood in for, its nested CV costing seconds."""
    monkeypatch.setattr(
        tree,
        "run_test_c_on_features",
        lambda x, y, *, depth, seed: type("R", (), {"full_signature_auc": 0.5})(),
    )
    record = rule.run_task(tree.TreeTask(name, 0, 1), _design(), git_head="abc", spec=driver.SPEC)
    (row,) = record["replicates"]
    assert 0.0 < row["test_a_p"] <= 1.0 and math.isfinite(row["test_a_mmd"])
    assert (row["test_c_reason"] == "leading") is (name == "n10_null")


# --- the readings of the gate --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("es", "lowest", "registered", "half", "both"),
    [
        (10.0, {"single_egg": 6.0, "calendar_year": 7.0}, "survived", "survived", "survived"),
        (10.0, {"single_egg": 0.3, "calendar_year": 7.0}, "triggered", "triggered", "triggered"),
        (1.2, {"single_egg": 0.9, "calendar_year": 1.1}, "triggered", "survived", "survived"),
        (20.0, {"single_egg": 9.0, "calendar_year": 15.0}, "survived", "triggered", "survived"),
        (10.0, {"single_egg": 5.0}, "survived", "survived", "survived"),
        (1.0, {"single_egg": 0.5}, "triggered", "survived", "survived"),
        (1.6, {"calendar_year": 1.0}, "survived", "survived", "survived"),
        (0.9, {"single_egg": 0.1}, "not_applicable", "not_applicable", "not_applicable"),
        (10.0, {}, "not_applicable", "not_applicable", "not_applicable"),
    ],
)
def test_the_gate_s_three_readings_on_effect_sizes_chosen_by_hand(
    es: float, lowest: dict[str, float], registered: str, half: str, both: str
) -> None:
    """In units of the floor. As registered the gate triggers when a removal leaves less than
    one floor; ``half`` when it leaves less than half the effect; ``both`` when both do. An even
    effect at 1.2 floors whose worst egg leaves three quarters of it triggers as registered and
    not under ``half``; a large effect that loses more than half and stays above the floor
    triggers under ``half`` alone. Exactly half the effect, and exactly one floor, do not trigger.
    An effect of exactly one floor is at the floor, and is read. An effect under the floor, or
    with no admissible subset, is not applicable under all three."""
    gate = _gate(es, lowest, registered)
    read = [driver.gate_verdict(gate, reading) for reading in ("registered", "half", "both")]
    assert read == [registered, half, both]


def test_a_stored_verdict_that_is_not_its_effect_sizes_and_an_unknown_reading_are_refused() -> None:
    with pytest.raises(ValueError):
        driver.gate_verdict(_gate(3.0, {"single_egg": 2.5}, "triggered"), "half")
    with pytest.raises(ValueError):
        driver.gate_verdict(_gate(3.0, {"single_egg": 0.5}, "survived"), "registered")
    with pytest.raises(ValueError):
        driver.gate_verdict(SURVIVES, "quarter")


def test_a_row_is_reread_under_a_gate_reading_without_being_changed() -> None:
    row = _hand(gate=NEAR_FLOOR)
    reread = driver.regate(row, "half")
    assert reread["gate"]["verdict"] == "survived" and row["gate"]["verdict"] == "triggered"
    assert {k: v for k, v in reread.items() if k != "gate"} == {
        k: v for k, v in row.items() if k != "gate"
    }
    quiet = _hand(a_p=0.30)
    assert driver.regate(quiet, "half") is quiet


def test_the_gate_s_triggers_are_counted_among_the_rejections_it_applies_to() -> None:
    """By hand: nine rejections and a row that does not reject. Two are under the floor; of the
    other seven, three trigger as registered (one of them carried), and one more loses over half
    while staying above the floor. Registered 3 of 7, ``half`` 2 of 7, ``both`` 1 of 7."""
    under = _gate(0.9, {"single_egg": 0.1}, "not_applicable")
    large = _gate(20.0, {"single_egg": 9.0}, "survived")
    rows = (
        [_hand(gate=under)] * 2
        + [_hand(gate=NEAR_FLOOR)] * 2
        + [_hand(gate=CARRIED), _hand(gate=large)]
        + [_hand(gate=SURVIVES)] * 3
        + [_hand(a_p=0.30)]
    )
    shares = driver.gate_shares(rows)
    assert {name: (s["count"], s["n"]) for name, s in shares.items()} == {
        "registered": (3, 7),
        "half": (2, 7),
        "both": (1, 7),
    }


# --- the pools and the level ---------------------------------------------------------------------


def test_a_block_s_cells_are_read_against_its_own_null_s_leading_replicates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Oracle: by hand. With two leading replicates, a ten-egg cell's pool is the AUCs of
    replicates 0 and 1 of ``n10_null``, and a benchmark cell's is the tree run's. A leading
    replicate with no AUC is refused, and so are leading replicates out of their order: a null
    replicate is read against the others by its place."""
    monkeypatch.setattr(driver, "C_LEADING", 2)
    rows = {
        "n10_null": [
            _hand(a_p=0.30, auc=0.51, replicate=0),
            _hand(a_p=0.30, auc=0.52, replicate=1),
            _hand(a_p=0.30, replicate=2),
        ],
        "missing_null": [_hand(a_p=0.30, auc=0.61, replicate=0), _hand(a_p=0.30, replicate=1)],
    }
    tree_aucs = [0.40, 0.45]
    assert driver.pool("n10_window", rows, tree_aucs) == [0.51, 0.52]
    assert driver.pool("n10_null", rows, tree_aucs) == [0.51, 0.52]
    assert driver.pool("window", rows, tree_aucs) == tree_aucs
    assert driver.pool("egg_04", rows, tree_aucs) == tree_aucs
    with pytest.raises(ValueError):
        driver.pool("missing_edge", rows, tree_aucs)
    first, second, third = rows["n10_null"]
    with pytest.raises(ValueError):
        driver.pool("n10_edge", {"n10_null": [second, first, third]}, tree_aucs)


def _upper_tail(k: int, n: int, p: float = 0.05) -> float:
    """The binomial upper tail summed from its terms, in logs: C(2000, j) overflows a float."""
    return sum(
        math.exp(
            math.lgamma(n + 1)
            - math.lgamma(j + 1)
            - math.lgamma(n - j + 1)
            + j * math.log(p)
            + (n - j) * math.log1p(-p)
        )
        for j in range(k, n + 1)
    )


def test_a_null_cell_holds_its_level_until_its_upper_tail_is_under_one_in_a_hundred() -> None:
    """Oracle: the binomial tail summed from its terms. Of 40 replicates, six rejections have a
    tail of 0.0139 and seven of 0.0034. The share of p above 0.95 is counted beside."""
    assert _upper_tail(6, 40) == pytest.approx(0.0139, abs=5e-4)
    assert _upper_tail(7, 40) == pytest.approx(0.0034, abs=5e-4)
    for rejections, met in ((6, True), (7, False)):
        rows = [_hand(replicate=r) for r in range(rejections)]
        rows += [_hand(a_p=0.97, replicate=r) for r in range(rejections, rejections + 3)]
        rows += [_hand(a_p=0.93, replicate=r) for r in range(rejections + 3, rejections + 5)]
        rows += [_hand(a_p=0.30, replicate=r) for r in range(rejections + 5, 40)]
        read = driver.level(rows)
        assert read["rejects_at_alpha"] == tree._rate(rejections, 40)
        assert read["upper_tail"] == pytest.approx(_upper_tail(rejections, 40), rel=1e-9)
        assert read["p_above_0.95"] == tree._rate(3, 40)
        assert read["met"] is met


@pytest.mark.parametrize(
    ("n", "most", "at", "over"), [(2_000, 123, 0.0123, 0.0095), (400, 31, 0.0114, 0.0067)]
)
def test_the_most_rejections_a_null_cell_may_hold_are_the_docstring_s(
    n: int, most: int, at: float, over: float
) -> None:
    """123 of 2,000 and 31 of 400. Oracle: the tail summed from its terms, at the count and one
    over it."""
    assert _upper_tail(most, n) == pytest.approx(at, abs=5e-5)
    assert _upper_tail(most + 1, n) == pytest.approx(over, abs=5e-5)
    for rejections, met in ((most, True), (most + 1, False)):
        rows = [_hand(replicate=r) for r in range(rejections)]
        rows += [_hand(a_p=0.30, replicate=r) for r in range(rejections, n)]
        read = driver.level(rows)
        assert read["upper_tail"] == pytest.approx(_upper_tail(rejections, n), rel=1e-9)
        assert read["met"] is met


# --- the lines -----------------------------------------------------------------------------------


def _parts(**changed: tuple[int, int]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """What the lines read, by hand, every line exactly at its target unless ``changed``.

    A kept cell is given its robust readings of its rejections, a refused cell its robust ones
    too (so 10 of 100 is 0.90 fragile), and the even cell and the carriers their triggers under
    ``half``. A key ending in ``/six`` changes six of eight's reading and leaves the four
    smallest's.
    """
    at = {
        **dict.fromkeys((driver.EVEN, *driver.KEPT), (340, 400)),
        **dict.fromkeys(driver.REFUSED, (10, 100)),
    }
    test_d: dict[str, Any] = {}
    for reading in driver.CANDIDATES:
        cells = {}
        for name, share in at.items():
            key = f"{name}/six" if reading == "six_of_eight" else name
            cells[name] = {
                "test_d": {"robust_given_rejection": tree._rate(*changed.get(key, share))}
            }
        test_d[reading] = cells
    gates = {
        driver.EVEN: {"half": tree._rate(*changed.get("even_share", (20, 400)))},
        **{
            name: {"half": tree._rate(*changed.get(f"{name}_share", (180, 200)))}
            for name in driver.CARRIERS
        },
    }
    levels = {name: {"met": name not in changed} for name in driver.NULLS}
    return test_d, gates, levels


def test_every_line_holds_at_its_target_and_none_one_replicate_short() -> None:
    """By hand: 0.85 of 400 rejections is 340 robust; 0.90 fragile of 100 leaves 10 robust; an
    even effect may trigger on 20 of 400; a carrier must on 180 of 200. Twenty-five lines are
    drawn: five kept cells and three refused under each of two readings, four levels, and the
    even effect with the four carriers. At every target all hold, and one replicate short on any
    one line, that line alone does not."""
    read = driver.lines(*_parts())
    assert (read["held"], read["drawn"]) == (25, 25)
    assert read["kept"]["four_small"]["half"] == {
        "robust_given_rejection": tree._rate(340, 400),
        "target": 0.85,
        "met": True,
    }
    assert read["refused"]["six_of_eight"]["n65_edge"]["fragile_given_rejection"] == tree._rate(
        90, 100
    )
    assert read["share"]["window"] == {
        "triggered": tree._rate(20, 400),
        "target": 0.05,
        "met": True,
    }
    assert read["share"]["year_12"]["triggered"] == tree._rate(180, 200)
    short: dict[str, tuple[int, int]] = {
        **dict.fromkeys(driver.KEPT, (339, 400)),
        **{f"{name}/six": (339, 400) for name in driver.KEPT},
        **dict.fromkeys(driver.REFUSED, (11, 100)),
        **{f"{name}/six": (11, 100) for name in driver.REFUSED},
        **dict.fromkeys(driver.NULLS, (0, 0)),
        "even_share": (21, 400),
        **{f"{name}_share": (179, 200) for name in driver.CARRIERS},
    }
    assert len(short) == 25
    for key, share in short.items():
        missed = driver.lines(*_parts(**{key: share}))
        assert (missed["held"], missed["drawn"]) == (24, 25), key


def test_the_benchmark_is_read_beside_line_one_and_is_not_one_of_its_cells() -> None:
    """The even effect's robust share is in the reading, and falling short there moves no count."""
    read = driver.lines(*_parts(**{"window": (300, 400), "window/six": (300, 400)}))
    assert read["kept"]["four_small"]["window"]["met"] is False
    assert (read["held"], read["drawn"]) == (25, 25)


def test_a_cell_with_no_rejection_holds_no_line() -> None:
    for key in ("n10_window", "missing_edge/six", "egg_05_share", "even_share"):
        missed = driver.lines(*_parts(**{key: (0, 0)}))
        assert missed["held"] == 24, key


# --- the records ---------------------------------------------------------------------------------


def _auc(replicate: int) -> float:
    """The made-up AUC of a null replicate on which Test C ran."""
    return 0.45 + 0.0001 * replicate


def _replicate(
    null_rejections: int = 2,
    *,
    benchmark_rejections: int | None = None,
    every: int | None = None,
) -> Any:
    """A made-up replicate by cell, built so the readings read it differently.

    A null cell: its first ``null_rejections`` reject, or with ``every`` each replicate that
    ``every`` divides, and lose one of the four smallest; it holds an AUC on the leading
    replicates its world names, as the real replicate does. The even effect: its first 5 near
    the floor, the rest well above it, all robust. A kept cell: its first 2 lose one of the four
    smallest, the rest three windows that are not among them. A refused cell: all but its first
    lose one of the four smallest. A carrier: all but its first carried.
    """

    def fake(cell: int, replicate: int, **world: Any) -> dict[str, Any]:
        name = NAMES[cell]
        if name in driver.NULLS:
            count = (
                benchmark_rejections
                if name == "null" and benchmark_rejections is not None
                else null_rejections
            )
            auc = _auc(replicate) if replicate < world.get("c_leading", 0) else None
            if replicate % every == 0 if every else replicate < count:
                return _hand(lost=ONE_SMALL, replicate=replicate, auc=auc)
            return _hand(a_p=0.30, replicate=replicate, auc=auc)
        if name == driver.EVEN:
            return _hand(replicate=replicate, gate=NEAR_FLOOR if replicate < 5 else SURVIVES)
        if name in driver.KEPT:
            return _hand(lost=ONE_SMALL if replicate < 2 else NOT_SMALL, replicate=replicate)
        if name in driver.REFUSED:
            return _hand(lost=() if replicate == 0 else ONE_SMALL, replicate=replicate)
        return _hand(replicate=replicate, gate=SURVIVES if replicate == 0 else CARRIED)

    return fake


def _write_records(tmp_path: Path, design: dict[str, Any], *, commit: str = "c0ffee") -> Path:
    records = tmp_path / "records"
    records.mkdir(parents=True)
    _, _, replicates, _ = rule.read_design(design, spec=driver.SPEC)
    for task in rule.tasks(replicates, spec=driver.SPEC):
        record = rule.run_task(task, design, git_head=commit, spec=driver.SPEC)
        (records / f"{task.name}.json").write_text(json.dumps(record), encoding="utf-8")
    return records


def test_the_records_compose_into_the_four_lines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Shares by hand from ``_replicate``. The four smallest keep 18 of 20 in each kept cell and
    refuse 19 of 20 in each refused one: eight lines held. Six of eight reads the same rows the
    other way, 2 of 20 kept and none refused: eight lines not held. Each null cell rejects 2 of
    40, a tail of 0.60: four held. Under ``half`` the even effect triggers on none of 20 and each
    carrier on 19 of 20: five held. Seventeen of 25."""
    monkeypatch.setattr(tree, "run_replicate", _replicate())
    design = _design()
    doc = driver.compose(_write_records(tmp_path, design), design, driver.SPEC)
    assert doc["commit"] == "c0ffee" and doc["seed"] == 2026111801
    assert doc["headline"] == "17 of the 25 lines held"
    assert doc["criteria"] == {"confirmed": False}
    read = doc["lines"]
    for name in driver.KEPT:
        assert read["kept"]["four_small"][name]["robust_given_rejection"] == tree._rate(18, 20)
        assert read["kept"]["six_of_eight"][name]["robust_given_rejection"] == tree._rate(2, 20)
    for name in driver.REFUSED:
        assert read["refused"]["four_small"][name]["fragile_given_rejection"] == tree._rate(19, 20)
        assert read["refused"]["six_of_eight"][name]["fragile_given_rejection"] == tree._rate(0, 20)
    for name in driver.NULLS:
        assert read["level"][name]["rejects_at_alpha"] == tree._rate(2, 40)
        assert read["level"][name]["upper_tail"] == pytest.approx(_upper_tail(2, 40), rel=1e-9)
    assert read["share"]["window"]["triggered"] == tree._rate(0, 20)
    for name in driver.CARRIERS:
        assert read["share"][name]["triggered"] == tree._rate(19, 20)
    assert set(doc["test_d"]) == {"six_of_eight", "seven_of_thirteen", "four_small", "registered"}
    assert set(doc["test_d"]["four_small"]) == set(NAMES)
    assert doc["gate"]["window"]["registered"] == tree._rate(5, 20)


def test_the_outcomes_follow_the_reading_of_the_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The even effect's five replicates near the floor read Outcome 7 as registered and Outcome
    1 under ``half`` and ``both``, where the gate does not trigger on them. A carrier's 19 read
    Outcome 7 under all three."""
    monkeypatch.setattr(tree, "run_replicate", _replicate())
    design = _design()
    doc = driver.compose(_write_records(tmp_path, design), design, driver.SPEC)
    registered = doc["test_d"]["four_small"]["window"]["outcomes_enriched"]
    assert (registered["outcome_7"]["count"], registered["outcome_1"]["count"]) == (5, 15)
    assert set(doc["outcomes"]) == {"half", "both"}
    for gate in ("half", "both"):
        assert set(doc["outcomes"][gate]) == {"four_small", "six_of_eight"}
        even = doc["outcomes"][gate]["four_small"]["window"]["outcomes_enriched"]
        assert even == {"outcome_1": tree._rate(20, 20)}
        carrier = doc["outcomes"][gate]["four_small"]["egg_04"]["outcomes_enriched"]
        assert (carrier["outcome_7"]["count"], carrier["outcome_1"]["count"]) == (19, 1)


def test_a_block_s_null_is_read_leave_one_out_against_its_own_pool_and_no_other_cell_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Oracle: the pool each cell's summary is handed, by hand. A block's cells get its null's
    40 AUCs and the others the tree run's 200; only a block's own null is read leave-one-out."""
    monkeypatch.setattr(tree, "run_replicate", _replicate())
    design = _design()
    records = _write_records(tmp_path, design)
    real = tree.cell_summary
    seen: dict[int, set[tuple[int, bool]]] = {}

    def spy(rows: Any, null_aucs: Any, **kwargs: Any) -> Any:
        seen.setdefault(len(rows), set()).add((len(null_aucs), kwargs["null_cell"]))
        return real(rows, null_aucs, **kwargs)

    monkeypatch.setattr(tree, "cell_summary", spy)
    doc = driver.compose(records, design, driver.SPEC)
    # 40-replicate cells are the four nulls: three read their own 40 leave-one-out, one the tree's 200.
    assert seen[40] == {(40, True), (200, False)}
    # 20-replicate cells: the block cells against their null's 40, the rest against the tree's 200.
    assert seen[20] == {(40, False), (200, False)}
    assert doc["null_auc_counts"]["n65_edge"] == 40 and doc["null_auc_counts"]["half"] == 200


def test_the_whole_table_composes_with_each_block_s_null_read_by_replicate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """At the run's own counts, which the smaller tables above do not reach. A part holds every
    tenth block of a cell, so a cell of more than ten blocks comes back from the records out of
    replicate order, and the missing-data null is five times as long as its pool.

    Oracle: by hand from ``_replicate``, a null replicate in twenty rejecting. The missing-data
    null is handed to its summary in replicate order with the AUCs of its replicates 0 to 399,
    in order, as its pool. Every block's cells read 400 AUCs and the others the tree run's 200.
    The four smallest keep 398 of 400 and refuse 99 of 100; six of eight keeps 2 of 400 and
    refuses none; each null rejects a twentieth, a tail of a half; under ``half`` the even effect
    triggers on none and a carrier on 199 of 200. Seventeen of 25 lines, as on the small table.
    """
    monkeypatch.setattr(tree, "run_replicate", _replicate(every=20))
    design = _design(dict(driver.REPLICATES))
    records = _write_records(tmp_path, design)
    real = tree.cell_summary
    handed: list[tuple[list[int], list[float]]] = []

    def spy(rows: Any, null_aucs: Any, **kwargs: Any) -> Any:
        if kwargs["null_cell"] and len(rows) == 2_000:
            handed.append(([row["replicate"] for row in rows], list(null_aucs)))
        return real(rows, null_aucs, **kwargs)

    monkeypatch.setattr(tree, "cell_summary", spy)
    doc = driver.compose(records, design, driver.SPEC)
    # four readings of Test D under the registered gate, and two under each of two share readings
    assert len(handed) == 8
    for replicates, aucs in handed:
        assert replicates == list(range(2_000))
        assert aucs == [_auc(r) for r in range(400)]
    assert doc["null_auc_counts"] == {name: 400 if name in driver.POOLS else 200 for name in NAMES}
    assert doc["replicates"] == dict(driver.REPLICATES)
    read = doc["lines"]
    assert doc["headline"] == "17 of the 25 lines held" and (read["held"], read["drawn"]) == (
        17,
        25,
    )
    assert read["kept"]["four_small"]["quarter"]["robust_given_rejection"] == tree._rate(398, 400)
    assert read["kept"]["six_of_eight"]["n65_window"]["robust_given_rejection"] == tree._rate(
        2, 400
    )
    assert read["refused"]["four_small"]["n10_edge"]["fragile_given_rejection"] == tree._rate(
        99, 100
    )
    assert read["level"]["missing_null"]["rejects_at_alpha"] == tree._rate(100, 2_000)
    assert read["level"]["n65_null"]["rejects_at_alpha"] == tree._rate(20, 400)
    assert all(read["level"][name]["met"] for name in driver.NULLS)
    assert read["share"]["window"]["triggered"] == tree._rate(0, 400)
    assert read["share"]["year_15"]["triggered"] == tree._rate(199, 200)


def test_the_instrument_s_checks_refuse_the_records(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Of the benchmark null's 40, seven rejections have a two-sided binomial p above 0.001 and
    eight below (the first driver's tests sum the tail). A row whose stored gate verdict is not
    its effect sizes' is refused too."""
    design = _design()
    monkeypatch.setattr(tree, "run_replicate", _replicate(benchmark_rejections=7))
    doc = driver.compose(_write_records(tmp_path / "a", design), design, driver.SPEC)
    assert doc["lines"]["level"]["null"]["met"] is False
    monkeypatch.setattr(tree, "run_replicate", _replicate(benchmark_rejections=8))
    with pytest.raises(ValueError):
        driver.compose(_write_records(tmp_path / "b", design), design, driver.SPEC)

    wrong = {**SURVIVES, "verdict": "triggered"}
    honest = _replicate()

    def misread(cell: int, replicate: int, **kwargs: Any) -> dict[str, Any]:
        if NAMES[cell] == "half" and replicate == 3:
            return _hand(replicate=replicate, gate=wrong, lost=NOT_SMALL)
        row: dict[str, Any] = honest(cell, replicate, **kwargs)
        return row

    monkeypatch.setattr(tree, "run_replicate", misread)
    with pytest.raises(ValueError):
        driver.compose(_write_records(tmp_path / "c", design), design, driver.SPEC)


# --- the steps -----------------------------------------------------------------------------------


def _main(monkeypatch: pytest.MonkeyPatch, *argv: str) -> int:
    monkeypatch.setattr(sys, "argv", ["study1_tree_stress.py", *argv])
    code: int = driver.main()
    return code


def _plan(tmp_path: Path) -> Path:
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(_design()), encoding="utf-8")
    return plan


def test_the_count_step_counts_this_run_s_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Four null cells of 40 and thirteen cells of 20, in blocks of five: 32 + 52 tasks."""
    assert _main(monkeypatch, "count", "--plan", str(_plan(tmp_path))) == 0
    assert capsys.readouterr().out.split() == ["84"]


def test_the_task_step_answers_for_all_three_driver_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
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
    three = ["study1_test_d_rule.py", "study1_tree_power.py", "study1_tree_stress.py"]
    assert sorted(started) == three and sorted(ended) == three
    written = json.loads((out / "n65_window_r0000.json").read_text(encoding="utf-8"))
    assert written["provenance"]["git_head"] == "c0ffee"
    assert written["design_sha256"] == tree.design_digest(_design())


def test_the_compose_step_says_how_many_lines_held(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(tree, "run_replicate", _replicate())
    plan = _plan(tmp_path)
    records = _write_records(tmp_path, json.loads(plan.read_text(encoding="utf-8")))
    out = tmp_path / "stress.json"
    args = ("compose", "--plan", str(plan), "--records", str(records), "--out", str(out))
    assert _main(monkeypatch, *args) == 0
    assert "17 of the 25 lines held" in capsys.readouterr().out
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["lines"]["held"] == 17 and doc["lines"]["drawn"] == 25
    with pytest.raises(SystemExit):
        _main(monkeypatch, *args)


def test_the_steps_refuse_another_run_s_plan(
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
    """Through the step itself, on a tree run of made-up rows on the plan's own 467 events: the
    full table is 1,660 tasks of 8,300 replicates, and a pilot of one is seventeen tasks."""
    events = tree.event_profiles(_calendar(467), tree.REGISTERED)

    def fake(cell: int, replicate: int, **_: Any) -> dict[str, Any]:
        return _hand(
            a_p=0.30 if cell == 0 else 0.001, replicate=replicate, auc=0.61 if cell == 0 else None
        )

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
    assert capsys.readouterr().out.startswith("1660 tasks, 8300 replicates, 1 null AUCs")
    design = json.loads((tmp_path / "plan.json").read_text(encoding="utf-8"))
    _, geometry, replicates, aucs = rule.read_design(design, spec=driver.SPEC)
    assert (geometry, aucs) == (tree.REGISTERED, [0.61])
    assert replicates == dict(driver.REPLICATES)
    assert design["driver"] == "study1_tree_stress"
    assert _main(monkeypatch, *args, "--out", str(tmp_path / "pilot.json"), "--pilot", "1") == 0
    assert capsys.readouterr().out.startswith("17 tasks, 17 replicates")
