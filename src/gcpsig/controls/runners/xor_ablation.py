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
  mean drift; the level-1 expectation is unchanged, but level-2+
  features (Lévy area, higher iterated integrals) inflate from the
  autocorrelation. Directional claim: **at least one of levels 2
  through ``depth`` rejects** at α (``min`` of those unadjusted
  per-level p-values < α).

Why only directional claims
---------------------------
The pre-registration's literal §6.8.4 wording adds the symmetric
*null* clauses — "level-1 is null on (ii)" and "level-2+ is null on
(i)" — but under our locked path construction (z-score → cumulative
sum → time-augment → lead-lag) those idealisations don't hold:

* Lead-lag mixes adjacent samples, so a non-zero marginal bias
  shows up at every signature level once levels couple time and
  value coordinates.
* Cumulative-summing an AR(1) sequence yields a path whose level-1
  variance grows like ``T · (1 + ρ) / (1 − ρ)`` rather than the
  ``T`` of a pure random walk; the level-1 MMD therefore detects
  AR(1) at sufficient sample size even though the *mean* is
  preserved.

These propagations are documented in detail in
:doc:`phase3_diagnostics.md` (Test B level-decomposition mechanism
notes). The directional claims tested here are the parts of §6.8.4
that survive the locked path construction without amendment; the
strict level-share thresholds (``> 60%`` / ``< 40%`` from §7.6) are
deferred to §9 tuning-set calibration and are not what this runner
is testing. The §6.8.4 verdict here is necessary for §7.6 to be
*applied at all*; the share thresholds themselves are recalibrated
elsewhere if §7.6 is invoked.

The verdict does not depend on c
--------------------------------
φ-scaling multiplies level n's features by cⁿ, and a per-level permutation p-value is invariant
to a rescaling of that level's features: the linear-kernel statistic and its permutation
distribution both scale by c²ⁿ, and the RBF bandwidth, set by the median heuristic, rescales with
them. The pass criterion reads only those unadjusted per-level p-values, so ``c_phi`` cannot move
the verdict. Measured 2026-09-25 on identical draws at c ∈ {0.25, 0.5, 1, 1.5, 3}: the unadjusted
per-level p-values were equal in all 12 runs, while the FWER-adjusted p-values and the level
shares — which §6.8.4 does not read — changed with c (``docs/phase6_diagnostics.md`` 2026-09-25,
second entry). So §6.8.4 names no c (amendment 2026-09-25, eighth entry; the owner's decision), and
``test_the_verdict_does_not_depend_on_c`` pins the invariance: a criterion that came to read the
adjusted p-values or the shares would fail it, and the question would reopen.

Threshold, geometry and magnitudes
----------------------------------
The pass rule is registered: each substrate's rate at least 0.80 over at least 400 simulations
(§6.8 item 4 and Appendix A, amendment 2026-09-26, fifth entry). 0.80 matches §6.8.3's power
floor, and the 400 is the resolution floor the eighth entry of 2026-09-25 derived from it.

The same entry registers the geometry — N_cal = 30 eggs, 20 + 20 windows, T* = 900 s, L* = 5,
τ_s* = 3 s, B = 10,000 — which the defaults below carry and the lock-in gate audits. It also
registers the magnitude *rule*: each substrate at the smallest point of a factor-2 grid whose
rate reaches 0.90 at n = 400. The magnitudes that rule selects are not measured yet, so
:data:`DEFAULT_MARGINAL_BIAS_P_OFFSET` and :data:`DEFAULT_AR_RHO` are the grids' tops and are
provisional. At the grid tops the check is saturated: on the old N = 5 geometry they sat about
100× and 10× above the edge (``docs/phase6_diagnostics.md`` 2026-09-26, second entry), where every
level rejects and a pipeline reading the wrong level passes too.

References
----------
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
from gcpsig.controls.runners.event_set_calibration import DEFAULT_N_CAL
from gcpsig.controls.runners.power_sweep import _synthetic_network_path
from gcpsig.controls.runners.uniformity import _control_id_int
from gcpsig.controls.synthetic import (
    BinomialNullGenerator,
    MarginalBiasGenerator,
    TemporalCorrelationGenerator,
    TrialSumGenerator,
)
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE, subpath_expected_signature
from gcpsig.paths.transforms import network_average, z_score
from gcpsig.supervised.test_b import run_test_b, run_test_b_on_features

#: Verdict identifier per ``docs/pre_registration.md`` §6.8.4.
CONTROL_ID: Final[str] = "§6.8.4"

#: Default rejection-rate threshold for each substrate's directional
#: claim. Symmetric with :data:`gcpsig.controls.runners.power_sweep.DEFAULT_TARGET_POWER`.
DEFAULT_REJECTION_RATE_THRESHOLD: Final[float] = 0.80

#: Simulations per substrate: the resolution rule's floor for a rate judged against the 0.80
#: threshold (amendment 2026-09-25, eighth entry), which the lock-in gate enforces. It was 200.
DEFAULT_N_SIMULATIONS: Final[int] = replicates_for_cut(DEFAULT_REJECTION_RATE_THRESHOLD)

#: Default α for the per-simulation unadjusted level p-values.
DEFAULT_ALPHA: Final[float] = 0.05

#: Eggs per window: N_cal (§6.8.7), the registered §6.8.4 geometry (amendment 2026-09-26, fifth
#: entry). It was ``power_sweep.DEFAULT_N_EGGS_PER_WINDOW`` (5), a geometry nothing registered.
DEFAULT_N_EGGS_PER_WINDOW: Final[int] = DEFAULT_N_CAL

#: Event and baseline windows per simulation: the registered 20 + 20 (same entry).
DEFAULT_N_EVENT_PATHS: Final[int] = 20
DEFAULT_N_BASELINE_PATHS: Final[int] = 20

#: PROVISIONAL substrate-(i) Bernoulli-rate offset, about 1.41σ per egg-second. The fifth entry
#: of 2026-09-26 registers the smallest point of {0.05·2⁻ᵏ} whose level-1 rate reaches 0.90 at
#: n = 400 on the registered geometry; that run is owed, and until it lands this is the grid's
#: top, not the registered value. At N = 5 it sat about 100× above the detection edge
#: (``docs/phase6_diagnostics.md`` 2026-09-26, second entry), so it could not fail.
DEFAULT_MARGINAL_BIAS_P_OFFSET: Final[float] = 0.05

#: PROVISIONAL substrate-(ii) AR(1) lag-1 coefficient: the top of {0.5·2⁻ᵏ}, read on the
#: level-≥2 rate, under the same rule and the same owed run. At N = 5 it sat about 10× above the
#: edge.
DEFAULT_AR_RHO: Final[float] = 0.5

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
    depth: int = 5,
    T_seconds: int = 900,  # noqa: N803 — pre-reg symbol
    n_simulations: int = DEFAULT_N_SIMULATIONS,
    B: int = 10_000,  # noqa: N803 — pre-reg symbol
    n_event_paths: int = DEFAULT_N_EVENT_PATHS,
    n_baseline_paths: int = DEFAULT_N_BASELINE_PATHS,
    marginal_bias_p_offset: float = DEFAULT_MARGINAL_BIAS_P_OFFSET,
    ar_rho: float = DEFAULT_AR_RHO,
    n_eggs_per_window: int = DEFAULT_N_EGGS_PER_WINDOW,
    alpha: float = DEFAULT_ALPHA,
    rejection_rate_threshold: float = DEFAULT_REJECTION_RATE_THRESHOLD,
    seed: int | None = None,
    sub_window_tau: int | None = SUBPATH_TAU_HEADLINE,
) -> XorAblationResult:
    """Run the §6.8.4 XOR-ablation control.

    Parameters
    ----------
    c_phi
        φ-scaling parameter to apply in Test B. Required — the
        runner depends on the §9.1 selection, same as the §6.8.1 /
        §6.8.2 uniformity runners.
    depth, T_seconds, B, n_event_paths, n_baseline_paths, n_eggs_per_window
        Test B configuration; see
        :func:`gcpsig.supervised.test_b.run_test_b`. The defaults are the
        registered geometry (amendment 2026-09-26, fifth entry): L = 5,
        T = 900 s, B = 10,000, 20 + 20 windows of N_cal = 30 eggs.
    n_simulations
        Per-substrate Test B invocation count.
    marginal_bias_p_offset
        Bernoulli-rate offset for substrate (i). Default
        :data:`DEFAULT_MARGINAL_BIAS_P_OFFSET`, provisional until the
        detection-edge run registers it.
    ar_rho
        Lag-1 autocorrelation for substrate (ii). Default
        :data:`DEFAULT_AR_RHO`, provisional on the same terms.
    alpha
        Per-simulation rejection threshold against Test B's
        unadjusted per-level p-values.
    rejection_rate_threshold
        Per-substrate pass criterion. Default
        :data:`DEFAULT_REJECTION_RATE_THRESHOLD`.
    seed
        Master integer seed; defaults to :data:`gcpsig.config.RNG_SEED`.

    Returns
    -------
    XorAblationResult

    Raises
    ------
    ValueError
        On non-positive sample sizes or out-of-range ``alpha`` /
        threshold.
    """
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

    master_seed = int(RNG_SEED if seed is None else seed)
    control_salt = _control_id_int(CONTROL_ID)

    mb_rate = _run_substrate(
        substrate_index=_SUBSTRATE_INDEX_MARGINAL_BIAS,
        event_generator=MarginalBiasGenerator(p_offset=marginal_bias_p_offset),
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
    )
    tc_rate = _run_substrate(
        substrate_index=_SUBSTRATE_INDEX_TEMPORAL_CORR,
        event_generator=TemporalCorrelationGenerator(rho=ar_rho),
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
        },
        "passed": bool(overall),
        "failure_reasons": list(reasons),
        "config": config_echo,
        "scope_note": (
            "This control verifies the directional XOR-ablation claims of "
            "§6.8.4 — substrate (i) detected at level 1, substrate (ii) "
            "detected at level >= 2. The strict null-on-the-other-side "
            "clauses in the pre-registration's literal §6.8.4 are relaxed "
            "per the path-construction propagation arguments in "
            "docs/phase3_diagnostics.md / docs/phase6_diagnostics.md."
        ),
    }

    return XorAblationResult(
        control_id=CONTROL_ID,
        marginal_bias_level_1_rejection_rate=float(mb_rate),
        temporal_correlation_higher_levels_rejection_rate=float(tc_rate),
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

    This asymmetry **is** the ablation. Substrate (i), a marginal bias, is visible
    at level 1 and is read there. Substrate (ii), an XOR-cancelling structure, is
    invisible to level 1 by construction — that is the Bancel (2017) critique the
    control answers — so it is read on levels 2..``depth`` only, and including
    level 1 there would let the very blindness under test pass as a detection.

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
) -> float:
    """Run ``n_simulations`` Test B invocations on one substrate.

    For substrate (i) (``is_marginal_bias=True``), the directional
    rejection criterion is ``level_p_values_unadjusted[1] < alpha``.
    For substrate (ii), it's ``min(level_p_values_unadjusted[n] for
    n in 2..depth) < alpha``.
    """
    n_rejected = 0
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
                # XOR-ablation CONTROL: re-runs Test B on two synthetic substrates chosen
                # so that XOR *would* cancel one and not the other — a marginal bias (a
                # common-mode level-1 effect, which the XOR step cancels) against a
                # temporal correlation (which lives at level >= 2 and survives it). No XOR
                # is computed anywhere in this module; the ablation is in the *choice of
                # substrate*, and what it demonstrates is that the level decomposition
                # separates the two. That is the answer to the cancellation critique, and
                # it is worth stating precisely: an earlier version of this comment claimed
                # an "XOR-on vs XOR-off" toggle that does not exist (audit §3.7).
                # It reads the level-contribution SHAPE, not a pre-registered verdict, and
                # the sweep re-runs it across a grid — so sub-floor B is deliberate.
                exploratory_reason="XOR-ablation control — shape comparison, not a verdict",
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
                ),
                _generate_substrate_features(
                    generator=baseline_generator,
                    n_paths=n_baseline_paths,
                    T_seconds=T_seconds,
                    n_eggs_per_window=n_eggs_per_window,
                    seed_seq=baseline_seq,
                    tau=sub_window_tau,
                    depth=depth,
                ),
                depth=depth,
                T_seconds=T_seconds,
                c_phi=c_phi,
                B=B,
                # Same control, sub-window (m > 1) construction — see the sibling call.
                exploratory_reason="XOR-ablation control — shape comparison, not a verdict",
                seed=test_b_seed,
            )
        if _substrate_rejected(
            result.level_p_values_unadjusted,
            is_marginal_bias=is_marginal_bias,
            depth=depth,
            alpha=alpha,
        ):
            n_rejected += 1
    return n_rejected / n_simulations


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
    which is specialised on ``δ``-keyed Mean-shift / null generators.
    This one accepts an arbitrary :class:`TrialSumGenerator` and is
    therefore reusable for the XOR-ablation substrates whose
    generators do not fit the ``MeanShiftGenerator`` shape.

    Implementation mirrors ``power_sweep._generate_paths``: one flat
    draw of shape ``(T, n_paths * n_eggs)`` reshaped per window,
    then run through ``_synthetic_network_path``.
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
) -> npt.NDArray[np.float64]:
    """Draw ``n_paths`` raw (c = 1) §5.1 sub-path expected-signature features.

    The sub-path counterpart of :func:`_generate_substrate_paths`: the
    same generator draw and network z-series (``z_score`` →
    ``network_average``, mask all-True since synthetic data has no
    nulls), but the per-window feature is the mean τ_s-scale sub-path
    signature (:func:`gcpsig.paths.features.subpath_expected_signature`)
    rather than the whole-window signature — the amended §6.8.4
    construction (2026-07-11).
    """
    flat_eggs = n_paths * n_eggs_per_window
    flat_seed = int(seed_seq.generate_state(1, dtype=np.uint32)[0])
    trial_sums = generator.generate(n_seconds=T_seconds, n_eggs=flat_eggs, seed=flat_seed)
    reshaped = trial_sums.reshape(T_seconds, n_paths, n_eggs_per_window)
    mask = np.ones((T_seconds, n_eggs_per_window), dtype=bool)
    feats = [
        subpath_expected_signature(
            network_average(z_score(reshaped[:, i, :]), mask), tau=tau, depth=depth
        )
        for i in range(n_paths)
    ]
    return np.asarray(np.vstack([f[None, :] for f in feats]), dtype=np.float64)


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
