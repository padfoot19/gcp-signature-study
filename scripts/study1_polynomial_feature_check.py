"""Amendment 2026-12-10 ([G-2])'s check: each in-memory harness, both forms, 20 replicates.

Every in-memory synthetic calibration computes the §5.1 feature at τ_s* = 3 through its exact
polynomial form (:mod:`gcpsig.paths.polynomial_feature`). The amendment checks that form against
iisignature "through each harness's own entry point, on 20 replicates computed both ways. Every
verdict a record states must be equal. The largest relative difference in any feature coordinate,
and in any statistic a verdict reads, is recorded with the check". A harness whose check fails
computes the feature through iisignature: its ``DEFAULT_FEATURE_FORM`` is the one switch.

**What a task does.** One replicate of one harness, through the function the harness's lock-in run
calls for a replicate, twice on the same draws (the form is in no harness's seed):

1. through iisignature, with :func:`_feature_comparison` in place. Each §5.1 feature that run
   computes at τ_s* = 3 through the three iisignature bridges of
   :mod:`gcpsig.paths.polynomial_feature` is computed through the polynomial form too, by the call
   the harness makes in that form, and the two are folded into the statistics of
   ``docs/phase2_diagnostics.md`` 2026-12-10 (the measurement script's ``Worst``): absolute,
   elementwise relative, level-scale and term-scale differences;
2. through the polynomial form, counting the rows :func:`~gcpsig.paths.polynomial_feature.
   polynomial_features` computed and every ``iisignature.sig`` call (:func:`_polynomial_count`),
   so a harness whose lock-in path does not reach the form shows it.

Both records are written whole. ``summary`` compares them leaf by leaf: every leaf that is not a
float (a verdict, a count, a carrying half, a triggering subset, a locus) must be equal; every float
leaf's relative difference is recorded, the p-values' apart, and whether each p is equal.

**The harnesses** (:data:`HARNESSES`, in the cost order the task table runs): §6.8.6's period arm,
§9.4's battery on the period rule's tiles and on the central window, §6.8.7's period reading, §9.2's
period floors, §6.8.3's routing, §9.1–§9.2's event-set replicate at every c of the locked grid,
§6.8.3's generator batteries (i), (iii), (iv) and Outcome 8's (v), §6.8.6's central arm, §10's
directional cells (§7.6), and §6.8.4's XOR ablation (one task, its 20 simulations a substrate).
Their upstream values, which §9 sets at lock-in, are the drivers' provisional ones: c = 0.5,
N = 30, §9.2's provisional threshold and period floors, the recorded ρ*. §9.4's two harnesses read
their design runs' plans and sizings (the central 2026-11-22 run's, ``battery_nulls``, and the
period 2026-11-28 run's, ``s1_period_battery``), at this check's seed, and §6.8.7's period reading
reads the calendar's 465 events as its pilot did (its M of 467 waits on the owner's decision on the
period geometry).

**Seed.** :data:`SEED`, 2026121002, fixed in code before any replicate: a dated measurement's own
(CLAUDE.md; amendment 2026-10-08). No task draws a lock-in run's stream: each harness reads it
through its own slot (:data:`SLOT`).

Steps::

    plan    --out OUT --calendar CAL --battery-plan P --battery-sized DIR
            --period-battery-plan P --period-battery-sized F   (records each input by sha256)
    count   --out OUT
    task    --out OUT --index K        (writes OUT/records/task_KKKK.json, once)
    summary --out OUT                  (writes OUT/summary.json)

References
----------
Amendment 2026-12-10 ([G-2]), drafted in ``docs/drafts/amendments_2026-12-10_G.md`` at
``743930ee`` on ``s1-amend-drafts-final``. ``docs/phase2_diagnostics.md`` 2026-12-10, the map and its
measured difference; the check's own entry is that file's, dated by its run.
"""

from __future__ import annotations

import argparse
import contextlib
import dataclasses
import enum
import hashlib
import json
import math
import re
import statistics
import sys
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

import iisignature
import numpy as np
import numpy.typing as npt

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_battery_calibration as cal
import study1_genuineness_validation_period as gvp_driver
import study1_period_battery_calibration as pbc
import study1_period_floors as floors_driver
import study1_period_reading as reading_driver
import study1_polynomial_feature_measurement as meas

import gcpsig.paths.polynomial_feature as poly
from gcpsig.controls.anchor import bracket_grid
from gcpsig.controls.genuineness_control import carrier_triggered
from gcpsig.controls.runners import directional_cells_trigger as cells
from gcpsig.controls.runners import event_set_calibration as esc
from gcpsig.controls.runners import generator_routing as gr
from gcpsig.controls.runners import genuineness_validation as gvc
from gcpsig.controls.runners import genuineness_validation_period as gvp
from gcpsig.controls.runners import period_floors as pf
from gcpsig.controls.runners import period_reading as reading
from gcpsig.controls.runners import xor_ablation as xa
from gcpsig.controls.runners._verdict import run_provenance, start_state, unmoved
from gcpsig.controls.runners.event_set_calibration import DEFAULT_N_CAL
from gcpsig.controls.runners.phase4_enrichment_control import MAIN_SET_CALENDAR_SHA256
from gcpsig.mmd.permutation import B_PREREG
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.paths.polynomial_feature import FEATURE_FORM_IISIGNATURE, FEATURE_FORM_POLYNOMIAL
from gcpsig.paths.signature import LOCKED_PHI_C_GRID

F64 = npt.NDArray[np.float64]

#: The check's seed, fixed before any replicate (a dated measurement's own; CLAUDE.md).
SEED: Final[int] = 2026121002
#: Replicates a harness (amendment [G-2]: "20 replicates a harness").
REPLICATES: Final[int] = 20
#: §9.1's provisional c, the drivers' dry-run value.
C_PHI: Final[float] = 0.5
TAU: Final[int] = SUBPATH_TAU_HEADLINE
FORMS: Final[tuple[str, str]] = (FEATURE_FORM_IISIGNATURE, FEATURE_FORM_POLYNOMIAL)
PLAN_FILE: Final[str] = "plan.json"
RECORDS: Final[str] = "records"
SUMMARY_FILE: Final[str] = "summary.json"
KIND: Final[str] = "polynomial feature check, amendment 2026-12-10 [G-2]"

#: Each harness's slot in the check's seed: no two harnesses, and no lock-in run, share a stream.
SLOT: Final[dict[str, int]] = {
    "genuineness_period": 1,
    "battery_period": 2,
    "battery_central": 3,
    "period_reading": 4,
    "period_floors": 5,
    "generator_routing": 6,
    "event_set": 7,
    "generator_battery": 8,
    "genuineness_central": 9,
    "directional_cells": 10,
    "xor_ablation": 11,
}

#: §9.4's central cells a replicate reads, in turn: the plain null, its two missing-data nulls,
#: and the power cells sized on the design run's ``main_thinned`` geometry.
BATTERY_CELLS: Final[tuple[str, ...]] = (
    "null",
    "family:Orion",
    "population",
    "category:diffuse_onset",
    "missing_cell",
    "family:Mindsong",
    "missing_outage",
    "family:PEAR_portable",
)
BATTERY_GEOMETRY: Final[str] = "main_thinned"

#: Leaves the two forms' records differ in by construction, or that time the run.
IGNORED: Final[frozenset[str]] = frozenset(
    {
        *poly.FEATURE_FORM_FIELDS,
        "cpu_seconds",
        "provenance",
        "wall_s",
        "started",
        "design_sha256",
    }
)
#: A leaf is a p-value when its key, or its list's key, names one.
_P_KEY = re.compile(r"(^|_)p(_|$)")


# ---------------------------------------------------------------------------
# The inputs
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Inputs:
    """The files the check reads, each held to the sha256 its plan recorded."""

    calendar: Path
    battery_plan: Path
    battery_sized: Path
    period_battery_plan: Path
    period_battery_sized: Path


_CACHE: dict[str, Any] = {}


def _cached(key: str, make: Callable[[], Any]) -> Any:
    if key not in _CACHE:
        _CACHE[key] = make()
    return _CACHE[key]


def _sha256(path: Path) -> str:
    if path.is_dir():
        digest = hashlib.sha256()
        for item in sorted(path.glob("*.json")):
            digest.update(item.name.encode() + b"\0" + item.read_bytes())
        return digest.hexdigest()
    return hashlib.sha256(path.read_bytes()).hexdigest()


def battery_magnitudes(directory: Path) -> dict[str, Any]:
    """Return the design run's sizing files, keyed as ``study1_battery_calibration.run_block`` reads.

    The key is ``"<geometry>|<base cell>"``.
    """
    out: dict[str, Any] = {}
    for path in sorted(directory.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        out[f"{doc['geometry']}|{cal.Cell.parse(doc['cell']).name}"] = doc
    return out


# ---------------------------------------------------------------------------
# The harnesses: one replicate in one form, through the function its lock-in run calls
# ---------------------------------------------------------------------------


def _event_set_spec(r: int, form: str, **changes: Any) -> esc._ReplicateSpec:
    base = esc._ReplicateSpec(
        master_seed=SEED,
        arm=SLOT["event_set"],
        rho=0.0,
        c_phi=C_PHI,
        replicate=r,
        m_events=esc.DEFAULT_M_EVENTS,
        n_baseline_per_event=esc.DEFAULT_N_BASELINE_PER_EVENT,
        T_seconds=esc.DEFAULT_T_SECONDS,
        n_eggs=DEFAULT_N_CAL,
        depth=esc.DEFAULT_DEPTH,
        B=B_PREREG,
        chunk_size=esc.DEFAULT_CHUNK_SIZE,
        with_phase5=True,
        sub_window_tau=TAU,
        feature_form=form,
    )
    return replace(base, **changes)


def _bracket() -> tuple[float, ...]:
    return bracket_grid(n_eggs=DEFAULT_N_CAL, T_w_seconds=float(esc.DEFAULT_T_SECONDS))


def run_event_set(r: int, form: str, inputs: Inputs) -> dict[str, Any]:
    """§9.1–§9.2's replicate (``simulate_replicate`` then ``replicate_outcome``), read at every c.

    ρ steps through 0 and the §9.2 bracket's eleven points, so the replicates cross the cut.
    """
    grid = (0.0, *_bracket())
    spec = _event_set_spec(r, form, rho=grid[r % len(grid)])
    draws = esc.simulate_replicate(spec)
    return {
        "rho": spec.rho,
        "by_c": {
            repr(c): esc.replicate_outcome(replace(spec, c_phi=c, with_phase5=c == C_PHI), draws)
            for c in LOCKED_PHI_C_GRID
        },
    }


def run_generator_battery(r: int, form: str, inputs: Inputs) -> dict[str, Any]:
    """§6.8.3's generators (i), (iii), (iv) and Outcome 8's (v), in turn, each at its grid's middle."""
    label = ("i", "iii", "iv", "v")[r % 4]
    if label == "v":
        grid, injection = _bracket(), esc.OUTCOME8_INJECTION
    else:
        grid = {
            "i": esc.generator_i_grid(),
            "iii": esc.generator_iii_grid(),
            "iv": esc.GENERATOR_IV_GRID,
        }[label]
        injection = esc.GENERATOR_INJECTION[label]
    spec = _event_set_spec(
        r,
        form,
        arm=100 * SLOT["generator_battery"] + r % 4,
        rho=grid[len(grid) // 2],
        injection=injection,
        with_d2=label == "iv",
    )
    return {"generator": label, "rho": spec.rho, "outcome": esc._run_replicate(spec)}


def run_generator_routing(r: int, form: str, inputs: Inputs) -> dict[str, Any]:
    """§6.8.3's routing replicate, its arms (ii), (iii), (v) and the shared null in turn."""
    label = ("ii", "iii", "v", gr.NULL_LABEL)[r % 4]
    specs = gr.arm_specs(
        label,
        c_phi=C_PHI,
        seed=SEED + SLOT["generator_routing"],
        n_replicates=r + 1,
        feature_form=form,
    )
    return {"arm": label, "record": gr.routing_replicate(specs[r], label=label)}


def run_genuineness_central(r: int, form: str, inputs: Inputs) -> dict[str, Any]:
    """§6.8.6's central arm: its uniform and carrier halves in turn, at §9.2's provisional floor."""
    plan = gvc.ValidationPlan(
        es_floor=cal.THRESHOLD,
        c_phi=C_PHI,
        seed=SEED + SLOT["genuineness_central"],
        feature_form=form,
    )
    arm = ("uniform", "carrier")[r % 2]
    report = gvc.validation_replicate(plan, arm, r // 2)
    return {"arm": arm, "carrier_triggered": carrier_triggered(report), "report": report}


def _period_events(inputs: Inputs) -> Any:
    return _cached("gvp_events", lambda: gvp_driver.admitted(inputs.calendar))


def run_genuineness_period(r: int, form: str, inputs: Inputs) -> dict[str, Any]:
    """§6.8.6's period arm: its uniform and carrier halves in turn, at §9.2's provisional floors."""
    events, years, left = _period_events(inputs)
    plan = gvp.PeriodValidationPlan(
        floor_keep=gvp_driver.PROVISIONAL["floor_keep"],
        floor_flip=gvp_driver.PROVISIONAL["floor_flip"],
        c_phi=C_PHI,
        n_eggs=DEFAULT_N_CAL,
        m_events=len(events),
        calendar_sha256=_sha256(inputs.calendar),
        left=left,
        seed=SEED + SLOT["genuineness_period"],
        feature_form=form,
    )
    half = gvp.HALVES[r % 2]
    return gvp.run_replicate(events, years, half, r // 2, plan)


def run_period_reading(r: int, form: str, inputs: Inputs) -> dict[str, Any]:
    """§6.8.7's period reading: its four points in turn, at the recorded ρ*."""
    layouts, left = _cached("layouts", lambda: reading_driver.layouts_of(inputs.calendar))
    plan = reading.ReadingPlan(
        c_phi=C_PHI,
        n_eggs=DEFAULT_N_CAL,
        rho_star=reading_driver.PROVISIONAL["rho_star"],
        m_events=len(layouts),
        period_events=sum(layout.tiles is not None for layout in layouts),
        calendar_sha256=_sha256(inputs.calendar),
        left=left,
        seed=SEED + SLOT["period_reading"],
        feature_form=form,
    )
    point = reading.POINTS[r % len(reading.POINTS)].name
    return reading.run_replicate(layouts, point, r // len(reading.POINTS), plan)


def run_period_floors(r: int, form: str, inputs: Inputs) -> dict[str, Any]:
    """§9.2's period floors: a set of each injection in turn, at its search's middle multiple."""
    events, _left = _cached("floors_events", lambda: floors_driver._admitted(inputs.calendar))
    first = {spec.name: spec for spec in pf.next_runs({})}
    injection = pf.INJECTIONS[r % len(pf.INJECTIONS)]
    spec = first[f"search_{injection}_+0"]
    record = pf.run_set(
        events,
        injection,
        spec.multiple,
        c_phi=C_PHI,
        n_eggs=DEFAULT_N_CAL,
        seed=np.random.SeedSequence([SEED, SLOT["period_floors"], r]),
        feature_form=form,
    )
    return {"injection": injection, "multiple": spec.multiple, "record": record}


def run_directional_cells(r: int, form: str, inputs: Inputs) -> dict[str, Any]:
    """§10's trigger: the verification's directional cells in turn."""
    every = cells.trigger_cells()
    cell = every[r % len(every)]
    return cells.measure_trigger_replicate(
        cell,
        r,
        seed_sequence=np.random.SeedSequence([SEED, SLOT["directional_cells"], r]),
        feature_form=form,
    )


def run_xor_ablation(r: int, form: str, inputs: Inputs) -> dict[str, Any]:
    """§6.8.4's run at its registered geometry, 20 simulations a substrate, each Test B's p kept."""
    level_ps: list[list[float]] = []
    test_b = vars(xa)["run_test_b_on_features"]

    def spy(*args: Any, **kwargs: Any) -> Any:
        result = test_b(*args, **kwargs)
        level_ps.append(
            [
                float(result.level_p_values_unadjusted[n])
                for n in sorted(result.level_p_values_unadjusted)
            ]
        )
        return result

    with _patched(xa, "run_test_b_on_features", spy):
        result = xa.run_xor_ablation(
            c_phi=C_PHI,
            n_simulations=REPLICATES,
            seed=SEED + SLOT["xor_ablation"],
            feature_form=form,
        )
    return {"result": result, "level_p_values_unadjusted": level_ps}


def run_battery_central(r: int, form: str, inputs: Inputs) -> dict[str, Any]:
    """§9.4's battery on the central window (``run_block``), its cells in turn."""
    plan = dict(_cached("battery_plan", lambda: json.loads(inputs.battery_plan.read_bytes())))
    plan |= {"seed": SEED + SLOT["battery_central"], "feature_form": form}
    magnitudes = _cached("battery_sized", lambda: battery_magnitudes(inputs.battery_sized))
    cal.configure(plan)
    cell = BATTERY_CELLS[r % len(BATTERY_CELLS)]
    task = {"geometry": BATTERY_GEOMETRY, "cell": cell, "first": r, "last": r + 1}
    (row,) = cal.run_block(plan, magnitudes, task)
    return {"cell": cell, "row": row}


def run_battery_period(r: int, form: str, inputs: Inputs) -> dict[str, Any]:
    """§9.4's battery on the period rule's tiles: a shared replicate, every power cell and the null."""
    design = dict(
        _cached("period_plan", lambda: json.loads(inputs.period_battery_plan.read_bytes()))
    )
    design |= {"seed": SEED + SLOT["battery_period"], "feature_form": form}
    sized = _cached("period_sized", lambda: json.loads(inputs.period_battery_sized.read_bytes()))
    pbc.configure(design)
    return pbc.run_task(pbc.Task("shared", r), design, sized)


@dataclass(frozen=True)
class Harness:
    """One harness: its name, the section it serves, its replicate runner and its task count."""

    name: str
    section: str
    run: Callable[[int, str, Inputs], dict[str, Any]]
    replicates: int = REPLICATES


#: In the order the task table runs them: the costliest first.
HARNESSES: Final[tuple[Harness, ...]] = (
    Harness("genuineness_period", "§6.8.6 period arm", run_genuineness_period),
    Harness("battery_period", "§9.4 battery, period rule", run_battery_period),
    Harness("period_reading", "§6.8.7 period reading", run_period_reading),
    Harness("period_floors", "§9.2 period floors", run_period_floors),
    Harness("battery_central", "§9.4 battery, central window", run_battery_central),
    Harness("generator_routing", "§6.8.3 routing", run_generator_routing),
    Harness("event_set", "§9.1-§9.2 event-set calibration", run_event_set),
    Harness("generator_battery", "§6.8.3 generators (i), (iii), (iv), (v)", run_generator_battery),
    Harness("genuineness_central", "§6.8.6 central arm", run_genuineness_central),
    Harness("directional_cells", "§7.6 / §10 directional cells", run_directional_cells),
    Harness("xor_ablation", "§6.8.4 XOR ablation", run_xor_ablation, replicates=1),
)
_BY_NAME: Final[dict[str, Harness]] = {h.name: h for h in HARNESSES}


def task_table() -> list[tuple[str, int]]:
    """Return every task, ``(harness, replicate)``, in run order."""
    return [(h.name, r) for h in HARNESSES for r in range(h.replicates)]


# ---------------------------------------------------------------------------
# The instruments
# ---------------------------------------------------------------------------


@contextlib.contextmanager
def _patched(owner: Any, name: str, value: Any) -> Iterator[None]:
    old = getattr(owner, name)
    setattr(owner, name, value)
    try:
        yield
    finally:
        setattr(owner, name, old)


@dataclass
class FeatureComparison:
    """The polynomial form against iisignature on every feature an iisignature run computed."""

    by_depth: dict[int, Any] = dataclasses.field(default_factory=dict)
    vectors: int = 0
    calls: int = 0

    def fold(self, reference: F64, candidate: F64, scale: F64, depth: int) -> None:
        """Fold one call's rows: iisignature's, the polynomial form's and their term scales."""
        worst = self.by_depth.setdefault(depth, meas.Worst())
        for i in range(reference.shape[0]):
            worst.update(reference[i], candidate[i], depth, scale[i])
        self.vectors += reference.shape[0]
        self.calls += 1

    def as_json(self) -> dict[str, Any]:
        """Return the comparison as the record writes it."""
        return {
            "vectors": self.vectors,
            "calls": self.calls,
            "by_depth": {
                str(depth): {
                    **w.as_dict(),
                    "relative_word_name": meas.word_name(w.relative_word, depth),
                    "term_scale_word_name": meas.word_name(w.term_scale_word, depth),
                }
                for depth, w in sorted(self.by_depth.items())
            },
        }


def _term_scale(nets: Sequence[F64], flags: Sequence[npt.NDArray[np.bool_]], depth: int) -> F64:
    """Return each row's term scale, rows of one length in one batch.

    The term scale is the polynomial form on the steps' magnitudes: every coefficient of the exact
    map is non-negative (``docs/phase2_diagnostics.md`` 2026-12-10).
    """
    out = np.empty((len(nets), poly.polynomial_map(depth).coef.shape[1]), dtype=np.float64)
    groups: dict[int, list[int]] = {}
    for i, n in enumerate(nets):
        groups.setdefault(int(n.shape[0]), []).append(i)
    for indices in groups.values():
        out[indices] = poly.polynomial_features(
            np.abs(np.stack([nets[i] for i in indices])),
            tau=TAU,
            depth=depth,
            reported=np.stack([flags[i] for i in indices]),
        )
    return out


@contextlib.contextmanager
def _feature_comparison() -> Iterator[FeatureComparison]:
    """Fold the polynomial form against every τ_s* feature the three iisignature bridges compute.

    Each candidate is the call the harness makes in the polynomial form: the window bridge's
    ``stack_features`` on the same windows (one batch a duration, as the form runs), and the series
    bridge's ``polynomial_features`` on the row (the form runs the rows as one batch; the matrix
    product's summation order is the only difference, of order ε).
    """
    comparison = FeatureComparison()
    stack, one, series = (
        vars(poly)["stack_window_features"],
        vars(poly)["window_feature"],
        vars(poly)["subpath_expected_signature"],
    )

    def windows_fold(windows: Sequence[Any], reference: F64, depth: int) -> None:
        candidate = poly.stack_features(windows, tau=TAU, depth=depth, form=FEATURE_FORM_POLYNOMIAL)
        nets = [np.asarray(w.network_z_series(), dtype=np.float64) for w in windows]
        flags = [np.asarray(w.reported_seconds(), dtype=np.bool_) for w in windows]
        comparison.fold(np.atleast_2d(reference), candidate, _term_scale(nets, flags, depth), depth)

    def stack_hook(windows: Sequence[Any], *, tau: int, depth: int) -> F64:
        out: F64 = stack(windows, tau=tau, depth=depth)
        if tau == TAU and depth in poly.MAP_RANKS:
            windows_fold(windows, out, depth)
        return out

    def one_hook(window: Any, *, tau: int, depth: int) -> F64:
        out: F64 = one(window, tau=tau, depth=depth)
        if tau == TAU and depth in poly.MAP_RANKS:
            windows_fold([window], out, depth)
        return out

    def series_hook(
        net_z: Any, *, tau: int, depth: int, reported: npt.NDArray[np.bool_] | None = None
    ) -> F64:
        out: F64 = series(net_z, tau=tau, depth=depth, reported=reported)
        if tau == TAU and depth in poly.MAP_RANKS:
            net = np.asarray(net_z, dtype=np.float64)
            flag = np.ones(net.shape, dtype=np.bool_) if reported is None else np.asarray(reported)
            candidate = poly.polynomial_features(
                net[None], tau=tau, depth=depth, reported=flag[None]
            )
            comparison.fold(out[None], candidate, _term_scale([net], [flag], depth), depth)
        return out

    with (
        _patched(poly, "stack_window_features", stack_hook),
        _patched(poly, "window_feature", one_hook),
        _patched(poly, "subpath_expected_signature", series_hook),
    ):
        yield comparison


@dataclass
class PolynomialCount:
    """What a polynomial run computed: the form's rows, and every iisignature call it still made."""

    polynomial_rows: int = 0
    iisignature_calls: int = 0


@contextlib.contextmanager
def _polynomial_count() -> Iterator[PolynomialCount]:
    count = PolynomialCount()
    features, sig = poly.polynomial_features, iisignature.sig

    def features_hook(net_z: Any, **kwargs: Any) -> F64:
        out: F64 = features(net_z, **kwargs)
        count.polynomial_rows += int(out.shape[0])
        return out

    def sig_hook(*args: Any, **kwargs: Any) -> Any:
        count.iisignature_calls += 1
        return sig(*args, **kwargs)

    with (
        _patched(poly, "polynomial_features", features_hook),
        _patched(iisignature, "sig", sig_hook),
    ):
        yield count


# ---------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------


def jsonable(obj: Any) -> Any:
    """Return ``obj`` as JSON: dataclasses as dicts, enums by value, numpy as Python."""
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {f.name: jsonable(getattr(obj, f.name)) for f in dataclasses.fields(obj)}
    if isinstance(obj, enum.Enum):
        return jsonable(obj.value)
    if isinstance(obj, Mapping):
        return {str(k): jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [jsonable(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return jsonable(obj.tolist())
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, float) and not math.isfinite(obj):
        return repr(obj)
    return obj


def run_one(index: int, inputs: Inputs) -> dict[str, Any]:
    """Run task ``index`` in both forms and return its record (the module docstring)."""
    name, replicate = task_table()[index]
    harness = _BY_NAME[name]
    wall: dict[str, float] = {}
    with _feature_comparison() as comparison:
        clock = time.perf_counter()
        through_iisignature = jsonable(harness.run(replicate, FEATURE_FORM_IISIGNATURE, inputs))
        wall[FEATURE_FORM_IISIGNATURE] = time.perf_counter() - clock
    with _polynomial_count() as count:
        clock = time.perf_counter()
        through_polynomial = jsonable(harness.run(replicate, FEATURE_FORM_POLYNOMIAL, inputs))
        wall[FEATURE_FORM_POLYNOMIAL] = time.perf_counter() - clock
    return {
        "kind": KIND,
        "seed": SEED,
        "task": index,
        "harness": name,
        "section": harness.section,
        "replicate": replicate,
        "records": {
            FEATURE_FORM_IISIGNATURE: through_iisignature,
            FEATURE_FORM_POLYNOMIAL: through_polynomial,
        },
        "features": comparison.as_json(),
        "polynomial_run": dataclasses.asdict(count),
        "wall_s_by_form": wall,
    }


# ---------------------------------------------------------------------------
# The comparison
# ---------------------------------------------------------------------------


@dataclass
class Comparison:
    """Two records compared leaf by leaf."""

    unequal: list[dict[str, Any]] = dataclasses.field(default_factory=list)
    floats: int = 0
    floats_unequal: int = 0
    max_relative: float = 0.0
    max_relative_at: str | None = None
    p_values: int = 0
    p_values_unequal: int = 0
    max_p_relative: float = 0.0
    #: Each unequal p, with both values: a p one count apart is a tie the forms round apart.
    p_unequal: list[dict[str, Any]] = dataclasses.field(default_factory=list)

    def number(self, a: float, b: float, path: str, is_p: bool) -> None:
        """Fold one float leaf's two values; ``is_p`` when it is a p-value."""
        self.floats += 1
        if a == b or (math.isnan(a) and math.isnan(b)):
            rel = 0.0
        else:
            self.floats_unequal += 1
            big = max(abs(a), abs(b))
            rel = abs(a - b) / big if math.isfinite(big) and big > 0 else math.inf
        if rel > self.max_relative or self.max_relative_at is None:
            self.max_relative, self.max_relative_at = rel, path
        if is_p:
            self.p_values += 1
            self.max_p_relative = max(self.max_p_relative, rel)
            if rel > 0:
                self.p_values_unequal += 1
                self.p_unequal.append({"path": path, "a": a, "b": b})


def _float_of(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, float):
        return value
    if isinstance(value, str) and value in ("nan", "inf", "-inf"):
        return float(value)
    return None


def compare(
    a: Any, b: Any, path: str = "", key: str = "", out: Comparison | None = None
) -> Comparison:
    """Compare two records: every non-float leaf must be equal; float leaves are measured."""
    out = Comparison() if out is None else out
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k in IGNORED:
                continue
            if k not in a or k not in b:
                out.unequal.append({"path": f"{path}.{k}", "a": a.get(k), "b": b.get(k)})
            else:
                compare(a[k], b[k], f"{path}.{k}", k, out)
        return out
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.unequal.append({"path": path, "a": f"{len(a)} items", "b": f"{len(b)} items"})
            return out
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            compare(x, y, f"{path}[{i}]", key, out)
        return out
    fa, fb = _float_of(a), _float_of(b)
    if fa is not None and fb is not None:
        out.number(fa, fb, path, bool(_P_KEY.search(key)))
    elif type(a) is not type(b) or a != b:
        # By type too: True == 1.0 == 1 in Python, and a verdict that became a number is unequal.
        out.unequal.append({"path": path, "a": a, "b": b})
    return out


def _merge_features(parts: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    maxima = (
        "absolute",
        "relative",
        "level_scale_relative",
        "vector_scale_relative",
        "term_scale_relative",
    )
    sums = (
        "compared",
        "exact_zero_references",
        "nonzero_at_exact_zero",
        "nonzero_at_zero_term_scale",
    )
    merged: dict[str, dict[str, Any]] = {}
    for part in parts:
        for depth, w in part["by_depth"].items():
            m = merged.setdefault(depth, dict.fromkeys(maxima, 0.0) | dict.fromkeys(sums, 0))
            for k in sums:
                m[k] += w[k]
            for k in maxima:
                if w[k] > m[k]:
                    m[k] = w[k]
                    if k == "term_scale_relative":
                        m["term_scale_word_name"] = w["term_scale_word_name"]
                    if k == "relative":
                        m["relative_word_name"] = w["relative_word_name"]
                        m["relative_at_reference"] = w["relative_at_reference"]
    return merged


def summarise(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Compose the check: per harness, whether every verdict is equal, and how far the forms are."""
    by_harness: dict[str, list[Mapping[str, Any]]] = {}
    for row in rows:
        by_harness.setdefault(str(row["harness"]), []).append(row)
    harnesses: dict[str, Any] = {}
    for h in HARNESSES:
        mine = sorted(by_harness.get(h.name, []), key=lambda row: int(row["replicate"]))
        comparisons = [
            compare(
                row["records"][FEATURE_FORM_IISIGNATURE], row["records"][FEATURE_FORM_POLYNOMIAL]
            )
            for row in mine
        ]
        vectors = sum(int(row["features"]["vectors"]) for row in mine)
        rows_poly = sum(int(row["polynomial_run"]["polynomial_rows"]) for row in mine)
        unequal = [
            {"replicate": row["replicate"], **u}
            for row, c in zip(mine, comparisons, strict=True)
            for u in c.unequal
        ]
        p_unequal = [
            {"replicate": row["replicate"], **u}
            for row, c in zip(mine, comparisons, strict=True)
            for u in c.p_unequal
        ]
        worst = max(comparisons, key=lambda c: c.max_relative, default=None)
        complete = len(mine) == h.replicates
        instrumented = vectors > 0 and rows_poly > 0
        harnesses[h.name] = {
            "section": h.section,
            "tasks": len(mine),
            "complete": complete,
            "instrumented": instrumented,
            "verdicts_equal": complete and instrumented and not unequal,
            "unequal_leaves": unequal[:50],
            "unequal_leaf_count": len(unequal),
            "float_leaves": sum(c.floats for c in comparisons),
            "float_leaves_unequal": sum(c.floats_unequal for c in comparisons),
            "max_relative_difference": None if worst is None else worst.max_relative,
            "max_relative_difference_at": None if worst is None else worst.max_relative_at,
            "p_values": sum(c.p_values for c in comparisons),
            "p_values_unequal": sum(c.p_values_unequal for c in comparisons),
            "p_unequal": p_unequal[:50],
            "max_p_relative_difference": max((c.max_p_relative for c in comparisons), default=None),
            "features": {
                "vectors": vectors,
                "polynomial_rows": rows_poly,
                "iisignature_calls_in_polynomial_runs": sum(
                    int(row["polynomial_run"]["iisignature_calls"]) for row in mine
                ),
                "by_depth": _merge_features([row["features"] for row in mine]),
            },
            "wall_s_by_form": {
                form: {
                    "total": sum(float(row["wall_s_by_form"][form]) for row in mine),
                    "median": statistics.median(float(row["wall_s_by_form"][form]) for row in mine)
                    if mine
                    else None,
                }
                for form in FORMS
            },
        }
    return {
        "kind": KIND,
        "seed": SEED,
        "tasks": len(rows),
        "every_harness_equal": all(v["verdicts_equal"] for v in harnesses.values()),
        "harnesses": harnesses,
    }


# ---------------------------------------------------------------------------
# The steps
# ---------------------------------------------------------------------------


def _inputs(doc: Mapping[str, Any]) -> Inputs:
    """Return the plan's inputs, each refused if its bytes are not the ones the plan recorded."""
    inputs = Inputs(**{k: Path(v["path"]) for k, v in doc["inputs"].items()})
    for name, entry in doc["inputs"].items():
        if _sha256(getattr(inputs, name)) != entry["sha256"]:
            raise ValueError(f"{name} {entry['path']} is not the file the plan recorded")
    return inputs


def _plan(out: Path) -> dict[str, Any]:
    doc: dict[str, Any] = json.loads((out / PLAN_FILE).read_text(encoding="utf-8"))
    if doc.get("kind") != KIND or doc.get("seed") != SEED:
        raise ValueError(f"{out / PLAN_FILE} is not this check's plan")
    return doc


def cmd_plan(args: argparse.Namespace) -> int:
    """Write the plan: each input's path and sha256, the calendar held to the main set's."""
    paths = {
        "calendar": args.calendar,
        "battery_plan": args.battery_plan,
        "battery_sized": args.battery_sized,
        "period_battery_plan": args.period_battery_plan,
        "period_battery_sized": args.period_battery_sized,
    }
    if _sha256(args.calendar) != MAIN_SET_CALENDAR_SHA256:
        raise ValueError(f"{args.calendar} is not the pinned calendar")
    doc = {
        "kind": KIND,
        "seed": SEED,
        "replicates": REPLICATES,
        "c_phi": C_PHI,
        "tasks": len(task_table()),
        "inputs": {
            k: {"path": str(Path(v).resolve()), "sha256": _sha256(Path(v))}
            for k, v in paths.items()
        },
    }
    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / PLAN_FILE, "x", encoding="utf-8") as handle:
        json.dump(doc, handle, indent=2)
    print(f"planned {doc['tasks']} tasks at seed {SEED}")
    return 0


def cmd_task(args: argparse.Namespace) -> int:
    """Run one task in both forms and write its record once."""
    commit = start_state(Path(__file__))
    inputs = _inputs(_plan(args.out))
    path = args.out / RECORDS / f"task_{args.index:04d}.json"
    if path.exists():
        print(f"task {args.index}: recorded already")
        return 0
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    record = run_one(args.index, inputs)
    unmoved(commit, Path(__file__))
    record["provenance"] = run_provenance(
        started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=commit
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8") as handle:
        json.dump(record, handle)
    print(
        f"task {args.index} ({record['harness']} {record['replicate']}): "
        f"{record['wall_s_by_form']}; {record['features']['vectors']} vectors compared"
    )
    return 0


def cmd_summary(args: argparse.Namespace) -> int:
    """Compose every record written into ``summary.json`` and print each harness's line."""
    _plan(args.out)
    rows = [
        json.loads(p.read_text(encoding="utf-8"))
        for p in sorted((args.out / RECORDS).glob("task_*.json"))
    ]
    summary = summarise(rows)
    with open(args.out / SUMMARY_FILE, "w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2)
    for name, h in summary["harnesses"].items():
        print(
            f"{name}: {h['tasks']} tasks, verdicts equal {h['verdicts_equal']}, "
            f"max rel {h['max_relative_difference']}, p unequal {h['p_values_unequal']}"
            f"/{h['p_values']}, {h['features']['vectors']} vectors"
        )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run one step."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    p = steps.add_parser("plan")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--calendar", type=Path, required=True)
    p.add_argument("--battery-plan", type=Path, required=True)
    p.add_argument("--battery-sized", type=Path, required=True)
    p.add_argument("--period-battery-plan", type=Path, required=True)
    p.add_argument("--period-battery-sized", type=Path, required=True)
    c = steps.add_parser("count")
    c.add_argument("--out", type=Path, required=True)
    t = steps.add_parser("task")
    t.add_argument("--out", type=Path, required=True)
    t.add_argument("--index", type=int, required=True)
    s = steps.add_parser("summary")
    s.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.step == "plan":
        return cmd_plan(args)
    if args.step == "count":
        print(_plan(args.out)["tasks"])
        return 0
    if args.step == "task":
        return cmd_task(args)
    return cmd_summary(args)


if __name__ == "__main__":
    sys.exit(main())
