r"""K's registered values, composed from the lock-in verdicts and checked against them.

The calibration commit K adds ``configs/registered.yaml`` beside the calibration lock record (the
pre-registration's Lock-in clause, amendment 2026-11-13, third entry). Its schema, text and loader
are :mod:`gcpsig.registered`, whose docstring holds the table of every value: its clause, domain,
producer and reader. This module is the producers' half:

- :func:`compose_registered` reads the verdict directory as the lock-in gate reads it
  (:func:`gcpsig.controls.runners._verdict.read_verdict_directory`) and takes each value from its
  producer's verdict. It refuses, with every missing, failing, undecided or unbuilt producer listed
  (:class:`RegisteredCompositionError`), rather than return part of a file; it never writes one.
  :func:`gcpsig.registered.write_registered` writes the result once.
- :func:`check_registered` composes the values again from a verdict mapping and compares a written
  file's with them, key by key. The lock-in gate runs it after K
  (:func:`gcpsig.controls.runners.aggregator.aggregate_verdicts`, ``lock_record=``) and refuses on
  any difference, including a value whose producer the directory does not hold.

**What a producer is.** Most values are fields of the event-set verdict (control
``§6.8.7+§9.1+§9.2 (event-set)``), copied, with nothing re-derived: whether that verdict passes is
the gate's to read, and the K step runs the gate on what this writes (``scripts/study1_lock_k.py``).
The writer refuses a field that is absent, null or outside its domain. Test B's family-wise
control is the one value computed here, by §10's own reader
(:func:`gcpsig.controls.runners.test_b_fallback.fallback_control`, amendment 2026-11-14, third
entry) on its two inputs: the final curve's first point reaching the target, and each of §7.6's
directional cells, read from their lock-in verdict
(:mod:`gcpsig.controls.runners.directional_cells_trigger`, control
``§7.6 directional cells (§10 Test B trigger)``) through
:func:`~gcpsig.controls.runners.directional_cells_trigger.read_directional_cells_verdict`, which
re-derives each cell's reading from its records (:func:`~gcpsig.controls.runners.test_b_fallback.
read_cell_trigger`). Without that verdict the value is ``"missing"``, and with one that does not
read, ``"failing"``. Until 2026-11-29 the cells had no lock-in verdict (the verification records
them as a dated measurement under its own seed) and the value was refused as not built.

**§9.2's period floors** (amendment 2026-11-25, found at lock by amendment 2026-11-30) are read
from their own lock-in verdict (:mod:`gcpsig.controls.runners.period_floors`), refused where it is
absent, did not pass, or was measured at a c or an N other than the event-set verdict's selected c
and N_cal: §9.2 has the floors measured at the locked values.

**§9.4's battery** (the fallback, the joint false-positive rate, the surviving tests and the
minimums) is read from its lock-in verdict (:data:`battery_lockin.CONTROL_ID`,
``scripts/study1_battery_lockin.py``), refused where it is absent, a dry run's, decided under other
rule constants than this code's, or run at a c or an N other than the event-set verdict's, and the
rate's key where the rate stays above 0.10 under the fallback (amendment 2026-11-29, ninth entry).
The four values are copied from the verdict; that the verdict is what ``battery_lockin.decide``
gives on the deposit beside it is the gate's reading (``battery_lockin.verdict_failures``), which
the K step runs on what this writes. *(Until 2026-12-05 this paragraph listed the battery among
producers not built; none is left.)*

**The day-of-year diagnostic's unit** (``day_of_year.fixed_date_unit``) is a constant of the code,
:data:`gcpsig.controls.phase4_fields.A_W`: the design measurements' unit, which §6.6's diagnostic
reports in. It is anchor-derived, so the diagnostic reads it from this file and not from the module
(§7.8-D3; ``docs/preregistration_design_notes.md`` 2026-12-05, item 7). It is fixed at 0.334 and
does not follow §6.8.7's Z₀ (Appendix A, §6.8.5 structured-model sizes).

**§9.5's E** (``era_check.epoch_count``; amendment 2026-12-05, second entry) is read from §9.5's
verdict (:data:`~gcpsig.controls.runners.e_calibration.E_CALIBRATION_ID`,
``scripts/study1_e_calibration.py``'s ``compose``), its ``selection.selected``, through
:func:`~gcpsig.controls.runners.e_calibration.selected_epoch_count`. It is refused where the verdict
is absent; where it is a pilot's or a stand-in's, off the registered construction, run at another c
than the event-set verdict's selected c, admitted outside the window between R and K, or records
rates or a selection its own checks do not give (``"failing"``); where it was not composed by R's
code, by the lock-in gate's own import tie read against the R being composed for
(:func:`~gcpsig.controls.runners._verdict.import_tie_failures`; ``"failing"``); where its sizing
did not read the registered 400 replicates a read, its egg-host file is not the one the auxiliary
manifest pins, or the manifest pins none yet (``"failing"``, the last from
:class:`~gcpsig.controls.runners.e_calibration.EggHostsNotLockedError`; 2026-12-07); and where it
reads and selects no E, its plant out of reach in the bracket (the design note's Q6) or no E whose
difference P(adopt | planted) - P(adopt | clean) is above zero (``"undecided"``, from
:class:`~gcpsig.controls.runners.e_calibration.EpochCountUndecidedError`, whose ``cause`` names
which; amendment 2026-12-07, third entry): no E is picked in its place. It is the one producer that reads R beside
the verdicts (:data:`REGISTRATION_PRODUCERS`). *(Built 2026-12-07; from 2026-12-06 it refused as not
built, naming ``s1-era-epoch-count-calibration``, and no producer is unbuilt now.)*

References
----------
- ``docs/pre_registration.md`` §9, §10, Appendix A, the Lock-in clause.
- ``docs/amendments.md`` 2026-11-13 (third entry), 2026-11-14 (third entry), 2026-11-25.
- The registry entries ``s1-registered-values`` and ``s1-calibration-lock-record``.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Literal

from gcpsig.config import RNG_SEED
from gcpsig.controls import phase4_fields
from gcpsig.controls.anchor import GCP_ANCHOR_XI0, rho_window_equivalent
from gcpsig.controls.runners import battery_lockin, period_floors
from gcpsig.controls.runners import e_calibration as ec
from gcpsig.controls.runners._verdict import (
    blobs_at,
    import_tie_failures,
    read_verdict_directory,
)
from gcpsig.controls.runners.directional_cells_trigger import (
    CONTROL_ID as DIRECTIONAL_CELLS_CONTROL_ID,
)
from gcpsig.controls.runners.directional_cells_trigger import read_directional_cells_verdict
from gcpsig.controls.runners.event_set_calibration import (
    CONTROL_ID as EVENT_SET_CONTROL_ID,
)
from gcpsig.controls.runners.event_set_calibration import (
    DEFAULT_N_CAL,
    DEFAULT_T_SECONDS,
    BracketCurveResult,
    rebuild_result,
)
from gcpsig.controls.runners.test_b_fallback import (
    TriggerReading,
    fallback_control,
    read_curve_trigger,
)
from gcpsig.mmd.permutation import B_PREREG
from gcpsig.network.phase5 import NULL_DRAWS
from gcpsig.paths.signature import LOCKED_PHI_C_GRID
from gcpsig.registered import (
    REGISTERED_KEYS,
    REGISTERED_SCHEMA_VERSION,
    RegisteredValues,
    RegisteredValuesError,
    leaf_problems,
    parse_registered,
    registered_document,
    value_at,
)
from gcpsig.supervised.phase3.run import BOOTSTRAP_RESAMPLES

ProblemKind = Literal["missing", "failing", "undecided", "not_built"]

#: The injection §10's trigger reads on the event-set final curve (amendment 2026-11-14, third
#: entry): generator (ii)'s bracket curve at the selected c.
CURVE_INJECTION: Final[str] = "generator (ii), the §9 bracket curve at the selected c"

_COMMIT = re.compile(r"[0-9a-f]{40}")


@dataclass(frozen=True)
class ProducerProblem:
    """Why one registered value could not be composed."""

    #: The table key (:data:`gcpsig.registered.REGISTERED_KEYS`).
    key: str
    #: The verdict's control id, or the registry entry of a producer not built.
    producer: str
    #: ``"missing"``: the directory holds no verdict from the producer. ``"failing"``: it does,
    #: and the value is absent, null or outside its domain, or the verdict does not read.
    #: ``"undecided"``: the verdict reads and its calibration reached no value, so there is none to
    #: register (§9.5's plant out of reach in its bracket, 2026-12-07). ``"not_built"``: nothing
    #: produces it.
    kind: ProblemKind
    reason: str


class RegisteredCompositionError(ValueError):
    """The verdict directory cannot compose a whole registered.yaml; every problem is listed."""

    def __init__(self, problems: tuple[ProducerProblem, ...]) -> None:
        #: Every problem, in the table's key order.
        self.problems = problems
        listed = "; ".join(f"{p.key} ({p.kind}, {p.producer}): {p.reason}" for p in problems)
        super().__init__(f"registered.yaml cannot be composed: {listed}")


@dataclass(frozen=True)
class RegisteredMismatch:
    """One way a written registered.yaml differs from what its producers give."""

    #: The table key, or ``"registration_commit"``.
    key: str
    reason: str


class _Unproduced(Exception):  # noqa: N818 -- internal control flow, never escapes this module
    def __init__(self, *problems: ProducerProblem) -> None:
        super().__init__(problems)
        self.problems = problems


Verdicts = Mapping[str, Mapping[str, Any]]


def _missing(key: str, producer: str, reason: str) -> _Unproduced:
    return _Unproduced(ProducerProblem(key, producer, "missing", reason))


def _failing(key: str, producer: str, reason: str) -> _Unproduced:
    return _Unproduced(ProducerProblem(key, producer, "failing", reason))


def _not_built(key: str, registry_id: str, reason: str) -> _Unproduced:
    return _Unproduced(ProducerProblem(key, registry_id, "not_built", reason))


def _event_set(key: str, verdicts: Verdicts) -> Mapping[str, Any]:
    envelope = verdicts.get(EVENT_SET_CONTROL_ID)
    if envelope is None:
        raise _missing(key, EVENT_SET_CONTROL_ID, "the directory holds no event-set verdict")
    result = envelope.get("result")
    if not isinstance(result, Mapping):
        raise _failing(key, EVENT_SET_CONTROL_ID, "the verdict's result is not an object")
    return result


def _field(key: str, container: Any, *path: str) -> Any:
    """``container[path[0]][path[1]]...``, refusing an absent or null step as a failing producer."""
    value = container
    walked: list[str] = []
    for step in path:
        walked.append(step)
        if not isinstance(value, Mapping) or value.get(step) is None:
            raise _failing(key, EVENT_SET_CONTROL_ID, f"it records no {'.'.join(walked)}")
        value = value[step]
    return value


def _c_phi(verdicts: Verdicts) -> Any:
    key = "c_phi"
    selection = _field(key, _event_set(key, verdicts), "selection")
    if selection.get("selection_failed") is not False:
        raise _failing(
            key,
            EVENT_SET_CONTROL_ID,
            f"its §9.1 selection did not succeed (selection_failed="
            f"{selection.get('selection_failed')!r})",
        )
    return _field(key, selection, "selected_c")


def _scalar(key: str, *path: str) -> Callable[[Verdicts], Any]:
    def compose(verdicts: Verdicts) -> Any:
        return _field(key, _event_set(key, verdicts), *path)

    return compose


def _phase5_floor(verdicts: Verdicts) -> Any:
    """§6.7's floor, or ``None`` where ρ*_P5 is undefined: no floor and no Phase-5 crossing.

    The gate re-derives the stored ρ*_P5 from the final curve's points (``_rho_star_failures``), so
    "undefined" here is the curve's own reading, not a field the writer trusts alone.
    """
    key = "floors.phase5_joint_rbf"
    result = _event_set(key, verdicts)
    floor = result.get("phase5_floor")
    if floor is None:
        final = _field(key, result, "final_curve")
        if final.get("phase5_rho_star") is None:
            return None
        raise _failing(
            key,
            EVENT_SET_CONTROL_ID,
            "it records a Phase-5 crossing rho*_P5 and no §6.7 floor measured there",
        )
    points = _field(key, floor, "points")
    if not isinstance(points, list) or len(points) != 1:
        raise _failing(key, EVENT_SET_CONTROL_ID, "its Phase-5 floor is not a one-point curve")
    return _field(key, points[0], "median_phase5_joint_mmd")


def _point_document(key: str, point: Any) -> dict[str, Any]:
    ci = _field(key, point, "test_a_power_ci")
    return {
        "rho": _field(key, point, "rho"),
        "power": _field(key, point, "test_a_power"),
        "ci": list(ci) if isinstance(ci, list | tuple) else ci,
        "n_replicates": _field(key, point, "n_replicates"),
    }


def _final_points(key: str, verdicts: Verdicts) -> list[Any]:
    points = _field(key, _event_set(key, verdicts), "final_curve", "points")
    if not isinstance(points, list):
        raise _failing(key, EVENT_SET_CONTROL_ID, "its final curve's points are not a list")
    return points


def _power_curve(verdicts: Verdicts) -> Any:
    key = "deliverables.power_curve"
    return [_point_document(key, point) for point in _final_points(key, verdicts)]


def _point_at(key: str, rho: float, what: str) -> Callable[[Verdicts], Any]:
    """Compose the final curve's point at ``rho``, matched as ``BracketCurveResult.power_at`` does."""

    def compose(verdicts: Verdicts) -> Any:
        for point in _final_points(key, verdicts):
            at = point.get("rho") if isinstance(point, Mapping) else None
            if isinstance(at, int | float) and abs(at - rho) <= 1e-12 * max(abs(rho), 1e-300):
                return _point_document(key, point)
        raise _failing(key, EVENT_SET_CONTROL_ID, f"its final curve has no point at {what}")

    return compose


def _level_rows(verdicts: Verdicts) -> Any:
    key = "deliverables.level_mmds_per_replicate"
    rows = _field(key, _event_set(key, verdicts), "threshold", "level_mmds_per_replicate")
    if not isinstance(rows, list):
        raise _failing(key, EVENT_SET_CONTROL_ID, "its per-replicate level MMD² is not a list")
    return [list(row) if isinstance(row, list | tuple) else row for row in rows]


def _curve_trigger_reading(verdicts: Verdicts) -> TriggerReading:
    """§10's trigger on the event-set final curve, at its first point reaching the target."""
    key = "test_b_family_wise"
    final = _field(key, _event_set(key, verdicts), "final_curve")
    try:
        curve = rebuild_result(BracketCurveResult, final)
        reading = read_curve_trigger(curve, injection=CURVE_INJECTION)
    except (TypeError, ValueError) as unreadable:
        raise _failing(
            key,
            EVENT_SET_CONTROL_ID,
            f"§10's trigger cannot be read on its final curve ({unreadable})",
        ) from None
    if reading is None:
        raise _failing(
            key, EVENT_SET_CONTROL_ID, "its final curve has no point reaching the target power"
        )
    return reading


def _directional_cell_readings(verdicts: Verdicts) -> list[TriggerReading]:
    """§10's trigger on each of §7.6's directional cells, read from their lock-in verdict."""
    key = "test_b_family_wise"
    envelope = verdicts.get(DIRECTIONAL_CELLS_CONTROL_ID)
    if envelope is None:
        raise _Unproduced(
            ProducerProblem(
                key,
                DIRECTIONAL_CELLS_CONTROL_ID,
                "missing",
                "the directory holds no verdict of §7.6's directional cells, the trigger's second "
                "input",
            )
        )
    try:
        return list(read_directional_cells_verdict(envelope))
    except ValueError as unreadable:
        raise _Unproduced(
            ProducerProblem(
                key,
                DIRECTIONAL_CELLS_CONTROL_ID,
                "failing",
                f"§10's trigger cannot be read on its cells ({unreadable})",
            )
        ) from None


def _test_b_family_wise(verdicts: Verdicts) -> Any:
    readings: list[TriggerReading] = []
    problems: list[ProducerProblem] = []
    # Both inputs are read, so a refusal names every one that is missing.
    try:
        readings.append(_curve_trigger_reading(verdicts))
    except _Unproduced as unproduced:
        problems.extend(unproduced.problems)
    try:
        readings.extend(_directional_cell_readings(verdicts))
    except _Unproduced as unproduced:
        problems.extend(unproduced.problems)
    if problems:
        raise _Unproduced(*problems)
    return fallback_control(readings)


def _period_floor(key: str) -> Callable[[Verdicts], Any]:
    """One of §9.2's period floors, from its lock-in verdict at the locked c and N_cal."""
    leaf = key.split(".", 1)[1]

    def compose(verdicts: Verdicts) -> Any:
        event_set = _event_set(key, verdicts)
        envelope = verdicts.get(period_floors.CONTROL_ID)
        if envelope is None:
            raise _missing(
                key, period_floors.CONTROL_ID, "the directory holds no period-floors verdict"
            )
        result = envelope.get("result")
        if not isinstance(result, Mapping) or result.get("passed") is not True:
            raise _failing(
                key,
                period_floors.CONTROL_ID,
                "its floors did not pass (§10: lock-in is refused until an amendment resolves it)",
            )
        echo = result.get("config_echo")
        selection = event_set.get("selection")
        c_phi = selection.get("selected_c") if isinstance(selection, Mapping) else None
        n_cal = _field(key, event_set, "config_echo", "n_eggs")
        if not isinstance(echo, Mapping) or (echo.get("c_phi"), echo.get("n_eggs")) != (
            c_phi,
            n_cal,
        ):
            ran = (echo.get("c_phi"), echo.get("n_eggs")) if isinstance(echo, Mapping) else None
            raise _failing(
                key,
                period_floors.CONTROL_ID,
                f"it ran at (c, N) = {ran}, not the event-set verdict's ({c_phi}, {n_cal}): §9.2 "
                "measures the floors at the locked values",
            )
        floors = result.get("floors")
        if not isinstance(floors, Mapping) or floors.get(leaf) is None:
            raise _failing(key, period_floors.CONTROL_ID, f"it records no floors.{leaf}")
        return floors[leaf]

    return compose


def _unbuilt(key: str, registry_id: str, reason: str) -> Callable[[Verdicts], Any]:
    def compose(verdicts: Verdicts) -> Any:
        raise _not_built(key, registry_id, reason)

    return compose


def _epoch_count(verdicts: Verdicts, registration: str | None) -> Any:
    """§9.5's E, from its real run's verdict, tied to R and read at the locked c.

    The verdict must be composed by R's code: the lock-in gate's import tie, every module the
    writing process imported and its driver at R's blob from a clean tree, read here against the R
    K is composed for, as the gate reads every verdict K's values come from. Then it must read
    (:func:`~gcpsig.controls.runners.e_calibration.verdict_failures`: a real run's, at the event-set
    verdict's selected c, its rates and selection what its checks give), and select an E
    (:func:`~gcpsig.controls.runners.e_calibration.selected_epoch_count`); one that selects none is
    ``"undecided"``, and no E is picked in its place.
    """
    key, producer = "era_check.epoch_count", ec.E_CALIBRATION_ID
    envelope = verdicts.get(producer)
    if envelope is None:
        raise _missing(key, producer, "the directory holds no §9.5 verdict")
    if registration is None:
        raise _failing(key, producer, "no registration commit R is given to tie its verdict to")
    blobs = blobs_at(registration)
    if blobs is None:
        raise _failing(key, producer, f"the registration commit {registration!r} cannot be read")
    tie = import_tie_failures(producer, envelope, blobs)
    if tie:
        raise _failing(key, producer, "; ".join(tie))
    event_set = verdicts.get(EVENT_SET_CONTROL_ID)
    result = event_set.get("result") if isinstance(event_set, Mapping) else None
    selection = result.get("selection") if isinstance(result, Mapping) else None
    c_phi = selection.get("selected_c") if isinstance(selection, Mapping) else None
    if c_phi is None:
        raise _failing(key, producer, "the event-set verdict selects no c to read it at (§9.1)")
    try:
        return ec.selected_epoch_count(envelope, c_phi=c_phi)
    except ec.EpochCountUndecidedError as undecided:
        raise _Unproduced(ProducerProblem(key, producer, "undecided", str(undecided))) from None
    except ValueError as unreadable:
        raise _failing(key, producer, str(unreadable)) from None


def _constant(value: Any) -> Callable[[Verdicts], Any]:
    def compose(verdicts: Verdicts) -> Any:
        return value

    return compose


def _battery(key: str) -> Callable[[Verdicts], Any]:
    """One of §9.4's battery keys, from its lock-in verdict at the locked c and N_cal.

    The verdict is ``scripts/study1_battery_lockin.py``'s (:data:`battery_lockin.CONTROL_ID`). A dry
    run's is refused, as is one whose echoed rule constants are not this code's
    (:func:`battery_lockin.rule_constants`, echoed since 2026-12-06 with the deposit), one run at
    another (c, N) than the event-set verdict's, and one sized at another §9.2 threshold or keep
    floor than the ``effect_threshold`` and ``floors.period_keep`` K registers beside it
    (:func:`_battery_reference`): §9.4 sizes the battery to them, and until 2026-12-08 a battery
    planned before either verdict was re-made was read (review round 4, I1; the gate holds the
    same, ``aggregator._battery_reference_failures``). A reference that cannot be read is refused
    under its own key. A joint false-positive rate still above 0.10
    under the fallback refuses the rate's key: lock-in is refused until an amendment resolves it
    (amendment 2026-11-29, ninth entry). The values are the verdict's, as before the deposit: the
    gate re-derives the verdict from its deposit, and the writer reads what it re-derives.
    """
    leaf = key.split(".", 1)[1]
    producer = battery_lockin.CONTROL_ID

    def compose(verdicts: Verdicts) -> Any:
        event_set = _event_set(key, verdicts)
        envelope = verdicts.get(producer)
        if envelope is None:
            raise _missing(key, producer, "the directory holds no §9.4 battery verdict")
        result = envelope.get("result")
        echo = result.get("config_echo") if isinstance(result, Mapping) else None
        if not isinstance(result, Mapping) or not isinstance(echo, Mapping):
            raise _failing(key, producer, "its result or its echo is not an object")
        if echo.get("synthetic_stand_in") is not False:
            raise _failing(key, producer, "it is a dry run's, on a synthetic stand-in")
        if result.get("rules") != battery_lockin.rule_constants():
            raise _failing(
                key, producer, "it was decided under other rule constants than this code's"
            )
        selection = event_set.get("selection")
        c_phi = selection.get("selected_c") if isinstance(selection, Mapping) else None
        n_cal = _field(key, event_set, "config_echo", "n_eggs")
        if (echo.get("c_phi"), echo.get("n_cal")) != (c_phi, n_cal):
            raise _failing(
                key,
                producer,
                f"it ran at (c, N) = ({echo.get('c_phi')}, {echo.get('n_cal')}), not the event-set "
                f"verdict's ({c_phi}, {n_cal})",
            )
        for name, registered in _battery_reference(verdicts).items():
            if registered is not None and echo.get(name) != registered:
                raise _failing(
                    key,
                    producer,
                    f"it was sized at {name} {echo.get(name)!r}, not the {registered!r} K "
                    "registers (§9.4)",
                )
        if (
            leaf == "joint_false_positive_rate"
            and result.get("joint_false_positive_target_met") is not True
        ):
            raise _failing(
                key,
                producer,
                "its joint false-positive rate stays above 0.10 under the fallback (§10: lock-in is "
                "refused until an amendment resolves it, amendment 2026-11-29, ninth entry)",
            )
        if result.get(leaf) is None:
            raise _failing(key, producer, f"it records no {leaf}")
        return result[leaf]

    return compose


def _battery_reference(verdicts: Verdicts) -> dict[str, Any]:
    """Return the §9.2 reference K registers, which §9.4 sizes the battery to.

    By the battery echo's names: ``threshold``, ``effect_threshold``'s value, ``keep_floor``,
    ``floors.period_keep``'s, and ``flip_floor``, ``floors.period_flip``'s (amendment draft [D-1]);
    each ``None`` where its own key cannot be composed, which that key is refused for.
    """
    values: dict[str, Any] = {}
    for name, producer in (
        ("threshold", PRODUCERS["effect_threshold"]),
        ("keep_floor", PRODUCERS["floors.period_keep"]),
        # Each period half is sized to its own floor (amendment draft [D-1]).
        ("flip_floor", PRODUCERS["floors.period_flip"]),
    ):
        try:
            values[name] = producer(verdicts)
        except _Unproduced:
            values[name] = None
    return values


#: Each table key's producer, in the table's order, but those of :data:`REGISTRATION_PRODUCERS`.
#: A test stands in a producer by putting an entry here, which is read first; the gate and the
#: writer both read this mapping at call time.
PRODUCERS: Final[dict[str, Callable[[Verdicts], Any]]] = {
    "c_phi": _c_phi,
    "effect_threshold": _scalar("effect_threshold", "threshold", "median_mmd"),
    "rho_star": _scalar("rho_star", "rho_star_final"),
    "floors.test_c_auc": _scalar("floors.test_c_auc", "testc_floor", "median_auc"),
    "floors.phase5_joint_rbf": _phase5_floor,
    "floors.period_keep": _period_floor("floors.period_keep"),
    "floors.period_flip": _period_floor("floors.period_flip"),
    "floors.period_test_c_auc": _period_floor("floors.period_test_c_auc"),
    "floors.period_phase5": _period_floor("floors.period_phase5"),
    "test_b_family_wise": _test_b_family_wise,
    "deliverables.power_curve": _power_curve,
    "deliverables.power_at_xi0": _point_at("deliverables.power_at_xi0", GCP_ANCHOR_XI0, "xi0"),
    "deliverables.power_at_rho_w": _point_at(
        "deliverables.power_at_rho_w",
        rho_window_equivalent(DEFAULT_N_CAL, float(DEFAULT_T_SECONDS)),
        "rho_w(N_cal, 900 s)",
    ),
    "deliverables.level_mmds_per_replicate": _level_rows,
    "battery.fallback_adopted": _battery("battery.fallback_adopted"),
    "battery.joint_false_positive_rate": _battery("battery.joint_false_positive_rate"),
    "battery.surviving_tests": _battery("battery.surviving_tests"),
    "battery.minimums": _battery("battery.minimums"),
    "fixed.B": _constant(int(B_PREREG)),
    "fixed.bootstrap_resamples": _constant(int(BOOTSTRAP_RESAMPLES)),
    "fixed.phase5_null_draws": _constant(int(NULL_DRAWS)),
    "fixed.seed": _constant(int(RNG_SEED)),
    "fixed.c_grid": _constant([float(c) for c in LOCKED_PHI_C_GRID]),
    "geometry.n_cal": _scalar("geometry.n_cal", "config_echo", "n_eggs"),
    "geometry.m_events": _scalar("geometry.m_events", "config_echo", "m_events"),
    "day_of_year.fixed_date_unit": _constant(float(phase4_fields.A_W)),
}

#: The producers that read the registration commit R beside the verdicts: §9.5's E, whose verdict
#: K's writer ties to R itself (:func:`_epoch_count`; 2026-12-07). An entry of :data:`PRODUCERS`
#: under the same key is read in its place.
REGISTRATION_PRODUCERS: Final[dict[str, Callable[[Verdicts, str | None], Any]]] = {
    "era_check.epoch_count": _epoch_count,
}


def _produce(key: str, verdicts: Verdicts, registration: str | None) -> Any:
    producer = PRODUCERS.get(key)
    if producer is not None:
        return producer(verdicts)
    return REGISTRATION_PRODUCERS[key](verdicts, registration)


def _producer_of(key: str) -> str:
    """Return the table's producer for ``key``, for a failure that names no verdict of its own."""
    producer = next(k.producer for k in REGISTERED_KEYS if k.key == key)
    return EVENT_SET_CONTROL_ID if producer.startswith("the event-set verdict") else producer


def _compose_leaves(
    verdicts: Verdicts, registration: str | None
) -> tuple[dict[str, Any], list[ProducerProblem]]:
    """Every value its producer gives, by key, with every problem; ``registration_commit`` aside.

    ``registration`` is R, which the producers of :data:`REGISTRATION_PRODUCERS` read.
    """
    values: dict[str, Any] = {}
    problems: list[ProducerProblem] = []
    for entry in REGISTERED_KEYS:
        if entry.key == "registration_commit":
            continue
        try:
            value = _produce(entry.key, verdicts, registration)
        except _Unproduced as unproduced:
            problems.extend(unproduced.problems)
            continue
        out_of_domain = leaf_problems(entry.key, value)
        if out_of_domain:
            problems.append(
                ProducerProblem(
                    entry.key, _producer_of(entry.key), "failing", "; ".join(out_of_domain)
                )
            )
            continue
        values[entry.key] = value
    return values, problems


def _nest(registration: str, leaves: Mapping[str, Any]) -> dict[str, Any]:
    document: dict[str, Any] = {
        "schema_version": REGISTERED_SCHEMA_VERSION,
        "registration_commit": registration,
    }
    for key, value in leaves.items():
        head, _, rest = key.partition(".")
        if rest:
            document.setdefault(head, {})[rest] = value
        else:
            document[head] = value
    return document


def compose_registered_from(verdicts: Verdicts, *, registration: str) -> RegisteredValues:
    """Compose the registered values from verdict envelopes keyed by control id.

    Raises
    ------
    ValueError
        If ``registration`` is not a full 40-character commit hash.
    RegisteredCompositionError
        If any producer is missing, failing, undecided or not built, with every one listed; or if
        the values, each in its domain, fail a check that reads two of them (a ``"failing"``
        problem on the key it names).
    """
    if not _COMMIT.fullmatch(registration):
        raise ValueError(f"registration {registration!r} is not a full 40-character commit hash")
    leaves, problems = _compose_leaves(verdicts, registration)
    if problems:
        raise RegisteredCompositionError(tuple(problems))
    try:
        return parse_registered(_nest(registration, leaves), source="the composed values")
    except RegisteredValuesError as inconsistent:
        raise RegisteredCompositionError(
            tuple(
                ProducerProblem(key, _producer_of(key), "failing", reason)
                for key, reason in inconsistent.problems
            )
        ) from None


def compose_registered(verdict_dir: Path, *, registration: str) -> RegisteredValues:
    """Compose the registered values from the verdict directory, read as the lock-in gate reads it.

    Raises
    ------
    FileNotFoundError
        If ``verdict_dir`` is not a directory.
    ValueError
        If ``registration`` is not a full commit hash, or the directory is not a verdict directory
        (:func:`gcpsig.controls.runners._verdict.read_verdict_directory`).
    RegisteredCompositionError
        As :func:`compose_registered_from`.
    """
    read = read_verdict_directory(Path(verdict_dir))
    return compose_registered_from(
        {envelope["control_id"]: envelope for _, envelope in read}, registration=registration
    )


def _short(value: Any) -> str:
    text = repr(value)
    return text if len(text) <= 120 else f"{text[:117]}..."


def _registration_matches(recorded: str, expected: str) -> bool:
    """Compare a full hash with a full or abbreviated one (the header's R may be abbreviated)."""
    return recorded == expected if len(expected) == 40 else recorded.startswith(expected)


def check_registered(
    values: RegisteredValues,
    verdicts: Verdicts,
    *,
    registration: str | None = None,
    record_registration: str | None = None,
) -> list[RegisteredMismatch]:
    """Return every way ``values`` differs from what the verdicts' producers give; ``[]`` if none.

    Each key is composed again (:data:`PRODUCERS`) and compared exactly: the writer copied each
    value from the same verdict file, and both JSON and the writer's YAML keep a float's every bit.
    A key whose producer is missing, failing, undecided or not built is a mismatch too: the file
    holds a value no verdict gave. With ``registration``, the file must be tied to it, and with
    ``record_registration``, to the lock record's R. The producers that read R
    (:data:`REGISTRATION_PRODUCERS`) read ``registration``, else ``record_registration``.
    """
    mismatches: list[RegisteredMismatch] = []
    if registration is not None and not _registration_matches(
        values.registration_commit, registration
    ):
        mismatches.append(
            RegisteredMismatch(
                "registration_commit",
                f"the file is tied to {values.registration_commit[:12]}, the registration commit "
                f"is {registration[:12]}",
            )
        )
    if record_registration is not None and values.registration_commit != record_registration:
        mismatches.append(
            RegisteredMismatch(
                "registration_commit",
                f"the file is tied to {values.registration_commit[:12]}, the lock record to "
                f"{record_registration[:12]}",
            )
        )
    leaves, problems = _compose_leaves(
        verdicts, registration if registration is not None else record_registration
    )
    for problem in problems:
        mismatches.append(
            RegisteredMismatch(
                problem.key,
                f"the file holds a value its producer does not give: {problem.producer} is "
                f"{problem.kind.replace('_', ' ')} ({problem.reason})",
            )
        )
    document = registered_document(values)
    for key, produced in leaves.items():
        held = value_at(document, key)
        if held != produced:
            mismatches.append(
                RegisteredMismatch(
                    key,
                    f"the file holds {_short(held)}, its producer {_producer_of(key)} gives "
                    f"{_short(produced)}",
                )
            )
    return mismatches
