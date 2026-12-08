"""The §6.6 run on an archive whose first and last days have no file, on a real scan.

Review round 13, I1. The main set ends on 2015-12-31, and the archive as served lacks 2015-12-14 to
31 for good (``docs/phase1_diagnostics.md`` 2026-11-07, "Study 1's missing days"), so the span's
last day holds no scored window. The chunked composition refused such a field, taking a first or
last day with no scored window for chunks scanned on a shorter span, so neither the real archive's
Phase-4 verdict nor its clone's could ever be composed. The one-process runner composed the same
archive. The chunks' span is now read from each chunk's own record, and a chunk scanned on a shorter
span is still refused: through the composition in ``tests/controls/test_phase4_run_driver.py`` and
through the field's loader, on the production plan too, in ``tests/controls/test_phase4_scan_run.py``.

Review round 13, K2, on the same run. §6.6 item 1 reports the grid's windows with no feature and its
partial ones, and the scan never reads a holdout window, so the counts left the holdout's out. They
are now the whole grid's, the fit counting the holdout's, and the holdout's share is echoed beside
them. The two missing days give windows with no feature, and a second lost in every hour of 22
September gives partial ones, enough of each that the holdout's draw holds some.

One synthetic archive, the nine days and three eggs of ``tests/controls/test_phase4_run.py``, with
its first and last day removed and a second each hour of 22 September, is run two ways as a dry run at the production defaults: by the
one-process runner (``run_phase4_anomaly_scan``), and by the driver's steps
(``scripts/study1_phase4_run.py``: fit, three scan blocks of two two-day chunks, two of them through
the fork pool, compose).

Oracles:

- **The one-process runner** for the chunked verdict. That is self-consistency (both are this
  project's code; ``docs/testing_instructions.md`` §3): it shows the chunked path changes nothing,
  which is its claim, and leaves the runner's own correctness to its tests.
- **The fixture's days**: which days hold a file, and so which days can hold a scored window and
  which event has none at its own times.
- **The damage, by hand**, for the counts: a 900-s window has no feature when every second of it is
  on a missing day, and is partial when it holds a missing or lost second and a reported one.
- **The plan's arithmetic**, done by hand, for the span each chunk's record names.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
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
    END_POSITIONS,
    FIT_PICKLE,
    RUN_REPLICATE,
    VERDICT_FILE,
    plan_from_record,
    run_dir,
)
from gcpsig.controls.phase4_scan_run import (
    FIT_RECORD,
    chunk_record_path,
    load_fit,
    load_replicate_field,
)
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
#: The day a second is lost each hour, at seven seconds past (K2's partial windows).
LOSSY = date(2000, 9, 22)
LOST = tuple(datetime.combine(LOSSY, time(h, 0, 7), UTC) for h in range(24))


def _on(day: date) -> set[datetime]:
    """The 286 windows that start and end on ``day``."""
    midnight = datetime.combine(day, time(), UTC)
    return {midnight + timedelta(seconds=300 * k) for k in range(286)}


#: The oracle for the counts, by hand. A window starting at t reads [t, t + 900). Every window on a
#: missing day has no feature (the last day's final two positions overrun the span and are not
#: windows); the two reading into the second day, or into the missing last day, are partial, and so
#: are the three that hold each lost second, starting at the hour and five and ten minutes before.
NO_FEATURE = _on(FIRST) | _on(LAST)
PARTIAL = {
    datetime.combine(day, time(23, minute), UTC)
    for day in (FIRST, LAST - timedelta(days=1))
    for minute in (50, 55)
} | {
    datetime.combine(LOSSY, time(h), UTC) - timedelta(seconds=back)
    for h in range(24)
    for back in (0, 300, 600)
}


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
    """The nine days' archive, every second of the first and last day removed, and the lost ones."""
    PseudoArchiveEmitter(out_dir=archive, egg_ids=(1, 2, 3)).emit(
        FIRST, LAST, BinomialNullGenerator(), seed=11
    )
    path = archive / "2000.parquet"
    df = pq.read_table(path).to_pandas()
    day = df["timestamp"].dt.date
    gone = day.isin(MISSING) | df["timestamp"].isin([pd.Timestamp(t) for t in LOST])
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


def _key(t: datetime) -> int:
    """A window start as nanoseconds since the epoch: one spelling for datetimes and timestamps."""
    return int(pd.Timestamp(t).as_unit("ns").value)


class TestTheUnscoredCountsAreTheWholeGrids:
    """§6.6 item 1: a window with no complete sub-path "is not scored, it does not enter the holdout
    corpus, and the count of such windows is reported"; a partial one "is treated the same way",
    and §6.6 "reports the two counts apart". Review round 13, K2."""

    def test_the_damage_is_what_the_oracle_counts(self, ran: Ran) -> None:
        """The hand count's sizes: two missing days of 286 windows, and 4 + 3 × 24 partial."""
        assert (len(NO_FEATURE), len(PARTIAL)) == (572, 76)
        rows = pq.read_table(ran.archive / "2000.parquet").to_pandas()["timestamp"]
        assert not rows.isin([pd.Timestamp(t) for t in LOST]).any()
        assert rows.dt.date.eq(LOSSY).sum() == 3 * (86_400 - 24)

    def test_both_verdicts_count_the_whole_grid_and_echo_the_holdouts_share(self, ran: Ran) -> None:
        """Oracle: the damage by hand, and the fit's draw. The draw holds windows of both kinds, so
        a count that left the holdout out, or added the wrong kind, is seen; the one-process
        runner's verdict and the chunked one are each read."""
        holdout = {_key(t) for t in load_fit(run_dir(ran.out) / FIT_PICKLE).holdout_window_starts}
        no_feature, partial = {_key(t) for t in NO_FEATURE}, {_key(t) for t in PARTIAL}
        held = (len(no_feature & holdout), len(partial & holdout))
        assert held[0] > 0 and held[1] > 0
        for verdict in (ran.runner_verdict, ran.driver_verdict):
            echo = verdict["result"]["config_echo"]
            assert (echo["n_skipped"], echo["n_partial"]) == (572, 76)
            assert (echo["n_holdout_skipped"], echo["n_holdout_partial"]) == held
            assert (
                echo["n_scored"]
                + echo["holdout_size"]
                + len(no_feature - holdout)
                + len(partial - holdout)
                + END_POSITIONS
                == DAYS * 288
            )

    def test_the_fit_record_counts_the_holdouts(self, ran: Ran) -> None:
        """The chunked run's holdout counts are the fit record's, where the fit read them."""
        fit = json.loads((run_dir(ran.out) / FIT_RECORD).read_text())
        echo = ran.driver_verdict["result"]["config_echo"]
        assert (fit["n_holdout_skipped"], fit["n_holdout_partial"]) == (
            echo["n_holdout_skipped"],
            echo["n_holdout_partial"],
        )
        assert (
            fit["n_holdout_signatures_fit"] + fit["n_holdout_skipped"] + fit["n_holdout_partial"]
            == fit["n_holdout"]
        )
