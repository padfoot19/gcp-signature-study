"""§6.9.3 event-category stratification: Test A on each category's events.

The candidate mechanism is electrical activity that follows a simultaneous broadcast audience.
Its prediction is an effect concentrated in broadcast-synchronous events, so the test runs Test A
on each category's events against their own matched baselines and reads the pairwise differences
(:mod:`gcpsig.alternatives.stratified`). §6.9.3 states that the test alone does not indict the
mechanism: §7.7's rule 2 needs §6.9.2 with it.

**What this module adds to the shared statistic.**

- *The categories.* ``broadcast_synchronous``, ``diffuse_onset`` and ``scheduled_low_broadcast``.
  An ``unclassifiable`` event is in no category's contrast and stays in §6.1–§6.7.
- *The coding.* Two raters code every event. Where they disagree the event is
  ``unclassifiable``, and Cohen's κ of the two codings is reported (§9.4 holds it to 0.6).

The real verdict needs the two raters' codings, frozen before the main set is read; the statistic
runs on any coding it is given. :func:`coding_sheet_rows` and :func:`write_coding_sheet` give each
rater the same sheet: the registry's description, windows, recipe and statistic for every event
:func:`sheet_sets` lists, and nothing else (no set, no Include column, no result).
:func:`read_coding_sheet` reads a returned one.

- *The raters.* The protocol owner, and a language model (:data:`SECOND_RATER_MODEL`) run as a
  fresh agent (amendment 2026-12-05, third entry). The second rater's limit is stated beside κ
  wherever κ is reported (:data:`SECOND_RATER_LIMIT`). The locked coding and the two returned
  sheets are built from the raters' frozen codes by :mod:`gcpsig.alternatives.event_category_lock`.

References
----------
- ``docs/pre_registration.md`` §6.9.3, §7.7 (rule 2), §9.4 and §10 (the κ rule).
- Cohen (1960), *A coefficient of agreement for nominal scales*, Educational and Psychological
  Measurement 20(1).
- ``configs/event_category_rubric.md`` (the rubric the raters code against).
- ``docs/auxiliary/event_category_model_rater.md`` (the second rater's procedure and prompt).
"""

from __future__ import annotations

import csv
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from fractions import Fraction
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt

from gcpsig.acquisition.registry import EventRecord, EventRegistry
from gcpsig.alternatives.stratified import ALPHA as STRATIFIED_ALPHA
from gcpsig.alternatives.stratified import (
    MIN_EVENTS,
    N_BOOT,
    BaselineResampling,
    StratifiedResult,
    StratumContrast,
    run_stratified_test,
)
from gcpsig.eventset.plan import SampleSet, plan_event_windows

F64 = npt.NDArray[np.float64]

CONTROL_ID: Final[str] = "§6.9.3"
#: The three categories §6.9.3 compares.
CATEGORIES: Final[tuple[str, ...]] = (
    "broadcast_synchronous",
    "diffuse_onset",
    "scheduled_low_broadcast",
)
#: Not cleanly assignable, or coded differently by the two raters: in no category's contrast.
UNCLASSIFIABLE: Final[str] = "unclassifiable"
#: §9.4 and §10: below this κ the rubric is sharpened and the events recoded once, and a final κ
#: still below it demotes §6.9.3 (Appendix A's one κ floor). The lock-in decision reads it as
#: :data:`gcpsig.controls.runners.battery_lockin.KAPPA_FLOOR`.
KAPPA_MIN: Final[float] = 0.6
#: :data:`KAPPA_MIN` as the decimal Appendix A writes, read exactly: 3/5. §10's "κ < 0.6" is
#: compared on it, with κ exact (:func:`kappa_from_counts`), since the float 0.6 lies below 3/5.
KAPPA_MIN_EXACT: Final[Fraction] = Fraction(str(KAPPA_MIN))
#: A coding sheet's columns: what the rater reads, then what the rater writes.
SHEET_READ: Final[tuple[str, ...]] = (
    "event_id",
    "description",
    "windows_utc",
    "recipe",
    "statistic",
)
SHEET_WRITE: Final[tuple[str, ...]] = ("category", "rule_matched", "justification")
#: The T at which a coding sheet reads each event's set; every T gives the same sets (§4.3,
#: amendment 2026-11-14).
SHEET_SET_T: Final[int] = 900
#: The second rater's model, as §6.9.3 names it (amendment 2026-12-05, third entry). The lock
#: refuses a second rater's file that names another (:mod:`gcpsig.alternatives.event_category_lock`),
#: and the battery record names it beside κ (:func:`gcpsig.alternatives.battery_run.kappa_entry`).
SECOND_RATER_MODEL: Final[str] = "claude-opus-5-5"
#: The second rater's limit, which §6.9.3 has the report state beside κ: its two sentences of
#: §6.9.3, word for word, the backticks round ``unclassifiable`` dropped. "This test" is §6.9.3 and
#: "the owner" the first rater. The lock records it with the locked file, and the battery record
#: states it in κ's entry.
SECOND_RATER_LIMIT: Final[str] = (
    "Its blindness to outcomes cannot be established, since the text it was trained on may "
    "include GCP's published results. A disagreement resolves to unclassifiable, so it can take "
    "an event out of this test but cannot place one in a category the owner did not also choose."
)


def _checked(coding: Mapping[int, str], who: str) -> None:
    strangers = sorted({c for c in coding.values() if c not in (*CATEGORIES, UNCLASSIFIABLE)})
    if strangers:
        raise ValueError(f"{who} uses categories {strangers} that §6.9.3 does not have")


def reconcile(first: Mapping[int, str], second: Mapping[int, str]) -> dict[int, str]:
    """Return the locked coding of two raters': their category where they agree.

    Where they disagree the event is ``unclassifiable``, §6.9.3's pre-specified default.

    Raises
    ------
    ValueError
        If the raters coded different events, or one used a category §6.9.3 does not have.
    """
    if set(first) != set(second):
        raise ValueError("the two raters coded different events")
    _checked(first, "the first rater")
    _checked(second, "the second rater")
    return {
        event: first[event] if first[event] == second[event] else UNCLASSIFIABLE
        for event in sorted(first)
    }


def kappa_from_counts(n: int, agreements: int, chance: int) -> Fraction:
    """Return Cohen's κ exactly, from integer counts.

    ``n`` events, ``agreements`` of them coded alike, and ``chance`` = Σ_c n₁(c)·n₂(c), the sum
    over categories of the two raters' counts multiplied. κ = (p_o − p_e) / (1 − p_e) with
    p_o = agreements / n and p_e = chance / n², which is (n·agreements − chance) / (n² − chance):
    a ratio of integers, so it is returned as one. §10 demotes §6.9.3 when κ < 0.6, so a κ that is
    exactly 3/5 must read as 3/5, not as the float one rounding below it (review round 10, I4: at
    n = 42 the float formula read three such counts below 0.6, one of them reachable).

    Raises
    ------
    ValueError
        If no table gives the counts (``agreements`` outside 0 to n, or ``chance`` outside 0 to
        n²), or if ``chance`` is n², both raters putting every event in one category or there
        being no event, where κ is undefined.
    """
    if not 0 <= agreements <= n or not 0 <= chance <= n * n:
        raise ValueError(
            f"no table of {n} events has {agreements} agreements and {chance} as its sum of "
            "products"
        )
    if chance == n * n:
        raise ValueError("both raters put every event in one category: κ is undefined")
    return Fraction(n * agreements - chance, n * n - chance)


def cohens_kappa(first: Mapping[int, str], second: Mapping[int, str]) -> Fraction:
    """Return Cohen's κ of two raters' codings of the same events, exactly.

    κ = (p_o − p_e) / (1 − p_e), with p_o the share of events coded alike and p_e the share
    expected from the raters' own category frequencies, computed from the counts as a
    :class:`~fractions.Fraction` (:func:`kappa_from_counts`). ``unclassifiable`` is a category like
    the others here: a rater chose it. A caller that reports κ takes ``float`` of it; one that
    compares it with §10's floor compares the fraction (``battery_lockin.decide``).

    Raises
    ------
    ValueError
        If the raters coded different events or none, used a category §6.9.3 does not have, or
        both put every event in one category, where κ is undefined.
    """
    if set(first) != set(second) or not first:
        raise ValueError("the two raters must code the same events, and at least one")
    _checked(first, "the first rater")
    _checked(second, "the second rater")
    agreements = sum(first[event] == second[event] for event in first)
    a, b = Counter(first.values()), Counter(second.values())
    return kappa_from_counts(len(first), agreements, sum(a[c] * b[c] for c in a))


def tuning_kappa(
    first: Mapping[int, str], second: Mapping[int, str], tuning: Sequence[int]
) -> Fraction:
    """Return Cohen's κ of the two raters on the tuning-set events, exactly: §9.4's κ.

    §9.4: "Inter-rater Cohen's κ for the double-coded event categories is computed on the
    tuning-set events, read once (§4.2): 41 events, #44's codes left out, as #44's window is read
    as #43's (amendment 2026-12-08, sixteenth entry). If κ < 0.6" §6.9.3 is demoted (§10). The
    events read are the caller's ``tuning``, read once by
    :func:`gcpsig.alternatives.battery_run.tuning_event_ids`. The lock reads it
    (``scripts/study1_battery_lockin.py``) and the battery record states it
    (:func:`gcpsig.alternatives.battery_run.kappa_entry`), from this one function.

    Raises
    ------
    ValueError
        If a tuning-set event is uncoded by either rater, or as :func:`cohens_kappa` raises.
    """
    missing = [e for e in tuning if e not in first or e not in second]
    if missing:
        raise ValueError(f"tuning events uncoded: {missing[:5]}")
    return cohens_kappa({e: first[e] for e in tuning}, {e: second[e] for e in tuning})


def sheet_sets(registry: EventRegistry) -> dict[int, SampleSet]:
    """Return every event a coding sheet lists, to its set, in registry-number order.

    Every event the plan places in either set at :data:`SHEET_SET_T`, an event whose window an
    earlier one reads included (:meth:`gcpsig.eventset.plan.EventWindowPlan.event_ids`): the sheets
    code events, not windows. §9.4's κ reads a window two events register identically once, by
    the first in registry order (the owner's decision of 2026-12-09, item 3 (a)), so the copy's
    codes are on the sheet and read in no κ (:func:`gcpsig.alternatives.battery_run.
    tuning_event_ids`). 510 on the pinned registry, 42 tuning and 468 main.
    """
    plan = plan_event_windows(registry)
    sets: tuple[SampleSet, ...] = ("tuning", "main")
    return dict(sorted({e: s for s in sets for e in plan.event_ids(s, SHEET_SET_T)}.items()))


def coding_sheet_rows(events: Iterable[EventRecord]) -> list[dict[str, str]]:
    """Return a coding sheet's rows, one per event in registry-number order, the rater's blank.

    Each row carries the registry fields the rubric lets a rater read: the description, every
    window in UTC, the recipe and the statistic.
    """
    rows = []
    for event in sorted(events, key=lambda e: e.id):
        windows = "; ".join(
            f"{start:%Y-%m-%d %H:%M:%S} to {end:%Y-%m-%d %H:%M:%S}" for start, end in event.windows
        )
        read = (str(event.id), event.description, windows, event.recipe, event.statistic)
        rows.append(dict(zip(SHEET_READ, read, strict=True)) | dict.fromkeys(SHEET_WRITE, ""))
    return rows


def write_coding_sheet(rows: Sequence[Mapping[str, str]], path: Path) -> None:
    """Write a coding sheet as CSV, in :data:`SHEET_READ` then :data:`SHEET_WRITE` order."""
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=(*SHEET_READ, *SHEET_WRITE))
        writer.writeheader()
        writer.writerows(rows)


def read_coding_sheet(path: Path) -> dict[int, str]:
    """Return a returned sheet's coding: each event to its category.

    Raises
    ------
    ValueError
        If an event is uncoded or coded twice, or a category is not §6.9.3's.
    """
    coding: dict[int, str] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            event, category = int(row["event_id"]), row["category"].strip()
            if not category:
                raise ValueError(f"event {event} is not coded")
            if event in coding:
                raise ValueError(f"event {event} is coded twice")
            coding[event] = category
    _checked(coding, path.name)
    return coding


def category_contrasts(
    event_ids: Sequence[int],
    baseline_event_ids: Sequence[int],
    events: F64,
    baselines: F64,
    category_of: Mapping[int, str],
    *,
    categories: Sequence[str] = CATEGORIES,
) -> tuple[list[StratumContrast], dict[str, int]]:
    """Split the headline contrast by event category.

    Parameters
    ----------
    event_ids, baseline_event_ids, events, baselines
        The headline contrast: each event row's event, each baseline row's matched event, and
        their raw §5.1 features.
    category_of
        The locked coding: every event of the contrast, to a category or ``unclassifiable``.
    categories
        The categories compared.

    Returns
    -------
    The categories' contrasts in ``categories``' order, and the count of events in each category
    of the coding, ``unclassifiable`` among them.

    Raises
    ------
    ValueError
        If an event of the contrast has no coding, or the coding uses a category §6.9.3 does not
        have.
    """
    _checked(category_of, "the coding")
    uncoded = sorted(set(event_ids) - set(category_of))
    if uncoded:
        raise ValueError(f"events {uncoded[:5]} have no category")
    event_category = np.asarray([category_of[e] for e in event_ids])
    baseline_category = np.asarray([category_of[e] for e in baseline_event_ids])
    ids = np.asarray(event_ids)
    owners = np.asarray(baseline_event_ids)
    contrasts = []
    for category in categories:
        rows, baseline_rows = event_category == category, baseline_category == category
        contrasts.append(
            StratumContrast(
                name=category,
                event_ids=tuple(int(e) for e in ids[rows]),
                baseline_event_ids=tuple(int(e) for e in owners[baseline_rows]),
                events=np.asarray(events[rows], dtype=np.float64),
                baselines=np.asarray(baselines[baseline_rows], dtype=np.float64),
            )
        )
    counts = Counter(str(c) for c in event_category)
    return contrasts, {name: counts.get(name, 0) for name in (*categories, UNCLASSIFIABLE)}


def run_event_category_test(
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
    """Run §6.9.3 on the categories' contrasts and return its result.

    ``consistent`` reads "consistent with broadcast/engagement-dependent effect",
    ``not_supported`` "engagement-independent", and ``underpowered`` that a category has fewer
    than ``min_events`` events, or is read as having fewer because its bootstrap cannot be read
    (amendment 2026-12-08, twenty-third entry; the result's ``unreadable``).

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
