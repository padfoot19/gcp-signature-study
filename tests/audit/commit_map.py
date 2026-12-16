"""Commit hashes before and after the repository split, read from ``docs/commit_map.tsv``.

Study 2 was removed from every commit of this repository on 2026-12-15, before the registration
commit, so every later hash changed. The documents and job files keep the hashes they were written
with; this maps each one to the commit it names here, and reads a file at it.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Final, NamedTuple

import pytest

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


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=False
    )


def commit_in_history(sha: str) -> str:
    """Return the full hash of the commit ``sha`` names here, a hash from before the split or not.

    Skips the calling test in a shallow checkout or outside a repository, where an old commit
    cannot be read. Fails it when the whole history is here and the commit is not: eighteen tests
    skipped on that after the split, and only a count of the skips showed it (2026-12-16).
    """
    shallow = _git("rev-parse", "--is-shallow-repository")
    if shallow.returncode != 0 or shallow.stdout.strip() != "false":
        pytest.skip("this checkout has no full history to read an old commit in")
    found = _git("rev-parse", "--verify", "-q", f"{commit_here(sha, read_map())}^{{commit}}")
    if found.returncode != 0:
        pytest.fail(f"{sha} is not a commit of this repository, nor of {MAP.name}")
    return found.stdout.strip()


def file_at(sha: str, path: str) -> str:
    """Return ``path``'s text at the commit ``sha`` names here (:func:`commit_in_history`)."""
    commit = commit_in_history(sha)
    shown = _git("show", f"{commit}:{path}")
    if shown.returncode != 0:
        pytest.fail(f"{path} cannot be read at {sha}: {shown.stderr.strip()}")
    return shown.stdout
