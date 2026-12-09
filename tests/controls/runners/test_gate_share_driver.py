"""The gate's share reading on fresh replicates: its cells, its readings, its lines and its records.

The plan's machinery and the steps are the first confirmation run's driver's, the worlds and the
pools the stress run's, and the replicate the tree driver's; each is tested in its own file. What
is tested here is this run's own: what each cell is drawn under, the five readings of the gate,
the three lines, and that every step it borrows runs under this run's cells.

Oracles, by part:

- **The cells and worlds**: the tree driver's own profile, and ρ_w(N) and the shifts by hand.
- **The task table**: counts by hand.
- **The readings of the gate**: effect sizes chosen by hand on either side of each cut.
- **Test D's reading**: the amendment's four labels, lost one at a time.
- **The null line**: the binomial tail, summed here from its terms.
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
from gcpsig.controls.genuineness import (
    ATTENUATION_CUT,
    SubsetFamily,
    SubsetResult,
    genuineness_gate,
)

_ROOT = Path(__file__).parents[3]
_PATH = _ROOT / "scripts" / "study1_gate_share.py"
_MODULES = ("study1_gate_share", "study1_tree_stress", "study1_test_d_rule", "study1_tree_power")


def _load() -> ModuleType:
    """Load the driver with the three it imports loaded fresh, so the four are one set."""
    for name in _MODULES:
        sys.modules.pop(name, None)
    spec = importlib.util.spec_from_file_location(_MODULES[0], _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[_MODULES[0]] = module
    spec.loader.exec_module(module)
    return module


driver = _load()
stress = driver.stress
rule = driver.rule
tree = driver.tree

SMALL_SET = tree.Geometry(m_events=12, n_baseline_per_event=3, n_eggs=12, T_seconds=900, B=300)
T0 = pd.Timestamp("2003-06-01T12:00:00", tz="UTC")
LABELS = tree.test_d.PERTURBATION_LABELS
FOUR = ("start-60s", "start+60s", "duration*0.75", "duration*1.25")
FLOOR = tree.EFFECT_THRESHOLD
NULL = {"aucs": [0.40 + 0.001 * i for i in range(200)], "design_sha256": "t" * 64, "commit": "abc"}
NAMES = [name for name, _, _ in driver.CELLS]
SOME = {name: 40 if name in driver.NULLS else 20 for name in NAMES}
READINGS = ("registered", "third", "half", "quarter", "scaled_half")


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
#: An even effect at ten eggs: the worst egg leaves 1.2 of its 3 floors, four tenths. Over a
#: third, under a half, and above the floor.
THIN = _gate(3.0, {"single_egg": 1.2, "calendar_year": 2.8}, "survived")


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


def test_the_four_drivers_are_one_set() -> None:
    assert driver.tree is stress.tree is rule.tree and driver.rule is stress.rule


def test_the_design_is_the_one_the_docstring_fixes() -> None:
    """Three egg counts, each with no effect, an even effect, one egg and one year; 11,000
    replicates. The candidate triggers under a third."""
    assert driver.CELLS == (
        ("null", "null", 0.0),
        ("n65_window", "window", 1.0),
        ("n65_egg", "carrier", 0.059),
        ("n65_year", "window@year_2009", 12.0),
        ("window", "window", 1.0),
        ("egg_04", "carrier", 0.04),
        ("egg_05", "carrier", 0.05),
        ("year_12", "window@year_2009", 12.0),
        ("year_15", "window@year_2009", 15.0),
        ("n10_window", "window", 1.0),
        ("n10_egg", "carrier", 0.023),
        ("n10_year", "window@year_2009", 12.0),
        ("n65_null", "null", 0.0),
        ("n10_null", "null", 0.0),
    )
    counts = dict(driver.REPLICATES)
    assert sum(counts.values()) == 11_000 and set(counts) == set(NAMES)
    assert (counts["null"], counts["n10_null"], counts["n65_null"]) == (4_000, 2_000, 2_000)
    assert (counts["window"], counts["n10_window"], counts["n65_window"]) == (400, 800, 200)
    assert {counts[name] for name in driver.CARRIERS} == {200}
    assert driver.SEED == 2026111802
    assert len({driver.SEED, stress.SEED, rule.SEED, tree.SEED}) == 4
    assert driver.GATES == READINGS and driver.CANDIDATE == "third"
    assert dict(driver.CUTS) == {"third": 1 / 3, "half": 0.5, "quarter": 0.25}
    assert (driver.EVEN_MAX, driver.CARRIER_MIN) == (0.05, 0.90)
    assert (driver.NULL_BOUND, driver.NULL_TAIL) == (0.005, 0.01)
    assert driver.NULL_BOUND == tree.test_d.P_CLEAN
    assert driver.SPEC.primary == "four_small" and tuple(rule.SMALL) == FOUR


def test_every_cell_is_a_null_an_even_effect_or_a_carrier() -> None:
    """A cell in no part would be drawn and never read; one in two would be read twice."""
    parts = (*driver.NULLS, *driver.EVEN, *driver.CARRIERS)
    assert sorted(parts) == sorted(NAMES) and len(parts) == 14
    assert driver.CELLS[0][0] == driver.NULLS[0] == "null"


def test_a_count_s_cells_share_its_egg_count_and_its_pool() -> None:
    """Oracle: by hand, from the cell's name. A ten-egg cell is drawn at ten eggs and read
    against the ten-egg null, whose first 400 replicates run Test C; the same at sixty-five. A
    thirty-egg cell is drawn at the plan's own geometry and read against the tree run's null."""
    for name in NAMES:
        world = dict(driver.WORLDS.get(name, {}))
        count = name.split("_")[0]
        if count in ("n10", "n65"):
            assert world.pop("n_eggs") == int(count[1:])
            assert driver.POOLS[name] == f"{count}_null"
        else:
            assert name not in driver.WORLDS and name not in driver.POOLS
        if name in ("n10_null", "n65_null"):
            assert world.pop("c_leading") == 400
        assert world == {}


def test_the_cells_hold_the_effects_the_docstring_gives() -> None:
    """Oracle: the tree driver's own profile, and by hand ρ_w(N), 0.334 over (N − 1)·√450. The
    even effect is the count's own ρ_w. The year cells put 12 times it, and at thirty eggs 15
    times too, in 2009's events alone. The carrier egg's shift is thirty eggs' 0.04 SD times
    √(N/30), to three decimals, which holds the shift of a network score that divides by √N."""
    profile = PROFILES[0]
    shapes = {name: (shape, multiple) for name, shape, multiple in driver.CELLS}
    for prefix, n_eggs in (("n10_", 10), ("n65_", 65), ("", 30)):
        geometry = replace(tree.REGISTERED, n_eggs=n_eggs)
        window = tree.rho_profile(*shapes[f"{prefix}window"], profile, geometry)
        assert window.max() == pytest.approx(0.334 / ((n_eggs - 1) * 450**0.5), rel=1e-12)
    for name, multiple in (("year_12", 12.0), ("year_15", 15.0), ("n10_year", 12.0)):
        assert shapes[name] == ("window@year_2009", multiple)
    assert shapes["n65_year"] == shapes["n10_year"]
    assert shapes["egg_04"] == ("carrier", 0.04) and shapes["egg_05"] == ("carrier", 0.05)
    for name, n_eggs in (("n10_egg", 10), ("n65_egg", 65)):
        shape, shift = shapes[name]
        assert shape == "carrier" and shift == round(0.04 * math.sqrt(n_eggs / 30), 3)
        assert shift / math.sqrt(n_eggs) == pytest.approx(0.04 / math.sqrt(30), rel=0.01)


def test_the_task_table_is_ten_equal_parts_with_the_long_blocks_first() -> None:
    """By hand, in blocks of five. A tenth of each cell: 4 blocks of a 200-replicate cell, 8 of
    the 400, 16 of the 800, 40 of a 2,000 and 80 of the 4,000. That is 60 long blocks, the
    sixty-five-egg ones first, then 160 of the null cells', 220 tasks a part and 2,200 in all."""
    table = rule.tasks(spec=driver.SPEC)
    assert len({t.name for t in table}) == len(table) == 2_200
    assert sum(t.count for t in table) == 11_000
    for name, n in driver.REPLICATES.items():
        covered = sorted(
            r for t in table if t.cell == name for r in range(t.first, t.first + t.count)
        )
        assert covered == list(range(n))
    long_blocks = [
        ("n65_window", 4),
        ("n65_egg", 4),
        ("n65_year", 4),
        ("window", 8),
        ("egg_04", 4),
        ("egg_05", 4),
        ("year_12", 4),
        ("year_15", 4),
        ("n10_window", 16),
        ("n10_egg", 4),
        ("n10_year", 4),
    ]
    short_blocks = [("n65_null", 40), ("n10_null", 40), ("null", 80)]
    expected = [name for name, count in (*long_blocks, *short_blocks) for _ in range(count)]
    assert len(expected) == 220 and sum(count for _, count in long_blocks) == 60
    for part in range(10):
        assert [t.cell for t in table[220 * part : 220 * (part + 1)]] == expected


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


def test_the_plan_states_this_run_its_worlds_its_readings_and_its_lines() -> None:
    design = _design()
    assert design["driver"] == "study1_gate_share" and design["seed"] == 2026111802
    assert design["cells"] == [list(cell) for cell in driver.CELLS]
    assert design["quarters"] == 10
    assert design["worlds"]["n65_null"] == {"n_eggs": 65, "c_leading": 400}
    assert design["worlds"]["n10_egg"] == {"n_eggs": 10}
    assert design["pools"]["n10_year"] == "n10_null" and "egg_04" not in design["pools"]
    assert design["gates"] == list(READINGS) and design["candidate"] == "third"
    assert design["cuts"] == {"third": 1 / 3, "half": 0.5, "quarter": 0.25}
    assert design["rules"]["primary"] == "four_small" and design["rules"]["small"] == list(FOUR)
    assert design["lines"] == {
        "even": ["window", "n10_window", "n65_window"],
        "carriers": [
            "egg_04",
            "egg_05",
            "year_12",
            "year_15",
            "n10_egg",
            "n10_year",
            "n65_egg",
            "n65_year",
        ],
        "nulls": ["null", "n10_null", "n65_null"],
        "even_max": 0.05,
        "carrier_min": 0.90,
        "null_bound": 0.005,
        "null_tail": 0.01,
    }


def test_a_plan_reads_back_under_this_run_and_under_no_other() -> None:
    """A plan whose worlds, cuts or lines were edited is refused, and so is this run's plan
    under the stress run's reading or the first run's."""
    design = _design()
    read = rule.read_design(json.loads(json.dumps(design)), spec=driver.SPEC)
    assert read == (PROFILES, SMALL_SET, SOME, NULL["aucs"])
    edits: list[dict[str, Any]] = [
        {"seed": stress.SEED},
        {"worlds": {**design["worlds"], "n65_null": {"n_eggs": 30, "c_leading": 400}}},
        {"worlds": {**design["worlds"], "n10_egg": {"n_eggs": 30}}},
        {"pools": {**design["pools"], "n10_egg": "n65_null"}},
        {"cuts": {**design["cuts"], "third": 0.4}},
        {"candidate": "half"},
        {"lines": {**design["lines"], "even_max": 0.10}},
        {"lines": {**design["lines"], "carriers": ["egg_05"]}},
        {"gates": ["registered"]},
        {"quarters": 8},
    ]
    for edit in edits:
        with pytest.raises(ValueError):
            rule.read_design({**design, **edit}, spec=driver.SPEC)
    for other in (stress.SPEC, rule.FIRST):
        with pytest.raises(ValueError):
            rule.read_design(design, spec=other)


def test_a_block_is_drawn_under_its_cell_s_world(monkeypatch: pytest.MonkeyPatch) -> None:
    """Oracle: by hand, from the cell. A ten-egg carrier's block runs at the plan's geometry
    with the egg count replaced; a count's null block also runs Test C on its leading
    replicates; a thirty-egg block gets neither, and exactly the first run's arguments."""
    calls: dict[str, dict[str, Any]] = {}

    def spy(cell: int, replicate: int, **kwargs: Any) -> dict[str, Any]:
        calls[NAMES[cell]] = kwargs
        return _hand(replicate=replicate)

    monkeypatch.setattr(tree, "run_replicate", spy)
    design = _design()
    for name in ("n10_egg", "n65_year", "n65_null", "window", "egg_04", "null"):
        rule.run_task(tree.TreeTask(name, 0, 1), design, git_head="abc", spec=driver.SPEC)
    plain = {
        "profiles": PROFILES,
        "geometry": SMALL_SET,
        "seed": 2026111802,
        "cells": driver.CELLS,
        "unconditional_c": False,
    }
    assert calls["window"] == plain and calls["egg_04"] == plain and calls["null"] == plain
    assert calls["n10_egg"] == {**plain, "geometry": replace(SMALL_SET, n_eggs=10)}
    assert calls["n65_year"] == {**plain, "geometry": replace(SMALL_SET, n_eggs=65)}
    assert calls["n65_null"] == {
        **plain,
        "geometry": replace(SMALL_SET, n_eggs=65),
        "c_leading": 400,
    }


@pytest.mark.parametrize("name", ["n10_null", "n10_egg", "n65_year", "n10_window", "egg_05"])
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
    ("es", "lowest", "n_eggs", "expected"),
    [
        # an even effect well above the floor: nothing triggers
        (10.0, {"single_egg": 6.0, "calendar_year": 7.0}, 30, "sssss"),
        # a carrier: everything does
        (10.0, {"single_egg": 0.3, "calendar_year": 7.0}, 30, "ttttt"),
        # near the floor, three quarters left: the registered gate alone
        (1.2, {"single_egg": 0.9, "calendar_year": 1.1}, 30, "tssss"),
        # four ninths left: under a half, over a third; an egg's share is read against 0.932
        (9.0, {"single_egg": 4.0, "calendar_year": 8.0}, 30, "sstst"),
        # the same at ten eggs, where an even effect keeps 0.790: over half of that
        (9.0, {"single_egg": 4.0, "calendar_year": 8.0}, 10, "sstss"),
        # three tenths left: under a third, over a quarter
        (9.0, {"single_egg": 2.7, "calendar_year": 8.0}, 10, "sttst"),
        # two ninths left: under a quarter
        (9.0, {"single_egg": 2.0, "calendar_year": 8.0}, 30, "stttt"),
        # exactly a third, a half and a quarter do not trigger
        (12.0, {"single_egg": 4.0}, 30, "sstst"),
        (10.0, {"single_egg": 5.0}, 65, "sssss"),
        (12.0, {"single_egg": 3.0}, 30, "sttst"),
        # a year is read against the whole effect whatever the egg count
        (9.0, {"single_egg": 8.0, "calendar_year": 2.5}, 10, "sttst"),
        (9.0, {"single_egg": 8.0, "calendar_year": 4.4}, 10, "sstst"),
        # 0.478 left by an egg: under a half; under half of 0.969 at sixty-five eggs, over half
        # of 0.932 at thirty and of 0.790 at ten
        (9.0, {"single_egg": 4.3, "calendar_year": 8.0}, 65, "sstst"),
        (9.0, {"single_egg": 4.3, "calendar_year": 8.0}, 30, "sstss"),
        (9.0, {"single_egg": 4.3, "calendar_year": 8.0}, 10, "sstss"),
        # four tenths at ten eggs: over half of (8/9)², 0.395, and under half of (9/10)², 0.405
        (9.0, {"single_egg": 3.6, "calendar_year": 8.0}, 10, "sstss"),
        # under the floor, or nothing admissible: not applicable under all five
        (0.9, {"single_egg": 0.1}, 30, "nnnnn"),
        (10.0, {}, 30, "nnnnn"),
    ],
)
def test_the_gate_s_five_readings_on_effect_sizes_chosen_by_hand(
    es: float, lowest: dict[str, float], n_eggs: int, expected: str
) -> None:
    """In units of the floor; ``expected`` is the five readings in order, s for survived, t for
    triggered, n for not applicable. As registered the gate triggers when a removal leaves less
    than one floor. A share reading triggers when it leaves less than its cut of the effect.
    ``scaled_half`` reads an egg's removal against half of ((N − 2)/(N − 1))² of the effect:
    0.790 at ten eggs, 0.932 at thirty, 0.969 at sixty-five."""
    names = {"s": "survived", "t": "triggered", "n": "not_applicable"}
    gate = _gate(es, lowest, names[expected[0]])
    read = [driver.gate_verdict(gate, reading, n_eggs=n_eggs) for reading in READINGS]
    assert read == [names[letter] for letter in expected]


@pytest.mark.parametrize(
    ("es_full", "egg", "third", "registered"),
    [
        pytest.param(10.0, 2.0, "triggered", "survived", id="over the floor, under a third"),
        pytest.param(1.5, 0.9, "survived", "triggered", id="under the floor, over a third"),
        pytest.param(10.0, 0.5, "triggered", "triggered", id="under both"),
        pytest.param(10.0, 5.0, "survived", "survived", id="over both"),
        pytest.param(3.0, 1.0, "survived", "survived", id="exactly a third, and at the floor"),
        pytest.param(0.9, 0.1, "not_applicable", "not_applicable", id="an effect under the floor"),
    ],
)
def test_the_candidate_measured_is_the_rule_production_reads(
    es_full: float, egg: float, third: str, registered: str
) -> None:
    """Oracle: amendment 2026-11-19, second entry, which made the candidate §6.8.6's rule; the
    expected verdicts are by hand, in floors. On a report production builds, the row the tree
    driver makes of it reads ``third`` as production's verdict and ``registered`` as the floor's,
    so the rule adopted is the rule that was measured, on the cells where the two differ and
    where they agree."""
    assert driver.CUTS[driver.CANDIDATE] == ATTENUATION_CUT
    kept = es_full
    subsets = (
        *(SubsetResult(SubsetFamily.COUNT_TERTILE, f"count-{i}", 1 / 3, kept) for i in range(3)),
        SubsetResult(SubsetFamily.SINGLE_EGG, "egg-0", 0.05, egg),
        SubsetResult(SubsetFamily.SINGLE_EGG, "egg-1", 0.05, kept),
        SubsetResult(SubsetFamily.CALENDAR_YEAR, "year-2001", 0.05, kept),
        SubsetResult(SubsetFamily.LEVERAGE_DECILE, "leverage-decile", 0.1, kept),
        *(SubsetResult(SubsetFamily.INTEGRITY_TERTILE, f"int-{i}", 1 / 3, kept) for i in range(3)),
        SubsetResult(SubsetFamily.INTEGRITY_SLIVER, "integrity-sliver", 0.05, kept),
    )
    report = genuineness_gate(
        subsets, es_full=es_full, es_floor=1.0, eggs=["egg-0", "egg-1"], years=["year-2001"]
    )
    row = driver.tree._gate_row(report)
    assert report.verdict.value == third
    assert driver.gate_verdict(row, "third", n_eggs=30) == third
    assert driver.gate_verdict(row, "registered", n_eggs=30) == registered == row["verdict"]


def test_what_an_even_effect_keeps_without_one_egg_is_the_squared_ratio_by_hand() -> None:
    """The three numbers the table above uses, from the variance an even pairwise effect adds
    to the network score: (N − 1)ρ with N eggs and (N − 2)ρ without one, squared in MMD²."""
    kept = {n: ((n - 2) / (n - 1)) ** 2 for n in (10, 30, 65)}
    assert [round(kept[n], 3) for n in (10, 30, 65)] == [0.790, 0.932, 0.969]


def test_a_stored_verdict_that_is_not_its_effect_sizes_and_an_unknown_reading_are_refused() -> None:
    with pytest.raises(ValueError):
        driver.gate_verdict(_gate(3.0, {"single_egg": 2.5}, "triggered"), "third", n_eggs=30)
    with pytest.raises(ValueError):
        driver.gate_verdict(_gate(3.0, {"single_egg": 0.5}, "survived"), "registered", n_eggs=30)
    with pytest.raises(ValueError):
        driver.gate_verdict(SURVIVES, "both", n_eggs=30)


def test_a_row_is_reread_under_a_gate_reading_without_being_changed() -> None:
    row = _hand(gate=NEAR_FLOOR)
    reread = driver.regate(row, "third", n_eggs=30)
    assert reread["gate"]["verdict"] == "survived" and row["gate"]["verdict"] == "triggered"
    assert {k: v for k, v in reread.items() if k != "gate"} == {
        k: v for k, v in row.items() if k != "gate"
    }
    quiet = _hand(a_p=0.30)
    assert driver.regate(quiet, "third", n_eggs=30) is quiet


def test_the_gate_s_triggers_are_counted_among_the_rejections_it_applies_to() -> None:
    """By hand: ten rejections and a row that does not reject. Two are under the floor. Of the
    other eight, two near the floor and the carrier trigger as registered; the carrier and none
    else under a third or a quarter; the carrier and the two that keep four tenths under a half.
    At ten eggs four tenths is over half of what an even effect keeps, so ``scaled_half``
    triggers on the carrier alone."""
    under = _gate(0.9, {"single_egg": 0.1}, "not_applicable")
    rows = (
        [_hand(gate=under)] * 2
        + [_hand(gate=NEAR_FLOOR)] * 2
        + [_hand(gate=CARRIED)]
        + [_hand(gate=THIN)] * 2
        + [_hand(gate=SURVIVES)] * 3
        + [_hand(a_p=0.30)]
    )
    shares = driver.gate_shares(rows, n_eggs=10)
    assert {name: (s["count"], s["n"]) for name, s in shares.items()} == {
        "registered": (3, 8),
        "third": (1, 8),
        "half": (3, 8),
        "quarter": (1, 8),
        "scaled_half": (1, 8),
    }
    assert driver.gate_shares(rows, n_eggs=30)["scaled_half"]["count"] == 3


# --- Test D's reading ----------------------------------------------------------------------------


@pytest.mark.parametrize("label", LABELS)
def test_test_d_is_read_by_the_four_smallest_as_the_amendment_reads_it(label: str) -> None:
    """Oracle: the amendment's four labels. Losing one of them is fragile and losing any other
    window is not; production's criterion and the first run's ``four_small`` say the same."""
    row = _hand(lost=(label,))
    assert driver.robust(row) is (label not in FOUR)
    assert driver.robust(row) is rule.rules(tree.REGISTERED)["four_small"](row)
    assert tuple(tree.test_d.ROBUSTNESS_LABELS) == FOUR


# --- what the gate lets through, and the null line -----------------------------------------------


def test_what_the_gate_lets_through_is_counted_among_all_the_cell_s_replicates() -> None:
    """By hand, nine rows. Three clean and robust well above the floor, two near it, one carried,
    one keeping four tenths, one that loses a small window (fragile, so no positive verdict) and
    one that does not reject. Seven positive verdicts. As registered the gate triggers on the two
    near the floor and the carrier: four let through. Under a third and a quarter the carrier
    alone: six. Under a half the carrier and the thin one: five. At thirty eggs ``scaled_half``
    reads the thin one's four tenths as under half of 0.932: five."""
    rows = (
        [_hand(gate=SURVIVES)] * 3
        + [_hand(gate=NEAR_FLOOR)] * 2
        + [_hand(gate=CARRIED), _hand(gate=THIN)]
        + [_hand(lost=("start+60s",)), _hand(a_p=0.30)]
    )
    passed = driver.let_through(rows, NULL["aucs"], null_cell=False, n_eggs=30)
    assert {name: (s["count"], s["n"]) for name, s in passed.items()} == {
        "registered": (4, 9),
        "third": (6, 9),
        "half": (5, 9),
        "quarter": (6, 9),
        "scaled_half": (5, 9),
    }


def test_a_count_s_own_null_is_left_out_of_its_pool_where_test_c_decides() -> None:
    """Oracle: Test C's p by hand, (1 + #{pool ≥ AUC}) / (n + 1). A pool of 300 whose first AUC
    is its largest and over the AUC floor. Read against the other 299 its p is 1/300, under
    0.005 and a clean rejection; read against all 300 it counts itself, 2/301, and is marginal.
    With Test A marginal and Test B weak, Test C alone makes §7.2's class, so the replicate is a
    positive verdict only when it is left out of its own pool."""
    pool = [0.60] + [0.40 + 0.0001 * i for i in range(299)]
    row = {**_hand(a_p=0.01, auc=0.60), "test_b_p": 0.30}
    assert 1 / 300 < 0.005 < 2 / 301 and 0.60 > tree.AUC_FLOOR
    own = driver.let_through([row], pool, null_cell=True, n_eggs=30)
    other = driver.let_through([row], pool, null_cell=False, n_eggs=30)
    assert own["third"] == tree._rate(1, 1) and other["third"] == tree._rate(0, 1)


def _upper_tail(k: int, n: int, p: float) -> float:
    """P(X ≥ k) for X ~ Binomial(n, p): one less the terms below k, which are few and finite."""
    return 1.0 - float(sum(math.comb(n, j) * p**j * (1 - p) ** (n - j) for j in range(k)))


@pytest.mark.parametrize(("n", "most"), [(4_000, 31), (2_000, 18)])
def test_the_most_a_null_cell_may_let_through_is_the_docstring_s(n: int, most: int) -> None:
    """Oracle: the binomial upper tail against 0.005, from its terms. The line holds at the
    docstring's count and not at one more."""
    held = driver.null_line(tree._rate(most, n))
    over = driver.null_line(tree._rate(most + 1, n))
    assert held["met"] is True and over["met"] is False
    assert held["upper_tail"] == pytest.approx(_upper_tail(most, n, 0.005), rel=1e-9)
    assert _upper_tail(most, n, 0.005) >= 0.01 > _upper_tail(most + 1, n, 0.005)
    assert held["let_through"] == tree._rate(most, n) and held["bound"] == 0.005


# --- the lines -----------------------------------------------------------------------------------


def _parts(**changed: tuple[int, int]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Every cell's shares at its line's target, by hand, with the named cells replaced.

    An even effect triggers on 1 of 20 under the candidate, a carrier on 18 of 20, and a null
    cell lets 2 of 40 through.
    """
    gates: dict[str, Any] = {}
    passed: dict[str, Any] = {}
    for name in NAMES:
        count, n = changed.get(name, (1, 20) if name in driver.EVEN else (18, 20))
        gates[name] = {reading: tree._rate(0, 20) for reading in READINGS}
        if name not in driver.NULLS:
            gates[name]["third"] = tree._rate(count, n)
        count, n = changed.get(name, (2, 40))
        passed[name] = {reading: tree._rate(0, 40) for reading in READINGS}
        if name in driver.NULLS:
            passed[name]["third"] = tree._rate(count, n)
    return gates, passed


def test_every_line_holds_at_its_target_and_none_one_replicate_short() -> None:
    """Fourteen lines. An even effect may trigger on 1 of 20 and not on 2; a carrier must
    trigger on 18 of 20 and not 17; a null cell of 40 may let 2 through and not 3, whose tail
    against 0.005 is 0.001."""
    read = driver.lines(*_parts())
    assert (read["held"], read["drawn"]) == (14, 14)
    assert set(read["even"]) == set(driver.EVEN) and set(read["carried"]) == set(driver.CARRIERS)
    assert set(read["null"]) == set(driver.NULLS)
    for name in NAMES:
        short = (2, 20) if name in driver.EVEN else (17, 20) if name in driver.CARRIERS else (3, 40)
        missed = driver.lines(*_parts(**{name: short}))
        assert (missed["held"], missed["drawn"]) == (13, 14), name
    assert _upper_tail(2, 40, 0.005) >= 0.01 > _upper_tail(3, 40, 0.005)


def test_the_lines_read_the_candidate_and_no_other_reading() -> None:
    """Every other reading triggers on nothing and lets nothing through in ``_parts``: a line
    read on one of them would miss every carrier."""
    gates, passed = _parts()
    for name in driver.CARRIERS:
        gates[name]["half"] = tree._rate(0, 20)
    assert driver.lines(gates, passed)["held"] == 14


def test_a_cell_the_gate_applies_to_on_no_rejection_holds_no_line() -> None:
    gates, passed = _parts(window=(0, 0), egg_04=(0, 0))
    read = driver.lines(gates, passed)
    assert read["even"]["window"]["met"] is False and read["carried"]["egg_04"]["met"] is False
    assert read["held"] == 12


# --- the records ---------------------------------------------------------------------------------


def _auc(replicate: int) -> float:
    """The made-up AUC of a null replicate on which Test C ran."""
    return 0.45 + 0.0001 * replicate


def _replicate(
    null_positives: int = 1,
    *,
    benchmark_rejections: int | None = None,
    every: int | None = None,
) -> Any:
    """A made-up replicate by cell, built so the readings read it differently.

    A null cell: its first ``null_positives`` reject cleanly near the floor and are robust; the
    next one rejects and loses a small window, or with ``every`` each later replicate that
    ``every`` divides does; the rest do not reject. With ``benchmark_rejections`` the thirty-egg
    null's first that many reject. It holds an AUC on the leading replicates its world names, as
    the real replicate does. An even effect: its first 5 near the floor, its next keeps four
    tenths, the rest well above the floor. A carrier: all but its first carried.
    """

    def fake(cell: int, replicate: int, **world: Any) -> dict[str, Any]:
        name = NAMES[cell]
        if name in driver.NULLS:
            auc = _auc(replicate) if replicate < world.get("c_leading", 0) else None
            if name == "null" and benchmark_rejections is not None:
                if replicate < benchmark_rejections:
                    return _hand(lost=("start+60s",), replicate=replicate, auc=auc)
                return _hand(a_p=0.30, replicate=replicate, auc=auc)
            if replicate < null_positives:
                return _hand(replicate=replicate, gate=NEAR_FLOOR, auc=auc)
            if replicate % every == 0 if every else replicate == null_positives:
                return _hand(lost=("start+60s",), replicate=replicate, auc=auc)
            return _hand(a_p=0.30, replicate=replicate, auc=auc)
        if name in driver.EVEN:
            gate = NEAR_FLOOR if replicate < 5 else THIN if replicate == 5 else SURVIVES
            return _hand(replicate=replicate, gate=gate)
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


def test_the_records_compose_into_the_three_lines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Shares by hand from ``_replicate``. Under a third an even effect triggers on none of its
    20 rejections and each carrier on 19 of 20: eleven lines held. Each null cell holds one
    positive verdict near the floor, which the candidate lets through: 1 of 40, a tail of 0.18,
    three held. Fourteen of fourteen. As registered the even effect triggers on 5 of 20, under a
    half on 1, and the registered gate lets none of the nulls' positives through."""
    monkeypatch.setattr(tree, "run_replicate", _replicate())
    design = _design()
    doc = driver.compose(_write_records(tmp_path, design), design, driver.SPEC)
    assert doc["commit"] == "c0ffee" and doc["seed"] == 2026111802
    assert doc["headline"] == "14 of the 14 lines held"
    assert doc["criteria"] == {"confirmed": True}
    read = doc["lines"]
    for name in driver.EVEN:
        assert read["even"][name]["triggered"] == tree._rate(0, 20)
        assert doc["gate"][name]["registered"] == tree._rate(5, 20)
        assert doc["gate"][name]["half"] == tree._rate(1, 20)
        assert doc["gate"][name]["quarter"] == tree._rate(0, 20)
    for name in driver.CARRIERS:
        assert read["carried"][name]["triggered"] == tree._rate(19, 20)
    for name in driver.NULLS:
        assert read["null"][name]["let_through"] == tree._rate(1, 40)
        assert read["null"][name]["upper_tail"] == pytest.approx(_upper_tail(1, 40, 0.005))
        assert doc["let_through"][name]["registered"] == tree._rate(0, 40)
    assert doc["eggs"] == {
        name: 10 if name.startswith("n10") else 65 if name.startswith("n65") else 12
        for name in NAMES
    }
    # at ten eggs four tenths is over half of what an even effect keeps; at sixty-five under it
    assert doc["gate"]["n10_window"]["scaled_half"] == tree._rate(0, 20)
    assert doc["gate"]["n65_window"]["scaled_half"] == tree._rate(1, 20)
    assert set(doc["cells"]) == {"registered", "third"}
    assert set(doc["cells"]["third"]) == set(NAMES)


def test_a_line_that_does_not_hold_is_counted_and_the_candidate_is_not_confirmed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The ten-egg carrier drawn as an even effect: the candidate triggers on none of its 20
    rejections, its line does not hold, and the other thirteen do."""
    honest = _replicate()

    def uncaught(cell: int, replicate: int, **kwargs: Any) -> dict[str, Any]:
        if NAMES[cell] == "n10_egg":
            return _hand(replicate=replicate, gate=SURVIVES)
        row: dict[str, Any] = honest(cell, replicate, **kwargs)
        return row

    monkeypatch.setattr(tree, "run_replicate", uncaught)
    design = _design()
    doc = driver.compose(_write_records(tmp_path, design), design, driver.SPEC)
    assert doc["headline"] == "13 of the 14 lines held"
    assert doc["criteria"] == {"confirmed": False}
    assert doc["lines"]["carried"]["n10_egg"]["met"] is False
    assert doc["lines"]["carried"]["n10_egg"]["triggered"] == tree._rate(0, 20)


def test_the_outcomes_follow_the_reading_of_the_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The even effect's five replicates near the floor read Outcome 7 as registered and Outcome
    1 under the candidate, which does not trigger on them. A carrier's 19 read Outcome 7 under
    both. A null cell's one positive verdict reads Outcome 7 as registered and Outcome 1 under
    the candidate: that is what line 3 counts."""
    monkeypatch.setattr(tree, "run_replicate", _replicate())
    design = _design()
    doc = driver.compose(_write_records(tmp_path, design), design, driver.SPEC)
    registered = doc["cells"]["registered"]["window"]["outcomes_enriched"]
    assert (registered["outcome_7"]["count"], registered["outcome_1"]["count"]) == (5, 15)
    assert doc["cells"]["third"]["window"]["outcomes_enriched"] == {"outcome_1": tree._rate(20, 20)}
    for gate in ("registered", "third"):
        carrier = doc["cells"][gate]["n10_egg"]["outcomes_enriched"]
        assert (carrier["outcome_7"]["count"], carrier["outcome_1"]["count"]) == (19, 1)
    null = {gate: doc["cells"][gate]["n65_null"]["outcomes_enriched"] for gate in doc["cells"]}
    assert null["registered"]["outcome_7"]["count"] == 1 and "outcome_1" not in null["registered"]
    assert null["third"]["outcome_1"]["count"] == 1 and "outcome_7" not in null["third"]
    assert null["third"]["outcome_3"]["count"] == 1


def test_test_d_s_reading_reaches_the_summaries_and_the_count_let_through(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With every reading of Test D taken as robust, a null cell's replicate that lost a small
    window is a positive verdict too: two let through, and no fragile signal."""
    monkeypatch.setattr(tree, "run_replicate", _replicate())
    design = _design()
    records = _write_records(tmp_path, design)
    honest = driver.compose(records, design, driver.SPEC)
    monkeypatch.setattr(driver, "robust", lambda row: True)
    lenient = driver.compose(records, design, driver.SPEC)
    for name in driver.NULLS:
        assert honest["let_through"][name]["third"] == tree._rate(1, 40)
        assert lenient["let_through"][name]["third"] == tree._rate(2, 40)
        assert "outcome_3" in honest["cells"]["third"][name]["outcomes_enriched"]
        assert "outcome_3" not in lenient["cells"]["third"][name]["outcomes_enriched"]


def test_a_count_s_null_is_read_leave_one_out_against_its_own_pool_and_no_other_cell_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Oracle: the pool each cell's summary is handed, by hand. A count's cells get its null's 40
    AUCs and the thirty-egg cells the tree run's 200; only a count's own null is read
    leave-one-out."""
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
    # 40-replicate cells are the three nulls: two read their own 40 leave-one-out, one the tree's.
    assert seen[40] == {(40, True), (200, False)}
    # 20-replicate cells: a count's cells against its null's 40, the rest against the tree's 200.
    assert seen[20] == {(40, False), (200, False)}
    assert doc["null_auc_counts"]["n65_egg"] == 40 and doc["null_auc_counts"]["egg_04"] == 200


def test_the_whole_table_composes_with_each_count_s_null_read_by_replicate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """At the run's own counts, which the smaller tables above do not reach. A part holds every
    tenth block of a cell, so a cell of more than ten blocks comes back from the records out of
    replicate order, and a count's null is five times as long as its pool.

    Oracle: by hand from ``_replicate``, a null replicate in twenty rejecting. Each count's null
    is handed to its summary in replicate order with the AUCs of its replicates 0 to 399, in
    order, as its pool. Every cell of a count reads 400 AUCs and the thirty-egg cells the tree
    run's 200. Under a third an even effect triggers on none and a carrier on 199 of 200; each
    null cell lets one positive verdict through. Fourteen of fourteen lines.
    """
    monkeypatch.setattr(tree, "run_replicate", _replicate(every=20))
    design = _design(dict(driver.REPLICATES))
    records = _write_records(tmp_path, design)
    real = tree.cell_summary
    handed: list[tuple[list[int], list[float]]] = []

    def spy(rows: Any, null_aucs: Any, **kwargs: Any) -> Any:
        if kwargs["null_cell"]:
            handed.append(([row["replicate"] for row in rows], list(null_aucs)))
        return real(rows, null_aucs, **kwargs)

    monkeypatch.setattr(tree, "cell_summary", spy)
    doc = driver.compose(records, design, driver.SPEC)
    # two null cells of their own count, each summarised under the registered gate and the candidate
    assert len(handed) == 4
    for replicates, aucs in handed:
        assert replicates == list(range(2_000))
        assert aucs == [_auc(r) for r in range(400)]
    assert doc["null_auc_counts"] == {name: 400 if name in driver.POOLS else 200 for name in NAMES}
    assert doc["replicates"] == dict(driver.REPLICATES)
    read = doc["lines"]
    assert doc["headline"] == "14 of the 14 lines held" and (read["held"], read["drawn"]) == (
        14,
        14,
    )
    assert read["even"]["n10_window"]["triggered"] == tree._rate(0, 800)
    assert doc["gate"]["n10_window"]["half"] == tree._rate(1, 800)
    assert read["carried"]["n65_year"]["triggered"] == tree._rate(199, 200)
    assert read["null"]["null"]["let_through"] == tree._rate(1, 4_000)
    assert read["null"]["n10_null"]["let_through"] == tree._rate(1, 2_000)


def test_the_instrument_s_checks_refuse_the_records(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A thirty-egg null rejecting in 12 of 40, a binomial p under 0.001 against 0.05, and a row
    whose stored gate verdict is not its effect sizes'."""
    design = _design()
    monkeypatch.setattr(tree, "run_replicate", _replicate(benchmark_rejections=12))
    with pytest.raises(ValueError):
        driver.compose(_write_records(tmp_path / "a", design), design, driver.SPEC)
    monkeypatch.setattr(tree, "run_replicate", _replicate(benchmark_rejections=2))
    driver.compose(_write_records(tmp_path / "b", design), design, driver.SPEC)
    wrong = _gate(3.0, {"single_egg": 2.5}, "triggered")
    honest = _replicate()

    def misread(cell: int, replicate: int, **kwargs: Any) -> dict[str, Any]:
        if NAMES[cell] == "n10_window" and replicate == 9:
            return _hand(replicate=replicate, gate=wrong)
        row: dict[str, Any] = honest(cell, replicate, **kwargs)
        return row

    monkeypatch.setattr(tree, "run_replicate", misread)
    with pytest.raises(ValueError):
        driver.compose(_write_records(tmp_path / "c", design), design, driver.SPEC)


# --- the steps -----------------------------------------------------------------------------------


def _main(monkeypatch: pytest.MonkeyPatch, *argv: str) -> int:
    monkeypatch.setattr(sys, "argv", ["study1_gate_share.py", *argv])
    code: int = driver.main()
    return code


def _plan(tmp_path: Path) -> Path:
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(_design()), encoding="utf-8")
    return plan


def test_the_count_step_counts_this_run_s_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Three null cells of 40 and eleven cells of 20, in blocks of five: 24 + 44 tasks."""
    assert _main(monkeypatch, "count", "--plan", str(_plan(tmp_path))) == 0
    assert capsys.readouterr().out.split() == ["68"]


def test_the_task_step_answers_for_all_four_driver_files(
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
    four = [
        "study1_gate_share.py",
        "study1_test_d_rule.py",
        "study1_tree_power.py",
        "study1_tree_stress.py",
    ]
    assert sorted(started) == four and sorted(ended) == four
    written = json.loads((out / "n65_window_r0000.json").read_text(encoding="utf-8"))
    assert written["provenance"]["git_head"] == "c0ffee"
    assert written["design_sha256"] == tree.design_digest(_design())


def test_the_compose_step_says_how_many_lines_held(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(tree, "run_replicate", _replicate())
    plan = _plan(tmp_path)
    records = _write_records(tmp_path, json.loads(plan.read_text(encoding="utf-8")))
    out = tmp_path / "share.json"
    args = ("compose", "--plan", str(plan), "--records", str(records), "--out", str(out))
    assert _main(monkeypatch, *args) == 0
    assert "14 of the 14 lines held" in capsys.readouterr().out
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["lines"]["held"] == 14 and doc["lines"]["drawn"] == 14
    with pytest.raises(SystemExit):
        _main(monkeypatch, *args)


def test_the_steps_refuse_another_run_s_plan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The stress run's plan is not this run's: its cells, seed and lines are other ones."""
    other = rule.design_record(
        PROFILES,
        SMALL_SET,
        replicates={name: 20 for name, _, _ in stress.CELLS},
        calendar_sha256=None,
        null=NULL,
        spec=stress.SPEC,
    )
    foreign = tmp_path / "stress.json"
    foreign.write_text(json.dumps(other), encoding="utf-8")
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
    decided): the full table is 2,200 tasks of 11,000 replicates, and a pilot of one is fourteen tasks."""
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
    assert capsys.readouterr().out.startswith("2200 tasks, 11000 replicates, 1 null AUCs")
    design = json.loads((tmp_path / "plan.json").read_text(encoding="utf-8"))
    _, geometry, replicates, aucs = rule.read_design(design, spec=driver.SPEC)
    assert (geometry, aucs) == (tree.REGISTERED, [0.61])
    assert replicates == dict(driver.REPLICATES)
    assert design["driver"] == "study1_gate_share"
    assert _main(monkeypatch, *args, "--out", str(tmp_path / "pilot.json"), "--pilot", "1") == 0
    assert capsys.readouterr().out.startswith("14 tasks, 14 replicates")
