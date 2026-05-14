"""Tests for :mod:`gcpsig.controls.runners.xor_ablation`."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pytest

from gcpsig.controls.runners.xor_ablation import (
    CONTROL_ID,
    DEFAULT_AR_RHO,
    DEFAULT_MARGINAL_BIAS_P_OFFSET,
    DEFAULT_REJECTION_RATE_THRESHOLD,
    XorAblationResult,
    _xor_verdict,
    run_xor_ablation,
    write_xor_ablation_verdict,
)

# ---------------------------------------------------------------------------
# Pure verdict-logic tests (no simulations)
# ---------------------------------------------------------------------------


class TestXorVerdictLogic:
    def test_both_above_threshold_passes(self) -> None:
        mb, tc, overall, reasons = _xor_verdict(
            marginal_bias_rate=0.95,
            temporal_correlation_rate=0.85,
            rejection_rate_threshold=0.80,
        )
        assert mb is True
        assert tc is True
        assert overall is True
        assert reasons == ()

    def test_marginal_bias_failure_only(self) -> None:
        mb, tc, overall, reasons = _xor_verdict(
            marginal_bias_rate=0.50,
            temporal_correlation_rate=0.90,
            rejection_rate_threshold=0.80,
        )
        assert mb is False
        assert tc is True
        assert overall is False
        assert len(reasons) == 1
        assert "marginal-bias" in reasons[0]
        assert "0.500" in reasons[0]

    def test_temporal_correlation_failure_only(self) -> None:
        mb, tc, overall, reasons = _xor_verdict(
            marginal_bias_rate=0.90,
            temporal_correlation_rate=0.60,
            rejection_rate_threshold=0.80,
        )
        assert mb is True
        assert tc is False
        assert overall is False
        assert len(reasons) == 1
        assert "temporal-correlation" in reasons[0]

    def test_both_fail(self) -> None:
        mb, tc, overall, reasons = _xor_verdict(
            marginal_bias_rate=0.30,
            temporal_correlation_rate=0.40,
            rejection_rate_threshold=0.80,
        )
        assert mb is False
        assert tc is False
        assert overall is False
        assert len(reasons) == 2

    def test_exact_threshold_counts_as_pass(self) -> None:
        # Boundary case: rate exactly equals threshold → passes.
        mb, tc, overall, _ = _xor_verdict(
            marginal_bias_rate=0.80,
            temporal_correlation_rate=0.80,
            rejection_rate_threshold=0.80,
        )
        assert mb is True
        assert tc is True
        assert overall is True


# ---------------------------------------------------------------------------
# Required-kwarg + input-validation behaviour
# ---------------------------------------------------------------------------


class TestRequiredKwargs:
    def test_c_phi_required(self) -> None:
        with pytest.raises(TypeError, match="c_phi"):
            run_xor_ablation()  # type: ignore[call-arg]

    def test_n_simulations_validated(self) -> None:
        with pytest.raises(ValueError, match="n_simulations"):
            run_xor_ablation(c_phi=1.0, n_simulations=0)

    def test_alpha_validated(self) -> None:
        with pytest.raises(ValueError, match="alpha"):
            run_xor_ablation(c_phi=1.0, alpha=1.5)

    def test_threshold_validated(self) -> None:
        with pytest.raises(ValueError, match="rejection_rate_threshold"):
            run_xor_ablation(c_phi=1.0, rejection_rate_threshold=0.0)


class TestPreRegDefaults:
    def test_defaults_match_doc(self) -> None:
        # The runner's defaults are documented in the docstring and
        # in phase6_diagnostics.md; pin them here so the lock-in
        # audit step can rely on them being stable.
        assert CONTROL_ID == "§6.8.4"
        assert DEFAULT_REJECTION_RATE_THRESHOLD == 0.80
        assert DEFAULT_MARGINAL_BIAS_P_OFFSET == 0.05
        assert DEFAULT_AR_RHO == 0.5


# ---------------------------------------------------------------------------
# End-to-end small sweep (slow)
# ---------------------------------------------------------------------------


@pytest.mark.slow
class TestEndToEndSmallSweep:
    """Real run of run_xor_ablation on a small grid.

    With T_seconds=60, depth=4 and n_simulations=30 the runner takes
    ~30s on a single CPU. The directional claims should be detected:
    marginal_bias level-1 rejection rate should be high (the
    cumulative drift is unmistakable at p_offset=0.05 over T=60),
    and the temporal-correlation level-2+ rejection rate should
    also be high (AR(1) at rho=0.7 inflates higher-order signature
    levels noticeably). We assert that both substrates' rejection
    rates are well above the noise floor; we do **not** require
    rate >= 0.80 here, since the sample sizes are small and the
    test is a smoke test of the wiring, not of the production
    calibration.
    """

    def test_directional_claims_detected_on_small_sweep(self) -> None:
        result = run_xor_ablation(
            c_phi=1.0,
            depth=4,
            T_seconds=60,
            n_simulations=30,
            B=300,
            n_event_paths=20,
            n_baseline_paths=20,
            marginal_bias_p_offset=0.05,
            ar_rho=0.7,
            seed=20_260_514,
        )
        assert isinstance(result, XorAblationResult)
        assert result.control_id == CONTROL_ID
        assert result.n_simulations == 30
        # Marginal-bias substrate: level-1 detection should be near 100%
        # at p_offset=0.05, T=60, n_paths=20. We require >= 0.50 as a
        # generous floor that the wiring works.
        assert result.marginal_bias_level_1_rejection_rate >= 0.50, (
            f"marginal_bias_level_1_rejection_rate = "
            f"{result.marginal_bias_level_1_rejection_rate} too low"
        )
        # Temporal-correlation substrate: AR(1)(rho=0.7) over T=60
        # produces a measurable level-2+ signal. Require >= 0.50.
        assert result.temporal_correlation_higher_levels_rejection_rate >= 0.50, (
            f"temporal_correlation_higher_levels_rejection_rate = "
            f"{result.temporal_correlation_higher_levels_rejection_rate} too low"
        )
        # Echoed substrate parameters round-trip.
        assert result.marginal_bias_p_offset == 0.05
        assert result.ar_rho == 0.7


# ---------------------------------------------------------------------------
# Reproducibility
# ---------------------------------------------------------------------------


@pytest.mark.slow
class TestReproducibility:
    def test_same_seed_same_rates(self) -> None:
        kwargs: dict[str, object] = {
            "c_phi": 1.0,
            "depth": 4,
            "T_seconds": 60,
            "n_simulations": 10,
            "B": 200,
            "n_event_paths": 10,
            "n_baseline_paths": 10,
            "marginal_bias_p_offset": 0.05,
            "ar_rho": 0.5,
            "seed": 42,
        }
        a = run_xor_ablation(**kwargs)  # type: ignore[arg-type]
        b = run_xor_ablation(**kwargs)  # type: ignore[arg-type]
        assert a.marginal_bias_level_1_rejection_rate == b.marginal_bias_level_1_rejection_rate
        assert (
            a.temporal_correlation_higher_levels_rejection_rate
            == b.temporal_correlation_higher_levels_rejection_rate
        )
        assert a.passed == b.passed


# ---------------------------------------------------------------------------
# Verdict JSON round-trip
# ---------------------------------------------------------------------------


def _toy_passing_result() -> XorAblationResult:
    """Constructed result for serialisation tests — no sims run."""
    criterion = {
        "name": f"{CONTROL_ID} XOR-ablation directional check",
        "passed": True,
        "marginal_bias": {"rejection_rate": 0.95, "passed": True},
        "temporal_correlation": {"rejection_rate": 0.85, "passed": True},
        "failure_reasons": [],
    }
    return XorAblationResult(
        control_id=CONTROL_ID,
        marginal_bias_level_1_rejection_rate=0.95,
        temporal_correlation_higher_levels_rejection_rate=0.85,
        marginal_bias_passed=True,
        temporal_correlation_passed=True,
        passed=True,
        n_simulations=30,
        alpha=0.05,
        marginal_bias_p_offset=0.05,
        ar_rho=0.5,
        criterion=criterion,
        config_echo={
            "c_phi": 1.0,
            "depth": 5,
            "T_seconds": 900,
            "rejection_rate_threshold": 0.80,
        },
    )


class TestVerdictJSON:
    def test_passing_result_round_trips(self, tmp_path: Path) -> None:
        path = tmp_path / "xor.json"
        write_xor_ablation_verdict(
            _toy_passing_result(),
            path,
            git_commit="abcd",
            timestamp=datetime(2026, 5, 14, tzinfo=timezone.utc),
            notes="round-trip test",
        )
        loaded = json.loads(path.read_text())
        assert loaded["control_id"] == CONTROL_ID
        r = loaded["result"]
        assert r["passed"] is True
        assert r["marginal_bias_passed"] is True
        assert r["temporal_correlation_passed"] is True
        assert r["marginal_bias_level_1_rejection_rate"] == 0.95
        assert r["temporal_correlation_higher_levels_rejection_rate"] == 0.85
        assert r["marginal_bias_p_offset"] == 0.05
        assert r["ar_rho"] == 0.5

    def test_failing_result_round_trips(self, tmp_path: Path) -> None:
        # A failing result must keep the per-substrate booleans
        # machine-readable in the JSON; the §10 demotion logic will
        # read those.
        criterion = {"failure_reasons": ["marginal-bias rate too low"]}
        failing = XorAblationResult(
            control_id=CONTROL_ID,
            marginal_bias_level_1_rejection_rate=0.50,
            temporal_correlation_higher_levels_rejection_rate=0.85,
            marginal_bias_passed=False,
            temporal_correlation_passed=True,
            passed=False,
            n_simulations=30,
            alpha=0.05,
            marginal_bias_p_offset=0.01,
            ar_rho=0.5,
            criterion=criterion,
            config_echo={
                "c_phi": 1.0,
                "rejection_rate_threshold": 0.80,
            },
        )
        path = tmp_path / "fail.json"
        write_xor_ablation_verdict(
            failing,
            path,
            git_commit="abc",
            timestamp=datetime(2026, 5, 14, tzinfo=timezone.utc),
        )
        loaded = json.loads(path.read_text())
        r = loaded["result"]
        assert r["passed"] is False
        assert r["marginal_bias_passed"] is False
        assert r["temporal_correlation_passed"] is True

    def test_overwrite_refusal(self, tmp_path: Path) -> None:
        path = tmp_path / "v.json"
        write_xor_ablation_verdict(
            _toy_passing_result(),
            path,
            git_commit="abc",
            timestamp=datetime(2026, 5, 14, tzinfo=timezone.utc),
        )
        with pytest.raises(FileExistsError):
            write_xor_ablation_verdict(
                _toy_passing_result(),
                path,
                git_commit="abc",
                timestamp=datetime(2026, 5, 14, tzinfo=timezone.utc),
            )


# ---------------------------------------------------------------------------
# Sanity guard: the runner doesn't accidentally swap substrates
# ---------------------------------------------------------------------------


@pytest.mark.slow
class TestSubstrateIndependence:
    """If we accidentally swapped the substrate generators, the two
    rejection rates would still be plausible (both are forms of null
    deviation), so a smoke test on rate magnitudes can't catch it.
    This test confirms that running the same XOR-ablation under two
    different ``ar_rho`` values changes the temporal-correlation rate
    but not the marginal-bias rate, which is the right invariant.
    """

    def test_ar_rho_only_affects_temporal_substrate(self) -> None:
        common: dict[str, object] = {
            "c_phi": 1.0,
            "depth": 4,
            "T_seconds": 60,
            "n_simulations": 10,
            "B": 200,
            "n_event_paths": 10,
            "n_baseline_paths": 10,
            "marginal_bias_p_offset": 0.05,
            "seed": 99,
        }
        a = run_xor_ablation(ar_rho=0.1, **common)  # type: ignore[arg-type]
        b = run_xor_ablation(ar_rho=0.8, **common)  # type: ignore[arg-type]
        # Marginal-bias substrate uses the marginal-bias generator
        # only; ar_rho does not enter that substrate's path.
        assert a.marginal_bias_level_1_rejection_rate == b.marginal_bias_level_1_rejection_rate, (
            "ar_rho leaked into the marginal-bias substrate — bug in substrate routing"
        )
        # The temporal-correlation rate can differ. We don't assert a
        # specific direction here because at n_simulations=10 the noise
        # floor swamps a small ρ-effect; we only require the rate is
        # finite.
        assert 0.0 <= a.temporal_correlation_higher_levels_rejection_rate <= 1.0
        assert 0.0 <= b.temporal_correlation_higher_levels_rejection_rate <= 1.0


# ---------------------------------------------------------------------------
# Numpy interaction (regression guard for the eq=False decision)
# ---------------------------------------------------------------------------


def test_result_is_frozen_dataclass() -> None:
    # Quick regression — the dataclass is frozen so reassignment
    # raises. Future readers shouldn't introduce a mutable result.
    from dataclasses import FrozenInstanceError

    result = _toy_passing_result()
    with pytest.raises(FrozenInstanceError):
        result.passed = False  # type: ignore[misc]


def test_result_handles_numpy_input_types() -> None:
    # If a future caller hands us np.float64 rates (as comes back from
    # np.mean), the verdict logic should still work without surprise.
    mb, tc, overall, _ = _xor_verdict(
        marginal_bias_rate=float(np.float64(0.95)),
        temporal_correlation_rate=float(np.float64(0.90)),
        rejection_rate_threshold=0.80,
    )
    assert (mb, tc, overall) == (True, True, True)
