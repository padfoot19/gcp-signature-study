"""One contrast's feature matrices: its event windows and their baselines, at one T and τ_s.

Step 6 of the Phase-3 driver (``docs/preregistration_design_notes.md`` 2026-11-14). Each window is
built from the cleaned archive with :func:`gcpsig.paths.window.build_window`. Its §5.1 feature is
the mean truncated signature over its complete τ_s-second sub-paths
(:func:`gcpsig.paths.features.window_feature`).

**Depths.** The feature is computed once at depth 6, and depths 4 and 5 are its leading levels.
That is byte-identical to computing each depth, on 1,800 comparisons across T, τ_s and gaps
(``docs/optimization_ledger.md`` row 20).

**§8's arms.** The out-of-bound arm removes the out-of-bound trials from each window
(:meth:`gcpsig.paths.window.Window.without_out_of_bound`). The error-list arm reads its trials
from the arm's own cleaned archive. Both are matched and admitted on the primary analysis's cells
(amendment 2026-11-14), so a window that the arm's removal leaves with no complete sub-path
refuses the arm's run (:class:`ArmLeftNoSubpathError`, naming the window) rather than leaving it.

**The echo.** §5.1's whole-window echo is read beside the feature, on the windows with every
second reported (:func:`gcpsig.paths.features.whole_window_echo`; amendment 2026-11-13, fourth
entry). Each echo row is that window's whole-window signature at depth 6.

**One depth, no echo** (:func:`contrast_feature_matrices`). §7.8-D2's era check reads Test A at
the headline depth alone and never the echo, so it builds each window's feature at depth 5 and no
echo, through the same loop. Its rows are byte-identical to the depth-6 rows' leading levels
(``docs/optimization_ledger.md`` rows 20 and 25).

References
----------
- ``docs/pre_registration.md`` §5.1, §6.1, §8; ``docs/amendments.md`` 2026-11-11 (fourth entry),
  2026-11-13 (fourth entry) and 2026-11-14.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt

from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS
from gcpsig.eventset.matching import MatchedWindow
from gcpsig.eventset.plan import PlannedWindow
from gcpsig.paths.features import (
    N_CHANNELS,
    NoCompleteSubpathError,
    whole_window_echo,
    window_feature,
)
from gcpsig.paths.signature import LOCKED_DEPTHS, truncated_signature, truncated_signature_dim
from gcpsig.paths.window import Window, build_window

#: The depth computed; the locked depths are its leading levels.
COMPUTED_DEPTH: Final[int] = max(LOCKED_DEPTHS)


class ArmRunRefusedError(ValueError):
    """A §8 arm's removal left a window with no complete sub-path: the arm's run is refused."""


class ArmLeftNoSubpathError(ArmRunRefusedError):
    """§8's refusal of a Phase-3 arm's run, at the window or tile it names: the protocol's outcome.

    Raised where the primary analysis reads a window (an event's or a baseline's, :func:`
    contrast_features`) or a period-rule tile (:mod:`gcpsig.supervised.phase3.period`) with a
    complete sub-path on its own cells, and the arm's removal leaves it with none (§8: "a window the
    removal leaves with no complete sub-path refuses the arm's run"; amendment 2026-11-26, second
    entry, for a tile). A correct re-run on the same archives meets it again, so the run records the
    arm **refused**, with the unit it met, apart from an arm **not run** for want of an archive
    (2026-12-06, as Phase 4's :class:`gcpsig.controls.phase4_arms.ArmWindowLeftShortError`).

    Attributes
    ----------
    arm
        The arm refused.
    unit
        ``"window"`` or ``"tile"``.
    start
        The window's or tile's start, ISO 8601.
    tau
        The sub-path scale read, in seconds.
    what
        Whose it is, in words: ``"event 12's window"``, ``"a baseline of event 12"``, ``"the
        tile"``.
    """

    def __init__(self, arm: str, unit: str, start: str, tau: int, what: str) -> None:
        self.arm = arm
        self.unit = unit
        self.start = start
        self.tau = tau
        self.what = what
        super().__init__(
            f"the {arm} arm leaves {what} at {start} with no complete {tau}-second sub-path: §8 "
            "refuses the arm's run rather than run it without it"
        )

    def __reduce__(self) -> tuple[type[ArmLeftNoSubpathError], tuple[str, str, str, int, str]]:
        """Pickle by the fields, so a refusal raised in a worker reaches the run as itself."""
        return (type(self), (self.arm, self.unit, self.start, self.tau, self.what))

    def record(self) -> dict[str, object]:
        """Return the refusal as a run's record keeps it: its fields and its own words."""
        return {
            "reason": str(self),
            "unit": self.unit,
            "start": self.start,
            "tau": self.tau,
            "what": self.what,
        }


@dataclass(frozen=True, eq=False)
class ContrastFeatures:
    """One contrast's features, with the rows' owners and the echo's.

    A central contrast (:func:`contrast_features`) holds depth 6's features, so
    :meth:`at_depth` reads any of §6.1's depths from it. The period reading's Test C contrast
    (:func:`gcpsig.supervised.phase3.period.period_test_c_contrast`, on the headline and on §8's
    arms) holds depth 5's schedule means and no echo: it is read at depth 5 only, and
    :meth:`at_depth` does not check the width, so a deeper read of it returns depth 5's columns.
    """

    duration_seconds: int
    tau: int
    #: The central contrasts' ``"primary"``, ``"out_of_bound_excluded"`` or ``"error_list"``; the
    #: period reading's ``"period"`` or ``"period_<arm>"``
    #: (:func:`gcpsig.supervised.phase3.run.period_arm_name`).
    arm: str
    #: One row per event window, in the contrast's order.
    event_ids: tuple[int, ...]
    #: For each baseline row, the event it was matched to.
    baseline_event_ids: tuple[int, ...]
    events: npt.NDArray[np.float64]
    baselines: npt.NDArray[np.float64]
    #: Rows of ``events`` and of ``baselines`` with every second reported, and their echo rows.
    echo_event_rows: tuple[int, ...]
    echo_baseline_rows: tuple[int, ...]
    echo_events: npt.NDArray[np.float64]
    echo_baselines: npt.NDArray[np.float64]

    def at_depth(self, depth: int) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
        """Return the event and baseline features truncated at ``depth``: their leading levels.

        Raises
        ------
        ValueError
            If ``depth`` is not one of §6.1's locked depths.
        """
        if depth not in LOCKED_DEPTHS:
            raise ValueError(f"depth must be one of {sorted(LOCKED_DEPTHS)}; got {depth}")
        dim = truncated_signature_dim(N_CHANNELS, depth)
        return self.events[:, :dim], self.baselines[:, :dim]


#: Where a window's trials come from, in place of the cleaned archive: ``(start, seconds)`` to the
#: window ``build_window`` would return on the source's archive, §4.2's excluded eggs already out.
#: A calibration's synthetic archive passes one; production reads the processed directory.
WindowSource = Callable[[datetime, int], Window]


#: What Phase 3 reads: the primary analysis and §8's two arms that re-run its tests.
ANALYSES: Final[tuple[str, ...]] = ("primary", "out_of_bound_excluded", "error_list")


def arm_window(
    processed_dir: Path | None,
    start: datetime,
    duration: int,
    arm: str,
    excluded_eggs: frozenset[int] = UNSYNCHRONISED_EGGS,
    window_of: WindowSource | None = None,
) -> Window:
    """Return the trials ``arm`` reads over ``duration`` seconds from ``start``: the one decision.

    The primary analysis and the error-list arm read their own archive as it is, out-of-bound
    trials kept (the error-list arm's archive is its own cleaning, passed as ``processed_dir`` or
    ``window_of``); the out-of-bound arm reads the primary's with them removed (§8). Both window
    rules read their trials here: the central rule's windows (:func:`contrast_features`) and the
    period rule's tiles (:mod:`gcpsig.supervised.phase3.period`), so one arm's two readings read
    the same trials. Until round 1 (reuse R3) each rule made this choice itself.

    Raises
    ------
    ValueError
        If ``arm`` is not one of :data:`ANALYSES`, or there is neither an archive nor a source.
    """
    if arm not in ANALYSES:
        raise ValueError(f"unknown arm {arm!r}")
    if window_of is not None:
        window = window_of(start, duration)
    elif processed_dir is not None:
        window = build_window(processed_dir, start, duration, excluded_eggs=excluded_eggs)
    else:
        raise ValueError("a window needs a processed archive or a window source")
    return window.without_out_of_bound() if arm == "out_of_bound_excluded" else window


def contrast_features(
    processed_dir: Path | str | None,
    matched: Sequence[tuple[PlannedWindow, MatchedWindow]],
    *,
    tau: int,
    arm: str = "primary",
    excluded_eggs: frozenset[int] = UNSYNCHRONISED_EGGS,
    window_of: WindowSource | None = None,
) -> ContrastFeatures:
    """Build one contrast's features: each event window and its baselines, at ``tau``.

    Each window is built, read and dropped in turn, so memory holds one window and the feature
    rows, not the contrast's windows.

    Parameters
    ----------
    processed_dir
        The cleaned archive the trials are read from: the primary analysis's, or for the
        error-list arm the arm's own.
    matched
        Each admitted event window with its baselines, from :func:`gcpsig.eventset.matching.
        match_contrast`, all at one T and at ``tau``.
    tau
        The sub-path scale τ_s.
    arm
        ``"primary"``, ``"out_of_bound_excluded"`` (out-of-bound trials removed from every window)
        or ``"error_list"`` (the arm's archive, out-of-bound trials kept).
    excluded_eggs
        The eggs read as absent: §4.2's seven by default, and one more for §6.8.6's leave-one-egg
        re-run (:mod:`gcpsig.supervised.phase3.gate`).
    window_of
        Where the trials come from in place of ``processed_dir`` (:data:`WindowSource`): a
        calibration's synthetic archive. Production leaves it out.

    Raises
    ------
    ArmLeftNoSubpathError
        On an arm, if a window has no complete sub-path at ``tau`` after the arm's removal: §8's
        refusal of the arm's run, an :class:`ArmRunRefusedError`.
    ValueError
        If ``arm`` is unknown, the windows are not all at one T and at ``tau``, or on the primary
        analysis a window has no complete sub-path. Admission and matching read the primary's
        cells, so that means the archive differs from the index they were read on.
    """
    return _contrast(
        processed_dir,
        matched,
        tau=tau,
        arm=arm,
        excluded_eggs=excluded_eggs,
        window_of=window_of,
        depth=COMPUTED_DEPTH,
        with_echo=True,
    )


def contrast_feature_matrices(
    processed_dir: Path | str | None,
    matched: Sequence[tuple[PlannedWindow, MatchedWindow]],
    *,
    tau: int,
    depth: int,
    arm: str = "primary",
    excluded_eggs: frozenset[int] = UNSYNCHRONISED_EGGS,
    window_of: WindowSource | None = None,
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """Return one contrast's event and baseline features at ``depth`` alone, and no echo.

    :func:`contrast_features`' windows, rows and refusals, each window's feature computed at
    ``depth`` instead of at 6, and no whole-window echo built. For a caller that reads one depth
    and never the echo: §7.8-D2's era check (:func:`gcpsig.controls.era_freeze.epoch_replicate`),
    which reads Test A at the headline depth. The rows are byte-identical to
    ``contrast_features(...).at_depth(depth)``'s (``docs/optimization_ledger.md`` row 25), at
    about a fifth of the cost a window at depth 5.

    Raises
    ------
    ValueError, ArmLeftNoSubpathError
        As :func:`contrast_features` raises; and if ``depth`` is not one of §6.1's locked depths.
    """
    if depth not in LOCKED_DEPTHS:
        raise ValueError(f"depth must be one of {sorted(LOCKED_DEPTHS)}; got {depth}")
    contrast = _contrast(
        processed_dir,
        matched,
        tau=tau,
        arm=arm,
        excluded_eggs=excluded_eggs,
        window_of=window_of,
        depth=depth,
        with_echo=False,
    )
    return contrast.events, contrast.baselines


def _contrast(
    processed_dir: Path | str | None,
    matched: Sequence[tuple[PlannedWindow, MatchedWindow]],
    *,
    tau: int,
    arm: str,
    excluded_eggs: frozenset[int],
    window_of: WindowSource | None,
    depth: int,
    with_echo: bool,
) -> ContrastFeatures:
    """Run the one loop behind :func:`contrast_features` and :func:`contrast_feature_matrices`.

    Each window's feature at ``depth``; its echo, at depth 6, only ``with_echo``. The result's
    arrays are ``depth``'s, so of this loop's builds only :func:`contrast_features`' (``depth`` 6)
    is returned to a caller as a :class:`ContrastFeatures`, from which
    :meth:`~ContrastFeatures.at_depth` reads every locked depth. (The period reading's Test C
    contrast is a :class:`ContrastFeatures` at depth 5, built elsewhere and read at depth 5.)
    """
    if arm not in ANALYSES:
        raise ValueError(f"unknown arm {arm!r}")
    directory = None if processed_dir is None else Path(processed_dir)
    durations = {w.duration_seconds for w, _ in matched} | {m.duration_seconds for _, m in matched}
    if len(durations) > 1 or any(m.tau != tau for _, m in matched):
        raise ValueError(f"a contrast is one T and one tau; got T {sorted(durations)}")
    dim = truncated_signature_dim(N_CHANNELS, depth)
    echo_dim = truncated_signature_dim(N_CHANNELS, COMPUTED_DEPTH)

    def feature(window: Window, what: str, start: datetime) -> npt.NDArray[np.float64]:
        try:
            return window_feature(window, tau=tau, depth=depth)
        except NoCompleteSubpathError as exc:
            if arm == "primary":
                raise ValueError(
                    f"{what} has no complete {tau}-second sub-path on the primary analysis, which "
                    "admission and matching read it to have: the archive differs from the index"
                ) from exc
            raise ArmLeftNoSubpathError(arm, "window", start.isoformat(), tau, what) from exc

    def echo(window: Window) -> npt.NDArray[np.float64] | None:
        if not with_echo:
            return None
        paths = whole_window_echo([window]).paths
        return truncated_signature(paths[0], COMPUTED_DEPTH) if paths else None

    rows: dict[str, list[npt.NDArray[np.float64]]] = {"e": [], "b": [], "ee": [], "eb": []}
    echo_rows: dict[str, list[int]] = {"e": [], "b": []}
    event_ids: list[int] = []
    owners: list[int] = []
    for planned, match in matched:
        window = arm_window(
            directory, planned.t_start, planned.duration_seconds, arm, excluded_eggs, window_of
        )
        rows["e"].append(feature(window, f"event {planned.event_id}'s window", planned.t_start))
        whole = echo(window)
        if whole is not None:
            echo_rows["e"].append(len(event_ids))
            rows["ee"].append(whole)
        event_ids.append(planned.event_id)
        for start in match.baselines:
            baseline = arm_window(
                directory, start, match.duration_seconds, arm, excluded_eggs, window_of
            )
            rows["b"].append(feature(baseline, f"a baseline of event {planned.event_id}", start))
            whole = echo(baseline)
            if whole is not None:
                echo_rows["b"].append(len(owners))
                rows["eb"].append(whole)
            owners.append(planned.event_id)

    def stack(key: str, width: int) -> npt.NDArray[np.float64]:
        return np.asarray(rows[key], dtype=np.float64).reshape(len(rows[key]), width)

    return ContrastFeatures(
        duration_seconds=next(iter(durations)) if durations else 0,
        tau=tau,
        arm=arm,
        event_ids=tuple(event_ids),
        baseline_event_ids=tuple(owners),
        events=stack("e", dim),
        baselines=stack("b", dim),
        echo_event_rows=tuple(echo_rows["e"]),
        echo_baseline_rows=tuple(echo_rows["b"]),
        echo_events=stack("ee", echo_dim),
        echo_baselines=stack("eb", echo_dim),
    )
