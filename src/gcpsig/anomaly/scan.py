r"""Phase 4 sliding-window scan driver with content-addressed holdout cache.

Walks a cleaned-parquet archive at the locked 900 s / 300 s window
geometry, manages the 10 % variance-norm fitting holdout, and returns
a ``(window_start, score)`` :class:`pandas.DataFrame` ready for ranking
in chunk 4. The path is one window in flight at a time — the full
``(n_windows, signature_dim)`` feature matrix is never materialised.

Two public entry points
-----------------------
- :func:`fit_holdout_scorer` — draws the 10 % holdout (deterministic
  given ``(start_date, end_date, seed, window_seconds, stride_seconds,
  holdout_fraction)`` and cached to disk under a content-addressed
  key), computes the §5.1 sub-path expected signature of each holdout
  window, fits the variance-norm SVD, and returns a
  :class:`gcpsig.anomaly.KNNAnomalyScorer` paired with a manifest of
  the holdout windows actually used.
- :func:`run_scan` — walks the full window index, skips the holdout
  windows, scores the rest against the fitted scorer, and returns a
  :class:`pandas.DataFrame` with columns ``(window_start, score)``.

The split exists so the lock-in audit can record holdout provenance
(``HoldoutFit.cache_key``, ``HoldoutFit.holdout_window_starts``)
independently from scan results.

Decisions locked in chunk 3
---------------------------
- Streaming over batched: the scan computes signatures one window at
  a time. At main-set scale (~5.3 M windows × 1364-D feature vector)
  the batched feature matrix would be ~17 GB; streaming keeps the
  working set bounded to the fitted state (the holdout's SVD basis)
  plus a single in-flight signature.
- Holdout is *fit-only*: holdout windows are never scored. Scoring
  windows are *score-only*: they are never used to fit. This is the
  chunk-2 score-scale-stability discipline elevated to a structural
  invariant — the alternative ("score every window against a corpus
  it might belong to") biases the score scale of the corpus members
  toward 0 and inflates the ranking of the non-corpus tail.
- Holdout strategy is **single global fit**, not stratified. Pre-reg
  §6.6 literally says "10 % of windows sampled uniformly from the
  main set"; §8 demonstrates that the protocol uses explicit
  stratification language where it intends stratification. The
  network-path normalisation ``Z_net(t) = (1/√N) Σᵢ zᵢ(t)`` is
  designed for approximate ``N``-invariance, so a single global
  corpus is methodologically defensible. Active-egg stratification
  is queued as a §8 supplementary robustness analysis. See
  ``docs/phase4_diagnostics.md`` chunk-3 entry for the full argument.
- No φ-scaling, reaffirming chunk 1. Features fed to the scorer
  are the raw (c = 1) §5.1 sub-path expected signature at L = 5,
  τ_s = 3 s.
- Archive-shape-agnostic. The driver reads only ``{YYYY}.parquet``
  files via :func:`gcpsig.paths.window.build_window`; synthetic data
  from :class:`gcpsig.controls.synthetic.PseudoArchiveEmitter` and
  real cleaned-archive data go through the same code path. The
  ``synthetic_stand_in: true`` discipline lives in the Phase 6
  runner (chunk 6) at verdict-file level, not in the scan code.
- Only a window whose every τ_s* sub-path is complete is scored or fitted (amendment
  2026-11-27, second entry). A window with no complete sub-path has no feature (amendment
  2026-11-11, fourth entry); one with some complete sub-paths but not all is left out too,
  since its feature, a mean over fewer sub-paths, is noisier and scores high
  (``docs/phase4_diagnostics.md`` 2026-11-13 and 2026-11-27). The two are counted apart.
- Each scored window carries whether it is over §4.2's null-trial bar, read on its own
  (second × delivering egg) cells (:func:`gcpsig.paths.window.exceeds_null_bar`), in the
  scores' ``over_null_bar`` column (amendment 2026-12-08, twenty-seventh entry, decided by the owner
  on 2026-12-09, item 6 (a)). It reads no label and changes no score: the window is ranked and
  de-seasonalised as any other, and only an event's sum leaves it out
  (:func:`gcpsig.anomaly.enrichment.aggregate_enrichment`), at the event's own times and at
  every shift alike, because every scored window carries it.

Constants (completing the seven-element audit table for the label-
free modules)
-------------
- :data:`WINDOW_SECONDS` = 900
- :data:`STRIDE_SECONDS` = 300
- :data:`HOLDOUT_FRACTION` = 0.10

Together with :data:`gcpsig.anomaly.variance_norm.ZERO_TOLERANCE`,
:data:`gcpsig.anomaly.variance_norm.SUBSPACE_THRESHOLD`,
:data:`gcpsig.anomaly.variance_norm.SVD_RCOND_FACTOR`, and
:data:`gcpsig.anomaly.score.K_NEIGHBORS`, the Phase 6 chunk-6 runner
will echo all seven into the lock-in audit ``config_echo``. Any
change is an amendment.

References
----------
- ``docs/pre_registration.md`` §6.6 (window / stride / holdout
  fraction; item 1, the scored window); §5.1 (path construction); Appendix A rows
  "Anomaly scan window", "Anomaly scan stride", "Anomaly scan k-NN", "Phase-4 scored window";
  §4.2's null-trial bar, which governs Phases 3-5, read in Phase 4 on each scored window
  (amendment 2026-12-08, twenty-seventh entry, ``docs/drafts/amendments_2026-12-08_B.md`` on branch
  ``s1-amend-drafts-b``; the owner's decision of 2026-12-09, item 6 (a)).
- ``docs/phase4_diagnostics.md`` chunk-3 entry; 2026-11-13 and 2026-11-27, the partial-window
  measurement behind the scored-window rule.
"""

from __future__ import annotations

import enum
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from gcpsig.anomaly._holdout_cache import (
    cache_key,
    cache_path,
    read_cache,
    write_cache,
)
from gcpsig.anomaly.score import K_NEIGHBORS, KNNAnomalyScorer
from gcpsig.anomaly.variance_norm import fit_variance_norm
from gcpsig.config import RNG_SEED
from gcpsig.paths.features import (
    SUBPATH_TAU_HEADLINE,
    complete_subpaths,
    window_feature,
)
from gcpsig.paths.window import build_window, exceeds_null_bar

__all__ = [
    "HOLDOUT_FRACTION",
    "NULL_BAR_COLUMN",
    "STRIDE_SECONDS",
    "WINDOW_SECONDS",
    "HoldoutFit",
    "ScanResult",
    "ScoredWindow",
    "Unscored",
    "WindowFeatures",
    "build_window_starts",
    "fit_holdout_scorer",
    "run_scan",
]

#: Sliding-window duration (seconds), pre-reg Appendix A row
#: "Anomaly scan window".
WINDOW_SECONDS: Final[int] = 900

#: Sliding-window stride (seconds), pre-reg Appendix A row
#: "Anomaly scan stride".
STRIDE_SECONDS: Final[int] = 300

#: Fraction of the window index drawn into the variance-norm fitting
#: corpus, pre-reg §6.6 "10 % of windows sampled uniformly from the
#: main set".
HOLDOUT_FRACTION: Final[float] = 0.10

#: The scores' column holding whether each scored window is over §4.2's null-trial bar on its own
#: cells (amendment 2026-12-08, twenty-seventh entry);
#: :func:`gcpsig.anomaly.enrichment.build_aggregate_score_field` reads it by this name.
NULL_BAR_COLUMN: Final[str] = "over_null_bar"

#: Truncation depth for signatures consumed by the variance norm.
#: Locked to the pre-reg's headline depth ``L = 5`` (Appendix A row
#: "Headline depth"); chunk 1's diagnostics record the no-φ-scaling
#: decision that makes the scan agnostic to §9.1's locked ``c``.
_SCAN_SIGNATURE_DEPTH: Final[int] = 5


def build_window_starts(
    start_date: datetime,
    end_date: datetime,
    *,
    window_seconds: int = WINDOW_SECONDS,
    stride_seconds: int = STRIDE_SECONDS,
) -> list[datetime]:
    """Enumerate every window-start timestamp in ``[start_date, end_date)``.

    Each window covers ``[w, w + window_seconds)`` and must fit
    entirely within ``[start_date, end_date)`` — the last window's
    end never exceeds ``end_date``. With ``window_seconds = 900`` and
    ``stride_seconds = 300`` this gives the canonical 288 windows per
    24 h of archive coverage.

    Parameters
    ----------
    start_date, end_date
        UTC-aware datetimes bounding the scan. Must satisfy
        ``end_date > start_date``; otherwise an empty list is
        returned. Naive datetimes are rejected by the downstream
        :func:`gcpsig.paths.window.build_window` call, but for the
        window-index computation we only need the timestamps to be
        comparable.
    window_seconds, stride_seconds
        Geometry. Default to the pre-registered constants.

    Returns
    -------
    list[datetime]
        Window-start timestamps in ascending order. Empty if the
        date range is shorter than one window.

    Raises
    ------
    ValueError
        If ``window_seconds`` or ``stride_seconds`` is non-positive.
    """
    if window_seconds <= 0:
        raise ValueError(f"window_seconds must be > 0; got {window_seconds}")
    if stride_seconds <= 0:
        raise ValueError(f"stride_seconds must be > 0; got {stride_seconds}")
    if end_date <= start_date:
        return []
    span_seconds = int((end_date - start_date).total_seconds())
    if span_seconds < window_seconds:
        return []
    n_windows = (span_seconds - window_seconds) // stride_seconds + 1
    return [start_date + timedelta(seconds=int(i * stride_seconds)) for i in range(n_windows)]


@dataclass(frozen=True, eq=False)
class HoldoutFit:
    """Result of :func:`fit_holdout_scorer`: fitted scorer + provenance.

    Attributes
    ----------
    scorer
        Fitted :class:`gcpsig.anomaly.KNNAnomalyScorer`. Pass to
        :func:`run_scan` as the ``scorer`` argument.
    holdout_window_starts
        UTC-aware timestamps of the windows that entered the
        variance-norm fitting corpus, in ascending order. Must be
        passed to :func:`run_scan` as ``holdout_window_starts`` so
        the scan can exclude these from scoring.
    cache_hit
        ``True`` iff the holdout list was loaded from the on-disk
        cache (i.e. the same sampling parameters had been used
        before). ``False`` on first run for a given configuration.
    cache_key
        16-hex-character content-addressed cache key.
    cache_file
        Path on disk to the cache JSON.
    n_holdout_signatures_fit
        Number of windows whose signatures actually entered the SVD
        fit. Equal to ``len(holdout_window_starts)`` in the common
        case; smaller if some holdout windows had no feature — zero active eggs, or
        no complete 3-second sub-path — or a sub-path that is not complete (they are
        skipped, the rest of the corpus is used, and each is counted below).
    n_holdout_skipped_windows, n_holdout_partial_windows
        The holdout windows left out of the fit, by kind, as :func:`run_scan` counts
        the windows it scores: with no feature, and with some complete sub-paths but
        not all. ``n_holdout_signatures_fit`` plus the two is the holdout's size. The
        scan never reads a holdout window, so §6.6's two unscored counts, which are
        the whole grid's, take the holdout's share from here (review round 13, K2).
    """

    scorer: KNNAnomalyScorer
    holdout_window_starts: tuple[datetime, ...]
    cache_hit: bool
    cache_key: str
    cache_file: Path
    n_holdout_signatures_fit: int
    n_holdout_skipped_windows: int
    n_holdout_partial_windows: int


@dataclass(frozen=True, eq=False)
class ScanResult:
    """Result of :func:`run_scan`: scores + skipped-window count.

    Attributes
    ----------
    scores
        :class:`pandas.DataFrame` with three columns:
        ``window_start`` (UTC-aware ``datetime64[ns, UTC]``),
        ``score`` (``float64``) and :data:`NULL_BAR_COLUMN` (``bool``: the window is over
        §4.2's null-trial bar on its own cells, amendment 2026-12-08, twenty-seventh entry). Rows
        are in ascending window order. ``+∞`` scores are allowed (chunk-2's out-of-subspace
        saturation propagates here); ``NaN`` is not produced.
    n_skipped_windows
        Number of scoring-set windows skipped because they had no feature: zero
        active eggs, or no complete sub-path. Recorded so a downstream sanity check can flag
        unexpectedly many skipped windows.
    n_partial_windows
        Number of scoring-set windows skipped because some of their sub-paths were complete
        and not all: §6.6 scores only a window whose every sub-path is complete (amendment
        2026-11-27, second entry), and reports this count apart from ``n_skipped_windows``.
    """

    scores: pd.DataFrame
    n_skipped_windows: int
    n_partial_windows: int


def fit_holdout_scorer(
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
    features: WindowFeatures | None = None,
) -> HoldoutFit:
    """Draw the variance-norm holdout, fit the scorer, return the manifest.

    Flow:

    1. Enumerate every window-start in ``[start_date, end_date)``.
    2. Compute the content-addressed cache key from the sampling
       parameters and check :func:`gcpsig.anomaly._holdout_cache.read_cache`.
    3. On a cache miss: deterministically shuffle the window index
       (via :class:`numpy.random.Generator` seeded from a
       :class:`numpy.random.SeedSequence` to match the chunk-1
       precedent), take the first
       ``round(holdout_fraction · n_windows)`` indices (with a floor
       of ``1`` so a non-empty date range always produces a non-empty
       holdout), sort them, and write to cache.
    4. Compute the §5.1 sub-path expected signature (L = 5,
       τ_s = 3 s) of each holdout window's network z-series. Windows with no feature (zero
       active eggs, or no complete sub-path) and windows with a sub-path that is not complete
       are skipped (no contribution to the fit; amendment 2026-11-27, second entry), and
       counted by kind (:attr:`HoldoutFit.n_holdout_skipped_windows`,
       :attr:`HoldoutFit.n_holdout_partial_windows`).
    5. Stack into a corpus matrix, fit :func:`fit_variance_norm`,
       wrap in :class:`KNNAnomalyScorer`.

    Parameters
    ----------
    archive_dir
        Directory containing ``{YYYY}.parquet`` files. Real cleaned
        archive or :class:`PseudoArchiveEmitter` output — both work.
    start_date, end_date
        UTC-aware datetimes bounding the scan. Half-open
        ``[start_date, end_date)``.
    holdout_cache_dir
        Directory for the holdout-cache JSON. Created if absent.
    seed
        Sampling RNG seed. Defaults to :data:`gcpsig.config.RNG_SEED`.
    window_seconds, stride_seconds, holdout_fraction, k_neighbors
        Sliding-window geometry, holdout fraction, and kNN-Mean
        ``k``. All default to the pre-registered constants. Override
        only in unit tests probing the sampling boundaries.
    features
        Where each holdout window's feature comes from in place of ``archive_dir``'s
        (:data:`WindowFeatures`): §8's out-of-bound and error-list arms pass theirs
        (:mod:`gcpsig.controls.phase4_arms`). ``None``, the primary run's, reads the window from
        ``archive_dir`` as :func:`_signature_for_window` does.

    Returns
    -------
    HoldoutFit

    Raises
    ------
    ValueError
        If the date range is empty or shorter than one window, or if
        every holdout window had no feature (so the corpus
        matrix is empty and the SVD has nothing to fit).
    """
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
    n_skipped = 0
    n_partial = 0
    for t in holdout_starts:
        sig = (
            _scored_window(archive_path, t, window_seconds)
            if features is None
            else features(t, window_seconds)
        )
        if sig is Unscored.NO_FEATURE:
            n_skipped += 1
        elif sig is Unscored.PARTIAL:
            n_partial += 1
        else:
            corpus_rows.append(sig.feature)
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
        n_holdout_skipped_windows=n_skipped,
        n_holdout_partial_windows=n_partial,
    )


def run_scan(
    archive_dir: Path | str,
    start_date: datetime,
    end_date: datetime,
    scorer: KNNAnomalyScorer,
    *,
    holdout_window_starts: tuple[datetime, ...] = (),
    window_seconds: int = WINDOW_SECONDS,
    stride_seconds: int = STRIDE_SECONDS,
    features: WindowFeatures | None = None,
) -> ScanResult:
    """Walk the archive, score every non-holdout window, return scores.

    Streams one window at a time:

    1. Slice the parquet at the window's bounds via
       :func:`build_window`.
    2. Take the network z-series
       (:meth:`Window.network_z_series`).
    3. Compute its §5.1 sub-path expected signature (L = 5,
       τ_s = 3 s).
    4. Score against the fitted ``scorer``.

    No intermediate ``(n_windows, signature_dim)`` matrix is ever
    materialised. Each scored window's row carries whether it is over §4.2's null-trial bar on
    its own cells (:data:`NULL_BAR_COLUMN`, amendment 2026-12-08, twenty-seventh entry), which
    leaves its score as it is. Holdout windows are skipped entirely. Windows with no feature — zero
    active eggs (no surviving egg has any non-null reading in the window), or every
    3-second sub-window holding a second no egg reports (amendment 2026-11-11, fourth
    entry) — are skipped and counted in :attr:`ScanResult.n_skipped_windows`. Windows with
    some complete sub-paths but not all are skipped and counted in
    :attr:`ScanResult.n_partial_windows` (amendment 2026-11-27, second entry).

    Parameters
    ----------
    archive_dir
        Directory containing ``{YYYY}.parquet`` files.
    start_date, end_date
        UTC-aware datetimes bounding the scan. Half-open
        ``[start_date, end_date)``. Should match the values passed
        to :func:`fit_holdout_scorer` so the holdout-vs-scoring
        partition is coherent.
    scorer
        Fitted :class:`KNNAnomalyScorer` from
        :func:`fit_holdout_scorer`. The same instance is reused for
        every query.
    holdout_window_starts
        UTC-aware timestamps of holdout windows (typically
        ``HoldoutFit.holdout_window_starts``). Membership is tested
        against this set and matched windows are skipped.
    window_seconds, stride_seconds
        Geometry. Must match the values used when fitting.
    features
        Where each window's feature comes from in place of ``archive_dir``'s, as for
        :func:`fit_holdout_scorer`; ``None``, the primary run's, reads the archive.

    Returns
    -------
    ScanResult

    Notes
    -----
    Reproducibility: with the same parameters and archive contents,
    two calls produce byte-identical ``ScanResult.scores`` DataFrames.
    The scoring path is deterministic — :func:`fit_variance_norm`
    uses :func:`numpy.linalg.svd` (deterministic) and the kNN-Mean
    aggregation uses :func:`numpy.partition` + :func:`numpy.mean`
    (deterministic).
    """
    archive_path = Path(archive_dir)
    starts = build_window_starts(
        start_date,
        end_date,
        window_seconds=window_seconds,
        stride_seconds=stride_seconds,
    )
    holdout_set = set(holdout_window_starts)
    score_rows: list[tuple[datetime, float, bool]] = []
    n_skipped = 0
    n_partial = 0
    for t in starts:
        if t in holdout_set:
            continue
        sig = (
            _scored_window(archive_path, t, window_seconds)
            if features is None
            else features(t, window_seconds)
        )
        if sig is Unscored.NO_FEATURE:
            n_skipped += 1
            continue
        if sig is Unscored.PARTIAL:
            n_partial += 1
            continue
        score_rows.append((t, scorer.score(sig.feature), sig.over_null_bar))

    if score_rows:
        df = pd.DataFrame(score_rows, columns=["window_start", "score", NULL_BAR_COLUMN])
        df["window_start"] = pd.to_datetime(df["window_start"], utc=True)
        df["score"] = df["score"].astype(np.float64)
        df[NULL_BAR_COLUMN] = df[NULL_BAR_COLUMN].astype(bool)
    else:
        df = pd.DataFrame(
            {
                "window_start": pd.Series(dtype="datetime64[ns, UTC]"),
                "score": pd.Series(dtype=np.float64),
                NULL_BAR_COLUMN: pd.Series(dtype=bool),
            }
        )
    return ScanResult(scores=df, n_skipped_windows=n_skipped, n_partial_windows=n_partial)


class Unscored(enum.Enum):
    """Why §6.6 gives a window no score."""

    #: No active egg, or no complete sub-path: the window has no §5.1 feature (amendment
    #: 2026-11-11, fourth entry).
    NO_FEATURE = "no_feature"
    #: Some sub-paths complete and not all: §6.6 scores only a window whose every sub-path is
    #: complete (amendment 2026-11-27, second entry).
    PARTIAL = "partial"


@dataclass(frozen=True, eq=False)
class ScoredWindow:
    """A window §6.6 scores: its §5.1 feature, and whether it is over §4.2's null-trial bar.

    Attributes
    ----------
    feature
        The §5.1 sub-path expected signature (L = 5, τ_s* = 3 s) the scorer reads.
    over_null_bar
        Whether more than 30% of the window's (second × delivering egg) cells are null
        (:func:`gcpsig.paths.window.exceeds_null_bar`). It changes nothing in the scan: an
        event's sum does not read such a window (amendment 2026-12-08, twenty-seventh entry).
    """

    feature: npt.NDArray[np.float64]
    over_null_bar: bool


#: A scored window, or why §6.6 leaves it unscored, from its start and length in seconds: what
#: :func:`fit_holdout_scorer` and :func:`run_scan` read in place of :func:`_scored_window` on the
#: archive when they are given one. §8's out-of-bound and error-list arms pass theirs, which read
#: §6.6's scored window and §4.2's bar on the primary analysis's cells and the feature on the
#: arm's trials (:mod:`gcpsig.controls.phase4_arms`). A callable that raises refuses the run.
WindowFeatures = Callable[[datetime, int], "ScoredWindow | Unscored"]


def _signature_for_window(
    archive_path: Path,
    t_start: datetime,
    window_seconds: int,
) -> npt.NDArray[np.float64] | Unscored:
    """Return :func:`_scored_window`'s feature for one window, or why §6.6 leaves it unscored.

    The feature alone, without §4.2's bar: the form the scan read before the bar was carried
    (amendment 2026-12-08, twenty-seventh entry), kept for the tests that hold the scan to its
    earlier self.
    """
    scored = _scored_window(archive_path, t_start, window_seconds)
    return scored if isinstance(scored, Unscored) else scored.feature


def _scored_window(
    archive_path: Path,
    t_start: datetime,
    window_seconds: int,
) -> ScoredWindow | Unscored:
    """Build the §5.1 sub-path expected-signature feature for one window, or say why not.

    Per §6.6 item 1 (amendment 2026-07-11): the mean truncated
    signature at depth 5 over τ_s* = 3 s sub-paths of the window's
    network z-series — the same feature construction as the supervised
    tests, keeping one path-feature definition project-wide. The
    real-archive scan has never run (archive-gated), so no scores
    predate this construction.

    Returns :attr:`Unscored.NO_FEATURE` for a window with no feature: one with zero active eggs
    (no surviving non-null measurement anywhere in the window), or one in which every 3-second
    sub-window holds a second no egg reports (amendment 2026-11-11, fourth entry). Returns
    :attr:`Unscored.PARTIAL` for a window with some complete sub-windows and not all, which
    §6.6 does not score (amendment 2026-11-27, second entry). The holdout fit drops both from
    the corpus, and :func:`run_scan` counts them apart. At the scan's 900 s and τ_s* = 3 s the
    sub-windows tile the window, so a scored window has an egg reporting in every second.

    A scored window carries whether it is over §4.2's null-trial bar, read on the same window's
    cells (:func:`gcpsig.paths.window.exceeds_null_bar`; amendment 2026-12-08, twenty-seventh
    entry). Every second reported is not every cell: two of four eggs silent for most of the window
    leave it scored and over the bar (review round 13, K1).

    Notes
    -----
    Reuses :func:`gcpsig.paths.window.build_window`,
    :func:`gcpsig.paths.features.complete_subpaths` and
    :func:`gcpsig.paths.features.window_feature`
    end-to-end; the scan does not reimplement any of these. If §5.1
    changes the feature construction, the scan inherits the change.
    """
    window = build_window(archive_path, t_start, window_seconds)
    complete = complete_subpaths(window.reported_seconds(), tau=SUBPATH_TAU_HEADLINE)
    if not complete.any():
        # Covers the window with no active egg too: none of its seconds is reported.
        return Unscored.NO_FEATURE
    if not complete.all():
        return Unscored.PARTIAL
    return ScoredWindow(
        feature=window_feature(window, tau=SUBPATH_TAU_HEADLINE, depth=_SCAN_SIGNATURE_DEPTH),
        over_null_bar=exceeds_null_bar(window),
    )
