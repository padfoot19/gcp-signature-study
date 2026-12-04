r"""Route generators (ii), (iii) and (v) through §7.4's outcomes at the §7.1 zones, before lock.

Why this exists
---------------
Lock-in reminder 17 (amendment 2026-11-12, decision 4; the readings in amendment 2026-11-14, third
entry). The recorded routings count a rejection at α = 0.05 on each test; the outcomes are read on
the zones. This runs at the lock-in re-run, after §9 selects c and sets the floors, on the same
draws as the §9 bracket curve, the K4 battery's (iii) curve and the §6.8(v) control, and reports
each generator's routing on both Phase-4 branches beside its α = 0.05 routing. It gates nothing.

What it runs
------------
:mod:`gcpsig.controls.runners.generator_routing`, one replicate per task:

- ``plan`` prints the tasks: the null arm's 800 complete-null replicates (Test C's shared null),
  then (ii)'s 800, (iii)'s 900 and (v)'s 900, 3,400 in all.
- ``task --index i --event-set-verdict V --out DIR`` writes one record, refusing to overwrite,
  at the event-set verdict's §9.1 selection of c (``--c-phi C`` instead names c by hand, for a run
  outside the lock-in job, which passes the verdict).
- ``compose --records DIR --zones zones.json --out OUT`` routes every generator arm. ``zones.json``
  holds the lock record's values: ``effect_threshold``, ``auc_floor``, ``phase5_floor`` (or
  ``null``), ``test_b_family_wise`` and ``test_c_interval``. It refuses records of more than one
  commit or more than one c.
- ``check`` runs two replicates at a tiny geometry and exits 4 unless their shared fields equal
  the control's own ``_run_replicate``.

Cost (priced 2026-11-14 from the parts, before a pilot): about 96 core-seconds a replicate for the
control's own tests (the generator-(iv) pilot, job 1554599) plus Test C's nested CV, 300–470
core-seconds single-threaded, plus the two bootstraps and, where Test A's p is below 0.05, the locus
run. About 3,400 × 500 s, roughly 470 core-hours. Repriced 2026-12-05 from the tree pilot's parts
(``docs/phase6_diagnostics.md`` 2026-11-16, Vanda, 450 events): at most 90 core-seconds for the
draws with Tests A and B and Phase 5, at most 154 for Test C (all six of its nested CVs there; this
runs one), at most 18 for the locus, so at most about 245 core-hours for the 3,400 tasks before the
bootstraps, which are unmeasured and resample the event rows alone. The job file
``scripts/hpc/lockin/study1_generator_routing.pbs`` carries the arithmetic and the pilot that
replaces it from ``task``'s own timing.

Usage::

    python scripts/study1_generator_routing.py plan
    python scripts/study1_generator_routing.py task --index 0 --c-phi 0.5 --out DIR
    python scripts/study1_generator_routing.py compose --records DIR --zones zones.json --out OUT
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from gcpsig.controls.phase4_control_run import run_provenance, start_state, unmoved
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners import generator_routing as gr
from gcpsig.controls.runners._verdict import read_verdict_envelope
from gcpsig.controls.runners.event_set_calibration import CONTROL_ID, _run_replicate

#: The arms in task order, the null first: compose needs it before any generator.
ARMS: tuple[str, ...] = (gr.NULL_LABEL, *gr.GENERATOR_LABELS)


def tasks(c_phi: float) -> list[tuple[str, int]]:
    """Return every ``(arm, replicate)`` task, arms in :data:`ARMS` order."""
    return [(label, s.replicate) for label in ARMS for s in gr.arm_specs(label, c_phi=c_phi)]


def selected_c(verdict: Path) -> float:
    """Return the event-set verdict's §9.1 selection of c.

    Raises
    ------
    ValueError
        If ``verdict`` is not a verdict file, is another control's, or holds no selected c.
    """
    envelope = read_verdict_envelope(verdict)
    if envelope["control_id"] != CONTROL_ID:
        raise ValueError(f"{verdict} is {envelope['control_id']!r}'s verdict, not the event set's")
    try:
        return float(envelope["result"]["selection"]["selected_c"])
    except (KeyError, TypeError) as missing:
        raise ValueError(f"{verdict} holds no selected c") from missing


def record_name(label: str, replicate: int) -> str:
    """Return a record's file stem."""
    return f"routing_{label}_{replicate:04d}"


def compose(records_dir: Path, zones_path: Path) -> dict[str, Any]:
    """Route every generator arm in ``records_dir`` on the zone values in ``zones_path``."""
    zone_doc = json.loads(zones_path.read_text(encoding="utf-8"))
    zones = gr.ZoneValues(**zone_doc)
    docs = [
        json.loads(p.read_text(encoding="utf-8"))
        for p in sorted(records_dir.glob("routing_*.json"))
    ]
    by_arm: dict[str, list[dict[str, Any]]] = {label: [] for label in ARMS}
    commits, cs = set(), set()
    for doc in docs:
        by_arm[doc["record"]["arm"]].append(doc["record"])
        commits.add(doc["provenance"]["git_head"])
        cs.add(doc["record"]["c_phi"])
    if len(commits) != 1:
        raise ValueError(f"the records name {len(commits)} commits: {sorted(commits)}")
    if len(cs) != 1:
        raise ValueError(f"the records were run at {len(cs)} values of c: {sorted(cs)}")
    null = gr.null_aucs(by_arm[gr.NULL_LABEL])
    return {
        "commit": commits.pop(),
        "zones": zone_doc,
        "n_null": int(null.size),
        "arms": {
            label: gr.routing_table(by_arm[label], zones=zones, null=null)
            for label in gr.GENERATOR_LABELS
            if by_arm[label]
        },
    }


def check() -> int:
    """Run two tiny replicates and compare their shared fields with ``_run_replicate``."""
    failures = []
    for r in (0, 1):
        spec = replace(
            gr.arm_specs("ii", c_phi=0.5, n_replicates=r + 1)[r],
            rho=0.05,
            m_events=10,
            n_baseline_per_event=3,
            T_seconds=60,
            n_eggs=6,
            B=199,
            chunk_size=64,
        )
        record = gr.routing_replicate(spec, label="ii")
        control = _run_replicate(spec)
        same = (
            record["test_a_p"] == control.test_a_p
            and record["test_a_mmd"] == control.test_a_mmd
            and record["p5_joint_p"] == control.p5_joint_p
        )
        print(f"replicate {r}: equal to the control's _run_replicate: {same}")
        if not same:
            failures.append(r)
    return 4 if failures else 0


def main(argv: list[str] | None = None) -> int:
    """Print the plan, run one task, compose the records, or check the instrument."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    plan = steps.add_parser("plan")
    plan_c = plan.add_mutually_exclusive_group()
    plan_c.add_argument("--c-phi", type=float, default=0.5)
    plan_c.add_argument("--event-set-verdict", type=Path)
    task = steps.add_parser("task")
    task.add_argument("--index", type=int, required=True)
    task_c = task.add_mutually_exclusive_group(required=True)
    task_c.add_argument("--c-phi", type=float)
    task_c.add_argument("--event-set-verdict", type=Path)
    task.add_argument("--out", type=Path, required=True)
    composed = steps.add_parser("compose")
    composed.add_argument("--records", type=Path, required=True)
    composed.add_argument("--zones", type=Path, required=True)
    composed.add_argument("--out", type=Path, required=True)
    steps.add_parser("check")
    args = parser.parse_args(argv)

    if args.step == "check":
        return check()
    if args.step in ("plan", "task") and args.event_set_verdict is not None:
        try:
            args.c_phi = selected_c(args.event_set_verdict)
        except (ValueError, OSError) as refused:
            sys.exit(f"refused: {refused}")
    if args.step == "plan":
        table = tasks(args.c_phi)
        for label in ARMS:
            print(label, sum(1 for t in table if t[0] == label))
        print(f"{len(table)} tasks")
        return 0
    if args.step == "compose":
        if args.out.exists():
            sys.exit(f"refused before reading: {args.out} already exists")
        try:
            doc = compose(args.records, args.zones)
        except (ValueError, KeyError) as refused:
            sys.exit(f"refused: {refused}")
        write_exclusive(args.out, json.dumps(doc, indent=2).encode("utf-8"))
        print(f"composed at {doc['commit']} -> {args.out}")
        return 0
    table = tasks(args.c_phi)
    if not 0 <= args.index < len(table):
        sys.exit(f"refused: --index {args.index} is outside the {len(table)} tasks")
    label, replicate = table[args.index]
    path = args.out / f"{record_name(label, replicate)}.json"
    if path.exists():
        print(f"{path.name} is already recorded; skipped")
        return 0
    driver = Path(__file__)
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    try:
        commit = start_state(driver)
        spec = gr.arm_specs(label, c_phi=args.c_phi, n_replicates=replicate + 1)[replicate]
        record = gr.routing_replicate(spec, label=label)
        unmoved(commit, driver)
    except (RuntimeError, ValueError) as refused:
        sys.exit(f"refused: {refused}")
    doc = {
        "record": record,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=commit
        ),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    write_exclusive(path, json.dumps(doc).encode("utf-8"))
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
