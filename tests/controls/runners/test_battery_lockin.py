"""§9.4's lock-in decision (``gcpsig.controls.runners.battery_lockin``).

Oracles, by part:

- **The two stages**: 14 of 250, amendment 2026-11-26 (third entry)'s own count, and the period
  harness's constant.
- **Cell names**: the central harness's own ``Cell`` names, the ones its records are filed under.
- **A null's assertion**: the harness's own record of §7.7's rules at α, on replicates it drew.
- **The composition rule**: compositions worked by hand.
- **The procedure**: records built by hand, each branch of amendment 2026-11-30 (second entry) and
  2026-12-04 walked, its owed runs and its verdict read against the rule's text.
- **A power cell's stratum** (amendment 2026-12-21): compositions worked by hand, the lock-in
  geometry's strata (``docs/alternatives_diagnostics.md`` 2026-12-21), and the ladder run without
  the stop, whose verdict the amendment says the amended one locks.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import sys
from collections.abc import Iterable, Mapping
from fractions import Fraction
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from gcpsig.alternatives import event_category as ec
from gcpsig.controls.runners import battery_lockin as bl
from gcpsig.paths.polynomial_feature import POLYNOMIAL_FEATURE_DIGEST
from gcpsig.registered import PROVISIONAL_MINIMUMS

_SCRIPTS = Path(__file__).parents[3] / "scripts"
FAMILIES = ("Mindsong", "Orion", "PEAR_portable")
CATEGORIES = ("diffuse_onset", "low_broadcast", "synchronous_broadcast")
TESTS = tuple(bl.SECTIONS)
P = dict(PROVISIONAL_MINIMUMS)


def _harness() -> ModuleType:
    name = "study1_battery_calibration"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, _SCRIPTS / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _row(
    r: int,
    minimums: Mapping[str, int],
    consistent: Iterable[str] = (),
    *,
    fallback: Iterable[str] = (),
) -> dict[str, Any]:
    """A replicate's row: ``consistent`` tests read consistent at α, ``fallback`` ones at 0.0125."""
    at_alpha, at_fallback = set(consistent), set(fallback)
    return {
        "replicate": r,
        "minimums": dict(minimums),
        "levels": {
            str(bl.LEVEL): {t: "consistent" if t in at_alpha else "not_supported" for t in TESTS},
            str(bl.FALLBACK_LEVEL): {
                t: "consistent" if t in at_fallback else "not_supported" for t in TESTS
            },
        },
    }


def _cell(
    test: str, k: int, minimums: Mapping[str, int], *, n: int = 400, k_fallback: int | None = None
) -> list[dict[str, Any]]:
    """A power cell: its test consistent in the first ``k`` replicates (at 0.0125, ``k_fallback``)."""
    kf = k if k_fallback is None else k_fallback
    return [
        _row(r, minimums, [test] if r < k else [], fallback=[test] if r < kf else [])
        for r in range(n)
    ]


def _null(asserted: int, minimums: Mapping[str, int], *, n: int = 250) -> list[dict[str, Any]]:
    """A null: §6.9.4 consistent, so §7.7's rule 1 names a mechanism, in ``asserted`` replicates."""
    return [
        _row(r, minimums, ["timing_archive"] if r < asserted else [], fallback=[]) for r in range(n)
    ]


def _composition(*, units: int = 40) -> bl.Composition:
    """A geometry every stratum of which reaches the provisional minimums and the first step.

    Its strata are the ones the cells name (:data:`FAMILIES`, :data:`CATEGORIES`): a power cell's
    stratum is read on the composition (amendment 2026-12-21). Until then they were ``F0``… and
    ``c0``…, which no cell names, as only the count of strata reaching the minimums was read.
    """
    return bl.Composition(
        family_eggs={f: [5] * 60 for f in FAMILIES},
        category_events=dict.fromkeys(CATEGORIES, 150),
        unit_events=[100] * units,
    )


def _all_power(
    minimums: Mapping[str, int], k: int = 360, *, overrides: Mapping[tuple[str, str], int] = {}
) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """Every power cell on one reading at ``minimums``, each at ``k`` of 400 unless overridden."""
    out: dict[str, list[dict[str, Any]]] = {}
    for test in TESTS:
        for cell in bl.power_cells(test, FAMILIES, CATEGORIES):
            out[cell] = _cell(test, overrides.get((cell, "*"), k), minimums)
    return {bl.minimums_key(minimums): out}


def _with_nulls(
    records: dict[str, dict[str, dict[str, list[dict[str, Any]]]]],
    minimums: Mapping[str, int],
    asserted: int = 5,
    n: int = 250,
) -> None:
    for reading in bl.READINGS:
        cells = records.setdefault(reading, {}).setdefault(bl.minimums_key(minimums), {})
        for cell in bl.NULL_CELLS:
            cells[cell] = _null(asserted, minimums, n=n)


def _decide(records: Any, **kw: Any) -> bl.Decision:
    args: dict[str, Any] = {
        "composition": _composition(),
        "families": FAMILIES,
        "categories": CATEGORIES,
        "mask_family_passed": True,
        "kappa": Fraction(4, 5),
    }
    return bl.decide(records, **(args | kw))


def _passing(minimums: Mapping[str, int] = P) -> dict[str, Any]:
    records = {reading: _all_power(minimums) for reading in bl.READINGS}
    _with_nulls(records, minimums)
    return records


class TestTheConstants:
    def test_fourteen_of_250_pass_the_first_stage_and_fifteen_do_not(self) -> None:
        assert bl.stage_one_pass() == 14
        assert bl.upper_bound(14, 250) < 0.10 <= bl.upper_bound(15, 250)

    def test_the_fallback_level_is_alpha_over_four(self) -> None:
        assert bl.FALLBACK_LEVEL == 0.0125

    def test_the_cell_names_are_the_harness_s(self) -> None:
        cal = _harness()
        names = {c.name for c in cal.cells()}
        for test in TESTS:
            cells = bl.power_cells(test, cal.df.FAMILIES, ["diffuse_onset"])
            assert set(cells) <= names, test
        nulls = [cal.Cell("null").name] + [
            cal.Cell(kind, rate=rate).name
            for kind in cal.NULL_MISSING_KINDS
            for rate in cal.NULL_MISSING_RATES
        ]
        assert list(bl.NULL_CELLS) == nulls

    def test_one_ladder_step_is_the_amendment_s(self) -> None:
        raised = bl.raise_step(P, "device_family")
        assert raised["events_per_family"] == P["events_per_family"] + 10
        assert raised["eggs_per_family_per_event"] == P["eggs_per_family_per_event"] + 1
        assert {k: raised[k] for k in P if k not in bl.MINIMUM_KEYS["device_family"]} == {
            k: P[k] for k in P if k not in bl.MINIMUM_KEYS["device_family"]
        }
        assert (
            bl.raise_step(P, "population_density")["contributing_eggs"]
            == P["contributing_eggs"] + 5
        )
        assert bl.raise_step(P, "timing_archive") == P

    def test_the_verdict_echoes_section_9_4_s_constants(self) -> None:
        """The rule constants a verdict echoes (2026-12-06), which the lock-in gate and K's writer
        compare with this code's: §9.4's α and α/4, its 80% at 400 replicates, its 0.10 joint target
        over two stages of 250 and 2,000, the first stage's 14, §10's κ floor, and the provisional
        minimums the ladder starts from (amendment 2026-11-30, second entry)."""
        echo = bl.rule_constants()
        named = ("level", "fallback_level", "power_target", "power_replicates", "joint_fp_target")
        assert [echo[k] for k in named] == [0.05, 0.0125, 0.80, 400, 0.10]
        assert echo["null_stages"] == [250, 2_000] and echo["stage_one_pass"] == 14
        assert echo["kappa_floor"] == 0.6 and echo["start"] == P
        assert echo["kappa_floor_exact"] == "3/5"

    @pytest.mark.parametrize(
        "name",
        [
            "LEVEL",
            "FALLBACK_LEVEL",
            "POWER_TARGET",
            "POWER_REPLICATES",
            "JOINT_FP_TARGET",
            "NULL_STAGES",
            "STAGE_CONFIDENCE",
            "KAPPA_FLOOR",
            "KAPPA_FLOOR_EXACT",
            "SECTIONS",
            "MASK_SECTION",
            "MINIMUM_KEYS",
            "LADDER_STEP",
            "PROVISIONAL_MINIMUMS",
            "READINGS",
            "NULL_CELLS",
            "FAMILIES",
            "CATEGORIES",
            "GATE_GEOMETRY",
            "UNCLASSIFIABLE",
        ],
    )
    def test_each_constant_moved_alone_moves_the_echo(
        self, monkeypatch: pytest.MonkeyPatch, name: str
    ) -> None:
        """Each constant moved alone moves the echo: a verdict decided under another value of any
        of them echoes it, and is refused. Oracle: the echo before the move."""
        before = bl.rule_constants()
        value = getattr(bl, name)
        if isinstance(value, bool | int | float | Fraction):
            moved: Any = value / 2 if value else 1
        elif isinstance(value, str):
            moved = value + "-moved"
        elif isinstance(value, Mapping):
            moved = {**value, "moved": 1}
        else:
            moved = (*value, value[0])
        monkeypatch.setattr(bl, name, moved)
        assert bl.rule_constants() != before


class TestANullsAssertion:
    def test_it_is_the_harness_s_own_reading_of_section_7_7_at_alpha(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """On replicates the central harness drew, at α with nothing demoted, a replicate is
        asserted exactly where the harness's own record names a mechanism."""
        from datetime import UTC, datetime, timedelta

        cal = _harness()
        monkeypatch.setattr(cal, "N_BOOT", 200)
        fams = ("PEAR_portable",) * 4 + ("Mindsong",) * 4 + ("Orion",) * 4
        eggs = tuple(range(1, 13))
        units = tuple((e, 10.0 + e, 20.0) for e in eggs)
        cats = cal.assign_categories(list(range(40)), 5)
        t0 = datetime(2005, 1, 1, tzinfo=UTC)
        events = tuple(
            cal.EventSpec(i, t0 + timedelta(days=i), eggs, fams, units, cats[i]) for i in range(40)
        )
        g = cal.Geometry(
            "toy", events, {r: {u: 5.0 + 0.1 * u[0] for u in units} for r in cal.RADII_KM}
        )
        # Minimums low enough that every test has strata on the toy geometry: an underpowered test is
        # not quiet, and §7.7's rule 1 then names nothing whatever §6.9.4 reads.
        low = {
            "eggs_per_family_per_event": 2,
            "events_per_family": 5,
            "events_per_egg": 5,
            "contributing_eggs": 5,
            "events_per_category": 5,
        }
        seen = set()
        for cell, magnitude in (
            (cal.Cell("null"), 0.0),
            (cal.Cell("family", "Orion"), 0.6),
            # Under §4.2's null bar: since amendment 2026-12-09 (fourth entry) an event window
            # more than 30% null leaves the contrast, so at 0.5 every event left and none was named.
            (cal.Cell("missing_cell"), 0.2),
        ):
            for r in range(3):
                data = cal.simulate(g, 0, cell, magnitude, r, t_seconds=60)
                record = cal.evaluate(data, g, (0, cal.cell_slot(cell), r), minimums=low)
                named = record["attribution"]["mechanism"] is not None
                assert bl.asserted(record, bl.LEVEL, frozenset()) is named
                seen.add(named)
        assert seen == {True, False}, "the replicates did not reach both readings"

    def test_a_demoted_test_is_left_out(self) -> None:
        row = _row(0, P, ["timing_archive"])
        assert bl.asserted(row, bl.LEVEL, frozenset())
        assert not bl.asserted(row, bl.LEVEL, frozenset({"timing_archive"}))
        assert not bl.asserted(_row(0, P), bl.LEVEL, frozenset())


class TestAnUnreadReplicate:
    """A replicate whose §6.9.4 the harness could not compute (``timing_unread``). Oracle: the
    coordinator's ruling of 2026-12-09, no detection and no false positive, read against the same
    row unmarked, which §7.7's rules do read."""

    def _unread(self, consistent: Iterable[str]) -> dict[str, Any]:
        row = _row(0, P, consistent)
        for at in row["levels"].values():
            at["timing_archive"] = "unread"
        return row | {"timing_unread": True}

    def test_it_names_no_mechanism_where_the_same_row_unmarked_would(self) -> None:
        unread = self._unread(["device_family"])
        unmarked = {k: v for k, v in unread.items() if k != "timing_unread"}
        assert bl.asserted(unmarked, bl.LEVEL, frozenset())
        assert not bl.asserted(unread, bl.LEVEL, frozenset())

    def test_a_null_counts_it_and_reads_it_as_no_false_positive(self) -> None:
        rows = [self._unread(["device_family"]) | {"replicate": r} for r in range(250)]
        rate = bl.null_rate(rows, bl.LEVEL, frozenset())
        assert rate["count"] == 0 and rate["n"] == 250 and rate["timing_unread"] == 250

    def test_a_power_cell_reads_it_as_no_detection_and_counts_it(self) -> None:
        rows = [self._unread([]), _row(1, P, ["timing_archive"])]
        assert bl.cell_power(rows, "timing_archive", bl.LEVEL) == {
            "consistent": 1,
            "n": 2,
            "rate": 0.5,
            "timing_unread": 1,
        }


class TestTheComposition:
    def test_it_counts_families_categories_and_sited_eggs_by_hand(self) -> None:
        events = [
            {
                "families": ["A", "A", "B"],
                "units": [(1, 0.0, 0.0), None, (3, 1.0, 1.0)],
                "category": "x",
            },
            {
                "families": ["A", "B", "B"],
                "units": [(1, 0.0, 0.0), (4, 2.0, 2.0), (3, 1.0, 1.0)],
                "category": "y",
            },
            {"families": ["B"], "units": [(3, 1.0, 1.0)], "category": "x"},
        ]
        c = bl.composition_of(events)
        assert {k: sorted(v) for k, v in c.family_eggs.items()} == {"A": [1, 2], "B": [1, 1, 2]}
        assert c.category_events == {"x": 2, "y": 1}
        assert sorted(c.unit_events) == [1, 2, 3]

    def test_an_unclassifiable_event_counts_toward_no_category(self) -> None:
        events = [
            {"families": ["A"], "units": [None], "category": "x"},
            {"families": ["A"], "units": [None], "category": "unclassifiable"},
        ]
        assert bl.composition_of(events).category_events == {"x": 1}

    def test_section_6_9_1_needs_two_families_reaching_both_minimums(self) -> None:
        c = bl.Composition({"A": [4] * 30, "B": [4] * 30, "C": [3] * 99}, {}, [])
        assert not bl.underpowered_by_composition(c, "device_family", P)
        raised = bl.raise_step(P, "device_family")  # 5 eggs, 40 events
        assert bl.underpowered_by_composition(c, "device_family", raised)
        thirty = bl.Composition({"A": [4] * 29, "B": [4] * 30}, {}, [])
        assert bl.underpowered_by_composition(thirty, "device_family", P)

    def test_section_6_9_3_needs_two_categories_and_6_9_2_enough_units(self) -> None:
        c = bl.Composition({}, {"x": 30, "y": 30, "z": 10}, [30] * 20 + [29] * 5)
        assert not bl.underpowered_by_composition(c, "event_category", P)
        assert bl.underpowered_by_composition(
            c, "event_category", bl.raise_step(P, "event_category")
        )
        assert not bl.underpowered_by_composition(c, "population_density", P)
        assert bl.underpowered_by_composition(
            bl.Composition({}, {}, [30] * 19), "population_density", P
        )
        assert not bl.underpowered_by_composition(c, "timing_archive", P)


class TestTheProcedure:
    def test_with_nothing_read_it_owes_every_power_cell_on_both_readings(self) -> None:
        d = _decide({})
        assert d.verdict is None
        want = {
            (reading, cell)
            for reading in bl.READINGS
            for test in TESTS
            for cell in bl.power_cells(test, FAMILIES, CATEGORIES)
        }
        assert {(o.reading, o.cells[0]) for o in d.owed} == want
        assert {(o.kind, o.replicates, tuple(sorted(o.minimums.items()))) for o in d.owed} == {
            ("power", 400, tuple(sorted(P.items())))
        }

    def test_every_test_passing_locks_the_provisional_minimums_and_no_fallback(self) -> None:
        d = _decide(_passing())
        assert d.owed == () and d.verdict is not None
        v = d.verdict
        assert v["surviving_tests"] == ["§6.9.1", "§6.9.2", "§6.9.3", "§6.9.4", "§6.9.9"]
        assert v["minimums"] == P and v["fallback_adopted"] is False
        assert v["joint_false_positive_rate"] == pytest.approx(5 / 250)

    def test_section_6_9_9_follows_its_validation(self) -> None:
        v = _decide(_passing(), mask_family_passed=False).verdict
        assert v is not None and "§6.9.9" not in v["surviving_tests"]

    def test_the_readings_are_the_central_window_s_and_each_period_half_s(self) -> None:
        """Amendment 2026-12-09, first entry: "Each test's power is measured on each of Test A's
        three readings, the central window's and the period rule's two halves"."""
        assert bl.READINGS == ("central", "period_keep", "period_flip")
        assert bl.PERIOD_READINGS == {"keep": "period_keep", "flip": "period_flip"}
        # The harness streams stay two: both halves are drawn by the period harness, on one seed.
        # Its features are the polynomial form's, at the map's digest (amendment 2026-12-10, sixth
        # entry).
        assert bl.REGISTERED_ECHO == {
            "seeds": {r: bl.lock_seed(r) for r in ("central", "period")},
            "feature_form": "polynomial",
            "feature_digest": POLYNOMIAL_FEATURE_DIGEST,
        }

    def test_power_is_read_on_every_reading_and_every_cell(self) -> None:
        """Amendment 2026-12-09 (first entry): "a test is below 80% if it is on any reading": §6.9.3
        short on the sign-flipping half alone climbs, and the step is re-read on every reading."""
        records = _passing()
        cell = bl.power_cells("event_category", FAMILIES, CATEGORIES)[2]
        records["period_flip"][bl.minimums_key(P)][cell] = _cell("event_category", 319, P)
        d = _decide(records)
        raised = bl.raise_step(P, "event_category")
        assert d.verdict is None
        assert {(o.reading, o.cells[0]) for o in d.owed} == {
            (r, c)
            for r in bl.READINGS
            for c in bl.power_cells("event_category", FAMILIES, CATEGORIES)
        }
        assert all(o.minimums == raised for o in d.owed)

    def test_a_ladder_step_that_reaches_the_target_locks_its_minimums_and_re_reads_the_nulls(
        self,
    ) -> None:
        records = _passing()
        records["central"][bl.minimums_key(P)]["population"] = _cell("population_density", 300, P)
        raised = bl.raise_step(P, "population_density")
        for reading in bl.READINGS:
            records[reading][bl.minimums_key(raised)] = {
                "population": _cell("population_density", 330, raised)
            }
        d = _decide(records)
        assert d.verdict is None
        assert {(o.kind, o.cells[0]) for o in d.owed} == {("null", c) for c in bl.NULL_CELLS}
        assert all(o.minimums == raised and o.replicates == 250 for o in d.owed)
        _with_nulls(records, raised, asserted=3)
        v = _decide(records).verdict
        assert v is not None
        assert v["minimums"] == raised and "§6.9.2" in v["surviving_tests"]
        assert v["joint_false_positive_rate"] == pytest.approx(3 / 250)

    def test_a_test_the_composition_cannot_hold_is_demoted_and_left_out_of_the_rate(self) -> None:
        records = _passing()
        records["central"][bl.minimums_key(P)]["population"] = _cell("population_density", 300, P)
        thin = _composition(units=22)  # 20 contributing eggs now; 25 after a step is out of reach
        _with_nulls(records, P, asserted=0)
        v = _decide(records, composition=thin).verdict
        assert v is not None and "§6.9.2" not in v["surviving_tests"]
        assert "composition" in v["outcomes"]["§6.9.2"]
        assert v["minimums"] == P
        assert v["joint_at_alpha"]["demoted"] == ["population_density"]

    @pytest.mark.parametrize("reading", ["central", "period_keep", "period_flip"])
    def test_section_6_9_4_has_no_ladder(self, reading: str) -> None:
        """Amendment 2026-12-09 (first entry): §6.9.4, with no minimums, "is demoted as a whole"
        when either arm is below 80% on any reading: the outage arm short on one reading alone
        demotes it for every reading."""
        records = _passing()
        records[reading][bl.minimums_key(P)]["missing_outage"] = _cell("timing_archive", 100, P)
        v = _decide(records).verdict
        assert v is not None and "§6.9.4" not in v["surviving_tests"]
        assert v["outcomes"]["§6.9.4"].startswith("demoted")
        # §6.9.4 demoted, the nulls' §6.9.4 rejections no longer name a mechanism.
        assert v["joint_false_positive_rate"] == 0.0

    def test_a_null_above_fourteen_of_250_runs_on_to_2000(self) -> None:
        records = _passing()
        records["period_flip"][bl.minimums_key(P)]["missing_null_outage~r0.2"] = _null(15, P)
        d = _decide(records)
        assert d.verdict is None
        assert [(o.reading, o.cells, o.replicates) for o in d.owed] == [
            ("period_flip", ("missing_null_outage~r0.2",), 2_000)
        ]
        records["period_flip"][bl.minimums_key(P)]["missing_null_outage~r0.2"] = _null(
            150, P, n=2_000
        )
        v = _decide(records).verdict
        assert v is not None
        nulls = v["joint_at_alpha"]["nulls"]["period_flip"]["missing_null_outage~r0.2"]
        assert (nulls["count"], nulls["n"]) == (150, 2_000)
        # Amendment 2026-12-09 (first entry): the battery's rate is the largest of the three
        # readings', here the flip half's.
        assert v["joint_at_alpha"]["by_reading"] == {
            "central": pytest.approx(5 / 250),
            "period_keep": pytest.approx(5 / 250),
            "period_flip": pytest.approx(150 / 2_000),
        }
        assert v["joint_false_positive_rate"] == pytest.approx(150 / 2_000)

    def test_a_rate_above_the_target_adopts_the_fallback_reads_power_at_0_0125_and_re_estimates(
        self,
    ) -> None:
        records = _passing()
        for reading in bl.READINGS:
            cells = records[reading][bl.minimums_key(P)]
            # Each power cell keeps its power at 0.0125 but §6.9.3's on the period reading.
            for test in TESTS:
                for cell in bl.power_cells(test, FAMILIES, CATEGORIES):
                    low = reading == "period_flip" and test == "event_category"
                    cells[cell] = _cell(test, 360, P, k_fallback=200 if low else 360)
            cells["null"] = _null(300, P, n=2_000)
        d = _decide(records)
        raised = bl.raise_step(P, "event_category")
        assert d.verdict is None
        assert {(o.reading, o.cells[0], o.kind) for o in d.owed} == {
            (r, c, "power")
            for r in bl.READINGS
            for c in bl.power_cells("event_category", FAMILIES, CATEGORIES)
        }
        assert all(o.minimums == raised for o in d.owed)
        for reading in bl.READINGS:
            records[reading][bl.minimums_key(raised)] = {
                c: _cell("event_category", 360, raised, k_fallback=340)
                for c in bl.power_cells("event_category", FAMILIES, CATEGORIES)
            }
        _with_nulls(records, raised, asserted=0)
        v = _decide(records).verdict
        assert v is not None
        assert v["fallback_adopted"] is True
        assert v["joint_at_alpha"]["rate"] == pytest.approx(300 / 2_000)
        assert v["minimums"] == raised
        assert v["joint_under_fallback"]["level"] == bl.FALLBACK_LEVEL
        assert v["joint_false_positive_rate"] == 0.0

    def test_a_rate_still_above_the_target_under_the_fallback_is_recorded_as_such(self) -> None:
        records = _passing()
        for reading in bl.READINGS:
            for cell in bl.NULL_CELLS:
                rows = _null(400, P, n=2_000)
                for row in rows[:400]:
                    row["levels"][str(bl.FALLBACK_LEVEL)]["timing_archive"] = "consistent"
                records[reading][bl.minimums_key(P)][cell] = rows
        v = _decide(records).verdict
        assert v is not None and v["fallback_adopted"] is True
        assert v["joint_false_positive_rate"] == pytest.approx(0.2)
        assert v["joint_false_positive_target_met"] is False

    def test_a_final_kappa_below_0_6_demotes_section_6_9_3(self) -> None:
        v = _decide(_passing(), kappa=Fraction(11, 20)).verdict
        assert v is not None and "§6.9.3" not in v["surviving_tests"]
        assert "κ" in v["outcomes"]["§6.9.3"]
        assert (v["kappa"], v["kappa_exact"]) == (0.55, "11/20")

    @pytest.mark.parametrize(
        ("kappa", "demoted"),
        [(Fraction(3, 5), False), (Fraction(3, 5) - Fraction(1, 10**12), True)],
    )
    def test_the_floor_the_decision_reads_is_event_category_s_kappa_min_exactly(
        self, kappa: Fraction, demoted: bool
    ) -> None:
        """Oracle: Appendix A's one κ floor, "Inter-rater κ floor 0.6 (§6.9.3, §9.4)", declared as
        ``event_category.KAPPA_MIN``: §9.4 and §10 demote on a final κ *below* it, so 3/5 itself
        survives and any fraction under it does not, compared exactly (review round 10, I4)."""
        v = _decide(_passing(), kappa=kappa).verdict
        assert v is not None
        assert ("§6.9.3" not in v["surviving_tests"]) is demoted

    @pytest.mark.parametrize("kappa", [0.6, 0.5999999999999999, 0.8])
    def test_a_float_kappa_is_refused_and_not_compared(self, kappa: float) -> None:
        """A float κ at the floor can lie on either side of 3/5 (0.6 itself is below it), so the
        decision takes κ only as a fraction; the mirror is every exact case above."""
        with pytest.raises(TypeError):
            _decide(_passing(), kappa=kappa)

    @pytest.mark.parametrize("agreements", range(26, 42))
    def test_every_count_at_n_42_whose_kappa_is_three_fifths_keeps_section_6_9_3(
        self, agreements: int
    ) -> None:
        """Review round 10, I4: the lens's 16 cells. Oracle, worked by hand: at n = 42, κ = (n·a −
        b)/(n² − b) is 3/5 exactly when b = Σ n₁n₂ = 105a − 2646, for a from 26 to 41. Each is a
        κ at the floor, not below it: §6.9.3 survives. Three of them, (36, 1134), (40, 1554) and
        (41, 1659), read below 0.6 in the float formula that computed κ until 2026-12-09
        (``test_event_category``)."""
        kappa = ec.kappa_from_counts(42, agreements, 105 * agreements - 2646)
        assert kappa == Fraction(3, 5)
        v = _decide(_passing(), kappa=kappa).verdict
        assert v is not None and "§6.9.3" in v["surviving_tests"]
        assert v["outcomes"]["§6.9.3"] == "survives" and v["kappa_exact"] == "3/5"


def test_the_kappa_floor_is_bound_to_event_category_s_declaration() -> None:
    """Oracle: the source (``docs/testing_instructions.md`` §2.2a). Two equal floats prove nothing
    about where one came from, and the decision's floor was a re-typed 0.6 beside an unread
    ``event_category.KAPPA_MIN`` until 2026-12-06: a change to the declared value would have
    left the gate at the old one with every test green."""
    tree = ast.parse(Path(bl.__file__).read_text(encoding="utf-8"))
    (floor,) = [
        n
        for n in tree.body
        if isinstance(n, ast.AnnAssign) and ast.unparse(n.target) == "KAPPA_FLOOR"
    ]
    assert floor.value is not None and ast.unparse(floor.value) == "KAPPA_MIN"
    assert any(
        isinstance(n, ast.ImportFrom)
        and n.module == "gcpsig.alternatives.event_category"
        and any(a.name == "KAPPA_MIN" and a.asname is None for a in n.names)
        for n in tree.body
    )
    # The exact floor the decision compares on is the declared one's, read from its declaration
    # (round 10, I4): event_category's KAPPA_MIN_EXACT, itself the decimal 0.6 read exactly.
    (exact,) = [
        n
        for n in tree.body
        if isinstance(n, ast.AnnAssign) and ast.unparse(n.target) == "KAPPA_FLOOR_EXACT"
    ]
    assert exact.value is not None and ast.unparse(exact.value) == "KAPPA_MIN_EXACT"
    assert bl.KAPPA_FLOOR_EXACT == Fraction(3, 5) == Fraction(str(ec.KAPPA_MIN))


class TestTheRowsReadAreTheSameReplicates:
    def test_rows_out_of_order_or_at_other_minimums_are_refused(self) -> None:
        rows = _cell("population_density", 1, P, n=3)
        bl.checked_rows(rows, P, "x")
        with pytest.raises(ValueError):
            bl.checked_rows([rows[1], rows[0], rows[2]], P, "x")
        with pytest.raises(ValueError):
            bl.checked_rows(rows, bl.raise_step(P, "population_density"), "x")

    def test_decide_refuses_a_cell_whose_rows_are_not_its_replicates(self) -> None:
        records = _passing()
        rows = records["central"][bl.minimums_key(P)]["population"]
        rows[0], rows[1] = rows[1], rows[0]
        with pytest.raises(ValueError):
            _decide(records)


class TestTheBoundaries:
    """Each line of the rule at its edge, where the amendments' words decide: "at least 80%",
    "14 or fewer of 250", and "exceeds 0.10"."""

    def test_320_of_400_reaches_the_target_and_319_does_not(self) -> None:
        for k, reached in ((320, True), (319, False)):
            records = _passing()
            for reading in bl.READINGS:
                records[reading][bl.minimums_key(P)]["population"] = _cell(
                    "population_density", k, P
                )
            d = _decide(records)
            assert (d.verdict is not None) is reached
            if not reached:
                assert {o.cells[0] for o in d.owed} == {"population"}

    def test_14_of_250_stops_at_the_first_stage_and_15_runs_on(self) -> None:
        for k, stops in ((14, True), (15, False)):
            records = _passing()
            records["central"][bl.minimums_key(P)]["null"] = _null(k, P)
            d = _decide(records)
            assert (d.verdict is not None) is stops
            if stops:
                null = d.verdict["joint_at_alpha"]["nulls"]["central"]["null"]  # type: ignore[index]
                assert (null["count"], null["n"]) == (14, 250)

    def test_a_rate_of_exactly_0_10_keeps_the_rules_and_one_more_adopts_the_fallback(self) -> None:
        for k, adopted in ((200, False), (201, True)):
            records = _passing()
            records["period_keep"][bl.minimums_key(P)]["null"] = _null(k, P, n=2_000)
            v = _decide(records).verdict
            assert v is not None
            assert v["joint_at_alpha"]["rate"] == pytest.approx(k / 2_000)
            assert v["fallback_adopted"] is adopted


class TestTheFallbackLadderStartsWhereTheTestStands:
    def test_under_the_fallback_a_raised_test_is_read_from_its_locked_minimums(self) -> None:
        """§6.9.2 climbs one step at α; under the fallback it is read at that step's minimums
        first, not back at the provisional ones (amendment 2026-11-30: it "climbs on from the
        minimums it holds")."""
        records = _passing()
        for reading in bl.READINGS:
            records[reading][bl.minimums_key(P)]["population"] = _cell("population_density", 300, P)
        raised = bl.raise_step(P, "population_density")
        for reading in bl.READINGS:
            records[reading][bl.minimums_key(raised)] = {
                "population": _cell("population_density", 360, raised)
            }
        _with_nulls(records, raised, asserted=0)
        for reading in bl.READINGS:
            records[reading][bl.minimums_key(raised)]["null"] = _null(300, raised, n=2_000)
        v = _decide(records).verdict
        assert v is not None and v["fallback_adopted"] is True
        under = [s for s in v["power"]["population_density"] if s["level"] == bl.FALLBACK_LEVEL]
        assert under and under[0]["minimums"] == raised


#: The lock-in geometry's strata at ladder steps 0 to 20 (``docs/alternatives_diagnostics.md``
#: 2026-12-21): its third family holds 185 events with four of its eggs, 4 of them with five; its
#: third category 13 events against 199 and 122.
_PEAR, _SHORT = FAMILIES[2], CATEGORIES[2]
_LOCK_IN_GEOMETRY = bl.Composition(
    family_eggs={FAMILIES[0]: [15] * 467, FAMILIES[1]: [15] * 467, _PEAR: [4] * 181 + [5] * 4},
    category_events={CATEGORIES[0]: 199, CATEGORIES[1]: 122, _SHORT: 13},
    unit_events=[100] * 40,
)


class TestAPowerCellsStratum:
    """Amendment 2026-12-21 (§9.4, "A power cell's stratum"): §6.9.1 and §6.9.3 are demoted at the
    first step at which, on the geometry's composition, the stratum one of their power cells
    injects into does not reach the minimums, before power is read and at either level.

    Oracles: compositions worked by hand; and the amendment's claim that the verdict is the
    unamended ladder's but for its reasons and steps, read by running the ladder without the stop.
    """

    def test_a_family_short_of_its_events_or_of_its_eggs_is_named_though_two_others_reach(
        self,
    ) -> None:
        cells = bl.power_cells("device_family", ("A", "B", "C"), ())
        events = bl.Composition({"A": [4] * 30, "B": [4] * 30, "C": [4] * 29}, {}, [])
        assert not bl.underpowered_by_composition(events, "device_family", P)
        assert bl.stratum_under_minimums(events, "device_family", cells, P) == "family:C"
        raised = bl.raise_step(P, "device_family")  # 5 eggs, 40 events
        eggs = bl.Composition({"A": [5] * 40, "B": [5] * 40, "C": [4] * 99}, {}, [])
        assert not bl.underpowered_by_composition(eggs, "device_family", raised)
        assert bl.stratum_under_minimums(eggs, "device_family", cells, raised) == "family:C"
        # At the minimums exactly, every family reaches them.
        assert bl.stratum_under_minimums(eggs, "device_family", cells, P) is None

    def test_a_category_short_of_its_events_is_named_though_two_others_reach(self) -> None:
        cells = bl.power_cells("event_category", (), ("x", "y", "z"))
        short = bl.Composition({}, {"x": 30, "y": 30, "z": 29}, [])
        assert not bl.underpowered_by_composition(short, "event_category", P)
        assert bl.stratum_under_minimums(short, "event_category", cells, P) == "category:z"
        held = bl.Composition({}, {"x": 30, "y": 30, "z": 30}, [])
        assert bl.stratum_under_minimums(held, "event_category", cells, P) is None

    def test_a_stratum_the_composition_does_not_hold_is_short_and_the_first_short_cell_is_named(
        self,
    ) -> None:
        c = bl.Composition({"A": [4] * 30}, {"y": 30}, [])
        families = ("family:A", "family:B", "family:C")
        assert bl.stratum_under_minimums(c, "device_family", families, P) == "family:B"
        categories = ("category:x", "category:y")
        assert bl.stratum_under_minimums(c, "event_category", categories, P) == "category:x"

    def test_section_6_9_2_s_cell_and_6_9_4_s_arms_are_confined_to_no_stratum(self) -> None:
        empty = bl.Composition({}, {}, [])
        for test in ("population_density", "timing_archive"):
            cells = bl.power_cells(test, FAMILIES, CATEGORIES)
            assert bl.stratum_under_minimums(empty, test, cells, P) is None

    @pytest.mark.parametrize(
        ("test", "cell"),
        [
            ("device_family", _PEAR),
            ("device_family", "family:"),
            ("event_category", f"family:{_PEAR}"),
            ("network", "network"),
        ],
    )
    def test_a_cell_not_named_for_its_stratum_or_a_test_not_primary_is_refused(
        self, test: str, cell: str
    ) -> None:
        with pytest.raises(ValueError):
            bl.stratum_under_minimums(_composition(), test, (cell,), P)

    def test_section_6_9_3_with_a_category_under_the_minimums_is_demoted_before_power_is_read(
        self,
    ) -> None:
        """The lock-in geometry's §6.9.3: its third category holds 13 events, against 30."""
        assert not bl.underpowered_by_composition(_LOCK_IN_GEOMETRY, "event_category", P)
        owed = _decide({}, composition=_LOCK_IN_GEOMETRY).owed
        assert owed and not any(o.cells[0].startswith("category:") for o in owed)
        records = _passing()
        for reading in bl.READINGS:
            records[reading][bl.minimums_key(P)][f"category:{_SHORT}"] = _cell(
                "event_category", 2, P
            )
        v = _decide(records, composition=_LOCK_IN_GEOMETRY).verdict
        assert v is not None and "§6.9.3" not in v["surviving_tests"]
        assert v["outcomes"]["§6.9.3"].startswith("demoted")
        assert v["power"]["event_category"] == [
            {"minimums": P, "level": bl.LEVEL, "stratum_under_minimums": f"category:{_SHORT}"}
        ]
        assert v["minimums"] == P
        assert v["joint_at_alpha"]["demoted"] == ["event_category"]

    def test_section_6_9_1_short_at_step_0_is_demoted_where_a_family_falls_short_unread(
        self,
    ) -> None:
        """The lock-in geometry's §6.9.1: short at step 0 on the sign-flipping half alone; at step 1
        its third family holds 4 events with five of its eggs, against 40, while two families
        reach. Step 1's power is not owed, and the test keeps the minimums it started from."""
        records = _passing()
        records["period_flip"][bl.minimums_key(P)][f"family:{_PEAR}"] = _cell("device_family", 1, P)
        raised = bl.raise_step(P, "device_family")
        assert not bl.underpowered_by_composition(_LOCK_IN_GEOMETRY, "device_family", raised)
        d = _decide(records, composition=_LOCK_IN_GEOMETRY)
        assert d.owed == () and d.verdict is not None
        steps = d.verdict["power"]["device_family"]
        assert [s["minimums"] for s in steps] == [P, raised]
        assert steps[0]["reached"] is False
        assert steps[1]["stratum_under_minimums"] == f"family:{_PEAR}"
        assert "§6.9.1" not in d.verdict["surviving_tests"]
        assert d.verdict["outcomes"]["§6.9.1"].startswith("demoted")
        assert d.verdict["minimums"] == P

    def test_under_the_fallback_a_step_whose_stratum_falls_short_demotes_the_test(self) -> None:
        """§6.9.1 survives at α; the fallback, adopted, reads it below the target at 0.0125, and at
        the next step its third family falls short: demoted under the fallback, step 1 unread."""
        records = _passing()
        for reading in bl.READINGS:
            cells = records[reading][bl.minimums_key(P)]
            cells[f"family:{_PEAR}"] = _cell("device_family", 360, P, k_fallback=200)
            cells["null"] = _null(300, P, n=2_000)
        d = _decide(records, composition=_LOCK_IN_GEOMETRY)
        assert d.owed == () and d.verdict is not None
        v = d.verdict
        assert v["fallback_adopted"] is True
        under = [s for s in v["power"]["device_family"] if s["level"] == bl.FALLBACK_LEVEL]
        assert [s.get("stratum_under_minimums") for s in under] == [None, f"family:{_PEAR}"]
        assert under[0]["reached"] is False
        assert "§6.9.1" not in v["surviving_tests"] and v["minimums"] == P
        # The geometry's third category demotes §6.9.3 at α; §6.9.1 survives there, and falls under
        # the fallback.
        assert v["joint_at_alpha"]["demoted"] == ["event_category"]
        assert v["joint_under_fallback"]["demoted"] == ["device_family", "event_category"]

    def test_the_verdict_is_the_unamended_ladder_s_but_for_its_reasons_and_steps(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The amendment's claim: §6.9.3's third category reads at the false-positive rate at every
        step, so the ladder without the stop climbs to the step at which the composition demotes
        it (130 events a category, step 10), and both lock the same minimums, the same surviving
        tests and the same rates."""
        records = _passing()
        minimums = dict(P)
        while not bl.underpowered_by_composition(_LOCK_IN_GEOMETRY, "event_category", minimums):
            for reading in bl.READINGS:
                cells = records[reading].setdefault(bl.minimums_key(minimums), {})
                for cell in bl.power_cells("event_category", FAMILIES, CATEGORIES):
                    k = 2 if cell == f"category:{_SHORT}" else 360
                    cells[cell] = _cell("event_category", k, minimums)
            minimums = bl.raise_step(minimums, "event_category")
        assert minimums["events_per_category"] == 130
        amended = _decide(records, composition=_LOCK_IN_GEOMETRY).verdict
        monkeypatch.setattr(bl, "stratum_under_minimums", lambda *args: None)
        unamended = _decide(records, composition=_LOCK_IN_GEOMETRY).verdict
        assert amended is not None and unamended is not None
        assert len(amended["power"]["event_category"]) == 1
        # Ten steps read, steps 0 to 9, and the eleventh demoted by the composition.
        assert len(unamended["power"]["event_category"]) == 11
        assert unamended["power"]["event_category"][-1]["underpowered"] is True
        for key in (
            "surviving_tests",
            "minimums",
            "fallback_adopted",
            "joint_false_positive_rate",
            "joint_false_positive_target_met",
            "joint_at_alpha",
            "joint_under_fallback",
        ):
            assert amended[key] == unamended[key], key
        for name, outcome in amended["outcomes"].items():
            assert outcome.startswith("demoted") == unamended["outcomes"][name].startswith(
                "demoted"
            ), name
        assert {k: v for k, v in amended["power"].items() if k != "event_category"} == {
            k: v for k, v in unamended["power"].items() if k != "event_category"
        }


def _with_twins(
    records: dict[str, Any], minimums: Mapping[str, int], nulls: Mapping[str, list[Any]]
) -> dict[str, Any]:
    """``records`` with each reading's unthinned twin: every power cell at 360 of 400, and each
    null its gate row's twin unless ``nulls`` gives its rows, by cell, on every twin."""
    key = bl.minimums_key(minimums)
    out = dict(records)
    for twin in bl.UNTHINNED_READINGS.values():
        cells = {**_all_power(minimums)[key]}
        for cell in bl.NULL_CELLS:
            cells[cell] = nulls.get(cell, _null(0, minimums))
        out[twin] = {key: cells}
    return out


class TestTheUnthinnedNulls:
    """§9.4, Geometry (amendment 2026-12-10, fifth entry): "every power cell's 400 and each null's
    first 250, none of them running a second stage, and reported beside it, each null's rate with
    its count and its exact one-sided 99% upper bound".

    Oracle: the amendment's text, and for the bound SciPy's exact binomial interval, whose two-sided
    98% upper end is the one-sided 99% bound, computed by another route than ``upper_bound``'s
    beta quantile."""

    @staticmethod
    def _run_on() -> tuple[dict[str, Any], dict[str, Any]]:
        """A verdict whose sign-flipping half's outage null ran on to 2,000 (15 of its first 250)."""
        records = _passing()
        records["period_flip"][bl.minimums_key(P)]["missing_null_outage~r0.2"] = _null(
            150, P, n=2_000
        )
        verdict = _decide(records).verdict
        assert verdict is not None
        gate = verdict["joint_at_alpha"]["nulls"]["period_flip"]["missing_null_outage~r0.2"]
        assert gate["n"] == 2_000
        return records, verdict

    def test_a_null_the_gate_ran_on_is_read_over_its_first_250_only(self) -> None:
        """The twin's 2,000 rows assert in 3 of the first 250 and in every one after: read over
        2,000 the rate would be 1,753/2,000; over the first 250 it is 3/250."""
        records, verdict = self._run_on()
        rows = [
            _row(r, P, ["timing_archive"] if r < 3 or r >= 250 else [], fallback=[])
            for r in range(2_000)
        ]
        owed, report = bl.unthinned_report(
            _with_twins(records, P, {"missing_null_outage~r0.2": rows}), verdict
        )
        assert owed == () and report is not None
        entry = report["joint_at_alpha"]["nulls"]["period_flip"]["missing_null_outage~r0.2"]
        assert (entry["count"], entry["n"], entry["rate"]) == (3, 250, 3 / 250)
        assert report["joint_at_alpha"]["by_reading"]["period_flip"] == 3 / 250

    @pytest.mark.parametrize("k", [0, 3, 14, 250])
    def test_each_null_carries_its_count_and_its_exact_one_sided_99_bound(self, k: int) -> None:
        from scipy.stats import binomtest

        records = _passing()
        verdict = _decide(records).verdict
        assert verdict is not None
        _, report = bl.unthinned_report(_with_twins(records, P, {"null": _null(k, P)}), verdict)
        assert report is not None
        expected = 1.0 if k == 250 else binomtest(k, 250).proportion_ci(0.98, "exact").high
        for reading in bl.READINGS:
            entry = report["joint_at_alpha"]["nulls"][reading]["null"]
            assert (entry["count"], entry["n"]) == (k, 250)
            assert entry["upper_bound"] == pytest.approx(expected, rel=1e-9)

    def test_a_twin_short_of_250_owes_250_not_the_gate_s_2000(self) -> None:
        records, verdict = self._run_on()
        owed, report = bl.unthinned_report(
            _with_twins(records, P, {"missing_null_outage~r0.2": _null(0, P, n=200)}), verdict
        )
        assert report is None
        assert {(o.reading, o.kind, o.cells, o.replicates) for o in owed} == {
            (twin, "null", ("missing_null_outage~r0.2",), 250)
            for twin in bl.UNTHINNED_READINGS.values()
        }

    def test_a_report_over_more_than_250_is_named_and_one_at_250_is_not(self) -> None:
        records = _passing()
        verdict = _decide(records).verdict
        assert verdict is not None
        _, report = bl.unthinned_report(_with_twins(records, P, {}), verdict)
        assert report is not None
        assert bl.unthinned_null_failures(report) == []
        for n in (2_000, 251, 249, 250.0, None):
            edited = json.loads(json.dumps(report))
            edited["joint_at_alpha"]["nulls"]["central"]["null"]["n"] = n
            assert len(bl.unthinned_null_failures(edited)) == 1, n
        assert bl.unthinned_null_failures(None) != []


class TestTheRecordsFeatureForm:
    """Amendment 2026-12-10, sixth entry: every record states the form and the map's digest, and
    one verdict is read in one form. Oracle: the rows' own fields, by hand."""

    @staticmethod
    def _records(*stated: dict[str, Any]) -> dict[str, Any]:
        rows = [{**_row(i, P), **s} for i, s in enumerate(stated)]
        return {"central": {bl.minimums_key(P): {"null": rows[:1], "population": rows[1:]}}}

    def test_one_form_is_echoed(self) -> None:
        poly = {"feature_form": "polynomial", "feature_digest": POLYNOMIAL_FEATURE_DIGEST}
        assert bl.records_feature_form(self._records(poly, poly, poly)) == poly

    def test_rows_stating_none_read_as_none(self) -> None:
        assert bl.records_feature_form(self._records({}, {})) == {
            "feature_form": None,
            "feature_digest": None,
        }

    @pytest.mark.parametrize(
        "other",
        [
            {"feature_form": "iisignature", "feature_digest": None},
            {"feature_form": "polynomial", "feature_digest": "0" * 64},
            {},
        ],
    )
    def test_two_forms_are_refused(self, other: dict[str, Any]) -> None:
        poly = {"feature_form": "polynomial", "feature_digest": POLYNOMIAL_FEATURE_DIGEST}
        with pytest.raises(ValueError):
            bl.records_feature_form(self._records(poly, other))
