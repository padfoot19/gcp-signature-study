r"""Tests for the event-aggregated Phase-4 test (§6.6, amendment 2026-09-25, fifth entry).

Oracles, named per ``docs/testing_instructions.md`` §1:

- **A brute-force transcription of the §6.6 text** (``_reference``), written from the protocol, not
  from the implementation: it loops over every shift, every event and every grid window, tests the
  window/event overlap literally in seconds, and derives each lag correlation from the seconds two
  windows share. No prefix sums, no run decomposition, no vectorised gather — so it cannot share the
  implementation's arithmetic, only the specification.
- **An exact variance identity.** Under the moving-sum model ``g_w = (b_w + b_{w+1} + b_{w+2})/sqrt 3``
  with iid unit ``b``, ``Var(sum_{w in S} g_w)`` is the squared norm of the summed coefficient vectors —
  computed exactly, not by simulation. It pins the 2/3 and 1/3 lag correlations the standardisation
  claims.
- **Linear algebra** for the de-seasonalisation: least squares removes a signal lying in the span of
  its design exactly.
- **The protocol's own date lists** for the event arms (29 Dec - 4 Jan; 20-22 Sep).
- **Phipson & Smyth's (1 + #>=)/(1 + B)**, with ties built deliberately (§2.3).

Every guard is driven through the public entry point with an input it must reject, and has a mirror
that a reject-everything guard would fail (§2.5, §2.6).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest
from scipy.stats import norm

from gcpsig.anomaly.enrichment import (
    AGGREGATE_P_THRESHOLD,
    NEW_YEAR_EXCLUSION_DATES,
    PEACE_DAY_EXCLUSION_DATES,
    WINDOW_LAG_CORRELATIONS,
    WINDOWS_PER_DAY,
    AggregateEnrichment,
    AggregateScoreField,
    EventWindow,
    _deseasonalise,
    _shift_p_value,
    aggregate_enrichment,
    aggregate_event_arms,
    aggregate_span_days,
    build_aggregate_score_field,
    has_scored_event,
)
from gcpsig.anomaly.scan import STRIDE_SECONDS, WINDOW_SECONDS

UTC = timezone.utc
START = datetime(2003, 12, 20, tzinfo=UTC)
STRIDE_NS = STRIDE_SECONDS * 10**9
WINDOW_NS = WINDOW_SECONDS * 10**9


def _ts(dt: datetime) -> pd.Timestamp:
    return pd.Timestamp(dt)


def _event(eid: int, start: datetime, hours: float) -> EventWindow:
    return EventWindow(eid, _ts(start), _ts(start + timedelta(hours=hours)))


def _scores(
    n_days: int,
    rng: np.random.Generator,
    present_fraction: float = 1.0,
    gaps: Sequence[tuple[int, int]] = (),
) -> pd.DataFrame:
    """Scan-shaped scores on the grid: a random subset of windows, minus explicit gap ranges."""
    n = n_days * WINDOWS_PER_DAY
    keep = rng.random(n) < present_fraction
    for lo, hi in gaps:
        keep[lo:hi] = False
    idx = np.flatnonzero(keep)
    starts = pd.to_datetime(
        [START + timedelta(seconds=int(i) * STRIDE_SECONDS) for i in idx], utc=True
    )
    return pd.DataFrame({"window_start": starts, "score": rng.standard_normal(idx.size)})


# ------------------------------------------------------------------------ the brute-force oracle


def _reference(
    scores: pd.DataFrame, events: list[EventWindow], n_days: int
) -> tuple[float, list[float | None], float, int, list[int], list[float]]:
    """Transcribe §6.6 literally. Returns (T_0, null list with None for empty shifts, p, M, ids, z)."""
    n_grid = n_days * WINDOWS_PER_DAY
    start_ns = pd.Timestamp(START).value
    # normal scores from the ranking: descending score, ties to the earlier window (run_rank's rule)
    rows = sorted(
        zip(scores["window_start"], scores["score"], strict=True),
        key=lambda r: (-r[1], r[0].value),
    )
    n = len(rows)
    g_raw = {}
    for rank, (ws, _) in enumerate(rows, start=1):
        g_raw[(ws.value - start_ns) // STRIDE_NS] = norm.ppf((n - rank + 0.5) / n)
    # label-free harmonic removal on day means, days with a scored window only
    by_day: dict[int, list[float]] = {}
    for w, v in g_raw.items():
        by_day.setdefault(w // WINDOWS_PER_DAY, []).append(v)
    days = sorted(by_day)
    design = []
    for d in days:
        ph = (d + 0.5) / 365.2425
        design.append(
            [1.0] + [f(2 * math.pi * h * ph) for h in (1, 2) for f in (math.cos, math.sin)]
        )
    beta, *_ = np.linalg.lstsq(
        np.array(design), np.array([np.mean(by_day[d]) for d in days]), rcond=None
    )

    def fitted(d: int) -> float:
        ph = (d + 0.5) / 365.2425
        x = [1.0] + [f(2 * math.pi * h * ph) for h in (1, 2) for f in (math.cos, math.sin)]
        return float(np.dot(x, beta))

    g = {w: v - fitted(w // WINDOWS_PER_DAY) for w, v in g_raw.items()}
    # each event's windows, tested literally: window [w*300, w*300+900) overlaps [s, t)
    groups: dict[int, list[EventWindow]] = {}
    for e in events:
        groups.setdefault(e.event_id, []).append(e)
    ev_windows = {}
    for eid in sorted(groups):
        ws = set()
        for e in groups[eid]:
            s, t = e.start.value - start_ns, e.end.value - start_ns
            for w in range(n_grid):
                if w * STRIDE_NS < t and w * STRIDE_NS + WINDOW_NS > s:
                    ws.add(w)
        ev_windows[eid] = sorted(ws)

    def stat(k: int) -> tuple[float | None, list[int], list[float]]:
        zs, ids = [], []
        for eid, ws in ev_windows.items():
            pos = [(w + k * WINDOWS_PER_DAY) % n_grid for w in ws]
            present = [p in g for p in pos]
            if not any(present):
                continue
            total = sum(g[p] for p, ok in zip(pos, present, strict=True) if ok)
            var = sum(present)
            for i, wi in enumerate(ws):  # pairs from the event's own windows, shared seconds
                for j in range(i + 1, len(ws)):
                    shared = WINDOW_SECONDS - (ws[j] - wi) * STRIDE_SECONDS
                    if shared <= 0:
                        break  # ws is sorted: no later window shares a second with wi
                    if present[i] and present[j]:
                        var += 2 * shared / WINDOW_SECONDS
            zs.append(total / math.sqrt(var))
            ids.append(eid)
        if not zs:
            return None, ids, zs
        return sum(zs) / math.sqrt(len(zs)), ids, zs

    t0, ids0, z0 = stat(0)
    assert t0 is not None, "the oracle's fixture must leave an event a scored window"
    null = [stat(k)[0] for k in range(1, n_days)]
    valid = [t for t in null if t is not None]
    p = (1 + sum(t >= t0 for t in valid)) / (1 + len(valid))
    return t0, null, p, len(ids0), ids0, z0


def _field(scores: pd.DataFrame, n_days: int) -> AggregateScoreField:
    return build_aggregate_score_field(
        scores, start_date=START, end_date=START + timedelta(days=n_days)
    )


class TestAgainstTheBruteForceTranscription:
    """The implementation reproduces a literal, loop-by-loop reading of §6.6."""

    def test_matches_on_a_gapped_grid_with_empty_and_wrapping_events(self) -> None:
        """Oracle: ``_reference``. The fixture is built to reach every branch the rule has.

        400 days, 85% of windows scored plus an outage; a multi-window event whose window sets leave
        a one-stride gap, so a lag-2 pair spans it; an event entirely inside the outage (empty at its own times, so dropped
        there and kept where shifts move it onto scored windows); an event running off the end of
        the span (clipped, and wrapping under shifts); and a 24-hour event.

        **Why 400 days, not a handful.** Over a span far shorter than a year the annual and
        semiannual harmonics are nearly collinear: the design's condition number is 7.9e6 at 9 days
        and 1.5 at 400 (1.41 over the 5,479-day main set). At 9 days, ulp-level differences in how
        the oracle and the implementation sum the day means were amplified to a 5e-10 relative
        disagreement in T — a property of the fixture, not the code. Measured 2026-09-25.
        """
        n_days = 400
        rng = np.random.default_rng(20260925)
        outage = (200 * WINDOWS_PER_DAY + 30, 200 * WINDOWS_PER_DAY + 90)
        scores = _scores(n_days, rng, present_fraction=0.85, gaps=[outage])
        events = [
            _event(1, START + timedelta(days=17, hours=5), 3),
            # two intervals whose window sets are 10..13 and 15..17 strides into the hour: a one-
            # stride gap in the event's own set, so a lag-2 pair (13, 15) spans it
            _event(2, START + timedelta(days=52, hours=1), 0.1),
            _event(2, START + timedelta(days=52, hours=1, minutes=25), 0.2 / 60),
            _event(3, START + timedelta(days=200, hours=3, minutes=25), 3),  # inside the outage
            _event(4, START + timedelta(days=399, hours=22), 5),  # runs off the end
            _event(5, START + timedelta(days=123), 24),
            _event(6, START + timedelta(days=301, hours=12, minutes=7), 0.02),
            _event(7, START + timedelta(days=0, hours=0, minutes=1), 1),
        ]
        t0, null, p, m, ids, z = _reference(scores, events, n_days)
        res = aggregate_enrichment(_field(scores, n_days), events)

        assert 3 not in ids, "the fixture must leave one event empty at its own times"
        assert sum(t is not None for t in null) == n_days - 1
        assert res.statistic == pytest.approx(t0, rel=1e-12, abs=1e-12)
        assert res.n_events == m
        assert res.n_events_empty == len({e.event_id for e in events}) - m
        assert res.event_ids == tuple(ids)
        np.testing.assert_allclose(res.event_z, z, rtol=1e-11, atol=1e-12)
        expected_null = np.array([t for t in null if t is not None])
        np.testing.assert_allclose(res.null_statistics, expected_null, rtol=1e-11, atol=1e-12)
        assert res.n_shifts == n_days - 1
        assert res.n_shifts_without_events == sum(t is None for t in null)
        assert res.p_value == p
        assert res.significant == (p < AGGREGATE_P_THRESHOLD)

    def test_matches_on_a_complete_grid(self) -> None:
        """Oracle: ``_reference``. With every window scored, the standardisation is the same at
        every shift — the construction the synthetic measurements ran (2026-09-20). 400 days for
        the conditioning reason given above."""
        n_days = 400
        rng = np.random.default_rng(7)
        scores = _scores(n_days, rng)
        events = [
            _event(i, START + timedelta(days=61 * i, hours=3 * i), 1 + i) for i in range(1, 6)
        ]
        t0, null, p, m, _, _ = _reference(scores, events, n_days)
        res = aggregate_enrichment(_field(scores, n_days), events)
        assert res.statistic == pytest.approx(t0, rel=1e-12)
        np.testing.assert_allclose(
            res.null_statistics, [t for t in null if t is not None], rtol=1e-11
        )
        assert (res.n_events, res.p_value) == (m, p)


class TestStandardisation:
    """z_e is the event's sum over its scored windows divided by its null standard deviation."""

    @pytest.mark.parametrize("seed", range(6))
    def test_variance_equals_the_moving_sum_identity(self, seed: int) -> None:
        """Oracle: exact. Window w is ``(b_w + b_{w+1} + b_{w+2})/sqrt 3`` over iid unit blocks — the
        window covering three 300-s blocks — so ``Var(sum_S g)`` is ``||sum_S c_w||^2`` for the
        coefficient vectors c_w. Driven through ``aggregate_enrichment``: one event spanning grid
        windows ``a..b``, a random subset of them scored, and the variance read back from the
        ``event_sd`` the implementation divided by. Gaps of one stride leave lag-2 pairs across them,
        the case a per-run shortcut would drop."""
        rng = np.random.default_rng(seed)
        a, b = 40, 40 + int(rng.integers(3, 30))
        scored_in = np.flatnonzero(rng.random(b - a + 1) < 0.6) + a
        if scored_in.size == 0:
            scored_in = np.array([a])
        n = 2 * WINDOWS_PER_DAY
        keep = np.ones(n, dtype=bool)
        keep[a : b + 1] = False
        keep[scored_in] = True
        idx = np.flatnonzero(keep)
        starts = pd.to_datetime(
            [START + timedelta(seconds=int(i) * STRIDE_SECONDS) for i in idx], utc=True
        )
        scores = pd.DataFrame({"window_start": starts, "score": rng.standard_normal(idx.size)})
        # [s, t) overlapping exactly windows a..b: s = (a + 2) strides, t = b strides + 1 s
        event = EventWindow(
            1,
            _ts(START + timedelta(seconds=(a + 2) * STRIDE_SECONDS)),
            _ts(START + timedelta(seconds=b * STRIDE_SECONDS + 1)),
        )
        res = aggregate_enrichment(_field(scores, 2), [event])
        per = WINDOW_SECONDS // STRIDE_SECONDS
        coef = np.zeros(n + per)
        for w in scored_in:
            coef[w : w + per] += 1.0 / math.sqrt(per)
        assert res.event_sd[0] ** 2 == pytest.approx(float(coef @ coef), rel=1e-13)

    def test_lag_correlations_are_the_shared_seconds(self) -> None:
        """Oracle: the §6.6 text — "the seconds that overlapping windows share"."""
        assert WINDOW_LAG_CORRELATIONS == pytest.approx((600 / 900, 300 / 900))


class TestNormalScores:
    """Normal scores are read from the ranking, before any label, as Phi^-1((r - 1/2)/n) reversed."""

    def test_extremes_follow_the_formula(self) -> None:
        """Oracle: scipy's inverse normal at (n - r + 1/2)/n for rank r (rank 1 most anomalous)."""
        rng = np.random.default_rng(3)
        scores = _scores(3, rng, present_fraction=0.5)
        field = _field(scores, 3)
        n = len(scores)
        top = int(scores["score"].idxmax())
        bottom = int(scores["score"].idxmin())

        def pos(i: int) -> int:
            return int(
                (pd.Timestamp(scores["window_start"][i]).value - pd.Timestamp(START).value)
                // STRIDE_NS
            )

        assert field.normal_scores[pos(top)] == pytest.approx(norm.ppf((n - 0.5) / n), rel=1e-12)
        assert field.normal_scores[pos(bottom)] == pytest.approx(norm.ppf(0.5 / n), rel=1e-12)

    def test_ties_follow_the_ranking_contract(self) -> None:
        """Oracle: run_rank's rule — among equal scores the earlier window ranks first, so it gets
        the higher normal score. Saturated ``+inf`` windows are the case that produces ties."""
        rng = np.random.default_rng(4)
        scores = _scores(2, rng)
        scores.loc[[10, 500], "score"] = np.inf
        field = _field(scores, 2)
        a, b = sorted(
            (scores["window_start"][i].value - pd.Timestamp(START).value) // STRIDE_NS
            for i in (10, 500)
        )
        assert field.normal_scores[a] > field.normal_scores[b]
        assert field.normal_scores[b] > np.nanmax(np.delete(field.normal_scores, [a, b]))


class TestDeseasonalisation:
    """A label-free annual + semiannual harmonic is removed on day means."""

    def test_removes_a_harmonic_signal_exactly(self) -> None:
        """Oracle: least squares removes a signal in the span of its own design exactly. A planted
        day-level harmonic plus within-day noise that averages to zero on each day leaves day means
        of zero."""
        n_days, rng = 800, np.random.default_rng(5)
        day = np.repeat(np.arange(n_days), 4)
        ph = (day + 0.5) / 365.2425
        signal = 0.3 + 0.7 * np.cos(2 * np.pi * ph) - 0.4 * np.sin(4 * np.pi * ph)
        noise = rng.standard_normal(day.size)
        noise -= np.repeat(noise.reshape(n_days, 4).mean(axis=1), 4)
        out = _deseasonalise(signal + noise, day, n_days)
        np.testing.assert_allclose(out.reshape(n_days, 4).mean(axis=1), 0.0, atol=1e-10)

    def test_a_day_without_windows_does_not_enter_the_fit(self) -> None:
        """Oracle: the fit is over days that have windows. Dropping every window of one day must give
        the same corrected values elsewhere as a fit that never saw that day."""
        n_days, rng = 30, np.random.default_rng(6)
        day = np.repeat(np.arange(n_days), 5)
        vals = rng.standard_normal(day.size)
        keep = day != 11
        out_gapped = _deseasonalise(vals[keep], day[keep], n_days)

        def design(d: np.ndarray) -> np.ndarray:
            return np.column_stack(
                [np.ones_like(d, dtype=float)]
                + [
                    f(2 * np.pi * h * (d + 0.5) / 365.2425)
                    for h in (1, 2)
                    for f in (np.cos, np.sin)
                ]
            )

        days = np.array([d for d in range(n_days) if d != 11])
        means = np.array([vals[day == d].mean() for d in days])
        beta, *_ = np.linalg.lstsq(design(days), means, rcond=None)
        np.testing.assert_allclose(out_gapped, vals[keep] - (design(day[keep]) @ beta), atol=1e-12)


class TestPValue:
    """Phipson & Smyth: p = (1 + #{null >= observed}) / (1 + B), with ties counted."""

    def test_every_shift_tying_gives_one(self) -> None:
        """A degenerate null where every shift ties: ``>=`` gives 1, ``>`` would give 1/(B+1)."""
        assert _shift_p_value(2.0, np.full(99, 2.0)) == 1.0

    def test_quantised_ties_count(self) -> None:
        """Three of ten null values equal the observed and two exceed it: (1 + 5)/11."""
        null = np.array([0.0, 1.0, 1.0, 1.0, 2.0, 3.0, -1.0, 0.5, 0.2, 0.1])
        assert _shift_p_value(1.0, null) == pytest.approx(6 / 11)

    def test_empty_null_gives_one(self) -> None:
        """No valid shift: the observed is its own only reference, p = 1/1."""
        assert _shift_p_value(5.0, np.array([])) == 1.0

    def test_the_entry_point_uses_the_tie_rule(self) -> None:
        """Ties cannot be engineered through rank-based normal scores and a floating-point fit, so the
        binding is pinned on the source (testing_instructions §2.2a) rather than on an object."""
        import inspect

        from gcpsig.anomaly import enrichment

        assert "_shift_p_value(" in inspect.getsource(enrichment.aggregate_enrichment)


class TestDecisionAndEdges:
    """The decision is strict, and the empty-event rule reaches every position."""

    def _planted(self, n_days: int) -> AggregateEnrichment:
        rng = np.random.default_rng(11)
        scores = _scores(n_days, rng)
        event = _event(1, START + timedelta(days=n_days // 2, hours=6), 2)
        field_pos = [
            (ws.value - pd.Timestamp(START).value) // STRIDE_NS for ws in scores["window_start"]
        ]
        lo = (event.start.value - pd.Timestamp(START).value - WINDOW_NS) // STRIDE_NS + 1
        hi = (event.end.value - pd.Timestamp(START).value - 1) // STRIDE_NS
        hot = [i for i, w in enumerate(field_pos) if lo <= w <= hi]
        scores.loc[hot, "score"] = 50.0 + np.arange(len(hot))
        return aggregate_enrichment(_field(scores, n_days), [event])

    def test_p_at_the_threshold_is_not_significant(self) -> None:
        """100 days: the planted event is the maximum over 99 shifts, so p = 1/100 = 0.01 exactly,
        and the criterion is strict (§6.6: p < 0.01)."""
        res = self._planted(100)
        assert res.statistic > res.null_statistics.max()
        assert res.p_value == 0.01
        assert res.significant is False

    def test_p_below_the_threshold_is_significant(self) -> None:
        """Mirror: 101 days gives p = 1/101 < 0.01."""
        res = self._planted(101)
        assert res.statistic > res.null_statistics.max()
        assert res.p_value == pytest.approx(1 / 101)
        assert res.significant is True

    def test_shifts_that_empty_every_event_leave_the_null(self) -> None:
        """Scored windows on one day only: every shift moves the single event off them, so no shift
        has a statistic, all four are counted, and p = 1/1."""
        n_days, rng = 5, np.random.default_rng(12)
        day2 = [(2 * WINDOWS_PER_DAY, 3 * WINDOWS_PER_DAY)]
        scores = _scores(
            n_days, rng, gaps=[(0, day2[0][0]), (day2[0][1], n_days * WINDOWS_PER_DAY)]
        )
        res = aggregate_enrichment(
            _field(scores, n_days), [_event(1, START + timedelta(days=2, hours=4), 1)]
        )
        assert (res.n_shifts, res.n_shifts_without_events, res.null_statistics.size) == (4, 4, 0)
        assert res.p_value == 1.0

    def test_detects_what_it_is_for(self) -> None:
        """Purpose (§4): a modest elevation of every event's windows is detected, and the same fixture
        without it is not. 400 days, so p < 0.01 is attainable at all (the smallest p is 1/400; at
        60 days it is 1/60, and the assertion could never hold). Perturbed: an intermediate lift
        gives an intermediate p, so the fixture is saturated at neither end."""
        n_days, rng = 400, np.random.default_rng(13)
        base = _scores(n_days, rng, present_fraction=0.9)
        events = [
            _event(i, START + timedelta(days=int(d), hours=int(h)), 3)
            for i, (d, h) in enumerate(
                zip(rng.integers(1, 398, 12), rng.integers(0, 20, 12), strict=True), start=1
            )
        ]
        field_pos = np.array(
            [(ws.value - pd.Timestamp(START).value) // STRIDE_NS for ws in base["window_start"]]
        )
        inside = np.zeros(len(base), dtype=bool)
        for e in events:
            lo = (e.start.value - pd.Timestamp(START).value - WINDOW_NS) // STRIDE_NS + 1
            hi = (e.end.value - pd.Timestamp(START).value - 1) // STRIDE_NS
            inside |= (field_pos >= lo) & (field_pos <= hi)
        p = {}
        for lift in (0.0, 0.05, 0.4):
            s = base.copy()
            s.loc[inside, "score"] += lift
            p[lift] = aggregate_enrichment(_field(s, n_days), events).p_value
        assert p[0.4] < AGGREGATE_P_THRESHOLD <= p[0.0]
        assert p[0.4] < p[0.05] < p[0.0]


class TestEventArms:
    """The headline excludes runs touching 29 Dec - 4 Jan; one arm also excludes 20-22 Sep."""

    def test_the_date_lists_are_the_protocols(self) -> None:
        """Oracle: §6.6 as amended — the headline window and the Peace-Day arm, by calendar date."""
        assert NEW_YEAR_EXCLUSION_DATES == (
            (12, 29),
            (12, 30),
            (12, 31),
            (1, 1),
            (1, 2),
            (1, 3),
            (1, 4),
        )
        assert PEACE_DAY_EXCLUSION_DATES == ((9, 20), (9, 21), (9, 22))

    def test_touching_is_half_open_and_by_utc_date(self) -> None:
        """An interval ending exactly at 29 Dec 00:00 UTC does not touch it; one second later does.
        A +05:00 time on 5 Jan that is 4 Jan in UTC touches the window. Leap-year 28 Dec stays."""
        dec29 = datetime(2004, 12, 29, tzinfo=UTC)
        ev = [
            EventWindow(1, _ts(dec29 - timedelta(hours=2)), _ts(dec29)),  # ends at the boundary
            EventWindow(2, _ts(dec29 - timedelta(hours=2)), _ts(dec29 + timedelta(seconds=1))),
            EventWindow(
                3,
                pd.Timestamp("2005-01-05T02:00:00+05:00"),
                pd.Timestamp("2005-01-05T03:00:00+05:00"),
            ),
            EventWindow(
                4,
                _ts(datetime(2004, 12, 28, 10, tzinfo=UTC)),
                _ts(datetime(2004, 12, 28, 11, tzinfo=UTC)),
            ),
            EventWindow(
                5,
                _ts(datetime(2005, 1, 5, 1, tzinfo=UTC)),
                _ts(datetime(2005, 1, 5, 2, tzinfo=UTC)),
            ),
        ]
        arms = aggregate_event_arms(ev)
        assert sorted({e.event_id for e in arms.headline}) == [1, 4, 5]
        assert sorted({e.event_id for e in arms.all_events}) == [1, 2, 3, 4, 5]

    def test_a_multi_window_event_leaves_whole(self) -> None:
        """One of an event's windows touching the range removes every window of that event."""
        ev = [
            EventWindow(
                9,
                _ts(datetime(2006, 12, 10, tzinfo=UTC)),
                _ts(datetime(2006, 12, 10, 1, tzinfo=UTC)),
            ),
            EventWindow(
                9,
                _ts(datetime(2006, 12, 30, tzinfo=UTC)),
                _ts(datetime(2006, 12, 30, 1, tzinfo=UTC)),
            ),
            EventWindow(
                8,
                _ts(datetime(2006, 12, 10, tzinfo=UTC)),
                _ts(datetime(2006, 12, 10, 1, tzinfo=UTC)),
            ),
        ]
        arms = aggregate_event_arms(ev)
        assert [e.event_id for e in arms.headline] == [8]

    def test_the_peace_day_arm_removes_both(self) -> None:
        """The Peace-Day arm is the headline set minus runs touching 20-22 September."""
        ev = [
            _event(1, datetime(2008, 9, 21, 12, tzinfo=UTC), 1),
            _event(2, datetime(2008, 12, 31, 12, tzinfo=UTC), 1),
            _event(3, datetime(2008, 9, 19, 12, tzinfo=UTC), 1),
        ]
        arms = aggregate_event_arms(ev)
        assert sorted({e.event_id for e in arms.headline}) == [1, 3]
        assert sorted({e.event_id for e in arms.headline_minus_peace_day}) == [3]


class TestGuards:
    """Each guard through the public entry point, with a mirror a reject-everything guard fails."""

    def _base(self) -> pd.DataFrame:
        return _scores(3, np.random.default_rng(21), present_fraction=0.6)

    def test_a_well_formed_input_is_accepted(self) -> None:
        """The mirror for every guard below."""
        field = _field(self._base(), 3)
        assert field.n_windows_scored == len(self._base())

    def test_off_grid_window_start_is_rejected(self) -> None:
        """Without the guard an off-stride start would floor onto a neighbouring window silently."""
        s = self._base()
        s.loc[0, "window_start"] = pd.Timestamp(s["window_start"].iloc[0]) + pd.Timedelta(seconds=7)
        with pytest.raises(ValueError):
            _field(s, 3)

    def test_window_start_outside_the_span_is_rejected(self) -> None:
        """A window starting at the span's end: without the guard it reaches the fit's lookup and
        raises IndexError — a different type — so this input tests this guard alone (§2.6). A window
        *before* the span would not: ``np.bincount`` rejects its negative day with ValueError too."""
        s = self._base()
        s.loc[0, "window_start"] = pd.Timestamp(START + timedelta(days=3))
        with pytest.raises(ValueError):
            _field(s, 3)

    def test_duplicate_window_start_is_rejected(self) -> None:
        """Without the guard the second score would overwrite the first silently."""
        s = self._base()
        s = pd.concat([s, s.iloc[[0]]], ignore_index=True)
        with pytest.raises(ValueError):
            _field(s, 3)

    def test_span_must_start_at_utc_midnight(self) -> None:
        """A 06:00 start with scores on its own 06:00 grid and a whole-day span: every other guard
        accepts it, so only the midnight guard can refuse it (§2.6) — whole-day shifts and day
        means need day boundaries at the span's start."""
        six = START + timedelta(hours=6)
        idx = np.arange(0, 3 * WINDOWS_PER_DAY, 3)
        starts = pd.to_datetime(
            [six + timedelta(seconds=int(i) * STRIDE_SECONDS) for i in idx], utc=True
        )
        s = pd.DataFrame(
            {"window_start": starts, "score": np.random.default_rng(24).standard_normal(idx.size)}
        )
        with pytest.raises(ValueError):
            build_aggregate_score_field(s, start_date=six, end_date=six + timedelta(days=3))

    def test_span_start_must_be_tz_aware(self) -> None:
        """A naive start is refused before any arithmetic."""
        with pytest.raises(ValueError):
            build_aggregate_score_field(
                self._base(), start_date=datetime(2003, 12, 20), end_date=START + timedelta(days=3)
            )

    @pytest.mark.parametrize("hours", [36, 24], ids=["not-whole-days", "one-day"])
    def test_span_must_be_two_or_more_whole_days(self, hours: int) -> None:
        """A shift is a whole day, and one day leaves no shift."""
        s = _scores(1, np.random.default_rng(22))
        with pytest.raises(ValueError):
            build_aggregate_score_field(
                s, start_date=START, end_date=START + timedelta(hours=hours)
            )

    def test_no_event_with_a_scored_window_is_rejected(self) -> None:
        """T is undefined with M = 0 at the observed position."""
        field = _field(self._base(), 3)
        outside = [_event(1, START + timedelta(days=10), 1)]
        with pytest.raises(ValueError):
            aggregate_enrichment(field, outside)

    def test_an_event_with_a_scored_window_is_accepted(self) -> None:
        """The mirror of the M = 0 guard."""
        field = _field(_scores(3, np.random.default_rng(23)), 3)
        assert aggregate_enrichment(field, [_event(1, START + timedelta(days=1), 1)]).n_events == 1


class TestSpanAndScoredEventHelpers:
    """The two predicates the Phase-4 runner applies before the scan and before an arm.

    Each is the aggregate's own rule, so each is checked against the aggregate itself.
    """

    def test_the_main_set_is_5479_days(self) -> None:
        start = datetime(2000, 1, 1, tzinfo=UTC)
        assert aggregate_span_days(start, datetime(2015, 1, 1, tzinfo=UTC)) == 5_479

    @pytest.mark.parametrize(
        ("start", "end"),
        [
            (START + timedelta(hours=1), START + timedelta(days=5, hours=1)),
            (START, START + timedelta(days=1)),
            (START, START + timedelta(days=4, hours=6)),
            (START.replace(tzinfo=None), START + timedelta(days=4)),
            (START, (START + timedelta(days=4)).replace(tzinfo=None)),
        ],
        ids=["not_midnight", "one_day", "partial_day", "naive_start", "naive_end"],
    )
    def test_a_span_the_aggregate_refuses_is_refused_alike(
        self, start: datetime, end: datetime
    ) -> None:
        with pytest.raises(ValueError):
            aggregate_span_days(start, end)
        with pytest.raises(ValueError):
            build_aggregate_score_field(
                _scores(5, np.random.default_rng(3)), start_date=start, end_date=end
            )

    @pytest.mark.parametrize("scored", [True, False])
    def test_a_scored_event_is_what_the_aggregate_needs(self, scored: bool) -> None:
        """``has_scored_event`` is False exactly when ``aggregate_enrichment`` cannot define T."""
        event = _event(1, START + timedelta(days=1, hours=3), 2.0)
        first = (event.start.value - pd.Timestamp(START).value) // STRIDE_NS - 3
        gaps = [] if scored else [(int(first), int(first) + 40)]
        field = _field(_scores(4, np.random.default_rng(8), gaps=gaps), 4)
        assert has_scored_event(field, [event]) is scored
        if scored:
            aggregate_enrichment(field, [event])
        else:
            with pytest.raises(ValueError):
                aggregate_enrichment(field, [event])
