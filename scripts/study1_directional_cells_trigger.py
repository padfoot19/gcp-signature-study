r"""Run §7.6's directional cells at lock-in for §10's Test B trigger, and compose their verdict.

Why this exists
---------------
§10's Test B trigger reads each of §7.6's directional cells beside the event-set curve (amendment
2026-11-14, third entry), and K registers Test B's family-wise control from both. The cells had no
lock-in verdict; the owner decided on 2026-11-29 that their lock-in re-run writes one the gate
audits and K's writer reads. The construction, the seed, the records and the verdict's audit are
:mod:`gcpsig.controls.runners.directional_cells_trigger`; this is its command line, with the commit
every record names. It runs after the registration commit R, from a clone pinned at R, with the §9
calibration and before K; it reads no archive file.

Steps
-----
- ``run --cell-index I --out DIR``: cell ``I`` of the six (one array subjob a cell), replicates
  ``0 .. N_SIM - 1`` at the registered geometry, each appended as it finishes to
  ``DIR/<label>.jsonl`` as ``{"git_commit", "record"}``. Resumable: a replicate already recorded at
  this commit is not drawn again; a file holding another commit's line is refused, and an
  unfinished last line (a killed write) is cut before the next is appended. ``--n-sim`` limits the
  replicates for a timing pilot only: ``compose`` reads exactly ``N_SIM``.
- ``compose --out DIR``: every cell's lines, each at this commit; the cells composed and their
  triggers read (:func:`~gcpsig.controls.runners.directional_cells_trigger.
  compose_directional_cells`); the verdict written once to ``DIR/directional_cells_trigger.json``
  and read back as the gate reads it. It goes into the verdict directory K is composed from.
- ``status --out DIR``: each cell's recorded replicates.

Every step that records refuses a tree that cannot vouch for a run, and checks that nothing moved
before each record (:func:`gcpsig.controls.runners._verdict.start_state`, :func:`~gcpsig.controls.
runners._verdict.unmoved`). A refusal exits 1.

The job is ``scripts/hpc/lockin/study1_directional_cells_trigger.pbs``, pinned at R.

Usage::

    python scripts/study1_directional_cells_trigger.py run --cell-index 0 --workers 12 --out DIR
    python scripts/study1_directional_cells_trigger.py compose --out DIR
    python scripts/study1_directional_cells_trigger.py status --out DIR
"""

from __future__ import annotations

import os

# One BLAS thread per worker; the job exports these too.
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import argparse
import json
import sys
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from gcpsig.controls.runners._verdict import read_verdict_envelope, start_state, unmoved
from gcpsig.controls.runners.directional_cells_trigger import (
    VERDICT_FILE,
    compose_directional_cells,
    measure_trigger_replicate,
    read_directional_cells_verdict,
    trigger_cells,
    write_directional_cells_verdict,
)
from gcpsig.controls.runners.level_locus_verification import N_SIM, Cell

#: The refusals the library raises; each exits with its message and status 1.
_REFUSED = (ValueError, TypeError, FileExistsError, FileNotFoundError, RuntimeError)


def _start() -> str:
    """Return the commit the records will name, or exit if the code cannot vouch for a run."""
    try:
        return start_state(Path(__file__))
    except RuntimeError as exc:
        raise SystemExit(f"FATAL: {exc}") from None


def _end_check(commit: str) -> None:
    """Refuse a record whose code moved since the step started (:func:`unmoved`)."""
    unmoved(commit, Path(__file__))


def _cell_file(out: Path, cell: Cell) -> Path:
    return out / f"{cell.label}.jsonl"


def read_lines(path: Path) -> list[dict[str, Any]]:
    """Return a cell file's lines; an unfinished last line (no newline) is not read.

    Raises
    ------
    ValueError
        If a finished line is not a JSON object with ``git_commit`` and ``record``.
    """
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    finished = text if text.endswith("\n") else text[: text.rfind("\n") + 1]
    lines = []
    for number, line in enumerate(finished.splitlines(), start=1):
        try:
            doc = json.loads(line)
        except json.JSONDecodeError:
            raise ValueError(f"{path}:{number} is not a JSON line") from None
        if not isinstance(doc, dict) or set(doc) != {"git_commit", "record"}:
            raise ValueError(f"{path}:{number} is not a record line")
        lines.append(doc)
    return lines


def _cut_unfinished(path: Path) -> None:
    """Drop an unfinished last line, so the next append starts a line of its own."""
    if not path.exists():
        return
    text = path.read_text(encoding="utf-8")
    if text and not text.endswith("\n"):
        path.write_text(text[: text.rfind("\n") + 1], encoding="utf-8")


def _one(args: tuple[int, int]) -> dict[str, Any]:
    cell_index, replicate = args
    return measure_trigger_replicate(trigger_cells()[cell_index], replicate)


def cmd_run(args: argparse.Namespace) -> int:
    """Draw the cell's replicates not yet recorded at this commit, appending each as it finishes."""
    commit = _start()
    cells = trigger_cells()
    if not 0 <= args.cell_index < len(cells):
        raise ValueError(f"--cell-index {args.cell_index} is outside the {len(cells)} cells")
    if not 1 <= args.n_sim <= N_SIM:
        raise ValueError(f"--n-sim must lie in 1 .. {N_SIM}; got {args.n_sim}")
    cell = cells[args.cell_index]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    path = _cell_file(out, cell)
    _cut_unfinished(path)
    lines = read_lines(path)
    others = sorted({line["git_commit"] for line in lines} - {commit})
    if others:
        raise ValueError(
            f"{path} holds records of {others}; a run's records are one commit's, so start a new "
            "output directory"
        )
    done = {line["record"]["replicate"] for line in lines}
    todo = [i for i in range(args.n_sim) if i not in done]
    print(f"{cell.label}: {len(done)} recorded, {len(todo)} to draw", flush=True)

    def append(record: dict[str, Any]) -> None:
        _end_check(commit)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"git_commit": commit, "record": record}) + "\n")
            handle.flush()

    if args.workers <= 1:
        for replicate in todo:
            append(_one((args.cell_index, replicate)))
    else:
        # Spawned once and never recycled (the 3.11 max_tasks_per_child hang).
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            futures = [pool.submit(_one, (args.cell_index, r)) for r in todo]
            for future in as_completed(futures):
                append(future.result())
    print(f"{cell.label}: done", flush=True)
    return 0


def cmd_compose(args: argparse.Namespace) -> int:
    """Compose every cell's records into the verdict, write it once, and read it back."""
    commit = _start()
    out = Path(args.out)
    records: dict[str, list[dict[str, Any]]] = {}
    for cell in trigger_cells():
        lines = read_lines(_cell_file(out, cell))
        others = sorted({line["git_commit"] for line in lines} - {commit})
        if others:
            raise ValueError(f"{cell.label}: records of {others}, not of this commit {commit}")
        records[cell.label] = [line["record"] for line in lines]
    result = compose_directional_cells(records)
    _end_check(commit)
    path = out / VERDICT_FILE
    write_directional_cells_verdict(result, path, git_commit=commit, notes=args.notes)
    try:
        readings = read_directional_cells_verdict(read_verdict_envelope(path))
    except ValueError as exc:
        raise SystemExit(f"the verdict was written and does not read: {exc}") from None
    for reading in readings:
        print(
            f"{reading.injection}: level {reading.level}, maxT {reading.max_statistic_rejections} "
            f"and Bonferroni {reading.bonferroni_rejections} of {reading.n_replicates}, "
            f"discordant {reading.bonferroni_only}/{reading.max_statistic_only}, McNemar p "
            f"{reading.mcnemar_p:.4g}, fired {reading.fired}"
        )
    print(f"wrote {path}: any cell fired = {result.any_fired}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    """Print each cell's recorded replicates."""
    out = Path(args.out)
    status = {cell.label: len(read_lines(_cell_file(out, cell))) for cell in trigger_cells()}
    status["verdict"] = int((out / VERDICT_FILE).is_file())
    print(json.dumps(status, indent=1))
    return 0


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--cell-index", type=int, required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--workers", type=int, default=1)
    r.add_argument("--n-sim", type=int, default=N_SIM, help="a timing pilot only")
    r.set_defaults(fn=cmd_run)
    c = sub.add_parser("compose")
    c.add_argument("--out", required=True)
    c.add_argument("--notes", default="")
    c.set_defaults(fn=cmd_compose)
    s = sub.add_parser("status")
    s.add_argument("--out", required=True)
    s.set_defaults(fn=cmd_status)
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments and run one step; a refusal exits 1 with its reason."""
    args = _parser().parse_args(argv)
    try:
        return int(args.fn(args))
    except _REFUSED as exc:
        raise SystemExit(f"refused: {type(exc).__name__}: {exc}") from None


if __name__ == "__main__":
    sys.exit(main())
