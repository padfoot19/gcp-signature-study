r"""Pooled-permutation null calibration for two-sample tests.

Implements the **permutation procedure** specified in
``docs/pre_registration.md`` §6.1: pool the two samples, draw
random partitions of the pooled set into two groups of the
original sizes, recompute the test statistic on each partition,
and report the empirical p-value

.. math::

   \widehat{p} = \frac{1 + \#\{T^{(b)} \geq T_{\mathrm{obs}}\}}{B + 1}.

The ``+1`` numerator and ``B + 1`` denominator follow Phipson &
Smyth (2010) and yield a valid (super-uniform) p-value under any
null in the family of exchangeable distributions.

The harness is deliberately statistic-agnostic: callers pass any
``(X, Y) -> float`` callable as ``statistic_func``.

**Who actually calls it, enumerated 2026-12-08 rather than asserted**
(first enumerated 2026-09-01). Test A (`supervised/test_a.py`, two call
sites) and the §6.9.4 battery test (`alternatives/timing_archive.py`,
three) — five call sites in `src/`. The §6.7 Phase-5 verdict layer
(`network/phase5.py`) called it until 2026-12-04 (`ce776284`) and now
calls :func:`gram_permutation_test`, which makes this engine's draws on
a pooled Gram built once (five call sites). §7.8-D2's era check and
§9.5's sizing reach probe call :func:`linear_sum_permutation_test` (below;
§9.5's calibration of E called it too until its retirement, amendment
2026-12-08, seventh entry).
Until round 1 (C5) this paragraph still named Phase 5 and ten call sites.

**Who does not, though this docstring used to say they did.** Test B
runs its own loop, because it shares one index stream across levels
(`supervised/test_b.py`); and the
§9 event-set calibration and the §6.8 era-uniformity control run
`fast_*_permutation_test` / `block_restricted_level_permutation_test`,
because `event_set_calibration` declares this engine "infeasible" at
its scale and computes the identical statistics through sufficient
sums. Two of the three named consumers were wrong.

§7.8-D2's era check, in the real check (and in §9.5's calibration of E
until §9.5 was retired), scores Test A through
:func:`linear_sum_permutation_test` (the owner's
decision of 2026-12-06): this engine's draws and observed statistic, its
statistic formed from sums, and a guard band that hands every draw near
the observed statistic back to :func:`~gcpsig.mmd.statistic.linear_mmd_squared`
so the p is this engine's (``docs/optimization_ledger.md`` row 26).

That is worth stating precisely rather than tidying away: it means a
fix to this engine does **not** propagate to Test B or to the §9
calibration. Only the seed rule, `_resolve_rng`, is shared: all three
import it, so a change to it moves them together. Test B kept its own
copy until 2026-11-12, when the `supervised/` round's reuse lens showed
a change here would have moved Test A and the §9 fast path and left
Test B behind (chunk 1, R2). The same fact is why
`tests/audit/test_permutation_floor_wiring.py` has to match
`*_permutation_test` rather than this function's name — a walk keyed
on the engine alone reported a clean roster while three such loops ran
outside it. (Test E was listed here until 2026-08-03; it was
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
from typing import Final

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.mmd.kernels import _validate_sample
from gcpsig.mmd.statistic import linear_mmd_squared, unbiased_mmd_squared_from_grams

#: Pre-registered permutation count for headline tests
#: (``docs/pre_registration.md`` Appendix A). Re-exported here so
#: production callers can write ``permutation_test(..., B=B_PREREG)``
#: without rediscovering the constant.
B_PREREG: Final[int] = 10_000
#: ``Final`` since 2026-08-27. It was a plain ``int`` while every other locked constant in
#: the project — ``RNG_SEED`` (config.py), ``LOCKED_DEPTHS`` and ``LOCKED_PHI_C_GRID``
#: (paths/signature.py) — was ``Final``. That matters more here than elsewhere: the guard
#: reads this by module-global lookup at call time, so `gcpsig.mmd.permutation.B_PREREG = 10`
#: in a notebook or conftest disabled the floor at all 10 `src/` call sites at once (16 with
#: tests), and
#: `mypy --strict` said nothing.
#:
#: It is **not** the only constant with that property, and this comment claimed it was until
#: 2026-09-01. Demonstrated on shipped code: rebinding `gcpsig.paths.signature.LOCKED_DEPTHS`
#: makes `_validate_depth(2)` return instead of raising, and the same works for
#: `LOCKED_PHI_C_GRID` / `require_prereg_c` — the two constants this comment names as its own
#: models — plus the Appendix-A constants in `anomaly/{scan,enrichment}.py`. `Final` does not
#: prevent it: it is a type annotation with no runtime effect, and all of those are already
#: `Final`. What `Final` buys is that `mypy --strict` now objects; the runtime hole is
#: general, and saying otherwise told a reader the other locked constants were safe.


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

    def __post_init__(self) -> None:
        """Enforce the ``B == len(permutation_distribution)`` invariant the docstring claims.

        That field is documented as "recorded as a separate field so callers can
        sanity-check the harness used the configured count" — a claim with nothing behind it
        until 2026-08-27. Any path that truncates or partially fills ``perm_stats`` (an
        exception-tolerant loop, a resumed run) would otherwise produce a bundle reporting
        ``B = 10_000`` over a shorter distribution, with the p-value denominator taken from
        the wrong count and the bundle still describing itself as correct.
        """
        # `ndim` is checked as well as length, and not for tidiness: without it,
        # `shape[0]` and `shape[-1]` are interchangeable on the 1-D array this always holds,
        # so a mutant swapping them survives — measured 2026-08-27. The dataclass is public
        # and constructible directly, so a 2-D distribution is reachable by a caller even
        # though `permutation_test` never builds one, and it would make the length check
        # read the wrong axis.
        if self.permutation_distribution.ndim != 1:
            raise ValueError(
                "permutation_distribution must be 1-D (B,); got shape "
                f"{self.permutation_distribution.shape}"
            )
        # With the `ndim != 1` guard directly above, `shape[0]` and `shape[-1]` are
        # provably the same index here — a one-element tuple has one element. The mutant
        # swapping them is therefore EQUIVALENT, and equivalent by a check two lines up
        # rather than by an assumption about callers. That distinction is the point: the
        # same "they cannot differ" reasoning was applied to `statistic.py`'s shape reads
        # earlier on 2026-08-27 and was WRONG there, because the squareness that made them
        # equal was established *after* the reads, not before. Stated so the next campaign
        # can check the argument instead of re-adjudicating the mutant.
        drawn = int(self.permutation_distribution.shape[0])
        if drawn != self.B:
            raise ValueError(
                f"PermutationResult.B={self.B} disagrees with len(permutation_distribution)={drawn}"
            )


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

    Notes
    -----
    **The p-value's resolution is bounded by the sample, not by ``B``.** There are only
    ``C(n + m, n)`` distinct pooled partitions, so with ``n = m = 5`` the null has at most
    252 distinct values however large ``B`` is, while the reported p-value is quoted as
    ``(1 + #ge) / (B + 1)`` and reads as if it resolved ``1/(B + 1)``. At the pre-registered
    ``B = 10,000`` that is a quoted precision of 1e-4 against an achievable ~1/252 — and
    :func:`require_prereg_permutations` positively *forces* the large ``B``.

    This is disclosed rather than guarded, because the production geometries are nowhere
    near saturation: Phase 5 runs window counts in the tens to hundreds, so ``C(n + m, n)``
    exceeds ``B`` by hundreds of orders of magnitude.

    **One consumer reaches small groups: §7.8-D2's era check**, whose smallest epochs can carry
    two pseudo-events and few matched baselines. There a calibrated Test A failed the per-epoch
    K–S rule 60 times in 60 at ``C(n + m, n) = 6``, and float rounding of a re-drawn observed
    partition lost its tie in 89 of 200 replicates at 2 + 2 windows, against Phipson & Smyth's
    count of it (review, ``controls/runners/`` chunk 5, conformance F1 and F2). The check
    therefore refuses a set with fewer than 45 labelings, and its producer merges epochs until
    none remains (amendment 2026-10-01, fifth entry). At that floor the rule held its nominal size
    on the real path, with the float ties in place (``docs/phase6_diagnostics.md`` 2026-10-01,
    fourth entry). The tie rounding itself is left to an ``mmd/`` round.

    *(This paragraph also cited §9's event-set calibration, at n = 450 against m = 4,500,
    until 2026-09-01. That geometry is real but it is not a geometry of **this** function:
    `controls.runners.event_set_calibration` declares `permutation_test` "infeasible" at that
    scale and runs its own sufficient-sum loops. Half the evidence for not guarding the hazard
    came from code that never reaches the hazard.)* The regime that would matter is a small-sample
    exploratory run, where the honest reading of a p-value is the coarser grid. Raised by
    `/code-review xhigh` 2026-08-27; `tests/mmd/test_permutation.py` already records the
    ``C(10,5) = 252`` arithmetic for its own fixture sizing.

    Raises
    ------
    ValueError
        If ``B < 1``, or ``X``/``Y`` have inconsistent feature
        dimensions, or either sample is empty, or the test statistic
        is non-finite on the observed partition or on any permutation
        (see the guard below for why that case is refused rather than
        reported).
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

    return _result(observed, perm_stats, B)


def _result(observed: float, perm_stats: npt.NDArray[np.float64], B: int) -> PermutationResult:
    """Refuse a non-finite statistic, then count: the right-tail p ``(1 + #{T* ≥ T}) / (B + 1)``.

    Shared by :func:`permutation_test`, :func:`gram_permutation_test` and
    :func:`linear_sum_permutation_test`, so the three engines refuse and count alike.
    """
    if not np.isfinite(observed) or not np.isfinite(perm_stats).all():
        # A non-finite statistic does not merely give a wrong p-value — it gives the
        # SMALLEST ATTAINABLE one. `nan >= nan` is False for every permutation, so
        # `n_ge = 0` and `p = 1/(B + 1)`: maximal significance, reported silently, from
        # data that carries no information at all. Measured 2026-08-27: one NaN
        # coordinate in an 8x4 sample returns `observed=nan, p_value=0.001` at B = 999,
        # exactly the floor. Nothing upstream catches it — `_validate_sample` does not
        # test finiteness, and `np.maximum`/`np.exp`/`np.median` all propagate NaN
        # without a warning, so even `filterwarnings = "error"` does not fire.
        #
        # Raising here rather than in `_validate_sample` is deliberate: this is the layer
        # that turns a statistic into a reported verdict, it costs one pass over an array
        # already in cache, and it also catches a non-finite statistic produced from
        # perfectly finite inputs (overflow in a high-depth signature norm), which an
        # input check never would.
        n_bad = int((~np.isfinite(perm_stats)).sum())
        raise ValueError(
            f"non-finite test statistic: observed={observed!r}, "
            f"{n_bad} of {B} permutation statistics non-finite. A non-finite statistic "
            f"yields p = 1/(B+1), the smallest attainable p-value, so this is refused "
            f"rather than reported. Check the feature matrices for NaN/inf."
        )

    n_ge = int(np.sum(perm_stats >= observed))
    p_value = (1.0 + n_ge) / (B + 1.0)

    return PermutationResult(
        observed=observed,
        permutation_distribution=perm_stats,
        p_value=p_value,
        B=B,
    )


def gram_permutation_test(
    X: npt.NDArray[np.floating],
    Y: npt.NDArray[np.floating],
    pooled_gram: Callable[
        [npt.NDArray[np.float64], npt.NDArray[np.float64]], npt.NDArray[np.float64]
    ],
    B: int,
    *,
    seed: int | None = None,
) -> PermutationResult:
    """Run :func:`permutation_test` for a kernel MMD² whose pooled Gram is built once.

    The statistic is the unbiased MMD² of a kernel whose pooled Gram does not change under
    relabelling.

    ``pooled_gram(X, Y)`` returns the kernel Gram of ``Z = X ∪ Y``, rows in that order: for the
    RBF kernel at the median-heuristic σ, which is computed on the pooled sample and so is the
    same for every partition of it, and for the linear kernel. Each draw is
    :func:`permutation_test`'s own (the same seed resolution and the same in-place shuffles of one
    index array); its statistic reads the Gram's three blocks, gathered in the shuffled order,
    through :func:`gcpsig.mmd.statistic.unbiased_mmd_squared_from_grams`, as the statistic built
    from the permuted samples does.

    It returns what :func:`permutation_test` returns with that statistic to the last places, and
    bit for bit where each Gram entry depends only on its pair of rows. That held on the
    i7-9750H's OpenBLAS kernels at Phase 5's production geometry, 468 + 4,680 windows, on every
    draw read. On an AVX-512 kernel an entry's last place can depend on where its rows sit in the
    product: on Vanda's Xeon 8452Y one of Phase 5's nine tests moved by at most two last places
    on a few draws, and no p moved (``docs/optimization_ledger.md``, row 23, ≤ULP). The faster
    form, each draw from ``z'Kz`` and the Gram's row sums, agreed only to 5.5e-11 relative there
    and is not used.

    Raises
    ------
    ValueError
        As :func:`permutation_test` raises; and if ``pooled_gram`` does not return the pooled
        sample's square Gram.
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
    K = np.asarray(pooled_gram(Xa, Ya), dtype=np.float64)
    if K.shape != (n + m, n + m):
        raise ValueError(f"the pooled Gram is {K.shape}, not ({n + m}, {n + m})")
    rng = _resolve_rng(seed, n, m)

    def statistic(x: npt.NDArray[np.intp], y: npt.NDArray[np.intp]) -> float:
        return float(
            unbiased_mmd_squared_from_grams(K[np.ix_(x, x)], K[np.ix_(y, y)], K[np.ix_(x, y)])
        )

    indices = np.arange(n + m)
    observed = statistic(indices[:n].copy(), indices[n:].copy())
    perm_stats = np.empty(B, dtype=np.float64)
    for b in range(B):
        rng.shuffle(indices)
        perm_stats[b] = statistic(indices[:n], indices[n:])
    return _result(observed, perm_stats, B)


#: Half of float64's machine epsilon: the unit roundoff ``u`` of a rounding-error bound.
_UNIT_ROUNDOFF: Final[float] = float(np.finfo(np.float64).eps) / 2.0
#: :func:`linear_sum_permutation_test`'s guard band, as a multiple of a worst-case bound on either
#: engine's rounding of one statistic. A draw whose sum-form value lies within the band of the
#: observed statistic is evaluated by :func:`gcpsig.mmd.statistic.linear_mmd_squared` instead.
SUM_ENGINE_GUARD: Final[float] = 1024.0


def _linear_mmd_from_sums(
    t_x: npt.NDArray[np.float64],
    q_x: float,
    t_y: npt.NDArray[np.float64],
    q_y: float,
    n: int,
    m: int,
) -> float:
    """Return the unbiased linear MMD² from each group's row sum ``t`` and squared norms ``q``.

    ``Σ_{i≠j}⟨x_i, x_j⟩ = ‖Σ_i x_i‖² − Σ_i ‖x_i‖²``; the three terms are then combined as
    :func:`gcpsig.mmd.statistic.unbiased_mmd_squared_from_grams` combines them, operation for
    operation, so on integer-valued samples (every sum exact) the two are the same bits.
    """
    sum_xx = float(t_x @ t_x) - q_x
    sum_yy = float(t_y @ t_y) - q_y
    sum_xy = float(t_x @ t_y)
    term_xx = sum_xx / (n * (n - 1))
    term_yy = sum_yy / (m * (m - 1))
    term_xy = 2.0 * sum_xy / (n * m)
    return float(term_xx + term_yy - term_xy)


def linear_sum_permutation_test(
    X: npt.NDArray[np.floating],
    Y: npt.NDArray[np.floating],
    B: int,
    *,
    seed: int | None = None,
) -> PermutationResult:
    r"""Run :func:`permutation_test` with :func:`~gcpsig.mmd.statistic.linear_mmd_squared`, by sums.

    The same test, the same draws: :func:`permutation_test`'s seed resolution and its in-place
    shuffles of one index array, and its observed statistic, ``linear_mmd_squared(X, Y)`` itself.
    Each draw's statistic is formed from sufficient sums instead of three rebuilt Grams: the
    smaller group's rows gathered and summed (``t``), its squared norms summed (``q``), the other
    group's both by subtraction from the pool's, and the unbiased estimator from them
    (``‖t‖² − q`` for each group's off-diagonal sum, ``⟨t_x, t_y⟩`` for the cross sum). O(n·d)
    a draw for the gathered group, against O((n + m)²·d).

    **Its callers are §7.8-D2's era check and §9.5's sizing reach probe.** The era check
    (:func:`gcpsig.controls.runners.era_check.epoch_replicate_p`), in the real check, by the owner's
    decision of 2026-12-06 (``docs/preregistration_design_notes.md`` 2026-12-06, fifth entry, item
    3); and the probe's sizing (:func:`gcpsig.controls.runners.e_calibration.sizing_p` with
    ``engine="sum"``), the engine the owner chose that night for §9.5's sizing in the real run
    (ninth entry, item 1, Q12; the pilot's sizing kept production's engine). §9.5's calibration of
    E, which called it through both, is retired (amendment 2026-12-08, seventh entry). Test A's
    headline, Test B and every other caller keep their own engines.

    **The guard band, and why the p is production's.** The sum form and the Gram form round
    differently, so a draw's two values differ in their last places. That moves a p only where a
    draw sits within those last places of the observed statistic, and one case puts it there
    routinely: a draw that redraws the observed partition (or one equal to it as a multiset of
    rows) ties the observed statistic in exact arithmetic, and :func:`permutation_test` breaks
    that tie by its own rounding. At small permutation groups it redraws the observed partition
    often (about B/45 times at the era check's floor of 45 labelings). Measured on the
    workstation, 20 replicates of 2,000 draws: a sum form without the band changed the p in 11 of
    20 at 2 + 8 rows, 15 of 20 at 2 + 20 and 2 of 20 at 3 + 30, and in none at 5 + 50 or larger.
    So every draw whose sum-form value lies within ``SUM_ENGINE_GUARD · u · (d + 2(n + m) + 64) ·
    S`` of the observed statistic is evaluated by ``linear_mmd_squared`` on the permuted rows, as
    :func:`permutation_test` evaluates it, and carries its value to the bit. Here ``u`` is the
    unit roundoff and ``S = R_x²/(n(n−1)) + R_y²/(m(m−1)) + 2R_xR_y/(nm)``, with ``R`` a group's
    summed row norms: by Cauchy–Schwarz ``S`` bounds the sum of the absolute products each term
    accumulates, so ``u · (d + 2(n + m) + 64) · S`` is, up to a small constant, a worst-case
    bound on either engine's rounding of the draw. A draw outside the band is compared by its
    sum-form value; its Gram-form value lies on the same side of the observed statistic, so the
    count of draws at or above it, and the p, are :func:`permutation_test`'s whenever the two
    forms differ by less than half the band.

    Measured at the era check's geometry (``docs/optimization_ledger.md`` row 26,
    ``docs/phase6_diagnostics.md`` 2026-12-06, second entry): see there for the largest
    difference found against the band and the p-values compared.

    Parameters
    ----------
    X, Y
        Feature-vector samples of shape ``(n, d)`` and ``(m, d)``, ``n, m ≥ 2``.
    B
        Number of random pooled partitions, ``≥ 1``.
    seed
        As :func:`permutation_test`'s.

    Returns
    -------
    PermutationResult
        The observed statistic (``linear_mmd_squared(X, Y)``), each draw's statistic, the
        Phipson–Smyth p and ``B``. A draw outside the band carries its sum-form value, within the
        last places of :func:`permutation_test`'s.

    Raises
    ------
    ValueError
        As :func:`permutation_test` with :func:`~gcpsig.mmd.statistic.linear_mmd_squared`
        raises: ``B < 1``, inconsistent dimensions, an empty sample or one of fewer than two
        rows, and a non-finite statistic.

    References
    ----------
    - Gretton et al. (2012), JMLR 13, Lemma 6: the unbiased MMD² estimator.
    - Phipson & Smyth (2010): ``(1 + #{T* ≥ T}) / (B + 1)``.
    - Higham (2002), *Accuracy and Stability of Numerical Algorithms*, 2nd ed., §3.1: the
      ``γ_k = k·u/(1 − k·u)`` bound on a computed sum of products.
    - ``docs/optimization_ledger.md`` rows 18 (the §9 calibration's fast path, the same sums
      per level) and 26 (this engine).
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
    observed = float(linear_mmd_squared(Xa, Ya))

    norms_sq = np.einsum("ij,ij->i", Z, Z)
    norms = np.sqrt(norms_sq)
    t_pool = Z.sum(axis=0)
    q_pool = float(norms_sq.sum())
    r_pool = float(norms.sum())
    band = SUM_ENGINE_GUARD * _UNIT_ROUNDOFF * (Z.shape[1] + 2 * (n + m) + 64)
    gather_x = n <= m

    perm_stats = np.empty(B, dtype=np.float64)
    indices = np.arange(n + m)
    for b in range(B):
        rng.shuffle(indices)
        side = indices[:n] if gather_x else indices[n:]
        t_side = Z[side].sum(axis=0)
        q_side = float(norms_sq[side].sum())
        r_side = float(norms[side].sum())
        t_rest, q_rest = t_pool - t_side, q_pool - q_side
        r_rest = max(r_pool - r_side, 0.0)
        if gather_x:
            value = _linear_mmd_from_sums(t_side, q_side, t_rest, q_rest, n, m)
            r_x, r_y = r_side, r_rest
        else:
            value = _linear_mmd_from_sums(t_rest, q_rest, t_side, q_side, n, m)
            r_x, r_y = r_rest, r_side
        scale = r_x * r_x / (n * (n - 1)) + r_y * r_y / (m * (m - 1)) + 2.0 * r_x * r_y / (n * m)
        if abs(value - observed) <= band * scale:
            value = float(linear_mmd_squared(Z[indices[:n]], Z[indices[n:]]))
        perm_stats[b] = value
    return _result(observed, perm_stats, B)
