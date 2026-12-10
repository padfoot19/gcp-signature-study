"""Deterministic Phase 2 path-construction primitives.

Implements the per-window transforms specified in
``docs/pre_registration.md`` §5.1: per-(egg, second) z-score
normalisation with NaN→0 imputation, cumulative sum, normalised time
augmentation, and the Morrill et al. 2021 lead-lag transform, plus
the network-aggregation step ``Z_net(t) = (1/√N(t)) Σᵢ zᵢ(t)`` that
respects the *pre-imputation* measurement count.

All functions are pure: same input ⇒ bit-identical output. They take
``numpy`` arrays in and return ``numpy`` arrays out, with no I/O.
``window.py`` glues them onto cleaned-parquet windows and exposes
the network and per-egg path products.

References
----------
- ``docs/pre_registration.md`` §5.1 (path construction).
- ``docs/proposal_v2.pdf`` §5.1 Phase 2.
- Morrill, Salvi, Kidger, Foster, Lyons (2021), "A Generalised
  Signature Method for Multivariate Time Series Feature Extraction",
  https://arxiv.org/abs/2006.00873 (lead-lag, §3.2).
- ``docs/phase2_diagnostics.md`` (NaN→0 imputation policy, lead-lag
  formulation, network-normalisation count).
"""

from __future__ import annotations

import math
from typing import Final

import numpy as np
import numpy.typing as npt

from gcpsig.acquisition._gcp_format import (
    TRIAL_THEORETICAL_MEAN,
    TRIAL_THEORETICAL_VARIANCE,
)

#: Theoretical trial-sum standard deviation, ``√50``, used to convert
#: raw trial sums into z-units. Matches the convention in
#: ``gcpsig.acquisition.validate`` and ``gcpsig.controls.synthetic``.
_TRIAL_THEORETICAL_STD: Final[float] = math.sqrt(TRIAL_THEORETICAL_VARIANCE)


def z_score(trial_sums: npt.NDArray[np.floating]) -> npt.NDArray[np.float64]:
    """Convert trial sums to z-units, imputing ``NaN`` as ``0``.

    Parameters
    ----------
    trial_sums
        Raw trial sums with shape ``(n_seconds,)`` or
        ``(n_seconds, n_eggs)``. ``NaN`` entries indicate null trials
        (network outage or rotten-egg masking).

    Returns
    -------
    np.ndarray of float64, same shape as ``trial_sums``
        ``(x − 100) / √50`` with ``NaN → 0``.

    Notes
    -----
    The ``NaN → 0`` imputation realises Phase 2's locked invariant
    that null trials carry zero contribution to the path's
    increment. See ``docs/phase2_diagnostics.md`` for the full
    justification (max-likelihood under H₀; conservative w.r.t.
    signal; preserves the uniform sampling grid; matches Recipe #2
    in ``gcpsig.acquisition.validate``).
    """
    arr = np.asarray(trial_sums, dtype=np.float64)
    if arr.size == 0:
        return arr
    nan_mask = np.isnan(arr)
    z = (arr - TRIAL_THEORETICAL_MEAN) / _TRIAL_THEORETICAL_STD
    return np.where(nan_mask, 0.0, z)


def cumulative_sum(z_scores: npt.NDArray[np.floating]) -> npt.NDArray[np.float64]:
    """Cumulative sum along the time (first) axis.

    Parameters
    ----------
    z_scores
        Array of shape ``(n_seconds,)`` or ``(n_seconds, ...)``.

    Returns
    -------
    np.ndarray of float64, same shape
        ``S(k) = Σ_{t ≤ k} z(t)`` along axis 0.
    """
    arr = np.asarray(z_scores, dtype=np.float64)
    return np.cumsum(arr, axis=0)


def time_augment(
    values: npt.NDArray[np.floating],
    T: float,  # noqa: N803 — symbol matches ``docs/pre_registration.md`` §5.1
) -> npt.NDArray[np.float64]:
    """Prepend a normalised time coordinate ``τ(k) = k / T`` as column 0.

    For 1-D input of length ``n`` returns a path of shape ``(n, 2)``
    with columns ``(τ, value)``. For 2-D input of shape ``(n, d)``
    returns shape ``(n, d + 1)`` with the time coordinate as
    column 0.

    Parameters
    ----------
    values
        1-D series of length ``n``, or 2-D ``(n, d)`` multivariate
        series.
    T
        Total window duration, same units as the sampling cadence
        (typically seconds). Must be strictly positive.

    Returns
    -------
    np.ndarray of float64
        Time-augmented path with the time coordinate prepended.

    Notes
    -----
    The time coordinate is ``k / T`` for ``k ∈ {0, …, n − 1}``. With
    one sample per second over a window of duration ``T`` seconds
    the final time value is ``(T − 1) / T``, just under 1.
    Including ``k = T`` would alias onto the next window's first
    sample; excluding it keeps the path within the half-open
    interval ``[0, 1)``, symmetric with the half-open
    ``[t_start, t_start + T)`` window definition used by
    ``build_window``.
    """
    if T <= 0:
        raise ValueError(f"T must be strictly positive; got {T}")
    arr = np.asarray(values, dtype=np.float64)
    if arr.ndim not in (1, 2):
        raise ValueError(f"values must be 1-D or 2-D; got ndim={arr.ndim}")
    n = arr.shape[0]
    tau = np.arange(n, dtype=np.float64) / float(T)
    if arr.ndim == 1:
        return np.column_stack((tau, arr))
    out = np.empty((n, arr.shape[1] + 1), dtype=np.float64)
    out[:, 0] = tau
    out[:, 1:] = arr
    return out


def lead_lag(path: npt.NDArray[np.floating]) -> npt.NDArray[np.float64]:
    r"""Apply the Morrill et al. 2021 lead-lag transform (block ordering).

    For an input series of length ``n ≥ 1`` in ``R^d``, returns a path
    of length ``2n − 1`` whose row at index ``j ∈ {0, …, 2n − 2}`` is
    the concatenation of a *lead* and a *lag* vector, both in ``R^d``:

    - ``j = 2k`` (``k = 0, …, n − 1``): ``lead = lag = x_k``
    - ``j = 2k + 1`` (``k = 0, …, n − 2``): ``lead = x_{k+1}``,
      ``lag = x_k``

    Layout — Morrill et al. 2021 §3.2 / page 12, "single lag of a
    single timestep":

    .. math::

       \varphi(x) = \big((x_1, x_1), (x_2, x_1), (x_2, x_2),
       (x_3, x_2), \dots, (x_n, x_n)\big) \in S(\mathbb{R}^{2d})

    Each ``(x_a, x_b)`` is the ``2d``-dimensional concatenation of
    two ``d``-vectors, with the **lead block in columns
    ``[0, d)`` and the lag block in columns ``[d, 2d)``** — so the
    first ``d`` columns carry the lead time series ``(x_1, x_2,
    x_2, x_3, x_3, …, x_n)`` and the last ``d`` columns carry the
    lag time series ``(x_1, x_1, x_2, x_2, x_3, …, x_n)``. For a
    1-D input the layout reduces to columns ``(lead, lag)`` —
    byte-identical to the per-channel "interleaved" alternative.

    Parameters
    ----------
    path
        1-D series, or 2-D multivariate series of shape
        ``(n, d)``.

    Returns
    -------
    np.ndarray of float64, shape ``(2n − 1, 2d)`` (with ``d = 1`` for 1-D input)
        Lead-lag path with leads in the first ``d`` columns and lags
        in the next ``d``.

    Raises
    ------
    ValueError
        If ``path`` is not 1-D or 2-D, or if ``n < 1``.

    References
    ----------
    Morrill, Salvi, Kidger, Foster, Lyons (2021), "A Generalised
    Signature Method for Multivariate Time Series Feature
    Extraction", §3.2 and Appendix Table on page 12. The block
    ordering ``[leads | lags]`` is the literal column layout in the
    paper's ``φ(x) ∈ S(R^{2d})`` definition.
    """
    arr = np.asarray(path, dtype=np.float64)
    if arr.ndim == 1:
        arr = arr[:, None]
    elif arr.ndim != 2:
        raise ValueError(f"path must be 1-D or 2-D; got ndim={arr.ndim}")
    n, d = arr.shape
    if n < 1:
        raise ValueError("lead-lag requires at least one sample point")
    out_len = 2 * n - 1
    out = np.empty((out_len, 2 * d), dtype=np.float64)
    # Even rows (j = 2k, k = 0..n-1): lead = lag = x_k.
    out[0::2, :d] = arr
    out[0::2, d:] = arr
    if n >= 2:
        # Odd rows (j = 2k+1, k = 0..n-2): lead = x_{k+1}, lag = x_k.
        out[1::2, :d] = arr[1:]
        out[1::2, d:] = arr[:-1]
    return out


def lift_to_path(
    z_series: npt.NDArray[np.floating],
    *,
    T: float,  # noqa: N803 — symbol matches ``docs/pre_registration.md`` §5.1
) -> npt.NDArray[np.float64]:
    r"""Lift a z-increment series to the §5.1 4-channel path (steps 3-5).

    Cumulative sum **restarted at the origin**, time augmentation over ``T``, then the
    Morrill et al. 2021 lead-lag — the three steps every §5.1 path construction shares.

    Parameters
    ----------
    z_series
        1-D z-increment series of length ``n`` (a window's network series, one egg's
        series, or one sub-window's slice).
    T
        Duration the time coordinate normalises against, in the same units as the
        sampling cadence. Strictly positive.

    Returns
    -------
    np.ndarray of float64, shape ``(2n + 1, 4)``
        Columns ``(τ_lead, S_lead, τ_lag, S_lag)``. The cumulative sum contributes
        ``n + 1`` points — the origin plus one per second — so ``τ`` runs ``0 → n/T``
        inclusive and all ``n`` increments enter the path.

    Notes
    -----
    **Why this is one function and not three call sites.** A signature is
    translation-invariant, so a path whose cumulative sum starts at ``z₁`` depends only on
    the later increments: the series' first second sets an origin and is then discarded
    exactly, at every level. The 2026-08-19 amendment fixed that for the sub-path feature
    map and recorded that "one implementation changes ... every consumer routes through
    it". That was **false**: ``Window.network_path``, ``Window.per_egg_paths`` (removed
    2026-12-06, unused) and
    ``controls.runners.power_sweep._synthetic_network_path`` each carried their own copy of
    these three steps, and none of them was reached — the amendment landed in one of four
    places and the divergence went unnoticed for five days (amendment 2026-08-24). Routing
    every §5.1 lift through one function is what makes the next such split impossible
    rather than merely unlikely.

    References
    ----------
    - ``docs/pre_registration.md`` §5.1 steps 3-5.
    - ``docs/amendments.md`` 2026-08-19 (the origin restart), 2026-08-24 (its true scope).
    - ``docs/phase2_diagnostics.md`` 2026-08-24 (the measurements: exact invariance at
      1.9e-8 against a 2.1e6-scale feature, and the 6.9 % ``m = 1`` gap the restart closes
      to zero).
    """
    arr = np.asarray(z_series, dtype=np.float64)
    if arr.ndim != 1:
        raise ValueError(f"z_series must be 1-D (n_seconds,); got ndim={arr.ndim}")
    # One series is a batch of one: the three steps, and the origin restart, live in
    # `lift_to_paths` alone (2026-12-10; this function's own steps until then).
    path: npt.NDArray[np.float64] = lift_to_paths(arr[None, :], T=T)[0]
    return path


def lift_to_paths(
    z_rows: npt.NDArray[np.floating],
    *,
    T: float,  # noqa: N803 — symbol matches ``docs/pre_registration.md`` §5.1
) -> npt.NDArray[np.float64]:
    r"""Lift each row of a ``(k, n)`` array to its §5.1 4-channel path, as :func:`lift_to_path`.

    The batched form of :func:`lift_to_path`, which routes through this function: each row is one
    series' cumulative sum **restarted at the origin**, time augmentation over ``T``, then the
    Morrill et al. 2021 lead-lag. The ``k`` rows are carried as ``k`` channels of one time-first series
    through the same three primitives (:func:`cumulative_sum`, :func:`time_augment`,
    :func:`lead_lag`), each of which acts on a channel alone and copies the time column to every
    row, so row ``i`` of the result is the path of row ``i`` by the same arithmetic, value for
    value: a cumulative sum along time is the same sequential addition for one channel or many,
    and the rest are copies.

    Parameters
    ----------
    z_rows
        ``(k, n)`` z-increment series, one a row (a window's complete sub-windows, for
        :func:`gcpsig.paths.features.subpath_expected_signature`).
    T
        Duration the time coordinate normalises against. Strictly positive.

    Returns
    -------
    np.ndarray of float64, shape ``(k, 2n + 1, 4)``
        Row ``i`` is ``lift_to_path(z_rows[i], T=T)``: columns ``(τ_lead, S_lead, τ_lag,
        S_lag)``.

    Raises
    ------
    ValueError
        If ``z_rows`` is not two-dimensional, or ``T`` is not strictly positive.

    References
    ----------
    - ``docs/pre_registration.md`` §5.1 steps 3-5; ``docs/amendments.md`` 2026-08-19,
      2026-08-24 (why the lift has one home).
    - ``docs/phase2_diagnostics.md`` 2026-12-10, second entry (one signature call a window: the
      measurement this batched form was built for, and its byte-identity evidence).
    """
    arr = np.asarray(z_rows, dtype=np.float64)
    if arr.ndim != 2:
        raise ValueError(f"z_rows must be 2-D (k, n_seconds); got ndim={arr.ndim}")
    k, n = arr.shape
    # Time first, a series a channel: the origin, then each channel's running sum.
    from_origin = np.concatenate((np.zeros((1, k)), cumulative_sum(arr.T)))
    # Columns: τ_lead, k leads, τ_lag, k lags (lead_lag's [leads | lags] block layout).
    joint = lead_lag(time_augment(from_origin, T=T))
    out = np.empty((k, 2 * n + 1, 4), dtype=np.float64)
    out[:, :, 0] = joint[:, 0]
    out[:, :, 1] = joint[:, 1 : k + 1].T
    out[:, :, 2] = joint[:, k + 1]
    out[:, :, 3] = joint[:, k + 2 :].T
    return out


def network_average(
    z_scores: npt.NDArray[np.floating],
    valid_mask: npt.NDArray[np.bool_],
) -> npt.NDArray[np.float64]:
    """Compute ``Z_net(t) = (1/√N(t)) Σᵢ zᵢ(t)`` over originally-valid eggs.

    Parameters
    ----------
    z_scores
        Z-scored trial values of shape ``(n_seconds, n_eggs)``,
        already imputed (``NaN`` replaced by 0). Imputed seconds
        carry value 0.
    valid_mask
        Boolean array of shape ``(n_seconds, n_eggs)`` that is
        ``True`` exactly where the original ``trial_sum`` was
        non-null (pre-imputation). The normalisation count
        ``N(t) = Σᵢ valid_mask[t, i]`` reflects the actual
        measurement count, not the imputed count.

    Returns
    -------
    np.ndarray of float64, shape ``(n_seconds,)``
        Network-averaged z-score per second. Seconds where
        ``N(t) = 0`` (no valid measurement at all) emit ``0.0`` —
        consistent with the imputation convention.

    Notes
    -----
    Using the pre-imputation count is the *only* correct
    normalisation. If we used the post-imputation count we would
    dilute real measurements with imputed zeros wherever an egg
    dropped out, biasing ``Z_net`` towards zero in proportion to
    the dropout rate. Pre-registration §5.1 specifies "active
    eggs"; this function realises that on a per-second basis.
    """
    z = np.asarray(z_scores, dtype=np.float64)
    mask = np.asarray(valid_mask, dtype=bool)
    if z.shape != mask.shape:
        raise ValueError(f"z_scores shape {z.shape} does not match valid_mask shape {mask.shape}")
    if z.ndim != 2:
        raise ValueError(f"z_scores must be 2-D (n_seconds, n_eggs); got ndim={z.ndim}")
    contributions = np.where(mask, z, 0.0)
    sums = contributions.sum(axis=1)
    counts = mask.sum(axis=1).astype(np.float64)
    out = np.zeros(sums.shape, dtype=np.float64)
    nonzero = counts > 0
    out[nonzero] = sums[nonzero] / np.sqrt(counts[nonzero])
    return out
