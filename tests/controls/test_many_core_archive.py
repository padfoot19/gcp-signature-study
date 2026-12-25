"""An archive built on many processes is the registered one: every file, byte for byte.

The oracle everywhere is the registered step, run in this process with nothing replaced, on made-up
daily files. It is run through the driver's command line, its directories are read whole and
removed, and the step is run again at the same paths on processes, since a label holds the path it
was written at. The printed tallies say whether the pool's answers were read: a step whose every
day fell back to the registered function would be equal too, and slow.
"""

from __future__ import annotations

import gzip
import json
import os
import re
import shutil
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from gcpsig.acquisition import clean, day_of_year, phase1_run
from gcpsig.acquisition._gcp_format import BAD_DAYS_REMOVED
from gcpsig.acquisition.phase1_run import DAY_OF_YEAR_FILE
from gcpsig.controls import many_core_archive as mca
from gcpsig.controls import phase4_run
from gcpsig.controls.pseudorandom_clone import CLONE_MARKER_NAME, CloneFileReport
from tests.acquisition.phase1_days import AFTER_K, HEAD
from tests.acquisition.test_phase1_run_driver import (
    DOY_MAIN,
    Released,
    _at,
    _build_clone,
    _fetch_all,
    _isolated,  # noqa: F401 -- Phase 1's spans, commit and absent network, for every test here
    released,  # noqa: F401
    server,  # noqa: F401
)
from tests.acquisition.test_phase1_run_driver import drv as phase1
from tests.controls.gcp_days import write_gcp_day
from tests.controls.test_phase4_run_driver import drv as phase4

#: Four days, two in each of two years.
DAYS = [date(2000, 12, 30) + timedelta(days=k) for k in range(4)]
EGGS = (1, 2, 28)
TALLY = re.compile(r"\.(\w+) noted (\d+), read (\d+), in place (\d+)")


@pytest.fixture(autouse=True)
def _one_thread(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OMP_NUM_THREADS", "1")
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "1")


def tree(*roots: Path) -> dict[str, bytes | None]:
    """Every file under the directories by its path, with its bytes; a directory has none."""
    return {
        str(p): None if p.is_dir() else p.read_bytes()
        for root in roots
        for p in sorted([root, *root.rglob("*")])
        if p.exists()
    }


def clear(*roots: Path) -> None:
    for root in roots:
        shutil.rmtree(root, ignore_errors=True)


def tallies(printed: str) -> dict[str, tuple[int, int, int]]:
    """Noted, read and computed in place, by the registered function's name."""
    return {m[1]: (int(m[2]), int(m[3]), int(m[4])) for m in TALLY.finditer(printed)}


def write_days(raw: Path, *, payload_of: dict[date, date] | None = None) -> None:
    """:data:`DAYS`' raw files, with the shapes a cleaning counts: an empty field, a second with no
    record, an out-of-bound trial, a value no draw can give, a gzipped file; egg 28 is on GCP's
    error list from 2001-02-20. ``payload_of`` gives a day another day's records."""
    rng = np.random.default_rng(8)
    for k, day in enumerate(DAYS):
        values = rng.binomial(200, 0.5, size=(300, len(EGGS))).astype(float)
        values[5, 0], values[7, 1], values[9, 2] = np.nan, 150, 201
        seconds = [s for s in range(301) if s != 50 + k]
        written = write_gcp_day(raw, (payload_of or {}).get(day, day), seconds, values, EGGS)
        file = written.rename(raw / f"basketdata-{day}.csv")
        if k % 2:
            (raw / f"{file.name}.gz").write_bytes(gzip.compress(file.read_bytes(), mtime=0))
            file.unlink()


class Clone:
    """The Phase-4 driver's clone step on :data:`DAYS`."""

    def __init__(self, root: Path) -> None:
        self.raw = root / "raw"
        self.made = root / "clone", root / "archive"

    def run(self, *extra: str) -> object:
        """The step's exit: 0, or a refusal's message."""
        argv = ["clone", "--raw", str(self.raw), "--clone", str(self.made[0])]
        try:
            return phase4.main([*argv, "--archive", str(self.made[1]), *extra])
        except SystemExit as stopped:
            return stopped.code

    def both(self) -> tuple[Any, Any]:
        """The step as registered, then on two processes: each one's exit and files."""
        out = []
        for extra in ((), ("--workers", "2")):
            clear(*self.made)
            out.append((self.run(*extra), tree(*self.made)))
        return out[0], out[1]


@pytest.fixture
def clone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Clone:
    monkeypatch.setattr(phase4_run, "MAIN_SET", (DAYS[0], DAYS[-1]))
    monkeypatch.setattr(phase4, "start_state", lambda _driver: HEAD)
    monkeypatch.setattr(phase4, "unmoved", lambda _commit, _driver: None)
    return Clone(tmp_path)


def test_the_clone_and_its_cleaning_are_the_registered_ones(
    clone: Clone, capsys: pytest.CaptureFixture[str]
) -> None:
    write_days(clone.raw)
    want, got = clone.both()
    assert want[0] == 0 and want == got
    names = {Path(p).name for p in want[1]}
    assert {"2000.parquet", "2001.parquet", "2001.metadata.json", CLONE_MARKER_NAME} <= names
    assert {f"basketdata-{DAYS[0]}.csv", f"basketdata-{DAYS[1]}.csv.gz"} <= names
    assert tallies(capsys.readouterr().out) == {
        "_clone_daily_file": (4, 4, 0),
        "_process_year": (2, 2, 0),
    }


def _malformed(clone: Clone, day: date) -> None:
    """One field of one record is no number, so the parser refuses the file."""
    write_days(clone.raw)
    path = next(clone.raw.glob(f"basketdata-{day}.csv*"))
    gzipped = path.suffix == ".gz"
    text = (gzip.decompress(path.read_bytes()) if gzipped else path.read_bytes()).decode()
    lines = text.split("\n")
    lines[40] = lines[40].rsplit(",", 1)[0] + ",x"
    data = "\n".join(lines).encode()
    path.write_bytes(gzip.compress(data, mtime=0) if gzipped else data)


@pytest.mark.parametrize("k", [0, 1, 3])
def test_a_day_that_raises_raises_in_its_own_place(clone: Clone, k: int) -> None:
    """The refusal, the days before it kept, those after it not, and nothing half-written."""
    _malformed(clone, DAYS[k])
    want, got = clone.both()
    assert "ValueError" in str(want[0]) and want == got
    kept = [p for p in want[1] if "basketdata-" in p]
    assert len(kept) == k and not clone.made[1].exists()


@pytest.mark.parametrize("k", [0, 2])
def test_a_year_that_raises_raises_in_its_own_place(clone: Clone, k: int) -> None:
    """A file named for one day holding another's records, which the cleaning alone refuses."""
    write_days(clone.raw, payload_of={DAYS[k]: DAYS[k] + timedelta(days=9)})
    want, got = clone.both()
    assert "leave the UTC day" in str(want[0]) and want == got
    years = [Path(p).name for p in want[1] if p.endswith(".parquet")]
    assert years == ([] if k == 0 else ["2000.parquet"])


def _killed(*_: object) -> CloneFileReport:
    os._exit(9)


def test_a_process_killed_leaves_nothing_half_written(
    clone: Clone, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_days(clone.raw)
    monkeypatch.setattr(mca, "_clone_one_day", _killed)
    assert "BrokenProcessPool" in str(clone.run("--workers", "2"))
    held = tree(*clone.made)
    assert list(held) == [str(clone.made[0]), str(clone.made[0] / CLONE_MARKER_NAME)]
    assert json.loads(held[str(clone.made[0] / CLONE_MARKER_NAME)] or "")["complete"] is False


@pytest.mark.parametrize("workers", ["0", "-1"])
def test_no_process_is_not_one(clone: Clone, workers: str) -> None:
    write_days(clone.raw)
    assert "ValueError" in str(clone.run("--workers", workers))
    assert tree(*clone.made) == {}


def test_a_pool_that_may_start_threads_is_refused_before_a_file_is_written(
    clone: Clone, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_days(clone.raw)
    monkeypatch.delenv("OMP_NUM_THREADS")
    assert "OMP_NUM_THREADS" in str(clone.run("--workers", "2"))
    assert tree(*clone.made) == {}
    assert clone.run() == 0


# ------------------------------------------------------------------------------ Phase 1's steps


@pytest.mark.parametrize("arm", ["primary", "error_list"])
def test_phase_1s_cleaning_is_the_registered_one(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    server: Any,  # noqa: F811
    capsys: pytest.CaptureFixture[str],
    arm: str,
) -> None:
    raw, out = tmp_path / "raw", tmp_path / "archive"
    _fetch_all(monkeypatch, raw)
    ahead = _build_clone(raw, tmp_path)
    argv = ["clean", "--raw", str(raw), "--out", str(out), "--span", "archive"]
    argv += ["--clone-archive", str(ahead), "--arm", arm]
    capsys.readouterr()
    assert phase1.main(argv) == 0
    want, said = tree(out), capsys.readouterr().out
    assert sum(p.endswith(".parquet") for p in want) == 2
    clear(out)
    assert phase1.main([*argv, "--workers", "2"]) == 0
    printed = capsys.readouterr().out
    assert tree(out) == want
    assert tallies(printed) == {"_process_year": (2, 2, 0)} and printed.endswith(said)
    assert {p.name for p in tmp_path.iterdir()} == {"raw", "archive", "clone_raw", "clone_archive"}


def test_the_day_of_year_record_is_the_registered_one(
    released: Released,  # noqa: F811
    capsys: pytest.CaptureFixture[str],
) -> None:
    def record() -> dict[str, Any]:
        doc: dict[str, Any] = json.loads((released.out / DAY_OF_YEAR_FILE).read_text())
        assert doc.pop("timestamp")
        clear(released.out)
        return doc

    assert phase1.main(released.argv()) == 0
    want = record()
    assert phase1.main([*released.argv(), "--workers", "2"]) == 0
    assert record() == want
    assert want["result"]["days_unreported"] == ["2000-01-06"]
    assert tallies(capsys.readouterr().out)["archive_day_statistics"] == (8, 8, 0)


@pytest.mark.parametrize(
    ("first", "last", "error"),
    [
        (DOY_MAIN[1], date(2001, 1, 2), FileNotFoundError),  # the archive holds no 2001
        (DOY_MAIN[1], DOY_MAIN[0], ValueError),  # it ends before it starts
    ],
)
def test_the_day_statistics_raise_what_they_are_registered_to(
    released: Released,  # noqa: F811
    first: date,
    last: date,
    error: type[Exception],
) -> None:
    raised = []
    for workers in (1, 2):
        with mca.phase1_on_many_cores(workers), pytest.raises(error) as stopped:
            phase1_run.archive_day_statistics(released.archive, first, last)  # type: ignore[attr-defined]
        raised.append(str(stopped.value))
    assert raised[0] == raised[1]


# --------------------------------------------------------------- the cleaning's two exceptions


def _cleaned(raw: Path, out: Path, workers: int) -> tuple[Any, dict[str, bytes | None], list[Any]]:
    """Phase 1's ``clean_archive`` into ``out`` as it stands; its report and files."""
    with mca.phase1_on_many_cores(workers) as pools:
        report = phase1_run.clean_archive(raw, out)  # type: ignore[attr-defined]
    files = tree(out)
    clear(out)
    return report, files, [t for pool in pools for t in pool.tallies]


def test_a_source_with_no_year_to_clean_ends_as_registered(tmp_path: Path) -> None:
    """One with no daily file, which is a report of none, and one with a file of no day."""
    raw, out = tmp_path / "raw", tmp_path / "out"
    raw.mkdir()
    assert _cleaned(raw, out, 2) == _cleaned(raw, out, 1)
    (raw / "basketdata-2000-13-45.csv").write_text("")
    made = []
    for workers in (1, 2):
        with pytest.raises(ValueError) as stopped:
            _cleaned(raw, out, workers)
        made.append((str(stopped.value), tree(out)))
        clear(out)
    assert made[0] == made[1]
    # A destination that cannot be made is refused as the registered cleaning refuses it.
    out.write_text("")
    for workers in (1, 2):
        with pytest.raises(FileExistsError):
            _cleaned(raw, out, workers)


def test_a_year_that_keeps_no_day_clears_its_place(tmp_path: Path) -> None:
    """1998's one day here is on §4.2's removed list, and an earlier cleaning left its files."""
    raw, out = tmp_path / "raw", tmp_path / "out"
    write_days(raw)
    gone = min(BAD_DAYS_REMOVED)
    write_gcp_day(raw, gone, range(60), np.full((60, 3), 100.0), EGGS)
    made = []
    for workers in (1, 2):
        out.mkdir()
        (out / "1998.parquet").write_bytes(b"stale")
        (out / "1998.metadata.json").write_bytes(b"stale")
        made.append(_cleaned(raw, out, workers))
    assert made[0][:2] == made[1][:2]
    assert [y.year for y in made[0][0].years] == [1998, 2000, 2001]
    assert not any("1998" in p for p in made[0][1])
    (tally,) = made[1][2]
    assert (tally.noted, tally.read, tally.in_place) == (3, 2, 1)


def test_a_year_is_read_only_for_the_files_it_was_cleaned_from(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A day that lands after the pool has cleaned its year is cleaned with it all the same."""
    raw, out = tmp_path / "raw", tmp_path / "out"
    write_days(raw)
    real = mca.calls_ahead  # type: ignore[attr-defined]
    late = DAYS[-1] + timedelta(days=1)

    def lands(*args: Any) -> Any:
        answers = real(*args)
        write_gcp_day(raw, late, range(60), np.full((60, 3), 101.0), EGGS)
        return answers

    monkeypatch.setattr(mca, "calls_ahead", lands)
    got = _cleaned(raw, out, 2)
    want = _cleaned(raw, out, 1)
    assert got[:2] == want[:2]
    assert got[0].days_processed == 5
    (tally,) = got[2]
    assert (tally.read, tally.in_place) == (1, 1)


# -------------------------------------------------------------------------------- what is replaced

#: Each step that takes ``--workers``: the names it replaces.
STEPS: dict[str, tuple[Callable[[int], Any], tuple[tuple[Any, str], ...]]] = {
    "clone": (
        mca.clone_on_many_cores,
        ((phase4_run, "clone_archive"), (phase4_run, "clean_archive")),
    ),
    "phase1": (
        mca.phase1_on_many_cores,
        ((phase1_run, "clean_archive"), (phase1_run, "archive_day_statistics")),
    ),
}


@pytest.mark.parametrize("step", STEPS)
def test_one_worker_replaces_nothing_and_more_put_it_back(step: str) -> None:
    on_many_cores, names = STEPS[step]
    modules = (phase4_run, phase1_run, clean, day_of_year)
    before = [dict(vars(m)) for m in modules]
    with on_many_cores(1) as pools:
        assert [dict(vars(m)) for m in modules] == before
    with pytest.raises(ZeroDivisionError), on_many_cores(2):
        changed = {
            (m, name)
            for m, was in zip(modules, before, strict=True)
            for name, value in vars(m).items()
            if value is not was[name]
        }
        assert changed == set(names)
        raise ZeroDivisionError
    assert [dict(vars(m)) for m in modules] == before and pools == []


def _stopped(seen: list[bool], step: str) -> Callable[..., Any]:
    """Stand where a driver calls its step: note whether its names are the registered ones."""
    registered = [(m, name, getattr(m, name)) for m, name in STEPS[step][1]]

    def stop(*_: object, **__: object) -> Any:
        seen.append(all(getattr(m, name) is value for m, name, value in registered))
        raise ValueError("stopped")

    return stop


def test_the_clone_step_replaces_nothing_unless_asked(
    clone: Clone, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[bool] = []
    monkeypatch.setattr(phase4, "build_main_set_clone", _stopped(seen, "clone"))
    for extra in ((), ("--workers", "2")):
        assert "stopped" in str(clone.run(*extra))
    assert seen == [True, False]


@pytest.mark.parametrize(
    ("called", "argv"),
    [
        ("clean_span", ["clean", "--raw", "r", "--out", "o", "--span", "archive"]),
        (
            "day_of_year_diagnostic",
            ["day-of-year", "--archive", "a", "--phase1-verdict", "v", "--out", "o"],
        ),
    ],
)
def test_phase_1s_steps_replace_nothing_unless_asked(
    monkeypatch: pytest.MonkeyPatch, called: str, argv: list[str]
) -> None:
    seen: list[bool] = []
    _at(monkeypatch, AFTER_K)
    monkeypatch.setattr(phase1, called, _stopped(seen, "phase1"))
    for extra in ([], ["--workers", "2"]):
        with pytest.raises(SystemExit, match="stopped"):
            phase1.main([*argv, *extra])
    assert seen == [True, False]
