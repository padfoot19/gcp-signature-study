"""Targeted Phase-4 statistics: per-window sensitivity, set-level power, and Type-I error.

Why this exists
---------------
Job 1009265 measured no power for Phase-4 enrichment at GCP scale (``docs/phase4_diagnostics.md``
2026-09-19). Two things lose it. The top-500 count keeps only the extreme tail of the ranking. And
an assumption-free score treats a window and its sign-flipped copy alike, so a consistent push
reaches it only at second order. The candidates discussed with the project lead on 2026-09-19
replace both: signed linear functionals of the §5.1 feature (the "targeted" statistics),
aggregated over each event's windows with a rank statistic, and judged against a calendar-shift
null. The project lead asked for this measurement before any amendment (2026-09-19). It gates
nothing and moves nothing in the protocol; the decision is the owner's, once the numbers are in.
Its companion, ``scripts/study1_phase4_lowlevel_knn.py``, measures the omnibus kNN with its higher
signature levels down-weighted, on the same Part-A windows.

The statistics
--------------
Per 900-s window, summed over its 300 disjoint 3-s sub-paths ``(x1, x2, x3)`` and divided by the
null standard deviation:

====  ========================  ==========================  ==========  ===================
name  polynomial per sub-path   reads                       test        matched generator
====  ========================  ==========================  ==========  ===================
H1    Σ x                       network mean                two-sided   (i) mean shift
H2    Σ (x² − 1)                network variance (netvar)   one-sided + (ii), (iii)
H3    Σ (x³ − 3x)               skewness                    two-sided   reported only
H4    Σ (x⁴ − 6x² + 3)          excess kurtosis             one-sided + (iv)
L1    x1·x2 + x2·x3             lag-1 autocovariance        two-sided   temporal AR(1)
L2    x1·x3                     lag-2 autocovariance        two-sided   reported only
====  ========================  ==========================  ==========  ===================

They are Hermite polynomials and lag products, so the six are uncorrelated under the i.i.d. null.
Each is an **exact linear readout of the §5.1 feature** (τ_s = 3, L = 5): checked on every Part-A
window, and in-run on probe windows of the simulated archives. Batteries, Bonferroni at the stated
α: **T1** = {H2}; **T2** = {H2, H1, L1}; **T2+** = {H2, H1, L1, H4}.

"Two-sided" means the sign is not assumed but is taken to be the same across events: the test is
two-sided on the event-set total, not per window.

What it measures (fixed before any production run)
---------------------------------------------------
**1× GCP scale** is a per-window z of Z₀ = 0.334 in the optimal statistic of each generator —
the §6.8.7 window-concentrated anchor ρ_w for (ii); the same information budget for the others.

**Part A: per-window sensitivity through the real feature** (array task 0). Seventeen cells of
``N_A`` = 20,000 windows each. The windows come from the project's own generators (§6.8.3) at
N_cal = 30 eggs, then ``z_score`` → ``network_average`` → ``subpath_expected_signature`` →
readout. The cells are: the binomial null; a Gaussian null; and (i) push, (ii) inter-egg
correlation, (iii) variance inflation, (iv) shared volatility and the XOR-ablation temporal AR(1),
each at 1×, 3× and 10×. Reported: each statistic's shift in null-SD units (d′), with its
efficiency against the 0.334·m optimum. Each cell is also drawn from the network-form law that
Parts B and C use, and the two are compared.

**Part B: set-level power** (tasks 1–4, ``R_B`` = 400 replicates). A synthetic 15-year archive
of per-second network z: 5,474 days = 782 whole weeks from 2000-01-01, circular. Windows are 900 s
at a 300-s stride, 1,576,512 of them. Its events are the **real main-set calendar**: registry
snapshot ``REGISTRY_HTML_SHA256``, pinned as ``CALENDAR_SHA256``, 443 events. Real start times,
durations (median 6 h, one of 42 days) and clustering. Sixteen effect cells:

- effect: netvar (ii), push (i), temporal AR(1), volatility (iv);
- size: 1× and ½×, as a per-event budget m·Z₀ in the effect's optimal statistic;
- profile: *spread*, uniform over the event's registered period(s), or *concentrated*, all of it in
  the central 900 s (the ρ_w reading).

Each cell is scored two ways: *full*, over every window that overlaps the registered period, or
*central*, the single scan window best aligned with the §5.3 central window.

**Part C: Type-I error** (tasks 5–20, ``R_C`` = 1,000 replicates per model). Sixteen archives,
each non-stationary in one pre-declared way, with no effect injected. Amplitudes are multiples of
the per-second GCP-scale excess:

- stationary (the control);
- era: per-year variance, mean and lag-1 offsets, drawn per replicate; 0.1× and 1×;
- diurnal: variance peaking at 00 UTC, where the calendar clusters; 0.1× and 1×;
- weekly: weekend variance, where the calendar clusters; 0.03×, 0.1×, 0.3× and 1×;
- seasonal: variance peaking on 21 December, where the calendar clusters; 0.03×–1×;
- instrument bursts: variance × (1 + 10·A_W), about once per 30 days, 6 h long on average;
- mix: all of the above together, at 0.1× and at 1×.

**The aggregate.** Per statistic, every archive window gets its archive-wide normal score. Each
event's score is the sum over its window set, divided by that sum's null SD given the window
overlaps, which gives z_e. Then T = Σ z_e / √M: equal event weights, as the GCP combines events.
Three calendar-shift nulls move the whole calendar rigidly and circularly:

- ``day``: every whole-day shift, 5,473 of them, preserving time of day (the proposal);
- ``week``: every whole-week shift, 781 of them, also preserving weekday;
- ``local``: shifts of ±1–182 days, 364 of them, keeping events near their own era.

A ``naive`` N(0, 1) reference is reported beside them: the i.i.d. null, which shows how much each
structure matters. p-values are Phipson–Smyth over each null's full shift set, enumerated; decisions
are at α = 0.01 and 0.05. ``day`` and ``week`` are groups under addition mod 5,474 days; ``local`` is
not (1 + 182 falls outside it), so its exactness is not the group argument's (the ``scripts/`` round,
chunk 2, lens 8, L5; lens 3 measured its size as nominal, ``docs/scripts_review_2026-10-20.md``
§3).

What it does not establish
--------------------------
- **The omnibus kNN is not in Parts B and C.** A full-archive kNN pass costs ~180 core-hours per
  replicate. Its per-window numbers come from the companion script; its set-level numbers are an
  analytic translation of those, labelled as such.
- **The archive's real non-stationarity is unknown.** The data CGI has been down since 2026-05-06.
  Part C brackets it with stress models; it does not measure it. The amplitudes that break a null
  are the deliverable, so Phase 1 can compare the real archive against them.
- **No shift null preserves season, weekday and era at once.** Part C reports which structure
  each null fails, rather than claiming any null is adequate.
- **Network-level laws.** Parts B and C draw per-second network z directly. Part A checks that
  law against the multi-egg generators, but not binomial discreteness at archive scale.
- **The calendar is a 2026-09-19 snapshot of the live registry, not the Phase-1 snapshot.** Event
  493 (2014-12-28) lies past day 5,474 and is dropped, so M = 443. For the 12 events with several
  registered windows, the §5.3 central window uses the first window's midpoint; the protocol does
  not yet fix this. (It does since amendment 2026-10-08, seventh entry: the registered window
  holding the event's median second. This script's ``central`` is the first window's, as run.)

Usage::

    uv run python scripts/study1_phase4_targeted_power.py calendar --html pred_formal.html --out DIR
    # Atlas: scripts/hpc/calibration/study1_phase4_targeted.pbs (array 0-20)
    python scripts/study1_phase4_targeted_power.py run --task I --calendar C --out DIR
    uv run python scripts/study1_phase4_targeted_power.py evaluate --out DIR

Runs at
-------
``run`` and ``evaluate`` reproduce at HEAD on the pinned calendar (``CALENDAR_SHA256``
``00f32529…``): Part C's stationary replicate 0 is bit-identical. Part A is bit-identical across
commits on one host and differs from Atlas's stored ``task_00`` by up to 2.0e-13, most likely the
host's BLAS in the readout's least-squares fit (not isolated; the ``scripts/`` round, chunk 2, lens 4). ``calendar`` rebuilds that pin
only before ``0f37ff4`` (at ``46f1be2``, from the snapshot ``REGISTRY_HTML_SHA256`` with the
repository's ``configs/``); from ``0f37ff4`` on, the 2026-10-08 window repairs give 444 events
(``2ca9bcba…``), which ``run`` refuses. The ``scripts/`` round, chunk 2, lens 1, K6.
"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import argparse
import hashlib
import itertools
import json
import math
import multiprocessing as mp
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
from scipy.signal import lfilter
from scipy.special import ndtr, ndtri

from gcpsig.anomaly.scan import STRIDE_SECONDS, WINDOW_SECONDS
from gcpsig.controls.synthetic import (
    BinomialNullGenerator,
    InterEggCorrelationGenerator,
    MeanShiftGenerator,
    SharedVolatilityGenerator,
    TemporalCorrelationGenerator,
    TrialSumGenerator,
    VarianceInflationGenerator,
)
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE, subpath_expected_signature
from gcpsig.paths.transforms import network_average, z_score

F64 = npt.NDArray[np.float64]
I64 = npt.NDArray[np.int64]

# ------------------------------------------------------------------------------ the plan

#: Part-A windows. Shared with ``study1_phase4_lowlevel_knn.py``, so both jobs see the same windows.
SEED_WINDOWS: Final[int] = 2026091901
#: Parts B and C. Distinct from every earlier seed.
SEED_ARCHIVE: Final[int] = 2026091902
N_EGGS: Final[int] = 30
DEPTH: Final[int] = 5
TAU: Final[int] = SUBPATH_TAU_HEADLINE
SUBPATHS_PER_WINDOW: Final[int] = WINDOW_SECONDS // TAU
Z0: Final[float] = 0.334
#: Per-second netvar excess putting Z0 in one window: (N−1)·ρ_w at N = 30.
A_W: Final[float] = Z0 * math.sqrt(2.0 / WINDOW_SECONDS)
#: Per-second network mean shift putting Z0 in one window.
MU_Z: Final[float] = Z0 / math.sqrt(WINDOW_SECONDS)
#: Lag-1 autocorrelation whose 899-pair window statistic has z = Z0.
RHO_T: Final[float] = Z0 / math.sqrt(WINDOW_SECONDS - 1)
#: e^{ω²} − 1 of generator (iv) whose window Σ H4 has z = Z0.
VOL_X: Final[float] = Z0 * math.sqrt(24.0 / WINDOW_SECONDS) / 3.0
MULTIPLES_A: Final[tuple[float, ...]] = (1.0, 3.0, 10.0)
N_A: Final[int] = 20_000

FUNCTIONALS: Final[tuple[str, ...]] = ("H1", "H2", "H3", "H4", "L1", "L2")
#: 1 = one-sided (upper tail), 2 = two-sided on the event-set total.
SIDES: Final[tuple[int, ...]] = (2, 1, 2, 1, 2, 2)
#: Null SD of each window sum (Var H_k = k!; 600 lag-1 and 300 lag-2 products).
WINDOW_SD: Final[F64] = np.sqrt(np.array([900.0, 1800.0, 5400.0, 21600.0, 600.0, 300.0]))
BATTERIES: Final[dict[str, tuple[str, ...]]] = {
    "T1": ("H2",),
    "T2": ("H2", "H1", "L1"),
    "T2+": ("H2", "H1", "L1", "H4"),
}
ALPHAS: Final[tuple[float, ...]] = (0.01, 0.05)

REGISTRY_HTML_SHA256: Final[str] = (
    "ee5479c1b987e26d1a62d50e45c2c20dc5461f9fda32bf9a17cc15a240817820"
)
CALENDAR_SHA256: Final[str] = "00f32529653297d05a26c43daf71ff391856a6fafbb3716d2daf9c4557c583b9"
ARCHIVE_EPOCH: Final[datetime] = datetime(2000, 1, 1, tzinfo=timezone.utc)
#: 782 whole weeks, so a whole-week circular shift preserves weekday across the wrap.
ARCHIVE_DAYS: Final[int] = 5474
SECONDS_PER_DAY: Final[int] = 86_400
BLOCKS_PER_DAY: Final[int] = SECONDS_PER_DAY // STRIDE_SECONDS
N_BLOCKS: Final[int] = ARCHIVE_DAYS * BLOCKS_PER_DAY
SUBPATHS_PER_BLOCK: Final[int] = STRIDE_SECONDS // TAU
WINDOW_BLOCKS: Final[int] = WINDOW_SECONDS // STRIDE_SECONDS
CHUNK_DAYS: Final[int] = 14
#: Correlation of window statistics 1 and 2 strides apart (shared seconds 600/900, 300/900).
LAG_CORR: Final[tuple[float, float]] = (2.0 / 3.0, 1.0 / 3.0)

NULL_SHIFTS: Final[dict[str, I64]] = {
    "day": np.arange(1, ARCHIVE_DAYS, dtype=np.int64),
    "week": 7 * np.arange(1, ARCHIVE_DAYS // 7, dtype=np.int64),
    "local": np.concatenate([np.arange(-182, 0), np.arange(1, 183)]).astype(np.int64),
}
NULL_NAMES: Final[tuple[str, ...]] = ("day", "week", "local", "naive")
CHOICES: Final[tuple[str, ...]] = ("full", "central")

EFFECTS_B: Final[tuple[str, ...]] = ("netvar", "push", "temporal", "volatility")
PROFILES_B: Final[tuple[str, ...]] = ("spread", "concentrated")
SIZES_B: Final[tuple[float, ...]] = (1.0, 0.5)
R_B: Final[int] = 400
B_TASKS: Final[int] = 4

BURST_RATE_PER_DAY: Final[float] = 1.0 / 30.0
BURST_MEAN_SECONDS: Final[float] = 6.0 * 3600.0
BURST_EXCESS: Final[float] = 10.0 * A_W
R_C: Final[int] = 1_000
N_PROBES: Final[int] = 12


@dataclass(frozen=True)
class CellA:
    """One Part-A cell: a §6.8.3 generator at a multiple of GCP scale."""

    label: str
    kind: str
    multiple: float


def cells_a() -> tuple[CellA, ...]:
    """Part-A cells in a fixed order; the index enters the window seed."""
    out = [CellA("null", "binomial_null", 0.0), CellA("gauss_null", "gauss_null", 0.0)]
    for kind in ("push", "corr", "varinfl", "vol", "temporal"):
        out += [CellA(f"{kind}_x{m:g}", kind, m) for m in MULTIPLES_A]
    return tuple(out)


@dataclass(frozen=True)
class CellB:
    """One Part-B effect cell."""

    effect: str
    profile: str
    size: float

    @property
    def label(self) -> str:
        """Stable label."""
        return f"{self.effect}_{self.profile}_x{self.size:g}"


def cells_b() -> tuple[CellB, ...]:
    """Part-B cells in a fixed order; the index enters the effect seed."""
    return tuple(CellB(e, p, s) for e, p, s in itertools.product(EFFECTS_B, PROFILES_B, SIZES_B))


@dataclass(frozen=True)
class ModelC:
    """One Part-C non-stationary archive; amplitudes are multiples of the GCP-scale excess."""

    label: str
    era: float = 0.0
    diurnal: float = 0.0
    weekly: float = 0.0
    seasonal: float = 0.0
    bursts: bool = False


MODELS_C: Final[tuple[ModelC, ...]] = (
    ModelC("stationary"),
    ModelC("era_0.1", era=0.1),
    ModelC("era_1", era=1.0),
    ModelC("diurnal_0.1", diurnal=0.1),
    ModelC("diurnal_1", diurnal=1.0),
    ModelC("weekly_0.03", weekly=0.03),
    ModelC("weekly_0.1", weekly=0.1),
    ModelC("weekly_0.3", weekly=0.3),
    ModelC("weekly_1", weekly=1.0),
    ModelC("seasonal_0.03", seasonal=0.03),
    ModelC("seasonal_0.1", seasonal=0.1),
    ModelC("seasonal_0.3", seasonal=0.3),
    ModelC("seasonal_1", seasonal=1.0),
    ModelC("bursts", bursts=True),
    ModelC("mix_0.1", era=0.1, diurnal=0.1, weekly=0.1, seasonal=0.1, bursts=True),
    ModelC("mix_1", era=1.0, diurnal=1.0, weekly=1.0, seasonal=1.0, bursts=True),
)
N_TASKS: Final[int] = 1 + B_TASKS + len(MODELS_C)


# ------------------------------------------------------------------------------ statistics


def direct_functionals(x: F64) -> F64:
    """Return the six standardised window statistics of a series, shape ``(..., 6)``."""
    a, b, c = x[..., 0::3], x[..., 1::3], x[..., 2::3]
    a2, b2, c2 = a * a, b * b, c * c
    parts = (
        a + b + c,
        a2 + b2 + c2 - 3.0,
        a * (a2 - 3.0) + b * (b2 - 3.0) + c * (c2 - 3.0),
        a2 * (a2 - 6.0) + b2 * (b2 - 6.0) + c2 * (c2 - 6.0) + 9.0,
        a * b + b * c,
        a * c,
    )
    return np.stack([p.sum(axis=-1) for p in parts], axis=-1) / WINDOW_SD


def _monomials() -> list[tuple[int, ...]]:
    exps = {e for d in range(DEPTH + 1) for e in itertools.product(range(d + 1), repeat=TAU)}
    return sorted((e for e in exps if sum(e) <= DEPTH), key=lambda e: (sum(e), e))


_READOUT_CACHE: list[tuple[F64, float]] = []


def functional_readouts() -> tuple[F64, float]:
    """Readout rows ``R`` with ``(R @ feature) · 300 / WINDOW_SD`` = the six statistics.

    Every §5.1 coordinate is an exact polynomial of degree ≤ 5 in a sub-path's three steps
    (``docs/phase4_diagnostics.md`` 2026-09-18). Fit that polynomial map on random sub-paths,
    then solve for the combination of coordinates that reproduces each target polynomial.
    Returns the readouts and the worst relative residual of the solve; a residual above 1e-9
    means the statistic is not an exact readout, and the caller refuses to run.
    """
    if _READOUT_CACHE:
        return _READOUT_CACHE[0]
    exps = _monomials()
    rng = np.random.default_rng(np.random.SeedSequence([SEED_WINDOWS, 999_999]))
    x = rng.uniform(-1.5, 1.5, size=(500, TAU))
    feats = np.vstack([subpath_expected_signature(r, tau=TAU, depth=DEPTH) for r in x])
    design = np.stack([np.prod(x ** np.asarray(e), axis=1) for e in exps], axis=1)
    coef, *_ = np.linalg.lstsq(design, feats, rcond=None)
    idx = {e: i for i, e in enumerate(exps)}

    def poly(terms: list[tuple[tuple[int, ...], float]]) -> F64:
        p = np.zeros(len(exps))
        for e, c in terms:
            p[idx[e]] += c
        return p

    def power(e: tuple[int, ...], k: int) -> tuple[int, ...]:
        return tuple(v * k for v in e)

    one: tuple[int, ...] = (0, 0, 0)
    singles: tuple[tuple[int, ...], ...] = ((1, 0, 0), (0, 1, 0), (0, 0, 1))
    targets = [
        poly([(e, 1.0) for e in singles]),
        poly([(power(e, 2), 1.0) for e in singles] + [(one, -3.0)]),
        poly([(power(e, 3), 1.0) for e in singles] + [(e, -3.0) for e in singles]),
        poly(
            [(power(e, 4), 1.0) for e in singles]
            + [(power(e, 2), -6.0) for e in singles]
            + [(one, 9.0)]
        ),
        poly([((1, 1, 0), 1.0), ((0, 1, 1), 1.0)]),
        poly([((1, 0, 1), 1.0)]),
    ]
    rows, worst = [], 0.0
    for p in targets:
        ell, *_ = np.linalg.lstsq(coef, p, rcond=None)
        worst = max(worst, float(np.abs(coef @ ell - p).max() / np.abs(p).max()))
        rows.append(ell)
    _READOUT_CACHE.append((np.vstack(rows), worst))
    return _READOUT_CACHE[0]


# ------------------------------------------------------------------------------ Part A


def generator_for(cell: CellA) -> TrialSumGenerator:
    """Return the §6.8.3 generator of a Part-A cell, at N_cal = 30."""
    m = cell.multiple
    if cell.kind == "binomial_null":
        return BinomialNullGenerator()
    if cell.kind == "gauss_null":
        return VarianceInflationGenerator(1.0)
    if cell.kind == "push":
        return MeanShiftGenerator(m * MU_Z / math.sqrt(N_EGGS))
    if cell.kind == "corr":
        return InterEggCorrelationGenerator(m * A_W / (N_EGGS - 1))
    if cell.kind == "varinfl":
        return VarianceInflationGenerator(1.0 + m * A_W)
    if cell.kind == "vol":
        return SharedVolatilityGenerator(math.sqrt(math.log1p(m * VOL_X)))
    if cell.kind == "temporal":
        return TemporalCorrelationGenerator(m * RHO_T)
    raise ValueError(cell.kind)


def window_seed(cell_index: int, window_index: int) -> int:
    """Return the generator seed of one Part-A window."""
    ss = np.random.SeedSequence([SEED_WINDOWS, cell_index, window_index])
    return int(ss.generate_state(1, dtype=np.uint64)[0])


def network_window(cell_index: int, window_index: int) -> F64:
    """One Part-A window's network z-series, built the way ``Window.network_z_series`` builds it."""
    cell = cells_a()[cell_index]
    sums = generator_for(cell).generate(
        WINDOW_SECONDS, N_EGGS, seed=window_seed(cell_index, window_index)
    )
    return network_average(z_score(sums), np.ones(sums.shape, dtype=bool))


def network_form(cell: CellA, rng: np.random.Generator, n: int) -> F64:
    """Windows drawn from the network-level law Parts B and C use for ``cell``."""
    m, shape = cell.multiple, (n, WINDOW_SECONDS)
    if cell.kind in ("binomial_null", "push"):
        p = 0.5 + (m * MU_Z / math.sqrt(N_EGGS)) * math.sqrt(50.0) / 200.0
        s = rng.binomial(200 * N_EGGS, p, size=shape).astype(np.float64)
        return (s - 100.0 * N_EGGS) / math.sqrt(50.0 * N_EGGS)
    z = rng.standard_normal(shape)
    if cell.kind == "gauss_null":
        return z
    if cell.kind in ("corr", "varinfl"):
        return math.sqrt(1.0 + m * A_W) * z
    if cell.kind == "vol":
        omega = math.sqrt(math.log1p(m * VOL_X))
        eta = rng.normal(0.0, omega, size=shape)
        return np.exp(0.5 * (eta - 0.5 * omega * omega)) * z
    if cell.kind == "temporal":
        rho = m * RHO_T
        y = np.empty(shape)
        y[:, 0] = z[:, 0]
        y[:, 1:], _ = lfilter(
            [math.sqrt(1.0 - rho * rho)], [1.0, -rho], z[:, 1:], axis=1, zi=rho * z[:, :1]
        )
        return y
    raise ValueError(cell.kind)


_READOUT: F64 | None = None


def _part_a_job(job: tuple[int, int, int]) -> tuple[int, int, F64, float]:
    ci, start, n = job
    assert _READOUT is not None
    vals = np.empty((n, len(FUNCTIONALS)))
    worst = 0.0
    for j in range(n):
        x = network_window(ci, start + j)
        f = subpath_expected_signature(x, tau=TAU, depth=DEPTH)
        v = (_READOUT @ f) * SUBPATHS_PER_WINDOW / WINDOW_SD
        worst = max(worst, float(np.abs(v - direct_functionals(x)).max()))
        vals[j] = v
    return ci, start, vals, worst


def run_part_a(out: Path, workers: int, n_a: int) -> dict[str, Any]:
    """Part A: per-window sensitivity through the real feature, plus the network-form check."""
    global _READOUT
    _READOUT, solve = functional_readouts()
    if solve > 1e-9:
        raise SystemExit(f"FATAL: a statistic is not an exact readout (residual {solve:.2e})")
    cells = cells_a()
    jobs = [(ci, s, min(500, n_a - s)) for ci in range(len(cells)) for s in range(0, n_a, 500)]
    feats = {c.label: np.empty((n_a, len(FUNCTIONALS))) for c in cells}
    worst, t0 = 0.0, time.time()
    with mp.get_context("fork").Pool(workers) as pool:
        for k, (ci, s, vals, w) in enumerate(pool.imap_unordered(_part_a_job, jobs), start=1):
            feats[cells[ci].label][s : s + len(vals)] = vals
            worst = max(worst, w)
            if k % 40 == 0 or k == len(jobs):
                print(f"  part A {k}/{len(jobs)} [{time.time() - t0:.0f}s]", flush=True)
    if worst > 1e-8:
        raise SystemExit(f"FATAL: feature readout and direct statistic differ by {worst:.2e}")
    arrays = {f"feature/{k}": v for k, v in feats.items()}
    for ci, cell in enumerate(cells):
        rng = np.random.default_rng(np.random.SeedSequence([SEED_WINDOWS, 1000 + ci]))
        step = min(1000, n_a)
        arrays[f"network_form/{cell.label}"] = np.vstack(
            [direct_functionals(network_form(cell, rng, step)) for _ in range(n_a // step)]
        )
    np.savez_compressed(out / "task_00.npz", **arrays)
    meta = {"readout_solve_residual": solve, "readout_vs_direct_max": worst, "n_a": n_a}
    return meta


# ------------------------------------------------------------------------------ calendar


def load_calendar(path: Path, *, check: bool = True) -> list[list[tuple[int, int]]]:
    """Event windows as ``[start, end)`` seconds from the archive epoch; refuses a changed file."""
    raw = path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if check and sha != CALENDAR_SHA256:
        raise SystemExit(f"FATAL: calendar sha256 {sha} != pinned {CALENDAR_SHA256}")
    data = json.loads(raw)
    return [[(int(s), int(t)) for s, t in ev["windows"]] for ev in data["events"]]


def cmd_calendar(args: argparse.Namespace) -> int:
    """Build the calendar JSON from a registry HTML snapshot (local; needs the parser's deps)."""
    from gcpsig.acquisition.registry import (
        DEFAULT_WINDOW_OVERRIDES_PATH,
        apply_window_overrides,
        load_window_overrides,
        parse_registry_html,
    )

    html = Path(args.html).read_bytes()
    sha = hashlib.sha256(html).hexdigest()
    if sha != REGISTRY_HTML_SHA256:
        raise SystemExit(f"registry HTML sha256 {sha} != {REGISTRY_HTML_SHA256}")
    reg = parse_registry_html(html.decode())
    reg = apply_window_overrides(reg, load_window_overrides(DEFAULT_WINDOW_OVERRIDES_PATH))
    end = ARCHIVE_EPOCH + timedelta(days=ARCHIVE_DAYS)
    events = []
    for e in sorted(reg.events, key=lambda e: e.id):
        if e.is_excluded or not e.windows:
            continue
        # The registry's end is inclusive (enrichment.py S5, 2026-09-09): [start, end + 1 s).
        wins = [(s, t + timedelta(seconds=1)) for s, t in e.windows]
        if all(ARCHIVE_EPOCH <= s and t <= end for s, t in wins):
            sec = [
                [int((s - ARCHIVE_EPOCH).total_seconds()), int((t - ARCHIVE_EPOCH).total_seconds())]
                for s, t in wins
            ]
            events.append({"id": e.id, "windows": sec})
    doc = {
        "registry_html_sha256": sha,
        "archive_epoch": ARCHIVE_EPOCH.isoformat(),
        "archive_days": ARCHIVE_DAYS,
        "n_events": len(events),
        "events": events,
    }
    text = json.dumps(doc, sort_keys=True, separators=(",", ":")).encode()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "calendar.json").write_bytes(text)
    print(f"{len(events)} events; calendar sha256 {hashlib.sha256(text).hexdigest()}")
    return 0


@dataclass
class Geometry:
    """Event window sets on the circular archive, plus effect regions."""

    n_events: int
    run_start: I64
    run_len: I64
    run_weight: F64
    central: I64
    spread: list[list[tuple[int, int]]]
    concentrated: list[tuple[int, int]]
    windows_per_event: F64 = field(default_factory=lambda: np.zeros(0))


def _merge(intervals: list[tuple[int, int]]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for s, t in sorted(intervals):
        if out and s <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], t))
        else:
            out.append((s, t))
    return out


def build_geometry(calendar: list[list[tuple[int, int]]]) -> Geometry:
    """Full and central window sets, their null variances, and both effect profiles."""
    starts, lens, weights, central, spread, conc, npe = [], [], [], [], [], [], []
    for wins in calendar:
        idx: set[int] = set()
        for s, t in wins:
            lo = max(0, (s - WINDOW_SECONDS) // STRIDE_SECONDS + 1)
            hi = min(N_BLOCKS - 1, -(-t // STRIDE_SECONDS) - 1)
            idx.update(range(lo, hi + 1))
        ids = np.array(sorted(idx), dtype=np.int64)
        # Var Σ g over the set: every pair of windows 1 or 2 strides apart shares 600 or 300 s.
        pairs = [int(np.isin(ids + lag, ids).sum()) for lag in (1, 2)]
        var = ids.size + 2.0 * sum(r * n for r, n in zip(LAG_CORR, pairs, strict=True))
        breaks = np.flatnonzero(np.diff(ids) > 1)
        run_s = np.concatenate([[0], breaks + 1])
        run_e = np.concatenate([breaks + 1, [ids.size]])
        for a, b in zip(run_s, run_e, strict=True):
            starts.append(int(ids[a]))
            lens.append(int(b - a))
            weights.append(1.0 / math.sqrt(var))
        s1, t1 = wins[0]
        mid = (s1 + t1) // 2
        central.append(round((mid - WINDOW_SECONDS / 2) / STRIDE_SECONDS))
        spread.append(_merge(list(wins)))
        conc.append((mid - WINDOW_SECONDS // 2, mid + WINDOW_SECONDS // 2))
        npe.append(ids.size)
    return Geometry(
        n_events=len(calendar),
        run_start=np.asarray(starts, dtype=np.int64),
        run_len=np.asarray(lens, dtype=np.int64),
        run_weight=np.asarray(weights),
        central=np.asarray(central, dtype=np.int64),
        spread=spread,
        concentrated=conc,
        windows_per_event=np.asarray(npe, dtype=np.float64),
    )


# ------------------------------------------------------------------------------ archive


def block_sums(x: F64) -> F64:
    """Per-300-s block sums of the six (unstandardised) statistics; ``len(x)`` a multiple of 300."""
    a, b, c = x[0::3], x[1::3], x[2::3]
    a2, b2, c2 = a * a, b * b, c * c
    parts = (
        a + b + c,
        a2 + b2 + c2 - 3.0,
        a * (a2 - 3.0) + b * (b2 - 3.0) + c * (c2 - 3.0),
        a2 * (a2 - 6.0) + b2 * (b2 - 6.0) + c2 * (c2 - 6.0) + 9.0,
        a * b + b * c,
        a * c,
    )
    return np.stack([p.reshape(-1, SUBPATHS_PER_BLOCK).sum(axis=1) for p in parts])


_DAY_INFO: dict[str, I64] = {}


def _day_info() -> dict[str, I64]:
    if not _DAY_INFO:
        days = [ARCHIVE_EPOCH + timedelta(days=d) for d in range(ARCHIVE_DAYS)]
        _DAY_INFO["year"] = np.array([d.year for d in days], dtype=np.int64)
        _DAY_INFO["weekday"] = np.array([d.weekday() for d in days], dtype=np.int64)
        _DAY_INFO["doy"] = np.array([d.timetuple().tm_yday for d in days], dtype=np.int64)
    return _DAY_INFO


@dataclass
class Structure:
    """A Part-C archive's non-stationarity, drawn once per replicate."""

    var_day: F64
    mean_day: F64
    rho_day: F64
    diurnal: F64 | None
    bursts: list[tuple[int, int]]


def build_structure(model: ModelC, rng: np.random.Generator) -> Structure:
    """Per-day variance/mean/lag, the diurnal profile and the burst episodes of one replicate."""
    info = _day_info()
    years = info["year"] - 2000
    e_v, e_mu, e_rho = (rng.standard_normal(15) for _ in range(3))
    weekend = np.where(info["weekday"] >= 5, 1.0, -0.4)
    seasonal = np.cos(2.0 * np.pi * (info["doy"] - 355) / 365.25)
    var_day = (
        (1.0 + model.era * A_W * e_v[years])
        * (1.0 + model.weekly * A_W * weekend)
        * (1.0 + model.seasonal * A_W * seasonal)
    )
    sod = np.arange(SECONDS_PER_DAY)
    diurnal = (
        1.0 + model.diurnal * A_W * np.cos(2.0 * np.pi * sod / SECONDS_PER_DAY)
        if model.diurnal
        else None
    )
    bursts: list[tuple[int, int]] = []
    if model.bursts:
        horizon = ARCHIVE_DAYS * SECONDS_PER_DAY
        n = int(rng.poisson(ARCHIVE_DAYS * BURST_RATE_PER_DAY))
        s0 = np.sort(rng.integers(0, horizon, size=n))
        dur = rng.exponential(BURST_MEAN_SECONDS, size=n).astype(np.int64) + 1
        bursts = [(int(a), int(min(a + d, horizon))) for a, d in zip(s0, dur, strict=True)]
    return Structure(
        var_day=var_day,
        mean_day=model.era * MU_Z * e_mu[years],
        rho_day=model.era * RHO_T * e_rho[years],
        diurnal=diurnal,
        bursts=bursts,
    )


def _ar(x: F64, rho: float, y_prev: float | None) -> F64:
    """Return a unit-variance AR(1) with coefficient ``rho`` driven by ``x``.

    Continues from ``y_prev``; with no previous value, starts fresh at stationarity.
    """
    c = math.sqrt(1.0 - rho * rho)
    if y_prev is None:
        y = np.empty_like(x)
        y[0] = x[0]
        if x.size > 1:
            y[1:], _ = lfilter([c], [1.0, -rho], x[1:], zi=[rho * x[0]])
        return y
    y, _ = lfilter([c], [1.0, -rho], x, zi=[rho * y_prev])
    return np.asarray(y)


def generate_archive(
    rng: np.random.Generator,
    structure: Structure | None,
    spans: list[tuple[int, int]] | None,
    probes: list[int] | None,
) -> tuple[F64, dict[int, F64], dict[int, F64]]:
    """One circular archive's block sums; saved seconds on ``spans``; saved probe windows."""
    blocks = np.empty((len(FUNCTIONALS), N_BLOCKS))
    saved = {i: np.empty(t - s) for i, (s, t) in enumerate(spans or [])}
    probe_x: dict[int, F64] = {}
    y_prev: float | None = None
    for d0 in range(0, ARCHIVE_DAYS, CHUNK_DAYS):
        nd = min(CHUNK_DAYS, ARCHIVE_DAYS - d0)
        c0, c1 = d0 * SECONDS_PER_DAY, (d0 + nd) * SECONDS_PER_DAY
        x = rng.standard_normal(c1 - c0)
        if structure is not None:
            if np.any(structure.rho_day[d0 : d0 + nd]):
                for j in range(nd):
                    seg = slice(j * SECONDS_PER_DAY, (j + 1) * SECONDS_PER_DAY)
                    x[seg] = _ar(x[seg], float(structure.rho_day[d0 + j]), y_prev)
                    y_prev = float(x[seg][-1])
            var = np.repeat(structure.var_day[d0 : d0 + nd], SECONDS_PER_DAY)
            if structure.diurnal is not None:
                var = var * np.tile(structure.diurnal, nd)
            for s, t in structure.bursts:
                if s < c1 and t > c0:
                    var[max(s, c0) - c0 : min(t, c1) - c0] *= 1.0 + BURST_EXCESS
            x *= np.sqrt(var)
            x += np.repeat(structure.mean_day[d0 : d0 + nd], SECONDS_PER_DAY)
        blocks[:, d0 * BLOCKS_PER_DAY : (d0 + nd) * BLOCKS_PER_DAY] = block_sums(x)
        for i, (s, t) in enumerate(spans or []):
            if s < c1 and t > c0:
                lo, hi = max(s, c0), min(t, c1)
                saved[i][lo - s : hi - s] = x[lo - c0 : hi - c0]
        for w in probes or []:
            s = w * STRIDE_SECONDS
            if c0 <= s and s + WINDOW_SECONDS <= c1:
                probe_x[w] = x[s - c0 : s - c0 + WINDOW_SECONDS].copy()
    return blocks, saved, probe_x


_NS_TABLE: F64 | None = None


def normal_scores(w: F64) -> F64:
    """Archive-wide normal scores of one statistic's window values.

    The positions are Hazen's, Φ⁻¹((r − ½)/n), which §6.6 states. (This said "van der Waerden",
    whose form is Φ⁻¹(r/(n + 1)); the ``scripts/`` round, chunk 2, lens 6, F4.)
    """
    global _NS_TABLE
    if _NS_TABLE is None or _NS_TABLE.size != w.size:
        _NS_TABLE = ndtri((np.arange(1, w.size + 1) - 0.5) / w.size)
    g = np.empty_like(w)
    g[np.argsort(w, kind="stable")] = _NS_TABLE
    return g


def set_statistics(g: F64, geo: Geometry, shifts_days: I64) -> tuple[F64, F64]:
    """T for the full and the central window sets, for each rigid calendar shift."""
    prefix = np.concatenate([[0.0], np.cumsum(g)])
    off = (shifts_days * BLOCKS_PER_DAY) % N_BLOCKS
    a = (geo.run_start[None, :] + off[:, None]) % N_BLOCKS
    e = a + geo.run_len[None, :]
    over = e > N_BLOCKS
    s = np.where(
        over,
        prefix[N_BLOCKS] - prefix[a] + prefix[np.where(over, e - N_BLOCKS, 0)],
        prefix[np.minimum(e, N_BLOCKS)] - prefix[a],
    )
    root_m = math.sqrt(geo.n_events)
    t_full = (s @ geo.run_weight) / root_m
    t_central = g[(geo.central[None, :] + off[:, None]) % N_BLOCKS].sum(axis=1) / root_m
    return t_full, t_central


def _pvalue(t_obs: float, t_null: F64, side: int) -> float:
    if side == 1:
        return float((1 + np.sum(t_null >= t_obs)) / (1 + t_null.size))
    return float((1 + np.sum(np.abs(t_null) >= abs(t_obs))) / (1 + t_null.size))


def window_statistics(blocks: F64) -> F64:
    """Standardised window statistics on the circular archive, shape ``(6, N_BLOCKS)``."""
    w = blocks + np.roll(blocks, -1, axis=1) + np.roll(blocks, -2, axis=1)
    return w / WINDOW_SD[:, None]


def archive_pvalues(blocks: F64, geo: Geometry) -> tuple[F64, F64]:
    """Observed T ``(6, 2)`` and p-values ``(6, 2, 4)``: statistic × choice × null."""
    w = window_statistics(blocks)
    t_out = np.empty((len(FUNCTIONALS), len(CHOICES)))
    p_out = np.empty((len(FUNCTIONALS), len(CHOICES), len(NULL_NAMES)))
    zero = np.zeros(1, dtype=np.int64)
    for k, side in enumerate(SIDES):
        g = normal_scores(w[k])
        obs = set_statistics(g, geo, zero)
        for c in range(len(CHOICES)):
            t_out[k, c] = obs[c][0]
            p_out[k, c, 3] = float(ndtr(-obs[c][0]) if side == 1 else 2 * ndtr(-abs(obs[c][0])))
        for n_i, name in enumerate(NULL_NAMES[:3]):
            null = set_statistics(g, geo, NULL_SHIFTS[name])
            for c in range(len(CHOICES)):
                p_out[k, c, n_i] = _pvalue(float(obs[c][0]), null[c], side)
    return t_out, p_out


def _probe_check(w: F64, probe_x: dict[int, F64]) -> float:
    """Worst gap between the block-sum statistics and the §5.1 feature readout on probe windows."""
    readout, _ = functional_readouts()
    worst = 0.0
    for i, x in probe_x.items():
        f = subpath_expected_signature(x, tau=TAU, depth=DEPTH)
        v = (readout @ f) * SUBPATHS_PER_WINDOW / WINDOW_SD
        worst = max(worst, float(np.abs(v - w[:, i]).max()))
    return worst


# ------------------------------------------------------------------------------ Part B


def effect_parameter(effect: str, size: float, t_eff: int) -> float:
    """Per-second magnitude putting ``size``·Z0 in the effect's optimal statistic over ``t_eff`` s."""
    budget = size * Z0
    if effect == "netvar":
        return budget * math.sqrt(2.0 / t_eff)
    if effect == "push":
        return budget / math.sqrt(t_eff)
    if effect == "temporal":
        return budget / math.sqrt(max(t_eff - 1, 1))
    if effect == "volatility":
        return budget * math.sqrt(24.0 / t_eff) / 3.0
    raise ValueError(effect)


def effect_segments(cell: CellB, geo: Geometry) -> list[tuple[int, int, float]]:
    """Piecewise-constant per-second parameter; overlapping events add."""
    marks: dict[int, list[float]] = {}
    cover: dict[int, int] = {}
    for e in range(geo.n_events):
        regions = geo.spread[e] if cell.profile == "spread" else [geo.concentrated[e]]
        p = effect_parameter(cell.effect, cell.size, sum(t - s for s, t in regions))
        for s, t in regions:
            marks.setdefault(s, []).append(p)
            marks.setdefault(t, []).append(-p)
            cover[s] = cover.get(s, 0) + 1
            cover[t] = cover.get(t, 0) - 1
    out: list[tuple[int, int, float]] = []
    level, depth = 0.0, 0
    keys = sorted(marks)
    for a, b in itertools.pairwise(keys):
        level += math.fsum(marks[a])
        depth += cover[a]
        if depth > 0:
            out.append((a, b, level))
    return out


def effect_spans(geo: Geometry) -> list[tuple[int, int]]:
    """Block-aligned seconds covering every effect region of both profiles."""
    regions = [r for rs in geo.spread for r in rs] + list(geo.concentrated)
    aligned = [
        ((s // STRIDE_SECONDS) * STRIDE_SECONDS, -(-t // STRIDE_SECONDS) * STRIDE_SECONDS)
        for s, t in regions
    ]
    return _merge(aligned)


def apply_effect(
    blocks: F64,
    cell: CellB,
    segments: list[tuple[int, int, float]],
    spans: list[tuple[int, int]],
    saved: dict[int, F64],
    rng: np.random.Generator,
    keep: bool,
) -> dict[int, F64]:
    """Overwrite the blocks of every span with the effect applied; optionally keep the series."""
    kept: dict[int, F64] = {}
    starts = np.array([s for s, _, _ in segments], dtype=np.int64)
    for i, (s0, s1) in enumerate(spans):
        x = saved[i].copy()
        lo = int(np.searchsorted(starts, s0, side="left"))
        y_prev: float | None = None
        last_end = -1
        for s, t, p in segments[lo:]:
            if s >= s1:
                break
            seg = slice(s - s0, t - s0)
            if cell.effect == "netvar":
                x[seg] *= math.sqrt(1.0 + p)
            elif cell.effect == "push":
                x[seg] += p
            elif cell.effect == "volatility":
                omega = math.sqrt(math.log1p(p))
                eta = omega * rng.standard_normal(t - s)
                x[seg] *= np.exp(0.5 * (eta - 0.5 * omega * omega))
            else:
                x[seg] = _ar(x[seg], p, y_prev if s == last_end else None)
                y_prev = float(x[seg][-1])
            last_end = t
        blocks[:, s0 // STRIDE_SECONDS : s1 // STRIDE_SECONDS] = block_sums(x)
        if keep:
            kept[i] = x
    return kept


_GEO: Geometry | None = None
_SPANS: list[tuple[int, int]] = []
_SEGMENTS: dict[str, list[tuple[int, int, float]]] = {}


def _part_b_rep(rep: int) -> tuple[int, F64, F64, float]:
    geo = _GEO
    assert geo is not None
    rng = np.random.default_rng(np.random.SeedSequence([SEED_ARCHIVE, 2, rep, 0]))
    base, saved, _ = generate_archive(rng, None, _SPANS, None)
    cells = cells_b()
    t_all = np.empty((1 + len(cells), len(FUNCTIONALS), len(CHOICES)))
    p_all = np.empty((1 + len(cells), len(FUNCTIONALS), len(CHOICES), len(NULL_NAMES)))
    t_all[0], p_all[0] = archive_pvalues(base, geo)
    worst = 0.0
    for ci, cell in enumerate(cells):
        blocks = base.copy()
        erng = np.random.default_rng(np.random.SeedSequence([SEED_ARCHIVE, 2, rep, 1, ci]))
        kept = apply_effect(
            blocks, cell, _SEGMENTS[cell.label], _SPANS, saved, erng, keep=(rep == 0)
        )
        t_all[1 + ci], p_all[1 + ci] = archive_pvalues(blocks, geo)
        if rep == 0:
            w = window_statistics(blocks)
            probes: dict[int, F64] = {}
            for i, (s0, s1) in enumerate(_SPANS):
                if s1 - s0 >= WINDOW_SECONDS and len(probes) < N_PROBES:
                    wi = s0 // STRIDE_SECONDS
                    probes[wi] = kept[i][:WINDOW_SECONDS]
            worst = max(worst, _probe_check(w, probes))
    return rep, t_all, p_all, worst


# ------------------------------------------------------------------------------ Part C


def _part_c_rep(job: tuple[int, int]) -> tuple[int, F64, F64, float]:
    model_index, rep = job
    geo = _GEO
    assert geo is not None
    rng = np.random.default_rng(np.random.SeedSequence([SEED_ARCHIVE, 3, model_index, rep, 0]))
    srng = np.random.default_rng(np.random.SeedSequence([SEED_ARCHIVE, 3, model_index, rep, 1]))
    model = MODELS_C[model_index]
    built = build_structure(model, srng)
    trivial = not (model.era or model.diurnal or model.weekly or model.seasonal or model.bursts)
    structure = None if trivial else built
    probes = None
    if rep == 0:
        per_chunk = CHUNK_DAYS * BLOCKS_PER_DAY
        probes = [int(c * per_chunk + 7) for c in srng.choice(ARCHIVE_DAYS // CHUNK_DAYS, N_PROBES)]
    blocks, _, probe_x = generate_archive(rng, structure, None, probes)
    t, p = archive_pvalues(blocks, geo)
    worst = _probe_check(window_statistics(blocks), probe_x) if probe_x else 0.0
    return rep, t, p, worst


# ------------------------------------------------------------------------------ driver


def cmd_run(args: argparse.Namespace) -> int:
    """Run one array task."""
    global _GEO, _SPANS, _SEGMENTS
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    task = int(args.task)
    t0 = time.time()
    meta: dict[str, Any] = {"task": task, "workers": args.workers}
    if task == 0:
        meta.update(run_part_a(out, args.workers, int(args.n_a)))
    else:
        calendar = load_calendar(Path(args.calendar), check=not args.smoke)
        _GEO = build_geometry(calendar)
        _SPANS = effect_spans(_GEO)
        _SEGMENTS = {c.label: effect_segments(c, _GEO) for c in cells_b()}
        meta["n_events"] = _GEO.n_events
        meta["windows_per_event_median"] = float(np.median(_GEO.windows_per_event))
        ctx = mp.get_context("fork")
        if task <= B_TASKS:
            per = int(args.reps) if args.reps else R_B // B_TASKS
            reps = list(range((task - 1) * per, task * per))
            ts, ps, worst = {}, {}, 0.0
            with ctx.Pool(args.workers) as pool:
                for k, (rep, t, p, w) in enumerate(pool.imap_unordered(_part_b_rep, reps), 1):
                    ts[rep], ps[rep], worst = t, p, max(worst, w)
                    print(
                        f"  part B rep {rep} done ({k}/{len(reps)}) [{time.time() - t0:.0f}s]",
                        flush=True,
                    )
            order = sorted(ts)
            np.savez_compressed(
                out / f"task_{task:02d}.npz",
                reps=np.asarray(order),
                t=np.stack([ts[r] for r in order]),
                p=np.stack([ps[r] for r in order]),
            )
            meta["probe_max_abs_gap"] = worst
        else:
            mi = task - 1 - B_TASKS
            n_reps = int(args.reps) if args.reps else R_C
            ts, ps, worst = {}, {}, 0.0
            with ctx.Pool(args.workers) as pool:
                jobs = [(mi, r) for r in range(n_reps)]
                for k, (rep, t, p, w) in enumerate(pool.imap_unordered(_part_c_rep, jobs), 1):
                    ts[rep], ps[rep], worst = t, p, max(worst, w)
                    if k % 50 == 0 or k == n_reps:
                        print(
                            f"  part C {MODELS_C[mi].label} {k}/{n_reps} [{time.time() - t0:.0f}s]",
                            flush=True,
                        )
            order = sorted(ts)
            np.savez_compressed(
                out / f"task_{task:02d}.npz",
                reps=np.asarray(order),
                t=np.stack([ts[r] for r in order]),
                p=np.stack([ps[r] for r in order]),
            )
            meta["model"] = MODELS_C[mi].label
            meta["probe_max_abs_gap"] = worst
        if meta.get("probe_max_abs_gap", 0.0) > 1e-8:
            (out / f"task_{task:02d}.json").write_text(json.dumps(meta, indent=1))
            raise SystemExit(f"FATAL: probe windows disagree with the feature readout: {meta}")
    meta["seconds"] = round(time.time() - t0, 1)
    (out / f"task_{task:02d}.json").write_text(json.dumps(meta, indent=1))
    print(f"task {task} done in {meta['seconds']}s", flush=True)
    return 0


# ------------------------------------------------------------------------------ evaluate


def _dprime(ev: F64, null: F64) -> tuple[float, float]:
    d = (ev.mean() - null.mean()) / null.std()
    se = math.sqrt(ev.var() / null.var() / ev.size + 1.0 / null.size)
    return float(d), float(se)


def _reject(p: F64, names: tuple[str, ...], alpha: float) -> npt.NDArray[np.bool_]:
    """Bonferroni battery decision; ``p`` has the statistic axis at −3 (…, stat, choice, null)."""
    idx = [FUNCTIONALS.index(n) for n in names]
    level = alpha / len(names)
    return np.any(p[..., idx, :, :] <= level, axis=-3)


def evaluate_part_a(out: Path) -> dict[str, Any]:
    """d′ of each statistic in each Part-A cell, feature path and network-form law."""
    data = np.load(out / "task_00.npz")
    res: dict[str, Any] = {}
    matched = {"push": 0, "corr": 1, "varinfl": 1, "vol": 3, "temporal": 4}
    for path in ("feature", "network_form"):
        null = data[f"{path}/null"]
        rows = {}
        for cell in cells_a()[1:]:
            ev = data[f"{path}/{cell.label}"]
            ds = [_dprime(ev[:, k], null[:, k]) for k in range(len(FUNCTIONALS))]
            row: dict[str, Any] = {
                n: {"d": d, "se": s} for n, (d, s) in zip(FUNCTIONALS, ds, strict=True)
            }
            if cell.kind in matched and cell.multiple:
                row["efficiency_matched"] = ds[matched[cell.kind]][0] / (Z0 * cell.multiple)
            rows[cell.label] = row
        res[path] = rows
    print("\nPart A: per-window d' (null-SD units), through the 5.1 feature")
    print(f"{'cell':<14}" + "".join(f"{n:>9}" for n in FUNCTIONALS) + "   matched eff.")
    for label, row in res["feature"].items():
        eff = row.get("efficiency_matched")
        print(
            f"{label:<14}"
            + "".join(f"{row[n]['d']:+9.3f}" for n in FUNCTIONALS)
            + (f"   {eff:.3f}" if eff is not None else "")
        )
    gap = max(
        abs(res["feature"][c][n]["d"] - res["network_form"][c][n]["d"])
        / math.hypot(res["feature"][c][n]["se"], res["network_form"][c][n]["se"])
        for c in res["feature"]
        for n in FUNCTIONALS
    )
    res["network_form_max_gap_in_se"] = gap
    print(f"network-form law vs generator: largest d' gap {gap:.2f} SE")
    return res


def evaluate_part_b(out: Path) -> dict[str, Any]:
    """Power of each battery and statistic in each Part-B cell."""
    ps, ts = [], []
    for task in range(1, 1 + B_TASKS):
        f = out / f"task_{task:02d}.npz"
        if f.exists():
            d = np.load(f)
            ps.append(d["p"])
            ts.append(d["t"])
    p, t = np.concatenate(ps), np.concatenate(ts)
    labels = ["null"] + [c.label for c in cells_b()]
    res: dict[str, Any] = {"replicates": int(p.shape[0]), "cells": {}}
    for ci, label in enumerate(labels):
        cell: dict[str, Any] = {"mean_T": {}}
        for k, n in enumerate(FUNCTIONALS):
            cell["mean_T"][n] = {c: float(t[:, ci, k, j].mean()) for j, c in enumerate(CHOICES)}
        for alpha in ALPHAS:
            for name, members in {**BATTERIES, **{n: (n,) for n in FUNCTIONALS}}.items():
                rej = _reject(p[:, ci], members, alpha)  # (rep, choice, null)
                cell[f"{name}@{alpha}"] = {
                    c: {nn: float(rej[:, j, m].mean()) for m, nn in enumerate(NULL_NAMES)}
                    for j, c in enumerate(CHOICES)
                }
        res["cells"][label] = cell
    print(f"\nPart B — power at p < 0.01, day-shift null ({res['replicates']} replicates)")
    print(f"{'cell':<32}{'choice':<9}" + "".join(f"{n:>7}" for n in (*BATTERIES, *FUNCTIONALS)))
    for label in labels:
        for c in CHOICES:
            vals = [res["cells"][label][f"{n}@0.01"][c]["day"] for n in (*BATTERIES, *FUNCTIONALS)]
            print(f"{label:<32}{c:<9}" + "".join(f"{v:7.3f}" for v in vals))
    return res


def evaluate_part_c(out: Path) -> dict[str, Any]:
    """Type-I error of each battery and statistic under each non-stationary model and null."""
    from scipy.stats import kstest

    res: dict[str, Any] = {}
    for mi, model in enumerate(MODELS_C):
        f = out / f"task_{1 + B_TASKS + mi:02d}.npz"
        if not f.exists():
            continue
        p = np.load(f)["p"]  # (rep, stat, choice, null)
        row: dict[str, Any] = {"replicates": int(p.shape[0])}
        for alpha in ALPHAS:
            for name, members in {**BATTERIES, **{n: (n,) for n in FUNCTIONALS}}.items():
                rej = _reject(p, members, alpha)
                row[f"{name}@{alpha}"] = {
                    c: {nn: float(rej[:, j, m].mean()) for m, nn in enumerate(NULL_NAMES)}
                    for j, c in enumerate(CHOICES)
                }
        row["ks_p"] = {
            n: {
                c: {
                    nn: float(kstest(p[:, k, j, m], "uniform").pvalue)
                    for m, nn in enumerate(NULL_NAMES)
                }
                for j, c in enumerate(CHOICES)
            }
            for k, n in enumerate(FUNCTIONALS)
        }
        res[model.label] = row
    print("\nPart C: Type-I at alpha = 0.01, full window sets (day / week / local / naive)")
    print(f"{'model':<15}" + "".join(f"{n:>26}" for n in ("T2", "H2", "H1", "L1")))
    for label, row in res.items():
        cells = []
        for n in ("T2", "H2", "H1", "L1"):
            v = row[f"{n}@0.01"]["full"]
            cells.append("/".join(f"{v[nn]:.3f}" for nn in NULL_NAMES))
        print(f"{label:<15}" + "".join(f"{c:>26}" for c in cells))
    return res


def cmd_evaluate(args: argparse.Namespace) -> int:
    """Aggregate every task's output into ``evaluation.json`` and print the tables."""
    out = Path(args.out)
    res: dict[str, Any] = {}
    if (out / "task_00.npz").exists():
        res["part_a"] = evaluate_part_a(out)
    if (out / "task_01.npz").exists():
        res["part_b"] = evaluate_part_b(out)
    res["part_c"] = evaluate_part_c(out)
    res["tasks"] = {f.stem: json.loads(f.read_text()) for f in sorted(out.glob("task_*.json"))}
    (out / "evaluation.json").write_text(json.dumps(res, indent=1))
    print(f"wrote {out / 'evaluation.json'}")
    return 0


def main() -> int:
    """Dispatch."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    ca = sub.add_parser("calendar")
    ca.add_argument("--html", required=True)
    ca.add_argument("--out", required=True)
    ru = sub.add_parser("run")
    ru.add_argument("--task", type=int, required=True)
    ru.add_argument("--calendar", default="")
    ru.add_argument("--out", required=True)
    ru.add_argument("--workers", type=int, default=12)
    ru.add_argument("--n-a", type=int, default=N_A, help="smoke runs only")
    ru.add_argument("--reps", type=int, default=0, help="smoke runs only")
    ru.add_argument("--smoke", action="store_true", help="skip the calendar pin (smoke only)")
    ev = sub.add_parser("evaluate")
    ev.add_argument("--out", required=True)
    args = parser.parse_args()
    return {"calendar": cmd_calendar, "run": cmd_run, "evaluate": cmd_evaluate}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
