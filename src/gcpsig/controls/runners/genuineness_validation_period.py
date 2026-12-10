r"""§6.8.6's gate-validation, its period arm: the gate read on a rejection the period rule carries.

Implements amendment 2026-11-30 (third entry), §6.8.6's "**The period arm**". The central arm
(:mod:`gcpsig.controls.runners.genuineness_validation`) validates the gate on the central window's
statistic; this validates it where a rejection §5.3's second window rule carries is read: the
carrying half's statistic against that half's own §9.2 floor, subsets as sets of events, an egg
removed from every tile of every schedule (§6.8.6, "A rejection the period rule carries").

**The geometry** is the period floors' (§9.2, as amendment 2026-12-08, twenty-ninth entry, reads
it): "the main-set events the archive's period rule reads, five shadow schedules, N_cal and the
locked c", read through the archive's code (:func:`~gcpsig.controls.runners.period_floors.
registry_read_once_tiles`). Until that entry was built it was the main calendar's; the dated pilot
still reads the calendar. Each replicate draws every event's tiles and its five
shadows' as :mod:`gcpsig.controls.runners.period_floors` draws a set (:func:`~gcpsig.controls.
runners.period_floors.event_tiles`, :func:`~gcpsig.controls.runners.period_floors.draw_seconds`,
:func:`~gcpsig.controls.runners.period_floors.tile_features`), and reads them through production's
period rule (:func:`gcpsig.supervised.period_rule.run_period_test`) and gate
(:func:`gcpsig.controls.period_gate.period_gate`, what
:func:`gcpsig.supervised.phase3.gate.period_gate_on_archive` composes on the archive).

**The two halves**, the shadows null in both:

- *uniform*: generator (ii) at 2ρ_w(N, S_e) a second over each event's registered seconds
  (:func:`~gcpsig.controls.runners.period_floors.injection_profile`'s spread at twice ρ_w). It
  holds when the gate survives.
- *carrier*: a 0.1-SD mean shift on one egg (:data:`~gcpsig.controls.genuineness_control.
  CARRIER_EGG`) over every second of every event tile, drawn by generator (i)'s construction (the
  floors' push, a binomial at 0.5 + 0.1·√50/200) on that egg and at its null on the others. It
  holds when the gate triggers on that egg and no other egg's removal leaves under a third
  (:func:`~gcpsig.controls.genuineness_control.carrier_triggered`).

**Which half the gate reads.** Each replicate's gate is read on the half that carries §5.3's pair
at B = 10,000, with no combination against the central rule: the half with the smaller p, the
sign-keeping half on a tie, its statistic against its own floor.

**What the gate reads beside the statistic**, as production builds it on the archive: each event's
calendar year, the year its central 900-s window starts (:func:`registry_event_years`); each
event's mean active eggs over its kept tiles, N here, so the count tertiles take the events in
order; and each egg's measured share of the kept event tiles' valid cells, 1/N where every egg
reports in every second (amendment 2026-11-26). The §6.9.4 metrics of a synthetic tile all tie,
which would leave the sliver empty, so as in the central arm they are drawn independently of the
effect, uniform on the replicate's own stream, as a uniform effect's are of them.

**The count** is the two-stage count both arms read
(:func:`~gcpsig.controls.runners.genuineness_validation.read_half`): 200 replicates a half, passing
at 197 or more and failing at 181 or fewer, otherwise run on to 1,900 and passing at 1,805 or more.
"Runs on to 1,900" counts 1,900 in all, the first 200 among them (the owner's clarification of
2026-12-03, which §6.8.6's text owes at its next amendment): the second stage draws replicates 200
to 1,899.

**The task table.** A replicate costs about 13 to 20 core-hours (the egg removals recompute every
tile of every schedule thirty-one times), so the run is one replicate a task: task k is replicate
``k mod 1,900`` of half ``HALVES[k // 1,900]``. The first stage is replicates 0 to 199 of each half;
a half's second stage, replicates 200 to 1,899, is due only once its first stage lies between the
cuts (:func:`due_tasks`).

**Streams.** Every draw descends from ``SeedSequence(RNG_SEED, spawn_key=(STREAM, half, r))``,
:data:`STREAM` = 6,861, a tag no other module or dated measurement uses.

**The dated pilot** (the owner's decision of 2026-12-03; ``docs/preregistration_design_notes.md``
2026-12-03). Before R, the same construction is run on a small task table, two replicates a half
(:data:`MEASUREMENT_TASKS`), to measure Atlas's time and memory a task and to check that a
replicate runs end to end and that the gate's audit reads its record. It is a dated measurement:
its plan is at :data:`MEASUREMENT_SEED`, fixed here before any replicate, so its draws descend from
that seed where the lock-in run's descend from ``RNG_SEED``, and it draws none of the lock-in
run's streams. Its summary (:func:`summarise_pilot`) is written under :data:`MEASUREMENT_ID`, never
:data:`CONTROL_ID`: placed among the verdicts, the lock-in gate refuses it as a control it does not
know, and relabelled as the arm's verdict, its echo's seed is refused. Two replicates a half learn
no pass rate; the pilot gates nothing.

**Departures, stated.**

- The carrier's draw is generator (i)'s binomial at a shifted rate, the construction §6.8.6 names
  and the floors' push uses; the central arm adds 0.1 to the carrier's z on a binomial null. The
  two have the same mean shift; the binomial's variance is smaller by a part in 2·10⁴. The owner
  kept this construction on 2026-12-03.
- An event's tiles are those the read-once pass keeps (amendment 2026-12-09, seventh entry), and
each is read:
  synthetic tiles have every second and every egg, so no position fails §4.2's null bar or §5.1's
  complete sub-path.
- The events are the ones the period rule reads, as the floors read them: the caller passes the
  tiles :func:`~gcpsig.controls.runners.period_floors.registry_read_once_tiles` keeps (on the
  pinned registry snapshot 414 of the 467, 17,958 tiles; #223 has fewer than five admissible
  weeks, and the read-once pass empties 52). The verdict records their count, the registry's
  digest and what is left, and the gate reads all three against the floors' verdict, so the arm
  and the floors cannot read two event sets. (On the calendar, read before amendment 2026-12-08,
  twenty-ninth entry, and by the dated pilot: 414 of 465, the read-once pass emptying 50.)
- The years are production's (:func:`registry_event_years`, the year each event's central 900-s
  window starts), and a year holding more than 10% of the events can never trigger: on the pinned
  registry 2011 holds 43 of the 414, 0.104, as on the calendar (47 of 464, 0.101, before
  amendment 2026-12-09, seventh entry), so its removal is run and
  reported in every replicate and cannot trigger, as in production's gate on the archive. The
  owner chose on 2026-12-03 to disclose this, not change it: the verdict lists each subset the
  cap excludes, computed from the years (:func:`cap_excluded`), and the gate's audit reads the
  list again from the verdict's years.

References
----------
- ``docs/pre_registration.md`` §6.8.6 (the gate-validation paragraph; "A rejection the period rule
  carries"), §5.3, §9.2 (the period readings' floors), §10 (the §6.8.6 row), Appendix A.
- ``docs/amendments.md`` 2026-11-25; 2026-11-26 (first entry); 2026-11-30 (first and third
  entries).
- ``docs/commitment_registry.yaml`` ``s1-genuineness-gate-validation-period``.
"""

from __future__ import annotations

import json
import math
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import timedelta
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.acquisition.registry import EventRegistry
from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.config import RNG_SEED
from gcpsig.controls.genuineness import (
    ADMISSIBLE_SHARE,
    ATTENUATION_CUT,
    N_INTEGRITY_METRICS,
    GateVerdict,
    GenuinenessReport,
    SubsetFamily,
    SubsetResult,
    genuineness_gate,
)
from gcpsig.controls.genuineness_control import CARRIER_EGG, carrier_triggered, egg_name
from gcpsig.controls.period_gate import period_gate
from gcpsig.controls.runners import period_floors as pf
from gcpsig.controls.runners._verdict import cost_of
from gcpsig.controls.runners.genuineness_validation import (
    CARRIER_DELTA_SIGMA,
    TWO_STAGE,
    UNIFORM_RHO_MULTIPLE,
    HalfReading,
    TwoStageCount,
    read_half,
    two_stage_reading,
)
from gcpsig.mmd.permutation import B_PREREG
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.paths.polynomial_feature import (
    FEATURE_FORM_FIELDS,
    FEATURE_FORM_IISIGNATURE,
    FEATURE_FORM_POLYNOMIAL,
    feature_form_echo,
    require_feature_form,
)
from gcpsig.paths.signature import LOCKED_PHI_C_GRID
from gcpsig.paths.window import centred_window_start
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised.phase3.gate import period_event_years
from gcpsig.supervised.phase3.period import PERIOD_DEPTH
from gcpsig.supervised.phase3.run import HEADLINE_T

F32 = npt.NDArray[np.float32]

#: The lock-in verdict's control id: §10's §6.8.6 row, its period arm.
CONTROL_ID: Final[str] = "§6.8.6 (period)"
#: The verdict's file name under the run's directory.
VERDICT_FILE: Final[str] = "genuineness_validation_period.json"
#: The run's seed stream beside ``RNG_SEED``, used by no other module or dated measurement.
STREAM: Final[int] = 6_861
#: The two halves, in task-table order.
HALVES: Final[tuple[str, str]] = ("uniform", "carrier")
DEPTH: Final[int] = PERIOD_DEPTH
TAU: Final[int] = SUBPATH_TAU_HEADLINE
TILE: Final[int] = pr.TILE_SECONDS
#: Every field a replicate's record carries.
RECORD_FIELDS: Final[tuple[str, ...]] = (
    "half",
    "replicate",
    "p_keep",
    "p_flip",
    "p_pair",
    "carrying_half",
    "statistic_keep",
    "statistic_flip",
    "es_full",
    "es_floor",
    "verdict",
    "triggering_subset",
    "subsets",
    "held",
    # The form the replicate's §5.1 features were computed in and the map's digest (amendment
    # 2026-12-10, sixth entry); the composition refuses a record not in the plan's form.
    "feature_form",
    "feature_digest",
)

#: The form this harness computes its tiles' §5.1 feature in (amendment 2026-12-10, sixth entry):
#: the exact polynomial form, since its trials are drawn in memory. A harness whose check against
#: iisignature fails computes it through iisignature, and this is where that is set.
DEFAULT_FEATURE_FORM: Final[str] = FEATURE_FORM_POLYNOMIAL


# ---------------------------------------------------------------------------
# The plan
# ---------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class PeriodValidationPlan:
    """What a run reads at: the floors, c, N and events §9 sets, and the registered rest.

    Parameters
    ----------
    floor_keep, floor_flip
        §9.2's sign-keeping and sign-flipping halves' floors, as the period floors' verdict
        records them.
    c_phi, n_eggs
        The locked c and N_cal, as the period floors' verdict read them.
    m_events, registry_sha256, left
        The events the rule reads, the registry snapshot's digest they were read from, and the
        events the rule leaves to the central rule with why (on the pinned snapshot #223, fewer
        than five admissible weeks, and 52 the read-once pass empties), as the period floors'
        verdict records them (:func:`~gcpsig.controls.runners.period_floors.
        registry_read_once_tiles`; amendment 2026-12-08, twenty-ninth entry).
    calendar_sha256
        In place of ``registry_sha256``, the calendar's digest, for a plan on the calendar's
        events (:func:`~gcpsig.controls.runners.period_floors.read_once_tiles`): the dated pilot's
        and the [G-2] check's, made on the geometry before that entry. A plan states one of the
        two.
    """

    floor_keep: float
    floor_flip: float
    c_phi: float
    n_eggs: int
    m_events: int
    registry_sha256: str | None = None
    calendar_sha256: str | None = None
    left: dict[str, str] = field(default_factory=dict)
    uniform_multiple: float = UNIFORM_RHO_MULTIPLE
    carrier_delta_sigma: float = CARRIER_DELTA_SIGMA
    n_permutations: int = B_PREREG
    count: TwoStageCount = TWO_STAGE
    seed: int = RNG_SEED
    #: The form every replicate computes the §5.1 feature in (amendment 2026-12-10, sixth entry).
    feature_form: str = DEFAULT_FEATURE_FORM

    def __post_init__(self) -> None:
        """Refuse a plan no replicate could validate, before thousands of core-hours read it.

        Raises
        ------
        ValueError
            If a floor is not positive and finite, ``c_phi`` is off the locked grid, there are
            fewer than three events or two eggs, a magnitude is negative, the feature form is
            not one of the two, or the plan does not state exactly one of a registry's and a
            calendar's digest.
        """
        require_feature_form(self.feature_form)
        if (self.registry_sha256 is None) == (self.calendar_sha256 is None):
            raise ValueError("a plan states the registry's digest or the calendar's, one of them")
        for name in ("floor_keep", "floor_flip"):
            value = getattr(self, name)
            if not (isinstance(value, float) and math.isfinite(value) and value > 0.0):
                raise ValueError(f"{name} must be a positive finite float; got {value!r}")
        if self.c_phi not in LOCKED_PHI_C_GRID:
            raise ValueError(f"c_phi must be on the locked grid; got {self.c_phi}")
        if self.n_eggs < 2 or self.m_events < 3:
            raise ValueError(
                f"the gate needs 2 eggs and 3 events; got {self.n_eggs}, {self.m_events}"
            )
        if not (self.uniform_multiple >= 0.0 and self.carrier_delta_sigma >= 0.0):
            raise ValueError("a magnitude is non-negative")

    def floor(self, half: str) -> float:
        """Return the floor of the half that carries: §9.2's own for each half.

        Raises
        ------
        ValueError
            If ``half`` is neither ``"keep"`` nor ``"flip"``.
        """
        if half == "keep":
            return self.floor_keep
        if half == "flip":
            return self.floor_flip
        raise ValueError(f"a half is keep or flip; got {half!r}")


#: The echo every lock-in run makes at the registered construction; the gate audits a verdict's
#: echo against it (``aggregator.PREREGISTERED_DEFAULTS``). The floors, c, N and events are the
#: run's own and are read against the period floors' and event-set verdicts instead.
REGISTERED_ECHO: Final[dict[str, Any]] = {
    "seed": int(RNG_SEED),
    "stream": STREAM,
    "uniform_multiple": float(UNIFORM_RHO_MULTIPLE),
    "carrier_delta_sigma": float(CARRIER_DELTA_SIGMA),
    "carrier_egg": int(CARRIER_EGG),
    "n_permutations": int(B_PREREG),
    "count": asdict(TWO_STAGE),
    "depth": int(PERIOD_DEPTH),
    "sub_window_tau": int(SUBPATH_TAU_HEADLINE),
    "attenuation_cut": float(ATTENUATION_CUT),
    # The form and the map's digest every replicate's features were computed in (amendment
    # 2026-12-10, sixth entry): a verdict without them, or at another digest, is refused.
    **feature_form_echo(DEFAULT_FEATURE_FORM, tau=SUBPATH_TAU_HEADLINE),
}


def plan_echo(plan: PeriodValidationPlan) -> dict[str, Any]:
    """Return the verdict's echo of ``plan``: the plan, and the construction it ran."""
    return {
        **asdict(plan),
        "stream": STREAM,
        "carrier_egg": int(CARRIER_EGG),
        "depth": DEPTH,
        "sub_window_tau": TAU,
        "attenuation_cut": float(ATTENUATION_CUT),
        **feature_form_echo(plan.feature_form, tau=TAU),
    }


def plan_of(echo: Mapping[str, Any]) -> PeriodValidationPlan:
    """Return the plan an echo was made from.

    Raises
    ------
    KeyError, TypeError, ValueError
        If the echo lacks a field the plan needs, or holds one the plan refuses.
    """
    count = echo["count"]
    if not isinstance(count, Mapping):
        raise TypeError(f"the echo's count is not a mapping: {count!r}")
    return PeriodValidationPlan(
        floor_keep=echo["floor_keep"],
        floor_flip=echo["floor_flip"],
        c_phi=echo["c_phi"],
        n_eggs=echo["n_eggs"],
        m_events=echo["m_events"],
        # An echo written before amendment 2026-12-08 (twenty-ninth entry) was built states the
        # calendar's digest alone.
        registry_sha256=echo.get("registry_sha256"),
        calendar_sha256=echo.get("calendar_sha256"),
        left={str(k): str(v) for k, v in dict(echo["left"]).items()},
        uniform_multiple=echo["uniform_multiple"],
        carrier_delta_sigma=echo["carrier_delta_sigma"],
        n_permutations=echo["n_permutations"],
        count=TwoStageCount(**count),
        seed=echo["seed"],
        # An echo written before amendment 2026-12-10 (sixth entry) states no form; its features
        # went through iisignature. Its recomposition then states one, and does not match.
        feature_form=echo.get("feature_form", FEATURE_FORM_IISIGNATURE),
    )


# ---------------------------------------------------------------------------
# The events' years
# ---------------------------------------------------------------------------


def registry_event_years(
    registry: EventRegistry, events: Sequence[pf.EventTiles]
) -> tuple[int, ...]:
    """Return each event's calendar year as production's period gate reads it, in event order.

    Production's own (:func:`gcpsig.supervised.phase3.gate.period_event_years`, which
    :func:`~gcpsig.supervised.phase3.gate.period_gate_on_archive` reads): the year the event's
    central 900-s window starts, on its registered windows (§5.3). The years of the events the
    floors read (amendment 2026-12-08, twenty-ninth entry).

    Raises
    ------
    KeyError
        If an event is not in ``registry``.
    """
    return tuple(int(y) for y in period_event_years(registry, [t.event_id for t in events]))


def event_years(
    calendar: Sequence[EventWindow], events: Sequence[pf.EventTiles]
) -> tuple[int, ...]:
    """Return each event's calendar year as production's period gate reads it, in event order.

    The year the event's central 900-s window starts (§5.3;
    :func:`gcpsig.supervised.phase3.gate.period_gate_on_archive`), on the calendar's windows: the
    dated pilot's and the [G-2] check's, where the run reads :func:`registry_event_years`. A
    calendar window's end is exclusive and the registry's inclusive, as :func:`~gcpsig.controls.
    runners.period_floors.event_tiles` reads it.

    Raises
    ------
    KeyError
        If an event has no window in ``calendar``.
    """
    by_event: dict[int, list[tuple[Any, Any]]] = {}
    one = timedelta(seconds=1)
    for window in calendar:
        by_event.setdefault(window.event_id, []).append((window.start, window.end - one))
    return tuple(
        int(centred_window_start(sorted(by_event[tiles.event_id]), HEADLINE_T).year)
        for tiles in events
    )


def cap_excluded(
    years: Sequence[int], n_eggs: int, *, share_cap: float = ADMISSIBLE_SHARE
) -> list[dict[str, Any]]:
    """Return each subset whose share the calendar fixes and the cap keeps from triggering.

    A disclosure (the owner's decision of 2026-12-03). A calendar year's share is its events over
    the events, as production's period gate reads it (:func:`gcpsig.controls.period_gate.
    period_gate`), and an egg's is 1/N, every egg reporting in every second of a synthetic tile.
    A year or an egg over ``share_cap`` is run and reported in every replicate and can never
    trigger (:func:`gcpsig.controls.genuineness.excluded_by_share_cap`). On the pinned registry, as
    on the registered calendar, it is 2011 alone: 43 of 414 events, 0.104 (47 of 464, 0.101, on
    the calendar before amendment 2026-12-09 (seventh entry)'s read-once pass). The sliver is not
    listed: its share depends on each replicate's §6.9.4 draw, and is at most a tenth of a
    tertile, ⌊138/10⌋ = 13 of 414 events there
    (⌊155/10⌋ = 15 of 464 before amendment 2026-12-09 (seventh entry); the owner's decision of
    2026-12-08, item 21 (a); 16 under the rounding it replaced).

    Each entry is ``{"family", "name", "events", "of", "share"}``, years in calendar order and then
    eggs; ``events`` and ``of`` are the year's events and the events, or 1 and N for an egg.

    Raises
    ------
    ValueError
        If there is no event or fewer than one egg.
    """
    if not years or n_eggs < 1:
        raise ValueError(f"{len(years)} events and {n_eggs} eggs: nothing to share out")
    n = len(years)
    counts = Counter(int(y) for y in years)
    out: list[dict[str, Any]] = [
        {
            "family": SubsetFamily.CALENDAR_YEAR.value,
            "name": f"year-{year}",
            "events": counts[year],
            "of": n,
            "share": float(counts[year] / n),
        }
        for year in sorted(counts)
        if counts[year] / n > share_cap
    ]
    if 1.0 / n_eggs > share_cap:
        out.extend(
            {
                "family": SubsetFamily.SINGLE_EGG.value,
                "name": egg_name(egg),
                "events": 1,
                "of": n_eggs,
                "share": 1.0 / n_eggs,
            }
            for egg in range(n_eggs)
        )
    return out


# ---------------------------------------------------------------------------
# A replicate
# ---------------------------------------------------------------------------


def replicate_seed(plan: PeriodValidationPlan, half: str, replicate: int) -> np.random.SeedSequence:
    """Return one replicate's seed: the run's stream, its half and its index.

    Raises
    ------
    ValueError
        If ``half`` is not one of :data:`HALVES`, or ``replicate`` is negative.
    """
    if half not in HALVES or replicate < 0:
        raise ValueError(f"no replicate {replicate} of half {half!r}")
    return np.random.SeedSequence(plan.seed, spawn_key=(STREAM, HALVES.index(half), replicate))


def draw_schedule(
    half: str,
    tiles: pf.EventTiles,
    *,
    injected: bool,
    plan: PeriodValidationPlan,
    seed: np.random.SeedSequence,
) -> F32:
    """Draw one schedule's ``(tiles, 900, eggs)`` trial sums; ``injected`` marks the event's own.

    The uniform half's event schedule carries generator (ii) at ``uniform_multiple`` · ρ_w(N, S_e)
    on its registered seconds; the carrier half's carries the shift on :data:`CARRIER_EGG` over
    every second of its tiles. A shadow schedule, and every other second and egg, is its half's
    null: generator (ii)'s at ρ = 0, or the binomial at 0.5.

    Raises
    ------
    ValueError
        If ``half`` is not one of :data:`HALVES`.
    """
    shape = tiles.registered.shape
    zeros = np.zeros(shape, dtype=np.float64)
    n = plan.n_eggs
    if half == "uniform":
        profile = (
            pf.injection_profile("spread", plan.uniform_multiple, tiles, n) if injected else zeros
        )
        return pf.draw_seconds("spread", profile, n, seed).reshape(shape[0], TILE, n)
    if half == "carrier":
        carrier_seed, other_seed = seed.spawn(2)
        shift = np.full(shape, plan.carrier_delta_sigma if injected else 0.0, dtype=np.float64)
        carrier = pf.draw_seconds("push", shift, 1, carrier_seed)
        others = pf.draw_seconds("push", zeros, n - 1, other_seed)
        trials = np.insert(others, CARRIER_EGG, carrier[:, 0], axis=1)
        return np.asarray(trials, dtype=np.float32).reshape(shape[0], TILE, n)
    raise ValueError(f"unknown half {half!r}")


def event_block_sums(
    schedules: Sequence[F32], *, feature_form: str = FEATURE_FORM_IISIGNATURE
) -> list[pr.BlockSums]:
    """Return one event's block sums: every egg, then without each egg in turn.

    ``schedules`` are the event's six ``(tiles, 900, eggs)`` draws, its own first. An egg's removal
    takes it out of every tile of every schedule (§6.8.6). Each variant's features are
    :func:`~gcpsig.controls.runners.period_floors.tile_features`', the floors' (without the
    registered triples the floors read beside them, which this arm never did) in ``feature_form``,
    and its sums :func:`gcpsig.supervised.period_rule.block_sums`' on the raw (c = 1) features.
    """
    groups = pr.feature_groups(DEPTH)
    n_eggs = schedules[0].shape[2]
    out = []
    for drop in (None, *range(n_eggs)):
        features = [
            pf.tile_features(
                trials if drop is None else np.delete(trials, drop, axis=2),
                depth=DEPTH,
                tau=TAU,
                feature_form=feature_form,
            )
            for trials in schedules
        ]
        out.append(pr.block_sums([np.stack(features)], groups))
    return out


def stack_blocks(blocks: Sequence[pr.BlockSums]) -> pr.BlockSums:
    """Return the blocks' sums stacked in order.

    It is what :func:`~gcpsig.supervised.period_rule.block_sums` gives on all their events at once,
    since it reads each block apart.

    Raises
    ------
    ValueError
        If there is no block.
    """
    if not blocks:
        raise ValueError("there is no block")
    return pr.BlockSums(
        sums=np.concatenate([b.sums for b in blocks]),
        squares=np.concatenate([b.squares for b in blocks]),
        n_tiles=np.concatenate([b.n_tiles for b in blocks]),
    )


def run_replicate(
    events: Sequence[pf.EventTiles],
    years: Sequence[int],
    half: str,
    replicate: int,
    plan: PeriodValidationPlan,
    *,
    exploratory_reason: str | None = None,
) -> dict[str, Any]:
    """Draw one replicate of one half and read the gate on the half that carries the pair.

    Returns its record (:data:`RECORD_FIELDS`): the period rule's halves and pair, the carrying
    half's statistic and floor, the gate's verdict and every subset it read, and whether the
    replicate held.

    Raises
    ------
    ValueError
        If the events are not the plan's count, ``years`` has not one entry an event, or the half
        is unknown.
    ProtocolViolationError
        If the plan's B is below 10,000 without ``exploratory_reason``.
    """
    if len(events) != plan.m_events or len(years) != len(events):
        raise ValueError(
            f"{len(events)} events and {len(years)} years, against the plan's {plan.m_events}"
        )
    draws, permutations, integrity = replicate_seed(plan, half, replicate).spawn(3)
    variants: list[list[pr.BlockSums]] = [[] for _ in range(1 + plan.n_eggs)]
    for tiles, event_seed in zip(events, draws.spawn(len(events)), strict=True):
        schedules = [
            draw_schedule(half, tiles, injected=j == 0, plan=plan, seed=schedule_seed)
            for j, schedule_seed in enumerate(event_seed.spawn(pr.SCHEDULES_PER_BLOCK))
        ]
        blocks = event_block_sums(schedules, feature_form=plan.feature_form)
        for variant, block in zip(variants, blocks, strict=True):
            variant.append(block)
        del schedules
    full = stack_blocks(variants[0]).at_c(plan.c_phi, depth=DEPTH)
    without: dict[str, tuple[pr.BlockSums, float]] = {}
    for egg in range(plan.n_eggs):
        without[egg_name(egg)] = (
            stack_blocks(variants[1 + egg]).at_c(plan.c_phi, depth=DEPTH),
            1.0 / plan.n_eggs,
        )
        variants[1 + egg] = []
    period = pr.run_period_test(
        full,
        depth=DEPTH,
        n_permutations=plan.n_permutations,
        seed=int(permutations.generate_state(1)[0]),
        exploratory_reason=exploratory_reason,
    )
    carried = period.carrying_half
    report = period_gate(
        full,
        carried,
        depth=DEPTH,
        floor=plan.floor(carried),
        years=years,
        active_eggs=[float(plan.n_eggs)] * len(events),
        integrity=np.random.default_rng(integrity).random((len(events), N_INTEGRITY_METRICS)),
        without_egg=without,
    )
    return {
        "half": half,
        "replicate": int(replicate),
        "p_keep": float(period.p_keep),
        "p_flip": float(period.p_flip),
        "p_pair": float(period.p_pair),
        "carrying_half": carried,
        "statistic_keep": float(period.statistic_keep),
        "statistic_flip": float(period.statistic_flip),
        "es_full": float(report.es_full),
        "es_floor": float(report.es_floor),
        "verdict": report.verdict.value,
        "triggering_subset": (
            None if report.triggering_subset is None else report.triggering_subset.name
        ),
        "subsets": [
            [s.family.value, s.name, float(s.event_window_share), float(s.es_without)]
            for s in report.subsets
        ],
        "held": holds(half, report),
        **feature_form_echo(plan.feature_form, tau=TAU),
    }


def holds(half: str, report: GenuinenessReport) -> bool:
    """Return whether one replicate held, as the central arm reads §6.8.6's two halves.

    The uniform half holds when the gate survives, the carrier half when it triggers on the
    carrier alone.

    Raises
    ------
    ValueError
        If ``half`` is not one of :data:`HALVES`.
    """
    if half == "uniform":
        return report.verdict is GateVerdict.SURVIVED
    if half == "carrier":
        return carrier_triggered(report)
    raise ValueError(f"unknown half {half!r}")


# ---------------------------------------------------------------------------
# A record, read again
# ---------------------------------------------------------------------------


def gate_of(record: Mapping[str, Any], *, n_eggs: int, years: Sequence[int]) -> GenuinenessReport:
    """Return the gate's report recomposed from a record's subsets, as production's gate reads them.

    The roster is checked against the plan's eggs and the events' years, not the record's own.

    Raises
    ------
    KeyError, TypeError, ValueError
        If a subset is malformed, or the gate refuses the roster.
    """
    subsets = tuple(
        SubsetResult(SubsetFamily(family), str(name), float(share), float(es))
        for family, name, share, es in record["subsets"]
    )
    return genuineness_gate(
        subsets,
        es_full=float(record["es_full"]),
        es_floor=float(record["es_floor"]),
        eggs=[egg_name(e) for e in range(n_eggs)],
        years=[f"year-{int(y)}" for y in sorted(set(years))],
    )


def record_failures(
    record: Mapping[str, Any], *, plan: PeriodValidationPlan, years: Sequence[int]
) -> list[str]:
    """Return every way a record is not what its own readings give; empty if none.

    The pair and its carrying half are re-read from the halves' p (§5.3, item 5); ES_full is the
    carrying half's statistic and the floor that half's; the gate is recomposed from the record's
    subsets on the plan's eggs and the events' years, and its verdict, its triggering subset and
    whether the replicate held are read again.
    """
    where = f"{record.get('half')!r} replicate {record.get('replicate')!r}"
    # A record written before amendment 2026-12-10 (sixth entry), a dated pilot's, states no
    # form, and reads here; the composition refuses one not in the plan's form.
    missing = [f for f in RECORD_FIELDS if f not in record and f not in FEATURE_FORM_FIELDS]
    if missing:
        return [f"{where}: no {missing}"]
    if record["half"] not in HALVES or type(record["replicate"]) is not int:
        return [f"{where}: not a replicate of a half"]
    try:
        p_pair, half = pr.pair_p(float(record["p_keep"]), float(record["p_flip"]))
        report = gate_of(record, n_eggs=plan.n_eggs, years=years)
    except (KeyError, TypeError, ValueError) as unreadable:
        return [f"{where}: unreadable ({unreadable})"]
    failures = []
    if (record["p_pair"], record["carrying_half"]) != (p_pair, half):
        failures.append(f"{where}: its pair is not its halves'")
    if record["es_full"] != record[f"statistic_{half}"]:
        failures.append(f"{where}: ES_full is not the carrying half's statistic")
    if record["es_floor"] != plan.floor(half):
        failures.append(f"{where}: the floor read is not the carrying half's")
    trigger = None if report.triggering_subset is None else report.triggering_subset.name
    if (record["verdict"], record["triggering_subset"]) != (report.verdict.value, trigger):
        failures.append(f"{where}: its verdict is not what its subsets give")
    if record["held"] is not holds(record["half"], report):
        failures.append(f"{where}: whether it held is not what its gate gives")
    return failures


# ---------------------------------------------------------------------------
# The task table and the composition
# ---------------------------------------------------------------------------


def task_index(half: str, replicate: int, count: TwoStageCount = TWO_STAGE) -> int:
    """Return the task that draws ``replicate`` of ``half``.

    Raises
    ------
    ValueError
        If the half is unknown, or the replicate lies outside ``[0, count.second)``.
    """
    if half not in HALVES or not 0 <= replicate < count.second:
        raise ValueError(f"no task draws replicate {replicate} of half {half!r}")
    return HALVES.index(half) * count.second + replicate


def task_of(index: int, count: TwoStageCount = TWO_STAGE) -> tuple[str, int]:
    """Return the half and replicate task ``index`` draws.

    Raises
    ------
    ValueError
        If ``index`` lies outside ``[0, len(HALVES) · count.second)``.
    """
    if not 0 <= index < len(HALVES) * count.second:
        raise ValueError(f"task {index} lies outside the table's {len(HALVES) * count.second}")
    return HALVES[index // count.second], index % count.second


Records = Mapping[str, Sequence[Mapping[str, Any]]]


def _first_stage(records: Sequence[Mapping[str, Any]], count: TwoStageCount) -> list[bool] | None:
    """Return the first stage's holds in order, or ``None`` while one of its replicates is missing."""
    by_replicate = {int(r["replicate"]): r for r in records}
    if any(r not in by_replicate for r in range(count.first)):
        return None
    return [bool(by_replicate[r]["held"]) for r in range(count.first)]


def due_tasks(records: Records, count: TwoStageCount = TWO_STAGE) -> list[int]:
    """Return every task now due, in table order; ``[]`` where every half's reading is final.

    A half's first stage is due until all its replicates are recorded. Its second stage is due
    once its first stage lies between the cuts, and never otherwise.
    """
    due: list[int] = []
    for half in HALVES:
        rows = records.get(half, ())
        done = {int(r["replicate"]) for r in rows}
        first = _first_stage(rows, count)
        span = range(count.first)
        if first is not None and two_stage_reading(sum(first), count.first, count) is (
            HalfReading.RUN_ON
        ):
            span = range(count.second)
        due.extend(task_index(half, r, count) for r in span if r not in done)
    return due


@dataclass(frozen=True)
class PeriodHalfResult:
    """One half's replicates read by the two-stage count."""

    half: str
    replicates: int
    held: int
    #: ``"passed"`` or ``"failed"``.
    reading: str
    #: How many replicates the gate read on each carrying half, and each gate verdict's count.
    carried_by: dict[str, int]
    verdicts: dict[str, int]


@dataclass(frozen=True)
class PeriodValidationResult:
    """The verdict's result: the echo, the events' years, every record, and each half's reading."""

    config_echo: dict[str, Any]
    #: Each event's calendar year, in event order: the temporal axis every replicate's gate read.
    event_years: list[int]
    #: Every replicate's record, by half, in replicate order.
    records: dict[str, list[dict[str, Any]]]
    halves: dict[str, PeriodHalfResult]
    passed: bool
    #: Each half's first stage, ``(held, of)``, which decided whether it ran on.
    first_stage: dict[str, tuple[int, int]] = field(default_factory=dict)
    #: Each subset whose share the events fix over the 10% cap, so that it can never trigger
    #: (:func:`cap_excluded`): on the pinned registry the year 2011. A disclosure (the owner's
    #: decision of 2026-12-03), read again by the gate's audit from :attr:`event_years`.
    cap_excluded: list[dict[str, Any]] = field(default_factory=list)


def compose_period_validation(
    records: Records, *, plan: PeriodValidationPlan, years: Sequence[int]
) -> PeriodValidationResult:
    """Compose the verdict from every replicate's record, refusing while a task is due.

    Raises
    ------
    ValueError
        If a task is still due (:func:`due_tasks`), a half holds a replicate the count did not
        schedule or one twice, ``years`` is not one an event, or a record is not what its own
        readings give (:func:`record_failures`).
    """
    if len(years) != plan.m_events:
        raise ValueError(f"{len(years)} years against the plan's {plan.m_events} events")
    count = plan.count
    unknown = sorted(set(records) - set(HALVES))
    if unknown:
        raise ValueError(f"records of halves the arm does not have: {unknown}")
    due = due_tasks(records, count)
    if due:
        raise ValueError(f"{len(due)} tasks still due, from task {due[0]}")
    composed: dict[str, list[dict[str, Any]]] = {}
    halves: dict[str, PeriodHalfResult] = {}
    first_stage: dict[str, tuple[int, int]] = {}
    for half in HALVES:
        rows = sorted((dict(r) for r in records[half]), key=lambda r: int(r["replicate"]))
        replicates = [int(r["replicate"]) for r in rows]
        if replicates != list(range(len(rows))):
            raise ValueError(f"{half}: replicates are not 0 to {len(rows) - 1}, once each")
        failures: list[str] = []
        form = feature_form_echo(plan.feature_form, tau=TAU)
        for row in rows:
            if row.get("half") != half:
                failures.append(f"{half}: replicate {row['replicate']} is a record of another half")
            else:
                failures.extend(record_failures(row, plan=plan, years=years))
                if {key: row.get(key) for key in form} != form:
                    failures.append(
                        f"{half}: replicate {row['replicate']} is not in the plan's feature form"
                    )
        if failures:
            raise ValueError(f"records that do not read: {failures[:5]}")
        flags = [bool(r["held"]) for r in rows]
        reading = read_half(flags, count)
        composed[half] = rows
        first_stage[half] = (sum(flags[: count.first]), count.first)
        halves[half] = PeriodHalfResult(
            half=half,
            replicates=len(rows),
            held=sum(flags),
            reading=reading.value,
            carried_by={h: sum(r["carrying_half"] == h for r in rows) for h in ("keep", "flip")},
            verdicts={v.value: sum(r["verdict"] == v.value for r in rows) for v in GateVerdict},
        )
    return PeriodValidationResult(
        config_echo=plan_echo(plan),
        event_years=[int(y) for y in years],
        records=composed,
        halves=halves,
        passed=all(h.reading == HalfReading.PASSED.value for h in halves.values()),
        first_stage=first_stage,
        cap_excluded=cap_excluded(years, plan.n_eggs),
    )


def _plain(value: Any) -> Any:
    """Return ``value`` as JSON reads it back: tuples as lists."""
    return json.loads(json.dumps(value))


def period_validation_verdict_failures(
    envelope: Mapping[str, Any],
    *,
    c_phi: float | None,
    n_eggs: int | None,
    floors: Mapping[str, Any] | None,
    m_events: int | None,
    calendar_sha256: str | None,
    left: Mapping[str, Any] | None = None,
    registry_sha256: str | None = None,
) -> list[str]:
    """Return every way ``envelope`` is not a verdict :func:`compose_period_validation` wrote.

    Its control id is :data:`CONTROL_ID`. Its c and N are the event-set verdict's (``c_phi``,
    ``n_eggs``); its floors the period floors' verdict's ``period_keep`` and ``period_flip``
    (``floors``), and its event count, registry digest (or calendar digest, for floors drawn on
    the calendar before amendment 2026-12-08, twenty-ninth entry) and the events the rule leaves
    that verdict's too (``m_events``, ``registry_sha256``, ``calendar_sha256``, ``left``), so the
    arm and the floors read one event set; each is ``None`` where its verdict is absent or holds
    none, which the gate refuses elsewhere. Every record is
    read again (:func:`record_failures`) and the halves, the readings and ``passed`` recomposed
    from them by the two-stage count, and the cap's disclosure from the verdict's years
    (:func:`cap_excluded`); a stored value that is not what the records give fails.
    Empty if none. The echo's agreement with the registered construction is the gate's config
    audit (:data:`REGISTERED_ECHO`).
    """
    if envelope.get("control_id") != CONTROL_ID:
        return [f"its control id is {envelope.get('control_id')!r}, not {CONTROL_ID!r}"]
    result = envelope.get("result")
    if not isinstance(result, Mapping):
        return ["it has no result"]
    echo, records, years = (
        result.get("config_echo"),
        result.get("records"),
        result.get("event_years"),
    )
    if not isinstance(echo, Mapping) or not isinstance(records, Mapping):
        return ["its result lacks the echo or the records"]
    if not isinstance(years, list) or not all(type(y) is int for y in years):
        return ["its result lacks the calendar's years"]
    try:
        plan = plan_of(echo)
    except (KeyError, TypeError, ValueError) as unreadable:
        return [f"its echo is not a plan ({unreadable})"]
    failures: list[str] = []
    if c_phi is not None and plan.c_phi != c_phi:
        failures.append(f"it ran at c = {plan.c_phi}, not the selected c = {c_phi}")
    if n_eggs is not None and plan.n_eggs != n_eggs:
        failures.append(f"it ran at N = {plan.n_eggs}, not N_cal = {n_eggs}")
    if floors is not None:
        read = (plan.floor_keep, plan.floor_flip)
        want = (floors.get("period_keep"), floors.get("period_flip"))
        if read != want:
            failures.append(f"it read floors {read}, not the period floors' {want}")
    if m_events is not None and plan.m_events != m_events:
        failures.append(f"it read {plan.m_events} events, not the period floors' {m_events}")
    if registry_sha256 is not None and plan.registry_sha256 != registry_sha256:
        failures.append("its registry is not the period floors'")
    if calendar_sha256 is not None and plan.calendar_sha256 != calendar_sha256:
        failures.append("its calendar is not the period floors'")
    if left is not None and plan.left != {str(k): str(v) for k, v in dict(left).items()}:
        failures.append(f"it left {plan.left} to the central rule, not the period floors' {left}")
    if failures:
        return failures
    if not all(
        isinstance(rows, list) and all(isinstance(r, Mapping) for r in rows)
        for rows in records.values()
    ):
        return ["its records are not lists of records"]
    try:
        recomposed = compose_period_validation(records, plan=plan, years=years)
    except (KeyError, TypeError, ValueError) as unreadable:
        return [f"its records do not compose ({unreadable})"]
    stored = _plain(asdict(recomposed))
    for key in ("halves", "passed", "first_stage", "config_echo", "cap_excluded"):
        if _plain(result.get(key)) != stored[key]:
            failures.append(f"its {key} are not what its records compose to")
    return failures


# ---------------------------------------------------------------------------
# The dated pilot (the owner's decision of 2026-12-03)
# ---------------------------------------------------------------------------

#: The pilot's seed. A dated measurement carries its own, fixed in code before any replicate and
#: recorded with the result (CLAUDE.md; amendment 2026-10-08). The pilot's plan is at it, so every
#: draw descends from ``SeedSequence(MEASUREMENT_SEED, spawn_key=(STREAM, half, r))``, where the
#: lock-in run's descend from ``RNG_SEED``: the pilot draws none of the lock-in run's streams.
MEASUREMENT_SEED: Final[int] = 2026120301
#: The pilot summary's id, where a verdict carries its control id. It is not :data:`CONTROL_ID` and
#: the lock-in gate knows no such id, so a summary placed among the verdicts refuses lock-in.
MEASUREMENT_ID: Final[str] = "§6.8.6 (period) pilot, a dated measurement of 2026-12-03"
#: The pilot summary's file name under the pilot's directory; never :data:`VERDICT_FILE`.
MEASUREMENT_FILE: Final[str] = "pilot_summary.json"
#: The replicates of each half the pilot draws.
MEASUREMENT_REPLICATES: Final[tuple[int, ...]] = (0, 1)
#: The pilot's task table, in task order: task k draws ``MEASUREMENT_TASKS[k]``, a half and a
#: replicate. Four tasks.
MEASUREMENT_TASKS: Final[tuple[tuple[str, int], ...]] = tuple(
    (half, r) for half in HALVES for r in MEASUREMENT_REPLICATES
)
#: The keys of a pilot task's record file: its commit, plan and seed, its task, what it cost
#: (:func:`~gcpsig.controls.runners._verdict.run_provenance`), and the replicate's record.
MEASUREMENT_ROW_KEYS: Final[frozenset[str]] = frozenset(
    {"git_commit", "plan_sha256", "seed", "task", "provenance", "record"}
)
#: What the pilot can and cannot say, carried in its summary.
MEASUREMENT_NOTE: Final[str] = (
    "A dated measurement before R, at its own seed: Atlas's time and memory a task, and whether a "
    "replicate runs end to end and the gate's audit reads its record. Two replicates a half learn "
    "no pass rate. It is not §10's verdict, draws none of the lock-in run's streams, and gates "
    "nothing."
)


def measurement_task(index: int) -> tuple[str, int]:
    """Return the half and replicate the pilot's task ``index`` draws.

    Raises
    ------
    ValueError
        If ``index`` is not an int in ``[0, len(MEASUREMENT_TASKS))``.
    """
    if type(index) is not int or not 0 <= index < len(MEASUREMENT_TASKS):
        raise ValueError(f"the pilot has tasks 0 to {len(MEASUREMENT_TASKS) - 1}; got {index!r}")
    return MEASUREMENT_TASKS[index]


@dataclass(frozen=True)
class PeriodPilotSummary:
    """The pilot's summary: what each task cost, and the gate's audit of each record.

    Not a verdict: no half is read by the two-stage count, and nothing here passes or fails.
    """

    #: :data:`MEASUREMENT_ID`.
    measurement: str
    #: :data:`MEASUREMENT_SEED`, recorded with the result.
    seed: int
    #: The plan's echo (:func:`plan_echo`), its seed the pilot's.
    config_echo: dict[str, Any]
    #: Each task in table order: its half and replicate, its provenance, and what its gate read.
    tasks: list[dict[str, Any]]
    #: The tasks' wall time and peak memory (:func:`~gcpsig.controls.runners._verdict.cost_of`).
    cost: dict[str, Any]
    #: Every way a record is not what its own readings give, by the verdict's audit
    #: (:func:`record_failures`, which recomposes each gate from its subsets): empty when the gate
    #: reads every record.
    record_failures: list[str]
    #: Each half's replicates that held, ``[held, drawn]``: a count, not a rate.
    held: dict[str, list[int]]
    note: str = MEASUREMENT_NOTE


def summarise_pilot(
    rows: Sequence[Mapping[str, Any]], *, plan: PeriodValidationPlan, years: Sequence[int]
) -> PeriodPilotSummary:
    """Summarise the pilot's task records (:data:`MEASUREMENT_ROW_KEYS`), refusing while one is due.

    Raises
    ------
    ValueError
        If the plan is not at :data:`MEASUREMENT_SEED`, ``years`` is not one an event, a row is
        malformed, of another seed, not its task's half and replicate, or a task's twice, or a
        task is not yet recorded.
    """
    if plan.seed != MEASUREMENT_SEED:
        raise ValueError(
            f"the pilot reads at its seed {MEASUREMENT_SEED}; the plan is at {plan.seed}"
        )
    if len(years) != plan.m_events:
        raise ValueError(f"{len(years)} years against the plan's {plan.m_events} events")
    by_task: dict[int, Mapping[str, Any]] = {}
    for row in rows:
        if set(row) != MEASUREMENT_ROW_KEYS:
            raise ValueError(f"a pilot row holds {sorted(row)}, not {sorted(MEASUREMENT_ROW_KEYS)}")
        task = row["task"]
        half, replicate = measurement_task(task)
        record = row["record"]
        if not isinstance(record, Mapping) or (record.get("half"), record.get("replicate")) != (
            half,
            replicate,
        ):
            raise ValueError(f"task {task}'s record is not {half} replicate {replicate}")
        if row["seed"] != plan.seed or task in by_task:
            raise ValueError(f"task {task}: another seed's row, or the task's second")
        by_task[task] = row
    due = [k for k in range(len(MEASUREMENT_TASKS)) if k not in by_task]
    if due:
        raise ValueError(f"the pilot's tasks {due} are not yet recorded")
    failures: list[str] = []
    tasks: list[dict[str, Any]] = []
    for k, (half, replicate) in enumerate(MEASUREMENT_TASKS):
        record = by_task[k]["record"]
        failures.extend(record_failures(record, plan=plan, years=years))
        tasks.append(
            {
                "task": k,
                "half": half,
                "replicate": replicate,
                "provenance": dict(by_task[k]["provenance"]),
                "carrying_half": record["carrying_half"],
                "verdict": record["verdict"],
                "triggering_subset": record["triggering_subset"],
                "held": record["held"],
            }
        )
    held = {
        half: [
            sum(bool(t["held"]) for t in tasks if t["half"] == half),
            sum(t["half"] == half for t in tasks),
        ]
        for half in HALVES
    }
    return PeriodPilotSummary(
        measurement=MEASUREMENT_ID,
        seed=MEASUREMENT_SEED,
        config_echo=plan_echo(plan),
        tasks=tasks,
        cost=cost_of([by_task[k]["provenance"] for k in range(len(MEASUREMENT_TASKS))]),
        record_failures=failures,
        held=held,
    )
