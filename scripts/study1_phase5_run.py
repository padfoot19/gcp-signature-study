r"""Run Study 1's Phase 5 on the cleaned archive under both window rules, and write its record.

Why this exists
---------------
Phase 5's job entry, beside Phase 3's (``scripts/study1_phase3_run.py``). It runs after K, from a
clone pinned at the registration commit R, reading K's ``configs/registered.yaml`` (``--registered``,
the repository's own by default) through
:meth:`gcpsig.network.phase5_run.Phase5Config.from_registered`: §6.7's floor, the period reading's
floor (§9.2), B, the bootstrap's resamples, the null draws and the seed. A dry run before K reads a
file of the same form under a scratch path, holding the pre-registration's provisional values; the
loader validates it as it validates K's (:func:`gcpsig.registered.load_registered`). One step: plan and match Phase 5's contrast (exact active-egg sets preferred, its own
stream), build the period rule's blocks through the one helper Phase 3's driver calls
(:func:`gcpsig.supervised.phase3.period.headline_period_blocks`), read both rules on the primary and
§8's arms, zone the carrying reading (§7.4), and write the record under its provenance. An arm
§8 refuses, a window or tile its removal leaves with fewer than two eggs (amendment 2026-12-06,
sixth entry), is recorded refused (``refused``), apart from one not run for want of an archive
(``not_run``). The primary analysis leaves such a window or tile out of its contrast and records the
number left out (``windows_left_out`` and ``period_tiles_left_out`` in each arm's block; amendment
2026-12-06, eighth entry), and records D² not run where fewer than two windows on a side have one.
An arm leaves out one already short in the primary analysis, as the primary does, and refuses only
at one its removal made short (the owner's decision of 2026-12-08, item 27 (a)).

Reading a day of the archive before lock-in is RNG contact (``CLAUDE.md``): this is run on the
main set only after K.

The Phase-1 hold
----------------
``proposal_v2.tex``, Phase 1: "On failure: a Phase 1 hold", which covers the real-archive Phases 3–5
(amendment 2026-11-29, eighth entry). Each run states its kind: ``--real``, the cleaned archive
after K, or ``--synthetic-stand-in``, a dry run on a synthetic archive. A real run names the
Phase-1 verdict (``--phase1-verdict``) and is refused, before it reads any archive file, unless that
verdict reads ``reproduced``, was written at this commit and covers the main set
(:func:`gcpsig.supervised.phase3.driver.admit_archive_run`, Phase 3's own admission, through
:func:`gcpsig.acquisition.phase1_run.require_reproduced`); the hold's refusal exits 3, any other
refusal 1. Released, its archive (``--processed``) must be Phase 1's primary cleaning of the whole
span at this commit, and the very cleaning the verdict reproduced on, by its record's sha256
(:func:`gcpsig.acquisition.phase1_run.read_released_cleaning`, as Phase 3's and the real Phase-4
fit's); and §8's error-list arm's archive (``--error-list``), where one is given, must be Phase 1's
cleaning of the whole span under the arm's list at this commit, the one the same verdict names for
the arm (2026-12-06). Another cleaning, or none, is refused before either archive is read, exiting
1, and nothing is written. A dry run takes no verdict and reads no record. The record names the
run's kind, the verdict it was released on, and each cleaning it read by its record's sha256
(``phase1_cleaning``, ``None`` for a dry run).

The era check
-------------
§7.8-D2's era check runs after registration and before the first headline run, and if any epoch
fails §10 adopts the era-augmented match "in every §4.5 match the main-set analyses make, Phase 5's
included" (amendment 2026-12-06, fourth entry). A real run therefore names the era check's verdict
(``--era-verdict``, ``scripts/study1_era_check.py``'s), as Phase 3's does, and is held by the same
admission (:func:`gcpsig.controls.era_freeze.admit_era_verdict`), exiting 3 before any archive file
is read, unless HEAD commits the era freeze, the verdict is the registered check's on that freeze,
composed at this commit, at K's c and E, its decision the one its own p-values give, and the
archive the one whose index the freeze read. When the verdict adopts the era match, Phase 5's
contrast is matched within each event's frozen epoch, the exact active-egg-set match and its ±2
fallback both (§6.7). The record names the verdict, the freeze and the decision (``era_check``,
``None`` for a dry run), as Phase 3's does, and the main-set composer refuses two records that read
different ones (:func:`gcpsig.controls.era_freeze.era_record_failures`). A dry run takes no era
verdict and runs §4.5's match. §6.8.1's and §6.8.2's controls are not re-run under the era match
(the same amendment).

Usage::

    python scripts/study1_phase5_run.py --processed DIR --registry FILE --out OUT \
        --real --phase1-verdict P1OUT/phase1_reproduction.json --era-verdict ERA/era_check.json
    python scripts/study1_phase5_run.py --processed DIR --registry FILE --out OUT \
        --synthetic-stand-in --registered SCRATCH/registered.yaml

``--workers N`` is the processes the registered functions are called on
(:mod:`gcpsig.network.many_core`): the record is the same at any N.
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
from gcpsig.controls.runners._verdict import start_state
from gcpsig.eventset.index import build_archive_index
from gcpsig.network import phase5_run as run
from gcpsig.network.many_core import on_many_cores, prepare_ahead
from gcpsig.registered import (
    DEFAULT_REGISTERED_PATH,
    RegisteredValues,
    RegisteredValuesError,
    load_registered,
)
from gcpsig.supervised.phase3.driver import admit_archive_run
from gcpsig.supervised.phase3.many_core import index_by_year, period_blocks_ahead, phase3_pool
from gcpsig.supervised.phase3.period import headline_period_blocks

#: The exit of a run the Phase-1 hold or the era check's hold refuses, apart from every other
#: refusal's 1, as Phase 3's job has it.
ORDER_REFUSED = 3
_REPO = Path(__file__).resolve().parents[1]


def _cleanings_read(
    args: argparse.Namespace, *, git_head: str, phase1_seen: dict[str, Any]
) -> dict[str, Any]:
    """Read a released run's archives as the cleanings its verdict names; what its record carries.

    By arm: ``--processed`` as the primary analysis's cleaning, the one the verdict reproduced on, and
    ``--error-list``, where given, as §8's error-list arm's cleaning the same verdict names, each
    by :func:`gcpsig.acquisition.phase1_run.read_released_cleaning` under its own arm (2026-12-06).
    An arm given no archive is ``None``: it is recorded not run, and nothing is read for it.

    Raises
    ------
    OSError, ValueError
        As :func:`~gcpsig.acquisition.phase1_run.read_released_cleaning`, for either archive.
    """
    error_list = args.error_list
    return {
        "primary": read_released_cleaning(
            Path(args.processed), git_head=git_head, phase1_seen=phase1_seen
        ),
        "error_list": None
        if error_list is None
        else read_released_cleaning(
            Path(error_list), git_head=git_head, phase1_seen=phase1_seen, arm="error_list"
        ),
    }


def _admit(
    args: argparse.Namespace, registered: RegisteredValues
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, EraDecision | None]:
    """Pass the Phase-1 hold and the era check's, before any archive file is read.

    Released, a real run's archive must be the cleaning the verdict reproduced on, by its record's
    sha256, and its error-list archive, where given, the arm's cleaning that verdict names
    (:func:`_cleanings_read`); any other exits 1. The cleanings read are what the record carries of
    them (``phase1_cleaning``, 2026-12-06). It is then released by the era check's verdict, as
    Phase 3's real run is (:func:`gcpsig.controls.era_freeze.admit_era_verdict`, at K's c and E
    from ``registered``), fail closed: a missing or invalid one holds the run, exiting 3. A dry run
    takes neither verdict and reads no record, and all three are ``None``; given an era verdict it
    is refused, exiting 1.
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
        return hold, None, None
    assert commit is not None and hold is not None
    try:
        cleaning = _cleanings_read(args, git_head=commit, phase1_seen=hold)
    except (OSError, ValueError) as refused:
        raise SystemExit(f"refused: the archive's cleaning: {refused}") from None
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
    return hold, cleaning, era


def main(argv: Sequence[str] | None = None) -> int:
    """Run Phase 5 and write its record; ``argv`` the command line, by default the process's."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--processed", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--first", default=MAIN_SET[0].isoformat())
    parser.add_argument("--last", default=MAIN_SET[1].isoformat())
    parser.add_argument("--error-list", type=Path, default=None)
    parser.add_argument("--registered", type=Path, default=DEFAULT_REGISTERED_PATH)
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
        config = run.Phase5Config.from_registered(registered)
    except (OSError, RegisteredValuesError) as refused:
        sys.exit(f"refused: the registered values: {refused}")
    path = args.out / "phase5_record.json"
    if path.exists():
        sys.exit(f"refused before reading: {path} already exists")
    hold, cleaning, era = _admit(args, registered)
    # The registry file read, by its sha256, as Phase 3's record carries it (§4.1).
    registry_seen = {
        "path": str(Path(args.registry).resolve()),
        "sha256": hashlib.sha256(Path(args.registry).read_bytes()).hexdigest(),
    }
    registry = load_event_registry(args.registry)
    first, last = date.fromisoformat(args.first), date.fromisoformat(args.last)
    index = (
        build_archive_index(args.processed, first, last)
        if args.workers == 1
        else index_by_year(args.processed, first, last, workers=args.workers)
    )
    with phase3_pool(args.workers, index, registry) as pool:
        blocks = period_blocks_ahead(
            pool,
            lambda: headline_period_blocks(
                args.processed, registry, index=index, first_day=first, last_day=last
            ),
        )
        # The era-augmented match, where the era check adopted it: every baseline from its event's
        # frozen epoch, the exact-set match and the fallback both (§6.7, §10).
        prepared = prepare_ahead(
            pool,
            lambda: run.prepare_phase5(
                registry,
                blocks,
                index=index,
                first_day=first,
                last_day=last,
                config=config,
                era_epochs=None if era is None else era.epochs,
            ),
        )
        with on_many_cores(pool):
            result = run.run_phase5_on_archive(
                prepared, config, args.processed, error_list_dir=args.error_list
            )
    print(pool.log())
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        body = run.phase5_record(result, prepared)
        body = {
            **body,
            "synthetic_stand_in": bool(args.synthetic_stand_in),
            "phase1_verdict": hold,
            # The cleanings read, by arm, each by its record's sha256: the primary analysis's and
            # the error-list arm's where given (None: not given), as the verdict names them.
            "phase1_cleaning": cleaning,
            "span": {"first_day": first.isoformat(), "last_day": last.isoformat()},
            "registry": registry_seen,
            # The era check's verdict, its freeze and its decision, as Phase 3's record carries them.
            "era_check": None if era is None else era.record,
        }
        run.write_phase5_record(body, path, config=config)
    except (RuntimeError, FileExistsError) as refused:
        sys.exit(f"refused: {refused}")
    zone, carrying = result.primary.zone, result.primary.carrying
    if carrying is None:
        # §6.7: neither reading has a contrast, so Phase 5 is not run (amendment 2026-12-07,
        # second entry); the record states both reasons.
        print(f"wrote {path}: Phase 5 not run, neither reading has a contrast")
    else:
        print(f"wrote {path}: {carrying.carrier} carries, zone {zone.zone}")
    for arm, refusal in sorted(result.refusals.items()):
        print(f"§8's {arm} arm refused: {refusal['reason']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
