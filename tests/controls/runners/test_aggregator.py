"""Tests for :mod:`gcpsig.controls.runners.aggregator`."""

from __future__ import annotations

import copy
import dataclasses
import functools
import json
import math
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from gcpsig.config import RNG_SEED
from gcpsig.controls.anchor import bracket_grid
from gcpsig.controls.calibration_utils import replicates_for_cut
from gcpsig.controls.runners import aggregator, battery_lockin, period_reading, registered_writer
from gcpsig.controls.runners import genuineness_validation_period as gv_period
from gcpsig.controls.runners._verdict import (
    GIT_COMMIT_UNAVAILABLE,
    VERDICT_SCHEMA_VERSION,
)
from gcpsig.controls.runners.aggregator import (
    _OUTCOMES_DEPENDING_ON,
    _OUTCOMES_MISSING_PHASE4_CONTROL,
    EVENT_SET_CONTROL_ID,
    KNOWN_CONTROL_IDS,
    OUTCOME8_SET_CONTROL_ID,
    PHASE4_ANOMALY_SCAN_CONTROL_ID,
    PHASE4_ENRICHMENT_CONTROL_ID,
    PREREGISTERED_DEFAULTS,
    SEVERITY_BLOCKING,
    SEVERITY_REFUSAL,
    SEVERITY_WARNING,
    TIMING_ARCHIVE_CONTROL_ID,
    LockInVerdict,
    aggregate_verdicts,
)
from gcpsig.controls.runners.battery_lockin import CONTROL_ID as BATTERY_LOCKIN_CONTROL_ID
from gcpsig.controls.runners.directional_cells_trigger import (
    CONTROL_ID as DIRECTIONAL_CELLS_CONTROL_ID,
)
from gcpsig.controls.runners.directional_cells_trigger import (
    compose_directional_cells,
    measure_trigger_replicate,
    trigger_cells,
)
from gcpsig.controls.runners.e_calibration import E_CALIBRATION_ID
from gcpsig.controls.runners.event_set_calibration import (
    GENERATOR_I_CONTROL_ID,
    GENERATOR_III_CONTROL_ID,
    GENERATOR_IV_CONTROL_ID,
)
from gcpsig.controls.runners.genuineness_validation import (
    CONTROL_ID as GENUINENESS_VALIDATION_CONTROL_ID,
)
from gcpsig.controls.runners.genuineness_validation import VALIDATION_STREAMS
from gcpsig.controls.runners.genuineness_validation_period import (
    CONTROL_ID as GENUINENESS_PERIOD_CONTROL_ID,
)
from gcpsig.controls.runners.lock_record import build_lock_record, write_lock_record
from gcpsig.controls.runners.mask_family_validation import (
    CONTROL_ID as MASK_FAMILY_VALIDATION_CONTROL_ID,
)
from gcpsig.controls.runners.period_floors import CONTROL_ID as PERIOD_FLOORS_CONTROL_ID
from gcpsig.controls.runners.period_reading import CONTROL_ID as PERIOD_READING_CONTROL_ID
from gcpsig.controls.runners.phase4_enrichment_control import (
    CONTROL_ID as _RUNNER_PHASE4_ENRICHMENT_CONTROL_ID,
)
from gcpsig.controls.runners.power_sweep import CONTROL_ID as POWER_SWEEP_CONTROL_ID
from gcpsig.controls.runners.power_sweep import DEFAULT_C_GRID, OUTCOME8_CONTROL_ID
from gcpsig.controls.runners.registered_writer import compose_registered
from gcpsig.controls.runners.uniformity import (
    PSEUDORANDOM_CONTROL_ID,
    SHUFFLED_EVENT_CONTROL_ID,
)
from gcpsig.controls.runners.xor_ablation import CONTROL_ID as XOR_ABLATION_CONTROL_ID
from gcpsig.paths.polynomial_feature import POLYNOMIAL_FEATURE_DIGEST
from gcpsig.registered import RegisteredValuesError, write_registered
from tests.controls.runners import (
    battery_records,
    mask_family_records,
    null_records,
    period_arm_records,
    reading_records,
)
from tests.controls.runners.cells_records import envelope_of
from tests.controls.runners.cells_records import passing_envelope as passing_cells_envelope
from tests.controls.runners.floors_records import passing_envelope as passing_floors_envelope

# The gate is read on the pre-registration with no R recorded, whatever its header says today
# (``tests/conftest.py``, ``gate_before_r``): the verdicts here are made up, and tied to no commit.
pytestmark = pytest.mark.usefixtures("gate_before_r")

_REFUSAL_PREFIX = f"{SEVERITY_REFUSAL}:"
#: Stands for "delete the field" in a parametrize table.
_MISSING_FIELD = object()
_BLOCKING_PREFIX = f"{SEVERITY_BLOCKING}:"
_WARNING_PREFIX = f"{SEVERITY_WARNING}:"


def _refusals(verdict: LockInVerdict) -> list[str]:
    return [r for r in verdict.lock_in_failure_reasons if r.startswith(_REFUSAL_PREFIX)]


def _blockings(verdict: LockInVerdict) -> list[str]:
    return [r for r in verdict.lock_in_failure_reasons if r.startswith(_BLOCKING_PREFIX)]


def _warnings(verdict: LockInVerdict) -> list[str]:
    return [r for r in verdict.lock_in_failure_reasons if r.startswith(_WARNING_PREFIX)]


_FIXED_GIT_COMMIT = "deadbeef"
_FIXED_TIMESTAMP = datetime(2026, 5, 14, 12, 0, 0, tzinfo=timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Verdict-file builders
# ---------------------------------------------------------------------------


def _envelope(
    control_id: str, result: dict[str, Any], *, git_commit: str = _FIXED_GIT_COMMIT
) -> dict[str, Any]:
    """Wrap a result dict in the standard verdict envelope."""
    return {
        "schema_version": VERDICT_SCHEMA_VERSION,
        "control_id": control_id,
        "timestamp": _FIXED_TIMESTAMP,
        "git_commit": git_commit,
        "notes": "test fixture",
        "result": result,
    }


def _power_sweep_result(
    *,
    phi_scaling_passed: bool = True,
    effect_size_threshold_passed: bool = True,
    synthetic_injection_passed: bool = True,
    phase5_injection_passed: bool = True,
    selected_c: float | None = 1.5,
    **config_overrides: Any,
) -> dict[str, Any]:
    """A minimal legacy PowerSweepResult-shaped dict. It gates nothing since 2026-09-25 (K6)."""
    config_echo: dict[str, Any] = {
        "injection": "inter_egg_correlation",
        "depth": 5,
        "T_seconds": 900,
        "c_grid": [float(c) for c in DEFAULT_C_GRID],
        "n_simulations_per_cell": 200,
        "B": 10_000,
        "seed": RNG_SEED,
    }
    config_echo.update(config_overrides)
    return {
        "simulation_grid": {},
        "mean_mmd_grid": {},
        "type_i_by_c": {},
        "selected_c": selected_c,
        "selection_failed": selected_c is None,
        "selection_failure_reason": None,
        "tie_set": [],
        "phi_scaling_passed": phi_scaling_passed,
        "effect_size_threshold_for_clean_rejection": 0.05 if effect_size_threshold_passed else None,
        "effect_size_threshold_passed": effect_size_threshold_passed,
        "effect_size_failure_reason": None,
        "synthetic_injection_passed": synthetic_injection_passed,
        "synthetic_injection_failure_reason": None,
        "phase5_simulation_grid": {},
        "phase5_injection_passed": phase5_injection_passed,
        "phase5_injection_failure_reason": None,
        "power_at_realistic_rho": 0.4,
        "phase5_power_at_realistic_rho": 0.2,
        "injection": "inter_egg_correlation",
        "criterion": {},
        "n_simulations_per_cell": 200,
        "B": 10_000,
        "config_echo": config_echo,
    }


#: The fixtures' §9.1-selected c; every Test-A control runs at it.
_SELECTED_C = 0.5


def _uniformity_result(
    control_id: str,
    *,
    passed: bool = True,
    phase5_passed: bool = True,
    synthetic_stand_in: bool | None = False,
    phase5_stream: str = "p5_period_p",
    **config_overrides: Any,
) -> dict[str, Any]:
    """A §6.8.1/§6.8.2 verdict's result: both split-level arms from planted replicates.

    Since 2026-11-30 the null controls' verdict is null_control_verdict's (amendment 2026-11-26,
    fourth entry). ``passed=False`` plants an excess below 0.05 in Test A's sign-keeping stream,
    and ``phase5_passed=False`` one in ``phase5_stream``, so each arm fails honestly, its K–S
    passing and its rate conjunct not (``null_records``). The echo's values are typed here, not
    read from ``PREREGISTERED_DEFAULTS`` (linear lens LB2, 2026-09-26): α 0.05 is §6.8 items 1–2's,
    and τ_s = 3 is §6.1's Test A (chunk-3 K1). No egg count is registered for these controls (K6).
    """
    echo = dict(
        null_records.SHUFFLED_ECHO if control_id == SHUFFLED_EVENT_CONTROL_ID else null_records.ECHO
    )
    echo["c_phi"] = _SELECTED_C
    if control_id == SHUFFLED_EVENT_CONTROL_ID:
        echo["event_dates"] = {"start": "1998-08-01", "end": "1999-12-31"}
    if synthetic_stand_in is None:
        echo.pop("synthetic_stand_in")
    else:
        echo["synthetic_stand_in"] = synthetic_stand_in
    excess = {}
    if not passed:
        excess["keep_p"] = 12
    if not phase5_passed:
        excess[phase5_stream] = 12
    result: dict[str, Any] = null_records.envelope(control_id, echo=echo, excess=excess)["result"]
    result["config_echo"].update(config_overrides)
    return result


def _with_stream(control_id: str, n: int, *, echo_n: int) -> dict[str, Any]:
    """A §6.8.1/§6.8.2 result recording ``n`` replicates, echoing a request of ``echo_n``. The
    gate's floor reads the recorded replicates (review, chunk 3, seams S1)."""
    result = _uniformity_result(control_id)
    result["replicates"] = result["replicates"][:n]
    result["config_echo"]["n_replicates"] = echo_n
    return result


def _xor_ablation_result(*, passed: bool = True, **config_overrides: Any) -> dict[str, Any]:
    """A minimal XorAblationResult-shaped dict with the registered values, typed here.

    They were read from ``PREREGISTERED_DEFAULTS``, the table under test, so any edit to it passed
    (linear lens LB2). α 0.05, the 0.80 rejection threshold, and the geometry — N_cal = 30 eggs,
    20 + 20 windows, τ_s = 3 — are registered (§6.8 item 4, amendment 2026-09-26, fifth entry),
    and so are the magnitudes the edge rule selected, grid points k = 31 and k = 11 (amendment
    2026-10-01). They were the provisional grid tops, 0.05 and 0.5, until then.
    """
    config_echo: dict[str, Any] = {
        "c_phi": 1.5,
        "depth": 5,
        "T_seconds": 900,
        "n_simulations": _XOR_N,
        "B": 10_000,
        "n_event_paths": 20,
        "n_baseline_paths": 20,
        "n_eggs_per_window": 30,
        "marginal_bias_p_offset": 0.00023226701464896897,
        "ar_rho": 0.07432544468767006,
        "alpha": 0.05,
        "rejection_rate_threshold": 0.80,
        "seed": 20_260_506,
        "sub_window_tau": 3,
        **_POLYNOMIAL,
    }
    config_echo.update(config_overrides)
    return {
        "control_id": XOR_ABLATION_CONTROL_ID,
        "marginal_bias_level_1_rejection_rate": 0.95 if passed else 0.10,
        "temporal_correlation_higher_levels_rejection_rate": 0.95 if passed else 0.10,
        "marginal_bias_passed": passed,
        "temporal_correlation_passed": passed,
        "passed": passed,
        "n_simulations": _XOR_N,
        "alpha": 0.05,
        "marginal_bias_p_offset": 0.00023226701464896897,
        "ar_rho": 0.07432544468767006,
        "criterion": {},
        "config_echo": config_echo,
    }


#: §6.8.6's two-stage count, typed from Appendix A's row (amendment 2026-11-30, third entry).
_TWO_STAGE = {"first": 200, "pass_at": 197, "fail_at": 181, "second": 1900, "second_pass_at": 1805}


def _stage_holds(first: int, second: int | None) -> list[bool]:
    """One arm's holds in replicate order: ``first`` of the first 200, then, if ``second`` is given,
    run on to 1,900 holding in ``second`` of them in all."""
    holds = [True] * first + [False] * (200 - first)
    if second is None:
        return holds
    rest = second - first
    return holds + [True] * rest + [False] * (1700 - rest)


def _genuineness_validation_result(
    *,
    survived: int = 198,
    held: int = 199,
    survived_on: int | None = None,
    held_on: int | None = None,
    **config_overrides: Any,
) -> dict[str, Any]:
    """A §6.8.6 gate-validation, read at the event-set fixture's floor and c; passing by default.

    ``survived`` and ``held`` are each arm's first-stage counts; ``survived_on`` and ``held_on``,
    where given, run the arm on to 1,900 and are its count over all of them. A uniform replicate
    that did not survive triggered. The counts and readings are what the replicates give, read by
    hand from the two-stage rule, not by the module that reads them.
    """
    config = {
        "es_floor": 2.5866e-4,
        "c_phi": 0.5,
        "rho": 2.0 * aggregator.RHO_W,
        "carrier_delta_sigma": 0.1,
        "count": dict(_TWO_STAGE),
        # §9.2's geometry, M = 467 (§6.8.7 as the owner decided on 2026-12-08, item 20 (a); 465
        # from amendment 2026-11-30, third entry).
        "m_events": 467,
        "n_baseline_per_event": 10,
        "T_seconds": 900,
        "n_eggs": 30,
        "depth": 5,
        "sub_window_tau": 3,
        "n_years": 16,
        "seed": RNG_SEED,
        "streams": dict(VALIDATION_STREAMS),
        "attenuation_cut": 1.0 / 3.0,
        **_POLYNOMIAL,
        **config_overrides,
    }

    def reading(first: int, total: int | None) -> str:
        if total is not None:
            return "passed" if total >= 1805 else "failed"
        return "passed" if first >= 197 else "failed" if first <= 181 else "run_on"

    uniform = _stage_holds(survived, survived_on)
    carrier = _stage_holds(held, held_on)
    readings = (reading(survived, survived_on), reading(held, held_on))
    return {
        "uniform_replicates": len(uniform),
        "carrier_replicates": len(carrier),
        "uniform_survived": sum(uniform),
        "uniform_triggered": len(uniform) - sum(uniform),
        "uniform_not_applicable": 0,
        "carrier_held": sum(carrier),
        "uniform_reading": readings[0],
        "carrier_reading": readings[1],
        "passed": readings == ("passed", "passed"),
        "uniform_verdicts": ["survived" if h else "triggered" for h in uniform],
        "carrier_holds": carrier,
        "uniform_es_full": [1.0e-3] * len(uniform),
        "carrier_es_full": [3.0e-3] * len(carrier),
        "config_echo": config,
    }


def _write(path: Path, envelope: dict[str, Any]) -> None:
    path.write_text(json.dumps(envelope, indent=2) + "\n")


_TINY: dict[str, Any] = {
    "m_events": 4,
    "n_baseline_per_event": 2,
    "T_seconds": 60,
    "n_eggs": 4,
    "depth": 4,
    "B": 100,
    "chunk_size": 3,
}


@functools.cache
def _real_event_set() -> dict[str, Any]:
    """``asdict`` of a real tiny ``EventSetCalibrationResult``: the producer's actual shape.

    The fixtures below override only the fields the gate reads, so the reader is pinned to the
    real producer rather than to a shape written by hand (review finding K4/K6, 2026-09-25).
    """
    from gcpsig.controls.runners.event_set_calibration import run_event_set_calibration

    result = run_event_set_calibration(
        grid=[0.5, 0.9], c_grid=[1.0, 2.0], n_replicates_curve=3, n_replicates_selection=3,
        n_replicates_threshold=3, alpha=0.2, alpha_type_i=0.6, target_power=0.5, seed=3,
        n_workers=1, n_replicates_testc=0, **_TINY,
    )  # fmt: skip
    loaded: dict[str, Any] = json.loads(json.dumps(dataclasses.asdict(result)))
    return loaded


_TINY_NULL: dict[str, Any] = {
    "c_phi": 0.5,
    "depth": 4,
    "T_seconds": 30,
    "n_simulations": 3,
    "B": 20,
    "n_event_paths": 2,
    "n_baseline_paths": 2,
    "n_eggs_per_window": 3,
    "seed": 5,
}


@functools.cache
def _real_written(control_id: str) -> str:
    """A real tiny §6.8.1 / §6.8.2 / §6.8.4 result, through its real writer, as JSON text.

    The hand-typed fixtures below were the gate's only view of these three producers, so a
    renamed echo key or a float count passed every suite while the real gate refused the
    verdict (review, chunk 3, seams S2). Cached as text, so each caller parses its own copy.
    """
    import tempfile
    from datetime import date

    from gcpsig.controls.runners import uniformity, xor_ablation

    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "verdict.json"
        if control_id == XOR_ABLATION_CONTROL_ID:
            result: Any = xor_ablation.run_xor_ablation(**{**_TINY_NULL, "T_seconds": 60})
            xor_ablation.write_xor_ablation_verdict(result, path, git_commit="abc")
        else:
            if control_id == PSEUDORANDOM_CONTROL_ID:
                result = uniformity.run_pseudorandom_control(**_TINY_NULL)
            else:
                result = uniformity.run_shuffled_event_control(
                    event_dates=(date(1998, 8, 1), date(1999, 12, 31)), **_TINY_NULL
                )
            uniformity.write_uniformity_verdict(result, path, git_commit="abc")
        return path.read_text()


@functools.cache
def _real_outcome8_set() -> dict[str, Any]:
    """``asdict`` of a real tiny set-level ``Outcome8VerdictResult``."""
    from gcpsig.controls.runners.event_set_calibration import run_outcome8_verdict_discrimination

    result = run_outcome8_verdict_discrimination(
        c_phi=0.5, grid=[1e-4, 0.8], dual_c1_grid=[0.8], n_replicates=2, seed=17, n_workers=1,
        **_TINY,
    )  # fmt: skip
    loaded: dict[str, Any] = json.loads(json.dumps(dataclasses.asdict(result)))
    return loaded


@functools.cache
def _real_generator(generator: str) -> dict[str, Any]:
    """``asdict`` of a real tiny set-level ``GeneratorBatteryResult`` for (i), (iii) or (iv)."""
    from gcpsig.controls.runners.event_set_calibration import run_generator_battery

    grid = {"i": (0.05, 0.5), "iii": (1.05, 2.0), "iv": (0.1, 0.8)}[generator]
    result = run_generator_battery(
        generator=generator,  # type: ignore[arg-type]
        c_phi=0.5,
        grid=grid,
        n_replicates=2,
        seed=17,
        n_workers=1,
        **_TINY,
    )
    loaded: dict[str, Any] = json.loads(json.dumps(dataclasses.asdict(result)))
    return loaded


#: Every in-memory synthetic calibration's record states this form and digest (amendment
#: 2026-12-10, sixth entry).
_POLYNOMIAL: dict[str, Any] = {
    "feature_form": "polynomial",
    "feature_digest": POLYNOMIAL_FEATURE_DIGEST,
}

_EVENT_SET_ECHO: dict[str, Any] = {
    "n_eggs": 30,
    "T_seconds": 900,
    "depth": 5,
    "B": 10_000,
    "seed": RNG_SEED,
    "sub_window_tau": 3,
    # M = 467, the main-set windows Test A reads, typed from §6.8.7 as the owner decided on
    # 2026-12-08 (item 20 (a), amendment 2026-12-08, twenty-ninth entry); the calendar's 465 from
    # amendment 2026-11-30 (third entry) and the nominal 450 before, both of which the gate now
    # refuses (TestExactM).
    "m_events": 467,
    "n_baseline_per_event": 10,
    # The form the in-memory calibrations compute the §5.1 feature in, and the map's digest
    # (amendment 2026-12-10, sixth entry, typed from its text; the digest is the map's identity,
    # pinned by tests/paths/test_polynomial_feature.py).
    **_POLYNOMIAL,
}

#: ρ_w(30, 900 s), written from §6.8.7's formula rather than read from the aggregator:
#: Z₀ / ((N − 1)·√(T/2)) with Z₀ = 0.334.
_RHO_W = 0.334 / (29 * 450**0.5)

#: The registered grids (amendment 2026-09-25, ninth entry): the §6.8.7 bracket grid, and the
#: set-level §6.8(v) control's own, as ρ_w multiples.
_EVENT_SET_GRID = [float(g) for g in bracket_grid(n_eggs=30, T_w_seconds=900.0)]
_O8_GRID = [_RHO_W * f for f in (0.2, 0.5, 1.0, 3.0, 9.0, 27.0, 81.0)]
_O8_DUAL_GRID = [_RHO_W * f for f in (1.0, 27.0)]
_RHO_W_INDEX = next(i for i, g in enumerate(_EVENT_SET_GRID) if abs(g - _RHO_W) <= 1e-12 * _RHO_W)


def _first_crossing(
    rhos: list[float], powers: list[float], target: float, *, strict: bool = False
) -> float | None:
    """The first upward crossing of ``target``, linear in log10 ρ; the grid floor if the first point
    already meets it; ``None`` if no point does. ``strict`` reads "above" for "at or above": the
    §6.8(v) deflation bound, where §6.8(v)(b) calls a rate at the bar null (review, chunk 4, I3).

    Written here from §9.1/§9.2's definition of ρ* as the power curve's crossing, not imported:
    the gate re-derives every ρ* with the producer's ``interpolate_crossing``, and a fixture that
    used the same function could not disagree with it. The fixture's linked values — pass 1's ρ*
    (the selection point), the final ρ* (the threshold's and the Test-C floor's) and ρ*_P5 (the
    Phase-5 floor's) — come from its own points through this; they were the 2026-08-24 record's
    numbers, 15-97% off the fixture's curves (linear lens LB1, 2026-09-26).
    """

    def over(power: float) -> bool:
        return power > target if strict else power >= target

    if over(powers[0]):
        return rhos[0]
    for i in range(1, len(rhos)):
        if over(powers[i]):
            x_lo, x_hi = math.log10(rhos[i - 1]), math.log10(rhos[i])
            frac = (target - powers[i - 1]) / (powers[i] - powers[i - 1])
            return float(10.0 ** (x_lo + frac * (x_hi - x_lo)))
    return None


#: The resolution rule's floors (amendment 2026-09-25, eighth entry), as literals: selection
#: 100 × 0.95/0.05, curve 2 / 0.05², set-level §6.8(v) 100 × 0.9/0.1, §6.8.4 100 × 0.8/0.2,
#: §6.8.5 100 × 0.99/0.01.
_SELECTION_N, _CURVE_N, _O8_N, _XOR_N, _P4C_N = 1_900, 800, 900, 400, 9_900


def _registered_echo(n: int, **extra: Any) -> dict[str, Any]:
    """A stage echo at the registered geometry (the producer's ``_stage_echo`` keys)."""
    return {**{k: v for k, v in _EVENT_SET_ECHO.items() if k != "B"}, "n_replicates": n, **extra}


def _registered_curve(curve: dict[str, Any], *, c_phi: float, n: int) -> None:
    """Put one curve sub-result at the registered geometry, with ``n`` replicates everywhere.

    The real tiny run's sub-results carry its own B = 100, L = 4, T = 60 s, whole-window echoes;
    the gate audits them since review finding I3, so every fixture regularises them.
    """
    curve["B"] = 10_000
    curve["c_phi"] = c_phi
    curve["config_echo"].update(
        {k: v for k, v in _EVENT_SET_ECHO.items() if k != "B"},
        n_replicates=n,
        monotonic_tolerance=0.05,
        with_phase5=True,
    )
    for point in curve["points"]:
        point["n_replicates"] = n


def _registered_selection(selected_c: float | None) -> dict[str, Any]:
    """A §9.1 selection record at 1,900 replicates on the registered c grid.

    Written by hand, not by the selection rule: each c's decisions are its first ``k`` replicates
    rejecting, so ``k/n`` is the power. For a selected c, it alone is at 0.95 and every other c
    at 0.70, 475 discordant pairs apart — far outside the paired 2-SE band (about 0.020; 0.023 is the
    independent one §9.1 replaced) — with
    every Type-I at 0.04 under the 0.05 bound, so the selection is that c and its tie set is
    itself. For ``None``, every power is 0.03, not above the Type-I bound: an uninformative
    selection, which fails.
    """
    n = _SELECTION_N
    grid = [float(c) for c in DEFAULT_C_GRID]
    if selected_c is None:
        hits = dict.fromkeys(grid, 57)
    else:
        hits = {c: (1_805 if c == selected_c else 1_330) for c in grid}
    return {
        "power_by_c": {str(c): hits[c] / n for c in grid},
        "type_i_by_c": {str(c): 76 / n for c in grid},
        "power_rejections_by_c": {str(c): [i < hits[c] for i in range(n)] for c in grid},
        "power_se_by_c": {str(c): math.sqrt(hits[c] / n * (1 - hits[c] / n) / n) for c in grid},
        "tie_set": [] if selected_c is None else [selected_c],
    }


def _registered_points(
    template: dict[str, Any], test_a: tuple[float, float, float], phase5: tuple[float, float, float]
) -> list[dict[str, Any]]:
    """A curve's points on the registered 11-point grid, each power set by where it sits.

    ``test_a`` and ``phase5`` give the power below, at and above ρ_w. Each power carries the
    Wilson interval of its own count, as the producer records it; the template's were the tiny
    run's, which held no power below 0.44, and K's writer refuses a curve whose interval does not
    hold its power (``registered.yaml``, §9.2 (a) and (d)). The gate reads no interval.
    """
    from gcpsig.controls.runners.event_set_calibration import wilson_ci

    def region(rho: float, powers: tuple[float, float, float]) -> float:
        if abs(rho - _RHO_W) <= 1e-12 * _RHO_W:
            return powers[1]
        return powers[0] if rho < _RHO_W else powers[2]

    def interval(power: float) -> list[float]:
        return list(wilson_ci(round(power * _CURVE_N), _CURVE_N))

    return [
        {
            **template,
            "rho": rho,
            "n_replicates": _CURVE_N,
            "test_a_power": region(rho, test_a),
            "test_a_power_ci": interval(region(rho, test_a)),
            "phase5_joint_power": region(rho, phase5),
            "phase5_joint_power_ci": interval(region(rho, phase5)),
        }
        for rho in _EVENT_SET_GRID
    ]


def _event_set_result(
    *,
    selected_c: float | None = _SELECTED_C,
    gate: bool | None = True,
    threshold: bool = True,
    test_a_powers: tuple[float, float, float] = (0.3, 1.0, 1.0),
    phase5_powers: tuple[float, float, float] = (0.3, 0.9, 1.0),
    **echo_overrides: Any,
) -> dict[str, Any]:
    """A passing event-set verdict at the registered geometry, built on the real shape.

    Every sub-result is regularised, not only the top-level echo: the selection at 1,900
    replicates on the registered c grid with records that select ``selected_c``, both curves at
    800 replicates on the registered 11-point grid, and the threshold at the selected c with a
    median whose relative SE is 4.6% (the 2026-08-24 record's spread). The powers are given below,
    at and above ρ_w. ``gate`` sets the orchestrator's stored ``gate_power_at_rho_w_passed``,
    which the gate does not read (reuse lens R1).
    """
    d = copy.deepcopy(_real_event_set())
    d["config_echo"].update(
        _EVENT_SET_ECHO, c_grid=[float(c) for c in DEFAULT_C_GRID], grid=_EVENT_SET_GRID
    )
    d["config_echo"].update(echo_overrides)
    c_final = _SELECTED_C if selected_c is None else selected_c
    pass1 = d["pass1_curve"]
    curve = d["final_curve"]
    template = curve["points"][0]
    # The §6.8.3 gate is recomputed from these, the Phase-5 arm read from them, and every ρ* below
    # is where they cross the target.
    curve["points"] = _registered_points(template, test_a_powers, phase5_powers)
    pass1["points"] = _registered_points(pass1["points"][0], (0.3, 1.0, 1.0), (0.3, 0.9, 1.0))
    rho_sel = _first_crossing(_EVENT_SET_GRID, [pt["test_a_power"] for pt in pass1["points"]], 0.8)
    rho_star = _first_crossing(_EVENT_SET_GRID, [pt["test_a_power"] for pt in curve["points"]], 0.8)
    rho_p5 = _first_crossing(
        _EVENT_SET_GRID, [pt["phase5_joint_power"] for pt in curve["points"]], 0.8
    )
    _registered_curve(pass1, c_phi=1.0, n=_CURVE_N)
    pass1.update(alpha=0.05, target_power=0.8, rho_star=rho_sel)
    pass1["config_echo"]["grid"] = _EVENT_SET_GRID
    _registered_curve(curve, c_phi=c_final, n=_CURVE_N)
    curve.update(alpha=0.05, target_power=0.8, rho_star=rho_star, phase5_rho_star=rho_p5)
    curve["config_echo"]["grid"] = _EVENT_SET_GRID
    d["rho_star_final"] = rho_star
    d["phase5_floor"] = {
        **copy.deepcopy(curve),
        "c_phi": 1.0,
        "points": [
            {
                **template,
                "rho": rho_p5,
                "n_replicates": 400,
                "phase5_joint_power": 0.8,
                "median_phase5_joint_mmd": 1.0,
                "phase5_joint_mmd_iqr": [0.9, 1.1],
            }
        ],
    }
    d["phase5_floor"]["config_echo"] = {
        **d["phase5_floor"]["config_echo"],
        "n_replicates": 400,
        "grid": [rho_p5],
    }
    d["testc_floor"] = {
        "rho": rho_star,
        "c_phi": c_final,
        "n_replicates": 15,
        "aucs": [0.52 + 0.002 * i for i in range(15)],
        "median_auc": 0.534,
        "config_echo": _registered_echo(15, n_outer_folds=5, n_inner_folds=5),
    }
    d["selection"].update(
        _registered_selection(selected_c),
        selected_c=selected_c,
        selection_failed=selected_c is None,
        selection_failure_reason=None if selected_c is not None else "uninformative selection",
        B=10_000,
        c_grid=[float(c) for c in DEFAULT_C_GRID],
        n_replicates=_SELECTION_N,
        rho_selection=rho_sel,
        config_echo=_registered_echo(_SELECTION_N, alpha=0.05, alpha_type_i=0.05),
    )
    d["threshold"].update(
        B=10_000,
        c_phi=c_final,
        n_replicates=200,
        median_mmd=2.5866e-4,
        mmd_iqr=[1.755e-4, 3.566e-4],
        rho=rho_star,
        config_echo=_registered_echo(200, alpha=0.05),
        # §9.2(e) per replicate, the input §7.6's lock check reads (amendment 2026-10-06).
        level_mmds_per_replicate=[list(_IN_REGION_ROW)] * 200,
    )
    d["gate_power_at_rho_w_passed"] = gate
    # The producer writes the final curve's power at its ρ_w point; this was 1.0 or 0.4 by ``gate``
    # whatever the curve said (linear lens LB5).
    d["power_at_rho_w"] = test_a_powers[1]
    if not threshold:
        d["threshold"] = None
    return d


#: One replicate's per-level MMD² at c = 1 whose c = 0.5 shares are the recorded §9.2(e) profile:
#: weighting level n by 0.5^(2n) gives shares (0, 0.485, 0.082, 0.392, 0.041), inside the level-share
#: region (level 2 ≥ 0.25, level 5 ≤ 0.15). At c = 1 the same row reads level 2 = 0.05.
_IN_REGION_ROW: tuple[float, ...] = (0.0, 7.5e-6, 5.1e-6, 97.0e-6, 41.0e-6)


#: Set-level §6.8(v) curves on the registered 7-point grid, {0.2, 0.5, 1, 3, 9, 27, 81}·ρ_w, as
#: (Test-A powers, Phase-5 powers), each written for one window, and the flags that window has at
#: the registered α 0.05, target 0.80, deflation bar 0.10 and tolerance 0.05, derived by hand:
#: detection is Phase 5's first reach of 0.80, deflation Test A's first reach of 0.10, and a clean
#: window lies between them (§6.8(v); the second amendment of 2026-09-25).
_O8_PROFILES: dict[str, tuple[tuple[float, ...], tuple[float, ...], dict[str, Any]]] = {
    # Detection between 0.2 and 0.5 ρ_w, deflation between 9 and 27 ρ_w: a clean window.
    "clean": (
        (0.05, 0.05, 0.05, 0.05, 0.05, 0.3, 1.0),
        (0.3, 0.9, 1.0, 1.0, 1.0, 1.0, 1.0),
        {
            "harness_informative": True,
            "phase5_monotonic": True,
            "clean_window_exists": True,
            "detection_at_grid_floor": False,
            "detection_found": True,
        },
    ),
    # Phase 5 never above α: the harness never rejected, and the control measured nothing.
    "dead": (
        (0.05, 0.05, 0.05, 0.05, 0.05, 0.3, 1.0),
        (0.04, 0.04, 0.04, 0.04, 0.04, 0.04, 0.04),
        {
            "harness_informative": False,
            "phase5_monotonic": True,
            "clean_window_exists": False,
            "detection_at_grid_floor": False,
            "detection_found": False,
        },
    ),
    # As "clean", with a 0.4 fall at 3 ρ_w: (a) fails its monotone rule, the window stands.
    "not_monotone": (
        (0.05, 0.05, 0.05, 0.05, 0.05, 0.3, 1.0),
        (0.3, 0.9, 1.0, 0.6, 1.0, 1.0, 1.0),
        {
            "harness_informative": True,
            "phase5_monotonic": False,
            "clean_window_exists": True,
            "detection_at_grid_floor": False,
            "detection_found": True,
        },
    ),
    # Deflation between 0.2 and 0.5 ρ_w, below detection between 3 and 9 ρ_w: a measured absence.
    "no_window": (
        (0.05, 0.3, 1.0, 1.0, 1.0, 1.0, 1.0),
        (0.05, 0.1, 0.3, 0.5, 0.9, 1.0, 1.0),
        {
            "harness_informative": True,
            "phase5_monotonic": True,
            "clean_window_exists": False,
            "detection_at_grid_floor": False,
            "detection_found": True,
        },
    ),
    # Both poles already met at the grid's floor: the window is unresolved below the grid.
    "floor": (
        (0.5, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0),
        (0.9, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0),
        {
            "harness_informative": True,
            "phase5_monotonic": True,
            "clean_window_exists": False,
            "detection_at_grid_floor": True,
            "detection_found": True,
        },
    ),
    # Phase 5 rises to 0.70 and stops: (a)'s reach fails, and there is no detection band.
    "never_reaches": (
        (0.05, 0.05, 0.05, 0.05, 0.05, 0.3, 1.0),
        (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7),
        {
            "harness_informative": True,
            "phase5_monotonic": True,
            "clean_window_exists": False,
            "detection_at_grid_floor": False,
            "detection_found": False,
        },
    ),
    # Boundary pairs on the 900-replicate lattice, one count apart, so each registered bar the gate
    # re-derives with decides a case: no profile above sat near any of them, and moving α to 0.5,
    # the target to 0.90, the deflation bar to 0.30 or the tolerance to 0.35 passed the file
    # (linear lens LB3, 2026-09-26). A live harness has some point significant against
    # Binomial(900, 0.05) at 0.05 / 7: 63 of 900 is, 62 is not (K3, amendment 2026-09-28; it was
    # "exceeds α", 46 against 45). "Reaches the target" and a fall of exactly the tolerance are
    # inclusive (§6.8 item 3, §6.8(v)).
    "peak_not_significant": (
        (0.05, 0.05, 0.05, 0.05, 0.05, 0.3, 1.0),
        (62 / 900,) * 7,
        {
            "harness_informative": False,
            "phase5_monotonic": True,
            "clean_window_exists": False,
            "detection_at_grid_floor": False,
            "detection_found": False,
        },
    ),
    "peak_significant": (
        (0.05, 0.05, 0.05, 0.05, 0.05, 0.3, 1.0),
        (63 / 900,) * 7,
        {
            "harness_informative": True,
            "phase5_monotonic": True,
            "clean_window_exists": False,
            "detection_at_grid_floor": False,
            "detection_found": False,
        },
    ),
    "reaches_target": (
        (0.05, 0.05, 0.05, 0.05, 0.05, 0.3, 1.0),
        (0.3,) + (720 / 900,) * 6,
        {
            "harness_informative": True,
            "phase5_monotonic": True,
            "clean_window_exists": True,
            "detection_at_grid_floor": False,
            "detection_found": True,
        },
    ),
    "short_of_target": (
        (0.05, 0.05, 0.05, 0.05, 0.05, 0.3, 1.0),
        (0.3,) + (719 / 900,) * 6,
        {
            "harness_informative": True,
            "phase5_monotonic": True,
            "clean_window_exists": False,
            "detection_at_grid_floor": False,
            "detection_found": False,
        },
    ),
    "falls_by_tolerance": (
        (0.05, 0.05, 0.05, 0.05, 0.05, 0.3, 1.0),
        (0.3, 0.9, 1.0, 1.0 - 45 / 900, 1.0, 1.0, 1.0),
        {
            "harness_informative": True,
            "phase5_monotonic": True,
            "clean_window_exists": True,
            "detection_at_grid_floor": False,
            "detection_found": True,
        },
    ),
    "falls_past_tolerance": (
        (0.05, 0.05, 0.05, 0.05, 0.05, 0.3, 1.0),
        (0.3, 0.9, 1.0, 1.0 - 46 / 900, 1.0, 1.0, 1.0),
        {
            "harness_informative": True,
            "phase5_monotonic": False,
            "clean_window_exists": True,
            "detection_at_grid_floor": False,
            "detection_found": True,
        },
    ),
    # Test A under the 0.10 bar until 27 ρ_w: deflation above detection (3–9 ρ_w), a clean window.
    "deflation_below_bar": (
        (0.05, 89 / 900, 89 / 900, 89 / 900, 89 / 900, 0.3, 1.0),
        (0.05, 0.1, 0.3, 0.5, 0.9, 1.0, 1.0),
        {
            "harness_informative": True,
            "phase5_monotonic": True,
            "clean_window_exists": True,
            "detection_at_grid_floor": False,
            "detection_found": True,
        },
    ),
    # Test A exactly on the bar until 27 ρ_w: "at or below the 0.10 visibility bar" is null
    # (§6.8(v)(b)), so this is the clean window of the 89/900 case. The gate read 90/900 as visible
    # and the window as absent, while the per-window twin read it as null (review, chunk 4, I3).
    "deflation_at_bar": (
        (0.05, 90 / 900, 90 / 900, 90 / 900, 90 / 900, 0.3, 1.0),
        (0.05, 0.1, 0.3, 0.5, 0.9, 1.0, 1.0),
        {
            "harness_informative": True,
            "phase5_monotonic": True,
            "clean_window_exists": True,
            "detection_at_grid_floor": False,
            "detection_found": True,
        },
    ),
    # The bar at the grid's first rung, a dip, then above it: the first rung is null too.
    "bar_at_first_rung": (
        (90 / 900, 81 / 900, 0.12, 0.3, 700 / 900, 1.0, 1.0),
        (100 / 900, 800 / 900, 1.0, 1.0, 1.0, 1.0, 1.0),
        {
            "harness_informative": True,
            "phase5_monotonic": True,
            "clean_window_exists": True,
            "detection_at_grid_floor": False,
            "detection_found": True,
        },
    ),
    # Test A over the bar from 0.5 ρ_w: deflation below detection, a measured absence.
    "deflation_above_bar": (
        (0.05, 91 / 900, 91 / 900, 91 / 900, 91 / 900, 0.3, 1.0),
        (0.05, 0.1, 0.3, 0.5, 0.9, 1.0, 1.0),
        {
            "harness_informative": True,
            "phase5_monotonic": True,
            "clean_window_exists": False,
            "detection_at_grid_floor": False,
            "detection_found": True,
        },
    ),
}


def _outcome8_set_result(*, profile: str = "clean", **echo_overrides: Any) -> dict[str, Any]:
    """A set-level §6.8(v) verdict at the registered geometry, built on the real shape.

    Its curve is one of :data:`_O8_PROFILES` on the registered grid, and every stored derived field
    — the four flags, both bounds and their floor flags, and the routing at ρ_w — is the one that
    curve gives, as the producer would write it: the flags from the profile's hand-derived table,
    the bounds from :func:`_first_crossing`. The gate re-derives the flags from the curve and treats
    the stored ones as reports (linear lens L1, 2026-09-26); this fixture had stored
    ``clean_window_exists=True`` beside a two-point curve whose own window was absent, and until
    pass B its stored bounds were still the tiny run's (LB5).
    """
    d = copy.deepcopy(_real_outcome8_set())
    d["config_echo"].update(
        _EVENT_SET_ECHO,
        c_phi=_SELECTED_C,
        alpha=0.05,
        target_power=0.8,
        monotonic_tolerance=0.05,
        n_replicates=_O8_N,
    )
    d["config_echo"].update(grid=_O8_GRID, dual_c1_grid=_O8_DUAL_GRID)
    d["config_echo"].update(echo_overrides)
    test_a, phase5, flags = _O8_PROFILES[profile]
    for name, grid, a_powers, p5_powers in (
        ("curve", _O8_GRID, test_a, phase5),
        ("dual_c1", _O8_DUAL_GRID, (0.05, 1.0), (1.0, 1.0)),
    ):
        sub = d[name]
        template = sub["points"][0]
        sub["points"] = [
            {**template, "rho": rho, "test_a_power": a, "phase5_joint_power": p5}
            for rho, a, p5 in zip(grid, a_powers, p5_powers, strict=True)
        ]
        _registered_curve(sub, c_phi=_SELECTED_C if name == "curve" else 1.0, n=_O8_N)
        sub["config_echo"]["grid"] = grid
    detection = _first_crossing(_O8_GRID, list(phase5), 0.8)
    deflation = _first_crossing(_O8_GRID, list(test_a), 0.10, strict=True)
    at_rho_w = d["curve"]["points"][_O8_GRID.index(_RHO_W)]
    d.update(
        harness_informative=flags["harness_informative"],
        phase5_monotonic=flags["phase5_monotonic"],
        clean_window_exists=flags["clean_window_exists"],
        detection_at_grid_floor=flags["detection_at_grid_floor"],
        detection_rho=detection,
        deflation_rho=deflation,
        deflation_at_grid_floor=test_a[0] > 0.10,
        routing_at_rho_w=[
            at_rho_w["n_both_reject"],
            at_rho_w["n_test_a_only"],
            at_rho_w["n_phase5_only"],
            at_rho_w["n_neither"],
        ],
        deflation_visibility=0.10,
    )
    return d


#: §6.8 item 3's (iii) and (iv) grids, written from their registered rules (amendment 2026-09-27,
#: third entry) rather than read from the producer: s = 1 + (N − 1)ρ over the §6.8.7 bracket, and
#: ω = 0.8·2⁻ᵏ for k = 7 … 0.
#: (i)'s is built, not registered (design notes 2026-12-05, third entry), and is typed here from
#: the rule it was built on, δ = (N − 1)ρ/√(2N) over the same bracket.
_GEN_GRID: dict[str, list[float]] = {
    "i": [29 * rho / math.sqrt(60) for rho in bracket_grid(n_eggs=30, T_w_seconds=900.0)],
    "iii": [1.0 + 29 * rho for rho in bracket_grid(n_eggs=30, T_w_seconds=900.0)],
    "iv": [0.8 / 2**k for k in range(7, -1, -1)],
}
_GEN_N: dict[str, int] = {"i": 800, "iii": 900, "iv": 800}
_GEN_ID: dict[str, str] = {
    "i": GENERATOR_I_CONTROL_ID,
    "iii": GENERATOR_III_CONTROL_ID,
    "iv": GENERATOR_IV_CONTROL_ID,
}
_GEN_INJECTION: dict[str, str] = {
    "i": "mean_shift",
    "iii": "variance_inflation",
    "iv": "shared_volatility",
}


def _counts(n: int, *ks: int) -> tuple[float, ...]:
    return tuple(k / n for k in ks)


#: Curves on each generator's registered grid, as (Test-A powers, Phase-5 powers), each written for
#: one cell of the decided rule, with the flags that cell has — derived by hand at α 0.05, the 0.05
#: step allowance (exact on the counts) and (iii)'s 0.10 bar (inclusive).
_GEN_PROFILES: dict[str, dict[str, tuple[tuple[float, ...], tuple[float, ...], dict[str, Any]]]] = {
    "iii": {
        # Test A climbs to 1; Phase 5 flat at 0.04, under the bar: the separation holds.
        "pass": (
            _counts(900, 45, 45, 54, 54, 90, 180, 450, 810, 855, 900, 900),
            _counts(900, *([36] * 11)),
            {"informative": True, "a_mono": True, "p5_mono": True, "separation": True},
        ),
        # As "pass", with Phase 5 at 91/900 at the top: one replicate over the bar.
        "over_bar": (
            _counts(900, 45, 45, 54, 54, 90, 180, 450, 810, 855, 900, 900),
            _counts(900, *([36] * 10), 91),
            {"informative": True, "a_mono": True, "p5_mono": True, "separation": False},
        ),
        # As "pass", with Phase 5 at exactly 90/900 at the top: on the bar, which passes.
        "on_bar": (
            _counts(900, 45, 45, 54, 54, 90, 180, 450, 810, 855, 900, 900),
            _counts(900, *([36] * 10), 90),
            {"informative": True, "a_mono": True, "p5_mono": True, "separation": True},
        ),
        # Test A steps down 46/900 at the sixth point: past the allowance.
        "a_not_monotone": (
            _counts(900, 45, 45, 54, 54, 90, 44, 450, 810, 855, 900, 900),
            _counts(900, *([36] * 11)),
            {"informative": True, "a_mono": False, "p5_mono": True, "separation": True},
        ),
        # Phase 5 steps down 46/900 and stays under the bar.
        "p5_not_monotone": (
            _counts(900, 45, 45, 54, 54, 90, 180, 450, 810, 855, 900, 900),
            _counts(900, 36, 36, 36, 36, 81, 35, 36, 36, 36, 36, 36),
            {"informative": True, "a_mono": True, "p5_mono": False, "separation": True},
        ),
        # Test A reaches the 0.80 target at exactly 720 of 900 (inclusive), and one short (K3).
        "reaches_target": (
            _counts(900, 45, 45, 54, 54, 90, 180, 450, 600, 700, 720, 720),
            _counts(900, *([36] * 11)),
            {"informative": True, "a_mono": True, "p5_mono": True, "separation": True},
        ),
        "short_of_target": (
            _counts(900, 45, 45, 54, 54, 90, 180, 450, 600, 700, 719, 719),
            _counts(900, *([36] * 11)),
            {"informative": False, "a_mono": True, "p5_mono": True, "separation": True},
        ),
        # Both of (iii)'s rows at once: Test A steps down past the allowance and Phase 5 crosses
        # the bar.
        "all_fail": (
            _counts(900, 45, 45, 54, 54, 90, 44, 450, 810, 855, 900, 900),
            _counts(900, *([36] * 10), 91),
            {"informative": True, "a_mono": False, "p5_mono": True, "separation": False},
        ),
        # Test A never above α: it never saw (iii), so Phase 5's null there shows nothing.
        "dead": (
            _counts(900, *([45] * 11)),
            _counts(900, *([36] * 11)),
            {"informative": False, "a_mono": True, "p5_mono": True, "separation": True},
        ),
    },
    "iv": {
        # Test A sees (iv) and Phase 5 stays at its null rate, as §6.7 reads M_b on (iv).
        "pass": (
            _counts(800, 40, 40, 40, 48, 80, 200, 600, 800),
            _counts(800, *([40] * 8)),
            {"informative": True, "a_mono": True, "p5_mono": True, "separation": None},
        ),
        "a_not_monotone": (
            _counts(800, 40, 40, 40, 48, 80, 39, 600, 800),
            _counts(800, *([40] * 8)),
            {"informative": True, "a_mono": False, "p5_mono": True, "separation": None},
        ),
        # Phase 5's joint detects (iv), as measured on 2026-09-28 (K1): a reported finding.
        "p5_detects": (
            _counts(800, 40, 40, 40, 48, 80, 200, 600, 800),
            _counts(800, 40, 40, 48, 80, 200, 600, 800, 800),
            {"informative": True, "a_mono": True, "p5_mono": True, "separation": None},
        ),
        "dead": (
            _counts(800, *([40] * 8)),
            _counts(800, *([40] * 8)),
            {"informative": False, "a_mono": True, "p5_mono": True, "separation": None},
        ),
    },
    # (i) on its 11 points at 800: read as (iv) is, without D⁽²⁾ (built 2026-12-05). The
    # significance cells are Bonferroni over the 22 points of both curves, 0.05/22, for liveness,
    # and over Phase 5's 11, 0.05/11, for Phase 5 detecting (i).
    "i": {
        # Test A sees (i) and Phase 5 stays at its null rate, as a correlation matrix should.
        "pass": (
            _counts(800, 40, 40, 40, 40, 48, 80, 200, 520, 600, 800, 800),
            _counts(800, *([40] * 11)),
            {"informative": True, "a_mono": True, "p5_mono": True, "separation": None},
        ),
        # Test A steps down 41/800 at the eighth point, one past the 40/800 allowance.
        "a_not_monotone": (
            _counts(800, 40, 40, 40, 40, 48, 80, 200, 159, 600, 800, 800),
            _counts(800, *([40] * 11)),
            {"informative": True, "a_mono": False, "p5_mono": True, "separation": None},
        ),
        # As "a_not_monotone" with the step at exactly the allowance, 40/800: it passes.
        "a_on_allowance": (
            _counts(800, 40, 40, 40, 40, 48, 80, 200, 160, 600, 800, 800),
            _counts(800, *([40] * 11)),
            {"informative": True, "a_mono": True, "p5_mono": True, "separation": None},
        ),
        # Phase 5 steps down 41/800 from 55, which is not significant at 0.05/11 = 0.0045
        # (P(X ≥ 55) for Binomial(800, 0.05) is 0.012), so the only finding is the step.
        "p5_not_monotone": (
            _counts(800, 40, 40, 40, 40, 48, 80, 200, 520, 600, 800, 800),
            _counts(800, 40, 40, 40, 40, 55, 14, 40, 40, 40, 40, 40),
            {"informative": True, "a_mono": True, "p5_mono": False, "separation": None},
        ),
        # Phase 5 detects (i): a reported finding, and not what M_b is expected to do.
        "p5_detects": (
            _counts(800, 40, 40, 40, 40, 48, 80, 200, 520, 600, 800, 800),
            _counts(800, 40, 40, 40, 40, 40, 40, 48, 80, 200, 600, 800),
            {"informative": True, "a_mono": True, "p5_mono": True, "separation": None},
        ),
        # Neither curve above α anywhere: flat, so monotone, and the harness measured nothing.
        "dead": (
            _counts(800, *([40] * 11)),
            _counts(800, *([40] * 11)),
            {"informative": False, "a_mono": True, "p5_mono": True, "separation": None},
        ),
    },
}


def _generator_result(
    generator: str,
    *,
    profile: str = "pass",
    positive_power: float | None = 0.9,
    **echo_overrides: Any,
) -> dict[str, Any]:
    """A set-level (i), (iii) or (iv) verdict at the registered geometry, on the real shape.

    Its curve is one of :data:`_GEN_PROFILES` on the registered grid, and the stored flags are the
    ones that curve gives, from the profile's hand-derived table; the gate re-derives them. For
    (iii), ``positive_power`` is the Phase-5 power of its generator-(ii) positive control at ρ_w
    (amendment 2026-09-28, fourth entry); ``None`` drops the control from the record.
    """
    d = copy.deepcopy(_real_generator(generator))
    grid, n = _GEN_GRID[generator], _GEN_N[generator]
    test_a, phase5, flags = _GEN_PROFILES[generator][profile]
    d["config_echo"].update(
        _EVENT_SET_ECHO,
        c_phi=_SELECTED_C,
        alpha=0.05,
        target_power=0.8,
        monotonic_tolerance=0.05,
        n_replicates=n,
        grid=grid,
        phase5_positive_rho=_RHO_W if generator == "iii" else None,
    )
    if generator == "iii":
        positive = d["phase5_positive_control"]
        if positive_power is None:
            d["phase5_positive_control"] = None
        else:
            positive["points"] = [
                {**positive["points"][0], "rho": _RHO_W, "phase5_joint_power": positive_power}
            ]
            _registered_curve(positive, c_phi=_SELECTED_C, n=n)
            positive["config_echo"]["grid"] = [_RHO_W]
        d["phase5_live"] = positive_power is not None and positive_power >= 0.8
    d["config_echo"].update(echo_overrides)
    curve = d["curve"]
    template = curve["points"][0]
    curve["points"] = [
        {**template, "rho": rho, "test_a_power": a, "phase5_joint_power": p5}
        for rho, a, p5 in zip(grid, test_a, phase5, strict=True)
    ]
    _registered_curve(curve, c_phi=_SELECTED_C, n=n)
    curve["config_echo"]["grid"] = grid
    d.update(
        harness_informative=flags["informative"],
        test_a_monotonic=flags["a_mono"],
        phase5_monotonic=flags["p5_mono"],
        phase5_max_power=max(phase5),
        separation_passed=flags["separation"],
    )
    return d


#: §6.8.5 (a)'s streams by arm, typed from amendment 2026-10-21.
_P4C_STREAMS: dict[str, int] = {
    "null_substrate": 101,
    "era_1": 110,
    "seasonal_december_1": 111,
    "seasonal_march_1": 112,
    "newyear_1": 113,
    "weekly_1": 114,
    "diurnal_1": 115,
    "all_1": 116,
}

_P4C_PART_STREAMS: dict[str, Any] = {
    "knn_streams": {
        "era_1": 40,
        "seasonal_december_1": 41,
        "seasonal_march_1": 42,
        "newyear_1": 43,
        "weekly_1": 44,
        "diurnal_1": 45,
        "all_1": 46,
    },
    "response_streams": {"variance": 60, "mean": 61, "lag": 62},
    "positive_streams": {
        "aligned_run": 30,
        "aligned_central": 31,
        "independent_run": 32,
        "tod_matched": 33,
    },
    "recall_plant_stream": 34,
    "scan_archive_stream": 70,
}


def _phase4_enrichment_result(
    *,
    type_i_passed: bool = True,
    discrimination_passed: bool = True,
    synthetic_stand_in: bool = False,
) -> dict[str, Any]:
    """A Phase4EnrichmentControlResult-shaped dict, with the producer's (a) and (b) arms.

    It had only an overall ``passed``, so it could not tell (a), which demotes, from (b), which is
    a reported finding (review finding K5, 2026-09-25). The field names are the dataclasses'.

    Since 2026-10-02 (fourth entry) the gate re-derives (a) from the recorded counts and needs each
    part's computing commit, so the fixture carries the eight arms, the seven kNN checks and the
    fidelity check, at counts typed from the registered rule: an arm passes below 133 of 9,900
    (one-sided exact binomial at 0.005 / 8), a kNN check below 22 of 1,000, the pooled Q below
    38.94. A failed (a) is the null arm at 200 rejections.
    """
    models = [
        "era_1",
        "seasonal_december_1",
        "seasonal_march_1",
        "newyear_1",
        "weekly_1",
        "diurnal_1",
        "all_1",
    ]
    arms = [
        {
            "label": label,
            "n_reps": _P4C_N,
            "n_rejected": 200 if (label == "null_substrate" and not type_i_passed) else 99,
            "fail_at": 133,
            "passed": not (label == "null_substrate" and not type_i_passed),
            "stream": _P4C_STREAMS[label],
        }
        for label in ("null_substrate", *models)
    ]
    knn = [
        {"label": m, "n_reps": 1_000, "n_rejected": 10, "fail_at": 22, "passed": True}
        for m in models
    ]
    commit = {"commit": "64b64ad", "source": "log"}
    return {
        "type_i": {
            "arms": arms,
            "knn_crosscheck": knn,
            "fidelity": {"q": [7.0, 6.0, 8.0], "pooled_q": 21.0, "band": 38.94, "passed": True},
            "passed": type_i_passed,
        },
        "positive": {"discrimination_passed": discrimination_passed, "recall": {"equal": True}},
        "diurnality": {},
        "part_commits": dict.fromkeys(
            ("type_i", "response", "knn", "positive", "fidelity", "recall", "diurnality"), commit
        ),
        "passed": type_i_passed and discrimination_passed,
        "failure_reason": None,
        "synthetic_stand_in": synthetic_stand_in,
        "criterion": {"name": "§6.8.5 Phase-4 enrichment control"},
        # The producer echoes these; the gate audits seed and α (review finding I2), the count, and
        # the grid against the main set (amendment 2026-10-02), typed here from §4.3.
        "config_echo": {
            "synthetic_stand_in": synthetic_stand_in,
            "seed": RNG_SEED,
            "alpha": 0.01,
            "n_reps": _P4C_N,
            "grid_start": "2000-01-01T00:00:00+00:00",
            "grid_days": 5_844,
            # The registered calendar, typed from amendment 2026-11-15.
            "calendar_sha256": "7710f01b8b9d95c5a416c96f7ac73944084be1a19ebae3b921565f1016701feb",
            # Registered values the gate audits since the fourth entry (Appendix A).
            "type_i_family_size": 0.005,
            "type_i_arms": 8,
            # The arms' streams, typed from amendment 2026-10-21.
            "type_i_streams": dict(_P4C_STREAMS),
            # The other parts' streams, typed from the registry (s1-control-fresh-streams, the
            # ``controls/`` round, chunk 2, lens 1, K2): kNN 40 + the model's index, response 60-62,
            # placements 30-33, the recall plant 34, the scan archives 70.
            **_P4C_PART_STREAMS,
            "knn_crosscheck_fail_at": 22,
            "fidelity_band": 38.94,
            "positive_n_reps": 800,
        },
    }


def _phase4_scan_result(
    zone: str = "enriched", *, stand_in: bool = True, **echo_overrides: Any
) -> dict[str, Any]:
    """A minimal Phase-4 run result in ``zone``: the §6.6 aggregate's verdict.

    A dry run's by default, the only Phase-4 verdict lock-in admits (amendment 2026-10-02); it was
    a real run's until then. The echo's values are typed from the pre-registration (§6.6 as amended
    2026-09-25, Appendix A), not read from ``PREREGISTERED_DEFAULTS``, so the config audit is
    checked against the protocol.
    """
    significant = zone == "enriched"
    arm = {
        "statistic": 3.2 if significant else 0.4,
        "p_value": 0.002 if significant else 0.35,
        "significant": significant,
        "n_events": 409,
        "n_events_empty": 0,
        "n_shifts": 5_477,
        "n_shifts_without_events": 0,
    }
    echo: dict[str, Any] = {
        "synthetic_stand_in": stand_in,
        "seed": RNG_SEED,
        "zero_tolerance": 1e-15,
        "subspace_threshold": 1e-3,
        "svd_rcond_factor": float(np.finfo(np.float64).eps),
        "k_neighbors": 50,
        "window_seconds": 900,
        "stride_seconds": 300,
        "holdout_fraction": 0.10,
        "aggregate_p_threshold": 0.01,
        "seasonal_harmonics": [1, 2],
        "tropical_year_days": 365.2425,
        "window_lag_correlations": [2 / 3, 1 / 3],
        "new_year_exclusion_dates": [[12, 29], [12, 30], [12, 31], [1, 1], [1, 2], [1, 3], [1, 4]],
        "peace_day_exclusion_dates": [[9, 20], [9, 21], [9, 22]],
        "structure_max_lag_days": 7,
        "structure_q_band": 18.42,
    }
    echo.update(echo_overrides)
    return {
        "verdict_zone": zone,
        "aggregate": {"headline": arm, "all_events": arm, "headline_minus_peace_day": arm},
        "synthetic_stand_in": stand_in,
        "config_echo": echo,
        "passed": significant,
        "severity": None,
    }


def _retired_phase4_scan_result() -> dict[str, Any]:
    """A Phase-4 result in the retired top-k schema, as the runner wrote it before 2026-09-25."""
    return {
        "enrichment_verdict": {"verdict_zone": "enriched", "p_value": 0.001, "top_k": 500},
        "synthetic_stand_in": False,
        "block_length_calibration": {"control_id": "§9.3", "passed": True},
        "config_echo": {
            "synthetic_stand_in": False,
            "top_k": 500,
            "n_bootstrap_resamples": 10_000,
            "k_neighbors": 50,
        },
        "passed": True,
        "severity": None,
    }


# ---------------------------------------------------------------------------
# Fixture: full all-pass verdict directory
# ---------------------------------------------------------------------------


def build_verdict_dir(tmp_path: Path) -> Path:
    """Directory with one passing verdict per control (the :func:`verdict_dir` fixture's).

    A plain function too, so that a module whose file-reading run is pinned to iisignature can build
    it with the pin suspended (``tests/conftest.py``, ``PolynomialPin.suspended``): its in-memory
    calibrations' verdicts compute in the polynomial form, as at the lock.

    It holds no §9.5 verdict: §9.5 is retired and E is ten by rule (amendment 2026-12-08, seventh
    entry). From 2026-12-07 it held one, read against an egg-host file this fixture pinned in the
    auxiliary manifest.
    """
    d = tmp_path / "verdicts"
    d.mkdir()
    event_set = _event_set_result()
    _write(d / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, event_set))
    _write(d / "outcome8_set.json", _envelope(OUTCOME8_SET_CONTROL_ID, _outcome8_set_result()))
    # §6.8 item 3's (i) at set level joined on 2026-12-05 (reported, demoting nothing).
    for generator in ("i", "iii", "iv"):
        _write(
            d / f"generator_{generator}.json",
            _envelope(_GEN_ID[generator], _generator_result(generator)),
        )
    # §6.8.1 and §6.8.2: both split-level arms from planted replicates (2026-11-30).
    _write(d / "pseudorandom.json", null_records.envelope(PSEUDORANDOM_CONTROL_ID))
    _write(
        d / "shuffled_event.json",
        null_records.envelope(SHUFFLED_EVENT_CONTROL_ID, echo=null_records.SHUFFLED_ECHO),
    )
    _write(
        d / "xor_ablation.json",
        _envelope(XOR_ABLATION_CONTROL_ID, _xor_ablation_result()),
    )
    _write(
        d / "genuineness_validation.json",
        _envelope(GENUINENESS_VALIDATION_CONTROL_ID, _genuineness_validation_result()),
    )
    # A missing §6.8.5 verdict demotes {1, 4, 5, 13} since the sixth 2026-09-25 amendment
    # (review C1), so a clean run carries a passing one.
    _write(
        d / "phase4_enrichment_control.json",
        _envelope(PHASE4_ENRICHMENT_CONTROL_ID, _phase4_enrichment_result()),
    )
    # §7.6's directional cells for §10's Test B trigger: a missing verdict blocks (2026-11-29).
    _write(d / "directional_cells_trigger.json", passing_cells_envelope())
    # §9.2's period floors found at lock: a missing verdict blocks (2026-11-30).
    _write(d / "period_floors.json", passing_floors_envelope())
    # §6.9.9's validation: a missing verdict demotes §6.9.9 (2026-12-06), and the battery's
    # surviving tests, §6.9.9 among them, must agree with it.
    _write(d / "mask_family_validation.json", mask_family_records.envelope())
    # §9.4's battery at lock: K's writer reads registered.yaml's battery keys from it (2026-12-05).
    # Composed through its driver from real rows, with the deposit the gate re-derives it from, on
    # the validation above, which its lock read by the file's sha256 (2026-12-06).
    battery_records.write(d)
    # §6.8.6's period arm, read at those floors: a missing verdict demotes {1, 4, 6, 7, 12}
    # (amendment 2026-11-30, third entry).
    _write(d / "genuineness_validation_period.json", period_arm_records.envelope())
    # §6.8.7's period reading, at the event-set verdict's c, N, ρ* and M and the period floors'
    # events: reported, gating nothing; a missing one warns (amendment 2026-11-30, third entry).
    _write(
        d / "period_reading.json",
        reading_records.envelope(rho_star=float(event_set["rho_star_final"])),
    )
    return d


@pytest.fixture
def verdict_dir(tmp_path: Path) -> Path:
    """:func:`build_verdict_dir` under ``tmp_path``."""
    return build_verdict_dir(tmp_path)


@pytest.fixture
def config_path(tmp_path: Path) -> Path:
    """A registered.yaml stand-in created *before* the verdict files."""
    p = tmp_path / "registered.yaml"
    p.write_text("# locked configuration\n")
    # Push mtime backwards so all verdict files are strictly newer.
    past = time.time() - 3600.0
    os.utime(p, (past, past))
    return p


#: Stand-ins for the producers of registered.yaml that are not built (§9.4's battery): the
#: pre-registration's provisional values. With them the all-pass directory composes a whole file, so
#: the gate's after-K reading can be driven end to end. §7.6's cells' Test B readings were stood in
#: too until 2026-11-29, and §9.2's period floors until 2026-11-30; both are read from the fixture's
#: own verdicts now.
#: The producers K's writer has not built, each with its stand-in value. Empty from 2026-12-05,
#: when §9.4's battery keys were read from its lock-in verdict, which the all-pass directory holds
#: at the values these stand-ins gave (``battery_records``), to 2026-12-06, when §9.5's E joined the
#: schema with its producer unbuilt (``s1-era-epoch-count-calibration``). From 2026-12-07 E's
#: producer tied §9.5's verdict to R by git, which the stand-in R of these tests cannot be, so E
#: was stood in at the verdict's selected E. Empty again since §9.5's retirement (amendment
#: 2026-12-08, seventh entry): E is the constant ``ERA_EPOCH_COUNT``, read from no verdict.
STAND_INS: dict[str, Any] = {}


def stand_in_unbuilt_producers(monkeypatch: pytest.MonkeyPatch) -> None:
    """Replace each unbuilt producer by its stand-in.

    The writer and the gate both read ``registered_writer.PRODUCERS`` at call time, so the two see
    the same stand-ins. §7.6's cells are not stood in: Test B's control is read from the curve and
    the directory's cells verdict, as the writer reads it.
    """

    def giving(value: Any) -> Any:
        return lambda verdicts: copy.deepcopy(value)

    for key, value in STAND_INS.items():
        monkeypatch.setitem(registered_writer.PRODUCERS, key, giving(value))


def _k_files(
    verdict_dir: Path, directory: Path, *, registration: str = "a" * 40, record: str | None = None
) -> tuple[Path, Path]:
    """K's two files for ``verdict_dir``: registered.yaml tied to ``registration``, the lock record
    to ``record`` (the same R unless given), in a ``k/`` of their own beside ``config_path``'s
    stand-in. The unbuilt producers must be stood in."""
    directory = directory / "k"
    directory.mkdir()
    registered = directory / "registered.yaml"
    write_registered(compose_registered(verdict_dir, registration=registration), registered)
    lock = directory / "calibration_lock_record.yaml"
    write_lock_record(build_lock_record(verdict_dir, registration=record or registration), lock)
    return registered, lock


# ---------------------------------------------------------------------------
# All-pass baseline
# ---------------------------------------------------------------------------


class TestAllPass:
    #: On the all-pass fixture every outcome is reachable. 7, 9 and 10 were held not yet
    #: implementable until 2026-12-06, when §9.4's battery verdict and §6.9.9's validation reached
    #: the gate and the three left ``_NOT_YET_IMPLEMENTABLE_OUTCOMES`` (the owner's decision of
    #: 2026-12-06, fork B, needs the gate's standing for them). 6 was demoted here until the K4
    #: build, because generator (iii)'s set-level measurement did not exist; the fixture now
    #: carries passing (iii) and (iv) verdicts (amendment 2026-09-27, third entry).
    UNREACHABLE: tuple[int, ...] = ()
    REACHABLE: tuple[int, ...] = tuple(range(1, 14))

    def test_lock_in_permitted(self, verdict_dir: Path, config_path: Path) -> None:
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted
        assert _refusals(verdict) == []
        assert _blockings(verdict) == []
        # Four warnings on a clean run: (iv)'s D⁽²⁾ reading, reported on every (iv) verdict (S4),
        # §6.8(v)(a)'s per-summary breakdown, reported on every set-level §6.8(v) verdict
        # (amendment 2026-10-07), and the import tie not read before registration (amendment
        # 2026-11-13, third entry). Otherwise the set-level §6.8(v), §6.8.5, (i) and (iii) controls
        # are present and passed, so they add nothing. The fourth is §6.8.7's period reading, which
        # gates nothing and is reported whenever it reads (amendment 2026-11-30, third entry).
        # Until 2026-12-06 an eighth said §6.9.9 was unbuilt; its validation passes here, so no
        # warning names it (TestMaskFamilyValidationRow). The same day three more, one each for
        # 7, 9 and 10 held not yet implementable, went: the gate reads them through §10's map.
        warnings = _warnings(verdict)
        assert len(warnings) == 4, warnings
        (period_reading,) = [w for w in warnings if PERIOD_READING_CONTROL_ID in w]
        assert "reported, gating nothing" in period_reading, period_reading
        assert not any(" demoted — " in w for w in warnings), warnings
        assert not any("§6.9.9" in w for w in warnings)
        (breakdown,) = [w for w in warnings if "per-summary breakdown" in w]
        assert "offdiagonal_mean" in breakdown, breakdown
        assert not any(
            "§6.8.5" in w or "§6.8(v)" in w or "generator (iii)" in w or "generator (i) " in w
            for w in warnings
            if w != breakdown
        )
        (iv,) = [w for w in warnings if "generator (iv)" in w]
        assert iv.endswith("Bonferroni over its points)") and "not monotone" not in iv, iv
        assert verdict.config_audit_passed
        assert verdict.git_commit_audit_passed
        # Every primary battery test survives: §6.9.9's validation passes (2026-12-06).
        assert verdict.demoted_tests == {} and verdict.demoted_test_reasons == {}
        # Before registration the import tie is not read, and the gate says so.
        assert verdict.import_tie_passed is None
        assert any("import tie not read" in w for w in warnings)

    def test_returns_lockinverdict_instance(self, verdict_dir: Path, config_path: Path) -> None:
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert isinstance(verdict, LockInVerdict)
        # The period floors' joined on 2026-11-30, and §6.8.6's period arm and §6.8.7's period
        # reading the same day; §9.4's battery on 2026-12-05, and §6.8 item 3's (i) the same day;
        # §6.9.9's validation on 2026-12-06. §9.5's calibration of E joined on 2026-12-07 and
        # left with §9.5's retirement (amendment 2026-12-08, seventh entry).
        assert len(verdict.verdict_files_read) == 16

    def test_verdicts_keyed_by_control_id(self, verdict_dir: Path, config_path: Path) -> None:
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert set(verdict.verdicts) == {
            EVENT_SET_CONTROL_ID,
            OUTCOME8_SET_CONTROL_ID,
            PSEUDORANDOM_CONTROL_ID,
            SHUFFLED_EVENT_CONTROL_ID,
            XOR_ABLATION_CONTROL_ID,
            PHASE4_ENRICHMENT_CONTROL_ID,
            GENERATOR_I_CONTROL_ID,
            GENERATOR_III_CONTROL_ID,
            GENERATOR_IV_CONTROL_ID,
            GENUINENESS_VALIDATION_CONTROL_ID,
            GENUINENESS_PERIOD_CONTROL_ID,
            DIRECTIONAL_CELLS_CONTROL_ID,
            PERIOD_FLOORS_CONTROL_ID,
            PERIOD_READING_CONTROL_ID,
            BATTERY_LOCKIN_CONTROL_ID,
            MASK_FAMILY_VALIDATION_CONTROL_ID,
        }

    def test_7_9_and_10_are_read_through_the_gates_logic(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """Changed 2026-12-06 (it was ``test_unimplementable_outcomes_marked_unreachable``, which
        pinned 7, 9 and 10 unreachable, their reasons saying no battery verdict reached the gate).
        §9.4's battery verdict and §6.9.9's validation reach it since the K-step wiring, so the
        three are read through §10's map: on the all-pass directory nothing demotes them, and they
        are reachable with no reason. Oracle: §10's table, whose rows name 7 only on a failed
        §6.8.6 gate-validation and name neither 9 nor 10; and the aggregator's own comment, "these
        outcomes become evaluable through the normal gate logic" when their inputs land."""
        verdict = aggregate_verdicts(verdict_dir, config_path)
        for outcome in (7, 9, 10):
            assert verdict.reachable_outcomes.get(outcome) is True, outcome
            assert outcome not in verdict.unreachable_outcomes
            assert outcome not in verdict.demoted_by

    def test_a_failed_genuineness_validation_names_7_among_its_demotions(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """§10's row "§6.8.6 gate-validation ... demotes 1, 4, 6, 7, 12" reaches 7 too.

        Until 2026-11-28 the reachability loop skipped the not-yet-evaluable outcomes before
        reading any gate, so a failed validation never named 7 as demoted. Oracle: §10's table.
        """
        clean = aggregate_verdicts(verdict_dir, config_path)
        assert 7 not in clean.demoted_by
        _write(
            verdict_dir / "genuineness_validation.json",
            _envelope(GENUINENESS_VALIDATION_CONTROL_ID, _genuineness_validation_result(held=0)),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        demoted = {
            o for o, keys in verdict.demoted_by.items() if GENUINENESS_VALIDATION_CONTROL_ID in keys
        }
        assert demoted == {1, 4, 6, 7, 12}
        # Since 2026-12-06 7 carries no not-yet-implementable reason ahead of the row's: on the
        # clean directory it is reachable, and here its one reason is the row's, as 12's is.
        assert 7 in clean.reachable_outcomes
        assert verdict.unreachable_outcomes[7] == verdict.unreachable_outcomes[12]
        assert len(verdict.unreachable_outcomes[7]) == 1
        assert 7 not in verdict.reachable_outcomes
        for outcome in (9, 10):  # no row of §10's table names them
            assert outcome not in verdict.demoted_by
            assert verdict.reachable_outcomes.get(outcome) is True

    def test_every_outcome_is_accounted_for(self, verdict_dir: Path, config_path: Path) -> None:
        """All thirteen §7.4 outcomes are reachable or unreachable, none neither (review K8).

        The aggregator enumerated 1-12, so Outcome 13 was reported in neither set.
        """
        verdict = aggregate_verdicts(verdict_dir, config_path)
        for outcome in self.REACHABLE:
            assert verdict.reachable_outcomes.get(outcome) is True, outcome
            assert outcome not in verdict.unreachable_outcomes
        assert set(verdict.unreachable_outcomes) == set(self.UNREACHABLE)
        assert set(verdict.reachable_outcomes) | set(verdict.unreachable_outcomes) == set(
            range(1, 14)
        )

    def test_not_yet_implementable_and_owed_constants(self) -> None:
        from gcpsig.controls.runners.aggregator import (
            _NOT_YET_IMPLEMENTABLE_OUTCOMES,
            _OUTCOMES_MISSING_PHASE5_POWER_CONTROL,
            _OUTCOMES_OWED_PHASE5_CONTROL,
        )

        # Empty since 2026-12-06: 7, 9 and 10, the last, are read through §10's map.
        assert _NOT_YET_IMPLEMENTABLE_OUTCOMES == {}
        assert _OUTCOMES_OWED_PHASE5_CONTROL == frozenset()
        assert _OUTCOMES_MISSING_PHASE5_POWER_CONTROL == frozenset()
        # The set-level §6.8(v) control is audited; the per-window construction check is not.
        assert OUTCOME8_SET_CONTROL_ID in PREREGISTERED_DEFAULTS
        assert OUTCOME8_CONTROL_ID not in PREREGISTERED_DEFAULTS
        assert POWER_SWEEP_CONTROL_ID not in PREREGISTERED_DEFAULTS

    def test_outcome8_is_labelled_from_the_set_level_fields(self) -> None:
        """§6.8(v)'s evidence is the set-level control, labelled from its structured fields.

        The aggregator read the per-window construction check's ``passed`` and labelled every
        failure from its prose (review findings F1, S2, L5, K4).
        """
        from gcpsig.controls.runners.aggregator import (
            _OUTCOME_NAMES,
            _warning_entries_for_outcome8_power_control,
        )

        def entries(profile: str) -> list[str]:
            return _warning_entries_for_outcome8_power_control(
                {8: True},
                {OUTCOME8_SET_CONTROL_ID: {"result": _outcome8_set_result(profile=profile)}},
            )

        assert entries("clean") == []
        no_window = entries("no_window")
        assert len(no_window) == 1 and "reported finding" in no_window[0]
        assert "narrow, impure band" in no_window[0]  # §7.4's binding scope, carried
        not_monotone = entries("not_monotone")
        assert len(not_monotone) == 1 and "is not monotone" in not_monotone[0]
        assert "narrow, impure band" not in not_monotone[0]
        # No detection band at all is (a)'s reach failing, not a narrow band (linear lens L4).
        never = entries("never_reaches")
        assert len(never) == 1 and "never reaches the target" in never[0]
        assert "narrow, impure band" not in never[0]
        assert _OUTCOME_NAMES[8] in no_window[0]
        # A missing verdict demotes 8 (_outcome8_set_failure), so there is nothing to label.
        assert _warning_entries_for_outcome8_power_control({8: True}, {}) == []
        assert _warning_entries_for_outcome8_power_control({8: False}, {}) == []

    @pytest.mark.parametrize("remove", [True, False], ids=["absent", "null"])
    @pytest.mark.parametrize(
        "field",
        [
            "harness_informative",
            "phase5_monotonic",
            "clean_window_exists",
            "detection_at_grid_floor",
        ],
    )
    def test_a_stored_outcome8_flag_is_a_report(self, field: str, remove: bool) -> None:
        """The flags are re-derived from the curve, so a missing stored one changes nothing.

        Stored flags decided Outcome 8's reachability and its findings (linear lens L1,
        2026-09-26); round 6's F6 had made a missing one read "not recorded".
        """
        from gcpsig.controls.runners.aggregator import (
            _outcome8_set_failure,
            _warning_entries_for_outcome8_power_control,
        )

        result = _outcome8_set_result()
        if remove:
            del result[field]
        else:
            result[field] = None
        envelope = {"result": result}
        assert _outcome8_set_failure(envelope) is None
        assert (
            _warning_entries_for_outcome8_power_control(
                {8: True}, {OUTCOME8_SET_CONTROL_ID: envelope}
            )
            == []
        )

    @pytest.mark.parametrize("field", ["phase5_joint_power", "test_a_power"])
    def test_a_curve_missing_a_power_is_not_recorded(self, field: str) -> None:
        """An unreadable curve demotes 8 and says why, not "never rejected" (C2's class)."""
        from gcpsig.controls.runners.aggregator import _outcome8_set_failure

        result = _outcome8_set_result()
        result["curve"]["points"][3][field] = None
        demotion = _outcome8_set_failure({"result": result})
        assert demotion is not None and "not recorded" in demotion
        assert "never rejected" not in demotion

    @pytest.mark.parametrize(
        ("profile", "stored", "outcome8_reachable", "needle"),
        [
            # A dead curve stored as informative left Outcome 8 reachable (L1, P4a).
            ("dead", {"harness_informative": True}, False, None),
            # A non-monotone curve stored as monotone reported nothing (L1, P4b).
            ("not_monotone", {"phase5_monotonic": True}, True, "is not monotone"),
            # A measured absence stored as a clean window reported nothing.
            ("no_window", {"clean_window_exists": True}, True, "narrow, impure band"),
            # The fourth flag, which had no case: read as stored, an unresolved window carried
            # §7.4's binding band, and a measured absence was called unresolved (LB4).
            ("floor", {"detection_at_grid_floor": False}, True, "unresolved below the grid"),
            ("no_window", {"detection_at_grid_floor": True}, True, "narrow, impure band"),
        ],
        ids=[
            "dead-stored-live",
            "falls-stored-monotone",
            "absent-stored-clean",
            "unresolved-stored-resolved",
            "absent-stored-unresolved",
        ],
    )
    def test_the_outcome8_flags_are_read_off_the_curve(
        self,
        verdict_dir: Path,
        config_path: Path,
        profile: str,
        stored: dict[str, Any],
        outcome8_reachable: bool,
        needle: str | None,
    ) -> None:
        result = _outcome8_set_result(profile=profile)
        result.update(stored)
        _write(verdict_dir / "outcome8_set.json", _envelope(OUTCOME8_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert (8 in verdict.reachable_outcomes) is outcome8_reachable
        if not outcome8_reachable:
            assert verdict.demoted_by[8] == (OUTCOME8_SET_CONTROL_ID,)
        if needle is not None:
            o8 = [w for w in _warnings(verdict) if "reported finding of the §6.8(v)" in w]
            assert len(o8) == 1 and needle in o8[0], o8

    #: The per-summary Phase-5 powers of the set-level §6.8(v) run, (offdiag, specrad, PR) at
    #: {0.2, 0.5, 1, 3, 9, 27, 81}·ρ_w, as ``docs/phase6_diagnostics.md`` 2026-07-18 tabulates them.
    _RECORDED_SUMMARY_POWERS: tuple[tuple[float, float, float], ...] = (
        (0.04, 0.04, 0.03),
        (0.02, 0.06, 0.01),
        (0.07, 0.01, 0.03),
        (0.05, 0.09, 0.14),
        (0.63, 1.00, 1.00),
        (1.00, 1.00, 1.00),
        (1.00, 1.00, 1.00),
    )

    def _o8_with_summaries(self) -> dict[str, Any]:
        result = _outcome8_set_result()
        for point, powers in zip(
            result["curve"]["points"], self._RECORDED_SUMMARY_POWERS, strict=True
        ):
            point["phase5_summary_powers"] = list(powers)
        return result

    def test_the_per_summary_breakdown_is_reported_at_every_point(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """§6.8(v)(a) as amended 2026-10-07: each summary's power at every point, reported.

        Oracle: the 2026-07-18 record's table, where at 9ρ_w the off-diagonal mean reads 0.63
        beside the spectral pair's 1.00. The verdict carried these and the gate printed none, while
        (a)'s text said all three detect (v) (§6.8 reconciliation, V1). Read through the gate's own
        entry point, and it decides nothing.
        """
        _write(
            verdict_dir / "outcome8_set.json",
            _envelope(OUTCOME8_SET_CONTROL_ID, self._o8_with_summaries()),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        assert 8 in verdict.reachable_outcomes
        entries = [w for w in _warnings(verdict) if "per-summary breakdown" in w]
        assert len(entries) == 1, entries
        for rho, (offdiag, specrad, pr) in zip(
            _O8_GRID, self._RECORDED_SUMMARY_POWERS, strict=True
        ):
            assert (
                f"rho {rho:.3e}: offdiagonal_mean {offdiag:.3f}, spectral_radius {specrad:.3f}, "
                f"participation_ratio {pr:.3f}"
            ) in entries[0]

    @pytest.mark.parametrize(
        "damage",
        ["absent", "null", "two_values", "above_one", "nan", "a_bool", "no_rho"],
    )
    def test_a_breakdown_missing_at_one_point_is_not_recorded(self, damage: str) -> None:
        """One unreadable point reads "not recorded", never a partial table passed as the whole."""
        from gcpsig.controls.runners.aggregator import (
            _warning_entries_for_outcome8_summary_breakdown,
        )

        result = self._o8_with_summaries()
        point = result["curve"]["points"][4]
        if damage == "absent":
            del point["phase5_summary_powers"]
        elif damage == "null":
            point["phase5_summary_powers"] = None
        elif damage == "two_values":
            point["phase5_summary_powers"] = [0.63, 1.0]
        elif damage == "above_one":
            point["phase5_summary_powers"] = [0.63, 1.5, 1.0]
        elif damage == "nan":
            point["phase5_summary_powers"] = [math.nan, 1.0, 1.0]
        elif damage == "a_bool":
            point["phase5_summary_powers"] = [True, 1.0, 1.0]
        else:
            point["rho"] = None
        entries = _warning_entries_for_outcome8_summary_breakdown(
            {OUTCOME8_SET_CONTROL_ID: {"result": result}}
        )
        assert len(entries) == 1 and entries[0].startswith("WARNING:")
        assert "not recorded at every point" in entries[0]
        assert "offdiagonal_mean" not in entries[0]

    def test_no_set_level_verdict_reports_no_breakdown(self) -> None:
        """A missing verdict demotes Outcome 8 (_outcome8_set_failure); nothing is printed here."""
        from gcpsig.controls.runners.aggregator import (
            _warning_entries_for_outcome8_summary_breakdown,
        )

        assert _warning_entries_for_outcome8_summary_breakdown({}) == []

    def test_a_phase4_control_without_its_arms_does_not_read_as_cleared(self) -> None:
        """§6.8.5's (a) demotes and (b) warns; neither may pass by a missing key (review K5)."""
        from gcpsig.controls.runners import aggregator as agg

        empty: dict[str, dict[str, Any]] = {PHASE4_ENRICHMENT_CONTROL_ID: {"result": {}}}
        assert agg._collect_pass_through_failures(empty).get(
            PHASE4_ENRICHMENT_CONTROL_ID + ".type_i"
        )
        assert len(agg._warning_entries_for_phase4_control({1: True}, empty)) == 1
        # A missing verdict demotes the consumers, so the warning helper adds nothing for it.
        assert agg._warning_entries_for_phase4_control({1: True}, {}) == []

    def test_outcome_5_reachable_with_phase4_enriched_verdict(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """Adding a Phase-4 enriched verdict (a dry run's: lock-in refuses a real one) does not demote
        Outcome 5.

        Outcome 5 (Event-independent anomaly structure) is the Phase-4 outcome under the amended
        §7.4. One gate demotes it — §6.8.5(a) (§10's map; §9.3 and the descriptive-only zone did
        too, until the fifth 2026-09-25 entry retired both) — and an enriched verdict does not trip
        it, so it stays reachable: no hidden coupling. (This said no gate demotes 5, which has been
        false since 2026-09-25; review C7.)
        """
        _write(
            verdict_dir / "phase4_anomaly_scan.json",
            _envelope("phase4_anomaly_scan", _phase4_scan_result("enriched")),
        )

        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        assert 5 not in verdict.unreachable_outcomes
        assert verdict.reachable_outcomes.get(5) is True


# ---------------------------------------------------------------------------
# Severity prefixes (REFUSAL / BLOCKING / WARNING)
# ---------------------------------------------------------------------------


class TestSeverityPrefixes:
    def test_every_entry_has_known_prefix(self, verdict_dir: Path, config_path: Path) -> None:
        # Force at least one entry of each severity.
        (verdict_dir / "event_set.json").unlink()  # → BLOCKING
        path = verdict_dir / "xor_ablation.json"
        _write(
            path,
            _envelope(
                XOR_ABLATION_CONTROL_ID,
                _xor_ablation_result(),
                git_commit=GIT_COMMIT_UNAVAILABLE,  # → REFUSAL
            ),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        for entry in verdict.lock_in_failure_reasons:
            assert (
                entry.startswith(_REFUSAL_PREFIX)
                or entry.startswith(_BLOCKING_PREFIX)
                or entry.startswith(_WARNING_PREFIX)
            ), f"untagged entry: {entry!r}"
        assert _refusals(verdict), "expected at least one REFUSAL entry"
        assert _blockings(verdict), "expected at least one BLOCKING entry"
        # WARNING entries present: the xor ablation's failure demotes outcomes.
        assert _warnings(verdict), "expected at least one WARNING entry"
        # REFUSAL + BLOCKING present → lock-in refused.
        assert not verdict.lock_in_permitted

    def test_lock_in_permitted_when_only_warnings(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        # Fail one pass-through gate; blocking gates still pass.
        _write(
            verdict_dir / "xor_ablation.json",
            _envelope(XOR_ABLATION_CONTROL_ID, _xor_ablation_result(passed=False)),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert _refusals(verdict) == []
        assert _blockings(verdict) == []
        assert verdict.lock_in_permitted
        # The WARNING list surfaces the demotion the operator should
        # still reckon with — so the lock-in doesn't look deceptively
        # clean.
        warnings = _warnings(verdict)
        assert any("outcome 4" in w and XOR_ABLATION_CONTROL_ID in w for w in warnings)


# ---------------------------------------------------------------------------
# Refusal condition 1: git_commit == 'unknown'
# ---------------------------------------------------------------------------


class TestRefusalGitCommit:
    def test_unknown_git_commit_refuses_lock_in(self, verdict_dir: Path, config_path: Path) -> None:
        # Rewrite the §6.8.4 verdict with git_commit='unknown'.
        path = verdict_dir / "xor_ablation.json"
        envelope = _envelope(
            XOR_ABLATION_CONTROL_ID,
            _xor_ablation_result(),
            git_commit=GIT_COMMIT_UNAVAILABLE,
        )
        _write(path, envelope)

        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert not verdict.git_commit_audit_passed
        # The matching failure entry must be tagged REFUSAL.
        assert any("git commit" in r and XOR_ABLATION_CONTROL_ID in r for r in _refusals(verdict))


# ---------------------------------------------------------------------------
# Refusal condition 2: config_echo deviation from pre-reg defaults
# ---------------------------------------------------------------------------


class TestRefusalConfigDeviation:
    def test_event_set_c_grid_deviation_refuses(self, verdict_dir: Path, config_path: Path) -> None:
        _write(
            verdict_dir / "event_set.json",
            _envelope(EVENT_SET_CONTROL_ID, _event_set_result(c_grid=[1.0, 2.0, 3.0])),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert any(f"{EVENT_SET_CONTROL_ID}.c_grid" in f for f in verdict.config_audit_failures)
        assert any(f"{EVENT_SET_CONTROL_ID}.c_grid" in r for r in _refusals(verdict))

    @pytest.mark.parametrize(
        ("control_id", "key", "value"),
        [
            (PSEUDORANDOM_CONTROL_ID, "B", 19),
            (PSEUDORANDOM_CONTROL_ID, "depth", 4),
            (PSEUDORANDOM_CONTROL_ID, "T_seconds", 60),
            (PSEUDORANDOM_CONTROL_ID, "seed", 7),
            (SHUFFLED_EVENT_CONTROL_ID, "seed", 42),
            (XOR_ABLATION_CONTROL_ID, "B", 1_000),
            # §6.8.1/§6.8.2 run §6.1's Test A at τ_s*; a whole-window verdict (no τ) or one at
            # the window scale passed (chunk-3 finding K1, 2026-09-26).
            (PSEUDORANDOM_CONTROL_ID, "sub_window_tau", None),
            (SHUFFLED_EVENT_CONTROL_ID, "sub_window_tau", 900),
            # §6.8.4's registered geometry (amendment 2026-09-26, fifth entry): N = 5 was audited as
            # pre-registered, and the window counts not at all (K3, K6).
            (XOR_ABLATION_CONTROL_ID, "n_eggs_per_window", 5),
            (XOR_ABLATION_CONTROL_ID, "n_event_paths", 10),
            (XOR_ABLATION_CONTROL_ID, "n_baseline_paths", 40),
            (EVENT_SET_CONTROL_ID, "n_eggs", 5),
            (EVENT_SET_CONTROL_ID, "sub_window_tau", 15),
            (OUTCOME8_SET_CONTROL_ID, "B", 199),
            # The Phase-4 run had no row until 2026-09-25 (its docstring claimed one since chunk 6).
            (PHASE4_ANOMALY_SCAN_CONTROL_ID, "k_neighbors", 15),
            (PHASE4_ANOMALY_SCAN_CONTROL_ID, "seed", 7),
            (PHASE4_ANOMALY_SCAN_CONTROL_ID, "holdout_fraction", 0.2),
            (PHASE4_ANOMALY_SCAN_CONTROL_ID, "aggregate_p_threshold", 0.05),
            (PHASE4_ANOMALY_SCAN_CONTROL_ID, "new_year_exclusion_dates", [[1, 1]]),
            # Outcome 5's criterion (amendment 2026-09-26, third entry): the pooled band in place of
            # the single-field one, and a fortnight of lags in place of a week.
            (PHASE4_ANOMALY_SCAN_CONTROL_ID, "structure_q_band", 38.94),
            (PHASE4_ANOMALY_SCAN_CONTROL_ID, "structure_max_lag_days", 14),
            # Nine of the row's fourteen keys had no case: deleting any one passed (vacuity lens,
            # 2026-09-26). Values off Appendix A / §6.6 as amended 2026-09-25.
            (PHASE4_ANOMALY_SCAN_CONTROL_ID, "zero_tolerance", 1e-9),
            (PHASE4_ANOMALY_SCAN_CONTROL_ID, "subspace_threshold", 1e-2),
            (PHASE4_ANOMALY_SCAN_CONTROL_ID, "svd_rcond_factor", 1e-9),
            (PHASE4_ANOMALY_SCAN_CONTROL_ID, "window_seconds", 600),
            (PHASE4_ANOMALY_SCAN_CONTROL_ID, "stride_seconds", 900),
            (PHASE4_ANOMALY_SCAN_CONTROL_ID, "seasonal_harmonics", [1]),
            (PHASE4_ANOMALY_SCAN_CONTROL_ID, "tropical_year_days", 365.0),
            (PHASE4_ANOMALY_SCAN_CONTROL_ID, "window_lag_correlations", [0.5, 0.25]),
            (PHASE4_ANOMALY_SCAN_CONTROL_ID, "peace_day_exclusion_dates", [[9, 21]]),
            # The form the §5.1 feature was computed in and the map's digest (amendment
            # 2026-12-10, sixth entry): another form, another digest, or none.
            (XOR_ABLATION_CONTROL_ID, "feature_form", "iisignature"),
            (XOR_ABLATION_CONTROL_ID, "feature_digest", "0" * 64),
            (EVENT_SET_CONTROL_ID, "feature_digest", None),
            (EVENT_SET_CONTROL_ID, "feature_form", "iisignature"),
            (GENUINENESS_VALIDATION_CONTROL_ID, "feature_digest", "0" * 64),
            (GENUINENESS_VALIDATION_CONTROL_ID, "feature_form", None),
        ],
    )
    def test_a_headline_value_off_its_registered_value_refuses(
        self, verdict_dir: Path, config_path: Path, control_id: str, key: str, value: Any
    ) -> None:
        """B, depth, window, seed and geometry are audited (review finding K7, 2026-09-25).

        A §6.8.1 verdict at B = 19, L = 4, T = 60 passed, and a failing control could be re-run at
        another seed until it passed.
        """
        builders: dict[str, tuple[str, Any]] = {
            PSEUDORANDOM_CONTROL_ID: (
                "pseudorandom.json",
                lambda: _uniformity_result(PSEUDORANDOM_CONTROL_ID, **{key: value}),
            ),
            SHUFFLED_EVENT_CONTROL_ID: (
                "shuffled_event.json",
                lambda: _uniformity_result(SHUFFLED_EVENT_CONTROL_ID, **{key: value}),
            ),
            XOR_ABLATION_CONTROL_ID: (
                "xor_ablation.json",
                lambda: _xor_ablation_result(**{key: value}),
            ),
            GENUINENESS_VALIDATION_CONTROL_ID: (
                "genuineness_validation.json",
                lambda: _genuineness_validation_result(**{key: value}),
            ),
            EVENT_SET_CONTROL_ID: ("event_set.json", lambda: _event_set_result(**{key: value})),
            OUTCOME8_SET_CONTROL_ID: (
                "outcome8_set.json",
                lambda: _outcome8_set_result(**{key: value}),
            ),
            PHASE4_ANOMALY_SCAN_CONTROL_ID: (
                "phase4_anomaly_scan.json",
                lambda: _phase4_scan_result(**{key: value}),
            ),
        }
        name, build = builders[control_id]
        _write(verdict_dir / name, _envelope(control_id, build()))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(f"{control_id}.{key}" in r for r in _refusals(verdict))
        assert not verdict.lock_in_permitted

    def test_registered_phase4_verdict_passes_the_config_audit(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """The control for the Phase-4 cases above: at the registered values nothing is refused."""
        _write(
            verdict_dir / "phase4_anomaly_scan.json",
            _envelope(PHASE4_ANOMALY_SCAN_CONTROL_ID, _phase4_scan_result()),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.config_audit_passed, verdict.config_audit_failures
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons

    def test_retired_phase4_verdict_refuses(self, verdict_dir: Path, config_path: Path) -> None:
        """A verdict of the retired top-k test carries none of the aggregate's constants.

        Until 2026-09-25 the aggregator read its zone and passed it: the §6.6 test it reports on
        no longer exists.
        """
        _write(
            verdict_dir / "phase4_anomaly_scan.json",
            _envelope(PHASE4_ANOMALY_SCAN_CONTROL_ID, _retired_phase4_scan_result()),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert any(
            f"{PHASE4_ANOMALY_SCAN_CONTROL_ID}.aggregate_p_threshold" in r
            for r in _refusals(verdict)
        )


# ---------------------------------------------------------------------------
# Refusal condition 3: §6.8.1, §6.8.2 or Phase 4 against a synthetic stand-in
# ---------------------------------------------------------------------------


class TestTheNullControlsCarryNoEggCount:
    """§6.8.1/§6.8.2 have no registered egg count (chunk-3 finding K6, 2026-09-26).

    The row pinned the synthetic producers' N = 5, so an honest real-substrate verdict — which
    has no single N and echoes none — was refused for lacking it.
    """

    @pytest.mark.parametrize(
        ("control_id", "name"),
        [
            (PSEUDORANDOM_CONTROL_ID, "pseudorandom.json"),
            (SHUFFLED_EVENT_CONTROL_ID, "shuffled_event.json"),
        ],
    )
    @pytest.mark.parametrize("n_eggs", [None, 30])
    def test_any_egg_count_or_none_passes_the_audit(
        self, verdict_dir: Path, config_path: Path, control_id: str, name: str, n_eggs: int | None
    ) -> None:
        result = _uniformity_result(control_id)
        if n_eggs is None:
            result["config_echo"].pop("n_eggs_per_window", None)
        else:
            result["config_echo"]["n_eggs_per_window"] = n_eggs
        _write(verdict_dir / name, _envelope(control_id, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not any(f.startswith(f"{control_id}.") for f in verdict.config_audit_failures)
        assert verdict.config_audit_passed


class TestTheGateReadsTheRealProducers:
    """Every field the gate's fixtures supply, the real producer writes, with the same JSON type.

    The fixtures for §6.8.1, §6.8.2 and §6.8.4 are typed by hand; chunk 2 moved the event-set and
    §6.8(v) fixtures onto the real producer, and these three were never moved (review, chunk 3,
    seams S2). One key is exempt: ``synthetic_stand_in``, which the synthetic runners cannot write
    until the real-substrate path exists (registry ``s1-shuffled-event-control``).
    """

    _EXEMPT = frozenset({"synthetic_stand_in"})
    # §6.8.1's and §6.8.2's fixtures are the real composition's output since 2026-11-30
    # (null_records -> null_control_verdict.compose_null_control), so they cannot drift from it.
    _CASES = ((XOR_ABLATION_CONTROL_ID, "xor_ablation.json"),)

    @staticmethod
    def _fixture(control_id: str) -> dict[str, Any]:
        if control_id == XOR_ABLATION_CONTROL_ID:
            return _xor_ablation_result()
        return _uniformity_result(control_id)

    def _assert_shape(
        self, real: Mapping[str, Any], fixture: Mapping[str, Any], where: str
    ) -> None:
        for key, value in fixture.items():
            if key in self._EXEMPT:
                continue
            assert key in real, f"{where}.{key}: the gate reads it, the producer does not write it"
            if key == "config_echo":
                self._assert_shape(real[key], value, f"{where}.config_echo")
            else:
                assert type(real[key]) is type(value), (
                    f"{where}.{key}: written as {type(real[key]).__name__}, "
                    f"read as {type(value).__name__}"
                )

    @pytest.mark.parametrize(("control_id", "name"), _CASES)
    def test_the_fixture_is_a_subset_of_the_real_verdict(self, control_id: str, name: str) -> None:
        real = json.loads(_real_written(control_id))["result"]
        self._assert_shape(real, self._fixture(control_id), control_id)

    @pytest.mark.parametrize(("control_id", "name"), _CASES)
    def test_the_real_verdict_at_registered_values_passes_the_gate(
        self, verdict_dir: Path, config_path: Path, control_id: str, name: str
    ) -> None:
        """The real verdict, with only its existing values replaced by the registered ones.

        No key is added except the exempt one, so a key the producer stopped writing is refused
        by the real gate here, as it would be at lock-in.
        """
        real = json.loads(_real_written(control_id))["result"]
        fixture = self._fixture(control_id)
        for key, value in fixture.items():
            if key == "config_echo":
                for echo_key, echo_value in value.items():
                    if echo_key in real["config_echo"] or echo_key in self._EXEMPT:
                        real["config_echo"][echo_key] = echo_value
            elif key in real:
                real[key] = value
        _write(verdict_dir / name, _envelope(control_id, real))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        assert not [r for r in verdict.lock_in_failure_reasons if control_id in r]


class TestTheProducerDefaultsAreTheRegisteredValues:
    """Each chunk-3 producer, at its own signature defaults, passes the gate's config audit.

    Their T*, depth and B defaults were nine re-typed literals, while the gate reads
    ``DEFAULT_T_SECONDS``, ``HEADLINE_DEPTH`` and ``B_PREREG``. An amendment at the source refused
    every honest verdict, and a drift at the producer — uniformity's depth to 4, its T to 300 —
    failed no test (review, chunk 3, reuse R2). The simulation loops are stubbed; only the echo is
    under test.
    """

    def test_the_defaults_pass_the_config_audit(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        from datetime import date

        from gcpsig.controls.runners import aggregator, uniformity, xor_ablation

        def stream(**kw: Any) -> np.ndarray:
            n = kw["n_simulations"]
            return np.linspace(0.5 / n, 1 - 0.5 / n, n)

        monkeypatch.setattr(uniformity, "_run_null_simulations", stream)
        monkeypatch.setattr(
            uniformity, "_run_phase5_null_simulations", lambda **kw: (stream(**kw), stream(**kw))
        )
        monkeypatch.setattr(xor_ablation, "_run_substrate", lambda **kw: (0.95, 0.05))
        from gcpsig.controls.runners import pseudorandom_substrate, shuffled_event
        from gcpsig.controls.runners._verdict import write_verdict
        from gcpsig.controls.runners.null_control_verdict import compose_null_control

        def null_writer(control_id: str) -> Any:
            def write(result: Any, path: Path, *, git_commit: str) -> Any:
                return write_verdict(result, path, control_id=control_id, git_commit=git_commit)

            return write

        produced: dict[str, tuple[Any, Any]] = {
            PSEUDORANDOM_CONTROL_ID: (
                compose_null_control(
                    null_records.replicates(),
                    config_echo=pseudorandom_substrate.lock_in_echo(c_phi=0.5),
                ),
                null_writer(PSEUDORANDOM_CONTROL_ID),
            ),
            SHUFFLED_EVENT_CONTROL_ID: (
                compose_null_control(
                    null_records.replicates(),
                    config_echo=shuffled_event.lock_in_echo(
                        c_phi=0.5, event_dates=(date(1998, 8, 1), date(1999, 12, 31))
                    ),
                ),
                null_writer(SHUFFLED_EVENT_CONTROL_ID),
            ),
            XOR_ABLATION_CONTROL_ID: (
                xor_ablation.run_xor_ablation(c_phi=0.5),
                xor_ablation.write_xor_ablation_verdict,
            ),
        }
        envelopes: dict[str, dict[str, Any]] = {}
        for i, (control_id, (result, writer)) in enumerate(produced.items()):
            path = tmp_path / f"verdict_{i}.json"
            writer(result, path, git_commit="abc")
            envelopes[control_id] = json.loads(path.read_text())
        passed, failures = aggregator._audit_config_echoes(envelopes)
        assert failures == []
        assert passed
        # And the replicate floors, which the config audit does not read: uniformity's default
        # count at 100 passed this test (vacuity lens V8, mutant P13).
        assert aggregator._audit_run_integrity(envelopes) == []
        assert aggregator._replicate_floor_failures(envelopes) == []

    def test_the_chunk4_defaults_pass_the_config_audit(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """The four set-level verdicts at their producers' signature defaults, through the audit.

        The chunk-3 test above covered uniformity and XOR only (review, chunk 4, R2). The replicate
        loops, Test C and the Test-C floor's simulation are stubbed; only the echoes are audited.
        """
        from types import SimpleNamespace

        from gcpsig.controls.runners import aggregator
        from gcpsig.controls.runners import event_set_calibration as esc

        def outcome(spec: Any) -> Any:
            live = spec.rho > 0
            return esc.ReplicateOutcome(
                test_a_p=0.001 if live else 0.5,
                test_a_mmd=1.0,
                level_mmds=(0.2,) * spec.depth,
                p5_joint_p=(0.001 if live else 0.5) if spec.with_phase5 else None,
                p5_joint_mmd=1.0 if spec.with_phase5 else None,
                p5_summary_ps=(0.001, 0.001, 0.001) if spec.with_phase5 else None,
                p5_d2_p=0.001 if spec.with_d2 else None,
            )

        cache: dict[tuple[int, int, bool], Any] = {}

        def level(spec: Any) -> Any:
            key = (spec.B, spec.depth, spec.rho > 0)
            if key not in cache:
                fill = 0.0 if spec.rho > 0 else 2.0
                cache[key] = esc.LevelPermResult(
                    level_observed=np.ones(spec.depth),
                    level_permuted=np.full((spec.B, spec.depth), fill),
                    n=2,
                    m=2,
                    B=spec.B,
                )
            return cache[key]

        monkeypatch.setattr(esc, "_run_replicates", lambda specs, _: [outcome(s) for s in specs])
        monkeypatch.setattr(
            esc, "_run_replicates_level", lambda specs, _: [level(s) for s in specs]
        )
        monkeypatch.setattr(
            esc, "run_test_c_on_features", lambda *a, **k: SimpleNamespace(full_signature_auc=0.54)
        )
        monkeypatch.setattr(esc, "_simulate_group", lambda **kw: (np.zeros((2, 4)), None, None))
        result = esc.run_event_set_calibration()
        assert result.selection is not None and result.selection.selected_c is not None
        c = result.selection.selected_c
        produced: list[tuple[str, Any, Any]] = [
            (EVENT_SET_CONTROL_ID, result, esc.write_event_set_verdict),
            (
                OUTCOME8_SET_CONTROL_ID,
                esc.run_outcome8_verdict_discrimination(c_phi=c),
                esc.write_outcome8_verdict,
            ),
            (
                GENERATOR_III_CONTROL_ID,
                esc.run_generator_battery(generator="iii", c_phi=c),
                esc.write_generator_battery_verdict,
            ),
            (
                GENERATOR_IV_CONTROL_ID,
                esc.run_generator_battery(generator="iv", c_phi=c),
                esc.write_generator_battery_verdict,
            ),
            (
                GENERATOR_I_CONTROL_ID,
                esc.run_generator_battery(generator="i", c_phi=c),
                esc.write_generator_battery_verdict,
            ),
        ]
        envelopes: dict[str, dict[str, Any]] = {}
        for i, (control_id, produced_result, writer) in enumerate(produced):
            path = tmp_path / f"verdict_{i}.json"
            writer(produced_result, path, git_commit="abc")
            envelopes[control_id] = json.loads(path.read_text())
        passed, failures = aggregator._audit_config_echoes(envelopes)
        assert failures == []
        assert passed
        assert aggregator._replicate_floor_failures(envelopes) == []

    def test_the_chunk4_defaults_name_the_registered_constants(self) -> None:
        """R2 and R3 (chunk 4): a literal equal to a registered constant passes every value check.

        It freezes the value instead: an amended B, L* or Test-C fold count at its source would
        have left the producers on the old value, and the gate refusing every honest verdict (or,
        for the folds, accepting a floor measured by another estimator). Oracle: the source — no
        default for B, depth or the folds is a literal, and the gate names no generator literally.
        """
        import ast
        import inspect

        from gcpsig.controls.runners import aggregator
        from gcpsig.controls.runners import event_set_calibration as esc
        from gcpsig.supervised import test_c

        def literal_defaults(module: Any, names: set[str]) -> list[str]:
            found: list[str] = []
            for node in ast.walk(ast.parse(inspect.getsource(module))):
                if not isinstance(node, ast.FunctionDef):
                    continue
                positional = node.args.args
                tail = positional[len(positional) - len(node.args.defaults) :]
                pairs = list(zip(tail, node.args.defaults, strict=True)) + list(
                    zip(node.args.kwonlyargs, node.args.kw_defaults, strict=True)
                )
                for arg, default in pairs:
                    if arg.arg in names and isinstance(default, ast.Constant):
                        found.append(f"{node.name}.{arg.arg}")
            return found

        assert literal_defaults(esc, {"B", "depth", "n_outer_folds", "n_inner_folds"}) == []
        assert literal_defaults(test_c, {"n_outer_folds", "n_inner_folds"}) == []
        depth = next(
            node.value
            for node in ast.walk(ast.parse(inspect.getsource(esc)))
            if isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "DEFAULT_DEPTH"
        )
        assert isinstance(depth, ast.Name) and depth.id == "HEADLINE_DEPTH"
        driver = Path(__file__).resolve().parents[3] / "scripts" / "study1_event_set_calibration.py"
        assert 'add_argument("--b", type=int, default=B_PREREG)' in driver.read_text()
        injections = {"variance_inflation", "shared_volatility", "inter_egg_correlation"}
        gate = ast.parse(inspect.getsource(aggregator))
        literal = [
            node.value
            for node in ast.walk(gate)
            if isinstance(node, ast.Constant) and node.value in injections | {"sign_balanced"}
        ]
        assert literal == []
        folds = [
            value
            for node in ast.walk(gate)
            if isinstance(node, ast.Dict)
            for key, value in zip(node.keys, node.values, strict=True)
            if isinstance(key, ast.Constant)
            and key.value in {"testc_floor.n_outer_folds", "testc_floor.n_inner_folds"}
        ]
        # The registered row names the constants; the extraction beside it reads the echo.
        assert sum(isinstance(v, ast.Name) for v in folds) == 2
        assert not any(isinstance(v, ast.Constant) for v in folds)


class TestTheTypeIRateConjunct:
    """The gate re-derives §6.8.1/§6.8.2's rate conjunct from the stored replicates, each stream at
    its arm's split level (amendment 2026-11-26, fourth entry; review, chunk 3, I3).

    Oracle: the exact one-sided binomial at α/3 over Test A's streams, from ``scipy.stats.binom``:
    the stratified stream holds 10 of 200 below 0.05, and its first failing count is the smallest
    c with P(X ≥ c) < α/3 under Binomial(200, 0.05). Below it the stream's arm passes, at it fails,
    every K–S passing; and a verdict recording ``passed=True`` over a failing stream is refused by
    the re-derivation alone.
    """

    @staticmethod
    def _first_failing_count() -> int:
        from scipy.stats import binom

        return next(c for c in range(201) if binom.sf(c - 1, 200, 0.05) < 0.05 / 3)

    @pytest.mark.parametrize(
        ("control_id", "name"),
        [
            (PSEUDORANDOM_CONTROL_ID, "pseudorandom.json"),
            (SHUFFLED_EVENT_CONTROL_ID, "shuffled_event.json"),
        ],
    )
    @pytest.mark.parametrize("over", [False, True])
    def test_the_count_at_the_binomial_edge(
        self, verdict_dir: Path, config_path: Path, control_id: str, name: str, over: bool
    ) -> None:
        count = self._first_failing_count() - (0 if over else 1)
        echo = dict(
            null_records.SHUFFLED_ECHO
            if control_id == SHUFFLED_EVENT_CONTROL_ID
            else null_records.ECHO
        )
        echo["event_dates"] = {"start": "1998-08-01", "end": "1999-12-31"}
        doc = null_records.envelope(control_id, echo=echo, excess={"keep_p": count - 10})
        assert all(s["ks"]["passed"] for s in doc["result"]["test_a_arm"]["streams"].values())
        _write(verdict_dir / name, doc)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        hit = any("Test-A arm failed" in r and control_id in r for r in _blockings(verdict))
        assert hit is over
        assert verdict.lock_in_permitted is not over

    def test_a_flag_its_replicates_do_not_give_is_refused(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        doc = null_records.envelope(PSEUDORANDOM_CONTROL_ID, excess={"keep_p": 12})
        doc["result"]["passed"] = True
        _write(verdict_dir / "pseudorandom.json", doc)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert any(
            PSEUDORANDOM_CONTROL_ID in r and "not what its replicates give" in r
            for r in _blockings(verdict)
        )

    @pytest.mark.parametrize("value", [None, "x", 0.0, 1.5])
    def test_an_unreadable_stream_fails_closed(
        self, verdict_dir: Path, config_path: Path, value: Any
    ) -> None:
        doc = null_records.envelope(PSEUDORANDOM_CONTROL_ID)
        doc["result"]["replicates"][0]["keep_p"] = value
        _write(verdict_dir / "pseudorandom.json", doc)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert any(PSEUDORANDOM_CONTROL_ID in r and "p-value" in r for r in _blockings(verdict))


class TestRefusalSyntheticStandIn:
    @pytest.mark.parametrize(
        ("control_id", "name"),
        [
            (SHUFFLED_EVENT_CONTROL_ID, "shuffled_event.json"),
            # §6.8.1 too, since the 2026-09-25 fourth amendment (review finding K7).
            (PSEUDORANDOM_CONTROL_ID, "pseudorandom.json"),
        ],
    )
    def test_missing_flag_refuses(
        self, verdict_dir: Path, config_path: Path, control_id: str, name: str
    ) -> None:
        _write(
            verdict_dir / name,
            _envelope(control_id, _uniformity_result(control_id, synthetic_stand_in=None)),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert any("synthetic-stand-in" in r and control_id in r for r in _refusals(verdict))

    def test_true_flag_refuses(self, verdict_dir: Path, config_path: Path) -> None:
        # synthetic_stand_in=True is explicitly the "not real archive" state.
        path = verdict_dir / "shuffled_event.json"
        _write(
            path,
            _envelope(
                SHUFFLED_EVENT_CONTROL_ID,
                _uniformity_result(SHUFFLED_EVENT_CONTROL_ID, synthetic_stand_in=True),
            ),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert any("synthetic-stand-in" in r for r in _refusals(verdict))


class TestRefusalMainSetBeforeLock:
    """A real Phase-4 verdict at lock-in is a main-set run made before it (amendment 2026-10-02).

    The gate demanded the real verdict until then: it admitted a main-set analysis the Lock-in
    clause forbids and refused the dry run (review, controls/runners chunk 6, K2).
    """

    def _phase4_refusals(self, verdict: LockInVerdict) -> list[str]:
        return [r for r in _refusals(verdict) if PHASE4_ANOMALY_SCAN_CONTROL_ID in r]

    @pytest.mark.parametrize("flag", [False, None])
    def test_a_verdict_not_declared_a_stand_in_refuses(
        self, verdict_dir: Path, config_path: Path, flag: bool | None
    ) -> None:
        result = _phase4_scan_result(stand_in=False)
        if flag is None:
            del result["config_echo"]["synthetic_stand_in"]
        _write(
            verdict_dir / "phase4_anomaly_scan.json",
            _envelope(PHASE4_ANOMALY_SCAN_CONTROL_ID, result),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert self._phase4_refusals(verdict)
        assert not any(PHASE4_ANOMALY_SCAN_CONTROL_ID in f for f in verdict.config_audit_failures)

    @pytest.mark.parametrize("top_level", ["False", False, None])
    def test_both_copies_of_the_flag_must_declare_a_stand_in(
        self, verdict_dir: Path, config_path: Path, top_level: Any
    ) -> None:
        """The echo alone admitted a verdict whose top level read "False" (review, chunk 6, I2)."""
        result = _phase4_scan_result(stand_in=True)
        if top_level is None:
            del result["synthetic_stand_in"]
        else:
            result["synthetic_stand_in"] = top_level
        _write(
            verdict_dir / "phase4_anomaly_scan.json",
            _envelope(PHASE4_ANOMALY_SCAN_CONTROL_ID, result),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert self._phase4_refusals(verdict)

    @pytest.mark.parametrize("echo", ["False", False, None])
    def test_the_echo_copy_must_declare_a_stand_in_too(
        self, verdict_dir: Path, config_path: Path, echo: Any
    ) -> None:
        """The mirror: the top level declares a stand-in and the echo does not. A gate reading
        the top-level copy alone passed the whole file (round 8, LB4)."""
        result = _phase4_scan_result(stand_in=True)
        if echo is None:
            del result["config_echo"]["synthetic_stand_in"]
        else:
            result["config_echo"]["synthetic_stand_in"] = echo
        _write(
            verdict_dir / "phase4_anomaly_scan.json",
            _envelope(PHASE4_ANOMALY_SCAN_CONTROL_ID, result),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert self._phase4_refusals(verdict)

    def test_a_declared_stand_in_draws_no_phase4_finding(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        _write(
            verdict_dir / "phase4_anomaly_scan.json",
            _envelope(PHASE4_ANOMALY_SCAN_CONTROL_ID, _phase4_scan_result(stand_in=True)),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        assert not any(PHASE4_ANOMALY_SCAN_CONTROL_ID in r for r in verdict.lock_in_failure_reasons)


# ---------------------------------------------------------------------------
# Refusals added 2026-09-25 (chunk-2 round 1): what the registered measurement requires
# ---------------------------------------------------------------------------


class TestPhase4ControlRecords:
    """§6.8.5 read from its record, not its producer's flags (amendment 2026-10-02, fourth entry).

    The gate read ``type_i.passed`` and the writer's commit; a verdict composed under other rule
    constants, or by code nothing named, kept Outcomes 1, 4, 5 and 13 (review, chunk 6, S2, S3).
    """

    def _gate(self, verdict_dir: Path, config_path: Path, result: dict[str, Any]) -> Any:
        _write(
            verdict_dir / "phase4_enrichment_control.json",
            _envelope(PHASE4_ENRICHMENT_CONTROL_ID, result),
        )
        return aggregate_verdicts(verdict_dir, config_path)

    def _refused(self, verdict: Any) -> list[str]:
        return [r for r in _refusals(verdict) if PHASE4_ENRICHMENT_CONTROL_ID in r]

    def test_the_fixture_is_admitted(self, verdict_dir: Path, config_path: Path) -> None:
        """The mirror for every case below."""
        verdict = self._gate(verdict_dir, config_path, _phase4_enrichment_result())
        assert self._refused(verdict) == []
        assert verdict.reachable_outcomes.get(5) is True

    @pytest.mark.parametrize(
        "edit",
        [
            lambda r: r["type_i"]["arms"][3].update(n_rejected=132),
            lambda r: r["type_i"]["knn_crosscheck"][0].update(n_rejected=21),
            lambda r: r["type_i"]["fidelity"].update(q=[13.0, 12.0, 13.9375], pooled_q=38.9375),
        ],
        ids=["arm_at_132", "knn_at_21", "pooled_q_below_the_band"],
    )
    def test_a_count_just_inside_its_bound_is_admitted(
        self, verdict_dir: Path, config_path: Path, edit: Any
    ) -> None:
        """The registered rule admits 132 of 9,900, 21 of 1,000 and a pooled Q below 38.94: the
        fixture sat far inside each bound, so a stricter gate passed every test (round 7, V1)."""
        result = _phase4_enrichment_result()
        edit(result)
        verdict = self._gate(verdict_dir, config_path, result)
        assert self._refused(verdict) == []
        assert verdict.reachable_outcomes.get(5) is True

    @pytest.mark.parametrize(
        ("where", "edit"),
        [
            (
                "an arm at the binomial bound",
                lambda r: r["type_i"]["arms"][3].update(n_rejected=133),
            ),
            ("a kNN check at 22", lambda r: r["type_i"]["knn_crosscheck"][0].update(n_rejected=22)),
            (
                "the pooled Q at the band",
                lambda r: r["type_i"]["fidelity"].update(q=[13.0, 12.0, 13.94], pooled_q=38.94),
            ),
        ],
    )
    def test_a_failing_count_under_a_passing_flag_is_refused_and_demotes(
        self, verdict_dir: Path, config_path: Path, where: str, edit: Any
    ) -> None:
        """Each count sits exactly on its registered bound, so a looser rule would admit it."""
        result = _phase4_enrichment_result()
        edit(result)
        verdict = self._gate(verdict_dir, config_path, result)
        assert self._refused(verdict), where
        assert 5 in verdict.unreachable_outcomes

    @pytest.mark.parametrize(
        ("where", "edit"),
        [
            ("one arm short of eight", lambda r: r["type_i"]["arms"].pop()),
            ("one kNN model short of seven", lambda r: r["type_i"]["knn_crosscheck"].pop()),
            ("no fidelity check", lambda r: r["type_i"].update(fidelity=None)),
        ],
    )
    def test_an_incomplete_record_under_a_passing_flag_is_refused(
        self, verdict_dir: Path, config_path: Path, where: str, edit: Any
    ) -> None:
        result = _phase4_enrichment_result()
        edit(result)
        if result["type_i"]["fidelity"] is None:
            del result["part_commits"]["fidelity"]
        verdict = self._gate(verdict_dir, config_path, result)
        assert self._refused(verdict), where
        # A part missing reads (a) as unknown, which demotes like a failure: never better than
        # one (cr6, ``aggregator.py:2222``, where a rank tying unknown with passed kept Outcome 5).
        assert 5 in verdict.unreachable_outcomes, where

    @pytest.mark.parametrize(
        "edit",
        [
            lambda r: r["type_i"]["arms"].__setitem__(3, "not a record"),
            lambda r: r["type_i"]["arms"][3].update(n_reps=9_900.0),
            lambda r: r["type_i"]["arms"][3].update(n_rejected=99.0),
            lambda r: r["type_i"]["arms"][3].update(n_reps=0, n_rejected=0),
            lambda r: r["type_i"]["arms"][3].update(n_rejected=-1),
            lambda r: r["type_i"]["arms"][3].update(n_rejected=9_901),
            lambda r: r["type_i"]["knn_crosscheck"].__setitem__(2, "not a record"),
            lambda r: r["type_i"]["knn_crosscheck"][2].update(n_reps=999),
            lambda r: r["type_i"]["knn_crosscheck"][2].update(n_rejected=10.0),
            lambda r: r["type_i"]["knn_crosscheck"][2].update(n_rejected=-1),
            lambda r: r["type_i"].update(fidelity="not a record"),
            lambda r: r["type_i"]["fidelity"].update(q=(7.0, 6.0, 8.0)),
            lambda r: r["type_i"]["fidelity"].update(q=[7.0, 6.0], pooled_q=13.0),
            lambda r: r["type_i"]["fidelity"].update(q=[7.0, "6", 8.0]),
            lambda r: r["type_i"]["fidelity"].update(q=[7.0, float("nan"), 8.0]),
            lambda r: r["type_i"]["fidelity"].update(pooled_q="21"),
            lambda r: r["type_i"]["fidelity"].update(pooled_q=22.0),
        ],
        ids=[
            "arm_not_a_record",
            "arm_n_a_float",
            "arm_k_a_float",
            "arm_n_zero",
            "arm_k_negative",
            "arm_k_above_n",
            "knn_not_a_record",
            "knn_n_not_1000",
            "knn_k_a_float",
            "knn_k_negative",
            "fidelity_not_a_record",
            "fidelity_q_not_a_list",
            "fidelity_two_q",
            "fidelity_q_a_string",
            "fidelity_q_nan",
            "fidelity_pooled_a_string",
            "fidelity_pooled_not_the_sum",
        ],
    )
    def test_a_malformed_record_re_derives_as_failed(self, edit: Any) -> None:
        """Each malformed cell alone reads (a) as failed, never as passed or an exception; the
        guard branches had no test reaching them (cr6, ``aggregator.py:1240-1264``)."""
        from gcpsig.controls.runners import aggregator as agg

        result = _phase4_enrichment_result()
        edit(result)
        assert agg._rederive_phase4_type_i(result) is False

    @pytest.mark.parametrize(
        "edit",
        [
            lambda r: None,
            lambda r: r["type_i"]["arms"][3].update(n_reps=1, n_rejected=0),
            lambda r: r["type_i"]["arms"][3].update(n_rejected=0),
            lambda r: r["type_i"]["knn_crosscheck"][2].update(n_rejected=0),
        ],
        ids=["the_fixture", "an_arm_of_one", "an_arm_at_zero", "a_knn_check_at_zero"],
    )
    def test_the_edges_of_a_valid_record_re_derive_as_passed(self, edit: Any) -> None:
        """The mirror: one replicate, and no rejection, are counts the rule reads."""
        from gcpsig.controls.runners import aggregator as agg

        result = _phase4_enrichment_result()
        edit(result)
        assert agg._rederive_phase4_type_i(result) is True

    def test_a_passing_record_under_a_failing_flag_is_refused(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        result = _phase4_enrichment_result()
        result["type_i"]["passed"] = False
        verdict = self._gate(verdict_dir, config_path, result)
        assert self._refused(verdict)
        assert 5 in verdict.unreachable_outcomes

    @pytest.mark.parametrize(
        "edit",
        [
            lambda r: r["part_commits"].pop("knn"),
            lambda r: r["part_commits"].pop("response"),
            lambda r: r.pop("part_commits"),
            lambda r: r["part_commits"].update(fidelity={"commit": "not-a-sha", "source": "log"}),
            lambda r: r["part_commits"].update(recall={"commit": "64b64ad", "source": "memory"}),
        ],
        ids=["a_part_unnamed", "the_response_unnamed", "none_named", "not_a_sha", "unknown_source"],
    )
    def test_a_part_without_its_computing_commit_is_refused(
        self, verdict_dir: Path, config_path: Path, edit: Any
    ) -> None:
        result = _phase4_enrichment_result()
        edit(result)
        verdict = self._gate(verdict_dir, config_path, result)
        assert self._refused(verdict)
        assert not verdict.lock_in_permitted

    @pytest.mark.parametrize("tod_matched_rate", [0.0, None])
    def test_the_tod_placement_alone_needs_the_response_named(
        self, verdict_dir: Path, config_path: Path, tod_matched_rate: float | None
    ) -> None:
        """With the null arm only, the ToD placement is the one part that read the fitted
        response (amendment 2026-10-02, sixth entry): with it, leaving the response unnamed adds
        one refusal; without it, naming the response is the one refusal (named, not composed)."""
        refusals = {}
        for named in (True, False):
            result = _phase4_enrichment_result()
            result["type_i"]["arms"] = result["type_i"]["arms"][:1]
            result["positive"]["tod_matched_rate"] = tod_matched_rate
            if not named:
                del result["part_commits"]["response"]
            refusals[named] = self._refused(self._gate(verdict_dir, config_path, result))
        if tod_matched_rate is None:
            assert len(refusals[False]) == len(refusals[True]) - 1
        else:
            assert len(refusals[False]) == len(refusals[True]) + 1

    @pytest.mark.parametrize(
        ("key", "value"),
        [
            ("type_i_family_size", 1e-12),
            ("type_i_arms", 7),
            ("knn_crosscheck_fail_at", 1_001),
            ("fidelity_band", 1e9),
        ],
    )
    def test_a_rule_constant_off_the_register_is_refused(
        self, verdict_dir: Path, config_path: Path, key: str, value: float
    ) -> None:
        result = _phase4_enrichment_result()
        result["config_echo"][key] = value
        verdict = self._gate(verdict_dir, config_path, result)
        assert any(
            PHASE4_ENRICHMENT_CONTROL_ID in f and key in f for f in verdict.config_audit_failures
        )

    @pytest.mark.parametrize(
        "streams",
        [
            None,  # the 2026-10-16 verdict's echo, which states none
            # The design measurements' streams, on which the adopted §6.6 design was chosen.
            {
                "null_substrate": 1,
                "era_1": 10,
                "seasonal_december_1": 11,
                "seasonal_march_1": 12,
                "newyear_1": 13,
                "weekly_1": 14,
                "diurnal_1": 15,
                "all_1": 16,
            },
        ],
    )
    def test_a_verdict_whose_arms_drew_the_design_streams_is_refused(
        self, verdict_dir: Path, config_path: Path, streams: dict[str, int] | None
    ) -> None:
        """Oracle: amendment 2026-10-21 (§11): a control that gates a design chosen on its
        streams draws fresh ones, and the gate reads the streams the verdict echoes."""
        result = _phase4_enrichment_result()
        assert self._refused(self._gate(verdict_dir, config_path, result)) == []
        if streams is None:
            del result["config_echo"]["type_i_streams"]
        else:
            result["config_echo"]["type_i_streams"] = streams
        verdict = self._gate(verdict_dir, config_path, result)
        assert any(
            PHASE4_ENRICHMENT_CONTROL_ID in f and "type_i_streams" in f
            for f in verdict.config_audit_failures
        )
        assert self._refused(verdict)

    def test_an_arm_not_recorded_demotes_and_is_not_a_stream_deviation(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """Lens 4, S2: seven arms read "(a) not recorded" (demotion), as a part not run does."""
        result = _phase4_enrichment_result()
        result["type_i"]["arms"] = result["type_i"]["arms"][:7]
        result["type_i"]["passed"] = None
        del result["config_echo"]["type_i_streams"]["all_1"]
        verdict = self._gate(verdict_dir, config_path, result)
        assert not any(
            "type_i_streams" in f or ".stream" in f for f in verdict.config_audit_failures
        )
        assert not verdict.reachable_outcomes.get(5)
        # Demoted, not refused: outcome 5 is unreachable either way (lens 7, V6).
        assert self._refused(verdict) == []

    def test_arms_on_the_design_streams_are_refused_whatever_the_echo_says(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """Lens 4, S2: the gate read only the echo's copy of the streams."""
        result = _phase4_enrichment_result()
        assert self._refused(self._gate(verdict_dir, config_path, result)) == []
        design = [1, 10, 11, 12, 13, 14, 15, 16]  # typed from amendment 2026-10-21
        for arm, stream in zip(result["type_i"]["arms"], design, strict=True):
            arm["stream"] = stream
        verdict = self._gate(verdict_dir, config_path, result)
        assert any(".stream" in f for f in verdict.config_audit_failures)
        assert self._refused(verdict)

    @pytest.mark.parametrize(
        ("key", "value"),
        [
            ("knn_streams", None),  # a verdict composed before the parts' streams were echoed
            ("knn_streams", {**_P4C_PART_STREAMS["knn_streams"], "weekly_1": 14}),  # design's
            ("response_streams", {"variance": 60, "mean": 61, "lag": 40}),
            ("positive_streams", None),
            ("positive_streams", {**_P4C_PART_STREAMS["positive_streams"], "aligned_run": 1}),
            ("recall_plant_stream", 30),
            ("scan_archive_stream", None),
            ("scan_archive_stream", 1),
        ],
    )
    def test_a_verdict_whose_other_parts_drew_other_streams_is_refused(
        self, verdict_dir: Path, config_path: Path, key: str, value: Any
    ) -> None:
        """Oracle: §11, its verdict "echoes them, and the lock-in gate audits them", for every part
        (the ``controls/`` round, chunk 2, lens 1, K2: only the Type-I arms' were read)."""
        result = _phase4_enrichment_result()
        assert self._refused(self._gate(verdict_dir, config_path, result)) == []
        if value is None:
            del result["config_echo"][key]
        else:
            result["config_echo"][key] = value
        verdict = self._gate(verdict_dir, config_path, result)
        assert any(
            PHASE4_ENRICHMENT_CONTROL_ID in f and key in f for f in verdict.config_audit_failures
        )
        assert self._refused(verdict)

    def test_a_part_not_composed_expects_no_streams(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """A verdict without the scan parts or the kNN checks echoes none of their streams, as the
        producer composes it, and the gate expects none: the part reads "not recorded"."""
        result = _phase4_enrichment_result()
        result["type_i"]["knn_crosscheck"] = []
        result["type_i"]["fidelity"] = None
        result["positive"]["recall"] = None
        result["diurnality"] = None
        for part in ("knn", "fidelity", "recall", "diurnality"):
            del result["part_commits"][part]
        for key in ("knn_streams", "recall_plant_stream", "scan_archive_stream"):
            del result["config_echo"][key]
        verdict = self._gate(verdict_dir, config_path, result)
        assert not any("_stream" in f for f in verdict.config_audit_failures)

    @pytest.mark.parametrize(("n", "refused"), [(799, True), (800, False), (3, True)])
    def test_b_needs_the_power_curve_floor(
        self, verdict_dir: Path, config_path: Path, n: int, refused: bool
    ) -> None:
        """§6.8.5 (b) at the power-curve floor, 800 (amendment 2026-10-02, fourth entry; S4)."""
        result = _phase4_enrichment_result()
        result["config_echo"]["positive_n_reps"] = n
        verdict = self._gate(verdict_dir, config_path, result)
        assert bool(self._refused(verdict)) is refused


class TestRunIntegrity:
    @pytest.mark.parametrize(
        ("echo", "refused"),
        [
            ({}, False),
            ({"grid_days": 60}, True),
            ({"grid_days": 5_843}, True),
            ({"grid_days": 5_479}, True),
            ({"grid_start": "2000-01-02T00:00:00+00:00"}, True),
            ({"grid_start": "1998-08-01T00:00:00+00:00", "grid_days": 6_362}, True),
            ({"grid_start": "2000-01-01"}, True),
            ({"grid_start": "not a date"}, True),
            ({"grid_days": 5_844.0}, True),
            ({"grid_start": None}, True),
        ],
        ids=[
            "the_main_set",
            "sixty_days",
            "one_day_short",
            "to_the_end_of_2014",
            "a_day_late",
            "the_whole_archive",
            "no_time_zone",
            "unreadable_start",
            "float_days",
            "no_start",
        ],
    )
    def test_the_phase4_control_reads_the_main_set(
        self, verdict_dir: Path, config_path: Path, echo: dict[str, Any], refused: bool
    ) -> None:
        """§6.8.5's grid is the main set's 5,844 days (amendment 2026-10-02; review chunk 6, K4).

        A 60-day grid passed every audit until then. The 5,479 days to the end of 2014 were the
        main set until amendment 2026-11-15, and a control read on them is refused since.
        """
        result = _phase4_enrichment_result()
        result["config_echo"].update(echo)
        _write(
            verdict_dir / "phase4_enrichment_control.json",
            _envelope(PHASE4_ENRICHMENT_CONTROL_ID, result),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        named = [r for r in _refusals(verdict) if PHASE4_ENRICHMENT_CONTROL_ID in r]
        assert bool(named) is refused, named
        assert verdict.lock_in_permitted is not refused

    @pytest.mark.parametrize(
        ("digest", "refused"),
        [
            ("7710f01b8b9d95c5a416c96f7ac73944084be1a19ebae3b921565f1016701feb", False),
            # the 445-event calendar on 2000–2014, registered until amendment 2026-11-15
            ("11fe5e9344ba1efdc77f0c9ba24252902cf1b5e3ac01de2bc46abb375cf03028", True),
            # the registration before the 2026-10-08 repairs (amendment 2026-10-10, second entry)
            ("e34d7c83bf993c08def790bc25970c2d6f99867150f6fd78addd6d7e0b899a51", True),
            ("0" * 64, True),
            (None, True),
        ],
        ids=[
            "registered",
            "the_2000_2014_calendar",
            "pre_repair_calendar",
            "another_calendar",
            "missing",
        ],
    )
    def test_the_phase4_control_reads_the_registered_calendar(
        self, verdict_dir: Path, config_path: Path, digest: str | None, refused: bool
    ) -> None:
        """Amendment 2026-10-02 (third entry), re-registered 2026-10-10 (second entry); a control on 1
        event was admitted (review, I1)."""
        result = _phase4_enrichment_result()
        if digest is None:
            del result["config_echo"]["calendar_sha256"]
        else:
            result["config_echo"]["calendar_sha256"] = digest
        _write(
            verdict_dir / "phase4_enrichment_control.json",
            _envelope(PHASE4_ENRICHMENT_CONTROL_ID, result),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        named = [r for r in _refusals(verdict) if PHASE4_ENRICHMENT_CONTROL_ID in r]
        assert bool(named) is refused, named
        assert verdict.lock_in_permitted is not refused

    def test_an_unknown_control_id_refuses(self, verdict_dir: Path, config_path: Path) -> None:
        """Unknown ids were kept and skipped, so a failed verdict under one passed (review K6)."""
        _write(verdict_dir / "mystery.json", _envelope("§6.8.7 (a driver checkpoint)", {}))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any("unknown control_id" in r for r in _refusals(verdict))
        assert not verdict.lock_in_permitted

    @pytest.mark.parametrize(
        ("control_id", "name"),
        [
            (PSEUDORANDOM_CONTROL_ID, "pseudorandom.json"),
            # §6.8.2's half was exercised by no test: dropping it from the loop passed (review C7).
            (SHUFFLED_EVENT_CONTROL_ID, "shuffled_event.json"),
        ],
    )
    @pytest.mark.parametrize("n", [199, 200])
    def test_the_null_controls_need_200_replicates(
        self, verdict_dir: Path, config_path: Path, n: int, control_id: str, name: str
    ) -> None:
        """§6.8.1's and §6.8.2's registered minimum (amendment 2026-09-25, fourth entry).

        The registered number, written out: this imported the gate's own constant, so it passed
        with the floor at 20 and at 1 (reuse lens R7, 2026-09-25).
        """
        _write(verdict_dir / name, _envelope(control_id, _with_stream(control_id, n, echo_n=n)))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        refused = any(control_id in r and "replicates" in r for r in _refusals(verdict))
        assert refused is (n < 200)

    @pytest.mark.parametrize(
        ("control_id", "name"),
        [
            (PSEUDORANDOM_CONTROL_ID, "pseudorandom.json"),
            (SHUFFLED_EVENT_CONTROL_ID, "shuffled_event.json"),
        ],
    )
    def test_the_floor_reads_the_recorded_stream_not_the_request(
        self, verdict_dir: Path, config_path: Path, control_id: str, name: str
    ) -> None:
        """150 recorded values echoing a request of 200 passed the floor (review, chunk 3, seams S1)."""
        _write(verdict_dir / name, _envelope(control_id, _with_stream(control_id, 150, echo_n=200)))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(control_id in r and "150 replicates recorded" in r for r in _refusals(verdict))
        assert not verdict.lock_in_permitted

    @pytest.mark.parametrize(
        ("start", "end", "refused"),
        [
            ("1998-08-01", "1999-12-31", False),
            ("1998-07-31", "1999-12-31", True),
            ("1998-08-01", "2000-01-01", True),
            ("2003-01-01", "2010-12-31", True),
        ],
    )
    def test_the_shuffled_control_runs_on_the_tuning_set(
        self, verdict_dir: Path, config_path: Path, start: str, end: str, refused: bool
    ) -> None:
        """A real-archive §6.8.2 on main-set dates was accepted (review K7)."""
        _write(
            verdict_dir / "shuffled_event.json",
            _envelope(
                SHUFFLED_EVENT_CONTROL_ID,
                _uniformity_result(
                    SHUFFLED_EVENT_CONTROL_ID, event_dates={"start": start, "end": end}
                ),
            ),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any("tuning set" in r for r in _refusals(verdict)) is refused

    @pytest.mark.parametrize(
        ("control_id", "name"),
        [
            (PSEUDORANDOM_CONTROL_ID, "pseudorandom.json"),
            (SHUFFLED_EVENT_CONTROL_ID, "shuffled_event.json"),
            (OUTCOME8_SET_CONTROL_ID, "outcome8_set.json"),
        ],
    )
    def test_the_test_a_controls_run_at_the_selected_c(
        self, verdict_dir: Path, config_path: Path, control_id: str, name: str
    ) -> None:
        """They were not cross-checked against the §9.1-selected c (review K7)."""
        if control_id == OUTCOME8_SET_CONTROL_ID:
            result = _outcome8_set_result(c_phi=1.0)
        else:
            result = _uniformity_result(control_id, c_phi=1.0)
        _write(verdict_dir / name, _envelope(control_id, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(control_id in r and "selected c" in r for r in _refusals(verdict))

    def test_the_legacy_and_per_window_verdicts_are_ignored_and_say_so(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """Neither gates anything (review K6, F1); a failing one does not move lock-in.

        Nor any outcome: ``lock_in_permitted`` alone let a legacy read under an existing demotion
        key through (vacuity lens, past the cap), so reachability is compared with the baseline.
        """
        baseline = aggregate_verdicts(verdict_dir, config_path)
        _write(
            verdict_dir / "power_sweep.json",
            _envelope(
                POWER_SWEEP_CONTROL_ID, _power_sweep_result(synthetic_injection_passed=False)
            ),
        )
        _write(
            verdict_dir / "outcome8.json",
            _envelope(OUTCOME8_CONTROL_ID, {"passed": False, "harness_informative": False}),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted
        assert verdict.reachable_outcomes == baseline.reachable_outcomes
        warnings = _warnings(verdict)
        assert any(POWER_SWEEP_CONTROL_ID in w and "ignored" in w for w in warnings)
        assert any(OUTCOME8_CONTROL_ID + " verdict ignored" in w for w in warnings)


# ---------------------------------------------------------------------------
# Refusal condition 4: the import tie to the registration commit R (amendment 2026-11-13, third
# entry). It replaced a verdict file older than registered.yaml, an mtime rule.
# ---------------------------------------------------------------------------


def _head_and_blobs(*rels: str) -> tuple[str, dict[str, str]]:
    """This repository's HEAD and the blobs it holds for ``rels``: a real R to tie verdicts to."""
    root = Path(__file__).resolve().parents[3]

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=root, capture_output=True, text=True, check=True
        ).stdout.strip()

    head = git("rev-parse", "HEAD")
    return head, {rel: git("rev-parse", f"{head}:{rel}") for rel in rels}


#: The driver every tied manifest here names, a script of this repository's at R's blob: the tie
#: refuses a manifest with no driver it can tie (review round 4, K3). Tests run under pytest's
#: ``__main__``, which ``import_manifest`` names no driver for, so the manifests are built here.
_DRIVER = "scripts/study1_e_calibration.py"
_TIED = ("src/gcpsig/__init__.py", "src/gcpsig/supervised/test_b.py", _DRIVER)


def _tied_manifest() -> tuple[str, dict[str, Any]]:
    """This repository's HEAD, standing for R, and a manifest tied to it: :data:`_TIED`'s modules
    and driver at HEAD's blobs, from a clean tree."""
    head, blobs = _head_and_blobs(*_TIED)
    return head, {"files": blobs, "driver": _DRIVER, "clean": True}


def _battery_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    """``manifest`` as §9.4's battery verdict records it: with its harness scripts' blobs at HEAD,
    which the driver's compose step records beside its own imports (review round 10, I2)."""
    _, harnesses = _head_and_blobs(*battery_lockin.HARNESS_SCRIPTS)
    return {**manifest, "files": {**manifest["files"], **harnesses}}


def _tie_every_verdict(verdict_dir: Path, manifest: dict[str, Any]) -> None:
    for path in verdict_dir.glob("*.json"):
        doc = json.loads(path.read_text())
        doc["import_manifest"] = (
            _battery_manifest(manifest) if path.name == "battery.json" else manifest
        )
        path.write_text(json.dumps(doc))
    # The battery's lock read §6.9.9's validation by its bytes, which the manifest changed: it is
    # re-composed on them, as a plan run after the validation was tied would have read it.
    if (verdict_dir / "battery.json").exists() and (
        verdict_dir / "mask_family_validation.json"
    ).exists():
        battery_records.retie(verdict_dir)


class TestTheImportTie:
    """Oracle: the Lock-in clause as amended 2026-11-13 (third entry): each verdict's imported
    modules and driver at R's blobs, from a clean tree. R here is this repository's HEAD, and the
    expected blobs are read from git, not from the gate."""

    def test_a_verdict_at_r_s_blobs_is_tied(self, verdict_dir: Path, config_path: Path) -> None:
        head, manifest = _tied_manifest()
        _tie_every_verdict(verdict_dir, manifest)
        verdict = aggregate_verdicts(verdict_dir, config_path, registration=head)
        assert verdict.import_tie_passed is True
        assert not any("import tie" in r for r in verdict.lock_in_failure_reasons)

    @pytest.mark.parametrize(
        ("change", "message"),
        [
            ("missing", "records no import manifest"),
            ("dirty", "not clean"),
            ("moved", "ran code other than R's"),
            ("absent-at-r", "ran code other than R's"),
            # Review round 4, K3: a driver outside the repository, or untracked in it, is
            # recorded as None, and one named but not hashed cannot be read at R either.
            ("driverless", "no driver"),
            ("driver-unhashed", "no driver"),
            ("driver-moved", "ran code other than R's"),
        ],
    )
    def test_a_verdict_off_r_is_refused(
        self, verdict_dir: Path, config_path: Path, change: str, message: str
    ) -> None:
        head, manifest = _tied_manifest()
        _tie_every_verdict(verdict_dir, manifest)
        target = verdict_dir / "pseudorandom.json"
        doc = json.loads(target.read_text())
        if change == "missing":
            del doc["import_manifest"]
        elif change == "dirty":
            doc["import_manifest"]["clean"] = False
        elif change == "moved":
            doc["import_manifest"]["files"]["src/gcpsig/supervised/test_b.py"] = "0" * 40
        elif change == "absent-at-r":
            doc["import_manifest"]["files"]["src/gcpsig/not_in_r.py"] = "1" * 40
        elif change == "driverless":
            doc["import_manifest"]["driver"] = None
            del doc["import_manifest"]["files"][_DRIVER]
        elif change == "driver-unhashed":
            del doc["import_manifest"]["files"][_DRIVER]
        else:
            doc["import_manifest"]["files"][_DRIVER] = "0" * 40
        target.write_text(json.dumps(doc))
        verdict = aggregate_verdicts(verdict_dir, config_path, registration=head)
        assert verdict.import_tie_passed is False
        assert not verdict.lock_in_permitted
        refusals = [r for r in _refusals(verdict) if "import tie" in r]
        assert (
            len(refusals) == 1 and message in refusals[0] and PSEUDORANDOM_CONTROL_ID in refusals[0]
        )

    @pytest.mark.parametrize("harness", battery_lockin.HARNESS_SCRIPTS)
    @pytest.mark.parametrize("change", ["left out", "moved"])
    def test_a_battery_verdict_whose_harness_is_not_r_s_is_refused(
        self, verdict_dir: Path, config_path: Path, harness: str, change: str
    ) -> None:
        """Review round 10, I2. The battery's replicates are drawn by its harness scripts, in
        processes of their own; the verdict's manifest must record each at R's blob, as it records
        the driver. Until 2026-12-09 it recorded the lock-in driver alone, so harness code other
        than R's drew a verdict the tie passed. Mirror: ``test_a_verdict_at_r_s_blobs_is_tied``,
        whose battery records all three."""
        head, manifest = _tied_manifest()
        _tie_every_verdict(verdict_dir, manifest)
        target = verdict_dir / "battery.json"
        doc = json.loads(target.read_text())
        assert harness in doc["import_manifest"]["files"]
        if change == "left out":
            del doc["import_manifest"]["files"][harness]
        else:
            doc["import_manifest"]["files"][harness] = "0" * 40
        target.write_text(json.dumps(doc))
        verdict = aggregate_verdicts(verdict_dir, config_path, registration=head)
        assert verdict.import_tie_passed is False and not verdict.lock_in_permitted
        refusals = [r for r in _refusals(verdict) if "import tie" in r]
        assert len(refusals) == 1 and BATTERY_LOCKIN_CONTROL_ID in refusals[0]

    def test_an_unreadable_registration_commit_is_refused(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        verdict = aggregate_verdicts(verdict_dir, config_path, registration="0" * 40)
        assert verdict.import_tie_passed is False
        assert any("cannot be read" in r for r in _refusals(verdict))

    def test_the_config_mtime_is_no_longer_read(self, verdict_dir: Path, config_path: Path) -> None:
        """The mtime rule refused a verdict older than registered.yaml, which inverts §9's order
        (verdicts first; review finding K8). A config newer than every verdict is now no refusal."""
        future = time.time() + 3600.0
        os.utime(config_path, (future, future))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons


# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Blocking gates (lock-in-blocking content failures)
# ---------------------------------------------------------------------------


class TestBlockingGates:
    """The Phase-3 calibrations block lock-in (§6.8 preamble and §10, amendment 2026-09-25, K1)."""

    @pytest.mark.parametrize(
        ("name", "envelope_fn", "needle"),
        [
            (
                "pseudorandom.json",
                lambda: _envelope(
                    PSEUDORANDOM_CONTROL_ID,
                    _uniformity_result(PSEUDORANDOM_CONTROL_ID, passed=False),
                ),
                "§6.8.1 Test-A arm failed",
            ),
            (
                "shuffled_event.json",
                lambda: _envelope(
                    SHUFFLED_EVENT_CONTROL_ID,
                    _uniformity_result(SHUFFLED_EVENT_CONTROL_ID, passed=False),
                ),
                "§6.8.2 Test-A arm failed",
            ),
            (
                "event_set.json",
                lambda: _envelope(EVENT_SET_CONTROL_ID, _event_set_result(selected_c=None)),
                "§9.1 selection failed",
            ),
            (
                "event_set.json",
                lambda: _envelope(EVENT_SET_CONTROL_ID, _event_set_result(threshold=False)),
                "§9.2 effect-size threshold",
            ),
            # §6.8.3's gate is decided from the final curve's points alone since reuse lens R1: these
            # cases drove the orchestrator's stored boolean, which the gate ANDed with them.
            (
                "event_set.json",
                lambda: _envelope(
                    EVENT_SET_CONTROL_ID, _event_set_result(test_a_powers=(0.3, 0.6, 1.0))
                ),
                "Test-A power at rho_w is 0.6",
            ),
            (
                # 0.9 at ρ_w, then 0.7: neither monotone conjunct was pinned (reuse lens R1).
                "event_set.json",
                lambda: _envelope(
                    EVENT_SET_CONTROL_ID, _event_set_result(test_a_powers=(0.3, 0.9, 0.7))
                ),
                "Test-A power on the final curve is not monotone",
            ),
            (
                "event_set.json",
                lambda: _envelope(
                    EVENT_SET_CONTROL_ID,
                    _set_paths(_event_set_result(), {"final_curve.points.0.test_a_power": None}),
                ),
                "records no Test-A power",
            ),
            (
                # A final curve with no ρ_w point cannot decide §6.8.3's Test-A gate (S3).
                "event_set.json",
                lambda: _envelope(
                    EVENT_SET_CONTROL_ID,
                    _set_paths(
                        _event_set_result(), {f"final_curve.points.{_RHO_W_INDEX}.rho": 2 * _RHO_W}
                    ),
                ),
                "no point at rho_w",
            ),
        ],
        ids=[
            "6.8.1",
            "6.8.2",
            "9.1",
            "9.2",
            "6.8.3",
            "6.8.3-not-monotone",
            "6.8.3-unrecorded",
            "6.8.3-no-rho-w-point",
        ],
    )
    def test_a_phase3_calibration_failure_blocks(
        self, verdict_dir: Path, config_path: Path, name: str, envelope_fn: Any, needle: str
    ) -> None:
        """A Test-A arm failure had demoted only the rejection outcomes, leaving 2, 8 and 11 on
        the same failed Test A (review K1); §6.8.3 read the legacy sweep (K6)."""
        _write(verdict_dir / name, envelope_fn())
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert any(needle in r for r in _blockings(verdict)), _blockings(verdict)

    @pytest.mark.parametrize(
        ("control_id", "name"),
        [
            (PSEUDORANDOM_CONTROL_ID, "pseudorandom.json"),
            (SHUFFLED_EVENT_CONTROL_ID, "shuffled_event.json"),
        ],
    )
    def test_a_missing_null_control_blocks_and_demotes_through_its_phase5_key(
        self, verdict_dir: Path, config_path: Path, control_id: str, name: str
    ) -> None:
        """Both routes survive the split-level verdict (2026-11-30): the Test-A arm's absence
        blocks, and the Phase-5 arm's demotes 1, 4, 6 and 8 as missing, not as failed."""
        (verdict_dir / name).unlink()
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert any(control_id in r and "missing" in r for r in _blockings(verdict))
        assert _demoted_by(verdict, f"{control_id} verdict missing") == {1, 4, 6, 8}
        assert _demoted_by(verdict, f"{control_id} Phase-5 arm failed") == set()

    @pytest.mark.parametrize("name", ["pseudorandom.json", "shuffled_event.json", "event_set.json"])
    def test_a_missing_phase3_calibration_blocks(
        self, verdict_dir: Path, config_path: Path, name: str
    ) -> None:
        (verdict_dir / name).unlink()
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert any("missing" in r for r in _blockings(verdict))


# ---------------------------------------------------------------------------
# Pass-through gates: lock-in still allowed; specific outcomes demoted (§10's map)
# ---------------------------------------------------------------------------


def _demoted_by(verdict: LockInVerdict, needle: str) -> set[int]:
    """The outcomes some reason naming ``needle`` makes unreachable."""
    return {
        o
        for o, reasons in verdict.unreachable_outcomes.items()
        if any(needle in r for r in reasons)
    }


class TestPassThroughGates:
    """Each row of §10's map (amendment 2026-09-25, fourth entry), demoting exactly its set."""

    @pytest.mark.parametrize(
        ("name", "envelope_fn", "needle", "expected"),
        [
            (
                "xor_ablation.json",
                lambda: _envelope(XOR_ABLATION_CONTROL_ID, _xor_ablation_result(passed=False)),
                XOR_ABLATION_CONTROL_ID,
                {1, 4, 6, 12},
            ),
            (
                "pseudorandom.json",
                lambda: _envelope(
                    PSEUDORANDOM_CONTROL_ID,
                    _uniformity_result(PSEUDORANDOM_CONTROL_ID, phase5_passed=False),
                ),
                "phase5_passed=False",
                {1, 4, 6, 8},
            ),
            (
                # §6.8.2's half of the row was exercised by no test (review C7, mutant M1).
                "shuffled_event.json",
                lambda: _envelope(
                    SHUFFLED_EVENT_CONTROL_ID,
                    _uniformity_result(SHUFFLED_EVENT_CONTROL_ID, phase5_passed=False),
                ),
                "phase5_passed=False",
                {1, 4, 6, 8},
            ),
            (
                # The Phase-5 arm's rate conjunct alone: the central reading's stream has an excess
                # below 0.05 while every K–S passes (amendment 2026-11-26, fourth entry).
                "pseudorandom.json",
                lambda: _envelope(
                    PSEUDORANDOM_CONTROL_ID,
                    _uniformity_result(
                        PSEUDORANDOM_CONTROL_ID, phase5_passed=False, phase5_stream="p5_central_p"
                    ),
                ),
                "phase5_passed=False",
                {1, 4, 6, 8},
            ),
            (
                "shuffled_event.json",
                lambda: _envelope(
                    SHUFFLED_EVENT_CONTROL_ID,
                    _uniformity_result(
                        SHUFFLED_EVENT_CONTROL_ID, phase5_passed=False, phase5_stream="p5_central_p"
                    ),
                ),
                "phase5_passed=False",
                {1, 4, 6, 8},
            ),
            (
                # §6.8(v): a harness that never rejected measured nothing, and demotes 8 (amendment
                # 2026-09-25, sixth entry). It was refused, while a missing verdict warned (C1).
                "outcome8_set.json",
                lambda: _envelope(OUTCOME8_SET_CONTROL_ID, _outcome8_set_result(profile="dead")),
                "never rejected",
                {8},
            ),
            (
                # 0.30 at ρ_w, 0.85 at every point above it: it passed while the arm read "anywhere on the
                # curve" (review finding I5; amendment 2026-09-25, eighth entry).
                "event_set.json",
                lambda: _envelope(
                    EVENT_SET_CONTROL_ID, _event_set_result(phase5_powers=(0.1, 0.3, 0.85))
                ),
                "Phase-5 power at rho_w",
                {1, 4, 6},
            ),
            (
                "event_set.json",
                lambda: _envelope(
                    EVENT_SET_CONTROL_ID, _event_set_result(phase5_powers=(0.3, 0.9, 0.8))
                ),
                "Phase-5 power is not monotone",
                {1, 4, 6},
            ),
            (
                "phase4_enrichment_control.json",
                lambda: _envelope(
                    PHASE4_ENRICHMENT_CONTROL_ID, _phase4_enrichment_result(type_i_passed=False)
                ),
                "§6.8.5(a) Type-I failed",
                {1, 4, 5, 13},
            ),
        ],
        ids=[
            "6.8.4",
            "6.8.1-phase5",
            "6.8.2-phase5",
            "6.8.1-phase5-rate",
            "6.8.2-phase5-rate",
            "6.8(v)-dead",
            "6.8.3-phase5-short-at-rho-w",
            "6.8.3-phase5-falls",
            "6.8.5a",
        ],
    )
    def test_a_failure_demotes_exactly_its_set(
        self,
        verdict_dir: Path,
        config_path: Path,
        name: str,
        envelope_fn: Any,
        needle: str,
        expected: set[int],
    ) -> None:
        _write(verdict_dir / name, envelope_fn())
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        assert _refusals(verdict) == [] and _blockings(verdict) == []
        assert _demoted_by(verdict, needle) == expected
        for outcome in sorted(expected):
            assert any(f"outcome {outcome} " in w and "demoted" in w for w in _warnings(verdict))

    @pytest.mark.parametrize(
        ("name", "needle", "expected"),
        [
            ("xor_ablation.json", XOR_ABLATION_CONTROL_ID, {1, 4, 6, 12}),
            # These two only warned, so deleting a failed verdict improved the result (review C1;
            # amendment 2026-09-25, sixth entry).
            ("outcome8_set.json", OUTCOME8_SET_CONTROL_ID, {8}),
            ("phase4_enrichment_control.json", PHASE4_ENRICHMENT_CONTROL_ID, {1, 4, 5, 13}),
        ],
    )
    def test_a_missing_verdict_demotes_its_set(
        self, verdict_dir: Path, config_path: Path, name: str, needle: str, expected: set[int]
    ) -> None:
        (verdict_dir / name).unlink()
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        assert _demoted_by(verdict, needle) == expected
        for outcome in expected:
            reasons = [r for r in verdict.unreachable_outcomes[outcome] if needle in r]
            assert reasons and all("verdict missing" in r for r in reasons)

    @pytest.mark.parametrize(
        ("name", "failed"),
        [
            (
                "pseudorandom.json",
                lambda: _envelope(
                    PSEUDORANDOM_CONTROL_ID,
                    _uniformity_result(PSEUDORANDOM_CONTROL_ID, passed=False, phase5_passed=False),
                ),
            ),
            (
                "shuffled_event.json",
                lambda: _envelope(
                    SHUFFLED_EVENT_CONTROL_ID,
                    _uniformity_result(
                        SHUFFLED_EVENT_CONTROL_ID, passed=False, phase5_passed=False
                    ),
                ),
            ),
            (
                "event_set.json",
                lambda: _envelope(
                    EVENT_SET_CONTROL_ID,
                    _event_set_result(phase5_powers=(0.1, 0.3, 0.85)),
                ),
            ),
            (
                "xor_ablation.json",
                lambda: _envelope(XOR_ABLATION_CONTROL_ID, _xor_ablation_result(passed=False)),
            ),
            (
                "outcome8_set.json",
                lambda: _envelope(OUTCOME8_SET_CONTROL_ID, _outcome8_set_result(profile="dead")),
            ),
            (
                "phase4_enrichment_control.json",
                lambda: _envelope(
                    PHASE4_ENRICHMENT_CONTROL_ID, _phase4_enrichment_result(type_i_passed=False)
                ),
            ),
        ],
    )
    def test_a_missing_verdict_never_scores_better_than_a_failed_one(
        self, verdict_dir: Path, config_path: Path, name: str, failed: Any
    ) -> None:
        """Deleting a failed verdict must not permit a lock-in or restore an outcome (review C1).

        A dead §6.8(v) harness refused lock-in and a missing one only warned; a failed §6.8.5(a)
        demoted five outcomes and a missing one only warned.
        """
        _write(verdict_dir / name, failed())
        with_failure = aggregate_verdicts(verdict_dir, config_path)
        (verdict_dir / name).unlink()
        without = aggregate_verdicts(verdict_dir, config_path)
        assert without.lock_in_permitted <= with_failure.lock_in_permitted
        assert set(without.reachable_outcomes) <= set(with_failure.reachable_outcomes)

    def test_a_passing_generator_iii_leaves_6_reachable(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """6 was demoted unconditionally while the (iii) runner was the owed K4 build."""
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert _demoted_by(verdict, "generator (iii)") == set()
        assert verdict.reachable_outcomes.get(6) is True


class TestThePhaseDemotions:
    """§10's first bullet: "A row demotes a phase only where the failed control is that phase's own
    Type-I calibration: the Phase-5 arms of §6.8.1 and §6.8.2 demote Phase 5 to exploratory
    supplementary analysis, and §6.8.5(a) does the same for Phase 4." Oracle: that sentence, read
    with the missing-is-failed rule (amendment 2026-09-25, sixth entry) for a missing §6.8.5 verdict;
    every other row demotes its outcomes and no phase. Driven through ``aggregate_verdicts`` on the
    all-pass directory with one verdict changed."""

    P5_1 = PSEUDORANDOM_CONTROL_ID + ".phase5"
    P5_2 = SHUFFLED_EVENT_CONTROL_ID + ".phase5"
    P4 = PHASE4_ENRICHMENT_CONTROL_ID + ".type_i"

    @pytest.mark.parametrize(
        ("name", "envelope_fn", "expected"),
        [
            (
                "pseudorandom.json",
                lambda: _envelope(
                    PSEUDORANDOM_CONTROL_ID,
                    _uniformity_result(PSEUDORANDOM_CONTROL_ID, phase5_passed=False),
                ),
                {"Phase 5": (PSEUDORANDOM_CONTROL_ID + ".phase5",)},
            ),
            (
                "shuffled_event.json",
                lambda: _envelope(
                    SHUFFLED_EVENT_CONTROL_ID,
                    _uniformity_result(SHUFFLED_EVENT_CONTROL_ID, phase5_passed=False),
                ),
                {"Phase 5": (SHUFFLED_EVENT_CONTROL_ID + ".phase5",)},
            ),
            (
                "phase4_enrichment_control.json",
                lambda: _envelope(
                    PHASE4_ENRICHMENT_CONTROL_ID, _phase4_enrichment_result(type_i_passed=False)
                ),
                {"Phase 4": (PHASE4_ENRICHMENT_CONTROL_ID + ".type_i",)},
            ),
            (
                "phase4_enrichment_control.json",
                None,
                {"Phase 4": (PHASE4_ENRICHMENT_CONTROL_ID + ".type_i",)},
            ),
            (
                "xor_ablation.json",
                lambda: _envelope(XOR_ABLATION_CONTROL_ID, _xor_ablation_result(passed=False)),
                {},
            ),
            (
                # §6.8.3's Phase-5 arm is a power calibration, not Phase 5's Type-I.
                "event_set.json",
                lambda: _envelope(
                    EVENT_SET_CONTROL_ID, _event_set_result(phase5_powers=(0.1, 0.3, 0.85))
                ),
                {},
            ),
        ],
        ids=["6.8.1-phase5", "6.8.2-phase5", "6.8.5a", "6.8.5-missing", "6.8.4", "6.8.3-phase5"],
    )
    def test_a_row_demotes_its_phase_only_where_it_is_the_phase_s_type_i(
        self,
        verdict_dir: Path,
        config_path: Path,
        name: str,
        envelope_fn: Any,
        expected: dict[str, tuple[str, ...]],
    ) -> None:
        if envelope_fn is None:
            (verdict_dir / name).unlink()
        else:
            _write(verdict_dir / name, envelope_fn())
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        assert verdict.demoted_phases == expected
        assert set(verdict.demoted_phase_reasons) == set(expected)
        phase_warnings = [w for w in _warnings(verdict) if "supplementary analysis —" in w]
        assert len(phase_warnings) == len(expected)
        for phase, keys in expected.items():
            # The row's outcomes are demoted by the same key, with the same reason.
            (key,) = keys
            (reason,) = verdict.demoted_phase_reasons[phase]
            outcomes = {o for o, by in verdict.demoted_by.items() if key in by}
            assert outcomes == set(_OUTCOMES_DEPENDING_ON[key]) and outcomes
            assert all(reason in verdict.unreachable_outcomes[o] for o in outcomes)
            (warning,) = phase_warnings
            assert warning.startswith(f"WARNING: {phase} demoted") and reason in warning
            assert ("Phases 3 and 5" in warning) is (phase == "Phase 4")

    def test_both_phase_5_arms_failing_name_both_in_the_gate_s_order(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        for name, control in (
            ("pseudorandom.json", PSEUDORANDOM_CONTROL_ID),
            ("shuffled_event.json", SHUFFLED_EVENT_CONTROL_ID),
        ):
            _write(
                verdict_dir / name,
                _envelope(control, _uniformity_result(control, phase5_passed=False)),
            )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.demoted_phases == {"Phase 5": (self.P5_1, self.P5_2)}
        assert len(verdict.demoted_phase_reasons["Phase 5"]) == 2

    def test_a_clean_run_demotes_no_phase(self, verdict_dir: Path, config_path: Path) -> None:
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert (verdict.demoted_phases, verdict.demoted_phase_reasons) == ({}, {})
        assert not any("supplementary analysis —" in w for w in _warnings(verdict))

    def test_the_map_is_section_10_s_three_rows(self) -> None:
        """Oracle: §10's first bullet, which names three rows and two phases."""
        assert aggregator.PHASES_DEMOTED_BY == {
            self.P5_1: "Phase 5",
            self.P5_2: "Phase 5",
            self.P4: "Phase 4",
        }


class TestTheGeneratorBatteries:
    """§6.8 item 3's (iii) and (iv) at set level through the real gate (the K4 build).

    Oracle: the owner's decisions of 2026-09-27 (amendment 2026-09-27, third entry), cell by cell.
    For (iii), Phase 5 above its 0.10 bar, a Test A that never saw (iii), an unreadable curve or a
    missing verdict demotes {1, 4, 6}, and either curve not monotone demotes 6. For (iv), every
    finding is reported and demotes nothing. Lock-in proceeds in every cell.
    """

    _SEPARATION = GENERATOR_III_CONTROL_ID
    _MONOTONE = GENERATOR_III_CONTROL_ID + ".monotone"

    @pytest.mark.parametrize(
        ("profile", "separation", "monotone"),
        [
            ("pass", set(), set()),
            ("on_bar", set(), set()),
            ("over_bar", {1, 4, 6}, set()),
            ("a_not_monotone", set(), {6}),
            ("p5_not_monotone", set(), {6}),
            ("dead", {1, 4, 6}, set()),
            ("reaches_target", set(), set()),
            ("short_of_target", {1, 4, 6}, set()),
            ("all_fail", {1, 4, 6}, {6}),
        ],
    )
    def test_each_cell_of_iii(
        self,
        verdict_dir: Path,
        config_path: Path,
        profile: str,
        separation: set[int],
        monotone: set[int],
    ) -> None:
        _write(
            verdict_dir / "generator_iii.json",
            _envelope(GENERATOR_III_CONTROL_ID, _generator_result("iii", profile=profile)),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        by_key = {
            key: {o for o, keys in verdict.demoted_by.items() if key in keys}
            for key in (self._SEPARATION, self._MONOTONE)
        }
        assert by_key == {self._SEPARATION: separation, self._MONOTONE: monotone}

    @pytest.mark.parametrize(
        ("positive", "separation"),
        [
            (720 / 900, set()),
            (719 / 900, {1, 4, 6}),
            (0.0, {1, 4, 6}),
            ("off_rho", {1, 4, 6}),
            ("on_iii", {1, 4, 6}),
            ("under_floor", {1, 4, 6}),
            # Linear LB carried item (chunk 4): no recorded count raised a TypeError under a
            # dropped ``n is None``, and a second point was credited under ``len(points) < 1``.
            ("no_count", {1, 4, 6}),
            ("no_points", {1, 4, 6}),
            ("two_points", {1, 4, 6}),
            # §6.8 reconciliation V2 (2026-10-07): "at the same count" as the curve. Above the
            # floor at another count passed, since only the floor was read.
            ("other_count", {1, 4, 6}),
        ],
    )
    def test_iii_reads_phase5_live_off_its_positive_control(
        self, verdict_dir: Path, config_path: Path, positive: Any, separation: set[int]
    ) -> None:
        """I4 (amendment 2026-09-28, fourth entry): a Phase 5 that never rejects passed the bar.

        Oracle: §6.8 item 3 as amended — Phase 5 reaching 0.80 on generator (ii) at ρ_w, in the
        same run, at the curve's count and at least (iii)'s floor, shows it live; anything else is
        not shown live, including a control recorded at another ρ, on (iii)'s own draws, under the
        floor or at another count, each of which could pass where the registered one fails. The "pass" profile's Phase 5 is null on (iii),
        so 0.0 here is the dead Phase 5 itself.
        """
        d = _generator_result("iii", positive_power=0.9 if isinstance(positive, str) else positive)
        control = d["phase5_positive_control"]
        if positive == "off_rho":
            control["points"][0]["rho"] = 3 * _RHO_W
        elif positive == "on_iii":
            control["config_echo"]["injection"] = "variance_inflation"
        elif positive == "under_floor":
            control["points"][0]["n_replicates"] = 899
        elif positive == "no_count":
            del control["config_echo"]["n_replicates"]
        elif positive == "no_points":
            control["points"] = []
        elif positive == "two_points":
            control["points"] = [control["points"][0], {**control["points"][0], "rho": 3 * _RHO_W}]
        elif positive == "other_count":
            control["config_echo"]["n_replicates"] = 1_000
            control["points"][0]["n_replicates"] = 1_000
        _write(verdict_dir / "generator_iii.json", _envelope(GENERATOR_III_CONTROL_ID, d))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        assert {o for o, keys in verdict.demoted_by.items() if self._SEPARATION in keys} == (
            separation
        )

    def test_a_iii_record_without_its_positive_control_is_refused(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """A record from before I4 lacks the registered sub-result: the audit refuses its geometry.

        It never scores better than a failed control: the separation is demoted too.
        """
        d = _generator_result("iii", positive_power=None)
        _write(verdict_dir / "generator_iii.json", _envelope(GENERATOR_III_CONTROL_ID, d))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert any("phase5_positive_control" in r for r in _refusals(verdict))
        assert {o for o, keys in verdict.demoted_by.items() if self._SEPARATION in keys} == {
            1,
            4,
            6,
        }

    def test_a_missing_iii_verdict_scores_as_a_failed_separation(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        (verdict_dir / "generator_iii.json").unlink()
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted
        assert {o for o, keys in verdict.demoted_by.items() if self._SEPARATION in keys} == {
            1,
            4,
            6,
        }

    def test_an_unreadable_iii_curve_demotes_the_separation_set(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        result = _generator_result("iii")
        del result["curve"]["points"][3]["phase5_joint_power"]
        _write(verdict_dir / "generator_iii.json", _envelope(GENERATOR_III_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert {o for o, keys in verdict.demoted_by.items() if self._SEPARATION in keys} == {
            1,
            4,
            6,
        }

    @pytest.mark.parametrize("where", ["curve", "positive control"])
    def test_a_recorded_power_above_one_demotes_the_separation_set(
        self, verdict_dir: Path, config_path: Path, where: str
    ) -> None:
        """A power of 1.7 is no power, so the curve cannot be read: the gate demotes as for any
        curve it cannot read, and does not raise. Until 2026-12-15 it passed for one that reaches
        the target. Mirror: the same record with that power at 1.0 demotes nothing."""
        for power, demoted in ((1.0, set[int]()), (1.7, {1, 4, 6})):
            result = _generator_result("iii")
            if where == "curve":
                result["curve"]["points"][-1]["test_a_power"] = power
            else:
                result["phase5_positive_control"]["points"][0]["phase5_joint_power"] = power
            _write(verdict_dir / "generator_iii.json", _envelope(GENERATOR_III_CONTROL_ID, result))
            verdict = aggregate_verdicts(verdict_dir, config_path)
            assert {o for o, keys in verdict.demoted_by.items() if self._SEPARATION in keys} == (
                demoted
            )

    @pytest.mark.parametrize(
        ("profile", "stored"),
        [
            ("over_bar", {"separation_passed": True, "phase5_max_power": 0.04}),
            ("dead", {"harness_informative": True}),
            ("a_not_monotone", {"test_a_monotonic": True}),
        ],
    )
    def test_the_stored_flags_are_reports(
        self, verdict_dir: Path, config_path: Path, profile: str, stored: dict[str, Any]
    ) -> None:
        """The gate re-derives the flags from the curve; a stored flag that disagrees changes nothing."""
        result = {**_generator_result("iii", profile=profile), **stored}
        _write(verdict_dir / "generator_iii.json", _envelope(GENERATOR_III_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(
            key.startswith(GENERATOR_III_CONTROL_ID)
            for keys in verdict.demoted_by.values()
            for key in keys
        )

    @pytest.mark.parametrize(
        ("profile", "fragment"),
        [
            ("a_not_monotone", "not monotone"),
            ("dead", "measured nothing"),
            ("p5_detects", "M_b joint detects (iv)"),
            (None, "is missing"),
        ],
    )
    def test_iv_findings_are_reported_and_demote_nothing(
        self, verdict_dir: Path, config_path: Path, profile: str | None, fragment: str
    ) -> None:
        baseline = aggregate_verdicts(verdict_dir, config_path)
        if profile is None:
            (verdict_dir / "generator_iv.json").unlink()
        else:
            _write(
                verdict_dir / "generator_iv.json",
                _envelope(GENERATOR_IV_CONTROL_ID, _generator_result("iv", profile=profile)),
            )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted
        assert verdict.reachable_outcomes == baseline.reachable_outcomes
        (finding,) = [w for w in _warnings(verdict) if GENERATOR_IV_CONTROL_ID in w]
        assert fragment in finding
        # The clean (iv) verdict reports only D⁽²⁾'s reading (S4), none of these findings.
        (clean,) = [w for w in _warnings(baseline) if GENERATOR_IV_CONTROL_ID in w]
        assert fragment not in clean and "D⁽²⁾ does not detect (iv)" in clean

    def test_phase5_detecting_iv_is_reported_with_d2_beside_it(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """K1 (2026-09-28): the gate was silent when Phase 5 detected (iv) at power 1.0."""
        _write(
            verdict_dir / "generator_iv.json",
            _envelope(GENERATOR_IV_CONTROL_ID, _generator_result("iv", profile="p5_detects")),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        (finding,) = [w for w in _warnings(verdict) if GENERATOR_IV_CONTROL_ID in w]
        assert "M_b joint detects (iv)" in finding and "power by magnitude" in finding

    @pytest.mark.parametrize(
        ("d2_power", "reading"),
        [(0.0, "D⁽²⁾ does not detect (iv)"), (0.9, "D⁽²⁾ detects (iv)")],
    )
    def test_d2_is_reported_on_every_iv_verdict(
        self, verdict_dir: Path, config_path: Path, d2_power: float, reading: str
    ) -> None:
        """S4 (amendment 2026-09-28, sixth entry): D⁽²⁾'s (iv) calibration was reported only
        beside an M_b detection, so the case §6.7 expects — M_b null — left no record.

        Oracle: the owner's decision — every readable (iv) verdict reports D⁽²⁾'s power by
        magnitude and whether it detects (iv), by the harness's own significance reading.
        """
        d = _generator_result("iv")
        for point in d["curve"]["points"]:
            point["phase5_d2_power"] = d2_power
        _write(verdict_dir / "generator_iv.json", _envelope(GENERATOR_IV_CONTROL_ID, d))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted
        (finding,) = [w for w in _warnings(verdict) if GENERATOR_IV_CONTROL_ID in w]
        assert reading in finding and "M_b joint detects" not in finding

    @pytest.mark.parametrize("gap", ["with_d2", "one_point"])
    def test_a_iv_verdict_without_d2_is_refused(
        self, verdict_dir: Path, config_path: Path, gap: str
    ) -> None:
        """S4: a (iv) verdict that never ran D⁽²⁾ passed, its powers printed as measured."""
        d = _generator_result("iv")
        if gap == "with_d2":
            # The echoes alone say D⁽²⁾ did not run; the powers are left in place, so only the
            # audited key can refuse this record.
            d["config_echo"]["with_d2"] = False
            d["curve"]["config_echo"]["with_d2"] = False
        else:
            d["curve"]["points"][3]["phase5_d2_power"] = None
        _write(verdict_dir / "generator_iv.json", _envelope(GENERATOR_IV_CONTROL_ID, d))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert any("D⁽²⁾" in r or "with_d2" in r for r in _refusals(verdict)), _refusals(verdict)

    def test_each_set_level_verdict_is_audited_for_its_generator(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """S1: only (iii)'s and (iv)'s generators were audited.

        Oracle: the registered generators — (ii) for the event-set curves and Phase-5 floor, (v)
        for the §6.8(v) control. Each wrong one is refused on its own.
        """
        event_set = _event_set_result()
        for name in ("pass1_curve", "final_curve", "phase5_floor"):
            event_set[name]["config_echo"]["injection"] = "variance_inflation"
        outcome8 = _outcome8_set_result()
        outcome8["config_echo"]["injection"] = "inter_egg_correlation"
        for name in ("curve", "dual_c1"):
            outcome8[name]["config_echo"]["injection"] = "inter_egg_correlation"
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, event_set))
        _write(verdict_dir / "outcome8_set.json", _envelope(OUTCOME8_SET_CONTROL_ID, outcome8))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        refusals = _refusals(verdict)
        for key in (
            f"{EVENT_SET_CONTROL_ID}.pass1_curve.injection",
            f"{EVENT_SET_CONTROL_ID}.final_curve.injection",
            f"{EVENT_SET_CONTROL_ID}.phase5_floor.injection",
            f"{OUTCOME8_SET_CONTROL_ID}.injection",
            f"{OUTCOME8_SET_CONTROL_ID}.curve.injection",
            f"{OUTCOME8_SET_CONTROL_ID}.dual_c1.injection",
        ):
            assert any(f"{key}: expected" in r for r in refusals), (key, refusals)
        assert not verdict.lock_in_permitted

    @pytest.mark.parametrize("fold", ["n_outer_folds", "n_inner_folds"])
    def test_each_fold_is_audited_on_its_own(
        self, verdict_dir: Path, config_path: Path, fold: str
    ) -> None:
        """V6's sibling, V5 (chunk 4): the case below moves both folds and asserts one.

        Oracle: Appendix A's nested 5 × 5, each number moved alone with the other held at 5. An
        extraction reading the wrong field for one fold passed, and so did a floor at 5 × 2.
        """
        e = _event_set_result()
        e["testc_floor"]["config_echo"][fold] = 2
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, e))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(f"testc_floor.{fold}:" in r for r in _refusals(verdict)), _refusals(verdict)

    @pytest.mark.parametrize("change", ["positive_alpha", "testc_folds"])
    def test_the_echoed_alpha_and_folds_are_audited(
        self, verdict_dir: Path, config_path: Path, change: str
    ) -> None:
        """S3: (iii)'s positive control at α 0.5, or a Test-C floor at 2 × 2, passed.

        Oracle: the registered α 0.05 and Appendix A's nested 5 × 5 (§6.3).
        """
        if change == "positive_alpha":
            d = _generator_result("iii")
            d["phase5_positive_control"]["alpha"] = 0.5
            _write(verdict_dir / "generator_iii.json", _envelope(GENERATOR_III_CONTROL_ID, d))
            expected = "phase5_positive_control.alpha"
        else:
            e = _event_set_result()
            e["testc_floor"]["config_echo"].update(n_outer_folds=2, n_inner_folds=2)
            _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, e))
            expected = "testc_floor.n_outer_folds"
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert any(expected in r for r in _refusals(verdict)), _refusals(verdict)

    @pytest.mark.parametrize(
        ("generator", "changes"),
        [
            ("iii", {"config_echo.grid": [g * 1.01 for g in _GEN_GRID["iii"]]}),
            ("iii", {"curve.points.3.rho": 1.5}),
            ("iv", {"curve.config_echo.grid": _GEN_GRID["iv"][:-1]}),
            ("iii", {"config_echo.phase5_null_bar": 0.2}),
            ("iv", {"config_echo.phase5_null_bar": 0.1}),
            ("iv", {"config_echo.injection": "variance_inflation"}),
            ("iii", {"curve.config_echo.injection": "shared_volatility"}),
            ("iv", {"config_echo.generator": "iii"}),
            ("iv", {"config_echo.c_phi": 1.0}),
            ("iii", {"curve.c_phi": 1.0}),
            # The positive control's c seeds its draws (LB1, chunk 4, linear; 2026-09-30, third).
            ("iii", {"phase5_positive_control.c_phi": 1.0}),
            ("iii", {"config_echo.n_replicates": 899}),
            ("iv", {"curve.points.0.n_replicates": 799}),
            ("iii", {"curve.B": 199}),
            ("iv", {"config_echo.sub_window_tau": None}),
            ("iii", {"curve.config_echo.monotonic_tolerance": 0.1}),
        ],
    )
    def test_a_run_off_the_registered_configuration_is_refused(
        self, verdict_dir: Path, config_path: Path, generator: str, changes: dict[str, Any]
    ) -> None:
        result = _set_paths(_generator_result(generator), changes)
        _write(verdict_dir / f"generator_{generator}.json", _envelope(_GEN_ID[generator], result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert any(_GEN_ID[generator] in r for r in _refusals(verdict)), _refusals(verdict)


class TestGeneratorIMonotone:
    """§6.8 item 3's "power monotone in each generator's magnitude", read for (i) at lock-in.

    Built 2026-12-05 (``s1-synthetic-injection-monotone-each-generator``): (i) had no set-level
    curve and nothing read its monotonicity. Oracle: §10's map, "§6.8.3 generators (i) and (iv) |
    none: (i) is a reference" (amendment 2026-09-25, fourth entry), so a failure is acted on as
    (iv)'s are: a reported finding in the lock-in record that demotes nothing and refuses nothing,
    beside a missing verdict, an unreadable curve and a dead harness, any of which would leave the
    monotone requirement unread. The registered step allowance is 0.05, exact on the counts.
    """

    @pytest.mark.parametrize(
        ("profile", "fragment"),
        [
            ("a_not_monotone", "Test A power not monotone in the magnitude"),
            ("p5_not_monotone", "Phase 5 power not monotone in the magnitude"),
            ("dead", "measured nothing"),
            ("p5_detects", "M_b joint detects (i)"),
            (None, "is missing"),
            ("unreadable", "does not record Test-A and Phase-5 power"),
        ],
    )
    def test_each_finding_is_reported_and_demotes_nothing(
        self, verdict_dir: Path, config_path: Path, profile: str | None, fragment: str
    ) -> None:
        baseline = aggregate_verdicts(verdict_dir, config_path)
        if profile is None:
            (verdict_dir / "generator_i.json").unlink()
        else:
            d = _generator_result("i", profile="pass" if profile == "unreadable" else profile)
            if profile == "unreadable":
                d["curve"]["points"][4]["phase5_joint_power"] = None
            _write(verdict_dir / "generator_i.json", _envelope(GENERATOR_I_CONTROL_ID, d))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        assert verdict.reachable_outcomes == baseline.reachable_outcomes
        assert verdict.demoted_by == baseline.demoted_by
        assert not any(
            GENERATOR_I_CONTROL_ID in key for keys in verdict.demoted_by.values() for key in keys
        )
        (finding,) = [w for w in _warnings(verdict) if GENERATOR_I_CONTROL_ID in w]
        assert fragment in finding and "demoting nothing" in finding, finding
        assert not any(GENERATOR_I_CONTROL_ID in w for w in _warnings(baseline))

    @pytest.mark.parametrize("profile", ["pass", "a_on_allowance"])
    def test_a_monotone_live_curve_adds_nothing(
        self, verdict_dir: Path, config_path: Path, profile: str
    ) -> None:
        """A step of exactly 40/800 is within the 0.05 allowance, as §6.8 item 3 registers it."""
        _write(
            verdict_dir / "generator_i.json",
            _envelope(GENERATOR_I_CONTROL_ID, _generator_result("i", profile=profile)),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted
        assert not any(GENERATOR_I_CONTROL_ID in w for w in _warnings(verdict))

    def test_the_gate_reads_the_curve_not_the_stored_flags(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """A record claiming both curves monotone over a curve that steps down is reported.

        Oracle: the gate re-derives the flags from ``curve.points`` (``_generator_battery_flags``),
        as it does for (iii), (iv) and §6.8(v); the stored flags are reports.
        """
        d = _generator_result("i", profile="a_not_monotone")
        d.update(test_a_monotonic=True, phase5_monotonic=True)
        _write(verdict_dir / "generator_i.json", _envelope(GENERATOR_I_CONTROL_ID, d))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        (finding,) = [w for w in _warnings(verdict) if GENERATOR_I_CONTROL_ID in w]
        assert "Test A power not monotone" in finding

    def test_both_curves_failing_name_both(self, verdict_dir: Path, config_path: Path) -> None:
        d = _generator_result("i", profile="a_not_monotone")
        for point, p5 in zip(
            d["curve"]["points"], _GEN_PROFILES["i"]["p5_not_monotone"][1], strict=True
        ):
            point["phase5_joint_power"] = p5
        _write(verdict_dir / "generator_i.json", _envelope(GENERATOR_I_CONTROL_ID, d))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        (finding,) = [w for w in _warnings(verdict) if GENERATOR_I_CONTROL_ID in w]
        assert "Test A and Phase 5 power not monotone" in finding

    @pytest.mark.parametrize(
        "changes",
        [
            {"config_echo.grid": [g * 1.01 for g in _GEN_GRID["i"]]},
            {"curve.points.3.rho": 1e-3},
            {"config_echo.injection": "inter_egg_correlation"},
            {"curve.config_echo.injection": "variance_inflation"},
            {"config_echo.generator": "iv"},
            {"config_echo.c_phi": 1.0},
            {"curve.c_phi": 1.0},
            {"config_echo.n_replicates": 799},
            {"curve.points.0.n_replicates": 799},
            {"config_echo.phase5_null_bar": 0.1},
            {"config_echo.with_d2": True},
            {"curve.config_echo.monotonic_tolerance": 0.1},
            {"config_echo.m_events": 450},
        ],
    )
    def test_a_run_off_the_built_configuration_is_refused(
        self, verdict_dir: Path, config_path: Path, changes: dict[str, Any]
    ) -> None:
        """The (i) verdict is held to the geometry, generator, grid, c and floor it was built for.

        Oracle: the battery's registered rows (§6.8.7's geometry at M = 467, the §9.1 c, the 800
        floor from the 0.05 step allowance) and (i)'s built grid and injection, each moved alone.
        A run on another grid or generator would read another curve's monotonicity as (i)'s.
        """
        result = _set_paths(_generator_result("i"), changes)
        _write(verdict_dir / "generator_i.json", _envelope(GENERATOR_I_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert any(GENERATOR_I_CONTROL_ID in r for r in _refusals(verdict)), _refusals(verdict)

    def test_the_real_writers_file_is_read_under_its_id(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """A verdict the real runner and writer produce, at a tiny geometry, reaches the reader.

        Oracle: the control id. The tiny geometry is refused by the audit, so this reads only that
        the writer files (i) under the id the reader looks up: a writer filing it under another id
        leaves the (i) verdict "missing" (or two verdicts under one id, refused).
        """
        from gcpsig.controls.runners.event_set_calibration import (
            run_generator_battery,
            write_generator_battery_verdict,
        )

        result = run_generator_battery(
            generator="i", c_phi=0.5, grid=(0.05, 0.5), n_replicates=2, seed=17, n_workers=1,
            **_TINY,
        )  # fmt: skip
        path = verdict_dir / "generator_i.json"
        path.unlink()
        write_generator_battery_verdict(result, path, git_commit="0" * 40)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert GENERATOR_I_CONTROL_ID in verdict.verdicts
        assert not any(
            GENERATOR_I_CONTROL_ID in w and "is missing" in w for w in _warnings(verdict)
        )


def _set_paths(result: dict[str, Any], changes: Mapping[str, Any]) -> dict[str, Any]:
    """Apply dotted-path changes, e.g. ``{"selection.B": 100, "curve.points.0.rho": 1.0}``."""
    for path, value in changes.items():
        *parents, leaf = path.split(".")
        node: Any = result
        for key in parents:
            node = node[int(key)] if isinstance(node, list) else node[key]
        node[leaf] = value
    return result


def _mutated_event_set(**changes: Any) -> dict[str, Any]:
    """The passing event-set verdict with dotted-path ``changes``."""
    return _set_paths(_event_set_result(), changes)


def _mutated_outcome8_set(**changes: Any) -> dict[str, Any]:
    """The passing set-level §6.8(v) verdict with dotted-path ``changes``."""
    return _set_paths(_outcome8_set_result(), changes)


class TestReplicateFloors:
    """The resolution rule's floors (amendment 2026-09-25, eighth entry; review finding I1).

    No count but §6.8.1's and §6.8.2's was read: a §9.1 selection at one replicate was accepted,
    and every producer defaulted it to the 200 at which a recorded run had selected the wrong c.
    Each floor is checked one below and at the floor.
    """

    @pytest.mark.parametrize(
        ("name", "control_id", "build", "floor", "needle"),
        [
            ("event_set.json", EVENT_SET_CONTROL_ID,
             lambda n: _mutated_event_set(**{"selection.n_replicates": n}), _SELECTION_N,
             "the §9.1 selection ran"),
            ("event_set.json", EVENT_SET_CONTROL_ID,
             lambda n: _mutated_event_set(**{"final_curve.points.1.n_replicates": n}), _CURVE_N,
             "its final_curve ran"),
            ("event_set.json", EVENT_SET_CONTROL_ID,
             lambda n: _mutated_event_set(**{"pass1_curve.config_echo.n_replicates": n}),
             _CURVE_N, "its pass1_curve ran"),
            ("outcome8_set.json", OUTCOME8_SET_CONTROL_ID,
             lambda n: _mutated_outcome8_set(**{"config_echo.n_replicates": n}), _O8_N,
             "the control ran"),
            ("outcome8_set.json", OUTCOME8_SET_CONTROL_ID,
             lambda n: _mutated_outcome8_set(**{"dual_c1.points.0.n_replicates": n}), _O8_N,
             "its dual_c1 ran"),
            ("outcome8_set.json", OUTCOME8_SET_CONTROL_ID,
             lambda n: _mutated_outcome8_set(**{"curve.points.0.n_replicates": n}), _O8_N,
             "its curve ran"),
            ("xor_ablation.json", XOR_ABLATION_CONTROL_ID,
             lambda n: _xor_ablation_result(n_simulations=n), _XOR_N, "each substrate ran"),
            ("phase4_enrichment_control.json", PHASE4_ENRICHMENT_CONTROL_ID,
             lambda n: {**_phase4_enrichment_result(),
                        "config_echo": {**_phase4_enrichment_result()["config_echo"], "n_reps": n}},
             _P4C_N, "its arms ran"),
        ],
        ids=["selection", "final-curve", "pass1-curve", "o8-set", "o8-dual", "o8-curve", "6.8.4", "6.8.5"],
    )  # fmt: skip
    def test_a_count_below_its_floor_is_refused(
        self,
        verdict_dir: Path,
        config_path: Path,
        name: str,
        control_id: str,
        build: Any,
        floor: int,
        needle: str,
    ) -> None:
        for n, refused in ((floor - 1, True), (floor, False), (float(floor), True), (True, True)):
            _write(verdict_dir / name, _envelope(control_id, build(n)))
            verdict = aggregate_verdicts(verdict_dir, config_path)
            hits = [r for r in _refusals(verdict) if control_id in r and needle in r]
            assert bool(hits) is refused, (n, _refusals(verdict))

    def test_a_threshold_median_too_imprecise_is_refused(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """A median's rule is a relative SE ≤ 5%: 4.6% at 200 replicates on the record's spread."""
        for n, refused in ((20, True), (170, False), (200, False)):
            result = _mutated_event_set(**{"threshold.n_replicates": n})
            _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
            verdict = aggregate_verdicts(verdict_dir, config_path)
            assert any("threshold's median" in r for r in _refusals(verdict)) is refused, n


class TestSubResultGeometry:
    """The gate's decisions are read from the sub-results, so their echoes are audited (I3).

    The real tiny run's sub-results carried B = 100, L = 4, T = 60 s and whole-window echoes with
    only the top-level echo overridden, and every "lock-in permitted" assertion here ran on them.
    """

    @pytest.mark.parametrize(
        ("build", "key"),
        [
            (lambda: _mutated_event_set(**{"final_curve.config_echo.sub_window_tau": None}),
             "final_curve.sub_window_tau"),
            (lambda: _mutated_event_set(**{"final_curve.B": 100}), "final_curve.B"),
            (lambda: _mutated_event_set(**{"pass1_curve.config_echo.depth": 4}),
             "pass1_curve.depth"),
            (lambda: _mutated_event_set(**{"pass1_curve.c_phi": 2.0}), "pass1_curve.c_phi"),
            (lambda: _mutated_event_set(**{"selection.B": 100}), "selection.B"),
            (lambda: _mutated_event_set(**{"selection.c_grid": [1.0, 2.0]}), "selection.c_grid"),
            (lambda: _mutated_event_set(**{"threshold.B": 100}), "threshold.B"),
            (lambda: _mutated_event_set(**{"config_echo.m_events": 1}), "m_events"),
            (lambda: _mutated_event_set(**{"config_echo.n_baseline_per_event": 1}),
             "n_baseline_per_event"),
            (lambda: _mutated_event_set(**{"final_curve.config_echo.m_events": 1}),
             "final_curve.m_events"),
            # Each stage states the form its features were computed in (amendment 2026-12-10,
            # sixth entry): another digest, another form, or none.
            (lambda: _mutated_event_set(**{"selection.config_echo.feature_digest": "0" * 64}),
             "selection.feature_digest"),
            (lambda: _mutated_event_set(**{"threshold.config_echo.feature_form": "iisignature"}),
             "threshold.feature_form"),
            (lambda: _mutated_event_set(**{"pass1_curve.config_echo.feature_digest": None}),
             "pass1_curve.feature_digest"),
        ],
    )  # fmt: skip
    def test_an_event_set_sub_result_off_the_registered_geometry_is_refused(
        self, verdict_dir: Path, config_path: Path, build: Any, key: str
    ) -> None:
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, build()))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(f"{EVENT_SET_CONTROL_ID}.{key}:" in r for r in _refusals(verdict)), _refusals(
            verdict
        )

    @pytest.mark.parametrize(
        ("path", "value", "key"),
        [
            ("curve.config_echo.depth", 4, "curve.depth"),
            ("dual_c1.config_echo.seed", 17, "dual_c1.seed"),
            ("curve.B", 100, "curve.B"),
            ("config_echo.m_events", 1, "m_events"),
            ("deflation_visibility", 0.5, "deflation_visibility"),
            ("config_echo.alpha", 0.2, "alpha"),
            ("config_echo.target_power", 0.5, "target_power"),
            ("config_echo.dual_c1_grid", [0.01], "dual_c1_grid"),
            ("dual_c1.config_echo.grid", [0.01], "dual_c1.grid"),
        ],
    )
    def test_an_outcome8_sub_result_off_the_registered_geometry_is_refused(
        self, verdict_dir: Path, config_path: Path, path: str, value: Any, key: str
    ) -> None:
        result = _mutated_outcome8_set(**{path: value})
        _write(verdict_dir / "outcome8_set.json", _envelope(OUTCOME8_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(f"{OUTCOME8_SET_CONTROL_ID}.{key}:" in r for r in _refusals(verdict))

    @pytest.mark.parametrize(("key", "value"), [("seed", 7), ("alpha", 0.2)])
    def test_the_phase4_control_is_audited_like_the_others(
        self, verdict_dir: Path, config_path: Path, key: str, value: Any
    ) -> None:
        """§6.8.5 had no audit row, so re-running it at another seed cleared five demotions (I2)."""
        result = _phase4_enrichment_result()
        result["config_echo"][key] = value
        _write(
            verdict_dir / "phase4_enrichment_control.json",
            _envelope(PHASE4_ENRICHMENT_CONTROL_ID, result),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(f"{PHASE4_ENRICHMENT_CONTROL_ID}.{key}:" in r for r in _refusals(verdict))


class TestSelectedCAndThreshold:
    """The selected c and the threshold are read as values, not as presence (I6, I7)."""

    @pytest.mark.parametrize("selected", [True, "0.5", 0.7, -1.0, 0.0, float("nan")])
    def test_a_selected_c_off_the_registered_grid_is_a_failed_selection(
        self, verdict_dir: Path, config_path: Path, selected: Any
    ) -> None:
        result = _mutated_event_set(**{"selection.selected_c": selected})
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any("§9.1 selection failed" in b for b in _blockings(verdict))
        assert not verdict.lock_in_permitted

    def test_a_bool_does_not_stand_in_for_one(self, verdict_dir: Path, config_path: Path) -> None:
        """``True == 1`` let a boolean pass as c = 1.0 in a grid and as a control's c_phi."""
        result = _mutated_event_set(
            **{"selection.selected_c": 1.0, "threshold.c_phi": 1.0, "final_curve.c_phi": 1.0}
        )
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        _write(
            verdict_dir / "pseudorandom.json",
            _envelope(
                PSEUDORANDOM_CONTROL_ID, _uniformity_result(PSEUDORANDOM_CONTROL_ID, c_phi=True)
            ),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(PSEUDORANDOM_CONTROL_ID in r and "c_phi=True" in r for r in _refusals(verdict))
        grid = [True if c == 1.0 else c for c in DEFAULT_C_GRID]
        result["config_echo"]["c_grid"] = grid
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(f"{EVENT_SET_CONTROL_ID}.c_grid" in r for r in _refusals(verdict))

    @pytest.mark.parametrize(
        "threshold",
        [
            {},
            False,
            0,
            "none",
            {"median_mmd": float("nan")},
            {"median_mmd": -1.0},
            # ``threshold = 0`` is not a mapping, so it never reached ``<=``; a median of exactly
            # 0.0 does, and ``<=`` relaxed to ``<`` passed the file (vacuity lens, past the cap).
            {"median_mmd": 0.0},
        ],
        ids=["empty", "false", "zero", "string", "nan-median", "negative-median", "zero-median"],
    )
    def test_a_threshold_that_gates_nothing_blocks(
        self, verdict_dir: Path, config_path: Path, threshold: Any
    ) -> None:
        """A negative median is the most permissive threshold there is: every effect clears it."""
        result = _event_set_result()
        result["threshold"] = (
            {**result["threshold"], **threshold}
            if isinstance(threshold, dict) and threshold
            else threshold
        )
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any("no usable §9.2 effect-size threshold" in b for b in _blockings(verdict))

    @pytest.mark.parametrize(("in_region", "blocks"), [(160, False), (159, True)])
    def test_the_level_share_lock_check_reads_eighty_percent(
        self, verdict_dir: Path, config_path: Path, in_region: int, blocks: bool
    ) -> None:
        """§7.6's lock check (amendment 2026-10-06): at least 80% of §9.2(e)'s 200 replicates in
        the level-share region at c = 0.5, re-derived from the per-replicate level MMD². The other
        rows put all their weight at level 5, outside the region."""
        result = _event_set_result()
        out = [0.0, 0.0, 0.0, 0.0, 1.0e-4]
        rows = [list(_IN_REGION_ROW)] * in_region + [out] * (200 - in_region)
        result["threshold"]["level_mmds_per_replicate"] = rows
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any("§7.6's lock check" in b for b in _blockings(verdict)) is blocks
        assert verdict.lock_in_permitted is not blocks

    @pytest.mark.parametrize(
        "rows",
        [None, [], [[1.0e-6] * 4] * 200, [[0.0, 7.5e-6, float("nan"), 97.0e-6, 41.0e-6]] * 200],
        ids=["missing", "empty", "four_levels", "a_nan"],
    )
    def test_an_unreadable_lock_check_blocks(
        self, verdict_dir: Path, config_path: Path, rows: Any
    ) -> None:
        """A record without §9.2(e)'s per-replicate rows cannot pass the check it must carry."""
        result = _event_set_result()
        if rows is None:
            del result["threshold"]["level_mmds_per_replicate"]
        else:
            result["threshold"]["level_mmds_per_replicate"] = rows
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any("§7.6's lock check" in b for b in _blockings(verdict))
        assert not verdict.lock_in_permitted

    @pytest.mark.parametrize(
        ("rows", "permitted"), [(200, True), (100, False), (1, False), (201, False)]
    )
    def test_the_lock_check_reads_a_row_for_each_replicate(
        self, verdict_dir: Path, config_path: Path, rows: int, permitted: bool
    ) -> None:
        """Review round 4, I3: the 80% is of "the threshold stage's generator-(ii) replicates at
        ρ*" (amendment 2026-10-06), and the check divided by the rows the record holds. 100
        in-region rows of 200 block (50%); the same 100 rows alone, or one, read 100% and were
        permitted. Every row here is in the region, so only the count can block. Oracle: the
        stage's ``n_replicates``, 200, as the Test-C floor holds its AUCs to its own. Mirror: 200
        rows, permitted."""
        result = _event_set_result()
        assert result["threshold"]["n_replicates"] == 200
        result["threshold"]["level_mmds_per_replicate"] = [list(_IN_REGION_ROW)] * rows
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        lock = [b for b in _blockings(verdict) if "§7.6's lock check" in b]
        assert len(lock) == (0 if permitted else 1)
        assert verdict.lock_in_permitted is permitted

    @pytest.mark.parametrize("sub", ["threshold", "final_curve", "testc_floor"])
    def test_the_threshold_final_curve_and_test_c_floor_run_at_the_selected_c(
        self, verdict_dir: Path, config_path: Path, sub: str
    ) -> None:
        """The Test-C floor's case is LA1 (chunk 4, linear; amendment 2026-09-30, second entry).

        Test C reads no c, but the floor's replicate seeds do, so a floor at another c is a re-draw.
        K8 dropped this check on the premise that the floor's computation reads no c.
        """
        result = _mutated_event_set(**{f"{sub}.c_phi": 1.0})
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(f"its {sub} ran at c_phi=1.0" in r for r in _refusals(verdict))


class TestSmallerInvariants:
    def test_an_outcome8_window_unresolved_at_the_grid_floor_is_labelled_so(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """Written as a measured absence it carried §7.4's binding scope (review finding I8)."""
        result = _outcome8_set_result(profile="floor")
        _write(verdict_dir / "outcome8_set.json", _envelope(OUTCOME8_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        o8 = [w for w in _warnings(verdict) if "reported finding of the §6.8(v)" in w]
        assert len(o8) == 1 and "unresolved below the grid" in o8[0]
        assert "narrow, impure band" not in o8[0]

    @pytest.mark.parametrize("bad", [7, None, ["§6.8.1"], {"id": 1}])
    def test_a_control_id_that_is_not_a_string_raises_value_error(
        self, verdict_dir: Path, config_path: Path, bad: Any
    ) -> None:
        envelope = _envelope(PSEUDORANDOM_CONTROL_ID, _uniformity_result(PSEUDORANDOM_CONTROL_ID))
        envelope["control_id"] = bad
        _write(verdict_dir / "bad.json", envelope)
        with pytest.raises(ValueError):
            aggregate_verdicts(verdict_dir, config_path)

    def test_event_dates_that_run_backwards_are_refused(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        result = _uniformity_result(
            SHUFFLED_EVENT_CONTROL_ID, event_dates={"start": "1999-06-01", "end": "1998-09-01"}
        )
        _write(verdict_dir / "shuffled_event.json", _envelope(SHUFFLED_EVENT_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any("run backwards" in r for r in _refusals(verdict))


class TestTheEventSetVerdictHoldsTogether:
    """Round 4 (seams): the parts of an event-set verdict must come from one calibration.

    A selection and threshold from an earlier run stood beside re-run curves (S1); the selection
    and threshold recorded no geometry (S2); the §6.8.3 gate was a stored boolean (S3); the grid
    ρ* is interpolated on was free (S4); the §9 floors had no route in (S5).
    """

    def _refused(
        self, verdict_dir: Path, config_path: Path, result: dict[str, Any], needle: str
    ) -> None:
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(needle in r for r in _refusals(verdict)), _refusals(verdict)
        assert not verdict.lock_in_permitted

    @pytest.mark.parametrize(
        ("changes", "needle"),
        [
            ({"selection.rho_selection": 3.9e-4}, "the §9.1 selection point"),
            ({"threshold.rho": 3.9e-4}, "the §9.2 threshold's rho"),
            ({"final_curve.rho_star": 3.9e-4}, "is not the final curve's rho*"),
            ({"rho_star_final": 3.9e-4}, "is not rho_star_final"),
            ({"pass1_curve.alpha": 0.2}, "pass1_curve.alpha"),
            ({"pass1_curve.target_power": 0.5}, "pass1_curve.target_power"),
            # The final curve's own α, target and tolerance: §6.8.3's gate is recomputed from this
            # curve against its recorded target, and no case had ever made one false (vacuity lens,
            # 2026-09-26): deleting the row entry, or reading pass 1's, passed the file.
            ({"final_curve.alpha": 0.2}, "(event-set).alpha:"),
            ({"final_curve.target_power": 0.5}, "(event-set).target_power:"),
            (
                {"final_curve.config_echo.monotonic_tolerance": 0.1},
                "(event-set).monotonic_tolerance:",
            ),
        ],
    )
    def test_a_stale_or_unregistered_link_is_refused(
        self, verdict_dir: Path, config_path: Path, changes: dict[str, Any], needle: str
    ) -> None:
        self._refused(verdict_dir, config_path, _mutated_event_set(**changes), needle)

    @pytest.mark.parametrize(
        ("path", "value", "key"),
        [
            ("selection.config_echo.seed", 3, "selection.seed"),
            ("selection.config_echo.m_events", 437, "selection.m_events"),
            ("threshold.config_echo.depth", 4, "threshold.depth"),
            ("threshold.config_echo.sub_window_tau", None, "threshold.sub_window_tau"),
        ],
    )
    def test_the_selection_and_threshold_geometry_is_audited(
        self, verdict_dir: Path, config_path: Path, path: str, value: Any, key: str
    ) -> None:
        self._refused(
            verdict_dir,
            config_path,
            _mutated_event_set(**{path: value}),
            f"{EVENT_SET_CONTROL_ID}.{key}:",
        )

    def test_the_test_a_gate_is_recomputed_from_the_final_curve(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """A True boolean over a curve at 0.10 everywhere was accepted (S3)."""
        result = _event_set_result()
        for point in result["final_curve"]["points"]:
            point["test_a_power"] = 0.1
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert result["gate_power_at_rho_w_passed"] is True
        assert any("recomputed from the final curve" in b for b in _blockings(verdict))

    @pytest.mark.parametrize(
        "path", ["config_echo.grid", "pass1_curve.config_echo.grid", "final_curve.config_echo.grid"]
    )
    def test_a_curve_off_the_registered_grid_is_refused(
        self, verdict_dir: Path, config_path: Path, path: str
    ) -> None:
        """A legal 4-point grid moved the recorded ρ* by 23-27% (S4)."""
        four = [_EVENT_SET_GRID[i] for i in (0, 2, 8, 10)]
        key = "grid" if path == "config_echo.grid" else path.replace(".config_echo", "")
        self._refused(verdict_dir, config_path, _mutated_event_set(**{path: four}), f"{key}:")

    @pytest.mark.parametrize(
        ("path", "key"), [("config_echo.grid", "grid"), ("curve.config_echo.grid", "curve.grid")]
    )
    def test_an_outcome8_verdict_off_its_registered_grid_is_refused(
        self, verdict_dir: Path, config_path: Path, path: str, key: str
    ) -> None:
        result = _mutated_outcome8_set(**{path: _O8_GRID[:-1]})
        _write(verdict_dir / "outcome8_set.json", _envelope(OUTCOME8_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(f"{OUTCOME8_SET_CONTROL_ID}.{key}:" in r for r in _refusals(verdict))

    @pytest.mark.parametrize(
        ("changes", "needle"),
        [
            ({"phase5_floor": None}, "no §6.7 Phase-5 floor"),
            ({"testc_floor": None}, "no §7.2 Test-C floor"),
            ({"phase5_floor.points.0.n_replicates": 399}, "Phase-5 floor ran"),
            ({"phase5_floor.points.0.rho": 3.0e-4}, "Phase-5 floor was measured at"),
            ({"phase5_floor.points.0.phase5_joint_mmd_iqr": [0.1, 5.0]}, "Phase-5 floor's median"),
            ({"phase5_floor.config_echo.seed": 3}, "phase5_floor.seed:"),
            # Its draws' c (LA1, chunk 4, linear): the selected c, where the Test-C floor's are.
            ({"phase5_floor.c_phi": 0.5}, "phase5_floor.c_phi:"),
            ({"testc_floor.rho": 3.0e-4}, "Test-C floor was measured at"),
            ({"testc_floor.aucs": [0.1, 0.9, 0.2, 0.8]}, "Test-C floor's median AUC"),
            ({"testc_floor.config_echo.depth": 4}, "testc_floor.depth:"),
        ],
    )
    def test_the_floors_are_routed_into_the_gate(
        self, verdict_dir: Path, config_path: Path, changes: dict[str, Any], needle: str
    ) -> None:
        """They were driver checkpoints the gate could not read (S5; amendment 2026-09-25, ninth)."""
        self._refused(verdict_dir, config_path, _mutated_event_set(**changes), needle)

    def test_the_floor_fixtures_carry_the_producers_fields(self) -> None:
        import dataclasses as dc

        from gcpsig.controls.runners.event_set_calibration import GridPointResult, TestCFloorResult

        result = _event_set_result()
        assert set(result["testc_floor"]) == {f.name for f in dc.fields(TestCFloorResult)}
        assert set(result["phase5_floor"]["points"][0]) == {
            f.name for f in dc.fields(GridPointResult)
        }


class TestSeamsSmaller:
    def test_demotions_are_typed_by_gate_key(self, verdict_dir: Path, config_path: Path) -> None:
        """§10 names the failed control; it was prose only (S6)."""
        _write(
            verdict_dir / "xor_ablation.json",
            _envelope(XOR_ABLATION_CONTROL_ID, _xor_ablation_result(passed=False)),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.demoted_by[4] == (XOR_ABLATION_CONTROL_ID,)
        assert set(verdict.demoted_by[6]) == {XOR_ABLATION_CONTROL_ID}
        # Every unreachable outcome is demoted by a named control: none is held not yet
        # implementable since 2026-12-06 (it read ``- {7, 9, 10}``).
        assert set(verdict.demoted_by) == set(verdict.unreachable_outcomes)

    @pytest.mark.parametrize("tau", [None, 1])
    def test_the_xor_construction_is_audited(
        self, verdict_dir: Path, config_path: Path, tau: int | None
    ) -> None:
        """Whole-window §6.8.4 was accepted (S7)."""
        _write(
            verdict_dir / "xor_ablation.json",
            _envelope(XOR_ABLATION_CONTROL_ID, _xor_ablation_result(sub_window_tau=tau)),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(f"{XOR_ABLATION_CONTROL_ID}.sub_window_tau:" in r for r in _refusals(verdict))

    @pytest.mark.parametrize("commit", ["", "   ", None])
    def test_an_empty_git_commit_is_no_commit(
        self, verdict_dir: Path, config_path: Path, commit: Any
    ) -> None:
        envelope = _envelope(XOR_ABLATION_CONTROL_ID, _xor_ablation_result())
        envelope["git_commit"] = commit
        _write(verdict_dir / "xor_ablation.json", envelope)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.git_commit_audit_passed

    def test_the_outcome8_curve_runs_at_the_selected_c(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        result = _mutated_outcome8_set(**{"curve.c_phi": 1.0})
        _write(verdict_dir / "outcome8_set.json", _envelope(OUTCOME8_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any("its curve ran at c_phi=1.0" in r for r in _refusals(verdict))


def _reselect(selected_c: float) -> Callable[[dict[str, Any]], None]:
    """Replace the selection's records with ones that select ``selected_c``, keeping its claim."""

    def change(result: dict[str, Any]) -> None:
        result["selection"].update(
            {k: v for k, v in _registered_selection(selected_c).items() if k != "tie_set"}
        )

    return change


def _set_type_i(result: dict[str, Any]) -> None:
    result["selection"]["type_i_by_c"]["0.5"] = 0.08


def _two_cs_only(result: dict[str, Any]) -> None:
    result["selection"]["power_by_c"] = {"1.0": 0.9, "2.0": 0.8}


def _flip_one_decision(result: dict[str, Any]) -> None:
    result["selection"]["power_rejections_by_c"]["0.5"][0] = False


def _tie_0_5_and_1_0(result: dict[str, Any]) -> None:
    """0.5 and 1.0 tie at the top on identical decisions; every other c trails far outside the band.

    §9.1: tied c's "are treated as tied and the **smallest** such c is chosen", so the record selects
    0.5 with tie set [0.5, 1.0]. The claim is left to the caller.
    """
    n, grid = _SELECTION_N, [float(c) for c in DEFAULT_C_GRID]
    hits = {c: (1_805 if c in (0.5, 1.0) else 1_330) for c in grid}
    result["selection"].update(
        power_by_c={str(c): hits[c] / n for c in grid},
        power_rejections_by_c={str(c): [i < hits[c] for i in range(n)] for c in grid},
        power_se_by_c={str(c): math.sqrt(hits[c] / n * (1 - hits[c] / n) / n) for c in grid},
        tie_set=[0.5, 1.0],
    )


def _widen_the_tie_set(result: dict[str, Any]) -> None:
    result["selection"]["tie_set"] = [0.5, 1.0]


#: The audit's vocabulary, typed here from the registered values each verdict must echo (Appendix A,
#: §6.6, §6.8, §6.9.4): the headline run, the event-set geometry every sub-result carries, and each
#: control's own registered values.
_HEADLINE_KEYS = {"B", "depth", "T_seconds", "seed"}
#: The form an in-memory calibration computes the §5.1 feature in and the map's digest (amendment
#: 2026-12-10, sixth entry), on every calibration whose features are drawn in memory.
_FORM_KEYS = {"feature_form", "feature_digest"}
_GEOMETRY_KEYS = (
    _HEADLINE_KEYS | {"n_eggs", "sub_window_tau", "m_events", "n_baseline_per_event"} | _FORM_KEYS
)
_SET_RUN_KEYS = _GEOMETRY_KEYS | {"alpha", "target_power", "monotonic_tolerance"}


def _under(prefix: str, keys: set[str]) -> set[str]:
    return {f"{prefix}.{key}" for key in keys}


_REGISTERED_KEYS: dict[str, set[str]] = {
    PHASE4_ANOMALY_SCAN_CONTROL_ID: {
        "k_neighbors",
        "seed",
        "holdout_fraction",
        "aggregate_p_threshold",
        "new_year_exclusion_dates",
        "peace_day_exclusion_dates",
        "zero_tolerance",
        "subspace_threshold",
        "svd_rcond_factor",
        "window_seconds",
        "stride_seconds",
        "seasonal_harmonics",
        "tropical_year_days",
        "window_lag_correlations",
        "structure_max_lag_days",
        "structure_q_band",
    },
    EVENT_SET_CONTROL_ID: _SET_RUN_KEYS
    | {"c_grid", "grid"}
    | _under("pass1_curve", _GEOMETRY_KEYS | {"c_phi", "alpha", "target_power", "grid"})
    | _under("final_curve", _GEOMETRY_KEYS | {"grid"})
    | _under("selection", _GEOMETRY_KEYS | {"c_grid", "alpha", "alpha_type_i"})
    | _under("threshold", _GEOMETRY_KEYS | {"alpha"})
    | _under("phase5_floor", _GEOMETRY_KEYS | {"c_phi"})
    | _under("testc_floor", _GEOMETRY_KEYS - {"B"})
    # The generator each curve drew from, and Test C's folds (review, chunk 4, S1 and S3).
    | {"pass1_curve.injection", "final_curve.injection", "phase5_floor.injection"}
    | {"testc_floor.n_outer_folds", "testc_floor.n_inner_folds"},
    **{
        control_id: _SET_RUN_KEYS
        | {"generator", "injection", "grid", "phase5_null_bar", "phase5_positive_rho", "with_d2"}
        | _under(
            "curve",
            _GEOMETRY_KEYS
            | {"grid", "injection", "alpha", "target_power", "monotonic_tolerance", "with_d2"},
        )
        # (iii)'s Phase-5 positive control is audited like its curve (review, chunk 4, I4), its α
        # too (S3).
        | (
            _under("phase5_positive_control", _GEOMETRY_KEYS | {"alpha"})
            if generator == "iii"
            else set()
        )
        for control_id, generator in (
            (GENERATOR_I_CONTROL_ID, "i"),
            (GENERATOR_III_CONTROL_ID, "iii"),
            (GENERATOR_IV_CONTROL_ID, "iv"),
        )
    },
    OUTCOME8_SET_CONTROL_ID: _SET_RUN_KEYS
    | {"deflation_visibility", "grid", "dual_c1_grid", "injection"}
    | _under("curve", _GEOMETRY_KEYS | {"grid", "alpha", "target_power", "injection"})
    | _under("dual_c1", _GEOMETRY_KEYS | {"grid", "c_phi", "alpha", "target_power", "injection"}),
    PHASE4_ENRICHMENT_CONTROL_ID: {
        "seed",
        "alpha",
        "type_i_family_size",
        "type_i_arms",
        "type_i_streams",
        # The other parts' streams (§11; the ``controls/`` round, chunk 2, lens 1, K2).
        "knn_streams",
        "response_streams",
        "positive_streams",
        "recall_plant_stream",
        "scan_archive_stream",
        "knn_crosscheck_fail_at",
        "fidelity_band",
    },
    PSEUDORANDOM_CONTROL_ID: _HEADLINE_KEYS | {"alpha", "sub_window_tau"},
    SHUFFLED_EVENT_CONTROL_ID: _HEADLINE_KEYS
    | {"alpha", "sub_window_tau", "stream", "phase5_null_draws"},
    GENUINENESS_VALIDATION_CONTROL_ID: {
        "seed",
        "count",
        "rho",
        "carrier_delta_sigma",
        "m_events",
        "n_baseline_per_event",
        "T_seconds",
        "n_eggs",
        "depth",
        "sub_window_tau",
        "n_years",
        "streams",
        "attenuation_cut",
        *_FORM_KEYS,
    },
    # §7.6's directional cells for §10's trigger: the verification's construction at the one seed.
    DIRECTIONAL_CELLS_CONTROL_ID: {
        "seed",
        "stream",
        "n_sim",
        "n_event",
        "n_baseline",
        "n_eggs",
        "T_seconds",
        "depth",
        "sub_window_tau",
        "c_phi",
        "B",
        "alpha",
        "mcnemar_level",
        "cells",
        *_FORM_KEYS,
    },
    # §9.2's period floors: the search, final and refinement construction (amendment 2026-11-30).
    PERIOD_FLOORS_CONTROL_ID: {
        "seed",
        "stream",
        "n_permutations",
        "search_sets",
        "final_sets",
        "grid_points",
        "extension",
        "target",
        "alpha",
        "depth",
        "sub_window_tau",
        "provisional_points",
        *_FORM_KEYS,
    },
    # §6.8.6's period arm: its halves' magnitudes, the count, B, the construction and the cut
    # (amendment 2026-11-30, third entry).
    GENUINENESS_PERIOD_CONTROL_ID: {
        "seed",
        "stream",
        "uniform_multiple",
        "carrier_delta_sigma",
        "carrier_egg",
        "n_permutations",
        "count",
        "depth",
        "sub_window_tau",
        "attenuation_cut",
        *_FORM_KEYS,
    },
    XOR_ABLATION_CONTROL_ID: _HEADLINE_KEYS
    | {
        "alpha",
        "marginal_bias_p_offset",
        "ar_rho",
        "rejection_rate_threshold",
        "n_eggs_per_window",
        "n_event_paths",
        "n_baseline_paths",
        "sub_window_tau",
        *_FORM_KEYS,
    },
    TIMING_ARCHIVE_CONTROL_ID: {"alpha", "B"},
    # §6.9.9's validation (2026-12-06): B with no exploratory reason, the table, its stream and the
    # provisional point fixed before R.
    MASK_FAMILY_VALIDATION_CONTROL_ID: {
        "n_permutations",
        "exploratory_reason",
        "table_draws",
        "stream",
        "provisional",
    },
    # §9.4's battery at lock (review round 4, K1): the seeds its two harnesses draw by, and the form
    # they compute the feature in (amendment 2026-12-10, sixth entry).
    BATTERY_LOCKIN_CONTROL_ID: {"seeds", *_FORM_KEYS},
}


def test_every_registered_value_is_audited() -> None:
    """Each audit row holds exactly the keys typed above.

    The audit is a conjunction over keys, and the all-pass fixture echoes every one, so deleting a
    key only removes a conjunct nobody was false on: deleting any one of 82 of the 146 keys left
    this file green, including §6.8.3's target power and α (vacuity lens F1, 2026-09-26).
    Values are pinned by the fixtures' literal echoes (since pass B's LB2 for §6.8.1, §6.8.2 and
    §6.8.4, which read theirs from this table); this pins that each is read.
    """
    assert {cid: set(row) for cid, row in PREREGISTERED_DEFAULTS.items()} == _REGISTERED_KEYS


class TestTheMedianCountFloors:
    """I1 (amendment 2026-09-28, fourth entry): the median rule admitted tiny counts by chance.

    Oracle: the registered count floors, 200 for the §9.2 threshold and 15 for the §7.2 Test-C
    floor, beside the median rule. The rule reads its SE from the sample's own quartiles, which
    collapse at tiny n: a 2-replicate threshold passed it 16% of the time. Each case below passes
    the rule, so only the floor can refuse it.
    """

    def _gate(self, verdict_dir: Path, config_path: Path, result: dict[str, Any]) -> Any:
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        return aggregate_verdicts(verdict_dir, config_path)

    @pytest.mark.parametrize(("n", "refused"), [(199, True), (200, False), (2, True)])
    def test_the_threshold_count_floor(
        self, verdict_dir: Path, config_path: Path, n: int, refused: bool
    ) -> None:
        result = _event_set_result()
        # A spread the rule passes at any of these counts: its relative SE is 0.1% at n = 2.
        result["threshold"].update(n_replicates=n, mmd_iqr=[2.5865e-4, 2.5867e-4])
        verdict = self._gate(verdict_dir, config_path, result)
        hits = [r for r in _refusals(verdict) if "§9.2 threshold ran" in r]
        assert bool(hits) is refused, _refusals(verdict)
        assert verdict.lock_in_permitted is not refused

    @pytest.mark.parametrize(("n", "refused"), [(14, True), (15, False), (2, True)])
    def test_the_test_c_count_floor(
        self, verdict_dir: Path, config_path: Path, n: int, refused: bool
    ) -> None:
        result = _event_set_result()
        result["testc_floor"].update(n_replicates=n, aucs=[0.534] * n)
        verdict = self._gate(verdict_dir, config_path, result)
        hits = [r for r in _refusals(verdict) if "Test-C floor ran" in r]
        assert bool(hits) is refused, _refusals(verdict)
        assert verdict.lock_in_permitted is not refused

    def test_the_test_c_floor_holds_as_many_aucs_as_it_says(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """The median is read over the AUCs, so a recorded 15 over 14 AUCs is a 14-AUC median."""
        result = _event_set_result()
        result["testc_floor"].update(n_replicates=15, aucs=[0.534] * 14)
        verdict = self._gate(verdict_dir, config_path, result)
        assert any("records 14 AUCs" in r for r in _refusals(verdict)), _refusals(verdict)
        assert not verdict.lock_in_permitted


class TestAFailedCalibrationIsRecordedAsOne:
    """S5 (chunk 4): a failed §9.1 wrote no verdict, and the lock-in record said "missing".

    Oracle: §10 — a failed Phase-3 calibration blocks lock-in, and is documented. The failure record
    carries what ran (pass 1, and the selection if one was made) and blocks on its own reason,
    with no refusal for the sub-results it never measured. A verdict with a selected c and no final
    curve is not a failure record, and is still refused.
    """

    @staticmethod
    def _failure_record(result: dict[str, Any]) -> dict[str, Any]:
        for name in ("final_curve", "threshold", "phase5_floor", "testc_floor"):
            result[name] = None
        result.update(
            rho_star_final=None,
            power_at_rho_w=None,
            power_at_xi0=None,
            gate_power_at_rho_w_passed=None,
        )
        return result

    def _gate(self, verdict_dir: Path, config_path: Path, result: dict[str, Any]) -> Any:
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        return aggregate_verdicts(verdict_dir, config_path)

    def test_a_failed_selection_blocks_on_its_reason(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        verdict = self._gate(
            verdict_dir, config_path, self._failure_record(_event_set_result(selected_c=None))
        )
        assert not verdict.lock_in_permitted
        assert any("the §9.1 selection failed" in b for b in _blockings(verdict)), _blockings(
            verdict
        )
        assert _refusals(verdict) == []
        assert not any("verdict missing" in b for b in _blockings(verdict))

    def test_an_undefined_selection_blocks_as_one(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        result = self._failure_record(_event_set_result())
        for point in result["pass1_curve"]["points"]:
            point["test_a_power"] = 0.3
        result["pass1_curve"]["rho_star"] = None
        result["selection"] = None
        verdict = self._gate(verdict_dir, config_path, result)
        assert not verdict.lock_in_permitted
        assert any("selection is undefined" in b for b in _blockings(verdict)), _blockings(verdict)
        assert _refusals(verdict) == []

    def test_a_selected_c_without_its_final_curve_is_still_refused(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        verdict = self._gate(verdict_dir, config_path, self._failure_record(_event_set_result()))
        assert not verdict.lock_in_permitted
        assert any("final_curve." in r for r in _refusals(verdict)), _refusals(verdict)


class TestAnUndefinedPhase5Floor:
    """I2 (amendment 2026-09-28, fourth entry): undefined is not missing.

    Oracle: §10's map and the amendment. A final curve whose Phase 5 never reaches 0.80 fails the
    Phase-5 arm, which demotes Outcomes 1, 4 and 6; it has no ρ*_P5, so no floor exists to record.
    A Phase 5 the central reading carries then has no clean-rejection zone, so Outcome 8 is not
    reached through it, while one the period reading carries is read against the period floor
    (amendment 2026-12-08, seventeenth entry; from amendment 2026-11-10, sixth entry, until then,
    Outcome 8 was not reached either way). The gate refused lock-in there while a Phase 5 reaching
    0.80 at one more grid point only demoted: it was not monotone in Phase-5 power.
    """

    @pytest.mark.parametrize("top", [0.85, 0.79, 0.3])
    def test_a_weaker_phase5_never_scores_worse_than_a_stronger_one(
        self, verdict_dir: Path, config_path: Path, top: float
    ) -> None:
        result = _event_set_result(phase5_powers=(0.1, 0.2, top))
        if result["final_curve"]["phase5_rho_star"] is None:
            result["phase5_floor"] = None  # what the producer writes when ρ*_P5 does not exist
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        assert {1, 4, 6} <= set(verdict.unreachable_outcomes)

    @pytest.mark.parametrize(("top", "undefined"), [(0.79, True), (0.3, True), (0.85, False)])
    def test_an_undefined_floor_leaves_outcome_8_to_the_carrying_reading(
        self, verdict_dir: Path, config_path: Path, top: float, undefined: bool
    ) -> None:
        """Oracle: §6.8, "Replicate counts", as amended 2026-12-08 (seventeenth entry): "With no
        §6.7 floor, a Phase 5 the central reading carries has no clean-rejection zone, so Outcome 8
        is not reached through it, while a Phase 5 the period reading carries is read against that
        reading's own floor, which lock-in always has (§9.2)". Which reading carries is known only
        on the archive, so the gate does not take Outcome 8 at lock; the floor's row is still
        reported, and takes 1 and 4, which the failed Phase-5 arm takes too. From 2026-11-10 (sixth
        entry; lock-in reminder 19) until that entry the row took 8 as well. The 0.85 curve
        crosses and has a floor."""
        result = _event_set_result(phase5_powers=(0.1, 0.2, top))
        if undefined:
            result["phase5_floor"] = None
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        floor_key = EVENT_SET_CONTROL_ID + ".phase5_floor"
        assert floor_key not in verdict.demoted_by.get(8, ())
        assert 8 not in verdict.unreachable_outcomes
        for outcome in (1, 4):
            assert (floor_key in verdict.demoted_by.get(outcome, ())) is undefined

    def test_a_floor_missing_where_phase5_crosses_is_still_refused(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """The exemption reads the curve's own points, not the stored ρ*_P5 or the floor's absence."""
        result = _event_set_result(phase5_powers=(0.1, 0.2, 0.85))
        result["phase5_floor"] = None
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert any("no §6.7 Phase-5 floor" in r for r in _refusals(verdict))


class TestOneRuleOneSource:
    """Round 5 (reuse): each rule decided once, from one source.

    §6.8.3's gate was decided twice and ANDed (R1); §9.1's selection was read as stored beside the
    records it is decided from (R3); the floors' geometry had its own audit path (R4); a Phase-5
    reader admitted NaN (R8); and three registered constants were re-typed or imported by their
    own test (R2, R5, R7).
    """

    @pytest.mark.parametrize("gate", [False, None, _MISSING_FIELD], ids=["false", "null", "absent"])
    def test_the_stored_power_gate_is_a_report(
        self, verdict_dir: Path, config_path: Path, gate: Any
    ) -> None:
        """A verdict assembled from the driver's checkpoints has no stored gate at all (R1)."""
        result = _event_set_result()
        if gate is _MISSING_FIELD:
            del result["gate_power_at_rho_w_passed"]
        else:
            result["gate_power_at_rho_w_passed"] = gate
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons

    @pytest.mark.parametrize(
        ("change", "needle"),
        [
            (_reselect(1.0), "not what its own record selects"),
            (_set_type_i, "not what its own record selects"),
            (_two_cs_only, "cannot be re-derived"),
            (_flip_one_decision, "record is inconsistent"),
            (_widen_the_tie_set, "not what its own record selects"),
        ],
        ids=["records-select-1.0", "type-i-0.08", "two-cs", "decision-flipped", "tie-set"],
    )
    def test_the_selection_is_rederived_from_its_record(
        self, verdict_dir: Path, config_path: Path, change: Any, needle: str
    ) -> None:
        """c = 0.5 over records for {1.0, 2.0}, or at a Type-I of 0.08, was accepted (R3)."""
        result = _event_set_result()
        change(result)
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert any(needle in b for b in _blockings(verdict)), _blockings(verdict)

    @pytest.mark.parametrize(("claim", "blocked"), [(0.5, False), (1.0, True)])
    def test_a_claim_inside_a_tie_is_checked_against_the_rule(
        self, verdict_dir: Path, config_path: Path, claim: float, blocked: bool
    ) -> None:
        """Only the claimed c is wrong: the tie set is right, so the tie-set conjunct cannot catch it.

        Every other case changed the claim and the tie set together, so dropping the comparison of
        the claimed c with the re-derived one passed the file (vacuity lens, 2026-09-26).
        """
        result = _event_set_result(selected_c=claim)
        _tie_0_5_and_1_0(result)
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        hits = [b for b in _blockings(verdict) if "not what its own record selects" in b]
        assert bool(hits) is blocked, _blockings(verdict)

    def test_a_failed_selection_rederives_as_failed(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """An uninformative record is a failed selection, and the re-derivation agrees."""
        _write(
            verdict_dir / "event_set.json",
            _envelope(EVENT_SET_CONTROL_ID, _event_set_result(selected_c=None)),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any("§9.1 selection failed" in b for b in _blockings(verdict))
        assert not any("not what its own record selects" in b for b in _blockings(verdict))

    @pytest.mark.parametrize(
        ("path", "value", "key"),
        [
            ("selection.config_echo.alpha", 0.2, "selection.alpha"),
            ("selection.config_echo.alpha_type_i", 0.10, "selection.alpha_type_i"),
            ("threshold.config_echo.alpha", 0.2, "threshold.alpha"),
        ],
    )
    def test_the_selection_and_threshold_alpha_are_audited(
        self, verdict_dir: Path, config_path: Path, path: str, value: float, key: str
    ) -> None:
        result = _mutated_event_set(**{path: value})
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(f"{EVENT_SET_CONTROL_ID}.{key}:" in r for r in _refusals(verdict))

    @pytest.mark.parametrize("floor", ["phase5_floor", "testc_floor"])
    def test_a_floor_off_the_registered_geometry_fails_the_config_audit(
        self, verdict_dir: Path, config_path: Path, floor: str
    ) -> None:
        """The record's typed fields said the audit passed beside a refusal (R4)."""
        result = _mutated_event_set(**{f"{floor}.config_echo.seed": 3})
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.config_audit_passed
        assert any(f"{floor}.seed" in f for f in verdict.config_audit_failures)

    @pytest.mark.parametrize("value", [math.nan, math.inf])
    def test_a_phase5_power_that_is_not_a_number_is_not_a_measurement(
        self, verdict_dir: Path, config_path: Path, value: float
    ) -> None:
        """NaN was reported as a power "below the target" (R8)."""
        result = _mutated_event_set(
            **{f"final_curve.points.{_RHO_W_INDEX}.phase5_joint_power": value}
        )
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert _demoted_by(verdict, "records no Phase-5 power") == {1, 4, 6}

    @pytest.mark.parametrize("name", ["pass1_curve", "final_curve"])
    def test_the_curve_points_are_the_registered_grid(
        self, verdict_dir: Path, config_path: Path, name: str
    ) -> None:
        """Three points, one off the grid, beside an 11-point echo were accepted (past the cap)."""
        result = _event_set_result()
        result[name]["points"] = result[name]["points"][:-1]
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(f"its {name}'s points are at" in r for r in _refusals(verdict))

    @pytest.mark.parametrize(
        ("path", "value"),
        [
            ("curve.alpha", 0.2),
            ("curve.target_power", 0.5),
            ("dual_c1.alpha", 0.2),
            ("dual_c1.target_power", 0.5),
            ("dual_c1.c_phi", 0.5),
        ],
    )
    def test_the_outcome8_sub_curves_are_audited(
        self, verdict_dir: Path, config_path: Path, path: str, value: float
    ) -> None:
        result = _mutated_outcome8_set(**{path: value})
        _write(verdict_dir / "outcome8_set.json", _envelope(OUTCOME8_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(f"{OUTCOME8_SET_CONTROL_ID}.{path}:" in r for r in _refusals(verdict))

    @pytest.mark.parametrize(
        ("module", "name", "value", "expression", "expected"),
        [
            (
                "gcpsig.anomaly.enrichment",
                "AGGREGATE_P_THRESHOLD",
                0.005,
                "(a.PHASE4_ENRICHMENT_TYPE_I, a.PHASE4_ENRICHMENT_REPLICATE_FLOOR, "
                "a.PREREGISTERED_DEFAULTS[a.PHASE4_ENRICHMENT_CONTROL_ID]['alpha'])",
                (0.005, replicates_for_cut(0.005), 0.005),
            ),
            (
                "gcpsig.alternatives.timing_archive",
                "DEFAULT_ALPHA",
                0.01,
                "a.PREREGISTERED_DEFAULTS[a.TIMING_ARCHIVE_CONTROL_ID]['alpha']",
                0.01,
            ),
            (
                "gcpsig.controls.runners.uniformity",
                "NULL_CONTROL_REPLICATE_FLOOR",
                20,
                "a.MIN_NULL_CONTROL_REPLICATES",
                20,
            ),
            (
                "gcpsig.controls.runners.event_set_calibration",
                "DEFAULT_N_CAL",
                32,
                "(a.N_CAL, a.PREREGISTERED_DEFAULTS[a.EVENT_SET_CONTROL_ID]['n_eggs'])",
                (32, 32),
            ),
            # The event-set rows only: the §6.8.1, §6.8.2 and §6.8.4 producers type their own 900,
            # so this amendment would refuse their verdicts (linear lens LB6; chunk 3's producers).
            (
                "gcpsig.controls.runners.event_set_calibration",
                "DEFAULT_T_SECONDS",
                600,
                "(a.HEADLINE_WINDOW_SECONDS, "
                "a.PREREGISTERED_DEFAULTS[a.EVENT_SET_CONTROL_ID]['T_seconds'])",
                (600, 600),
            ),
            # Test C's nested folds: the gate's row and the §7.2 floor's default both follow the
            # source. The static pin accepted any name there, and a module-local re-typed 5 passed
            # it (vacuity lens V6, chunk 4).
            (
                "gcpsig.supervised.test_c",
                "N_OUTER_FOLDS",
                10,
                "(a.PREREGISTERED_DEFAULTS[a.EVENT_SET_CONTROL_ID]['testc_floor.n_outer_folds'], "
                "__import__('inspect').signature(__import__("
                "'gcpsig.controls.runners.event_set_calibration', fromlist=['_'])"
                ".run_test_c_auc_floor).parameters['n_outer_folds'].default)",
                (10, 10),
            ),
            (
                "gcpsig.supervised.test_c",
                "N_INNER_FOLDS",
                10,
                "(a.PREREGISTERED_DEFAULTS[a.EVENT_SET_CONTROL_ID]['testc_floor.n_inner_folds'], "
                "__import__('inspect').signature(__import__("
                "'gcpsig.controls.runners.event_set_calibration', fromlist=['_'])"
                ".run_test_c_auc_floor).parameters['n_inner_folds'].default)",
                (10, 10),
            ),
        ],
        ids=[
            "6.8.5-alpha-is-6.6-threshold",
            "6.9.4-alpha",
            "6.8.1-floor",
            "6.8.7-n-cal",
            "6.8.7-t-star",
            "7.2-outer-folds",
            "7.2-inner-folds",
        ],
    )
    def test_a_registered_constant_follows_its_source(
        self, module: str, name: str, value: float, expression: str, expected: Any
    ) -> None:
        """Amend the source, then import the gate in a fresh interpreter: its constant must follow.

        Each was a copy the gate did not read from its source (R2, R5, R7). §6.8.5's α is §6.6's
        decision threshold ("the decision threshold and its calibration nominal coincide"), so a
        §6.6 amendment moved neither the gate's α nor its floor and refused every real verdict.
        This reads the constants; :meth:`test_a_decision_follows_its_source` reads the decisions,
        since a literal re-typed at the use site passed this test (vacuity lens F5, 2026-09-26).
        """
        self._run_amended(module, name, value, expression, expected)

    @pytest.mark.parametrize(
        ("module", "name", "value", "expression", "expected"),
        [
            (
                "gcpsig.anomaly.enrichment",
                "AGGREGATE_P_THRESHOLD",
                0.005,
                "tuple(len(a._replicate_floor_failures({a.PHASE4_ENRICHMENT_CONTROL_ID: "
                "{'result': {'config_echo': {'n_reps': n, 'positive_n_reps': 800}}}})) "
                "for n in (19_899, 19_900))",
                (1, 0),
            ),
            (
                "gcpsig.controls.runners.uniformity",
                "NULL_CONTROL_REPLICATE_FLOOR",
                20,
                "tuple(len(a._audit_run_integrity({a.PSEUDORANDOM_CONTROL_ID: "
                "{'result': {'replicates': [{}] * n, 'config_echo': {'n_replicates': n}}}})) "
                "for n in (19, 20))",
                (1, 0),
            ),
        ],
        ids=["6.8.5-floor-decision", "6.8.1-floor-decision"],
    )
    def test_a_decision_follows_its_source(
        self, module: str, name: str, value: float, expression: str, expected: Any
    ) -> None:
        """The decision, not the constant: a re-typed literal at the use site passed the constant's
        test (vacuity lens, 2026-09-26). 19,900 is the resolution rule at 0.005."""
        self._run_amended(module, name, value, expression, expected)

    @staticmethod
    def _run_amended(module: str, name: str, value: float, expression: str, expected: Any) -> None:
        code = (
            f"import {module} as m; m.{name} = {value!r}; "
            "from gcpsig.controls.runners import aggregator as a; "
            f"print(repr({expression}))"
        )
        # A fresh interpreter importing the gate: 120 s was too tight on a loaded node, where the
        # import alone overran it and the mutation campaign's unmutated control failed on it
        # (cr1 replay at HEAD, 1012464: three shards refused). The bound only stops a hang.
        out = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True, check=True, timeout=1800
        )
        assert out.stdout.strip() == repr(expected)


class TestTheLinearRound:
    """Round 7, passes A and B (linear): what the earlier rounds' fixes left one step further out."""

    @pytest.mark.parametrize(
        ("profile", "demoted", "needle"),
        [
            ("peak_not_significant", True, None),
            ("peak_significant", False, "never reaches the target"),
            ("reaches_target", False, None),
            ("short_of_target", False, "never reaches the target"),
            ("falls_by_tolerance", False, None),
            ("falls_past_tolerance", False, "is not monotone"),
            ("deflation_below_bar", False, None),
            ("deflation_above_bar", False, "narrow, impure band"),
        ],
    )
    def test_the_registered_bars_decide_at_their_edges(
        self,
        verdict_dir: Path,
        config_path: Path,
        profile: str,
        demoted: bool,
        needle: str | None,
    ) -> None:
        """α, the target, the deflation bar and the tolerance, each one count from its edge (LB3)."""
        _write(
            verdict_dir / "outcome8_set.json",
            _envelope(OUTCOME8_SET_CONTROL_ID, _outcome8_set_result(profile=profile)),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert (8 not in verdict.reachable_outcomes) is demoted
        o8 = [w for w in _warnings(verdict) if "reported finding of the §6.8(v)" in w]
        if needle is None or demoted:
            assert o8 == [], o8
        else:
            assert len(o8) == 1 and needle in o8[0], o8

    @pytest.mark.parametrize(
        ("arm", "fall", "flagged"),
        [("test_a", 40, False), ("test_a", 41, True), ("phase5", 40, False), ("phase5", 41, True)],
        ids=["test-a-40", "test-a-41", "phase5-40", "phase5-41"],
    )
    def test_a_fall_of_exactly_the_tolerance_is_monotone(
        self, verdict_dir: Path, config_path: Path, arm: str, fall: int, flagged: bool
    ) -> None:
        """§6.8 item 3's 0.05, one count either side on the 800-replicate curve (LB3).

        The only falls tested were 0.1 or larger, so the tolerance could be 0.09 at the Phase-5 arm
        and 0.15 at §6.8.3's blocking gate with the file green.
        """
        if arm == "test_a":
            result = _event_set_result(test_a_powers=(0.3, 1.0, 1.0 - fall / 800))
        else:
            result = _event_set_result(phase5_powers=(0.3, 0.9, 0.9 - fall / 800))
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        if arm == "test_a":
            hit = any(
                "Test-A power on the final curve is not monotone" in b for b in _blockings(verdict)
            )
        else:
            hit = _demoted_by(verdict, "Phase-5 power is not monotone") == {1, 4, 6}
        assert hit is flagged

    @pytest.mark.parametrize(
        ("name", "key"),
        [
            ("pass1_curve", "rho_star"),
            ("final_curve", "rho_star"),
            ("final_curve", "phase5_rho_star"),
        ],
    )
    def test_a_stored_rho_star_is_where_its_points_cross(
        self, verdict_dir: Path, config_path: Path, name: str, key: str
    ) -> None:
        """The threshold and both floors are measured at these; they were read as stored (LB1)."""
        result = _mutated_event_set(**{f"{name}.{key}": 3.9e-4})
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(
            f"its {name}'s {key} is 0.00039, but its points cross" in r for r in _refusals(verdict)
        )

    def test_a_moved_point_moves_the_crossing(self, verdict_dir: Path, config_path: Path) -> None:
        """One power changed where the final curve crosses 0.80, every stored value left alone."""
        result = _event_set_result()
        result["final_curve"]["points"][_RHO_W_INDEX - 1]["test_a_power"] = 0.6
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any("its final_curve's rho_star is" in r for r in _refusals(verdict))

    def test_a_curve_with_a_zero_rho_is_not_read(self) -> None:
        """A non-positive ρ has no log; the guard demotes such a curve (pass B, past the cap)."""
        from gcpsig.controls.runners.aggregator import _outcome8_set_failure

        result = _outcome8_set_result()
        result["curve"]["points"][-1]["rho"] = 0.0
        demotion = _outcome8_set_failure({"result": result})
        assert demotion is not None and "not recorded" in demotion

    @pytest.mark.parametrize("profile", sorted(_O8_PROFILES))
    def test_each_outcome8_profile_derives_as_written(self, profile: str) -> None:
        """The producer's rule, which the gate re-derives with, against the hand-derived flags."""
        from gcpsig.controls.runners.event_set_calibration import derive_outcome8_window

        test_a, phase5, flags = _O8_PROFILES[profile]
        window = derive_outcome8_window(
            _O8_GRID,
            test_a,
            phase5,
            alpha=0.05,
            target_power=0.8,
            deflation_visibility=0.10,
            monotonic_tolerance=0.05,
            n_replicates=_O8_N,
        )
        assert {
            "harness_informative": window.harness_informative,
            "phase5_monotonic": window.phase5_monotonic,
            "clean_window_exists": window.clean_window_exists,
            "detection_at_grid_floor": window.detection_at_grid_floor,
            "detection_found": window.detection_rho is not None,
        } == flags
        # The bounds, against this file's own crossing rule, which the fixture stores (LB5).
        assert window.detection_rho == _first_crossing(_O8_GRID, list(phase5), 0.8)
        # Strict: §6.8(v)(b) calls a Test-A rate at the bar null (review, chunk 4, I3).
        assert window.deflation_rho == _first_crossing(_O8_GRID, list(test_a), 0.10, strict=True)

    @pytest.mark.parametrize("name", ["curve", "dual_c1"])
    def test_the_outcome8_curve_points_are_the_registered_grid(
        self, verdict_dir: Path, config_path: Path, name: str
    ) -> None:
        """The flags are read off these points; only the echo's grid was audited (L1)."""
        result = _outcome8_set_result()
        result[name]["points"] = result[name]["points"][:-1]
        _write(verdict_dir / "outcome8_set.json", _envelope(OUTCOME8_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(f"its {name}'s points are at" in r for r in _refusals(verdict))

    def test_a_selection_of_zero_replicates_is_refused_not_raised(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """It divided by zero inside the rule and escaped as ZeroDivisionError (L2)."""
        result = _event_set_result()
        result["selection"].update(
            n_replicates=0,
            power_rejections_by_c={k: [] for k in result["selection"]["power_rejections_by_c"]},
        )
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any("cannot be re-derived" in b for b in _blockings(verdict))
        assert any("the §9.1 selection ran" in r for r in _refusals(verdict))

    @pytest.mark.parametrize("failed", [None, _MISSING_FIELD, "false"])
    def test_a_selection_faulted_only_in_its_failed_flag_names_it(
        self, verdict_dir: Path, config_path: Path, failed: Any
    ) -> None:
        """It printed "selected_c=0.5 is not a c of the registered grid" of c = 0.5 (L3)."""
        result = _event_set_result()
        if failed is _MISSING_FIELD:
            del result["selection"]["selection_failed"]
        else:
            result["selection"]["selection_failed"] = failed
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        selection = [b for b in _blockings(verdict) if "§9.1 selection" in b]
        assert len(selection) == 1 and "selection_failed=" in selection[0], selection
        assert "is not a c of the registered grid" not in selection[0]

    def test_an_alias_key_does_not_rewrite_the_selection_record(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """ "0.50" beside "0.5" collapsed onto 0.5, last one winning (past the cap)."""
        result = _event_set_result()
        result["selection"]["power_by_c"]["0.50"] = result["selection"]["power_by_c"]["0.5"]
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any("cannot be re-derived" in b for b in _blockings(verdict))

    @pytest.mark.parametrize("commit", ["", "   ", 12345, None])
    def test_a_commit_that_names_nothing_is_reported_as_itself(
        self, verdict_dir: Path, config_path: Path, commit: Any
    ) -> None:
        """It printed the sentinel 'unknown' and blamed the runner, which never writes these (L5)."""
        envelope = _envelope(XOR_ABLATION_CONTROL_ID, _xor_ablation_result())
        envelope["git_commit"] = commit
        _write(verdict_dir / "xor_ablation.json", envelope)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        git = [r for r in _refusals(verdict) if "git commit audit" in r]
        assert len(git) == 1 and f"git_commit={commit!r}" in git[0], git
        assert repr(GIT_COMMIT_UNAVAILABLE) not in git[0]

    @pytest.mark.parametrize("passed", [_MISSING_FIELD, None, "true"])
    def test_a_xor_verdict_without_passed_is_not_recorded(
        self, verdict_dir: Path, config_path: Path, passed: Any
    ) -> None:
        """C2's split never reached §6.8.4: an absent field read "failed (passed=False)"."""
        result = _xor_ablation_result()
        if passed is _MISSING_FIELD:
            del result["passed"]
        else:
            result["passed"] = passed
        _write(verdict_dir / "xor_ablation.json", _envelope(XOR_ABLATION_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert _demoted_by(verdict, f"{XOR_ABLATION_CONTROL_ID} verdict not recorded") == {
            1,
            4,
            6,
            12,
        }
        assert _demoted_by(verdict, "failed (passed=False)") == set()

    def test_a_directory_named_like_a_verdict_raises_value_error(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """It escaped as IsADirectoryError (past the cap)."""
        (verdict_dir / "old.json").mkdir()
        with pytest.raises(ValueError):
            aggregate_verdicts(verdict_dir, config_path)


#: The median rule's exact 5% edge, found by stepping one quartile an ulp at a time: at these
#: inputs ``median_relative_se`` returns exactly 0.05, and one ulp further it returns more.
#: ``_EDGE_200``'s quartiles bracket its median: the rule refuses a median outside its own IQR, which
#: type-7 quartiles cannot produce. It was (1.0, 0.0, 0.7610917482059234), median above q3, until
#: 2026-10-30 (the ``controls/`` round, chunk 1, lens 3, past its cap).
_EDGE_200 = (1.0, 0.5, 1.2610917482059234)  # median, q1, q3 at n = 200 (the threshold)
_EDGE_400 = (1.0, 0.0, 1.0763462725230655)  # at n = 400 (the Phase-5 floor)
_EDGE_AUCS = [0.5499999999999999, 0.5499999999999999, 0.6, 0.6222035029807026, 0.6222035029807026]


class TestTheChunk2Campaign:
    """Survivors of the chunk-2 mutation campaign (Atlas ``1012389``, 464 mutants at ``933c39d``),
    each closed here after it survived a replay against HEAD's tests.

    The oracle is named in each test: §7.4's table, the registered inclusive bounds (at least
    0.80, at most 5%), or the rule's own definition.
    """

    def test_the_outcome_names_are_7_4s(self) -> None:
        """Every key of ``_OUTCOME_NAMES`` moved ±1 survived: 24 mutants. §7.4 is the oracle."""
        import re

        from gcpsig.controls.runners.aggregator import _OUTCOME_NAMES

        text = (Path(__file__).resolve().parents[3] / "docs" / "pre_registration.md").read_text()
        section = text.split("### 7.4 Named outcomes", 1)[1].split("\n### ", 1)[0]
        names = {
            int(m.group(1)): re.sub(r" \(added [0-9-]+\)$", "", m.group(2))
            for m in re.finditer(r"^(\d+)\. \*\*(.+?)\*\*", section, re.M)
        }
        assert names == _OUTCOME_NAMES

    def test_the_lock_in_verdict_is_frozen(self) -> None:
        """A record altered after the gate built it is a different record (``frozen`` survived)."""
        verdict = LockInVerdict(False, [], [], {}, {}, {}, True, [], True, True)
        with pytest.raises(dataclasses.FrozenInstanceError):
            verdict.lock_in_permitted = True  # type: ignore[misc]  # the write under test

    @pytest.mark.parametrize(
        ("dates", "refused"),
        [
            (None, True),
            ({"start": "not a date", "end": "1999-01-01"}, True),
            ({"start": "1999-03-01", "end": "1999-03-01"}, False),
        ],
        ids=["missing", "unreadable", "one-day"],
    )
    def test_a_shuffled_event_span_is_read(
        self, verdict_dir: Path, config_path: Path, dates: Any, refused: bool
    ) -> None:
        """Unreadable dates reached no test; a one-day span is not "backwards" (``>`` → ``>=``)."""
        _write(
            verdict_dir / "shuffled_event.json",
            _envelope(
                SHUFFLED_EVENT_CONTROL_ID,
                _uniformity_result(SHUFFLED_EVENT_CONTROL_ID, event_dates=dates),
            ),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        span = [
            r for r in _refusals(verdict) if f"{SHUFFLED_EVENT_CONTROL_ID}: " in r and "dates" in r
        ]
        assert bool(span) is refused, span

    def test_a_final_curve_without_phase5_powers_has_no_phase5_rho_star_to_check(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """The producer computes ρ*_P5 only when every point has a Phase-5 power (LB1's skip)."""
        result = _event_set_result()
        for point in result["final_curve"]["points"]:
            point["phase5_joint_power"] = None
        result["final_curve"]["phase5_rho_star"] = None
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not any("its final_curve's phase5_rho_star" in r for r in _refusals(verdict))

    @pytest.mark.parametrize("rho", [0.0, None], ids=["zero", "null"])
    def test_a_curve_point_without_a_positive_rho_cannot_be_rederived(
        self, verdict_dir: Path, config_path: Path, rho: Any
    ) -> None:
        """``r > 0`` loosened to ``>= 0`` took a log of zero; ``and`` → ``or`` compared None."""
        result = _event_set_result()
        result["final_curve"]["points"][-1]["rho"] = rho
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(
            "its final_curve's rho_star cannot be re-derived" in r for r in _refusals(verdict)
        )

    def test_a_curve_that_never_crosses_agrees_with_a_stored_none(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """No crossing, stored ``None``: the rule agrees (``is None`` → ``is not None`` survived)."""
        result = _event_set_result()
        for point in result["pass1_curve"]["points"]:
            point["test_a_power"] = 0.3
        result["pass1_curve"]["rho_star"] = None
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not any("its pass1_curve's rho_star" in r for r in _refusals(verdict))

    def test_a_phase5_floor_of_two_points_is_refused(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """The floor is one point by definition; this line reached no test."""
        result = _event_set_result()
        floor = result["phase5_floor"]
        floor["points"] = [floor["points"][0], copy.deepcopy(floor["points"][0])]
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any("the Phase-5 floor is not a one-point curve" in r for r in _refusals(verdict))

    @pytest.mark.parametrize("past_edge", [False, True], ids=["at-5pct", "one-ulp-over"])
    @pytest.mark.parametrize("where", ["threshold", "phase5_floor", "testc_floor"])
    def test_the_median_rule_is_inclusive_at_five_percent(
        self, verdict_dir: Path, config_path: Path, where: str, past_edge: bool
    ) -> None:
        """ "At most 5%" (amendment 2026-09-25, eighth entry): ``<=`` → ``<`` survived at all three."""
        result = _event_set_result()

        def over(x: float) -> float:
            return math.nextafter(x, math.inf) if past_edge else x

        if where == "threshold":
            median, q1, q3 = _EDGE_200
            result["threshold"].update(median_mmd=median, mmd_iqr=[q1, over(q3)])
            needle = "the §9.2 threshold's median has a relative standard"
        elif where == "phase5_floor":
            median, q1, q3 = _EDGE_400
            result["phase5_floor"]["points"][0].update(
                median_phase5_joint_mmd=median, phase5_joint_mmd_iqr=[q1, over(q3)]
            )
            needle = "the Phase-5 floor's median has a relative standard"
        else:
            aucs = [*_EDGE_AUCS[:3], over(_EDGE_AUCS[3]), over(_EDGE_AUCS[4])]
            result["testc_floor"].update(aucs=aucs, n_replicates=len(aucs))
            needle = "the Test-C floor's median AUC has a relative standard"
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(needle in r for r in verdict.lock_in_failure_reasons) is past_edge

    @pytest.mark.parametrize(
        ("aucs", "refused"),
        [
            ([0.6], True),  # one AUC has no quartiles; ``>= 2`` → ``>= 1`` raised
            ([0.6, 0.6], False),  # two agree exactly: spread 0; ``> 2``, ``>= 3`` refused it
            ([0.6] * 14 + [float("nan")], True),  # ``and`` → ``or`` read the rest
            # Median 0.638 passes (4.47%); the mean, dragged to 0.53 by three zeros, fails.
            ([0.0, 0.0, 0.0] + [round(0.57 + 0.017 * i, 6) for i in range(12)], False),
            # The registered type-7 quartiles (amendment 2026-09-30) read 4.90% and pass; the
            # "exclusive" method would read 5.60% and refuse (vacuity lens, chunk 4, carried item).
            ([round(0.6 + 0.0175 * i, 6) for i in range(-7, 8)], False),
        ],
        ids=["one", "two-equal", "a-nan", "median-not-mean", "type-7-quartiles"],
    )
    def test_the_test_c_median_is_read_from_every_auc(
        self, verdict_dir: Path, config_path: Path, aucs: list[float], refused: bool
    ) -> None:
        result = _event_set_result()
        result["testc_floor"].update(aucs=aucs, n_replicates=len(aucs))
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        needle = "the Test-C floor's median AUC has a relative standard"
        assert any(needle in r for r in _refusals(verdict)) is refused

    def test_a_threshold_quartile_that_is_not_a_number_fails_closed(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """``or`` → ``and`` handed None to the rule, which raised."""
        result = _mutated_event_set(**{"threshold.mmd_iqr": [None, 3.566e-4]})
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(
            "the §9.2 threshold's median has a relative standard" in r for r in _refusals(verdict)
        )

    def test_a_one_replicate_selection_is_rederived(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """L2's guard is ``n < 1``; ``n <= 1`` and ``n < 2`` gave up on a readable record."""
        result = _event_set_result()
        grid = [str(float(c)) for c in DEFAULT_C_GRID]
        result["selection"].update(
            n_replicates=1,
            power_by_c={c: (1.0 if c == "0.5" else 0.0) for c in grid},
            type_i_by_c=dict.fromkeys(grid, 0.0),
            power_rejections_by_c={c: [c == "0.5"] for c in grid},
        )
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not any("cannot be re-derived" in b for b in _blockings(verdict))

    @pytest.mark.parametrize("bad", ["decisions-as-a-dict", "a-nan-power"])
    def test_a_malformed_selection_record_says_so(
        self, verdict_dir: Path, config_path: Path, bad: str
    ) -> None:
        """Both reached the rule under their mutants, with another message or an exception."""
        result = _event_set_result()
        if bad == "decisions-as-a-dict":
            result["selection"]["power_rejections_by_c"]["0.5"] = {}
        else:
            result["selection"]["power_by_c"]["0.5"] = float("nan")
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any("not a number or a list of booleans" in b for b in _blockings(verdict))

    @pytest.mark.parametrize("arm", ["test_a", "phase5"])
    def test_power_of_exactly_the_target_at_rho_w_passes(
        self, verdict_dir: Path, config_path: Path, arm: str
    ) -> None:
        """ "At least 0.80" (§6.8 item 3): 640 of 800 at ρ_w passes (``>=`` → ``>`` survived)."""
        if arm == "test_a":
            result = _event_set_result(test_a_powers=(0.3, 640 / 800, 1.0))
        else:
            result = _event_set_result(phase5_powers=(0.3, 640 / 800, 1.0))
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        if arm == "test_a":
            assert not any("§6.8.3's set-level power gate" in b for b in _blockings(verdict))
        else:
            assert _demoted_by(verdict, "Phase-5 power at rho_w") == set()

    def test_an_event_set_echo_that_is_not_a_mapping_is_refused_not_raised(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """``or`` → ``and`` spread a non-mapping into the audit and raised ``TypeError``."""
        result = _event_set_result()
        result["config_echo"] = None
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.config_audit_passed


class TestAMissingFieldIsNotAMeasuredFailure:
    """A fail-closed branch reports "not recorded", not a measurement nobody made (review C2).

    Each branch fires on ``is not True``, which includes a missing field, but its text asserted
    False: the recorded §6.8(v)(c) evidence, which predates ``harness_informative``, would have been
    reported as "the harness never rejected" though its Phase-5 power reaches 1.00.
    """

    def test_the_absent_sentinel_renders_stably(self, verdict_dir: Path, config_path: Path) -> None:
        result = _uniformity_result(PSEUDORANDOM_CONTROL_ID)
        del result["config_echo"]["seed"]
        _write(verdict_dir / "pseudorandom.json", _envelope(PSEUDORANDOM_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        refusals = _refusals(verdict)
        assert any(f"{PSEUDORANDOM_CONTROL_ID}.seed" in r and "<absent>" in r for r in refusals)
        assert not any("object at" in r for r in verdict.lock_in_failure_reasons)
        # The narrative tag is passed bare, so the separator is not doubled (": :").
        assert any(r.startswith("REFUSAL: config audit: §6.8.1.seed") for r in refusals)
        assert not any(": :" in r for r in refusals)

    def test_a_test_a_arm_without_passed_is_not_recorded(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        result = _uniformity_result(PSEUDORANDOM_CONTROL_ID)
        del result["passed"]
        _write(verdict_dir / "pseudorandom.json", _envelope(PSEUDORANDOM_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        blocking = [b for b in _blockings(verdict) if PSEUDORANDOM_CONTROL_ID in b]
        # The flag is missing, not a measured failure; the re-derivation also names it, since a
        # verdict whose flag its replicates do not give blocks (null_control_verdict, 2026-11-30).
        assert any("not recorded" in b for b in blocking)
        assert not any("not uniform" in b for b in blocking)

    def test_a_phase5_arm_without_its_field_is_not_recorded(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        result = _uniformity_result(SHUFFLED_EVENT_CONTROL_ID)
        del result["phase5_passed"]
        _write(verdict_dir / "shuffled_event.json", _envelope(SHUFFLED_EVENT_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert _demoted_by(verdict, "Phase-5 arm not recorded") == {1, 4, 6, 8}
        assert _demoted_by(verdict, "phase5_passed=False") == set()

    def test_a_curve_run_without_its_phase5_arm_says_so(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        result = _event_set_result(phase5_powers=(0.1, 0.3, 0.85))
        result["final_curve"]["config_echo"]["with_phase5"] = False
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, result))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert _demoted_by(verdict, "no Phase-5 arm") == {1, 4, 6}
        assert _demoted_by(verdict, "Phase-5 power at rho_w") == set()

    def test_a_phase4_control_without_its_arms_says_not_recorded(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        result = _phase4_enrichment_result()
        del result["type_i"]["passed"]
        del result["positive"]["discrimination_passed"]
        _write(
            verdict_dir / "phase4_enrichment_control.json",
            _envelope(PHASE4_ENRICHMENT_CONTROL_ID, result),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert _demoted_by(verdict, "§6.8.5(a) Type-I not recorded") == {1, 4, 5, 13}
        # Every consumer is demoted, so (b)'s record has no reachable outcome to speak for.
        assert not any("§6.8.5(b)" in w for w in _warnings(verdict))

    def test_a_positive_arm_without_its_field_says_not_recorded(self) -> None:
        from gcpsig.controls.runners.aggregator import _warning_entries_for_phase4_control

        result = _phase4_enrichment_result()
        del result["positive"]["discrimination_passed"]
        entries = _warning_entries_for_phase4_control(
            {5: True}, {PHASE4_ENRICHMENT_CONTROL_ID: {"result": result}}
        )
        assert len(entries) == 1 and "not recorded" in entries[0]
        assert "did not discriminate" not in entries[0]


# ---------------------------------------------------------------------------
# Every pass-through gate failing at once
# ---------------------------------------------------------------------------


class TestAllCalibrationFail:
    def test_every_demoting_gate_failing_leaves_only_2_3_9_10_and_11(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """Every demoting row at once: lock-in still proceeds, and only 2, 3, 9, 10 and 11 survive.

        Outcome 3 joined the survivors on 2026-09-26 (amendment, fourth entry): with its Phase-4
        arm removed it reads Test D alone, and no demoting row reads Test D — a Phase-3
        calibration failure blocks lock-in instead.

        Outcomes 9 and 10 joined them on 2026-12-06, when they left the gate's not-yet-implementable
        table (``docs/preregistration_design_notes.md`` 2026-12-06, second entry, fork B): §10's
        table names neither in any row, so no failing row reaches them; they were unreachable here
        only because the gate held them with no control named. Outcome 7 stays out, by §6.8.6's
        validation rows, which fail here. Oracle: §10's table, read row by row.

        This pinned the contested reading that a failed §6.8.1/§6.8.2 Test-A arm demotes (K1); the
        Test-A arms now block, so they are not among the failures here. It was named "2, 8 and 11"
        while asserting {2, 11}, and failed only four of the rows (review C7).
        """
        from gcpsig.controls.runners.aggregator import _collect_pass_through_failures

        for control_id, name in (
            (PSEUDORANDOM_CONTROL_ID, "pseudorandom.json"),
            (SHUFFLED_EVENT_CONTROL_ID, "shuffled_event.json"),
        ):
            _write(
                verdict_dir / name,
                _envelope(control_id, _uniformity_result(control_id, phase5_passed=False)),
            )
        _write(
            verdict_dir / "outcome8_set.json",
            _envelope(OUTCOME8_SET_CONTROL_ID, _outcome8_set_result(profile="dead")),
        )
        _write(
            verdict_dir / "phase4_enrichment_control.json",
            _envelope(PHASE4_ENRICHMENT_CONTROL_ID, _phase4_enrichment_result(type_i_passed=False)),
        )
        # A Phase 5 that never reaches 0.80 fails the arm and leaves no floor, so both of the
        # event set's Phase-5 rows fail (the floor's row since amendment 2026-11-12).
        event_set = _event_set_result(phase5_powers=(0.1, 0.3, 0.79))
        event_set["phase5_floor"] = None
        _write(verdict_dir / "event_set.json", _envelope(EVENT_SET_CONTROL_ID, event_set))
        _write(
            verdict_dir / "xor_ablation.json",
            _envelope(XOR_ABLATION_CONTROL_ID, _xor_ablation_result(passed=False)),
        )
        _write(
            verdict_dir / "genuineness_validation.json",
            _envelope(GENUINENESS_VALIDATION_CONTROL_ID, _genuineness_validation_result(held=0)),
        )
        _write(
            verdict_dir / "genuineness_validation_period.json",
            period_arm_records.envelope(carrier=period_arm_records.holds_of(0)),
        )
        _write(
            verdict_dir / "generator_iii.json",
            _envelope(GENERATOR_III_CONTROL_ID, _generator_result("iii", profile="all_fail")),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        # Every row of the map is failing, so the name's "every" is true.
        assert set(_collect_pass_through_failures(verdict.verdicts)) == set(_OUTCOMES_DEPENDING_ON)
        assert set(verdict.reachable_outcomes) == {2, 3, 9, 10, 11}
        assert set(verdict.demoted_by) == set(verdict.unreachable_outcomes)  # each by a control


# ---------------------------------------------------------------------------
# Structural errors
# ---------------------------------------------------------------------------


class TestStructuralErrors:
    def test_missing_verdict_dir_raises(self, tmp_path: Path, config_path: Path) -> None:
        with pytest.raises(FileNotFoundError, match="verdict directory"):
            aggregate_verdicts(tmp_path / "does-not-exist", config_path)

    def test_missing_config_raises(self, verdict_dir: Path, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError, match="config file"):
            aggregate_verdicts(verdict_dir, tmp_path / "missing-config.yaml")

    def test_duplicate_control_id_raises(self, verdict_dir: Path, config_path: Path) -> None:
        # Two verdict files claiming the same control_id is a structural
        # error (the runner directory should have at most one verdict
        # per calibration step).
        _write(
            verdict_dir / "xor_ablation_v2.json",
            _envelope(XOR_ABLATION_CONTROL_ID, _xor_ablation_result()),
        )
        with pytest.raises(ValueError, match="duplicate verdict"):
            aggregate_verdicts(verdict_dir, config_path)

    def test_malformed_json_raises(self, verdict_dir: Path, config_path: Path) -> None:
        (verdict_dir / "bogus.json").write_text("not json{")
        with pytest.raises(ValueError, match="not valid JSON"):
            aggregate_verdicts(verdict_dir, config_path)

    def test_missing_required_field_raises(self, verdict_dir: Path, config_path: Path) -> None:
        # Remove a required envelope field.
        incomplete = _envelope(XOR_ABLATION_CONTROL_ID, _xor_ablation_result())
        incomplete.pop("git_commit")
        # Replace the existing xor_ablation.json rather than adding a second file, which would
        # trip the duplicate-control_id check first.
        (verdict_dir / "xor_ablation.json").unlink()
        _write(verdict_dir / "xor_ablation.json", incomplete)
        with pytest.raises(ValueError, match="missing required fields"):
            aggregate_verdicts(verdict_dir, config_path)


# ---------------------------------------------------------------------------
# §6.9 battery: recognised + audited, but gates nothing
# ---------------------------------------------------------------------------


def _timing_archive_result(*, rejected: bool = True) -> dict[str, Any]:
    """A minimal §6.9.4 verdict result with audited config (alpha, B)."""
    return {
        "control_id": TIMING_ARCHIVE_CONTROL_ID,
        "rejected": rejected,
        "verdict": "consistent with data-handling artefact" if rejected else "not supported",
        "joint_linear_p": 0.001 if rejected else 0.6,
        "joint_linear_statistic": 0.4,
        "config_echo": {"alpha": 0.05, "B": 10_000},
    }


class TestTimingArchiveControlIdInSync:
    def test_aggregator_and_runner_control_id_in_sync(self) -> None:
        from gcpsig.alternatives.timing_archive import CONTROL_ID as RUNNER_ID

        assert TIMING_ARCHIVE_CONTROL_ID == RUNNER_ID


class TestBatteryRecognisedButNotGating:
    def test_timing_archive_verdict_recognised_and_audited_not_gating(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        # Baseline (no §6.9.4 verdict).
        base = aggregate_verdicts(verdict_dir, config_path)
        # Add a §6.9.4 verdict that *rejects* — under §6.8-control polarity a
        # rejection would demote; under §6.9-battery polarity it must not.
        _write(
            verdict_dir / "timing_archive.json",
            _envelope(TIMING_ARCHIVE_CONTROL_ID, _timing_archive_result(rejected=True)),
        )
        after = aggregate_verdicts(verdict_dir, config_path)
        # Recognised (read into the audit trail), provenance audited (no refusal).
        assert TIMING_ARCHIVE_CONTROL_ID in after.verdicts
        assert _refusals(after) == []
        assert after.lock_in_permitted is True
        # Gates nothing: reachability is identical with and without §6.9.4.
        assert after.reachable_outcomes == base.reachable_outcomes
        assert set(after.unreachable_outcomes) == set(base.unreachable_outcomes)

    def test_timing_archive_config_deviation_is_audited(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        # A §6.9.4 verdict whose locked config deviates (B != 10,000) is caught
        # by the config audit — "audited like every verdict".
        bad = _timing_archive_result()
        bad["config_echo"] = {"alpha": 0.05, "B": 5_000}
        _write(verdict_dir / "timing_archive.json", _envelope(TIMING_ARCHIVE_CONTROL_ID, bad))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(
            "config audit" in r and TIMING_ARCHIVE_CONTROL_ID in r for r in _refusals(verdict)
        )


class TestExploratoryAndBatteryNoGate:
    def test_timing_archive_absent_from_demotion_table(self) -> None:
        # §6.9.4 is recognised but enters no gating set: not a demotion gate key,
        # nor any ".phase5"/".synthetic_injection" sub-key.
        for gate_key in _OUTCOMES_DEPENDING_ON:
            assert not gate_key.startswith(TIMING_ARCHIVE_CONTROL_ID)

    def test_exploratory_651_652_absent_from_every_gating_set(self) -> None:
        # §6.9.5/§6.9.6 emit no verdict and gate nothing: no identifier of theirs
        # appears in KNOWN_CONTROL_IDS or the demotion table. Enforced in code,
        # not just intent (the §7.8-supplementary discipline).
        forbidden = ("§6.9.5", "§6.9.6", "day_of_week", "spectral_band")
        for token in forbidden:
            assert all(token not in cid for cid in KNOWN_CONTROL_IDS)
            assert all(token not in gate_key for gate_key in _OUTCOMES_DEPENDING_ON)

    def test_a_demoted_battery_test_leaves_7_9_and_10_reachable(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """Changed 2026-12-06 (it was ``test_outcome_10_reason_refined_to_conjunction``, which read
        Outcome 10's not-yet-implementable reason; 10 left that table the same day). §10's battery
        bullet demotes the *test* that misses its §9.4 target, "excluded from the §7.7 attribution
        rules", and "Any §7.7 signature requiring it is modified": the attributed outcome is not
        made unreachable. With §9.4's battery verdict and §6.9.9's validation both missing, all
        five primary tests are demoted, lock-in proceeds, and 7, 9 and 10 stay reachable.
        Mirror: the all-pass directory, which demotes no test (``TestAllPass``)."""
        (verdict_dir / "battery.json").unlink()
        (verdict_dir / "mask_family_validation.json").unlink()
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        assert set(verdict.demoted_tests) == {"§6.9.1", "§6.9.2", "§6.9.3", "§6.9.4", "§6.9.9"}
        for outcome in (7, 9, 10):
            assert verdict.reachable_outcomes.get(outcome) is True, outcome
            assert outcome not in verdict.demoted_by


# ---------------------------------------------------------------------------
# §6.8.5 Phase-4 enrichment control: (a) and a missing verdict demote, (b) is a reported finding
# ---------------------------------------------------------------------------


class TestPhase4EnrichmentControlMarker:
    def test_the_fixture_carries_the_producers_fields(self) -> None:
        import dataclasses as dc

        from gcpsig.controls.runners.phase4_enrichment_control import (
            Phase4EnrichmentControlResult,
            PositiveControlResult,
            TypeIResult,
        )

        fixture = _phase4_enrichment_result()
        assert set(fixture) == {f.name for f in dc.fields(Phase4EnrichmentControlResult)}
        assert "passed" in {f.name for f in dc.fields(TypeIResult)}
        assert "discrimination_passed" in {f.name for f in dc.fields(PositiveControlResult)}

    def test_marker_includes_13_and_not_3_or_6(self) -> None:
        # The outcomes consuming the Phase-4 enrichment verdict: 1, 4, 5 and, since the
        # 2026-09-25 fourth amendment, 13 (label-free enrichment). Outcome 3 left the set with its
        # Phase-4 arm (2026-09-26, fourth entry) and now reads Test D alone; Outcome 6 is a
        # Phase-5 outcome, reached with or without enrichment.
        assert _OUTCOMES_MISSING_PHASE4_CONTROL == frozenset({1, 4, 5, 13})
        assert not {3, 6} & _OUTCOMES_MISSING_PHASE4_CONTROL

    def test_control_id_in_sync(self) -> None:
        assert PHASE4_ENRICHMENT_CONTROL_ID == _RUNNER_PHASE4_ENRICHMENT_CONTROL_ID
        assert PHASE4_ENRICHMENT_CONTROL_ID in KNOWN_CONTROL_IDS

    def test_an_absent_control_demotes_the_consumers(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """A missing §6.8.5 verdict demotes {1, 4, 5, 13}, as a failed (a) does (review C1).

        It only warned "not run", so deleting a failed verdict restored all five.
        """
        (verdict_dir / "phase4_enrichment_control.json").unlink()
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted
        assert _demoted_by(verdict, PHASE4_ENRICHMENT_CONTROL_ID) == {1, 4, 5, 13}
        assert not any("§6.8.5(b)" in x for x in _warnings(verdict))

    def test_passed_control_clears_warning(self, verdict_dir: Path, config_path: Path) -> None:
        _write(
            verdict_dir / "phase4_enrichment_control.json",
            _envelope(PHASE4_ENRICHMENT_CONTROL_ID, _phase4_enrichment_result()),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted
        assert not any("Phase-4 enrichment" in x or "§6.8.5" in x for x in _warnings(verdict))

    def test_a_type_i_failure_demotes_the_consumers(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """§6.8.5(a): "A Type-I failure demotes the dependent outcomes per §10" (review K5)."""
        _write(
            verdict_dir / "phase4_enrichment_control.json",
            _envelope(PHASE4_ENRICHMENT_CONTROL_ID, _phase4_enrichment_result(type_i_passed=False)),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted
        assert _demoted_by(verdict, "§6.8.5(a)") == {1, 4, 5, 13}
        assert not any("reported finding" in x and "§6.8.5" in x for x in _warnings(verdict))

    def test_a_positive_control_shortfall_is_a_reported_finding(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """§6.8.5(b): "a detectability shortfall is a reported finding, not a calibration failure"."""
        _write(
            verdict_dir / "phase4_enrichment_control.json",
            _envelope(
                PHASE4_ENRICHMENT_CONTROL_ID,
                _phase4_enrichment_result(discrimination_passed=False),
            ),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted
        assert _demoted_by(verdict, "§6.8.5") == set()
        w = [x for x in _warnings(verdict) if "§6.8.5(b)" in x]
        assert len(w) == 1 and "reported finding" in w[0]

    def test_synthetic_stand_in_refuses_lock_in(self, verdict_dir: Path, config_path: Path) -> None:
        _write(
            verdict_dir / "phase4_enrichment_control.json",
            _envelope(
                PHASE4_ENRICHMENT_CONTROL_ID,
                _phase4_enrichment_result(synthetic_stand_in=True),
            ),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert any(
            "synthetic_stand_in" in x and PHASE4_ENRICHMENT_CONTROL_ID in x
            for x in _refusals(verdict)
        )


class TestEventSetIdsInSync:
    def test_event_set_control_ids_in_sync(self) -> None:
        """The aggregator hardcodes these; the producer is authoritative.

        No import cycle requires the literals since ``e404ddb`` (review C4); this pins them anyway.
        """
        from gcpsig.controls.runners import aggregator as agg
        from gcpsig.controls.runners import event_set_calibration as esc

        assert agg.EVENT_SET_CONTROL_ID == esc.CONTROL_ID
        assert agg.OUTCOME8_SET_CONTROL_ID == esc.OUTCOME8_VERDICT_CONTROL_ID
        # N_cal and T* are read from the producer since linear lens L6; the registered values pin
        # both (Appendix A).
        assert (agg.N_CAL, agg.HEADLINE_WINDOW_SECONDS) == (30, 900)
        assert (esc.DEFAULT_N_CAL, esc.DEFAULT_T_SECONDS) == (30, 900)

    def test_the_tuning_set_is_appendix_a(self) -> None:
        from gcpsig.controls.runners.aggregator import TUNING_SET

        text = (Path(__file__).resolve().parents[3] / "docs" / "pre_registration.md").read_text()
        row = next(line for line in text.splitlines() if line.startswith("| Tuning set |"))
        assert f"{TUNING_SET[0]} to {TUNING_SET[1]}" in row


class TestValuesEqualToleranceBand:
    """The comparator's tolerance must absorb float noise and nothing larger.

    ``rel_tol=1e-9`` is not a pre-registered number, and a fixture separating
    ``1e-9`` from ``1.1e-9`` would need a pair differing by 1.05e-9 relative — a
    value the aggregator never sees. Asserting its digits would therefore pin an
    arbitrary choice, which is why a ±10 % mutation of it is a genuine
    equivalence rather than an untested line. There is no absolute tolerance
    since round 6's F3: ``1e-12`` accepted every value in [0, 1e-12] for two
    registered constants, so it was not an equivalence, and
    :meth:`test_the_registered_tiny_constants_are_audited` pins its absence.

    What the constants must satisfy is a *band*, and that is testable: wide
    enough that JSON round-tripping a locked value never trips the audit, narrow
    enough that a substituted hyperparameter always does. The gap between those
    two is about seven orders of magnitude, which is the real reason ±10 %
    cannot matter — and the reason a tolerance loosened to, say, 1e-3 would be
    caught here rather than silently blinding the config audit.
    """

    @pytest.mark.parametrize("value", [0.05, 1.0, 0.25, 3.0, 300.0, 10000.0])
    def test_json_round_trips_of_locked_values_are_absorbed(self, value: float) -> None:
        from gcpsig.controls.runners.aggregator import _values_equal

        round_tripped = json.loads(json.dumps(value))
        assert _values_equal(round_tripped, value) is True
        # And the adjacent representable floats either side, the worst noise can be.
        assert _values_equal(math.nextafter(value, math.inf), value) is True
        assert _values_equal(math.nextafter(value, -math.inf), value) is True

    @pytest.mark.parametrize(
        ("a", "b"),
        [
            (0.25, 0.5),  # adjacent φ-scaling grid points (LOCKED_PHI_C_GRID)
            (0.5, 1.0),
            (2.0, 3.0),
            (0.05, 0.01),  # a significance level substituted for another
            (10000.0, 1000.0),  # B = 10,000 downgraded an order of magnitude
        ],
    )
    def test_differences_between_distinct_locked_values_are_never_absorbed(
        self, a: float, b: float
    ) -> None:
        from gcpsig.controls.runners.aggregator import _values_equal

        assert _values_equal(a, b) is False
        assert _values_equal(b, a) is False

    @pytest.mark.parametrize(
        ("actual", "registered"),
        [
            (1e-13, 1e-15),
            (0.0, 1e-15),
            (0.0, 2.220446049250313e-16),
            (1e-13, 2.220446049250313e-16),
        ],
    )
    def test_the_registered_tiny_constants_are_audited(
        self, actual: float, registered: float
    ) -> None:
        """The Phase-4 row registers ZERO_TOLERANCE = 1e-15 and SVD_RCOND_FACTOR = eps. An absolute
        tolerance of 1e-12 accepted any value in [0, 1e-12] for both (vacuity lens, 2026-09-26)."""
        from gcpsig.controls.runners.aggregator import _values_equal

        assert _values_equal(actual, registered) is False
        assert _values_equal(json.loads(json.dumps(registered)), registered) is True

    def test_the_tolerance_sits_between_float_noise_and_any_real_difference(self) -> None:
        """The band stated as a band, so a loosened tolerance fails here first.

        1e-6 relative is finer than any distinction the pre-registration draws
        between two values, and coarser than any float noise: a tolerance that
        absorbs it has stopped auditing.
        """
        from gcpsig.controls.runners.aggregator import _values_equal

        assert _values_equal(0.05 * (1 + 1e-6), 0.05) is False
        assert _values_equal(0.05 * (1 + 1e-13), 0.05) is True


class TestValuesEqualTypeMismatch:
    """A config value of the wrong *type* must read as unequal, not crash the audit.

    ``_values_equal`` is the comparator the whole config audit runs on, and every
    case it is exercised through has matching types on both sides — a float against
    a float, a list against a list. Its two ``isinstance(...) and isinstance(...)``
    guards exist for the mixed case, and with ``and`` weakened to ``or`` the
    mismatched half enters a branch that cannot handle it: ``float("linear")``
    raises ValueError, ``len(5)`` raises TypeError. The aggregator would die inside
    the audit instead of reporting the deviation — and a config audit that crashes
    on a bad config is strictly worse than one that fails it, because the refusal
    entry is the artefact a reader acts on.

    A recorded value whose type has drifted is exactly the scenario the audit
    exists for: JSON has no schema, so a runner writing ``"0.05"`` or a scalar
    where a grid belongs is a live possibility.
    """

    @pytest.mark.parametrize(
        ("actual", "expected"),
        [
            ("0.05", 0.05),  # float expected, string recorded
            (None, 0.05),
            ({"a": 1}, 0.05),
            (5, [1.0, 2.0]),  # sequence expected, scalar recorded
            ("1.0,2.0", (1.0, 2.0)),
            (None, (1.0, 2.0)),
            ([1.0, 2.0], 0.05),  # and the mirror image of each
            (0.05, [1.0, 2.0]),
        ],
    )
    def test_mismatched_types_are_unequal_and_do_not_raise(
        self, actual: Any, expected: Any
    ) -> None:
        from gcpsig.controls.runners.aggregator import _values_equal

        assert _values_equal(actual, expected) is False

    def test_matching_types_still_compare_leniently(self) -> None:
        """The guards must not have been widened into always-False either."""
        from gcpsig.controls.runners.aggregator import _values_equal

        assert _values_equal(0.05000000000000001, 0.05) is True
        assert _values_equal([1.0, 2.0], (1.0, 2.0)) is True
        assert _values_equal("linear", "linear") is True
        assert _values_equal([1.0, 2.0, 3.0], (1.0, 2.0)) is False


def _p5_curve(rhos: list[Any], powers: list[Any]) -> dict[str, Any]:
    """A result whose final curve records these rhos and Phase-5 powers."""
    return {
        "final_curve": {
            "points": [
                {"rho": r, "phase5_joint_power": p} for r, p in zip(rhos, powers, strict=True)
            ]
        }
    }


class TestTheCampaignsReadersOnMalformedRecords:
    """The gate's curve readers on records that do not hold what a curve must (cr4b, 2026-10-02).

    Each branch returning "not undefined" or "not recorded" survived the chunk-4 campaign: no test
    gave a reader a malformed record.
    """

    @pytest.mark.parametrize(
        ("result", "undefined"),
        [
            ({"final_curve": None}, False),
            ({"final_curve": {"points": []}}, False),
            (_p5_curve([0.0, 0.5], [0.1, 0.2]), False),  # a non-positive rho
            (_p5_curve([0.1, 0.5], [0.1, None]), False),  # a point without its power
            (_p5_curve([0.1, 0.5], [0.1, 0.2]), True),  # never reaches 0.80
            (_p5_curve([0.1, 0.5], [0.1, 0.9]), False),  # crosses
        ],
        ids=["no_final_curve", "no_points", "rho_zero", "power_missing", "never", "crosses"],
    )
    def test_the_phase5_floor_is_undefined_only_on_a_well_formed_curve_that_never_crosses(
        self, result: dict[str, Any], undefined: bool
    ) -> None:
        from gcpsig.controls.runners import aggregator as agg

        assert agg._phase5_floor_undefined(result) is undefined

    def test_a_d2_power_above_one_is_not_a_power(self) -> None:
        from gcpsig.controls.runners import aggregator as agg

        curve = {"points": [{"phase5_d2_power": 0.5}, {"phase5_d2_power": 1.05}]}
        assert agg._d2_powers(curve) is None
        curve["points"][1]["phase5_d2_power"] = 1.0
        assert agg._d2_powers(curve) == [0.5, 1.0]


class TestGenuinenessValidationRow:
    """§6.8.6's row of §10's map (amendment 2026-10-30, seventh entry; the ``controls/`` round,
    chunk 3, lens 1, K6): a failed or missing verdict demotes every outcome reading the gate
    (ninth entry), and lock-in could pass with the control never run.

    Outcome 7 was not yet implementable on other grounds until 2026-12-06, so Outcome 6 carried the
    row's read; since then 7 is reachable on the all-pass directory and the row demotes it too.
    """

    _NAMED_ON_THE_GATE = (1, 4, 6, 7, 12)

    @staticmethod
    def _rewrite(verdict_dir: Path, result: dict[str, Any]) -> None:
        _write(
            verdict_dir / "genuineness_validation.json",
            _envelope(GENUINENESS_VALIDATION_CONTROL_ID, result),
        )

    def test_the_row_demotes_every_outcome_reading_the_gate(self) -> None:
        """Oracle: §10's map, and §7.4: Outcomes 1, 4, 6 and 12 need the gate to survive and 7
        needs it to trigger (amendment 2026-10-30, ninth entry; lens 3, I3)."""
        row = aggregator._OUTCOMES_DEPENDING_ON[GENUINENESS_VALIDATION_CONTROL_ID]
        assert row == frozenset({1, 4, 6, 7, 12})

    def test_a_failed_verdict_demotes_all_of_them(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """Through the lock-in gate, where a named outcome stayed confirmatory on a gate that had
        failed its control."""
        before = aggregate_verdicts(verdict_dir, config_path).reachable_outcomes
        assert set(self._NAMED_ON_THE_GATE) <= set(before), "the fixture must reach them to start"
        self._rewrite(verdict_dir, _genuineness_validation_result(survived=0, held=0))
        reachable = aggregate_verdicts(verdict_dir, config_path).reachable_outcomes
        assert not set(self._NAMED_ON_THE_GATE) & set(reachable)

    def test_a_passing_verdict_keeps_outcome_6(self, verdict_dir: Path, config_path: Path) -> None:
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert 6 in verdict.reachable_outcomes
        assert GENUINENESS_VALIDATION_CONTROL_ID not in aggregator._collect_pass_through_failures(
            verdict.verdicts
        )
        assert not any(GENUINENESS_VALIDATION_CONTROL_ID in r for r in _refusals(verdict))

    def test_a_missing_verdict_demotes_as_a_failed_one_does(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """Oracle: "a missing verdict never scores better than a failed one"."""
        (verdict_dir / "genuineness_validation.json").unlink()
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not set(self._NAMED_ON_THE_GATE) & set(verdict.reachable_outcomes)
        blocked = [*_refusals(verdict), *_blockings(verdict)]
        assert not any(GENUINENESS_VALIDATION_CONTROL_ID in reason for reason in blocked), (
            "§10's row demotes; it does not block lock-in"
        )

    @pytest.mark.parametrize(
        ("counts", "reachable"),
        [
            ({"survived": 181, "held": 200}, False),
            ({"survived": 200, "held": 181}, False),
            ({"survived": 0, "held": 0}, False),
            ({"survived": 182, "held": 200}, False),
            ({"survived": 200, "held": 196}, False),
            ({"survived": 197, "held": 200}, True),
            ({"survived": 200, "held": 197}, True),
            ({"survived": 182, "held": 200, "survived_on": 1805}, True),
            ({"survived": 196, "held": 200, "survived_on": 1804}, False),
            ({"survived": 200, "held": 190, "held_on": 1805}, True),
            ({"survived": 200, "held": 190, "held_on": 1804}, False),
        ],
        ids=[
            "uniform-fails-at-181",
            "carrier-fails-at-181",
            "both-fail",
            "uniform-182-due-and-not-run",
            "carrier-196-due-and-not-run",
            "uniform-passes-at-197",
            "carrier-passes-at-197",
            "uniform-run-on-passes-at-1805",
            "uniform-run-on-fails-at-1804",
            "carrier-run-on-passes-at-1805",
            "carrier-run-on-fails-at-1804",
        ],
    )
    def test_the_two_stage_count_on_its_boundaries(
        self, verdict_dir: Path, config_path: Path, counts: dict[str, int], reachable: bool
    ) -> None:
        """Oracle: the two-stage count, typed from §6.8.6 (amendment 2026-11-30, third entry): 200
        a half, passing at 197 or more and failing at 181 or fewer, otherwise 1,900 and passing at
        1,805 or more. A half between the cuts whose second stage was not run is not a pass, and
        demotes as a failure does. Through the lock-in gate, each arm on each side of each cut."""
        self._rewrite(verdict_dir, _genuineness_validation_result(**counts))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert (6 in verdict.reachable_outcomes) is reachable
        assert (GENUINENESS_VALIDATION_CONTROL_ID in verdict.demoted_by.get(6, ())) is not reachable

    @pytest.mark.parametrize(
        "counts",
        [
            {"survived": 181, "held": 200, "survived_on": 1900},
            {"survived": 197, "held": 200, "survived_on": 1900},
            {"survived": 200, "held": 181, "held_on": 1900},
        ],
        ids=["uniform-failed-then-ran-on", "uniform-passed-then-ran-on", "carrier-failed-ran-on"],
    )
    def test_an_arm_run_on_past_a_decided_first_stage_demotes(
        self, verdict_dir: Path, config_path: Path, counts: dict[str, int]
    ) -> None:
        """A first stage at 181 run on until it reads 1,900 of 1,900 is the forking path the
        stages close: not the registered run, and not read as a pass."""
        self._rewrite(verdict_dir, _genuineness_validation_result(**counts))
        assert 6 not in aggregate_verdicts(verdict_dir, config_path).reachable_outcomes

    @pytest.mark.parametrize(
        "edit",
        [
            {"uniform_survived": 500, "uniform_triggered": 0},
            {"carrier_held": 500},
            {"uniform_replicates": 5},
            {"carrier_replicates": 1900},
            {"uniform_not_applicable": 7},
            {"uniform_survived": 200, "uniform_triggered": 1, "uniform_not_applicable": -1},
            {"uniform_triggered": None},
            {"uniform_survived": 200, "uniform_triggered": 0, "uniform_not_applicable": False},
            {"uniform_es_full": [1.0e-3] * 5},
            {"carrier_es_full": [3.0e-3] * 5},
            {"uniform_es_full": None},
            {"uniform_verdicts": ["survived"] * 199},
            {"carrier_holds": [True] * 150},
            {"uniform_verdicts": ["survived"] * 199 + ["held"]},
            {"carrier_holds": [1] * 200},
            {"carrier_holds": None},
            {"uniform_reading": "failed"},
            {"carrier_reading": "run_on"},
        ],
        ids=[
            "survived-500-of-200",
            "held-500-of-200",
            "five-replicates",
            "carrier-1900-on-a-200-record",
            "verdicts-sum-past-200",
            "negative-count",
            "count-missing",
            "count-a-bool",
            "uniform-stream-of-5",
            "carrier-stream-of-5",
            "stream-missing",
            "uniform-199-replicates",
            "carrier-150-replicates",
            "a-verdict-the-gate-has-not",
            "a-hold-not-a-bool",
            "holds-missing",
            "uniform-reading-not-its-replicates",
            "carrier-reading-not-its-replicates",
        ],
    )
    def test_counts_that_are_not_the_registered_run_demote(
        self, verdict_dir: Path, config_path: Path, edit: dict[str, Any]
    ) -> None:
        """Oracle: the registered stages, read on the replicates and not their echo (lens 3, I5).
        The sibling rule: "a 150-value stream echoing 200 passed"."""
        self._rewrite(verdict_dir, {**_genuineness_validation_result(), **edit})
        assert 6 not in aggregate_verdicts(verdict_dir, config_path).reachable_outcomes

    @pytest.mark.parametrize("echo", [["es_floor"], "es_floor", 7])
    def test_an_echo_that_is_not_a_mapping_demotes_and_does_not_crash(
        self, verdict_dir: Path, config_path: Path, echo: Any
    ) -> None:
        """Oracle: one bad verdict demotes its row; it took down the whole aggregate (lens 3, I8)."""
        self._rewrite(verdict_dir, {**_genuineness_validation_result(), "config_echo": echo})
        assert 6 not in aggregate_verdicts(verdict_dir, config_path).reachable_outcomes

    def test_every_replicate_holding_passes(self, verdict_dir: Path, config_path: Path) -> None:
        """Oracle: 200 of 200 is the registered run at its best, not past it."""
        self._rewrite(verdict_dir, _genuineness_validation_result(survived=200, held=200))
        assert 6 in aggregate_verdicts(verdict_dir, config_path).reachable_outcomes

    def test_exactly_the_rule_passes(self, verdict_dir: Path, config_path: Path) -> None:
        """Oracle: "passes at 197 or more": the boundary is inclusive, in both arms at once."""
        self._rewrite(verdict_dir, _genuineness_validation_result(survived=197, held=197))
        assert 6 in aggregate_verdicts(verdict_dir, config_path).reachable_outcomes

    def test_the_old_rule_s_pass_is_not_a_pass(self, verdict_dir: Path, config_path: Path) -> None:
        """190 of 200 passed until amendment 2026-11-30 (third entry); it now lies between the
        cuts, and with no second stage run it demotes."""
        self._rewrite(verdict_dir, _genuineness_validation_result(survived=190, held=190))
        assert 6 not in aggregate_verdicts(verdict_dir, config_path).reachable_outcomes

    def test_a_passed_flag_the_counts_do_not_give_demotes(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """Oracle: the module's rule, "a stored flag is a report"."""
        self._rewrite(
            verdict_dir, {**_genuineness_validation_result(survived=100, held=200), "passed": True}
        )
        assert 6 not in aggregate_verdicts(verdict_dir, config_path).reachable_outcomes

    def test_a_passed_flag_below_its_counts_demotes(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """Oracle: as above, the other way. A verdict that disagrees with itself is not read."""
        self._rewrite(verdict_dir, {**_genuineness_validation_result(), "passed": False})
        assert 6 not in aggregate_verdicts(verdict_dir, config_path).reachable_outcomes

    @pytest.mark.parametrize("counts", [{"uniform_survived": None}, {"carrier_held": "196"}])
    def test_counts_not_recorded_demote(
        self, verdict_dir: Path, config_path: Path, counts: dict[str, Any]
    ) -> None:
        """Oracle: an unreadable count is not a measured pass."""
        self._rewrite(verdict_dir, {**_genuineness_validation_result(), **counts})
        assert 6 not in aggregate_verdicts(verdict_dir, config_path).reachable_outcomes

    @pytest.mark.parametrize("change", [{"es_floor": 1e-5}, {"c_phi": 1.0}])
    def test_a_verdict_read_at_another_floor_or_c_demotes(
        self, verdict_dir: Path, config_path: Path, change: dict[str, Any]
    ) -> None:
        """Oracle: the event-set verdict's threshold. A floor chosen low enough passes anything."""
        self._rewrite(verdict_dir, _genuineness_validation_result(**change))
        assert 6 not in aggregate_verdicts(verdict_dir, config_path).reachable_outcomes

    def test_a_verdict_made_under_the_floor_reading_is_refused(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """Oracle: amendment 2026-11-19, second entry. A verdict written before it echoes no cut:
        its arms were read against the floor, which is not the gate the main set will be read
        by."""
        result = _genuineness_validation_result()
        del result["config_echo"]["attenuation_cut"]
        self._rewrite(verdict_dir, result)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(GENUINENESS_VALIDATION_CONTROL_ID in r for r in _refusals(verdict))

    @pytest.mark.parametrize(
        "change",
        [
            {"rho": 1.0},
            {"carrier_delta_sigma": 5.0},
            # The rule until amendment 2026-11-30 (third entry), written as a count.
            {"count": {**_TWO_STAGE, "pass_at": 190, "fail_at": 189}},
            {"count": {**_TWO_STAGE, "second": 1000, "second_pass_at": 950}},
            {"n_eggs": 12},
            {"seed": 1},
            {"streams": {"uniform": 1, "carrier": 2}},
            {"attenuation_cut": 0.5},
        ],
    )
    def test_a_registered_value_off_the_echo_is_refused(
        self, verdict_dir: Path, config_path: Path, change: dict[str, Any]
    ) -> None:
        """Oracle: Appendix A's row and §11's streams, through the config audit."""
        self._rewrite(verdict_dir, _genuineness_validation_result(**change))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(GENUINENESS_VALIDATION_CONTROL_ID in r for r in _refusals(verdict))


class TestGenuinenessPeriodArmRow:
    """§10's §6.8.6 row on the period arm (amendment 2026-11-30, third entry): "a failure of either
    half of either arm (central or period), or either verdict missing | demotes 1, 4, 6, 7, 12".

    Driven through :func:`aggregate_verdicts` on the all-pass directory, whose period arm is planted
    at the real counts (``period_arm_records``) on its period floors' verdict. Each demotion is
    typed in ``demoted_by`` with the arm's own key, beside the central arm's; each case has a
    mirror that does not demote. Outcome 6 carries the row's read where 7 is not yet evaluable.
    """

    _ROW = frozenset({1, 4, 6, 7, 12})

    @staticmethod
    def _rewrite(verdict_dir: Path, envelope: dict[str, Any] | None) -> None:
        path = verdict_dir / "genuineness_validation_period.json"
        if envelope is None:
            path.unlink()
        else:
            _write(path, envelope)

    @staticmethod
    def _demoted(verdict: LockInVerdict, key: str) -> set[int]:
        return {o for o, keys in verdict.demoted_by.items() if key in keys}

    def test_the_row_is_the_central_arm_s(self) -> None:
        """Oracle: §10's table, typed: the one row covers both arms."""
        assert aggregator._OUTCOMES_DEPENDING_ON[GENUINENESS_PERIOD_CONTROL_ID] == self._ROW
        assert aggregator._OUTCOMES_DEPENDING_ON[GENUINENESS_VALIDATION_CONTROL_ID] == self._ROW
        assert GENUINENESS_PERIOD_CONTROL_ID in KNOWN_CONTROL_IDS

    def test_a_passing_verdict_demotes_nothing(self, verdict_dir: Path, config_path: Path) -> None:
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert {1, 4, 6, 12} <= set(verdict.reachable_outcomes)
        assert self._demoted(verdict, GENUINENESS_PERIOD_CONTROL_ID) == set()
        assert not any(GENUINENESS_PERIOD_CONTROL_ID in r for r in _refusals(verdict))

    def test_a_missing_verdict_demotes_the_row_and_does_not_block(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """Oracle: "or either verdict missing"; a missing verdict never scores better than a
        failed one, and §10's row demotes, it does not block."""
        self._rewrite(verdict_dir, None)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert self._demoted(verdict, GENUINENESS_PERIOD_CONTROL_ID) == self._ROW
        assert self._demoted(verdict, GENUINENESS_VALIDATION_CONTROL_ID) == set()
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        assert not {1, 4, 6, 12} & set(verdict.reachable_outcomes)

    @pytest.mark.parametrize(
        ("uniform", "carrier", "demotes"),
        [
            ((181, None), (200, None), True),
            ((200, None), (181, None), True),
            ((197, None), (197, None), False),
            ((182, 1805), (200, None), False),
            ((200, None), (190, 1804), True),
        ],
        ids=[
            "uniform-fails-at-181",
            "carrier-fails-at-181",
            "both-pass-at-197",
            "uniform-runs-on-and-passes-at-1805",
            "carrier-runs-on-and-fails-at-1804",
        ],
    )
    def test_either_half_failing_demotes_the_row(
        self,
        verdict_dir: Path,
        config_path: Path,
        uniform: tuple[int, int | None],
        carrier: tuple[int, int | None],
        demotes: bool,
    ) -> None:
        """Oracle: the two-stage count typed from §6.8.6, on each half, at the real counts."""
        envelope = period_arm_records.envelope(
            uniform=period_arm_records.holds_of(*uniform),
            carrier=period_arm_records.holds_of(*carrier),
        )
        self._rewrite(verdict_dir, envelope)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert self._demoted(verdict, GENUINENESS_PERIOD_CONTROL_ID) == (
            set(self._ROW) if demotes else set()
        )
        assert (6 in verdict.reachable_outcomes) is not demotes

    def test_each_arm_is_named_apart_and_both_when_both_fail(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """§10 reports a demoted outcome "naming the failed control": the central arm's failure
        names the central arm only, and with both failed both are named."""
        _write(
            verdict_dir / "genuineness_validation.json",
            _envelope(GENUINENESS_VALIDATION_CONTROL_ID, _genuineness_validation_result(held=0)),
        )
        central = aggregate_verdicts(verdict_dir, config_path)
        assert central.demoted_by[6] == (GENUINENESS_VALIDATION_CONTROL_ID,)
        self._rewrite(verdict_dir, None)
        both = aggregate_verdicts(verdict_dir, config_path)
        assert set(both.demoted_by[6]) == {
            GENUINENESS_VALIDATION_CONTROL_ID,
            GENUINENESS_PERIOD_CONTROL_ID,
        }

    @pytest.mark.parametrize(
        "edit",
        [
            "a-record-s-hold-flipped",
            "a-half-s-reading-rewritten",
            "passed-rewritten",
            "a-record-dropped",
            "read-at-another-c",
            "read-at-other-floors",
            "on-another-registry",
            "on-the-calendar",
            "223-read",
            "a-subset-the-cap-excludes-hidden",
        ],
    )
    def test_a_verdict_that_does_not_read_demotes(
        self, verdict_dir: Path, config_path: Path, edit: str
    ) -> None:
        """Unreadable demotes as missing does. Oracle: the records, re-read; and the floors, c, N,
        registry and events of the period floors' and event-set verdicts. An arm read on the
        calendar's events, which the floors no longer read (amendment 2026-12-08, twenty-ninth
        entry), is an arm on another event set."""
        envelope = period_arm_records.envelope()
        result = envelope["result"]
        if edit == "a-record-s-hold-flipped":
            result["records"]["uniform"][10]["held"] = False
        elif edit == "a-half-s-reading-rewritten":
            result["halves"]["carrier"]["reading"] = "failed"
        elif edit == "passed-rewritten":
            result["passed"] = False
        elif edit == "a-record-dropped":
            result["records"]["carrier"].pop()
        elif edit == "read-at-another-c":
            result["config_echo"]["c_phi"] = 1.0
        elif edit == "read-at-other-floors":
            result["config_echo"]["floor_keep"] = 1.0e-3
        elif edit == "on-another-registry":
            result["config_echo"]["registry_sha256"] = "1" * 64
        elif edit == "on-the-calendar":
            result["config_echo"]["registry_sha256"] = None
            result["config_echo"]["calendar_sha256"] = "0" * 64
        elif edit == "a-subset-the-cap-excludes-hidden":
            # The fixture's years hold 29 of 464 events each, nothing over the cap; a disclosure
            # that is not what its years give does not read (the owner's decision of 2026-12-03).
            assert result["cap_excluded"] == []
            year = {"family": "calendar_year", "name": "year-2011", "events": 47, "of": 464}
            result["cap_excluded"] = [{**year, "share": 47 / 464}]
        else:
            result["config_echo"]["left"] = {}
        self._rewrite(verdict_dir, envelope)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert self._demoted(verdict, GENUINENESS_PERIOD_CONTROL_ID) == self._ROW

    @pytest.mark.parametrize(("scale", "demotes"), [(2.0, True), (1.0, False)])
    def test_a_verdict_read_at_floors_the_period_floors_do_not_give_demotes(
        self, verdict_dir: Path, config_path: Path, scale: float, demotes: bool
    ) -> None:
        """A verdict that reads as itself, its records planted at twice the floors, validated a
        gate at another floor than the one the archive's gate reads. Oracle: the period floors'
        verdict's floors; the mirror at the floors themselves passes. (Editing only the echo's
        floor is caught by the records' own floor, so it could not show the gate reads the floors'
        verdict: that mutant survived.)"""
        self._rewrite(verdict_dir, period_arm_records.envelope(floor_scale=scale))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert self._demoted(verdict, GENUINENESS_PERIOD_CONTROL_ID) == (
            set(self._ROW) if demotes else set()
        )

    @pytest.mark.parametrize(
        "change",
        [
            {"stream": 6_862},
            {"uniform_multiple": 1.0},
            {"carrier_delta_sigma": 0.2},
            {"n_permutations": 1_000},
            {"count": {**_TWO_STAGE, "pass_at": 190, "fail_at": 189}},
            {"attenuation_cut": 0.5},
            {"seed": 1},
        ],
    )
    def test_a_registered_value_off_the_echo_is_refused(
        self, verdict_dir: Path, config_path: Path, change: dict[str, Any]
    ) -> None:
        """Oracle: §6.8.6's period arm and Appendix A's row, through the config audit."""
        envelope = period_arm_records.envelope()
        envelope["result"]["config_echo"].update(change)
        self._rewrite(verdict_dir, envelope)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert any(GENUINENESS_PERIOD_CONTROL_ID in r for r in _refusals(verdict))


class TestTheLockRecord:
    """Oracle: the Lock-in clause as amended 2026-11-13 (third entry). After K the gate reads
    the verdict files K recorded and no others; the record is built here from the fixture
    directory, then the directory is changed under it."""

    def test_the_recorded_directory_adds_no_refusal(
        self, verdict_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """With the record the gate reads K's registered.yaml too (s1-registered-values), so K's
        real file is given, its unbuilt producers stood in; the comment stand-in was enough until
        2026-11-29, when the record's file was the only one read."""
        stand_in_unbuilt_producers(monkeypatch)
        registered, record = _k_files(verdict_dir, tmp_path)
        verdict = aggregate_verdicts(verdict_dir, registered, lock_record=record)
        assert not any("lock record" in r for r in verdict.lock_in_failure_reasons)
        assert verdict.lock_in_permitted

    @pytest.mark.parametrize("change", ["edited", "added", "removed"])
    def test_a_directory_that_differs_from_the_record_is_refused(
        self, verdict_dir: Path, tmp_path: Path, change: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        stand_in_unbuilt_producers(monkeypatch)
        config_path, record = _k_files(verdict_dir, tmp_path)
        target = verdict_dir / "xor_ablation.json"
        if change == "edited":
            doc = json.loads(target.read_text())
            doc["notes"] = "re-run"
            target.write_text(json.dumps(doc))
        elif change == "added":
            (verdict_dir / "extra.json").write_text(
                json.dumps({**json.loads(target.read_text()), "control_id": "§unknown"})
            )
        else:
            target.unlink()
        verdict = aggregate_verdicts(verdict_dir, config_path, lock_record=record)
        assert any(r.startswith("REFUSAL: lock record:") for r in _refusals(verdict))
        assert not verdict.lock_in_permitted

    def test_without_a_record_it_is_not_read(self, verdict_dir: Path, config_path: Path) -> None:
        """Before K there is none, and the gate's verdict is what it is written from."""
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not any("lock record" in r for r in verdict.lock_in_failure_reasons)


def _registered_refusals(verdict: LockInVerdict) -> list[str]:
    return [r for r in _refusals(verdict) if r.startswith("REFUSAL: registered.yaml:")]


class TestTheRegisteredValues:
    """Oracle: the Lock-in clause and §9's preamble ("The selected values are written into
    configs/registered.yaml"): after K every value in the file is what its producer's verdict gives.
    The file is written by the real writer from the fixture directory, then changed by editing its
    text, as a hand edit would, and the gate is run on it through ``aggregate_verdicts``."""

    @pytest.fixture
    def k_files(
        self, verdict_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> tuple[Path, Path]:
        stand_in_unbuilt_producers(monkeypatch)
        return _k_files(verdict_dir, tmp_path)

    def test_k_s_own_file_adds_no_refusal(
        self, verdict_dir: Path, k_files: tuple[Path, Path]
    ) -> None:
        registered, record = k_files
        verdict = aggregate_verdicts(verdict_dir, registered, lock_record=record)
        assert verdict.registered_audit_passed is True
        assert verdict.registered_mismatches == ()
        assert _registered_refusals(verdict) == []
        assert verdict.lock_in_permitted

    @pytest.mark.parametrize(
        ("pattern", "replacement", "key"),
        [
            (r"(?m)^c_phi: .*$", "c_phi: 1.0", "c_phi"),
            (r"(?m)^effect_threshold: .*$", "effect_threshold: 0.0003", "effect_threshold"),
            (
                r"(?m)^test_b_family_wise: .*$",
                "test_b_family_wise: 'bonferroni'",
                "test_b_family_wise",
            ),
            (r"(?m)^  m_events: .*$", "  m_events: 450", "geometry.m_events"),
            (r"(?m)^  test_c_auc: .*$", "  test_c_auc: 0.6", "floors.test_c_auc"),
        ],
    )
    def test_a_value_its_producer_does_not_give_refuses(
        self,
        verdict_dir: Path,
        k_files: tuple[Path, Path],
        pattern: str,
        replacement: str,
        key: str,
    ) -> None:
        registered, record = k_files
        text = registered.read_text(encoding="utf-8")
        edited = re.sub(pattern, replacement, text)
        assert edited != text
        registered.write_text(edited, encoding="utf-8")
        verdict = aggregate_verdicts(verdict_dir, registered, lock_record=record)
        assert [m.key for m in verdict.registered_mismatches] == [key]
        assert verdict.registered_audit_passed is False
        assert len(_registered_refusals(verdict)) == 1
        assert not verdict.lock_in_permitted

    def test_a_verdict_changed_after_k_refuses_through_both_files(
        self, verdict_dir: Path, k_files: tuple[Path, Path]
    ) -> None:
        """A re-run's threshold: the record's digest differs, and the file no longer matches it.
        The battery was sized at the threshold K registered, which the re-run no longer gives, so
        its four keys can no longer be composed either, and the gate refuses its verdict (§9.4;
        review round 4, I1)."""
        registered, record = k_files
        path = verdict_dir / "event_set.json"
        doc = json.loads(path.read_text())
        doc["result"]["threshold"]["median_mmd"] = 3.1e-4
        path.write_text(json.dumps(doc))
        verdict = aggregate_verdicts(verdict_dir, registered, lock_record=record)
        assert any(r.startswith("REFUSAL: lock record:") for r in _refusals(verdict))
        battery = {
            "battery.fallback_adopted",
            "battery.joint_false_positive_rate",
            "battery.surviving_tests",
            "battery.minimums",
        }
        mismatched = [m.key for m in verdict.registered_mismatches]
        assert len(mismatched) == 5 and set(mismatched) == {"effect_threshold", *battery}
        # The gate's own reading: a battery that does not read demotes all four of its tests.
        assert {"§6.9.1", "§6.9.2", "§6.9.3", "§6.9.4"} <= set(verdict.demoted_tests)

    def test_with_the_real_producers_the_battery_keys_are_its_verdict_s(
        self, verdict_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Every producer but §9.5's E is built (E's since 2026-12-06 is stood in, and the battery's
        are the real ones): K written from the all-pass directory passes the gate, and once §9.4's
        battery verdict says otherwise, the gate names exactly the key that moved."""
        stand_in_unbuilt_producers(monkeypatch)
        registered, record = _k_files(verdict_dir, tmp_path)
        verdict = aggregate_verdicts(verdict_dir, registered, lock_record=record)
        assert verdict.registered_mismatches == () and verdict.lock_in_permitted
        doc = json.loads((verdict_dir / "battery.json").read_text())
        doc["result"]["surviving_tests"] = ["§6.9.1"]
        (verdict_dir / "battery.json").write_text(json.dumps(doc))
        moved = aggregate_verdicts(verdict_dir, registered, lock_record=record)
        assert [m.key for m in moved.registered_mismatches] == ["battery.surviving_tests"]
        assert not moved.lock_in_permitted

    def test_a_floors_verdict_changed_after_k_refuses_through_both_files(
        self, verdict_dir: Path, k_files: tuple[Path, Path]
    ) -> None:
        """The lock record covers the period-floors verdict: a re-run whose floors differ is refused
        by its digest and by the file's floors no longer matching it."""
        from tests.controls.runners.floors_records import passing_envelope

        registered, record = k_files
        doc = passing_envelope()
        doc["notes"] = "a re-run after K"
        (verdict_dir / "period_floors.json").write_text(json.dumps(doc))
        verdict = aggregate_verdicts(verdict_dir, registered, lock_record=record)
        assert any(r.startswith("REFUSAL: lock record:") for r in _refusals(verdict))
        assert not verdict.lock_in_permitted

    @pytest.mark.parametrize(
        ("registration", "record", "gate"),
        [("b" * 40, "a" * 40, None), ("a" * 40, "a" * 40, "c" * 40)],
        ids=["file-and-record-differ", "file-and-gate-differ"],
    )
    def test_a_file_tied_to_another_r_refuses(
        self,
        verdict_dir: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        registration: str,
        record: str,
        gate: str | None,
    ) -> None:
        stand_in_unbuilt_producers(monkeypatch)
        registered, lock = _k_files(verdict_dir, tmp_path, registration=registration, record=record)
        verdict = aggregate_verdicts(verdict_dir, registered, registration=gate, lock_record=lock)
        assert "registration_commit" in {m.key for m in verdict.registered_mismatches}
        assert not verdict.lock_in_permitted

    def test_once_registered_the_header_s_r_ties_the_file(
        self,
        verdict_dir: Path,
        k_files: tuple[Path, Path],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """With no ``registration`` given the gate reads R from the header, for the import tie and
        for the file alike. Every other test runs on the draft, which records none, so a gate that
        never read the header passed them all (the 2026-11-29 mutant)."""
        registered, record = k_files  # both tied to "a" * 40
        prereg = tmp_path / "pre_registration.md"
        prereg.write_text(
            f"# P\n\n**Companion code:** the registration commit R `{'c' * 40}`\n\n---\n",
            encoding="utf-8",
        )
        monkeypatch.setattr(aggregator, "_PREREG_PATH", prereg)
        verdict = aggregate_verdicts(verdict_dir, registered, lock_record=record)
        assert "registration_commit" in {m.key for m in verdict.registered_mismatches}
        assert verdict.import_tie_passed is False
        assert not verdict.lock_in_permitted

    def test_before_k_the_file_is_not_read(self, verdict_dir: Path, config_path: Path) -> None:
        """Without a record the stand-in is not a registered.yaml, and the gate does not read it."""
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.registered_audit_passed is None
        assert verdict.lock_in_permitted

    def test_after_k_a_file_that_is_not_registered_yaml_raises(
        self, verdict_dir: Path, config_path: Path, k_files: tuple[Path, Path]
    ) -> None:
        _, record = k_files
        with pytest.raises(RegisteredValuesError):
            aggregate_verdicts(verdict_dir, config_path, lock_record=record)


# ---------------------------------------------------------------------------
# §7.6's directional cells, for §10's Test B trigger
# ---------------------------------------------------------------------------


def _cells_path(verdict_dir: Path) -> Path:
    return verdict_dir / "directional_cells_trigger.json"


def _edit_cells(verdict_dir: Path, change: Any) -> None:
    doc = json.loads(_cells_path(verdict_dir).read_text())
    change(doc)
    _cells_path(verdict_dir).write_text(json.dumps(doc))


def _naming_cells(entries: list[str]) -> list[str]:
    return [e for e in entries if DIRECTIONAL_CELLS_CONTROL_ID in e]


class TestTheDirectionalCellsVerdict:
    """The owner's decision of 2026-11-29: §7.6's directional cells re-run at lock-in write a verdict
    the gate recognises and audits, and K's writer reads it. §10 names no demotion for it, so a
    missing or failing verdict blocks lock-in (K cannot register Test B's control without it) and
    demotes nothing. Oracle for what blocks: §10's Test B row as amendment 2026-11-14 (third entry)
    reads it, "each directional cell of §7.6's verification"; the echo's values are the runner's
    registered construction (``test_directional_cells_trigger.py`` pins them)."""

    def test_the_verdict_is_recognised_and_lock_in_is_permitted(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        assert DIRECTIONAL_CELLS_CONTROL_ID in KNOWN_CONTROL_IDS
        assert DIRECTIONAL_CELLS_CONTROL_ID in verdict.verdicts
        assert _naming_cells(verdict.lock_in_failure_reasons) == []

    def test_a_missing_verdict_blocks_and_demotes_nothing(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        clean = aggregate_verdicts(verdict_dir, config_path)
        _cells_path(verdict_dir).unlink()
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert len(_naming_cells(_blockings(verdict))) == 1
        assert _refusals(verdict) == []
        assert verdict.unreachable_outcomes == clean.unreachable_outcomes
        assert verdict.demoted_by == clean.demoted_by

    @pytest.mark.parametrize(
        "change",
        [
            lambda d: d["result"]["cells"][0]["reading"].update(fired=True),
            lambda d: d["result"]["cells"][3]["records"].pop(),
            lambda d: d["result"]["cells"][3]["records"][0]["test_b_p_fwer"].__setitem__(0, 0.06),
            lambda d: d["result"].update(any_fired=True),
        ],
        ids=["a_reading_off_its_records", "a_record_short", "a_p_value", "any_fired"],
    )
    def test_a_failing_verdict_blocks(
        self, verdict_dir: Path, config_path: Path, change: Any
    ) -> None:
        _edit_cells(verdict_dir, change)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert len(_naming_cells(_blockings(verdict))) == 1

    @pytest.mark.parametrize(
        ("key", "value"),
        [
            ("c_phi", 1.0),
            ("B", 1_000),
            ("alpha", 0.1),
            ("mcnemar_level", 0.1),
            ("depth", 4),
            ("n_eggs", 10),
            ("T_seconds", 60),
            ("sub_window_tau", 15),
            ("cells", {"push_1.0": {"generator": "push", "delta": 1.0}}),
        ],
    )
    def test_an_echo_off_the_registered_construction_is_refused(
        self, verdict_dir: Path, config_path: Path, key: str, value: Any
    ) -> None:
        """Keys the records do not carry: the config audit alone refuses them, and the verdict's
        own audit, which reads the records against the echo, still passes."""
        _edit_cells(verdict_dir, lambda d: d["result"]["config_echo"].update({key: value}))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert len(_naming_cells(_refusals(verdict))) == 1
        assert _naming_cells(_blockings(verdict)) == []

    def test_a_small_real_run_is_refused_on_its_echo(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """The runner's own output at a test geometry: internally consistent, so nothing blocks,
        and its replicate count and window counts are refused by the config audit."""
        drawn = {
            cell.label: [
                measure_trigger_replicate(cell, i, n_event=8, n_baseline=12) for i in range(4)
            ]
            for cell in trigger_cells()
        }
        envelope = envelope_of(compose_directional_cells(drawn, n_sim=4))
        _cells_path(verdict_dir).write_text(json.dumps(envelope))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        refused = _naming_cells(_refusals(verdict))
        assert len(refused) == 3  # n_sim, n_event, n_baseline
        assert _naming_cells(_blockings(verdict)) == []

    def test_a_verdict_drawn_off_the_one_seed_is_refused(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """Every record's root and the echo moved together onto the dated verification's seed:
        the verdict is internally consistent and the seed audit refuses it."""

        def reseed(doc: dict[str, Any]) -> None:
            doc["result"]["config_echo"]["seed"] = 2026091703
            for cell in doc["result"]["cells"]:
                for rec in cell["records"]:
                    rec["entropy"][0] = 2026091703

        _edit_cells(verdict_dir, reseed)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert len(_naming_cells(_refusals(verdict))) == 1
        assert _naming_cells(_blockings(verdict)) == []


# ---------------------------------------------------------------------------
# §9.2's period floors, found at lock
# ---------------------------------------------------------------------------


def _floors_path(verdict_dir: Path) -> Path:
    return verdict_dir / "period_floors.json"


def _naming_floors(entries: list[str]) -> list[str]:
    return [e for e in entries if PERIOD_FLOORS_CONTROL_ID in e]


class TestThePeriodFloorsVerdict:
    """Amendment 2026-11-30 (first entry): §9.2's period floors at lock write a verdict the gate
    audits and K's writer reads. A missing, failing or unpassed verdict blocks lock-in (§10's "any
    other calibration failure") and demotes nothing; one at another c or N than the event-set
    verdict's blocks; an echo off the registered construction is refused by the config audit."""

    def test_the_verdict_is_recognised_and_lock_in_is_permitted(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        assert PERIOD_FLOORS_CONTROL_ID in KNOWN_CONTROL_IDS
        assert PERIOD_FLOORS_CONTROL_ID in verdict.verdicts
        assert _naming_floors(verdict.lock_in_failure_reasons) == []

    def test_a_missing_verdict_blocks_and_demotes_nothing(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        clean = aggregate_verdicts(verdict_dir, config_path)
        _floors_path(verdict_dir).unlink()
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert len(_naming_floors(_blockings(verdict))) == 1
        assert _refusals(verdict) == []
        assert verdict.demoted_by == clean.demoted_by

    def test_a_verdict_that_did_not_pass_blocks(self, verdict_dir: Path, config_path: Path) -> None:
        from tests.controls.runners.floors_records import failing_envelope

        _floors_path(verdict_dir).write_text(json.dumps(failing_envelope()))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        blocking = _naming_floors(_blockings(verdict))
        assert len(blocking) == 1 and "did not pass" in blocking[0]

    @pytest.mark.parametrize(("c_phi", "n_eggs"), [(1.0, 30), (0.5, 65)])
    def test_a_verdict_at_another_c_or_n_blocks(
        self, verdict_dir: Path, config_path: Path, c_phi: float, n_eggs: int
    ) -> None:
        from tests.controls.runners.floors_records import passing_envelope

        _floors_path(verdict_dir).write_text(
            json.dumps(passing_envelope(c_phi=c_phi, n_eggs=n_eggs))
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert len(_naming_floors(_blockings(verdict))) >= 1

    @pytest.mark.parametrize(
        "change",
        [
            lambda d: d["result"]["floors"].update(period_keep=1e-5),
            lambda d: d["result"]["runs"].pop("final_push_+0"),
            lambda d: d["result"]["runs"]["search_spread_+0"].pop(),
            lambda d: d["result"].update(passed=False),
        ],
        ids=["a_floor", "a_run", "a_set", "passed"],
    )
    def test_a_tampered_verdict_blocks(
        self, verdict_dir: Path, config_path: Path, change: Any
    ) -> None:
        doc = json.loads(_floors_path(verdict_dir).read_text())
        change(doc)
        _floors_path(verdict_dir).write_text(json.dumps(doc))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert len(_naming_floors(_blockings(verdict))) >= 1

    @pytest.mark.parametrize(
        ("key", "value"),
        [("search_sets", 100), ("final_sets", 200), ("n_permutations", 1_000), ("stream", 9_202)],
    )
    def test_an_echo_off_the_registered_construction_is_refused(
        self, verdict_dir: Path, config_path: Path, key: str, value: Any
    ) -> None:
        doc = json.loads(_floors_path(verdict_dir).read_text())
        doc["result"]["config_echo"][key] = value
        _floors_path(verdict_dir).write_text(json.dumps(doc))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert len(_naming_floors(_refusals(verdict))) == 1
        assert _naming_floors(_blockings(verdict)) == []


# ---------------------------------------------------------------------------
# §6.8.7's M = 467 (the owner's decision of 2026-12-08, item 20 (a), amendment 2026-12-08,
# twenty-ninth entry; s1-calibration-exact-m-rerun)
# ---------------------------------------------------------------------------


def _with_m(node: Any, m: int) -> int:
    """Set every ``m_events`` in a verdict's result to ``m``, in every echo; return how many."""
    count = 0
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "m_events" and isinstance(value, int):
                node[key] = m
                count += 1
            else:
                count += _with_m(value, m)
    elif isinstance(node, list):
        count += sum(_with_m(item, m) for item in node)
    return count


class TestExactM:
    """The gate refuses a §6.8.7-scale verdict at the nominal 450 or the calendar's 465 and admits
    one at 467.

    Oracle: §6.8.7 as the owner decided on 2026-12-08 (item 20 (a), amendment 2026-12-08,
    twenty-ninth entry), "The lock-in gate refuses a calibration verdict at any M but 467", typed
    here; and Appendix A's row "Calibration egg count / event count", 30 / 467. (465, Phase 4's
    calendar of accepted events, from amendment 2026-11-30, third entry, to 2026-12-08.) The
    recorded 450 and 465 verdicts are refused by design: the protocol requires the re-run at 467
    before lock. Each file is one the all-pass directory holds at 467, which ``TestAllPass`` admits;
    here every M it records moves, through ``aggregate_verdicts``.
    """

    #: The all-pass directory's §6.8.7-scale verdicts, with their control ids.
    FILES: tuple[tuple[str, str], ...] = (
        ("event_set.json", EVENT_SET_CONTROL_ID),
        ("outcome8_set.json", OUTCOME8_SET_CONTROL_ID),
        ("generator_i.json", GENERATOR_I_CONTROL_ID),
        ("generator_iii.json", GENERATOR_III_CONTROL_ID),
        ("generator_iv.json", GENERATOR_IV_CONTROL_ID),
        ("genuineness_validation.json", GENUINENESS_VALIDATION_CONTROL_ID),
    )

    def test_the_registered_m_is_467(self) -> None:
        assert aggregator.PREREGISTERED_DEFAULTS[EVENT_SET_CONTROL_ID]["m_events"] == 467
        assert (
            aggregator.PREREGISTERED_DEFAULTS[EVENT_SET_CONTROL_ID]["final_curve.m_events"] == 467
        )

    @pytest.mark.parametrize(("name", "control_id"), FILES, ids=[f for f, _ in FILES])
    def test_a_verdict_at_467_is_admitted(
        self, verdict_dir: Path, config_path: Path, name: str, control_id: str
    ) -> None:
        doc = json.loads((verdict_dir / name).read_text())
        assert _with_m(doc["result"], 467) >= 1
        (verdict_dir / name).write_text(json.dumps(doc))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted
        assert not any("m_events" in r for r in _refusals(verdict))

    @pytest.mark.parametrize("m", [450, 465], ids=["the-nominal-450", "the-calendar-s-465"])
    @pytest.mark.parametrize(("name", "control_id"), FILES, ids=[f for f, _ in FILES])
    def test_a_verdict_at_another_m_is_refused(
        self, verdict_dir: Path, config_path: Path, name: str, control_id: str, m: int
    ) -> None:
        doc = json.loads((verdict_dir / name).read_text())
        assert _with_m(doc["result"], m) >= 1
        (verdict_dir / name).write_text(json.dumps(doc))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        # The refusal names the verdict and the audited key; the only change made is M.
        named = [r for r in _refusals(verdict) if control_id in r and "m_events" in r]
        assert named, _refusals(verdict)

    def test_the_cells_register_at_467(self) -> None:
        """§10's directional cells read beside the calibration's curve, at its M (the owner's
        decision of 2026-12-03): the audited echo carries the calibration's M, 467 since
        2026-12-08 (item 20 (a)), and its 4,670 baselines."""
        cells = aggregator.PREREGISTERED_DEFAULTS[DIRECTIONAL_CELLS_CONTROL_ID]
        assert (cells["n_event"], cells["n_baseline"]) == (467, 4670)

    @pytest.mark.parametrize(
        ("n_event", "n_baseline", "admitted"),
        [
            (467, 4670, True),
            (465, 4650, False),
            (450, 4500, False),
            (465, 4670, False),
            (467, 4650, False),
        ],
        ids=["467", "the-recorded-465", "the-recorded-450", "465-events", "4650-baselines"],
    )
    def test_a_cells_verdict_is_admitted_at_467_and_refused_at_another_m(
        self,
        verdict_dir: Path,
        config_path: Path,
        n_event: int,
        n_baseline: int,
        admitted: bool,
    ) -> None:
        """Each verdict is composed by the runner from records drawn at its geometry, so it reads
        as itself: only the config audit tells 465 from 467. Oracle: §6.8.7 as the owner decided on
        2026-12-08 (item 20 (a), amendment 2026-12-08, twenty-ninth entry), "The lock-in gate
        refuses a calibration verdict at any M but 467, or at any N_baseline but 10", typed here."""
        from tests.controls.runners import cells_records

        records = cells_records.records(n_event=n_event, n_baseline=n_baseline)
        envelope = envelope_of(compose_directional_cells(records))
        _cells_path(verdict_dir).write_text(json.dumps(envelope))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted is admitted, verdict.lock_in_failure_reasons
        refused = _naming_cells(_refusals(verdict))
        expected = {
            k for k, off in (("n_event", n_event != 467), ("n_baseline", n_baseline != 4670)) if off
        }
        named = {key for key in ("n_event", "n_baseline") if any(f".{key}:" in r for r in refused)}
        assert named == expected and len(refused) == len(expected)
        assert _naming_cells(_blockings(verdict)) == []


# ---------------------------------------------------------------------------
# §6.8.7's period reading: reported, gating nothing (amendment 2026-11-30, third entry)
# ---------------------------------------------------------------------------


class TestPeriodReading:
    """The gate reads §6.8.7's period reading and warns; it blocks, refuses and demotes nothing.

    Oracle: §6.8.7 as amended 2026-11-30 (third entry): the replication "also reports, gating
    nothing, the power of Test A's decision p" and "writes a verdict of its own"; §10 has no row
    for it. Every case below is the all-pass directory with one change, and the lock-in decision
    and the reachable outcomes are the all-pass directory's.
    """

    @staticmethod
    def _path(verdict_dir: Path) -> Path:
        return verdict_dir / "period_reading.json"

    @staticmethod
    def _naming(verdict: LockInVerdict) -> list[str]:
        return [r for r in verdict.lock_in_failure_reasons if PERIOD_READING_CONTROL_ID in r]

    def _assert_gates_nothing(self, verdict: LockInVerdict, clean: LockInVerdict) -> None:
        assert verdict.lock_in_permitted
        assert not any(PERIOD_READING_CONTROL_ID in r for r in _refusals(verdict))
        assert not any(PERIOD_READING_CONTROL_ID in r for r in _blockings(verdict))
        assert set(verdict.reachable_outcomes) == set(clean.reachable_outcomes)
        assert PERIOD_READING_CONTROL_ID not in str(verdict.demoted_by)

    def test_a_reading_that_reads_is_reported_with_each_points_power(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """The reported counts are the decision p's below α, recomputed here by hand."""
        verdict = aggregate_verdicts(verdict_dir, config_path)
        (entry,) = self._naming(verdict)
        assert entry.startswith(_WARNING_PREFIX) and "reported, gating nothing" in entry
        doc = json.loads(self._path(verdict_dir).read_text())
        for name, rows in doc["result"]["records"].items():
            assert f"{name} {reading_records.rejections_by_hand(rows)}/800" in entry

    def test_a_missing_reading_warns_and_gates_nothing(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        clean = aggregate_verdicts(verdict_dir, config_path)
        self._path(verdict_dir).unlink()
        verdict = aggregate_verdicts(verdict_dir, config_path)
        self._assert_gates_nothing(verdict, clean)
        (entry,) = self._naming(verdict)
        assert entry.startswith(_WARNING_PREFIX) and "missing" in entry

    @pytest.mark.parametrize(
        "tamper",
        [
            lambda d: d["result"]["points"]["window_rho_w"].update(decision_rejections=0),
            lambda d: d["result"]["records"]["field_xi0"][3].update(carrier="period"),
            lambda d: d["result"]["records"]["window_xi0"].pop(),
            lambda d: d["result"]["config_echo"].update(c_phi=1.0),
            lambda d: d["result"]["config_echo"].update(rho_star=3.0e-4),
            lambda d: d["result"]["config_echo"].update(m_events=450),
            lambda d: d["result"]["config_echo"].update(registry_sha256="1" * 64),
            lambda d: d["result"]["config_echo"].update(
                registry_sha256=None, calendar_sha256="0" * 64
            ),
            lambda d: d["result"]["config_echo"].update(seed=1),
            lambda d: d["result"]["config_echo"].update(arms={"window": 1, "field": 2}),
        ],
        ids=[
            "power",
            "a_record",
            "a_replicate",
            "c",
            "rho_star",
            "m",
            "registry",
            "the_calendar",
            "seed",
            "arms",
        ],
    )
    def test_a_reading_that_does_not_read_warns_and_gates_nothing(
        self, verdict_dir: Path, config_path: Path, tamper: Any
    ) -> None:
        clean = aggregate_verdicts(verdict_dir, config_path)
        doc = json.loads(self._path(verdict_dir).read_text())
        tamper(doc)
        self._path(verdict_dir).write_text(json.dumps(doc))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        self._assert_gates_nothing(verdict, clean)
        (entry,) = self._naming(verdict)
        assert entry.startswith(_WARNING_PREFIX) and "does not read" in entry

    def test_its_rho_star_is_read_against_the_event_set_verdicts(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """A reading at the fixture's own ρ* reads; the same reading against an event-set verdict
        whose final ρ* is another does not."""
        path = verdict_dir / "event_set.json"
        doc = json.loads(path.read_text())
        doc["result"]["rho_star_final"] = 0.9 * doc["result"]["rho_star_final"]
        path.write_text(json.dumps(doc))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        (entry,) = self._naming(verdict)
        assert "does not read" in entry and "rho_star" in entry


# ---------------------------------------------------------------------------
# The dated pilots of 2026-12-03: a measurement's output is never read as the verdict
# ---------------------------------------------------------------------------


#: Each pilot: its summary as its driver writes it, its id, the lock-in control it pilots, and
#: that control's file in the all-pass directory.
_PILOTS: tuple[tuple[str, Any, str, str, str], ...] = (
    (
        "period_arm",
        period_arm_records.pilot_envelope,
        gv_period.MEASUREMENT_ID,
        GENUINENESS_PERIOD_CONTROL_ID,
        "genuineness_validation_period.json",
    ),
    (
        "reading",
        reading_records.pilot_envelope,
        period_reading.MEASUREMENT_ID,
        PERIOD_READING_CONTROL_ID,
        "period_reading.json",
    ),
)


class TestADatedPilotIsNotTheVerdict:
    """The pre-R pilots' outputs never pass for the lock-in verdicts they pilot.

    Oracle: CLAUDE.md's seed rule (a dated measurement carries its own seed, and the lock-in run
    draws from ``RNG_SEED``) and the owner's instruction of 2026-12-03 that the gate never read a
    measurement's output as the verdict. Every case is the all-pass directory with one file added
    or replaced, through ``aggregate_verdicts``. The gate's call sites these rest on, the unknown-id
    audit and the config audit, were each deleted in turn and each deletion failed a case here.
    """

    @pytest.mark.parametrize(
        ("make", "measurement_id", "control_id", "_name"),
        [p[1:] for p in _PILOTS],
        ids=[p[0] for p in _PILOTS],
    )
    def test_a_pilot_summary_among_the_verdicts_refuses_lock_in(
        self,
        verdict_dir: Path,
        config_path: Path,
        make: Any,
        measurement_id: str,
        control_id: str,
        _name: str,
    ) -> None:
        """The summary is refused as a control the gate does not know, and the verdict the gate
        reads under the piloted control's id is still the lock-in run's."""
        clean = aggregate_verdicts(verdict_dir, config_path)
        assert clean.lock_in_permitted, clean.lock_in_failure_reasons
        _write(verdict_dir / "pilot_summary.json", make())
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        (refusal,) = _refusals(verdict)
        assert measurement_id in refusal and measurement_id not in KNOWN_CONTROL_IDS
        assert _blockings(verdict) == []
        assert verdict.verdicts[control_id] == clean.verdicts[control_id]
        assert verdict.demoted_by == clean.demoted_by

    def test_the_period_arms_pilot_relabelled_as_its_verdict_is_refused(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """Under the arm's id it is refused on its seed by the config audit, and its records do not
        compose, so the arm demotes as a verdict that does not read would."""
        doc = period_arm_records.pilot_envelope()
        doc["control_id"] = GENUINENESS_PERIOD_CONTROL_ID
        _write(verdict_dir / "genuineness_validation_period.json", doc)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        seed = f"{GENUINENESS_PERIOD_CONTROL_ID}.seed: expected {RNG_SEED!r}, got 2026120301"
        assert any(seed in r for r in _refusals(verdict)), _refusals(verdict)
        assert GENUINENESS_PERIOD_CONTROL_ID in verdict.demoted_by.get(1, ())

    def test_a_period_arm_verdict_composed_at_the_pilots_seed_is_refused(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """A verdict that reads as itself, its records planted at the pilot's seed: the config audit
        alone refuses it, so the seed is what keeps a pilot's draws out of the lock-in verdict."""
        plan = period_arm_records.pilot_plan()
        years = period_arm_records.event_years(plan.m_events)
        holds = {half: period_arm_records.holds_of(200) for half in gv_period.HALVES}
        composed = gv_period.compose_period_validation(
            period_arm_records.records(holds, plan=plan, years=years), plan=plan, years=years
        )
        _write(
            verdict_dir / "genuineness_validation_period.json",
            period_arm_records.envelope_of(composed),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        (refusal,) = _refusals(verdict)
        assert f"{GENUINENESS_PERIOD_CONTROL_ID}.seed" in refusal
        assert GENUINENESS_PERIOD_CONTROL_ID not in str(verdict.demoted_by)

    @pytest.mark.parametrize("how", ["relabelled", "composed"])
    def test_the_readings_pilot_is_not_read_as_the_reading(
        self, verdict_dir: Path, config_path: Path, how: str
    ) -> None:
        """The reading gates nothing, so the most the gate does is decline to read it: a warning
        that it does not read, never its powers."""
        if how == "relabelled":
            doc = reading_records.pilot_envelope()
            doc["control_id"] = PERIOD_READING_CONTROL_ID
        else:
            plan = reading_records.pilot_plan()
            doc = reading_records.envelope_of(
                period_reading.compose_period_reading(reading_records.records(), plan=plan)
            )
        _write(verdict_dir / "period_reading.json", doc)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        (entry,) = [r for r in verdict.lock_in_failure_reasons if PERIOD_READING_CONTROL_ID in r]
        assert entry.startswith(_WARNING_PREFIX) and "does not read" in entry
        if how == "composed":
            assert "seed" in entry


# ---------------------------------------------------------------------------
# §6.9.9's validation: §10 demotes §6.9.9 on a shortfall (2026-12-06)
# ---------------------------------------------------------------------------


class TestMaskFamilyValidationRow:
    """§10: "A primary battery test fails its §9.4 power target ... The test is demoted to
    exploratory: reported descriptively, excluded from the §7.7 attribution rules", and §9.4 makes
    §6.9.9's own validation its target (amendment 2026-12-03). A missing verdict never scores
    better than a failed one (amendment 2026-09-25, sixth entry).

    Oracles: the protocol's two lines, read on planted runs (``mask_family_records``: the
    instrumental tier at 330 of 400 sets passes, at 300 fails, 0.75 < 0.80); the gate's typed field
    :attr:`LockInVerdict.demoted_tests`, which names the test, not an outcome, since the demotion
    removes a base Outcome 8's attribution and leaves Outcome 8 reachable (§7.7, rule 4); and the
    battery's own reading of §6.9.9, which K locks as ``battery.surviving_tests``, composed through
    its driver on the directory's validation (``battery_records.write``: its lock reads the file by
    its sha256, and the ``passed`` its records compose to). Every case runs through
    :func:`aggregate_verdicts`, the gate's entry point; the mirror is the all-pass directory, which
    demotes no test (``TestAllPass``).
    """

    PATH = "mask_family_validation.json"

    def _demoting(self, verdict_dir: Path, envelope: dict[str, Any]) -> None:
        """Write ``envelope`` as §6.9.9's verdict, and the battery verdict ``decide`` writes on it."""
        _write(verdict_dir / self.PATH, envelope)
        battery_records.write(verdict_dir)

    def _unreadable(self) -> dict[str, Any]:
        """A failing record whose stored verdict reads passed."""
        doc = mask_family_records.envelope(instrumental=300)
        doc["result"]["passed"] = True
        doc["result"]["reasons"] = []
        return doc

    @pytest.mark.parametrize("case", ["failing", "unreadable"])
    def test_a_shortfall_demotes_6_9_9_and_lock_in_proceeds(
        self, verdict_dir: Path, config_path: Path, case: str
    ) -> None:
        clean = aggregate_verdicts(verdict_dir, config_path)
        envelope = {
            "failing": mask_family_records.envelope(instrumental=300),
            "unreadable": self._unreadable(),
        }[case]
        self._demoting(verdict_dir, envelope)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        assert verdict.demoted_tests == {"§6.9.9": (MASK_FAMILY_VALIDATION_CONTROL_ID,)}
        (reasons,) = verdict.demoted_test_reasons.values()
        assert len(reasons) == 1
        # A test's demotion leaves every outcome where it was: Outcome 8 stays reachable.
        assert verdict.reachable_outcomes == clean.reachable_outcomes
        assert verdict.demoted_by == clean.demoted_by
        assert [w for w in _warnings(verdict) if w.startswith(f"{_WARNING_PREFIX} §6.9.9 ")]

    def test_a_missing_validation_demotes_6_9_9_and_beside_a_battery_that_read_one_is_refused(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """Missing, it demotes §6.9.9 as a failure does. Beside a battery verdict it refuses: the
        battery's lock read §6.9.9's validation by its file's sha256 (2026-12-06), and a directory
        without that file cannot show the gate read what the battery read. Until 2026-12-06 this
        case proceeded beside a battery verdict that recorded no validation; one that does is
        refused (``TestTheBatteryRederives`` in ``test_battery_rederive.py``, the tie)."""
        (verdict_dir / self.PATH).unlink()
        beside = aggregate_verdicts(verdict_dir, config_path)
        assert not beside.lock_in_permitted
        (refusal,) = _refusals(beside)
        assert BATTERY_LOCKIN_CONTROL_ID in refusal
        (verdict_dir / "battery.json").unlink()
        alone = aggregate_verdicts(verdict_dir, config_path)
        assert alone.lock_in_permitted, alone.lock_in_failure_reasons
        assert alone.demoted_tests["§6.9.9"] == (MASK_FAMILY_VALIDATION_CONTROL_ID,)

    def test_a_failing_verdict_is_read_as_failing_not_as_unreadable(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """The failing case's reason is the verdict's own line, not the reader's refusal: the
        reader finds nothing wrong with an honest failing record."""
        from gcpsig.controls.runners.mask_family_validation import validation_verdict_failures

        failing = mask_family_records.envelope(instrumental=300)
        assert validation_verdict_failures(failing) == []
        assert validation_verdict_failures(self._unreadable()) != []

    @pytest.mark.parametrize(
        ("key", "value"),
        [("n_permutations", 999), ("exploratory_reason", "a pilot"), ("provisional", 9.49)],
    )
    def test_a_verdict_off_its_registered_construction_is_refused(
        self, verdict_dir: Path, config_path: Path, key: str, value: Any
    ) -> None:
        """The config audit's row: B, a pilot's reason and the provisional point fixed before R
        (docs/alternatives_diagnostics.md 2026-12-04). A verdict at 9.49, the plan's old
        placeholder, composed honestly at that point, is refused, not demoted. The battery is
        re-composed on it, so the config audit's is the one refusal."""
        if key == "provisional":
            doc = mask_family_records.envelope(provisional=value)
        else:
            doc = mask_family_records.envelope()
            doc["result"]["config_echo"][key] = value
        _write(verdict_dir / self.PATH, doc)
        battery_records.write(verdict_dir)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        (refusal,) = _refusals(verdict)
        assert f"{MASK_FAMILY_VALIDATION_CONTROL_ID}.{key}" in refusal

    def test_its_id_is_known(self) -> None:
        assert MASK_FAMILY_VALIDATION_CONTROL_ID in KNOWN_CONTROL_IDS

    @pytest.mark.parametrize("validation", ["failing", "passing"])
    def test_the_battery_disagreeing_with_the_gate_on_6_9_9_is_refused(
        self, verdict_dir: Path, config_path: Path, validation: str
    ) -> None:
        """K locks the battery's surviving tests beside the gate's demotions: a §6.9.9 kept by one
        and demoted by the other is refused. Here the battery's lock names the directory's
        validation by its sha256, so it re-derives and the tie holds, but records a ``passed`` the
        validation's records do not compose to. Mirror: each validation with the battery verdict
        ``decide`` writes for it reads clean (``TestAllPass``,
        ``test_a_shortfall_demotes_6_9_9_and_lock_in_proceeds``)."""
        if validation == "failing":
            _write(verdict_dir / self.PATH, mask_family_records.envelope(instrumental=300))
        battery_records.write(verdict_dir, passed=validation == "failing")
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        (refusal,) = _refusals(verdict)
        assert BATTERY_LOCKIN_CONTROL_ID in refusal and "§6.9.9" in refusal


class TestBatteryTestDemotions:
    """§10: "A primary battery test fails its §9.4 power target ... The test is demoted to
    exploratory", and "§6.9.3 inter-rater κ < 0.6 ... if κ remains below 0.6, §6.9.3 is demoted";
    each is recorded in the log. §9.4's battery verdict records each test's outcome
    (``battery_lockin.decide``: ``"survives"`` or ``"demoted: …"``), and the gate carries each
    demotion into :attr:`LockInVerdict.demoted_tests` under the test's own key.

    Oracles: §10's two bullets, read on battery verdicts composed through the driver from rows
    (``battery_records.write``): §6.9.2 below 80% where one ladder step asks more contributing eggs
    than the geometry holds, §6.9.3 at a final κ of 0.55, §6.9.4's outage arm below 80%, which no
    minimum can raise; the sixth entry of 2026-09-25 for a missing verdict; and K's two readings
    of one test, which must agree. All through :func:`aggregate_verdicts`; the mirror is the all-pass
    directory. Until 2026-12-06 the verdicts were written by hand, and §6.9.2's demotion was one
    ``decide`` never writes for it ("with no minimum to raise": §6.9.2 has two).
    """

    @pytest.mark.parametrize("section", ["§6.9.2", "§6.9.3", "§6.9.4"])
    def test_a_demoted_test_is_carried_under_its_own_key_and_lock_in_proceeds(
        self, verdict_dir: Path, config_path: Path, section: str
    ) -> None:
        from gcpsig.controls.runners.aggregator import battery_test_key

        clean = aggregate_verdicts(verdict_dir, config_path)
        battery_records.write(verdict_dir, section)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        assert verdict.demoted_tests == {section: (battery_test_key(section),)}
        ((reason,),) = verdict.demoted_test_reasons.values()
        assert battery_records.DEMOTED[section] in reason
        assert verdict.reachable_outcomes == clean.reachable_outcomes
        assert verdict.demoted_by == clean.demoted_by
        assert [w for w in _warnings(verdict) if w.startswith(f"{_WARNING_PREFIX} {section} ")]

    def test_each_test_has_its_own_key(self) -> None:
        from gcpsig.controls.runners.aggregator import battery_test_key
        from gcpsig.supervised.lock_in_demotions import BATTERY_PRIMARY_TESTS

        keys = [battery_test_key(t) for t in BATTERY_PRIMARY_TESTS[:4]]
        assert len(set(keys)) == 4 and MASK_FAMILY_VALIDATION_CONTROL_ID not in keys

    def test_without_the_battery_verdict_every_one_of_its_tests_is_demoted(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """K cannot be written without it (registered_writer refuses); the gate alone reads its
        absence as no better than four failures, and leaves §6.9.9 to its own validation."""
        (verdict_dir / "battery.json").unlink()
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert set(verdict.demoted_tests) == {"§6.9.1", "§6.9.2", "§6.9.3", "§6.9.4"}

    @pytest.mark.parametrize(
        "change",
        ["kept-while-demoted", "dropped-while-surviving", "outcome-not-recorded"],
    )
    def test_a_battery_verdict_disagreeing_with_itself_is_refused(
        self, verdict_dir: Path, config_path: Path, change: str
    ) -> None:
        """registered.yaml locks the surviving tests and the demotions file the gate's demotions:
        a test in both, or in neither, is refused. Since 2026-12-06 the verdict is re-derived from
        its deposit first, and a hand edit is refused there, once: the agreement check reads only
        a verdict that re-derives. Mirror: the all-pass directory, and the demoted verdict
        ``decide`` writes (above), each read clean."""
        if change == "kept-while-demoted":
            doc = battery_records.write(verdict_dir, "§6.9.2")
            doc["result"]["surviving_tests"].insert(1, "§6.9.2")
        else:
            doc = json.loads((verdict_dir / "battery.json").read_text())
            if change == "dropped-while-surviving":
                doc["result"]["surviving_tests"].remove("§6.9.4")
            else:
                del doc["result"]["outcomes"]["§6.9.1"]
        _write(verdict_dir / "battery.json", doc)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        (refusal,) = _refusals(verdict)
        assert BATTERY_LOCKIN_CONTROL_ID in refusal


# ---------------------------------------------------------------------------
# §9.5, retired (amendment 2026-12-08, seventh entry)
# ---------------------------------------------------------------------------


class TestSection95IsRetired:
    """§9.5 is retired and E is ten by rule (amendment 2026-12-08, seventh entry), so the gate waits
    for no §9.5 verdict: the all-pass directory, which holds none, permits lock-in, and K's values
    compose with E the constant. A §9.5 verdict left in the directory is an unknown control id and
    refuses lock-in, as any unknown id does (review K6), as §9.3's would since its retirement. From
    2026-12-07 a missing §9.5 verdict, one that did not read, or one that selected no E blocked.
    Oracle: the amendment, "the lock-in gate does not wait for it"."""

    def test_lock_in_is_permitted_without_a_section_9_5_verdict(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        assert not any(
            json.loads(p.read_text()).get("control_id") == E_CALIBRATION_ID
            for p in verdict_dir.glob("*.json")
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        assert E_CALIBRATION_ID not in verdict.verdicts
        assert not any(E_CALIBRATION_ID in r for r in verdict.lock_in_failure_reasons)

    def test_k_registers_e_ten_from_the_directory(self, verdict_dir: Path) -> None:
        """Through K's writer at a stand-in R, with nothing stood in (``STAND_INS`` is empty)."""
        assert STAND_INS == {}
        values = compose_registered(verdict_dir, registration="a" * 40)
        assert values.era_check.epoch_count == 10

    def test_e_calibration_is_no_known_control_id(self) -> None:
        assert E_CALIBRATION_ID not in KNOWN_CONTROL_IDS

    @pytest.mark.parametrize("control_id", [E_CALIBRATION_ID, "§9.5 (sizing reach probe)"])
    def test_a_stale_section_9_5_record_refuses(
        self, verdict_dir: Path, config_path: Path, control_id: str
    ) -> None:
        """A calibration's verdict or the probe's record, left in the directory."""
        _write(verdict_dir / "e_calibration.json", _envelope(control_id, {"kind": "real"}))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        (refusal,) = _refusals(verdict)
        assert control_id in refusal
