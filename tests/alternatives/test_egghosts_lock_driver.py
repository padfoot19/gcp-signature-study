"""The egg-host locked file's builder, ``scripts/study1_egghosts_lock.py``, driven through ``main``.

Oracles, by part:

- **The file**: the bytes :func:`gcpsig.alternatives.egghosts.write_locked` gives for
  :func:`~gcpsig.alternatives.egghosts.build_periods` on the same table and mapping, written apart
  from the driver; the hand-worked periods those functions give are ``test_egghosts.py``'s.
- **The guards**: §11's "built ... from the egghosts snapshot of 2026-11-20 and the mapping", so a
  table the mapping was not written for is refused before anything is written; a file already at
  the path is left as it was; a file that does not read back as the periods built is not left.
- **The hash**: the SHA-256 of the file's own bytes, recomputed here.
"""

from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

from gcpsig.alternatives import egghosts as eh
from tests.alternatives.test_egghosts import MARKERS

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "study1_egghosts_lock.py"

#: Row 1 read by the mapping, the other five by keyword, as the real mapping reads its rows.
_ROWS = """rows:
  - row: 1
    site_id: 1-ETH
    basis: was PEAR to 010810, Mindsong to 200125
    periods:
      - {family: PEAR_portable, from: '1998-08-02', to: '2001-08-10'}
      - {family: Mindsong, from: '2001-08-10', to: '2020-01-25'}
      - {family: other, from: '2020-01-25'}
"""
_KEYWORDS = """keywords:
  - {keyword: PEAR, family: PEAR_portable}
  - {keyword: MINDSONG, family: Mindsong}
  - {keyword: ORION, family: Orion}
  - {keyword: TRUERNG, family: other}
"""


def _driver() -> Any:
    name = "study1_egghosts_lock"
    spec = importlib.util.spec_from_file_location(name, _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Registered before it runs, as an import would be: its dataclass looks its module up there.
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _inputs(tmp_path: Path, *, named: str | None = None) -> tuple[Path, Path]:
    """The table and a mapping naming ``named``'s hash (the table's own by default)."""
    snapshot = tmp_path / "markers.xml"
    snapshot.write_text(MARKERS, encoding="utf-8")
    sha = named if named is not None else hashlib.sha256(snapshot.read_bytes()).hexdigest()
    mapping = tmp_path / "mapping.yaml"
    mapping.write_text(f"snapshot_sha256: {sha}\n{_KEYWORDS}{_ROWS}", encoding="utf-8")
    return snapshot, mapping


def _argv(snapshot: Path, mapping: Path, out: Path) -> list[str]:
    return ["--snapshot", str(snapshot), "--mapping", str(mapping), "--out", str(out)]


def test_the_file_is_the_writers_on_the_periods_the_mapping_gives(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    snapshot, mapping = _inputs(tmp_path)
    out = tmp_path / "egghosts_locked.csv"
    assert _driver().main(_argv(snapshot, mapping, out)) == 0
    periods = eh.build_periods(eh.parse_markers(MARKERS), eh.load_mapping(mapping))
    apart = tmp_path / "apart.csv"
    eh.write_locked(periods, apart)
    assert out.read_bytes() == apart.read_bytes()
    # Row 1's three periods and one each for the other five rows.
    assert len(periods) == 8
    sha = hashlib.sha256(out.read_bytes()).hexdigest()
    assert f"egghosts: {sha}" in capsys.readouterr().out


def test_a_table_the_mapping_was_not_written_for_is_refused_before_anything_is_written(
    tmp_path: Path,
) -> None:
    snapshot, mapping = _inputs(tmp_path, named="0" * 64)
    out = tmp_path / "egghosts_locked.csv"
    assert _driver().main(_argv(snapshot, mapping, out)) == 2
    assert not out.exists()


def test_a_file_already_at_the_path_is_left_as_it_was(tmp_path: Path) -> None:
    snapshot, mapping = _inputs(tmp_path)
    out = tmp_path / "egghosts_locked.csv"
    out.write_bytes(b"frozen\n")
    assert _driver().main(_argv(snapshot, mapping, out)) == 2
    assert out.read_bytes() == b"frozen\n"


def test_a_file_that_does_not_read_back_as_built_is_refused_and_not_left(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A reader that disagrees with the writer stands in for any loss between the two."""
    snapshot, mapping = _inputs(tmp_path)
    out = tmp_path / "egghosts_locked.csv"
    driver = _driver()
    real = eh.read_locked
    monkeypatch.setattr(driver.eh, "read_locked", lambda path: real(path)[1:])
    assert driver.main(_argv(snapshot, mapping, out)) == 2
    assert not out.exists()


def test_two_rows_opening_one_egg_at_one_instant_are_refused_before_anything_is_written(
    tmp_path: Path,
) -> None:
    """Round 8, I2, through the builder: rows 4 and 5 are egg 2006's, and a mapping that opens row
    5 at row 4's start gives the egg two sites at once. Until 2026-12-08 the file's order chose
    the later row and the lock was written; ``test_egghosts.py`` has the rule's cases."""
    snapshot, mapping = _inputs(tmp_path)
    mapping.write_text(
        mapping.read_text(encoding="utf-8")
        + """  - row: 5
    site_id: 2006-ETH
    basis: opened at row 4's start
    periods:
      - {family: Orion, from: '2001-05-25'}
""",
        encoding="utf-8",
    )
    out = tmp_path / "egghosts_locked.csv"
    with pytest.raises(ValueError):
        _driver().main(_argv(snapshot, mapping, out))
    assert not out.exists()
