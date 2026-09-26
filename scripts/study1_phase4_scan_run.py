r"""Run §6.8.5's real-scan replicates (item 4 of 2026-09-26): emit, fit once, scan in chunks.

The orchestration is ``gcpsig.controls.phase4_scan_run`` and is tested there; this is its command
line, plus the provenance a cluster record needs. (a-iv)'s null replicates are 0-2 and (c) reads
the first of them. The recall replicate (3) is refused here until its generator-(ii) plant
magnitude is settled: the amendment names the generator and the placements, not the magnitude.

Usage::

    python scripts/study1_phase4_scan_run.py emit --archive-root A --replicates 0 1 2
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

from gcpsig.controls.phase4_control_run import production_plan, run_provenance
from gcpsig.controls.phase4_fields import ControlGrid
from gcpsig.controls.phase4_scan_run import (
    FIDELITY_REPLICATE_IDS,
    chunk_path,
    emit_replicate,
    fit_replicate,
    load_fit,
    replicate_dir,
    replicate_seed,
    save_fit,
    scan_and_save_chunks,
    scan_blocks,
    scan_chunks,
)

_EMITTED = "emitted.json"


def _grid() -> ControlGrid:
    return production_plan().grid


def _archive(root: Path, replicate: int) -> Path:
    return replicate_dir(root, replicate) / "archive"


def _replicates(values: list[int]) -> list[int]:
    refused = sorted(set(values) - set(FIDELITY_REPLICATE_IDS))
    if refused:
        raise SystemExit(
            f"FATAL: replicates {refused} are not (a-iv)'s null replicates "
            f"{list(FIDELITY_REPLICATE_IDS)}; the recall replicate waits on its plant magnitude"
        )
    return sorted(set(values))


def _write_json(path: Path, doc: dict[str, Any]) -> None:
    with path.open("x", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, default=str)


def _emit_one(job: tuple[Path, int]) -> str:
    root, replicate = job
    marker = replicate_dir(root, replicate) / _EMITTED
    if marker.exists():
        return f"rep {replicate}: emitted already; skipping"
    archive = _archive(root, replicate)
    if archive.exists():
        shutil.rmtree(archive)  # a job killed mid-emission; the marker is written last
    started, t0 = datetime.now(timezone.utc), time.perf_counter()
    report = emit_replicate(archive, _grid(), replicate)
    _write_json(
        marker,
        {
            "replicate": replicate,
            "seed": replicate_seed(replicate),
            "days": report.days_processed,
            "egg_seconds": report.total_egg_seconds,
            "years": [y.year for y in report.years],
            "provenance": run_provenance(
                started=started, wall_s=time.perf_counter() - t0, workers=1
            ),
        },
    )
    return f"rep {replicate}: {report.days_processed} days in {time.perf_counter() - t0:.0f} s"


def _fit_one(job: tuple[Path, Path, int]) -> str:
    root, scan_dir, replicate = job
    out = replicate_dir(scan_dir, replicate)
    if (out / "fit.pkl").exists():
        return f"rep {replicate}: fitted already; skipping"
    if not (replicate_dir(root, replicate) / _EMITTED).exists():
        raise RuntimeError(f"rep {replicate}: no complete archive to fit on")
    out.mkdir(parents=True, exist_ok=True)
    started, t0 = datetime.now(timezone.utc), time.perf_counter()
    fit = fit_replicate(
        _archive(root, replicate), _grid(), replicate_dir(root, replicate) / "cache"
    )
    save_fit(fit, out / "fit.pkl")
    _write_json(
        out / "fit.json",
        {
            "replicate": replicate,
            "n_holdout": len(fit.holdout_window_starts),
            "n_holdout_signatures_fit": fit.n_holdout_signatures_fit,
            "cache_key": fit.cache_key,
            "provenance": run_provenance(
                started=started, wall_s=time.perf_counter() - t0, workers=1
            ),
        },
    )
    return f"rep {replicate}: fitted on {fit.n_holdout_signatures_fit} holdout windows"


def _side_by_side(fn: Any, jobs: list[Any]) -> int:
    with mp.get_context("fork").Pool(len(jobs)) as pool:
        for line in pool.imap_unordered(fn, jobs):
            print(line, flush=True)
    return 0


def cmd_emit(args: argparse.Namespace) -> int:
    """Emit the replicates' archives, one process each."""
    root = Path(args.archive_root)
    reps = _replicates(args.replicates)
    for r in reps:
        replicate_dir(root, r).mkdir(parents=True, exist_ok=True)
    return _side_by_side(_emit_one, [(root, r) for r in reps])


def cmd_fit(args: argparse.Namespace) -> int:
    """Fit each replicate's scorer once, one process each."""
    reps = _replicates(args.replicates)
    return _side_by_side(
        _fit_one, [(Path(args.archive_root), Path(args.scan_dir), r) for r in reps]
    )


def cmd_blocks(args: argparse.Namespace) -> int:
    """Print the scan array's table: index, replicate, chunks."""
    blocks = scan_blocks(_grid(), FIDELITY_REPLICATE_IDS)
    for i, b in enumerate(blocks):
        print(f"{i:3d}  rep {b.replicate}  chunks {b.chunks[0].index}-{b.chunks[-1].index}")
    print(f"{len(blocks)} blocks, array indices 0-{len(blocks) - 1}")
    return 0


def cmd_scan(args: argparse.Namespace) -> int:
    """Scan one block's chunks not yet saved, saving each as it finishes."""
    blocks = scan_blocks(_grid(), FIDELITY_REPLICATE_IDS)
    if not 0 <= args.index < len(blocks):
        raise SystemExit(f"FATAL: index {args.index} outside 0-{len(blocks) - 1}")
    block = blocks[args.index]
    scan_dir = Path(args.scan_dir)
    fit = load_fit(replicate_dir(scan_dir, block.replicate) / "fit.pkl")
    started, t0 = datetime.now(timezone.utc), time.perf_counter()
    skipped = scan_and_save_chunks(
        _archive(Path(args.archive_root), block.replicate),
        fit,
        _grid(),
        block.chunks,
        scan_dir,
        block.replicate,
        workers=args.workers,
    )
    stamp = started.strftime("%Y%m%dT%H%M%S")
    _write_json(
        replicate_dir(scan_dir, block.replicate) / f"block_{args.index:02d}_{stamp}.json",
        {
            "index": args.index,
            "replicate": block.replicate,
            "chunks_scanned": sorted(skipped),
            "windows_skipped": {str(k): v for k, v in sorted(skipped.items())},
            "provenance": run_provenance(
                started=started, wall_s=time.perf_counter() - t0, workers=args.workers
            ),
        },
    )
    print(f"block {args.index}: scanned chunks {sorted(skipped)}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    """Print each replicate's progress: archive, fit, chunks."""
    root, scan_dir = Path(args.archive_root), Path(args.scan_dir)
    chunks = scan_chunks(_grid())
    for r in FIDELITY_REPLICATE_IDS:
        emitted = (replicate_dir(root, r) / _EMITTED).exists()
        fitted = (replicate_dir(scan_dir, r) / "fit.pkl").exists()
        done = sum(chunk_path(scan_dir, r, c).exists() for c in chunks)
        print(f"rep {r}: emitted={emitted} fitted={fitted} chunks {done}/{len(chunks)}")
    return 0


def main() -> int:
    """Parse arguments and dispatch."""
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("emit")
    e.add_argument("--archive-root", required=True)
    e.add_argument("--replicates", type=int, nargs="+", required=True)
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
