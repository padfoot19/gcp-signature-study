r"""Size the §6.8.5 control's production run before any array is laid out (item 4 of 2026-09-26).

Why this exists
---------------
The 2026-09-26 amendment split §6.8.5(a) on costs extrapolated from a 4-day, 60-egg archive
(``docs/phase4_diagnostics.md`` 2026-09-26). The arrays that run the control need the costs at
production scale, and one of them — the real scan reading a full-year parquet file — cannot be had
from a small archive at all. This measures, in one sequential job on the cluster:

1. one score-level replicate on the main-set grid (2000-01-01; 5,479 days when this was run, and
   5,844 since amendment 2026-11-15 folded 2015 into the main set): the null arm, a
   structured arm (``all_1``, the costliest structure) and a positive placement;
2. one full kNN archive (``all_1``): wall time and peak resident memory;
3. the real scan on a full-year, 30-egg, diurnal-composition pseudo-archive: emit time and disk,
   then the per-window cost of the production feature path reading that year file — the window
   read alone, and ``run_scan`` over one day with a scorer fitted on the preceding week.

It also builds the main-set calendar the control reads, from the registry snapshot pinned in
``docs/phase4_diagnostics.md`` 2026-09-26 (second entry): the events the Include column does not
reject, and those it does, as ``(id, start, end)`` UTC windows.

Nothing here reads real GCP data. The score-level timings run the control's own replicates 0-2,
which the production run recomputed identically until amendment 2026-10-21 moved (a)'s streams; the kNN archive and the scan use sizing-only seeds,
and nothing measured here enters the control's verdict.

Usage::

    uv run python scripts/study1_phase4_control_sizing.py calendar \
        --html data/registry/pred_formal_2026-09-26.html --out DIR
    python scripts/study1_phase4_control_sizing.py size --calendar DIR/calendar.json \
        --scratch /hpctmp/USER/p4size --out DIR
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import resource
import shutil
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from gcpsig.anomaly.enrichment import EventWindow, from_event_registry
from gcpsig.controls.phase4_control_run import MAIN_SET_DAYS, MAIN_SET_START
from gcpsig.controls.runners.phase4_enrichment_control import main_set_events

REGISTRY_SHA256 = "ee5479c1b987e26d1a62d50e45c2c20dc5461f9fda32bf9a17cc15a240817820"
#: The main set (§4.3), from its one owner through the control's plan (review, chunk 6, R1).
MAIN_START = MAIN_SET_START
MAIN_DAYS = MAIN_SET_DAYS
N_EGGS = 30


def _main_set(windows: list[EventWindow]) -> list[EventWindow]:
    return main_set_events(windows)


def cmd_calendar(args: argparse.Namespace) -> int:
    """Build the main-set calendar from the pinned registry snapshot."""
    from gcpsig.acquisition.registry import (
        DEFAULT_WINDOW_OVERRIDES_PATH,
        apply_window_overrides,
        load_window_overrides,
        parse_registry_html,
    )

    raw = Path(args.html).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if sha != REGISTRY_SHA256:
        raise SystemExit(f"FATAL: registry sha256 {sha} is not the pinned {REGISTRY_SHA256}")
    reg = apply_window_overrides(
        parse_registry_html(raw.decode()), load_window_overrides(DEFAULT_WINDOW_OVERRIDES_PATH)
    )
    accepted = _main_set(from_event_registry(reg, include_excluded=False))
    everything = _main_set(from_event_registry(reg, include_excluded=True))
    kept = {w.event_id for w in accepted}
    rejected = [w for w in everything if w.event_id not in kept]

    def rows(ws: list[EventWindow]) -> list[list[Any]]:
        return [[w.event_id, w.start.isoformat(), w.end.isoformat()] for w in ws]

    doc = {
        "registry_html_sha256": sha,
        "main_start": MAIN_START.isoformat(),
        "main_days": MAIN_DAYS,
        "n_events": len(kept),
        "n_rejected": len({w.event_id for w in rejected}),
        "events": rows(accepted),
        "rejected": rows(rejected),
    }
    text = json.dumps(doc, sort_keys=True, separators=(",", ":")).encode()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "calendar.json").write_bytes(text)
    print(
        f"{doc['n_events']} events, {doc['n_rejected']} rejected; "
        f"calendar sha256 {hashlib.sha256(text).hexdigest()}"
    )
    return 0


def load_calendar(path: Path) -> tuple[list[EventWindow], list[EventWindow]]:
    """Read the calendar JSON back as ``(events, rejected)``."""
    doc = json.loads(path.read_text())
    if doc["registry_html_sha256"] != REGISTRY_SHA256:
        raise SystemExit("FATAL: the calendar is not from the pinned snapshot")

    def windows(rows: list[list[Any]]) -> list[EventWindow]:
        return [EventWindow(int(i), pd.Timestamp(s), pd.Timestamp(t)) for i, s, t in rows]

    return windows(doc["events"]), windows(doc["rejected"])


def _peak_rss_gb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024**2


def cmd_size(args: argparse.Namespace) -> int:
    """Measure the per-replicate costs the control's arrays need."""
    from gcpsig.anomaly.scan import build_window_starts, fit_holdout_scorer, run_scan
    from gcpsig.controls.phase4_fields import (
        ControlGrid,
        StructureResponse,
        diurnal_offline_mask,
    )
    from gcpsig.controls.phase4_knn_archives import knn_archive_p
    from gcpsig.controls.runners.phase4_enrichment_control import (
        phase4_positive_block,
        phase4_type_i_block,
    )
    from gcpsig.controls.synthetic import BinomialNullGenerator, PseudoArchiveEmitter
    from gcpsig.paths.window import build_window

    events, _rejected = load_calendar(Path(args.calendar))
    grid = ControlGrid(MAIN_START, MAIN_DAYS)
    out: dict[str, Any] = {
        "node": os.uname().nodename,
        "n_events": len({e.event_id for e in events}),
    }
    response = StructureResponse(
        variance=0.05, variance_sq=0.01, mean=0.05, mean_sq=0.01, lag=0.05, lag_sq=0.01
    )

    def timed(label: str, fn: Any, n: int) -> None:
        t0 = time.perf_counter()
        fn()
        out[label] = (time.perf_counter() - t0) / n
        print(f"{label}: {out[label]:.2f} s per replicate", flush=True)

    timed(
        "score_null_s",
        lambda: phase4_type_i_block(grid, events, arm="null_substrate", first=0, count=3),
        3,
    )
    timed(
        "score_structured_all_1_s",
        lambda: phase4_type_i_block(grid, events, arm="all_1", first=0, count=2, response=response),
        2,
    )
    timed(
        "score_positive_aligned_run_s",
        lambda: phase4_positive_block(
            grid, events, placement="aligned_run", magnitude=0.04, first=0, count=2
        ),
        2,
    )

    t0 = time.perf_counter()
    p = knn_archive_p(grid, events, model="all_1", replicate=0, seed=987_654)
    out["knn_archive_all_1_s"] = time.perf_counter() - t0
    out["knn_archive_p_discarded"] = p
    out["peak_rss_after_knn_gb"] = _peak_rss_gb()
    print(
        f"kNN archive: {out['knn_archive_all_1_s'] / 3600:.2f} h, "
        f"peak RSS {out['peak_rss_after_knn_gb']:.1f} GB",
        flush=True,
    )

    scratch = Path(args.scratch)
    shutil.rmtree(scratch, ignore_errors=True)
    archive = scratch / "archive"
    t0 = time.perf_counter()
    PseudoArchiveEmitter(
        out_dir=archive, egg_ids=tuple(range(1, N_EGGS + 1)), offline=diurnal_offline_mask(N_EGGS)
    ).emit(date(2001, 1, 1), date(2001, 12, 31), BinomialNullGenerator(), seed=424_242)
    out["emit_year_s"] = time.perf_counter() - t0
    out["emit_year_bytes"] = sum(f.stat().st_size for f in archive.glob("*"))
    print(
        f"emit 2001: {out['emit_year_s']:.0f} s, {out['emit_year_bytes'] / 1e9:.2f} GB", flush=True
    )

    starts = build_window_starts(
        datetime(2001, 3, 8, tzinfo=timezone.utc), datetime(2001, 3, 9, tzinfo=timezone.utc)
    )[:50]
    t0 = time.perf_counter()
    for s in starts:
        build_window(archive, s, 900)
    out["window_read_s"] = (time.perf_counter() - t0) / len(starts)

    week0 = datetime(2001, 3, 1, tzinfo=timezone.utc)
    t0 = time.perf_counter()
    fit = fit_holdout_scorer(
        archive,
        week0,
        week0 + timedelta(days=7),
        holdout_cache_dir=scratch / "cache",
        seed=424_242,
        k_neighbors=50,
    )
    out["fit_week_s"] = time.perf_counter() - t0
    out["fit_holdout_windows"] = len(fit.holdout_window_starts)
    day = week0 + timedelta(days=7)
    t0 = time.perf_counter()
    scan = run_scan(
        archive,
        day,
        day + timedelta(days=1),
        fit.scorer,
        holdout_window_starts=fit.holdout_window_starts,
    )
    out["scan_day_s"] = time.perf_counter() - t0
    out["scan_day_windows"] = len(scan.scores)
    out["scan_per_window_s"] = out["scan_day_s"] / max(1, len(scan.scores))
    out["peak_rss_end_gb"] = _peak_rss_gb()
    print(
        f"window read {out['window_read_s'] * 1e3:.1f} ms; scan {out['scan_per_window_s'] * 1e3:.1f} "
        f"ms/window over {out['scan_day_windows']}; fit {out['fit_week_s']:.0f} s for "
        f"{out['fit_holdout_windows']} holdout windows",
        flush=True,
    )

    Path(args.out).mkdir(parents=True, exist_ok=True)
    (Path(args.out) / "sizing.json").write_text(json.dumps(out, indent=1))
    shutil.rmtree(scratch, ignore_errors=True)
    return 0


def main() -> int:
    """Parse arguments and dispatch."""
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("calendar")
    c.add_argument("--html", required=True)
    c.add_argument("--out", required=True)
    c.set_defaults(fn=cmd_calendar)
    s = sub.add_parser("size")
    s.add_argument("--calendar", required=True)
    s.add_argument("--scratch", required=True)
    s.add_argument("--out", required=True)
    s.set_defaults(fn=cmd_size)
    args = ap.parse_args()
    return int(args.fn(args))


if __name__ == "__main__":
    raise SystemExit(main())
