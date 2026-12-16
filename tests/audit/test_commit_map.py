"""``docs/commit_map.tsv`` names commits this repository has.

Oracle: git itself. The map was written by the tool that removed Study 2's files, and each kept
commit was then compared with its original outside this repository (every file, author, date, message
and parent). What can still go wrong here is the map and the history drifting apart, by a later
rewrite of either, and that is what these check.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from tests.audit import commit_map
from tests.audit.commit_map import ROOT, Row, commit_here, commit_in_history, file_at, read_map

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


#: The commit the bootstrap floor's measurement reads, by its hash before the split.
_OLD = "f2ffaa8b"


def test_an_old_hash_is_read_at_the_commit_that_stands_for_it() -> None:
    (row,) = [r for r in read_map() if r.old.startswith(_OLD)]
    assert commit_in_history(_OLD) == row.new
    assert commit_in_history(row.new[:12]) == row.new
    path = "src/gcpsig/mmd/bootstrap.py"
    then = subprocess.run(
        ["git", "-C", str(ROOT), "show", f"{row.new}:{path}"], check=True, capture_output=True
    ).stdout
    assert file_at(_OLD, path) == then.decode()
    assert file_at(_OLD, path) != (ROOT / path).read_text(encoding="utf-8")


def test_what_a_full_history_lacks_fails_and_does_not_skip() -> None:
    commit_in_history(_OLD)  # skips here in a shallow checkout, where the next two cannot hold
    either = (pytest.fail.Exception, pytest.skip.Exception)  # an uncaught skip would skip this test
    with pytest.raises(either) as unknown:
        commit_in_history("0" * 40)
    with pytest.raises(either) as absent:
        file_at(_OLD, "src/gcpsig/no_such_module.py")
    assert (unknown.type, absent.type) == (pytest.fail.Exception, pytest.fail.Exception)


def test_a_checkout_without_the_history_skips(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def git(*args: str) -> None:
        who = ("-c", "user.name=t", "-c", "user.email=t@t")
        subprocess.run(["git", *who, *args], check=True, capture_output=True)

    full, shallow, bare = (tmp_path / n for n in ("full", "shallow", "no_repository"))
    git("init", "-q", str(full))
    for message in ("one", "two"):
        git("-C", str(full), "commit", "-q", "--allow-empty", "-m", message)
    git("clone", "-q", "--depth", "1", full.as_uri(), str(shallow))
    bare.mkdir()
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    for root in (shallow, bare):
        monkeypatch.setattr(commit_map, "ROOT", root)
        with pytest.raises(pytest.skip.Exception):
            commit_in_history("0" * 40)
