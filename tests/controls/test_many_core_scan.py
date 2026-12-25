"""Phase 4's fit and scan on many processes are the registered ones: every file, byte for byte.

The oracle everywhere is the registered step, run through the driver's command line with nothing
replaced, on a made-up archive of two days in two years' files, with outages cut into it. Its run
directory is read whole and removed, and the step is run again at the same path with ``--workers``
or ``--read-by-day``. The records are compared but for what a run's own clock and memory say. The
printed counts say whether a window was read from the pool's answers, or from a day's rows.
"""

from __future__ import annotations

import json
import multiprocessing
import os
import re
import shutil
from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from gcpsig.acquisition.clean import PARQUET_SCHEMA
from gcpsig.anomaly import scan as scan_module
from gcpsig.controls import many_core_scan as mcs
from gcpsig.controls import phase4_arms
from gcpsig.controls import phase4_scan_run as scan_run
from gcpsig.controls.phase4_run import VERDICT_FILE
from gcpsig.controls.synthetic import BinomialNullGenerator, PseudoArchiveEmitter
from gcpsig.paths.day_reader import DayReader
from gcpsig.paths.window import Window, build_window
from tests.controls import test_phase4_arms as arms_tests
from tests.controls import test_phase4_run_driver as run_tests
from tests.controls.test_phase4_arms import EL, OOB, adrv
from tests.controls.test_phase4_run_driver import (
    EVENTS,
    HEAD,
    REJECTED,
    Setup,
    drv,
    setup,  # noqa: F401 -- the arms' primary run
    write_calendar,
)

pytestmark = pytest.mark.usefixtures("iisignature_only")

UTC = timezone.utc
FIRST, LAST = date(2000, 12, 31), date(2001, 1, 1)
W = 900
#: The registered fit and scan, which the arms' fixture substitutes.
FIT, SCAN_ONE = scan_module.fit_holdout_scorer, scan_run._scan_one
#: What a run's clock and memory say, which no two runs share.
OF_THE_RUN = ("started", "wall_s", "peak_rss_self_gb", "peak_rss_worker_gb")


@pytest.fixture(autouse=True)
def _one_thread(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OMP_NUM_THREADS", "1")
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "1")
    _known_commit(monkeypatch)


def _known_commit(monkeypatch: pytest.MonkeyPatch) -> None:
    for driver in (drv, adrv):
        monkeypatch.setattr(driver, "start_state", lambda _driver: HEAD)
        monkeypatch.setattr(driver, "unmoved", lambda _commit, _driver: None)


def files(out: Path) -> dict[str, Any]:
    """Every file under a run's directory: its bytes, a record's without :data:`OF_THE_RUN`."""
    read: dict[str, Any] = {}
    for path in sorted(p for p in out.rglob("*") if p.is_file()):
        name = re.sub(r"_\d{8}T\d+", "", path.relative_to(out).as_posix())
        assert name not in read
        data: Any = path.read_bytes()
        if path.suffix == ".json":
            data = json.loads(data)
            data.pop("timestamp", None)
            for key in OF_THE_RUN:
                data.get("provenance", {}).pop(key, None)
        read[name] = data
    return read


def step(main: Callable[[list[str]], int], argv: list[str]) -> object:
    """A step's exit: 0, a refusal's message, or its status."""
    try:
        return main(argv)
    except SystemExit as stopped:
        return stopped.code


def emit(root: Path, first: date, last: date, gaps: list[tuple[str, int]]) -> Path:
    """Null days of three eggs, no egg reporting for so many seconds from each of ``gaps``."""
    PseudoArchiveEmitter(out_dir=root, egg_ids=(1, 2, 3)).emit(
        first, last, BinomialNullGenerator(), seed=4
    )
    for path in root.glob("*.parquet"):
        df = pq.read_table(path).to_pandas()
        for start, seconds in gaps:
            a = pd.Timestamp(start, tz="UTC")
            df = df[(df["timestamp"] < a) | (df["timestamp"] >= a + pd.Timedelta(seconds=seconds))]
        pq.write_table(pa.Table.from_pandas(df, schema=PARQUET_SCHEMA, preserve_index=False), path)
    return root


class DryRun:
    """The driver's fit and scan of a stand-in archive: two days, a chunk each, one block."""

    def __init__(self, root: Path) -> None:
        self.archive, self.out = root / "archive", root / "out"
        self.calendar = write_calendar(root / "calendar.json", EVENTS, REJECTED)

    def fit(self, *extra: str) -> object:
        argv = ["fit", "--archive", str(self.archive), "--calendar", str(self.calendar)]
        argv += ["--out", str(self.out), "--synthetic-stand-in", "--first", str(FIRST)]
        argv += ["--last", str(LAST), "--chunk-days", "1", "--per-block", "2"]
        return step(drv.main, [*argv, *extra])

    def scan(self, *extra: str) -> object:
        argv = ["scan", "--index", "0", "--archive", str(self.archive), "--out", str(self.out)]
        return step(drv.main, [*argv, *extra])


@pytest.fixture(scope="module")
def emitted(tmp_path_factory: pytest.TempPathFactory) -> Path:
    gaps = [("2000-12-31 06:00:00", 2400), ("2001-01-01 12:10:00", 1)]
    return emit(tmp_path_factory.mktemp("emitted"), FIRST, LAST, gaps)


@pytest.fixture
def dry(tmp_path: Path, emitted: Path) -> DryRun:
    shutil.copytree(emitted, tmp_path / "archive")
    return DryRun(tmp_path)


def numbers(pattern: str, printed: str) -> tuple[int, ...]:
    found = re.search(pattern, printed)
    assert found is not None, printed
    return tuple(map(int, found.groups()))


POOL = r"^(\d+) process.* noted (\d+), read (\d+), in place (\d+)"
READS = r"^(\d+) process\(es\) read (\d+) windows from (\d+) row groups decoded, and (\d+) by"
CHECKED = r"by build_window; (\d+) of those cut were built by it too, the same"


def test_the_fit_and_the_scan_are_the_registered_ones(
    dry: DryRun, capsys: pytest.CaptureFixture[str]
) -> None:
    assert dry.fit() == 0
    fitted = files(dry.out)
    shutil.rmtree(dry.out)
    said = capsys.readouterr().out
    assert dry.fit("--workers", "2") == 0
    printed = capsys.readouterr().out
    assert files(dry.out) == fitted and printed.endswith(said)
    record = fitted["rep00/fit.json"]
    assert record["provenance"]["workers"] == 1
    assert record["n_holdout_skipped"] > 0 and record["n_holdout"] == 57
    assert numbers(POOL, printed) == (2, 57, 57, 0)

    kept = dry.out.with_name("fitted")
    shutil.copytree(dry.out, kept)
    assert dry.scan("--workers", "2") == 0
    scanned = files(dry.out)
    said = capsys.readouterr().out
    shutil.rmtree(dry.out)
    kept.rename(dry.out)
    assert dry.scan("--workers", "2", "--read-by-day") == 0
    printed = capsys.readouterr().out
    assert files(dry.out) == scanned and printed.endswith(said)
    assert {"rep00/chunk_000.parquet", "rep00/chunk_001.json", "rep00/block_00.json"} <= set(
        scanned
    )
    assert scanned["rep00/block_00.json"]["provenance"]["workers"] == 2
    assert scanned["rep00/chunk_000.json"]["n_skipped_windows"] > 0
    assert scanned["rep00/chunk_001.json"]["n_partial_windows"] > 0
    processes, cut, decoded, left = numbers(READS, printed)
    # 574 windows, 57 of them held out. The six inside the outage of 06:00 to 06:40, with no egg,
    # and the two that reach into the other year are build_window's, but for those held out.
    (draw,) = (fitted[name] for name in fitted if name.startswith("cache/"))
    held = {datetime.fromisoformat(t) for t in draw["holdout_window_starts"]}
    assert len(held) == 57
    whole = datetime(2000, 12, 31, 6, tzinfo=UTC), datetime(2000, 12, 31, 23, 50, tzinfo=UTC)
    apart = {
        t + timedelta(minutes=5 * k) for t, n in zip(whole, (6, 2), strict=True) for k in range(n)
    }
    assert (processes, cut + left, left) == (2, 517, len(apart - held))
    assert decoded == 2
    # Each process checks its first window, and about one in a hundred of the others.
    assert 2 <= numbers(CHECKED, printed)[0] <= 20


def test_a_reader_that_is_not_the_registered_one_stops_the_scan(
    dry: DryRun, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert dry.fit() == 0
    cut = DayReader._cut

    def wrong(self: DayReader, *args: Any) -> Window | None:
        window = cut(self, *args)
        return None if window is None else replace(window, trial_sums=window.trial_sums + 1)

    monkeypatch.setattr(DayReader, "_cut", wrong)
    assert dry.scan("--workers", "2", "--read-by-day") != 0
    assert not (dry.out / "rep00/block_00.json").exists()
    # The run stays stopped, its reader right again or not asked, until its directory is another.
    monkeypatch.undo()
    monkeypatch.setenv("OMP_NUM_THREADS", "1")
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "1")
    _known_commit(monkeypatch)
    calendar = ["--calendar", str(dry.calendar), "--out", str(dry.out)]
    again = dry.scan("--workers", "2", "--read-by-day"), dry.scan()
    for refused in (*again, step(drv.main, ["compose", *calendar])):
        assert mcs.DIFFERS_FILE in str(refused)
    assert step(drv.main, ["status", "--out", str(dry.out)]) == 0
    (dry.out / mcs.DIFFERS_FILE).unlink()
    assert dry.scan() == 0


def test_an_arm_that_a_difference_stopped_stays_stopped(tmp_path: Path) -> None:
    (tmp_path / mcs.DIFFERS_FILE).write_text("the window of 900 s from 2000-12-31\n")
    scan = ["scan", "--index", "0", "--archive", str(tmp_path), "--out", str(tmp_path)]
    assert mcs.DIFFERS_FILE in str(step(adrv.main, scan))


def test_a_window_that_raises_raises_in_its_own_place(dry: DryRun) -> None:
    """The second year's file is gone: before the fit, and then between the fit and the scan."""
    year = dry.archive / "2001.parquet"
    aside = year.rename(year.with_suffix(".aside"))
    refused = []
    for extra in ((), ("--workers", "2")):
        refused.append((dry.fit(*extra), files(dry.out)))
        shutil.rmtree(dry.out)
    assert refused[0] == refused[1]
    assert "FileNotFoundError: window [2001-01-01T" in str(refused[0][0])
    aside.rename(year)
    assert dry.fit("--workers", "2") == 0
    year.unlink()
    refused = [(dry.scan(*extra), files(dry.out)) for extra in ((), ("--read-by-day",))]
    assert refused[0] == refused[1]
    assert "FileNotFoundError: window [2000-12-31T23:" in str(refused[0][0])


@pytest.mark.parametrize("command", ["fit", "scan"])
def test_processes_that_may_start_threads_are_refused_before_a_read(
    dry: DryRun, monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    if command == "scan":
        assert dry.fit("--workers", "2") == 0
    monkeypatch.delenv("OPENBLAS_NUM_THREADS")
    before = files(dry.out)
    extra = ("--workers", "2", *(["--read-by-day"] if command == "scan" else []))
    assert "OPENBLAS_NUM_THREADS" in str(getattr(dry, command)(*extra))
    assert files(dry.out) == before


def test_no_process_is_not_one(dry: DryRun) -> None:
    assert "ValueError" in str(dry.fit("--workers", "0"))
    assert not (dry.out / "rep00" / "fit.json").exists()


# -------------------------------------------------------------------------- a process's reader


def _read(job: tuple[Path, datetime]) -> tuple[int, bytes]:
    window = scan_module.build_window(*job, W)  # type: ignore[attr-defined]
    return os.getpid(), window.trial_sums.tobytes()


def test_a_forked_process_opens_a_reader_of_its_own(emitted: Path) -> None:
    """Though the process it is forked from has read the same window from the same archive."""
    job = emitted, datetime(2000, 12, 31, 1, tzinfo=UTC)
    want = build_window(*job, W).trial_sums.tobytes()
    with mcs.windows_by_day(1, scan_module) as reads:
        assert _read(job) == (os.getpid(), want)
        (mine,) = mcs._READERS.values()
        assert reads.counts[:] == [1, 1, 0, 1, 1]
        with multiprocessing.get_context("fork").Pool(1) as pool:
            process, got = pool.apply(_read, (job,))
        assert got == want and process != os.getpid()
        # A second process, and a second decoding: the row group this one holds was not used.
        assert reads.counts[:] == [2, 2, 0, 2, 2]
        assert mine.cut == 1
    assert mcs._READERS == {}


# --------------------------------------------------------------------------- what is replaced


def test_nothing_is_replaced_unless_asked(dry: DryRun, monkeypatch: pytest.MonkeyPatch) -> None:
    """The steps the drivers call are stopped, and what they would have called is read there."""
    names = [(scan_module, "fit_holdout_scorer"), (scan_module, "_scored_window")]
    names += [(module, "build_window") for module in (scan_module, phase4_arms)]
    registered = [getattr(m, name) for m, name in names]
    seen: list[list[str]] = []

    def stop(*_: object, **__: object) -> Any:
        now = zip(names, registered, strict=True)
        seen.append([f"{m.__name__}.{n}" for (m, n), was in now if getattr(m, n) is not was])
        raise ValueError("stopped")

    for driver, called in ((drv, ("fit_run", "scan_block")), (adrv, ("fit_arm", "scan_arm_block"))):
        for name in called:
            monkeypatch.setattr(driver, name, stop)
    monkeypatch.setattr(adrv, "load_run_calendar", lambda *_, **__: ((), ()))
    arm_fit = ["fit", "--arm", OOB, "--archive", "a", "--calendar", "c", "--out", str(dry.out)]
    arm_fit += ["--primary-run", "p"]
    arm_scan = ["scan", "--index", "0", "--archive", "a", "--out", "o"]
    for extra in ((), ("--workers", "2")):
        assert "stopped" in str(dry.fit(*extra))
        assert "stopped" in str(step(adrv.main, [*arm_fit, *extra]))
        assert "stopped" in str(dry.scan(*extra))
        assert "stopped" in str(step(adrv.main, [*arm_scan, *extra]))
    assert "stopped" in str(dry.scan("--read-by-day"))
    assert "stopped" in str(step(adrv.main, [*arm_scan, "--read-by-day"]))
    fit = ["gcpsig.anomaly.scan.fit_holdout_scorer"]
    assert seen == [
        *([], [], [], []),
        *(fit, fit, [], []),
        ["gcpsig.anomaly.scan.build_window"],
        ["gcpsig.controls.phase4_arms.build_window"],
    ]
    assert [getattr(m, name) for m, name in names] == registered


# -------------------------------------------------------------------------------- §8's arms

#: The hours of 16 September each arm's archive reports in; every other window has no feature.
HOURS = 3
#: The windows whole inside them, 00:00 to 02:45; the substituted draw holds out one in ten of the
#: grid's, here 00:10, 01:00, 01:50 and 02:40.
WHOLE, HELD = 34, 4
DAY = datetime(2000, 9, 16, tzinfo=UTC)


def _hours(out: Path, *, flag: tuple[int, int, int], gone: tuple[int, int, int] | None) -> None:
    """Three eggs over :data:`HOURS` of :data:`DAY`, one egg's seconds flagged out of bound, and
    one's rows gone; each named by its egg (0 for every egg), first second and last."""
    emit(out, DAY.date(), DAY.date(), [(f"{DAY.date()} {HOURS:02d}:00:00", 86_400)])
    df = pq.read_table(out / "2000.parquet").to_pandas()
    second = (df["timestamp"] - pd.Timestamp(DAY)).dt.total_seconds()

    def named(what: tuple[int, int, int]) -> Any:
        egg, a, b = what
        return second.between(a, b) & ((df["egg_id"] == egg) | (egg == 0))

    df.loc[named(flag), "out_of_bound"] = True
    if gone is not None:
        df = df[~named(gone)]
    table = pa.Table.from_pandas(df, schema=PARQUET_SCHEMA, preserve_index=False)
    pq.write_table(table, out / "2000.parquet")


@pytest.fixture
def arms(
    setup: Setup,  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[Callable[..., tuple[Setup, Path]]]:
    """The primary run through its driver, on the arms tests' substituted fit and scan, over
    archives whose trials the arms then read with the registered ones."""

    def make(**trials: Any) -> tuple[Setup, Path]:
        arms_tests.install_arm_substitutes(monkeypatch, HEAD)
        error_list = tmp_path / "el"
        assert drv.main(setup.clone_args()) == 0
        setup.cleaned()
        shutil.rmtree(setup.archive)
        _hours(setup.archive, flag=trials["flag"], gone=None)
        arms_tests.write_clean_record(setup.archive, arm="primary")
        _hours(error_list, flag=trials["flag"], gone=trials["gone"])
        arms_tests.write_clean_record(error_list)
        setup.name_the_cleaning(setup.archive)
        setup.name_the_cleaning(error_list, arm=EL)
        # The substituted fit's counts are those of the registered one on this archive.
        held = scan_module.build_window_starts(
            datetime(2000, 9, 15, tzinfo=UTC), datetime(2000, 9, 24, tzinfo=UTC)
        )[::10]
        kinds = [scan_module._scored_window(setup.archive, t, W) for t in held]
        counts = tuple(sum(k is u for k in kinds) for u in scan_module.Unscored)
        monkeypatch.setattr(run_tests, "HOLDOUT_UNSCORED", counts)
        monkeypatch.setattr(arms_tests, "HOLDOUT_UNSCORED", counts)
        assert len(held) - sum(counts) == HELD
        # §6.6's k is 50, more than this fixture's corpus: the arms' fits here are made at 3.
        monkeypatch.setattr(phase4_arms, "K_NEIGHBORS", 3)
        for argv in (
            setup.clone_fit_args(),
            *map(setup.clone_scan_args, range(3)),
            setup.compose_args(out=setup.clone_out),
            setup.fit_args(),
            *map(setup.scan_args, range(3)),
            setup.compose_args(clone_run=setup.clone_out),
        ):
            assert drv.main(argv) == 0
        assert (setup.out / VERDICT_FILE).exists()
        monkeypatch.setattr(scan_module, "fit_holdout_scorer", FIT)
        monkeypatch.setattr(scan_run, "_scan_one", SCAN_ONE)
        return setup, error_list

    yield make


@pytest.mark.parametrize("arm", [OOB, EL])
def test_an_arm_is_the_registered_one(
    arms: Callable[..., tuple[Setup, Path]],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    arm: str,
) -> None:
    primary, error_list = arms(flag=(1, 100, 9_000), gone=(2, 500, 9_500))
    archive, out = (primary.archive if arm == OOB else error_list), tmp_path / "arm"
    fit = arms_tests.arm_fit_args(primary, arm, out, archive)
    scan = arms_tests.arm_scan_args(0, out, archive)
    capsys.readouterr()
    assert step(adrv.main, fit) == 0
    assert step(adrv.main, [*scan, "--workers", "2"]) == 0
    want = files(out)
    shutil.rmtree(out)
    assert step(adrv.main, [*fit, "--workers", "2"]) == 0
    printed = capsys.readouterr().out
    assert numbers(r"(\d+) process.* noted (\d+), read (\d+), in place (\d+)", printed) == (
        2,
        259,
        259,
        0,
    )
    assert step(adrv.main, [*scan, "--workers", "2", "--read-by-day"]) == 0
    assert files(out) == want
    chunk = pq.read_table(out / "rep00" / "chunk_000.parquet")
    assert chunk.num_rows == WHOLE - HELD
    # The first block's two chunks, four days, a window in ten held out; the error-list arm reads
    # a scored window from each archive.
    processes, cut, _, left = numbers(READS.lstrip("^"), capsys.readouterr().out)
    assert processes == 2
    assert cut + left == 4 * 288 * 9 // 10 + (WHOLE - HELD if arm == EL else 0)


@pytest.mark.parametrize("arm", [OOB, EL])
@pytest.mark.parametrize("command", ["fit", "scan"])
def test_a_refused_arm_is_refused_at_the_same_window(
    arms: Callable[..., tuple[Setup, Path]], tmp_path: Path, arm: str, command: str
) -> None:
    """§8: a window the primary scores and the removal leaves short refuses the arm's run."""
    # 01:52 is in the held-out window of 01:50, and 01:30 in none: the scan's first is 01:20.
    second = 6_720 if command == "fit" else 5_400
    primary, error_list = arms(flag=(0, second, second), gone=(0, second, second))
    archive, out = (primary.archive if arm == OOB else error_list), tmp_path / "arm"
    fit = arms_tests.arm_fit_args(primary, arm, out, archive)
    scan = arms_tests.arm_scan_args(0, out, archive)
    made = []
    for extra in ((), ("--workers", "2")):
        exits = [step(adrv.main, [*fit, *extra])]
        if command == "scan":
            exits.append(step(adrv.main, [*scan, *(["--read-by-day"] if extra else [])]))
        made.append((exits, files(out)))
        shutil.rmtree(out)
    assert made[0] == made[1]
    assert made[0][0] == ([adrv.ARM_REFUSED] if command == "fit" else [0, adrv.ARM_REFUSED])
    refusal = made[0][1][phase4_arms.ARM_REFUSAL_FILE]["result"]
    start = datetime.fromisoformat(refusal["window_start"])
    assert start <= DAY + timedelta(seconds=second) < start + timedelta(seconds=W)
