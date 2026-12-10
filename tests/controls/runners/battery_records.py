"""§9.4's lock-in battery verdict, with the deposit beside it, for the gate's, K's and the writer's tests.

Each verdict here is built by running :func:`~gcpsig.controls.runners.battery_lockin.decide`'s real
inputs through the driver's own compose step (``scripts/study1_battery_lockin.py``,
``deposit_and_compose``): records in decide's form, a row per replicate with each primary test's
verdict at both levels, the minimums it ran at and its number, and a lock plan in the shape the
driver's ``plan`` step writes (its gate geometry's events built here, their categories from a
coding through the driver's ``lock_plan``, κ, and §6.9.9's validation by the sha256 of its file
and its ``passed``). The driver deposits both, each under its sha256, and composes the verdict
from what it deposited; the verdict and the deposit are written into a verdict directory together,
as the operator copies them. Only the harness files are skipped: ``gather`` and its harness readers
are driven in ``test_battery_lockin_driver.py``, which runs the whole loop through ``main``.

Until 2026-12-06 this module wrote the verdict's JSON by hand, with empty ``power`` and
``joint_at_alpha``: nothing in it could be re-derived, and the gate did not try.

**The all-pass verdict** (:func:`write`, ``spec="passing"``), at the all-pass directory's c = 0.5
and N_cal = 30, holds the values the writer's stand-ins gave before the producers were built
(2026-12-05): no fallback, a joint rate of 0.078 and the provisional minimums, every test
surviving. Its rate is the central reading's plain null, 156 of 2,000: its first 250 replicates
hold more than 14 that §7.7's rules name a mechanism on, so the two-stage rule runs it on to
2,000 (amendment 2026-11-26, third entry); every other null names none in 250. Every power cell
reads consistent in 360 of 400 replicates on every reading, the central and each period half
(amendment 2026-12-09, first entry), at or above 320, 80%.
"""

from __future__ import annotations

import copy
import functools
import hashlib
import importlib.util
import json
import shutil
import sys
import tempfile
from collections.abc import Iterable, Mapping
from dataclasses import asdict
from fractions import Fraction
from pathlib import Path
from types import ModuleType
from typing import Any

from gcpsig.alternatives import event_category as ec
from gcpsig.alternatives.device_family import FAMILIES
from gcpsig.controls.runners import battery_lockin as bl
from gcpsig.controls.runners import mask_family_validation as mv
from gcpsig.controls.runners._verdict import VERDICT_SCHEMA_VERSION
from gcpsig.paths.polynomial_feature import feature_form_echo
from gcpsig.registered import PROVISIONAL_MINIMUMS
from tests.controls.runners import floors_records

_SCRIPT = Path(__file__).parents[3] / "scripts" / "study1_battery_lockin.py"
P: dict[str, int] = dict(PROVISIONAL_MINIMUMS)
TESTS = tuple(bl.SECTIONS)
#: The all-pass directory's event-set c and N_cal, at which the battery ran.
C_PHI, N_CAL = 0.5, 30
#: The all-pass directory's §9.2 threshold (its event-set verdict's ``threshold.median_mmd``,
#: ``test_aggregator._event_set_result``) and keep floor (its period-floors verdict's,
#: :func:`floors_records.passing_envelope`), at which the battery was sized: the values K registers
#: as ``effect_threshold`` and ``floors.period_keep``, which the gate and K's writer hold the
#: battery's echo to (review round 4, I1). They were 4e-4 and 2e-6, which neither verdict gave.
THRESHOLD = 2.5866e-4
KEEP_FLOOR: float = floors_records.passing_envelope()["result"]["floors"]["period_keep"]
#: The sign-flipping half's floor, which its cells are sized to (amendment 2026-12-09, first entry).
FLIP_FLOOR: float = floors_records.passing_envelope()["result"]["floors"]["period_flip"]
VERDICT_FILE = "battery.json"
VALIDATION_FILE = "mask_family_validation.json"
#: The commit every row and sizing here names, and the verdict's ``git_commit``: the verdict is
#: composed at the commit that drew its replicates (review round 10, I2).
COMMIT = "deadbeef"

Records = dict[str, dict[str, dict[str, list[dict[str, Any]]]]]


def driver() -> ModuleType:
    """The lock-in driver, loaded once from ``scripts/`` (it imports the two harnesses)."""
    name = "study1_battery_lockin"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------------------
# Rows, in decide's form
# ---------------------------------------------------------------------------


def row(
    r: int,
    minimums: Mapping[str, int],
    at_alpha: Iterable[str] = (),
    at_fallback: Iterable[str] = (),
) -> dict[str, Any]:
    """Replicate ``r``'s row: ``at_alpha`` tests read consistent at α, ``at_fallback`` at 0.0125;
    drawn at :data:`COMMIT`."""
    alpha, fallback = set(at_alpha), set(at_fallback)
    return {
        "replicate": r,
        "commit": COMMIT,
        "minimums": dict(minimums),
        # The form both harnesses compute the feature in at the lock, as every row states it
        # (amendment 2026-12-10, sixth entry).
        **feature_form_echo(bl.FEATURE_FORM, tau=3),
        "levels": {
            str(bl.LEVEL): {t: "consistent" if t in alpha else "not_supported" for t in TESTS},
            str(bl.FALLBACK_LEVEL): {
                t: "consistent" if t in fallback else "not_supported" for t in TESTS
            },
        },
    }


def power_cell(
    test: str, k: int, minimums: Mapping[str, int], *, k_fallback: int | None = None
) -> list[dict[str, Any]]:
    """A power cell's 400 rows: its test consistent in the first ``k`` (``k_fallback`` at 0.0125)."""
    kf = k if k_fallback is None else k_fallback
    return [
        row(r, minimums, [test] if r < k else [], [test] if r < kf else [])
        for r in range(bl.POWER_REPLICATES)
    ]


def null_cell(
    asserted: int, minimums: Mapping[str, int], *, n: int = bl.NULL_STAGES[0], at_fallback: int = 0
) -> list[dict[str, Any]]:
    """A null's ``n`` rows: §6.9.4 consistent, so §7.7's rule 1 names a mechanism, in the first
    ``asserted`` at α and the first ``at_fallback`` at 0.0125."""
    timing = ["timing_archive"]
    return [
        row(r, minimums, timing if r < asserted else [], timing if r < at_fallback else [])
        for r in range(n)
    ]


def null_rows(
    asserted: Iterable[int], minimums: Mapping[str, int], *, n: int
) -> list[dict[str, Any]]:
    """A null's ``n`` rows, §6.9.4 consistent at α in the replicates ``asserted`` and nowhere else."""
    named = set(asserted)
    return [row(r, minimums, ["timing_archive"] if r in named else []) for r in range(n)]


def power_records(
    minimums: Mapping[str, int] = P,
    *,
    k: int = 360,
    cells: Mapping[tuple[str, str], int] | None = None,
    k_fallback: Mapping[tuple[str, str], int] | None = None,
    tests: Iterable[str] = TESTS,
) -> Records:
    """Every power cell of ``tests`` on every reading at ``minimums``, each consistent in ``k`` of
    400; ``cells`` and ``k_fallback`` override a (reading, cell)'s count at α and at 0.0125."""
    records: Records = {}
    for reading in bl.READINGS:
        at = records.setdefault(reading, {}).setdefault(bl.minimums_key(minimums), {})
        for test in tests:
            for cell in bl.power_cells(test, FAMILIES, ec.CATEGORIES):
                at[cell] = power_cell(
                    test,
                    (cells or {}).get((reading, cell), k),
                    minimums,
                    k_fallback=(k_fallback or {}).get((reading, cell)),
                )
    return records


def with_nulls(
    records: Records,
    minimums: Mapping[str, int] = P,
    *,
    asserted: int = 0,
    nulls: Mapping[tuple[str, str], list[dict[str, Any]]] | None = None,
) -> Records:
    """``records`` with the seven nulls on every reading at ``minimums``, each of 250 rows naming a
    mechanism in ``asserted``; ``nulls`` gives a (reading, cell) its own rows."""
    for reading in bl.READINGS:
        at = records.setdefault(reading, {}).setdefault(bl.minimums_key(minimums), {})
        for cell in bl.NULL_CELLS:
            at[cell] = (nulls or {}).get((reading, cell)) or null_cell(asserted, minimums)
    return records


def with_unthinned(records: bl.Records) -> bl.Records:
    """``records`` with each reading's rows copied to its unthinned twin where it holds none
    (``bl.UNTHINNED_READINGS``): the unthinned rosters read as the gate geometry does, which §9.4
    reports beside it and which decides nothing (review round 9, K6)."""
    out = dict(copy.deepcopy(dict(records)))
    for reading in bl.READINGS:
        twin = bl.UNTHINNED_READINGS[reading]
        if reading in out and twin not in out:
            out[twin] = copy.deepcopy(out[reading])
    return out


def merged(*parts: Records) -> Records:
    """The records of every part, a later part's cell replacing an earlier's."""
    out: Records = {}
    for part in parts:
        for reading, keys in part.items():
            for key, cells in keys.items():
                out.setdefault(reading, {}).setdefault(key, {}).update(cells)
    return out


# ---------------------------------------------------------------------------
# The gate geometry and the lock plan
# ---------------------------------------------------------------------------


def events(
    n_events: int = 120, *, eggs_per_family: int = 8, categories: Iterable[str] | None = None
) -> list[dict[str, Any]]:
    """The gate geometry's events as the central harness writes them: each with ``eggs_per_family``
    sited eggs of each family, every egg in every event, a placeholder category the coding
    replaces.

    At the defaults the composition holds every provisional minimum: each family has 8 eggs in all
    120 events, each category 40 events under :func:`coding`, and 24 sited eggs reach 120 events
    each, which is 20 contributing eggs and fewer than the 25 one ladder step asks of §6.9.2.
    """
    eggs = list(range(1, 3 * eggs_per_family + 1))
    families = [f for f in FAMILIES for _ in range(eggs_per_family)]
    return [
        {
            "event_id": 1000 + i,
            "t_start": "2005-01-01T00:00:00+00:00",
            "eggs": eggs,
            "families": families,
            "units": [[e, 1.0 * e, 2.0] for e in eggs],
            "category": "split_at_random",
        }
        for i in range(n_events)
    ]


def coding(
    event_list: Iterable[Mapping[str, Any]], shares: Iterable[int] | None = None
) -> dict[int, str]:
    """The reconciled coding: the events in turn across the categories, or ``shares`` events to
    each category in order and the rest coded unclassifiable, every event coded (the lock refuses
    a coding that leaves one out, review round 10, I3)."""
    ids = [int(e["event_id"]) for e in event_list]
    if shares is None:
        return {e: ec.CATEGORIES[i % len(ec.CATEGORIES)] for i, e in enumerate(ids)}
    out: dict[int, str] = dict.fromkeys(ids, ec.UNCLASSIFIABLE)
    it = iter(ids)
    for category, n in zip(ec.CATEGORIES, shares, strict=True):
        for _ in range(n):
            out[next(it)] = category
    return out


def outage_top(commit: str = COMMIT, top: float = 0.004) -> dict[str, Any]:
    """The outage arm's central top as the lock-in driver writes it (amendment 2026-12-09, eleventh
    entry): the ladder read to ``top``, every rung up to it holding and the next failing, on shares
    drawn at ``commit``."""
    ladder = [0.00025 * 2**k for k in range(12)]
    stop = ladder.index(top) + 1
    rungs = [
        {
            "magnitude": m,
            "median": 1.0 if k < stop else 0.9,
            "background_median": 1.0,
            "holds": k < stop,
        }
        for k, m in enumerate(ladder[: stop + 1])
    ]
    return {
        "top": top,
        "background_median": 1.0,
        "rungs": rungs,
        "ladder": ladder,
        "hold_share": 0.99,
        "replicates": 100,
        "geometry": bl.GATE_GEOMETRY,
        "commit": commit,
    }


def sizing(
    statuses: Mapping[tuple[str, str], str] | None = None, *, commit: str = COMMIT
) -> dict[str, dict[str, dict[str, Any]]]:
    """Each mechanism's sizing on every reading and its unthinned twin as the harnesses write it:
    sized at magnitude 1.0, drawn at ``commit``; ``statuses`` gives a (reading, cell) another
    status. The outage arm's central sizing is at its range's top, which it carries
    (:func:`outage_top`, amendment 2026-12-09, eleventh entry)."""
    out: dict[str, dict[str, dict[str, Any]]] = {
        reading: {
            cell: {
                "status": (statuses or {}).get((reading, cell), "sized"),
                "magnitude": 1.0,
                "commit": commit,
            }
            for cell in bl.mechanism_cells()
        }
        for reading in (*bl.READINGS, *bl.UNTHINNED_READINGS.values())
    }
    reading, cell = bl.OUTAGE_TOP_SIZING
    top = outage_top(commit)
    out[reading][cell] |= {"magnitude": top["top"], "outage_top": top}
    return out


def central_plan(event_list: list[dict[str, Any]]) -> dict[str, Any]:
    """The central harness's plan at the lock seed: the unthinned and the thinned geometry."""
    d = driver()
    thinned = {"name": bl.GATE_GEOMETRY, "events": event_list, "unit_dist_km": {}}
    return {
        "seed": d.lock_seed("central"),
        "replicates": {"null": 2000, "power": 500},
        "block": 10,
        "geometries": [{**thinned, "name": "main_upper"}, thinned],
        "sizing": "headline",
        # The lock writes its form into the central plan (amendment 2026-12-10, sixth entry).
        "feature_form": bl.FEATURE_FORM,
    }


def lock(
    *,
    mask_family: Mapping[str, Any],
    kappa: Fraction | None = Fraction(4, 5),
    event_list: list[dict[str, Any]] | None = None,
    shares: Iterable[int] | None = None,
    kind: str = bl.REAL_KIND,
    values: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """A lock plan as the driver's ``plan`` step writes it, its categories from :func:`coding`, at
    the all-pass directory's (c, threshold, N, keep floor) or ``values`` in their place."""
    d = driver()
    event_list = events() if event_list is None else event_list
    base = central_plan(event_list)
    values = {
        "c_phi": C_PHI,
        "threshold": THRESHOLD,
        "n_cal": N_CAL,
        "keep_floor": KEEP_FLOOR,
        "flip_floor": FLIP_FLOOR,
        **(values or {}),
    }
    return {
        "control_id": bl.CONTROL_ID,
        "kind": kind,
        **values,
        "seeds": {r: d.lock_seed(r) for r in d.STREAMS},
        "central_plan_sha256": hashlib.sha256(json.dumps(base).encode("utf-8")).hexdigest(),
        "calendar": "calendar.json",
        "calendar_sha256": "a" * 64,
        "kappa": None if kappa is None else float(kappa),
        "kappa_exact": None if kappa is None else str(kappa),
        "mask_family": dict(mask_family),
        "plan": d.lock_plan(base, values, coding(event_list, shares)),
    }


# ---------------------------------------------------------------------------
# The verdict, through the driver's compose step
# ---------------------------------------------------------------------------


def compose(
    records: bl.Records,
    lock_plan: Mapping[str, Any],
    sized: Mapping[str, Mapping[str, Mapping[str, Any]]] | None = None,
) -> tuple[dict[str, Any], dict[str, bytes]]:
    """The verdict's envelope and its deposit's files, by name, as the driver's compose step writes
    them from ``records``, ``lock_plan`` and ``sized`` (every mechanism sized, :func:`sizing`, by
    default): the lock's bytes as ``plan`` writes them. A reading whose unthinned twin ``records``
    does not hold has its rows read on the twin too (:func:`with_unthinned`).

    Raises
    ------
    ValueError
        As the driver raises: a run still owed, records ``decide`` refuses.
    """
    lock_bytes = (json.dumps(lock_plan) + "\n").encode("utf-8")
    with tempfile.TemporaryDirectory(prefix="battery-") as scratch:
        out = Path(scratch)
        held = sizing() if sized is None else sized
        result = driver().deposit_and_compose(out, with_unthinned(records), lock_bytes, [], held)
        files = {p.name: p.read_bytes() for p in sorted((out / bl.DEPOSIT_DIR).iterdir())}
    return envelope(json.loads(json.dumps(asdict(result)))), files


def envelope(result: dict[str, Any]) -> dict[str, Any]:
    """The envelope ``write_verdict`` writes around ``result``."""
    return {
        "schema_version": VERDICT_SCHEMA_VERSION,
        "control_id": bl.CONTROL_ID,
        "timestamp": "2026-12-05T00:00:00+00:00",
        "git_commit": COMMIT,
        "notes": "test fixture",
        "result": result,
    }


def install(
    verdict_dir: Path,
    built: tuple[dict[str, Any], dict[str, bytes]],
    *,
    manifest: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Write a built verdict and its deposit into ``verdict_dir``, replacing any battery there, as
    the operator copies ``battery.json`` and ``battery_deposit/``; returns the envelope written."""
    doc, files = copy.deepcopy(built[0]), built[1]
    if manifest is not None:
        doc["import_manifest"] = dict(manifest)
    deposit = verdict_dir / bl.DEPOSIT_DIR
    shutil.rmtree(deposit, ignore_errors=True)
    deposit.mkdir()
    for name, data in files.items():
        (deposit / name).write_bytes(data)
    (verdict_dir / VERDICT_FILE).write_text(json.dumps(doc, indent=2) + "\n")
    return doc


def validation_read(verdict_dir: Path) -> dict[str, Any]:
    """§6.9.9's validation in ``verdict_dir`` as the battery's lock records it: its sha256, and the
    ``passed`` its records compose to (``False`` where they do not, as the gate reads it)."""
    path = verdict_dir / VALIDATION_FILE
    data = path.read_bytes()
    doc = json.loads(data)
    passed = not mv.validation_verdict_failures(doc) and doc["result"]["passed"] is True
    return {"path": str(path), "sha256": hashlib.sha256(data).hexdigest(), "passed": passed}


# ---------------------------------------------------------------------------
# The named verdicts the gate's and K's tests read
# ---------------------------------------------------------------------------

#: A test of §6.9.1-§6.9.4 demoted, by section: what demotes it, as ``decide`` writes it.
DEMOTED: dict[str, str] = {
    "§6.9.2": "demoted: it would read underpowered on the geometry's composition",
    "§6.9.3": f"demoted: final κ 0.550 below {bl.KAPPA_FLOOR} (§10)",
    "§6.9.4": f"demoted: below {bl.POWER_TARGET:.0%} at {bl.LEVEL} with no minimum to raise",
}
#: One ladder step for §6.9.1 (events per family 40, eggs per family per event 5), and §6.9.3
#: (events per category 40), from the provisional minimums (amendment 2026-11-30, second entry).
R1: dict[str, int] = bl.raise_step(P, "device_family")
R3: dict[str, int] = bl.raise_step(P, "event_category")
#: The category shares of ``composition``'s coding: one category of 30 or more events.
THIN_SHARES = (40, 20, 20)
#: The final κ of every named verdict but ``§6.9.3``'s, exactly (κ is a fraction of counts).
KAPPA = Fraction(4, 5)


def spec_records(spec: str) -> tuple[Records, Fraction, tuple[int, int, int] | None]:
    """A named verdict's records, κ, and its coding's category shares (``None``: in turn).

    Every power cell reads 360 of 400 (90%) unless named, and every null names no mechanism in
    250 unless named; the central reading's plain null names one in 156 of 2,000 where it is
    named "0.078" below.

    - ``passing``: the all-pass verdict (module docstring), the null at 0.078.
    - ``§6.9.2``: §6.9.2's population cell at 300 of 400 (75%) on the central reading, where one
      ladder step asks 25 contributing eggs of the geometry's 24 (:func:`events`): the ladder
      demotes it on the composition. The null at 0.078.
    - ``§6.9.3``: the all-pass records at a final κ of 0.55, below 0.6 (§10).
    - ``§6.9.4``: §6.9.4's outage arm at 100 of 400 on the sign-flipping half's reading alone,
      which no minimum can raise: §6.9.4 is demoted as a whole, for every reading (amendment
      2026-12-09, first entry); left out of §7.7's rules, it no longer names a mechanism on the
      nulls.
    - ``raised``: §6.9.1's Orion cell at 300 of 400 on the central reading; one step up
      (:data:`R1`, which the geometry's 8 eggs a family in 120 events hold), every family cell
      reads 340 of 400 (85%) on every reading. The nulls are read at R1, each naming a mechanism
      in 3 of 250.
    - ``composition``: a coding of 40, 20 and 20 events (:data:`THIN_SHARES`, the rest
      unclassifiable), so one category reaches 30 events: §6.9.3 is underpowered on the
      composition at the provisional minimums, and its cells, never read, are not recorded. The
      null at 0.078.
    - ``two_stage``: the central plain null names a mechanism in 14 of 250; the sign-flipping
      half's cell-missingness null at 0.05 in 15 of its first 250 and 150 of 2,000, so the joint
      rate is the largest of the three readings', that half's (amendment 2026-12-09, first entry).
    - ``fallback``: the central plain null names one in 300 of 2,000 at α, 0.15; at 0.0125 every
      cell keeps its power but §6.9.3's on the sign-flipping half's reading (200 of 400), which
      one step up (:data:`R3`; the categories hold 40 events each) reads 340 of 400 on every
      reading. The
      nulls at R3 name none at 0.0125.
    """
    zero078 = {("central", "null"): null_cell(156, P, n=bl.NULL_STAGES[1])}
    if spec in ("passing", "§6.9.3"):
        return (
            with_nulls(power_records(), nulls=zero078),
            Fraction(11, 20) if spec == "§6.9.3" else KAPPA,
            None,
        )
    if spec == "§6.9.2":
        return (
            with_nulls(power_records(cells={("central", "population"): 300}), nulls=zero078),
            KAPPA,
            None,
        )
    if spec == "§6.9.4":
        cells = {("period_flip", "missing_outage"): 100}
        return with_nulls(power_records(cells=cells), nulls=zero078), KAPPA, None
    if spec == "raised":
        return (
            merged(
                power_records(cells={("central", "family:Orion"): 300}),
                power_records(R1, k=340, tests=["device_family"]),
                with_nulls({}, R1, asserted=3),
            ),
            KAPPA,
            None,
        )
    if spec == "composition":
        tests = [t for t in TESTS if t != "event_category"]
        return with_nulls(power_records(tests=tests), nulls=zero078), KAPPA, THIN_SHARES
    if spec == "two_stage":
        nulls = {
            ("central", "null"): null_cell(14, P),
            ("period_flip", "missing_null_cell~r0.05"): null_rows(
                [*range(15), *range(250, 385)], P, n=bl.NULL_STAGES[1]
            ),
        }
        return with_nulls(power_records(), nulls=nulls), KAPPA, None
    if spec == "fallback":
        categories = bl.power_cells("event_category", FAMILIES, ec.CATEGORIES)
        return (
            merged(
                power_records(k_fallback={("period_flip", c): 200 for c in categories}),
                with_nulls({}, P, nulls={("central", "null"): null_cell(300, P, n=2_000)}),
                power_records(
                    R3,
                    k_fallback={(r, c): 340 for r in bl.READINGS for c in categories},
                    tests=["event_category"],
                ),
                with_nulls({}, R3),
            ),
            KAPPA,
            None,
        )
    raise ValueError(spec)


def spec_lock(
    spec: str, mask_family: Mapping[str, Any], values: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """A named verdict's lock plan, on ``mask_family``, at ``values`` where given (:func:`lock`)."""
    _, kappa, shares = spec_records(spec)
    return lock(mask_family=mask_family, kappa=kappa, shares=shares, values=values)


@functools.cache
def _built(spec: str, sha256: str, passed: bool) -> tuple[dict[str, Any], dict[str, bytes]]:
    records = spec_records(spec)[0]
    mask_family = {"path": VALIDATION_FILE, "sha256": sha256, "passed": passed}
    return compose(records, spec_lock(spec, mask_family))


def write(
    verdict_dir: Path,
    spec: str = "passing",
    *,
    manifest: Mapping[str, Any] | None = None,
    passed: bool | None = None,
) -> dict[str, Any]:
    """Write the named verdict (:func:`spec_records`) and its deposit into ``verdict_dir``, on the
    directory's §6.9.9 validation as the driver's ``plan`` step reads it: its sha256 and its
    ``passed``. A failing validation gives the verdict ``decide`` writes for it, §6.9.9 demoted.
    ``passed`` overrides the validation's own, for a lock that recorded what its records do not
    compose to (the driver refuses one; the gate must too)."""
    read = validation_read(verdict_dir)
    if passed is not None:
        read["passed"] = passed
    return install(verdict_dir, _built(spec, read["sha256"], read["passed"]), manifest=manifest)


def retie(verdict_dir: Path) -> dict[str, Any]:
    """Re-compose the battery in ``verdict_dir`` on the directory's validation as it now stands.

    For a test that rewrites the validation (tying it to R adds its import manifest): the
    battery's lock read the file by its bytes, so its deposit is re-composed through the driver
    with the lock's ``mask_family`` read again, as a fresh ``plan`` would read it, and the
    battery's import manifest kept.
    """
    doc = json.loads((verdict_dir / VERDICT_FILE).read_text())
    records, lock_plan, sized = bl.read_deposit(verdict_dir, doc["result"]["deposit"])
    lock_plan["mask_family"] = {
        **validation_read(verdict_dir),
        "path": lock_plan["mask_family"]["path"],
    }
    return install(
        verdict_dir, compose(records, lock_plan, sized), manifest=doc.get("import_manifest")
    )
