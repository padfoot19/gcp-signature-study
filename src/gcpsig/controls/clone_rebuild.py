"""Compare two builds of the main set's pseudorandom clone, by the hashes of their files alone.

The clone is one thing (amendment 2026-11-10, fifth entry): its draws follow from the locked seed
and the main set's files, so two commits that build it alike write the same bytes. The clone of the
last registration commit and calibration commit K is built again when a later registration commit is
in force (the Lock-in clause as amended 2026-12-26), and the two are compared here before the later
one is scanned.

Every file under the two directories of daily files, and under the two cleaned archives, is read by
its bytes, except each directory's label (``PSEUDORANDOM_CLONE.json``), which names the commit and
the paths it was built at. No value is read and no statistic computed.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from gcpsig.controls.pseudorandom_clone import CLONE_MARKER_NAME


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
    """Return the SHA-256 of every file under ``directory`` but its label, by its relative path.

    Raises
    ------
    ValueError
        If ``directory`` holds no label, so is no build of the clone, or no other file.
    """
    if not (directory / CLONE_MARKER_NAME).is_file():
        raise ValueError(f"{directory} holds no {CLONE_MARKER_NAME}: it is not a build of a clone")
    files = [p for p in sorted(directory.rglob("*")) if p.is_file() and p.name != CLONE_MARKER_NAME]
    if not files:
        raise ValueError(f"{directory} holds no file but its label")
    with ThreadPoolExecutor(threads) as pool:
        digests = list(pool.map(_sha256, files))
    return {p.relative_to(directory).as_posix(): d for p, d in zip(files, digests, strict=True)}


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
