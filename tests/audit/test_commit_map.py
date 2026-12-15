"""``docs/commit_map.tsv`` names commits this repository has.

Oracle: git itself. The map was written by the tool that removed Study 2's files, and each kept
commit was then compared with its original outside this repository (every file, author, date, message
and parent). What can still go wrong here is the map and the history drifting apart, by a later
rewrite of either, and that is what these check.
"""

from __future__ import annotations

import re
import subprocess

import pytest

from tests.audit.commit_map import ROOT, Row, commit_here, read_map

_HASH = re.compile(r"[0-9a-f]{40}")


def _history() -> set[str]:
    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(ROOT), *args], check=True, capture_output=True, text=True
        ).stdout

    if git("rev-parse", "--is-shallow-repository").strip() != "false":
        pytest.skip("a shallow checkout has no history to check the map against")
    return set(git("rev-list", "HEAD").split())


def test_every_row_is_two_full_hashes_and_a_known_kind() -> None:
    rows = read_map()
    assert rows
    assert all(_HASH.fullmatch(r.old) and _HASH.fullmatch(r.new) for r in rows)
    assert {r.kind for r in rows} == {"kept", "dropped"}


def test_every_original_commit_has_one_row_and_every_kept_one_its_own_commit() -> None:
    rows = read_map()
    kept = [r.new for r in rows if r.kind == "kept"]
    assert len({r.old for r in rows}) == len(rows)
    assert len(set(kept)) == len(kept)
    assert {r.new for r in rows if r.kind == "dropped"} <= set(kept)


def test_every_commit_the_map_gives_is_in_this_history() -> None:
    missing = sorted({r.new for r in read_map()} - _history())
    assert missing == []


def test_a_shortened_old_hash_gives_its_commit_and_another_hash_itself() -> None:
    rows = [Row("a" * 40, "b" * 40, "kept"), Row("ab" + "c" * 38, "d" * 40, "kept")]
    assert commit_here("aaaaaaa", rows) == "b" * 40
    assert commit_here("b" * 40, rows) == "b" * 40
    with pytest.raises(ValueError):
        commit_here("a", rows)
