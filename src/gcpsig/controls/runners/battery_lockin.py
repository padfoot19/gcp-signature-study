r"""§9.4's battery at lock: what is owed next, and the verdict once nothing is.

§9.4 locks four values (``registered.yaml``'s ``battery``): whether §7.7's Bonferroni fallback is
adopted, the joint false-positive rate, the primary tests that survive the power gate, and the
minimums they run at. Its procedure is adaptive: a test below 80% climbs a ladder of raised
minimums, each step re-read on the same replicates, and the fallback, once adopted, re-reads power
at its per-test level and the rate on the tests that remain. This module is that procedure as one
pure function, :func:`decide`, over the records gathered so far: it returns the runs still owed, or
the verdict. The harnesses that draw the records are the design runs' own
(``scripts/study1_battery_calibration.py``, the central window's reading;
``scripts/study1_period_battery_calibration.py``, the period rule's), at the locked values; the
driver that turns owed runs into their plans is ``scripts/study1_battery_lockin.py``.

**The rules** (``docs/pre_registration.md`` §9.4 and §10):

- *Power.* A primary test (§6.9.1–§6.9.4) reaches the target at a level when every one of its power
  cells reads ``consistent`` in at least :data:`POWER_TARGET` of its :data:`POWER_REPLICATES`
  replicates, on both readings (amendment 2026-11-30, second entry). §6.9.1's cells are one a
  family, §6.9.3's one a category (amendment 2026-12-04), §6.9.2's the population cell, §6.9.4's
  its two arms, which must both clear.
- *The ladder.* A test below the target has all of its minimums raised one step at once
  (:data:`LADDER_STEP`) and its cells re-read at them; the first step at which both readings reach
  the target locks its minimums. It is demoted at the first step at which, on the geometry's
  composition, it would read underpowered whatever the data (:func:`underpowered_by_composition`),
  and §6.9.4, which has no minimums, is demoted where it falls short. A minimum is only raised.
- *§6.9.9* survives on its self-contained validation's verdict, and needs no fallback level.
- *§6.9.3's coding* (§10): a final κ below :data:`KAPPA_FLOOR` demotes §6.9.3.
- *The joint false-positive rate.* On each of the seven nulls, the share of replicates in which
  §7.7's rules name a mechanism, the tests the power gate demoted left out, at the minimums the
  surviving tests lock (amendment 2026-12-04); 250 first, and at least 2,000 for a null whose exact
  one-sided 99% upper bound at 250 is not below 0.10 (amendment 2026-11-26, third entry). A
  reading's rate is the largest of its seven; the battery's, the larger reading's.
- *The fallback.* Adopted if that rate exceeds :data:`JOINT_FP_TARGET`. Then each surviving test of
  §6.9.1–§6.9.4 is read at :data:`FALLBACK_LEVEL`, a test below the target climbing on from the
  minimums it holds, and the rate re-estimated at that level on the tests that remain; that rate
  is locked. Still above the target, the verdict says so, and the lock-in gate refuses it until an
  amendment resolves it (amendment 2026-11-29, ninth entry).

**A record** is a replicate's row as either harness writes it: ``levels[str(level)][test]`` holds
each primary test's verdict at each level, ``minimums`` the minimums it ran at, and ``replicate``
its number. A cell's rows are read as replicates 0, 1, 2, … in order, so each ladder step and each
re-read of the nulls reads the same replicates as the step before it (:func:`checked_rows`).

References
----------
- ``docs/pre_registration.md`` §9.4, §10, §7.7.
- ``docs/amendments.md`` 2026-11-22 (second entry), 2026-11-26 (third entry), 2026-11-29 (ninth
  entry), 2026-11-30 (second entry), 2026-12-04.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from scipy.stats import beta

from gcpsig.alternatives.attribution import (
    ALPHA,
    FALLBACK_DIVISOR,
    BatteryVerdicts,
    Coordinate,
    attribute,
)
from gcpsig.alternatives.event_category import UNCLASSIFIABLE
from gcpsig.registered import PROVISIONAL_MINIMUMS
from gcpsig.supervised.outcome import BaseOutcome

#: The verdict's control id, which the lock-in gate knows and K's writer reads the battery keys from.
CONTROL_ID: Final[str] = "§9.4 battery (lock-in)"
READINGS: Final[tuple[str, ...]] = ("central", "period")
#: §9.4's level, and the fallback's per-test level, α/4 (§7.7).
LEVEL: Final[float] = ALPHA
FALLBACK_LEVEL: Final[float] = ALPHA / FALLBACK_DIVISOR
POWER_TARGET: Final[float] = 0.80
POWER_REPLICATES: Final[int] = 400
JOINT_FP_TARGET: Final[float] = 0.10
NULL_STAGES: Final[tuple[int, int]] = (250, 2_000)
STAGE_CONFIDENCE: Final[float] = 0.99
KAPPA_FLOOR: Final[float] = 0.6

#: The primary tests of §6.9.1–§6.9.4, in section order, by the name a record reads them under.
SECTIONS: Final[dict[str, str]] = {
    "device_family": "§6.9.1",
    "population_density": "§6.9.2",
    "event_category": "§6.9.3",
    "timing_archive": "§6.9.4",
}
MASK_SECTION: Final[str] = "§6.9.9"
#: Each test's minimums (registered.yaml's names); §6.9.4 has none.
MINIMUM_KEYS: Final[dict[str, tuple[str, ...]]] = {
    "device_family": ("events_per_family", "eggs_per_family_per_event"),
    "population_density": ("events_per_egg", "contributing_eggs"),
    "event_category": ("events_per_category",),
    "timing_archive": (),
}
#: One ladder step (amendment 2026-11-30, second entry).
LADDER_STEP: Final[dict[str, int]] = {
    "events_per_family": 10,
    "events_per_egg": 10,
    "events_per_category": 10,
    "contributing_eggs": 5,
    "eggs_per_family_per_event": 1,
}
#: The seven nulls: one without missing data, and §6.9.4's two arms at three rates (§9.4).
NULL_RATES: Final[tuple[float, ...]] = (0.01, 0.05, 0.20)
NULL_CELLS: Final[tuple[str, ...]] = (
    "null",
    *(
        f"{kind}~r{rate}"
        for kind in ("missing_null_cell", "missing_null_outage")
        for rate in NULL_RATES
    ),
)


def _level(level: float) -> str:
    return str(level)


def stage_one_pass(n: int = NULL_STAGES[0], target: float = JOINT_FP_TARGET) -> int:
    """Return the largest count of ``n`` whose exact one-sided 99% upper bound lies below ``target``."""
    return max(k for k in range(n + 1) if upper_bound(k, n) < target)


def upper_bound(k: int, n: int, confidence: float = STAGE_CONFIDENCE) -> float:
    """Return the exact (Clopper–Pearson) one-sided upper bound on a rate of ``k`` in ``n``."""
    return 1.0 if k >= n else float(beta.ppf(confidence, k + 1, n - k))


def power_cells(test: str, families: Sequence[str], categories: Sequence[str]) -> tuple[str, ...]:
    """Return a primary test's power cells, by the harnesses' cell names."""
    if test == "device_family":
        return tuple(f"family:{f}" for f in families)
    if test == "population_density":
        return ("population",)
    if test == "event_category":
        return tuple(f"category:{c}" for c in categories)
    if test == "timing_archive":
        return ("missing_cell", "missing_outage")
    raise ValueError(f"{test!r} is not a primary test of §6.9.1 to §6.9.4")


def raise_step(minimums: Mapping[str, int], test: str) -> dict[str, int]:
    """Return ``minimums`` with every one of ``test``'s raised one ladder step."""
    out = dict(minimums)
    for key in MINIMUM_KEYS[test]:
        out[key] = int(out[key]) + LADDER_STEP[key]
    return out


@dataclass(frozen=True)
class Composition:
    """What a geometry holds, for the ladder's demotion rule: no draw is read.

    ``family_eggs`` gives each family's egg count in each event it reaches, ``category_events``
    each category's event count, and ``unit_events`` each sited egg's (§6.9.2's unit's) count of
    events.
    """

    family_eggs: Mapping[str, Sequence[int]]
    category_events: Mapping[str, int]
    unit_events: Sequence[int]


def composition_of(events: Sequence[Mapping[str, Any]]) -> Composition:
    """Return a geometry's composition from its events as the central harness writes them.

    Each event names its roster's ``families`` and ``units`` (a site per egg, or ``None``) and its
    ``category``. An event coded ``unclassifiable`` is in no category's contrast (§6.9.3), so it
    counts toward none.
    """
    family_eggs: dict[str, list[int]] = {}
    category_events: dict[str, int] = {}
    unit_events: dict[Any, int] = {}
    for event in events:
        counts: dict[str, int] = {}
        for family in event["families"]:
            counts[family] = counts.get(family, 0) + 1
        for family, n in counts.items():
            family_eggs.setdefault(family, []).append(n)
        category = str(event["category"])
        if category != UNCLASSIFIABLE:
            category_events[category] = category_events.get(category, 0) + 1
        for unit in event["units"]:
            if unit is not None:
                key = tuple(unit)
                unit_events[key] = unit_events.get(key, 0) + 1
    return Composition(family_eggs, category_events, list(unit_events.values()))


def underpowered_by_composition(
    composition: Composition, test: str, minimums: Mapping[str, int]
) -> bool:
    """Whether ``test`` would read underpowered at ``minimums`` on the composition, whatever the data.

    §6.9.1 and §6.9.3: fewer than two strata reach the minimums (a family reaches them in the events
    where it has at least ``eggs_per_family_per_event`` eggs, at least ``events_per_family`` of
    them). §6.9.2: fewer units reach ``events_per_egg`` events than ``contributing_eggs``. §6.9.4
    has no minimums.
    """
    if test == "device_family":
        reaching = sum(
            sum(n >= minimums["eggs_per_family_per_event"] for n in eggs)
            >= minimums["events_per_family"]
            for eggs in composition.family_eggs.values()
        )
        return reaching < 2
    if test == "event_category":
        reaching = sum(
            n >= minimums["events_per_category"] for n in composition.category_events.values()
        )
        return reaching < 2
    if test == "population_density":
        reaching = sum(n >= minimums["events_per_egg"] for n in composition.unit_events)
        return reaching < minimums["contributing_eggs"]
    if test == "timing_archive":
        return False
    raise ValueError(f"{test!r} is not a primary test of §6.9.1 to §6.9.4")


def checked_rows(
    rows: Sequence[Mapping[str, Any]], minimums: Mapping[str, int], where: str
) -> Sequence[Mapping[str, Any]]:
    """Return ``rows``, refused unless they are replicates 0 to n − 1 in order at ``minimums``.

    Raises
    ------
    ValueError
        If a row is another replicate than its place, or ran at other minimums.
    """
    for i, row in enumerate(rows):
        if row.get("replicate") != i:
            raise ValueError(f"{where}: row {i} is replicate {row.get('replicate')!r}")
        if dict(row.get("minimums", {})) != dict(minimums):
            raise ValueError(f"{where}: replicate {i} ran at other minimums")
    return rows


def _consistent(row: Mapping[str, Any], test: str, level: float) -> bool:
    return bool(row["levels"][_level(level)][test] == "consistent")


def cell_power(rows: Sequence[Mapping[str, Any]], test: str, level: float) -> dict[str, Any]:
    """Return a power cell's count of ``consistent`` replicates, its count and its rate."""
    k = sum(_consistent(r, test, level) for r in rows)
    n = len(rows)
    return {"consistent": k, "n": n, "rate": k / n if n else None}


def _coordinate(verdict: str) -> Coordinate:
    return {
        "consistent": Coordinate.CONSISTENT,
        "not_supported": Coordinate.NOT_SUPPORTED,
        "underpowered": Coordinate.UNDERPOWERED,
    }[verdict]


def asserted(row: Mapping[str, Any], level: float, demoted: frozenset[str]) -> bool:
    """Whether §7.7's rules name a mechanism on a null replicate, its tests read at ``level``.

    A demoted test is left out (§10; attribution's ``Coordinate.DEMOTED``). §6.9.4 reads
    ``consistent`` or ``not_supported``. The base is Outcome 1, the strong confirmation every
    primary test is engaged for.
    """
    at = row["levels"][_level(level)]

    def coordinate(test: str) -> Coordinate:
        if test in demoted:
            return Coordinate.DEMOTED
        if test == "timing_archive":
            consistent = at[test] == "consistent"
            return Coordinate.CONSISTENT if consistent else Coordinate.NOT_SUPPORTED
        return _coordinate(at[test])

    verdicts = BatteryVerdicts(
        device_family=coordinate("device_family"),
        population_density=coordinate("population_density"),
        event_category=coordinate("event_category"),
        timing_archive=coordinate("timing_archive"),
    )
    return attribute(BaseOutcome.STRONG_CONFIRMATION, verdicts).mechanism is not None


def null_rate(
    rows: Sequence[Mapping[str, Any]], level: float, demoted: frozenset[str]
) -> dict[str, Any]:
    """Return a null's false-positive rate at the count the two-stage rule stops it at.

    ``"complete"`` is false when the null stands at the first stage above :func:`stage_one_pass` and
    has not yet reached the second stage's count; its rate is then not read.
    """
    first, second = NULL_STAGES
    n = len(rows)
    if n < first:
        return {"complete": False, "n": n, "needs": first}
    head = sum(asserted(r, level, demoted) for r in rows[:first])
    if head <= stage_one_pass(first):
        k, n_read, stage = head, first, f"within target at {first}"
    elif n < second:
        return {"complete": False, "n": n, "needs": second, "first_stage": head}
    else:
        k = sum(asserted(r, level, demoted) for r in rows)
        n_read, stage = n, f"run to {n}"
    return {
        "complete": True,
        "count": k,
        "n": n_read,
        "rate": k / n_read,
        "upper_bound": upper_bound(k, n_read),
        "stage": stage,
    }


Records = Mapping[str, Mapping[str, Mapping[str, Sequence[Mapping[str, Any]]]]]
"""``records[reading][minimums_key][cell]``: the rows read so far, by the minimums they ran at."""


def minimums_key(minimums: Mapping[str, int]) -> str:
    """Return the key records at ``minimums`` are filed under."""
    return ",".join(f"{k}={int(minimums[k])}" for k in sorted(PROVISIONAL_MINIMUMS))


@dataclass(frozen=True)
class Owed:
    """A run still owed: these cells on this reading at these minimums, to this many replicates."""

    reading: str
    kind: str
    cells: tuple[str, ...]
    minimums: Mapping[str, int]
    replicates: int


@dataclass
class _Ledger:
    owed: list[Owed] = field(default_factory=list)

    def rows(
        self,
        records: Records,
        reading: str,
        minimums: Mapping[str, int],
        cell: str,
        need: int,
        kind: str,
    ) -> Sequence[Mapping[str, Any]] | None:
        rows = records.get(reading, {}).get(minimums_key(minimums), {}).get(cell, ())
        checked_rows(rows, minimums, f"{reading} {cell}")
        if len(rows) < need:
            self.owed.append(Owed(reading, kind, (cell,), dict(minimums), need))
            return None
        return rows[:need] if kind == "power" else rows


def _test_power(
    ledger: _Ledger,
    records: Records,
    test: str,
    cells: Sequence[str],
    minimums: Mapping[str, int],
    level: float,
) -> dict[str, Any] | None:
    table: dict[str, dict[str, Any]] = {}
    for reading in READINGS:
        for cell in cells:
            rows = ledger.rows(records, reading, minimums, cell, POWER_REPLICATES, "power")
            if rows is not None:
                table[f"{reading}|{cell}"] = cell_power(rows, test, level)
    if len(table) < len(READINGS) * len(cells):
        return None
    reached = all(v["rate"] >= POWER_TARGET for v in table.values())
    return {"minimums": dict(minimums), "level": level, "cells": table, "reached": reached}


def _climb(
    ledger: _Ledger,
    records: Records,
    composition: Composition,
    test: str,
    cells: Sequence[str],
    start: Mapping[str, int],
    level: float,
    steps: list[dict[str, Any]],
) -> tuple[str, Mapping[str, int]] | None:
    """Climb ``test`` from ``start`` at ``level``; its outcome and minimums, or ``None`` if owed.

    A test that reaches the target holds the step's minimums; a demoted one keeps ``start``, since
    it no longer runs as a primary test and its raise locks nothing.
    """
    minimums = dict(start)
    while True:
        if underpowered_by_composition(composition, test, minimums):
            steps.append({"minimums": dict(minimums), "level": level, "underpowered": True})
            return "demoted: it would read underpowered on the geometry's composition", dict(start)
        power = _test_power(ledger, records, test, cells, minimums, level)
        if power is None:
            return None
        steps.append(power)
        if power["reached"]:
            return "survives", minimums
        if not MINIMUM_KEYS[test]:
            return (
                f"demoted: below {POWER_TARGET:.0%} at {level} with no minimum to raise",
                dict(start),
            )
        minimums = raise_step(minimums, test)


def _joint(
    ledger: _Ledger,
    records: Records,
    minimums: Mapping[str, int],
    level: float,
    demoted: frozenset[str],
) -> dict[str, Any] | None:
    by_reading: dict[str, Any] = {}
    complete = True
    for reading in READINGS:
        nulls: dict[str, Any] = {}
        for cell in NULL_CELLS:
            rows = records.get(reading, {}).get(minimums_key(minimums), {}).get(cell, ())
            read = null_rate(checked_rows(rows, minimums, f"{reading} {cell}"), level, demoted)
            if not read["complete"]:
                ledger.owed.append(Owed(reading, "null", (cell,), dict(minimums), read["needs"]))
                complete = False
            nulls[cell] = read
        by_reading[reading] = nulls
    if not complete:
        return None
    rates = {r: max(v["rate"] for v in by_reading[r].values()) for r in READINGS}
    return {
        "level": level,
        "minimums": dict(minimums),
        "demoted": sorted(demoted),
        "nulls": by_reading,
        "by_reading": rates,
        "rate": max(rates.values()),
    }


@dataclass(frozen=True)
class BatteryLockinResult:
    """§9.4's lock-in verdict, as :func:`decide` gives it and the driver echoes its construction.

    ``power`` holds every step each test was read at; ``joint_at_alpha`` and
    ``joint_under_fallback`` each null's rate, count, bound and stage on both readings.
    """

    fallback_adopted: bool
    joint_false_positive_rate: float
    joint_false_positive_target_met: bool
    surviving_tests: list[str]
    minimums: dict[str, int]
    outcomes: dict[str, str]
    kappa: float | None
    power: dict[str, list[dict[str, Any]]]
    joint_at_alpha: dict[str, Any]
    joint_under_fallback: dict[str, Any] | None
    config_echo: dict[str, Any]


@dataclass(frozen=True)
class Decision:
    """What :func:`decide` returns: the runs still owed, or the verdict once none is."""

    owed: tuple[Owed, ...]
    verdict: dict[str, Any] | None


def decide(
    records: Records,
    *,
    composition: Composition,
    families: Sequence[str],
    categories: Sequence[str],
    mask_family_passed: bool,
    kappa: float | None,
    start: Mapping[str, int] | None = None,
) -> Decision:
    """Return the runs §9.4's procedure still owes, or its verdict once nothing is owed.

    ``records`` hold every row read so far (:data:`Records`). ``mask_family_passed`` is §6.9.9's
    validation verdict; ``kappa`` §6.9.3's final κ, ``None`` for a dry run without coding.
    ``start`` is the minimums the ladder starts from, the provisional ones by default.
    """
    ledger = _Ledger()
    base = dict(PROVISIONAL_MINIMUMS if start is None else start)
    outcome: dict[str, str] = {}
    held: dict[str, Mapping[str, int]] = {}
    steps: dict[str, list[dict[str, Any]]] = {t: [] for t in SECTIONS}
    pending = False
    for test in SECTIONS:
        cells = power_cells(test, families, categories)
        result = _climb(ledger, records, composition, test, cells, base, ALPHA, steps[test])
        if result is None:
            pending = True
            continue
        outcome[test], held[test] = result
    if pending:
        return Decision(tuple(ledger.owed), None)
    if kappa is not None and kappa < KAPPA_FLOOR and outcome["event_category"] == "survives":
        outcome["event_category"] = f"demoted: final κ {kappa:.3f} below {KAPPA_FLOOR} (§10)"
    locked = _merge(base, held)
    demoted = frozenset(t for t, o in outcome.items() if o != "survives")
    first = _joint(ledger, records, locked, ALPHA, demoted)
    if first is None:
        return Decision(tuple(ledger.owed), None)
    fallback = first["rate"] > JOINT_FP_TARGET
    final = first
    if fallback:
        for test in SECTIONS:
            if test in demoted:
                continue
            cells = power_cells(test, families, categories)
            result = _climb(
                ledger, records, composition, test, cells, held[test], FALLBACK_LEVEL, steps[test]
            )
            if result is None:
                pending = True
                continue
            if result[0] != "survives":
                outcome[test] = f"{result[0]} (under the fallback)"
            held[test] = result[1]
        if pending:
            return Decision(tuple(ledger.owed), None)
        locked = _merge(base, held)
        demoted = frozenset(t for t, o in outcome.items() if o != "survives")
        again = _joint(ledger, records, locked, FALLBACK_LEVEL, demoted)
        if again is None:
            return Decision(tuple(ledger.owed), None)
        final = again
    surviving = [SECTIONS[t] for t in SECTIONS if outcome[t] == "survives"]
    if mask_family_passed:
        surviving.append(MASK_SECTION)
    verdict = {
        "fallback_adopted": fallback,
        "joint_false_positive_rate": final["rate"],
        "joint_false_positive_target_met": final["rate"] <= JOINT_FP_TARGET,
        "surviving_tests": surviving,
        "minimums": locked,
        "outcomes": {
            **{SECTIONS[t]: outcome[t] for t in SECTIONS},
            MASK_SECTION: "survives" if mask_family_passed else "demoted: its validation failed",
        },
        "kappa": kappa,
        "power": steps,
        "joint_at_alpha": first,
        "joint_under_fallback": final if fallback else None,
    }
    return Decision((), verdict)


def _merge(base: Mapping[str, int], held: Mapping[str, Mapping[str, int]]) -> dict[str, int]:
    """Return the minimums the battery locks: each test's own keys at what it holds."""
    out = dict(base)
    for test, minimums in held.items():
        for key in MINIMUM_KEYS[test]:
            out[key] = int(minimums[key])
    return out
