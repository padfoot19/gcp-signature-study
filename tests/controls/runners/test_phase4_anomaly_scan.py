"""Tests for ``gcpsig.controls.runners.phase4_anomaly_scan``: the scan, then the §6.6 aggregate.

Cover:

- End-to-end: the real scan and the real §6.6 test on a tiny synthetic pseudo-archive, with real
  events. The verdict carries every event arm, and the windows the aggregate scored are exactly
  the ones the scan emitted (the holdout, zero-egg windows and the two overrunning end positions
  absent).
- The headline arm decides the zone, and only it (arm (iii), the Include column ignored, reads the
  rejected events and decides nothing): an effect planted in the New-Year events makes
  the all-events arm significant and the verdict ``not_enriched``; one planted in the Peace-Day
  events makes the headline significant and the Peace-Day arm not. These run the real aggregate on
  a 400-day grid, with the scan substituted, since a p below 0.01 needs 100 or more whole-day shifts.
- A headline with no event raises; a Peace-Day arm with no event is reported ``None`` and does not
  stop the verdict.
- ``synthetic_stand_in`` flows through (top-level field + ``config_echo``).
- Refuse-overwrite discipline propagated from ``write_verdict``.
- The ``config_echo`` audit table, enumerated explicitly, with values from the pre-registration.
- The runner's signature defaults are the production values.
- Determinism: two calls with the same inputs produce equal verdicts.
- Lock-in aggregator integration on the verdicts the runner writes: a dry run at the registered
  values draws no Phase-4 finding in either zone; an override and a real (non-stand-in) verdict are
  refused (amendment 2026-10-02: a real verdict is a main-set run before lock-in).
- Real-archive integration ``@pytest.mark.integration`` + ``@pytest.mark.xfail``.
"""

from __future__ import annotations

import dataclasses
import inspect
import json
import os
import time
from collections.abc import Iterator, Sequence
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, ClassVar

import numpy as np
import pandas as pd
import pytest

import gcpsig.anomaly as anomaly
import gcpsig.anomaly.scan as scan_module
from gcpsig.anomaly import EventWindow
from gcpsig.anomaly.enrichment import (
    box_pierce,
    build_aggregate_score_field,
    cross_day_structure,
    daily_means,
)
from gcpsig.anomaly.scan import ScanResult
from gcpsig.config import RNG_SEED
from gcpsig.controls.runners import (
    KNOWN_CONTROL_IDS,
    SEVERITY_REFUSAL,
    LockInVerdict,
    Phase4AnomalyScanResult,
    aggregate_verdicts,
    run_phase4_anomaly_scan,
    write_phase4_anomaly_scan_verdict,
)
from gcpsig.controls.runners import phase4_anomaly_scan as runner
from gcpsig.controls.runners.phase4_anomaly_scan import (
    ARMS,
    VERDICT_ZONE_SEVERITY,
    compose_phase4_anomaly_scan,
)
from gcpsig.controls.runners.phase4_anomaly_scan import (
    CONTROL_ID as PHASE4_ANOMALY_SCAN_CONTROL_ID,
)
from gcpsig.controls.runners.phase4_enrichment_control import events_digest
from gcpsig.controls.synthetic import BinomialNullGenerator, PseudoArchiveEmitter

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


_FIXED_TIMESTAMP = datetime(2026, 5, 16, 0, 0, 0, tzinfo=timezone.utc)
_FIXED_GIT_COMMIT = "deadbeef" * 5  # 40-char synthetic SHA

#: The pseudo-archive's first day: away from both excluded date ranges, so its events sit in every arm.
_ARCHIVE_START = date(2000, 3, 1)
_N_DAYS = 4


def _ts(text: str) -> pd.Timestamp:
    return pd.Timestamp(text, tz="UTC")


#: Two events inside the 4-day pseudo-archive, one of them spanning two registered windows.
_EVENTS: tuple[EventWindow, ...] = (
    EventWindow(1, _ts("2000-03-02 06:00"), _ts("2000-03-02 07:00")),
    EventWindow(2, _ts("2000-03-03 12:00"), _ts("2000-03-03 12:30")),
    EventWindow(2, _ts("2000-03-03 15:00"), _ts("2000-03-03 16:00")),
)


def _emit_synthetic_archive(archive_dir: Path, *, seed: int = 1) -> None:
    """A synthetic-null pseudo-archive of ``_N_DAYS`` days from ``_ARCHIVE_START``, 4 eggs."""
    archive_dir.mkdir(parents=True, exist_ok=True)
    emitter = PseudoArchiveEmitter(out_dir=archive_dir, egg_ids=tuple(range(1, 5)))
    last_day = _ARCHIVE_START + timedelta(days=_N_DAYS - 1)
    emitter.emit(_ARCHIVE_START, last_day, BinomialNullGenerator(), seed=seed)


def _default_date_range() -> tuple[datetime, datetime]:
    start = datetime(
        _ARCHIVE_START.year, _ARCHIVE_START.month, _ARCHIVE_START.day, tzinfo=timezone.utc
    )
    return start, start + timedelta(days=_N_DAYS)


def _run_with_synthetic_archive(
    tmp_path: Path,
    *,
    synthetic_stand_in: bool = True,
    events: Sequence[EventWindow] = _EVENTS,
    **runner_overrides: Any,
) -> Phase4AnomalyScanResult:
    """Run the full pipeline — real scan, real aggregate — against ``tmp_path``-scoped fixtures.

    ``k_neighbors`` is reduced so a run takes seconds; the production default is pinned by
    :class:`TestPreregConstantsInSync`.
    """
    archive = tmp_path / "archive"
    _emit_synthetic_archive(archive)
    start, end = _default_date_range()
    kwargs: dict[str, Any] = {
        "archive_dir": archive,
        "start_date": start,
        "end_date": end,
        "events": events,
        "rejected_events": (),
        "holdout_cache_dir": tmp_path / "cache",
        "synthetic_stand_in": synthetic_stand_in,
        "k_neighbors": 15,
    }
    kwargs.update(runner_overrides)
    return run_phase4_anomaly_scan(**kwargs)


@pytest.fixture(scope="module")
def shared_run(tmp_path_factory: pytest.TempPathFactory) -> Phase4AnomalyScanResult:
    """One real-pipeline run, shared by the tests that only read its result."""
    return _run_with_synthetic_archive(tmp_path_factory.mktemp("phase4_shared"))


def _read_verdict(result: Phase4AnomalyScanResult, path: Path) -> dict[str, Any]:
    write_phase4_anomaly_scan_verdict(
        result, path, timestamp=_FIXED_TIMESTAMP, git_commit=_FIXED_GIT_COMMIT
    )
    payload: dict[str, Any] = json.loads(path.read_text())
    return payload


# --- A substituted scan on a 400-day grid, for the tests that need a significant p ----------------

_LONG_START = datetime(2000, 3, 1, tzinfo=timezone.utc)
#: 202 whole weeks: under the whole-week-shift null the smallest p is 1/n_weeks, and the min-p counts
#: the other rule's top shift against the calendar, so p < 0.01 needs about 200 weeks to be reachable
#: by a calendar that tops one rule (400 days, 58 weeks, could not reach it).
_LONG_DAYS = 1_414
_WINDOWS_PER_DAY = 288


def _slot_event(event_id: int, day: str, hour: int) -> EventWindow:
    """A 30-minute event at ``hour``:00 on ``day``.

    Each event in a test gets its own hour, and 30 minutes separate neighbouring slots, so no
    window overlaps two events and no whole-day shift moves one event onto another's windows: a
    planted effect is seen by the events it was planted in and by nothing in the null.
    """
    start = _ts(f"{day} {hour:02d}:00")
    return EventWindow(event_id, start, start + pd.Timedelta(minutes=30))


#: Twelve ordinary events, three on 20-22 September, four within three days of 1 January.
_ORDINARY = tuple(
    _slot_event(100 + i, day, i)
    for i, day in enumerate(
        (
            "2000-04-03",
            "2000-04-29",
            "2000-05-17",
            "2000-06-08",
            "2000-06-30",
            "2000-07-21",
            "2000-08-11",
            "2000-08-30",
            "2000-10-09",
            "2000-10-27",
            "2000-11-15",
            "2001-02-12",
        )
    )
)
_PEACE_DAY = tuple(
    _slot_event(200 + i, day, 12 + i)
    for i, day in enumerate(("2000-09-20", "2000-09-21", "2000-09-22"))
)
_NEW_YEAR = tuple(
    _slot_event(300 + i, day, 15 + i)
    for i, day in enumerate(("2000-12-30", "2000-12-31", "2001-01-01", "2001-01-02"))
)


def _long_scores(
    planted: Sequence[EventWindow],
    delta: float = 5.0,
    *,
    over_null_bar: Sequence[pd.Timestamp] = (),
) -> pd.DataFrame:
    """Every window of the 400-day grid scored, iid normal, ``delta`` added where ``planted`` sits.

    The windows starting at ``over_null_bar`` are over §4.2's null-trial bar, as the scan's
    ``over_null_bar`` column records it (amendment 2026-12-08, twenty-seventh entry); no other is.

    The seed is chosen so the arms carrying no effect sit mid-range — p = 0.64 for the headline and
    0.41 for the Peace-Day arm when the effect is in the New-Year events — rather than beside the
    cut: the first seed tried put the effect-free headline at 0.0125, one shift above 0.01, where a
    harmless change to the de-seasonalisation could flip a test for the wrong reason. Planted arms
    reach the floor, 1/400, at every seed checked.
    """
    starts = pd.date_range(_LONG_START, periods=_LONG_DAYS * _WINDOWS_PER_DAY, freq="300s")
    scores = np.random.default_rng(5).standard_normal(starts.size)
    for ew in planted:
        overlap = (starts < ew.end) & (starts + pd.Timedelta(seconds=900) > ew.start)
        scores[overlap] += delta
    over = starts.isin(list(over_null_bar))
    assert int(over.sum()) == len(over_null_bar)
    return pd.DataFrame({"window_start": starts, "score": scores, "over_null_bar": over})


@pytest.fixture
def substitute_scan(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    """Replace the fitted scan with a given score frame; the §6.6 test itself runs for real.

    Yields a dict: set ``"scores"`` before calling the runner; ``"holdout_seen"`` records the
    holdout the runner handed the scan. ``"fit_counts"`` and ``"scan_counts"``, each (no feature,
    partial), are the unscored windows the fit and the scan report, (0, 0) unless set.
    """
    state: dict[str, Any] = {"fit_counts": (0, 0), "scan_counts": (0, 0)}
    holdout = (datetime(2000, 3, 5, tzinfo=timezone.utc),)

    def fake_fit(*args: Any, **kwargs: Any) -> SimpleNamespace:
        skipped, partial = state["fit_counts"]
        return SimpleNamespace(
            scorer=object(),
            holdout_window_starts=holdout,
            n_holdout_skipped_windows=skipped,
            n_holdout_partial_windows=partial,
        )

    def fake_scan(*args: Any, holdout_window_starts: Any, **kwargs: Any) -> ScanResult:
        state["holdout_seen"] = holdout_window_starts
        skipped, partial = state["scan_counts"]
        return ScanResult(
            scores=state["scores"], n_skipped_windows=skipped, n_partial_windows=partial
        )

    monkeypatch.setattr(scan_module, "fit_holdout_scorer", fake_fit)
    monkeypatch.setattr(scan_module, "run_scan", fake_scan)
    state["holdout"] = holdout
    yield state


def _run_long(
    tmp_path: Path,
    events: Sequence[EventWindow],
    *,
    synthetic_stand_in: bool = True,
    rejected: Sequence[EventWindow] = (),
) -> Phase4AnomalyScanResult:
    """The runner at its production defaults, on the substituted 400-day scan."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    return run_phase4_anomaly_scan(
        archive_dir=tmp_path,
        start_date=_LONG_START,
        end_date=_LONG_START + timedelta(days=_LONG_DAYS),
        events=events,
        rejected_events=rejected,
        holdout_cache_dir=tmp_path / "cache",
        synthetic_stand_in=synthetic_stand_in,
    )


# ---------------------------------------------------------------------------
# End-to-end: the real scan and the real aggregate
# ---------------------------------------------------------------------------


class TestEndToEndSynthetic:
    def test_returns_a_verdict_over_every_arm(self, shared_run: Phase4AnomalyScanResult) -> None:
        assert isinstance(shared_run, Phase4AnomalyScanResult)
        assert shared_run.synthetic_stand_in is True
        assert tuple(shared_run.aggregate) == ARMS
        headline = shared_run.aggregate["headline"]
        assert headline is not None
        # Neither event touches an excluded date, so every arm holds both.
        for arm in ARMS:
            res = shared_run.aggregate[arm]
            assert res is not None and res.full.event_ids == (1, 2), arm

    def test_four_days_cannot_reach_significance(self, shared_run: Phase4AnomalyScanResult) -> None:
        """Four days are one whole week, so there is no whole-week shift and p = 1/1: the zone is
        ``not_enriched``."""
        headline = shared_run.aggregate["headline"]
        assert headline is not None
        assert (headline.n_weeks, headline.n_shifts) == (1, 0)
        assert headline.p_value == 1.0
        assert shared_run.verdict_zone == "not_enriched"
        assert shared_run.passed is False
        assert shared_run.severity is None

    def test_aggregate_scores_exactly_the_windows_the_scan_emitted(
        self, shared_run: Phase4AnomalyScanResult
    ) -> None:
        """§6.6 (amendment 2026-09-25, seventh entry): the holdout is fit-only and never scored.

        Every grid position is scored, held out, unscored outside the holdout, or one of the two
        final positions whose window would overrun the span — and the aggregate saw exactly the
        scored ones. A runner that scored the holdout, or dropped the scan's windows, breaks the
        count. The two unscored counts are the whole grid's, so the holdout's share is taken out
        (review round 13, K2).
        """
        echo = shared_run.config_echo
        headline = shared_run.aggregate["headline"]
        assert headline is not None
        assert echo["holdout_size"] > 0
        assert headline.n_grid_windows == _N_DAYS * _WINDOWS_PER_DAY
        assert headline.n_windows_scored == echo["n_scored"]
        unscored_outside = (
            echo["n_skipped"]
            + echo["n_partial"]
            - echo["n_holdout_skipped"]
            - echo["n_holdout_partial"]
        )
        assert (
            echo["n_scored"] + echo["holdout_size"] + unscored_outside + 2
            == headline.n_grid_windows
        )

    def test_verdict_file_envelope_shape(
        self, shared_run: Phase4AnomalyScanResult, tmp_path: Path
    ) -> None:
        payload = _read_verdict(shared_run, tmp_path / "phase4_verdict.json")
        assert payload["schema_version"] == "1"
        assert payload["control_id"] == "phase4_anomaly_scan"
        assert payload["git_commit"] == _FIXED_GIT_COMMIT
        result_field = payload["result"]
        assert result_field["verdict_zone"] == "not_enriched"
        assert set(result_field["aggregate"]) == set(ARMS)
        headline = result_field["aggregate"]["headline"]
        for rule in ("full", "central"):
            assert headline[rule]["event_ids"] == [1, 2]
            assert len(headline[rule]["null_statistics"]) == headline["n_shifts"] == 0
        # The retired verdict and its §9.3 precondition are gone.
        assert "enrichment_verdict" not in result_field
        assert "block_length_calibration" not in result_field
        assert result_field["synthetic_stand_in"] is True
        assert result_field["config_echo"]["synthetic_stand_in"] is True


# ---------------------------------------------------------------------------
# Which arm decides
# ---------------------------------------------------------------------------


class TestHeadlineDecides:
    """The zone is the headline arm's, and the two sensitivity arms decide nothing.

    Each test plants an effect in one group of events and reads every arm, so a runner that took
    its zone from the wrong arm, or formed the arms wrongly, disagrees with at least one of them.
    """

    def test_effect_in_ordinary_events_is_enriched(
        self, substitute_scan: dict[str, Any], tmp_path: Path
    ) -> None:
        substitute_scan["scores"] = _long_scores(_ORDINARY)
        result = _run_long(tmp_path, _ORDINARY + _PEACE_DAY + _NEW_YEAR)
        headline = result.aggregate["headline"]
        assert headline is not None
        assert headline.full.n_events == len(_ORDINARY) + len(_PEACE_DAY)
        assert headline.p_value < 0.01
        assert result.verdict_zone == "enriched"
        assert result.passed is True
        assert result.severity is None

    def test_effect_only_in_new_year_events_is_not_enriched(
        self, substitute_scan: dict[str, Any], tmp_path: Path
    ) -> None:
        substitute_scan["scores"] = _long_scores(_NEW_YEAR)
        result = _run_long(tmp_path, _ORDINARY + _PEACE_DAY + _NEW_YEAR)
        all_events, headline = result.aggregate["all_events"], result.aggregate["headline"]
        assert all_events is not None and headline is not None
        assert all_events.full.n_events == len(_ORDINARY) + len(_PEACE_DAY) + len(_NEW_YEAR)
        assert all_events.significant
        assert not headline.significant
        assert result.verdict_zone == "not_enriched"
        assert result.passed is False

    def test_effect_only_in_peace_day_events_is_enriched(
        self, substitute_scan: dict[str, Any], tmp_path: Path
    ) -> None:
        substitute_scan["scores"] = _long_scores(_PEACE_DAY)
        result = _run_long(tmp_path, _ORDINARY + _PEACE_DAY + _NEW_YEAR)
        headline = result.aggregate["headline"]
        minus_peace = result.aggregate["headline_minus_peace_day"]
        assert headline is not None and minus_peace is not None
        assert minus_peace.full.n_events == len(_ORDINARY)
        assert headline.significant
        assert not minus_peace.significant
        assert result.verdict_zone == "enriched"

    def test_an_effect_only_in_rejected_events_reaches_only_arm_iii(
        self, substitute_scan: dict[str, Any], tmp_path: Path
    ) -> None:
        """§6.6 (iii): the Include-ignored arm reads the rejected events, and decides nothing."""
        rejected = tuple(
            _slot_event(400 + i, day, 19 + i)
            for i, day in enumerate(("2000-09-11", "2001-03-11", "2001-02-20"))
        )
        substitute_scan["scores"] = _long_scores(rejected)
        result = _run_long(tmp_path, _ORDINARY, rejected=rejected)
        headline, ignored = result.aggregate["headline"], result.aggregate["include_ignored"]
        assert headline is not None and ignored is not None
        assert headline.full.n_events == len(_ORDINARY)
        assert ignored.full.n_events == len(_ORDINARY) + len(rejected)
        assert ignored.significant and not headline.significant
        assert result.verdict_zone == "not_enriched"

    def test_arm_iii_reads_a_window_two_events_register_identically_once(
        self, substitute_scan: dict[str, Any], tmp_path: Path
    ) -> None:
        """§4.2's read-once rule in arm (iii) (the owner's decision of 2026-12-09, item 2 (a)).

        A rejected event registers exactly an accepted event's window, as #116 does #115's. The
        arm reads that window once, by the first in registry order, so it is the arm with the
        duplicate absent: oracle, the same run with the duplicate left out of the rejected list.
        The effect is planted in the shared window, so a second reading of it moves the statistic.
        """
        from gcpsig.anomaly.enrichment import ReadOnceEvent

        first = _ORDINARY[3]
        duplicate = EventWindow(first.event_id + 500, first.start, first.end)
        other = _slot_event(401, "2001-03-11", 20)
        substitute_scan["scores"] = _long_scores((first,))
        with_duplicate = _run_long(tmp_path / "a", _ORDINARY, rejected=(other, duplicate))
        without = _run_long(tmp_path / "b", _ORDINARY, rejected=(other,))
        ignored, oracle = (
            with_duplicate.aggregate["include_ignored"],
            without.aggregate["include_ignored"],
        )
        assert ignored is not None and oracle is not None
        assert duplicate.event_id not in ignored.full.event_ids
        assert ignored.full.event_ids == oracle.full.event_ids
        for rule in ("full", "central"):
            assert getattr(ignored, rule).statistic == getattr(oracle, rule).statistic
        assert ignored.p_value == oracle.p_value
        assert with_duplicate.include_ignored_read_once == (
            ReadOnceEvent(event_id=duplicate.event_id, read_by=first.event_id),
        )
        assert without.include_ignored_read_once == ()
        # The headline reads the Include column and never held the duplicate.
        headline = with_duplicate.aggregate["headline"]
        assert headline is not None and headline.full.event_ids == ignored.full.event_ids[:-1]

    def test_the_verdict_names_what_arm_iii_read_once(
        self, substitute_scan: dict[str, Any], tmp_path: Path
    ) -> None:
        first = _ORDINARY[0]
        duplicate = EventWindow(first.event_id + 500, first.start, first.end)
        substitute_scan["scores"] = _long_scores(())
        result = _run_long(tmp_path, _ORDINARY, rejected=(duplicate,))
        doc = _read_verdict(result, tmp_path / "v.json")
        assert doc["result"]["include_ignored_read_once"] == [
            {"event_id": duplicate.event_id, "read_by": first.event_id}
        ]

    def test_an_event_both_accepted_and_rejected_raises(
        self, substitute_scan: dict[str, Any], tmp_path: Path
    ) -> None:
        substitute_scan["scores"] = _long_scores(())
        with pytest.raises(ValueError):
            _run_long(tmp_path, _ORDINARY, rejected=_ORDINARY[:1])

    def test_scan_receives_the_fitted_holdout(
        self, substitute_scan: dict[str, Any], tmp_path: Path
    ) -> None:
        substitute_scan["scores"] = _long_scores(())
        _run_long(tmp_path, _ORDINARY)
        assert substitute_scan["holdout_seen"] == substitute_scan["holdout"]

    def test_the_unscored_counts_are_the_whole_grids(
        self, substitute_scan: dict[str, Any], tmp_path: Path
    ) -> None:
        """§6.6 item 1 reports the windows with no feature and the partial ones over the grid,
        holdout included, each kind apart. The scan never reads a holdout window, so the fit's
        count of the holdout's is added to the scan's (review round 13, K2). Oracle: the
        substitutes' counts, each kind different, so a sum that crossed kinds is seen."""
        substitute_scan["scores"] = _long_scores(())
        substitute_scan["fit_counts"] = (3, 2)
        substitute_scan["scan_counts"] = (5, 7)
        echo = _run_long(tmp_path, _ORDINARY).config_echo
        counts = ("n_skipped", "n_partial", "n_holdout_skipped", "n_holdout_partial")
        assert {k: echo[k] for k in counts} == {
            "n_skipped": 8,
            "n_partial": 9,
            "n_holdout_skipped": 3,
            "n_holdout_partial": 2,
        }


def _overlapping(event: EventWindow) -> list[pd.Timestamp]:
    """The grid windows (900 s, every 300 s) overlapping ``event``, tested literally."""
    starts = pd.date_range(_LONG_START, periods=_LONG_DAYS * _WINDOWS_PER_DAY, freq="300s")
    hit = (starts < event.end) & (starts + pd.Timedelta(seconds=900) > event.start)
    return list(starts[hit])


class TestTheNullTrialBar:
    """§4.2's null-trial bar in Phase 4 (amendment 2026-12-08, twenty-seventh entry, the owner's
    decision of 2026-12-09, item 6 (a)), through the runner: the scan's ``over_null_bar`` column
    reaches every arm's event sums and the verdict, and a field without it is refused. That the sums
    read it as §6.6 and amendment 2026-12-08 (twenty-seventh entry) say, at the events' own times
    and at every shift, is ``tests/anomaly/test_enrichment_aggregate.py``'s ``TestTheNullTrialBar``,
    against a brute-force transcription."""

    _CALENDAR = _ORDINARY + _PEACE_DAY + _NEW_YEAR

    def test_an_event_every_window_of_which_is_over_the_bar_is_dropped_by_every_arm(
        self, substitute_scan: dict[str, Any], tmp_path: Path
    ) -> None:
        """An effect planted in one ordinary event whose every window is over the bar: no arm
        reads it, and each names it under both rules. Oracle: the same scores with the event left
        out of the calendar, which give the same statistic at the events' own times (the null
        differs: the shifts still carry the event onto windows under the bar)."""
        dropped = _ORDINARY[2]
        substitute_scan["scores"] = _long_scores((dropped,), over_null_bar=_overlapping(dropped))
        result = _run_long(tmp_path / "a", self._CALENDAR)
        oracle = _run_long(tmp_path / "b", tuple(e for e in self._CALENDAR if e is not dropped))
        for arm in ("headline", "all_events", "headline_minus_peace_day", "include_ignored"):
            got, want = result.aggregate[arm], oracle.aggregate[arm]
            assert got is not None and want is not None
            for rule in ("full", "central"):
                g, w = getattr(got, rule), getattr(want, rule)
                assert dropped.event_id not in g.event_ids
                assert g.null_bar_event_ids == (dropped.event_id,)
                assert g.event_ids == w.event_ids and g.statistic == w.statistic
                assert w.null_bar_event_ids == ()
        headline = result.aggregate["headline"]
        assert headline is not None and not headline.significant
        assert headline.full.null_bar_windows == tuple(
            (dropped.event_id, t.isoformat()) for t in _overlapping(dropped)
        )
        assert len(headline.full.null_bar_windows) == 8  # 30 minutes: 8 windows overlap it

    def test_a_window_over_the_bar_is_left_out_and_its_event_kept(
        self, substitute_scan: dict[str, Any], tmp_path: Path
    ) -> None:
        """One of an event's eight ``full`` windows over the bar, not its central one: the event
        stays under both rules, its ``z`` read on seven windows, and the window is named.
        Mirror: the same scores with no window over the bar read all eight, so the event's z
        moves."""
        event = _ORDINARY[5]
        windows = _overlapping(event)
        substitute_scan["scores"] = _long_scores((event,), over_null_bar=windows[:1])
        result = _run_long(tmp_path / "a", self._CALENDAR)
        substitute_scan["scores"] = _long_scores((event,))
        mirror = _run_long(tmp_path / "b", self._CALENDAR)
        got, whole = result.aggregate["headline"], mirror.aggregate["headline"]
        assert got is not None and whole is not None
        assert event.event_id in got.full.event_ids and event.event_id in got.central.event_ids
        assert got.full.null_bar_event_ids == got.central.null_bar_event_ids == ()
        assert got.full.null_bar_windows == ((event.event_id, windows[0].isoformat()),)
        assert got.central.null_bar_windows == ()
        i = got.full.event_ids.index(event.event_id)
        assert got.full.event_z[i] != whole.full.event_z[i]
        assert got.central.statistic == whole.central.statistic

    def test_the_verdict_names_what_the_bar_left_out(
        self, substitute_scan: dict[str, Any], tmp_path: Path
    ) -> None:
        dropped = _ORDINARY[2]
        substitute_scan["scores"] = _long_scores((), over_null_bar=_overlapping(dropped))
        doc = _read_verdict(_run_long(tmp_path, _ORDINARY), tmp_path / "v.json")
        full = doc["result"]["aggregate"]["headline"]["full"]
        assert full["null_bar_event_ids"] == [dropped.event_id]
        assert full["null_bar_windows"] == [
            [dropped.event_id, t.isoformat()] for t in _overlapping(dropped)
        ]

    def test_scores_without_the_bars_reading_are_refused(
        self, substitute_scan: dict[str, Any], tmp_path: Path
    ) -> None:
        """A scan whose scores carry no ``over_null_bar`` column composes no verdict, dry or not.
        Mirror: the same scores with the column, all false, compose."""
        substitute_scan["scores"] = _long_scores(()).drop(columns="over_null_bar")
        with pytest.raises(ValueError):
            _run_long(tmp_path / "a", _ORDINARY)
        substitute_scan["scores"] = _long_scores(())
        assert _run_long(tmp_path / "b", _ORDINARY).aggregate["headline"] is not None

    def test_the_composer_refuses_a_field_without_the_bars_reading(self, tmp_path: Path) -> None:
        """Through :func:`compose_phase4_anomaly_scan`, which the chunked real run composes with:
        the field with its reading removed is refused, real or dry; the field itself composes."""
        start, end = _LONG_START, _LONG_START + timedelta(days=_LONG_DAYS)
        field_ = build_aggregate_score_field(_long_scores(()), start_date=start, end_date=end)
        kwargs: dict[str, Any] = {
            "start_date": start,
            "end_date": end,
            "events": _ORDINARY,
            "rejected_events": (),
            "synthetic_stand_in": True,
            "archive_dir": str(tmp_path),
            "holdout_size": 1,
            "n_skipped": 0,
            "n_partial": 0,
            "n_holdout_skipped": 0,
            "n_holdout_partial": 0,
        }
        assert compose_phase4_anomaly_scan(field_, **kwargs).aggregate["headline"] is not None
        with pytest.raises(ValueError):
            compose_phase4_anomaly_scan(dataclasses.replace(field_, over_null_bar=None), **kwargs)


class TestRoundThirteenK1:
    """Review round 13's K1, through the real scan and the runner (amendment 2026-12-08,
    twenty-seventh entry, the owner's decision of 2026-12-09, item 6 (a)).

    The synthetic archive's four eggs, with two kinds of damage. Oracle: each window's null
    fraction counted by hand over its (second × delivering egg) cells, §4.2's definition.

    - **K1's own probe** (event 1, 15 minutes from 01:00 on 2 March): eggs 3 and 4 silent from its
      100th second to ten minutes after it. The window at 01:00 is 2 × 800 of 3,600 cells null,
      0.44: over the bar, and still scored (eggs 1 and 2 report every second). It is the event's
      ``central`` window, so ``central`` drops the event. ``full`` sums four other windows: 00:50
      (2 × 200 null, 0.11) and 00:55 (2 × 500, 0.28) are under the bar, and in 01:05 and 01:10 eggs
      3 and 4 deliver nothing, so their cells are not counted and the windows are 0 null. ``full``
      keeps the event and leaves out 01:00. K1 predicted ``n_events 0`` under both rules; under the
      reading amendment 2026-12-08 (twenty-seventh entry) takes, read on each window, ``full`` keeps
      it.
    - **Sparse delivery** (event 2, 06:00 to 07:00 on 3 March): from 05:50 to 07:10 eggs 3 and 4
      report only on each fifth minute's first second, so every window overlapping the event holds
      three of their 900 seconds: 2 × 897 of 3,600 cells null, 0.50, every one over the bar. Both
      rules drop the event.
    - Event 3 (12:00 to 12:30 on 4 March) is undamaged and keeps the headline defined.
    """

    @pytest.fixture(scope="class")
    def root(self, tmp_path_factory: pytest.TempPathFactory) -> Path:
        return tmp_path_factory.mktemp("k1")

    @pytest.fixture(scope="class")
    def run(self, root: Path) -> Phase4AnomalyScanResult:
        import pyarrow as pa
        import pyarrow.parquet as pq

        from gcpsig.acquisition.clean import PARQUET_SCHEMA

        archive = root / "archive"
        _emit_synthetic_archive(archive)
        path = archive / "2000.parquet"
        df = pq.read_table(path).to_pandas()
        t = (df["timestamp"] - pd.Timestamp("2000-03-02", tz="UTC")).dt.total_seconds()
        quiet = df["egg_id"].isin([3, 4])
        k1 = quiet & (t >= 3600 + 100) & (t < 3600 + 900 + 600)
        u = t - 86_400
        sparse = quiet & (u >= 5 * 3600 + 3000) & (u < 7 * 3600 + 600) & (u % 300 != 0)
        pq.write_table(
            pa.Table.from_pandas(
                df.loc[~(k1 | sparse)], schema=PARQUET_SCHEMA, preserve_index=False
            ),
            path,
        )
        events = (
            EventWindow(1, _ts("2000-03-02 01:00"), _ts("2000-03-02 01:15")),
            EventWindow(2, _ts("2000-03-03 06:00"), _ts("2000-03-03 07:00")),
            EventWindow(3, _ts("2000-03-04 12:00"), _ts("2000-03-04 12:30")),
        )
        start, end = _default_date_range()
        return run_phase4_anomaly_scan(
            archive_dir=archive,
            start_date=start,
            end_date=end,
            events=events,
            rejected_events=(),
            holdout_cache_dir=root / "cache",
            synthetic_stand_in=True,
            k_neighbors=15,
        )

    @pytest.fixture(scope="class")
    def held_out(self, root: Path, run: Phase4AnomalyScanResult) -> frozenset[datetime]:
        """The windows the run's holdout drew, from its cache: fit-only, never scored, so absent
        from the field and from every event's sum, over the bar or not."""
        from gcpsig.anomaly._holdout_cache import cache_key, read_cache

        start, end = _default_date_range()
        key = cache_key(
            start_date=start,
            end_date=end,
            seed=RNG_SEED,
            window_seconds=anomaly.WINDOW_SECONDS,
            stride_seconds=anomaly.STRIDE_SECONDS,
            holdout_fraction=anomaly.HOLDOUT_FRACTION,
        )
        cached = read_cache(root / "cache", key)
        assert cached is not None
        return frozenset(cached.holdout_window_starts)

    def test_the_bar_drops_what_each_rule_reads_over_it(
        self, run: Phase4AnomalyScanResult, held_out: frozenset[datetime]
    ) -> None:
        headline = run.aggregate["headline"]
        assert headline is not None
        k1_window = _ts("2000-03-02 01:00").isoformat()
        overlapping = pd.date_range(_ts("2000-03-03 05:50"), _ts("2000-03-03 06:55"), freq="300s")
        sparse = [(2, w.isoformat()) for w in overlapping if w.to_pydatetime() not in held_out]
        # The holdout draws a tenth of the grid; here it takes some of event 2's fourteen windows
        # and leaves the rest, and none of the windows named singly below.
        assert 0 < len(sparse) < len(overlapping)
        assert (
            not {_ts("2000-03-02 01:00").to_pydatetime(), _ts("2000-03-03 06:20").to_pydatetime()}
            & held_out
        )
        assert headline.central.event_ids == (3,)
        assert headline.central.null_bar_event_ids == (1, 2)
        # Event 2's central window: its midpoint 06:30 lies midway between the centres of 06:20
        # and 06:25 (06:27:30 and 06:32:30), and the tie goes to the even position, 06:20.
        assert headline.central.null_bar_windows == (
            (1, k1_window),
            (2, _ts("2000-03-03 06:20").isoformat()),
        )
        assert headline.full.event_ids == (1, 3)
        assert headline.full.null_bar_event_ids == (2,)
        assert headline.full.null_bar_windows == ((1, k1_window), *sparse)
        # The damage leaves every window scored: eggs 1 and 2 report every second.
        assert run.config_echo["n_skipped"] == run.config_echo["n_partial"] == 0


def _with_drift(frame: pd.DataFrame, sd: float, seed: int = 11) -> pd.DataFrame:
    """Add a persistent day-level AR(1) (coefficient 0.9) of stationary SD ``sd`` to the scores."""
    rng = np.random.default_rng(seed)
    level = np.zeros(_LONG_DAYS)
    shocks = rng.standard_normal(_LONG_DAYS) * sd * np.sqrt(1 - 0.81)
    for d in range(1, _LONG_DAYS):
        level[d] = 0.9 * level[d - 1] + shocks[d]
    out = frame.copy()
    out["score"] = out["score"].to_numpy() + np.repeat(level, _WINDOWS_PER_DAY)
    return out


class TestOutcomeFiveCriterion:
    """§7.4 Outcome 5: the headline does not enrich and Q over a week of day lags exceeds 18.42."""

    def test_a_stationary_field_reads_below_the_band(
        self, substitute_scan: dict[str, Any], tmp_path: Path
    ) -> None:
        substitute_scan["scores"] = _long_scores(())
        result = _run_long(tmp_path, _ORDINARY)
        assert result.structure_q is not None and result.structure_q < 18.42
        assert result.event_independent_anomalies is False
        assert result.structure_empty_days == 0

    def test_a_day_with_no_scored_window_is_counted_beside_q(
        self, substitute_scan: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Amendment 2026-10-21 (fourth entry): Q leaves out a day with no scored window, and the
        run reports how many it left out. Oracle: the frame less every window of its 31st day, and
        Box–Pierce on the run's own field with that day's mean absent. Filling or interpolating the
        day passed the count alone (the `scripts/` round, chunk 2, lens 7, V1)."""
        seen: dict[str, Any] = {}
        real = cross_day_structure

        def spy(field: Any) -> float | None:
            seen["field"] = field
            return real(field)

        monkeypatch.setattr(runner, "cross_day_structure", spy)
        frame = _long_scores(())
        day = (frame["window_start"] - frame["window_start"].iloc[0]).dt.days.to_numpy()
        substitute_scan["scores"] = frame[day != 30].reset_index(drop=True)
        result = _run_long(tmp_path, _ORDINARY)
        assert result.structure_empty_days == 1
        means = daily_means(seen["field"])
        assert int(np.isnan(means).sum()) == 1
        assert result.structure_q == pytest.approx(box_pierce(means), rel=1e-12)

    def test_persistent_drift_without_enrichment_is_outcome_five(
        self, substitute_scan: dict[str, Any], tmp_path: Path
    ) -> None:
        """Purpose: anomalous periods that persist, and events that do not enrich."""
        substitute_scan["scores"] = _with_drift(_long_scores(()), sd=0.3)
        result = _run_long(tmp_path, _ORDINARY)
        assert result.verdict_zone == "not_enriched"
        assert result.structure_q is not None and result.structure_q > 18.42
        assert result.event_independent_anomalies is True

    def test_drift_with_enrichment_is_not_outcome_five(
        self, substitute_scan: dict[str, Any], tmp_path: Path
    ) -> None:
        substitute_scan["scores"] = _with_drift(_long_scores(_ORDINARY), sd=0.3)
        result = _run_long(tmp_path, _ORDINARY)
        assert result.verdict_zone == "enriched"
        assert result.structure_q is not None and result.structure_q > 18.42
        assert result.event_independent_anomalies is False

    def test_seasonality_is_reported_not_counted(
        self, substitute_scan: dict[str, Any], tmp_path: Path
    ) -> None:
        """An annual cosine of 0.2 comes back as the reported amplitude and leaves Q in the band."""
        frame = _long_scores(())
        day = (frame["window_start"] - frame["window_start"].iloc[0]).dt.days.to_numpy()
        frame["score"] = frame["score"].to_numpy() + 0.2 * np.cos(
            2 * np.pi * (day + 0.5) / 365.2425
        )
        substitute_scan["scores"] = frame
        result = _run_long(tmp_path, _ORDINARY)
        assert result.seasonal_amplitude == pytest.approx(0.2, abs=0.03)
        assert result.structure_q is not None and result.structure_q < 18.42

    @pytest.mark.parametrize(("q", "outcome5"), [(18.4375, True), (18.375, False)])
    def test_q_is_read_against_the_single_replicate_band(
        self,
        substitute_scan: dict[str, Any],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        q: float,
        outcome5: bool,
    ) -> None:
        """§7.4 Outcome 5: Q above 18.42 with the headline not enriched. The fixtures sat at Q =
        4.7 and 776, so any band between passed (round 7, V3)."""
        monkeypatch.setattr(runner, "cross_day_structure", lambda field: q)
        substitute_scan["scores"] = _long_scores(())
        result = _run_long(tmp_path, _ORDINARY)
        assert result.verdict_zone == "not_enriched"
        assert result.event_independent_anomalies is outcome5

    def test_a_span_too_short_for_the_lags_is_unknown_not_no(
        self, shared_run: Phase4AnomalyScanResult
    ) -> None:
        """Four days cannot carry a week of lags; the criterion is unread, not false."""
        assert shared_run.structure_q is None
        assert shared_run.event_independent_anomalies is None

    def test_an_enriched_headline_decides_it_false_even_with_q_unread(
        self, substitute_scan: dict[str, Any], tmp_path: Path
    ) -> None:
        """Outcome 5 needs the headline not enriched, so an enriched one decides it whatever Q is.

        1,414 days (202 weeks, so p < 0.01 is reachable under the whole-week-shift null), one event a
        day, scores on the first 8 days only (so Q cannot be read) and an effect planted in the 8
        events there. Those 8 sit at hours 0-7 and every other event at 12-23, so no shift moves an
        event onto a planted window. It read ``None`` (review, chunk 6, I8).
        """
        days = _LONG_DAYS

        def hour(d: int) -> int:
            return d if d < 8 else 12 + d % 12

        events = [
            EventWindow(
                400 + d,
                pd.Timestamp(_LONG_START) + pd.Timedelta(days=d, hours=hour(d)),
                pd.Timestamp(_LONG_START) + pd.Timedelta(days=d, hours=hour(d), minutes=30),
            )
            for d in range(days)
        ]
        starts = pd.date_range(_LONG_START, periods=days * _WINDOWS_PER_DAY, freq="300s")
        scores = np.random.default_rng(5).standard_normal(starts.size)
        for ew in events[:8]:
            scores[(starts < ew.end) & (starts + pd.Timedelta(seconds=900) > ew.start)] += 6.0
        first_days = starts < pd.Timestamp(_LONG_START) + pd.Timedelta(days=8)
        substitute_scan["scores"] = pd.DataFrame(
            {
                "window_start": starts[first_days],
                "score": scores[first_days],
                "over_null_bar": np.zeros(int(first_days.sum()), dtype=bool),
            }
        )
        result = run_phase4_anomaly_scan(
            archive_dir=tmp_path,
            start_date=_LONG_START,
            end_date=_LONG_START + timedelta(days=days),
            events=events,
            rejected_events=(),
            holdout_cache_dir=tmp_path / "cache",
            synthetic_stand_in=True,
        )
        assert result.verdict_zone == "enriched"
        assert result.structure_q is None
        assert result.event_independent_anomalies is False


class TestEmptyArms:
    def test_headline_with_no_event_raises(
        self, substitute_scan: dict[str, Any], tmp_path: Path
    ) -> None:
        """Every event within three days of 1 January: the headline has nothing to test."""
        substitute_scan["scores"] = _long_scores(())
        with pytest.raises(ValueError):
            _run_long(tmp_path, _NEW_YEAR)

    def test_empty_peace_day_arm_is_reported_absent(
        self, substitute_scan: dict[str, Any], tmp_path: Path
    ) -> None:
        """A sensitivity arm decides nothing, so its having no event must not stop the verdict."""
        substitute_scan["scores"] = _long_scores(_PEACE_DAY)
        result = _run_long(tmp_path, _PEACE_DAY)
        assert result.aggregate["headline_minus_peace_day"] is None
        headline = result.aggregate["headline"]
        assert headline is not None and headline.full.n_events == len(_PEACE_DAY)
        assert result.verdict_zone == "enriched"

    def test_a_peace_day_arm_with_no_scored_event_is_reported_absent(
        self, substitute_scan: dict[str, Any], tmp_path: Path
    ) -> None:
        """The arm holds an event, but none of its windows was scored: it reads ``None``.

        It raised and took the headline's verdict with it (review, chunk 6, I4).
        """
        lone = _ORDINARY[0]
        scores = _long_scores(_PEACE_DAY)
        starts = scores["window_start"]
        unscored = (starts < lone.end) & (starts + pd.Timedelta(seconds=900) > lone.start)
        substitute_scan["scores"] = scores[~unscored].reset_index(drop=True)
        result = _run_long(tmp_path, (*_PEACE_DAY, lone))
        assert result.aggregate["headline_minus_peace_day"] is None
        assert result.verdict_zone == "enriched"

    @pytest.mark.parametrize(
        ("start", "days", "events"),
        [
            (_LONG_START + timedelta(hours=1), _LONG_DAYS, _ORDINARY),
            (_LONG_START, 1, _ORDINARY),
            (_LONG_START.replace(tzinfo=None), _LONG_DAYS, _ORDINARY),
            (_LONG_START, _LONG_DAYS, _NEW_YEAR),
            (_LONG_START, _LONG_DAYS, ()),
        ],
        ids=["not_a_utc_midnight", "one_day", "naive", "headline_all_new_year", "no_events"],
    )
    def test_a_refusable_input_is_refused_before_the_scan(
        self,
        substitute_scan: dict[str, Any],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        start: datetime,
        days: int,
        events: Sequence[EventWindow],
    ) -> None:
        """Each is knowable from the arguments; at production the fit and scan cost ~560 core-hours.

        They were refused only after both had run (review, chunk 6, I5).
        """

        def fit_must_not_run(*args: Any, **kwargs: Any) -> None:
            raise AssertionError("the fit ran")

        monkeypatch.setattr(scan_module, "fit_holdout_scorer", fit_must_not_run)
        with pytest.raises(ValueError):
            run_phase4_anomaly_scan(
                archive_dir=tmp_path,
                start_date=start,
                end_date=start + timedelta(days=days),
                events=events,
                rejected_events=(),
                holdout_cache_dir=tmp_path / "cache",
                synthetic_stand_in=True,
            )

    def test_absent_arm_survives_the_verdict_file(
        self, substitute_scan: dict[str, Any], tmp_path: Path
    ) -> None:
        substitute_scan["scores"] = _long_scores(())
        result = _run_long(tmp_path, _PEACE_DAY)
        payload = _read_verdict(result, tmp_path / "verdict.json")
        assert payload["result"]["aggregate"]["headline_minus_peace_day"] is None


# ---------------------------------------------------------------------------
# synthetic_stand_in flag flow
# ---------------------------------------------------------------------------


class TestSyntheticStandInFlow:
    def test_top_level_field_and_config_echo_agree(
        self, shared_run: Phase4AnomalyScanResult
    ) -> None:
        assert shared_run.synthetic_stand_in is True
        assert shared_run.config_echo["synthetic_stand_in"] is True

    def test_the_echo_names_the_calendar_and_the_split(
        self, substitute_scan: dict[str, Any], tmp_path: Path
    ) -> None:
        """Every event passed as accepted gave a byte-identical echo and another zone (S1)."""
        substitute_scan["scores"] = _long_scores(())
        rejected = _PEACE_DAY[:1]
        split = _run_long(tmp_path / "split", _ORDINARY, rejected=rejected)
        merged = _run_long(tmp_path / "merged", (*_ORDINARY, *rejected))
        assert split.config_echo["calendar_sha256"] == events_digest(_ORDINARY)
        assert split.config_echo["rejected_sha256"] == events_digest(rejected)
        assert merged.config_echo["calendar_sha256"] != split.config_echo["calendar_sha256"]

    @pytest.mark.parametrize("flag", ["False", "True", 0, 1, None])
    def test_a_flag_that_is_not_a_bool_is_refused(
        self, substitute_scan: dict[str, Any], tmp_path: Path, flag: Any
    ) -> None:
        """The gate's only evidence of a dry run: ``"False"`` echoed ``True`` (review, chunk 6, I2)."""
        substitute_scan["scores"] = _long_scores(())
        with pytest.raises(TypeError):
            _run_long(tmp_path, _ORDINARY, synthetic_stand_in=flag)

    def test_false_value_is_preserved(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # A real run must read the main set and the registered accepted and rejected events (round
        # 8, L1 and LB1), so the pins move onto the fixture's. The runner still cannot see which
        # archive ran: it records the flag it is given, and the lock-in gate reads that flag alone.
        start, end = _default_date_range()
        monkeypatch.setattr(runner, "MAIN_SET", (start.date(), (end - timedelta(days=1)).date()))
        monkeypatch.setattr(runner, "PHASE4_CALENDAR_SHA256", events_digest(_EVENTS))
        monkeypatch.setattr(runner, "PHASE4_REJECTED_SHA256", events_digest(()))
        result = _run_with_synthetic_archive(tmp_path, synthetic_stand_in=False)
        assert result.synthetic_stand_in is False
        assert result.config_echo["synthetic_stand_in"] is False


class _ReachedError(Exception):
    """Raised by a fit stub: the run got past every entry check."""


class TestARealRunReadsTheRegisteredInputs:
    """A real run reads the main set and the registered calendar, refused before the fit otherwise.

    The runner's documented recipe built a calendar one event short of the registered one (#351, a
    parse error without the registry's window overrides), and a real run on it reached the fit
    (review, chunk 6, round 8, L1); so did one passing none of the Include-rejected events, which
    reported arm (iii) as a copy of the headline (LB1). Each cell of (span, accepted, rejected) is
    run with the other two registered; a dry run reads anything.
    """

    _MAIN_START: ClassVar[datetime] = datetime(2000, 1, 1, tzinfo=timezone.utc)
    #: The day after the main set's last, 2015-12-31 (§4.3 since amendment 2026-11-15).
    _MAIN_END: ClassVar[datetime] = datetime(2016, 1, 1, tzinfo=timezone.utc)
    _REJECTED: ClassVar[tuple[EventWindow, ...]] = (_slot_event(400, "2000-05-05", 20),)

    @pytest.fixture
    def registered(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The fixture's accepted and rejected events stand in for the registered calendar."""
        monkeypatch.setattr(runner, "PHASE4_CALENDAR_SHA256", events_digest(_ORDINARY))
        monkeypatch.setattr(runner, "PHASE4_REJECTED_SHA256", events_digest(self._REJECTED))

    @pytest.fixture(autouse=True)
    def _fit_stub(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def reached(*args: Any, **kwargs: Any) -> Any:
            raise _ReachedError

        monkeypatch.setattr(scan_module, "fit_holdout_scorer", reached)

    def _run(
        self,
        tmp_path: Path,
        start: datetime,
        end: datetime,
        *,
        stand_in: bool = False,
        events: Sequence[EventWindow] = _ORDINARY,
        rejected: Sequence[EventWindow] | None = None,
    ) -> None:
        run_phase4_anomaly_scan(
            archive_dir=tmp_path,
            start_date=start,
            end_date=end,
            events=events,
            rejected_events=self._REJECTED if rejected is None else rejected,
            holdout_cache_dir=tmp_path / "cache",
            synthetic_stand_in=stand_in,
        )

    @pytest.mark.usefixtures("registered")
    def test_the_main_set_and_the_registered_calendar_reach_the_fit(self, tmp_path: Path) -> None:
        with pytest.raises(_ReachedError):
            self._run(tmp_path, self._MAIN_START, self._MAIN_END)

    @pytest.mark.usefixtures("registered")
    def test_another_calendar_on_the_main_set_is_refused(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError):
            self._run(tmp_path, self._MAIN_START, self._MAIN_END, events=_ORDINARY[:-1])

    @pytest.mark.usefixtures("registered")
    @pytest.mark.parametrize(
        "rejected",
        [(), (_slot_event(401, "2000-05-05", 21),)],
        ids=["none_passed", "another_event"],
    )
    def test_other_rejected_events_on_the_main_set_are_refused(
        self, tmp_path: Path, rejected: tuple[EventWindow, ...]
    ) -> None:
        with pytest.raises(ValueError):
            self._run(tmp_path, self._MAIN_START, self._MAIN_END, rejected=rejected)

    @pytest.mark.parametrize(
        ("start", "end"),
        [
            (
                datetime(2000, 1, 1, tzinfo=timezone.utc),
                datetime(2014, 12, 31, tzinfo=timezone.utc),
            ),
            (datetime(2000, 1, 2, tzinfo=timezone.utc), datetime(2015, 1, 1, tzinfo=timezone.utc)),
            (
                datetime(1999, 12, 31, tzinfo=timezone.utc),
                datetime(2015, 1, 1, tzinfo=timezone.utc),
            ),
            (_LONG_START, _LONG_START + timedelta(days=_LONG_DAYS)),
        ],
        ids=["a_day_short", "a_day_late", "a_day_early", "the_dry_run_span"],
    )
    @pytest.mark.usefixtures("registered")
    def test_the_registered_calendar_off_the_main_set_is_refused(
        self, tmp_path: Path, start: datetime, end: datetime
    ) -> None:
        with pytest.raises(ValueError):
            self._run(tmp_path, start, end)

    def test_a_dry_run_reads_any_span_and_calendar(self, tmp_path: Path) -> None:
        with pytest.raises(_ReachedError):
            self._run(
                tmp_path,
                _LONG_START,
                _LONG_START + timedelta(days=_LONG_DAYS),
                stand_in=True,
                rejected=(),
            )

    def test_the_pins_are_the_registered_ones(self) -> None:
        """One owner each: §4.3's split in config and the calendar in the control module.

        ``is`` for the split, since a tuple of ``date`` calls is not interned, so a re-typed copy
        fails it; the source for the digests, which are (round 8, LB6).
        """
        from gcpsig import config
        from gcpsig.controls.runners import phase4_enrichment_control as control

        assert runner.MAIN_SET is config.MAIN_SET
        source = inspect.getsource(runner)
        for pin in ("PHASE4_CALENDAR_SHA256", "PHASE4_REJECTED_SHA256"):
            assert getattr(runner, pin) == getattr(control, pin)
            assert getattr(control, pin) not in source


# ---------------------------------------------------------------------------
# Refuse-overwrite
# ---------------------------------------------------------------------------


class TestRefuseOverwrite:
    def test_second_write_refuses(
        self, shared_run: Phase4AnomalyScanResult, tmp_path: Path
    ) -> None:
        out_path = tmp_path / "phase4_verdict.json"
        _read_verdict(shared_run, out_path)
        with pytest.raises(FileExistsError):
            write_phase4_anomaly_scan_verdict(
                shared_run, out_path, timestamp=_FIXED_TIMESTAMP, git_commit=_FIXED_GIT_COMMIT
            )


# ---------------------------------------------------------------------------
# The config_echo audit table
# ---------------------------------------------------------------------------


class TestConfigEchoAuditTable:
    """``config_echo`` carries every locked constant the verdict depends on, by name.

    The values are typed from the pre-registration (§6.6 as amended 2026-09-25, Appendix A), not
    read from the code, so the echo is checked against the protocol rather than against itself.
    """

    EXPECTED: ClassVar[dict[str, Any]] = {
        # The scan's constants.
        "zero_tolerance": 1e-15,
        "subspace_threshold": 1e-3,
        "svd_rcond_factor": float(np.finfo(np.float64).eps),
        "window_seconds": 900,
        "stride_seconds": 300,
        "holdout_fraction": 0.10,
        # The §6.6 aggregate's.
        "aggregate_p_threshold": 0.01,
        "seasonal_harmonics": [1, 2],
        "tropical_year_days": 365.2425,
        "new_year_exclusion_dates": [[12, 29], [12, 30], [12, 31], [1, 1], [1, 2], [1, 3], [1, 4]],
        "peace_day_exclusion_dates": [[9, 20], [9, 21], [9, 22]],
        # Outcome 5's criterion (§7.4, amendment 2026-09-26, third entry).
        "structure_max_lag_days": 7,
        "structure_q_band": 18.42,
    }

    def test_locked_constants_echoed(self, shared_run: Phase4AnomalyScanResult) -> None:
        for key, value in self.EXPECTED.items():
            assert shared_run.config_echo[key] == value, key

    def test_lag_correlations_echoed(self, shared_run: Phase4AnomalyScanResult) -> None:
        """Lag-1 and lag-2 correlations 2/3 and 1/3 at the 300-s stride (§6.6)."""
        assert shared_run.config_echo["window_lag_correlations"] == pytest.approx(
            [2 / 3, 1 / 3], abs=1e-15
        )

    def test_echo_survives_json(self, shared_run: Phase4AnomalyScanResult, tmp_path: Path) -> None:
        payload = _read_verdict(shared_run, tmp_path / "verdict.json")
        echo = payload["result"]["config_echo"]
        for key, value in self.EXPECTED.items():
            assert echo[key] == value, key

    def test_override_surfaces_in_config_echo(self, shared_run: Phase4AnomalyScanResult) -> None:
        # The helper runs at k = 15, not the default 50; the echo reports what ran.
        assert shared_run.config_echo["k_neighbors"] == 15

    def test_retired_constants_absent(self, shared_run: Phase4AnomalyScanResult) -> None:
        for key in (
            "top_k",
            "n_bootstrap_resamples",
            "bootstrap_p_threshold",
            "event_odds_ratio_threshold",
            "block_length_cap_seconds",
        ):
            assert key not in shared_run.config_echo, key


# ---------------------------------------------------------------------------
# Signature defaults against their sources
# ---------------------------------------------------------------------------


class TestPreregConstantsInSync:
    """The runner's defaults are the library's production values.

    The runner re-typed five library constants until 2026-10-02, for an import cycle that had not
    existed since ``e404ddb``; it imports them now, and the test that pinned the copies went with
    them (review, chunk 6, C5).
    """

    def test_signature_defaults_are_the_production_values(self) -> None:
        params = inspect.signature(run_phase4_anomaly_scan).parameters
        assert params["holdout_fraction"].default == anomaly.HOLDOUT_FRACTION
        assert params["k_neighbors"].default == anomaly.K_NEIGHBORS
        assert params["synthetic_stand_in"].default is inspect.Parameter.empty

    def test_no_geometry_override(self) -> None:
        """The aggregate's standardisation is derived from 900 s / 300 s; no kwarg may change it."""
        params = inspect.signature(run_phase4_anomaly_scan).parameters
        assert "window_seconds" not in params
        assert "stride_seconds" not in params


# ---------------------------------------------------------------------------
# Determinism
# ---------------------------------------------------------------------------


class TestDeterminism:
    def test_two_runs_produce_equal_verdicts(self, tmp_path: Path) -> None:
        """Two runs in independent directories write equal verdicts, paths aside.

        Independent directories keep the second run off the first's holdout cache, so agreement
        is the pipeline's, not the cache's.
        """
        payloads = []
        for name in ("run_a", "run_b"):
            result = _run_with_synthetic_archive(tmp_path / name)
            payload = _read_verdict(result, tmp_path / f"{name}.json")
            del payload["result"]["config_echo"]["archive_dir"]
            payloads.append(payload)
        assert payloads[0] == payloads[1]


# ---------------------------------------------------------------------------
# Severity-tier mapping
# ---------------------------------------------------------------------------


class TestVerdictZoneSeverityMap:
    def test_two_zones_both_clean(self) -> None:
        assert VERDICT_ZONE_SEVERITY == {"enriched": None, "not_enriched": None}


# ---------------------------------------------------------------------------
# Lock-in aggregator integration
# ---------------------------------------------------------------------------


def _aggregate_one(result: Phase4AnomalyScanResult, tmp_path: Path) -> LockInVerdict:
    """Write ``result`` as the runner does and run the lock-in aggregator over it alone.

    The config file is dated before the verdict, as §9 orders them, so the temporal audit is quiet.
    """
    verdict_dir = tmp_path / "verdicts"
    verdict_dir.mkdir()
    _read_verdict(result, verdict_dir / "phase4_anomaly_scan.json")
    config_path = tmp_path / "registered.yaml"
    config_path.write_text("# locked configuration\n", encoding="utf-8")
    past = time.time() - 3600.0
    os.utime(config_path, (past, past))
    return aggregate_verdicts(verdict_dir, config_path)


def _phase4_findings(verdict: LockInVerdict) -> list[str]:
    return [r for r in verdict.lock_in_failure_reasons if PHASE4_ANOMALY_SCAN_CONTROL_ID in r]


# The gate is read with no R recorded (``tests/conftest.py``, ``gate_before_r``).
@pytest.mark.usefixtures("gate_before_r")
class TestAggregatorIntegration:
    """The verdict the runner writes, read by the lock-in aggregator — both sides of the seam.

    Until 2026-09-25 these tests fed the aggregator hand-built envelopes, so nothing checked that it
    could read what the runner wrote; and the aggregator had no registered-values row for this
    runner, though the runner's docstring said since chunk 6 that it consumed the echo.
    """

    def test_phase4_in_known_control_ids(self) -> None:
        assert "phase4_anomaly_scan" in KNOWN_CONTROL_IDS

    def test_aggregator_and_runner_control_id_in_sync(self) -> None:
        """The aggregator redeclares the Phase 4 control_id as a literal; this pins the two.

        It said the literal breaks a circular import; none exists since ``e404ddb`` (review C4).
        """
        from gcpsig.controls.runners.aggregator import (
            PHASE4_ANOMALY_SCAN_CONTROL_ID as AGGREGATOR_CONTROL_ID,
        )

        assert AGGREGATOR_CONTROL_ID == PHASE4_ANOMALY_SCAN_CONTROL_ID

    @pytest.mark.parametrize(("planted", "zone"), [(True, "enriched"), (False, "not_enriched")])
    def test_a_registered_dry_run_draws_no_phase4_finding(
        self, substitute_scan: dict[str, Any], tmp_path: Path, planted: bool, zone: str
    ) -> None:
        """At the production defaults, a dry run's verdict in either zone draws no Phase-4 finding.

        The echo the runner writes passes the aggregator's registered values key for key — so the
        audit table and the runner cannot drift apart without this failing. A dry run is the only
        Phase-4 verdict lock-in admits (amendment 2026-10-02); this read a real one until then.
        """
        substitute_scan["scores"] = _long_scores(_ORDINARY if planted else ())
        result = _run_long(tmp_path / "run", _ORDINARY, synthetic_stand_in=True)
        assert result.verdict_zone == zone
        verdict = _aggregate_one(result, tmp_path)
        assert not any(
            PHASE4_ANOMALY_SCAN_CONTROL_ID in f for f in verdict.config_audit_failures
        ), verdict.config_audit_failures
        assert _phase4_findings(verdict) == []

    def test_an_override_is_refused(
        self, shared_run: Phase4AnomalyScanResult, tmp_path: Path
    ) -> None:
        """The shared run used k = 15; a verdict off the registered k cannot lock in."""
        verdict = _aggregate_one(shared_run, tmp_path)
        assert not verdict.lock_in_permitted
        assert any(
            r.startswith(f"{SEVERITY_REFUSAL}:")
            and f"{PHASE4_ANOMALY_SCAN_CONTROL_ID}.k_neighbors" in r
            for r in verdict.lock_in_failure_reasons
        )

    @pytest.mark.parametrize("synthetic_stand_in", [True, False])
    def test_a_real_verdict_is_refused_at_lock_in_and_a_dry_run_is_not(
        self,
        substitute_scan: dict[str, Any],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        synthetic_stand_in: bool,
    ) -> None:
        """The Lock-in clause: the main set is analysed only after lock-in (review chunk 6, K2).

        Until amendment 2026-10-02 the gate refused the dry run and admitted the real run. Both
        echoes pass the registered-values audit, so the real run's refusal is the main-set audit's.
        The runner's pins move onto the 400-day fixture, which a real run must read (round 8, L1).
        """
        monkeypatch.setattr(
            runner,
            "MAIN_SET",
            (_LONG_START.date(), (_LONG_START + timedelta(days=_LONG_DAYS - 1)).date()),
        )
        monkeypatch.setattr(runner, "PHASE4_CALENDAR_SHA256", events_digest(_ORDINARY))
        monkeypatch.setattr(runner, "PHASE4_REJECTED_SHA256", events_digest(()))
        substitute_scan["scores"] = _long_scores(())
        result = _run_long(tmp_path / "run", _ORDINARY, synthetic_stand_in=synthetic_stand_in)
        verdict = _aggregate_one(result, tmp_path)
        assert not any(PHASE4_ANOMALY_SCAN_CONTROL_ID in f for f in verdict.config_audit_failures)
        findings = _phase4_findings(verdict)
        if synthetic_stand_in:
            assert findings == []
        else:
            assert findings
            assert all(r.startswith(f"{SEVERITY_REFUSAL}:") for r in findings)
            assert not verdict.lock_in_permitted


# ---------------------------------------------------------------------------
# Real-archive integration — xfailed pending archive restoration
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.xfail(
    reason=(
        "GCP archive currently under repair as of 2026-05-05 — the same "
        "reason behind tests/acquisition/test_validate.py and "
        "tests/anomaly/test_scan.py's xfailed integration tests. This test "
        "exercises the full Phase 4 runner pipeline against a one-month "
        "subset of the real archive. Switches to xpass when the archive is "
        "restored and a cleaned-parquet subset is materialised under "
        "data/processed/."
    ),
    strict=False,
)
def test_real_archive_phase4_runner(tmp_path: Path) -> None:
    """End-to-end real-archive runner test.

    Asserts the runner produces a structurally valid verdict against a one-month subset of the
    real archive, with one stand-in event. That is a dry run: a real run reads the main set and the
    registered calendar, and the runner refuses this span and event (round 8, L1). The
    production-scale run is post-lock and has no driver yet (``s1-phase4-run-driver``); §6.8 item
    5's real-scan parts call the scan, not this runner.
    """
    archive_dir = Path(__file__).resolve().parents[3] / "data" / "processed"
    start = datetime(2010, 3, 1, tzinfo=timezone.utc)
    end = datetime(2010, 4, 1, tzinfo=timezone.utc)
    result = run_phase4_anomaly_scan(
        archive_dir=archive_dir,
        start_date=start,
        end_date=end,
        events=[EventWindow(1, _ts("2010-03-15 12:00"), _ts("2010-03-15 14:00"))],
        rejected_events=(),
        holdout_cache_dir=tmp_path / "cache",
        synthetic_stand_in=True,
    )
    assert isinstance(result, Phase4AnomalyScanResult)
    assert result.synthetic_stand_in is True
    assert result.config_echo["synthetic_stand_in"] is True
    assert result.verdict_zone in VERDICT_ZONE_SEVERITY


def test_the_result_is_frozen() -> None:
    """A verdict a caller could rewrite after the run is not a record (cr6,
    ``phase4_anomaly_scan.py:137``)."""
    assert Phase4AnomalyScanResult.__dataclass_params__.frozen  # type: ignore[attr-defined]
