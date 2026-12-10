"""The lock-in period runs read the archive's period geometry, through each driver's entry point.

Amendment 2026-12-08 (twenty-ninth entry): §9.2's period floors, §6.8.6's period arm and §6.8.7's
period reading are drawn "on the main-set events the archive's period rule reads, which are the 467
windows above, through the rule's tiles and shadows as §5.3 builds them", in place of Phase 4's
calendar. The archive's period rule is :func:`gcpsig.supervised.phase3.period.
prepare_period_blocks` on the event plan's main-set windows at T = 900 s, as
:func:`gcpsig.supervised.phase3.period.headline_period_blocks` calls it, and the synthetic sets read
it with every day held (:func:`gcpsig.controls.runners.period_floors.registry_geometry`).

Each driver's plan step is run on a registry file written here
(:func:`gcpsig.acquisition.registry.registry_to_json`) and read by the real loader
(:func:`gcpsig.controls.runners.period_floors.load_pinned_registry`), its pin moved to the file's
sha256; then the driver's own read of its plan (``_events``, ``_layouts``) is compared with:

- **the archive's path** on the same registry and the same held days:
  :func:`~gcpsig.supervised.phase3.period.prepare_period_blocks` on the event plan's ids, an
  in-memory index holding every second of every main-set day, and synthetic windows standing in
  for trial values, so §4.2's bar and the sub-path keep every position the read-once pass keeps;
- **the decided text, by hand**: event 3, which GCP's Include column rejects, is read (§4.3's
  main set reads every event, whatever the Include column says); event 6 registers event 4's
  window identically and is read nowhere, not even as left (amendment 2026-12-08, sixteenth
  entry); event 2's tiles are all event 1's, so it leaves as ``"tiles_read_once"`` (amendment
  2026-12-09, seventh entry); event 7, #223's shape, has fewer than five admissible weeks
  (amendment 2026-11-25, item 2).

The calendar's geometry gives a different answer on this registry: it drops event 3 and lists
event 6 as left. Pointing a driver back at the calendar fails these tests, which is how they were
checked (``docs/testing_instructions.md`` §2.5).

On the pinned snapshot (skipped where it is absent, as in CI), each driver's plan states the
documented count (:class:`TestThePinnedSnapshot`): 414 of the 467 events, #223 and 52 others left,
#66 and #81 among them, 17,958 tile positions kept of the 466 blocks' 23,317.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest

from gcpsig.acquisition.registry import EventRecord, EventRegistry, registry_to_json
from gcpsig.config import MAIN_SET
from gcpsig.controls.runners import genuineness_validation_period as gv
from gcpsig.controls.runners import period_floors as pf
from gcpsig.controls.runners import period_reading as reading
from gcpsig.controls.runners.event_set_calibration import DEFAULT_M_EVENTS
from gcpsig.eventset.index import DAY_SECONDS, ArchiveIndex, DayCells
from gcpsig.eventset.plan import LOCKED_DURATIONS, plan_event_windows
from gcpsig.paths.window import Window
from gcpsig.supervised.phase3 import period as p3_period
from gcpsig.supervised.phase3.period import PeriodBlocks
from gcpsig.supervised.phase3.run import HEADLINE_T

_ROOT = Path(__file__).resolve().parents[3]
_SCRIPTS = _ROOT / "scripts"
_SNAPSHOT = _ROOT / "data" / "registry" / "pred_formal_2026-09-26.html"
COMMIT = "a" * 40
EGGS = (1, 2, 3, 4)
DRIVERS = (
    "study1_period_floors",
    "study1_genuineness_validation_period",
    "study1_period_reading",
)


def _load(name: str) -> ModuleType:
    sys.modules.pop(name, None)
    spec = importlib.util.spec_from_file_location(name, _SCRIPTS / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _event(i: int, windows: list[tuple[str, int]], *, rejected: bool = False) -> EventRecord:
    """Event ``i`` registering ``(start, seconds)`` windows, end inclusive as the registry's are."""
    spans = []
    for start, seconds in windows:
        t = datetime.fromisoformat(start).replace(tzinfo=UTC)
        spans.append((t, t + timedelta(seconds=seconds - 1)))
    return EventRecord(
        id=i,
        asterisk=False,
        description=f"e{i}",
        windows=tuple(spans),
        resolution="1-sec",
        recipe="Stouffer Z Meanshift",
        statistic="Chisquare 600 df weight",
        include_status="rejected" if rejected else "accepted",
        include_note=None,
        include_hedged=False,
        is_excluded=rejected,
    )


#: #223's shape: two sessions an hour long on seven consecutive Saturdays.
_SATURDAYS = [
    (f"2010-06-{d:02d}T{h:02d}:00:00", 3_600) for d in (5, 12, 19, 26) for h in (10, 15)
] + [(f"2010-07-{d:02d}T{h:02d}:00:00", 3_600) for d in (3, 10, 17) for h in (10, 15)]

#: Ids clear of ``configs/event_window_overrides.json``'s, so the loader's overrides touch none.
REGISTRY = EventRegistry(
    events=(
        _event(1, [("2010-03-01T10:00:00", 3_600)]),
        _event(2, [("2010-03-01T10:00:00", 1_800)]),
        _event(3, [("2010-04-07T12:00:00", 900)], rejected=True),
        _event(4, [("2010-05-04T09:00:00", 1_800)]),
        _event(6, [("2010-05-04T09:00:00", 1_800)]),
        _event(7, _SATURDAYS),
        _event(9, [("2010-08-02T12:00:00", 3_600)]),
    )
)
#: The events the period rule reads and those it leaves, from the decided text (module docstring).
READ = [1, 3, 4, 9]
LEFT = {"2": pf.TILES_READ_ONCE, "7": pf.FEWER_THAN_FIVE_WEEKS}
#: Every event the central rule reads: the event plan's, event 6 read once as event 4.
PLANNED = [1, 2, 3, 4, 7, 9]


def _index() -> ArchiveIndex:
    """Four eggs, every second of every main-set day valid: every day held."""
    first, last = MAIN_SET
    packed = np.packbits(np.ones((len(EGGS), DAY_SECONDS), dtype=bool), axis=1)
    days = {
        first + timedelta(days=k): DayCells(
            day=first + timedelta(days=k), egg_ids=EGGS, packed=packed
        )
        for k in range((last - first).days + 1)
    }
    return ArchiveIndex(first_day=first, last_day=last, days=days)


def _synthetic_window(start: datetime, seconds: int) -> Window:
    """A window drawn from a seed keyed on its start, every cell valid."""
    rng = np.random.default_rng([2026_12_11, int(start.timestamp())])
    sums = rng.binomial(200, 0.5, size=(seconds, len(EGGS))).astype(np.float32)
    return Window(start, seconds, EGGS, sums, np.ones((seconds, len(EGGS)), dtype=bool))


@pytest.fixture(scope="module")
def archive() -> PeriodBlocks:
    """The archive's blocks on :data:`REGISTRY`, every day held (the module docstring's oracle)."""
    first, last = MAIN_SET
    ids = [
        w.event_id
        for w in plan_event_windows(REGISTRY, durations=LOCKED_DURATIONS).of("main", HEADLINE_T)
    ]
    assert ids == PLANNED  # the plan itself, read once by hand
    return p3_period.prepare_period_blocks(
        "/no/archive",
        REGISTRY,
        ids,
        index=_index(),
        first_day=first,
        last_day=last,
        tau=3,
        window_of=_synthetic_window,
    )


def _kept_starts(blocks: PeriodBlocks) -> dict[int, list[datetime]]:
    return {
        e: [t for t, k in zip(blocks.tile_starts[i], blocks.kept[i], strict=True) if k]
        for i, e in enumerate(blocks.event_ids)
    }


class Pinned:
    """A registry file the real loader reads as the pinned snapshot, and the drivers on it."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.path = tmp_path / "registry.json"
        self.path.write_text(json.dumps(registry_to_json(REGISTRY)), encoding="utf-8")
        self.sha = hashlib.sha256(self.path.read_bytes()).hexdigest()
        monkeypatch.setattr(pf, "REGISTRY_SNAPSHOT_SHA256", self.sha)
        self.tmp = tmp_path
        self.drivers: dict[str, ModuleType] = {}
        for name in DRIVERS:
            module = _load(name)
            monkeypatch.setattr(module, "start_state", lambda _driver: COMMIT)
            monkeypatch.setattr(module, "unmoved", lambda _commit, _driver: None)
            self.drivers[name] = module

    def plan(self, name: str) -> dict[str, Any]:
        """Run ``name``'s provisional plan step on the file and return the plan written."""
        out = self.tmp / name
        argv = ["plan", "--provisional", "--registry", str(self.path), "--out", str(out)]
        assert self.drivers[name].main(argv) == 0
        doc: dict[str, Any] = json.loads((out / "plan.json").read_text(encoding="utf-8"))
        return doc


@pytest.fixture
def pinned(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Pinned]:
    yield Pinned(tmp_path, monkeypatch)
    for name in DRIVERS:
        sys.modules.pop(name, None)


class TestTheArchivesPathOnAPlantedRegistry:
    def test_the_archives_path_reads_what_the_text_decides(self, archive: PeriodBlocks) -> None:
        """The oracle's own check: the archive's blocks are the decided events, by hand."""
        assert list(archive.event_ids) == READ
        assert {str(k): v for k, v in archive.left.items()} == LEFT

    def test_the_floors_read_the_archives_tiles(
        self, pinned: Pinned, archive: PeriodBlocks
    ) -> None:
        plan = pinned.plan("study1_period_floors")
        assert (plan["m_events"], plan["left"], plan["registry_sha256"]) == (4, LEFT, pinned.sha)
        events = pinned.drivers["study1_period_floors"]._events(plan)
        assert {e.event_id: list(e.starts) for e in events} == _kept_starts(archive)
        # S_e, every registered second (``pf.injection_profile``), counted by hand.
        assert [e.registered_seconds for e in events] == [3_600, 900, 1_800, 3_600]

    def test_the_arm_reads_the_floors_events_and_their_years(
        self, pinned: Pinned, archive: PeriodBlocks
    ) -> None:
        plan = pinned.plan("study1_genuineness_validation_period")
        echo = plan["echo"]
        assert (echo["m_events"], echo["left"], echo["registry_sha256"]) == (4, LEFT, pinned.sha)
        assert echo["calendar_sha256"] is None
        driver = pinned.drivers["study1_genuineness_validation_period"]
        events, years = driver._events(plan)
        assert {e.event_id: list(e.starts) for e in events} == _kept_starts(archive)
        assert years == (2010, 2010, 2010, 2010)

    def test_the_reading_reads_every_planned_event_and_the_archives_positions(
        self, pinned: Pinned, archive: PeriodBlocks
    ) -> None:
        plan = pinned.plan("study1_period_reading")
        echo = plan["echo"]
        assert (echo["m_events"], echo["period_events"], echo["left"]) == (6, 4, LEFT)
        assert (echo["registry_sha256"], echo["calendar_sha256"]) == (pinned.sha, None)
        layouts = pinned.drivers["study1_period_reading"]._layouts(plan)
        assert [lay.event_id for lay in layouts] == PLANNED
        starts = {
            lay.event_id: [t for t, k in zip(lay.tiles.starts, lay.kept, strict=True) if k]
            for lay in layouts
            if lay.tiles is not None and lay.kept is not None
        }
        assert starts == _kept_starts(archive)
        whole = {e: list(archive.tile_starts[i]) for i, e in enumerate(archive.event_ids)}
        assert {
            lay.event_id: list(lay.tiles.starts) for lay in layouts if lay.tiles is not None
        } == whole

    @pytest.mark.parametrize("name", DRIVERS)
    def test_a_registry_other_than_the_pinned_one_is_refused(
        self, pinned: Pinned, monkeypatch: pytest.MonkeyPatch, name: str
    ) -> None:
        """The loader's pin, through the plan step: the file read is the snapshot's or nothing."""
        monkeypatch.setattr(pf, "REGISTRY_SNAPSHOT_SHA256", "0" * 64)
        out = pinned.tmp / name
        argv = ["plan", "--provisional", "--registry", str(pinned.path), "--out", str(out)]
        assert pinned.drivers[name].main(argv) == 1
        assert not (out / "plan.json").exists()


# ----------------------------------------------------------------------------- the pinned snapshot

needs_snapshot = pytest.mark.skipif(
    not _SNAPSHOT.exists(), reason="GCP's registry page is not in the repository"
)


@pytest.fixture(scope="module")
def snapshot_plans(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Each driver's provisional plan on the pinned snapshot, and the driver's read of it."""
    if not _SNAPSHOT.exists():
        pytest.skip("GCP's registry page is not in the repository")
    out = tmp_path_factory.mktemp("snapshot")
    plans: dict[str, Any] = {}
    with pytest.MonkeyPatch.context() as mp:
        for name in DRIVERS:
            module = _load(name)
            mp.setattr(module, "start_state", lambda _driver: COMMIT)
            mp.setattr(module, "unmoved", lambda _commit, _driver: None)
            argv = ["plan", "--provisional", "--registry", str(_SNAPSHOT), "--out", str(out / name)]
            assert module.main(argv) == 0
            doc = json.loads((out / name / "plan.json").read_text(encoding="utf-8"))
            read = module._layouts(doc) if name == "study1_period_reading" else module._events(doc)
            plans[name] = (doc, read)
            sys.modules.pop(name, None)
    return plans


@needs_snapshot
@pytest.mark.slow
class TestThePinnedSnapshot:
    """The documented count, read off each driver's own plan. ``docs/amendments.md`` 2026-12-08,
    twenty-ninth entry: "On the pinned registry, every day taken as held, the rule admits 466 of
    the 467, #223 alone lacking five admissible shadow weeks"; 2026-12-09, seventh entry: "it takes
    out 5,359 of the main set's 23,317 positions [...] 52 main-set blocks [...] are left with none
    and leave the rule", and "this rule's 17,958" positions kept; ``docs/phase3_diagnostics.md``
    2026-12-09, second and third entries (the third: "main: taken out (kept) | 5,359 (17,958)",
    and "414 events and 17,958 tiles" on the calendar, the drafted count's 52 less #66 and #81).
    """

    def test_the_geometry_counts(self) -> None:
        registry, _sha = pf.load_pinned_registry(_SNAPSHOT)
        geometry = pf.registry_geometry(registry)
        assert len(geometry.event_ids) == 467 == DEFAULT_M_EVENTS
        assert len(geometry.once.kept) == 466 and len(geometry.blocks) == 414
        assert sum(k.size for k in geometry.once.kept) == 23_317
        assert len(geometry.once.taken_out) == 5_359
        assert sum(int(k.sum()) for k in geometry.once.kept) == 17_958
        assert 116 not in geometry.event_ids  # #115's window, read once
        assert {66, 81} <= set(geometry.event_ids)  # the Include column rejects both

    def test_the_floors_plan(self, snapshot_plans: dict[str, Any]) -> None:
        plan, events = snapshot_plans["study1_period_floors"]
        assert plan["m_events"] == len(events) == 414
        assert sum(len(e.starts) for e in events) == 17_958
        _assert_left(plan["left"])

    def test_the_arms_plan(self, snapshot_plans: dict[str, Any]) -> None:
        plan, (events, years) = snapshot_plans["study1_genuineness_validation_period"]
        assert plan["echo"]["m_events"] == len(events) == len(years) == 414
        assert sum(len(e.starts) for e in events) == 17_958
        assert sorted(set(years)) == list(range(2000, 2016))
        _assert_left(plan["echo"]["left"])
        # The year the cap keeps from triggering, as genuineness_validation_period's docstring
        # states it: 2011, 43 of the 414.
        assert gv.cap_excluded(list(years), 30) == [
            {
                "family": "calendar_year",
                "name": "year-2011",
                "events": 43,
                "of": 414,
                "share": 43 / 414,
            }
        ]

    def test_the_readings_plan(self, snapshot_plans: dict[str, Any]) -> None:
        plan, layouts = snapshot_plans["study1_period_reading"]
        echo = plan["echo"]
        assert echo["m_events"] == len(layouts) == DEFAULT_M_EVENTS == 467
        assert echo["period_events"] == 414
        read = [lay for lay in layouts if lay.tiles is not None and lay.kept is not None]
        assert sum(int(lay.kept.sum()) for lay in read) == 17_958
        # A replicate draws each read event's whole schedule (period_reading's module docstring).
        assert sum(len(lay.tiles.starts) for lay in read if lay.tiles is not None) == 20_633
        _assert_left(echo["left"])
        assert isinstance(layouts[0], reading.EventLayout)

    def test_the_three_read_one_event_set(self, snapshot_plans: dict[str, Any]) -> None:
        floors = [e.event_id for e in snapshot_plans["study1_period_floors"][1]]
        arm = [e.event_id for e in snapshot_plans["study1_genuineness_validation_period"][1][0]]
        layouts = snapshot_plans["study1_period_reading"][1]
        assert floors == arm == [lay.event_id for lay in layouts if lay.tiles is not None]


def _assert_left(read: dict[str, str]) -> None:
    left = dict(read)
    assert len(left) == 53 and left.pop("223") == pf.FEWER_THAN_FIVE_WEEKS
    assert set(left.values()) == {pf.TILES_READ_ONCE} and {"66", "81"} <= set(left)
