"""§6.9.9's validation verdict (``scripts/study1_mask_family_validation.py``) for the gate's tests.

Planted runs at the registered provisional point, composed by
:func:`gcpsig.controls.runners.mask_family_validation.compose_validation` and wrapped as the
driver's ``compose`` step writes them, with the echo it gives: B = 10,000, no exploratory reason,
the table's 1,000,000 draws and the run's stream. The search's genuine rates climb 0.1 → 1.0 across
the seven multiples and cross 0.80 between the fourth and the fifth, so one final run of each
simulation is scheduled there. A planted search set rejects at p = 0.049 and the rest read 0.05,
which does not reject (Phase 5 rejects at p < 0.05).

By default the instrumental tier fires on 330 of 400 sets and the genuine one on 20: 0.825 >= 0.80,
and 20 of 400 is not shown above 0.05 (one-sided exact binomial p ≈ 0.53), so the verdict passes.
``instrumental=300`` fails its first line (0.75 < 0.80).
"""

from __future__ import annotations

import json
from typing import Any

from gcpsig.controls.runners import mask_family_validation as mv
from gcpsig.controls.runners._verdict import VERDICT_SCHEMA_VERSION
from gcpsig.mmd.permutation import B_PREREG

SEARCH_RATES: tuple[float, ...] = (0.1, 0.3, 0.5, 0.7, 0.9, 0.95, 1.0)


def _set(simulation: str, multiple: float, replicate: int, **reading: Any) -> dict[str, Any]:
    record = {
        "simulation": simulation,
        "multiple": multiple,
        "replicate": replicate,
        "phase5_p": None,
        "mask_p": None,
        "mask_fires": None,
        "mask_statistic": None,
        "seconds": 1.0,
    }
    record.update(reading)
    return record


def runs(
    *, instrumental: int = 330, genuine: int = 20, provisional: float = mv.PROVISIONAL_POINT
) -> dict[str, list[dict[str, Any]]]:
    """The search's seven runs and the two final runs, as the driver records them."""
    out: dict[str, list[dict[str, Any]]] = {}
    half = mv.GRID_POINTS // 2
    for key, rate in zip(range(-half, half + 1), SEARCH_RATES, strict=True):
        multiple = mv.multiple_at(provisional, key)
        k = round(rate * mv.SEARCH_SETS)
        out[f"search_genuine_{key:+d}"] = [
            _set("genuine", multiple, r, phase5_p=0.049 if r < k else 0.05)
            for r in range(mv.SEARCH_SETS)
        ]
    (final, _) = mv.next_runs(out, provisional)
    for simulation, fires in (("instrumental", instrumental), ("genuine", genuine)):
        out[f"final_{simulation}_+0"] = [
            _set(
                simulation, final.multiple, r, mask_p=0.5, mask_fires=r < fires, mask_statistic=0.0
            )
            for r in range(mv.FINAL_SETS)
        ]
    return out


def echo(**overrides: Any) -> dict[str, Any]:
    """The echo the driver's ``compose`` step passes, before the provisional point is added."""
    fields: dict[str, Any] = {
        "n_permutations": int(B_PREREG),
        "table_draws": mv.TABLE_DRAWS,
        "battery_plan_sha256": "0" * 64,
        "n_events": 468,
        "stream": mv.STREAM,
        "exploratory_reason": None,
    }
    fields.update(overrides)
    return fields


def result(
    *, instrumental: int = 330, genuine: int = 20, provisional: float = mv.PROVISIONAL_POINT
) -> dict[str, Any]:
    """The verdict's result as the envelope stores it."""
    verdict = mv.compose_validation(
        runs(instrumental=instrumental, genuine=genuine, provisional=provisional),
        provisional=provisional,
        config_echo=echo(),
    )
    plain: dict[str, Any] = json.loads(json.dumps(mv.asdict_verdict(verdict)))
    return plain


def envelope(**kwargs: Any) -> dict[str, Any]:
    """The envelope ``write_verdict`` writes around :func:`result`, as JSON reads it back."""
    return {
        "schema_version": VERDICT_SCHEMA_VERSION,
        "control_id": mv.CONTROL_ID,
        "timestamp": "2026-12-06T00:00:00+00:00",
        "git_commit": "deadbeef",
        "notes": "test fixture",
        "result": result(**kwargs),
    }
