r"""Phase 4 ranking step: descending score sort with deterministic tie-break.

Turns chunk 3's ``(window_start, score)`` DataFrame into a
``(rank, window_start, score)`` DataFrame, sorted descending on
``score`` with secondary ascending sort on ``window_start`` for
deterministic tie-breaking. The enrichment step's score field
(:func:`gcpsig.anomaly.enrichment.build_aggregate_score_field`) reads
this ranking for its normal scores; the top-``k`` selection
(``k = 500``) it once fed was retired by amendment 2026-09-25.

Decisions locked in chunk 4
---------------------------
- **Descending sort.** Higher score = more anomalous = lower rank-
  index. Rank 1 is the most anomalous window. It matched §6.6's
  wording until amendment 2026-09-25 replaced the top-``k`` rule:
  'windows ranked highest by signature anomaly score'.
- **``+∞`` lands at the top.** Saturating windows (any ``+∞`` in
  the kNN-Mean's ``k`` nearest distances per chunk 2) rank above
  every finite-score window. There may be multiple ``+∞`` windows;
  the secondary tie-break determines their order among themselves.
- **Tie-break: ``window_start`` ascending.** When two or more
  windows share a score (including the ``+∞`` saturation case), the
  earlier ``window_start`` gets the lower rank-index. The
  load-bearing property is that the tie-break is *deterministic and
  reproducible* — the specific direction ("earlier wins") is
  convention. Ascending matches the natural left-to-right reading
  of the score series and gives stable rank diffs between runs
  that share an initial date range.
- **Output schema: ``(rank, window_start, score)``.** ``rank`` is
  a 1-indexed ``int64``. No further columns; chunk 5 attaches any
  metadata it needs at its own boundary.
- **Pure function.** :func:`run_rank` returns a new DataFrame; the
  input is not mutated. The implementation copies any column it
  re-orders, so concurrent callers cannot race on the same input.
- **No top-``k`` truncation.** The output is the full ranked
  frame. Chunk 5 picks its own ``k`` (locked at ``500`` per pre-reg
  Appendix A row "Enrichment top-k") from this frame; future
  supplementary analyses can pick a different ``k`` without
  re-ranking.

Audit table is unchanged at seven constants — ranking introduces no
new locked parameters.

References
----------
- ``docs/pre_registration.md`` §6.6 (until amendment 2026-09-25,
  'windows ranked highest by signature anomaly score'; now the
  aggregate's normal scores).
- ``docs/phase4_diagnostics.md`` chunk-4 entry.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt
import pandas as pd

__all__ = ["run_rank"]

_INPUT_COLUMNS = ("window_start", "score")
_OUTPUT_COLUMNS = ("rank", "window_start", "score")


def run_rank(scores: pd.DataFrame) -> pd.DataFrame:
    r"""Rank scan-output windows by descending score with deterministic tie-break.

    Parameters
    ----------
    scores
        DataFrame with two columns: ``window_start`` (UTC-aware
        ``datetime64[ns, UTC]``) and ``score`` (``float64``). The
        shape of :attr:`gcpsig.anomaly.ScanResult.scores` from
        chunk 3. ``+∞`` is permitted in the ``score`` column and is
        placed above all finite scores in the output; ``NaN`` is
        rejected (chunk 3's pipeline never produces NaN, so its
        appearance here is a programming error).

    Returns
    -------
    pandas.DataFrame
        New DataFrame with columns ``[rank, window_start, score]`` in
        that order. ``rank`` is a 1-indexed ``int64``: rank 1 is the
        most anomalous window. Rows are in rank order. The input
        DataFrame is *not* mutated.

    Raises
    ------
    ValueError
        If ``scores`` is missing either expected column, or contains
        ``NaN`` values in the ``score`` column.

    Notes
    -----
    Sort algorithm: :func:`pandas.DataFrame.sort_values` with
    ``kind='stable'`` and ``ascending=[False, True]`` over
    ``(score, window_start)``. Stable sort is not strictly required
    (the secondary key uniquely orders any tie group provided
    ``window_start`` values are unique within the input, which they
    are by construction in chunk 3), but it costs nothing and
    documents the intent that no implicit ordering is being relied
    on. Empty input returns an empty DataFrame with the output
    schema; single-row input returns one row with ``rank = 1``.

    The output's ``rank`` column is materialised from
    :func:`numpy.arange`, not from any pandas ranking method —
    ``DataFrame.rank`` has tie-break behaviour ("dense", "min",
    "first", etc.) we explicitly do not want to depend on, and the
    arange form is faster and obviously contiguous from 1 to N.
    """
    missing = [c for c in _INPUT_COLUMNS if c not in scores.columns]
    if missing:
        raise ValueError(
            f"scores is missing expected column(s) {missing!r}; "
            f"got columns={list(scores.columns)!r}"
        )
    if scores["score"].isna().any():
        n_nan = int(scores["score"].isna().sum())
        raise ValueError(
            f"scores contains {n_nan} NaN value(s) in the score column; "
            "the Phase 4 pipeline does not produce NaN — chunk 3's "
            "ScanResult.scores has no NaN by construction. Investigate "
            "upstream rather than masking here."
        )

    if scores.empty:
        return pd.DataFrame(
            {
                "rank": pd.Series(dtype=np.int64),
                "window_start": pd.Series(dtype="datetime64[ns, UTC]"),
                "score": pd.Series(dtype=np.float64),
            }
        )

    sorted_df = scores[list(_INPUT_COLUMNS)].sort_values(
        by=["score", "window_start"],
        ascending=[False, True],
        kind="stable",
    )
    ranks: npt.NDArray[np.int64] = np.arange(1, len(sorted_df) + 1, dtype=np.int64)
    out = sorted_df.assign(rank=ranks).reset_index(drop=True)
    return out[list(_OUTPUT_COLUMNS)]
