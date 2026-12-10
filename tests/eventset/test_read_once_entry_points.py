"""A window two events register identically is read once: through each analysis's own entry point.

§4.2 as the owner decided on 2026-12-08 (item 25 (a), amendment 2026-12-08, sixteenth entry): "A
window two events register identically is read once, in Phase 3 (Test A, and Tests B to D, which
read its event set), in the null controls of §6.8.1 and §6.8.2, in Phase 5 and in the §6.9 battery.
The first event in registry order keeps the window, and the other is reported by id and read
nowhere. Windows that only partly overlap are each kept, and the overlaps are disclosed." The
planner (:func:`gcpsig.eventset.plan.plan_event_windows`) is the one place it is done; its own tests
are ``test_plan.py``'s. Here each analysis that reads the main set is driven through its own entry
point on a registry where event 3 registers event 1's window and event 4 overlaps event 2 by half
an hour, and what each reads and records is checked. The null controls' drivers and the replicate
are driven in their own test files (``tests/controls/runners/test_pseudorandom_control_driver.py``,
``test_shuffled_event_control_driver.py``, ``test_pseudorandom_substrate.py``), the era check's in
``test_era_check_driver.py``, and the battery's record in ``tests/alternatives/
test_battery_run_driver.py``.

Oracles: the decision's text (event 3 read nowhere, reported as read by event 1; event 4 kept), and
each window's seconds counted by hand from §5.3's placement: events 2 and 4 are an hour each,
starting 03:00:00 and 03:30:00, so their T = 3600 s windows share 1,800 s and their T = 900 s
windows (03:22:30 and 03:52:30) none. The positive control in every case is event 2, registered
apart, which is read. Phase 3 and Phase 5 run their real admission and §4.5 match on an index built
here; only the reads of trial values, which the decision does not reach, are stood in.

The period rule's tiles are read once too (amendment 2026-12-09, seventh entry, the owner's
decisions of 2026-12-09 on item 21 (b)): a position holding a tile a block earlier in registry order
already reads is taken out, and each such position is disclosed beside the windows. Events 2 and 4
are an hour each, half an hour apart, on one Thursday: by hand their 900-s tiles start 03:00–03:45
and 03:30–04:15, both take weeks (−1, 1, −2, 2, −3), so event 4's first two positions hold event 2's
last two tiles in all six schedules (:data:`PERIOD_TILES`), and no kept tiles partly overlap.
:func:`test_the_period_rule_reads_a_tile_two_events_share_once` builds the real blocks on synthetic
windows; the records' tests hand the analyses blocks that state it.

§9.4's κ reads each window once too (the owner's decision of 2026-12-09, item 3 (a);
:class:`TestSection94sKappaReadsEachWindowOnce`), and the coding sheets list every event the plan
places, the copy too. Phase 4's event set does not read the planner at all
(``tests/controls/test_phase4_calendar_registration.py`` pins its calendar, #116 among the
Include-ignoring arm's events).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from gcpsig.acquisition.registry import EventRecord, EventRegistry, load_event_registry
from gcpsig.alternatives import battery_run as br
from gcpsig.alternatives import event_category as ec
from gcpsig.alternatives.event_category import CATEGORIES
from gcpsig.controls import era_freeze as ef
from gcpsig.eventset.index import DAY_SECONDS, ArchiveIndex, DayCells
from gcpsig.eventset.plan import LOCKED_DURATIONS, plan_event_windows
from gcpsig.network import phase5_run as p5
from gcpsig.paths.window import Window
from gcpsig.supervised.phase3 import driver as p3
from gcpsig.supervised.phase3 import period as p3_period
from gcpsig.supervised.phase3.run import HEADLINE_T, Phase3Config

SNAPSHOT = Path(__file__).resolve().parents[2] / "data" / "registry" / "pred_formal_2026-09-26.html"
FIRST, LAST = date(2010, 1, 4), date(2010, 2, 14)
EGGS = (1, 2, 3, 4)
TUESDAY = datetime(2010, 1, 12, 3, tzinfo=UTC)
THURSDAY = datetime(2010, 1, 28, 3, tzinfo=UTC)
REASON = "unit test of §4.2's read-once rule at each analysis's entry point"
#: What the period rule's blocks state of this registry's shared tiles (worked in the docstring).
PERIOD_TILES = {
    "read_once": [
        {
            "event": 4,
            "position": i,
            "start": f"2010-01-28T03:{30 + 15 * i}:00+00:00",
            "read_by": [2],
            "event_tile": True,
            "shadow_tiles": 5,
        }
        for i in range(2)
    ],
    "partial_overlaps": [],
}
#: What every record states of this registry at the headline T, and at T = 3600 s.
AT_900 = {"read_once": [{"event": 3, "read_by": 1}], "partial_overlaps": []}
#: And with the period rule's tiles, as each record states them beside the windows.
RECORDED = {**AT_900, "period_tiles": PERIOD_TILES}
AT_3600 = [{"T_seconds": 3600, "events": [2, 4], "shared_seconds": 1800}]


def _event(i: int, start: datetime, hours: int = 1) -> EventRecord:
    return EventRecord(
        id=i,
        asterisk=False,
        description=f"e{i}",
        windows=((start, start + timedelta(hours=hours) - timedelta(seconds=1)),),
        resolution="1-sec",
        recipe="Stouffer Z Meanshift",
        statistic="Chisquare 600 df weight",
        include_status="accepted",
        include_note=None,
        include_hedged=False,
        is_excluded=False,
    )


REGISTRY = EventRegistry(
    events=(
        _event(1, TUESDAY),
        _event(2, THURSDAY),
        _event(3, TUESDAY),
        _event(4, THURSDAY + timedelta(minutes=30)),
    )
)


def _index() -> ArchiveIndex:
    """Four eggs, every second of every day valid."""
    packed = np.packbits(np.ones((len(EGGS), DAY_SECONDS), dtype=bool), axis=1)
    days = {
        FIRST + timedelta(days=k): DayCells(
            day=FIRST + timedelta(days=k), egg_ids=EGGS, packed=packed
        )
        for k in range((LAST - FIRST).days + 1)
    }
    return ArchiveIndex(first_day=FIRST, last_day=LAST, days=days)


INDEX = _index()


def _synthetic_window(start: datetime, seconds: int) -> Window:
    """A window drawn from a seed keyed on its start, every cell valid."""
    rng = np.random.default_rng([2026_12_09, int(start.timestamp())])
    sums = rng.binomial(200, 0.5, size=(seconds, len(EGGS))).astype(np.float32)
    return Window(start, seconds, EGGS, sums, np.ones((seconds, len(EGGS)), dtype=bool))


#: The blocks as the records' tests hand them over: their reading stood in, their sharing stated.
BLOCKS: Any = SimpleNamespace(event_ids=(1, 2, 4), sharing_record=lambda: PERIOD_TILES)


def test_the_period_rule_reads_a_tile_two_events_share_once() -> None:
    """The real blocks on :data:`INDEX`, synthetic windows standing in for trial values: event 4
    keeps its last two positions, and its first two are :data:`PERIOD_TILES`."""
    blocks = p3_period.prepare_period_blocks(
        "/no/archive",
        REGISTRY,
        [1, 2, 4],
        index=INDEX,
        first_day=FIRST,
        last_day=LAST,
        tau=3,
        window_of=_synthetic_window,
    )
    assert blocks.event_ids == (1, 2, 4) and blocks.left == {}
    assert blocks.weeks[1] == blocks.weeks[2] == (-1, 1, -2, 2, -3)
    assert [k.tolist() for k in blocks.kept[1:]] == [[True] * 4, [False, False, True, True]]
    assert blocks.sharing_record() == PERIOD_TILES


class TestPhase3:
    """``prepare_phase3``: every contrast's admission and §4.5 match run on :data:`INDEX`; the
    features each matched contrast would read are stood in by the event ids they would read."""

    @pytest.fixture(scope="class")
    def prepared(self) -> p3.PreparedPhase3:
        config = Phase3Config(
            c_phi=0.5,
            effect_threshold=1e-3,
            auc_floor=0.54,
            period_floor_keep=4.528e-6,
            period_floor_flip=7.403e-6,
            period_auc_floor=0.5241,
            B=20,
            exploratory_reason=REASON,
        )
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(
                p3, "contrast_features", lambda _d, matched, **_k: [w.event_id for w, _ in matched]
            )
            mp.setattr(p3, "headline_period_blocks", lambda *_a, **_k: BLOCKS)
            mp.setattr(p3, "period_test_c_contrast", lambda *_a, **_k: None)
            mp.setattr(p3, "period_arm_blocks", lambda *_a, **_k: "arm blocks")
            return p3.prepare_phase3(
                "/no/archive", REGISTRY, index=INDEX, first_day=FIRST, last_day=LAST, config=config
            )

    def test_each_contrast_reads_the_window_once(self, prepared: p3.PreparedPhase3) -> None:
        # Each contrast is the stand-in's: the event ids its features would be read for.
        read: Any = prepared
        assert {t: read.contrasts[t] for t in LOCKED_DURATIONS} == {
            t: [1, 2, 4] for t in LOCKED_DURATIONS
        }
        assert [w.event_id for w, _ in prepared.headline_matched] == [1, 2, 4]
        assert read.tau_rung == [1, 2, 4]
        assert read.arms["out_of_bound_excluded"] == [1, 2, 4]

    def test_each_t_s_exclusions_report_the_event_read_through_another(
        self, prepared: p3.PreparedPhase3
    ) -> None:
        for t in LOCKED_DURATIONS:
            excluded = prepared.exclusions[t]["excluded"]
            assert isinstance(excluded, list)
            assert [(e["event"], e["rule"]) for e in excluded] == [(3, "identical_window")]

    def test_the_run_states_the_windows_its_events_share(self, prepared: p3.PreparedPhase3) -> None:
        assert prepared.window_sharing == {
            "read_once": [{"event": 3, "read_by": 1}],
            "partial_overlaps": AT_3600,
            "period_tiles": PERIOD_TILES,
        }


def test_phase_3_s_period_rule_reads_each_window_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """``headline_period_blocks``, Phase 3's and Phase 5's one definition of the period rule's
    events: what it hands the blocks' builder."""
    handed: list[list[int]] = []
    monkeypatch.setattr(
        p3_period, "prepare_period_blocks", lambda _d, _r, ids, **_k: handed.append(list(ids))
    )
    p3_period.headline_period_blocks(
        "/no/archive", REGISTRY, index=INDEX, first_day=FIRST, last_day=LAST
    )
    assert handed == [[1, 2, 4]]


class TestPhase5:
    @pytest.fixture(scope="class")
    def prepared(self) -> p5.PreparedPhase5:
        config = p5.Phase5Config(
            effect_floor=1e-3,
            period_floor=1.437e-3,
            B=99,
            bootstrap_resamples=99,
            null_draws=30,
            exploratory_reason=REASON,
        )
        return p5.prepare_phase5(
            REGISTRY, BLOCKS, index=INDEX, first_day=FIRST, last_day=LAST, config=config
        )

    def test_its_contrast_reads_the_window_once(self, prepared: p5.PreparedPhase5) -> None:
        assert [w.event_id for w, _ in prepared.matched] == [1, 2, 4]
        assert prepared.unmatched == ()

    def test_its_record_states_the_windows_its_events_share(
        self, prepared: p5.PreparedPhase5, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Through ``phase5_record``, the arms' formatting stood in: the run's readings are not
        what this checks."""
        monkeypatch.setattr(p5, "_arm_record", lambda _arm: {})
        ran: Any = SimpleNamespace(primary=None, arms={}, refused_arms={}, refusals={})
        record = p5.phase5_record(ran, prepared)
        assert record["window_sharing"] == RECORDED
        assert record["events"] == [1, 2, 4]


class TestTheBattery:
    def test_its_record_states_the_main_set_s_shared_headline_windows(self) -> None:
        """``main_window_sharing``, the battery driver's record field (the driver's own test holds
        the field to the record), the period rule's tiles from the blocks it reads."""
        assert br.main_window_sharing(REGISTRY, BLOCKS) == RECORDED


class TestTheEraCheck:
    def test_its_plan_reads_the_main_set_s_windows_once(self) -> None:
        assert [w.event_id for w in ef.main_set_plan(REGISTRY)] == [1, 2, 4]
        assert ef.main_set_window_sharing(REGISTRY) == AT_900


#: A tuning-set registry with the same shape: event 3 registers event 1's window.
TUNING = EventRegistry(
    events=(
        _event(1, datetime(1999, 2, 10, 9, tzinfo=UTC)),
        _event(2, datetime(1999, 3, 17, 20, tzinfo=UTC)),
        _event(3, datetime(1999, 2, 10, 9, tzinfo=UTC)),
    )
)


class TestSection94sKappaReadsEachWindowOnce:
    """§9.4's κ reads a window two tuning events register identically once, by the codes of the
    first in registry order (the owner's decision of 2026-12-09, item 3 (a)): ``tuning_event_ids``
    is the plan's tuning windows at the headline T, the copy among none of them, and
    ``tuning_read_once`` names the copy with the event that reads its window. Until then κ read
    every event the plan placed, the copy too (42 on the pinned registry). The coding sheets still
    list every event, the copy too: their 510 on the pinned registry are
    ``tests/alternatives/test_event_category.py``'s.

    Oracles: the decision's text (event 3 registers event 1's window, so κ reads events 1 and 2);
    Cohen's κ by hand from its integer form, (n·agreements − Σ n₁n₂) / (n² − Σ n₁n₂); and on the
    pinned registry the count of its metadata in draft [A-9] (amendment 2026-12-08, sixteenth
    entry), 41 distinct tuning windows of 42 events, #44 read through #43. Mirror: event 3
    registered apart is read.
    """

    def test_section_9_4_s_kappa_reads_the_copy_s_window_once_through_the_first(self) -> None:
        assert br.tuning_event_ids(TUNING) == [1, 2]
        assert br.tuning_read_once(TUNING) == [{"event": 3, "read_by": 1}]

    def test_an_event_registered_apart_is_read(self) -> None:
        apart = EventRegistry(
            events=(*TUNING.events[:2], _event(3, datetime(1999, 4, 7, 9, tzinfo=UTC)))
        )
        assert br.tuning_event_ids(apart) == [1, 2, 3]
        assert br.tuning_read_once(apart) == []

    def test_the_main_set_s_events_and_copies_are_not_in_it(self) -> None:
        """REGISTRY's events are the main set's, its copy (3 through 1) among them."""
        assert br.tuning_event_ids(REGISTRY) == []
        assert br.tuning_read_once(REGISTRY) == []

    def test_a_copy_the_raters_coded_differently_moves_no_kappa(self) -> None:
        """κ reads the window's first event's codes, whatever the raters gave the copy. By hand on
        events 1 and 2: the first rater B, D and the second B, S agree once, and Σ n₁n₂ = 1 (B), so
        κ = (2·1 − 1) / (4 − 1) = 1/3. Read over the copy too, as before the decision, with the
        copy coded B and D: agreements 1 of 3, Σ n₁n₂ = 2·1 (B) + 1·1 (D) = 3, so
        κ = (3 − 3) / (9 − 3) = 0."""
        b, d, s = CATEGORIES
        tuning = br.tuning_event_ids(TUNING)
        first = {1: b, 2: d, 3: b}
        for copy in (b, d, s):
            second = {1: b, 2: s, 3: copy}
            assert ec.tuning_kappa(first, second, tuning) == Fraction(1, 3)
        second = {1: b, 2: s, 3: d}
        assert ec.tuning_kappa(first, second, [1, 2, 3]) == 0

    @pytest.mark.skipif(
        not SNAPSHOT.exists(), reason="GCP's registry page is not in the repository"
    )
    def test_on_the_pinned_registry_kappa_reads_41_of_the_42_tuning_events(self) -> None:
        """Amendment 2026-11-14's 42 tuning events, read once: 41, #44 read through #43. The
        sheets' events at the same T are still the 42 (``event_ids``)."""
        registry = load_event_registry(SNAPSHOT)
        ids = br.tuning_event_ids(registry)
        assert len(ids) == 41 and 43 in ids and 44 not in ids
        assert br.tuning_read_once(registry) == [{"event": 44, "read_by": 43}]
        listed = plan_event_windows(registry).event_ids("tuning", HEADLINE_T)
        assert set(listed) == {*ids, 44}
