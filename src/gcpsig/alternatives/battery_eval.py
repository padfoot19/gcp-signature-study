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
  half it is handed.
- :func:`depth_facets` reads §6.9.1's and §6.9.3's strata at L = 4 and L = 6 on the central
  windows, beside the verdict's L = 5, and decides nothing (amendment 2026-12-08, twenty-eighth
  entry). The archive run reports them where the central rule carries
  (:func:`gcpsig.alternatives.battery_run.run_primary`); §9.4's calibration reads the verdict alone
  and computes none.

Both keep what §6.9.1–§6.9.4's Reporting clauses name, in one form
(:func:`stratified_reporting`, :func:`population_reporting`; §6.9.4's report is the archive
run's on the central reading, :func:`gcpsig.alternatives.battery_run.timing_report`, and
:func:`period_timing_reporting` on the period reading). Until 2026-12-08 the central record
dropped part of it (round 8, K2–K4), and until 2026-12-09 the period record dropped all but the
verdicts (round 9, K2).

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
  2026-11-30 (second entry), 2026-12-04, 2026-12-06 (fifth entry), 2026-12-08 (twenty-third
  entry: a stratum whose bootstrap cannot be read; twenty-eighth entry: the depth facets).
- The owner's decisions of 2026-12-09, items 17 (a) and 18 (a): the period reading's depth and
  its §6.9.4 RBF companion.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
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
from gcpsig.alternatives.stratified import (
    StratifiedResult,
    StratumContrast,
    run_stratified_test,
    stratum_mmd2,
)
from gcpsig.paths.features import N_CHANNELS, NoCompleteSubpathError
from gcpsig.paths.polynomial_feature import (
    FEATURE_FORM_IISIGNATURE,
    stack_features,
    window_feature_in,
)
from gcpsig.paths.signature import HEADLINE_DEPTH, LOCKED_DEPTHS, truncated_signature_dim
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
#: §6.9.1's exclusions on the period rule's windows, by kind
#: (:class:`gcpsig.alternatives.period_battery.PeriodFamilyExclusions`). An exclusion §6.9.1 states
#: for a window applies to a tile, and a tile it excludes takes its position out of the family's
#: block (§6.9, amendment 2026-11-26, second entry): the positions where some schedule's tile has
#: fewer than the minimum of the family's eggs, those where some schedule's tile has them and no
#: complete sub-path, and the events left with no position, §6.9.1's excluded events. A position
#: is counted once, under its first failing schedule's reason.
PERIOD_EXCLUSION_KINDS: Final[tuple[str, ...]] = (
    "positions_under_minimum",
    "positions_without_subpath",
    "events_left",
)
#: Why a period-carried record holds §6.9.1's and §6.9.3's MMD² at one depth, where their Reporting
#: clauses facet them by depth L ∈ {4, 5, 6}: §5.3 reads the period rule at the headline's depth
#: only, and the owner decided on 2026-12-09 that the battery's facets are built on the central
#: rule only (item 17 (a)).
PERIOD_DEPTH_FACETS: Final[str] = (
    "not computed: where the period rule carries, §6.9.1 and §6.9.3 are read at L = 5 alone, the "
    "period rule's one depth (§5.3: 'The period rule is read at the headline's depth, kernel, τ_s "
    "and c only'; the owner's decision of 2026-12-09, item 17 (a))"
)


#: The depths §6.9.1's and §6.9.3's Reporting facet each stratum's MMD² at beside L = 5, the
#: verdict's: §6.1's robustness depths (amendment 2026-12-08, twenty-eighth entry).
FACET_DEPTHS: Final[tuple[int, ...]] = tuple(sorted(LOCKED_DEPTHS - {HEADLINE_DEPTH}))
#: The depth the facets' features are computed at, the shallower facet read as its leading levels,
#: as Phase 3 reads its depths (:data:`gcpsig.supervised.phase3.features.COMPUTED_DEPTH`;
#: ``docs/optimization_ledger.md`` row 20).
FACET_COMPUTED_DEPTH: Final[int] = max(LOCKED_DEPTHS)
#: The views :func:`add_event` gathers for the facets: the features the strata are built from.
FACET_VIEWS: Final[frozenset[str]] = frozenset({"network", "families"})
#: What a central record's depth facets are, and that they decide nothing.
CENTRAL_DEPTH_FACETS: Final[str] = (
    "reported, deciding nothing: §6.9.1's and §6.9.3's verdicts are read at L = 5, §6.1's headline "
    "depth; the facets at L = 4 and L = 6 are each stratum's MMD² with its 95% bootstrap interval, "
    "on the verdict's reading of the paired bootstrap (matched baselines, uncorrected) and its "
    "resamples (amendment 2026-12-08, twenty-eighth entry)"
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


def has_subpath(
    window: Window, *, tau: int, depth: int, feature_form: str = FEATURE_FORM_IISIGNATURE
) -> bool:
    """Whether a window has a complete sub-path, so §5.1 gives it a feature.

    The answer is the same in either ``feature_form``, which both keep the same complete sub-paths;
    the form only sets what the feature the check computes costs (amendment 2026-12-10, sixth
    entry).
    """
    try:
        window_feature_in(window, tau=tau, depth=depth, form=feature_form)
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
    feature_form: str = FEATURE_FORM_IISIGNATURE,
) -> None:
    """Gather one event's window and its baselines into ``data``, the ``views`` named.

    The network's and the families' §5.1 features are computed in ``feature_form``
    (:mod:`gcpsig.paths.polynomial_feature`; amendment 2026-12-10, sixth entry), routed per caller:
    the archive's run (:mod:`gcpsig.alternatives.battery_run`) keeps the default, iisignature, and
    §9.4's in-memory calibration passes the polynomial form.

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
        features = stack_features(windows, tau=tau, depth=depth, form=feature_form)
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
            feature_form=feature_form,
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


def stratum_reporting(name: str, result: StratifiedResult) -> dict[str, Any]:
    """Return each stratum's MMD² and bootstrap interval, and those read as under the minimum.

    The figure §6.9.1's Reporting names and §6.9.3's "Per-category MMD² with bootstrap CIs", at the
    depth ``result`` was read at; and each stratum at the minimum whose bootstrap cannot be read,
    with the resamples that left it an arm of fewer than two rows (``{name}_unreadable``; amendment
    2026-12-08, twenty-third entry), which is why its interval is withheld. The part of
    :func:`stratified_reporting` the depth facets carry (:func:`depth_facets`).
    """
    return {
        f"{name}_mmd2": dict(result.mmd2),
        f"{name}_mmd2_interval": {
            s: None if ci is None else list(ci) for s, ci in result.mmd2_interval.items()
        },
        f"{name}_unreadable": dict(result.unreadable),
    }


def stratified_reporting(name: str, result: StratifiedResult) -> dict[str, Any]:
    """Return what §6.9.1's or §6.9.3's Reporting names, from its registered reading at α.

    ``name`` is the test's record name (``device_family`` or ``event_category``). Each stratum's
    MMD² with its bootstrap interval, the figure §6.9.1's Reporting names and §6.9.3's "Per-category
    MMD² with bootstrap CIs", and the strata read as under the minimum because their bootstrap
    cannot be read (:func:`stratum_reporting`); each stratum's contributing events; and each pair's
    difference Δ with its 95% interval and its status, as ``[first, second, Δ, interval, status]``,
    so a rejection's pair and direction are read off the record (§6.9.1 and §6.9.3 have the
    direction reported). One form on either carrying reading (:func:`evaluate_central`,
    :func:`evaluate_period`).
    """
    return {
        **stratum_reporting(name, result),
        f"{name}_events": dict(result.contributing_events),
        f"{name}_pairs": [
            [q.first, q.second, q.delta, None if q.interval is None else list(q.interval), q.status]
            for q in result.pairs
        ],
    }


def population_reporting(
    at_alpha: pd_.PopulationDensityResult, at_fallback: pd_.PopulationDensityResult
) -> dict[str, Any]:
    """Return what §6.9.2's Reporting names beside its slope, from its fits at α and α/4.

    β's HC3 interval at each level its verdict is read at (``population_interval``, by
    :data:`LEVELS`), the slope and interval at each robustness radius (``population_robustness``),
    the units left out of the fit by reason (``population_excluded``), and what draws "a scatter
    of Δ_egg against log-population with fitted line" (``population_scatter``): each contributing
    unit, its log₁₀ population at the verdict's radius and its Δ, and the fit's slope and
    intercept, ``None`` where no slope was fitted (review round 9's fixer, 2026-12-10; the figure
    itself is not drawn). One form on either carrying reading.
    """
    return {
        "population_interval": {
            str(LEVELS[0]): _interval(at_alpha.slope),
            str(LEVELS[1]): _interval(at_fallback.slope),
        },
        "population_robustness": {
            radius: None if fit is None else {"beta": fit.beta, "interval": list(fit.interval)}
            for radius, fit in at_alpha.robustness.items()
        },
        "population_excluded": {
            why: [list(unit) if isinstance(unit, tuple) else unit for unit in units]
            for why, units in at_alpha.excluded_eggs.items()
        },
        "population_scatter": {
            "units": [
                list(unit) if isinstance(unit, tuple) else unit
                for unit in at_alpha.contributing_eggs
            ],
            "log_population": list(at_alpha.regressor),
            "delta": list(at_alpha.delta),
            "fitted_line": None
            if at_alpha.slope is None
            else {"beta": at_alpha.slope.beta, "intercept": at_alpha.slope.intercept},
        },
    }


def period_timing_reporting(timing: pb.PeriodTimingResult) -> dict[str, Any]:
    """Return what §6.9.4's Reporting names of its test on the period rule's windows.

    The central route's report (:func:`gcpsig.alternatives.battery_run.timing_report`) in its form:
    the joint statistic and its p, the effect size, under the linear kernel; each metric's p and
    statistic, with the event schedules' and the shadow schedules' tile-weighted means
    (``baseline_mean``); and B. The RBF fields are ``None``: on the block null the joint statistic
    is linear only (the owner's decision of 2026-12-09, item 18 (a)), which the archive run states
    beside them with the out-of-bound rate ratio
    (:func:`gcpsig.alternatives.battery_run.period_timing_report`). The test always runs on this
    reading: a coordinate with no spread passes the standardisation unscaled, so a set of
    artefact-free tiles reads a statistic of zero and p = 1. ``silent_share`` is the share of eggs
    silent through a window on the event and shadow schedules' kept tiles, with both counts
    (amendment 2026-12-09, tenth entry), ``None`` where the tiles were read without their rosters;
    it decides nothing.
    """
    return {
        "run": True,
        "reason": None,
        "B": timing.n_permutations,
        "joint": {
            "linear_p": timing.joint_p,
            "linear_statistic": timing.joint_statistic,
            "rbf_p": None,
            "rbf_statistic": None,
        },
        "per_metric": {
            name: {
                "p": timing.per_metric_p[i],
                "statistic": timing.per_metric_statistic[i],
                "event_mean": timing.event_metric_means[i],
                "baseline_mean": timing.shadow_metric_means[i],
            }
            for i, name in enumerate(ta.METRIC_NAMES)
        },
        "silent_share": None if timing.silent_counts is None else timing.silent_counts.report(),
    }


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
                # Each stratum's MMD², interval and events, and each pair's Δ: what §6.9.1's and
                # §6.9.3's Reporting name (round 8, K4: the intervals were dropped until
                # 2026-12-08).
                record.update(stratified_reporting(name, result))
        record[name] = readings
    record["device_family_exclusions"] = {f: dict(c) for f, c in data.family_exclusions.items()}
    effects, unsited = pd_.site_effects_from_squares(data.squares, site_of)
    population = pd_.run_population_density_test(
        effects,
        log_population,
        min_events=mins["events_per_egg"],
        min_eggs=mins["contributing_eggs"],
    )
    population_fallback = pd_.run_population_density_test(
        effects,
        log_population,
        min_events=mins["events_per_egg"],
        min_eggs=mins["contributing_eggs"],
        alpha=LEVELS[1],
    )
    record["population_density"] = population.verdict
    record["population_slope"] = None if population.slope is None else population.slope.beta
    record["population_units"] = len(population.contributing_eggs)
    record["population_unsited"] = sum(unsited.values())
    record["population_residual"] = pd_.residual_entry(population)
    # §6.9.2's Reporting: β's HC3 interval at each level its verdict is read at, the slope at
    # each radius, and the units left out of the fit (round 8, K3).
    record.update(population_reporting(population, population_fallback))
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
    at_fallback["population_density"] = population_fallback.verdict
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

    The stratified tests read ``half``: the carrying half on the archive; in §9.4's calibration,
    each half in turn, each sized to its own floor (amendment 2026-12-09, first entry;
    until then the sign-keeping half alone).
    ``levels`` records each primary test's verdict at each of :data:`LEVELS` (amendment 2026-11-30,
    second entry). ``population_slope``, ``population_residual`` and ``attributable_fraction`` are
    :func:`evaluate_central`'s: the slope is §6.9.2's β̂ at α, ``None`` where the fit has no
    interval, from the one fit the residual reads, so the record's §6.9.2 entry states its
    statistic on either reading (:func:`gcpsig.alternatives.battery_run.primary_entries`). Until
    2026-12-07 this form stated no slope, and the composer's check that the residual's β̂ is the
    entry's slope had nothing to compare on a period-carried record.

    The rest is §6.9.1–§6.9.4's Reporting, as :func:`evaluate_central` keeps it, on the period
    rule's windows (§6.9, amendment 2026-11-26, second entry): each stratum's MMD², interval and
    events and each pair's Δ with its interval (:func:`stratified_reporting`), for §6.9.1 and
    §6.9.3 alike; §6.9.1's exclusions by family (``device_family_exclusions``,
    :data:`PERIOD_EXCLUSION_KINDS`); β's interval at each level, the slope at each radius and the
    units left out (:func:`population_reporting`); and §6.9.4's joint and per-metric results
    (``timing_report``, :func:`period_timing_reporting`), which the archive run completes with the
    out-of-bound rate ratio (:func:`gcpsig.alternatives.battery_run.period_timing_report`). Where a
    clause does not apply to this reading, the record says why: the depth facets
    (``depth_facets``, :data:`PERIOD_DEPTH_FACETS`). Until 2026-12-09 each was computed and not
    kept, or not computed, and §6.9.1's and §6.9.3's entries stated no statistic (round 9, K2).
    """
    mins = dict(PROVISIONAL_MINIMUMS if minimums is None else minimums)
    network = acc.network(c_phi)
    n = len(acc.event_ids)
    keep = pb.period_stratum_statistic(
        pb.PeriodStratum("network", tuple(range(n)), network), half, depth=depth
    )
    families, exclusions = acc.family_strata(c_phi)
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
    population_fallback = population_at(fallback)
    timing = pb.run_period_timing_test(
        acc.timing_vectors(),
        n_permutations=b_timing,
        seed=timing_seed,
        silent_counts=acc.silent_counts(),
    )
    timing_verdict = "consistent" if timing.rejected else "not_supported"
    verdicts = BatteryVerdicts(
        coordinate(device.verdict),
        coordinate(population.verdict),
        coordinate(category.verdict),
        Coordinate.CONSISTENT if timing.rejected else Coordinate.NOT_SUPPORTED,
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
            "population_density": population_fallback.verdict,
            "event_category": stratified(
                categories, "§6.9.3", "events_per_category", fallback
            ).verdict,
            "timing_archive": "consistent" if timing.joint_p < fallback else "not_supported",
        },
    }
    return {
        "minimums": mins,
        "levels": levels,
        "blocks": n,
        "events_left": len(acc.left),
        "network_keep": keep,
        "device_family": device.verdict,
        **stratified_reporting("device_family", device),
        "device_family_exclusions": {
            family: {
                "positions_under_minimum": left.positions_under_minimum,
                "positions_without_subpath": left.positions_without_subpath,
                "events_left": len(left.events_left),
            }
            for family, left in exclusions.items()
        },
        "event_category": category.verdict,
        **stratified_reporting("event_category", category),
        "depth_facets": PERIOD_DEPTH_FACETS,
        "population_density": population.verdict,
        "population_slope": None if population.slope is None else population.slope.beta,
        "population_units": len(population.contributing_eggs),
        "population_unsited": sum(unsited.values()),
        "population_residual": residual,
        **population_reporting(population, population_fallback),
        "timing_archive": timing_verdict,
        "timing_p": timing.joint_p,
        "timing_report": period_timing_reporting(timing),
        "attribution": {
            "rule": attribution.rule,
            "outcome": attribution.outcome,
            "mechanism": attribution.mechanism,
        },
        "attributable_fraction": attributable_fraction(attribution, residual),
    }


def at_depth(stratum: StratumContrast, depth: int) -> StratumContrast:
    """Return a stratum with its rows truncated at ``depth``: their leading levels.

    A truncated signature's coordinates run level by level, so its first
    ``truncated_signature_dim(4, depth)`` are the signature truncated at ``depth``
    (:meth:`gcpsig.supervised.phase3.features.ContrastFeatures.at_depth` reads Phase 3's depths so).

    Raises
    ------
    ValueError
        If ``depth`` is not one of §6.1's locked depths, or the rows hold fewer coordinates.
    """
    if depth not in LOCKED_DEPTHS:
        raise ValueError(f"depth must be one of {sorted(LOCKED_DEPTHS)}; got {depth}")
    dim = truncated_signature_dim(N_CHANNELS, depth)
    if min(stratum.events.shape[1], stratum.baselines.shape[1]) < dim:
        raise ValueError(f"{stratum.name}'s rows hold fewer than depth {depth}'s {dim} coordinates")
    return replace(stratum, events=stratum.events[:, :dim], baselines=stratum.baselines[:, :dim])


def depth_facets(
    data: BatteryData,
    *,
    coding: Mapping[int, str],
    c_phi: float,
    boot_seed: int,
    n_boot: int,
    minimums: Mapping[str, int] | None = None,
) -> dict[str, Any]:
    """Return §6.9.1's and §6.9.3's depth facets on a set's central windows: they decide nothing.

    §6.9.1's Reporting has "a figure of per-family MMD² with bootstrap CIs, faceted by depth L ∈
    {4, 5, 6}", and §6.9.3's the per-category MMD² so faceted. The verdict is read at L = 5
    (:func:`evaluate_central`), and the facets at L = 4 and L = 6 (:data:`FACET_DEPTHS`) are
    reported on the central rule and decide nothing (amendment 2026-12-08, twenty-eighth entry):
    each depth's entry is each stratum's MMD² with its interval, and the strata whose bootstrap
    cannot be read (:func:`stratum_reporting`), and carries no verdict, no pair and no status.

    ``data`` is the central windows' network and family features at
    :data:`FACET_COMPUTED_DEPTH` (:func:`add_event` with :data:`FACET_VIEWS`), the same windows
    and rows as the verdict's data at L = 5; L = 4 is read as their leading levels
    (:func:`at_depth`). Each facet reads the verdict's reading of the paired bootstrap
    (:data:`READINGS`' first: matched baselines, uncorrected) at α, at the verdict's seed and
    minimums, so the three depths' intervals come from the same resamples. ``reads`` states what
    the facets are (:data:`CENTRAL_DEPTH_FACETS`).

    Raises
    ------
    ValueError
        If a feature row of ``data`` is not at :data:`FACET_COMPUTED_DEPTH`, or as
        :func:`gcpsig.alternatives.stratified.run_stratified_test`.
    """
    width = truncated_signature_dim(N_CHANNELS, FACET_COMPUTED_DEPTH)
    rows = [
        *data.network_events,
        *data.network_baselines,
        *(row for held in data.families.values() for row in (*held["ev"], *held["bl"])),
    ]
    if any(np.shape(row) != (width,) for row in rows):
        raise ValueError(
            f"the depth facets read features at L = {FACET_COMPUTED_DEPTH} ({width} coordinates), "
            "and a row of the data given is not one"
        )
    mins = dict(PROVISIONAL_MINIMUMS if minimums is None else minimums)
    tests = (
        ("device_family", df.CONTROL_ID, "events_per_family"),
        ("event_category", ec.CONTROL_ID, "events_per_category"),
    )
    strata = {
        "device_family": family_strata(data, depth=FACET_COMPUTED_DEPTH),
        "event_category": category_strata(data, coding, depth=FACET_COMPUTED_DEPTH),
    }
    depths: dict[str, dict[str, Any]] = {}
    for depth in FACET_DEPTHS:
        facet: dict[str, Any] = {}
        for name, control, minimum in tests:
            result = run_stratified_test(
                [at_depth(s, depth) for s in strata[name]],
                data.event_ids,
                control_id=control,
                depth=depth,
                c_phi=c_phi,
                seed=boot_seed,
                n_boot=n_boot,
                baselines=READINGS[0][0],  # type: ignore[arg-type]
                tie_corrected=READINGS[0][1],
                min_events=mins[minimum],
            )
            facet.update(stratum_reporting(name, result))
        depths[str(depth)] = facet
    return {"reads": CENTRAL_DEPTH_FACETS, "depths": depths}


__all__ = [
    "ALL_VIEWS",
    "CENTRAL_DEPTH_FACETS",
    "FACET_COMPUTED_DEPTH",
    "FACET_DEPTHS",
    "FACET_VIEWS",
    "LEVELS",
    "PERIOD_DEPTH_FACETS",
    "PERIOD_EXCLUSION_KINDS",
    "READINGS",
    "BatteryData",
    "Target",
    "add_event",
    "artefact_free",
    "at_depth",
    "category_strata",
    "coordinate",
    "depth_facets",
    "evaluate_central",
    "evaluate_period",
    "family_strata",
    "has_subpath",
    "matrix",
    "network_stratum",
    "new_battery_data",
    "period_timing_reporting",
    "population_reporting",
    "stratified_reporting",
    "stratum_reporting",
]
