"""Phase 4 by the literature-supported route: the production kNN score, aggregated over events.

Why this exists
---------------
The Phase-4 scan scores each window label-free with SigMahaKNN and counts events among the top 500
windows. That design has no power at the GCP's reported size (``docs/phase4_diagnostics.md``
2026-09-19): no score can lift a 0.33σ window into the top 0.03%. A literature search the project
lead commissioned on 2026-09-19 found one supported route. It keeps the label-free score and
replaces the top-500 count with a combination over *all* event windows: ranks or conformal
p-values → per-event z → Stouffer. The SigMahaKNN authors' group has moved this way itself
(Lemercier … Lyons 2025, arXiv:2511.08855), with statistical footing in Magnani, Sesia & Solari
(arXiv:2308.05534). Its power had only an idealised estimate. The lead asked for it measured
(2026-09-19). Nothing is gated and nothing in the protocol moves.

The score is the production score, computed exactly — not a surrogate
----------------------------------------------------------------------
- **The feature.** Every §5.1 coordinate is an exact polynomial of degree ≤ 5 in a 3-s sub-path's
  steps, spanning 44 dimensions (``docs/phase4_diagnostics.md`` 2026-09-18). A window's feature is
  therefore F = coef₀ + z·Vᵀ, where z = (Σ_window monomials)·P / 300. P = U·S comes from the thin SVD
  of the 55 non-constant rows of the exact monomial → feature map, and V is orthonormal.
- **The distance.** F ↦ z is an isometry of the span, so the production variance norm
  (``fit_variance_norm`` + ``score_query``: squared whitened distances by the centred corpus's
  singular values) is reproduced exactly in z coordinates. The kNN-Mean over k = 50 then runs in
  44 dimensions, in batches.
- **Checked at startup**, with ``FATAL`` on failure:
  - a small-corpus comparison against ``KNNAnomalyScorer`` on real windows *(the §5.1 features of
    3,000 synthetic Gaussian null windows, in ``check`` only, once per subjob before ``run``;
    corrected 2026-10-21, the ``scripts/`` round, chunk 2, lens 2, C8; its 40 queries are one batch,
    and ``score_windows`` and ``window_z``, which ``run`` scores with, are not reached by it: lens 7,
    V3)*;
  - on probe windows of every task's first archive, the z coordinates against
    ``subpath_expected_signature``.

What it measures (fixed before any production run)
--------------------------------------------------
- **The archives are job 1009364's and job 1009481's, exactly.** The frozen generator of
  ``study1_phase4_targeted_power.py`` runs with its per-chunk block function wrapped, so this script
  sees the same seconds. An in-run guard checks the H2 block sums against a plain call.
- **The corpus** is a uniform 10% holdout of the archive's windows (157,651), scored along with
  every other window, as in production. *(Corrected 2026-10-21, the ``scripts/`` round, chunk 2, lens 4, S5: production's scan
  never scored its holdout, at this script's pin as at HEAD (``gcpsig.anomaly.scan``); the
  difference is disclosed in ``docs/phase4_diagnostics.md`` 2026-09-25, second entry.)*
- **Power (tasks 0–7, replicates 0–199, 25 each).** Effects: netvar, push and volatility; spread or
  concentrated; 1× and ½×. These are job 1009364's cells and effect seeds. The temporal cells are
  omitted: the kNN's measured lag response is about 5% of the optimum. Only the windows touching an
  effect are re-scored, against the null archive's corpus.
- **Type-I (tasks 8–15, replicates 0–399, 100 each)** on job 1009481's archives:
  - seasonal 0.3× (December peak) — the current test's H2 read 0.034 there;
  - the New-Year bump 0.3× — H2 read 0.110.
  The stationary Type-I comes from the power runs' null archives.
- **The aggregate.** Archive-wide normal scores of the kNN score, one-sided since high means
  anomalous. Each event's full or central window set gives z_e, and T = Σ z_e / √M. p-values use the
  day-shift null (5,473 shifts) and a naive N(0, 1). The same is computed after harmonic
  de-seasonalisation of the normal scores (``dsh``).

What it does not establish
--------------------------
- **The corpus is taken from the null archive in the power cells.** In reality about 5% of holdout
  windows would carry the effect, which slightly lowers event windows' anomaly. That makes the
  power reported here a slight overstatement.
- **Synthetic Gaussian archives**, with the §1 caveats of ``docs/phase4_diagnostics.md`` 2026-09-19
  (second entry).
- **Conformal p-values against the corpus are not computed separately.** Archive-wide ranks are
  their large-sample equivalent. Fisher's combination is not run, since it suits sparse signals and
  this one is dense.

Result
------
Run as Atlas array **1009608[]**, 2026-09-20/21, all 16 subjobs exit 0. Recorded in
``docs/phase4_diagnostics.md`` 2026-09-20. In one line: the route has power (0.925 for a spread
correlational effect under ``full``, 0.800 for a concentrated one under ``central``, a push invisible
in every cell), and the two window rules separate on calibration — ``central`` is nominal under both
non-stationary models while ``full`` reaches Type-I 0.050 at α = 0.01 under the New-Year bump, which
de-seasonalisation does not repair. No cut moved; the choice is the lead's.

Usage::

    # Atlas: scripts/hpc/calibration/study1_phase4_knn_aggregate.pbs (array 0-15)
    python scripts/study1_phase4_knn_aggregate.py run --task I --calendar C --out DIR
    uv run python scripts/study1_phase4_knn_aggregate.py evaluate --out DIR
"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import argparse
import json
import math
import multiprocessing as mp
import sys
import time
from dataclasses import replace
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
from scipy.special import ndtr

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_phase4_seasonal_fixes as sea
import study1_phase4_targeted_power as base

from gcpsig.anomaly.scan import HOLDOUT_FRACTION
from gcpsig.anomaly.score import K_NEIGHBORS
from gcpsig.paths.features import subpath_expected_signature

F64 = npt.NDArray[np.float64]
I64 = npt.NDArray[np.int64]

SEED_KNN: Final[int] = 2026092001
N_CORPUS: Final[int] = round(HOLDOUT_FRACTION * base.N_BLOCKS)
BATCH: Final[int] = 128
WINDOW_CHUNK: Final[int] = 65_536
R_POWER: Final[int] = 200
POWER_TASKS: Final[int] = 8
R_TYPE1: Final[int] = 400
TYPE1_MODELS: Final[tuple[int, ...]] = (11, 21)  # sea.MODELS_S: seasonal_0.3, newyear_0.3
TYPE1_TASKS_PER_MODEL: Final[int] = 4
N_TASKS: Final[int] = POWER_TASKS + len(TYPE1_MODELS) * TYPE1_TASKS_PER_MODEL
VARIANTS: Final[tuple[str, ...]] = ("raw", "dsh")
NULLS: Final[tuple[str, ...]] = ("day", "naive")


def power_cells() -> list[tuple[int, base.CellB]]:
    """Job 1009364's Part-B cells without the temporal ones, with their original indices."""
    return [(ci, c) for ci, c in enumerate(base.cells_b()) if c.effect != "temporal"]


# ------------------------------------------------------------------------------ the exact map


_MAP: list[tuple[F64, F64]] = []


def feature_map() -> tuple[F64, F64]:
    """Return ``(coef, P)``: the monomial → feature map (56 × 1364) and its 55 × 44 span factor."""
    if _MAP:
        return _MAP[0]
    exps = base._monomials()
    rng = np.random.default_rng(np.random.SeedSequence([base.SEED_WINDOWS, 999_999]))
    x = rng.uniform(-1.5, 1.5, size=(500, base.TAU))
    feats = np.vstack([subpath_expected_signature(r, tau=base.TAU, depth=base.DEPTH) for r in x])
    design = np.stack([np.prod(x ** np.asarray(e), axis=1) for e in exps], axis=1)
    coef, *_ = np.linalg.lstsq(design, feats, rcond=None)
    u, s, _ = np.linalg.svd(coef[1:], full_matrices=False)
    rank = int(np.sum(s > s[0] * 1e-9))
    if rank != 44:
        raise SystemExit(f"FATAL: the feature span has rank {rank}, not 44")
    _MAP.append((coef, u[:, :44] * s[:44]))
    return _MAP[0]


def monomial_block_sums(x: F64) -> F64:
    """Per-300-s block sums of the 55 non-constant monomials of each sub-path, ``(nb, 55)``."""
    a, b, c = x[0::3], x[1::3], x[2::3]
    pa = [np.ones_like(a), a, a * a]
    pb = [np.ones_like(b), b, b * b]
    pc = [np.ones_like(c), c, c * c]
    for p in (pa, pb, pc):
        p += [p[2] * p[1], p[2] * p[2], p[2] * p[2] * p[1]]
    cols = [pa[i] * pb[j] * pc[k] for (i, j, k) in base._monomials()[1:]]
    return np.stack([v.reshape(-1, base.SUBPATHS_PER_BLOCK).sum(axis=1) for v in cols], axis=1)


def z_blocks(x: F64) -> F64:
    """Per-block 44-dim span coordinates (sum over a window's blocks, then divide by 300)."""
    _, p = feature_map()
    return monomial_block_sums(x) @ p


_Z: dict[str, Any] = {}


def _hooked_block_sums(x: F64) -> F64:
    nb = x.size // base.STRIDE_SECONDS
    _Z["z"][_Z["pos"] : _Z["pos"] + nb] = z_blocks(x)
    _Z["pos"] += nb
    return _ORIGINAL_BLOCK_SUMS(x)


_ORIGINAL_BLOCK_SUMS = base.block_sums


def generate_with_z(
    rng: np.random.Generator,
    structure: base.Structure | None,
    spans: list[tuple[int, int]] | None,
    probes: list[int] | None,
) -> tuple[F64, F64, dict[int, F64], dict[int, F64]]:
    """Run the frozen generator unchanged, collecting the z blocks from the same seconds."""
    _Z["z"] = np.empty((base.N_BLOCKS, 44))
    _Z["pos"] = 0
    base.block_sums = _hooked_block_sums  # type: ignore[assignment]
    try:
        blocks, saved, probe_x = base.generate_archive(rng, structure, spans, probes)
    finally:
        base.block_sums = _ORIGINAL_BLOCK_SUMS  # type: ignore[assignment]
    if _Z["pos"] != base.N_BLOCKS:
        raise SystemExit(f"FATAL: the hook saw {_Z['pos']} blocks, not {base.N_BLOCKS}")
    return blocks, _Z.pop("z"), saved, probe_x


def window_z(zb: F64, idx: I64) -> F64:
    """Span coordinates of windows ``idx`` (circular): the sum of their three blocks, / 300."""
    n = base.N_BLOCKS
    return (zb[idx] + zb[(idx + 1) % n] + zb[(idx + 2) % n]) / base.SUBPATHS_PER_WINDOW


# ------------------------------------------------------------------------------ the kNN score


def whitener(z_corpus: F64) -> tuple[F64, F64, F64]:
    """Return the corpus mean, the whitening map V·S⁻¹ and the whitened corpus.

    S are the singular values of the centred corpus, exactly as production's variance norm.
    """
    mu = z_corpus.mean(axis=0)
    centred = z_corpus - mu
    _, s, vt = np.linalg.svd(centred, full_matrices=False)
    w = vt.T / s
    return mu, w, centred @ w


def knn_scores(y: F64, corpus: F64, k: int = K_NEIGHBORS) -> F64:
    """kNN-Mean of the k smallest squared whitened distances (the production score)."""
    cn = np.einsum("ij,ij->i", corpus, corpus)
    c2 = -2.0 * corpus
    out = np.empty(y.shape[0])
    for s in range(0, y.shape[0], BATCH):
        q = y[s : s + BATCH]
        d = q @ c2.T
        d += cn[None, :]
        part = np.partition(d, k - 1, axis=1)[:, :k] + np.einsum("ij,ij->i", q, q)[:, None]
        out[s : s + BATCH] = np.maximum(part, 0.0).mean(axis=1)
    return out


def score_windows(zb: F64, idx: I64, mu: F64, w: F64, corpus: F64) -> F64:
    """Production kNN scores of windows ``idx``, streamed in chunks."""
    out = np.empty(idx.size)
    for s in range(0, idx.size, WINDOW_CHUNK):
        part = idx[s : s + WINDOW_CHUNK]
        out[s : s + part.size] = knn_scores((window_z(zb, part) - mu) @ w, corpus)
    return out


# ------------------------------------------------------------------------------ aggregation


def archive_stats(scores: F64, geo: base.Geometry) -> tuple[F64, F64]:
    """T ``(variant, choice)`` and p ``(variant, choice, null)`` of the event aggregate."""
    g = base.normal_scores(scores)
    variants = {"raw": g, "dsh": sea.deseason_harmonic(g[None, :])[0]}
    t_out = np.empty((len(VARIANTS), len(base.CHOICES)))
    p_out = np.empty((len(VARIANTS), len(base.CHOICES), len(NULLS)))
    zero = np.zeros(1, dtype=np.int64)
    for vi, name in enumerate(VARIANTS):
        obs = base.set_statistics(variants[name], geo, zero)
        null = base.set_statistics(variants[name], geo, base.NULL_SHIFTS["day"])
        for c in range(len(base.CHOICES)):
            t = float(obs[c][0])
            t_out[vi, c] = t
            p_out[vi, c, 0] = base._pvalue(t, null[c], 1)
            p_out[vi, c, 1] = float(ndtr(-t))
    return t_out, p_out


def _feature_check(zb: F64, probe_x: dict[int, F64]) -> float:
    """Worst gap between z (from the hooked blocks) and the §5.1 feature, on probe windows."""
    coef, _ = feature_map()
    _, _, vt = np.linalg.svd(coef[1:], full_matrices=False)
    worst = 0.0
    for wi, x in probe_x.items():
        f_sig = subpath_expected_signature(x, tau=base.TAU, depth=base.DEPTH)
        f_z = coef[0] + window_z(zb, np.array([wi]))[0] @ vt[:44]
        worst = max(worst, float(np.abs(f_sig - f_z).max() / np.abs(f_sig).max()))
    return worst


# ------------------------------------------------------------------------------ replicates

_GEO: base.Geometry | None = None
_SPANS: list[tuple[int, int]] = []
_SEGMENTS: dict[str, list[tuple[int, int, float]]] = {}
_N_CORPUS: list[int] = [N_CORPUS]


def _probes(rng: np.random.Generator) -> list[int]:
    per_chunk = base.CHUNK_DAYS * base.BLOCKS_PER_DAY
    picks = rng.choice(base.ARCHIVE_DAYS // base.CHUNK_DAYS, 6)
    return [int(c * per_chunk + 7) for c in picks]


def _corpus(zb: F64, key: list[int]) -> tuple[F64, F64, F64]:
    rng = np.random.default_rng(np.random.SeedSequence(key))
    idx = np.sort(rng.choice(base.N_BLOCKS, _N_CORPUS[0], replace=False))
    return whitener(window_z(zb, idx))


def _power_rep(job: tuple[int, bool]) -> tuple[int, F64, F64, float]:
    rep, check = job
    geo = _GEO
    assert geo is not None
    rng = np.random.default_rng(np.random.SeedSequence([base.SEED_ARCHIVE, 2, rep, 0]))
    probes = _probes(np.random.default_rng([SEED_KNN, 7, rep])) if check else None
    blocks, zb, saved, probe_x = generate_with_z(rng, None, _SPANS, probes)
    worst = _feature_check(zb, probe_x) if check else math.nan
    mu, w, corpus = _corpus(zb, [SEED_KNN, 2, rep])
    everything = np.arange(base.N_BLOCKS, dtype=np.int64)
    scores0 = score_windows(zb, everything, mu, w, corpus)
    cells = power_cells()
    t_all = np.empty((1 + len(cells), len(VARIANTS), len(base.CHOICES)))
    p_all = np.empty((1 + len(cells), len(VARIANTS), len(base.CHOICES), len(NULLS)))
    t_all[0], p_all[0] = archive_stats(scores0, geo)
    dummy = np.empty_like(blocks)
    for j, (ci, cell) in enumerate(cells, start=1):
        erng = np.random.default_rng(np.random.SeedSequence([base.SEED_ARCHIVE, 2, rep, 1, ci]))
        kept = base.apply_effect(dummy, cell, _SEGMENTS[cell.label], _SPANS, saved, erng, keep=True)
        zc = zb.copy()
        for i, (s0, s1) in enumerate(_SPANS):
            zc[s0 // base.STRIDE_SECONDS : s1 // base.STRIDE_SECONDS] = z_blocks(kept[i])
        # Re-score only the windows touching this cell's own effect seconds.
        touched = [
            np.arange(s // base.STRIDE_SECONDS - 2, -(-t // base.STRIDE_SECONDS), dtype=np.int64)
            for s, t, _ in _SEGMENTS[cell.label]
        ]
        aff = np.unique(np.concatenate(touched) % base.N_BLOCKS)
        scores = scores0.copy()
        scores[aff] = score_windows(zc, aff, mu, w, corpus)
        t_all[j], p_all[j] = archive_stats(scores, geo)
    return rep, t_all, p_all, worst


def _type1_rep(job: tuple[int, int, bool]) -> tuple[int, F64, F64, float]:
    mi, rep, check = job
    geo = _GEO
    assert geo is not None
    m = sea.MODELS_S[mi]
    rng = np.random.default_rng(np.random.SeedSequence([base.SEED_ARCHIVE, 3, mi, rep, 0]))
    srng = np.random.default_rng(np.random.SeedSequence([base.SEED_ARCHIVE, 3, mi, rep, 1]))
    built = base.build_structure(m.model, srng)
    extra = sea.extra_multiplier(m)
    structure = built if extra is None else replace(built, var_day=built.var_day * extra)
    probes = _probes(np.random.default_rng([SEED_KNN, 8, mi, rep])) if check else None
    _, zb, _, probe_x = generate_with_z(rng, structure, None, probes)
    worst = _feature_check(zb, probe_x) if check else math.nan
    mu, w, corpus = _corpus(zb, [SEED_KNN, 3, mi, rep])
    scores = score_windows(zb, np.arange(base.N_BLOCKS, dtype=np.int64), mu, w, corpus)
    t, p = archive_stats(scores, geo)
    return rep, t, p, worst


def reproduction_check() -> float:
    """Return the gap between the hooked and the plain frozen generator's H2 block sums."""
    rng_a = np.random.default_rng(np.random.SeedSequence([base.SEED_ARCHIVE, 2, 0, 0]))
    rng_b = np.random.default_rng(np.random.SeedSequence([base.SEED_ARCHIVE, 2, 0, 0]))
    hooked, _, _, _ = generate_with_z(rng_a, None, None, None)
    plain, _, _ = base.generate_archive(rng_b, None, None, None)
    return float(np.abs(hooked - plain).max())


def scorer_check(n_corpus: int = 3000, n_query: int = 40) -> tuple[float, int]:
    """z-route kNN scores against the production scorer on real §5.1 features of null windows."""
    from gcpsig.anomaly.score import KNNAnomalyScorer
    from gcpsig.anomaly.variance_norm import fit_variance_norm

    rng = np.random.default_rng([SEED_KNN, 99])
    xs = rng.standard_normal((n_corpus + n_query, base.WINDOW_SECONDS))
    feats = np.vstack([subpath_expected_signature(x, tau=base.TAU, depth=base.DEPTH) for x in xs])
    state = fit_variance_norm(feats[:n_corpus])
    prod = KNNAnomalyScorer(state, k=K_NEIGHBORS).score_batch(feats[n_corpus:])
    _, p = feature_map()
    z = np.vstack([monomial_block_sums(x).sum(axis=0) @ p for x in xs]) / base.SUBPATHS_PER_WINDOW
    mu, w, corpus = whitener(z[:n_corpus])
    mine = knn_scores((z[n_corpus:] - mu) @ w, corpus)
    return float(np.max(np.abs(mine - prod) / prod)), state.numerical_rank


# ------------------------------------------------------------------------------ driver


def cmd_run(args: argparse.Namespace) -> int:
    """Run one array task."""
    global _GEO, _SPANS, _SEGMENTS
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    task = int(args.task)
    t0 = time.time()
    if args.n_corpus:
        _N_CORPUS[0] = int(args.n_corpus)
    _GEO = base.build_geometry(base.load_calendar(Path(args.calendar), check=not args.smoke))
    feature_map()
    meta: dict[str, Any] = {"task": task, "workers": args.workers, "n_corpus": _N_CORPUS[0]}
    gap = reproduction_check()
    meta["reproduction_h2_gap"] = gap
    if gap != 0.0:
        raise SystemExit(f"FATAL: the hooked generator differs from the frozen one by {gap}")
    ctx = mp.get_context("fork")
    res: dict[int, tuple[F64, F64]] = {}
    worst = math.nan
    if task < POWER_TASKS:
        _SPANS = base.effect_spans(_GEO)
        _SEGMENTS = {c.label: base.effect_segments(c, _GEO) for c in base.cells_b()}
        per = int(args.reps) if args.reps else R_POWER // POWER_TASKS
        jobs: list[Any] = [(r, i == 0) for i, r in enumerate(range(task * per, (task + 1) * per))]
        fn: Any = _power_rep
        meta["part"] = "power"
    else:
        k = task - POWER_TASKS
        mi = TYPE1_MODELS[k // TYPE1_TASKS_PER_MODEL]
        per = int(args.reps) if args.reps else R_TYPE1 // TYPE1_TASKS_PER_MODEL
        first = (k % TYPE1_TASKS_PER_MODEL) * per
        jobs = [(mi, r, i == 0) for i, r in enumerate(range(first, first + per))]
        fn = _type1_rep
        meta.update(part="type1", model=sea.MODELS_S[mi].label)
    with ctx.Pool(args.workers) as pool:
        for n, (rep, t, p, wv) in enumerate(pool.imap_unordered(fn, jobs), start=1):
            res[rep] = (t, p)
            if not math.isnan(wv):
                worst = wv
            print(f"  rep {rep} ({n}/{len(jobs)}) [{time.time() - t0:.0f}s]", flush=True)
    meta["feature_check_worst"] = worst
    if not worst <= 1e-9:
        (out / f"task_{task:02d}.json").write_text(json.dumps(meta, indent=1))
        raise SystemExit(f"FATAL: the z-route feature check failed or did not run: {worst}")
    order = sorted(res)
    np.savez_compressed(
        out / f"task_{task:02d}.npz",
        reps=np.asarray(order),
        t=np.stack([res[r][0] for r in order]),
        p=np.stack([res[r][1] for r in order]),
    )
    meta["seconds"] = round(time.time() - t0, 1)
    (out / f"task_{task:02d}.json").write_text(json.dumps(meta, indent=1))
    print(f"task {task} done in {meta['seconds']}s", flush=True)
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    """Run the startup equivalence checks standalone (the PBS guard; locally)."""
    rel, rank = scorer_check()
    gap = reproduction_check()
    print(
        f"scorer: max relative gap to KNNAnomalyScorer {rel:.2e} (production rank {rank}); "
        f"generator reproduction gap {gap}"
    )
    return 0 if (rel < 1e-8 and rank == 44 and gap == 0.0) else 1


def cmd_evaluate(args: argparse.Namespace) -> int:
    """Power and Type-I tables."""
    out = Path(args.out)
    res: dict[str, Any] = {"power": {}, "type1": {}}
    ps = [
        np.load(out / f"task_{t:02d}.npz")["p"]
        for t in range(POWER_TASKS)
        if (out / f"task_{t:02d}.npz").exists()
    ]
    if ps:
        p = np.concatenate(ps)  # (rep, cell, variant, choice, null)
        labels = ["null"] + [c.label for _, c in power_cells()]
        res["power"]["replicates"] = int(p.shape[0])
        for ci, label in enumerate(labels):
            res["power"][label] = {
                f"{v}/{c}/{n}@{a}": float(np.mean(p[:, ci, vi, cj, ni] <= a))
                for vi, v in enumerate(VARIANTS)
                for cj, c in enumerate(base.CHOICES)
                for ni, n in enumerate(NULLS)
                for a in base.ALPHAS
            }
    for k, mi in enumerate(TYPE1_MODELS):
        tasks = range(
            POWER_TASKS + k * TYPE1_TASKS_PER_MODEL, POWER_TASKS + (k + 1) * TYPE1_TASKS_PER_MODEL
        )
        parts = [
            np.load(out / f"task_{t:02d}.npz")["p"]
            for t in tasks
            if (out / f"task_{t:02d}.npz").exists()
        ]
        if parts:
            p = np.concatenate(parts)  # (rep, variant, choice, null)
            res["type1"][sea.MODELS_S[mi].label] = {"replicates": int(p.shape[0])} | {
                f"{v}/{c}/{n}@{a}": float(np.mean(p[:, vi, cj, ni] <= a))
                for vi, v in enumerate(VARIANTS)
                for cj, c in enumerate(base.CHOICES)
                for ni, n in enumerate(NULLS)
                for a in base.ALPHAS
            }
    res["tasks"] = {f.stem: json.loads(f.read_text()) for f in sorted(out.glob("task_*.json"))}
    (out / "evaluation.json").write_text(json.dumps(res, indent=1))
    if res["power"]:
        print(f"power at 0.01, day null ({res['power']['replicates']} replicates): raw | dsh")
        for label, row in res["power"].items():
            if label == "replicates":
                continue
            choice = "central" if "concentrated" in label else "full"
            print(
                f"  {label:<30} {choice:<8} {row[f'raw/{choice}/day@0.01']:.3f} | "
                f"{row[f'dsh/{choice}/day@0.01']:.3f}"
            )
    for label, row in res["type1"].items():
        print(
            f"type-I {label} ({row['replicates']}): full raw {row['raw/full/day@0.01']:.3f} "
            f"dsh {row['dsh/full/day@0.01']:.3f} naive {row['raw/full/naive@0.01']:.3f} | "
            f"at 0.05 raw {row['raw/full/day@0.05']:.3f} dsh {row['dsh/full/day@0.05']:.3f}"
        )
    print(f"wrote {out / 'evaluation.json'}")
    return 0


def main() -> int:
    """Dispatch."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    ru = sub.add_parser("run")
    ru.add_argument("--task", type=int, required=True)
    ru.add_argument("--calendar", required=True)
    ru.add_argument("--out", required=True)
    ru.add_argument("--workers", type=int, default=12)
    ru.add_argument("--reps", type=int, default=0, help="smoke runs only")
    ru.add_argument("--n-corpus", type=int, default=0, help="smoke runs only")
    ru.add_argument("--smoke", action="store_true", help="skip the calendar pin (smoke only)")
    sub.add_parser("check")
    ev = sub.add_parser("evaluate")
    ev.add_argument("--out", required=True)
    args = parser.parse_args()
    return {"run": cmd_run, "check": cmd_check, "evaluate": cmd_evaluate}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
