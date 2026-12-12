r"""§6.9's battery on the main set after lock: the primary tests on their carrying readings.

What this is
------------
The archive half of the one battery (the owner's decision of 2026-12-05): the cleaned archive's
windows handed to :mod:`gcpsig.alternatives.battery_eval`, the same evaluation §9.4's lock-in run
calibrated, at the minimums K locked. The driver, ``scripts/study1_battery_run.py``, admits the run
(the Phase-1 hold), reads the carrying reading from the Phase-3 record and K's battery keys, and
writes the record the main-set outcome composer applies §7.7's overlay from.

- :func:`headline_events`: Test A's central windows at the headline T and their matched
  baselines, from :func:`gcpsig.supervised.phase3.driver.prepare_phase3`'s headline matches, each
  built as the primary contrast builds it (:func:`gcpsig.paths.window.build_window` on the cleaned
  archive, §4.2's unsynchronised eggs read as absent), read once.
  :func:`central_battery_data` hands them to the evaluation, and :func:`network_tie_failure`
  holds their contrast to the one Test A decided on, by its statistic in the Phase-3 record.
  :func:`central_facet_data` reads the same windows at L = 6 for §6.9.1's and §6.9.3's depth
  facets, which decide nothing (amendment 2026-12-08, twenty-eighth entry).
- :func:`period_accumulator`: the period rule's kept tiles and their five shadow schedules, from
  the same prepare's blocks, each tile so built and read by
  :func:`gcpsig.alternatives.period_battery.read_tile`.
- :func:`run_primary`: the carrying reading's battery, §6.9.4 decided by production's
  :func:`gcpsig.alternatives.timing_archive.run_timing_archive_test` on the central reading (the
  calibration decides on the shortcut that equals its ``joint_linear_p``), with what its Reporting
  names (:func:`timing_report`) and §6.9.1's and §6.9.3's depth facets at L = 4 and L = 6
  (:func:`gcpsig.alternatives.battery_eval.depth_facets`); on the period reading, read at L = 5
  alone (§5.3), its out-of-bound rate ratio on the kept tiles beside it
  (:func:`period_timing_report`; the owner's decision of 2026-12-09, item 18 (a)).
- :func:`primary_entries`: each primary test in the record's agreed form: its verdict at each level
  the composer may read (α, and α/4 where the fallback is adopted), its statistic, and apart, the
  reason it is underpowered or demoted. The base outcome, and so the level, is the composer's
  (:func:`gcpsig.alternatives.attribution.per_test_alpha`). §6.9.2's entry also carries §7.7's
  residual at the least-exposed unit and attributable fraction (amendment 2026-12-06, fifth
  entry), which only an Outcome-9 attribution reads.
- :func:`mask_family_entry`: §6.9.9, the coordinate a base Outcome 8 is attributed by, on Phase 5's
  carrying reading (:func:`mask_family_excesses`; the Phase-5 record read by
  :func:`read_phase5_carrier`).
- :func:`exploratory_entries`: §6.9.5's day-of-week stratification, under both of its schemes,
  with each stratum's event-category composition, and §6.9.6's band-share comparison, each on the
  headline windows and their own matched baselines. Both are descriptive and enter no verdict
  (§6.9.5, §6.9.6: "No verdict enters the §7.7 signature mapping").

§6.9.7 and §6.9.8 are deferred and not built (``s1-battery-local-time-and-distance``); the record
says so (:data:`NOT_RUN`).

The auxiliary datasets
----------------------
Each locked dataset is checked against its SHA-256 frozen at R (:mod:`gcpsig.alternatives.auxiliary`)
before it is read. One that fails is not read, and §10 demotes the tests that read it and no other:
their entries carry no verdict and §10's reason (``auxiliary`` in :func:`primary_entries` and
:func:`mask_family_entry`). Its stand-in is the empty reading, never a made-up one: no egg-host
period puts no egg in a §6.9.1 family and no egg at a site; no raster gives no population; no coding
reads every event ``unclassifiable``, §6.9.3's default, and §6.9.5 reports no composition. The
locked coding is read where it and the two raters' sheets pass, and fails §6.9.3's own checks
(:func:`coding_failure`) where it is not their reconciliation or leaves out an event the run reads.
κ is reported from the sheets on the tuning-set events, §9.4's, each window read once, and on every
event they code, each labelled, with the second rater's model and its limit beside them
(:func:`kappa_entry`).

References
----------
- ``docs/pre_registration.md`` §6.9.1–§6.9.6, §6.9.9, §7.7, §9.4, §10, §5.3 (the carrying
  reading).
- ``docs/amendments.md`` 2026-11-26 (second entry: the battery stratifies the carrying reading),
  2026-11-30 (second entry), 2026-12-04, 2026-12-06 (fifth entry: §7.7's residual and fraction),
  2026-12-08 (twenty-third entry: a stratum whose bootstrap cannot be read; twenty-eighth entry:
  the depth facets).
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from typing import Any, Final

import numpy as np

import gcpsig.alternatives.auxiliary as aux
import gcpsig.alternatives.battery_eval as be
import gcpsig.alternatives.day_of_week as dow
import gcpsig.alternatives.mask_family as mf
import gcpsig.alternatives.population_density as pd_
import gcpsig.alternatives.spectral_band as sb
import gcpsig.alternatives.timing_archive as ta
from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS
from gcpsig.acquisition.registry import EventRegistry
from gcpsig.alternatives import period_battery as pb
from gcpsig.alternatives import stratified
from gcpsig.alternatives.attribution import Coordinate, MaskFamily
from gcpsig.alternatives.device_family import FAMILIES
from gcpsig.alternatives.egghosts import EggSite
from gcpsig.alternatives.event_category import (
    SECOND_RATER_LIMIT,
    SECOND_RATER_MODEL,
    UNCLASSIFIABLE,
    cohens_kappa,
    reconcile,
    tuning_kappa,
)
from gcpsig.config import RNG_SEED
from gcpsig.eventset.plan import LOCKED_DURATIONS, plan_event_windows
from gcpsig.mmd.permutation import B_PREREG
from gcpsig.network.inputs import central_windows
from gcpsig.network.phase5_run import Phase5Config, PreparedPhase5
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.paths.signature import HEADLINE_DEPTH
from gcpsig.paths.window import Window, build_window
from gcpsig.registered import RegisteredValues
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised import supplementaries_run as sr
from gcpsig.supervised.phase3.driver import PreparedPhase3
from gcpsig.supervised.phase3.period import PERIOD_DEPTH, PeriodBlocks
from gcpsig.supervised.phase3.run import HEADLINE_T

#: The primary tests of §6.9.1–§6.9.4 by the name a battery record reads them under, in section order.
SECTIONS: Final[dict[str, str]] = {
    "device_family": "§6.9.1",
    "population_density": "§6.9.2",
    "event_category": "§6.9.3",
    "timing_archive": "§6.9.4",
}
#: B_bs, §6.9.1's and §6.9.3's paired bootstrap resamples, on either carrying reading: 5,000
#: (§6.9.1, §6.9.3, Appendix A's "Paired bootstrap resamples"), read from the module that owns the
#: statistic, whose value §9.4's harnesses draw too. Until 2026-12-08 the run drew 10,000, one
#: constant with §6.9.5's and §6.9.6's resamples (round 8, K1): neither registered nor calibrated.
B_BS: Final[int] = stratified.N_BOOT
#: §6.9.4's permutations, B = 10,000 (Appendix A's "Battery MMD permutations").
B_TIMING: Final[int] = 10_000
#: §6.9.5's bootstrap resamples. Neither its section nor Appendix A locks a count ("with
#: bootstrap CIs"), so they are the run's own, as built (2026-12-05); its result echoes them.
B_DAY_OF_WEEK: Final[int] = 10_000
#: §6.9.6's bootstrap resamples, likewise locked by neither, likewise echoed in its result.
B_SPECTRAL: Final[int] = 10_000
#: The record's name in the run's output directory, and its layout's version: 2 since 2026-12-06,
#: when §6.9.2's entry and the evaluation gained §7.7's residual and fraction (``residual``,
#: ``population_residual``; amendment 2026-12-06, fifth entry); 3 since the same day, when
#: §6.9.9's entry gained the pairs its windows left out for an egg of zero variance
#: (``pairs_left_out``; amendment 2026-12-06, eighth entry); 4 since 2026-12-07, when the period
#: evaluation states §6.9.2's slope (``population_slope``, :func:`gcpsig.alternatives.battery_eval.
#: evaluate_period`) as the central one does, so §6.9.2's entry carries its ``statistic`` on either
#: carrying reading and the composer holds the residual block's β̂ to it on both (until then a
#: period-carried entry's statistic was ``None`` and the check was skipped); 5 since 2026-12-08,
#: when a central evaluation keeps what §6.9.1-§6.9.4's Reporting names and was computed and
#: dropped (round 8, K2-K4): §6.9.4's whole result (``timing_report``), each stratum's bootstrap
#: interval, §6.9.1's exclusions, and §6.9.2's interval at each level, slope at each radius and
#: units left out; §6.9.1's and §6.9.3's bootstraps draw B_bs = 5,000 (:data:`B_BS`), not
#: 10,000 (K1); and ``inputs.kappa`` states §9.4's κ, on the tuning-set events, beside the whole
#: sheet's, each labelled (S2, :func:`kappa_entry`); 6 since 2026-12-09 (the owner's decisions of
#: that day): §9.4's κ reads a window two tuning events register identically once, and its entry
#: states the copy read through the first and whether each rater coded the two alike
#: (``inputs.kappa.tuning_set.read_once``, item 3 (a)), and a period-carried evaluation reports
#: §6.9.4's out-of-bound rate ratio on the rule's kept tiles (``timing_report``,
#: :func:`period_timing_report`, item 18 (a)); 7 since the same day (the owner's decision on item
#: 21 (b) and amendment 2026-12-09, seventh entry; review round 12's K1 and I1), when
#: ``window_sharing`` gained ``period_tiles``: each position the period rule's read-once pass took
#: out, with the blocks that read its tiles first, and each pair of blocks whose kept tiles partly
#: overlap, with the seconds they share (:func:`main_window_sharing`).
#: 8 since the same day (round 9, K2, built as version 7 on its own branch and renumbered at the
#: merge): a period-carried evaluation keeps what §6.9.1-§6.9.4's Reporting names, as a central one
#: does (each stratum's MMD², interval and events and each pair's Δ, §6.9.1's exclusions by family
#: on tiles, §6.9.2's interval at each level, slopes at each radius and units left out, §6.9.4's
#: joint and per-metric results in ``timing_report``) and says why it has no depth facets
#: (``depth_facets``); and §6.9.4's entry states the joint statistic as its ``statistic`` on either
#: reading, where it had stated the p (:func:`timing_statistic`).
#: 9 since 2026-12-10 (review round 3, I1; the owner's decision that day, amendment 2026-12-10,
#: second entry): a Phase-5 record with neither reading run is read, ``phase5_record.carrier`` is
#: then ``None``, and §6.9.9's entry reads ``demoted`` with :data:`NO_PHASE5_READING` and no window
#: read, as a failed egg-host file's does; §6.9.1–§6.9.4 run as usual. Until then such a record was
#: refused, and no record was written.
#: 10 since the same day (round 9, phase 2; built as 9 on its own branch and renumbered at the
#: merge): §6.9.4's ``timing_report`` states the share of eggs silent through the event windows
#: and the baseline windows on either reading (``silent_share``, amendment 2026-12-09, tenth entry);
#: §6.9.2's evaluation keeps the scatter its figure is drawn from, each unit's Δ and regressor and
#: the fitted line (``population_scatter``); and the period reading's out-of-bound rate ratio is
#: bootstrapped over blocks, a block's six schedules drawn together, where each schedule had been
#: a unit of its own (:data:`PERIOD_OUT_OF_BOUND_UNITS`; amendment 2026-12-09, third entry).
#: 11 since the same day (amendment 2026-12-08, twenty-third and twenty-eighth entries): §6.9.1's
#: and §6.9.3's evaluation names each stratum at the minimum whose paired bootstrap cannot be read,
#: a resample having left it an arm of fewer than two rows, which it reads as one under the minimum
#: on either reading (``device_family_unreadable``, ``event_category_unreadable``; until then the
#: run raised and wrote no record); and a central evaluation carries each stratum's MMD² with its
#: bootstrap interval at L = 4 and L = 6 beside the verdict's L = 5, deciding nothing
#: (``depth_facets``, :func:`gcpsig.alternatives.battery_eval.depth_facets`), where a
#: period-carried one states why it has none.
#: 12 since 2026-12-12 (registry ``s1-event-category-model-rater``): ``inputs.kappa`` names the
#: second rater's model and states its limit beside κ (``second_rater``, :func:`kappa_entry`), as
#: §6.9.3 has the report do (amendment 2026-12-05, third entry).
RECORD_FILE: Final[str] = "battery_record.json"
SCHEMA_VERSION: Final[int] = 12
#: What the evaluation records that answers the calibration's question, a strong confirmation at α,
#: and not the archive's: §7.7's rules, and the fraction read under them. The base outcome, and so
#: the attribution and whether the fraction is estimable, is the composer's.
CALIBRATION_ONLY: Final[tuple[str, ...]] = ("attribution", "attributable_fraction")
CONTROL_ID: Final[str] = "§6.9 battery (archive)"
#: §6.9.9's primary test, read on Phase 5's carrying reading for a base Outcome 8 (§7.7).
MASK_SECTION: Final[str] = "§6.9.9"
#: Why a test K demoted carries no verdict.
K_DEMOTED: Final[str] = "§9.4: not among K's surviving tests (registered.yaml battery)"
#: How §6.9.9 reads where its statistic is undefined (no event holds a read pair of one class):
#: "not evaluable", left out as a demoted test is (§6.9.9's decision rule, amendment 2026-12-06).
#: A base Outcome 8 is then read by §7.7 rule 4 with its one engaged test left out: §7.5, with the
#: caveat that the battery could not have attributed it (§7.7's scope). The protocol was silent
#: until that amendment, which wrote in the owner's decisions of 2026-12-05 (design notes, battery-
#: runner forks, item 1, reading it as §10 reads a test whose input cannot be had) and 2026-12-06
#: (fork A). This sentence said the Outcome 8 "stands" until fork A, and cited §10 until the
#: amendment.
UNDEFINED_READING: Final[str] = (
    "§6.9.9 not evaluable: its statistic is undefined on this reading, so it is left out as a "
    "demoted test is, and a base Outcome 8 is reported under §7.5 with the caveat that the battery "
    "could not have attributed it (§6.9.9's decision rule, §7.7's scope and rule 4; amendment "
    "2026-12-06)"
)
#: How §6.9.9 reads beside a Phase 5 with neither reading run, whose record names no carrying
#: reading (amendment 2026-12-07, second entry): it has no windows, no test is run, and its entry
#: is recorded as a test whose locked auxiliary dataset failed is (§10), verdict ``demoted`` with
#: this reason and no window read. It decides nothing: §6.9.9 is engaged only for a base Outcome
#: 8, which a Phase 5 with neither reading run cannot give (amendment 2026-12-08, twenty-first
#: entry, item 5). §6.9.1–§6.9.4 read nothing of Phase 5 and run as usual. The owner's decision of
#: 2026-12-10 on review round 3's I1, amendment 2026-12-10, second entry (§6.9.9's "No reading"
#: bullet), whose text this is.
NO_PHASE5_READING: Final[str] = "no reading: Phase 5 has no carrying reading"
#: The run's seeds, each drawn from the root seed on its own stream: the stratified tests' paired
#: bootstrap, §6.9.4's permutations, §6.9.9's permutations and bootstrap, and the bootstraps of
#: §6.9.5 (its per-stratum offsets taken from this base) and §6.9.6 (its per-band spawns).
STREAMS: Final[dict[str, int]] = {
    "boot": 6_951,
    "timing": 6_952,
    "mask": 6_959,
    "day_of_week": 6_955,
    "spectral": 6_956,
}
#: What the record says of a §6.9 section this run does not read.
NOT_RUN: Final[dict[str, str]] = {
    "§6.9.7": "not built: deferred (s1-battery-local-time-and-distance)",
    "§6.9.8": "not built: deferred (s1-battery-local-time-and-distance)",
}
#: What §6.9.5 and §6.9.6 read, whichever rule carried Test A.
EXPLORATORY_READING: Final[str] = (
    "Test A's central windows at the headline T, each event against its own §4.5-matched baselines"
)
#: §6.9.5's two schemes. Its section lets either be chosen and has both reported; the
#: weekday/weekend contrast is the headline descriptive comparison under each.
DAY_OF_WEEK_SCHEMES: Final[tuple[dow.Scheme, ...]] = ("weekday_weekend", "seven_way")

FamilyOf = Callable[[int, datetime], str]
SiteOf = Callable[[int, datetime], EggSite | None]


def _window(processed_dir: Path, start: datetime, seconds: int) -> Window:
    return build_window(processed_dir, start, seconds, excluded_eggs=UNSYNCHRONISED_EGGS)


@dataclass(frozen=True)
class HeadlineEvent:
    """One headline event as Test A's central rule reads it: its window and its matched baselines."""

    event_id: int
    t_start: datetime
    window: Window
    baselines: tuple[Window, ...]


def headline_events(processed_dir: Path | str, prepared: PreparedPhase3) -> list[HeadlineEvent]:
    """Return each headline match's event window and baselines, read from the archive once."""
    directory = Path(processed_dir)
    return [
        HeadlineEvent(
            event_id=planned.event_id,
            t_start=planned.t_start,
            window=_window(directory, planned.t_start, planned.duration_seconds),
            baselines=tuple(_window(directory, s, match.duration_seconds) for s in match.baselines),
        )
        for planned, match in prepared.headline_matched
    ]


def central_battery_data(
    events: Sequence[HeadlineEvent],
    family_of: FamilyOf,
    *,
    min_family_eggs: int,
) -> be.BatteryData:
    """Return the central reading's battery data: each headline event and its matched baselines."""
    data = be.new_battery_data()
    for event in events:
        be.add_event(
            data,
            event.event_id,
            event.window,
            list(event.baselines),
            family_of,
            tau=SUBPATH_TAU_HEADLINE,
            depth=HEADLINE_DEPTH,
            min_family_eggs=min_family_eggs,
        )
    return data


def central_facet_data(
    events: Sequence[HeadlineEvent],
    family_of: FamilyOf,
    *,
    min_family_eggs: int,
) -> be.BatteryData:
    """Return the central reading's depth-facet data: :func:`central_battery_data`'s windows, L = 6.

    Each headline event's window and matched baselines, already read (:func:`headline_events`),
    their network and family features at :data:`gcpsig.alternatives.battery_eval.
    FACET_COMPUTED_DEPTH` (:data:`gcpsig.alternatives.battery_eval.FACET_VIEWS`), from which
    :func:`gcpsig.alternatives.battery_eval.depth_facets` reads §6.9.1's and §6.9.3's strata at
    L = 4 and L = 6 (amendment 2026-12-08, twenty-eighth entry). Apart from the verdict's data, so
    the L = 5 reading is computed as it always was and no facet reaches it.
    """
    data = be.new_battery_data()
    for event in events:
        be.add_event(
            data,
            event.event_id,
            event.window,
            list(event.baselines),
            family_of,
            tau=SUBPATH_TAU_HEADLINE,
            depth=be.FACET_COMPUTED_DEPTH,
            min_family_eggs=min_family_eggs,
            views=be.FACET_VIEWS,
        )
    return data


def facet_tie_failure(central: be.BatteryData, facets: be.BatteryData) -> str | None:
    """Return why the depth facets' data is not the central battery's windows, or ``None``.

    The facets stratify the contrast the verdict stratifies, at other depths, so their data must
    hold the same events and baselines in the same order, the same family rows and the same
    exclusions (:func:`central_facet_data` beside :func:`central_battery_data`).
    """
    if (facets.event_ids, facets.baseline_owners) != (central.event_ids, central.baseline_owners):
        return "the depth facets' events or baselines are not the central battery's"
    if (len(facets.network_events), len(facets.network_baselines)) != (
        len(central.network_events),
        len(central.network_baselines),
    ):
        return "the depth facets' network rows are not the central battery's"
    for family in FAMILIES:
        held, want = facets.families[family], central.families[family]
        if (held["ids"], held["own"]) != (want["ids"], want["own"]):
            return f"the depth facets' {family} rows are not the central battery's"
    if facets.family_exclusions != central.family_exclusions:
        return "the depth facets' family exclusions are not the central battery's"
    return None


#: How far the central battery's network MMD² may sit from the Phase-3 record's statistic, in units
#: of the estimator's terms (:func:`gcpsig.alternatives.stratified.stratum_term_scale`). The two are
#: one computation on one contrast, bit-identical in one process; on the same rows another OpenBLAS
#: kernel or thread count moved the value by at most 2.2 ε of that scale (65,536 ULPs of the value
#: where it cancels to 6.9e-5), so exact equality would refuse a run made at another thread count.
#: The tolerance is about 2,000 times that, above the a-priori rounding bound of the estimator's
#: 1,364-term inner products; a contrast built another way, one egg more excluded, moved the
#: statistic by 5.5% of its value (``docs/alternatives_diagnostics.md`` 2026-12-08). It holds the
#: period battery's carrying-half statistic too, in units of that half's terms
#: (:func:`gcpsig.alternatives.period_battery.period_term_scale`): the two sum in other orders, so
#: they differ by up to 0.9 ε of the scale in one process and 3.6 ε across kernels and thread
#: counts, about 1,270 times below the tolerance; the smallest move a contrast built another way
#: made, one position dropped from one block of 466, was 330 times the tolerance (2026-12-09, second
#: entry).
NETWORK_TIE_RTOL: Final[float] = 1e-12


def network_tie_failure(
    data: be.BatteryData, network_mmd2: float | None, statistic: float, *, c_phi: float
) -> str | None:
    """Return why the central battery's network stratum is not Test A's contrast, or ``None``.

    Where the central rule carries, §6.9.1 and §6.9.3 stratify the contrast Test A decided on and
    §7.7 attributes its rejection by them, so the battery's network stratum (``data``'s headline
    windows, its MMD² ``network_mmd2``, :func:`gcpsig.alternatives.battery_eval.evaluate_central`)
    must be that contrast: its MMD² the Phase-3 record's ``statistic``, to within
    :data:`NETWORK_TIE_RTOL` of the scale of the estimator's terms. The battery builds its windows
    itself (:func:`headline_events`), so a change to how Phase 3 builds Test A's, made at Phase 3's
    call site, would otherwise reach the battery's record unseen. Until 2026-12-08 nothing compared
    the two (round 8, R4).

    References
    ----------
    - ``docs/pre_registration.md`` §6.9.1, §6.9.3, §7.7.
    - ``docs/alternatives_diagnostics.md`` 2026-12-08 (the tie measured, and its tolerance).
    """
    if network_mmd2 is None:
        return f"the battery's network stratum has no MMD², and Test A's statistic is {statistic!r}"
    scale = stratified.stratum_term_scale(
        be.network_stratum(data, depth=HEADLINE_DEPTH), depth=HEADLINE_DEPTH, c_phi=c_phi
    )
    if abs(network_mmd2 - statistic) <= NETWORK_TIE_RTOL * scale:
        return None
    return (
        f"the battery's network MMD² {network_mmd2!r} is not the Phase-3 record's central "
        f"statistic {statistic!r} (the terms' scale {scale!r}, the tie's tolerance "
        f"{NETWORK_TIE_RTOL} of it): the battery did not stratify the contrast Test A decided on"
    )


def period_network_tie_failure(
    period: pb.PeriodAccumulator,
    network_keep: float | None,
    statistic: float,
    *,
    c_phi: float,
    half: pr.Half,
) -> str | None:
    """Return why the period battery's network stratum is not Test A's period reading, or ``None``.

    Where the period rule carries, §6.9.1 and §6.9.3 stratify its carrying half and §7.7
    attributes its rejection by them (§6.9, amendment 2026-11-26, second entry), so the battery's
    network stratum (``period``'s blocks, its carrying-half statistic ``network_keep``,
    :func:`gcpsig.alternatives.battery_eval.evaluate_period`) must be the period rule's: its
    statistic the Phase-3 record's ``statistic``, on the carrying ``half`` at ``c_phi``, to within
    :data:`NETWORK_TIE_RTOL` of the scale of the half's terms
    (:func:`gcpsig.alternatives.period_battery.period_term_scale`). The battery reads its tiles
    itself (:func:`period_accumulator`), so a change to how Phase 3 builds the rule's blocks would
    otherwise reach the battery's record unseen. Until 2026-12-09 the central reading alone was
    tied (round 9, the behaviour lens's lead).

    References
    ----------
    - ``docs/pre_registration.md`` §5.3, §6.9, §6.9.1, §6.9.3, §7.7.
    - ``docs/alternatives_diagnostics.md`` 2026-12-09, second entry (the period tie measured
      against its tolerance).
    """
    if network_keep is None:
        return (
            f"the battery's period network stratum has no statistic, and Test A's period statistic "
            f"is {statistic!r}"
        )
    scale = pb.period_term_scale(period.network(c_phi), half)
    if abs(network_keep - statistic) <= NETWORK_TIE_RTOL * scale:
        return None
    return (
        f"the battery's period network statistic {network_keep!r} on the {half} half is not the "
        f"Phase-3 record's period statistic {statistic!r} (the terms' scale {scale!r}, the tie's "
        f"tolerance {NETWORK_TIE_RTOL} of it): the battery did not stratify the contrast Test A "
        "decided on"
    )


def period_accumulator(
    processed_dir: Path | str,
    blocks: PeriodBlocks,
    family_of: FamilyOf,
    site_of: SiteOf,
    *,
    min_family_eggs: int,
) -> pb.PeriodAccumulator:
    """Return the period reading's accumulated blocks: each kept tile and its shadows, read."""
    directory = Path(processed_dir)
    acc = pb.PeriodAccumulator(site_of=site_of)

    def read(start: datetime) -> pb.TileReading:
        return pb.read_tile(
            _window(directory, start, pr.TILE_SECONDS),
            family_of,
            tau=SUBPATH_TAU_HEADLINE,
            depth=PERIOD_DEPTH,
            families=FAMILIES,
            min_eggs=min_family_eggs,
        )

    for event_id, starts, weeks, kept in zip(
        blocks.event_ids, blocks.tile_starts, blocks.weeks, blocks.kept, strict=True
    ):
        schedules = [starts, *(pr.moved(starts, k) for k in weeks)]
        positions = [[read(s[i]) for s in schedules] for i in range(len(starts)) if kept[i]]
        acc.add_block(event_id, positions)
    return acc


def log_population(
    units: Iterable[EggSite], population: Callable[[float, float, float], float]
) -> dict[float, dict[EggSite, float]]:
    """Return each site's log₁₀ population within each of §6.9.2's radii; none where it is zero.

    ``population(latitude, longitude, radius_km)`` reads the locked raster
    (:func:`gcpsig.alternatives.population_density.population_within`).
    """
    out: dict[float, dict[EggSite, float]] = {r: {} for r in pd_.ROBUSTNESS_RADII_KM}
    for u in sorted(set(units)):
        for r in pd_.ROBUSTNESS_RADII_KM:
            pop = population(u[1], u[2], r)
            if pop > 0.0:
                out[r][u] = math.log10(pop)
    return out


#: Why §6.9.4's report holds no test on a set none of whose windows misses a trial, flags one or
#: loses a roster egg (:func:`gcpsig.alternatives.battery_eval.artefact_free`).
ARTEFACT_FREE: Final[str] = (
    "no window misses a trial, flags one or loses a roster egg: each window's three metrics are "
    "zero, every permutation ties and p = 1, so the test is not run"
)


@dataclass
class ProductionTiming:
    """§6.9.4 as production computes it on a set's archive windows, its whole result kept.

    Called as the evaluation's ``timing_p`` (:func:`gcpsig.alternatives.battery_eval.
    evaluate_central`), it returns the deciding p, the joint linear one, and keeps the result
    :func:`timing_report` writes. Until 2026-12-08 the run kept that p alone (round 8, K2).
    """

    seed: int
    result: ta.TimingArchiveResult | None = None

    def __call__(self, data: be.BatteryData) -> float:
        """Run §6.9.4 on ``data``'s archive windows at B = 10,000 and return its deciding p."""
        self.result = ta.run_timing_archive_test(
            data.artefact_events, data.artefact_baselines, B=B_TIMING, seed=self.seed
        )
        return float(self.result.joint_linear_p)


def production_timing_p(seed: int) -> ProductionTiming:
    """Return §6.9.4's deciding p as production computes it on a set's archive windows."""
    return ProductionTiming(seed)


def timing_report(timing: ProductionTiming, data: be.BatteryData) -> dict[str, Any]:
    """Return what §6.9.4's Reporting names, from the test the evaluation ran.

    The joint MMD's p and statistic, its effect size, under the linear kernel and the RBF; each
    metric's p, statistic and event and baseline means; the out-of-bound rate ratio with its
    Poisson and window-bootstrap intervals (§6.9.4, Reporting, as amended 2026-09-07); and the
    share of eggs silent through a window on each arm, with both its counts (``silent_share``,
    :meth:`gcpsig.alternatives.timing_archive.SilentCounts.report`; amendment 2026-12-09, tenth
    entry), which decides nothing. Where the evaluation ran no test (:data:`ARTEFACT_FREE`), the
    joint and per-metric results are ``None`` beside the reason, and the ratio and the share are
    still reported, the ratio's counts zero.
    """
    result = timing.result
    if result is None:
        return {
            "run": False,
            "reason": ARTEFACT_FREE,
            "B": None,
            "joint": None,
            "per_metric": None,
            "out_of_bound_diagnostic": ta.out_of_bound_diagnostic(
                data.artefact_events, data.artefact_baselines
            ),
            "silent_share": ta.silent_counts(
                data.artefact_events, data.artefact_baselines
            ).report(),
        }
    return {
        "run": True,
        "reason": None,
        "B": result.B,
        "joint": {
            "linear_p": result.joint_linear_p,
            "linear_statistic": result.joint_linear_statistic,
            "rbf_p": result.joint_rbf_p,
            "rbf_statistic": result.joint_rbf_statistic,
        },
        "per_metric": {
            name: {
                "p": result.per_metric_p[i],
                "statistic": result.per_metric_statistic[i],
                "event_mean": result.event_metric_means[i],
                "baseline_mean": result.baseline_metric_means[i],
            }
            for i, name in enumerate(ta.METRIC_NAMES)
        },
        "out_of_bound_diagnostic": dict(result.out_of_bound_diagnostic),
        "silent_share": result.silent_counts.report(),
    }


#: Why the period route's §6.9.4 report holds no RBF result: the owner's decision of 2026-12-09,
#: item 18 (a).
PERIOD_RBF_NOT_OWED: Final[str] = (
    "not owed on the period rule's block null, as §6.7 exempts its own period reading from its "
    "RBF companion (the owner's decision of 2026-12-09, item 18 (a))"
)
#: What each unit of the period route's out-of-bound ratio is, its bootstrap's draw.
PERIOD_OUT_OF_BOUND_UNITS: Final[str] = (
    "a block: its event schedule's kept tiles on the event arm and its five shadow schedules' "
    "kept tiles on the shadow arm, the bootstrap resampling blocks, a block's six schedules "
    "together (amendment 2026-12-09, [D-3])"
)


def period_timing_report(period: pb.PeriodAccumulator) -> dict[str, Any]:
    """Return what the period route reports of §6.9.4 beyond its test's results (item 18 (a)).

    The out-of-bound rate ratio with its Poisson and bootstrap intervals, on the period rule's
    kept tiles, event schedules against shadow schedules, the bootstrap resampling blocks, a
    block's six schedules together (amendment 2026-12-09, third entry;
    :meth:`gcpsig.alternatives.period_battery.PeriodAccumulator.out_of_bound_diagnostic`); and,
    stated, why it holds no RBF result (:data:`PERIOD_RBF_NOT_OWED`). :func:`run_primary` adds them
    to the evaluation's report of the joint and per-metric results
    (:func:`gcpsig.alternatives.battery_eval.period_timing_reporting`), so the record's
    ``timing_report`` has the central route's form (:func:`timing_report`) on either reading.
    Descriptive: no verdict reads it, as no verdict reads the central route's.
    """
    return {
        "rbf": PERIOD_RBF_NOT_OWED,
        "out_of_bound_units": PERIOD_OUT_OF_BOUND_UNITS,
        "out_of_bound_diagnostic": period.out_of_bound_diagnostic(),
    }


def run_primary(
    carrier: str,
    *,
    central: be.BatteryData | None,
    period: pb.PeriodAccumulator | None,
    coding: Mapping[int, str],
    site_of: SiteOf,
    log_pop: Mapping[float, Mapping[EggSite, float]],
    c_phi: float,
    minimums: Mapping[str, int],
    seeds: Mapping[str, int],
    half: pr.Half,
    facets: be.BatteryData | None = None,
) -> dict[str, Any]:
    """Return the carrying reading's battery record (:mod:`gcpsig.alternatives.battery_eval`).

    ``facets`` is the central windows' data at L = 6 (:func:`central_facet_data`), from which a
    central record's ``depth_facets`` are read (:func:`gcpsig.alternatives.battery_eval.
    depth_facets`; amendment 2026-12-08, twenty-eighth entry): owed where the central rule
    carries, refused where the period rule does, which is read at L = 5 alone (§5.3).

    Raises
    ------
    ValueError
        If ``carrier`` is neither rule, its reading's data was not given, the central reading's
        depth facets were not given or are not its windows (:func:`facet_tie_failure`), or depth
        facets were given beside the period rule.
    """
    if carrier == "central":
        if central is None:
            raise ValueError("the central reading carried, and its data was not given")
        if facets is None:
            raise ValueError(
                "the central reading carried, and its depth facets' data was not given"
            )
        untied = facet_tie_failure(central, facets)
        if untied is not None:
            raise ValueError(untied)
        timing = production_timing_p(seeds["timing"])
        record = be.evaluate_central(
            central,
            coding=coding,
            site_of=site_of,
            log_population=log_pop,
            c_phi=c_phi,
            boot_seed=seeds["boot"],
            timing_p=timing,
            depth=HEADLINE_DEPTH,
            n_boot=B_BS,
            minimums=minimums,
        )
        record["timing_report"] = timing_report(timing, central)
        # §6.9.1's and §6.9.3's strata at L = 4 and L = 6, beside the verdict's L = 5, deciding
        # nothing (amendment 2026-12-08, twenty-eighth entry).
        record["depth_facets"] = be.depth_facets(
            facets,
            coding=coding,
            c_phi=c_phi,
            boot_seed=seeds["boot"],
            n_boot=B_BS,
            minimums=minimums,
        )
        return record
    if carrier == "period":
        if period is None:
            raise ValueError("the period rule carried, and its accumulated blocks were not given")
        if facets is not None:
            raise ValueError(
                "the period rule carried, which is read at L = 5 alone (§5.3), and depth facets "
                "were given"
            )
        record = be.evaluate_period(
            period,
            coding=coding,
            log_population=log_pop,
            c_phi=c_phi,
            boot_seed=seeds["boot"],
            timing_seed=seeds["timing"],
            half=half,
            depth=PERIOD_DEPTH,
            n_boot=B_BS,
            b_timing=B_TIMING,
            minimums=minimums,
        )
        # The evaluation's report of the joint and per-metric results, completed with the
        # out-of-bound ratio on the kept tiles and why no RBF result is owed (item 18 (a)).
        record["timing_report"] = {**record["timing_report"], **period_timing_report(period)}
        return record
    raise ValueError(f"the carrier {carrier!r} is neither rule")


def _value(verdict: str) -> str:
    """Return a verdict as attribution's ``Coordinate`` value, refusing any other."""
    return Coordinate(verdict).value


def entry_levels(*, fallback_adopted: bool) -> tuple[str, ...]:
    """Return the levels a primary entry carries its verdicts at, by the key it writes them under.

    α, and α/4 where §7.7's fallback is adopted (:data:`gcpsig.alternatives.battery_eval.LEVELS`):
    the levels :func:`gcpsig.alternatives.attribution.per_test_alpha` can ask for. The main-set
    outcome composer reads a record's entries at these keys.
    """
    return (str(be.LEVELS[0]), *([str(be.LEVELS[1])] if fallback_adopted else []))


def demotion_reason(
    section: str, *, surviving_tests: Sequence[str], auxiliary: Mapping[str, str]
) -> str | None:
    """Return why one of §6.9.1–§6.9.4 carries no verdict, or ``None`` where it carries one.

    K's §9.4 calibration demoted it (not among ``surviving_tests``), a failed auxiliary dataset did
    (§10: ``auxiliary``, :func:`gcpsig.alternatives.auxiliary.demotions`), or both, each reason
    given. :func:`primary_entries` writes it; the main-set outcome composer re-derives it from the
    record's own inputs.
    """
    reasons = [
        *([K_DEMOTED] if section not in surviving_tests else []),
        *([auxiliary[section]] if section in auxiliary else []),
    ]
    return "; ".join(reasons) or None


def mask_auxiliary(failures: Mapping[str, str]) -> str | None:
    """Return §10's reason the failed datasets ``failures`` give §6.9.9, or ``None``.

    ``None`` where §6.9.9 is run: the egg-host file is the one dataset it reads
    (:data:`gcpsig.alternatives.auxiliary.READERS`).
    """
    return aux.demotions(failures).get(MASK_SECTION) if "egghosts" in failures else None


def mask_unread(*, auxiliary: str | None, phase5_carrier: str | None) -> bool:
    """Return whether §6.9.9 reads no window: its egg-host file failed, or Phase 5 has no carrier.

    ``auxiliary`` is :func:`mask_auxiliary`'s reason; ``phase5_carrier`` the Phase-5 record's
    carrying reading, ``None`` where neither of its readings ran (:data:`NO_PHASE5_READING`).
    :func:`mask_family_entry` reads it, and so does the driver, which builds no excesses where it
    holds: :func:`mask_family_excesses` reads only a rule's windows.
    """
    return auxiliary is not None or phase5_carrier is None


def mask_demotion_reason(
    *,
    surviving_tests: Sequence[str],
    auxiliary: str | None,
    undefined: bool,
    phase5_carrier: str | None,
) -> str | None:
    """Return why §6.9.9 carries no verdict, or ``None`` where it carries one.

    K demoted it, a failed egg-host file left it unrun (``auxiliary``, :func:`mask_auxiliary`),
    Phase 5 has no carrying reading (``phase5_carrier`` ``None``, :data:`NO_PHASE5_READING`;
    amendment 2026-12-10, second entry), or its statistic was undefined on the windows it read
    (``undefined``: no event held a read pair of one class, :data:`UNDEFINED_READING`); every reason
    that applies. A test that read no window has no statistic, defined or not.
    :func:`mask_family_entry` writes it; the main-set outcome composer re-derives it from the
    record's own inputs.
    """
    reasons = [] if MASK_SECTION in surviving_tests else [K_DEMOTED]
    if auxiliary is not None:
        reasons.append(auxiliary)
    if phase5_carrier is None:
        reasons.append(NO_PHASE5_READING)
    if undefined and not mask_unread(auxiliary=auxiliary, phase5_carrier=phase5_carrier):
        reasons.append(UNDEFINED_READING)
    return "; ".join(reasons) or None


def registered_echo(registered: RegisteredValues) -> dict[str, Any]:
    """Return K's values the run reads, as the record echoes them: c and §9.4's four battery keys.

    The main-set outcome composer holds a record's echo to K's file read the same way
    (:func:`gcpsig.supervised.main_set_outcome.battery_record_failures`).
    """
    battery = registered.battery
    return {
        "c_phi": registered.c_phi,
        "minimums": asdict(battery.minimums),
        "surviving_tests": list(battery.surviving_tests),
        "fallback_adopted": battery.fallback_adopted,
        "joint_false_positive_rate": battery.joint_false_positive_rate,
    }


def timing_statistic(record: Mapping[str, Any]) -> float | None:
    """Return §6.9.4's statistic as the record states it: the joint MMD under the linear kernel.

    Read from the record's ``timing_report`` (:func:`timing_report`, or on the period reading
    :func:`gcpsig.alternatives.battery_eval.period_timing_reporting` completed by
    :func:`period_timing_report`); ``None`` where no test ran (:data:`ARTEFACT_FREE`) or the record
    holds no report. Its p is the entry's ``p``. Until 2026-12-09 the entry's statistic was that p
    (round 9, K2).
    """
    report = record.get("timing_report")
    joint = None if report is None else report.get("joint")
    return None if joint is None else joint.get("linear_statistic")


def primary_entries(
    record: Mapping[str, Any],
    *,
    surviving_tests: Sequence[str],
    fallback_adopted: bool,
    minimums: Mapping[str, int],
    auxiliary: Mapping[str, str],
) -> dict[str, dict[str, Any]]:
    """Return each primary test's entry in the battery record's agreed form.

    A test K demoted (§9.4: not among ``surviving_tests``) carries no verdict, and its reason; so
    does one a failed auxiliary dataset demoted (§10: ``auxiliary``, each such test's reason by
    section, :func:`gcpsig.alternatives.auxiliary.demotions`), and one both did carries both
    reasons. Every other carries its verdict at α, and at α/4 where the fallback is adopted, as
    attribution's ``Coordinate`` values, and its statistic: each stratum's MMD² for §6.9.1 and
    §6.9.3, β̂ for §6.9.2, the joint statistic for §6.9.4 (:func:`timing_statistic`, its p beside
    it), on either carrying reading; one ``underpowered`` at α carries the minimums it fell short
    of, apart. §6.9.2's carries §7.7's residual and fraction on its fit (``residual``, the
    evaluation's ``population_residual``), which the composer reads for an Outcome-9 attribution
    (:func:`gcpsig.alternatives.attribution.attributable_fraction`).
    """
    keys = entry_levels(fallback_adopted=fallback_adopted)
    statistics = {
        "device_family": record.get("device_family_mmd2"),
        "population_density": record.get("population_slope"),
        "event_category": record.get("event_category_mmd2"),
        "timing_archive": timing_statistic(record),
    }
    out: dict[str, dict[str, Any]] = {}
    for test, section in SECTIONS.items():
        demoted = demotion_reason(section, surviving_tests=surviving_tests, auxiliary=auxiliary)
        if demoted is not None:
            out[test] = {"section": section, "verdicts": None, "demoted": demoted}
            continue
        verdicts = {k: _value(record["levels"][k][test]) for k in keys}
        if test == "timing_archive" and Coordinate.UNDERPOWERED.value in verdicts.values():
            raise ValueError("§6.9.4 has no underpowered verdict")
        entry: dict[str, Any] = {
            "section": section,
            "verdicts": verdicts,
            "statistic": statistics[test],
            "demoted": None,
            "underpowered": None,
        }
        if test == "timing_archive":
            entry["p"] = record.get("timing_p")
        if test == "population_density":
            entry["residual"] = record.get("population_residual")
        if verdicts[keys[0]] == Coordinate.UNDERPOWERED.value:
            needed = {
                "device_family": ("events_per_family", "eggs_per_family_per_event"),
                "population_density": ("events_per_egg", "contributing_eggs"),
                "event_category": ("events_per_category",),
            }[test]
            entry["underpowered"] = {
                "reason": "fewer strata or units than the battery's locked minimums allow",
                "minimums": {k: int(minimums[k]) for k in needed},
            }
        out[test] = entry
    return out


def run_seeds(root_seed: int = RNG_SEED) -> dict[str, int]:
    """Return the run's seeds, each from ``SeedSequence(root_seed, (stream,))``."""
    return {
        name: int(np.random.SeedSequence(root_seed, spawn_key=(stream,)).generate_state(1)[0])
        for name, stream in STREAMS.items()
    }


def coding_refusal(
    given: Sequence[bool], *, frozen: bool, surviving_tests: Sequence[str]
) -> str | None:
    """Return why the coding files given cannot be read, before any archive file is; or ``None``.

    ``given`` says which of the locked coding and the two raters' sheets were given; ``frozen``,
    whether a locked coding is frozen at R. §6.9.3's coding is the three files, all or none. None
    may be given where no coding is frozen (§10 then demotes §6.9.3, :mod:`~gcpsig.alternatives.
    auxiliary`) or where K demoted §6.9.3; a frozen coding left out of a run that reads §6.9.3 is
    refused, since a run cannot demote a test for a file its operator did not pass.
    """
    if len(set(given)) > 1:
        return (
            "§6.9.3's coding is the locked file and the two raters' sheets: give all three or none"
        )
    if not any(given) and frozen and SECTIONS["event_category"] in surviving_tests:
        return (
            "a coding is frozen at R and §6.9.3 survives K's power calibration, and none was given"
        )
    return None


def unread_coding(event_ids: Iterable[int]) -> dict[int, str]:
    """Return the coding a run reads where it reads none: every event ``unclassifiable``.

    §6.9.3's pre-specified default, so §6.9.3's evaluation runs as it always does; its verdict is
    demoted and not read.
    """
    return dict.fromkeys(sorted(set(event_ids)), UNCLASSIFIABLE)


def coding_failure(
    locked: Mapping[int, str],
    first: Mapping[int, str],
    second: Mapping[int, str],
    event_ids: Iterable[int],
) -> str | None:
    """Return how the locked coding fails §6.9.3's own checks on this run, or ``None``.

    The locked coding must be the two raters' sheets reconciled (:func:`gcpsig.alternatives.
    event_category.reconcile`: their category where they agree, ``unclassifiable`` where they do
    not), and must code every event the run reads. A failure is §10's: the coding is not read and
    §6.9.3 is demoted, as for a failed hash.
    """
    try:
        reconciled = reconcile(first, second)
    except ValueError as refused:
        return f"cannot be checked: the raters' sheets do not reconcile ({refused})"
    differ = sorted(e for e in set(locked) | set(reconciled) if locked.get(e) != reconciled.get(e))
    if differ:
        return f"is not the two raters' sheets reconciled (events {differ[:5]})"
    uncoded = sorted(set(event_ids) - set(locked))
    if uncoded:
        return f"leaves out events {uncoded[:5]} this run reads"
    return None


def tuning_event_ids(registry: EventRegistry) -> list[int]:
    """Return the tuning set's events at the headline T, each window read once: §9.4's κ reads them.

    The events whose windows the plan places in the tuning set (:meth:`gcpsig.eventset.plan.
    EventWindowPlan.of`), registry order. Of two events registering the same window only the first
    in registry order is among them, the plan's own read-once rule (§4.2, the owner's decision of
    2026-12-08 on item 25 (a)), so §9.4's κ reads such a window once, by that event's codes, as the
    owner decided on 2026-12-09 (item 3 (a)). The other is read nowhere in κ, whatever the raters
    coded it, and :func:`kappa_entry` reports it by id (:func:`tuning_read_once`). On the pinned
    registry 41: #44 is read through #43. Until 2026-12-09 this read every event the plan placed,
    the copies too (:meth:`~gcpsig.eventset.plan.EventWindowPlan.event_ids`), 42.
    """
    plan = plan_event_windows(registry, durations=LOCKED_DURATIONS)
    return [w.event_id for w in plan.of("tuning", HEADLINE_T)]


def tuning_read_once(registry: EventRegistry) -> list[dict[str, int]]:
    """Return each tuning event §9.4's κ reads through an earlier one, with the event that reads it.

    The plan's record of the read-once rule at the headline T (:meth:`gcpsig.eventset.plan.
    EventWindowPlan.window_sharing`'s ``read_once``): ``[{"event": 44, "read_by": 43}]`` on the
    pinned registry.
    """
    plan = plan_event_windows(registry, durations=LOCKED_DURATIONS)
    read_once: list[dict[str, int]] = plan.window_sharing("tuning", (HEADLINE_T,))["read_once"]
    return read_once


def main_window_sharing(registry: EventRegistry, period: PeriodBlocks) -> dict[str, Any]:
    """Return what the battery's record states of the main set's shared windows and tiles.

    The battery reads Phase 3's headline windows (:func:`headline_events`), each read once: of two
    events registering the same windows only the first in registry order is among them (§4.2, the
    owner's decision of 2026-12-08, item 25 (a)). This is each event read once so, and each pair of
    headline windows partly overlapping (:meth:`gcpsig.eventset.plan.EventWindowPlan.
    window_sharing`). Its period readings read ``period``, Phase 3's blocks, each tile read once
    by the first block in registry order: ``period_tiles`` states the positions taken out, each
    with the blocks that read its tiles first, and the partial overlaps of the kept tiles
    (:meth:`gcpsig.supervised.phase3.period.PeriodBlocks.sharing_record`; amendment 2026-12-09,
    seventh entry).
    """
    plan = plan_event_windows(registry, durations=LOCKED_DURATIONS)
    return {
        **plan.window_sharing("main", (HEADLINE_T,)),
        "period_tiles": period.sharing_record(),
    }


def kappa_entry(
    first: Mapping[int, str],
    second: Mapping[int, str],
    tuning: Sequence[int],
    read_once: Sequence[Mapping[str, int]] = (),
) -> dict[str, Any]:
    """Return §6.9.3's inter-rater agreement as reported: Cohen's κ, each labelled by its events.

    ``tuning_set`` is §9.4's κ, on the tuning-set events, each window read once (``tuning``,
    :func:`tuning_event_ids`), read as the lock reads it
    (:func:`gcpsig.alternatives.event_category.tuning_kappa`): the κ whose value under 0.6 demotes
    §6.9.3 (§10). ``all_coded`` is on every event the two sheets code, the tuning set's and the
    main set's, and decides nothing. Each carries the number of events it reads and its κ, or why
    it is undefined.

    ``tuning_set`` also carries ``read_once``: each tuning event whose window an earlier event
    reads (``read_once``, :func:`tuning_read_once`), which κ does not read (the owner's decision of
    2026-12-09, item 3 (a)), with whether each rater coded it as they coded the event that reads its
    window (``None`` where that rater left either uncoded). Two raters who coded the copy
    differently move no κ: it is stated, and decides nothing.

    ``second_rater`` names the second rater's model (:data:`gcpsig.alternatives.event_category.
    SECOND_RATER_MODEL`) and states its limit (:data:`~gcpsig.alternatives.event_category.
    SECOND_RATER_LIMIT`): its blindness to outcomes cannot be established, and a disagreement
    resolves to ``unclassifiable``. §6.9.3 has the report state this limit beside κ (amendment
    2026-12-05, third entry), so it is stated wherever κ is, the same words whatever the sheets
    hold. The model is the one §6.9.3 names, which the lock held the second rater's frozen files
    to before it wrote the sheet this record's hash check passed
    (:mod:`gcpsig.alternatives.event_category_lock`), so the record needs no input of its own to
    name it. Until 2026-12-12 the record stated neither.

    Round 8, S2: until 2026-12-08 the record stated only the second, as "κ", so a record could
    read κ < 0.6 beside a §6.9.3 verdict §10 let stand on the lock's κ.
    """

    def entry(events: int, kappa: Callable[[], Fraction]) -> dict[str, Any]:
        # κ is exact (round 10, I4); the record reports it as a float and decides nothing on it.
        try:
            return {"events": events, "kappa": float(kappa()), "undefined": None}
        except ValueError as undefined:
            return {"events": events, "kappa": None, "undefined": str(undefined)}

    def alike(sheet: Mapping[int, str], copy: int, read_by: int) -> bool | None:
        if copy not in sheet or read_by not in sheet:
            return None
        return sheet[copy] == sheet[read_by]

    tuning_set = entry(len(tuning), lambda: tuning_kappa(first, second, tuning))
    tuning_set["read_once"] = [
        {
            "event": r["event"],
            "read_by": r["read_by"],
            "coded_alike": {
                "first": alike(first, r["event"], r["read_by"]),
                "second": alike(second, r["event"], r["read_by"]),
            },
        }
        for r in read_once
    ]
    return {
        "tuning_set": tuning_set,
        "all_coded": entry(len(first), lambda: cohens_kappa(first, second)),
        "second_rater": {"model": SECOND_RATER_MODEL, "limit": SECOND_RATER_LIMIT},
    }


def phase5_record_failures(
    doc: Mapping[str, Any],
    *,
    synthetic_stand_in: bool,
    phase1_verdict: Mapping[str, Any] | None,
    span: Mapping[str, str],
    registry_sha256: str,
    config: Phase5Config,
) -> list[str]:
    """Return every reason ``doc`` is not the Phase-5 record of the run this one rebuilds.

    The supplementaries' checks, read the same way
    (:func:`gcpsig.supervised.supplementaries_run.phase5_record_failures`): its **kind**, the
    **Phase-1 verdict** its hold released it on, its **span**, its **registry**, its
    **configuration** and a real run's **import manifest**, and its events and period-rule events
    lists of event ids; and its primary reading's **carrier** a rule, which §6.9.9 reads, or
    ``None``, where neither of Phase 5's readings ran (amendment 2026-12-07, second entry): §6.9.9
    then has no reading (:data:`NO_PHASE5_READING`) and §6.9.1–§6.9.4, which read nothing of
    Phase 5, run as usual (the owner's decision of 2026-12-10 on review round 3's I1, amendment
    2026-12-10, second entry). A record with no ``carrier`` field, or any other value, is refused.
    The events are held to Phase 5's matches and blocks once the driver rebuilds them
    (:func:`gcpsig.supervised.supplementaries_run.refuse_other_period_events`,
    :func:`~gcpsig.supervised.supplementaries_run.refuse_other_events`). Until 2026-12-08 this
    was a copy of those checks without the events (round 8, C4, R2). Until 2026-12-10 it refused
    a carrier ``None`` too, so with neither Phase-5 reading run no battery record could be written,
    and a base Outcome 12 went unattributed (round 3, I1).
    """
    failures = sr.phase5_record_failures(
        doc,
        synthetic_stand_in=synthetic_stand_in,
        phase1_verdict=phase1_verdict,
        span=span,
        registry_sha256=registry_sha256,
        config=config,
    )
    try:
        carrier = doc["primary"]["reading"]["carrier"]
    except (KeyError, TypeError) as unreadable:
        failures.append(f"the Phase-5 record's carrying reading cannot be read: {unreadable!r}")
    else:
        if carrier is not None and carrier not in ("central", "period"):
            failures.append(f"the Phase-5 record's carrier {carrier!r} is neither rule nor none")
    return failures


def read_phase5_carrier(
    path: Path,
    *,
    synthetic_stand_in: bool,
    phase1_verdict: Mapping[str, Any] | None,
    span: Mapping[str, str],
    registry_sha256: str,
    config: Phase5Config,
) -> sr.Phase5Carrier:
    """Read the Phase-5 record's carrier and events, refusing a record that is not this run's.

    The supplementaries' reading of the record
    (:class:`gcpsig.supervised.supplementaries_run.Phase5Carrier`), its carrier a rule, or
    ``None`` where neither of Phase 5's readings ran (:func:`phase5_record_failures`).

    Raises
    ------
    gcpsig.supervised.supplementaries_run.Phase5RecordRefused
        If the file cannot be read as JSON, or :func:`phase5_record_failures` finds anything.
    """
    try:
        data = Path(path).read_bytes()
        doc = json.loads(data)
    except (OSError, ValueError) as unreadable:
        raise sr.Phase5RecordRefused([f"the Phase-5 record cannot be read: {unreadable}"]) from None
    if not isinstance(doc, dict):
        raise sr.Phase5RecordRefused([f"the Phase-5 record {path} is not a JSON object"])
    failures = phase5_record_failures(
        doc,
        synthetic_stand_in=synthetic_stand_in,
        phase1_verdict=phase1_verdict,
        span=span,
        registry_sha256=registry_sha256,
        config=config,
    )
    if failures:
        raise sr.Phase5RecordRefused(failures)
    return sr._phase5_carrier(
        doc, path=str(Path(path).resolve()), sha256=hashlib.sha256(data).hexdigest()
    )


def mask_family_excesses(
    carrier: str | None,
    prepared: PreparedPhase5,
    window_of: mf.WindowSource,
    family_of: FamilyOf,
) -> mf.PairExcesses:
    """Return §6.9.9's pair excesses on the windows of the Phase-5 reading that carried.

    :func:`gcpsig.alternatives.mask_family.carrying_excesses`' reading, with only the carrying
    rule's windows built: Phase 5's central windows and their own baselines
    (:func:`gcpsig.network.inputs.central_windows` on its matches), or the period rule's kept
    tiles against their shadows. A Phase 5 with no carrier has no windows to read, and the driver
    does not call this for it (:func:`mask_unread`).

    Raises
    ------
    ValueError
        If ``carrier`` is neither rule.
    """
    if carrier == "central":
        central = central_windows(None, prepared.matched, window_of=window_of)
        return mf.central_excesses(central, family_of)
    if carrier == "period":
        return mf.period_excesses(prepared.period, window_of, family_of)
    raise ValueError(f"Phase 5's carrier is 'central' or 'period'; got {carrier!r}")


def mask_family_entry(
    excesses: mf.PairExcesses,
    *,
    surviving_tests: Sequence[str],
    seed: int,
    exploratory_reason: str | None,
    auxiliary: str | None,
    phase5_carrier: str | None,
) -> dict[str, Any]:
    """Return §6.9.9's entry: its verdict as attribution's ``MaskFamily`` value, tier and p.

    The test is read at B = 10,000 in every case. A §6.9.9 K demoted reads ``demoted``, its result
    kept beside the reason. Where no event holds a read pair of one class the statistic is
    undefined, and the entry reads ``demoted`` too, with the reason: §6.9.9 not evaluable, so a base
    Outcome 8 is reported under §7.5 by §7.7 rule 4, with no claim that it survived §6.9.9
    (:data:`UNDEFINED_READING`). Where the egg-host file failed (``auxiliary``, §10's reason) the
    test is not run, since no egg is read in a family, and the entry reads ``demoted``. Where
    Phase 5 has no carrying reading (``phase5_carrier`` ``None``: neither of its readings ran),
    §6.9.9 has no windows, and its entry is that same entry, with :data:`NO_PHASE5_READING` for its
    reason (amendment 2026-12-10, second entry). Every reason that applies is given.

    ``pairs_left_out`` is the number of pairs the windows left out for an egg of zero variance
    (§6.9.9, amendment 2026-12-06, eighth entry; :class:`gcpsig.alternatives.mask_family.PairExcesses`),
    ``None`` where no window was read, because the egg-host file failed or Phase 5 has no carrier.
    """
    if mask_unread(auxiliary=auxiliary, phase5_carrier=phase5_carrier):
        return {
            "section": MASK_SECTION,
            "verdict": MaskFamily.DEMOTED.value,
            "demoted": mask_demotion_reason(
                surviving_tests=surviving_tests,
                auxiliary=auxiliary,
                undefined=False,
                phase5_carrier=phase5_carrier,
            ),
            "undefined": None,
            "n_events": None,
            "pairs_left_out": None,
        }
    try:
        result = mf.run_mask_family_test(
            excesses.blocks,
            seed=seed,
            n_permutations=B_PREREG,
            exploratory_reason=exploratory_reason,
        )
    except ValueError as undefined:
        return {
            "section": MASK_SECTION,
            "verdict": MaskFamily.DEMOTED.value,
            "demoted": mask_demotion_reason(
                surviving_tests=surviving_tests,
                auxiliary=None,
                undefined=True,
                phase5_carrier=phase5_carrier,
            ),
            "undefined": str(undefined),
            "n_events": len(excesses.blocks),
            "pairs_left_out": int(excesses.pairs_left_out),
        }
    demoted = mask_demotion_reason(
        surviving_tests=surviving_tests,
        auxiliary=None,
        undefined=False,
        phase5_carrier=phase5_carrier,
    )
    return {
        "section": MASK_SECTION,
        "verdict": MaskFamily.DEMOTED.value if demoted else result.verdict.value,
        "demoted": demoted,
        "undefined": None,
        "sign_tier": result.sign_tier,
        "p": result.p_value,
        "result": {**asdict(result), "verdict": result.verdict.value},
        "pairs_left_out": int(excesses.pairs_left_out),
    }


def stratum_composition(
    events: Sequence[HeadlineEvent], coding: Mapping[int, str]
) -> dict[str, dict[str, int]]:
    """Return each §6.9.5 stratum's event-category composition, by category.

    §6.9.5 reports it "to expose the §6.9.3 confound". The strata are the stratification's own:
    weekday and weekend, and each weekday, by the event window's UTC start
    (:func:`gcpsig.alternatives.day_of_week._weekday_index`).
    """
    day = [dow._weekday_index(e.window) for e in events]

    def count(keep: Callable[[int], bool]) -> dict[str, int]:
        tally = Counter(coding[e.event_id] for e, d in zip(events, day, strict=True) if keep(d))
        return dict(sorted(tally.items()))

    composition = {"weekday": count(lambda d: d < 5), "weekend": count(lambda d: d >= 5)}
    for index, name in enumerate(dow._WEEKDAY_NAMES):
        composition[name] = count(index.__eq__)
    return composition


def exploratory_entries(
    events: Sequence[HeadlineEvent],
    *,
    coding: Mapping[int, str],
    coding_unread: str | None,
    c_phi: float,
    seeds: Mapping[str, int],
) -> dict[str, dict[str, Any]]:
    """Return §6.9.5's and §6.9.6's entries, each read on the headline windows.

    §6.9.5 runs :func:`gcpsig.alternatives.day_of_week.run_day_of_week_analysis` under both
    schemes, at the headline depth and the locked c, each stratum's composition beside it;
    §6.9.6 runs :func:`gcpsig.alternatives.spectral_band.run_spectral_band_analysis` on the event
    windows against their matched baselines, pooled, at the provisional bands it reports. Both
    bootstraps draw 10,000 resamples (:data:`B_DAY_OF_WEEK`, :data:`B_SPECTRAL`). A section its
    function refuses (no events, or a window with no power outside DC) carries the reason and no
    result: §6.9.6 has such a window excluded deliberately and reported, never dropped. Where no coding is read (``coding_unread``, why) the
    composition is ``None`` beside the reason, not every event ``unclassifiable``.
    """
    windows = [e.window for e in events]
    groups = [list(e.baselines) for e in events]
    entries: dict[str, dict[str, Any]] = {}
    try:
        schemes = {
            scheme: dow.run_day_of_week_analysis(
                windows,
                groups,
                depth=HEADLINE_DEPTH,
                c_phi=c_phi,
                scheme=scheme,
                n_boot=B_DAY_OF_WEEK,
                seed=seeds["day_of_week"],
            )
            for scheme in DAY_OF_WEEK_SCHEMES
        }
    except ValueError as refused:
        entries["§6.9.5"] = {"reading": EXPLORATORY_READING, "refused": str(refused)}
    else:
        entries["§6.9.5"] = {
            "reading": EXPLORATORY_READING,
            "refused": None,
            "schemes": {name: asdict(result) for name, result in schemes.items()},
            "composition": None if coding_unread else stratum_composition(events, coding),
            "composition_unread": coding_unread,
        }
    try:
        spectral = sb.run_spectral_band_analysis(
            windows,
            [w for group in groups for w in group],
            n_boot=B_SPECTRAL,
            seed=seeds["spectral"],
        )
    except ValueError as refused:
        entries["§6.9.6"] = {"reading": EXPLORATORY_READING, "refused": str(refused)}
    else:
        entries["§6.9.6"] = {
            "reading": EXPLORATORY_READING,
            "refused": None,
            "result": asdict(spectral),
        }
    return entries


def battery_body(
    evaluation: Mapping[str, Any],
    *,
    carrier: str,
    carrying_half: str,
    phase3_record: Mapping[str, str],
    phase5_record: Mapping[str, str | None],
    mask_family: Mapping[str, Any],
    exploratory: Mapping[str, Any],
    registered: Mapping[str, Any],
    inputs: Mapping[str, Any],
    auxiliary: Mapping[str, str],
) -> dict[str, Any]:
    """Return the record's body: the agreed entries, the evaluation, its ties and K's echo.

    ``auxiliary`` holds the primary tests a failed auxiliary dataset demoted, each with §10's
    reason (:func:`gcpsig.alternatives.auxiliary.demotions`).

    ``mask_family`` is §6.9.9's entry (:func:`mask_family_entry`), read on the reading the
    Phase-5 record (``phase5_record``) names; ``exploratory`` holds §6.9.5's and §6.9.6's
    (:func:`exploratory_entries`).

    ``registered`` holds K's battery keys as locked (``minimums``, ``surviving_tests``,
    ``fallback_adopted``, ``joint_false_positive_rate``) and ``c_phi``.

    The evaluation is recorded without its ``attribution`` and the ``attributable_fraction`` read
    under it (:data:`CALIBRATION_ONLY`): :mod:`~gcpsig.alternatives.battery_eval` reads §7.7's
    rules against a strong confirmation, the calibration's question. On the archive the base
    outcome, and with it the level, the rules' reading and whether §7.7's fraction is estimable, is
    the composer's. The residual and fraction themselves, which read §6.9.2's fit alone, are kept.
    """
    return {
        "schema_version": SCHEMA_VERSION,
        "control_id": CONTROL_ID,
        "reading": {"carrier": carrier, "carrying_half": carrying_half},
        "phase3_record": dict(phase3_record),
        "phase5_record": dict(phase5_record),
        "registered": dict(registered),
        "primary": primary_entries(
            evaluation,
            surviving_tests=registered["surviving_tests"],
            fallback_adopted=registered["fallback_adopted"],
            minimums=registered["minimums"],
            auxiliary=auxiliary,
        ),
        "mask_family": dict(mask_family),
        "exploratory": dict(exploratory),
        "evaluation": {k: v for k, v in evaluation.items() if k not in CALIBRATION_ONLY},
        "inputs": dict(inputs),
        "not_run": dict(NOT_RUN),
    }


def write_battery_record(
    body: Mapping[str, Any], path: Path, *, root_seed: int, exploratory_reason: str | None
) -> dict[str, Any]:
    """Write the record once, under the provenance the other run records carry; return it.

    The provenance is the import manifest
    (:func:`gcpsig.controls.runners._verdict.import_manifest`), the root seed, the streams and
    the run's exploratory reason. A run that is not exploratory refuses a tree the manifest does
    not call clean, since such a record could not be tied to R.

    Raises
    ------
    RuntimeError
        If the tree is not clean and the run is not exploratory.
    FileExistsError
        If ``path`` exists.
    """
    from gcpsig.controls.runners._verdict import import_manifest

    manifest = import_manifest()
    if not manifest.get("clean") and exploratory_reason is None:
        raise RuntimeError("the code tree is not clean, so the record cannot be tied to R")
    doc = {
        **body,
        "provenance": {
            "import_manifest": manifest,
            "root_seed": root_seed,
            "streams": dict(STREAMS),
            "exploratory_reason": exploratory_reason,
        },
    }
    with open(path, "x", encoding="utf-8") as handle:
        json.dump(doc, handle, indent=2, sort_keys=True)
    return doc
