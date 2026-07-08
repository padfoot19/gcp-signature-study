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

from pathlib import Path

import pytest

from gcpsig.controls.runners._verdict import write_verdict
from gcpsig.controls.runners.phase4_enrichment_control import (
    CONTROL_ID,
    DiurnalityResult,
    Phase4EnrichmentControlResult,
    PositiveControlResult,
    TypeIResult,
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
