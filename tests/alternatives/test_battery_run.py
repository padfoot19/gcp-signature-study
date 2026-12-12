"""The battery's archive run (``gcpsig.alternatives.battery_run``).

Oracles, by part:

- **The windows read**: the planned events and their matched baselines (central), the kept tiles
  and their five shadows at ``period_rule.moved`` (period), each built with §4.2's unsynchronised
  eggs absent, recorded at the window source.
- **The log population**: worked by hand, a zero population left out.
- **§6.9.5's composition**: each stratum's categories counted by hand from the events' UTC weekdays;
  a run with no events records each section's refusal and no result.
- **§6.9.4's p**: production's ``run_timing_archive_test``'s ``joint_linear_p`` on the same windows.
- **The entries**: the agreed form, against the rule: a demoted test's reason and no verdict, both
  levels only under the fallback, an underpowered test's minimums, §6.9.4 never underpowered.
- **A period-carried record's Reporting** (round 9, K2): §6.9.1's exclusions, the contributing
  events and §6.9.4's metric means by hand on the world planted; each test's own result, run
  apart, for what the record keeps of it.
- **The ties**: Test A's statistic, each rule's as Phase 3 computes it, on block sums or rows built
  here, in the unit of the terms' scale summed here row by row or tile by tile.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any, ClassVar

import numpy as np
import pytest

import gcpsig.alternatives.auxiliary as aux
import gcpsig.alternatives.battery_eval as be
import gcpsig.alternatives.battery_run as br
import gcpsig.alternatives.mask_family as mf
import gcpsig.alternatives.period_battery as pb_
import gcpsig.alternatives.timing_archive as ta
from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS
from gcpsig.acquisition.registry import EventRegistry
from gcpsig.alternatives import stratified
from gcpsig.alternatives.device_family import FAMILIES
from gcpsig.alternatives.event_category import CATEGORIES, SECOND_RATER_LIMIT
from gcpsig.mmd.statistic import linear_mmd_squared
from gcpsig.network.phase5_run import Phase5Config
from gcpsig.paths.features import phi_weight
from gcpsig.paths.signature import HEADLINE_DEPTH
from gcpsig.paths.window import Window
from gcpsig.registered import PROVISIONAL_MINIMUMS
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised import supplementaries_run as sr
from gcpsig.supervised.phase3.period import PERIOD_DEPTH
from tests.network.test_phase5_run import _event as _registry_event

# A run that reads trial values from a file computes the §5.1 feature through iisignature
# (amendment 2026-12-10, sixth entry): this module's runs, its module fixtures included, are held
# to it (``tests/conftest.py``, ``iisignature_only``).
pytestmark = pytest.mark.usefixtures("iisignature_only")

EGGS = tuple(range(1, 13))
FAMILY = {e: FAMILIES[(e - 1) // 4] for e in EGGS}
T0 = datetime(2005, 1, 3, tzinfo=UTC)


def _synthetic(start: datetime, seconds: int) -> Window:
    rng = np.random.default_rng(int(start.timestamp()) % 2**32)
    sums = rng.binomial(200, 0.5, size=(seconds, len(EGGS))).astype(np.float32)
    valid = np.ones(sums.shape, dtype=bool)
    return Window(
        t_start=start,
        duration_seconds=seconds,
        egg_ids=EGGS,
        trial_sums=sums,
        valid_mask=valid,
        out_of_bound=np.zeros_like(valid),
        roster_egg_ids=EGGS,
    )


def _silenced(
    window: Window, *, off: int = 0, masked: Sequence[int] = (), roster: Sequence[int] = ()
) -> Window:
    """``window`` with its last ``off`` eggs taken off the delivering axis, the eggs ``masked``
    null through every second, and the eggs ``roster`` added to its roster delivering nothing:
    each such egg silent through the window (§6.9.4, Reporting, amendment 2026-12-09, tenth
    entry)."""
    keep = len(window.egg_ids) - off
    valid = window.valid_mask[:, :keep].copy()
    for egg in masked:
        valid[:, window.egg_ids.index(egg)] = False
    assert window.out_of_bound is not None
    return Window(
        t_start=window.t_start,
        duration_seconds=window.duration_seconds,
        egg_ids=window.egg_ids[:keep],
        trial_sums=window.trial_sums[:, :keep],
        valid_mask=valid,
        out_of_bound=window.out_of_bound[:, :keep],
        roster_egg_ids=(*(window.roster_egg_ids or window.egg_ids), *roster),
    )


@pytest.fixture
def reads(monkeypatch: pytest.MonkeyPatch) -> list[tuple[datetime, int, frozenset[int]]]:
    seen: list[tuple[datetime, int, frozenset[int]]] = []

    def build(directory: Any, start: datetime, seconds: int, *, excluded_eggs: Any) -> Window:
        seen.append((start, seconds, frozenset(excluded_eggs)))
        return _synthetic(start, seconds)

    monkeypatch.setattr(br, "build_window", build)
    return seen


def test_the_central_data_reads_each_event_and_its_matched_baselines(
    reads: list[tuple[datetime, int, frozenset[int]]], tmp_path: Any
) -> None:
    matched = []
    for k in range(3):
        t = T0 + timedelta(days=k)
        planned = SimpleNamespace(event_id=10 + k, t_start=t, duration_seconds=60)
        match = SimpleNamespace(
            baselines=(t + timedelta(hours=1), t + timedelta(hours=2)), duration_seconds=60
        )
        matched.append((planned, match))
    prepared = SimpleNamespace(headline_matched=tuple(matched))
    events = br.headline_events(tmp_path, prepared)  # type: ignore[arg-type]
    want = [(s, 60) for p, m in matched for s in (p.t_start, *m.baselines)]
    assert [(s, n) for s, n, _ in reads] == want
    assert [(e.event_id, e.t_start, len(e.baselines)) for e in events] == [
        (10 + k, T0 + timedelta(days=k), 2) for k in range(3)
    ]
    data = br.central_battery_data(events, lambda egg, when: FAMILY[egg], min_family_eggs=4)
    assert len(reads) == len(want)  # read once: the evaluation reads the windows it is handed
    assert {e for _, _, e in reads} == {frozenset(UNSYNCHRONISED_EGGS)}
    assert data.event_ids == [10, 11, 12] and data.baseline_owners == [10, 10, 11, 11, 12, 12]
    assert len(data.network_events) == 3 and len(data.artefact_baselines) == 6


def test_the_period_accumulator_reads_each_kept_tile_and_its_shadows(
    reads: list[tuple[datetime, int, frozenset[int]]], tmp_path: Any
) -> None:
    starts = tuple(T0 + timedelta(seconds=pr.TILE_SECONDS * i) for i in range(3))
    weeks = (-2, -1, 1, 2, 3)
    blocks = SimpleNamespace(
        event_ids=(7,),
        tile_starts=(starts,),
        weeks=(weeks,),
        kept=(np.array([True, False, True]),),
    )
    acc = br.period_accumulator(
        tmp_path,
        blocks,  # type: ignore[arg-type]
        lambda egg, when: FAMILY[egg],
        lambda egg, when: None,
        min_family_eggs=4,
    )
    want = [
        (s, pr.TILE_SECONDS)
        for i in (0, 2)
        for s in (starts[i], *(pr.moved(starts, k)[i] for k in weeks))
    ]
    assert [(s, n) for s, n, _ in reads] == want
    assert acc.event_ids == [7]


def test_the_log_population_is_each_site_s_at_each_radius_a_zero_left_out() -> None:
    units = [(1, 10.0, 20.0), (2, 11.0, 21.0), (1, 10.0, 20.0)]

    def population(lat: float, lon: float, radius: float) -> float:
        return 0.0 if lat == 11.0 and radius == 50.0 else 1_000.0 * radius

    got = br.log_population(units, population)
    assert set(got) == {50.0, 100.0, 200.0}
    assert got[100.0] == {
        (1, 10.0, 20.0): math.log10(100_000.0),
        (2, 11.0, 21.0): math.log10(100_000.0),
    }
    assert got[50.0] == {(1, 10.0, 20.0): math.log10(50_000.0)}


def test_section_6_9_4_s_p_is_production_s_joint_linear_p(
    reads: list[tuple[datetime, int, frozenset[int]]],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Any,
) -> None:
    events = [ta.from_window(_synthetic(T0 + timedelta(days=k), 60)) for k in range(6)]
    baselines = [ta.from_window(_synthetic(T0 + timedelta(days=k, hours=1), 60)) for k in range(12)]
    data = SimpleNamespace(artefact_events=events, artefact_baselines=baselines)
    got = br.production_timing_p(5)(data)  # type: ignore[arg-type]
    want = ta.run_timing_archive_test(events, baselines, B=10_000, seed=5).joint_linear_p
    assert got == want


def test_an_artefact_free_set_s_section_6_9_4_report_says_why_and_keeps_the_ratio() -> None:
    """Round 8, K2, the branch the end-to-end run cannot reach: no window misses a trial, so the
    evaluation runs no test (p = 1) and the report says why. Oracle, by hand: §6.9.4's ratio with
    both counts zero is Haldane–Anscombe's (½/n_e)/(½/n_b) = n_b/n_e, here 2, with twice the
    baseline seconds."""
    data = be.new_battery_data()
    events = []
    for k in range(6):
        t = T0 + timedelta(days=k)
        baselines = [_synthetic(t + timedelta(hours=h), 60) for h in (1, 2)]
        be.add_event(data, k, _synthetic(t, 60), baselines, lambda e, w: FAMILY[e], tau=3, depth=5)
        events.append(br.HeadlineEvent(k, t, _synthetic(t, 60), tuple(baselines)))
    units = {e: (e, 0.0, float(e)) for e in EGGS}
    record = br.run_primary(
        "central",
        central=data,
        period=None,
        facets=br.central_facet_data(events, lambda e, w: FAMILY[e], min_family_eggs=4),
        coding={k: CATEGORIES[k % 3] for k in range(6)},
        site_of=lambda egg, when: units[egg],
        log_pop={r: {u: 1.0 + 0.1 * u[0] for u in units.values()} for r in (50.0, 100.0, 200.0)},
        c_phi=0.5,
        minimums=PROVISIONAL_MINIMUMS,
        seeds={"boot": 1, "timing": 2},
        half="keep",
    )
    report = record["timing_report"]
    assert record["timing_p"] == 1.0
    assert (report["run"], report["reason"]) == (False, br.ARTEFACT_FREE)
    assert (report["B"], report["joint"], report["per_metric"]) == (None, None, None)
    diagnostic = report["out_of_bound_diagnostic"]
    assert diagnostic["event_exposure"] * 2 == diagnostic["baseline_exposure"] == 12 * 60 * 12
    assert (diagnostic["event_out_of_bound_count"], diagnostic["baseline_out_of_bound_count"]) == (
        0,
        0,
    )
    assert diagnostic["rate_ratio"] == pytest.approx(2.0, rel=1e-12)
    # No window misses a trial, so no egg is silent through one: 6 and 12 windows of 12 eggs.
    assert report["silent_share"] == {
        "event": {"silent": 0, "roster": 72, "share": 0.0},
        "baseline": {"silent": 0, "roster": 144, "share": 0.0},
    }


def test_the_central_route_reports_the_share_of_eggs_silent_through_a_window() -> None:
    """§6.9.4, Reporting (amendment 2026-12-09, tenth entry), on the central reading's windows,
    through :func:`br.run_primary`. Oracle, by hand: event 0 has eggs 11 and 12 off the delivering
    axis and event 1 egg 3 null through every second, 3 silent of 6 × 12 roster pairs; one baseline
    of event 2 carries egg 99 on its roster delivering nothing, 1 of 12 × 12 + 1. The windows miss
    trials, so the test runs and the share is read from its result."""
    data = be.new_battery_data()
    events = []
    for k in range(6):
        t = T0 + timedelta(days=k)
        event = _synthetic(t, 60)
        if k == 0:
            event = _silenced(event, off=2)
        if k == 1:
            event = _silenced(event, masked=(3,))
        baselines = [_synthetic(t + timedelta(hours=h), 60) for h in (1, 2)]
        if k == 2:
            baselines[0] = _silenced(baselines[0], roster=(99,))
        be.add_event(data, k, event, baselines, lambda e, w: FAMILY.get(e, ""), tau=3, depth=5)
        events.append(br.HeadlineEvent(k, t, event, tuple(baselines)))
    record = br.run_primary(
        "central",
        central=data,
        period=None,
        facets=br.central_facet_data(events, lambda e, w: FAMILY.get(e, ""), min_family_eggs=4),
        coding={k: CATEGORIES[k % 3] for k in range(6)},
        site_of=lambda egg, when: None,
        log_pop={r: {} for r in (50.0, 100.0, 200.0)},
        c_phi=0.5,
        minimums=PROVISIONAL_MINIMUMS,
        seeds={"boot": 1, "timing": 2},
        half="keep",
    )
    report = record["timing_report"]
    assert report["run"] is True
    assert report["silent_share"] == {
        "event": {"silent": 3, "roster": 72, "share": 3 / 72},
        "baseline": {"silent": 1, "roster": 145, "share": 1 / 145},
    }


#: The period route's test geometry: three events, each two kept tiles of three, and five shadows.
_PERIOD_WEEKS = (-2, -1, 1, 2, 3)
_PERIOD_EVENTS = (7, 8, 9)


def _period_starts(b: int) -> tuple[datetime, ...]:
    t = T0 + timedelta(days=b)
    return tuple(t + timedelta(seconds=pr.TILE_SECONDS * i) for i in range(3))


def _flagged_reads(
    monkeypatch: pytest.MonkeyPatch,
    flags: dict[datetime, int],
    silent: Mapping[datetime, int] | None = None,
) -> None:
    """Each tile built synthetic, egg 1 flagged out of bound on its first ``flags[start]``
    seconds (none where the start is not listed), and its last ``silent[start]`` eggs off the
    delivering axis, on the roster still (none where not listed)."""

    def build(directory: Any, start: datetime, seconds: int, *, excluded_eggs: Any) -> Window:
        window = _synthetic(start, seconds)
        flagged = np.zeros_like(window.valid_mask)
        flagged[: flags.get(start, 0), 0] = True
        window = Window(
            t_start=window.t_start,
            duration_seconds=window.duration_seconds,
            egg_ids=window.egg_ids,
            trial_sums=window.trial_sums,
            valid_mask=window.valid_mask,
            out_of_bound=flagged,
            roster_egg_ids=window.roster_egg_ids,
        )
        return _silenced(window, off=(silent or {}).get(start, 0))

    monkeypatch.setattr(br, "build_window", build)


def _period_world(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Any,
    shadow_flags: Mapping[int, int] | None = None,
    block_flags: Sequence[int] | None = None,
    silent: Mapping[datetime, int] | None = None,
) -> tuple[Any, dict[str, Any]]:
    """The accumulator :func:`br.period_accumulator` reads, and :func:`br.run_primary`'s inputs.

    Every event's first kept tile holds 10 flags and its second none; every shadow schedule's
    second kept tile holds 2 and its first none. So each event schedule holds 10 flags over its
    two kept tiles and each shadow schedule 2, the same in every block, while the tiles alone
    differ: 10 and 0, 0 and 2. Position 1 of each block is not kept, and flagged 50 times on every
    schedule, so a reading that took it would be seen. ``shadow_flags`` replaces the 2 on each
    shadow schedule's second kept tile by its week's own count (none where a week is not listed).
    ``block_flags`` gives block ``b`` its own count on every schedule, ``block_flags[b]`` on the
    event's first kept tile and on each shadow's second. ``silent`` takes a tile's last eggs off
    its delivering axis, by the tile's start (:func:`_flagged_reads`)."""
    flags: dict[datetime, int] = {}
    for b in range(len(_PERIOD_EVENTS)):
        starts = _period_starts(b)
        flags[starts[0]] = 10 if block_flags is None else block_flags[b]
        flags[starts[1]] = 50
        for k in _PERIOD_WEEKS:
            moved = pr.moved(starts, k)
            flags[moved[1]] = 50
            if block_flags is not None:
                flags[moved[2]] = block_flags[b]
            else:
                flags[moved[2]] = 2 if shadow_flags is None else shadow_flags.get(k, 0)
    _flagged_reads(monkeypatch, flags, silent)
    blocks = SimpleNamespace(
        event_ids=_PERIOD_EVENTS,
        tile_starts=tuple(_period_starts(b) for b in range(len(_PERIOD_EVENTS))),
        weeks=(_PERIOD_WEEKS,) * len(_PERIOD_EVENTS),
        kept=(np.array([True, False, True]),) * len(_PERIOD_EVENTS),
    )
    acc = br.period_accumulator(
        tmp_path,
        blocks,  # type: ignore[arg-type]
        lambda egg, when: FAMILY[egg],
        lambda egg, when: None,
        min_family_eggs=4,
    )
    inputs: dict[str, Any] = {
        "coding": {e: CATEGORIES[k] for k, e in enumerate(_PERIOD_EVENTS)},
        "site_of": lambda egg, when: None,
        "log_pop": {r: {} for r in (50.0, 100.0, 200.0)},
        "c_phi": 0.5,
        "minimums": PROVISIONAL_MINIMUMS,
        "seeds": {"boot": 1, "timing": 2},
        "half": "keep",
    }
    return acc, inputs


class TestThePeriodRouteSection694Report:
    """The owner's decision of 2026-12-09, item 18 (a): on the period route §6.9.4's RBF companion
    is not owed, as §6.7 exempts its own period reading, and its out-of-bound rate ratio is
    reported on the rule's kept tiles, as on the central route. It is descriptive and decides
    nothing. Driven through :func:`br.period_accumulator`, which reads each kept tile and its
    shadows, and :func:`br.run_primary`, the record's producer.

    Oracle: §6.9.4's Reporting, by hand on the flags planted (:func:`_period_world`): the event
    arm holds 3 × 10 = 30 flags over 3 × 2 × 900 × 12 = 64,800 trials and the shadow arm
    15 × 2 = 30 over 324,000, so the Haldane–Anscombe ratio is (30.5/64,800) / (30.5/324,000) = 5,
    with its Poisson interval exp(±1.96 √(2/30.5)) about it."""

    def test_the_ratio_is_read_on_the_kept_tiles_event_schedules_against_shadow_schedules(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Any
    ) -> None:
        acc, inputs = _period_world(monkeypatch, tmp_path)
        record = br.run_primary("period", central=None, period=acc, **inputs)
        report = record["timing_report"]
        assert report["rbf"] == br.PERIOD_RBF_NOT_OWED
        diagnostic = report["out_of_bound_diagnostic"]
        assert (diagnostic["event_out_of_bound_count"], diagnostic["event_exposure"]) == (
            30,
            64_800,
        )
        assert (diagnostic["baseline_out_of_bound_count"], diagnostic["baseline_exposure"]) == (
            30,
            324_000,
        )
        assert diagnostic["rate_ratio"] == pytest.approx(5.0, rel=1e-12)
        half_width = 1.96 * math.sqrt(2 / 30.5)
        assert diagnostic["rate_ratio_ci95"] == pytest.approx(
            [5.0 * math.exp(-half_width), 5.0 * math.exp(half_width)], rel=1e-12
        )

    def test_the_bootstrap_resamples_blocks_not_tiles(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Any
    ) -> None:
        """Every event schedule holds 10 flags over the same trials and every shadow schedule 2,
        so no resample of blocks moves either arm's total: the bootstrap interval is the ratio
        itself. Mirror: the same flags resampled tile by tile (10 and 0 on the event tiles, 0 and
        2 on the shadows') move it, so the unit is what the degenerate interval pins."""
        acc, inputs = _period_world(monkeypatch, tmp_path)
        diagnostic = br.run_primary("period", central=None, period=acc, **inputs)["timing_report"][
            "out_of_bound_diagnostic"
        ]
        ratio = diagnostic["rate_ratio"]
        assert diagnostic["rate_ratio_ci95_window_bootstrap"] == [ratio, ratio]
        tiles = ta.out_of_bound_rate_ratio(
            [(10, 10_800), (0, 10_800)] * 3, [(0, 10_800), (2, 10_800)] * 15
        )
        assert tiles["rate_ratio"] == ratio
        low, high = tiles["rate_ratio_ci95_window_bootstrap"]
        assert low < ratio < high

    def test_a_block_s_five_shadows_are_one_unit_not_five(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Any
    ) -> None:
        """Only the first shadow week, -2, is flagged, 10 times in each block: the arms' totals
        are the first test's (ratio 5), and every block's five shadows together hold the same 10,
        so a bootstrap over blocks reads the ratio itself in every replicate (amendment
        2026-12-09, third entry: "resamples blocks, a block's six schedules together"). Over
        schedules, one shadow in five holds the flags, and the interval spreads. Oracle: the central
        route's function on the units counted by hand, each schedule 2 × 900 × 12 = 21,600 trials;
        the per-schedule reading, which spreads, and which this must not be."""
        acc, inputs = _period_world(monkeypatch, tmp_path, shadow_flags={-2: 10})
        diagnostic = br.run_primary("period", central=None, period=acc, **inputs)["timing_report"][
            "out_of_bound_diagnostic"
        ]
        assert diagnostic["rate_ratio"] == pytest.approx(5.0, rel=1e-12)
        assert diagnostic["rate_ratio_ci95_window_bootstrap"] == [diagnostic["rate_ratio"]] * 2
        blocks = ta.out_of_bound_rate_ratio([(10, 21_600)] * 3, [(10, 108_000)] * 3, paired=True)
        assert diagnostic == blocks
        per_schedule = ta.out_of_bound_rate_ratio(
            [(10, 21_600)] * 3,
            [(10, 21_600), (0, 21_600), (0, 21_600), (0, 21_600), (0, 21_600)] * 3,
        )
        low, high = per_schedule["rate_ratio_ci95_window_bootstrap"]
        assert per_schedule["rate_ratio"] == diagnostic["rate_ratio"]
        assert low < diagnostic["rate_ratio"] < high

    def test_a_block_s_event_and_its_shadows_are_drawn_together(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Any
    ) -> None:
        """Each block's six schedules hold one count, 2, 10 and 40 flags in blocks 0 to 2, so a
        fault that rises and falls by block moves both arms alike. Drawn together, a replicate
        holding event total K holds 5K on the shadows over five times the trials, so its ratio is
        exactly 5(K + ½)/(5K + ½) (Haldane–Anscombe), which falls as K rises; K lies in [6, 120],
        so every replicate, and both percentiles, lie in [5 × 120.5/600.5, 5 × 6.5/30.5] =
        [1.0033, 1.0656]. Drawn apart, the arms' totals vary independently and the interval
        leaves that range. Oracle: that bound, by hand; the point ratio 5 × 52.5/260.5; and the
        apart reading of the same units, which must spread past it."""
        acc, inputs = _period_world(monkeypatch, tmp_path, block_flags=(2, 10, 40))
        diagnostic = br.run_primary("period", central=None, period=acc, **inputs)["timing_report"][
            "out_of_bound_diagnostic"
        ]
        assert (diagnostic["event_out_of_bound_count"], diagnostic["event_exposure"]) == (
            52,
            64_800,
        )
        assert (diagnostic["baseline_out_of_bound_count"], diagnostic["baseline_exposure"]) == (
            260,
            324_000,
        )
        assert diagnostic["rate_ratio"] == pytest.approx(5 * 52.5 / 260.5, rel=1e-12)
        floor, ceiling = 5 * 120.5 / 600.5, 5 * 6.5 / 30.5
        low, high = diagnostic["rate_ratio_ci95_window_bootstrap"]
        assert floor <= low <= high <= ceiling
        assert low < high
        apart = ta.out_of_bound_rate_ratio(
            [(f, 21_600) for f in (2, 10, 40)],
            [(f, 21_600) for f in (2, 10, 40) for _ in range(5)],
        )
        assert apart["rate_ratio"] == diagnostic["rate_ratio"]
        assert apart["rate_ratio_ci95"] == diagnostic["rate_ratio_ci95"]
        a_low, a_high = apart["rate_ratio_ci95_window_bootstrap"]
        assert a_low < floor and a_high > ceiling

    def test_the_share_of_eggs_silent_is_read_on_the_kept_tiles_each_counted_once(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Any
    ) -> None:
        """§6.9.4, Reporting (amendment 2026-12-09, tenth entry): "Where the period rule carries
        they are the shadow schedules' kept tiles and the event schedules' kept tiles, each tile a
        window with its own roster and every tile counted once, unweighted." Oracle, by hand:
        block 0's first event tile has 2 eggs silent and each block's week −1 shadow its second
        kept tile 1, so 2 of 3 × 2 × 12 = 72 event pairs and 3 of 3 × 5 × 2 × 12 = 360 shadow
        pairs; the position not kept has 5 silent on every schedule, which a reading that took it
        would count."""
        silent: dict[datetime, int] = {_period_starts(0)[0]: 2}
        for b in range(len(_PERIOD_EVENTS)):
            starts = _period_starts(b)
            silent[starts[1]] = 5
            for k in _PERIOD_WEEKS:
                silent[pr.moved(starts, k)[1]] = 5
            silent[pr.moved(starts, -1)[2]] = 1
        acc, inputs = _period_world(monkeypatch, tmp_path, silent=silent)
        report = br.run_primary("period", central=None, period=acc, **inputs)["timing_report"]
        assert report["silent_share"] == {
            "event": {"silent": 2, "roster": 72, "share": 2 / 72},
            "baseline": {"silent": 3, "roster": 360, "share": 3 / 360},
        }

    def test_no_verdict_moves(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
        """The report is added to the evaluation's and nothing reads it: the record is
        :func:`gcpsig.alternatives.battery_eval.evaluate_period`'s on the same blocks, its
        ``timing_report`` completed with the ratio and the RBF statement and nothing of the
        evaluation's changed, and the record's entries, what the composer reads, are the same
        with those taken out or the ratio a thousandfold."""
        acc, inputs = _period_world(monkeypatch, tmp_path)
        record = br.run_primary("period", central=None, period=acc, **inputs)
        want = be.evaluate_period(
            acc,
            coding=inputs["coding"],
            log_population=inputs["log_pop"],
            c_phi=inputs["c_phi"],
            boot_seed=1,
            timing_seed=2,
            half="keep",
            depth=PERIOD_DEPTH,
            n_boot=br.B_BS,
            b_timing=br.B_TIMING,
            minimums=inputs["minimums"],
        )
        added = {"rbf", "out_of_bound_units", "out_of_bound_diagnostic"}
        assert set(record) == set(want)
        assert set(record["timing_report"]) - set(want["timing_report"]) == added
        stripped = json.loads(json.dumps(record))
        for key in added:
            del stripped["timing_report"][key]
        assert json.dumps(stripped) == json.dumps(want)
        entries = {
            "surviving_tests": ("§6.9.1", "§6.9.2", "§6.9.3", "§6.9.4"),
            "fallback_adopted": True,
            "minimums": inputs["minimums"],
            "auxiliary": {},
        }
        read = br.primary_entries(record, **entries)
        assert br.primary_entries(want, **entries) == read
        assert br.primary_entries(stripped, **entries) == read
        inflated = json.loads(json.dumps(record))
        inflated["timing_report"]["out_of_bound_diagnostic"]["rate_ratio"] *= 1_000
        assert br.primary_entries(inflated, **entries) == read

    def test_a_block_whose_counts_were_not_read_is_refused(self) -> None:
        """The ratio reads every kept block's counts or refuses, as the 3-vectors do: a tile read
        without the battery (``battery=False``) carries none. Read as §6.9.4's own tiles are
        (:func:`gcpsig.alternatives.period_battery.period_timing_vectors`: no network feature)."""
        acc = pb_.PeriodAccumulator(families=())
        tiles = [
            pb_.read_tile(
                _synthetic(T0 + timedelta(weeks=j), 900),
                lambda e, w: "",
                tau=1,
                families=(),
                network=False,
            )
            for j in range(6)
        ]
        bare = [
            pb_.read_tile(
                _synthetic(T0 + timedelta(weeks=j), 900),
                lambda e, w: "",
                tau=1,
                families=(),
                network=False,
                battery=False,
            )
            for j in range(6)
        ]
        acc.add_block(1, [tiles])
        assert acc.out_of_bound_diagnostic()["event_exposure"] == 900 * 12
        acc.add_block(2, [bare])
        with pytest.raises(ValueError):
            acc.out_of_bound_diagnostic()


def test_run_primary_refuses_an_unknown_carrier_or_missing_data() -> None:
    common: dict[str, Any] = {
        "coding": {},
        "site_of": lambda e, t: None,
        "log_pop": {},
        "c_phi": 0.5,
        "minimums": PROVISIONAL_MINIMUMS,
        "seeds": {"boot": 1, "timing": 2},
        "half": "keep",
    }
    with pytest.raises(ValueError):
        br.run_primary("central", central=None, period=None, **common)
    with pytest.raises(ValueError):
        br.run_primary("period", central=None, period=None, **common)
    with pytest.raises(ValueError):
        br.run_primary("other", central=None, period=None, **common)


# ----------------------------------------------------------------------------- [B-2], depth facets

#: The central world's events: forty, each window at the headline τ_s with two baselines.
_N_CENTRAL = 40
#: K's minimums for the central world, the categories' lowered so their facets are read: forty
#: events coded in turn put thirteen or fourteen in each.
_CENTRAL_MINIMUMS = {**PROVISIONAL_MINIMUMS, "events_per_category": 10}


def _family(egg: int, when: datetime) -> str:
    return FAMILY[egg]


def _central_events(*, thin_orion: bool = False, pear_shift: float = 0.0) -> list[br.HeadlineEvent]:
    """Forty headline events of twelve eggs, four a family, each with two baselines.

    ``thin_orion`` takes egg 12 off every baseline of events 2 to 39, so Orion keeps four eggs at
    every event and at events 0 and 1's baselines alone: R8 I3's case, a family at the minimum of
    events whose family-qualified baselines sit in two of them. ``pear_shift`` raises the PEAR
    eggs' trial sums at every event window, an effect in that family's eggs at the events."""
    out = []
    for k in range(_N_CENTRAL):
        t = T0 + timedelta(days=k)
        event = _synthetic(t, 60)
        if pear_shift:
            sums = event.trial_sums.copy()
            sums[:, :4] += np.float32(pear_shift)
            event = Window(
                t_start=event.t_start,
                duration_seconds=event.duration_seconds,
                egg_ids=event.egg_ids,
                trial_sums=sums,
                valid_mask=event.valid_mask,
                out_of_bound=event.out_of_bound,
                roster_egg_ids=event.roster_egg_ids,
            )
        baselines = [_synthetic(t + timedelta(hours=h), 60) for h in (1, 2)]
        if thin_orion and k >= 2:
            baselines = [_silenced(b, off=1) for b in baselines]
        out.append(br.HeadlineEvent(k, t, event, tuple(baselines)))
    return out


def _central_inputs() -> dict[str, Any]:
    return {
        "coding": {k: CATEGORIES[k % 3] for k in range(_N_CENTRAL)},
        "site_of": lambda egg, when: None,
        "log_pop": {r: {} for r in (50.0, 100.0, 200.0)},
        "c_phi": 0.5,
        "minimums": _CENTRAL_MINIMUMS,
        "seeds": {"boot": 1, "timing": 2},
        "half": "keep",
    }


def _central_record(
    events: list[br.HeadlineEvent], facet_events: list[br.HeadlineEvent] | None = None
) -> dict[str, Any]:
    """:func:`br.run_primary` on the central reading, its data and facets read as the driver
    reads them (:func:`br.central_battery_data`, :func:`br.central_facet_data`); the facets from
    ``facet_events`` where given."""
    data = br.central_battery_data(events, _family, min_family_eggs=4)
    facets = br.central_facet_data(facet_events or events, _family, min_family_eggs=4)
    return br.run_primary("central", central=data, period=None, facets=facets, **_central_inputs())


def _family_mmd2(
    events: list[br.HeadlineEvent], depth: int
) -> tuple[list[Any], dict[str, float | None]]:
    """Each family's contrast at ``depth``, built apart by production's family builder at that
    depth, and its MMD² by production's unbiased estimator on its φ-weighted rows."""
    import gcpsig.alternatives.device_family as df

    contrasts, _ = df.family_contrasts(
        [(e.event_id, e.window) for e in events],
        [(e.event_id, b) for e in events for b in e.baselines],
        _family,
        tau=3,
        depth=depth,
    )
    mmd2: dict[str, float | None] = {}
    for c in contrasts:
        if min(c.events.shape[0], c.baselines.shape[0]) < 2:
            mmd2[c.name] = None
            continue
        mmd2[c.name] = float(
            linear_mmd_squared(
                phi_weight(c.events, c=0.5, depth=depth),
                phi_weight(c.baselines, c=0.5, depth=depth),
            )
        )
    return contrasts, mmd2


class TestAFamilyWhoseBootstrapCannotBeRead:
    """Amendment 2026-12-08, twenty-third entry, through :func:`br.run_primary`, the archive run's
    entry (§9.4's central harness reads the same ``evaluate_central``, its period harness the same
    ``evaluate_period``): a family of at least thirty contributing events whose paired bootstrap
    cannot be read is read as one under the minimum, on either window rule, and the run goes on
    to write its record. Until 2026-12-10 the stratified test raised (R8 I3), and the run stopped
    after unblinding with §6.9.2–§6.9.4 lost and no record.

    Oracles: the short resamples counted by hand on production's draws at the run's boot seed and
    B_bs, from the rows each family brings by construction; each Δ from production's estimator on
    contrasts built apart."""

    @pytest.fixture(scope="class")
    def central(self) -> dict[str, Any]:
        events = _central_events(thin_orion=True)
        return {"events": events, "record": _central_record(events)}

    def test_the_central_route_reads_orion_under_the_minimum_and_completes(
        self, central: dict[str, Any]
    ) -> None:
        record, events = central["record"], central["events"]
        counts = stratified.bootstrap_counts(_N_CENTRAL, br.B_BS, 1)
        # Orion's event arm is forty rows in every resample; its baselines, two a draw of event
        # 0 or 1, run short only where neither is drawn.
        short = int(np.count_nonzero(counts[:, :2].sum(axis=1) == 0))
        assert 0 < short < br.B_BS
        assert record["device_family_events"]["Orion"] == _N_CENTRAL >= 30
        assert record["device_family_unreadable"] == {"Orion": short}
        assert record["device_family_mmd2_interval"]["Orion"] is None
        assert record["device_family_mmd2_interval"]["Mindsong"] is not None
        _, mmd2 = _family_mmd2(events, HEADLINE_DEPTH)
        pairs = {(q[0], q[1]): q for q in record["device_family_pairs"]}
        for first in ("PEAR_portable", "Mindsong"):
            _, _, delta, interval, status = pairs[first, "Orion"]
            assert (interval, status) == (None, "underpowered")
            assert delta == pytest.approx(mmd2[first] - mmd2["Orion"], rel=1e-9)  # type: ignore[operator]
        assert pairs["PEAR_portable", "Mindsong"][3] is not None
        # Read at both levels, on both matched readings; held fixed, Orion's four baselines are in
        # every replicate, its bootstrap is read, and no pair is under the minimum.
        assert record["levels"]["0.05"]["device_family"] == "underpowered"
        assert record["levels"]["0.0125"]["device_family"] == "underpowered"
        assert record["device_family"]["matched_corrected"] == "underpowered"
        assert record["device_family"]["fixed"] != "underpowered"
        assert record["device_family"]["fixed_corrected"] != "underpowered"
        # The rest of the battery ran, and the record's entries are written from it: §6.9.4's
        # test runs, Orion's egg 12 missing from thirty-eight events' baselines.
        assert record["population_density"] == "underpowered"
        assert record["timing_report"]["run"] is True
        assert record["levels"]["0.05"]["timing_archive"] in ("consistent", "not_supported")
        entries = br.primary_entries(
            record,
            surviving_tests=list(br.SECTIONS.values()),
            fallback_adopted=False,
            minimums=_CENTRAL_MINIMUMS,
            auxiliary={},
        )
        assert entries["device_family"]["verdicts"] == {"0.05": "underpowered"}
        # The facets read the same resamples, so the same family is unread at L = 4 and L = 6.
        for depth in ("4", "6"):
            facet = record["depth_facets"]["depths"][depth]
            assert facet["device_family_unreadable"] == {"Orion": short}
            assert facet["device_family_mmd2_interval"]["Orion"] is None

    def test_the_period_route_reads_a_family_in_two_blocks_under_the_minimum_and_completes(
        self,
    ) -> None:
        """Orion fails its eggs' minimum at the event schedule of every position of blocks 2 to
        11, so its stratum is blocks 0 and 1, at the world's minimum of two; a resample drawing
        fewer than two of them leaves its statistic undefined."""
        failures = {
            (block, position, 0): ("Orion", "minimum")
            for block in range(2, 12)
            for position in range(2)
        }
        acc, inputs, _ = _k2_world(n_blocks=12, failures=failures)
        record = br.run_primary("period", central=None, period=acc, **inputs)
        counts = stratified.bootstrap_counts(12, br.B_BS, inputs["seeds"]["boot"])
        short = int(np.count_nonzero((counts[:, :2] > 0).sum(axis=1) < 2))
        assert 0 < short < br.B_BS
        assert record["device_family_events"] == {
            "PEAR_portable": 12,
            "Mindsong": 12,
            "Orion": 2,
        }
        assert _K2_MINIMUMS["events_per_family"] == 2
        assert record["device_family_unreadable"] == {"Orion": short}
        pairs = {(q[0], q[1]): q for q in record["device_family_pairs"]}
        assert [pairs[f, "Orion"][3:] for f in ("PEAR_portable", "Mindsong")] == [
            [None, "underpowered"],
            [None, "underpowered"],
        ]
        assert pairs["PEAR_portable", "Mindsong"][3] is not None
        assert record["levels"]["0.05"]["device_family"] == "underpowered"
        assert record["levels"]["0.0125"]["device_family"] == "underpowered"
        assert record["timing_report"]["run"] is True
        assert record["depth_facets"] == be.PERIOD_DEPTH_FACETS


class TestTheDepthFacets:
    """Amendment 2026-12-08, twenty-eighth entry: §6.9.1's and §6.9.3's verdicts are read at
    L = 5, and their strata's MMD² with bootstrap intervals are reported at L = 4 and L = 6 on the
    central rule, deciding nothing; the period rule is read at L = 5 alone.

    Oracles: each facet from production's stratified test run apart on contrasts built **at that
    depth** (``family_contrasts`` and ``category_contrasts`` on features computed at L = 4 and
    L = 6, not truncated), at the run's seed, B_bs and minimums; the record outside the facets
    compared whole between two facet inputs."""

    @pytest.fixture(scope="class")
    def world(self) -> dict[str, Any]:
        events = _central_events()
        return {"events": events, "record": _central_record(events)}

    @pytest.mark.parametrize("depth", [4, 6])
    def test_each_facet_is_the_stratified_test_at_that_depth(
        self, world: dict[str, Any], depth: int
    ) -> None:
        import gcpsig.alternatives.event_category as ec
        from gcpsig.paths.features import stack_window_features

        events, record = world["events"], world["record"]
        facet = record["depth_facets"]["depths"][str(depth)]
        ids = [e.event_id for e in events]
        families, _ = _family_mmd2(events, depth)
        by_family = stratified.run_stratified_test(
            families, ids, control_id="x", depth=depth, c_phi=0.5, seed=1, n_boot=br.B_BS
        )
        features = stack_window_features(
            [e.window for e in events] + [b for e in events for b in e.baselines],
            tau=3,
            depth=depth,
        )
        categories, _ = ec.category_contrasts(
            ids,
            [e.event_id for e in events for _ in e.baselines],
            features[: len(ids)],
            features[len(ids) :],
            _central_inputs()["coding"],
        )
        by_category = stratified.run_stratified_test(
            categories,
            ids,
            control_id="x",
            depth=depth,
            c_phi=0.5,
            seed=1,
            n_boot=br.B_BS,
            min_events=10,
        )
        for name, want in (("device_family", by_family), ("event_category", by_category)):
            assert facet[f"{name}_mmd2"] == pytest.approx(dict(want.mmd2), rel=1e-9)
            assert facet[f"{name}_mmd2_interval"] == {
                s: pytest.approx(list(ci), rel=1e-9)  # type: ignore[arg-type]
                for s, ci in want.mmd2_interval.items()
            }
            assert all(ci is not None for ci in want.mmd2_interval.values())
            assert facet[f"{name}_unreadable"] == {}
        # A facet is not the verdict's L = 5 figures under another name.
        assert facet["device_family_mmd2"] != record["device_family_mmd2"]

    def test_the_facets_carry_no_verdict_and_say_so(self, world: dict[str, Any]) -> None:
        facets = world["record"]["depth_facets"]
        assert facets["reads"] == be.CENTRAL_DEPTH_FACETS
        assert set(facets["depths"]) == {"4", "6"}
        for facet in facets["depths"].values():
            assert set(facet) == {
                f"{name}_{part}"
                for name in ("device_family", "event_category")
                for part in ("mmd2", "mmd2_interval", "unreadable")
            }

    def test_the_verdict_is_held_while_the_facets_vary(self, world: dict[str, Any]) -> None:
        """The same central windows, their facets read once from those windows and once from
        windows whose PEAR eggs carry an effect at the events: every facet moves, the PEAR facet's
        interval clears zero, and the record outside the facets is the same, value for value."""
        events = world["events"]
        quiet = world["record"]
        loud = _central_record(events, facet_events=_central_events(pear_shift=6.0))
        assert {k: v for k, v in loud.items() if k != "depth_facets"} == {
            k: v for k, v in quiet.items() if k != "depth_facets"
        }
        for depth in ("4", "6"):
            moved, still = (
                loud["depth_facets"]["depths"][depth],
                quiet["depth_facets"]["depths"][depth],
            )
            assert (
                moved["device_family_mmd2"]["PEAR_portable"]
                != still["device_family_mmd2"]["PEAR_portable"]
            )
            low, _ = moved["device_family_mmd2_interval"]["PEAR_portable"]
            quiet_low, _ = still["device_family_mmd2_interval"]["PEAR_portable"]
            assert low > 0.0 >= quiet_low
        assert quiet["levels"]["0.05"]["device_family"] == loud["levels"]["0.05"]["device_family"]

    def test_the_central_route_refuses_facets_missing_or_of_other_windows(self) -> None:
        events = _central_events()
        data = br.central_battery_data(events, _family, min_family_eggs=4)
        inputs = _central_inputs()
        with pytest.raises(ValueError):
            br.run_primary("central", central=data, period=None, **inputs)
        # One event fewer: the facets would stratify another contrast.
        other = br.central_facet_data(events[1:], _family, min_family_eggs=4)
        with pytest.raises(ValueError):
            br.run_primary("central", central=data, period=None, facets=other, **inputs)
        assert br.facet_tie_failure(data, other) is not None
        assert (
            br.facet_tie_failure(data, br.central_facet_data(events, _family, min_family_eggs=4))
            is None
        )

    def test_features_not_at_l6_are_refused_before_a_stratum_is_built(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The verdict's own data handed as the facets' holds the same windows and rows at L = 5:
        refused before any facet stratum is built (a spy on the strata's builder records each
        call's depth), where without the check the error would come from a reshape, or not at all
        for a row count that divides."""
        events = _central_events()
        data = br.central_battery_data(events, _family, min_family_eggs=4)
        assert br.facet_tie_failure(data, data) is None
        built: list[int] = []
        real = be.family_strata

        def spy(held: be.BatteryData, *, depth: int) -> Any:
            built.append(depth)
            return real(held, depth=depth)

        monkeypatch.setattr(be, "family_strata", spy)
        with pytest.raises(ValueError):
            br.run_primary("central", central=data, period=None, facets=data, **_central_inputs())
        # The verdict's own families were built, at L = 5; none at the facets' L = 6.
        assert HEADLINE_DEPTH in built and be.FACET_COMPUTED_DEPTH not in built

    def test_the_period_route_refuses_facets(self) -> None:
        acc, inputs, _ = _k2_world()
        events = _central_events()
        facets = br.central_facet_data(events, _family, min_family_eggs=4)
        with pytest.raises(ValueError):
            br.run_primary("period", central=None, period=acc, facets=facets, **inputs)


#: Round 9, K2's world: 60 blocks of two kept positions, under minimums the strata clear.
_K2_BLOCKS = 60
_K2_MINIMUMS = {
    "eggs_per_family_per_event": 4,
    "events_per_family": 2,
    "events_per_egg": 2,
    "contributing_eggs": 3,
    "events_per_category": 2,
}
#: The family failures planted, by (block, position, schedule): Orion's tile under the minimum at
#: block 0 and without a sub-path at block 1, one position each; Mindsong's under the minimum at
#: both of block 2's positions, so event 2 leaves its stratum.
_K2_FAILURES = {
    (0, 0, 3): ("Orion", "minimum"),
    (1, 1, 0): ("Orion", "subpath"),
    (2, 0, 1): ("Mindsong", "minimum"),
    (2, 1, 5): ("Mindsong", "minimum"),
}


def _k2_world(
    n_blocks: int = _K2_BLOCKS,
    failures: Mapping[tuple[int, int, int], tuple[str, str]] = _K2_FAILURES,
) -> tuple[pb_.PeriodAccumulator, dict[str, Any], np.ndarray]:
    """The accumulator and :func:`br.run_primary`'s inputs for round 9's K2, and the metrics.

    Every tile's features, ⟨z²⟩, 3-vector and out-of-bound count are drawn, as the lens's
    reproduction drew them. Six
    units are sited at every tile; a seventh, egg 6, only at block 0's, so it reaches one event
    and §6.9.2 leaves it out under ``events_per_egg``. ``n_blocks`` and the family ``failures``
    planted are K2's unless given."""
    rng = np.random.default_rng(5)
    width = sum(4**n for n in range(1, PERIOD_DEPTH + 1))
    acc = pb_.PeriodAccumulator(families=FAMILIES, site_of=lambda egg, when: (egg, 0.0, 0.0))
    metrics = rng.random((n_blocks, 2, 6, 3))
    for block in range(n_blocks):
        positions = []
        for position in range(2):
            readings = []
            for j in range(6):
                failed = (
                    dict([failures[block, position, j]])
                    if ((block, position, j) in failures)
                    else {}
                )
                squares = {u: float(rng.standard_normal()) for u in range(6)}
                if block == 0:
                    squares[6] = 1.0
                readings.append(
                    pb_.TileReading(
                        start=T0 + timedelta(days=block, minutes=15 * position),
                        network=rng.standard_normal(width),
                        network_read=True,
                        family={f: rng.standard_normal(width) for f in FAMILIES if f not in failed},
                        failed=failed,
                        squares=squares,
                        metrics=metrics[block, position, j],
                        out_of_bound=(int(rng.integers(0, 3)), 10_800),
                    )
                )
            positions.append(readings)
        acc.add_block(block, positions)
    inputs: dict[str, Any] = {
        "coding": {k: CATEGORIES[k % 3] for k in range(n_blocks)},
        "site_of": lambda egg, when: (egg, 0.0, 0.0),
        "log_pop": {
            r: {(u, 0.0, 0.0): math.log(1.0 + u * r) for u in range(7)}
            for r in (50.0, 100.0, 200.0)
        },
        "c_phi": 0.5,
        "minimums": _K2_MINIMUMS,
        "seeds": {"boot": 3, "timing": 4},
        "half": "keep",
    }
    return acc, inputs, metrics


class TestAPeriodCarriedRecordKeepsTheReporting:
    """Round 9, K2: where the period rule carries, §6.9.1–§6.9.4 are computed on its windows
    (§6.9, amendment 2026-11-26, second entry), and their Reporting clauses are not narrowed to the
    central route. Until 2026-12-09 the period record kept the four verdicts and little else, and
    §6.9.1's and §6.9.3's entries stated no statistic, §6.9.4's its p. Driven through
    :func:`br.run_primary`, the record's producer, and :func:`br.primary_entries`, what the
    composer reads; the lens's reproduction made a test.

    Oracles: the exclusions, contributing events and metric means by hand on the world planted
    (:func:`_k2_world`); each test's own result, run apart on the same accumulator, for what the
    record keeps of it; the clauses quoted from ``docs/pre_registration.md`` at HEAD."""

    @pytest.fixture(scope="class")
    def record(self) -> dict[str, Any]:
        acc, inputs, _ = _k2_world()
        return br.run_primary("period", central=None, period=acc, **inputs)

    def test_section_6_9_1_keeps_each_pair_s_delta_and_interval_and_each_family_s_mmd2(
        self, record: dict[str, Any]
    ) -> None:
        """'The three Δ_{i,j} point estimates and 95% CIs; per-family contributing-event counts;
        the §6.9.1 verdict; and a figure of per-family MMD² with bootstrap CIs'. Contributing
        events by hand: Mindsong loses event 2, Orion keeps both its blocks on the other
        position."""
        acc, inputs, _ = _k2_world()
        families, _ = acc.family_strata(inputs["c_phi"])
        want = pb_.run_period_stratified_test(
            families,
            _K2_BLOCKS,
            control_id="§6.9.1",
            half="keep",
            c_phi=inputs["c_phi"],
            seed=3,
            n_boot=br.B_BS,
            min_events=_K2_MINIMUMS["events_per_family"],
        )
        assert record["device_family_events"] == {
            "PEAR_portable": _K2_BLOCKS,
            "Mindsong": _K2_BLOCKS - 1,
            "Orion": _K2_BLOCKS,
        }
        assert record["device_family_mmd2"] == dict(want.mmd2)
        assert record["device_family_mmd2_interval"] == {
            f: None if ci is None else list(ci) for f, ci in want.mmd2_interval.items()
        }
        assert record["device_family_pairs"] == [
            [q.first, q.second, q.delta, None if q.interval is None else list(q.interval), q.status]
            for q in want.pairs
        ]
        assert len(want.pairs) == 3
        assert all(q.interval is not None for q in want.pairs)
        assert all(ci is not None for ci in want.mmd2_interval.values())

    def test_section_6_9_1_s_exclusions_are_counted_by_family(self, record: dict[str, Any]) -> None:
        """'the per-family excluded-event count is reported. […] both counts are reported': on
        tiles, the positions out under the minimum and without a sub-path, and the events left
        with none (by hand from :data:`_K2_FAILURES`)."""
        assert record["device_family_exclusions"] == {
            "PEAR_portable": {
                "positions_under_minimum": 0,
                "positions_without_subpath": 0,
                "events_left": 0,
            },
            "Mindsong": {
                "positions_under_minimum": 2,
                "positions_without_subpath": 0,
                "events_left": 1,
            },
            "Orion": {
                "positions_under_minimum": 1,
                "positions_without_subpath": 1,
                "events_left": 0,
            },
        }
        assert all(
            tuple(counts) == be.PERIOD_EXCLUSION_KINDS
            for counts in record["device_family_exclusions"].values()
        )

    def test_section_6_9_3_keeps_each_category_s_mmd2_events_and_pairs(
        self, record: dict[str, Any]
    ) -> None:
        """'Per-category MMD² with bootstrap CIs; pairwise Δ_{i,j} and CIs; inter-rater κ and
        per-category event counts; the §6.9.3 verdict'. Events by hand: 60 blocks coded in turn,
        20 a category. κ is the coding's, not the evaluation's (§6.9.5's composition)."""
        acc, inputs, _ = _k2_world()
        categories = pb_.category_period_strata(
            acc.event_ids, acc.network(inputs["c_phi"]), inputs["coding"], CATEGORIES
        )
        want = pb_.run_period_stratified_test(
            categories,
            _K2_BLOCKS,
            control_id="§6.9.3",
            half="keep",
            c_phi=inputs["c_phi"],
            seed=3,
            n_boot=br.B_BS,
            min_events=_K2_MINIMUMS["events_per_category"],
        )
        assert record["event_category_events"] == dict.fromkeys(CATEGORIES, _K2_BLOCKS // 3)
        assert record["event_category_mmd2"] == dict(want.mmd2)
        assert record["event_category_mmd2_interval"] == {
            c: None if ci is None else list(ci) for c, ci in want.mmd2_interval.items()
        }
        assert record["event_category_pairs"] == [
            [q.first, q.second, q.delta, None if q.interval is None else list(q.interval), q.status]
            for q in want.pairs
        ]
        assert len(want.pairs) == 3
        assert all(q.interval is not None for q in want.pairs)
        assert all(ci is not None for ci in want.mmd2_interval.values())

    def test_section_6_9_2_keeps_beta_s_interval_the_radii_and_the_units_left_out(
        self, record: dict[str, Any]
    ) -> None:
        """'Slope β with 95% CI; number of contributing eggs; the §6.9.2 verdict; […] robustness
        across radii R ∈ {50, 100, 200} km'. The interval at α/4 holds the one at α; egg 6,
        sited at one event, is left out."""
        interval = record["population_interval"]
        (low, high), (wide_low, wide_high) = interval["0.05"], interval["0.0125"]
        assert wide_low < low < record["population_slope"] < high < wide_high
        assert set(record["population_robustness"]) == {"50", "100", "200"}
        assert all(fit is not None for fit in record["population_robustness"].values())
        assert record["population_robustness"]["100"]["beta"] == record["population_slope"]
        assert record["population_units"] == 6
        assert [6, 0.0, 0.0] in [
            u for units in record["population_excluded"].values() for u in units
        ]

    def test_section_6_9_2_keeps_the_scatter_its_figure_is_drawn_from(
        self, record: dict[str, Any]
    ) -> None:
        """'a scatter of Δ_egg against log-population with fitted line' (review round 9's fixer,
        2026-12-10). Oracles: each contributing unit's regressor is the log-population given at
        100 km; its Δ is the accumulator's tile-weighted event mean less its shadows'; and a
        straight line fitted to the record's own points by ``numpy.polyfit``, not the test's
        estimator, is the record's slope and its fitted line. Egg 6, left out, is not a point."""
        acc, inputs, _ = _k2_world()
        effects, _ = acc.site_effects()
        scatter = record["population_scatter"]
        units = [tuple(u) for u in scatter["units"]]
        assert units == [(u, 0.0, 0.0) for u in range(6)]
        assert scatter["log_population"] == [inputs["log_pop"][100.0][u] for u in units]
        assert scatter["delta"] == [effects[u].delta for u in units]
        beta, intercept = np.polyfit(scatter["log_population"], scatter["delta"], 1)
        assert scatter["fitted_line"] == {
            "beta": pytest.approx(beta, rel=1e-9),
            "intercept": pytest.approx(intercept, rel=1e-9, abs=1e-12),
        }
        assert scatter["fitted_line"]["beta"] == record["population_slope"]

    def test_section_6_9_4_keeps_its_joint_and_per_metric_results(
        self, record: dict[str, Any]
    ) -> None:
        """'Joint MMD p-value and effect size; per-metric p-values and event-vs-baseline means;
        the §6.9.4 verdict; linear- and RBF-kernel results'. The means by hand: every block holds
        two tiles, so the tile weights are equal and each arm's mean is its tiles' plain mean. The
        RBF is stated as not owed (item 18 (a)), beside the out-of-bound ratio."""
        acc, _, metrics = _k2_world()
        want = pb_.run_period_timing_test(acc.timing_vectors(), n_permutations=br.B_TIMING, seed=4)
        report = record["timing_report"]
        assert (report["run"], report["reason"], report["B"]) == (True, None, br.B_TIMING)
        assert report["joint"] == {
            "linear_p": record["timing_p"],
            "linear_statistic": want.joint_statistic,
            "rbf_p": None,
            "rbf_statistic": None,
        }
        assert report["rbf"] == br.PERIOD_RBF_NOT_OWED
        assert "out_of_bound_diagnostic" in report
        assert list(report["per_metric"]) == list(ta.METRIC_NAMES)
        for i, name in enumerate(ta.METRIC_NAMES):
            metric = report["per_metric"][name]
            assert (metric["p"], metric["statistic"]) == (
                want.per_metric_p[i],
                want.per_metric_statistic[i],
            )
            assert metric["event_mean"] == pytest.approx(metrics[:, :, 0, i].mean(), rel=1e-12)
            assert metric["baseline_mean"] == pytest.approx(metrics[:, :, 1:, i].mean(), rel=1e-12)

    def test_the_depth_facets_say_why_they_are_absent(self, record: dict[str, Any]) -> None:
        """§6.9.1's and §6.9.3's Reporting facet the MMD² by depth L ∈ {4, 5, 6}; the period rule
        is read at L = 5 alone (§5.3, item 17 (a)), and the record says so."""
        assert record["depth_facets"] == be.PERIOD_DEPTH_FACETS

    def test_the_entries_state_each_test_s_statistic(self, record: dict[str, Any]) -> None:
        """§6.9.1's and §6.9.3's statistic is each stratum's MMD², §6.9.2's β̂ and §6.9.4's the
        joint statistic, its p beside it, as on the central route; until 2026-12-09 the first two
        were ``None`` and the last was the p. Read through JSON, as the composer reads them."""
        entries = br.primary_entries(
            json.loads(json.dumps(record)),
            surviving_tests=("§6.9.1", "§6.9.2", "§6.9.3", "§6.9.4"),
            fallback_adopted=False,
            minimums=_K2_MINIMUMS,
            auxiliary={},
        )
        assert entries["device_family"]["statistic"] == record["device_family_mmd2"]
        assert entries["event_category"]["statistic"] == record["event_category_mmd2"]
        assert entries["population_density"]["statistic"] == record["population_slope"]
        timing = entries["timing_archive"]
        assert timing["statistic"] == record["timing_report"]["joint"]["linear_statistic"]
        assert timing["p"] == record["timing_p"]
        assert timing["statistic"] != timing["p"]


def _record(**verdicts: str) -> dict[str, Any]:
    at = {
        "device_family": "consistent",
        "population_density": "underpowered",
        "event_category": "not_supported",
        "timing_archive": "consistent",
        **verdicts,
    }
    return {
        "levels": {"0.05": dict(at), "0.0125": {**at, "device_family": "not_supported"}},
        "device_family_mmd2": {"Orion": 1e-4},
        "population_slope": None,
        "event_category_mmd2": {},
        "timing_p": 0.01,
    }


class TestTheDemotionReasons:
    """The reasons a test carries no verdict, one derivation shared by the record's writer and the
    main-set composer's audit. Oracle: §9.4 (K's surviving tests) and §10 (a failed dataset
    demotes the tests reading it), each reason given where both apply."""

    AUX: ClassVar[dict[str, str]] = {"§6.9.2": "§10: the population raster fails (§11)"}

    def test_each_reason_that_applies_is_given(self) -> None:
        both = br.demotion_reason("§6.9.2", surviving_tests=("§6.9.1",), auxiliary=self.AUX)
        assert both == f"{br.K_DEMOTED}; {self.AUX['§6.9.2']}"
        assert (
            br.demotion_reason("§6.9.2", surviving_tests=("§6.9.2",), auxiliary=self.AUX)
            == (self.AUX["§6.9.2"])
        )
        assert br.demotion_reason("§6.9.1", surviving_tests=(), auxiliary={}) == br.K_DEMOTED
        assert br.demotion_reason("§6.9.1", surviving_tests=("§6.9.1",), auxiliary={}) is None

    def test_section_6_9_9_is_unread_on_a_failed_egg_host_file_and_undefined_otherwise(
        self,
    ) -> None:
        failed = {"egghosts": "fails its sha256"}
        egghosts = br.mask_auxiliary(failed)
        assert egghosts is not None and egghosts == aux.demotions(failed)["§6.9.9"]
        assert br.mask_auxiliary({"raster": "fails its sha256"}) is None
        kept = ("§6.9.9",)
        assert (
            br.mask_demotion_reason(
                surviving_tests=kept, auxiliary=None, undefined=False, phase5_carrier="central"
            )
            is None
        )
        assert br.mask_demotion_reason(
            surviving_tests=kept, auxiliary=None, undefined=True, phase5_carrier="central"
        ) == (br.UNDEFINED_READING)
        # An unread test has no statistic, defined or not.
        assert br.mask_demotion_reason(
            surviving_tests=(), auxiliary=egghosts, undefined=True, phase5_carrier="central"
        ) == (f"{br.K_DEMOTED}; {egghosts}")

    def test_section_6_9_9_has_no_reading_beside_a_phase5_with_no_carrier(self) -> None:
        """Amendment 2026-12-10, second entry (the owner's decision of 2026-12-10 on round 3's I1):
        beside a Phase 5 with neither reading run, §6.9.9's entry reads "no reading: Phase 5 has no
        carrying reading", recorded as a failed auxiliary dataset's entry is, every reason that
        applies given. Oracle: that sentence, and §10's every-reason rule as the egg-host case
        reads it above. Mirror: each rule's carrier gives no such reason."""
        egghosts = br.mask_auxiliary({"egghosts": "fails its sha256"})
        assert egghosts is not None
        assert br.NO_PHASE5_READING == "no reading: Phase 5 has no carrying reading"
        kept, cut = ("§6.9.9",), ()
        for undefined in (False, True):
            # No window was read, so no statistic, defined or not.
            assert br.mask_demotion_reason(
                surviving_tests=kept, auxiliary=None, undefined=undefined, phase5_carrier=None
            ) == (br.NO_PHASE5_READING)
        assert br.mask_demotion_reason(
            surviving_tests=cut, auxiliary=egghosts, undefined=False, phase5_carrier=None
        ) == (f"{br.K_DEMOTED}; {egghosts}; {br.NO_PHASE5_READING}")
        for carrier in ("central", "period"):
            assert (
                br.mask_demotion_reason(
                    surviving_tests=kept, auxiliary=None, undefined=False, phase5_carrier=carrier
                )
                is None
            )
        # §6.9.9 reads no window exactly where the egg-host file failed or nothing carries.
        assert [
            br.mask_unread(auxiliary=a, phase5_carrier=c)
            for a in (None, egghosts)
            for c in ("central", "period", None)
        ] == [False, False, True, True, True, True]

    def test_the_levels_are_alpha_and_alpha_over_four_under_the_fallback(self) -> None:
        assert br.entry_levels(fallback_adopted=False) == ("0.05",)
        assert br.entry_levels(fallback_adopted=True) == ("0.05", "0.0125")


class TestTheEntries:
    SURVIVING = ("§6.9.1", "§6.9.2", "§6.9.4")

    def test_a_demoted_test_carries_its_reason_and_no_verdict(self) -> None:
        got = br.primary_entries(
            _record(),
            surviving_tests=self.SURVIVING,
            fallback_adopted=False,
            minimums=PROVISIONAL_MINIMUMS,
            auxiliary={},
        )
        assert (
            got["event_category"]["verdicts"] is None and "§9.4" in got["event_category"]["demoted"]
        )

    def test_both_levels_only_under_the_fallback(self) -> None:
        no = br.primary_entries(
            _record(),
            surviving_tests=self.SURVIVING,
            fallback_adopted=False,
            minimums=PROVISIONAL_MINIMUMS,
            auxiliary={},
        )
        yes = br.primary_entries(
            _record(),
            surviving_tests=self.SURVIVING,
            fallback_adopted=True,
            minimums=PROVISIONAL_MINIMUMS,
            auxiliary={},
        )
        assert no["device_family"]["verdicts"] == {"0.05": "consistent"}
        assert yes["device_family"]["verdicts"] == {"0.05": "consistent", "0.0125": "not_supported"}
        assert yes["timing_archive"]["p"] == 0.01

    def test_an_underpowered_test_names_the_minimums_it_fell_short_of(self) -> None:
        got = br.primary_entries(
            _record(),
            surviving_tests=self.SURVIVING,
            fallback_adopted=False,
            minimums=PROVISIONAL_MINIMUMS,
            auxiliary={},
        )
        assert got["population_density"]["underpowered"]["minimums"] == {
            "events_per_egg": PROVISIONAL_MINIMUMS["events_per_egg"],
            "contributing_eggs": PROVISIONAL_MINIMUMS["contributing_eggs"],
        }
        assert got["device_family"]["underpowered"] is None

    def test_section_6_9_4_is_never_underpowered_and_a_foreign_verdict_is_refused(self) -> None:
        with pytest.raises(ValueError):
            br.primary_entries(
                _record(timing_archive="underpowered"),
                surviving_tests=self.SURVIVING,
                fallback_adopted=False,
                minimums=PROVISIONAL_MINIMUMS,
                auxiliary={},
            )
        with pytest.raises(ValueError):
            br.primary_entries(
                _record(device_family="maybe"),
                surviving_tests=self.SURVIVING,
                fallback_adopted=False,
                minimums=PROVISIONAL_MINIMUMS,
                auxiliary={},
            )


class TestAFailedDatasetDemotesItsReaders:
    """§10 through the entries: a test a failed dataset reads carries no verdict and the reason."""

    SURVIVING = ("§6.9.1", "§6.9.2", "§6.9.3", "§6.9.4")
    REASON = (
        "§10: the GPW population raster fails its hash: its SHA-256 is not the frozen one (§11)"
    )

    def _entries(self, auxiliary: dict[str, str], surviving: tuple[str, ...]) -> Any:
        return br.primary_entries(
            _record(),
            surviving_tests=surviving,
            fallback_adopted=True,
            minimums=PROVISIONAL_MINIMUMS,
            auxiliary=auxiliary,
        )

    def test_only_the_named_test_is_demoted_and_the_others_are_as_they_were(self) -> None:
        clean = self._entries({}, self.SURVIVING)
        got = self._entries({"§6.9.2": self.REASON}, self.SURVIVING)
        assert got["population_density"] == {
            "section": "§6.9.2",
            "verdicts": None,
            "demoted": self.REASON,
        }
        assert clean["population_density"]["verdicts"] is not None
        for test in ("device_family", "event_category", "timing_archive"):
            assert got[test] == clean[test]

    def test_a_test_k_and_a_dataset_both_demoted_carries_both_reasons(self) -> None:
        got = self._entries({"§6.9.3": self.REASON}, ("§6.9.1", "§6.9.2", "§6.9.4"))
        demoted = got["event_category"]["demoted"]
        assert demoted == f"{br.K_DEMOTED}; {self.REASON}"


# ------------------------------------------------------------------------------------- coding


class TestTheCoding:
    """§6.9.3's coding: three files or none, the locked one the sheets' reconciliation, κ beside."""

    S = ("§6.9.1", "§6.9.3")

    @pytest.mark.parametrize(
        "given",
        [(True, False, False), (False, True, True), (True, True, False), (False, False, True)],
    )
    def test_some_files_without_the_others_are_refused(self, given: tuple[bool, ...]) -> None:
        for frozen in (True, False):
            assert br.coding_refusal(given, frozen=frozen, surviving_tests=self.S) is not None

    def test_none_given_is_refused_only_where_a_coding_is_frozen_and_section_6_9_3_survives(
        self,
    ) -> None:
        none = (False, False, False)
        assert br.coding_refusal(none, frozen=True, surviving_tests=self.S) is not None
        assert br.coding_refusal(none, frozen=False, surviving_tests=self.S) is None
        assert br.coding_refusal(none, frozen=True, surviving_tests=("§6.9.1",)) is None
        for frozen in (True, False):
            assert br.coding_refusal((True,) * 3, frozen=frozen, surviving_tests=self.S) is None

    FIRST: ClassVar[dict[int, str]] = {
        1: "broadcast_synchronous",
        2: "diffuse_onset",
        3: "scheduled_low_broadcast",
    }
    SECOND: ClassVar[dict[int, str]] = {
        1: "broadcast_synchronous",
        2: "scheduled_low_broadcast",
        3: "scheduled_low_broadcast",
    }
    # Their reconciliation by §6.9.3's rule, written out: event 2 disagrees, so unclassifiable.
    LOCKED: ClassVar[dict[int, str]] = {
        1: "broadcast_synchronous",
        2: "unclassifiable",
        3: "scheduled_low_broadcast",
    }

    def test_the_sheets_reconciliation_coding_every_event_read_passes(self) -> None:
        assert br.coding_failure(self.LOCKED, self.FIRST, self.SECOND, [1, 2, 3, 3]) is None

    def test_a_locked_coding_that_is_not_the_reconciliation_fails(self) -> None:
        for event, category in ((2, "diffuse_onset"), (1, "unclassifiable")):
            locked = {**self.LOCKED, event: category}
            assert br.coding_failure(locked, self.FIRST, self.SECOND, [1]) is not None
        fewer = {k: v for k, v in self.LOCKED.items() if k != 3}
        assert br.coding_failure(fewer, self.FIRST, self.SECOND, [1]) is not None

    def test_an_event_the_run_reads_that_nobody_coded_fails(self) -> None:
        assert br.coding_failure(self.LOCKED, self.FIRST, self.SECOND, [1, 4]) is not None

    def test_sheets_that_coded_different_events_fail_the_check(self) -> None:
        second = {**self.SECOND, 4: "diffuse_onset"}
        assert br.coding_failure(self.LOCKED, self.FIRST, second, [1]) is not None

    def test_kappa_is_cohens_on_the_tuning_set_and_on_every_coded_event_each_labelled(
        self,
    ) -> None:
        """Round 8, S2. Oracle: §9.4, κ "is computed on the tuning-set events", by hand. On all
        three: p_o = 2/3; first's counts B1 D1 S1, second's B1 S2: p_e = (1 + 2) / 9 = 1/3,
        κ = (2/3 − 1/3) / (1 − 1/3) = 1/2. On the tuning set, events 1 and 2: p_o = 1/2; first's
        B1 D1, second's B1 S1: p_e = 1/4, κ = (1/2 − 1/4) / (3/4) = 1/3."""
        got = br.kappa_entry(self.FIRST, self.SECOND, [1, 2])
        assert set(got) == {"tuning_set", "all_coded", "second_rater"}
        tuning, every = got["tuning_set"], got["all_coded"]
        assert (tuning["events"], tuning["undefined"]) == (2, None)
        assert math.isclose(tuning["kappa"], 1 / 3, rel_tol=1e-12)
        assert (every["events"], every["undefined"]) == (3, None)
        assert math.isclose(every["kappa"], 0.5, rel_tol=1e-12)

    def test_kappa_states_the_second_rater_s_model_and_limit_beside_it(self) -> None:
        """§6.9.3 (amendment 2026-12-05, third entry): the report names the second rater's model,
        ``claude-opus-5-5``, and states its limit beside κ, whatever κ reads; the limit's words are
        held to §6.9.3's own in ``tests/alternatives/test_event_category.py``."""
        one = dict.fromkeys((1, 2), "diffuse_onset")
        for first, second in ((self.FIRST, self.SECOND), (one, one)):
            assert br.kappa_entry(first, second, [1])["second_rater"] == {
                "model": "claude-opus-5-5",
                "limit": SECOND_RATER_LIMIT,
            }

    def test_kappa_undefined_is_reported_with_its_reason(self) -> None:
        one = dict.fromkeys((1, 2), "diffuse_onset")
        got = br.kappa_entry(one, one, [1])
        assert all(
            got[k]["kappa"] is None and got[k]["undefined"] for k in got if k != "second_rater"
        )
        # A tuning-set event no rater coded leaves §9.4's κ undefined; the whole sheet's is read.
        uncoded = br.kappa_entry(self.FIRST, self.SECOND, [1, 4])
        assert uncoded["tuning_set"]["kappa"] is None and uncoded["tuning_set"]["undefined"]
        assert uncoded["all_coded"]["undefined"] is None

    def test_kappa_states_each_copy_read_once_and_reads_none_of_its_codes(self) -> None:
        """The owner's decision of 2026-12-09, item 3 (a): §9.4's κ reads a window two tuning
        events register identically once, by the first event's codes. Here event 3 is a copy whose
        window event 1 reads, so κ reads events 1 and 2 (1/3, as above), and the copy is stated
        with whether each rater coded it as event 1: by hand, the first rater S against B, the
        second S against B, neither alike. Recoding the copy moves no κ and flips its statement.
        A rater who left either uncoded is stated as ``None``."""
        copy = [{"event": 3, "read_by": 1}]
        got = br.kappa_entry(self.FIRST, self.SECOND, [1, 2], copy)["tuning_set"]
        assert (got["events"], got["undefined"]) == (2, None)
        assert math.isclose(got["kappa"], 1 / 3, rel_tol=1e-12)
        assert got["read_once"] == [
            {"event": 3, "read_by": 1, "coded_alike": {"first": False, "second": False}}
        ]
        alike = {**self.SECOND, 3: self.SECOND[1]}
        recoded = br.kappa_entry(self.FIRST, alike, [1, 2], copy)["tuning_set"]
        assert recoded["kappa"] == got["kappa"]
        assert recoded["read_once"][0]["coded_alike"] == {"first": False, "second": True}
        unread = {k: v for k, v in self.SECOND.items() if k != 3}
        partial = br.kappa_entry(self.FIRST, unread, [1, 2], copy)["tuning_set"]
        assert partial["read_once"][0]["coded_alike"] == {"first": False, "second": None}
        assert br.kappa_entry(self.FIRST, self.SECOND, [1, 2])["tuning_set"]["read_once"] == []

    def test_the_tuning_set_events_are_the_plan_s_at_the_headline_duration(self) -> None:
        """Oracle: the tuning set is 1998-08-01 to 1999-12-31 (``gcpsig.config.TUNING_SET``)."""
        registry = EventRegistry(
            events=(
                _registry_event(0, date(1999, 6, 1), 3),
                _registry_event(1, date(2010, 1, 25), 3),
            )
        )
        assert br.tuning_event_ids(registry) == [1]

    def test_with_no_coding_read_every_event_reads_unclassifiable(self) -> None:
        assert br.unread_coding([3, 1, 3]) == {1: "unclassifiable", 3: "unclassifiable"}


# ------------------------------------------------------------------------------------- §6.9.9


def _mask_result(fires: bool) -> Any:
    from gcpsig.alternatives.attribution import MaskFamily
    from gcpsig.alternatives.mask_family import SIGN_TIER_GATED, MaskFamilyResult

    return MaskFamilyResult(
        statistic=0.01,
        p_value=0.004 if fires else 0.4,
        alpha=0.05,
        n_permutations=10_000,
        magnitude_fires=fires,
        sign_tier=SIGN_TIER_GATED,
        verdict=MaskFamily.MAGNITUDE_ONLY if fires else MaskFamily.NOT_SUPPORTED,
        classes={},
        statistic_interval=(0.0, 0.02),
        n_events=12,
        exploratory_reason=None,
    )


#: No event read and no pair left out: the excesses the stand-in tests are handed.
_NONE = mf.PairExcesses((), 0)


class TestSection699sEntry:
    SURVIVING = ("§6.9.1", "§6.9.9")

    def test_a_surviving_test_reads_its_verdict_tier_and_p_at_b_10000(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        asked: list[int] = []

        def run(excesses: Any, *, seed: int, n_permutations: int, exploratory_reason: Any) -> Any:
            asked.append(n_permutations)
            return _mask_result(True)

        monkeypatch.setattr(mf, "run_mask_family_test", run)
        entry = br.mask_family_entry(
            _NONE,
            surviving_tests=self.SURVIVING,
            seed=1,
            exploratory_reason=None,
            auxiliary=None,
            phase5_carrier="central",
        )
        assert asked == [10_000]
        assert (entry["verdict"], entry["sign_tier"], entry["p"]) == (
            "magnitude_only",
            "gated",
            0.004,
        )
        assert entry["demoted"] is None and entry["undefined"] is None
        assert entry["result"]["verdict"] == "magnitude_only"

    def test_a_demoted_test_reads_demoted_and_keeps_its_result(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(mf, "run_mask_family_test", lambda *a, **kw: _mask_result(True))
        entry = br.mask_family_entry(
            _NONE,
            surviving_tests=("§6.9.1",),
            seed=1,
            exploratory_reason=None,
            auxiliary=None,
            phase5_carrier="central",
        )
        assert entry["verdict"] == "demoted" and "§9.4" in entry["demoted"]
        assert entry["result"]["p_value"] == 0.004

    def test_an_undefined_statistic_reads_demoted_with_its_reason(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The owner's decision of 2026-12-05: not evaluable reads demoted, never not_supported."""

        def undefined(*a: Any, **kw: Any) -> Any:
            raise ValueError("§6.9.9 reads no deterministic pair or no any-Mindsong pair")

        monkeypatch.setattr(mf, "run_mask_family_test", undefined)
        kept = br.mask_family_entry(
            _NONE,
            surviving_tests=self.SURVIVING,
            seed=1,
            exploratory_reason=None,
            auxiliary=None,
            phase5_carrier="central",
        )
        assert kept["verdict"] == "demoted" and "result" not in kept
        assert kept["demoted"] == br.UNDEFINED_READING
        assert kept["undefined"] == "§6.9.9 reads no deterministic pair or no any-Mindsong pair"
        # K's demotion, where there is one, is the reason recorded; the undefined beside it.
        demoted = br.mask_family_entry(
            _NONE,
            surviving_tests=("§6.9.1",),
            seed=1,
            exploratory_reason=None,
            auxiliary=None,
            phase5_carrier="central",
        )
        assert demoted["verdict"] == "demoted" and "§9.4" in demoted["demoted"]
        assert demoted["undefined"]

    def test_a_failed_egg_host_file_reads_demoted_and_is_not_run(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def never(*a: Any, **kw: Any) -> Any:
            raise AssertionError("§6.9.9 run without its families")

        monkeypatch.setattr(mf, "run_mask_family_test", never)
        reason = "§10: the locked egg-host file fails its hash (§11)"
        kept = br.mask_family_entry(
            _NONE,
            surviving_tests=self.SURVIVING,
            seed=1,
            exploratory_reason=None,
            auxiliary=reason,
            phase5_carrier="central",
        )
        assert kept["verdict"] == "demoted" and kept["demoted"] == reason
        assert "result" not in kept and kept["undefined"] is None
        both = br.mask_family_entry(
            _NONE,
            surviving_tests=("§6.9.1",),
            seed=1,
            exploratory_reason=None,
            auxiliary=reason,
            phase5_carrier="central",
        )
        assert both["demoted"] == f"{br.K_DEMOTED}; {reason}"

    def test_a_phase5_with_no_carrier_reads_no_reading_and_is_not_run(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Amendment 2026-12-10, second entry: beside a Phase 5 with neither reading run, §6.9.9 has
        no windows, no test is run, and the entry is the one a failed egg-host file gives (above),
        its reason "no reading: Phase 5 has no carrying reading". Oracle: that entry's shape, typed
        here by hand."""

        def never(*a: Any, **kw: Any) -> Any:
            raise AssertionError("§6.9.9 run beside a Phase 5 with no carrier")

        monkeypatch.setattr(mf, "run_mask_family_test", never)
        entry = br.mask_family_entry(
            _NONE,
            surviving_tests=self.SURVIVING,
            seed=1,
            exploratory_reason=None,
            auxiliary=None,
            phase5_carrier=None,
        )
        assert entry == {
            "section": "§6.9.9",
            "verdict": "demoted",
            "demoted": "no reading: Phase 5 has no carrying reading",
            "undefined": None,
            "n_events": None,
            "pairs_left_out": None,
        }


CONFIG5 = Phase5Config(
    effect_floor=1e-3, period_floor=1.4e-3, B=99, bootstrap_resamples=99, null_draws=30
)
SPAN = {"first_day": "2000-01-01", "last_day": "2015-12-31"}
HOLD = {"verdict": "/p1.json", "sha256": "d" * 64, "git_commit": "c" * 40}


def _phase5_doc(**change: Any) -> dict[str, Any]:
    from dataclasses import asdict

    doc: dict[str, Any] = {
        "synthetic_stand_in": False,
        "phase1_verdict": dict(HOLD),
        "span": dict(SPAN),
        "registry": {"path": "/r.html", "sha256": "a" * 64},
        "primary": {"reading": {"carrier": "central"}},
        "events": [3, 1, 2],
        "period_events": [1, 2],
        "provenance": {"config": asdict(CONFIG5), "import_manifest": {"clean": True}},
    }
    doc.update(change)
    return doc


def _failures(doc: dict[str, Any], **kw: Any) -> list[str]:
    args: dict[str, Any] = {
        "synthetic_stand_in": False,
        "phase1_verdict": HOLD,
        "span": SPAN,
        "registry_sha256": "a" * 64,
        "config": CONFIG5,
        **kw,
    }
    return br.phase5_record_failures(doc, **args)


class TestThePhase5RecordIsThisRuns:
    def test_this_run_s_record_passes(self) -> None:
        assert _failures(_phase5_doc()) == []

    @pytest.mark.parametrize(
        "change",
        [
            {"synthetic_stand_in": True},
            {"phase1_verdict": {**HOLD, "sha256": "e" * 64}},
            {"phase1_verdict": {**HOLD, "git_commit": "b" * 40}},
            {"span": {**SPAN, "last_day": "2014-12-31"}},
            {"registry": {"path": "/r.html", "sha256": "b" * 64}},
            {"events": ["3", 1, 2]},
            {"period_events": [1, True]},
        ],
        ids=["kind", "verdict", "commit", "span", "registry", "event-as-text", "event-as-bool"],
    )
    def test_each_field_changed_alone_is_refused(self, change: dict[str, Any]) -> None:
        assert len(_failures(_phase5_doc(**change))) == 1

    @pytest.mark.parametrize(
        "reading",
        [{"reading": {"carrier": "combined"}}, {}],
        ids=["neither-rule", "no-reading"],
    )
    def test_a_carrier_that_is_not_a_rule_is_refused(self, reading: dict[str, Any]) -> None:
        """A carrier neither rule nor none, or no reading to read it from, is refused, as the
        supplementaries' checks refuse it. A record naming no carrier is read
        (:meth:`test_a_phase5_with_neither_reading_run_is_read_with_no_carrier`); until 2026-12-10
        it was refused here too, its id ``none`` in this parametrisation (round 3, I1)."""
        failures = _failures(_phase5_doc(primary=reading))
        assert failures and all("carr" in f for f in failures)
        assert (
            sr.phase5_record_failures(
                _phase5_doc(primary=reading),
                synthetic_stand_in=False,
                phase1_verdict=HOLD,
                span=SPAN,
                registry_sha256="a" * 64,
                config=CONFIG5,
            )
            == failures[:1]
        )

    def test_a_record_with_no_carrier_field_is_refused(self) -> None:
        """A reading that states no carrier at all is not one that states none: the record Phase 5
        writes beside neither reading run carries ``carrier`` ``None`` (amendment 2026-12-07,
        second entry), so a record without the field is not that record."""
        failures = _failures(_phase5_doc(primary={"reading": {}}))
        assert len(failures) == 1 and "carr" in failures[0]

    def test_a_phase5_with_neither_reading_run_is_read_with_no_carrier(self, tmp_path: Any) -> None:
        """Amendment 2026-12-10, second entry (the owner's decision of 2026-12-10 on round 3's I1):
        beside a Phase 5 with neither reading run, whose record names no carrier (amendment
        2026-12-07, second entry), §6.9.9 has no reading and §6.9.1–§6.9.4 run as usual, so the
        battery reads the record, as the supplementaries do. Oracle: the supplementaries' checks and
        reader on the same file, which read ``None`` as no carrier."""
        doc = _phase5_doc(primary={"reading": {"carrier": None}})
        assert _failures(doc) == []
        path = tmp_path / "phase5_record.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        args: dict[str, Any] = {
            "synthetic_stand_in": False,
            "phase1_verdict": HOLD,
            "span": SPAN,
            "registry_sha256": "a" * 64,
            "config": CONFIG5,
        }
        got = br.read_phase5_carrier(path, **args)
        assert (got.carrier, got.event_ids, got.period_event_ids) == (None, (3, 1, 2), (1, 2))
        assert got == sr.read_phase5_carrier(path, **args)

    def test_the_record_s_events_and_carrier_are_read_as_the_supplementaries_read_them(
        self, tmp_path: Any
    ) -> None:
        path = tmp_path / "phase5_record.json"
        path.write_text(json.dumps(_phase5_doc()), encoding="utf-8")
        got = br.read_phase5_carrier(
            path,
            synthetic_stand_in=False,
            phase1_verdict=HOLD,
            span=SPAN,
            registry_sha256="a" * 64,
            config=CONFIG5,
        )
        assert (got.carrier, got.event_ids, got.period_event_ids) == ("central", (3, 1, 2), (1, 2))
        assert got == sr.read_phase5_carrier(
            path,
            synthetic_stand_in=False,
            phase1_verdict=HOLD,
            span=SPAN,
            registry_sha256="a" * 64,
            config=CONFIG5,
        )

    @pytest.mark.parametrize(
        ("where", "spelled"),
        [
            (("synthetic_stand_in",), 0),
            (("provenance", "config", "B"), 99.0),
            (("provenance", "config", "effect_floor"), "0.001"),
            (("provenance", "import_manifest", "clean"), 1),
        ],
        ids=["kind-as-int", "count-as-float", "number-as-text", "clean-as-int"],
    )
    def test_a_value_spelled_as_another_type_is_refused(
        self, where: tuple[str, ...], spelled: Any
    ) -> None:
        """Each value is read by its type, as the main-set composer reads a record's numbers and
        counts: a bool is not ``0`` or ``1``, a count not a float, a number not its text. ``==``
        reads the first two as the value they spell; ``float()`` would read the third."""
        doc = _phase5_doc()
        node = doc
        for key in where[:-1]:
            node = node[key]
        node[where[-1]] = spelled
        assert len(_failures(doc)) == 1

    def test_other_registered_values_or_a_dirty_tree_are_refused(self) -> None:
        from dataclasses import asdict, replace

        other = _phase5_doc()
        other["provenance"]["config"] = asdict(replace(CONFIG5, B=100))
        assert len(_failures(other)) == 1
        dirty = _phase5_doc()
        dirty["provenance"]["import_manifest"] = {"clean": False}
        assert len(_failures(dirty)) == 1
        # A dry run's record is read from any tree, and names no verdict.
        dry = _phase5_doc(synthetic_stand_in=True, phase1_verdict=None)
        dry["provenance"]["import_manifest"] = {"clean": False}
        assert _failures(dry, synthetic_stand_in=True, phase1_verdict=None) == []


# ------------------------------------------------------------------------------- §6.9.5, §6.9.6


def _event(event_id: int, start: datetime) -> Any:
    return br.HeadlineEvent(
        event_id=event_id,
        t_start=start,
        window=_synthetic(start, 60),
        baselines=(_synthetic(start + timedelta(hours=1), 60),),
    )


def test_each_stratum_s_composition_is_counted_by_its_utc_weekday() -> None:
    # T0 is a Monday. Events on Monday, Monday, Wednesday, Saturday and Sunday.
    assert T0.weekday() == 0
    days = {1: 0, 2: 0, 3: 2, 4: 5, 5: 6}
    coding = {1: "scheduled", 2: "unscheduled", 3: "scheduled", 4: "scheduled", 5: "unclassifiable"}
    events = [_event(e, T0 + timedelta(days=d, hours=3)) for e, d in days.items()]
    composition = br.stratum_composition(events, coding)
    assert composition["weekday"] == {"scheduled": 2, "unscheduled": 1}
    assert composition["weekend"] == {"scheduled": 1, "unclassifiable": 1}
    # Keyed as the stratification names its strata, so each composition sits beside its stratum.
    assert composition["Mon"] == {"scheduled": 1, "unscheduled": 1}
    assert composition["Wed"] == {"scheduled": 1}
    assert composition["Sat"] == {"scheduled": 1}
    assert composition["Sun"] == {"unclassifiable": 1}
    assert composition["Tue"] == composition["Thu"] == composition["Fri"] == {}
    assert len(composition) == 9


def test_with_no_coding_read_section_6_9_5_reports_no_composition_and_why(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import gcpsig.alternatives.day_of_week as dow
    import gcpsig.alternatives.spectral_band as sb

    monkeypatch.setattr(dow, "run_day_of_week_analysis", lambda *a, **kw: SimpleNamespace())
    monkeypatch.setattr(sb, "run_spectral_band_analysis", lambda *a, **kw: SimpleNamespace())
    monkeypatch.setattr(br, "asdict", lambda result: {})
    events = [_event(1, T0)]
    read = br.exploratory_entries(
        events, coding={1: "scheduled"}, coding_unread=None, c_phi=0.5, seeds=br.run_seeds()
    )
    assert read["§6.9.5"]["composition"] == br.stratum_composition(events, {1: "scheduled"})
    assert read["§6.9.5"]["composition_unread"] is None
    unread = br.exploratory_entries(
        events,
        coding=br.unread_coding([1]),
        coding_unread="the locked event-category coding fails its hash",
        c_phi=0.5,
        seeds=br.run_seeds(),
    )
    assert unread["§6.9.5"]["composition"] is None
    assert (
        unread["§6.9.5"]["composition_unread"] == "the locked event-category coding fails its hash"
    )


def test_a_run_with_no_headline_events_records_each_refusal() -> None:
    entries = br.exploratory_entries(
        [], coding={}, coding_unread=None, c_phi=0.5, seeds=br.run_seeds()
    )
    assert set(entries) == {"§6.9.5", "§6.9.6"}
    for entry in entries.values():
        assert entry["refused"] and set(entry) == {"reading", "refused"}


# ----------------------------------------------------------------------------- the network tie


def _network(rng: np.random.Generator, *, shift: float = 0.0) -> be.BatteryData:
    """Eight events and three baselines each, as their headline features (depth 5) stand."""
    dim = sum(4**n for n in range(1, HEADLINE_DEPTH + 1))
    data = be.new_battery_data()
    for event in range(8):
        data.event_ids.append(event)
        data.baseline_owners.extend([event] * 3)
        data.network_events.append(rng.standard_normal(dim) + shift)
        data.network_baselines.extend(list(rng.standard_normal((3, dim))))
    return data


def test_the_central_battery_is_held_to_test_a_s_statistic_within_its_tolerance() -> None:
    """Round 8, R4. Oracle: Test A's statistic, the unbiased linear MMD² of the φ-weighted rows
    (``linear_mmd_squared``), and the estimator terms' scale, the larger arm's mean squared norm
    summed row by row. The tie passes the statistic itself and anything within
    :data:`br.NETWORK_TIE_RTOL` of that scale, and refuses a statistic twice as far, a contrast
    with one event's row moved, and a stratum with no MMD²."""
    data = _network(np.random.default_rng(4), shift=0.05)
    events = phi_weight(np.asarray(data.network_events), c=0.5, depth=HEADLINE_DEPTH)
    baselines = phi_weight(np.asarray(data.network_baselines), c=0.5, depth=HEADLINE_DEPTH)
    statistic = float(linear_mmd_squared(events, baselines))
    scale = max(sum(float(r @ r) for r in rows) / len(rows) for rows in (events, baselines))
    step = br.NETWORK_TIE_RTOL * scale

    def tie(network: float | None, stated: float) -> str | None:
        return br.network_tie_failure(data, network, stated, c_phi=0.5)

    assert tie(statistic, statistic) is None
    assert tie(statistic, statistic + 0.5 * step) is None
    assert tie(statistic, statistic - 0.5 * step) is None
    assert isinstance(tie(statistic, statistic + 2 * step), str)
    assert isinstance(tie(statistic, statistic - 2 * step), str)
    assert isinstance(tie(None, statistic), str)
    other = _network(np.random.default_rng(4), shift=0.05)
    other.network_events[0] = other.network_events[0] + 0.1
    moved = float(
        linear_mmd_squared(
            phi_weight(np.asarray(other.network_events), c=0.5, depth=HEADLINE_DEPTH), baselines
        )
    )
    assert isinstance(tie(moved, statistic), str)


def _period_tiles(rng: np.random.Generator) -> list[np.ndarray]:
    """Eight blocks' raw tile features, ``(6, tiles, width)``, one to three kept tiles a block, the
    sign-flipping coordinates a tenth of the others, so the halves' scales differ a hundredfold."""
    width = sum(4**n for n in range(1, PERIOD_DEPTH + 1))
    flip = np.concatenate(list(pr.feature_groups(PERIOD_DEPTH)[1::2]))
    tiles = [rng.standard_normal((6, int(n), width)) + 0.01 for n in rng.integers(1, 4, size=8)]
    for block in tiles:
        block[:, :, flip] *= 0.1
    return tiles


def _period_accumulated(tiles: list[np.ndarray]) -> pb_.PeriodAccumulator:
    acc = pb_.PeriodAccumulator(families=())
    for b, block in enumerate(tiles):
        positions = [
            [
                pb_.TileReading(
                    start=T0 + timedelta(days=b, minutes=15 * i),
                    network=block[j, i],
                    network_read=True,
                    family={},
                    failed={},
                    squares={},
                    metrics=None,
                )
                for j in range(6)
            ]
            for i in range(block.shape[1])
        ]
        acc.add_block(b, positions)
    return acc


@pytest.mark.parametrize("half", ["keep", "flip"])
def test_the_period_battery_is_held_to_test_a_s_period_statistic_within_its_tolerance(
    half: pr.Half,
) -> None:
    """Round 9, the behaviour lens's lead: where the period rule carries, the battery's network
    stratum is its carrying half. Oracle: Test A's period statistic, Phase 3's
    (``phase3.period.period_reading``: :func:`pr.run_period_test` on the block sums at c), on
    block sums built here tile by tile as Phase 3 defines them, each schedule's features summed
    and each level-half's squared norms; and the terms' scale, the larger arm's tile-weighted
    mean squared norm on the half's coordinates, summed tile by tile. The tie passes the
    statistic and anything within :data:`br.NETWORK_TIE_RTOL` of that scale, and refuses a
    statistic twice as far, the other half's statistic, a contrast with one tile moved, and a
    stratum with no statistic. The halves' scales differ a hundredfold here
    (:func:`_period_tiles`), so a tie read in the other half's unit is seen."""
    tiles = _period_tiles(np.random.default_rng(9))
    groups = pr.feature_groups(PERIOD_DEPTH)
    raw = pr.BlockSums(
        sums=np.stack([block.sum(axis=1) for block in tiles]),
        squares=np.asarray(
            [
                [[sum(float(f[g] @ f[g]) for f in block[j]) for g in groups] for j in range(6)]
                for block in tiles
            ]
        ),
        n_tiles=np.asarray([block.shape[1] for block in tiles], dtype=np.int64),
    )
    phase3 = pr.run_period_test(
        raw.at_c(0.5, depth=PERIOD_DEPTH),
        depth=PERIOD_DEPTH,
        n_permutations=10,
        seed=1,
        exploratory_reason="unit test: the tie reads the observed statistic alone",
    )
    statistic = phase3.statistic_keep if half == "keep" else phase3.statistic_flip
    other = phase3.statistic_flip if half == "keep" else phase3.statistic_keep
    coordinates = np.concatenate(list(groups[0 if half == "keep" else 1 :: 2]))
    weights = [block.shape[1] ** pr.TILE_WEIGHT_POWER for block in tiles]
    total = sum(w * block.shape[1] for w, block in zip(weights, tiles, strict=True))

    def norms(block: np.ndarray, schedules: slice) -> float:
        weighted = phi_weight(
            block[schedules].reshape(-1, block.shape[2]), c=0.5, depth=PERIOD_DEPTH
        )
        return float((weighted[:, coordinates] ** 2).sum())

    event = sum(w * norms(b, slice(0, 1)) for w, b in zip(weights, tiles, strict=True)) / total
    shadow = sum(w * norms(b, slice(1, 6)) for w, b in zip(weights, tiles, strict=True)) / (
        5 * total
    )
    step = br.NETWORK_TIE_RTOL * max(event, shadow)
    acc = _period_accumulated(tiles)
    assert pb_.period_term_scale(acc.network(0.5), half) == pytest.approx(
        max(event, shadow), rel=1e-12
    )

    def tie(network: float | None, stated: float) -> str | None:
        return br.period_network_tie_failure(acc, network, stated, c_phi=0.5, half=half)

    # The battery's own reading of the same tiles, as evaluate_period records it.
    held = pb_.period_stratum_statistic(
        pb_.PeriodStratum("network", tuple(range(len(tiles))), acc.network(0.5)),
        half,
        depth=PERIOD_DEPTH,
    )
    assert tie(held, statistic) is None
    assert tie(statistic, statistic) is None
    assert tie(statistic, statistic + 0.5 * step) is None
    assert tie(statistic, statistic - 0.5 * step) is None
    assert isinstance(tie(statistic, statistic + 2 * step), str)
    assert isinstance(tie(statistic, statistic - 2 * step), str)
    assert isinstance(tie(other, statistic), str)
    assert isinstance(tie(None, statistic), str)
    moved = [block.copy() for block in tiles]
    moved[0][0, 0] += 0.1
    shifted = pb_.period_stratum_statistic(
        pb_.PeriodStratum(
            "network", tuple(range(len(tiles))), _period_accumulated(moved).network(0.5)
        ),
        half,
        depth=PERIOD_DEPTH,
    )
    assert isinstance(tie(shifted, statistic), str)
