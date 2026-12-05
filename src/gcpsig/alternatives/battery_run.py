r"""§6.9's primary battery on the main set after lock: §6.9.1–§6.9.4 on Test A's carrying reading.

What this is
------------
The archive half of the one battery (the owner's decision of 2026-12-05): the cleaned archive's
windows handed to :mod:`gcpsig.alternatives.battery_eval`, the same evaluation §9.4's lock-in run
calibrated, at the minimums K locked. The driver, ``scripts/study1_battery_run.py``, admits the run
(the Phase-1 hold), reads the carrying reading from the Phase-3 record and K's battery keys, and
writes the record the main-set outcome composer applies §7.7's overlay from.

- :func:`central_battery_data`: Test A's central windows at the headline T and their matched
  baselines, from :func:`gcpsig.supervised.phase3.driver.prepare_phase3`'s headline matches, each
  built as the primary contrast builds it (:func:`gcpsig.paths.window.build_window` on the cleaned
  archive, §4.2's unsynchronised eggs read as absent).
- :func:`period_accumulator`: the period rule's kept tiles and their five shadow schedules, from
  the same prepare's blocks, each tile so built and read by
  :func:`gcpsig.alternatives.period_battery.read_tile`.
- :func:`run_primary`: the carrying reading's battery, §6.9.4 decided by production's
  :func:`gcpsig.alternatives.timing_archive.run_timing_archive_test` on the central reading (the
  calibration decides on the shortcut that equals its ``joint_linear_p``).
- :func:`primary_entries`: each primary test in the record's agreed form: its verdict at each level
  the composer may read (α, and α/4 where the fallback is adopted), its statistic, and apart, the
  reason it is underpowered or demoted. The base outcome, and so the level, is the composer's
  (:func:`gcpsig.alternatives.attribution.per_test_alpha`).

References
----------
- ``docs/pre_registration.md`` §6.9.1–§6.9.4, §7.7, §9.4, §10, §5.3 (the carrying reading).
- ``docs/amendments.md`` 2026-11-26 (second entry: the battery stratifies the carrying reading),
  2026-11-30 (second entry), 2026-12-04.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, Final

import numpy as np

import gcpsig.alternatives.battery_eval as be
import gcpsig.alternatives.population_density as pd_
import gcpsig.alternatives.timing_archive as ta
from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS
from gcpsig.alternatives import period_battery as pb
from gcpsig.alternatives.attribution import Coordinate
from gcpsig.alternatives.device_family import FAMILIES
from gcpsig.alternatives.egghosts import EggSite
from gcpsig.alternatives.event_category import UNCLASSIFIABLE, reconcile
from gcpsig.config import RNG_SEED
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.paths.signature import HEADLINE_DEPTH
from gcpsig.paths.window import Window, build_window
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised.phase3.driver import PreparedPhase3
from gcpsig.supervised.phase3.period import PERIOD_DEPTH, PeriodBlocks

#: The primary tests of §6.9.1–§6.9.4 by the name a battery record reads them under, in section order.
SECTIONS: Final[dict[str, str]] = {
    "device_family": "§6.9.1",
    "population_density": "§6.9.2",
    "event_category": "§6.9.3",
    "timing_archive": "§6.9.4",
}
#: The bootstrap draws of §6.9.1's and §6.9.3's paired bootstrap, and §6.9.4's permutations.
N_BOOT: Final[int] = 10_000
B_TIMING: Final[int] = 10_000
#: The record's name in the run's output directory, and its layout's version.
RECORD_FILE: Final[str] = "battery_record.json"
SCHEMA_VERSION: Final[int] = 1
CONTROL_ID: Final[str] = "§6.9 battery (archive)"
#: The run's seeds, each drawn from the root seed on its own stream: the stratified tests' paired
#: bootstrap, and §6.9.4's permutations.
STREAMS: Final[dict[str, int]] = {"boot": 6_951, "timing": 6_952}
#: What the record says of a section this run does not read yet.
NOT_RUN: Final[dict[str, str]] = {
    "§6.9.9": "not run by this build: §6.9.9 reads Phase 5's carrying reading, wired next",
    "§6.9.5": "not run by this build: §6.9.5's descriptive stratification, wired next",
    "§6.9.6": "not run by this build: §6.9.6's descriptive spectral comparison, wired next",
}

FamilyOf = Callable[[int, datetime], str]
SiteOf = Callable[[int, datetime], EggSite | None]


def _window(processed_dir: Path, start: datetime, seconds: int) -> Window:
    return build_window(processed_dir, start, seconds, excluded_eggs=UNSYNCHRONISED_EGGS)


def central_battery_data(
    processed_dir: Path | str,
    prepared: PreparedPhase3,
    family_of: FamilyOf,
    *,
    min_family_eggs: int,
) -> be.BatteryData:
    """Return the central reading's battery data: each headline event and its matched baselines."""
    directory = Path(processed_dir)
    data = be.new_battery_data()
    for planned, match in prepared.headline_matched:
        event = _window(directory, planned.t_start, planned.duration_seconds)
        baselines = [_window(directory, s, match.duration_seconds) for s in match.baselines]
        be.add_event(
            data,
            planned.event_id,
            planned.t_start,
            event,
            baselines,
            family_of,
            tau=SUBPATH_TAU_HEADLINE,
            depth=HEADLINE_DEPTH,
            min_family_eggs=min_family_eggs,
        )
    return data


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


def production_timing_p(seed: int) -> Callable[[be.BatteryData], float]:
    """Return §6.9.4's deciding p as production computes it on a set's archive windows."""

    def p(data: be.BatteryData) -> float:
        result = ta.run_timing_archive_test(
            data.artefact_events, data.artefact_baselines, B=B_TIMING, seed=seed
        )
        return float(result.joint_linear_p)

    return p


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
) -> dict[str, Any]:
    """Return the carrying reading's battery record (:mod:`gcpsig.alternatives.battery_eval`).

    Raises
    ------
    ValueError
        If ``carrier`` is neither rule, or its reading's data was not given.
    """
    if carrier == "central":
        if central is None:
            raise ValueError("the central reading carried, and its data was not given")
        return be.evaluate_central(
            central,
            coding=coding,
            site_of=site_of,
            log_population=log_pop,
            c_phi=c_phi,
            boot_seed=seeds["boot"],
            timing_p=production_timing_p(seeds["timing"]),
            depth=HEADLINE_DEPTH,
            n_boot=N_BOOT,
            minimums=minimums,
        )
    if carrier == "period":
        if period is None:
            raise ValueError("the period rule carried, and its accumulated blocks were not given")
        return be.evaluate_period(
            period,
            coding=coding,
            log_population=log_pop,
            c_phi=c_phi,
            boot_seed=seeds["boot"],
            timing_seed=seeds["timing"],
            half=half,
            depth=PERIOD_DEPTH,
            n_boot=N_BOOT,
            b_timing=B_TIMING,
            minimums=minimums,
        )
    raise ValueError(f"the carrier {carrier!r} is neither rule")


def _value(verdict: str) -> str:
    """Return a verdict as attribution's ``Coordinate`` value, refusing any other."""
    return Coordinate(verdict).value


def primary_entries(
    record: Mapping[str, Any],
    *,
    surviving_tests: Sequence[str],
    fallback_adopted: bool,
    minimums: Mapping[str, int],
) -> dict[str, dict[str, Any]]:
    """Return each primary test's entry in the battery record's agreed form.

    A test K demoted (§9.4: not among ``surviving_tests``) carries no verdict, and its reason. Every
    other carries its verdict at α, and at α/4 where the fallback is adopted, as attribution's
    ``Coordinate`` values; one ``underpowered`` at α carries the minimums it fell short of, apart.
    """
    keys = [str(be.LEVELS[0]), *([str(be.LEVELS[1])] if fallback_adopted else [])]
    statistics = {
        "device_family": record.get("device_family_mmd2"),
        "population_density": record.get("population_slope"),
        "event_category": record.get("event_category_mmd2"),
        "timing_archive": record.get("timing_p"),
    }
    out: dict[str, dict[str, Any]] = {}
    for test, section in SECTIONS.items():
        if section not in surviving_tests:
            out[test] = {
                "section": section,
                "verdicts": None,
                "demoted": "§9.4: not among K's surviving tests (registered.yaml battery)",
            }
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
    first_given: bool, second_given: bool, *, surviving_tests: Sequence[str]
) -> str | None:
    """Return why the raters' codings given cannot be read, before any archive file is; or ``None``.

    §6.9.3's coding is two raters' (both or neither), and §6.9.3 is read without one only where K
    demoted it.
    """
    if first_given != second_given:
        return "§6.9.3's coding is two raters': one was given without the other"
    if not first_given and SECTIONS["event_category"] in surviving_tests:
        return "§6.9.3 survives K's power calibration, and no coding was given"
    return None


def locked_coding(
    first: Mapping[int, str] | None,
    second: Mapping[int, str] | None,
    event_ids: Iterable[int],
    *,
    surviving_tests: Sequence[str],
) -> tuple[dict[int, str], str | None]:
    """Return the coding the run reads and, where there is none to read, why.

    The two raters' codings, reconciled (:func:`gcpsig.alternatives.event_category.reconcile`).
    Without them (§6.9.3 demoted, :func:`coding_refusal`), every event is read ``unclassifiable``,
    §6.9.3's pre-specified default.

    Raises
    ------
    ValueError
        If :func:`coding_refusal` refuses the codings given, or the coding leaves out an event of
        the carrying reading.
    """
    refusal = coding_refusal(first is not None, second is not None, surviving_tests=surviving_tests)
    if refusal is not None:
        raise ValueError(refusal)
    events = sorted(set(event_ids))
    if first is None or second is None:
        return dict.fromkeys(events, UNCLASSIFIABLE), "no coding: §6.9.3 is demoted by K"
    coding = reconcile(first, second)
    uncoded = [e for e in events if e not in coding]
    if uncoded:
        raise ValueError(f"the coding leaves out events {uncoded[:5]} of the carrying reading")
    return coding, None


def battery_body(
    evaluation: Mapping[str, Any],
    *,
    carrier: str,
    carrying_half: str,
    phase3_record: Mapping[str, str],
    registered: Mapping[str, Any],
    inputs: Mapping[str, Any],
) -> dict[str, Any]:
    """Return the record's body: the agreed entries, the evaluation, its ties and K's echo.

    ``registered`` holds K's battery keys as locked (``minimums``, ``surviving_tests``,
    ``fallback_adopted``, ``joint_false_positive_rate``) and ``c_phi``.

    The evaluation is recorded without its ``attribution``: :mod:`~gcpsig.alternatives.battery_eval`
    reads §7.7's rules against a strong confirmation, the calibration's question. On the archive
    the base outcome, and with it the level and the rules' reading, is the composer's.
    """
    return {
        "schema_version": SCHEMA_VERSION,
        "control_id": CONTROL_ID,
        "reading": {"carrier": carrier, "carrying_half": carrying_half},
        "phase3_record": dict(phase3_record),
        "registered": dict(registered),
        "primary": primary_entries(
            evaluation,
            surviving_tests=registered["surviving_tests"],
            fallback_adopted=registered["fallback_adopted"],
            minimums=registered["minimums"],
        ),
        "evaluation": {k: v for k, v in evaluation.items() if k != "attribution"},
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
