"""The §6.6 run on an archive whose first and last days have no file, on a real scan.

Review round 13, I1. The main set ends on 2015-12-31, and the archive as served lacks 2015-12-14 to
31 for good (``docs/phase1_diagnostics.md`` 2026-11-07, "Study 1's missing days"), so the span's
last day holds no scored window. The chunked composition refused such a field, taking a first or
last day with no scored window for chunks scanned on a shorter span, so neither the real archive's
Phase-4 verdict nor its clone's could ever be composed. The one-process runner composed the same
archive. The chunks' span is now read from each chunk's own record, and a chunk scanned on a shorter
span is still refused: through the composition in ``tests/controls/test_phase4_run_driver.py`` and
through the field's loader, on the production plan too, in ``tests/controls/test_phase4_scan_run.py``.

One synthetic archive, the nine days and three eggs of ``tests/controls/test_phase4_run.py``, with
its first and last day removed, is run two ways as a dry run at the production defaults: by the
one-process runner (``run_phase4_anomaly_scan``), and by the driver's steps
(``scripts/study1_phase4_run.py``: fit, three scan blocks of two two-day chunks, two of them through
the fork pool, compose).

Oracles:

- **The one-process runner** for the chunked verdict. That is self-consistency (both are this
  project's code; ``docs/testing_instructions.md`` §3): it shows the chunked path changes nothing,
  which is its claim, and leaves the runner's own correctness to its tests.
- **The fixture's days**: which days hold a file, and so which days can hold a scored window and
  which event has none at its own times.
- **The plan's arithmetic**, done by hand, for the span each chunk's record names.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from gcpsig.acquisition.clean import PARQUET_SCHEMA
from gcpsig.anomaly.enrichment import AggregateScoreField, EventWindow
from gcpsig.controls.phase4_run import (
    RUN_REPLICATE,
    VERDICT_FILE,
    plan_from_record,
    run_dir,
)
from gcpsig.controls.phase4_scan_run import FIT_RECORD, chunk_record_path, load_replicate_field
from gcpsig.controls.runners.phase4_anomaly_scan import (
    run_phase4_anomaly_scan,
    write_phase4_anomaly_scan_verdict,
)
from gcpsig.controls.synthetic import BinomialNullGenerator, PseudoArchiveEmitter

pytestmark = pytest.mark.slow

UTC = timezone.utc
FIRST = date(2000, 9, 15)
DAYS = 9
LAST = FIRST + timedelta(days=DAYS - 1)
START = datetime(2000, 9, 15, tzinfo=UTC)
END = START + timedelta(days=DAYS)
#: Five chunks of two days and one, in three blocks: blocks 0 and 1 through the fork pool, 2 serially.
#: Chunk 0 holds the missing first day beside a present one; chunk 4 is the missing last day alone.
CHUNK_DAYS = 2
PER_BLOCK = 2
HEAD = "c0ffee" * 6 + "abcd"
_FIXED = datetime(2026, 12, 8, tzinfo=UTC)
_DRIVER = Path(__file__).parents[2] / "scripts" / "study1_phase4_run.py"
#: The days the archive has no file for: the span's first and its last.
MISSING = (FIRST, LAST)


def _ts(text: str) -> pd.Timestamp:
    return pd.Timestamp(text, tz="UTC")


def _ew(event_id: int, start: str, end: str) -> EventWindow:
    return EventWindow(event_id, _ts(start), _ts(end))


#: ``tests/controls/test_phase4_run.py``'s calendar: #4 falls on 23 September, the missing last day,
#: so it has no scored window at its own times; #3 and #5 touch 20-22 September.
EVENTS: tuple[EventWindow, ...] = (
    _ew(1, "2000-09-16 03:00", "2000-09-16 03:30"),
    _ew(2, "2000-09-18 10:00", "2000-09-18 10:45"),
    _ew(2, "2000-09-18 14:00", "2000-09-18 14:30"),
    _ew(3, "2000-09-20 08:00", "2000-09-20 09:00"),
    _ew(4, "2000-09-23 05:00", "2000-09-23 05:30"),
    _ew(5, "2000-09-21 12:00", "2000-09-21 13:00"),
)
REJECTED: tuple[EventWindow, ...] = (_ew(6, "2000-09-17 20:00", "2000-09-17 20:30"),)


def _load_driver() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_phase4_run", _DRIVER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


drv = _load_driver()


def _emit(archive: Path) -> Path:
    """The nine days' archive, every second of the first and last day removed."""
    PseudoArchiveEmitter(out_dir=archive, egg_ids=(1, 2, 3)).emit(
        FIRST, LAST, BinomialNullGenerator(), seed=11
    )
    path = archive / "2000.parquet"
    df = pq.read_table(path).to_pandas()
    day = df["timestamp"].dt.date
    gone = day.isin(MISSING)
    pq.write_table(
        pa.Table.from_pandas(df.loc[~gone], schema=PARQUET_SCHEMA, preserve_index=False), path
    )
    return archive


def _calendar(path: Path) -> Path:
    def rows(ws: tuple[EventWindow, ...]) -> list[list[Any]]:
        return [[w.event_id, w.start.isoformat(), w.end.isoformat()] for w in ws]

    doc = {"registry_html_sha256": "synthetic", "events": rows(EVENTS), "rejected": rows(REJECTED)}
    path.write_bytes(json.dumps(doc, sort_keys=True, separators=(",", ":")).encode())
    return path


@dataclass(frozen=True)
class Ran:
    archive: Path
    out: Path
    runner_verdict: dict[str, Any]
    driver_verdict: dict[str, Any]


@pytest.fixture(scope="module")
def ran(tmp_path_factory: pytest.TempPathFactory) -> Ran:
    """The archive run both ways as dry runs: the one-process runner, and the driver's steps."""
    root = tmp_path_factory.mktemp("phase4_missing_days")
    archive = _emit(root / "archive").resolve()
    calendar = _calendar(root / "calendar.json")
    one = run_phase4_anomaly_scan(
        archive_dir=archive,
        start_date=START,
        end_date=END,
        events=EVENTS,
        rejected_events=REJECTED,
        holdout_cache_dir=root / "runner_cache",
        synthetic_stand_in=True,
    )
    write_phase4_anomaly_scan_verdict(one, root / "runner.json", git_commit=HEAD, timestamp=_FIXED)
    out = root / "out"
    common = ["--archive", str(archive), "--out", str(out)]
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(drv, "start_state", lambda _driver: HEAD)
        mp.setattr(drv, "unmoved", lambda _commit, _driver: None)
        fit = ["fit", *common, "--calendar", str(calendar), "--synthetic-stand-in"]
        fit += ["--first", FIRST.isoformat(), "--last", LAST.isoformat()]
        fit += ["--chunk-days", str(CHUNK_DAYS), "--per-block", str(PER_BLOCK)]
        assert drv.main(fit) == 0
        for index, workers in ((0, 2), (1, 2), (2, 1)):
            assert (
                drv.main(["scan", "--index", str(index), *common, "--workers", str(workers)]) == 0
            )
        assert drv.main(["compose", "--calendar", str(calendar), "--out", str(out)]) == 0
    return Ran(
        archive=archive,
        out=out,
        runner_verdict=json.loads((root / "runner.json").read_text()),
        driver_verdict=json.loads((out / VERDICT_FILE).read_text()),
    )


def _field(out: Path) -> AggregateScoreField:
    plan = plan_from_record(json.loads((run_dir(out) / FIT_RECORD).read_text()))
    return load_replicate_field(out, RUN_REPLICATE, plan.grid, chunk_days=plan.chunk_days)


class TestTheMissingEndDays:
    def test_the_archive_has_no_second_on_the_first_or_last_day(self, ran: Ran) -> None:
        """The fixture is the real archive's shape at its ends: no row on either day."""
        days = set(pq.read_table(ran.archive / "2000.parquet").to_pandas()["timestamp"].dt.date)
        assert days == {FIRST + timedelta(days=k) for k in range(1, DAYS - 1)}

    def test_the_first_and_last_days_hold_no_scored_window(self, ran: Ran) -> None:
        """Oracle: the fixture's days. Every day between holds one, so the field is the span's."""
        by_day = _field(ran.out).present.reshape(DAYS, -1).any(axis=1)
        np.testing.assert_array_equal(by_day, [False, *([True] * (DAYS - 2)), False])

    def test_the_chunked_verdict_is_the_one_process_runners(self, ran: Ran) -> None:
        """Every field of the result: the four arms' statistics, events and nulls, Q, the amplitude,
        the empty days and the echo, which names the same archive, counts and constants. The chunked
        path raised here until review round 13 (I1)."""
        assert ran.driver_verdict["result"] == ran.runner_verdict["result"]
        assert ran.driver_verdict["git_commit"] == HEAD

    def test_the_comparison_is_not_saturated(self, ran: Ran) -> None:
        """What the equality above compares is live: the null has a shift, and the event on the
        missing last day, #4, is in no rule's set while the rest are (oracle: the fixture's days and
        calendar; §6.6, "An event with no scored window [...] is dropped")."""
        result = ran.driver_verdict["result"]
        headline = result["aggregate"]["headline"]
        assert headline["n_shifts"] == 1 and headline["n_weeks"] == 2
        for rule in ("full", "central"):
            assert sorted(set(headline[rule]["event_ids"])) == [1, 2, 3, 5]
        assert result["structure_empty_days"] == 2

    def test_each_chunk_record_names_the_span_it_was_scanned_on(self, ran: Ran) -> None:
        """Oracle: the plan by hand, nine days from 15 September in chunks of two: the grid is 15 to
        24 September, and chunk 4, the last, is 23 to 24 September."""
        plan = plan_from_record(json.loads((run_dir(ran.out) / FIT_RECORD).read_text()))
        last = json.loads(chunk_record_path(ran.out, RUN_REPLICATE, plan.chunks()[4]).read_text())
        assert last["span"] == {
            "grid_start": "2000-09-15T00:00:00+00:00",
            "grid_end": "2000-09-24T00:00:00+00:00",
            "start": "2000-09-23T00:00:00+00:00",
            "end": "2000-09-24T00:00:00+00:00",
        }
