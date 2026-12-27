"""§7.8-D2's era-check driver (``scripts/study1_era_check.py``), driven through its ``main``.

A dry run goes end to end on a synthetic fetch in GCP's format: 181 daily files whose header roster
changes once, on 2001-04-01, eight registered events, and an archive index with every cell valid.
Each guard is then shown firing **through ``main``** and, beside it, its mirror let through
(``docs/testing_instructions.md`` §2.5): a refusal is read by its exit status (3 for the Lock-in
clause's order, 4 for placements owed, 1 for every other refusal) and by the file it did not write
or the stub it did not reach.

Oracles:

- **the synthetic fetch's construction:** the roster changes on one day, so E = 2 cuts there at
  disagreement 0, and the registry puts four events either side of it;
- **the amendment's words** (2026-12-05, second entry) and the Lock-in clause for each guard: no
  main-set read before K, a real run reads K's E and c, the freeze committed byte for byte before
  the replicates are scored, the placements and the archive the ones the freeze names;
- **task-independence:** the freeze written by one task and by two is the same bytes;
- **what was called** (``sys.setprofile``), for the structural test: building the freeze (cut,
  place, merge) on a real cleaned archive calls the header reader and the index builder, the
  positive control, and never the daily parser, the window builder or the feature builder.
"""

from __future__ import annotations

import gzip
import hashlib
import importlib.util
import json
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import FrameType, ModuleType
from typing import Any

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from gcpsig.acquisition import phase1_run
from gcpsig.acquisition.clean import PARQUET_SCHEMA
from gcpsig.acquisition.phase1_run import FETCH_MANIFEST
from gcpsig.acquisition.registry import EventRecord, EventRegistry
from gcpsig.controls import era_freeze as ef
from gcpsig.controls.runners import era_check as ec
from gcpsig.controls.runners import null_control_records as store
from gcpsig.controls.runners.era_check import EpochReplicate
from gcpsig.paths.features import N_CHANNELS
from gcpsig.paths.signature import HEADLINE_DEPTH
from tests._system_path import SYSTEM_PATH
from tests.acquisition.phase1_days import (
    AFTER_K,
    AFTER_R,
    BROKEN_RELEASES,
    DRAFT,
    HEAD,
    break_release,
    write_phase1_verdict,
)
from tests.controls import era_records as er
from tests.test_registered import _document, _written

# A run that reads trial values from a file computes the §5.1 feature through iisignature
# (amendment 2026-12-10, sixth entry): this module's runs, its module fixtures included, are held
# to it (``tests/conftest.py``, ``iisignature_only``).
pytestmark = pytest.mark.usefixtures("iisignature_only")

_ROOT = Path(__file__).resolve().parents[3]
_SCRIPT = _ROOT / "scripts" / "study1_era_check.py"
ORDER_REFUSED, PENDING, REFUSED = 3, 4, 1
SPLIT = date(2001, 4, 1)
ROSTER_A, ROSTER_B = (901, 902, 903, 904, 905), (901, 902, 903, 904, 906)
REASON = "unit test: a dry run at a small B"
DIM = sum(N_CHANNELS**n for n in range(1, HEADLINE_DEPTH + 1))


def _driver() -> ModuleType:
    sys.modules.pop("study1_era_check_test", None)
    spec = importlib.util.spec_from_file_location("study1_era_check_test", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_era_check_test"] = module
    spec.loader.exec_module(module)
    return module


drv = _driver()


class _ReachedError(Exception):
    """Raised by a stub standing where a refused step must not reach."""


def _reached(*_a: object, **_k: object) -> Any:
    raise _ReachedError


def _header_file(day: date, eggs: tuple[int, ...]) -> bytes:
    start = int(datetime(day.year, day.month, day.day, tzinfo=UTC).timestamp())
    lines = [
        '10,1,10,"Samples per record"',
        '10,2,10,"Seconds per record"',
        '10,3,6,"Records per packet"',
        '10,4,200,"Trial size"',
        f'11,1,{len(eggs)},"Eggs reporting"',
        f'11,2,{start},"Start time"',
        f'11,3,{start},"End time"',
        '11,4,1,"Seconds of data"',
        '12,"gmtime",,' + ",".join(str(e) for e in eggs),
        f"13,{start},," + ",".join("100" for _ in eggs),
    ]
    return gzip.compress(("\n".join(lines) + "\n").encode(), mtime=0)


def write_fetch(
    raw: Path,
    first: date,
    last: date,
    split: date,
    roster_of: Callable[[date], tuple[int, ...]] | None = None,
) -> None:
    """A fetch of every day in the span, its manifest recording each file's sha256.

    Each day's header lists ``roster_of(day)``; by default :data:`ROSTER_A` before ``split`` and
    :data:`ROSTER_B` from it.
    """
    raw.mkdir(parents=True, exist_ok=True)
    lines = []
    day = first
    while day <= last:
        eggs = roster_of(day) if roster_of else (ROSTER_A if day < split else ROSTER_B)
        data = _header_file(day, eggs)
        (raw / f"basketdata-{day.isoformat()}.csv.gz").write_bytes(data)
        lines.append(
            json.dumps(
                {
                    "kind": "day",
                    "day": day.isoformat(),
                    "status": "fetched",
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "size": len(data),
                },
                sort_keys=True,
            )
        )
        day += timedelta(days=1)
    (raw / FETCH_MANIFEST).write_text("\n".join(lines) + "\n")


def _fake_replicate(_processed: object, record: dict[str, Any], **_k: object) -> EpochReplicate:
    """A replicate's features, drawn from the record: its event and baseline counts, its seed."""
    n_events = len(record["events"])
    seed = [int(record["replicate"]), *record["group"].encode()]
    rng = np.random.default_rng(seed)
    return EpochReplicate(
        event_features=rng.normal(size=(n_events, DIM)),
        baseline_features=rng.normal(size=(ef.set_baselines(record), DIM)),
        sub_window_tau=3,
        window_seconds=900,
    )


@dataclass
class World:
    tmp: Path
    raw: Path
    processed: Path
    registry: Path
    out: Path
    index_calls: list[tuple[date, date]]

    def plan(self, *extra: str, kind: str = "--synthetic-stand-in") -> list[str]:
        dry = (
            [
                "--epochs",
                "2",
                "--first",
                er.SMALL_FIRST.isoformat(),
                "--last",
                er.SMALL_LAST.isoformat(),
                "--replicates",
                "3",
                "--permutations",
                "99",
                "--exploratory-reason",
                REASON,
            ]
            if kind == "--synthetic-stand-in"
            else []
        )
        return [
            "plan",
            kind,
            "--raw",
            str(self.raw),
            "--processed",
            str(self.processed),
            "--registry",
            str(self.registry),
            "--out",
            str(self.out),
            *dry,
            *extra,
        ]

    def step(self, name: str, *extra: str) -> list[str]:
        return [name, "--out", str(self.out), *extra]

    def doc(self, name: str) -> dict[str, Any]:
        loaded: dict[str, Any] = json.loads((self.out / name).read_text())
        return loaded

    def as_real(self) -> None:
        """Turn the dry plan, its records and its freeze into a real run's, to reach the real
        branches' guards. Each record names its plan, so it is stamped with the real one's digest."""
        plan = self.doc(drv.PLAN_FILE)
        (self.out / drv.PLAN_FILE).write_text(json.dumps({**plan, "kind": ef.REAL}))
        for path in self.out.glob("*/*/*.json"):
            record = json.loads(path.read_text())
            record["plan_sha256"] = store.plan_sha256(self.out)
            path.write_text(json.dumps(record) + "\n")
        if (self.out / drv.FREEZE_FILE).exists():
            freeze = self.doc(drv.FREEZE_FILE)
            (self.out / drv.FREEZE_FILE).write_bytes(ef.freeze_bytes({**freeze, "kind": ef.REAL}))


def code(argv: list[str]) -> int:
    try:
        return int(drv.main(argv))
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else REFUSED


def make_world(tmp: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    raw, processed, out = tmp / "raw", tmp / "processed", tmp / "out"
    write_fetch(raw, er.SMALL_FIRST, er.SMALL_LAST, SPLIT)
    processed.mkdir()
    registry = tmp / "registry.html"
    registry.write_bytes(b"<html>a registry stand-in</html>")
    calls: list[tuple[date, date]] = []

    def index(_processed: object, first: date, last: date) -> Any:
        calls.append((first, last))
        return er.full_index(first, last)

    monkeypatch.setattr(drv, "start_state", lambda _driver: HEAD)
    monkeypatch.setattr(drv, "unmoved", lambda _commit, _driver: None)
    monkeypatch.setattr(drv, "load_event_registry", lambda _path: er.small_registry())
    monkeypatch.setattr(drv, "build_archive_index", index)
    monkeypatch.setattr(ef, "epoch_replicate", _fake_replicate)
    return World(tmp, raw, processed, registry, out, calls)


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    return make_world(tmp_path, monkeypatch)


def build_freeze(w: World, *place: str) -> None:
    assert code(w.plan()) == 0
    assert code(w.step("cut")) == 0
    assert code(w.step("place", *place)) == 0
    assert code(w.step("merge")) == 0


class TestADryRunEndToEnd:
    def test_the_cut_the_placements_the_freeze_and_the_verdict(self, world: World) -> None:
        assert code(world.plan()) == 0
        assert code(world.step("merge")) == REFUSED  # nothing cut yet
        assert code(world.step("cut")) == 0
        cut = world.doc(drv.CUT_FILE)
        assert [e["first_day"] for e in cut["epochs"]] == ["2001-01-01", "2001-04-01"]
        assert cut["disagreement"] == 0 and cut["optimum_unique"]
        assert cut["event_counts"] == {"e00": 4, "e01": 4}
        assert cut["days_with_file"] == 181
        assert code(world.step("merge")) == PENDING  # placements owed, the freeze not written
        assert not (world.out / drv.FREEZE_FILE).exists()
        assert code(world.step("place")) == 0
        assert world.index_calls == [(er.SMALL_FIRST, er.SMALL_LAST)]  # the pool: the whole span
        for label in ("e00", "e01"):
            records = store.read_records(world.out, f"placements/{label}", 3, HEAD)
            first, last = (
                (date(2001, 1, 1), date(2001, 3, 31))
                if label == "e00"
                else (
                    SPLIT,
                    er.SMALL_LAST,
                )
            )
            for record in records:
                for window, _ in ef.placement_contrast(record):
                    assert first <= window.t_start.date() <= last
        assert code(world.step("place")) == 0  # nothing owed: no second index
        assert len(world.index_calls) == 1
        assert code(world.step("merge")) == 0
        freeze = ef.read_freeze((world.out / drv.FREEZE_FILE).read_bytes())
        assert [m.label for m in freeze.plan] == ["e00", "e01"]
        assert freeze.doc["kind"] == ef.STAND_IN and freeze.doc["epoch_count"] == 2
        assert code(world.step("run")) == 0
        assert code(world.step("compose")) == 0
        envelope = json.loads((world.out / drv.VERDICT_FILE).read_text())
        result = envelope["result"]
        assert result["kind"] == ef.STAND_IN and result["freeze_sha256"] == freeze.sha256
        assert [v["epoch"] for v in result["check"]["epochs"]] == ["e00", "e01"]
        assert all(len(v["p_values"]) == 3 for v in result["check"]["epochs"])
        assert result["check"]["registered"] is False  # three replicates at B = 99
        assert set(result["audit"]) == {"e00", "e01"}
        # E′ and a clean archive's adoption probability at it, the pair §7.8-D2 reports (amendment
        # 2026-12-08, seventh entry); oracle: the amendment's 1 − (1 − 0.0924)^E′, at E′ = 2.
        assert result["merged_epoch_count"] == 2
        assert result["clean_adoption_rate"] == pytest.approx(1 - (1 - 0.0924) ** 2, rel=1e-12)
        assert ef.era_verdict_failures(envelope, freeze)  # every reader refuses a dry run's

    def test_the_freeze_is_the_same_whichever_tasks_draw_it(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        one = make_world(tmp_path / "one", monkeypatch)
        build_freeze(one)
        two = make_world(tmp_path / "two", monkeypatch)
        assert code(two.plan()) == 0 and code(two.step("cut")) == 0
        assert code(two.step("place", "--task", "1", "--tasks", "2")) == 0
        assert code(two.step("merge")) == PENDING
        assert code(two.step("place", "--task", "0", "--tasks", "2")) == 0
        assert code(two.step("merge")) == 0
        assert (one.out / drv.FREEZE_FILE).read_bytes() == (two.out / drv.FREEZE_FILE).read_bytes()

    def test_with_more_workers_the_index_is_built_by_year_and_the_freeze_is_the_same(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """:func:`index_by_year` is held to ``build_archive_index`` in
        ``tests/supervised/phase3/test_many_core.py``; here, that ``place`` asks it."""
        one = make_world(tmp_path / "one", monkeypatch)
        build_freeze(one)
        two = make_world(tmp_path / "two", monkeypatch)
        asked: list[int] = []

        def by_year(_processed: object, first: date, last: date, *, workers: int) -> Any:
            asked.append(workers)
            return er.full_index(first, last)

        monkeypatch.setattr(drv, "index_by_year", by_year)
        build_freeze(two, "--workers", "2")
        assert asked == [2]
        assert (one.out / drv.FREEZE_FILE).read_bytes() == (two.out / drv.FREEZE_FILE).read_bytes()


#: The day the cut isolates in :class:`TestAnEpochWithAnEventWithNoPlacement`: its header lists
#: three eggs more than every other day's.
SHORT_DAY = date(2001, 3, 10)


def _short_epoch_registry() -> EventRegistry:
    """Two one-hour events in each of three stretches, two of them on :data:`SHORT_DAY`."""
    starts = [
        datetime(2001, 1, 20, 3, tzinfo=UTC),
        datetime(2001, 2, 7, 11, tzinfo=UTC),
        datetime(SHORT_DAY.year, SHORT_DAY.month, SHORT_DAY.day, 3, tzinfo=UTC),
        datetime(SHORT_DAY.year, SHORT_DAY.month, SHORT_DAY.day, 15, tzinfo=UTC),
        datetime(2001, 4, 22, 1, tzinfo=UTC),
        datetime(2001, 5, 9, 14, tzinfo=UTC),
    ]
    return EventRegistry(events=tuple(er._event(i + 1, s) for i, s in enumerate(starts)))


class TestAnEpochWithAnEventWithNoPlacement:
    """Round 7's I1, through ``main``: the behaviour lens's reproduction made a test. The header
    lists three more eggs on 2001-03-10 alone, so the cut at E = 3 isolates that day as e01, which
    holds two one-hour events. A one-day epoch has one whole-day shift, 0, and it leaves each event
    on its own registered window, so no placement of e01 exists. Before the owner's decision of
    2026-12-10 (amendment 2026-12-10, third entry) the merge rule asked for e01's placements,
    ``place`` refused on every draw and ``merge`` named e01 owed for good: no freeze could be
    written. Oracle: that decision's words, an epoch where some event has no possible placement
    merges into the preceding one as too small to test, decided from metadata; the counts by hand
    (e00 is 68 days, and each of its events' own day is refused)."""

    @pytest.fixture
    def short(self, world: World, monkeypatch: pytest.MonkeyPatch) -> World:
        import shutil

        shutil.rmtree(world.raw)
        extra = (*ROSTER_A, 906, 907, 908)
        write_fetch(
            world.raw,
            er.SMALL_FIRST,
            er.SMALL_LAST,
            SPLIT,
            roster_of=lambda day: extra if day == SHORT_DAY else ROSTER_A,
        )
        monkeypatch.setattr(drv, "load_event_registry", lambda _path: _short_epoch_registry())
        argv = world.plan()
        argv[argv.index("--epochs") + 1] = "3"
        assert code(argv) == 0
        assert code(world.step("cut")) == 0
        cut = world.doc(drv.CUT_FILE)
        assert [(e["label"], e["first_day"], e["last_day"]) for e in cut["epochs"]] == [
            ("e00", "2001-01-01", "2001-03-09"),
            ("e01", "2001-03-10", "2001-03-10"),
            ("e02", "2001-03-11", "2001-06-30"),
        ]
        assert cut["event_counts"] == {"e00": 2, "e01": 2, "e02": 2}
        return world

    def test_it_merges_into_the_preceding_epoch_and_the_freeze_is_written(
        self, short: World
    ) -> None:
        rounds = []
        for _ in range(3):  # each group the rule asks about, enumerated and placed in turn
            rounds.append((code(short.step("place")), code(short.step("merge"))))
            if rounds[-1][1] == 0:
                break
        assert rounds == [(0, PENDING), (0, 0)]  # e00, e01, e02 alone; then e00+e01
        freeze = ef.read_freeze((short.out / drv.FREEZE_FILE).read_bytes())
        assert [m.members for m in freeze.plan] == [("e00", "e01"), ("e02",)]
        assert [m.n_events for m in freeze.plan] == [4, 2]
        assert freeze.doc["merges"] == [
            {
                "members": ["e01"],
                "reason": ec.NO_PLACEMENT,
                "into": ["e00"],
                "events_without_a_place": [3, 4],
            }
        ]
        # e01 was enumerated, found no placement for either event, and never owed a placement.
        (shifts,) = store.read_records(short.out, "shifts/e01", 1, HEAD)
        assert shifts["events"] == [
            {"event_id": 3, "shifts": 0, "first_placement": None},
            {"event_id": 4, "shifts": 0, "first_placement": None},
        ]
        # e00 alone: every day of its 68 but each event's own; the first, 01-01, places each.
        (alone,) = store.read_records(short.out, "shifts/e00", 1, HEAD)
        assert alone["events"] == [
            {"event_id": 1, "shifts": 67, "first_placement": -19},
            {"event_id": 2, "shifts": 67, "first_placement": -37},
        ]
        assert not (short.out / "placements" / "e01").exists()
        assert sorted(p.name for p in (short.out / "placements").iterdir()) == [
            "e00",
            "e00+e01",
            "e02",
        ]
        # The verdict composes on it: the merged epoch is one the check tests.
        assert code(short.step("run")) == 0
        assert code(short.step("compose")) == 0
        result = short.doc(drv.VERDICT_FILE)["result"]
        assert [v["epoch"] for v in result["check"]["epochs"]] == ["e00+e01", "e02"]

    def test_an_enumeration_gone_is_owed_again(self, short: World) -> None:
        """The rule reads e01's enumeration to merge it, and the freeze names its events with no
        placement from it; with the record gone the rule asks for it again: merge exits 4 and
        writes nothing."""
        assert code(short.step("place")) == 0 and code(short.step("merge")) == PENDING
        assert code(short.step("place")) == 0
        (short.out / "shifts" / "e01" / "000.json").unlink()
        assert code(short.step("merge")) == PENDING
        assert not (short.out / drv.FREEZE_FILE).exists()

    def test_an_enumeration_filed_under_another_group_is_refused(self, short: World) -> None:
        assert code(short.step("place")) == 0
        e00 = short.out / "shifts" / "e00" / "000.json"
        (short.out / "shifts" / "e01" / "000.json").write_bytes(e00.read_bytes())
        assert code(short.step("merge")) == REFUSED
        assert not (short.out / drv.FREEZE_FILE).exists()

    def test_another_task_s_enumeration_must_be_this_one_s(self, short: World) -> None:
        """Every task makes the same enumeration and the first written stands: a second writer
        finding one checks it is the same, and refuses another."""
        event = {"event_id": 1, "shifts": 67, "first_placement": -19}
        record = {"replicate": 0, "group": "e00", "events": [event]}
        drv._write_shifts(short.out, record, commit=HEAD, contact=None)
        drv._write_shifts(short.out, record, commit=HEAD, contact=None)  # the same: let through
        other = {**record, "events": [{**event, "first_placement": -18}]}
        with pytest.raises(ValueError):
            drv._write_shifts(short.out, other, commit=HEAD, contact=None)


#: Set F's two joint shapes (amendment 2026-12-10, third entry): event 4's hours, and the hour 03-13
#: loses.
JOINT_SHAPES = {"d": (1, 10), "e": (3, 11)}
#: Each shape's enumeration of e01, by hand: each event alone has a placement.
JOINT_ENUMERATION = {
    # Event 3 (03-10): 03-11 holds event 4, 03-13 no cell at 10:00, so only 03-12; event 4 (03-11):
    # 03-10 holds event 3, 03-13 no cell, so only 03-12. Both alone on 03-12 at 10:00.
    "d": [
        {"event_id": 3, "shifts": 1, "first_placement": 2},
        {"event_id": 4, "shifts": 1, "first_placement": 1},
    ],
    # Event 3: 03-12 or 03-13 (its T-window, 10:22:30, misses the lost hour); event 4 (10:00 to
    # 12:59, its T-window 11:22:30 in the lost hour on 03-13): only 03-12.
    "e": [
        {"event_id": 3, "shifts": 2, "first_placement": 2},
        {"event_id": 4, "shifts": 1, "first_placement": 1},
    ],
}


class TestAnEpochWithASeededPlacementThatCannotBeDrawn:
    """Set F's joint shapes, through ``main`` (the owner's decision of 2026-12-10 on round 7's I1
    and set F's joint case (option C), amendment 2026-12-10, third entry). The header lists three
    more eggs on 03-10 .. 03-13 alone, so the cut at E = 3 isolates those four days as e01, which
    holds events 3 (03-10, 10:00, one hour) and 4 (03-11, 10:00); the index holds no cell on 03-13
    for one hour. Each event alone has a placement, so the enumeration merges nothing
    (:data:`JOINT_ENUMERATION`):

    - (d) event 4 lasts an hour and 03-13 loses 10:00: both events' one shift lands on 03-12 at
      10:00, so no placement of both exists, and every seeded draw gives up.
    - (e) event 4 lasts three hours and 03-13 loses 11:00, its T-window's hour and not event 3's.
      A placement of both exists (3 on 03-13, 4 on 03-12), and the draw, placing event 3 first,
      misses it at the seeds where event 3 takes 03-12.

    Before the decision ``place`` raised on e01's draws and ``merge`` named it owed for good: no
    freeze could be written. Now each draw that gives up is recorded, e01 merges into e00, and the
    freeze names the first replicate not drawn. The plan draws four replicates a group."""

    @pytest.fixture(params=sorted(JOINT_SHAPES))
    def joint(
        self, request: pytest.FixtureRequest, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> tuple[str, World]:
        import shutil

        shape = str(request.param)
        hours, lost = JOINT_SHAPES[shape]
        shutil.rmtree(world.raw)
        extra = (*ROSTER_A, 906, 907, 908)
        write_fetch(
            world.raw,
            er.SMALL_FIRST,
            er.SMALL_LAST,
            SPLIT,
            roster_of=lambda day: extra if er.JOINT_FIRST <= day <= er.JOINT_LAST else ROSTER_A,
        )
        monkeypatch.setattr(drv, "load_event_registry", lambda _path: er.joint_registry(hours))

        def index(_processed: object, first: date, last: date) -> Any:
            return er.gapped_index(er.JOINT_LAST, lost, first, last)

        monkeypatch.setattr(drv, "build_archive_index", index)
        argv = world.plan()
        argv[argv.index("--epochs") + 1] = "3"
        argv[argv.index("--replicates") + 1] = "4"
        assert code(argv) == 0
        assert code(world.step("cut")) == 0
        cut = world.doc(drv.CUT_FILE)
        assert [(e["label"], e["first_day"], e["last_day"]) for e in cut["epochs"]] == [
            ("e00", "2001-01-01", "2001-03-09"),
            ("e01", "2001-03-10", "2001-03-13"),
            ("e02", "2001-03-14", "2001-06-30"),
        ]
        assert cut["event_counts"] == {"e00": 2, "e01": 2, "e02": 2}
        return shape, world

    def test_it_merges_into_the_preceding_epoch_and_the_freeze_is_written(
        self, joint: tuple[str, World]
    ) -> None:
        shape, w = joint
        rounds = []
        for _ in range(3):  # each group the rule asks about, enumerated and placed in turn
            rounds.append((code(w.step("place")), code(w.step("merge"))))
            if rounds[-1][1] == 0:
                break
        assert rounds == [(0, PENDING), (0, 0)]  # e00, e01, e02 alone; then e00+e01
        (shifts,) = store.read_records(w.out, "shifts/e01", 1, HEAD)
        assert shifts["events"] == JOINT_ENUMERATION[shape]
        records = store.read_records(w.out, "placements/e01", 4, HEAD)
        gave_up = [r["replicate"] for r in records if ef.is_not_drawn(r)]
        if shape == "d":
            assert gave_up == [0, 1, 2, 3]  # no placement of both exists
        else:
            assert 0 < len(gave_up) < 4  # one exists, and the draw finds it at some seeds only
        freeze = ef.read_freeze((w.out / drv.FREEZE_FILE).read_bytes())
        assert [m.members for m in freeze.plan] == [("e00", "e01"), ("e02",)]
        assert freeze.doc["merges"] == [
            {
                "members": ["e01"],
                "reason": ec.NOT_DRAWN,
                "into": ["e00"],
                "replicate_not_drawn": min(gave_up),
            }
        ]
        # The merged group is placed again, every draw of it made, and the verdict composes.
        merged = store.read_records(w.out, "placements/e00+e01", 4, HEAD)
        assert not any(ef.is_not_drawn(r) for r in merged)
        assert code(w.step("run")) == 0
        assert code(w.step("compose")) == 0
        result = w.doc(drv.VERDICT_FILE)["result"]
        assert [v["epoch"] for v in result["check"]["epochs"]] == ["e00+e01", "e02"]


class TestTheRunScoresByTheEraCheckSEngine:
    """Lever (i) through ``main`` (``docs/optimization_ledger.md`` row 26): ``run`` scores each
    replicate by Test A from sufficient sums and records production's p. The oracle is production's
    Test A (``run_test_a_on_features``: three Grams a draw) on the same replicate's features, at the
    plan's c and B and the era check's seed; the spies show which engine ran."""

    def test_the_recorded_p_values_are_production_test_a_s(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import gcpsig.mmd.permutation as pm
        import gcpsig.supervised.test_a as test_a
        from gcpsig.controls.runners import era_check as era
        from gcpsig.supervised.test_a import run_test_a_on_features

        build_freeze(world)
        sums: list[int] = []
        from gcpsig.mmd.permutation import linear_sum_permutation_test as engine

        def counted(*a: Any, **k: Any) -> Any:
            sums.append(1)
            return engine(*a, **k)

        with monkeypatch.context() as mp:
            mp.setattr(era, "linear_sum_permutation_test", counted)
            mp.setattr(test_a, "permutation_test", _reached)
            mp.setattr(pm, "permutation_test", _reached)
            assert code(world.step("run")) == 0
        assert len(sums) == 2 * 3  # two epochs, three replicates each
        plan = world.doc(drv.PLAN_FILE)
        compared = []
        for label in ("e00", "e01"):
            placements = store.read_records(world.out, f"placements/{label}", 3, HEAD)
            recorded = store.read_records(world.out, drv._replicate_dir(label), 3, HEAD)
            for r, (placement, scored) in enumerate(zip(placements, recorded, strict=True)):
                rep = _fake_replicate(None, placement)
                production = run_test_a_on_features(
                    rep.event_features,
                    rep.baseline_features,
                    depth=HEADLINE_DEPTH,
                    T_seconds=900,
                    c_phi=float(plan["c_phi"]),
                    kernel="linear",
                    B=int(plan["n_permutations"]),
                    seed=era.era_check_seed(label, r),
                    exploratory_reason=REASON,
                )
                assert scored["p"] == production.p_value
                compared.append(production.p_value)
        assert len(set(compared)) > 1  # the oracle can fail: the p-values differ by replicate


class TestThePlan:
    @pytest.mark.parametrize("copied", [True, False], ids=["a-copy", "none"])
    def test_a_window_two_events_register_is_counted_once_and_stated(
        self, world: World, monkeypatch: pytest.MonkeyPatch, copied: bool
    ) -> None:
        """§4.2 as the owner decided on 2026-12-08 (item 25 (a)): the era check reads the main set
        Test A reads, so a window two events register identically is one of its events, and its
        plan states the other read through it. Oracle: that text; event 9 registers event 1's
        window. The mirror, no copy: eight events, nothing stated."""
        from dataclasses import replace

        events = er.small_registry().events
        extra = (replace(events[0], id=9, description="e9"),) if copied else ()
        monkeypatch.setattr(
            drv, "load_event_registry", lambda _path: EventRegistry(events=(*events, *extra))
        )
        assert code(world.plan()) == 0
        plan = world.doc(drv.PLAN_FILE)
        assert plan["n_events"] == 8
        assert plan["window_sharing"] == {
            "read_once": [{"event": 9, "read_by": 1}] if copied else [],
            "partial_overlaps": [],
        }

    @pytest.mark.parametrize(
        "extra",
        [
            ["--epochs", "11"],
            ["--first", "1999-06-01"],
            ["--replicates", "3", "--exploratory-reason", ""],
        ],
        ids=["E-off-grid", "span-outside-main-set", "empty-reason"],
    )
    def test_a_dry_plan_off_the_rules_is_refused(self, world: World, extra: list[str]) -> None:
        argv = world.plan()
        for flag, value in zip(extra[::2], extra[1::2], strict=True):
            argv[argv.index(flag) + 1] = value
        assert code(argv) == REFUSED
        assert not (world.out / drv.PLAN_FILE).exists()

    @pytest.mark.parametrize("flag", ["--replicates", "--permutations"])
    def test_below_a_floor_without_a_reason_is_refused(self, world: World, flag: str) -> None:
        """One flag below its floor, the other at its own: refused without a reason."""
        argv = world.plan()
        k = argv.index("--exploratory-reason")
        del argv[k : k + 2]
        argv[argv.index("--replicates") + 1] = "3" if flag == "--replicates" else "200"
        argv[argv.index("--permutations") + 1] = "99" if flag == "--permutations" else "10000"
        assert code(argv) == REFUSED
        assert not (world.out / drv.PLAN_FILE).exists()
        # the mirror: both at their floors need no reason
        argv[argv.index("--replicates") + 1] = "200"
        argv[argv.index("--permutations") + 1] = "10000"
        assert code(argv) == 0

    def test_a_dry_plan_names_its_e(self, world: World) -> None:
        argv = world.plan()
        k = argv.index("--epochs")
        del argv[k : k + 2]
        assert code(argv) == REFUSED

    def test_a_real_plan_takes_no_dry_flag(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self._real_ready(world, monkeypatch)
        monkeypatch.setattr(
            drv, "REGISTRY_SNAPSHOT_SHA256", hashlib.sha256(world.registry.read_bytes()).hexdigest()
        )
        assert code(world.plan("--epochs", "2", kind="--real")) == REFUSED
        assert not (world.out / drv.PLAN_FILE).exists()
        assert code(world.plan(kind="--real")) == 0  # the mirror: the same plan without it

    def test_a_real_plan_reads_k_s_e_and_c_and_the_pinned_registry(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        registered = self._real_ready(world, monkeypatch)
        monkeypatch.setattr(drv, "REGISTRY_SNAPSHOT_SHA256", "0" * 64)
        assert code(world.plan(kind="--real")) == REFUSED  # not the pinned snapshot
        monkeypatch.setattr(
            drv, "REGISTRY_SNAPSHOT_SHA256", hashlib.sha256(world.registry.read_bytes()).hexdigest()
        )
        assert code(world.plan(kind="--real")) == 0
        plan = world.doc(drv.PLAN_FILE)
        assert (plan["epochs"], plan["c_phi"]) == (10, 0.5)  # _document()'s E and c
        assert (plan["replicates"], plan["n_permutations"]) == (200, 10_000)
        assert (plan["first"], plan["last"]) == ("2000-01-01", "2015-12-31")
        assert plan["registered"]["sha256"] == hashlib.sha256(registered.read_bytes()).hexdigest()

    @pytest.mark.parametrize("e", [9, 1])
    def test_a_real_plan_refuses_an_e_that_is_not_ten(
        self, world: World, monkeypatch: pytest.MonkeyPatch, e: int
    ) -> None:
        """Review round 7's E guard: E is ten by rule (amendment 2026-12-08, seventh entry), so a
        real plan refuses a registered file holding another E on §7.8-D2's grid, and writes nothing
        (each consumer's hold compares the freeze with its own file's E, so a check and its
        consumers run on one such file would otherwise be admitted together). Mirrors: the same
        file at E = 10 plans, and a dry run keeps the grid."""
        monkeypatch.setattr(
            drv, "REGISTRY_SNAPSHOT_SHA256", hashlib.sha256(world.registry.read_bytes()).hexdigest()
        )

        def real(epochs: int) -> list[str]:
            document = _document()
            document["era_check"] = {"epoch_count": epochs}
            return [*world.plan(kind="--real"), "--registered", str(_written(document, world.tmp))]

        assert code(real(e)) == REFUSED
        assert not (world.out / drv.PLAN_FILE).exists()
        assert code(real(10)) == 0
        assert world.doc(drv.PLAN_FILE)["epochs"] == 10
        (world.out / drv.PLAN_FILE).unlink()
        argv = world.plan()
        argv[argv.index("--epochs") + 1] = str(e)
        assert code(argv) == 0 and world.doc(drv.PLAN_FILE)["epochs"] == e

    @staticmethod
    def _real_ready(world: World, monkeypatch: pytest.MonkeyPatch) -> Path:
        registered = _written(_document(), world.tmp)
        argv_plan = world.plan

        def plan(*extra: str, kind: str = "--synthetic-stand-in") -> list[str]:
            return [*argv_plan(*extra, kind=kind), "--registered", str(registered)]

        monkeypatch.setattr(world, "plan", plan)
        return registered


class TestTheLockInOrder:
    """No step reads the main set's files before K (the Lock-in clause): a real step's contact is
    refused, exit 3, before its first read, for each lock state short of K; after K it reaches it."""

    @pytest.mark.parametrize("state", [DRAFT, AFTER_R], ids=["draft", "after-R"])
    @pytest.mark.parametrize("step", ["cut", "place", "merge", "run", "compose"])
    def test_before_k_every_reading_step_exits_3(
        self, world: World, monkeypatch: pytest.MonkeyPatch, state: Any, step: str
    ) -> None:
        build_freeze(world)
        world.as_real()
        for name in (drv.ROSTERS_FILE, drv.CUT_FILE) if step == "cut" else ():
            (world.out / name).unlink()
        if step == "merge":
            (world.out / drv.FREEZE_FILE).unlink()
        if step == "place":
            for path in (world.out / "placements" / "e01").glob("*.json"):
                path.unlink()
        monkeypatch.setattr(drv, "read_lock_state", lambda *_a, **_k: state)
        monkeypatch.setattr(ef, "read_header_rosters", _reached)
        monkeypatch.setattr(drv, "build_archive_index", _reached)
        monkeypatch.setattr(drv, "read_clean_record", _reached)
        monkeypatch.setattr(ef, "committed_freeze", _reached)
        assert code(world.step(step)) == ORDER_REFUSED
        if step == "cut":
            assert not (world.out / drv.ROSTERS_FILE).exists()
        if step == "merge":
            assert not (world.out / drv.FREEZE_FILE).exists()

    def test_after_k_the_cut_reaches_the_headers(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert code(world.plan()) == 0
        world.as_real()
        monkeypatch.setattr(drv, "read_lock_state", lambda *_a, **_k: AFTER_K)
        monkeypatch.setattr(ef, "read_header_rosters", _reached)
        with pytest.raises(_ReachedError):
            drv.main(world.step("cut"))


class TestARealPlacement:
    def test_it_needs_the_archive_cleaned_at_this_commit(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert code(world.plan()) == 0 and code(world.step("cut")) == 0
        world.as_real()
        monkeypatch.setattr(drv, "read_lock_state", lambda *_a, **_k: AFTER_K)
        monkeypatch.setattr(drv, "build_archive_index", _reached)
        assert code(world.step("place")) == REFUSED  # no cleaning record in the processed dir
        monkeypatch.setattr(drv, "read_clean_record", lambda *_a, **_k: {"git_head": HEAD})
        with pytest.raises(_ReachedError):
            drv.main(world.step("place"))

    def test_placements_from_another_commit_are_refused(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert code(world.plan()) == 0 and code(world.step("cut")) == 0
        assert code(world.step("place", "--pilot", "1")) == 0
        monkeypatch.setattr(drv, "start_state", lambda _driver: "e" * 40)
        assert code(world.step("place")) == REFUSED


class TestARealRunReadsTheCommittedFreeze:
    @pytest.fixture
    def real(self, world: World, monkeypatch: pytest.MonkeyPatch) -> World:
        build_freeze(world)
        world.as_real()
        monkeypatch.setattr(drv, "read_lock_state", lambda *_a, **_k: AFTER_K)
        data = (world.out / drv.FREEZE_FILE).read_bytes()
        monkeypatch.setattr(ef, "committed_freeze", lambda _repo: data)
        # Released by §11's hold, whose own cases are test_the_phase_1_hold_comes_first's.
        verdict = write_phase1_verdict(world.tmp / "p1" / "phase1_reproduction.json", HEAD)
        step = world.step

        def held_step(name: str, *extra: str) -> list[str]:
            given = ("--phase1-verdict", str(verdict)) if name == "run" else ()
            return step(name, *given, *extra)

        monkeypatch.setattr(world, "step", held_step)
        return world

    def test_the_committed_freeze_lets_the_run_through(self, real: World) -> None:
        assert code(real.step("run")) == 0
        assert store.recorded_by_commit(real.out, "replicates/e00", 3) == {HEAD: 3}

    @pytest.mark.parametrize("held", ["none", "absent", "another_commit", *BROKEN_RELEASES])
    def test_the_phase_1_hold_comes_first(
        self, real: World, monkeypatch: pytest.MonkeyPatch, held: str
    ) -> None:
        """§11 (amendment 2026-12-27, second entry): the run computes Test A on the real archive after
        check 2, so it waits with Phases 3-5. Exit 3, before the freeze or the archive is read; the
        mirror is the test above. Check 2 passes in the made-up verdict, which decides nothing."""
        monkeypatch.setattr(ef, "committed_freeze", _reached)
        verdict = real.tmp / "held" / "phase1_reproduction.json"
        if held != "absent":
            write_phase1_verdict(verdict, "d" * 40 if held == "another_commit" else HEAD)
        if held in BROKEN_RELEASES:
            break_release(verdict, held)
        argv = ["run", "--out", str(real.out)]
        if held != "none":
            argv += ["--phase1-verdict", str(verdict)]
        assert code(argv) == ORDER_REFUSED
        assert not (real.out / "replicates").exists()

    def test_no_committed_freeze(self, real: World, monkeypatch: pytest.MonkeyPatch) -> None:
        def none(_repo: Path) -> bytes:
            raise FileNotFoundError("HEAD commits no configs/era_freeze.json")

        monkeypatch.setattr(ef, "committed_freeze", none)
        assert code(real.step("run")) == REFUSED
        assert not (real.out / "replicates").exists()

    def test_a_committed_freeze_that_is_not_out_s(
        self, real: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(ef, "committed_freeze", lambda _repo: er.freeze_bytes())
        assert code(real.step("run")) == REFUSED
        assert not (real.out / "replicates").exists()

    def test_a_placement_changed_after_the_freeze(self, real: World) -> None:
        path = store.record_path(real.out, "placements/e01", 2)
        doc = json.loads(path.read_text())
        doc["record"]["redraws"]["registered"] += 1
        path.write_text(json.dumps(doc))
        assert code(real.step("run")) == REFUSED
        assert not (real.out / "replicates").exists()

    def test_an_archive_that_is_not_the_frozen_one(self, real: World) -> None:
        (real.processed / "2001.parquet").write_bytes(b"another archive")
        assert code(real.step("run")) == REFUSED
        assert not (real.out / "replicates").exists()

    def test_a_dry_freeze_under_a_real_plan(
        self, real: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        freeze = real.doc(drv.FREEZE_FILE)
        data = ef.freeze_bytes({**freeze, "kind": ef.STAND_IN})
        (real.out / drv.FREEZE_FILE).write_bytes(data)
        monkeypatch.setattr(ef, "committed_freeze", lambda _repo: data)
        assert code(real.step("run")) == REFUSED

    def test_a_real_compose_whose_verdict_does_not_read_back_exits_1(self, real: World) -> None:
        """Three replicates at B = 99: not the registered check, so Phase 3 would refuse it."""
        assert code(real.step("run")) == 0
        assert code(real.step("compose")) == REFUSED


class TestADayLeftOut:
    def test_a_day_listed_for_its_headers_trial_size_has_no_roster(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """§4.1 (amendment 2026-12-26): as a day with no file, though its header could be read."""
        day = date(2001, 2, 2)
        data = gzip.decompress(_header_file(day, ROSTER_A)).replace(b"10,4,200", b"10,4,32")
        data = gzip.compress(data, mtime=0)
        path = world.raw / f"basketdata-{day}.csv.gz"
        manifest = world.raw / FETCH_MANIFEST
        old = hashlib.sha256(path.read_bytes()).hexdigest()
        path.write_bytes(data)
        manifest.write_text(manifest.read_text().replace(old, hashlib.sha256(data).hexdigest()))
        record = world.tmp / "days_not_held.csv"
        record.write_text(
            f"day,outcome,seen,evidence\n{day},unreadable,2026-12-26,header trial size 32 not 200\n"
        )
        monkeypatch.setattr(phase1_run, "DAYS_NOT_HELD_PATH", record)
        assert code(world.plan()) == 0
        assert code(world.step("cut")) == 0
        rosters = json.loads((world.out / drv.ROSTERS_FILE).read_text())
        assert rosters["inputs"]["days_without_file"] == [day.isoformat()]
        cut = json.loads((world.out / drv.CUT_FILE).read_text())
        assert cut["days_with_file"] == (er.SMALL_LAST - er.SMALL_FIRST).days


class TestRecordsAreWrittenOnlyUnmoved:
    def test_a_moved_tree_writes_nothing(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert code(world.plan()) == 0

        def moved(_commit: str, _driver: Path) -> None:
            raise RuntimeError("src/ moved")

        monkeypatch.setattr(drv, "unmoved", moved)
        assert code(world.step("cut")) == REFUSED
        assert not (world.out / drv.ROSTERS_FILE).exists()

    def test_a_fetch_file_that_is_not_the_manifest_s_is_refused(self, world: World) -> None:
        assert code(world.plan()) == 0
        day = world.raw / "basketdata-2001-02-02.csv.gz"
        day.write_bytes(_header_file(date(2001, 2, 2), ROSTER_B))
        assert code(world.step("cut")) == REFUSED
        assert not (world.out / drv.ROSTERS_FILE).exists()


# ------------------------------------------------------------------------------- the structural test

STRUCT_FIRST, STRUCT_LAST, STRUCT_SPLIT = date(2002, 3, 4), date(2002, 3, 24), date(2002, 3, 14)
STRUCT_EGGS = (901, 902, 903)


def _structural_registry() -> EventRegistry:
    starts = [
        datetime(2002, 3, 6, 12, tzinfo=UTC),
        datetime(2002, 3, 9, 12, tzinfo=UTC),
        datetime(2002, 3, 17, 12, tzinfo=UTC),
        datetime(2002, 3, 20, 12, tzinfo=UTC),
    ]
    return EventRegistry(
        events=tuple(
            EventRecord(
                id=i + 1,
                asterisk=False,
                description=f"e{i + 1}",
                windows=((s, s + timedelta(hours=1, seconds=-1)),),
                resolution="1-sec",
                recipe="Stouffer Z Meanshift",
                statistic="Chisquare 600 df weight",
                include_status="accepted",
                include_note=None,
                include_hedged=False,
                is_excluded=False,
            )
            for i, s in enumerate(starts)
        )
    )


def _write_archive(directory: Path) -> None:
    """Every second of the span, every egg reporting: a cleaned archive in production's schema."""
    directory.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(2002)
    with pq.ParquetWriter(directory / "2002.parquet", PARQUET_SCHEMA) as writer:
        day = STRUCT_FIRST
        while day <= STRUCT_LAST:
            seconds = pd.date_range(pd.Timestamp(day, tz="UTC"), periods=86_400, freq="s")
            n = seconds.size * len(STRUCT_EGGS)
            trials = rng.binomial(200, 0.5, size=n).astype(np.float32)
            writer.write_table(
                pa.table(
                    {
                        "timestamp": pa.array(np.repeat(seconds, len(STRUCT_EGGS))),
                        "egg_id": np.tile(np.asarray(STRUCT_EGGS, dtype=np.int32), seconds.size),
                        "trial_sum": trials,
                        "out_of_bound": np.zeros(n, dtype=bool),
                        "rotten": np.zeros(n, dtype=bool),
                    },
                    schema=PARQUET_SCHEMA,
                )
            )
            day += timedelta(days=1)


@pytest.fixture(scope="module")
def cleaned_archive(tmp_path_factory: pytest.TempPathFactory) -> Path:
    directory = tmp_path_factory.mktemp("cleaned")
    _write_archive(directory)
    return directory


@dataclass(frozen=True)
class Called:
    module: str
    name: str


def _profiled(fn: Any) -> set[Called]:
    seen: set[tuple[str, str]] = set()

    def hook(frame: FrameType, event: str, _arg: object) -> None:
        if event == "call":
            seen.add((frame.f_code.co_filename, frame.f_code.co_name))

    sys.setprofile(hook)
    try:
        fn()
    finally:
        sys.setprofile(None)
    # Both sides resolved: _ROOT is, and a code object's filename is the import path as found.
    # Vanda's home is a symlink (/home/svu -> /nfs/home/svu), so an unresolved filename matched
    # nothing there, and the positive control below failed with an empty profile.
    src = str(_ROOT / "src") + "/"
    resolved = {(os.path.realpath(f), n) for f, n in seen}
    return {
        Called(f[len(src) :].removesuffix(".py").replace("/", "."), n)
        for f, n in resolved
        if f.startswith(src)
    }


#: The trial readers: the daily file's full parser, its trial-row parser, the window builder and
#: the feature builders (the era check's own since 2026-12-06, and their shared loop). None may run
#: while the freeze is built.
TRIAL_READERS = {
    Called("gcpsig.acquisition.parse", "load_raw_day"),
    Called("gcpsig.acquisition.parse", "_parse_trial_row"),
    Called("gcpsig.paths.window", "build_window"),
    Called("gcpsig.supervised.phase3.features", "contrast_features"),
    Called("gcpsig.supervised.phase3.features", "contrast_feature_matrices"),
    Called("gcpsig.supervised.phase3.features", "_contrast"),
    Called("gcpsig.controls.era_freeze", "epoch_replicate"),
}
#: What the freeze is built from: the header reader and the valid-cell index's builder.
FREEZE_READERS = {
    Called("gcpsig.acquisition.header_roster", "read_header_roster"),
    Called("gcpsig.eventset.index", "build_archive_index"),
}


def test_building_the_freeze_reads_headers_and_the_index_never_a_trial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cleaned_archive: Path
) -> None:
    raw, out, registry = tmp_path / "raw", tmp_path / "out", tmp_path / "registry.html"
    write_fetch(raw, STRUCT_FIRST, STRUCT_LAST, STRUCT_SPLIT)
    registry.write_bytes(b"<html>a registry stand-in</html>")
    monkeypatch.setattr(drv, "start_state", lambda _driver: HEAD)
    monkeypatch.setattr(drv, "unmoved", lambda _commit, _driver: None)
    monkeypatch.setattr(drv, "load_event_registry", lambda _path: _structural_registry())
    plan = [
        "plan",
        "--synthetic-stand-in",
        "--raw",
        str(raw),
        "--processed",
        str(cleaned_archive),
        "--registry",
        str(registry),
        "--out",
        str(out),
        "--epochs",
        "2",
        "--first",
        STRUCT_FIRST.isoformat(),
        "--last",
        STRUCT_LAST.isoformat(),
        "--replicates",
        "2",
        "--permutations",
        "99",
        "--exploratory-reason",
        REASON,
    ]
    assert code(plan) == 0

    def build() -> None:
        assert code(["cut", "--out", str(out)]) == 0
        for _ in range(3):  # each merge the rule asks about, placed in turn
            assert code(["place", "--out", str(out)]) == 0
            if code(["merge", "--out", str(out)]) == 0:
                return
        raise AssertionError("the merge plan was not decided in three rounds")

    called = _profiled(build)
    assert FREEZE_READERS <= called  # the positive control: the profile sees the readers
    assert called & TRIAL_READERS == set()
    freeze = ef.read_freeze((out / drv.FREEZE_FILE).read_bytes())
    assert freeze.calendar.starts[1] == STRUCT_SPLIT
    assert freeze.doc["inputs"]["parquet_sha256"] == {
        "2002.parquet": hashlib.sha256((cleaned_archive / "2002.parquet").read_bytes()).hexdigest()
    }

    def score() -> None:
        assert code(["run", "--out", str(out)]) == 0

    # The mirror: the run step does read trials, through the readers the freeze never called.
    scored = _profiled(score)
    assert Called("gcpsig.paths.window", "build_window") in scored
    # Through the era check's own feature builder: depth 5 alone, no echo (ledger row 25).
    assert Called("gcpsig.supervised.phase3.features", "contrast_feature_matrices") in scored
    assert Called("gcpsig.paths.features", "whole_window_echo") not in scored


# ------------------------------------------------------------------------------------- the job file

_JOB = _ROOT / "scripts" / "hpc" / "lockin" / "study1_era_check.pbs"


@dataclass
class PinnedJob:
    """The job at a stand-in R: a repository holding ``src/``, the driver and K's file,
    ``PRECOMMIT_SHA`` set to its commit, and an interpreter recording each driver call (exiting
    ``MERGE_EXIT`` for a merge)."""

    job: Path
    calls: Path
    repo: Path
    tmp: Path

    def run(self, **env: str) -> tuple[int, list[list[str]]]:
        import subprocess

        base = {
            "PATH": SYSTEM_PATH,
            "HOME": str(self.tmp),
            "GIT_CONFIG_NOSYSTEM": "1",
            "REPO": str(self.repo),
            "OUTDIR": str(self.tmp / "out"),
        }
        done = subprocess.run(
            ["bash", str(self.job)],
            env={**base, **env},
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        text = self.calls.read_text() if self.calls.exists() else ""
        return done.returncode, [
            c.strip("\n").split("\n") for c in text.split("---\n") if c.strip()
        ]


def _pinned(tmp: Path, *, pin: bool = True) -> PinnedJob:
    import subprocess

    repo = tmp / "repo"
    (repo / "src" / "gcpsig").mkdir(parents=True)
    (repo / "src" / "gcpsig" / "__init__.py").write_text("")
    (repo / "scripts").mkdir()
    (repo / "scripts" / "study1_era_check.py").write_text("# stand-in\n")
    (repo / "configs").mkdir()
    (repo / "configs" / "registered.yaml").write_text("# K's file, a stand-in\n")
    (repo / ".gitignore").write_text(".venv/\n")
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    env = {"PATH": SYSTEM_PATH, "HOME": str(tmp), "GIT_CONFIG_NOSYSTEM": "1"}
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "R"]):
        subprocess.run([*git, *args], env=env, check=True, capture_output=True, timeout=60)
    sha = subprocess.run(
        [*git, "rev-parse", "HEAD"], env=env, check=True, capture_output=True, text=True
    ).stdout.strip()
    text = _JOB.read_text(encoding="utf-8")
    assert text.count('PRECOMMIT_SHA="set-at-R"') == 1
    job = tmp / "job.pbs"
    job.write_text(
        text.replace('PRECOMMIT_SHA="set-at-R"', f'PRECOMMIT_SHA="{sha}"') if pin else text
    )
    calls = tmp / "calls"
    venv = repo / ".venv" / "bin"
    venv.mkdir(parents=True)
    (venv / "python").write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "-c" ]; then exit 0; fi\n'
        f"printf '%s\\n' \"$@\" >> {calls}\n"
        f"echo --- >> {calls}\n"
        'if [ "$2" = "merge" ]; then exit "${MERGE_EXIT:-0}"; fi\n'
    )
    (venv / "python").chmod(0o755)
    return PinnedJob(job=job, calls=calls, repo=repo, tmp=tmp)


PLAN_ENV = {"STEP": "plan", "REGISTRY": "/snapshot.html", "RAW": "/raw", "PROCESSED": "/clean"}


class TestTheJob:
    def test_unpinned_it_runs_nothing(self, tmp_path: Path) -> None:
        job = _pinned(tmp_path, pin=False)
        code_, calls = job.run(**PLAN_ENV)
        assert code_ == ORDER_REFUSED and calls == []

    def test_pinned_the_plan_is_a_real_one_on_k_s_file(self, tmp_path: Path) -> None:
        code_, calls = _pinned(tmp_path).run(**PLAN_ENV)
        assert code_ == 0 and len(calls) == 1
        call = calls[0]
        assert call[:3] == ["scripts/study1_era_check.py", "plan", "--real"]
        assert call[call.index("--registered") + 1] == "configs/registered.yaml"
        assert call[call.index("--raw") + 1] == "/raw"

    @pytest.mark.parametrize("change", ["registered", "src", "driver"])
    def test_a_clone_that_is_not_r_and_k_runs_nothing(self, tmp_path: Path, change: str) -> None:
        job = _pinned(tmp_path)
        target = {
            "registered": job.repo / "configs" / "registered.yaml",
            "src": job.repo / "src" / "gcpsig" / "extra.py",
            "driver": job.repo / "scripts" / "study1_era_check.py",
        }[change]
        target.write_text("# changed\n")
        code_, calls = job.run(**PLAN_ENV)
        assert code_ == ORDER_REFUSED and calls == []

    @pytest.mark.parametrize("step", ["place", "run"])
    def test_an_array_step_passes_its_task_and_pilot(self, tmp_path: Path, step: str) -> None:
        job = _pinned(tmp_path)
        code_, calls = job.run(STEP=step, TASKS="4")
        assert code_ != 0 and calls == []  # neither an array index nor a TASK
        given = {"STEP": step, "TASK": "1", "TASKS": "4", "WORKERS": "2", "PILOT": "2"}
        if step == "run":  # it waits for the Phase-1 hold, so it names the verdict
            code_, calls = job.run(**given)
            assert code_ != 0 and calls == []
            given["PHASE1_VERDICT"] = "/p1/phase1_reproduction.json"
        code_, calls = job.run(**given)
        assert code_ == 0
        call = calls[0]
        assert ("--phase1-verdict" in call) is (step == "run")
        if step == "run":
            assert call[call.index("--phase1-verdict") + 1] == "/p1/phase1_reproduction.json"
        assert call[1] == step and call[call.index("--task") + 1] == "1"
        assert call[call.index("--tasks") + 1] == "4" and call[call.index("--pilot") + 1] == "2"

    def test_merge_s_placements_owed_exit_passes_through(self, tmp_path: Path) -> None:
        code_, calls = _pinned(tmp_path).run(STEP="merge", MERGE_EXIT=str(PENDING))
        assert code_ == PENDING and calls[0][1] == "merge"
