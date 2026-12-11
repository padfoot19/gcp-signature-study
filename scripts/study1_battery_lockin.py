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
- ``plan``: the locked c, §9.2's threshold and N_cal (the event-set verdict), each period half's
  floor at that c and N_cal (the period-floors verdict; the sign-flipping half's since amendment
  2026-12-09, first entry), §6.9.9's validation verdict, read through its auditing reader and on
  this battery's plan (:func:`mask_family_read`), and
  the battery geometry: the central harness's own plan (its ``plan`` step at :func:`lock_seed`'s
  central seed; a real run's read from the egg-host locked file the auxiliary manifest pins,
  :func:`gcpsig.controls.runners.e_calibration.egghosts_failures`), its events' categories from
  the two raters' reconciled coding with Cohen's κ on the tuning-set events, exactly (a real run),
  or the plan's random thirds (a dry run). A real run also holds the plan to §9.4's gate geometry
  (:func:`geometry_failures`: every main-set event of the pinned registry, each year thinned to 65
  eggs at the plan's draw), the population raster it read and the raters' two sheets to §11's
  frozen sha256s (:func:`raster_read`, :func:`coding_sheets_read`), and the coding to every event
  the plan reads (:func:`lock_plan`), and records the registry, raster and sheets (review round
  10, K3, K5, K1, I3). Either kind refuses a central plan that states no background and candidate
  pool (:func:`model_failure`; the owner's decision of 2026-12-09, option 1): a design run's model
  cannot gate the lock-in. The period design's tiles carry the same background. Written once to
  ``DIR/lock.json``.
- ``owed``: :func:`decide` over every record gathered so far, in a ``DIR/runs/`` this lock claims
  (:func:`runs_held`: a re-planned battery runs in a fresh directory). Sizing is owed first, on each
  of the three readings, once (the period rule's two halves on one design and one draw, amendment
  2026-12-09, first entry; the outage arm's central top before the central sizing, amendment
  2026-12-09, eleventh entry): a cell is sized on the headline statistic, which reads no minimum, so
  every ladder step reuses it. Each owed run becomes a central plan or a period design, both halves'
  runs one design's, under ``DIR/runs/<central|period>/<minimums>/`` and its tasks lines of
  ``DIR/owed.txt``, one harness command a line; a task already recorded is skipped by its harness,
  so a null's second stage re-issues its table and runs only what is new. The unthinned rosters are
  run on the same replicates, every power cell's 400 and each null's first 250, none of them running
  a second stage, and reported beside the gate's (§9.4, Geometry; review round 9, K6; amendment
  2026-12-10, fifth entry): the central harness draws them beside the gate geometry on a plan of
  their own at each step, each null to :data:`~gcpsig.controls.runners.battery_lockin.
  UNTHINNED_NULL_REPLICATES` (:func:`central_step_plans`), and the period rule's on a design of
  their own (:data:`PERIOD_UNTHINNED`), its nulls' table 250 long, sized on their own, under
  ``DIR/runs/period_unthinned/``; once :func:`decide` gives its verdict, the unthinned rows of
  every rate it read are owed. Both harnesses compute the §5.1 feature in the lock's form
  (:data:`~gcpsig.controls.runners.battery_lockin.FEATURE_FORM`; amendment 2026-12-10, sixth
  entry), which the lock's central plan and every period design state.
- ``compose``: once nothing is owed, the verdict, written once to ``DIR/battery.json`` under
  :data:`CONTROL_ID`, refused unless §6.9.9's validation file is still the bytes ``plan`` read
  (:func:`mask_family_unmoved`), so the sha256 the verdict echoes is the file's. Beside it, in
  ``DIR/battery_deposit/``, the deposit: :func:`decide`'s inputs, each file named by its sha256
  (:func:`deposit_and_compose`), the records it read and each mechanism's sizing (with every
  harness file they came from, by path and sha256, :func:`record_sources`) and ``lock.json``'s own
  bytes. Every replicate and sizing must name the commit compose runs at, and the verdict's import
  manifest records the harness scripts' blobs (:func:`harness_scripts`), so the lock-in gate ties
  the code that drew them to R (review round 10, I2). The verdict is composed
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
- Review round 10 (2026-12-09): the real lock's inputs held (K1, K3, K5), the coding complete (I3),
  the runs directory claimed (I1), every replicate's commit (I2).
- Review round 9, K6 (fixed 2026-12-10): §9.4's unthinned rosters, gathered on the central reading
  and drawn on the period rule's.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Mapping, Sequence
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_battery_calibration as cal
import study1_period_battery_calibration as period
import study1_period_rule as period_rule

import gcpsig.alternatives.auxiliary as aux
import gcpsig.controls.runners.battery_lockin as bl
from gcpsig.alternatives import event_category as ec
from gcpsig.alternatives.device_family import FAMILIES
from gcpsig.config import RNG_SEED
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners import e_calibration as ecal
from gcpsig.controls.runners import mask_family_validation as mv
from gcpsig.controls.runners._verdict import (
    import_manifest,
    read_verdict_envelope,
    start_state,
    write_verdict,
)
from gcpsig.controls.runners.phase4_enrichment_control import load_main_set_calendar
from gcpsig.registered import PROVISIONAL_MINIMUMS

CONTROL_ID = bl.CONTROL_ID
LOCK_FILE = "lock.json"
VERDICT_FILE = "battery.json"
OWED_FILE = "owed.txt"
#: ``DIR/runs/``'s claim: the sha256 of the ``lock.json`` whose runs it holds (:func:`runs_held`).
RUNS_LOCK = "lock.sha256"
#: §11's manifest keys for the population raster and the two raters' returned sheets.
RASTER = "raster"
SHEETS = ("event_category_first", "event_category_second")
#: The gate geometry §9.4 reads (amendment 2026-11-21, second entry); the unthinned one is reported.
GATE_GEOMETRY = bl.GATE_GEOMETRY
UNTHINNED_GEOMETRY = bl.UNTHINNED_GEOMETRY
#: The period rule's runs directory for each geometry under ``DIR/runs/``, and its base design's
#: file under ``DIR/runs/base/``: the gate's, and the unthinned rosters' (review round 9, K6).
PERIOD_RUNS: dict[str, tuple[str, str]] = {
    GATE_GEOMETRY: ("period", "design.json"),
    UNTHINNED_GEOMETRY: ("period_unthinned", "design_unthinned.json"),
}
PERIOD_UNTHINNED = PERIOD_RUNS[UNTHINNED_GEOMETRY][0]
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
    """Return the locked c, threshold and N_cal, and each period half's floor read at them.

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
    # Each period half is sized to its own floor (amendment 2026-12-09, first entry).
    return {
        "c_phi": c,
        "threshold": threshold,
        "n_cal": n_cal,
        "keep_floor": float(f["floors"]["period_keep"]),
        "flip_floor": float(f["floors"]["period_flip"]),
    }


def tuning_event_ids(registry: Path) -> list[int]:
    """Return the tuning set's events at the headline T, from the pinned registry snapshot.

    §9.4 reads Cohen's κ on the tuning-set events, a window two events register identically read
    once, by the first in registry order (the owner's decision of 2026-12-09, item 3 (a);
    :func:`gcpsig.alternatives.battery_run.tuning_event_ids`): 41 on the pinned snapshot.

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


def main_set_starts(registry: Path) -> tuple[str, dict[int, str]]:
    """Return the pinned registry snapshot's sha256 and every planned main-set event's start.

    The events are the central harness's own reading of the registry
    (``study1_battery_calibration.registry_starts``, which its plan step builds the geometries on),
    each start as the plan writes it.

    Raises
    ------
    ValueError
        If the file is not the pinned snapshot.
    """
    from gcpsig.acquisition.phase1_run import REGISTRY_SNAPSHOT_SHA256

    sha256 = _sha256(registry)
    if sha256 != REGISTRY_SNAPSHOT_SHA256:
        raise ValueError(f"{registry} is not the pinned registry snapshot")
    starts = cal.registry_starts(registry)["main"]
    return sha256, {event: t.isoformat() for event, t in starts.items()}


def geometry_failures(
    plan: Mapping[str, Any], registry_sha256: str, starts: Mapping[int, str]
) -> list[str]:
    """Return why a real lock's central plan is not §9.4's gate geometry; ``[]`` if it is.

    §9.4, Geometry: "Every parsed main-set event … at its §5.3 headline window … The rosters are
    thinned at random, year by year, to at most 65 eggs, the late-era network size of §6.8.7, and
    this thinned geometry is the one every gate below reads. The unthinned rosters, an upper bound
    since the file's end dates are mostly absent, are run on the same replicates, every power cell's
    400 and each null's first 250, none of them running a second stage, and reported beside it, each
    null's rate with its count and its exact one-sided 99% upper bound." Held, in order:

    - the plan names the registry it read (``build_plan``), and it is the pinned snapshot the lock
      is given, ``registry_sha256``;
    - both main geometries hold the registry's main-set events, ``starts``, each at its start;
    - the plan thins every main-set year, and to :data:`study1_battery_calibration.NETWORK_SIZE`
      eggs: no size, an empty map or a year left out keeps every egg of that year, and any other
      size is not §9.4's;
    - the thinned geometry is the unthinned one thinned at the plan's own draw
      (``study1_battery_calibration.thin_rosters`` at the plan's seed + 7, as ``build_plan``
      draws it), each event keeping its eggs' families and sites;
    - every event window of either geometry holds at least
      :data:`study1_battery_calibration.COVERAGE_MIN_EGGS` eggs, the size at which §6.9.4's
      per-cell arm's top, 0.08, keeps a window within criterion 5's tenth but with probability
      below 10⁻⁶ (amendment 2026-12-09, fifth entry).

    Until 2026-12-09 a real lock held the plan to its seed and its egg-host file only, and took a
    plan thinned to any size, or not at all (review round 10, K3). §9.5's check of the 65
    (``central_plan_failures``) is not read: §9.5 is retired (the owner's D2 decision; amendment
    2026-12-08, seventh entry), and that check is removed with its run.
    """
    failures: list[str] = []
    named = plan.get("registry")
    if not isinstance(named, Mapping) or named.get("sha256") != registry_sha256:
        failures.append(
            f"it names the registry {named!r}, not the pinned snapshot it is locked on "
            f"({registry_sha256})"
        )
    geometries = {g.get("name"): g for g in plan.get("geometries", [])}
    upper, thinned = geometries.get("main_upper"), geometries.get(GATE_GEOMETRY)
    if upper is None or thinned is None:
        return [*failures, f"it holds no main_upper and {GATE_GEOMETRY} geometries"]
    for g in (upper, thinned):
        held = {int(e["event_id"]): e["t_start"] for e in g["events"]}
        if held != dict(starts):
            failures.append(
                f"its {g['name']} geometry's {len(held)} events and starts are not the registry's "
                f"{len(starts)} main-set events at theirs"
            )
    years = sorted({datetime.fromisoformat(t).year for t in starts.values()})
    raw = plan.get("network_size")
    sizes: dict[int, Any] = (
        {int(year): size for year, size in raw.items()} if isinstance(raw, Mapping) else {}
    )
    left_out = [year for year in years if year not in sizes]
    other = {
        year: size
        for year, size in sizes.items()
        if type(size) is not int or size != cal.NETWORK_SIZE
    }
    if left_out or other:
        failures.append(
            f"it thins its rosters by network size {raw!r}: every main-set year is thinned to "
            f"{cal.NETWORK_SIZE} eggs (§9.4), and years {left_out[:5]} are left out and {other} "
            "are not"
        )
    if failures:
        return failures
    rosters = {int(e["event_id"]): tuple(e["eggs"]) for e in upper["events"]}
    year_of = {
        int(e["event_id"]): datetime.fromisoformat(e["t_start"]).year for e in upper["events"]
    }
    kept = cal.thin_rosters(rosters, year_of, sizes, int(plan["seed"]) + 7)
    wanted = {}
    for e in upper["events"]:
        keep = [g in set(kept[int(e["event_id"])]) for g in e["eggs"]]
        wanted[int(e["event_id"])] = {
            **e,
            **{
                field: [v for v, k in zip(e[field], keep, strict=True) if k]
                for field in ("eggs", "families", "units")
            },
        }
    drawn = [int(e["event_id"]) for e in thinned["events"] if e != wanted.get(int(e["event_id"]))]
    if drawn:
        failures.append(
            f"its {GATE_GEOMETRY} rosters are not the unthinned ones thinned at its seed, in "
            f"{len(drawn)} events: {drawn[:5]}"
        )
    small = sorted(
        {
            int(e["event_id"])
            for g in (upper, thinned)
            for e in g["events"]
            if len(e["eggs"]) < cal.COVERAGE_MIN_EGGS
        }
    )
    if small:
        failures.append(
            f"events {small[:5]} hold a window of fewer than {cal.COVERAGE_MIN_EGGS} eggs, where "
            "§6.9.4's per-cell arm at the top of its range is missing more than criterion 5's "
            f"tenth with probability {cal.TAIL_STANDARD} or more (amendment draft [D-5])"
        )
    return failures


def raster_read(plan: Mapping[str, Any], manifest: Mapping[str, str | None]) -> dict[str, str]:
    """Return the population raster a real lock's central plan read: its path and sha256, frozen.

    §6.9.2's log-population regressor is read from the raster when the plan is built
    (``build_plan``), which records the file and the sha256 of its bytes. §11 freezes the raster
    in the auxiliary manifest, and the archive run reads it only through
    :func:`gcpsig.alternatives.auxiliary.check`; the lock checks the file the plan read by that
    same check, and the plan's record must be the bytes checked. Until 2026-12-09 the plan named no
    raster and a real lock took a log-population table from any (review round 10, K5).

    Raises
    ------
    ValueError
        If the plan names no raster, the file fails §11's check, or the plan read other bytes.
    """
    named = plan.get("raster")
    if not isinstance(named, Mapping) or not isinstance(named.get("path"), str):
        raise ValueError("a real lock's central plan names no population raster it read")
    checked = aux.check(Path(named["path"]), manifest[RASTER])
    if checked.failure is not None:
        raise ValueError(f"the population raster {named['path']} {checked.failure} (§11)")
    if named.get("sha256") != checked.sha256:
        raise ValueError(
            f"the central plan read the population raster as {named.get('sha256')!r}, not the "
            f"frozen {checked.sha256}"
        )
    return {"path": checked.path, "sha256": str(checked.sha256)}


def coding_sheets_read(
    first: Path, second: Path, manifest: Mapping[str, str | None]
) -> dict[str, dict[str, str]]:
    """Return the two raters' returned sheets as the lock records them: each path and sha256, frozen.

    §11 freezes both sheets in the auxiliary manifest (``event_category_first``,
    ``event_category_second``), and the archive run reads them only through
    :func:`gcpsig.alternatives.auxiliary.check`; the lock reads them through the same check
    before it reads κ or the categories from them. Until 2026-12-09 it read any two sheets and
    named neither (review round 10, K1).

    Raises
    ------
    ValueError
        If either sheet fails §11's check: unreadable, no sha256 frozen for it, or not the bytes
        frozen.
    """
    out: dict[str, dict[str, str]] = {}
    for name, path in zip(SHEETS, (first, second), strict=True):
        checked = aux.check(Path(path), manifest[name])
        if checked.failure is not None:
            raise ValueError(f"{aux.DATASETS[name]} {path} {checked.failure} (§11)")
        out[name] = {"path": checked.path, "sha256": str(checked.sha256)}
    return out


def coding_of(
    first: Mapping[int, str], second: Mapping[int, str], tuning: Sequence[int]
) -> tuple[dict[int, str], Fraction]:
    """Return the reconciled coding and Cohen's κ on the tuning-set events, exactly (§9.4, §6.9.3).

    Raises
    ------
    ValueError
        As :func:`gcpsig.alternatives.event_category.reconcile` raises, or if a tuning event is
        uncoded.
    """
    locked = ec.reconcile(first, second)
    return locked, ec.tuning_kappa(first, second, tuning)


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


def model_failure(plan: Mapping[str, Any]) -> str | None:
    """Return why a central plan cannot gate the lock-in for its windows' model, or ``None``.

    §9.4's lock run draws every window under a stated background and matches each event's
    baselines by §4.5 (the owner's decision of 2026-12-09, option 1): the plan must state both
    (``study1_battery_calibration.plan_model``). A plan stating neither is a design run's, drawn
    with no background and ten unmatched baselines; the harness still reads it so those runs
    reproduce, and the lock refuses it, real or stand-in, so it cannot gate the lock-in.
    """
    try:
        model = cal.plan_model(plan)
    except ValueError as malformed:
        return f"states its windows' model wrongly: {malformed}"
    if model.pools is None:
        return (
            "states no background and no candidate pool: it is a design run's model, whose "
            "windows carry no missingness and whose baselines are matched on nothing (the "
            "owner's decision of 2026-12-09); rebuild it with the plan step's --background-cell "
            "and --background-outage"
        )
    return None


def lock_plan(
    base: Mapping[str, Any], values: Mapping[str, float], coding: Mapping[int, str] | None
) -> dict[str, Any]:
    """Return the central harness's plan at the locked values: every cell of §9.4's lock run.

    The cells are the plain null, a power cell per family, the population, a cell per category
    (amendment 2026-12-04), §6.9.4's two arms and the six missing-data nulls. With a coding, each
    event's category is its locked one, and the coding must code every event the plan reads, as
    the archive run's must (``battery_run.coding_failure``): an event the raters never coded is not
    ``unclassifiable``, which §6.9.3 gives to an event not cleanly assignable or coded differently.
    Until 2026-12-09 an uncoded event was calibrated as ``unclassifiable``, so sheets holding the
    tuning stage alone demoted §6.9.3 "on the geometry's composition" (review round 10, I3).

    Raises
    ------
    ValueError
        If the coding leaves out an event of the plan's geometries.
    """
    plan: dict[str, Any] = json.loads(json.dumps(base))
    if coding is not None:
        read = {int(e["event_id"]) for g in plan["geometries"] for e in g["events"]}
        uncoded = sorted(read - set(coding))
        if uncoded:
            raise ValueError(
                f"the raters' sheets leave out {len(uncoded)} events the lock's geometry reads: "
                f"{uncoded[:5]}; the lock waits for a coding of every event"
            )
        for g in plan["geometries"]:
            for e in g["events"]:
                e["category"] = coding[int(e["event_id"])]
    power = [c for t in bl.SECTIONS for c in bl.power_cells(t, FAMILIES, ec.CATEGORIES)]
    plan.update(
        c_phi=values["c_phi"],
        threshold=values["threshold"],
        seed=lock_seed("central"),
        cells=["null", *power, *(c for c in bl.NULL_CELLS if c != "null")],
        replicates={"null": bl.NULL_STAGES[0], "power": bl.POWER_REPLICATES},
        block=10,
        # The form every task computes the §5.1 feature in (amendment 2026-12-10, sixth entry);
        # each row the harness writes states it and the map's digest.
        feature_form=bl.FEATURE_FORM,
    )
    return plan


def _lock_read(out: Path) -> tuple[bytes, dict[str, Any]]:
    """Return ``DIR/lock.json``'s bytes and the plan they hold, read once."""
    data = (out / LOCK_FILE).read_bytes()
    lock = json.loads(data)
    if not isinstance(lock, dict) or lock.get("control_id") != CONTROL_ID:
        raise ValueError(f"{out / LOCK_FILE} is not a §9.4 lock plan")
    return data, lock


def composition(plan: Mapping[str, Any]) -> bl.Composition:
    """Return the gate geometry's composition, for the ladder's demotion rule."""
    return bl.gate_composition(plan)


def gather(
    out: Path, lock: Mapping[str, Any]
) -> dict[str, dict[str, dict[str, list[dict[str, Any]]]]]:
    """Return every record read so far, as :func:`decide` reads them, replicates in order.

    Central rows are the gate geometry's, each drawn at the lock's c and naming the commit its
    harness drew it at; a period row is filed under its half's reading
    (:data:`gcpsig.controls.runners.battery_lockin.PERIOD_READINGS`, amendment 2026-12-09, first
    entry) and given its task's replicate and its records' one commit (``read_records``), which was
    read and dropped until 2026-12-09 (review round 10, I2). The
    verdict holds them all to one commit (:func:`gcpsig.controls.runners.battery_lockin.
    records_commit`). The unthinned rosters' rows, the central harness's
    :data:`UNTHINNED_GEOMETRY` rows and the period rule's under ``DIR/runs/period_unthinned/``, are
    held alike and filed under each reading's twin
    (:data:`gcpsig.controls.runners.battery_lockin.UNTHINNED_READINGS`), which :func:`decide` does
    not read and its unthinned report does (review round 9, K6: until 2026-12-10 the central
    reading's were drawn and left out, and the period reading drew none).

    A central row states the background and candidate pool it was drawn under, and a period
    record its background; each must be the lock plan's (the owner's decision of 2026-12-09).

    Raises
    ------
    ValueError
        If a central row was drawn at another c than the lock's (review round 10, I1), or under
        another background or pool, or a period record under another background, or as the
        period harness's ``read_records`` refuses its records.
    """
    records: dict[str, dict[str, dict[str, list[dict[str, Any]]]]] = {}
    model = cal.record_entries(cal.plan_model(lock["plan"]))
    central_readings = {
        GATE_GEOMETRY: "central",
        UNTHINNED_GEOMETRY: bl.UNTHINNED_READINGS["central"],
    }
    for key_dir in sorted((out / "runs" / "central").glob("*/records")):
        key = key_dir.parent.name
        for name, rows in cal.read_records(key_dir).items():
            geometry, cell = name.split("|", 1)
            if geometry in central_readings:
                rows = sorted((r for r in rows if "skipped" not in r), key=lambda r: r["replicate"])
                drawn_at = sorted({repr(r.get("c_phi")) for r in rows} - {repr(lock["c_phi"])})
                if drawn_at:
                    raise ValueError(
                        f"{key_dir}: {geometry} {cell}'s rows were drawn at c {drawn_at}, not "
                        f"the lock's {lock['c_phi']}"
                    )
                other = [r["replicate"] for r in rows if {k: r.get(k) for k in model} != model]
                if other:
                    raise ValueError(
                        f"{key_dir}: {geometry} {cell}'s rows {other[:5]} were not drawn under "
                        f"the lock's background and candidate pools {model}"
                    )
                reading = central_readings[geometry]
                records.setdefault(reading, {}).setdefault(key, {})[cell] = rows
    for geometry, (directory, _) in PERIOD_RUNS.items():
        sized_path = out / "runs" / directory / "sized.json"
        for key_dir in sorted((out / "runs" / directory).glob("*/records")):
            key = key_dir.parent.name
            design = json.loads((key_dir.parent / "design.json").read_text(encoding="utf-8"))
            if design["geometry"]["name"] != geometry:
                raise ValueError(
                    f"{key_dir}: its design reads the {design['geometry']['name']!r} geometry, not "
                    f"{geometry!r}"
                )
            sized = json.loads(sized_path.read_text(encoding="utf-8"))
            docs, commit = period.read_records(key_dir, design, "main", sized, complete=False)
            under = [d["task"] for d in docs if d.get("background") != model.get("background")]
            if under:
                raise ValueError(
                    f"{key_dir}: tasks {under[:5]} were not drawn under the lock's background "
                    f"{model.get('background')}"
                )
            # Each half's rows are a reading of their own (amendment 2026-12-09, first entry); the
            # unthinned rosters' each half's twin (review round 9, K6).
            by_reading: dict[str, dict[str, list[dict[str, Any]]]] = {}
            for doc in docs:
                r = int(doc["task"]["replicate"])
                for half, cells in doc["halves"].items():
                    reading = bl.PERIOD_READINGS[half]
                    if geometry == UNTHINNED_GEOMETRY:
                        reading = bl.UNTHINNED_READINGS[reading]
                    # The form the task's features were computed in, which its record states
                    # once for its cells (amendment 2026-12-10, sixth entry); a record stating
                    # none gives its rows none, and the verdict is refused.
                    form = {k: doc[k] for k in ("feature_form", "feature_digest") if k in doc}
                    for name, row in cells.items():
                        by_reading.setdefault(reading, {}).setdefault(name, []).append(
                            {**row, "replicate": r, "commit": commit, **form}
                        )
            for reading, cells in by_reading.items():
                records.setdefault(reading, {})[key] = {
                    n: sorted(rows, key=lambda r: r["replicate"]) for n, rows in cells.items()
                }
    return records


def cmd_plan(args: argparse.Namespace) -> int:
    """Fix the lock values, the geometry and its categories, once; read no archive file."""
    out = Path(args.out)
    kind = REAL if args.real else STAND_IN
    base = json.loads(Path(args.central_plan).read_text(encoding="utf-8"))
    background_failure = model_failure(base)
    if background_failure is not None:
        raise ValueError(f"the central plan {background_failure}")
    if kind == REAL:
        # §9.4's geometry is "from the egg-host locked file", the one the archive run reads under
        # the auxiliary manifest's sha256: a plan built from a draft snapshot, or from a locked file
        # the manifest does not pin, is refused, as §9.5's real plan was until §9.5's retirement
        # (round 8, S3; amendment 2026-12-08, seventh entry).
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
    coding: dict[int, str] | None = None
    kappa: Fraction | None = None
    inputs: dict[str, Any] = {}
    if kind == REAL:
        if not (args.first_rater and args.second_rater):
            raise ValueError("a real run reads the two raters' returned sheets")
        # §9.4's gate geometry, the raster §6.9.2's regressor was read from and the raters' sheets,
        # each held to the protocol and to §11's frozen sha256 before anything is read from them
        # (review round 10, K3, K5, K1); the lock records each.
        manifest = aux.read_manifest(ecal.AUXILIARY_MANIFEST)
        registry_sha256, starts = main_set_starts(Path(args.registry))
        refused = geometry_failures(base, registry_sha256, starts)
        if refused:
            raise ValueError("a real lock's central plan is not §9.4's: " + "; ".join(refused))
        inputs = {
            "registry": {"path": str(Path(args.registry).resolve()), "sha256": registry_sha256},
            "raster": raster_read(base, manifest),
            "coding_sheets": coding_sheets_read(
                Path(args.first_rater), Path(args.second_rater), manifest
            ),
        }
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
        # κ as a float, and exactly, as decide compares it with §10's floor (round 10, I4).
        "kappa": None if kappa is None else float(kappa),
        "kappa_exact": None if kappa is None else str(kappa),
        **inputs,
        "mask_family": mask_family,
        "plan": plan,
    }
    out.mkdir(parents=True, exist_ok=True)
    write_exclusive(out / LOCK_FILE, (json.dumps(lock) + "\n").encode("utf-8"))
    print(f"planned a {kind} lock run at c = {values['c_phi']}, κ = {kappa}")
    return 0


def _decide(out: Path, lock: Mapping[str, Any]) -> bl.Decision:
    return bl.decide_lock(gather(out, lock), lock)


def sizing_of(out: Path, lock: Mapping[str, Any]) -> dict[str, dict[str, dict[str, Any]]]:
    """Return each mechanism's sizing on each reading as its harness wrote it, for the deposit.

    Its status, magnitude and commit (:func:`gcpsig.controls.runners.battery_lockin.sizing_read`).

    Central: the gate geometry's sizing file of each power cell (``runs/central/sized/``), which
    names its own commit, the outage arm's with the top its range was computed to
    (``runs/outage_top/top.json``, amendment 2026-12-09, eleventh entry). Period: each half's cells
    in the period sizing (``runs/period/sized.json``), each with the sizing's commit, under the
    half's reading (amendment 2026-12-09, first entry). The unthinned rosters' alike, each reading's
    under its twin (:data:`gcpsig.controls.runners.battery_lockin.UNTHINNED_READINGS`): the central
    :data:`UNTHINNED_GEOMETRY` files and ``runs/period_unthinned/sized.json`` (review round 9, K6).
    A file not yet written gives nothing, and the verdict is then refused.

    Raises
    ------
    ValueError
        If the period sizing holds no cells on a half.
    """
    twin = bl.UNTHINNED_READINGS
    sizing: dict[str, dict[str, dict[str, Any]]] = {r: {} for r in (*bl.READINGS, *twin.values())}
    sized_dir = out / "runs" / "central" / "sized"
    top_path = out / "runs" / OUTAGE_DIR / "top.json"
    for geometry, reading in ((GATE_GEOMETRY, "central"), (UNTHINNED_GEOMETRY, twin["central"])):
        for cell in bl.mechanism_cells():
            path = sized_dir / f"{geometry}__{cell.replace(':', '-')}.json"
            if path.exists():
                row = json.loads(path.read_text(encoding="utf-8"))
                sizing[reading][cell] = {k: row.get(k) for k in ("status", "magnitude", "commit")}
                if reading == "central" and cell == OUTAGE_CELL and top_path.exists():
                    # The search range's top the arm was sized within (amendment 2026-12-09,
                    # eleventh entry).
                    sizing[reading][cell]["outage_top"] = json.loads(
                        top_path.read_text(encoding="utf-8")
                    )
    for geometry, (directory, _) in PERIOD_RUNS.items():
        period_sized = out / "runs" / directory / "sized.json"
        if not period_sized.exists():
            continue
        doc = json.loads(period_sized.read_text(encoding="utf-8"))
        for half, reading in bl.PERIOD_READINGS.items():
            filed = twin[reading] if geometry == UNTHINNED_GEOMETRY else reading
            for cell, entry in period.sized_cells(doc, period.cast_half(half)).items():
                sizing[filed][cell] = {
                    "status": entry.get("status"),
                    "magnitude": entry.get("magnitude"),
                    "commit": doc.get("commit"),
                }
    return sizing


def runs_held(out: Path, lock_bytes: bytes, *, claim: bool) -> None:
    """Refuse a ``DIR/runs/`` drawn under another lock than ``lock.json``; with ``claim``, make one.

    Every harness file under ``DIR/runs/`` was drawn at the values of the lock that issued it: the
    base plan the central sizing reads, the sizing files, each step's plan and design, and the
    records. ``plan`` writes ``lock.json`` once, so a battery re-planned in the same directory
    (``lock.json`` removed and ``plan`` run again, the cure for several of the gate's refusals)
    reused all of them at the old values while its verdict echoed the new (review round 10, I1).
    The directory is claimed by the lock that first issues runs into it, by ``lock.json``'s
    sha256 in ``DIR/runs/lock.sha256``, the sha256 the deposit names the lock by; every later
    step refuses it under another lock, so a re-planned battery starts in a fresh directory.

    Raises
    ------
    ValueError
        If ``DIR/runs/`` exists and is not claimed by this lock.
    """
    runs = out / "runs"
    digest = hashlib.sha256(lock_bytes).hexdigest()
    stamp = runs / RUNS_LOCK
    if not runs.exists():
        if claim:
            runs.mkdir(parents=True)
            write_exclusive(stamp, (digest + "\n").encode("utf-8"))
        return
    found = stamp.read_text(encoding="utf-8").strip() if stamp.exists() else None
    if found != digest:
        raise ValueError(
            f"{runs} holds runs drawn under another lock ({found!r}), not lock.json's {digest}: "
            "a re-planned battery runs in a fresh directory"
        )


def record_sources(out: Path) -> list[dict[str, str]]:
    """Return every harness file the deposit is read from, by its path under ``out`` and its sha256.

    The central records of every minimums, the plans that drew them, the base plan the central
    sizing read and the sizing files (named since 2026-12-09, review round 10, I1 and K4), and the
    outage arm's top with the plan and shares it was read from (amendment 2026-12-09, eleventh
    entry); the period records, each minimums' period design, the base design and the period sizing,
    on the gate geometry and on the unthinned rosters (:data:`PERIOD_RUNS`; review round 9, K6); and
    the runs directory's claim (:func:`runs_held`).
    """
    runs = out / "runs"
    paths = [
        *runs.glob("central/*/records/*.json"),
        *runs.glob("central/*/plan_*.json"),
        *runs.glob("central/sized/*.json"),
        *runs.glob(f"{OUTAGE_DIR}/plan.json"),
        *runs.glob(f"{OUTAGE_DIR}/shares/*.json"),
        *runs.glob(f"{OUTAGE_DIR}/top.json"),
        *runs.glob("base/plan.json"),
        *runs.glob(RUNS_LOCK),
    ]
    for directory, design in PERIOD_RUNS.values():
        paths += [
            *runs.glob(f"base/{design}"),
            *runs.glob(f"{directory}/*/records/*.json"),
            *runs.glob(f"{directory}/*/design.json"),
            *runs.glob(f"{directory}/sized.json"),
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
    sizing: bl.Sizing,
) -> bl.BatteryLockinResult:
    """Deposit :func:`decide`'s inputs in ``out``, and return the verdict they give.

    The records and each mechanism's sizing (with ``sources``, the harness files they came from)
    and the lock plan's bytes go into ``out/battery_deposit/``, each under its sha256
    (:func:`gcpsig.controls.runners.battery_lockin.deposit_path`); the verdict is composed from
    them as they read back from there, by the construction the lock-in gate re-runs
    (:func:`gcpsig.controls.runners.battery_lockin.compose_verdict`), and names them.

    Raises
    ------
    ValueError
        If anything is still owed, a mechanism has no sizing, the records name no one commit, or a
        deposit file under its name holds other bytes.
    """
    deposit = {
        "records_sha256": _deposit_file(out, bl.deposit_bytes(records, sources, sizing)),
        "lock_sha256": _deposit_file(out, lock_bytes),
    }
    deposited, lock, held = bl.read_deposit(out, deposit)
    return bl.compose_verdict(deposited, lock, deposit, held)


def _key_dir(out: Path, reading: str, minimums: Mapping[str, int]) -> Path:
    return out / "runs" / reading / bl.minimums_key(minimums)


def central_step_plan(
    lock: Mapping[str, Any],
    owed: Sequence[bl.Owed],
    *,
    geometry: str | None = None,
    null_cap: int | None = None,
) -> dict[str, Any]:
    """Return the central plan for owed runs at one minimums: their cells to their counts.

    ``geometry``, when given, is the one geometry the plan's tasks draw (``task_geometries``), and
    ``null_cap`` the most replicates a null cell is drawn to on it.
    """
    plan: dict[str, Any] = json.loads(json.dumps(lock["plan"]))
    counts: dict[str, int] = {}
    for o in owed:
        for cell in o.cells:
            counts[cell] = max(counts.get(cell, 0), o.replicates)
    if null_cap is not None:
        counts = {c: min(n, null_cap) if c in bl.NULL_CELLS else n for c, n in counts.items()}
    plan["cells"] = sorted(counts)
    plan["replicates_by_cell"] = counts
    if geometry is not None:
        plan["task_geometries"] = [geometry]
    minimums = dict(owed[0].minimums)
    if minimums != dict(PROVISIONAL_MINIMUMS):
        plan["minimums"] = minimums
    return plan


def central_step_plans(lock: Mapping[str, Any], owed: Sequence[bl.Owed]) -> list[dict[str, Any]]:
    """Return the central plans for owed runs at one minimums, one a geometry.

    The gate geometry's draws the cells the gate's own reading owes, at their counts. The unthinned
    geometry's draws every owed cell, on the same replicates, each null to its first
    :data:`~gcpsig.controls.runners.battery_lockin.UNTHINNED_NULL_REPLICATES` only: "every power
    cell's 400 and each null's first 250, none of them running a second stage" (§9.4, Geometry;
    amendment 2026-12-10, fifth entry). Until then one plan drew both geometries to the gate's
    counts, so a null the gate ran on to 2,000 drew its unthinned twin to 2,000 too.
    """
    gate = [o for o in owed if o.reading == "central"]
    plans = []
    if gate:
        plans.append(central_step_plan(lock, gate, geometry=GATE_GEOMETRY))
    plans.append(
        central_step_plan(
            lock, owed, geometry=UNTHINNED_GEOMETRY, null_cap=bl.UNTHINNED_NULL_REPLICATES
        )
    )
    return plans


def period_step_design(
    lock: Mapping[str, Any], minimums: Mapping[str, int], geometry: Any
) -> dict[str, Any]:
    """Return the period design at one minimums: the locked values, every lock cell, its nulls.

    The design is the same at every stage, so its records' digest never changes; a stage owes a
    prefix of its task table. Its tiles carry the lock plan's background
    (:func:`model_failure`: a lock's plan always states one), so its ``grid_range`` and every
    sizing step run under it end §6.9.4's per-cell arm where that background leaves §4.2's bar,
    0.29/0.99 at 1% (``period.cell_top``; amendment 2026-12-11, second entry). It names both
    halves' floors, so it reads both halves, each sized to its own floor (amendment 2026-12-09,
    first entry). The gate
    geometry's nulls' table is 2,000 long; the unthinned geometry's 250, its nulls' first stage and
    no second (amendment 2026-12-10, fifth entry). Its tiles' §5.1 feature is computed in the lock's
    form (:data:`~gcpsig.controls.runners.battery_lockin.FEATURE_FORM`; amendment 2026-12-10, sixth
    entry).
    """
    names = list(lock["plan"]["cells"])
    model = cal.plan_model(lock["plan"])
    unthinned = geometry.geometry.name == UNTHINNED_GEOMETRY
    return period.design_record(
        geometry,
        central_sha256=lock["central_plan_sha256"],
        calendar_sha256=lock["calendar_sha256"],
        power_replicates=bl.POWER_REPLICATES,
        null_replicates=bl.UNTHINNED_NULL_REPLICATES if unthinned else bl.NULL_STAGES[1],
        seed=int(lock["seeds"]["period"]),
        c_phi=float(lock["c_phi"]),
        keep_floor=float(lock["keep_floor"]),
        flip_floor=float(lock["flip_floor"]),
        minimums=None if dict(minimums) == dict(PROVISIONAL_MINIMUMS) else dict(minimums),
        cells=names,
        background=None if model.pools is None else model.background,
        feature_form=bl.FEATURE_FORM,
    )


def _period_geometry(lock: Mapping[str, Any], name: str = GATE_GEOMETRY) -> Any:
    """Return the lock plan's geometry ``name`` restricted to the calendar's events, with tiles."""
    calendar = load_main_set_calendar(Path(lock["calendar"]))
    tiles_of = {s.event_id: s.n_tiles for s in period_rule.schedules(calendar)}
    return period.period_geometry(lock["plan"], tiles_of, name)


def cmd_owed(args: argparse.Namespace) -> int:
    """Write what is owed now as harness plans and one command a line; print the count."""
    out = Path(args.out)
    lock_bytes, lock = _lock_read(out)
    runs_held(out, lock_bytes, claim=True)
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


#: The outage arm's central top's directory under ``DIR/runs/``: the plan its shares are drawn on,
#: one share file a level and replicate, and the top once the ladder stops (amendment 2026-12-09,
#: eleventh entry).
OUTAGE_DIR = "outage_top"
#: The cell whose central top the ladder computes.
OUTAGE_CELL = "missing_outage"


def _level_name(level: float) -> str:
    """Return a ladder level's file stem: ``background`` at 0, else ``rungKK``."""
    return "background" if level == 0.0 else f"rung{cal.OUTAGE_LADDER.index(level):02d}"


def _ladder_shares(directory: Path, lock: Mapping[str, Any]) -> dict[float, dict[int, Any]]:
    """Return each level's share files read so far: ``{level: {replicate: (share, commit)}}``.

    Each file is one replicate at one level, as the central harness's ``matching`` step writes it,
    on the gate geometry's outage cell under the lock plan's background and candidate pools.

    Raises
    ------
    ValueError
        If a file is not that, or names another replicate or level than its name.
    """
    model = cal.record_entries(cal.plan_model(lock["plan"]))
    shares: dict[float, dict[int, Any]] = {}
    for level in (0.0, *cal.OUTAGE_LADDER):
        for path in sorted(directory.glob(f"{_level_name(level)}_r*.json")):
            doc = json.loads(path.read_text(encoding="utf-8"))
            r = int(path.stem.rsplit("_r", 1)[1])
            held = {k: doc.get(k) for k in model}
            entry = (doc.get("by_magnitude") or {}).get(repr(level))
            if (
                doc.get("geometry") != GATE_GEOMETRY
                or doc.get("cell") != OUTAGE_CELL
                or (doc.get("first"), doc.get("replicates")) != (r, 1)
                or held != model
                or not isinstance(entry, Mapping)
                or len(entry.get("windows") or ()) != 1
            ):
                raise ValueError(
                    f"{path} is not replicate {r}'s share at {level} on {GATE_GEOMETRY}'s "
                    f"{OUTAGE_CELL} under the lock plan's model {model}"
                )
            shares.setdefault(level, {})[r] = (cal.full_share(entry["windows"][0]), doc["commit"])
    return shares


def outage_top_owed(
    out: Path, lock: Mapping[str, Any], script: Path
) -> tuple[list[str], dict[str, Any] | None]:
    """Return the share commands the outage arm's central top still owes, or the top once read.

    Amendment 2026-12-09 (eleventh entry): the outage arm's central search range is
    (0, top], the top computed here, on synthetic data, before the central sizing and before any
    main-set file is read. Each replicate of :data:`study1_battery_calibration.
    OUTAGE_LADDER_REPLICATES` is drawn at the background alone (magnitude 0) and at each rung, on
    the gate geometry's power draws, by the central harness's ``matching`` step on the lock plan
    (``DIR/runs/outage_top/plan.json``); its share is the share of its event windows that kept ten
    matched baselines. The background and the first rung are owed first, then one rung at a time
    while the ladder holds (``read_outage_ladder``), so no rung above the stop is drawn. Once it
    stops, the top, the background's median and each rung's two medians are written once to
    ``DIR/runs/outage_top/top.json``, with the one commit every share was drawn at.

    Raises
    ------
    ValueError
        If a share file is not the lock's (:func:`_ladder_shares`), or the shares read name more
        than one commit.
    """
    directory = out / "runs" / OUTAGE_DIR
    top_path = directory / "top.json"
    if top_path.exists():
        record: dict[str, Any] = json.loads(top_path.read_text(encoding="utf-8"))
        return [], record
    plan_path = directory / "plan.json"
    if not plan_path.exists():
        directory.mkdir(parents=True, exist_ok=True)
        write_exclusive(plan_path, (json.dumps(lock["plan"]) + "\n").encode("utf-8"))
    shares_dir = directory / "shares"
    shares = _ladder_shares(shares_dir, lock)
    n = cal.OUTAGE_LADDER_REPLICATES

    def missing(level: float) -> list[str]:
        held = shares.get(level, {})
        return [
            f"python {script / 'study1_battery_calibration.py'} matching --plan {plan_path} "
            f"--geometry {GATE_GEOMETRY} --cell {OUTAGE_CELL} --magnitudes {level!r} "
            f"--replicates 1 --first {r} --out {shares_dir / f'{_level_name(level)}_r{r:04d}.json'}"
            for r in range(n)
            if r not in held
        ]

    def complete(level: float) -> list[float] | None:
        held = shares.get(level, {})
        return [held[r][0] for r in range(n)] if all(r in held for r in range(n)) else None

    background = complete(0.0)
    first = cal.OUTAGE_LADDER[0]
    if background is None or complete(first) is None:
        return missing(0.0) + missing(first), None
    rungs = {m: v for m in cal.OUTAGE_LADDER if (v := complete(m)) is not None}
    read = cal.read_outage_ladder(background, rungs)
    if read["next"] is not None:
        return missing(read["next"]), None
    levels = (0.0, *(r["magnitude"] for r in read["rungs"]))
    commits = {shares[level][r][1] for level in levels for r in range(n)}
    if len(commits) != 1:
        raise ValueError(f"the outage ladder's shares name commits {sorted(map(str, commits))}")
    record = {
        "top": read["top"],
        "background_median": read["background_median"],
        "rungs": read["rungs"],
        "ladder": list(cal.OUTAGE_LADDER),
        "hold_share": cal.OUTAGE_HOLD_SHARE,
        "replicates": n,
        "geometry": GATE_GEOMETRY,
        "commit": commits.pop(),
    }
    write_exclusive(top_path, (json.dumps(record) + "\n").encode("utf-8"))
    return [], record


def sizing_owed(out: Path, lock: Mapping[str, Any], script: Path) -> list[str]:
    """Return the sizing commands still owed: empty once every reading is sized.

    Central: first the outage arm's top (:func:`outage_top_owed`), which the central sizing's plan
    states (``DIR/runs/base/plan.json``, the lock plan with ``outage_top``), then a size run for
    each power cell of each geometry whose sizing file is missing. Period: each sizing task not
    yet recorded, then, with all recorded, the composition of the sizing; the period reading's
    ranges are fixed, so it does not wait for the top. The period rule's unthinned rosters are
    sized the same way on their own design, ``DIR/runs/base/design_unthinned.json``, into
    ``DIR/runs/period_unthinned/sized.json``, as the central harness sizes each geometry of its
    plan (review round 9, K6).

    Raises
    ------
    ValueError
        As :func:`outage_top_owed` raises, or if the central sizing's plan states another top.
    """
    commands, top = outage_top_owed(out, lock, script)
    base = out / "runs" / "base"
    base.mkdir(parents=True, exist_ok=True)
    plan_path = base / "plan.json"
    sized_dir = out / "runs" / "central" / "sized"
    geometries = [] if top is None else lock["plan"]["geometries"]
    if top is not None:
        if not plan_path.exists():
            plan = {**lock["plan"], "outage_top": top["top"]}
            write_exclusive(plan_path, (json.dumps(plan) + "\n").encode("utf-8"))
        stated = json.loads(plan_path.read_text(encoding="utf-8")).get("outage_top")
        if stated != top["top"]:
            raise ValueError(f"{plan_path} states the outage top {stated!r}, not {top['top']!r}")
    for g in geometries:
        for cell in lock["plan"]["cells"]:
            if cell == "null" or cell.startswith("missing_null"):
                continue
            if (sized_dir / f"{g['name']}__{cell.replace(':', '-')}.json").exists():
                continue
            commands.append(
                f"python {script / 'study1_battery_calibration.py'} size --plan {plan_path} "
                f"--geometry {g['name']} --cell {cell} --out {sized_dir}"
            )
    for geometry, (directory, design_name) in PERIOD_RUNS.items():
        sized_period = out / "runs" / directory / "sized.json"
        if sized_period.exists():
            continue
        design_path = base / design_name
        if not design_path.exists():
            design = period_step_design(
                lock, PROVISIONAL_MINIMUMS, _period_geometry(lock, geometry)
            )
            write_exclusive(design_path, (json.dumps(design) + "\n").encode("utf-8"))
        design = json.loads(design_path.read_text(encoding="utf-8"))
        records = base / (
            "sizing_records" if directory == "period" else f"sizing_records_{directory}"
        )
        table = period.tasks(design, "size")
        missing = [i for i, t in enumerate(table) if not (records / f"{t.name}.json").exists()]
        for i in missing:
            commands.append(
                f"python {script / 'study1_period_battery_calibration.py'} task --plan "
                f"{design_path} --part size --index {i} --out {records}"
            )
        if not missing:
            sized_period.parent.mkdir(parents=True, exist_ok=True)
            commands.append(
                f"python {script / 'study1_period_battery_calibration.py'} size --plan "
                f"{design_path} --records {records} --out {sized_period}"
            )
    return commands


def _run_commands(
    out: Path, lock: Mapping[str, Any], owed: Sequence[bl.Owed], script: Path
) -> list[str]:
    commands: list[str] = []
    by_key: dict[tuple[str, str], list[bl.Owed]] = {}
    twin = bl.UNTHINNED_READINGS
    # The central harness draws the unthinned rosters beside the gate's in every task of a plan,
    # so a run owed on either is a central plan; the period rule's unthinned runs are their own
    # design's (review round 9, K6). Both period halves' runs at a minimums are one design's
    # (amendment 2026-12-09, first entry).
    harness_of = {
        "central": "central",
        twin["central"]: "central",
        **dict.fromkeys(bl.PERIOD_READINGS.values(), "period"),
        **{twin[reading]: PERIOD_UNTHINNED for reading in bl.PERIOD_READINGS.values()},
    }
    for o in owed:
        by_key.setdefault((harness_of[o.reading], bl.minimums_key(o.minimums)), []).append(o)
    half_of = {reading: half for half, reading in bl.PERIOD_READINGS.items()}
    half_of |= {twin[reading]: half for half, reading in bl.PERIOD_READINGS.items()}
    geometry_of = {directory: g for g, (directory, _) in PERIOD_RUNS.items()}
    for (reading, key), runs in sorted(by_key.items()):
        target = out / "runs" / reading / key
        target.mkdir(parents=True, exist_ok=True)
        if reading == "central":
            for plan in central_step_plans(lock, runs):
                path = target / f"plan_{len(list(target.glob('plan_*.json'))):02d}.json"
                write_exclusive(path, (json.dumps(plan) + "\n").encode("utf-8"))
                for i in range(len(cal.tasks(plan))):
                    commands.append(
                        f"python {script / 'study1_battery_calibration.py'} task --plan {path} "
                        f"--sized {out / 'runs' / 'central' / 'sized'} --index {i} "
                        f"--out {target / 'records'}"
                    )
        else:
            design_path = target / "design.json"
            if not design_path.exists():
                geometry = _period_geometry(lock, geometry_of[reading])
                design = period_step_design(lock, runs[0].minimums, geometry)
                write_exclusive(design_path, (json.dumps(design) + "\n").encode("utf-8"))
            design = json.loads(design_path.read_text(encoding="utf-8"))
            table = period.tasks(design, "main")
            # Each half's replicates owed of each cell. A half's shared tasks draw its power cells;
            # the first half's draw the plain null too, which every half reads, and each missing
            # null's task is read on every half, so each serves the half that owes most of it.
            need: dict[tuple[str, str], int] = {}
            for o in runs:
                for c in o.cells:
                    at = (half_of[o.reading], c)
                    need[at] = max(need.get(at, 0), o.replicates)
            first = period.halves_of(design)[0]
            for i, task in enumerate(table):
                if task.part == "shared":
                    power = [
                        n for (h, c), n in need.items() if h == task.half and c not in bl.NULL_CELLS
                    ]
                    nulls = [n for (h, c), n in need.items() if c == "null" and task.half == first]
                    limit = max([*power, *nulls], default=0)
                else:
                    limit = max((n for (h, c), n in need.items() if c == task.cell), default=0)
                if task.replicate < limit:
                    commands.append(
                        f"python {script / 'study1_period_battery_calibration.py'} task --plan "
                        f"{design_path} --part main --sized {out / 'runs' / reading / 'sized.json'} "
                        f"--index {i} --out {target / 'records'}"
                    )
    return commands


def cmd_compose(args: argparse.Namespace) -> int:
    """Write the deposit and the verdict once nothing is owed; refuse while anything is."""
    commit = start_state(Path(__file__))
    out = Path(args.out)
    lock_bytes, lock = _lock_read(out)
    mask_family_unmoved(lock)
    runs_held(out, lock_bytes, claim=False)
    records = gather(out, lock)
    owed = bl.decide_lock(records, lock).owed
    if owed:
        raise ValueError(f"{len(owed)} runs are still owed; run `owed`")
    sizing = sizing_of(out, lock)
    # The replicates were drawn by the harnesses in their own processes; the verdict names the
    # commit it is composed at and its import manifest names the harnesses, so they must be one.
    drawn_at = bl.records_commit(records, sizing)
    if drawn_at != commit:
        raise ValueError(
            f"the replicates and sizings were drawn at {drawn_at}, and compose runs at {commit}: "
            "compose at the commit that drew them"
        )
    verdict = deposit_and_compose(out, records, lock_bytes, record_sources(out), sizing)
    write_verdict(
        verdict,
        out / VERDICT_FILE,
        control_id=CONTROL_ID,
        notes=args.notes,
        git_commit=commit,
        manifest=import_manifest(scripts=harness_scripts()),
    )
    print(f"wrote {out / VERDICT_FILE}: surviving {verdict.surviving_tests}")
    return 0


def harness_scripts() -> list[Path]:
    """Return the harness scripts that draw the replicates, in this driver's repository.

    :data:`gcpsig.controls.runners.battery_lockin.HARNESS_SCRIPTS`, which the verdict's import
    manifest records by blob so the lock-in gate's import tie holds them to R (review round 10, I2).
    """
    root = Path(__file__).resolve().parents[1]
    return [root / path for path in bl.HARNESS_SCRIPTS]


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
