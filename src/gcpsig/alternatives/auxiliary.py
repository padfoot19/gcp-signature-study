"""§11's locked auxiliary datasets: each one's SHA-256 frozen at R, and checked where it is read.

Implements ``docs/pre_registration.md`` §11 ("Auxiliary-data integrity": each locked auxiliary
dataset is "captured at registration, hashed, and frozen") and §10's auxiliary-data contingency ("A
locked auxiliary dataset (§11) cannot be obtained or fails integrity verification. The dependent
test is demoted to exploratory or omitted, the dependency recorded").

**The manifest.** The expected SHA-256s are in ``configs/auxiliary_manifest.yaml``, committed at
R: they are §11's, frozen at registration, not §9's, so they are not in ``configs/registered.yaml``
(K). A dataset not yet frozen reads ``null`` there. A run treats it as a dataset that cannot be
obtained, as it does a file it cannot read or one whose bytes are not the frozen file's.

**Only its readers.** A dataset that fails demotes the primary tests that read it and stops nothing
else (the owner's decision of 2026-12-05, ``docs/preregistration_design_notes.md`` 2026-12-05,
battery-runner forks, item 2): the population raster → §6.9.2; the event-category coding and the
two raters' sheets it reconciles → §6.9.3; the egg-host file → §6.9.1 and §6.9.9 (families) and
§6.9.2 (sites). A dataset is read only after it passes; one that fails is not read at all.

References
----------
``docs/pre_registration.md`` §10, §11; ``docs/preregistration_design_notes.md`` 2026-12-05.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import yaml

#: Each locked dataset the battery reads, by its manifest key, with the words a reason names it by.
DATASETS: Final[dict[str, str]] = {
    "egghosts": "the locked egg-host file",
    "raster": "the GPW population raster",
    "event_category": "the locked event-category coding",
    "event_category_first": "the first rater's coding sheet",
    "event_category_second": "the second rater's coding sheet",
}
#: The primary tests each dataset's failure demotes: the tests that read it, and only those.
READERS: Final[dict[str, tuple[str, ...]]] = {
    "egghosts": ("§6.9.1", "§6.9.2", "§6.9.9"),
    "raster": ("§6.9.2",),
    "event_category": ("§6.9.3",),
    "event_category_first": ("§6.9.3",),
    "event_category_second": ("§6.9.3",),
}
#: The manifest, from the repository's root.
MANIFEST_REL: Final[Path] = Path("configs") / "auxiliary_manifest.yaml"
#: The manifest in this repository.
DEFAULT_MANIFEST_PATH: Final[Path] = Path(__file__).resolve().parents[3] / MANIFEST_REL

_SHA256: Final[re.Pattern[str]] = re.compile(r"[0-9a-f]{64}")


def read_manifest(path: Path) -> dict[str, str | None]:
    """Return the manifest: each dataset's frozen SHA-256, or ``None`` where none is frozen yet.

    Raises
    ------
    ValueError
        If the manifest's keys are not :data:`DATASETS`' or a value is neither ``null`` nor a
        lower-case hex SHA-256.
    """
    document = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(document, dict) or set(document) != set(DATASETS):
        found = sorted(document) if isinstance(document, dict) else document
        raise ValueError(f"the manifest's datasets are {found}, not {sorted(DATASETS)}")
    for name, digest in document.items():
        if digest is not None and not (isinstance(digest, str) and _SHA256.fullmatch(digest)):
            raise ValueError(f"the manifest's {name} is neither null nor a SHA-256: {digest!r}")
    return {name: document[name] for name in DATASETS}


@dataclass(frozen=True)
class Checked:
    """One dataset's check: its file, the SHA-256 read and the one frozen, and how it failed."""

    path: str
    sha256: str | None
    frozen: str | None
    failure: str | None


def check(path: Path, frozen: str | None) -> Checked:
    """Return a dataset's check against its frozen SHA-256: ``failure`` is ``None`` where it passes.

    It fails where its file cannot be read, where no SHA-256 is frozen for it, or where its bytes'
    SHA-256 is not the frozen one.
    """
    resolved = str(Path(path).resolve())
    try:
        digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError as unread:
        return Checked(resolved, None, frozen, f"cannot be read ({type(unread).__name__})")
    if frozen is None:
        return Checked(resolved, digest, None, "has no SHA-256 frozen at R")
    if digest != frozen:
        return Checked(
            resolved, digest, frozen, "fails its hash: its SHA-256 is not the frozen one"
        )
    return Checked(resolved, digest, frozen, None)


def demotions(failures: Mapping[str, str]) -> dict[str, str]:
    """Return each primary test a failed dataset demotes, by section, with §10's reason.

    ``failures`` holds each failed dataset's failure, by manifest key. A test two datasets fail is
    given both reasons.

    Raises
    ------
    ValueError
        If a failure names a dataset that is not :data:`DATASETS`'.
    """
    strangers = sorted(set(failures) - set(DATASETS))
    if strangers:
        raise ValueError(f"{strangers} are not the battery's locked datasets")
    out: dict[str, list[str]] = {}
    for name in DATASETS:
        if name in failures:
            reason = f"§10: {DATASETS[name]} {failures[name]} (§11)"
            for section in READERS[name]:
                out.setdefault(section, []).append(reason)
    return {section: "; ".join(reasons) for section, reasons in sorted(out.items())}
