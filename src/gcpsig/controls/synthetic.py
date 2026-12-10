"""Synthetic per-second trial-sum generators for Phase 6 controls.

Implements §6.8 of ``docs/pre_registration.md``: the null and the
injection generators (i)–(v) the Phase 6 controls draw from, generator
(ii)'s integer form for §6.8.5's scan-recall plant, and the pseudo-archive
emitter with its overlays and offline mask that §6.8.5's arms read; §6.8.6's
control draws three of the generators; and the burst measurement's burst and
fluctuation arms (§6.8.7, amendment 2026-10-30, third entry). *(This listed "the
four data substrates" of four controls until 2026-10-30: the ``controls/`` round,
chunk 1, lens 2, C7. The two arms were added the same day and listed here from
2026-11-05: lens 8, L2.)* The generators are
parameter-bound objects; the actual sampling is a side-effect-free
``generate(n_seconds, n_eggs, *, seed)`` call.

A separate ``PseudoArchiveEmitter`` writes a generator's output to
parquet files matching ``gcpsig.acquisition.clean.PARQUET_SCHEMA``
byte-for-byte, so downstream phases (``evaluate_event`` and
beyond) read synthetic data through the same code paths as real data.

References
----------
- ``docs/pre_registration.md`` §6.8 (Phase 6 controls).
- ``docs/proposal_v2.pdf`` §7.5 (calibration policy).
- ``https://global-mind.org/recipe.html`` (theoretical σ² = 50 convention).
- ``docs/phase6_diagnostics.md`` (this commit's design notes, including
  the σ-to-probability conversion derivation and the AR(1) construction).
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Final, Protocol

import numpy as np
import numpy.typing as npt
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from scipy.signal import lfilter

from gcpsig.acquisition._gcp_format import (
    OUT_OF_BOUND_HIGH,
    OUT_OF_BOUND_LOW,
    SECONDS_PER_DAY,
    TRIAL_SIZE,
    TRIAL_THEORETICAL_MEAN,
    TRIAL_THEORETICAL_VARIANCE,
    UNSYNCHRONISED_EGGS,
)
from gcpsig.acquisition.clean import PARQUET_SCHEMA
from gcpsig.config import RNG_SEED

# ---------------------------------------------------------------------------
# Trial-physics constants (re-imported for visibility in this module's docs)
# ---------------------------------------------------------------------------

#: Theoretical standard deviation of a Binomial(200, 0.5) trial sum: √50.
_TRIAL_THEORETICAL_STD: Final[float] = math.sqrt(TRIAL_THEORETICAL_VARIANCE)


# ---------------------------------------------------------------------------
# Generator protocol
# ---------------------------------------------------------------------------


class TrialSumGenerator(Protocol):
    """Protocol every Phase 6 generator implements.

    A generator is a small parameter-bound object whose ``generate`` method
    returns a ``(n_seconds, n_eggs)`` ``float32`` array of trial sums. The
    array is dense (no ``NaN``) and its values are sampled independently
    across eggs unless documented otherwise.
    """

    def generate(
        self,
        n_seconds: int,
        n_eggs: int,
        *,
        seed: int = RNG_SEED,
    ) -> npt.NDArray[np.float32]:
        """Sample a ``(n_seconds, n_eggs)`` trial-sum array.

        Parameters
        ----------
        n_seconds
            Number of per-second trials to draw per egg.
        n_eggs
            Number of independent egg streams to draw.
        seed
            Integer seed routed to ``numpy.random.default_rng``. Defaults
            to ``gcpsig.config.RNG_SEED`` so that a generator used
            stand-alone is reproducible without further configuration.

        Returns
        -------
        np.ndarray[(n_seconds, n_eggs), float32]
            Trial sums. Always finite; values are not clipped to the
            physical ``[0, 200]`` range unless the generator's docstring
            says so.
        """
        ...


def _validate_shape(n_seconds: int, n_eggs: int) -> None:
    """Raise if either dimension is non-positive."""
    if n_seconds <= 0:
        raise ValueError(f"n_seconds must be positive; got {n_seconds}")
    if n_eggs <= 0:
        raise ValueError(f"n_eggs must be positive; got {n_eggs}")


# ---------------------------------------------------------------------------
# Generators
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BinomialNullGenerator:
    """GCP null: independent Binomial(200, 0.5) trial sums.

    Every per-second per-egg sample is an independent draw from
    ``Binomial(200, 0.5)``: mean 100, variance 50, no temporal or cross-egg
    correlation. It is §9.1's Type-I null, the seeded synthetic null at the
    selection's geometry with ρ = 0. For §6.8.1 and §6.8.2 it is a stand-in
    that does not certify lock-in: §6.8.1 names a pseudorandom clone of the
    tuning-span archive (amendment 2026-11-10, fifth entry), and §6.8.2 the
    tuning archive under permuted dates (amendment 2026-09-25, fourth entry).

    Notes
    -----
    The GCP archive's true null is a hardware-RNG draw, not an algorithmic
    one. ``BinomialNullGenerator`` stands in for the hardware null with
    the *same first two moments and the same independence structure*; it
    has none of the archive's roster churn, outages or diurnal structure.
    §6.8.1's clone has this law in the archive's own structure: its generator is
    ``controls.pseudorandom_clone``, the control on it unbuilt (registry
    ``s1-pseudorandom-archive-substrate``); GCP's own dataset no longer exists.
    *(This said it was "the substrate" of both controls, and that the
    dataset could be substituted by writing another generator, until
    2026-10-30: the ``controls/`` round, chunk 1, lens 1, K3.)*
    """

    def generate(
        self,
        n_seconds: int,
        n_eggs: int,
        *,
        seed: int = RNG_SEED,
    ) -> npt.NDArray[np.float32]:
        """Draw ``(n_seconds, n_eggs)`` independent Binomial(200, 0.5) values."""
        _validate_shape(n_seconds, n_eggs)
        rng = np.random.default_rng(seed)
        sums = rng.binomial(TRIAL_SIZE, 0.5, size=(n_seconds, n_eggs))
        return sums.astype(np.float32, copy=False)


@dataclass(frozen=True)
class MeanShiftGenerator:
    """Binomial null with a per-trial mean shift of ``delta_sigma`` σ-units.

    Generator (i) of §6.8 item 3, the network mean shift, kept as a
    reference: the field model XOR-cancels, and §9.1 selects c against
    generator (ii), "*not* the mean-shift injection". *(This called it the
    substrate of the §6.8.3 and §9.1 / §9.2 power curves until 2026-10-30:
    the ``controls/`` round, chunk 1, lens 1, K3.)* A shift expressed in
    σ-units of the trial-sum distribution is converted to a Bernoulli rate
    offset before sampling.

    Parameters
    ----------
    delta_sigma
        Shift of the per-trial mean expressed in trial-sum standard
        deviations (σ = √50). Must satisfy
        ``0 ≤ 0.5 + delta_sigma·√50/200 ≤ 1`` so the resulting Bernoulli
        rate is a valid probability — this allows ``|delta_sigma|`` up
        to 100/√50 ≈ 14.14. *(This said "roughly 7.07", which is √50,
        until 2026-10-30: lens 2, C6.)*

    Notes
    -----
    Conversion from σ-units to Bernoulli rate
    -----------------------------------------
    The recipe page (``https://global-mind.org/recipe.html`` step 3) and
    ``_gcp_format.TRIAL_THEORETICAL_VARIANCE`` fix the trial-sum null
    distribution as Binomial(200, 0.5), with mean ``μ = 100`` and
    variance ``σ² = 50``.

    A trial-sum mean shift of ``δ`` σ-units corresponds to shifting
    ``μ → μ + δ·σ = 100 + δ·√50``. The mean of Binomial(n, p) with
    ``n = 200`` is ``200·p``, so the equivalent shift in rate is

        Δp = (δ·√50) / 200

    i.e. ``p → 0.5 + δ·√50/200``. Substituting ``δ = 0.1`` (an
    illustration; §6.8.7 retired it as a selection magnitude) gives
    ``Δp ≈ 0.0035`` — a 0.35-percentage-point shift in the underlying
    Bernoulli rate. The variance of the shifted trial sum is
    ``200·p(1−p) ≈ 50·(1 − 4·Δp²)``; for ``δ = 0.1`` this is
    ``50·(1 − 5×10⁻⁵)``, indistinguishable from 50 at the precision the
    pipeline uses. Reporting it explicitly so future readers can audit
    that we did not separately calibrate the variance.
    """

    delta_sigma: float

    def __post_init__(self) -> None:
        """Reject ``delta_sigma`` values that imply a Bernoulli rate outside [0, 1]."""
        p_offset = self.delta_sigma * _TRIAL_THEORETICAL_STD / TRIAL_SIZE
        if not -0.5 <= p_offset <= 0.5:
            raise ValueError(
                "delta_sigma yields an out-of-range Bernoulli rate "
                f"(p_offset = {p_offset:.4g}); |delta_sigma| <= "
                f"{0.5 * TRIAL_SIZE / _TRIAL_THEORETICAL_STD:.4g} required"
            )

    def generate(
        self,
        n_seconds: int,
        n_eggs: int,
        *,
        seed: int = RNG_SEED,
    ) -> npt.NDArray[np.float32]:
        """Draw ``(n_seconds, n_eggs)`` Binomial(200, 0.5 + δ·√50/200) values."""
        _validate_shape(n_seconds, n_eggs)
        p_offset = self.delta_sigma * _TRIAL_THEORETICAL_STD / TRIAL_SIZE
        p = 0.5 + p_offset
        rng = np.random.default_rng(seed)
        sums = rng.binomial(TRIAL_SIZE, p, size=(n_seconds, n_eggs))
        return sums.astype(np.float32, copy=False)


@dataclass(frozen=True)
class MarginalBiasGenerator:
    """Pure marginal-bias counterpart to ``TemporalCorrelationGenerator``.

    Substrate of the **XOR-ablation control** (§6.8.4) — case (i): pure
    marginal bias with zero temporal correlation. Per-trial samples are
    independent ``Binomial(200, 0.5 + p_offset)`` draws.

    Parameters
    ----------
    p_offset
        Additive offset to the Bernoulli rate. ``-0.5 ≤ p_offset ≤ 0.5``.

    Notes
    -----
    ``MarginalBiasGenerator`` is parameterised in *probability units*
    rather than σ-units (cf. ``MeanShiftGenerator``) because the XOR
    ablation tests the *level-1* MMD's response to a known marginal
    deviation — the natural parameter is the underlying rate.
    Mathematically the two generators are equivalent under
    ``p_offset = delta_sigma · √50 / 200``; both are kept because each
    expresses a different control's intent in its own natural units.
    """

    p_offset: float

    def __post_init__(self) -> None:
        """Reject ``p_offset`` values outside ``[-0.5, 0.5]``."""
        if not -0.5 <= self.p_offset <= 0.5:
            raise ValueError(f"p_offset must lie in [-0.5, 0.5]; got {self.p_offset}")

    def generate(
        self,
        n_seconds: int,
        n_eggs: int,
        *,
        seed: int = RNG_SEED,
    ) -> npt.NDArray[np.float32]:
        """Draw ``(n_seconds, n_eggs)`` Binomial(200, 0.5 + p_offset) values."""
        _validate_shape(n_seconds, n_eggs)
        rng = np.random.default_rng(seed)
        sums = rng.binomial(TRIAL_SIZE, 0.5 + self.p_offset, size=(n_seconds, n_eggs))
        return sums.astype(np.float32, copy=False)


@dataclass(frozen=True)
class TemporalCorrelationGenerator:
    """Gaussian AR(1) trial sums: zero marginal bias, lag-1 ACF = ρ.

    Substrate of the **XOR-ablation control** (§6.8.4) — case (ii): pure
    temporal correlation with no marginal bias. Each egg's per-second
    series is an independent stationary AR(1) process whose marginal
    matches Binomial(200, 0.5)'s first two moments (mean 100, variance 50).

    Parameters
    ----------
    rho
        Lag-1 autocorrelation in ``(-1, 1)``.

    Notes
    -----
    Construction
    ------------
    For each egg independently:

    1. Draw a stationary initial value ``Y₀ ~ N(0, 50)``.
    2. For ``t = 1, …, n_seconds − 1``:
           ``Yₜ = ρ · Yₜ₋₁ + εₜ``,   ``εₜ ~ N(0, 50·(1 − ρ²))``.
    3. Emit ``Xₜ = 100 + Yₜ`` as the per-second trial sum.

    ``Yₜ`` is a stationary Gaussian AR(1) with marginal variance 50
    (the recipe's null variance) and lag-1 autocorrelation ρ. The
    process's higher-order autocovariance decays geometrically:
    ``Cov(Yₜ, Yₜ₊ₖ) = 50·ρᵏ``. ``Xₜ``'s marginal therefore matches
    the first two moments of Binomial(200, 0.5) exactly while
    introducing controlled lag-k correlation for the level-2+
    signature MMD to detect.

    Why Gaussian rather than discrete?
    ----------------------------------
    A discrete AR(1) on Binomial deviations exists (e.g. via
    Pitt-Walker thinning), but the simplest construction with the
    target moments and ACF is a Gaussian one. The XOR-ablation
    control needs only that level-1 MMD see no marginal deviation
    and that level-2+ MMD see autocorrelation; the marginal's exact
    shape is not load-bearing, so the cleaner construction is
    preferred. This is documented in ``docs/phase6_diagnostics.md``
    so a future reader can audit the choice. ``Xₜ`` is stored as
    ``float32`` and is *not* clipped to ``[0, 200]`` — clipping would
    introduce a small marginal deviation that defeats the control's
    purpose.
    """

    rho: float

    def __post_init__(self) -> None:
        """Reject ``rho`` outside the strict open interval ``(-1, 1)``."""
        if not -1.0 < self.rho < 1.0:
            raise ValueError(f"rho must lie strictly in (-1, 1); got {self.rho}")

    def generate(
        self,
        n_seconds: int,
        n_eggs: int,
        *,
        seed: int = RNG_SEED,
    ) -> npt.NDArray[np.float32]:
        """Draw ``(n_seconds, n_eggs)`` Gaussian AR(1) trial sums."""
        _validate_shape(n_seconds, n_eggs)
        rng = np.random.default_rng(seed)
        rho = self.rho
        marginal_var = float(TRIAL_THEORETICAL_VARIANCE)
        innovation_var = marginal_var * (1.0 - rho * rho)

        y = np.empty((n_seconds, n_eggs), dtype=np.float64)
        y[0] = rng.normal(loc=0.0, scale=math.sqrt(marginal_var), size=n_eggs)
        if n_seconds > 1:
            innovations = rng.normal(
                loc=0.0,
                scale=math.sqrt(innovation_var),
                size=(n_seconds - 1, n_eggs),
            )
            for t in range(1, n_seconds):
                y[t] = rho * y[t - 1] + innovations[t - 1]
        sums = TRIAL_THEORETICAL_MEAN + y
        return sums.astype(np.float32, copy=False)


@dataclass(frozen=True)
class InterEggCorrelationGenerator:
    """Equicorrelated eggs: contemporaneous pairwise correlation ρ, null marginals.

    Substrate of the **synthetic-injection** generator (ii) in §6.8 — the
    inter-egg correlation the GCP reports (Bancel–Nelson 2008). At each
    second the eggs share a common Gaussian factor, giving every egg pair
    the same contemporaneous correlation ρ while preserving the null
    marginal (mean 100, variance 50) and introducing **no temporal
    correlation**. This is the *relational* effect Phase 5 must reject on
    (Outcome 1 territory), and the level-2 off-diagonal effect §6.8 (ii)
    calibrates the φ-kernel and effect-size threshold against.

    Parameters
    ----------
    rho
        Contemporaneous pairwise correlation between every egg pair, in
        ``[0, 1)``. ``rho = 0`` reduces to independent eggs with the null
        marginal; ``rho → 1`` drives all eggs to a single common signal.
        The equicorrelation matrix ``(1−ρ)I + ρ·11ᵀ`` is positive
        semidefinite for all ``ρ ∈ [0, 1)`` and any egg count, so the
        common-factor construction below is always valid.

    Notes
    -----
    Construction
    ------------
    For each second ``t`` independently, with a common factor
    ``g(t) ~ N(0, 1)`` shared across eggs and idiosyncratic
    ``ε_i(t) ~ N(0, 1)`` independent across eggs:

        z_i(t) = √ρ · g(t) + √(1−ρ) · ε_i(t)
        X_i(t) = 100 + √50 · z_i(t)

    ``z_i(t)`` has unit variance and ``Corr(z_i, z_j) = ρ`` for ``i ≠ j``;
    ``X_i(t)`` therefore matches the first two moments of Binomial(200, 0.5)
    (mean 100, variance 50) exactly while carrying contemporaneous inter-egg
    correlation ρ and no lag structure.

    A Gaussian (rather than discrete correlated-Binomial) construction is
    used for the same reason as ``TemporalCorrelationGenerator``: it is the
    simplest construction with the target moments and an exactly controlled
    ρ, and the marginal's discrete shape is not load-bearing for the
    level-2 inter-egg structure the control exercises. ``X_t`` is stored as
    ``float32`` and is *not* clipped to ``[0, 200]`` — clipping would bias
    the marginal and perturb the controlled correlation.
    """

    rho: float

    def __post_init__(self) -> None:
        """Reject ``rho`` outside ``[0, 1)``."""
        if not 0.0 <= self.rho < 1.0:
            raise ValueError(f"rho must lie in [0, 1); got {self.rho}")

    def generate(
        self,
        n_seconds: int,
        n_eggs: int,
        *,
        seed: int = RNG_SEED,
    ) -> npt.NDArray[np.float32]:
        """Draw ``(n_seconds, n_eggs)`` equicorrelated Gaussian trial sums."""
        _validate_shape(n_seconds, n_eggs)
        rng = np.random.default_rng(seed)
        common = rng.standard_normal((n_seconds, 1))
        idiosyncratic = rng.standard_normal((n_seconds, n_eggs))
        z = math.sqrt(self.rho) * common + math.sqrt(1.0 - self.rho) * idiosyncratic
        sums = TRIAL_THEORETICAL_MEAN + _TRIAL_THEORETICAL_STD * z
        return sums.astype(np.float32, copy=False)


@dataclass(frozen=True)
class BurstInterEggCorrelationGenerator:
    """Generator (ii) delivered in one contiguous burst: arms U, L, M and S of the burst measurement.

    Bancel 2015's Test 3 reads minutes-long temporal structure in the pair correlations, which
    §6.8.7's injections, uniform in time, do not carry (``docs/preregistration_design_notes.md``
    2026-10-30). Here the window's mean correlation is ``rho`` exactly, delivered as ``rho / f`` in
    one run of ``burst_seconds`` seconds, ``f = burst_seconds / n_seconds``, and 0 elsewhere. The
    run starts uniformly over the whole-second positions that fit it.

    The draws are generator (ii)'s, in its order, and the placement comes after them. So with
    ``burst_seconds == n_seconds`` this is :class:`InterEggCorrelationGenerator` bit for bit, and
    the shorter arms share its draws at a seed, which pairs their differences from it.

    Parameters
    ----------
    rho
        The window's mean pairwise correlation, in ``[0, 1)``.
    burst_seconds
        The run's length in seconds, at least 1.
    """

    rho: float
    burst_seconds: int

    def __post_init__(self) -> None:
        """Reject a mean correlation outside ``[0, 1)`` or a burst shorter than a second."""
        if not 0.0 <= self.rho < 1.0:
            raise ValueError(f"rho must lie in [0, 1); got {self.rho}")
        if self.burst_seconds < 1:
            raise ValueError(f"burst_seconds must be at least 1; got {self.burst_seconds}")

    def _draws(
        self, n_seconds: int, n_eggs: int, seed: int
    ) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64], float, int]:
        _validate_shape(n_seconds, n_eggs)
        if self.burst_seconds > n_seconds:
            raise ValueError(f"a {self.burst_seconds}-s burst does not fit {n_seconds} s")
        amplitude = self.rho * n_seconds / self.burst_seconds
        if amplitude >= 1.0:
            raise ValueError(f"the burst's correlation {amplitude} must lie below 1")
        rng = np.random.default_rng(seed)
        common = rng.standard_normal((n_seconds, 1))
        idiosyncratic = rng.standard_normal((n_seconds, n_eggs))
        start = int(rng.integers(0, n_seconds - self.burst_seconds + 1))
        return common, idiosyncratic, amplitude, start

    def rho_path(
        self, n_seconds: int, n_eggs: int, *, seed: int = RNG_SEED
    ) -> npt.NDArray[np.float64]:
        """Return the ``(n_seconds,)`` correlation each second of this draw carries."""
        _, _, amplitude, start = self._draws(n_seconds, n_eggs, seed)
        path = np.zeros(n_seconds, dtype=np.float64)
        path[start : start + self.burst_seconds] = amplitude
        return path

    def generate(
        self,
        n_seconds: int,
        n_eggs: int,
        *,
        seed: int = RNG_SEED,
    ) -> npt.NDArray[np.float32]:
        """Draw ``(n_seconds, n_eggs)`` trial sums, equicorrelated within the burst."""
        common, idiosyncratic, amplitude, start = self._draws(n_seconds, n_eggs, seed)
        shared = np.zeros((n_seconds, 1), dtype=np.float64)
        own = np.ones((n_seconds, 1), dtype=np.float64)
        shared[start : start + self.burst_seconds] = math.sqrt(amplitude)
        own[start : start + self.burst_seconds] = math.sqrt(1.0 - amplitude)
        z = shared * common + own * idiosyncratic
        sums = TRIAL_THEORETICAL_MEAN + _TRIAL_THEORETICAL_STD * z
        return sums.astype(np.float32, copy=False)


@dataclass(frozen=True)
class FluctuatingInterEggCorrelationGenerator:
    """A zero-mean AR(1) fluctuation of the correlation about ``rho``: the burst measurement's arm F.

    ρ(t) = ρ + η(t), with η a stationary AR(1) of lag-1 correlation ``phi`` and SD ``sigma``,
    stationary from the window's first second. The lag-1 statistic of the pair correlations is then
    ρ² + φσ², which reproduces Test 3's 2.1×10⁻⁵ at
    :data:`~gcpsig.controls.runners.power_sweep.FLUCTUATION_SIGMA` and
    :data:`~gcpsig.controls.runners.power_sweep.FLUCTUATION_PHI`, the φ that costs least event-Z
    variance, within Table 1's spread up to 57 active eggs (``docs/preregistration_design_notes.md``
    2026-10-30). It leaves Z₀ unchanged in expectation where the clip below does not bind. The clip
    raises the mean by σ[φ(d) − d·Φ̄(d)], with d = (ρ + 1/(N − 1))/σ: 6×10⁻¹⁰ at the measurement's
    30 eggs and ρ_w (d = 4.9), but 4 % of ρ_w at 57 eggs and 13 % at 65, each at its own ρ_w, and
    about ρ and 2.5ρ at the grid's floor ξ₀/3 there. Nothing refuses those geometries; the
    measurement runs at 30 (the ``controls/`` round, chunk 1, lens 8, L1).

    η is negative half the time, and a one-factor loading needs ρ(t) ≥ 0, so each second reads

        z = √(1 − ρ(t))·(e − ē·1) + √(1 + (N − 1)ρ(t))·ē·1

    with ``e`` independent standard normals and ``ē`` their mean, which is exact for any ρ(t) in
    [−1/(N − 1), 1]. ρ(t) is clipped to that range; :meth:`clipped_seconds` counts what was.

    Parameters
    ----------
    rho
        The mean pairwise correlation, in ``[0, 1)``.
    sigma
        η's SD, positive.
    phi
        η's lag-1 correlation, in ``(-1, 1)``.
    """

    rho: float
    sigma: float
    phi: float

    def __post_init__(self) -> None:
        """Reject a mean, SD or lag-1 correlation outside their ranges."""
        if not 0.0 <= self.rho < 1.0:
            raise ValueError(f"rho must lie in [0, 1); got {self.rho}")
        if not (math.isfinite(self.sigma) and self.sigma > 0.0):
            raise ValueError(f"sigma must be positive and finite; got {self.sigma}")
        if not -1.0 < self.phi < 1.0:
            raise ValueError(f"phi must lie in (-1, 1); got {self.phi}")

    def _unclipped(self, n_seconds: int, rng: np.random.Generator) -> npt.NDArray[np.float64]:
        innovations = rng.standard_normal(n_seconds)
        scale = math.sqrt(1.0 - self.phi * self.phi)
        rest, _ = lfilter(
            [scale], [1.0, -self.phi], innovations[1:], zi=[self.phi * innovations[0]]
        )
        eta = np.concatenate([innovations[:1], rest])
        return self.rho + self.sigma * eta

    def _bounds(self, n_eggs: int) -> tuple[float, float]:
        if n_eggs < 2:
            raise ValueError(f"a correlation needs two eggs; got {n_eggs}")
        return -1.0 / (n_eggs - 1), 1.0

    def rho_path(
        self, n_seconds: int, n_eggs: int, *, seed: int = RNG_SEED
    ) -> npt.NDArray[np.float64]:
        """Return the ``(n_seconds,)`` correlation each second of this draw carries, clipped."""
        _validate_shape(n_seconds, n_eggs)
        bounds = self._bounds(n_eggs)
        return np.clip(self._unclipped(n_seconds, np.random.default_rng(seed)), *bounds)

    def clipped_seconds(self, n_seconds: int, n_eggs: int, *, seed: int = RNG_SEED) -> int:
        """Return how many seconds of this draw were clipped to the valid range."""
        _validate_shape(n_seconds, n_eggs)
        lower, upper = self._bounds(n_eggs)
        path = self._unclipped(n_seconds, np.random.default_rng(seed))
        return int(((path < lower) | (path > upper)).sum())

    def generate(
        self,
        n_seconds: int,
        n_eggs: int,
        *,
        seed: int = RNG_SEED,
    ) -> npt.NDArray[np.float32]:
        """Draw ``(n_seconds, n_eggs)`` trial sums whose correlation moves second by second."""
        _validate_shape(n_seconds, n_eggs)
        bounds = self._bounds(n_eggs)
        rng = np.random.default_rng(seed)
        path = np.clip(self._unclipped(n_seconds, rng), *bounds)[:, None]
        e = rng.standard_normal((n_seconds, n_eggs))
        mean = e.mean(axis=1, keepdims=True)
        z = np.sqrt(1.0 - path) * (e - mean) + np.sqrt(1.0 + (n_eggs - 1) * path) * mean
        sums = TRIAL_THEORETICAL_MEAN + _TRIAL_THEORETICAL_STD * z
        return np.asarray(sums, dtype=np.float32)


@dataclass(frozen=True)
class SharedCoinInterEggGenerator:
    """Generator (ii) in integer form: equicorrelated eggs with exact Binomial(200, ½) marginals.

    The binomial null counts 200 fair coin flips per egg per second. Here, each second, every coin
    position is shared by all eggs with probability ``rho`` and flipped separately by each egg
    otherwise. Each egg's count is then exactly Binomial(200, ½) — every flip is still a fair coin,
    independent across positions — and every pair of eggs correlates at exactly ``rho``: the shared
    positions contribute a covariance of ``200·rho/4 = 50·rho`` against a variance of 50. At
    ``rho = 0`` it is the binomial null itself. Like :class:`InterEggCorrelationGenerator`, it has
    no temporal correlation.

    Why it exists: :class:`InterEggCorrelationGenerator` matches the null's mean and variance but
    draws continuous Gaussian values, and the Phase-4 scan tells those from the null's integer
    counts with no correlation at all (``docs/phase4_diagnostics.md`` 2026-09-27). §9's Test A and
    Phase 5 do not (``docs/phase6_diagnostics.md`` 2026-09-28). This form differs from the null only
    in the correlation; it is §6.8.5's scan-recall plant (the project lead's choice, 2026-09-28).

    Sampling: per second, ``m ~ Binomial(200, rho)`` shared positions, their sum
    ``C ~ Binomial(m, ½)`` common to every egg, and each egg's own ``Binomial(200 − m, ½)``. That is
    the same distribution as flipping every coin, at a cost independent of the 200 flips.

    Parameters
    ----------
    rho
        Pairwise correlation between every egg pair, in ``[0, 1)``.
    """

    rho: float

    def __post_init__(self) -> None:
        """Reject ``rho`` outside ``[0, 1)``."""
        if not 0.0 <= self.rho < 1.0:
            raise ValueError(f"rho must lie in [0, 1); got {self.rho}")

    def generate(
        self,
        n_seconds: int,
        n_eggs: int,
        *,
        seed: int = RNG_SEED,
    ) -> npt.NDArray[np.float32]:
        """Draw ``(n_seconds, n_eggs)`` integer trial sums with pairwise correlation ``rho``."""
        _validate_shape(n_seconds, n_eggs)
        rng = np.random.default_rng(seed)
        shared = rng.binomial(TRIAL_SIZE, self.rho, size=n_seconds)
        common = rng.binomial(shared, 0.5)
        own = rng.binomial((TRIAL_SIZE - shared)[:, None], 0.5, size=(n_seconds, n_eggs))
        return (common[:, None] + own).astype(np.float32)


@dataclass(frozen=True)
class VarianceInflationGenerator:
    """Independent eggs with inflated per-egg variance, zero inter-egg correlation.

    Substrate of the **synthetic-injection** generator (iii) in §6.8 — the
    *non-relational* counterpart to ``InterEggCorrelationGenerator``. Every
    egg's variance is scaled by the same factor, but the eggs are mutually
    independent, so the network variance rises with **no inter-egg
    structure**. This is the effect Phase 5 must read as **null** (Outcome 6
    territory: aggregate deviation without coordination); the (ii)-vs-(iii)
    separation is the Outcome-1-vs-6 discrimination §6.8 requires Phase 5 to
    demonstrate.

    Parameters
    ----------
    variance_scale
        Multiplicative factor on the per-egg trial-sum variance, ``> 0``.
        ``variance_scale = 1`` reduces to the independent null (variance 50);
        ``variance_scale > 1`` inflates each egg's variance to
        ``50 · variance_scale`` while leaving the mean at 100 and every
        inter-egg correlation at 0.

    Notes
    -----
    Construction
    ------------
    For independent ``ε_i(t) ~ N(0, 1)``:

        z_i(t) = √(variance_scale) · ε_i(t)
        X_i(t) = 100 + √50 · z_i(t)

    so ``Var(X_i) = 50 · variance_scale`` and ``Corr(X_i, X_j) = 0`` for
    ``i ≠ j``. "Individual-egg" (§6.8 (iii)) is realised as full
    independence across eggs: the variance lift sits on the diagonal of the
    inter-egg covariance and contributes nothing off-diagonal. Gaussian
    construction and the no-clip / ``float32`` conventions match the other
    moment-targeted generators.
    """

    variance_scale: float

    def __post_init__(self) -> None:
        """Reject a non-positive or infinite ``variance_scale`` (∞ was accepted until 2026-10-30)."""
        if not (math.isfinite(self.variance_scale) and self.variance_scale > 0.0):
            raise ValueError(f"variance_scale must be positive; got {self.variance_scale}")

    def generate(
        self,
        n_seconds: int,
        n_eggs: int,
        *,
        seed: int = RNG_SEED,
    ) -> npt.NDArray[np.float32]:
        """Draw ``(n_seconds, n_eggs)`` independent variance-inflated trial sums."""
        _validate_shape(n_seconds, n_eggs)
        rng = np.random.default_rng(seed)
        z = math.sqrt(self.variance_scale) * rng.standard_normal((n_seconds, n_eggs))
        sums = TRIAL_THEORETICAL_MEAN + _TRIAL_THEORETICAL_STD * z
        return sums.astype(np.float32, copy=False)


@dataclass(frozen=True)
class SharedVolatilityGenerator:
    """Nonlinear shared-volatility coupling: zero linear correlation, co-moving variances.

    Substrate of the **synthetic-injection** generator (iv) in §6.8 — a
    common time-varying volatility σ(t) shared across all eggs driving
    independent innovations. Linear inter-egg correlation is **zero**
    (Cov(z_i, z_j) = 0), but the eggs' instantaneous variances co-move
    (Cov(z_i², z_j²) > 0). This is the purely nonlinear coupling §6.7's
    exploratory level decomposition must surface as **level-1-null /
    level-2-present**, and the (iv) generator §6.8 uses to calibrate that
    decomposition.

    Parameters
    ----------
    sigma_log_sd
        Standard deviation ω of the log-volatility, ``≥ 0``. ``ω = 0``
        reduces to the independent null (σ ≡ 1, variance 50); ``ω > 0``
        makes the shared variance fluctuate, with ``Var(σ²) = exp(ω²) − 1``
        controlling the strength of the nonlinear (squared-correlation)
        coupling.

    Notes
    -----
    Construction
    ------------
    The common log-normal volatility is centred so the marginal variance
    stays at the null value. For each second ``t``, with
    ``η(t) ~ N(0, ω²)`` shared across eggs and independent
    ``ε_i(t) ~ N(0, 1)``:

        σ(t)² = exp(η(t) − ω²/2)          (so E[σ²] = 1)
        z_i(t) = σ(t) · ε_i(t)
        X_i(t) = 100 + √50 · z_i(t)

    Then ``Var(z_i) = E[σ²] = 1`` (so ``Var(X_i) = 50``, mean 100),
    ``Cov(z_i, z_j) = E[σ²]·E[ε_i]·E[ε_j] = 0`` for ``i ≠ j`` (zero linear
    correlation), and ``Cov(z_i², z_j²) = E[σ⁴] − 1 = Var(σ²) =
    exp(ω²) − 1 > 0`` (co-moving variances). This is the canonical
    stochastic-volatility separation of linear from nonlinear dependence;
    a per-second i.i.d. σ(t) suffices because Phase 5's contemporaneous
    pairwise kernel needs only that the volatility be *shared across eggs at
    each second*, not temporally persistent. Gaussian / no-clip / ``float32``
    conventions as above.
    """

    sigma_log_sd: float

    def __post_init__(self) -> None:
        """Reject a negative or infinite ``sigma_log_sd`` (∞ was accepted until 2026-10-30)."""
        if not (math.isfinite(self.sigma_log_sd) and self.sigma_log_sd >= 0.0):
            raise ValueError(f"sigma_log_sd must be non-negative; got {self.sigma_log_sd}")

    def generate(
        self,
        n_seconds: int,
        n_eggs: int,
        *,
        seed: int = RNG_SEED,
    ) -> npt.NDArray[np.float32]:
        """Draw ``(n_seconds, n_eggs)`` shared-volatility trial sums."""
        _validate_shape(n_seconds, n_eggs)
        rng = np.random.default_rng(seed)
        omega = self.sigma_log_sd
        # Innovations are drawn FIRST, and the `if omega > 0.0` guard around the eta draw is
        # gone. Both halves of that are load-bearing, and they pull in opposite directions
        # unless the order changes (review finding F14, 2026-08-25):
        #
        # * `rng.normal(scale=0.0)` returns zeros but still ADVANCES the stream. Guarding it
        #   made omega = 0 consume a different stream position from every omega > 0 arm at
        #   the same seed — measured 27.4 trial-sum units between omega = 0 and
        #   omega = 1e-12, which are mathematically indistinguishable. Common random numbers
        #   were lost precisely at the null reference point.
        # * Simply deleting the guard, as the review proposed, breaks the *other* property:
        #   at omega = 0 this construction reduces to sigma ≡ 1, i.e. exactly what
        #   `VarianceInflationGenerator(variance_scale=1.0)` emits, and
        #   `test_zero_dispersion_is_exactly_the_independent_null` pins that the two land on
        #   the same array. An unguarded eta draw burns a block of entropy first, so they no
        #   longer do.
        #
        # Drawing the innovations from stream position 0 satisfies both: they are identical
        # across every omega, and omega = 0 still coincides with the independent null.
        # Measured: null-alignment True and CRN gap 0.0 under this order, against
        # True/27.4 for the guard and False/0.0 for deleting it.
        innovations = rng.standard_normal((n_seconds, n_eggs))
        eta = rng.normal(0.0, omega, size=(n_seconds, 1))
        sigma = np.exp(0.5 * (eta - 0.5 * omega * omega))  # σ(t), shared across eggs
        z = sigma * innovations
        sums = TRIAL_THEORETICAL_MEAN + _TRIAL_THEORETICAL_STD * z
        return sums.astype(np.float32, copy=False)


def _balanced_sign_vector(n_eggs: int) -> npt.NDArray[np.float64]:
    """Return a length-``n_eggs`` ``±1`` (and one ``0`` if odd) vector summing to 0.

    The first ``n_eggs // 2`` entries are ``+1`` and the last ``n_eggs // 2``
    are ``−1``; an odd egg count leaves the single middle entry ``0`` so the
    sum is **exactly** zero for any ``n_eggs ≥ 1``. This is the sign pattern
    ``sᵢ`` of generator (v): ``Σ sᵢ = 0`` is what makes the common factor
    cancel in the network aggregate (the Outcome-8 aggregate-invisibility).
    """
    signs = np.zeros(n_eggs, dtype=np.float64)
    half = n_eggs // 2
    signs[:half] = 1.0
    signs[n_eggs - half :] = -1.0
    return signs


@dataclass(frozen=True)
class SignBalancedInterEggGenerator:
    """Sign-balanced inter-egg correlation: rank-1 pairwise structure, aggregate-null.

    Substrate of the **synthetic-injection** generator (v) in §6.8 (added by
    amendment 2026-06-24) — the **Outcome-8 positive-detection control**. It is
    :class:`InterEggCorrelationGenerator` (generator (ii)) with the single
    change that the common-factor loadings are **sign-balanced**: half the eggs
    load ``+√ρ``, half ``−√ρ`` (an odd egg count carries one zero-loading egg),
    so ``Σ lᵢ = 0``. The common factor therefore **cancels in the network sum**
    — the scalar aggregate is null (Test A blind) — while the pairwise
    covariance keeps a rank-1 structure (some pairs ``+ρ``, others ``−ρ``) whose
    spectral radius ``λ_max = 1 + ρ(N−1)`` at even N (``1 + ρ(N−2)`` at odd N, the
    zero-loading egg carrying none) Phase 5's spectral summaries detect.

    This is the discriminating content of Outcome 8 ("structured correlation
    invisible to the aggregate", `docs/pre_registration.md` §7.4): generators
    (ii) and (v) have *identical* eigenvalue spectra at even N; they differ only in the
    off-diagonal mean (``+ρ`` for (ii), ``≈0`` for (v)) and in whether the
    dominant eigenvector aligns with the aggregation direction (so Test A — not
    Phase 5 — distinguishes Outcome 1 from Outcome 8; see §7.7).

    Parameters
    ----------
    rho
        Pairwise correlation **magnitude** ``|Corr(zᵢ, zⱼ)|`` between every
        cross-loading egg pair, in ``[0, 1)``. The sign pattern is fixed
        (balanced); ``rho`` sets the magnitude. ``rho = 0`` reduces to the
        independent null marginal.

    Notes
    -----
    Construction
    ------------
    With a balanced sign vector ``sᵢ ∈ {+1, −1, 0}`` (``Σ sᵢ = 0``), loadings
    ``lᵢ = sᵢ·√ρ``, a common factor ``g(t) ~ N(0, 1)`` shared across eggs and
    idiosyncratic ``εᵢ(t) ~ N(0, 1)`` independent across eggs:

        zᵢ(t) = lᵢ·g(t) + √(1 − lᵢ²)·εᵢ(t)
        Xᵢ(t) = 100 + √50 · zᵢ(t)

    The **per-egg** idiosyncratic scale ``√(1 − lᵢ²)`` (rather than generator
    (ii)'s global ``√(1 − ρ)``) keeps **every** egg's variance at exactly 1 —
    including a zero-loading egg (scale 1) — so all marginals match
    Binomial(200, 0.5)'s first two moments. Then ``Corr(zᵢ, zⱼ) = lᵢ lⱼ =
    sᵢ sⱼ ρ`` (``+ρ`` same-sign, ``−ρ`` opposite-sign), the off-diagonal mean is
    ``−ρ/(N−1) ≈ 0`` (``−ρ/N`` at odd N), and the network aggregate
    ``Σᵢ zᵢ = (Σᵢ lᵢ)·g + Σᵢ √(1 − lᵢ²)·εᵢ`` has **no factor term** (``Σ lᵢ =
    0``): its variance is ``≈ (1 − ρ)·`` the null, slightly *deficient*. The
    Gaussian / no-clip / ``float32`` conventions match the other moment-targeted
    generators.

    References
    ----------
    - ``docs/pre_registration.md`` §6.8 item 3 (generator (v)), §7.4 (Outcome 8),
      §7.7 (the Test-A-pole discrimination).
    - ``docs/amendments.md`` 2026-06-24 (the generator-(v) amendment).
    """

    rho: float

    def __post_init__(self) -> None:
        """Reject ``rho`` outside ``[0, 1)``."""
        if not 0.0 <= self.rho < 1.0:
            raise ValueError(f"rho must lie in [0, 1); got {self.rho}")

    def generate(
        self,
        n_seconds: int,
        n_eggs: int,
        *,
        seed: int = RNG_SEED,
    ) -> npt.NDArray[np.float32]:
        """Draw ``(n_seconds, n_eggs)`` sign-balanced inter-egg-correlated trial sums."""
        _validate_shape(n_seconds, n_eggs)
        rng = np.random.default_rng(seed)
        loadings = _balanced_sign_vector(n_eggs) * math.sqrt(self.rho)
        idiosyncratic_scale = np.sqrt(1.0 - loadings * loadings)
        common = rng.standard_normal((n_seconds, 1))
        idiosyncratic = rng.standard_normal((n_seconds, n_eggs))
        z = loadings[None, :] * common + idiosyncratic_scale[None, :] * idiosyncratic
        sums = TRIAL_THEORETICAL_MEAN + _TRIAL_THEORETICAL_STD * z
        return sums.astype(np.float32, copy=False)


# ---------------------------------------------------------------------------
# Pseudo-archive emitter
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EmittedYear:
    """Per-year summary of a pseudo-archive emission."""

    year: int
    parquet_path: Path
    metadata_path: Path
    days_processed: int
    total_seconds: int
    total_egg_seconds: int
    out_of_bound_trials: int
    active_eggs: tuple[int, ...]


@dataclass(frozen=True)
class EmittedArchive:
    """Aggregated summary returned by ``PseudoArchiveEmitter.emit``."""

    out_dir: Path
    years: tuple[EmittedYear, ...]
    days_processed: int
    total_seconds: int
    total_egg_seconds: int
    out_of_bound_trials: int


@dataclass(frozen=True, eq=False)
class SecondOverlay:
    """A second generator whose trial sums replace the base generator's at chosen seconds.

    ``seconds`` maps a UTC date to a ``(SECONDS_PER_DAY,)`` boolean mask of the seconds the overlay
    takes over, for every egg at once. On a marked day the overlay draws a whole day from its own
    seed — child ``i`` of that day's seed sequence, for the ``i``-th overlay passed to
    :meth:`PseudoArchiveEmitter.emit` — so the base draws are untouched: an archive emitted with
    overlays equals the one emitted without them at every unmarked second, and a day's overlay draw
    does not depend on which other days are marked. The emitter's ``offline`` mask still applies to
    overlaid seconds.

    Built for §6.8.5's scan-recall replicate: generator-(ii) plants at both placements on a null
    archive (amendment 2026-09-26). A generator that draws each second independently, as
    :class:`InterEggCorrelationGenerator` does, keeps its per-second structure exactly when
    spliced; one with temporal structure is cut at each boundary.

    Like :class:`PseudoArchiveEmitter`, it compares and hashes by identity (``eq=False``): its
    masks are arrays.
    """

    generator: TrialSumGenerator
    seconds: Mapping[date, npt.NDArray[np.bool_]]

    def __post_init__(self) -> None:
        """Reject a mask that is not one boolean per second of a day."""
        for day, mask in self.seconds.items():
            if mask.shape != (SECONDS_PER_DAY,) or mask.dtype != np.bool_:
                raise ValueError(
                    f"overlay mask for {day} must be bool of shape ({SECONDS_PER_DAY},); "
                    f"got {mask.dtype} {mask.shape}"
                )


def _overlay_seed(day_seed_seq: np.random.SeedSequence, index: int) -> int:
    child = np.random.SeedSequence(day_seed_seq.entropy, spawn_key=(*day_seed_seq.spawn_key, index))
    return int(child.generate_state(1, dtype=np.uint64)[0])


@dataclass(frozen=True, eq=False)
class PseudoArchiveEmitter:
    """Write a generator's output as parquet matching ``clean.py``'s schema.

    The output is byte-compatible with ``data/processed/{YYYY}.parquet``:
    same ``PARQUET_SCHEMA``, same per-year layout, same sidecar JSON
    keys. Downstream consumers (``evaluate_event``, Phase 3+) cannot
    tell synthetic from real data by file shape — only by content.

    Parameters
    ----------
    out_dir
        Destination directory. Created if missing. One ``{YYYY}.parquet``
        and one ``{YYYY}.metadata.json`` is written per emitted year.
    egg_ids
        Synthetic egg identifiers, ascending. Duplicates and non-positive
        values are rejected at construction time.

    Notes
    -----
    No rotten-egg masking and no null trials are introduced — the
    pseudo-archive represents an *idealised* clean record. The
    ``rotten`` column is therefore always ``False``; ``out_of_bound`` is
    computed from the synthetic ``trial_sum`` using the same thresholds
    as ``clean.py`` (``≥ 145`` or ``≤ 55``), so a tail draw from
    ``BinomialNullGenerator`` that happens to land at 146 will be
    flagged exactly as a real one would. A trial sum that is NaN or
    outside 0–200 raises ``ValueError``: §4.2 nulls and counts the second,
    the sidecar's ``null_trials`` is 0, and this record does neither. A
    non-whole sum inside the range is written. *(This said a NaN
    "surfaces via the schema cast" until 2026-10-30; ``trial_sum`` is a
    float column, so it was written: the ``controls/`` round, chunk 1,
    lens 1, K7.)*

    ``offline``, when given, is a ``(SECONDS_PER_DAY, n_eggs)`` mask of the seconds of each day at
    which each egg does not report. Its rows are omitted every day, so the window builder sees that
    egg inactive there; a real outage is instead a NaN row in the cleaned archive, counted in
    ``null_trials`` *(this said the rows are omitted "as a real outage omits them" until
    2026-10-30: lens 2, C8)*. It makes the network's composition vary by
    time of day, which §6.8.5 (c) measures on a synthetic null (amendment 2026-09-26). Because that
    field is an array, the class compares and hashes by identity (``eq=False``), as
    ``anomaly/variance_norm.py`` documents: a generated ``__eq__`` would raise on the array's
    ambiguous truth, and a frozen class's generated ``__hash__`` would raise too.
    """

    out_dir: Path
    egg_ids: tuple[int, ...] = (1, 2, 3, 4, 5)
    offline: npt.NDArray[np.bool_] | None = None

    def __post_init__(self) -> None:
        """Validate ``egg_ids`` (integers, non-empty, positive, unique, ascending) and ``offline``.

        An integer ``offline`` mask or a fractional egg id passed every check here until 2026-10-30
        and wrote a corrupt archive: ``~`` of an int8 mask is −1/−2, read as row *indices*, and
        ``egg_id`` is an int32 column (the ``controls/`` round, chunk 1, lens 3, I2).
        """
        if not self.egg_ids:
            raise ValueError("egg_ids must contain at least one egg")
        if (
            not all(
                isinstance(e, (int, np.integer)) and not isinstance(e, (bool, np.bool_))
                for e in self.egg_ids
            )
            or max(self.egg_ids) > np.iinfo(np.int32).max
        ):
            raise ValueError(f"egg_ids must be int32 integers; got {self.egg_ids}")
        if any(e <= 0 for e in self.egg_ids):
            raise ValueError(f"egg_ids must be positive; got {self.egg_ids}")
        if len(set(self.egg_ids)) != len(self.egg_ids):
            raise ValueError(f"egg_ids must be unique; got {self.egg_ids}")
        if list(self.egg_ids) != sorted(self.egg_ids):
            raise ValueError(f"egg_ids must be ascending; got {self.egg_ids}")
        if self.offline is not None:
            if self.offline.dtype != np.bool_:
                raise ValueError(f"offline must be a bool mask; got {self.offline.dtype}")
            if self.offline.shape != (SECONDS_PER_DAY, len(self.egg_ids)):
                raise ValueError(
                    f"offline must have shape ({SECONDS_PER_DAY}, {len(self.egg_ids)}); "
                    f"got {self.offline.shape}"
                )
            if self.offline.all(axis=1).any():
                raise ValueError("offline leaves a second with no egg reporting")

    def emit(
        self,
        start_date: date,
        end_date: date,
        generator: TrialSumGenerator,
        *,
        seed: int = RNG_SEED,
        overlays: Sequence[SecondOverlay] = (),
    ) -> EmittedArchive:
        """Emit one parquet per year covering ``[start_date, end_date]``.

        Parameters
        ----------
        start_date, end_date
            Inclusive UTC date range (one row per second per egg over
            ``SECONDS_PER_DAY * n_days`` seconds, but for the ``offline``
            cells, which are omitted).
        generator
            Any ``TrialSumGenerator``. Called once per day with a
            distinct child seed derived from ``seed`` via
            ``numpy.random.SeedSequence`` to keep the archive
            reproducible end-to-end.
        seed
            Parent seed for the SeedSequence. Defaults to
            ``gcpsig.config.RNG_SEED``.
        overlays
            Seconds at which other generators' trial sums replace ``generator``'s
            (:class:`SecondOverlay`). Every marked day must lie in the range, and no second may be
            marked by two overlays.

        Returns
        -------
        EmittedArchive
            Per-year summaries plus aggregate counters.

        Raises
        ------
        ValueError
            If ``end_date`` precedes ``start_date``; if an overlay marks a day outside the range —
            a plant that would silently not be emitted; or if two overlays mark the same second.
        """
        if end_date < start_date:
            raise ValueError(f"end_date {end_date} precedes start_date {start_date}")
        for i, overlay in enumerate(overlays):
            outside = sorted(d for d in overlay.seconds if not start_date <= d <= end_date)
            if outside:
                raise ValueError(
                    f"overlay {i} marks {len(outside)} day(s) outside [{start_date}, {end_date}], "
                    f"first {outside[0]}"
                )
            for later in overlays[i + 1 :]:
                for day, mask in overlay.seconds.items():
                    if day in later.seconds and (mask & later.seconds[day]).any():
                        raise ValueError(f"two overlays mark the same second on {day}")
        out_path = Path(self.out_dir)
        out_path.mkdir(parents=True, exist_ok=True)

        all_days = _date_range_inclusive(start_date, end_date)
        seed_seq = np.random.SeedSequence(seed)
        day_seeds = seed_seq.spawn(len(all_days))

        years_summaries: list[EmittedYear] = []
        for year, year_days in _group_by_year(all_days, day_seeds):
            summary = self._emit_year(
                year=year,
                day_specs=year_days,
                out_dir=out_path,
                generator=generator,
                overlays=overlays,
            )
            years_summaries.append(summary)

        return EmittedArchive(
            out_dir=out_path,
            years=tuple(years_summaries),
            days_processed=sum(y.days_processed for y in years_summaries),
            total_seconds=sum(y.total_seconds for y in years_summaries),
            total_egg_seconds=sum(y.total_egg_seconds for y in years_summaries),
            out_of_bound_trials=sum(y.out_of_bound_trials for y in years_summaries),
        )

    def _emit_year(
        self,
        *,
        year: int,
        day_specs: list[tuple[date, np.random.SeedSequence]],
        out_dir: Path,
        generator: TrialSumGenerator,
        overlays: Sequence[SecondOverlay] = (),
    ) -> EmittedYear:
        """Emit one ``{YYYY}.parquet`` with the day_specs in calendar order."""
        parquet_path = out_dir / f"{year}.parquet"
        metadata_path = out_dir / f"{year}.metadata.json"
        # Same commit-by-rename as `acquisition.clean._process_year`, and for the same reason:
        # `finally: writer.close()` finalises the footer, so a failure mid-year left a valid,
        # readable, silently truncated year file (review finding F12, 2026-08-25). It matters
        # here too — a truncated pseudo-archive is a *control* that quietly covers fewer days
        # than the calibration it gates believes it does.
        partial_path = out_dir / f"{year}.parquet.partial"

        days_processed = 0
        total_seconds = 0
        total_egg_seconds = 0
        out_of_bound_trials = 0

        writer: pq.ParquetWriter | None = None
        unsynchronised_egg_seconds = 0
        unsynchronised = np.isin(np.asarray(self.egg_ids), sorted(UNSYNCHRONISED_EGGS))
        try:
            for day, day_seed_seq in day_specs:
                day_seed_int = int(day_seed_seq.generate_state(1, dtype=np.uint64)[0])
                trial_sums = generator.generate(
                    n_seconds=SECONDS_PER_DAY,
                    n_eggs=len(self.egg_ids),
                    seed=day_seed_int,
                )
                if trial_sums.shape != (SECONDS_PER_DAY, len(self.egg_ids)):
                    raise ValueError(
                        f"generator produced shape {trial_sums.shape}; "
                        f"expected ({SECONDS_PER_DAY}, {len(self.egg_ids)})"
                    )
                for index, overlay in enumerate(overlays):
                    marked = overlay.seconds.get(day)
                    if marked is None or not marked.any():
                        continue
                    planted = overlay.generator.generate(
                        n_seconds=SECONDS_PER_DAY,
                        n_eggs=len(self.egg_ids),
                        seed=_overlay_seed(day_seed_seq, index),
                    )
                    # The base generator's shape check, for the plant too: a plant of shape
                    # (n, 1) broadcast to every egg, a perfectly correlated injection (lens 3, I3).
                    if planted.shape != (SECONDS_PER_DAY, len(self.egg_ids)):
                        raise ValueError(
                            f"overlay {index} produced shape {planted.shape}; "
                            f"expected ({SECONDS_PER_DAY}, {len(self.egg_ids)})"
                        )
                    trial_sums = np.where(marked[:, None], planted, trial_sums).astype(
                        np.float32, copy=False
                    )
                # §4.2 nulls and counts a trial sum outside 0-200, and this record writes
                # `out_of_support: []` and `null_trials: 0`, so it refuses one, or a NaN, rather
                # than recording counts it never took. This module's Gaussian generators draw
                # unclipped sums; a non-whole sum inside the range is not §4.2's and is
                # written, as the overlay tests' plants are (the `controls/` round, chunk 1,
                # lens 1, K7).
                # Read over the cells the record writes: an offline cell is omitted, so its draw
                # is never recorded (lens 3, I6; this read the whole array until 2026-10-30).
                in_support = (trial_sums >= 0) & (trial_sums <= TRIAL_SIZE)
                if self.offline is not None:
                    in_support |= self.offline
                if not in_support.all():
                    raise ValueError(
                        f"{day}: {int((~in_support).sum())} trial sums are NaN or outside "
                        f"0-{TRIAL_SIZE}; the pseudo-archive records none (§4.2)"
                    )
                table, oob_count = _build_synthetic_day_table(
                    day=day,
                    egg_ids=self.egg_ids,
                    trial_sums=trial_sums,
                    present=None if self.offline is None else ~self.offline,
                )
                if writer is None:
                    writer = pq.ParquetWriter(partial_path, PARQUET_SCHEMA)
                writer.write_table(table)
                days_processed += 1
                total_seconds += SECONDS_PER_DAY
                total_egg_seconds += table.num_rows
                out_of_bound_trials += oob_count
                unsynchronised_egg_seconds += (
                    SECONDS_PER_DAY * int(unsynchronised.sum())
                    if self.offline is None
                    else int((~self.offline[:, unsynchronised]).sum())
                )
        except BaseException:
            if writer is not None:
                writer.close()
            partial_path.unlink(missing_ok=True)
            raise
        else:
            if writer is not None:
                writer.close()
        if writer is not None:
            partial_path.replace(parquet_path)

        metadata = {
            "year": year,
            "days_processed": days_processed,
            "days_removed": 0,
            "days_short": 0,
            "total_seconds": total_seconds,
            "total_egg_seconds": total_egg_seconds,
            "null_trials": 0,
            "out_of_bound_trials": out_of_bound_trials,
            # §4.1's second count (amendment 2026-12-08, second entry): no trial is removed by an
            # error list here (`rotten_egg_spec` is `None` below), so the archive retains every
            # out-of-bound trial the stream holds and the two counts are one.
            "out_of_bound_retained_trials": out_of_bound_trials,
            # Every trial sum was checked to be in 0-200 above, and the emitter writes no
            # leap second (§4.2 / §4.1 as amended 2026-10-08, sixth entry). *(This said "the
            # generator draws Binomial(200, ½)" until 2026-10-30, untrue of five generators: K7.)*
            "out_of_support": [],
            "leap_seconds_dropped": 0,
            "rotten_egg_seconds": 0,
            # `None` = the §4.2 rotten-egg exclusion did not run, which is correct and
            # deliberate here: the pseudo-archive is an idealised clean record and applies
            # no masking. Present because this sidecar must stay key-for-key with
            # `clean.YearSummary.to_metadata_dict` — a parity now ENFORCED by
            # `test_synthetic.py`, having previously been asserted only in a comment over a
            # hardcoded key set, which let the two diverge silently on 2026-09-08.
            "rotten_egg_spec": None,
            # Same, for the bad-day removal list (added to `YearSummary` 2026-09-09, review
            # finding S7). `None` is again the honest value: the pseudo-archive is generated,
            # not cleaned, so no day-removal rule ran over it. The parity test derived this
            # key from the dataclass and failed until it was added here — which is the
            # enforcement working as intended.
            "bad_days_spec": None,
            "unsynchronised_egg_seconds": unsynchronised_egg_seconds,
            "active_eggs": list(self.egg_ids),
        }
        metadata_path.write_text(json.dumps(metadata, indent=2) + "\n")

        return EmittedYear(
            year=year,
            parquet_path=parquet_path,
            metadata_path=metadata_path,
            days_processed=days_processed,
            total_seconds=total_seconds,
            total_egg_seconds=total_egg_seconds,
            out_of_bound_trials=out_of_bound_trials,
            active_eggs=self.egg_ids,
        )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _date_range_inclusive(start: date, end: date) -> list[date]:
    """Return every UTC date in ``[start, end]`` inclusive, in ascending order."""
    n = (end - start).days + 1
    return [start + timedelta(days=i) for i in range(n)]


def _group_by_year(
    days: list[date],
    day_seeds: list[np.random.SeedSequence],
) -> list[tuple[int, list[tuple[date, np.random.SeedSequence]]]]:
    """Partition ``(day, seed)`` pairs by calendar year, preserving order."""
    groups: dict[int, list[tuple[date, np.random.SeedSequence]]] = {}
    for d, s in zip(days, day_seeds, strict=True):
        groups.setdefault(d.year, []).append((d, s))
    return [(year, groups[year]) for year in sorted(groups)]


def _build_synthetic_day_table(
    *,
    day: date,
    egg_ids: tuple[int, ...],
    trial_sums: npt.NDArray[np.float32],
    present: npt.NDArray[np.bool_] | None = None,
) -> tuple[pa.Table, int]:
    """Build one day's PyArrow table matching ``PARQUET_SCHEMA``.

    Mirrors ``clean.py::_build_day_table`` but for synthetic data: no
    rotten masking, no null trials. ``out_of_bound`` is computed from
    the same non-strict thresholds as ``clean.py``. Where ``present`` is given, only the
    ``(second, egg)`` cells it marks become rows, and only they count toward ``out_of_bound``.
    """
    n_seconds, n_eggs = trial_sums.shape
    if n_seconds != SECONDS_PER_DAY or n_eggs != len(egg_ids):
        raise ValueError(
            f"trial_sums shape {trial_sums.shape} does not match "
            f"(SECONDS_PER_DAY={SECONDS_PER_DAY}, n_eggs={len(egg_ids)})"
        )

    day_start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    start_unix = int(day_start.timestamp())
    timestamps_int = np.arange(start_unix, start_unix + n_seconds, dtype=np.int64)

    egg_arr = np.asarray(egg_ids, dtype=np.int32)
    ts_repeat = np.repeat(timestamps_int, n_eggs)
    egg_repeat = np.tile(egg_arr, n_seconds)
    sums_flat = np.ascontiguousarray(trial_sums).reshape(-1).astype(np.float32, copy=False)

    if present is not None:
        rows = np.ascontiguousarray(present).reshape(-1)
        ts_repeat, egg_repeat, sums_flat = ts_repeat[rows], egg_repeat[rows], sums_flat[rows]
    finite = ~np.isnan(sums_flat)
    oob = np.zeros_like(sums_flat, dtype=bool)
    oob[finite] = (sums_flat[finite] >= OUT_OF_BOUND_HIGH) | (sums_flat[finite] <= OUT_OF_BOUND_LOW)
    rotten = np.zeros_like(sums_flat, dtype=bool)

    df = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(ts_repeat, unit="s", utc=True),
            "egg_id": egg_repeat.astype(np.int32),
            "trial_sum": sums_flat,
            "out_of_bound": oob,
            "rotten": rotten,
        }
    )
    table = pa.Table.from_pandas(df, schema=PARQUET_SCHEMA, preserve_index=False)
    return table, int(oob.sum())
