r"""§6.8.7's period reading: the power of Test A's decision p in the synthetic main-set replication.

Implements amendment 2026-11-30 (third entry), §6.8.7's last paragraph, "The period rule in the
replication". §9.1's selection of c, §9.2's power curve, ρ*, the threshold and §6.8.3's gate read
the central rule alone (:mod:`gcpsig.controls.runners.event_set_calibration`). This reading reports,
gating nothing, the power of Test A's decision p, §5.3's item 6: twice the smaller of the central
rule's p and the period rule's pair, at most 1 (:func:`gcpsig.supervised.period_rule.combined_p`).
Phase 5's §6.8.3 arm, ρ*_P5 and its floor, §10's Test-B trigger and §9.2(e)'s level shares stay on
the central rule, and nothing here reads them. The lock-in gate reads the verdict as a warning only
(:func:`gcpsig.controls.runners.aggregator._warning_entries_for_period_reading`): reported when it
reads, warned of when it is missing or does not, refusing, blocking and demoting nothing, since §10
has no row for it. The owner kept it warning-only on 2026-12-03.

**The points** (:data:`POINTS`), :data:`N_REPLICATES` replicates each, the central curve's count:

- the *window* placement, the one the central curve uses: generator (ii) at ρ, uniform over each
  event's §5.3 900-s window, at ξ₀, at ρ* (the event-set verdict's final ρ*) and at ρ_w(N_cal,
  900 s);
- the *field* placement at ξ₀: generator (ii) at every registered second of each event.

**One draw serves both rules.** A replicate is the event-set engine's replicate at the reading's own
arm slot (:data:`ARMS`): its seed ``[RNG_SEED, slot, ρ, c, replicate]`` spawns the engine's four
children (event windows, baselines, Test A's permutations, Phase 5's) and then a fifth, from which
every draw the period rule adds descends (``ReplicateDraws.seed_seq``, the engine's documented
extension point, which leaves the first four untouched).

- *The central rule* reads the M event windows against the M · N_baseline baselines, at the
  selected c, through the engine's own Test A (:func:`~gcpsig.controls.runners.
  event_set_calibration.replicate_outcome`). Under the window placement every event window, every
  baseline and Test A's p are the engine's at the same seed, byte for byte.
- *The period rule* reads the events it admits at the positions it keeps (§5.3 item 2, as the
  period floors read them, through the archive's code with every day held: :func:`~gcpsig.
  controls.runners.period_floors.registry_read_once_positions`, each tile read once, amendment
  2026-12-09, seventh entry), of the same events the central rule reads (amendment 2026-12-08,
  twenty-ninth entry: "§6.8.7's period reading reads one event set for both rules"). On the pinned
  registry snapshot that is 414 of the 467, #223 left for its weeks and 52 by the read-once pass,
  17,958 of their 20,633 tiles kept (:func:`registry_event_layouts`). It reads them through their
  tiles and five shadow schedules (:func:`~gcpsig.controls.runners.period_floors.
  registry_event_tiles`, read at the kept positions, :func:`block_schedules`). Each event's
  central window is cut into its tile block at its §5.3 offset (:func:`locate_central`); the
  block's other seconds and every shadow are drawn from the binomial null (:func:`~gcpsig.
  controls.runners.period_floors.draw_seconds`), except that under the field placement the event's
  other registered seconds carry generator (ii) at ξ₀. The features are the floors'
  (:func:`~gcpsig.controls.runners.period_floors.tile_features`), and the rule is production's
  (:func:`gcpsig.supervised.period_rule.block_sums`, :meth:`~gcpsig.supervised.period_rule.
  BlockSums.at_c`, :func:`~gcpsig.supervised.period_rule.run_period_test`).
- *The decision*: production's :func:`~gcpsig.supervised.period_rule.pair_p` and
  :func:`~gcpsig.supervised.period_rule.combined_p`; a replicate rejects where the decision p is
  below α = 0.05, as the engine reads a power.

An event the period rule leaves keeps its central window in the central rule's sample, as it does
on the archive (§5.3, item 2: it "is read by the central rule alone").

**At saturation the central rule carries.** At B = 10,000 the pair's least p is 2/10,001 (twice a
half's least) against the central rule's 1/10,001, and the central rule carries a tie, so where both
rules saturate the decision p is 2/10,001 and the central rule carries it.

**Under the field placement** §5.3's window holds the registered seconds generator (ii) gives at
ξ₀, drawn exactly as the engine draws a window at ξ₀, and the binomial null at any second of it
outside registered time (on the pinned registry, as on the calendar, 11 events, whose window
holding the median second is shorter than 900 s). Where every second is registered the window is
the engine's at ξ₀, bit for bit. The owner kept those seconds null on 2026-12-03: the field
placement injects at registered time only, the central window's seconds outside it included.

**Departures, stated.**

- Generator (ii) is the Gaussian common-factor construction and the null the discrete binomial, so
  an injected second is drawn by the one and a null second by the other, as the engine draws its
  event windows against its baselines. The two share their first three moments, so there is no
  difference at the second; the Gaussian's fourth exceeds the binomial's by 1/(100 N) in the
  network z (a binomial(200, ½) egg's z has excess kurtosis (1 − 6pq)/(npq) = −1/100, and the
  network's normalised sum of N independent eggs −1/(100 N), so its E[z⁴] is 3 − 1/(100 N)).
  That is about 4% of the fourth-moment effect ξ₀ itself makes, 6(N − 1)ξ₀: 3.3 × 10⁻⁴ against
  7.4 × 10⁻³ at N = 30, 0.045. Disclosed, not changed: the owner's decision of 2026-12-03.
- A second two tiles share where they partly overlap (registered windows that overlap: on the
  pinned registry event 96; and kept tiles of two events, which amendment 2026-12-09 (seventh
  entry) keeps and discloses) is drawn once a tile, as the floors draw it, and §5.3's window goes
  into the block of the registered window it is centred in (:func:`locate_central`). Two identical
  tiles are read once.
- Synthetic tiles have every second and every egg, so no position fails §4.2's null bar or §5.1's
  complete sub-path, and every position the read-once pass keeps is read (as in the floors).

**The task table.** One replicate a task: task k is replicate ``k mod N`` of point
``POINTS[k // N]``, N = :data:`N_REPLICATES` (:func:`task_of`). A replicate's cost is the floors'
set (six schedules of 17,958 kept tiles' §5.1 features; each schedule drawn over its 20,633
tiles) plus the engine's Test A at M = 467.

**The dated pilot** (the owner's decision of 2026-12-03; ``docs/preregistration_design_notes.md``
2026-12-03). Before R, the same construction is run on a small task table, two replicates a point
(:data:`MEASUREMENT_TASKS`), to measure Atlas's time and memory a task and to check that a
replicate runs end to end and that the verdict's audit reads its record. It is a dated measurement:
its plan is at :data:`MEASUREMENT_SEED`, fixed here before any replicate, so every replicate's
root is ``[MEASUREMENT_SEED, slot, ρ, c, replicate]`` where the lock-in run's is ``[RNG_SEED, …]``,
and it draws none of the lock-in run's streams. Its summary (:func:`summarise_pilot`) is written
under :data:`MEASUREMENT_ID`, never :data:`CONTROL_ID`, so the lock-in gate refuses it among the
verdicts. Two replicates a point learn no power; the pilot gates nothing.

References
----------
- ``docs/pre_registration.md`` §6.8.7 (the parameters sentence, M = 467; "The period rule in the
  replication"), §5.3 (the second window rule, items 1–6), §6.1, §9.2 (the period readings'
  floors), Appendix A ("Calibration egg count / event count").
- ``docs/amendments.md`` 2026-11-25 (item (e)); 2026-11-30 (third entry); 2026-12-08 (twenty-ninth
  entry); 2026-12-09 (seventh entry).
- ``docs/commitment_registry.yaml`` ``s1-calibration-period-reading``.
- Wilson, E. B. (1927), the score interval (:func:`~gcpsig.controls.runners.event_set_calibration.
  wilson_ci`).
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import timedelta
from itertools import pairwise
from typing import Any, Final, Literal

import numpy as np
import numpy.typing as npt

from gcpsig.acquisition.registry import EventRegistry
from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.config import RNG_SEED
from gcpsig.controls.anchor import GCP_ANCHOR_XI0, rho_window_equivalent
from gcpsig.controls.runners import period_floors as pf
from gcpsig.controls.runners._verdict import cost_of
from gcpsig.controls.runners.event_set_calibration import (
    _ARM_PERIOD_READING_FIELD,
    _ARM_PERIOD_READING_WINDOW,
    CURVE_REPLICATE_FLOOR,
    DEFAULT_CHUNK_SIZE,
    DEFAULT_DEPTH,
    DEFAULT_M_EVENTS,
    DEFAULT_N_BASELINE_PER_EVENT,
    DEFAULT_T_SECONDS,
    EVENT_SET_INJECTION,
    ReplicateDraws,
    ReplicateOutcome,
    _replicate_seed_seq,
    _ReplicateSpec,
    _simulate_group,
    replicate_outcome,
    wilson_ci,
)
from gcpsig.controls.runners.genuineness_validation_period import stack_blocks
from gcpsig.controls.runners.power_sweep import (
    DEFAULT_ALPHA_REJECTION,
    _generate_window_trial_sums,
    _windows_from_trial_sums,
)
from gcpsig.mmd.permutation import B_PREREG, require_prereg_permutations
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.paths.polynomial_feature import (
    FEATURE_FORM_FIELDS,
    FEATURE_FORM_IISIGNATURE,
    FEATURE_FORM_POLYNOMIAL,
    feature_form_echo,
    require_feature_form,
    stack_features,
)
from gcpsig.paths.signature import LOCKED_PHI_C_GRID
from gcpsig.paths.window import centred_registered_window, centred_window_start
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised.phase3.period import PERIOD_DEPTH

F32 = npt.NDArray[np.float32]
F64 = npt.NDArray[np.float64]
Placement = Literal["window", "field"]
Anchor = Literal["xi0", "rho_star", "rho_w"]

#: The verdict's control id: §6.8.7's period reading, a verdict of its own beside the event-set one.
CONTROL_ID: Final[str] = "§6.8.7 period reading (event-set)"
#: The verdict's file name under the run's directory.
VERDICT_FILE: Final[str] = "period_reading.json"
#: Each placement's arm slot in the engine's seeding scheme, apart from every other arm's.
ARMS: Final[Mapping[str, int]] = {
    "window": _ARM_PERIOD_READING_WINDOW,
    "field": _ARM_PERIOD_READING_FIELD,
}
#: Replicates a point, "to match the central curve" (amendment 2026-11-30, third entry, item 6).
N_REPLICATES: Final[int] = CURVE_REPLICATE_FLOOR
#: The level the decision p is read at, as the engine reads a power (p < α).
ALPHA: Final[float] = DEFAULT_ALPHA_REJECTION
DEPTH: Final[int] = PERIOD_DEPTH
TAU: Final[int] = SUBPATH_TAU_HEADLINE
TILE: Final[int] = pr.TILE_SECONDS
#: The replicates of each point the pilot draws: the full run's first two, kept by it.
PILOT_REPLICATES: Final[tuple[int, ...]] = (0, 1)


@dataclass(frozen=True)
class Point:
    """One point of the reading: a placement at an anchor."""

    name: str
    placement: Placement
    anchor: Anchor


#: The reading's points, in task-table order (amendment 2026-11-30, third entry, items 1 and 2).
POINTS: Final[tuple[Point, ...]] = (
    Point("window_xi0", "window", "xi0"),
    Point("window_rho_star", "window", "rho_star"),
    Point("window_rho_w", "window", "rho_w"),
    Point("field_xi0", "field", "xi0"),
)
_POINT: Final[dict[str, Point]] = {p.name: p for p in POINTS}

#: Every field a replicate's record carries.
RECORD_FIELDS: Final[tuple[str, ...]] = (
    "point",
    "replicate",
    "p_central",
    "statistic_central",
    "p_keep",
    "p_flip",
    "p_pair",
    "carrying_half",
    "statistic_keep",
    "statistic_flip",
    "p_decision",
    "carrier",
    # The form the replicate's §5.1 features were computed in and the map's digest (amendment
    # 2026-12-10, sixth entry); the composition refuses a record not in the plan's form.
    "feature_form",
    "feature_digest",
)

#: The form this harness computes the §5.1 feature of its windows and tiles in (amendment
#: 2026-12-10, sixth entry): the exact polynomial form, since its trials are drawn in memory. A
#: harness whose check against iisignature fails computes it through iisignature, and this is where
#: that is set.
DEFAULT_FEATURE_FORM: Final[str] = FEATURE_FORM_POLYNOMIAL


def point(name: str) -> Point:
    """Return the point named ``name``.

    Raises
    ------
    ValueError
        If no point has that name.
    """
    if name not in _POINT:
        raise ValueError(f"no point {name!r}; the points are {[p.name for p in POINTS]}")
    return _POINT[name]


# ---------------------------------------------------------------------------
# The plan
# ---------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class ReadingPlan:
    """What a run reads at: the c, N and ρ* §9 sets, the events, and the registered rest.

    Parameters
    ----------
    c_phi, n_eggs, rho_star
        The event-set verdict's selected c, its N_cal (``config_echo.n_eggs``) and its final ρ*.
    m_events
        The central rule's M, the calibration's (``event_set_calibration.DEFAULT_M_EVENTS``): 467,
        the main-set windows Test A reads (amendment 2026-12-08, twenty-ninth entry). A run's
        layouts are the same 467 events (:func:`registry_event_layouts`): "§6.8.7's period reading
        reads one event set for both rules". The calendar's layouts (:func:`event_layouts`), 465
        events, are the dated pilot's and the [G-2] check's.
    period_events, left
        The events the period rule reads and those it leaves to the central rule, with why
        (:func:`~gcpsig.controls.runners.period_floors.registry_read_once_positions`): on the
        pinned registry snapshot 414, and #223 for its weeks with 52 left by the read-once pass
        (amendment 2026-12-09, seventh entry).
    registry_sha256
        The registry snapshot's digest the events were read from.
    calendar_sha256
        In place of ``registry_sha256``, the calendar file's digest, for a plan on the calendar's
        events: the dated pilot's and the [G-2] check's. A plan states one of the two.
    """

    c_phi: float
    n_eggs: int
    rho_star: float
    m_events: int
    period_events: int
    registry_sha256: str | None = None
    calendar_sha256: str | None = None
    left: dict[str, str] = field(default_factory=dict)
    n_replicates: int = N_REPLICATES
    n_baseline_per_event: int = DEFAULT_N_BASELINE_PER_EVENT
    n_permutations: int = B_PREREG
    seed: int = RNG_SEED
    #: The form every replicate computes the §5.1 feature in (amendment 2026-12-10, sixth entry).
    feature_form: str = DEFAULT_FEATURE_FORM

    def __post_init__(self) -> None:
        """Refuse a plan no replicate could read, before a thousand core-hours read it.

        Raises
        ------
        ValueError
            If c is off the locked grid, ρ* is not in (0, 1), there are fewer than two eggs, two
            events a rule or one baseline an event, the period rule reads more events than the
            central rule, a count is below one, the feature form is not one of the two, or the plan
            does not state exactly one of a registry's and a calendar's digest.
        """
        require_feature_form(self.feature_form)
        if (self.registry_sha256 is None) == (self.calendar_sha256 is None):
            raise ValueError("a plan states the registry's digest or the calendar's, one of them")
        if self.c_phi not in LOCKED_PHI_C_GRID:
            raise ValueError(f"c_phi must be on the locked grid; got {self.c_phi}")
        if (
            not (isinstance(self.rho_star, float) and math.isfinite(self.rho_star))
            or not 0.0 < self.rho_star < 1.0
        ):
            raise ValueError(f"rho_star must be a float in (0, 1); got {self.rho_star!r}")
        if self.n_eggs < 2 or self.period_events < 2 or self.m_events < self.period_events:
            raise ValueError(
                f"N = {self.n_eggs}, {self.period_events} period events of {self.m_events}: "
                "each rule needs two eggs and two events, the period rule's among the calendar's"
            )
        if self.n_replicates < 1 or self.n_baseline_per_event < 1 or self.n_permutations < 1:
            raise ValueError("a count is at least 1")

    def rho(self, anchor: str) -> float:
        """Return the correlation an anchor names: ξ₀, the plan's ρ*, or ρ_w(N, 900 s).

        Raises
        ------
        ValueError
            If the anchor is not one of the three.
        """
        if anchor == "xi0":
            return float(GCP_ANCHOR_XI0)
        if anchor == "rho_star":
            return float(self.rho_star)
        if anchor == "rho_w":
            return float(rho_window_equivalent(self.n_eggs, float(DEFAULT_T_SECONDS)))
        raise ValueError(f"unknown anchor {anchor!r}")


#: The echo every lock-in run makes at the registered construction. The gate reads a verdict's echo
#: against it, and its c, N, ρ*, M and events against the event-set and period floors' verdicts.
REGISTERED_ECHO: Final[dict[str, Any]] = {
    "seed": int(RNG_SEED),
    "arms": dict(ARMS),
    "points": [[p.name, p.placement, p.anchor] for p in POINTS],
    "n_replicates": int(N_REPLICATES),
    "m_events": int(DEFAULT_M_EVENTS),
    "n_baseline_per_event": int(DEFAULT_N_BASELINE_PER_EVENT),
    "n_permutations": int(B_PREREG),
    "alpha": float(ALPHA),
    "T_seconds": int(DEFAULT_T_SECONDS),
    "depth": int(DEPTH),
    "sub_window_tau": int(TAU),
    "injection": EVENT_SET_INJECTION,
    "xi0": float(GCP_ANCHOR_XI0),
    # The form and the map's digest every replicate's features were computed in (amendment
    # 2026-12-10, sixth entry): a verdict without them, or at another digest, is refused.
    **feature_form_echo(DEFAULT_FEATURE_FORM, tau=TAU),
}


def plan_echo(plan: ReadingPlan) -> dict[str, Any]:
    """Return the verdict's echo of ``plan``: the plan, the construction, and each point's ρ."""
    return {
        **asdict(plan),
        "arms": dict(ARMS),
        "points": [[p.name, p.placement, p.anchor] for p in POINTS],
        "rhos": {p.name: plan.rho(p.anchor) for p in POINTS},
        "alpha": float(ALPHA),
        "T_seconds": int(DEFAULT_T_SECONDS),
        "depth": int(DEPTH),
        "sub_window_tau": int(TAU),
        "injection": EVENT_SET_INJECTION,
        "xi0": float(GCP_ANCHOR_XI0),
        **feature_form_echo(plan.feature_form, tau=TAU),
    }


def plan_of(echo: Mapping[str, Any]) -> ReadingPlan:
    """Return the plan an echo was made from.

    Raises
    ------
    KeyError, TypeError, ValueError
        If the echo lacks a field the plan needs, or holds one the plan refuses.
    """
    return ReadingPlan(
        c_phi=echo["c_phi"],
        n_eggs=echo["n_eggs"],
        rho_star=echo["rho_star"],
        m_events=echo["m_events"],
        period_events=echo["period_events"],
        # An echo written before amendment 2026-12-08 (twenty-ninth entry) was built states the
        # calendar's digest alone.
        registry_sha256=echo.get("registry_sha256"),
        calendar_sha256=echo.get("calendar_sha256"),
        left={str(k): str(v) for k, v in dict(echo["left"]).items()},
        n_replicates=echo["n_replicates"],
        n_baseline_per_event=echo["n_baseline_per_event"],
        n_permutations=echo["n_permutations"],
        seed=echo["seed"],
        # An echo written before amendment 2026-12-10 (sixth entry) states no form; its features
        # went through iisignature. Its recomposition then states one, and does not match.
        feature_form=echo.get("feature_form", FEATURE_FORM_IISIGNATURE),
    )


# ---------------------------------------------------------------------------
# The events: where §5.3's window sits
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class EventLayout:
    """One event as both rules read it.

    ``central_registered`` marks which of the 900 seconds of §5.3's window lie in a registered
    window. ``tiles`` is ``None`` for an event the period rule leaves; otherwise it is the event's
    whole schedule, ``central_first`` the second of its tiles, laid end to end, at which §5.3's
    window starts, and ``kept`` the positions the rule reads, each tile read once (amendment
    2026-12-09, seventh entry; :func:`~gcpsig.controls.runners.period_floors.read_once_positions`).
    A replicate draws the whole schedule, cuts §5.3's window in, and reads the kept positions
    (:func:`block_schedules`), so a kept tile's seconds do not depend on which others are kept.
    """

    event_id: int
    central_registered: npt.NDArray[np.bool_]
    tiles: pf.EventTiles | None
    central_first: int | None
    kept: npt.NDArray[np.bool_] | None = None


def _inclusive(windows: Sequence[EventWindow]) -> list[tuple[Any, Any]]:
    """Return an event's windows as the registry gives them: in order, the end inclusive."""
    one = timedelta(seconds=1)
    return [(w.start, w.end - one) for w in sorted(windows, key=lambda w: (w.start, w.end))]


def locate_central(windows: Sequence[EventWindow], tiles: pf.EventTiles) -> int:
    """Return the second of an event's tiles, end to end, at which §5.3's 900-s window starts.

    §5.3 centres the window on the registered window holding the event's median second
    (:func:`gcpsig.paths.window.centred_registered_window`, :func:`~gcpsig.paths.window.
    centred_window_start`); item 1 cuts that registered window's tiles as a block centred the same
    way (:func:`gcpsig.supervised.period_rule.schedule_tile_starts`), so the window lies in that
    block, at second 450·(n − 1) of a block of n tiles. The block is found by the windows' order,
    as the schedule lays the blocks out, not by time: where two registered windows overlap, their
    blocks cover the same seconds, and the window goes into the block of the one it is centred in.

    Raises
    ------
    ValueError
        If the tiles are not this event's schedule, or §5.3's window does not lie in one block of
        consecutive tiles.
    """
    registered = _inclusive(windows)
    start, length = centred_registered_window(registered)
    central = centred_window_start(registered, TILE)
    first_tile = 0
    for window_start, window_end in sorted(registered):
        span = round((window_end - window_start).total_seconds()) + 1
        if (window_start, span) == (start, length):
            break
        first_tile += max(1, span // TILE)
    else:  # pragma: no cover - centred_registered_window returns one of the windows
        raise ValueError("§5.3's window is in none of the event's registered windows")
    n = max(1, length // TILE)
    if first_tile + n > len(tiles.starts):
        raise ValueError(f"event {tiles.event_id}: its tiles are not this schedule")
    block = tiles.starts[first_tile : first_tile + n]
    if any(b - a != timedelta(seconds=TILE) for a, b in pairwise(block)):
        raise ValueError(f"event {tiles.event_id}: a block's tiles are not consecutive")
    offset = round((central - block[0]).total_seconds())
    if not 0 <= offset <= TILE * (n - 1):
        raise ValueError(f"event {tiles.event_id}: §5.3's window lies outside its block")
    return first_tile * TILE + offset


def central_registered(windows: Sequence[EventWindow]) -> npt.NDArray[np.bool_]:
    """Return which of the 900 seconds of an event's §5.3 window lie in a registered window."""
    start = centred_window_start(_inclusive(windows), TILE)
    mask = np.zeros(TILE, dtype=np.bool_)
    for w in windows:
        lo = max(0, round((w.start - start).total_seconds()))
        hi = min(TILE, round((w.end - start).total_seconds()))
        if lo < hi:
            mask[lo:hi] = True
    return mask


def event_layouts(
    calendar: Sequence[EventWindow], *, rejected: Sequence[EventWindow]
) -> tuple[tuple[EventLayout, ...], dict[str, str]]:
    """Return every event of the calendar in event order, and those the period rule leaves.

    The events the rule reads, and their positions, are the period floors' on the calendar
    (:func:`~gcpsig.controls.runners.period_floors.read_once_positions`, which reads ``rejected``'s
    windows as registered time, then each tile once, amendment 2026-12-09, seventh entry), tiled by
    :func:`~gcpsig.controls.runners.period_floors.event_tiles`. The geometry before amendment
    2026-12-08 (twenty-ninth entry), read now by the dated pilot and the [G-2] check; the run reads
    :func:`registry_event_layouts`.

    Raises
    ------
    ValueError
        If the calendar is empty, or an event's §5.3 window cannot be located in its tiles.
    """
    positions, left = pf.read_once_positions(calendar, rejected=rejected)
    reads = [w for w in calendar if w.event_id in positions]
    tiles = {t.event_id: t for t in pf.event_tiles(reads)} if reads else {}
    by_event: dict[int, list[EventWindow]] = {}
    for window in calendar:
        by_event.setdefault(window.event_id, []).append(window)
    out = []
    for event_id in sorted(by_event):
        windows = by_event[event_id]
        own = tiles.get(event_id)
        out.append(
            EventLayout(
                event_id=event_id,
                central_registered=central_registered(windows),
                tiles=own,
                central_first=None if own is None else locate_central(windows, own),
                kept=positions.get(event_id),
            )
        )
    return tuple(out), {str(k): str(v) for k, v in sorted(left.items())}


def registry_event_layouts(
    registry: EventRegistry,
) -> tuple[tuple[EventLayout, ...], dict[str, str]]:
    """Return every main-set event Test A reads, in registry order, and who the period rule leaves.

    Amendment 2026-12-08 (twenty-ninth entry): "§6.8.7's period reading reads one event set for
    both rules", the main-set windows Test A reads at T = 900 s, 467 on the pinned registry
    snapshot. The events, their blocks and the positions the rule keeps are the archive's own
    geometry, every day held (:func:`~gcpsig.controls.runners.period_floors.registry_geometry`,
    :func:`~gcpsig.controls.runners.period_floors.registry_read_once_positions`), each block's tiles
    its own schedule (:func:`~gcpsig.controls.runners.period_floors.registry_event_tiles`); each
    event's §5.3 window is read on its registered windows (:func:`~gcpsig.controls.runners.
    period_floors.registry_windows`), as :func:`event_layouts` reads the calendar's.

    Raises
    ------
    ValueError
        If an event's §5.3 window cannot be located in its tiles.
    """
    geometry = pf.registry_geometry(registry)
    positions, left = pf.registry_read_once_positions(geometry)
    tiles = {
        t.event_id: t
        for t in pf.registry_event_tiles(registry, geometry)
        if t.event_id in positions
    }
    windows = pf.registry_windows(registry, geometry.event_ids)
    out = []
    for event_id in geometry.event_ids:
        own = tiles.get(event_id)
        out.append(
            EventLayout(
                event_id=event_id,
                central_registered=central_registered(windows[event_id]),
                tiles=own,
                central_first=None if own is None else locate_central(windows[event_id], own),
                kept=positions.get(event_id),
            )
        )
    return tuple(out), {str(k): str(v) for k, v in sorted(left.items())}


# ---------------------------------------------------------------------------
# A replicate
# ---------------------------------------------------------------------------


def replicate_spec(
    plan: ReadingPlan, name: str, replicate: int, *, chunk_size: int = DEFAULT_CHUNK_SIZE
) -> _ReplicateSpec:
    """Return the engine's spec of one replicate of one point: its arm, ρ, c and index.

    ``chunk_size`` bounds memory only; it moves no draw.

    Raises
    ------
    ValueError
        If the point is unknown or the replicate is outside ``[0, n_replicates)``.
    """
    p = point(name)
    if not 0 <= replicate < plan.n_replicates:
        raise ValueError(f"no replicate {replicate} of {plan.n_replicates}")
    return _ReplicateSpec(
        master_seed=int(plan.seed),
        arm=ARMS[p.placement],
        rho=plan.rho(p.anchor),
        c_phi=float(plan.c_phi),
        replicate=int(replicate),
        m_events=int(plan.m_events),
        n_baseline_per_event=int(plan.n_baseline_per_event),
        T_seconds=int(DEFAULT_T_SECONDS),
        n_eggs=int(plan.n_eggs),
        depth=int(DEFAULT_DEPTH),
        B=int(plan.n_permutations),
        chunk_size=int(chunk_size),
        with_phase5=False,
        sub_window_tau=int(TAU),
        injection=EVENT_SET_INJECTION,
        feature_form=plan.feature_form,
    )


@dataclass(frozen=True, eq=False)
class ReplicateSeeds:
    """One replicate's seed tree: the engine's four children, and the period rule's from the fifth."""

    root: np.random.SeedSequence
    events: np.random.SeedSequence
    baselines: np.random.SeedSequence
    test_a: np.random.SeedSequence
    phase5: np.random.SeedSequence
    #: The fifth child.
    period: np.random.SeedSequence
    #: The fifth child's three: each admitted event's six schedules, the period rule's
    #: permutations, and the binomial null at the seconds of §5.3's window outside registered time.
    tiles: np.random.SeedSequence
    permutations: np.random.SeedSequence
    fill: np.random.SeedSequence


def replicate_seeds(spec: _ReplicateSpec) -> ReplicateSeeds:
    """Return a replicate's seed tree: the engine's root, its four children, then the fifth."""
    root = _replicate_seed_seq(spec)
    events, baselines, test_a, phase5 = root.spawn(4)
    (period,) = root.spawn(1)
    tiles, permutations, fill = period.spawn(3)
    return ReplicateSeeds(
        root, events, baselines, test_a, phase5, period, tiles, permutations, fill
    )


def central_trials(
    layouts: Sequence[EventLayout],
    spec: _ReplicateSpec,
    placement: str,
    seeds: ReplicateSeeds,
) -> F32:
    """Draw every event's §5.3 window, ``(M, 900, N)``, as the engine draws its event windows.

    Window i is the engine's own draw for event window i at ``spec``'s ρ
    (:func:`~gcpsig.controls.runners.power_sweep._generate_window_trial_sums` on the i-th child of
    the events' seed). Under the field placement a second outside registered time is redrawn from
    the binomial null, on the fill seed's i-th child.

    Raises
    ------
    ValueError
        If the layouts are not the spec's M events, or the placement is unknown.
    """
    if len(layouts) != spec.m_events:
        raise ValueError(f"{len(layouts)} events against the spec's {spec.m_events}")
    if placement not in ARMS:
        raise ValueError(f"unknown placement {placement!r}")
    out = np.empty((spec.m_events, spec.T_seconds, spec.n_eggs), dtype=np.float32)
    window_seeds = seeds.events.spawn(spec.m_events)
    fill_seeds = seeds.fill.spawn(spec.m_events)
    for i, (layout, window_seed, fill_seed) in enumerate(
        zip(layouts, window_seeds, fill_seeds, strict=True)
    ):
        trials = _generate_window_trial_sums(
            injection=spec.injection,
            magnitude=spec.rho,
            n_paths=1,
            T_seconds=spec.T_seconds,
            n_eggs_per_window=spec.n_eggs,
            seed_seq=window_seed,
        )[:, 0, :]
        out[i] = trials
        outside = ~layout.central_registered
        if placement == "field" and outside.any():
            zeros = np.zeros(int(outside.sum()), dtype=np.float64)
            out[i, outside] = pf.draw_seconds("push", zeros, spec.n_eggs, fill_seed)
    return out


def window_features(
    trials: F32,
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    feature_form: str = FEATURE_FORM_IISIGNATURE,
) -> F64:
    """Return the §5.1 feature of each ``(900, N)`` window, ``(M, D)``, as the engine computes it.

    The engine's bridge: :func:`~gcpsig.controls.runners.power_sweep._windows_from_trial_sums` and
    :func:`gcpsig.paths.polynomial_feature.stack_features` at τ_s* and L = 5 in ``feature_form``,
    a chunk at a time.
    """
    rows = []
    for first in range(0, trials.shape[0], chunk_size):
        chunk = np.ascontiguousarray(trials[first : first + chunk_size].transpose(1, 0, 2))
        windows = _windows_from_trial_sums(chunk)
        rows.append(stack_features(windows, tau=TAU, depth=DEFAULT_DEPTH, form=feature_form))
    return np.asarray(np.concatenate(rows), dtype=np.float64)


def event_seconds(
    tiles: pf.EventTiles, placement: str, rho: float, n_eggs: int, seed: np.random.SeedSequence
) -> F32:
    """Draw an event schedule's seconds, ``(tiles · 900, N)``, before §5.3's window is cut in.

    The binomial null at every second under the window placement; under the field placement
    generator (ii) at ``rho`` at every registered second and the binomial null at the others, each
    on its own child of ``seed``.

    Raises
    ------
    ValueError
        If the placement is unknown.
    """
    registered = tiles.registered.reshape(-1)
    if placement == "window":
        return pf.draw_seconds("push", np.zeros(registered.size), n_eggs, seed)
    if placement == "field":
        injected, null = seed.spawn(2)
        out = np.empty((registered.size, n_eggs), dtype=np.float32)
        out[registered] = pf.draw_seconds(
            "spread", np.full(int(registered.sum()), rho), n_eggs, injected
        )
        out[~registered] = pf.draw_seconds("push", np.zeros(int((~registered).sum())), n_eggs, null)
        return out
    raise ValueError(f"unknown placement {placement!r}")


def event_block(
    layout: EventLayout,
    central: F32,
    placement: str,
    rho: float,
    n_eggs: int,
    seed: np.random.SeedSequence,
    *,
    feature_form: str = FEATURE_FORM_IISIGNATURE,
) -> pr.BlockSums:
    """Return one admitted event's block sums at c = 1: its schedule and its five shadows.

    The event's schedule is :func:`event_seconds` with §5.3's window ``central`` cut in at the
    layout's offset; each shadow is the binomial null. Each schedule's tile features are the
    floors' (:func:`~gcpsig.controls.runners.period_floors.tile_features`), summed by production
    (:func:`gcpsig.supervised.period_rule.block_sums`).

    Raises
    ------
    ValueError
        If the period rule leaves the event.
    """
    features = [
        pf.tile_features(trials, depth=DEPTH, tau=TAU, feature_form=feature_form)
        for trials in block_schedules(layout, central, placement, rho, n_eggs, seed)
    ]
    return pr.block_sums([np.stack(features)], pr.feature_groups(DEPTH))


def block_schedules(
    layout: EventLayout,
    central: F32,
    placement: str,
    rho: float,
    n_eggs: int,
    seed: np.random.SeedSequence,
) -> Iterator[F32]:
    """Yield an admitted event's six schedules' ``(tiles, 900, N)`` trial sums, its own first.

    One at a time, so a caller holds one schedule's seconds with the features already computed.
    The event's is :func:`event_seconds` with §5.3's window ``central`` cut in at the layout's
    offset; each shadow is the binomial null; each schedule draws on its own child of ``seed``.
    Each is drawn over the whole schedule and yields the layout's kept positions alone, those the
    rule reads (amendment 2026-12-09, seventh entry): where a tile §5.3's window lies in is taken
    out, the rule reads the window's seconds in the kept tiles only, and the central rule reads it
    whole.

    Raises
    ------
    ValueError
        If the period rule leaves the event.
    """
    if layout.tiles is None or layout.central_first is None or layout.kept is None:
        raise ValueError(f"event {layout.event_id}: the period rule leaves it")
    n_tiles = layout.tiles.registered.shape[0]
    if layout.kept.shape != (n_tiles,) or not layout.kept.any():
        raise ValueError(f"event {layout.event_id}: no kept position among its {n_tiles} tiles")
    for j, schedule_seed in enumerate(seed.spawn(pr.SCHEDULES_PER_BLOCK)):
        if j == 0:
            seconds = event_seconds(layout.tiles, placement, rho, n_eggs, schedule_seed)
            first = layout.central_first
            seconds[first : first + TILE] = central
        else:
            seconds = pf.draw_seconds("push", np.zeros(n_tiles * TILE), n_eggs, schedule_seed)
        yield seconds.reshape(n_tiles, TILE, n_eggs)[layout.kept]


@dataclass(frozen=True, eq=False)
class CentralReading:
    """The central rule on one replicate: §5.3's windows, both samples' features, and Test A."""

    #: ``(M, 900, N)``: every event's §5.3 window, in event order.
    trials: F32
    X: F64
    Y: F64
    outcome: ReplicateOutcome


def central_reading(
    layouts: Sequence[EventLayout],
    spec: _ReplicateSpec,
    placement: str,
    seeds: ReplicateSeeds,
) -> CentralReading:
    """Return the central rule's reading of one replicate, as the event-set engine reads it.

    The event windows are :func:`central_trials`; the baselines the engine's own
    (:func:`~gcpsig.controls.runners.event_set_calibration._simulate_group` at ρ = 0 on the
    baselines' child, the call :func:`~gcpsig.controls.runners.event_set_calibration.
    simulate_replicate` makes); Test A the engine's (:func:`~gcpsig.controls.runners.
    event_set_calibration.replicate_outcome`) at the spec's c and B.
    """
    trials = central_trials(layouts, spec, placement, seeds)
    baselines, _, _ = _simulate_group(
        rho=0.0,
        n_windows=spec.m_events * spec.n_baseline_per_event,
        T_seconds=spec.T_seconds,
        n_eggs=spec.n_eggs,
        depth=spec.depth,
        seed_seq=seeds.baselines,
        chunk_size=spec.chunk_size,
        with_triples=False,
        sub_window_tau=spec.sub_window_tau,
        feature_form=spec.feature_form,
    )
    features = window_features(trials, chunk_size=spec.chunk_size, feature_form=spec.feature_form)
    outcome = replicate_outcome(
        spec,
        ReplicateDraws(
            X=features,
            Y=baselines,
            ev_triples=None,
            bl_triples=None,
            ev_d2=None,
            bl_d2=None,
            ta_seq=seeds.test_a,
            p5_seq=seeds.phase5,
            seed_seq=seeds.root,
        ),
    )
    return CentralReading(trials=trials, X=features, Y=baselines, outcome=outcome)


def run_replicate(
    layouts: Sequence[EventLayout],
    name: str,
    replicate: int,
    plan: ReadingPlan,
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    exploratory_reason: str | None = None,
) -> dict[str, Any]:
    """Draw one replicate of one point and read it through both rules and Test A's decision.

    Returns its record (:data:`RECORD_FIELDS`).

    Raises
    ------
    ValueError
        If the layouts are not the plan's events, or the point or replicate is unknown.
    ProtocolViolationError
        If the plan's B is below 10,000 without ``exploratory_reason``.
    """
    require_prereg_permutations(
        plan.n_permutations,
        context="§6.8.7 period reading",
        exploratory_reason=exploratory_reason,
    )
    admitted = [layout for layout in layouts if layout.tiles is not None]
    if len(layouts) != plan.m_events or len(admitted) != plan.period_events:
        raise ValueError(
            f"{len(layouts)} events, {len(admitted)} the period rule reads, against the plan's "
            f"{plan.m_events} and {plan.period_events}"
        )
    p = point(name)
    spec = replicate_spec(plan, name, replicate, chunk_size=chunk_size)
    seeds = replicate_seeds(spec)
    reading = central_reading(layouts, spec, p.placement, seeds)
    central, centrals = reading.outcome, reading.trials
    del reading
    blocks = []
    index = {layout.event_id: i for i, layout in enumerate(layouts)}
    for layout, event_seed in zip(admitted, seeds.tiles.spawn(len(admitted)), strict=True):
        blocks.append(
            event_block(
                layout,
                centrals[index[layout.event_id]],
                p.placement,
                spec.rho,
                spec.n_eggs,
                event_seed,
                feature_form=spec.feature_form,
            )
        )
    period = pr.run_period_test(
        stack_blocks(blocks).at_c(plan.c_phi, depth=DEPTH),
        depth=DEPTH,
        n_permutations=plan.n_permutations,
        seed=int(seeds.permutations.generate_state(1)[0]),
        exploratory_reason=exploratory_reason,
    )
    p_decision, carrier = pr.combined_p(central.test_a_p, period.p_pair)
    return {
        "point": name,
        "replicate": int(replicate),
        "p_central": float(central.test_a_p),
        "statistic_central": float(central.test_a_mmd),
        "p_keep": float(period.p_keep),
        "p_flip": float(period.p_flip),
        "p_pair": float(period.p_pair),
        "carrying_half": period.carrying_half,
        "statistic_keep": float(period.statistic_keep),
        "statistic_flip": float(period.statistic_flip),
        "p_decision": float(p_decision),
        "carrier": carrier,
        **feature_form_echo(spec.feature_form, tau=TAU),
    }


# ---------------------------------------------------------------------------
# A record, read again
# ---------------------------------------------------------------------------


def decision_of(record: Mapping[str, Any]) -> tuple[float, str, float, str]:
    """Return a record's pair, its carrying half, its decision p and the rule carrying it.

    Read from its three p alone by production's :func:`~gcpsig.supervised.period_rule.pair_p` and
    :func:`~gcpsig.supervised.period_rule.combined_p`.

    Raises
    ------
    KeyError, TypeError, ValueError
        If a p is missing, not a number, or outside (0, 1].
    """
    p_pair, half = pr.pair_p(float(record["p_keep"]), float(record["p_flip"]))
    p_decision, rule = pr.combined_p(float(record["p_central"]), p_pair)
    return p_pair, half, p_decision, rule


def record_failures(record: Mapping[str, Any]) -> list[str]:
    """Return every way a record is not what its own three p give; empty if none."""
    where = f"{record.get('point')!r} replicate {record.get('replicate')!r}"
    # A record written before amendment 2026-12-10 (sixth entry), a dated pilot's, states no
    # form, and reads here; the composition refuses one not in the plan's form.
    missing = [f for f in RECORD_FIELDS if f not in record and f not in FEATURE_FORM_FIELDS]
    if missing:
        return [f"{where}: no {missing}"]
    if record["point"] not in _POINT or type(record["replicate"]) is not int:
        return [f"{where}: not a replicate of a point"]
    try:
        p_pair, half, p_decision, rule = decision_of(record)
    except (KeyError, TypeError, ValueError) as unreadable:
        return [f"{where}: unreadable ({unreadable})"]
    failures = []
    if (record["p_pair"], record["carrying_half"]) != (p_pair, half):
        failures.append(f"{where}: its pair is not its halves'")
    if (record["p_decision"], record["carrier"]) != (p_decision, rule):
        failures.append(f"{where}: its decision is not its central p's and pair's")
    return failures


# ---------------------------------------------------------------------------
# The task table and the composition
# ---------------------------------------------------------------------------


def task_index(name: str, replicate: int, n_replicates: int = N_REPLICATES) -> int:
    """Return the task that draws ``replicate`` of point ``name``.

    Raises
    ------
    ValueError
        If the point is unknown or the replicate lies outside ``[0, n_replicates)``.
    """
    p = point(name)
    if not 0 <= replicate < n_replicates:
        raise ValueError(f"no task draws replicate {replicate} of {name!r}")
    return POINTS.index(p) * n_replicates + replicate


def task_of(index: int, n_replicates: int = N_REPLICATES) -> tuple[str, int]:
    """Return the point and replicate task ``index`` draws.

    Raises
    ------
    ValueError
        If ``index`` lies outside ``[0, len(POINTS) · n_replicates)``.
    """
    if not 0 <= index < len(POINTS) * n_replicates:
        raise ValueError(f"task {index} lies outside the table's {len(POINTS) * n_replicates}")
    return POINTS[index // n_replicates].name, index % n_replicates


def pilot_tasks(n_replicates: int = N_REPLICATES) -> list[int]:
    """Return the pilot's tasks: :data:`PILOT_REPLICATES` of each point, the full run's own."""
    return [task_index(p.name, r, n_replicates) for p in POINTS for r in PILOT_REPLICATES]


Records = Mapping[str, Sequence[Mapping[str, Any]]]


def due_tasks(records: Records, n_replicates: int = N_REPLICATES) -> list[int]:
    """Return every task not yet recorded, in table order; ``[]`` once the reading is complete."""
    due: list[int] = []
    for p in POINTS:
        done = {int(r["replicate"]) for r in records.get(p.name, ())}
        due.extend(
            task_index(p.name, r, n_replicates) for r in range(n_replicates) if r not in done
        )
    return due


@dataclass(frozen=True)
class PointReading:
    """One point's replicates read: Test A's decision p, and each rule's own p on the same draws."""

    point: str
    placement: str
    anchor: str
    rho: float
    replicates: int
    #: Test A's decision p (§5.3, item 6) below α: the reading's power.
    decision_rejections: int
    decision_power: float
    decision_power_ci: tuple[float, float]
    #: The central rule's p and the period rule's pair below α, on the same replicates.
    central_rejections: int
    central_power: float
    pair_rejections: int
    pair_power: float
    #: How many replicates each rule carried (§5.3, item 6: the central rule on a tie).
    carried_by: dict[str, int]


@dataclass(frozen=True)
class PeriodReadingResult:
    """The verdict's result: the echo, every record by point, and each point's reading.

    No pass or fail: the reading gates nothing (§6.8.7, amendment 2026-11-30, third entry).
    """

    config_echo: dict[str, Any]
    records: dict[str, list[dict[str, Any]]]
    points: dict[str, PointReading]


def read_point(name: str, rows: Sequence[Mapping[str, Any]], plan: ReadingPlan) -> PointReading:
    """Read one point's records: each replicate's decision re-derived from its three p.

    Raises
    ------
    ValueError
        If there is no record, or one is unreadable.
    """
    if not rows:
        raise ValueError(f"{name}: no record")
    p = point(name)
    decisions = [decision_of(r) for r in rows]
    n = len(rows)
    k_decision = sum(d[2] < ALPHA for d in decisions)
    k_central = sum(float(r["p_central"]) < ALPHA for r in rows)
    k_pair = sum(d[0] < ALPHA for d in decisions)
    return PointReading(
        point=name,
        placement=p.placement,
        anchor=p.anchor,
        rho=plan.rho(p.anchor),
        replicates=n,
        decision_rejections=k_decision,
        decision_power=k_decision / n,
        decision_power_ci=wilson_ci(k_decision, n),
        central_rejections=k_central,
        central_power=k_central / n,
        pair_rejections=k_pair,
        pair_power=k_pair / n,
        carried_by={rule: sum(d[3] == rule for d in decisions) for rule in ("central", "period")},
    )


def compose_period_reading(records: Records, *, plan: ReadingPlan) -> PeriodReadingResult:
    """Compose the verdict from every replicate's record, refusing while a task is due.

    Raises
    ------
    ValueError
        If a task is still due, a point holds a replicate twice or one outside the plan's count,
        a record is of another point, or a record is not what its own p give
        (:func:`record_failures`).
    """
    unknown = sorted(set(records) - set(_POINT))
    if unknown:
        raise ValueError(f"records of points the reading does not have: {unknown}")
    due = due_tasks(records, plan.n_replicates)
    if due:
        raise ValueError(f"{len(due)} tasks still due, from task {due[0]}")
    composed: dict[str, list[dict[str, Any]]] = {}
    points: dict[str, PointReading] = {}
    for p in POINTS:
        rows = sorted((dict(r) for r in records[p.name]), key=lambda r: int(r["replicate"]))
        if [int(r["replicate"]) for r in rows] != list(range(plan.n_replicates)):
            raise ValueError(
                f"{p.name}: replicates are not 0 to {plan.n_replicates - 1}, once each"
            )
        failures: list[str] = []
        form = feature_form_echo(plan.feature_form, tau=TAU)
        for row in rows:
            if row.get("point") != p.name:
                failures.append(f"{p.name}: replicate {row['replicate']} is another point's")
            else:
                failures.extend(record_failures(row))
                if {key: row.get(key) for key in form} != form:
                    failures.append(
                        f"{p.name}: replicate {row['replicate']} is not in the plan's feature form"
                    )
        if failures:
            raise ValueError(f"records that do not read: {failures[:5]}")
        composed[p.name] = rows
        points[p.name] = read_point(p.name, rows, plan)
    return PeriodReadingResult(config_echo=plan_echo(plan), records=composed, points=points)


def _plain(value: Any) -> Any:
    """Return ``value`` as JSON reads it back: tuples as lists."""
    return json.loads(json.dumps(value))


def period_reading_verdict_failures(
    envelope: Mapping[str, Any],
    *,
    c_phi: float | None,
    n_eggs: int | None,
    rho_star: float | None,
    m_events: int | None,
    period_events: int | None,
    calendar_sha256: str | None,
    left: Mapping[str, Any] | None,
    registry_sha256: str | None = None,
) -> list[str]:
    """Return every way ``envelope`` is not a verdict :func:`compose_period_reading` wrote.

    Its control id is :data:`CONTROL_ID`. Its c, N, ρ* and M are the event-set verdict's
    (``c_phi``, ``n_eggs``, ``rho_star``, ``m_events``), and the events the period rule reads, the
    registry's digest (or the calendar's, for floors drawn on it before amendment 2026-12-08,
    twenty-ninth entry) and the events it leaves the period floors' verdict's (``period_events``,
    ``registry_sha256``, ``calendar_sha256``, ``left``), so the reading, the central curve and the
    floors read one event set; each is ``None`` where its verdict is absent or holds none, and is
    then not compared. Every record is read again (:func:`record_failures`) and every point
    recomposed from them, each replicate's decision from its three p by production's functions; a
    stored value that is not what the records give fails. Empty if none. The echo against the
    registered construction is the gate's (:data:`REGISTERED_ECHO`).
    """
    if envelope.get("control_id") != CONTROL_ID:
        return [f"its control id is {envelope.get('control_id')!r}, not {CONTROL_ID!r}"]
    result = envelope.get("result")
    if not isinstance(result, Mapping):
        return ["it has no result"]
    echo, records = result.get("config_echo"), result.get("records")
    if not isinstance(echo, Mapping) or not isinstance(records, Mapping):
        return ["its result lacks the echo or the records"]
    try:
        plan = plan_of(echo)
    except (KeyError, TypeError, ValueError) as unreadable:
        return [f"its echo is not a plan ({unreadable})"]
    failures: list[str] = []
    against = (
        ("c_phi", plan.c_phi, c_phi, "the selected c"),
        ("n_eggs", plan.n_eggs, n_eggs, "N_cal"),
        ("rho_star", plan.rho_star, rho_star, "the event-set verdict's final rho*"),
        ("m_events", plan.m_events, m_events, "the event-set verdict's M"),
        ("period_events", plan.period_events, period_events, "the period floors' events"),
    )
    for key, read, want, whose in against:
        if want is not None and read != want:
            failures.append(f"it read {key} = {read!r}, not {whose} {want!r}")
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
        recomposed = compose_period_reading(records, plan=plan)
    except (KeyError, TypeError, ValueError) as unreadable:
        return [f"its records do not compose ({unreadable})"]
    stored = _plain(asdict(recomposed))
    for key in ("points", "config_echo"):
        if _plain(result.get(key)) != stored[key]:
            failures.append(f"its {key} are not what its records compose to")
    return failures


def echo_deviations(echo: Mapping[str, Any]) -> list[str]:
    """Return each key of :data:`REGISTERED_ECHO` an echo does not hold at its registered value."""
    return [
        f"{key}: expected {want!r}, got {echo.get(key, '<missing>')!r}"
        for key, want in REGISTERED_ECHO.items()
        if _plain(echo.get(key)) != _plain(want)
    ]


# ---------------------------------------------------------------------------
# The dated pilot (the owner's decision of 2026-12-03)
# ---------------------------------------------------------------------------

#: The pilot's seed. A dated measurement carries its own, fixed in code before any replicate and
#: recorded with the result (CLAUDE.md; amendment 2026-10-08). The pilot's plan is at it, so every
#: replicate's root is ``[MEASUREMENT_SEED, slot, ρ, c, replicate]`` (the engine's
#: ``_replicate_seed_seq``) where the lock-in run's is ``[RNG_SEED, …]``: the pilot draws none of
#: the lock-in run's streams.
MEASUREMENT_SEED: Final[int] = 2026120302
#: The pilot summary's id, where a verdict carries its control id. It is not :data:`CONTROL_ID` and
#: the lock-in gate knows no such id, so a summary placed among the verdicts refuses lock-in.
MEASUREMENT_ID: Final[str] = "§6.8.7 period reading pilot, a dated measurement of 2026-12-03"
#: The pilot summary's file name under the pilot's directory; never :data:`VERDICT_FILE`.
MEASUREMENT_FILE: Final[str] = "pilot_summary.json"
#: The pilot's task table, in task order: task k draws ``MEASUREMENT_TASKS[k]``, a point and a
#: replicate, :data:`PILOT_REPLICATES` of each point. Eight tasks.
MEASUREMENT_TASKS: Final[tuple[tuple[str, int], ...]] = tuple(
    (p.name, r) for p in POINTS for r in PILOT_REPLICATES
)
#: The keys of a pilot task's record file: its commit, plan and seed, its task, what it cost
#: (:func:`~gcpsig.controls.runners._verdict.run_provenance`), and the replicate's record.
MEASUREMENT_ROW_KEYS: Final[frozenset[str]] = frozenset(
    {"git_commit", "plan_sha256", "seed", "task", "provenance", "record"}
)
#: What the pilot can and cannot say, carried in its summary.
MEASUREMENT_NOTE: Final[str] = (
    "A dated measurement before R, at its own seed and §9's provisional c and rho*: Atlas's time "
    "and memory a task, and whether a replicate runs end to end and the verdict's audit reads its "
    "record. Two replicates a point learn no power. It is not §6.8.7's reading, draws none of the "
    "lock-in run's streams, and gates nothing."
)


def measurement_task(index: int) -> tuple[str, int]:
    """Return the point and replicate the pilot's task ``index`` draws.

    Raises
    ------
    ValueError
        If ``index`` is not an int in ``[0, len(MEASUREMENT_TASKS))``.
    """
    if type(index) is not int or not 0 <= index < len(MEASUREMENT_TASKS):
        raise ValueError(f"the pilot has tasks 0 to {len(MEASUREMENT_TASKS) - 1}; got {index!r}")
    return MEASUREMENT_TASKS[index]


@dataclass(frozen=True)
class ReadingPilotSummary:
    """The pilot's summary: what each task cost, and the verdict's audit of each record.

    Not a verdict and not a reading: no point's power is reported, only counts of two.
    """

    #: :data:`MEASUREMENT_ID`.
    measurement: str
    #: :data:`MEASUREMENT_SEED`, recorded with the result.
    seed: int
    #: The plan's echo (:func:`plan_echo`), its seed the pilot's.
    config_echo: dict[str, Any]
    #: Each task in table order: its point and replicate, its provenance, and its three p.
    tasks: list[dict[str, Any]]
    #: The tasks' wall time and peak memory (:func:`~gcpsig.controls.runners._verdict.cost_of`).
    cost: dict[str, Any]
    #: Every way a record is not what its own three p give, by the verdict's audit
    #: (:func:`record_failures`): empty when every record reads.
    record_failures: list[str]
    #: Each point's replicates, and how many the decision p, the central p and the pair rejected,
    #: and which rule carried each (:func:`read_point`'s counts): counts of two, not powers.
    counts: dict[str, dict[str, Any]]
    note: str = MEASUREMENT_NOTE


def summarise_pilot(rows: Sequence[Mapping[str, Any]], *, plan: ReadingPlan) -> ReadingPilotSummary:
    """Summarise the pilot's task records (:data:`MEASUREMENT_ROW_KEYS`), refusing while one is due.

    Raises
    ------
    ValueError
        If the plan is not at :data:`MEASUREMENT_SEED`, a row is malformed, of another seed, not
        its task's point and replicate, or a task's twice, or a task is not yet recorded.
    """
    if plan.seed != MEASUREMENT_SEED:
        raise ValueError(
            f"the pilot reads at its seed {MEASUREMENT_SEED}; the plan is at {plan.seed}"
        )
    by_task: dict[int, Mapping[str, Any]] = {}
    for row in rows:
        if set(row) != MEASUREMENT_ROW_KEYS:
            raise ValueError(f"a pilot row holds {sorted(row)}, not {sorted(MEASUREMENT_ROW_KEYS)}")
        task = row["task"]
        name, replicate = measurement_task(task)
        record = row["record"]
        if not isinstance(record, Mapping) or (record.get("point"), record.get("replicate")) != (
            name,
            replicate,
        ):
            raise ValueError(f"task {task}'s record is not {name} replicate {replicate}")
        if row["seed"] != plan.seed or task in by_task:
            raise ValueError(f"task {task}: another seed's row, or the task's second")
        by_task[task] = row
    due = [k for k in range(len(MEASUREMENT_TASKS)) if k not in by_task]
    if due:
        raise ValueError(f"the pilot's tasks {due} are not yet recorded")
    failures: list[str] = []
    tasks: list[dict[str, Any]] = []
    for k, (name, replicate) in enumerate(MEASUREMENT_TASKS):
        record = by_task[k]["record"]
        failures.extend(record_failures(record))
        tasks.append(
            {
                "task": k,
                "point": name,
                "replicate": replicate,
                "provenance": dict(by_task[k]["provenance"]),
                **{key: record[key] for key in ("p_central", "p_keep", "p_flip", "p_decision")},
                "carrier": record["carrier"],
            }
        )
    counts: dict[str, dict[str, Any]] = {}
    if not failures:
        for p in POINTS:
            rows_of = [
                by_task[k]["record"] for k, (n, _) in enumerate(MEASUREMENT_TASKS) if n == p.name
            ]
            read = read_point(p.name, rows_of, plan)
            counts[p.name] = {
                "replicates": read.replicates,
                "decision_rejections": read.decision_rejections,
                "central_rejections": read.central_rejections,
                "pair_rejections": read.pair_rejections,
                "carried_by": read.carried_by,
            }
    return ReadingPilotSummary(
        measurement=MEASUREMENT_ID,
        seed=MEASUREMENT_SEED,
        config_echo=plan_echo(plan),
        tasks=tasks,
        cost=cost_of([by_task[k]["provenance"] for k in range(len(MEASUREMENT_TASKS))]),
        record_failures=failures,
        counts=counts,
    )
