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
§8's arms, zone the carrying reading (§7.4), and write the record under its provenance.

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

Usage::

    python scripts/study1_phase5_run.py --processed DIR --registry FILE --out OUT \
        --real --phase1-verdict P1OUT/phase1_reproduction.json
    python scripts/study1_phase5_run.py --processed DIR --registry FILE --out OUT \
        --synthetic-stand-in --registered SCRATCH/registered.yaml
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from datetime import date
from pathlib import Path
from typing import Any

from gcpsig.acquisition.phase1_run import Phase1HoldError, read_released_cleaning
from gcpsig.acquisition.registry import load_event_registry
from gcpsig.config import MAIN_SET
from gcpsig.controls.runners._verdict import start_state
from gcpsig.eventset.index import build_archive_index
from gcpsig.network import phase5_run as run
from gcpsig.registered import DEFAULT_REGISTERED_PATH, RegisteredValuesError, load_registered
from gcpsig.supervised.phase3.driver import admit_archive_run
from gcpsig.supervised.phase3.period import headline_period_blocks

#: The Phase-1 hold's exit, apart from every other refusal's 1, as Phase 3's job has it.
ORDER_REFUSED = 3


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


def _admit(args: argparse.Namespace) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Pass the Phase-1 hold before any archive file is read; the verdict seen and cleanings read.

    Released, a real run's archive must be the cleaning the verdict reproduced on, by its record's
    sha256, and its error-list archive, where given, the arm's cleaning that verdict names
    (:func:`_cleanings_read`); any other exits 1. The cleanings read are what the record carries of
    them (``phase1_cleaning``, 2026-12-06). A dry run takes no verdict and reads no record, and
    both are ``None``.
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
        return hold, None
    assert commit is not None and hold is not None
    try:
        cleaning = _cleanings_read(args, git_head=commit, phase1_seen=hold)
    except (OSError, ValueError) as refused:
        raise SystemExit(f"refused: the archive's cleaning: {refused}") from None
    return hold, cleaning


def main() -> int:
    """Run Phase 5 and write its record."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--processed", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--first", default=MAIN_SET[0].isoformat())
    parser.add_argument("--last", default=MAIN_SET[1].isoformat())
    parser.add_argument("--error-list", type=Path, default=None)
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
    args = parser.parse_args()
    try:
        config = run.Phase5Config.from_registered(load_registered(args.registered))
    except (OSError, RegisteredValuesError) as refused:
        sys.exit(f"refused: the registered values: {refused}")
    path = args.out / "phase5_record.json"
    if path.exists():
        sys.exit(f"refused before reading: {path} already exists")
    hold, cleaning = _admit(args)
    # The registry file read, by its sha256, as Phase 3's record carries it (§4.1).
    registry_seen = {
        "path": str(Path(args.registry).resolve()),
        "sha256": hashlib.sha256(Path(args.registry).read_bytes()).hexdigest(),
    }
    registry = load_event_registry(args.registry)
    first, last = date.fromisoformat(args.first), date.fromisoformat(args.last)
    index = build_archive_index(args.processed, first, last)
    blocks = headline_period_blocks(
        args.processed, registry, index=index, first_day=first, last_day=last
    )
    prepared = run.prepare_phase5(
        registry, blocks, index=index, first_day=first, last_day=last, config=config
    )
    result = run.run_phase5_on_archive(
        prepared, config, args.processed, error_list_dir=args.error_list
    )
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
        }
        run.write_phase5_record(body, path, config=config)
    except (RuntimeError, FileExistsError) as refused:
        sys.exit(f"refused: {refused}")
    zone = result.primary.zone
    print(f"wrote {path}: {result.primary.reading.carrier} carries, zone {zone.zone}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
