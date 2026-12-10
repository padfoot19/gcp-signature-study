"""§6.6's scan on windows with few complete sub-paths, stage 1: the score against the share.

Amendment 2026-11-11 (fourth entry) made §5.1's feature the mean over a window's complete sub-paths
(a reporting egg in every second), and §6.6 leaves unscored only a window with none. A window that
keeps a few is scored on a noisier feature. This driver measures how the production score and the
normal score the enrichment test reads move with a window's share of complete sub-paths, on null
archives of the main set's geometry with whole-second outages. The design, the seed and the readouts
are fixed in ``docs/preregistration_design_notes.md`` 2026-11-13, before any replicate. Lock-in
reminder 27.

Each archive's features are built through the exact 44-dimensional span of
:mod:`gcpsig.controls.phase4_knn_archives`, a window's coordinates being the mean over its complete
sub-paths (``tests/controls/runners/test_phase4_partial_windows_driver.py`` pins that mean to
production's :func:`gcpsig.paths.features.window_feature`). The score is the production kNN-Mean on
the variance norm fitted on the 10% holdout, with featureless holdout windows left out of the
corpus as :func:`gcpsig.anomaly.scan.fit_holdout_scorer` leaves them; the normal scores are
:func:`gcpsig.anomaly.enrichment.build_aggregate_score_field`'s.

Usage::

    python scripts/study1_phase4_partial_windows.py task --index R --out DIR
    python scripts/study1_phase4_partial_windows.py compose --records DIR --out FILE

References
----------
- ``docs/preregistration_design_notes.md`` 2026-11-13 (this design).
- ``docs/pre_registration.md`` §6.6; ``docs/amendments.md`` 2026-11-11 (fourth entry).
- Shao et al. (2023), SigMahaKNN; Angiulli & Pizzuti (2002), kNN-Mean.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from gcpsig.anomaly.enrichment import (
    AggregateScoreField,
    EventWindow,
    aggregate_enrichment,
    aggregate_event_arms,
    build_aggregate_score_field,
    cross_day_structure,
)
from gcpsig.anomaly.scan import STRIDE_SECONDS, WINDOW_SECONDS
from gcpsig.config import MAIN_SET
from gcpsig.controls.phase4_control_run import (
    MAIN_SET_DAYS,
    load_main_set_calendar,
    run_provenance,
    start_state,
    unmoved,
)
from gcpsig.controls.phase4_fields import ControlGrid, production_keep_mask, score_frame
from gcpsig.controls.phase4_knn_archives import (
    BLOCKS_PER_WINDOW,
    CHUNK_DAYS,
    DEPTH,
    SUBPATHS_PER_BLOCK,
    SUBPATHS_PER_WINDOW,
    TAU,
    knn_scores,
    whitener,
)
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners.event_set_calibration import wilson_ci
from gcpsig.paths.polynomial_feature import feature_span, monomial_exponents

SEED: Final[int] = 2026111301
N_ARCHIVES: Final[int] = 3
N_EPISODES: Final[int] = 3_000
#: Episode durations, log-uniform between these, in whole seconds.
DURATION_RANGE: Final[tuple[int, int]] = (3, 4 * 3600)
#: Share bins, lower edges inclusive; the first is the complete windows.
BIN_EDGES: Final[tuple[float, ...]] = (1.0, 0.9, 2.0 / 3.0, 0.5, 1.0 / 3.0, 0.1, 0.0)
BIN_NAMES: Final[tuple[str, ...]] = (
    "1",
    "[0.9, 1)",
    "[2/3, 0.9)",
    "[0.5, 2/3)",
    "[1/3, 0.5)",
    "[0.1, 1/3)",
    "(0, 0.1)",
)
TOP_1: Final[float] = 2.3263478740408408
TOP_01: Final[float] = 3.090232306167813
SECONDS_PER_DAY: Final[int] = 86_400
#: Scored windows a chunk; the archives' own chunk (``phase4_knn_archives._WINDOW_CHUNK``).
_SCORE_CHUNK: Final[int] = 65_536

F64 = npt.NDArray[np.float64]
I64 = npt.NDArray[np.int64]


@dataclass(frozen=True)
class Geometry:
    """An archive's span. The default is stage 1's, the main set before amendment 2026-11-15."""

    start: str = "2000-01-01"
    n_days: int = 5_479
    n_episodes: int = N_EPISODES

    def grid(self) -> ControlGrid:
        """Return the control grid of this span."""
        start = datetime.fromisoformat(self.start).replace(tzinfo=timezone.utc)
        return ControlGrid(start=start, n_days=self.n_days)


#: Stage 1's span as its records hold it: the main set before amendment 2026-11-15, 2000–2014 on
#: 5,479 days (``docs/phase4_diagnostics.md`` 2026-11-13). A re-compose of its records reads it.
STAGE1_GEOMETRY: Final[Geometry] = Geometry()
#: Stage 2's span: the main set since amendment 2026-11-15, 2000–2015 on 5,844 days, the span the
#: re-registered calendar (465 accepted events) sits on. The owner re-pointed stage 2 at it on
#: 2026-11-15; pack 0's 72 records, run on the 445-event calendar and 5,479 days (job 1554598),
#: carry the old geometry in their design record, so compose refuses them.
STAGE2_GEOMETRY: Final[Geometry] = Geometry(start=MAIN_SET[0].isoformat(), n_days=MAIN_SET_DAYS)


def design_record(geometry: Geometry, n_archives: int, *, seed: int = SEED) -> dict[str, Any]:
    """Return the design a record must carry to be composed with the others."""
    return {
        "geometry": asdict(geometry),
        "duration_range": list(DURATION_RANGE),
        "bins": list(BIN_NAMES),
        "n_archives": n_archives,
        "seed": seed,
    }


def draw_episodes(rng: np.random.Generator, n_seconds: int, n_episodes: int) -> tuple[I64, I64]:
    """Return the episodes' ``(starts, ends)``, half-open, in seconds from the span's start."""
    lo, hi = DURATION_RANGE
    starts = rng.integers(0, n_seconds, size=n_episodes)
    durations = np.rint(np.exp(rng.uniform(math.log(lo), math.log(hi), size=n_episodes)))
    ends = np.minimum(starts + durations.astype(np.int64), n_seconds)
    order = np.argsort(starts)
    return starts[order].astype(np.int64), ends[order].astype(np.int64)


def reported_mask(c0: int, c1: int, starts: I64, ends: I64) -> npt.NDArray[np.bool_]:
    """Whether each second in ``[c0, c1)`` has a reporting egg: ``False`` inside an episode."""
    out = np.ones(c1 - c0, dtype=bool)
    overlap = (starts < c1) & (ends > c0)
    for a, b in zip(starts[overlap], ends[overlap], strict=True):
        out[max(int(a), c0) - c0 : min(int(b), c1) - c0] = False
    return out


def masked_block_sums(x: F64, reported: npt.NDArray[np.bool_]) -> tuple[F64, I64]:
    """Per-300-s block sums of the 55 non-constant monomials over complete sub-paths, and counts.

    A sub-path is complete when each of its three seconds is reported. Returns ``(sums, counts)``,
    ``(blocks, 55)`` and ``(blocks,)``.

    Raises
    ------
    ValueError
        If ``x`` and ``reported`` differ in length or are not a whole number of blocks.
    """
    if x.shape != reported.shape or x.size % (TAU * SUBPATHS_PER_BLOCK):
        raise ValueError(f"series of {x.size} seconds and a mask of {reported.size} do not tile")
    complete = reported.reshape(-1, TAU).all(axis=1)
    a, b, c = x[0::3], x[1::3], x[2::3]
    powers = []
    for v in (a, b, c):
        p = [np.ones_like(v), v, v * v]
        p += [p[2] * p[1], p[2] * p[2], p[2] * p[2] * p[1]]
        powers.append(p)
    pa, pb, pc = powers
    weight = complete.astype(np.float64)
    cols = [
        (pa[i] * pb[j] * pc[k] * weight).reshape(-1, SUBPATHS_PER_BLOCK).sum(axis=1)
        for (i, j, k) in monomial_exponents(DEPTH)[1:]
    ]
    counts = complete.reshape(-1, SUBPATHS_PER_BLOCK).sum(axis=1).astype(np.int64)
    return np.stack(cols, axis=1), counts


def masked_window_z(block_z: F64, counts: I64, idx: I64) -> tuple[F64, I64]:
    """Span coordinates of windows ``idx`` as the mean over their complete sub-paths, and counts."""
    total = block_z[idx]
    n = counts[idx]
    for offset in range(1, BLOCKS_PER_WINDOW):
        total = total + block_z[idx + offset]
        n = n + counts[idx + offset]
    with np.errstate(invalid="ignore", divide="ignore"):
        out: F64 = total / n[:, None]
    return out, n


def simulate_archive(
    geometry: Geometry,
    rng: np.random.Generator,
    episodes: tuple[I64, I64] | None = None,
) -> tuple[F64, I64]:
    """Every 300-s block's span coordinates (summed over complete sub-paths) and its count.

    ``episodes`` are the outages as ``(starts, ends)``; without them stage 1's are drawn from
    ``rng`` first, as stage 1 drew them.
    """
    grid = geometry.grid()
    span = feature_span()
    n_seconds = grid.n_days * SECONDS_PER_DAY
    starts, ends = (
        draw_episodes(rng, n_seconds, geometry.n_episodes) if episodes is None else episodes
    )
    per_day = SECONDS_PER_DAY // (TAU * SUBPATHS_PER_BLOCK)
    block_z = np.empty((grid.n_windows, span.projection.shape[1]))
    counts = np.empty(grid.n_windows, dtype=np.int64)
    for d0 in range(0, grid.n_days, CHUNK_DAYS):
        nd = min(CHUNK_DAYS, grid.n_days - d0)
        c0, c1 = d0 * SECONDS_PER_DAY, (d0 + nd) * SECONDS_PER_DAY
        x = rng.standard_normal(c1 - c0)
        sums, n = masked_block_sums(x, reported_mask(c0, c1, starts, ends))
        block_z[d0 * per_day : (d0 + nd) * per_day] = sums @ span.projection
        counts[d0 * per_day : (d0 + nd) * per_day] = n
    return block_z, counts


def bin_of(share: F64) -> npt.NDArray[np.int64]:
    """Each share's bin index in :data:`BIN_NAMES`; complete windows are bin 0."""
    out = np.full(share.shape, len(BIN_NAMES) - 1, dtype=np.int64)
    out[share >= 1.0] = 0
    for i in range(1, len(BIN_EDGES) - 1):
        out[(share >= BIN_EDGES[i]) & (share < BIN_EDGES[i - 1])] = i
    return out


def run_archive(r: int, *, geometry: Geometry, seed: int = SEED) -> dict[str, Any]:
    """Score archive ``r`` and return its readouts by share bin."""
    clock = time.perf_counter()
    rng = np.random.default_rng(np.random.SeedSequence(seed, spawn_key=(r,)))
    grid = geometry.grid()
    block_z, counts = simulate_archive(geometry, rng)
    keep = production_keep_mask(grid.n_windows, rng)
    n_fit = grid.n_windows - (BLOCKS_PER_WINDOW - 1)
    fit = np.arange(n_fit, dtype=np.int64)
    # Each window's complete sub-paths, from the block counts alone; its coordinates are computed
    # only where read, the holdout's once and the scored windows a chunk at a time, so an archive
    # holds no (windows × 44) array but the blocks' (the first run held three and was stopped for
    # memory on the workstation, 2026-11-13).
    n_all = sum((counts[fit + o] for o in range(1, BLOCKS_PER_WINDOW)), start=counts[fit].copy())
    has_feature = np.zeros(grid.n_windows, dtype=bool)
    has_feature[:n_fit] = n_all > 0
    holdout = fit[~keep[:n_fit] & has_feature[:n_fit]]
    mu, w, corpus = whitener(masked_window_z(block_z, counts, holdout)[0])
    scored_mask = keep & has_feature
    scored = np.flatnonzero(scored_mask).astype(np.int64)
    scores = np.full(grid.n_windows, np.nan)
    for c in range(0, scored.size, _SCORE_CHUNK):
        part = scored[c : c + _SCORE_CHUNK]
        scores[part] = knn_scores((masked_window_z(block_z, counts, part)[0] - mu) @ w, corpus)
    field = build_aggregate_score_field(
        score_frame(grid, scores, scored_mask), start_date=grid.start, end_date=grid.end
    )
    normal = np.asarray(field.values, dtype=np.float64)[scored]
    share = n_all[scored] / SUBPATHS_PER_WINDOW
    bins = bin_of(share)
    raw = scores[scored]
    complete_median = float(np.median(raw[bins == 0]))
    by_bin: dict[str, dict[str, float | int]] = {}
    for i, name in enumerate(BIN_NAMES):
        sel = bins == i
        k = int(sel.sum())
        by_bin[name] = {
            "n": k,
            "mean_normal": float(normal[sel].mean()) if k else math.nan,
            "top_1": float(np.mean(normal[sel] >= TOP_1)) if k else math.nan,
            "top_01": float(np.mean(normal[sel] >= TOP_01)) if k else math.nan,
            "median_score_ratio": float(np.median(raw[sel]) / complete_median) if k else math.nan,
        }
    # The control: complete windows that overlap a partial one.
    partial_positions = scored[bins > 0]
    near = np.zeros(grid.n_windows, dtype=bool)
    for offset in range(-(BLOCKS_PER_WINDOW - 1), BLOCKS_PER_WINDOW):
        idx = partial_positions + offset
        near[idx[(idx >= 0) & (idx < grid.n_windows)]] = True
    control = near[scored] & (bins == 0)
    return {
        "r": r,
        "by_bin": by_bin,
        "neighbours_of_partial": {
            "n": int(control.sum()),
            "mean_normal": float(normal[control].mean()) if control.any() else math.nan,
            "top_1": float(np.mean(normal[control] >= TOP_1)) if control.any() else math.nan,
        },
        "n_scored": int(scored.size),
        "n_unscored_no_feature": int(np.sum(keep[:n_fit] & ~has_feature[:n_fit])),
        "corpus_size": int(holdout.size),
        "corpus_partial": int(np.sum(n_all[holdout] < SUBPATHS_PER_WINDOW)),
        "seconds": time.perf_counter() - clock,
    }


def record_name(r: int) -> str:
    """Archive ``r``'s record's file stem."""
    return f"archive_{r:02d}"


def compose(
    records: Path, *, geometry: Geometry = STAGE1_GEOMETRY, n: int = N_ARCHIVES
) -> dict[str, Any]:
    """Pool the archives' readouts, weighting each bin by its window count.

    Raises
    ------
    ValueError
        If an archive has no record, a record holds another design or archive, or the records name
        more than one commit.
    """
    expected = design_record(geometry, n)
    rows, commits = [], set()
    for r in range(n):
        path = records / f"{record_name(r)}.json"
        if not path.exists():
            raise ValueError(f"archive {r} has no record")
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc.get("design") != expected or doc.get("archive", {}).get("r") != r:
            raise ValueError(f"{path.name} ran under another design or holds another archive")
        rows.append(doc["archive"])
        commits.add((doc.get("provenance") or {}).get("git_head"))
    if len(commits) != 1 or None in commits:
        raise ValueError(f"the records name commits {sorted(map(str, commits))}, not one")
    pooled: dict[str, dict[str, float | int]] = {}
    for name in BIN_NAMES:
        cells = [row["by_bin"][name] for row in rows if row["by_bin"][name]["n"]]
        total = sum(int(c["n"]) for c in cells)
        pooled[name] = {"n": total}
        for key in ("mean_normal", "top_1", "top_01", "median_score_ratio"):
            pooled[name][key] = (
                sum(float(c[key]) * int(c["n"]) for c in cells) / total if total else math.nan
            )
    return {"commit": commits.pop(), "design": expected, "archives": rows, "pooled": pooled}


# ---------------------------------------------------------------------------------------- stage 2
# What partial windows do to the enrichment test, and which floor removes it
# (docs/preregistration_design_notes.md 2026-11-13, stage 2).

SEED2: Final[int] = 2026111302
N_PER_MODEL: Final[int] = 250
MODELS: Final[tuple[str, ...]] = ("A", "B", "C0.5", "C2")
#: Coincident episodes: one in this share of the headline set's ``full``-rule window positions.
COINCIDENT_SHARE: Final[dict[str, float]] = {"C0.5": 0.005, "C2": 0.02}
COINCIDENT_DURATION: Final[tuple[int, int]] = (3, 600)
#: (name, minimum share of complete sub-paths a scored window keeps); "none" is the current rule.
FLOORS: Final[tuple[tuple[str, float], ...]] = (
    ("none", 0.0),
    ("1/3", 1.0 / 3.0),
    ("1/2", 0.5),
    ("2/3", 2.0 / 3.0),
    ("0.9", 0.9),
    ("1", 1.0),
)
#: A floor holds under a model when both rules' mean T is at most this.
HOLD: Final[float] = 0.15
EPISODES_PER_ARCHIVE: Final[int] = 3_000


def floor_count(share: float) -> int:
    """Return the fewest complete sub-paths a window keeps under a floor: at least one."""
    return max(1, math.ceil(share * SUBPATHS_PER_WINDOW - 1e-9))


def headline_positions(grid: ControlGrid, headline: list[EventWindow]) -> I64:
    """Return the distinct grid positions whose window overlaps a headline event's interval.

    The ``full`` rule's windows, by the arithmetic of ``enrichment._event_grid_indices``: window
    ``w`` covers ``[w * stride, w * stride + window)`` and overlaps ``[s, t)`` iff
    ``w * stride < t`` and ``w * stride + window > s``.
    """
    origin = int(pd.Timestamp(grid.start).value // 1_000_000_000)
    parts = []
    for ew in headline:
        s_ = int(ew.start.value // 1_000_000_000) - origin
        t_ = int(ew.end.value // 1_000_000_000) - origin
        lo = max(0, (s_ - WINDOW_SECONDS) // STRIDE_SECONDS + 1)
        hi = min(grid.n_windows - 1, (t_ - 1) // STRIDE_SECONDS)
        if lo <= hi:
            parts.append(np.arange(lo, hi + 1, dtype=np.int64))
    if not parts:
        return np.empty(0, dtype=np.int64)
    return np.unique(np.concatenate(parts))


def year_starts(grid: ControlGrid) -> list[tuple[int, int, int]]:
    """Return ``(year, first second, end second)`` for each calendar year the span touches."""
    out = []
    year = grid.start.year
    while True:
        a = datetime(year, 1, 1, tzinfo=timezone.utc)
        b = datetime(year + 1, 1, 1, tzinfo=timezone.utc)
        lo = max(0, int((a - grid.start).total_seconds()))
        hi = min(grid.n_days * SECONDS_PER_DAY, int((b - grid.start).total_seconds()))
        if lo >= grid.n_days * SECONDS_PER_DAY:
            break
        if hi > lo:
            out.append((year, lo, hi))
        year += 1
    return out


def model_episodes(
    model: str,
    rng: np.random.Generator,
    grid: ControlGrid,
    headline: list[EventWindow],
    positions: I64,
) -> tuple[I64, I64]:
    """Return a model's outage episodes, ``(starts, ends)`` in seconds from the span's start.

    Raises
    ------
    ValueError
        For an unknown model.
    """
    n_seconds = grid.n_days * SECONDS_PER_DAY
    if model == "A" or model in COINCIDENT_SHARE:
        starts, ends = draw_episodes(rng, n_seconds, EPISODES_PER_ARCHIVE)
    elif model == "B":
        years = year_starts(grid)
        counts = {y: 0 for y, _, _ in years}
        for ew in headline:
            if ew.start.year in counts:
                counts[ew.start.year] += 1
        weight = np.array([counts[y] for y, _, _ in years], dtype=np.float64)
        pick = rng.choice(len(years), size=EPISODES_PER_ARCHIVE, p=weight / weight.sum())
        lo = np.array([years[i][1] for i in pick])
        hi = np.array([years[i][2] for i in pick])
        starts = lo + np.floor(rng.random(EPISODES_PER_ARCHIVE) * (hi - lo)).astype(np.int64)
        lo_d, hi_d = DURATION_RANGE
        durations = np.rint(
            np.exp(rng.uniform(math.log(lo_d), math.log(hi_d), size=EPISODES_PER_ARCHIVE))
        )
        ends = np.minimum(starts + durations.astype(np.int64), n_seconds)
    else:
        raise ValueError(f"unknown outage model {model!r}")
    if model in COINCIDENT_SHARE:
        k = round(COINCIDENT_SHARE[model] * positions.size)
        chosen = rng.choice(positions, size=k, replace=False)
        lo_c, hi_c = COINCIDENT_DURATION
        durations = np.rint(np.exp(rng.uniform(math.log(lo_c), math.log(hi_c), size=k)))
        offsets = np.floor(rng.random(k) * WINDOW_SECONDS).astype(np.int64)
        c_starts = chosen * STRIDE_SECONDS + offsets
        c_ends = np.minimum(
            np.minimum(
                c_starts + durations.astype(np.int64), chosen * STRIDE_SECONDS + WINDOW_SECONDS
            ),
            n_seconds,
        )
        starts = np.concatenate([starts, c_starts])
        ends = np.concatenate([ends, c_ends])
    order = np.argsort(starts)
    return starts[order].astype(np.int64), ends[order].astype(np.int64)


def floor_field(
    grid: ControlGrid,
    block_z: F64,
    counts: I64,
    keep: npt.NDArray[np.bool_],
    minimum: int,
) -> AggregateScoreField:
    """Score an archive under a floor: windows below ``minimum`` complete sub-paths are featureless.

    They are not scored and leave the holdout corpus, so the variance norm is refitted on the
    corpus that remains and every kept window is re-scored.
    """
    n_fit = grid.n_windows - (BLOCKS_PER_WINDOW - 1)
    fit = np.arange(n_fit, dtype=np.int64)
    n_all = sum((counts[fit + o] for o in range(1, BLOCKS_PER_WINDOW)), start=counts[fit].copy())
    has = np.zeros(grid.n_windows, dtype=bool)
    has[:n_fit] = n_all >= minimum
    holdout = fit[~keep[:n_fit] & has[:n_fit]]
    mu, w, corpus = whitener(masked_window_z(block_z, counts, holdout)[0])
    scored_mask = keep & has
    scored = np.flatnonzero(scored_mask).astype(np.int64)
    scores = np.full(grid.n_windows, np.nan)
    for c in range(0, scored.size, _SCORE_CHUNK):
        part = scored[c : c + _SCORE_CHUNK]
        scores[part] = knn_scores((masked_window_z(block_z, counts, part)[0] - mu) @ w, corpus)
    return build_aggregate_score_field(
        score_frame(grid, scores, scored_mask), start_date=grid.start, end_date=grid.end
    )


def run_stage2_archive(
    model: str,
    r: int,
    *,
    events: list[EventWindow],
    geometry: Geometry,
    seed: int = SEED2,
) -> dict[str, Any]:
    """Run model ``model``'s archive ``r`` under every floor; return its readouts."""
    clock = time.perf_counter()
    m = MODELS.index(model)
    rng = np.random.default_rng(np.random.SeedSequence(seed, spawn_key=(m, r)))
    grid = geometry.grid()
    headline = list(aggregate_event_arms(events).headline)
    positions = headline_positions(grid, headline)
    episodes = model_episodes(model, rng, grid, headline, positions)
    block_z, counts = simulate_archive(geometry, rng, episodes=episodes)
    keep = production_keep_mask(grid.n_windows, rng)
    n_fit = grid.n_windows - (BLOCKS_PER_WINDOW - 1)
    fit_positions = positions[positions < n_fit]
    n_at = sum(
        (counts[fit_positions + o] for o in range(1, BLOCKS_PER_WINDOW)),
        start=counts[fit_positions].copy(),
    )
    partial = (n_at > 0) & (n_at < SUBPATHS_PER_WINDOW)
    out: dict[str, Any] = {
        "model": model,
        "r": r,
        "n_headline_positions": int(positions.size),
        "headline_partial_share": float(partial.mean()) if partial.size else 0.0,
        "floors": {},
    }
    for name, share in FLOORS:
        field = floor_field(grid, block_z, counts, keep, floor_count(share))
        result = aggregate_enrichment(field, headline)
        q = cross_day_structure(field)
        out["floors"][name] = {
            "p": float(result.p_value),
            "t_full": float(result.full.statistic),
            "t_central": float(result.central.statistic),
            "q": None if q is None else float(q),
            "n_scored": int(field.n_windows_scored),
            "n_headline_scored": int(np.sum(field.present[positions])),
        }
    out["seconds"] = time.perf_counter() - clock
    return out


def stage2_design_record(
    geometry: Geometry, n_per_model: int, *, seed: int = SEED2
) -> dict[str, Any]:
    """Return the design a stage-2 record must carry to be composed with the others."""
    return {
        "geometry": asdict(geometry),
        "models": list(MODELS),
        "coincident_share": COINCIDENT_SHARE,
        "coincident_duration": list(COINCIDENT_DURATION),
        "duration_range": list(DURATION_RANGE),
        "episodes": EPISODES_PER_ARCHIVE,
        "floors": [list(f) for f in FLOORS],
        "n_per_model": n_per_model,
        "seed": seed,
    }


def stage2_tasks(n_per_model: int = N_PER_MODEL) -> list[tuple[str, int]]:
    """Return every ``(model, archive)`` task, models in order."""
    return [(model, r) for model in MODELS for r in range(n_per_model)]


def stage2_record_name(model: str, r: int) -> str:
    """Return a stage-2 archive's record's file stem."""
    return f"stage2_{model.replace('.', 'p')}_{r:03d}"


def stage2_table(rows: list[dict[str, Any]]) -> dict[str, dict[str, dict[str, Any]]]:
    """Return, per model and floor, the means of T, the rejection and Q rates and the cost."""
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for model in MODELS:
        mine = [row for row in rows if row["model"] == model]
        out[model] = {}
        base = np.array([row["floors"]["none"]["n_scored"] for row in mine], dtype=np.float64)
        base_h = np.array(
            [row["floors"]["none"]["n_headline_scored"] for row in mine], dtype=np.float64
        )
        for name, _ in FLOORS:
            cells = [row["floors"][name] for row in mine]
            tf = np.array([c["t_full"] for c in cells], dtype=np.float64)
            tc = np.array([c["t_central"] for c in cells], dtype=np.float64)
            k = sum(c["p"] < 0.01 for c in cells)
            qs = [c["q"] for c in cells if c["q"] is not None]
            lo, hi = wilson_ci(int(k), len(cells))
            n_s = np.array([c["n_scored"] for c in cells], dtype=np.float64)
            n_h = np.array([c["n_headline_scored"] for c in cells], dtype=np.float64)
            out[model][name] = {
                "n": len(cells),
                "mean_t_full": float(tf.mean()),
                "se_t_full": float(tf.std(ddof=1) / math.sqrt(tf.size)),
                "mean_t_central": float(tc.mean()),
                "se_t_central": float(tc.std(ddof=1) / math.sqrt(tc.size)),
                "rate_p_below_0_01": int(k) / len(cells),
                "wilson_95": [lo, hi],
                "rate_q_above_band": float(np.mean(np.array(qs) > 18.42)) if qs else math.nan,
                "dropped_scored_share": float(np.mean(1.0 - n_s / base)),
                "dropped_headline_share": float(np.mean(1.0 - n_h / base_h)),
                "mean_headline_partial_share": float(
                    np.mean([row["headline_partial_share"] for row in mine])
                ),
            }
    return out


def stage2_rule(table: dict[str, dict[str, dict[str, Any]]]) -> dict[str, Any]:
    """Apply stage 2's rule (design note 2026-11-13). The owner decides; this reports it.

    A floor holds under a model when both rules' mean T is at most :data:`HOLD`. Every floor should
    hold under model A; the recommendation is the least strict floor holding under B, C0.5 and C2.
    """

    def holds(model: str, floor: str) -> bool:
        cell = table[model][floor]
        return bool(cell["mean_t_full"] <= HOLD and cell["mean_t_central"] <= HOLD)

    holding = {model: {name: holds(model, name) for name, _ in FLOORS} for model in MODELS}
    recommended = next(
        (name for name, _ in FLOORS if all(holding[m][name] for m in ("B", "C0.5", "C2"))),
        None,
    )
    return {
        "holds": holding,
        "model_a_all_hold": all(holding["A"].values()),
        "recommended_floor": recommended,
    }


def stage2_compose(
    records: Path, *, geometry: Geometry = STAGE2_GEOMETRY, n_per_model: int = N_PER_MODEL
) -> dict[str, Any]:
    """Read a complete set of stage-2 records into the table and the rule's reading.

    Raises
    ------
    ValueError
        If a task has no record, a record holds another design or task, or the records name more
        than one commit.
    """
    expected = stage2_design_record(geometry, n_per_model)
    rows, commits = [], set()
    for model, r in stage2_tasks(n_per_model):
        path = records / f"{stage2_record_name(model, r)}.json"
        if not path.exists():
            raise ValueError(f"model {model} archive {r} has no record")
        doc = json.loads(path.read_text(encoding="utf-8"))
        row = doc.get("archive") or {}
        if doc.get("design") != expected or (row.get("model"), row.get("r")) != (model, r):
            raise ValueError(f"{path.name} ran under another design or holds another task")
        rows.append(row)
        commits.add((doc.get("provenance") or {}).get("git_head"))
    if len(commits) != 1 or None in commits:
        raise ValueError(f"the records name commits {sorted(map(str, commits))}, not one")
    table = stage2_table(rows)
    return {
        "commit": commits.pop(),
        "design": expected,
        "table": table,
        "rule": stage2_rule(table),
        "seconds_per_archive": float(np.median([row["seconds"] for row in rows])),
    }


def main() -> int:
    """Run one archive (stage 1 or 2), or compose a stage's records."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    task = steps.add_parser("task")
    task.add_argument("--index", type=int, required=True)
    task.add_argument("--out", type=Path, required=True)
    composed = steps.add_parser("compose")
    composed.add_argument("--records", type=Path, required=True)
    composed.add_argument("--out", type=Path, required=True)
    steps.add_parser("stage2-plan")
    task2 = steps.add_parser("stage2-task")
    task2.add_argument("--index", type=int, required=True)
    task2.add_argument("--calendar", type=Path, required=True)
    task2.add_argument("--out", type=Path, required=True)
    composed2 = steps.add_parser("stage2-compose")
    composed2.add_argument("--records", type=Path, required=True)
    composed2.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.step in ("compose", "stage2-compose"):
        if args.out.exists():
            sys.exit(f"refused before reading: {args.out} already exists")
        try:
            doc = compose(args.records) if args.step == "compose" else stage2_compose(args.records)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        write_exclusive(args.out, json.dumps(doc, indent=2).encode("utf-8"))
        print(f"composed at {doc['commit']} -> {args.out}")
        return 0
    if args.step == "stage2-plan":
        tasks = stage2_tasks()
        for i, (model, r) in enumerate(tasks):
            print(i, stage2_record_name(model, r))
        print(f"{len(tasks)} tasks, {len(FLOORS)} floors each")
        return 0
    if args.step == "task":
        if not 0 <= args.index < N_ARCHIVES:
            sys.exit(f"refused: --index {args.index} is outside the {N_ARCHIVES} archives")
        name = record_name(args.index)
    else:
        tasks = stage2_tasks()
        if not 0 <= args.index < len(tasks):
            sys.exit(f"refused: --index {args.index} is outside the {len(tasks)} tasks")
        model, r = tasks[args.index]
        name = stage2_record_name(model, r)
    path = args.out / f"{name}.json"
    if path.exists():
        print(f"{name} is already recorded; skipped")
        return 0
    driver = Path(__file__)
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    try:
        commit = start_state(driver)
        if args.step == "task":
            row = run_archive(args.index, geometry=STAGE1_GEOMETRY)
            design = design_record(STAGE1_GEOMETRY, N_ARCHIVES)
        else:
            events = load_main_set_calendar(args.calendar)
            row = run_stage2_archive(model, r, events=events, geometry=STAGE2_GEOMETRY)
            design = stage2_design_record(STAGE2_GEOMETRY, N_PER_MODEL)
        unmoved(commit, driver)
    except (RuntimeError, ValueError) as refused:
        sys.exit(f"refused: {refused}")
    record = {
        "design": design,
        "archive": row,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=commit
        ),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    write_exclusive(path, json.dumps(record).encode("utf-8"))
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
