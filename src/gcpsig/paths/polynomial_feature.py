r"""The §5.1 feature at τ_s\* = 3 through its exact polynomial form (amendment 2026-12-10, sixth entry).

A 3-s sub-path with one-second steps ``x = (x₁, x₂, x₃)`` lifts (:func:`gcpsig.paths.transforms.
lift_to_path`) to a piecewise-linear path in four channels ``(τ_lead, S_lead, τ_lag, S_lag)`` with
six linear pieces, lead then lag for each second:

.. math::

   Δ_{2i-1} = (\tfrac13, x_i, 0, 0), \qquad Δ_{2i} = (0, 0, \tfrac13, x_i), \qquad i = 1, 2, 3.

By Chen's identity its signature is ``exp(Δ₁) ⊗ … ⊗ exp(Δ₆)``, so the coefficient of a word
``w = (w₁ … w_n)`` is a sum over the ways of cutting ``w`` into six consecutive (possibly empty)
blocks, block ``k`` drawn from piece ``k``'s two non-zero channels, of
``∏ₖ Δₖ^{⊗|block k|} / |block k|!``. Each such term is ``3^{−t(w)}`` (``t`` the word's time letters)
times a monomial in ``x`` of degree equal to its path letters, over the product of the blocks'
factorials. Every coordinate is therefore an exact polynomial of degree ≤ L in ``x`` with rational
coefficients (§6.6's disclosure, amendment 2026-09-18, fourth entry), and a window's §5.1 feature —
the mean signature over its complete sub-paths — is a fixed matrix applied to the mean of its
complete sub-paths' monomials of degree ≤ L.

This module holds that map, derived **exactly** (:func:`polynomial_map`): each coefficient is
computed as an integer over ``n!·3^t`` and converted to float64 by one correctly rounded division,
so the map, and its digest, are the same on every machine. The alternative, a least-squares fit of
the map to iisignature as Phase 4's span is fitted, was measured against it and lost on both
counts: its largest difference from iisignature was larger at every depth, and its bytes depend on
the LAPACK build that fitted it (``docs/phase2_diagnostics.md`` 2026-12-10).

It also holds Phase 4's fitted span (:func:`feature_span`), moved here from
``gcpsig.controls.phase4_knn_archives`` so the kNN archives and the synthetic calibrations share one
module. That fit is kept byte for byte: the kNN archives' projection is what §6.8.5's records were
computed from, and nothing in amendment 2026-12-10 (sixth entry) touches them.

Scope (amendment 2026-12-10, sixth entry): every synthetic calibration whose trials the project's
generators draw in memory computes the τ_s\* = 3 feature through this form; every run that reads
trial values from a file, and every other τ_s, computes it through iisignature
(:func:`gcpsig.paths.features.subpath_expected_signature`). A record written through this form
states :data:`FEATURE_FORM_POLYNOMIAL` and :data:`POLYNOMIAL_FEATURE_DIGEST`.

References
----------
- ``docs/pre_registration.md`` §5.1 (the feature), §6.6 (the disclosure that each coordinate is a
  polynomial in the sub-path's steps).
- ``docs/amendments.md`` 2026-12-10 (sixth entry; drafted in
``docs/drafts/amendments_2026-12-10_G.md``
  on ``s1-amend-drafts-final``).
- ``docs/phase4_diagnostics.md`` 2026-09-18 — the 44-dimensional span at L = 5.
- ``docs/phase2_diagnostics.md`` 2026-12-10 — the exact map against the fitted one and against
  iisignature, and the cost a tile.
- Chen, K.-T. (1954), "Iterated integrals and exponential homomorphisms" — the signature of a
  concatenation is the tensor product of the pieces' signatures.
- Morrill et al. (2021) — lead-lag augmentation.
"""

from __future__ import annotations

import hashlib
import itertools
import math
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from typing import TYPE_CHECKING, Final

import numpy as np
import numpy.typing as npt

from gcpsig.paths.features import (
    N_CHANNELS,
    SUBPATH_TAU_HEADLINE,
    NoCompleteSubpathError,
    stack_window_features,
    subpath_expected_signature,
    window_feature,
)
from gcpsig.paths.signature import LOCKED_DEPTHS, truncated_signature_dim

if TYPE_CHECKING:
    from gcpsig.paths.window import Window

F64 = npt.NDArray[np.float64]
I64 = npt.NDArray[np.int64]

#: The one sub-path scale the polynomial form exists at (§5.1's τ_s\*). Any other τ_s goes through
#: iisignature (amendment 2026-12-10, sixth entry).
TAU: Final[int] = SUBPATH_TAU_HEADLINE

#: What a record states as ``feature_form`` for a feature computed here, and for one computed
#: through :func:`gcpsig.paths.features.subpath_expected_signature`.
FEATURE_FORM_POLYNOMIAL: Final[str] = "polynomial"
FEATURE_FORM_IISIGNATURE: Final[str] = "iisignature"

#: Rank of the map's non-constant rows at each locked depth: the dimension of the span of the
#: §5.1 feature over 3-s sub-paths. 3 + 6 + 9 + 7 at L = 4, 3 + 6 + 10 + 14 + 11 at L = 5 (Phase
#: 4's 44, ``docs/phase4_diagnostics.md`` 2026-09-18), 3 + 6 + 10 + 15 + 20 + 16 at L = 6. A map
#: whose rank differs is not the feature iisignature computes, and is refused.
MAP_RANKS: Final[dict[int, int]] = {4: 25, 5: 44, 6: 70}

#: SHA-256 of each depth's map (:func:`map_digest`): the bytes of its coefficients and exponents,
#: its depth and τ. :func:`polynomial_map` refuses a map whose digest is not this.
POLYNOMIAL_MAP_DIGESTS: Final[dict[int, str]] = {
    4: "a7c812de1044651c6a5535bb9e04a58711cc0a115f6754ab94cb50015c1ba8d7",
    5: "2fd910d0e2967b59474e8cdee605bfc87338cf8012b999be2190c2d110588c43",
    6: "4cf61696b16ef7384026d270e483eec95a7967ecd0606f9c5f9e928160d27dfd",
}

#: The digest a record computed through this form states beside ``feature_form``: SHA-256 over
#: the three depths' digests (:func:`combined_digest`). One value covers the form at every locked
#: depth, so the lock-in gate compares one string.
POLYNOMIAL_FEATURE_DIGEST: Final[str] = (
    "67d2b0fe73b48d2cff3b19bb5202c673308fbcb45fa0860f7225c6fe32bbc4b0"
)

#: Rows of a batch evaluated at a time, bounding the monomial work array at about
#: ``rows · 28 · m · 8`` bytes (67 MB at 1,024 rows of 900 s at L = 6).
_ROW_CHUNK: Final[int] = 1024

#: The lead piece of second ``i`` carries channels 0 (τ_lead) and 1 (S_lead), the lag piece
#: channels 2 (τ_lag) and 3 (S_lag) — :func:`gcpsig.paths.transforms.lead_lag`'s column layout.
_LEAD_LETTERS: Final[frozenset[int]] = frozenset({0, 1})
_LAG_LETTERS: Final[frozenset[int]] = frozenset({2, 3})
_PATH_LETTERS: Final[frozenset[int]] = frozenset({1, 3})


# ---------------------------------------------------------------------------
# Monomials
# ---------------------------------------------------------------------------


@lru_cache(maxsize=8)
def monomial_exponents(depth: int) -> tuple[tuple[int, ...], ...]:
    """Exponents of the monomials of degree ≤ ``depth`` in a sub-path's three steps.

    Ordered by degree, then lexicographically: 35, 56 and 84 of them at L = 4, 5, 6. The first is
    the constant ``(0, 0, 0)``. Phase 4's monomial sums and its fitted span read them in this
    order at L = 5.

    Raises
    ------
    ValueError
        If ``depth < 1``.
    """
    if depth < 1:
        raise ValueError(f"depth must be ≥ 1; got {depth}")
    exps = {e for d in range(depth + 1) for e in itertools.product(range(d + 1), repeat=TAU)}
    return tuple(sorted((e for e in exps if sum(e) <= depth), key=lambda e: (sum(e), e)))


# ---------------------------------------------------------------------------
# Phase 4's fitted span (moved from gcpsig.controls.phase4_knn_archives)
# ---------------------------------------------------------------------------

#: The depth Phase 4's span is fitted at: the scan's (``gcpsig.anomaly.scan._SCAN_SIGNATURE_DEPTH``;
#: a test pins the two equal, since ``paths`` does not import ``anomaly``).
SPAN_DEPTH: Final[int] = 5
#: Dimension of the §5.1 feature's span over 3-s sub-paths at depth 5.
SPAN_RANK: Final[int] = 44
#: The fitting points of Phase 4's monomial map: the adoption measurement's seed.
_MAP_SEED: Final[tuple[int, int]] = (2026091901, 999_999)


@dataclass(frozen=True, eq=False)
class FeatureSpan:
    """Phase 4's monomial → §5.1 feature map at L = 5 and its 44-dimensional span.

    Attributes
    ----------
    coef
        ``(56, feature_dim)``: a sub-path's feature is ``monomials · coef``.
    projection
        ``(55, 44)``: ``U·S`` of the non-constant rows' thin SVD, taking summed monomials to span
        coordinates.
    basis
        ``(44, feature_dim)``: ``V`` of that SVD, so a window's feature is
        ``coef[0] + z · basis``.
    """

    coef: F64
    projection: F64
    basis: F64


_SPAN: list[FeatureSpan] = []


def feature_span() -> FeatureSpan:
    """Fit (once) Phase 4's polynomial map from a sub-path's monomials to its §5.1 feature.

    A least-squares fit to iisignature on 500 seeded sub-paths, kept exactly as §6.8.5's kNN
    archives were built from it (``gcpsig.controls.phase4_knn_archives``). The synthetic
    calibrations read the exact map instead (:func:`polynomial_map`).

    Raises
    ------
    RuntimeError
        If the span's rank is not :data:`SPAN_RANK` — the feature would not be what production
        computes.
    """
    if _SPAN:
        return _SPAN[0]
    exps = monomial_exponents(SPAN_DEPTH)
    rng = np.random.default_rng(np.random.SeedSequence(list(_MAP_SEED)))
    x = rng.uniform(-1.5, 1.5, size=(500, TAU))
    feats = np.vstack([subpath_expected_signature(r, tau=TAU, depth=SPAN_DEPTH) for r in x])
    design = np.stack([np.prod(x ** np.asarray(e), axis=1) for e in exps], axis=1)
    coef, *_ = np.linalg.lstsq(design, feats, rcond=None)
    u, s, vt = np.linalg.svd(coef[1:], full_matrices=False)
    rank = int(np.sum(s > s[0] * 1e-9))
    if rank != SPAN_RANK:
        raise RuntimeError(f"the feature span has rank {rank}, not {SPAN_RANK}")
    _SPAN.append(
        FeatureSpan(
            coef=coef,
            projection=u[:, :SPAN_RANK] * s[:SPAN_RANK],
            basis=vt[:SPAN_RANK],
        )
    )
    return _SPAN[0]


# ---------------------------------------------------------------------------
# The exact map
# ---------------------------------------------------------------------------


def _word_coefficients(word: tuple[int, ...], index: dict[tuple[int, ...], int]) -> dict[int, int]:
    """Return ``{monomial: numerator}`` of one word's coefficient over ``len(word)! · 3^t``.

    Walks the six pieces in order, cutting the word into consecutive blocks: piece ``k`` may take
    a block of its own two channels only, and a block of ``b`` letters carries ``1/b!``. The
    weights are kept as integers over ``n!`` (``n!/∏b!`` is an integer whenever ``Σb ≤ n``), and
    each path letter in piece ``k`` raises the power of step ``k // 2``.
    """
    n = len(word)
    states: dict[tuple[int, int, int, int], int] = {(0, 0, 0, 0): math.factorial(n)}
    for piece in range(2 * TAU):
        letters = _LEAD_LETTERS if piece % 2 == 0 else _LAG_LETTERS
        step = piece // 2
        advanced: dict[tuple[int, int, int, int], int] = {}
        for (start, *powers), weight in states.items():
            end, raised = start, 0
            while True:
                key_powers = list(powers)
                key_powers[step] += raised
                key = (end, key_powers[0], key_powers[1], key_powers[2])
                advanced[key] = advanced.get(key, 0) + weight // math.factorial(end - start)
                if end == n or word[end] not in letters:
                    break
                raised += word[end] in _PATH_LETTERS
                end += 1
        states = advanced
    out: dict[int, int] = {}
    for (end, a, b, c), weight in states.items():
        if end == n and weight:
            out[index[(a, b, c)]] = weight
    return out


@lru_cache(maxsize=4)
def _exact_rational_map(depth: int) -> tuple[tuple[tuple[int, Fraction], ...], ...]:
    """Each word's exact coefficients, ``((monomial, value), …)`` per word in signature order.

    Words run level by level, lexicographically within a level with the first letter most
    significant — iisignature's order (:func:`gcpsig.paths.signature.truncated_signature`).
    """
    index = {e: i for i, e in enumerate(monomial_exponents(depth))}
    words: list[tuple[tuple[int, Fraction], ...]] = []
    for n in range(1, depth + 1):
        for word in itertools.product(range(N_CHANNELS), repeat=n):
            time_letters = sum(1 for letter in word if letter not in _PATH_LETTERS)
            denominator = math.factorial(n) * 3**time_letters
            numerators = _word_coefficients(word, index)
            words.append(
                tuple(
                    (mono, Fraction(numerator, denominator))
                    for mono, numerator in sorted(numerators.items())
                )
            )
    return tuple(words)


def map_digest(depth: int, exponents: I64, coef: F64) -> str:
    """SHA-256 of one depth's map: a header naming the form, τ and depth, then its bytes.

    The exponents are hashed as little-endian int64 and the coefficients as little-endian float64
    in C order, so the digest is a property of the values, not of the machine.
    """
    digest = hashlib.sha256()
    digest.update(
        f"gcpsig.paths.polynomial_feature;lead-lag sub-path;tau={TAU};depth={depth};"
        f"monomials={exponents.shape[0]};words={coef.shape[1]};".encode()
    )
    digest.update(np.ascontiguousarray(exponents, dtype="<i8").tobytes())
    digest.update(np.ascontiguousarray(coef, dtype="<f8").tobytes())
    return digest.hexdigest()


def combined_digest(digests: dict[int, str]) -> str:
    """SHA-256 over the per-depth digests at every locked depth, in depth order."""
    joined = ";".join(f"depth={depth}:{digests[depth]}" for depth in sorted(LOCKED_DEPTHS))
    return hashlib.sha256(joined.encode()).hexdigest()


@dataclass(frozen=True, eq=False)
class PolynomialMap:
    """The exact map from a sub-path's monomials to its §5.1 feature at one depth.

    Attributes
    ----------
    depth
        Truncation depth L.
    exponents
        ``(n_monomials, 3)`` read-only: :func:`monomial_exponents` as an array.
    coef
        ``(n_monomials, Σ_{n=1}^{L} 4ⁿ)`` read-only: a sub-path's feature is
        ``monomials · coef``, and a window's the mean of its complete sub-paths' monomials times
        ``coef``.
    digest
        :func:`map_digest` of the two, equal to ``POLYNOMIAL_MAP_DIGESTS[depth]``.
    """

    depth: int
    exponents: I64
    coef: F64
    digest: str


def _derive_map(depth: int) -> PolynomialMap:
    """Derive one depth's map, unchecked: what :func:`polynomial_map` checks."""
    exponents = np.asarray(monomial_exponents(depth), dtype=np.int64)
    words = _exact_rational_map(depth)
    coef = np.zeros((exponents.shape[0], len(words)), dtype=np.float64)
    for column, terms in enumerate(words):
        for mono, value in terms:
            # Fraction → float is one correctly rounded division of two integers.
            coef[mono, column] = float(value)
    exponents.flags.writeable = False
    coef.flags.writeable = False
    return PolynomialMap(
        depth=depth, exponents=exponents, coef=coef, digest=map_digest(depth, exponents, coef)
    )


def map_rank(coef: F64) -> int:
    """Numerical rank of a map's non-constant rows, at a cut of 1e-9 of the largest singular value.

    The cut sits far inside the gap: at every locked depth the smallest kept singular value is at
    least 4e-3 of the largest and the largest dropped one below 3e-17 of it
    (``docs/phase2_diagnostics.md`` 2026-12-10).
    """
    s = np.linalg.svd(coef[1:], compute_uv=False)
    return int(np.sum(s > s[0] * 1e-9))


@lru_cache(maxsize=4)
def polynomial_map(depth: int) -> PolynomialMap:
    """Return the exact polynomial map at ``depth``, rank-checked and digest-checked.

    Parameters
    ----------
    depth
        Truncation depth, one of the locked ``{4, 5, 6}``.

    Raises
    ------
    ValueError
        If ``depth`` is not a locked depth.
    RuntimeError
        If the derived map's rank is not :data:`MAP_RANKS`'s, or its digest not
        :data:`POLYNOMIAL_MAP_DIGESTS`'s: the form would not be the one the records name.
    """
    if depth not in LOCKED_DEPTHS:
        raise ValueError(f"depth must be one of {sorted(LOCKED_DEPTHS)}; got {depth}")
    derived = _derive_map(depth)
    rank = map_rank(derived.coef)
    if rank != MAP_RANKS[depth]:
        raise RuntimeError(
            f"the polynomial map at L = {depth} has rank {rank}, not {MAP_RANKS[depth]}"
        )
    if derived.digest != POLYNOMIAL_MAP_DIGESTS[depth]:
        raise RuntimeError(
            f"the polynomial map at L = {depth} has digest {derived.digest}, not the fixed "
            f"{POLYNOMIAL_MAP_DIGESTS[depth]}"
        )
    return derived


# ---------------------------------------------------------------------------
# The feature
# ---------------------------------------------------------------------------


def _validate(
    net_z: npt.NDArray[np.floating],
    reported: npt.NDArray[np.bool_] | None,
    *,
    tau: int,
) -> tuple[F64, npt.NDArray[np.bool_]]:
    """Return the ``(rows, 3m)`` steps and ``(rows, m)`` complete-sub-path flags, or refuse.

    Refuses in :func:`~gcpsig.paths.features.subpath_expected_signature`'s order and with its
    types: ``tau``, then a series too short for one sub-path, then ``reported``.
    """
    z = np.asarray(net_z, dtype=np.float64)
    if z.ndim != 2:
        raise ValueError(f"net_z must be 2-D (rows, seconds); got ndim={z.ndim}")
    if tau != TAU:
        raise ValueError(
            f"the polynomial form exists at tau = {TAU} only; got {tau} (any other τ_s goes "
            "through iisignature)"
        )
    # From here the arithmetic reads TAU, not the argument: without the guard above, a caller at
    # another τ_s would be handed a τ_s = 3 feature rather than an error.
    rows, n_seconds = z.shape
    m = n_seconds // TAU
    if m < 1:
        raise ValueError(f"no complete sub-window fits: tau={TAU} > T={n_seconds}")
    complete: npt.NDArray[np.bool_]
    if reported is None:
        complete = np.ones((rows, m), dtype=np.bool_)
    else:
        if np.shape(reported) != z.shape:
            raise ValueError(
                f"reported has shape {np.shape(reported)}; the series has shape {z.shape}"
            )
        flags = np.asarray(reported)
        if flags.dtype != np.bool_:
            raise ValueError(f"reported must be a boolean array; got dtype={flags.dtype}")
        complete = np.asarray(flags[:, : m * TAU].reshape(rows, m, TAU).all(axis=2))
    return z[:, : m * TAU], complete


def _monomial_means(steps: F64, complete: npt.NDArray[np.bool_], depth: int) -> F64:
    """Mean over each row's complete sub-paths of its monomials of degree ≤ ``depth``.

    A sub-path holding an unreported second is zeroed before any power is taken, and its
    constant term is its flag, so it contributes nothing to any monomial's sum, whatever its
    seconds held (a ``NaN`` included). The caller guarantees each row keeps at least one.
    """
    rows, m = complete.shape
    x = np.where(complete[:, :, None], steps.reshape(rows, m, TAU), 0.0)
    weight = complete.astype(np.float64)
    powers = [[weight if v == 0 else np.ones((rows, m)), x[:, :, v]] for v in range(TAU)]
    for v in range(TAU):
        for _ in range(2, depth + 1):
            powers[v].append(powers[v][-1] * x[:, :, v])
    pairs = [(a, b) for a in range(depth + 1) for b in range(depth + 1 - a)]
    first_two = np.stack([powers[0][a] * powers[1][b] for a, b in pairs], axis=1)
    third = np.stack(powers[2], axis=2)
    # (rows, pairs, m) @ (rows, m, depth + 1): every Σ over sub-paths of x₁^a x₂^b x₃^c at once.
    sums = np.matmul(first_two, third)
    pair_index = {pair: i for i, pair in enumerate(pairs)}
    exps = monomial_exponents(depth)
    columns = np.array([pair_index[(a, b)] for a, b, _ in exps])
    thirds = np.array([c for _, _, c in exps])
    kept = weight.sum(axis=1)
    out: F64 = sums[:, columns, thirds] / kept[:, None]
    return out


def polynomial_features(
    net_z: npt.NDArray[np.floating],
    *,
    tau: int,
    depth: int,
    reported: npt.NDArray[np.bool_] | None = None,
) -> F64:
    r"""Return each row's §5.1 feature at τ_s\* = 3 through the exact polynomial form.

    The batched counterpart of :func:`gcpsig.paths.features.subpath_expected_signature`: row ``r``
    of the result is that function's value on ``net_z[r]`` and ``reported[r]``, to rounding
    (``docs/phase2_diagnostics.md`` 2026-12-10), with the same complete-sub-path mask, the same
    divide by the count kept and the trailing ``T mod 3`` seconds dropped.

    Parameters
    ----------
    net_z
        ``(rows, T)`` network z-series, one window or tile a row.
    tau
        Must be 3 (:data:`TAU`); stated so a caller at another τ_s is refused rather than given a
        τ_s = 3 feature.
    depth
        Truncation depth, one of the locked ``{4, 5, 6}``.
    reported
        ``(rows, T)`` boolean flags, ``True`` where at least one egg reported; ``None`` reads
        every second as reported.

    Returns
    -------
    np.ndarray of float64, shape ``(rows, Σ_{n=1}^{L} 4ⁿ)``

    Raises
    ------
    ValueError
        If ``net_z`` is not 2-D, ``tau`` is not 3, ``T < 3``, ``reported`` is not a boolean
        array of ``net_z``'s shape, or ``depth`` is not a locked depth.
    NoCompleteSubpathError
        If some row's every sub-window holds an unreported second; the message names the first.
    """
    steps, complete = _validate(net_z, reported, tau=tau)
    empty = np.flatnonzero(~complete.any(axis=1))
    if empty.size:
        raise NoCompleteSubpathError(
            f"row {int(empty[0])} ({empty.size} in all): none of its {complete.shape[1]} "
            f"sub-windows of {TAU} s has a reporting egg in every second"
        )
    pmap = polynomial_map(depth)
    rows = steps.shape[0]
    out = np.empty((rows, truncated_signature_dim(N_CHANNELS, depth)), dtype=np.float64)
    for start in range(0, rows, _ROW_CHUNK):
        part = slice(start, start + _ROW_CHUNK)
        out[part] = _monomial_means(steps[part], complete[part], depth) @ pmap.coef
    return out


def polynomial_feature(
    net_z: npt.NDArray[np.floating],
    *,
    tau: int,
    depth: int,
    reported: npt.NDArray[np.bool_] | None = None,
) -> F64:
    r"""Return one series' §5.1 feature at τ_s\* = 3 through the exact polynomial form.

    :func:`gcpsig.paths.features.subpath_expected_signature` with the arithmetic replaced: same
    arguments, same mask, same exceptions in the same order, and its value to rounding.

    Parameters
    ----------
    net_z
        ``(T,)`` network z-series.
    tau, depth, reported
        As :func:`polynomial_features`, for one row (``reported`` of shape ``(T,)``).

    Returns
    -------
    np.ndarray of float64, shape ``(Σ_{n=1}^{L} 4ⁿ,)``

    Raises
    ------
    ValueError
        If ``net_z`` is not 1-D, or as :func:`polynomial_features`.
    NoCompleteSubpathError
        If every sub-window holds an unreported second.
    """
    z = np.asarray(net_z)
    if z.ndim != 1:
        raise ValueError(f"net_z must be 1-D (n_seconds,); got ndim={z.ndim}")
    flags = None if reported is None else np.asarray(reported)[None, ...]
    row: F64 = polynomial_features(z[None, :], tau=tau, depth=depth, reported=flags)[0]
    return row


# ---------------------------------------------------------------------------
# The form a synthetic calibration computes the feature in
# ---------------------------------------------------------------------------

#: The forms a synthetic calibration's record may state.
FEATURE_FORMS: Final[tuple[str, str]] = (FEATURE_FORM_POLYNOMIAL, FEATURE_FORM_IISIGNATURE)

#: The fields a record states its form in (:func:`feature_form_echo`'s keys).
FEATURE_FORM_FIELDS: Final[tuple[str, str]] = ("feature_form", "feature_digest")


def require_feature_form(form: str) -> str:
    """Return ``form`` if it names one of :data:`FEATURE_FORMS`; refuse it otherwise.

    Raises
    ------
    ValueError
        If ``form`` is not :data:`FEATURE_FORM_POLYNOMIAL` or :data:`FEATURE_FORM_IISIGNATURE`.
    """
    if form not in FEATURE_FORMS:
        raise ValueError(f"feature form must be one of {FEATURE_FORMS}; got {form!r}")
    return form


def effective_feature_form(form: str, *, tau: int | None) -> str:
    r"""Return the form a feature at ``tau`` is computed in when ``form`` is asked for.

    The polynomial form exists at τ_s\* = 3 only: asked for at any other τ_s, the feature goes
    through iisignature (amendment 2026-12-10, sixth entry: "A feature at any other τ_s goes
    through iisignature"), and the record says so. ``tau=None``, the engine's whole-window
    signature, is such a τ_s.

    Raises
    ------
    ValueError
        If ``form`` is not one of :data:`FEATURE_FORMS`.
    """
    require_feature_form(form)
    if form == FEATURE_FORM_POLYNOMIAL and tau == TAU:
        return FEATURE_FORM_POLYNOMIAL
    return FEATURE_FORM_IISIGNATURE


def feature_form_echo(form: str, *, tau: int | None) -> dict[str, str | None]:
    """Return the two fields a synthetic calibration's record states about its feature.

    ``feature_form`` is the form the feature was computed in (:func:`effective_feature_form`), and
    ``feature_digest`` is :data:`POLYNOMIAL_FEATURE_DIGEST` for the polynomial form and ``None`` for
    iisignature. The lock-in gate refuses a record without them, or one whose digest is not the one
    fixed (``gcpsig.controls.runners.aggregator``; amendment 2026-12-10, sixth entry).
    """
    effective = effective_feature_form(form, tau=tau)
    digest = POLYNOMIAL_FEATURE_DIGEST if effective == FEATURE_FORM_POLYNOMIAL else None
    return {"feature_form": effective, "feature_digest": digest}


def complete_rows(reported: npt.NDArray[np.bool_]) -> npt.NDArray[np.bool_]:
    """Return, for each row of ``(rows, T)`` flags, whether it holds a complete 3-s sub-path."""
    flags = np.asarray(reported, dtype=np.bool_)
    m = flags.shape[1] // TAU
    if m < 1:
        return np.zeros(flags.shape[0], dtype=np.bool_)
    whole = np.all(flags[:, : m * TAU].reshape(flags.shape[0], m, TAU), axis=2)
    return np.asarray(np.any(whole, axis=1), dtype=np.bool_)


def series_features(
    net_z: npt.NDArray[np.floating],
    *,
    tau: int,
    depth: int,
    form: str,
    reported: npt.NDArray[np.bool_] | None = None,
) -> F64:
    """Return each row's §5.1 feature in ``form``: the synthetic calibrations' series bridge.

    Through iisignature, row ``r`` is :func:`~gcpsig.paths.features.subpath_expected_signature` of
    ``net_z[r]`` and ``reported[r]``, called once a row as the harnesses called it before amendment
    2026-12-10 (sixth entry), so that form is theirs to the byte. Through the polynomial form it is
    :func:`polynomial_features` of the whole batch.

    Raises
    ------
    ValueError
        As the form's own function does, and if ``form`` is not one of :data:`FEATURE_FORMS`.
    NoCompleteSubpathError
        If some row has no complete sub-path.
    """
    z = np.asarray(net_z)
    if z.ndim != 2:
        raise ValueError(f"net_z must be 2-D (rows, seconds); got ndim={z.ndim}")
    if effective_feature_form(form, tau=tau) == FEATURE_FORM_POLYNOMIAL:
        return polynomial_features(z, tau=tau, depth=depth, reported=reported)
    flags = None if reported is None else np.asarray(reported)
    rows = [
        subpath_expected_signature(
            z[r], tau=tau, depth=depth, reported=None if flags is None else flags[r]
        )
        for r in range(z.shape[0])
    ]
    return np.asarray(np.vstack([row[None, :] for row in rows]), dtype=np.float64)


def stack_features(windows: Sequence[Window], *, tau: int, depth: int, form: str) -> F64:
    """Return each window's §5.1 feature in ``form``: the synthetic calibrations' window bridge.

    Through iisignature it is :func:`~gcpsig.paths.features.stack_window_features` itself, the
    bridge every harness read before amendment 2026-12-10 (sixth entry). Through the polynomial
    form, each window's :meth:`~gcpsig.paths.window.Window.network_z_series` and
    :meth:`~gcpsig.paths.window.Window.reported_seconds`, the inputs
    :func:`~gcpsig.paths.features.window_feature` reads, go through :func:`polynomial_features`,
    windows of one duration in one batch, the rows returned in the windows' order.

    Only a run whose trials the project's generators drew in memory may ask for the polynomial
    form; a run that reads trial values from a file calls
    :func:`~gcpsig.paths.features.stack_window_features` (the amendment's scope, pinned by tests).

    Raises
    ------
    ValueError
        If ``windows`` is empty, or as :func:`series_features`.
    NoCompleteSubpathError
        If a window has no complete sub-path; the message names the first such window.
    """
    if effective_feature_form(form, tau=tau) == FEATURE_FORM_IISIGNATURE:
        return stack_window_features(windows, tau=tau, depth=depth)
    if not windows:
        raise ValueError("windows must contain at least one window")
    out = np.empty((len(windows), truncated_signature_dim(N_CHANNELS, depth)), dtype=np.float64)
    groups: dict[int, list[int]] = {}
    for i, window in enumerate(windows):
        groups.setdefault(int(window.duration_seconds), []).append(i)
    for indices in groups.values():
        net = np.stack([windows[i].network_z_series() for i in indices])
        flags = np.stack([windows[i].reported_seconds() for i in indices])
        empty = np.flatnonzero(~complete_rows(flags))
        if empty.size:
            first = windows[indices[int(empty[0])]]
            raise NoCompleteSubpathError(
                f"window at {first.t_start.isoformat()} ({first.duration_seconds} s): none of "
                f"its sub-windows of {TAU} s has a reporting egg in every second"
            )
        out[indices] = polynomial_features(net, tau=tau, depth=depth, reported=flags)
    return out


def window_feature_in(window: Window, *, tau: int, depth: int, form: str) -> F64:
    """Return one window's §5.1 feature in ``form`` (:func:`stack_features` of one window).

    Through iisignature it is :func:`~gcpsig.paths.features.window_feature` itself.

    Raises
    ------
    NoCompleteSubpathError
        If the window has no complete sub-path.
    """
    if effective_feature_form(form, tau=tau) == FEATURE_FORM_IISIGNATURE:
        return window_feature(window, tau=tau, depth=depth)
    row: F64 = stack_features([window], tau=tau, depth=depth, form=form)[0]
    return row
