"""Tests for :mod:`gcpsig.controls.runners.phase4_enrichment_control` (§6.8.5).

Cover the two-generator discrimination (event-aligned detects / event-independent
NULL — the load-bearing arm), scan-recall equality, the ToD-matched two-way
diagnostic (plain null spurious → ToD-preserving null cured), the diurnality
diagnostic's primary-null selection, Type-I on the null path, determinism, and
the verdict writer / ``synthetic_stand_in`` discipline.

Parameters are kept small (short synthetic series, few reps, few resamples) so
the suite runs in seconds; the pre-registered production defaults are larger.
"""

from __future__ import annotations

import math
from pathlib import Path

import pandas as pd
import pytest

from gcpsig.controls.runners._verdict import write_verdict
from gcpsig.controls.runners.phase4_enrichment_control import (
    CONTROL_ID,
    DiurnalityResult,
    Phase4EnrichmentControlResult,
    PositiveControlResult,
    TypeIResult,
    _type_i_tolerance,
    _type_i_verdict,
    run_phase4_diurnality_diagnostic,
    run_phase4_enrichment_control,
    run_phase4_positive_control,
    run_phase4_type_i_control,
    write_phase4_enrichment_control_verdict,
)

# A small-but-sufficient configuration reused across the heavier tests. Ten
# days of windows (enough for the ToD-matched day-permutation null), a strong
# injection magnitude, and a modest bootstrap.
_KW = {
    "n_windows": 2880,
    "n_events": 15,
    "top_k": 40,
    "k_grid": (20, 40),
    "magnitude_grid": (0.0, 4.0),
    "n_reps": 8,
    "n_resamples": 300,
    "seed": 20_260_708,
}


@pytest.fixture(scope="module")
def positive() -> PositiveControlResult:
    """One positive-control run shared across the discrimination assertions."""
    return run_phase4_positive_control(**_KW)  # type: ignore[arg-type]


class TestTwoGeneratorDiscrimination:
    @pytest.mark.slow
    def test_event_aligned_injection_detects(self, positive: PositiveControlResult) -> None:
        # gen 1: generator-(ii)-shaped elevations at event-calendar times ->
        # the enrichment detects at power (rising with magnitude).
        assert positive.power_aligned[0.0] <= 0.2  # null anchor
        assert positive.power_aligned[4.0] >= 0.75

    @pytest.mark.slow
    def test_event_independent_injection_stays_null(self, positive: PositiveControlResult) -> None:
        # gen 2 -> NULL is the KEY test: the SAME injection at random non-event
        # times is found by the scan but does not enrich. This is what licenses
        # a real-archive enrichment null as Outcome 5 (did-not-occur) rather
        # than a power failure (could-not-detect).
        assert positive.power_independent[4.0] <= 0.25

    @pytest.mark.slow
    def test_scan_recall_equality(self, positive: PositiveControlResult) -> None:
        # Both placements are recalled into the top-k at equal rates (the
        # ranking is label-blind) -> the discrimination lives entirely in the
        # enrichment step, not in differential detectability.
        assert positive.recall_aligned > 0.8
        assert positive.recall_independent > 0.8
        assert positive.recall_equal

    @pytest.mark.slow
    def test_discrimination_passes(self, positive: PositiveControlResult) -> None:
        assert positive.discrimination_passed

    @pytest.mark.slow
    def test_power_vs_k_curve_present(self, positive: PositiveControlResult) -> None:
        # The operating-point curve behind k = 500: detection rate rises with k.
        assert set(positive.power_vs_k) == {20, 40}
        assert positive.power_vs_k[40] >= positive.power_vs_k[20] - 0.25


class TestTodMatchedArm:
    @pytest.mark.slow
    def test_plain_null_spurious_todpreserving_cured(self, positive: PositiveControlResult) -> None:
        # Diurnal scores + time-of-day-clustered events: the plain moving-block
        # null (destroys clock-hour phase) spuriously enriches, while the
        # ToD-preserving day-permutation null returns to null (the cure).
        # The robust claim is the *direction*: the plain moving-block null is
        # sharply anti-conservative (small p, often crossing the 0.01 bar) while
        # the ToD-preserving null is firmly null — an order-of-magnitude apart.
        assert positive.tod_matched_p_todpreserving > 0.5
        assert positive.tod_matched_p_plain < 0.1
        assert positive.tod_matched_p_todpreserving > 10.0 * positive.tod_matched_p_plain


class TestDiurnalityDiagnostic:
    def test_diurnal_series_promotes_todpreserving_null(self) -> None:
        r = run_phase4_diurnality_diagnostic(n_windows=2880, diurnal_amp=1.5, seed=1)
        assert r.diurnal_present
        assert r.primary_null == "tod_preserving"
        assert abs(r.acf_at_period) >= r.diurnal_threshold

    def test_nondiurnal_series_keeps_plain_null(self) -> None:
        r = run_phase4_diurnality_diagnostic(n_windows=2880, diurnal_amp=0.0, seed=1)
        assert not r.diurnal_present
        assert r.primary_null == "plain"
        assert abs(r.acf_at_period) < r.diurnal_threshold


class TestTypeI:
    @pytest.mark.slow
    def test_null_path_type_i_within_nominal(self) -> None:
        r = run_phase4_type_i_control(
            n_windows=2880, n_events=15, top_k=40, n_reps=12, n_resamples=300, seed=3
        )
        # The enrichment overlap statistic is discrete -> the bootstrap p is
        # super-uniform (conservative); the operative property is Type-I <=
        # nominal (both arms), which is what `passed` checks.
        assert r.null_substrate_type_i <= r.alpha + 0.1
        assert r.shuffled_event_type_i <= r.alpha + 0.1
        assert r.measured_fp_rate == r.null_substrate_type_i
        assert r.passed


class TestTypeIVerdictCanFail:
    """The §6.8.5(a) gate must be able to return ``passed=False``.

    Why this class exists. ``TestTypeI`` above runs the real control, which
    always produces a calibrated null — so no test in the suite had ever seen
    this verdict be False, and the audit found the gate could not detect gross
    miscalibration. Under a ``mean``->``median`` mutation of the rate, a **41.7%
    empirical Type-I rate — 42x nominal — still returned ``passed=True``**,
    because on a boolean array the median is 0.0 unless more than half the reps
    are false positives. The ``and``->``or`` mutation and both arms' rate
    expressions survived for the same reason. See
    ``docs/test_provenance_audit.md`` §3.8.

    A control exercised only on data that passes is not a control. These tests
    drive :func:`_type_i_verdict` with p-value vectors chosen to sit either side
    of the tolerance, so the gate's *decision* is pinned rather than its
    behaviour on one healthy sample.
    """

    ALPHA = 0.05
    N_REPS = 40

    @classmethod
    def _rates(cls, n_below: int) -> list[float]:
        """A p-value vector with exactly ``n_below`` values under ``ALPHA``."""
        below = [cls.ALPHA / 2.0] * n_below
        above = [0.5] * (cls.N_REPS - n_below)
        return below + above

    def test_tolerance_is_alpha_plus_three_standard_errors(self) -> None:
        """Hand-derived from the binomial SE, not read off the implementation.

        Pins the shape of the threshold: dropping the ``sqrt``, flipping
        ``alpha * (1 - alpha)`` to a quotient, or changing the 3 all move it.
        """
        expected = 0.05 + 3.0 * math.sqrt(0.05 * 0.95 / 40)
        assert _type_i_tolerance(self.ALPHA, self.N_REPS) == pytest.approx(expected, rel=1e-12)
        # SE shrinks as 1/sqrt(n), so more reps must tighten the tolerance.
        assert _type_i_tolerance(self.ALPHA, 4 * self.N_REPS) < _type_i_tolerance(
            self.ALPHA, self.N_REPS
        )

    def test_a_calibrated_null_passes(self) -> None:
        """A rate at nominal is inside tolerance — the gate is not simply always False."""
        p = self._rates(2)  # 2/40 = 0.05 = alpha
        ti_ns, ti_se, tol, passed = _type_i_verdict(p, p, alpha=self.ALPHA, n_reps=self.N_REPS)
        assert ti_ns == pytest.approx(0.05)
        assert ti_se == pytest.approx(0.05)
        assert passed, f"rate 0.05 must sit inside tolerance {tol}"

    def test_the_audited_42x_inflation_fails(self) -> None:
        """The exact scenario that slipped through: 41.7% Type-I, 42x nominal.

        Kills ``mean``->``median`` — on a boolean array the median of a vector
        with fewer than half its entries True is 0.0, which trivially clears any
        tolerance.
        """
        p = self._rates(17)  # 17/40 = 0.425
        ti_ns, _ti_se, tol, passed = _type_i_verdict(p, p, alpha=self.ALPHA, n_reps=self.N_REPS)
        assert ti_ns == pytest.approx(0.425)
        assert ti_ns > tol
        assert not passed, "a 42x-nominal false-positive rate must fail the gate"

    @pytest.mark.parametrize("bad_arm", ["null_substrate", "shuffled_event"])
    def test_either_arm_alone_is_enough_to_fail(self, bad_arm: str) -> None:
        """Both arms gate; one healthy arm must not rescue a broken one.

        Kills ``and``->``or``, under which a single passing arm carries the verdict.
        """
        good = self._rates(2)
        bad = self._rates(17)
        p_ns, p_se = (bad, good) if bad_arm == "null_substrate" else (good, bad)
        _ti_ns, _ti_se, _tol, passed = _type_i_verdict(
            p_ns, p_se, alpha=self.ALPHA, n_reps=self.N_REPS
        )
        assert not passed, f"a broken {bad_arm} arm must fail even with the other arm clean"

    def test_the_rate_counts_p_below_alpha_not_above(self) -> None:
        """Direction of the rate comparison, pinned at both extremes.

        Kills ``<``->``>`` in the rate expressions: an all-significant vector has
        rate 1.0 and an all-null vector has rate 0.0, not the reverse.
        """
        all_below = [self.ALPHA / 2.0] * self.N_REPS
        all_above = [0.9] * self.N_REPS
        ti_all_sig, _, _, passed_sig = _type_i_verdict(
            all_below, all_below, alpha=self.ALPHA, n_reps=self.N_REPS
        )
        ti_none_sig, _, _, passed_none = _type_i_verdict(
            all_above, all_above, alpha=self.ALPHA, n_reps=self.N_REPS
        )
        assert ti_all_sig == pytest.approx(1.0)
        assert ti_none_sig == pytest.approx(0.0)
        assert not passed_sig, "every rep a false positive cannot be a calibrated null"
        assert passed_none

    def test_alpha_is_the_boundary_the_rate_is_measured_against(self) -> None:
        """A p-value exactly at alpha is not below it — the comparison is strict.

        Both arms are asserted: an earlier version checked only the first return
        value, which left the shuffled-event arm's ``<``->``<=`` mutant alive.
        """
        at_alpha = [self.ALPHA] * self.N_REPS
        ti_ns, ti_se, _tol, _passed = _type_i_verdict(
            at_alpha, at_alpha, alpha=self.ALPHA, n_reps=self.N_REPS
        )
        assert ti_ns == pytest.approx(0.0), "p == alpha is not p < alpha (null-substrate arm)"
        assert ti_se == pytest.approx(0.0), "p == alpha is not p < alpha (shuffled-event arm)"

    def test_the_pass_boundary_is_inclusive(self) -> None:
        """A rate sitting exactly on the tolerance passes: the rule is ``<=``, not ``<``.

        Needs a configuration where the tolerance is exactly attainable as ``k/n``.
        ``alpha = 0.5`` with ``n_reps = 9`` gives
        ``0.5 + 3*sqrt(0.25/9) = 0.5 + 0.5 = 1.0`` exactly, so nine p-values below
        0.5 land the rate precisely on it. Away from such a point the two
        operators are indistinguishable, which is why the earlier tests left both
        ``<=``->``<`` mutants alive.
        """
        alpha, n_reps = 0.5, 9
        assert _type_i_tolerance(alpha, n_reps) == 1.0, "boundary construction must be exact"
        all_below = [0.1] * n_reps
        ti_ns, ti_se, tol, passed = _type_i_verdict(
            all_below, all_below, alpha=alpha, n_reps=n_reps
        )
        assert ti_ns == 1.0
        assert ti_se == 1.0
        assert tol == 1.0
        assert passed, "a rate exactly at the tolerance is within it"

    def test_zero_reps_cannot_divide_by_zero(self) -> None:
        """The ``max(1, n_reps)`` floor is a real guard, not decoration.

        Pins the degenerate call the floor exists for. Without it the SE divides
        by zero; with the floor raised to 2 the tolerance is a different number.
        """
        expected = 0.05 + 3.0 * math.sqrt(0.05 * 0.95 / 1)
        assert _type_i_tolerance(0.05, 0) == pytest.approx(expected, rel=1e-12)
        assert math.isfinite(_type_i_tolerance(0.05, 0))


class TestComposedAndDeterminism:
    @pytest.mark.slow
    def test_composed_control_passes_and_is_deterministic(self) -> None:
        kw = {
            "n_windows": 2880,
            "n_events": 15,
            "top_k": 40,
            "k_grid": (20, 40),
            "magnitude_grid": (0.0, 4.0),
            "n_reps": 8,
            "n_resamples": 250,
            "seed": 4242,
        }
        a = run_phase4_enrichment_control(**kw)  # type: ignore[arg-type]
        b = run_phase4_enrichment_control(**kw)  # type: ignore[arg-type]
        assert a.passed
        assert a.failure_reason is None
        assert a.synthetic_stand_in is True
        # Determinism: identical seed -> identical key outputs.
        assert a.type_i.measured_fp_rate == b.type_i.measured_fp_rate
        assert a.positive.recall_aligned == b.positive.recall_aligned
        assert a.positive.power_aligned == b.positive.power_aligned
        assert a.diurnality.acf_at_period == b.diurnality.acf_at_period
        # The diurnality diagnostic runs on a diurnal null -> ToD-preserving.
        assert a.diurnality.primary_null == "tod_preserving"


class TestVerdictWriter:
    def test_writes_verdict_with_control_id(self, tmp_path: Path) -> None:
        result = _minimal_result()
        path = tmp_path / "phase4_enrichment_control.json"
        payload = write_phase4_enrichment_control_verdict(result, path, git_commit="deadbeef" * 5)
        assert path.is_file()
        assert payload.control_id == CONTROL_ID
        assert payload.result["synthetic_stand_in"] is True


def _minimal_result() -> Phase4EnrichmentControlResult:
    """A hand-built passing result for the verdict-writer smoke test."""
    type_i = TypeIResult(
        null_substrate_ks_p=0.3,
        shuffled_event_ks_p=0.3,
        null_substrate_type_i=0.0,
        shuffled_event_type_i=0.0,
        alpha=0.01,
        n_reps=10,
        measured_fp_rate=0.0,
        passed=True,
    )
    positive = PositiveControlResult(
        power_aligned={0.0: 0.0, 4.0: 1.0},
        power_independent={0.0: 0.0, 4.0: 0.0},
        power_vs_k={20: 1.0, 40: 1.0},
        recall_aligned=0.97,
        recall_independent=0.98,
        recall_equal=True,
        tod_matched_p_plain=0.006,
        tod_matched_p_todpreserving=1.0,
        discrimination_passed=True,
        alpha=0.01,
        target_power=0.80,
    )
    diurnality = DiurnalityResult(
        acf_at_period=0.3,
        diurnal_present=True,
        primary_null="tod_preserving",
        diurnal_threshold=0.1,
    )
    return Phase4EnrichmentControlResult(
        type_i=type_i,
        positive=positive,
        diurnality=diurnality,
        passed=True,
        failure_reason=None,
        synthetic_stand_in=True,
        criterion={"name": "§6.8.5 Phase-4 enrichment control"},
        config_echo={"synthetic_stand_in": True},
    )


def test_write_verdict_via_generic_writer_round_trips(tmp_path: Path) -> None:
    # The composed result is JSON-serialisable through the shared envelope.
    result = _minimal_result()
    payload = write_verdict(
        result, tmp_path / "v.json", control_id=CONTROL_ID, git_commit="cafe" * 10
    )
    assert payload.result["passed"] is True
    assert payload.result["positive"]["tod_matched_p_todpreserving"] == 1.0


def test_alpha_matches_enrichment_threshold() -> None:
    # _ALPHA_TYPE_I is hardcoded (0.01) to avoid a circular import with
    # gcpsig.anomaly.enrichment; it must stay in sync with the pre-reg
    # enrichment decision threshold.
    from gcpsig.anomaly.enrichment import BOOTSTRAP_P_THRESHOLD
    from gcpsig.controls.runners.phase4_enrichment_control import _ALPHA_TYPE_I

    assert _ALPHA_TYPE_I == BOOTSTRAP_P_THRESHOLD


def test_import_after_anomaly_does_not_cycle() -> None:
    # Regression: importing gcpsig.anomaly first must not break importing this
    # runner (the deferred-import fix). The module is already loaded by the
    # time this test runs, so assert the public surface resolves.
    import gcpsig.anomaly  # noqa: F401
    from gcpsig.controls.runners import run_phase4_enrichment_control

    assert callable(run_phase4_enrichment_control)


# ---------------------------------------------------------------------------
# Tier-2 mutation-audit additions: the synthetic-series builders
#
# Everything above drives the control end-to-end. That is the right shape for
# the *verdict* logic, but it leaves the series builders reachable only through
# inputs whose expected answer is a pass/fail flag, so their arithmetic could
# move without changing any verdict. The helpers are pure and importable, so
# they are pinned here directly.
# ---------------------------------------------------------------------------


class TestScoreFrameConstruction:
    """``_score_frame``: time ordering and the diurnal modulation's shape."""

    def test_window_starts_ascend_at_exactly_the_stride(self) -> None:
        """The frame is a *time-ordered* series, not merely a set of stamps.

        Every consumer downstream assumes it. ``run_rank`` sorts by score but
        keeps the row's timestamp; ``bootstrap_enrichment_null`` resamples
        *consecutive rows* as a block, which is only a moving-block bootstrap if
        row order is time order; and the ToD-preserving null reshapes the series
        into ``(n_days, 288)`` by position. Reverse the stamps and all three keep
        running — the p-values stay on their lattice, the Type-I rate stays
        nominal — while "block" quietly means "block of a time-reversed series".
        """
        import numpy as np

        from gcpsig.controls.runners.phase4_enrichment_control import _EPOCH, _score_frame

        stride = 300
        frame = _score_frame(12, stride_seconds=stride, rng=np.random.default_rng(0))
        starts = frame["window_start"]
        assert starts.iloc[0] == pd.Timestamp(_EPOCH)
        deltas = starts.diff().dropna().unique()
        assert list(deltas) == [pd.Timedelta(seconds=stride)]
        assert starts.is_monotonic_increasing

    def test_diurnal_modulation_is_a_24_hour_sine_of_the_requested_amplitude(self) -> None:
        """The modulation added at ``diurnal_amp = a`` is exactly ``a·sin(2πk/288)``.

        Isolated by differencing two frames built from the same seed, so the
        iid noise cancels and what is left is the deterministic term alone. The
        end-to-end diurnality assertions only ask whether the diagnostic
        *promotes* the ToD-preserving null, which a modulation of the wrong
        period or the wrong amplitude still achieves.
        """
        import numpy as np

        from gcpsig.controls.runners.phase4_enrichment_control import (
            _WINDOWS_PER_DAY,
            _score_frame,
        )

        n, amp = 3 * _WINDOWS_PER_DAY, 0.75
        plain = _score_frame(n, stride_seconds=300, rng=np.random.default_rng(4))
        diurnal = _score_frame(n, stride_seconds=300, rng=np.random.default_rng(4), diurnal_amp=amp)
        added = diurnal["score"].to_numpy() - plain["score"].to_numpy()
        clock = np.arange(n) % _WINDOWS_PER_DAY
        expected = amp * np.sin(2.0 * np.pi * clock / _WINDOWS_PER_DAY)
        np.testing.assert_allclose(added, expected, atol=1e-12)
        # …and it really is 24 h periodic: three identical days.
        np.testing.assert_allclose(
            added[:_WINDOWS_PER_DAY], added[_WINDOWS_PER_DAY : 2 * _WINDOWS_PER_DAY], atol=1e-12
        )

    def test_zero_amplitude_leaves_the_scores_untouched(self) -> None:
        import numpy as np

        from gcpsig.controls.runners.phase4_enrichment_control import _score_frame

        plain = _score_frame(64, stride_seconds=300, rng=np.random.default_rng(4))
        explicit_zero = _score_frame(
            64, stride_seconds=300, rng=np.random.default_rng(4), diurnal_amp=0.0
        )
        np.testing.assert_array_equal(plain["score"].to_numpy(), explicit_zero["score"].to_numpy())


class TestDiurnalGridConstants:
    """``_WINDOWS_PER_DAY`` and ``_DIURNAL_PEAK``, pinned to their derivations.

    Both are used in five places apiece — the modulation's period, the
    ToD-preserving permutation grid's row length, the ToD-matched event
    calendar's clock arithmetic, and the diurnality diagnostic's ACF lag — and
    every existing assertion is a pass/fail verdict that a slightly-off grid
    still produces (with a slightly less sensitive diagnostic, which is the
    failure mode nobody notices).
    """

    def test_windows_per_day_is_the_locked_stride_derivation(self) -> None:
        from gcpsig.anomaly.scan import STRIDE_SECONDS
        from gcpsig.controls.runners.phase4_enrichment_control import _WINDOWS_PER_DAY

        # Literal pin plus the reason for the value: one 24 h day at the locked
        # 300 s scan stride. Asserting the derivation as well as the literal means
        # a legitimate amendment to the stride moves both together, while a typo
        # in either moves only one.
        assert _WINDOWS_PER_DAY == 288
        assert _WINDOWS_PER_DAY == 24 * 3600 // STRIDE_SECONDS

    def test_diurnal_peak_is_the_argmax_of_the_modulation(self) -> None:
        import numpy as np

        from gcpsig.controls.runners.phase4_enrichment_control import (
            _DIURNAL_PEAK,
            _WINDOWS_PER_DAY,
        )

        # The constant's docstring states its job: "the sin() diurnal peak sits
        # at _WINDOWS_PER_DAY // 4". That is a checkable claim about the very
        # curve _score_frame adds, not a free parameter.
        clock = np.arange(_WINDOWS_PER_DAY)
        modulation = np.sin(2.0 * np.pi * clock / _WINDOWS_PER_DAY)
        assert int(np.argmax(modulation)) == _DIURNAL_PEAK


class TestPhipsonSmythP:
    """The control's own copy of the ``(1 + #ge) / (B + 1)`` p-value.

    ``_phipson_smyth_p`` duplicates ``enrichment._bootstrap_p_value`` (the
    runner cannot import it at module load without a cycle). The enrichment copy
    has a hand-computed test; this one had none, and it is the function whose
    output the Type-I calibration is measured on — so an off-by-one in either
    the numerator or the denominator would shift every p-value in the control's
    own null distribution, uniformly, in a way a KS uniformity check on the
    shifted values largely absorbs.
    """

    def test_formula_matches_hand_computed(self) -> None:
        import numpy as np

        from gcpsig.controls.runners.phase4_enrichment_control import _phipson_smyth_p

        null_counts = np.array([0, 1, 2, 3, 4, 5, 6, 7, 8, 9], dtype=np.int64)
        # observed = 7 -> counts >= 7 are {7, 8, 9} -> 3 -> (1 + 3) / (10 + 1).
        assert _phipson_smyth_p(7, null_counts) == pytest.approx(4 / 11)
        # The floor: nothing in the null reaches the observed value.
        assert _phipson_smyth_p(99, null_counts) == pytest.approx(1 / 11)
        # The ceiling: every null value reaches it, so p = 1 exactly.
        assert _phipson_smyth_p(0, null_counts) == pytest.approx(11 / 11)

    def test_it_agrees_with_the_enrichment_module_it_duplicates(self) -> None:
        import numpy as np

        from gcpsig.anomaly.enrichment import _bootstrap_p_value
        from gcpsig.controls.runners.phase4_enrichment_control import _phipson_smyth_p

        rng = np.random.default_rng(0)
        null_counts = rng.integers(0, 12, size=257).astype(np.int64)
        for observed in (0, 3, 6, 11, 40):
            assert _phipson_smyth_p(observed, null_counts) == _bootstrap_p_value(
                observed, null_counts
            )


class TestPositiveArmCountsTheVerdict:
    """Wiring: the positive arm's detection is the §6.6 verdict, not the p-value (2026-09-19).

    Oracle: a stubbed verdict whose p-value clears 0.01 while its zone does not. Under the retired
    precision multiplier the two could not disagree, so counting p alone was the decision; once the
    effect-size bar binds they can, and a control counting p would measure a different rule. The
    existing discrimination assertions pass either way, which is why this test exists.
    """

    @staticmethod
    def _run_with(zone: str, monkeypatch: pytest.MonkeyPatch) -> PositiveControlResult:
        from types import SimpleNamespace

        from gcpsig.controls.runners import phase4_enrichment_control as control

        def stub(*_a: object, **_k: object) -> object:
            return SimpleNamespace(p_value=0.001, verdict_zone=zone, event_odds_ratio=2.0)

        monkeypatch.setattr(control, "_enrichment_verdict", stub)
        kw = dict(_KW, n_reps=2, magnitude_grid=(0.0, 4.0), k_grid=(20,))
        return run_phase4_positive_control(**kw)  # type: ignore[arg-type]

    def test_p_below_alpha_without_the_effect_size_bar_is_not_detection(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        result = self._run_with("not_enriched_low_precision", monkeypatch)
        assert set(result.power_aligned.values()) == {0.0}
        assert set(result.power_vs_k.values()) == {0.0}

    def test_the_enriched_zone_is_detection(self, monkeypatch: pytest.MonkeyPatch) -> None:
        result = self._run_with("enriched", monkeypatch)
        assert set(result.power_aligned.values()) == {1.0}
        assert set(result.power_vs_k.values()) == {1.0}
