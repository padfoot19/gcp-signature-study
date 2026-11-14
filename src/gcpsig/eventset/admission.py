r"""§4.2's null-trial bar and §5.1's complete sub-path, read on each planned window from the index.

Step 3 of the event-set layer (``docs/preregistration_design_notes.md`` 2026-11-14). The plan
(:mod:`gcpsig.eventset.plan`) places each event's T-windows from the registry. This reads each one
on the primary analysis's cells, from the archive index, and sorts it:

- **§4.2's bar, per window** (amendment 2026-11-14). A window with more than 30% of its (second,
  active egg) cells null leaves the formal analysis for §4.2's separate stratum, where it is still
  contrasted with its own baselines. This is :func:`gcpsig.paths.window.exceeds_null_bar`, counted
  the same way: integers against :data:`gcpsig.paths.window.NULL_FRACTION_BAR`, with exactly 30%
  admitted.
- **§5.1's complete sub-path, per τ_s.** A window with no complete τ_s-second sub-path has no
  feature at that scale, and leaves that scale's run, reported. That is lock-in reminder 29 at
  τ_s = 15. At τ_s\* = 3, §4.2's bar excludes such a window first, so the check reports nothing
  there that the bar has not.

The §8 arms read both on the primary analysis's cells (amendment 2026-11-14), so one admission
serves every arm.

References
----------
- ``docs/pre_registration.md`` §4.2, §5.1, §8; ``docs/amendments.md`` 2026-11-11 (fourth entry)
  and 2026-11-14; registry entries ``s1-high-null-event-exclusion`` and
  ``s1-feature-complete-subpaths``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from gcpsig.eventset.index import ArchiveIndex, WindowCells
from gcpsig.eventset.plan import PlannedWindow
from gcpsig.paths.features import complete_subpaths
from gcpsig.paths.window import NULL_FRACTION_BAR

AdmissionRule = Literal["null_fraction", "no_complete_subpath"]


def exceeds_null_bar(cells: WindowCells) -> bool:
    """§4.2's bar on a window's index cells, as :func:`gcpsig.paths.window.exceeds_null_bar` reads it.

    A window with no active egg has no cell carrying a value and exceeds it.
    """
    total = cells.duration_seconds * len(cells.active_egg_ids)
    if total == 0:
        return True
    return Fraction(total - cells.valid_cells, total) > NULL_FRACTION_BAR


def has_complete_subpath(cells: WindowCells, tau: int) -> bool:
    """Whether a window has at least one complete ``tau``-second sub-path (§5.1)."""
    return bool(complete_subpaths(cells.reported, tau=tau).any())


@dataclass(frozen=True)
class AdmissionExclusion:
    """A planned window that leaves a run, with the rule that took it out."""

    event_id: int
    duration_seconds: int
    #: The τ_s whose run it leaves; ``None`` for §4.2's bar, which every τ_s reads alike.
    tau: int | None
    rule: AdmissionRule
    detail: str


@dataclass(frozen=True)
class Admission:
    """One T's planned windows, sorted for one τ_s's run."""

    tau: int
    #: The formal analysis's windows at this τ_s, in the plan's order.
    formal: tuple[PlannedWindow, ...]
    #: §4.2's separate stratum: over the bar, with a complete sub-path at this τ_s, so they can
    #: still be contrasted with their own baselines.
    null_stratum: tuple[PlannedWindow, ...]
    excluded: tuple[AdmissionExclusion, ...]


def admit_windows(windows: Sequence[PlannedWindow], index: ArchiveIndex, *, tau: int) -> Admission:
    """Read §4.2's bar and §5.1's complete sub-path at ``tau`` on each planned window.

    Every window over the bar is recorded as a ``null_fraction`` exclusion, whatever its
    sub-paths. A window with no complete sub-path at ``tau`` is recorded as
    ``no_complete_subpath`` and leaves the run it would have entered: the formal analysis's, or
    the stratum's.

    Raises
    ------
    ValueError
        If ``tau`` is below 2, or a window reads outside the index's span.
    """
    if tau < 2:
        raise ValueError(f"tau must be at least 2; got {tau}")
    formal: list[PlannedWindow] = []
    stratum: list[PlannedWindow] = []
    excluded: list[AdmissionExclusion] = []
    for window in windows:
        cells = index.window(window.t_start, window.duration_seconds)
        over = exceeds_null_bar(cells)
        if over:
            total = cells.duration_seconds * len(cells.active_egg_ids)
            excluded.append(
                AdmissionExclusion(
                    window.event_id,
                    window.duration_seconds,
                    None,
                    "null_fraction",
                    f"{total - cells.valid_cells} of {total} cells null",
                )
            )
        if not has_complete_subpath(cells, tau):
            excluded.append(
                AdmissionExclusion(
                    window.event_id,
                    window.duration_seconds,
                    tau,
                    "no_complete_subpath",
                    f"no {tau}-second sub-path with a reporting egg in every second",
                )
            )
            continue
        (stratum if over else formal).append(window)
    return Admission(
        tau=tau, formal=tuple(formal), null_stratum=tuple(stratum), excluded=tuple(excluded)
    )
