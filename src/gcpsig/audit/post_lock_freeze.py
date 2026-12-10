"""The post-lock freeze, machine-checked (the Lock-in clause, as amended 2026-11-13, third entry).

After the registration commit R:
- a change to Appendix A, to a §7 subsection (§7's decision rules) or to §4.3 (the sample splits)
  of ``docs/pre_registration.md`` needs an amendment entry dated after the lock date that names it
  in its "Sections affected" field;
- Study 1's code (``src/gcpsig/`` outside ``study2/``) and its configuration (``configs/``) may not
  change between R and the calibration commit K, except for K's own two files.

After K, the calibration commit:
- K changes nothing but ``configs/registered.yaml`` and the calibration lock record;
- a later change to ``configs/registered.yaml`` needs a post-lock amendment that names it.

**Dormant before registration.** R is read from the pre-registration's header ("registration
commit R" followed by a backticked hash) and the lock date from its ``**Date:**`` line. While the
document is a draft neither exists and every check returns no failure. K is the commit that first
added ``configs/registered.yaml``. The checks switch on as each is recorded, with nothing else to
set.

**A new registration commit R′** (the Lock-in clause, "How R′ is made, recorded and checked";
amendment 2026-12-10, seventh entry, clarifying amendment 2026-12-08, sixth entry). When §11's check
2 fails on the code, the fix is a new registration commit R′, recorded at the top of the document
after R in the same form, with its amendment entry named beside it. The header then holds a chain of
registration commits (:func:`registration_chain`), and the one recorded last is in force
(:func:`registration_commit`). Each later one descends from the one before it, and outside ``docs/``
differs from it by exactly the paths its entry lists under "Files the fix changes"
(:func:`fix_failures`). The calibration commit in force is the first commit after the registration
commit in force that adds ``configs/registered.yaml`` (:func:`calibration_in_force`), so until K′ is
made no step the clause orders after K runs. The frozen regions are read against the first R, and
the K checks against the registration commit in force (:func:`check_freeze`). With R alone recorded,
every reader reads as it did before the route was built.

**The era check's commit chain** (:func:`commit_chain_failures`). Phase 1's clone, cleaning and
reproduction are each held to one commit, and §7.8-D2's era freeze is committed after K, between
the cleaning and the reproduction (amendment 2026-12-05, second entry). By the owner's decision of
2026-12-06 the chain accepts an artefact made at an earlier commit whose only difference from the
run's commit is the freeze file, :data:`ERA_FREEZE_REL`, and stays strict about everything else.

References
----------
- ``docs/pre_registration.md``, the Lock-in clause ("Two commits", "The freeze is machine-checked");
  §7.8-D2.
- ``docs/amendments.md`` 2026-11-13 (third entry), 2026-12-05 (second entry); the registry entries
  ``s1-post-lock-freeze`` and ``s1-era-uniformity-check``.
- ``docs/pre_registration.md``, the Lock-in clause ("A new registration commit R′, when §11's check
  2 fails on the code"; "How R′ is made, recorded and checked"); ``docs/amendments.md``
  2026-12-08 (sixth entry) and amendment 2026-12-10, seventh entry; the registry entry
  ``s1-phase1-post-r-code-fix-route``.
- ``docs/preregistration_design_notes.md`` 2026-12-06 (fourth entry), item 2: the commit chain.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from gcpsig.audit._text import field_text
from gcpsig.audit.amendments import AmendmentEntry, entries_from_text, load_entries, lock_date

_REPO_ROOT: Final = Path(__file__).resolve().parents[3]
PREREG_REL: Final[str] = "docs/pre_registration.md"
AMENDMENTS_REL: Final[str] = "docs/amendments.md"
REGISTERED_REL: Final[str] = "configs/registered.yaml"
#: The calibration lock record K adds beside ``registered.yaml``: the manifest of every lock-in
#: verdict file (path, SHA-256, the commit it ran at, size).
CALIBRATION_RECORD_REL: Final[str] = "configs/calibration_lock_record.yaml"
#: The only files K may change.
K_FILES: Final[frozenset[str]] = frozenset({REGISTERED_REL, CALIBRATION_RECORD_REL})
#: §7.8-D2's era freeze, where it is committed (``gcpsig.controls.era_freeze.FREEZE_REL`` is this
#: path): the one file by which a run's commit may differ from the earlier commit that made a
#: Phase-1 artefact it reads (:func:`commit_chain_failures`).
ERA_FREEZE_REL: Final[str] = "configs/era_freeze.json"
#: The statuses ``git diff --name-status`` gives the freeze that leave the run's commit holding it.
_FREEZE_HELD: Final[frozenset[str]] = frozenset({"A", "M"})
_FULL_COMMIT = re.compile(r"[0-9a-f]{40}")

_HEADER_R = re.compile(r"registration commit R[^`\n]*`(?P<sha>[0-9a-f]{7,40})`")
_H2 = re.compile(r"(?m)^## ")
_H3 = re.compile(r"(?m)^### ")

#: The field of a later registration commit's amendment entry that lists every path its fix changes
#: outside ``docs/`` (the Lock-in clause, "How R′ is made, recorded and checked"; amendment
#: 2026-12-10, seventh entry). The field runs from its bold marker to the end of its paragraph or
#: the next line that opens with a bold label, and every backticked token in it is one path, written
#: from the repository's top level. The decided text names the field and not its layout; this is the
#: layout the log writes its other path lists in (its "Sections affected" fields).
FIX_FIELD: Final[str] = "Files the fix changes"
_FIX_MARKER = re.compile(r"\*\*Files the fix changes:\*\*|\*\*Files the fix changes\*\*:")
_NEXT_LABEL = re.compile(r"(?m)^\*\*")
_BACKTICKED = re.compile(r"`([^`\n]+)`")
#: The amendment entry named beside a later registration commit's hash, in the form this document
#: names an entry: "amendment 2027-03-01" for a date's first, "amendment 2027-03-01, second
#: entry" for the others.
_ENTRY_NAMED = re.compile(r"amendment (?P<date>\d{4}-\d{2}-\d{2})(?:,\s+(?P<word>[a-z-]+) entry)?")
#: The tree the fix check does not hold: where R′ carries its entry and the protocol text it
#: changes.
FIX_UNHELD_PREFIX: Final[str] = "docs/"


def _header(prereg_text: str) -> str:
    return prereg_text.split("\n---", 1)[0]


def registration_chain(prereg_text: str) -> tuple[str, ...]:
    """Return every registration commit the header records, in order: R first, the one in force last.

    The header records R and then each later registration commit R′ in the same form, "the
    registration commit R′ `<hash>`" (the Lock-in clause, amendment 2026-12-10, seventh entry).
    Empty while the document is a draft. The hashes are returned as the header writes them,
    unresolved.
    """
    return tuple(match.group("sha") for match in _HEADER_R.finditer(_header(prereg_text)))


def registration_commit(prereg_text: str) -> str | None:
    """Return the registration commit in force, the header's last, or ``None`` while it is a draft.

    With R alone recorded, R. With a later registration commit R′ recorded after it, R′: "the commit
    recorded last is the registration commit in force" (amendment 2026-12-10, seventh entry). Until
    that reading this returned the header's first match.
    """
    chain = registration_chain(prereg_text)
    return chain[-1] if chain else None


def committed_prereg(repo: Path, commit: str = "HEAD") -> str:
    """Return the pre-registration's text as committed at ``commit`` in ``repo``.

    Raises
    ------
    RuntimeError
        If git cannot read the pre-registration at ``commit`` in ``repo``.
    """
    shown = _git(["show", f"{commit}:{PREREG_REL}"], Path(repo))
    if shown is None:
        raise RuntimeError(f"git cannot read {PREREG_REL} at {commit} in {repo}")
    return shown


def committed_registration(repo: Path, commit: str = "HEAD") -> str | None:
    """Return R as the pre-registration's header records it at ``commit`` in ``repo``.

    The header is read from the file as committed (``git show commit:docs/pre_registration.md``),
    not from the working tree, which no step's cleanliness check holds: an uncommitted header naming
    a commit as R would otherwise stand for a registration nobody committed. Review round 11
    closed this in the Phase-1 lock state (F-I3, ``348ea7ed``) and its wave 2 found the same read
    in the two lock-in scripts (``scripts/study1_lock_k.py``, ``scripts/study1_outcome.py``); all
    three read R here. The hash is returned as the header writes it, unresolved; ``None`` while
    the header is a draft. With a later registration commit R′ recorded, it is R′, the one in force
    (:func:`registration_commit`).

    Raises
    ------
    RuntimeError
        If git cannot read the pre-registration at ``commit`` in ``repo``.
    """
    return registration_commit(committed_prereg(repo, commit))


def committed_registration_chain(repo: Path, commit: str = "HEAD") -> tuple[str, ...]:
    """Return every registration commit the header records at ``commit`` in ``repo``, R first.

    Read from the file as committed, as :func:`committed_registration` reads the one in force.

    Raises
    ------
    RuntimeError
        If git cannot read the pre-registration at ``commit`` in ``repo``.
    """
    return registration_chain(committed_prereg(repo, commit))


def frozen_regions(prereg_text: str) -> dict[str, str]:
    """Return each frozen region's text, keyed by the name an amendment uses for it.

    Every ``### 7.N`` subsection of §7 (``"§7.N"``), §4.3 (``"§4.3"``) and Appendix A
    (``"Appendix A"``).
    """
    regions: dict[str, str] = {}
    sections = _H2.split(prereg_text)
    for section in sections:
        title = section.split("\n", 1)[0]
        if title.startswith("Appendix A"):
            regions["Appendix A"] = section
        elif title.startswith(("7.", "4.")):
            for sub in _H3.split(section)[1:]:
                number = sub.split(" ", 1)[0]
                if (title.startswith("7.") and number.startswith("7.")) or number == "4.3":
                    regions[f"§{number}"] = sub
    return regions


def _named(entry: AmendmentEntry, name: str) -> bool:
    field = entry.sections_field or ""
    if name.startswith("§"):
        # "§7.4" is named by "§7.4" or by its whole section, "§7"; not by "§7.41" or "§7.4.1",
        # and a sentence's full stop after "§7" still names it.
        whole = name.split(".", 1)[0]
        return any(
            re.search(rf"{re.escape(token)}(?!\.?\d)", field) is not None for token in (name, whole)
        )
    return name in field


def _post_lock_entries(entries: list[AmendmentEntry], locked: str) -> list[AmendmentEntry]:
    return [e for e in entries if (e.heading[:10] > locked)]


def _git(args: list[str], repo: Path) -> str | None:
    try:
        result = subprocess.run(
            ["git", *args], cwd=repo, capture_output=True, text=True, timeout=60, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout if result.returncode == 0 else None


def calibration_commit(repo: Path, registration: str | None = None) -> str | None:
    """Return K, the first commit that adds ``configs/registered.yaml``, or ``None``.

    With ``registration``, the first commit after it that adds the file, among the commits of HEAD's
    history that ``registration`` does not hold (``git log registration..HEAD``): "the calibration
    commit in force is the first commit after it [the registration commit in force] that adds
    ``configs/registered.yaml``" (amendment 2026-12-10, seventh entry). So K′, added again after R′,
    is read, and K, which R′ holds in its history, is not. Without it, the first commit of HEAD's
    history that adds the file, as K has been read since amendment 2026-11-13 (third entry). The
    readers choose between the two by the header (:func:`calibration_in_force`).

    Not the newest commit that adds it: a delete and re-add after K would then move K silently.
    """
    since = [] if registration is None else [f"{registration}..HEAD"]
    out = _git(["log", "--diff-filter=A", "--format=%H", *since, "--", REGISTERED_REL], repo)
    commits = (out or "").split()
    return commits[-1] if commits else None


def calibration_in_force(repo: Path, chain: Sequence[str]) -> str | None:
    """Return the calibration commit in force for the header's registration ``chain``, or ``None``.

    With a later registration commit R′ recorded (two or more in ``chain``), the first commit after
    the one in force, ``chain[-1]``, that adds ``configs/registered.yaml``: K′, ``None`` until it is
    made (amendment 2026-12-10, seventh entry). With R alone, or none, the first commit of HEAD's
    history that adds it, as before: with R alone the two readings agree on every history in which K
    comes after R, and on one in which the file was added at or before R this keeps reading that
    commit as K, which every reader refuses as not descending from R (review round 11, O-I4). The
    Phase-1 lock state, the freeze check, the outcome composer and the eight job files read K this
    way.
    """
    return calibration_commit(repo, chain[-1] if len(chain) > 1 else None)


def commit_chain_failures(made_at: object, run_at: str, repo: Path | None = None) -> list[str]:
    """Return why a run at ``run_at`` may not read an artefact made at ``made_at``; empty if it may.

    The era check's single-commit chain, as the owner decided it on 2026-12-06
    (``docs/preregistration_design_notes.md`` 2026-12-06, fourth entry, item 2). Phase 1's clone,
    cleaning and reproduction are each held to one commit: a step reading one of them was held to
    the commit it was made at. §7.8-D2's freeze is committed after the cleaning and before the
    reproduction (amendment 2026-12-05, second entry), so the steps after it run at the freeze
    commit F and read a clone and a cleaning made before it. The chain accepts:

    - ``made_at`` equal to ``run_at``, as before; or
    - ``made_at`` a full commit hash, an ancestor of ``run_at``, where ``git diff --name-status
      --no-renames made_at run_at`` lists exactly one path, :data:`ERA_FREEZE_REL`, added or
      modified, so that ``run_at`` holds the freeze.

    It stays strict about everything else, and refuses: a ``made_at`` that is not a full commit
    hash, or that git cannot read; one that is not an ancestor of ``run_at`` (a later commit, or
    one off its history); one whose tree is ``run_at``'s own, with no freeze between them; and one
    that differs by any other path, by the freeze and another path, by the freeze at another path,
    or by the freeze's deletion. Renames are not detected, so a freeze moved to or from another
    path is two paths.

    ``repo`` is the repository the commits are in: by default this one, read at call time. Git is
    run as the freeze check runs it (no ``-C``); where it cannot run, the artefact is refused.
    """
    if made_at == run_at:
        return []
    if not isinstance(made_at, str) or _FULL_COMMIT.fullmatch(made_at) is None:
        return [f"{made_at!r} is not a full commit hash"]
    root = _REPO_ROOT if repo is None else repo
    if _git(["merge-base", "--is-ancestor", made_at, run_at], root) is None:
        return [f"{made_at[:12]} is not an earlier commit of {run_at[:12]}'s history"]
    listed = _git(["diff", "--name-status", "--no-renames", made_at, run_at], root)
    if listed is None:
        return [f"git cannot compare {made_at[:12]} with {run_at[:12]}"]
    changes = [line.partition("\t") for line in listed.splitlines() if line.strip()]
    paths = sorted(path for _status, _tab, path in changes)
    if paths != [ERA_FREEZE_REL]:
        return [
            f"{made_at[:12]} differs from {run_at[:12]} by {paths}, not by {ERA_FREEZE_REL} alone"
        ]
    status = changes[0][0]
    if status not in _FREEZE_HELD:
        return [f"{run_at[:12]} does not hold {ERA_FREEZE_REL} (git diff reads {status!r})"]
    return []


def _named_beside(prereg_text: str, index: int) -> tuple[str, str | None] | None:
    """Return the amendment entry the header names beside its ``index``-th registration commit.

    ``(date, ordinal word)``, the word ``None`` for a date's first entry named without one; ``None``
    if the text after the hash, up to the next registration commit or the end of its line, names
    no entry.
    """
    header = _header(prereg_text)
    matches = list(_HEADER_R.finditer(header))
    start = matches[index].end()
    line_end = header.find("\n", start)
    stops = [len(header) if line_end == -1 else line_end]
    if index + 1 < len(matches):
        stops.append(matches[index + 1].start())
    named = _ENTRY_NAMED.search(header, start, min(stops))
    if named is None:
        return None
    return named.group("date"), named.group("word")


def _entry_of(amendments_text: str, date: str, word: str | None) -> list[AmendmentEntry]:
    """Every entry of the log headed with ``date`` and the ordinal ``word`` (a first one: none)."""
    first = word in (None, "first")
    found: list[AmendmentEntry] = []
    for entry in entries_from_text(amendments_text):
        heading = re.match(
            rf"{re.escape(date)}(?: \((?P<word>[a-z-]+) entry\))?(?=\s|$)", entry.heading
        )
        if heading is None:
            continue
        own = heading.group("word")
        if (own in (None, "first")) if first else own == word:
            found.append(entry)
    return found


def declared_fix_files(entry: AmendmentEntry) -> tuple[str, ...] | None:
    """Return the paths an entry lists under "Files the fix changes", or ``None`` with no field.

    Every backticked token in the field is a path (:data:`FIX_FIELD`).
    """
    text = field_text(entry.body, _FIX_MARKER, _NEXT_LABEL)
    if text is None:
        return None
    return tuple(sorted({token.strip() for token in _BACKTICKED.findall(text)}))


def _changed_paths(older: str, newer: str, repo: Path) -> list[str] | None:
    """Every path that differs between ``older`` and ``newer``, renames as two; ``None`` if unread."""
    out = _git(["diff", "--name-only", "--no-renames", "-z", older, newer], repo)
    return None if out is None else [path for path in out.split("\0") if path]


def resolve_commit(repo: Path, rev: str) -> str | None:
    """Return ``rev`` as a full commit hash of ``repo``, or ``None`` if git cannot read it."""
    out = _git(["rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}"], repo)
    return out.strip() if out and _FULL_COMMIT.fullmatch(out.strip()) else None


def descends_from(repo: Path, older: str, newer: str) -> bool:
    """Whether ``older`` is ``newer`` or an ancestor of it in ``repo``."""
    return _git(["merge-base", "--is-ancestor", older, newer], repo) is not None


def fix_changed_paths(repo: Path, older: str, newer: str) -> list[str] | None:
    """Return the paths outside ``docs/`` that differ between two registration commits, sorted.

    What :func:`fix_failures` compares with the declared list: the files the fix changes. ``None``
    if git cannot compare them.
    """
    changed = _changed_paths(older, newer, repo)
    if changed is None:
        return None
    return sorted(path for path in changed if not path.startswith(FIX_UNHELD_PREFIX))


def files_at(repo: Path, commit: str, under: str) -> list[str] | None:
    """Return every file ``commit`` holds under the directory ``under``, sorted; ``None`` if unread."""
    out = _git(["ls-tree", "-r", "-z", "--name-only", commit, "--", under], repo)
    return None if out is None else sorted(path for path in out.split("\0") if path)


def file_at(repo: Path, commit: str, rel: str) -> str | None:
    """Return the text of ``rel`` as ``commit`` holds it in ``repo``, or ``None``."""
    return _git(["show", f"{commit}:{rel}"], repo)


def fix_failures(repo: Path, prereg_text: str) -> list[str]:
    """Return why a later registration commit is not the one before it with its fix alone.

    The Lock-in clause, "How R′ is made, recorded and checked" (amendment 2026-12-10, seventh
    entry): R′ descends from the commit at which check 2 failed, and "Its entry lists, under 'Files
    the fix changes', every path the fix changes outside ``docs/``, and the paths outside ``docs/``
    that differ between R and R′ must be exactly those: that is the machine check that its code
    differs from R's by the fix alone." For each registration commit the header records after the
    first, against the one before it ("A second such failure needs its own new registration commit,
    under the same rule, with R′ in R's place"):

    - it must be a commit of ``repo`` and descend from the one before (the commit at which check 2
      failed descends from K, and K from R);
    - the header names its amendment entry beside it, in the form this document names entries
      (:data:`_ENTRY_NAMED`), and the log as R′ commits it (``git show R′:docs/amendments.md``)
      holds exactly one entry of that name, with the field :data:`FIX_FIELD`;
    - the paths outside ``docs/`` that differ between the two (``git diff --name-only
      --no-renames``) are exactly the paths that field lists: a path changed and not listed fails,
      and so does one listed and not changed, a path under ``docs/`` among them.

    Empty with R alone, or none, recorded. The freeze check (:func:`check_freeze`), the Phase-1
    lock state (:func:`gcpsig.acquisition.phase1_run.read_lock_state`) and the lock-in gate
    (:func:`gcpsig.controls.runners.aggregator.carry_over_reading`) read it.
    """
    chain = registration_chain(prereg_text)
    failures: list[str] = []
    for index in range(1, len(chain)):
        before, after = chain[index - 1], chain[index]
        label = f"the registration commit {after[:12]} recorded after {before[:12]}"
        if _git(["rev-parse", "--verify", "--quiet", f"{after}^{{commit}}"], repo) is None:
            failures.append(f"{label} is not a commit git can read")
            continue
        if _git(["merge-base", "--is-ancestor", before, after], repo) is None:
            failures.append(f"{label} does not descend from it")
        named = _named_beside(prereg_text, index)
        if named is None:
            failures.append(f"the header names no amendment entry beside {label}")
            continue
        date, word = named
        name = f"amendment {date}" + (f", {word} entry" if word else "")
        log = _git(["show", f"{after}:{AMENDMENTS_REL}"], repo)
        found = [] if log is None else _entry_of(log, date, word)
        if len(found) != 1:
            failures.append(
                f"{AMENDMENTS_REL} at {after[:12]} holds {len(found)} entries named {name}, "
                f"the entry the header names beside {label}, not one"
            )
            continue
        declared = declared_fix_files(found[0])
        if declared is None:
            failures.append(f"{name} has no field '{FIX_FIELD}'")
            continue
        changed = fix_changed_paths(repo, before, after)
        if changed is None:
            failures.append(f"git cannot compare {before[:12]} with {after[:12]}")
            continue
        held = set(changed)
        undeclared = sorted(held - set(declared))
        unchanged = sorted(set(declared) - held)
        if undeclared:
            failures.append(
                f"{label} changes {undeclared} outside {FIX_UNHELD_PREFIX}, which {name} does not "
                f"list under '{FIX_FIELD}'"
            )
        if unchanged:
            failures.append(
                f"{name} lists {unchanged} under '{FIX_FIELD}', which {label} does not change "
                f"outside {FIX_UNHELD_PREFIX}"
            )
    return failures


def check_freeze(repo: Path | None = None) -> list[str]:
    """Return every freeze failure in ``repo`` (default: this repository); ``[]`` before lock.

    With a later registration commit R′ recorded (amendment 2026-12-10, seventh entry), the frozen
    regions are still read against the first R ("A change since the first registration to Appendix
    A, to §7's decision rules or to §4.3's splits still needs an amendment entry naming it"), each
    later registration commit is held to its fix (:func:`fix_failures`), and the K checks read the
    calibration commit in force (:func:`calibration_in_force`) against the registration commit in
    force.

    Raises
    ------
    RuntimeError
        If a registration commit is recorded but git cannot read it: the check cannot vouch for the
        freeze.
    """
    root = repo or _REPO_ROOT
    prereg_path = root / PREREG_REL
    prereg_text = prereg_path.read_text(encoding="utf-8")
    chain = registration_chain(prereg_text)
    locked = lock_date(prereg_path)
    if not chain or locked is None:
        return []
    r, in_force = chain[0], chain[-1]
    failures: list[str] = []
    at_r = _git(["show", f"{r}:{PREREG_REL}"], root)
    if at_r is None:
        raise RuntimeError(f"the registration commit {r} recorded in the header cannot be read")
    for later in chain[1:]:
        if _git(["rev-parse", "--verify", "--quiet", f"{later}^{{commit}}"], root) is None:
            raise RuntimeError(
                f"the registration commit {later} recorded in the header cannot be read"
            )
    entries = _post_lock_entries(load_entries(root / AMENDMENTS_REL), locked)
    then, now = frozen_regions(at_r), frozen_regions(prereg_text)
    for name in sorted(set(then) | set(now)):
        if then.get(name) == now.get(name):
            continue
        if not any(_named(e, name) for e in entries):
            failures.append(
                f"{name} of {PREREG_REL} changed after the registration commit {r[:12]} with no "
                f"amendment dated after the lock ({locked}) naming it"
            )

    failures.extend(fix_failures(root, prereg_text))

    k = calibration_in_force(root, chain)
    if k is None:
        return failures
    own = (_git(["show", "--format=", "--name-only", k], root) or "").split()
    extra = sorted(set(own) - K_FILES)
    if extra:
        failures.append(f"the calibration commit {k[:12]} changes more than its two files: {extra}")
    code = _git(["diff", "--name-only", in_force, k, "--", "src/gcpsig", "configs"], root) or ""
    moved = sorted(
        path
        for path in code.split()
        if path not in K_FILES and not path.startswith("src/gcpsig/study2/")
    )
    if moved:
        failures.append(
            f"Study 1's code or configuration changed between R {in_force[:12]} and K {k[:12]}: "
            f"{moved}"
        )
    at_k = _git(["show", f"{k}:{REGISTERED_REL}"], root)
    registered = root / REGISTERED_REL
    current = registered.read_text(encoding="utf-8") if registered.exists() else None
    if current != at_k and not any(_named(e, REGISTERED_REL) for e in entries):
        failures.append(
            f"{REGISTERED_REL} changed after the calibration commit {k[:12]} with no amendment "
            f"dated after the lock ({locked}) naming it"
        )
    return failures
