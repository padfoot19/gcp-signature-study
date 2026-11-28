r"""Phase 5's inputs read from a cleaned archive: the central reading's windows, the period reading's tiles.

§6.7 reads two windows rules (amendment 2026-11-25). The central reading contrasts each event's
§5.3 window with its matched baselines, which for Phase 5 prefer an exact active-egg-set match
(:func:`gcpsig.eventset.matching.match_contrast` with ``prefer_exact_active_set``); the period
reading contrasts every tile of the registered periods with its five shadows, on the period rule's
kept positions (:func:`gcpsig.supervised.phase3.period.prepare_period_blocks`). This module builds
both from the archive, for :func:`gcpsig.network.phase5.run_phase5` and
:func:`gcpsig.network.period.period_phase5_test`:

- :func:`central_windows` builds every event window and baseline, with the event each baseline
  was matched to, and the events whose baselines fell back to §4.5's ±2 count. Its
  :meth:`CentralWindows.shortfall_reason` is §6.7's flag, declared exactly when one did.
- :func:`period_triples` builds each block's ``(6, kept tiles, 3)`` M_b triples, each tile read
  against its own null (amendment 2026-11-27), the event's schedule first, its shadows in their
  weeks' order.

The windows are held whole for the central reading, as :func:`run_phase5` reads them; the tiles
are read one at a time and only their triples kept.

References
----------
- ``docs/pre_registration.md`` §4.5, §5.3, §6.7.
- ``docs/amendments.md`` 2026-11-25; 2026-11-27.
- ``docs/preregistration_design_notes.md`` 2026-06-14 (def-4).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import numpy.typing as npt

from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS
from gcpsig.eventset.matching import MatchedWindow
from gcpsig.eventset.plan import PlannedWindow
from gcpsig.network.period import tile_triple
from gcpsig.network.phase5 import NULL_DRAWS, NullTable
from gcpsig.paths.window import Window, build_window
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised.phase3.features import WindowSource
from gcpsig.supervised.phase3.period import PeriodBlocks


def _source(
    processed_dir: Path | str | None, excluded_eggs: frozenset[int], window_of: WindowSource | None
) -> WindowSource:
    if window_of is not None:
        return window_of
    if processed_dir is None:
        raise ValueError("Phase 5's inputs need a processed archive or a window source")
    directory = Path(processed_dir)
    return lambda start, seconds: build_window(
        directory, start, seconds, excluded_eggs=excluded_eggs
    )


@dataclass(frozen=True)
class CentralWindows:
    """The central reading's windows, each baseline with the event it was matched to."""

    events: tuple[Window, ...]
    baselines: tuple[Window, ...]
    #: For each baseline, the index in :attr:`events` of its event.
    baseline_events: tuple[int, ...]
    #: The registry ids of the events, in :attr:`events`' order.
    event_ids: tuple[int, ...]
    #: The events whose pool held no exact-set candidate, so their baselines fell back.
    fell_back: tuple[int, ...]

    def shortfall_reason(self) -> str | None:
        """§6.7's shortfall flag: which events fell back to §4.5's ±2 count, or ``None``."""
        if not self.fell_back:
            return None
        return (
            f"§6.7's exact active-egg-set preference fell back to §4.5's ±2 count for "
            f"{len(self.fell_back)} of {len(self.events)} events: {list(self.fell_back)}"
        )


def central_windows(
    processed_dir: Path | str | None,
    matched: Sequence[tuple[PlannedWindow, MatchedWindow]],
    *,
    excluded_eggs: frozenset[int] = UNSYNCHRONISED_EGGS,
    window_of: WindowSource | None = None,
) -> CentralWindows:
    """Build the central reading's event windows and baselines from the archive.

    ``matched`` is each admitted event window with its Phase 5 baselines, drawn with
    ``prefer_exact_active_set`` (an event with none is left out by the caller, as §4.5 leaves it).
    ``window_of`` is where the trials come from in place of ``processed_dir``, a calibration's
    synthetic archive (:data:`gcpsig.supervised.phase3.features.WindowSource`).

    Raises
    ------
    ValueError
        If a window was matched without Phase 5's preference, or an event has no baseline.
    """
    window = _source(processed_dir, excluded_eggs, window_of)
    events: list[Window] = []
    baselines: list[Window] = []
    owners: list[int] = []
    fell_back: list[int] = []
    for k, (planned, match) in enumerate(matched):
        if match.exact_active_set is None:
            raise ValueError(
                f"event {planned.event_id}'s baselines were drawn without Phase 5's exact-set "
                "preference (§6.7)"
            )
        if not match.baselines:
            raise ValueError(f"event {planned.event_id} has no baseline: §4.5 leaves it out")
        events.append(window(planned.t_start, planned.duration_seconds))
        for start in match.baselines:
            baselines.append(window(start, match.duration_seconds))
            owners.append(k)
        if not match.exact_active_set:
            fell_back.append(planned.event_id)
    return CentralWindows(
        events=tuple(events),
        baselines=tuple(baselines),
        baseline_events=tuple(owners),
        event_ids=tuple(p.event_id for p, _ in matched),
        fell_back=tuple(fell_back),
    )


def period_triples(
    processed_dir: Path | str | None,
    blocks: PeriodBlocks,
    *,
    null_draws: int | None = NULL_DRAWS,
    exploratory_reason: str | None = None,
    excluded_eggs: frozenset[int] = UNSYNCHRONISED_EGGS,
    null_table: NullTable | None = None,
    window_of: WindowSource | None = None,
) -> list[npt.NDArray[np.float64]]:
    """Return each block's ``(6, kept tiles, 3)`` tile triples, read from the archive.

    The tiles are the period rule's: each block's kept positions on the event's schedule and its
    five shadows (``blocks``, from :func:`gcpsig.supervised.phase3.period.prepare_period_blocks`),
    so the two readings of the period rule read the same seconds. ``null_draws`` and
    ``null_table`` are §6.7's (:func:`gcpsig.network.period.tile_triple`); ``window_of`` is where
    the trials come from in place of ``processed_dir``.

    Raises
    ------
    ProtocolViolationError
        If ``null_draws`` is ``None`` or below §6.7's without a reason.
    ValueError
        As :func:`gcpsig.network.statistics.correlation_matrix` raises on a tile with fewer than
        two active eggs.
    """
    window = _source(processed_dir, excluded_eggs, window_of)
    out: list[npt.NDArray[np.float64]] = []
    for starts, weeks, keep in zip(blocks.tile_starts, blocks.weeks, blocks.kept, strict=True):
        schedules = [starts, *(pr.moved(starts, k) for k in weeks)]
        out.append(
            np.stack(
                [
                    np.stack(
                        [
                            tile_triple(
                                window(t, pr.TILE_SECONDS),
                                null_draws=null_draws,
                                exploratory_reason=exploratory_reason,
                                null_table=null_table,
                            )
                            for t, kept in zip(schedule, keep, strict=True)
                            if kept
                        ]
                    )
                    for schedule in schedules
                ]
            )
        )
    return out
