"""Tests for :mod:`gcpsig.alternatives.timing_archive` — §6.9.4."""

from __future__ import annotations

import json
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
    ArtefactWindow,
    TimingArchiveResult,
    _child_seeds,
    _out_of_bound_diagnostic,
    _standardise_pooled,
    data_handling_feature,
    inject_event_correlated_missingness,
    run_timing_archive_test,
    write_timing_archive_verdict,
)
from gcpsig.config import RNG_SEED
from gcpsig.mmd.permutation import ProtocolViolationError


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
    return ArtefactWindow(valid_mask=vm, out_of_bound=oob)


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
        out.append(ArtefactWindow(valid_mask=vm, out_of_bound=oob))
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


class TestArtefactWindow:
    def test_shape_mismatch_rejected(self) -> None:
        with pytest.raises(ValueError, match="share shape"):
            ArtefactWindow(
                valid_mask=np.ones((4, 3), dtype=bool),
                out_of_bound=np.zeros((4, 2), dtype=bool),
            )

    def test_non_2d_rejected(self) -> None:
        with pytest.raises(ValueError, match="2-D"):
            ArtefactWindow(
                valid_mask=np.ones((4,), dtype=bool),
                out_of_bound=np.zeros((4,), dtype=bool),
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
        feat = data_handling_feature(ArtefactWindow(valid_mask=vm, out_of_bound=oob))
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
        feat = data_handling_feature(ArtefactWindow(valid_mask=vm, out_of_bound=oob))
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
        feat = data_handling_feature(ArtefactWindow(valid_mask=vm, out_of_bound=oob))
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
    def test_zero_counts_give_none_ci(self) -> None:
        # No out-of-bound flags anywhere -> rate ratio degenerate, CI None.
        ev = _null_windows(4, seed0=1, p_oob=0.0)
        bl = _null_windows(4, seed0=900, p_oob=0.0)
        result = run_timing_archive_test(ev, bl, B=200, seed=1, exploratory_reason=_SUB_FLOOR)
        diag = result.out_of_bound_diagnostic
        assert diag["event_out_of_bound_count"] == 0
        assert diag["baseline_out_of_bound_count"] == 0
        assert diag["rate_ratio_ci95"] == [None, None]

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
        assert diag["rate_ratio"] == pytest.approx(k_e / k_b)
        # 1.96 is the standard normal 97.5th percentile; the code carries the
        # rounded literal, so the two agree to ~2e-5 relative.
        assert 1.96 == pytest.approx(1.959963985, abs=5e-5)
        se_log = math.sqrt(1.0 / k_e + 1.0 / k_b)
        lo, hi = diag["rate_ratio_ci95"]
        assert lo == pytest.approx((k_e / k_b) * math.exp(-1.96 * se_log))
        assert hi == pytest.approx((k_e / k_b) * math.exp(1.96 * se_log))
        assert lo < diag["rate_ratio"] < hi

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
        assert diag["baseline_out_of_bound_count"] == 3
        assert diag["rate_ratio"] == 0.0
        assert diag["rate_ratio_ci95"] == [None, None]

    def test_flagged_events_against_clean_baseline_has_no_ratio(self) -> None:
        # The other asymmetric corner: the ratio's denominator is zero, so the
        # rate ratio itself is undefined (None) rather than infinite, and no CI.
        ev = [_flagged_window(4, 2, [(0, 0), (1, 1)]), _flagged_window(4, 2, [(2, 0)])]
        bl = [_flagged_window(4, 2, []) for _ in range(2)]
        diag = _out_of_bound_diagnostic(ev, bl)
        assert diag["event_out_of_bound_count"] == 3
        assert diag["baseline_out_of_bound_count"] == 0
        assert diag["rate_ratio"] is None
        assert diag["rate_ratio_ci95"] == [None, None]

    def test_flagged_cells_under_a_null_mask_are_not_counted(self) -> None:
        # Exposure is non-null trials, and a null cell carries no flag: a stray
        # out-of-bound bit where valid_mask is False must not enter either the
        # count or the denominator.
        vm = np.ones((4, 2), dtype=bool)
        vm[0, 0] = False
        oob = np.zeros((4, 2), dtype=bool)
        oob[0, 0] = True  # flagged, but the trial is null
        oob[1, 1] = True  # flagged, and real
        w = ArtefactWindow(valid_mask=vm, out_of_bound=oob)
        diag = _out_of_bound_diagnostic([w], [_flagged_window(4, 2, [(0, 0)])])
        assert diag["event_out_of_bound_count"] == 1
        assert diag["event_exposure"] == 7


class TestStandardisePooled:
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
# Verdict JSON round-trip
# ---------------------------------------------------------------------------


class TestVerdictJSON:
    def test_serialises_without_permutation_arrays(self, tmp_path: Path) -> None:
        ev = _null_windows(6, seed0=1)
        bl = _null_windows(6, seed0=900)
        result = run_timing_archive_test(ev, bl, B=200, seed=1, exploratory_reason=_SUB_FLOOR)
        path = tmp_path / "timing_archive.json"
        write_timing_archive_verdict(
            result,
            path,
            git_commit="abcd",
            timestamp=datetime(2026, 6, 15, tzinfo=timezone.utc),
            notes="round-trip",
        )
        loaded = json.loads(path.read_text())
        assert loaded["control_id"] == CONTROL_ID
        assert loaded["result"]["rejected"] in (True, False)
        assert "joint_linear_p" in loaded["result"]
        # The verdict stores scalar summaries, not the B-length distributions.
        assert "permutation_distribution" not in json.dumps(loaded)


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
        w = build_window(parquet_dir, t_start, 900)
        # Real hookup: the out_of_bound mask comes from the cleaned archive's
        # out_of_bound column (not carried on Window); the adapter wires it here.
        oob = np.zeros_like(w.valid_mask)
        return ArtefactWindow(valid_mask=w.valid_mask, out_of_bound=oob)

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
        feat = data_handling_feature(ArtefactWindow(valid_mask=vm, out_of_bound=np.zeros_like(vm)))
        # transitions = 1; mean active = (4 + 3) / 2 = 3.5; denom = 2 × 3.5 = 7.
        assert feat[2] == pytest.approx(1 / 7)

    def test_churn_denominator_of_exactly_one_still_divides(self) -> None:
        # 2 s × 1 egg, offline for the second second: mean active = 0.5, so
        # denom = 2 × 0.5 = 1.0 exactly — the tightest denominator the guard
        # must still admit.
        vm = np.array([[1], [0]], dtype=bool)
        feat = data_handling_feature(ArtefactWindow(valid_mask=vm, out_of_bound=np.zeros_like(vm)))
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
