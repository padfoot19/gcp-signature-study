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
6. **An egg with no correlation** (amendment 2026-12-06, eighth entry): "An egg whose series has
   zero variance over the window, or over any lag-shifted span the matrix reads, has no
   correlation there. It is left out of that window's lag-augmented matrix, as §6.7 leaves it out
   of M_b, and the number left out is reported." The test is §6.7's own
   (:func:`gcpsig.network.phase5.zero_variance_series`) on each span (:func:`lagged_eggs`), and
   the window's null is drawn on the eggs kept. A window or tile left with fewer than two eggs
   has no lag-augmented matrix; the text is silent on it, and it is read as §6.7 reads a window
   left with fewer than two Phase-5 eggs in the primary reading: left out and counted
   (:func:`lagged_left_short`; :func:`gcpsig.network.phase5.kept_windows`).
7. **The period half** (the owner's decision of 2026-12-05, ``docs/preregistration_design_notes.md``
   2026-12-05, item 1): where Phase 5's period reading carries, the same construction is read on
   Phase 5's period tiles, each block's kept positions on the event's schedule and its five
   shadows, each tile against its own lagged null. Each summary's event mean is a weighted mean
   over every block's event-schedule tiles, its shadow mean one over every block's five shadow
   schedules' tiles, a tile of block b weighing ``n_tiles[b] ** TILE_WEIGHT_POWER`` as Phase 5's
   period statistic weighs it (:func:`gcpsig.supervised.period_rule.group_statistics`), and the
   difference is event less shadow (:func:`lagged_period_reading`).

**Choices the text leaves open** are the module constants below, each with the value
recommended and why. The owner chose every recommended value on 2026-11-29, and that A2's
"matched-maxima null" names no test, so no supplementary carries a p (§12.1). A choice made
after the data are seen is analytical flexibility, so each is fixed here, in code, first.

References
----------
- ``docs/pre_registration.md`` §7.8 (A1 and the lagged-correlation supplementary), §6.7 (M_b,
  its summaries, their standardisation), §5.1 (the z-increments), §12.1 (the ledger).
- ``docs/amendments.md`` 2026-10-08 (second entry: the supplementary lags M_b), 2026-11-25 (the
  period rule's tiles and shadows), 2026-11-27 (each window's triple against its own null),
  2026-11-28 (sixth entry: no p where no test is named), 2026-12-06 (eighth entry: an egg with
  zero variance over a span is left out).
- ``docs/preregistration_design_notes.md`` 2026-12-05, item 1 (A1 on both window sets);
  ``docs/phase3_diagnostics.md`` 2026-12-05 (its price).
- Pearson correlation of de-meaned series, as :func:`numpy.corrcoef` computes it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Literal

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.network.phase5 import (
    NULL_DRAWS,
    SUMMARY_NAMES,
    kept_windows,
    require_null_draws,
    window_without,
    zero_variance_series,
)
from gcpsig.network.statistics import matrix_summary_triple
from gcpsig.paths.transforms import z_score
from gcpsig.paths.window import Window
from gcpsig.supervised import period_rule as pr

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


def lagged_eggs(window: Window, *, lags: Sequence[int] = LAGS_SECONDS) -> tuple[int, ...]:
    """Return the eggs, by id, with no correlation in the window's lag-augmented matrix (§7.8-A1).

    An egg whose z-score series has zero variance over the window, or over any lag-shifted span
    the matrix reads (seconds ``[0, T − |τ|)`` and ``[|τ|, T)`` for each lag), has none: §6.7's
    test (:func:`gcpsig.network.phase5.zero_variance_series`), on each span. The lag-0 span is the
    window, so every egg §6.7 leaves out of M_b is left out here too (amendment 2026-12-06, eighth
    entry).

    Raises
    ------
    ValueError
        If the lags are not symmetric about 0 or leave fewer than two seconds to correlate.
    """
    z = z_score(window.trial_sums)
    _check_lags(lags, z.shape[0])
    flat = np.zeros(z.shape[1], dtype=bool)
    for lag in sorted({abs(int(v)) for v in lags}):
        for span in (z[: z.shape[0] - lag], z[lag:]):
            flat |= zero_variance_series(span)
    return tuple(window.egg_ids[i] for i in np.flatnonzero(flat))


class LaggedWindowLeftShortError(ValueError):
    """A window or tile left with fewer than two eggs once :func:`lagged_eggs` are left out.

    It has no lag-augmented matrix. :func:`run_lagged_correlation` and A1's period half leave it
    out and count it, as §6.7's primary reading leaves out a window with fewer than two Phase-5
    eggs (amendment 2026-12-06, eighth entry); :func:`lagged_window` raises it.

    Attributes
    ----------
    start
        The window's start.
    duration_seconds
        Its length in seconds.
    eggs
        The eggs it is left with, by id.
    left_out
        The eggs left out, by id.
    """

    def __init__(
        self,
        start: datetime,
        duration_seconds: int,
        eggs: tuple[int, ...],
        left_out: tuple[int, ...],
    ) -> None:
        self.start = start
        self.duration_seconds = duration_seconds
        self.eggs = eggs
        self.left_out = left_out
        super().__init__(
            f"the {duration_seconds}-s window at {start.isoformat()} is left with eggs "
            f"{list(eggs)} once eggs {list(left_out)}, with zero variance over it or a lag-shifted "
            "span, are left out, so it has no lag-augmented matrix (§7.8-A1)"
        )


def lagged_left_short(
    window: Window, *, lags: Sequence[int] = LAGS_SECONDS
) -> LaggedWindowLeftShortError | None:
    """Return the refusal a window left with fewer than two :func:`lagged_eggs` meets, or ``None``."""
    left_out = lagged_eggs(window, lags=lags)
    out = set(left_out)
    eggs = tuple(e for e in window.egg_ids if e not in out)
    if len(eggs) >= 2:
        return None
    return LaggedWindowLeftShortError(window.t_start, window.duration_seconds, eggs, left_out)


def lagged_window(
    window: Window, *, lags: Sequence[int] = LAGS_SECONDS
) -> tuple[Window, tuple[int, ...]]:
    """Return the window without its :func:`lagged_eggs`, and those eggs, by id.

    A window with none left out is returned itself, so its reading is unchanged to the bit.

    Raises
    ------
    LaggedWindowLeftShortError
        If fewer than two eggs remain.
    """
    left_out = lagged_eggs(window, lags=lags)
    kept = window_without(window, left_out)
    if len(kept.egg_ids) < 2:
        raise LaggedWindowLeftShortError(
            window.t_start, window.duration_seconds, kept.egg_ids, left_out
        )
    return kept, left_out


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


@dataclass(frozen=True, eq=False)
class LaggedTriple:
    """A window's lag-augmented triple and the eggs its matrix left out (:func:`lagged_eggs`)."""

    triple: F64
    eggs_left_out: tuple[int, ...]


def lagged_triple(window: Window, *, null_draws: int | None = LAGGED_NULL_DRAWS) -> LaggedTriple:
    """Return a window's lag-augmented triple on the eggs it keeps, and the eggs it left out.

    The eggs with no correlation over the window or a lag-shifted span are left out first
    (:func:`lagged_window`; amendment 2026-12-06, eighth entry). The triple is the three §6.7
    summaries of :func:`lag_augmented_matrix` on the eggs kept, at §7.8's lags and
    :data:`LAG_MAXIMUM`; with ``null_draws``, less their null mean over their null SD, coordinate
    by coordinate, the null drawn on the kept eggs' valid cells (:func:`lagged_null_moments`,
    seeded by :func:`lagged_null_seed` from the window's start). ``None`` reads the raw triple.

    Raises
    ------
    LaggedWindowLeftShortError
        If fewer than two eggs are kept.
    """
    kept, left_out = lagged_window(window)
    maximum = _lag_maximum()
    raw = np.asarray(
        matrix_summary_triple(lag_augmented_matrix(kept, maximum=maximum)), dtype=np.float64
    )
    if null_draws is None:
        return LaggedTriple(raw, left_out)
    moments = lagged_null_moments(
        kept.valid_mask, draws=null_draws, seed=lagged_null_seed(window), maximum=maximum
    )
    return LaggedTriple(np.asarray((raw - moments[0]) / moments[1], dtype=np.float64), left_out)


def lag_augmented_triple(window: Window, *, null_draws: int | None = LAGGED_NULL_DRAWS) -> F64:
    """Return a window's lag-augmented triple, read against its own null where ``null_draws`` is set.

    :func:`lagged_triple`'s triple, the eggs with no correlation left out.

    Raises
    ------
    LaggedWindowLeftShortError
        If fewer than two eggs are kept.
    """
    return lagged_triple(window, null_draws=null_draws).triple


def require_lagged_reading(
    null_draws: int | None, *, context: str, exploratory_reason: str | None
) -> None:
    """Refuse a lagged reading the module's decided constants do not build.

    With :data:`LAGGED_STANDARDISED` set, fewer null draws than §6.7's, or the raw triple, need a
    reason (:func:`gcpsig.network.phase5.require_null_draws`); with it off, ``null_draws`` is
    ``None``. Only :data:`LAGGED_COMPARISON`'s mean difference is built. Both halves of A1 read
    through it: :func:`run_lagged_correlation` and the period half's caller.

    Raises
    ------
    gcpsig.mmd.ProtocolViolationError
        If fewer draws than §6.7's are read without a reason.
    ValueError
        If ``null_draws`` disagrees with :data:`LAGGED_STANDARDISED`, or
        :data:`LAGGED_COMPARISON` is not the mean difference.
    """
    if LAGGED_STANDARDISED:
        require_null_draws(null_draws, context=context, exploratory_reason=exploratory_reason)
    elif null_draws is not None:
        raise ValueError(
            "LAGGED_STANDARDISED is off: the raw triple is read, so null_draws is None"
        )
    if LAGGED_COMPARISON != "mean_difference":
        raise ValueError(
            f"LAGGED_COMPARISON is {LAGGED_COMPARISON!r}; only the mean difference is built"
        )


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
    #: The event and baseline windows read, those left with fewer than two eggs left out.
    n_event_windows: int
    n_baseline_windows: int
    #: The null draws each window's triple was read against; ``None`` where the raw triple was.
    null_draws: int | None
    #: :data:`LAG_MAXIMUM` as the run read it.
    maximum: str
    #: Per event window read, in order: the eggs its lag-augmented matrix left out, their series
    #: of zero variance over it or a lag-shifted span (amendment 2026-12-06, eighth entry).
    event_eggs_left_out: tuple[int, ...] = ()
    #: The same per baseline window read.
    baseline_eggs_left_out: tuple[int, ...] = ()
    #: The event windows left with fewer than two eggs, by index in the event windows given: each
    #: takes its event out, its baselines with it (:func:`gcpsig.network.phase5.kept_windows`).
    event_windows_left_out: tuple[int, ...] = ()
    #: The baseline windows left with fewer than two eggs, by index in the baseline windows given.
    baseline_windows_left_out: tuple[int, ...] = ()
    #: The events, by index, whose window was read but every one of whose baselines was left out.
    events_without_baseline: tuple[int, ...] = ()


def run_lagged_correlation(
    event_windows: Sequence[Window],
    baseline_windows: Sequence[Window],
    *,
    null_draws: int | None = LAGGED_NULL_DRAWS,
    exploratory_reason: str | None = None,
    baseline_events: Sequence[int] | None = None,
) -> LaggedCorrelationResult:
    """Compare the lag-augmented matrix's three summaries between event and baseline windows.

    A window left with fewer than two eggs once :func:`lagged_eggs` are left out has no
    lag-augmented matrix and is left out of the comparison, as §6.7's primary reading leaves out a
    window with fewer than two Phase-5 eggs (:func:`gcpsig.network.phase5.kept_windows` with
    :func:`lagged_left_short`; amendment 2026-12-06, eighth entry): an event window takes its event
    out, its baselines with it, a baseline window that baseline, and an event every one of whose
    baselines is left out leaves too. Each is counted on the result.

    Parameters
    ----------
    event_windows, baseline_windows
        Phase 5's central windows and their matched baselines (§6.7), at least one of each.
    baseline_events
        Each baseline window's event, as its index in ``event_windows`` (Phase 5's
        ``baseline_events``); ``None`` ties no baseline to an event, so a short window leaves its
        own side alone.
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
        If either sample is empty, before or after the short windows are left out.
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
    require_lagged_reading(
        null_draws,
        context="§7.8 lagged-correlation supplementary",
        exploratory_reason=exploratory_reason,
    )
    kept = kept_windows(
        event_windows,
        baseline_windows,
        baseline_events,
        "leave_out",
        short_of=lagged_left_short,
    )
    if not kept.events or not kept.baselines:
        raise ValueError(
            f"the comparison keeps {len(kept.events)} event and {len(kept.baselines)} baseline "
            "windows once those with fewer than two eggs are left out"
        )
    read_events = [lagged_triple(event_windows[k], null_draws=null_draws) for k in kept.events]
    read_baselines = [
        lagged_triple(baseline_windows[j], null_draws=null_draws) for j in kept.baselines
    ]
    events = np.vstack([r.triple for r in read_events])
    baselines = np.vstack([r.triple for r in read_baselines])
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
        n_event_windows=len(read_events),
        n_baseline_windows=len(read_baselines),
        null_draws=null_draws,
        maximum=_lag_maximum(),
        event_eggs_left_out=tuple(len(r.eggs_left_out) for r in read_events),
        baseline_eggs_left_out=tuple(len(r.eggs_left_out) for r in read_baselines),
        event_windows_left_out=kept.event_windows_left_out,
        baseline_windows_left_out=kept.baseline_windows_left_out,
        events_without_baseline=kept.events_without_baseline,
    )


@dataclass(frozen=True)
class ShadowComparison:
    """One summary of the lag-augmented matrix on the period tiles, event schedule against shadows."""

    name: str
    #: The weighted mean over every block's event-schedule tiles.
    event_mean: float
    #: The weighted mean over every block's five shadow schedules' tiles.
    shadow_mean: float
    #: ``event_mean − shadow_mean``.
    difference: float


@dataclass(frozen=True)
class LaggedPeriodResult:
    """§7.8-A1's period half: Phase 5's period tiles against their shadows, no p (§12.1)."""

    lags_seconds: tuple[int, ...]
    #: The three summaries in §6.7's order (:data:`gcpsig.network.phase5.SUMMARY_NAMES`).
    summaries: tuple[ShadowComparison, ...]
    #: The period rule's events, in block order.
    event_ids: tuple[int, ...]
    n_blocks: int
    #: Each block's kept tiles, which each of its six schedules holds.
    n_tiles: tuple[int, ...]
    #: The null draws each tile's triple was read against; ``None`` where the raw triple was.
    null_draws: int | None
    #: :data:`LAG_MAXIMUM` as the run read it.
    maximum: str
    #: What the eggs with no correlation left out (amendment 2026-12-06, eighth entry): the tiles
    #: that left one out and the eggs they left out in all, over every tile read; the tiles left
    #: with fewer than two eggs, the block positions they took out
    #: (:func:`gcpsig.network.inputs.kept_positions`), and the events whose block kept none, which
    #: :attr:`event_ids` does not name.
    tiles_with_eggs_left_out: int = 0
    eggs_left_out: int = 0
    tiles_left_out: int = 0
    positions_left_out: int = 0
    blocks_left_out: tuple[int, ...] = ()


@dataclass(frozen=True)
class LaggedTilesLeftOut:
    """What A1's period half left out of its tiles, as :class:`LaggedPeriodResult` records it."""

    tiles_with_eggs_left_out: int = 0
    eggs_left_out: int = 0
    tiles_left_out: int = 0
    positions_left_out: int = 0
    blocks_left_out: tuple[int, ...] = ()


def lagged_period_reading(
    block_triples: Sequence[F64],
    *,
    event_ids: Sequence[int],
    null_draws: int | None,
    left_out: LaggedTilesLeftOut | None = None,
) -> LaggedPeriodResult:
    """Return the period half's reading: each summary's event-schedule and shadow means, weighted.

    Parameters
    ----------
    block_triples
        Each block's ``(6, kept tiles, 3)`` lag-augmented triples, the event's schedule first and
        its five shadows after, as :func:`gcpsig.network.inputs.block_triples` reads them with
        :func:`lag_augmented_triple`.
    event_ids
        The period rule's events, one a block, in block order.
    null_draws
        The draws each tile's triple was read against, recorded as read.
    left_out
        What the eggs with no correlation left out of the tiles, recorded as counted; ``None``
        where nothing was.

    Returns
    -------
    LaggedPeriodResult
        For each summary: over every block b and its ``n_b`` kept tiles, a tile weighing
        ``w_b = n_b ** TILE_WEIGHT_POWER``, the event mean
        ``Σ_b w_b Σ_t x_{b,0,t} / Σ_b w_b n_b``, the shadow mean
        ``Σ_b w_b Σ_{j≥1} Σ_t x_{b,j,t} / (5 Σ_b w_b n_b)``, and their difference. These are the
        means :func:`gcpsig.supervised.period_rule.group_statistics` forms at its observed row
        (``mean_x`` and ``mean_y``), read on the lagged triple. No p.

    Raises
    ------
    ValueError
        If there is no block, a block is not ``(6, n ≥ 1, 3)``, the events are not one a block,
        or a mean is not finite.

    References
    ----------
    - ``docs/pre_registration.md`` §7.8 (A1), §5.3 (the period rule's tiles and shadows), §6.7.
    - ``docs/preregistration_design_notes.md`` 2026-12-05, item 1.
    """
    blocks = [np.asarray(b, dtype=np.float64) for b in block_triples]
    if not blocks:
        raise ValueError("the period half needs at least one block")
    for b in blocks:
        if b.ndim != 3 or b.shape[0] != pr.SCHEDULES_PER_BLOCK or b.shape[1] < 1 or b.shape[2] != 3:
            raise ValueError(f"a block's lagged triples are (6, n >= 1, 3); got {b.shape}")
    if len(event_ids) != len(blocks):
        raise ValueError(f"{len(event_ids)} events name {len(blocks)} blocks")
    n_tiles = np.asarray([b.shape[1] for b in blocks], dtype=np.int64)
    weights = n_tiles.astype(np.float64) ** pr.TILE_WEIGHT_POWER
    total = float(weights @ n_tiles)
    sums = np.stack([b.sum(axis=1) for b in blocks])  # (blocks, 6, 3)
    weighted = (sums * weights[:, None, None]).sum(axis=0)  # (6, 3)
    event_means = weighted[0] / total
    shadow_means = weighted[1:].sum(axis=0) / (pr.N_SHADOWS * total)
    if not (np.isfinite(event_means).all() and np.isfinite(shadow_means).all()):
        raise ValueError("non-finite period means: check the tiles' lagged triples")
    return LaggedPeriodResult(
        lags_seconds=LAGS_SECONDS,
        summaries=tuple(
            ShadowComparison(
                name=name,
                event_mean=float(event_means[k]),
                shadow_mean=float(shadow_means[k]),
                difference=float(event_means[k] - shadow_means[k]),
            )
            for k, name in enumerate(SUMMARY_NAMES)
        ),
        event_ids=tuple(int(e) for e in event_ids),
        n_blocks=len(blocks),
        n_tiles=tuple(int(n) for n in n_tiles),
        null_draws=null_draws,
        maximum=_lag_maximum(),
        tiles_with_eggs_left_out=0 if left_out is None else left_out.tiles_with_eggs_left_out,
        eggs_left_out=0 if left_out is None else left_out.eggs_left_out,
        tiles_left_out=0 if left_out is None else left_out.tiles_left_out,
        positions_left_out=0 if left_out is None else left_out.positions_left_out,
        blocks_left_out=() if left_out is None else tuple(int(e) for e in left_out.blocks_left_out),
    )
