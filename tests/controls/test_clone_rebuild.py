"""Two builds of the clone are the same when every file is, and their labels but for the paths.

The builds are the Phase-4 driver's clone step on made-up daily files, so the files compared, and
the labels, are those the main set's builds hold.
"""

from __future__ import annotations

import importlib.util
import json
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from gcpsig.controls.clone_rebuild import compare_builds
from gcpsig.controls.pseudorandom_clone import CLONE_MARKER_NAME
from tests.controls.test_many_core_archive import Clone, clone, write_days  # noqa: F401

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts/study1_clone_compare.py"


def _driver() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_clone_compare", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


drv = _driver()
Builds = tuple[list[str], list[str], Path]


@pytest.fixture
def builds(
    clone: Clone,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> Builds:
    """One process's build and two processes', at paths of their own, and a record's path."""
    monkeypatch.setenv("OMP_NUM_THREADS", "1")
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "1")
    monkeypatch.setattr(drv, "start_state", lambda _driver: "0" * 40)
    monkeypatch.setattr(drv, "unmoved", lambda _commit, _driver: None)
    write_days(clone.raw)
    root, made = clone.raw.parent, []
    for name, extra in (("earlier", ()), ("later", ("--workers", "2"))):
        clone.made = root / name / "clone", root / name / "archive"
        assert clone.run(*extra) == 0
        made.append([str(p) for p in clone.made])
    return made[0], made[1], root / "compared.json"


def compare(builds: Builds) -> tuple[int, dict[str, Any]]:
    earlier, later, out = builds
    out.unlink(missing_ok=True)
    code = drv.main(["--earlier", *earlier, "--later", *later, "--out", str(out)])
    return code, json.loads(out.read_text())


def test_two_builds_of_one_clone_are_the_same(builds: Builds) -> None:
    labels = [(Path(b[1]) / CLONE_MARKER_NAME).read_bytes() for b in builds[:2]]
    assert labels[0] != labels[1], "the labels name their paths, which are not compared"
    code, record = compare(builds)
    assert (code, record["same"]) == (0, True)
    # Four days and a label; two years' parquet, their sidecars and a label.
    assert [record[k]["n_same"] for k in ("daily_files", "cleaned_archive")] == [5, 5]


def _last_byte(path: Path) -> None:
    data = bytearray(path.read_bytes())
    data[-1] ^= 1
    path.write_bytes(bytes(data))


@pytest.mark.parametrize("which", [0, 1])
@pytest.mark.parametrize(
    ("change", "said"),
    [
        (_last_byte, "different"),
        (Path.unlink, "only_first"),
        (lambda p: p.with_name(f"more-{p.name}").write_bytes(b"x"), "only_second"),
    ],
)
def test_one_file_that_is_not_the_same_stops_the_steps(
    builds: Builds,
    which: int,
    change: Callable[[Path], object],
    said: str,
) -> None:
    """In the daily files and in the cleaned archive, a sidecar among them."""
    files = [p for p in sorted(Path(builds[1][which]).iterdir()) if p.name != CLONE_MARKER_NAME]
    change(files[0])
    code, record = compare(builds)
    assert (code, record["same"]) == (drv.DIFFERS, False)
    found = record[("daily_files", "cleaned_archive")[which]]
    assert {k for k, v in found.items() if k != "n_same" and v} == {said}


def _relabel(directory: str, change: Callable[[dict[str, Any]], object]) -> None:
    marker = Path(directory) / CLONE_MARKER_NAME
    label = json.loads(marker.read_text())
    change(label)
    marker.write_text(json.dumps(label))


def test_builds_from_other_files_or_unfinished_are_not_the_same(builds: Builds) -> None:
    """The clone keeps no value of a real file, so only the label tells which file it was."""
    _relabel(builds[1][0], lambda label: label.update(source_directory="/elsewhere"))
    assert compare(builds)[0] == 0
    _relabel(builds[1][0], lambda label: label["files"][0].update(source_sha256="0" * 64))
    code, record = compare(builds)
    assert code == drv.DIFFERS and record["daily_files"]["different"] == [CLONE_MARKER_NAME]
    _relabel(builds[0][1], lambda label: label.update(complete=False))
    with pytest.raises(SystemExit):
        compare(builds)


def test_it_refuses_what_is_no_second_build(builds: Builds) -> None:
    earlier, later, out = builds
    with pytest.raises(ValueError):
        compare_builds([Path(earlier[0])], [Path(earlier[0])])
    (Path(later[1]) / CLONE_MARKER_NAME).unlink()
    with pytest.raises(SystemExit):
        drv.main(["--earlier", *earlier, "--later", *later, "--out", str(out)])
    assert not out.exists()
    out.write_text("{}")
    with pytest.raises(SystemExit):
        drv.main(["--earlier", *earlier, "--later", *earlier, "--out", str(out)])
    assert out.read_text() == "{}"
