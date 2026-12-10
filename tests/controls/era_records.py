"""An era freeze and an era-check verdict, written here for the tests of the era check's hold.

:func:`freeze_bytes` builds a freeze through :func:`gcpsig.controls.era_freeze.freeze_record` on a
hand-made calendar and merge plan, with stand-in hashes; :func:`write_era_verdict` writes the
verdict the driver's ``compose`` writes (:class:`gcpsig.controls.era_freeze.EraCheckRun` through
:func:`gcpsig.controls.runners._verdict.write_verdict`), its decision computed by
:func:`gcpsig.controls.runners.era_check.era_check_verdict` from p-values chosen here: an even grid
for an epoch that passes, and every p at 1/(B + 1) for one that fails.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np

from gcpsig.acquisition.registry import EventRecord, EventRegistry
from gcpsig.controls import era_freeze as ef
from gcpsig.controls.runners._verdict import write_verdict
from gcpsig.controls.runners.era_check import (
    ERA_CHECK_ID,
    ERA_CHECK_REPLICATE_FLOOR,
    TOO_FEW_BASELINES,
    TOO_FEW_EVENTS,
    MergedEpoch,
    MergeStep,
    era_check_verdict,
)
from gcpsig.eventset.epochs import ERA_EPOCH_COUNT, TIE_RULE, EpochCut, RosterEpochs, epoch_labels
from gcpsig.eventset.index import DAY_SECONDS, ArchiveIndex, DayCells
from gcpsig.mmd.permutation import B_PREREG

#: The cut's epochs' first days, one an epoch (:func:`cut_at` takes the first ``n``).
STARTS = (
    date(2000, 1, 1),
    date(2005, 1, 1),
    date(2010, 1, 1),
    date(2011, 1, 1),
    date(2012, 1, 1),
    date(2013, 1, 1),
    date(2014, 1, 1),
    date(2015, 1, 1),
    date(2015, 5, 1),
    date(2015, 9, 1),
)
LAST_DAY = date(2015, 12, 31)


def cut_at(n: int, starts: Sequence[date] = STARTS, last_day: date = LAST_DAY) -> dict[str, Any]:
    """A freeze's ``calendar``, ``plan`` and ``merges`` at E = ``n`` (at least 3).

    e00 is tested alone and every later epoch joins e01: e02's sets are short of two baselines, so
    it merges into e01, and each epoch after it holds no event and merges into the one before, in
    turn, as :func:`gcpsig.controls.runners.era_check.merge_with_reasons` makes them.
    """
    labels = epoch_labels(n)
    calendar = RosterEpochs(labels=labels, starts=tuple(starts[:n]), last_day=last_day)
    plan = (MergedEpoch(labels[:1], 5), MergedEpoch(labels[1:], 6))
    merges = tuple(
        MergeStep((labels[k],), TOO_FEW_BASELINES if k == 2 else TOO_FEW_EVENTS, labels[1:k])
        for k in range(2, n)
    )
    return {"calendar": calendar, "plan": plan, "merges": merges}


#: E, ten by rule (amendment 2026-12-08, seventh entry): the freeze every real reader admits.
EPOCH_COUNT = ERA_EPOCH_COUNT
_CUT = cut_at(EPOCH_COUNT)
CALENDAR: RosterEpochs = _CUT["calendar"]
PLAN: tuple[MergedEpoch, ...] = _CUT["plan"]
#: The merges that give :data:`PLAN`, in order.
MERGES: tuple[MergeStep, ...] = _CUT["merges"]
#: The merged epoch every epoch after e00 joins: ``e01+e02+...+e09``.
REST = PLAN[1].label
FROZEN_AT = "f" * 40


def freeze_doc(
    *,
    kind: str = ef.REAL,
    parquet: Mapping[str, str] | None = None,
    plan: Sequence[MergedEpoch] = PLAN,
    calendar: RosterEpochs = CALENDAR,
    merges: Sequence[MergeStep] = MERGES,
    without_a_place: Mapping[str, Sequence[int]] | None = None,
    not_drawn: Mapping[str, int] | None = None,
) -> dict[str, object]:
    """A freeze record of ``plan`` over ``calendar``, its inputs' hashes stood in."""
    cut = EpochCut(
        first_day=calendar.first_day,
        last_day=calendar.last_day,
        starts=calendar.starts,
        disagreement=17,
        optimum_unique=True,
        tie_rule=TIE_RULE,
        days_with_file=5_000,
    )
    doc: dict[str, object] = ef.freeze_record(
        kind=kind,
        git_commit=FROZEN_AT,
        lock_state=None,
        rosters={"rosters_sha256": "0" * 64, "inputs": {"fetch_manifest_sha256": "1" * 64}},
        cut=cut,
        calendar=calendar,
        event_counts={
            label: 5 if k == 0 else 3 if k in (1, 2) else 0
            for k, label in enumerate(calendar.labels)
        },
        plan=plan,
        merges=merges,
        without_a_place=dict(without_a_place or {}),
        not_drawn=dict(not_drawn or {}),
        smallest={m.label: 30 for m in plan},
        placements={
            m.label: {"replicates": 200, "git_commit": FROZEN_AT, "sha256": "2" * 64} for m in plan
        },
        inputs={
            "registered": None,
            "registry_sha256": "3" * 64,
            "clean_record": None,
            "parquet_sha256": dict(parquet or {}),
        },
    )
    return doc


def freeze_bytes(**kw: object) -> bytes:
    """The freeze's bytes as committed."""
    data: bytes = ef.freeze_bytes(freeze_doc(**kw))  # type: ignore[arg-type]
    return data


def passing_p(n: int) -> list[float]:
    """An even grid on (0, 1): uniform by K-S, and n/20 of them at or below 0.05."""
    return [(i + 0.5) / n for i in range(n)]


def era_p_values(
    plan: Sequence[MergedEpoch], *, failing: Sequence[str] = (), n: int = ERA_CHECK_REPLICATE_FLOOR
) -> dict[str, list[float]]:
    """Each plan epoch's p-values: :func:`passing_p`, or all at 1/(B + 1) for ``failing``."""
    return {
        m.label: [1.0 / (B_PREREG + 1)] * n if m.label in failing else passing_p(n) for m in plan
    }


def write_era_verdict(
    path: Path,
    freeze_data: bytes,
    *,
    git_commit: str,
    kind: str = ef.REAL,
    failing: Sequence[str] = (),
    c_phi: float = 0.5,
    p_values: Mapping[str, Sequence[float]] | None = None,
    exploratory_reason: str | None = None,
) -> Path:
    """Write the verdict the driver's ``compose`` writes, on the freeze ``freeze_data``."""
    freeze = ef.read_freeze(freeze_data)
    check = era_check_verdict(
        p_values if p_values is not None else era_p_values(freeze.plan, failing=failing),
        plan=freeze.plan,
        c_phi=c_phi,
        exploratory_reason=exploratory_reason,
    )
    result = ef.EraCheckRun(
        kind=kind,
        freeze_sha256=freeze.sha256,
        check=check,
        audit={},
        merged_epoch_count=len(freeze.plan),
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    write_verdict(
        result,
        path,
        control_id=ERA_CHECK_ID,
        git_commit=git_commit,
        timestamp=datetime(2026, 12, 6, tzinfo=UTC),
        manifest={},
    )
    return path


# --------------------------------------------------------------------- a small main set, by hand

#: The span of the small main set the placement and driver tests run on.
SMALL_FIRST, SMALL_LAST = date(2001, 1, 1), date(2001, 6, 30)


def _event(i: int, start: datetime, hours: int = 1) -> EventRecord:
    return EventRecord(
        id=i,
        asterisk=False,
        description=f"e{i}",
        windows=((start, start + timedelta(hours=hours, seconds=-1)),),
        resolution="1-sec",
        recipe="Stouffer Z Meanshift",
        statistic="Chisquare 600 df weight",
        include_status="accepted",
        include_note=None,
        include_hedged=False,
        is_excluded=False,
    )


#: Set F's joint shapes (amendment 2026-12-10, third entry): the four days the epoch holding them
#: spans.
JOINT_FIRST, JOINT_LAST = date(2001, 3, 10), date(2001, 3, 13)


def joint_registry(hours: int) -> EventRegistry:
    """Six events, two in each of three stretches, the middle two on :data:`JOINT_FIRST` and the
    day after it at 10:00 UTC: event 3 for one hour, event 4 for ``hours``; the rest one hour each.
    """
    starts = [
        (datetime(2001, 1, 20, 3, tzinfo=UTC), 1),
        (datetime(2001, 2, 7, 11, tzinfo=UTC), 1),
        (datetime(2001, 3, 10, 10, tzinfo=UTC), 1),
        (datetime(2001, 3, 11, 10, tzinfo=UTC), hours),
        (datetime(2001, 4, 22, 1, tzinfo=UTC), 1),
        (datetime(2001, 5, 9, 14, tzinfo=UTC), 1),
    ]
    return EventRegistry(events=tuple(_event(i + 1, s, h) for i, (s, h) in enumerate(starts)))


def gapped_index(
    day: date, hour: int, first: date = SMALL_FIRST, last: date = SMALL_LAST
) -> ArchiveIndex:
    """:func:`full_index`, with no valid cell on ``day`` from ``hour`` o'clock UTC for an hour."""
    full = full_index(first, last)
    cells = np.ones((5, DAY_SECONDS), dtype=bool)
    cells[:, hour * 3600 : (hour + 1) * 3600] = False
    days = dict(full.days)
    if day in days:
        days[day] = DayCells(day=day, egg_ids=(1, 2, 3, 4, 5), packed=np.packbits(cells, axis=1))
    return ArchiveIndex(first_day=first, last_day=last, days=days)


def small_registry() -> EventRegistry:
    """Eight one-hour main-set events, four a quarter, at varied times of day."""
    starts = [
        datetime(2001, 1, 20, 3, tzinfo=UTC),
        datetime(2001, 2, 7, 11, tzinfo=UTC),
        datetime(2001, 2, 25, 18, tzinfo=UTC),
        datetime(2001, 3, 14, 7, tzinfo=UTC),
        datetime(2001, 4, 22, 1, tzinfo=UTC),
        datetime(2001, 5, 9, 14, tzinfo=UTC),
        datetime(2001, 5, 30, 20, tzinfo=UTC),
        datetime(2001, 6, 12, 9, tzinfo=UTC),
    ]
    return EventRegistry(events=tuple(_event(i + 1, s) for i, s in enumerate(starts)))


def full_index(first: date = SMALL_FIRST, last: date = SMALL_LAST) -> ArchiveIndex:
    """Every cell valid for five eggs, every day of the span."""
    packed = np.packbits(np.ones((5, DAY_SECONDS), dtype=bool), axis=1)
    days = {
        first + timedelta(days=k): DayCells(
            day=first + timedelta(days=k), egg_ids=(1, 2, 3, 4, 5), packed=packed
        )
        for k in range((last - first).days + 1)
    }
    return ArchiveIndex(first_day=first, last_day=last, days=days)
