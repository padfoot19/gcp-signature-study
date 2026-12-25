r"""Run §6.9's primary battery on the cleaned archive after the Phase-3 run, and write its record.

Why this exists
---------------
§7.7 overlays the primary battery's verdicts on the base outcome, and §9.4 calibrated that battery
at the main set's geometry: the same evaluation
(:mod:`gcpsig.alternatives.battery_eval`), at minimums and a level K locked. This job runs it on
the archive (:mod:`gcpsig.alternatives.battery_run`): Test A's carrying reading (amendment
2026-11-26, second entry), its windows rebuilt from the archive through production's prepare, and
§6.9.1–§6.9.4 read on them at K's minimums, each at α and, under §7.7's fallback, at α/4; and
§6.9.9, the coordinate a base Outcome 8 is attributed by, on Phase 5's carrying reading, its
windows rebuilt through Phase 5's own prepare. Beside them, descriptive and deciding nothing,
§6.9.5's day-of-week stratification and §6.9.6's band-share comparison on Test A's headline windows,
and where the central rule carries, §6.9.1's and §6.9.3's strata at L = 4 and L = 6 on the same
windows (:func:`gcpsig.alternatives.battery_run.central_facet_data`; amendment 2026-12-08,
twenty-eighth entry).
The main-set outcome composer applies §7.7's overlay from the record.

It runs after K and after Phase 3's ``record`` step, from a clone pinned at the registration
commit R, reading K's ``configs/registered.yaml`` (``--registered``, the repository's own by
default): c, the battery's minimums, its surviving tests and whether the fallback is adopted. It
reads the Phase-3 record (``--phase3-record``) for the rule that carried Test A, and refuses one
that is not the same kind of run, released on the same Phase-1 verdict at the same commit, on the
same span, registry and registered values, with the same period-rule events
(:func:`gcpsig.supervised.supplementaries_run.read_carrying_reading`). It reads the Phase-5 record
(``--phase5-record``) for the rule that carried Phase 5, under the same checks against Phase 5's
registered values, as the supplementaries read it
(:func:`gcpsig.alternatives.battery_run.read_phase5_carrier`), and holds its events and
period-rule events to Phase 5's matches and blocks rebuilt here before any window is read
(:func:`gcpsig.supervised.supplementaries_run.refuse_other_period_events`,
:func:`~gcpsig.supervised.supplementaries_run.refuse_other_events`; until 2026-12-08 the run read
neither, round 8, C4). A Phase-5 record with neither reading run names no carrier: §6.9.9 then has
no windows and its entry reads no reading (:data:`gcpsig.alternatives.battery_run.
NO_PHASE5_READING`), with no excess built, and §6.9.1–§6.9.4 run as usual (the owner's decision of
2026-12-10 on review round 3's I1, amendment 2026-12-10, second entry; until then such a record was
refused, and no battery record could be written). The battery's network stratum is the contrast Test
A decided on, and a run whose network statistic is not the Phase-3 record's is refused before its
record is written: where the central rule carried, its MMD²
(:func:`gcpsig.alternatives.battery_run.network_tie_failure`; round 8, R4), and where the period
rule carried, its carrying half's statistic
(:func:`gcpsig.alternatives.battery_run.period_network_tie_failure`; round 9).

Its other inputs are §11's locked auxiliary datasets, each checked against the SHA-256 frozen for
it at R (``--auxiliary-manifest``, by default ``configs/auxiliary_manifest.yaml``;
:mod:`gcpsig.alternatives.auxiliary`) before it is read:

- ``--egghosts``: the locked egg-host file (``data/auxiliary/egghosts_locked.csv``), §6.9.1's and
  §6.9.9's families and §6.9.2's sites;
- ``--raster``: the GPW population raster, §6.9.2's;
- ``--coding-locked``, ``--coding-first``, ``--coding-second``: §6.9.3's locked coding
  (``data/auxiliary/event_category_locked.csv``) and the two raters' returned sheets it reconciles,
  from which κ is reported. All three or none; none only where no coding is frozen or K demoted
  §6.9.3.

A dataset that fails its check is not read, and §10 demotes the tests that read it and no other
(the owner's decision of 2026-12-05); the run goes on. Each check is in the record.

Reading a day of the archive before lock-in is RNG contact (``CLAUDE.md``): this is run on the main
set only after K.

The Phase-1 hold
----------------
As the supplementaries' job (``scripts/study1_supplementaries_run.py``): ``--real`` names its
commit and its Phase-1 verdict and is refused before it reads any archive file unless the verdict
releases it (exit 3), and released, its archive (``--processed``) must be the cleaning that verdict
reproduced on, by its record's sha256
(:func:`gcpsig.acquisition.phase1_run.read_released_cleaning`, 2026-12-06): another cleaning, or
none, is refused before the archive is read, exiting 1, and nothing is written.
``--synthetic-stand-in`` is a dry run on a synthetic archive and takes no verdict and reads no
record. Before the record is written a real run checks nothing moved while it ran.

The era check
-------------
§10 adopts §7.8-D2's era-augmented match, once any epoch fails, "in every §4.5 match the main-set
analyses make" (amendment 2026-12-06, fourth entry), and this job rebuilds two: Phase 3's
(``prepare_phase3``, whose matches §6.9.1–§6.9.6 read) and Phase 5's (``prepare_phase5``, §6.9.9's).
So a real run names the era check's verdict (``--era-verdict``, ``scripts/study1_era_check.py``'s),
as Phase 3's and Phase 5's do, and is held by the same admission
(:func:`gcpsig.controls.era_freeze.admit_era_verdict`, at K's c and E), after the Phase-1 hold and
the cleaning's check and before any archive file is read: a missing or invalid verdict exits 3.
Released on a verdict that adopts the era match, both rebuilds are matched within each event's
frozen epoch. The record names the verdict, the freeze and the decision (``era_check``, ``None``
for a dry run), and the main-set composer refuses one that is not the Phase-3 record's
(:func:`gcpsig.supervised.main_set_outcome.era_tie_failures`). A dry run takes no era verdict
(given one, it is refused, exiting 1) and runs §4.5's match. The period rule's shadow tiles are not
a §4.5 match and are unchanged.

Usage::

    python scripts/study1_battery_run.py --processed DIR --registry FILE \
        --phase3-record P3OUT/phase3_record.json --phase5-record P5OUT/phase5_record.json \
        --egghosts EGGHOSTS.csv --raster GPW.tif --coding-locked LOCKED.csv \
        --coding-first FIRST.csv --coding-second SECOND.csv --out OUT \
        --real --phase1-verdict P1OUT/phase1_reproduction.json --era-verdict ERA/era_check.json

``--workers N`` is the processes the registered functions are called on
(:mod:`gcpsig.alternatives.many_core`): the record is the same at any N.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from collections.abc import Sequence
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any

import rasterio

import gcpsig.alternatives.auxiliary as aux
import gcpsig.alternatives.battery_run as br
import gcpsig.alternatives.egghosts as eh
import gcpsig.alternatives.mask_family as mf
import gcpsig.alternatives.population_density as pd_
from gcpsig.acquisition.phase1_run import Phase1HoldError, read_released_cleaning
from gcpsig.acquisition.registry import load_event_registry
from gcpsig.alternatives.event_category import read_coding_sheet
from gcpsig.alternatives.many_core import EggHosts, on_many_cores
from gcpsig.config import MAIN_SET
from gcpsig.controls.era_freeze import (
    EraCheckHoldError,
    EraDecision,
    admit_era_verdict,
    committed_freeze,
)
from gcpsig.controls.runners._verdict import start_state, unmoved
from gcpsig.eventset.index import build_archive_index
from gcpsig.many_core import ManyCore
from gcpsig.network.many_core import ArchiveWindows, prepare_ahead
from gcpsig.network.phase5_run import Phase5Config, prepare_phase5, window_source
from gcpsig.registered import (
    DEFAULT_REGISTERED_PATH,
    RegisteredValues,
    RegisteredValuesError,
    load_registered,
)
from gcpsig.supervised import supplementaries_run as sr
from gcpsig.supervised.phase3.driver import admit_archive_run, prepare_phase3
from gcpsig.supervised.phase3.many_core import (
    index_by_year,
    phase3_pool,
    prepare_on_many_cores,
)
from gcpsig.supervised.phase3.run import Phase3Config

#: The exit of a run the Phase-1 hold or the era check's hold refuses, apart from every other
#: refusal's 1, as the Phase-3 and Phase-5 jobs have it.
ORDER_REFUSED = 3
_REPO = Path(__file__).resolve().parents[1]


def _admit(
    args: argparse.Namespace, registered: RegisteredValues
) -> tuple[str | None, dict[str, Any] | None, dict[str, Any] | None, EraDecision | None]:
    """Pass the Phase-1 hold and the era check's before any archive file is read.

    Released, a real run's archive must be the cleaning the verdict reproduced on, by its record's
    sha256 (:func:`gcpsig.acquisition.phase1_run.read_released_cleaning`; any other exits 1). It is
    then released by the era check's verdict, as Phase 3's and Phase 5's real runs are
    (:func:`gcpsig.controls.era_freeze.admit_era_verdict`, at K's c and E from ``registered``),
    fail closed: a missing or invalid one holds the run, exiting 3. A dry run takes neither verdict
    and reads no record, and the last three are ``None``; given an era verdict it is refused,
    exiting 1.
    """
    stand_in = bool(args.synthetic_stand_in)
    commit: str | None = None
    if not stand_in:
        try:
            commit = start_state(Path(__file__))
        except RuntimeError as exc:
            raise SystemExit(f"FATAL: {exc}") from None
    verdict = Path(args.phase1_verdict) if args.phase1_verdict else None
    try:
        hold = admit_archive_run(verdict, synthetic_stand_in=stand_in, git_head=commit)
    except Phase1HoldError as held:
        print(f"refused by the Phase-1 hold: {held}", file=sys.stderr)
        raise SystemExit(ORDER_REFUSED) from None
    except ValueError as refused:
        raise SystemExit(f"refused: {refused}") from None
    if stand_in:
        if args.era_verdict is not None:
            raise SystemExit("refused: a dry run takes no era verdict; it runs §4.5's match")
        return commit, hold, None, None
    assert commit is not None and hold is not None
    # The archive is the cleaning the releasing verdict reproduced on, by its record's sha256, as
    # Phases 3 and 5 read theirs; the record carries it by arm, as theirs do (2026-12-06).
    try:
        cleaning = read_released_cleaning(Path(args.processed), git_head=commit, phase1_seen=hold)
    except (OSError, ValueError) as refused:
        raise SystemExit(f"refused: the archive's cleaning: {refused}") from None
    # The era check's hold, as Phase 3's and Phase 5's (§7.8-D2, §10; amendment 2026-12-06,
    # fourth entry): this job rebuilds both phases' §4.5 matches.
    try:
        era = admit_era_verdict(
            Path(args.era_verdict) if args.era_verdict else None,
            freeze_bytes_committed=committed_freeze(_REPO),
            git_head=commit,
            processed_dir=args.processed,
            c_phi=registered.c_phi,
            epoch_count=registered.era_check.epoch_count,
        )
    except (EraCheckHoldError, FileNotFoundError) as held:
        print(f"refused by the era check's hold (§7.8-D2): {held}", file=sys.stderr)
        raise SystemExit(ORDER_REFUSED) from None
    return commit, hold, {"primary": cleaning}, era


def _seen(path: Path) -> dict[str, str]:
    """Return a file read, by its resolved path and sha256."""
    return {
        "path": str(Path(path).resolve()),
        "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Run the primary battery on the carrying reading and write its record."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--processed", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--phase3-record", type=Path, required=True)
    parser.add_argument("--phase5-record", type=Path, required=True)
    parser.add_argument("--egghosts", type=Path, required=True)
    parser.add_argument("--raster", type=Path, required=True)
    parser.add_argument("--coding-locked", type=Path, default=None)
    parser.add_argument("--coding-first", type=Path, default=None)
    parser.add_argument("--coding-second", type=Path, default=None)
    parser.add_argument("--first", default=MAIN_SET[0].isoformat())
    parser.add_argument("--last", default=MAIN_SET[1].isoformat())
    parser.add_argument("--registered", type=Path, default=DEFAULT_REGISTERED_PATH)
    parser.add_argument("--auxiliary-manifest", type=Path, default=aux.DEFAULT_MANIFEST_PATH)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="processes to call the registered functions on; the record is the same at any",
    )
    kind = parser.add_mutually_exclusive_group(required=True)
    kind.add_argument("--real", action="store_true", help="the cleaned archive, after K")
    kind.add_argument("--synthetic-stand-in", action="store_true", help="a dry run")
    parser.add_argument(
        "--phase1-verdict",
        default=None,
        help="a real run's: the Phase-1 verdict file, which must read reproduced at this commit",
    )
    parser.add_argument(
        "--era-verdict",
        default=None,
        help="a real run's: the era check's verdict (§7.8-D2), composed at this commit",
    )
    args = parser.parse_args(argv)
    try:
        registered = load_registered(args.registered)
        config = Phase3Config.from_registered(registered)
        phase5_config = Phase5Config.from_registered(registered)
    except (OSError, RegisteredValuesError) as refused:
        sys.exit(f"refused: the registered values: {refused}")
    battery = registered.battery
    path = args.out / br.RECORD_FILE
    if path.exists():
        sys.exit(f"refused before reading: {path} already exists")
    # Every locked dataset is checked, and read where it passes, before the hold admits an archive
    # read. One that fails is not read: §10 demotes its readers, and nothing else stops.
    try:
        manifest = aux.read_manifest(args.auxiliary_manifest)
    except (OSError, ValueError) as refused:
        sys.exit(f"refused: the auxiliary manifest: {refused}")
    coding_paths = {
        "event_category": args.coding_locked,
        "event_category_first": args.coding_first,
        "event_category_second": args.coding_second,
    }
    refusal = br.coding_refusal(
        [p is not None for p in coding_paths.values()],
        frozen=manifest["event_category"] is not None,
        surviving_tests=battery.surviving_tests,
    )
    if refusal is not None:
        sys.exit(f"refused: {refusal}")
    paths = {"egghosts": args.egghosts, "raster": args.raster}
    paths |= {k: v for k, v in coding_paths.items() if v is not None}
    checked = {name: aux.check(path, manifest[name]) for name, path in paths.items()}
    failures = {name: c.failure for name, c in checked.items() if c.failure is not None}
    if args.coding_locked is None and manifest["event_category"] is None:
        failures["event_category"] = "is not frozen at R, and none was given"
    coding_given = args.coding_locked is not None
    coding_passed = coding_given and not failures.keys() & coding_paths.keys()
    sheets: tuple[dict[int, str], dict[int, str], dict[int, str]] | None = None
    try:
        periods = [] if "egghosts" in failures else eh.read_locked(args.egghosts)
        if coding_passed:
            sheets = (
                read_coding_sheet(args.coding_locked),
                read_coding_sheet(args.coding_first),
                read_coding_sheet(args.coding_second),
            )
    except (OSError, ValueError) as refused:
        sys.exit(f"refused: a locked dataset that passed its hash: {refused}")
    commit, hold, cleaning, era = _admit(args, registered)
    # The era-augmented match, where the era check adopted it: every baseline of both rebuilds
    # from its event's frozen epoch (§10; amendment 2026-12-06, fourth entry).
    era_epochs = None if era is None else era.epochs
    first, last = date.fromisoformat(args.first), date.fromisoformat(args.last)
    span = {"first_day": first.isoformat(), "last_day": last.isoformat()}
    registry_seen = _seen(args.registry)
    stand_in = bool(args.synthetic_stand_in)
    try:
        carrying = sr.read_carrying_reading(
            args.phase3_record,
            synthetic_stand_in=stand_in,
            phase1_verdict=hold,
            span=span,
            registry_sha256=registry_seen["sha256"],
            config=config,
        )
    except sr.Phase3RecordRefused as refused:
        sys.exit(f"refused: {refused}")
    try:
        phase5 = br.read_phase5_carrier(
            args.phase5_record,
            synthetic_stand_in=stand_in,
            phase1_verdict=hold,
            span=span,
            registry_sha256=registry_seen["sha256"],
            config=phase5_config,
        )
    except sr.Phase5RecordRefused as refused:
        sys.exit(f"refused: {refused}")
    registry = load_event_registry(args.registry)
    index = (
        build_archive_index(args.processed, first, last)
        if args.workers == 1
        else index_by_year(args.processed, first, last, workers=args.workers)
    )
    with phase3_pool(args.workers, index, registry) as preparing:
        prepared = prepare_on_many_cores(
            preparing,
            lambda: prepare_phase3(
                args.processed,
                registry,
                index=index,
                first_day=first,
                last_day=last,
                config=config,
                era_epochs=era_epochs,
            ),
        )
        # Phase 5's matches on those blocks, held to the Phase-5 record's events before any window is
        # read, as the supplementaries hold them (gcpsig.supervised.supplementaries_run).
        try:
            sr.refuse_other_period_events(phase5, prepared.period.event_ids)
            prepared5 = prepare_ahead(
                preparing,
                lambda: prepare_phase5(
                    registry,
                    prepared.period,
                    index=index,
                    first_day=first,
                    last_day=last,
                    config=phase5_config,
                    era_epochs=era_epochs,
                ),
            )
            sr.refuse_other_events(phase5, prepared5)
        except sr.Phase5RecordRefused as refused:
            sys.exit(f"refused: {refused}")
    print(preparing.log())
    # No egg-host period, where the file failed, puts no egg in a §6.9.1 family and none at a site.
    family_of, site_of = eh.family_of(periods), eh.site_of(periods)
    min_eggs = battery.minimums.eggs_per_family_per_event
    source = window_source if args.workers == 1 else ArchiveWindows
    with ManyCore(args.workers, EggHosts(periods, family_of)) as pool, on_many_cores(pool):
        # Test A's headline windows, read once: the central rule's battery reads them, and §6.9.5 and
        # §6.9.6 read them whichever rule carried.
        headline = br.headline_events(args.processed, prepared)
        central = period = facets = None
        if carrying.carrier == "central":
            central = br.central_battery_data(headline, family_of, min_family_eggs=min_eggs)
            # §6.9.1's and §6.9.3's depth facets, the same windows at L = 6, deciding nothing
            # (amendment 2026-12-08, twenty-eighth entry); the period rule is read at L = 5 alone.
            facets = br.central_facet_data(headline, family_of, min_family_eggs=min_eggs)
            event_ids: Sequence[int] = central.event_ids
        else:
            if tuple(prepared.period.event_ids) != tuple(carrying.period_event_ids):
                sys.exit("refused: the period rule's events are not the Phase-3 record's")
            period = br.period_accumulator(
                args.processed, prepared.period, family_of, site_of, min_family_eggs=min_eggs
            )
            event_ids = period.event_ids
        read_ids = [*event_ids, *(e.event_id for e in headline)]
        if sheets is not None:
            failure = br.coding_failure(*sheets, read_ids)
            if failure is not None:
                failures["event_category"] = failure
        coding_failed = [f"{aux.DATASETS[k]} {failures[k]}" for k in coding_paths if k in failures]
        coding_note = None
        if sheets is not None and not coding_failed:
            coding = dict(sheets[0])
        else:
            coding = br.unread_coding(read_ids)
            coding_note = "; ".join(coding_failed) or "none given: K demoted §6.9.3"
        demoted = aux.demotions(failures)
        # §6.9.2's regressor, read for the units the windows are credited to (eh.site_units, site_of's
        # rule; round 8, R3).
        log_pop = br.log_population([], lambda lat, lon, radius: 0.0)
        if "raster" not in failures:
            with rasterio.open(args.raster) as dataset:
                log_pop = br.log_population(
                    eh.site_units(periods),
                    lambda lat, lon, radius: pd_.population_within(dataset, lat, lon, radius),
                )
        seeds = br.run_seeds(config.root_seed)
        mask_failed = br.mask_auxiliary(failures)
        # §6.9.9 reads the windows of Phase 5's carrying reading: none where the egg-host file failed,
        # and none where Phase 5 has no carrier, neither of its readings having run (amendment
        # 2026-12-10, second entry).
        mask_family = br.mask_family_entry(
            mf.PairExcesses((), 0)
            if br.mask_unread(auxiliary=mask_failed, phase5_carrier=phase5.carrier)
            else br.mask_family_excesses(
                phase5.carrier, prepared5, source(args.processed), family_of
            ),
            surviving_tests=battery.surviving_tests,
            seed=seeds["mask"],
            exploratory_reason=config.exploratory_reason,
            auxiliary=mask_failed,
            phase5_carrier=phase5.carrier,
        )
        exploratory = br.exploratory_entries(
            headline,
            coding=coding,
            coding_unread=coding_note,
            c_phi=registered.c_phi,
            seeds=seeds,
        )
        evaluation = br.run_primary(
            carrying.carrier,
            central=central,
            period=period,
            coding=coding,
            site_of=site_of,
            log_pop=log_pop,
            c_phi=registered.c_phi,
            minimums=asdict(battery.minimums),
            seeds=seeds,
            half=carrying.carrying_half,
            facets=facets,
        )
    print(pool.log())
    # The battery stratifies the contrast Test A decided on, so its network stratum's statistic is
    # the Phase-3 record's on the carrying rule, or the record is not written: the central rule's
    # MMD² (round 8, R4), and the period rule's carrying half (round 9, the behaviour lens's lead).
    untied = None
    if central is not None:
        untied = br.network_tie_failure(
            central, evaluation["network_mmd2"], carrying.statistic, c_phi=registered.c_phi
        )
    if period is not None:
        untied = br.period_network_tie_failure(
            period,
            evaluation["network_keep"],
            carrying.statistic,
            c_phi=registered.c_phi,
            half=carrying.carrying_half,
        )
    if untied is not None:
        sys.exit(f"refused: {untied}")
    if commit is not None:
        try:
            unmoved(commit, Path(__file__))
        except RuntimeError as moved:
            sys.exit(f"refused: {moved}")
    body = {
        **br.battery_body(
            evaluation,
            carrier=carrying.carrier,
            carrying_half=carrying.carrying_half,
            phase3_record={
                "path": carrying.path,
                "sha256": carrying.sha256,
                "carrier": carrying.carrier,
                "carrying_half": carrying.carrying_half,
            },
            phase5_record={
                "path": phase5.path,
                "sha256": phase5.sha256,
                "carrier": phase5.carrier,
            },
            mask_family=mask_family,
            exploratory=exploratory,
            registered=br.registered_echo(registered),
            inputs={
                "auxiliary": {name: asdict(c) for name, c in checked.items()},
                "auxiliary_failures": failures,
                "coding_note": coding_note,
                "kappa": (
                    None
                    if sheets is None
                    else br.kappa_entry(
                        sheets[1],
                        sheets[2],
                        br.tuning_event_ids(registry),
                        br.tuning_read_once(registry),
                    )
                ),
            },
            auxiliary=demoted,
        ),
        "synthetic_stand_in": stand_in,
        "phase1_verdict": hold,
        # The cleaning read, by its record's sha256, as Phases 3 and 5 record theirs (2026-12-06).
        "phase1_cleaning": cleaning,
        "span": span,
        "registry": registry_seen,
        # The era check's verdict, its freeze and its decision, as Phase 3's record carries them.
        "era_check": None if era is None else era.record,
        # §4.2 (the owner's decision of 2026-12-08, item 25 (a)): the headline windows read once,
        # and those partly overlapping; and the period rule's tiles two events share, read once by
        # the first in registry order (2026-12-09, item 21 (b)).
        "window_sharing": br.main_window_sharing(registry, prepared.period),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        br.write_battery_record(
            body, path, root_seed=config.root_seed, exploratory_reason=config.exploratory_reason
        )
    except (RuntimeError, FileExistsError) as refused:
        sys.exit(f"refused: {refused}")
    verdicts = {t: e["verdicts"] for t, e in body["primary"].items()}
    print(
        f"wrote {path}: {carrying.carrier} reading, {verdicts}; "
        f"§6.9.9 on Phase 5's {phase5.carrier or 'no carrying'} reading: {mask_family['verdict']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
