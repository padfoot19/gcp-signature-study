"""The driver that reads §6.8.6's rule of a third on the sliver's and the validation's arms.

Oracles, by block:

- **The design**: the registered plan (§6.8.6, Appendix A) and the sliver run's arms, by hand.
- **The recorded counts**: the three tables of ``docs/phase6_diagnostics.md`` 2026-10-30, read
  from the document itself.
- **The two readings**: §6.8.6 as amended 2026-11-19 (second entry), "R_s < 1/3", and as it stood,
  "ES_without_s < the §9.2 clean-rejection threshold", on effect sizes chosen by hand.
- **The lines**: the driver's docstring, at each bar and one count either side of it.
- **Part V's row**: production's own report of the same replicate.
"""

from __future__ import annotations

import importlib.util
import json
import math
import re
import sys
from dataclasses import asdict, replace
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from gcpsig.config import RNG_SEED
from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.genuineness import SubsetFamily
from gcpsig.controls.genuineness_control import carrier_triggered
from gcpsig.controls.runners.genuineness_validation import (
    VALIDATION_STREAMS,
    ValidationPlan,
    validation_replicate,
)

_ROOT = Path(__file__).parents[3]
_PATH = _ROOT / "scripts" / "study1_gate_third_arms.py"
_MODULES = ("study1_gate_third_arms", "study1_genuineness_sliver", "study1_tree_power")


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
FLOOR = 2.5866e-4

#: The validation's plan at a size a test can draw: 24 events of 60 s on 12 eggs.
TINY = ValidationPlan(
    es_floor=1.0,
    c_phi=0.5,
    rho=0.3,
    carrier_delta_sigma=6.0,
    m_events=24,
    n_baseline_per_event=1,
    T_seconds=60,
    n_eggs=12,
    n_years=4,
)


# --- the design ----------------------------------------------------------------------------------


def test_part_v_is_the_registered_plan_under_a_seed_of_its_own() -> None:
    """Oracle: §6.8.6's gate-validation and Appendix A's row, by hand; the 2026-08-24 threshold
    and c. Only the seed is not the control's, so its streams are not the ones drawn, and the
    feature form, which is the one the 2026-11-19 run computed in (s1-measure-pins)."""
    plan = asdict(driver.PLAN)
    # The run's own size and line, 200 an arm holding in 190, the registered read on 2026-11-19;
    # the plan echoes the two-stage count it was given since amendment 2026-11-30 (third entry).
    assert (driver.VALIDATION_REPLICATES, driver.PASS_COUNT) == (200, 190)
    assert plan == {
        "es_floor": 2.5866e-4,
        "c_phi": 0.5,
        "rho": 2.0 * rho_window_equivalent(30, 900.0),
        "carrier_delta_sigma": 0.1,
        "count": {
            "first": 200,
            "pass_at": 197,
            "fail_at": 181,
            "second": 1900,
            "second_pass_at": 1805,
        },
        # §9.2's geometry: M = 467 since the owner's decision of 2026-12-08 (item 20 (a)), 465 from
        # amendment 2026-11-30 (third entry), the nominal 450 before.
        "m_events": 467,
        "n_baseline_per_event": 10,
        "T_seconds": 900,
        "n_eggs": 30,
        "depth": 5,
        "sub_window_tau": 3,
        "n_years": 16,
        "seed": 2026111901,
        # The 2026-11-19 run computed the §5.1 feature through iisignature, and the measurement is
        # pinned to it; the registered plan's form is the polynomial one since amendment
        # 2026-12-10 (sixth entry).
        "feature_form": "iisignature",
    }
    assert driver.SEED != RNG_SEED
    registered = asdict(ValidationPlan(es_floor=2.5866e-4, c_phi=0.5))
    assert registered["feature_form"] == "polynomial"
    assert {k for k in plan if plan[k] != registered[k]} == {"seed", "feature_form"}


def test_the_arms_the_lines_are_drawn_on() -> None:
    """Oracle: the 2026-10-30 entry's tables. Four uniform arms with an effect, five sliver arms,
    and six egg arms; the null arm has no line."""
    assert driver.UNIFORM_ARMS == (
        "uniform_rho_star",
        "uniform_rho_w",
        "uniform_1.5_rho_w",
        "uniform_2_rho_w",
    )
    assert driver.SLIVER_ARMS == (
        "sliver_30_rho_w",
        "sliver_60_rho_w",
        "sliver_120_rho_w",
        "sliver_0.2",
        "sliver_0.6",
    )
    assert driver.EGG_ARMS == (
        "uniform_2_rho_w",
        "carrier_0.02",
        "carrier_0.05",
        "carrier_0.1",
        "carrier_0.2",
        "carrier_0.5",
    )
    assert (driver.WINDOW_REPLICATES, driver.EGG_REPLICATES) == (200, 20)
    assert (driver.EVEN_MAX, driver.CARRIER_MIN) == (0.05, 0.90)


#: The first cell of each row of the 2026-10-30 entry's tables, and the arm it is.
_UNIFORM_ROWS = {
    r"ρ\*": "uniform_rho_star",  # noqa: RUF001
    "ρ_w": "uniform_rho_w",  # noqa: RUF001
    "1.5ρ_w": "uniform_1.5_rho_w",  # noqa: RUF001
    "2ρ_w": "uniform_2_rho_w",  # noqa: RUF001
}
_SLIVER_ROWS = {
    "ρ = 30ρ_w in 15 windows": "sliver_30_rho_w",  # noqa: RUF001
    "60ρ_w": "sliver_60_rho_w",  # noqa: RUF001
    "120ρ_w": "sliver_120_rho_w",  # noqa: RUF001
    "ρ = 0.2": "sliver_0.2",  # noqa: RUF001
    "ρ = 0.6": "sliver_0.6",  # noqa: RUF001
}
_EGG_ROWS = {
    "uniform at 2ρ_w": "uniform_2_rho_w",  # noqa: RUF001
    "carrier, δ = 0.02 SD": "carrier_0.02",
    "δ = 0.05": "carrier_0.05",
    "δ = 0.1": "carrier_0.1",
    "δ = 0.2": "carrier_0.2",
    "δ = 0.5": "carrier_0.5",
}


def _recorded_entry() -> str:
    text = (_ROOT / "docs" / "phase6_diagnostics.md").read_text(encoding="utf-8")
    start = text.index("## 2026-10-30 — §6.8.6's instrumental sliver chosen on integrity")
    return text[start : text.index("\n## ", start + 1)]


def _table_rows(entry: str, labels: dict[str, str]) -> dict[str, list[str]]:
    """Return each labelled row's cells after the arm and the ES median."""
    found: dict[str, list[str]] = {}
    for line in entry.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if line.startswith("|") and cells[0] in labels:
            assert labels[cells[0]] not in found, f"{cells[0]} is in the entry twice"
            found[labels[cells[0]]] = cells[2:]
    assert set(found) == set(labels.values()), "a row of the recorded table was not found"
    return found


def _count(cell: str, cleared: int) -> int:
    match = re.fullmatch(r"(\d+) of (\d+)", cell)
    assert match is not None and int(match[2]) == cleared, cell
    return int(match[1])


def test_the_recorded_counts_are_the_2026_10_30_entry_s_tables() -> None:
    """Oracle: ``docs/phase6_diagnostics.md`` 2026-10-30, read here from the document. A count
    mistyped into the driver would report rows drawn again as a new draw."""
    entry = _recorded_entry()
    windows: dict[str, dict[str, int]] = {"null": {"cleared": 1}}
    assert "and 1 of 200 clears the floor" in entry
    keys = ("sliver", "worst_year", "leverage_15", "leverage_45", "global_decile")
    for arm, cells in _table_rows(entry, _UNIFORM_ROWS).items():
        cleared = int(cells[0])
        windows[arm] = {
            "cleared": cleared,
            **{key: _count(cell, cleared) for key, cell in zip(keys, cells[1:], strict=True)},
        }
    for arm, cells in _table_rows(entry, _SLIVER_ROWS).items():
        cleared = int(cells[0])
        windows[arm] = {
            "cleared": cleared,
            "sliver": _count(cells[1], cleared),
            "half": _count(cells[2], cleared),
        }
    eggs: dict[str, dict[str, int]] = {}
    for arm, cells in _table_rows(entry, _EGG_ROWS).items():
        cleared = int(cells[0])
        eggs[arm] = {"cleared": cleared, "min_other": _count(cells[2], cleared)}
        if cells[1] != "—":
            eggs[arm]["carrier"] = _count(cells[1], cleared)
    assert windows == {arm: dict(cell) for arm, cell in driver.RECORDED["windows"].items()}
    assert eggs == {arm: dict(cell) for arm, cell in driver.RECORDED["eggs"].items()}


# --- the two readings ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("left", "full", "third", "floor"),
    [
        pytest.param(
            2.0, 10.0, True, False, id="2 floors left of 10: under a third, over the floor"
        ),
        pytest.param(0.9, 1.5, False, True, id="0.9 left of 1.5: over a third, under the floor"),
        pytest.param(0.2, 3.0, True, True, id="under both"),
        pytest.param(2.5, 3.0, False, False, id="over both"),
        pytest.param(1.0, 3.0, False, False, id="exactly a third, exactly at the floor"),
        pytest.param(math.nextafter(1.0, 0.0), 3.0, True, True, id="one ulp under each"),
        pytest.param(-0.1, 3.0, True, True, id="a negative effect left"),
    ],
)
def test_a_removal_under_each_reading_on_effect_sizes_by_hand(
    left: float, full: float, third: bool, floor: bool
) -> None:
    """In floors, with the floor at 1. A third of 3.0 is 1.0 exactly in float64."""
    assert driver.under("third", left, full=full, floor=1.0) is third
    assert driver.under("floor", left, full=full, floor=1.0) is floor


def test_the_cut_is_production_s_and_an_unknown_reading_is_refused() -> None:
    """Oracle: 0.30 left of 1 triggers at a third and would not at a quarter; 0.40 survives and
    would not at a half."""
    assert driver.under("third", 0.30, full=1.0, floor=0.1)
    assert not driver.under("third", 0.40, full=1.0, floor=0.1)
    with pytest.raises(ValueError):
        driver.under("half", 0.3, full=1.0, floor=0.1)


def _window_row(arm: str, r: int, full: float, **left: float | None) -> dict[str, Any]:
    return {"arm": arm, "r": r, "full": full, **left}


def test_counts_are_of_replicates_at_or_above_the_floor_under_each_reading() -> None:
    """By hand, with the floor at 1: five replicates, one under the floor, one exactly at it."""
    rows = [
        _window_row("a", 0, 10.0, sliver=2.0, worst_year=9.0),  # third only, on the sliver
        _window_row("a", 1, 1.5, sliver=1.4, worst_year=0.9),  # floor only, on the year
        _window_row("a", 2, 1.0, sliver=0.2, worst_year=0.9),  # at the floor: both, the sliver
        _window_row("a", 3, 0.9, sliver=0.0, worst_year=0.0),  # under the floor: not read
        _window_row("a", 4, -0.5, sliver=-0.6, worst_year=-0.7),  # negative: not read
    ]
    cell = driver.subset_counts(rows, ("sliver", "worst_year"), floor=1.0)["a"]
    assert (cell["n"], cell["cleared"], cell["negative"]) == (5, 3, 1)
    assert cell["sliver"] == {"third": 2, "floor": 1}
    assert cell["worst_year"] == {"third": 0, "floor": 2}
    assert cell["gate"] == {"third": 2, "floor": 2}


def test_a_removal_an_arm_does_not_draw_is_left_out_and_so_is_its_gate() -> None:
    """A uniform arm has no half-flagged sliver, and an egg arm no window subset."""
    rows = [_window_row("u", 0, 3.0, sliver=2.9, half=None, worst_year=2.8)]
    cell = driver.subset_counts(rows, ("sliver", "half", "worst_year"), floor=1.0)["u"]
    assert "half" not in cell and cell["gate"] == {"third": 0, "floor": 0}
    eggs = [{"arm": "c", "r": 0, "full": 3.0, "carrier": 0.1, "min_other": 3.1}]
    cell = driver.subset_counts(eggs, ("carrier", "min_other"), floor=1.0)["c"]
    assert cell["carrier"] == {"third": 1, "floor": 1}
    assert "gate" not in cell


# --- the lines -----------------------------------------------------------------------------------


def _windows(even: tuple[int, int], carried: tuple[int, int]) -> dict[str, dict[str, Any]]:
    """Counts with each uniform arm at ``even`` and each sliver arm at ``carried``, (count, n)."""
    cells: dict[str, dict[str, Any]] = {}
    for arm in driver.UNIFORM_ARMS:
        cells[arm] = {"cleared": even[1], "gate": {"third": even[0], "floor": 0}}
    for arm in driver.SLIVER_ARMS:
        cells[arm] = {"cleared": carried[1], "sliver": {"third": carried[0], "floor": 0}}
    return cells


def _validation(survived: int, held: int) -> dict[str, dict[str, Any]]:
    return {
        "uniform": {"third": {"survived": survived, "carrier_held": 0}},
        "carrier": {"third": {"survived": 0, "carrier_held": held}},
    }


def test_eleven_lines_are_drawn_and_all_hold_at_their_bars() -> None:
    """Oracle: the docstring. 1 of 20 is 0.05, 18 of 20 is 0.90, and 190 of 200 is the
    validation's own pass count."""
    drawn = driver.lines(_windows((1, 20), (18, 20)), _validation(190, 190))
    assert (drawn["held"], drawn["drawn"]) == (11, 11)
    assert set(drawn["even"]) == set(driver.UNIFORM_ARMS)
    assert set(drawn["carried"]) == set(driver.SLIVER_ARMS)
    assert drawn["validation"]["uniform"] == {"count": 190, "n": 200, "met": True}


@pytest.mark.parametrize(
    ("even", "carried", "survived", "held", "lost"),
    [
        pytest.param((2, 20), (18, 20), 190, 190, 4, id="an even arm at 0.10"),
        pytest.param((1, 20), (17, 20), 190, 190, 5, id="a sliver arm at 0.85"),
        pytest.param((1, 20), (18, 20), 189, 190, 1, id="the uniform arm one short"),
        pytest.param((1, 20), (18, 20), 190, 189, 1, id="the carrier arm one short"),
        pytest.param((0, 0), (18, 20), 190, 190, 4, id="no even replicate at the floor"),
        pytest.param((1, 20), (0, 0), 190, 190, 5, id="no sliver replicate at the floor"),
    ],
)
def test_a_line_one_count_past_its_bar_or_with_nothing_to_read_is_not_held(
    even: tuple[int, int], carried: tuple[int, int], survived: int, held: int, lost: int
) -> None:
    drawn = driver.lines(_windows(even, carried), _validation(survived, held))
    assert drawn["held"] == 11 - lost


# --- part V's row --------------------------------------------------------------------------------


def _tiny_floor() -> float:
    """A floor both arms' effects clear on these seeds."""
    return 0.5 * min(
        validation_replicate(TINY, "uniform", 0).es_full,
        validation_replicate(TINY, "carrier", 0).es_full,
    )


def _check_row(row: dict[str, Any], plan: ValidationPlan, replicate: int) -> None:
    """A row against production's report of the same replicate, and the floor reading by hand."""
    report = validation_replicate(plan, row["arm"], replicate)
    assert (row["r"], row["es_full"], row["es_floor"]) == (replicate, report.es_full, plan.es_floor)
    assert row["verdict"] == report.verdict.value
    assert row["carrier_held"] is carrier_triggered(report)
    eggs = {s.name: s.es_without for s in report.subsets if s.family is SubsetFamily.SINGLE_EGG}
    assert row["carrier_es"] == eggs["egg-0"]
    assert row["min_other_egg"] == min(v for name, v in eggs.items() if name != "egg-0")
    admissible = [s for s in report.subsets if s.is_admissible()]
    worst = min(admissible, key=lambda s: s.es_without)
    assert min(row["lowest_admissible"].values()) == worst.es_without
    if report.es_full < plan.es_floor:
        assert (row["floor_verdict"], row["floor_trigger"]) == ("not_applicable", None)
    elif worst.es_without < plan.es_floor:
        assert (row["floor_verdict"], row["floor_trigger"]) == ("triggered", worst.name)
    else:
        assert (row["floor_verdict"], row["floor_trigger"]) == ("survived", None)


def test_a_row_is_production_s_report_of_that_replicate_read_both_ways() -> None:
    """Oracle: ``validation_replicate`` and ``carrier_triggered`` on the same replicate, and the
    floor reading by hand from the report's subsets."""
    plan = replace(TINY, es_floor=_tiny_floor())
    rows = driver.validation_rows(1, plan=plan)
    assert [row["arm"] for row in rows] == list(VALIDATION_STREAMS)
    for row in rows:
        _check_row(row, plan, 1)
    carrier = rows[1]
    assert carrier["verdict"] == "triggered" and carrier["trigger"] == "egg-0"
    assert carrier["carrier_held"] is True


def test_a_row_holds_the_floor_reading_where_it_is_not_the_rule_s() -> None:
    """A floor at nine tenths of the uniform arm's effect: its worst removal leaves over a third,
    so the rule survives, and leaves the effect under that floor, which the row records with the
    subset's name."""
    full = validation_replicate(TINY, "uniform", 0).es_full
    plan = replace(TINY, es_floor=0.9 * full)
    uniform = driver.validation_rows(0, plan=plan)[0]
    _check_row(uniform, plan, 0)
    assert (uniform["verdict"], uniform["floor_verdict"]) == ("survived", "triggered")
    assert uniform["trigger"] is None and uniform["floor_trigger"] is not None


def test_a_trigger_that_is_not_the_carrier_s_is_not_a_carrier_held() -> None:
    """A tenth of the uniform effect over a floor near zero. On replicate 3 the full effect is
    noise and removals take it below zero: the gate triggers, and not on one egg alone."""
    plan = replace(TINY, rho=0.1 * TINY.rho, es_floor=1e-12)
    uniform = driver.validation_rows(3, plan=plan)[0]
    _check_row(uniform, plan, 3)
    assert uniform["verdict"] == "triggered"
    assert uniform["carrier_held"] is False


def test_the_rows_follow_the_plan_s_seed() -> None:
    """Oracle: the seed is the measurement's own, so another seed is another draw."""
    plan = replace(TINY, es_floor=_tiny_floor())
    here = driver.validation_rows(0, plan=plan)
    again = driver.validation_rows(0, plan=plan)
    other = driver.validation_rows(0, plan=replace(plan, seed=plan.seed + 1))
    strip = [{k: v for k, v in row.items() if k != "cpu_s"} for row in here]
    assert strip == [{k: v for k, v in row.items() if k != "cpu_s"} for row in again]
    assert [row["es_full"] for row in other] != [row["es_full"] for row in here]


def _v_row(
    arm: str,
    r: int,
    *,
    full: float,
    carrier: float,
    other: float,
    year: float | None = None,
    verdict: str,
    floor_verdict: str,
    held: bool,
) -> dict[str, Any]:
    """A part V row by hand, in floors: one carrier egg's removal, the best other egg's, a year's."""
    year = full if year is None else year
    lowest = {"single_egg": min(carrier, other), "calendar_year": year, "integrity_sliver": full}
    names = {"single_egg": "egg-0" if carrier <= other else "egg-7", "calendar_year": "year-3"}
    worst = min(("single_egg", "calendar_year"), key=lambda k: lowest[k])
    return {
        "arm": arm,
        "r": r,
        "es_full": full,
        "es_floor": 1.0,
        "verdict": verdict,
        "trigger": names[worst] if verdict == "triggered" else None,
        "carrier_held": held,
        "floor_verdict": floor_verdict,
        "floor_trigger": names[worst] if floor_verdict == "triggered" else None,
        "carrier_es": carrier,
        "min_other_egg": other,
        "lowest_admissible": lowest,
        "robustness": {},
        "cpu_s": 0.0,
    }


def test_the_validation_s_counts_under_both_readings_on_rows_by_hand() -> None:
    """In floors. The carrier arm's four rows: held under both; held by the rule though another
    egg is under the floor; triggered on a year, so not the carrier; under the floor, no verdict."""
    rows = [
        _v_row(
            "uniform",
            0,
            full=4.0,
            carrier=3.7,
            other=3.6,
            verdict="survived",
            floor_verdict="survived",
            held=False,
        ),
        _v_row(
            "uniform",
            1,
            full=1.2,
            carrier=1.1,
            other=0.9,
            verdict="survived",
            floor_verdict="triggered",
            held=False,
        ),
        _v_row(
            "carrier",
            0,
            full=9.0,
            carrier=0.1,
            other=9.2,
            verdict="triggered",
            floor_verdict="triggered",
            held=True,
        ),
        _v_row(
            "carrier",
            1,
            full=2.0,
            carrier=0.1,
            other=0.9,
            verdict="triggered",
            floor_verdict="triggered",
            held=True,
        ),
        _v_row(
            "carrier",
            2,
            full=9.0,
            carrier=1.0,
            other=9.2,
            year=0.5,
            verdict="triggered",
            floor_verdict="triggered",
            held=False,
        ),
        _v_row(
            "carrier",
            3,
            full=0.8,
            carrier=0.0,
            other=0.9,
            verdict="not_applicable",
            floor_verdict="not_applicable",
            held=False,
        ),
    ]
    counts = driver.validation_counts(rows)
    assert counts["uniform"]["third"] == {
        "triggered": 0,
        "survived": 2,
        "not_applicable": 0,
        "carrier_held": 0,
    }
    assert counts["uniform"]["floor"]["triggered"] == 1
    assert counts["carrier"]["third"] == {
        "triggered": 3,
        "survived": 0,
        "not_applicable": 1,
        "carrier_held": 2,
    }
    # against the floor the second row does not hold: another egg's removal leaves 0.9 floors
    assert counts["carrier"]["floor"]["carrier_held"] == 1


@pytest.mark.parametrize(
    "change",
    [
        {"verdict": "survived"},
        {"floor_verdict": "survived"},
        {"carrier_held": False},
        {"es_full": 0.5},
    ],
)
def test_a_row_whose_stored_reading_is_not_its_effect_sizes_is_refused(
    change: dict[str, Any],
) -> None:
    row = _v_row(
        "carrier",
        0,
        full=9.0,
        carrier=0.1,
        other=9.2,
        verdict="triggered",
        floor_verdict="triggered",
        held=True,
    )
    driver.validation_counts([row])
    with pytest.raises(ValueError):
        driver.validation_counts([{**row, **change}])


# --- the whole table -----------------------------------------------------------------------------


def _recorded_rows(part: str, replicates: int, keys: tuple[str, ...]) -> list[dict[str, Any]]:
    """Rows of the run's own size that give the recorded counts against the floor.

    A replicate at the floor has a full effect of two floors. A removal counted under the floor
    leaves half a floor, a quarter of the effect; one not counted leaves 1.9 floors.
    """
    rows = []
    for arm, cell in driver.RECORDED[part].items():
        for r in range(replicates):
            cleared = r < cell["cleared"]
            row: dict[str, Any] = {"arm": arm, "r": r, "full": (2.0 if cleared else 0.5) * FLOOR}
            for key in keys:
                row[key] = (0.5 if r < cell[key] else 1.9) * FLOOR if key in cell else None
            if part == "windows" and row["worst_year"] is None:
                row["worst_year"] = 1.9 * FLOOR
            rows.append(row)
    return rows


def _full_validation(survived: int = 200, held: int = 200) -> list[dict[str, Any]]:
    rows = []
    for r in range(200):
        ok = r < survived
        rows.append(
            _v_row(
                "uniform",
                r,
                full=4.0,
                carrier=3.7 if ok else 0.4,
                other=3.6,
                verdict="survived" if ok else "triggered",
                floor_verdict="survived" if ok else "triggered",
                held=not ok,
            )
        )
        ok = r < held
        rows.append(
            _v_row(
                "carrier",
                r,
                full=9.0,
                carrier=0.1 if ok else 8.8,
                other=9.2,
                verdict="triggered" if ok else "survived",
                floor_verdict="triggered" if ok else "survived",
                held=ok,
            )
        )
    return rows


def _sets() -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    return (
        _recorded_rows("windows", 200, driver.WINDOW_KEYS),
        _recorded_rows("eggs", 20, ("carrier", "min_other")),
        _full_validation(),
    )


def test_the_run_s_own_table_composes_and_its_lines_follow_the_counts() -> None:
    """The real sizes: 2,000 window rows, 120 egg rows, 400 validation rows. The rows are made to
    give the recorded counts, so a removal under the floor leaves a quarter of the effect and is
    under a third too. By hand then: the uniform arms at ρ* and ρ_w trigger in 38 of 92 and 28 of
    163 and lose their lines, the other two hold, every sliver arm holds, and so do the
    validation's two."""
    windows, eggs, validation = _sets()
    assert (len(windows), len(eggs), len(validation)) == (2000, 120, 400)
    doc = driver.compose(windows, eggs, validation)
    assert doc["recorded_2026_10_30"] == {"reproduced": True, "differences": []}
    assert doc["windows"]["uniform_rho_star"]["gate"] == {"third": 38, "floor": 38}
    even = {arm: line["met"] for arm, line in doc["lines"]["even"].items()}
    assert even == {
        "uniform_rho_star": False,
        "uniform_rho_w": False,
        "uniform_1.5_rho_w": True,
        "uniform_2_rho_w": True,
    }
    assert all(line["met"] for line in doc["lines"]["carried"].values())
    assert doc["lines"]["carried"]["sliver_30_rho_w"] == {"count": 186, "n": 187, "met": True}
    assert (doc["lines"]["held"], doc["lines"]["drawn"]) == (9, 11)
    assert (doc["seed"], doc["floor"], doc["pass_count"]) == (2026111901, FLOOR, 190)
    json.dumps(doc)


def test_rows_that_do_not_give_the_recorded_counts_are_named_a_new_draw() -> None:
    windows, eggs, validation = _sets()
    moved = next(r for r in windows if r["arm"] == "sliver_60_rho_w" and r["r"] == 199)
    moved["sliver"] = 0.5 * FLOOR
    doc = driver.compose(windows, eggs, validation)
    assert doc["recorded_2026_10_30"]["reproduced"] is False
    assert doc["recorded_2026_10_30"]["differences"] == [
        "sliver_60_rho_w sliver: 199 against the recorded 198"
    ]


def test_the_recorded_counts_are_compared_with_the_floor_reading_s() -> None:
    """Oracle: the 2026-10-30 entry counted removals under the floor. By hand: an arm whose
    sliver is under the floor twice and under a third once."""
    counts = {"a": {"cleared": 3, "sliver": {"third": 1, "floor": 2}}}
    assert driver.recorded_differences(counts, {"a": {"cleared": 3, "sliver": 2}}) == []
    assert driver.recorded_differences(counts, {"a": {"cleared": 3, "sliver": 1}}) == [
        "a sliver: 2 against the recorded 1"
    ]
    assert driver.recorded_differences(counts, {"a": {"cleared": 4}, "b": {"cleared": 0}}) == [
        "a cleared: 3 against the recorded 4",
        "b cleared: None against the recorded 0",
    ]


def test_the_validation_s_lines_are_decided_on_its_own_counts() -> None:
    windows, eggs, _ = _sets()
    doc = driver.compose(windows, eggs, _full_validation(survived=189, held=190))
    assert doc["lines"]["validation"]["uniform"] == {"count": 189, "n": 200, "met": False}
    assert doc["lines"]["validation"]["carrier"] == {"count": 190, "n": 200, "met": True}
    assert doc["validation"]["uniform"]["third"]["triggered"] == 11


@pytest.mark.parametrize("which", [0, 1, 2])
@pytest.mark.parametrize("fault", ["missing", "twice", "stray"])
def test_a_set_that_is_not_each_arm_s_replicates_once_is_refused(which: int, fault: str) -> None:
    """Oracle: the run's size. A short set read as a smaller one would move every share."""
    sets = list(_sets())
    rows = sets[which]
    if fault == "missing":
        rows.pop()
    elif fault == "twice":
        rows.append(dict(rows[0]))
    else:
        rows.append({**rows[0], "arm": "an arm of another run"})
    with pytest.raises(ValueError):
        driver.compose(*sets)


# --- the steps -----------------------------------------------------------------------------------


def test_the_validation_step_writes_each_replicate_once_and_takes_up_where_it_stopped(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Through ``main``, at the tiny plan: two replicates are four rows, and a second call for
    three adds the third replicate alone."""
    monkeypatch.setattr(driver, "PLAN", replace(TINY, es_floor=_tiny_floor()))
    out = tmp_path / "V.jsonl"
    monkeypatch.setattr(sys, "argv", ["x", "validation", "--out", str(out), "--replicates", "2"])
    assert driver.main() == 0
    first = [json.loads(line) for line in out.read_text().splitlines()]
    assert sorted((row["arm"], row["r"]) for row in first) == [
        ("carrier", 0),
        ("carrier", 1),
        ("uniform", 0),
        ("uniform", 1),
    ]
    monkeypatch.setattr(sys, "argv", ["x", "validation", "--out", str(out), "--replicates", "3"])
    assert driver.main() == 0
    rows = [json.loads(line) for line in out.read_text().splitlines()]
    assert rows[:4] == first and sorted(row["r"] for row in rows[4:]) == [2, 2]
    expected = driver.validation_rows(0, plan=driver.PLAN)
    drawn = sorted((r for r in rows if r["r"] == 0), key=lambda r: r["arm"], reverse=True)
    assert [r["es_full"] for r in drawn] == [r["es_full"] for r in expected]


def test_the_read_step_writes_the_document_and_refuses_to_write_over_one(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = {}
    for name, rows in zip(("windows", "eggs", "validation"), _sets(), strict=True):
        paths[name] = tmp_path / f"{name}.jsonl"
        paths[name].write_text("\n".join(json.dumps(row) for row in rows) + "\n")
    out = tmp_path / "arms.json"
    argv = ["x", "read", "--out", str(out)]
    for name, path in paths.items():
        argv += [f"--{name}", str(path)]
    monkeypatch.setattr(sys, "argv", argv)
    assert driver.main() == 0
    assert json.loads(out.read_text())["lines"]["held"] == 9
    assert "9 of the 11 lines held; part S is the recorded rows" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        driver.main()
