r"""Measure whether kNN-Mean over squared or over metric variance-norm distances ranks windows apart.

Why this exists
---------------
``gcpsig.anomaly.score.KNNAnomalyScorer`` takes the mean of a query's ``k = 50`` smallest *squared*
variance-norm distances (Shao et al. 2023's conformance distance is the squared norm), and cites
Angiulli & Pizzuti (2002) for kNN-Mean, whose weight sums *metric* distances. For ``k > 1`` the two
can rank queries differently; the ``study2/gdelt/anomaly/`` round handed the choice to the owner
(``docs/review_process.md``, 2026-10-15), and the ``scripts/`` round's chunk 2, lens 6, F2, measured
it. This records that measurement. It changes no part of the scorer and no cut.

What it runs
------------
At production geometry, through the Phase-4 library's exact 44-dimensional span route
(``study1_phase4_knn_aggregate``: the feature map, the whitening, the corpus size 157,651), seed
``SEED``:

- **Null:** a corpus of 157,651 Gaussian null windows, and 20,000 null queries scored four ways:
  the mean of the ``k`` squared distances (the code), the mean of the ``k`` metric distances
  (Angiulli & Pizzuti), the ``k``-th distance (kNN-D, Ramaswamy et al. 2000), and ``k = 1`` (Shao's
  default). Reported: the rank correlation between the first two, the overlap of their top 1%, and
  the rank correlation of the code with ``k = 1``.
- **Effects:** 5,000 windows each of variance inflation at 3× and 10× and volatility at 10×
  (``study1_phase4_targeted_power.network_form``), and each form's AUC against the null.
- **The zero branch:** the span route's distance from a corpus window to itself, against a typical
  ``k = 1`` score (``score_query`` returns exactly 0 there; the span route does not branch).

Usage::

    python scripts/study1_phase4_knn_distance_form.py

References
----------
- Shao, Z. et al. (2023). Dimensionless anomaly detection on multivariate streams with variance
  norm and path signature. (Def. 3.2; Algorithm 1.)
- Angiulli, F. & Pizzuti, C. (2002). Fast outlier detection in high dimensional spaces. *PKDD*.
- Ramaswamy, S., Rastogi, R. & Shim, K. (2000). Efficient algorithms for mining outliers from
  large data sets. *SIGMOD*.
- ``docs/phase4_diagnostics.md`` 2026-10-22: this measurement.
- ``docs/amendments.md`` 2026-10-22: the owner's decision.
"""

from __future__ import annotations

import math
import sys
import time
from pathlib import Path

import numpy as np
import numpy.typing as npt
from scipy.stats import mannwhitneyu, spearmanr

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_phase4_knn_aggregate as ka
import study1_phase4_targeted_power as tp

F64 = npt.NDArray[np.float64]

#: Fixed before any window was drawn.
SEED = 202610226
K = 50
N_NULL = 20_000
N_EFFECT = 5_000
NAMES = ("squared mean (code)", "metric mean (A&P)", "k-th (kNN-D)", "k = 1 (Shao)")


def _span(projection: F64, x: F64) -> F64:
    """Each 900-s window's 44 span coordinates, ``(n, 44)``."""
    out = np.empty((x.shape[0], projection.shape[1]))
    for i in range(0, x.shape[0], 500):
        blocks = ka.monomial_block_sums(x[i : i + 500].reshape(-1))
        out[i : i + 500] = (
            blocks.reshape(-1, 3, blocks.shape[1]).sum(axis=1) @ projection / tp.SUBPATHS_PER_WINDOW
        )
    return out


def _scores(corpus: F64, queries: F64) -> F64:
    """Return the four forms for each query, ``(n, 4)``, from its ``K`` smallest squared distances."""
    norms = np.einsum("ij,ij->i", corpus, corpus)
    out = np.empty((queries.shape[0], 4))
    for s in range(0, queries.shape[0], 128):
        q = queries[s : s + 128]
        d = q @ (-2.0 * corpus).T + norms[None, :] + np.einsum("ij,ij->i", q, q)[:, None]
        part = np.sort(np.maximum(np.partition(d, K - 1, axis=1)[:, :K], 0.0), axis=1)
        out[s : s + 128] = np.column_stack(
            [part.mean(axis=1), np.sqrt(part).mean(axis=1), part[:, -1], part[:, 0]]
        )
    return out


def _auc(effect: F64, null: F64) -> float:
    u = mannwhitneyu(effect, null, alternative="two-sided").statistic
    return float(u) / (effect.size * null.size)


def main() -> None:
    """Run the three readings and print them."""
    t0 = time.perf_counter()
    rng = np.random.default_rng(SEED)
    _, projection = ka.feature_map()
    n_corpus = ka.N_CORPUS
    raw = np.vstack(
        [
            _span(projection, rng.standard_normal((2_000, 900)))
            for _ in range(math.ceil(n_corpus / 2_000))
        ]
    )[:n_corpus]
    mu, w, corpus = ka.whitener(raw)
    null = _scores(corpus, (_span(projection, rng.standard_normal((N_NULL, 900))) - mu) @ w)
    rho = float(spearmanr(null[:, 0], null[:, 1]).statistic)
    top = int(0.01 * N_NULL)
    a, b = set(np.argsort(-null[:, 0])[:top]), set(np.argsort(-null[:, 1])[:top])
    rho1 = float(spearmanr(null[:, 0], null[:, 3]).statistic)
    print(f"corpus {n_corpus}; null queries {N_NULL}; k {K}")
    print(
        f"null: Spearman(squared mean, metric mean) {rho:.5f}; top-1% overlap {len(a & b) / top:.3f}; "
        f"Spearman(squared mean, k = 1) {rho1:.3f}"
    )
    self_d = _scores(corpus, corpus[:5])[:, 3]
    print(
        f"span route, a corpus window against itself: max {self_d.max():.2e}; "
        f"median null k = 1 score {np.median(null[:, 3]):.2e}"
    )
    for kind, size in (("varinfl", 3.0), ("varinfl", 10.0), ("vol", 10.0)):
        x = tp.network_form(tp.CellA("x", kind, size), rng, N_EFFECT)
        effect = _scores(corpus, (_span(projection, x) - mu) @ w)
        aucs = "  ".join(f"{n} {_auc(effect[:, j], null[:, j]):.4f}" for j, n in enumerate(NAMES))
        print(f"{kind} x{size:g}: AUC {aucs}")
    print(f"wall {time.perf_counter() - t0:.0f} s")


if __name__ == "__main__":
    main()
