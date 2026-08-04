r"""Pooled-permutation null calibration for two-sample tests.

Implements the **permutation procedure** specified in
``docs/pre_registration.md`` §6.1: pool the two samples, draw
random partitions of the pooled set into two groups of the
original sizes, recompute the test statistic on each partition,
and report the empirical p-value

.. math::

   \\widehat{p} = \\frac{1 + \\#\\{T^{(b)} \\geq T_{\\mathrm{obs}}\\}}{B + 1}.

The ``+1`` numerator and ``B + 1`` denominator follow Phipson &
Smyth (2010) and yield a valid (super-uniform) p-value under any
null in the family of exchangeable distributions.

The harness is deliberately statistic-agnostic: callers pass any
``(X, Y) -> float`` callable as ``statistic_func``, so this same
permutation engine drives Test A (linear or RBF MMD), Test B
(per-level MMD), the Phase 6 controls, and any future statistic that
fits the same shape. (Test E was listed here until 2026-08-03; it was
removed from the protocol by the 2026-06-01 amendment — see
``pre_registration.md`` §6.5 — and the harness never referenced it in
code, only in this docstring.)

References
----------
- Chevyrev & Oberhauser (2022), "Signature Moments to Characterize
  Laws of Stochastic Processes", JMLR 23, §7.1: pooled-permutation
  test on the unbiased MMD² statistic.
- Alden, Horvath, Issa (2025), "Signature Maximum Mean Discrepancy
  Two-Sample Statistical Tests", arXiv:2506.01718, §3.1: same
  permutation procedure.
- Phipson & Smyth (2010), "Permutation P-values Should Never Be
  Zero: Calculating Exact P-values When Permutations are Randomly
  Drawn", Stat. Appl. Genet. Mol. Biol. 9(1).
- ``docs/pre_registration.md`` §6.1: ``(1 + #ge) / (B + 1)``,
  ``B = 10,000``.
- ``docs/phase3_diagnostics.md`` (seeding policy and the
  super-uniformity argument).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.mmd.kernels import _validate_sample

#: Pre-registered permutation count for headline tests
#: (``docs/pre_registration.md`` Appendix A). Re-exported here so
#: production callers can write ``permutation_test(..., B=B_PREREG)``
#: without rediscovering the constant.
B_PREREG: int = 10_000


class ProtocolViolationError(ValueError):
    """A pre-registered protocol constant was violated at a reportable call site."""


def require_prereg_permutations(
    n_permutations: int, *, context: str, exploratory_reason: str | None = None
) -> None:
    """Enforce ``B >= B_PREREG`` where a pre-registered verdict is produced.

    ``B_PREREG`` has been pinned since the project's first weeks, but until 2026-07-29
    **nothing enforced it**: every permutation entry point in the codebase guarded only
    ``B < 1``, so a production run at ``B = 200`` would have been accepted silently — and
    would have floored the achievable p-value at ``1/201`` while reporting a
    pre-registered test. Pinning a constant and enforcing it are different acts; this is the
    second one, modelled on :data:`gcpsig.paths.signature.LOCKED_DEPTHS`, which has carried
    its own guard from the start.

    The escape hatch is deliberately a **reason string, not a boolean**. A bare
    ``allow_small=True`` is cheap to pass and invisible afterwards; a reason is
    self-documenting, greppable, and awkward to write without thinking — which is the point,
    since sub-floor runs are legitimate (calibration, tests) and only need to be *visible*.

    Parameters
    ----------
    n_permutations
        The count about to be used.
    context
        What is being run, for the error message (e.g. ``"time-split replication verdict"``).
    exploratory_reason
        Non-``None`` marks the call as deliberately below the floor and returns without
        raising. Pass a reason, never a placeholder.

    Raises
    ------
    ProtocolViolationError
        If the count is below :data:`B_PREREG` and no reason was given.
    TypeError
        If ``exploratory_reason`` is not a string. Checked at runtime, not merely typed:
        the whole design point is that the opt-out is a *reason*, and ``True`` slipping in
        would reinstate the boolean flag this guard exists to avoid.

    References
    ----------
    - ``CLAUDE.md`` ("Do not use B < 10,000 for any pre-registered permutation test");
      ``docs/pre_registration.md`` Appendix A.
    """
    if exploratory_reason is not None:
        if not isinstance(exploratory_reason, str):
            raise TypeError(
                "exploratory_reason must be a string explaining the sub-floor run, "
                f"not {type(exploratory_reason).__name__} — a bare flag is the pattern "
                "this guard exists to avoid"
            )
        return
    if n_permutations < B_PREREG:
        raise ProtocolViolationError(
            f"{context}: B = {n_permutations} is below the pre-registered floor "
            f"B_PREREG = {B_PREREG}. Production runs must use at least the floor; if this "
            "is a calibration or test run, pass exploratory_reason='...' to mark it."
        )


@dataclass(frozen=True, eq=False)
class PermutationResult:
    """Result bundle from :func:`permutation_test`.

    Attributes
    ----------
    observed
        Test statistic on the original ``(X, Y)`` partition.
    permutation_distribution
        Length-``B`` array of statistics from the permuted
        partitions, in draw order.
    p_value
        Empirical right-tail p-value
        ``(1 + #{T_perm ≥ T_obs}) / (B + 1)``, per
        ``docs/pre_registration.md`` §6.1.
    B
        Number of permutations drawn. Equal to
        ``len(permutation_distribution)``; recorded as a separate
        field so callers can sanity-check the harness used the
        configured count.
    """

    observed: float
    permutation_distribution: npt.NDArray[np.float64]
    p_value: float
    B: int


def _resolve_rng(
    seed: int | None,
    n: int,
    m: int,
) -> np.random.Generator:
    """Build a ``Generator`` from an explicit seed or a stable default.

    Default policy (``seed = None``): derive a child seed from
    ``RNG_SEED`` via ``numpy.random.SeedSequence`` keyed on the
    sample sizes ``(n, m)``. Two calls with identical inputs and
    identical sizes therefore produce identical permutation
    streams, which is what reproducibility requires; callers that
    want statistically independent streams across calls (e.g. the
    Type-I uniformity calibration) **must** pass distinct explicit
    seeds.
    """
    if seed is None:
        ss = np.random.SeedSequence(entropy=[RNG_SEED, n, m])
        return np.random.default_rng(ss)
    return np.random.default_rng(seed)


def permutation_test(
    X: npt.NDArray[np.floating],
    Y: npt.NDArray[np.floating],
    statistic_func: Callable[[npt.NDArray[np.float64], npt.NDArray[np.float64]], float],
    B: int,
    *,
    seed: int | None = None,
) -> PermutationResult:
    """Pooled-permutation null calibration for an arbitrary two-sample statistic.

    Parameters
    ----------
    X, Y
        Feature-vector samples of shape ``(n, d)`` and ``(m, d)``,
        with ``n, m ≥ 1``. They must share the feature dimension
        ``d``; the harness pools them into ``Z`` of shape
        ``(n + m, d)``.
    statistic_func
        Callable returning a real-valued statistic on a single
        ``(X, Y)`` pair. Must be deterministic — randomness inside
        the statistic would invalidate the permutation calibration.
        Larger values are interpreted as more evidence against
        the null (right-tail testing).
    B
        Number of random pooled partitions to draw. Must be ``≥ 1``;
        production tests use ``B = 10_000`` per
        ``docs/pre_registration.md`` Appendix A. Use ``B_PREREG``
        for the locked value.
    seed
        Optional integer seed for reproducibility. ``None`` derives
        a stable child seed from ``RNG_SEED`` via
        ``SeedSequence(entropy=[RNG_SEED, n, m])`` — see
        :func:`_resolve_rng` for the policy.

    Returns
    -------
    PermutationResult
        Observed statistic, full permutation distribution, empirical
        right-tail p-value ``(1 + #ge) / (B + 1)``, and ``B``.

    Raises
    ------
    ValueError
        If ``B < 1``, or ``X``/``Y`` have inconsistent feature
        dimensions, or either sample is empty.
    """
    if B < 1:
        raise ValueError(f"B must be ≥ 1; got B={B}")
    Xa = _validate_sample("X", X)
    Ya = _validate_sample("Y", Y)
    if Xa.shape[1] != Ya.shape[1]:
        raise ValueError(
            f"X and Y must share feature dimension; got X.shape={Xa.shape}, Y.shape={Ya.shape}"
        )

    n = Xa.shape[0]
    m = Ya.shape[0]
    Z = np.vstack([Xa, Ya])
    rng = _resolve_rng(seed, n, m)

    observed = float(statistic_func(Xa, Ya))

    perm_stats = np.empty(B, dtype=np.float64)
    indices = np.arange(n + m)
    for b in range(B):
        rng.shuffle(indices)
        Xp = Z[indices[:n]]
        Yp = Z[indices[n:]]
        perm_stats[b] = float(statistic_func(Xp, Yp))

    n_ge = int(np.sum(perm_stats >= observed))
    p_value = (1.0 + n_ge) / (B + 1.0)

    return PermutationResult(
        observed=observed,
        permutation_distribution=perm_stats,
        p_value=p_value,
        B=B,
    )
