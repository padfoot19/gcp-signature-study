"""Phase-4 enrichment power at GCP scale — measured through the production scorer.

Why this exists
---------------
§7.4 Outcome 3's "fails Phase 4 enrichment" arm is in dispute (``docs/amendments.md`` 2026-09-18,
third entry): does a rejection that survived Test D become *fragile* when Phase 4 does not
enrich, or merely *uncorroborated*? How much turns on the answer depends on whether Phase 4 can
detect a GCP-scale effect at all, which had never been measured: the §6.8.5 control injects into
the anomaly *score*, not into RNG data, so its curves carry no physical scale. The project lead
asked for the measurement before deciding (2026-09-18).

What it measures
----------------
``score`` (Atlas) — the production Phase-4 scorer (:func:`gcpsig.anomaly.variance_norm.
fit_variance_norm` + :class:`gcpsig.anomaly.score.KNNAnomalyScorer`, k = 50) fitted on a corpus of
``N_CORPUS`` = 157,788 null windows — the production holdout size, 10 % of the 1,577,878 windows
of the 15-year main set (``docs/phase4_diagnostics.md`` 2026-08-28) — then scores ``N_NULL`` fresh
null windows and ``N_EVENT`` event windows per effect cell. Every window is a 900-s network
z-series mapped by the §5.1 feature (:func:`gcpsig.paths.features.subpath_expected_signature`,
τ_s = 3, L = 5), exactly as :func:`gcpsig.anomaly.scan._signature_for_window` does.

The null network z is i.i.d. N(0, 1) per second (Stouffer-normalised). Effect cells, each at a
multiple ``m`` of GCP scale, where 1× is a per-window z of Z₀ = 0.334 — the window-concentrated
anchor ρ_w (§6.8.7); the field reading ξ₀ sits below 1× (per-window z 0.026–0.058, §6.8.3):

- ``netvar`` — generator (ii) in network form: z ~ N(0, 1 + m·a_w), a_w = (N−1)ρ_w = 0.01574 at
  N = 30, so the window's netvar z is 21.21·m·a_w = 0.334·m;
- ``push`` — a consistent-direction shift: z ~ N(m·μ_z, 1), μ_z = Z₀/√900, so the window's mean z
  is 0.334·m;
- ``push_netvar_matched`` — the shift whose netvar equals Z₀: μ = √30 · 0.02291 (mean z 3.76).

``analyse`` (local) — per cell, the score shift in null-SD units and the AUC P(event > null); then
the full §6.6 decision by Monte Carlo at the production geometry (``N_ARCHIVE`` windows, ``M``
events, top ``k`` = 500): event windows get event-model scores, the rest null-model scores, and
the count of events hit is judged against its simulated null at p < 0.01 — with the precision
criterion read both as coded (per-event base rate) and as its rationale states ("an order of
magnitude above chance": the archive-wide event-window rate).

What it does not reproduce, each in the direction of *over*-stating power
--------------------------------------------------------------------------
- Scores are drawn i.i.d. per window. Real overlapping windows (stride 300 s) are correlated, so an
  event's windows are fewer independent chances than drawn here.
- Every window touching an event gets the full effect, though edge windows hold only part of it.
- The null is synthetic Gaussian: the real archive's null tail carries instrument anomalies, which
  make the top-500 harder, not easier, for a subtle event effect to reach.

Usage::

    # On Atlas (PBS: scripts/hpc/calibration/study1_phase4_power.pbs):
    python scripts/study1_phase4_power_gcp_scale.py score --workers 12 --out DIR
    # Locally, on the copied scores:
    uv run python scripts/study1_phase4_power_gcp_scale.py analyse --scores DIR/scores.npz
"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import argparse
import json
import multiprocessing as mp
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.anomaly.scan import HOLDOUT_FRACTION, STRIDE_SECONDS, WINDOW_SECONDS
from gcpsig.anomaly.score import K_NEIGHBORS, KNNAnomalyScorer
from gcpsig.anomaly.variance_norm import fit_variance_norm
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE, subpath_expected_signature

#: Fixed before any production-scale run; distinct from every other seed of 2026-09-18.
SEED: Final[int] = 2026091806
DEPTH: Final[int] = 5
#: Windows in the 15-year main set at 900 s / 300 s stride (docs/phase4_diagnostics.md 2026-08-28).
N_ARCHIVE: Final[int] = 1_577_878
#: The production holdout: 10 % of the archive, as §6.6 fixes it.
N_CORPUS: Final[int] = round(HOLDOUT_FRACTION * N_ARCHIVE)
N_NULL: Final[int] = 20_000
N_EVENT: Final[int] = 1_000
#: The main-set event count §6.8.3 uses until Phase 1 fixes it (nominal M = 450).
M_EVENTS: Final[int] = 450
Z0: Final[float] = 0.334
#: Per-second netvar excess of generator (ii) at ρ_w, N = 30: (N−1)ρ_w = Z0·√(2/900).
A_W: Final[float] = Z0 * float(np.sqrt(2.0 / WINDOW_SECONDS))
#: Per-second network mean shift whose 900-s window mean z is Z0.
MU_Z: Final[float] = Z0 / float(np.sqrt(WINDOW_SECONDS))
#: The netvar-matched push, 0.02291σ per egg at N = 30, in network z.
MU_NETVAR_MATCHED: Final[float] = float(np.sqrt(30.0)) * 0.022909
MULTIPLES: Final[tuple[float, ...]] = (1.0, 3.0, 10.0, 30.0, 100.0)
CHUNK: Final[int] = 50


@dataclass(frozen=True)
class Cell:
    """One effect cell: the network z-series law of an event window."""

    label: str
    family: str  # "null", "netvar" or "push"
    magnitude: float  # variance excess a (netvar) or mean shift μ (push)

    def draw(self, rng: np.random.Generator) -> npt.NDArray[np.float64]:
        """Draw one 900-s network z-series."""
        z = rng.standard_normal(WINDOW_SECONDS)
        if self.family == "netvar":
            return np.sqrt(1.0 + self.magnitude) * z
        if self.family == "push":
            return z + self.magnitude
        return z


def cells() -> tuple[Cell, ...]:
    """Return the effect cells, in a fixed order (their index enters the seed)."""
    out = [Cell(f"netvar_x{m:g}", "netvar", m * A_W) for m in MULTIPLES]
    out += [Cell(f"push_x{m:g}", "push", m * MU_Z) for m in MULTIPLES]
    out.append(Cell("push_netvar_matched", "push", MU_NETVAR_MATCHED))
    return tuple(out)


NULL_CELL: Final[Cell] = Cell("null", "null", 0.0)


def _features(cell: Cell, stage: int, chunk: int, n: int) -> npt.NDArray[np.float64]:
    """Features of ``n`` windows of ``cell``; the seed is (SEED, stage, chunk)."""
    rng = np.random.default_rng(np.random.SeedSequence([SEED, stage, chunk]))
    return np.vstack(
        [
            subpath_expected_signature(cell.draw(rng), tau=SUBPATH_TAU_HEADLINE, depth=DEPTH)
            for _ in range(n)
        ]
    )


def _chunks(total: int) -> list[tuple[int, int]]:
    return [(i, min(CHUNK, total - i * CHUNK)) for i in range((total + CHUNK - 1) // CHUNK)]


_SCORER: KNNAnomalyScorer | None = None


def _score_chunk(job: tuple[int, int, int, int]) -> tuple[int, int, list[float], float]:
    """Score one chunk of queries with the fork-inherited scorer."""
    cell_index, stage, chunk, n = job
    assert _SCORER is not None
    cell = NULL_CELL if cell_index < 0 else cells()[cell_index]
    feats = _features(cell, stage, chunk, n)
    t0 = time.time()
    scores = [float(_SCORER.score(f)) for f in feats]
    return cell_index, chunk, scores, time.time() - t0


def _corpus_chunk(job: tuple[int, int]) -> tuple[int, npt.NDArray[np.float64]]:
    chunk, n = job
    return chunk, _features(NULL_CELL, 1, chunk, n)


def cmd_score(args: argparse.Namespace) -> int:
    """Fit the production scorer on a null corpus, then score null and event windows."""
    global _SCORER
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    n_corpus = int(args.n_corpus)
    t0 = time.time()
    ctx = mp.get_context("fork")
    with ctx.Pool(args.workers) as pool:
        parts = dict(pool.map(_corpus_chunk, _chunks(n_corpus)))
    corpus = np.vstack([parts[i] for i in sorted(parts)])
    t_feat = time.time() - t0
    print(f"corpus features {corpus.shape} in {t_feat:.0f}s", flush=True)
    t0 = time.time()
    state = fit_variance_norm(corpus)
    del corpus, parts
    _SCORER = KNNAnomalyScorer(state, k=K_NEIGHBORS)
    t_fit = time.time() - t0
    print(
        f"variance norm fitted in {t_fit:.0f}s: rank {state.numerical_rank} of "
        f"{state.feature_dim}, n_corpus {state.n_corpus}",
        flush=True,
    )
    jobs = [(-1, 2, c, n) for c, n in _chunks(int(args.n_null))]
    for i, _ in enumerate(cells()):
        jobs += [(i, 10 + i, c, n) for c, n in _chunks(int(args.n_event))]
    results: dict[int, dict[int, list[float]]] = {}
    per_query: list[float] = []
    t0 = time.time()
    with ctx.Pool(args.workers) as pool:
        for k, (ci, chunk, scores, secs) in enumerate(
            pool.imap_unordered(_score_chunk, jobs), start=1
        ):
            results.setdefault(ci, {})[chunk] = scores
            per_query.append(secs / max(len(scores), 1))
            if k % 20 == 0 or k == len(jobs):
                print(f"  {k}/{len(jobs)} chunks [{time.time() - t0:.0f}s]", flush=True)
    arrays = {
        (NULL_CELL.label if ci < 0 else cells()[ci].label): np.asarray(
            [s for c in sorted(chunks) for s in chunks[c]], dtype=np.float64
        )
        for ci, chunks in results.items()
    }
    np.savez_compressed(out / "scores.npz", **arrays)
    meta = {
        "seed": SEED,
        "n_corpus": state.n_corpus,
        "numerical_rank": state.numerical_rank,
        "feature_dim": state.feature_dim,
        "k_neighbors": K_NEIGHBORS,
        "n_null": int(args.n_null),
        "n_event": int(args.n_event),
        "cells": {c.label: {"family": c.family, "magnitude": c.magnitude} for c in cells()},
        "seconds_features_corpus": round(t_feat, 1),
        "seconds_fit": round(t_fit, 1),
        "seconds_per_query_median": float(np.median(per_query)),
        "workers": args.workers,
    }
    (out / "meta.json").write_text(json.dumps(meta, indent=1))
    print(f"wrote {out / 'scores.npz'}", flush=True)
    return 0


# ------------------------------------------------------------------------------ analyse


def _auc(event: npt.NDArray[np.float64], null: npt.NDArray[np.float64]) -> float:
    """P(event score > null score) + ½P(tie), by ranks (Mann–Whitney U / (n₁n₀))."""
    from scipy.stats import rankdata

    ranks = rankdata(np.concatenate([event, null]))
    u = ranks[: len(event)].sum() - len(event) * (len(event) + 1) / 2
    return float(u / (len(event) * len(null)))


class NullModel:
    """Empirical body below the 99th percentile; a generalised-Pareto tail above it."""

    def __init__(self, null: npt.NDArray[np.float64], tail: str) -> None:
        from scipy.stats import genpareto, norm

        self.sorted = np.sort(null)
        self.u = float(np.quantile(null, 0.99))
        exceed = self.sorted[self.sorted > self.u] - self.u
        self.tail = tail
        if tail == "gpd":
            c, _, scale = genpareto.fit(exceed, floc=0.0)
            self.dist = genpareto(c, loc=self.u, scale=scale)
            self.params = {"shape": float(c), "scale": float(scale)}
        else:  # a Gaussian tail matched at the threshold — the light-tailed reference
            mu, sd = float(np.mean(null)), float(np.std(null))
            self.dist = norm(mu, sd)
            self.params = {"mu": mu, "sd": sd}
        self.body = self.sorted[self.sorted <= self.u]

    def draw(self, rng: np.random.Generator, n: int) -> npt.NDArray[np.float64]:
        """Draw ``n`` null scores: 99 % from the empirical body, 1 % from the fitted tail."""
        out = rng.choice(self.body, size=n, replace=True)
        in_tail = rng.random(n) < 0.01
        k = int(in_tail.sum())
        if self.tail == "gpd":
            out[in_tail] = self.dist.rvs(size=k, random_state=rng)
        else:
            lo = self.dist.cdf(self.u)
            out[in_tail] = self.dist.ppf(lo + (1 - lo) * rng.random(k))
        return out


def _location_scale(
    event: npt.NDArray[np.float64], null: npt.NDArray[np.float64]
) -> tuple[float, float, float]:
    """Fit event ≈ α + β·null in distribution over the 5–95 % quantiles; return α, β, max misfit."""
    q = np.linspace(0.05, 0.95, 91)
    qe, qn = np.quantile(event, q), np.quantile(null, q)
    beta, alpha = np.polyfit(qn, qe, 1)
    misfit = float(np.max(np.abs(alpha + beta * qn - qe)) / np.std(null))
    return float(alpha), float(beta), misfit


def _geometry(
    rng: np.random.Generator, durations_s: npt.NDArray[np.float64]
) -> tuple[npt.NDArray[np.int64], npt.NDArray[np.int64]]:
    """Place M non-overlapping events; return (window → event id or −1) and windows per event."""
    owner = np.full(N_ARCHIVE, -1, dtype=np.int64)
    counts = np.zeros(len(durations_s), dtype=np.int64)
    horizon = N_ARCHIVE * STRIDE_SECONDS
    for e, d in enumerate(durations_s):
        for _ in range(1000):
            s = float(rng.uniform(0, horizon - d))
            lo = max(0, int(np.floor((s - WINDOW_SECONDS) / STRIDE_SECONDS)) + 1)
            hi = min(N_ARCHIVE - 1, int(np.ceil((s + d) / STRIDE_SECONDS)) - 1)
            if hi >= lo and np.all(owner[lo : hi + 1] < 0):
                owner[lo : hi + 1] = e
                counts[e] = hi - lo + 1
                break
    return owner, counts


def _count_hits(scores: npt.NDArray[np.float64], owner: npt.NDArray[np.int64], top_k: int) -> int:
    top = np.argpartition(scores, -top_k)[-top_k:]
    hit = owner[top]
    return int(np.unique(hit[hit >= 0]).size)


_TAILS: Final[tuple[str, ...]] = ("gpd", "gaussian")
_GEOMETRIES: Final[dict[str, float]] = {"900s": 900.0, "3h": 3 * 3600.0, "24h": 24 * 3600.0}
_ANALYSIS: dict[str, Any] = {}


def _odds_min(null_mean: float, ratio: float) -> int:
    """Smallest event-hit count whose odds are ``ratio`` × the chance odds (M if none)."""
    chance = null_mean / (M_EVENTS - null_mean)
    for n in range(M_EVENTS):
        if n / (M_EVENTS - n) >= ratio * chance:
            return n
    return M_EVENTS


def _power_task(task: tuple[int, int]) -> tuple[str, str, dict[str, Any], dict[str, Any]]:
    """Power of the §6.6 decision for every cell, in one (null tail, event geometry) setting.

    The decision is read four ways: the bootstrap p alone; with the precision criterion as coded
    (per-event base rate); as a plain ratio to the archive-wide rate; and as the event-hit odds
    ratio the owner adopted on 2026-09-18 — added to this analysis after the scores were computed,
    because that is the criterion that will be in force.
    """
    a = _ANALYSIS
    tail, gname = _TAILS[task[0]], list(_GEOMETRIES)[task[1]]
    rng = np.random.default_rng(np.random.SeedSequence([SEED, 99, task[0], task[1]]))
    data, null = a["data"], a["data"]["null"]
    model = NullModel(null, tail)
    owner, counts = _geometry(rng, np.full(M_EVENTS, _GEOMETRIES[gname]))
    is_event = owner >= 0
    n_ev = int(is_event.sum())
    base_per_event = float(counts.sum() / (M_EVENTS * N_ARCHIVE))
    base_archive = float(counts.sum() / N_ARCHIVE)
    null_counts = np.asarray(
        [_count_hits(model.draw(rng, N_ARCHIVE), owner, a["top_k"]) for _ in range(a["null_reps"])]
    )
    coded_min = a["ratio"] * a["top_k"] * base_per_event
    ratio_min = a["ratio"] * a["top_k"] * base_archive
    odds_min = _odds_min(float(null_counts.mean()), a["ratio"])
    row: dict[str, Any] = {
        "null_tail_params": model.params,
        "windows_per_event": float(counts.mean()),
        "base_rate_per_event": base_per_event,
        "base_rate_archive": base_archive,
        "null_hits_mean": float(null_counts.mean()),
        "null_hits_p99": float(np.quantile(null_counts, 1 - a["p_threshold"])),
        "coded_multiplier_under_null_mean": float(
            (null_counts.mean() / a["top_k"]) / base_per_event
        ),
        "hits_needed_coded": coded_min,
        "hits_needed_archive_reading": ratio_min,
        "hits_needed_odds": odds_min,
        "cells": {},
    }
    hits_out: dict[str, Any] = {"null": null_counts}
    for c in cells():
        ls = a["per_cell"][c.label]["location_scale"]
        models = {
            # Primary: event = null + the measured mean shift — robust in the tail, exact to
            # first order for small effects.
            "shift": (float(np.mean(data[c.label]) - np.mean(null)), 1.0),
            # Sensitivity: the location-scale fit lets a wider event distribution reach the tail,
            # and lets a noisy β do the same, which is why it is secondary.
            "location_scale": (ls["alpha"], ls["beta"]),
        }
        cell_row: dict[str, Any] = {}
        for mname, (alpha, beta) in models.items():
            hits = []
            for _ in range(a["reps"]):
                s = model.draw(rng, N_ARCHIVE)
                if mname == "shift":
                    s[is_event] += alpha
                else:
                    s[is_event] = alpha + beta * model.draw(rng, n_ev)
                hits.append(_count_hits(s, owner, a["top_k"]))
            h = np.asarray(hits)
            hits_out[f"{c.label}/{mname}"] = h
            p_ok = np.asarray(
                [
                    (1 + (null_counts >= x).sum()) / (1 + null_counts.size) < a["p_threshold"]
                    for x in h
                ]
            )
            cell_row[mname] = {
                "hits_mean": float(h.mean()),
                "power_p_only": float(np.mean(p_ok)),
                "power_as_coded": float(np.mean(p_ok & (h >= coded_min))),
                "power_archive_reading": float(np.mean(p_ok & (h >= ratio_min))),
                "power_odds": float(np.mean(p_ok & (h >= odds_min))),
            }
        row["cells"][c.label] = cell_row
    return tail, gname, row, hits_out


def cmd_analyse(args: argparse.Namespace) -> int:
    """Score shift and AUC per cell; the §6.6 decision's power by Monte Carlo."""
    # The replaced top-k test's three constants. This read them from `gcpsig.anomaly.enrichment`
    # until that test's code was removed (amendment 2026-10-08, fifth entry), and they are pinned
    # here at the values it read: p < 0.01, a bar of 10 (the precision multiplier this run
    # measured, renamed the event-hit odds ratio on 2026-09-19 at the same value) and k = 500. The
    # measurement is superseded (amendment 2026-09-25, fifth entry), but it is the reason for that
    # amendment, so it stays re-derivable.
    p_threshold, ratio_bar, top_k = 0.01, 10.0, 500

    data = np.load(args.scores)
    null = data["null"]
    rng = np.random.default_rng(np.random.SeedSequence([SEED, 99]))
    sd0 = float(np.std(null))
    out: dict[str, Any] = {
        "n_null": int(null.size),
        "null_mean": float(np.mean(null)),
        "null_sd": sd0,
    }
    print(f"null: n={null.size}, mean {np.mean(null):.4f}, sd {sd0:.4f}")
    per_cell: dict[str, Any] = {}
    for c in cells():
        ev = data[c.label]
        auc = _auc(ev, null)
        boot = [_auc(rng.choice(ev, ev.size), rng.choice(null, null.size)) for _ in range(200)]
        alpha, beta, misfit = _location_scale(ev, null)
        per_cell[c.label] = {
            "n": int(ev.size),
            "shift_in_null_sd": float((np.mean(ev) - np.mean(null)) / sd0),
            "auc": auc,
            "auc_ci95": [float(np.quantile(boot, 0.025)), float(np.quantile(boot, 0.975))],
            "location_scale": {"alpha": alpha, "beta": beta, "max_misfit_null_sd": misfit},
        }
        print(
            f"{c.label:<22} shift {per_cell[c.label]['shift_in_null_sd']:+8.4f} SD | AUC {auc:.4f} "
            f"[{per_cell[c.label]['auc_ci95'][0]:.4f}, {per_cell[c.label]['auc_ci95'][1]:.4f}] | "
            f"β {beta:.3f} misfit {misfit:.3f}",
            flush=True,
        )
    out["cells"] = per_cell

    global _ANALYSIS
    _ANALYSIS = {
        "data": {k: data[k] for k in data.files},
        "per_cell": per_cell,
        "reps": args.reps,
        "null_reps": args.null_reps,
        "p_threshold": p_threshold,
        "ratio": ratio_bar,
        "top_k": top_k,
    }
    tasks = [(t, g) for t in range(len(_TAILS)) for g in range(len(_GEOMETRIES))]
    with mp.get_context("fork").Pool(min(len(tasks), args.workers)) as pool:
        results = pool.map(_power_task, tasks)
    out["power"] = {}
    all_hits: dict[str, npt.NDArray[np.int64]] = {}
    for tail, gname, row, hits in results:
        out["power"].setdefault(tail, {})[gname] = row
        all_hits.update({f"{tail}/{gname}/{k}": v for k, v in hits.items()})
    for tail in _TAILS:
        for gname in _GEOMETRIES:
            row = out["power"][tail][gname]
            print(
                f"[{tail} tail, {gname}] null hits {row['null_hits_mean']:.2f} (p99 "
                f"{row['null_hits_p99']:.0f}); coded multiplier under null "
                f"{row['coded_multiplier_under_null_mean']:.0f}; hits needed: coded "
                f"{row['hits_needed_coded']:.2f}, ratio {row['hits_needed_archive_reading']:.1f}, "
                f"odds {row['hits_needed_odds']}",
                flush=True,
            )
            for c in cells():
                r, q = row["cells"][c.label]["shift"], row["cells"][c.label]["location_scale"]
                print(
                    f"    {c.label:<22} shift: hits {r['hits_mean']:7.2f} | power: p only "
                    f"{r['power_p_only']:.3f}, as coded {r['power_as_coded']:.3f}, ratio "
                    f"{r['power_archive_reading']:.3f}, odds {r['power_odds']:.3f} | loc-scale: "
                    f"hits {q['hits_mean']:7.2f}, odds {q['power_odds']:.3f}",
                    flush=True,
                )
    np.savez_compressed(Path(args.json).with_suffix(".hits.npz"), **all_hits)
    Path(args.json).write_text(json.dumps(out, indent=1))
    print(f"wrote {args.json}")
    return 0


def main() -> int:
    """Dispatch."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    sc = sub.add_parser("score")
    sc.add_argument("--workers", type=int, default=12)
    sc.add_argument("--out", required=True)
    sc.add_argument("--n-corpus", type=int, default=N_CORPUS, help="smoke runs only")
    sc.add_argument("--n-null", type=int, default=N_NULL, help="smoke runs only")
    sc.add_argument("--n-event", type=int, default=N_EVENT, help="smoke runs only")
    an = sub.add_parser("analyse")
    an.add_argument("--scores", required=True)
    an.add_argument("--json", default="results/phase4_power_2026-09-18/analysis.json")
    an.add_argument("--reps", type=int, default=200)
    an.add_argument("--null-reps", type=int, default=2000)
    an.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    if args.cmd == "analyse":
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
    return {"score": cmd_score, "analyse": cmd_analyse}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
