r"""The §6.9 primary battery's evaluation on one set: §6.9.1–§6.9.4 and §7.7's rules, both readings.

One battery for §9.4's calibration and for the main set's run (the owner's decision of
2026-12-05). The calibration harnesses (``scripts/study1_battery_calibration.py``, the central
window's reading; ``scripts/study1_period_battery_calibration.py``, the period rule's) draw
synthetic windows and the archive runner reads the archive's, and each hands them to the functions
here, so the battery §9.4 certifies is the battery that runs.

- :func:`add_event` gathers one event's windows into :class:`BatteryData`: the network features,
  each family's contrast (§6.9.1, at ``eggs_per_family_per_event``), each window's per-egg mean
  squares (§6.9.2) and its archive-integrity window (§6.9.4).
- :func:`evaluate_central` runs §6.9.1 and §6.9.3 by the paired bootstrap on the matched baselines
  (and three further readings, reported), §6.9.2 by its regression, §6.9.4 by the p it is handed,
  each at both of :data:`LEVELS`, and §7.7's rules on the verdicts at α for a base Outcome 1.
- :func:`evaluate_period` does the same on the period rule's accumulated blocks
  (:class:`gcpsig.alternatives.period_battery.PeriodAccumulator`), its stratified tests on the
  sign-keeping half.

Each record carries §7.7's residual at the least-exposed unit and attributable fraction on §6.9.2's
fit (``population_residual``, :func:`gcpsig.alternatives.population_density.residual_entry`;
amendment 2026-12-06, fifth entry), and what §7.7 makes of them under the record's own attribution
(``attributable_fraction``, :func:`gcpsig.alternatives.attribution.attributable_fraction`): not
estimable unless that attribution is Outcome 9. The attribution here answers the calibration's
question, a strong confirmation at α, so the archive's record keeps the first and drops the second
with it (:func:`gcpsig.alternatives.battery_run.battery_body`).

§6.9.4's p is a function the caller supplies, because the calibration reads thousands of replicates
and decides on the shortcut that equals production's ``joint_linear_p`` (the harness's
``timing_joint_linear_p``), while the archive run calls
:func:`gcpsig.alternatives.timing_archive.run_timing_archive_test` itself. A stratum's own Test A,
the calibration follow-up's diagnostic, is supplied the same way, so nothing here reaches the
anchor (§7.8-D3).

References
----------
- ``docs/pre_registration.md`` §6.9.1–§6.9.4, §7.7, §9.4.
- ``docs/amendments.md`` 2026-11-20 (second to fourth entries), 2026-11-26 (second entry),
  2026-11-30 (second entry), 2026-12-04, 2026-12-06 (fifth entry).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Final

import numpy as np
import numpy.typing as npt

import gcpsig.alternatives.device_family as df
import gcpsig.alternatives.event_category as ec
import gcpsig.alternatives.population_density as pd_
import gcpsig.alternatives.timing_archive as ta
from gcpsig.alternatives import period_battery as pb
from gcpsig.alternatives.attribution import (
    ALPHA,
    FALLBACK_DIVISOR,
    BatteryVerdicts,
    Coordinate,
    attributable_fraction,
    attribute,
)
from gcpsig.alternatives.stratified import StratumContrast, run_stratified_test, stratum_mmd2
from gcpsig.paths.features import NoCompleteSubpathError, stack_window_features, window_feature
from gcpsig.paths.window import Window
from gcpsig.registered import PROVISIONAL_MINIMUMS
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised.outcome import BaseOutcome

F64 = npt.NDArray[np.float64]

#: The levels every primary test is read at: §9.4's α and §7.7's fallback α/4.
LEVELS: Final[tuple[float, float]] = (ALPHA, ALPHA / FALLBACK_DIVISOR)
#: The stratified tests' bootstrap readings: the text's first (the verdict), the rest reported.
READINGS: Final[tuple[tuple[str, bool], ...]] = (
    ("matched", False),
    ("matched", True),
    ("fixed", False),
    ("fixed", True),
)
#: Every view :func:`add_event` gathers by default.
ALL_VIEWS: Final[frozenset[str]] = frozenset({"network", "families", "squares", "artefacts"})
#: §6.9.1's exclusions by kind (:class:`gcpsig.alternatives.device_family.FamilyExclusions`): events
#: under the four-egg minimum, events whose family eggs leave no complete sub-path, and baseline
#: windows left out for either reason. §6.9.1 has each count reported.
EXCLUSION_KINDS: Final[tuple[str, ...]] = (
    "events_under_minimum",
    "events_without_subpath",
    "baselines_left_out",
)


def _no_exclusions() -> dict[str, dict[str, int]]:
    return {f: dict.fromkeys(EXCLUSION_KINDS, 0) for f in df.FAMILIES}


@dataclass
class BatteryData:
    """What a set's battery reads, gathered event by event (:func:`add_event`)."""

    event_ids: list[int]
    baseline_owners: list[int]
    network_events: list[F64]
    network_baselines: list[F64]
    families: dict[str, dict[str, list[Any]]]
    squares: list[tuple[str, datetime, dict[int, float]]]
    artefact_events: list[ta.ArtefactWindow]
    artefact_baselines: list[ta.ArtefactWindow]
    #: Events left out because an arm left their window no complete sub-path, as admission would.
    dropped: list[int]
    #: Baselines a missing-data null left no complete sub-path, left out as matching would.
    baselines_dropped: int = 0
    #: §6.9.1's exclusions, counted by family and kind (:data:`EXCLUSION_KINDS`) over the events
    #: gathered. Until 2026-12-08 :func:`add_event` dropped them (round 8, K4).
    family_exclusions: dict[str, dict[str, int]] = field(default_factory=_no_exclusions)


def new_battery_data() -> BatteryData:
    """Return an empty set's :class:`BatteryData`, a family slot for each of §6.9.1's families."""
    return BatteryData(
        [],
        [],
        [],
        [],
        {f: {"ids": [], "ev": [], "own": [], "bl": []} for f in df.FAMILIES},
        [],
        [],
        [],
        [],
    )


def has_subpath(window: Window, *, tau: int, depth: int) -> bool:
    """Whether a window has a complete sub-path, so §5.1 gives it a feature."""
    try:
        window_feature(window, tau=tau, depth=depth)
    except NoCompleteSubpathError:
        return False
    return True


def add_event(
    data: BatteryData,
    event_id: int,
    event: Window,
    baselines: Sequence[Window],
    family_of: Callable[[int, datetime], str],
    *,
    tau: int,
    depth: int,
    min_family_eggs: int = df.MIN_FAMILY_EGGS,
    views: frozenset[str] = ALL_VIEWS,
) -> None:
    """Gather one event's window and its baselines into ``data``, the ``views`` named.

    Each window's §6.9.2 squares carry its own start
    (:func:`gcpsig.alternatives.population_density.window_squares`), as §6.9.1's families are read
    at it (:func:`gcpsig.alternatives.device_family.restrict_to_family`). Until 2026-12-08 this
    took the event's start and tagged every baseline with it (round 8, K7), so on the archive a
    baseline from another year was sited where its egg stood at the event.
    """
    windows = [event, *baselines]
    data.event_ids.append(event_id)
    data.baseline_owners.extend([event_id] * len(baselines))
    if "network" in views:
        features = stack_window_features(windows, tau=tau, depth=depth)
        data.network_events.append(features[0])
        data.network_baselines.extend(list(features[1:]))
    if "families" in views:
        contrasts, exclusions = df.family_contrasts(
            [(event_id, event)],
            [(event_id, b) for b in baselines],
            family_of,
            tau=tau,
            depth=depth,
            min_eggs=min_family_eggs,
        )
        for family, left in exclusions.items():
            counts = data.family_exclusions[family]
            counts["events_under_minimum"] += len(left.events_under_minimum)
            counts["events_without_subpath"] += len(left.events_without_subpath)
            counts["baselines_left_out"] += left.baselines_left_out
        for c in contrasts:
            held = data.families[c.name]
            held["ids"].extend(c.event_ids)
            held["ev"].extend(list(c.events))
            held["own"].extend(c.baseline_event_ids)
            held["bl"].extend(list(c.baselines))
    if "squares" in views:
        data.squares.append(("event", *pd_.window_squares(event)))
        data.squares.extend(("baseline", *pd_.window_squares(b)) for b in baselines)
    if "artefacts" in views:
        data.artefact_events.append(ta.from_window(event))
        data.artefact_baselines.extend(ta.from_window(b) for b in baselines)


def matrix(rows: Sequence[F64], depth: int) -> F64:
    """Stack a set's feature rows, ``(rows, Σ 4ⁿ)`` at ``depth``."""
    dim = sum(4**n for n in range(1, depth + 1))
    return np.asarray(rows, dtype=np.float64).reshape(-1, dim)


def family_strata(data: BatteryData, *, depth: int) -> list[StratumContrast]:
    """Return each family's contrast from a set's gathered rows."""
    return [
        StratumContrast(
            name=f,
            event_ids=tuple(data.families[f]["ids"]),
            baseline_event_ids=tuple(data.families[f]["own"]),
            events=matrix(data.families[f]["ev"], depth),
            baselines=matrix(data.families[f]["bl"], depth),
        )
        for f in df.FAMILIES
    ]


def network_stratum(data: BatteryData, *, depth: int) -> StratumContrast:
    """Return the headline contrast as one stratum."""
    return StratumContrast(
        name="network",
        event_ids=tuple(data.event_ids),
        baseline_event_ids=tuple(data.baseline_owners),
        events=matrix(data.network_events, depth),
        baselines=matrix(data.network_baselines, depth),
    )


def category_strata(
    data: BatteryData, coding: Mapping[int, str], *, depth: int
) -> list[StratumContrast]:
    """Return each category's contrast from the set's network rows."""
    contrasts, _ = ec.category_contrasts(
        data.event_ids,
        data.baseline_owners,
        matrix(data.network_events, depth),
        matrix(data.network_baselines, depth),
        coding,
    )
    return contrasts


def artefact_free(data: BatteryData) -> bool:
    """Whether no window of a set misses a trial, flags one or loses a roster egg."""
    return all(
        bool(w.valid_mask.all())
        and not w.out_of_bound.any()
        and w.valid_mask.shape[1] == w.roster_width
        for w in (*data.artefact_events, *data.artefact_baselines)
    )


def _interval(slope: pd_.Slope | None) -> list[float] | None:
    return None if slope is None else list(slope.interval)


def coordinate(verdict: str) -> Coordinate:
    """Return a stratified or population verdict's §7.7 coordinate."""
    return {
        "consistent": Coordinate.CONSISTENT,
        "not_supported": Coordinate.NOT_SUPPORTED,
        "underpowered": Coordinate.UNDERPOWERED,
    }[verdict]


@dataclass(frozen=True)
class Target:
    """A stratum whose own Test A the record carries, and the reader that gives it."""

    test: str
    stratum: str
    read: Callable[[StratumContrast], Mapping[str, Any]] = field(compare=False)


def evaluate_central(
    data: BatteryData,
    *,
    coding: Mapping[int, str],
    site_of: Callable[[int, datetime], Any],
    log_population: Mapping[float, Mapping[Any, float]],
    c_phi: float,
    boot_seed: int,
    timing_p: Callable[[BatteryData], float],
    depth: int,
    n_boot: int,
    minimums: Mapping[str, int] | None = None,
    target: Target | None = None,
) -> dict[str, Any]:
    """Run the whole primary battery and §7.7's rules on a set's central windows; its record.

    ``timing_p`` gives §6.9.4's deciding p on ``data``'s archive windows, called only where a
    window misses a trial, flags one or loses a roster egg (otherwise every permutation ties, and p
    = 1). ``minimums`` are §9.4's, the provisional ones unless a ladder step or K raises them.
    ``levels`` records each primary test's verdict at each of :data:`LEVELS` on the registered
    reading, the matched baselines. ``population_residual`` is §7.7's residual and fraction on
    §6.9.2's fit, and ``attributable_fraction`` what §7.7 makes of them under ``attribution``.

    The rest is the sections' Reporting, on the registered reading at α unless said: each
    stratum's bootstrap interval (``device_family_mmd2_interval``, ``event_category_mmd2_interval``)
    and §6.9.1's exclusions by family (``device_family_exclusions``, :data:`EXCLUSION_KINDS`); β's
    HC3 interval at each level (``population_interval``), the slope and interval at each radius
    (``population_robustness``), and the units left out of the fit by reason
    (``population_excluded``). Until 2026-12-08 each was computed and not kept (round 8, K3, K4).
    """
    mins = dict(PROVISIONAL_MINIMUMS if minimums is None else minimums)
    record: dict[str, Any] = {
        "network_mmd2": stratum_mmd2(network_stratum(data, depth=depth), depth=depth, c_phi=c_phi),
        "events_dropped": len(data.dropped),
        "baselines_dropped": data.baselines_dropped,
    }
    for name, strata in (
        ("device_family", family_strata(data, depth=depth)),
        ("event_category", category_strata(data, coding, depth=depth)),
    ):
        if target is not None and target.test == name:
            own = next(s for s in strata if s.name == target.stratum)
            record["target"] = {"stratum": target.stratum, **target.read(own)}
        readings = {}
        for baselines, corrected in READINGS:
            result = run_stratified_test(
                strata,
                data.event_ids,
                control_id=df.CONTROL_ID if name == "device_family" else ec.CONTROL_ID,
                depth=depth,
                c_phi=c_phi,
                seed=boot_seed,
                n_boot=n_boot,
                baselines=baselines,  # type: ignore[arg-type]
                tie_corrected=corrected,
                min_events=mins[
                    "events_per_family" if name == "device_family" else "events_per_category"
                ],
            )
            readings[f"{baselines}{'_corrected' if corrected else ''}"] = result.verdict
            if (baselines, corrected) == READINGS[0]:
                record[f"{name}_mmd2"] = dict(result.mmd2)
                # Each stratum's bootstrap interval, the figure §6.9.1's and §6.9.3's Reporting
                # name (round 8, K4: computed and not kept until 2026-12-08).
                record[f"{name}_mmd2_interval"] = {
                    s: None if ci is None else list(ci) for s, ci in result.mmd2_interval.items()
                }
                record[f"{name}_events"] = dict(result.contributing_events)
                record[f"{name}_pairs"] = [
                    [
                        q.first,
                        q.second,
                        q.delta,
                        None if q.interval is None else list(q.interval),
                        q.status,
                    ]
                    for q in result.pairs
                ]
        record[name] = readings
    record["device_family_exclusions"] = {f: dict(c) for f, c in data.family_exclusions.items()}
    effects, unsited = pd_.site_effects_from_squares(data.squares, site_of)
    population = pd_.run_population_density_test(
        effects,
        log_population,
        min_events=mins["events_per_egg"],
        min_eggs=mins["contributing_eggs"],
    )
    record["population_density"] = population.verdict
    record["population_slope"] = None if population.slope is None else population.slope.beta
    record["population_units"] = len(population.contributing_eggs)
    record["population_unsited"] = sum(unsited.values())
    record["population_residual"] = pd_.residual_entry(population)
    # §6.9.2's Reporting: β's HC3 interval at each level its verdict is read at (the fallback's
    # below), the slope at each radius, and the units left out of the fit (round 8, K3).
    record["population_interval"] = {str(LEVELS[0]): _interval(population.slope)}
    record["population_robustness"] = {
        radius: None if fit is None else {"beta": fit.beta, "interval": list(fit.interval)}
        for radius, fit in population.robustness.items()
    }
    record["population_excluded"] = {
        why: [list(unit) if isinstance(unit, tuple) else unit for unit in units]
        for why, units in population.excluded_eggs.items()
    }
    if artefact_free(data):
        # Every window delivers every trial of its roster and flags none: each window's three
        # metrics are zero, every permutation ties, and p = 1.
        record["timing_archive"], record["timing_p"] = "not_supported", 1.0
    else:
        p = timing_p(data)
        record["timing_archive"] = "consistent" if p < ta.DEFAULT_ALPHA else "not_supported"
        record["timing_p"] = p
    record["minimums"] = mins
    record["levels"] = {
        str(LEVELS[0]): {
            "device_family": record["device_family"]["matched"],
            "population_density": record["population_density"],
            "event_category": record["event_category"]["matched"],
            "timing_archive": record["timing_archive"],
        }
    }
    fallback = LEVELS[1]
    at_fallback = {}
    for name, strata in (
        ("device_family", family_strata(data, depth=depth)),
        ("event_category", category_strata(data, coding, depth=depth)),
    ):
        at_fallback[name] = run_stratified_test(
            strata,
            data.event_ids,
            control_id=df.CONTROL_ID if name == "device_family" else ec.CONTROL_ID,
            depth=depth,
            c_phi=c_phi,
            seed=boot_seed,
            n_boot=n_boot,
            baselines=READINGS[0][0],  # type: ignore[arg-type]
            tie_corrected=READINGS[0][1],
            min_events=mins[
                "events_per_family" if name == "device_family" else "events_per_category"
            ],
            alpha=fallback,
        ).verdict
    population_fallback = pd_.run_population_density_test(
        effects,
        log_population,
        min_events=mins["events_per_egg"],
        min_eggs=mins["contributing_eggs"],
        alpha=fallback,
    )
    at_fallback["population_density"] = population_fallback.verdict
    record["population_interval"][str(fallback)] = _interval(population_fallback.slope)
    at_fallback["timing_archive"] = (
        "consistent" if float(record["timing_p"]) < fallback else "not_supported"
    )
    record["levels"][str(fallback)] = at_fallback
    verdicts = BatteryVerdicts(
        coordinate(record["device_family"]["matched"]),
        coordinate(record["population_density"]),
        coordinate(record["event_category"]["matched"]),
        coordinate(record["timing_archive"]),
    )
    attribution = attribute(BaseOutcome.STRONG_CONFIRMATION, verdicts)
    record["attribution"] = {
        "rule": attribution.rule,
        "outcome": attribution.outcome,
        "mechanism": attribution.mechanism,
    }
    record["attributable_fraction"] = attributable_fraction(
        attribution, record["population_residual"]
    )
    return record


def evaluate_period(
    acc: pb.PeriodAccumulator,
    *,
    coding: Mapping[int, str],
    log_population: Mapping[float, Mapping[Any, float]],
    c_phi: float,
    boot_seed: int,
    timing_seed: int,
    half: pr.Half,
    depth: int,
    n_boot: int,
    b_timing: int,
    minimums: Mapping[str, int] | None = None,
) -> dict[str, Any]:
    """Run the period battery and §7.7's rules on one set's accumulated blocks; its record.

    The stratified tests read ``half``, the sign-keeping half the sign-free injections carry.
    ``levels`` records each primary test's verdict at each of :data:`LEVELS` (amendment 2026-11-30,
    second entry). ``population_slope``, ``population_residual`` and ``attributable_fraction`` are
    :func:`evaluate_central`'s: the slope is §6.9.2's β̂ at α, ``None`` where the fit has no
    interval, from the one fit the residual reads, so the record's §6.9.2 entry states its
    statistic on either reading (:func:`gcpsig.alternatives.battery_run.primary_entries`). Until
    2026-12-07 this form stated no slope, and the composer's check that the residual's β̂ is the
    entry's slope had nothing to compare on a period-carried record.
    """
    mins = dict(PROVISIONAL_MINIMUMS if minimums is None else minimums)
    network = acc.network(c_phi)
    n = len(acc.event_ids)
    keep = pb.period_stratum_statistic(
        pb.PeriodStratum("network", tuple(range(n)), network), half, depth=depth
    )
    families, _ = acc.family_strata(c_phi)
    categories = pb.category_period_strata(acc.event_ids, network, coding, ec.CATEGORIES)
    effects, unsited = acc.site_effects()

    def stratified(strata: Any, control: str, minimum: str, alpha: float) -> Any:
        return pb.run_period_stratified_test(
            strata,
            n,
            control_id=control,
            half=half,
            c_phi=c_phi,
            seed=boot_seed,
            n_boot=n_boot,
            min_events=mins[minimum],
            alpha=alpha,
        )

    def population_at(alpha: float) -> Any:
        return pd_.run_population_density_test(
            effects,
            log_population,
            min_events=mins["events_per_egg"],
            min_eggs=mins["contributing_eggs"],
            alpha=alpha,
        )

    alpha, fallback = LEVELS
    device = stratified(families, "§6.9.1", "events_per_family", alpha)
    category = stratified(categories, "§6.9.3", "events_per_category", alpha)
    population = population_at(alpha)
    vectors = acc.timing_vectors()
    if len(vectors) < 2:
        # Fewer than two blocks hold nothing to permute, and the test refuses them
        # (period_battery.run_period_timing_test): §6.9.4 cannot reject, and reads not supported
        # at p = 1, as evaluate_central's §6.9.4 does on a set with no artefact. Reached when an
        # admission takes nearly every position out, as §9.4's calibration can (amendment draft
        # [D-4], 2026-12-09); until then such a set raised. Where the test ran, nothing changes.
        timing_rejected, timing_p = False, 1.0
    else:
        timing = pb.run_period_timing_test(vectors, n_permutations=b_timing, seed=timing_seed)
        timing_rejected, timing_p = timing.rejected, timing.joint_p
    timing_verdict = "consistent" if timing_rejected else "not_supported"
    verdicts = BatteryVerdicts(
        coordinate(device.verdict),
        coordinate(population.verdict),
        coordinate(category.verdict),
        Coordinate.CONSISTENT if timing_rejected else Coordinate.NOT_SUPPORTED,
    )
    attribution = attribute(BaseOutcome.STRONG_CONFIRMATION, verdicts)
    residual = pd_.residual_entry(population)
    levels = {
        str(alpha): {
            "device_family": device.verdict,
            "population_density": population.verdict,
            "event_category": category.verdict,
            "timing_archive": timing_verdict,
        },
        str(fallback): {
            "device_family": stratified(families, "§6.9.1", "events_per_family", fallback).verdict,
            "population_density": population_at(fallback).verdict,
            "event_category": stratified(
                categories, "§6.9.3", "events_per_category", fallback
            ).verdict,
            "timing_archive": "consistent" if timing_p < fallback else "not_supported",
        },
    }
    return {
        "minimums": mins,
        "levels": levels,
        "blocks": n,
        "events_left": len(acc.left),
        "network_keep": keep,
        "device_family": device.verdict,
        "device_family_events": dict(device.contributing_events),
        "event_category": category.verdict,
        "population_density": population.verdict,
        "population_slope": None if population.slope is None else population.slope.beta,
        "population_units": len(population.contributing_eggs),
        "population_unsited": sum(unsited.values()),
        "population_residual": residual,
        "timing_archive": timing_verdict,
        "timing_p": timing_p,
        "attribution": {
            "rule": attribution.rule,
            "outcome": attribution.outcome,
            "mechanism": attribution.mechanism,
        },
        "attributable_fraction": attributable_fraction(attribution, residual),
    }


__all__ = [
    "ALL_VIEWS",
    "LEVELS",
    "READINGS",
    "BatteryData",
    "Target",
    "add_event",
    "artefact_free",
    "category_strata",
    "coordinate",
    "evaluate_central",
    "evaluate_period",
    "family_strata",
    "has_subpath",
    "matrix",
    "network_stratum",
    "new_battery_data",
]
