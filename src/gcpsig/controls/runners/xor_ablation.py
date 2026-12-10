"""§6.8.4 XOR-ablation runner.

Implements the directional half of ``docs/pre_registration.md`` §6.8.4:
verify that Test B (level-decomposed MMD) detects the mechanism each
synthetic substrate carries — marginal bias in level-1, temporal
correlation in level-2 or above. Two substrates feed a per-simulation
Test B; each substrate's rejection rate must clear
``rejection_rate_threshold`` (default 0.80) for the control to pass.

Substrates (per pre-registration §6.8.4):

* **(i) Pure marginal bias** —
  :class:`gcpsig.controls.synthetic.MarginalBiasGenerator` (event
  paths) vs :class:`gcpsig.controls.synthetic.BinomialNullGenerator`
  (baselines). The event sample carries a per-trial mean shift; the
  cumulative-summed network path therefore drifts away from zero.
  Directional claim: **level-1 of Test B rejects** at α (unadjusted
  per-level p-value < α).
* **(ii) Pure temporal correlation** —
  :class:`gcpsig.controls.synthetic.TemporalCorrelationGenerator`
  (event paths) vs ``BinomialNullGenerator`` (baselines). The event
  sample is a stationary AR(1) with matched first two moments and no
  mean drift, so its level-1 mean is the null's. Directional claim:
  **at least one of levels 2 through ``depth`` rejects** at α (``min``
  of those unadjusted per-level p-values < α). Its level-1 rejection
  rate is also computed and **reported, gating nothing** (amendment
  2026-09-26, sixth entry).

Why only directional claims
---------------------------
§6.8 item 4's criterion is directional; the two symmetric *null* clauses ("level-1 null on (ii)",
"level-2+ null on (i)") were removed from it by amendment 2026-07-07. Only one of the two
recorded reasons holds:

* **Level-2+ null on (i) genuinely fails.** Lead-lag couples time and value coordinates, so a
  marginal bias shows up at every signature level.
* **Level-1 null on (ii) does not fail.** The recorded reason was that cumsum-AR(1)'s level-1
  variance grows like ``T · (1 + ρ) / (1 − ρ)`` and "level-1 MMD can reject". The inflation is
  real (about 3× at ρ = 0.5, T = 900), but Test B's kernel is linear, so level-1 MMD² estimates
  only the squared mean difference, which the mean-matched generator does not have. That is in
  expectation; the statistic itself reads spreads, and its permutation test reads only the mean
  at equal group sizes, the registered 20 + 20 (amendment 2026-09-27; at 4:40 it rejected level 1
  at 0.13–0.16). The measured level-1 rate on (ii) sits at α (0.03–0.09, flat from 20 + 20 to
  320 + 320 windows). It is construction-invariant too: level 1 of the §5.1 feature is the
  whole-window level-1 block divided by m (exact in ℝ; in float64 an exact tie of the level-1
  statistic can fall either side, see below). Hence the owner's choice: correct the record and
  report the rate, keeping the rule directional (amendment 2026-09-26, sixth entry; review,
  chunk 3, C1/C3; ``docs/phase6_diagnostics.md`` 2026-09-26, third entry).

§7.6's level-share cuts are not this runner's business. The 60 % / 40 % rule this docstring
named was superseded twice (§7.6 now reads a correlation locus and a directional locus); the
§6.8.4 verdict is what licenses §7.6 to be applied at all.

The verdict does not depend on c
--------------------------------
φ-scaling multiplies level n's features by cⁿ, and a per-level permutation p-value is invariant
to a rescaling of that level's features: the linear-kernel statistic and its permutation
distribution both scale by c²ⁿ, and the RBF bandwidth, set by the median heuristic, rescales with
them. The pass criterion reads only those unadjusted per-level p-values, so in ℝ ``c_phi`` cannot
move the verdict.

In float64 that holds bit-exactly for c a power of two at which no level under- or overflows,
every power of two on the §9.1 grid, the selected 0.5 included; at c = 2⁻³⁰⁰, which this runner
accepts, levels ≥ 2 underflow to zero and (ii) fails, so the verdict's driver refuses a c off the
grid (amendment 2026-10-22, third entry; the ``scripts/`` round, chunk 3, lens 8, L5). At other c,
Test B's exact ``perm >= obs`` count meets exact-in-ℝ ties. At level 1 the statistic sits on the
integer trial-sum lattice, with about 1.3 tied permutations per Test B at the registered geometry,
and a rescaling that is not a power of two changes the rounding that breaks each tie. So c = 1.5
and 3 each moved 1 of 320 p-values by one count, and no verdict. The whole-window against sub-path
comparison is the same effect, since its factor is 1/m (amendment 2026-09-27, second entry;
``docs/phase6_diagnostics.md`` 2026-09-27, second entry; review, chunk 3, linear L1: this read
"cannot move the verdict" unqualified).

Measured 2026-09-25 on identical draws at c ∈ {0.25, 0.5, 1, 1.5, 3}: the unadjusted
per-level p-values were equal in all 12 runs, while the FWER-adjusted p-values and the level
shares — which §6.8.4 does not read — changed with c (``docs/phase6_diagnostics.md`` 2026-09-25,
second entry). So §6.8.4 names no c (amendment 2026-09-25, eighth entry; the owner's decision), and
``test_the_verdict_does_not_depend_on_c`` shows the adjusted p-values move with c, and
``test_the_verdict_reads_only_the_unadjusted_p_values`` pins the invariance structurally: a
criterion that came to read any other Test-B field — the adjusted p-values, the shares — errors,
and the question would reopen. (This said the first test alone caught a share-reading criterion;
one survived it, review, chunk 3, C4.)

Threshold, geometry and magnitudes
----------------------------------
The pass rule is registered: each substrate's rate at least 0.80 over at least 400 simulations
(§6.8 item 4 and Appendix A, amendment 2026-09-26, fifth entry), a simulation counting as a
detection when the level's unadjusted p-value is below α = 0.05 (seventh entry). 0.80 matches
§6.8.3's power floor, and the 400 is the resolution floor the eighth entry of 2026-09-25 derived
from it.

The fifth entry of 2026-09-26 also registers the geometry — N_cal = 30 eggs, 20 + 20 windows, T* = 900 s, L* = 5,
τ_s* = 3 s, B = 10,000 — which the defaults below carry and the lock-in gate audits. It also
registers the magnitude *rule*: each substrate at the smallest point of a quarter-octave grid
whose rate reaches 0.90 (the grid was factor-2 until amendment 2026-09-28, third entry), the rate
estimated from 2,400 simulations over six seeds apart from the edge run's and the verdict's (the
basis since amendment 2026-10-01; it was one n = 400 run, whose draw put substrate (i) one step
above its edge). :data:`DEFAULT_MARGINAL_BIAS_P_OFFSET` and :data:`DEFAULT_AR_RHO` are the
registered values the rule selected, grid points k = 31 and k = 11 (``docs/phase6_diagnostics.md``
2026-10-01). They were the grids' tops until then, where the check was saturated: every level
rejected, and a pipeline reading the wrong level passed too (2026-09-26, second entry). The
factor-2 grid's own selection was saturated as well: at it, levels 2 and 3 rejected substrate (i)
at 0.99 (2026-09-28, fourth entry).

References
----------
- Romano, J. P. (1990). On the behavior of randomization tests without a group invariance
  assumption. *Journal of the American Statistical Association* 85(411), 686–692; and Chung, E. &
  Romano, J. P. (2013). Exact and asymptotically robust permutation tests. *Annals of Statistics*
  41(2), 484–507. Why the level-1 permutation test holds its size on substrate (ii), whose spreads
  differ between events and baselines: the 20 + 20 windows are equal in size, and at unequal sizes
  it does not, as ``docs/phase6_diagnostics.md`` 2026-09-27 measured (0.130–0.160 at 4:40,
  0.000–0.010 at 40:4). Cited by the ``scripts/`` round, chunk 3, lens 6.
- ``docs/pre_registration.md`` §6.8.4, §7.6, §10 (contingencies).
- ``docs/phase3_diagnostics.md`` (Test B level mechanisms).
- ``docs/phase6_diagnostics.md`` (this commit's design notes and
  §7.6 recalibration flag).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.controls.calibration_utils import replicates_for_cut
from gcpsig.controls.runners._verdict import VerdictPayload, write_verdict
from gcpsig.controls.runners.event_set_calibration import DEFAULT_N_CAL, DEFAULT_T_SECONDS
from gcpsig.controls.runners.power_sweep import _synthetic_network_path, _windows_from_trial_sums
from gcpsig.controls.runners.uniformity import _control_id_int
from gcpsig.controls.synthetic import (
    BinomialNullGenerator,
    MarginalBiasGenerator,
    TemporalCorrelationGenerator,
    TrialSumGenerator,
)
from gcpsig.mmd.permutation import B_PREREG
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.paths.polynomial_feature import (
    FEATURE_FORM_IISIGNATURE,
    FEATURE_FORM_POLYNOMIAL,
    feature_form_echo,
    require_feature_form,
    stack_features,
)
from gcpsig.paths.signature import HEADLINE_DEPTH
from gcpsig.supervised.test_b import run_test_b, run_test_b_on_features

#: Verdict identifier per ``docs/pre_registration.md`` §6.8.4.
CONTROL_ID: Final[str] = "§6.8.4"

#: The form this harness computes the §5.1 feature in (amendment 2026-12-10, sixth entry): the
#: exact polynomial form, since its substrates are drawn in memory. A harness whose check against
#: iisignature fails computes it through iisignature, and this is where that is set.
DEFAULT_FEATURE_FORM: Final[str] = FEATURE_FORM_POLYNOMIAL

#: Default rejection-rate threshold for each substrate's directional
#: claim. Symmetric with :data:`gcpsig.controls.runners.power_sweep.DEFAULT_TARGET_POWER`.
DEFAULT_REJECTION_RATE_THRESHOLD: Final[float] = 0.80

#: Simulations per substrate: the resolution rule's floor for a rate judged against the 0.80
#: threshold (amendment 2026-09-25, eighth entry), which the lock-in gate enforces. It was 200.
DEFAULT_N_SIMULATIONS: Final[int] = replicates_for_cut(DEFAULT_REJECTION_RATE_THRESHOLD)

#: The per-simulation α a level "detects" at: 0.05 on each level's unadjusted p-value, registered
#: in §6.8 item 4 and Appendix A (amendment 2026-09-26, seventh entry). The gate audited this default
#: as registered before anything registered it; on identical draws it moves (i) across both the
#: 0.80 pass line and the 0.90 edge line (review, chunk 3, I2).
DEFAULT_ALPHA: Final[float] = 0.05

#: Eggs per window: N_cal (§6.8.7), the registered §6.8.4 geometry (amendment 2026-09-26, fifth
#: entry). It was ``power_sweep.DEFAULT_N_EGGS_PER_WINDOW`` (5), a geometry nothing registered.
DEFAULT_N_EGGS_PER_WINDOW: Final[int] = DEFAULT_N_CAL

#: Event and baseline windows per simulation: the registered 20 + 20 (same entry).
DEFAULT_N_EVENT_PATHS: Final[int] = 20
DEFAULT_N_BASELINE_PATHS: Final[int] = 20

#: The §6.8.4 magnitude grids (§6.8 item 4 and Appendix A; amendment 2026-09-26, fifth entry,
#: quarter-octave since 2026-09-28, third entry): (i) the bias offset on
#: {MAGNITUDE_GRID_TOP_P_OFFSET·2^(−k/4)}, (ii) the AR coefficient on
#: {MAGNITUDE_GRID_TOP_AR_RHO·2^(−k/4)}. They are kept apart from the defaults below, which the
#: edge run's selection replaces, so registering the selection cannot move the grid it was read
#: from.
MAGNITUDE_GRID_TOP_P_OFFSET: Final[float] = 0.05
MAGNITUDE_GRID_TOP_AR_RHO: Final[float] = 0.5
MAGNITUDE_GRID_STEPS_PER_OCTAVE: Final[int] = 4

#: The grid points the rule selected (§6.8 item 4 and Appendix A; amendment 2026-10-01): the
#: smallest whose rate, estimated from 2,400 simulations, reaches 0.90 — (i) 0.920 at k = 31 with
#: 0.802 one step down; (ii) 0.960 at k = 11 with 0.885 one step down (``docs/phase6_diagnostics.md``
#: 2026-10-01). Stored as grid indices, so the values are the grid's own floats, bit for bit.
REGISTERED_K_P_OFFSET: Final[int] = 31
REGISTERED_K_AR_RHO: Final[int] = 11

#: The registered substrate-(i) Bernoulli-rate offset, 2.323×10⁻⁴: level 1 detects it at 0.920,
#: and a pipeline reading level 2 detects it at 0.560 and level 3 at 0.770, both under the 0.80
#: pass line (2026-10-01). It was the grid's top, 0.05, until then, where every level rejected.
DEFAULT_MARGINAL_BIAS_P_OFFSET: Final[float] = MAGNITUDE_GRID_TOP_P_OFFSET / 2.0 ** (
    REGISTERED_K_P_OFFSET / MAGNITUDE_GRID_STEPS_PER_OCTAVE
)

#: The registered substrate-(ii) AR(1) lag-1 coefficient, 7.433×10⁻²: the smallest over levels 2..5
#: detects it at 0.960, and a pipeline reading level 1 at 0.046 (2026-10-01). It was the grid's
#: top, 0.5, until then.
DEFAULT_AR_RHO: Final[float] = MAGNITUDE_GRID_TOP_AR_RHO / 2.0 ** (
    REGISTERED_K_AR_RHO / MAGNITUDE_GRID_STEPS_PER_OCTAVE
)

_SUBSTRATE_INDEX_MARGINAL_BIAS: Final[int] = 0
_SUBSTRATE_INDEX_TEMPORAL_CORR: Final[int] = 1


# ---------------------------------------------------------------------------
# Result bundle
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class XorAblationResult:
    """Output of :func:`run_xor_ablation`.

    Attributes
    ----------
    control_id
        Pre-registration section identifier (``"§6.8.4"``).
    marginal_bias_level_1_rejection_rate
        Fraction of ``n_simulations`` for which Test B's unadjusted
        level-1 p-value was ``< alpha`` on substrate (i).
    temporal_correlation_higher_levels_rejection_rate
        Fraction of ``n_simulations`` for which the minimum
        unadjusted level p-value across levels ``2..depth`` was
        ``< alpha`` on substrate (ii).
    temporal_correlation_level_1_rejection_rate
        Fraction for which substrate (ii)'s unadjusted level-1 p-value was
        ``< alpha``: **reported, gating nothing**. Expected near α at the
        registered equal group sizes, since the generator matches the null's mean
        and Test B's linear level-1 test then reads only means (amendments
        2026-09-26, sixth entry, and 2026-09-27).
    marginal_bias_passed
        ``True`` iff the substrate-(i) rate ≥ ``rejection_rate_threshold``.
    temporal_correlation_passed
        ``True`` iff the substrate-(ii) rate ≥ ``rejection_rate_threshold``.
    passed
        ``True`` iff both substrate verdicts pass.
    n_simulations
        Number of Test B invocations per substrate.
    alpha
        Per-simulation rejection threshold.
    marginal_bias_p_offset, ar_rho
        Substrate-strength parameters echoed for audit.
    criterion
        Audit dict for the verdict JSON; includes failure reasons
        and the substrate rejection rates / pass thresholds.
    config_echo
        Every keyword argument the runner saw.
    """

    control_id: str
    marginal_bias_level_1_rejection_rate: float
    temporal_correlation_higher_levels_rejection_rate: float
    temporal_correlation_level_1_rejection_rate: float
    marginal_bias_passed: bool
    temporal_correlation_passed: bool
    passed: bool
    n_simulations: int
    alpha: float
    marginal_bias_p_offset: float
    ar_rho: float
    criterion: Mapping[str, Any]
    config_echo: Mapping[str, Any]


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def run_xor_ablation(
    *,
    c_phi: float,
    depth: int = HEADLINE_DEPTH,
    T_seconds: int = DEFAULT_T_SECONDS,  # noqa: N803 — pre-reg symbol
    n_simulations: int = DEFAULT_N_SIMULATIONS,
    B: int = B_PREREG,  # noqa: N803 — pre-reg symbol
    n_event_paths: int = DEFAULT_N_EVENT_PATHS,
    n_baseline_paths: int = DEFAULT_N_BASELINE_PATHS,
    marginal_bias_p_offset: float = DEFAULT_MARGINAL_BIAS_P_OFFSET,
    ar_rho: float = DEFAULT_AR_RHO,
    n_eggs_per_window: int = DEFAULT_N_EGGS_PER_WINDOW,
    alpha: float = DEFAULT_ALPHA,
    rejection_rate_threshold: float = DEFAULT_REJECTION_RATE_THRESHOLD,
    seed: int | None = None,
    sub_window_tau: int | None = SUBPATH_TAU_HEADLINE,
    feature_form: str = DEFAULT_FEATURE_FORM,
) -> XorAblationResult:
    """Run the §6.8.4 XOR-ablation control.

    ``feature_form`` is the form the §5.1 sub-path feature is computed in
    (:func:`gcpsig.paths.polynomial_feature.stack_features`; amendment 2026-12-10, sixth entry),
    echoed with the map's digest. It moves no draw, and the whole-window construction
    (``sub_window_tau=None``) goes through iisignature whatever it asks.

    Parameters
    ----------
    c_phi
        φ-scaling parameter to apply in Test B. Required as an argument, but §6.8.4 names no c:
        the verdict reads only Test B's unadjusted per-level p-values (module docstring, "The
        verdict does not depend on c"). This said the runner "depends on the §9.1 selection",
        which the owner's 2026-09-25 decision rejected (review, chunk 3, linear L3).
    depth, T_seconds, B, n_event_paths, n_baseline_paths, n_eggs_per_window
        Test B configuration; see
        :func:`gcpsig.supervised.test_b.run_test_b`. The defaults are the
        registered geometry (amendment 2026-09-26, fifth entry): L = 5,
        T = 900 s, B = 10,000, 20 + 20 windows of N_cal = 30 eggs.
    n_simulations
        Per-substrate Test B invocation count.
    marginal_bias_p_offset
        Bernoulli-rate offset for substrate (i). Default
        :data:`DEFAULT_MARGINAL_BIAS_P_OFFSET`, the registered value
        (amendment 2026-10-01).
    ar_rho
        Lag-1 autocorrelation for substrate (ii). Default
        :data:`DEFAULT_AR_RHO`, the registered value (same entry).
    alpha
        Per-simulation rejection threshold against Test B's
        unadjusted per-level p-values.
    rejection_rate_threshold
        Per-substrate pass criterion. Default
        :data:`DEFAULT_REJECTION_RATE_THRESHOLD`.
    seed
        Master integer seed; defaults to :data:`gcpsig.config.RNG_SEED`.
    sub_window_tau
        §5.1's sub-window length τ_s in seconds; the default is the registered τ_s* = 3 s, the
        confirmatory construction. ``None`` runs the whole-window m = 1 echo, which §5.1 gives no
        confirmatory role. The lock-in gate audits τ_s = 3 and refuses any other value, ``None``
        included.

    Returns
    -------
    XorAblationResult

    Raises
    ------
    ValueError
        On a non-finite or non-positive ``c_phi``, ``n_simulations < 1``, fewer than 2 event or baseline windows,
        an out-of-range ``alpha`` / threshold, or a magnitude its generator refuses
        (``marginal_bias_p_offset`` outside [−0.5, 0.5], ``ar_rho`` outside (−1, 1)) — all before
        any Test B runs.
    """
    require_feature_form(feature_form)
    if not np.isfinite(c_phi) or c_phi <= 0:
        # §6.8.4 names no c because its verdict is invariant to finite c > 0, where φ_n = cⁿ only
        # rescales each level. A non-finite c made every level's p-value the floor, and the
        # control passed on substrates carrying nothing, where the gate, which audits no c, could
        # not see it (review, chunk 3, I1). At c = 0 every level's statistic is 0, and the control
        # failed on substrates carrying the effect, a FAIL the gate would read as demoting
        # Outcomes 1, 4, 6 and 12 (the scripts/ round, chunk 3, lens 3, I3). Far below 1 a level
        # underflows the same way (levels >= 2 at c = 2**-300), so the verdict's driver refuses a
        # c off the §9.1 grid (amendment 2026-10-22, third entry).
        raise ValueError(f"c_phi must be finite and positive; got {c_phi}")
    if n_simulations < 1:
        raise ValueError(f"n_simulations must be >= 1; got {n_simulations}")
    if n_event_paths < 2 or n_baseline_paths < 2:
        raise ValueError("n_event_paths and n_baseline_paths must each be >= 2")
    if not 0.0 < alpha < 1.0:
        raise ValueError(f"alpha must lie in (0, 1); got {alpha}")
    if not 0.0 < rejection_rate_threshold <= 1.0:
        raise ValueError(
            f"rejection_rate_threshold must lie in (0, 1]; got {rejection_rate_threshold}"
        )

    # Both substrates' generators are built before either Test-B loop, so an out-of-range
    # ``ar_rho`` is refused before substrate (i)'s ``n_simulations`` runs rather than after them
    # (review, chunk 3, linear L5; round 3's I6 shape, fixed then for ``uniformity`` only).
    mb_generator = MarginalBiasGenerator(p_offset=marginal_bias_p_offset)
    tc_generator = TemporalCorrelationGenerator(rho=ar_rho)
    master_seed = int(RNG_SEED if seed is None else seed)
    control_salt = _control_id_int(CONTROL_ID)

    mb_rate, _ = _run_substrate(
        substrate_index=_SUBSTRATE_INDEX_MARGINAL_BIAS,
        event_generator=mb_generator,
        baseline_generator=BinomialNullGenerator(),
        is_marginal_bias=True,
        c_phi=c_phi,
        depth=depth,
        T_seconds=T_seconds,
        B=B,
        n_event_paths=n_event_paths,
        n_baseline_paths=n_baseline_paths,
        n_eggs_per_window=n_eggs_per_window,
        n_simulations=n_simulations,
        alpha=alpha,
        master_seed=master_seed,
        control_salt=control_salt,
        sub_window_tau=sub_window_tau,
        feature_form=feature_form,
    )
    tc_rate, tc_level_1_rate = _run_substrate(
        substrate_index=_SUBSTRATE_INDEX_TEMPORAL_CORR,
        event_generator=tc_generator,
        baseline_generator=BinomialNullGenerator(),
        is_marginal_bias=False,
        c_phi=c_phi,
        depth=depth,
        T_seconds=T_seconds,
        B=B,
        n_event_paths=n_event_paths,
        n_baseline_paths=n_baseline_paths,
        n_eggs_per_window=n_eggs_per_window,
        n_simulations=n_simulations,
        alpha=alpha,
        master_seed=master_seed,
        control_salt=control_salt,
        sub_window_tau=sub_window_tau,
        feature_form=feature_form,
    )

    mb_passed, tc_passed, overall, reasons = _xor_verdict(
        marginal_bias_rate=mb_rate,
        temporal_correlation_rate=tc_rate,
        rejection_rate_threshold=rejection_rate_threshold,
    )

    config_echo: dict[str, Any] = {
        "c_phi": float(c_phi),
        "depth": int(depth),
        "T_seconds": int(T_seconds),
        "n_simulations": int(n_simulations),
        "B": int(B),
        "n_event_paths": int(n_event_paths),
        "n_baseline_paths": int(n_baseline_paths),
        "n_eggs_per_window": int(n_eggs_per_window),
        "marginal_bias_p_offset": float(marginal_bias_p_offset),
        "ar_rho": float(ar_rho),
        "alpha": float(alpha),
        "rejection_rate_threshold": float(rejection_rate_threshold),
        "seed": master_seed,
        "sub_window_tau": None if sub_window_tau is None else int(sub_window_tau),
        "construction": (
            "whole-window (m=1 echo)"
            if sub_window_tau is None
            else f"sub-path expected signature (tau_s={sub_window_tau}s; amendment 2026-07-11)"
        ),
        # The form the sub-path feature was computed in and the map's digest (amendment
        # 2026-12-10, sixth entry): the gate refuses a verdict without them or at another digest.
        **feature_form_echo(feature_form, tau=sub_window_tau),
    }
    criterion: dict[str, Any] = {
        "name": f"{CONTROL_ID} XOR-ablation directional check",
        "rules": {
            "substrate_i_marginal_bias": (
                "level-1 unadjusted p-value < alpha; rate across "
                "n_simulations must be >= rejection_rate_threshold"
            ),
            "substrate_ii_temporal_correlation": (
                "min over levels 2..depth of unadjusted p-values "
                "< alpha; rate across n_simulations must be >= "
                "rejection_rate_threshold"
            ),
        },
        "alpha": float(alpha),
        "rejection_rate_threshold": float(rejection_rate_threshold),
        "marginal_bias": {
            "substrate": "MarginalBiasGenerator vs BinomialNullGenerator",
            "p_offset": float(marginal_bias_p_offset),
            "rejection_rate": float(mb_rate),
            "passed": bool(mb_passed),
        },
        "temporal_correlation": {
            "substrate": "TemporalCorrelationGenerator vs BinomialNullGenerator",
            "rho": float(ar_rho),
            "rejection_rate": float(tc_rate),
            "passed": bool(tc_passed),
            # Reported, gating nothing (amendment 2026-09-26, sixth entry).
            "level_1_rejection_rate": float(tc_level_1_rate),
        },
        "passed": bool(overall),
        "failure_reasons": list(reasons),
        "config": config_echo,
        "scope_note": (
            "This control verifies §6.8 item 4's directional criterion — "
            "substrate (i) detected at level 1, substrate (ii) detected at "
            "level >= 2. The symmetric null clauses were removed from the "
            "criterion by amendment 2026-07-07; substrate (ii)'s level-1 "
            "rejection rate is reported and gates nothing (amendment "
            "2026-09-26, sixth entry)."
        ),
    }

    return XorAblationResult(
        control_id=CONTROL_ID,
        marginal_bias_level_1_rejection_rate=float(mb_rate),
        temporal_correlation_higher_levels_rejection_rate=float(tc_rate),
        temporal_correlation_level_1_rejection_rate=float(tc_level_1_rate),
        marginal_bias_passed=bool(mb_passed),
        temporal_correlation_passed=bool(tc_passed),
        passed=bool(overall),
        n_simulations=int(n_simulations),
        alpha=float(alpha),
        marginal_bias_p_offset=float(marginal_bias_p_offset),
        ar_rho=float(ar_rho),
        criterion=criterion,
        config_echo=config_echo,
    )


# ---------------------------------------------------------------------------
# Verdict writer
# ---------------------------------------------------------------------------


def write_xor_ablation_verdict(
    result: XorAblationResult,
    path: Path,
    *,
    allow_overwrite: bool = False,
    notes: str = "",
    git_commit: str | None = None,
    timestamp: Any = None,
    repo_root: Path | None = None,
) -> VerdictPayload:
    """Persist an :class:`XorAblationResult` to a verdict JSON file.

    Thin wrapper around
    :func:`gcpsig.controls.runners._verdict.write_verdict` with the
    §6.8.4 control identifier.
    """
    return write_verdict(
        result,
        path,
        control_id=CONTROL_ID,
        notes=notes,
        allow_overwrite=allow_overwrite,
        git_commit=git_commit,
        timestamp=timestamp,
        repo_root=repo_root,
    )


# ---------------------------------------------------------------------------
# Internal: per-substrate simulation loop
# ---------------------------------------------------------------------------


def _substrate_rejected(
    level_p_values_unadjusted: Mapping[int, float],
    *,
    is_marginal_bias: bool,
    depth: int,
    alpha: float,
) -> bool:
    """Whether one Test-B result counts as a rejection for its substrate.

    This asymmetry **is** the ablation. Substrate (i), a marginal bias, is visible at
    level 1 and is read there. Substrate (ii), a temporal correlation, has the null's
    level-1 mean by construction, and at the registered equal group sizes Test B's
    linear level-1 test reads only means, so (ii) is read on levels 2..``depth`` only:
    including level 1 there would let a level that is blind to (ii) count toward its
    detection. The two are the loci the level decomposition must separate; they are not
    an XOR contrast. A deterministic mask erases both if the mechanism acts before it
    and keeps both if after (amendment 2026-09-27; ``docs/phase6_diagnostics.md``
    2026-09-17 and 2026-09-27). This called (ii) what XOR "leaves standing", and before
    that "an XOR-cancelling structure" (review, chunk 3, C6 and conformance F1).

    Extracted from :func:`_run_substrate` verbatim so the rule can be exercised on
    p-value maps chosen by a test. It previously lived inline, reachable only by
    running the full control, and the mutation campaign found that widening the
    range to ``range(1, depth + 1)`` — which destroys the ablation's logic — was
    not caught by any test. See ``docs/test_provenance_audit.md`` §3.7, §10.

    Pure extraction: same expressions, same comparison, same order.
    """
    if is_marginal_bias:
        return level_p_values_unadjusted[1] < alpha
    higher_levels = [level_p_values_unadjusted[n] for n in range(2, depth + 1)]
    return min(higher_levels) < alpha


def _exploratory_reason(B: int) -> str | None:  # noqa: N803 — pre-reg symbol
    """Return Test B's permutation-floor label: ``None`` at the locked B.

    §6.8 item 4 is a registered pass rule at B = 10,000 whose failure demotes 1, 4, 6 and 12, so a
    run at the locked B is not labelled exploratory. Both Test-B calls passed a constant reason
    ("shape comparison, not a verdict"), which mislabelled a registered run (review, chunk 3, C7).
    The guard cannot raise from here at any B — at B ≥ 10,000 it has nothing to refuse — so the
    floor's enforcement is the lock-in gate's B audit, which refuses a §6.8.4 verdict echoing any B
    other than 10,000 (seams S4).
    """
    if B >= B_PREREG:
        return None
    return f"{CONTROL_ID} XOR ablation at B = {B}: the lock-in gate refuses its verdict"


def _run_substrate(
    *,
    substrate_index: int,
    event_generator: TrialSumGenerator,
    baseline_generator: TrialSumGenerator,
    is_marginal_bias: bool,
    c_phi: float,
    depth: int,
    T_seconds: int,  # noqa: N803
    B: int,  # noqa: N803
    n_event_paths: int,
    n_baseline_paths: int,
    n_eggs_per_window: int,
    n_simulations: int,
    alpha: float,
    master_seed: int,
    control_salt: int,
    sub_window_tau: int | None,
    feature_form: str = FEATURE_FORM_IISIGNATURE,
) -> tuple[float, float]:
    """Run ``n_simulations`` Test B invocations on one substrate.

    For substrate (i) (``is_marginal_bias=True``), the directional
    rejection criterion is ``level_p_values_unadjusted[1] < alpha``.
    For substrate (ii), it's ``min(level_p_values_unadjusted[n] for
    n in 2..depth) < alpha``.

    Returns the directional rejection rate and the level-1 rejection rate
    (``level_p_values_unadjusted[1] < alpha``), the second reported for (ii) and
    gating nothing (amendment 2026-09-26, sixth entry).
    """
    n_rejected = 0
    n_level_1 = 0
    for sim_index in range(n_simulations):
        cell_seq = _seed_for_substrate_sim(
            master_seed=master_seed,
            control_salt=control_salt,
            substrate_index=substrate_index,
            sim_index=sim_index,
        )
        event_seq, baseline_seq, test_b_seq = cell_seq.spawn(3)
        test_b_seed = int(test_b_seq.generate_state(1, dtype=np.uint32)[0])
        if sub_window_tau is None:
            # Whole-window (m = 1) construction — the §5.1 descriptive echo.
            result = run_test_b(
                _generate_substrate_paths(
                    generator=event_generator,
                    n_paths=n_event_paths,
                    T_seconds=T_seconds,
                    n_eggs_per_window=n_eggs_per_window,
                    seed_seq=event_seq,
                ),
                _generate_substrate_paths(
                    generator=baseline_generator,
                    n_paths=n_baseline_paths,
                    T_seconds=T_seconds,
                    n_eggs_per_window=n_eggs_per_window,
                    seed_seq=baseline_seq,
                ),
                depth=depth,
                T_seconds=T_seconds,
                c_phi=c_phi,
                B=B,
                # XOR-ablation CONTROL: re-runs Test B on two synthetic substrates, a
                # marginal bias (level 1) and a temporal correlation (levels >= 2). No XOR is
                # computed anywhere in this module; the ablation is in the *choice of
                # substrate*, and what it demonstrates is that the level decomposition
                # separates the two. A mask would not tell them apart: it erases both if the
                # mechanism acts before it and keeps both if after (amendment 2026-09-27;
                # this said XOR cancels one and preserves the other). An earlier version of
                # this comment also claimed an "XOR-on vs XOR-off" toggle that does not exist
                # (audit §3.7).
                # Test B's B floor applies: only a run below B = 10,000 is exempt, and the
                # lock-in gate refuses that run's verdict (_exploratory_reason).
                exploratory_reason=_exploratory_reason(B),
                seed=test_b_seed,
            )
        else:
            # §5.1 sub-path expected-signature construction (amendment 2026-07-11).
            result = run_test_b_on_features(
                _generate_substrate_features(
                    generator=event_generator,
                    n_paths=n_event_paths,
                    T_seconds=T_seconds,
                    n_eggs_per_window=n_eggs_per_window,
                    seed_seq=event_seq,
                    tau=sub_window_tau,
                    depth=depth,
                    feature_form=feature_form,
                ),
                _generate_substrate_features(
                    generator=baseline_generator,
                    n_paths=n_baseline_paths,
                    T_seconds=T_seconds,
                    n_eggs_per_window=n_eggs_per_window,
                    seed_seq=baseline_seq,
                    tau=sub_window_tau,
                    depth=depth,
                    feature_form=feature_form,
                ),
                depth=depth,
                T_seconds=T_seconds,
                c_phi=c_phi,
                B=B,
                # Same control, sub-window (m > 1) construction — see the sibling call.
                exploratory_reason=_exploratory_reason(B),
                seed=test_b_seed,
            )
        if _substrate_rejected(
            result.level_p_values_unadjusted,
            is_marginal_bias=is_marginal_bias,
            depth=depth,
            alpha=alpha,
        ):
            n_rejected += 1
        if result.level_p_values_unadjusted[1] < alpha:
            n_level_1 += 1
    return n_rejected / n_simulations, n_level_1 / n_simulations


def _generate_substrate_paths(
    *,
    generator: TrialSumGenerator,
    n_paths: int,
    T_seconds: int,  # noqa: N803
    n_eggs_per_window: int,
    seed_seq: np.random.SeedSequence,
) -> list[npt.NDArray[np.float64]]:
    """Draw ``n_paths`` network paths from ``generator``.

    Generic counterpart to
    :func:`gcpsig.controls.runners.power_sweep._generate_paths`,
    which draws from its own fixed set of injection generators (keyed by
    injection name and magnitude). This one accepts an arbitrary
    :class:`TrialSumGenerator`, so the XOR-ablation substrates can use
    generators that set has no key for.

    Implementation mirrors ``power_sweep._generate_paths``'s null / mean-shift branch: one flat
    draw of shape ``(T, n_paths * n_eggs)`` reshaped per window, then run through
    ``_synthetic_network_path``. **The generator must be egg-independent.** A flat draw of a
    relational generator (e.g. ``InterEggCorrelationGenerator``) correlates the whole block, so the
    windows stop being exchangeable units; ``power_sweep._generate_window_trial_sums`` draws those
    per window for that reason. Both §6.8.4 substrates are egg-independent. With
    ``InterEggCorrelationGenerator(rho=0.5)`` this draw gave cross-window network-z correlations
    of 0.73–0.76, against |r| ≤ 0.06 from the per-window draw (review, chunk 3, linear L6); it said it
    "accepts an arbitrary" generator.
    """
    flat_eggs = n_paths * n_eggs_per_window
    flat_seed = int(seed_seq.generate_state(1, dtype=np.uint32)[0])
    trial_sums = generator.generate(n_seconds=T_seconds, n_eggs=flat_eggs, seed=flat_seed)
    reshaped = trial_sums.reshape(T_seconds, n_paths, n_eggs_per_window)
    return [_synthetic_network_path(reshaped[:, i, :], T=float(T_seconds)) for i in range(n_paths)]


def _generate_substrate_features(
    *,
    generator: TrialSumGenerator,
    n_paths: int,
    T_seconds: int,  # noqa: N803
    n_eggs_per_window: int,
    seed_seq: np.random.SeedSequence,
    tau: int,
    depth: int,
    feature_form: str = FEATURE_FORM_IISIGNATURE,
) -> npt.NDArray[np.float64]:
    """Draw ``n_paths`` raw (c = 1) §5.1 sub-path expected-signature features, in ``feature_form``.

    The sub-path counterpart of :func:`_generate_substrate_paths`: the same generator draw,
    wrapped as Windows and read through :func:`gcpsig.paths.features.stack_window_features`,
    the bridge the primary analysis reads — the amended §6.8.4 construction (2026-07-11). It was
    a copy of that bridge's steps, pinned by nothing (review, chunk 3, reuse R1); byte-identical
    to the copy it replaces. The same flat draw, so ``generator`` must be egg-independent too.
    """
    flat_eggs = n_paths * n_eggs_per_window
    flat_seed = int(seed_seq.generate_state(1, dtype=np.uint32)[0])
    trial_sums = generator.generate(n_seconds=T_seconds, n_eggs=flat_eggs, seed=flat_seed)
    reshaped = trial_sums.reshape(T_seconds, n_paths, n_eggs_per_window)
    return stack_features(
        _windows_from_trial_sums(reshaped), tau=tau, depth=depth, form=feature_form
    )


def _seed_for_substrate_sim(
    *,
    master_seed: int,
    control_salt: int,
    substrate_index: int,
    sim_index: int,
) -> np.random.SeedSequence:
    """Per-substrate-per-simulation SeedSequence.

    Entropy vector ``[master_seed, control_salt, substrate_index,
    sim_index]`` so the two §6.8.4 substrates produce independent
    randomness streams and remain reproducible for fixed
    ``master_seed``. ``control_salt`` is the 31-bit hash of
    ``CONTROL_ID``; see
    :func:`gcpsig.controls.runners.uniformity._control_id_int`.
    """
    return np.random.SeedSequence(
        [
            int(master_seed),
            int(control_salt),
            int(substrate_index),
            int(sim_index),
        ]
    )


# ---------------------------------------------------------------------------
# Internal: pure verdict logic (used by tests with mocked rates)
# ---------------------------------------------------------------------------


def _xor_verdict(
    *,
    marginal_bias_rate: float,
    temporal_correlation_rate: float,
    rejection_rate_threshold: float,
) -> tuple[bool, bool, bool, tuple[str, ...]]:
    """Compute pass/fail booleans + failure reasons from rejection rates.

    Pure function — has no side effects and does not run any
    simulations. Exposed for unit tests that exercise the §6.8.4
    decision rule independently of the slow Test B pipeline.

    Returns
    -------
    (marginal_bias_passed, temporal_correlation_passed, overall_passed,
     failure_reasons)
    """
    mb_passed = marginal_bias_rate >= rejection_rate_threshold
    tc_passed = temporal_correlation_rate >= rejection_rate_threshold
    reasons: list[str] = []
    if not mb_passed:
        reasons.append(
            f"marginal-bias substrate: level-1 rejection rate "
            f"{marginal_bias_rate:.3f} < threshold {rejection_rate_threshold:.3f}"
        )
    if not tc_passed:
        reasons.append(
            f"temporal-correlation substrate: level-2+ rejection rate "
            f"{temporal_correlation_rate:.3f} < threshold {rejection_rate_threshold:.3f}"
        )
    return mb_passed, tc_passed, mb_passed and tc_passed, tuple(reasons)
