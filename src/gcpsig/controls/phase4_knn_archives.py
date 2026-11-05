r"""Exact-kNN synthetic archives for §6.8.5 (a-ii)'s response fit and (a-iii)'s cross-check.

A kNN archive is a per-second synthetic network z-series carrying a structure model, scored with the
production kNN score computed exactly — the construction the adoption measurement ran
(``scripts/study1_phase4_knn_aggregate.py``; ``docs/phase4_diagnostics.md`` 2026-09-20), ported here
under production's geometry: the 10% holdout is the corpus and is never scored (amendment 2026-09-25,
seventh entry), and the last two grid positions, whose windows overrun the span, are absent.

The score is the production score, not a surrogate:

- **The feature.** Every §5.1 coordinate is an exact polynomial of degree ≤ 5 in a 3-s sub-path's
  steps, spanning 44 dimensions (``docs/phase4_diagnostics.md`` 2026-09-18). A window's feature is
  ``coef₀ + z·V₄₄``, with ``z`` the window's summed monomials times ``P = U·S`` over 300 sub-paths,
  from the thin SVD of the 55 non-constant rows of the monomial → feature map (:func:`feature_span`).
- **The distance.** ``F ↦ z`` is an isometry of the span, so the production variance norm — squared
  distances whitened by the centred corpus's singular values — is reproduced exactly in ``z``, and
  the kNN-Mean over k = 50 runs there in batches (:func:`knn_scores`). A test checks it against
  :class:`gcpsig.anomaly.score.KNNAnomalyScorer` on real §5.1 features.

Two uses:

- :func:`knn_archive_p` — one (a-iii) archive's headline p for a structured model.
- :func:`response_statistics` and :func:`fit_structure_response` — the second-order
  :class:`~gcpsig.controls.phase4_fields.StructureResponse` the score-level (a-ii) arm needs, from
  designed archives in which one covariate cycles through five levels day by day
  (:data:`RESPONSE_LEVELS`) and the others are zero.

References
----------
- ``docs/pre_registration.md`` §6.8 item 5 (a), as amended 2026-09-26.
- ``docs/amendments.md`` 2026-09-26.
- ``docs/phase4_diagnostics.md`` 2026-09-18 (the 44-dimensional span), 2026-09-20 (the kNN
  archives).
"""

from __future__ import annotations

import itertools
import math
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt
from scipy.signal import lfilter

from gcpsig.anomaly.enrichment import (
    AggregateScoreField,
    EventWindow,
    aggregate_enrichment,
    aggregate_event_arms,
    aggregate_field_ranks,
    build_aggregate_score_field,
)
from gcpsig.anomaly.scan import _SCAN_SIGNATURE_DEPTH, STRIDE_SECONDS, WINDOW_SECONDS
from gcpsig.anomaly.score import K_NEIGHBORS
from gcpsig.config import RNG_SEED
from gcpsig.controls.phase4_fields import (
    A_W,
    BURST_EXCESS,
    MU_Z,
    RHO_T,
    SECONDS_PER_DAY,
    STRUCTURED_MODELS,
    ControlGrid,
    RealisedStructure,
    StructureResponse,
    covariates_from,
    production_keep_mask,
    realise_structure,
    score_frame,
)
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE, subpath_expected_signature

F64 = npt.NDArray[np.float64]
I64 = npt.NDArray[np.int64]

TAU: Final[int] = SUBPATH_TAU_HEADLINE
DEPTH: Final[int] = _SCAN_SIGNATURE_DEPTH
SUBPATHS_PER_BLOCK: Final[int] = STRIDE_SECONDS // TAU
SUBPATHS_PER_WINDOW: Final[int] = WINDOW_SECONDS // TAU
BLOCKS_PER_WINDOW: Final[int] = WINDOW_SECONDS // STRIDE_SECONDS
#: Dimension of the §5.1 feature's span over 3-s sub-paths at depth 5.
SPAN_RANK: Final[int] = 44
#: The fitting points of the monomial map: the adoption measurement's seed.
_MAP_SEED: Final[tuple[int, int]] = (2026091901, 999_999)
#: Days simulated at a time.
CHUNK_DAYS: Final[int] = 14
#: Queries per kNN batch and windows per scoring chunk.
_BATCH: Final[int] = 128
_WINDOW_CHUNK: Final[int] = 65_536

#: Levels a designed archive cycles its covariate through, day by day, in GCP-scale units.
RESPONSE_LEVELS: Final[tuple[float, ...]] = (-2.0, -1.0, 0.0, 1.0, 2.0)
RESPONSE_KINDS: Final[tuple[str, ...]] = ("variance", "mean", "lag")
#: Above this a design's Gram matrix leaves too few digits to identify a quadratic. The registered
#: design reads about 20; a covariate taking two values reads 1e16 or more.
MAX_GRAM_CONDITION: Final[float] = 1e12

#: Random streams, disjoint from the control's.
_KNN_STREAM_BASE: Final[int] = 40
_MODEL_INDEX: Final[dict[str, int]] = {m.label: i for i, m in enumerate(STRUCTURED_MODELS)}
#: (a-iii)'s kNN archives' streams, by model, and the designed response archives', by covariate:
#: every record states the one it drew, and the §6.8.5 verdict echoes them for the lock-in gate to
#: audit (§11, amendment 2026-10-21). Unchanged since each was introduced on 2026-09-26, so a record
#: written before records stated them drew these (the ``controls/`` round, chunk 2, lens 1, K2).
KNN_STREAMS: Final[dict[str, int]] = {
    label: _KNN_STREAM_BASE + index for label, index in _MODEL_INDEX.items()
}
RESPONSE_STREAMS: Final[dict[str, int]] = {"variance": 60, "mean": 61, "lag": 62}


def monomial_exponents() -> list[tuple[int, ...]]:
    """Exponents of the monomials of degree ≤ :data:`DEPTH` in a sub-path's three steps, 56 in all."""
    exps = {e for d in range(DEPTH + 1) for e in itertools.product(range(d + 1), repeat=TAU)}
    return sorted((e for e in exps if sum(e) <= DEPTH), key=lambda e: (sum(e), e))


@dataclass(frozen=True, eq=False)
class FeatureSpan:
    """The exact monomial → §5.1 feature map and its 44-dimensional span.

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
    """Fit (once) the exact polynomial map from a sub-path's monomials to its §5.1 feature.

    Raises
    ------
    RuntimeError
        If the span's rank is not :data:`SPAN_RANK` — the feature would not be what production
        computes.
    """
    if _SPAN:
        return _SPAN[0]
    exps = monomial_exponents()
    rng = np.random.default_rng(np.random.SeedSequence(list(_MAP_SEED)))
    x = rng.uniform(-1.5, 1.5, size=(500, TAU))
    feats = np.vstack([subpath_expected_signature(r, tau=TAU, depth=DEPTH) for r in x])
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


def monomial_block_sums(x: F64) -> F64:
    """Per-300-s block sums of the 55 non-constant monomials of each 3-s sub-path, ``(blocks, 55)``.

    Raises
    ------
    ValueError
        If ``x`` is not a whole number of blocks.
    """
    if x.size % STRIDE_SECONDS:
        raise ValueError(f"series length {x.size} is not a multiple of {STRIDE_SECONDS}")
    a, b, c = x[0::3], x[1::3], x[2::3]
    powers = []
    for v in (a, b, c):
        p = [np.ones_like(v), v, v * v]
        p += [p[2] * p[1], p[2] * p[2], p[2] * p[2] * p[1]]
        powers.append(p)
    pa, pb, pc = powers
    cols = [pa[i] * pb[j] * pc[k] for (i, j, k) in monomial_exponents()[1:]]
    return np.stack([col.reshape(-1, SUBPATHS_PER_BLOCK).sum(axis=1) for col in cols], axis=1)


def _ar_unit(x: F64, rho: float, y_prev: float | None) -> F64:
    """Filter ``x`` into a unit-variance AR(1) with coefficient ``rho``, continuing ``y_prev``."""
    c = math.sqrt(1.0 - rho * rho)
    if y_prev is None:
        y = np.empty_like(x)
        y[0] = x[0]
        if x.size > 1:
            y[1:], _ = lfilter([c], [1.0, -rho], x[1:], zi=[rho * x[0]])
        return y
    y, _ = lfilter([c], [1.0, -rho], x, zi=[rho * y_prev])
    return np.asarray(y, dtype=np.float64)


def simulate_seconds(
    realised: RealisedStructure,
    rng: np.random.Generator,
    first_day: int,
    n_days: int,
    y_prev: float | None,
) -> tuple[F64, float | None]:
    """One chunk of the per-second network z-series carrying ``realised``.

    Unit normals, then each day's lag-1 correlation (continuing the previous day's last value), then
    scaled by the root of the per-second variance multiplier (day × diurnal × burst), then shifted
    by the day's mean — the adoption measurement's order. Overlapping bursts carry the excess once
    (:func:`~gcpsig.controls.phase4_fields.realise_structure`), not once per burst as the adoption
    measurement's builder did (the ``scripts/`` round, chunk 2, lens 4, S4).

    Returns
    -------
    tuple
        The seconds and the last value, for the next chunk's lag.
    """
    x = rng.standard_normal(n_days * SECONDS_PER_DAY)
    lag = realised.lag_day[first_day : first_day + n_days] * RHO_T
    if np.any(lag):
        for j in range(n_days):
            seg = slice(j * SECONDS_PER_DAY, (j + 1) * SECONDS_PER_DAY)
            x[seg] = _ar_unit(x[seg], float(lag[j]), y_prev)
            y_prev = float(x[seg][-1])
    var = np.repeat(realised.var_day[first_day : first_day + n_days], SECONDS_PER_DAY)
    if realised.diurnal:
        sod = np.arange(SECONDS_PER_DAY)
        var = var * np.tile(
            1.0 + realised.diurnal * A_W * np.cos(2.0 * np.pi * sod / SECONDS_PER_DAY), n_days
        )
    if realised.burst_starts.size:
        c0, c1 = first_day * SECONDS_PER_DAY, (first_day + n_days) * SECONDS_PER_DAY
        inside = np.zeros(c1 - c0, dtype=bool)
        overlap = (realised.burst_starts < c1) & (realised.burst_ends > c0)
        for a, b in zip(realised.burst_starts[overlap], realised.burst_ends[overlap], strict=True):
            inside[max(int(a), c0) - c0 : min(int(b), c1) - c0] = True
        var = np.where(inside, var * (1.0 + BURST_EXCESS), var)
    x *= np.sqrt(var)
    x += np.repeat(realised.mean_day[first_day : first_day + n_days] * MU_Z, SECONDS_PER_DAY)
    return x, y_prev


def simulate_block_z(realised: RealisedStructure, rng: np.random.Generator) -> F64:
    """Span coordinates of every 300-s block of an archive carrying ``realised``, ``(blocks, 44)``."""
    grid = realised.grid
    span = feature_span()
    out = np.empty((grid.n_windows, SPAN_RANK))
    per_day = SECONDS_PER_DAY // STRIDE_SECONDS
    y_prev: float | None = None
    for d0 in range(0, grid.n_days, CHUNK_DAYS):
        nd = min(CHUNK_DAYS, grid.n_days - d0)
        x, y_prev = simulate_seconds(realised, rng, d0, nd, y_prev)
        out[d0 * per_day : (d0 + nd) * per_day] = monomial_block_sums(x) @ span.projection
    return out


def window_z(block_z: F64, idx: I64) -> F64:
    """Span coordinates of windows ``idx``: the sum of their three blocks, per sub-path."""
    total = block_z[idx]
    for offset in range(1, BLOCKS_PER_WINDOW):
        total = total + block_z[idx + offset]
    out: F64 = total / SUBPATHS_PER_WINDOW
    return out


def whitener(z_corpus: F64) -> tuple[F64, F64, F64]:
    """Return the corpus mean, the whitening map V·S⁻¹ and the whitened corpus (the variance norm)."""
    mu = z_corpus.mean(axis=0)
    centred = z_corpus - mu
    _, s, vt = np.linalg.svd(centred, full_matrices=False)
    w = vt.T / s
    return mu, w, centred @ w


def knn_scores(y: F64, corpus: F64, k: int = K_NEIGHBORS) -> F64:
    """kNN-Mean of the ``k`` smallest squared whitened distances: the production score."""
    cn = np.einsum("ij,ij->i", corpus, corpus)
    c2 = -2.0 * corpus
    out = np.empty(y.shape[0])
    for s in range(0, y.shape[0], _BATCH):
        q = y[s : s + _BATCH]
        d = q @ c2.T
        d += cn[None, :]
        part = np.partition(d, k - 1, axis=1)[:, :k] + np.einsum("ij,ij->i", q, q)[:, None]
        out[s : s + _BATCH] = np.maximum(part, 0.0).mean(axis=1)
    return out


def archive_scores(block_z: F64, keep: npt.NDArray[np.bool_]) -> F64:
    """Scores of the kept windows, NaN elsewhere; the corpus is the fitting windows not kept.

    The fitting windows are the grid less its last two positions; those not kept are the holdout,
    fit-only and never scored.

    Raises
    ------
    ValueError
        If the holdout has fewer than k windows.
    """
    n = block_z.shape[0]
    n_fit = n - (BLOCKS_PER_WINDOW - 1)
    holdout = np.flatnonzero(~keep[:n_fit]).astype(np.int64)
    if holdout.size < K_NEIGHBORS:
        raise ValueError(f"a holdout of {holdout.size} windows cannot serve k = {K_NEIGHBORS}")
    mu, w, corpus = whitener(window_z(block_z, holdout))
    scored = np.flatnonzero(keep).astype(np.int64)
    out = np.full(n, np.nan)
    for s in range(0, scored.size, _WINDOW_CHUNK):
        part = scored[s : s + _WINDOW_CHUNK]
        out[part] = knn_scores((window_z(block_z, part) - mu) @ w, corpus)
    return out


def knn_archive_field(
    grid: ControlGrid, *, model: str, replicate: int, seed: int = RNG_SEED
) -> AggregateScoreField:
    """One (a-iii) kNN archive's score field for ``model``, before any event is read.

    Replicate r draws the structure, then the production gaps, then the seconds, all from
    ``default_rng([seed, 40 + model index, r])``.

    Raises
    ------
    ValueError
        For an unknown model.
    """
    if model not in _MODEL_INDEX:
        raise ValueError(f"unknown structured model {model!r}")
    rng = np.random.default_rng([seed, KNN_STREAMS[model], replicate])
    realised = realise_structure(grid, STRUCTURED_MODELS[_MODEL_INDEX[model]], rng)
    keep = production_keep_mask(grid.n_windows, rng)
    scores = archive_scores(simulate_block_z(realised, rng), keep)
    return build_aggregate_score_field(
        score_frame(grid, scores, keep), start_date=grid.start, end_date=grid.end
    )


def knn_field_path(fields_dir: Path, model: str, replicate: int) -> Path:
    """Where :func:`knn_archive_p` keeps one archive's ranks: ``<model>_<replicate:05d>.npy``."""
    return fields_dir / f"{model}_{replicate:05d}.npy"


def knn_archive_p(
    grid: ControlGrid,
    events: Sequence[EventWindow],
    *,
    model: str,
    replicate: int,
    seed: int = RNG_SEED,
    fields_dir: Path | None = None,
) -> float:
    """One (a-iii) kNN archive's headline p for ``model``.

    With ``fields_dir``, the archive's field is also kept there as its ranks
    (:func:`~gcpsig.anomaly.enrichment.aggregate_field_ranks`, 4 bytes a window), written to a
    temporary name and renamed into place, so a later change to the statistic re-reads the field
    (:func:`~gcpsig.anomaly.enrichment.aggregate_field_from_ranks`) instead of regenerating it
    (amendment 2026-10-10, second entry).

    Raises
    ------
    ValueError
        For an unknown model or an empty headline set.
    """
    headline = aggregate_event_arms(events).headline
    if not headline:
        raise ValueError("the headline set is empty")
    field_ = knn_archive_field(grid, model=model, replicate=replicate, seed=seed)
    if fields_dir is not None:
        path = knn_field_path(fields_dir, model, replicate)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        with tmp.open("wb") as fh:
            np.save(fh, aggregate_field_ranks(field_))
        os.replace(tmp, path)
    return float(aggregate_enrichment(field_, headline).p_value)


# ------------------------------------------------------------------------------ the response fit


def designed_structure(grid: ControlGrid, kind: str) -> RealisedStructure:
    """Build a structure in which ``kind`` cycles through :data:`RESPONSE_LEVELS` day by day.

    Raises
    ------
    ValueError
        For an unknown kind.
    """
    if kind not in RESPONSE_KINDS:
        raise ValueError(f"unknown covariate kind {kind!r}")
    level = np.resize(np.asarray(RESPONSE_LEVELS), grid.n_days)
    zero = np.zeros(grid.n_days)
    empty = np.empty(0, dtype=np.int64)
    return RealisedStructure(
        grid=grid,
        var_day=1.0 + level * A_W if kind == "variance" else np.ones(grid.n_days),
        mean_day=level if kind == "mean" else zero,
        lag_day=level if kind == "lag" else zero,
        diurnal=0.0,
        burst_starts=empty,
        burst_ends=empty,
    )


@dataclass(frozen=True)
class ResponseStatistics:
    """Sufficient statistics for regressing normal scores g on a covariate x and x².

    ``moments[j] = Σ x^j`` for j = 0..4 and ``cross[j] = Σ x^j·g`` for j = 0..2, over scored windows.
    """

    kind: str
    moments: tuple[float, ...]
    cross: tuple[float, ...]


def response_statistics(
    grid: ControlGrid, kind: str, *, replicate: int, seed: int = RNG_SEED
) -> ResponseStatistics:
    """One designed kNN archive's sufficient statistics for the ``kind`` response.

    The regressand is the archive's normal scores before de-seasonalisation — the scale the
    score-level fields are built on — over the scored windows.
    """
    realised = designed_structure(grid, kind)
    rng = np.random.default_rng([seed, RESPONSE_STREAMS[kind], replicate])
    keep = production_keep_mask(grid.n_windows, rng)
    scores = archive_scores(simulate_block_z(realised, rng), keep)
    field_ = build_aggregate_score_field(
        score_frame(grid, scores, keep), start_date=grid.start, end_date=grid.end
    )
    x_all = getattr(covariates_from(realised), kind)
    present = field_.present
    x, g = x_all[present], field_.normal_scores[present]
    return ResponseStatistics(
        kind=kind,
        moments=tuple(float(np.sum(x**j)) for j in range(5)),
        cross=tuple(float(np.sum(x**j * g)) for j in range(3)),
    )


def _check_statistics(stats: ResponseStatistics) -> None:
    """Refuse statistics no scan could have written."""
    if len(stats.moments) != 5 or len(stats.cross) != 3:
        raise ValueError(f"{stats.kind}: expected 5 moments and 3 cross terms; got {stats!r}")
    if not all(math.isfinite(v) for v in (*stats.moments, *stats.cross)):
        raise ValueError(f"{stats.kind}: non-finite statistics: {stats!r}")
    n, m1, m2, _, m4 = stats.moments
    if n < 3:
        raise ValueError(f"{stats.kind}: three coefficients need three windows; got {stats!r}")
    # Cauchy-Schwarz, which also keeps Σx² and Σx⁴ from being negative (lens 8, L5: a negative Σx²
    # was accepted and flipped the variance response's sign). Equality needs one level, so rounding
    # cannot refuse a designed archive, whose level changes daily.
    if m1 * m1 > n * m2 or m2 * m2 > n * m4:
        raise ValueError(f"{stats.kind}: no sample has these moments: {stats!r}")


def fit_structure_response(
    statistics: Mapping[str, Sequence[ResponseStatistics]],
) -> StructureResponse:
    """Pool each kind's designed archives and fit g = a + b·x + c·x² by least squares.

    The composer's re-fit reads the same statistics through this function, so it checks that a
    response agrees with its record and cannot see a wrong record; these refusals are the only
    check of the record itself (the ``controls/`` round, chunk 2, lens 3, I4).

    Raises
    ------
    ValueError
        If a kind has no archives, a statistic is filed under the wrong kind or is malformed, or
        a kind's design cannot identify a quadratic.
    """
    coefficients: dict[str, tuple[float, float]] = {}
    for kind in RESPONSE_KINDS:
        rows = statistics.get(kind, ())
        if not rows:
            raise ValueError(f"no designed archives for the {kind!r} response")
        if any(r.kind != kind for r in rows):
            raise ValueError(f"a statistic filed under {kind!r} is for another kind")
        for row in rows:
            _check_statistics(row)
        m = np.sum([r.moments for r in rows], axis=0)
        c = np.sum([r.cross for r in rows], axis=0)
        gram = np.array([[m[i + j] for j in range(3)] for i in range(3)])
        if not np.linalg.cond(gram) < MAX_GRAM_CONDITION:
            raise ValueError(f"the {kind!r} design cannot identify a quadratic: {m!r}")
        _, b, q = np.linalg.solve(gram, c)
        coefficients[kind] = (float(b), float(q))
    return StructureResponse(
        variance=coefficients["variance"][0],
        variance_sq=coefficients["variance"][1],
        mean=coefficients["mean"][0],
        mean_sq=coefficients["mean"][1],
        lag=coefficients["lag"][0],
        lag_sq=coefficients["lag"][1],
    )
