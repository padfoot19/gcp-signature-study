"""§6.9.4 Timing/archive-integrity test (data-handling confound).

Asks whether the archive's own data-quality artefacts track the event windows —
i.e. whether an apparent signal could be a data-handling artefact (the trigger
coordinate for Outcome 10) rather than RNG physics. It targets XOR channel (a)
(post-XOR data-handling), the only §6.9 test on that channel.

**The 3-vector** (per window, from the archive's integrity layer; the only
data-handling signals second-resolution data admits — no sub-second timing):
missing-trial rate (dropout), out-of-bound rate (corruption), active-set churn
(roster instability). See :func:`data_handling_feature`.

**Statistic.** Joint MMD on the 3-vector distribution, event vs matched-baseline
windows: **linear kernel headline, RBF robustness**, ``B`` permutations. The
linear kernel is headline here — the *inverse* of Phase 5's joint, and
deliberately so: archive artefacts rise *directionally* during events (more
missingness / flags / churn, same direction), so the effect lives in the mean
triple and a mean-distance (linear) kernel is the most powerful match, whereas
Phase 5 went RBF-primary precisely because Outcome 8's sign-balanced coupling
cancels in the mean. The 3-vector is coordinate-standardised on the pooled
sample before the joint MMD (a recorded judgment call — the spec is silent;
without it the linear/RBF statistic is dominated by whichever coordinate has the
largest raw variance, almost always missingness, and the other two contribute
nothing; pooled standardisation is permutation-invariant so it does not break
the null). Per-metric univariate MMDs are the breakdown.

**Out-of-bound rare-event diagnostic.** Out-of-bound flags are sparse, so their
*rate* is noisy but their *count ratio* is interpretable. The total event-vs-
baseline out-of-bound count is reported separately as a Poisson rate ratio with
CI, **outside** the continuous MMD (so one sparse coordinate does not destabilise
the joint).

**Scope — verdict vs Outcome 10.** A §6.9.4 rejection is a standalone reportable
finding ("archive-integrity metrics differ event-vs-baseline; the archive layer
is *not* clean"), meaningful regardless of the rest of the battery because it
conditions how every other result is read. But the *named* Outcome 10 ("the
signal is archive-handling") is a §7.7 rule-1 **conjunction** — §6.9.4 consistent
AND §6.9.1 ∧ §6.9.2 ∧ §6.9.3 all not-supported — so §6.9.4 is the trigger
coordinate, not sufficient. This module emits the verdict-as-input; it does not
select Outcome 10 (that is the §7.7 chunk, and §6.9.1/2/3 are unbuilt). Outcome
10 stays in the aggregator's ``_NOT_YET_IMPLEMENTABLE`` with a refined reason.

This is a §6.9 **battery** test, not a §6.8 **lock-in control**: it populates a
confound outcome rather than gating signal outcomes, so it lives under
``alternatives/`` and does not enter the aggregator's demotion sets — only its
provenance is audited.

References
----------
- ``docs/pre_registration.md`` §6.9.4, §9.4 (per-test power), §7.7 (rule 1),
  §7.4 (Outcome 10).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.controls.runners._verdict import VerdictPayload, write_verdict
from gcpsig.mmd import (
    B_PREREG,
    linear_mmd_squared,
    permutation_test,
    rbf_mmd_squared,
    require_prereg_permutations,
)

#: Verdict identifier for the §6.9.4 battery test.
CONTROL_ID: Final[str] = "§6.9.4"

#: Per-test decision threshold (§6.9.4 / §7.7: per-test α = 0.05).
DEFAULT_ALPHA: Final[float] = 0.05

#: Names of the 3-vector coordinates, in order.
METRIC_NAMES: Final[tuple[str, str, str]] = (
    "missing_trial_rate",
    "out_of_bound_rate",
    "active_set_churn",
)


# ---------------------------------------------------------------------------
# Adapter input
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class ArtefactWindow:
    """Per-window archive-integrity inputs for §6.9.4.

    The caller-supplied adapter (the Phase-4-chunk-5a pattern) builds these from
    the cleaned archive's own integrity layer: ``Window.valid_mask`` gives the
    ``trial_sum`` NaN pattern (→ missingness + churn), and the archive's
    out-of-bound column — **not** carried on :class:`gcpsig.paths.window.Window`
    — enters here as ``out_of_bound``. Localising the schema dependency to this
    seam means the real-archive transition wires the out-of-bound source in one
    place (see the §6.9 diagnostics for the field hookup); fixtures synthesize
    both masks.

    Attributes
    ----------
    valid_mask
        Boolean ``(n_seconds, n_eggs)`` — ``True`` where ``trial_sum`` is
        non-null (the egg was online and delivered a trial that second).
    out_of_bound
        Boolean ``(n_seconds, n_eggs)`` — ``True`` where the (non-null) trial
        was flagged out-of-bound. Entries where ``valid_mask`` is ``False`` are
        ignored (no trial to flag).
    """

    valid_mask: npt.NDArray[np.bool_]
    out_of_bound: npt.NDArray[np.bool_]

    def __post_init__(self) -> None:
        """Validate the two masks are 2-D and share a shape."""
        if self.valid_mask.ndim != 2:
            raise ValueError(
                f"valid_mask must be 2-D (n_seconds, n_eggs); got {self.valid_mask.shape}"
            )
        if self.valid_mask.shape != self.out_of_bound.shape:
            raise ValueError(
                "valid_mask and out_of_bound must share shape; "
                f"got {self.valid_mask.shape} vs {self.out_of_bound.shape}"
            )


def data_handling_feature(window: ArtefactWindow) -> npt.NDArray[np.float64]:
    """Compute the §6.9.4 3-vector for one window.

    1. **missing-trial rate** — fraction of (active-egg × second) cells with a
       null ``trial_sum`` (``valid_mask`` False).
    2. **out-of-bound rate** — fraction of *non-null* trials flagged out-of-bound.
    3. **active-set churn** — egg online↔offline transitions across consecutive
       seconds, normalised by window length × mean active-egg count.
    """
    vm = window.valid_mask
    oob = window.out_of_bound
    n_seconds, n_eggs = vm.shape
    n_cells = n_seconds * n_eggs

    missing_rate = float(1.0 - vm.sum() / n_cells) if n_cells else 0.0

    n_non_null = int(vm.sum())
    oob_rate = float(int((oob & vm).sum()) / n_non_null) if n_non_null else 0.0

    if n_seconds >= 2:
        transitions = int(np.abs(np.diff(vm.astype(np.int64), axis=0)).sum())
    else:
        transitions = 0
    mean_active = float(vm.sum(axis=1).mean()) if n_seconds else 0.0
    denom = n_seconds * mean_active
    churn = float(transitions / denom) if denom > 0 else 0.0

    return np.array([missing_rate, oob_rate, churn], dtype=np.float64)


# ---------------------------------------------------------------------------
# §9.4 positive control — event-correlated artefact injection
# ---------------------------------------------------------------------------


def inject_event_correlated_missingness(
    windows: Sequence[ArtefactWindow],
    *,
    extra_missing_rate: float,
    extra_out_of_bound_rate: float = 0.0,
    seed: int | None = None,
) -> list[ArtefactWindow]:
    """Inject event-correlated data-handling artefacts into windows (§9.4 control).

    The §6.9.4 positive control: applied to the *event* windows only, this raises
    the data-handling-metric rates so that — if the entire observed headline
    signal were actually an archive artefact — §6.9.4 would catch it (≥80% power
    at the §9.2-threshold magnitude, per §9.4). Each cell currently online is
    independently knocked offline with probability ``extra_missing_rate``
    (elevating missingness *and* churn), and surviving non-null cells are flagged
    out-of-bound with probability ``extra_out_of_bound_rate``. Artefact-free
    input → null MMD (Type-I); injected input → MMD rejects.
    """
    if not 0.0 <= extra_missing_rate < 1.0:
        raise ValueError(f"extra_missing_rate must lie in [0, 1); got {extra_missing_rate}")
    if not 0.0 <= extra_out_of_bound_rate < 1.0:
        raise ValueError(
            f"extra_out_of_bound_rate must lie in [0, 1); got {extra_out_of_bound_rate}"
        )
    rng = np.random.default_rng(RNG_SEED if seed is None else seed)
    out: list[ArtefactWindow] = []
    for w in windows:
        vm = w.valid_mask.copy()
        oob = w.out_of_bound.copy()
        knock = rng.random(vm.shape) < extra_missing_rate
        vm &= ~knock  # knocked-offline cells become null
        oob &= vm  # a null cell carries no out-of-bound flag
        if extra_out_of_bound_rate > 0.0:
            flag = (rng.random(vm.shape) < extra_out_of_bound_rate) & vm
            oob |= flag
        out.append(ArtefactWindow(valid_mask=vm, out_of_bound=oob))
    return out


# ---------------------------------------------------------------------------
# Result bundle
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TimingArchiveResult:
    """Output of :func:`run_timing_archive_test`.

    Stores scalar summaries (p-values / statistics), not the B-length
    permutation distributions, so the serialised verdict stays small.

    Attributes
    ----------
    control_id
        ``"§6.9.4"``.
    rejected
        ``True`` iff the joint **linear** (headline) MMD ``p < alpha``. The
        sharp-null decision: ``True`` = "consistent with data-handling
        artefact"; ``False`` = "not supported".
    verdict
        Human-readable decision string.
    joint_linear_p, joint_linear_statistic
        Headline joint MMD (linear kernel on the standardised 3-vector).
    joint_rbf_p, joint_rbf_statistic
        Robustness joint MMD (RBF, median-heuristic σ).
    per_metric_p, per_metric_statistic
        Length-3 per-coordinate univariate linear MMDs (the breakdown), ordered
        as :data:`METRIC_NAMES`.
    event_metric_means, baseline_metric_means
        Length-3 raw (unstandardised) coordinate means, for interpretation.
    out_of_bound_diagnostic
        The rare-event Poisson diagnostic (counts, rates, rate ratio, CI).
    n_event_windows, n_baseline_windows, alpha, B
        Echo of the run.
    criterion, config_echo
        Audit dict and config echo for the verdict JSON.
    """

    control_id: str
    rejected: bool
    verdict: str
    joint_linear_p: float
    joint_linear_statistic: float
    joint_rbf_p: float
    joint_rbf_statistic: float
    per_metric_p: tuple[float, float, float]
    per_metric_statistic: tuple[float, float, float]
    event_metric_means: tuple[float, float, float]
    baseline_metric_means: tuple[float, float, float]
    out_of_bound_diagnostic: Mapping[str, Any]
    n_event_windows: int
    n_baseline_windows: int
    alpha: float
    B: int
    criterion: Mapping[str, Any]
    config_echo: Mapping[str, Any]


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def run_timing_archive_test(
    event_windows: Sequence[ArtefactWindow],
    baseline_windows: Sequence[ArtefactWindow],
    *,
    alpha: float = DEFAULT_ALPHA,
    B: int = B_PREREG,  # noqa: N803 — pre-reg symbol
    seed: int | None = None,
    exploratory_reason: str | None = None,
) -> TimingArchiveResult:
    """Run the §6.9.4 timing/archive-integrity test.

    Parameters
    ----------
    event_windows, baseline_windows
        Per-window :class:`ArtefactWindow` adapters for the event windows and
        their matched baselines. ``≥ 2`` on each side (unbiased MMD² needs
        ``n, m ≥ 2``).
    alpha
        Per-test decision threshold (default 0.05).
    B
        Permutation count (default locked ``B = 10_000``).
    seed
        Base seed; ``None`` derives from :data:`gcpsig.config.RNG_SEED`. Child
        streams are spawned per sub-test for deterministic p-values.
    exploratory_reason
        Non-``None`` marks the call as deliberately below the pre-registered floor.
        Pass a reason, never a placeholder.

    Raises
    ------
    ProtocolViolationError
        If ``B`` is below the floor and no ``exploratory_reason`` was given. §6.9.4 is
        one of the **five primary** battery tests (§6.9 "Battery composition"), reported
        "with equal prominence to the §6.1–§6.7 headline tests", and is the sole trigger
        for Outcome 10 — so it is a reportable verdict layer in the sense
        :func:`~gcpsig.mmd.permutation.require_prereg_permutations` means. The default
        ``B = B_PREREG`` was already correct; what was missing until 2026-08-27 was
        anything stopping a caller from lowering it.
    """
    require_prereg_permutations(
        B,
        context="§6.9.4 timing/archive-integrity verdict (primary battery test)",
        exploratory_reason=exploratory_reason,
    )
    if len(event_windows) < 2 or len(baseline_windows) < 2:
        raise ValueError("need ≥2 event and ≥2 baseline windows for the unbiased MMD²")
    if not 0.0 < alpha < 1.0:
        raise ValueError(f"alpha must lie in (0, 1); got {alpha}")
    if B < 1:
        raise ValueError(f"B must be ≥ 1; got {B}")

    event_feats = np.array([data_handling_feature(w) for w in event_windows], dtype=np.float64)
    baseline_feats = np.array(
        [data_handling_feature(w) for w in baseline_windows], dtype=np.float64
    )

    # Five deterministic child seeds: joint-linear, joint-rbf, and one per metric.
    seeds = _child_seeds(seed, 5)

    ev_std, bl_std = _standardise_pooled(event_feats, baseline_feats)
    joint_linear = permutation_test(ev_std, bl_std, linear_mmd_squared, B, seed=seeds[0])
    joint_rbf = permutation_test(ev_std, bl_std, _rbf_statistic, B, seed=seeds[1])

    per_metric = [
        permutation_test(
            event_feats[:, [i]], baseline_feats[:, [i]], linear_mmd_squared, B, seed=seeds[2 + i]
        )
        for i in range(3)
    ]

    oob_diag = _out_of_bound_diagnostic(event_windows, baseline_windows)

    rejected = bool(joint_linear.p_value < alpha)
    verdict = (
        "consistent with data-handling artefact (joint MMD rejects)"
        if rejected
        else "not supported (joint MMD null)"
    )

    def _triple(values: Sequence[float]) -> tuple[float, float, float]:
        a, b, c = (float(v) for v in values)
        return a, b, c

    event_means = _triple(event_feats.mean(axis=0))
    baseline_means = _triple(baseline_feats.mean(axis=0))
    per_metric_p = _triple([r.p_value for r in per_metric])
    per_metric_stat = _triple([r.observed for r in per_metric])

    config_echo: dict[str, Any] = {
        "alpha": float(alpha),
        "B": int(B),
        "kernel_headline": "linear",
        "kernel_robustness": "rbf_median_heuristic",
        "standardised": True,
        "metric_names": list(METRIC_NAMES),
        "seed": int(RNG_SEED if seed is None else seed),
    }
    criterion: dict[str, Any] = {
        "name": "§6.9.4 timing/archive-integrity MMD",
        "rule": (
            "joint linear MMD on the pooled-standardised 3-vector "
            "(missing-trial rate, out-of-bound rate, active-set churn), "
            "event vs matched baseline; reject iff p < alpha"
        ),
        "alpha": float(alpha),
        "joint": {
            "linear_p_value": float(joint_linear.p_value),
            "linear_statistic": float(joint_linear.observed),
            "rbf_p_value": float(joint_rbf.p_value),
            "rbf_statistic": float(joint_rbf.observed),
        },
        "per_metric": {
            name: {
                "p_value": per_metric_p[i],
                "statistic": per_metric_stat[i],
                "event_mean": event_means[i],
                "baseline_mean": baseline_means[i],
            }
            for i, name in enumerate(METRIC_NAMES)
        },
        "out_of_bound_diagnostic": dict(oob_diag),
        "rejected": rejected,
        "verdict": verdict,
        "outcome_10_scope": (
            "A rejection is a standalone reportable finding (archive-integrity "
            "differs event-vs-baseline); the named Outcome 10 additionally "
            "requires §7.7 rule 1 — §6.9.4 consistent AND §6.9.1/2/3 "
            "not-supported — which is a later chunk. This verdict is an input, "
            "not the outcome selection."
        ),
        "config": config_echo,
    }

    return TimingArchiveResult(
        control_id=CONTROL_ID,
        rejected=rejected,
        verdict=verdict,
        joint_linear_p=float(joint_linear.p_value),
        joint_linear_statistic=float(joint_linear.observed),
        joint_rbf_p=float(joint_rbf.p_value),
        joint_rbf_statistic=float(joint_rbf.observed),
        per_metric_p=per_metric_p,
        per_metric_statistic=per_metric_stat,
        event_metric_means=event_means,
        baseline_metric_means=baseline_means,
        out_of_bound_diagnostic=oob_diag,
        n_event_windows=len(event_windows),
        n_baseline_windows=len(baseline_windows),
        alpha=float(alpha),
        B=int(B),
        criterion=criterion,
        config_echo=config_echo,
    )


def write_timing_archive_verdict(
    result: TimingArchiveResult,
    path: Path,
    *,
    allow_overwrite: bool = False,
    notes: str = "",
    git_commit: str | None = None,
    timestamp: Any = None,
    repo_root: Path | None = None,
) -> VerdictPayload:
    """Persist a :class:`TimingArchiveResult` to a verdict JSON file."""
    return write_verdict(
        result,
        path,
        control_id=result.control_id,
        notes=notes,
        allow_overwrite=allow_overwrite,
        git_commit=git_commit,
        timestamp=timestamp,
        repo_root=repo_root,
    )


# ---------------------------------------------------------------------------
# Internals
# ---------------------------------------------------------------------------


def _out_of_bound_diagnostic(
    event_windows: Sequence[ArtefactWindow],
    baseline_windows: Sequence[ArtefactWindow],
) -> dict[str, Any]:
    """Event-vs-baseline out-of-bound count rate ratio with a Poisson log-CI.

    Out-of-bound flags are sparse; the count ratio (over non-null exposure) is
    more interpretable than the per-window rate. CI by the log method
    ``exp(log RR ± 1.96 √(1/k_e + 1/k_b))``; ``None`` bounds when either count is
    zero (the ratio is then degenerate and reported as a point estimate only).
    """

    def _count_and_exposure(windows: Sequence[ArtefactWindow]) -> tuple[int, int]:
        count = sum(int((w.out_of_bound & w.valid_mask).sum()) for w in windows)
        exposure = sum(int(w.valid_mask.sum()) for w in windows)
        return count, exposure

    k_e, n_e = _count_and_exposure(event_windows)
    k_b, n_b = _count_and_exposure(baseline_windows)
    rate_e = k_e / n_e if n_e else 0.0
    rate_b = k_b / n_b if n_b else 0.0

    rate_ratio: float | None
    ci_low: float | None
    ci_high: float | None
    if rate_b > 0.0 and rate_e >= 0.0:
        rate_ratio = rate_e / rate_b
    else:
        rate_ratio = None
    if k_e > 0 and k_b > 0 and rate_ratio is not None:
        se_log = math.sqrt(1.0 / k_e + 1.0 / k_b)
        ci_low = float(rate_ratio * math.exp(-1.96 * se_log))
        ci_high = float(rate_ratio * math.exp(1.96 * se_log))
    else:
        ci_low = ci_high = None

    return {
        "event_out_of_bound_count": k_e,
        "baseline_out_of_bound_count": k_b,
        "event_exposure": n_e,
        "baseline_exposure": n_b,
        "event_rate": float(rate_e),
        "baseline_rate": float(rate_b),
        "rate_ratio": rate_ratio,
        "rate_ratio_ci95": [ci_low, ci_high],
        "method": "Poisson log rate-ratio CI; None bounds when either count is 0",
    }


def _standardise_pooled(
    event: npt.NDArray[np.float64],
    baseline: npt.NDArray[np.float64],
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """Coordinate-standardise on the pooled sample (permutation-invariant).

    Mirrors :func:`gcpsig.network.phase5._standardise_pooled`: the pooled
    mean/std are invariant under the pooled-permutation null, so this does not
    affect permutation validity. Zero-variance coordinates pass through unscaled.
    """
    pooled = np.vstack([event, baseline])
    mean = pooled.mean(axis=0)
    std = pooled.std(axis=0)
    std = np.where(std > 0.0, std, 1.0)
    return (event - mean) / std, (baseline - mean) / std


def _rbf_statistic(
    X: npt.NDArray[np.float64],  # noqa: N803 — math symbol
    Y: npt.NDArray[np.float64],  # noqa: N803 — math symbol
) -> float:
    """RBF MMD² with median-heuristic σ (recomputed per call, pool-invariant)."""
    return rbf_mmd_squared(X, Y, sigma=None)


def _child_seeds(seed: int | None, n: int) -> list[int]:
    """Derive ``n`` independent, reproducible integer seeds (as in phase5)."""
    base = RNG_SEED if seed is None else seed
    children = np.random.SeedSequence(base).spawn(n)
    return [int(child.generate_state(1, dtype=np.uint64)[0]) for child in children]
