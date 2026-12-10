"""Phase 4's registered calendar is the one the pinned registry snapshot builds today.

§6.6 registers a calendar, and "a registry that differs at run time needs an amendment and a
re-run of §6.8.5 (a)". Twice the way the snapshot is read changed and the registration did not
follow: the window repairs of 2026-10-08 (re-registered 2026-10-10), and the dates of 2026-11-13
(re-registered 2026-11-15, with the fold of 2015 into the main set). Both times every test passed,
because the pins were checked against themselves and against typed copies, never against the
calendar the builder writes. This builds it and compares.

Oracle: the registration in ``docs/amendments.md`` 2026-11-15, typed here by hand. The snapshot is
GCP's page and is not in the repository, so the test runs where the snapshot is and is skipped in
CI, as ``tests/eventset/test_plan.py``'s count test is.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

from gcpsig.controls import phase4_control_run as run
from gcpsig.controls.runners import phase4_enrichment_control as control

_ROOT = Path(__file__).resolve().parents[2]
_SNAPSHOT = _ROOT / "data" / "registry" / "pred_formal_2026-09-26.html"
_SCRIPT = _ROOT / "scripts" / "study1_phase4_control_sizing.py"

#: The registration, typed from amendment 2026-11-15.
_EVENTS_DIGEST = "7710f01b8b9d95c5a416c96f7ac73944084be1a19ebae3b921565f1016701feb"
_FILE_SHA256 = "6fac79fc6905ddc86fc46cc46b1da501b11071826edb7ab3ca9c11bba78fcbb7"
_REJECTED_DIGEST = "ffef930b90fae78d6396c0139b2d37679e8a96ba92aa20d8b0096ebc47ad4680"

pytestmark = pytest.mark.skipif(
    not _SNAPSHOT.exists(), reason="GCP's registry page is not in the repository"
)


def _sizing() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_phase4_control_sizing", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_phase4_control_sizing"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def calendar(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The calendar file the builder writes from the pinned snapshot, at this code."""
    out = tmp_path_factory.mktemp("calendar")
    assert _sizing().cmd_calendar(argparse.Namespace(html=str(_SNAPSHOT), out=str(out))) == 0
    return out / "calendar.json"


def test_the_pins_are_the_registration() -> None:
    assert control.PHASE4_CALENDAR_SHA256 == _EVENTS_DIGEST
    assert control.PHASE4_REJECTED_SHA256 == _REJECTED_DIGEST
    assert run.MAIN_SET_CALENDAR_SHA256 == _FILE_SHA256


def test_the_snapshot_builds_the_registered_file(calendar: Path) -> None:
    assert hashlib.sha256(calendar.read_bytes()).hexdigest() == _FILE_SHA256


def test_the_file_holds_the_registered_events_on_the_main_set(calendar: Path) -> None:
    """465 accepted events on 5,844 days from 2000-01-01, 429 of them in the headline, and the
    three the Include column rejects."""
    doc = json.loads(calendar.read_text())
    assert (doc["main_start"], doc["main_days"]) == ("2000-01-01T00:00:00+00:00", 5_844)
    assert (doc["n_events"], doc["n_rejected"]) == (465, 3)
    events, rejected = _sizing().load_calendar(calendar)
    assert control.events_digest(events) == _EVENTS_DIGEST
    assert control.events_digest(rejected) == _REJECTED_DIGEST
    assert sorted({w.event_id for w in rejected}) == [66, 81, 116]
    assert len({w.event_id for w in control._headline(events)}) == 429


def test_the_loader_admits_it(calendar: Path) -> None:
    """Through the control's own loader, which refuses any file but the pinned one."""
    events = run.load_main_set_calendar(calendar)
    assert len({w.event_id for w in events}) == 465


def test_2015_and_the_dates_of_2026_11_13_are_in_it(calendar: Path) -> None:
    """The fold's events, the two New Year registrations it freed, and the three events the
    2026-11-13 date corrections moved, each where that amendment put it."""
    by_event: dict[int, list[tuple[str, str]]] = {}
    for event_id, start, end in json.loads(calendar.read_text())["events"]:
        by_event.setdefault(event_id, []).append((start, end))
    in_2015 = [e for e, windows in by_event.items() if windows[0][0].startswith("2015-")]
    assert len(in_2015) == 17
    assert {494, 495} <= set(by_event)
    assert by_event[350] == [("2010-11-03T12:00:00+00:00", "2010-11-03T20:00:00+00:00")]
    assert by_event[392] == [("2011-09-22T00:00:00+00:00", "2011-09-22T06:00:00+00:00")]
    assert by_event[488] == [("2014-10-22T14:00:00+00:00", "2014-10-22T20:00:00+00:00")]


def test_arm_iii_reads_116_once_through_115(calendar: Path) -> None:
    """§6.6's arm (iii), the Include column ignored, restores #116, which registers the whole UTC
    day of 2002-09-11 that #115 registers. §4.2's read-once rule (the owner's decision of
    2026-12-09, item 2 (a); amendment 2026-12-08, sixteenth entry) reads it once, by #115; nothing
    else on the calendar is read once. Oracle: amendment 2026-12-08 (sixteenth entry)'s count on the
    pinned registry's metadata, and the accepted events, which hold no identical pair: the headline,
    which reads the Include column, reads no duplicate."""
    from gcpsig.anomaly.enrichment import ReadOnceEvent, read_identical_windows_once

    events, rejected = _sizing().load_calendar(calendar)
    kept, read_once = read_identical_windows_once([*events, *rejected])
    assert read_once == (ReadOnceEvent(event_id=116, read_by=115),)
    assert {w.event_id for w in kept} == {w.event_id for w in [*events, *rejected]} - {116}
    assert read_identical_windows_once(events)[1] == ()
