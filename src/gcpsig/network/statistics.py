r"""Cross-egg matrix constructors and their summaries — the study-agnostic core.

Two matrix **constructors** — :func:`correlation_matrix`, which builds the
Phase-5 primary object M_b itself, and :func:`cosine_normalise`, which builds
``D⁽²⁾`` — then three scalar summaries of an ``N × N`` matrix ``M``, a single
entry point returning the triple, and one exploratory localisation diagnostic.
(``correlation_matrix`` is the odd one out in a module named for summaries: it
takes a *rectangular* ``(n_series, n_samples)`` array and returns a matrix. It
lives here because it is study-agnostic, and it moved here with the 2026-06-24
M_b amendment.)
These functions contain **no** event-, window-, or signature-specific
logic and depend on **NumPy only**: ``gcpsig.network.phase5`` builds the
Phase-5 primary matrix **M_b** (the per-second cross-egg correlation) and
the exploratory ``D⁽²⁾`` and feeds them here — a signature-Gram builder fed
the superseded kernel until it was retired; it was deleted on 2026-12-06, and
``gcpsig.network.matrix`` now holds only ``PHASE5_DEPTH`` — and Study 2's
correlation-structure arm imports the same functions
verbatim on its own matrices. Keep this module dependency-free so that
import stays clean.

The three frozen summaries (``docs/pre_registration.md`` §6.7, as pinned
in ``docs/preregistration_design_notes.md`` 2026-06-14):

- ``offdiagonal_mean(M)`` — mean of the off-diagonal entries.
- ``spectral_radius(M)`` — largest eigenvalue modulus ``max_i |λ_i|``.
  For the Phase-5 kernel matrix (a positive-semidefinite Gram matrix)
  this coincides with ``λ_max``.
- ``participation_ratio(M)`` — the **spectral** participation ratio
  ``(tr M)² / tr(M²) = (Σ λ_i)² / Σ λ_i²``, the effective number of
  significant eigenvalues (``1`` = one dominant mode, ``N`` = flat
  spectrum). Computed from traces, without an eigendecomposition.

``matrix_summary_triple(M)`` returns all three as a
:class:`MatrixSummaryTriple` named tuple — the per-window feature vector
Phase 5 stacks for the MMD.

``leading_eigenvector_participation(M)`` is the **exploratory** §7.8 B1
diagnostic (``docs/preregistration_design_notes.md`` 2026-06-14): the
inverse participation ratio of the dominant eigenvector, ``1/IPR ∈
[1, N]``, measuring how many *components* (eggs) carry the dominant mode
— distinct from the spectral participation ratio, which counts *modes*.
It is logged, never a Phase-5 primary.

References
----------
- ``docs/pre_registration.md`` §6.7 (the three summaries), §7.8 B1
  (localisation reading).
- ``docs/preregistration_design_notes.md`` 2026-06-14 (spectral-PR
  freeze; the 1/IPR exploratory diagnostic).
"""

from __future__ import annotations

from typing import NamedTuple

import numpy as np
import numpy.typing as npt


class MatrixSummaryTriple(NamedTuple):
    """The three §6.7 summaries of a kernel matrix, in feature-vector order.

    A plain ``tuple`` subclass, so ``np.asarray(triple, dtype=float)``
    yields the length-3 feature vector ``(offdiagonal_mean,
    spectral_radius, participation_ratio)`` Phase 5 feeds to the MMD.
    """

    offdiagonal_mean: float
    spectral_radius: float
    participation_ratio: float


def _as_square_matrix(M: npt.ArrayLike, *, min_n: int = 1) -> npt.NDArray[np.float64]:
    """Coerce ``M`` to a contiguous ``float64`` square matrix of side ``≥ min_n``."""
    arr = np.ascontiguousarray(M, dtype=np.float64)
    if arr.ndim != 2 or arr.shape[0] != arr.shape[1]:
        raise ValueError(f"M must be a square 2-D matrix; got shape {arr.shape}")
    if arr.shape[0] < min_n:
        raise ValueError(f"M must have side ≥ {min_n}; got N={arr.shape[0]}")
    if not np.all(np.isfinite(arr)):
        raise ValueError("M must be finite (no NaN/inf)")
    return arr


def _is_symmetric(A: npt.NDArray[np.float64]) -> bool:
    """Return whether ``A`` equals its transpose to floating tolerance."""
    return bool(np.allclose(A, A.T, rtol=1e-10, atol=1e-12))


def cosine_normalise(M: npt.ArrayLike) -> npt.NDArray[np.float64]:
    r"""Cosine-normalise a square matrix: ``D_ij = M_ij / √(M_ii M_jj)``.

    Maps a Gram/covariance-like matrix to a correlation-like matrix with a
    unit diagonal, dividing out per-row magnitude. For a positive-semidefinite
    ``M`` (a Gram matrix) the result is PSD with unit diagonal — a correlation
    matrix. Phase 5 uses it for the exploratory second-moment matrix
    ``D⁽²⁾`` — the retired cosine-level-1 primary ``C⁽¹⁾`` also used it, but
    the current M_b primary is a Pearson correlation and does not
    (:func:`correlation_matrix`); it is a pure matrix operation with no
    Phase-5 specifics, so Study 2's correlation-structure arm can reuse it.

    Parameters
    ----------
    M
        Square ``N × N`` matrix with strictly positive diagonal (true of a
        Gram matrix of non-degenerate vectors), ``N ≥ 1``.

    Returns
    -------
    np.ndarray of float64, shape ``(N, N)``
        The cosine-normalised matrix; a fresh array (``M`` is not mutated).

    Raises
    ------
    ValueError
        If any diagonal entry is non-positive (the normalisation is undefined).
    """
    A = _as_square_matrix(M, min_n=1)
    diagonal = np.diag(A)
    if np.any(diagonal <= 0.0):
        raise ValueError("cosine_normalise requires strictly positive diagonal entries")
    inv_sqrt = 1.0 / np.sqrt(diagonal)
    out: npt.NDArray[np.float64] = A * np.outer(inv_sqrt, inv_sqrt)
    return out


def correlation_matrix(increments: npt.ArrayLike) -> npt.NDArray[np.float64]:
    r"""Cross-row Pearson correlation matrix of ``increments`` (one row per series).

    ``increments`` is ``(n_series, n_samples)`` — e.g. one row per egg, the
    de-meaned per-second z-increment series over a window. The Pearson
    correlation (:func:`numpy.corrcoef`, which de-means each row) is the cosine
    of the de-meaned series, so this is the **per-second cross-egg correlation
    matrix M_b** — the Phase-5 primary (``docs/pre_registration.md`` §6.7, as
    corrected by the 2026-06-24 amendment) and the Study-2 §15
    correlation-structure object, shared verbatim from this study-agnostic core.

    Unlike the cosine-normalised level-1 *signature* Gram, de-meaning the
    increments removes the shared deterministic mode (the §5.1
    time-augmentation channel + cumulative drift) that otherwise dominates the
    signature and pegs its spectrum at ``λ_max ≈ N``; M_b's spectrum instead
    tracks the inter-egg correlation (``λ_max = 1 + (N−1)ρ`` under
    equicorrelation). See ``docs/amendments.md`` 2026-06-24.

    That identity is a **population** statement and is exact only of the population
    matrix. The *sample* matrix this function returns sits well above it under the
    null: at Phase-5 production geometry (``N = 65``, ``T = 900``) the null
    ``λ_max`` is ``1.568`` (replicate sd ``0.026``) against the identity's ``1.000``.
    That offset is the Marchenko–Pastur bulk, but the bulk's *asymptotic* upper edge
    ``(1 + √(N/T))² = 1.610`` is not its finite-sample value: at ``N = 65`` the null
    ``λ_max`` sits ``0.042`` below it. The identity becomes a good approximation only
    from ``ρ ≈ 0.02``, where the sample ``λ_max`` exceeds it by about 5% (about 10% at
    ``ρ = 0.01``). The comparative claim the docstring rests on is unaffected — the
    retired signature Gram was pegged at ``λ_max ≈ N`` *regardless of* ρ, whereas
    this moves with it — and the offset is common to both arms at matched
    ``(N, T)``, which is why §6.7's matched-baseline rule matters.

    References
    ----------
    - Pearson correlation of de-meaned series; :func:`numpy.corrcoef`.
    - Marchenko & Pastur (1967), *Distribution of eigenvalues for some sets of
      random matrices* — the asymptotic bulk edge above. Not held in
      ``docs/papers/``.
    - ``docs/phase5_diagnostics.md`` 2026-09-08 — the null ``λ_max`` and the
      ``ρ``-dependence quoted above (re-measured 2026-09-10).
    - ``docs/pre_registration.md`` §6.7; ``docs/amendments.md`` 2026-06-24.

    Parameters
    ----------
    increments
        ``(n_series, n_samples)`` array, ``n_series ≥ 2``.

    Returns
    -------
    np.ndarray of float64, shape ``(n_series, n_series)``.

    Raises
    ------
    ValueError
        If ``increments`` is not 2-D with at least two rows and two columns, if any
        entry is non-finite, or if any row has zero variance — each of which makes
        :func:`numpy.corrcoef` return ``NaN`` rather than raise.

    Notes
    -----
    The degeneracy guards were added 2026-09-08. Every *consumer* in this module
    routes through ``_as_square_matrix``, which rejects non-finite input; the
    module's own *constructor* manufactured precisely that and returned it with only
    a :class:`RuntimeWarning` from NumPy. A zero-variance row is the reachable case:
    ``z_score`` imputes null trials to ``0``, so an egg with no valid trial in the
    window — which the §8 ``without_out_of_bound`` arm can produce, since it
    intersects ``valid_mask`` while copying ``egg_ids`` — becomes an all-zero column
    and took the whole Phase-5 run down 200 lines later with ``M must be finite``.
    Naming the row is the point: the failure is an egg, not a matrix.

    ``n_samples == 2`` is *permitted* and degenerate — every off-diagonal is ``±1``,
    so ``M`` is rank-1 with ``λ_max = N`` and ``PR = 1``. It is not refused because
    choosing a minimum sample count is a pre-registration matter, not an
    implementation choice (cf. :meth:`gcpsig.paths.window.Window.coverage`).
    """
    arr = np.ascontiguousarray(increments, dtype=np.float64)
    if arr.ndim != 2 or arr.shape[0] < 2:
        raise ValueError(
            f"increments must be (n_series, n_samples) with n_series ≥ 2; got shape {arr.shape}"
        )
    if arr.shape[1] < 2:
        raise ValueError(
            f"increments needs ≥2 samples per series for a correlation; got shape {arr.shape}"
        )
    if not np.all(np.isfinite(arr)):
        raise ValueError("increments must be finite (no NaN/inf)")
    degenerate = np.flatnonzero(arr.var(axis=1) == 0.0)
    if degenerate.size:
        raise ValueError(
            f"series {degenerate.tolist()} have zero variance, so their correlation is "
            "undefined; np.corrcoef would return NaN. A fully-imputed egg (no valid trial "
            "in the window) is the reachable case."
        )
    return np.asarray(np.corrcoef(arr), dtype=np.float64)


def offdiagonal_mean(M: npt.ArrayLike) -> float:
    r"""Mean of the off-diagonal entries of ``M``.

    ``(Σ_{i ≠ j} M_ij) / (N (N − 1))``. Requires ``N ≥ 2`` (there is no
    off-diagonal entry otherwise).

    Parameters
    ----------
    M
        Square ``N × N`` matrix, ``N ≥ 2``.

    Returns
    -------
    float
    """
    A = _as_square_matrix(M, min_n=2)
    n = A.shape[0]
    return float((A.sum() - np.trace(A)) / (n * (n - 1)))


def spectral_radius(M: npt.ArrayLike) -> float:
    r"""Spectral radius ``max_i |λ_i(M)|``.

    For a positive-semidefinite Gram matrix (the Phase-5 kernel matrix)
    every eigenvalue is ``≥ 0``, so this equals ``λ_max``. The general
    ``max |λ|`` definition is used so the function is also correct on the
    non-symmetric or indefinite matrices a downstream consumer might pass.

    Symmetric ``M`` takes the real-symmetric eigenvalue path
    (``numpy.linalg.eigvalsh``); otherwise the general
    (``numpy.linalg.eigvals``) path is used and the modulus is taken.

    Parameters
    ----------
    M
        Square ``N × N`` matrix, ``N ≥ 1``.

    Returns
    -------
    float
    """
    A = _as_square_matrix(M, min_n=1)
    if _is_symmetric(A):
        eigenvalues = np.linalg.eigvalsh(A)
    else:
        eigenvalues = np.abs(np.linalg.eigvals(A))
    return float(np.max(np.abs(eigenvalues)))


def participation_ratio(M: npt.ArrayLike) -> float:
    r"""Spectral participation ratio ``(tr M)² / tr(M²)``.

    Equal to ``(Σ_i λ_i)² / Σ_i λ_i²`` for any diagonalisable ``M``. **On a
    positive-semidefinite ``M``** — every matrix Phase 5 and the Study-2 §15 arm
    pass, all of them correlation matrices or running means of them — it is the
    effective number of significant eigenvalues: ``1`` when one eigenvalue
    dominates, ``N`` when the spectrum is flat. That reading needs the
    eigenvalues to share a sign and **fails without it**: on an indefinite
    spectrum the numerator cancels, so ``diag(1, −1)`` returns ``0.0`` and a 90°
    rotation returns ``-0.0``, both outside ``[1, N]``. The arithmetic is §6.7's
    literal formula and is not changed; only the interpretation is scoped.
    Contrast :func:`spectral_radius`, which is genuinely correct on indefinite
    input. Computed
    directly from the traces (``tr(M²) = Σ_{ij} M_ij M_ji``), so no
    eigendecomposition is needed — cheaper and numerically steadier than
    forming the spectrum.

    Parameters
    ----------
    M
        Square ``N × N`` matrix, ``N ≥ 1``.

    Returns
    -------
    float

    Raises
    ------
    ValueError
        If ``tr(M²) = 0`` (the zero matrix), where the ratio is
        undefined.

    References
    ----------
    - **Participation-ratio dimensionality.** Applied to a covariance/correlation
      spectrum, ``(Σλ)²/Σλ²`` is the effective-dimensionality measure of Gao,
      Trautmann, Yu, Santhanam, Ganguli & Shenoy (2017), *A theory of multineuronal
      dimensionality, dynamics and measurement*; also Litwin-Kumar et al. (2017).
      Distinct from the vector-space inverse participation ratio of Anderson
      localisation, which is :func:`leading_eigenvector_participation` — this
      module keeps the two apart deliberately.
    - The alternative form ``1/Σλ̂²`` on normalised eigenvalues ``λ̂ᵢ = λᵢ/Σλⱼ`` is
      **algebraically the same expression**, not a competing convention; verified
      equal to ``1.4e-14`` at N ∈ {3, 8, 65}.
    - ``docs/pre_registration.md`` §6.7, which states the formula explicitly.
      Neither source is held in ``docs/papers/``.
    """
    A = _as_square_matrix(M, min_n=1)
    trace = float(np.trace(A))
    with np.errstate(over="ignore", invalid="ignore"):
        # Overflow here is a condition this function REPORTS, not one it should emit a
        # warning for — and under `filterwarnings = ["error"]` the warning would preempt
        # the ValueError below, so the guard could never be reached from a test.
        trace_sq = float(np.sum(A * A.T))  # tr(M²) = Σ_ij M_ij M_ji
        squared_trace = trace * trace
    if not np.isfinite(trace_sq) or not np.isfinite(squared_trace):
        # Entries above ~1e154 square to +inf, and the ratio silently became NaN.
        raise ValueError("participation_ratio overflowed: |M| is too large for tr(M²) in float64")
    if trace_sq == 0.0:
        # Distinguish the genuine zero matrix from an underflow — entries below ~1e-160
        # square to 0.0, and the old message asserted something false about the input.
        if np.any(A != 0.0):
            raise ValueError(
                "participation_ratio underflowed: M is non-zero but tr(M²) is 0 in float64"
            )
        raise ValueError("participation_ratio is undefined for the zero matrix (tr(M²) = 0)")
    return float(squared_trace / trace_sq)


def matrix_summary_triple(M: npt.ArrayLike) -> MatrixSummaryTriple:
    r"""Return the three §6.7 summaries of ``M`` as a feature-vector triple.

    The single Phase-5 entry point: ``(offdiagonal_mean, spectral_radius,
    participation_ratio)``. Requires ``N ≥ 2`` (inherited from
    :func:`offdiagonal_mean`).

    Parameters
    ----------
    M
        Square ``N × N`` matrix, ``N ≥ 2``.

    Returns
    -------
    MatrixSummaryTriple
    """
    A = _as_square_matrix(M, min_n=2)
    return MatrixSummaryTriple(
        offdiagonal_mean=offdiagonal_mean(A),
        spectral_radius=spectral_radius(A),
        participation_ratio=participation_ratio(A),
    )


def leading_eigenvector_participation(M: npt.ArrayLike) -> float:
    r"""Effective number of components on the dominant eigenvector (``1/IPR``).

    **Exploratory** §7.8 B1 diagnostic (not a Phase-5 primary). For the
    eigenvector ``v`` of the largest-modulus eigenvalue,

    .. math::

        \mathrm{IPR}(v) = \frac{\sum_i v_i^4}{\left(\sum_i v_i^2\right)^2},
        \qquad \text{return } 1/\mathrm{IPR} \in [1, N].

    ``1/IPR = 1`` means a single component carries the dominant mode;
    ``1/IPR = N`` means the mode is spread evenly. Where the spectral
    participation ratio counts dominant *modes*, this counts how many
    *components* (eggs) load on the leading one — the global-vs-clustered
    discriminant of §7.8 B1.

    Meaningful only when the top eigenvalue is non-degenerate; under a
    degenerate top eigenvalue the leading eigenvector is arbitrary within
    its eigenspace and ``1/IPR`` reflects whichever basis the eigensolver
    returns (e.g. ``1.0`` for the identity matrix). Phase 5 reports it as
    a descriptive diagnostic alongside the spectral participation ratio,
    not as a standalone verdict.

    Parameters
    ----------
    M
        Square ``N × N`` matrix, ``N ≥ 1``.

    Returns
    -------
    float

    Raises
    ------
    ValueError
        If the leading eigenvector is numerically zero. **Defensive and unreachable
        for any input `_as_square_matrix` admits**: that coercion already rejects
        non-finite input, and both LAPACK paths return unit-norm eigenvectors, so
        ``Σvᵢ²`` is 1 to floating tolerance — measured minimum 0.999999999999998
        over 4,000 random matrices scaled across 1e-200…1e200. Retained because the
        cost is one comparison and the alternative is a division by zero.

    References
    ----------
    - **Inverse participation ratio**, Anderson localisation: Bell & Dean (1970);
      Edwards & Thouless (1972), *J. Phys. C* **5**, 807. Defined on the modulus
      ``Σᵢ|vᵢ|⁴ / (Σᵢ|vᵢ|²)²``, which is why the non-symmetric branch takes
      ``np.abs`` and not ``np.real``.
    - ``numpy.linalg.eigh`` returns unit-norm eigenvectors, so the explicit
      ``(Σvᵢ²)²`` denominator here is the normalisation-independent generalisation
      of the unit-norm textbook form; verified equal to ``2.7e-15``.
    - ``docs/pre_registration.md`` §7.8 B1 (the delocalisation reading);
      ``docs/preregistration_design_notes.md`` 2026-06-14 def-1. The localisation
      sources are not held in ``docs/papers/``.
    """
    A = _as_square_matrix(M, min_n=1)
    if _is_symmetric(A):
        eigenvalues, eigenvectors = np.linalg.eigh(A)
        leading = eigenvectors[:, int(np.argmax(np.abs(eigenvalues)))]
    else:
        eigenvalues_c, eigenvectors_c = np.linalg.eig(A)
        # MODULUS, not real part. The Anderson IPR is defined on |v| (Bell & Dean 1970;
        # Edwards & Thouless 1972). `np.real` of a complex rotation eigenvector concentrates
        # its mass on one coordinate and returns 1.0 — "one egg carries the mode" — where the
        # truth is 2.0, full delocalisation across the rotating pair. That is not merely wrong
        # but maximally misleading for a §7.8 B1 global-vs-clustered discriminant. Provably
        # output-identical for every current caller: production passes only symmetric matrices,
        # which take the `eigh` branch above.
        leading = np.abs(eigenvectors_c[:, int(np.argmax(np.abs(eigenvalues_c)))])
    sum_sq = float(np.sum(leading * leading))
    if sum_sq == 0.0:
        raise ValueError("leading eigenvector is numerically zero; 1/IPR undefined")
    ipr = float(np.sum(leading**4) / (sum_sq * sum_sq))
    return float(1.0 / ipr)
