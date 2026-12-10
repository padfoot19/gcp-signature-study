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
  ``null``), ``test_b_family_wise`` and ``test_c_interval``. It refuses a run that fails the record
  audit (:func:`run_failures`: a malformed record, two commits, two values of c across the
  generator arms, two seeds) and any record drawn at a measurement seed.
- ``check`` runs two replicates at a tiny geometry and exits 4 unless their shared fields equal
  the control's own ``_run_replicate``.

The pre-R pilot (a dated measurement)
-------------------------------------
The owner's decision of 2026-12-05 (``docs/preregistration_design_notes.md`` 2026-12-05, sixth
entry), run by ``scripts/hpc/calibration/study1_generator_routing_pilot.pbs``:

- ``plan`` and ``task`` take ``--measurement-seed S``: the arms are drawn at master seed ``S``,
  which must be :data:`~gcpsig.controls.runners.generator_routing.MEASUREMENT_SEED` (2026120503),
  in place of ``RNG_SEED``, and each record carries it (``measurement_seed``). Without the option a
  task draws and records exactly what it did before the pilot existed.
- Every task's provenance carries its CPU seconds (``cpu_s``) and each piece's wall seconds
  (``piece_wall_s``: the draws, Test C, Tests A and B with Phase 5, the two 10,000-resample
  bootstraps, the locus where it runs). Provenance is not read by the routing.
- ``audit --records DIR --out FILE`` reads every record through the record audit and writes, once,
  the failures and each arm's cost and pieces. It reads no p and routes nothing: the pilot's
  reading (no p, power or routing count).

Cost (priced 2026-11-14 from the parts, before a pilot): about 96 core-seconds a replicate for the
control's own tests (the generator-(iv) pilot, job 1554599) plus Test C's nested CV, 300–470
core-seconds single-threaded, plus the two bootstraps and, where Test A's p is below 0.05, the locus
run. About 3,400 × 500 s, roughly 470 core-hours. Repriced 2026-12-05 from the tree pilot's parts
(``docs/phase6_diagnostics.md`` 2026-11-16, Vanda, 450 events): at most 90 core-seconds for the
draws with Tests A and B and Phase 5, at most 154 for Test C (all six of its nested CVs there; this
runs one), at most 18 for the locus, so at most about 245 core-hours for the 3,400 tasks before the
bootstraps, which were then unmeasured. Measured 2026-12-06 by the pre-R pilot
(``docs/phase6_diagnostics.md`` 2026-12-06, Vanda job 1699150, this construction): at most 250
core-seconds a generator replicate and 147 a null one, of which the two bootstraps are 2.5 together
and the locus 72. With the interpreter's start, about 231 core-hours for the 3,400 tasks. The job file
``scripts/hpc/lockin/study1_generator_routing.pbs`` carries the arithmetic.

Usage::

    python scripts/study1_generator_routing.py plan
    python scripts/study1_generator_routing.py task --index 0 --c-phi 0.5 --out DIR
    python scripts/study1_generator_routing.py compose --records DIR --zones zones.json --out OUT
    python scripts/study1_generator_routing.py task --index 0 --c-phi 0.5 \
        --measurement-seed 2026120503 --out DIR
    python scripts/study1_generator_routing.py audit --records DIR --out FILE
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from gcpsig.controls.phase4_control_run import run_provenance, start_state, unmoved
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners import generator_routing as gr
from gcpsig.controls.runners._verdict import cost_of, read_verdict_envelope
from gcpsig.controls.runners.event_set_calibration import CONTROL_ID, _run_replicate
from gcpsig.controls.runners.event_set_calibration import (
    DEFAULT_FEATURE_FORM as CONTROLS_FEATURE_FORM,
)
from gcpsig.paths.polynomial_feature import FEATURE_FORM_IISIGNATURE

#: The arms in task order, the null first: compose needs it before any generator.
ARMS: tuple[str, ...] = (gr.NULL_LABEL, *gr.GENERATOR_LABELS)
#: What the ``audit`` step writes, so its file is not read as a routing.
AUDIT_KIND = "generator routing records audit (no p, power or routing count)"


def tasks(c_phi: float, seed: int | None = None) -> list[tuple[str, int]]:
    """Return every ``(arm, replicate)`` task, arms in :data:`ARMS` order.

    ``seed`` is the master seed :func:`~gcpsig.controls.runners.generator_routing.arm_specs`
    draws at, ``RNG_SEED`` when ``None``. It moves no task: the table is the same at every seed.
    """
    return [
        (label, s.replicate) for label in ARMS for s in gr.arm_specs(label, c_phi=c_phi, seed=seed)
    ]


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


def read_records(records_dir: Path) -> list[tuple[str, Any]]:
    """Return every record file in ``records_dir`` as ``(name, parsed JSON)``, in name order."""
    return [
        (p.name, json.loads(p.read_text(encoding="utf-8")))
        for p in sorted(records_dir.glob("routing_*.json"))
    ]


def _seed_of(record: Any) -> Any:
    """Return the measurement seed a record carries; ``None`` for a lock-in one, at ``RNG_SEED``."""
    return record.get(gr.MEASUREMENT_SEED_KEY) if isinstance(record, dict) else None


def run_failures(docs: Sequence[tuple[str, Any]]) -> list[str]:
    """Return every way ``docs`` are not one run's well-formed records; empty if none.

    The composer's own record audit, which ``compose`` refuses on and ``audit`` reports: each
    record through :func:`~gcpsig.controls.runners.generator_routing.record_failures`, a commit in
    each provenance, and the records one run's, at one commit, one c across the generator arms, one
    seed and one feature form (amendment 2026-12-10, sixth entry; a pilot record that states none
    went through iisignature). The null arm's c is its own, 1, whatever c §9.1 selects
    (:data:`~gcpsig.controls.runners.generator_routing.NULL_C_PHI`, which ``record_failures``
    checks), so it is not compared with the generators'. Until 2026-12-05 the c check read the
    null records too, and would have refused every lock-in run at a selected c other than 1.
    """
    if not docs:
        return ["no record"]
    failures: list[str] = []
    commits: set[Any] = set()
    cs: set[Any] = set()
    seeds: set[Any] = set()
    forms: set[Any] = set()
    for name, doc in docs:
        record = doc.get("record") if isinstance(doc, dict) else None
        provenance = doc.get("provenance") if isinstance(doc, dict) else None
        failures.extend(f"{name}: {f}" for f in gr.record_failures(record))
        if not (isinstance(provenance, dict) and isinstance(provenance.get("git_head"), str)):
            failures.append(f"{name}: its provenance names no commit")
        else:
            commits.add(provenance["git_head"])
        if isinstance(record, dict):
            if record.get("arm") in gr.GENERATOR_LABELS:
                cs.add(record.get("c_phi"))
            seeds.add(_seed_of(record))
            forms.add(record.get("feature_form", FEATURE_FORM_IISIGNATURE))
    if len(commits) > 1:
        failures.append(f"the records name {len(commits)} commits: {sorted(commits)}")
    if len(cs) > 1:
        failures.append(f"the generator records were run at {len(cs)} values of c: {sorted(cs)}")
    if len(seeds) > 1:
        named = sorted("RNG_SEED" if s is None else repr(s) for s in seeds)
        failures.append(f"the records were drawn at {len(seeds)} seeds: {named}")
    if len(forms) > 1:
        # One run computes its features in one form (amendment 2026-12-10, sixth entry).
        failures.append(f"the records were computed in {len(forms)} feature forms: {sorted(forms)}")
    return failures


def compose(records_dir: Path, zones_path: Path) -> dict[str, Any]:
    """Route every generator arm in ``records_dir`` on the zone values in ``zones_path``.

    The lock-in routing reads the lock-in run's records alone. It refuses a run that fails the
    record audit (:func:`run_failures`), and then any record drawn at a measurement seed. The one
    rule is the cleanest that refuses both what must be refused. A lock-in record carries no seed,
    so its bytes are the lock-in path's as they were. Records drawn at two seeds therefore always
    include a measurement record, and a pilot's records alone are refused as well as a pilot's
    record among the lock-in run's. The pre-R pilot reads no routing (design notes 2026-12-05,
    sixth entry), so no composition at a measurement seed is ever wanted. The audit's own seed
    check names a mix as two seeds first. It refuses records in a feature form other than the
    controls' (``event_set_calibration.DEFAULT_FEATURE_FORM``).

    Raises
    ------
    ValueError
        If the records fail the audit or any was drawn at a measurement seed.
    """
    zone_doc = json.loads(zones_path.read_text(encoding="utf-8"))
    zones = gr.ZoneValues(**zone_doc)
    docs = read_records(records_dir)
    failures = run_failures(docs)
    if failures:
        raise ValueError(f"the records fail the record audit: {failures}")
    measured = sorted(name for name, doc in docs if _seed_of(doc["record"]) is not None)
    if measured:
        raise ValueError(f"a measurement's records are not the lock-in run's: {measured}")
    # The routing reads the controls' own draws and Test A's p, so its records are in the
    # controls' form (amendment 2026-12-10, sixth entry).
    other = sorted(
        name for name, doc in docs if doc["record"]["feature_form"] != CONTROLS_FEATURE_FORM
    )
    if other:
        raise ValueError(f"records not in the lock-in's feature form: {other}")
    by_arm: dict[str, list[dict[str, Any]]] = {label: [] for label in ARMS}
    for _, doc in docs:
        by_arm[doc["record"]["arm"]].append(doc["record"])
    null = gr.null_aucs(by_arm[gr.NULL_LABEL])
    return {
        "commit": docs[0][1]["provenance"]["git_head"],
        "zones": zone_doc,
        "n_null": int(null.size),
        "arms": {
            label: gr.routing_table(by_arm[label], zones=zones, null=null)
            for label in gr.GENERATOR_LABELS
            if by_arm[label]
        },
    }


def _spread(values: Sequence[float]) -> dict[str, Any]:
    return {
        "n": len(values),
        "min": min(values),
        "median": statistics.median(values),
        "max": max(values),
    }


def audit(records_dir: Path) -> dict[str, Any]:
    """Return the record audit's failures and each arm's cost and pieces: the pilot's reading.

    For each arm: :func:`~gcpsig.controls.runners._verdict.cost_of` over its tasks' provenance
    (wall seconds and peak memory), their CPU seconds, and each piece's wall seconds, least,
    median and most. No p, effect, interval or routing count is read (design notes 2026-12-05,
    sixth entry); a record's seed and commit are.

    Raises
    ------
    ValueError
        If a task's provenance holds no readable cost: the cost is what the pilot measures.
    """
    docs = read_records(records_dir)
    failures = run_failures(docs)
    by_arm: dict[str, list[dict[str, Any]]] = {}
    for _, doc in docs:
        record = doc.get("record") if isinstance(doc, dict) else None
        arm = record.get("arm") if isinstance(record, dict) else None
        if arm in ARMS:
            by_arm.setdefault(arm, []).append(doc)
    arms: dict[str, Any] = {}
    for label in ARMS:
        if label not in by_arm:
            continue
        provenances = [doc["provenance"] for doc in by_arm[label]]
        pieces: dict[str, list[float]] = {}
        for p in provenances:
            for piece, seconds in (p.get("piece_wall_s") or {}).items():
                pieces.setdefault(piece, []).append(float(seconds))
        cpu = [float(p["cpu_s"]) for p in provenances if "cpu_s" in p]
        arms[label] = {
            "replicates": [doc["record"].get("replicate") for doc in by_arm[label]],
            "cost": cost_of(provenances),
            "cpu_s": _spread(cpu) if cpu else None,
            "piece_wall_s": {k: _spread(pieces[k]) for k in gr.PIECES if k in pieces},
        }
    seeds = {_seed_of(doc.get("record")) for _, doc in docs if isinstance(doc, dict)}
    commits = {
        doc["provenance"].get("git_head")
        for _, doc in docs
        if isinstance(doc, dict) and isinstance(doc.get("provenance"), dict)
    }
    return {
        "kind": AUDIT_KIND,
        "records": len(docs),
        "seeds": sorted(("RNG_SEED" if s is None else s for s in seeds), key=repr),
        "commits": sorted(str(c) for c in commits),
        "record_failures": failures,
        "arms": arms,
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


def measurement_refusal(seed: int | None) -> str | None:
    """Return why ``seed`` may not be a measurement's master seed; ``None`` if it may.

    A measurement draws at the seed fixed in code before its first replicate
    (:data:`~gcpsig.controls.runners.generator_routing.MEASUREMENT_SEED`, design notes 2026-12-05,
    sixth entry), so a typed seed, ``RNG_SEED`` among them, never reaches the arms. ``None`` is the
    lock-in run's, at ``RNG_SEED``.
    """
    if seed is None or seed == gr.MEASUREMENT_SEED:
        return None
    return (
        f"--measurement-seed must be the pilot's {gr.MEASUREMENT_SEED}, fixed in code; got {seed}"
    )


def recorded_seed(path: Path) -> Any:
    """Return the measurement seed of the record at ``path``: ``None`` for a lock-in record.

    Raises
    ------
    ValueError
        If the file is not a record (a ``json.JSONDecodeError`` is one).
    """
    doc = json.loads(path.read_text(encoding="utf-8"))
    if not (isinstance(doc, dict) and isinstance(doc.get("record"), dict)):
        raise ValueError(f"{path.name} is not a record")
    return _seed_of(doc["record"])


def main(argv: list[str] | None = None) -> int:
    """Print the plan, run one task, compose or audit the records, or check the instrument."""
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
    for drawn in (plan, task):
        # The pre-R pilot's seed; left out, the arms are drawn at RNG_SEED, the lock-in run's.
        drawn.add_argument("--measurement-seed", type=int)
    composed = steps.add_parser("compose")
    composed.add_argument("--records", type=Path, required=True)
    composed.add_argument("--zones", type=Path, required=True)
    composed.add_argument("--out", type=Path, required=True)
    audited = steps.add_parser("audit")
    audited.add_argument("--records", type=Path, required=True)
    audited.add_argument("--out", type=Path, required=True)
    steps.add_parser("check")
    args = parser.parse_args(argv)

    if args.step == "check":
        return check()
    if args.step == "audit":
        if args.out.exists():
            sys.exit(f"refused before reading: {args.out} already exists")
        try:
            summary = audit(args.records)
        except (ValueError, KeyError, TypeError) as refused:
            sys.exit(f"refused: {refused}")
        write_exclusive(args.out, json.dumps(summary, indent=2).encode("utf-8"))
        failures = summary["record_failures"]
        print(f"audited {summary['records']} records, {len(failures)} failures -> {args.out}")
        return 1 if failures else 0
    if args.step in ("plan", "task"):
        refusal = measurement_refusal(args.measurement_seed)
        if refusal is not None:
            sys.exit(f"refused: {refusal}")
        if args.event_set_verdict is not None:
            try:
                args.c_phi = selected_c(args.event_set_verdict)
            except (ValueError, OSError) as refused:
                sys.exit(f"refused: {refused}")
    if args.step == "plan":
        table = tasks(args.c_phi, args.measurement_seed)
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
    seed = args.measurement_seed
    table = tasks(args.c_phi, seed)
    if not 0 <= args.index < len(table):
        sys.exit(f"refused: --index {args.index} is outside the {len(table)} tasks")
    label, replicate = table[args.index]
    path = args.out / f"{record_name(label, replicate)}.json"
    if path.exists():
        # Skipped only if recorded at this task's seed: a pilot's record is not the lock-in
        # run's, nor the lock-in run's a pilot's.
        try:
            held = recorded_seed(path)
        except (ValueError, OSError) as unreadable:
            sys.exit(f"refused: {path.name} is held and unreadable ({unreadable})")
        if held != seed:
            sys.exit(f"refused: {path.name} is recorded at seed {held!r}, this task's is {seed!r}")
        print(f"{path.name} is already recorded; skipped")
        return 0
    driver = Path(__file__)
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    cpu_clock = time.process_time()
    pieces: dict[str, float] = {}
    try:
        commit = start_state(driver)
        spec = gr.arm_specs(label, c_phi=args.c_phi, seed=seed, n_replicates=replicate + 1)[
            replicate
        ]
        record = gr.routing_replicate(spec, label=label, timings=pieces)
        unmoved(commit, driver)
    except (RuntimeError, ValueError) as refused:
        sys.exit(f"refused: {refused}")
    if seed is not None:
        # The seed the spec was drawn at, so the record names what drew it.
        record[gr.MEASUREMENT_SEED_KEY] = spec.master_seed
    provenance = run_provenance(
        started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=commit
    )
    provenance["cpu_s"] = time.process_time() - cpu_clock
    provenance["piece_wall_s"] = pieces
    doc = {"record": record, "provenance": provenance}
    args.out.mkdir(parents=True, exist_ok=True)
    write_exclusive(path, json.dumps(doc).encode("utf-8"))
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
