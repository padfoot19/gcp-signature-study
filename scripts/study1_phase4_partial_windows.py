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

from gcpsig.anomaly.enrichment import build_aggregate_score_field
from gcpsig.controls.phase4_control_run import run_provenance, start_state, unmoved
from gcpsig.controls.phase4_fields import ControlGrid, production_keep_mask, score_frame
from gcpsig.controls.phase4_knn_archives import (
    BLOCKS_PER_WINDOW,
    CHUNK_DAYS,
    SUBPATHS_PER_BLOCK,
    SUBPATHS_PER_WINDOW,
    TAU,
    feature_span,
    knn_scores,
    monomial_exponents,
    whitener,
)
from gcpsig.controls.phase4_scan_run import write_exclusive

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
    """The archive's span; the main set's by default."""

    start: str = "2000-01-01"
    n_days: int = 5_479
    n_episodes: int = N_EPISODES

    def grid(self) -> ControlGrid:
        """Return the control grid of this span."""
        start = datetime.fromisoformat(self.start).replace(tzinfo=timezone.utc)
        return ControlGrid(start=start, n_days=self.n_days)


REGISTERED: Final[Geometry] = Geometry()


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
        for (i, j, k) in monomial_exponents()[1:]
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


def simulate_archive(geometry: Geometry, rng: np.random.Generator) -> tuple[F64, I64]:
    """Every 300-s block's span coordinates (summed over complete sub-paths) and its count."""
    grid = geometry.grid()
    span = feature_span()
    n_seconds = grid.n_days * SECONDS_PER_DAY
    starts, ends = draw_episodes(rng, n_seconds, geometry.n_episodes)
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
    records: Path, *, geometry: Geometry = REGISTERED, n: int = N_ARCHIVES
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


def main() -> int:
    """Run one archive, or compose the records."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    task = steps.add_parser("task")
    task.add_argument("--index", type=int, required=True)
    task.add_argument("--out", type=Path, required=True)
    composed = steps.add_parser("compose")
    composed.add_argument("--records", type=Path, required=True)
    composed.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.step == "compose":
        if args.out.exists():
            sys.exit(f"refused before reading: {args.out} already exists")
        try:
            doc = compose(args.records)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        write_exclusive(args.out, json.dumps(doc, indent=2).encode("utf-8"))
        print(f"composed {N_ARCHIVES} archives at {doc['commit']} -> {args.out}")
        return 0
    if not 0 <= args.index < N_ARCHIVES:
        sys.exit(f"refused: --index {args.index} is outside the {N_ARCHIVES} archives")
    path = args.out / f"{record_name(args.index)}.json"
    if path.exists():
        print(f"{record_name(args.index)} is already recorded; skipped")
        return 0
    driver = Path(__file__)
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    try:
        commit = start_state(driver)
        row = run_archive(args.index, geometry=REGISTERED)
        unmoved(commit, driver)
    except RuntimeError as refused:
        sys.exit(f"refused: {refused}")
    record = {
        "design": design_record(REGISTERED, N_ARCHIVES),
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
