r"""Stage the calibration commit K in one command: its two files, the lock-in gate on them, the commit.

Why this exists
---------------
The Lock-in clause (amendment 2026-11-13, third entry): after the registration commit R, §9's
calibration runs, and K adds ``configs/registered.yaml`` and the calibration lock record, and
nothing else. K's hash and the record are filed on OSF, and the verdict files deposited there,
before any main-set file is read. This driver is that step, on one machine; no cluster job.

Steps
-----
1. **R.** Read from the pre-registration's header, refused while the document is a draft, and
   resolved to a full hash. HEAD must descend from it, and Study 1's code and configuration at HEAD
   must be R's, outside K's own two files (:mod:`gcpsig.audit.post_lock_freeze`: K may differ from R
   in nothing else). Neither file of K may exist yet, on disk or in git.
2. **The values.** ``registered.yaml`` is composed from the verdict directory
   (:func:`gcpsig.controls.runners.registered_writer.compose_registered`). Every missing, failing or
   unbuilt producer is printed and the step refuses: while §9.2's period floors, §7.6's cells'
   Test B readings and §9.4's battery have no producer, it always does.
3. **The gate.** Both files are written to a scratch directory, and the lock-in gate is run on
   them as it runs after K (:func:`gcpsig.controls.runners.aggregator.aggregate_verdicts` with R and
   the record): the record against the directory, and every value against its producer. A
   ``REFUSAL`` or ``BLOCKING`` finding refuses the step, and nothing is written.
4. **K.** Permitted, the two files are copied into place, neither replacing a file, and what the
   owner commits as K is printed: the two paths and their SHA-256s, the gate's warnings, and the
   commands, which add and commit those two paths and nothing else.

The driver **never commits**: it runs git read-only (:data:`READ_ONLY_GIT`), and the commit is the
owner's to make.

Usage::

    python scripts/study1_lock_k.py --verdicts DIR

Exit status: 0, K staged and printed; 1, refused by a producer or by the gate; 2, a precondition (R,
the freeze, a file of K already there, a registration that disagrees with the header).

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
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal

from gcpsig.audit.post_lock_freeze import (
    CALIBRATION_RECORD_REL,
    K_FILES,
    PREREG_REL,
    REGISTERED_REL,
    registration_commit,
)
from gcpsig.controls.runners.aggregator import (
    SEVERITY_BLOCKING,
    SEVERITY_REFUSAL,
    SEVERITY_WARNING,
    LockInVerdict,
    aggregate_verdicts,
)
from gcpsig.controls.runners.lock_record import build_lock_record, write_lock_record
from gcpsig.controls.runners.registered_writer import (
    RegisteredCompositionError,
    compose_registered,
)
from gcpsig.registered import write_registered

_REPO: Final[Path] = Path(__file__).resolve().parents[1]

#: The only git subcommands this driver runs: it reads, and the commit is the owner's.
READ_ONLY_GIT: Final[frozenset[str]] = frozenset({"rev-parse", "merge-base", "diff", "ls-files"})

#: Study 2's code may move between R and K (:mod:`gcpsig.audit.post_lock_freeze`).
_STUDY2: Final[str] = "src/gcpsig/study2/"


#: Why the step refused, one cause a guard: a caller reads it, as a test does, where two guards
#: would end at the same exit status (``docs/testing_instructions.md`` §2.6).
Cause = Literal[
    "unregistered",  # the header records no R
    "registration-disagrees",  # --registration is not the header's R
    "registration-unresolved",  # the header's R is not a commit of the repository
    "freeze",  # committing K at HEAD would break the post-lock freeze
    "k-exists",  # a file of K is in the output directory before the step
    "gate",  # the lock-in gate does not permit lock-in
    "k-appeared",  # a file of K appeared while the gate ran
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
    """K's two files, in place, and the gate's verdict on them."""

    registered: Path
    record: Path
    verdict: LockInVerdict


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


def resolve_registration(repo: Path, prereg_text: str, given: str | None = None) -> str:
    """Return R in full: the pre-registration header's, which ``given`` must agree with.

    Raises
    ------
    KRefused
        With status 2, if the header records no R, ``given`` disagrees with it, or it is not a
        commit of ``repo``.
    """
    header = registration_commit(prereg_text)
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


def stage_k(verdict_dir: Path, out_dir: Path, registration: str) -> StagedK:
    """Compose K's two files, run the lock-in gate on them, and put them in ``out_dir``.

    Nothing is written to ``out_dir`` unless the gate permits lock-in.

    Raises
    ------
    KRefused
        With status 2 if a file of K exists in ``out_dir``; with status 1 if the gate does not
        permit lock-in.
    RegisteredCompositionError
        If a producer is missing, failing or not built
        (:func:`gcpsig.controls.runners.registered_writer.compose_registered`).
    """
    names = (Path(REGISTERED_REL).name, Path(CALIBRATION_RECORD_REL).name)
    targets = [out_dir / name for name in names]
    present = [str(t) for t in targets if t.exists()]
    if present:
        raise KRefused(2, "k-exists", [f"a file of K already exists: {present}"])
    values = compose_registered(verdict_dir, registration=registration)
    record = build_lock_record(verdict_dir, registration=registration)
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
    written: list[Path] = []
    try:
        for target, content in zip(targets, data, strict=True):
            with target.open("xb") as handle:
                handle.write(content)
            written.append(target)
    except FileExistsError:
        for path in written:
            path.unlink()
        raise KRefused(
            2, "k-appeared", ["a file of K appeared while the gate ran; nothing is left"]
        ) from None
    return StagedK(registered=targets[0], record=targets[1], verdict=verdict)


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
        f"{verdict_dir} there.",
    ]
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    """Stage K, or say why not."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument(
        "--verdicts", type=Path, required=True, help="the lock-in verdict directory"
    )
    parser.add_argument("--repo", type=Path, default=_REPO)
    parser.add_argument("--prereg", type=Path, default=None, help="default: REPO/" + PREREG_REL)
    parser.add_argument("--out-dir", type=Path, default=None, help="default: REPO/configs")
    parser.add_argument("--registration", default=None, help="R; must agree with the header's")
    args = parser.parse_args(argv)
    repo: Path = args.repo
    prereg = args.prereg or repo / PREREG_REL
    out_dir = args.out_dir or repo / Path(REGISTERED_REL).parent
    try:
        registration = resolve_registration(
            repo, prereg.read_text(encoding="utf-8"), args.registration
        )
        failures = freeze_failures(repo, registration)
        if failures:
            raise KRefused(2, "freeze", failures)
        staged = stage_k(args.verdicts, out_dir, registration)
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
