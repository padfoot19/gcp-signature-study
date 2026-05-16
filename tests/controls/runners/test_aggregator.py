"""Tests for :mod:`gcpsig.controls.runners.aggregator`."""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from gcpsig.controls.runners._verdict import (
    GIT_COMMIT_UNAVAILABLE,
    VERDICT_SCHEMA_VERSION,
)
from gcpsig.controls.runners.aggregator import (
    PREREGISTERED_DEFAULTS,
    SEVERITY_BLOCKING,
    SEVERITY_REFUSAL,
    SEVERITY_WARNING,
    LockInVerdict,
    aggregate_verdicts,
)
from gcpsig.controls.runners.block_length import CONTROL_ID as BLOCK_LENGTH_CONTROL_ID
from gcpsig.controls.runners.block_length import DEFAULT_MAX_LAG_SECONDS, DEFAULT_THRESHOLD
from gcpsig.controls.runners.power_sweep import CONTROL_ID as POWER_SWEEP_CONTROL_ID
from gcpsig.controls.runners.uniformity import (
    PSEUDORANDOM_CONTROL_ID,
    SHUFFLED_EVENT_CONTROL_ID,
)
from gcpsig.controls.runners.xor_ablation import CONTROL_ID as XOR_ABLATION_CONTROL_ID

_REFUSAL_PREFIX = f"{SEVERITY_REFUSAL}:"
_BLOCKING_PREFIX = f"{SEVERITY_BLOCKING}:"
_WARNING_PREFIX = f"{SEVERITY_WARNING}:"


def _refusals(verdict: LockInVerdict) -> list[str]:
    return [r for r in verdict.lock_in_failure_reasons if r.startswith(_REFUSAL_PREFIX)]


def _blockings(verdict: LockInVerdict) -> list[str]:
    return [r for r in verdict.lock_in_failure_reasons if r.startswith(_BLOCKING_PREFIX)]


def _warnings(verdict: LockInVerdict) -> list[str]:
    return [r for r in verdict.lock_in_failure_reasons if r.startswith(_WARNING_PREFIX)]


_FIXED_GIT_COMMIT = "deadbeef"
_FIXED_TIMESTAMP = datetime(2026, 5, 14, 12, 0, 0, tzinfo=timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Verdict-file builders
# ---------------------------------------------------------------------------


def _envelope(
    control_id: str, result: dict[str, Any], *, git_commit: str = _FIXED_GIT_COMMIT
) -> dict[str, Any]:
    """Wrap a result dict in the standard verdict envelope."""
    return {
        "schema_version": VERDICT_SCHEMA_VERSION,
        "control_id": control_id,
        "timestamp": _FIXED_TIMESTAMP,
        "git_commit": git_commit,
        "notes": "test fixture",
        "result": result,
    }


def _block_length_result(*, passed: bool = True, **overrides: Any) -> dict[str, Any]:
    """A minimal BlockLengthResult-shaped dict with pre-reg defaults."""
    criterion: dict[str, Any] = {
        "name": "§9.3 block-bootstrap block length",
        "threshold": float(DEFAULT_THRESHOLD),
        "max_lag_seconds": int(DEFAULT_MAX_LAG_SECONDS),
        "selected_block_length_seconds": 60,
    }
    criterion.update(overrides.pop("criterion_overrides", {}))
    base: dict[str, Any] = {
        "block_length_seconds": 60,
        "autocorrelation_at_block": 0.05,
        "max_lag_evaluated": int(DEFAULT_MAX_LAG_SECONDS),
        "series_length": 100_000,
        "passed": passed,
        "criterion": criterion,
        "value_for_registered_yaml": 60,
    }
    base.update(overrides)
    return base


def _power_sweep_result(
    *,
    phi_scaling_passed: bool = True,
    effect_size_threshold_passed: bool = True,
    synthetic_injection_passed: bool = True,
    selected_c: float | None = 1.5,
    **config_overrides: Any,
) -> dict[str, Any]:
    """A minimal PowerSweepResult-shaped dict with pre-reg defaults."""
    expected = PREREGISTERED_DEFAULTS[POWER_SWEEP_CONTROL_ID]
    config_echo: dict[str, Any] = {
        "depth": 5,
        "T_seconds": 900,
        "c_grid": list(expected["c_grid"]),
        "delta_grid": list(expected["delta_grid"]),
        "n_simulations_per_cell": 200,
        "B": 10_000,
        "n_event_paths": 20,
        "n_baseline_paths": 20,
        "n_eggs_per_window": expected["n_eggs_per_window"],
        "alpha_rejection": expected["alpha_rejection"],
        "alpha_type_i": expected["alpha_type_i"],
        "selection_delta_sigma": expected["selection_delta_sigma"],
        "target_power": expected["target_power"],
        "target_delta_sigma": expected["target_delta_sigma"],
        "monotonic_tolerance": expected["monotonic_tolerance"],
        "seed": 20_260_506,
    }
    config_echo.update(config_overrides)
    return {
        "simulation_grid": {},
        "mean_mmd_grid": {},
        "type_i_by_c": {},
        "selected_c": selected_c,
        "selection_failed": selected_c is None,
        "selection_failure_reason": None,
        "tie_set": [],
        "phi_scaling_passed": phi_scaling_passed,
        "effect_size_threshold_for_clean_rejection": 0.05 if effect_size_threshold_passed else None,
        "effect_size_threshold_passed": effect_size_threshold_passed,
        "effect_size_failure_reason": None,
        "synthetic_injection_passed": synthetic_injection_passed,
        "synthetic_injection_failure_reason": None,
        "criterion": {},
        "n_simulations_per_cell": 200,
        "B": 10_000,
        "config_echo": config_echo,
    }


def _uniformity_result(
    control_id: str,
    *,
    passed: bool = True,
    synthetic_stand_in: bool | None = None,
    **config_overrides: Any,
) -> dict[str, Any]:
    """A minimal UniformityResult-shaped dict with pre-reg defaults."""
    expected = PREREGISTERED_DEFAULTS[control_id]
    config_echo: dict[str, Any] = {
        "c_phi": 1.5,
        "depth": 5,
        "T_seconds": 900,
        "n_simulations": 200,
        "B": 10_000,
        "n_event_paths": 20,
        "n_baseline_paths": 20,
        "n_eggs_per_window": expected["n_eggs_per_window"],
        "alpha": expected["alpha"],
        "seed": 20_260_506,
    }
    if synthetic_stand_in is not None:
        config_echo["synthetic_stand_in"] = synthetic_stand_in
    config_echo.update(config_overrides)
    return {
        "control_id": control_id,
        "p_values": [],
        "ks_statistic": 0.05,
        "ks_p_value": 0.4,
        "passed": passed,
        "n_simulations": 200,
        "alpha": expected["alpha"],
        "criterion": {},
        "config_echo": config_echo,
    }


def _xor_ablation_result(*, passed: bool = True, **config_overrides: Any) -> dict[str, Any]:
    """A minimal XorAblationResult-shaped dict with pre-reg defaults."""
    expected = PREREGISTERED_DEFAULTS[XOR_ABLATION_CONTROL_ID]
    config_echo: dict[str, Any] = {
        "c_phi": 1.5,
        "depth": 5,
        "T_seconds": 900,
        "n_simulations": 200,
        "B": 10_000,
        "n_event_paths": 20,
        "n_baseline_paths": 20,
        "n_eggs_per_window": expected["n_eggs_per_window"],
        "marginal_bias_p_offset": expected["marginal_bias_p_offset"],
        "ar_rho": expected["ar_rho"],
        "alpha": expected["alpha"],
        "rejection_rate_threshold": expected["rejection_rate_threshold"],
        "seed": 20_260_506,
    }
    config_echo.update(config_overrides)
    return {
        "control_id": XOR_ABLATION_CONTROL_ID,
        "marginal_bias_level_1_rejection_rate": 0.95 if passed else 0.10,
        "temporal_correlation_higher_levels_rejection_rate": 0.95 if passed else 0.10,
        "marginal_bias_passed": passed,
        "temporal_correlation_passed": passed,
        "passed": passed,
        "n_simulations": 200,
        "alpha": expected["alpha"],
        "marginal_bias_p_offset": expected["marginal_bias_p_offset"],
        "ar_rho": expected["ar_rho"],
        "criterion": {},
        "config_echo": config_echo,
    }


def _write(path: Path, envelope: dict[str, Any]) -> None:
    path.write_text(json.dumps(envelope, indent=2) + "\n")


# ---------------------------------------------------------------------------
# Fixture: full all-pass verdict directory
# ---------------------------------------------------------------------------


@pytest.fixture
def verdict_dir(tmp_path: Path) -> Path:
    """Directory with one passing verdict per control."""
    d = tmp_path / "verdicts"
    d.mkdir()
    _write(d / "block_length.json", _envelope(BLOCK_LENGTH_CONTROL_ID, _block_length_result()))
    _write(d / "power_sweep.json", _envelope(POWER_SWEEP_CONTROL_ID, _power_sweep_result()))
    _write(
        d / "pseudorandom.json",
        _envelope(PSEUDORANDOM_CONTROL_ID, _uniformity_result(PSEUDORANDOM_CONTROL_ID)),
    )
    _write(
        d / "shuffled_event.json",
        _envelope(
            SHUFFLED_EVENT_CONTROL_ID,
            _uniformity_result(SHUFFLED_EVENT_CONTROL_ID, synthetic_stand_in=False),
        ),
    )
    _write(
        d / "xor_ablation.json",
        _envelope(XOR_ABLATION_CONTROL_ID, _xor_ablation_result()),
    )
    return d


@pytest.fixture
def config_path(tmp_path: Path) -> Path:
    """A registered.yaml stand-in created *before* the verdict files."""
    p = tmp_path / "registered.yaml"
    p.write_text("# locked configuration\n")
    # Push mtime backwards so all verdict files are strictly newer.
    past = time.time() - 3600.0
    os.utime(p, (past, past))
    return p


# ---------------------------------------------------------------------------
# All-pass baseline
# ---------------------------------------------------------------------------


class TestAllPass:
    def test_lock_in_permitted(self, verdict_dir: Path, config_path: Path) -> None:
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted
        # No REFUSAL or BLOCKING entries when calibration passes.
        assert _refusals(verdict) == []
        assert _blockings(verdict) == []
        # WARNING entries are expected even on a clean run because
        # outcomes 1 / 7 / 8 are Phase-5 / post-hoc dependent and
        # always demoted today. (Outcome 6 transitioned out of the
        # unreachable set when Phase 4 became library-complete on
        # 2026-05-16 — see docs/phase4_diagnostics.md chunk-6 follow-up.)
        warnings = _warnings(verdict)
        assert len(warnings) == 3
        for outcome in (1, 7, 8):
            assert any(f"outcome {outcome}" in w for w in warnings)
        assert verdict.config_audit_passed
        assert verdict.git_commit_audit_passed
        assert verdict.temporal_consistency_passed

    def test_returns_lockinverdict_instance(self, verdict_dir: Path, config_path: Path) -> None:
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert isinstance(verdict, LockInVerdict)
        assert len(verdict.verdict_files_read) == 5

    def test_verdicts_keyed_by_control_id(self, verdict_dir: Path, config_path: Path) -> None:
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert set(verdict.verdicts) == {
            BLOCK_LENGTH_CONTROL_ID,
            POWER_SWEEP_CONTROL_ID,
            PSEUDORANDOM_CONTROL_ID,
            SHUFFLED_EVENT_CONTROL_ID,
            XOR_ABLATION_CONTROL_ID,
        }

    def test_phase_5_and_post_hoc_outcomes_marked_unreachable(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        verdict = aggregate_verdicts(verdict_dir, config_path)
        # Outcomes 1 / 7 / 8 require Phase 5 or the post-hoc
        # instrumental-confound infrastructure — not yet built. Outcome
        # 6 was in this set until Phase 4 went library-complete on
        # 2026-05-16; see docs/phase4_diagnostics.md chunk-6 follow-up.
        for outcome in (1, 7, 8):
            assert outcome in verdict.unreachable_outcomes
            assert outcome not in verdict.reachable_outcomes
            assert any(
                "not yet implemented" in r.lower() for r in verdict.unreachable_outcomes[outcome]
            )

    def test_implementable_outcomes_all_reachable(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        verdict = aggregate_verdicts(verdict_dir, config_path)
        # Outcome 6 is included from 2026-05-16: Phase 4 is
        # library-complete and Outcome 6 (Event-independent anomaly
        # structure) depends only on Phase 4. No §6.8 control gate
        # demotes Outcome 6, so it stays reachable on the standard
        # clean-calibration fixture.
        for outcome in (2, 3, 4, 5, 6):
            assert verdict.reachable_outcomes.get(outcome) is True
            assert outcome not in verdict.unreachable_outcomes

    def test_outcome_6_not_in_unimplementable_set(self) -> None:
        """Outcome 6 transitioned out of ``_NOT_YET_IMPLEMENTABLE_OUTCOMES``
        when Phase 4 went library-complete (2026-05-16).

        Direct constant check — pins the substantive change of the
        2026-05-16 follow-up cleanup. Outcomes 1 / 7 / 8 remain
        until Phase 5 / post-hoc diagnostics land.
        """
        from gcpsig.controls.runners.aggregator import _NOT_YET_IMPLEMENTABLE_OUTCOMES

        assert 6 not in _NOT_YET_IMPLEMENTABLE_OUTCOMES
        # Outcome 1 lost its Phase 4 reason on the same date; only
        # Phase 5 remains. Pin the reason list shape.
        assert _NOT_YET_IMPLEMENTABLE_OUTCOMES[1] == [
            "Phase 5 (network correlation) not yet implemented"
        ]
        # Outcomes 7 and 8 unchanged.
        assert 7 in _NOT_YET_IMPLEMENTABLE_OUTCOMES
        assert 8 in _NOT_YET_IMPLEMENTABLE_OUTCOMES

    def test_outcome_6_reachable_with_phase4_enriched_verdict(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """Behavioural complement to ``test_outcome_6_not_in_unimplementable_set``.

        Adds a synthetic Phase 4 verdict with
        ``verdict_zone="enriched"`` to the standard verdict directory
        and asserts the aggregator does not flag Outcome 6 as
        unreachable. The aggregator's reachability logic does not
        actually consult the Phase 4 verdict's zone for Outcome 6's
        reachability (no ``_OUTCOMES_DEPENDING_ON`` gate demotes
        Outcome 6); this test confirms the absence of any hidden
        coupling — adding a successful Phase 4 verdict produces no
        Outcome-6 demotion path.
        """
        # Build a minimal Phase 4 envelope inline (mirrors the
        # chunk-6 test helper without coupling to its module).
        phase4_envelope: dict[str, Any] = {
            "schema_version": "1",
            "control_id": "phase4_anomaly_scan",
            "timestamp": _FIXED_TIMESTAMP,
            "git_commit": _FIXED_GIT_COMMIT,
            "notes": "synthetic enriched verdict for follow-up test",
            "result": {
                "enrichment_verdict": {
                    "verdict_zone": "enriched",
                    "p_value": 0.001,
                    "block_length_seconds": 3600,
                    "n_bootstrap_resamples": 200,
                    "observation": {
                        "n_events_overlapping": 10,
                        "n_events_total": 1,
                        "top_k": 500,
                        "base_rate": 0.001,
                        "expected_overlap_count": 0.5,
                        "precision_at_k": 0.02,
                        "precision_multiplier": 20.0,
                        "n_inf_in_top_k": 0,
                    },
                    "config_echo": {},
                },
                "synthetic_stand_in": False,
                "block_length_calibration": {
                    "control_id": "§9.3",
                    "block_length_seconds": 3600,
                    "passed": True,
                },
                "config_echo": {"synthetic_stand_in": False},
                "passed": True,
                "severity": None,
            },
        }
        _write(verdict_dir / "phase4_anomaly_scan.json", phase4_envelope)

        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert 6 not in verdict.unreachable_outcomes
        assert verdict.reachable_outcomes.get(6) is True


# ---------------------------------------------------------------------------
# Severity prefixes (REFUSAL / BLOCKING / WARNING)
# ---------------------------------------------------------------------------


class TestSeverityPrefixes:
    def test_every_entry_has_known_prefix(self, verdict_dir: Path, config_path: Path) -> None:
        # Force at least one entry of each severity.
        (verdict_dir / "block_length.json").unlink()  # → BLOCKING
        path = verdict_dir / "xor_ablation.json"
        _write(
            path,
            _envelope(
                XOR_ABLATION_CONTROL_ID,
                _xor_ablation_result(),
                git_commit=GIT_COMMIT_UNAVAILABLE,  # → REFUSAL
            ),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        for entry in verdict.lock_in_failure_reasons:
            assert (
                entry.startswith(_REFUSAL_PREFIX)
                or entry.startswith(_BLOCKING_PREFIX)
                or entry.startswith(_WARNING_PREFIX)
            ), f"untagged entry: {entry!r}"
        assert _refusals(verdict), "expected at least one REFUSAL entry"
        assert _blockings(verdict), "expected at least one BLOCKING entry"
        # WARNING entries always present (Phase-4/5 preempted outcomes).
        assert _warnings(verdict), "expected at least one WARNING entry"
        # REFUSAL + BLOCKING present → lock-in refused.
        assert not verdict.lock_in_permitted

    def test_lock_in_permitted_when_only_warnings(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        # Fail one pass-through gate; blocking gates still pass.
        _write(
            verdict_dir / "xor_ablation.json",
            _envelope(XOR_ABLATION_CONTROL_ID, _xor_ablation_result(passed=False)),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert _refusals(verdict) == []
        assert _blockings(verdict) == []
        assert verdict.lock_in_permitted
        # The WARNING list surfaces the demotion the operator should
        # still reckon with — so the lock-in doesn't look deceptively
        # clean.
        warnings = _warnings(verdict)
        assert any("outcome 4" in w and XOR_ABLATION_CONTROL_ID in w for w in warnings)


# ---------------------------------------------------------------------------
# Refusal condition 1: git_commit == 'unknown'
# ---------------------------------------------------------------------------


class TestRefusalGitCommit:
    def test_unknown_git_commit_refuses_lock_in(self, verdict_dir: Path, config_path: Path) -> None:
        # Rewrite the §9.3 verdict with git_commit='unknown'.
        path = verdict_dir / "block_length.json"
        envelope = _envelope(
            BLOCK_LENGTH_CONTROL_ID,
            _block_length_result(),
            git_commit=GIT_COMMIT_UNAVAILABLE,
        )
        _write(path, envelope)

        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert not verdict.git_commit_audit_passed
        # The matching failure entry must be tagged REFUSAL.
        assert any("git commit" in r and BLOCK_LENGTH_CONTROL_ID in r for r in _refusals(verdict))


# ---------------------------------------------------------------------------
# Refusal condition 2: config_echo deviation from pre-reg defaults
# ---------------------------------------------------------------------------


class TestRefusalConfigDeviation:
    def test_power_sweep_c_grid_deviation_refuses(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        path = verdict_dir / "power_sweep.json"
        envelope = _envelope(
            POWER_SWEEP_CONTROL_ID,
            _power_sweep_result(c_grid=[1.0, 2.0, 3.0]),  # missing 1.5
        )
        _write(path, envelope)

        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert not verdict.config_audit_passed
        assert any(
            f"{POWER_SWEEP_CONTROL_ID}.c_grid" in failure
            for failure in verdict.config_audit_failures
        )
        # And the same deviation surfaces as a REFUSAL entry.
        assert any(f"{POWER_SWEEP_CONTROL_ID}.c_grid" in r for r in _refusals(verdict))

    def test_block_length_threshold_deviation_refuses(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        path = verdict_dir / "block_length.json"
        result = _block_length_result(
            criterion_overrides={"threshold": 0.05},  # not the pre-reg 0.1
        )
        _write(path, _envelope(BLOCK_LENGTH_CONTROL_ID, result))

        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert not verdict.config_audit_passed
        assert any(
            f"{BLOCK_LENGTH_CONTROL_ID}.threshold" in failure
            for failure in verdict.config_audit_failures
        )
        assert any(f"{BLOCK_LENGTH_CONTROL_ID}.threshold" in r for r in _refusals(verdict))


# ---------------------------------------------------------------------------
# Refusal condition 3: §6.8.2 against synthetic stand-in
# ---------------------------------------------------------------------------


class TestRefusalSyntheticStandIn:
    def test_missing_flag_refuses(self, verdict_dir: Path, config_path: Path) -> None:
        # Rewrite §6.8.2 without the synthetic_stand_in marker.
        path = verdict_dir / "shuffled_event.json"
        _write(
            path,
            _envelope(
                SHUFFLED_EVENT_CONTROL_ID,
                _uniformity_result(SHUFFLED_EVENT_CONTROL_ID),  # no flag
            ),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert any(
            "synthetic-stand-in" in r and SHUFFLED_EVENT_CONTROL_ID in r for r in _refusals(verdict)
        )

    def test_true_flag_refuses(self, verdict_dir: Path, config_path: Path) -> None:
        # synthetic_stand_in=True is explicitly the "not real archive" state.
        path = verdict_dir / "shuffled_event.json"
        _write(
            path,
            _envelope(
                SHUFFLED_EVENT_CONTROL_ID,
                _uniformity_result(SHUFFLED_EVENT_CONTROL_ID, synthetic_stand_in=True),
            ),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert any("synthetic-stand-in" in r for r in _refusals(verdict))


# ---------------------------------------------------------------------------
# Refusal condition 4: verdict file older than registered.yaml
# ---------------------------------------------------------------------------


class TestRefusalTemporalConsistency:
    def test_verdict_predates_config_refuses(self, verdict_dir: Path, config_path: Path) -> None:
        # Touch config_path to be newer than the §9.3 verdict.
        future = time.time() + 3600.0
        os.utime(config_path, (future, future))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert not verdict.temporal_consistency_passed
        assert any("temporal consistency" in r for r in _refusals(verdict))


# ---------------------------------------------------------------------------
# Blocking gates (lock-in-blocking content failures)
# ---------------------------------------------------------------------------


class TestBlockingGates:
    def test_missing_block_length_verdict_refuses(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        (verdict_dir / "block_length.json").unlink()
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert any(BLOCK_LENGTH_CONTROL_ID in r and "missing" in r for r in _blockings(verdict))

    def test_power_sweep_phi_failure_refuses(self, verdict_dir: Path, config_path: Path) -> None:
        _write(
            verdict_dir / "power_sweep.json",
            _envelope(
                POWER_SWEEP_CONTROL_ID,
                _power_sweep_result(phi_scaling_passed=False, selected_c=None),
            ),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert any("phi_scaling_passed=False" in r for r in _blockings(verdict))
        assert any("selected_c=None" in r for r in _blockings(verdict))

    def test_power_sweep_effect_size_failure_refuses(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        _write(
            verdict_dir / "power_sweep.json",
            _envelope(
                POWER_SWEEP_CONTROL_ID,
                _power_sweep_result(effect_size_threshold_passed=False),
            ),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert any("effect_size_threshold_passed=False" in r for r in _blockings(verdict))


# ---------------------------------------------------------------------------
# Pass-through gates: lock-in still allowed; specific outcomes demoted
# ---------------------------------------------------------------------------


class TestPassThroughGates:
    def test_xor_failure_demotes_only_outcome_4(self, verdict_dir: Path, config_path: Path) -> None:
        _write(
            verdict_dir / "xor_ablation.json",
            _envelope(XOR_ABLATION_CONTROL_ID, _xor_ablation_result(passed=False)),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        # The XOR ablation is a *pass-through* gate — lock-in is still
        # permitted, but outcome 4 (the XOR-compatible interpretation)
        # becomes unreachable.
        assert verdict.lock_in_permitted
        assert _refusals(verdict) == []
        assert _blockings(verdict) == []
        assert 4 in verdict.unreachable_outcomes
        assert any(XOR_ABLATION_CONTROL_ID in reason for reason in verdict.unreachable_outcomes[4])
        # The demotion surfaces as a WARNING in lock_in_failure_reasons.
        assert any("outcome 4" in w and XOR_ABLATION_CONTROL_ID in w for w in _warnings(verdict))
        # Outcomes 2, 3, 5 must remain reachable: §6.8.4 only demotes
        # outcome 4 per the spec.
        for outcome in (2, 3, 5):
            assert verdict.reachable_outcomes.get(outcome) is True

    def test_synthetic_injection_failure_demotes_4_and_5(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        _write(
            verdict_dir / "power_sweep.json",
            _envelope(
                POWER_SWEEP_CONTROL_ID,
                _power_sweep_result(synthetic_injection_passed=False),
            ),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        # synthetic_injection_passed=False does NOT block lock-in.
        assert verdict.lock_in_permitted
        # Per spec: §6.8.3 failure demotes outcomes 1, 4, 5. 1 is
        # already Phase-N preempted, so among implementable outcomes
        # we expect 4 and 5 to be unreachable, 2 and 3 reachable.
        assert 4 in verdict.unreachable_outcomes
        assert 5 in verdict.unreachable_outcomes
        assert verdict.reachable_outcomes.get(2) is True
        assert verdict.reachable_outcomes.get(3) is True

    def test_pseudorandom_failure_demotes_rejection_side_outcomes(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        _write(
            verdict_dir / "pseudorandom.json",
            _envelope(
                PSEUDORANDOM_CONTROL_ID,
                _uniformity_result(PSEUDORANDOM_CONTROL_ID, passed=False),
            ),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        # §6.8.1 failure does not block lock-in.
        assert verdict.lock_in_permitted
        # Per spec: §6.8.1 demotes outcomes 1, 3, 4, 5, 7. Among
        # implementable: 3, 4, 5 unreachable; 2 (Full null) reachable.
        for outcome in (3, 4, 5):
            assert outcome in verdict.unreachable_outcomes
        assert verdict.reachable_outcomes.get(2) is True


# ---------------------------------------------------------------------------
# All-fail demotion
# ---------------------------------------------------------------------------


class TestAllCalibrationFail:
    def test_every_implementable_outcome_demoted(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        # Fail every pass-through gate; keep the blocking gates passing
        # so lock-in is still permitted (just with no reachable outcomes).
        _write(
            verdict_dir / "pseudorandom.json",
            _envelope(
                PSEUDORANDOM_CONTROL_ID,
                _uniformity_result(PSEUDORANDOM_CONTROL_ID, passed=False),
            ),
        )
        _write(
            verdict_dir / "shuffled_event.json",
            _envelope(
                SHUFFLED_EVENT_CONTROL_ID,
                _uniformity_result(
                    SHUFFLED_EVENT_CONTROL_ID,
                    passed=False,
                    synthetic_stand_in=False,
                ),
            ),
        )
        _write(
            verdict_dir / "power_sweep.json",
            _envelope(
                POWER_SWEEP_CONTROL_ID,
                _power_sweep_result(synthetic_injection_passed=False),
            ),
        )
        _write(
            verdict_dir / "xor_ablation.json",
            _envelope(XOR_ABLATION_CONTROL_ID, _xor_ablation_result(passed=False)),
        )

        verdict = aggregate_verdicts(verdict_dir, config_path)
        # Lock-in is still permitted: pass-through gates don't block.
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        # Outcomes 3, 4, 5 are the rejection-side implementable outcomes
        # and are demoted by §6.8.1 / §6.8.2 / §6.8.3 / §6.8.4 failure.
        for outcome in (3, 4, 5):
            assert outcome in verdict.unreachable_outcomes
        # Outcome 2 (Full null) survives because the §6.8.1 / §6.8.2
        # demotion table covers rejection-side claims only — the null
        # claim is interpreted differently per the spec rationale
        # ("Test A Type-I calibration uncertain — demotes outcomes that
        # depend on rejection-side claims from Test A").
        assert verdict.reachable_outcomes.get(2) is True


# ---------------------------------------------------------------------------
# Structural errors
# ---------------------------------------------------------------------------


class TestStructuralErrors:
    def test_missing_verdict_dir_raises(self, tmp_path: Path, config_path: Path) -> None:
        with pytest.raises(FileNotFoundError, match="verdict directory"):
            aggregate_verdicts(tmp_path / "does-not-exist", config_path)

    def test_missing_config_raises(self, verdict_dir: Path, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError, match="config file"):
            aggregate_verdicts(verdict_dir, tmp_path / "missing-config.yaml")

    def test_duplicate_control_id_raises(self, verdict_dir: Path, config_path: Path) -> None:
        # Two verdict files claiming the same control_id is a structural
        # error (the runner directory should have at most one verdict
        # per calibration step).
        _write(
            verdict_dir / "block_length_v2.json",
            _envelope(BLOCK_LENGTH_CONTROL_ID, _block_length_result()),
        )
        with pytest.raises(ValueError, match="duplicate verdict"):
            aggregate_verdicts(verdict_dir, config_path)

    def test_malformed_json_raises(self, verdict_dir: Path, config_path: Path) -> None:
        (verdict_dir / "bogus.json").write_text("not json{")
        with pytest.raises(ValueError, match="not valid JSON"):
            aggregate_verdicts(verdict_dir, config_path)

    def test_missing_required_field_raises(self, verdict_dir: Path, config_path: Path) -> None:
        # Remove a required envelope field.
        incomplete = _envelope(BLOCK_LENGTH_CONTROL_ID, _block_length_result())
        incomplete.pop("git_commit")
        # Use a fresh filename so it doesn't clash with the existing
        # block_length.json (which would itself trigger the duplicate-
        # control_id check first).
        (verdict_dir / "block_length.json").unlink()
        _write(verdict_dir / "block_length.json", incomplete)
        with pytest.raises(ValueError, match="missing required fields"):
            aggregate_verdicts(verdict_dir, config_path)
