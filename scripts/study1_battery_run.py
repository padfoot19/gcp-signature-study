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
§6.9.5's day-of-week stratification and §6.9.6's band-share comparison on Test A's headline windows.
The main-set outcome composer applies §7.7's overlay from the record.

It runs after K and after Phase 3's ``record`` step, from a clone pinned at the registration
commit R, reading K's ``configs/registered.yaml`` (``--registered``, the repository's own by
default): c, the battery's minimums, its surviving tests and whether the fallback is adopted. It
reads the Phase-3 record (``--phase3-record``) for the rule that carried Test A, and refuses one
that is not the same kind of run, released on the same Phase-1 verdict at the same commit, on the
same span, registry and registered values, with the same period-rule events
(:func:`gcpsig.supervised.supplementaries_run.read_carrying_reading`). It reads the Phase-5 record
(``--phase5-record``) for the rule that carried Phase 5, under the same checks against Phase 5's
registered values (:func:`gcpsig.alternatives.battery_run.read_phase5_carrier`).

Its other inputs are each frozen before lock-in, and each is recorded by its sha256:

- ``--egghosts``: the locked egg-host file (``data/auxiliary/egghosts_locked.csv``), §6.9.1's
  families and §6.9.2's sites;
- ``--raster``: the GPW population raster, refused unless its bytes are the frozen file's
  (:func:`gcpsig.alternatives.population_density.verify_raster`);
- ``--coding-first``, ``--coding-second``: §6.9.3's two raters' returned sheets, reconciled. Both
  or neither; neither only where K demoted §6.9.3.

Reading a day of the archive before lock-in is RNG contact (``CLAUDE.md``): this is run on the main
set only after K.

The Phase-1 hold
----------------
As the supplementaries' job (``scripts/study1_supplementaries_run.py``): ``--real`` names its
commit and its Phase-1 verdict and is refused before it reads any archive file unless the verdict
releases it (exit 3); ``--synthetic-stand-in`` is a dry run on a synthetic archive and takes no
verdict. Before the record is written a real run checks nothing moved while it ran.

Usage::

    python scripts/study1_battery_run.py --processed DIR --registry FILE \
        --phase3-record P3OUT/phase3_record.json --phase5-record P5OUT/phase5_record.json \
        --egghosts EGGHOSTS.csv --raster GPW.tif \
        --coding-first FIRST.csv --coding-second SECOND.csv --out OUT \
        --real --phase1-verdict P1OUT/phase1_reproduction.json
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

import gcpsig.alternatives.battery_run as br
import gcpsig.alternatives.egghosts as eh
import gcpsig.alternatives.population_density as pd_
from gcpsig.acquisition.phase1_run import Phase1HoldError
from gcpsig.acquisition.registry import load_event_registry
from gcpsig.alternatives.event_category import read_coding_sheet
from gcpsig.config import MAIN_SET
from gcpsig.controls.runners._verdict import start_state, unmoved
from gcpsig.eventset.index import build_archive_index
from gcpsig.network.phase5_run import Phase5Config, prepare_phase5, window_source
from gcpsig.registered import DEFAULT_REGISTERED_PATH, RegisteredValuesError, load_registered
from gcpsig.supervised import supplementaries_run as sr
from gcpsig.supervised.phase3.driver import admit_archive_run, prepare_phase3
from gcpsig.supervised.phase3.run import Phase3Config

#: The Phase-1 hold's exit, apart from every other refusal's 1, as the Phase-3 and Phase-5 jobs have it.
ORDER_REFUSED = 3


def _admit(args: argparse.Namespace) -> tuple[str | None, dict[str, Any] | None]:
    """Pass the Phase-1 hold before any archive file is read: the run's commit and the verdict seen."""
    stand_in = bool(args.synthetic_stand_in)
    commit: str | None = None
    if not stand_in:
        try:
            commit = start_state(Path(__file__))
        except RuntimeError as exc:
            raise SystemExit(f"FATAL: {exc}") from None
    verdict = Path(args.phase1_verdict) if args.phase1_verdict else None
    try:
        return commit, admit_archive_run(verdict, synthetic_stand_in=stand_in, git_head=commit)
    except Phase1HoldError as held:
        print(f"refused by the Phase-1 hold: {held}", file=sys.stderr)
        raise SystemExit(ORDER_REFUSED) from None
    except ValueError as refused:
        raise SystemExit(f"refused: {refused}") from None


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
    parser.add_argument("--coding-first", type=Path, default=None)
    parser.add_argument("--coding-second", type=Path, default=None)
    parser.add_argument("--first", default=MAIN_SET[0].isoformat())
    parser.add_argument("--last", default=MAIN_SET[1].isoformat())
    parser.add_argument("--registered", type=Path, default=DEFAULT_REGISTERED_PATH)
    parser.add_argument("--out", type=Path, required=True)
    kind = parser.add_mutually_exclusive_group(required=True)
    kind.add_argument("--real", action="store_true", help="the cleaned archive, after K")
    kind.add_argument("--synthetic-stand-in", action="store_true", help="a dry run")
    parser.add_argument(
        "--phase1-verdict",
        default=None,
        help="a real run's: the Phase-1 verdict file, which must read reproduced at this commit",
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
    # Every frozen input is read, and refused, before the hold admits an archive read.
    try:
        periods = eh.read_locked(args.egghosts)
        pd_.verify_raster(args.raster)
        first_rater = None if args.coding_first is None else read_coding_sheet(args.coding_first)
        second_rater = None if args.coding_second is None else read_coding_sheet(args.coding_second)
    except (OSError, ValueError) as refused:
        sys.exit(f"refused: {refused}")
    refusal = br.coding_refusal(
        first_rater is not None, second_rater is not None, surviving_tests=battery.surviving_tests
    )
    if refusal is not None:
        sys.exit(f"refused: {refusal}")
    commit, hold = _admit(args)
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
    except br.Phase5RecordRefused as refused:
        sys.exit(f"refused: {refused}")
    registry = load_event_registry(args.registry)
    index = build_archive_index(args.processed, first, last)
    prepared = prepare_phase3(
        args.processed, registry, index=index, first_day=first, last_day=last, config=config
    )
    family_of, site_of = eh.family_of(periods), eh.site_of(periods)
    min_eggs = battery.minimums.eggs_per_family_per_event
    # Test A's headline windows, read once: the central rule's battery reads them, and §6.9.5 and
    # §6.9.6 read them whichever rule carried.
    headline = br.headline_events(args.processed, prepared)
    central = period = None
    if carrying.carrier == "central":
        central = br.central_battery_data(headline, family_of, min_family_eggs=min_eggs)
        event_ids: Sequence[int] = central.event_ids
    else:
        if tuple(prepared.period.event_ids) != tuple(carrying.period_event_ids):
            sys.exit("refused: the period rule's events are not the Phase-3 record's")
        period = br.period_accumulator(
            args.processed, prepared.period, family_of, site_of, min_family_eggs=min_eggs
        )
        event_ids = period.event_ids
    try:
        coding, coding_note = br.locked_coding(
            first_rater,
            second_rater,
            [*event_ids, *(e.event_id for e in headline)],
            surviving_tests=battery.surviving_tests,
        )
    except ValueError as refused:
        sys.exit(f"refused: {refused}")
    sites = {(p.egg_id, p.latitude, p.longitude) for p in periods if p.latitude is not None}
    with rasterio.open(args.raster) as dataset:
        log_pop = br.log_population(
            [(e, lat, lon) for e, lat, lon in sites if lon is not None],
            lambda lat, lon, radius: pd_.population_within(dataset, lat, lon, radius),
        )
    seeds = br.run_seeds(config.root_seed)
    prepared5 = prepare_phase5(
        registry, prepared.period, index=index, first_day=first, last_day=last, config=phase5_config
    )
    mask_family = br.mask_family_entry(
        br.mask_family_excesses(
            phase5.carrier, prepared5, window_source(args.processed), family_of
        ),
        surviving_tests=battery.surviving_tests,
        seed=seeds["mask"],
        exploratory_reason=config.exploratory_reason,
    )
    exploratory = br.exploratory_entries(
        headline, coding=coding, c_phi=registered.c_phi, seeds=seeds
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
    )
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
            registered={
                "c_phi": registered.c_phi,
                "minimums": asdict(battery.minimums),
                "surviving_tests": list(battery.surviving_tests),
                "fallback_adopted": battery.fallback_adopted,
                "joint_false_positive_rate": battery.joint_false_positive_rate,
            },
            inputs={
                "egghosts": _seen(args.egghosts),
                "raster": _seen(args.raster),
                "coding": None
                if args.coding_first is None
                else {"first": _seen(args.coding_first), "second": _seen(args.coding_second)},
                "coding_note": coding_note,
            },
        ),
        "synthetic_stand_in": stand_in,
        "phase1_verdict": hold,
        "span": span,
        "registry": registry_seen,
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
        f"§6.9.9 on Phase 5's {phase5.carrier} reading: {mask_family['verdict']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
