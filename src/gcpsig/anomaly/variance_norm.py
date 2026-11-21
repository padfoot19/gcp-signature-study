r"""Variance-norm scoring primitive for Phase 4's SigMahaKNN anomaly score.

Implements the SVD-fit-and-score primitive of Shao et al. (2023) — a
generalisation of the Mahalanobis distance that handles rank-deficient
empirical covariance matrices via a truncated singular value
decomposition. This is the per-corpus-point distance kernel that the
next chunk's :math:`k`-nearest-neighbour aggregator will consume.

Scope of this chunk (pre-registration §6.6)
-------------------------------------------
- :class:`VarianceNormState`: the centred-and-decomposed corpus state.
- :func:`fit_variance_norm`: build the state from a corpus signature
  matrix ``X ∈ ℝ^{n × m}``.
- :func:`score_query`: return the length-``n`` vector of variance-norm
  distances from each corpus point to a single query signature, with
  the three-branch logic of Shao 2023 Algorithm 1 step 3 (numerical-
  zero, out-of-subspace ``∞``, in-subspace quadratic form).

Deliberately **not** in this chunk: :math:`k`-NN aggregation, the
sliding-window scan, ranking, the enrichment / block-bootstrap step,
the Phase 6 controls runner, and any holdout-cache discipline.

No φ-scaling
------------
Phase 4 consumes the raw truncated signature ``S^{≤5}`` from
:func:`gcpsig.paths.signature.truncated_signature` — there is **no**
``c^n`` weighting. Two reasons, in priority order:

1. **Keeps the unblinding boundary clean.** The φ-scaling parameter
   ``c`` is selected at calibration per §9.1, on synthetic data, for Test A's MMD
   power; routing it through the variance norm would couple Phase 4's
   structural-blinding boundary to a Phase 3 tuning hyperparameter
   with no methodological motivation in the SVD-Mahalanobis setting.
2. **Asymptotic basis-invariance (Shao 2023 Theorem 4.3).** The
   variance norm is invariant to non-singular linear transforms of
   the feature space in the asymptotic, full-rank limit. Multiplying
   signature level ``n`` by ``c^n`` is exactly such a transform, so
   the in-subspace branch's algebra is invariant to φ-scaling in
   principle. The truncated SVD interacts with scaling in finite
   samples (which singular directions are retained depends on
   relative magnitudes), so this is a weaker argument and goes second.

Pairwise-difference formulation
-------------------------------
:func:`score_query` returns the per-corpus-point vector
``d_i = z_i^T V Σ^{−2} V^T z_i`` (with branch substitutions) where
``z_i = S_i − S_y`` is the raw signature difference. This is **not**
distance-to-corpus-mean. The next chunk's :math:`k`-NN aggregator
picks the :math:`k`-th smallest of these :math:`n` per-corpus
distances — a scalar :math:`k`-NN distance is only coherent when
there is one distance per corpus reference. Distance-to-mean
collapses the corpus to a single point and is incompatible with
pre-reg §6.6's ``k = 50`` formulation. The corpus mean ``μ`` cancels
in ``z_i = (S_i − μ) − (S_y − μ) = S_i − S_y``, so the centring step
shows up only in the SVD basis ``V`` (the column span of the centred
corpus), not in the difference itself.

Numerical constants
-------------------
Three constants govern the variance-norm primitive's branch behaviour
and SVD truncation; all are pinned as module-level publics so the
Phase 6 sibling runner can record each in its ``config_echo`` audit
table:

- :data:`ZERO_TOLERANCE` — ``‖z‖₂`` cutoff for the zero branch
  (Shao Algorithm 1 step 3(a)).
- :data:`SUBSPACE_THRESHOLD` — residual-ratio cutoff for the
  out-of-subspace branch (step 3(b)).
- :data:`SVD_RCOND_FACTOR` — per-element factor backing the default
  SVD truncation rcond ``max(n, m) * SVD_RCOND_FACTOR``
  (Algorithm 1 step 2).

None are tuning-set selected; the diagnostics file
(``docs/phase4_diagnostics.md``) justifies each choice. Override the
defaults via the keyword arguments to :func:`fit_variance_norm` and
:func:`score_query` only in unit tests probing the branch boundaries.

References
----------
- ``docs/pre_registration.md`` §6.6 (Phase 4 anomaly scan), §3.2
  (structural blinding), §7.4 Outcome 5, Appendix A row
  "Anomaly scan k-NN".
- ``docs/papers/shao_2023_sigmahaknn.pdf`` §3.1 (variance norm
  definition), §5.1.1 (Algorithm 1), Theorem 3.1 (the ``∞``-branch
  is load-bearing, not a numerical artefact), Theorem 4.3
  (linear-transform invariance).
- ``docs/phase4_diagnostics.md`` (this chunk's design notes).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt

__all__ = [
    "SUBSPACE_THRESHOLD",
    "SVD_RCOND_FACTOR",
    "ZERO_TOLERANCE",
    "VarianceNormState",
    "fit_variance_norm",
    "score_query",
]

#: Numerical-zero tolerance for the ``‖z‖₂ → 0`` branch of Shao 2023
#: Algorithm 1 step 3(a). Taken verbatim from the paper.
ZERO_TOLERANCE: Final[float] = 1e-15

#: Default residual-ratio threshold for the out-of-subspace branch of
#: Shao 2023 Algorithm 1 step 3(b). A query ``z`` is treated as outside
#: the corpus column span iff ``‖V V^T z − z‖₂ / ‖z‖₂ > SUBSPACE_THRESHOLD``,
#: in which case the variance norm is returned as ``+∞``.
#:
#: Shao 2023 §5.1.2 names the threshold and describes its purpose but
#: gives no numerical default. ``1e-3`` is the permissive choice: at
#: ``float64`` precision after SVD operations, a query genuinely lying in
#: the corpus span has a residual ratio of order
#: ``max(n, m) · eps · σ_max / σ_min``, sitting comfortably below ``1e-3``
#: for any non-degenerate corpus. The ``∞`` branch is the algorithm's
#: principled flag for "this query excites a direction the corpus never
#: lit up" (Shao 2023 Theorem 3.1); a permissive threshold triggers it
#: only when the geometric evidence is unambiguous. See
#: ``docs/phase4_diagnostics.md`` for the full justification.
SUBSPACE_THRESHOLD: Final[float] = 1e-3

#: Per-element factor backing the default SVD truncation rcond. The
#: default rcond consumed by :func:`fit_variance_norm` when its
#: ``rcond`` keyword is ``None`` is ``max(n, m) * SVD_RCOND_FACTOR``,
#: exactly matching :func:`numpy.linalg.pinv`'s default convention.
#: Set to ``float64`` machine epsilon — the strictest defensible
#: choice, retaining every numerically distinct singular direction.
#:
#: Exposed as a public constant (alongside :data:`ZERO_TOLERANCE` and
#: :data:`SUBSPACE_THRESHOLD`) so the Phase 6 sibling runner can
#: record its value in a ``config_echo`` audit table without reaching
#: into a private name.
SVD_RCOND_FACTOR: Final[float] = float(np.finfo(np.float64).eps)


@dataclass(frozen=True, eq=False)
class VarianceNormState:
    """Centred-and-decomposed corpus state for the variance norm.

    The state holds everything :func:`score_query` needs to evaluate
    Shao 2023's variance norm on any query signature: the corpus row
    mean ``μ`` (so a query can be re-centred), the centred corpus rows
    (so per-corpus-point differences can be formed without recomputing
    the centring), the right singular vectors ``Ṽ`` (the orthonormal
    basis of the corpus column span up to the truncation rank), and
    the corresponding singular values ``σ̃`` (whose squares give the
    Mahalanobis-form weights).

    The class is frozen for immutability of the fitted state and uses
    ``eq=False`` because NumPy-array equality returns an array, which
    is incompatible with the default dataclass-generated ``__eq__``.

    Attributes
    ----------
    mean
        Empirical row-mean of the input corpus, shape ``(m,)``.
        Exposed so callers can verify centring and so :func:`score_query`
        can subtract it from queries.
    centred_corpus
        Corpus rows after subtracting :attr:`mean`, shape ``(n, m)``.
        Float64. The rows of this array are the ``X_i`` of Shao 2023
        Algorithm 1; pairwise differences ``X_i − Y`` (where ``Y`` is
        the centred query) are formed from this array.
    right_singular_vectors
        Truncated right singular vectors ``Ṽ`` of the centred corpus,
        shape ``(m, k)`` with ``k = numerical_rank``. Columns are
        orthonormal in ``ℝ^m`` and span the column space of the
        centred corpus up to the truncation tolerance.
    singular_values
        Truncated singular values ``σ̃`` of the centred corpus, shape
        ``(k,)``. Strictly positive in float64 by the truncation rule.
    n_corpus
        Number of streams ``n`` in the corpus.
    feature_dim
        Signature feature dimension ``m``.
    numerical_rank
        Number ``k`` of singular values retained after truncation
        (``σ_i > max(n, m) · rcond · σ_max``). Bounded by ``min(n, m)``.
    """

    mean: npt.NDArray[np.float64]
    centred_corpus: npt.NDArray[np.float64]
    right_singular_vectors: npt.NDArray[np.float64]
    singular_values: npt.NDArray[np.float64]
    n_corpus: int
    feature_dim: int
    numerical_rank: int

    #: ``C @ V`` — the centred corpus in the corpus column span, shape ``(n, k)``.
    #:
    #: Query-**independent**, and that is the whole point. ``score_query`` formerly built
    #: ``W = (C − q) @ V`` and ``Z_proj = W @ Vᵀ`` inside the per-query call, at ``2·n·m·k``
    #: flops *per query*. Since ``(C − q) @ V = C@V − q@V``, the ``C@V`` half is the same
    #: matrix for every query in the scan — 5.3 M of them at archive scale
    #: (``docs/optimization_ledger.md`` row 16).
    corpus_projection: npt.NDArray[np.float64]
    #: ``‖C_i‖²`` per corpus row — lets ``‖C_i − q‖`` come from an identity rather than an
    #: ``(n, m)`` temporary built per query.
    corpus_sq_norms: npt.NDArray[np.float64]
    #: ``‖C_i − C_i V Vᵀ‖²``, the out-of-span residual energy per corpus row. Equal to
    #: ``corpus_sq_norms − ‖(C@V)_i‖²`` because the two components are orthogonal.
    corpus_perp_sq_norms: npt.NDArray[np.float64]


def fit_variance_norm(
    corpus: npt.NDArray[np.floating],
    *,
    rcond: float | None = None,
) -> VarianceNormState:
    r"""Fit the variance-norm state from a corpus signature matrix.

    Implements Shao 2023 Algorithm 1 steps 1–2: centre the rows of the
    corpus on their mean, then take a truncated singular value
    decomposition of the centred matrix.

    Parameters
    ----------
    corpus
        Corpus signature matrix of shape ``(n, m)`` with ``n ≥ 2``.
        Rows are individual stream signatures (e.g. the truncated
        signatures ``S^{≤5}`` of the network paths over a holdout set
        of windows). Coerced to ``float64`` internally.
    rcond
        SVD truncation tolerance. Singular values
        ``σ_i ≤ rcond · σ_max`` are discarded. ``None`` selects the
        :func:`numpy.linalg.pinv` default ``max(n, m) · eps_float64``,
        which is the strictest defensible choice — every numerically
        distinct singular direction is retained.

    Returns
    -------
    VarianceNormState
        Fitted state; pass to :func:`score_query` to evaluate the
        variance norm against any query signature.

    Raises
    ------
    ValueError
        If ``corpus`` is not 2-D, has fewer than 2 rows, has 0 columns,
        contains non-finite entries, or the numerical rank after
        truncation is zero (e.g. an all-identical corpus has zero
        centred mass and a singular SVD).

    Notes
    -----
    The numerical rank ``k`` is reported on the returned state so
    callers can audit the truncation. ``k == min(n, m) − 1`` (or
    ``k == n − 1`` when ``n ≤ m``) is the generic full-rank-after-
    centring outcome; smaller values indicate a degenerate corpus
    (e.g. a coordinate that is identically zero across the corpus).

    Determinism: :func:`numpy.linalg.svd` is deterministic for a given
    NumPy / LAPACK version on a given input, so the fitted state is
    byte-identical across repeated calls with the same corpus.

    References
    ----------
    Shao et al. (2023), Algorithm 1 steps 1–2. The truncation rule
    follows :func:`numpy.linalg.pinv`'s default — the standard rank
    tolerance for double-precision linear algebra.
    """
    arr = np.ascontiguousarray(corpus, dtype=np.float64)
    if arr.ndim != 2:
        raise ValueError(f"corpus must be 2-D (n, m); got ndim={arr.ndim}")
    n, m = arr.shape
    if n < 2:
        raise ValueError(f"corpus must contain at least 2 streams; got n={n}")
    if m < 1:
        raise ValueError(f"corpus must have at least 1 feature; got m={m}")
    if not np.all(np.isfinite(arr)):
        raise ValueError("corpus contains non-finite entries")

    mu = arr.mean(axis=0)
    centred = arr - mu

    # SVD of the centred corpus. full_matrices=False keeps the thin
    # decomposition: U shape (n, p), s shape (p,), Vt shape (p, m),
    # where p = min(n, m).
    u_unused, s, vt = np.linalg.svd(centred, full_matrices=False)
    del u_unused  # unused; kept for shape clarity

    rcond_effective = max(n, m) * SVD_RCOND_FACTOR if rcond is None else float(rcond)
    sigma_max = float(s[0]) if s.size > 0 else 0.0
    tol = rcond_effective * sigma_max
    # Strict inequality matches numpy.linalg.matrix_rank's convention
    # ("set values <= rcond * sigma_max to zero").
    keep = s > tol
    k = int(np.count_nonzero(keep))
    if k == 0:
        raise ValueError(
            "corpus has numerical rank 0 after centring; "
            "no SVD directions exceed the truncation tolerance "
            f"(rcond={rcond_effective:.3e}, sigma_max={sigma_max:.3e})"
        )

    sigma_tilde = np.ascontiguousarray(s[:k], dtype=np.float64)
    v_tilde = np.ascontiguousarray(vt[:k].T, dtype=np.float64)  # shape (m, k)

    corpus_projection = centred @ v_tilde
    corpus_sq_norms = np.einsum("ij,ij->i", centred, centred)
    # Orthogonal decomposition: ‖C_i‖² = ‖(CV)_i‖² + ‖C_i − (CV)_i Vᵀ‖². Clipped at zero
    # because the subtraction can land a hair below it when a row lies wholly in the span.
    corpus_perp_sq_norms = np.maximum(
        corpus_sq_norms - np.einsum("ij,ij->i", corpus_projection, corpus_projection), 0.0
    )

    return VarianceNormState(
        mean=mu,
        centred_corpus=centred,
        right_singular_vectors=v_tilde,
        singular_values=sigma_tilde,
        n_corpus=n,
        feature_dim=m,
        numerical_rank=k,
        corpus_projection=corpus_projection,
        corpus_sq_norms=corpus_sq_norms,
        corpus_perp_sq_norms=corpus_perp_sq_norms,
    )


def score_query(
    state: VarianceNormState,
    query: npt.NDArray[np.floating],
    *,
    subspace_threshold: float = SUBSPACE_THRESHOLD,
    zero_tolerance: float = ZERO_TOLERANCE,
) -> npt.NDArray[np.float64]:
    r"""Variance-norm distance from every corpus point to a single query.

    Implements Shao 2023 Algorithm 1 step 3 over all ``n`` corpus
    points, returning the length-``n`` vector of branch-evaluated
    distances. The three branches, applied per corpus point ``i`` to
    the difference ``z_i = S_i − S_y`` (the corpus mean ``μ`` cancels):

    - **Numerical-zero** — if ``‖z_i‖₂ < zero_tolerance``, return ``0``.
      Triggers when the query equals corpus point ``i`` to within
      ``float64`` noise.
    - **Out-of-subspace** — if
      ``‖V V^T z_i − z_i‖₂ / ‖z_i‖₂ > subspace_threshold``, return
      ``+∞``. Per Shao 2023 Theorem 3.1, this is *not* a numerical
      stand-in: the variance norm of a vector outside the corpus
      column span is genuinely infinite, and the ``∞`` is the
      algorithm's principled flag for "this query excites a direction
      the corpus has never lit up".
    - **In-subspace** — otherwise, return ``z_i^T V Σ^{−2} V^T z_i``.
      Equivalent to the squared Mahalanobis distance using the
      pseudo-inverse of the (un-normalised) corpus Gram matrix
      ``X̃^T X̃`` (cf. Shao 2023 Theorem 3.1, case 1).

    Parameters
    ----------
    state
        Fitted state from :func:`fit_variance_norm`.
    query
        Query signature, shape ``(feature_dim,)``. Coerced to
        ``float64`` internally.
    subspace_threshold
        Out-of-subspace branch threshold. Default
        :data:`SUBSPACE_THRESHOLD`.
    zero_tolerance
        Numerical-zero branch threshold on ``‖z_i‖₂``. Default
        :data:`ZERO_TOLERANCE`.

    Returns
    -------
    np.ndarray of float64, shape ``(state.n_corpus,)``
        Per-corpus-point variance-norm distances. Entries are
        non-negative; ``np.inf`` indicates the out-of-subspace branch.

    Raises
    ------
    ValueError
        If ``query`` is not 1-D, its length does not equal
        ``state.feature_dim``, it contains non-finite entries, or
        either threshold is non-positive.

    Notes
    -----
    Vectorised over the ``n`` corpus points: a single ``(n, k)``
    projection ``Z @ V`` replaces the per-point loop, and a single
    ``(n, m)`` reconstruction ``W @ V^T`` computes all residuals at
    once. Numerical precedence among the three branches is enforced
    by writing the in-subspace values first, overwriting with ``∞``
    where the residual ratio exceeds the threshold, then overwriting
    with ``0`` where the norm is below ``zero_tolerance`` — exactly
    the priority order in Shao 2023 Algorithm 1 step 3.

    The corpus-mean cancellation in ``z_i = S_i − S_y`` is performed
    implicitly: we subtract the mean from the query and form
    ``z_i = centred_corpus[i] − centred_query``, which is the same
    vector as ``corpus[i] − query`` but uses the float64 representation
    of the centred corpus that the fit step already paid for.

    References
    ----------
    Shao et al. (2023), Algorithm 1 step 3 (branch logic), §3.1
    (variance-norm definition), Theorem 3.1 (in-subspace vs.
    out-of-subspace cases).
    """
    if subspace_threshold <= 0.0:
        raise ValueError(f"subspace_threshold must be positive; got {subspace_threshold}")
    if zero_tolerance <= 0.0:
        raise ValueError(f"zero_tolerance must be positive; got {zero_tolerance}")

    y = np.ascontiguousarray(query, dtype=np.float64)
    if y.ndim != 1:
        raise ValueError(f"query must be 1-D (feature_dim,); got ndim={y.ndim}")
    if y.shape[0] != state.feature_dim:
        raise ValueError(
            f"query length {y.shape[0]} does not match state.feature_dim={state.feature_dim}"
        )
    if not np.all(np.isfinite(y)):
        raise ValueError("query contains non-finite entries")

    centred_query = y - state.mean
    V = state.right_singular_vectors  # noqa: N806 — (m, k)
    sigma = state.singular_values  # (k,)

    # The query-independent halves were paid for once at fit time (row 16). Everything
    # below is O(n·m + n·k) per query, where the previous form was O(n·m·k) — it built
    # `Z = C − q` and reconstructed `Z @ V @ Vᵀ` for all n rows on every call.
    query_projection = centred_query @ V  # (k,)
    corpus_dot_query = state.centred_corpus @ centred_query  # (n,)
    query_sq = float(centred_query @ centred_query)
    query_proj_sq = float(query_projection @ query_projection)

    # W_i = Vᵀ(C_i − q) = (CV)_i − Vᵀq
    W = state.corpus_projection - query_projection  # noqa: N806 — (n, k)

    # ‖C_i − q‖² by identity, avoiding an (n, m) temporary per query.
    norms_sq = state.corpus_sq_norms - 2.0 * corpus_dot_query + query_sq
    # The out-of-span parts are orthogonal to the span, so (C_perp)_i·q_perp reduces to
    # C_i·q − (CV)_i·(Vᵀq): the span components cancel exactly.
    perp_dot = corpus_dot_query - state.corpus_projection @ query_projection
    residuals_sq = state.corpus_perp_sq_norms - 2.0 * perp_dot + (query_sq - query_proj_sq)

    # THE IDENTITY IS UNSAFE EXACTLY WHERE THE ZERO BRANCH LIVES. ``a² − 2ab + b²`` cancels
    # catastrophically when the query sits *on* a corpus point — the regime the zero branch
    # exists to catch — turning a true ~0 into ~sqrt(eps·‖C‖²), which then trips the
    # out-of-subspace test and returns +inf where the answer is 0. Caught by
    # ``TestZeroBranch::test_within_tolerance_of_corpus_point_returns_zero``, and NOT by the
    # adversarial fixture written for this change, which made the CORPUS near-duplicate but
    # never placed a query near-coincident with a point.
    #
    # So: identity for the bulk, exact recomputation for the few rows close enough to the
    # query that cancellation could decide a branch. The suspect set is the query's
    # near-neighbours, so the ``(n_suspect, m)`` temporary costs nothing.
    cancellation_floor = 8.0 * float(np.finfo(np.float64).eps) * (state.corpus_sq_norms + query_sq)
    suspect = norms_sq < np.maximum(cancellation_floor, (16.0 * zero_tolerance) ** 2)
    if bool(np.any(suspect)):
        delta = state.centred_corpus[suspect] - centred_query
        norms_sq[suspect] = np.einsum("ij,ij->i", delta, delta)
        delta_perp = delta - (delta @ V) @ V.T
        residuals_sq[suspect] = np.einsum("ij,ij->i", delta_perp, delta_perp)

    norms = np.sqrt(np.maximum(norms_sq, 0.0))
    residuals = np.sqrt(np.maximum(residuals_sq, 0.0))
    inv_sigma_sq = 1.0 / (sigma * sigma)
    in_subspace = (W * W) @ inv_sigma_sq  # (n,)

    out: npt.NDArray[np.float64] = np.array(in_subspace, dtype=np.float64, copy=True)
    # Out-of-subspace overwrites in-subspace; numerical-zero overwrites both.
    # ``safe_norms`` guards the residual ratio against the zero branch
    # (which would otherwise divide by ~zero before being overwritten).
    safe_norms = np.where(norms < zero_tolerance, 1.0, norms)
    out_of_subspace = residuals > subspace_threshold * safe_norms
    out[out_of_subspace] = np.inf
    out[norms < zero_tolerance] = 0.0
    return out
