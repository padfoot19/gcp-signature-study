"""Is the route-(c) construction a better Phase-5 primary than M_b? Measured: no.

The 2026-06-24 retirement of the per-egg whole-window signature Gram and the
2026-07-11 route-(c) amendment look like one defect twice — a whole-window
signature that wastes within-window replication. This script asks whether the
Phase-5 pairwise matrix should therefore be rebuilt at the τ_s scale, with
``k_sig⟨S_i, S_j⟩`` computed on 3-second sub-paths instead of the whole window.

"The signature of egg *i* over τ_s = 3 s" is ambiguous — there are m = T/τ_s
sub-paths per window — so both readings are built, alongside the centred variant
that completes the 2×2:

===============  ==========================  ===========================
                 average FEATURES            average SECOND MOMENTS
===============  ==========================  ===========================
uncentred        ``Gbar_*`` — reading (a),   ``Gavg_*`` / ``Gsub_*`` —
                 the strict route-(c)        reading (b)
                 analogue
centred          (degenerate — nothing       ``R_*`` (the synthesis)
                 survives averaging)
===============  ==========================  ===========================

measured against the incumbents: ``M_b`` (§6.7 primary), ``D2`` (the Outcome-8
nonlinear locus), a lag-1 cross-correlation matrix as the targeted comparator in
M_b's blind spot, and the two retired objects ``C1_whole`` / ``K_whole_cos``.

Findings are recorded in ``docs/phase5_diagnostics.md`` 2026-08-19. In one line:
per-window detection SNR is ``ρ·N·√(n_rep/2)`` in the within-window replicates
*n_rep* a construction retains, M_b retains all T of them, the τ_s-scale family
retains T/τ_s, and ``R_L1(τ_s = 2)`` is *identically* M_b on alternate seconds —
so M_b is the τ_s → 1 boundary of the proposed family, not an alternative to it.

Usage::

    uv run python scripts/study1_phase5_instrument_comparison.py identity
    uv run python scripts/study1_phase5_instrument_comparison.py pool \
        --spec main --n-null 1500 --n-cond 600 --out pool_main.npz
    uv run python scripts/study1_phase5_instrument_comparison.py ladder pool_main.npz
    uv run python scripts/study1_phase5_instrument_comparison.py power pool_main.npz
    uv run python scripts/study1_phase5_instrument_comparison.py tau-sweep --n 800

References
----------
- ``docs/phase5_diagnostics.md`` 2026-08-19 (this measurement), 2026-06-14
  (the def-2 magnitude-domination gate), 2026-06-25 (the M_b correction).
- ``docs/amendments.md`` 2026-06-24 (C⁽¹⁾ retired, M_b primary), 2026-07-11
  (route (c)).
- ``docs/pre_registration.md`` §6.7 (the primary and its three summaries).
"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import iisignature
import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.synthetic import (
    TRIAL_THEORETICAL_MEAN,
    TRIAL_THEORETICAL_VARIANCE,
    BinomialNullGenerator,
    InterEggCorrelationGenerator,
    SharedVolatilityGenerator,
    SignBalancedInterEggGenerator,
    VarianceInflationGenerator,
)
from gcpsig.network.statistics import (
    correlation_matrix,
    cosine_normalise,
    offdiagonal_mean,
    participation_ratio,
    spectral_radius,
)
from gcpsig.paths.signature import _level_offsets, truncated_signature_dim
from gcpsig.paths.transforms import cumulative_sum, lead_lag, time_augment, z_score

DEPTH = 5
N_CHANNELS = 4
DEFAULT_TAU = 3
DIM = truncated_signature_dim(N_CHANNELS, DEPTH)
_OFFSETS = _level_offsets(N_CHANNELS, DEPTH)
LVL1_END = _OFFSETS[0][1]
LVL2_END = _OFFSETS[1][1]
_STD = float(np.sqrt(TRIAL_THEORETICAL_VARIANCE))

Array = npt.NDArray[np.float64]


# ---------------------------------------------------------------------------
# Generators for the regime M_b is blind to (exploratory; not §6.8 roster)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LaggedInterEggGenerator:
    """Half the eggs read the shared factor one second late.

    Contemporaneous correlation ρ *within* each lag group and 0 across them, so
    M_b sees half the structure and a τ_s-scale object could see all of it.
    """

    rho: float

    def generate(
        self, n_seconds: int, n_eggs: int, *, seed: int = RNG_SEED
    ) -> npt.NDArray[np.float32]:
        """Draw ``(n_seconds, n_eggs)`` lag-split trial sums."""
        rng = np.random.default_rng(seed)
        g = rng.standard_normal(n_seconds + 1)
        eps = rng.standard_normal((n_seconds, n_eggs))
        r, s = float(np.sqrt(self.rho)), float(np.sqrt(1.0 - self.rho))
        z = np.empty((n_seconds, n_eggs))
        for i in range(n_eggs):
            phi = i % 2
            z[:, i] = r * g[1 - phi : n_seconds + 1 - phi] + s * eps[:, i]
        return (TRIAL_THEORETICAL_MEAN + _STD * z).astype(np.float32, copy=False)


@dataclass(frozen=True)
class PureLagInterEggGenerator:
    """Pairwise lag-1 coupling with M_b **exactly** null in expectation.

    Eggs are paired ``(2k, 2k+1)``; each pair shares its own white factor
    ``u_k``, which the odd member reads one second late. Every contemporaneous
    cross-correlation is exactly 0, so the whole coupling sits at lag 1 — inside
    a 3-second sub-path. The structure is localised to N/2 pairs, which is the
    honest price of making the contemporaneous block exactly zero.
    """

    rho: float

    def generate(
        self, n_seconds: int, n_eggs: int, *, seed: int = RNG_SEED
    ) -> npt.NDArray[np.float32]:
        """Draw ``(n_seconds, n_eggs)`` pairwise-lag-1 trial sums."""
        rng = np.random.default_rng(seed)
        eps = rng.standard_normal((n_seconds, n_eggs))
        r, s = float(np.sqrt(self.rho)), float(np.sqrt(1.0 - self.rho))
        u = rng.standard_normal((n_seconds + 1, (n_eggs + 1) // 2))
        z = np.empty((n_seconds, n_eggs))
        for i in range(n_eggs):
            k, phi = i // 2, i % 2
            z[:, i] = r * u[1 - phi : n_seconds + 1 - phi, k] + s * eps[:, i]
        return (TRIAL_THEORETICAL_MEAN + _STD * z).astype(np.float32, copy=False)


# ---------------------------------------------------------------------------
# The candidate matrices
# ---------------------------------------------------------------------------


def build_subpaths(z: Array, tau: int = DEFAULT_TAU) -> Array:
    """``(T, N)`` per-second z -> ``(N, m, 2*tau-1, 4)`` lead-lag sub-paths.

    Vectorised, applied per egg rather than to the network average.

    **This is the PRE-AMENDMENT construction, deliberately frozen.** The cumulative sum
    starts at the segment's first value (``np.cumsum(seg, axis=2)``, no origin prepend), so
    a sub-path carries ``tau - 1`` increments and ``2*tau - 1`` rows, with tau running
    ``0 -> (tau-1)/tau``. ``gcpsig.paths.transforms.lift_to_path`` prepends the origin and
    yields ``tau`` increments and ``2*tau + 1`` rows (amendment 2026-08-19, extended to all
    four implementations 2026-08-24).

    It is not updated because this script IS the harness behind
    ``docs/phase5_diagnostics.md`` 2026-08-19 ("Is the route-(c) construction a better
    Phase-5 primary than M_b? Measured: no, at every locus"), run the same day the amendment
    landed. Changing the construction would silently invalidate a dated measurement rather
    than re-derive it.

    **What that costs, stated rather than buried:** the 2026-08-19 conclusion was measured on
    a route-(c) instrument missing one increment per sub-window — a third of the data at
    tau = 3. Whether route-(c) under the *amended* lift would still lose to M_b is
    **unmeasured**. Re-running is the only way to know; until then the conclusion is
    "pre-amendment route-(c) is not better", not "route-(c) is not better".

    Until 2026-08-25 this docstring claimed, in the present tense, to be "byte-identical to
    subpath_expected_signature's per-sub-window pipeline". That was false after 2026-08-19,
    and it is one of the §5.1 lift implementations that
    ``docs/commitment_registry.yaml``'s ``s1-path-lift-single-implementation`` entry cannot
    see, because it inlines the arithmetic and references none of the tracked symbols.

    **This file contains TWO frozen pre-amendment lifts, not one.** The second is the
    whole-window per-egg lift in ``candidate_matrices`` — ``lead_lag(time_augment(cumsum,
    ...))`` with no origin prepend, ``2T − 1`` rows — which builds ``C1_whole`` and
    ``K_whole_cos``. It is frozen on the same grounds and for the same reason: it produced
    the ``C1_whole`` row recorded in ``docs/phase5_diagnostics.md``. The original disclosure
    named only ``build_subpaths`` and said "the fifth implementation", a singular count that
    omitted it (`/code-review max` 2026-08-25). The file's standard is to say so; it now
    does.
    """
    n_seconds, n_eggs = z.shape
    m = n_seconds // tau
    seg = z[: m * tau].T.reshape(n_eggs, m, tau)
    cs = np.cumsum(seg, axis=2)
    x = np.empty((n_eggs, m, tau, 2))
    x[..., 0] = np.arange(tau, dtype=np.float64) / float(tau)
    x[..., 1] = cs
    out = np.empty((n_eggs, m, 2 * tau - 1, 4))
    out[:, :, 0::2, :2] = x
    out[:, :, 0::2, 2:] = x
    out[:, :, 1::2, :2] = x[:, :, 1:]
    out[:, :, 1::2, 2:] = x[:, :, :-1]
    return out


def _cos_gram(features: Array) -> Array:
    return cosine_normalise(features @ features.T)


def _per_subpath_grams(block: Array) -> Array:
    """``(N, m, d)`` -> ``(m, N, N)`` per-sub-path Gram matrices."""
    b = np.ascontiguousarray(block.transpose(1, 0, 2))
    return np.asarray(b @ b.transpose(0, 2, 1))


def _centred_corr(block: Array) -> Array:
    """Centred sub-path signature correlation on a ``(N, m, d)`` feature block."""
    centred = block - block.mean(axis=1, keepdims=True)
    return _cos_gram(centred.reshape(block.shape[0], -1))


def _family(block: Array) -> tuple[Array, Array, Array, Array]:
    """``(Gbar, Gavg, Gsub, R)`` for one ``(N, m, d)`` feature block."""
    gbar = _cos_gram(block.mean(axis=1))
    grams = _per_subpath_grams(block)
    gavg = cosine_normalise(grams.mean(axis=0))
    diag = np.einsum("kii->ki", grams)
    inv = 1.0 / np.sqrt(diag)
    gsub = (grams * inv[:, :, None] * inv[:, None, :]).mean(axis=0)
    return gbar, gavg, gsub, _centred_corr(block)


def candidate_matrices(
    trial_sums: npt.NDArray[np.floating], *, tau: int = DEFAULT_TAU
) -> dict[str, Array]:
    """Build every candidate Phase-5 pairwise matrix for one window."""
    z = z_score(trial_sums)
    n_eggs = z.shape[1]
    out: dict[str, Array] = {}

    cumsum = cumulative_sum(z)
    paths = np.stack(
        [lead_lag(time_augment(cumsum[:, i], T=float(z.shape[0]))) for i in range(n_eggs)]
    )
    out["C1_whole"] = _cos_gram(paths[:, -1, :] - paths[:, 0, :])
    out["K_whole_cos"] = _cos_gram(np.asarray(iisignature.sig(paths, DEPTH), dtype=np.float64))
    del paths, cumsum

    subpaths = build_subpaths(z, tau=tau)
    m = subpaths.shape[1]
    sigs = np.asarray(
        iisignature.sig(subpaths.reshape(-1, subpaths.shape[2], N_CHANNELS), DEPTH),
        dtype=np.float64,
    ).reshape(n_eggs, m, DIM)
    del subpaths

    for tag, block in (("L1", sigs[:, :, :LVL1_END]), ("L2", sigs[:, :, :LVL2_END]), ("L5", sigs)):
        gbar, gavg, gsub, r = _family(np.ascontiguousarray(block))
        out[f"Gbar_{tag}"], out[f"Gavg_{tag}"] = gbar, gavg
        out[f"Gsub_{tag}"], out[f"R_{tag}"] = gsub, r

    # Coordinate-standardised R. Only the *centred* form is well posed after
    # standardisation: dropping the constant tau coordinates leaves an exactly
    # zero vector on the ~0.3% of 3-second sub-paths that are constant (integer
    # trial sums give z = 0 when X = 100), so a per-sub-path cosine would be
    # undefined there. R pools across sub-paths and is unaffected.
    sd = sigs.std(axis=1, keepdims=True)
    keep = (sd > 1e-12).all(axis=0).ravel()
    out["R_L5_std"] = _centred_corr(np.ascontiguousarray(sigs[:, :, keep] / sd[:, :, keep]))
    del sigs, sd

    out["M_b"] = correlation_matrix(z.T)

    squared = z * z
    u = squared - squared.mean(axis=0, keepdims=True)
    out["D2"] = cosine_normalise(u.T @ u)

    zc = (z - z.mean(0)) / z.std(0)
    lag1 = (zc[:-1].T @ zc[1:]) / (zc.shape[0] - 1)
    out["M_b_lag1"] = 0.5 * (lag1 + lag1.T)
    return out


OBJECTS: tuple[str, ...] = (
    "C1_whole",
    "K_whole_cos",
    "Gbar_L1",
    "Gbar_L2",
    "Gbar_L5",
    "Gavg_L1",
    "Gavg_L2",
    "Gavg_L5",
    "Gsub_L1",
    "Gsub_L2",
    "Gsub_L5",
    "R_L1",
    "R_L2",
    "R_L5",
    "R_L5_std",
    "M_b",
    "D2",
    "M_b_lag1",
)


# ---------------------------------------------------------------------------
# Pools: the expensive part, done once
# ---------------------------------------------------------------------------

T_SECONDS = 900
N_EGGS = 24


def _specs(n_eggs: int) -> dict[str, dict[str, object]]:
    rho_w = rho_window_equivalent(n_eggs, float(T_SECONDS))
    return {
        "main": {
            "null": BinomialNullGenerator(),
            "ii_rho0.02": InterEggCorrelationGenerator(rho=0.02),
            "ii_rho0.05": InterEggCorrelationGenerator(rho=0.05),
            "ii_rho0.10": InterEggCorrelationGenerator(rho=0.10),
            "iii_var2.0": VarianceInflationGenerator(variance_scale=2.0),
            "iv_vol0.5": SharedVolatilityGenerator(sigma_log_sd=0.5),
            "v_signbal0.05": SignBalancedInterEggGenerator(rho=0.05),
        },
        "lag": {
            "null": BinomialNullGenerator(),
            "lag_rho0.05": LaggedInterEggGenerator(rho=0.05),
            "lag_rho0.20": LaggedInterEggGenerator(rho=0.20),
            "purelag_rho0.05": PureLagInterEggGenerator(rho=0.05),
            "purelag_rho0.20": PureLagInterEggGenerator(rho=0.20),
        },
        "anchor": {
            "null": BinomialNullGenerator(),
            "ii_rho_w": InterEggCorrelationGenerator(rho=rho_w),
            "ii_rho3w": InterEggCorrelationGenerator(rho=3.0 * rho_w),
            "ii_rho10w": InterEggCorrelationGenerator(rho=10.0 * rho_w),
        },
    }


_ACTIVE: dict[str, object] = {}
_GEOM: dict[str, int] = {}


#: The tau grid the sweep measures. ONE definition: `run_tau_sweep` reads it for the
#: printed labels and `_tau_window` iterates it to build each row, and the printer indexes
#: that row POSITIONALLY (`snr[1 + 3 * i + j]`). Written out twice until 2026-08-25, so
#: adding a tau to one copy — or reordering either — would have attributed every
#: construction's SNR to the wrong tau_s with no error, on the measurement backing the
#: sqrt(T/tau_s) law (`/code-review max`).
TAU_SWEEP_GRID: tuple[int, ...] = (2, 3, 5, 15, 60)


def _init_geom(n_eggs: int, tau: int) -> None:
    """Pool initializer for the tau sweep — see `_init` for the spec-carrying variant."""
    _GEOM.update({"n_eggs": n_eggs, "tau": tau})


def _init(spec: str, n_eggs: int, tau: int) -> None:
    _ACTIVE.clear()
    _ACTIVE.update(_specs(n_eggs)[spec])
    _GEOM.update({"n_eggs": n_eggs, "tau": tau})


def _one_window(args: tuple[str, int]) -> list[float]:
    name, seed = args
    generator = _ACTIVE[name]
    trial_sums = generator.generate(T_SECONDS, _GEOM["n_eggs"], seed=seed)  # type: ignore[attr-defined]
    matrices = candidate_matrices(trial_sums, tau=_GEOM["tau"])
    row: list[float] = []
    for name_ in OBJECTS:
        matrix = matrices[name_]
        row += [offdiagonal_mean(matrix), spectral_radius(matrix), participation_ratio(matrix)]
    return row


def run_pool(
    spec: str, n_null: int, n_cond: int, out: Path, *, n_eggs: int, tau: int, workers: int
) -> None:
    """Write a pool of per-window summary triples for every candidate object."""
    conditions = _specs(n_eggs)[spec]
    base = 20_260_819 + 7_000_000 * (list(_specs(n_eggs)).index(spec) + 1)
    jobs: list[tuple[str, int]] = []
    counts: dict[str, int] = {}
    for index, name in enumerate(conditions):
        reps = n_null if name == "null" else n_cond
        counts[name] = reps
        jobs += [(name, base + 1_000_000 * index + r) for r in range(reps)]
    print(f"[{spec}] {len(jobs)} windows / {len(conditions)} conditions, N={n_eggs}", flush=True)
    with ProcessPoolExecutor(
        max_workers=workers, initializer=_init, initargs=(spec, n_eggs, tau)
    ) as pool:
        rows = list(pool.map(_one_window, jobs, chunksize=8))
    arr = np.asarray(rows, dtype=np.float64)
    store: dict[str, Array] = {}
    start = 0
    for name, reps in counts.items():
        store[name] = arr[start : start + reps]
        start += reps
    np.savez_compressed(out, objects=np.array(OBJECTS), T=T_SECONDS, N=n_eggs, tau=tau, **store)
    print(f"[{spec}] wrote {out}", flush=True)


# ---------------------------------------------------------------------------
# Readouts
# ---------------------------------------------------------------------------


def _load(path: Path) -> tuple[list[str], dict[str, Array], dict[str, int]]:
    data = np.load(path, allow_pickle=True)
    meta = {k: int(data[k]) for k in ("T", "N", "tau") if k in data.files}
    reserved = {"objects", "T", "N", "tau", "rho_w"}
    return (
        [str(x) for x in data["objects"]],
        {k: data[k] for k in data.files if k not in reserved},
        meta,
    )


def _cols(objects: list[str], name: str) -> list[int]:
    i = objects.index(name)
    return [3 * i, 3 * i + 1, 3 * i + 2]


def _mahalanobis(null: Array, alt: Array, idx: list[int]) -> float:
    cov = np.cov(null[:, idx].T)
    mu = alt[:, idx].mean(0) - null[:, idx].mean(0)
    return float(np.sqrt(max(mu @ np.linalg.pinv(cov) @ mu, 0.0)))


def run_ladder(path: Path) -> None:
    """Per-window standardised separation for every object, relative to M_b."""
    objects, data, meta = _load(path)
    null = data["null"]
    conditions = [c for c in data if c != "null"]
    print(
        f"pool {path.name}  N={meta['N']} T={meta['T']} tau_s={meta.get('tau')}  "
        f"null={len(null)} cond={len(data[conditions[0]])}\n"
    )
    for cond in conditions:
        alt = data[cond]
        print(f"### {cond}")
        print(f"{'object':<13}{'offdiag':>11}{'lam_max':>11}{'PR':>11}{'triple d':>11}{'/M_b':>9}")
        d_mb = _mahalanobis(null, alt, _cols(objects, "M_b"))
        for name in objects:
            idx = _cols(objects, name)
            cells = "".join(
                f"{(alt[:, j].mean() - null[:, j].mean()) / null[:, j].std(ddof=1):>+11.3f}"
                for j in idx
            )
            d = _mahalanobis(null, alt, idx)
            print(f"{name:<13}{cells}{d:>11.3f}{d / d_mb:>9.3f}")
        print(f"   (per-summary SE ~ {np.sqrt(1 / len(alt) + 1 / len(null)):.3f})\n")


def _mmd_batch(z_std: Array, mask: npt.NDArray[np.bool_], n: int, m: int) -> Array:
    """Unbiased linear-kernel MMD² for every row of ``mask`` selecting the X side."""
    rowsq = (z_std * z_std).sum(1)
    s_all, q_all = z_std.sum(0), rowsq.sum()
    sx = mask @ z_std
    qx = mask @ rowsq
    sy, qy = s_all - sx, q_all - qx
    return np.asarray(
        ((sx * sx).sum(1) - qx) / (n * (n - 1))
        + ((sy * sy).sum(1) - qy) / (m * (m - 1))
        - 2.0 * (sx * sy).sum(1) / (n * m)
    )


def run_power(path: Path, *, n_event: int, n_baseline: int, B: int, n_sim: int) -> None:  # noqa: N803
    """Joint-triple permutation power, resampled from the pool.

    Mirrors :func:`gcpsig.network.phase5.run_phase5`'s joint test — the three
    summaries pooled-standardised, unbiased MMD, ``p = (1 + #ge)/(B+1)`` — with
    the linear kernel only. Windows are drawn without replacement within a
    simulation but the pool is reused across simulations, so these compare
    objects on common draws rather than being independent power estimates.
    """
    objects, data, meta = _load(path)
    null = data["null"]
    conditions = [c for c in data if c != "null"]
    rng = np.random.default_rng(20_260_819)
    total = n_event + n_baseline
    observed_mask = np.r_[np.ones(n_event, bool), np.zeros(n_baseline, bool)][None, :]
    print(
        f"joint-triple permutation power  n_event={n_event} n_baseline={n_baseline} "
        f"B={B} sims={n_sim} alpha=0.05  (N={meta['N']}, T={meta['T']})\n"
    )
    print(f"{'object':<13}{'type I':>9}" + "".join(f"{c:>17}" for c in conditions))
    for name in objects:
        idx = _cols(objects, name)
        row = []
        for cond in ["null", *conditions]:
            source = null if cond == "null" else data[cond]
            rejections = 0
            for _ in range(n_sim):
                if source is null:
                    # TYPE-I COLUMN: both groups come from the same pool, so they must be
                    # drawn as ONE sample without replacement and split. Two independent
                    # draws put an expected n_event*n_baseline/len(null) = 30*300/1500 = 6
                    # of the 30 event rows into the baseline group as byte-identical
                    # duplicates. Each such pair straddles the observed split while
                    # permutations are free to co-locate it, so the duplicated rows inflate
                    # the cross term of `_mmd_batch` for the OBSERVED split only: `obs` is
                    # systematically smaller than a typical permuted value, p-values are
                    # inflated, and the measured false-positive rate is biased DOWNWARD —
                    # the direction that makes an instrument look better calibrated than it
                    # is. Found by `/code-review max` 2026-08-25.
                    picks = rng.choice(len(null), n_event + n_baseline, replace=False)
                    event = null[picks[:n_event]][:, idx]
                    baseline = null[picks[n_event:]][:, idx]
                else:
                    # Power columns: `source` and `null` are disjoint arrays, so independent
                    # draws cannot collide and the split-once form would be wrong here.
                    event = source[rng.choice(len(source), n_event, replace=False)][:, idx]
                    baseline = null[rng.choice(len(null), n_baseline, replace=False)][:, idx]
                pooled = np.vstack([event, baseline])
                sd = pooled.std(0, ddof=1)
                sd[sd == 0] = 1.0
                pooled = (pooled - pooled.mean(0)) / sd
                obs = _mmd_batch(pooled, observed_mask, n_event, n_baseline)[0]
                perm_mask = np.zeros((B, total), dtype=bool)
                for b in range(B):
                    perm_mask[b, rng.choice(total, n_event, replace=False)] = True
                if (1 + int((_mmd_batch(pooled, perm_mask, n_event, n_baseline) >= obs).sum())) / (
                    B + 1
                ) < 0.05:
                    rejections += 1
            width = 9 if cond == "null" else 17
            row.append(f"{rejections / n_sim:>{width}.3f}")
        print(f"{name:<13}" + "".join(row))


def run_identity(n_eggs: int = 8) -> None:
    """Verify the algebraic claim: ``R_L1(τ_s)`` *is* M_b on (τ_s−1)-second block sums.

    At τ_s = 2 that is M_b on alternate seconds. This is what makes M_b the
    τ_s → 1 boundary of the proposed family rather than an alternative to it.
    """
    z = z_score(InterEggCorrelationGenerator(rho=0.3).generate(T_SECONDS, n_eggs, seed=11))
    for tau in (2, 3, 5):
        subpaths = build_subpaths(z, tau=tau)
        m = subpaths.shape[1]
        sigs = np.asarray(
            iisignature.sig(subpaths.reshape(-1, subpaths.shape[2], N_CHANNELS), DEPTH),
            dtype=np.float64,
        ).reshape(n_eggs, m, DIM)[:, :, :LVL1_END]
        r = _centred_corr(np.ascontiguousarray(sigs))
        blocks = z[: m * tau].reshape(m, tau, n_eggs)[:, 1:, :].sum(1)
        delta = np.abs(r - correlation_matrix(blocks.T)).max()
        print(
            f"tau_s={tau:>3}  m={m:>4}   max |R_L1 - M_b on (tau-1)-second block sums| = {delta:.2e}"
        )


def run_tau_sweep(n: int, *, n_eggs: int, rho: float, workers: int) -> None:
    """Measure directly whether per-window SNR scales as ``sqrt(T/tau_s)``."""
    taus = TAU_SWEEP_GRID
    jobs = [(0.0, 30_000_000 + i) for i in range(n)] + [(rho, 31_000_000 + i) for i in range(n)]
    # `initializer=` rather than mutating `_GEOM` in the parent and hoping the child sees
    # it. It only did under `fork`: macOS and Windows default to `spawn`, and Python 3.14
    # changed Linux's default to `forkserver`, where the child re-imports the module with
    # `_GEOM = {}` and every task raises `KeyError: 'n_eggs'` — a BrokenProcessPool for the
    # whole sweep. `run_pool` in this same file already did it correctly
    # (`/code-review max` 2026-08-25).
    with ProcessPoolExecutor(
        max_workers=workers, initializer=_init_geom, initargs=(n_eggs, DEFAULT_TAU)
    ) as pool:
        rows = np.asarray(list(pool.map(_tau_window, jobs, chunksize=8)))
    null, alt = rows[:n], rows[n:]
    snr = (alt.mean(0) - null.mean(0)) / null.std(0, ddof=1)
    print(f"T={T_SECONDS} N={n_eggs} rho={rho}  n={n}/condition  (SE ~ {np.sqrt(2 / n):.3f})\n")
    print(f"{'construction':<14}{'tau_s':>7}{'m':>7}{'SNR':>9}{'/M_b':>9}{'sqrt(m/T)':>12}")
    print(f"{'M_b':<14}{1:>7}{T_SECONDS:>7}{snr[0]:>9.2f}{1.0:>9.3f}{1.0:>12.3f}")
    for i, tau in enumerate(taus):
        m = T_SECONDS // tau
        for j, name in enumerate(("Gavg_L1", "R_L1", "Gbar_L1")):
            pred = "" if name == "Gbar_L1" else f"{np.sqrt(m / T_SECONDS):>12.3f}"
            print(
                f"{name:<14}{tau:>7}{m:>7}{snr[1 + 3 * i + j]:>9.2f}"
                f"{snr[1 + 3 * i + j] / snr[0]:>9.3f}{pred}"
            )


def _tau_window(args: tuple[float, int]) -> list[float]:
    rho, seed = args
    n_eggs = _GEOM["n_eggs"]
    generator = BinomialNullGenerator() if rho == 0.0 else InterEggCorrelationGenerator(rho=rho)
    z = z_score(generator.generate(T_SECONDS, n_eggs, seed=seed))
    row = [offdiagonal_mean(correlation_matrix(z.T))]
    for tau in TAU_SWEEP_GRID:
        subpaths = build_subpaths(z, tau=tau)
        m = subpaths.shape[1]
        sigs = np.asarray(
            iisignature.sig(subpaths.reshape(-1, subpaths.shape[2], N_CHANNELS), DEPTH),
            dtype=np.float64,
        ).reshape(n_eggs, m, DIM)[:, :, :LVL1_END]
        gbar, gavg, _, r = _family(np.ascontiguousarray(sigs))
        row += [offdiagonal_mean(gavg), offdiagonal_mean(r), offdiagonal_mean(gbar)]
    return row


def main() -> None:
    """Parse arguments and dispatch to the requested mode."""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)

    p_pool = sub.add_parser("pool", help="generate a pool of per-window summaries")
    p_pool.add_argument("--spec", default="main", choices=("main", "lag", "anchor"))
    p_pool.add_argument("--n-null", type=int, default=1500)
    p_pool.add_argument("--n-cond", type=int, default=600)
    p_pool.add_argument("--out", type=Path, required=True)
    p_pool.add_argument("--n-eggs", type=int, default=N_EGGS)
    p_pool.add_argument("--tau", type=int, default=DEFAULT_TAU)
    p_pool.add_argument("--workers", type=int, default=5)

    p_ladder = sub.add_parser("ladder", help="efficiency ladder from a pool")
    p_ladder.add_argument("pool", type=Path)

    p_power = sub.add_parser("power", help="joint-triple permutation power from a pool")
    p_power.add_argument("pool", type=Path)
    p_power.add_argument("--n-event", type=int, default=30)
    p_power.add_argument("--n-baseline", type=int, default=300)
    p_power.add_argument("-B", type=int, default=999)
    p_power.add_argument("--n-sim", type=int, default=200)

    sub.add_parser("identity", help="verify R_L1(tau) == M_b on block sums")

    p_tau = sub.add_parser("tau-sweep", help="measure the sqrt(T/tau_s) law")
    p_tau.add_argument("--n", type=int, default=800)
    p_tau.add_argument("--n-eggs", type=int, default=N_EGGS)
    p_tau.add_argument("--rho", type=float, default=0.05)
    p_tau.add_argument("--workers", type=int, default=5)

    args = parser.parse_args()
    if args.mode == "pool":
        run_pool(
            args.spec,
            args.n_null,
            args.n_cond,
            args.out,
            n_eggs=args.n_eggs,
            tau=args.tau,
            workers=args.workers,
        )
    elif args.mode == "ladder":
        run_ladder(args.pool)
    elif args.mode == "power":
        run_power(
            args.pool, n_event=args.n_event, n_baseline=args.n_baseline, B=args.B, n_sim=args.n_sim
        )
    elif args.mode == "identity":
        run_identity()
    elif args.mode == "tau-sweep":
        run_tau_sweep(args.n, n_eggs=args.n_eggs, rho=args.rho, workers=args.workers)


if __name__ == "__main__":
    main()
