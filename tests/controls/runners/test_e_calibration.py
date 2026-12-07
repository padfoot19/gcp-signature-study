"""§9.5's harness (:mod:`gcpsig.controls.runners.e_calibration`): the synthetic archive and the rules.

Oracles, named before each assertion:

- **the coverage's construction (the owner's fork (a)):** an egg reports exactly the seconds its
  egg-host period is open in a year that keeps it; written by hand for a few periods and read back
  through the index the matcher reads and the rosters the cut reads;
- **random access by counter:** a second's trial does not depend on the window that reads it, so
  two overlapping windows agree on their shared seconds, cell for cell;
- **Binomial(200, ½):** the clean marginal's mean 100 and variance 50, within five standard errors
  of a large draw, and only integers in 0 … 200;
- **the plant's formula (fork (b)):** a planted trial is ``100 + √s(t)·(x − 100)`` of the clean
  trial at the same cell, with ``s`` computed here from the span's ends; at ``a = 0`` the archives
  are equal; the plant moves no valid cell;
- **hand-computed P(adopt) tables** for the selection and its tie (fork (d): exact equality);
- **a hand-traced bisection** for the sizing rule;
- **production's p** for the sizing on the sum engine (Q12): on the same record, archive, c, B and
  seed, ``run_test_a_on_features``'s p, at four small geometries from the merge floor up; and a
  spy's view of the B and seed each engine is given;
- **the record contract:** a record without its seed, commit or a piece's timing is refused.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from gcpsig.alternatives.egghosts import Period
from gcpsig.controls import era_freeze as ef
from gcpsig.controls.runners import e_calibration as ec
from gcpsig.eventset.index import DAY_SECONDS
from gcpsig.eventset.matching import MatchedWindow
from gcpsig.eventset.plan import PlannedWindow

FIRST, LAST = date(2001, 1, 1), date(2001, 1, 10)


def _period(egg: int, start: datetime | None, stop: datetime | None) -> Period:
    return Period(
        egg_id=egg,
        family="Orion",
        valid_from=start,
        valid_to=stop,
        latitude=None,
        longitude=None,
        row=egg,
        basis="keyword",
    )


def _ts(day: int, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(2001, 1, day, hour, minute, tzinfo=UTC)


PERIODS = [
    _period(1, None, None),
    _period(2, _ts(3, 12), None),  # starts at noon on 3 January
    _period(3, None, _ts(6)),  # ends at the start of 6 January
    _period(4, None, None),  # not kept
    _period(100, None, None),  # unsynchronised: dropped
]
KEPT = {2001: [1, 2, 3, 100]}


def _coverage() -> ec.Coverage:
    return ec.coverage_of(PERIODS, KEPT, first_day=FIRST, last_day=LAST)


class TestCoverage:
    def test_each_egg_reports_its_open_seconds_in_a_kept_year(self) -> None:
        cov = _coverage()
        span_end = int(datetime(2001, 1, 11, tzinfo=UTC).timestamp())
        start = int(datetime(2001, 1, 1, tzinfo=UTC).timestamp())
        assert dict(cov.intervals) == {
            1: ((start, span_end),),
            2: ((int(_ts(3, 12).timestamp()), span_end),),
            3: ((start, int(_ts(6).timestamp())),),
        }

    def test_a_year_that_does_not_keep_an_egg_drops_it(self) -> None:
        cov = ec.coverage_of(
            [_period(1, None, None)],
            {2000: [1], 2001: []},
            first_day=date(2000, 12, 30),
            last_day=date(2001, 1, 2),
        )
        assert cov.intervals[1] == (
            (
                int(datetime(2000, 12, 30, tzinfo=UTC).timestamp()),
                int(datetime(2001, 1, 1, tzinfo=UTC).timestamp()),
            ),
        )
        rosters = cov.day_rosters()
        assert rosters == (frozenset({1}), frozenset({1}), frozenset(), frozenset())

    def test_the_rosters_are_each_day_s_reporting_eggs(self) -> None:
        rosters = _coverage().day_rosters()
        assert rosters[0] == frozenset({1, 3})  # 1 January
        assert rosters[2] == frozenset({1, 2, 3})  # 3 January: egg 2 from noon
        assert rosters[5] == frozenset({1, 2})  # 6 January: egg 3 has ended
        assert len(rosters) == (LAST - FIRST).days + 1

    def test_the_index_holds_exactly_the_open_seconds(self) -> None:
        index = _coverage().index()
        cells = index.days[date(2001, 1, 3)]
        assert cells.egg_ids == (1, 2, 3)
        valid = cells.valid(0, DAY_SECONDS)
        assert valid[0].all() and valid[2].all()
        assert not valid[1, : 12 * 3600].any() and valid[1, 12 * 3600 :].all()
        straddle = index.window(_ts(3, 11, 50), 1200)
        assert straddle.active_egg_ids == (1, 2, 3)
        assert straddle.valid_cells == 1200 * 2 + 600

    def test_it_reads_back_from_its_record(self) -> None:
        cov = _coverage()
        assert ec.Coverage.from_record(cov.as_record()) == cov


class TestTrials:
    def test_a_second_reads_the_same_trial_from_any_window(self) -> None:
        archive = ec.TrialArchive(_coverage().index(), (11, 12))
        a = archive.window(_ts(3, 11, 55), 900)
        b = archive.window(_ts(3, 11, 55) + timedelta(seconds=301), 900)
        assert a.egg_ids == b.egg_ids == (1, 2, 3)
        assert np.array_equal(a.trial_sums[301:], b.trial_sums[:-301], equal_nan=True)
        assert np.array_equal(a.valid_mask[301:], b.valid_mask[:-301])

    def test_another_key_draws_other_trials(self) -> None:
        index = _coverage().index()
        a = ec.TrialArchive(index, (11, 12)).values(1, 10**9, 50)
        b = ec.TrialArchive(index, (11, 13)).values(1, 10**9, 50)
        c = ec.TrialArchive(index, (11, 12)).values(2, 10**9, 50)
        assert not np.array_equal(a, b) and not np.array_equal(a, c)

    def test_the_clean_marginal_is_binomial_200_one_half(self) -> None:
        x = ec.TrialArchive(_coverage().index(), (5, 6)).values(1, 10**9, 200_000)
        assert np.array_equal(x, np.round(x)) and x.min() >= 0 and x.max() <= 200
        n = x.size
        assert abs(x.mean() - 100) < 5 * np.sqrt(50 / n)
        # var of the sample variance of a near-normal: 2σ⁴/n
        assert abs(x.var() - 50) < 5 * np.sqrt(2 * 50**2 / n)

    def test_the_plant_scales_the_deviation_by_the_drift(self) -> None:
        index = _coverage().index()
        clean = ec.TrialArchive(index, (7, 8))
        planted = ec.TrialArchive(index, (7, 8), magnitude=1.5)
        start = _ts(5, 6)
        wc, wp = clean.window(start, 900), planted.window(start, 900)
        assert wc.egg_ids == wp.egg_ids and np.array_equal(wc.valid_mask, wp.valid_mask)
        t = np.arange(int(start.timestamp()), int(start.timestamp()) + 900)
        t0 = datetime(2000, 1, 1, tzinfo=UTC).timestamp()
        t1 = datetime(2016, 1, 1, tzinfo=UTC).timestamp()
        s = 1 + 1.5 * (t - t0) / (t1 - t0)
        expect = 100 + np.sqrt(s)[:, None] * (wc.trial_sums.astype(np.float64) - 100)
        assert np.allclose(wp.trial_sums, expect, atol=1e-4, equal_nan=True)
        assert not np.allclose(wp.trial_sums, wc.trial_sums, equal_nan=True)

    def test_no_plant_is_the_clean_archive(self) -> None:
        index = _coverage().index()
        a = ec.TrialArchive(index, (7, 8)).window(_ts(4), 900)
        b = ec.TrialArchive(index, (7, 8), magnitude=0.0).window(_ts(4), 900)
        assert np.array_equal(a.trial_sums, b.trial_sums, equal_nan=True)

    def test_a_negative_plant_is_refused(self) -> None:
        with pytest.raises(ValueError):
            ec.TrialArchive(_coverage().index(), (1, 2), magnitude=-0.5)

    def test_the_drift_is_one_at_the_main_set_s_start_and_one_plus_a_at_its_end(self) -> None:
        ends = np.array(
            [
                int(datetime(2000, 1, 1, tzinfo=UTC).timestamp()),
                int(datetime(2016, 1, 1, tzinfo=UTC).timestamp()),
            ]
        )
        assert np.allclose(ec.drift_scale(ends, 2.0), [1.0, 3.0])


class TestSeeds:
    def test_trial_keys_ignore_e_and_differ_by_set_and_redraw(self) -> None:
        keys = {ec.trial_key(1, g, d) for g in range(3) for d in range(4)}
        assert len(keys) == 12
        assert ec.trial_key(1, 0, 0) == ec.trial_key(1, 0, 0)

    def test_placement_streams_differ_by_e_set_group_and_replicate(self) -> None:
        draws = {
            ec.placement_rng(1, n, g, pos, r).integers(2**62)
            for n in (2, 3)
            for g in (0, 1)
            for pos in ((0, 0), (0, 1), (1, 1))
            for r in (0, 1)
        }
        assert len(draws) == 24


class TestSelection:
    def test_the_largest_difference_is_selected(self) -> None:
        table = {
            1: {"planted": (40, 100), "clean": (10, 100)},  # 0.30
            2: {"planted": (70, 100), "clean": (20, 100)},  # 0.50
            3: {"planted": (80, 100), "clean": (35, 100)},  # 0.45
        }
        chosen = ec.select_epoch_count(table)
        assert chosen.selected == 2 and chosen.tied == (2,)
        assert chosen.differences[3] == Fraction(45, 100)

    def test_an_exact_tie_goes_to_the_smaller_e(self) -> None:
        table = {
            4: {"planted": (60, 100), "clean": (10, 100)},  # 1/2
            7: {"planted": (120, 200), "clean": (20, 200)},  # 1/2 exactly
            9: {"planted": (55, 100), "clean": (10, 100)},  # 0.45
        }
        chosen = ec.select_epoch_count(table)
        assert chosen.selected == 4 and chosen.tied == (4, 7)

    def test_a_difference_short_of_the_maximum_by_one_part_in_a_million_is_no_tie(self) -> None:
        table = {
            2: {"planted": (500_000, 1_000_000), "clean": (0, 1_000_000)},
            5: {"planted": (500_001, 1_000_000), "clean": (0, 1_000_000)},
        }
        chosen = ec.select_epoch_count(table)
        assert chosen.selected == 5 and chosen.tied == (5,)

    @pytest.mark.parametrize(
        ("table", "selected", "tied"),
        [
            # Every difference zero: the maximum is 0, and none is selected.
            (
                {1: {"planted": (1, 4), "clean": (1, 4)}, 2: {"planted": (0, 4), "clean": (0, 4)}},
                None,
                (1, 2),
            ),
            # Every difference below zero: the maximum is -1/4, and none is selected.
            (
                {3: {"planted": (0, 4), "clean": (1, 4)}, 5: {"planted": (1, 4), "clean": (3, 4)}},
                None,
                (3,),
            ),
            # The smallest positive difference quarters allow, 1/4, is selected.
            (
                {1: {"planted": (1, 4), "clean": (1, 4)}, 6: {"planted": (2, 4), "clean": (1, 4)}},
                6,
                (6,),
            ),
        ],
        ids=["all-zero", "all-negative", "a-quarter"],
    )
    def test_no_e_is_selected_where_the_largest_difference_is_zero_or_below(
        self,
        table: dict[int, dict[str, tuple[int, int]]],
        selected: int | None,
        tied: tuple[int, ...],
    ) -> None:
        """§9.5 (amendment 2026-12-07, third entry): "If the largest difference is zero or below
        [...] no E is selected". The E's at the maximum are still recorded."""
        chosen = ec.select_epoch_count(table)
        assert (chosen.selected, chosen.tied) == (selected, tied)

    @pytest.mark.parametrize(
        "table",
        [
            {},
            {11: {"planted": (1, 2), "clean": (0, 2)}},
            {3: {"planted": (1, 2)}},
            {3: {"planted": (3, 2), "clean": (0, 2)}},
            {3: {"planted": (1, 0), "clean": (0, 2)}},
        ],
    )
    def test_a_table_it_cannot_read_is_refused(
        self, table: dict[int, dict[str, tuple[int, int]]]
    ) -> None:
        with pytest.raises(ValueError):
            ec.select_epoch_count(table)


class TestSizing:
    def test_it_reads_the_top_of_the_bracket_first(self) -> None:
        state = ec.sizing_state({}, a_max=4.0, steps=3)
        assert state.next_magnitude == 4.0 and state.sized is None and state.reachable is None

    def test_a_top_below_the_target_is_unreachable(self) -> None:
        state = ec.sizing_state({4.0: (9, 100)}, a_max=4.0, steps=3)
        assert state.reachable is False and state.next_magnitude is None and state.sized is None

    def test_the_bisection_by_hand(self) -> None:
        # 4 hits (0.2); 2 misses (0.09) so lo = 2; 3 hits (exactly 0.10) so hi = 3.
        rates = {4.0: (20, 100), 2.0: (9, 100), 3.0: (10, 100)}
        assert ec.sizing_state({4.0: (20, 100)}, a_max=4.0, steps=3).next_magnitude == 2.0
        assert (
            ec.sizing_state({4.0: (20, 100), 2.0: (9, 100)}, a_max=4.0, steps=3).next_magnitude
            == 3.0
        )
        done = ec.sizing_state(rates, a_max=4.0, steps=3)
        assert done.sized == 3.0 and done.reachable is True and done.next_magnitude is None
        assert done.path == ((4.0, 20, 100), (2.0, 9, 100), (3.0, 10, 100))

    def test_the_type_i_count_is_of_p_below_five_percent(self) -> None:
        assert ec.type_i_count([0.01, 0.0499, 0.05, 0.5]) == (2, 4)

    @pytest.mark.parametrize("kw", [{"a_max": 0.0, "steps": 2}, {"a_max": 4.0, "steps": 0}])
    def test_a_bracket_it_cannot_bisect_is_refused(self, kw: dict[str, float]) -> None:
        with pytest.raises(ValueError):
            ec.sizing_state({}, a_max=float(kw["a_max"]), steps=int(kw["steps"]))

    @pytest.mark.parametrize("engine", ec.SIZING_ENGINES)
    def test_a_sizing_p_below_the_b_floor_without_a_reason_is_refused_before_its_features(
        self, monkeypatch: pytest.MonkeyPatch, engine: str
    ) -> None:
        """The B floor at sizing_p's entry (the floor-wiring audit's guard for this module), on
        either engine: refused before any window is built; the mirror, with a reason, reaches the
        features."""
        from gcpsig.mmd.permutation import ProtocolViolationError

        built: list[int] = []

        def features(*_a: object, **_k: object) -> object:
            built.append(1)
            raise RuntimeError("reached the features")

        monkeypatch.setattr(ef, "epoch_replicate", features)
        kw: dict[str, Any] = {
            "source": None,
            "c_phi": 0.5,
            "n_permutations": 99,
            "seed": 1,
            "engine": engine,
        }
        with pytest.raises(ProtocolViolationError):
            ec.sizing_p({}, **kw)
        assert built == []
        with pytest.raises(RuntimeError):
            ec.sizing_p({}, **kw, exploratory_reason="the mirror")
        assert built == [1]


#: The headline depth's feature dimension at four channels: 4 + 4² + … + 4⁵.
_D5 = 1364
_REASON = "a unit test of the sizing's engines, below the B floor"


def _sizing_fixture(
    n_events: int, per_event: int, seed: int
) -> tuple[dict[str, Any], ec.TrialArchive]:
    """A sizing replicate on the ten-day coverage: ``n_events`` T = 900 s windows, each with
    ``per_event`` baselines, at seeded whole-second starts, read in a planted archive (a = 1).
    Built as :func:`ec.sizing_record` holds a match, so ``sizing_p`` reads it as the driver's."""
    from gcpsig.eventset.matching import MatchedWindow
    from gcpsig.eventset.plan import PlannedWindow

    rng = np.random.default_rng(seed)
    lo = int(datetime(2001, 1, 1, tzinfo=UTC).timestamp())
    hi = int(datetime(2001, 1, 11, tzinfo=UTC).timestamp()) - 900

    def when() -> datetime:
        return datetime.fromtimestamp(int(rng.integers(lo, hi)), UTC)

    planned, matched = [], []
    for k in range(n_events):
        start = when()
        baselines = tuple(sorted(when() for _ in range(per_event)))
        planned.append(
            PlannedWindow(
                event_id=k,
                duration_seconds=900,
                t_start=start,
                sample_set="main",
                sub_duration=False,
                include_rejected=False,
            )
        )
        matched.append(
            MatchedWindow(
                window_start=start,
                duration_seconds=900,
                tau=3,
                baselines=baselines,
                pool_size=per_event,
                pool_size_without_coverage=per_event,
                pool_size_without_share=per_event,
            )
        )
    archive = ec.TrialArchive(_coverage().index(), (seed, 1), magnitude=1.0)
    return ec.sizing_record(0, planned, matched), archive


class TestTheSizingEngines:
    """§9.5's sizing on its two engines (the owner's decision of 2026-12-06, Q12): the real run's on
    the era check's sum engine, the pilot's on production's.

    Oracles: **production's p** (``run_test_a_on_features``, three Grams rebuilt a draw) on the same
    record, archive, c, B and seed, which the sum engine must give draw for draw
    (``docs/optimization_ledger.md`` row 26); and **the engine's arguments**, seen by a spy: the
    sizing's B and permutation seed, as given, and the φ-weighted features at the headline depth.
    """

    @pytest.mark.parametrize(
        ("n_events", "per_event", "c_phi"),
        [(2, 4, 0.5), (2, 10, 3.0), (3, 10, 1.0), (8, 10, 0.5)],
        ids=["2+8 (the merge floor)", "2+20", "3+30", "8+80"],
    )
    def test_the_sum_engine_s_p_is_production_s_on_the_same_draws(
        self, n_events: int, per_event: int, c_phi: float
    ) -> None:
        """Three seeds a geometry, B = 999. The fixture can tell a wrong B or seed apart: the p
        differs between the seeds (asserted), so an engine fed another stream would show. At 2 + 20
        the sum form without its guard band moved all three p when this was written (0.764 →
        0.76, 0.115 → 0.11, 0.941 → 0.938), so there the band is what keeps them production's."""
        ps = []
        for seed in (11, 12, 13):
            record, archive = _sizing_fixture(n_events, per_event, seed)
            kw: dict[str, Any] = {
                "source": archive.window,
                "c_phi": c_phi,
                "n_permutations": 999,
                "seed": 1_000 + seed,
                "exploratory_reason": _REASON,
            }
            p_sum, pieces = ec.sizing_p(record, engine=ec.SIZING_ENGINE_SUM, **kw)
            p_production, _ = ec.sizing_p(record, engine=ec.SIZING_ENGINE_PRODUCTION, **kw)
            assert p_sum == p_production, (n_events, per_event, seed)
            assert set(pieces) == {"features", "test_a"}
            ps.append(p_sum)
        assert len(set(ps)) > 1

    def test_the_sum_engine_reads_the_sizing_s_b_and_seed_and_never_production_s(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        seen: list[tuple[tuple[int, ...], tuple[int, ...], int, int | None]] = []
        from gcpsig.mmd.permutation import linear_sum_permutation_test as engine

        def spy(x: np.ndarray, y: np.ndarray, b: int, *, seed: int | None = None) -> Any:
            seen.append((x.shape, y.shape, b, seed))
            return engine(x, y, b, seed=seed)

        def production(*_a: object, **_k: object) -> object:
            raise AssertionError("the sum engine's sizing reached production's engine")

        monkeypatch.setattr(ec, "linear_sum_permutation_test", spy)
        monkeypatch.setattr(ec, "run_test_a_on_features", production)
        record, archive = _sizing_fixture(3, 10, 21)
        ec.sizing_p(
            record,
            source=archive.window,
            c_phi=0.5,
            n_permutations=77,
            seed=4_242,
            engine=ec.SIZING_ENGINE_SUM,
            exploratory_reason=_REASON,
        )
        assert seen == [((3, _D5), (30, _D5), 77, 4_242)]

    def test_production_s_engine_is_production_s_and_never_the_sum_engine(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The pilot's engine: ``run_test_a_on_features`` with its B, seed, c and depth."""
        from gcpsig.paths.signature import HEADLINE_DEPTH

        seen: list[dict[str, Any]] = []
        from gcpsig.supervised.test_a import run_test_a_on_features as production

        def spy(x: np.ndarray, y: np.ndarray, **k: Any) -> Any:
            seen.append({"rows": (len(x), len(y)), **{n: k[n] for n in ("B", "seed", "c_phi")}})
            assert k["depth"] == HEADLINE_DEPTH and k["kernel"] == "linear"
            return production(x, y, **k)

        def sums(*_a: object, **_k: object) -> object:
            raise AssertionError("production's sizing reached the sum engine")

        monkeypatch.setattr(ec, "run_test_a_on_features", spy)
        monkeypatch.setattr(ec, "linear_sum_permutation_test", sums)
        record, archive = _sizing_fixture(3, 10, 21)
        ec.sizing_p(
            record,
            source=archive.window,
            c_phi=0.5,
            n_permutations=77,
            seed=4_242,
            engine=ec.SIZING_ENGINE_PRODUCTION,
            exploratory_reason=_REASON,
        )
        assert seen == [{"rows": (3, 30), "B": 77, "seed": 4_242, "c_phi": 0.5}]

    def test_an_unknown_engine_is_refused_before_its_features(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Refused before any window is built; the mirror, a known engine, reaches the features."""
        built: list[int] = []

        def features(*_a: object, **_k: object) -> object:
            built.append(1)
            raise RuntimeError("reached the features")

        monkeypatch.setattr(ef, "epoch_replicate", features)
        kw: dict[str, Any] = {"source": None, "c_phi": 0.5, "n_permutations": 10_000, "seed": 1}
        for unknown in ("Sum", "gram", ""):
            with pytest.raises(ValueError):
                ec.sizing_p({}, engine=unknown, **kw)
        assert built == []
        with pytest.raises(RuntimeError):
            ec.sizing_p({}, engine=ec.SIZING_ENGINE_SUM, **kw)
        assert built == [1]

    @pytest.mark.parametrize("c_phi", [0.0, -0.5, float("nan"), float("inf")])
    def test_the_sum_engine_refuses_the_c_production_s_refuses(self, c_phi: float) -> None:
        """The same exception type on either engine (production's ``_require_valid_c``)."""
        record, archive = _sizing_fixture(2, 4, 31)
        kw: dict[str, Any] = {
            "source": archive.window,
            "c_phi": c_phi,
            "n_permutations": 99,
            "seed": 1,
            "exploratory_reason": _REASON,
        }
        refused = []
        for engine in ec.SIZING_ENGINES:
            with pytest.raises(ValueError) as refusal:
                ec.sizing_p(record, engine=engine, **kw)
            refused.append(type(refusal.value))
        assert refused[0] is refused[1]


#: The drift's span in seconds: 2000-01-01 to 2016-01-01, sixteen years with four leap days, so
#: 2008-01-01 (2,922 days in) is its exact middle.
_SPAN_S = (16 * 365 + 4) * DAY_SECONDS
_MIDDLE = datetime(2008, 1, 1, tzinfo=UTC)
#: Two replicates' span positions, events against baselines, at the main set's scale.
_POSITIONS: list[dict[str, Any]] = [
    {"replicate": 0, "events": 0.51, "baselines": 0.514, "baselines_minus_events": 0.514 - 0.51},
    {"replicate": 1, "events": 0.51, "baselines": 0.519, "baselines_minus_events": 0.519 - 0.51},
]


def _one_event_match(
    event: datetime, baselines: tuple[datetime, ...], replicate: int = 0
) -> dict[str, Any]:
    """A one-event sizing match at T = 900 s, held as :func:`ec.sizing_record` holds one."""
    planned = PlannedWindow(
        event_id=1,
        duration_seconds=900,
        t_start=event,
        sample_set="main",
        sub_duration=False,
        include_rejected=False,
    )
    matched = MatchedWindow(
        window_start=event,
        duration_seconds=900,
        tau=3,
        baselines=baselines,
        pool_size=len(baselines),
        pool_size_without_coverage=len(baselines),
        pool_size_without_share=len(baselines),
    )
    return ec.sizing_record(replicate, [planned], [matched])


class TestTheProbeSDiagnosis:
    """The sizing reach probe's diagnosis beside its read (2026-12-07): each match's span positions,
    the drift's first-order contrast, and the reads beyond the bracket, which decide nothing.

    Oracles: positions worked by hand on the drift's span (2008-01-01 its exact middle) and as the
    mean of :func:`ec.drift_scale` over a window's seconds less one at a = 1; the contrast as the
    ratio of the mean planted scales less one, ``(1 + a·b)/(1 + a·e) − 1``; and §9.5's bracket
    (a_max = 4), beyond which a read decides nothing.
    """

    def test_the_span_and_its_middle(self) -> None:
        assert (ec.DRIFT_END - ec.DRIFT_START).total_seconds() == _SPAN_S
        assert ec.span_position(_MIDDLE, 1) == 0.5
        assert ec.span_position(ec.DRIFT_START, 1) == 0.0
        assert ec.span_position(_MIDDLE, 900) == pytest.approx(0.5 + 449.5 / _SPAN_S, rel=1e-15)

    def test_a_window_s_position_is_its_mean_planted_scale_less_one(self) -> None:
        """At a = 1 the window's mean planted scale is 1 + its position: the mean over the
        seconds it reads, not its start."""
        start = datetime(2003, 5, 17, 6, 41, 3, tzinfo=UTC)
        seconds = np.arange(int(start.timestamp()), int(start.timestamp()) + 900, dtype=np.int64)
        mean_scale = float(np.mean(ec.drift_scale(seconds, 1.0)))
        assert ec.span_position(start, 900) == pytest.approx(mean_scale - 1.0, rel=1e-12)
        assert ec.span_position(start, 900) != ec.span_position(start, 1)

    def test_a_match_s_positions_by_hand(self) -> None:
        """One event at the middle; its baselines at the span's first and last 900 s."""
        last = ec.DRIFT_END - timedelta(seconds=900)
        got = ec.span_positions(_one_event_match(_MIDDLE, (ec.DRIFT_START, last), replicate=7))
        assert got["replicate"] == 7
        assert got["events"] == pytest.approx(0.5 + 449.5 / _SPAN_S, rel=1e-15)
        assert got["baselines"] == pytest.approx((_SPAN_S - 1) / (2 * _SPAN_S), rel=1e-15)
        assert got["baselines_minus_events"] == pytest.approx(-450 / _SPAN_S, rel=1e-6)

    def test_a_match_without_a_baseline_is_refused(self) -> None:
        with pytest.raises(ValueError):
            ec.span_positions(_one_event_match(_MIDDLE, ()))

    @pytest.mark.parametrize("a", [4.0, 40.0, 400.0])
    def test_the_contrast_is_the_ratio_of_the_mean_planted_scales(self, a: float) -> None:
        got = ec.first_order_contrast(_POSITIONS, a)
        ratios = [(1 + a * p["baselines"]) / (1 + a * p["events"]) - 1 for p in _POSITIONS]
        assert got["mean"] == pytest.approx(float(np.mean(ratios)), rel=1e-9)
        assert got["least"] == pytest.approx(min(ratios), rel=1e-9)
        assert got["greatest"] == pytest.approx(max(ratios), rel=1e-9)

    def test_the_span_record_carries_each_replicate_and_the_difference(self) -> None:
        got = ec.span_record(_POSITIONS)
        assert got["span"] == ["2000-01-01T00:00:00+00:00", "2016-01-01T00:00:00+00:00"]
        assert got["replicates"] == _POSITIONS
        diff = got["baselines_minus_events"]
        assert diff["least"] == pytest.approx(0.004, rel=1e-9)
        assert diff["greatest"] == pytest.approx(0.009, rel=1e-9)
        assert diff["mean"] == pytest.approx(0.0065, rel=1e-9)

    @pytest.mark.parametrize("fn", [ec.span_record, lambda p: ec.first_order_contrast(p, 4.0)])
    def test_no_replicate_is_refused(self, fn: Any) -> None:
        with pytest.raises(ValueError):
            fn([])

    def test_the_reads_beyond_the_bracket_decide_nothing(self) -> None:
        """Each read's Type-I with its interval and its contrast, in order of a; ``decides`` false
        and no read carrying a ``reaches``, whatever its count."""
        got = ec.diagnostic_beyond_bracket({400.0: (10, 10), 40.0: (0, 10)}, _POSITIONS, a_max=4.0)
        assert got["decides"] is False and got["a_max"] == 4.0
        assert [r["a"] for r in got["reads"]] == [40.0, 400.0]
        assert all(set(r) == {"a", "type_i", "first_order_contrast"} for r in got["reads"])
        assert got["reads"][1]["type_i"] == ec.rate(10, 10)
        assert got["reads"][0]["first_order_contrast"] == ec.first_order_contrast(_POSITIONS, 40.0)

    @pytest.mark.parametrize("a", [4.0, 2.0])
    def test_a_read_inside_the_bracket_is_refused(self, a: float) -> None:
        """At or below a_max a read is the bisection's, not diagnosis. Mirror: the reads above."""
        with pytest.raises(ValueError):
            ec.diagnostic_beyond_bracket({a: (0, 10)}, _POSITIONS, a_max=4.0)


_DOC: dict[str, Any] = {
    "git_commit": "a" * 40,
    "record": {
        "seed": 5,
        "pieces": {"matching": {"wall_s": 1.0, "peak_rss_gb": 0.2}},
    },
}


class TestRecords:
    def test_a_whole_record_passes(self) -> None:
        assert ec.record_failures(_DOC, seed=5, commit="a" * 40, pieces=("matching",)) == []

    @pytest.mark.parametrize(
        "doc",
        [
            {**_DOC, "git_commit": "b" * 40},
            {**_DOC, "record": {**_DOC["record"], "seed": 6}},
            {**_DOC, "record": {"seed": 5}},
            {**_DOC, "record": {"seed": 5, "pieces": {"matching": {"wall_s": 1.0}}}},
            {"git_commit": "a" * 40},
        ],
        ids=["another commit", "another seed", "no pieces", "no peak memory", "no record"],
    )
    def test_a_record_short_of_its_provenance_is_refused(self, doc: dict[str, Any]) -> None:
        assert ec.record_failures(doc, seed=5, commit="a" * 40, pieces=("matching",))


# ------------------------------------------------------------------------------------- the verdict


class TestTheVerdict:
    """The verdict K reads E from (2026-12-07). Oracles: the planted real verdict's hand-worked
    selection and bisection (``tests.controls.runners.e_calibration_records``: E = 3 of a tie at 3
    and 7, sized at 2.34375), the Lock-in clause's window on the shared lock states, and Q6's
    out-of-reach outcome. The guards are exercised through their callers in
    ``test_registered_writer.py``, ``test_aggregator.py``, ``test_lock_k_driver.py`` and
    ``test_e_calibration_driver.py``; this class names what each reads. The auxiliary manifest pins
    the planted verdict's egg-host file here (``records.lock_egghosts``), except where a test says."""

    @pytest.fixture(autouse=True)
    def _egghosts_locked(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        from tests.controls.runners import e_calibration_records as records

        records.lock_egghosts(monkeypatch, tmp_path)

    def test_the_planted_real_verdict_selects_three(self) -> None:
        from tests.controls.runners import e_calibration_records as records

        envelope = records.envelope()
        assert ec.verdict_failures(envelope, c_phi=records.C_PHI) == []
        assert ec.selected_epoch_count(envelope, c_phi=records.C_PHI) == 3

    def test_the_sizing_stops_at_exactly_the_target(self) -> None:
        """The last read, 40 of 400, is exactly 0.10, which reaches the target (≥)."""
        from tests.controls.runners import e_calibration_records as records

        path = {float(a): (int(k), int(n)) for a, k, n in records.PATH}
        state = ec.sizing_state(path, a_max=ec.A_MAX, steps=ec.SIZING_STEPS)
        assert (state.sized, state.reachable, state.next_magnitude) == (2.34375, True, None)

    def test_out_of_reach_it_reads_and_selects_no_e(self) -> None:
        from tests.controls.runners import e_calibration_records as records

        envelope = records.envelope(reachable=False)
        assert ec.verdict_failures(envelope, c_phi=records.C_PHI) == []
        with pytest.raises(ec.EpochCountUndecidedError) as undecided:
            ec.selected_epoch_count(envelope, c_phi=records.C_PHI)
        assert undecided.value.cause == ec.NO_SELECTION_OUT_OF_REACH == "plant_out_of_reach"

    def test_a_verdict_that_does_not_read_is_a_value_error_not_undecided(self) -> None:
        from tests.controls.runners import e_calibration_records as records

        envelope = records.envelope(reachable=False)
        envelope["result"]["kind"] = ec.PILOT_KIND
        with pytest.raises(ValueError) as refused:
            ec.selected_epoch_count(envelope, c_phi=records.C_PHI)
        assert not isinstance(refused.value, ec.EpochCountUndecidedError)

    def test_an_unfinished_sizing_does_not_read(self) -> None:
        """Two reads of eight: ``compose`` writes no verdict before the sizing ends, so one that
        records an unfinished sizing is refused, not read as undecided."""
        from tests.controls.runners import e_calibration_records as records

        envelope = records.envelope()
        result = envelope["result"]
        result["sizing"].update(path=records.PATH[:2], sized=None, reachable=None, open=True)
        result["magnitude"] = None
        assert ec.verdict_failures(envelope, c_phi=records.C_PHI) != []

    @pytest.mark.parametrize(
        ("state", "admitted"), [("DRAFT", False), ("AFTER_R", True), ("AFTER_K", False)]
    )
    def test_the_order_is_after_r_and_before_k(self, state: str, admitted: bool) -> None:
        from tests.acquisition import phase1_days

        assert (ec.order_failures(getattr(phase1_days, state)) == []) is admitted
