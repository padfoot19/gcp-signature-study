"""Tests for :mod:`gcpsig.controls.runners.aggregator`."""

from __future__ import annotations

import json
import math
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
    _OUTCOMES_DEPENDING_ON,
    _OUTCOMES_MISSING_PHASE4_CONTROL,
    KNOWN_CONTROL_IDS,
    PHASE4_ENRICHMENT_CONTROL_ID,
    PREREGISTERED_DEFAULTS,
    SEVERITY_BLOCKING,
    SEVERITY_REFUSAL,
    SEVERITY_WARNING,
    TIMING_ARCHIVE_CONTROL_ID,
    LockInVerdict,
    aggregate_verdicts,
)
from gcpsig.controls.runners.block_length import CONTROL_ID as BLOCK_LENGTH_CONTROL_ID
from gcpsig.controls.runners.block_length import DEFAULT_MAX_LAG_SECONDS, DEFAULT_THRESHOLD
from gcpsig.controls.runners.phase4_enrichment_control import (
    CONTROL_ID as _RUNNER_PHASE4_ENRICHMENT_CONTROL_ID,
)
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
    phase5_injection_passed: bool = True,
    selected_c: float | None = 1.5,
    **config_overrides: Any,
) -> dict[str, Any]:
    """A minimal PowerSweepResult-shaped dict with pre-reg defaults."""
    expected = PREREGISTERED_DEFAULTS[POWER_SWEEP_CONTROL_ID]
    config_echo: dict[str, Any] = {
        "injection": expected["injection"],
        "depth": 5,
        "T_seconds": 900,
        "c_grid": list(expected["c_grid"]),
        "magnitude_grid": list(expected["magnitude_grid"]),
        "n_simulations_per_cell": 200,
        "B": 10_000,
        "n_event_paths": 20,
        "n_baseline_paths": 20,
        "n_eggs_per_window": expected["n_eggs_per_window"],
        "alpha_rejection": expected["alpha_rejection"],
        "alpha_type_i": expected["alpha_type_i"],
        "selection_magnitude": expected["selection_magnitude"],
        "target_power": expected["target_power"],
        "target_magnitude": expected["target_magnitude"],
        "monotonic_tolerance": expected["monotonic_tolerance"],
        "realistic_rho": 0.067,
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
        "phase5_simulation_grid": {},
        "phase5_injection_passed": phase5_injection_passed,
        "phase5_injection_failure_reason": None,
        "power_at_realistic_rho": 0.4,
        "phase5_power_at_realistic_rho": 0.2,
        "injection": expected["injection"],
        "criterion": {},
        "n_simulations_per_cell": 200,
        "B": 10_000,
        "config_echo": config_echo,
    }


def _uniformity_result(
    control_id: str,
    *,
    passed: bool = True,
    phase5_passed: bool = True,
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
        "phase5_joint_p_values": [],
        "phase5_joint_ks_statistic": 0.05,
        "phase5_joint_ks_p_value": 0.4,
        "phase5_d2_p_values": [],
        "phase5_d2_ks_statistic": 0.05,
        "phase5_d2_ks_p_value": 0.4,
        "phase5_passed": phase5_passed,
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
        # WARNING entries on a clean run: outcomes 7 / 9 / 10 are
        # not-yet-implementable (post-hoc Phase 6, §6.9 battery); outcome 8 is
        # reachable and null-side-calibrated but lacks a Phase-5
        # positive-detection (power) control; outcome 8 *also* has no §7.7
        # mundane-mechanism attribution route until §6.9.9 is built (added
        # 2026-09-02); and the §6.8.5 Phase-4 enrichment control (owed by
        # outcomes {1, 3, 4, 5}) is absent here → "not run" — six warnings.
        # Outcomes 1 and 6 are otherwise fully gated.
        warnings = _warnings(verdict)
        assert len(warnings) == 6
        for outcome in (7, 9, 10):  # not-yet-implementable → demoted
            assert any(f"outcome {outcome}" in w and "demoted" in w for w in warnings)
        assert any("outcome 8" in w and "positive-detection" in w for w in warnings)
        # §7.7 requires the attribution caveat be "explicitly recorded". Until 2026-09-02
        # the aggregator contained no occurrence of "6.9.9" at all, so a lock-in run could
        # report Outcome 8 as confirmatory with nothing saying the battery could not have
        # attributed it.
        assert any("outcome 8" in w and "§6.9.9" in w for w in warnings)
        # §6.8.5 Phase-4 enrichment control owed by {1, 3, 4, 5} (Outcome 6, a
        # Phase-5 outcome, is deliberately not among them).
        phase4_w = [w for w in warnings if "Phase-4 enrichment verdict" in w]
        assert len(phase4_w) == 1
        assert "{1, 3, 4, 5}" in phase4_w[0]
        assert "has not been run" in phase4_w[0]
        # The old null-side owed-control warning is gone (debt closed).
        assert not any("null-side calibration control" in w for w in warnings)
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
        # Outcomes 7 / 9 / 10 need infrastructure not yet built (7: post-hoc
        # Phase 6 instrumental diagnostics; 9 / 10: the §6.9 battery). Outcomes
        # 1 / 6 / 8 left this set on 2026-06-14 when Phase 5 went library-
        # complete (reachable now, but owing a Phase-5 calibration control).
        for outcome in (7, 9, 10):
            assert outcome in verdict.unreachable_outcomes
            assert outcome not in verdict.reachable_outcomes
            assert any(
                "not yet implemented" in r.lower() for r in verdict.unreachable_outcomes[outcome]
            )

    def test_implementable_outcomes_all_reachable(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        verdict = aggregate_verdicts(verdict_dir, config_path)
        # On the clean fixture every implemented outcome is reachable: all
        # twelve §7.4 outcomes except the not-yet-implementable 7 / 9 / 10.
        # Outcomes 1 / 6 / 8 are reachable here too — they owe a Phase-5
        # calibration control (a separate WARNING) but that does not move them
        # out of reachable_outcomes.
        for outcome in (1, 2, 3, 4, 5, 6, 8, 11, 12):
            assert verdict.reachable_outcomes.get(outcome) is True
            assert outcome not in verdict.unreachable_outcomes

    def test_not_yet_implementable_and_owed_constants(self) -> None:
        """Pin the post-amendment outcome-infrastructure constants.

        2026-06-15: §6.8.1/§6.8.2 gained Phase-5 arms and §6.8.3 was retargeted
        to generator (ii), closing the Phase-5 *null-side* debt
        (``_OUTCOMES_OWED_PHASE5_CONTROL`` empty). 2026-06-24/25: the §6.8(v)
        generator-(v) Outcome-8 positive-detection control (on the M_b primary)
        closed the *positive-detection* gap, so
        ``_OUTCOMES_MISSING_PHASE5_POWER_CONTROL`` is now empty too. What remains
        unimplementable is 7 (post-hoc Phase 6) and 9 / 10 (the §6.9 battery).
        """
        from gcpsig.controls.runners.aggregator import (
            _NOT_YET_IMPLEMENTABLE_OUTCOMES,
            _OUTCOMES_MISSING_PHASE5_POWER_CONTROL,
            _OUTCOMES_OWED_PHASE5_CONTROL,
            PREREGISTERED_DEFAULTS,
        )
        from gcpsig.controls.runners.power_sweep import OUTCOME8_CONTROL_ID

        assert set(_NOT_YET_IMPLEMENTABLE_OUTCOMES) == {7, 9, 10}
        assert _OUTCOMES_OWED_PHASE5_CONTROL == frozenset()
        # Closed by the §6.8(v) generator-(v) control (amendments 2026-06-24/25).
        assert _OUTCOMES_MISSING_PHASE5_POWER_CONTROL == frozenset()
        # The §6.8(v) control is recognised and provenance-audited.
        assert OUTCOME8_CONTROL_ID in PREREGISTERED_DEFAULTS

    def test_outcome8_power_control_surfacing(self) -> None:
        """The §6.8(v) control's per-run status is surfaced non-blockingly."""
        from gcpsig.controls.runners.aggregator import (
            _OUTCOME_NAMES,
            _warning_entries_for_outcome8_power_control,
        )
        from gcpsig.controls.runners.power_sweep import OUTCOME8_CONTROL_ID

        # Reachable + no verdict → "not been run".
        absent = _warning_entries_for_outcome8_power_control({8: True}, {})
        assert len(absent) == 1
        assert "has not been run" in absent[0]
        # Reachable + passed → no warning (fully gated).
        passed = _warning_entries_for_outcome8_power_control(
            {8: True}, {OUTCOME8_CONTROL_ID: {"result": {"passed": True}}}
        )
        assert passed == []
        # Reachable + failed → a non-blocking reported-finding WARNING.
        failed = _warning_entries_for_outcome8_power_control(
            {8: True},
            {
                OUTCOME8_CONTROL_ID: {
                    "result": {"passed": False, "failure_reason": "no clean window"}
                }
            },
        )
        assert len(failed) == 1
        assert failed[0].startswith("WARNING:")
        assert "reported finding" in failed[0]
        assert "no clean window" in failed[0]
        # Outcome 8 not reachable → nothing surfaced.
        assert _warning_entries_for_outcome8_power_control({8: False}, {}) == []
        # The warning names the outcome it is about. The "8" in the text is a literal
        # while the name is a lookup, so the two can drift apart: a warning reading
        # "outcome 8 (Apparent signal traced to instrumental confounds)" is Outcome 7's
        # name on Outcome 8's row, and a reader acting on the lock-in report would be
        # reading about the wrong outcome.
        assert _OUTCOME_NAMES[8] in failed[0]
        assert _OUTCOME_NAMES[8] in absent[0]

    @pytest.mark.parametrize(
        ("entries_for", "reachable", "control_id_of"),
        [
            (
                "_warning_entries_for_outcome8_power_control",
                {8: True},
                "gcpsig.controls.runners.power_sweep:OUTCOME8_CONTROL_ID",
            ),
            (
                "_warning_entries_for_phase4_control",
                {1: True},
                "gcpsig.controls.runners.aggregator:PHASE4_ENRICHMENT_CONTROL_ID",
            ),
        ],
        ids=["outcome8", "phase4"],
    )
    def test_a_verdict_without_a_passed_flag_does_not_read_as_cleared(
        self, entries_for: str, reachable: dict[int, bool], control_id_of: str
    ) -> None:
        """``result.get("passed", False)`` is fail-safe, and only its non-default arm ran.

        Both surfacing helpers read a verdict envelope written by a *separate* run and
        parsed back from JSON, so a truncated, older or hand-edited artifact whose
        ``result`` block has no ``passed`` key is exactly what the default exists for.
        Flipped to ``True`` that artifact clears the control silently — the one
        direction that matters, because these helpers exist to stop a reachable outcome
        looking fully gated when its control has not demonstrated anything. Every
        existing fixture supplies the key explicitly, so the default was never read.
        """
        import importlib

        from gcpsig.controls.runners import aggregator as agg

        module_path, attr = control_id_of.split(":")
        control_id = getattr(importlib.import_module(module_path), attr)
        entries = getattr(agg, entries_for)(reachable, {control_id: {"result": {}}})
        assert len(entries) == 1
        assert entries[0].startswith("WARNING:")
        assert "did not pass" in entries[0]
        # An empty envelope is the same story one level up.
        assert len(getattr(agg, entries_for)(reachable, {control_id: {}})) == 1

    def test_outcome_5_reachable_with_phase4_enriched_verdict(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """Adding a Phase-4 enriched verdict does not demote Outcome 5.

        Outcome 5 (Event-independent anomaly structure) is the Phase-4
        outcome under the amended §7.4. No ``_OUTCOMES_DEPENDING_ON`` gate
        demotes it (it is not a Phase-3-rejection outcome), so adding a
        successful Phase 4 verdict to the clean fixture leaves it reachable —
        confirming the absence of any hidden coupling.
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
                    "null_mean_overlap_count": 0.5,
                    "event_odds_ratio": 20.0,
                    "observation": {
                        "n_events_overlapping": 10,
                        "n_events_total": 1,
                        "top_k": 500,
                        "base_rate": 0.001,
                        "expected_overlap_count": 0.5,
                        "precision_at_k": 0.02,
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
        assert 5 not in verdict.unreachable_outcomes
        assert verdict.reachable_outcomes.get(5) is True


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
    def test_xor_failure_demotes_level_interpretation_outcomes(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        _write(
            verdict_dir / "xor_ablation.json",
            _envelope(XOR_ABLATION_CONTROL_ID, _xor_ablation_result(passed=False)),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        # The XOR ablation is a *pass-through* gate — lock-in is still
        # permitted, but the §7.6 level-interpretation outcomes 4 (level-2
        # dominant) and 12 (level-1 dominant) become unreachable.
        assert verdict.lock_in_permitted
        assert _refusals(verdict) == []
        assert _blockings(verdict) == []
        for outcome in (4, 12):
            assert outcome in verdict.unreachable_outcomes
            assert any(
                XOR_ABLATION_CONTROL_ID in reason
                for reason in verdict.unreachable_outcomes[outcome]
            )
            assert any(
                f"outcome {outcome}" in w and XOR_ABLATION_CONTROL_ID in w
                for w in _warnings(verdict)
            )
        # Outcomes 2, 3, 5 remain reachable: §6.8.4 demotes only 4 and 12.
        for outcome in (2, 3, 5):
            assert verdict.reachable_outcomes.get(outcome) is True

    def test_synthetic_injection_failure_demotes_detection_outcomes(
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
        # §6.8.3 failure demotes the positive-detection outcomes 1, 4, 6.
        for outcome in (1, 4, 6):
            assert outcome in verdict.unreachable_outcomes
        # Outcomes not gated by the power sweep stay reachable.
        for outcome in (2, 3, 5):
            assert verdict.reachable_outcomes.get(outcome) is True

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
        # §6.8.1 demotes the Phase-3 rejection-side outcomes 1, 3, 4, 6, 7, 12
        # (7 is also not-yet-implementable). Outcomes 2 (Full null) and 5
        # (Event-independent anomaly) are not rejection-side and stay reachable.
        for outcome in (1, 3, 4, 6, 12):
            assert outcome in verdict.unreachable_outcomes
        assert verdict.reachable_outcomes.get(2) is True
        assert verdict.reachable_outcomes.get(5) is True

    def test_phase5_null_control_failure_demotes_phase5_side(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        # §6.8.1 Phase-3 K-S passes but its *Phase-5* arm is non-null
        # (phase5_passed=False): the ".phase5" gate fails and demotes the
        # Phase-5 rejection side {1, 4, 6, 8} — this is where outcome 8's null-side
        # control finally bites, and where outcome 4 has rested since amendment
        # 2026-09-18 (third entry) made it need the Phase-5 relational resolution.
        # Phase-3-only outcomes (3, 12) stay reachable.
        _write(
            verdict_dir / "pseudorandom.json",
            _envelope(
                PSEUDORANDOM_CONTROL_ID,
                _uniformity_result(PSEUDORANDOM_CONTROL_ID, passed=True, phase5_passed=False),
            ),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted
        for outcome in (1, 4, 6, 8):
            assert outcome in verdict.unreachable_outcomes
            assert any("phase5_passed=False" in r for r in verdict.unreachable_outcomes[outcome])
        for outcome in (2, 3, 5, 12):
            assert verdict.reachable_outcomes.get(outcome) is True

    def test_power_sweep_phase5_failure_demotes_1_4_and_6_not_8(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        # §6.8.3's Phase-5 power arm fails (phase5_injection_passed=False) while
        # everything else passes. It gates the Phase-5 *positive detection* of
        # outcomes 1 and 6 — but NOT 8, whose distinguishing alternative no §6.8
        # generator injects. So 1 and 6 demote; 8 stays reachable (it has its
        # null-side controls and is separately flagged as missing a power control).
        _write(
            verdict_dir / "power_sweep.json",
            _envelope(
                POWER_SWEEP_CONTROL_ID,
                _power_sweep_result(phase5_injection_passed=False),
            ),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted
        for outcome in (1, 4, 6):
            assert outcome in verdict.unreachable_outcomes
            assert any(
                "phase5_injection_passed=False" in r for r in verdict.unreachable_outcomes[outcome]
            )
        # Outcome 8 is NOT demoted by the §6.8.3 Phase-5 gate.
        assert verdict.reachable_outcomes.get(8) is True
        # And outcomes gated only by other controls stay reachable.
        for outcome in (2, 3, 5, 12):
            assert verdict.reachable_outcomes.get(outcome) is True


# ---------------------------------------------------------------------------
# All-fail demotion
# ---------------------------------------------------------------------------


class TestAllCalibrationFail:
    def test_all_gates_fail_demotes_rejection_side(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        # Fail every pass-through gate; keep the blocking gates passing
        # so lock-in is still permitted (rejection-side outcomes demoted).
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
        # The union of the four gates' demotion sets is the Phase-3
        # rejection-side {1, 3, 4, 6, 12} (plus 7, already not-yet-
        # implementable); all unreachable when every gate fails.
        for outcome in (1, 3, 4, 6, 12):
            assert outcome in verdict.unreachable_outcomes
        # Outcomes the gates do not cover survive: 2 (Full null), 5
        # (Event-independent anomaly), 8 (Phase-5-only), 11 (Insufficient
        # resolution) — none is a Phase-3 rejection-side claim.
        for outcome in (2, 5, 8, 11):
            assert verdict.reachable_outcomes.get(outcome) is True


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


# ---------------------------------------------------------------------------
# §6.9 battery: recognised + audited, but gates nothing
# ---------------------------------------------------------------------------


def _timing_archive_result(*, rejected: bool = True) -> dict[str, Any]:
    """A minimal §6.9.4 verdict result with audited config (alpha, B)."""
    return {
        "control_id": TIMING_ARCHIVE_CONTROL_ID,
        "rejected": rejected,
        "verdict": "consistent with data-handling artefact" if rejected else "not supported",
        "joint_linear_p": 0.001 if rejected else 0.6,
        "joint_linear_statistic": 0.4,
        "config_echo": {"alpha": 0.05, "B": 10_000},
    }


class TestTimingArchiveControlIdInSync:
    def test_aggregator_and_runner_control_id_in_sync(self) -> None:
        from gcpsig.alternatives.timing_archive import CONTROL_ID as RUNNER_ID

        assert TIMING_ARCHIVE_CONTROL_ID == RUNNER_ID


class TestBatteryRecognisedButNotGating:
    def test_timing_archive_verdict_recognised_and_audited_not_gating(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        # Baseline (no §6.9.4 verdict).
        base = aggregate_verdicts(verdict_dir, config_path)
        # Add a §6.9.4 verdict that *rejects* — under §6.8-control polarity a
        # rejection would demote; under §6.9-battery polarity it must not.
        _write(
            verdict_dir / "timing_archive.json",
            _envelope(TIMING_ARCHIVE_CONTROL_ID, _timing_archive_result(rejected=True)),
        )
        after = aggregate_verdicts(verdict_dir, config_path)
        # Recognised (read into the audit trail), provenance audited (no refusal).
        assert TIMING_ARCHIVE_CONTROL_ID in after.verdicts
        assert _refusals(after) == []
        assert after.lock_in_permitted is True
        # Gates nothing: reachability is identical with and without §6.9.4.
        assert after.reachable_outcomes == base.reachable_outcomes
        assert set(after.unreachable_outcomes) == set(base.unreachable_outcomes)

    def test_timing_archive_config_deviation_is_audited(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        # A §6.9.4 verdict whose locked config deviates (B != 10,000) is caught
        # by the config audit — "audited like every verdict".
        bad = _timing_archive_result()
        bad["config_echo"] = {"alpha": 0.05, "B": 5_000}
        _write(verdict_dir / "timing_archive.json", _envelope(TIMING_ARCHIVE_CONTROL_ID, bad))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(
            "config audit" in r and TIMING_ARCHIVE_CONTROL_ID in r for r in _refusals(verdict)
        )


class TestExploratoryAndBatteryNoGate:
    def test_timing_archive_absent_from_demotion_table(self) -> None:
        # §6.9.4 is recognised but enters no gating set: not a demotion gate key,
        # nor any ".phase5"/".synthetic_injection" sub-key.
        for gate_key in _OUTCOMES_DEPENDING_ON:
            assert not gate_key.startswith(TIMING_ARCHIVE_CONTROL_ID)

    def test_exploratory_651_652_absent_from_every_gating_set(self) -> None:
        # §6.9.5/§6.9.6 emit no verdict and gate nothing: no identifier of theirs
        # appears in KNOWN_CONTROL_IDS or the demotion table. Enforced in code,
        # not just intent (the §7.8-supplementary discipline).
        forbidden = ("§6.9.5", "§6.9.6", "day_of_week", "spectral_band")
        for token in forbidden:
            assert all(token not in cid for cid in KNOWN_CONTROL_IDS)
            assert all(token not in gate_key for gate_key in _OUTCOMES_DEPENDING_ON)

    def test_outcome_10_reason_refined_to_conjunction(self) -> None:
        from gcpsig.controls.runners.aggregator import _NOT_YET_IMPLEMENTABLE_OUTCOMES

        reason = " ".join(_NOT_YET_IMPLEMENTABLE_OUTCOMES[10])
        # The refined reason names the §7.7 conjunction and the owed primaries,
        # not the stale "§6.9.4 unbuilt".
        assert "§7.7" in reason
        assert "§6.9.1" in reason and "§6.9.2" in reason and "§6.9.3" in reason
        assert "§6.9.4" in reason  # built, but only the trigger coordinate


# ---------------------------------------------------------------------------
# §6.8.5 Phase-4 enrichment control owed marker
# ---------------------------------------------------------------------------


def _phase4_enrichment_result(
    *,
    passed: bool = True,
    synthetic_stand_in: bool = False,
    failure_reason: str | None = None,
) -> dict[str, Any]:
    """A minimal Phase4EnrichmentControlResult-shaped dict for the aggregator."""
    return {
        "passed": passed,
        "failure_reason": failure_reason,
        "synthetic_stand_in": synthetic_stand_in,
        "criterion": {"name": "§6.8.5 Phase-4 enrichment control"},
        "config_echo": {"synthetic_stand_in": synthetic_stand_in},
    }


class TestPhase4EnrichmentControlMarker:
    def test_marker_is_1_3_4_5_not_6(self) -> None:
        # Canonical §7.4: the outcomes consuming the Phase-4 enrichment verdict
        # are 1 (enrichment conjunct), 3 (fails-enrichment arm), 4 (its
        # fails-enrichment conjunct, since amendment 2026-09-18, third entry) and 5
        # (event-independent anomaly). Outcome 6 is the Phase-5 "aggregate
        # deviation" outcome and must never be gated by a Phase-4 control.
        assert _OUTCOMES_MISSING_PHASE4_CONTROL == frozenset({1, 3, 4, 5})
        assert 6 not in _OUTCOMES_MISSING_PHASE4_CONTROL

    def test_control_id_in_sync(self) -> None:
        assert PHASE4_ENRICHMENT_CONTROL_ID == _RUNNER_PHASE4_ENRICHMENT_CONTROL_ID
        assert PHASE4_ENRICHMENT_CONTROL_ID in KNOWN_CONTROL_IDS

    def test_absent_control_warns_not_run(self, verdict_dir: Path, config_path: Path) -> None:
        verdict = aggregate_verdicts(verdict_dir, config_path)
        w = [x for x in _warnings(verdict) if "Phase-4 enrichment verdict" in x]
        assert len(w) == 1
        assert "has not been run" in w[0]
        assert "{1, 3, 4, 5}" in w[0]

    def test_passed_control_clears_warning(self, verdict_dir: Path, config_path: Path) -> None:
        _write(
            verdict_dir / "phase4_enrichment_control.json",
            _envelope(
                PHASE4_ENRICHMENT_CONTROL_ID,
                _phase4_enrichment_result(passed=True, synthetic_stand_in=False),
            ),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted
        assert not any("Phase-4 enrichment" in x for x in _warnings(verdict))

    def test_failed_control_is_reported_finding_not_block(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        _write(
            verdict_dir / "phase4_enrichment_control.json",
            _envelope(
                PHASE4_ENRICHMENT_CONTROL_ID,
                _phase4_enrichment_result(
                    passed=False,
                    synthetic_stand_in=False,
                    failure_reason="discrimination shortfall",
                ),
            ),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        # A shortfall is a reported finding (generator-(v) precedent), not a
        # lock-in block.
        assert verdict.lock_in_permitted
        w = [x for x in _warnings(verdict) if "did not pass" in x]
        assert len(w) == 1
        assert "reported finding" in w[0] and "discrimination shortfall" in w[0]

    def test_synthetic_stand_in_refuses_lock_in(self, verdict_dir: Path, config_path: Path) -> None:
        _write(
            verdict_dir / "phase4_enrichment_control.json",
            _envelope(
                PHASE4_ENRICHMENT_CONTROL_ID,
                _phase4_enrichment_result(passed=True, synthetic_stand_in=True),
            ),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        # The pseudorandom / real-scan wiring is owed: a synthetic verdict
        # refuses lock-in (mirroring §6.8.2 / phase4_anomaly_scan).
        assert not verdict.lock_in_permitted
        assert any(
            "synthetic_stand_in" in x and PHASE4_ENRICHMENT_CONTROL_ID in x
            for x in _refusals(verdict)
        )


class TestValuesEqualToleranceBand:
    """The comparator's tolerance must absorb float noise and nothing larger.

    ``rel_tol=1e-9`` / ``abs_tol=1e-12`` are not pre-registered numbers, and a
    fixture separating ``1e-9`` from ``1.1e-9`` would need a pair differing by
    1.05e-9 relative — a value the aggregator never sees. Asserting the digits
    would therefore pin an arbitrary choice, which is why a ±10 % mutation of
    either is a genuine equivalence rather than an untested line.

    What the constants must satisfy is a *band*, and that is testable: wide
    enough that JSON round-tripping a locked value never trips the audit, narrow
    enough that a substituted hyperparameter always does. The gap between those
    two is about seven orders of magnitude, which is the real reason ±10 %
    cannot matter — and the reason a tolerance loosened to, say, 1e-3 would be
    caught here rather than silently blinding the config audit.
    """

    @pytest.mark.parametrize("value", [0.05, 1.0, 0.25, 3.0, 300.0, 10000.0])
    def test_json_round_trips_of_locked_values_are_absorbed(self, value: float) -> None:
        from gcpsig.controls.runners.aggregator import _values_equal

        round_tripped = json.loads(json.dumps(value))
        assert _values_equal(round_tripped, value) is True
        # And the adjacent representable floats either side, the worst noise can be.
        assert _values_equal(math.nextafter(value, math.inf), value) is True
        assert _values_equal(math.nextafter(value, -math.inf), value) is True

    @pytest.mark.parametrize(
        ("a", "b"),
        [
            (0.25, 0.5),  # adjacent φ-scaling grid points (LOCKED_PHI_C_GRID)
            (0.5, 1.0),
            (2.0, 3.0),
            (0.05, 0.01),  # a significance level substituted for another
            (10000.0, 1000.0),  # B = 10,000 downgraded an order of magnitude
        ],
    )
    def test_differences_between_distinct_locked_values_are_never_absorbed(
        self, a: float, b: float
    ) -> None:
        from gcpsig.controls.runners.aggregator import _values_equal

        assert _values_equal(a, b) is False
        assert _values_equal(b, a) is False

    def test_the_tolerance_sits_between_float_noise_and_any_real_difference(self) -> None:
        """The band stated as a band, so a loosened tolerance fails here first.

        1e-6 relative is finer than any distinction the pre-registration draws
        between two values, and coarser than any float noise: a tolerance that
        absorbs it has stopped auditing.
        """
        from gcpsig.controls.runners.aggregator import _values_equal

        assert _values_equal(0.05 * (1 + 1e-6), 0.05) is False
        assert _values_equal(0.05 * (1 + 1e-13), 0.05) is True


class TestValuesEqualTypeMismatch:
    """A config value of the wrong *type* must read as unequal, not crash the audit.

    ``_values_equal`` is the comparator the whole config audit runs on, and every
    case it is exercised through has matching types on both sides — a float against
    a float, a list against a list. Its two ``isinstance(...) and isinstance(...)``
    guards exist for the mixed case, and with ``and`` weakened to ``or`` the
    mismatched half enters a branch that cannot handle it: ``float("linear")``
    raises ValueError, ``len(5)`` raises TypeError. The aggregator would die inside
    the audit instead of reporting the deviation — and a config audit that crashes
    on a bad config is strictly worse than one that fails it, because the refusal
    entry is the artefact a reader acts on.

    A recorded value whose type has drifted is exactly the scenario the audit
    exists for: JSON has no schema, so a runner writing ``"0.05"`` or a scalar
    where a grid belongs is a live possibility.
    """

    @pytest.mark.parametrize(
        ("actual", "expected"),
        [
            ("0.05", 0.05),  # float expected, string recorded
            (None, 0.05),
            ({"a": 1}, 0.05),
            (5, [1.0, 2.0]),  # sequence expected, scalar recorded
            ("1.0,2.0", (1.0, 2.0)),
            (None, (1.0, 2.0)),
            ([1.0, 2.0], 0.05),  # and the mirror image of each
            (0.05, [1.0, 2.0]),
        ],
    )
    def test_mismatched_types_are_unequal_and_do_not_raise(
        self, actual: Any, expected: Any
    ) -> None:
        from gcpsig.controls.runners.aggregator import _values_equal

        assert _values_equal(actual, expected) is False

    def test_matching_types_still_compare_leniently(self) -> None:
        """The guards must not have been widened into always-False either."""
        from gcpsig.controls.runners.aggregator import _values_equal

        assert _values_equal(0.05000000000000001, 0.05) is True
        assert _values_equal([1.0, 2.0], (1.0, 2.0)) is True
        assert _values_equal("linear", "linear") is True
        assert _values_equal([1.0, 2.0, 3.0], (1.0, 2.0)) is False
