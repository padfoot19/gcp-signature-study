r"""Phase 5 runner — cross-egg network-correlation analysis (§6.7).

Consumes matched event and baseline windows, builds the per-window primary
matrix and the exploratory matrices, and runs the :mod:`gcpsig.mmd`
permutation framework event-vs-baseline.

Primary object (``docs/preregistration_design_notes.md`` 2026-06-14, the
def-2-gate reversal): the **cosine-normalised level-1 kernel**
``C⁽¹⁾ = cosine(K⁽¹⁾)``, where ``K⁽¹⁾_ij = ⟨S⁽¹⁾(Xᵢ), S⁽¹⁾(Xⱼ)⟩`` is the
level-1 (total-increment) signature Gram. The raw full-depth kernel was
withdrawn from the primary because it is magnitude-dominated and fails the
§6.8 (ii)-vs-(iii) discrimination; ``C⁽¹⁾`` is, to leading order, the classical
inter-egg correlation, and the primary localises a detected effect to
relational inter-egg structure vs individual-variance inflation (Outcome 1 vs
6) at the level of correlation.

Reported tests:

- **Three per-summary tests on C⁽¹⁾** — off-diagonal mean, spectral radius,
  participation ratio — univariate MMD, linear kernel headline (mean-shift),
  RBF robustness.
- **Joint triple test** (primary verdict) — MMD on the coordinate-standardised
  C⁽¹⁾ triple, **RBF** headline, linear alongside (def-3).
- **Exploratory raw level decomposition** — per level ``n``, the off-diagonal
  mean of the *raw* ``K⁽ⁿ⁾`` (def-5; the ρⁿ Wick prediction needs raw
  cross-terms). Linear MMD per level.
- **Exploratory second-moment test (the (iv)/Outcome-8 target)** — the
  off-diagonal mean of ``D⁽²⁾``, the cosine-normalised cross-egg correlation of
  de-meaned squared per-second increments ``u_i(t) = z_i(t)² − ⟨z_i²⟩_t``
  (A0, 2026-06-14). A linear off-diagonal mean is null under (iv) (zero linear
  correlation), so purely-nonlinear coupling is read as **C⁽¹⁾ null + D⁽²⁾
  present**.

Diagnostic (logged, never primary): the leading-eigenvector localisation
``1/IPR`` of ``C⁽¹⁾`` (§7.8 B1).

Input contract: the runner takes already-constructed
:class:`gcpsig.paths.window.Window` objects (it needs both the per-egg paths,
for the signatures, and the trial sums, for the z-increments ``D⁽²⁾`` is built
from). The §4.5 matched-baseline construction (and its Phase-5 exact-active-set
preference, def-4) is an orchestration-layer concern, deferred while the
archive is under repair — exactly as the supervised tests defer baseline
drawing to their caller.

References
----------
- ``docs/pre_registration.md`` §6.7, §7.8 B1, §7.4 Outcomes 1/6/8.
- ``docs/preregistration_design_notes.md`` 2026-06-14 (cosine-L1 primary; the
  D⁽²⁾ (iv) statistic; def-1/3/4/5).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.mmd import (
    PermutationResult,
    linear_mmd_squared,
    permutation_test,
    rbf_mmd_squared,
)
from gcpsig.network.matrix import PHASE5_DEPTH, build_kernel_matrices
from gcpsig.network.statistics import (
    cosine_normalise,
    leading_eigenvector_participation,
    matrix_summary_triple,
    offdiagonal_mean,
)
from gcpsig.paths.transforms import z_score
from gcpsig.paths.window import Window

#: Names of the three §6.7 scalar summaries, in feature-vector order.
SUMMARY_NAMES: Final[tuple[str, str, str]] = (
    "offdiagonal_mean",
    "spectral_radius",
    "participation_ratio",
)


@dataclass(frozen=True)
class _WindowSummary:
    """Per-window products feeding the event-vs-baseline contrast."""

    primary_triple: npt.NDArray[np.float64]  # (3,) on C⁽¹⁾
    inverse_participation: float  # 1/IPR of C⁽¹⁾
    raw_level_offdiag: npt.NDArray[np.float64]  # (depth,) off-diag mean of raw K⁽ⁿ⁾
    second_moment_offdiag: float  # off-diag mean of D⁽²⁾


@dataclass(frozen=True)
class SummaryTest:
    """Event-vs-baseline MMD for one C⁽¹⁾ summary, both kernels.

    ``headline`` is the linear-kernel result (mean-shift); ``robustness`` is
    the RBF companion. ``event_mean`` / ``baseline_mean`` give the direction
    the squared MMD does not.
    """

    name: str
    event_mean: float
    baseline_mean: float
    headline: PermutationResult
    robustness: PermutationResult


@dataclass(frozen=True)
class LevelTest:
    """Exploratory level-``n`` raw-``K⁽ⁿ⁾`` off-diagonal-mean MMD (linear)."""

    level: int
    event_offdiag_mean: float
    baseline_offdiag_mean: float
    result: PermutationResult


@dataclass(frozen=True)
class SecondMomentTest:
    """Exploratory D⁽²⁾ off-diagonal-mean MMD — the (iv)/Outcome-8 target."""

    event_mean: float
    baseline_mean: float
    result: PermutationResult


@dataclass(frozen=True)
class Phase5Diagnostics:
    """Logged, never-primary diagnostics (means over windows)."""

    event_inverse_participation: float
    baseline_inverse_participation: float


@dataclass(frozen=True)
class Phase5Result:
    """Result bundle from :func:`run_phase5`.

    ``__test__ = False`` so pytest does not collect it as a test class.
    """

    offdiagonal_mean: SummaryTest
    spectral_radius: SummaryTest
    participation_ratio: SummaryTest
    joint_headline: PermutationResult  # RBF on coordinate-standardised C⁽¹⁾ triples
    joint_robustness: PermutationResult  # linear on the same standardised triples
    level_decomposition: tuple[LevelTest, ...]  # raw K⁽ⁿ⁾ (def-5)
    second_moment: SecondMomentTest  # D⁽²⁾ (the (iv) target)
    diagnostics: Phase5Diagnostics
    depth: int
    B: int
    n_event_windows: int
    n_baseline_windows: int

    __test__ = False

    @property
    def primary_p_values(self) -> dict[str, float]:
        """The four reported p-values: three per-summary headlines + joint."""
        return {
            "offdiagonal_mean": self.offdiagonal_mean.headline.p_value,
            "spectral_radius": self.spectral_radius.headline.p_value,
            "participation_ratio": self.participation_ratio.headline.p_value,
            "joint": self.joint_headline.p_value,
        }


def _second_moment_offdiag(window: Window) -> float:
    """Off-diagonal mean of D⁽²⁾ for one window.

    ``D⁽²⁾`` is the cosine-normalised cross-egg correlation of the de-meaned
    squared per-second z-increments ``u_i(t) = z_i(t)² − ⟨z_i²⟩_t``. The
    z-increments come from ``z_score`` of the window's trial sums (the same
    NaN→0 imputation the per-egg paths use), in ascending egg order.
    """
    z = z_score(window.trial_sums)  # (T, N) in window.egg_ids order
    squared = z * z
    u = squared - squared.mean(axis=0, keepdims=True)
    second_moment = u.T @ u  # ∝ Cov(z_i², z_j²); (N, N)
    return offdiagonal_mean(cosine_normalise(second_moment))


def _summarise_window(window: Window, depth: int) -> _WindowSummary:
    """Build the matrices for one window and reduce to its summaries."""
    matrices = build_kernel_matrices(window.per_egg_paths(), depth=depth)
    primary = cosine_normalise(matrices.per_level[0])  # C⁽¹⁾
    triple = np.asarray(matrix_summary_triple(primary), dtype=np.float64)
    raw_level_offdiag = np.array(
        [offdiagonal_mean(level) for level in matrices.per_level],
        dtype=np.float64,
    )
    return _WindowSummary(
        primary_triple=triple,
        inverse_participation=leading_eigenvector_participation(primary),
        raw_level_offdiag=raw_level_offdiag,
        second_moment_offdiag=_second_moment_offdiag(window),
    )


def _standardise_pooled(
    event: npt.NDArray[np.float64],
    baseline: npt.NDArray[np.float64],
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """Coordinate-standardise on the pooled sample (permutation-invariant).

    The mean/std are computed on the concatenation of the two samples, which
    is invariant under the pooled-permutation procedure, so standardisation
    does not affect permutation validity (the same argument as the
    median-heuristic invariance in ``gcpsig.mmd.kernels``).
    """
    pooled = np.vstack([event, baseline])
    mean = pooled.mean(axis=0)
    std = pooled.std(axis=0)
    std = np.where(std > 0.0, std, 1.0)
    return (event - mean) / std, (baseline - mean) / std


def _child_seeds(seed: int | None, n: int) -> list[int]:
    """Derive ``n`` independent, reproducible integer seeds."""
    base = RNG_SEED if seed is None else seed
    children = np.random.SeedSequence(base).spawn(n)
    return [int(child.generate_state(1, dtype=np.uint64)[0]) for child in children]


def _rbf_statistic(
    X: npt.NDArray[np.float64],
    Y: npt.NDArray[np.float64],
) -> float:
    """RBF MMD² with median-heuristic σ (recomputed per call, pool-invariant)."""
    return rbf_mmd_squared(X, Y, sigma=None)


def _scalar_mmd(
    event_col: npt.NDArray[np.float64],
    baseline_col: npt.NDArray[np.float64],
    B: int,
    seed: int,
) -> PermutationResult:
    """Linear-kernel univariate two-sample MMD on a scalar feature column."""
    return permutation_test(event_col, baseline_col, linear_mmd_squared, B, seed=seed)


def run_phase5(
    event_windows: Sequence[Window],
    baseline_windows: Sequence[Window],
    *,
    depth: int = PHASE5_DEPTH,
    B: int,
    seed: int | None = None,
) -> Phase5Result:
    """Run the §6.7 cross-egg network-correlation analysis.

    Parameters
    ----------
    event_windows, baseline_windows
        Matched event and baseline :class:`gcpsig.paths.window.Window` objects
        (e.g. built in-memory or via :func:`gcpsig.paths.window.build_window`).
        At least two windows are required on each side (the unbiased MMD² needs
        ``n, m ≥ 2``); each window needs at least two active eggs.
    depth
        Truncation depth (default :data:`gcpsig.network.matrix.PHASE5_DEPTH`).
    B
        Permutation count. Production uses ``10_000`` (§6.7 / Appendix A);
        tests may use ``1_000``.
    seed
        Base seed. ``None`` derives from :data:`gcpsig.config.RNG_SEED`.
        Independent child streams are spawned per sub-test so the reported
        p-values are deterministic.

    Returns
    -------
    Phase5Result
        The three per-summary C⁽¹⁾ tests, the joint triple test, the
        exploratory raw level decomposition, the D⁽²⁾ second-moment test, the
        1/IPR diagnostic, and run metadata.

    Raises
    ------
    ValueError
        If either side has fewer than two windows, ``B < 1``, or any window has
        fewer than two active eggs (propagated from
        :func:`gcpsig.network.matrix.build_kernel_matrices`).
    """
    if B < 1:
        raise ValueError(f"B must be ≥ 1; got B={B}")
    n_event = len(event_windows)
    n_baseline = len(baseline_windows)
    if n_event < 2 or n_baseline < 2:
        raise ValueError(
            "Phase 5 needs ≥2 event and ≥2 baseline windows for the unbiased MMD²; "
            f"got {n_event} event, {n_baseline} baseline"
        )

    event_summaries = [_summarise_window(w, depth) for w in event_windows]
    baseline_summaries = [_summarise_window(w, depth) for w in baseline_windows]

    event_triples = np.vstack([s.primary_triple for s in event_summaries])  # (n_event, 3)
    baseline_triples = np.vstack([s.primary_triple for s in baseline_summaries])

    # One child seed per sub-test: 3 summaries + joint + `depth` levels + D⁽²⁾.
    seeds = _child_seeds(seed, 4 + depth + 1)

    # --- three per-summary tests on C⁽¹⁾ (linear headline, RBF robustness) ---
    summary_tests: list[SummaryTest] = []
    for col, name in enumerate(SUMMARY_NAMES):
        event_col = event_triples[:, col : col + 1]
        baseline_col = baseline_triples[:, col : col + 1]
        summary_tests.append(
            SummaryTest(
                name=name,
                event_mean=float(event_col.mean()),
                baseline_mean=float(baseline_col.mean()),
                headline=_scalar_mmd(event_col, baseline_col, B, seeds[col]),
                robustness=permutation_test(
                    event_col, baseline_col, _rbf_statistic, B, seed=seeds[col]
                ),
            )
        )

    # --- joint triple test on coordinate-standardised C⁽¹⁾ triples ---
    event_std, baseline_std = _standardise_pooled(event_triples, baseline_triples)
    joint_headline = permutation_test(event_std, baseline_std, _rbf_statistic, B, seed=seeds[3])
    joint_robustness = permutation_test(
        event_std, baseline_std, linear_mmd_squared, B, seed=seeds[3]
    )

    # --- exploratory raw-K⁽ⁿ⁾ level decomposition (def-5) ---
    event_levels = np.vstack([s.raw_level_offdiag for s in event_summaries])  # (n_event, depth)
    baseline_levels = np.vstack([s.raw_level_offdiag for s in baseline_summaries])
    level_tests = tuple(
        LevelTest(
            level=level_index + 1,
            event_offdiag_mean=float(event_levels[:, level_index].mean()),
            baseline_offdiag_mean=float(baseline_levels[:, level_index].mean()),
            result=_scalar_mmd(
                event_levels[:, level_index : level_index + 1],
                baseline_levels[:, level_index : level_index + 1],
                B,
                seeds[4 + level_index],
            ),
        )
        for level_index in range(depth)
    )

    # --- exploratory D⁽²⁾ second-moment test (the (iv) target) ---
    event_d2 = np.array([[s.second_moment_offdiag] for s in event_summaries])  # (n_event, 1)
    baseline_d2 = np.array([[s.second_moment_offdiag] for s in baseline_summaries])
    second_moment = SecondMomentTest(
        event_mean=float(event_d2.mean()),
        baseline_mean=float(baseline_d2.mean()),
        result=_scalar_mmd(event_d2, baseline_d2, B, seeds[4 + depth]),
    )

    diagnostics = Phase5Diagnostics(
        event_inverse_participation=float(
            np.mean([s.inverse_participation for s in event_summaries])
        ),
        baseline_inverse_participation=float(
            np.mean([s.inverse_participation for s in baseline_summaries])
        ),
    )

    return Phase5Result(
        offdiagonal_mean=summary_tests[0],
        spectral_radius=summary_tests[1],
        participation_ratio=summary_tests[2],
        joint_headline=joint_headline,
        joint_robustness=joint_robustness,
        level_decomposition=level_tests,
        second_moment=second_moment,
        diagnostics=diagnostics,
        depth=depth,
        B=B,
        n_event_windows=n_event,
        n_baseline_windows=n_baseline,
    )
