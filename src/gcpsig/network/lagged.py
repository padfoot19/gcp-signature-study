r"""§7.8's lagged-correlation supplementary (probes A1): M_b with each pair at its best lag.

**What §7.8 says.** "At each lag τ ∈ {−300, −150, −60, −15, 0, 15, 60, 150, 300} s, the Pearson
correlation of each egg pair's de-meaned per-second z-increments with the second egg's series
shifted by τ; the per-pair maximum over τ forms a lag-augmented matrix, whose three summaries
(§6.7) are compared event-vs-baseline." It is exploratory, descriptive, gates no §7.4 outcome,
and names no test, so it carries no p (§12.1, amendment 2026-11-28, sixth entry). It is reported
beside the zero-lag Phase 5 result as robustness against finite-propagation coupling.

**The construction.**

1. A window's per-second z-increments are §5.1's, null trials imputed at 0
   (:func:`gcpsig.paths.transforms.z_score`), exactly what M_b reads
   (:func:`gcpsig.network.phase5.registered_triple`).
2. For a lag τ ≥ 0, ``C(τ)_ij`` is the Pearson correlation of egg i's series over seconds
   ``[0, T − τ)`` with egg j's over ``[τ, T)``: egg j's series shifted by τ, read on the seconds
   both lie in the window (:data:`LAG_OVERLAP`). A negative lag is the transpose,
   ``C(−τ) = C(τ)ᵀ``, so the lag set's symmetry makes the matrix below symmetric. At τ = 0,
   ``C(0)`` is M_b.
3. The lag-augmented matrix takes each pair's maximum over the nine lags
   (:data:`LAG_MAXIMUM`). Its diagonal is 1, the lag-0 self-correlation.
4. Its three §6.7 summaries (:func:`gcpsig.network.statistics.matrix_summary_triple`) are read
   against the window's own null, as §6.7 reads M_b's (amendment 2026-11-27): less their mean,
   over their standard deviation, over :data:`LAGGED_NULL_DRAWS` draws of independent N(0, 1)
   trials on the window's valid cells and 0 elsewhere, at its egg count, seeded per window from
   the project's seed, :data:`LAGGED_NULL_STREAM` and the window's start
   (:data:`LAGGED_STANDARDISED`).
5. Event against baseline is each summary's event mean, baseline mean and their difference over
   the pooled samples, as §6.7 contrasts them (:data:`LAGGED_COMPARISON`).

**Choices the text leaves open** are the module constants below, each with the value
recommended and why. The owner chose every recommended value on 2026-11-29, and that A2's
"matched-maxima null" names no test, so no supplementary carries a p (§12.1). A choice made
after the data are seen is analytical flexibility, so each is fixed here, in code, first.

References
----------
- ``docs/pre_registration.md`` §7.8 (A1 and the lagged-correlation supplementary), §6.7 (M_b,
  its summaries, their standardisation), §5.1 (the z-increments), §12.1 (the ledger).
- ``docs/amendments.md`` 2026-10-08 (second entry: the supplementary lags M_b), 2026-11-27 (each
  window's triple against its own null), 2026-11-28 (sixth entry: no p where no test is named).
- Pearson correlation of de-meaned series, as :func:`numpy.corrcoef` computes it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Literal

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.network.phase5 import NULL_DRAWS, SUMMARY_NAMES, require_null_draws
from gcpsig.network.statistics import matrix_summary_triple
from gcpsig.paths.transforms import z_score
from gcpsig.paths.window import Window

F64 = npt.NDArray[np.float64]

#: §7.8's lags, in seconds, as the text lists them. Fixed by the protocol, not a choice.
LAGS_SECONDS: Final[tuple[int, ...]] = (-300, -150, -60, -15, 0, 15, 60, 150, 300)

#: How each pair's maximum over the lags is read. DECIDED 2026-11-29 by the owner, at the
#: recommended ``"signed"``: the text's word is "maximum", and the largest correlation is the one a
#: coupling of either egg leading the other raises. ``"absolute"`` (the largest |r|) would read a
#: negative lagged coupling but folds sign, so sign-balanced structure, which M_b's spectral
#: summaries resolve (Outcome 8), would read as positive coupling; ``"largest_magnitude"`` keeps the
#: sign of the lag with the largest |r|. Both depart from the word without an argument the text
#: gives.
LAG_MAXIMUM: Final[str] = "signed"

#: Where a shifted series is read. DECIDED 2026-11-29 by the owner, at the recommended
#: ``"within_window"``: on the ``T − |τ|`` seconds both series lie in the window. Reading egg j's
#: series beyond the window would admit seconds before and after the registered window, which is
#: §7.8-A3's time displacement, "exactly the analytical flexibility the protocol exists to
#: eliminate". It costs the 300-s lag a third of a 900-s window. Only ``"within_window"`` is built.
LAG_OVERLAP: Final[str] = "within_window"

#: Whether each window's lag-augmented triple is read against its own null. DECIDED 2026-11-29 by
#: the owner, at the recommended ``True``: "three summaries (§6.7)" are, since amendment 2026-11-27,
#: read against the window's own null, and the reason that amendment gives, a window's coverage and
#: egg count moving the summaries' null law, applies more strongly to a maximum over nine
#: correlations, whose null mean grows as the window's effective sample shrinks. ``False`` reads the
#: raw triple.
LAGGED_STANDARDISED: Final[bool] = True

#: The null draws a window's lag-augmented triple is read against: §6.7's count for M_b's.
LAGGED_NULL_DRAWS: Final[int] = NULL_DRAWS

#: The stream a window's lagged null draws come from, keyed with the window's start. Its own,
#: so the draws are not Phase 5's (:data:`gcpsig.network.phase5.NULL_STREAM`).
LAGGED_NULL_STREAM: Final[int] = 7_801

#: How event is set against baseline. DECIDED 2026-11-29 by the owner, at the recommended
#: ``"mean_difference"``: each summary's event mean less its baseline mean over the pooled samples,
#: the direction §6.7's per-summary tests read through ``event_mean`` and ``baseline_mean``. The
#: alternatives are each summary's unbiased linear MMD² (§6.7's per-summary statistic without its
#: permutation), which drops the sign, or the joint RBF MMD² on the triple. None of them is a p.
LAGGED_COMPARISON: Final[str] = "mean_difference"

#: Draws computed at once: memory holds this many ``(T, N)`` arrays.
_NULL_CHUNK: Final[int] = 50

LagMaximum = Literal["signed", "absolute", "largest_magnitude"]
_LAG_MAXIMA: Final[tuple[str, ...]] = ("signed", "absolute", "largest_magnitude")


def _shifted_correlations(z: F64, lag: int) -> F64:
    """Return ``C(lag)`` for each array of a batch ``(k, T, N)``, ``lag ≥ 0``: ``(k, N, N)``.

    ``C_ij`` is the Pearson correlation of column i over rows ``[0, T − lag)`` with column j
    over ``[lag, T)``, each de-meaned over those rows, clipped to ``[−1, 1]`` as
    :func:`numpy.corrcoef` clips.
    """
    t = z.shape[1]
    a = z[:, : t - lag, :]
    b = z[:, lag:, :]
    a = a - a.mean(axis=1, keepdims=True)
    b = b - b.mean(axis=1, keepdims=True)
    n = t - lag
    cov = np.matmul(np.transpose(a, (0, 2, 1)), b) / (n - 1)
    sd_a = np.sqrt(np.einsum("ktn,ktn->kn", a, a) / (n - 1))
    sd_b = np.sqrt(np.einsum("ktn,ktn->kn", b, b) / (n - 1))
    corr = cov / sd_a[:, :, None] / sd_b[:, None, :]
    return np.asarray(np.clip(corr, -1.0, 1.0), dtype=np.float64)


def _lag_augmented_batch(z: F64, lags: Sequence[int], maximum: LagMaximum) -> F64:
    """Return the lag-augmented matrix of each array of a batch ``(k, T, N)``: ``(k, N, N)``.

    ``lags`` must be symmetric about 0 and hold 0, so the matrix is symmetric with unit diagonal.
    """
    stack = []
    for lag in sorted({abs(int(v)) for v in lags}):
        c = _shifted_correlations(z, lag)
        stack.append(c)
        if lag:
            stack.append(np.transpose(c, (0, 2, 1)))
    s = np.stack(stack)  # (n_lags, k, N, N)
    if maximum == "signed":
        out = s.max(axis=0)
    elif maximum == "absolute":
        out = np.abs(s).max(axis=0)
    elif maximum == "largest_magnitude":
        pick = np.argmax(np.abs(s), axis=0)[None]
        out = np.take_along_axis(s, pick, axis=0)[0]
    else:
        raise ValueError(f"unknown lag maximum {maximum!r}; expected one of {_LAG_MAXIMA}")
    return np.asarray(out, dtype=np.float64)


def _check_lags(lags: Sequence[int], n_seconds: int) -> None:
    values = [int(v) for v in lags]
    if 0 not in values or sorted(values) != sorted(-v for v in values):
        raise ValueError(f"the lags must hold 0 and be symmetric about it; got {values}")
    if max(abs(v) for v in values) > n_seconds - 2:
        raise ValueError(
            f"a lag of {max(abs(v) for v in values)} s leaves fewer than two seconds of a "
            f"{n_seconds}-s window to correlate"
        )


def lag_augmented_matrix(
    window: Window,
    *,
    lags: Sequence[int] = LAGS_SECONDS,
    maximum: LagMaximum = "signed",
) -> F64:
    """Return a window's lag-augmented matrix: each egg pair's correlation at its best lag.

    Parameters
    ----------
    window
        The window, at least two active eggs.
    lags
        The lags in seconds, holding 0 and symmetric about it; :data:`LAGS_SECONDS` is §7.8's.
    maximum
        How a pair's maximum is read (:data:`LAG_MAXIMUM` for the choice and its reason).

    Returns
    -------
    np.ndarray of float64, shape ``(N, N)``
        Symmetric, unit diagonal. With ``lags = (0,)`` it is M_b.

    Raises
    ------
    ValueError
        If the window has fewer than two eggs, the lags are not symmetric about 0 or leave fewer
        than two seconds to correlate, or a series has zero variance over a shifted span (a
        fully imputed egg), where its correlation is undefined.

    References
    ----------
    ``docs/pre_registration.md`` §7.8 (the lagged-correlation supplementary), §6.7 (M_b).
    """
    z = z_score(window.trial_sums)
    if z.ndim != 2 or z.shape[1] < 2:
        raise ValueError(f"a pairwise matrix needs at least two eggs; got shape {z.shape}")
    _check_lags(lags, z.shape[0])
    for lag in {abs(int(v)) for v in lags}:
        for span in (z[: z.shape[0] - lag], z[lag:]):
            flat = np.flatnonzero(span.var(axis=0) == 0.0)
            if flat.size:
                raise ValueError(
                    f"eggs {[window.egg_ids[i] for i in flat]} have zero variance over a span "
                    f"shifted by {lag} s, so their correlation is undefined"
                )
    return np.asarray(_lag_augmented_batch(z[None], lags, maximum)[0], dtype=np.float64)


def lagged_null_seed(window: Window) -> np.random.SeedSequence:
    """Return a window's lagged null stream: the project's seed, :data:`LAGGED_NULL_STREAM`, its start."""
    return np.random.SeedSequence(
        [
            RNG_SEED,
            LAGGED_NULL_STREAM,
            int(window.t_start.timestamp()),
            int(window.duration_seconds),
        ]
    )


def lagged_null_moments(
    valid_mask: npt.NDArray[np.bool_],
    *,
    draws: int,
    seed: np.random.SeedSequence,
    lags: Sequence[int] = LAGS_SECONDS,
    maximum: LagMaximum = "signed",
) -> F64:
    """Return the ``(2, 3)`` mean and SD (ddof 1) of the lag-augmented triple over null draws.

    Each draw is independent N(0, 1) trials on the valid cells and 0 elsewhere, as §5.1 imputes a
    null trial and as :func:`gcpsig.network.phase5.null_moments` draws M_b's null.

    Raises
    ------
    ValueError
        If fewer than two draws are asked for, or a coordinate's null SD is zero or not finite.
    """
    if draws < 2:
        raise ValueError(f"a null's SD needs at least two draws; got {draws}")
    valid = np.asarray(valid_mask, dtype=bool)
    _check_lags(lags, valid.shape[0])
    rng = np.random.default_rng(seed)
    triples = []
    for first in range(0, draws, _NULL_CHUNK):
        k = min(_NULL_CHUNK, draws - first)
        z = np.where(valid[None], rng.standard_normal((k, *valid.shape)), 0.0)
        for matrix in _lag_augmented_batch(z, lags, maximum):
            triples.append(np.asarray(matrix_summary_triple(matrix), dtype=np.float64))
    values = np.vstack(triples)
    moments = np.stack([values.mean(axis=0), values.std(axis=0, ddof=1)])
    if not (np.isfinite(moments).all() and (moments[1] > 0.0).all()):
        raise ValueError(f"the window's lagged null moments are degenerate: {moments.tolist()}")
    return np.asarray(moments, dtype=np.float64)


def lag_augmented_triple(window: Window, *, null_draws: int | None = LAGGED_NULL_DRAWS) -> F64:
    """Return a window's lag-augmented triple, read against its own null where ``null_draws`` is set.

    The three §6.7 summaries of :func:`lag_augmented_matrix` at §7.8's lags and
    :data:`LAG_MAXIMUM`; with ``null_draws``, less their null mean over their null SD, coordinate
    by coordinate (:func:`lagged_null_moments`, seeded by :func:`lagged_null_seed`). ``None``
    reads the raw triple.
    """
    maximum = _lag_maximum()
    raw = np.asarray(
        matrix_summary_triple(lag_augmented_matrix(window, maximum=maximum)), dtype=np.float64
    )
    if null_draws is None:
        return raw
    moments = lagged_null_moments(
        window.valid_mask, draws=null_draws, seed=lagged_null_seed(window), maximum=maximum
    )
    return np.asarray((raw - moments[0]) / moments[1], dtype=np.float64)


def _lag_maximum() -> LagMaximum:
    if LAG_MAXIMUM not in _LAG_MAXIMA:
        raise ValueError(f"LAG_MAXIMUM is {LAG_MAXIMUM!r}; expected one of {_LAG_MAXIMA}")
    return LAG_MAXIMUM  # type: ignore[return-value]


@dataclass(frozen=True)
class SummaryComparison:
    """One summary of the lag-augmented matrix, event against baseline."""

    name: str
    event_mean: float
    baseline_mean: float
    #: ``event_mean − baseline_mean``.
    difference: float


@dataclass(frozen=True)
class LaggedCorrelationResult:
    """§7.8's lagged-correlation supplementary: no p, since the section names no test (§12.1)."""

    lags_seconds: tuple[int, ...]
    #: The three summaries in §6.7's order (:data:`gcpsig.network.phase5.SUMMARY_NAMES`).
    summaries: tuple[SummaryComparison, ...]
    n_event_windows: int
    n_baseline_windows: int
    #: The null draws each window's triple was read against; ``None`` where the raw triple was.
    null_draws: int | None
    #: :data:`LAG_MAXIMUM` as the run read it.
    maximum: str


def run_lagged_correlation(
    event_windows: Sequence[Window],
    baseline_windows: Sequence[Window],
    *,
    null_draws: int | None = LAGGED_NULL_DRAWS,
    exploratory_reason: str | None = None,
) -> LaggedCorrelationResult:
    """Compare the lag-augmented matrix's three summaries between event and baseline windows.

    Parameters
    ----------
    event_windows, baseline_windows
        Phase 5's central windows and their matched baselines (§6.7), at least one of each.
    null_draws
        The draws each window's triple is read against; :data:`LAGGED_NULL_DRAWS` by default,
        ``None`` for the raw triple. Fewer than §6.7's, or ``None`` where
        :data:`LAGGED_STANDARDISED` is set, needs ``exploratory_reason``
        (:func:`gcpsig.network.phase5.require_null_draws`).
    exploratory_reason
        Why a run reads fewer draws than §6.7's.

    Returns
    -------
    LaggedCorrelationResult
        Each summary's event mean, baseline mean and difference. No p (§12.1, as amended
        2026-11-28, sixth entry).

    Raises
    ------
    ValueError
        If either sample is empty, or a window is refused by :func:`lag_augmented_matrix`.
    gcpsig.mmd.ProtocolViolationError
        If fewer draws than §6.7's are read without a reason.

    References
    ----------
    - ``docs/pre_registration.md`` §7.8, §6.7, §12.1.
    - ``docs/amendments.md`` 2026-10-08 (second entry), 2026-11-27, 2026-11-28 (sixth entry).
    """
    if not event_windows or not baseline_windows:
        raise ValueError(
            f"the comparison needs event and baseline windows; got {len(event_windows)} and "
            f"{len(baseline_windows)}"
        )
    if LAGGED_STANDARDISED:
        require_null_draws(
            null_draws,
            context="§7.8 lagged-correlation supplementary",
            exploratory_reason=exploratory_reason,
        )
    elif null_draws is not None:
        raise ValueError(
            "LAGGED_STANDARDISED is off: the raw triple is read, so null_draws is None"
        )
    if LAGGED_COMPARISON != "mean_difference":
        raise ValueError(
            f"LAGGED_COMPARISON is {LAGGED_COMPARISON!r}; only the mean difference is built"
        )
    events = np.vstack([lag_augmented_triple(w, null_draws=null_draws) for w in event_windows])
    baselines = np.vstack(
        [lag_augmented_triple(w, null_draws=null_draws) for w in baseline_windows]
    )
    event_means = events.mean(axis=0)
    baseline_means = baselines.mean(axis=0)
    return LaggedCorrelationResult(
        lags_seconds=LAGS_SECONDS,
        summaries=tuple(
            SummaryComparison(
                name=name,
                event_mean=float(event_means[k]),
                baseline_mean=float(baseline_means[k]),
                difference=float(event_means[k] - baseline_means[k]),
            )
            for k, name in enumerate(SUMMARY_NAMES)
        ),
        n_event_windows=len(event_windows),
        n_baseline_windows=len(baseline_windows),
        null_draws=null_draws,
        maximum=_lag_maximum(),
    )
