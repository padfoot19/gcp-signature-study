r"""§6.8.6's genuineness gate on the archive, for the rule that carries Test A.

The gate reads the carrying reading (§6.8.6, amendment 2026-11-25): the central window's headline
statistic when the central rule carries, the carrying half of the second window rule's statistic
when that rule does. Each leave-out re-runs the identical Phase-3 pipeline on the reduced event or
egg set; :func:`gcpsig.controls.genuineness.genuineness_gate` decides.

- **The central rule** (:func:`central_gate`). Each leave-out goes back to the plan's events at the
  headline T, drops its events or its egg, re-admits (§4.2, §5.1) and re-matches (§4.5) them on a
  stream of its own, as Test D's perturbations do, rebuilds the contrast and reads the headline
  statistic. An egg's leave-out reads an index and windows without it.
- **The period rule** (:func:`period_gate_on_archive`). Its shadows are fixed weeks, so an event
  leave-out drops the events' blocks (:mod:`gcpsig.controls.period_gate`); an egg's leave-out
  rebuilds the blocks without the egg, weeks and positions re-read.

**Shares and counts** (amendment 2026-11-26). An egg's measured share is its share of the event
windows' valid cells (for the period rule, of the kept event tiles'); an event subset's share is
its share of the events. The period rule's active-egg-count tertiles read each event's mean active
eggs over its kept tiles, and its §6.9.4 metrics are the mean of its kept tiles' (the tiles are of
one length, so the mean is the pooled reading).

**Cost.** The central gate re-matches the contrast once a leave-out, about 90 on the main set's
roster (each egg, sixteen years, the decile, six tertiles and the sliver), each one contrast at
T = 900, about as costly as the headline contrast's own matching. ``docs/phase3_diagnostics.md``
2026-11-14 priced that at about 6.3 core-hours (451 windows at about 50 s); its 107 core-hours is
the whole run's matching, about 7,700 windows in 17 contrasts, which this note quoted for one
leave-out until round 1 (C2). Since the matcher reads only a window's own bytes (2026-12-06), a
T = 900 contrast of 465 events matches in about 11 minutes, so the gate's matching is about
90 × 0.2 ≈ 17 core-hours, against about 570 on the older price; each leave-out also rebuilds its
contrast's features. The period gate rebuilds its tiles once an egg.

References
----------
- ``docs/pre_registration.md`` §6.8.6, §5.3, §4.5, §6.9.4.
- ``docs/amendments.md`` 2026-11-25 and 2026-11-26.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt

from gcpsig.acquisition.registry import EventRegistry
from gcpsig.alternatives.timing_archive import data_handling_feature, from_window
from gcpsig.controls.genuineness import (
    GenuinenessReport,
    SubsetFamily,
    SubsetResult,
    genuineness_gate,
    integrity_subsets,
    leverage_decile,
)
from gcpsig.controls.period_gate import count_tertiles, period_gate
from gcpsig.eventset.admission import admit_windows
from gcpsig.eventset.epochs import RosterEpochs
from gcpsig.eventset.index import ArchiveIndex
from gcpsig.eventset.matching import MatchedWindow, match_contrast
from gcpsig.eventset.plan import LOCKED_DURATIONS, PlannedWindow, plan_event_windows
from gcpsig.mmd import linear_mmd_squared
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE, phi_weight
from gcpsig.paths.window import build_window, centred_window_start
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised.phase3.features import ContrastFeatures, contrast_features
from gcpsig.supervised.phase3.period import PERIOD_DEPTH, PeriodBlocks, prepare_period_blocks
from gcpsig.supervised.phase3.run import HEADLINE_DEPTH, HEADLINE_T, Phase3Config

#: The gate's matching streams' tag beside ``RNG_SEED``; leave-out k draws from
#: ``SeedSequence(root_seed, spawn_key=(GATE_STREAM, k))``. The tag is SHARED with
#: :data:`gcpsig.supervised.phase3.reports.SIGNED_SHIFT_STREAM`, whose one stream is the
#: length-1 key ``(7301,)``: distinct from every ``(7301, k)`` here, but only while nothing calls
#: ``.spawn()`` on that sequence, whose children would be exactly these streams. Do not spawn from
#: it; a new stream takes a new tag.
GATE_STREAM: Final[int] = 7_301

Span = tuple[datetime, int]


def gate_rng(config: Phase3Config, leave_out: int) -> np.random.Generator:
    """Return one leave-out's matching stream (:data:`GATE_STREAM`)."""
    return np.random.default_rng(
        np.random.SeedSequence(config.root_seed, spawn_key=(GATE_STREAM, leave_out))
    )


def effect_size(contrast: ContrastFeatures, c_phi: float) -> float:
    """Return the headline statistic: the unbiased linear MMD² at L = 5 on φ-weighted features."""
    events, baselines = contrast.at_depth(HEADLINE_DEPTH)
    return linear_mmd_squared(
        phi_weight(events, c=c_phi, depth=HEADLINE_DEPTH),
        phi_weight(baselines, c=c_phi, depth=HEADLINE_DEPTH),
    )


def cell_share(index: ArchiveIndex, egg: int, spans: Sequence[Span]) -> float:
    """Return an egg's share of the valid cells of ``spans`` (amendment 2026-11-26)."""
    full = sum(index.window(s, d).valid_cells for s, d in spans)
    if full == 0:
        return 0.0
    without = index.without_egg(egg)
    return float((full - sum(without.window(s, d).valid_cells for s, d in spans)) / full)


def integrity_metrics(processed_dir: Path, spans: Sequence[Span]) -> npt.NDArray[np.float64]:
    """Return the mean over the spans of §6.9.4's three metrics, each span read as its own window.

    The metrics are the missing-trial rate, the out-of-bound rate and active-set churn.
    """
    rows = [data_handling_feature(from_window(build_window(processed_dir, s, d))) for s, d in spans]
    return np.asarray(np.asarray(rows, dtype=np.float64).mean(axis=0), dtype=np.float64)


def mean_active_eggs(index: ArchiveIndex, spans: Sequence[Span]) -> float:
    """Return the mean active-egg count over the spans: a period event's count (2026-11-26)."""
    return float(np.mean([len(index.window(s, d).active_egg_ids) for s, d in spans]))


def _eggs(index: ArchiveIndex, spans: Sequence[Span]) -> list[int]:
    return sorted({egg for s, d in spans for egg in index.window(s, d).active_egg_ids})


def central_gate(
    processed_dir: Path | str,
    registry: EventRegistry,
    headline_matched: Sequence[tuple[PlannedWindow, MatchedWindow]],
    headline: ContrastFeatures,
    active_eggs: Mapping[int, int],
    config: Phase3Config,
    *,
    index: ArchiveIndex,
    first_day: date,
    last_day: date,
    sample_set: str = "main",
    era_epochs: RosterEpochs | None = None,
) -> GenuinenessReport:
    """Run §6.8.6's gate on the central rule's headline contrast, each leave-out re-run.

    ``headline_matched`` and ``headline`` are the headline contrast's windows with their matches
    and its features, and ``active_eggs`` each headline event's active-egg count, as
    :func:`gcpsig.supervised.phase3.driver.prepare_phase3` builds them. ``era_epochs`` are
    §7.8-D2's frozen epochs when the era check adopted the era-augmented match, which each
    leave-out's re-match reads as the headline's did.

    Raises
    ------
    ValueError
        As :func:`gcpsig.controls.genuineness.genuineness_gate` refuses a roster.
    """
    directory = Path(processed_dir)
    tau = SUBPATH_TAU_HEADLINE
    plan = plan_event_windows(registry, durations=LOCKED_DURATIONS)
    planned = list(plan.of(sample_set, HEADLINE_T))  # type: ignore[arg-type]
    matched = list(headline_matched)
    spans = [(p.t_start, HEADLINE_T) for p, _ in matched]
    ids = [p.event_id for p, _ in matched]
    n = len(ids)
    leave_outs = 0

    def rerun(drop_events: frozenset[int], egg: int | None) -> float:
        nonlocal leave_outs
        leave_outs += 1
        reduced = index if egg is None else index.without_egg(egg)
        excluded = reduced.excluded_eggs
        windows: list[PlannedWindow] = [p for p in planned if p.event_id not in drop_events]
        admitted = admit_windows(windows, reduced, tau=tau)
        matches = match_contrast(
            [(w.t_start, HEADLINE_T) for w in admitted.formal],
            tau=tau,
            index=reduced,
            first_day=first_day,
            last_day=last_day,
            registry=registry,
            rng=gate_rng(config, leave_outs),
            epochs=era_epochs,
        )
        kept = [(w, m) for w, m in zip(admitted.formal, matches, strict=True) if m.baselines]
        if len(kept) < 2:
            # No statistic on fewer than two events: nothing is left of the effect. Such a
            # leave-out holds over a half of the events, so it cannot trigger; it is reported.
            return 0.0
        return effect_size(
            contrast_features(directory, kept, tau=tau, excluded_eggs=excluded), config.c_phi
        )

    rows: list[SubsetResult] = []

    def events_out(family: SubsetFamily, name: str, rows_out: npt.NDArray[np.int64]) -> None:
        dropped = frozenset(ids[int(i)] for i in rows_out)
        rows.append(SubsetResult(family, name, float(rows_out.size / n), rerun(dropped, None)))

    eggs = _eggs(index, spans)
    for egg in eggs:
        rows.append(
            SubsetResult(
                SubsetFamily.SINGLE_EGG,
                f"egg-{egg}",
                cell_share(index, egg, spans),
                rerun(frozenset(), egg),
            )
        )
    years = np.asarray([p.t_start.year for p, _ in matched], dtype=np.int64)
    year_names = [f"year-{int(y)}" for y in np.unique(years)]
    for year, name in zip(np.unique(years), year_names, strict=True):
        events_out(SubsetFamily.CALENDAR_YEAR, name, np.flatnonzero(years == year).astype(np.int64))
    events, baselines = headline.at_depth(HEADLINE_DEPTH)
    decile = leverage_decile(
        phi_weight(events, c=config.c_phi, depth=HEADLINE_DEPTH),
        phi_weight(baselines, c=config.c_phi, depth=HEADLINE_DEPTH),
    )
    events_out(SubsetFamily.LEVERAGE_DECILE, "leverage-decile", decile)
    counts = [active_eggs[i] for i in ids]
    for i, part in enumerate(count_tertiles(counts), 1):
        events_out(SubsetFamily.COUNT_TERTILE, f"count-tertile-{i}", part)
    metrics = np.asarray([integrity_metrics(directory, [span]) for span in spans])
    tertiles, sliver = integrity_subsets(metrics)
    for i, part in enumerate(tertiles, 1):
        events_out(SubsetFamily.INTEGRITY_TERTILE, f"integrity-tertile-{i}", part)
    events_out(SubsetFamily.INTEGRITY_SLIVER, "integrity-sliver", sliver)
    return genuineness_gate(
        tuple(rows),
        es_full=effect_size(headline, config.c_phi),
        es_floor=config.effect_threshold,
        eggs=[f"egg-{egg}" for egg in eggs],
        years=year_names,
    )


def _kept_event_spans(blocks: PeriodBlocks, b: int) -> list[Span]:
    return [
        (t, pr.TILE_SECONDS)
        for t, k in zip(blocks.tile_starts[b], blocks.kept[b], strict=True)
        if k
    ]


def period_event_years(registry: EventRegistry, event_ids: Sequence[int]) -> list[int]:
    """Return each event's calendar year as the period gate reads it, in the order given.

    The year the event's central 900-s window starts (§5.3: :func:`gcpsig.paths.window.
    centred_window_start` on its registered windows). :func:`period_gate_on_archive` reads it of
    the blocks' events, and §6.8.6's period arm of the floors' (amendment 2026-12-08,
    twenty-ninth entry).

    Raises
    ------
    KeyError
        If an event is not in ``registry``.
    """
    by_id = {e.id: e for e in registry.events}
    return [centred_window_start(by_id[e].windows, HEADLINE_T).year for e in event_ids]


def period_gate_on_archive(
    processed_dir: Path | str,
    registry: EventRegistry,
    blocks: PeriodBlocks,
    half: pr.Half,
    config: Phase3Config,
    *,
    index: ArchiveIndex,
    first_day: date,
    last_day: date,
) -> GenuinenessReport:
    """Run §6.8.6's gate on the carrying half of the second window rule, each egg's blocks rebuilt.

    Raises
    ------
    ValueError
        As :func:`gcpsig.controls.period_gate.period_gate` refuses its inputs.
    """
    directory = Path(processed_dir)
    n = len(blocks.event_ids)
    spans = [_kept_event_spans(blocks, b) for b in range(n)]
    every = [s for event in spans for s in event]
    years = period_event_years(registry, blocks.event_ids)
    active = [mean_active_eggs(index, event) for event in spans]
    integrity = np.asarray([integrity_metrics(directory, event) for event in spans])
    without: dict[str, tuple[pr.BlockSums, float]] = {}
    for egg in _eggs(index, every):
        reduced = index.without_egg(egg)
        rebuilt = prepare_period_blocks(
            directory,
            registry,
            blocks.event_ids,
            index=reduced,
            first_day=first_day,
            last_day=last_day,
            tau=SUBPATH_TAU_HEADLINE,
            excluded_eggs=reduced.excluded_eggs,
        )
        without[f"egg-{egg}"] = (
            rebuilt.sums.at_c(config.c_phi, depth=PERIOD_DEPTH),
            cell_share(index, egg, every),
        )
    return period_gate(
        blocks.sums.at_c(config.c_phi, depth=PERIOD_DEPTH),
        half,
        depth=PERIOD_DEPTH,
        floor=config.period_floor(half),
        years=years,
        active_eggs=active,
        integrity=integrity,
        without_egg=without,
    )
