"""Tests for :mod:`gcpsig.alternatives.timing_archive` — §6.9.4."""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from gcpsig.alternatives.timing_archive import (
    CONTROL_ID,
    DEFAULT_ALPHA,
    METRIC_NAMES,
    STANDARDISED,
    ArtefactWindow,
    SilentCounts,
    TimingArchiveResult,
    _child_seeds,
    _out_of_bound_diagnostic,
    _standardise_pooled,
    _window_bootstrap_rate_ratio_ci,
    data_handling_feature,
    from_window,
    inject_event_correlated_missingness,
    run_timing_archive_test,
    silent_counts,
    silent_eggs,
)
from gcpsig.config import RNG_SEED
from gcpsig.mmd.permutation import ProtocolViolationError
from gcpsig.paths.window import Window


def _flagged_window(
    n_seconds: int,
    n_eggs: int,
    flags: Sequence[tuple[int, int]],
) -> ArtefactWindow:
    """A fully-online window with out-of-bound flags at exactly ``flags``.

    Hand-built rather than sampled: the out-of-bound *counts* are the input to
    the §6.9.4 rare-event Poisson diagnostic, so the tests below need them exact
    to check the published CI formula by hand.
    """
    vm = np.ones((n_seconds, n_eggs), dtype=bool)
    oob = np.zeros((n_seconds, n_eggs), dtype=bool)
    for i, j in flags:
        oob[i, j] = True
    return ArtefactWindow(valid_mask=vm, out_of_bound=oob, roster_width=vm.shape[1])


def _null_windows(
    n: int,
    *,
    n_seconds: int = 120,
    n_eggs: int = 6,
    seed0: int,
    p_missing: float = 0.02,
    p_oob: float = 0.001,
) -> list[ArtefactWindow]:
    """Artefact-free windows: a low, event-independent missingness/oob baseline."""
    out: list[ArtefactWindow] = []
    for k in range(n):
        rng = np.random.default_rng(seed0 + k)
        vm = rng.random((n_seconds, n_eggs)) >= p_missing
        oob = (rng.random((n_seconds, n_eggs)) < p_oob) & vm
        out.append(ArtefactWindow(valid_mask=vm, out_of_bound=oob, roster_width=vm.shape[1]))
    return out


# ---------------------------------------------------------------------------
# Adapter input + feature extraction
# ---------------------------------------------------------------------------


#: Every call below runs under the pre-registered floor. §6.9.4 is one of the five
#: PRIMARY battery tests (§6.9 "Battery composition"), reported with equal prominence to
#: the §6.1–§6.7 headline tests and the sole trigger for Outcome 10, so `run_timing_archive_test`
#: enforces `B_PREREG` from 2026-08-27. Unit tests are the legitimate sub-floor case the
#: reason string exists to make visible.
_SUB_FLOOR = "unit test — structure, seeding and decision routing, not a reported verdict"


class TestFromWindowCarriesTheArchiveFlags:
    """The seam that turns a cleaned-archive `Window` into the §6.9.4 3-vector's inputs.

    This class exists because the defect it guards was invisible for a week. `Window` gained
    `out_of_bound` on 2026-08-25 (`7330123`); `ArtefactWindow`'s docstring went on saying the
    column was "not carried on Window", and the sole real-archive hookup wired
    `np.zeros_like(valid_mask)`. Coordinate 2 of a PRIMARY test — the sole trigger for
    Outcome 10 — would have been identically zero on both arms the moment the archive
    returned, and every test here would still have passed, because every fixture synthesises
    its own masks and never goes through a `Window`.
    """

    @staticmethod
    def _window(oob_every: int | None) -> Window:
        n_seconds, n_eggs = 20, 2
        ts = np.full((n_seconds, n_eggs), 100.0)
        vm = np.ones((n_seconds, n_eggs), dtype=bool)
        oob = np.zeros((n_seconds, n_eggs), dtype=bool)
        if oob_every is not None:
            oob[::oob_every, 1] = True
        return Window(
            t_start=datetime(2001, 1, 1, tzinfo=timezone.utc),
            duration_seconds=n_seconds,
            egg_ids=(1, 2),
            trial_sums=ts,
            valid_mask=vm,
            out_of_bound=oob,
            roster_egg_ids=(1, 2),
        )

    def test_the_out_of_bound_flags_reach_the_feature_vector(self) -> None:
        """The assertion the old zero-fill would have failed.

        4 flags over 40 cells = 0.1. Under the previous hookup this coordinate was 0.0 for
        any input whatsoever, so this is the check that separates 'wired' from 'zeroed'.
        """
        feature = data_handling_feature(from_window(self._window(oob_every=5)))
        assert feature[1] == pytest.approx(0.1), (
            f"out-of-bound rate should be 4/40 = 0.1; got {feature[1]} — the archive's "
            "flags are not reaching the 3-vector"
        )

    def test_a_window_with_no_flags_gives_a_zero_rate(self) -> None:
        """The near-miss: a genuine all-clear must still read 0.0, not fail."""
        assert data_handling_feature(from_window(self._window(oob_every=None)))[1] == 0.0

    def test_a_window_without_the_mask_is_refused_not_zero_filled(self) -> None:
        """Refusing beats zero-filling, because a zero mask is a *plausible* reading.

        `Window.out_of_bound` is optional. Silently substituting an all-false mask is exactly
        what made the original defect undetectable — it is indistinguishable from "the
        archive reported no out-of-bound trials". §6.9.4 should decline to report a
        coordinate it does not have.
        """
        bare = Window(
            t_start=datetime(2001, 1, 1, tzinfo=timezone.utc),
            duration_seconds=20,
            egg_ids=(1, 2),
            trial_sums=np.full((20, 2), 100.0),
            valid_mask=np.ones((20, 2), dtype=bool),
        )
        assert bare.out_of_bound is None
        with pytest.raises(ValueError, match="carries no out_of_bound mask"):
            from_window(bare)


class TestArtefactWindow:
    def test_shape_mismatch_rejected(self) -> None:
        with pytest.raises(ValueError, match="share shape"):
            ArtefactWindow(
                valid_mask=np.ones((4, 3), dtype=bool),
                out_of_bound=np.zeros((4, 2), dtype=bool),
                roster_width=3,
            )

    def test_non_2d_rejected(self) -> None:
        with pytest.raises(ValueError, match="2-D"):
            ArtefactWindow(
                valid_mask=np.ones((4,), dtype=bool),
                out_of_bound=np.zeros((4,), dtype=bool),
                roster_width=1,
            )


class TestFeature:
    def test_closed_form(self) -> None:
        # 4 seconds × 2 eggs. Construct a known mask.
        vm = np.array(
            [[1, 1], [1, 0], [0, 0], [1, 1]],
            dtype=bool,
        )
        # out_of_bound: one flagged non-null cell.
        oob = np.array(
            [[0, 1], [0, 0], [0, 0], [0, 0]],
            dtype=bool,
        )
        feat = data_handling_feature(
            ArtefactWindow(valid_mask=vm, out_of_bound=oob, roster_width=vm.shape[1])
        )
        # missing rate: 3 null cells of 8 -> 0.375.
        assert feat[0] == pytest.approx(3 / 8)
        # oob rate: 1 flagged of 5 non-null -> 0.2.
        assert feat[1] == pytest.approx(1 / 5)
        # churn: column transitions across 4 seconds.
        # egg0: 1,1,0,1 -> |Δ| = 0+1+1 = 2; egg1: 1,0,0,1 -> 1+0+1 = 2; total 4.
        # mean active per second: (2+1+0+2)/4 = 1.25; denom = 4*1.25 = 5; churn = 4/5.
        assert feat[2] == pytest.approx(4 / 5)

    def test_all_present_window_is_null_feature(self) -> None:
        vm = np.ones((10, 4), dtype=bool)
        oob = np.zeros((10, 4), dtype=bool)
        feat = data_handling_feature(
            ArtefactWindow(valid_mask=vm, out_of_bound=oob, roster_width=vm.shape[1])
        )
        np.testing.assert_allclose(feat, [0.0, 0.0, 0.0])

    def test_fully_offline_window_is_total_missingness_and_no_churn(self) -> None:
        # A window in which no egg reported at all — a total-dropout window, the
        # archive artefact §6.9.4 exists to notice. Mean active-egg count is 0, so
        # the churn denominator is 0 and the `denom > 0` guard is what stops the
        # division. The previous fixtures were all at least partly online, so the
        # guard was never reached: loosening it to `denom >= 0` (or `> -1`) raised
        # ZeroDivisionError on this window and no test saw it.
        vm = np.zeros((6, 3), dtype=bool)
        oob = np.zeros((6, 3), dtype=bool)
        feat = data_handling_feature(
            ArtefactWindow(valid_mask=vm, out_of_bound=oob, roster_width=vm.shape[1])
        )
        # 100% missing; no non-null trial to flag; no online↔offline transition.
        np.testing.assert_allclose(feat, [1.0, 0.0, 0.0])


class TestLockedConstants:
    def test_default_alpha_is_the_registered_per_test_level(self) -> None:
        # Literal pin, not a symbolic one: pre-reg §6.9.4 "Decision rule. Two-sided,
        # per-test α = 0.05 (family-wise treatment via §7.7)", and §9.4 sizes the
        # battery's power "≥ 80% power at α = 0.05". A test that only compared
        # against DEFAULT_ALPHA would move with the constant. Same pinning as
        # tests/controls/runners/test_xor_ablation.py for the §6.8 α.
        assert DEFAULT_ALPHA == 0.05


# ---------------------------------------------------------------------------
# The test: null pole and the §9.4 positive control
# ---------------------------------------------------------------------------


class TestRunTimingArchive:
    def test_artefact_free_is_null(self) -> None:
        # Event and baseline drawn from the same artefact-free distribution:
        # the joint MMD does not reject (Type-I).
        ev = _null_windows(16, seed0=100)
        bl = _null_windows(20, seed0=500)
        result = run_timing_archive_test(ev, bl, B=500, seed=42, exploratory_reason=_SUB_FLOOR)
        assert isinstance(result, TimingArchiveResult)
        assert result.control_id == CONTROL_ID
        assert result.rejected is False
        assert result.joint_linear_p > 0.05
        assert result.n_event_windows == 16
        assert result.n_baseline_windows == 20

    def test_event_correlated_injection_rejects(self) -> None:
        # §9.4 positive control: inject event-correlated missingness/oob into the
        # EVENT windows only -> the joint MMD rejects (the statistic fires when
        # archive artefacts really track events).
        ev = _null_windows(16, seed0=100)
        bl = _null_windows(20, seed0=500)
        ev_injected = inject_event_correlated_missingness(
            ev, extra_missing_rate=0.15, extra_out_of_bound_rate=0.02, seed=7
        )
        result = run_timing_archive_test(
            ev_injected, bl, B=500, seed=42, exploratory_reason=_SUB_FLOOR
        )
        assert result.rejected is True
        assert result.joint_linear_p < 0.05
        # All three coordinates are lifted by the injection; the event means
        # exceed the baseline means on every metric.
        for i in range(3):
            assert result.event_metric_means[i] > result.baseline_metric_means[i]
        # The out-of-bound rare-event diagnostic shows an elevated event rate.
        diag = result.out_of_bound_diagnostic
        assert diag["rate_ratio"] is not None
        assert diag["rate_ratio"] > 1.0

    def test_per_metric_breakdown_present(self) -> None:
        ev = _null_windows(12, seed0=1)
        bl = _null_windows(12, seed0=900)
        result = run_timing_archive_test(ev, bl, B=300, seed=3, exploratory_reason=_SUB_FLOOR)
        assert len(result.per_metric_p) == 3
        assert all(0.0 < p <= 1.0 for p in result.per_metric_p)
        assert set(result.criterion["per_metric"]) == set(METRIC_NAMES)

    def test_determinism_under_seed(self) -> None:
        ev = _null_windows(10, seed0=1)
        bl = _null_windows(10, seed0=900)
        a = run_timing_archive_test(ev, bl, B=400, seed=11, exploratory_reason=_SUB_FLOOR)
        b = run_timing_archive_test(ev, bl, B=400, seed=11, exploratory_reason=_SUB_FLOOR)
        assert a.joint_linear_p == b.joint_linear_p
        assert a.joint_rbf_p == b.joint_rbf_p
        assert a.per_metric_p == b.per_metric_p

    def test_too_few_windows_rejected(self) -> None:
        ev = _null_windows(1, seed0=1)
        bl = _null_windows(5, seed0=900)
        with pytest.raises(ValueError, match="≥2 event and ≥2 baseline"):
            run_timing_archive_test(ev, bl, B=100, exploratory_reason=_SUB_FLOOR)

    def test_one_baseline_window_rejected(self) -> None:
        # The mirror of the case above. Only the *event* side of the `or` was ever
        # exercised, so the baseline half of the guard could be dropped entirely
        # (`< 2` → `< 1`) without a failure — and m = 1 makes the unbiased MMD²'s
        # 1/(m(m-1)) term a division by zero.
        with pytest.raises(ValueError, match="≥2 event and ≥2 baseline"):
            run_timing_archive_test(
                _null_windows(5, seed0=1),
                _null_windows(1, seed0=900),
                B=100,
                exploratory_reason=_SUB_FLOOR,
            )

    def test_sub_floor_b_is_rejected_without_a_reason(self) -> None:
        """§6.9.4 is a PRIMARY battery test, so the B floor applies to it.

        Found by the 2026-08-27 `mmd/` review (F2, second instance). The default was already
        `B = B_PREREG`; what was missing was anything stopping a caller from lowering it.
        §6.9 "Battery composition" names §6.9.1–§6.9.4 and §6.9.9 as the five primary tests,
        "reported with equal prominence to the §6.1–§6.7 headline tests", and §6.9.4 is the
        sole trigger for Outcome 10 — so a floored p-value here reaches a reported outcome.
        """
        with pytest.raises(ProtocolViolationError):
            run_timing_archive_test(
                _null_windows(4, seed0=1), _null_windows(4, seed0=900), B=200, seed=1
            )

    def test_two_windows_per_side_is_the_smallest_legal_run(self) -> None:
        # The docstring's stated minimum ("≥ 2 on each side — the unbiased MMD²
        # needs n, m ≥ 2"). Every other fixture uses 6–20 windows a side, which
        # cannot tell `< 2` from `<= 2` or from `< 3`: the guard could have been
        # tightened to reject its own documented minimum and nothing would fail.
        result = run_timing_archive_test(
            _null_windows(2, seed0=100),
            _null_windows(2, seed0=500),
            B=50,
            seed=5,
            exploratory_reason=_SUB_FLOOR,
        )
        assert result.n_event_windows == 2
        assert result.n_baseline_windows == 2
        assert 0.0 < result.joint_linear_p <= 1.0

    def test_alpha_outside_the_open_unit_interval_rejected(self) -> None:
        # α = 1.0 and α = 0.0 are the tightest violating values: the interval is
        # open at both ends, so a bound that had loosened to `< 1.1` still rejects
        # a far-away 1.5 and only a boundary value locates it.
        ev, bl = _null_windows(4, seed0=1), _null_windows(4, seed0=900)
        for bad in (1.0, 0.0):
            with pytest.raises(ValueError, match="alpha must lie in"):
                run_timing_archive_test(ev, bl, alpha=bad, B=50, exploratory_reason=_SUB_FLOOR)

    def test_permutation_count_floor(self) -> None:
        # B = 1 is the documented floor and must run; B = 0 must not. (Unit-test
        # scale only — CLAUDE.md's B ≥ 10,000 prohibition governs pre-registered
        # runs, and the default here is the locked B_PREREG.)
        ev, bl = _null_windows(4, seed0=1), _null_windows(4, seed0=900)
        result = run_timing_archive_test(ev, bl, B=1, seed=5, exploratory_reason=_SUB_FLOOR)
        assert result.B == 1
        with pytest.raises(ValueError, match="B must be ≥ 1"):
            run_timing_archive_test(ev, bl, B=0, exploratory_reason=_SUB_FLOOR)

    def test_rejection_is_strict_at_alpha(self) -> None:
        # §6.9.4's rule is "reject iff p < alpha", strictly. Permutation p-values
        # live on the (1 + k)/(B + 1) lattice, so no fixed α ever lands on one and
        # `<` cannot be told from `<=` by a fixture that just picks α = 0.05. Read
        # the p-value off a run, then re-run with α set to exactly that value: the
        # strict rule must *not* reject.
        ev, bl = _null_windows(6, seed0=100), _null_windows(6, seed0=500)
        observed = run_timing_archive_test(ev, bl, B=200, seed=1, exploratory_reason=_SUB_FLOOR)
        p = observed.joint_linear_p
        assert p == pytest.approx((1 + round(p * 201 - 1)) / 201)  # on the lattice
        at_p = run_timing_archive_test(
            ev, bl, B=200, seed=1, alpha=p, exploratory_reason=_SUB_FLOOR
        )
        assert at_p.joint_linear_p == p
        assert at_p.rejected is False
        assert at_p.verdict.startswith("not supported")
        # …and a hair above it does reject, so the test is not passing vacuously.
        just_above = run_timing_archive_test(
            ev, bl, B=200, seed=1, alpha=p + 1e-9, exploratory_reason=_SUB_FLOOR
        )
        assert just_above.rejected is True


class TestInjectionValidation:
    def test_extra_missing_rate_range(self) -> None:
        ev = _null_windows(2, seed0=1)
        with pytest.raises(ValueError, match="extra_missing_rate"):
            inject_event_correlated_missingness(ev, extra_missing_rate=1.5)

    def test_rate_bounds_are_half_open_at_one(self) -> None:
        # Both rates are documented as lying in [0, 1). 1.0 is the tightest
        # violating value; the existing 1.5 fixture leaves the upper bound free to
        # drift (a bound loosened to `< 1.1` still rejects 1.5). The out-of-bound
        # rate had no range test at all.
        ev = _null_windows(2, seed0=1)
        with pytest.raises(ValueError, match="extra_missing_rate"):
            inject_event_correlated_missingness(ev, extra_missing_rate=1.0)
        with pytest.raises(ValueError, match="extra_out_of_bound_rate"):
            inject_event_correlated_missingness(
                ev, extra_missing_rate=0.0, extra_out_of_bound_rate=1.0
            )

    def test_out_of_bound_injection_hits_the_requested_rate(self) -> None:
        # The §9.4 positive control's second arm. With no extra missingness, every
        # non-null cell is flagged independently with probability p, so the
        # resulting out-of-bound rate is p up to binomial noise (3 × 120 × 8 =
        # 2,880 cells at p = 0.25 ⇒ sd ≈ 0.008). The existing control only asserted
        # "event mean > baseline mean", which 0.75 satisfies as happily as 0.25 —
        # so flipping the comparison (`<` → `>`), or disabling the whole injection
        # (`> 0.0` → `< 0.0`, leaving the ambient 0.001 rate), passed.
        clean = [
            ArtefactWindow(
                valid_mask=np.ones((120, 8), dtype=bool),
                out_of_bound=np.zeros((120, 8), dtype=bool),
                roster_width=8,
            )
            for _ in range(3)
        ]
        injected = inject_event_correlated_missingness(
            clean, extra_missing_rate=0.0, extra_out_of_bound_rate=0.25, seed=3
        )
        rates = np.array([data_handling_feature(w)[1] for w in injected])
        assert float(rates.mean()) == pytest.approx(0.25, abs=0.04)
        # Missingness is untouched when only out-of-bound flags are injected.
        assert all(float(data_handling_feature(w)[0]) == 0.0 for w in injected)

    def test_injection_is_driven_by_its_seed(self) -> None:
        # CLAUDE.md: one reproducibility seed, and everything random flows through
        # it. Two calls at the same seed must agree and two at different seeds must
        # not — the existing fixtures pass a seed but never vary it, so the
        # argument could be ignored in favour of RNG_SEED (or, with seed=None,
        # replaced by OS entropy) without a failure.
        base = _null_windows(3, seed0=1)

        def _inject(seed: int | None) -> list[ArtefactWindow]:
            return inject_event_correlated_missingness(
                base, extra_missing_rate=0.3, extra_out_of_bound_rate=0.1, seed=seed
            )

        one, one_again, two = _inject(1), _inject(1), _inject(2)
        default, at_rng_seed = _inject(None), _inject(RNG_SEED)
        for a, b in zip(one, one_again, strict=True):
            np.testing.assert_array_equal(a.valid_mask, b.valid_mask)
        assert any(
            not np.array_equal(a.valid_mask, b.valid_mask) for a, b in zip(one, two, strict=True)
        )
        # `seed=None` is documented as deriving from RNG_SEED, not as free-running.
        for a, b in zip(default, at_rng_seed, strict=True):
            np.testing.assert_array_equal(a.valid_mask, b.valid_mask)
            np.testing.assert_array_equal(a.out_of_bound, b.out_of_bound)

    def test_zero_injection_is_identity_on_metrics(self) -> None:
        # extra_missing_rate=0 and extra_oob=0 leaves the masks unchanged.
        ev = _null_windows(3, seed0=1)
        out = inject_event_correlated_missingness(ev, extra_missing_rate=0.0, seed=1)
        for original, injected in zip(ev, out, strict=True):
            np.testing.assert_array_equal(original.valid_mask, injected.valid_mask)
            np.testing.assert_array_equal(original.out_of_bound, injected.out_of_bound)


# ---------------------------------------------------------------------------
# Out-of-bound Poisson diagnostic edge cases
# ---------------------------------------------------------------------------


class TestOutOfBoundDiagnostic:
    def test_no_flags_anywhere_reports_a_ratio_of_about_one(self) -> None:
        """Zero counts are estimable under Haldane-Anscombe, and must not collide.

        This asserted `rate_ratio_ci95 == [None, None]` until 2026-09-07 — which was true,
        and was the defect: `rate_ratio` was gated on a non-zero baseline rate, so **no
        flags anywhere** and **every flag in the event arm** both reported `None`, byte
        for byte. The strongest archive-corruption evidence the metric can carry collided
        with the expected state of a rare-event baseline.
        """
        ev = _null_windows(4, seed0=1, p_oob=0.0)
        bl = _null_windows(4, seed0=900, p_oob=0.0)
        result = run_timing_archive_test(ev, bl, B=200, seed=1, exploratory_reason=_SUB_FLOOR)
        diag = result.out_of_bound_diagnostic
        assert diag["event_out_of_bound_count"] == 0
        assert diag["baseline_out_of_bound_count"] == 0
        # Equal exposures and half a count each side -> exactly 1, and the CI covers it.
        assert diag["rate_ratio"] == pytest.approx(1.0, rel=0.05)
        lo, hi = diag["rate_ratio_ci95"]
        assert lo is not None and lo < 1.0 < hi

    def test_all_flags_in_the_event_arm_is_distinguishable_from_none_at_all(self) -> None:
        """The collision itself, asserted directly. Both halves are needed.

        Measured before the fix: 450 flags entirely in the event arm and no flags anywhere
        both gave `rate_ratio=None, ci=(None, None)`, `np.array_equal` on the reported
        diagnostic -> True.
        """
        flagged = [_flagged_window(300, 10, [(i, 0) for i in range(150)]) for _ in range(3)]
        clean = [_flagged_window(300, 10, []) for _ in range(3)]
        all_event = _out_of_bound_diagnostic(flagged, clean)
        none_at_all = _out_of_bound_diagnostic(clean, clean)
        assert all_event["rate_ratio"] != none_at_all["rate_ratio"]
        assert all_event["rate_ratio"] > 100.0
        assert all_event["rate_ratio_ci95"][0] > 1.0, (
            "the strongest event-side evidence must exclude a ratio of 1 from below"
        )
        assert none_at_all["rate_ratio"] == pytest.approx(1.0, rel=0.05)

    @pytest.mark.parametrize(("k_e", "k_b"), [(4, 2), (3, 1), (1, 2)])
    def test_poisson_log_ci_matches_the_published_closed_form(self, k_e: int, k_b: int) -> None:
        # §6.9.4 "Reporting": the out-of-bound total is reported as a rate ratio
        # with a Poisson CI. The docstring names the method — exp(log RR ± 1.96
        # √(1/k_e + 1/k_b)) — which has an exact closed form, so it is checked by
        # hand here rather than by a tolerance around a recorded number. Every
        # existing assertion on this diagnostic was an inequality (`rate_ratio >
        # 1.0`) or a None-check, which is why dropping the √, turning either
        # reciprocal into a product, or moving the 1.96 all survived.
        #
        # k_b = 1 is deliberate in the second case: `1.0 / k_b` and `1.0 * k_b`
        # coincide there, so that row pins the *k_b = 1* boundary of the CI guard
        # instead (a guard tightened to `k_b > 1` would report no CI at all), and
        # the k_b = 2 row pins the reciprocal. The third row is its mirror: with
        # k_e = 1 the *event* half of the same guard is at its boundary, which the
        # first two rows leave free to tighten to `k_e > 1` and suppress the CI on
        # every single-flag event set — the sparsest case the diagnostic exists for.
        n_seconds, n_eggs = 4, 2
        cells = [(i, j) for i in range(n_seconds) for j in range(n_eggs)]
        ev = [
            _flagged_window(n_seconds, n_eggs, cells[:k_e]),
            _flagged_window(n_seconds, n_eggs, []),
        ]
        bl = [
            _flagged_window(n_seconds, n_eggs, cells[:k_b]),
            _flagged_window(n_seconds, n_eggs, []),
        ]
        diag = _out_of_bound_diagnostic(ev, bl)
        exposure = 2 * n_seconds * n_eggs
        assert diag["event_out_of_bound_count"] == k_e
        assert diag["baseline_out_of_bound_count"] == k_b
        assert diag["event_exposure"] == exposure
        assert diag["baseline_exposure"] == exposure
        # Rates are counts over exposure — a consistency identity between the
        # numbers the diagnostic itself reports.
        assert diag["event_rate"] == pytest.approx(k_e / exposure)
        assert diag["baseline_rate"] == pytest.approx(k_b / exposure)
        # Haldane-Anscombe (amendment 2026-09-07): half a count added to each cell, so the
        # ratio is (k_e + ½)/(k_b + ½) on equal exposures, not k_e/k_b.
        assert diag["rate_ratio"] == pytest.approx((k_e + 0.5) / (k_b + 0.5))
        # 1.96 is the standard normal 97.5th percentile; the code carries the
        # rounded literal, so the two agree to ~2e-5 relative.
        assert 1.96 == pytest.approx(1.959963985, abs=5e-5)
        se_log = math.sqrt(1.0 / (k_e + 0.5) + 1.0 / (k_b + 0.5))
        rr = (k_e + 0.5) / (k_b + 0.5)
        lo, hi = diag["rate_ratio_ci95"]
        assert lo == pytest.approx(rr * math.exp(-1.96 * se_log))
        assert hi == pytest.approx(rr * math.exp(1.96 * se_log))
        assert lo < diag["rate_ratio"] < hi
        # The window bootstrap reported alongside it (§6.9.4, amendment 2026-09-07) must be
        # a real interval, not a copy of the Poisson one — the GAP between them is the
        # dispersion diagnostic, and two identical intervals would measure nothing.
        b_lo, b_hi = diag["rate_ratio_ci95_window_bootstrap"]
        assert b_lo is not None and b_hi is not None and b_lo < b_hi

    def test_no_event_flags_against_flagged_baseline_is_a_zero_ratio(self) -> None:
        # k_e = 0 with k_b > 0 is informative — the *absence* of event-window
        # artefacts — and the code reports it as a point estimate of 0.0 with no
        # CI. Nothing exercised this asymmetric corner: every earlier fixture had
        # either both counts positive or both zero. It is also the only input that
        # separates the `rate_e >= 0.0` conjunct from `rate_e > 0.0`, and the only
        # one under which loosening `k_e > 0` (to `>= 0`, to `> -1`, or by turning
        # the `and` chain into an `or`) divides by k_e = 0.
        ev = [_flagged_window(4, 2, []) for _ in range(2)]
        bl = [_flagged_window(4, 2, [(0, 0), (1, 1)]), _flagged_window(4, 2, [(2, 0)])]
        diag = _out_of_bound_diagnostic(ev, bl)
        assert diag["event_out_of_bound_count"] == 0
        # Under Haldane-Anscombe this is estimable and must land BELOW one — the absence
        # of event-side artefacts against a flagged baseline is informative in its own
        # right, and reported it as a bare 0.0 with no interval until 2026-09-07.
        assert 0.0 < diag["rate_ratio"] < 1.0
        assert diag["rate_ratio_ci95"][0] is not None
        assert diag["baseline_out_of_bound_count"] == 3
        # (0 + ½)/(3 + ½) = 1/7 on equal exposures — the closed form, not a recorded value.
        assert diag["rate_ratio"] == pytest.approx(1.0 / 7.0)
        lo, hi = diag["rate_ratio_ci95"]
        assert lo < diag["rate_ratio"] < hi

    def test_flagged_events_against_clean_baseline_has_no_ratio(self) -> None:
        # The other asymmetric corner: the ratio's denominator is zero, so the
        # rate ratio itself is undefined (None) rather than infinite, and no CI.
        ev = [_flagged_window(4, 2, [(0, 0), (1, 1)]), _flagged_window(4, 2, [(2, 0)])]
        bl = [_flagged_window(4, 2, []) for _ in range(2)]
        diag = _out_of_bound_diagnostic(ev, bl)
        assert diag["event_out_of_bound_count"] == 3
        assert diag["baseline_out_of_bound_count"] == 0
        # The mirror of the case above, and the half that was indistinguishable from "no
        # flags anywhere" until 2026-09-07: a zero baseline is the *expected* state of a
        # rare-event metric, so gating the ratio on it suppressed the diagnostic exactly
        # where the event-side evidence is strongest.
        assert diag["rate_ratio"] > 1.0
        assert diag["rate_ratio_ci95"][0] is not None

    def test_flagged_cells_under_a_null_mask_are_not_counted(self) -> None:
        # Exposure is non-null trials, and a null cell carries no flag: a stray
        # out-of-bound bit where valid_mask is False must not enter either the
        # count or the denominator.
        vm = np.ones((4, 2), dtype=bool)
        vm[0, 0] = False
        oob = np.zeros((4, 2), dtype=bool)
        oob[0, 0] = True  # flagged, but the trial is null
        oob[1, 1] = True  # flagged, and real
        w = ArtefactWindow(valid_mask=vm, out_of_bound=oob, roster_width=vm.shape[1])
        diag = _out_of_bound_diagnostic([w], [_flagged_window(4, 2, [(0, 0)])])
        assert diag["event_out_of_bound_count"] == 1
        assert diag["event_exposure"] == 7


class TestTheShareOfEggsSilentThroughAWindow:
    """§6.9.4, Reporting (amendment 2026-12-09, tenth entry): "An egg is silent through a window
    when it is on the window's roster, as item 1 counts the roster, and delivers no trial in it: no
    second of the window holds a non-null trial of it. An egg the error list masks through the
    whole window is silent, as its masked cells are missing in item 1. The share is pooled: the
    number of (window, roster egg) pairs in which the egg is silent, over the number of (window,
    roster egg) pairs." Oracle: those sentences, counted by hand on windows built here."""

    @staticmethod
    def _window(
        n_eggs: int, roster: int, masked: Sequence[int] = (), gap: int | None = None
    ) -> ArtefactWindow:
        """``n_eggs`` on the delivering axis of a ``roster``-egg roster, the eggs ``masked``
        null through every second, egg ``gap`` null through all seconds but one."""
        vm = np.ones((60, n_eggs), dtype=bool)
        for j in masked:
            vm[:, j] = False
        if gap is not None:
            vm[1:, gap] = False
        return ArtefactWindow(valid_mask=vm, out_of_bound=np.zeros_like(vm), roster_width=roster)

    def test_an_egg_off_the_axis_or_masked_throughout_is_silent_and_one_trial_is_not(
        self,
    ) -> None:
        # 2 roster eggs off the delivering axis, 1 masked through the window, 1 with one trial.
        assert silent_eggs(self._window(10, 12, masked=(3,), gap=5)) == (3, 12)
        assert silent_eggs(self._window(12, 12)) == (0, 12)

    def test_the_share_is_pooled_over_window_and_roster_egg_pairs(self) -> None:
        events = [self._window(10, 12), self._window(12, 12, masked=(0,)), self._window(6, 6)]
        baselines = [self._window(9, 10), self._window(20, 20)]
        counts = silent_counts(events, baselines)
        assert counts == SilentCounts(3, 30, 1, 30)
        # Pooled, not the mean of each window's share: (2/12 + 1/12 + 0/6)/3 = 1/12, not 1/10.
        assert counts.report() == {
            "event": {"silent": 3, "roster": 30, "share": 0.1},
            "baseline": {"silent": 1, "roster": 30, "share": 1 / 30},
        }
        assert SilentCounts(0, 0, 0, 5).report()["event"] == {
            "silent": 0,
            "roster": 0,
            "share": None,
        }

    def test_the_result_carries_each_arm_s_counts(self) -> None:
        """Through :func:`run_timing_archive_test`, the test's producer: two event windows
        lose their first egg off the delivering axis, their roster of six kept, so the events hold
        2 silent pairs of 6 × 6 and the baselines none of 8 × 6."""
        ev = _null_windows(6, seed0=100)
        bl = _null_windows(8, seed0=500)
        wider = [
            ArtefactWindow(
                valid_mask=w.valid_mask[:, 1:],
                out_of_bound=w.out_of_bound[:, 1:],
                roster_width=w.roster_width,
            )
            for w in ev[:2]
        ]
        result = run_timing_archive_test(
            [*wider, *ev[2:]], bl, B=99, seed=3, exploratory_reason=_SUB_FLOOR
        )
        assert result.silent_counts == SilentCounts(2, 36, 0, 48)

    def test_pooled_sample_has_zero_mean_and_unit_variance(self) -> None:
        # The defining property of the transform the module documents as a
        # recorded judgment call ("coordinate-standardised on the pooled sample
        # before the joint MMD … without it the statistic is dominated by
        # whichever coordinate has the largest raw variance"). Only that property
        # distinguishes dividing by the pooled sd from multiplying by it, and the
        # end-to-end assertions (null does not reject / injection does) hold under
        # either, because the injection lifts all three coordinates at once.
        event = np.array([[0.10, 0.002, 0.5], [0.20, 0.006, 1.5], [0.30, 0.010, 2.5]])
        baseline = np.array([[0.05, 0.001, 0.1], [0.15, 0.003, 0.3]])
        ev_std, bl_std = _standardise_pooled(event, baseline)
        pooled = np.vstack([ev_std, bl_std])
        np.testing.assert_allclose(pooled.mean(axis=0), np.zeros(3), atol=1e-12)
        np.testing.assert_allclose(pooled.std(axis=0), np.ones(3), atol=1e-12)
        # Standardisation is affine and coordinatewise, so it preserves the
        # ordering within each coordinate — it reweights, it does not reshuffle.
        assert np.all(np.argsort(ev_std[:, 0]) == np.argsort(event[:, 0]))

    def test_zero_variance_coordinate_passes_through_as_zero(self) -> None:
        # A constant coordinate (e.g. no out-of-bound flag anywhere, the common
        # real case) has pooled sd 0; the guard substitutes 1.0 and the numerator
        # is identically 0, so the coordinate lands on 0 rather than dividing by 0.
        event = np.array([[1.0, 7.0], [3.0, 7.0]])
        baseline = np.array([[5.0, 7.0], [7.0, 7.0]])
        ev_std, bl_std = _standardise_pooled(event, baseline)
        np.testing.assert_allclose(ev_std[:, 1], [0.0, 0.0])
        np.testing.assert_allclose(bl_std[:, 1], [0.0, 0.0])


class TestChildSeeds:
    def test_seeds_are_derived_from_rng_seed_and_differ_per_base(self) -> None:
        # The module's seed contract: `seed=None` derives from RNG_SEED (CLAUDE.md's
        # single source of truth) and a supplied seed is actually used. Both existing
        # determinism checks pass the *same* seed twice, so they hold just as well if
        # the argument is discarded — and if `seed=None` fell through to
        # SeedSequence(None) it would draw OS entropy and stop being reproducible.
        assert _child_seeds(None, 5) == _child_seeds(RNG_SEED, 5)
        assert _child_seeds(11, 5) != _child_seeds(12, 5)
        # Five independent streams, one per sub-test.
        seeds = _child_seeds(11, 5)
        assert len(seeds) == 5
        assert len(set(seeds)) == 5

    def test_results_move_with_the_seed(self) -> None:
        # End-to-end counterpart: the permutation p-values must respond to the base
        # seed, which is what makes `test_determinism_under_seed` meaningful rather
        # than vacuous.
        ev, bl = _null_windows(8, seed0=1), _null_windows(8, seed0=900)
        a = run_timing_archive_test(ev, bl, B=300, seed=11, exploratory_reason=_SUB_FLOOR)
        b = run_timing_archive_test(ev, bl, B=300, seed=12, exploratory_reason=_SUB_FLOOR)
        assert a.joint_linear_statistic == pytest.approx(b.joint_linear_statistic)
        assert (a.joint_linear_p, a.joint_rbf_p) != (b.joint_linear_p, b.joint_rbf_p)


# ---------------------------------------------------------------------------
# Real-archive integration (xfail until the archive is restored)
# ---------------------------------------------------------------------------


@pytest.mark.xfail(
    reason=(
        "GCP archive currently under repair as of 2026-05-05 — same reason as "
        "the acquisition/anomaly/Phase-4 xfails. The real §6.9.4 run builds "
        "event + §4.5-matched-baseline windows from the cleaned archive (the "
        "matching is the deferred orchestration layer) and wires the adapter's "
        "out_of_bound mask to the archive's out_of_bound column. xpass once the "
        "archive is restored and a cleaned-parquet subset is materialised under "
        "data/processed/."
    ),
    strict=False,
)
def test_real_archive_timing_archive() -> None:
    parquet_dir = Path(__file__).resolve().parents[2] / "data" / "processed"
    t0 = datetime(2001, 9, 11, 12, 0, tzinfo=timezone.utc)
    from gcpsig.paths.window import build_window

    def _artefact(t_start: datetime) -> ArtefactWindow:
        # `from_window` wires BOTH masks from the archive. This used to build the
        # out_of_bound mask as `np.zeros_like(w.valid_mask)`, on the docstring's since-
        # corrected claim that `Window` did not carry the column — it has since 2026-08-25.
        # That zero-fill would have silently emptied coordinate 2 of a primary test's
        # 3-vector on the first real run (claims lens, 2026-09-01).
        return from_window(build_window(parquet_dir, t_start, 900))

    events = [_artefact(t0 + timedelta(hours=k)) for k in range(2)]
    baselines = [_artefact(t0 + timedelta(days=30 + k)) for k in range(2)]
    result = run_timing_archive_test(
        events, baselines, B=1_000, seed=1, exploratory_reason=_SUB_FLOOR
    )
    assert result.control_id == CONTROL_ID
    assert result.rejected in (True, False)


# ---------------------------------------------------------------------------
# Tier-2 mutation-audit additions
# ---------------------------------------------------------------------------


class TestChurnAtItsShortestWindows:
    """The two guards on the churn coordinate, at the values that decide them.

    ``TestFeature`` uses a 4 × 2 window (churn 4/5), a fully-online 10 × 4 window
    and a fully-offline 6 × 3 window. None of those sits at either guard:

    - ``n_seconds >= 2`` is the "a difference needs two seconds" guard. At
      ``n_seconds = 4`` it is indistinguishable from ``> 2`` or ``>= 3``, and a
      window of exactly two seconds — one online→offline transition, the shortest
      churn there is — would silently report zero churn.
    - ``denom > 0`` protects the division. The fully-offline fixture pins
      ``denom == 0``; nothing pinned ``0 < denom <= 1``, so the guard could tighten
      to ``denom > 1`` and zero out the churn of every window whose
      ``n_seconds × mean_active`` product is one or less.
    """

    def test_two_second_window_counts_its_single_transition(self) -> None:
        # 2 s × 4 eggs, one egg drops out on the second second.
        vm = np.array([[1, 1, 1, 1], [0, 1, 1, 1]], dtype=bool)
        feat = data_handling_feature(
            ArtefactWindow(valid_mask=vm, out_of_bound=np.zeros_like(vm), roster_width=vm.shape[1])
        )
        # transitions = 1; mean active = (4 + 3) / 2 = 3.5; denom = 2 × 3.5 = 7.
        assert feat[2] == pytest.approx(1 / 7)

    def test_churn_denominator_of_exactly_one_still_divides(self) -> None:
        # 2 s × 1 egg, offline for the second second: mean active = 0.5, so
        # denom = 2 × 0.5 = 1.0 exactly — the tightest denominator the guard
        # must still admit.
        vm = np.array([[1], [0]], dtype=bool)
        feat = data_handling_feature(
            ArtefactWindow(valid_mask=vm, out_of_bound=np.zeros_like(vm), roster_width=vm.shape[1])
        )
        assert feat[0] == pytest.approx(0.5)
        assert feat[2] == pytest.approx(1.0)


class TestInjectionRandomStream:
    """The injector's consumption of the seeded stream, arm by arm.

    ``test_injection_is_driven_by_its_seed`` pins that the seed argument is used
    and that ``None`` routes to :data:`RNG_SEED`, but every one of its calls has
    *both* arms switched on, so the ``extra_out_of_bound_rate > 0.0`` branch is
    never skipped. Relaxing that condition to ``>= 0.0`` — always true, since the
    rate is validated into ``[0, 1)`` — makes the injector draw and discard a full
    ``(n_seconds, n_eggs)`` block per window even with the out-of-bound arm off.
    The *first* window is unaffected, and no coarse statistic on the injected rates
    can see the difference, so the check has to be against the stream itself.

    What this does establish: with the out-of-bound arm off, window ``w`` is
    knocked out by draws ``[w·S, (w+1)·S)`` of a single ``default_rng(seed)``
    stream — one block per window, no hidden consumption. What it does *not*
    establish: that this ordering is the right one. It is a determinism pin, in
    the spirit of ``CLAUDE.md``'s "one reproducibility seed", not a correctness
    oracle for the injection law (that is
    ``test_out_of_bound_injection_hits_the_requested_rate``).
    """

    def test_out_of_bound_arm_off_consumes_one_block_per_window(self) -> None:
        base = _null_windows(3, n_seconds=20, n_eggs=4, seed0=1)
        rate, seed = 0.3, 17
        injected = inject_event_correlated_missingness(
            base, extra_missing_rate=rate, extra_out_of_bound_rate=0.0, seed=seed
        )
        reference = np.random.default_rng(seed)
        for k, (original, got) in enumerate(zip(base, injected, strict=True)):
            knock = reference.random(original.valid_mask.shape) < rate
            np.testing.assert_array_equal(
                got.valid_mask,
                original.valid_mask & ~knock,
                err_msg=f"window {k} was not knocked out by its own block of draws",
            )
        # Not vacuous: the injection actually removed cells.
        assert injected[0].valid_mask.sum() < base[0].valid_mask.sum()


class TestSubTestSeedRouting:
    """Each of the five sub-tests must get its own permutation stream.

    The module commits to this in the source ("Five deterministic child seeds:
    joint-linear, joint-rbf, and one per metric") and
    ``TestChildSeeds`` pins that :func:`_child_seeds` *produces* five distinct
    seeds — but nothing checked that the five are then handed out one apiece.
    Any index could be duplicated (joint-linear reading ``seeds[1]``, say) and
    every existing assertion still holds: the p-values remain deterministic,
    still move with the base seed, and still have the right null/alternative
    behaviour. The consequence of a duplicate is that the RBF robustness arm
    would be evaluated against the *same* permutation assignment as the linear
    headline, so it would stop being an independent robustness check.

    Spying on ``permutation_test`` is deliberate: the routing is only observable
    at that seam, and the alternative (pinning a recorded p-value per sub-test)
    would be an implementation-recorded oracle.
    """

    def test_five_distinct_child_seeds_are_handed_out_in_order(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from gcpsig.alternatives import timing_archive as _ta
        from gcpsig.mmd import permutation_test as _real

        seen: list[int] = []

        def _spy(*args: object, **kwargs: object) -> object:
            seen.append(int(kwargs["seed"]))  # type: ignore[call-overload]
            return _real(*args, **kwargs)  # type: ignore[arg-type]

        monkeypatch.setattr(_ta, "permutation_test", _spy)
        run_timing_archive_test(
            _null_windows(4, seed0=1),
            _null_windows(4, seed0=900),
            B=20,
            seed=11,
            exploratory_reason=_SUB_FLOOR,
        )
        assert seen == _child_seeds(11, 5), (
            "the five sub-tests must consume the five child seeds one apiece, in "
            "the documented order (joint-linear, joint-rbf, then one per metric)"
        )


class TestMutationSurvivorsFromThe20260901Campaign:
    """Gaps the §6.9 campaign found: 18 timing survivors, 9 of them real.

    §6.9.4 is a **primary** test and the sole trigger for Outcome 10, so an unpinned
    line here is worth more than the same line elsewhere in the battery.
    """

    def test_the_recorded_seed_is_the_seed_actually_used(self) -> None:
        """`seed is None` → `is not None` survived, and it is a provenance defect.

        `int(RNG_SEED if seed is None else seed)` becomes `int(RNG_SEED if seed is not
        None else seed)`: every explicit seed is then echoed as `RNG_SEED`, and the
        default path raises `TypeError: int(None)`. Both halves went unnoticed because no
        test read `config_echo["seed"]` and no test called this function without a seed.

        The echoed seed is the only record of which stream produced a reported §6.9.4
        p-value. A wrong one does not fail anything — it makes the result unreproducible
        while looking reproducible, which is worse.
        """
        ev, bl = _null_windows(12, seed0=3), _null_windows(12, seed0=4)
        explicit = run_timing_archive_test(ev, bl, B=64, seed=1234, exploratory_reason=_SUB_FLOOR)
        assert explicit.config_echo["seed"] == 1234, "an explicit seed must be echoed as itself"

        defaulted = run_timing_archive_test(ev, bl, B=64, exploratory_reason=_SUB_FLOOR)
        assert defaulted.config_echo["seed"] == RNG_SEED, (
            "the default path must echo the project seed, and must not raise"
        )

    def test_b_below_one_is_rejected(self) -> None:
        """`B < 1` → `B < 0` survived: nothing tested the floor's own boundary.

        `require_prereg_permutations` enforces the pre-registered B ≥ 10,000 separately;
        this guard is what keeps a *unit-test* call from reaching the permutation core
        with a degenerate B and getting a p-value of 1/1 back.

        **What it does not establish:** which of the two guards fired. `permutation_test`
        rejects B = 0 with the same exception class, so the §6.9.4 entry guard is
        behaviourally redundant and its mutant is adjudicated *equivalent*, not surviving.
        Distinguishing them would mean asserting message wording, which CLAUDE.md forbids.
        This test pins the contract that matters to a caller: B = 0 is refused.
        """
        ev, bl = _null_windows(8, seed0=3), _null_windows(8, seed0=4)

        # `exploratory_reason` is mandatory here, and its absence is the point. Without it
        # the B ≥ 10,000 floor gate raises ProtocolViolationError — a ValueError subclass —
        # before `B < 1` is ever reached, and the test passes having exercised a different
        # guard entirely. That is §2.5 of `docs/testing_instructions.md` in its exact shape.
        with pytest.raises(ValueError) as exc:
            run_timing_archive_test(ev, bl, B=0, exploratory_reason=_SUB_FLOOR)
        assert not isinstance(exc.value, ProtocolViolationError), (
            "the floor gate fired, not the B < 1 guard this test is for"
        )

    def test_config_echo_reports_the_standardisation_the_code_performs(self) -> None:
        """`"standardised": True` was a literal beside an unconditional call."""
        ev, bl = _null_windows(10, seed0=3), _null_windows(10, seed0=4)
        result = run_timing_archive_test(ev, bl, B=64, seed=7, exploratory_reason=_SUB_FLOOR)
        assert result.config_echo["standardised"] is STANDARDISED

    def test_artefact_window_is_immutable_and_not_comparable(self) -> None:
        """`frozen=True, eq=False` survived both flips, and `eq=False` is load-bearing.

        `eq=True` would synthesize an `__eq__` comparing numpy arrays, so `w1 == w2`
        raises "truth value of an array is ambiguous" — at whatever call site first tries
        it, which for a container of windows could be an `in` test far from here.
        """
        params = ArtefactWindow.__dataclass_params__  # type: ignore[attr-defined]
        assert params.frozen is True
        assert params.eq is False
        w = _flagged_window(4, 3, ())
        assert (w == _flagged_window(4, 3, ())) is False, "identity comparison only"

    def test_result_is_immutable(self) -> None:
        assert TimingArchiveResult.__dataclass_params__.frozen is True  # type: ignore[attr-defined]


class TestDegenerateWindowShapes:
    """The `if n_seconds` / `if n_cells` fall-backs in :func:`data_handling_feature`.

    Found by the 2026-09-01 campaign: two mutants on the zero-second fall-back survived
    because no test ever built a window with no seconds in it. The guard is live — the
    dataclass validates rank and shape agreement, not extent — and without it
    `vm.sum(axis=1).mean()` is a mean over an empty axis, which returns NaN and warns.
    A NaN churn coordinate propagates into the §6.9.4 3-vector and out the other side as
    a NaN statistic, which is the failure mode the `mmd/` round's non-finite guard was
    added for. Better not to produce one.
    """

    def test_a_zero_second_window_yields_finite_zeros(self) -> None:
        empty = ArtefactWindow(
            valid_mask=np.zeros((0, 6), dtype=bool),
            out_of_bound=np.zeros((0, 6), dtype=bool),
            roster_width=6,
        )
        feat = data_handling_feature(empty)
        assert feat.shape == (3,)
        assert np.all(np.isfinite(feat)), f"degenerate window produced {feat}"
        assert np.array_equal(feat, np.zeros(3))

    def test_a_one_second_window_reports_no_churn(self) -> None:
        """The discriminating case for the `else: transitions = 0` branch.

        The zero-second test above does not reach it: at `n_seconds == 0` the churn
        denominator is 0, so the guarded division returns 0.0 whatever `transitions`
        holds, and both `transitions = 1` / `= -1` mutants survive it. At `n_seconds == 1`
        the denominator is the active-egg count, so a nonzero `transitions` leaks straight
        into a reported churn — 1/3 here instead of 0.

        One second cannot contain a transition (a difference needs two samples), so 0 is
        the correct value and not merely a convenient one. Recorded because my first
        attempt at this test picked the degenerate shape that *looked* extreme rather than
        the one that discriminates — testing_instructions.md §2.7, the experiment run where
        the cause could not appear.
        """
        vm = np.ones((1, 3), dtype=bool)
        feat = data_handling_feature(
            ArtefactWindow(valid_mask=vm, out_of_bound=np.zeros_like(vm), roster_width=vm.shape[1])
        )
        assert feat[2] == 0.0, f"a one-second window cannot have churn; got {feat[2]}"

    def test_an_empty_roster_is_refused_not_reported_as_clean(self) -> None:
        """The case the 2026-09-02 roster fix did NOT reach, found by Angle A on 2026-09-07.

        With `roster_width == 0` every coordinate's denominator is 0 and each falls back to
        its healthiest value, so a window whose archive delivered *nothing* returned
        `[0, 0, 0]` — byte-identical to a perfect 10-egg window. Measured end to end: 24
        such event windows against clean baselines gave joint p = 1.0000, `rejected = False`,
        against p = 0.0020 for the 5-of-10-silent case the fix does catch. That is the same
        signature the roster fix was written to remove, surviving in the extreme case
        because the roster it divides by is itself empty.

        This test previously asserted `np.all(np.isfinite(feat))` — true of the wrong
        answer, which is why the gap outlived the round that closed its sibling.
        """
        empty = ArtefactWindow(
            valid_mask=np.zeros((120, 0), dtype=bool),
            out_of_bound=np.zeros((120, 0), dtype=bool),
            roster_width=0,
        )
        with pytest.raises(ValueError):
            data_handling_feature(empty)

    def test_a_total_outage_window_is_refused_at_the_production_seam(self) -> None:
        """`build_window`'s `df.empty` branch returns `roster_egg_ids=()` — a real path.

        `from_window` rejected `None` (unknown roster) but accepted `()` (a roster measured
        to be empty), which is exactly the total-outage window. Both are now refused, for
        different reasons stated in the message.
        """
        total_outage = Window(
            t_start=datetime(2001, 1, 1, tzinfo=timezone.utc),
            duration_seconds=900,
            egg_ids=(),
            trial_sums=np.zeros((900, 0), dtype=np.float32),
            valid_mask=np.zeros((900, 0), dtype=bool),
            out_of_bound=np.zeros((900, 0), dtype=bool),
            roster_egg_ids=(),
        )
        with pytest.raises(ValueError):
            from_window(total_outage)

    def test_a_partial_outage_is_still_measured_not_refused(self) -> None:
        """The refusal must not swallow the case the roster fix exists to catch."""
        vm = np.ones((900, 5), dtype=bool)
        feat = data_handling_feature(
            ArtefactWindow(valid_mask=vm, out_of_bound=np.zeros_like(vm), roster_width=10)
        )
        assert feat[0] == pytest.approx(0.5)


def test_standardisation_is_unconditional_per_prereg() -> None:
    """A literal pin, not `is STANDARDISED` — the echo test moves with the constant.

    §6.9.4 standardises the 3-vector before the MMD; the three metrics are a rate, a rate
    and a ratio on wholly different scales, so an unstandardised linear kernel is dominated
    by whichever is largest. The flag flipping to False would be a protocol change.
    Same pinning discipline as `TestLockedConstants` above, and for the same reason: the
    campaign killed the echo mutant but not the constant's own, precisely because the only
    assertion on it was symbolic.
    """
    assert STANDARDISED is True


class TestRosterDenominator:
    """§6.9.4 item 1's denominator is the roster, not the delivering-egg axis.

    Amendment 2026-09-02. The distinction is the whole of this coordinate's ability to see
    whole-egg outage — the artefact §6.9.4's own candidate mechanism names first ("network
    congestion, packet loss, irregular trial delivery"), and this is a PRIMARY test and the
    sole trigger for Outcome 10.
    """

    @staticmethod
    def _w(delivering: int, roster: int) -> ArtefactWindow:
        vm = np.ones((900, delivering), dtype=bool)
        return ArtefactWindow(valid_mask=vm, out_of_bound=np.zeros_like(vm), roster_width=roster)

    def test_whole_egg_outage_raises_the_missing_trial_rate(self) -> None:
        """Measured before the fix: both of these returned a byte-identical [0, 0, 0]."""
        perfect = data_handling_feature(self._w(10, 10))
        outage = data_handling_feature(self._w(5, 10))
        assert perfect[0] == pytest.approx(0.0)
        assert outage[0] == pytest.approx(0.5), (
            f"5 of 10 eggs silent must read as half the roster missing; got {outage[0]}"
        )
        assert not np.array_equal(perfect, outage)

    def test_a_silent_egg_is_not_the_same_as_a_smaller_network(self) -> None:
        """The discriminating pair: same delivering width, different roster.

        This is what the delivering-egg denominator could not express — a genuinely 5-egg
        network reports no missingness, while a 10-egg network with 5 silent reports 0.5.
        """
        genuinely_small = data_handling_feature(self._w(5, 5))
        half_silent = data_handling_feature(self._w(5, 10))
        assert genuinely_small[0] == pytest.approx(0.0)
        assert half_silent[0] == pytest.approx(0.5)

    def test_the_test_detects_event_correlated_whole_egg_outage(self) -> None:
        """End to end. Measured before the fix: p = 1.0000, `rejected = False`."""
        ev = [self._w(8, 10) for _ in range(24)]
        bl = [self._w(10, 10) for _ in range(24)]
        result = run_timing_archive_test(ev, bl, B=500, seed=7, exploratory_reason=_SUB_FLOOR)
        assert result.rejected, (
            f"20% event-correlated whole-egg loss went undetected; p = {result.joint_linear_p}"
        )

    def test_from_window_refuses_a_window_with_no_roster(self) -> None:
        """A hand-built `Window` has no archive to read a roster from, so it must not guess.

        Falling back to the delivering-egg axis is precisely the defect; a guard that
        silently substitutes it would restore the defect for every non-`build_window` caller.
        """
        vm = np.ones((20, 2), dtype=bool)
        w = Window(
            t_start=datetime(2001, 1, 1, tzinfo=timezone.utc),
            duration_seconds=20,
            egg_ids=(1, 2),
            trial_sums=np.full((20, 2), 100.0),
            valid_mask=vm,
            out_of_bound=np.zeros_like(vm),
        )
        with pytest.raises(ValueError, match="roster"):
            from_window(w)

    def test_roster_narrower_than_the_delivering_axis_is_rejected(self) -> None:
        """Every egg that delivered a trial is on the roster by construction."""
        vm = np.ones((10, 4), dtype=bool)
        with pytest.raises(ValueError):
            ArtefactWindow(valid_mask=vm, out_of_bound=np.zeros_like(vm), roster_width=3)


class TestTheSection8ArmIsRefused:
    """`Window.without_out_of_bound()` cannot feed §6.9.4 — coordinate 2 would be a constant.

    §8 specifies the excluded arm as a standard report and §6.9 gives battery primaries
    "equal prominence", so running §6.9.4 on it is a live reading, not a misuse. The arm
    retains the flags but clears them from `valid_mask`, so `oob & vm` is empty *by
    construction*: measured, the primary arm gave [0.0, 0.019583, 0.0] and the §8 arm
    [0.019583, 0.0, 0.039666] — the excluded trials migrating into coordinate 1 while
    coordinate 2 went to a structural zero. Amendment 2026-09-02.
    """

    def test_from_window_refuses_the_excluded_arm(self) -> None:
        r = np.random.default_rng(0)
        vm = np.ones((900, 8), dtype=bool)
        w = Window(
            t_start=datetime(2001, 1, 1, tzinfo=timezone.utc),
            duration_seconds=900,
            egg_ids=tuple(range(1, 9)),
            trial_sums=(100.0 + r.normal(size=(900, 8))).astype(np.float32),
            valid_mask=vm,
            out_of_bound=r.random((900, 8)) < 0.02,
            roster_egg_ids=tuple(range(1, 9)),
        )
        assert from_window(w).out_of_bound.any(), "the primary arm must still work"
        with pytest.raises(ValueError, match="§8"):
            from_window(w.without_out_of_bound())

    def test_the_marker_survives_the_copy(self) -> None:
        """`out_of_bound_excluded` is what the guard reads, so it must be set and carried."""
        vm = np.ones((10, 2), dtype=bool)
        w = Window(
            t_start=datetime(2001, 1, 1, tzinfo=timezone.utc),
            duration_seconds=10,
            egg_ids=(1, 2),
            trial_sums=np.full((10, 2), 100.0, dtype=np.float32),
            valid_mask=vm,
            out_of_bound=np.zeros_like(vm),
            roster_egg_ids=(1, 2),
        )
        assert w.out_of_bound_excluded is False
        assert w.without_out_of_bound().out_of_bound_excluded is True


class TestSection94WholeEggInjectionArm:
    """§9.4's second injection arm (amendment 2026-09-02): both arms must clear the gate."""

    @staticmethod
    def _clean(n: int) -> list[ArtefactWindow]:
        vm = np.ones((900, 10), dtype=bool)
        return [
            ArtefactWindow(valid_mask=vm.copy(), out_of_bound=np.zeros_like(vm), roster_width=10)
            for _ in range(n)
        ]

    def test_the_whole_egg_arm_removes_eggs_from_the_column_axis(self) -> None:
        """The geometry, not the dose: the egg leaves the axis, the roster width does not."""
        injected = inject_event_correlated_missingness(
            self._clean(20), extra_missing_rate=0.0, extra_whole_egg_outage_rate=0.3, seed=11
        )
        widths = {w.valid_mask.shape[1] for w in injected}
        assert widths != {10}, f"no egg was ever removed: {widths}"
        assert all(w.roster_width == 10 for w in injected), "the roster must not shrink with it"

    def test_the_outage_rate_is_the_rate_requested(self) -> None:
        """The dose, not just the geometry.

        `draws < rate` survived mutation to `draws > rate` — which silences 1 − rate of the
        eggs instead of rate — because the sibling test above only asks whether *some* egg
        was removed, which is true under both. 200 windows × 10 eggs at rate 0.25 gives a
        binomial standard error of ~0.010, so ±0.04 is four SEs: wide enough not to be
        flaky, far too tight to admit 0.75.
        """
        n_win, n_eggs, rate = 200, 10, 0.25
        injected = inject_event_correlated_missingness(
            self._clean(n_win), extra_missing_rate=0.0, extra_whole_egg_outage_rate=rate, seed=5
        )
        removed = sum(n_eggs - w.valid_mask.shape[1] for w in injected)
        observed = removed / (n_win * n_eggs)
        assert observed == pytest.approx(rate, abs=0.04), (
            f"requested a {rate} whole-egg outage rate, observed {observed}"
        )

    def test_the_whole_egg_arm_is_detected(self) -> None:
        ev = inject_event_correlated_missingness(
            self._clean(24), extra_missing_rate=0.0, extra_whole_egg_outage_rate=0.2, seed=3
        )
        result = run_timing_archive_test(
            ev, self._clean(24), B=500, seed=7, exploratory_reason=_SUB_FLOOR
        )
        assert result.rejected, f"the whole-egg arm went undetected; p = {result.joint_linear_p}"

    def test_the_per_cell_arm_still_works(self) -> None:
        """Regression: the arm that already existed must be unchanged by the new one."""
        ev = inject_event_correlated_missingness(self._clean(24), extra_missing_rate=0.02, seed=3)
        result = run_timing_archive_test(
            ev, self._clean(24), B=500, seed=7, exploratory_reason=_SUB_FLOOR
        )
        assert result.rejected
        assert all(w.valid_mask.shape[1] == 10 for w in ev), (
            "the per-cell arm must preserve every column — that is what distinguishes it"
        )


class TestInjectionRateBounds:
    """Every §9.4 injection rate is bounds-checked, including the newest.

    `extra_whole_egg_outage_rate` was not, until 2026-09-07. Its only use is `> 0.0`, under
    which a negative or NaN rate makes the arm a silent no-op that still reads as an executed
    arm — and the 2026-09-02 amendment requires BOTH arms to clear the ≥ 80% gate, so a
    mistyped rate would record a passed gate for an arm that never fired. Found by Angle A.
    """

    @staticmethod
    def _clean(n: int = 3) -> list[ArtefactWindow]:
        vm = np.ones((120, 10), dtype=bool)
        return [
            ArtefactWindow(valid_mask=vm.copy(), out_of_bound=np.zeros_like(vm), roster_width=10)
            for _ in range(n)
        ]

    # 1.0 + 1e-9 and 1.05 sit just past the bound: without them the bound itself is
    # unpinned and `<= 1.0` can drift to `<= 1.1` unnoticed (mutation survivor,
    # 2026-09-07 — 1.5 and 7.0 are both outside the mutated range too).
    @pytest.mark.parametrize("rate", [-0.5, -1e-9, 1.0 + 1e-9, 1.05, 1.5, 7.0, float("nan")])
    def test_out_of_range_and_nan_are_rejected(self, rate: float) -> None:
        with pytest.raises(ValueError):
            inject_event_correlated_missingness(
                self._clean(), extra_missing_rate=0.0, extra_whole_egg_outage_rate=rate
            )

    def test_one_is_admitted_because_silencing_every_egg_is_meaningful(self) -> None:
        """Closed at 1.0 where the per-cell siblings are open, deliberately.

        Silencing every *egg* is the extreme this arm exists to reach; silencing every *cell*
        leaves no data at all, which is why `extra_missing_rate` stops short of 1.
        """
        injected = inject_event_correlated_missingness(
            self._clean(), extra_missing_rate=0.0, extra_whole_egg_outage_rate=1.0, seed=1
        )
        assert all(w.valid_mask.shape[1] == 0 for w in injected)
        # …and such a window is then refused rather than reported as clean.
        with pytest.raises(ValueError):
            data_handling_feature(
                ArtefactWindow(
                    valid_mask=np.zeros((120, 0), dtype=bool),
                    out_of_bound=np.zeros((120, 0), dtype=bool),
                    roster_width=0,
                )
            )


@pytest.mark.slow
class TestOutOfBoundIntervalCalibration:
    """The two intervals §6.9.4 reports, measured against their nominal rate.

    Amendment 2026-09-07. The Poisson interval's `√(1/k_e + 1/k_b)` is the log rate-ratio
    standard error for *independent* counts, and out-of-bound means |sum − 100| ≥ 45 — about
    6.4σ for Binomial(200, ½) — so essentially every flag is a hardware fault and faults
    persist across seconds. Both intervals are reported precisely so the gap between them
    measures that dispersion, which §6.9.4 already calls informative.

    `test_poisson_log_ci_matches_the_published_closed_form` checks the *formula*. Nothing
    checked whether it covers, which is why 27.7% went unnoticed.
    """

    @staticmethod
    def _window(rng: np.random.Generator, *, overdispersed: bool) -> ArtefactWindow:
        t, e = 300, 10
        vm = np.ones((t, e), dtype=bool)
        oob = np.zeros((t, e), dtype=bool)
        if overdispersed:
            # 20% of windows carry a burst on one egg; the rest carry none. Same mean as
            # the independent arm, variance ~50× larger — clustering ACROSS windows, which
            # is what the Poisson form omits. Clustering *within* a window while keeping
            # the per-window count Poisson does not reproduce this, and my first attempt
            # at this fixture made exactly that mistake.
            if rng.random() < 0.2:
                egg = int(rng.integers(0, e))
                start = int(rng.integers(0, t - 60))
                oob[start : start + 60, egg] = True
        else:
            oob = rng.random((t, e)) < 0.004
        return ArtefactWindow(valid_mask=vm, out_of_bound=oob, roster_width=e)

    def _coverage(self, *, overdispersed: bool, reps: int = 120) -> tuple[float, float, float]:
        """Coverage of the true ratio (= 1) by each interval, plus the observed var/mean."""
        poisson = boot = usable = 0
        counts = []
        for rep in range(reps):
            g = np.random.default_rng(80_000 + rep)
            ev = [self._window(g, overdispersed=overdispersed) for _ in range(8)]
            bl = [self._window(g, overdispersed=overdispersed) for _ in range(8)]
            diag = _out_of_bound_diagnostic(ev, bl)
            counts.append(diag["event_out_of_bound_count"])
            p_ci = diag["rate_ratio_ci95"]
            b_ci = diag["rate_ratio_ci95_window_bootstrap"]
            if p_ci[0] is None or b_ci[0] is None:
                continue
            usable += 1
            poisson += p_ci[0] <= 1.0 <= p_ci[1]
            boot += b_ci[0] <= 1.0 <= b_ci[1]
        c = np.asarray(counts, dtype=float)
        return poisson / usable, boot / usable, float(c.var() / c.mean())

    def test_both_intervals_cover_when_flags_are_independent(self) -> None:
        """The regime the Poisson form assumes: the two must agree, and both hold."""
        poisson, boot, ratio = self._coverage(overdispersed=False)
        assert ratio < 2.0, f"fixture drifted: counts are not Poisson (var/mean={ratio:.1f})"
        assert poisson > 0.85, f"Poisson coverage {poisson:.1%} where its own assumption holds"
        assert boot > 0.85, f"bootstrap coverage {boot:.1%} under independence"

    def test_the_bootstrap_holds_where_the_poisson_interval_does_not(self) -> None:
        """The finding, as a bound. Measured: Poisson 27.7%, bootstrap 95.3%.

        Both halves are asserted. Pinning only the bootstrap would leave the test passing if
        the Poisson interval silently became robust — and the *gap* is the reported
        dispersion diagnostic, so a test that did not require a gap would not defend it.
        """
        poisson, boot, ratio = self._coverage(overdispersed=True)
        assert ratio > 10.0, f"fixture drifted: counts are not overdispersed (var/mean={ratio:.1f})"
        assert boot > 0.85, f"window bootstrap coverage {boot:.1%} under clustering"
        assert poisson < 0.60, (
            f"Poisson coverage {poisson:.1%} under clustering — if this is now high, the "
            "gap between the two intervals no longer measures dispersion and §6.9.4's "
            "reason for reporting both has gone"
        )


class TestWindowBootstrapContract:
    """The interval added on 2026-09-07 had none of its own constants pinned."""

    @staticmethod
    def _w(seed: int, flags: int | None = None) -> ArtefactWindow:
        """Flag counts VARY across windows, so the resampled ratio is near-continuous.

        With a constant count per window every resample gives the same total and the
        bootstrap distribution collapses to a handful of values — under which a shifted
        percentile level lands on the same number and the level cannot be pinned at all.
        Same trap `TestBootstrapCiLevel` guards against in the sibling module.
        """
        r = np.random.default_rng(seed)
        k = int(r.integers(1, 12)) if flags is None else flags
        vm = np.ones((60, 4), dtype=bool)
        oob = np.zeros((60, 4), dtype=bool)
        for i in r.choice(60 * 4, size=k, replace=False):
            oob[int(i) // 4, int(i) % 4] = True
        return ArtefactWindow(valid_mask=vm, out_of_bound=oob, roster_width=4)

    def test_the_level_is_two_and_a_half_percent_in_each_tail(self) -> None:
        """`2.5` survived mutation to `2.75`: nothing read the level of this interval.

        Reconstructed independently from the documented scheme — resample whole windows
        with replacement, Haldane–Anscombe each replicate — rather than by calling the
        helper, which would check it against itself.
        """
        ev = [self._w(i) for i in range(20)]
        bl = [self._w(100 + i) for i in range(20)]
        lo, hi = _window_bootstrap_rate_ratio_ci(ev, bl, n_boot=2000, seed=7)
        assert lo is not None and hi is not None

        rng = np.random.default_rng(7)
        k_ev = np.array([int((w.out_of_bound & w.valid_mask).sum()) for w in ev])
        n_ev = np.array([int(w.valid_mask.sum()) for w in ev])
        k_bl = np.array([int((w.out_of_bound & w.valid_mask).sum()) for w in bl])
        n_bl = np.array([int(w.valid_mask.sum()) for w in bl])
        ratios = []
        for _ in range(2000):
            i = rng.integers(0, len(k_ev), size=len(k_ev))
            j = rng.integers(0, len(k_bl), size=len(k_bl))
            ratios.append(
                ((k_ev[i].sum() + 0.5) / max(int(n_ev[i].sum()), 1))
                / ((k_bl[j].sum() + 0.5) / max(int(n_bl[j].sum()), 1))
            )
        stats = np.asarray(ratios)
        assert len(np.unique(stats)) > 1000, (
            "fixture drifted: the bootstrap distribution must be near-continuous, or a "
            "shifted percentile level lands on the same value and pins nothing"
        )
        assert lo == pytest.approx(float(np.percentile(stats, 2.5)))
        assert hi == pytest.approx(float(np.percentile(stats, 97.5)))
        assert int((stats < lo).sum()) == round(0.025 * 2000)
        assert int((stats > hi).sum()) == round(0.025 * 2000)

    def test_an_empty_arm_gives_no_interval(self) -> None:
        """Both halves of `not event_windows or not baseline_windows`, which survived as `and`."""
        assert _window_bootstrap_rate_ratio_ci([], [self._w(1)]) == (None, None)
        assert _window_bootstrap_rate_ratio_ci([self._w(1)], []) == (None, None)

    def test_the_default_seed_is_the_project_seed(self) -> None:
        """`seed is None` survived inversion: nothing read this path."""
        ev, bl = [self._w(i) for i in range(4)], [self._w(50 + i) for i in range(4)]
        assert _window_bootstrap_rate_ratio_ci(ev, bl, n_boot=200) == (
            _window_bootstrap_rate_ratio_ci(ev, bl, n_boot=200, seed=RNG_SEED)
        )

    def test_a_zero_exposure_arm_is_not_a_division_by_zero(self) -> None:
        """The `max(..., 1)` exposure floor, which survived mutation to 0 and to 2."""
        empty = ArtefactWindow(
            valid_mask=np.zeros((10, 2), dtype=bool),
            out_of_bound=np.zeros((10, 2), dtype=bool),
            roster_width=2,
        )
        lo, hi = _window_bootstrap_rate_ratio_ci([empty], [self._w(1)], n_boot=100, seed=1)
        assert lo is not None and hi is not None
        assert np.isfinite(lo) and np.isfinite(hi)


class TestZeroExposureArm:
    """A window arm carrying no valid trials at all — every guard that handles it.

    Four mutants survived the 2026-09-08 campaign here, all in code written the same day:
    `n_e and n_b` -> `or`, and the `max(exposure, 1)` floor in each arm of the window
    bootstrap. None of the existing fixtures had a zero-exposure arm, so all three guards
    were unreachable from the tests that nominally covered the function.
    """

    @staticmethod
    def _live() -> ArtefactWindow:
        vm = np.ones((10, 2), dtype=bool)
        oob = np.zeros((10, 2), dtype=bool)
        oob[0, 0] = True  # exposure 20, one flag
        return ArtefactWindow(valid_mask=vm, out_of_bound=oob, roster_width=2)

    @staticmethod
    def _dead() -> ArtefactWindow:
        vm = np.zeros((10, 2), dtype=bool)  # exposure 0, no flags
        return ArtefactWindow(valid_mask=vm, out_of_bound=np.zeros_like(vm), roster_width=2)

    @pytest.mark.parametrize(("ev_dead", "bl_dead"), [(True, False), (False, True), (True, True)])
    def test_the_rate_ratio_is_none_when_either_exposure_is_zero(
        self, ev_dead: bool, bl_dead: bool
    ) -> None:
        """`n_e and n_b`, asserted where the two operands differ.

        Under `or` the guard passes with one exposure zero and the ratio becomes `nan`
        rather than `None` — a NaN in a reported diagnostic, which is the failure the
        `mmd/` round's non-finite guard exists to prevent.
        """
        ev = [self._dead() if ev_dead else self._live()]
        bl = [self._dead() if bl_dead else self._live()]
        diag = _out_of_bound_diagnostic(ev, bl)
        assert diag["rate_ratio"] is None
        assert diag["rate_ratio_ci95"] == [None, None]

    @pytest.mark.parametrize(
        ("ev_dead", "bl_dead", "expected"),
        [
            # Hand-derived from the documented scheme: Haldane-Anscombe on the resampled
            # totals, exposure floored at 1. With one window per arm every resample is the
            # same, so the interval collapses onto the point value.
            (True, False, (0.5 / 1) / (1.5 / 20)),  # 6.666…
            (False, True, (1.5 / 20) / (0.5 / 1)),  # 0.15
            (True, True, 1.0),  # both floored to the same 0.5/1
        ],
    )
    def test_the_window_bootstrap_floors_a_zero_exposure_arm_at_one(
        self, ev_dead: bool, bl_dead: bool, expected: float
    ) -> None:
        """`max(exposure, 1)` in both arms — the floor's *value*, not just its finiteness.

        A floor of 2 halves the affected rate and moves the ratio; a floor of 0 divides by
        zero. Asserting only that the result is finite left all three mutants alive.
        """
        ev = [self._dead() if ev_dead else self._live()]
        bl = [self._dead() if bl_dead else self._live()]
        lo, hi = _window_bootstrap_rate_ratio_ci(ev, bl, n_boot=50, seed=1)
        assert lo == pytest.approx(expected)
        assert hi == pytest.approx(expected)
