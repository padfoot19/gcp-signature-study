r"""Tests for the event-aggregated Phase-4 test (§6.6, amendment 2026-09-25, fifth entry; 2026-10-10).

Oracles, named per ``docs/testing_instructions.md`` §1:

- **A brute-force transcription of the §6.6 text** (``_reference``), written from the protocol, not
  from the implementation: it loops over every whole-week shift, every event and every grid window,
  tests the window/event overlap literally in seconds, finds §5.3's window by enumerating every
  registered second and its central grid window by searching every position, pads the circle to whole
  weeks by hand, and derives each lag correlation from the seconds two windows share. No prefix sums,
  no run decomposition, no vectorised gather — so it cannot share the implementation's arithmetic,
  only the specification.
- **Production's §5.3 placement** (``paths.window.centred_window_start``), for the median-second
  window, and hand-computed cases for its tie and clipping conventions.
- **Exact invariance**: a field that is a function of weekday and time of day alone gives the same
  statistics at every whole-week shift.
- **An exact variance identity.** Under the moving-sum model ``g_w = (b_w + b_{w+1} + b_{w+2})/sqrt 3``
  with iid unit ``b``, ``Var(sum_{w in S} g_w)`` is the squared norm of the summed coefficient vectors —
  computed exactly, not by simulation. It pins the 2/3 and 1/3 lag correlations the standardisation
  claims.
- **Linear algebra** for the de-seasonalisation: least squares removes a signal lying in the span of
  its design exactly.
- **The protocol's own date lists** for the event arms (29 Dec - 4 Jan; 20-22 Sep).
- **§4.2's null-trial bar in Phase 4, read literally** (amendment 2026-12-08, twenty-seventh entry,
the owner's decision
  of 2026-12-09, item 6 (a)): ``_reference`` given the grid positions over the bar reads each such
  window for no event, at the events' own times and at every shift, as an unscored window, and
  lists what it left out at the events' own times.
- **Phipson & Smyth's (1 + #>=)/(1 + B)**, with ties built deliberately (§2.3), and the min-p's
  ties counted against the calendar on a hand-computed case; the Bonferroni bound as a property.

Every guard is driven through the public entry point with an input it must reject, and has a mirror
that a reject-everything guard would fail (§2.5, §2.6).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd
import pytest
from scipy.stats import norm

from gcpsig.anomaly.enrichment import (
    AGGREGATE_P_THRESHOLD,
    NEW_YEAR_EXCLUSION_DATES,
    PEACE_DAY_EXCLUSION_DATES,
    SHIFT_DAYS,
    WINDOW_LAG_CORRELATIONS,
    WINDOWS_PER_DAY,
    AggregateEnrichment,
    AggregateScoreField,
    EventWindow,
    _deseasonalise,
    _group_p_values,
    _minp_p_value,
    aggregate_enrichment,
    aggregate_event_arms,
    aggregate_field_from_ranks,
    aggregate_field_ranks,
    aggregate_span_days,
    build_aggregate_score_field,
    central_grid_position,
    has_scored_event,
    median_second_window,
    read_identical_windows_once,
)
from gcpsig.anomaly.rank import run_rank
from gcpsig.anomaly.scan import STRIDE_SECONDS, WINDOW_SECONDS
from gcpsig.paths.window import centred_window_start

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


def _central_window_literal(windows: list[EventWindow], n_grid: int) -> int:
    """§5.3 and §6.6 read literally: the registered window holding the event's median registered
    second, then the grid window whose centre is nearest that window's midpoint — every second
    enumerated, every position searched, a tie going to the even position."""
    start_ns = pd.Timestamp(START).value
    ordered = sorted(windows, key=lambda e: (e.start.value, e.end.value))
    owner: list[int] = []
    for i, e in enumerate(ordered):
        owner += [i] * ((e.end.value - e.start.value) // 10**9)
    chosen = ordered[owner[math.ceil(len(owner) / 2) - 1]]
    s = (chosen.start.value - start_ns) // 10**9
    t = (chosen.end.value - start_ns) // 10**9
    mid = (s + t) // 2
    best, best_d = 0, math.inf
    for w in range(n_grid):
        d = abs(w * STRIDE_SECONDS + WINDOW_SECONDS / 2 - mid)
        if d < best_d or (d == best_d and w % 2 == 0):
            best, best_d = w, d
    return best


def _reference(
    scores: pd.DataFrame,
    events: list[EventWindow],
    n_days: int,
    over_bar: frozenset[int] = frozenset(),
) -> dict[str, Any]:
    """Transcribe §6.6 literally. Each rule: ``t0``, ``null`` (the shifts in the combined null),
    ``p``, ``ids`` and ``z`` at the events' own times; and the combined ``p`` and the null's shifts.

    ``over_bar`` holds the grid positions of scored windows over §4.2's null-trial bar: "A window
    over the bar is not read for the event under that rule, as an unscored window is not, and an
    event left with none is dropped there for that rule" (amendment 2026-12-08, twenty-seventh
    entry). Each rule also gives ``bar_ids``, the events it dropped at their own times with a scored
    window left, and ``bar_windows``, ``(event, position)`` for each own-time scored window over the
    bar."""
    n_grid = n_days * WINDOWS_PER_DAY
    n_weeks = -(-n_days // 7)
    n_circle = n_weeks * 7 * WINDOWS_PER_DAY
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
    rules: dict[str, dict[int, list[int]]] = {"full": {}, "central": {}}
    for eid in sorted(groups):
        ws = set()
        for e in groups[eid]:
            s, t = e.start.value - start_ns, e.end.value - start_ns
            for w in range(n_grid):
                if w * STRIDE_NS < t and w * STRIDE_NS + WINDOW_NS > s:
                    ws.add(w)
        rules["full"][eid] = sorted(ws)
        rules["central"][eid] = [_central_window_literal(groups[eid], n_grid)]

    def stat(
        ev_windows: dict[int, list[int]], k: int
    ) -> tuple[float | None, list[int], list[float]]:
        zs, ids = [], []
        for eid, ws in ev_windows.items():
            pos = [(w + k * 7 * WINDOWS_PER_DAY) % n_circle for w in ws]
            # the padding days are unscored; a window over §4.2's bar is read as one unscored
            present = [p < n_grid and p in g and p not in over_bar for p in pos]
            if not any(present):
                continue
            total = sum(g[p] for p, ok in zip(pos, present, strict=True) if ok)
            var = float(sum(present))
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

    by_rule = {name: [stat(rules[name], k) for k in range(n_weeks)] for name in rules}
    t_k = {name: [r[0] for r in by_rule[name]] for name in rules}
    assert t_k["full"][0] is not None and t_k["central"][0] is not None, "fixture must define T"
    group = [0] + [
        k for k in range(1, n_weeks) if t_k["full"][k] is not None and t_k["central"][k] is not None
    ]

    def p_at(name: str, k: int) -> float:
        return sum(t_k[name][j] >= t_k[name][k] for j in group) / len(group)  # type: ignore[operator]

    m = {k: min(p_at("full", k), p_at("central", k)) for k in group}
    out: dict[str, Any] = {
        "n_weeks": n_weeks,
        "group": group,
        "p": sum(m[k] <= m[0] for k in group) / len(group),
    }
    for name in rules:
        own = rules[name]
        out[name] = {
            "t0": t_k[name][0],
            "null": [t_k[name][k] for k in group[1:]],
            "p": p_at(name, 0),
            "ids": by_rule[name][0][1],
            "z": by_rule[name][0][2],
            "bar_ids": [
                eid
                for eid, ws in own.items()
                if any(w in g for w in ws) and all(w not in g or w in over_bar for w in ws)
            ],
            "bar_windows": [
                (eid, w) for eid, ws in own.items() for w in ws if w in g and w in over_bar
            ],
        }
    return out


def _field(scores: pd.DataFrame, n_days: int) -> AggregateScoreField:
    return build_aggregate_score_field(
        scores, start_date=START, end_date=START + timedelta(days=n_days)
    )


class TestAgainstTheBruteForceTranscription:
    """The implementation reproduces a literal, loop-by-loop reading of §6.6."""

    def test_matches_on_a_gapped_grid_with_empty_and_wrapping_events(self) -> None:
        """Oracle: ``_reference``. The fixture is built to reach every branch the rule has.

        400 days — 57 weeks and a day, so the circle is padded with six unscored days — 85% of
        windows scored plus an outage; a multi-window event whose window sets leave a one-stride gap,
        so a lag-2 pair spans it; a multi-window event whose median second lies in its second window,
        so §5.3's window is not the first; an event entirely inside the outage (empty under both
        rules at its own times, so dropped there and kept where shifts move it onto scored windows);
        an event running off the end of the span (clipped, its central window the unscored last
        position, and wrapping over the padding under shifts); and a 24-hour event.

        **Why 400 days, not a handful.** Over a span far shorter than a year the annual and
        semiannual harmonics are nearly collinear: the design's condition number is 7.9e6 at 9 days
        and 1.5 at 400 (1.41 over the 5,479-day main set). At 9 days, ulp-level differences in how
        the oracle and the implementation sum the day means were amplified to a 5e-10 relative
        disagreement in T — a property of the fixture, not the code. Measured 2026-09-25.
        """
        n_days = 400
        rng = np.random.default_rng(20260925)
        outage = (200 * WINDOWS_PER_DAY + 30, 200 * WINDOWS_PER_DAY + 90)
        # the last two positions are never scored, as in production, so the run-off event's
        # central window (clipped to the last position) is empty at its own times
        ends = (n_days * WINDOWS_PER_DAY - 2, n_days * WINDOWS_PER_DAY)
        scores = _scores(n_days, rng, present_fraction=0.85, gaps=[outage, ends])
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
            # 10 min, 2 h, 5 min: the median second is in the second window
            _event(8, START + timedelta(days=88, hours=2), 1 / 6),
            _event(8, START + timedelta(days=88, hours=4), 2),
            _event(8, START + timedelta(days=88, hours=9), 1 / 12),
        ]
        ref = _reference(scores, events, n_days)
        res = aggregate_enrichment(_field(scores, n_days), events)

        assert 3 not in ref["full"]["ids"], (
            "the fixture must leave one event empty at its own times"
        )
        assert 4 not in ref["central"]["ids"], "the run-off event's central window must be unscored"
        assert ref["n_weeks"] == 58 and len(ref["group"]) == 58
        for name, rule in (("full", res.full), ("central", res.central)):
            r = ref[name]
            assert rule.statistic == pytest.approx(r["t0"], rel=1e-12, abs=1e-12)
            assert rule.n_events == len(r["ids"])
            assert rule.n_events_empty == len({e.event_id for e in events}) - len(r["ids"])
            assert rule.event_ids == tuple(r["ids"])
            np.testing.assert_allclose(rule.event_z, r["z"], rtol=1e-11, atol=1e-12)
            np.testing.assert_allclose(rule.null_statistics, r["null"], rtol=1e-11, atol=1e-12)
            assert rule.p_value == r["p"]
        assert (res.n_weeks, res.n_shifts) == (58, 57)
        assert res.n_shifts_without_statistic == 58 - len(ref["group"])
        assert res.p_value == ref["p"]
        assert res.significant == (ref["p"] < AGGREGATE_P_THRESHOLD)

    def test_matches_on_a_complete_grid(self) -> None:
        """Oracle: ``_reference``. 406 days, exactly 58 weeks, so there is no padding, and every
        window scored. 400-odd days for the conditioning reason given above."""
        n_days = 406
        rng = np.random.default_rng(7)
        scores = _scores(n_days, rng)
        events = [
            _event(i, START + timedelta(days=61 * i, hours=3 * i), 1 + i) for i in range(1, 6)
        ]
        ref = _reference(scores, events, n_days)
        res = aggregate_enrichment(_field(scores, n_days), events)
        for name, rule in (("full", res.full), ("central", res.central)):
            assert rule.statistic == pytest.approx(ref[name]["t0"], rel=1e-12)
            np.testing.assert_allclose(rule.null_statistics, ref[name]["null"], rtol=1e-11)
            assert rule.p_value == ref[name]["p"]
        assert (res.n_weeks, res.p_value) == (58, ref["p"])


def _literal_windows(e: EventWindow, n_grid: int) -> list[int]:
    """Grid positions whose window overlaps ``e``, tested literally in nanoseconds."""
    s, t = e.start.value - pd.Timestamp(START).value, e.end.value - pd.Timestamp(START).value
    return [w for w in range(n_grid) if w * STRIDE_NS < t and w * STRIDE_NS + WINDOW_NS > s]


def _with_bar(scores: pd.DataFrame, over: set[int]) -> pd.DataFrame:
    """The scores with the scan's ``over_null_bar`` column, true at the grid positions ``over``."""
    pos = (scores["window_start"] - pd.Timestamp(START)) // pd.Timedelta(seconds=STRIDE_SECONDS)
    return scores.assign(over_null_bar=pos.isin(over).to_numpy())


class TestTheNullTrialBar:
    """§4.2's null-trial bar in Phase 4 (amendment 2026-12-08, twenty-seventh entry, the owner's
    decision of 2026-12-09, item 6 (a)): a scored window over the bar on its own cells is not read
    for an event under a rule, at the event's own times or where a shift puts it, and an event left
    with none is dropped there for that rule. Oracle: ``_reference`` with the windows over the
    bar."""

    N_DAYS = 400

    def _setting(self) -> tuple[pd.DataFrame, list[EventWindow], set[int]]:
        """The gapped grid's scores and events, and the positions over the bar.

        - Event 1 (three hours): every window over the bar, so it is dropped under both rules.
        - Event 5 (a day): one window that is not its central one, so it stays under both, less
          that window under ``full``.
        - Event 8 (three registered windows): its central window, so ``central`` drops it and
          ``full`` keeps it.
        - Four percent of every other position, so the shifts meet windows over the bar too.
        """
        n_grid = self.N_DAYS * WINDOWS_PER_DAY
        rng = np.random.default_rng(20261209)
        outage = (200 * WINDOWS_PER_DAY + 30, 200 * WINDOWS_PER_DAY + 90)
        events = [
            _event(1, START + timedelta(days=17, hours=5), 3),
            _event(3, START + timedelta(days=200, hours=3, minutes=25), 3),  # inside the outage
            _event(5, START + timedelta(days=123), 24),
            _event(6, START + timedelta(days=301, hours=12, minutes=7), 0.02),
            _event(8, START + timedelta(days=88, hours=2), 1 / 6),
            _event(8, START + timedelta(days=88, hours=4), 2),
            _event(8, START + timedelta(days=88, hours=9), 1 / 12),
        ]
        e5 = _literal_windows(events[2], n_grid)
        c5 = _central_window_literal([events[2]], n_grid)
        c8 = _central_window_literal(events[4:], n_grid)
        planted = set(_literal_windows(events[0], n_grid)) | {e5[7], c8}
        assert e5[7] != c5
        # 85% of the grid scored, less the outage and the last two positions, and every window
        # planted over the bar scored, so each is left out by the bar and not by a gap.
        keep = rng.random(n_grid) < 0.85
        keep[outage[0] : outage[1]] = False
        keep[n_grid - 2 :] = False
        keep[sorted(planted)] = True
        idx = np.flatnonzero(keep)
        starts = pd.to_datetime(
            [START + timedelta(seconds=int(i) * STRIDE_SECONDS) for i in idx], utc=True
        )
        scores = pd.DataFrame({"window_start": starts, "score": rng.standard_normal(idx.size)})
        over = planted | set(np.flatnonzero(rng.random(n_grid) < 0.04).tolist())
        return _with_bar(scores, over), events, over

    def test_matches_the_brute_force_with_windows_over_the_bar(self) -> None:
        scores, events, over = self._setting()
        scored = {
            int(p)
            for p in (scores["window_start"] - pd.Timestamp(START))
            // pd.Timedelta(seconds=STRIDE_SECONDS)
        }
        ref = _reference(scores, events, self.N_DAYS, over_bar=frozenset(over & scored))
        res = aggregate_enrichment(_field(scores, self.N_DAYS), events)

        # The fixture reaches what it is built for: event 1 dropped by both rules, event 8 by
        # ``central`` alone, event 5 kept by both with a window left out; event 3, in the outage,
        # empty and not dropped by the bar.
        assert ref["full"]["bar_ids"] == [1] and ref["central"]["bar_ids"] == [1, 8]
        assert {5, 8} <= set(ref["full"]["ids"]) and 5 in ref["central"]["ids"]
        assert 3 not in ref["full"]["ids"] + ref["full"]["bar_ids"]
        assert any(eid == 5 for eid, _ in ref["full"]["bar_windows"])
        for name, rule in (("full", res.full), ("central", res.central)):
            r = ref[name]
            assert rule.statistic == pytest.approx(r["t0"], rel=1e-12, abs=1e-12)
            assert rule.n_events == len(r["ids"])
            assert rule.n_events_empty == len({e.event_id for e in events}) - len(r["ids"])
            assert rule.event_ids == tuple(r["ids"])
            np.testing.assert_allclose(rule.event_z, r["z"], rtol=1e-11, atol=1e-12)
            np.testing.assert_allclose(rule.null_statistics, r["null"], rtol=1e-11, atol=1e-12)
            assert rule.p_value == r["p"]
            assert rule.null_bar_event_ids == tuple(r["bar_ids"])
            assert rule.null_bar_windows == tuple(
                (eid, (START + timedelta(seconds=w * STRIDE_SECONDS)).isoformat())
                for eid, w in r["bar_windows"]
            )
        assert res.p_value == ref["p"]
        assert res.n_shifts_without_statistic == ref["n_weeks"] - len(ref["group"])

    def test_the_bar_moves_the_null_and_not_only_the_events_own_times(self) -> None:
        """The windows over the bar are read as unscored at every shift: the null computed with
        them differs from the null computed with only the events' own windows over the bar, which
        is what a bar read at the events' own times alone would give. Oracle: ``_reference``."""
        scores, events, over = self._setting()
        n_grid = self.N_DAYS * WINDOWS_PER_DAY
        own = set().union(*(_literal_windows(e, n_grid) for e in events)) | {
            _central_window_literal([e for e in events if e.event_id == eid], n_grid)
            for eid in {e.event_id for e in events}
        }
        at_own_times_only = _reference(scores, events, self.N_DAYS, frozenset(over & own))
        res = aggregate_enrichment(_field(scores, self.N_DAYS), events)
        for name, rule in (("full", res.full), ("central", res.central)):
            assert rule.statistic == pytest.approx(at_own_times_only[name]["t0"], rel=1e-12)
            assert not np.allclose(rule.null_statistics, at_own_times_only[name]["null"])

    def test_the_bar_changes_no_score(self) -> None:
        """The field's normal scores and de-seasonalised values are the field's without the
        column, bit for bit; only an event's sum reads the bar."""
        scores, _, over = self._setting()
        with_bar = _field(scores, self.N_DAYS)
        without = _field(scores.drop(columns="over_null_bar"), self.N_DAYS)
        assert without.over_null_bar is None and with_bar.over_null_bar is not None
        assert with_bar.values.tobytes() == without.values.tobytes()
        assert with_bar.normal_scores.tobytes() == without.normal_scores.tobytes()
        assert np.array_equal(with_bar.present, without.present)
        expected = np.zeros(self.N_DAYS * WINDOWS_PER_DAY, dtype=bool)
        expected[sorted(over)] = True
        assert np.array_equal(with_bar.over_null_bar, expected & with_bar.present)
        assert np.array_equal(with_bar.readable, with_bar.present & ~expected)

    def test_a_field_with_no_window_over_the_bar_reads_as_one_without_the_reading(self) -> None:
        """A column all false gives the result of a field built from scores with no column: the
        bar removes only what is over it."""
        scores, events, _ = self._setting()
        clean = _field(scores.assign(over_null_bar=False), self.N_DAYS)
        unread = _field(scores.drop(columns="over_null_bar"), self.N_DAYS)
        a, b = aggregate_enrichment(clean, events), aggregate_enrichment(unread, events)
        for x, y in ((a.full, b.full), (a.central, b.central)):
            assert x.statistic == y.statistic and x.event_ids == y.event_ids
            assert x.null_statistics.tobytes() == y.null_statistics.tobytes()
            assert x.null_bar_event_ids == y.null_bar_event_ids == ()
            assert x.null_bar_windows == y.null_bar_windows == ()
        assert a.p_value == b.p_value

    def test_an_event_whose_only_window_is_over_the_bar_has_none_scored(self) -> None:
        """``has_scored_event``, which tells a caller an arm it may skip, reads the bar as the
        aggregate does. Mirror: the same event with the column all false."""
        n_days = 3
        starts = pd.date_range(START, periods=n_days * WINDOWS_PER_DAY, freq="300s")
        scores = pd.DataFrame(
            {"window_start": starts, "score": np.random.default_rng(1).standard_normal(starts.size)}
        )
        event = [EventWindow(1, starts[300], starts[301])]  # its windows: positions 298 to 300
        over = set(_literal_windows(event[0], n_days * WINDOWS_PER_DAY))
        assert over == {298, 299, 300}
        assert not has_scored_event(_field(_with_bar(scores, over), n_days), event)
        assert has_scored_event(_field(_with_bar(scores, set()), n_days), event)
        with pytest.raises(ValueError):
            aggregate_enrichment(_field(_with_bar(scores, over), n_days), event)

    @pytest.mark.parametrize("column", [[0, 1, 0], [0.0, 1.0, 0.0], ["no", "yes", "no"]])
    def test_a_column_that_is_not_boolean_is_refused(self, column: list[Any]) -> None:
        """Mirror: the same values as booleans are read."""
        starts = pd.date_range(START, periods=3, freq="300s")
        scores = pd.DataFrame({"window_start": starts, "score": [0.1, 0.2, 0.3]})
        with pytest.raises(ValueError):
            _field(scores.assign(over_null_bar=column), 2)
        field = _field(scores.assign(over_null_bar=[False, True, False]), 2)
        assert field.over_null_bar is not None and field.over_null_bar[:3].tolist() == [
            False,
            True,
            False,
        ]


def _moving_sum_case(seed: int, *, n_days: int) -> tuple[float, float, float]:
    """One event over grid windows ``a..b`` on day 0, a random subset scored, every other window of
    the ``n_days`` field scored: the recorded ``event_sd``, ``||sum_S c_w||^2`` over the event's
    scored windows S, and the same over all of ``a..b`` (the event on fully scored windows)."""
    rng = np.random.default_rng(seed)
    a, b = 40, 40 + int(rng.integers(3, 30))
    scored_in = np.flatnonzero(rng.random(b - a + 1) < 0.6) + a
    if scored_in.size == 0:
        scored_in = np.array([a])
    n = n_days * WINDOWS_PER_DAY
    keep = np.ones(n, dtype=bool)
    keep[a : b + 1] = False
    keep[scored_in] = True
    # the central rule needs its window scored, or the aggregate refuses the event set
    mid = ((a + 2) * STRIDE_SECONDS + b * STRIDE_SECONDS + 1) // 2
    keep[round((mid - WINDOW_SECONDS / 2) / STRIDE_SECONDS)] = True
    scored_in = np.flatnonzero(keep[a : b + 1]) + a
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
    res = aggregate_enrichment(_field(scores, n_days), [event])
    per = WINDOW_SECONDS // STRIDE_SECONDS

    def norm2(windows: npt.NDArray[np.int64]) -> float:
        coef = np.zeros(n + per)
        for w in windows:
            coef[w : w + per] += 1.0 / math.sqrt(per)
        return float(coef @ coef)

    return float(res.full.event_sd[0]), norm2(scored_in), norm2(np.arange(a, b + 1))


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
        sd, want, _ = _moving_sum_case(seed, n_days=2)
        assert sd**2 == pytest.approx(want, rel=1e-13)

    @pytest.mark.parametrize("seed", range(6))
    def test_the_recorded_sd_is_the_event_s_own_time_s(self, seed: int) -> None:
        """The same identity on a 14-day field: two weeks, so the null holds a shift. Every window
        is scored but the event's own gaps, so at the shift the event lands on fully scored
        windows and its sd is another number (asserted). The recorded ``event_sd`` is the one
        ``z_e`` was divided by, at the events' own times (§6.6), not a shift's; on two days there is
        one week, no shift, and the two cannot differ (end mutation campaign, batch C,
        ``enrichment.py`` 1111)."""
        sd, want, every = _moving_sum_case(seed, n_days=14)
        assert want != pytest.approx(every, rel=1e-6)  # the shift's sd is another number
        assert sd**2 == pytest.approx(want, rel=1e-13)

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
    """Each rule's p is Phipson & Smyth's; the decision is their single-step min-p, ties counted."""

    def test_every_position_tying_gives_one(self) -> None:
        """A degenerate group where every position ties: ``>=`` gives 1, ``>`` would give 1/G."""
        np.testing.assert_array_equal(_group_p_values(np.full(100, 2.0)), np.ones(100))

    def test_quantised_ties_count(self) -> None:
        """Three of ten null values equal the observed and two exceed it: (1 + 5)/11."""
        t = np.array([1.0, 0.0, 1.0, 1.0, 1.0, 2.0, 3.0, -1.0, 0.5, 0.2, 0.1])
        assert _group_p_values(t)[0] == pytest.approx(6 / 11)

    def test_a_group_of_one_gives_one(self) -> None:
        """No shift in the null: the observed is its own only reference, p = 1/1."""
        assert _group_p_values(np.array([5.0]))[0] == 1.0

    def test_minp_counts_ties_against_the_calendar(self) -> None:
        """Oracle: hand-computed. p_full = (1/4, 1, 3/4, 1/2) and p_central = (1, 1/4, 3/4, 1/2), so
        m = (1/4, 1/4, 3/4, 1/2): the shift tying the calendar's 1/4 counts against it, p = 2/4. A
        strict count would give 1/4."""
        t_full = np.array([5.0, 1.0, 2.0, 3.0])
        t_central = np.array([0.0, 4.0, 1.0, 2.0])
        assert _minp_p_value(t_full, t_central) == 0.5

    def test_minp_is_never_above_bonferroni(self) -> None:
        """Property (Westfall & Young): the single-step min-p is at most twice the smaller rule's p,
        on random groups with ties, and reaches it on some."""
        rng = np.random.default_rng(31)
        reached = False
        for _ in range(300):
            g = int(rng.integers(5, 60))
            a, b = rng.integers(0, 8, g).astype(float), rng.standard_normal(g)
            p = _minp_p_value(a, b)
            bound = 2 * min(_group_p_values(a)[0], _group_p_values(b)[0])
            assert p <= bound + 1e-15
            reached |= p == pytest.approx(bound)
        assert reached

    def test_the_entry_point_uses_the_tie_rules(self) -> None:
        """Ties cannot be engineered through rank-based normal scores and a floating-point fit, so the
        binding is pinned on the source (testing_instructions §2.2a) rather than on an object."""
        import inspect

        from gcpsig.anomaly import enrichment

        source = inspect.getsource(enrichment.aggregate_enrichment)
        assert "_minp_p_value(" in source
        assert "_group_p_values(" in source


class TestTheCentralWindow:
    """§5.3's window, and the grid window centred on it."""

    def test_the_median_second_window_is_the_one_section_5_3_centres_on(self) -> None:
        """Oracle: production's ``centred_window_start`` (amendment 2026-10-08, seventh entry), on
        random events of one to six windows, overlapping or not: the selected window's midpoint is
        where §5.3 centres a 900-s T-window."""
        rng = np.random.default_rng(41)
        for _ in range(200):
            k = int(rng.integers(1, 7))
            starts = np.sort(rng.integers(0, 40 * 3600, k))
            lengths = rng.integers(60, 6 * 3600, k)
            windows = [
                EventWindow(
                    1,
                    _ts(START) + pd.Timedelta(seconds=int(a)),
                    _ts(START) + pd.Timedelta(seconds=int(a + n)),
                )
                for a, n in zip(starts, lengths, strict=True)
            ]
            chosen = median_second_window(windows[::-1])
            half = int((chosen.end - chosen.start).total_seconds()) // 2
            inclusive = [
                (w.start.to_pydatetime(), (w.end - pd.Timedelta(seconds=1)).to_pydatetime())
                for w in windows
            ]
            assert chosen.start + pd.Timedelta(seconds=half) == pd.Timestamp(
                centred_window_start(inclusive, WINDOW_SECONDS)
            ) + pd.Timedelta(seconds=WINDOW_SECONDS // 2)

    def test_a_hand_computed_case_is_not_the_first_window(self) -> None:
        """Oracle: hand-computed. 600 s, 7,200 s and 300 s hold 8,100 seconds; the 4,050th is in the
        second window."""
        t0 = _ts(START) + pd.Timedelta(days=3)
        windows = [
            EventWindow(1, t0 + pd.Timedelta(seconds=a), t0 + pd.Timedelta(seconds=b))
            for a, b in ((0, 600), (3_600, 10_800), (20_000, 20_300))
        ]
        assert median_second_window(windows) is windows[1]

    def test_an_event_needs_a_window(self) -> None:
        with pytest.raises(ValueError):
            median_second_window([])

    @pytest.mark.parametrize(
        ("start_s", "end_s", "expected"),
        [(0, 1_200, 0), (300, 1_500, 2), (0, 900, 0), (600, 1_800, 2)],
        ids=["tie_to_0", "tie_to_2", "exact_0", "exact_2"],
    )
    def test_the_nearest_centred_window_and_its_tie_rule(
        self, start_s: int, end_s: int, expected: int
    ) -> None:
        """Oracle: hand-computed. Window w is centred at 300 w + 450 s. A midpoint of 600 s or
        900 s is equidistant from two centres and goes to the even position; 450 s and 1,200 s are
        centres."""
        window = EventWindow(
            1,
            _ts(START) + pd.Timedelta(seconds=start_s),
            _ts(START) + pd.Timedelta(seconds=end_s),
        )
        assert central_grid_position(window, _ts(START), 10 * WINDOWS_PER_DAY) == expected

    def test_the_position_is_clipped_to_the_grid(self) -> None:
        """A window past the span's end centres on its last position, one before it on the first."""
        late = _event(1, START + timedelta(days=3, hours=1), 2)
        early = _event(2, START - timedelta(hours=5), 2)
        n_grid = 2 * WINDOWS_PER_DAY
        assert central_grid_position(late, _ts(START), n_grid) == n_grid - 1
        assert central_grid_position(early, _ts(START), n_grid) == 0


def _pattern_field(n_days: int, value: Callable[[np.ndarray, np.ndarray], np.ndarray]) -> Any:
    """A field scored everywhere whose values are ``value(day_of_span, slot_of_day)``."""
    n = n_days * WINDOWS_PER_DAY
    w = np.arange(n)
    values = value(w // WINDOWS_PER_DAY, w % WINDOWS_PER_DAY).astype(float)
    present = np.ones(n, dtype=bool)
    return AggregateScoreField(
        start=_ts(START),
        n_days=n_days,
        normal_scores=values.copy(),
        values=values,
        present=present,
        n_windows_scored=n,
        _prefix_values=np.concatenate([[0.0], np.cumsum(values)]),
        _prefix_present=np.concatenate([[0], np.cumsum(present, dtype=np.int64)]),
        _prefix_pairs=tuple(
            np.concatenate([[0], np.cumsum(present & np.roll(present, -lag), dtype=np.int64)])
            for lag in range(1, len(WINDOW_LAG_CORRELATIONS) + 1)
        ),
    )


class TestTheWeekShiftNull:
    """Whole-week shifts keep every event's weekday and time of day."""

    _EVENTS: tuple[EventWindow, ...] = (
        _event(1, START + timedelta(days=9, hours=7), 5),
        _event(2, START + timedelta(days=60, hours=20), 0.5),
        _event(2, START + timedelta(days=61, hours=3), 3),
        _event(3, START + timedelta(days=150, hours=11, minutes=10), 26),
    )

    def test_a_weekday_and_time_of_day_pattern_is_the_same_at_every_shift(self) -> None:
        """Oracle: exact invariance. On 406 days, 58 weeks with no padding, a field that depends on
        weekday and time of day alone presents every shifted calendar with the same values. Equal
        to rounding only — prefix sums taken at different offsets round differently — so the p,
        which ULPs reorder, is not asserted."""
        rng = np.random.default_rng(51)
        table = rng.standard_normal((7, WINDOWS_PER_DAY))
        field = _pattern_field(406, lambda d, s: table[(START.weekday() + d) % 7, s])
        res = aggregate_enrichment(field, self._EVENTS)
        assert res.n_shifts == 57
        for rule in (res.full, res.central):
            assert np.max(np.abs(rule.null_statistics - rule.statistic)) <= 1e-9

    def test_a_pattern_that_is_not_weekly_is_not(self) -> None:
        """The mirror: a six-day pattern moves under whole-week shifts, so the invariance above is
        the null's doing, not a statistic that ignores the field."""
        rng = np.random.default_rng(52)
        table = rng.standard_normal((6, WINDOWS_PER_DAY))
        field = _pattern_field(406, lambda d, s: table[d % 6, s])
        res = aggregate_enrichment(field, self._EVENTS)
        for rule in (res.full, res.central):
            assert np.max(np.abs(rule.null_statistics - rule.statistic)) > 1e-3

    def test_the_shift_is_a_week(self) -> None:
        """Appendix A's "Phase-4 null"."""
        assert SHIFT_DAYS == 7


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
        """700 days, 100 weeks: the planted event tops both rules over 99 shifts, so p = 1/100 =
        0.01 exactly, and the criterion is strict (§6.6: p < 0.01)."""
        res = self._planted(700)
        assert res.full.statistic > res.full.null_statistics.max()
        assert res.central.statistic > res.central.null_statistics.max()
        assert res.p_value == 0.01
        assert res.significant is False

    def test_p_below_the_threshold_is_significant(self) -> None:
        """Mirror: 707 days, 101 weeks, gives p = 1/101 < 0.01."""
        res = self._planted(707)
        assert res.p_value == pytest.approx(1 / 101)
        assert res.significant is True

    def test_shifts_that_empty_every_event_leave_the_null(self) -> None:
        """Scored windows in one week only: both shifts move the single event off them, so no shift
        has a statistic, both are counted, and p = 1/1."""
        n_days, rng = 21, np.random.default_rng(12)
        week = (7 * WINDOWS_PER_DAY, 14 * WINDOWS_PER_DAY)
        scores = _scores(n_days, rng, gaps=[(0, week[0]), (week[1], n_days * WINDOWS_PER_DAY)])
        res = aggregate_enrichment(
            _field(scores, n_days), [_event(1, START + timedelta(days=9, hours=4), 1)]
        )
        assert (res.n_shifts, res.n_shifts_without_statistic) == (2, 2)
        assert res.full.null_statistics.size == res.central.null_statistics.size == 0
        assert res.p_value == 1.0

    def test_a_shift_where_only_the_central_rule_is_empty_leaves_the_null(self) -> None:
        """One 12-hour event centred at 14:00 on day 2, and a gap at 13:00-15:00 on day 9: one week
        on, the central window is unscored while the rest of the run is not. That shift has no
        central statistic, so it leaves the null for both rules; the other shift stays."""
        n_days, rng = 21, np.random.default_rng(14)
        gap_lo = 9 * WINDOWS_PER_DAY + 13 * 3600 // STRIDE_SECONDS
        scores = _scores(n_days, rng, gaps=[(gap_lo, gap_lo + 2 * 3600 // STRIDE_SECONDS)])
        res = aggregate_enrichment(
            _field(scores, n_days), [_event(1, START + timedelta(days=2, hours=8), 12)]
        )
        assert (res.n_shifts, res.n_shifts_without_statistic) == (2, 1)
        assert res.full.null_statistics.size == res.central.null_statistics.size == 1

    def _lifted(self, which: str, lift: float) -> AggregateEnrichment:
        """Twelve six-hour events on 1,414 days (202 weeks); ``which`` windows lifted by ``lift``."""
        n_days, rng = 1_414, np.random.default_rng(13)
        base = _scores(n_days, rng, present_fraction=0.9)
        events = [
            _event(i, START + timedelta(days=int(d), hours=int(h)), 6)
            for i, (d, h) in enumerate(
                zip(rng.integers(1, 1_400, 12), rng.integers(0, 18, 12), strict=True), start=1
            )
        ]
        field_pos = np.array(
            [(ws.value - pd.Timestamp(START).value) // STRIDE_NS for ws in base["window_start"]]
        )
        inside = np.zeros(len(base), dtype=bool)
        for e in events:
            if which == "run":
                lo = (e.start.value - pd.Timestamp(START).value - WINDOW_NS) // STRIDE_NS + 1
                hi = (e.end.value - pd.Timestamp(START).value - 1) // STRIDE_NS
                inside |= (field_pos >= lo) & (field_pos <= hi)
            else:
                inside |= field_pos == central_grid_position(
                    e, _ts(START), n_days * WINDOWS_PER_DAY
                )
        s = base.copy()
        s.loc[inside, "score"] += lift
        return aggregate_enrichment(_field(s, n_days), events)

    def test_detects_a_spread_effect(self) -> None:
        """Purpose (§4): a modest elevation of every event window is detected, and the same fixture
        without it is not. 202 weeks, so p < 0.01 is reachable by a calendar that tops one rule (the
        min-p counts the other rule's top shift against it). Perturbed: an intermediate lift gives
        an intermediate p, so the fixture is saturated at neither end."""
        p = {lift: self._lifted("run", lift).p_value for lift in (0.0, 0.05, 0.4)}
        assert p[0.4] < AGGREGATE_P_THRESHOLD <= p[0.0]
        assert p[0.4] < p[0.05] < p[0.0]

    def test_detects_a_concentrated_effect_the_full_rule_dilutes(self) -> None:
        """Purpose: the reason for the central rule. A lift of one window per event, at §5.3's
        centre, is detected by the combined test while the full rule, averaging it over about 74
        windows an event, misses it."""
        res = self._lifted("central", 4.0)
        null = self._lifted("central", 0.0)
        assert res.central.p_value < AGGREGATE_P_THRESHOLD
        assert res.p_value < AGGREGATE_P_THRESHOLD <= null.p_value
        assert res.full.p_value >= AGGREGATE_P_THRESHOLD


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


class TestReadOnce:
    """§4.2's read-once rule on Phase 4's events (the owner's decision of 2026-12-09, item 2 (a)).

    Oracle: the rule as the event plan already applies it to Phases 3 and 5
    (:func:`gcpsig.eventset.plan.plan_event_windows`, its ``read_once``), on the same synthetic
    registry, and §4.2's text for what is kept: the first event in registry order.
    """

    @staticmethod
    def _registry() -> Any:
        from gcpsig.acquisition.registry import EventRecord, EventRegistry

        def at(day: int, hour: int, minute: int = 0, second: int = 0) -> datetime:
            return datetime(2004, 3, day, hour, minute, second, tzinfo=UTC)

        def record(eid: int, windows: tuple[tuple[datetime, datetime], ...], rejected: bool) -> Any:
            return EventRecord(
                id=eid,
                asterisk=False,
                description=f"e{eid}",
                windows=windows,
                resolution="1-sec",
                recipe="Stouffer Z Meanshift",
                statistic="Chisquare 600 df weight",
                include_status="rejected" if rejected else "accepted",
                include_note=None,
                include_hedged=False,
                is_excluded=rejected,
            )

        two = ((at(2, 10), at(2, 10, 59, 59)), (at(2, 14), at(2, 14, 29, 59)))
        return EventRegistry(
            events=(
                record(40, two, False),
                # The same two windows, held in the other order: still the same registration.
                record(41, (two[1], two[0]), True),
                record(42, two, True),
                # One of the two windows only: a partial overlap, kept.
                record(43, two[:1], True),
                # The same start, one second longer: not identical, kept.
                record(44, ((at(2, 10), at(2, 11)), two[1]), True),
                record(45, ((at(3, 9), at(3, 9, 59, 59)),), False),
                record(46, ((at(3, 9), at(3, 9, 59, 59)),), False),
            )
        )

    def test_the_second_of_identical_registrations_is_read_through_the_first(self) -> None:
        from gcpsig.anomaly.enrichment import ReadOnceEvent, from_event_registry

        windows = from_event_registry(self._registry(), include_excluded=True)
        kept, read_once = read_identical_windows_once(windows)
        assert read_once == (
            ReadOnceEvent(event_id=41, read_by=40),
            ReadOnceEvent(event_id=42, read_by=40),
            ReadOnceEvent(event_id=46, read_by=45),
        )
        assert sorted({w.event_id for w in kept}) == [40, 43, 44, 45]
        # Each kept event keeps every window it registers, in the order given.
        assert kept == tuple(w for w in windows if w.event_id in {40, 43, 44, 45})

    def test_it_reads_once_what_the_event_plan_reads_once(self) -> None:
        """The plan Phases 3 and 5 read applies the rule to the same registry (oracle)."""
        from gcpsig.anomaly.enrichment import from_event_registry
        from gcpsig.eventset.plan import plan_event_windows

        registry = self._registry()
        _, read_once = read_identical_windows_once(
            from_event_registry(registry, include_excluded=True)
        )
        plan = plan_event_windows(registry)
        assert [(r.event_id, r.read_by) for r in read_once] == [
            (r.event_id, r.read_by) for r in plan.read_once
        ]

    def test_registry_order_decides_not_the_order_given(self) -> None:
        """The rejected events follow the accepted in arm (iii)'s list; the lower id still keeps."""
        from gcpsig.anomaly.enrichment import ReadOnceEvent

        a = _event(7, datetime(2005, 5, 5, 5, tzinfo=UTC), 2)
        b = EventWindow(3, a.start, a.end)
        kept, read_once = read_identical_windows_once([a, b])
        assert read_once == (ReadOnceEvent(event_id=7, read_by=3),)
        assert kept == (b,)

    def test_a_set_with_no_identical_registration_is_returned_whole(self) -> None:
        ev = [
            _event(1, datetime(2005, 5, 5, 5, tzinfo=UTC), 2),
            _event(2, datetime(2005, 5, 5, 6, tzinfo=UTC), 2),
        ]
        assert read_identical_windows_once(ev) == (tuple(ev), ())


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
        assert (
            aggregate_enrichment(field, [_event(1, START + timedelta(days=1), 1)]).full.n_events
            == 1
        )


class TestStoredRanks:
    """A field stored as its ranks is rebuilt bit for bit (the §6.8.5 kNN fields, amendment
    2026-10-10, second entry)."""

    def _gapped(self) -> tuple[pd.DataFrame, int]:
        n_days, rng = 30, np.random.default_rng(61)
        scores = _scores(n_days, rng, present_fraction=0.8, gaps=[(3_000, 3_400)])
        scores.loc[[5, 70, 900], "score"] = np.inf  # saturated windows: the ties the ranking breaks
        return scores, n_days

    def test_the_rebuilt_field_is_the_built_field(self) -> None:
        """Oracle: the field ``build_aggregate_score_field`` built, compared exactly — the values,
        the normal scores (absent windows NaN), the mask — and the §6.6 test read on both."""
        scores, n_days = self._gapped()
        built = _field(scores, n_days)
        ranks = aggregate_field_ranks(built)
        rebuilt = aggregate_field_from_ranks(
            ranks, start_date=START, end_date=START + timedelta(days=n_days)
        )
        assert ranks.dtype == np.int32
        np.testing.assert_array_equal(rebuilt.values, built.values)
        np.testing.assert_array_equal(rebuilt.normal_scores, built.normal_scores)
        np.testing.assert_array_equal(rebuilt.present, built.present)
        assert rebuilt.n_windows_scored == built.n_windows_scored
        events = [_event(i, START + timedelta(days=3 * i, hours=i), 2) for i in range(1, 9)]
        a, b = aggregate_enrichment(built, events), aggregate_enrichment(rebuilt, events)
        assert (a.p_value, a.full.statistic, a.central.statistic) == (
            b.p_value,
            b.full.statistic,
            b.central.statistic,
        )

    def test_the_ranks_are_the_rankings(self) -> None:
        """Oracle: ``run_rank``'s own ranks, placed at each window's grid position; 0 where the scan
        scored nothing."""
        scores, n_days = self._gapped()
        ranks = aggregate_field_ranks(_field(scores, n_days))
        ranked = run_rank(scores)
        starts_ns = pd.DatetimeIndex(ranked["window_start"]).tz_convert(None).as_unit("ns")
        pos = (starts_ns.to_numpy().astype(np.int64) - pd.Timestamp(START).value) // STRIDE_NS
        expected = np.zeros(n_days * WINDOWS_PER_DAY, dtype=np.int64)
        expected[pos] = ranked["rank"].to_numpy()
        np.testing.assert_array_equal(ranks, expected)

    @pytest.mark.parametrize("damage", ["short", "repeated_rank", "gap_in_ranks"])
    def test_ranks_that_cannot_be_a_field_are_refused(self, damage: str) -> None:
        scores, n_days = self._gapped()
        ranks = aggregate_field_ranks(_field(scores, n_days)).copy()
        if damage == "short":
            ranks = ranks[:-1]
        elif damage == "repeated_rank":
            ranks[np.flatnonzero(ranks == 2)] = 1
        else:
            ranks[ranks == ranks.max()] = ranks.max() + 1
        with pytest.raises(ValueError):
            aggregate_field_from_ranks(
                ranks, start_date=START, end_date=START + timedelta(days=n_days)
            )

    def test_well_formed_ranks_are_accepted(self) -> None:
        """The mirror of the guards above."""
        scores, n_days = self._gapped()
        ranks = aggregate_field_ranks(_field(scores, n_days))
        field = aggregate_field_from_ranks(
            ranks, start_date=START, end_date=START + timedelta(days=n_days)
        )
        assert field.n_windows_scored == int((ranks > 0).sum())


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

    def test_an_unscored_central_window_refuses_the_set(self) -> None:
        """Both rules must be defined at the events' own times: an event whose run is scored but
        whose central window is not is refused, and ``has_scored_event`` says so first."""
        event = _event(1, START + timedelta(days=1, hours=8), 12)  # centred at 14:00
        centre = central_grid_position(event, _ts(START), 4 * WINDOWS_PER_DAY)
        field = _field(_scores(4, np.random.default_rng(9), gaps=[(centre, centre + 1)]), 4)
        assert has_scored_event(field, [event]) is False
        with pytest.raises(ValueError):
            aggregate_enrichment(field, [event])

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
