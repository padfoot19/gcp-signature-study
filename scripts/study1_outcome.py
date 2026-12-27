r"""Compose Study 1's main-set outcome after the real runs: the §7.4 report, written once.

Why this exists
---------------
The post-lock step the registry re-audit of 2026-12-04 found eight entries waiting on: it reads the
real runs' records and the lock-in gate's demotions, and assembles the reported §7.4 outcome and
everything reported beside it (:mod:`gcpsig.supervised.main_set_outcome`). It reads no archive
file and runs no test: every number is a record's. It is light, so it has no job file; it runs on
one machine after the last real run, from the clone the runs ran from.

Steps
-----
1. **The report is new.** ``OUT/study1_main_set_outcome.json`` must not exist; nothing is read
   until that is known.
2. **The composer's own commit.** Its tree is clean (``src/``, the driver and ``configs/``,
   :func:`gcpsig.controls.runners._verdict.start_state`), and its commit is R, K, or the freeze
   commit F, whose only difference from K is §7.8-D2's era freeze
   (:func:`gcpsig.supervised.main_set_outcome.run_commit_failures`; the owner's decision of
   2026-12-06, seventh entry): the clone the runs ran from holds the freeze.
3. **R and K.** R from the pre-registration's header as committed at ``--repo``'s HEAD, not the
   working tree's (:func:`gcpsig.audit.post_lock_freeze.committed_registration`; review round 11,
   wave 2: an uncommitted header edit changes nothing here), refused while it is a draft; K the
   commit that first added ``configs/registered.yaml``
   (:func:`gcpsig.audit.post_lock_freeze.calibration_commit`). With a new registration commit R′
   recorded after R, R′ is R and K′, the first commit after R′ that adds the file, is K
   (:func:`gcpsig.audit.post_lock_freeze.calibration_in_force`; the Lock-in clause, amendment
   2026-12-10, seventh entry).
4. **The lock.** K's ``registered.yaml`` and the lock-in gate's demotions, which the K step wrote
   beside the verdict directory, tied to R and to K's lock record
   (:func:`gcpsig.supervised.lock_in_demotions.read_lock_in_demotions`): the outcomes the gate
   demoted, and the primary battery tests, which must be exactly those ``registered.yaml`` leaves
   out of the battery's surviving tests
   (:func:`gcpsig.supervised.main_set_outcome.lock_in_test_failures`).
5. **The runs.** Phase 1's verdict, Phase 3's record, Phase 4's verdict and the main-set clone's,
   Phase 5's record: one commit, R, K or F, read in ``--repo``, tied to R, released on the Phase-1 verdict with check 2's
   failure disclosed (the release beside that verdict; §11, amendment 2026-12-27, second entry), each audited
   by its reader (:func:`gcpsig.supervised.main_set_outcome.compose_outcome_report`). §7.8's
   supplementaries' record (``--supplementaries-record``, written by
   ``scripts/study1_supplementaries_run.py``) is optional: absent, its five ledger entries are listed
   not run with the reason; given, it is one of the runs, audited and tied to Phases 3 and 5. §8's
   Phase-4 arms' verdicts (``--phase4-arm-verdict``, once an arm, written by
   ``scripts/study1_phase4_arms.py``) are optional likewise: an arm without one is listed not run in
   §8's table; given, each is audited by its reader and tied to the Phase-4 verdict. An arm §8
   refused gives its refusal record instead (``--phase4-arm-refusal``, the same script's), audited
   by its reader and tied likewise, and is listed refused with its window and reason. §6.9's
   battery record (``--battery-record``, written by ``scripts/study1_battery_run.py``) is optional
   too: absent, §7.7's attribution is reported not run where it is owed, with the reason; given, it
   is one of the runs, audited against K's battery values and tied to the Phase-3 and Phase-5
   records it read, and §7.7's rules are applied to the base outcome with its verdicts
   (:func:`gcpsig.supervised.main_set_outcome.battery_attribution_report`), with §7.7's residual
   and fraction under the attribution: a substantial residual makes an Outcome-9 attribution a §7.5
   mixed pattern, with Outcome 9 stated beside it (amendment 2026-12-06, ninth entry). §6.6's
   day-of-year diagnostic's record (``--day-of-year-record``, written by ``scripts/study1_phase1_run.py
   day-of-year``) is optional too: absent, the diagnostic is reported not run beside §6.6; given,
   it is one of the runs, audited against K's ``day_of_year.fixed_date_unit`` and tied to the
   Phase-1 verdict and the cleaning it names
   (:func:`gcpsig.supervised.main_set_outcome.day_of_year_record_failures`). It decides nothing.
6. **The report**, written once, read back, and summarised.

Usage::

    python scripts/study1_outcome.py \
        --phase1-verdict P1OUT/phase1_reproduction.json \
        --phase3-record P3OUT/phase3_record.json \
        --phase4-verdict P4OUT/phase4_anomaly_scan.json \
        --phase4-clone-verdict CLONEOUT/phase4_pseudorandom_clone.json \
        --phase5-record P5OUT/phase5_record.json \
        --supplementaries-record SUPPOUT/supplementaries_record.json \
        --battery-record BATOUT/battery_record.json \
        --day-of-year-record P1OUT/phase1_day_of_year.json \
        --phase4-arm-verdict OOB/phase4_section8_arm.json \
        --phase4-arm-verdict EL/phase4_section8_arm.json \
        [--phase4-arm-refusal EL/phase4_section8_arm_refusal.json, for an arm §8 refused] \
        --demotions VERDICTS/../lock_in_demotions.json \
        --out OUT

Exit status: 0, the report written; 1, an input refused; 2, a precondition (the report already
there, R unrecorded or unresolved, the composer's commit neither R, K nor F, its tree not clean);
3, the Phase-1 hold (§11's verdict does not release the runs).

References
----------
- ``docs/pre_registration.md`` §7.4, §7.5, §7.7, §10, §11, §12.1, the Lock-in clause.
- ``docs/amendments.md`` 2026-11-13 (third entry), 2026-11-28 (third, sixth and seventh entries),
  2026-11-29 (eighth entry).
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from gcpsig.acquisition.phase1_run import Phase1HoldError
from gcpsig.audit.post_lock_freeze import (
    CALIBRATION_RECORD_REL,
    REGISTERED_REL,
    calibration_in_force,
    committed_registration,
    committed_registration_chain,
)
from gcpsig.controls.runners._verdict import start_state, unmoved
from gcpsig.registered import RegisteredValuesError, load_registered
from gcpsig.supervised.lock_in_demotions import LockInDemotionsError, read_lock_in_demotions
from gcpsig.supervised.main_set_outcome import (
    OUTCOME_REPORT_FILE,
    InputDocument,
    MainSetInputs,
    OutcomeInputError,
    compose_outcome_report,
    run_commit_failures,
    write_outcome_report,
)

_REPO: Final[Path] = Path(__file__).resolve().parents[1]

#: The only subcommands this driver runs: it reads.
READ_ONLY_GIT: Final[frozenset[str]] = frozenset({"rev-parse", "ls-tree"})

#: The Phase-1 hold's exit, as the Phase-3 and Phase-5 drivers have it.
ORDER_REFUSED: Final[int] = 3


class Refused(Exception):  # noqa: N818 -- a refusal, read by its exit status
    """The step refuses: ``code`` is the exit status, the message says why."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run a read-only subcommand in ``repo``; ``check=False``, the caller reads the status.

    Raises
    ------
    ValueError
        If the subcommand is not in :data:`READ_ONLY_GIT`.
    """
    if not args or args[0] not in READ_ONLY_GIT:
        raise ValueError(f"git {args[:1]} is not one this driver runs: {sorted(READ_ONLY_GIT)}")
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, check=False, timeout=120
    )


def resolve_registration(repo: Path) -> str:
    """Return R in full from the pre-registration's header as committed at ``repo``'s HEAD.

    The committed file, not the working tree's (:func:`gcpsig.audit.post_lock_freeze.
    committed_registration`): the composer's start check holds ``src/``, the driver and
    ``configs/`` clean, not the pre-registration.

    Raises
    ------
    Refused
        With status 2, if git cannot read the header, it records no R, or its R is not a commit of
        ``repo``.
    """
    try:
        header = committed_registration(repo)
    except RuntimeError as unread:
        raise Refused(2, str(unread)) from None
    if header is None:
        raise Refused(2, "the pre-registration records no registration commit R: it is a draft")
    resolved = _git(repo, "rev-parse", "--verify", "--quiet", f"{header}^{{commit}}")
    if resolved.returncode != 0 or not resolved.stdout.strip():
        raise Refused(2, f"the header's R {header} is not a commit of {repo}")
    return resolved.stdout.strip()


def _registration_chain(repo: Path) -> tuple[str, ...]:
    """Return every registration commit the header records as committed at ``repo``'s HEAD.

    K is read through it (:func:`gcpsig.audit.post_lock_freeze.calibration_in_force`): with a new
    registration commit R′ recorded after R, K′, the first commit after R′ that adds
    ``configs/registered.yaml`` (the Lock-in clause, amendment 2026-12-10, seventh entry); with R
    alone, K as before.

    Raises
    ------
    Refused
        With status 2, if git cannot read the header.
    """
    try:
        return committed_registration_chain(repo)
    except RuntimeError as unread:
        raise Refused(2, str(unread)) from None


def blobs_at(repo: Path, commit: str) -> dict[str, str]:
    """Return ``{path: blob}`` for every file at ``commit``, the import tie's reference.

    Raises
    ------
    Refused
        With status 2, if the tree cannot be read.
    """
    listed = _git(repo, "ls-tree", "-r", commit)
    if listed.returncode != 0:
        raise Refused(2, f"the tree of {commit} cannot be read")
    blobs: dict[str, str] = {}
    for line in listed.stdout.splitlines():
        meta, _, path = line.partition("\t")
        parts = meta.split()
        if len(parts) == 3 and parts[1] == "blob":
            blobs[path] = parts[2]
    return blobs


def main(argv: Sequence[str] | None = None) -> int:
    """Compose the report, or say why not."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    for name in (
        "--phase1-verdict",
        "--phase3-record",
        "--phase4-verdict",
        "--phase4-clone-verdict",
        "--phase5-record",
        "--demotions",
    ):
        parser.add_argument(name, type=Path, required=True)
    parser.add_argument(
        "--supplementaries-record",
        type=Path,
        default=None,
        help="§7.8's supplementaries' record; absent, the five are listed not run",
    )
    parser.add_argument(
        "--battery-record",
        type=Path,
        default=None,
        help="§6.9's battery record; absent, §7.7's attribution is reported not run where owed",
    )
    parser.add_argument(
        "--day-of-year-record",
        type=Path,
        default=None,
        help="§6.6's day-of-year diagnostic's record (Phase 1's step); absent, reported not run",
    )
    parser.add_argument(
        "--phase4-arm-verdict",
        type=Path,
        action="append",
        default=[],
        help="one of §8's Phase-4 arms' verdicts, once an arm; an arm without one is listed not run",
    )
    parser.add_argument(
        "--phase4-arm-refusal",
        type=Path,
        action="append",
        default=[],
        help="the refusal record of one of §8's Phase-4 arms, once an arm; listed refused",
    )
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--repo", type=Path, default=_REPO)
    parser.add_argument(
        "--registered", type=Path, default=None, help="default: REPO/" + REGISTERED_REL
    )
    parser.add_argument(
        "--lock-record", type=Path, default=None, help="default: REPO/" + CALIBRATION_RECORD_REL
    )
    args = parser.parse_args(argv)
    repo: Path = args.repo
    target = args.out / OUTCOME_REPORT_FILE
    try:
        if target.exists():
            raise Refused(2, f"{target} already exists: the report is written once")
        try:
            composer = start_state(Path(__file__))
        except RuntimeError as dirty:
            raise Refused(2, str(dirty)) from None
        registration = resolve_registration(repo)
        calibration = calibration_in_force(repo, _registration_chain(repo))
        off = run_commit_failures(
            composer, registration=registration, calibration=calibration, repo=repo
        )
        if off:
            raise Refused(2, f"the composer's own commit: {'; '.join(off)}")
        lock_record = args.lock_record or repo / CALIBRATION_RECORD_REL
        lock_in = read_lock_in_demotions(
            args.demotions, registration=registration, lock_record=lock_record
        )
        registered = load_registered(args.registered or repo / REGISTERED_REL)
        inputs = MainSetInputs(
            phase1=InputDocument.read(args.phase1_verdict),
            phase3=InputDocument.read(args.phase3_record),
            phase4=InputDocument.read(args.phase4_verdict),
            phase4_clone=InputDocument.read(args.phase4_clone_verdict),
            phase5=InputDocument.read(args.phase5_record),
            lock_in=lock_in,
            registered=registered,
            registration=registration,
            calibration=calibration,
            blobs_at_r=blobs_at(repo, registration),
            repo=repo,
            supplementaries=(
                None
                if args.supplementaries_record is None
                else InputDocument.read(args.supplementaries_record)
            ),
            phase4_arms=tuple(InputDocument.read(path) for path in args.phase4_arm_verdict),
            phase4_arm_refusals=tuple(InputDocument.read(path) for path in args.phase4_arm_refusal),
            battery=None
            if args.battery_record is None
            else InputDocument.read(args.battery_record),
            day_of_year=None
            if args.day_of_year_record is None
            else InputDocument.read(args.day_of_year_record),
        )
        report = compose_outcome_report(inputs)
        unmoved(composer, Path(__file__))
    except Refused as refused:
        print(f"refused: {refused}", file=sys.stderr)
        return refused.code
    except Phase1HoldError as held:
        print(f"refused by the Phase-1 hold: {held}", file=sys.stderr)
        return ORDER_REFUSED
    except (
        OutcomeInputError,
        LockInDemotionsError,
        RegisteredValuesError,
        OSError,
        ValueError,
        RuntimeError,
    ) as refused:
        print(f"refused: {refused}", file=sys.stderr)
        return 1
    report = {**report, "composer_commit": composer}
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        written = write_outcome_report(report, target)
    except FileExistsError:
        print(f"refused: {target} appeared while the report was composed", file=sys.stderr)
        return 2
    outcome = written["outcome"]
    if outcome["outcome_name"] is not None:
        named = f"Outcome {outcome['outcome']} ({outcome['outcome_name']})"
    elif outcome["section_7_5"] is not None:
        named = f"§7.5, {outcome['section_7_5_label']}"
    else:
        named = "no named outcome: the protocol's clauses disagree on this pattern"
    print(f"wrote {target}: {named}, standing {outcome['standing']}")
    print(written["phase1_failure_disclosed"]["abstract"])
    battery = written["battery_attribution"]
    if battery["status"] == "applied":
        attribution = battery["attribution"]
        read = (
            f"Outcome {attribution['outcome']}"
            if attribution["outcome"] is not None
            else ("§7.5" if attribution["section_7_5"] else "the mask route")
        )
        print(
            f"§7.7 at level {battery['level']}: {read} by {attribution['basis']}"
            f" ({attribution['mechanism'] or 'no mechanism attributed'})"
        )
        beside = battery["outcome_beside"]
        if beside is not None:
            print(f"  beside it: Outcome {beside['outcome']}, standing {beside['standing']}")
        print(f"§7.7's residual: {battery['residual_fraction']['reading'].replace('_', ' ')}")
    else:
        print(f"§7.7: {battery['status'].replace('_', ' ')}")
    print(f"§6.6's day-of-year diagnostic: {written['day_of_year']['status'].replace('_', ' ')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
