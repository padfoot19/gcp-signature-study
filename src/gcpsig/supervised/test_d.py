"""Test D — window-robustness perturbation analysis.

Implements ``docs/pre_registration.md`` §6.4: Test A is re-run under
12 systematic boundary perturbations of the registered event windows
(8 start-time shifts and 4 duration scales about the window's centre),
and the result is classified as **window-robust** if Test A's p-value is
under 0.05 under each of the four smallest: the start shifts of ±1 minute
and the duration changes of ±25% (amendment 2026-11-18). The other eight
are run and reported, and gate nothing.

Pipeline (per pre-registration §6.4):

1. Build the **unperturbed** Test A result on the registered
   event windows and matched baselines from
   ``baseline_windows_factory``.
2. For each of the 12 pre-registered perturbations:

   - Apply :meth:`gcpsig.paths.window.Window.with_start_offset` or
     :meth:`gcpsig.paths.window.Window.with_duration_scale` (``anchor="centre"``)
     to each event window.
   - Admit each perturbed window by the rules a registered window meets, in order
     (amendment 2026-11-10, second and third entries): it reads no day of a §4.3 set its
     unperturbed window does not read, and no day outside all three sets unless its unperturbed
     window does too, checked on its span before it is read, since the replication
     set is held out completely; no more than 30% of its cells are null (§4.2), read on the
     primary analysis's cells on §8's out-of-bound arm too (fourth entry); and
     ``baseline_windows_factory`` returns at least one **freshly matched** baseline for it,
     asked about the primary analysis's window in both §8 arms (2026-11-11, third entry) and
     confined to its event's §4.3 set (second entry). The pre-reg's five §4.5 matching criteria (time-of-day, day-of-week,
     active-egg count, season, window coverage) are read on *the actual window*, its time
     and its data, so re-matching is required at every perturbation; fewer than 10 are used,
     as §4.5 says. An event a perturbed window would not admit leaves that perturbation's
     contrast only, and the result records it with its reason.
   - Run Test A on the admitted windows and their baselines via the locked depth and
     ``c_phi``, with kernel = ``"linear"`` per §6.4.

3. Read the criterion (:func:`window_robust`; amendment 2026-11-18): the run is **robust**
   if the p-value is under 0.05, the combination rule's marginal cut-off, under each of
   :data:`ROBUSTNESS_LABELS`. §7.1's effect-size conjunct and its CI split are read on the
   unperturbed Test A in §7.2, not here (amendment 2026-10-07, third entry). Until 2026-11-18
   the run was robust if all 12 p-values stayed in the unperturbed run's §7.1 band. No rejection
   of an effect confined to its window could meet that, at any size: the shifts of 15 and 30
   minutes move a 900-s window wholly off itself (``docs/phase6_diagnostics.md`` 2026-11-16,
   second entry). The four the criterion reads were confirmed on fresh replicates
   (2026-11-17, second entry) and in other simulated worlds (2026-11-18).
4. Place each result's p-value in its §7.1 band: p < 0.005, 0.005 ≤ p < 0.05,
   0.05 ≤ p < 0.20, p ≥ 0.20, read from the combination rule's own cut-offs, and mark each
   perturbation **consistent** if its band is the unperturbed run's. The bands are reported
   with the curve and gate nothing. Before amendment 2026-10-07 (third entry) they carried
   §7.1's zone names; at T = 900 the §9.2 threshold sits on the p = 0.005 cut, and at the
   lengthened windows it is uncalibrated (``docs/phase3_diagnostics.md`` 2026-10-07).

Pre-registration perturbation count
-----------------------------------
Pre-reg §6.4 runs and reports **12** perturbations —
``±1, ±5, ±15, ±30 min`` start shifts (8) plus ``±25%, ±50%``
duration changes (4). (An earlier §6.4 prose "all 9 perturbations"
was a counting error, corrected to 12 by amendment 2026-06-15; the
implementation always enumerated the listed set literally. See
``docs/phase3_diagnostics.md``.) Since amendment 2026-11-18 the
criterion reads four of them.

References
----------
- ``docs/pre_registration.md`` §6.4 (Test D specification),
  §7.1 (decision zones).
- ``docs/phase3_diagnostics.md`` (perturbation count); its 2026-10-07 entry (why bands, not
  the full §7.1 zones).
- ``docs/amendments.md`` 2026-11-18 (the criterion), on ``docs/phase6_diagnostics.md``
  2026-11-16 (second entry), 2026-11-17 (both entries) and 2026-11-18.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Literal

from gcpsig.eventset.sets import sets_read
from gcpsig.mmd.permutation import require_prereg_permutations
from gcpsig.paths.features import (
    SUBPATH_TAU_HEADLINE,
    complete_subpaths,
    stack_window_features,
)
from gcpsig.paths.window import (
    Window,
    build_window,
    exceeds_null_bar,
    offset_span,
    scaled_span,
)
from gcpsig.supervised.combination import P_CLEAN, P_INDETERMINATE, P_MARGINAL
from gcpsig.supervised.test_a import (
    KernelName,
    TestAResult,
    _run_test_a_unchecked_window_size,
    run_test_a_on_features,
)

#: The four §7.1 p-value bands the curve reports (amendment 2026-10-07, third entry). They are
#: §7.1's zones without the effect-size conjunct and the CI split, which §7.2 reads on the
#: unperturbed Test A. The labels were §7.1's zone names, which read as though the effect size had
#: been applied. They were §6.4's criterion until amendment 2026-11-18 and gate nothing since.
PValueBand = Literal["p<0.005", "0.005<=p<0.05", "0.05<=p<0.20", "p>=0.20"]


def _p_value_band(p_value: float) -> PValueBand:
    """Place a permutation p-value in its §7.1 band, at the combination rule's cut-offs.

    The cut-offs are :mod:`gcpsig.supervised.combination`'s, so the bands and §7.2's zones cannot
    drift apart; they were literals here. A p-value exactly on a cut-off takes the **upper** band,
    the pre-registration's half-open convention ("0.005 ≤ p < 0.05").

    A p-value outside [0, 1], NaN included, is refused, as ``combination.zone_of`` refuses it: a
    NaN fell through every ``<`` into the clean-null band (``supervised/`` chunk 1, I5).
    """
    if not 0.0 <= p_value <= 1.0:
        raise ValueError(f"p_value must lie in [0, 1]; got {p_value}")
    if p_value < P_CLEAN:
        return "p<0.005"
    if p_value < P_MARGINAL:
        return "0.005<=p<0.05"
    if p_value < P_INDETERMINATE:
        return "0.05<=p<0.20"
    return "p>=0.20"


#: Twelve pre-registered perturbations from ``docs/pre_registration.md``
#: §6.4. Keys are stable identifiers usable as dictionary keys; values
#: are ``("start_offset" | "duration_scale", magnitude)``.
#:
#: Iteration order is deterministic (Python 3.7+ dict ordering): start
#: shifts in ascending order, −30 min to +30 min, then duration scales
#: in ascending order.
_PERTURBATIONS: Final[dict[str, tuple[Literal["start_offset", "duration_scale"], float]]] = {
    "start-1800s": ("start_offset", -1800.0),
    "start-900s": ("start_offset", -900.0),
    "start-300s": ("start_offset", -300.0),
    "start-60s": ("start_offset", -60.0),
    "start+60s": ("start_offset", 60.0),
    "start+300s": ("start_offset", 300.0),
    "start+900s": ("start_offset", 900.0),
    "start+1800s": ("start_offset", 1800.0),
    "duration*0.5": ("duration_scale", 0.5),
    "duration*0.75": ("duration_scale", 0.75),
    "duration*1.25": ("duration_scale", 1.25),
    "duration*1.5": ("duration_scale", 1.5),
}

#: Public list of perturbation labels in the order they are evaluated.
#: Provided so callers can iterate or assert membership without poking
#: at the private dict.
PERTURBATION_LABELS: Final[tuple[str, ...]] = tuple(_PERTURBATIONS.keys())


def perturbation_spec(label: str) -> tuple[Literal["start_offset", "duration_scale"], float]:
    """Return one perturbation's kind and size: a start shift in seconds, or a duration scale.

    The second window rule moves its tiles by the same twelve (§6.4 under two window rules,
    amendment 2026-11-25), so its caller reads them here rather than from the private table.

    Raises
    ------
    KeyError
        If ``label`` is not one of :data:`PERTURBATION_LABELS`.
    """
    return _PERTURBATIONS[label]


#: The four perturbations §6.4's criterion reads (amendment 2026-11-18): the smallest start shift
#: either way, and the smallest duration change either way. The other eight are run and reported.
ROBUSTNESS_LABELS: Final[tuple[str, ...]] = (
    "start-60s",
    "start+60s",
    "duration*0.75",
    "duration*1.25",
)


def window_robust(p_values: Mapping[str, float]) -> bool:
    """Return §6.4's window-robustness criterion on the perturbations' p-values.

    The Test A result is robust if its p-value is under 0.05 under each of
    :data:`ROBUSTNESS_LABELS` (amendment 2026-11-18). The cut-off is the combination rule's
    ``P_MARGINAL``, and a p-value on it does not reject, as in §7.1's half-open bands. No other
    perturbation's value is read, and neither is the unperturbed one: §7.2 applies the criterion
    where Test A rejects, and reports it without gating elsewhere.

    Raises
    ------
    KeyError
        If one of the four has no p-value.
    ValueError
        If one of the four p-values lies outside [0, 1], NaN included.
    """
    read = [p_values[label] for label in ROBUSTNESS_LABELS]
    if not all(0.0 <= p_value <= 1.0 for p_value in read):
        raise ValueError(f"a p-value must lie in [0, 1]; got {read}")
    return all(p_value < P_MARGINAL for p_value in read)


#: Why an event leaves one perturbation's contrast (amendment 2026-11-10, second entry), by the rule
#: that would not admit the perturbed window, in the order the rules are read: §4.3's sets, §4.2's
#: null fraction, §5.1's complete sub-path, §4.5's matching. ``split_boundary`` covers a day of
#: another set and a day outside all three (third entry). ``no_complete_subpath`` is a window
#: every one of whose τ_s-second sub-windows holds a second no egg reports, so it has no feature
#: (amendment 2026-11-11, fourth entry). At τ_s = 3 the null bar excludes such a window first:
#: emptying all T/3 sub-windows takes a third of the seconds, and the bar stops at 30%. At
#: τ_s = 15 a fifteenth of them is enough.
ExclusionReason = Literal[
    "split_boundary", "null_fraction", "no_complete_subpath", "no_baseline_match"
]


@dataclass(frozen=True)
class TestDResult:
    """Result bundle from :func:`run_test_d`.

    Marked ``__test__ = False`` so pytest does not try to collect it.

    Attributes
    ----------
    unperturbed_result
        Test A result on the registered event windows and the
        baselines returned by ``baseline_windows_factory(event)``
        for each registered event. At the headline's seed it is the headline Test A.
    perturbation_results
        ``{label: TestAResult}`` for each of the 12 perturbations
        in :data:`PERTURBATION_LABELS`. Each result records the
        actual window duration used (which differs from the
        unperturbed ``T_seconds`` for ``duration_scale``
        perturbations).
    band_unperturbed
        §7.1 p-value band of the unperturbed result. Reported.
    band_consistency
        ``{label: bool}`` — ``True`` iff that perturbation's band
        equals ``band_unperturbed``. Reported with the curve; it gates nothing since
        amendment 2026-11-18.
    is_robust
        The pre-reg's §6.4 robustness criterion, :func:`window_robust` on the perturbations'
        p-values: ``True`` iff p < 0.05 under each of :data:`ROBUSTNESS_LABELS`
        (amendment 2026-11-18; until then, iff every entry of :attr:`band_consistency`).
    depth
        Truncation depth ``L``.
    c_phi
        φ-scaling parameter.
    B
        Permutation count used at every perturbation.
    n_event_windows
        Number of registered event windows consumed.
    excluded_events
        ``{label: {event index: reason}}`` for each perturbation: the events whose perturbed
        window §4.3, §4.2, §5.1's complete sub-path or §4.5 would not admit, so left out of that
        perturbation's contrast (amendments 2026-11-10, second entry, and 2026-11-11, fourth).
        Empty when every event is admitted. Indices are positions in ``event_windows``.
    baseline_counts
        ``{label: {event index: n}}``: the number of baselines matched to each perturbed window
        the factory was asked about, ``0`` for one excluded as unmatched. A window §4.3, §4.2 or
        §5.1 excluded is not matched, so has no entry. §4.5's fewer-than-10 stratum is read from
        these.
    """

    unperturbed_result: TestAResult
    perturbation_results: dict[str, TestAResult]
    band_unperturbed: PValueBand
    band_consistency: dict[str, bool]
    is_robust: bool
    depth: int
    c_phi: float
    B: int
    n_event_windows: int
    excluded_events: dict[str, dict[int, ExclusionReason]]
    baseline_counts: dict[str, dict[int, int]]

    __test__ = False


#: Where a duration perturbation keeps the window: its centre, where §5.3 put it (amendment
#: 2026-10-07, third entry). Kept at the start, a ×1.5 also moved the centre by T/4, a start shift
#: §6.4 tests on its own. Stated once: Test D's windows and the period rule's tiles both read it.
DURATION_ANCHOR: Final[Literal["start", "centre"]] = "centre"


def _perturb_one(
    window: Window, kind: Literal["start_offset", "duration_scale"], magnitude: float
) -> Window:
    """One perturbed window, re-sliced from the archive: the span :func:`perturbed_span` gives."""
    if kind == "start_offset":
        return window.with_start_offset(int(magnitude))
    return window.with_duration_scale(float(magnitude), anchor=DURATION_ANCHOR)


def perturbed_span(
    t_start: datetime,
    duration_seconds: int,
    kind: Literal["start_offset", "duration_scale"],
    magnitude: float,
) -> tuple[datetime, int]:
    """Return the span one of §6.4's perturbations reads of the window at that span, unread.

    The one statement of §6.4's geometry (:data:`DURATION_ANCHOR`, and ``Window``'s arithmetic,
    :func:`gcpsig.paths.window.offset_span` and :func:`gcpsig.paths.window.scaled_span`). Test D's
    windows (:func:`_perturbed_span`) and the period rule's tiles
    (:func:`gcpsig.supervised.phase3.period.moved_span`) read it. Until round 1 (reuse R1) the
    tiles' copy re-typed both the arithmetic and the anchor.
    """
    if kind == "start_offset":
        return offset_span(t_start, duration_seconds, int(magnitude))
    return scaled_span(t_start, duration_seconds, float(magnitude), anchor=DURATION_ANCHOR)


def _perturbed_span(
    window: Window, kind: Literal["start_offset", "duration_scale"], magnitude: float
) -> tuple[datetime, int]:
    """Return the ``(t_start, duration_seconds)`` :func:`_perturb_one` reads, unread."""
    return perturbed_span(window.t_start, window.duration_seconds, kind, magnitude)


def _admit_perturbed(
    event_windows: Sequence[Window],
    baseline_windows_factory: Callable[[Window], Sequence[Window]],
    kind: Literal["start_offset", "duration_scale"],
    magnitude: float,
    sub_window_tau: int | None,
) -> tuple[list[Window], list[Window], dict[int, ExclusionReason], dict[int, int]]:
    """Perturb every event window and admit each by the rules a registered window meets.

    Amendment 2026-11-10, second and third entries, in order: §4.3 on the span, before the window
    is read, since the replication set is held out completely, and a day outside all three sets is
    outside Study 1; §4.2's null fraction; §5.1's complete sub-path at ``sub_window_tau``, without
    which the window has no feature (amendment 2026-11-11, fourth entry; read on the primary
    analysis's cells, as the null bar is, and not at all for the whole-window echo, which has no
    sub-paths); §4.5's matching. An
    event a perturbed window would not admit leaves this perturbation only. Until then a factory
    with no baselines for one perturbed window of one event raised, and Test D, and with it §7.2's
    combined verdict, had no value (review, ``supervised/`` chunk 1, K3).

    Returns the admitted windows, their matched baselines, the excluded events with their reasons,
    and the matched-baseline count of every window the factory was asked about.
    """
    admitted: list[Window] = []
    baselines: list[Window] = []
    excluded: dict[int, ExclusionReason] = {}
    counts: dict[int, int] = {}
    for i, event in enumerate(event_windows):
        unperturbed_sets = sets_read(event.t_start, event.duration_seconds)
        if sets_read(*_perturbed_span(event, kind, magnitude)) - unperturbed_sets:
            excluded[i] = "split_boundary"
            continue
        window = _perturb_one(event, kind, magnitude)
        primary = _primary_of(window)
        if exceeds_null_bar(primary):
            excluded[i] = "null_fraction"
            continue
        if (
            sub_window_tau is not None
            and not complete_subpaths(primary.reported_seconds(), tau=sub_window_tau).any()
        ):
            excluded[i] = "no_complete_subpath"
            continue
        matched = _matched_baselines(event, window, primary, baseline_windows_factory)
        counts[i] = len(matched)
        if not matched:
            excluded[i] = "no_baseline_match"
            continue
        admitted.append(window)
        baselines.extend(matched)
    return admitted, baselines, excluded, counts


def _primary_of(window: Window) -> Window:
    """Return ``window`` read as the primary analysis: itself, or on §8's arm re-read at its span.

    §8's exclusion arm removes trials, not events: §4.2's null bar (amendment 2026-11-10, fourth
    entry) and §4.5's matching inputs (2026-11-11, third entry) read the primary analysis's
    cells in both arms. On the arm the removed trials read as null cells, and an egg with every
    trial removed kept its column: two eggs out of bound for 50 of 60 s excluded a window the
    primary admits (review, ``supervised/`` chunk 1, I2), and for 20 of 60 s left §4.5's coverage
    match with no baseline (S4).
    """
    if not window.out_of_bound_excluded:
        return window
    assert window.parquet_dir is not None  # every window here was read by build_window
    return build_window(
        window.parquet_dir,
        window.t_start,
        window.duration_seconds,
        excluded_eggs=window.excluded_eggs,
    )


def _matched_baselines(
    event: Window,
    window: Window,
    primary: Window,
    baseline_windows_factory: Callable[[Window], Sequence[Window]],
) -> list[Window]:
    """Match ``window``'s baselines on the primary analysis; return them in its arm and set.

    The factory is asked about ``primary``, so §4.5's coverage and active-egg count read the
    primary's cells in both §8 arms (2026-11-11, third entry; chunk 1, S4); on the exclusion arm
    the out-of-bound trials are then removed from the baselines as from the window. A baseline
    reading a day of a §4.3 set ``event``'s registered window does not read is refused: §4.5's
    pool is confined to the event's own set (2026-11-11, second entry; chunk 1, S3), and a
    baseline 35 days after a December main-set event read the held-out replication set.

    Raises
    ------
    ValueError
        If a returned baseline reads a §4.3 set the registered event window does not.
    """
    matched = list(baseline_windows_factory(primary))
    if window.out_of_bound_excluded:
        matched = [b.without_out_of_bound() for b in matched]
    sets = sets_read(event.t_start, event.duration_seconds)
    for b in matched:
        stray = sets_read(b.t_start, b.duration_seconds) - sets
        if stray:
            raise ValueError(
                f"a baseline at {b.t_start.isoformat()} reads {sorted(stray)}, a §4.3 set its "
                f"event's window does not ({sorted(sets)}); §4.5's pool is the event's own set"
            )
    return matched


def _match_registered(
    event_windows: Sequence[Window],
    baseline_windows_factory: Callable[[Window], Sequence[Window]],
) -> list[Window]:
    """Match the registered windows: the headline's, whose events §4.5 has already admitted.

    Per pre-reg §4.5, baselines are matched per-event, and the union over events is the
    baseline pool for the MMD test. (Concatenating baseline pools across events is the standard
    interpretation of the pre-reg's "for each event, N_baseline = 10 matched baseline windows are
    drawn" — the entire collection is the comparison sample.) A registered window with no match
    is refused: §4.5 excludes its event from the headline contrast, so it should not be here.
    """
    baseline_windows: list[Window] = []
    for event_window in event_windows:
        primary = _primary_of(event_window)
        matched = _matched_baselines(event_window, event_window, primary, baseline_windows_factory)
        if not matched:
            raise ValueError(
                f"baseline_windows_factory returned no baselines for event window "
                f"starting at {event_window.t_start.isoformat()}"
            )
        baseline_windows.extend(matched)
    return baseline_windows


def _run_one_test_a(
    event_windows: Sequence[Window],
    baseline_windows: Sequence[Window],
    *,
    depth: int,
    c_phi: float,
    kernel: KernelName,
    B: int,
    seed: int | None,
    sub_window_tau: int | None,
    exploratory_reason: str | None = None,
) -> TestAResult:
    """Build paths from event windows and their matched baselines, and run Test A.

    All event windows must share a common ``duration_seconds``;
    Test D's perturbations preserve this invariant since the
    perturbation is applied identically to every window. Every baseline must share it too, and
    every window one §8 arm: §6.1 compares each window size's events with matched baselines of
    that size, and §6.4's are "freshly matched" to the perturbed window. The §5.1 feature is a
    mean over T/τ_s sub-paths, so its spread scales with the duration, and a perturbed window
    beside baselines of the registered duration breaks the permutation null's exchangeability:
    at ×0.5 a null rejected at p < 0.05 in 14% of draws, and at ×1.5 in 2% (review,
    ``supervised/`` chunk 1, I1). Nothing checked it, and every test factory did it.
    """
    if not event_windows:
        raise ValueError("event_windows must contain at least one window")
    durations = {w.duration_seconds for w in event_windows}
    if len(durations) != 1:
        raise ValueError(
            f"all event windows must share a duration; got durations={sorted(durations)}"
        )
    T_seconds = next(iter(durations))
    stale = sorted({w.duration_seconds for w in baseline_windows} - durations)
    if stale:
        raise ValueError(
            f"baselines of {stale} s beside event windows of {T_seconds} s: a window's "
            "baselines are matched at its own duration"
        )
    if len({w.out_of_bound_excluded for w in (*event_windows, *baseline_windows)}) != 1:
        raise ValueError("event and baseline windows mix §8's out-of-bound arms")
    # §4.2's egg exclusion is read wherever Phases 3–5 read a window (amendment 2026-11-05, third
    # entry), so every window is read under one rule: a baseline built with `frozenset()`, Study
    # 2's opt-out, carried an unsynchronised egg into the contrast (``supervised/`` chunk 1, S5).
    if len({w.excluded_eggs for w in (*event_windows, *baseline_windows)}) != 1:
        raise ValueError("event and baseline windows are read under different egg exclusions")

    if sub_window_tau is None:
        # Whole-window (m = 1) construction — the §5.1 descriptive echo.
        return _run_test_a_unchecked_window_size(
            [w.network_path() for w in event_windows],
            [w.network_path() for w in baseline_windows],
            depth=depth,
            T_seconds=T_seconds,
            c_phi=c_phi,
            kernel=kernel,
            B=B,
            seed=seed,
        )

    # §5.1 sub-path expected-signature construction (amendment 2026-07-11):
    # each perturbed window's feature is rebuilt at τ_s from its re-sliced
    # network z-series, so window-fragility is probed on the confirmatory
    # feature itself.
    return run_test_a_on_features(
        stack_window_features(event_windows, tau=sub_window_tau, depth=depth),
        stack_window_features(baseline_windows, tau=sub_window_tau, depth=depth),
        depth=depth,
        T_seconds=T_seconds,
        c_phi=c_phi,
        kernel=kernel,
        B=B,
        seed=seed,
        # run_test_d has already applied the floor to this same B; passing the caller's
        # reason through stops the inner entry point re-raising on a legitimately
        # sub-floor Test D run. Not a second opt-out: it is the same decision, once.
        exploratory_reason=exploratory_reason,
    )


#: What Test D's unperturbed run must share with the headline Test A it reproduces.
_HEADLINE_FIELDS: Final[tuple[str, ...]] = (
    "mmd_squared",
    "p_value",
    "B",
    "depth",
    "T_seconds",
    "c_phi",
    "kernel",
    "n_event_paths",
    "n_baseline_paths",
)


def _require_headline(unperturbed: TestAResult, headline: TestAResult) -> None:
    """Refuse an unperturbed run that is not the headline Test A §7.2 zones.

    §6.4 perturbs "the Test A result", and the curve is reported about it. Recomputed here, the run is
    that result only if the factory returns each registered window's baselines in the order the
    headline stacked them, at the headline's seed: the same baselines in another order gave the
    same statistic and p = 0.0420 against 0.0539, across the 0.05 cut, and a factory drawing at
    random, as §4.5's "drawn at random" invites, a different set (review, ``supervised/`` chunk 1,
    S2). Nothing stated that contract, so it is checked.
    """
    differs = [f for f in _HEADLINE_FIELDS if getattr(unperturbed, f) != getattr(headline, f)]
    if differs:
        raise ValueError(
            f"Test D's unperturbed run is not the headline Test A: {differs} differ; the factory "
            "must return each registered window's headline baselines, in the headline's order, "
            "and the seed must be the headline's"
        )


def run_test_d(
    event_windows: Sequence[Window],
    baseline_windows_factory: Callable[[Window], Sequence[Window]] | None,
    *,
    baseline_factory_for: Callable[[str | None], Callable[[Window], Sequence[Window]]]
    | None = None,
    headline: TestAResult,
    depth: int,
    c_phi: float,
    B: int,
    seed: int | None = None,
    exploratory_reason: str | None = None,
    sub_window_tau: int | None = SUBPATH_TAU_HEADLINE,
) -> TestDResult:
    """Run Test D (window-robustness perturbation analysis).

    Parameters
    ----------
    event_windows
        Sequence of registered event ``Window`` objects. All must
        share a common duration and must have ``parquet_dir``
        populated (i.e. built via :func:`gcpsig.paths.window.build_window`,
        which Test D depends on for re-slicing under perturbations).
    baseline_windows_factory
        Callable taking one ``Window`` (an event window, possibly
        perturbed) and returning a sequence of matched baseline
        ``Window`` objects per the §4.5 matching criteria, at that window's own duration. It is
        always given the primary analysis's window, so §4.5 reads the primary's cells in both §8
        arms, and on the exclusion arm Test D removes the out-of-bound trials from the baselines
        it returns (amendment 2026-11-11, third entry). A baseline of another duration, arm or
        §4.2 egg exclusion, or reading a §4.3 set its event's registered window does not (second
        entry), is refused, and so is one with no complete sub-path at ``sub_window_tau``, which
        §4.5 passes over as it does a candidate failing a criterion (fourth entry). For a
        registered window it must return the headline's baselines in
        the headline's order, which ``headline`` checks. Called
        once per registered event and once per admitted-so-far perturbed window (after §4.3
        and §4.2), so the factory is expected to be cheap or memoised by the caller. An empty
        return for a registered window is refused; for a perturbed window it leaves that event
        out of that perturbation.
        ``None`` when ``baseline_factory_for`` is given instead.
    baseline_factory_for
        One factory per contrast, in place of ``baseline_windows_factory``: called once with
        ``None`` before the registered windows are matched, and once with each perturbation's
        label (``"start+60s"``, ...) before that perturbation's windows are. Each perturbation is
        its own contrast, so its baselines are drawn from a pool of its own, in which none of them
        shares a second (§4.5; amendment 2026-11-14). A single factory cannot tell the contrasts
        apart from the windows alone: one event's shifted window can coincide with another's
        registered one. Exactly one of the two is given.
    depth
        Truncation depth ``L``. Must lie in
        ``LOCKED_DEPTHS = {4, 5, 6}``. Pre-reg §6.4 specifies
        ``L = 5`` for the headline run, but Test D supports any
        locked depth so unit tests can use ``L = 4`` for speed.
    c_phi
        φ-scaling parameter (the same value Test A used to produce
        the unperturbed headline result).
    B
        Permutation count, identical at every perturbation.
        Production runs use ``gcpsig.mmd.B_PREREG = 10_000``.
    headline
        The headline Test A result §7.2 zones, on these event windows. The unperturbed run is
        recomputed and must reproduce it field for field (statistic, p, B, depth, T, c, kernel,
        sample sizes), or the run is refused: the result §6.4 perturbs is then the one §7.2
        zones, whatever the factory does (``supervised/`` chunk 1, S2).
    seed
        Optional integer seed: the headline Test A's. The unperturbed run uses it as a direct
        :func:`gcpsig.supervised.test_a.run_test_a_on_features` call does, so at the headline's
        seed it reproduces the headline's p exactly. The 12 perturbations take child seeds
        derived deterministically from it.
        ``None`` defers every run's seeding to the harness default per
        :func:`gcpsig.mmd.permutation_test`, which is keyed on ``RNG_SEED``.
    sub_window_tau
        §5.1 sub-path scale τ_s (amendment 2026-07-11). Default
        ``SUBPATH_TAU_HEADLINE = 3`` — the confirmatory construction,
        each perturbed window's feature rebuilt from its re-sliced
        network z-series. ``None`` selects the retired whole-window
        (m = 1) construction (the descriptive echo).

    Returns
    -------
    TestDResult

    Raises
    ------
    ValueError
        If ``event_windows`` is empty or does not share one duration, if the unperturbed run does
        not reproduce ``headline``, if the factory matches no
        baseline to a registered window, or returns one of another duration, §8 arm or §4.2 egg
        exclusion, or if a perturbation admits fewer than two events, the
        fewest the unbiased MMD² compares (a perturbation admitting none has no contrast).
    gcpsig.paths.features.NoCompleteSubpathError
        A :class:`ValueError`: a registered event window, a baseline, or on §8's arm an admitted
        window, has no complete sub-path at ``sub_window_tau``, so no feature.

    Notes
    -----
    Test D uses the **linear** kernel only, per pre-registration
    §6.4 ("at the same depth L = 5 and kernel (linear)"). RBF
    is reported as a Test A robustness check at the unperturbed
    window only; window-fragility is a separate concern from
    kernel-choice fragility.
    """
    require_prereg_permutations(
        B, context="Test D — window-robustness verdict", exploratory_reason=exploratory_reason
    )
    if not event_windows:
        raise ValueError("event_windows must contain at least one window")
    if (baseline_windows_factory is None) == (baseline_factory_for is None):
        raise ValueError("give exactly one of baseline_windows_factory and baseline_factory_for")

    def factory(label: str | None) -> Callable[[Window], Sequence[Window]]:
        # One factory per contrast: the registered windows (None) and each perturbation. §4.5
        # matches each contrast's baselines so that no two of them share a second (amendment
        # 2026-11-14), so each perturbation draws from a pool of its own.
        if baseline_factory_for is not None:
            return baseline_factory_for(label)
        assert baseline_windows_factory is not None
        return baseline_windows_factory

    kernel: KernelName = "linear"

    # The unperturbed run is the headline Test A's own: §6.4 compares each perturbation with "the
    # Test A result", and §7.2 zones that run. So it takes ``seed`` itself, as a direct Test A call
    # does, and at the same seed it is that run's p, not a second draw that can straddle a band
    # cut-off the headline does not (review, ``supervised/`` chunk 1, K2: it took a spawned child,
    # 0.4239 against the headline's 0.4364 at RNG_SEED in the review's probe, 12 events against 12,
    # B = 400). The perturbations take children spawned
    # from ``seed``, built up-front so the loop is deterministic. Child 0 is still spawned, and
    # unused, so each perturbation's stream is the one it drew before.
    perturbation_seeds: dict[str, int | None]
    if seed is None:
        perturbation_seeds = dict.fromkeys(_PERTURBATIONS)
    else:
        import numpy as np

        ss = np.random.SeedSequence(seed)
        children = ss.spawn(1 + len(_PERTURBATIONS))
        perturbation_seeds = {
            label: int(child.generate_state(1, dtype=np.uint32)[0])
            for label, child in zip(_PERTURBATIONS.keys(), children[1:], strict=True)
        }

    unperturbed_result = _run_one_test_a(
        event_windows,
        _match_registered(event_windows, factory(None)),
        depth=depth,
        c_phi=c_phi,
        kernel=kernel,
        B=B,
        seed=seed,
        sub_window_tau=sub_window_tau,
        exploratory_reason=exploratory_reason,
    )
    _require_headline(unperturbed_result, headline)

    perturbation_results: dict[str, TestAResult] = {}
    excluded_events: dict[str, dict[int, ExclusionReason]] = {}
    baseline_counts: dict[str, dict[int, int]] = {}
    for label, (kind, magnitude) in _PERTURBATIONS.items():
        admitted, baselines, excluded_events[label], baseline_counts[label] = _admit_perturbed(
            event_windows, factory(label), kind, magnitude, sub_window_tau
        )
        # A perturbation that admits no event has no contrast to run, as a headline with no
        # admitted event has none (amendment 2026-11-10, second entry): _run_one_test_a refuses
        # the empty set, and the run stops. A guard here was redundant (its revert check survived).
        perturbation_results[label] = _run_one_test_a(
            admitted,
            baselines,
            depth=depth,
            c_phi=c_phi,
            kernel=kernel,
            B=B,
            seed=perturbation_seeds[label],
            sub_window_tau=sub_window_tau,
            exploratory_reason=exploratory_reason,
        )

    band_unperturbed = _p_value_band(unperturbed_result.p_value)
    consistency: dict[str, bool] = {
        label: _p_value_band(res.p_value) == band_unperturbed
        for label, res in perturbation_results.items()
    }
    is_robust = window_robust({label: res.p_value for label, res in perturbation_results.items()})

    return TestDResult(
        unperturbed_result=unperturbed_result,
        perturbation_results=perturbation_results,
        band_unperturbed=band_unperturbed,
        band_consistency=consistency,
        is_robust=is_robust,
        depth=depth,
        c_phi=c_phi,
        B=B,
        n_event_windows=len(event_windows),
        excluded_events=excluded_events,
        baseline_counts=baseline_counts,
    )
