"""Tests for §6.8.6's period arm (``gcpsig.controls.runners.genuineness_validation_period``).

Oracles, by block:

- **The registered read**: §6.8.6's period-arm paragraph and Appendix A's row (amendment
  2026-11-30, third entry), typed here by hand.
- **The draws**: the period floors' spread at twice its multiple, bit for bit, for the uniform
  half; for the carrier half, each egg's mean z over many seconds against the 0.1-SD shift §6.8.6
  names (a fixed seed, read at four standard errors).
- **The egg removal**: the §5.1 feature recomputed here from the network z-series aggregated by
  hand over the other eggs (the central arm's path, which its own test pins to the ``Window``
  path), and the block sums by their definition, a schedule's tiles summed.
- **A replicate**: a strong effect in each half on a reduced calendar through production's rule
  and gate, at B = 200 with a stated reason; the gate's floor and statistic through a carrying half
  forced at the call site.
- **The task table and the count**: the two-stage rule typed from the amendment, at the real
  counts (200 and 1,900 a half, 3,800 tasks) with planted rows (``period_arm_records``).
- **The verdict's audit**: each stored value against what its records give, each mutated.

Every replicate here runs at a reduced calendar and B = 200, below the pre-registered 10,000, with
``exploratory_reason`` saying so (CLAUDE.md: B = 1,000 is fine in unit tests, marked).
"""

from __future__ import annotations

import copy
import json
import re
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.config import RNG_SEED
from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.genuineness import ATTENUATION_CUT, GateVerdict
from gcpsig.controls.runners import aggregator
from gcpsig.controls.runners import genuineness_validation_period as gv
from gcpsig.controls.runners import period_floors as pf
from gcpsig.controls.runners._verdict import read_verdict_envelope, write_verdict
from gcpsig.controls.runners.genuineness_validation import TWO_STAGE, TwoStageCount
from gcpsig.mmd.permutation import ProtocolViolationError
from gcpsig.paths.features import subpath_expected_signature
from gcpsig.paths.polynomial_feature import POLYNOMIAL_FEATURE_DIGEST
from gcpsig.supervised import period_rule as pr
from tests.controls.runners import floors_records
from tests.controls.runners import period_arm_records as par

REASON = "unit test of §6.8.6's period arm on a reduced calendar"
_ROOT = Path(__file__).resolve().parents[3]


def _w(event_id: int, start: str, seconds: int) -> EventWindow:
    t = pd.Timestamp(start, tz="UTC")
    return EventWindow(event_id=event_id, start=t, end=t + pd.Timedelta(seconds=seconds))


#: Seven events over six years: one of two tiles, one shorter than a tile, one of two windows, and
#: one whose central window starts in the next year.
CALENDAR = [
    _w(1, "2003-03-01 10:00:00", 1_800),
    _w(2, "2005-04-01 12:00:00", 600),
    _w(3, "2007-05-01 08:00:00", 900),
    _w(3, "2007-05-01 20:00:00", 900),
    _w(4, "2009-12-31 23:50:00", 3_600),
    _w(5, "2011-06-01 08:00:00", 900),
    _w(6, "2013-06-01 08:00:00", 900),
    _w(7, "2013-09-01 08:00:00", 900),
]
EVENTS = pf.event_tiles(CALENDAR)
YEARS = gv.event_years(CALENDAR, EVENTS)

#: The reduced plan: twelve eggs (so an egg's share, 1/12, is admissible), B = 200, and effects far
#: above floors near zero.
TINY = gv.PeriodValidationPlan(
    floor_keep=1e-9,
    floor_flip=1e-9,
    c_phi=0.5,
    n_eggs=12,
    m_events=len(EVENTS),
    calendar_sha256="0" * 64,
    uniform_multiple=60.0,
    carrier_delta_sigma=1.0,
    n_permutations=200,
)


@pytest.fixture(scope="module")
def replicates() -> dict[str, dict[str, Any]]:
    """One replicate of each half on the reduced plan, drawn once for the module."""
    return {
        h: gv.run_replicate(EVENTS, YEARS, h, 0, TINY, exploratory_reason=REASON) for h in gv.HALVES
    }


# ------------------------------------------------------------------------------- the registered read


class TestTheRegisteredRead:
    def test_the_echo_is_the_amendment_s(self) -> None:
        """Oracle: §6.8.6's period arm and Appendix A's row, by hand: generator (ii) at 2ρ_w, a
        0.1-SD shift on one egg, B = 10,000, the count, L = 5 and τ_s = 3, the cut of a third; and
        amendment 2026-12-10 (sixth entry): its trials are drawn in memory, so the polynomial form
        at the map's digest."""
        assert gv.REGISTERED_ECHO == {
            "seed": RNG_SEED,
            "stream": 6_861,
            "uniform_multiple": 2.0,
            "carrier_delta_sigma": 0.1,
            "carrier_egg": 0,
            "n_permutations": 10_000,
            "count": {
                "first": 200,
                "pass_at": 197,
                "fail_at": 181,
                "second": 1900,
                "second_pass_at": 1805,
            },
            "depth": 5,
            "sub_window_tau": 3,
            "attenuation_cut": 1.0 / 3.0,
            "feature_form": "polynomial",
            "feature_digest": POLYNOMIAL_FEATURE_DIGEST,
        }
        assert aggregator.PREREGISTERED_DEFAULTS[gv.CONTROL_ID] == gv.REGISTERED_ECHO

    def test_a_plan_s_defaults_are_the_registered_construction(self) -> None:
        plan = replace(TINY, uniform_multiple=2.0, carrier_delta_sigma=0.1, n_permutations=10_000)
        echo = gv.plan_echo(plan)
        assert {k: echo[k] for k in gv.REGISTERED_ECHO} == gv.REGISTERED_ECHO
        default = gv.PeriodValidationPlan(
            floor_keep=1.0, floor_flip=1.0, c_phi=0.5, n_eggs=30, m_events=465, calendar_sha256=""
        )
        assert {k: gv.plan_echo(default)[k] for k in gv.REGISTERED_ECHO} == gv.REGISTERED_ECHO

    def test_the_echo_rebuilds_its_plan(self) -> None:
        assert gv.plan_of(json.loads(json.dumps(gv.plan_echo(TINY)))) == TINY

    def test_the_stream_is_used_by_no_other_module(self) -> None:
        """§11: one seed, a stream a run's own. Oracle: every ``.py`` under ``src/`` and
        ``scripts/``, and every dated diagnostics entry, read for the tag in either spelling."""
        tag = re.compile(r"(?<![\d_])6_?861(?![\d_])")
        hits = [
            p.relative_to(_ROOT).as_posix()
            for root, glob in (("src", "*.py"), ("scripts", "*.py"), ("docs", "*diagnostics*.md"))
            for p in sorted((_ROOT / root).rglob(glob))
            if tag.search(p.read_text(encoding="utf-8", errors="replace"))
        ]
        assert hits == ["src/gcpsig/controls/runners/genuineness_validation_period.py"]

    def test_each_half_and_replicate_draws_its_own_stream(self) -> None:
        states = {
            (h, r): tuple(gv.replicate_seed(TINY, h, r).generate_state(4))
            for h in gv.HALVES
            for r in (0, 1, 1899)
        }
        assert len(set(states.values())) == len(states)
        root = np.random.SeedSequence(RNG_SEED, spawn_key=(6_861, 1, 7))
        assert gv.replicate_seed(TINY, "carrier", 7).generate_state(4).tolist() == (
            root.generate_state(4).tolist()
        )

    @pytest.mark.parametrize(
        "change",
        [
            {"floor_keep": 0.0},
            {"floor_flip": float("nan")},
            {"floor_keep": 1},
            {"c_phi": 0.7},
            {"n_eggs": 1},
            {"m_events": 2},
            {"uniform_multiple": -1.0},
        ],
    )
    def test_a_plan_no_replicate_could_validate_is_refused(self, change: dict[str, Any]) -> None:
        with pytest.raises(ValueError):
            replace(TINY, **change)

    def test_a_half_reads_its_own_floor(self) -> None:
        plan = replace(TINY, floor_keep=1e-9, floor_flip=2e-9)
        assert (plan.floor("keep"), plan.floor("flip")) == (1e-9, 2e-9)
        with pytest.raises(ValueError):
            plan.floor("whole")


# -------------------------------------------------------------------------------------- the calendar


class TestTheYears:
    def test_each_event_s_year_is_its_central_window_s(self) -> None:
        """Oracle: §5.3's centring, by hand. Event 4's hour starts at 23:50 on 31 December, and its
        central 900-s window ⌊3600/2⌋ − 450 = 1,350 s later, at 00:12:30 on 1 January 2010."""
        assert YEARS == (2003, 2005, 2007, 2010, 2011, 2013, 2013)

    def test_years_follow_the_events_not_the_calendar_s_order(self) -> None:
        events = tuple(reversed(EVENTS))
        assert gv.event_years(list(reversed(CALENDAR)), events) == tuple(reversed(YEARS))


# ------------------------------------------------------------------------------------------ the draws


class TestTheDraws:
    def test_the_uniform_event_schedule_is_the_floors_spread_at_twice_rho_w(self) -> None:
        """Oracle: the floors' own draw at the multiple, on the registered seconds only."""
        plan = replace(TINY, uniform_multiple=2.0, n_eggs=30)
        tiles = EVENTS[3]
        seed = np.random.SeedSequence(5)
        got = gv.draw_schedule("uniform", tiles, injected=True, plan=plan, seed=seed)
        profile = pf.injection_profile("spread", 2.0, tiles, 30)
        want = pf.draw_seconds("spread", profile, 30, np.random.SeedSequence(5))
        np.testing.assert_array_equal(got, want.reshape(len(tiles.starts), 900, 30))
        rho = 2.0 * rho_window_equivalent(30, float(tiles.registered_seconds))
        assert profile.max() == pytest.approx(rho, rel=1e-12)
        assert profile[~tiles.registered].max(initial=0.0) == 0.0

    def test_a_uniform_shadow_is_generator_ii_s_null(self) -> None:
        tiles = EVENTS[0]
        got = gv.draw_schedule(
            "uniform", tiles, injected=False, plan=TINY, seed=np.random.SeedSequence(6)
        )
        zero = np.zeros(tiles.registered.shape)
        want = pf.draw_seconds("spread", zero, 12, np.random.SeedSequence(6))
        np.testing.assert_array_equal(got, want.reshape(len(tiles.starts), 900, 12))

    @staticmethod
    def _mean_z(trials: Any) -> Any:
        return ((trials.astype(np.float64) - 100.0) / np.sqrt(50.0)).mean(axis=(0, 1))

    def test_the_carrier_shift_is_on_its_egg_over_every_event_second(self) -> None:
        """Oracle: §6.8.6's 0.1-SD mean shift on one egg. Event 4's four tiles hold 3,600 seconds,
        so a mean z has SE 1/60; at a fixed seed the carrier reads 0.1 within four SE and the
        other eggs 0. Every second of the tiles carries it, registered or not."""
        plan = replace(TINY, carrier_delta_sigma=0.1)
        tiles = EVENTS[3]
        trials = gv.draw_schedule(
            "carrier", tiles, injected=True, plan=plan, seed=np.random.SeedSequence(7)
        )
        assert trials.shape == (4, 900, 12)
        means = self._mean_z(trials)
        assert abs(means[0] - 0.1) < 4.0 / 60.0
        assert np.all(np.abs(means[1:]) < 4.0 / 60.0)
        assert np.all(np.mod(trials, 1.0) == 0.0), "binomial trial sums, as generator (i) draws"

    def test_the_shift_is_large_enough_to_find_and_only_where_injected(self) -> None:
        """At 1 SD the carrier is unmistakable, and a carrier shadow has no shift on any egg."""
        tiles = EVENTS[3]
        injected = gv.draw_schedule(
            "carrier", tiles, injected=True, plan=TINY, seed=np.random.SeedSequence(8)
        )
        shadow = gv.draw_schedule(
            "carrier", tiles, injected=False, plan=TINY, seed=np.random.SeedSequence(8)
        )
        assert self._mean_z(injected)[0] > 0.9
        assert np.all(np.abs(self._mean_z(shadow)) < 4.0 / 60.0)
        np.testing.assert_array_equal(injected[:, :, 1:], shadow[:, :, 1:])

    def test_an_unknown_half_is_refused(self) -> None:
        with pytest.raises(ValueError):
            gv.draw_schedule(
                "other", EVENTS[0], injected=True, plan=TINY, seed=np.random.SeedSequence(1)
            )


# ------------------------------------------------------------------------- the egg removal and sums


def _feature_by_hand(trials: Any, eggs: list[int]) -> Any:
    """The §5.1 feature of each tile over ``eggs``: the network z aggregated here, then the
    sub-path expected signature (the central arm's path)."""
    z = (trials.astype(np.float64) - 100.0) / np.sqrt(50.0)
    net = z[:, :, eggs].sum(axis=2) / np.sqrt(len(eggs))
    return np.stack([subpath_expected_signature(tile, tau=3, depth=5) for tile in net])


class TestTheBlockSums:
    @pytest.fixture(scope="class")
    def schedules(self) -> list[Any]:
        plan = replace(TINY, n_eggs=4)
        tiles = EVENTS[0]
        return [
            gv.draw_schedule("uniform", tiles, injected=j == 0, plan=plan, seed=s)
            for j, s in enumerate(np.random.SeedSequence(9).spawn(6))
        ]

    def test_one_variant_a_block_every_egg_then_each_egg_out(self, schedules: list[Any]) -> None:
        blocks = gv.event_block_sums(schedules)
        assert len(blocks) == 1 + 4
        assert all(b.sums.shape == (1, 6, 1364) and b.n_tiles.tolist() == [2] for b in blocks)

    @pytest.mark.parametrize("egg", [None, 0, 2])
    def test_each_variant_is_its_eggs_feature_summed_over_tiles(
        self, schedules: list[Any], egg: int | None
    ) -> None:
        """Oracle: the feature by hand over the variant's eggs, summed over each schedule's tiles,
        and each group's squared norm summed (``BlockSums``' definition). Egg 2's variant is not
        egg 0's, so the removal is the egg it names."""
        variant = 0 if egg is None else 1 + egg
        got = gv.event_block_sums(schedules)[variant]
        eggs = [e for e in range(4) if e != egg]
        features = np.stack([_feature_by_hand(s, eggs) for s in schedules])
        np.testing.assert_allclose(got.sums[0], features.sum(axis=1), rtol=1e-10, atol=1e-13)
        groups = pr.feature_groups(5)
        squares = np.stack([[float((f[:, g] ** 2).sum()) for g in groups] for f in features])
        np.testing.assert_allclose(got.squares[0], squares, rtol=1e-10, atol=1e-13)
        if egg is not None:
            other = gv.event_block_sums(schedules)[1 + (egg + 1) % 4]
            assert not np.allclose(other.sums, got.sums)

    def test_stacked_blocks_are_the_blocks_summed_at_once(self, schedules: list[Any]) -> None:
        """Oracle: ``block_sums`` on two events' features at once, which reads each block apart."""
        second = [s[:1] for s in schedules]
        a, b = gv.event_block_sums(schedules)[0], gv.event_block_sums(second)[0]
        groups = pr.feature_groups(5)
        feats = [
            np.stack([pf.tile_readings(s, depth=5, tau=3)[0] for s in block])
            for block in (schedules, second)
        ]
        want = pr.block_sums(feats, groups)
        got = gv.stack_blocks([a, b])
        np.testing.assert_array_equal(got.sums, want.sums)
        np.testing.assert_array_equal(got.squares, want.squares)
        np.testing.assert_array_equal(got.n_tiles, want.n_tiles)
        with pytest.raises(ValueError):
            gv.stack_blocks([])


# ------------------------------------------------------------------------------------- a replicate


class TestAReplicate:
    def test_the_uniform_half_survives_on_the_sign_keeping_half(
        self, replicates: dict[str, dict[str, Any]]
    ) -> None:
        """Oracle: generator (ii) moves the even words, so the sign-keeping half carries, and a
        uniform effect far above its floor survives every removal."""
        rec = replicates["uniform"]
        assert rec["carrying_half"] == "keep" and rec["p_keep"] < 0.05
        assert rec["verdict"] == "survived" and rec["held"] is True
        assert rec["es_full"] == rec["statistic_keep"] and rec["es_floor"] == TINY.floor_keep

    def test_the_carrier_half_triggers_on_its_egg(
        self, replicates: dict[str, dict[str, Any]]
    ) -> None:
        rec = replicates["carrier"]
        assert rec["verdict"] == "triggered" and rec["triggering_subset"] == "egg-0"
        assert rec["held"] is True
        eggs = {name: es for family, name, _, es in rec["subsets"] if family == "single_egg"}
        assert eggs.pop("egg-0") < ATTENUATION_CUT * rec["es_full"]
        assert min(eggs.values()) >= ATTENUATION_CUT * rec["es_full"]

    def test_the_roster_is_the_gate_s(self, replicates: dict[str, dict[str, Any]]) -> None:
        """Oracle: §6.8.6's pre-named subsets on the period rule: each of twelve eggs at 1/12 of
        the cells, each of the six calendar years at its events' share, and the rest."""
        rows = replicates["uniform"]["subsets"]
        by_family: dict[str, list[Any]] = {}
        for family, name, share, _ in rows:
            by_family.setdefault(family, []).append((name, share))
        assert sorted(by_family["single_egg"]) == sorted((f"egg-{e}", 1 / 12) for e in range(12))
        assert dict(by_family["calendar_year"]) == {
            "year-2003": 1 / 7,
            "year-2005": 1 / 7,
            "year-2007": 1 / 7,
            "year-2010": 1 / 7,
            "year-2011": 1 / 7,
            "year-2013": 2 / 7,
        }
        assert {
            f: len(v) for f, v in by_family.items() if f not in ("single_egg", "calendar_year")
        } == {
            "leverage_decile": 1,
            "count_tertile": 3,
            "integrity_tertile": 3,
            "integrity_sliver": 1,
        }

    def test_each_record_reads_as_its_own_readings_give(
        self, replicates: dict[str, dict[str, Any]]
    ) -> None:
        for rec in replicates.values():
            assert gv.record_failures(rec, plan=TINY, years=YEARS) == []
            assert set(rec) == set(gv.RECORD_FIELDS)

    def test_a_replicate_is_fixed_by_its_seed(self, replicates: dict[str, dict[str, Any]]) -> None:
        again = gv.run_replicate(EVENTS, YEARS, "uniform", 0, TINY, exploratory_reason=REASON)
        assert again == replicates["uniform"]

    def test_with_no_effect_neither_half_holds_its_reading(self) -> None:
        """The mirror: with nothing injected the carrier half cannot trigger on its egg."""
        null = replace(TINY, carrier_delta_sigma=0.0)
        rec = gv.run_replicate(EVENTS, YEARS, "carrier", 0, null, exploratory_reason=REASON)
        assert rec["held"] is False

    def test_the_gate_reads_the_half_that_carries_at_the_call_site(
        self, monkeypatch: pytest.MonkeyPatch, replicates: dict[str, dict[str, Any]]
    ) -> None:
        """Forced to the sign-flipping half, the gate reads that half's statistic against that
        half's floor. Oracle: the rule's own reading with the carrying half swapped, the floors
        apart so that the floor read names its half."""
        real = pr.run_period_test

        def flipped(*args: Any, **kwargs: Any) -> pr.PeriodResult:
            result = real(*args, **kwargs)
            return replace(result, carrying_half="flip")

        monkeypatch.setattr(pr, "run_period_test", flipped)
        plan = replace(TINY, floor_flip=2e-9)
        rec = gv.run_replicate(EVENTS, YEARS, "uniform", 0, plan, exploratory_reason=REASON)
        assert rec["carrying_half"] == "flip"
        assert rec["es_full"] == rec["statistic_flip"] == replicates["uniform"]["statistic_flip"]
        assert rec["es_floor"] == 2e-9

    def test_b_below_ten_thousand_needs_a_reason(self) -> None:
        with pytest.raises(ProtocolViolationError):
            gv.run_replicate(EVENTS, YEARS, "uniform", 0, TINY)

    def test_events_off_the_plan_are_refused(self) -> None:
        with pytest.raises(ValueError):
            gv.run_replicate(EVENTS[:-1], YEARS[:-1], "uniform", 0, TINY, exploratory_reason=REASON)
        with pytest.raises(ValueError):
            gv.run_replicate(EVENTS, YEARS[:-1], "uniform", 0, TINY, exploratory_reason=REASON)


class TestARecordReadAgain:
    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("p_pair", 0.5),
            ("carrying_half", "flip"),
            ("es_floor", 7e-9),
            ("verdict", "survived"),
            ("triggering_subset", "egg-3"),
            ("held", False),
            ("es_full", 123.0),
        ],
    )
    def test_a_stored_reading_its_record_does_not_give_fails(
        self, replicates: dict[str, dict[str, Any]], field: str, value: Any
    ) -> None:
        rec = {**replicates["carrier"], field: value}
        assert gv.record_failures(rec, plan=TINY, years=YEARS) != []

    def test_a_subset_moved_moves_the_verdict_it_is_read_for(
        self, replicates: dict[str, dict[str, Any]]
    ) -> None:
        """A carrier's removal raised to the full effect no longer triggers, and the record that
        still says it did fails."""
        rec = copy.deepcopy(replicates["carrier"])
        for row in rec["subsets"]:
            if row[1] == "egg-0":
                row[3] = rec["es_full"]
        assert gv.record_failures(rec, plan=TINY, years=YEARS) != []

    @pytest.mark.parametrize("drop", ["egg-11", "year-2013", "integrity-sliver"])
    def test_a_roster_short_of_a_subset_fails(
        self, replicates: dict[str, dict[str, Any]], drop: str
    ) -> None:
        rec = copy.deepcopy(replicates["uniform"])
        rec["subsets"] = [r for r in rec["subsets"] if r[1] != drop]
        assert gv.record_failures(rec, plan=TINY, years=YEARS) != []

    def test_a_record_missing_a_field_fails(self, replicates: dict[str, dict[str, Any]]) -> None:
        rec = {k: v for k, v in replicates["uniform"].items() if k != "held"}
        assert gv.record_failures(rec, plan=TINY, years=YEARS) != []


# ------------------------------------------------------------------------- the task table and count


#: The all-pass directory's floors' plan and its 465 events' years, at the real counts.
PLAN = par.plan_of_floors(floors_records.passing_envelope())
EVENT_YEARS = par.event_years(PLAN.m_events)


class TestTheTaskTable:
    """The run's real task table: 3,800 tasks, 1,900 a half, the first 200 of each the first
    stage. Oracle: the amendment's counts, typed here."""

    def test_the_table_maps_every_task_to_one_replicate(self) -> None:
        tasks = [gv.task_of(k) for k in range(3800)]
        assert len(set(tasks)) == 3800
        assert tasks[0] == ("uniform", 0) and tasks[1899] == ("uniform", 1899)
        assert tasks[1900] == ("carrier", 0) and tasks[3799] == ("carrier", 1899)
        assert all(gv.task_index(h, r) == k for k, (h, r) in enumerate(tasks))

    @pytest.mark.parametrize("index", [-1, 3800])
    def test_a_task_off_the_table_is_refused(self, index: int) -> None:
        with pytest.raises(ValueError):
            gv.task_of(index)

    @pytest.mark.parametrize(
        ("half", "replicate"), [("uniform", 1900), ("other", 0), ("carrier", -1)]
    )
    def test_a_replicate_off_the_table_is_refused(self, half: str, replicate: int) -> None:
        with pytest.raises(ValueError):
            gv.task_index(half, replicate)

    def test_with_nothing_recorded_the_first_stage_is_due(self) -> None:
        due = gv.due_tasks({})
        assert due == [*range(200), *range(1900, 2100)]

    def test_the_pilot_s_tasks_are_the_first_stage_s(self) -> None:
        """The pilot draws replicates 0 and 1 of each half, tasks the first stage counts."""
        pilot = [gv.task_index(h, r) for h in gv.HALVES for r in (0, 1)]
        assert pilot == [0, 1, 1900, 1901]
        assert set(pilot) <= set(gv.due_tasks({}))

    @pytest.mark.parametrize(
        ("uniform", "carrier", "due"),
        [
            (200, 200, []),
            (197, 181, []),
            (196, 200, list(range(200, 1900))),
            (182, 190, [*range(200, 1900), *range(2100, 3800)]),
        ],
        ids=["both-pass", "pass-and-fail", "uniform-runs-on", "both-run-on"],
    )
    def test_a_half_between_the_cuts_and_only_it_runs_on(
        self, uniform: int, carrier: int, due: list[int]
    ) -> None:
        recs = par.records(
            {"uniform": par.holds_of(uniform), "carrier": par.holds_of(carrier)},
            plan=PLAN,
            years=EVENT_YEARS,
        )
        assert gv.due_tasks(recs) == due

    def test_a_partial_second_stage_leaves_the_rest_due(self) -> None:
        holds = par.holds_of(190, 1850)
        recs = par.records(
            {"uniform": holds[:1000], "carrier": par.holds_of(200)}, plan=PLAN, years=EVENT_YEARS
        )
        assert gv.due_tasks(recs) == list(range(1000, 1900))

    def test_a_partial_first_stage_is_all_that_is_due(self) -> None:
        recs = par.records(
            {"uniform": [False] * 150, "carrier": par.holds_of(200)}, plan=PLAN, years=EVENT_YEARS
        )
        assert gv.due_tasks(recs) == list(range(150, 200))


class TestTheComposition:
    """At the real counts with planted rows; the readings typed from the amendment."""

    @pytest.mark.parametrize(
        ("uniform", "carrier", "readings", "passed"),
        [
            (par.holds_of(200), par.holds_of(200), ("passed", "passed"), True),
            (par.holds_of(197), par.holds_of(197), ("passed", "passed"), True),
            (par.holds_of(181), par.holds_of(200), ("failed", "passed"), False),
            (par.holds_of(200), par.holds_of(0), ("passed", "failed"), False),
            (par.holds_of(182, 1805), par.holds_of(200), ("passed", "passed"), True),
            (par.holds_of(196, 1804), par.holds_of(200), ("failed", "passed"), False),
            (par.holds_of(200), par.holds_of(190, 1805), ("passed", "passed"), True),
            (par.holds_of(200), par.holds_of(190, 1804), ("passed", "failed"), False),
        ],
        ids=[
            "200-200",
            "197-197",
            "uniform-181",
            "carrier-0",
            "uniform-182-then-1805",
            "uniform-196-then-1804",
            "carrier-190-then-1805",
            "carrier-190-then-1804",
        ],
    )
    def test_each_half_is_read_by_the_two_stage_count(
        self,
        uniform: list[bool],
        carrier: list[bool],
        readings: tuple[str, str],
        passed: bool,
    ) -> None:
        recs = par.records({"uniform": uniform, "carrier": carrier}, plan=PLAN, years=EVENT_YEARS)
        result = gv.compose_period_validation(recs, plan=PLAN, years=EVENT_YEARS)
        assert (result.halves["uniform"].reading, result.halves["carrier"].reading) == readings
        assert result.passed is passed
        assert result.halves["uniform"].replicates == len(uniform)
        assert result.halves["carrier"].held == sum(carrier)
        assert result.first_stage == {
            "uniform": (sum(uniform[:200]), 200),
            "carrier": (sum(carrier[:200]), 200),
        }
        assert result.halves["uniform"].carried_by == {"keep": len(uniform), "flip": 0}
        assert result.halves["carrier"].carried_by == {"keep": 0, "flip": len(carrier)}

    def test_a_half_between_the_cuts_and_not_run_on_does_not_compose(self) -> None:
        recs = par.records(
            {"uniform": par.holds_of(190), "carrier": par.holds_of(200)},
            plan=PLAN,
            years=EVENT_YEARS,
        )
        with pytest.raises(ValueError):
            gv.compose_period_validation(recs, plan=PLAN, years=EVENT_YEARS)

    def test_a_half_run_on_past_a_decided_first_stage_does_not_compose(self) -> None:
        recs = par.records(
            {"uniform": par.holds_of(181, 1900), "carrier": par.holds_of(200)},
            plan=PLAN,
            years=EVENT_YEARS,
        )
        with pytest.raises(ValueError):
            gv.compose_period_validation(recs, plan=PLAN, years=EVENT_YEARS)

    def test_a_replicate_twice_or_missing_does_not_compose(self) -> None:
        recs = par.records(
            {"uniform": par.holds_of(200), "carrier": par.holds_of(200)},
            plan=PLAN,
            years=EVENT_YEARS,
        )
        twice = {**recs, "carrier": [*recs["carrier"][:199], recs["carrier"][0]]}
        with pytest.raises(ValueError):
            gv.compose_period_validation(twice, plan=PLAN, years=EVENT_YEARS)

    def test_a_record_of_the_other_half_does_not_compose(self) -> None:
        recs = par.records(
            {"uniform": par.holds_of(200), "carrier": par.holds_of(200)},
            plan=PLAN,
            years=EVENT_YEARS,
        )
        swapped = copy.deepcopy(recs)
        swapped["carrier"][5] = {**recs["uniform"][5]}
        with pytest.raises(ValueError):
            gv.compose_period_validation(swapped, plan=PLAN, years=EVENT_YEARS)

    def test_a_record_its_own_subsets_contradict_does_not_compose(self) -> None:
        """The composition reads every record again at its call site: a carrier replicate that
        says it held while its carrier's removal leaves all of the effect is refused, though its
        hold, its half's count and its reading all agree with each other."""
        recs = par.records(
            {"uniform": par.holds_of(200), "carrier": par.holds_of(200)},
            plan=PLAN,
            years=EVENT_YEARS,
        )
        forged = copy.deepcopy(recs)
        rec = forged["carrier"][9]
        for row in rec["subsets"]:
            if row[1] == "egg-0":
                row[3] = rec["es_full"]
        assert rec["held"] is True
        with pytest.raises(ValueError):
            gv.compose_period_validation(forged, plan=PLAN, years=EVENT_YEARS)


# --------------------------------------------------------------------------------- the verdict audit


def _floors_context() -> dict[str, Any]:
    result = floors_records.passing_envelope()["result"]
    return {
        "c_phi": 0.5,
        "n_eggs": 30,
        "floors": result["floors"],
        "m_events": result["config_echo"]["m_events"],
        "registry_sha256": result["config_echo"]["registry_sha256"],
        "calendar_sha256": result["config_echo"].get("calendar_sha256"),
        "left": result["config_echo"]["left"],
    }


class TestTheVerdict:
    def test_the_verdict_round_trips_and_reads(self, tmp_path: Path) -> None:
        """Oracle: the gate's audit on the envelope the writer wrote, and the control id."""
        recs = par.records(
            {"uniform": par.holds_of(198), "carrier": par.holds_of(200)},
            plan=PLAN,
            years=EVENT_YEARS,
        )
        result = gv.compose_period_validation(recs, plan=PLAN, years=EVENT_YEARS)
        path = tmp_path / gv.VERDICT_FILE
        write_verdict(result, path, control_id=gv.CONTROL_ID, git_commit="abc1234")
        envelope = read_verdict_envelope(path)
        assert envelope["control_id"] == gv.CONTROL_ID == "§6.8.6 (period)"
        assert gv.period_validation_verdict_failures(envelope, **_floors_context()) == []
        assert envelope["result"]["passed"] is True

    def test_the_planted_envelope_reads(self) -> None:
        assert gv.period_validation_verdict_failures(par.envelope(), **_floors_context()) == []

    @pytest.mark.parametrize(
        "context",
        [
            {"c_phi": 1.0},
            {"n_eggs": 12},
            {"floors": {"period_keep": 1e-6, "period_flip": 1e-6}},
            {"m_events": 465},
            {"registry_sha256": "1" * 64},
            {"registry_sha256": None, "calendar_sha256": "1" * 64},
            {"left": {}},
        ],
        ids=[
            "another-c",
            "another-n",
            "other-floors",
            "other-events",
            "other-registry",
            "floors-on-a-calendar",
            "223-not-left",
        ],
    )
    def test_a_verdict_read_at_another_floor_c_n_or_event_set_fails(
        self, context: dict[str, Any]
    ) -> None:
        assert gv.period_validation_verdict_failures(
            par.envelope(), **{**_floors_context(), **context}
        )

    def test_with_no_other_verdict_to_read_against_it_still_reads_its_records(self) -> None:
        """The mirror of the case above: absent verdicts are skipped, not read as a match, and a
        record that does not read still fails."""
        none = dict.fromkeys(_floors_context())
        assert gv.period_validation_verdict_failures(par.envelope(), **none) == []
        doc = par.envelope()
        doc["result"]["records"]["uniform"][3]["held"] = False
        assert gv.period_validation_verdict_failures(doc, **none)

    @pytest.mark.parametrize(
        "edit",
        [
            "control_id",
            "passed",
            "a-held-flipped",
            "a-reading",
            "a-record-dropped",
            "first-stage",
            "years",
            "count",
            "echo-floor",
            "no-result",
        ],
    )
    def test_a_stored_value_its_records_do_not_give_fails(self, edit: str) -> None:
        doc = par.envelope()
        result = doc["result"]
        if edit == "control_id":
            doc["control_id"] = "§6.8.6"
        elif edit == "passed":
            result["passed"] = False
        elif edit == "a-held-flipped":
            result["records"]["carrier"][17]["held"] = False
        elif edit == "a-reading":
            result["halves"]["uniform"]["reading"] = "failed"
        elif edit == "a-record-dropped":
            result["records"]["uniform"].pop()
        elif edit == "first-stage":
            result["first_stage"]["carrier"] = [199, 200]
        elif edit == "years":
            result["event_years"] = result["event_years"][:-1]
        elif edit == "count":
            result["config_echo"]["count"] = {**asdict(TWO_STAGE), "first": 100}
        elif edit == "echo-floor":
            result["config_echo"]["floor_keep"] = 1.0
        else:
            doc["result"] = None
        assert gv.period_validation_verdict_failures(doc, **_floors_context())

    def test_a_failing_half_reads_and_does_not_pass(self) -> None:
        doc = par.envelope(carrier=par.holds_of(181))
        assert gv.period_validation_verdict_failures(doc, **_floors_context()) == []
        assert doc["result"]["passed"] is False
        assert doc["result"]["halves"]["carrier"]["reading"] == "failed"


def test_a_small_count_is_a_count_the_composition_reads() -> None:
    """The count is the plan's: a reduced count composes reduced halves, so a small run reads."""
    small = TwoStageCount(first=2, pass_at=2, fail_at=0, second=4, second_pass_at=3)
    plan = replace(PLAN, count=small)
    recs = par.records(
        {"uniform": [True, False, True, True], "carrier": [True, True]},
        plan=plan,
        years=EVENT_YEARS,
    )
    result = gv.compose_period_validation(recs, plan=plan, years=EVENT_YEARS)
    assert (result.halves["uniform"].reading, result.passed) == ("passed", True)
    assert GateVerdict.SURVIVED.value in result.halves["uniform"].verdicts


# ----------------------------------------------------------------------------------- the dated pilot


class TestTheDatedPilot:
    """The pre-R pilot (the owner's decision of 2026-12-03; the design note of that date).

    Oracles: the design note's seed, table and counts, typed here; the lock-in run's root,
    ``SeedSequence(RNG_SEED, spawn_key=(6_861, half, r))``, written out by hand; the verdict's own
    audit (``record_failures``), which the summary must report rather than swallow.
    """

    def test_the_seed_is_the_pilots_own_and_draws_none_of_the_lock_in_streams(self) -> None:
        assert gv.MEASUREMENT_SEED == 2026120301 != RNG_SEED
        pilot = par.pilot_plan()
        for half, r in gv.MEASUREMENT_TASKS:
            drawn = gv.replicate_seed(pilot, half, r).generate_state(4).tolist()
            lock_in = np.random.SeedSequence(
                RNG_SEED, spawn_key=(6_861, gv.HALVES.index(half), r)
            ).generate_state(4)
            by_hand = np.random.SeedSequence(
                2026120301, spawn_key=(6_861, gv.HALVES.index(half), r)
            ).generate_state(4)
            assert drawn == by_hand.tolist() and drawn != lock_in.tolist()

    def test_the_seed_is_written_in_no_other_code(self) -> None:
        """Fixed in code once: the driver reads the constant, never a copy of it."""
        hits = [
            p.relative_to(_ROOT).as_posix()
            for root in ("src", "scripts")
            for p in sorted((_ROOT / root).rglob("*.py"))
            if re.search(r"(?<![\d_])2_?026_?120_?301(?![\d_])", p.read_text(encoding="utf-8"))
        ]
        assert hits == ["src/gcpsig/controls/runners/genuineness_validation_period.py"]

    def test_the_task_table_is_two_replicates_a_half(self) -> None:
        assert gv.MEASUREMENT_TASKS == (
            ("uniform", 0),
            ("uniform", 1),
            ("carrier", 0),
            ("carrier", 1),
        )
        assert [gv.measurement_task(k) for k in range(4)] == list(gv.MEASUREMENT_TASKS)
        for bad in (-1, 4, True, 1.0):
            with pytest.raises(ValueError):
                gv.measurement_task(bad)  # type: ignore[arg-type]

    def test_the_summary_reads_every_record_and_reports_what_each_task_cost(self) -> None:
        plan = par.pilot_plan()
        rows = par.pilot_rows(plan, EVENT_YEARS, held={1: False})
        summary = gv.summarise_pilot(list(reversed(rows)), plan=plan, years=EVENT_YEARS)
        assert (summary.measurement, summary.seed) == (gv.MEASUREMENT_ID, 2026120301)
        assert summary.measurement != gv.CONTROL_ID
        assert summary.config_echo["seed"] == 2026120301
        assert summary.record_failures == []
        assert [(t["task"], t["half"], t["replicate"]) for t in summary.tasks] == [
            (0, "uniform", 0),
            (1, "uniform", 1),
            (2, "carrier", 0),
            (3, "carrier", 1),
        ]
        assert summary.held == {"uniform": [1, 2], "carrier": [2, 2]}
        assert summary.tasks[1]["verdict"] == "triggered"
        assert summary.cost["tasks"] == 4
        assert summary.cost["wall_s"] == {"min": 50_400.0, "median": 59_400.0, "max": 72_000.0}
        assert summary.cost["peak_rss_self_gb"]["max"] == 1.4
        assert summary.cost["hosts"] == ["atlas-node"]
        assert "no pass rate" in summary.note

    def test_a_record_the_gate_does_not_read_is_reported_not_swallowed(self) -> None:
        plan = par.pilot_plan()
        rows = par.pilot_rows(plan, EVENT_YEARS)
        rows[2]["record"]["held"] = False  # the carrier triggered on egg 0, so it held
        summary = gv.summarise_pilot(rows, plan=plan, years=EVENT_YEARS)
        assert len(summary.record_failures) == 1 and "carrier" in summary.record_failures[0]

    @pytest.mark.parametrize(
        "change",
        [
            "lock-in-seed",
            "a-task-due",
            "a-task-twice",
            "another-seed",
            "another-replicate",
            "a-key",
        ],
    )
    def test_a_summary_that_cannot_be_the_pilots_is_refused(self, change: str) -> None:
        plan = par.pilot_plan()
        rows = par.pilot_rows(plan, EVENT_YEARS)
        if change == "lock-in-seed":
            plan = replace(plan, seed=RNG_SEED)
            rows = [{**row, "seed": RNG_SEED} for row in rows]
        elif change == "a-task-due":
            rows.pop()
        elif change == "a-task-twice":
            rows.append(rows[0])
        elif change == "another-seed":
            rows[0]["seed"] = RNG_SEED
        elif change == "another-replicate":
            rows[0]["record"]["replicate"] = 1
        else:
            del rows[0]["provenance"]
        with pytest.raises(ValueError):
            gv.summarise_pilot(rows, plan=plan, years=EVENT_YEARS)

    def test_the_summary_written_as_the_arms_verdict_does_not_read_as_one(
        self, tmp_path: Path
    ) -> None:
        """Even under the arm's control id, a summary is not what the composition writes."""
        plan = par.pilot_plan()
        summary = gv.summarise_pilot(
            par.pilot_rows(plan, EVENT_YEARS), plan=plan, years=EVENT_YEARS
        )
        path = tmp_path / "relabelled.json"
        write_verdict(summary, path, control_id=gv.CONTROL_ID, git_commit="a" * 40, manifest={})
        assert gv.period_validation_verdict_failures(
            read_verdict_envelope(path), **_floors_context()
        )


# ------------------------------------------------------------------------- the cap's disclosure

#: Twenty events: three in 2000 (0.15, over the cap), two in 2001 (0.10, at it, admissible) and one
#: in each of 2002 to 2016 (0.05).
TWENTY = (2000, 2000, 2000, 2001, 2001, *range(2002, 2017))
SMALL = TwoStageCount(first=2, pass_at=2, fail_at=0, second=4, second_pass_at=3)


class TestTheCapsDisclosure:
    """The subsets the 10% cap keeps from triggering, disclosed in the verdict (the owner's decision
    of 2026-12-03). Oracles: the cap by hand on typed calendars; the gate's own rows on a replicate
    (production's ``period_gate`` through ``excluded_by_share_cap``); and on the registered
    calendar, the registry's count of 2026-11-30, "2011 holds 47 of the 464 events, 0.101", as
    amendment 2026-12-09 (seventh entry)'s read-once pass leaves it: 43 of 414, 0.104
    (``docs/phase3_diagnostics.md`` 2026-12-09, third entry)."""

    def test_a_year_over_the_cap_is_listed_and_one_at_it_is_not(self) -> None:
        assert gv.cap_excluded(TWENTY, 30) == [
            {
                "family": "calendar_year",
                "name": "year-2000",
                "events": 3,
                "of": 20,
                "share": 0.15,
            }
        ]

    def test_eggs_over_the_cap_are_listed_and_at_it_are_not(self) -> None:
        """At eight eggs each holds 1/8, over the cap; at ten, 1/10, at it."""
        eight = [row for row in gv.cap_excluded(TWENTY, 8) if row["family"] == "single_egg"]
        assert [row["name"] for row in eight] == [f"egg-{e}" for e in range(8)]
        assert {row["share"] for row in eight} == {0.125}
        assert [row["name"] for row in gv.cap_excluded(TWENTY, 10)] == ["year-2000"]

    def test_nothing_to_share_is_refused(self) -> None:
        for years, eggs in (((), 30), (TWENTY, 0)):
            with pytest.raises(ValueError):
                gv.cap_excluded(years, eggs)

    def test_it_is_what_the_gate_excludes_on_a_replicate(
        self, replicates: dict[str, dict[str, Any]]
    ) -> None:
        """On the reduced calendar every year holds at least 1/7: each is listed, with the share
        the gate's own row carries; twelve eggs hold 1/12 each, and none is."""
        from gcpsig.controls.genuineness import SubsetFamily, SubsetResult, excluded_by_share_cap

        disclosed = gv.cap_excluded(YEARS, TINY.n_eggs)
        assert [row["name"] for row in disclosed] == [
            f"year-{y}" for y in (2003, 2005, 2007, 2010, 2011, 2013)
        ]
        for record in replicates.values():
            rows = [SubsetResult(SubsetFamily(f), n, s, e) for f, n, s, e in record["subsets"]]
            gate = [
                (s.family.value, s.name, s.event_window_share)
                for s in excluded_by_share_cap(rows)
                if s.family in (SubsetFamily.CALENDAR_YEAR, SubsetFamily.SINGLE_EGG)
            ]
            assert gate == [(row["family"], row["name"], row["share"]) for row in disclosed]

    def test_the_verdict_carries_it_and_the_audit_reads_it_again(self) -> None:
        plan = replace(PLAN, m_events=len(TWENTY), count=SMALL)
        holds = {half: [True, True] for half in gv.HALVES}
        result = gv.compose_period_validation(
            par.records(holds, plan=plan, years=TWENTY), plan=plan, years=TWENTY
        )
        assert [row["name"] for row in result.cap_excluded] == ["year-2000"]
        doc = par.envelope_of(result)
        unread: dict[str, Any] = dict.fromkeys(_floors_context())
        assert gv.period_validation_verdict_failures(doc, **unread) == []
        for tampered in ([], [{**result.cap_excluded[0], "events": 2}]):
            edited = copy.deepcopy(doc)
            edited["result"]["cap_excluded"] = tampered
            assert gv.period_validation_verdict_failures(edited, **unread) != []

    def test_on_the_registered_calendar_it_is_2011(self, registered_calendar: Path) -> None:
        """Counted on the calendar the run reads, by the geometry its driver reads
        (``read_once_tiles``, amendment 2026-12-09, seventh entry; ``docs/testing_instructions.md``
        §2.8)."""
        from gcpsig.controls.runners.phase4_enrichment_control import (
            load_calendar,
            load_main_set_calendar,
        )

        calendar = load_main_set_calendar(registered_calendar)
        events, left = pf.read_once_tiles(calendar, rejected=load_calendar(registered_calendar)[1])
        years = gv.event_years(calendar, events)
        assert len(years) == 414 and left[223] == "fewer_than_five_weeks"
        assert sorted(set(left.values())) == ["fewer_than_five_weeks", "tiles_read_once"]
        assert len(left) == 51
        assert gv.cap_excluded(years, 30) == [
            {
                "family": "calendar_year",
                "name": "year-2011",
                "events": 43,
                "of": 414,
                "share": 43 / 414,
            }
        ]
        assert sorted(set(years)) == list(range(2000, 2016))


_SNAPSHOT = _ROOT / "data" / "registry" / "pred_formal_2026-09-26.html"
_SIZING = _ROOT / "scripts" / "study1_phase4_control_sizing.py"


@pytest.fixture(scope="module")
def registered_calendar(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The calendar file the calendar step writes from the pinned snapshot, at this code: the
    twin of ``test_period_reading.py``'s, skipped where the snapshot is absent, as in CI."""
    import argparse
    import hashlib
    import importlib.util
    import sys

    from gcpsig.controls.runners.phase4_enrichment_control import MAIN_SET_CALENDAR_SHA256

    if not _SNAPSHOT.exists():
        pytest.skip("GCP's registry page is not in the repository")
    spec = importlib.util.spec_from_file_location("study1_phase4_control_sizing", _SIZING)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_phase4_control_sizing"] = module
    spec.loader.exec_module(module)
    out = tmp_path_factory.mktemp("calendar")
    assert module.cmd_calendar(argparse.Namespace(html=str(_SNAPSHOT), out=str(out))) == 0
    path = out / "calendar.json"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == MAIN_SET_CALENDAR_SHA256
    return path
