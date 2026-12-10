"""§6.8.7's period reading: where §5.3's window sits, one draw for both rules, the decision, the table.

Oracles, by part:

- **The calendar** (``TestTheRegisteredCalendar``): the calendar the pinned registry snapshot
  builds, through the calendar step the gate's registration test drives
  (``tests/controls/test_phase4_calendar_registration.py``), read here as the run reads it, not a
  fixture written in the shape the locator expects (``docs/testing_instructions.md`` §2.8). §5.3's
  window is placed by production's ``centred_window_start`` and the tiles by production's
  ``schedule_tile_starts``; the located second is checked against the tiles' own clock. The
  snapshot is GCP's page and is not in the repository, so these run where it is and are skipped
  in CI.
- **One draw serves both rules** (``TestOneDraw``): the event-set engine at the same seed
  (``simulate_replicate``, ``_run_replicate``). That is self-consistency, labelled
  (``docs/testing_instructions.md`` §3): it is the claim the amendment makes, that the central
  rule reads the engine's draw and the period rule reads that same window.
- **The decision**: §5.3 items 5 and 6 by hand (twice the smaller, at most 1; the sign-keeping half
  and the central rule on a tie), in ``reading_records.by_hand``, against production's
  ``pair_p``/``combined_p`` and the module's counts.
- **The table**: the amendment's four points and 800 replicates, typed.

Tests that run the rule end to end do so on a small calendar, four eggs and B = 99, declared
exploratory.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pandas as pd
import pytest

from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.config import RNG_SEED
from gcpsig.controls.runners import event_set_calibration as esc
from gcpsig.controls.runners import period_floors as pf
from gcpsig.controls.runners import period_reading as reading
from gcpsig.controls.runners.phase4_enrichment_control import (
    MAIN_SET_CALENDAR_SHA256,
    load_calendar,
    load_main_set_calendar,
)
from gcpsig.mmd.permutation import B_PREREG, ProtocolViolationError
from gcpsig.paths.window import centred_window_start
from gcpsig.supervised import period_rule as pr
from tests.controls.runners import reading_records

_ROOT = Path(__file__).resolve().parents[3]
_SNAPSHOT = _ROOT / "data" / "registry" / "pred_formal_2026-09-26.html"
_SIZING = _ROOT / "scripts" / "study1_phase4_control_sizing.py"
REASON = "unit test of §6.8.7's period reading at a small geometry"
B_SMALL = 99


def _w(event_id: int, start: str, seconds: int) -> EventWindow:
    t = pd.Timestamp(start, tz="UTC")
    return EventWindow(event_id=event_id, start=t, end=t + pd.Timedelta(seconds=seconds))


def _calendar() -> list[EventWindow]:
    """Five events the rule reads and one it leaves, each a different place for §5.3's window.

    1: 45 min, three tiles, the window the middle one. 2: 30 min, two tiles, the window across both
    from second 450. 3: 600 s, one tile, the window that tile, 300 s of it outside registered time.
    4: 900 s then 1 h, the median second in the second (four tiles; the window from second 450 of
    its second tile). 5: 300 s then 45 min, the median in the second, the first window's tile 600 s
    outside registered time. 223: #223's shape, two sessions on seven consecutive Saturdays, which
    the rule leaves (fewer than five admissible weeks).
    """
    sessions = [
        EventWindow(event_id=223, start=t, end=t + pd.Timedelta(hours=1))
        for d in pd.date_range("2006-07-29", periods=7, freq="7D", tz="UTC")
        for t in (d + pd.Timedelta(hours=10), d + pd.Timedelta(hours=15))
    ]
    return [
        _w(1, "2010-03-01 10:00:00", 2_700),
        _w(2, "2010-04-01 12:00:00", 1_800),
        _w(3, "2010-05-01 08:00:00", 600),
        _w(4, "2010-06-01 08:00:00", 900),
        _w(4, "2010-06-01 20:00:00", 3_600),
        _w(5, "2010-07-01 08:00:00", 300),
        _w(5, "2010-07-01 20:00:00", 2_700),
        *sessions,
    ]


def _layouts() -> tuple[tuple[reading.EventLayout, ...], dict[str, str]]:
    return reading.event_layouts(_calendar(), rejected=[])


def _plan(**changes: Any) -> reading.ReadingPlan:
    layouts, left = _layouts()
    base = reading.ReadingPlan(
        c_phi=0.5,
        n_eggs=4,
        rho_star=4.11e-4,
        m_events=len(layouts),
        period_events=sum(lay.tiles is not None for lay in layouts),
        registry_sha256="ab" * 32,
        left=left,
        n_replicates=3,
        n_baseline_per_event=3,
        n_permutations=B_SMALL,
    )
    return replace(base, **changes)


def _by_id(layouts: tuple[reading.EventLayout, ...], event_id: int) -> reading.EventLayout:
    return next(lay for lay in layouts if lay.event_id == event_id)


def _integral(x: np.ndarray) -> bool:
    """Whether every value is a whole number in [0, 200]: a binomial trial sum, not generator (ii)'s
    Gaussian, which is integral with probability zero."""
    return bool(np.all((x == np.round(x)) & (x >= 0) & (x <= 200)))


# ---------------------------------------------------------------------------
# The plan and the registered construction
# ---------------------------------------------------------------------------


class TestThePlan:
    def test_the_points_and_count_are_the_amendments(self) -> None:
        """Oracle: amendment 2026-11-30 (third entry), §6.8.7 items 1, 2 and 6, typed."""
        assert [(p.name, p.placement, p.anchor) for p in reading.POINTS] == [
            ("window_xi0", "window", "xi0"),
            ("window_rho_star", "window", "rho_star"),
            ("window_rho_w", "window", "rho_w"),
            ("field_xi0", "field", "xi0"),
        ]
        assert reading.N_REPLICATES == 800 == esc.CURVE_REPLICATE_FLOOR
        assert reading.ALPHA == 0.05
        assert reading.CONTROL_ID == "§6.8.7 period reading (event-set)"
        echo = reading.REGISTERED_ECHO
        # The central rule's M, the calibration's: 467 since the owner's decision of 2026-12-08
        # (item 20 (a), amendment 2026-12-08, twenty-ninth entry: "§6.8.7's period reading ... reads
        # its central rule at the new M and its period rule on the calendar as before"); 465 until
        # then.
        assert (echo["m_events"], echo["n_baseline_per_event"], echo["n_permutations"]) == (
            467,
            10,
            10_000,
        )
        assert (echo["depth"], echo["sub_window_tau"], echo["T_seconds"]) == (5, 3, 900)
        assert echo["injection"] == esc.EVENT_SET_INJECTION == "inter_egg_correlation"
        assert echo["seed"] == RNG_SEED and echo["xi0"] == 4.26e-5

    def test_each_anchor_is_its_value(self) -> None:
        """Oracle: §6.8.7, ξ₀ = 4.26e-5 and ρ_w = 0.334 / ((N − 1)·√(900/2)), by hand at N = 30."""
        plan = reading_records.plan(rho_star=3.3e-4)
        assert plan.rho("xi0") == 4.26e-5
        assert plan.rho("rho_star") == 3.3e-4
        assert plan.rho("rho_w") == pytest.approx(0.334 / (29 * 450**0.5), rel=1e-12)
        from gcpsig.controls.runners import aggregator

        assert plan.rho("rho_w") == aggregator.RHO_W
        with pytest.raises(ValueError):
            plan.rho("rho_8")

    @pytest.mark.parametrize(
        "change",
        [
            {"c_phi": 0.7},
            {"rho_star": 0.0},
            {"rho_star": 1.0},
            {"rho_star": float("nan")},
            {"n_eggs": 1},
            {"period_events": 1},
            # More period events than M (467 since 2026-12-08, item 20 (a); 466 was this case at 465).
            {"period_events": 468},
            {"n_replicates": 0},
        ],
    )
    def test_a_plan_no_replicate_could_read_is_refused(self, change: dict[str, Any]) -> None:
        with pytest.raises(ValueError):
            reading_records.plan(**change)

    def test_the_echo_is_the_plan_and_reads_back(self) -> None:
        plan = reading_records.plan()
        echo = json.loads(json.dumps(reading.plan_echo(plan)))
        assert reading.plan_of(echo) == plan
        assert reading.echo_deviations(echo) == []
        assert echo["rhos"]["window_rho_w"] == plan.rho("rho_w")


class TestTheStreams:
    def test_the_arm_slots_are_used_by_no_other_module(self) -> None:
        """§11: one seed, a stream a run's own. Oracle: every ``.py`` under ``src/`` and
        ``scripts/``, and every dated diagnostics entry, read for the tags in either spelling; the
        engine's own collision tests read its slots against every other arm's."""
        tag = re.compile(r"(?<![\d_.])6_?87[12](?![\d_])")
        hits = [
            p.relative_to(_ROOT).as_posix()
            for root, glob in (("src", "*.py"), ("scripts", "*.py"), ("docs", "*diagnostics*.md"))
            for p in sorted((_ROOT / root).rglob(glob))
            if tag.search(p.read_text(encoding="utf-8", errors="replace"))
        ]
        assert hits == ["src/gcpsig/controls/runners/event_set_calibration.py"]
        assert dict(reading.ARMS) == {
            "window": esc._ARM_PERIOD_READING_WINDOW,
            "field": esc._ARM_PERIOD_READING_FIELD,
        }
        others = {
            getattr(esc, n)
            for n in dir(esc)
            if n.startswith("_ARM_") and not n.startswith("_ARM_PERIOD_READING")
        }
        assert not set(reading.ARMS.values()) & others

    def test_the_period_draws_take_the_replicate_seeds_fifth_child(self) -> None:
        """Oracle: ``ReplicateDraws.seed_seq``'s documented extension point, a fifth child after
        the engine's four, and that child spelled by its spawn key."""
        spec = reading.replicate_spec(_plan(), "window_rho_star", 2)
        seeds = reading.replicate_seeds(spec)
        draws = esc.simulate_replicate(spec)
        fifth = draws.seed_seq.spawn(1)[0]
        assert seeds.period.generate_state(4).tolist() == fifth.generate_state(4).tolist()
        entropy = [RNG_SEED, esc._ARM_PERIOD_READING_WINDOW, round(4.11e-4 * 1e12), 500_000, 2]
        by_key = np.random.SeedSequence(entropy, spawn_key=(4,))
        assert seeds.period.generate_state(4).tolist() == by_key.generate_state(4).tolist()

    def test_each_point_and_replicate_draws_its_own_root(self) -> None:
        plan = _plan()
        roots = {
            (p.name, r): tuple(reading.replicate_seeds(reading.replicate_spec(plan, p.name, r))
                               .root.generate_state(4))
            for p in reading.POINTS
            for r in range(plan.n_replicates)
        }  # fmt: skip
        assert len(set(roots.values())) == len(roots)


# ---------------------------------------------------------------------------
# Where §5.3's window sits
# ---------------------------------------------------------------------------


class TestLocating:
    """On the small calendar, each placement of §5.3's window, by the tiles' clock."""

    @pytest.mark.parametrize(
        ("event_id", "tile", "second"),
        [(1, 1, 0), (2, 0, 450), (3, 0, 0), (4, 2, 450), (5, 2, 0)],
    )
    def test_the_window_starts_where_its_clock_says(
        self, event_id: int, tile: int, second: int
    ) -> None:
        """Oracle: the placements in ``_calendar``'s docstring, worked by hand from §5.3, and the
        window's start from production's ``centred_window_start``."""
        layout = _by_id(_layouts()[0], event_id)
        assert layout.tiles is not None and layout.central_first is not None
        assert divmod(layout.central_first, 900) == (tile, second)
        windows = [w for w in _calendar() if w.event_id == event_id]
        one = timedelta(seconds=1)
        start = centred_window_start([(w.start, w.end - one) for w in windows], 900)
        assert layout.tiles.starts[tile] + timedelta(seconds=second) == start

    def test_the_event_the_rule_leaves_has_no_tiles(self) -> None:
        layouts, left = _layouts()
        assert left == {"223": pf.FEWER_THAN_FIVE_WEEKS}
        lay = _by_id(layouts, 223)
        assert lay.tiles is None and lay.central_first is None
        assert [lay.event_id for lay in layouts] == [1, 2, 3, 4, 5, 223]

    def test_the_registered_seconds_of_the_window(self) -> None:
        """Event 3's 600 s are centred in its 900-s window: seconds 150 to 749 registered."""
        layouts = _layouts()[0]
        mask = _by_id(layouts, 3).central_registered
        assert mask.sum() == 600 and mask[150:750].all() and not mask[:150].any()
        assert all(_by_id(layouts, e).central_registered.all() for e in (1, 2, 4, 5, 223))

    def test_tiles_of_another_schedule_are_refused(self) -> None:
        tiles = pf.event_tiles([w for w in _calendar() if w.event_id == 1])[0]
        with pytest.raises(ValueError):
            reading.locate_central([w for w in _calendar() if w.event_id == 4], tiles)


@pytest.fixture(scope="module")
def registered_calendar(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The calendar file the calendar step writes from the pinned snapshot, at this code."""
    if not _SNAPSHOT.exists():
        pytest.skip("GCP's registry page is not in the repository")
    spec = importlib.util.spec_from_file_location("study1_phase4_control_sizing", _SIZING)
    assert spec is not None and spec.loader is not None
    module: ModuleType = importlib.util.module_from_spec(spec)
    sys.modules["study1_phase4_control_sizing"] = module
    spec.loader.exec_module(module)
    out = tmp_path_factory.mktemp("calendar")
    assert module.cmd_calendar(argparse.Namespace(html=str(_SNAPSHOT), out=str(out))) == 0
    path = out / "calendar.json"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == MAIN_SET_CALENDAR_SHA256
    return path


class TestTheRegisteredCalendar:
    """§5.3's window located on the calendar the run reads (``docs/testing_instructions.md`` §2.8).

    Counted when this was written (2026-11-30) and typed here: 465 events, #223 left, 23,235
    tiles; 425 of the 464 windows lie across two tiles; 11 hold seconds outside registered time;
    event 96's registered windows overlap, so two blocks cover its window's start. Since amendment
    2026-12-09, seventh entry reads each tile once (``docs/phase3_diagnostics.md`` 2026-12-09, third
    entry), counted again on 2026-12-09 through :func:`~gcpsig.controls.runners.period_reading.
    event_layouts`: the rule reads 414 events, 17,958 of their 20,633 tiles kept; 50 more leave,
    their every position's tile read by an earlier block; 375 of the 414 windows lie across two
    tiles.
    """

    @pytest.fixture(scope="class")
    def layouts(
        self, registered_calendar: Path
    ) -> tuple[tuple[reading.EventLayout, ...], dict[str, str], list[EventWindow]]:
        calendar = load_main_set_calendar(registered_calendar)
        _events, rejected = load_calendar(registered_calendar)
        layouts, left = reading.event_layouts(calendar, rejected=rejected)
        return layouts, left, calendar

    def test_the_calendar_holds_465_of_m_s_467_events(self, layouts: Any) -> None:
        """Oracle: the calendar counted itself, 465 accepted events, #223 left by the period rule;
        and §6.8.7 as the owner decided on 2026-12-08 (item 20 (a), amendment 2026-12-08,
        twenty-ninth entry), "M = 467, the main-set windows Test A reads", two more than the
        calendar holds (#66 and #81, which GCP's Include column rejects). Until the owner decides
        how the central rule reads those two beside the period rule's geometry, a run's layouts
        (these) and its M differ, and the driver refuses its plan. *(It read "M = 465, the main-set
        calendar's accepted events", and this asserted the two equal, until then.)*"""
        rows, shared, _calendar_windows = layouts
        left = dict(shared)  # the fixture is the class's
        assert len(rows) == 465
        assert esc.DEFAULT_M_EVENTS == len(rows) + 2 == 467
        assert left.pop("223") == pf.FEWER_THAN_FIVE_WEEKS
        assert len(left) == 50 and set(left.values()) == {pf.TILES_READ_ONCE}
        admitted = [r for r in rows if r.tiles is not None]
        assert len(admitted) == 414
        assert {str(r.event_id) for r in rows if r.tiles is None} == {"223", *left}
        assert sum(len(r.tiles.starts) for r in admitted if r.tiles is not None) == 20_633
        assert sum(int(r.kept.sum()) for r in admitted if r.kept is not None) == 17_958

    def test_every_window_lies_where_its_clock_says(self, layouts: Any) -> None:
        rows, _left, calendar = layouts
        one = timedelta(seconds=1)
        by_event: dict[int, list[EventWindow]] = {}
        for w in calendar:
            by_event.setdefault(w.event_id, []).append(w)
        across = 0
        for row in rows:
            if row.tiles is None or row.central_first is None:
                continue
            windows = sorted(by_event[row.event_id], key=lambda w: (w.start, w.end))
            start = centred_window_start([(w.start, w.end - one) for w in windows], 900)
            tile, second = divmod(row.central_first, 900)
            assert row.tiles.starts[tile] + timedelta(seconds=second) == start, row.event_id
            if second:
                across += 1
                assert row.tiles.starts[tile + 1] - row.tiles.starts[tile] == timedelta(seconds=900)
        assert across == 375

    def test_the_windows_outside_registered_time(self, layouts: Any) -> None:
        rows = layouts[0]
        partial = {r.event_id: int(r.central_registered.sum()) for r in rows}
        partial = {e: s for e, s in partial.items() if s < 900}
        assert partial == {
            45: 60, 47: 600, 61: 300, 62: 300, 82: 180, 94: 60,
            107: 600, 161: 60, 210: 480, 211: 600, 263: 240,
        }  # fmt: skip

    def test_event_96s_window_goes_into_its_own_block(self, layouts: Any) -> None:
        """Its third and fourth registered windows overlap: the window lies in the third's block
        (tiles 32 to 47; tile 39 at second 450), and tile 53 of the fourth's covers its start too."""
        row = next(r for r in layouts[0] if r.event_id == 96)
        assert row.tiles is not None and row.central_first == 39 * 900 + 450
        start = row.tiles.starts[39] + timedelta(seconds=450)
        assert row.tiles.starts[53] <= start < row.tiles.starts[53] + timedelta(seconds=900)


# ---------------------------------------------------------------------------
# One draw serves both rules
# ---------------------------------------------------------------------------


class TestOneDraw:
    @pytest.mark.parametrize("chunk_size", [2, esc.DEFAULT_CHUNK_SIZE])
    def test_the_central_rule_reads_the_engines_replicate(self, chunk_size: int) -> None:
        """Under the window placement the event windows, the baselines and Test A's p are the
        engine's at the same seed, byte for byte, at any chunk size."""
        plan = _plan()
        layouts = _layouts()[0]
        spec = reading.replicate_spec(plan, "window_rho_w", 1, chunk_size=chunk_size)
        got = reading.central_reading(layouts, spec, "window", reading.replicate_seeds(spec))
        draws = esc.simulate_replicate(spec)
        np.testing.assert_array_equal(got.X, draws.X)
        np.testing.assert_array_equal(got.Y, draws.Y)
        engine = esc._run_replicate(spec)
        assert (got.outcome.test_a_p, got.outcome.test_a_mmd) == (
            engine.test_a_p,
            engine.test_a_mmd,
        )

    def test_the_window_cut_in_is_the_engines_and_its_tile_reads_as_its_row(self) -> None:
        """Event 1's window is its middle tile: that tile's seconds are the window the central rule
        read, and its feature, through the floors' tile path, is the engine's row for the event."""
        plan = _plan()
        layouts = _layouts()[0]
        spec = reading.replicate_spec(plan, "window_xi0", 0)
        seeds = reading.replicate_seeds(spec)
        central = reading.central_reading(layouts, spec, "window", seeds)
        i = next(k for k, lay in enumerate(layouts) if lay.event_id == 1)
        schedules = reading.block_schedules(
            layouts[i], central.trials[i], "window", spec.rho, spec.n_eggs, seeds.tiles
        )
        own = next(schedules)
        np.testing.assert_array_equal(own[1], central.trials[i])
        np.testing.assert_array_equal(
            pf.tile_readings(own, depth=5, tau=3, feature_form=plan.feature_form)[0][1],
            esc.simulate_replicate(spec).X[i],
        )
        assert _integral(own[0]) and _integral(own[2])
        assert not _integral(own[1])
        assert all(_integral(shadow) for shadow in schedules)

    @pytest.mark.parametrize("event_id", [2, 4, 5])
    def test_a_window_across_tiles_is_cut_in_at_its_offset(self, event_id: int) -> None:
        plan = _plan()
        layouts = _layouts()[0]
        spec = reading.replicate_spec(plan, "window_rho_star", 2)
        seeds = reading.replicate_seeds(spec)
        trials = reading.central_trials(layouts, spec, "window", seeds)
        i = next(k for k, lay in enumerate(layouts) if lay.event_id == event_id)
        lay = layouts[i]
        assert lay.central_first is not None
        own = next(reading.block_schedules(lay, trials[i], "window", spec.rho, 4, seeds.tiles))
        flat = own.reshape(-1, 4)
        first = lay.central_first
        np.testing.assert_array_equal(flat[first : first + 900], trials[i])
        assert _integral(flat[:first]) and _integral(flat[first + 900 :])

    def test_the_field_placement_draws_every_registered_second_and_nulls_the_rest(self) -> None:
        """A fully registered window is the engine's at ξ₀ (its row, byte for byte, through the
        engine at the field slot); event 3's window holds the binomial null outside registered time;
        event 5's first tile is generator (ii) on its 300 registered seconds and null on the rest."""
        plan = _plan()
        layouts = _layouts()[0]
        spec = reading.replicate_spec(plan, "field_xi0", 1)
        seeds = reading.replicate_seeds(spec)
        central = reading.central_reading(layouts, spec, "field", seeds)
        engine = esc.simulate_replicate(spec)
        index = {lay.event_id: k for k, lay in enumerate(layouts)}
        for event_id in (1, 2, 4, 5, 223):
            np.testing.assert_array_equal(central.X[index[event_id]], engine.X[index[event_id]])
        window = central.trials[index[3]]
        assert _integral(window[:150]) and _integral(window[750:])
        assert not _integral(window[150:750])
        assert not np.array_equal(central.X[index[3]], engine.X[index[3]])
        five = layouts[index[5]]
        assert five.tiles is not None
        own = next(
            reading.block_schedules(
                five, central.trials[index[5]], "field", spec.rho, 4, seeds.tiles
            )
        )
        registered = five.tiles.registered[0]
        assert registered.sum() == 300
        assert _integral(own[0][~registered]) and not _integral(own[0][registered])

    def test_an_event_the_rule_leaves_has_no_block(self) -> None:
        layouts = _layouts()[0]
        lay = _by_id(layouts, 223)
        with pytest.raises(ValueError):
            reading.event_block(
                lay,
                np.zeros((900, 4), dtype=np.float32),
                "window",
                0.1,
                4,
                np.random.SeedSequence(1),
            )


# ---------------------------------------------------------------------------
# A replicate end to end
# ---------------------------------------------------------------------------


class TestAReplicate:
    def test_a_replicate_reads_and_its_central_p_is_the_engines(self) -> None:
        plan = _plan()
        layouts = _layouts()[0]
        record = reading.run_replicate(layouts, "window_rho_w", 1, plan, exploratory_reason=REASON)
        assert set(record) == set(reading.RECORD_FIELDS)
        assert reading.record_failures(record) == []
        engine = esc._run_replicate(reading.replicate_spec(plan, "window_rho_w", 1))
        assert record["p_central"] == engine.test_a_p
        assert record["p_decision"] == min(1.0, 2.0 * min(record["p_central"], record["p_pair"]))
        again = reading.run_replicate(layouts, "window_rho_w", 1, plan, exploratory_reason=REASON)
        assert again == record

    def test_the_field_placement_reads_too(self) -> None:
        record = reading.run_replicate(
            _layouts()[0], "field_xi0", 0, _plan(), exploratory_reason=REASON
        )
        assert reading.record_failures(record) == []
        assert record["point"] == "field_xi0"

    def test_below_b_without_a_reason_is_refused_before_anything_is_drawn(self) -> None:
        with pytest.raises(ProtocolViolationError):
            reading.run_replicate(_layouts()[0], "window_xi0", 0, _plan())

    def test_layouts_not_the_plans_are_refused(self) -> None:
        with pytest.raises(ValueError):
            reading.run_replicate(
                _layouts()[0][:-1], "window_xi0", 0, _plan(), exploratory_reason=REASON
            )


# ---------------------------------------------------------------------------
# The decision
# ---------------------------------------------------------------------------


class TestTheDecision:
    def test_at_saturation_the_central_rule_carries(self) -> None:
        """At B = 10,000 a half's least p is 1/10,001, so the pair's is 2/10,001, against the
        central rule's 1/10,001: the central rule carries, through production's functions."""
        least = 1.0 / (B_PREREG + 1)
        p_pair, half = pr.pair_p(least, least)
        assert (p_pair, half) == (2.0 / (B_PREREG + 1), "keep")
        assert pr.combined_p(least, p_pair) == (2.0 / (B_PREREG + 1), "central")
        record = reading_records.record("window_rho_w", 0, least, least, least)
        assert reading.decision_of(record) == (p_pair, "keep", 2.0 / (B_PREREG + 1), "central")

    def test_each_points_power_is_its_decisions_by_hand(self) -> None:
        """The planted records' twelve shapes, each read by hand: 0.03 alone does not reject once
        doubled, a pair of 0.024 does, ties carry central and keep."""
        plan = reading_records.plan()
        rows = reading_records.records(24)
        for name, point_rows in rows.items():
            read = reading.read_point(name, point_rows, replace(plan, n_replicates=24))
            assert read.decision_rejections == reading_records.rejections_by_hand(point_rows)
            assert read.replicates == 24
            assert read.decision_power == read.decision_rejections / 24
            assert read.central_rejections == sum(r["p_central"] < 0.05 for r in point_rows)
            by_hand = [reading_records.by_hand(r["p_central"], r["p_keep"], r["p_flip"])
                       for r in point_rows]  # fmt: skip
            assert read.pair_rejections == sum(h["p_pair"] < 0.05 for h in by_hand)
            assert read.carried_by == {
                "central": sum(h["carrier"] == "central" for h in by_hand),
                "period": sum(h["carrier"] == "period" for h in by_hand),
            }
        # Over one cycle of twelve: rejections at shapes 0, 1, 2, 3, 4, 7 and 9.
        first = rows["window_xi0"][:12]
        assert reading_records.rejections_by_hand(first) == 7
        assert sum(r["p_central"] < 0.05 for r in first) == 8

    @pytest.mark.parametrize(
        "change",
        [
            {"carrier": "period"},
            {"p_decision": 0.5},
            {"p_pair": 0.9},
            {"carrying_half": "flip"},
            {"replicate": 1.0},
            {"point": "window_rho_8"},
        ],
    )
    def test_a_record_its_own_p_do_not_give_is_caught(self, change: dict[str, Any]) -> None:
        """Shape 4, the tie of both kinds (keep, central), so every change above is a change."""
        record = reading_records.record("window_xi0", 0, *reading_records.pattern(0, 4))
        assert reading.record_failures(record) == []
        assert reading.record_failures({**record, **change}) != []

    def test_a_record_lacking_a_field_is_caught(self) -> None:
        record = reading_records.record("window_xi0", 0, *reading_records.pattern(0, 4))
        record.pop("p_flip")
        assert reading.record_failures(record) != []


# ---------------------------------------------------------------------------
# The task table, the composition and the verdict's audit
# ---------------------------------------------------------------------------


class TestTheTaskTable:
    def test_the_runs_table_is_four_points_of_800(self) -> None:
        """The run's own table (``compose-the-real-task-table``): 3,200 tasks, each a point's
        replicate once, the pilot the first two of each point."""
        tasks = [reading.task_of(k) for k in range(3_200)]
        assert len(set(tasks)) == 3_200
        assert tasks[0] == ("window_xi0", 0) and tasks[3_199] == ("field_xi0", 799)
        assert all(reading.task_index(*t) == k for k, t in enumerate(tasks))
        assert reading.pilot_tasks() == [0, 1, 800, 801, 1_600, 1_601, 2_400, 2_401]
        with pytest.raises(ValueError):
            reading.task_of(3_200)
        with pytest.raises(ValueError):
            reading.task_index("window_xi0", 800)

    def test_due_tasks_are_those_not_recorded(self) -> None:
        rows = reading_records.records()
        assert reading.due_tasks(rows) == []
        partial = {name: r[:-1] for name, r in rows.items() if name != "field_xi0"}
        due = reading.due_tasks(partial)
        assert due[:3] == [799, 1_599, 2_399] and due[3:] == list(range(2_400, 3_200))

    def test_the_runs_real_table_composes_and_reads_back(self) -> None:
        """3,200 planted records at the run's own plan compose, and the verdict reads as itself."""
        doc = reading_records.envelope()
        points = doc["result"]["points"]
        assert sorted(points) == sorted(reading_records.POINT_NAMES)
        for name, read in points.items():
            assert read["replicates"] == 800
            rows = doc["result"]["records"][name]
            assert read["decision_rejections"] == reading_records.rejections_by_hand(rows)
        assert reading.period_reading_verdict_failures(doc, **_cross()) == []

    def test_a_composition_with_a_task_due_is_refused(self) -> None:
        rows = reading_records.records(3)
        rows["window_rho_w"] = rows["window_rho_w"][:2]
        with pytest.raises(ValueError):
            reading.compose_period_reading(rows, plan=reading_records.plan(n_replicates=3))

    def test_a_record_filed_under_another_point_is_refused(self) -> None:
        rows = reading_records.records(3)
        rows["window_rho_w"][1] = {**rows["window_xi0"][1]}
        with pytest.raises(ValueError):
            reading.compose_period_reading(rows, plan=reading_records.plan(n_replicates=3))


def _cross(**changes: Any) -> dict[str, Any]:
    """What the gate reads the verdict against: the all-pass directory's other verdicts."""
    base: dict[str, Any] = {
        "c_phi": 0.5,
        "n_eggs": 30,
        "rho_star": 4.11e-4,
        "m_events": 467,
        "period_events": 464,
        "registry_sha256": "0" * 64,
        "calendar_sha256": None,
        "left": {"223": "fewer_than_five_weeks"},
    }
    return {**base, **changes}


class TestTheAudit:
    @pytest.mark.parametrize(
        "change",
        [
            {"c_phi": 1.0},
            {"n_eggs": 65},
            {"rho_star": 4.0e-4},
            {"m_events": 450},
            {"m_events": 465},
            {"period_events": 465},
            {"registry_sha256": "1" * 64},
            {"registry_sha256": None, "calendar_sha256": "0" * 64},
            {"left": {}},
        ],
    )
    def test_a_verdict_read_against_other_verdicts_is_caught(self, change: dict[str, Any]) -> None:
        doc = reading_records.envelope()
        assert reading.period_reading_verdict_failures(doc, **_cross(**change)) != []

    def test_a_reading_not_compared_is_skipped(self) -> None:
        doc = reading_records.envelope()
        absent = dict.fromkeys(_cross())
        assert reading.period_reading_verdict_failures(doc, **absent) == []

    @pytest.mark.parametrize(
        "tamper",
        [
            lambda d: d["result"]["points"]["window_xi0"].update(decision_rejections=1),
            lambda d: d["result"]["points"]["field_xi0"].update(decision_power=1.0),
            lambda d: d["result"]["points"]["window_rho_w"]["carried_by"].update(period=0),
            lambda d: d["result"]["records"]["window_xi0"][0].update(carrier="period"),
            lambda d: d["result"]["records"]["field_xi0"].pop(),
            lambda d: d["result"]["config_echo"].update(rhos={}),
            lambda d: d.update(control_id="§6.8.7+§9.1+§9.2 (event-set)"),
        ],
        ids=["count", "power", "carried", "record", "a_replicate", "echo", "control_id"],
    )
    def test_a_tampered_verdict_is_caught(self, tamper: Any) -> None:
        doc = reading_records.envelope()
        tamper(doc)
        assert reading.period_reading_verdict_failures(doc, **_cross()) != []

    def test_the_registered_echo_is_read(self) -> None:
        echo = reading_records.envelope()["result"]["config_echo"]
        assert reading.echo_deviations(echo) == []
        for key, value in (("n_replicates", 400), ("arms", {"window": 1, "field": 2}), ("seed", 1)):
            assert reading.echo_deviations({**echo, key: value}) != []


# ----------------------------------------------------------------------------------- the dated pilot


class TestTheDatedPilot:
    """The pre-R pilot (the owner's decision of 2026-12-03; the design note of that date).

    Oracles: the design note's seed, table and counts, typed here; the engine's root
    ``[seed, slot, round(ρ·10¹²), round(c·10⁶), replicate]`` written out by hand; §5.3 items 5 and 6
    by hand (``reading_records.by_hand``) for the counts.
    """

    def test_the_seed_is_the_pilots_own_and_draws_none_of_the_lock_in_streams(self) -> None:
        assert reading.MEASUREMENT_SEED == 2026120302 != RNG_SEED
        pilot = reading_records.pilot_plan()
        lock_in = replace(pilot, seed=RNG_SEED)
        for name, r in reading.MEASUREMENT_TASKS:
            spec = reading.replicate_spec(pilot, name, r)
            p = reading.point(name)
            words = [round(pilot.rho(p.anchor) * 1e12), round(0.5 * 1e6), r]
            by_hand = np.random.SeedSequence([2026120302, reading.ARMS[p.placement], *words])
            ours = reading.replicate_seeds(spec).root.generate_state(4).tolist()
            theirs = reading.replicate_seeds(reading.replicate_spec(lock_in, name, r)).root
            assert ours == by_hand.generate_state(4).tolist()
            assert ours != theirs.generate_state(4).tolist()

    def test_the_seed_is_written_in_no_other_code(self) -> None:
        """Fixed in code once: the driver reads the constant, never a copy of it."""
        hits = [
            p.relative_to(_ROOT).as_posix()
            for root in ("src", "scripts")
            for p in sorted((_ROOT / root).rglob("*.py"))
            if re.search(r"(?<![\d_])2_?026_?120_?302(?![\d_])", p.read_text(encoding="utf-8"))
        ]
        assert hits == ["src/gcpsig/controls/runners/period_reading.py"]

    def test_the_task_table_is_two_replicates_a_point(self) -> None:
        names = ("window_xi0", "window_rho_star", "window_rho_w", "field_xi0")
        assert reading.MEASUREMENT_TASKS == tuple((n, r) for n in names for r in (0, 1))
        assert len(reading.MEASUREMENT_TASKS) == 8
        for bad in (-1, 8, True):
            with pytest.raises(ValueError):
                reading.measurement_task(bad)

    def test_the_summary_reads_every_record_and_counts_without_a_power(self) -> None:
        plan = reading_records.pilot_plan()
        rows = reading_records.pilot_rows(plan)
        summary = reading.summarise_pilot(list(reversed(rows)), plan=plan)
        assert (summary.measurement, summary.seed) == (reading.MEASUREMENT_ID, 2026120302)
        assert summary.measurement != reading.CONTROL_ID
        assert summary.config_echo["seed"] == 2026120302
        assert summary.record_failures == []
        assert [(t["point"], t["replicate"]) for t in summary.tasks] == list(
            reading.MEASUREMENT_TASKS
        )
        for name, counts in summary.counts.items():
            mine = [r["record"] for r in rows if r["record"]["point"] == name]
            assert counts["replicates"] == 2
            assert counts["decision_rejections"] == reading_records.rejections_by_hand(mine)
            assert not any("power" in key for key in counts)
        assert summary.cost["wall_s"] == {"min": 2_700.0, "median": 2_910.0, "max": 3_120.0}
        assert "no power" in summary.note

    def test_a_record_that_does_not_read_is_reported_not_swallowed(self) -> None:
        plan = reading_records.pilot_plan()
        rows = reading_records.pilot_rows(plan)
        rows[5]["record"]["p_decision"] = 0.5
        summary = reading.summarise_pilot(rows, plan=plan)
        assert len(summary.record_failures) == 1 and summary.counts == {}

    @pytest.mark.parametrize(
        "change", ["lock-in-seed", "a-task-due", "a-task-twice", "another-seed", "another-point"]
    )
    def test_a_summary_that_cannot_be_the_pilots_is_refused(self, change: str) -> None:
        plan = reading_records.pilot_plan()
        rows = reading_records.pilot_rows(plan)
        if change == "lock-in-seed":
            plan = replace(plan, seed=RNG_SEED)
            rows = [{**row, "seed": RNG_SEED} for row in rows]
        elif change == "a-task-due":
            rows.pop(3)
        elif change == "a-task-twice":
            rows.append(rows[0])
        elif change == "another-seed":
            rows[0]["seed"] = RNG_SEED
        else:
            rows[0]["record"]["point"] = "field_xi0"
        with pytest.raises(ValueError):
            reading.summarise_pilot(rows, plan=plan)


class TestTheReadOnceTiles:
    """Amendment 2026-12-09, seventh entry (draft [D-7], point 7): the reading's period rule is
    sized on the read-once geometry. By hand: event 1, 10:00 for 45 min, tiles 10:00, 10:15, 10:30;
    event 6, 10:15 for 45 min on the same day, tiles 10:15, 10:30, 10:45, its first two event 1's in
    all six schedules (both take weeks (−1, 1, −2, 2, −3)). Event 6's §5.3 window is its middle
    tile, which is taken out: the central rule reads it whole, the period rule none of it."""

    def _layouts(self) -> tuple[reading.EventLayout, ...]:
        calendar = [_w(1, "2010-03-01 10:00:00", 2_700), _w(6, "2010-03-01 10:15:00", 2_700)]
        layouts, left = reading.event_layouts(calendar, rejected=[])
        assert left == {}
        return layouts

    def test_the_layouts_carry_the_positions_the_floors_keep(self) -> None:
        one, six = self._layouts()
        assert one.kept is not None and one.kept.tolist() == [True, True, True]
        assert six.kept is not None and six.kept.tolist() == [False, False, True]
        assert six.tiles is not None and len(six.tiles.starts) == 3
        assert six.central_first == 900

    def test_a_schedule_reads_its_kept_tiles_as_the_whole_schedule_draws_them(self) -> None:
        """Oracle: the same layout with every position kept, at a fresh copy of the same seed (a
        seed's spawn moves it on): the kept rows are
        its rows at the kept positions, schedule by schedule, and §5.3's window (planted, 0.5, not
        a binomial sum) is in its middle tile, which the read-once layout does not read."""
        six = self._layouts()[1]
        central = np.full((900, 4), 0.5, dtype=np.float32)
        kept = list(
            reading.block_schedules(six, central, "window", 0.0, 4, np.random.SeedSequence(5))
        )
        whole = list(
            reading.block_schedules(
                replace(six, kept=np.ones(3, dtype=np.bool_)),
                central,
                "window",
                0.0,
                4,
                np.random.SeedSequence(5),
            )
        )
        assert [k.shape for k in kept] == [(1, 900, 4)] * 6
        for k, w in zip(kept, whole, strict=True):
            np.testing.assert_array_equal(k, w[2:])
        np.testing.assert_array_equal(whole[0][1], central)
        assert all(_integral(k) for k in kept)

    def test_a_layout_keeping_no_position_is_refused(self) -> None:
        six = self._layouts()[1]
        with pytest.raises(ValueError):
            next(
                reading.block_schedules(
                    replace(six, kept=np.zeros(3, dtype=np.bool_)),
                    np.zeros((900, 4), dtype=np.float32),
                    "window",
                    0.0,
                    4,
                    np.random.SeedSequence(1),
                )
            )
