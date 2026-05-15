"""Session-scoped fixtures shared across the Phase 4 anomaly tests.

The end-to-end scan tests are slow (a 6-day synthetic archive × ~1553
scoring windows takes ~15 s of signature computation per scan). Sharing
the emitted archive, the fitted scorer, and the scan result across
tests collapses that to a single end-to-end pass per pytest session
instead of re-running it per test function.

Tests that need a *fresh* archive or *fresh* scan (e.g.
``TestHoldoutCacheIntegration::test_first_call_writes_second_call_reads``,
which needs an empty cache directory; or
``TestStreamingMemoryBound``, which needs to time the scan with
``tracemalloc`` from scratch) build their own substrate in
``tmp_path``. Everything else consumes the session fixtures below.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from gcpsig.anomaly import (
    HoldoutFit,
    ScanResult,
    fit_holdout_scorer,
    run_scan,
)
from gcpsig.controls.synthetic import BinomialNullGenerator, PseudoArchiveEmitter

#: 6 days × 8 eggs of synthetic null data; 1726 windows under
#: 900s/300s geometry, ~173-window holdout.
_FIRST_DAY = date(2000, 1, 1)
_LAST_DAY = date(2000, 1, 6)
_EGGS: tuple[int, ...] = tuple(range(1, 9))
#: Small ``k`` so the ~173-window synthetic holdout supports the
#: ``KNNAnomalyScorer`` construction (production ``k = 50`` would
#: require a corpus of at least 50 windows; we have ~173 in the
#: synthetic fixture, but tests at smaller archive sizes also use
#: ``_TEST_K = 20`` for headroom).
_TEST_K = 20


def _date_range_for_default_archive() -> tuple[datetime, datetime]:
    """Half-open UTC date range matching the session synthetic archive."""
    start = datetime(_FIRST_DAY.year, _FIRST_DAY.month, _FIRST_DAY.day, tzinfo=timezone.utc)
    end = start + timedelta(days=(_LAST_DAY - _FIRST_DAY).days + 1)
    return start, end


@pytest.fixture(scope="session")
def synthetic_null_archive(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Session-scoped 6-day null parquet archive under
    ``tmp_path_factory``.

    Emitted once per pytest session; shared by every test that needs
    a parquet archive but doesn't care about freshness.
    """
    archive_dir = tmp_path_factory.mktemp("synthetic_null_archive")
    emitter = PseudoArchiveEmitter(out_dir=archive_dir, egg_ids=_EGGS)
    emitter.emit(_FIRST_DAY, _LAST_DAY, BinomialNullGenerator(), seed=1)
    return archive_dir


@pytest.fixture(scope="session")
def synthetic_null_range() -> tuple[datetime, datetime]:
    """Half-open UTC date range matching ``synthetic_null_archive``."""
    return _date_range_for_default_archive()


@pytest.fixture(scope="session")
def synthetic_null_holdout_fit(
    synthetic_null_archive: Path,
    synthetic_null_range: tuple[datetime, datetime],
    tmp_path_factory: pytest.TempPathFactory,
) -> HoldoutFit:
    """Session-scoped fit on ``synthetic_null_archive``.

    Cache directory lives under a session-scoped tmp so the second
    fit-via-cache test can build its own cache without contaminating
    this one.
    """
    cache_dir = tmp_path_factory.mktemp("synthetic_null_holdout_cache")
    start, end = synthetic_null_range
    return fit_holdout_scorer(
        synthetic_null_archive,
        start,
        end,
        holdout_cache_dir=cache_dir,
        k_neighbors=_TEST_K,
    )


@pytest.fixture(scope="session")
def synthetic_null_scan_result(
    synthetic_null_archive: Path,
    synthetic_null_range: tuple[datetime, datetime],
    synthetic_null_holdout_fit: HoldoutFit,
) -> ScanResult:
    """Session-scoped scan result over ``synthetic_null_archive``.

    Computed once and reused by every test that just inspects the
    output DataFrame's shape, distribution, or holdout-disjointness.
    """
    start, end = synthetic_null_range
    return run_scan(
        synthetic_null_archive,
        start,
        end,
        synthetic_null_holdout_fit.scorer,
        holdout_window_starts=synthetic_null_holdout_fit.holdout_window_starts,
    )


@pytest.fixture(scope="session")
def test_k_neighbors() -> int:
    """Locked test-time ``k`` for the synthetic-corpus scorer."""
    return _TEST_K
