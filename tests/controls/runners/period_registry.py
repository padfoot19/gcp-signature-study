"""A planted registry for the period drivers' lock-in steps.

Since amendment 2026-12-08 (twenty-ninth entry) §9.2's period floors, §6.8.6's period arm and
§6.8.7's period reading read the main-set events the archive's period rule reads, from the pinned
registry snapshot (:func:`gcpsig.controls.runners.period_floors.load_pinned_registry`). A driver
test that plants its events stands a registry in for the snapshot here: the loader returns it with
the planted file's own sha256, so the driver's later steps, which hash the file the plan names,
read it as the plan's. The loader's pin is tested through each driver's entry point on its own
(``test_period_geometry.py``).
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Sequence
from datetime import timedelta
from pathlib import Path

import pytest

from gcpsig.acquisition.registry import EventRecord, EventRegistry
from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.controls.runners import period_floors as pf


def registry_of(calendar: Sequence[EventWindow], *, rejected: Sequence[int] = ()) -> EventRegistry:
    """Return the registry registering ``calendar``'s windows, an event's in their given order.

    A calendar window's end is exclusive and the registry's inclusive, so each end is one second
    earlier (:func:`gcpsig.anomaly.enrichment.from_event_registry` reads it back). An event in
    ``rejected`` is one GCP's Include column rejects, which the event plan reads all the same.
    """
    by_event: dict[int, list[EventWindow]] = {}
    for window in calendar:
        by_event.setdefault(window.event_id, []).append(window)
    one = timedelta(seconds=1)
    return EventRegistry(
        events=tuple(
            EventRecord(
                id=event_id,
                asterisk=False,
                description=f"e{event_id}",
                windows=tuple(
                    (w.start.to_pydatetime(), (w.end - one).to_pydatetime()) for w in windows
                ),
                resolution="1-sec",
                recipe="Stouffer Z Meanshift",
                statistic="Chisquare 600 df weight",
                include_status="rejected" if event_id in rejected else "accepted",
                include_note=None,
                include_hedged=False,
                is_excluded=event_id in rejected,
            )
            for event_id, windows in sorted(by_event.items())
        )
    )


def plant(monkeypatch: pytest.MonkeyPatch, registry: Callable[[], EventRegistry]) -> None:
    """Stand ``registry()`` in for the pinned snapshot, at the planted file's own sha256."""
    monkeypatch.setattr(
        pf,
        "load_pinned_registry",
        lambda path: (registry(), hashlib.sha256(Path(path).read_bytes()).hexdigest()),
    )
