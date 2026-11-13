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

References
----------
- ``docs/pre_registration.md``, the Lock-in clause ("Two commits", "The freeze is machine-checked").
- ``docs/amendments.md`` 2026-11-13 (third entry); the registry entry ``s1-post-lock-freeze``.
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

_HEADER_R = re.compile(r"registration commit R[^`\n]*`(?P<sha>[0-9a-f]{7,40})`")
_H2 = re.compile(r"(?m)^## ")
_H3 = re.compile(r"(?m)^### ")


def registration_commit(prereg_text: str) -> str | None:
    """Return R from the pre-registration's header, or ``None`` while it is a draft."""
    header = prereg_text.split("\n---", 1)[0]
    match = _HEADER_R.search(header)
    return match.group("sha") if match else None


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
            re.search(rf"{re.escape(token)}(?!\.?\d)", field) is not None
            for token in (name, whole)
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
