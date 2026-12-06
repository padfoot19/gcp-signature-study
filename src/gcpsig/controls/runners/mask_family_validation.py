r"""§6.9.9's validation: Phase 5's (v) edge at the battery geometry, and §6.9.9's power there.

Implements amendment 2026-12-03 (first and second entries), the validation §9.4 records as
§6.9.9's own and §10 keys its demotion to:

- **The geometry** is §9.4's battery geometry (amendment 2026-11-21, second entry), read from the
  battery calibration's own plan (:func:`events_from_battery_plan`): the main set's events, each
  roster from the egg-host table thinned to 65 eggs a year, families from §6.9.1's map, each event
  with :data:`BASELINES_PER_EVENT` baseline windows on its roster, all 900 s and all valid.
- **The simulations** (:func:`draw_set`). *Genuine*: generator (v) on every egg of the event
  window, its balanced signs at random. *Instrumental*: generator (v) on the PEAR and Orion eggs
  only, their balanced signs from a synthetic phase map, every other egg independent. Each event's
  per-pair magnitude is ``multiple · ρ_w(N, 900)``, N its roster's size. An egg (v) loads is drawn
  from its Gaussian construction, every other trial from the binomial null, as the battery's
  harness draws an injected egg.
- **The point** (:func:`next_runs`, :func:`compose_validation`): the multiple at which Phase 5's
  central reading's p rejects the genuine simulation at 0.05 in 0.80 of sets (the second entry),
  found by §9.2's period-floor rule: :data:`GRID_POINTS` multiples log-spaced from half to twice
  a provisional point, :data:`SEARCH_SETS` sets a multiple, the crossing by
  :func:`gcpsig.controls.runners.period_floors.read_crossing`, and :data:`EXTENSION` more multiples
  on the side it falls short of where there is none.
- **The reading.** :data:`FINAL_SETS` sets of each simulation at the crossing. §6.9.9 passes when
  its magnitude tier fires on at least 0.80 of the instrumental sets and its genuine rate is not
  shown above 0.05 by a one-sided exact binomial test at 0.05 (§9.1's reading). Both rates are read
  over all sets. Where no crossing is found after the extension, the validation cannot be read and
  fails, as a power shortfall does (§10).

**Phase 5's null in a set** is a table keyed by egg count (:func:`null_table`), not each window's
own draws: every window here is all-valid, so a window's own null is the table's at its count,
and the table is §6.7's standardised construction's limit for such windows (amendment
2026-11-27). Phase 5 reads it as a calibration's, with :data:`PHASE5_REASON`.

**At lock-in** the gate reads the verdict through :func:`validation_verdict_failures`, which
replays the schedule from the verdict's own records and recomposes it, and audits its echo against
:data:`REGISTERED_ECHO`. A verdict that fails, does not read, or is missing demotes §6.9.9 under
§10 (``gcpsig.controls.runners.aggregator``, ``LockInVerdict.demoted_tests``).

References
----------
- ``docs/pre_registration.md`` §6.9.9 ("The validation"), §9.4, §10, §6.7.
- ``docs/amendments.md`` 2026-11-21 (second entry); 2026-11-27; 2026-11-28 (second entry);
  2026-11-30 (first entry); 2026-12-03 (first and second entries).
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Final, Literal, TypeGuard

import numpy as np
import numpy.typing as npt
from scipy.stats import binom

from gcpsig.alternatives import mask_family as mf
from gcpsig.config import RNG_SEED
from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.runners import period_floors as pf
from gcpsig.controls.runners.event_set_calibration import wilson_ci
from gcpsig.mmd.permutation import B_PREREG, require_prereg_permutations
from gcpsig.network.inputs import CentralWindows
from gcpsig.network.phase5 import NullTable, build_null_table, phase5_joint_headline
from gcpsig.paths.window import Window

#: The lock-in verdict's control id.
CONTROL_ID: Final[str] = "§6.9.9 (validation)"
#: The run's seed stream, apart from every other.
STREAM: Final[int] = 9_909
Simulation = Literal["genuine", "instrumental"]
SIMULATIONS: Final[tuple[Simulation, Simulation]] = ("genuine", "instrumental")
#: The battery's window and baselines (scripts/study1_battery_calibration.py).
T_SECONDS: Final[int] = 900
BASELINES_PER_EVENT: Final[int] = 10
#: The battery geometry's name in the battery calibration's plan.
GEOMETRY: Final[str] = "main_thinned"
#: §9.2's period-floor rule's counts and grid (amendment 2026-11-30, first entry).
SEARCH_SETS: Final[int] = pf.SEARCH_SETS
FINAL_SETS: Final[int] = pf.FINAL_SETS
GRID_POINTS: Final[int] = pf.GRID_POINTS
GRID_STEP: Final[float] = pf.GRID_STEP
EXTENSION: Final[int] = pf.EXTENSION
TARGET: Final[float] = pf.TARGET
ALPHA: Final[float] = 0.05
#: Draws a key of the null table: the §6.8.2 study's (docs/phase6_diagnostics.md 2026-11-28).
TABLE_DRAWS: Final[int] = 1_000_000
#: The provisional point the search is centred on, fixed before R by the design measurement
#: (``docs/alternatives_diagnostics.md`` 2026-12-04): Phase 5's central reading's 0.80 crossing for
#: the genuine simulation at the battery geometry, 8.739 × ρ_w. The lock plan is written at it.
PROVISIONAL_POINT: Final[float] = 8.739
#: The seed stream of the plan the validation's lock-in run reads: the battery lock's central plan,
#: built at ``lock_seed("central")`` of ``scripts/study1_battery_lockin.py``, whose
#: ``STREAMS["central"]`` this is (amendment 2026-12-06, second entry). Typed here because a script
#: is not importable from a module; ``tests/controls/runners/test_mask_family_validation.py`` pins
#: :func:`battery_lock_central_seed` to that function.
BATTERY_LOCK_CENTRAL_STREAM: Final[int] = 9_401
PHASE5_REASON: Final[str] = (
    "§6.9.9's validation (amendment 2026-12-03): a calibration set of all-valid windows, Phase 5 "
    "read against a null table keyed by egg count, each key the window's own null at its count"
)

_TRIAL_MEAN: Final[float] = 100.0
_TRIAL_SD: Final[float] = math.sqrt(50.0)
_DRAW_SIGN, _DRAW_PHASE, _DRAW_PHASE5, _DRAW_MASK = 1, 2, 3, 4


@dataclass(frozen=True)
class ValidationEvent:
    """One event of the battery geometry: its window's start, its roster and their families."""

    event_id: int
    t_start: datetime
    eggs: tuple[int, ...]
    families: tuple[str, ...]


def events_from_battery_plan(plan: Mapping[str, Any]) -> tuple[ValidationEvent, ...]:
    """Return the battery calibration plan's battery-geometry events.

    Raises
    ------
    ValueError
        If the plan holds no :data:`GEOMETRY` geometry, or an event's families are not one an egg.
    """
    geometries = {str(g["name"]): g for g in plan.get("geometries", [])}
    if GEOMETRY not in geometries:
        raise ValueError(f"the plan holds no {GEOMETRY!r} geometry: {sorted(geometries)}")
    out = []
    for e in geometries[GEOMETRY]["events"]:
        eggs, fams = tuple(int(x) for x in e["eggs"]), tuple(str(f) for f in e["families"])
        if len(eggs) != len(fams):
            raise ValueError(f"event {e['event_id']} has {len(eggs)} eggs and {len(fams)} families")
        out.append(
            ValidationEvent(int(e["event_id"]), datetime.fromisoformat(e["t_start"]), eggs, fams)
        )
    return tuple(out)


def battery_lock_central_seed() -> int:
    """Return the seed the battery lock's central plan is built at, drawn from ``RNG_SEED``.

    ``scripts/study1_battery_lockin.py``'s ``lock_seed("central")``: one draw of
    ``SeedSequence(RNG_SEED, spawn_key=(9_401,))``. Its ``plan`` step refuses a central plan built
    at another seed, and a §6.9.9 validation run on another plan than that one.
    """
    seq = np.random.SeedSequence(RNG_SEED, spawn_key=(BATTERY_LOCK_CENTRAL_STREAM,))
    return int(seq.generate_state(1)[0])


def lock_plan_failures(
    *, provisional: float, battery_plan: Mapping[str, Any], exploratory_reason: str | None
) -> list[str]:
    """Return why a validation plan may not be the lock-in run's; ``[]`` if it may, or is a pilot.

    The lock-in run is a plan with no exploratory reason, which is what the gate reads
    (:data:`REGISTERED_ECHO`). Two of its values are fixed before it starts, and a run on either
    other value would be refused only at the end, at K or at the battery lock, after its 2,200 or
    more sets (seven search multiples of 200, then 400 of each simulation):

    - **the provisional point**, :data:`PROVISIONAL_POINT`, which the design measurement fixed
      before R (``docs/alternatives_diagnostics.md`` 2026-12-04) and the gate's echo audit holds;
    - **the plan**, the battery lock's central plan, built at :func:`battery_lock_central_seed`
      (amendment 2026-12-06, second entry: the validation is read on the rosters the battery's
      power cells and nulls are read on). The plan's ``seed`` is the draw its rosters were thinned
      at (``scripts/study1_battery_calibration.py``); the battery lock's ``plan`` step checks the
      same field of the plan it reads, and the validation's digest against that plan's.

    A plan with an exploratory reason is a pilot, which the gate refuses as a verdict, and is free
    of both.
    """
    if exploratory_reason is not None:
        return []
    failures = []
    if not _number(provisional) or float(provisional) != PROVISIONAL_POINT:
        failures.append(
            f"the provisional point {provisional!r} is not the design measurement's "
            f"{PROVISIONAL_POINT} (docs/alternatives_diagnostics.md 2026-12-04)"
        )
    seed, want = battery_plan.get("seed"), battery_lock_central_seed()
    if not _number(seed) or seed != want:
        failures.append(
            f"the battery plan was built at seed {seed!r}, not the battery lock's central seed "
            f"{want} (amendment 2026-12-06, second entry)"
        )
    return failures


def family_lookup(events: Sequence[ValidationEvent]) -> mf.FamilyOf:
    """§6.9.1's lookup for the geometry: an egg's family at its event's window."""
    table = {(egg, e.t_start): f for e in events for egg, f in zip(e.eggs, e.families, strict=True)}
    return lambda egg, when: table.get((egg, when), "other")


#: The null table's seed: each key draws from ``SeedSequence([TABLE_SEED, n, 900])``.
TABLE_SEED: Final[int] = RNG_SEED + STREAM


def null_table(events: Sequence[ValidationEvent], *, draws: int = TABLE_DRAWS) -> NullTable:
    """Return Phase 5's null table for every roster size of the geometry, at 900 s."""
    return build_null_table(
        sorted({len(e.eggs) for e in events}), T_SECONDS, draws=draws, seed=TABLE_SEED
    )


def _seq(*parts: int) -> np.random.SeedSequence:
    return np.random.SeedSequence(RNG_SEED, spawn_key=(STREAM, *parts))


def balanced_signs(n: int, rng: np.random.Generator) -> npt.NDArray[np.float64]:
    """Return generator (v)'s balanced signs for ``n`` eggs, in a random order.

    Half +1, half −1, and one 0 where ``n`` is odd, so they sum to exactly 0.
    """
    half = n // 2
    signs = np.concatenate([np.ones(half), -np.ones(half), np.zeros(n - 2 * half)])
    return rng.permutation(signs)


def loadings(
    event: ValidationEvent,
    simulation: Simulation,
    rho: float,
    *,
    sign_rng: np.random.Generator,
    phase_rank: Mapping[int, float],
) -> npt.NDArray[np.float64]:
    """Return each egg's generator-(v) loading ``sᵢ·√ρ`` in the event window.

    An egg the simulation does not load has 0.
    *Genuine*: every egg, balanced signs at random. *Instrumental*: the PEAR and Orion eggs,
    balanced among them in the order of the synthetic phase map ``phase_rank`` (an egg's rank, the
    same in every event of a set): the first half +1, the rest −1, the middle one 0 where odd.
    """
    n = len(event.eggs)
    out = np.zeros(n)
    if simulation == "genuine":
        out = balanced_signs(n, sign_rng)
    else:
        det = [k for k, f in enumerate(event.families) if f in mf.DETERMINISTIC_FAMILIES]
        order = sorted(det, key=lambda k: phase_rank[event.eggs[k]])
        half = len(order) // 2
        for i, k in enumerate(order):
            out[k] = 1.0 if i < half else (-1.0 if i >= len(order) - half else 0.0)
    return out * math.sqrt(rho)


def _window(event: ValidationEvent, sums: npt.NDArray[np.float32]) -> Window:
    valid = np.ones(sums.shape, dtype=bool)
    return Window(
        t_start=event.t_start,
        duration_seconds=T_SECONDS,
        egg_ids=event.eggs,
        trial_sums=sums,
        valid_mask=valid,
        out_of_bound=np.zeros_like(valid),
        roster_egg_ids=event.eggs,
    )


def draw_set(
    events: Sequence[ValidationEvent], simulation: Simulation, multiple: float, replicate: int
) -> CentralWindows:
    """Draw one set: each event's window under the simulation and its null baselines.

    Every stream is drawn whatever the multiple and the simulation, so a set's null draws are the
    same across both (common random numbers).

    Raises
    ------
    ValueError
        If an event's magnitude reaches 1, where (v)'s loading is undefined.
    """
    rank_rng = np.random.default_rng(_seq(replicate, _DRAW_PHASE))
    phase_rank = {
        egg: float(rank_rng.random()) for egg in sorted({g for e in events for g in e.eggs})
    }
    sign_rng = np.random.default_rng(_seq(replicate, _DRAW_SIGN))
    windows: list[Window] = []
    baselines: list[Window] = []
    owners: list[int] = []
    for k, event in enumerate(events):
        n = len(event.eggs)
        rho = multiple * rho_window_equivalent(n, T_SECONDS)
        if not 0.0 <= rho < 1.0:
            raise ValueError(f"event {event.event_id}: rho = {rho} is outside [0, 1)")
        load = loadings(event, simulation, rho, sign_rng=sign_rng, phase_rank=phase_rank)
        for w in range(1 + BASELINES_PER_EVENT):
            draws = np.random.default_rng(_seq(replicate, 0, k, w))
            sums = draws.binomial(200, 0.5, size=(T_SECONDS, n)).astype(np.float32)
            eps = draws.standard_normal((T_SECONDS, n))
            common = draws.standard_normal((T_SECONDS, 1))
            if w == 0:
                cols = load != 0.0
                z = common * load[cols] + np.sqrt(1.0 - load[cols] ** 2) * eps[:, cols]
                sums[:, cols] = (_TRIAL_MEAN + _TRIAL_SD * z).astype(np.float32)
                windows.append(_window(event, sums))
            else:
                baselines.append(_window(event, sums))
                owners.append(k)
    return CentralWindows(
        events=tuple(windows),
        baselines=tuple(baselines),
        baseline_events=tuple(owners),
        event_ids=tuple(e.event_id for e in events),
        fell_back=(),
    )


def read_set(
    events: Sequence[ValidationEvent],
    simulation: Simulation,
    multiple: float,
    replicate: int,
    *,
    table: NullTable,
    phase5: bool = True,
    mask: bool = True,
    n_permutations: int = B_PREREG,
    exploratory_reason: str | None = None,
) -> dict[str, Any]:
    """Draw one set and read what its stage needs: Phase 5's joint headline p, §6.9.9's tier.

    The search reads Phase 5 alone and the final runs §6.9.9 alone (``phase5``, ``mask``); a field
    not read is ``None``. Phase 5 is :func:`gcpsig.network.phase5.phase5_joint_headline`, the joint
    headline :func:`~gcpsig.network.phase5.run_phase5` reports, without its other eight tests.

    Raises
    ------
    ProtocolViolationError
        If ``n_permutations`` is below §7's B without an ``exploratory_reason``.
    ValueError
        If neither reading is asked for.
    """
    if not (phase5 or mask):
        raise ValueError("a set reads Phase 5, §6.9.9, or both")
    # Phase 5 is always handed the table's reason, which it also reads as licence for fewer
    # permutations; so the B floor is held here, before anything is drawn.
    require_prereg_permutations(
        n_permutations, context="§6.9.9's validation set", exploratory_reason=exploratory_reason
    )
    central = draw_set(events, simulation, multiple, replicate)
    record: dict[str, Any] = {
        "simulation": simulation,
        "multiple": float(multiple),
        "replicate": int(replicate),
        "phase5_p": None,
        "mask_p": None,
        "mask_fires": None,
        "mask_statistic": None,
    }
    if phase5:
        headline = phase5_joint_headline(
            central.events,
            central.baselines,
            B=n_permutations,
            seed=int(_seq(replicate, _DRAW_PHASE5).generate_state(1)[0]),
            exploratory_reason=PHASE5_REASON if exploratory_reason is None else exploratory_reason,
            null_draws=None,
            null_table=table,
            baseline_events=central.baseline_events,
        )
        record["phase5_p"] = float(headline.p_value)
    if mask:
        result = mf.run_mask_family_test(
            mf.central_excesses(central, family_lookup(events)).blocks,
            seed=_seq(replicate, _DRAW_MASK),
            n_permutations=n_permutations,
            exploratory_reason=exploratory_reason,
            n_boot=100,
        )
        record.update(
            mask_p=float(result.p_value),
            mask_fires=bool(result.magnitude_fires),
            mask_statistic=float(result.statistic),
        )
    return record


# ---------------------------------------------------------------------------
# The schedule: the search, its extension, and the final reading
# ---------------------------------------------------------------------------

Stage = Literal["search", "extension", "final"]
Runs = Mapping[str, Sequence[Mapping[str, Any]]]


@dataclass(frozen=True)
class RunSpec:
    """One run to make: a stage of one simulation at one multiple, its sets."""

    stage: Stage
    simulation: Simulation
    multiple: float
    sets: int
    key: int

    @property
    def name(self) -> str:
        """The run's name, which its records file carries."""
        return f"{self.stage}_{self.simulation}_{self.key:+d}"


def multiple_at(provisional: float, exponent: int) -> float:
    """Return the multiple ``exponent`` grid steps from the provisional point."""
    return float(provisional * GRID_STEP**exponent)


def _curve(runs: Runs, names: Sequence[str]) -> list[tuple[float, int, int]]:
    out = []
    for name in names:
        records = runs[name]
        out.append(
            (
                float(records[0]["multiple"]),
                sum(float(r["phase5_p"]) < ALPHA for r in records),
                len(records),
            )
        )
    return out


def crossing(runs: Runs, provisional: float) -> pf.Crossing | None:
    """Return the search's crossing from the completed runs, or ``None`` while one is due."""
    half = GRID_POINTS // 2
    search = [f"search_genuine_{k:+d}" for k in range(-half, half + 1)]
    if any(n not in runs for n in search):
        return None
    found = pf.read_crossing(_curve(runs, search))
    if found.short is None:
        return found
    side = 1 if found.short == "up" else -1
    ext = [f"extension_genuine_{side * (half + i):+d}" for i in range(1, EXTENSION + 1)]
    if any(n not in runs for n in ext):
        return None
    return pf.read_crossing(_curve(runs, [*search, *ext]))


def next_runs(runs: Runs, provisional: float) -> list[RunSpec]:
    """Return every run now due; ``[]`` where the validation is complete or cannot be read."""
    half = GRID_POINTS // 2
    search = [
        RunSpec("search", "genuine", multiple_at(provisional, k), SEARCH_SETS, k)
        for k in range(-half, half + 1)
    ]
    due = [s for s in search if s.name not in runs]
    if due:
        return due
    first = pf.read_crossing(_curve(runs, [s.name for s in search]))
    if first.short is not None:
        side = 1 if first.short == "up" else -1
        ext = [
            RunSpec(
                "extension",
                "genuine",
                multiple_at(provisional, side * (half + i)),
                SEARCH_SETS,
                side * (half + i),
            )
            for i in range(1, EXTENSION + 1)
        ]
        due = [s for s in ext if s.name not in runs]
        if due:
            return due
    found = crossing(runs, provisional)
    if found is None or found.point is None:
        return []
    finals = [RunSpec("final", sim, found.point, FINAL_SETS, 0) for sim in SIMULATIONS]
    return [s for s in finals if s.name not in runs]


# ---------------------------------------------------------------------------
# The verdict
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ValidationVerdict:
    """§6.9.9's validation: its runs, the crossing, the two rates, and whether it passed."""

    config_echo: dict[str, Any]
    runs: dict[str, list[dict[str, Any]]]
    #: ``(multiple, rejections, sets)`` of the search and any extension, ascending.
    curve: list[tuple[float, int, int]]
    #: The crossing multiple, or ``None`` where none was found and the validation cannot be read.
    point: float | None
    instrumental: dict[str, Any] | None
    genuine: dict[str, Any] | None
    passed: bool
    reasons: list[str] = field(default_factory=list)


def rate(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Return §6.9.9's firing count, rate and Wilson interval over a run's sets."""
    k, n = sum(bool(r["mask_fires"]) for r in records), len(records)
    return {"fires": k, "sets": n, "rate": k / n, "wilson": list(wilson_ci(k, n))}


def compose_validation(
    runs: Runs, *, provisional: float, config_echo: Mapping[str, Any]
) -> ValidationVerdict:
    """Compose the verdict once no run is due.

    Raises
    ------
    ValueError
        If a run is still due, or a run is one the schedule did not make.
    """
    due = next_runs(runs, provisional)
    if due:
        raise ValueError(f"runs still due: {[s.name for s in due]}")
    found = crossing(runs, provisional)
    assert found is not None  # nothing is due, so the search and any extension are complete
    expected = _scheduled(runs, provisional)
    stray = sorted(set(runs) - set(expected))
    if stray:
        raise ValueError(f"runs the schedule did not make: {stray}")
    echo = {**dict(config_echo), "provisional": float(provisional)}
    plain = {name: [dict(r) for r in records] for name, records in sorted(runs.items())}
    if found.point is None:
        return ValidationVerdict(
            echo,
            plain,
            list(found.curve),
            None,
            None,
            None,
            False,
            ["no crossing of 0.80 after the extension: the validation cannot be read (§10)"],
        )
    inst = rate(runs["final_instrumental_+0"])
    gen = rate(runs["final_genuine_+0"])
    gen["binomial_p"] = float(binom.sf(gen["fires"] - 1, gen["sets"], ALPHA))
    reasons = []
    if inst["rate"] < TARGET:
        reasons.append(
            f"the magnitude tier fires on {inst['rate']:.4f} of instrumental sets, below 0.80"
        )
    if gen["binomial_p"] < ALPHA:
        reasons.append(
            f"its genuine rate {gen['rate']:.4f} is shown above 0.05 (one-sided exact binomial p "
            f"{gen['binomial_p']:.4g})"
        )
    return ValidationVerdict(
        echo, plain, list(found.curve), float(found.point), inst, gen, not reasons, reasons
    )


def _scheduled(runs: Runs, provisional: float) -> list[str]:
    """Return the runs the schedule makes, replayed from the records."""
    made: dict[str, Sequence[Mapping[str, Any]]] = {}
    order: list[str] = []
    while True:
        due = next_runs(made, provisional)
        if not due:
            return order
        for spec in due:
            if spec.name not in runs:
                return [*order, spec.name]
            made[spec.name] = runs[spec.name]
            order.append(spec.name)


def asdict_verdict(verdict: ValidationVerdict) -> dict[str, Any]:
    """Return the verdict as an envelope stores it."""
    return asdict(verdict)


# ---------------------------------------------------------------------------
# The lock-in gate's reading
# ---------------------------------------------------------------------------

#: The construction a lock-in verdict echoes, which the lock-in gate's config audit reads: §7's B
#: with no exploratory reason, the null table's draws, the run's stream and the provisional point.
#: The battery plan's digest and its event count are the run's, and are not fixed here.
REGISTERED_ECHO: Final[dict[str, Any]] = {
    "n_permutations": int(B_PREREG),
    "exploratory_reason": None,
    "table_draws": TABLE_DRAWS,
    "stream": STREAM,
    "provisional": PROVISIONAL_POINT,
}

_RUN_NAME = re.compile(r"(search|extension|final)_(genuine|instrumental)_([+-]\d+)")


def _number(value: object) -> TypeGuard[int | float]:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _record_failures(name: str, records: object) -> list[str]:
    """Return why a run's records are not the sets its name's stage reads; ``[]`` if they are."""
    match = _RUN_NAME.fullmatch(name)
    if match is None:
        return [f"{name}: not a run the schedule names"]
    stage, simulation = match.group(1), match.group(2)
    want = FINAL_SETS if stage == "final" else SEARCH_SETS
    if not isinstance(records, list) or len(records) != want:
        held = len(records) if isinstance(records, list) else 0
        return [f"{name}: it holds {held} sets, not {want}"]
    if not all(isinstance(r, Mapping) for r in records):
        return [f"{name}: a set is not a record"]
    failures = []
    if [r.get("replicate") for r in records] != list(range(want)):
        failures.append(f"{name}: its sets are not replicates 0 to {want - 1} in order")
    if any(r.get("simulation") != simulation for r in records):
        failures.append(f"{name}: a set is not of the {simulation} simulation")
    multiples = {r.get("multiple") for r in records}
    if len(multiples) != 1 or not all(_number(m) for m in multiples):
        failures.append(f"{name}: its sets are not of one multiple")
    if stage == "final":
        if any(type(r.get("mask_fires")) is not bool for r in records):
            failures.append(f"{name}: a set lacks §6.9.9's reading")
    elif any(not _number(r.get("phase5_p")) for r in records):
        failures.append(f"{name}: a set lacks Phase 5's p")
    return failures


def _specs(runs: Runs, provisional: float) -> dict[str, RunSpec]:
    """Return every run the schedule makes, by name, replayed from the records."""
    made: dict[str, Sequence[Mapping[str, Any]]] = {}
    specs: dict[str, RunSpec] = {}
    while True:
        due = next_runs(made, provisional)
        if not due:
            return specs
        for spec in due:
            specs[spec.name] = spec
            if spec.name not in runs:
                return specs
            made[spec.name] = runs[spec.name]


def _plain(value: Any) -> Any:
    """Return ``value`` as JSON reads it back: tuples as lists."""
    return json.loads(json.dumps(value))


def validation_verdict_failures(envelope: Mapping[str, Any]) -> list[str]:
    """Return every way ``envelope`` is not a verdict :func:`compose_validation` wrote.

    Its control id is :data:`CONTROL_ID`. Each run holds the sets its stage names, replicates 0 to
    n − 1, each of the run's simulation and of the multiple the schedule gives it, replayed from
    the records at the echo's provisional point, with the reading its stage takes. Its curve, its
    point, its two rates, ``passed`` and its reasons are what the runs compose to. Empty if none.
    The echo's agreement with :data:`REGISTERED_ECHO` is the gate's config audit.
    """
    if envelope.get("control_id") != CONTROL_ID:
        return [f"its control id is {envelope.get('control_id')!r}, not {CONTROL_ID!r}"]
    result = envelope.get("result")
    if not isinstance(result, Mapping):
        return ["it has no result"]
    echo, runs = result.get("config_echo"), result.get("runs")
    if not isinstance(echo, Mapping) or not isinstance(runs, Mapping):
        return ["its result lacks the echo or the runs"]
    provisional = echo.get("provisional")
    if not _number(provisional) or not provisional > 0:
        return [f"its echo's provisional point {provisional!r} is not a positive number"]
    failures = [f for name, records in runs.items() for f in _record_failures(str(name), records)]
    if failures:
        return failures
    try:
        specs = _specs(runs, float(provisional))
        recomposed = compose_validation(
            runs,
            provisional=float(provisional),
            config_echo={k: v for k, v in echo.items() if k != "provisional"},
        )
    except (KeyError, ValueError, TypeError) as unreadable:
        return [f"its runs cannot be composed ({unreadable})"]
    # A run the schedule did not make, or one still due, is refused by the composition above.
    for name, records in runs.items():
        if records[0]["multiple"] != specs[name].multiple:
            failures.append(f"{name}: its multiple is not the one the schedule gives it")
    stored = _plain(asdict_verdict(recomposed))
    for key in ("curve", "point", "instrumental", "genuine", "passed", "reasons"):
        if _plain(result.get(key)) != stored[key]:
            failures.append(f"its {key} is not what its runs compose to")
    return failures
