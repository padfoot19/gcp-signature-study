"""The scan's ``features`` seam leaves the primary run's fit and scan byte-identical.

§8's out-of-bound and error-list arms of Phase 4 (:mod:`gcpsig.controls.phase4_arms`) pass their
window features to :func:`~gcpsig.anomaly.scan.fit_holdout_scorer` and
:func:`~gcpsig.anomaly.scan.run_scan` through a keyword added on 2026-12-05. The primary run passes
none, and its code may change only byte-identically. **Oracle:** the two functions as they stood
before the keyword (commit ``5be2bdd5``), kept verbatim below, run on the same archive: every
output the new functions return with ``features=None`` must equal theirs bit for bit. The archive
has scored, featureless and partial windows (the three branches the loop reads), so a seam that
moved any of them is seen.

A second oracle closes the other branch: the new functions given :func:`_scored_window` on the
archive *as* their ``features`` return the same, so the seam reads a callable exactly where it read
the archive.

Since 2026-12-09 each scored window also carries whether it is over §4.2's null-trial bar
(amendment 2026-12-08, twenty-seventh entry), in a third column of the scan's scores. The pre-seam
scan had two; they are compared as before, and the third is
``tests/anomaly/test_scan_null_bar.py``'s.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from gcpsig.acquisition.clean import PARQUET_SCHEMA
from gcpsig.anomaly._holdout_cache import cache_key, cache_path, read_cache, write_cache
from gcpsig.anomaly.scan import (
    HOLDOUT_FRACTION,
    STRIDE_SECONDS,
    WINDOW_SECONDS,
    HoldoutFit,
    ScanResult,
    ScoredWindow,
    Unscored,
    _scored_window,
    _signature_for_window,
    build_window_starts,
    fit_holdout_scorer,
    run_scan,
)
from gcpsig.anomaly.score import K_NEIGHBORS, KNNAnomalyScorer
from gcpsig.anomaly.variance_norm import fit_variance_norm
from gcpsig.config import RNG_SEED
from gcpsig.controls.synthetic import BinomialNullGenerator, PseudoArchiveEmitter

# ------------------------------------------------------------------------------------------------
# The two functions before the seam, verbatim from 5be2bdd5:src/gcpsig/anomaly/scan.py (docstrings
# shortened to their first line; every statement is as it was).
# ------------------------------------------------------------------------------------------------


def _pre_seam_fit_holdout_scorer(
    archive_dir: Path | str,
    start_date: datetime,
    end_date: datetime,
    *,
    holdout_cache_dir: Path | str,
    seed: int = RNG_SEED,
    window_seconds: int = WINDOW_SECONDS,
    stride_seconds: int = STRIDE_SECONDS,
    holdout_fraction: float = HOLDOUT_FRACTION,
    k_neighbors: int = K_NEIGHBORS,
) -> HoldoutFit:
    """Draw the variance-norm holdout, fit the scorer, return the manifest."""
    archive_path = Path(archive_dir)
    cache_dir = Path(holdout_cache_dir)

    starts = build_window_starts(
        start_date,
        end_date,
        window_seconds=window_seconds,
        stride_seconds=stride_seconds,
    )
    if not starts:
        raise ValueError(
            f"window index is empty for date range "
            f"[{start_date.isoformat()}, {end_date.isoformat()}) at "
            f"window_seconds={window_seconds}, stride_seconds={stride_seconds}"
        )

    key = cache_key(
        start_date=start_date,
        end_date=end_date,
        seed=seed,
        window_seconds=window_seconds,
        stride_seconds=stride_seconds,
        holdout_fraction=holdout_fraction,
    )
    cached = read_cache(cache_dir, key)
    if cached is not None:
        holdout_starts = list(cached.holdout_window_starts)
        cache_hit = True
    else:
        seed_sequence = np.random.SeedSequence(seed)
        rng = np.random.default_rng(seed_sequence)
        permutation = rng.permutation(len(starts))
        n_holdout = max(1, round(len(starts) * holdout_fraction))
        holdout_indices = sorted(int(i) for i in permutation[:n_holdout])
        holdout_starts = [starts[i] for i in holdout_indices]
        write_cache(
            cache_dir,
            key,
            holdout_window_starts=holdout_starts,
            parameters={
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "seed": int(seed),
                "window_seconds": int(window_seconds),
                "stride_seconds": int(stride_seconds),
                "holdout_fraction": float(holdout_fraction),
                "n_windows_total": len(starts),
                "n_holdout": len(holdout_starts),
            },
        )
        cache_hit = False

    corpus_rows: list[npt.NDArray[np.float64]] = []
    for t in holdout_starts:
        sig = _signature_for_window(archive_path, t, window_seconds)
        if not isinstance(sig, Unscored):
            corpus_rows.append(sig)
    if not corpus_rows:
        raise ValueError(
            f"none of the {len(holdout_starts)} holdout windows has every sub-path complete "
            f"(or any active egg); variance-norm fit has no corpus to consume"
        )
    corpus = np.stack(corpus_rows, axis=0)

    state = fit_variance_norm(corpus)
    scorer = KNNAnomalyScorer(state, k=k_neighbors)

    return HoldoutFit(
        scorer=scorer,
        holdout_window_starts=tuple(holdout_starts),
        cache_hit=cache_hit,
        cache_key=key,
        cache_file=cache_path(cache_dir, key),
        n_holdout_signatures_fit=len(corpus_rows),
        # Not the pre-seam function's: the holdout's two unscored counts were added to the fit in
        # review round 13 (K2), and the pre-seam fit counted neither. The comparison reads neither.
        n_holdout_skipped_windows=-1,
        n_holdout_partial_windows=-1,
    )


def _pre_seam_run_scan(
    archive_dir: Path | str,
    start_date: datetime,
    end_date: datetime,
    scorer: KNNAnomalyScorer,
    *,
    holdout_window_starts: tuple[datetime, ...] = (),
    window_seconds: int = WINDOW_SECONDS,
    stride_seconds: int = STRIDE_SECONDS,
) -> ScanResult:
    """Walk the archive, score every non-holdout window, return scores."""
    archive_path = Path(archive_dir)
    starts = build_window_starts(
        start_date,
        end_date,
        window_seconds=window_seconds,
        stride_seconds=stride_seconds,
    )
    holdout_set = set(holdout_window_starts)
    score_rows: list[tuple[datetime, float]] = []
    n_skipped = 0
    n_partial = 0
    for t in starts:
        if t in holdout_set:
            continue
        sig = _signature_for_window(archive_path, t, window_seconds)
        if sig is Unscored.NO_FEATURE:
            n_skipped += 1
            continue
        if sig is Unscored.PARTIAL:
            n_partial += 1
            continue
        score_rows.append((t, scorer.score(sig)))

    if score_rows:
        df = pd.DataFrame(score_rows, columns=["window_start", "score"])
        df["window_start"] = pd.to_datetime(df["window_start"], utc=True)
        df["score"] = df["score"].astype(np.float64)
    else:
        df = pd.DataFrame(
            {
                "window_start": pd.Series(dtype="datetime64[ns, UTC]"),
                "score": pd.Series(dtype=np.float64),
            }
        )
    return ScanResult(scores=df, n_skipped_windows=n_skipped, n_partial_windows=n_partial)


# ------------------------------------------------------------------------------------------------

DAY = datetime(2000, 1, 1, tzinfo=timezone.utc)
W = 900
#: Two days at a 900-s stride: 192 windows, a quarter of them held out.
END = DAY + timedelta(days=2)
FRACTION = 0.25
K = 5


@pytest.fixture(scope="module")
def archive(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Two null days, three eggs, with featureless and partial windows on each.

    On each day window 1 loses every third second (no complete sub-path), window 2 every row (no
    egg), window 3 the 300 seconds from its 300th (partial) and window 5 one second (partial).
    """
    root = tmp_path_factory.mktemp("seam_archive")
    PseudoArchiveEmitter(out_dir=root, egg_ids=(1, 2, 3)).emit(
        DAY.date(), (END - timedelta(days=1)).date(), BinomialNullGenerator(), seed=11
    )
    path = root / "2000.parquet"
    df = pq.read_table(path).to_pandas()
    second = (df["timestamp"] - pd.Timestamp(DAY)).dt.total_seconds().astype(int) % 86_400
    gone = (
        ((second // W == 1) & (second % 3 == 0))
        | (second // W == 2)
        | ((second >= 3 * W + 300) & (second < 3 * W + 600))
        | (second == 5 * W + 450)
    )
    pq.write_table(
        pa.Table.from_pandas(df.loc[~gone], schema=PARQUET_SCHEMA, preserve_index=False), path
    )
    return root


def _state_arrays(fit: HoldoutFit) -> list[npt.NDArray[np.float64]]:
    state = fit.scorer.state
    return [
        state.mean,
        state.centred_corpus,
        state.right_singular_vectors,
        state.singular_values,
        state.corpus_projection,
    ]


def _assert_fits_identical(new: HoldoutFit, old: HoldoutFit) -> None:
    assert new.holdout_window_starts == old.holdout_window_starts
    assert (new.cache_hit, new.cache_key, new.n_holdout_signatures_fit) == (
        old.cache_hit,
        old.cache_key,
        old.n_holdout_signatures_fit,
    )
    assert new.scorer.k == old.scorer.k
    for a, b in zip(_state_arrays(new), _state_arrays(old), strict=True):
        assert a.dtype == b.dtype and a.shape == b.shape and a.tobytes() == b.tobytes()


def _assert_scans_identical(new: ScanResult, old: ScanResult) -> None:
    """The two scans agree on every column ``old`` has: the pre-seam scan's two, or all three."""
    assert (new.n_skipped_windows, new.n_partial_windows) == (
        old.n_skipped_windows,
        old.n_partial_windows,
    )
    assert list(new.scores.columns)[: len(old.scores.columns)] == list(old.scores.columns)
    pd.testing.assert_frame_equal(
        new.scores[list(old.scores.columns)], old.scores, check_exact=True
    )
    assert new.scores["score"].to_numpy().tobytes() == old.scores["score"].to_numpy().tobytes()


class TestTheArchiveExercisesEveryBranch:
    def test_scored_featureless_and_partial_windows_are_all_met(self, archive: Path) -> None:
        """The oracle reaches every branch of the loop it guards, in the fit and the scan alike."""
        kinds = [
            _signature_for_window(archive, DAY + timedelta(seconds=W * k), W) for k in range(8)
        ]
        assert [k if isinstance(k, Unscored) else "scored" for k in kinds] == [
            "scored",
            Unscored.NO_FEATURE,
            Unscored.NO_FEATURE,
            Unscored.PARTIAL,
            "scored",
            Unscored.PARTIAL,
            "scored",
            "scored",
        ]


class TestTheFitCountsTheHoldoutsUnscoredWindows:
    """§6.6 item 1 reports the grid's windows with no feature and its partial ones apart, holdout
    included, and the scan never reads a holdout window, so the fit counts the holdout's (review
    round 13, K2)."""

    def test_each_kind_the_holdout_drew_is_counted(self, archive: Path, tmp_path: Path) -> None:
        """Oracle: the archive's construction. Window ``j`` (900 s, stride 900) is the ``j % 96``-th
        of its day, so it has no feature at 1 and 2 and is partial at 3 and 5, on both days. The
        draw holds some of each (two and one), so a count that dropped either kind is seen."""
        fit = fit_holdout_scorer(
            archive,
            DAY,
            END,
            holdout_cache_dir=tmp_path,
            k_neighbors=K,
            window_seconds=W,
            stride_seconds=W,
            holdout_fraction=FRACTION,
        )
        slots = [((t - DAY) // timedelta(seconds=W)) % 96 for t in fit.holdout_window_starts]
        no_feature = sum(1 for j in slots if j in (1, 2))
        partial = sum(1 for j in slots if j in (3, 5))
        assert (no_feature, partial) == (2, 1)
        assert (fit.n_holdout_skipped_windows, fit.n_holdout_partial_windows) == (2, 1)
        assert fit.n_holdout_signatures_fit + 2 + 1 == len(fit.holdout_window_starts)


class TestTheSeamIsByteIdentical:
    def test_the_fit_without_features_is_the_pre_seam_fit(
        self, archive: Path, tmp_path: Path
    ) -> None:
        """A cache miss on each side (the draw written), then a hit (the draw read)."""
        kwargs: dict[str, Any] = {
            "window_seconds": W,
            "stride_seconds": W,
            "holdout_fraction": FRACTION,
        }
        old = _pre_seam_fit_holdout_scorer(
            archive, DAY, END, holdout_cache_dir=tmp_path / "old", k_neighbors=K, **kwargs
        )
        new = fit_holdout_scorer(
            archive, DAY, END, holdout_cache_dir=tmp_path / "new", k_neighbors=K, **kwargs
        )
        _assert_fits_identical(new, old)
        assert not new.cache_hit
        assert old.cache_file.read_bytes() == new.cache_file.read_bytes()
        # The fit read some of each kind of window, so the corpus is not the whole draw.
        assert 0 < new.n_holdout_signatures_fit < len(new.holdout_window_starts)
        again = fit_holdout_scorer(
            archive, DAY, END, holdout_cache_dir=tmp_path / "new", k_neighbors=K, **kwargs
        )
        old_again = _pre_seam_fit_holdout_scorer(
            archive, DAY, END, holdout_cache_dir=tmp_path / "new", k_neighbors=K, **kwargs
        )
        assert again.cache_hit
        _assert_fits_identical(again, old_again)

    def test_the_scan_without_features_is_the_pre_seam_scan(
        self, archive: Path, tmp_path: Path
    ) -> None:
        fit = fit_holdout_scorer(
            archive,
            DAY,
            END,
            holdout_cache_dir=tmp_path,
            window_seconds=W,
            stride_seconds=W,
            holdout_fraction=FRACTION,
            k_neighbors=K,
        )
        kwargs: dict[str, Any] = {
            "holdout_window_starts": fit.holdout_window_starts,
            "window_seconds": W,
            "stride_seconds": W,
        }
        old = _pre_seam_run_scan(archive, DAY, END, fit.scorer, **kwargs)
        new = run_scan(archive, DAY, END, fit.scorer, **kwargs)
        _assert_scans_identical(new, old)
        assert old.n_skipped_windows > 0 and old.n_partial_windows > 0 and len(old.scores) > 0

    def test_the_archives_own_features_given_as_features_change_nothing(
        self, archive: Path, tmp_path: Path
    ) -> None:
        """The seam's other branch reads the callable where the first read the archive."""

        def features(t: datetime, seconds: int) -> ScoredWindow | Unscored:
            return _scored_window(archive, t, seconds)

        kwargs: dict[str, Any] = {
            "window_seconds": W,
            "stride_seconds": W,
            "holdout_fraction": FRACTION,
        }
        plain = fit_holdout_scorer(
            archive, DAY, END, holdout_cache_dir=tmp_path / "a", k_neighbors=K, **kwargs
        )
        through = fit_holdout_scorer(
            tmp_path / "no_archive_here",
            DAY,
            END,
            holdout_cache_dir=tmp_path / "b",
            k_neighbors=K,
            features=features,
            **kwargs,
        )
        _assert_fits_identical(through, plain)
        scan_kwargs: dict[str, Any] = {
            "holdout_window_starts": plain.holdout_window_starts,
            "window_seconds": W,
            "stride_seconds": W,
        }
        _assert_scans_identical(
            run_scan(
                tmp_path / "no_archive_here",
                DAY,
                END,
                plain.scorer,
                features=features,
                **scan_kwargs,
            ),
            run_scan(archive, DAY, END, plain.scorer, **scan_kwargs),
        )

    def test_features_given_are_what_the_fit_and_scan_read(
        self, archive: Path, tmp_path: Path
    ) -> None:
        """A callable that differs from the archive moves the corpus and the scores, so the seam is
        read and the equalities above are not the archive read twice."""
        calls: list[datetime] = []

        def shifted(t: datetime, seconds: int) -> ScoredWindow | Unscored:
            calls.append(t)
            sig = _scored_window(archive, t, seconds)
            if isinstance(sig, Unscored):
                return sig
            return ScoredWindow(feature=sig.feature + 1.0, over_null_bar=sig.over_null_bar)

        kwargs: dict[str, Any] = {
            "window_seconds": W,
            "stride_seconds": W,
            "holdout_fraction": FRACTION,
        }
        plain = fit_holdout_scorer(
            archive, DAY, END, holdout_cache_dir=tmp_path, k_neighbors=K, **kwargs
        )
        moved = fit_holdout_scorer(
            archive,
            DAY,
            END,
            holdout_cache_dir=tmp_path,
            k_neighbors=K,
            features=shifted,
            **kwargs,
        )
        assert sorted(calls) == list(plain.holdout_window_starts)
        assert moved.scorer.state.mean.tobytes() != plain.scorer.state.mean.tobytes()
        calls.clear()
        scan = run_scan(
            archive,
            DAY,
            END,
            plain.scorer,
            holdout_window_starts=plain.holdout_window_starts,
            window_seconds=W,
            stride_seconds=W,
            features=shifted,
        )
        assert len(calls) == 192 - len(plain.holdout_window_starts)
        primary = run_scan(
            archive,
            DAY,
            END,
            plain.scorer,
            holdout_window_starts=plain.holdout_window_starts,
            window_seconds=W,
            stride_seconds=W,
        )
        assert not np.array_equal(scan.scores["score"], primary.scores["score"])
