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
- ``docs/preregistration_design_notes.md`` 2026-12-06 (fourth entry), item 2: the commit chain.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Final

from gcpsig.audit.amendments import AmendmentEntry, load_entries, lock_date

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


def registration_commit(prereg_text: str) -> str | None:
    """Return R from the pre-registration's header, or ``None`` while it is a draft."""
    header = prereg_text.split("\n---", 1)[0]
    match = _HEADER_R.search(header)
    return match.group("sha") if match else None


def committed_registration(repo: Path, commit: str = "HEAD") -> str | None:
    """Return R as the pre-registration's header records it at ``commit`` in ``repo``.

    The header is read from the file as committed (``git show commit:docs/pre_registration.md``),
    not from the working tree, which no step's cleanliness check holds: an uncommitted header naming
    a commit as R would otherwise stand for a registration nobody committed. Review round 11
    closed this in the Phase-1 lock state (F-I3, ``348ea7ed``) and its wave 2 found the same read
    in the two lock-in scripts (``scripts/study1_lock_k.py``, ``scripts/study1_outcome.py``); all
    three read R here. The hash is returned as the header writes it, unresolved; ``None`` while
    the header is a draft.

    Raises
    ------
    RuntimeError
        If git cannot read the pre-registration at ``commit`` in ``repo``.
    """
    shown = _git(["show", f"{commit}:{PREREG_REL}"], Path(repo))
    if shown is None:
        raise RuntimeError(f"git cannot read {PREREG_REL} at {commit} in {repo}")
    return registration_commit(shown)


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


def calibration_commit(repo: Path) -> str | None:
    """Return K, the commit that first added ``configs/registered.yaml``, or ``None``."""
    out = _git(["log", "--diff-filter=A", "--format=%H", "--", REGISTERED_REL], repo)
    commits = (out or "").split()
    return commits[-1] if commits else None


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


def check_freeze(repo: Path | None = None) -> list[str]:
    """Return every freeze failure in ``repo`` (default: this repository); ``[]`` before lock.

    Raises
    ------
    RuntimeError
        If R is recorded but git cannot read it: the check cannot vouch for the freeze.
    """
    root = repo or _REPO_ROOT
    prereg_path = root / PREREG_REL
    prereg_text = prereg_path.read_text(encoding="utf-8")
    r = registration_commit(prereg_text)
    locked = lock_date(prereg_path)
    if r is None or locked is None:
        return []
    failures: list[str] = []
    at_r = _git(["show", f"{r}:{PREREG_REL}"], root)
    if at_r is None:
        raise RuntimeError(f"the registration commit {r} recorded in the header cannot be read")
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

    k = calibration_commit(root)
    if k is None:
        return failures
    own = (_git(["show", "--format=", "--name-only", k], root) or "").split()
    extra = sorted(set(own) - K_FILES)
    if extra:
        failures.append(f"the calibration commit {k[:12]} changes more than its two files: {extra}")
    code = _git(["diff", "--name-only", r, k, "--", "src/gcpsig", "configs"], root) or ""
    moved = sorted(
        path
        for path in code.split()
        if path not in K_FILES and not path.startswith("src/gcpsig/study2/")
    )
    if moved:
        failures.append(
            f"Study 1's code or configuration changed between R {r[:12]} and K {k[:12]}: {moved}"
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
