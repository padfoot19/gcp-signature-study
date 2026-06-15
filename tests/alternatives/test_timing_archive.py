"""Tests for :mod:`gcpsig.alternatives.timing_archive` — §6.9.4."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from gcpsig.alternatives.timing_archive import (
    CONTROL_ID,
    METRIC_NAMES,
    ArtefactWindow,
    TimingArchiveResult,
    data_handling_feature,
    inject_event_correlated_missingness,
    run_timing_archive_test,
    write_timing_archive_verdict,
)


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


# ---------------------------------------------------------------------------
# The test: null pole and the §9.4 positive control
# ---------------------------------------------------------------------------


class TestRunTimingArchive:
    def test_artefact_free_is_null(self) -> None:
        # Event and baseline drawn from the same artefact-free distribution:
        # the joint MMD does not reject (Type-I).
        ev = _null_windows(16, seed0=100)
        bl = _null_windows(20, seed0=500)
        result = run_timing_archive_test(ev, bl, B=500, seed=42)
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
        result = run_timing_archive_test(ev_injected, bl, B=500, seed=42)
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
        result = run_timing_archive_test(ev, bl, B=300, seed=3)
        assert len(result.per_metric_p) == 3
        assert all(0.0 < p <= 1.0 for p in result.per_metric_p)
        assert set(result.criterion["per_metric"]) == set(METRIC_NAMES)

    def test_determinism_under_seed(self) -> None:
        ev = _null_windows(10, seed0=1)
        bl = _null_windows(10, seed0=900)
        a = run_timing_archive_test(ev, bl, B=400, seed=11)
        b = run_timing_archive_test(ev, bl, B=400, seed=11)
        assert a.joint_linear_p == b.joint_linear_p
        assert a.joint_rbf_p == b.joint_rbf_p
        assert a.per_metric_p == b.per_metric_p

    def test_too_few_windows_rejected(self) -> None:
        ev = _null_windows(1, seed0=1)
        bl = _null_windows(5, seed0=900)
        with pytest.raises(ValueError, match="≥2 event and ≥2 baseline"):
            run_timing_archive_test(ev, bl, B=100)


class TestInjectionValidation:
    def test_extra_missing_rate_range(self) -> None:
        ev = _null_windows(2, seed0=1)
        with pytest.raises(ValueError, match="extra_missing_rate"):
            inject_event_correlated_missingness(ev, extra_missing_rate=1.5)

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
        result = run_timing_archive_test(ev, bl, B=200, seed=1)
        diag = result.out_of_bound_diagnostic
        assert diag["event_out_of_bound_count"] == 0
        assert diag["baseline_out_of_bound_count"] == 0
        assert diag["rate_ratio_ci95"] == [None, None]


# ---------------------------------------------------------------------------
# Verdict JSON round-trip
# ---------------------------------------------------------------------------


class TestVerdictJSON:
    def test_serialises_without_permutation_arrays(self, tmp_path: Path) -> None:
        ev = _null_windows(6, seed0=1)
        bl = _null_windows(6, seed0=900)
        result = run_timing_archive_test(ev, bl, B=200, seed=1)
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
    result = run_timing_archive_test(events, baselines, B=1_000, seed=1)
    assert result.control_id == CONTROL_ID
    assert result.rejected in (True, False)
