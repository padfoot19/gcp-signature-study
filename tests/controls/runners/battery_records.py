"""§9.4's lock-in battery verdict for the gate's and K's writer's tests.

Built through :class:`gcpsig.controls.runners.battery_lockin.BatteryLockinResult`, the record
``scripts/study1_battery_lockin.py`` writes, at the all-pass directory's c = 0.5 and N_cal = 30.
Its values are the ones the writer's stand-ins gave before the producers were built (2026-12-05):
no fallback, a joint rate of 0.078, §6.9.1 and §6.9.3 surviving, the provisional minimums.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from gcpsig.controls.runners import battery_lockin as bl
from gcpsig.controls.runners._verdict import VERDICT_SCHEMA_VERSION
from gcpsig.registered import PROVISIONAL_MINIMUMS


def result(*, c_phi: float = 0.5, n_cal: int = 30, **overrides: Any) -> bl.BatteryLockinResult:
    """A lock-in battery verdict's result; ``overrides`` replace its fields."""
    fields: dict[str, Any] = {
        "fallback_adopted": False,
        "joint_false_positive_rate": 0.078,
        "joint_false_positive_target_met": True,
        "surviving_tests": ["§6.9.1", "§6.9.3"],
        "minimums": dict(PROVISIONAL_MINIMUMS),
        "outcomes": {},
        "kappa": 0.8,
        "power": {},
        "joint_at_alpha": {},
        "joint_under_fallback": None,
        "config_echo": {"synthetic_stand_in": False, "c_phi": c_phi, "n_cal": n_cal},
    }
    fields.update(overrides)
    return bl.BatteryLockinResult(**fields)


def passing_envelope(*, c_phi: float = 0.5, n_cal: int = 30, **overrides: Any) -> dict[str, Any]:
    """The envelope ``write_verdict`` writes around :func:`result`, as JSON reads it back."""
    return {
        "schema_version": VERDICT_SCHEMA_VERSION,
        "control_id": bl.CONTROL_ID,
        "timestamp": "2026-12-05T00:00:00+00:00",
        "git_commit": "deadbeef",
        "notes": "test fixture",
        "result": json.loads(json.dumps(asdict(result(c_phi=c_phi, n_cal=n_cal, **overrides)))),
    }
