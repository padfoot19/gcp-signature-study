"""Phase-4 scorer cost vs corpus size (NUS Atlas).

WHAT THIS SETTLES. The allocation carries Phase 4 at 5,449 core-hr/pass, from
5.3 M queries x 3.70 s/query at n_corpus = 530,000. That n traces to a chunk-1
memory note (phase4_diagnostics.md:217) asserting a 10% holdout of the 15-year
main set at 900s/300s stride is "on the order of 5 x 10^5 windows". The
arithmetic gives 157,788 -- the note is 3.17x high. Because score_query is
O(n*m + n*k), the error enters the pass cost TWICE: fewer queries, each cheaper.

So this measures s/query across a range that brackets BOTH figures, and reports
whether the cost is linear in n. Linearity is the assumption the correction
rests on, and extrapolating it is what produced the original 1,900x error.
"""

from __future__ import annotations

import gc
import json
import sys
import time
import types

import numpy as np

D = 1364  # 4-channel lift, depth 5
REPS = 5
CORRECTED, ASSUMED = 157_788, 530_000
SIZES = [10_000, 40_000, 80_000, CORRECTED, 300_000, ASSUMED]
# MAXN lets the small end run in the 15gb serial queue while the full range waits for
# parallel (resources_min.ncpus=12). The corrected n is what settles the budget; the
# assumed n only verifies the figure already in it.
_MAXN = int(__import__("os").environ.get("MAXN", "0"))
if _MAXN:
    SIZES = [n for n in SIZES if n <= _MAXN]


def _stub_iisignature_if_absent() -> None:
    """variance_norm needs no signature code; the import chain still pulls it."""
    try:
        import iisignature  # noqa: F401
    except ImportError:
        m = types.ModuleType("iisignature")

        def _raise(name: str):
            raise RuntimeError(
                f"iisignature.{name} reached in a benchmark that computes no signature"
            )

        m.__getattr__ = _raise  # type: ignore[attr-defined]
        sys.modules["iisignature"] = m


def measure(n: int, rng: np.random.Generator) -> dict:
    """Time the fit and per-query cost of the Phase-4 scan at corpus size ``n``."""
    corpus = rng.normal(size=(n, D))
    t0 = time.perf_counter()
    state = fit_variance_norm(corpus)
    t_fit = time.perf_counter() - t0
    del corpus
    gc.collect()

    score_query(state, rng.normal(size=D))  # warm
    t0 = time.perf_counter()
    for _ in range(REPS):
        score_query(state, rng.normal(size=D))
    t_q = (time.perf_counter() - t0) / REPS

    k = int(state.corpus_projection.shape[1])
    del state
    gc.collect()
    return {"n": n, "k": k, "fit_s": t_fit, "s_per_query": t_q}


_stub_iisignature_if_absent()
from gcpsig.anomaly.variance_norm import fit_variance_norm, score_query  # noqa: E402

rng = np.random.default_rng(0)
rows: list[dict] = []
for n in SIZES:
    r = measure(n, rng)
    rows.append(r)
    tag = (
        "  <- CORRECTED" if n == CORRECTED else ("  <- ASSUMED (in budget)" if n == ASSUMED else "")
    )
    print(
        f"n={r['n']:>8,} k={r['k']:>5} fit {r['fit_s']:8.1f}s "
        f"score {r['s_per_query'] * 1e3:9.2f} ms/q "
        f"({r['s_per_query'] / r['n'] * 1e9:6.2f} ns/row){tag}",
        flush=True,
    )

# linearity: cost per corpus row should be flat if O(n)
per_row = [r["s_per_query"] / r["n"] for r in rows]
slope, icpt = np.polyfit([r["n"] for r in rows], [r["s_per_query"] for r in rows], 1)
pred = [slope * r["n"] + icpt for r in rows]
resid = max(abs(p - r["s_per_query"]) / r["s_per_query"] for p, r in zip(pred, rows, strict=True))
print(
    f"\nper-row ns: min {min(per_row) * 1e9:.2f} max {max(per_row) * 1e9:.2f} "
    f"spread {max(per_row) / min(per_row):.2f}x"
)
print(
    f"linear fit: {slope * 1e9:.3f} ns/row + {icpt * 1e3:.2f} ms fixed | max residual {resid * 100:.1f}%"
)

WINDOWS = {"corrected": 1_577_878, "assumed": 5_300_000}
for r in rows:
    if r["n"] in (CORRECTED, ASSUMED):
        w = WINDOWS["corrected"] if r["n"] == CORRECTED else WINDOWS["assumed"]
        print(
            f"  pass at n={r['n']:,}: {w:,} queries x {r['s_per_query']:.3f} s "
            f"= {w * r['s_per_query'] / 3600:,.0f} core-hr  (x3 rungs = {w * r['s_per_query'] / 1200:,.0f})"
        )

json.dump(
    {"rows": rows, "slope_s_per_row": float(slope), "intercept_s": float(icpt)},
    open(sys.argv[1], "w"),
    indent=1,
)
