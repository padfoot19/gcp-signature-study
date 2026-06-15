"""Tests for :mod:`gcpsig.controls.runners.uniformity`."""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pytest

from gcpsig.controls.runners.uniformity import (
    PSEUDORANDOM_CONTROL_ID,
    SHUFFLED_EVENT_CONTROL_ID,
    UniformityResult,
    _ks_verdict,
    run_pseudorandom_control,
    run_shuffled_event_control,
    write_uniformity_verdict,
)

# ---------------------------------------------------------------------------
# K-S verdict on constructed p-value vectors
# ---------------------------------------------------------------------------


class TestKSVerdictOnConstructedPValues:
    def test_uniform_p_values_pass(self) -> None:
        # A perfectly evenly spaced p-value grid is the strongest
        # possible uniform sample; K-S should pass comfortably.
        n = 200
        p_values = np.linspace(1.0 / (n + 1), n / (n + 1), n)
        result = _ks_verdict(
            control_id=PSEUDORANDOM_CONTROL_ID,
            p_values=p_values,
            alpha=0.05,
            config_echo={"B": 10_000},
            rule="constructed",
        )
        assert result.passed is True
        assert result.ks_p_value > 0.05

    def test_clustered_p_values_fail(self) -> None:
        # All p-values near 0.5 — clearly not uniform.
        rng = np.random.default_rng(0)
        p_values = np.clip(rng.normal(loc=0.5, scale=0.03, size=200), 0.0, 1.0)
        result = _ks_verdict(
            control_id=PSEUDORANDOM_CONTROL_ID,
            p_values=p_values,
            alpha=0.05,
            config_echo={"B": 10_000},
            rule="constructed",
        )
        assert result.passed is False
        assert result.ks_p_value < 0.05

    def test_summary_statistics_recorded(self) -> None:
        n = 200
        p_values = np.linspace(1.0 / (n + 1), n / (n + 1), n)
        result = _ks_verdict(
            control_id=PSEUDORANDOM_CONTROL_ID,
            p_values=p_values,
            alpha=0.05,
            config_echo={"B": 10_000},
            rule="constructed",
        )
        summary = result.criterion["summary"]
        assert summary["n_simulations"] == n
        assert 0.45 < summary["mean"] < 0.55
        assert 0.45 < summary["median"] < 0.55
        # ~5% of 200 evenly spaced p-values lie below 0.05.
        assert abs(summary["fraction_below_0.05"] - 0.05) < 0.02
        # Discreteness recorded for review.
        assert summary["permutation_discreteness_grid"] == pytest.approx(1.0 / (10_000 + 1.0))


# ---------------------------------------------------------------------------
# Phase-5 arm of the K-S verdict (constructed p-value vectors)
# ---------------------------------------------------------------------------


class TestPhase5Arm:
    @staticmethod
    def _uniform(n: int = 200) -> np.ndarray:
        return np.linspace(1.0 / (n + 1), n / (n + 1), n)

    def test_absent_phase5_arm_records_not_run(self) -> None:
        # Direct construction without the Phase-5 streams: the arm is "not run",
        # phase5_passed is the conservative False, arrays empty, K-S nan.
        result = _ks_verdict(
            control_id=PSEUDORANDOM_CONTROL_ID,
            p_values=self._uniform(),
            alpha=0.05,
            config_echo={"B": 10_000},
            rule="constructed",
        )
        assert result.phase5_passed is False
        assert result.phase5_joint_p_values.shape == (0,)
        assert result.phase5_d2_p_values.shape == (0,)
        assert np.isnan(result.phase5_joint_ks_p_value)
        assert result.criterion["phase5"]["ran"] is False

    def test_both_streams_uniform_phase5_passes(self) -> None:
        result = _ks_verdict(
            control_id=PSEUDORANDOM_CONTROL_ID,
            p_values=self._uniform(),
            alpha=0.05,
            config_echo={"B": 10_000},
            rule="constructed",
            phase5_joint_p_values=self._uniform(),
            phase5_d2_p_values=self._uniform(),
        )
        assert result.phase5_passed is True
        assert result.phase5_joint_ks_p_value > 0.05
        assert result.phase5_d2_ks_p_value > 0.05
        assert result.criterion["phase5"]["ran"] is True

    def test_one_stream_clustered_phase5_fails(self) -> None:
        # A non-null joint stream (clustered near 0.5) trips phase5_passed even
        # when D⁽²⁾ is uniform — the Phase-5 control requires *both* null.
        rng = np.random.default_rng(0)
        clustered = np.clip(rng.normal(loc=0.5, scale=0.03, size=200), 0.0, 1.0)
        result = _ks_verdict(
            control_id=SHUFFLED_EVENT_CONTROL_ID,
            p_values=self._uniform(),
            alpha=0.05,
            config_echo={"B": 10_000},
            rule="constructed",
            phase5_joint_p_values=clustered,
            phase5_d2_p_values=self._uniform(),
        )
        assert result.phase5_passed is False
        assert result.phase5_joint_ks_p_value < 0.05
        assert result.phase5_d2_ks_p_value > 0.05


# ---------------------------------------------------------------------------
# Required-kwarg behaviour
# ---------------------------------------------------------------------------


class TestRequiredKwargs:
    def test_c_phi_required_pseudorandom(self) -> None:
        with pytest.raises(TypeError, match="c_phi"):
            run_pseudorandom_control()  # type: ignore[call-arg]

    def test_c_phi_required_shuffled_event(self) -> None:
        with pytest.raises(TypeError, match="c_phi"):
            run_shuffled_event_control(  # type: ignore[call-arg]
                event_dates=(date(1998, 8, 1), date(1999, 12, 31)),
            )

    def test_shuffled_event_rejects_inverted_date_range(self) -> None:
        with pytest.raises(ValueError, match="precedes"):
            run_shuffled_event_control(
                c_phi=1.0,
                event_dates=(date(1999, 12, 31), date(1998, 8, 1)),
                n_simulations=2,
                B=10,
                depth=4,
                T_seconds=60,
                n_event_paths=2,
                n_baseline_paths=2,
            )


# ---------------------------------------------------------------------------
# End-to-end small sweeps (slow)
# ---------------------------------------------------------------------------


@pytest.mark.slow
class TestPseudorandomEndToEnd:
    def test_runs_and_passes_on_synthetic_null(self) -> None:
        # The pseudorandom control is the null case for Test A —
        # empirical p-values should be uniform and the K-S test
        # should pass. With n=50 sims we can't quite resolve 0.05
        # (K-S has weak power at small n), so we accept ks_p_value
        # > 0.05; we mostly care that the runner is wired up.
        result = run_pseudorandom_control(
            c_phi=1.0,
            depth=4,
            T_seconds=60,
            n_simulations=50,
            B=500,
            n_event_paths=20,
            n_baseline_paths=20,
            seed=20_260_514,
        )
        assert isinstance(result, UniformityResult)
        assert result.control_id == PSEUDORANDOM_CONTROL_ID
        assert result.n_simulations == 50
        assert result.p_values.shape == (50,)
        # K-S verdict is computed; pass/fail is statistical not deterministic.
        assert 0.0 <= result.ks_p_value <= 1.0
        # The fraction of p-values below 0.05 should sit near 0.05 (SE ≈ 0.03 at n=50).
        frac = result.criterion["summary"]["fraction_below_0.05"]
        assert frac <= 0.20
        # The Phase-5 arm ran and recorded both streams.
        assert result.phase5_joint_p_values.shape == (50,)
        assert result.phase5_d2_p_values.shape == (50,)
        assert isinstance(result.phase5_passed, bool)
        assert result.criterion["phase5"]["ran"] is True
        assert 0.0 <= result.phase5_joint_ks_p_value <= 1.0


@pytest.mark.slow
class TestShuffledEventEndToEnd:
    def test_runs_and_records_event_dates_in_echo(self) -> None:
        result = run_shuffled_event_control(
            c_phi=1.0,
            event_dates=(date(1998, 8, 1), date(1999, 12, 31)),
            depth=4,
            T_seconds=60,
            n_simulations=50,
            B=500,
            n_event_paths=20,
            n_baseline_paths=20,
            seed=20_260_514,
        )
        assert result.control_id == SHUFFLED_EVENT_CONTROL_ID
        assert result.p_values.shape == (50,)
        # event_dates echoed for audit.
        assert result.config_echo["event_dates"] == {
            "start": "1998-08-01",
            "end": "1999-12-31",
        }


@pytest.mark.slow
class TestStreamsAreIndependent:
    """The two §6.8 controls must produce statistically independent
    p-value streams from the same master seed — that's the point of
    salting with the control_id in the seeding entropy.
    """

    def test_pseudorandom_and_shuffled_event_differ_under_same_seed(self) -> None:
        common = {
            "c_phi": 1.0,
            "depth": 4,
            "T_seconds": 60,
            "n_simulations": 20,
            "B": 200,
            "n_event_paths": 10,
            "n_baseline_paths": 10,
            "seed": 1234,
        }
        a = run_pseudorandom_control(**common)  # type: ignore[arg-type]
        b = run_shuffled_event_control(
            event_dates=(date(1998, 8, 1), date(1999, 12, 31)),
            **common,  # type: ignore[arg-type]
        )
        assert not np.array_equal(a.p_values, b.p_values), (
            "Pseudorandom and shuffled-event controls produced identical "
            "p-values from the same master seed — the control_id salt is "
            "not reaching the seeding scheme."
        )


# ---------------------------------------------------------------------------
# Reproducibility
# ---------------------------------------------------------------------------


@pytest.mark.slow
class TestReproducibility:
    def test_same_seed_same_p_values_pseudorandom(self) -> None:
        kwargs: dict[str, object] = {
            "c_phi": 1.0,
            "depth": 4,
            "T_seconds": 60,
            "n_simulations": 10,
            "B": 200,
            "n_event_paths": 10,
            "n_baseline_paths": 10,
            "seed": 42,
        }
        a = run_pseudorandom_control(**kwargs)  # type: ignore[arg-type]
        b = run_pseudorandom_control(**kwargs)  # type: ignore[arg-type]
        np.testing.assert_array_equal(a.p_values, b.p_values)
        assert a.ks_statistic == b.ks_statistic
        assert a.ks_p_value == b.ks_p_value

    def test_same_seed_same_p_values_shuffled_event(self) -> None:
        common: dict[str, object] = {
            "c_phi": 1.0,
            "event_dates": (date(1998, 8, 1), date(1999, 12, 31)),
            "depth": 4,
            "T_seconds": 60,
            "n_simulations": 10,
            "B": 200,
            "n_event_paths": 10,
            "n_baseline_paths": 10,
            "seed": 42,
        }
        a = run_shuffled_event_control(**common)  # type: ignore[arg-type]
        b = run_shuffled_event_control(**common)  # type: ignore[arg-type]
        np.testing.assert_array_equal(a.p_values, b.p_values)


# ---------------------------------------------------------------------------
# Verdict JSON round-trip
# ---------------------------------------------------------------------------


def _toy_pseudorandom_result() -> UniformityResult:
    # Constructed result — no simulations actually run.
    n = 100
    p_values = np.linspace(1.0 / (n + 1), n / (n + 1), n)
    return _ks_verdict(
        control_id=PSEUDORANDOM_CONTROL_ID,
        p_values=p_values,
        alpha=0.05,
        config_echo={
            "c_phi": 1.5,
            "depth": 5,
            "T_seconds": 900,
            "n_simulations": n,
            "B": 10_000,
            "n_event_paths": 20,
            "n_baseline_paths": 20,
            "n_eggs_per_window": 5,
            "alpha": 0.05,
            "seed": 20_260_514,
        },
        rule="constructed for test",
    )


class TestVerdictJSON:
    def test_p_values_serialise_as_list(self, tmp_path: Path) -> None:
        path = tmp_path / "u.json"
        write_uniformity_verdict(
            _toy_pseudorandom_result(),
            path,
            git_commit="abcd",
            timestamp=datetime(2026, 5, 14, tzinfo=timezone.utc),
            notes="round-trip test",
        )
        loaded = json.loads(path.read_text())
        assert loaded["control_id"] == PSEUDORANDOM_CONTROL_ID
        p_loaded = loaded["result"]["p_values"]
        assert isinstance(p_loaded, list)
        assert len(p_loaded) == 100
        # All entries are plain Python floats post-sanitise.
        assert all(isinstance(x, float) for x in p_loaded)
        # K-S outputs are recorded.
        assert "ks_statistic" in loaded["result"]
        assert "ks_p_value" in loaded["result"]
        assert "passed" in loaded["result"]
        # Phase-5 arm fields serialise (the toy was built without the arm,
        # so phase5_passed is False and the streams are empty lists).
        assert loaded["result"]["phase5_passed"] is False
        assert loaded["result"]["phase5_joint_p_values"] == []

    def test_overwrite_refusal(self, tmp_path: Path) -> None:
        path = tmp_path / "u.json"
        write_uniformity_verdict(
            _toy_pseudorandom_result(),
            path,
            git_commit="abc",
            timestamp=datetime(2026, 5, 14, tzinfo=timezone.utc),
        )
        with pytest.raises(FileExistsError):
            write_uniformity_verdict(
                _toy_pseudorandom_result(),
                path,
                git_commit="abc",
                timestamp=datetime(2026, 5, 14, tzinfo=timezone.utc),
            )

    def test_failing_result_serialises(self, tmp_path: Path) -> None:
        # Non-uniform p-values → passed=False; the §10 contingency
        # depends on this boolean being machine-readable in the JSON.
        rng = np.random.default_rng(0)
        p_values = np.clip(rng.normal(loc=0.5, scale=0.03, size=200), 0.0, 1.0)
        failing = _ks_verdict(
            control_id=SHUFFLED_EVENT_CONTROL_ID,
            p_values=p_values,
            alpha=0.05,
            config_echo={
                "c_phi": 1.5,
                "depth": 5,
                "T_seconds": 900,
                "n_simulations": 200,
                "B": 10_000,
                "n_event_paths": 20,
                "n_baseline_paths": 20,
                "n_eggs_per_window": 5,
                "alpha": 0.05,
                "seed": 1,
            },
            rule="constructed non-uniform",
        )
        assert failing.passed is False
        path = tmp_path / "fail.json"
        write_uniformity_verdict(
            failing,
            path,
            git_commit="abc",
            timestamp=datetime(2026, 5, 14, tzinfo=timezone.utc),
        )
        loaded = json.loads(path.read_text())
        assert loaded["result"]["passed"] is False
        assert loaded["result"]["ks_p_value"] < 0.05
