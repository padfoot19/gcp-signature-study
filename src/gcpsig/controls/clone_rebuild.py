"""Compare two builds of the main set's pseudorandom clone, by the hashes of their files alone.

The clone is one thing (amendment 2026-11-10, fifth entry): its draws follow from the locked seed
and the main set's files, so two commits that build it alike write the same bytes. The clone of the
last registration commit and calibration commit K is built again when a later registration commit is
in force (the Lock-in clause as amended 2026-12-26), and the two are compared here before the later
one is scanned.

Every file under the two directories of daily files, and under the two cleaned archives, is read by
its bytes. Each directory's label (``PSEUDORANDOM_CLONE.json``) is compared without the lines that
name the commit and the paths it was built at (:data:`BUILT_AT`); what is left of the daily files'
label lists the SHA-256 of each real file the clone was made from, so two builds that are the same
also read the same files. No value is read and no statistic computed.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from gcpsig.controls.pseudorandom_clone import CLONE_MARKER_NAME

#: The fields of a label that say where and at which commit a build was made, and the one that is
#: the hash of a label holding such a field.
BUILT_AT: Final[frozenset[str]] = frozenset(
    {"git_head", "source_directory", "clone_directory", "clone_label_sha256"}
)


@dataclass(frozen=True)
class CloneComparison:
    """Two builds of the clone, file for file."""

    #: Files that are in both, by their bytes the same.
    n_same: int
    #: Files that are in both with other bytes, and those in one alone.
    different: tuple[str, ...]
    only_first: tuple[str, ...]
    only_second: tuple[str, ...]

    @property
    def same(self) -> bool:
        """Whether every file of either build is in the other with the same bytes."""
        return not (self.different or self.only_first or self.only_second)


def _sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def clone_hashes(directory: Path, threads: int = 8) -> dict[str, str]:
    """Return the SHA-256 of every file under ``directory``, by its relative path.

    The label's is of its content without :data:`BUILT_AT`.

    Raises
    ------
    ValueError
        If ``directory`` holds no label, so is no build of the clone, a label that does not say the
        build is complete, or no other file.
    """
    marker = directory / CLONE_MARKER_NAME
    if not marker.is_file():
        raise ValueError(f"{directory} holds no {CLONE_MARKER_NAME}: it is not a build of a clone")
    label = json.loads(marker.read_text(encoding="utf-8"))
    if label.get("complete") is not True:
        raise ValueError(f"{directory} is labelled a build that did not finish")
    kept = {k: v for k, v in label.items() if k not in BUILT_AT}
    files = [p for p in sorted(directory.rglob("*")) if p.is_file() and p.name != CLONE_MARKER_NAME]
    if not files:
        raise ValueError(f"{directory} holds no file but its label")
    with ThreadPoolExecutor(threads) as pool:
        digests = list(pool.map(_sha256, files))
    hashes = {p.relative_to(directory).as_posix(): d for p, d in zip(files, digests, strict=True)}
    said = json.dumps(kept, sort_keys=True).encode("utf-8")
    return {**hashes, CLONE_MARKER_NAME: hashlib.sha256(said).hexdigest()}


def compare_hashes(first: Mapping[str, str], second: Mapping[str, str]) -> CloneComparison:
    """Return which files two builds share, and which they do not."""
    both = first.keys() & second.keys()
    different = tuple(sorted(name for name in both if first[name] != second[name]))
    return CloneComparison(
        n_same=len(both) - len(different),
        different=different,
        only_first=tuple(sorted(first.keys() - second.keys())),
        only_second=tuple(sorted(second.keys() - first.keys())),
    )


def compare_builds(first: Sequence[Path], second: Sequence[Path]) -> tuple[CloneComparison, ...]:
    """Compare two builds directory by directory, in the order given.

    Raises
    ------
    ValueError
        If the builds have not as many directories, if one directory is given as both, or as
        :func:`clone_hashes`.
    """
    pairs = list(zip(first, second, strict=True))
    for a, b in pairs:
        if a.resolve() == b.resolve():
            raise ValueError(f"{a} is given as both builds")
    return tuple(compare_hashes(clone_hashes(a), clone_hashes(b)) for a, b in pairs)
