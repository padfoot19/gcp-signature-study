"""Tests for :mod:`gcpsig.alternatives.day_of_week` — §6.9.5 (exploratory)."""

from __future__ import annotations

import inspect
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from gcpsig.alternatives.day_of_week import (
    EXPLORATORY,
    DayOfWeekResult,
    StratumEffect,
    _bootstrap_ci,
    run_day_of_week_analysis,
)
from gcpsig.controls.synthetic import BinomialNullGenerator
from gcpsig.mmd import linear_mmd_squared
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE, phi_weight, stack_window_features
from gcpsig.paths.window import Window

# 2000-01-03 is a Monday; offsets 0..6 walk Mon..Sun.
_MONDAY = datetime(2000, 1, 3, tzinfo=timezone.utc)


def _window(seed: int, day_offset: int, *, n_seconds: int = 120, n_eggs: int = 5) -> Window:
    ts = BinomialNullGenerator().generate(n_seconds, n_eggs, seed=seed)
    return Window(
        t_start=_MONDAY + timedelta(days=day_offset),
        duration_seconds=n_seconds,
        egg_ids=tuple(range(1, n_eggs + 1)),
        trial_sums=ts,
        valid_mask=np.ones((n_seconds, n_eggs), dtype=bool),
    )


def _events_across_week(n: int, *, seed0: int = 1000) -> list[Window]:
    return [_window(seed0 + k, k % 7) for k in range(n)]


def _baselines(
    events: Sequence[Window], *, per_event: int = 3, seed0: int = 5000
) -> list[list[Window]]:
    """One §4.5-matched baseline set per event, matched on day-of-week.

    §6.9.5 restricts the statistic to the stratum on **both** arms (amendment 2026-09-02),
    so the pairing has to survive into the call. Matching on day-of-week here is not
    decoration: it is the property §6.9.5 cites as its own reason for being exploratory
    ("baselines are already day-of-week-matched"), and a helper that returned an unmatched
    pool would make every test in this file agree with a premise the protocol does not hold.
    """
    return [
        [_window(seed0 + 100 * i + k, w.t_start.weekday()) for k in range(per_event)]
        for i, w in enumerate(events)
    ]


class TestStructure:
    def test_weekday_weekend_strata_and_contrast(self) -> None:
        result = run_day_of_week_analysis(
            (_ev := _events_across_week(14)),
            _baselines(_ev),
            depth=4,
            c_phi=1.0,
            n_boot=100,
            seed=42,
        )
        assert isinstance(result, DayOfWeekResult)
        assert result.scheme == "weekday_weekend"
        assert [s.name for s in result.strata] == ["weekday", "weekend"]
        # Headline contrast is present (both strata adequately populated).
        assert result.weekday_mmd_squared is not None
        assert result.weekend_mmd_squared is not None
        assert result.weekday_weekend_difference == pytest.approx(
            result.weekday_mmd_squared - result.weekend_mmd_squared
        )

    def test_seven_way_scheme(self) -> None:
        result = run_day_of_week_analysis(
            (_ev := _events_across_week(21)),
            _baselines(_ev),
            depth=4,
            c_phi=1.0,
            scheme="seven_way",
            n_boot=50,
        )
        assert len(result.strata) == 7
        assert [s.name for s in result.strata] == ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

    def test_underpowered_stratum_has_no_mmd(self) -> None:
        # All events on Monday -> the weekend stratum is empty (n < 2).
        events = [_window(1000 + k, 0) for k in range(8)]
        result = run_day_of_week_analysis(events, _baselines(events), depth=4, c_phi=1.0, n_boot=50)
        weekend = next(s for s in result.strata if s.name == "weekend")
        assert weekend.n_events == 0
        assert weekend.mmd_squared is None
        assert "underpowered" in weekend.note

    def test_determinism(self) -> None:
        ev, bl = (_ev := _events_across_week(14)), _baselines(_ev)
        a = run_day_of_week_analysis(ev, bl, depth=4, c_phi=1.0, n_boot=100, seed=7)
        b = run_day_of_week_analysis(ev, bl, depth=4, c_phi=1.0, n_boot=100, seed=7)
        assert a.weekday_mmd_squared == b.weekday_mmd_squared
        assert [s.ci95_low for s in a.strata] == [s.ci95_low for s in b.strata]

    def test_invalid_scheme_rejected(self) -> None:
        with pytest.raises(ValueError, match="scheme must be"):
            run_day_of_week_analysis(
                (_ev := _events_across_week(8)),
                _baselines(_ev),
                depth=5,
                c_phi=0.5,
                scheme="fortnightly",  # type: ignore[arg-type]
            )


class TestStratification:
    """Which events land in which stratum — the thing this analysis *is*."""

    def test_the_weekend_is_saturday_and_sunday(self) -> None:
        # One event per weekday, so the split is countable: Mon–Fri are the five
        # weekday events and Sat–Sun the two weekend ones (`_weekday_index` is
        # datetime.weekday(), Monday = 0 … Sunday = 6, so the boundary is `>= 5`).
        # Nothing previously asserted a stratum's membership at all — only names,
        # ordering and "not None" — so Friday could be filed as a weekend day, or
        # Saturday as a weekday, with the whole suite still green. For a
        # stratification whose one job is to show whether the effect tracks the
        # working week, that is the confound going unmeasured.
        result = run_day_of_week_analysis(
            (_ev := [_window(1000 + d, d) for d in range(7)]),
            _baselines(_ev),
            depth=4,
            c_phi=1.0,
            n_boot=50,
            seed=42,
        )
        assert [(s.name, s.n_events) for s in result.strata] == [("weekday", 5), ("weekend", 2)]

    def test_seven_way_strata_hold_only_their_own_day(self) -> None:
        # Seven events, one per day: each stratum holds exactly its own. The
        # existing seven-way test checks the names and the count of strata, both of
        # which survive inverting the membership mask (`== d` → `!= d`) — under
        # which every stratum would instead hold the six events of the *other*
        # days, and the "Monday effect" reported would be the not-Monday effect.
        result = run_day_of_week_analysis(
            (_ev := [_window(1000 + d, d) for d in range(7)]),
            _baselines(_ev),
            depth=4,
            c_phi=1.0,
            scheme="seven_way",
            n_boot=50,
            seed=42,
        )
        assert [s.n_events for s in result.strata] == [1] * 7

    def test_headline_contrast_agrees_with_the_weekday_weekend_strata(self) -> None:
        # Under the weekday/weekend scheme the reported strata and the headline
        # contrast are the same computation written twice (lines 180–184 and
        # 188–190), so they must agree exactly. Without this, the contrast's own
        # copy of the boundary is unpinned: it could split the week at a different
        # day from the strata beside it in the same result object.
        result = run_day_of_week_analysis(
            (_ev := [_window(1000 + d, d) for d in range(7)]),
            _baselines(_ev),
            depth=4,
            c_phi=1.0,
            n_boot=50,
            seed=42,
        )
        weekday, weekend = result.strata
        assert weekday.mmd_squared is not None
        assert weekend.mmd_squared is not None
        assert result.weekday_mmd_squared == weekday.mmd_squared
        assert result.weekend_mmd_squared == weekend.mmd_squared
        assert result.weekday_weekend_difference == pytest.approx(
            weekday.mmd_squared - weekend.mmd_squared
        )


class TestBootstrapCI:
    def test_identical_events_collapse_the_ci_onto_the_point_estimate(self) -> None:
        # Every event in a stratum identical ⇒ every resample is the same matrix ⇒
        # the bootstrap distribution is a point, and that point is the stratum's
        # MMD². Two identical Saturday events and three identical Monday events
        # also sit on the `n < 2` boundary from the legal side: `<= 2` and `< 3`
        # suppress the two-event stratum's CI and `> 2` suppresses the three-event
        # one. No previous assertion required a CI to exist — `test_determinism`
        # compares the CI lists across two runs, which holds just as well when both
        # are [None, None].
        events = [_window(77, 5), _window(77, 5)] + [_window(88, 0) for _ in range(3)]
        result = run_day_of_week_analysis(
            events, _baselines(events), depth=4, c_phi=1.0, n_boot=100, seed=9
        )
        assert [(s.name, s.n_events) for s in result.strata] == [("weekday", 3), ("weekend", 2)]
        for stratum in result.strata:
            assert stratum.mmd_squared is not None
            assert stratum.ci95_low == pytest.approx(stratum.mmd_squared)
            assert stratum.ci95_high == pytest.approx(stratum.mmd_squared)

    def test_ci_is_an_interval_when_the_events_differ(self) -> None:
        # The complement: with events that vary, the 2.5th and 97.5th percentiles
        # are distinct and bracket a non-empty interval. Replacing either
        # percentile by its complement returns the same number twice.
        events = [_window(1000 + k, 5) for k in range(4)] + [_window(2000 + k, 0) for k in range(4)]
        result = run_day_of_week_analysis(
            events, _baselines(events), depth=4, c_phi=1.0, n_boot=400, seed=9
        )
        for stratum in result.strata:
            assert stratum.ci95_low is not None
            assert stratum.ci95_high is not None
            assert stratum.ci95_low < stratum.ci95_high

    def test_bootstrap_draws_every_event_with_equal_probability(self) -> None:
        """Resampling is uniform over the stratum's events, first and last included.

        Called on the private helper because the property is about the resampling
        scheme and feature rows cannot be dictated through a Window.

        Oracle, computed by hand. Ten one-row features, nine of them identical and
        one extreme, against a fixed baseline: a resample's MMD² depends only on
        ``k``, how often the extreme row is drawn, and is increasing in it. Under
        uniform resampling ``k ~ Binomial(10, 1/10)``, so ``P(k ≥ 3) = 7.0% > 2.5%
        ≥ P(k ≥ 4) = 1.3%`` and the 97.5th percentile is exactly the MMD² of the
        three-copy resample, which the test builds explicitly.

        Both placements are needed: excluding the first row (``integers(1, n)``)
        only shows up when the extreme is first, and reaching index −1
        (``integers(-1, n)``) aliases onto the last row and doubles its weight,
        which only shows up when the extreme is last (``k ~ Binomial(10, 2/11)``
        lifts the bound to the four-copy resample).
        """
        ordinary = np.zeros((1, 2))
        extreme = np.array([[10.0, 0.0]])
        baseline = np.zeros((3, 2))
        expected_low = linear_mmd_squared(np.vstack([ordinary] * 10), baseline)
        expected_high = linear_mmd_squared(np.vstack([extreme] * 3 + [ordinary] * 7), baseline)
        for rows in (
            [extreme] + [ordinary] * 9,
            [ordinary] * 9 + [extreme],
        ):
            lo, hi = _bootstrap_ci(np.vstack(rows), baseline, n_boot=4000, seed=11)
            assert lo == pytest.approx(expected_low)
            assert hi == pytest.approx(expected_high)


class TestExploratoryNoVerdict:
    def test_flag_set(self) -> None:
        assert EXPLORATORY is True

    def test_result_carries_no_verdict_field(self) -> None:
        # Descriptive only: no rejected/passed/verdict surface.
        fields = set(DayOfWeekResult.__dataclass_fields__)
        assert not (fields & {"rejected", "passed", "verdict"})
        assert not (set(StratumEffect.__dataclass_fields__) & {"rejected", "passed", "verdict"})


@pytest.mark.xfail(
    reason=(
        "GCP archive currently under repair as of 2026-05-05 — same reason as "
        "the acquisition/anomaly/Phase-4 xfails. The real §6.9.5 run builds the "
        "event + §4.5-matched-baseline windows from the cleaned archive (the "
        "matching is the deferred orchestration layer) at the locked §9.1 c. "
        "xpass once the archive is restored and materialised under data/processed/."
    ),
    strict=False,
)
def test_real_archive_day_of_week() -> None:
    from gcpsig.paths.window import build_window

    parquet_dir = Path(__file__).resolve().parents[2] / "data" / "processed"
    t0 = datetime(2001, 9, 11, 12, 0, tzinfo=timezone.utc)
    events = [build_window(parquet_dir, t0 + timedelta(days=k), 900) for k in range(8)]
    # One §4.5-matched baseline set per event (amendment 2026-09-02). The real §4.5
    # matching is the deferred orchestration layer; this stands in for it with a
    # day-of-week-aligned offset, which is the criterion §6.9.5 actually depends on.
    baselines = [
        [build_window(parquet_dir, t0 + timedelta(days=k + 7 * (j + 8)), 900) for j in range(3)]
        for k in range(8)
    ]
    # c = 0.5 is §9.1's selection. This read `c_phi=1.0` until 2026-09-02 — which is *no*
    # φ-scaling at all — while the xfail reason below claimed the run happens "at the
    # locked §9.1 c". The one call in this file that would execute on the real archive was
    # the one running an unlocked hyperparameter.
    result = run_day_of_week_analysis(events, baselines, depth=5, c_phi=0.5, n_boot=100)
    assert result.scheme == "weekday_weekend"


# ---------------------------------------------------------------------------
# Tier-2 mutation-audit additions
# ---------------------------------------------------------------------------


class TestInputGuard:
    """Both halves of ``not event_windows or not baseline_windows``.

    No fixture ever passed an empty sequence, so the `or` could become an `and`
    and a run with no events (or no baselines) would fall through to
    ``stack_window_features`` instead of the module's own message. Both sides
    are asserted; the `or` is only pinned when each half rejects on its own.
    """

    @pytest.mark.parametrize(
        ("events", "baselines"),
        [
            ([], "baselines"),
            ("events", []),
            ([], []),
        ],
    )
    def test_an_empty_side_is_rejected(self, events: object, baselines: object) -> None:
        ev = _events_across_week(7) if events == "events" else []
        bl = _baselines(ev) if baselines == "baselines" else []
        with pytest.raises(ValueError, match="at least one event and one baseline"):
            run_day_of_week_analysis(ev, bl, depth=4, c_phi=1.0, n_boot=10, seed=1)


class TestPerStratumSeedDerivation:
    """The documented offsets — ``base_seed + d``, ``+ 100``, ``+ 200``.

    The docstring's Notes table states these because the CIs are reported
    numbers and a reader holding the seed must be able to re-derive a named
    stratum's interval. Any deterministic injection of ``d`` would satisfy
    "one distinct stream per stratum" — ``base_seed - d`` equally so — which is
    exactly why the rule had to be written down before it could be tested:
    the test below pins the *stated* derivation, not an arbitrary one.
    """

    def _features(self, windows: list[Window], depth: int) -> np.ndarray:
        return phi_weight(
            stack_window_features(windows, tau=SUBPATH_TAU_HEADLINE, depth=depth),
            c=1.0,
            depth=depth,
        )

    def test_weekday_index_d_draws_from_base_seed_plus_d(self) -> None:
        # Every event on a Thursday (offset 3), so the seven-way arm has exactly one
        # populated stratum and its CI is attributable to a single known seed.
        depth, n_boot, base_seed = 4, 60, 31
        events = [_window(1000 + k, 3) for k in range(6)]
        baselines = _baselines(events)
        result = run_day_of_week_analysis(
            events,
            baselines,
            depth=depth,
            c_phi=1.0,
            scheme="seven_way",
            n_boot=n_boot,
            seed=base_seed,
        )
        thursday = next(s for s in result.strata if s.name == "Thu")
        assert thursday.n_events == 6

        # Every event is a Thursday, so the Thursday stratum's matched baselines are all
        # of them — but they arrive as one group per event and must be flattened, which is
        # the shape the function itself works in since amendment 2026-09-02.
        expected = _bootstrap_ci(
            self._features(events, depth),
            self._features([w for group in baselines for w in group], depth),
            n_boot=n_boot,
            seed=base_seed + 3,
        )
        assert (thursday.ci95_low, thursday.ci95_high) == expected

    def test_the_contrast_arms_draw_from_base_seed_plus_100_and_200(self) -> None:
        depth, n_boot, base_seed = 4, 60, 31
        weekday_events = [_window(2000 + k, k % 5) for k in range(6)]  # Mon–Fri
        weekend_events = [_window(3000 + k, 5 + (k % 2)) for k in range(4)]  # Sat/Sun
        all_events = weekday_events + weekend_events
        baselines = _baselines(all_events)
        result = run_day_of_week_analysis(
            all_events,
            baselines,
            depth=depth,
            c_phi=1.0,
            n_boot=n_boot,
            seed=base_seed,
        )
        # Each stratum's baselines are now only those matched to its own events — the
        # oracle has to make the same restriction, or it is checking the pooled contract
        # this section was amended away from on 2026-09-02.
        n_weekday = len(weekday_events)
        for name, evs, groups, offset in (
            ("weekday", weekday_events, baselines[:n_weekday], 100),
            ("weekend", weekend_events, baselines[n_weekday:], 200),
        ):
            eff = next(s for s in result.strata if s.name == name)
            base_feats = self._features([w for g in groups for w in g], depth)
            expected = _bootstrap_ci(
                self._features(evs, depth), base_feats, n_boot=n_boot, seed=base_seed + offset
            )
            assert (eff.ci95_low, eff.ci95_high) == expected, f"{name} stratum seed offset"

    def test_two_strata_with_identical_data_still_draw_different_streams(self) -> None:
        """Every stratum in one run must draw its own bootstrap stream.

        This asserted `set(range(7)).isdisjoint({100, 200})` until 2026-09-02 — both
        operands typed into the test, importing nothing from the module. It could not fail
        under any change to the source: rewriting `base_seed + d` as `base_seed + 100 + d`
        collapses the seven-way strata onto the weekday contrast's stream, and it passed.

        The discriminator is two strata whose data is *identical*, so their point estimates
        must match exactly while their CIs must not. Matching MMD² proves the construction
        really is degenerate; differing CIs prove the two draws are independent. A shared
        stream makes the CIs identical too, which is precisely the failure the offsets
        exist to prevent — the class docstring's "a shared stream would correlate the CIs
        of strata that are then compared against each other".
        """
        # Monday and Tuesday get the same event seeds and the same baseline seeds, so the
        # two strata are the same computation up to their seed.
        events = [_window(1000 + k, 0) for k in range(4)] + [_window(1000 + k, 1) for k in range(4)]
        baselines = [[_window(5000 + k, 0) for k in range(3)] for _ in range(8)]
        result = run_day_of_week_analysis(
            events,
            baselines,
            depth=4,
            c_phi=1.0,
            scheme="seven_way",
            n_boot=64,
            seed=31,
        )
        mon = next(s for s in result.strata if s.name == "Mon")
        tue = next(s for s in result.strata if s.name == "Tue")
        assert mon.mmd_squared == tue.mmd_squared, (
            "the fixture is not degenerate, so the CI comparison below proves nothing"
        )
        assert (mon.ci95_low, mon.ci95_high) != (tue.ci95_low, tue.ci95_high), (
            "two strata drew the identical bootstrap stream — the per-stratum offsets have "
            "collided, and their CIs are correlated by construction"
        )


class TestBootstrapCiLevel:
    """The CI's *level*: 2.5 / 97.5, i.e. the "95 %" in "percentile 95 % CI".

    ``test_bootstrap_draws_every_event_with_equal_probability`` pins the 97.5th
    percentile exactly, by a hand-computed binomial-tail argument. The same
    argument cannot reach the 2.5th: in that fixture the lowest bootstrap value
    carries 35 % of the mass, so *any* lower level between 0 and 35 returns the
    same number, and `2.5 → 2.75` is invisible.

    So this one uses the other admissible oracle — a reference written from the
    published definition (Efron's percentile interval is
    ``[θ*_(α/2), θ*_(1−α/2)]``) — and puts the weight of the assertion on the
    *level* rather than on the resampling: the mass strictly below ``lo`` is
    2.5 % of the resamples, not 2.75 %. **What it does not establish:** that the
    resampling itself is right. The reference below repeats the module's draw
    recipe, so the two would agree on a wrong one; the resampling is pinned
    independently by ``test_bootstrap_draws_every_event_with_equal_probability``.
    """

    def test_the_bounds_sit_at_the_two_and_a_half_percent_tails(self) -> None:
        rng_rows = np.random.default_rng(3)
        events = rng_rows.standard_normal((12, 6))
        baseline = rng_rows.standard_normal((9, 6))
        n_boot, seed = 4000, 11

        lo, hi = _bootstrap_ci(events, baseline, n_boot=n_boot, seed=seed)
        assert lo is not None and hi is not None

        reference_rng = np.random.default_rng(seed)
        stats = np.array(
            [
                linear_mmd_squared(
                    events[reference_rng.integers(0, events.shape[0], size=events.shape[0])],
                    baseline,
                )
                for _ in range(n_boot)
            ]
        )
        assert len(np.unique(stats)) > n_boot // 2, (
            "fixture drifted: the bootstrap distribution must be near-continuous, "
            "or a shifted percentile level lands on the same value"
        )
        assert lo == pytest.approx(float(np.percentile(stats, 2.5)))
        assert hi == pytest.approx(float(np.percentile(stats, 97.5)))
        # The level itself: 2.5 % of the mass in each tail, so the interval is
        # a 95 % one. 2.75 % would put 110 resamples below `lo`, not 100.
        assert int((stats < lo).sum()) == round(0.025 * n_boot)
        assert int((stats > hi).sum()) == round(0.025 * n_boot)

    def test_a_single_event_row_has_no_ci(self) -> None:
        # The helper's documented contract ("None bounds when the stratum has
        # < 2 events"), asserted where it is written. `_effect` guards the same
        # threshold before calling in, so production never reaches this branch —
        # but the helper is called directly by the test above, and one row is
        # the value that separates `n < 2` from `n < 1`.
        assert _bootstrap_ci(np.zeros((1, 3)), np.zeros((4, 3)), n_boot=10, seed=1) == (
            None,
            None,
        )
        two = _bootstrap_ci(np.arange(6.0).reshape(2, 3), np.zeros((4, 3)), n_boot=10, seed=1)
        assert two[0] is not None and two[1] is not None


class TestMutationSurvivorsFromThe20260901Campaign:
    """Gaps the §6.9 campaign found: 9 day-of-week survivors, all real."""

    def test_the_contrast_is_seed_independent_as_the_source_claims(self) -> None:
        """`base_seed + 100` / `+ 200` survived ±1 on both — and they are *equivalent*.

        Those two literals are the contrast's own `_effect` calls, not the strata's. The
        strata use the same offsets twelve lines earlier and both mutants there were
        killed, because those CIs are reported. The contrast keeps only `.mmd_squared`,
        which `_effect` computes before drawing, so its bootstrap output is discarded and
        no seed can reach a reported number. The source says exactly this and calls the
        seeds "consequently unpinned by any test".

        That claim was itself unpinned, which is the gap worth closing: it is the reason
        four survivors are adjudicated equivalent rather than fixed, and if it stopped
        being true the adjudication would silently stop being right. Two runs at different
        seeds must give the identical contrast.
        """
        events = [_window(1000 + k, k % 7) for k in range(14)]
        baselines = _baselines(events)

        def contrast(seed: int) -> float | None:
            return run_day_of_week_analysis(
                events,
                baselines,
                depth=4,
                c_phi=1.0,
                scheme="seven_way",
                n_boot=48,
                seed=seed,
            ).weekday_weekend_difference

        assert contrast(31) == contrast(9_999) is not None

    def test_config_echo_reports_the_exploratory_flag_the_module_declares(self) -> None:
        """`"exploratory": True` was a literal beside `EXPLORATORY`, free to disagree.

        §2.1 of `docs/testing_instructions.md` in miniature: `EXPLORATORY` itself has a
        test, the echoed copy did not, and the echoed copy is the one a §6.9.5 write-up
        would quote. Now one constant, read in both places.
        """
        events = [_window(1000 + k, k % 7) for k in range(8)]
        result = run_day_of_week_analysis(
            events, _baselines(events), depth=4, c_phi=1.0, n_boot=32, seed=5
        )
        assert result.config_echo["exploratory"] is EXPLORATORY

    def test_n_boot_default_is_the_documented_two_thousand(self) -> None:
        assert inspect.signature(run_day_of_week_analysis).parameters["n_boot"].default == 2000

    @pytest.mark.parametrize("cls", [DayOfWeekResult, StratumEffect])
    def test_results_are_immutable(self, cls: type) -> None:
        assert cls.__dataclass_params__.frozen is True  # type: ignore[attr-defined]


class TestBothArmsAreRestrictedToTheStratum:
    """§6.9.5 amendment 2026-09-02: the baselines travel with their events.

    The protocol's own justification for §6.9.5's exploratory status is premise (a),
    "baselines are already day-of-week-matched". Contrasting every stratum against the whole
    pool makes that premise false — the weekend stratum meets a pool roughly five-sevenths
    weekday — and discards §4.5's per-event matching at this boundary.
    """

    @staticmethod
    def _win(seed: int, day: int) -> Window:
        """Weekend windows differ from weekday ones in BOTH arms; no event effect at all."""
        r = np.random.default_rng(seed)
        sd = 5.0 * (1.15 if day >= 5 else 1.0)
        ts = 100.0 + r.normal(size=(120, 5)) * sd
        return Window(
            t_start=_MONDAY + timedelta(days=day),
            duration_seconds=120,
            egg_ids=tuple(range(1, 6)),
            trial_sums=ts.astype(np.float32),
            valid_mask=np.ones((120, 5), dtype=bool),
        )

    def test_a_substrate_difference_present_in_both_arms_is_not_reported_as_a_contrast(
        self,
    ) -> None:
        """The measurement that forced the amendment, as a bound.

        Substrate: weekend windows have 1.15× the variance of weekday ones, identically on
        both arms, so the true weekday/weekend contrast is exactly zero. Pooled baselines
        measured a mean contrast of −0.0158 over 5 trials; stratified measured +0.0016.
        The bound is set an order of magnitude above the stratified value and well below
        the pooled one, so it separates the two contracts rather than pinning noise.
        """
        contrasts: list[float] = []
        for trial in range(4):
            g = trial * 10_000
            days = [d % 7 for d in range(70)]
            events = [self._win(g + i, d) for i, d in enumerate(days)]
            baselines = [
                [self._win(g + 5000 + 10 * i + k, d) for k in range(3)] for i, d in enumerate(days)
            ]
            result = run_day_of_week_analysis(
                events, baselines, depth=4, c_phi=0.5, n_boot=64, seed=trial
            )
            assert result.weekday_weekend_difference is not None
            contrasts.append(result.weekday_weekend_difference)
        mean = float(np.mean(contrasts))
        assert abs(mean) < 0.005, (
            f"a substrate difference present in both arms leaked into the contrast: {mean} "
            "(pooled baselines measured -0.0158 against a true 0)"
        )

    def test_a_stratum_sees_only_its_own_events_baselines(self) -> None:
        """Directly: give the weekend events baselines that no weekday event shares.

        If the pooling returned, the weekday stratum's MMD² would move when the *weekend*
        events' baselines change, because it would be reading them too.
        """
        days = [0, 0, 0, 0, 5, 5, 5, 5]
        events = [self._win(100 + i, d) for i, d in enumerate(days)]
        base_a = [[self._win(900 + 10 * i + k, d) for k in range(3)] for i, d in enumerate(days)]
        base_b = [
            [self._win((7000 if d >= 5 else 900) + 10 * i + k, d) for k in range(3)]
            for i, d in enumerate(days)
        ]
        weekday_a = next(
            s
            for s in run_day_of_week_analysis(
                events, base_a, depth=4, c_phi=0.5, n_boot=32, seed=1
            ).strata
            if s.name == "weekday"
        )
        weekday_b = next(
            s
            for s in run_day_of_week_analysis(
                events, base_b, depth=4, c_phi=0.5, n_boot=32, seed=1
            ).strata
            if s.name == "weekday"
        )
        assert weekday_a.mmd_squared == weekday_b.mmd_squared, (
            "changing only the WEEKEND events' baselines moved the WEEKDAY stratum — "
            "the arms are pooled again"
        )

    def test_a_mismatched_baseline_count_is_rejected(self) -> None:
        """The pairing is structural, so a flat pool must not be silently accepted.

        Six events against three baseline groups: only the length guard can fire, so the
        type alone identifies it and no message wording is pinned (CLAUDE.md — an
        exception's type is behaviour, its text is not).
        """
        events = _events_across_week(6)
        with pytest.raises(ValueError):
            run_day_of_week_analysis(events, _baselines(events)[:3], depth=4, c_phi=0.5, n_boot=32)


def test_n_baseline_windows_counts_windows_not_matched_sets() -> None:
    """The only sample-size number `DayOfWeekResult` carries.

    When `baseline_windows` became `Sequence[Sequence[Window]]` on 2026-09-02 this field kept
    reporting `len(baseline_windows)` — the number of matched *sets*. The length guard forces
    that to equal the event count, so from that day until 2026-09-07 the field was identically
    `len(event_windows)`: 14 events × 3 matched baselines reported 14, not 42. No test read it,
    which is how a shape change passed green. Found by Angle A.

    Asserted against a per-event multiplicity of 3 so the two readings cannot coincide.
    """
    events = _events_across_week(14)
    baselines = _baselines(events, per_event=3)
    result = run_day_of_week_analysis(events, baselines, depth=4, c_phi=0.5, n_boot=32, seed=1)
    assert result.n_baseline_windows == 42
    assert result.n_baseline_windows != len(events)
