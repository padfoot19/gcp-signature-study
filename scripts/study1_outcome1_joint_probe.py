r"""Sizing probe and calendar checks for the joint Outcome-1 run (design note, not a measurement).

**Why.** Outcome 1 needs Phase 3 and Phase 4 to reject on one event set, and their rates under a
true effect have only been measured apart (``docs/drafts/outcome1_joint_reach_design.md``). The
owner asked for the joint run's cells and core-hours before anything is submitted. Phase 3's cost
is recorded, step by step, in the parity tree's records (R35); the Phase-4 half on today's grid
with the corpus refitted on the planted archive has never run. This probe times that half on one
replicate, times the per-egg derivation the joint run would add, and counts on the calendar what
an archive-keyed draw changes against the tree's independent blocks. It reads no archive file, no
trial value and no event result: the 465-event calendar and synthetic draws only.

**Three steps.**

- ``calendar``: registered seconds that two events share; tile-seconds shared between two events'
  schedules and between two events' shadow schedules (five nearest admissible weeks, every day
  held, by production's :func:`gcpsig.supervised.period_rule.shadow_weeks`); the seconds Phase 3
  reads per set; the spread shape's per-second correlation.
- ``phase4``: one replicate on the main set's grid (5,844 days): the null archive's per-second
  network z (each 14-day chunk from its own seed, so any second can be drawn again), its span
  coordinates, production's keep mask, the corpus fit and the kNN-Mean of every scored window
  (:func:`gcpsig.controls.phase4_knn_archives.archive_scores`), the field and §6.6's min-p. Then,
  for each of the two shapes at the claimed size, the plant — every second's network z scaled by
  √(1 + (N − 1)ρ(t)) — read two ways: the windows it touches re-scored against the null corpus
  (the M3 harness's reading), and the corpus refitted on the planted archive with every window
  re-scored (production's reading).
- ``derive``: the per-egg draw the joint run would read in Phase 3, z_i = Z/√N + √(1 − ρ)(ε_i − ε̄),
  checked to sum to the archive's network z, and timed against the tree's binomial null draw.

Seed 2026120740, fixed here, spread by ``SeedSequence([SEED, step, …])``.

Usage::

    python scripts/study1_outcome1_joint_probe.py calendar --calendar C --out DIR
    python scripts/study1_outcome1_joint_probe.py phase4 --calendar C --out DIR [--days D]
    python scripts/study1_outcome1_joint_probe.py derive --out DIR

References
----------
- ``docs/drafts/outcome1_joint_reach_design.md`` (the design this sizes).
- ``docs/pre_registration.md`` §5.3, §6.6, §6.8.7.
- ``docs/phase4_diagnostics.md`` 2026-09-20 (the exact 44-dimensional kNN), 2026-10-09 (M3/M4).
- ``scripts/study1_phase4_targeted_power.py`` (``effect_parameter``: the per-event budget).
"""

from __future__ import annotations

import argparse
import json
import math
import resource
import sys
import time
from collections.abc import Sequence
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.anomaly.enrichment import (
    EventWindow,
    aggregate_enrichment,
    aggregate_event_arms,
    build_aggregate_score_field,
    median_second_window,
)
from gcpsig.anomaly.scan import STRIDE_SECONDS
from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.phase4_control_run import MAIN_SET_DAYS, MAIN_SET_START
from gcpsig.controls.phase4_fields import ControlGrid, production_keep_mask, score_frame
from gcpsig.controls.phase4_knn_archives import (
    BLOCKS_PER_WINDOW,
    CHUNK_DAYS,
    archive_scores,
    knn_scores,
    monomial_block_sums,
    whitener,
    window_z,
)
from gcpsig.controls.runners.phase4_enrichment_control import load_calendar
from gcpsig.eventset.matching import Occupancy
from gcpsig.paths.polynomial_feature import feature_span
from gcpsig.supervised import period_rule as pr

F64 = npt.NDArray[np.float64]
I64 = npt.NDArray[np.int64]

SEED: Final[int] = 2026120740
N_EGGS: Final[int] = 30
SECONDS_PER_DAY: Final[int] = 86_400
TILE: Final[int] = 900
#: The parity tree's margin either side of a block, for Test D's moved tiles.
MARGIN: Final[int] = 120
SHAPES: Final[tuple[str, ...]] = ("window", "spread")
#: §6.6's decision level.
ALPHA_P4: Final[float] = 0.01


class _EveryDay:
    """Every day held: the synthetic archive has no gap (as ``period_floors`` reads it)."""

    def __contains__(self, day: object) -> bool:
        return isinstance(day, date)


class _Laps:
    """A lap timer: process seconds since the last lap, summed under each key."""

    def __init__(self) -> None:
        self.laps: dict[str, float] = {}
        self._t = time.process_time()

    def __call__(self, key: str) -> None:
        now = time.process_time()
        self.laps[key] = self.laps.get(key, 0.0) + now - self._t
        self._t = now


def _peak_rss_gb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024**2


def by_event(calendar: Sequence[EventWindow]) -> dict[int, list[EventWindow]]:
    """Group a calendar's windows by event, each event's windows in start order."""
    out: dict[int, list[EventWindow]] = {}
    for w in calendar:
        out.setdefault(w.event_id, []).append(w)
    return {e: sorted(ws, key=lambda w: (w.start, w.end)) for e, ws in sorted(out.items())}


def _sec(t: Any, origin: datetime) -> int:
    """Return whole seconds from ``origin`` to the timestamp ``t``."""
    seconds: float = (t - origin).total_seconds()
    return round(seconds)


def effect_segments(
    calendar: Sequence[EventWindow], shape: str, multiple: float, origin: datetime
) -> list[tuple[int, int, float]]:
    """Return ``(start, end, a)`` in seconds from ``origin``: the netvar excess a = (N − 1)ρ.

    ``window``: ρ_w(N, 900) in §5.3's 900 s of each event (the median-second window's centred
    T-window, starting ⌊L/2⌋ − 450 after it). ``spread``: the per-event budget Z₀ over every
    registered second, ρ = ρ_w(N, S_e) with S_e the event's registered seconds — the tree's
    ``rho_block`` and the Phase-4 harness's ``effect_parameter`` alike. Where events overlap the
    excesses add, as the Phase-4 harness's ``effect_segments`` adds them.
    """
    out: list[tuple[int, int, float]] = []
    for windows in by_event(calendar).values():
        if shape == "window":
            w = median_second_window(windows)
            length = _sec(w.end, origin) - _sec(w.start, origin)
            first = _sec(w.start, origin) + length // 2 - TILE // 2
            rho = multiple * rho_window_equivalent(N_EGGS, float(TILE))
            out.append((first, first + TILE, (N_EGGS - 1) * rho))
        elif shape == "spread":
            seconds = sum(_sec(w.end, origin) - _sec(w.start, origin) for w in windows)
            rho = multiple * rho_window_equivalent(N_EGGS, float(seconds))
            out.extend(
                (_sec(w.start, origin), _sec(w.end, origin), (N_EGGS - 1) * rho) for w in windows
            )
        else:
            raise ValueError(f"unknown shape {shape!r}")
    return out


# ---------------------------------------------------------------------------------- calendar


def _interval_cover(intervals: Sequence[tuple[int, int]]) -> tuple[int, int, int]:
    """Return (sum of lengths, seconds in the union, seconds covered at least twice)."""
    edges: list[tuple[int, int]] = []
    for a, b in intervals:
        edges += [(a, 1), (b, -1)]
    edges.sort()
    total = sum(b - a for a, b in intervals)
    union = twice = 0
    depth, last = 0, None
    for t, d in edges:
        if last is not None and depth > 0:
            union += t - last
            if depth > 1:
                twice += t - last
        depth += d
        last = t
    return total, union, twice


def cmd_calendar(args: argparse.Namespace) -> int:
    """Count what an archive-keyed draw changes against the tree's independent blocks."""
    calendar, rejected = load_calendar(args.calendar)
    origin = MAIN_SET_START
    events = by_event(calendar)
    occupancy = Occupancy(
        (round(w.start.timestamp()), round(w.end.timestamp())) for w in (*calendar, *rejected)
    )
    one = timedelta(seconds=1)
    registered: list[tuple[int, int]] = []
    tiles_ev: list[tuple[int, int]] = []
    tiles_sh: list[tuple[int, int]] = []
    blocks_read = 0
    n_tiles = 0
    no_shadows = []
    for e, windows in events.items():
        registered += [(_sec(w.start, origin), _sec(w.end, origin)) for w in windows]
        starts = pr.schedule_tile_starts([(w.start, w.end - one) for w in windows])
        n_tiles += len(starts)
        own = [(_sec(s, origin), _sec(s, origin) + TILE) for s in starts]
        tiles_ev += own
        weeks = pr.shadow_weeks(starts, occupancy=occupancy, held_days=_EveryDay())
        if weeks is None:
            no_shadows.append(e)
            continue
        for k in weeks:
            tiles_sh += [(a + k * 7 * SECONDS_PER_DAY, b + k * 7 * SECONDS_PER_DAY) for a, b in own]
        # Seconds the tree draws for an event's blocks and its shadows': tiles plus margins.
        per_window = [max(1, round((w.end - w.start).total_seconds()) // TILE) for w in windows]
        blocks_read += sum(TILE * n + 2 * MARGIN for n in per_window) * (1 + len(weeks))
    reg = _interval_cover(registered)
    tev = _interval_cover(tiles_ev)
    tsh = _interval_cover(tiles_sh)
    both = _interval_cover(tiles_ev + tiles_sh)
    spread = [
        rho_window_equivalent(
            N_EGGS, float(sum(round((w.end - w.start).total_seconds()) for w in ws))
        )
        for ws in events.values()
    ]
    archive_seconds = MAIN_SET_DAYS * SECONDS_PER_DAY
    out = {
        "events": len(events),
        "headline_events": len({w.event_id for w in aggregate_event_arms(calendar).headline}),
        "registered_seconds": {"sum": reg[0], "union": reg[1], "covered_twice": reg[2]},
        "event_tiles": {"n": n_tiles, "seconds": tev[0], "union": tev[1], "shared": tev[2]},
        "shadow_tiles": {"seconds": tsh[0], "union": tsh[1], "shared": tsh[2]},
        "event_and_shadow_tiles_shared": both[2] - tev[2] - tsh[2],
        "events_without_five_shadows": no_shadows,
        "phase3_block_seconds_per_set": blocks_read,
        "central_baseline_seconds_per_set": len(events) * 10 * TILE,
        "archive_seconds": archive_seconds,
        "registered_share_of_archive": reg[1] / archive_seconds,
        "spread_rho": {
            "rho_w": rho_window_equivalent(N_EGGS, float(TILE)),
            "quantiles": dict(
                zip(
                    ("min", "q10", "median", "q90", "max"),
                    np.quantile(spread, [0.0, 0.1, 0.5, 0.9, 1.0]).tolist(),
                    strict=True,
                )
            ),
        },
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "calendar.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))
    return 0


# ---------------------------------------------------------------------------------- phase 4


def chunk_seconds(rep: int, chunk: int, n_days: int) -> F64:
    """Return chunk ``chunk``'s null per-second network z: its own seed, so it can be drawn again."""
    nd = min(CHUNK_DAYS, n_days - chunk * CHUNK_DAYS)
    rng = np.random.default_rng(np.random.SeedSequence([SEED, 1, rep, chunk]))
    return rng.standard_normal(nd * SECONDS_PER_DAY)


def null_block_z(rep: int, grid: ControlGrid) -> F64:
    """Return every 300-s block's span coordinates for replicate ``rep``'s null archive."""
    span = feature_span()
    per_day = SECONDS_PER_DAY // STRIDE_SECONDS
    out = np.empty((grid.n_windows, span.projection.shape[1]))
    for c in range(-(-grid.n_days // CHUNK_DAYS)):
        x = chunk_seconds(rep, c, grid.n_days)
        d0 = c * CHUNK_DAYS
        out[d0 * per_day : d0 * per_day + x.size // STRIDE_SECONDS] = (
            monomial_block_sums(x) @ span.projection
        )
    return out


def planted_block_z(
    rep: int, grid: ControlGrid, null: F64, segments: Sequence[tuple[int, int, float]]
) -> tuple[F64, I64]:
    """Return the planted archive's block coordinates and the blocks the plant changed.

    Each second's network z is scaled by √(1 + a(t)), a(t) the excess summed over the segments
    covering it: generator (ii)'s network law, N(0, 1 + (N − 1)ρ).
    """
    span = feature_span()
    chunk_len = CHUNK_DAYS * SECONDS_PER_DAY
    by_chunk: dict[int, list[tuple[int, int, float]]] = {}
    for a, b, level in segments:
        a, b = max(a, 0), min(b, grid.n_days * SECONDS_PER_DAY)
        for c in range(a // chunk_len, (b - 1) // chunk_len + 1):
            by_chunk.setdefault(c, []).append((a, b, level))
    out = null.copy()
    touched: list[I64] = []
    for c, segs in sorted(by_chunk.items()):
        x = chunk_seconds(rep, c, grid.n_days)
        excess = np.zeros(x.size)
        base = c * chunk_len
        for a, b, level in segs:
            lo, hi = max(a - base, 0), min(b - base, x.size)
            if lo < hi:
                excess[lo:hi] += level
        x *= np.sqrt(1.0 + excess)
        blocks = np.flatnonzero(excess.reshape(-1, STRIDE_SECONDS).any(axis=1))
        b0 = base // STRIDE_SECONDS
        out[b0 + blocks] = monomial_block_sums(x)[blocks] @ span.projection
        touched.append(b0 + blocks)
    return out, np.unique(np.concatenate(touched)) if touched else np.zeros(0, dtype=np.int64)


def _p(
    grid: ControlGrid, scores: F64, keep: npt.NDArray[np.bool_], headline: Any
) -> dict[str, Any]:
    field = build_aggregate_score_field(
        score_frame(grid, scores, keep), start_date=grid.start, end_date=grid.end
    )
    res = aggregate_enrichment(field, headline)
    return {
        "p": float(res.p_value),
        "significant": bool(res.significant),
        "p_full": float(res.full.p_value),
        "p_central": float(res.central.p_value),
        "t_full": float(res.full.statistic),
        "t_central": float(res.central.statistic),
        "n_shifts": int(res.n_shifts),
    }


def cmd_phase4(args: argparse.Namespace) -> int:
    """Time one replicate of the joint run's Phase-4 half on the main set's grid."""
    calendar, _ = load_calendar(args.calendar)
    n_days = args.days or MAIN_SET_DAYS
    grid = ControlGrid(MAIN_SET_START, n_days)
    end = grid.start + timedelta(days=n_days)
    calendar = [w for w in calendar if w.end.to_pydatetime() <= end]
    headline = aggregate_event_arms(calendar).headline
    lap = _Laps()
    rep = args.rep
    null = null_block_z(rep, grid)
    lap("generate_null")
    keep = production_keep_mask(
        grid.n_windows, np.random.default_rng(np.random.SeedSequence([SEED, 2, rep]))
    )
    n_fit = grid.n_windows - (BLOCKS_PER_WINDOW - 1)
    holdout = np.flatnonzero(~keep[:n_fit]).astype(np.int64)
    scores0 = archive_scores(null, keep)
    lap("fit_and_score_null")
    out: dict[str, Any] = {
        "rep": rep,
        "n_days": n_days,
        "n_windows": grid.n_windows,
        "n_scored": int(keep.sum()),
        "n_holdout": int(holdout.size),
        "headline_events": len({w.event_id for w in headline}),
    }
    out["null"] = _p(grid, scores0, keep, headline)
    lap("aggregate_null")
    mu0, w0, corpus0 = whitener(window_z(null, holdout))
    lap("refit_null_corpus_for_shortcut")
    for shape in SHAPES:
        segs = effect_segments(calendar, shape, 1.0, grid.start)
        planted, touched = planted_block_z(rep, grid, null, segs)
        lap(f"plant_{shape}")
        windows = np.unique(
            np.concatenate([touched - o for o in range(BLOCKS_PER_WINDOW)]).clip(
                0, grid.n_windows - 1
            )
        )
        rescore = windows[keep[windows]]
        short = scores0.copy()
        short[rescore] = knn_scores((window_z(planted, rescore) - mu0) @ w0, corpus0)
        lap(f"shortcut_{shape}")
        p_short = _p(grid, short, keep, headline)
        lap(f"aggregate_{shape}")
        exact = archive_scores(planted, keep)
        lap(f"exact_{shape}")
        p_exact = _p(grid, exact, keep, headline)
        lap(f"aggregate_{shape}")
        out[shape] = {
            "touched_blocks": int(touched.size),
            "rescored_windows": int(rescore.size),
            "holdout_windows_planted": int(np.isin(holdout, windows).sum()),
            "shortcut": p_short,
            "exact": p_exact,
            "max_abs_score_change_untouched": float(
                np.nanmax(np.abs(exact - scores0)[np.setdiff1d(np.flatnonzero(keep), rescore)])
            ),
        }
    out["process_seconds"] = lap.laps
    out["peak_rss_gb"] = _peak_rss_gb()
    out["host"] = __import__("socket").gethostname()
    out["finished"] = datetime.now(timezone.utc).isoformat()
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"phase4_rep{rep}_{n_days}d.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))
    return 0


# ---------------------------------------------------------------------------------- derive


def derive_eggs(z_net: F64, rho: F64, eps: F64) -> F64:
    """Return per-egg z with network sum ``z_net``, generator (ii)'s law given it (Matheron).

    Under generator (ii) the egg vector at a second is N(0, (1 − ρ)I + ρ11ᵀ) and its network sum
    Z = Σ z_i/√N is N(0, 1 + (N − 1)ρ). Given Z the vector is Z/√N·1 plus N(0, (1 − ρ)(I − 11ᵀ/N)),
    which ε ~ N(0, I) centred across eggs and scaled by √(1 − ρ) draws exactly.
    """
    n = eps.shape[1]
    centred = eps - eps.mean(axis=1, keepdims=True)
    out: F64 = z_net[:, None] / math.sqrt(n) + np.sqrt(1.0 - rho)[:, None] * centred
    return out


def cmd_derive(args: argparse.Namespace) -> int:
    """Check the per-egg derivation's identity and time it against the tree's null draw."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import study1_period_rule as period

    rng = np.random.default_rng(np.random.SeedSequence([SEED, 3]))
    seconds = args.seconds
    rho = np.full(seconds, 50 * rho_window_equivalent(N_EGGS, float(TILE)))
    z_net = rng.standard_normal(seconds) * np.sqrt(1.0 + (N_EGGS - 1) * rho)
    t0 = time.process_time()
    eps = rng.standard_normal((seconds, N_EGGS))
    eggs = derive_eggs(z_net, rho, eps)
    trial = (100.0 + math.sqrt(50.0) * eggs).astype(np.float32)
    t_derive = time.process_time() - t0
    t0 = time.process_time()
    period.null_seconds(seconds, N_EGGS, np.random.SeedSequence([SEED, 4]))
    t_null = time.process_time() - t0
    resid = float(np.max(np.abs(eggs.sum(axis=1) / math.sqrt(N_EGGS) - z_net)))
    cov = np.cov(eggs, rowvar=False)
    off = cov[~np.eye(N_EGGS, dtype=bool)].mean()
    out = {
        "seconds": seconds,
        "derive_process_seconds": t_derive,
        "tree_null_process_seconds": t_null,
        "max_network_sum_residual": resid,
        "rho": float(rho[0]),
        "mean_offdiagonal_covariance": float(off),
        "mean_diagonal_covariance": float(np.diag(cov).mean()),
        "trial_dtype": str(trial.dtype),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "derive.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))
    return 0


def cmd_calibrate(args: argparse.Namespace) -> int:
    """Time set 0's shadow schedule j here, the work the parity tree's ``shadows`` step timed.

    The parity tree's set 0 ran its five shadow schedules on Vanda in its recorded ``shadows``
    seconds; one of them here, divided by a fifth of that, is this host's speed against Vanda's.
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import study1_parity_tree as pt

    raw = json.loads(args.plan.read_text())
    plan = pt.read_plan(raw)["plain"]
    record = json.loads(args.record.read_text())["set"]
    if record["family"] != "plain" or record["set"] != 0:
        raise ValueError("the record must be the plain family's set 0")

    def draw(e: int, k: int) -> Any:
        return pt.block_stream(plan, "plain", 0, "shadow", 0, e, k, args.shadow)

    t0 = time.process_time()
    pt.schedule_stats(plan, draw, with_triples=True)
    local = time.process_time() - t0
    vanda = float(record["seconds"]["shadows"]) / pt.SHADOWS
    out = {
        "local_process_seconds": local,
        "vanda_seconds_per_shadow": vanda,
        "local_over_vanda": local / vanda,
        "vanda_host": record.get("provenance", {}).get("host"),
        "host": __import__("socket").gethostname(),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "calibrate.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))
    return 0


def main() -> int:
    """Parse the step and run it."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    sub = parser.add_subparsers(dest="step", required=True)
    p = sub.add_parser("calendar")
    p.add_argument("--calendar", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("phase4")
    p.add_argument("--calendar", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--days", type=int, default=0)
    p.add_argument("--rep", type=int, default=0)
    p = sub.add_parser("derive")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seconds", type=int, default=2_000_000)
    p = sub.add_parser("calibrate")
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--record", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--shadow", type=int, default=0)
    args = parser.parse_args()
    steps = {
        "calendar": cmd_calendar,
        "phase4": cmd_phase4,
        "derive": cmd_derive,
        "calibrate": cmd_calibrate,
    }
    return steps[args.step](args)


if __name__ == "__main__":
    raise SystemExit(main())
