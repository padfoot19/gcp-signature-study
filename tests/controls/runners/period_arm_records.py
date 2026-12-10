"""Planted records and verdicts of §6.8.6's period arm, for the gate's and the driver's tests.

A record is planted by hand, not drawn: its gate's subsets are the pre-named roster (each egg, each
calendar year of the events, the leverage decile, three count and three integrity tertiles, the
sliver), every removal leaving all of the effect except where the record is planted to trigger. A
uniform replicate that holds survives; one that does not triggers on egg 5. A carrier replicate
that holds triggers on egg 0, the carrier; one that does not survives. The verdict and trigger each
record names are typed here from that construction, and production's gate, recomposed from the
subsets by the verdict's audit, must give them. The carrying half is the sign-keeping one for the
uniform half and the sign-flipping one for the carrier half, so both floors are read.

The plan is read from a period floors' verdict (``floors_records``), so the arm's floors, c, N,
event count and registry snapshot are the floors'.
"""

from __future__ import annotations

import copy
import functools
import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, replace
from typing import Any

from gcpsig.controls.runners import genuineness_validation_period as gv
from gcpsig.controls.runners._verdict import VERDICT_SCHEMA_VERSION
from gcpsig.paths.polynomial_feature import FEATURE_FORM_FIELDS, feature_form_echo
from tests.controls.runners import floors_records

#: The main set's sixteen calendar years, 2000–2015.
YEARS: tuple[int, ...] = tuple(range(2000, 2016))


def event_years(m_events: int) -> list[int]:
    """Each event's year, the events dealt across the sixteen years in turn: 29 of 464 a year, a
    share of 0.0625, so each year is admissible."""
    return [YEARS[i % len(YEARS)] for i in range(m_events)]


def plan_of_floors(floors_envelope: Mapping[str, Any]) -> gv.PeriodValidationPlan:
    """The plan a lock-in run makes from a period floors' verdict."""
    result = floors_envelope["result"]
    echo, floors = result["config_echo"], result["floors"]
    return gv.PeriodValidationPlan(
        floor_keep=float(floors["period_keep"]),
        floor_flip=float(floors["period_flip"]),
        c_phi=float(echo["c_phi"]),
        n_eggs=int(echo["n_eggs"]),
        m_events=int(echo["m_events"]),
        registry_sha256=str(echo["registry_sha256"]),
        left={str(k): str(v) for k, v in echo["left"].items()},
    )


def record(
    half: str, replicate: int, held: bool, *, plan: gv.PeriodValidationPlan, years: Sequence[int]
) -> dict[str, Any]:
    """One planted record (module docstring)."""
    carrying = "keep" if half == "uniform" else "flip"
    floor = plan.floor(carrying)
    es_full = 2.0 * floor
    p_keep, p_flip = (1.0e-4, 0.5) if carrying == "keep" else (0.5, 1.0e-4)
    trigger = {("uniform", False): "egg-5", ("carrier", True): "egg-0"}.get((half, held))
    n = len(years)
    rows: list[list[Any]] = [
        ["single_egg", f"egg-{e}", 1.0 / plan.n_eggs, 0.0 if f"egg-{e}" == trigger else es_full]
        for e in range(plan.n_eggs)
    ]
    rows += [
        ["calendar_year", f"year-{y}", years.count(y) / n, es_full] for y in sorted(set(years))
    ]
    rows += [["leverage_decile", "leverage-decile", 0.1, es_full]]
    rows += [["count_tertile", f"count-tertile-{i}", 1.0 / 3.0, es_full] for i in (1, 2, 3)]
    rows += [["integrity_tertile", f"integrity-tertile-{i}", 1.0 / 3.0, es_full] for i in (1, 2, 3)]
    rows += [["integrity_sliver", "integrity-sliver", 0.032, es_full]]
    return {
        "half": half,
        "replicate": replicate,
        "p_keep": p_keep,
        "p_flip": p_flip,
        "p_pair": min(1.0, 2.0 * min(p_keep, p_flip)),
        "carrying_half": carrying,
        "statistic_keep": es_full if carrying == "keep" else 0.5 * floor,
        "statistic_flip": es_full if carrying == "flip" else 0.5 * floor,
        "es_full": es_full,
        "es_floor": floor,
        "verdict": "triggered" if trigger is not None else "survived",
        "triggering_subset": trigger,
        "subsets": rows,
        "held": held,
        # The plan's form (amendment 2026-12-10, sixth entry).
        **feature_form_echo(plan.feature_form, tau=gv.TAU),
    }


def holds_of(first: int, total: int | None = None) -> list[bool]:
    """One half's holds in replicate order: ``first`` of the first 200, then, if ``total`` is
    given, run on to 1,900 holding in ``total`` of them in all."""
    holds = [True] * first + [False] * (200 - first)
    if total is None:
        return holds
    rest = total - first
    return holds + [True] * rest + [False] * (1700 - rest)


def records(
    holds: Mapping[str, Sequence[bool]], *, plan: gv.PeriodValidationPlan, years: Sequence[int]
) -> dict[str, list[dict[str, Any]]]:
    """Each half's planted records, ``holds[half][r]`` whether replicate r held."""
    return {
        half: [record(half, r, h, plan=plan, years=years) for r, h in enumerate(flags)]
        for half, flags in holds.items()
    }


def envelope_of(
    result: gv.PeriodValidationResult, *, git_commit: str = "deadbeef"
) -> dict[str, Any]:
    """The envelope :func:`~gcpsig.controls.runners._verdict.write_verdict` writes, as JSON."""
    return {
        "schema_version": VERDICT_SCHEMA_VERSION,
        "control_id": gv.CONTROL_ID,
        "timestamp": "2026-11-30T00:00:00+00:00",
        "git_commit": git_commit,
        "notes": "test fixture",
        "result": json.loads(json.dumps(asdict(result))),
    }


@functools.cache
def _composed(uniform: tuple[bool, ...], carrier: tuple[bool, ...], floor_scale: float) -> str:
    plan = plan_of_floors(floors_records.passing_envelope())
    plan = replace(
        plan, floor_keep=floor_scale * plan.floor_keep, floor_flip=floor_scale * plan.floor_flip
    )
    years = event_years(plan.m_events)
    composed = gv.compose_period_validation(
        records({"uniform": uniform, "carrier": carrier}, plan=plan, years=years),
        plan=plan,
        years=years,
    )
    return json.dumps(envelope_of(composed))


def envelope(
    uniform: Sequence[bool] | None = None,
    carrier: Sequence[bool] | None = None,
    *,
    floor_scale: float = 1.0,
) -> dict[str, Any]:
    """A verdict on the all-pass directory's period floors; both halves 200 of 200 by default.

    ``floor_scale`` reads it at those floors times a factor, its records planted at them: a verdict
    that reads as itself and was read at floors the period floors' verdict does not give.
    """
    u = tuple(holds_of(200) if uniform is None else uniform)
    c = tuple(holds_of(200) if carrier is None else carrier)
    doc: dict[str, Any] = copy.deepcopy(json.loads(_composed(u, c, floor_scale)))
    return doc


#: A pilot task's cost as :func:`~gcpsig.controls.runners._verdict.run_provenance` records it,
#: planted: 17 hours and 1.4 GB, the build's workstation figures (the lock-in job's header).
PILOT_PROVENANCE: dict[str, Any] = {
    "git_head": "a" * 40,
    "host": "atlas-node",
    "started": "2026-12-03T00:00:00+00:00",
    "wall_s": 61_200.0,
    "workers": 1,
    "peak_rss_self_gb": 1.4,
    "peak_rss_worker_gb": 0.0,
}


def pilot_plan() -> gv.PeriodValidationPlan:
    """The all-pass directory's plan at the pilot's seed: the plan a pilot on those floors makes."""
    return replace(plan_of_floors(floors_records.passing_envelope()), seed=gv.MEASUREMENT_SEED)


def pilot_rows(
    plan: gv.PeriodValidationPlan,
    years: Sequence[int],
    *,
    held: Mapping[int, bool] | None = None,
    wall_s: Sequence[float] = (61_200.0, 50_400.0, 72_000.0, 57_600.0),
) -> list[dict[str, Any]]:
    """Every pilot task's record file, planted: task k's record is its half's replicate, held
    unless ``held`` says otherwise, and its cost :data:`PILOT_PROVENANCE` at ``wall_s[k]``."""
    held = held or {}
    return [
        {
            "git_commit": "a" * 40,
            "plan_sha256": "b" * 64,
            "seed": plan.seed,
            "task": k,
            "provenance": {**PILOT_PROVENANCE, "wall_s": wall_s[k]},
            # The pilot ran on 2026-12-03, before records stated a form.
            "record": {
                key: value
                for key, value in record(half, r, held.get(k, True), plan=plan, years=years).items()
                if key not in FEATURE_FORM_FIELDS
            },
        }
        for k, (half, r) in enumerate(gv.MEASUREMENT_TASKS)
    ]


def pilot_envelope() -> dict[str, Any]:
    """The pilot's summary as its driver writes it, under the pilot's id, as JSON."""
    the_plan = pilot_plan()
    years = event_years(the_plan.m_events)
    summary = gv.summarise_pilot(pilot_rows(the_plan, years), plan=the_plan, years=years)
    return {
        "schema_version": VERDICT_SCHEMA_VERSION,
        "control_id": gv.MEASUREMENT_ID,
        "timestamp": "2026-12-03T00:00:00+00:00",
        "git_commit": "a" * 40,
        "notes": "test fixture",
        "result": json.loads(json.dumps(asdict(summary))),
    }
