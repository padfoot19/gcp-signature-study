"""Run and evaluate the pre-committed §7.6 persistence-conjunct verification.

The plan, the criteria and the seed live in
:mod:`gcpsig.controls.runners.level_locus_persistence_verification`; this is only the runner.

``run --cell-index I``
    Run cell ``I`` of the plan (one PBS array subjob per cell). Resumable: each finished
    replicate is appended to ``<out>/<label>.jsonl`` and flushed, and a restart skips the
    replicate indices already there. ``--n-sim`` exists for smoke runs only — :func:`evaluate`
    requires exactly the planned count in every gated cell, so a short gated cell fails; a reported
    cell is read at whatever count it has, and the verdict's ``n_sim`` is the plan's, not a count.
    The recorded run had 200 in every cell (the ``scripts/`` round, chunk 3, C4).

``evaluate``
    Read every cell's records, apply the four pre-committed criteria and write
    ``<out>/verdict.json``. Exit status 0 on PASS, 1 on FAIL.

Before any re-run
-----------------
The recorded run is the record (``docs/phase6_diagnostics.md``), and five gaps are owed a fix
before this script runs again (the ``scripts/`` round, chunk 3, lens 3, I4 and I5; lens 7):

- **Provenance.** Its driver's guard reads tracked files only, this script makes no start check,
  and neither the records nor ``verdict.json`` name a commit; ``evaluate`` imports whatever
  ``gcpsig`` its interpreter finds. The code that judged the recorded run is therefore not
  recorded. The runner file differs from its pin only by refactors, but code it imports has moved
  since, so an ``evaluate`` at HEAD is not a re-reading of the recorded run.
- **Resume.** It survives a kill between lines only: a short write (quota, a full disk) leaves a
  torn last line, which stops both ``run`` and ``evaluate`` with a traceback.
- **A crashed** ``evaluate`` leaves any earlier ``verdict.json`` in place, and exits with the FAIL
  status.
- **Completeness** counts a gated cell's replicates, not its planned indices.
- **The exit status** ``evaluate`` returns, 1 on a FAIL, is the one thing a hand-run reads, and no
  test checks it: returning 0 on a FAIL passes every test while printing "VERDICT: FAIL".

Usage::

    uv run python scripts/study1_level_locus_persistence_verification.py run --cell-index 0 --workers 12 --out DIR
    uv run python scripts/study1_level_locus_persistence_verification.py evaluate --out DIR
"""

from __future__ import annotations

import os

# One BLAS thread per worker by default; the PBS script also exports these.
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from gcpsig.controls.runners import level_locus_persistence_verification as verification


def _read_records(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    records = []
    for line in path.read_text().splitlines():
        if line.strip():
            records.append(json.loads(line))
    return records


def _unique_by_replicate(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One record per replicate index. Replicates are deterministic, so duplicates are identical."""
    seen: dict[int, dict[str, Any]] = {}
    for r in records:
        seen.setdefault(int(r["replicate"]), r)
    return [seen[i] for i in sorted(seen)]


def _one(args: tuple[int, int]) -> dict[str, Any]:
    cell_index, replicate = args
    cell = verification.verification_plan()[cell_index]
    return verification.measure_replicate(cell, replicate)


def cmd_run(args: argparse.Namespace) -> int:
    """Run the replicates of one cell that are not already on disk."""
    plan = verification.verification_plan()
    cell = plan[args.cell_index]
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{cell.label}.jsonl"
    done = {int(r["replicate"]) for r in _read_records(path)}
    n_sim = verification.N_SIM if args.n_sim is None else args.n_sim
    todo = [i for i in range(n_sim) if i not in done]
    print(
        f"cell {args.cell_index} {cell.label}: {len(done)} on disk, {len(todo)} to run "
        f"(N_SIM={n_sim}, seed={verification.SEED}, workers={args.workers})",
        flush=True,
    )
    t0 = time.time()
    with path.open("a") as fh, ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(_one, (args.cell_index, i)) for i in todo]
        for k, fut in enumerate(as_completed(futures), start=1):
            record = fut.result()
            fh.write(json.dumps(record) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
            if k % 10 == 0 or k == len(todo):
                print(f"  {k}/{len(todo)} replicates [{time.time() - t0:.0f}s]", flush=True)
    return 0


def cmd_evaluate(args: argparse.Namespace) -> int:
    """Apply the pre-committed criteria to every cell's records and write the verdict."""
    out_dir = Path(args.out)
    records = {
        cell.label: _unique_by_replicate(_read_records(out_dir / f"{cell.label}.jsonl"))
        for cell in verification.verification_plan()
    }
    verdict = verification.evaluate(records)
    for s in verdict.summaries:
        q = s.get("persistence_share_quantiles", {})
        print(
            f"{s['label']:<40} {s['role']:<7} n={s['n']:<3} degen={s['n_degenerate']:<2} "
            f"base={s['n_base']:<3} removed={s['n_removed']:<3} locus={s['locus']} "
            f"pi[min,med,max]=[{q.get('0', float('nan')):.3f}, {q.get('0.5', float('nan')):.3f}, "
            f"{q.get('1', float('nan')):.3f}]"
        )
    print("VERDICT:", "PASS" if verdict.passed else "FAIL")
    for failure in verdict.failures:
        print("  -", failure)
    (out_dir / "verdict.json").write_text(
        json.dumps(
            {
                "passed": verdict.passed,
                "failures": list(verdict.failures),
                "summaries": list(verdict.summaries),
                "seed": verification.SEED,
                "n_sim": verification.N_SIM,
            },
            indent=1,
        )
    )
    return 0 if verdict.passed else 1


def main() -> int:
    """Dispatch a subcommand."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run")
    run.add_argument("--cell-index", type=int, required=True)
    run.add_argument("--workers", type=int, default=12)
    run.add_argument("--out", required=True)
    run.add_argument(
        "--n-sim", type=int, default=None, help="smoke runs only; evaluate needs N_SIM"
    )
    ev = sub.add_parser("evaluate")
    ev.add_argument("--out", required=True)
    args = parser.parse_args()
    return {"run": cmd_run, "evaluate": cmd_evaluate}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
