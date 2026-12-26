"""An unfinished build of the clone is compared with a whole one, day for day, up to its last.

The builds are the Phase-4 driver's clone step on made-up daily files. The unfinished one is what
the step leaves when the parser refuses a day's file, which is how the main set's first build ended.
"""

from __future__ import annotations

import importlib.util
import json
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from gcpsig.controls.clone_rebuild import CloneComparison, compare_hashes
from gcpsig.controls.pseudorandom_clone import CLONE_MARKER_NAME
from tests.controls.test_many_core_archive import (
    DAYS,
    Clone,
    _malformed,
    clone,  # noqa: F401
    write_days,
)

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts/study1_clone_compare.py"


def _driver() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_clone_compare", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


drv = _driver()
Builds = tuple[Path, Path, Path]


@pytest.fixture
def builds(
    clone: Clone,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> Builds:
    """A build that stopped at the third day, a whole one on two processes, a record's path."""
    monkeypatch.setenv("OMP_NUM_THREADS", "1")
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "1")
    monkeypatch.setattr(drv, "start_state", lambda _driver: "0" * 40)
    monkeypatch.setattr(drv, "unmoved", lambda _commit, _driver: None)
    root = clone.raw.parent
    _malformed(clone, DAYS[2])
    clone.made = root / "earlier", root / "earlier_archive"
    assert "ValueError" in str(clone.run())
    write_days(clone.raw)
    clone.made = root / "later", root / "later_archive"
    assert clone.run("--workers", "2") == 0
    return root / "earlier", root / "later", root / "compared.json"


def compare(builds: Builds, files: int = 2) -> tuple[int, dict[str, Any]]:
    earlier, later, out = builds
    out.unlink(missing_ok=True)
    argv = ["--earlier", str(earlier), "--earlier-files", str(files), "--later", str(later)]
    code = drv.main([*argv, "--out", str(out)])
    return code, json.loads(out.read_text())


def test_the_days_the_unfinished_build_wrote_are_the_same(builds: Builds) -> None:
    code, record = compare(builds)
    assert (code, record["same"]) == (0, True)
    found = record["daily_files"]
    assert (found["n_same"], found["n_after"]) == (2, 2)
    assert found["last_compared"] == f"basketdata-{DAYS[1]}.csv.gz"


def _last_byte(path: Path) -> None:
    data = bytearray(path.read_bytes())
    data[-1] ^= 1
    path.write_bytes(bytes(data))


@pytest.mark.parametrize(
    ("which", "change", "said"),
    [
        (0, _last_byte, "different"),
        (1, _last_byte, "different"),
        (0, Path.unlink, "only_later"),
        (1, Path.unlink, "only_earlier"),
    ],
)
def test_one_file_that_is_not_the_same_stops_the_steps(
    builds: Builds, which: int, change: Callable[[Path], object], said: str
) -> None:
    change(builds[which] / f"basketdata-{DAYS[0]}.csv")
    code, record = compare(builds, files=1 if (which, change) == (0, Path.unlink) else 2)
    assert (code, record["same"]) == (drv.DIFFERS, False)
    lists = ("different", "only_earlier", "only_later")
    assert {k for k in lists if record["daily_files"][k]} == {said}


def test_it_refuses_what_is_no_such_pair(builds: Builds) -> None:
    earlier, later, out = builds
    for pair in ((earlier, earlier), (later, later), (later, earlier), (earlier, out.parent)):
        with pytest.raises(SystemExit):
            compare((*pair, out))
        assert not out.exists()
    (earlier / "more").mkdir()
    with pytest.raises(SystemExit):
        compare(builds)
    (earlier / "more").rmdir()
    for file in earlier.glob("basketdata*"):
        file.unlink()
    with pytest.raises(SystemExit):
        compare(builds)
    assert [p.name for p in earlier.iterdir()] == [CLONE_MARKER_NAME]


def test_an_unfinished_build_that_lost_its_last_file_is_refused(builds: Builds) -> None:
    """What is left of it is the same, and its label names no file."""
    (builds[0] / f"basketdata-{DAYS[1]}.csv.gz").unlink()
    with pytest.raises(SystemExit):
        compare(builds)
    assert not builds[2].exists()
    assert compare(builds, files=1)[1]["same"]


def test_a_record_is_written_once(builds: Builds) -> None:
    out = builds[2]
    argv = ["--earlier", str(builds[0]), "--earlier-files", "2", "--later", str(builds[1])]
    out.write_text("{}")
    with pytest.raises(SystemExit):
        drv.main([*argv, "--out", str(out)])
    assert out.read_text() == "{}"


def test_the_comparison_ends_at_the_earlier_builds_last_file() -> None:
    """Worked by hand: ``b`` differs, ``c`` is in the earlier alone, ``d`` in the later alone, and
    what the later holds after ``e`` is counted and not compared."""
    earlier = {"a": "1", "b": "2", "c": "3", "e": "5"}
    later = {"a": "1", "b": "9", "d": "4", "e": "5", "f": "6", "g": "7"}
    found = compare_hashes(earlier, later)
    assert found == CloneComparison(2, ("b",), ("c",), ("d",), "e", 2)
    assert not found.same
    assert compare_hashes({"a": "1"}, later) == CloneComparison(1, (), (), (), "a", 5)
    assert compare_hashes({"a": "1"}, later).same
