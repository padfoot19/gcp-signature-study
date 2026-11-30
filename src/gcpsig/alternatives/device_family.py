"""§6.9.1 device-family stratification: Test A on each hardware family's eggs.

The candidate mechanism is a hardware family's susceptibility to something that follows the
events. Its prediction is an effect that differs between families, so the test runs Test A on
each family's eggs alone and reads the pairwise differences
(:mod:`gcpsig.alternatives.stratified`).

**What this module adds to the shared statistic.**

- *The families.* ``PEAR_portable``, ``Mindsong`` and ``Orion``. An egg mapped to ``other`` is in
  no family's contrast and stays in §6.1–§6.7.
- *A family's window.* The window's columns for the eggs that are of the family at its start. A
  family is read through a callable of the egg and the time, since an egg's device can change:
  GCP's error list records egg 2000 running a Mindsong unit for 14.5 hours in January 2001.
- *The four-egg rule.* An event whose window has fewer than four active eggs of the family leaves
  that family's contrast, and the count is reported.

**Two things §6.9.1 does not say, built as stated here and recorded for the owner.** A baseline
window with fewer than four active eggs of the family is left out of that family's baselines, as
an event is. And a window in which the family's eggs leave no complete sub-path has no §5.1
feature and is left out too. Both counts are reported.

The real verdict reads each egg's family from the locked egg-host file
(:func:`gcpsig.alternatives.egghosts.family_of`), one row per egg per device-and-site period
(amendment 2026-11-20, third entry), built once the owner has reviewed the mapping; the statistic
runs on any windows it is given.

References
----------
- ``docs/pre_registration.md`` §6.9.1, §7.7 (rule 3 reads this verdict), §9.4.
- ``docs/commitment_registry.yaml``, ``s1-battery-device-family``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Final

import numpy as np

from gcpsig.alternatives.stratified import ALPHA as STRATIFIED_ALPHA
from gcpsig.alternatives.stratified import (
    MIN_EVENTS,
    N_BOOT,
    BaselineResampling,
    StratifiedResult,
    StratumContrast,
    run_stratified_test,
)
from gcpsig.controls.runners._verdict import VerdictPayload, write_verdict
from gcpsig.paths.features import NoCompleteSubpathError, window_feature
from gcpsig.paths.signature import truncated_signature_dim
from gcpsig.paths.window import Window

CONTROL_ID: Final[str] = "§6.9.1"
#: The three hardware families §6.9.1 compares.
FAMILIES: Final[tuple[str, ...]] = ("PEAR_portable", "Mindsong", "Orion")
#: Unassignable hardware: in no family's contrast.
OTHER: Final[str] = "other"
#: Fewer active eggs of a family than this, and the window leaves that family's contrast.
MIN_FAMILY_EGGS: Final[int] = 4
N_CHANNELS: Final[int] = 4

#: An egg's family at a time: one of :data:`FAMILIES`, or :data:`OTHER`.
FamilyOf = Callable[[int, datetime], str]


@dataclass(frozen=True)
class FamilyExclusions:
    """What left one family's contrast, and why."""

    #: Events whose window has fewer than the minimum of active eggs of the family.
    events_under_minimum: tuple[int, ...]
    #: Events whose family eggs leave no complete sub-path.
    events_without_subpath: tuple[int, ...]
    #: Baseline windows left out for either reason.
    baselines_left_out: int


def restrict_to_family(
    window: Window, family: str, family_of: FamilyOf, *, min_eggs: int = MIN_FAMILY_EGGS
) -> Window | None:
    """Return the window on the family's eggs alone, or ``None`` under the minimum.

    The eggs kept are the window's active eggs that ``family_of`` puts in ``family`` at the
    window's start. The restricted window cannot be re-sliced from the archive, so it carries no
    archive directory.
    """
    keep = [i for i, egg in enumerate(window.egg_ids) if family_of(egg, window.t_start) == family]
    if len(keep) < min_eggs:
        return None
    columns = np.asarray(keep, dtype=np.intp)
    roster = window.roster_egg_ids
    return replace(
        window,
        egg_ids=tuple(window.egg_ids[i] for i in keep),
        trial_sums=np.ascontiguousarray(window.trial_sums[:, columns]),
        valid_mask=np.ascontiguousarray(window.valid_mask[:, columns]),
        out_of_bound=(
            None
            if window.out_of_bound is None
            else np.ascontiguousarray(window.out_of_bound[:, columns])
        ),
        roster_egg_ids=(
            None
            if roster is None
            else tuple(egg for egg in roster if family_of(egg, window.t_start) == family)
        ),
        parquet_dir=None,
    )


def family_contrasts(
    events: Iterable[tuple[int, Window]],
    baselines: Iterable[tuple[int, Window]],
    family_of: FamilyOf,
    *,
    tau: int,
    depth: int,
    families: Sequence[str] = FAMILIES,
    min_eggs: int = MIN_FAMILY_EGGS,
) -> tuple[list[StratumContrast], dict[str, FamilyExclusions]]:
    """Build each family's contrast from the headline's windows, one window at a time.

    Parameters
    ----------
    events
        Each event's number with its window, as the headline contrast holds them.
    baselines
        Each baseline window with the number of the event it was matched to.
    family_of
        An egg's family at a time.
    tau, depth
        The sub-path scale and the signature depth of the §5.1 feature.
    families, min_eggs
        The families compared, and the four-egg rule's minimum.

    Returns
    -------
    The families' contrasts in ``families``' order, and what left each.
    """
    dim = truncated_signature_dim(N_CHANNELS, depth)
    rows: dict[str, dict[str, list[Any]]] = {
        f: {"event_ids": [], "events": [], "owners": [], "baselines": []} for f in families
    }
    under: dict[str, list[int]] = {f: [] for f in families}
    no_subpath: dict[str, list[int]] = {f: [] for f in families}
    left_out = dict.fromkeys(families, 0)

    def feature(window: Window, family: str) -> tuple[Any, str]:
        restricted = restrict_to_family(window, family, family_of, min_eggs=min_eggs)
        if restricted is None:
            return None, "minimum"
        try:
            return window_feature(restricted, tau=tau, depth=depth), ""
        except NoCompleteSubpathError:
            return None, "subpath"

    for event_id, window in events:
        for family in families:
            row, why = feature(window, family)
            if row is None:
                (under if why == "minimum" else no_subpath)[family].append(event_id)
                continue
            rows[family]["event_ids"].append(event_id)
            rows[family]["events"].append(row)
    for owner, window in baselines:
        for family in families:
            row, _ = feature(window, family)
            if row is None:
                left_out[family] += 1
                continue
            rows[family]["owners"].append(owner)
            rows[family]["baselines"].append(row)

    contrasts = []
    exclusions = {}
    for family in families:
        held = rows[family]
        contrasts.append(
            StratumContrast(
                name=family,
                event_ids=tuple(held["event_ids"]),
                baseline_event_ids=tuple(held["owners"]),
                events=np.asarray(held["events"], dtype=np.float64).reshape(-1, dim),
                baselines=np.asarray(held["baselines"], dtype=np.float64).reshape(-1, dim),
            )
        )
        exclusions[family] = FamilyExclusions(
            events_under_minimum=tuple(under[family]),
            events_without_subpath=tuple(no_subpath[family]),
            baselines_left_out=left_out[family],
        )
    return contrasts, exclusions


def run_device_family_test(
    strata: Sequence[StratumContrast],
    event_ids: Sequence[int],
    *,
    depth: int,
    c_phi: float,
    seed: int,
    n_boot: int = N_BOOT,
    min_events: int = MIN_EVENTS,
    alpha: float = STRATIFIED_ALPHA,
    baselines: BaselineResampling = "matched",
    tie_corrected: bool = False,
) -> StratifiedResult:
    """Run §6.9.1 on the families' contrasts and return its result.

    ``consistent`` reads "consistent with instrumental confound", ``not_supported`` "not
    supported as instrumental confound", and ``underpowered`` that a family has fewer than
    ``min_events`` contributing events.

    Raises
    ------
    ValueError
        As :func:`gcpsig.alternatives.stratified.run_stratified_test`.
    """
    return run_stratified_test(
        strata,
        event_ids,
        control_id=CONTROL_ID,
        depth=depth,
        c_phi=c_phi,
        seed=seed,
        n_boot=n_boot,
        min_events=min_events,
        alpha=alpha,
        baselines=baselines,
        tie_corrected=tie_corrected,
    )


def write_device_family_verdict(
    result: StratifiedResult,
    path: Path,
    *,
    allow_overwrite: bool = False,
    notes: str = "",
    git_commit: str | None = None,
    timestamp: Any = None,
    repo_root: Path | None = None,
) -> VerdictPayload:
    """Persist a §6.9.1 result as a verdict JSON file.

    Raises
    ------
    ValueError
        If the result is another control's.
    """
    if result.control_id != CONTROL_ID:
        raise ValueError(f"a {result.control_id} result is not §6.9.1's")
    return write_verdict(
        result,
        path,
        control_id=CONTROL_ID,
        notes=notes,
        allow_overwrite=allow_overwrite,
        git_commit=git_commit,
        timestamp=timestamp,
        repo_root=repo_root,
    )
