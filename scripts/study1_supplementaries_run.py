r"""Run §7.8's supplementaries on the cleaned archive after the Phase-3 run, and write their record.

Why this exists
---------------
§7.8's five supplementaries are exploratory, descriptive, and gate no §7.4 outcome, and each is an
entry of §12.1's ledger, reported whatever its result. A1, A2 and C1 read contrasts no run record
carries, so this job rebuilds them from the archive through production's own prepare functions
and runs them (:mod:`gcpsig.supervised.supplementaries_run`); C2 and B1 wait on codings that do not
exist and are recorded not run, with the reason. The main-set outcome composer reads the record
(``scripts/study1_outcome.py --supplementaries-record``).

It runs after K and after Phase 3's ``record`` step, from a clone pinned at the registration
commit R, reading K's ``configs/registered.yaml`` (``--registered``, the repository's own by
default) through :meth:`gcpsig.supervised.phase3.run.Phase3Config.from_registered` and
:meth:`gcpsig.network.phase5_run.Phase5Config.from_registered`. It reads the Phase-3 record
(``--phase3-record``) for the rule that carried Test A, which C1 decomposes, and refuses one that is
not the same kind of run, released on the same Phase-1 verdict at the same commit, on the same
span, registry and registered values, with the same period-rule events. It reads the Phase-5
record (``--phase5-record``) for the reading that carried Phase 5, checked as this run's in the same
way, with the same events and period-rule events: A1 reads Phase 5's central windows always, and
Phase 5's period tiles against their shadows only when Phase 5's period reading carried
(``docs/preregistration_design_notes.md`` 2026-12-05, item 1). Without a Phase-5 record, or where
the central reading carried or the record names no carrier, A1's period half is recorded not run
with the reason.

Reading a day of the archive before lock-in is RNG contact (``CLAUDE.md``): this is run on the main
set only after K.

The Phase-1 hold
----------------
``proposal_v2.tex``, Phase 1: "On failure: a Phase 1 hold", which covers the real-archive Phases 3–5
(amendment 2026-11-29, eighth entry); this job reads the archive as they do, so it is held as they
are. Each run states its kind: ``--real``, the cleaned archive after K, or ``--synthetic-stand-in``,
a dry run on a synthetic archive. A real run names its commit (:func:`start_state`, which refuses a
dirty ``src/``, driver or ``configs/``) and the Phase-1 verdict (``--phase1-verdict``), and is
refused before it reads any archive file unless that verdict reads ``reproduced``, was written at
this commit and covers the main set (:func:`gcpsig.supervised.phase3.driver.admit_archive_run`);
the hold's refusal exits 3, any other refusal 1. Released, its archive (``--processed``) must be
Phase 1's primary cleaning of the whole span at this commit, and the very cleaning the verdict
reproduced on, by its record's sha256
(:func:`gcpsig.acquisition.phase1_run.read_released_cleaning`, as Phases 3 to 5 read theirs,
2026-12-06): another cleaning, or none, is refused before the archive is read, exiting 1, and
nothing is written. Before the record is written a real run checks nothing moved while it ran
(:func:`unmoved`). A dry run takes no verdict and reads no record.

The era check
-------------
§10 adopts §7.8-D2's era-augmented match, once any epoch fails, "in every §4.5 match the main-set
analyses make" (amendment 2026-12-06, fourth entry), and this job rebuilds two: Phase 3's
(``prepare_phase3``, whose matches C1 and A2 read) and Phase 5's (``prepare_phase5``, A1's). So a
real run names the era check's verdict (``--era-verdict``, ``scripts/study1_era_check.py``'s), as
Phase 3's and Phase 5's do, and is held by the same admission
(:func:`gcpsig.controls.era_freeze.admit_era_verdict`, at K's c and E), after the Phase-1 hold and
the cleaning's check and before any archive file is read: a missing or invalid verdict exits 3.
Released on a verdict that adopts the era match, both rebuilds are matched within each event's
frozen epoch. The record names the verdict, the freeze and the decision (``era_check``, ``None``
for a dry run), and the main-set composer refuses one that is not the Phase-3 record's
(:func:`gcpsig.supervised.main_set_outcome.era_tie_failures`). A dry run takes no era verdict
(given one, it is refused, exiting 1) and runs §4.5's match. The period rule's shadow tiles are not
a §4.5 match and are unchanged.

Cost (``docs/phase3_diagnostics.md`` 2026-12-04 and 2026-12-05, workstation core-hours): about 53
to 69 single-threaded, the two prepare steps most of it, Phase 3's (about 40 h) and Phase 5's
matching (about 6.5 h), then A1's central half (7 to 22) and A2's scan (0.15 s a window); and, where
Phase 5's period reading carried, A1's period half, about 130 to 330 more. ``--workers N`` is the
processes the registered functions are called on
(:mod:`gcpsig.supervised.supplementaries_many_core`): the record is the same at any N. The job file is
``scripts/hpc/supplementaries/study1_supplementaries_run.pbs``.

Usage::

    python scripts/study1_supplementaries_run.py --processed DIR --registry FILE \
        --phase3-record P3OUT/phase3_record.json --phase5-record P5OUT/phase5_record.json \
        --out OUT --workers 72 --real --phase1-verdict P1OUT/phase1_reproduction.json \
        --era-verdict ERA/era_check.json
    python scripts/study1_supplementaries_run.py --processed DIR --registry FILE \
        --phase3-record P3OUT/phase3_record.json --phase5-record P5OUT/phase5_record.json \
        --out OUT --synthetic-stand-in --registered SCRATCH/registered.yaml
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

from gcpsig.acquisition.phase1_run import Phase1HoldError, read_released_cleaning
from gcpsig.acquisition.registry import load_event_registry
from gcpsig.config import MAIN_SET
from gcpsig.controls.era_freeze import (
    EraCheckHoldError,
    EraDecision,
    admit_era_verdict,
    committed_freeze,
)
from gcpsig.controls.runners._verdict import start_state, unmoved
from gcpsig.eventset.index import build_archive_index
from gcpsig.network.phase5_run import Phase5Config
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
from gcpsig.supervised.supplementaries_many_core import on_many_cores

#: The exit of a run the Phase-1 hold or the era check's hold refuses, apart from every other
#: refusal's 1, as the Phase-3 and Phase-5 jobs have it.
ORDER_REFUSED = 3
_REPO = Path(__file__).resolve().parents[1]


def _admit(
    args: argparse.Namespace, registered: RegisteredValues
) -> tuple[str | None, dict[str, Any] | None, dict[str, Any] | None, EraDecision | None]:
    """Pass the Phase-1 hold and the era check's before any archive file is read.

    A real run names the commit its record carries (:func:`start_state`), must be released by its
    Phase-1 verdict (:func:`admit_archive_run`), and must read the cleaning that verdict reproduced
    on, by its record's sha256 (:func:`gcpsig.acquisition.phase1_run.read_released_cleaning`; any
    other exits 1). It is then released by the era check's verdict, as Phase 3's and Phase 5's real
    runs are (:func:`gcpsig.controls.era_freeze.admit_era_verdict`, at K's c and E from
    ``registered``), fail closed: a missing or invalid one holds the run, exiting 3. A dry run
    takes neither verdict and reads no record, and the last three are ``None``; given an era
    verdict it is refused, exiting 1.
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


def main(argv: Sequence[str] | None = None) -> int:
    """Run the supplementaries and write their record."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--processed", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--phase3-record", type=Path, required=True)
    parser.add_argument(
        "--phase5-record",
        type=Path,
        default=None,
        help="the Phase-5 record of the same kind, whose carrier decides A1's period half",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="processes to call the registered functions on; the record is the same at any",
    )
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
    parser.add_argument(
        "--era-verdict",
        default=None,
        help="a real run's: the era check's verdict (§7.8-D2), composed at this commit",
    )
    args = parser.parse_args(argv)
    if args.workers < 1:
        sys.exit(f"refused: --workers must be at least 1; got {args.workers}")
    try:
        registered = load_registered(args.registered)
        config = Phase3Config.from_registered(registered)
        phase5_config = Phase5Config.from_registered(registered)
    except (OSError, RegisteredValuesError) as refused:
        sys.exit(f"refused: the registered values: {refused}")
    path = args.out / sr.RECORD_FILE
    if path.exists():
        sys.exit(f"refused before reading: {path} already exists")
    commit, hold, cleaning, era = _admit(args, registered)
    # The era-augmented match, where the era check adopted it: every baseline of both rebuilds
    # from its event's frozen epoch (§10; amendment 2026-12-06, fourth entry).
    era_epochs = None if era is None else era.epochs
    first, last = date.fromisoformat(args.first), date.fromisoformat(args.last)
    span = {"first_day": first.isoformat(), "last_day": last.isoformat()}
    # The registry file read, by its sha256, as Phase 3's record carries it (§4.1).
    registry_seen = {
        "path": str(Path(args.registry).resolve()),
        "sha256": hashlib.sha256(Path(args.registry).read_bytes()).hexdigest(),
    }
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
    phase5 = None
    if args.phase5_record is not None:
        try:
            phase5 = sr.read_phase5_carrier(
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
    try:
        with phase3_pool(args.workers, index, registry) as pool:
            prepared = prepare_on_many_cores(
                pool,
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
            with on_many_cores(pool):
                run = sr.run_supplementaries(
                    args.processed,
                    registry,
                    prepared,
                    carrying,
                    index=index,
                    first_day=first,
                    last_day=last,
                    config=config,
                    phase5_config=phase5_config,
                    phase5=phase5,
                    workers=args.workers,
                    era_epochs=era_epochs,
                )
        print(pool.log())
    except (sr.Phase3RecordRefused, sr.Phase5RecordRefused) as refused:
        sys.exit(f"refused: {refused}")
    if commit is not None:
        try:
            unmoved(commit, Path(__file__))
        except RuntimeError as moved:
            sys.exit(f"refused: {moved}")
    body = {
        **sr.supplementaries_body(run, config=config, phase5_config=phase5_config),
        "synthetic_stand_in": stand_in,
        "phase1_verdict": hold,
        # The cleaning read, by its record's sha256, as Phases 3 and 5 record theirs (2026-12-06).
        "phase1_cleaning": cleaning,
        "span": span,
        "registry": registry_seen,
        # The era check's verdict, its freeze and its decision, as Phase 3's record carries them.
        "era_check": None if era is None else era.record,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        sr.write_supplementaries_record(body, path, config=config, phase5_config=phase5_config)
    except (RuntimeError, FileExistsError) as refused:
        sys.exit(f"refused: {refused}")
    ran = [key for key in sr.RUN if key in body]
    period = "ran" if run.lagged.period.result is not None else "not run"
    print(f"wrote {path}: ran {ran}, not run {sorted(body['not_run'])}; A1's period half {period}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
