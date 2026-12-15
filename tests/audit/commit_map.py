"""Commit hashes before and after the repository split, read from ``docs/commit_map.tsv``.

Study 2 was removed from every commit of this repository on 2026-12-15, before the registration
commit, so every later hash changed. The documents and job files keep the hashes they were written
with; this maps each one to the commit it names here.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final, NamedTuple

ROOT: Final[Path] = Path(__file__).resolve().parents[2]
MAP: Final[Path] = ROOT / "docs" / "commit_map.tsv"


class Row(NamedTuple):
    """One commit of the undivided repository."""

    old: str
    new: str
    kind: str


def read_map(path: Path = MAP) -> list[Row]:
    """Return the map's rows, in the undivided repository's order."""
    rows = [
        Row(*line.split("\t"))
        for line in path.read_text(encoding="utf-8").splitlines()
        if not line.startswith("#")
    ]
    return rows


def commit_here(sha: str, rows: list[Row]) -> str:
    """Return the commit ``sha`` names in this repository.

    A hash from before the split, full or shortened, gives the commit that stands for it here; any
    other is returned as it is.

    Raises
    ------
    ValueError
        If a shortened hash fits two commits of the map.
    """
    hits = {row.new for row in rows if row.old.startswith(sha)}
    if len(hits) > 1:
        raise ValueError(f"{sha} names {len(hits)} commits of {MAP.name}")
    return hits.pop() if hits else sha
