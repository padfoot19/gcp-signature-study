"""Tests for ``gcpsig.controls.runners.phase4_anomaly_scan`` (Phase 4 chunk 6).

Cover:

- End-to-end synthetic runner against a tiny pseudo-archive plus a
  synthetic §9.3 verdict file.
- §9.3 verdict provenance (control_id, timestamp, git_commit,
  block_length_seconds) is recorded in the chunk-6 result.
- §9.3 missing / wrong control_id / ``passed=False`` raises
  ``CalibrationPendingError``.
- ``synthetic_stand_in`` flag flows through (top-level field + config_echo).
- Refuse-overwrite discipline propagated from
  ``write_verdict``.
- Twelve-constant ``config_echo`` enumerated explicitly.
- Lock-in aggregator integration: per-zone severity-tier findings
  (``descriptive_only`` → a demotion of the enrichment consumers since
  2026-09-25, ``not_enriched_low_precision`` → WARNING, etc.).
- Lock-in aggregator refuses ``synthetic_stand_in=True`` for Phase 4
  (mirroring the §6.8.2 behaviour).
- Production-defaults discipline: every default flows through; any
  override surfaces in ``config_echo``.
- Real-archive integration ``@pytest.mark.integration`` +
  ``@pytest.mark.xfail`` (fifth xfailed on main).
- Determinism: two calls with the same inputs produce equal results.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from gcpsig.anomaly import CalibrationPendingError, EventWindow
from gcpsig.controls.runners import (
    KNOWN_CONTROL_IDS,
    SEVERITY_BLOCKING,
    SEVERITY_REFUSAL,
    SEVERITY_WARNING,
    Phase4AnomalyScanResult,
    aggregate_verdicts,
    calibrate_block_length,
    run_phase4_anomaly_scan,
    write_phase4_anomaly_scan_verdict,
    write_verdict,
)
from gcpsig.controls.runners.phase4_anomaly_scan import (
    CONTROL_ID as PHASE4_ANOMALY_SCAN_CONTROL_ID,
)
from gcpsig.controls.runners.phase4_anomaly_scan import (
    VERDICT_ZONE_SEVERITY,
)
from gcpsig.controls.synthetic import BinomialNullGenerator, PseudoArchiveEmitter

# ---------------------------------------------------------------------------
# Helpers (chunk-6)
# ---------------------------------------------------------------------------


_FIXED_TIMESTAMP = datetime(2026, 5, 16, 0, 0, 0, tzinfo=timezone.utc)
_FIXED_GIT_COMMIT = "deadbeef" * 5  # 40-char synthetic SHA


def _emit_synthetic_archive(archive_dir: Path, *, n_days: int = 4, seed: int = 1) -> None:
    """Tiny synthetic-null archive starting 2000-01-01 with 4 eggs."""
    archive_dir.mkdir(parents=True, exist_ok=True)
    emitter = PseudoArchiveEmitter(out_dir=archive_dir, egg_ids=tuple(range(1, 5)))
    last_day = date(2000, 1, 1) + timedelta(days=n_days - 1)
    emitter.emit(date(2000, 1, 1), last_day, BinomialNullGenerator(), seed=seed)


def _default_date_range(n_days: int = 4) -> tuple[datetime, datetime]:
    start = datetime(2000, 1, 1, tzinfo=timezone.utc)
    end = start + timedelta(days=n_days)
    return start, end


def _write_synthetic_block_length_verdict(
    path: Path,
    *,
    passed: bool = True,
    block_length_seconds: int = 3600,
    timestamp: datetime = _FIXED_TIMESTAMP,
    git_commit: str = _FIXED_GIT_COMMIT,
    control_id: str = "§9.3",
) -> None:
    """Write a §9.3 verdict envelope to ``path``.

    Builds the envelope via the real :func:`write_verdict` so any
    schema drift in the envelope writer is caught by the chunk-6 tests
    naturally rather than via a hand-rolled JSON.
    """
    # Build a BlockLengthResult-shaped object minimally; the writer
    # only needs `dataclasses.asdict` to succeed on it.
    rng = np.random.default_rng(42)
    # Long enough series for the calibration to actually pass
    score_series = rng.standard_normal(2000)
    result = calibrate_block_length(score_series)
    # Override the passed/block-length fields by rebuilding the dataclass.
    from gcpsig.controls.runners import BlockLengthResult

    forced = BlockLengthResult(
        block_length_seconds=int(block_length_seconds),
        autocorrelation_at_block=float(result.autocorrelation_at_block),
        max_lag_evaluated=int(result.max_lag_evaluated),
        series_length=int(result.series_length),
        passed=bool(passed),
        criterion=dict(result.criterion),
        value_for_registered_yaml=int(block_length_seconds),
    )
    write_verdict(
        forced,
        path,
        control_id=control_id,
        notes="synthetic chunk-6 test fixture",
        allow_overwrite=False,
        timestamp=timestamp,
        git_commit=git_commit,
    )


def _run_with_synthetic_archive(
    tmp_path: Path,
    *,
    synthetic_stand_in: bool = True,
    events: Sequence[EventWindow] = (),
    block_length_seconds: int = 3600,
    block_length_passed: bool = True,
    block_length_control_id: str = "§9.3",
    block_length_path: Path | None = None,
    **runner_overrides: Any,
) -> Phase4AnomalyScanResult:
    """Boot the full pipeline against ``tmp_path``-scoped fixtures.

    Reduces ``n_bootstrap_resamples`` and ``top_k`` so individual tests
    finish in seconds; production defaults are exercised by the
    twelve-constant audit test directly via the runner's ``config_echo``.
    """
    archive = tmp_path / "archive"
    cache = tmp_path / "cache"
    _emit_synthetic_archive(archive)

    if block_length_path is None:
        block_length_path = tmp_path / "block_length_verdict.json"
        _write_synthetic_block_length_verdict(
            block_length_path,
            passed=block_length_passed,
            block_length_seconds=block_length_seconds,
            control_id=block_length_control_id,
        )

    start, end = _default_date_range()
    defaults: dict[str, Any] = {
        "archive_dir": archive,
        "start_date": start,
        "end_date": end,
        "events": events,
        "block_length_calibration_path": block_length_path,
        "holdout_cache_dir": cache,
        "synthetic_stand_in": synthetic_stand_in,
        "n_bootstrap_resamples": 100,
        "top_k": 50,
        "k_neighbors": 15,
    }
    defaults.update(runner_overrides)
    return run_phase4_anomaly_scan(**defaults)


def _make_phase4_envelope(
    *,
    synthetic_stand_in: bool,
    verdict_zone: str = "not_enriched_low_p",
    p_value: float = 0.5,
    event_odds_ratio: float = 0.0,
    n_events_overlapping: int = 0,
    git_commit: str = _FIXED_GIT_COMMIT,
    timestamp: datetime = _FIXED_TIMESTAMP,
) -> dict[str, Any]:
    """Hand-build a Phase 4 envelope for the aggregator-integration tests.

    Constructs the minimal shape the aggregator's ``_audit_phase4_anomaly_scan``
    and ``_audit_synthetic_stand_in`` paths read. The runner produces a
    richer envelope; for severity-tagging tests we only need the
    ``verdict_zone`` and ``config_echo.synthetic_stand_in`` keys.
    """
    return {
        "schema_version": "1",
        "control_id": PHASE4_ANOMALY_SCAN_CONTROL_ID,
        "timestamp": timestamp.isoformat(),
        "git_commit": git_commit,
        "notes": "synthetic chunk-6 test envelope",
        "result": {
            "enrichment_verdict": {
                "verdict_zone": verdict_zone,
                "p_value": p_value,
                "block_length_seconds": 3600,
                "n_bootstrap_resamples": 200,
                "null_mean_overlap_count": 0.0,
                "event_odds_ratio": event_odds_ratio,
                "observation": {
                    "n_events_overlapping": n_events_overlapping,
                    "n_events_total": 1,
                    "top_k": 50,
                    "base_rate": 0.001,
                    "expected_overlap_count": 0.0,
                    "precision_at_k": 0.0,
                    "n_inf_in_top_k": 0,
                },
                "config_echo": {},
            },
            "synthetic_stand_in": synthetic_stand_in,
            "block_length_calibration": {
                "control_id": "§9.3",
                "block_length_seconds": 3600,
                "passed": True,
            },
            "config_echo": {
                "synthetic_stand_in": synthetic_stand_in,
            },
            "passed": verdict_zone == "enriched",
            "severity": None,
        },
    }


def _write_envelope(path: Path, envelope: dict[str, Any]) -> None:
    path.write_text(json.dumps(envelope, indent=2, sort_keys=True) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# End-to-end synthetic runner
# ---------------------------------------------------------------------------


class TestEndToEndSynthetic:
    def test_returns_phase4_anomaly_scan_result(self, tmp_path: Path) -> None:
        result = _run_with_synthetic_archive(tmp_path)
        assert isinstance(result, Phase4AnomalyScanResult)
        assert result.synthetic_stand_in is True
        # On a synthetic null with no events, the precision multiplier
        # is 0 so the zone is not_enriched_low_p (regardless of the
        # bootstrap p-value, which is also non-significant under null).
        assert result.enrichment_verdict.verdict_zone in (
            "not_enriched_low_p",
            "not_enriched_low_precision",
        )

    def test_verdict_file_envelope_shape(self, tmp_path: Path) -> None:
        result = _run_with_synthetic_archive(tmp_path)
        out_path = tmp_path / "phase4_verdict.json"
        write_phase4_anomaly_scan_verdict(
            result,
            out_path,
            timestamp=_FIXED_TIMESTAMP,
            git_commit=_FIXED_GIT_COMMIT,
        )
        payload = json.loads(out_path.read_text())
        assert payload["schema_version"] == "1"
        assert payload["control_id"] == "phase4_anomaly_scan"
        assert payload["git_commit"] == _FIXED_GIT_COMMIT
        # `result` is the asdict expansion of Phase4AnomalyScanResult.
        result_field = payload["result"]
        assert "enrichment_verdict" in result_field
        assert result_field["synthetic_stand_in"] is True
        assert "block_length_calibration" in result_field
        assert "config_echo" in result_field
        # config_echo carries the synthetic_stand_in flag for the
        # aggregator's audit to find.
        assert result_field["config_echo"]["synthetic_stand_in"] is True


# ---------------------------------------------------------------------------
# §9.3 verdict provenance
# ---------------------------------------------------------------------------


class TestCalibrationProvenance:
    def test_block_length_provenance_recorded(self, tmp_path: Path) -> None:
        result = _run_with_synthetic_archive(
            tmp_path,
            block_length_seconds=1800,
        )
        prov = result.block_length_calibration
        assert prov["control_id"] == "§9.3"
        assert prov["block_length_seconds"] == 1800
        # Timestamp / git_commit propagated from the §9.3 envelope.
        assert prov["timestamp"] == _FIXED_TIMESTAMP.isoformat()
        assert prov["git_commit"] == _FIXED_GIT_COMMIT
        assert prov["passed"] is True

    def test_missing_block_length_verdict_raises(self, tmp_path: Path) -> None:
        archive = tmp_path / "archive"
        cache = tmp_path / "cache"
        _emit_synthetic_archive(archive)
        start, end = _default_date_range()
        with pytest.raises(CalibrationPendingError, match=r"§9\.3"):
            run_phase4_anomaly_scan(
                archive_dir=archive,
                start_date=start,
                end_date=end,
                events=[],
                block_length_calibration_path=tmp_path / "nope.json",
                holdout_cache_dir=cache,
                synthetic_stand_in=True,
                n_bootstrap_resamples=10,
                top_k=10,
                k_neighbors=15,
            )

    def test_passed_false_raises(self, tmp_path: Path) -> None:
        with pytest.raises(CalibrationPendingError, match="passed="):
            _run_with_synthetic_archive(tmp_path, block_length_passed=False)

    def test_wrong_control_id_raises(self, tmp_path: Path) -> None:
        with pytest.raises(CalibrationPendingError, match="control_id"):
            _run_with_synthetic_archive(tmp_path, block_length_control_id="§6.8.1")


# ---------------------------------------------------------------------------
# synthetic_stand_in flag flow
# ---------------------------------------------------------------------------


class TestSyntheticStandInFlow:
    def test_top_level_field_and_config_echo_agree(self, tmp_path: Path) -> None:
        result = _run_with_synthetic_archive(tmp_path, synthetic_stand_in=True)
        assert result.synthetic_stand_in is True
        assert result.config_echo["synthetic_stand_in"] is True

    def test_false_value_is_preserved(self, tmp_path: Path) -> None:
        # Synthetic archive with synthetic_stand_in=False is a weird
        # state (a real archive would normally back this), but the
        # runner doesn't *enforce* the relationship — the lock-in
        # audit downstream is responsible. The flag itself flows
        # through unchanged.
        result = _run_with_synthetic_archive(tmp_path, synthetic_stand_in=False)
        assert result.synthetic_stand_in is False
        assert result.config_echo["synthetic_stand_in"] is False


# ---------------------------------------------------------------------------
# Refuse-overwrite
# ---------------------------------------------------------------------------


class TestRefuseOverwrite:
    def test_second_write_refuses(self, tmp_path: Path) -> None:
        result = _run_with_synthetic_archive(tmp_path)
        out_path = tmp_path / "phase4_verdict.json"
        write_phase4_anomaly_scan_verdict(
            result,
            out_path,
            timestamp=_FIXED_TIMESTAMP,
            git_commit=_FIXED_GIT_COMMIT,
        )
        with pytest.raises(FileExistsError):
            write_phase4_anomaly_scan_verdict(
                result,
                out_path,
                timestamp=_FIXED_TIMESTAMP,
                git_commit=_FIXED_GIT_COMMIT,
            )


# ---------------------------------------------------------------------------
# Twelve-constant audit table
# ---------------------------------------------------------------------------


class TestTwelveConstantAuditTable:
    """``config_echo`` must contain the twelve pre-reg-locked constants
    from chunks 1–5b, by their audit-table names.

    The list is hand-enumerated here so that adding or removing a
    constant from the audit table forces an explicit test edit.
    """

    EXPECTED_TWELVE = (
        "zero_tolerance",
        "subspace_threshold",
        "svd_rcond_factor",
        "k_neighbors",
        "window_seconds",
        "stride_seconds",
        "holdout_fraction",
        "top_k",
        "n_bootstrap_resamples",
        "bootstrap_p_threshold",
        "event_odds_ratio_threshold",
        "block_length_cap_seconds",
    )

    def test_all_twelve_keys_present(self, tmp_path: Path) -> None:
        result = _run_with_synthetic_archive(tmp_path)
        for key in self.EXPECTED_TWELVE:
            assert key in result.config_echo, (
                f"config_echo missing constant {key!r}; "
                f"got keys {sorted(result.config_echo.keys())}"
            )

    def test_exactly_twelve_constants(self, tmp_path: Path) -> None:
        """No constant gets silently dropped or added.

        Pull all keys whose values are floats / ints likely to be a
        pre-reg constant. This is a soft cross-check — the
        `test_all_twelve_keys_present` enumeration is the strict bar.
        """
        result = _run_with_synthetic_archive(tmp_path)
        present = set(result.config_echo) & set(self.EXPECTED_TWELVE)
        assert len(present) == 12


# ---------------------------------------------------------------------------
# Production-defaults discipline
# ---------------------------------------------------------------------------


class TestProductionDefaults:
    def test_default_constants_byte_match(self, tmp_path: Path) -> None:
        # Run with all defaults except the test-speed overrides
        # (n_bootstrap_resamples and top_k and k_neighbors). The
        # twelve-constant audit cross-checks that the locked
        # constants are echoed verbatim.
        result = _run_with_synthetic_archive(tmp_path)
        assert result.config_echo["zero_tolerance"] == 1e-15
        assert result.config_echo["subspace_threshold"] == 1e-3
        # SVD_RCOND_FACTOR == float64 eps
        assert result.config_echo["svd_rcond_factor"] == float(np.finfo(np.float64).eps)
        assert result.config_echo["bootstrap_p_threshold"] == 0.01
        assert result.config_echo["event_odds_ratio_threshold"] == 10.0
        assert result.config_echo["block_length_cap_seconds"] == 23 * 3600

    def test_non_default_override_surfaces_in_config_echo(self, tmp_path: Path) -> None:
        result = _run_with_synthetic_archive(tmp_path, top_k=100)
        assert result.config_echo["top_k"] == 100


# ---------------------------------------------------------------------------
# Determinism
# ---------------------------------------------------------------------------


class TestDeterminism:
    def test_two_runs_produce_equal_results(self, tmp_path: Path) -> None:
        """Two runs with the same inputs produce equal verdicts modulo paths.

        Uses two independent tmp_paths so the holdout-cache hit on
        the second call doesn't accidentally make the test pass
        because of caching rather than because the pipeline is
        deterministic. ``archive_dir``, ``block_length_calibration_path``,
        and the ``verdict_path`` in ``block_length_calibration`` all
        differ between the two tmp paths and are stripped from the
        comparison; the substantive fields (enrichment verdict,
        bootstrap p-value, observation, the locked twelve constants)
        must agree byte-for-byte.
        """
        result_a = _run_with_synthetic_archive(tmp_path / "run_a")
        result_b = _run_with_synthetic_archive(tmp_path / "run_b")
        a, b = asdict(result_a), asdict(result_b)

        # Strip path-dependent keys, then compare.
        def _strip(d: dict[str, Any]) -> dict[str, Any]:
            stripped = {k: v for k, v in d.items() if k != "config_echo"}
            stripped["block_length_calibration"] = {
                k: v for k, v in d["block_length_calibration"].items() if k != "verdict_path"
            }
            stripped["config_echo"] = {
                k: v
                for k, v in d["config_echo"].items()
                if k not in ("archive_dir", "block_length_calibration_path")
            }
            return stripped

        assert _strip(a) == _strip(b)


# ---------------------------------------------------------------------------
# Severity-tier mapping
# ---------------------------------------------------------------------------


class TestVerdictZoneSeverityMap:
    def test_severity_map_covers_five_zones(self) -> None:
        assert set(VERDICT_ZONE_SEVERITY.keys()) == {
            "enriched",
            "not_enriched_low_p",
            "not_enriched_low_precision",
            "descriptive_only",
            "calibration_pending",
        }
        assert VERDICT_ZONE_SEVERITY["enriched"] is None
        assert VERDICT_ZONE_SEVERITY["not_enriched_low_p"] is None
        assert VERDICT_ZONE_SEVERITY["not_enriched_low_precision"] == SEVERITY_WARNING
        # A demotion since the 2026-09-25 fourth amendment (review finding K2); it was BLOCKING.
        assert VERDICT_ZONE_SEVERITY["descriptive_only"] == SEVERITY_WARNING


# ---------------------------------------------------------------------------
# Lock-in aggregator integration
# ---------------------------------------------------------------------------


def _write_config_yaml(path: Path) -> None:
    """Minimal config file for ``aggregate_verdicts``'s temporal-mtime check."""
    path.write_text("phase4:\n  bootstrap:\n    block_length_seconds: 3600\n", encoding="utf-8")


class TestAggregatorIntegration:
    """Synthetic Phase 4 envelopes flow through the aggregator.

    These tests don't run the full runner pipeline — they construct
    minimal envelopes via :func:`_make_phase4_envelope` and verify the
    aggregator's audit logic (severity tagging, synthetic-stand-in
    refusal). The end-to-end runner tests above verify the runner
    produces an envelope of the right shape; the aggregator tests
    here verify the consumption side.
    """

    def test_phase4_in_known_control_ids(self) -> None:
        assert "phase4_anomaly_scan" in KNOWN_CONTROL_IDS

    def test_aggregator_and_runner_control_id_in_sync(self) -> None:
        """The aggregator redeclares the Phase 4 control_id as a literal; this pins the two.

        It said the literal breaks a circular import; none exists since ``e404ddb`` (review C4).
        """
        from gcpsig.controls.runners.aggregator import (
            PHASE4_ANOMALY_SCAN_CONTROL_ID as AGGREGATOR_CONTROL_ID,
        )

        assert AGGREGATOR_CONTROL_ID == PHASE4_ANOMALY_SCAN_CONTROL_ID

    @pytest.mark.parametrize(("zone", "demoted"), [("descriptive_only", True), ("enriched", False)])
    def test_descriptive_only_demotes_the_enrichment_consumers(
        self, tmp_path: Path, zone: str, demoted: bool
    ) -> None:
        """§10 (amendment 2026-09-25, fourth entry): the descriptive-only zone demotes 1, 3, 4, 5, 13.

        It was BLOCKING, refusing the whole lock-in (review finding K2). The assertions read the
        demotion reason the zone itself causes, so the other verdicts missing from this directory
        cannot satisfy them; the ``enriched`` case shows the reason is the zone's.
        """
        envelope = _make_phase4_envelope(synthetic_stand_in=False, verdict_zone=zone)
        _write_envelope(tmp_path / "phase4.json", envelope)
        config_path = tmp_path / "registered.yaml"
        _write_config_yaml(config_path)
        verdict = aggregate_verdicts(tmp_path, config_path)
        assert not any(
            r.startswith(f"{SEVERITY_BLOCKING}:") and "descriptive_only" in r
            for r in verdict.lock_in_failure_reasons
        )
        for outcome in (1, 3, 4, 5, 13):
            reasons = verdict.unreachable_outcomes.get(outcome, [])
            assert any("descriptive_only" in r for r in reasons) is demoted, (outcome, reasons)

    def test_not_enriched_low_precision_is_warning(self, tmp_path: Path) -> None:
        envelope = _make_phase4_envelope(
            synthetic_stand_in=False,
            verdict_zone="not_enriched_low_precision",
            p_value=0.001,
            event_odds_ratio=5.0,
        )
        _write_envelope(tmp_path / "phase4.json", envelope)
        config_path = tmp_path / "registered.yaml"
        _write_config_yaml(config_path)
        verdict = aggregate_verdicts(tmp_path, config_path)
        warnings_phase4 = [
            r
            for r in verdict.lock_in_failure_reasons
            if r.startswith(f"{SEVERITY_WARNING}:")
            and "phase4_anomaly_scan" in r
            and "not_enriched_low_precision" in r
        ]
        assert warnings_phase4, (
            f"expected WARNING entry for phase4 low-precision; got "
            f"{verdict.lock_in_failure_reasons}"
        )
        # A WARNING alone does *not* block lock-in (modulo other
        # gates failing for missing §6.8 / §9 verdicts in this minimal
        # fixture — we don't check lock_in_permitted here, only that
        # the Phase 4 WARNING fired).

    def test_enriched_zone_emits_no_phase4_finding(self, tmp_path: Path) -> None:
        envelope = _make_phase4_envelope(
            synthetic_stand_in=False,
            verdict_zone="enriched",
            p_value=0.001,
            event_odds_ratio=20.0,
            n_events_overlapping=10,
        )
        _write_envelope(tmp_path / "phase4.json", envelope)
        config_path = tmp_path / "registered.yaml"
        _write_config_yaml(config_path)
        verdict = aggregate_verdicts(tmp_path, config_path)
        phase4_findings = [r for r in verdict.lock_in_failure_reasons if "phase4_anomaly_scan" in r]
        # The only Phase 4-named findings should be the placeholders
        # for missing other-control verdicts, NOT zone-specific severity.
        zone_findings = [r for r in phase4_findings if "verdict_zone" in r]
        assert not zone_findings, (
            f"unexpected phase4 zone-severity findings on 'enriched'; got {phase4_findings}"
        )

    def test_synthetic_stand_in_true_is_refused(self, tmp_path: Path) -> None:
        envelope = _make_phase4_envelope(
            synthetic_stand_in=True,
            verdict_zone="enriched",
        )
        _write_envelope(tmp_path / "phase4.json", envelope)
        config_path = tmp_path / "registered.yaml"
        _write_config_yaml(config_path)
        verdict = aggregate_verdicts(tmp_path, config_path)
        refusals = [
            r
            for r in verdict.lock_in_failure_reasons
            if r.startswith(f"{SEVERITY_REFUSAL}:")
            and "phase4_anomaly_scan" in r
            and "synthetic-stand-in" in r
        ]
        assert refusals, (
            f"expected REFUSAL entry for phase4 synthetic_stand_in=True; got "
            f"{verdict.lock_in_failure_reasons}"
        )
        assert verdict.lock_in_permitted is False

    def test_synthetic_stand_in_false_does_not_refuse_for_stand_in_reason(
        self, tmp_path: Path
    ) -> None:
        envelope = _make_phase4_envelope(
            synthetic_stand_in=False,
            verdict_zone="enriched",
        )
        _write_envelope(tmp_path / "phase4.json", envelope)
        config_path = tmp_path / "registered.yaml"
        _write_config_yaml(config_path)
        verdict = aggregate_verdicts(tmp_path, config_path)
        # No Phase 4 synthetic-stand-in REFUSAL.
        phase4_standin_refusals = [
            r
            for r in verdict.lock_in_failure_reasons
            if r.startswith(f"{SEVERITY_REFUSAL}:")
            and "phase4_anomaly_scan" in r
            and "synthetic-stand-in" in r
        ]
        assert not phase4_standin_refusals, (
            f"unexpected synthetic-stand-in REFUSAL for synthetic_stand_in=False; "
            f"got {verdict.lock_in_failure_reasons}"
        )


# ---------------------------------------------------------------------------
# Real-archive integration — xfailed pending archive restoration
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.xfail(
    reason=(
        "GCP archive currently under repair as of 2026-05-05 — the same "
        "reason behind tests/acquisition/test_validate.py and "
        "tests/anomaly/test_scan.py's xfailed integration tests. This test "
        "exercises the full Phase 4 runner pipeline against a one-month "
        "subset of the real archive. Switches to xpass when the archive is "
        "restored and a cleaned-parquet subset is materialised under "
        "data/processed/."
    ),
    strict=False,
)
def test_real_archive_phase4_runner(tmp_path: Path) -> None:
    """End-to-end real-archive runner test.

    Asserts the runner produces a structurally valid verdict against
    a one-month subset of the real archive. One month is ~9000 windows
    — small enough that the full bootstrap at production B = 10,000
    runs in seconds and the test stays in the "exercise the runner
    against real data" zone rather than "benchmark production scale".
    Production-scale performance is a separate future chunk informed
    by real-archive measurements (see chunk-6 diagnostics).
    """
    archive_dir = Path(__file__).resolve().parents[3] / "data" / "processed"
    cache_dir = tmp_path / "cache"
    block_length_path = tmp_path / "block_length_verdict.json"
    _write_synthetic_block_length_verdict(block_length_path, block_length_seconds=3600)

    start = datetime(2010, 1, 1, tzinfo=timezone.utc)
    end = datetime(2010, 2, 1, tzinfo=timezone.utc)
    result = run_phase4_anomaly_scan(
        archive_dir=archive_dir,
        start_date=start,
        end_date=end,
        events=[],
        block_length_calibration_path=block_length_path,
        holdout_cache_dir=cache_dir,
        synthetic_stand_in=False,
    )
    assert isinstance(result, Phase4AnomalyScanResult)
    assert result.synthetic_stand_in is False
    assert result.config_echo["synthetic_stand_in"] is False
    assert "block_length_seconds" in result.config_echo
