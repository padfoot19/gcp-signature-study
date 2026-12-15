"""Test C — signature feature classification.

Implements ``docs/pre_registration.md`` §6.3: the raw §5.1 feature vectors
are used as features for L2-regularised logistic regression
under nested 5 × 5 cross-validation; performance is reported as AUC
with a 95 % CI for the full-signature run and a per-level AUC vector
indexed by ``n ∈ {1, …, depth}``.

Pipeline (per pre-registration §6.3)
------------------------------------
1. For each window take its **raw** §5.1 feature vector, the sub-path
   expected signature (amendment 2026-07-11; :func:`run_test_c_on_features`).
   No φ-scaling: §6.3 uses "the §5.1 feature vectors", and §5.1 defines that
   vector without φ, which is a §6.1 / Test A construction. Removed
   2026-08-21; see ``docs/amendments.md``. The path-based :func:`run_test_c`
   takes whole-window signatures instead, §5.1's descriptive ``m = 1`` echo.
   This docstring said "φ-weighted" here and in its first line until the §7.1
   reconciliation (2026-10-07).
2. Stack into a feature matrix ``X ∈ R^{N × D}`` with labels
   ``y ∈ {0, 1}^N`` (1 = event, 0 = baseline).
3. Run **nested cross-validation**:

   - **Outer loop** — 5-fold stratified CV. Each fold's test set
     produces a fold-level AUC.
   - **Inner loop** — 5-fold stratified CV on the outer training set,
     selecting the L2 strength ``C`` from the locked grid
     ``{0.01, 0.1, 1.0, 10.0, 100.0}`` (one decade per step, five
     values) by inner-AUC.

4. **Headline AUC = mean of per-fold AUCs**; **95 % CI** via
   ``mean ± t(0.975, K − 1) · sd / √K`` over the K outer folds.
   The per-fold dispersion captures the between-fold variability the
   nested-CV is designed to estimate. Other CI constructions
   (DeLong's parametric, bootstrap on pooled predictions) are
   reasonable alternatives — see ``docs/phase3_diagnostics.md`` for
   why the per-fold t-CI was chosen.

5. Repeat the same nested-CV on **per-level signatures**: for each
   ``n ∈ {1, …, depth}`` slice the per-path signature_levels output
   to the level-n block and run nested CV on that subspace.

Independence from the MMD harness
---------------------------------
Test C does not import anything from ``gcpsig.mmd``. The feature
construction depends on ``gcpsig.paths.signature`` and the inference
runs entirely through ``scikit-learn`` (logistic regression, stratified
K-fold, grid search, ROC-AUC). The module-level import graph is
audited by a unit test (``tests/supervised/test_test_c.py``
``TestMmdIndependence``).

References
----------
- ``docs/pre_registration.md`` §6.3 (Test C specification),
  §7.4 (decision criteria); Appendix A (locked depth ``L* = 5``).
- ``docs/phase3_diagnostics.md`` (AUC-CI choice, C-grid rationale,
  per-level XOR caveats echoing Test B).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt
from scipy import stats
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GridSearchCV, StratifiedGroupKFold, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from gcpsig.config import RNG_SEED
from gcpsig.paths.signature import (
    LOCKED_DEPTHS,
    _level_offsets,
    signature_levels,
    truncated_signature,
)

#: Locked L2 regularisation grid per ``docs/pre_registration.md``
#: §6.3 (one decade per step, five values). The inner-loop GridSearchCV
#: selects from this grid; the choice is locked because the grid
#: density is a hyperparameter that would otherwise be amenable to
#: post-hoc tuning.
#: Regularisation grid for Test C's logistic classifier — the scikit-learn ``C``, i.e. the
#: INVERSE regularisation strength. Renamed from ``C_GRID`` 2026-07-29: that name collided
#: with the φ-scaling grid ``c`` of §9.1, and a reader checking "is the φ grid pinned?" could
#: find this, conclude yes, and be wrong. Nothing here relates to φ-scaling.
LOGISTIC_C_GRID: Final[tuple[float, ...]] = (0.01, 0.1, 1.0, 10.0, 100.0)

#: The nested cross-validation's outer and inner folds, "nested 5 × 5" (Appendix A, §6.3). Named once:
#: the §7.2 Test-C floor and the lock-in gate's audit read these, and three re-typed 5s let an
#: amendment made here leave the floor measured by another estimator, accepted by the gate
#: (review, controls/runners chunk 4, R3).
N_OUTER_FOLDS: Final[int] = 5
N_INNER_FOLDS: Final[int] = 5


@dataclass(frozen=True)
class TestCResult:
    """Result bundle from :func:`run_test_c`.

    Marked ``__test__ = False`` so pytest does not collect this
    dataclass as a test class (the ``Test*`` name shadows pytest's
    default discovery pattern, by intent — matching the pre-reg's
    "Test C" naming literally).

    Attributes
    ----------
    full_signature_auc
        Mean AUC across the ``n_outer_folds`` outer folds, computed on
        the full ``S^{≤L}_φ`` feature space.
    full_signature_auc_ci
        The per-fold t-interval on ``full_signature_auc``,
        ``mean ± t(0.975, K − 1) · sd / √K`` (Student t with
        ``K − 1`` degrees of freedom, ``K = n_outer_folds``; until
        round 1 this said ``K``). **Not §6.3's interval
        since amendment 2026-11-19:** that is the permutation shift
        (:func:`permutation_shift_interval`), which needs the label
        permutations, so the Phase-3 record builds it from them. Kept as a
        summary of the fold AUCs; under the complete null it contained 0.5
        on 83.5 % of replicates (amendment 2026-11-09).
    per_level_auc
        ``{n: mean_auc}`` for each level ``n ∈ {1, …, depth}``,
        computed on level-n features only.
    per_level_auc_ci
        ``{n: (lo, hi)}`` for each level, same CI procedure as the
        full-signature run.
    chance_consistent
        ``True`` iff ``0.5 ∈ full_signature_auc_ci``. §6.3's criterion
        reads the permutation-shift interval since amendment 2026-11-19;
        the Phase-3 record states it from that interval.
    n_events, n_baselines
        Counts of the two classes in the input.
    depth
        Truncation depth ``L``. One of ``LOCKED_DEPTHS``.
    n_outer_folds, n_inner_folds
        Stratified-K-fold counts at each loop. Pre-reg §6.3 locks
        them to ``5 × 5``; the parameters are exposed so unit tests
        can shrink the CV grid where appropriate.
    """

    full_signature_auc: float
    full_signature_auc_ci: tuple[float, float]
    per_level_auc: dict[int, float]
    per_level_auc_ci: dict[int, tuple[float, float]]
    chance_consistent: bool
    n_events: int
    n_baselines: int
    depth: int
    n_outer_folds: int
    n_inner_folds: int

    __test__ = False


def _stack_signatures(
    paths: Sequence[npt.NDArray[np.floating]],
    *,
    depth: int,
) -> npt.NDArray[np.float64]:
    """Stack the **raw** §5.1 truncated signatures into a feature matrix.

    No φ-scaling: §5.1 defines the per-window feature vector as the mean
    truncated signature over the window's sub-paths, and §6.3 says Test C uses
    "the §5.1 feature vectors". φ-scaling is a §6.1 construction belonging to
    Test A's MMD statistic. See the 2026-08-21 amendment.
    """
    if not paths:
        raise ValueError("paths must contain at least one path")
    feats = [truncated_signature(p, depth) for p in paths]
    lengths = {f.shape[0] for f in feats}
    if len(lengths) != 1:
        raise ValueError(
            f"all paths must share channel dimension; got signature lengths {sorted(lengths)}"
        )
    return np.asarray(np.vstack([f[None, :] for f in feats]), dtype=np.float64)


def _stack_level_signatures(
    paths: Sequence[npt.NDArray[np.floating]],
    *,
    depth: int,
) -> dict[int, npt.NDArray[np.float64]]:
    """Stack the raw per-level signatures, returning one matrix per level.

    Returns ``{n: X_n}`` where ``X_n`` has shape ``(n_paths, d^n)`` and each row
    is the level-n block of that path's raw ``S^{≤depth}``. No φ weight — see
    :func:`_stack_signatures`.
    """
    if not paths:
        raise ValueError("paths must contain at least one path")
    per_path_levels = [signature_levels(p, depth) for p in paths]
    out: dict[int, npt.NDArray[np.float64]] = {}
    for n in range(1, depth + 1):
        rows = [levels[n - 1] for levels in per_path_levels]
        lengths = {r.shape[0] for r in rows}
        if len(lengths) != 1:
            raise ValueError(
                f"level-{n} signature lengths inconsistent across paths: got {sorted(lengths)}"
            )
        out[n] = np.asarray(np.vstack([r[None, :] for r in rows]), dtype=np.float64)
    return out


def nested_cv_out_of_fold(
    X: npt.NDArray[np.float64],
    y: npt.NDArray[np.int_],
    *,
    n_outer_folds: int = N_OUTER_FOLDS,
    n_inner_folds: int = N_INNER_FOLDS,
    seed: int,
    groups: npt.ArrayLike | None = None,
) -> list[tuple[npt.NDArray[np.int_], npt.NDArray[np.float64]]]:
    """Run Test C's nested CV and return each outer fold's held-out labels and scores.

    With ``groups``, one label a row, both loops are ``StratifiedGroupKFold``, so no group's rows
    are split between a training and a test fold. The registered-period reading groups the rows of
    one event's schedules so (the owner's decision of 2026-11-21, stage 2 of the second window
    rule). Without it the loops are as below, unchanged.

    The per-fold AUCs Test C reports are ``roc_auc_score`` of these pairs, so an interval built on
    the fold AUCs, or on the pooled out-of-fold scores, reads the same fits Test C does. It exists
    for the measured comparison of Test C's interval (amendment 2026-11-09, decision 2;
    ``docs/preregistration_design_notes.md`` 2026-11-09), which needs the scores as well as the
    fold AUCs.

    Both loops are ``StratifiedKFold(shuffle=True, random_state=…)``
    so the split sequence is fully determined by ``seed``. The inner
    loop is a ``GridSearchCV`` over :data:`LOGISTIC_C_GRID` scored by
    ``roc_auc``; the outer loop scores the inner-loop's best estimator
    on the held-out test fold.

    Inside the pipeline a ``StandardScaler`` is fit on the inner /
    outer training fold and applied to the corresponding test fold —
    this is the standard guard against scale leakage in CV.
    """
    labels = None if groups is None else np.asarray(groups)
    if labels is not None and labels.shape != (y.size,):
        raise ValueError(f"groups must hold one label a row; got {labels.shape} for {y.size} rows")
    outer_cv = _splitter(n_outer_folds, seed, grouped=labels is not None)
    folds: list[tuple[npt.NDArray[np.int_], npt.NDArray[np.float64]]] = []
    for fold_index, (train_idx, test_idx) in enumerate(outer_cv.split(X, y, labels)):
        X_tr, X_te = X[train_idx], X[test_idx]
        y_tr, y_te = y[train_idx], y[test_idx]

        # Inner stratified CV: derive a deterministic child seed per
        # outer fold so the inner partition order does not depend on
        # outer-fold iteration order.
        inner_cv = _splitter(n_inner_folds, seed + 1 + fold_index, grouped=labels is not None)
        pipeline = Pipeline(
            [
                ("scaler", StandardScaler()),
                # L2 is the LogisticRegression default penalty in
                # scikit-learn ≥ 1.3; explicitly setting penalty="l2"
                # triggers a FutureWarning in sklearn 1.8+. Leaving
                # the default gives the same L2-regularised
                # logistic regression on every supported sklearn.
                (
                    "clf",
                    LogisticRegression(
                        solver="lbfgs",
                        max_iter=1000,
                    ),
                ),
            ]
        )
        grid = GridSearchCV(
            pipeline,
            param_grid={"clf__C": list(LOGISTIC_C_GRID)},
            cv=inner_cv,
            scoring="roc_auc",
            n_jobs=1,
            refit=True,
        )
        if labels is None:
            grid.fit(X_tr, y_tr)
        else:
            grid.fit(X_tr, y_tr, groups=labels[train_idx])
        folds.append((y_te, grid.predict_proba(X_te)[:, 1]))

    return folds


def _splitter(n_splits: int, seed: int, *, grouped: bool) -> StratifiedKFold | StratifiedGroupKFold:
    """Return the stratified K-fold splitter Test C's loops use: by group, or by row."""
    if grouped:
        return StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=seed)
    return StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=seed)


def _per_fold_auc_via_nested_cv(
    X: npt.NDArray[np.float64],
    y: npt.NDArray[np.int_],
    *,
    n_outer_folds: int,
    n_inner_folds: int,
    seed: int,
    groups: npt.ArrayLike | None = None,
) -> npt.NDArray[np.float64]:
    """Run nested 5×5 CV and return the per-outer-fold AUC array (:func:`nested_cv_out_of_fold`)."""
    folds = nested_cv_out_of_fold(
        X, y, n_outer_folds=n_outer_folds, n_inner_folds=n_inner_folds, seed=seed, groups=groups
    )
    return np.asarray(
        [float(roc_auc_score(y_te, y_score)) for y_te, y_score in folds], dtype=np.float64
    )


def _summary_ci(fold_aucs: npt.NDArray[np.float64]) -> tuple[float, tuple[float, float]]:
    """Mean and Student-t 95 % CI from per-fold AUC values.

    With ``K`` outer folds the dispersion estimate has ``K − 1``
    degrees of freedom; for ``K = 5`` the t multiplier is
    ``≈ 2.776``. The CI bounds are clipped to ``[0, 1]`` because AUC
    is bounded.
    """
    k = fold_aucs.shape[0]
    if k < 2:
        raise ValueError(f"need at least 2 folds for a CI; got {k}")
    mean = float(np.mean(fold_aucs))
    sd = float(np.std(fold_aucs, ddof=1))
    if sd == 0.0:
        return mean, (mean, mean)
    se = sd / float(np.sqrt(k))
    tcrit = float(stats.t.ppf(0.975, df=k - 1))
    lo = max(0.0, mean - tcrit * se)
    hi = min(1.0, mean + tcrit * se)
    return mean, (lo, hi)


def auc_interval_above_chance(ci: Sequence[float]) -> bool:
    """Return §7.1's ``p ≥ 0.20`` input for Test C: whether its AUC interval lies wholly above 0.5.

    Test C's p counts the permutation AUCs at least as high as the observed one, so it tests one
    side, and §7.1's power/estimation-tension cell reads Test C on that side (amendment
    2026-11-09). An interval wholly below 0.5 beside p ≥ 0.20 says, as the p does, that nothing
    classifies above chance, so it is a clean null and not a tension. Under the complete null the
    per-fold interval excluded 0.5 on 79 of 480 replicates, and 45 of the 48 of those at
    p ≥ 0.20 lay below it (``docs/phase6_diagnostics.md`` 2026-11-06). §6.3's chance criterion,
    ``chance_consistent``, still reads the interval two-sided.

    Parameters
    ----------
    ci
        The reported 95 % AUC interval, ``(lo, hi)``.

    Raises
    ------
    ValueError
        If ``ci`` is not two finite values with ``lo <= hi``.

    References
    ----------
    - ``docs/pre_registration.md`` §7.1 (the tension row, as amended 2026-11-09) and §6.3.
    - ``docs/phase6_diagnostics.md`` 2026-11-09 (what the reading does to a true null).
    """
    if len(ci) != 2:
        raise ValueError(f"an interval is two values; got {len(ci)}")
    lo, hi = float(ci[0]), float(ci[1])
    if not (np.isfinite(lo) and np.isfinite(hi) and lo <= hi):
        raise ValueError(f"not an interval: ({lo}, {hi})")
    return lo > 0.5


def _design(
    event_features: npt.NDArray[np.floating],
    baseline_features: npt.NDArray[np.floating],
    *,
    depth: int,
    n_channels: int,
    n_folds: int,
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.int_], list[tuple[int, int]]]:
    """Return Test C's design matrix, its labels (events 1, baselines 0) and the level offsets.

    Shared by :func:`run_test_c_on_features` and :func:`label_permutation_aucs`, so the observed
    AUC and every permuted one are fitted on the same rows.

    Raises
    ------
    ValueError
        If ``depth`` is not locked, the matrices are not 2-D with one feature width, the width is
        not the depth's, or either arm has fewer rows than ``n_folds``.
    """
    if depth not in LOCKED_DEPTHS:
        raise ValueError(
            f"depth must be one of {sorted(LOCKED_DEPTHS)} per "
            f"docs/pre_registration.md §6.3; got depth={depth}"
        )
    ev = np.asarray(event_features, dtype=np.float64)
    bl = np.asarray(baseline_features, dtype=np.float64)
    if ev.ndim != 2 or bl.ndim != 2 or ev.shape[1] != bl.shape[1]:
        raise ValueError(
            f"feature matrices must be 2-D with equal feature dim; got {ev.shape}, {bl.shape}"
        )
    offsets = _level_offsets(n_channels, depth)
    if offsets[-1][1] != ev.shape[1]:
        raise ValueError(
            f"feature dim {ev.shape[1]} does not match n_channels={n_channels}, depth={depth} "
            f"(expected {offsets[-1][1]})"
        )
    n_event, n_baseline = ev.shape[0], bl.shape[0]
    if min(n_event, n_baseline) < n_folds:
        raise ValueError(
            f"min(n_event, n_baseline) = {min(n_event, n_baseline)} < n_outer_folds = "
            f"{n_folds}; stratified K-fold would fail"
        )
    X = np.vstack([ev, bl])
    y = np.asarray([1] * n_event + [0] * n_baseline, dtype=np.int_)
    return X, y, offsets


def run_test_c_on_features(
    event_features: npt.NDArray[np.floating],
    baseline_features: npt.NDArray[np.floating],
    *,
    depth: int,
    seed: int,
    n_channels: int = 4,
    n_outer_folds: int = N_OUTER_FOLDS,
    n_inner_folds: int = N_INNER_FOLDS,
    groups: tuple[npt.ArrayLike, npt.ArrayLike] | None = None,
) -> TestCResult:
    """Run Test C on precomputed **raw** (c = 1) §5.1 feature matrices.

    ``groups`` is ``(event_groups, baseline_groups)``, one label a row of each, for folds that
    keep a group whole (:func:`nested_cv_out_of_fold`); ``None`` is the registered Test C.

    The features entry point for the §5.1 sub-path expected-signature
    construction (amendment 2026-07-11), whose per-window feature is a
    *mean* of sub-path signatures and therefore cannot be produced by
    the paths API. ``event_features`` / ``baseline_features`` are
    ``(n, D)`` stacks of unscaled feature vectors with
    ``D = Σ_{n=1}^{depth} n_channels**n``; the per-level slicing is applied
    here, so :func:`run_test_c` on paths and this function on the corresponding
    raw whole-window signatures produce identical results (asserted in the test
    suite).

    **No φ-scaling.** §5.1's feature vector is the raw mean truncated signature
    and §6.3 uses "the §5.1 feature vectors"; φ-scaling belongs to §6.1 and Test
    A. Removed 2026-08-21 — see the amendment. The features this takes were
    always described as raw, and are now used as such.
    """
    X, y, offsets = _design(
        event_features, baseline_features, depth=depth, n_channels=n_channels, n_folds=n_outer_folds
    )
    n_event, n_baseline = int(y.sum()), int(y.size - y.sum())
    labels = (
        None
        if groups is None
        else np.concatenate([np.asarray(groups[0]), np.asarray(groups[1])]).astype(np.int_)
    )

    fold_aucs = _per_fold_auc_via_nested_cv(
        X, y, n_outer_folds=n_outer_folds, n_inner_folds=n_inner_folds, seed=seed, groups=labels
    )
    full_auc, full_ci = _summary_ci(fold_aucs)

    per_level_auc: dict[int, float] = {}
    per_level_ci: dict[int, tuple[float, float]] = {}
    for n_level, (start, end) in enumerate(offsets, start=1):
        # Same per-level seed offset as run_test_c, so the two entry
        # points are result-identical on the same underlying data.
        level_aucs = _per_fold_auc_via_nested_cv(
            X[:, start:end],
            y,
            n_outer_folds=n_outer_folds,
            n_inner_folds=n_inner_folds,
            seed=seed + 1_000 * n_level,
            groups=labels,
        )
        per_level_auc[n_level], per_level_ci[n_level] = _summary_ci(level_aucs)

    return TestCResult(
        full_signature_auc=full_auc,
        full_signature_auc_ci=full_ci,
        per_level_auc=per_level_auc,
        per_level_auc_ci=per_level_ci,
        chance_consistent=bool(full_ci[0] <= 0.5 <= full_ci[1]),
        n_events=n_event,
        n_baselines=n_baseline,
        depth=depth,
        n_outer_folds=n_outer_folds,
        n_inner_folds=n_inner_folds,
    )


def run_test_c(
    event_paths: Sequence[npt.NDArray[np.floating]],
    baseline_paths: Sequence[npt.NDArray[np.floating]],
    *,
    depth: int,
    seed: int,
    n_outer_folds: int = N_OUTER_FOLDS,
    n_inner_folds: int = N_INNER_FOLDS,
) -> TestCResult:
    """Run Test C (signature feature classification).

    Parameters
    ----------
    event_paths
        Sequence of event-window paths, each a 2-D
        ``(n_samples, n_channels)`` array as produced by
        ``Window.network_path()``.
    baseline_paths
        Sequence of matched-baseline-window paths, same shape
        contract.
    depth
        Truncation depth ``L`` in ``LOCKED_DEPTHS = {4, 5, 6}``.
        Pre-reg §6.3 specifies ``L = 5`` for the headline run;
        tests are free to use smaller depths for speed.
    seed
        Required integer seed for the stratified K-fold splits.
        Unlike Test A's permutation harness, sklearn's
        ``StratifiedKFold`` does not have a stable default seed —
        the caller must supply one to make the test reproducible.
    n_outer_folds
        Outer-loop fold count. Pre-reg §6.3 locks this to ``5``;
        exposed as a kwarg so unit tests can use smaller values
        when sample sizes are constrained (binary-class K-fold
        requires ``min(n_event, n_baseline) ≥ n_folds``).
    n_inner_folds
        Inner-loop fold count. Same convention.

    Returns
    -------
    TestCResult

    Raises
    ------
    ValueError
        If ``depth`` is outside ``LOCKED_DEPTHS``; if either sample
        is empty; if ``min(n_event, n_baseline) < n_outer_folds``
        (stratified K-fold would fail); if ``n_outer_folds < 2``
        or ``n_inner_folds < 2``.
    """
    if depth not in LOCKED_DEPTHS:
        raise ValueError(
            f"depth must be one of {sorted(LOCKED_DEPTHS)} per "
            f"docs/pre_registration.md §6.1; got depth={depth}"
        )
    if not event_paths:
        raise ValueError("event_paths must contain at least one path")
    if not baseline_paths:
        raise ValueError("baseline_paths must contain at least one path")
    if n_outer_folds < 2:
        raise ValueError(f"n_outer_folds must be ≥ 2; got {n_outer_folds}")
    if n_inner_folds < 2:
        raise ValueError(f"n_inner_folds must be ≥ 2; got {n_inner_folds}")
    n_event = len(event_paths)
    n_baseline = len(baseline_paths)
    min_class = min(n_event, n_baseline)
    if min_class < n_outer_folds:
        raise ValueError(
            f"stratified {n_outer_folds}-fold CV requires at least {n_outer_folds} samples "
            f"per class; got min(n_event, n_baseline) = {min_class}"
        )
    # The inner CV operates on the outer training set, which holds
    # ``(K - 1) / K`` of each class. Require that the inner partition
    # also has at least ``n_inner_folds`` samples per class.
    min_class_inner_train = (min_class * (n_outer_folds - 1)) // n_outer_folds
    if min_class_inner_train < n_inner_folds:
        raise ValueError(
            f"inner {n_inner_folds}-fold CV requires at least {n_inner_folds} samples per "
            f"class in the outer training set; got {min_class_inner_train}. Increase "
            f"sample sizes or reduce n_inner_folds."
        )

    X_full = np.vstack(
        [
            _stack_signatures(event_paths, depth=depth),
            _stack_signatures(baseline_paths, depth=depth),
        ]
    )
    if X_full.shape[1] < 1:
        raise ValueError("signature feature dimension is zero — check depth and channel count")
    y = np.concatenate(
        [
            np.ones(n_event, dtype=np.int_),
            np.zeros(n_baseline, dtype=np.int_),
        ]
    )

    full_fold_aucs = _per_fold_auc_via_nested_cv(
        X_full,
        y,
        n_outer_folds=n_outer_folds,
        n_inner_folds=n_inner_folds,
        seed=seed,
    )
    full_auc, full_ci = _summary_ci(full_fold_aucs)

    event_levels = _stack_level_signatures(event_paths, depth=depth)
    baseline_levels = _stack_level_signatures(baseline_paths, depth=depth)
    per_level_auc: dict[int, float] = {}
    per_level_auc_ci: dict[int, tuple[float, float]] = {}
    for level in range(1, depth + 1):
        X_n = np.vstack([event_levels[level], baseline_levels[level]])
        # Per-level seed offset keeps each level's CV split sequence
        # independent of the full-signature run. A single ``seed``
        # input still fully determines the entire result.
        fold_aucs = _per_fold_auc_via_nested_cv(
            X_n,
            y,
            n_outer_folds=n_outer_folds,
            n_inner_folds=n_inner_folds,
            seed=seed + 1_000 * level,
        )
        mean_n, ci_n = _summary_ci(fold_aucs)
        per_level_auc[level] = mean_n
        per_level_auc_ci[level] = ci_n

    chance_consistent = full_ci[0] <= 0.5 <= full_ci[1]

    return TestCResult(
        full_signature_auc=full_auc,
        full_signature_auc_ci=full_ci,
        per_level_auc=per_level_auc,
        per_level_auc_ci=per_level_auc_ci,
        chance_consistent=chance_consistent,
        n_events=n_event,
        n_baselines=n_baseline,
        depth=depth,
        n_outer_folds=n_outer_folds,
        n_inner_folds=n_inner_folds,
    )


#: The label-permutation stream's tag beside :data:`gcpsig.config.RNG_SEED`: permutation ``k``
#: shuffles the labels with ``SeedSequence(RNG_SEED, spawn_key=(LABEL_PERMUTATION_STREAM, k))``.
#: Fixed here before any run (§11); no other stream in the project uses the tag.
LABEL_PERMUTATION_STREAM: Final[int] = 6_301


def full_signature_fold_aucs(
    event_features: npt.NDArray[np.floating],
    baseline_features: npt.NDArray[np.floating],
    *,
    depth: int,
    seed: int,
    n_channels: int = 4,
    n_outer_folds: int = N_OUTER_FOLDS,
    n_inner_folds: int = N_INNER_FOLDS,
) -> npt.NDArray[np.float64]:
    """Return the full signature's outer-fold AUCs, the observed labels' nested 5 × 5 CV.

    The computation :func:`run_test_c_on_features` makes for its headline AUC, on the same design
    and CV seed, without its per-level runs: its ``full_signature_auc`` and per-fold interval are
    :func:`fold_auc_summary` of this. Every §6.3 interval candidate the tier-2 measurement compares,
    but the pooled DeLong, is a function of these AUCs, which is why a calibration records them.
    """
    X, y, _ = _design(
        event_features, baseline_features, depth=depth, n_channels=n_channels, n_folds=n_outer_folds
    )
    return _per_fold_auc_via_nested_cv(
        X, y, n_outer_folds=n_outer_folds, n_inner_folds=n_inner_folds, seed=seed
    )


def fold_auc_summary(fold_aucs: npt.NDArray[np.float64]) -> tuple[float, tuple[float, float]]:
    """Return Test C's AUC and per-fold t-interval from its outer-fold AUCs (§6.3)."""
    return _summary_ci(np.asarray(fold_aucs, dtype=np.float64))


def permute_within_groups(
    y: npt.NDArray[np.int_], groups: npt.NDArray[np.int_], rng: np.random.Generator
) -> npt.NDArray[np.int_]:
    """Return ``y`` with its labels shuffled inside each group, the groups in ascending order.

    The registered-period reading's null (§6.3, amendment 2026-11-25): each group is one event's
    block, its schedule rows, of which one is labelled the event, so a shuffle picks which of the
    block's schedules is read as the event, as §5.3's block permutation does.

    Raises
    ------
    ValueError
        If ``y`` and ``groups`` differ in length.
    """
    labels = np.asarray(y)
    owners = np.asarray(groups)
    if labels.shape != owners.shape:
        raise ValueError(f"one group a label: {labels.shape} against {owners.shape}")
    out = labels.copy()
    for g in np.unique(owners):
        index = np.flatnonzero(owners == g)
        out[index] = labels[index][rng.permutation(index.size)]
    return out


def label_permutation_aucs(
    event_features: npt.NDArray[np.floating],
    baseline_features: npt.NDArray[np.floating],
    *,
    depth: int,
    seed: int,
    permutations: range,
    root_seed: int = RNG_SEED,
    n_channels: int = 4,
    n_outer_folds: int = N_OUTER_FOLDS,
    n_inner_folds: int = N_INNER_FOLDS,
    groups: tuple[npt.ArrayLike, npt.ArrayLike] | None = None,
) -> npt.NDArray[np.float64]:
    """Return Test C's AUC under each of a block of label permutations (§6.3).

    Each permutation shuffles the event/non-event labels, keeping their counts, and reruns the
    full nested 5 × 5 CV on the same rows with the same CV seed as the observed AUC
    (:func:`run_test_c_on_features`'s ``seed``). Its AUC is the mean over the outer folds, as the
    observed one is. Permutation ``k`` draws from its own stream, so a block can be computed
    anywhere and in any order, and the blocks of a run compose into one set.

    With ``groups``, ``(event_groups, baseline_groups)`` as :func:`run_test_c_on_features` takes
    them, the folds keep a group whole and each permutation shuffles the labels inside each group
    only (:func:`permute_within_groups`): the registered-period reading (amendment 2026-11-25).

    Parameters
    ----------
    event_features, baseline_features, depth, seed, groups
        As :func:`run_test_c_on_features` takes them.
    permutations
        The permutation indices of this block, e.g. ``range(0, 100)``.
    root_seed
        The seed the streams derive from; §11's :data:`gcpsig.config.RNG_SEED` by default.

    Raises
    ------
    ValueError
        As :func:`run_test_c_on_features`, or if ``permutations`` holds a negative index.

    References
    ----------
    - ``docs/pre_registration.md`` §6.3 (the label-permutation p), §7.2 (Test C's zone input).
    """
    X, y, _ = _design(
        event_features, baseline_features, depth=depth, n_channels=n_channels, n_folds=n_outer_folds
    )
    if len(permutations) and min(permutations) < 0:
        raise ValueError(f"permutation indices are non-negative; got {permutations}")
    labels = (
        None
        if groups is None
        else np.concatenate([np.asarray(groups[0]), np.asarray(groups[1])]).astype(np.int_)
    )
    if labels is not None and labels.shape != y.shape:
        raise ValueError(f"groups must hold one label a row; got {labels.shape} for {y.size} rows")
    aucs = np.empty(len(permutations), dtype=np.float64)
    for i, k in enumerate(permutations):
        stream = np.random.SeedSequence(root_seed, spawn_key=(LABEL_PERMUTATION_STREAM, k))
        rng = np.random.default_rng(stream)
        permuted = rng.permutation(y) if labels is None else permute_within_groups(y, labels, rng)
        aucs[i] = float(
            np.mean(
                _per_fold_auc_via_nested_cv(
                    X,
                    permuted,
                    n_outer_folds=n_outer_folds,
                    n_inner_folds=n_inner_folds,
                    seed=seed,
                    groups=labels,
                )
            )
        )
    return aucs


def _require_aucs(observed_auc: float, permuted: npt.NDArray[np.float64]) -> None:
    """Refuse an observed or permuted AUC outside [0, 1], where every AUC lies; NaN is outside."""
    if not 0.0 <= observed_auc <= 1.0 or not np.all((permuted >= 0.0) & (permuted <= 1.0)):
        raise ValueError("the observed and permuted AUCs must lie in [0, 1]")


def permutation_shift_interval(
    observed_auc: float, permuted_aucs: npt.NDArray[np.floating], *, level: float = 0.95
) -> tuple[float, float]:
    """Return §6.3's AUC interval: the label-permutation null's spread about 0.5, moved to the AUC.

    ``[AUC − (q_hi − 0.5), AUC − (q_lo − 0.5)]``, with ``q_lo`` and ``q_hi`` the ``(1 − level)/2``
    and ``(1 + level)/2`` quantiles of the permuted AUCs, interpolated linearly between order
    statistics (``numpy.quantile``'s default), as the measurement that chose it did
    (``scripts/study1_test_c_interval.py``, ``tier2_table``). Not clipped to [0, 1]: the reading
    asks only where it lies against 0.5.

    Read off the same permutations as :func:`label_permutation_p`, it lies wholly above 0.5 only
    when the observed AUC exceeds ``q_hi``, so that at most about ``(1 − level)/2`` of the
    permuted AUCs reach it and the p is about 0.025 or less at 95 %. A Test C result at
    p ≥ 0.20 therefore never has it wholly above 0.5, and §7.1's tension cell is empty for Test C.

    Raises
    ------
    ValueError
        If there is no permuted AUC, the observed or any permuted AUC is not in [0, 1], or
        ``level`` is not in (0, 1).

    References
    ----------
    - ``docs/amendments.md`` 2026-11-19 (the choice); ``docs/pre_registration.md`` §6.3, §7.1.
    - ``docs/phase6_diagnostics.md`` 2026-11-12 (the core tier: 0.948 of null and 0.949 of effect
      replicates covered) and 2026-11-19, second entry (tier 2: 95 of 100 on their own
      permutations, width 1.008 of the stand-in's).
    - ``docs/preregistration_design_notes.md`` 2026-11-09 (the candidates and the rule).
    """
    perm = np.asarray(permuted_aucs, dtype=np.float64)
    if perm.ndim != 1 or perm.size == 0:
        raise ValueError("a permutation-shift interval needs at least one permuted AUC")
    _require_aucs(observed_auc, perm)
    if not 0.0 < level < 1.0:
        raise ValueError(f"level must lie in (0, 1); got {level}")
    q_lo, q_hi = np.quantile(perm, [(1.0 - level) / 2.0, (1.0 + level) / 2.0])
    return float(observed_auc - (q_hi - 0.5)), float(observed_auc - (q_lo - 0.5))


def label_permutation_p(observed_auc: float, permuted_aucs: npt.NDArray[np.floating]) -> float:
    """Test C's label-permutation p: ``(1 + #{AUC_perm >= AUC_obs}) / (B + 1)`` (§6.3).

    Raises
    ------
    ValueError
        If there is no permuted AUC, or the observed or any permuted AUC is not in [0, 1].
    """
    perm = np.asarray(permuted_aucs, dtype=np.float64)
    if perm.ndim != 1 or perm.size == 0:
        raise ValueError("a label-permutation p needs at least one permuted AUC")
    _require_aucs(observed_auc, perm)
    return float((1 + int(np.count_nonzero(perm >= observed_auc))) / (perm.size + 1))
