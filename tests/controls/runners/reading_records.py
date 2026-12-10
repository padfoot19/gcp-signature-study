"""Planted records and verdicts of §6.8.7's period reading, for the gate's and the driver's tests.

A record is planted, not drawn: its three p (the central rule's and the period rule's two halves')
follow a fixed pattern, and every derived field is computed here by hand from §5.3's items 5 and 6
(twice the smaller, at most 1; the sign-keeping half on a tie, the central rule on a tie), not by
the module that reads them. The plan is the all-pass directory's: c = 0.5 and N = 30 (the
event-set verdict's), M = 467 (the central rule's, the calibration's since the owner's decision
of 2026-12-08, item 20 (a)), and the period floors' 464 events, calendar and #223 left
(``floors_records``).
"""

from __future__ import annotations

import copy
import functools
import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, replace
from typing import Any

from gcpsig.controls.runners import period_reading as reading
from gcpsig.controls.runners._verdict import VERDICT_SCHEMA_VERSION
from gcpsig.paths.polynomial_feature import FEATURE_FORM_FIELDS, feature_form_echo

#: The four points, typed from amendment 2026-11-30 (third entry): the window placement at ξ₀, ρ*
#: and ρ_w, and the field placement at ξ₀.
POINT_NAMES: tuple[str, ...] = ("window_xi0", "window_rho_star", "window_rho_w", "field_xi0")
#: Each point's least p, in units of 1/10,001: the pattern below draws p = k/10,001.
B = 10_000


def by_hand(p_central: float, p_keep: float, p_flip: float) -> dict[str, Any]:
    """§5.3 items 5 and 6 by hand: the pair and its half, the decision and its rule."""
    p_pair = min(1.0, 2.0 * min(p_keep, p_flip))
    half = "keep" if p_keep <= p_flip else "flip"
    p_decision = min(1.0, 2.0 * min(p_central, p_pair))
    rule = "central" if p_central <= p_pair else "period"
    return {
        "p_pair": p_pair,
        "carrying_half": half,
        "p_decision": p_decision,
        "carrier": rule,
    }


def record(
    name: str, replicate: int, p_central: float, p_keep: float, p_flip: float
) -> dict[str, Any]:
    """One planted record."""
    return {
        "point": name,
        "replicate": replicate,
        "p_central": p_central,
        "statistic_central": 1.0e-4 * (1.0 + replicate % 7),
        "p_keep": p_keep,
        "p_flip": p_flip,
        "statistic_keep": 2.0e-6,
        "statistic_flip": 3.0e-6,
        **by_hand(p_central, p_keep, p_flip),
        # The lock-in's form (amendment 2026-12-10, sixth entry).
        **feature_form_echo(reading.DEFAULT_FEATURE_FORM, tau=reading.TAU),
    }


def unformed(record_: Mapping[str, Any]) -> dict[str, Any]:
    """``record_`` as a record written before amendment 2026-12-10 (sixth entry) reads: no form."""
    return {k: v for k, v in record_.items() if k not in FEATURE_FORM_FIELDS}


def pattern(point_index: int, replicate: int) -> tuple[float, float, float]:
    """Each replicate's three p, as multiples of 1/(B + 1): a cycle of twelve shapes.

    It holds central-carried and period-carried rejections, ties of both kinds, a central p that
    rejects alone but not once doubled (0.03), a pair that rejects on the keep and on the flip
    half, saturation of both rules, and replicates neither rule rejects, shifted by the point.
    """
    k = (replicate + 3 * point_index) % 12
    shapes = (
        (1, 5_000, 5_000),  # central saturates alone: decision 2/10,001, central carries
        (1, 1, 1),  # both saturate: pair 2/10,001 > central 1/10,001, central carries
        (300, 50, 9_000),  # the keep half carries the pair (100); the period rule carries
        (300, 9_000, 50),  # the flip half carries the pair; the period rule carries
        (100, 50, 50),  # a tie of the halves (keep) and of the rules (central) at 100
        (300, 5_000, 6_000),  # 0.03 alone, 0.06 doubled: no rejection
        (5_000, 130, 9_000),  # pair 0.026, doubled 0.052: no rejection
        (5_000, 120, 9_000),  # pair 0.024, doubled 0.048: rejects
        (10_001, 10_001, 10_001),  # p = 1 everywhere
        (240, 10_001, 10_001),  # central 0.024, doubled 0.048: rejects
        (260, 10_001, 10_001),  # central 0.026, doubled 0.052: no rejection
        (7_000, 4_000, 3_000),  # nothing near
    )
    c, keep, flip = shapes[k]
    # A permutation p is (1 + n) / (B + 1), a division, as here: k · (1 / (B + 1)) can pass 1.
    return c / (B + 1), keep / (B + 1), flip / (B + 1)


def records(n_replicates: int = reading.N_REPLICATES) -> dict[str, list[dict[str, Any]]]:
    """Every point's planted records, replicates 0 to ``n_replicates`` − 1."""
    return {
        name: [record(name, r, *pattern(i, r)) for r in range(n_replicates)]
        for i, name in enumerate(POINT_NAMES)
    }


def plan(*, rho_star: float = 4.11e-4, **changes: Any) -> reading.ReadingPlan:
    """The all-pass directory's plan, with ``changes``."""
    base = reading.ReadingPlan(
        c_phi=0.5,
        n_eggs=30,
        rho_star=rho_star,
        m_events=467,
        period_events=464,
        calendar_sha256="0" * 64,
        left={"223": "fewer_than_five_weeks"},
    )
    return replace(base, **changes)


def envelope_of(
    result: reading.PeriodReadingResult, *, git_commit: str = "deadbeef"
) -> dict[str, Any]:
    """The envelope :func:`~gcpsig.controls.runners._verdict.write_verdict` writes, as JSON."""
    return {
        "schema_version": VERDICT_SCHEMA_VERSION,
        "control_id": reading.CONTROL_ID,
        "timestamp": "2026-11-30T00:00:00+00:00",
        "git_commit": git_commit,
        "notes": "test fixture",
        "result": json.loads(json.dumps(asdict(result))),
    }


@functools.cache
def _composed(rho_star: float) -> str:
    the_plan = plan(rho_star=rho_star)
    return json.dumps(envelope_of(reading.compose_period_reading(records(), plan=the_plan)))


def envelope(*, rho_star: float = 4.11e-4) -> dict[str, Any]:
    """A verdict at the all-pass directory's plan, ``rho_star`` the event-set verdict's ρ*."""
    doc: dict[str, Any] = copy.deepcopy(json.loads(_composed(rho_star)))
    return doc


def rejections_by_hand(rows: Sequence[Mapping[str, Any]], alpha: float = 0.05) -> int:
    """How many planted records' decision p, recomputed by hand, lies below α."""
    return sum(
        by_hand(float(r["p_central"]), float(r["p_keep"]), float(r["p_flip"]))["p_decision"] < alpha
        for r in rows
    )


#: A pilot task's cost as :func:`~gcpsig.controls.runners._verdict.run_provenance` records it,
#: planted: 0.75 hours and 1.5 GB, the build's workstation figures (the lock-in job's header).
PILOT_PROVENANCE: dict[str, Any] = {
    "git_head": "a" * 40,
    "host": "atlas-node",
    "started": "2026-12-03T00:00:00+00:00",
    "wall_s": 2_700.0,
    "workers": 1,
    "peak_rss_self_gb": 1.5,
    "peak_rss_worker_gb": 0.0,
}


def pilot_plan() -> reading.ReadingPlan:
    """The all-pass directory's plan at the pilot's seed."""
    return plan(seed=reading.MEASUREMENT_SEED)


def pilot_rows(the_plan: reading.ReadingPlan) -> list[dict[str, Any]]:
    """Every pilot task's record file, planted: task k's record is its point's replicate, its three
    p from :func:`pattern`, and its cost :data:`PILOT_PROVENANCE`, a minute more each task."""
    return [
        {
            "git_commit": "a" * 40,
            "plan_sha256": "b" * 64,
            "seed": the_plan.seed,
            "task": k,
            "provenance": {**PILOT_PROVENANCE, "wall_s": 2_700.0 + 60.0 * k},
            # The pilot ran on 2026-12-03, before records stated a form.
            "record": unformed(record(name, r, *pattern(POINT_NAMES.index(name), r))),
        }
        for k, (name, r) in enumerate(reading.MEASUREMENT_TASKS)
    ]


def pilot_envelope() -> dict[str, Any]:
    """The pilot's summary as its driver writes it, under the pilot's id, as JSON."""
    the_plan = pilot_plan()
    summary = reading.summarise_pilot(pilot_rows(the_plan), plan=the_plan)
    return {
        "schema_version": VERDICT_SCHEMA_VERSION,
        "control_id": reading.MEASUREMENT_ID,
        "timestamp": "2026-12-03T00:00:00+00:00",
        "git_commit": "a" * 40,
        "notes": "test fixture",
        "result": json.loads(json.dumps(asdict(summary))),
    }
