r"""Run §6.8.5's real-scan replicates (item 4 of 2026-09-26): emit, fit once, scan in chunks.

The orchestration is ``gcpsig.controls.phase4_scan_run`` and is tested there; this is its command
line, plus the provenance a cluster record needs. (a-iv)'s null replicates are 0-2 and (c) reads
the first of them. The recall replicate (3) carries generator (ii) in its integer form at
10 ρ_w at both placements (``recall_overlays``); emitting it needs the main-set calendar, since the
aligned placement is the headline events' windows.

Usage::

    python scripts/study1_phase4_scan_run.py emit --archive-root A --replicates 0 1 2
    python scripts/study1_phase4_scan_run.py emit --archive-root A --replicates 3 --calendar C
    python scripts/study1_phase4_scan_run.py fit --archive-root A --scan-dir S --replicates 0 1 2
    python scripts/study1_phase4_scan_run.py blocks
    python scripts/study1_phase4_scan_run.py scan --index I --archive-root A --scan-dir S \
        --workers 12
    python scripts/study1_phase4_scan_run.py status --archive-root A --scan-dir S

``emit`` and ``fit`` run their replicates side by side, one process each, and skip a replicate
already done; a partial archive (a job killed mid-emission) is removed and emitted again. ``scan``
runs one block of the ``blocks`` table and saves each chunk as it finishes, so a resubmitted block
scans only what is missing. Archives live under ``A`` (scratch, ~15 GB each); fits, chunk scores
and records under ``S``.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.controls.phase4_control_run import (
    load_main_set_calendar,
    production_plan,
    run_provenance,
    start_state,
    unmoved,
)
from gcpsig.controls.phase4_fields import ControlGrid
from gcpsig.controls.phase4_scan_run import (
    EMIT_RECORD,
    FIDELITY_REPLICATE_IDS,
    FIT_RECORD,
    RECALL_REPLICATE,
    block_record_name,
    check_scan_emissions,
    chunk_path,
    emit_replicate,
    fit_replicate,
    load_fit,
    read_record,
    recall_overlays,
    recall_plant_record,
    recorded_chunks,
    replicate_dir,
    replicate_seed,
    save_fit,
    scan_and_save_chunks,
    scan_blocks,
    scan_chunks,
    write_exclusive,
)

#: Every replicate the scan runs: (a-iv)'s three nulls, then the recall replicate.
_REPLICATES = (*FIDELITY_REPLICATE_IDS, RECALL_REPLICATE)


def _grid() -> ControlGrid:
    return production_plan().grid


def _archive(root: Path, replicate: int) -> Path:
    return replicate_dir(root, replicate) / "archive"


def _replicates(values: list[int]) -> list[int]:
    refused = sorted(set(values) - set(_REPLICATES))
    if refused:
        raise SystemExit(f"FATAL: replicates {refused} are not among {list(_REPLICATES)}")
    return sorted(set(values))


def _write_json(path: Path, doc: dict[str, Any]) -> None:
    # Whole or not at all, refusing an existing file (lens 4, S3).
    write_exclusive(path, json.dumps(doc, indent=1, default=str).encode("utf-8"))


def _emit_one(job: tuple[Path, int, tuple[EventWindow, ...], str]) -> str:
    root, replicate, events, commit = job
    marker = replicate_dir(root, replicate) / EMIT_RECORD
    recall = replicate == RECALL_REPLICATE
    if marker.exists():
        # A recall archive planted on another calendar was skipped silently and read at the new one
        # (the scripts/ round, lens 3, I1); it is refused instead.
        if recall:
            check_scan_emissions(root, ["recall"], _grid(), events)
        return f"rep {replicate}: emitted already; skipping"
    archive = _archive(root, replicate)
    if archive.exists():
        shutil.rmtree(archive)  # a job killed mid-emission; the marker is written last
    started, t0 = datetime.now(timezone.utc), time.perf_counter()
    overlays = recall_overlays(_grid(), events) if recall else ()
    report = emit_replicate(archive, _grid(), replicate, overlays=overlays)
    plant = recall_plant_record(overlays, events) if recall else None
    unmoved(commit, Path(__file__))  # raises in the worker; the pool hands it to the parent
    _write_json(
        marker,
        {
            "replicate": replicate,
            "plant": plant,
            "seed": replicate_seed(replicate),
            "days": report.days_processed,
            "egg_seconds": report.total_egg_seconds,
            "years": [y.year for y in report.years],
            "provenance": run_provenance(
                started=started, wall_s=time.perf_counter() - t0, workers=1, git_head=commit
            ),
        },
    )
    return f"rep {replicate}: {report.days_processed} days in {time.perf_counter() - t0:.0f} s"


def _fitted_archive(scan_dir: Path, replicate: int) -> str | None:
    """Return the archive the replicate was fitted on: its fit record's, or its fit's cache's."""
    out = replicate_dir(scan_dir, replicate)
    archive = read_record(out / FIT_RECORD).get("archive") if (out / FIT_RECORD).exists() else None
    if isinstance(archive, str):
        return archive
    if (out / "fit.pkl").exists():  # a fit recorded before 2026-10-21: its cache sits in its root
        return str(Path(load_fit(out / "fit.pkl").cache_file).parent.parent / "archive")
    return None


def _copy_emission(root: Path, scan_dir: Path, replicate: int) -> None:
    """Copy the archive's emission record beside the fit, where the composition reads it.

    Only from the archive the replicate was fitted on: a backfill given another root copied that
    root's record, which then could not be replaced (lens 4, S1).
    """
    source = replicate_dir(root, replicate) / EMIT_RECORD
    target = replicate_dir(scan_dir, replicate) / EMIT_RECORD
    fitted = _fitted_archive(scan_dir, replicate)
    if fitted is not None and Path(fitted).resolve() != _archive(root, replicate).resolve():
        raise RuntimeError(
            f"rep {replicate}: fitted on {fitted}, not on {_archive(root, replicate)}"
        )
    if target.exists():
        if target.read_bytes() != source.read_bytes():
            raise RuntimeError(f"rep {replicate}: {target} is not this archive's emission record")
        return
    shutil.copyfile(source, target)


def _fit_one(job: tuple[Path, Path, int, str]) -> str:
    root, scan_dir, replicate, commit = job
    out = replicate_dir(scan_dir, replicate)
    if not (replicate_dir(root, replicate) / EMIT_RECORD).exists():
        raise RuntimeError(f"rep {replicate}: no complete archive to fit on")
    if (out / FIT_RECORD).exists():
        _copy_emission(root, scan_dir, replicate)  # backfills a scan fitted before 2026-10-21
        return f"rep {replicate}: fitted already; skipping"
    # A fit is done when its record is written, after the fit itself; a fit with no record is a
    # job killed between the two, and is fitted again (lens 4, S3).
    (out / "fit.pkl").unlink(missing_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    _copy_emission(root, scan_dir, replicate)
    started, t0 = datetime.now(timezone.utc), time.perf_counter()
    fit = fit_replicate(
        _archive(root, replicate), _grid(), replicate_dir(root, replicate) / "cache"
    )
    save_fit(fit, out / "fit.pkl")
    unmoved(commit, Path(__file__))
    _write_json(
        out / FIT_RECORD,
        {
            "replicate": replicate,
            "n_holdout": len(fit.holdout_window_starts),
            "n_holdout_signatures_fit": fit.n_holdout_signatures_fit,
            "cache_key": fit.cache_key,
            "archive": str(_archive(root, replicate).resolve()),
            "provenance": run_provenance(
                started=started, wall_s=time.perf_counter() - t0, workers=1, git_head=commit
            ),
        },
    )
    return f"rep {replicate}: fitted on {fit.n_holdout_signatures_fit} holdout windows"


def _side_by_side(fn: Any, jobs: list[Any]) -> int:
    with mp.get_context("fork").Pool(len(jobs)) as pool:
        for line in pool.imap_unordered(fn, jobs):
            print(line, flush=True)
    return 0


def _start() -> str:
    """Return the commit the records will name, or exit if the code cannot vouch for a run (R1).

    Each record names it after :func:`unmoved` confirms the code did not move while the record was
    computed; it took the write-time commit until 2026-10-22 (the ``scripts/`` round, chunk 3, R1).
    """
    try:
        return start_state(Path(__file__))
    except RuntimeError as exc:
        raise SystemExit(f"FATAL: {exc}") from None


def cmd_emit(args: argparse.Namespace) -> int:
    """Emit the replicates' archives, one process each."""
    commit = _start()
    root = Path(args.archive_root)
    reps = _replicates(args.replicates)
    events: tuple[EventWindow, ...] = ()
    if RECALL_REPLICATE in reps:
        if not args.calendar:
            raise SystemExit("FATAL: the recall replicate plants at the events; pass --calendar")
        events = tuple(load_main_set_calendar(Path(args.calendar)))
    for r in reps:
        replicate_dir(root, r).mkdir(parents=True, exist_ok=True)
    return _side_by_side(_emit_one, [(root, r, events, commit) for r in reps])


def cmd_fit(args: argparse.Namespace) -> int:
    """Fit each replicate's scorer once, one process each."""
    commit = _start()
    reps = _replicates(args.replicates)
    return _side_by_side(
        _fit_one, [(Path(args.archive_root), Path(args.scan_dir), r, commit) for r in reps]
    )


def cmd_blocks(args: argparse.Namespace) -> int:
    """Print the scan array's table: index, replicate, chunks."""
    blocks = scan_blocks(_grid(), _REPLICATES)
    for i, b in enumerate(blocks):
        print(f"{i:3d}  rep {b.replicate}  chunks {b.chunks[0].index}-{b.chunks[-1].index}")
    print(f"{len(blocks)} blocks, array indices 0-{len(blocks) - 1}")
    return 0


def cmd_scan(args: argparse.Namespace) -> int:
    """Scan one block's chunks not yet saved, saving each as it finishes."""
    commit = _start()
    blocks = scan_blocks(_grid(), _REPLICATES)
    if not 0 <= args.index < len(blocks):
        raise SystemExit(f"FATAL: index {args.index} outside 0-{len(blocks) - 1}")
    block = blocks[args.index]
    scan_dir = Path(args.scan_dir)
    archive = _archive(Path(args.archive_root), block.replicate)
    if not (replicate_dir(scan_dir, block.replicate) / FIT_RECORD).exists():
        raise SystemExit(f"FATAL: rep {block.replicate} is not fitted")
    fitted = _fitted_archive(scan_dir, block.replicate)
    if fitted is None or Path(fitted).resolve() != archive.resolve():
        # Chunks scanned from another archive than the fit's were composed as its (lens 4, S1).
        raise SystemExit(f"FATAL: rep {block.replicate} was fitted on {fitted}, not {archive}")
    fit = load_fit(replicate_dir(scan_dir, block.replicate) / "fit.pkl")
    started, t0 = datetime.now(timezone.utc), time.perf_counter()
    skipped = scan_and_save_chunks(
        archive,
        fit,
        _grid(),
        block.chunks,
        scan_dir,
        block.replicate,
        workers=args.workers,
        git_head=commit,
    )
    stamp = started.strftime("%Y%m%dT%H%M%S")
    try:
        unmoved(commit, Path(__file__))
    except RuntimeError as exc:
        raise SystemExit(f"FATAL: {exc}") from None
    _write_json(
        replicate_dir(scan_dir, block.replicate) / block_record_name(args.index, stamp),
        {
            "index": args.index,
            "replicate": block.replicate,
            "chunks_scanned": sorted(skipped),
            "windows_skipped": {str(k): v for k, v in sorted(skipped.items())},
            "provenance": run_provenance(
                started=started,
                wall_s=time.perf_counter() - t0,
                workers=args.workers,
                git_head=commit,
            ),
        },
    )
    print(f"block {args.index}: scanned chunks {sorted(skipped)}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    """Print each replicate's progress: archive, fit, chunks."""
    root, scan_dir = Path(args.archive_root), Path(args.scan_dir)
    chunks = scan_chunks(_grid())
    for r in _REPLICATES:
        emitted = (replicate_dir(root, r) / EMIT_RECORD).exists()
        fitted = (replicate_dir(scan_dir, r) / FIT_RECORD).exists()
        recorded = recorded_chunks(scan_dir, r)
        done = sum(c.index in recorded and chunk_path(scan_dir, r, c).exists() for c in chunks)
        print(f"rep {r}: emitted={emitted} fitted={fitted} chunks {done}/{len(chunks)}")
    return 0


def main() -> int:
    """Parse arguments and dispatch."""
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("emit")
    e.add_argument("--archive-root", required=True)
    e.add_argument("--replicates", type=int, nargs="+", required=True)
    e.add_argument("--calendar", default=None, help="the main-set calendar (recall replicate)")
    e.set_defaults(fn=cmd_emit)
    f = sub.add_parser("fit")
    f.add_argument("--archive-root", required=True)
    f.add_argument("--scan-dir", required=True)
    f.add_argument("--replicates", type=int, nargs="+", required=True)
    f.set_defaults(fn=cmd_fit)
    b = sub.add_parser("blocks")
    b.set_defaults(fn=cmd_blocks)
    s = sub.add_parser("scan")
    s.add_argument("--index", type=int, required=True)
    s.add_argument("--archive-root", required=True)
    s.add_argument("--scan-dir", required=True)
    s.add_argument("--workers", type=int, default=1)
    s.set_defaults(fn=cmd_scan)
    t = sub.add_parser("status")
    t.add_argument("--archive-root", required=True)
    t.add_argument("--scan-dir", required=True)
    t.set_defaults(fn=cmd_status)
    args = ap.parse_args()
    return int(args.fn(args))


if __name__ == "__main__":
    raise SystemExit(main())
