r"""§7.8-D2's era-uniformity check (mitigation (i)), its synthetic harness, and the (iii) null.

``docs/pre_registration.md`` §7.8-D2 discloses that the §4.5 baseline match fixes
season / time-of-day / day-of-week / egg-count but **not acquisition era**, so a
residual era imbalance between the event set and the matched baseline pool would
bias the pooled permutation null. Amendment 2026-10-01 (second entry) pre-committed
mitigation (i) as a check run after OSF registration and before the first headline
run, with (ii), the era-augmented §4.5 match, as its mechanical response. (This said
the mitigations were "disclosure-now / measure-when-the-archive-returns", true until
that amendment; review, chunk 5, claims C4.)

* :func:`run_era_check` — the pre-committed check's verdict: per roster epoch, Test A's
  null p-values through its production feature entry, the §6.8.1/§6.8.2 rule (K–S at
  0.05 and the binomial rate conjunct), at least 200 replicates per epoch, and
  ``adopt_era_augmented_match`` when any epoch fails. It takes each epoch's replicates as
  input. On real data they come from §6.8.2's shuffled-event construction on the epoch's
  non-event windows, matched by §4.5, with epochs frozen from egg up/down metadata only;
  none of that is built, so the real run waits on it as well as on the archive.
  :func:`synthetic_epoch_replicates` builds synthetic epochs for its tests.
* :func:`run_era_uniformity_check` — the 2026-07-18 **scenario harness**: null windows
  whose law drifts across eras (per-era variance scales, the minimal drift model), with a
  configurable event/baseline era-assignment scheme; each replicate runs the set-level
  Test A statistic under **both** null schemes — the locked pooled/free permutation and
  the D2-(iii) within-matched-block permutation — and the pooled p-value streams are
  K-S-tested. It draws its own windows and takes none, so it cannot run the real check.
  (This said that "on real data the same runner consumes real windows"; it never could.)
* :func:`block_restricted_level_permutation_test` — the D2-(iii) alternative
  null: the event/baseline label is permuted only **inside each event's own
  matched block** (one event label per block), so exchangeability is localised
  to the block. Same sufficient-sums fast path and
  :class:`~gcpsig.controls.runners.event_set_calibration.LevelPermResult`
  contract as the free test; the test suite checks it against a brute-force
  reference draw by draw, to 1e-12 absolute (measured 1.3e-15 — the two agree to
  ULP, not bit for bit; this said "exactness", review chunk 5, claims C8).
* :func:`era_imbalance_audit` — the D2-(i) matched-baseline-pool audit: the
  per-event share of baselines sharing the event's era (real-data version
  consumes archive-derived epoch tags; the function is tag-agnostic).

**Protocol status (deliberate).** Building the block-restricted null does
**not** elect it: D2-(iii) names it "available as an alternative primary null",
and electing it would be a pre-registration amendment. The locked primary
remains the pooled permutation; this module provides the *measurement* D2
promised and the *machinery* its mitigations name — nothing more.

**The three regimes the harness separates** (validated on synthetic,
`docs/phase6_diagnostics.md` 2026-07-18):

1. **Homogeneous null** (no drift): both null schemes must be uniform —
   the calibration baseline.
2. **Era-local blocks under drift** (each event's baselines share its era —
   what §4.5 + the D2-(ii) era-augmented match would produce): the
   block-restricted null is exact by construction; the pooled null's behaviour
   under between-block heterogeneity is *measured, not assumed*.
3. **Era-imbalanced labels under drift** (events concentrated in late eras,
   baselines spread — the D2 worry): the check must **fire** (Type-I inflation
   under the pooled null — the positive control). Note the block null is *also*
   miscalibrated here, because the blocks are internally era-imbalanced: the
   fix for this regime is the D2-(ii) era-augmented **match**, not a null swap
   — which regime-2 then covers.

References
----------
- ``docs/pre_registration.md`` §7.8-D2 (the disclosure and its mitigations) and §10,
  as amended 2026-10-01 (second and third entries); §4.5 (baseline matching), §6.8.2
  (the shuffled-event uniformity precedent), §6.1 (Phipson–Smyth p-values).
- ``docs/phase6_diagnostics.md`` (dated validation entry).
- Phipson & Smyth (2010), https://doi.org/10.2202/1544-6115.1585.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.controls.calibration_utils import KSResult, ks_uniformity_test
from gcpsig.controls.runners.event_set_calibration import (
    DEFAULT_N_BASELINE_PER_EVENT,
    DEFAULT_T_SECONDS,
    LevelPermResult,
    _level_mmd_from_sums,
    _level_sums,
    fast_linear_level_permutation_test,
    wilson_ci,
)
from gcpsig.controls.runners.power_sweep import _windows_from_trial_sums
from gcpsig.controls.runners.uniformity import (
    DEFAULT_KS_ALPHA,
    NULL_CONTROL_REPLICATE_FLOOR,
    TypeIRateCheck,
    null_stream_rule,
)
from gcpsig.controls.synthetic import BinomialNullGenerator, VarianceInflationGenerator
from gcpsig.mmd.permutation import B_PREREG, ProtocolViolationError, require_prereg_permutations
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE, stack_window_features
from gcpsig.paths.signature import (
    HEADLINE_DEPTH,
    LOCKED_PHI_C_GRID,
    _level_offsets,
    require_prereg_c,
)
from gcpsig.supervised.test_a import run_test_a_on_features

#: Signature channel count of the §5.1 4-channel lead-lag path.
_N_CHANNELS = 4


# ---------------------------------------------------------------------------
# D2-(iii): within-matched-block permutation (the alternative null)
# ---------------------------------------------------------------------------


def block_restricted_level_permutation_test(
    X: npt.NDArray[np.float64],
    Y: npt.NDArray[np.float64],
    *,
    offsets: Sequence[tuple[int, int]],
    B: int,
    seed: int | None = None,
) -> LevelPermResult:
    """Set-level linear MMD² under within-matched-block label permutation.

    ``X`` holds the M event-window features (one per matched block, in block
    order); ``Y`` the baselines **grouped by block**: block ``i``'s baselines
    are rows ``i·k … (i+1)·k − 1`` of ``Y`` (``k = Y.rows / X.rows``, which must
    divide exactly). Each permutation redraws, independently per block, which
    of the block's ``k + 1`` members carries the event label; the statistic is
    the same per-level unbiased linear MMD² as the free test, so the result
    feeds ``p_value_at_c`` / Test-B identically. Exchangeability is assumed
    only **within** blocks (D2-(iii)) — the scheme is insensitive to arbitrary
    between-block (e.g. era) heterogeneity, at the price of a weaker null
    group (``(k+1)^M`` labelings instead of ``C(M(k+1), M)``).

    Measured (review, chunk 5, conformance F3): with block means drawn N(0, 3²), 20 blocks of
    4 + 1, it holds Type-I at 0.053 where the pooled permutation's p-values pile toward 1
    (mean 0.986); homogeneous, the two agree (0.046, 0.045).

    References
    ----------
    - Good, P. (2005). *Permutation, Parametric and Bootstrap Tests of Hypotheses*, 3rd ed.
      Springer: permutation within exchangeability blocks.
    - Winkler, A. M., Webster, M. A., Vidaurre, D., Nichols, T. E. & Smith, S. M. (2015).
      Multi-level block permutation. *NeuroImage* 123, 253–268.
    - Phipson, B. & Smyth, G. K. (2010), https://doi.org/10.2202/1544-6115.1585: the p-value.
    """
    if B < 1:
        raise ValueError(f"B must be ≥ 1; got B={B}")
    if X.ndim != 2 or Y.ndim != 2 or X.shape[1] != Y.shape[1]:
        raise ValueError(f"X and Y must be 2-D with equal feature dim; got {X.shape}, {Y.shape}")
    n_blocks, dim = X.shape
    if n_blocks < 2:
        raise ValueError(f"need ≥ 2 blocks for the unbiased MMD²; got {n_blocks}")
    if Y.shape[0] % n_blocks != 0:
        raise ValueError(
            f"Y rows ({Y.shape[0]}) must be a multiple of X rows ({n_blocks}) — "
            f"baselines grouped by matched block"
        )
    k = Y.shape[0] // n_blocks
    if k < 1:
        raise ValueError("each block needs at least one baseline")
    if not offsets or offsets[-1][1] != dim:
        raise ValueError(f"offsets {offsets!r} do not tile feature dim {dim}")
    if not (np.all(np.isfinite(X)) and np.all(np.isfinite(Y))):
        # A NaN made every statistic NaN and the p-value 1/(B + 1), the smallest attainable, from
        # data that carries no information; Test A's permutation_test refuses it (review, chunk 5,
        # invariants I7).
        raise ValueError("X and Y must be finite")

    # Stack block-major: block i occupies rows [i*(k+1), (i+1)*(k+1)), member 0
    # being the observed event window.
    members = np.empty((n_blocks * (k + 1), dim), dtype=np.float64)
    for i in range(n_blocks):
        members[i * (k + 1)] = X[i]
        members[i * (k + 1) + 1 : (i + 1) * (k + 1)] = Y[i * k : (i + 1) * k]

    q_levels, t_tot = _level_sums(members, offsets)
    q_tot = q_levels.sum(axis=0)
    n, m = n_blocks, n_blocks * k
    block_starts = np.arange(n_blocks) * (k + 1)

    def _levels_for(event_rows: npt.NDArray[np.intp]) -> npt.NDArray[np.float64]:
        t_a = members[event_rows].sum(axis=0)
        q_a = q_levels[event_rows].sum(axis=0)
        return _level_mmd_from_sums(t_a, q_a, t_tot - t_a, q_tot - q_a, n, m, offsets)

    level_obs = _levels_for(block_starts.astype(np.intp))

    rng = np.random.default_rng(RNG_SEED if seed is None else seed)
    level_perm = np.empty((B, len(offsets)), dtype=np.float64)
    for b in range(B):
        choices = rng.integers(0, k + 1, size=n_blocks)
        level_perm[b] = _levels_for((block_starts + choices).astype(np.intp))

    return LevelPermResult(level_observed=level_obs, level_permuted=level_perm, n=n, m=m, B=B)


# ---------------------------------------------------------------------------
# D2-(i): the matched-baseline-pool era audit
# ---------------------------------------------------------------------------


def era_imbalance_audit(
    event_eras: npt.NDArray[np.int64],
    baseline_eras: npt.NDArray[np.int64],
) -> tuple[npt.NDArray[np.float64], float]:
    """Per-event share of matched baselines sharing the event's era.

    ``event_eras`` has shape ``(M,)``; ``baseline_eras`` shape ``(M, k)`` —
    row ``i`` holding event ``i``'s matched pool. Returns the per-event shares
    and their mean. Era tags are opaque integers: on real data they are the
    roster-epoch labels frozen from egg up/down metadata (D2's
    metadata-before-values line); here, the synthetic era assignment.
    """
    if event_eras.ndim != 1 or baseline_eras.ndim != 2:
        raise ValueError(
            f"expected shapes (M,) and (M, k); got {event_eras.shape}, {baseline_eras.shape}"
        )
    if baseline_eras.shape[0] != event_eras.shape[0]:
        raise ValueError(
            f"row mismatch: {event_eras.shape[0]} events vs {baseline_eras.shape[0]} pools"
        )
    shares = (baseline_eras == event_eras[:, None]).mean(axis=1)
    return shares.astype(np.float64), float(shares.mean())


# ---------------------------------------------------------------------------
# D2-(i): the era-uniformity check
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _EraReplicateSpec:
    """Picklable work unit: one null replicate under an era scenario."""

    master_seed: int
    replicate: int
    m_events: int
    n_baseline_per_event: int
    T_seconds: int
    n_eggs: int
    depth: int
    sub_window_tau: int
    c_phi: float
    B: int
    era_scales: tuple[float, ...]
    event_era_weights: tuple[float, ...]
    baseline_era_weights: tuple[float, ...]
    era_local_blocks: bool


@dataclass(frozen=True)
class EraReplicateOutcome:
    """One replicate's outputs (plain floats; multiprocessing-safe)."""

    p_pooled: float
    p_block: float
    mean_era_match_share: float


@dataclass(frozen=True)
class EraUniformityResult:
    """§7.8-D2 era-uniformity check under one scenario.

    ``ks_pooled`` / ``ks_block`` are the K-S uniformity verdicts of the two
    null schemes' p-value streams; ``type_i_*`` the empirical rejection rates
    at ``alpha`` (with Wilson CIs); ``mean_era_match_share`` the D2 audit
    averaged over replicates (1.0 = era-local blocks; ≈ Σ_e v_e·w_e, event weights v times baseline
    weights w, under independent assignment — this said Σw_e², true only when v = w; linear L6). Interpretation is scenario-relative — see the
    module docstring's three regimes.
    """

    p_pooled: tuple[float, ...]
    p_block: tuple[float, ...]
    ks_pooled: KSResult
    ks_block: KSResult
    type_i_pooled: float
    type_i_pooled_ci: tuple[float, float]
    type_i_block: float
    type_i_block_ci: tuple[float, float]
    mean_era_match_share: float
    alpha: float
    B: int
    config_echo: Mapping[str, Any]


def _draw_eras(
    rng: np.random.Generator, n: int, weights: tuple[float, ...]
) -> npt.NDArray[np.int64]:
    w = np.asarray(weights, dtype=np.float64)
    return rng.choice(len(w), size=n, p=w / w.sum()).astype(np.int64)


def _era_window_features(
    *,
    eras: npt.NDArray[np.int64],
    spec: _EraReplicateSpec,
    seed_seq: np.random.SeedSequence,
) -> npt.NDArray[np.float64]:
    """Null windows whose per-era law is variance-scaled; §5.1 sub-path features.

    The features go through the shared bridge (``_windows_from_trial_sums`` then
    ``stack_window_features``), not a copy of its steps (review, chunk 5, reuse R1). Every drawn
    value is unchanged.
    """
    sig_dim = sum(_N_CHANNELS**n for n in range(1, spec.depth + 1))
    seeds = seed_seq.spawn(eras.shape[0])
    blocks = []
    for i, era in enumerate(eras.tolist()):
        scale = spec.era_scales[era]
        gen: BinomialNullGenerator | VarianceInflationGenerator = (
            BinomialNullGenerator() if scale == 1.0 else VarianceInflationGenerator(scale)
        )
        blocks.append(
            gen.generate(
                n_seconds=spec.T_seconds,
                n_eggs=spec.n_eggs,
                seed=int(seeds[i].generate_state(1, dtype=np.uint32)[0]),
            )
        )
    if not blocks:
        return np.empty((0, sig_dim), dtype=np.float64)
    windows = _windows_from_trial_sums(np.stack(blocks, axis=1))
    features = stack_window_features(windows, tau=spec.sub_window_tau, depth=spec.depth)
    return np.asarray(features, dtype=np.float64)


def _era_replicate(spec: _EraReplicateSpec) -> EraReplicateOutcome:
    """Simulate one era-structured null replicate; both null schemes on the draws."""
    rep_seq = np.random.SeedSequence([spec.master_seed, spec.replicate])
    assign_seq, ev_seq, bl_seq, free_seq, block_seq = rep_seq.spawn(5)
    assign_rng = np.random.default_rng(assign_seq)

    m, k = spec.m_events, spec.n_baseline_per_event
    event_eras = _draw_eras(assign_rng, m, spec.event_era_weights)
    if spec.era_local_blocks:
        baseline_eras = np.repeat(event_eras[:, None], k, axis=1)
    else:
        baseline_eras = _draw_eras(assign_rng, m * k, spec.baseline_era_weights).reshape(m, k)

    X = _era_window_features(eras=event_eras, spec=spec, seed_seq=ev_seq)
    Y = _era_window_features(eras=baseline_eras.reshape(-1), spec=spec, seed_seq=bl_seq)

    offsets = _level_offsets(_N_CHANNELS, spec.depth)
    free = fast_linear_level_permutation_test(
        X, Y, offsets=offsets, B=spec.B, seed=int(free_seq.generate_state(1, dtype=np.uint32)[0])
    )
    block = block_restricted_level_permutation_test(
        X, Y, offsets=offsets, B=spec.B, seed=int(block_seq.generate_state(1, dtype=np.uint32)[0])
    )
    _, mean_share = era_imbalance_audit(event_eras, baseline_eras)
    return EraReplicateOutcome(
        p_pooled=free.p_value_at_c(spec.c_phi),
        p_block=block.p_value_at_c(spec.c_phi),
        mean_era_match_share=mean_share,
    )


def run_era_uniformity_check(
    *,
    era_scales: Sequence[float],
    event_era_weights: Sequence[float] | None = None,
    baseline_era_weights: Sequence[float] | None = None,
    era_local_blocks: bool = False,
    c_phi: float,
    m_events: int = 40,
    n_baseline_per_event: int = 5,
    T_seconds: int = 300,
    n_eggs: int = 10,
    depth: int = HEADLINE_DEPTH,
    sub_window_tau: int = SUBPATH_TAU_HEADLINE,
    B: int = 2_000,
    n_replicates: int = 100,
    alpha: float = 0.05,
    seed: int | None = None,
    n_workers: int = 1,
) -> EraUniformityResult:
    """Run the §7.8-D2 era-uniformity check under one synthetic scenario.

    All windows are **null** (no injection); ``era_scales[e]`` is era ``e``'s
    per-egg variance scale (1.0 = the exact null substrate). Events draw their
    era from ``event_era_weights`` (uniform when ``None``); baselines either
    inherit their event's era (``era_local_blocks=True`` — the D2-(ii)
    era-augmented-match regime) or draw independently from
    ``baseline_era_weights``. Each replicate yields one p-value per null
    scheme; the streams are K-S-tested for uniformity and thresholded at
    ``alpha`` for the empirical Type-I rate.

    The default geometry is the *validation* geometry (light enough to run
    beside a production calibration). The real-data check is
    :func:`run_era_check`, not this: this draws its own windows (this said the
    archive-day run "replaces the synthetic draw with real windows"; review,
    chunk 5, claims C4).
    """
    n_eras = len(era_scales)
    if n_eras < 1:
        raise ValueError("era_scales is empty")
    if any(s <= 0.0 for s in era_scales):
        raise ValueError(f"era scales must be positive; got {era_scales}")
    ev_w = tuple(float(w) for w in (event_era_weights or [1.0] * n_eras))
    bl_w = tuple(float(w) for w in (baseline_era_weights or [1.0] * n_eras))
    if len(ev_w) != n_eras or len(bl_w) != n_eras:
        raise ValueError("era weight vectors must match len(era_scales)")
    if n_replicates < 1:
        raise ValueError(f"n_replicates must be ≥ 1; got {n_replicates}")
    if not 0.0 < alpha < 1.0:
        # At α ≤ 0 nothing was counted as a rejection and the Type-I rate read 0.0, perfect
        # calibration (review, chunk 5, invariants I4).
        raise ValueError(f"alpha must lie in (0, 1); got {alpha}")

    master_seed = int(RNG_SEED if seed is None else seed)
    specs = [
        _EraReplicateSpec(
            master_seed=master_seed,
            replicate=r,
            m_events=m_events,
            n_baseline_per_event=n_baseline_per_event,
            T_seconds=T_seconds,
            n_eggs=n_eggs,
            depth=depth,
            sub_window_tau=sub_window_tau,
            c_phi=c_phi,
            B=B,
            era_scales=tuple(float(s) for s in era_scales),
            event_era_weights=ev_w,
            baseline_era_weights=bl_w,
            era_local_blocks=era_local_blocks,
        )
        for r in range(n_replicates)
    ]
    if n_workers <= 1:
        outcomes = [_era_replicate(s) for s in specs]
    else:
        with ProcessPoolExecutor(max_workers=n_workers) as pool:
            outcomes = list(pool.map(_era_replicate, specs))

    p_pooled = tuple(o.p_pooled for o in outcomes)
    p_block = tuple(o.p_block for o in outcomes)
    k_pooled = sum(1 for p in p_pooled if p < alpha)
    k_block = sum(1 for p in p_block if p < alpha)
    n = len(outcomes)
    return EraUniformityResult(
        p_pooled=p_pooled,
        p_block=p_block,
        ks_pooled=ks_uniformity_test(p_pooled),
        ks_block=ks_uniformity_test(p_block),
        type_i_pooled=k_pooled / n,
        type_i_pooled_ci=wilson_ci(k_pooled, n),
        type_i_block=k_block / n,
        type_i_block_ci=wilson_ci(k_block, n),
        mean_era_match_share=float(np.mean([o.mean_era_match_share for o in outcomes])),
        alpha=alpha,
        B=B,
        config_echo={
            "era_scales": list(era_scales),
            "event_era_weights": list(ev_w),
            "baseline_era_weights": list(bl_w),
            "era_local_blocks": era_local_blocks,
            "c_phi": c_phi,
            "m_events": m_events,
            "n_baseline_per_event": n_baseline_per_event,
            "T_seconds": T_seconds,
            "n_eggs": n_eggs,
            "depth": depth,
            "sub_window_tau": sub_window_tau,
            "n_replicates": n_replicates,
            "seed": master_seed,
        },
    )


# ---------------------------------------------------------------------------
# D2-(i): the pre-committed per-epoch verdict (amendment 2026-10-01, second entry)
# ---------------------------------------------------------------------------

#: The check's floor: no fewer than 200 replicates per epoch, §6.8.1/§6.8.2's null-control floor
#: (§7.8-D2 as amended 2026-10-01, second entry).
ERA_CHECK_REPLICATE_FLOOR: Final[int] = NULL_CONTROL_REPLICATE_FLOOR

#: Seeds the per-replicate Test-A permutations apart from every other stream that starts at
#: ``RNG_SEED``.
_ERA_CHECK_SALT: Final[int] = 7821

#: The fewest registered events an epoch may carry and be tested on its own: Test A's unbiased
#: MMD² needs two windows a side. A smaller epoch merges (:func:`merge_small_epochs`; §7.8-D2 as
#: amended 2026-10-01, fourth entry).
MIN_EPOCH_EVENTS: Final[int] = 2

#: The fewest matched baselines a pseudo-event set may carry, for the same reason: two windows a
#: side. A 44-event set against one baseline has C(45, 44) = 45 labelings and passed the group
#: floor, so it was not merged, yet Test A cannot score it (the owner's decision on review finding
#: L5, chunk 5; amendment 2026-10-01, seventh entry).
MIN_SET_BASELINES: Final[int] = 2

#: The fewest distinct labelings, ``C(n_events + n_baselines, n_events)``, a pseudo-event set's
#: permutation group may have. The K–S conjunct assumes continuous p-values, and a small group
#: makes them discrete: a calibrated Test A failed the per-epoch rule 60 times in 60 at 6
#: labelings and 9 in 60 at 15, while from 28 it held the rule's nominal ~0.09 on the real path;
#: the continuous-p oracle reaches nominal at 36–45. 45 is where both agree (the owner's decision
#: on review finding F1, ``controls/runners/`` chunk 5; amendment 2026-10-01, fifth entry;
#: ``docs/phase6_diagnostics.md`` 2026-10-01, fourth entry).
MIN_PERMUTATION_GROUP: Final[int] = 45


def permutation_group_size(n_events: int, n_baselines: int) -> int:
    """Distinct labelings of a pseudo-event set: ``C(n_events + n_baselines, n_events)``."""
    return math.comb(n_events + n_baselines, n_events)


@dataclass(frozen=True)
class MergedEpoch:
    """An epoch the check tests: one roster epoch, or consecutive ones merged."""

    members: tuple[str, ...]
    n_events: int

    @property
    def label(self) -> str:
        """The members' labels joined by ``+``, the key :func:`run_era_check` takes."""
        return "+".join(self.members)


def merge_small_epochs(
    event_counts: Sequence[tuple[str, int]],
    *,
    smallest_baselines: Callable[[tuple[str, ...]], int] | None = None,
) -> tuple[MergedEpoch, ...]:
    """§7.8-D2's merge rule: an epoch too small to test joins its neighbour.

    An epoch is too small when it has fewer than :data:`MIN_EPOCH_EVENTS` registered events
    (amendment 2026-10-01, fourth entry; review finding I6), or when one of its pseudo-event sets
    has fewer than :data:`MIN_SET_BASELINES` matched baselines (seventh entry; finding L5) or
    fewer than :data:`MIN_PERMUTATION_GROUP` distinct labelings (fifth entry; finding F1). A
    too-small epoch merges into the preceding epoch, the first epoch into the following one, and
    the rule is re-applied to the merged epochs until every epoch can be tested. It is applied
    from metadata alone, before any value is read, and each pseudo-event set then has its
    (merged) epoch's registered event count.

    Parameters
    ----------
    event_counts
        The roster epochs in chronological order, each with its registered event count.
    smallest_baselines
        For a candidate epoch (its member labels), the fewest §4.5-matched baselines among its
        pseudo-event sets. The producer computes it from metadata: the sets' dates and the match
        criteria read no value. ``None`` applies the event-count rule alone.

    Returns
    -------
    tuple of MergedEpoch
        The epochs the check tests, in chronological order.

    Raises
    ------
    ValueError
        If no epoch is given, a label repeats or contains ``+`` (the join character, so a merged
        label could equal another epoch's; review, chunk 5, seams S2), a count or a baseline count
        is negative, or the epochs merged into one still cannot be tested.
    TypeError
        If a label is not a string, or a count or a baseline count not an integer.
    """
    if not event_counts:
        raise ValueError("event_counts is empty: there is no epoch to merge")
    labels = [label for label, _ in event_counts]
    for label, count in event_counts:
        if not isinstance(label, str):
            raise TypeError(f"epoch labels must be strings; got {label!r}")
        if "+" in label:
            raise ValueError(f"epoch label {label!r} contains '+', the merged-label separator")
        if isinstance(count, bool) or not isinstance(count, (int, np.integer)):
            raise TypeError(f"epoch {label!r}: the event count must be an integer; got {count!r}")
        if count < 0:
            raise ValueError(f"epoch {label!r} has a negative event count, {count}")
    if len(set(labels)) != len(labels):
        raise ValueError(f"epoch labels repeat: {labels}")

    def testable(members: list[str], n_events: int) -> bool:
        if n_events < MIN_EPOCH_EVENTS:
            return False
        if smallest_baselines is None:
            return True
        n_b = smallest_baselines(tuple(members))
        if isinstance(n_b, bool) or not isinstance(n_b, (int, np.integer)):
            raise TypeError(f"smallest_baselines{tuple(members)} must be an integer; got {n_b!r}")
        if n_b < 0:
            raise ValueError(f"smallest_baselines{tuple(members)} is negative, {n_b}")
        if n_b < MIN_SET_BASELINES:
            return False
        return permutation_group_size(n_events, int(n_b)) >= MIN_PERMUTATION_GROUP

    groups: list[tuple[list[str], int]] = [([label], int(count)) for label, count in event_counts]
    while True:
        small = next((i for i, (m, n) in enumerate(groups) if not testable(m, n)), None)
        if small is None:
            break
        if len(groups) == 1:
            members, n = groups[0]
            raise ValueError(
                f"the epochs merged into one ({'+'.join(members)}, {n} events) still cannot be "
                "tested"
            )
        target = small + 1 if small == 0 else small - 1
        lo, hi = sorted((small, target))
        groups[lo : hi + 1] = [(groups[lo][0] + groups[hi][0], groups[lo][1] + groups[hi][1])]
    return tuple(MergedEpoch(members=tuple(m), n_events=n) for m, n in groups)


@dataclass(frozen=True, eq=False)
class EpochReplicate:
    """One pseudo-event set and its matched baselines, drawn inside one roster epoch.

    ``eq=False``: the fields are arrays, so a generated ``__eq__`` would raise on their ambiguous
    truth value (``tests/audit/test_numpy_dataclass_equality.py``).

    Raw (c = 1) §5.1 sub-path features, as Test A's feature entry takes them, one row per window:
    the epoch's registered event count of pseudo-event windows, and up to §4.5's 10 matched
    baselines each. ``sub_window_tau`` is the τ_s the producer built them at, which
    :func:`run_era_check` requires to be the headline 3 s: a whole-window or τ_s = 15 stack has the
    same dimension, and on the same windows gave the opposite verdict (review, chunk 5, seams S1).
    The caller builds them. On real data that is §6.8.2's shuffled-event construction on the
    epoch's non-event windows, matched by §4.5 — neither is built yet (registry
    ``s1-shuffled-event-control`` and ``s1-baseline-matching``, both absent), so the real run waits
    on them as well as on the archive. In tests it is :func:`synthetic_epoch_replicates`.
    """

    event_features: npt.NDArray[np.float64]
    baseline_features: npt.NDArray[np.float64]
    sub_window_tau: int
    #: The windows' length in seconds. A 30-s or 300-s stack has the same feature dimension as a
    #: 900-s one, and on the same imbalance a 30-s stack passed where a 900-s one failed; the
    #: check echoed T = 900 for either (review, chunk 5, linear L2).
    window_seconds: int


@dataclass(frozen=True)
class EpochVerdict:
    """One epoch's verdict: Test A's null p-values against §6.8.1/§6.8.2's two-part rule."""

    epoch: str
    p_values: tuple[float, ...]
    ks: KSResult
    type_i: TypeIRateCheck
    passed: bool


@dataclass(frozen=True)
class EraCheckResult:
    """§7.8-D2 mitigation (i)'s verdict over every epoch.

    ``adopt_era_augmented_match`` is the pre-committed response: when any epoch fails, the frozen
    roster epoch joins the §4.5 match before the headline run (§10; amendment 2026-10-01, second
    entry). No outcome is demoted, and lock-in is not involved.

    ``meets_floors`` is whether every epoch had at least :data:`ERA_CHECK_REPLICATE_FLOOR`
    replicates and B was at least 10,000. A run below either, admitted by an
    ``exploratory_reason``, returns the same decision fields as the registered check, and nothing
    downstream gates on the difference (§10: lock-in is not involved), so the result carries it
    (review, chunk 5, invariants I5).

    ``registered`` is whether the whole configuration was the registered one: both floors met, and
    α = 0.05, L = 5, T = 900 s, the seed ``RNG_SEED`` and a c on the §9.1 grid. Without an
    ``exploratory_reason`` each of those is refused if off its registered value; with one, the
    run proceeds and this reads False (α, depth, T and the seed were unguarded, and α alone flipped
    the verdict with ``meets_floors`` true; review, chunk 5, linear L1). Only a result with
    ``registered`` true is the check §7.8-D2 commits to.
    """

    epochs: tuple[EpochVerdict, ...]
    passed: bool
    failing_epochs: tuple[str, ...]
    adopt_era_augmented_match: bool
    meets_floors: bool
    registered: bool
    config_echo: Mapping[str, Any]


def run_era_check(
    replicates_by_epoch: Mapping[str, Sequence[EpochReplicate]],
    *,
    plan: Sequence[MergedEpoch],
    c_phi: float,
    depth: int = HEADLINE_DEPTH,
    T_seconds: int = DEFAULT_T_SECONDS,
    B: int = B_PREREG,
    alpha: float = DEFAULT_KS_ALPHA,
    seed: int | None = None,
    exploratory_reason: str | None = None,
) -> EraCheckResult:
    """§7.8-D2 mitigation (i): per epoch, Test A's null p-values must look uniform.

    For each roster epoch, every replicate's pseudo-event set is scored by Test A's production
    feature entry (:func:`gcpsig.supervised.test_a.run_test_a_on_features`, linear kernel, the
    given c, B = 10,000 by default), and the epoch's p-value stream is tested by §6.8.1/§6.8.2's
    rule: one-sample K–S against U(0, 1) at ``alpha`` and the binomial Type-I rate conjunct
    (:func:`gcpsig.controls.runners.uniformity.type_i_rate_check`). The check passes only if
    every epoch does. Each epoch's permutation seeds derive from the master seed and that epoch's
    own label, so its verdict does not depend on which other epochs are present or on the
    mapping's order (they derived from its sorted position; review, chunk 5, invariants I3).
    Epochs are reported in the plan's chronological order. Every input is validated against the
    plan before any replicate is scored: the epochs must be exactly the plan's, and each set must
    have its epoch's registered event count — on the same windows a 2-event set passed where the
    registered 10 failed (review, chunk 5, seams S2).

    Each epoch is read at the per-arm levels, **unadjusted across epochs** (the owner's decision on
    review finding I1; amendment 2026-10-01, fourth entry). A calibrated epoch fails with
    probability about 0.092, so a clean archive adopts the era-augmented match with probability
    about 1 − 0.908^E: 0.38 at 5 epochs, 0.61 at 10, 0.85 at 20. A false adoption tightens the
    match and costs matched-pool size, not validity; a Bonferroni level across 10 epochs would
    catch one epoch at twice nominal Type-I with probability 0.45 rather than 0.87
    (``docs/phase6_diagnostics.md`` 2026-10-01).

    Parameters
    ----------
    replicates_by_epoch
        The pseudo-event replicates of each epoch the check tests (:class:`EpochReplicate`), keyed
        by :attr:`MergedEpoch.label`. Each epoch needs at least :data:`ERA_CHECK_REPLICATE_FLOOR`
        replicates; every replicate needs τ_s = 3, windows of ``T_seconds``, exactly its epoch's
        ``n_events`` finite event windows, and between 2 and 10 × ``n_events`` finite baseline
        windows (§4.5's shortfall is allowed), at ``depth``'s feature dimension, with at least
        :data:`MIN_PERMUTATION_GROUP` distinct labelings (amendment 2026-10-01, fifth entry; this
        contract omitted the group floor; linear L4).
    plan
        The epochs the check tests, from :func:`merge_small_epochs`, in chronological order.
    c_phi
        The c §9.1 locked for Test A, which must be on the §9.1 grid unless an
        ``exploratory_reason`` is given, and is always positive and finite: at c = 0 every
        p-value is 1 and the check adopts the match from no information (seams S4).
    depth, T_seconds, B
        Test A's configuration; the registered values are the defaults (L = 5, T = 900 s,
        B = 10,000). ``T_seconds`` must equal every replicate's ``window_seconds``.
    alpha
        The K–S level, in (0, 1); registered 0.05. The rate conjunct uses its own registered α.
    seed
        The master seed; ``None`` is ``RNG_SEED``, the registered seed.
    exploratory_reason
        Required to run below the replicate floor or the B floor, at a c off the §9.1 grid, or at
        an α, L, T or seed other than the registered one; recorded in the echo.

    Returns
    -------
    EraCheckResult
        Per-epoch verdicts, the overall verdict, whether the era-augmented match is adopted,
        whether both floors were met, and whether the whole configuration was registered.

    Raises
    ------
    ProtocolViolationError
        Without an ``exploratory_reason``: if an epoch is below the replicate floor, ``B`` below
        the B floor, or α, L, T or the seed off its registered value.
    ValueError
        If the plan repeats a label; the epochs given are not exactly the plan's (so an empty plan
        is refused); a plan epoch is below :data:`MIN_EPOCH_EVENTS` (through the two-row
        minimum); an epoch has no replicates; ``alpha`` is not in (0, 1); ``c_phi`` is not
        positive and finite, or off the §9.1 grid without a reason; or a replicate breaks the
        shape, count, finiteness, τ_s, window-length or group-floor contract above.
    TypeError
        If ``exploratory_reason`` or an epoch label is not a string.

    References
    ----------
    - ``docs/pre_registration.md`` §7.8-D2 and §10, as amended 2026-10-01 (second, fourth, fifth
      and seventh entries); §4.5 (10 matched baselines per event).
    - Kolmogorov (1933), Smirnov (1948): the one-sample K–S test.
    """
    context = "§7.8-D2 era check (Test A)"
    require_prereg_permutations(B, context=context, exploratory_reason=exploratory_reason)
    if not 0.0 < alpha < 1.0:
        raise ValueError(f"alpha must lie in (0, 1); got {alpha}")
    if not (math.isfinite(c_phi) and c_phi > 0.0):
        raise ValueError(f"c_phi must be positive and finite; got {c_phi}")
    if exploratory_reason is None:
        require_prereg_c(c_phi, context=context)
        off = [
            f"{name} = {value!r} (registered {want!r})"
            for name, value, want in (
                ("alpha", alpha, DEFAULT_KS_ALPHA),
                ("depth", depth, HEADLINE_DEPTH),
                ("T_seconds", T_seconds, DEFAULT_T_SECONDS),
                ("seed", RNG_SEED if seed is None else seed, RNG_SEED),
            )
            if value != want
        ]
        if off:
            raise ProtocolViolationError(
                f"{context}: {', '.join(off)}; pass exploratory_reason to run it anyway"
            )
    if not replicates_by_epoch:
        raise ValueError("replicates_by_epoch is empty: the check needs at least one epoch")
    for epoch in replicates_by_epoch:
        if not isinstance(epoch, str):
            raise TypeError(f"epoch labels must be strings; got {epoch!r}")
    epochs = [m.label for m in plan]
    if len(set(epochs)) != len(epochs):
        raise ValueError(f"the plan repeats a label: {epochs}")
    # An empty plan, or a plan epoch below MIN_EPOCH_EVENTS, needs no guard of its own: the first
    # cannot match a non-empty mapping, and the second's replicates must have exactly that many
    # event rows, which the two-row minimum below refuses (both guards existed and could not be
    # told apart from their absence; round-4 power check).
    if set(epochs) != set(replicates_by_epoch):
        raise ValueError(
            f"the epochs given, {sorted(replicates_by_epoch)}, are not the plan's, {epochs}"
        )
    n_events = {m.label: m.n_events for m in plan}
    dim = sum(_N_CHANNELS**n for n in range(1, depth + 1))
    for epoch in epochs:
        n = len(replicates_by_epoch[epoch])
        if n == 0:
            raise ValueError(f"epoch {epoch!r} has no replicates")
        if n < ERA_CHECK_REPLICATE_FLOOR and exploratory_reason is None:
            raise ProtocolViolationError(
                f"epoch {epoch!r} has {n} replicates, below the registered floor of "
                f"{ERA_CHECK_REPLICATE_FLOOR}; pass exploratory_reason to run it anyway"
            )
        for r, rep in enumerate(replicates_by_epoch[epoch]):
            where = f"epoch {epoch!r}, replicate {r}"
            if rep.window_seconds != T_seconds:
                raise ValueError(
                    f"{where}: windows of {rep.window_seconds} s, but the check reads T_seconds = "
                    f"{T_seconds}"
                )
            if rep.sub_window_tau != SUBPATH_TAU_HEADLINE:
                raise ValueError(
                    f"{where}: features at tau_s = {rep.sub_window_tau}; the check reads Test A "
                    f"at the headline tau_s = {SUBPATH_TAU_HEADLINE}"
                )
            for side, arr in (("event", rep.event_features), ("baseline", rep.baseline_features)):
                a = np.asarray(arr)
                if a.ndim != 2 or a.shape[0] < 2 or a.shape[1] != dim:
                    raise ValueError(
                        f"{where}: {side} features must be (n >= 2, {dim}) at depth {depth}; "
                        f"got shape {a.shape}"
                    )
                if not np.all(np.isfinite(a)):
                    raise ValueError(f"{where}: non-finite {side} feature")
            n_ev, n_bl = len(rep.event_features), len(rep.baseline_features)
            if n_ev != n_events[epoch]:
                raise ValueError(
                    f"{where}: {n_ev} pseudo-events, but the epoch registers {n_events[epoch]}"
                )
            if n_bl > DEFAULT_N_BASELINE_PER_EVENT * n_ev:
                raise ValueError(
                    f"{where}: {n_bl} baselines, more than §4.5's "
                    f"{DEFAULT_N_BASELINE_PER_EVENT} per event"
                )
            if permutation_group_size(n_ev, n_bl) < MIN_PERMUTATION_GROUP:
                raise ValueError(
                    f"{where}: {permutation_group_size(n_ev, n_bl)} distinct labelings, fewer than "
                    f"{MIN_PERMUTATION_GROUP}; the K-S conjunct fails a calibrated test there. "
                    "Merge the epoch (merge_small_epochs, smallest_baselines)"
                )
    master_seed = int(RNG_SEED if seed is None else seed)
    verdicts: list[EpochVerdict] = []
    for epoch in epochs:
        replicates = replicates_by_epoch[epoch]
        # The label enters through blake2b, never hash(), which Python salts per process.
        key = int.from_bytes(hashlib.blake2b(epoch.encode(), digest_size=4).digest(), "big")
        seeds = np.random.SeedSequence([master_seed, _ERA_CHECK_SALT, key]).spawn(len(replicates))
        p_values = tuple(
            float(
                run_test_a_on_features(
                    rep.event_features,
                    rep.baseline_features,
                    depth=depth,
                    T_seconds=T_seconds,
                    c_phi=c_phi,
                    kernel="linear",
                    B=B,
                    seed=int(seeds[r].generate_state(1, dtype=np.uint32)[0]),
                    exploratory_reason=exploratory_reason,
                ).p_value
            )
            for r, rep in enumerate(replicates)
        )
        # §6.8.1/§6.8.2's rule, from its one source (review, chunk 5, reuse R3).
        rule = null_stream_rule(p_values, alpha=alpha)
        verdicts.append(
            EpochVerdict(
                epoch=epoch, p_values=p_values, ks=rule.ks, type_i=rule.rate, passed=rule.passed
            )
        )
    failing = tuple(v.epoch for v in verdicts if not v.passed)
    meets_floors = B >= B_PREREG and all(
        len(replicates_by_epoch[e]) >= ERA_CHECK_REPLICATE_FLOOR for e in epochs
    )
    registered = (
        meets_floors
        and alpha == DEFAULT_KS_ALPHA
        and depth == HEADLINE_DEPTH
        and T_seconds == DEFAULT_T_SECONDS
        and master_seed == RNG_SEED
        and float(c_phi) in LOCKED_PHI_C_GRID
    )
    return EraCheckResult(
        epochs=tuple(verdicts),
        passed=not failing,
        failing_epochs=failing,
        adopt_era_augmented_match=bool(failing),
        meets_floors=meets_floors,
        registered=registered,
        config_echo={
            "c_phi": c_phi,
            "depth": depth,
            "T_seconds": T_seconds,
            "B": B,
            "alpha": alpha,
            "seed": master_seed,
            "sub_window_tau": SUBPATH_TAU_HEADLINE,
            "plan": [[list(m.members), m.n_events] for m in plan],
            "n_replicates_by_epoch": {e: len(replicates_by_epoch[e]) for e in epochs},
            "exploratory_reason": exploratory_reason,
        },
    )


def synthetic_epoch_replicates(
    *,
    era_scales: Sequence[float],
    n_replicates: int,
    baseline_era_weights: Sequence[float] | None = None,
    m_events: int = 40,
    n_baseline_per_event: int = 5,
    T_seconds: int = 300,
    n_eggs: int = 10,
    depth: int = HEADLINE_DEPTH,
    sub_window_tau: int = SUBPATH_TAU_HEADLINE,
    seed: int | None = None,
) -> dict[str, list[EpochReplicate]]:
    """Null pseudo-event replicates per synthetic epoch, for testing :func:`run_era_check`.

    Epoch ``e``'s pseudo-events are null windows at ``era_scales[e]``'s per-egg variance scale.
    With ``baseline_era_weights`` ``None`` the baselines come from the same epoch — the matched
    regime, where the null holds within each epoch; otherwise each baseline's era is drawn from the
    weights — a planted era imbalance inside the epoch's sets, the regime the check must fail.
    Each epoch registers ``m_events`` events, so its :class:`MergedEpoch` for
    :func:`run_era_check` is ``MergedEpoch(("epoch_<e>",), m_events)``.
    """
    n_eras = len(era_scales)
    if n_eras < 1 or any(s <= 0.0 for s in era_scales):
        raise ValueError(f"era_scales must be non-empty and positive; got {list(era_scales)}")
    if baseline_era_weights is not None and len(baseline_era_weights) != n_eras:
        raise ValueError("baseline_era_weights must match len(era_scales)")
    if n_replicates < 1:
        raise ValueError(f"n_replicates must be >= 1; got {n_replicates}")
    master_seed = int(RNG_SEED if seed is None else seed)
    spec = _EraReplicateSpec(
        master_seed=master_seed,
        replicate=0,
        m_events=m_events,
        n_baseline_per_event=n_baseline_per_event,
        T_seconds=T_seconds,
        n_eggs=n_eggs,
        depth=depth,
        sub_window_tau=sub_window_tau,
        c_phi=1.0,
        B=1,
        era_scales=tuple(float(x) for x in era_scales),
        event_era_weights=(1.0,) * n_eras,
        baseline_era_weights=tuple(float(w) for w in (baseline_era_weights or (1.0,) * n_eras)),
        era_local_blocks=baseline_era_weights is None,
    )
    out: dict[str, list[EpochReplicate]] = {}
    m, k = m_events, n_baseline_per_event
    for era in range(n_eras):
        reps: list[EpochReplicate] = []
        for r in range(n_replicates):
            assign_seq, ev_seq, bl_seq = np.random.SeedSequence(
                [master_seed, _ERA_CHECK_SALT, era, r]
            ).spawn(3)
            event_eras = np.full(m, era, dtype=np.int64)
            if baseline_era_weights is None:
                baseline_eras = np.full(m * k, era, dtype=np.int64)
            else:
                baseline_eras = _draw_eras(
                    np.random.default_rng(assign_seq), m * k, spec.baseline_era_weights
                )
            reps.append(
                EpochReplicate(
                    event_features=_era_window_features(
                        eras=event_eras, spec=spec, seed_seq=ev_seq
                    ),
                    baseline_features=_era_window_features(
                        eras=baseline_eras, spec=spec, seed_seq=bl_seq
                    ),
                    sub_window_tau=sub_window_tau,
                    window_seconds=T_seconds,
                )
            )
        out[f"epoch_{era}"] = reps
    return out
