r"""Run §6.9.9's validation: Phase 5's (v) edge at the battery geometry, and §6.9.9's power there.

Why this exists
---------------
§9.4 records §6.9.9's validation as its own, and §10 demotes §6.9.9 on a shortfall; amendment
2026-12-03 (first and second entries) specified it. The construction, the schedule and the verdict
are :mod:`gcpsig.controls.runners.mask_family_validation`; this is its command line, with the
commit every record names. It reads no archive file.

Steps
-----
- ``plan --battery-plan FILE --provisional M --out DIR``: the battery calibration's plan (its
  ``main_thinned`` geometry), the provisional point, written once to ``DIR/plan.json``. The final
  run's is the battery lock-in's central plan, the file its ``plan`` step reads as
  ``--central-plan``, which refuses a validation whose ``battery_plan_sha256`` is another's
  (``scripts/study1_battery_lockin.py``, 2026-12-06).
  ``--exploratory-reason`` with ``--permutations`` below 10,000 plans a pilot. A plan with no
  reason is the lock-in run's, and is refused unless it is at the design measurement's provisional
  point (8.739, ``docs/alternatives_diagnostics.md`` 2026-12-04) and on a battery plan built at the
  battery lock's central seed (amendment 2026-12-06, second entry;
  :func:`gcpsig.controls.runners.mask_family_validation.lock_plan_failures`). The ``run`` and
  ``compose`` steps refuse such a plan again, as written to ``DIR/plan.json``, so a plan edited
  after this step makes no lock-in record. A pilot is free of both. The guard is here, not in
  ``scripts/hpc/calibration/study1_mask_family_validation_vanda.pbs``: the driver is what every
  launch runs, the job file only one of them.
- ``table --out DIR``: Phase 5's null table at the geometry's roster sizes, written once to
  ``DIR/table.json``. Every other reading step reads it.
- ``design --multiples 0.3,1,3 --sets N --out DIR``: the design measurement that fixes the
  provisional point, before R: the genuine simulation at each multiple, recorded under
  ``DIR/design/``. Exploratory: no verdict reads it.
- ``run --name NAME --out DIR`` (or ``--index K``): one due run's sets not yet recorded at this
  commit, each appended as it finishes to ``DIR/<NAME>.jsonl``. ``--sets`` limits a pilot.
- ``compose --out DIR``: the verdict, written once to ``DIR/mask_family_validation.json``.
- ``status --out DIR``: each run's recorded sets, and what is due.

Every recording step refuses a tree that cannot vouch for a run and checks that nothing moved
before each record (:func:`gcpsig.controls.runners._verdict.start_state`, ``unmoved``).

Usage::

    python scripts/study1_mask_family_validation.py plan --battery-plan P --provisional 3 --out D
    python scripts/study1_mask_family_validation.py table --out D
    python scripts/study1_mask_family_validation.py design --multiples 0.3,1,3,10 --sets 40 \
        --workers 36 --out D
"""

from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing
import sys
import time
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import numpy as np

from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners import mask_family_validation as mv
from gcpsig.controls.runners._verdict import start_state, unmoved, write_verdict
from gcpsig.mmd.permutation import B_PREREG, require_prereg_permutations
from gcpsig.network.phase5 import NullTable, null_moments

PLAN_FILE = "plan.json"
TABLE_FILE = "table.json"
VERDICT_FILE = "mask_family_validation.json"
_REFUSED = (ValueError, TypeError, FileExistsError, FileNotFoundError, RuntimeError, KeyError)


def _start() -> str:
    try:
        return start_state(Path(__file__))
    except RuntimeError as exc:
        raise SystemExit(f"FATAL: {exc}") from None


def _plan(out: Path) -> dict[str, Any]:
    plan = json.loads((out / PLAN_FILE).read_text(encoding="utf-8"))
    if not isinstance(plan, dict) or plan.get("control_id") != mv.CONTROL_ID:
        raise ValueError(f"{out / PLAN_FILE} is not a §6.9.9 validation plan")
    return plan


def _battery_plan(plan: dict[str, Any]) -> dict[str, Any]:
    path = Path(plan["battery_plan"])
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != plan["battery_plan_sha256"]:
        raise ValueError(f"{path} is not the battery plan this plan was written on")
    doc: dict[str, Any] = json.loads(data)
    return doc


def _events(plan: dict[str, Any]) -> tuple[mv.ValidationEvent, ...]:
    return mv.events_from_battery_plan(_battery_plan(plan))


def _refuse_off_lock(plan: dict[str, Any], battery_plan: dict[str, Any]) -> None:
    """Refuse a lock-in plan off the provisional point or off the battery lock's central plan."""
    failures = mv.lock_plan_failures(
        provisional=plan["provisional"],
        battery_plan=battery_plan,
        exploratory_reason=plan["exploratory_reason"],
    )
    if failures:
        raise ValueError("the lock-in run may not start: " + "; ".join(failures))


def _table(out: Path) -> NullTable:
    raw = json.loads((out / TABLE_FILE).read_text(encoding="utf-8"))
    return NullTable(
        draws=int(raw["draws"]),
        moments={
            (int(k.split(",")[0]), int(k.split(",")[1])): np.asarray(v, dtype=np.float64)
            for k, v in raw["moments"].items()
        },
    )


def cmd_plan(args: argparse.Namespace) -> int:
    """Fix the geometry and the provisional point, once."""
    out = Path(args.out)
    battery = Path(args.battery_plan).resolve()
    battery_plan = json.loads(battery.read_text(encoding="utf-8"))
    events = mv.events_from_battery_plan(battery_plan)
    b = B_PREREG if args.permutations is None else int(args.permutations)
    require_prereg_permutations(
        b, context="§6.9.9's validation", exploratory_reason=args.exploratory_reason
    )
    plan = {
        "control_id": mv.CONTROL_ID,
        "battery_plan": str(battery),
        "battery_plan_sha256": hashlib.sha256(battery.read_bytes()).hexdigest(),
        "provisional": float(args.provisional),
        "n_events": len(events),
        "n_permutations": b,
        "table_draws": int(args.table_draws),
        "exploratory_reason": args.exploratory_reason,
    }
    _refuse_off_lock(plan, battery_plan)
    out.mkdir(parents=True, exist_ok=True)
    write_exclusive(out / PLAN_FILE, (json.dumps(plan, indent=2) + "\n").encode("utf-8"))
    print(f"planned: {len(events)} events, provisional point {args.provisional}, B = {b}")
    return 0


def _key(n: int, draws: int) -> tuple[int, list[list[float]]]:
    """One key of the table, drawn as :func:`gcpsig.network.phase5.build_null_table` draws it."""
    moments = null_moments(
        np.ones((mv.T_SECONDS, n), dtype=bool),
        draws=draws,
        seed=np.random.SeedSequence([mv.TABLE_SEED, n, mv.T_SECONDS]),
    )
    return n, np.asarray(moments).tolist()


def cmd_table(args: argparse.Namespace) -> int:
    """Draw Phase 5's null table for the geometry's roster sizes, once, a key a worker."""
    out = Path(args.out)
    plan = _plan(out)
    started = time.monotonic()
    sizes = sorted({len(e.eggs) for e in _events(plan)})
    draws = int(plan["table_draws"])
    moments: dict[str, list[list[float]]] = {}
    context = multiprocessing.get_context("fork")
    with ProcessPoolExecutor(max_workers=max(1, args.workers), mp_context=context) as pool:
        for future in as_completed([pool.submit(_key, n, draws) for n in sizes]):
            n, m = future.result()
            moments[f"{n},{mv.T_SECONDS}"] = m
            print(f"table key {n}: {time.monotonic() - started:.0f} s", flush=True)
    raw = {
        "draws": draws,
        "moments": dict(sorted(moments.items())),
        "seconds": time.monotonic() - started,
    }
    write_exclusive(out / TABLE_FILE, (json.dumps(raw) + "\n").encode("utf-8"))
    print(f"table: {len(moments)} keys in {raw['seconds']:.0f} s")
    return 0


_WORKER: dict[str, Any] = {}


def _one(simulation: str, multiple: float, replicate: int, stage: str) -> dict[str, Any]:
    """Read one set: the search and the design read Phase 5 alone, a final run §6.9.9 alone."""
    w = _WORKER
    started = time.monotonic()
    final = stage == "final"
    record = mv.read_set(
        w["events"],
        simulation,  # type: ignore[arg-type]
        multiple,
        replicate,
        table=w["table"],
        phase5=not final,
        mask=final,
        n_permutations=int(w["plan"]["n_permutations"]),
        exploratory_reason=w["plan"]["exploratory_reason"],
    )
    return {**record, "seconds": time.monotonic() - started}


def _read_lines(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    finished = text if text.endswith("\n") else text[: text.rfind("\n") + 1]
    return [json.loads(line) for line in finished.splitlines()]


def _draw(
    path: Path,
    commit: str,
    simulation: str,
    multiple: float,
    replicates: Sequence[int],
    workers: int,
    stage: str,
) -> None:
    def append(record: dict[str, Any]) -> None:
        unmoved(commit, Path(__file__))
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"git_commit": commit, "record": record}) + "\n")
        print(f"{path.stem} set {record['replicate']}: {record['seconds']:.0f} s", flush=True)

    if workers <= 1:
        for r in replicates:
            append(_one(simulation, multiple, r, stage))
        return
    context = multiprocessing.get_context("fork")
    with ProcessPoolExecutor(max_workers=workers, mp_context=context) as pool:
        futures = [pool.submit(_one, simulation, multiple, r, stage) for r in replicates]
        for future in as_completed(futures):
            append(future.result())


def _prepare(out: Path) -> dict[str, Any]:
    plan = _plan(out)
    _WORKER.update(plan=plan, events=_events(plan), table=_table(out))
    return plan


def cmd_design(args: argparse.Namespace) -> int:
    """Read the genuine simulation at each design multiple: the provisional point's measurement."""
    commit = _start()
    out = Path(args.out)
    _prepare(out)
    (out / "design").mkdir(exist_ok=True)
    for multiple in (float(m) for m in args.multiples.split(",")):
        path = out / "design" / f"genuine_{multiple:g}.jsonl"
        done = {line["record"]["replicate"] for line in _read_lines(path)}
        todo = [r for r in range(args.sets) if r not in done]
        _draw(path, commit, "genuine", multiple, todo, args.workers, "design")
    return 0


def completed_runs(out: Path, commit: str) -> dict[str, list[dict[str, Any]]]:
    """Return every run whose sets are all recorded at ``commit``; a partial run is left out.

    Raises
    ------
    ValueError
        If a file holds another commit's line, or a replicate twice.
    """
    runs = {}
    for path in sorted(out.glob("*.jsonl")):
        lines = _read_lines(path)
        if any(line["git_commit"] != commit for line in lines):
            raise ValueError(f"{path.name}: records of another commit than {commit}")
        records = sorted((line["record"] for line in lines), key=lambda r: r["replicate"])
        reps = [r["replicate"] for r in records]
        if len(set(reps)) != len(reps):
            raise ValueError(f"{path.name}: a replicate recorded twice")
        want = mv.FINAL_SETS if path.stem.startswith("final_") else mv.SEARCH_SETS
        if len(records) == want:
            runs[path.stem] = records
    return runs


def cmd_run(args: argparse.Namespace) -> int:
    """Draw one due run's sets not yet recorded at this commit."""
    commit = _start()
    out = Path(args.out)
    plan = _prepare(out)
    _refuse_off_lock(plan, _battery_plan(plan))
    due = mv.next_runs(completed_runs(out, commit), float(plan["provisional"]))
    if args.index is not None:
        if not 0 <= args.index < len(due):
            raise ValueError(f"--index {args.index} is outside the {len(due)} runs due")
        spec = due[args.index]
    else:
        named = {s.name: s for s in due}
        if args.name not in named:
            raise ValueError(f"{args.name} is not due; due: {sorted(named)}")
        spec = named[args.name]
    sets = spec.sets if args.sets is None else args.sets
    path = out / f"{spec.name}.jsonl"
    done = {line["record"]["replicate"] for line in _read_lines(path)}
    todo = [r for r in range(sets) if r not in done]
    print(f"{spec.name}: {len(done)} recorded, {len(todo)} to draw", flush=True)
    _draw(path, commit, spec.simulation, spec.multiple, todo, args.workers, spec.stage)
    return 0


def cmd_compose(args: argparse.Namespace) -> int:
    """Compose the verdict and write it once."""
    commit = _start()
    out = Path(args.out)
    plan = _plan(out)
    _refuse_off_lock(plan, _battery_plan(plan))
    echo = {
        "n_permutations": int(plan["n_permutations"]),
        "table_draws": int(plan["table_draws"]),
        "battery_plan_sha256": plan["battery_plan_sha256"],
        "n_events": int(plan["n_events"]),
        "stream": mv.STREAM,
        "exploratory_reason": plan["exploratory_reason"],
    }
    verdict = mv.compose_validation(
        completed_runs(out, commit), provisional=float(plan["provisional"]), config_echo=echo
    )
    unmoved(commit, Path(__file__))
    write_verdict(verdict, out / VERDICT_FILE, control_id=mv.CONTROL_ID, git_commit=commit)
    print(f"wrote {out / VERDICT_FILE}: passed {verdict.passed} {verdict.reasons}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    """Print each run's recorded sets and what is due."""
    out = Path(args.out)
    plan = _plan(out)
    for path in sorted(out.glob("*.jsonl")):
        print(path.stem, len(_read_lines(path)))
    for path in sorted((out / "design").glob("*.jsonl")) if (out / "design").exists() else []:
        records = [line["record"] for line in _read_lines(path)]
        k = sum(r["phase5_p"] < mv.ALPHA for r in records)
        print(f"design {path.stem}: Phase 5 {k}/{len(records)}")
    commit = _start()
    due = mv.next_runs(completed_runs(out, commit), float(plan["provisional"]))
    print("due:", [s.name for s in due])
    return 0


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    sub = ap.add_subparsers(dest="step", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--battery-plan", required=True)
    p.add_argument("--provisional", type=float, required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--permutations", type=int, default=None)
    p.add_argument("--table-draws", type=int, default=mv.TABLE_DRAWS)
    p.add_argument("--exploratory-reason", default=None)
    p.set_defaults(fn=cmd_plan)
    t = sub.add_parser("table")
    t.add_argument("--workers", type=int, default=1)
    t.add_argument("--out", required=True)
    t.set_defaults(fn=cmd_table)
    d = sub.add_parser("design")
    d.add_argument("--multiples", required=True)
    d.add_argument("--sets", type=int, required=True)
    d.add_argument("--workers", type=int, default=1)
    d.add_argument("--out", required=True)
    d.set_defaults(fn=cmd_design)
    r = sub.add_parser("run")
    r.add_argument("--name", default=None)
    r.add_argument("--index", type=int, default=None)
    r.add_argument("--sets", type=int, default=None)
    r.add_argument("--workers", type=int, default=1)
    r.add_argument("--out", required=True)
    r.set_defaults(fn=cmd_run)
    c = sub.add_parser("compose")
    c.add_argument("--out", required=True)
    c.set_defaults(fn=cmd_compose)
    s = sub.add_parser("status")
    s.add_argument("--out", required=True)
    s.set_defaults(fn=cmd_status)
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments and run one step; a refusal exits 1."""
    args = _parser().parse_args(argv)
    try:
        return int(args.fn(args))
    except _REFUSED as exc:
        print(f"refused: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
