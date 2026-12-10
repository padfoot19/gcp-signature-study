r"""Truncated signature, φ-scaled signature, and per-level decomposition.

Wraps ``iisignature.sig`` (Reizenstein & Graham 2018) for the locked
truncation depths ``L ∈ {4, 5, 6}`` of ``docs/pre_registration.md``
§6.1 and exposes the two derived feature shapes consumers downstream
need:

- ``phi_scaled_signature`` — apply level-wise weighting ``c^n`` for
  Phase 3 / 4 sig-MMD (§6.1).
- ``signature_levels`` — split the flat signature into per-level
  arrays for Test B level-decomposition (§6.2).

Level-block-size formula
------------------------
For a path in ``R^d`` and truncation depth ``L``, the truncated
signature ``S^{≤L}(X)`` is a concatenation of ``L`` blocks; level ``n``
contributes exactly ``d^n`` real-valued entries indexed by the words
``(i_1, …, i_n) ∈ {1, …, d}^n`` in lexicographic order. The total
length

.. math::

   \\mathrm{siglength}(d, L) = \\sum_{n=1}^{L} d^n

(the initial ``1`` at level 0 is dropped by ``iisignature``). The
formula is standard — Lyons, Caruana, Lévy (2007) §2.1, and Chevyrev
& Kormilitzin (2016) §1.2 — and ``iisignature`` orders the flat output
exactly this way; verified empirically against a straight-line path
in the unit tests.

References
----------
- ``docs/pre_registration.md`` §6.1 (locked depths and φ-scaling),
  §6.2 (level decomposition).
- Lyons, Caruana, Lévy (2007), "Differential Equations Driven by
  Rough Paths", Springer LNM 1908, §2.1.
- Chevyrev & Kormilitzin (2016), "A Primer on the Signature Method
  in Machine Learning", arXiv:1603.03788, §1.2.
- Chevyrev & Oberhauser (2022), "Signature Moments to Characterize
  Laws of Stochastic Processes", JMLR 23.
- Reizenstein & Graham (2018), "The iisignature library: efficient
  calculation of iterated-integral signatures and log signatures".
- ``docs/papers/alden_2025_phi_signature_mmd.pdf`` (φ-scaling).
- ``docs/phase2_diagnostics.md`` (φ-scaling convention note).
"""

from __future__ import annotations

from typing import Final

import iisignature
import numpy as np
import numpy.typing as npt

#: Truncation depths permitted by ``docs/pre_registration.md`` §6.1.
#: ``L = 5`` is the headline; ``L ∈ {4, 6}`` are robustness reports.
LOCKED_DEPTHS: Final[frozenset[int]] = frozenset({4, 5, 6})

#: The headline truncation depth (``docs/pre_registration.md`` §6.1: "The **L = 5** result
#: is the headline; L = 4 and L = 6 are reported as robustness checks").
#:
#: Named because it was previously only a *comment* on :data:`LOCKED_DEPTHS`, while its
#: counterpart :data:`gcpsig.paths.features.SUBPATH_TAU_HEADLINE` was a named constant —
#: and Study 2 hard-codes a matching ``5`` that nothing tied back here. An unnamed
#: pre-registered value cannot be tracked by anything downstream, which is how Study 2's
#: φ-grid once drifted onto Study 1's superseded values and failed confidently rather than
#: loudly (``docs/study2_sweep_diagnostics.md`` 2026-07-29).
HEADLINE_DEPTH: Final[int] = 5

#: The pre-registered φ-scaling grid (``docs/pre_registration.md`` §9.1, as amended
#: 2026-07-11 to extend below 1). Pinned here as a named constant because it had existed
#: **only as prose in a docstring** — and that prose was stale, still carrying the
#: pre-amendment ``{1.0, 1.5, 2.0, 3.0}``. A constant that lives only in prose cannot be
#: checked, and the identical failure produced a stale grid in Study 2 (corrected
#: 2026-07-29). Kept equal to ``controls.runners.power_sweep.DEFAULT_C_GRID`` and to Study
#: 2's ``PHI_C_GRID`` by test.
#:
#: Deliberately **not** enforced at the API boundary: unlike :data:`LOCKED_DEPTHS`, unit
#: tests and synthetic-injection power curves legitimately probe a wider range, a decision
#: this module already recorded. :func:`require_prereg_c` is the opt-in check for callers
#: making the §9.1 *selection*, mirroring how the permutation floor guards the verdict layer
#: rather than the primitive.
LOCKED_PHI_C_GRID: Final[tuple[float, ...]] = (0.25, 0.5, 1.0, 1.5, 2.0, 3.0)


def require_prereg_c(c: float, *, context: str) -> None:
    """Check ``c`` against :data:`LOCKED_PHI_C_GRID` where the §9.1 selection is made.

    Raises
    ------
    ValueError
        If ``c`` is outside the pre-registered grid. Call this from code performing or
        consuming the tuning-set selection; do not call it from exploratory sweeps, which
        are entitled to a wider range.
    """
    # `bool` subclasses `int` and `True == 1.0`, so a plain membership test accepts it —
    # and `configs/registered.yaml` is read by PyYAML, where an unquoted `phi_c: yes` / `on`
    # / `true` parses to Python `True`. The gate would then pass, `float(True) ** n == 1.0`
    # would silently execute the c = 1.0 configuration, and the recorded selection would
    # read `True`. `np.bool_` is checked separately: it is NOT a subclass of `bool` under
    # NumPy 2.x, and it too compares equal to 1.0.
    if isinstance(c, bool | np.bool_):
        raise ValueError(
            f"{context}: c = {c!r} is a boolean, not a scaling parameter. It compares equal "
            "to 1.0 and would silently select that configuration — quote the value in YAML "
            "if 1.0 was meant."
        )
    value = float(c)
    if value not in LOCKED_PHI_C_GRID:
        raise ValueError(
            f"{context}: c = {c} is outside the pre-registered §9.1 grid "
            f"{list(LOCKED_PHI_C_GRID)}. Exploratory sweeps may use any c; the §9.1 "
            "selection may not."
        )


def _validate_path(path: npt.NDArray[np.floating]) -> npt.NDArray[np.float64]:
    """Coerce ``path`` to a contiguous ``float64`` 2-D array.

    ``iisignature.sig`` requires shape ``(n_samples, n_channels)``
    with ``n_samples ≥ 2``. The float64 cast is explicit so the
    empirical tolerance reported by the identity tests does not
    depend on whether the caller supplied float32 or float64.
    """
    arr = np.ascontiguousarray(path, dtype=np.float64)
    if arr.ndim != 2:
        raise ValueError(f"path must be 2-D (n_samples, n_channels); got ndim={arr.ndim}")
    if arr.shape[0] < 2:
        raise ValueError(f"path must have at least 2 sample points; got n_samples={arr.shape[0]}")
    if arr.shape[1] < 1:
        raise ValueError(f"path must have at least 1 channel; got n_channels={arr.shape[1]}")
    return arr


def _validate_depth(depth: int) -> None:
    """Reject depths outside the pre-registered set ``{4, 5, 6}``."""
    if depth not in LOCKED_DEPTHS:
        raise ValueError(
            f"depth must be one of {sorted(LOCKED_DEPTHS)} per "
            f"docs/pre_registration.md §6.1; got depth={depth}"
        )


def truncated_signature_dim(n_channels: int, depth: int) -> int:
    """Dimension of the depth-``depth`` truncated signature of a ``n_channels``-dim path.

    ``Σ_{n=1}^{depth} n_channels**n`` — level ``n`` contributes ``n_channels**n`` entries
    and level 0 is dropped. At the locked ``(4, 5)`` this is the frozen **1364**.

    Public because the same sum was being recomputed inline at four sites across both
    studies, each of which would have to be found and changed by hand if the geometry ever
    moved. One formula, one home, so a downstream constant can be *checked against* it.
    """
    if n_channels < 1:
        raise ValueError(f"n_channels must be >= 1; got {n_channels}")
    if depth < 1:
        raise ValueError(f"depth must be >= 1; got {depth}")
    return sum(n_channels**n for n in range(1, depth + 1))


def _level_offsets(d: int, depth: int) -> list[tuple[int, int]]:
    """Return ``(start, end)`` flat-array offsets for levels ``1..depth``.

    Level ``n`` contributes ``d^n`` entries in lexicographic word
    order. The truncated signature concatenates levels ``1, 2, …,
    depth`` (no level-0 scalar).
    """
    if d < 1:
        raise ValueError(f"channel dimension d must be ≥ 1; got d={d}")
    # Without this, `depth <= 0` returns an EMPTY list rather than raising, and every caller
    # that reads `offsets[-1]` to get the feature dimension fails with a bare
    # `IndexError: list index out of range` instead of a shape-contract error. Reached
    # through `features.phi_weight(..., depth=0)`.
    if depth < 1:
        raise ValueError(f"depth must be ≥ 1; got depth={depth}")
    offsets: list[tuple[int, int]] = []
    cursor = 0
    for n in range(1, depth + 1):
        size = d**n
        offsets.append((cursor, cursor + size))
        cursor += size
    return offsets


def truncated_signature(
    path: npt.NDArray[np.floating],
    depth: int,
) -> npt.NDArray[np.float64]:
    """Compute the truncated signature ``S^{≤depth}(X)``.

    Parameters
    ----------
    path
        Piecewise-linear path of shape ``(n_samples, n_channels)``,
        ``n_samples ≥ 2``. Typically the output of
        ``Window.network_path`` or :func:`gcpsig.paths.transforms.lift_to_path`.
    depth
        Truncation depth. Must lie in
        ``LOCKED_DEPTHS = {4, 5, 6}`` per
        ``docs/pre_registration.md`` §6.1.

    Returns
    -------
    np.ndarray of float64, shape ``(siglength(d, depth),)``
        Flat truncated signature, level-1 first. The initial scalar
        ``1`` at level 0 is dropped by convention.

    Raises
    ------
    ValueError
        If ``depth`` is not a locked depth, or ``path`` has the
        wrong shape.

    Notes
    -----
    The output ordering matches the lexicographic-word convention
    described in this module's docstring; consumers that need to
    address a specific entry by its word ``(i_1, …, i_n)`` can use
    ``signature_levels`` to obtain a per-level array.

    References
    ----------
    iisignature 0.24, ``iisignature.sig``. Pre-registered §6.1.
    """
    _validate_depth(depth)
    arr = _validate_path(path)
    sig = iisignature.sig(arr, depth)
    return np.asarray(sig, dtype=np.float64)


def truncated_signatures(
    paths: npt.NDArray[np.floating],
    depth: int,
) -> npt.NDArray[np.float64]:
    """Compute :func:`truncated_signature` of each path of a ``(k, n_samples, n_channels)`` stack.

    One ``iisignature.sig`` call over the stack, which runs the single-path routine on each path
    in turn, so row ``i`` is ``truncated_signature(paths[i], depth)`` to the byte. That rests on
    the pinned iisignature (0.24), and a change of version re-opens it:
    ``tests/paths/test_subpath_batched.py`` pins both the version and the equality.

    Parameters
    ----------
    paths
        ``k ≥ 1`` piecewise-linear paths of one shape ``(n_samples, n_channels)``,
        ``n_samples ≥ 2``, stacked on the first axis.
    depth
        Truncation depth in ``LOCKED_DEPTHS``.

    Returns
    -------
    np.ndarray of float64, shape ``(k, siglength(n_channels, depth))``

    Raises
    ------
    ValueError
        If ``depth`` is not a locked depth, or ``paths`` is not a non-empty stack of paths
        :func:`truncated_signature` would take.

    References
    ----------
    iisignature 0.24, ``iisignature.sig`` on an array of paths. ``docs/phase2_diagnostics.md``
    2026-12-10 (the measurement: one call a window, and its byte-identity evidence).
    """
    _validate_depth(depth)
    arr = np.ascontiguousarray(paths, dtype=np.float64)
    if arr.ndim != 3:
        raise ValueError(f"paths must be 3-D (k, n_samples, n_channels); got ndim={arr.ndim}")
    if arr.shape[0] < 1:
        raise ValueError("paths must hold at least one path")
    # Each path held to what `truncated_signature` holds one to.
    _validate_path(arr[0])
    sig = iisignature.sig(arr, depth)
    return np.asarray(sig, dtype=np.float64)


def signature_levels(
    path: npt.NDArray[np.floating],
    depth: int,
) -> list[npt.NDArray[np.float64]]:
    """Decompose the truncated signature into per-level arrays.

    Parameters
    ----------
    path
        Piecewise-linear path of shape ``(n_samples, n_channels)``.
    depth
        Truncation depth in ``LOCKED_DEPTHS``.

    Returns
    -------
    list[np.ndarray]
        One ``np.ndarray`` per level ``n ∈ {1, …, depth}``.
        ``levels[n - 1]`` has shape ``(n_channels^n,)`` in
        lexicographic word order. Each level is an *independent*
        copy of the underlying buffer so callers can safely mutate
        a single level (e.g. for level-decomposed MMD).

    Notes
    -----
    Used by Test B (level-decomposed MMD, §6.2). Identical
    information to ``truncated_signature`` — provided as a separate
    entry point so callers do not need to know the level-block
    formula themselves.
    """
    _validate_depth(depth)
    arr = _validate_path(path)
    flat = truncated_signature(arr, depth)
    d = arr.shape[1]
    return [flat[s:e].copy() for s, e in _level_offsets(d, depth)]


def phi_scaled_signature(
    path: npt.NDArray[np.floating],
    depth: int,
    c: float,
) -> npt.NDArray[np.float64]:
    """Compute the truncated signature with level-wise φ-scaling ``c^n``.

    Each level-``n`` block of the truncated signature is multiplied
    by ``c^n``, exactly as specified in
    ``docs/pre_registration.md`` §6.1: "weight signature level n by
    c^n". The output retains the flat ordering of
    ``truncated_signature``.

    Parameters
    ----------
    path
        Piecewise-linear path of shape ``(n_samples, n_channels)``.
    depth
        Truncation depth in ``LOCKED_DEPTHS``.
    c
        Scaling parameter. Selected at calibration per §9.1, on synthetic data,
        from :data:`LOCKED_PHI_C_GRID`; the API does not enforce
        membership because unit tests and synthetic-injection power
        curves probe a wider range — use :func:`require_prereg_c`
        where the §9.1 selection itself is made.

    Returns
    -------
    np.ndarray of float64, shape ``(siglength(d, depth),)``
        ``S^{≤depth}(X)`` with level-``n`` block multiplied by
        ``c^n``. ``c = 1.0`` returns the unscaled signature byte
        for byte.

    Notes
    -----
    Implementation note (matched against
    ``docs/papers/alden_2025_phi_signature_mmd.pdf``): the
    pre-registration spells the weight as ``c^n``, with no
    factorial denominator. Some papers in this lineage use
    ``c^n / n!`` as the natural scaling that compensates for the
    factorial decay of signature components; this codebase
    follows the pre-registration's literal ``c^n`` form. Were the
    factorial form ever required, it would be an amendment per
    ``docs/amendments.md``.
    """
    _validate_depth(depth)
    arr = _validate_path(path)
    flat: npt.NDArray[np.float64] = truncated_signature(arr, depth).copy()
    d = arr.shape[1]
    for n, (s, e) in enumerate(_level_offsets(d, depth), start=1):
        flat[s:e] *= float(c) ** n
    return flat


def word_index(word: tuple[int, ...], d: int, depth: int) -> int:
    r"""Return the flat-array index of a signature entry by its word.

    A "word" is a tuple ``(i_1, …, i_n)`` with each ``i_k ∈ {1, …,
    d}`` and ``1 ≤ n ≤ depth``. The flat index is

    .. math::

       \\sum_{k=1}^{n-1} d^k + \\sum_{k=1}^{n} (i_k - 1) \\cdot d^{n-k}

    where the first sum locates the start of level ``n`` and the
    second is the lex-order position within the level.

    Parameters
    ----------
    word
        Tuple of 1-indexed channel indices, length ``≥ 1``.
    d
        Channel dimension of the underlying path.
    depth
        Truncation depth used to compute the signature.

    Returns
    -------
    int
        Index into the flat signature array.

    Notes
    -----
    Provided for testing the shuffle-product identity at specific
    word pairs. Production code uses ``signature_levels`` and does
    not address individual entries by hand.
    """
    n = len(word)
    if n == 0:
        raise ValueError("word must be non-empty")
    if n > depth:
        raise ValueError(f"word length {n} exceeds depth {depth}")
    if any(i < 1 or i > d for i in word):
        raise ValueError(f"word entries must lie in 1..{d}; got {word}")
    level_start = sum(d**k for k in range(1, n))
    within_level = 0
    for k, i in enumerate(word):
        within_level += (i - 1) * d ** (n - 1 - k)
    return int(level_start + within_level)
