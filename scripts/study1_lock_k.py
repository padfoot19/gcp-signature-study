r"""Stage the calibration commit K in one command: its two files, the lock-in gate on them, the commit.

Why this exists
---------------
The Lock-in clause (amendment 2026-11-13, third entry): after the registration commit R, §9's
calibration runs, and K adds ``configs/registered.yaml`` and the calibration lock record, and
nothing else. K's hash and the record are filed on OSF, and the verdict files deposited there,
before any main-set file is read. This driver is that step, on one machine; no cluster job.

Steps
-----
0. **The code that runs.** The lock-time drivers' start check
   (:func:`gcpsig.controls.runners._verdict.start_state`): this script and the ``gcpsig`` it
   imported are one checkout, and its ``src/``, this script and ``configs/`` are clean, untracked
   files included; and that checkout is ``--repo``, whose commits the freeze check reads. The step
   reads R's code at HEAD from git, but the gate and the writer that decide K are the imported
   code: until 2026-12-08 an uncommitted or untracked edit there, or a run whose ``gcpsig`` came
   from another tree (the shared venv's editable install names the primary one), passed the freeze
   check and ran (review round 4, K2). Before anything is written, the end check
   (:func:`~gcpsig.controls.runners._verdict.unmoved`) refuses code that moved while the gate ran.
1. **R.** Read from the pre-registration's header as committed at ``--repo``'s HEAD, not the
   working tree's (:func:`gcpsig.audit.post_lock_freeze.committed_registration`; review round 11,
   wave 2), refused while the document is a draft, and resolved to a full hash. HEAD must descend from it, and Study 1's code and configuration at HEAD
   must be R's, outside K's own two files (:mod:`gcpsig.audit.post_lock_freeze`: K may differ from R
   in nothing else). Neither file of K may exist yet, on disk or in git.
2. **The values.** ``registered.yaml`` is composed from the verdict directory
   (:func:`gcpsig.controls.runners.registered_writer.compose_registered`). Every missing, failing
   or unbuilt producer is printed and the step refuses. No producer is unbuilt since 2026-12-07.
   E (``era_check.epoch_count``) is ten, the constant of §7.8-D2's rule
   (:data:`gcpsig.eventset.epochs.ERA_EPOCH_COUNT`), and no §9.5 verdict is read: §9.5 is retired
   (amendment 2026-12-08, seventh entry; from 2026-12-07 until then E was read from §9.5's real
   verdict, tied to this R, and refused as undecided where its plant was out of reach). §9.2's
   period floors, §7.6's cells' Test B readings and §9.4's battery, once listed here, have theirs
   too.
3. **The gate.** Both files are written to a scratch directory, and the lock-in gate is run on
   them as it runs after K (:func:`gcpsig.controls.runners.aggregator.aggregate_verdicts` with R and
   the record): the record against the directory, and every value against its producer. §9.4's
   battery verdict, whose four values this step locks, is re-derived from the deposit beside it in
   the directory (``battery_deposit/``, each file named by its sha256), and refused where its
   deposit does not give it (``battery_lockin.verdict_failures``, 2026-12-06). A ``REFUSAL`` or
   ``BLOCKING`` finding refuses the step, and nothing is written.
4. **K.** Permitted, the two files are copied into place, neither replacing a file, and what the
   owner commits as K is printed: the two paths and their SHA-256s, the gate's warnings, and the
   commands, which add and commit those two paths and nothing else. At a new registration commit R′
   (the Lock-in clause, "How R′ is made, recorded and checked"; amendment 2026-12-10, seventh entry)
   this step makes K′ as it made K: R is the registration commit in force, the record states the
   carry-over the gate read (:func:`gcpsig.controls.runners.aggregator.carry_over_reading`), which
   verdicts carried over and, for each re-run one, the files the fix changed under it, and the step
   prints it.
5. **The gate's demotions.** Beside them, and outside K, the gate's four fields the outcome
   assembly reads (``lock_in_permitted``, ``reachable_outcomes``, ``unreachable_outcomes``,
   ``demoted_by``), and the primary battery tests it demotes (``demoted_tests``,
   ``demoted_test_reasons``: §6.9.9 by its validation), are written once, with R and the lock
   record's SHA-256
   (:mod:`gcpsig.supervised.lock_in_demotions`): the post-lock outcome composer reads them there,
   since it may not import the gate (§7.8-D3). The file goes beside the verdict directory
   (``--demotions``, by default :data:`~gcpsig.supervised.lock_in_demotions.LOCK_IN_DEMOTIONS_FILE`
   in the directory holding it), not in it, which the record pins file by file, and not in K, which
   holds its two files and nothing else.
6. **The drafts.** §10 records each demotion in ``docs/amendments.md``. One draft entry per failing
   control and per demoted battery test is drafted from the demotions file as written
   (:mod:`gcpsig.supervised.demotion_drafts`), its ordinals the next free ones on the day in the
   repository's log, read and never written, and written beside the demotions file (``--drafts``, by
   default :data:`LOCK_IN_DEMOTION_DRAFTS_FILE`), for the owner to read, complete and commit there.
   A step that demotes nothing writes a file that says so.

The driver **never commits**: it runs git read-only (:data:`READ_ONLY_GIT`), and the commit is the
owner's to make.

Usage::

    python scripts/study1_lock_k.py --verdicts DIR [--demotions FILE] [--drafts FILE]

Exit status: 0, K staged and printed; 1, refused by a producer or by the gate; 2, a precondition (the
code that runs, R, the freeze, a file of K, the demotions or the drafts already there, a
registration that disagrees with the header), code that moved while the gate ran, or demotions that
cannot be drafted.

References
----------
- ``docs/pre_registration.md``, the Lock-in clause ("Two commits"); §9's preamble.
- ``docs/amendments.md`` 2026-11-13 (third entry).
- The registry entries ``s1-registered-values``, ``s1-calibration-lock-record``,
  ``s1-post-lock-freeze``.
"""

from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Final, Literal

from gcpsig.audit.amendments import AMENDMENTS_PATH
from gcpsig.audit.post_lock_freeze import (
    CALIBRATION_RECORD_REL,
    K_FILES,
    REGISTERED_REL,
    committed_registration,
)
from gcpsig.controls.runners._verdict import (
    driver_repository_mismatch,
    read_verdict_directory,
    start_state,
    unmoved,
)
from gcpsig.controls.runners.aggregator import (
    SEVERITY_BLOCKING,
    SEVERITY_REFUSAL,
    SEVERITY_WARNING,
    LockInVerdict,
    aggregate_verdicts,
    carry_over_reading,
)
from gcpsig.controls.runners.battery_lockin import DEPOSIT_DIR
from gcpsig.controls.runners.lock_record import (
    build_lock_record,
    with_carry_over,
    write_lock_record,
)
from gcpsig.controls.runners.registered_writer import (
    RegisteredCompositionError,
    compose_registered,
)
from gcpsig.registered import write_registered
from gcpsig.supervised.demotion_drafts import draft_entries
from gcpsig.supervised.lock_in_demotions import LOCK_IN_DEMOTIONS_FILE, lock_in_demotions_bytes

_REPO: Final[Path] = Path(__file__).resolve().parents[1]

#: The only git subcommands this driver runs: it reads, and the commit is the owner's.
READ_ONLY_GIT: Final[frozenset[str]] = frozenset({"rev-parse", "merge-base", "diff", "ls-files"})

#: Study 2's code may move between R and K (:mod:`gcpsig.audit.post_lock_freeze`).
_STUDY2: Final[str] = "src/gcpsig/study2/"

#: The draft amendment entries' file, beside the demotions file by default.
LOCK_IN_DEMOTION_DRAFTS_FILE: Final[str] = "lock_in_demotion_drafts.md"

#: The amendment log, relative to the repository: read for the next free ordinal, never written.
_AMENDMENTS_REL: Final[str] = "docs/amendments.md"


#: Why the step refused, one cause a guard: a caller reads it, as a test does, where two guards
#: would end at the same exit status (``docs/testing_instructions.md`` §2.6).
Cause = Literal[
    "unclean",  # the code that runs is not one clean checkout (start_state)
    "repo-elsewhere",  # --repo is not the checkout the code that runs is in
    "moved",  # the code that runs moved while the gate ran (unmoved)
    "registration-unread",  # git cannot read the pre-registration as committed at HEAD
    "unregistered",  # the header records no R
    "registration-disagrees",  # --registration is not the header's R
    "registration-unresolved",  # the header's R is not a commit of the repository
    "freeze",  # committing K at HEAD would break the post-lock freeze
    "k-exists",  # a file of K is in the output directory before the step
    "demotions-exists",  # the gate's demotions file is there before the step
    "drafts-exists",  # the drafts file is there before the step, or is the amendment log
    "gate",  # the lock-in gate does not permit lock-in
    "drafts",  # the gate's demotions cannot be drafted
    "k-appeared",  # a file of K, or the demotions file, appeared while the gate ran
]


class KRefused(Exception):  # noqa: N818 -- a refusal, read by its exit status
    """The step refuses: ``code`` is the exit status, ``cause`` the guard, ``lines`` say why."""

    def __init__(self, code: int, cause: Cause, lines: Sequence[str]) -> None:
        super().__init__("; ".join(lines))
        self.code = code
        self.cause: Cause = cause
        self.lines = tuple(lines)


@dataclass(frozen=True)
class StagedK:
    """K's two files, in place, the gate's verdict on them, and its demotions written beside."""

    registered: Path
    record: Path
    verdict: LockInVerdict
    #: The gate's demotions, outside K (:mod:`gcpsig.supervised.lock_in_demotions`).
    demotions: Path
    #: The draft amendment entries for them, beside (:mod:`gcpsig.supervised.demotion_drafts`).
    drafts: Path


def default_demotions_path(verdict_dir: Path) -> Path:
    """Where the gate's demotions go by default: beside the verdict directory, not in it."""
    return Path(verdict_dir).resolve().parent / LOCK_IN_DEMOTIONS_FILE


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run a read-only git subcommand in ``repo``; ``check=False``, the caller reads the status.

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


def resolve_registration(repo: Path, given: str | None = None) -> str:
    """Return R in full: the header's as committed at ``repo``'s HEAD, which ``given`` must match.

    The committed file, not the working tree's (:func:`gcpsig.audit.post_lock_freeze.
    committed_registration`): nothing holds the working tree's pre-registration clean, so an
    uncommitted header would otherwise name the R that K is tied to.

    Raises
    ------
    KRefused
        With status 2, if git cannot read the header, it records no R, ``given`` disagrees with
        it, or it is not a commit of ``repo``.
    """
    try:
        header = committed_registration(repo)
    except RuntimeError as unread:
        raise KRefused(2, "registration-unread", [str(unread)]) from None
    if header is None:
        raise KRefused(
            2,
            "unregistered",
            [
                "the pre-registration records no registration commit R: K comes after "
                "registration (the Lock-in clause)"
            ],
        )
    if given is not None and not (given.startswith(header) or header.startswith(given)):
        raise KRefused(
            2, "registration-disagrees", [f"--registration {given} is not the header's R {header}"]
        )
    resolved = _git(repo, "rev-parse", "--verify", "--quiet", f"{header}^{{commit}}")
    if resolved.returncode != 0 or not resolved.stdout.strip():
        raise KRefused(
            2, "registration-unresolved", [f"the header's R {header} is not a commit of {repo}"]
        )
    return resolved.stdout.strip()


def _start(repo: Path) -> str:
    """Return the commit of the code the step runs, refusing code that cannot vouch for K.

    The lock-time drivers' start check (:func:`~gcpsig.controls.runners._verdict.start_state`):
    this script and the ``gcpsig`` it imported are one checkout, and its ``src/``, this script and
    ``configs/`` are clean, untracked files included, which ``git diff`` does not see. And that
    checkout is ``repo``, whose commits :func:`freeze_failures` reads: the gate and the writer K is
    decided by are the imported code, whatever ``repo`` holds (review round 4, K2).

    Raises
    ------
    KRefused
        With status 2: ``"unclean"`` where :func:`start_state` refuses, ``"repo-elsewhere"`` where
        ``repo`` is not the imported code's checkout.
    """
    try:
        commit = start_state(Path(__file__))
    except RuntimeError as unclean:
        raise KRefused(2, "unclean", [str(unclean)]) from None
    elsewhere = driver_repository_mismatch(repo)
    if elsewhere is not None:
        raise KRefused(
            2,
            "repo-elsewhere",
            [f"--repo {repo} is not the checkout of the code this step runs: {elsewhere}"],
        )
    return commit


def _end_check(commit: str) -> None:
    """Refuse a K whose code moved since :func:`_start` named ``commit``.

    The lock-time drivers' end check (:func:`~gcpsig.controls.runners._verdict.unmoved`): an edit
    landing while the gate ran would leave K decided by code the start check did not read.

    Raises
    ------
    KRefused
        With status 2 and cause ``"moved"``.
    """
    try:
        unmoved(commit, Path(__file__))
    except RuntimeError as moved:
        raise KRefused(2, "moved", [str(moved)]) from None


def freeze_failures(repo: Path, registration: str) -> list[str]:
    """Return why committing K at HEAD would break the freeze; ``[]`` when it would not.

    HEAD must descend from R, Study 1's code and configuration must be R's at HEAD (K's own two
    files and Study 2 aside), and neither K file may be committed already.
    """
    failures: list[str] = []
    if _git(repo, "merge-base", "--is-ancestor", registration, "HEAD").returncode != 0:
        failures.append(f"HEAD does not descend from R {registration[:12]}")
    diff = _git(repo, "diff", "--name-only", registration, "HEAD", "--", "src/gcpsig", "configs")
    if diff.returncode != 0:
        failures.append(f"git cannot compare R {registration[:12]} with HEAD")
    else:
        moved = sorted(
            path
            for path in diff.stdout.split()
            if path not in K_FILES and not path.startswith(_STUDY2)
        )
        if moved:
            failures.append(
                f"Study 1's code or configuration differs between R {registration[:12]} and "
                f"HEAD, which K may not carry: {moved}"
            )
    for rel in sorted(K_FILES):
        if _git(repo, "ls-files", "--error-unmatch", "--", rel).returncode == 0:
            failures.append(f"{rel} is already committed")
    return failures


def _blocking(verdict: LockInVerdict) -> list[str]:
    return [
        finding
        for finding in verdict.lock_in_failure_reasons
        if finding.startswith((f"{SEVERITY_REFUSAL}:", f"{SEVERITY_BLOCKING}:"))
    ]


def stage_k(
    verdict_dir: Path,
    out_dir: Path,
    registration: str,
    *,
    demotions: Path | None = None,
    drafts: Path | None = None,
    drafted_on: str | None = None,
    amendments: Path = AMENDMENTS_PATH,
    end_check: Callable[[], None] | None = None,
) -> StagedK:
    """Compose K's two files, run the lock-in gate on them, and put them in ``out_dir``.

    Nothing is written unless the gate permits lock-in. Then K's two files go in ``out_dir``, the
    gate's demotions to ``demotions`` (:func:`default_demotions_path` by default), and the draft
    amendment entries for them to ``drafts`` (:data:`LOCK_IN_DEMOTION_DRAFTS_FILE` beside the
    demotions by default), dated ``drafted_on`` (today by default) and numbered from ``amendments``,
    which is read and never written; each is written once, and if any of the four appears while the
    gate runs, none is left. ``end_check`` runs after the gate and before anything is written:
    :func:`main` passes :func:`_end_check`, which refuses code that moved while the gate ran.

    Raises
    ------
    KRefused
        With status 2 if a file of K exists in ``out_dir``, the demotions or drafts file exists, the
        drafts would be the amendment log, or the demotions cannot be drafted; with status 1 if the
        gate does not permit lock-in; and as ``end_check`` raises (:func:`_end_check`: status 2).
    RegisteredCompositionError
        If a producer is missing, failing or not built
        (:func:`gcpsig.controls.runners.registered_writer.compose_registered`).
    """
    names = (Path(REGISTERED_REL).name, Path(CALIBRATION_RECORD_REL).name)
    targets = [out_dir / name for name in names]
    present = [str(t) for t in targets if t.exists()]
    if present:
        raise KRefused(2, "k-exists", [f"a file of K already exists: {present}"])
    demotions_path = default_demotions_path(verdict_dir) if demotions is None else demotions
    if demotions_path.exists():
        raise KRefused(
            2, "demotions-exists", [f"the gate's demotions file already exists: {demotions_path}"]
        )
    drafts_path = demotions_path.parent / LOCK_IN_DEMOTION_DRAFTS_FILE if drafts is None else drafts
    if drafts_path.resolve() == Path(amendments).resolve() or drafts_path.exists():
        raise KRefused(
            2,
            "drafts-exists",
            [
                f"the drafts file exists or is the amendment log, which K never writes: {drafts_path}"
            ],
        )
    values = compose_registered(verdict_dir, registration=registration)
    # After a new registration commit R′, the record states the carry-over the gate reads (amendment
    # 2026-12-10, seventh entry); the gate below refuses a record that states another. None with R
    # alone.
    carry_over, _ = carry_over_reading(read_verdict_directory(verdict_dir), registration)
    record = build_lock_record(verdict_dir, registration=registration)
    if carry_over is not None:
        record = with_carry_over(record, carry_over)
    with tempfile.TemporaryDirectory(prefix="k-stage-") as scratch:
        staged = [Path(scratch) / name for name in names]
        write_registered(values, staged[0])
        write_lock_record(record, staged[1])
        verdict = aggregate_verdicts(
            verdict_dir, staged[0], registration=registration, lock_record=staged[1]
        )
        if not verdict.lock_in_permitted:
            raise KRefused(
                1, "gate", ["the lock-in gate does not permit lock-in:", *_blocking(verdict)]
            )
        data = [path.read_bytes() for path in staged]
        # The demotions name the record by the bytes K commits, which are the bytes the gate read.
        data.append(
            lock_in_demotions_bytes(
                verdict,
                registration=registration,
                lock_record_sha256=hashlib.sha256(data[1]).hexdigest(),
                demoted_tests=verdict.demoted_tests,
                demoted_test_reasons=verdict.demoted_test_reasons,
            )
        )
        # The drafts are read from the demotions' own bytes, through their reader, as after K.
        scratch_demotions = Path(scratch) / demotions_path.name
        scratch_demotions.write_bytes(data[2])
        try:
            text = draft_entries(
                scratch_demotions,
                registration=registration,
                lock_record=staged[1],
                date=date.today().isoformat() if drafted_on is None else drafted_on,
                amendments=Path(amendments),
            )
        except (ValueError, OSError) as unreadable:
            raise KRefused(
                2, "drafts", [f"the gate's demotions cannot be drafted: {unreadable}"]
            ) from None
        data.append(text.encode("utf-8"))
    if end_check is not None:
        end_check()
    written: list[Path] = []
    try:
        for target, content in zip([*targets, demotions_path, drafts_path], data, strict=True):
            with target.open("xb") as handle:
                handle.write(content)
            written.append(target)
    except FileExistsError:
        for path in written:
            path.unlink()
        raise KRefused(
            2,
            "k-appeared",
            [
                "a file of K, the demotions or the drafts file appeared while the gate ran; "
                "nothing is left"
            ],
        ) from None
    return StagedK(
        registered=targets[0],
        record=targets[1],
        verdict=verdict,
        demotions=demotions_path,
        drafts=drafts_path,
    )


def _shown(path: Path, repo: Path) -> str:
    try:
        return path.resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        return str(path)


def k_instructions(staged: StagedK, repo: Path, registration: str, verdict_dir: Path) -> str:
    """Return what the owner commits as K, and does next."""
    paths = [_shown(staged.registered, repo), _shown(staged.record, repo)]
    lines = [
        "K is staged: the lock-in gate permits it, with registered.yaml and the lock record read.",
        *(
            f"  {shown:<44} sha256 {hashlib.sha256(path.read_bytes()).hexdigest()}"
            for shown, path in zip(paths, (staged.registered, staged.record), strict=True)
        ),
    ]
    carry_over = staged.verdict.carry_over
    if carry_over is not None:
        lines.append(
            "The carry-over the gate read, from the earlier registration commit "
            f"{carry_over.previous_registration[:12]} to {registration[:12]} (the Lock-in clause; "
            "the record states it):"
        )
        for name in sorted(carry_over.carried):
            if carry_over.carried[name]:
                lines.append(f"  {name}: carried over")
            else:
                files = list(carry_over.changed.get(name, ()))
                lines.append(f"  {name}: re-run; the files the fix changed under it: {files}")
    warnings = [w for w in staged.verdict.lock_in_failure_reasons if w.startswith(SEVERITY_WARNING)]
    if warnings:
        lines.append("The gate's warnings, which do not block lock-in; reckon with each:")
        lines.extend(f"  {w}" for w in warnings)
    joined = " ".join(paths)
    lines += [
        f"Commit these two files as K, and nothing else, from {repo}:",
        f"  git add -- {joined}",
        f'  git commit -m "lock(K): registered.yaml and the calibration lock record, tied to R '
        f'{registration[:12]}" -- {joined}',
        "Then, before any main-set file is read (the Lock-in clause): file K's hash and the record "
        "on OSF as an update to the registration, and deposit the verdict files of "
        f"{verdict_dir} there, with §9.4's battery deposit beside them "
        f"({Path(verdict_dir) / DEPOSIT_DIR}/), which the battery verdict names by sha256 and the "
        "gate re-derived it from.",
        "The gate's demotions, which the post-lock outcome report reads, are written outside K, "
        f"tied to R and to the record's sha256: {staged.demotions} "
        f"(sha256 {hashlib.sha256(staged.demotions.read_bytes()).hexdigest()}). It is not a file "
        "of K and not a verdict file; keep it with the verdict files.",
        "§10 records each demotion in docs/amendments.md. The draft entries for the gate's "
        f"demotions are at {staged.drafts} "
        f"(sha256 {hashlib.sha256(staged.drafts.read_bytes()).hexdigest()}); read each, complete "
        "what it lists, and commit it to the log yourself: K never writes the log.",
    ]
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    """Stage K, or say why not."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument(
        "--verdicts", type=Path, required=True, help="the lock-in verdict directory"
    )
    parser.add_argument("--repo", type=Path, default=_REPO)
    parser.add_argument("--out-dir", type=Path, default=None, help="default: REPO/configs")
    parser.add_argument("--registration", default=None, help="R; must agree with the header's")
    parser.add_argument(
        "--demotions",
        type=Path,
        default=None,
        help=f"the gate's demotions file; default: {LOCK_IN_DEMOTIONS_FILE} beside --verdicts",
    )
    parser.add_argument(
        "--drafts",
        type=Path,
        default=None,
        help=f"the draft amendment entries; default: {LOCK_IN_DEMOTION_DRAFTS_FILE} beside "
        "--demotions",
    )
    args = parser.parse_args(argv)
    repo: Path = args.repo
    out_dir = args.out_dir or repo / Path(REGISTERED_REL).parent
    try:
        commit = _start(repo)
        registration = resolve_registration(repo, args.registration)
        failures = freeze_failures(repo, registration)
        if failures:
            raise KRefused(2, "freeze", failures)
        staged = stage_k(
            args.verdicts,
            out_dir,
            registration,
            demotions=args.demotions,
            drafts=args.drafts,
            amendments=repo / _AMENDMENTS_REL,
            end_check=lambda: _end_check(commit),
        )
    except RegisteredCompositionError as refused:
        print("refused: registered.yaml cannot be composed from the verdicts:")
        for problem in refused.problems:
            print(f"  {problem.key}: {problem.kind}, {problem.producer}: {problem.reason}")
        return 1
    except KRefused as refused:
        print(f"refused ({refused.cause}):")
        for line in refused.lines:
            print(f"  {line}")
        return refused.code
    print(k_instructions(staged, repo, registration, args.verdicts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
