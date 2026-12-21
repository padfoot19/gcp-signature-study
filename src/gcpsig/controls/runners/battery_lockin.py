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
  replicates, on every reading (amendment 2026-11-30, second entry): the central window's and each
  half of the period rule's, each sized on its own (:data:`READINGS`; amendment 2026-12-09, first
  entry). §6.9.1's cells are one a family, §6.9.3's one a category (amendment 2026-12-04), §6.9.2's
  the population cell, §6.9.4's its two arms, which must both clear.
- *The ladder.* A test below the target on any reading has all of its minimums raised one step at
  once (:data:`LADDER_STEP`) and its cells re-read at them on every reading; the first step at which
  every reading reaches the target locks its minimums. It is demoted at the first step at which, on
  the geometry's composition, it would read underpowered whatever the data
  (:func:`underpowered_by_composition`), and §6.9.4, which has no minimums, is demoted as a whole,
  for every reading, when either arm falls short on any reading. A minimum is only raised.
- *A power cell's stratum* (amendment 2026-12-21). §6.9.1 and §6.9.3 are also demoted at the first
  step at which, on the geometry's composition, the stratum one of their power cells injects into
  does not reach the minimums (:func:`stratum_under_minimums`): neither reads a pair with a stratum
  under them, so that cell reads at the test's false-positive rate there and at every later step,
  and the test could lock no minimums. The check comes after the composition's and before power is
  read, at either level.
- *§6.9.9* survives on its self-contained validation's verdict, and needs no fallback level.
- *§6.9.3's coding* (§10): a final κ below :data:`KAPPA_FLOOR` demotes §6.9.3, compared exactly:
  κ is a fraction of counts and the floor 3/5 (:data:`KAPPA_FLOOR_EXACT`; review round 10, I4).
- *The joint false-positive rate.* On each of the seven nulls, the share of replicates in which
  §7.7's rules name a mechanism, the tests the power gate demoted left out, at the minimums the
  surviving tests lock (amendment 2026-12-04); 250 first, and at least 2,000 for a null whose exact
  one-sided 99% upper bound at 250 is not below 0.10 (amendment 2026-11-26, third entry). A
  reading's rate is the largest of its seven; the battery's, the largest of the three readings'
  (amendment 2026-12-09, first entry). On each of the seven nulls §6.9.4's own rejection rate is
  reported beside it (:func:`timing_rejections`; amendment 2026-11-22, second entry, and amendment
  2026-12-09, tenth entry, "on each of the seven"). Since the tenth entry the plain null carries
  the battery's background, so §6.9.4 runs on it too; until 2026-12-11 its rate was reported on
  the six missing-data nulls alone (delta round, PA-K1).
- *The fallback.* Adopted if that rate exceeds :data:`JOINT_FP_TARGET`. Then each surviving test of
  §6.9.1–§6.9.4 is read at :data:`FALLBACK_LEVEL`, a test below the target climbing on from the
  minimums it holds, and the rate re-estimated at that level on the tests that remain; that rate
  is locked. Still above the target, the verdict says so, and the lock-in gate refuses it until an
  amendment resolves it (amendment 2026-11-29, ninth entry).
- *The unthinned geometry.* Every rate the gate read is read again on the unthinned rosters
  (:data:`UNTHINNED_GEOMETRY`), at the same step, level and minimums, on each reading's twin
  (:data:`UNTHINNED_READINGS`), and reported beside the gate's (:func:`unthinned_report`): "The
  unthinned rosters, an upper bound since the file's end dates are mostly absent, are run on the
  same replicates, every power cell's 400 and each null's first 250, none of them running a second
  stage, and reported beside it, each null's rate with its count and its exact one-sided 99% upper
  bound" (§9.4, Geometry; amendment 2026-12-10, fifth entry). They decide nothing, and the verdict
  waits for them as it waits for any run owed. Until 2026-12-10 the lock gathered no unthinned row
  on the central reading and the period reading drew none (review round 9, K6), and until the
  fifth entry each unthinned null ran to the count the gate's two stages stopped it at.

**A record** is a replicate's row as either harness writes it: ``levels[str(level)][test]`` holds
each primary test's verdict at each level, ``minimums`` the minimums it ran at, and ``replicate``
its number. A cell's rows are read as replicates 0, 1, 2, … in order, so each ladder step and each
re-read of the nulls reads the same replicates as the step before it (:func:`checked_rows`).

**The deposit** (option A, the owner's decision of 2026-12-06). The verdict alone records each
step's summary, not what decides it: the rows, the gate geometry's composition and the coding
behind its categories, a null's first stage, §6.9.9's ``passed``. So the driver deposits
:func:`decide`'s inputs beside the verdict, in :data:`DEPOSIT_DIR`, each file named by its sha256:
the records it read and each mechanism's sizing, the unthinned rosters' with them (with every
harness file it read them from, by path and sha256) and the lock plan's own bytes (``lock.json``: the gate geometry, whose categories
are the coding, κ and §6.9.9's ``passed``). The verdict names both by sha256 (``deposit``), states
each mechanism's sizing (:func:`sizing_read`) and the one commit its replicates were drawn at
(:func:`records_commit`), and echoes the rule's constants
(:func:`rule_constants`). :func:`compose_verdict` is the one construction of the verdict from
them, by way of :func:`decide_lock`: the driver writes it, and the lock-in gate re-runs it on the
deposit through :func:`verdict_failures` and compares the result with the verdict field by
field, so a verdict its deposit does not give, or one made under other constants, is refused.

References
----------
- ``docs/pre_registration.md`` §9.4, §10, §7.7.
- ``docs/amendments.md`` 2026-11-22 (second entry), 2026-11-26 (third entry), 2026-11-29 (ninth
  entry), 2026-11-30 (second entry), 2026-12-04, 2026-12-21 (a power cell's stratum; its measured
  basis, ``docs/alternatives_diagnostics.md`` 2026-12-21).
- Review round 10 (2026-12-09): §6.9.4's own rate on the six (K2), each mechanism's sizing (K4),
  the replicates' commit (I2), κ compared exactly (I4).
- The delta round (2026-12-11, PA-K1): §6.9.4's own rate on the plain null too, the seven of the
  tenth entry; the owner's decision that the code follows the text, with no protocol edit.
- Amendment 2026-12-09, first entry (the period rule's two halves, each a reading) and its eleventh
entry (the outage
  arm's central top), decided 2026-12-09 (``docs/drafts/amendments_2026-12-09_D.md``, branch
  ``s1-amend-drafts-final``).
- The deposit: agent 15's audit of 2026-12-06 (what the verdict did not record), and the owner's
  choice of its option A the same day.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from fractions import Fraction
from pathlib import Path
from typing import Any, Final

import numpy as np
from scipy.stats import beta

from gcpsig.alternatives.attribution import (
    ALPHA,
    FALLBACK_DIVISOR,
    BatteryVerdicts,
    Coordinate,
    attribute,
)
from gcpsig.alternatives.device_family import FAMILIES
from gcpsig.alternatives.event_category import (
    CATEGORIES,
    KAPPA_MIN,
    KAPPA_MIN_EXACT,
    UNCLASSIFIABLE,
)
from gcpsig.config import RNG_SEED
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.paths.polynomial_feature import FEATURE_FORM_POLYNOMIAL, feature_form_echo
from gcpsig.registered import PROVISIONAL_MINIMUMS
from gcpsig.supervised.outcome import BaseOutcome

#: The verdict's control id, which the lock-in gate knows and K's writer reads the battery keys from.
CONTROL_ID: Final[str] = "§9.4 battery (lock-in)"
#: The period rule's two halves as readings: each is sized, powered and null-checked on its own
#: statistic, since the archive run reads the half that carries (amendment 2026-12-09, first entry;
#: until then the period reading was the sign-keeping half's alone).
PERIOD_READINGS: Final[dict[str, str]] = {"keep": "period_keep", "flip": "period_flip"}
#: Test A's three readings, each of which §9.4 measures power and the joint rate on.
READINGS: Final[tuple[str, ...]] = ("central", *PERIOD_READINGS.values())
#: §9.4's level, and the fallback's per-test level, α/4 (§7.7).
LEVEL: Final[float] = ALPHA
FALLBACK_LEVEL: Final[float] = ALPHA / FALLBACK_DIVISOR
POWER_TARGET: Final[float] = 0.80
POWER_REPLICATES: Final[int] = 400
JOINT_FP_TARGET: Final[float] = 0.10
NULL_STAGES: Final[tuple[int, int]] = (250, 2_000)
STAGE_CONFIDENCE: Final[float] = 0.99
#: Appendix A's one inter-rater κ floor (§6.9.3, §9.4), read from its declared home: a final κ
#: below it demotes §6.9.3 (§10). This was a re-typed 0.6 until 2026-12-06, beside the unread
#: :data:`gcpsig.alternatives.event_category.KAPPA_MIN`, so the two could drift apart.
KAPPA_FLOOR: Final[float] = KAPPA_MIN
#: The floor as the exact fraction §10's "κ < 0.6" is compared on, κ itself exact: the float 0.6 is
#: below 3/5, so a κ of exactly 3/5 computed in floats could read 0.5999999999999999 and demote
#: §6.9.3 (review round 10, I4).
KAPPA_FLOOR_EXACT: Final[Fraction] = KAPPA_MIN_EXACT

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


#: The gate geometry §9.4 reads (amendment 2026-11-21, second entry); the unthinned one is reported.
GATE_GEOMETRY: Final[str] = "main_thinned"
#: §9.4, Geometry (amendment 2026-12-10, fifth entry): "The unthinned rosters, an upper bound
#: since the file's end dates are mostly absent, are run on the same replicates, every power cell's
#: 400 and each null's first 250, none of them running a second stage, and reported beside it, each
#: null's rate with its count and its exact one-sided 99% upper bound." The central plan's unthinned
#: geometry, which the central harness draws beside the gate's, each null to
#: :data:`UNTHINNED_NULL_REPLICATES` only, and the period harness on a design of its own (review
#: round 9, K6).
UNTHINNED_GEOMETRY: Final[str] = "main_upper"
#: Each unthinned null's replicates: the gate's first stage, and no second (amendment 2026-12-10,
#: fifth entry). A verdict reporting an unthinned null over more is refused
#: (:func:`unthinned_null_failures`).
UNTHINNED_NULL_REPLICATES: Final[int] = NULL_STAGES[0]
#: Each reading's unthinned twin: the name its unthinned rows are filed under in :data:`Records`
#: and its sizing in :data:`Sizing`. :func:`decide` reads none of them.
UNTHINNED_READINGS: Final[dict[str, str]] = {r: f"{r}_unthinned" for r in READINGS}
#: A lock plan's kind for a real run; any other is a dry run's, on a synthetic stand-in.
REAL_KIND: Final[str] = "real"
#: The deposit's directory beside the verdict: :func:`decide`'s inputs, each file named by its
#: sha256 (:func:`deposit_path`). Not ``*.json``, so the verdict directory's reader passes it by.
DEPOSIT_DIR: Final[str] = "battery_deposit"
_SHA256 = re.compile(r"[0-9a-f]{64}")

#: Each reading's harness stream. Its seed is drawn from ``RNG_SEED`` on it (:func:`lock_seed`): the
#: driver's ``plan`` step writes both into the lock (``lock.json``'s ``seeds``, and the central
#: plan's ``seed``, which the central harness draws by), and the lock-in gate holds a verdict to
#: them (:data:`REGISTERED_ECHO`, :func:`verdict_failures`). The driver
#: (``scripts/study1_battery_lockin.py``) types its own copy, which a test pins to this one.
LOCK_STREAMS: Final[dict[str, int]] = {"central": 9_401, "period": 9_402}
#: The harness scripts that draw the battery's replicates, by repository path: the central
#: window's, the period rule's, and the period rule's driver it imports. Each replicate names the
#: commit it was drawn at, the verdict holds them to one (:func:`records_commit`), and the driver's
#: import manifest records these files' blobs, so the lock-in gate's import tie holds them to R
#: (review round 10, I2; until then the tie named only the lock-in driver and ``gcpsig``).
HARNESS_SCRIPTS: Final[tuple[str, ...]] = (
    "scripts/study1_battery_calibration.py",
    "scripts/study1_period_battery_calibration.py",
    "scripts/study1_period_rule.py",
)


def lock_seed(reading: str) -> int:
    """Return a reading's harness seed: ``SeedSequence(RNG_SEED, spawn_key=(stream,))``'s first word.

    §11: every calibration whose result the lock-in gate reads draws its randomness from
    ``RNG_SEED``, and the gate audits the seed each verdict echoes.
    """
    seq = np.random.SeedSequence(RNG_SEED, spawn_key=(LOCK_STREAMS[reading],))
    return int(seq.generate_state(1)[0])


#: The seeds a lock-in verdict echoes, one a reading: the lock-in gate's config audit holds the
#: verdict's ``config_echo`` to them (``aggregator.PREREGISTERED_DEFAULTS``; §11). A battery
#: re-planned at other seeds passed every check until 2026-12-08 (review round 4, K1): the gate
#: audited every other lock-in verdict's seed and not this one's.
#: The form both harnesses compute the §5.1 feature in at the lock (amendment 2026-12-10, sixth
#: entry): the exact polynomial form, since their trials are drawn in memory. The driver writes it
#: into the lock's central plan and period designs (``scripts/study1_battery_lockin.py``). A
#: harness whose check against iisignature fails computes it through iisignature, and this is
#: where that is set.
FEATURE_FORM: Final[str] = FEATURE_FORM_POLYNOMIAL

REGISTERED_ECHO: Final[dict[str, Any]] = {
    "seeds": {r: lock_seed(r) for r in LOCK_STREAMS},
    # The form both harnesses compute the §5.1 feature in and the map's digest, as every replicate
    # states them (amendment 2026-12-10, sixth entry; :func:`records_feature_form`): a verdict
    # whose replicates state none, or another, is refused by the gate's config audit.
    **feature_form_echo(FEATURE_FORM, tau=SUBPATH_TAU_HEADLINE),
}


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


#: The prefix of each power cell whose injection is confined to one stratum, by test: §6.9.1's
#: ``family:<F>`` injects into family F's eggs, §6.9.3's ``category:<c>`` into category c's events
#: (:func:`power_cells`; the harnesses' cell names).
STRATUM_CELLS: Final[dict[str, str]] = {"device_family": "family:", "event_category": "category:"}


def stratum_under_minimums(
    composition: Composition, test: str, cells: Sequence[str], minimums: Mapping[str, int]
) -> str | None:
    """Return the first of ``cells`` whose own stratum does not reach ``minimums``, or ``None``.

    Amendment 2026-12-21 (§9.4, "A power cell's stratum"): §6.9.1 and §6.9.3 are demoted at the
    first step at which the stratum one of their power cells injects into does not reach the
    minimums on the geometry's composition. A family reaches them with at least
    ``events_per_family`` events holding at least ``eggs_per_family_per_event`` of its eggs, as
    :func:`underpowered_by_composition` counts it; a category with at least ``events_per_category``
    events. Neither test reads a pair with a stratum under its minimums (§6.9.1, §6.9.3; a pair with
    such a stratum is ``underpowered``, never ``consistent``), and the composition counts the
    roster, so a draw can only count fewer. That cell is read at the test's false-positive rate,
    below 80%, at the step and, a minimum only being raised, at every later one. §6.9.2's cell and
    §6.9.4's arms are not confined to a stratum: ``None`` for them.

    Raises
    ------
    ValueError
        If ``test`` is not a primary test of §6.9.1 to §6.9.4, or a cell of §6.9.1 or §6.9.3 is not
        named for its stratum.
    """
    if test in ("population_density", "timing_archive"):
        return None
    if test not in STRATUM_CELLS:
        raise ValueError(f"{test!r} is not a primary test of §6.9.1 to §6.9.4")
    prefix = STRATUM_CELLS[test]
    for cell in cells:
        if not cell.startswith(prefix) or cell == prefix:
            raise ValueError(f"{test}'s power cell {cell!r} does not name a stratum as {prefix!r}")
        stratum = cell[len(prefix) :]
        if test == "device_family":
            eggs = composition.family_eggs.get(stratum, ())
            events = sum(n >= minimums["eggs_per_family_per_event"] for n in eggs)
            reaches = events >= minimums["events_per_family"]
        else:
            reaches = composition.category_events.get(stratum, 0) >= minimums["events_per_category"]
        if not reaches:
            return cell
    return None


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
    """Return a power cell's count of ``consistent`` replicates, its count and its rate.

    A replicate whose §6.9.4 the harness could not compute (``timing_unread``) reads ``unread``,
    so it counts as no detection, and ``timing_unread`` counts how many there were.
    """
    k = sum(_consistent(r, test, level) for r in rows)
    n = len(rows)
    unread = sum(bool(r.get("timing_unread")) for r in rows)
    return {"consistent": k, "n": n, "rate": k / n if n else None, "timing_unread": unread}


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
    primary test is engaged for. A replicate on which the harness could not compute §6.9.4
    (``timing_unread``: fewer than two windows a side, or two blocks) names no mechanism, so it is
    no false positive: a test that did not run is not "not supported", which §7.7's attribution
    reads as quiet (the coordinator's ruling of 2026-12-09).
    """
    if row.get("timing_unread"):
        return False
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
    has not yet reached the second stage's count; its rate is then not read. A complete null
    reports its first stage's count beside the count it stopped at (``"first_stage"``), so a null
    run on to the second stage shows why.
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
        "first_stage": head,
        # Replicates whose §6.9.4 the harness could not compute: each counted, none asserted.
        "timing_unread": sum(bool(r.get("timing_unread")) for r in rows[:n_read]),
    }


def timing_rejections(rows: Sequence[Mapping[str, Any]], level: float) -> dict[str, Any]:
    """Return §6.9.4's own rejections on a null's rows read at ``level``: its count, n, rate.

    §9.4 (amendment 2026-12-09, tenth entry): "§6.9.4's own rejection rate on each of the seven is
    reported"; it read "on the six" (amendment 2026-11-22, second entry) while the plain null
    carried no missing data. A null's false-positive rate counts the replicates in which §7.7's
    rules name a mechanism, and §6.9.4 can reject with no rule naming one; this counts every
    replicate in which §6.9.4 itself reads ``consistent``, whether or not it is demoted. Until
    2026-12-09 nothing at lock computed it (review round 10, K2), and until 2026-12-11 the plain
    null's was not reported (delta round, PA-K1).
    """
    k = sum(_consistent(r, "timing_archive", level) for r in rows)
    n = len(rows)
    return {"count": k, "n": n, "rate": k / n if n else None}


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
    it no longer runs as a primary test and its raise locks nothing. A step at which a power cell's
    stratum does not reach the minimums demotes it before power is read (amendment 2026-12-21,
    :func:`stratum_under_minimums`), and records the cell.
    """
    minimums = dict(start)
    while True:
        if underpowered_by_composition(composition, test, minimums):
            steps.append({"minimums": dict(minimums), "level": level, "underpowered": True})
            return "demoted: it would read underpowered on the geometry's composition", dict(start)
        short = stratum_under_minimums(composition, test, cells, minimums)
        if short is not None:
            steps.append(
                {"minimums": dict(minimums), "level": level, "stratum_under_minimums": short}
            )
            return (
                f"demoted: the stratum of its power cell {short} does not reach the minimums on the "
                "geometry's composition, so it could lock none (amendment 2026-12-21)",
                dict(start),
            )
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
            checked = checked_rows(rows, minimums, f"{reading} {cell}")
            read = null_rate(checked, level, demoted)
            if not read["complete"]:
                ledger.owed.append(Owed(reading, "null", (cell,), dict(minimums), read["needs"]))
                complete = False
            else:
                # Each of the seven nulls: §6.9.4's own rate, on the replicates the null's rate is
                # read at (§9.4; amendment 2026-12-09, tenth entry). The plain null's too: it
                # carries the background, so §6.9.4 runs there (delta round, PA-K1).
                read["timing_archive"] = timing_rejections(checked[: read["n"]], level)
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
    ``joint_under_fallback`` each null's rate, count, bound, stage and first stage on every
    reading, and on each of the seven nulls §6.9.4's own rejections (:func:`timing_rejections`).
    ``unthinned`` is the same rates on the unthinned rosters, reported beside them and deciding
    nothing, with each mechanism's unthinned sizing (:func:`unthinned_report`,
    :func:`unthinned_sizing`). ``kappa`` is §6.9.3's final κ as a float, ``kappa_exact`` the
    fraction §10's floor is compared on. ``sizing`` states each mechanism's sizing on each reading, its status and magnitude, and
    ``unreachable`` what §9.4 has the record state of a mechanism its search range cannot bring to
    the headline effect (:func:`sizing_read`). ``records_commit`` is the one commit every replicate
    and sizing was drawn at (:func:`records_commit`). ``rules`` echoes the rule's constants
    (:func:`rule_constants`), and ``deposit`` names :func:`decide`'s inputs by sha256
    (:func:`compose_verdict`).
    """

    fallback_adopted: bool
    joint_false_positive_rate: float
    joint_false_positive_target_met: bool
    surviving_tests: list[str]
    minimums: dict[str, int]
    outcomes: dict[str, str]
    kappa: float | None
    kappa_exact: str | None
    power: dict[str, list[dict[str, Any]]]
    joint_at_alpha: dict[str, Any]
    joint_under_fallback: dict[str, Any] | None
    unthinned: dict[str, Any]
    sizing: dict[str, dict[str, dict[str, Any]]]
    unreachable: list[str]
    records_commit: str
    config_echo: dict[str, Any]
    rules: dict[str, Any]
    deposit: dict[str, str]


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
    kappa: Fraction | None,
    start: Mapping[str, int] | None = None,
) -> Decision:
    """Return the runs §9.4's procedure still owes, or its verdict once nothing is owed.

    ``records`` hold every row read so far (:data:`Records`). ``mask_family_passed`` is §6.9.9's
    validation verdict; ``kappa`` §6.9.3's final κ, exact, ``None`` for a dry run without coding:
    §10 demotes §6.9.3 when it is below :data:`KAPPA_FLOOR_EXACT`, compared exactly (review round
    10, I4). ``start`` is the minimums the ladder starts from, the provisional ones by default.

    Raises
    ------
    TypeError
        If ``kappa`` is not a :class:`~fractions.Fraction` (or ``None``): a float κ at the floor
        can lie on either side of 3/5, so it is not compared.
    """
    if kappa is not None and not isinstance(kappa, Fraction):
        raise TypeError(
            f"κ is compared with §10's floor exactly: give it as a Fraction, not {kappa!r}"
        )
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
    if kappa is not None and kappa < KAPPA_FLOOR_EXACT and outcome["event_category"] == "survives":
        outcome["event_category"] = f"demoted: final κ {float(kappa):.3f} below {KAPPA_FLOOR} (§10)"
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
        "kappa": None if kappa is None else float(kappa),
        "kappa_exact": None if kappa is None else str(kappa),
        "power": steps,
        "joint_at_alpha": first,
        "joint_under_fallback": final if fallback else None,
    }
    return Decision((), verdict)


def unthinned_report(
    records: Records, verdict: Mapping[str, Any]
) -> tuple[tuple[Owed, ...], dict[str, Any] | None]:
    """Return the runs the unthinned report still owes, or the report once none is.

    §9.4, Geometry (amendment 2026-12-10, fifth entry): "The unthinned rosters, an upper bound
    since the file's end dates are mostly absent, are run on the same replicates, every power
    cell's 400 and each null's first 250, none of them running a second stage, and reported beside
    it, each null's rate with its count and its exact one-sided 99% upper bound." Each rate
    ``verdict`` read on a reading is read again on its twin's rows (:data:`UNTHINNED_READINGS`):
    every power step's cells at the step's minimums and level over :data:`POWER_REPLICATES`
    replicates, and each null of each joint read (at α, and under the fallback where it was
    adopted) at that read's minimums, level and demoted tests over its first
    :data:`UNTHINNED_NULL_REPLICATES` replicates, whatever count the gate's two stages stopped the
    gate's null at, with its count, its exact one-sided 99% upper bound (:func:`upper_bound`) and
    §6.9.4's own rejections on each of the seven nulls. A reading's unthinned rate is the largest
    of its seven, and the battery's the largest of the three readings', as the gate's are. A step
    the composition demoted read no cell, and has none here. Nothing here decides: the gate's
    verdict is :func:`decide`'s alone (review round 9, K6). Until the fifth entry each unthinned null
    was read over the replicates the gate read it at, to 2,000 and beyond.

    Raises
    ------
    ValueError
        As :func:`checked_rows` raises on an unthinned cell's rows.
    """
    ledger = _Ledger()
    power: dict[str, list[dict[str, Any]]] = {}
    for test, steps in verdict["power"].items():
        read: list[dict[str, Any]] = []
        for step in steps:
            if "cells" not in step:
                continue
            cells: dict[str, Any] = {}
            for name in step["cells"]:
                reading, cell = name.split("|", 1)
                rows = ledger.rows(
                    records,
                    UNTHINNED_READINGS[reading],
                    step["minimums"],
                    cell,
                    POWER_REPLICATES,
                    "power",
                )
                if rows is not None:
                    cells[name] = cell_power(rows, test, step["level"])
            read.append({"minimums": step["minimums"], "level": step["level"], "cells": cells})
        power[test] = read
    joints: dict[str, Any] = {}
    for key in ("joint_at_alpha", "joint_under_fallback"):
        joint = verdict[key]
        if joint is None:
            joints[key] = None
            continue
        level, minimums = joint["level"], joint["minimums"]
        demoted = frozenset(joint["demoted"])
        by_reading: dict[str, Any] = {}
        for reading, nulls in joint["nulls"].items():
            read_nulls: dict[str, Any] = {}
            for cell in nulls:
                # Each null's first 250, none running a second stage (amendment 2026-12-10, fifth
                # entry): not the count the gate's two stages stopped the gate's null at.
                n = UNTHINNED_NULL_REPLICATES
                twin = UNTHINNED_READINGS[reading]
                rows = records.get(twin, {}).get(minimums_key(minimums), {}).get(cell, ())
                checked = checked_rows(rows, minimums, f"{twin} {cell}")
                if len(checked) < n:
                    ledger.owed.append(Owed(twin, "null", (cell,), dict(minimums), n))
                    continue
                head = checked[:n]
                k = sum(asserted(r, level, demoted) for r in head)
                entry: dict[str, Any] = {
                    "count": k,
                    "n": n,
                    "rate": k / n,
                    # The exact one-sided 99% upper bound (amendment 2026-12-10, fifth entry).
                    "upper_bound": upper_bound(k, n),
                    "timing_unread": sum(bool(r.get("timing_unread")) for r in head),
                }
                # §6.9.4's own rate on each of the seven, the plain null's included (amendment
                # 2026-12-09, tenth entry; delta round, PA-K1).
                entry["timing_archive"] = timing_rejections(head, level)
                read_nulls[cell] = entry
            by_reading[reading] = read_nulls
        joints[key] = {
            "level": level,
            "minimums": dict(minimums),
            "demoted": sorted(demoted),
            "nulls": by_reading,
        }
    if ledger.owed:
        return tuple(ledger.owed), None
    for joint in joints.values():
        if joint is not None:
            rates = {
                r: max(v["rate"] for v in nulls.values()) for r, nulls in joint["nulls"].items()
            }
            joint["by_reading"] = rates
            joint["rate"] = max(rates.values())
    return (), {"geometry": UNTHINNED_GEOMETRY, "power": power, **joints}


def unthinned_null_failures(unthinned: Any) -> list[str]:
    """Return each unthinned null a verdict reports over more than its first 250; ``[]`` if none.

    §9.4, Geometry (amendment 2026-12-10, fifth entry): each null's first 250, "none of them running
    a second stage". The lock-in gate reads it on the verdict it is given and on the one the deposit
    recomposes to (:func:`verdict_failures`), so a report over more replicates is refused whether
    the verdict was written so or this code came to read it so.
    """
    if not isinstance(unthinned, Mapping):
        return ["it reports no unthinned rosters"]
    failures: list[str] = []
    for key in ("joint_at_alpha", "joint_under_fallback"):
        joint = unthinned.get(key)
        if joint is None:
            continue
        nulls = joint.get("nulls") if isinstance(joint, Mapping) else None
        if not isinstance(nulls, Mapping):
            failures.append(f"its unthinned {key} reports no nulls")
            continue
        for reading, cells in nulls.items():
            for cell, entry in cells.items() if isinstance(cells, Mapping) else ():
                n = entry.get("n") if isinstance(entry, Mapping) else None
                if type(n) is not int or n != UNTHINNED_NULL_REPLICATES:
                    failures.append(
                        f"its unthinned {key} reads {reading} {cell} over {n!r} replicates, not "
                        f"the first {UNTHINNED_NULL_REPLICATES} (§9.4; amendment 2026-12-10, "
                        "fifth entry)"
                    )
    return failures


def records_feature_form(records: Records) -> dict[str, Any]:
    """Return the ``feature_form`` and ``feature_digest`` every replicate of ``records`` states.

    Every row both harnesses write at the lock states the form its §5.1 features were computed in
    and the map's digest (amendment 2026-12-10, sixth entry); a row written before states neither,
    and reads as ``None``. The verdict echoes them (:func:`compose_verdict`), and the lock-in gate's
    config audit holds them to :data:`REGISTERED_ECHO`.

    Raises
    ------
    ValueError
        If the rows state more than one form or digest: one verdict is read in one form.
    """
    stated = {
        (row.get("feature_form"), row.get("feature_digest"))
        for keys in records.values()
        for cells in keys.values()
        for rows in cells.values()
        for row in rows
    }
    if len(stated) > 1:
        raise ValueError(
            f"the replicates state more than one feature form: {sorted(map(repr, stated))}"
        )
    form, digest = next(iter(stated), (None, None))
    return {"feature_form": form, "feature_digest": digest}


def unthinned_sizing(sizing: Sizing) -> dict[str, dict[str, dict[str, Any]]]:
    """Return each mechanism's sizing on each reading's unthinned twin, its status and magnitude.

    The unthinned rosters are sized on their own, as the central harness sizes each geometry of its
    plan, and the period harness its unthinned design (review round 9, K6). Keyed by the gate's
    reading, as :func:`unthinned_report` is.

    Raises
    ------
    ValueError
        If a mechanism has no sizing on a reading's twin, or its status is not text.
    """
    table: dict[str, dict[str, dict[str, Any]]] = {}
    for reading in READINGS:
        twin = UNTHINNED_READINGS[reading]
        given = sizing.get(twin, {})
        for cell in mechanism_cells():
            entry = given.get(cell)
            if not isinstance(entry, Mapping) or not isinstance(entry.get("status"), str):
                raise ValueError(f"the {twin} reading's {cell} has no sizing")
            table.setdefault(reading, {})[cell] = {
                "status": entry["status"],
                "magnitude": entry.get("magnitude"),
            }
    return table


def _merge(base: Mapping[str, int], held: Mapping[str, Mapping[str, int]]) -> dict[str, int]:
    """Return the minimums the battery locks: each test's own keys at what it holds."""
    out = dict(base)
    for test, minimums in held.items():
        for key in MINIMUM_KEYS[test]:
            out[key] = int(minimums[key])
    return out


# ---------------------------------------------------------------------------
# The deposit, the verdict's one construction, and the lock-in gate's reading of it
# ---------------------------------------------------------------------------


def _plain(value: Any) -> Any:
    """Return ``value`` as JSON reads it back: tuples as lists, keys as strings."""
    return json.loads(json.dumps(value))


def rule_constants() -> dict[str, Any]:
    """Return the constants :func:`decide` rules by, as a verdict echoes them.

    The levels, the target and its replicates, the two stages and their confidence, the first
    stage's passing count, κ's floor, the tests and their minimums, one ladder step, the minimums
    the ladder starts from, the readings, the seven nulls, the families and categories whose cells
    are read, the gate geometry and the category its composition leaves out, and the unthinned
    geometry, the readings its rows are filed under and each of its nulls' replicates. A verdict
    echoing
    others was not made by this code, and the lock-in gate refuses it (:func:`verdict_failures`).
    """
    constants: dict[str, Any] = _plain(
        {
            "level": LEVEL,
            "fallback_level": FALLBACK_LEVEL,
            "power_target": POWER_TARGET,
            "power_replicates": POWER_REPLICATES,
            "joint_fp_target": JOINT_FP_TARGET,
            "null_stages": NULL_STAGES,
            "stage_confidence": STAGE_CONFIDENCE,
            "stage_one_pass": stage_one_pass(),
            "kappa_floor": KAPPA_FLOOR,
            "kappa_floor_exact": str(KAPPA_FLOOR_EXACT),
            "sections": SECTIONS,
            "mask_section": MASK_SECTION,
            "minimum_keys": MINIMUM_KEYS,
            "ladder_step": LADDER_STEP,
            "start": dict(PROVISIONAL_MINIMUMS),
            "readings": READINGS,
            "null_cells": NULL_CELLS,
            "families": FAMILIES,
            "categories": CATEGORIES,
            "gate_geometry": GATE_GEOMETRY,
            "unthinned_geometry": UNTHINNED_GEOMETRY,
            "unthinned_readings": UNTHINNED_READINGS,
            # Each unthinned null's replicates (amendment 2026-12-10, fifth entry).
            "unthinned_null_replicates": UNTHINNED_NULL_REPLICATES,
            "unclassifiable": UNCLASSIFIABLE,
        }
    )
    return constants


def gate_composition(plan: Mapping[str, Any]) -> Composition:
    """Return the gate geometry's composition in a lock plan, for the ladder's demotion rule.

    Raises
    ------
    ValueError
        If the plan holds no :data:`GATE_GEOMETRY`.
    """
    for geometry in plan["geometries"]:
        if geometry["name"] == GATE_GEOMETRY:
            return composition_of(geometry["events"])
    raise ValueError(f"the lock plan holds no {GATE_GEOMETRY!r} geometry")


def decide_lock(records: Records, lock: Mapping[str, Any]) -> Decision:
    """Return :func:`decide` over ``records`` on a lock plan's inputs: the one call to it.

    The composition is the gate geometry's (:func:`gate_composition`), whose categories are the
    coding; κ and §6.9.9's ``passed`` are the lock's; the families and categories whose cells are
    read are the code's. The driver's ``owed`` and ``compose`` steps and the lock-in gate all reach
    :func:`decide` through here. Once :func:`decide` gives its verdict, the unthinned rosters' rows
    at every rate it read are owed (:func:`unthinned_report`), and the verdict carries their report
    as ``unthinned``.

    κ is the lock's ``kappa_exact``, the fraction the ``plan`` step wrote, held to its ``kappa``.

    Raises
    ------
    ValueError
        If the lock's ``passed`` is not a bool, its κ is not a fraction its ``kappa`` reads as, or
        :func:`decide` refuses the records.
    """
    passed = lock["mask_family"]["passed"]
    if type(passed) is not bool:
        raise ValueError(f"the lock's §6.9.9 passed is {passed!r}, not a bool")
    decision = decide(
        records,
        composition=gate_composition(lock["plan"]),
        families=FAMILIES,
        categories=CATEGORIES,
        mask_family_passed=passed,
        kappa=lock_kappa(lock),
    )
    if decision.verdict is None:
        return decision
    # The unthinned rosters, read at every rate the gate read and reported beside it (§9.4,
    # Geometry; review round 9, K6): owed once the gate's own reads are complete, deciding nothing.
    owed, unthinned = unthinned_report(records, decision.verdict)
    if owed:
        return Decision(owed, None)
    return Decision((), {**decision.verdict, "unthinned": unthinned})


def lock_kappa(lock: Mapping[str, Any]) -> Fraction | None:
    """Return a lock plan's κ exactly: its ``kappa_exact``, ``"p/q"``, or ``None`` with no coding.

    Raises
    ------
    ValueError
        If ``kappa_exact`` is neither ``None`` nor a fraction's text, or its float is not the
        lock's ``kappa``.
    """
    exact = lock["kappa_exact"]
    if exact is None:
        kappa = None
    elif isinstance(exact, str):
        kappa = Fraction(exact)
    else:
        raise ValueError(f"the lock's exact κ is {exact!r}, not a fraction's text")
    if (None if kappa is None else float(kappa)) != lock["kappa"]:
        raise ValueError(f"the lock's κ {lock['kappa']!r} is not its exact κ {exact!r}")
    return kappa


def verdict_echo(lock: Mapping[str, Any]) -> dict[str, Any]:
    """Return the verdict's ``config_echo``: the lock plan's values the verdict was decided at."""
    return {
        "synthetic_stand_in": lock["kind"] != REAL_KIND,
        "c_phi": lock["c_phi"],
        "threshold": lock["threshold"],
        "n_cal": lock["n_cal"],
        "keep_floor": lock["keep_floor"],
        "flip_floor": lock["flip_floor"],
        "seeds": lock["seeds"],
        "power_replicates": POWER_REPLICATES,
        "null_stages": list(NULL_STAGES),
        "calendar_sha256": lock["calendar_sha256"],
        "central_plan_sha256": lock["central_plan_sha256"],
        "mask_family_sha256": lock["mask_family"]["sha256"],
        "mask_family_passed": lock["mask_family"]["passed"],
    }


Sizing = Mapping[str, Mapping[str, Mapping[str, Any]]]
"""``sizing[reading][cell]``: a mechanism's sizing on a reading as its harness wrote it, its
``status`` and ``magnitude``, and the ``commit`` it was drawn at."""

#: The status a harness gives a mechanism its search range cannot bring to the headline effect.
UNREACHABLE: Final[str] = "unreachable"


def mechanism_cells() -> tuple[str, ...]:
    """Return the power cells of §6.9.1–§6.9.4 in section order: the mechanisms §9.4 sizes."""
    return tuple(c for t in SECTIONS for c in power_cells(t, FAMILIES, CATEGORIES))


#: The one mechanism whose search range's top is computed at lock-in, on the reading it is computed
#: for: §6.9.4's outage arm on the central reading (amendment 2026-12-09, eleventh entry).
OUTAGE_TOP_SIZING: Final[tuple[str, str]] = ("central", "missing_outage")


def _outage_top(entry: Mapping[str, Any], magnitude: Any) -> dict[str, Any]:
    """Return the outage arm's central top as the verdict states it, with the rungs it read.

    The top, the background's median and each rung read, with its median, the background's and
    whether it held.

    Raises
    ------
    ValueError
        If the sizing carries no top, or its magnitude lies above it: the arm was sized outside
        the range the ladder gave it.
    """
    top = entry.get("outage_top")
    if not isinstance(top, Mapping) or not isinstance(top.get("top"), float):
        raise ValueError(
            "the central reading's missing_outage sizing states no top: its range (0, top] is "
            "computed at lock-in (amendment draft [D-11])"
        )
    # A search that read no median states no magnitude (``unreadable``); any other lies in range.
    if magnitude is not None and not 0.0 < float(magnitude) <= top["top"]:
        raise ValueError(
            f"the central reading's missing_outage was sized at {magnitude!r}, outside its range "
            f"(0, {top['top']}]"
        )
    return {k: top[k] for k in ("top", "background_median", "rungs")}


def sizing_read(sizing: Sizing) -> tuple[dict[str, dict[str, dict[str, Any]]], list[str]]:
    """Return each mechanism's sizing as the verdict states it, and §9.4's unreachable statements.

    Each mechanism's sizing is read on each reading; each unreachable one gets the statement §9.4
    has the record make. The outage arm's central sizing states the top its range was computed
    to, the background's median and each rung's two medians (:data:`OUTAGE_TOP_SIZING`; amendment
    2026-12-09, eleventh entry).

    §9.4: "A mechanism that cannot bring it there within its search range (Appendix A) is recorded
    as unreachable: its power is measured at the range's upper bound, and the record states that
    the mechanism could not produce the headline effect on its own." Each mechanism's status and
    magnitude are stated on every reading, and each unreachable one is named in a statement of its
    own. Until 2026-12-09 the verdict carried no sizing, and the deposit named neither reading's
    sizing files (review round 10, K4).

    Raises
    ------
    ValueError
        If a mechanism has no sizing on a reading, or its status is not text, or the outage
        arm's central sizing states no top or lies outside it (:func:`_outage_top`).
    """
    table: dict[str, dict[str, dict[str, Any]]] = {}
    unreachable: list[str] = []
    for reading in READINGS:
        given = sizing.get(reading, {})
        for cell in mechanism_cells():
            entry = given.get(cell)
            if not isinstance(entry, Mapping) or not isinstance(entry.get("status"), str):
                raise ValueError(f"the {reading} reading's {cell} has no sizing")
            status, magnitude = entry["status"], entry.get("magnitude")
            table.setdefault(reading, {})[cell] = {"status": status, "magnitude": magnitude}
            if (reading, cell) == OUTAGE_TOP_SIZING:
                table[reading][cell]["outage_top"] = _outage_top(entry, magnitude)
            if status == UNREACHABLE:
                unreachable.append(
                    f"{reading} {cell}: unreachable within its search range, its power measured "
                    f"at {magnitude}; the mechanism could not produce the headline effect on its "
                    "own (§9.4)"
                )
    return table, unreachable


def records_commit(records: Records, sizing: Sizing) -> str:
    """Return the one commit every replicate and every sizing names: the code that drew them.

    Each central row carries the commit its harness's start check named
    (``scripts/study1_battery_calibration.py``), each period row its task record's, and each
    sizing its file's. The Lock-in clause ties a lock-in verdict to R by its imports; the battery's
    replicates are drawn by other processes, so the verdict states their commit and the lock-in
    gate holds it to the one it was composed at (:func:`verdict_failures`), whose import manifest
    names the harness scripts (review round 10, I2).

    Raises
    ------
    ValueError
        If a row or a sizing names no commit, or they name more than one.
    """
    commits: set[Any] = set()
    for keys in records.values():
        for cells in keys.values():
            for rows in cells.values():
                commits.update(row.get("commit") for row in rows)
    for mechanisms in sizing.values():
        for entry in mechanisms.values():
            commits.add(entry.get("commit"))
            # The outage arm's central top was read from shares the central harness drew.
            top = entry.get("outage_top")
            if isinstance(top, Mapping):
                commits.add(top.get("commit"))
    if len(commits) != 1 or not all(isinstance(c, str) and c for c in commits):
        raise ValueError(
            f"the replicates and sizings name commits {sorted(map(repr, commits))}, not one"
        )
    return str(commits.pop())


def compose_verdict(
    records: Records, lock: Mapping[str, Any], deposit: Mapping[str, str], sizing: Sizing
) -> BatteryLockinResult:
    """Return the verdict :func:`decide` gives on a lock plan's records, naming its deposit.

    The one construction of the verdict: the driver's ``compose`` step writes it from the deposit
    it has just written, and the lock-in gate re-runs it on the deposit it reads
    (:func:`verdict_failures`). Beside :func:`decide`'s verdict it states each mechanism's sizing
    (:func:`sizing_read`), the unthinned rosters' rates and sizing (:func:`unthinned_report`,
    :func:`unthinned_sizing`), and the commit the replicates were drawn at (:func:`records_commit`).

    Raises
    ------
    ValueError
        If any run is still owed, a mechanism has no sizing on a reading or its unthinned twin,
        the records and sizings do not name one commit, or as :func:`decide_lock` raises.
    """
    decision = decide_lock(records, lock)
    if decision.owed or decision.verdict is None:
        raise ValueError(f"{len(decision.owed)} runs are still owed")
    table, unreachable = sizing_read(sizing)
    unthinned = {**decision.verdict["unthinned"], "sizing": unthinned_sizing(sizing)}
    return BatteryLockinResult(
        **{**decision.verdict, "unthinned": unthinned},
        sizing=table,
        unreachable=unreachable,
        records_commit=records_commit(records, sizing),
        config_echo={**verdict_echo(lock), **records_feature_form(records)},
        rules=rule_constants(),
        deposit={
            "records_sha256": deposit["records_sha256"],
            "lock_sha256": deposit["lock_sha256"],
        },
    )


def deposit_bytes(records: Records, sources: Sequence[Mapping[str, str]], sizing: Sizing) -> bytes:
    """Return the records' deposit file: the rows, the sizing and the files they came from.

    The rows are those :func:`decide` reads and the unthinned rosters' that :func:`unthinned_report`
    reads, and the sizing each mechanism's on every reading and its unthinned twin
    (:func:`sizing_read`, :func:`unthinned_sizing`).

    ``sources`` names each harness file the rows and sizings were read from, by its path in the
    run directory and its sha256. Keys are sorted, so the same records always give the same bytes.
    """
    document = {"records": records, "sizing": sizing, "sources": [dict(s) for s in sources]}
    return (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def deposit_path(directory: Path, sha256: str) -> Path:
    """Return where a deposit file named by ``sha256`` sits beside a verdict in ``directory``.

    Raises
    ------
    ValueError
        If ``sha256`` is not 64 lowercase hexadecimal characters, so no name reaches another path.
    """
    if not isinstance(sha256, str) or not _SHA256.fullmatch(sha256):
        raise ValueError(f"{sha256!r} is not a sha256")
    return Path(directory) / DEPOSIT_DIR / f"{sha256}.json"


def read_deposit(
    directory: Path, deposit: Mapping[str, str]
) -> tuple[Records, dict[str, Any], Sizing]:
    """Return the records, the lock plan and the sizing a verdict's deposit names.

    Each file is held to the sha256 it is named by.

    Raises
    ------
    ValueError
        If a name is not a sha256, a file's bytes are not the ones its name says, or a file is not
        the document it should be: the records' ``{"records": ..., "sizing": ...}``, a §9.4 lock
        plan.
    FileNotFoundError
        If a file is absent.
    """
    documents: dict[str, Any] = {}
    for key in ("records_sha256", "lock_sha256"):
        path = deposit_path(directory, deposit[key])
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != deposit[key]:
            raise ValueError(f"{path.name} is not the bytes its sha256 names")
        documents[key] = json.loads(data)
    records, lock = documents["records_sha256"], documents["lock_sha256"]
    if not isinstance(records, dict) or not isinstance(records.get("records"), dict):
        raise ValueError("the records' deposit holds no records")
    if not isinstance(records.get("sizing"), dict):
        raise ValueError("the records' deposit holds no sizing")
    if not isinstance(lock, dict) or lock.get("control_id") != CONTROL_ID:
        raise ValueError("the lock's deposit is not a §9.4 lock plan")
    return records["records"], lock, records["sizing"]


def verdict_failures(
    envelope: Mapping[str, Any], directory: Path, *, mask_family_sha256: str | None
) -> list[str]:
    """Return every way ``envelope`` is not the verdict its deposit gives; ``[]`` if none.

    The lock-in gate's reading (``gcpsig.controls.runners.aggregator``), on the verdict in
    ``directory``. Its rule constants must be :func:`rule_constants`; its deposit, read from
    :data:`DEPOSIT_DIR` and held to the sha256 the verdict names (:func:`read_deposit`), is run
    through :func:`compose_verdict` again, the one construction of the verdict, and the result
    compared with the verdict field by field; and the §6.9.9 validation the battery's lock read,
    echoed as ``mask_family_sha256``, must be the one the gate reads, ``mask_family_sha256`` here
    (``None`` when the directory holds none). The deposited lock's central plan must draw at the
    registered central seed (:func:`lock_seed`), which no echo carries; the echoed seeds are the
    config audit's (:data:`REGISTERED_ECHO`). The replicates must have been drawn at the commit the
    verdict was composed at, its ``git_commit``, whose import manifest names the harness scripts,
    so the import tie holds the code that drew them to R (review round 10, I2). Nothing here
    decides: what :func:`decide` gives is the verdict.
    """
    if envelope.get("control_id") != CONTROL_ID:
        return [f"its control id is {envelope.get('control_id')!r}, not {CONTROL_ID!r}"]
    result = envelope.get("result")
    if not isinstance(result, Mapping):
        return ["it has no result"]
    failures: list[str] = []
    if _plain(result.get("rules")) != rule_constants():
        failures.append("its rule constants are not this code's: it was decided under other rules")
    echo = result.get("config_echo")
    named = echo.get("mask_family_sha256") if isinstance(echo, Mapping) else None
    if mask_family_sha256 is None:
        failures.append(
            f"its lock read §6.9.9's validation {named!r}, and the directory holds no validation"
        )
    elif named != mask_family_sha256:
        failures.append(
            f"its lock read §6.9.9's validation {named!r}, not the directory's {mask_family_sha256}"
        )
    deposit = result.get("deposit")
    if not isinstance(deposit, Mapping) or set(deposit) != {"records_sha256", "lock_sha256"}:
        return [*failures, f"it names no deposit: {deposit!r}"]
    try:
        records, lock, sizing = read_deposit(directory, deposit)
        recomposed = _plain(asdict(compose_verdict(records, lock, deposit, sizing)))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as unread:
        return [
            *failures,
            f"its deposit does not give a verdict ({type(unread).__name__}: {unread})",
        ]
    # The central harness draws by its plan's seed, which the echo does not carry: the echo's seeds
    # are the config audit's (REGISTERED_ECHO), and the plan's is held here (review round 4, K1).
    plan = lock.get("plan")
    drawn = plan.get("seed") if isinstance(plan, Mapping) else None
    central = REGISTERED_ECHO["seeds"]["central"]
    if type(drawn) is not int or drawn != central:
        failures.append(
            f"its lock's central plan draws at seed {drawn!r}, not the registered {central} (§11)"
        )
    # The sizing was drawn under the plan, which states the form its features were computed in;
    # the rows state theirs, held by the config audit (amendment 2026-12-10, sixth entry).
    form = plan.get("feature_form") if isinstance(plan, Mapping) else None
    if form != REGISTERED_ECHO["feature_form"]:
        failures.append(
            f"its lock's central plan computes the feature in {form!r}, not the registered "
            f"{REGISTERED_ECHO['feature_form']!r} (amendment 2026-12-10, sixth entry)"
        )
    # Each unthinned null over its first 250 only, on the verdict given and on the deposit's
    # (amendment 2026-12-10, fifth entry).
    failures.extend(unthinned_null_failures(result.get("unthinned")))
    failures.extend(
        f"{f} (as its deposit recomposes)"
        for f in unthinned_null_failures(recomposed.get("unthinned"))
    )
    # The replicates were drawn by the harnesses in processes of their own; the verdict is tied to
    # R by the composing process's imports, which name the harness scripts, so the replicates must
    # have been drawn at the commit it was composed at (review round 10, I2).
    drawn_at, composed_at = recomposed["records_commit"], envelope.get("git_commit")
    if drawn_at != composed_at:
        failures.append(
            f"its replicates were drawn at commit {drawn_at!r}, not at the {composed_at!r} it was "
            "composed at, which its import manifest ties to R"
        )
    if set(result) != set(recomposed):
        failures.append(f"its fields are not a verdict's: {sorted(set(result) ^ set(recomposed))}")
    for key in sorted(set(recomposed) - {"rules"}):
        if _plain(result.get(key)) != recomposed[key]:
            failures.append(f"its {key} is not what decide gives on its deposit")
    return failures
