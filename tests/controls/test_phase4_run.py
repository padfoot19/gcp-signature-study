"""The §6.6 Phase-4 run in steps (``gcpsig.controls.phase4_run``), on a real scan of a small archive.

One synthetic archive, nine days and three eggs, with three outages cut into it, is run two ways at
the production defaults: by the one-process runner (``run_phase4_anomaly_scan``), and by the
driver's steps (``scripts/study1_phase4_run.py``: fit, three scan blocks of two two-day chunks,
compose). Both run as real runs, the registered pins moved onto the fixture's span and calendar.

Oracles:

- **The one-process runner** for the chunked verdict. That is self-consistency (both are this
  project's code; ``docs/testing_instructions.md`` §3): it shows the chunked path changes nothing,
  which is its claim, and leaves the runner's own correctness to its tests.
- **The archive's damage**, for the two unscored counts: which windows lost which seconds is set by
  the fixture, so the windows with no complete sub-path and the windows with some are known.
- **The fixture's calendar**, for the arms; **§4.3 and §6.6's text**, for the main set's grid and
  the registered constants.

The real scan takes minutes, so the guards of the composition and of the post-lock reading are
driven on a substituted scan, in ``tests/controls/test_phase4_run_driver.py``; this file reads the
real verdict through the reading once.
"""

from __future__ import annotations

import hashlib
import importlib.util
import inspect
import json
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import ModuleType
from typing import Any

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from gcpsig.acquisition.clean import PARQUET_SCHEMA
from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.anomaly.scan import build_window_starts
from gcpsig.controls import phase4_run as run
from gcpsig.controls.phase4_fields import ControlGrid
from gcpsig.controls.phase4_run import (
    END_POSITIONS,
    FIT_PICKLE,
    RUN_REPLICATE,
    VERDICT_FILE,
    Phase4RunPlan,
    main_set_grid,
    phase4_verdict_failures,
    plan_from_record,
    plan_record,
    read_phase4_verdict,
    run_dir,
)
from gcpsig.controls.phase4_scan_run import FIT_RECORD, chunk_record_path, load_fit
from gcpsig.controls.runners import phase4_anomaly_scan as runner
from gcpsig.controls.runners import phase4_enrichment_control as control
from gcpsig.controls.runners.phase4_anomaly_scan import (
    PREREGISTERED_ECHO,
    run_phase4_anomaly_scan,
    write_phase4_anomaly_scan_verdict,
)
from gcpsig.controls.runners.phase4_enrichment_control import events_digest
from gcpsig.controls.synthetic import BinomialNullGenerator, PseudoArchiveEmitter

pytestmark = pytest.mark.slow

UTC = timezone.utc
FIRST = date(2000, 9, 15)
DAYS = 9
LAST = FIRST + timedelta(days=DAYS - 1)
START = datetime(2000, 9, 15, tzinfo=UTC)
END = START + timedelta(days=DAYS)
#: Five chunks of two days and one, in three blocks: blocks 0 and 1 through the fork pool, 2 serially.
CHUNK_DAYS = 2
PER_BLOCK = 2
HEAD = "c0ffee" * 6 + "abcd"
_FIXED = datetime(2026, 11, 28, tzinfo=UTC)
_DRIVER = Path(__file__).parents[2] / "scripts" / "study1_phase4_run.py"


def _ts(text: str) -> pd.Timestamp:
    return pd.Timestamp(text, tz="UTC")


def _ew(event_id: int, start: str, end: str) -> EventWindow:
    return EventWindow(event_id, _ts(start), _ts(end))


#: Five events, one of them two registered windows; #3 and #5 touch 20-22 September, which arm (ii)
#: drops, and none falls within three days of 1 January.
EVENTS: tuple[EventWindow, ...] = (
    _ew(1, "2000-09-16 03:00", "2000-09-16 03:30"),
    _ew(2, "2000-09-18 10:00", "2000-09-18 10:45"),
    _ew(2, "2000-09-18 14:00", "2000-09-18 14:30"),
    _ew(3, "2000-09-20 08:00", "2000-09-20 09:00"),
    _ew(4, "2000-09-23 05:00", "2000-09-23 05:30"),
    _ew(5, "2000-09-21 12:00", "2000-09-21 13:00"),
)
#: An event the Include column rejects: arm (iii) alone reads it.
REJECTED: tuple[EventWindow, ...] = (_ew(6, "2000-09-17 20:00", "2000-09-17 20:30"),)

#: The outages, as [first, last] seconds no egg reports. One second on 16 September (chunk 0), forty
#: minutes on 19 September (chunk 2) and one second on 22 September (chunk 3).
_GAPS: tuple[tuple[str, str], ...] = (
    ("2000-09-16 06:10:00", "2000-09-16 06:10:00"),
    ("2000-09-19 01:00:00", "2000-09-19 01:39:59"),
    ("2000-09-22 12:00:00", "2000-09-22 12:00:00"),
)


def _key(t: datetime) -> int:
    """A window start as nanoseconds since the epoch: one spelling for datetimes and timestamps."""
    return int(pd.Timestamp(t).as_unit("ns").value)


def _windows(day: str, *hhmm: str) -> set[int]:
    return {_key(_ts(f"{day} {t}")) for t in hhmm}


def _holdout(out: Path) -> set[int]:
    return {_key(t) for t in load_fit(run_dir(out) / FIT_PICKLE).holdout_window_starts}


#: The oracle for the counts. A 900-s window starting at t reads [t, t + 900): it has no complete
#: 3-s sub-path when every second is in the forty-minute gap, and some but not all when it holds a
#: gap second and a reported one.
NO_FEATURE = _windows("2000-09-19", "01:00", "01:05", "01:10", "01:15", "01:20", "01:25")
PARTIAL = (
    _windows("2000-09-16", "06:00", "06:05", "06:10")
    | _windows("2000-09-19", "00:50", "00:55", "01:30", "01:35")
    | _windows("2000-09-22", "11:50", "11:55", "12:00")
)


def _load_driver() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_phase4_run", _DRIVER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


drv = _load_driver()


def _emit(archive: Path) -> Path:
    PseudoArchiveEmitter(out_dir=archive, egg_ids=(1, 2, 3)).emit(
        FIRST, LAST, BinomialNullGenerator(), seed=11
    )
    path = archive / "2000.parquet"
    df = pq.read_table(path).to_pandas()
    gone = pd.Series(False, index=df.index)
    for a, b in _GAPS:
        gone |= (df["timestamp"] >= _ts(a)) & (df["timestamp"] <= _ts(b))
    pq.write_table(
        pa.Table.from_pandas(df.loc[~gone], schema=PARQUET_SCHEMA, preserve_index=False), path
    )
    return archive


def write_calendar(
    path: Path, events: tuple[EventWindow, ...], rejected: tuple[EventWindow, ...]
) -> Path:
    """A calendar file in the control's format (``load_calendar``)."""

    def rows(ws: tuple[EventWindow, ...]) -> list[list[Any]]:
        return [[w.event_id, w.start.isoformat(), w.end.isoformat()] for w in ws]

    doc = {"registry_html_sha256": "synthetic", "events": rows(events), "rejected": rows(rejected)}
    path.write_bytes(json.dumps(doc, sort_keys=True, separators=(",", ":")).encode())
    return path


def register(
    mp: pytest.MonkeyPatch,
    calendar: Path,
    *,
    events: tuple[EventWindow, ...] = EVENTS,
    rejected: tuple[EventWindow, ...] = REJECTED,
    reader: bool = True,
) -> None:
    """Move every registered pin a real run reads onto the fixture's span and calendar.

    The runner's span and calendar, the calendar file's pin and its loader's, and (``reader``) the
    post-lock reading's.
    """
    accepted, refused = events_digest(events), events_digest(rejected)
    mp.setattr(runner, "MAIN_SET", (FIRST, LAST))
    mp.setattr(runner, "PHASE4_CALENDAR_SHA256", accepted)
    mp.setattr(runner, "PHASE4_REJECTED_SHA256", refused)
    mp.setattr(
        control, "MAIN_SET_CALENDAR_SHA256", hashlib.sha256(calendar.read_bytes()).hexdigest()
    )
    mp.setattr(control, "PHASE4_CALENDAR_SHA256", accepted)
    if reader:
        mp.setattr(run, "MAIN_SET", (FIRST, LAST))
        mp.setattr(run, "PHASE4_CALENDAR_SHA256", accepted)
        mp.setattr(run, "PHASE4_REJECTED_SHA256", refused)


@dataclass(frozen=True)
class Built:
    archive: Path
    calendar: Path
    out: Path
    runner_verdict: dict[str, Any]
    driver_verdict: dict[str, Any]


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Built:
    """The archive run both ways, as real runs; the driver's steps through its command line."""
    root = tmp_path_factory.mktemp("phase4_run")
    archive = _emit(root / "archive").resolve()
    calendar = write_calendar(root / "calendar.json", EVENTS, REJECTED)
    out = root / "out"
    with pytest.MonkeyPatch.context() as mp:
        register(mp, calendar)
        mp.setattr(drv, "start_state", lambda _driver: HEAD)
        mp.setattr(drv, "unmoved", lambda _commit, _driver: None)
        one = run_phase4_anomaly_scan(
            archive_dir=archive,
            start_date=START,
            end_date=END,
            events=EVENTS,
            rejected_events=REJECTED,
            holdout_cache_dir=root / "runner_cache",
            synthetic_stand_in=False,
        )
        write_phase4_anomaly_scan_verdict(
            one, root / "runner.json", git_commit=HEAD, timestamp=_FIXED
        )
        common = ["--archive", str(archive), "--out", str(out)]
        assert (
            drv.main(
                [
                    "fit",
                    *common,
                    "--calendar",
                    str(calendar),
                    "--real",
                    "--first",
                    FIRST.isoformat(),
                    "--last",
                    LAST.isoformat(),
                    "--chunk-days",
                    str(CHUNK_DAYS),
                    "--per-block",
                    str(PER_BLOCK),
                ]
            )
            == 0
        )
        for index, workers in ((0, 2), (1, 2), (2, 1)):
            assert (
                drv.main(["scan", "--index", str(index), *common, "--workers", str(workers)]) == 0
            )
        assert drv.main(["compose", "--calendar", str(calendar), "--out", str(out)]) == 0
    return Built(
        archive=archive,
        calendar=calendar,
        out=out,
        runner_verdict=json.loads((root / "runner.json").read_text()),
        driver_verdict=json.loads((out / VERDICT_FILE).read_text()),
    )


@pytest.fixture
def registered(built: Built, monkeypatch: pytest.MonkeyPatch) -> Built:
    register(monkeypatch, built.calendar)
    return built


def _chunk_record(out: Path, index: int) -> Path:
    plan = plan_from_record(json.loads((run_dir(out) / FIT_RECORD).read_text()))
    return chunk_record_path(out, RUN_REPLICATE, plan.chunks()[index])


# ------------------------------------------------------------------------------ the equivalence


class TestTheChunkedRunIsTheOneProcessRun:
    def test_the_verdict_is_the_runners(self, built: Built) -> None:
        """Every field of the result: the four arms' statistics, events and nulls, Q, the amplitude,
        the empty days and the echo, which names the same archive, counts and constants."""
        assert built.driver_verdict["result"] == built.runner_verdict["result"]
        assert built.driver_verdict["git_commit"] == HEAD

    def test_the_fixture_is_not_saturated(self, built: Built) -> None:
        """What the equality above compares is live: the null has a shift, Q is read, and the arms
        read different events (oracle: the fixture's calendar, and §6.6's exclusions: arm (ii) drops
        every run touching 20-22 September, here #3 and #5)."""
        result = built.driver_verdict["result"]
        arms = result["aggregate"]
        assert arms["headline"]["n_shifts"] == 1 and arms["headline"]["n_weeks"] == 2
        assert result["structure_q"] is not None
        ids = {arm: sorted(set(arms[arm]["full"]["event_ids"])) for arm in arms}
        assert ids == {
            "headline": [1, 2, 3, 4, 5],
            "all_events": [1, 2, 3, 4, 5],
            "headline_minus_peace_day": [1, 2, 4],
            "include_ignored": [1, 2, 3, 4, 5, 6],
        }
        assert result["synthetic_stand_in"] is False

    def test_the_two_unscored_counts_are_the_archives(self, built: Built) -> None:
        """Oracle: the damage. Every damaged window not in the holdout is counted, in its class."""
        holdout = _holdout(built.out)
        echo = built.driver_verdict["result"]["config_echo"]
        assert echo["n_skipped"] == len(NO_FEATURE - holdout) > 0
        assert echo["n_partial"] == len(PARTIAL - holdout) > 0
        grid = DAYS * 288
        assert (
            echo["n_scored"]
            + echo["holdout_size"]
            + echo["n_skipped"]
            + echo["n_partial"]
            + END_POSITIONS
            == grid
        )

    def test_the_counts_are_summed_over_chunks_that_each_hold_some(self, built: Built) -> None:
        """Three chunks hold partial windows, so a composition reading one chunk's count is wrong."""
        partial = [
            json.loads(_chunk_record(built.out, i).read_text())["n_partial_windows"]
            for i in range(5)
        ]
        assert sum(1 for p in partial if p) == 3
        assert sum(partial) == built.driver_verdict["result"]["config_echo"]["n_partial"]

    def test_the_damaged_windows_are_absent_from_the_field(self, built: Built) -> None:
        """The chunks' scores hold no damaged window and every grid window not held out, damaged or
        overrunning the end."""
        out = built.out
        plan = plan_from_record(json.loads((run_dir(out) / FIT_RECORD).read_text()))
        frames = [
            pd.read_parquet(run_dir(out) / f"chunk_{c.index:03d}.parquet") for c in plan.chunks()
        ]
        scored = {_key(t) for t in pd.concat(frames)["window_start"]}
        every = {_key(t) for t in build_window_starts(START, END)}
        assert scored == every - _holdout(out) - NO_FEATURE - PARTIAL


# ------------------------------------------------------------------------ the real verdict reads


class TestTheRealVerdictReads:
    """The post-lock reading on a real scan's verdict; its guards, one change each, are driven on a
    substituted scan's in ``tests/controls/test_phase4_run_driver.py``."""

    def test_the_runs_verdict_reads(self, registered: Built) -> None:
        """The two values the outcome assembly reads, re-derived: p against 0.01, Q against 18.42."""
        envelope = registered.driver_verdict
        assert phase4_verdict_failures(envelope) == []
        reading = read_phase4_verdict(envelope)
        result = envelope["result"]
        p = result["aggregate"]["headline"]["p_value"]
        assert reading.p_value == p and reading.enrichment is (p < 0.01) is False
        assert reading.structure_q == result["structure_q"]
        assert reading.event_independent_anomalies is (result["structure_q"] > 18.42)
        echo = result["config_echo"]
        assert (reading.n_skipped, reading.n_partial) == (echo["n_skipped"], echo["n_partial"])
        assert reading.git_commit == HEAD

    def test_against_the_registered_pins_the_fixture_is_refused(self, built: Built) -> None:
        """Unpatched, the pins are the main set's and the registered calendar's: the fixture's
        nine days and six events are neither."""
        failures = phase4_verdict_failures(built.driver_verdict)
        assert len(failures) == 3, failures  # the span, the calendar, the rejected events
        with pytest.raises(ValueError):
            read_phase4_verdict(built.driver_verdict)


# ------------------------------------------------------------------------------- the plan


class TestThePlan:
    def test_the_main_set_is_5844_days_from_2000(self) -> None:
        """Oracle: §4.3, the main set 2000-01-01 to 2015-12-31 (amendment 2026-11-15)."""
        grid = main_set_grid()
        assert grid.start == datetime(2000, 1, 1, tzinfo=UTC)
        assert grid.end == datetime(2016, 1, 1, tzinfo=UTC) and grid.n_days == 5_844

    def test_the_production_plan_is_sixty_four_chunks_in_six_blocks(self) -> None:
        """Oracle: 5,844 days in 92-day chunks is 63 whole and one of 48; 64 in twelves is six."""
        plan = Phase4RunPlan(grid=main_set_grid(), synthetic_stand_in=False)
        chunks, blocks = plan.chunks(), plan.blocks()
        assert len(chunks) == 64 and chunks[-1].end - chunks[-1].start == timedelta(days=48)
        assert len(blocks) == 6 and [len(b.chunks) for b in blocks] == [12] * 5 + [4]
        assert [c.index for b in blocks for c in b.chunks] == list(range(64))

    def test_two_end_positions_overrun_the_span(self) -> None:
        """Oracle: a 900-s window at a 300-s stride: the last two positions run past the span."""
        assert END_POSITIONS == 2
        assert len(build_window_starts(START, END)) == DAYS * 288 - END_POSITIONS

    def test_the_plan_round_trips_through_its_record(self) -> None:
        plan = Phase4RunPlan(ControlGrid(START, DAYS), True, chunk_days=3, per_block=5)
        assert plan_from_record(json.loads(json.dumps({"plan": plan_record(plan)}))) == plan

    @pytest.mark.parametrize(
        "doc",
        [
            {},
            {"plan": []},
            {"plan": {"start": START.isoformat()}},
            {
                "plan": {
                    "start": START.isoformat(),
                    "n_days": DAYS,
                    "synthetic_stand_in": 1,
                    "chunk_days": 2,
                    "per_block": 2,
                }
            },
        ],
        ids=["none", "not_a_mapping", "incomplete", "a_flag_that_is_not_a_bool"],
    )
    def test_a_malformed_plan_record(self, doc: dict[str, Any]) -> None:
        with pytest.raises(ValueError):
            plan_from_record(doc)

    @pytest.mark.parametrize("value", [0, -1, 2.0, True])
    def test_a_chunking_that_is_not_a_positive_int(self, value: Any) -> None:
        for name in ("chunk_days", "per_block"):
            with pytest.raises(ValueError):
                Phase4RunPlan(ControlGrid(START, DAYS), False, **{name: value})


# ----------------------------------------------------------------------- the registered values


class TestTheRegisteredValues:
    def test_the_row_is_the_pre_registrations(self) -> None:
        """Oracle: §6.6 and Appendix A — k = 50, 900-s windows at a 300-s stride, a 10% holdout,
        p < 0.01, annual and semiannual harmonics, Q over 7 day lags against 18.42."""
        row = PREREGISTERED_ECHO
        assert (row["k_neighbors"], row["window_seconds"], row["stride_seconds"]) == (50, 900, 300)
        assert (row["holdout_fraction"], row["aggregate_p_threshold"]) == (0.1, 0.01)
        assert row["seasonal_harmonics"] == [1, 2]
        assert (row["structure_max_lag_days"], row["structure_q_band"]) == (7, 18.42)
        assert row["peace_day_exclusion_dates"] == [[9, 20], [9, 21], [9, 22]]
        assert (
            row["new_year_exclusion_dates"][0] == [12, 29]
            and len(row["new_year_exclusion_dates"]) == 7
        )

    def test_the_lock_in_gate_reads_the_same_row(self) -> None:
        from gcpsig.controls.runners import aggregator

        assert aggregator.PREREGISTERED_DEFAULTS[aggregator.PHASE4_ANOMALY_SCAN_CONTROL_ID] == dict(
            PREREGISTERED_ECHO
        )
        assert "structure_q_band" not in inspect.getsource(aggregator)

    def test_the_readings_pins_are_their_owners(self) -> None:
        """``is`` for the split (a tuple of ``date`` calls is not interned); the source for the
        digests, which are strings (``docs/testing_instructions.md`` §2.2a)."""
        from gcpsig import config

        assert run.MAIN_SET is config.MAIN_SET
        source = inspect.getsource(run)
        for pin in ("PHASE4_CALENDAR_SHA256", "PHASE4_REJECTED_SHA256"):
            assert getattr(run, pin) == getattr(control, pin)
            assert getattr(control, pin) not in source
