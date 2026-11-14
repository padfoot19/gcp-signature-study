r"""Test B — level-decomposed MMD with max-statistic FWER.

Implements ``docs/pre_registration.md`` §6.2: the truncated
linear-kernel MMD² decomposes additively across signature levels,

.. math::

   \\mathrm{MMD}^2_{\\le L}(P, Q)
     = \\sum_{n=1}^{L} \\mathrm{MMD}^2_{(n)}(P, Q),

so each level's contribution can be tested individually. The
pre-registration calls for max-statistic permutation FWER across
levels (Bonferroni is the documented fallback per §10).

Pipeline:

1. For each window, take its §5.1 feature, the sub-path expected
   signature (amendment 2026-07-11), and split it into per-level
   blocks with level ``n`` weighted by ``c^n``
   (:func:`gcpsig.paths.features.phi_weight_levels`);
   :func:`run_test_b_on_features` is this entry.
2. Stack each level's per-window blocks into matrices ``E_n``
   (events) and ``B_n`` (baselines).
3. Compute the **observed** per-level MMD²_(n) via the unbiased
   linear-kernel estimator on ``(E_n, B_n)``.
4. Generate ``B`` shared permutation indices over the pooled
   ``Z = E ∪ B`` and recompute per-level MMD² for each
   permutation — the **same** index split is applied at every
   level so the per-level statistics share their null draw.
5. Per-level *unadjusted* p-value:
   ``(1 + #{T_perm[b, n] ≥ T_obs[n]}) / (B + 1)``.
6. Per-level *FWER-adjusted* p-value (standardised max-statistic):
   ``(1 + #{max_k Z_perm[b, k] ≥ Z_obs[n]}) / (B + 1)``, where ``Z = (T − μ_n) / σ_n`` with
   ``μ_n`` and ``σ_n`` the mean and SD of level n's B permuted values. This is Westfall and
   Young's single-step maxT on standardised statistics (amendment 2026-11-13). On the raw
   c-weighted statistics, level n carries c^{2n}, so c decided which level the maximum followed:
   at the §9 geometry level 5 owned 95% of the null maximum at every c ≥ 1, and raw maxT read
   Test B clean in 7 of 20 clean-Test-A replicates on generator (ii) at c = 1.5. Standardised,
   the worst case over the generators and the §9.1 grid is 0.81 (``docs/phase3_diagnostics.md``
   2026-11-13; the ``supervised/`` round, chunk 1, lens 6, F1).

Both p-values count a permutation tying the observed statistic, so a sample whose permutations
all tie reads p = 1 (Phipson and Smyth 2010). Each per-level p tests exchangeability of the
windows, not equality of their level-n means. When events spread wider at a level whose mean is
unchanged, and the groups are of unequal size, the unadjusted p is anti-conservative: generator
(ii) at 92 ρ_w with 45 events against 450 baselines gave level 1 a rate of 0.110 at α = 0.05,
against 0.040 at 1:1 (lens 6, F4). At GCP scale the variance factor is 1.012 and the effect is
negligible.

Linear kernel only — the additive level decomposition is a
property of the linear inner product on the truncated
signature; it does not hold for the RBF kernel.

The path-based :func:`run_test_b` builds each window's **whole-window** signature instead,
§5.1's descriptive ``m = 1`` echo since the 2026-07-11 amendment. It is called by §6.8.4's
whole-window branch, whose verdict the lock-in gate refuses (it audits τ_s = 3), and by the
whole-window arm of ``scripts/study1_xor_ablation_subpath_reverification.py``. This docstring
described it as Test B's pipeline until the §6.2 reconciliation (2026-10-07).

References
----------
- ``docs/pre_registration.md`` §6.2 (level decomposition,
  max-statistic permutation across levels).
- Alden, Horvath, Issa (2025), arXiv:2506.01718, §2.4.1
  (level-additive φ-MMD).
- Westfall, P. H. and Young, S. S. (1993), *Resampling-Based Multiple Testing*, Wiley
  (single-step maxT adjusted p-values).
- Phipson, B. and Smyth, G. K. (2010), "Permutation p-values should never be zero", *Statistical
  Applications in Genetics and Molecular Biology* 9(1), Article 39 (the observed statistic is
  counted among the permutations).
- ``docs/phase3_diagnostics.md`` (algebraic identity
  ``Σ_n MMD²_n = MMD²_total`` and its load-bearing role for
  Test B's correctness).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Literal, get_args

import numpy as np
import numpy.typing as npt

# Test B runs its own loop, one index stream shared across levels, but draws that stream from the
# shared seed rule: the §9 fast path imports it too, and a copy here could drift from both
# (review, `supervised/` chunk 1, R2).
from gcpsig.mmd.permutation import _resolve_rng, require_prereg_permutations
from gcpsig.mmd.statistic import unbiased_mmd_squared_from_grams
from gcpsig.paths.features import (
    N_CHANNELS,
    lag_moment_readout,
    level2_persistence_words,
    phi_weight_levels,
    sign_flip_odd_mask,
)
from gcpsig.paths.signature import LOCKED_DEPTHS, _level_offsets, signature_levels
from gcpsig.supervised.test_a import _require_valid_c

#: Window sizes locked in ``docs/pre_registration.md`` §5.3 /
#: Appendix A. Same set as Test A; duplicated rather than imported
#: so each entry point owns its own validation contract.
LOCKED_WINDOW_SIZES_SECONDS: Final[frozenset[int]] = frozenset({60, 300, 900, 3600})

#: Test B's family-wise control: §6.2's single-step max-statistic on standardised level statistics
#: (amendment 2026-11-13), or §10's Bonferroni fallback on the per-level unadjusted p-values. Which
#: one the run reads is ``configs/registered.yaml``'s, set at K from §10's trigger
#: (:mod:`gcpsig.controls.runners.test_b_fallback`).
FamilyWiseControl = Literal["max_statistic", "bonferroni"]
FAMILY_WISE_CONTROLS: Final[tuple[str, ...]] = get_args(FamilyWiseControl)


def level_permutation_p_values(
    observed: npt.NDArray[np.float64], permuted: npt.NDArray[np.float64]
) -> tuple[dict[int, float], dict[int, float]]:
    """Return Test B's per-level ``(unadjusted, max-statistic adjusted)`` p-values.

    ``observed[n - 1]`` is level n's statistic and ``permuted[b, n - 1]`` the same on permutation
    b. The unadjusted p is ``(1 + #{b : permuted[b, n] >= observed[n]}) / (B + 1)``; the adjusted
    p counts the permutations whose largest standardised level statistic reaches level n's
    standardised observed one (single-step maxT, Westfall and Young 1993; amendment 2026-11-13).
    Test B computes its p-values here, and so does every calibration that reads them off
    Test A's permutations, so the two cannot drift apart.

    References
    ----------
    Westfall, P. H. and Young, S. S. (1993). *Resampling-Based Multiple Testing*. Wiley.
    """
    obs = np.asarray(observed, dtype=np.float64)
    perm = np.asarray(permuted, dtype=np.float64)
    if perm.ndim != 2 or obs.ndim != 1 or perm.shape[1] != obs.shape[0] or perm.shape[0] < 1:
        raise ValueError(
            f"need observed (L,) and permuted (B, L) with B >= 1; got {obs.shape}, {perm.shape}"
        )
    b = perm.shape[0]
    z_perm, z_obs = _standardised(perm, obs)
    perm_max = z_perm.max(axis=1)
    unadjusted = {
        n + 1: float((1 + np.sum(perm[:, n] >= obs[n])) / (b + 1)) for n in range(obs.shape[0])
    }
    adjusted = {
        n + 1: float((1 + np.sum(perm_max >= z_obs[n])) / (b + 1)) for n in range(obs.shape[0])
    }
    return unadjusted, adjusted


def bonferroni_level_p_values(unadjusted: Mapping[int, float]) -> dict[int, float]:
    """Return §10's Bonferroni p per level: ``min(1, L * p_n)`` over the L levels tested."""
    if not unadjusted:
        raise ValueError("no level p-values to adjust")
    n_levels = len(unadjusted)
    return {n: min(1.0, n_levels * float(p)) for n, p in unadjusted.items()}


@dataclass(frozen=True, eq=False)
class TestBResult:
    """Result bundle from :func:`run_test_b`.

    Marked ``__test__ = False`` so pytest does not try to collect
    this dataclass as a test class.

    Attributes
    ----------
    level_mmd_squared
        ``{n: MMD²_(n)}`` for ``n ∈ {1, …, depth}``: the
        per-level unbiased linear-kernel MMD² between events
        and baselines.
    level_p_values
        ``{n: p̂_n^FWER}``: per-level p-values after single-step
        max-statistic FWER adjustment across levels, on standardised
        level statistics (amendment 2026-11-13; the headline
        reportable per pre-registration §6.2).
    level_p_values_unadjusted
        ``{n: p̂_n}``: per-level p-values before FWER adjustment;
        retained for diagnostics so a future reader can see how
        much the max-statistic step inflated the null tail. Each
        tests exchangeability, not equal level-n means: with
        unequal group sizes and a wider event spread at that level
        it is anti-conservative (module docstring).
    total_mmd_squared
        Sum of per-level MMD². Algebraically identical to the
        full-feature linear MMD² that Test A reports at the same
        ``(depth, c_phi)``; the agreement is asserted as a unit
        test (``test_total_matches_test_a``).
    level_share
        ``{n: MMD²_(n) / total_mmd_squared}``: relative share of
        each level at the run's ``c_phi``. Read by the §7.6 correlation
        region (level-2 and level-5 shares; the level-1 > 60% / < 40% rule
        this field once drove was retired 2026-07-14). When
        ``total_mmd_squared`` is non-positive the dictionary maps every
        level to ``0.0``; the field is intended for headline cases where
        the total is positive (rejecting H₀).
    level_share_unscaled
        The same shares at ``c = 1``, recovered exactly from the observed
        statistic (§7.6's dual-c reporting obligation).
    level_mmd_squared_odd
        ``{n: MMD²_(n), odd}``: the part of each level's observed MMD² carried
        by the coordinates that flip sign when the z-series is negated
        (:func:`gcpsig.paths.features.sign_flip_odd_mask`). Computed with the
        same unbiased estimator on the same φ-scaled blocks, restricted to
        those columns; the remainder of ``level_mmd_squared`` is the
        sign-blind part. ``nan`` for every level when the features are not
        the §5.1 4-channel lift, whose path letters are the only ones known.
    odd_share
        ``Σ_n MMD²_(n), odd / total_mmd_squared`` at the run's ``c_phi`` — the
        fraction of the detected difference that breaks the sign symmetry of
        the network path. Its numerator has expectation exactly ``0``, whatever its
        size, for any effect with no preferred direction and identically distributed windows (an
        exactly balanced sign-mixed set gives −‖a‖²/(n − 1); amendment 2026-10-01, third
        entry; review, chunk 5, L4), and it tends to ``1`` for a
        small consistent-direction shift. The quantity the rebuilt §7.6
        directional region reads (``docs/preregistration_design_notes.md``
        2026-09-17). ``0.0`` when ``total_mmd_squared`` is non-positive, as for
        ``level_share``; ``nan`` under the same condition as
        ``level_mmd_squared_odd``.
    odd_share_unscaled
        ``odd_share`` at ``c = 1``, recovered exactly as ``level_share_unscaled``
        is. Same ``0.0`` / ``nan`` conventions, on the ``c = 1`` total.
    level2_contemporaneous_excess
        ``q̂``: the event-minus-baseline difference in the mean sum of squared one-second steps
        per sub-path, read from the level-2 lead-lag area (``S^{lead,lag} − S^{lag,lead} =
        Σ x_i²``, exactly per path). The part of the second-moment excess that is fresh each
        second. In z units (c = 1). ``nan`` off the §5.1 lift.
    level2_persistent_excess
        ``p̂``: twice the difference in the mean cross-second products per sub-path, read from
        ``S^{lag,lead} = Σ_{i<j} x_i x_j`` (exact per path). The part carried over between
        seconds. In z units (c = 1). ``nan`` off the §5.1 lift.
    persistence_share
        ``|p̂| / (|p̂| + |q̂|)``: the fraction of the level-2 second-moment excess that
        persists across seconds. In the population ``0`` for any effect that is fresh each second
        (inter-egg correlation, variance inflation), ``(τ_s − 1)/τ_s`` for a window-long shift
        of either sign (``2/3`` at the headline τ_s = 3, ``14/15`` on the τ_s = 15 rung; this said
        ``2/3`` at any τ_s, review, ``supervised/`` chunk 1, C8), ``1`` for within-egg temporal
        correlation. The plug-in is non-negative and almost
        surely positive: recorded medians 0.12 at ρ_w, 0.17 at ρ*, 0.95 for within-egg AR 0.02
        (this said "exactly 0 in expectation"; amendment 2026-10-01, sixth entry). Read by the §7.6
        correlation conjunct (``docs/amendments.md`` 2026-09-18, second entry). Plug-in means of the observed samples, no permutation pass; ``0.0`` when both
        parts are exactly zero; ``nan`` off the §5.1 lift.
    lag_excess
        ``{k: γ̂_k}`` for ``k = 0 … τ_s−1``: the event-minus-baseline difference in the mean
        product of one-second steps ``k`` apart within a sub-path, recovered exactly from the
        quadratic signature coordinates (:func:`gcpsig.paths.features.lag_moment_readout`).
        ``γ̂_0`` is the variance excess; ``γ̂_1`` and ``γ̂_2`` are the lag-1 and lag-2
        autocovariance excesses §7.8-A5 says the headline τ_s carries. In z units (c = 1).
        **Empty** — not ``nan`` — when no τ_s was passed to :func:`run_test_b_on_features`, on
        :func:`run_test_b`'s whole-window paths, and off the §5.1 lift: the lag keys themselves
        are then undefined.
    lag_excess_covariance
        ``(τ_s, τ_s)`` sampling covariance of the ``lag_excess`` vector — the two-sample
        ``Cov_event/n_e + Cov_baseline/n_b`` of the per-window readouts, plug-in, no permutation
        pass: the unpooled (Welch 1947; James 1954) form, not the pooled
        ``S_p (1/n_e + 1/n_b)``, which differs whenever the sizes and spreads do (review,
        ``controls/runners/`` chunk 5, F4). The full matrix rather than per-lag errors because the reading of these excesses
        is a *contrast* between lags, whose error depends on their covariance: under a push every
        per-window product moves together. Shape ``(0, 0)`` under the same condition as
        ``lag_excess`` is empty.
    lag_decay_ratio
        ``γ̂_2 / γ̂_1`` — how much of the lag-1 excess is still there one second later. ``1`` in
        the population for an effect constant across the sub-path (a ratio of two estimates has
        no finite expectation; this said "exactly 1 in expectation"; review, chunk 5, L5) (a window-long push, of
        one sign or of mixed sign) and ``φ`` for temporal correlation decaying by ``φ`` per
        second, which is the separation §7.8-C2's persistence reading could not make on its own
        (``docs/preregistration_design_notes.md`` 2026-09-18, second entry). Reported for
        reading only: :func:`gcpsig.supervised.lag_structure.classify_lag_structure` tests the
        equivalent linear contrast ``γ̂_2 − γ̂_1/2`` instead, because a ratio whose denominator
        is noisy has no usable standard error. ``nan`` when ``lag_excess`` is empty, when
        ``τ_s < 3``, or when ``γ̂_1`` is exactly zero.
    permutation_distribution_max
        Length-``B`` array of the per-permutation maximum over levels
        of the **standardised** statistics (each level centred and
        scaled by its permuted values' mean and SD), in draw order.
        Used by :attr:`level_p_values`; until amendment 2026-11-13 it
        held the raw c-weighted maximum.
    B
        Permutation count used.
    depth
        Truncation depth ``L``. One of ``LOCKED_DEPTHS``.
    T_seconds
        Window duration: one of ``LOCKED_WINDOW_SIZES_SECONDS`` from :func:`run_test_b`; from
        :func:`run_test_b_on_features`, the caller's, unchecked (review, ``supervised/`` chunk 1,
        C3).
    c_phi
        φ-scaling parameter ``c``.
    n_event_paths
        Number of event paths consumed.
    n_baseline_paths
        Number of baseline paths consumed.
    sub_window_tau
        The sub-path scale τ_s the features were built at, as the caller named it
        (:func:`run_test_b_on_features`'s ``tau``); ``None`` when it was not named, and on the
        whole-window path. §7.6 reads only the headline τ_s = 3, where its cuts were measured, and
        refuses anything else (the owner's decision on review finding K5, ``controls/runners/``
        chunk 5; amendment 2026-10-01, second entry). The features do not record their own τ_s.
    """

    level_mmd_squared: dict[int, float]
    level_p_values: dict[int, float]
    level_p_values_unadjusted: dict[int, float]
    total_mmd_squared: float
    level_share: dict[int, float]
    level_share_unscaled: dict[int, float]
    level_mmd_squared_odd: dict[int, float]
    odd_share: float
    odd_share_unscaled: float
    level2_contemporaneous_excess: float
    level2_persistent_excess: float
    persistence_share: float
    lag_excess: dict[int, float]
    lag_excess_covariance: npt.NDArray[np.float64]
    lag_decay_ratio: float
    permutation_distribution_max: npt.NDArray[np.float64]
    B: int
    depth: int
    T_seconds: int
    c_phi: float
    n_event_paths: int
    n_baseline_paths: int
    sub_window_tau: int | None = None

    __test__ = False

    @property
    def max_statistic_p_value(self) -> float:
        """Test B's one p-value: the max-statistic permutation p of the global null across levels.

        §7.2 zones Test B on this p ("max-statistic (Westfall–Young) permutation p across
        levels"), and since amendment 2026-11-06 its zone is read on every run: Outcome 2 needs it
        a clean null, and a clean B beside a Test A short of rejection reaches §7.5. It is
        ``(1 + #{b : max_n Z_perm[b, n] ≥ max_n Z_obs[n]}) / (B + 1)`` on the standardised level
        statistics (amendment 2026-11-13), which equals the smallest of :attr:`level_p_values`:
        each adjusted p counts the same permutation maxima against one level's observed statistic,
        and the count is smallest at the largest. Under §10's fallback
        Test B's family-wise control is Bonferroni instead, :attr:`bonferroni_p_value`, and
        :meth:`family_wise_p_value` reads whichever the run registered (``s1-test-b-fwer-fallback``).

        Nothing in ``src/`` reduced the per-level p-values to this scalar; the one reduction was a
        dated measurement's own (``scripts/study1_protocol_null_rate.py``'s ``p_maxstat``), which
        that measurement found moves Outcome 2's count against Bonferroni's (review,
        ``supervised/`` chunk 1, K1).
        """
        return min(self.level_p_values.values())

    @property
    def level_p_values_bonferroni(self) -> dict[int, float]:
        """``{n: min(1, L * p̂_n)}``: §10's fallback adjustment of :attr:`level_p_values_unadjusted`."""
        return bonferroni_level_p_values(self.level_p_values_unadjusted)

    @property
    def bonferroni_p_value(self) -> float:
        """Test B's one p-value under §10's Bonferroni fallback: the smallest Bonferroni p."""
        return min(self.level_p_values_bonferroni.values())

    def family_wise_p_value(self, control: FamilyWiseControl) -> float:
        """Return the p §7.2 zones Test B on, under the family-wise ``control`` the run registered.

        ``"max_statistic"`` is :attr:`max_statistic_p_value` (§6.2); ``"bonferroni"`` is
        :attr:`bonferroni_p_value`, which §10's trigger switches to (``s1-test-b-fwer-fallback``).
        """
        if control == "max_statistic":
            return self.max_statistic_p_value
        if control == "bonferroni":
            return self.bonferroni_p_value
        raise ValueError(
            f"unknown family-wise control {control!r}; expected {FAMILY_WISE_CONTROLS}"
        )


def _stack_level_features(
    paths: Sequence[npt.NDArray[np.floating]],
    *,
    depth: int,
    c_phi: float,
) -> list[npt.NDArray[np.float64]]:
    """Return ``[E_1, …, E_L]`` φ-scaled per-level feature matrices.

    Each ``E_n`` has shape ``(len(paths), d^n)`` where ``d`` is
    the path channel count. Level ``n`` is scaled by ``c^n``,
    matching ``phi_scaled_signature`` exactly.
    """
    if not paths:
        raise ValueError("paths must contain at least one path")
    per_path_levels = [signature_levels(p, depth) for p in paths]
    out: list[npt.NDArray[np.float64]] = []
    for n in range(1, depth + 1):
        scale = float(c_phi) ** n
        block = np.asarray(
            np.vstack([levels[n - 1][None, :] for levels in per_path_levels]),
            dtype=np.float64,
        )
        out.append(block * scale)
    return out


def _standardised(
    perm: npt.NDArray[np.float64], obs: npt.NDArray[np.float64]
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """Centre and scale each level by its permuted values' mean and SD (ddof = 1).

    Returns ``(z_perm, z_obs)``. A level whose permuted values are all equal, or a run with one
    permutation, has no spread to scale by: its permuted values standardise to zero and its observed
    value to zero where it ties them and to ±inf otherwise, so it sets the maximum only by lying
    outside every permutation.
    """
    mu = perm.mean(axis=0)
    sd = perm.std(axis=0, ddof=1) if perm.shape[0] > 1 else np.zeros(perm.shape[1])
    flat = sd == 0.0
    safe = np.where(flat, 1.0, sd)
    z_perm = np.where(flat, 0.0, (perm - mu) / safe)
    beyond = np.where(obs > mu, np.inf, np.where(obs < mu, -np.inf, 0.0))
    z_obs = np.where(flat, beyond, (obs - mu) / safe)
    return np.asarray(z_perm, dtype=np.float64), np.asarray(z_obs, dtype=np.float64)


def _level_mmd_from_pooled_gram(
    K: npt.NDArray[np.float64],
    idx_x: npt.NDArray[np.intp],
    idx_y: npt.NDArray[np.intp],
) -> float:
    """Unbiased linear MMD² from a pooled Gram matrix and an index split."""
    K_xx = K[np.ix_(idx_x, idx_x)]
    K_yy = K[np.ix_(idx_y, idx_y)]
    K_xy = K[np.ix_(idx_x, idx_y)]
    return unbiased_mmd_squared_from_grams(K_xx, K_yy, K_xy)


def run_test_b(
    event_paths: Sequence[npt.NDArray[np.floating]],
    baseline_paths: Sequence[npt.NDArray[np.floating]],
    *,
    depth: int,
    T_seconds: int,
    c_phi: float,
    B: int,
    seed: int | None = None,
    exploratory_reason: str | None = None,
) -> TestBResult:
    """Run Test B on whole-window paths: §5.1's descriptive ``m = 1`` echo, not the headline.

    §6.2's Test B reads the sub-path expected signature (amendment 2026-07-11), which
    :func:`run_test_b_on_features` takes. The echo reads only windows with every second reported,
    so its paths come from :func:`gcpsig.paths.features.whole_window_echo` (amendment 2026-11-13,
    fourth entry); §6.8.4's synthetic windows are complete by construction.

    Parameters
    ----------
    event_paths, baseline_paths
        Sequences of 2-D ``(n_samples, n_channels)`` paths, as
        produced by ``Window.network_path()``. Both samples must
        share the channel dimension.
    depth
        Truncation depth ``L``. Must lie in
        ``LOCKED_DEPTHS = {4, 5, 6}`` per pre-registration §6.1.
    T_seconds
        Window duration. Must lie in
        ``LOCKED_WINDOW_SIZES_SECONDS = {60, 300, 900, 3600}``.
    c_phi
        φ-scaling parameter; level ``n`` is multiplied by ``c^n``.
    B
        Permutation count. Production tests use
        ``B = gcpsig.mmd.B_PREREG = 10_000``.
    seed
        Optional integer seed. Default behaviour mirrors
        :func:`gcpsig.mmd.permutation_test`.

    Returns
    -------
    TestBResult

    Raises
    ------
    ValueError
        On locked-depth / locked-window-size violation, empty
        path samples, channel-dimension mismatch, or ``B < 1``.

    Notes
    -----
    The same shuffled index pair is applied to every level on
    each permutation draw — the FWER null is the joint
    distribution of per-level statistics under H₀, and that
    requires shared permutation state across levels.
    """
    require_prereg_permutations(
        B, context="Test B — level-decomposed MMD verdict", exploratory_reason=exploratory_reason
    )
    if depth not in LOCKED_DEPTHS:
        raise ValueError(
            f"depth must be one of {sorted(LOCKED_DEPTHS)} per "
            f"docs/pre_registration.md §6.1; got depth={depth}"
        )
    if T_seconds not in LOCKED_WINDOW_SIZES_SECONDS:
        raise ValueError(
            f"T_seconds must be one of {sorted(LOCKED_WINDOW_SIZES_SECONDS)} per "
            f"docs/pre_registration.md §5.3; got T_seconds={T_seconds}"
        )
    if B < 1:
        raise ValueError(f"B must be ≥ 1; got B={B}")
    _require_valid_c(c_phi)
    if not event_paths:
        raise ValueError("event_paths must contain at least one path")
    if not baseline_paths:
        raise ValueError("baseline_paths must contain at least one path")

    event_levels = _stack_level_features(event_paths, depth=depth, c_phi=c_phi)
    baseline_levels = _stack_level_features(baseline_paths, depth=depth, c_phi=c_phi)
    return _test_b_from_levels(
        event_levels,
        baseline_levels,
        depth=depth,
        T_seconds=T_seconds,
        c_phi=c_phi,
        B=B,
        seed=seed,
        odd_masks=_odd_masks_for(n_channels=int(np.asarray(event_paths[0]).shape[1]), depth=depth),
        persistence_words=_persistence_words_for(
            n_channels=int(np.asarray(event_paths[0]).shape[1])
        ),
        # A whole-window path is one sub-path of T − 1 steps: its (T−1)T/2 moments are far
        # beyond what the quadratic coordinates can span, so there is no lag readout here.
        lag_readout=None,
    )


def run_test_b_on_features(
    event_features: npt.NDArray[np.floating],
    baseline_features: npt.NDArray[np.floating],
    *,
    depth: int,
    T_seconds: int,
    c_phi: float,
    B: int,
    seed: int | None = None,
    exploratory_reason: str | None = None,
    n_channels: int = N_CHANNELS,
    tau: int | None = None,
) -> TestBResult:
    """Run Test B on precomputed **raw** (c = 1) §5.1 feature matrices.

    The features entry for the §5.1 sub-path expected-signature
    construction (amendment 2026-07-11), mirroring
    :func:`gcpsig.supervised.test_a.run_test_a_on_features`. Splits the
    raw ``(n, D)`` matrices into φ-scaled per-level blocks (level n ×
    ``c^n``) and runs the identical level-decomposed MMD; equal to
    :func:`run_test_b` on the corresponding whole-window signatures
    (asserted in the test suite). ``T_seconds`` is metadata and is not
    validated against the locked set.

    ``tau`` is the sub-path scale τ_s the features were built at. Given, the result records it
    (:attr:`TestBResult.sub_window_tau`) and carries the per-lag second-moment excesses
    (:attr:`TestBResult.lag_excess` and the two fields after it); omitted, those are empty and
    §7.6 refuses to read the result. There is no default scale because the features do not
    record their own τ_s, and the readout for the wrong one returns a biased projection with no
    error. A τ_s whose moments the depth cannot resolve — the τ_s = 15 robustness rung —
    raises ``ValueError`` from :func:`gcpsig.paths.features.lag_moment_readout` rather than
    reporting an empty readout, because naming it is a request for something that does not
    exist.
    """
    require_prereg_permutations(
        B,
        context="Test B — level-decomposed MMD verdict (feature path)",
        exploratory_reason=exploratory_reason,
    )
    if depth not in LOCKED_DEPTHS:
        raise ValueError(
            f"depth must be one of {sorted(LOCKED_DEPTHS)} per "
            f"docs/pre_registration.md §6.1; got depth={depth}"
        )
    if B < 1:
        raise ValueError(f"B must be ≥ 1; got B={B}")
    _require_valid_c(c_phi)
    event_levels = phi_weight_levels(event_features, c=c_phi, n_channels=n_channels, depth=depth)
    baseline_levels = phi_weight_levels(
        baseline_features, c=c_phi, n_channels=n_channels, depth=depth
    )
    return _test_b_from_levels(
        event_levels,
        baseline_levels,
        depth=depth,
        T_seconds=T_seconds,
        c_phi=c_phi,
        B=B,
        seed=seed,
        odd_masks=_odd_masks_for(n_channels=n_channels, depth=depth),
        persistence_words=_persistence_words_for(n_channels=n_channels),
        lag_readout=_lag_readout_for(n_channels=n_channels, depth=depth, tau=tau),
        sub_window_tau=tau,
    )


def _lag_readout_for(
    *, n_channels: int, depth: int, tau: int | None
) -> list[npt.NDArray[np.float64]] | None:
    """Per-level blocks of the §5.1 lag readout; ``None`` without a τ_s or off the 4-channel lift.

    Split by level like :func:`_odd_masks_for`, so the core can undo each level's ``c^n``.
    """
    if tau is None or n_channels != N_CHANNELS:
        return None
    flat = lag_moment_readout(tau=tau, depth=depth)
    return [np.asarray(flat[:, start:end]) for start, end in _level_offsets(n_channels, depth)]


def _odd_masks_for(*, n_channels: int, depth: int) -> list[npt.NDArray[np.bool_]] | None:
    """Per-level sign-flip masks for the §5.1 4-channel lift; ``None`` for any other layout.

    Only the §5.1 lift has known path channels, so only it has a defined sign-flip parity.
    A different channel count is a legitimate Test-B input (unit fixtures use them) that
    simply has no odd/even split, and is reported as ``nan`` rather than guessed.
    """
    if n_channels != N_CHANNELS:
        return None
    flat = sign_flip_odd_mask(depth=depth, n_channels=n_channels)
    return [flat[start:end] for start, end in _level_offsets(n_channels, depth)]


def _persistence_words_for(*, n_channels: int) -> tuple[int, int] | None:
    """``(S^{lead,lag}, S^{lag,lead})`` level-2 positions for the §5.1 lift; ``None`` otherwise."""
    if n_channels != N_CHANNELS:
        return None
    return level2_persistence_words(n_channels=n_channels)


def _refuse_non_finite(values: npt.NDArray[np.float64], which: str) -> None:
    """Raise if any per-level statistic is non-finite (see the call sites)."""
    if not np.all(np.isfinite(values)):
        n_bad = int((~np.isfinite(values)).sum())
        raise ValueError(
            f"non-finite test statistic: {n_bad} {which} per-level MMD² value(s) non-finite. "
            "A non-finite statistic yields p = 1/(B+1), the smallest attainable p-value, so "
            "this is refused rather than reported. Check c_phi and the features for NaN/inf."
        )


def _test_b_from_levels(
    event_levels: Sequence[npt.NDArray[np.float64]],
    baseline_levels: Sequence[npt.NDArray[np.float64]],
    *,
    depth: int,
    T_seconds: int,
    c_phi: float,
    B: int,
    seed: int | None,
    odd_masks: Sequence[npt.NDArray[np.bool_]] | None,
    persistence_words: tuple[int, int] | None,
    lag_readout: Sequence[npt.NDArray[np.float64]] | None,
    sub_window_tau: int | None = None,
) -> TestBResult:
    """Test B core: φ-scaled per-level feature matrices → decomposed MMD.

    Shared by :func:`run_test_b` (path-based whole-window echo) and
    :func:`run_test_b_on_features` (the §5.1 sub-path confirmatory
    entry).
    """
    n_e = event_levels[0].shape[0]
    n_b = baseline_levels[0].shape[0]
    if n_e < 2 or n_b < 2:
        raise ValueError(
            "unbiased MMD² requires at least 2 paths in each sample; "
            f"got n_event={n_e}, n_baseline={n_b}"
        )
    for n in range(depth):
        if event_levels[n].shape[1] != baseline_levels[n].shape[1]:
            raise ValueError(
                f"event/baseline level-{n + 1} feature dimensions disagree "
                f"({event_levels[n].shape[1]} vs {baseline_levels[n].shape[1]}); "
                "paths likely have different channel counts"
            )

    # Pool each level once, precompute the pooled linear-kernel
    # Gram matrix once, and reuse it across permutations.
    pooled = [np.vstack([event_levels[n], baseline_levels[n]]) for n in range(depth)]
    grams = [Z @ Z.T for Z in pooled]

    total = n_e + n_b
    idx_event = np.arange(n_e)
    idx_baseline = np.arange(n_e, total)

    obs = np.array(
        [_level_mmd_from_pooled_gram(grams[n], idx_event, idx_baseline) for n in range(depth)],
        dtype=np.float64,
    )
    obs_total = float(obs.sum())
    # A non-finite level statistic gives the SMALLEST attainable p at that level, not a wrong
    # one: `nan >= nan` is False for every permutation, so p = 1/(B + 1). A non-finite c_phi
    # did exactly this at every level, and §6.8.4 then passed on substrates carrying nothing
    # (review, controls/runners/ chunk 3, I1). Refused as `mmd.permutation.permutation_test`
    # refuses it, before the permutations and after them (overflow from finite input).
    _refuse_non_finite(obs, "observed")

    rng = _resolve_rng(seed, n_e, n_b)
    indices = np.arange(total)
    perm_per_level = np.empty((B, depth), dtype=np.float64)
    for b in range(B):
        rng.shuffle(indices)
        ix = indices[:n_e].copy()
        iy = indices[n_e:].copy()
        for n in range(depth):
            perm_per_level[b, n] = _level_mmd_from_pooled_gram(grams[n], ix, iy)
    _refuse_non_finite(perm_per_level, "permutation")
    # Single-step maxT on standardised level statistics (amendment 2026-11-13): each level is
    # centred and scaled by its own permuted values' mean and SD before the maximum, so the c^{2n}
    # weight and each level's own scale drop out and c no longer decides which level the maximum
    # follows. On the raw statistics, level 5 owned 95% of the null maximum at every c >= 1 at the
    # §9 geometry (docs/phase3_diagnostics.md 2026-11-12 and 2026-11-13).
    z_perm, _ = _standardised(perm_per_level, obs)
    perm_max = z_perm.max(axis=1)

    level_mmd_squared = {n + 1: float(obs[n]) for n in range(depth)}
    level_p_values_unadjusted, level_p_values = level_permutation_p_values(obs, perm_per_level)
    # §7.6's reporting obligation: the shares are reported at BOTH the locked c and c = 1,
    # "so the c-sensitivity of the decomposition stays visible against a scaling-free
    # baseline". Added 2026-09-01 — the 2026-07-07 amendment that created the obligation
    # named this object ("wiring the unscaled-share column into the Test B result object is
    # a §9-time reporting task"), §9 ran on 2026-08-24, and the field was never added; §7.6
    # has been asserting it in the present indicative since. Found by the commitments lens.
    #
    # No second permutation pass is needed. For the linear kernel MMD²_n(c) = c^{2n}·MMD²_n(1)
    # exactly — verified to six decimals across all five levels — so the c = 1 column is
    # recoverable from `obs` by dividing out c^{2n} and renormalising.
    unscaled = np.array([obs[n] / (c_phi ** (2 * (n + 1))) for n in range(depth)], dtype=np.float64)
    unscaled_total = float(unscaled.sum())
    if unscaled_total > 0.0:
        level_share_unscaled = {n + 1: float(unscaled[n] / unscaled_total) for n in range(depth)}
    else:
        # Same convention as `level_share` below: an unbiased MMD² total that is not positive
        # makes a share meaningless, and §7.6 is read only conditional on rejection anyway.
        level_share_unscaled = {n + 1: 0.0 for n in range(depth)}

    if obs_total > 0.0:
        level_share = {n + 1: float(obs[n] / obs_total) for n in range(depth)}
    else:
        # Negative or zero finite-sample total — share is not
        # meaningfully defined. Per-level shares set to 0.0; the
        # §7.6 interpretation rule is conditional on rejection
        # anyway, so this branch is only hit under H₀.
        level_share = {n + 1: 0.0 for n in range(depth)}

    # The sign-flip split of the OBSERVED statistic only — no permutation pass, like the shares.
    # For the linear kernel the Gram of a level is the sum of the Grams of any partition of its
    # columns, so the unbiased MMD² splits the same way; each part is computed on its own
    # columns rather than as a difference, so the additivity stays a checkable identity.
    if odd_masks is None:
        level_mmd_squared_odd = {n + 1: float("nan") for n in range(depth)}
        odd_share = float("nan")
        odd_share_unscaled = float("nan")
    else:
        obs_odd = np.array(
            [
                _level_mmd_from_pooled_gram(
                    pooled[n][:, odd_masks[n]] @ pooled[n][:, odd_masks[n]].T,
                    idx_event,
                    idx_baseline,
                )
                for n in range(depth)
            ],
            dtype=np.float64,
        )
        level_mmd_squared_odd = {n + 1: float(obs_odd[n]) for n in range(depth)}
        odd_share = float(obs_odd.sum() / obs_total) if obs_total > 0.0 else 0.0
        unscaled_odd = np.array(
            [obs_odd[n] / (c_phi ** (2 * (n + 1))) for n in range(depth)], dtype=np.float64
        )
        odd_share_unscaled = (
            float(unscaled_odd.sum() / unscaled_total) if unscaled_total > 0.0 else 0.0
        )

    # The level-2 persistence split: plug-in mean differences of two coordinates, undoing the
    # c² level scaling so p̂ and q̂ are in z units. Their ratio is scale-free either way.
    if persistence_words is None:
        contemporaneous = persistent = persistence_share = float("nan")
    else:
        lead_lag, lag_lead = persistence_words
        delta = (event_levels[1].mean(axis=0) - baseline_levels[1].mean(axis=0)) / c_phi**2
        persistent = float(2.0 * delta[lag_lead])
        contemporaneous = float(delta[lead_lag] - delta[lag_lead])
        magnitude = abs(persistent) + abs(contemporaneous)
        persistence_share = abs(persistent) / magnitude if magnitude > 0.0 else 0.0

    # The per-lag second-moment excesses: an exact linear readout of each window's features
    # (level n's block undone by c^n), then a two-sample difference of means with its plug-in
    # covariance. Per-window values rather than the mean difference alone, so the error is
    # measured on the same functional instead of assumed from a null model.
    lag_excess: dict[int, float] = {}
    lag_covariance = np.empty((0, 0), dtype=np.float64)
    lag_decay_ratio = float("nan")
    if lag_readout is not None:
        ev, bl = (
            np.asarray(
                sum((levels[n] @ lag_readout[n].T) / c_phi ** (n + 1) for n in range(depth)),
                dtype=np.float64,
            )
            for levels in (event_levels, baseline_levels)
        )
        diff = ev.mean(axis=0) - bl.mean(axis=0)
        lag_covariance = np.atleast_2d(
            np.cov(ev, rowvar=False, ddof=1) / n_e + np.cov(bl, rowvar=False, ddof=1) / n_b
        )
        lag_excess = {k: float(diff[k]) for k in range(diff.shape[0])}
        if len(lag_excess) >= 3 and lag_excess[1] != 0.0:
            lag_decay_ratio = lag_excess[2] / lag_excess[1]

    return TestBResult(
        level_mmd_squared=level_mmd_squared,
        level_p_values=level_p_values,
        level_p_values_unadjusted=level_p_values_unadjusted,
        total_mmd_squared=obs_total,
        level_share=level_share,
        level_share_unscaled=level_share_unscaled,
        level_mmd_squared_odd=level_mmd_squared_odd,
        odd_share=odd_share,
        odd_share_unscaled=odd_share_unscaled,
        level2_contemporaneous_excess=contemporaneous,
        level2_persistent_excess=persistent,
        persistence_share=persistence_share,
        lag_excess=lag_excess,
        lag_excess_covariance=lag_covariance,
        lag_decay_ratio=lag_decay_ratio,
        permutation_distribution_max=perm_max,
        B=B,
        depth=depth,
        T_seconds=T_seconds,
        c_phi=c_phi,
        n_event_paths=n_e,
        n_baseline_paths=n_b,
        sub_window_tau=sub_window_tau,
    )
