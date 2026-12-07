r"""Run §9.4's battery at lock: the lock plan, the runs owed next, and the verdict K's writer reads.

Why this exists
---------------
``registered.yaml``'s four battery keys (whether §7.7's fallback is adopted, the joint false-positive
rate, the surviving primary tests and their minimums) are §9.4's lock-time calibration's
(``s1-battery-power-calibration``, ``s1-battery-joint-fp-fallback``). Its procedure is adaptive and
lives in one pure function, :func:`gcpsig.controls.runners.battery_lockin.decide`. This driver
feeds it the two harnesses' records (``scripts/study1_battery_calibration.py``, the central
window's reading; ``scripts/study1_period_battery_calibration.py``, the period rule's), turns what
it owes into their plans, and writes its verdict once nothing is owed. It reads no archive file:
every trial is drawn.

Steps
-----
- ``plan``: the locked c, §9.2's threshold and N_cal (the event-set verdict), the sign-keeping
  half's floor at that c and N_cal (the period-floors verdict), §6.9.9's validation verdict, read
  through its auditing reader and on this battery's plan (:func:`mask_family_read`), and
  the battery geometry: the central harness's own plan (its ``plan`` step at :func:`lock_seed`'s
  central seed; a real run's read from the egg-host locked file the auxiliary manifest pins,
  :func:`gcpsig.controls.runners.e_calibration.egghosts_failures`), its events' categories from the two raters' reconciled coding with Cohen's κ on
  the tuning-set events (a real run), or the plan's random thirds (a dry run). Written once to
  ``DIR/lock.json``.
- ``owed``: :func:`decide` over every record gathered so far. Sizing is owed first, on each
  reading, once: a cell is sized on the headline statistic, which reads no minimum, so every ladder
  step reuses it. Each owed run becomes a central plan or a period design under
  ``DIR/runs/<reading>/<minimums>/`` and its tasks lines of ``DIR/owed.txt``, one harness command
  a line; a task already recorded is skipped by its harness, so a null's second stage re-issues
  its table and runs only what is new.
- ``compose``: once nothing is owed, the verdict, written once to ``DIR/battery.json`` under
  :data:`CONTROL_ID`, refused unless §6.9.9's validation file is still the bytes ``plan`` read
  (:func:`mask_family_unmoved`), so the sha256 the verdict echoes is the file's. Beside it, in
  ``DIR/battery_deposit/``, the deposit: :func:`decide`'s inputs, each file named by its sha256
  (:func:`deposit_and_compose`), the records it read (with every harness file they came from, by
  path and sha256, :func:`record_sources`) and ``lock.json``'s own bytes. The verdict is composed
  from the deposit as written, by :func:`gcpsig.controls.runners.battery_lockin.compose_verdict`,
  which the lock-in gate re-runs on it; it names the deposit by sha256. Both go into the verdict
  directory K is composed from, ``battery_deposit/`` beside ``battery.json``.

**Seeds.** Every draw flows from ``RNG_SEED``: the central harness's seed is
``SeedSequence(RNG_SEED, spawn_key=(9_401,))``'s first word, the period harness's the same at
9_402 (:func:`lock_seed`). The design runs' own seeds are theirs alone.

References
----------
- ``docs/pre_registration.md`` §9.4, §10, §6.9.3.
- ``docs/amendments.md`` 2026-11-26 (third entry), 2026-11-30 (second entry), 2026-12-04.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_battery_calibration as cal
import study1_period_battery_calibration as period
import study1_period_rule as period_rule

import gcpsig.controls.runners.battery_lockin as bl
from gcpsig.alternatives import event_category as ec
from gcpsig.alternatives.device_family import FAMILIES
from gcpsig.config import RNG_SEED
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners import e_calibration as ecal
from gcpsig.controls.runners import mask_family_validation as mv
from gcpsig.controls.runners._verdict import read_verdict_envelope, start_state, write_verdict
from gcpsig.controls.runners.phase4_enrichment_control import load_main_set_calendar
from gcpsig.registered import PROVISIONAL_MINIMUMS

CONTROL_ID = bl.CONTROL_ID
LOCK_FILE = "lock.json"
VERDICT_FILE = "battery.json"
OWED_FILE = "owed.txt"
#: The gate geometry §9.4 reads (amendment 2026-11-21, second entry); the unthinned one is reported.
GATE_GEOMETRY = bl.GATE_GEOMETRY
#: The event-set verdict's and the period floors' control ids, typed here as the other lock-in
#: drivers type theirs; tests pin them to their sources.
EVENT_SET_CONTROL_ID = "§6.8.7+§9.1+§9.2 (event-set)"
STREAMS = {"central": 9_401, "period": 9_402}
REAL, STAND_IN = bl.REAL_KIND, "synthetic_stand_in"
_REFUSED = (ValueError, TypeError, FileExistsError, FileNotFoundError, RuntimeError, KeyError)


def lock_seed(reading: str) -> int:
    """Return a reading's harness seed, drawn from ``RNG_SEED`` on its own stream."""
    seq = np.random.SeedSequence(RNG_SEED, spawn_key=(STREAMS[reading],))
    return int(seq.generate_state(1)[0])


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def lock_values(event_set: Mapping[str, Any], floors: Mapping[str, Any]) -> dict[str, float]:
    """Return the locked c, threshold and N_cal, and the keep floor read at them.

    Raises
    ------
    ValueError
        If either verdict is not its control's, the floors did not pass, or they ran at another
        (c, N) than the event-set verdict's.
    """
    if event_set.get("control_id") != EVENT_SET_CONTROL_ID:
        raise ValueError("the event-set verdict is not the event-set calibration's")
    result = event_set["result"]
    c = float(result["selection"]["selected_c"])
    threshold = float(result["threshold"]["median_mmd"])
    n_cal = int(result["config_echo"]["n_eggs"])
    from gcpsig.controls.runners import period_floors as pf

    if floors.get("control_id") != pf.CONTROL_ID:
        raise ValueError("the period-floors verdict is not the period floors'")
    f = floors["result"]
    if f.get("passed") is not True:
        raise ValueError("the period floors did not pass")
    echo = f["config_echo"]
    if (float(echo["c_phi"]), int(echo["n_eggs"])) != (c, n_cal):
        raise ValueError(
            f"the period floors ran at ({echo['c_phi']}, {echo['n_eggs']}), not ({c}, {n_cal})"
        )
    return {
        "c_phi": c,
        "threshold": threshold,
        "n_cal": n_cal,
        "keep_floor": float(f["floors"]["period_keep"]),
    }


def tuning_event_ids(registry: Path) -> list[int]:
    """Return the tuning set's planned events at the headline T, from the pinned registry snapshot.

    §9.4 reads Cohen's κ on the tuning-set events.

    Raises
    ------
    ValueError
        If the file is not the pinned snapshot.
    """
    from gcpsig.acquisition.phase1_run import REGISTRY_SNAPSHOT_SHA256
    from gcpsig.acquisition.registry import load_event_registry
    from gcpsig.alternatives import battery_run as br

    if _sha256(registry) != REGISTRY_SNAPSHOT_SHA256:
        raise ValueError(f"{registry} is not the pinned registry snapshot")
    return br.tuning_event_ids(load_event_registry(registry))


def coding_of(
    first: Mapping[int, str], second: Mapping[int, str], tuning: Sequence[int]
) -> tuple[dict[int, str], float]:
    """Return the reconciled coding and Cohen's κ on the tuning-set events (§9.4, §6.9.3).

    Raises
    ------
    ValueError
        As :func:`gcpsig.alternatives.event_category.reconcile` raises, or if a tuning event is
        uncoded.
    """
    locked = ec.reconcile(first, second)
    return locked, float(ec.tuning_kappa(first, second, tuning))


def mask_family_read(path: Path, central_plan: Path) -> dict[str, Any]:
    """Return §6.9.9's validation as the lock records it: its file, by path and sha256, and passed.

    §9.4 records §6.9.9's validation as its own (amendment 2026-12-03, first and second entries),
    and :func:`gcpsig.controls.runners.battery_lockin.decide` reads its ``passed``. It is read as
    the lock-in gate reads it, through
    :func:`gcpsig.controls.runners.mask_family_validation.validation_verdict_failures`, which
    replays its schedule from its records and recomposes it, so a ``passed`` its records do not
    give is refused; and it must have been run on this battery's plan, by the sha256 its echo
    names (``battery_plan_sha256``, ``scripts/study1_mask_family_validation.py``'s), since its
    geometry is the plan's. The file's bytes are read once: the sha256 recorded is the one parsed.
    Until 2026-12-06 the lock read the stored ``passed`` alone (``aggregator._battery_survivors_
    failures``' note).

    Raises
    ------
    ValueError
        If the file is not JSON, is not a validation verdict its records compose to, records a
        ``passed`` that is not a bool, or was run on another battery plan than ``central_plan``.
    """
    data = Path(path).read_bytes()
    envelope = json.loads(data)
    if not isinstance(envelope, dict):
        raise ValueError(f"{path} is not a verdict")
    failures = mv.validation_verdict_failures(envelope)
    if failures:
        raise ValueError(f"§6.9.9's validation {path} does not read: " + "; ".join(failures[:5]))
    result = envelope["result"]
    if type(result["passed"]) is not bool:
        # The reader compares by equality, which reads 1 as True; the gate reads only True.
        raise ValueError(f"§6.9.9's validation {path} records passed {result['passed']!r}")
    named = result["config_echo"].get("battery_plan_sha256")
    plan_sha256 = _sha256(Path(central_plan))
    if named != plan_sha256:
        raise ValueError(
            f"§6.9.9's validation {path} was run on the battery plan {named!r}, not this lock's "
            f"{plan_sha256}"
        )
    return {
        "path": str(Path(path).resolve()),
        "sha256": hashlib.sha256(data).hexdigest(),
        "passed": result["passed"],
    }


def mask_family_unmoved(lock: Mapping[str, Any]) -> None:
    """Refuse unless §6.9.9's validation file is still the bytes the lock read.

    The verdict echoes the lock's ``mask_family`` sha256 and its §6.9.9 outcome is that file's
    ``passed``; a file replaced or removed since ``plan`` would leave the echo naming bytes no
    longer there.

    Raises
    ------
    ValueError
        If the file's sha256 is not the one the lock recorded.
    FileNotFoundError
        If it is gone.
    """
    seen = lock["mask_family"]
    found = _sha256(Path(seen["path"]))
    if found != seen["sha256"]:
        raise ValueError(
            f"§6.9.9's validation {seen['path']} is {found}, not the {seen['sha256']} the lock read"
        )


def lock_plan(
    base: Mapping[str, Any], values: Mapping[str, float], coding: Mapping[int, str] | None
) -> dict[str, Any]:
    """Return the central harness's plan at the locked values: every cell of §9.4's lock run.

    The cells are the plain null, a power cell per family, the population, a cell per category
    (amendment 2026-12-04), §6.9.4's two arms and the six missing-data nulls. With a coding, each
    event's category is its locked one.
    """
    plan: dict[str, Any] = json.loads(json.dumps(base))
    if coding is not None:
        for g in plan["geometries"]:
            for e in g["events"]:
                e["category"] = coding.get(int(e["event_id"]), ec.UNCLASSIFIABLE)
    power = [c for t in bl.SECTIONS for c in bl.power_cells(t, FAMILIES, ec.CATEGORIES)]
    plan.update(
        c_phi=values["c_phi"],
        threshold=values["threshold"],
        seed=lock_seed("central"),
        cells=["null", *power, *(c for c in bl.NULL_CELLS if c != "null")],
        replicates={"null": bl.NULL_STAGES[0], "power": bl.POWER_REPLICATES},
        block=10,
    )
    return plan


def _lock_read(out: Path) -> tuple[bytes, dict[str, Any]]:
    """Return ``DIR/lock.json``'s bytes and the plan they hold, read once."""
    data = (out / LOCK_FILE).read_bytes()
    lock = json.loads(data)
    if not isinstance(lock, dict) or lock.get("control_id") != CONTROL_ID:
        raise ValueError(f"{out / LOCK_FILE} is not a §9.4 lock plan")
    return data, lock


def _lock(out: Path) -> dict[str, Any]:
    return _lock_read(out)[1]


def composition(plan: Mapping[str, Any]) -> bl.Composition:
    """Return the gate geometry's composition, for the ladder's demotion rule."""
    return bl.gate_composition(plan)


def gather(
    out: Path, lock: Mapping[str, Any]
) -> dict[str, dict[str, dict[str, list[dict[str, Any]]]]]:
    """Return every record read so far, as :func:`decide` reads them, replicates in order.

    Central rows are the gate geometry's; a period row is given its task's replicate.
    """
    records: dict[str, dict[str, dict[str, list[dict[str, Any]]]]] = {}
    for key_dir in sorted((out / "runs" / "central").glob("*/records")):
        key = key_dir.parent.name
        for name, rows in cal.read_records(key_dir).items():
            geometry, cell = name.split("|", 1)
            if geometry == GATE_GEOMETRY:
                rows = sorted((r for r in rows if "skipped" not in r), key=lambda r: r["replicate"])
                records.setdefault("central", {}).setdefault(key, {})[cell] = rows
    sized_path = out / "runs" / "period" / "sized.json"
    for key_dir in sorted((out / "runs" / "period").glob("*/records")):
        key = key_dir.parent.name
        design = json.loads((key_dir.parent / "design.json").read_text(encoding="utf-8"))
        sized = json.loads(sized_path.read_text(encoding="utf-8"))
        docs, _commit = period.read_records(key_dir, design, "main", sized, complete=False)
        cells: dict[str, list[dict[str, Any]]] = {}
        for doc in docs:
            r = int(doc["task"]["replicate"])
            for name, row in doc["cells"].items():
                cells.setdefault(name, []).append({**row, "replicate": r})
        records.setdefault("period", {})[key] = {
            n: sorted(rows, key=lambda r: r["replicate"]) for n, rows in cells.items()
        }
    return records


def cmd_plan(args: argparse.Namespace) -> int:
    """Fix the lock values, the geometry and its categories, once; read no archive file."""
    out = Path(args.out)
    kind = REAL if args.real else STAND_IN
    base = json.loads(Path(args.central_plan).read_text(encoding="utf-8"))
    if kind == REAL:
        # §9.4's geometry is "from the egg-host locked file", the one the archive run reads under
        # the auxiliary manifest's sha256: a plan built from a draft snapshot, or from a locked file
        # the manifest does not pin, is refused, as §9.5's real plan is (round 8, S3).
        refused = ecal.egghosts_failures(base)
        if refused:
            raise ValueError("a real lock's central plan " + "; ".join(refused))
    values = lock_values(
        read_verdict_envelope(Path(args.event_set_verdict)),
        read_verdict_envelope(Path(args.period_floors_verdict)),
    )
    mask_family = mask_family_read(Path(args.mask_family_verdict), Path(args.central_plan))
    if int(base["seed"]) != lock_seed("central"):
        raise ValueError("the central plan was not built at the lock's central seed")
    coding, kappa = None, None
    if kind == REAL:
        if not (args.first_rater and args.second_rater):
            raise ValueError("a real run reads the two raters' returned sheets")
        tuning = tuning_event_ids(Path(args.registry))
        coding, kappa = coding_of(
            ec.read_coding_sheet(Path(args.first_rater)),
            ec.read_coding_sheet(Path(args.second_rater)),
            tuning,
        )
    plan = lock_plan(base, values, coding)
    lock = {
        "control_id": CONTROL_ID,
        "kind": kind,
        **values,
        "seeds": {r: lock_seed(r) for r in STREAMS},
        "central_plan_sha256": _sha256(Path(args.central_plan)),
        "calendar": str(Path(args.calendar).resolve()),
        "calendar_sha256": _sha256(Path(args.calendar)),
        "kappa": kappa,
        "mask_family": mask_family,
        "plan": plan,
    }
    out.mkdir(parents=True, exist_ok=True)
    write_exclusive(out / LOCK_FILE, (json.dumps(lock) + "\n").encode("utf-8"))
    print(f"planned a {kind} lock run at c = {values['c_phi']}, κ = {kappa}")
    return 0


def _decide(out: Path, lock: Mapping[str, Any]) -> bl.Decision:
    return bl.decide_lock(gather(out, lock), lock)


def record_sources(out: Path) -> list[dict[str, str]]:
    """Return every harness file :func:`gather` reads, by its path under ``out`` and its sha256.

    The central records of every minimums, the period records, each minimums' period design, and
    the period sizing.
    """
    runs = out / "runs"
    paths = [
        *runs.glob("central/*/records/*.json"),
        *runs.glob("period/*/records/*.json"),
        *runs.glob("period/*/design.json"),
        *runs.glob("period/sized.json"),
    ]
    return [
        {"path": path.relative_to(out).as_posix(), "sha256": _sha256(path)}
        for path in sorted(set(paths))
    ]


def _deposit_file(out: Path, data: bytes) -> str:
    """Write ``data`` into the deposit under its sha256 and return it; a file there is kept.

    The name is the content's, so a file already there under it holds these bytes, unless it was
    altered, which is refused.

    Raises
    ------
    ValueError
        If a file under the name holds other bytes.
    """
    sha256 = hashlib.sha256(data).hexdigest()
    path = bl.deposit_path(out, sha256)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if _sha256(path) != sha256:
            raise ValueError(f"{path} is not the bytes its name says")
        return sha256
    write_exclusive(path, data)
    return sha256


def deposit_and_compose(
    out: Path,
    records: bl.Records,
    lock_bytes: bytes,
    sources: Sequence[Mapping[str, str]],
) -> bl.BatteryLockinResult:
    """Deposit :func:`decide`'s inputs in ``out``, and return the verdict they give.

    The records (with ``sources``, the harness files they came from) and the lock plan's bytes go
    into ``out/battery_deposit/``, each under its sha256
    (:func:`gcpsig.controls.runners.battery_lockin.deposit_path`); the verdict is composed from
    them as they read back from there, by the construction the lock-in gate re-runs
    (:func:`gcpsig.controls.runners.battery_lockin.compose_verdict`), and names them.

    Raises
    ------
    ValueError
        If anything is still owed, or a deposit file under its name holds other bytes.
    """
    deposit = {
        "records_sha256": _deposit_file(out, bl.deposit_bytes(records, sources)),
        "lock_sha256": _deposit_file(out, lock_bytes),
    }
    deposited, lock = bl.read_deposit(out, deposit)
    return bl.compose_verdict(deposited, lock, deposit)


def _key_dir(out: Path, reading: str, minimums: Mapping[str, int]) -> Path:
    return out / "runs" / reading / bl.minimums_key(minimums)


def central_step_plan(lock: Mapping[str, Any], owed: Sequence[bl.Owed]) -> dict[str, Any]:
    """Return the central plan for owed runs at one minimums: their cells to their counts."""
    plan: dict[str, Any] = json.loads(json.dumps(lock["plan"]))
    counts: dict[str, int] = {}
    for o in owed:
        for cell in o.cells:
            counts[cell] = max(counts.get(cell, 0), o.replicates)
    plan["cells"] = sorted(counts)
    plan["replicates_by_cell"] = counts
    minimums = dict(owed[0].minimums)
    if minimums != dict(PROVISIONAL_MINIMUMS):
        plan["minimums"] = minimums
    return plan


def period_step_design(
    lock: Mapping[str, Any], minimums: Mapping[str, int], geometry: Any
) -> dict[str, Any]:
    """Return the period design at one minimums: the locked values, every lock cell, 2,000 nulls.

    The design is the same at every stage, so its records' digest never changes; a stage owes a
    prefix of its task table.
    """
    names = list(lock["plan"]["cells"])
    return period.design_record(
        geometry,
        central_sha256=lock["central_plan_sha256"],
        calendar_sha256=lock["calendar_sha256"],
        power_replicates=bl.POWER_REPLICATES,
        null_replicates=bl.NULL_STAGES[1],
        seed=int(lock["seeds"]["period"]),
        c_phi=float(lock["c_phi"]),
        keep_floor=float(lock["keep_floor"]),
        minimums=None if dict(minimums) == dict(PROVISIONAL_MINIMUMS) else dict(minimums),
        cells=names,
    )


def _period_geometry(lock: Mapping[str, Any]) -> Any:
    calendar = load_main_set_calendar(Path(lock["calendar"]))
    tiles_of = {s.event_id: s.n_tiles for s in period_rule.schedules(calendar)}
    return period.period_geometry(lock["plan"], tiles_of)


def cmd_owed(args: argparse.Namespace) -> int:
    """Write what is owed now as harness plans and one command a line; print the count."""
    out = Path(args.out)
    lock = _lock(out)
    commands: list[str] = []
    script = Path(__file__).parent
    commands += sizing_owed(out, lock, script)
    if not commands:
        decision = _decide(out, lock)
        commands += _run_commands(out, lock, decision.owed, script)
    # Written every time, empty when nothing is owed, so no job reruns an earlier round's commands.
    (out / OWED_FILE).write_text("".join(c + "\n" for c in commands), encoding="utf-8")
    print(
        f"{len(commands)} commands owed -> {out / OWED_FILE}"
        if commands
        else "nothing owed: compose"
    )
    return 0


def sizing_owed(out: Path, lock: Mapping[str, Any], script: Path) -> list[str]:
    """Return the sizing commands still owed: empty once both readings are sized.

    Central: a size run for each power cell of each geometry whose sizing file is missing. Period:
    each sizing task not yet recorded, then, with all recorded, the composition of the sizing.
    """
    base = out / "runs" / "base"
    base.mkdir(parents=True, exist_ok=True)
    plan_path = base / "plan.json"
    if not plan_path.exists():
        write_exclusive(plan_path, (json.dumps(lock["plan"]) + "\n").encode("utf-8"))
    sized_dir = out / "runs" / "central" / "sized"
    commands = []
    for g in lock["plan"]["geometries"]:
        for cell in lock["plan"]["cells"]:
            if cell == "null" or cell.startswith("missing_null"):
                continue
            if (sized_dir / f"{g['name']}__{cell.replace(':', '-')}.json").exists():
                continue
            commands.append(
                f"python {script / 'study1_battery_calibration.py'} size --plan {plan_path} "
                f"--geometry {g['name']} --cell {cell} --out {sized_dir}"
            )
    sized_period = out / "runs" / "period" / "sized.json"
    if sized_period.exists():
        return commands
    design_path = base / "design.json"
    if not design_path.exists():
        design = period_step_design(lock, PROVISIONAL_MINIMUMS, _period_geometry(lock))
        write_exclusive(design_path, (json.dumps(design) + "\n").encode("utf-8"))
    design = json.loads(design_path.read_text(encoding="utf-8"))
    records = base / "sizing_records"
    table = period.tasks(design, "size")
    missing = [i for i, t in enumerate(table) if not (records / f"{t.name}.json").exists()]
    for i in missing:
        commands.append(
            f"python {script / 'study1_period_battery_calibration.py'} task --plan {design_path} "
            f"--part size --index {i} --out {records}"
        )
    if not missing:
        sized_period.parent.mkdir(parents=True, exist_ok=True)
        commands.append(
            f"python {script / 'study1_period_battery_calibration.py'} size --plan {design_path} "
            f"--records {records} --out {sized_period}"
        )
    return commands


def _run_commands(
    out: Path, lock: Mapping[str, Any], owed: Sequence[bl.Owed], script: Path
) -> list[str]:
    commands: list[str] = []
    by_key: dict[tuple[str, str], list[bl.Owed]] = {}
    for o in owed:
        by_key.setdefault((o.reading, bl.minimums_key(o.minimums)), []).append(o)
    geometry = None
    for (reading, key), runs in sorted(by_key.items()):
        target = out / "runs" / reading / key
        target.mkdir(parents=True, exist_ok=True)
        if reading == "central":
            plan = central_step_plan(lock, runs)
            path = target / f"plan_{len(list(target.glob('plan_*.json'))):02d}.json"
            write_exclusive(path, (json.dumps(plan) + "\n").encode("utf-8"))
            for i in range(len(cal.tasks(plan))):
                commands.append(
                    f"python {script / 'study1_battery_calibration.py'} task --plan {path} "
                    f"--sized {out / 'runs' / 'central' / 'sized'} --index {i} --out {target / 'records'}"
                )
        else:
            geometry = geometry or _period_geometry(lock)
            design_path = target / "design.json"
            if not design_path.exists():
                design = period_step_design(lock, runs[0].minimums, geometry)
                write_exclusive(design_path, (json.dumps(design) + "\n").encode("utf-8"))
            design = json.loads(design_path.read_text(encoding="utf-8"))
            table = period.tasks(design, "main")
            need = {c: o.replicates for o in runs for c in o.cells}
            power_need = max((n for c, n in need.items() if c not in bl.NULL_CELLS), default=0)
            for i, task in enumerate(table):
                if task.part == "shared":
                    limit = max(power_need, need.get("null", 0))
                else:
                    limit = need.get(str(task.cell), 0)
                if task.replicate < limit:
                    commands.append(
                        f"python {script / 'study1_period_battery_calibration.py'} task --plan "
                        f"{design_path} --part main --sized {out / 'runs' / 'period' / 'sized.json'} "
                        f"--index {i} --out {target / 'records'}"
                    )
    return commands


def cmd_compose(args: argparse.Namespace) -> int:
    """Write the deposit and the verdict once nothing is owed; refuse while anything is."""
    commit = start_state(Path(__file__))
    out = Path(args.out)
    lock_bytes, lock = _lock_read(out)
    mask_family_unmoved(lock)
    records = gather(out, lock)
    owed = bl.decide_lock(records, lock).owed
    if owed:
        raise ValueError(f"{len(owed)} runs are still owed; run `owed`")
    verdict = deposit_and_compose(out, records, lock_bytes, record_sources(out))
    write_verdict(
        verdict, out / VERDICT_FILE, control_id=CONTROL_ID, notes=args.notes, git_commit=commit
    )
    print(f"wrote {out / VERDICT_FILE}: surviving {verdict.surviving_tests}")
    return 0


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    sub = ap.add_subparsers(dest="step", required=True)
    p = sub.add_parser("plan")
    kind = p.add_mutually_exclusive_group(required=True)
    kind.add_argument("--real", action="store_true")
    kind.add_argument("--synthetic-stand-in", action="store_true")
    for name in ("--event-set-verdict", "--period-floors-verdict", "--mask-family-verdict"):
        p.add_argument(name, required=True)
    p.add_argument("--central-plan", required=True)
    p.add_argument("--calendar", required=True)
    p.add_argument("--first-rater", default=None)
    p.add_argument("--second-rater", default=None)
    p.add_argument("--registry", default=None, help="a real run's: the pinned registry snapshot")
    p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_plan)
    o = sub.add_parser("owed")
    o.add_argument("--out", required=True)
    o.set_defaults(fn=cmd_owed)
    c = sub.add_parser("compose")
    c.add_argument("--out", required=True)
    c.add_argument("--notes", default="")
    c.set_defaults(fn=cmd_compose)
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
