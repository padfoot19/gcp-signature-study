"""§9.4's lock-in battery verdict for the gate's and K's writer's tests.

Built through :class:`gcpsig.controls.runners.battery_lockin.BatteryLockinResult`, the record
``scripts/study1_battery_lockin.py`` writes, at the all-pass directory's c = 0.5 and N_cal = 30.
No fallback, a joint rate of 0.078 and the provisional minimums, the values the writer's stand-ins
gave before the producers were built (2026-12-05). Every primary test survives, as
:func:`~gcpsig.controls.runners.battery_lockin.decide` writes a verdict in which each reached the
target and §6.9.9's validation passed: its ``outcomes`` read ``"survives"`` for each of the five,
and ``surviving_tests`` lists them in section order. Until 2026-12-06 it listed §6.9.1 and §6.9.3
with no outcome for any test, which ``decide`` never writes, and left §6.9.9 out, which the gate
refuses beside a passing §6.9.9 validation (``aggregator._battery_survivors_failures``).
"""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from gcpsig.controls.runners import battery_lockin as bl
from gcpsig.controls.runners._verdict import VERDICT_SCHEMA_VERSION
from gcpsig.controls.runners.battery_lockin import MASK_SECTION, SECTIONS
from gcpsig.registered import PROVISIONAL_MINIMUMS


def result(*, c_phi: float = 0.5, n_cal: int = 30, **overrides: Any) -> bl.BatteryLockinResult:
    """A lock-in battery verdict's result; ``overrides`` replace its fields."""
    fields: dict[str, Any] = {
        "fallback_adopted": False,
        "joint_false_positive_rate": 0.078,
        "joint_false_positive_target_met": True,
        "surviving_tests": [*SECTIONS.values(), MASK_SECTION],
        "minimums": dict(PROVISIONAL_MINIMUMS),
        "outcomes": dict.fromkeys([*SECTIONS.values(), MASK_SECTION], "survives"),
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


def mask_demoted_envelope(**overrides: Any) -> dict[str, Any]:
    """The verdict :func:`~gcpsig.controls.runners.battery_lockin.decide` writes where §6.9.9's
    validation failed (``mask_family_passed=False``): §6.9.9 demoted, the four others surviving."""
    outcomes = {
        **dict.fromkeys(SECTIONS.values(), "survives"),
        MASK_SECTION: "demoted: its validation failed",
    }
    fields: dict[str, Any] = {"surviving_tests": list(SECTIONS.values()), "outcomes": outcomes}
    fields.update(overrides)
    return passing_envelope(**fields)


def one_demoted_envelope(section: str, outcome: str, **overrides: Any) -> dict[str, Any]:
    """The verdict :func:`~gcpsig.controls.runners.battery_lockin.decide` writes where one of
    §6.9.1-§6.9.4 is demoted with ``outcome`` (one of its ``"demoted: …"`` strings) and the rest
    survive: the section is out of ``surviving_tests``."""
    outcomes = dict.fromkeys([*SECTIONS.values(), MASK_SECTION], "survives")
    outcomes[section] = outcome
    surviving = [t for t in [*SECTIONS.values(), MASK_SECTION] if t != section]
    fields: dict[str, Any] = {"surviving_tests": surviving, "outcomes": outcomes}
    fields.update(overrides)
    return passing_envelope(**fields)
