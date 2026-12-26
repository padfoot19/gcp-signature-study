"""Compare the main set's pseudorandom clone with an earlier build of it that did not finish.

The clone is one thing (amendment 2026-11-10, fifth entry): its draws follow from the locked seed
and the main set's files, so two commits that build it alike write the same bytes. The last
registration commit's code wrote the clone's daily files up to the first file it refuses, 2012-11-12
(§4.1, amendment 2026-12-26), in the order of their days. When the clone is built again those days
are compared here with the new build's, before that build is scanned.

Every daily file is read by its bytes. No value is read and no statistic computed.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from gcpsig.controls.pseudorandom_clone import CLONE_MARKER_NAME


@dataclass(frozen=True)
class CloneComparison:
    """An unfinished build's daily files against the whole build's of the same days."""

    #: Files that are in both, by their bytes the same.
    n_same: int
    #: Files that are in both with other bytes, and those in one alone.
    different: tuple[str, ...]
    only_earlier: tuple[str, ...]
    only_later: tuple[str, ...]
    #: The last file of the unfinished build, and how many the whole build holds after it.
    last_compared: str
    n_after: int

    @property
    def same(self) -> bool:
        """Whether each build holds the same files, byte for byte, up to the earlier's last."""
        return not (self.different or self.only_earlier or self.only_later)


def _sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def daily_hashes(directory: Path, *, complete: bool, threads: int = 8) -> dict[str, str]:
    """Return the SHA-256 of every file of a build of the clone but its label, by name.

    Raises
    ------
    ValueError
        If ``directory`` holds no label, so is no build of the clone; if its label does not say what
        ``complete`` does; or if it holds a directory, or no file but the label.
    """
    marker = directory / CLONE_MARKER_NAME
    if not marker.is_file():
        raise ValueError(f"{directory} holds no {CLONE_MARKER_NAME}: it is not a build of a clone")
    if json.loads(marker.read_text(encoding="utf-8")).get("complete") is not complete:
        finished = "that did not finish" if complete else "that finished"
        raise ValueError(f"{directory} is labelled a build {finished}")
    files = [p for p in sorted(directory.iterdir()) if p.name != CLONE_MARKER_NAME]
    if not files or not all(p.is_file() for p in files):
        raise ValueError(f"{directory} holds no file but its label, or a directory")
    with ThreadPoolExecutor(threads) as pool:
        digests = list(pool.map(_sha256, files))
    return {p.name: digest for p, digest in zip(files, digests, strict=True)}


def compare_hashes(earlier: Mapping[str, str], later: Mapping[str, str]) -> CloneComparison:
    """Compare two builds up to the earlier's last file; a daily file's name sorts by its day."""
    last = max(earlier)
    within = {name: digest for name, digest in later.items() if name <= last}
    both = earlier.keys() & within.keys()
    different = tuple(sorted(name for name in both if earlier[name] != within[name]))
    return CloneComparison(
        n_same=len(both) - len(different),
        different=different,
        only_earlier=tuple(sorted(earlier.keys() - within.keys())),
        only_later=tuple(sorted(within.keys() - earlier.keys())),
        last_compared=last,
        n_after=len(later) - len(within),
    )


def compare_with_unfinished(earlier: Path, later: Path) -> CloneComparison:
    """Compare an unfinished build's daily files with a whole build's.

    Raises
    ------
    ValueError
        As :func:`daily_hashes`, for a build that did not finish and one that did.
    """
    return compare_hashes(daily_hashes(earlier, complete=False), daily_hashes(later, complete=True))
