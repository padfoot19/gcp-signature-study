"""Synthetic runs and verdicts of §9.2's period floors, for the gate's and K's writer's tests.

A run's records are planted: the pair rejects (p 0.01) in a set share of its sets and not (p 0.5) in
the rest, and each floor's statistic is drawn tight about its provisional value, so each median
meets §6.8's rule. The search's share is a logistic in the logarithm of the multiple about the
provisional point; a final run's share is 0.80, which passes its check, unless ``fail`` says
otherwise. The rule itself schedules the runs (:func:`~gcpsig.controls.runners.period_floors.
next_runs`) and composes the verdict.
"""

from __future__ import annotations

import copy
import functools
import json
import math
from typing import Any

import numpy as np

from gcpsig.controls.runners import period_floors as pf
from gcpsig.controls.runners._verdict import VERDICT_SCHEMA_VERSION
from gcpsig.paths.polynomial_feature import feature_form_echo

#: Each floor's provisional value (§9.2), which the planted statistics sit at.
FLOORS: dict[str, float] = {
    "period_keep": 4.528e-6,
    "period_flip": 7.403e-6,
    "period_test_c_auc": 0.5241,
    "period_phase5": 1.437e-3,
}


def run_records(spec: pf.RunSpec, share: float, seed: int) -> list[dict[str, Any]]:
    """One run's records, the pair rejecting in ``share`` of its sets."""
    rng = np.random.default_rng(seed)
    k = round(share * spec.sets)
    return [
        {
            "replicate": i,
            "injection": spec.injection,
            "multiple": spec.multiple,
            "p_pair": 0.01 if i < k else 0.5,
            "p_keep": 0.5,
            "p_flip": 0.5,
            "carrying_half": "keep" if spec.injection == "spread" else "flip",
            "statistic_keep": float(rng.normal(FLOORS["period_keep"], 1e-8)),
            "statistic_flip": float(rng.normal(FLOORS["period_flip"], 1e-8)),
            "test_c_auc": float(rng.normal(FLOORS["period_test_c_auc"], 1e-5)),
            "phase5_statistic": float(rng.normal(FLOORS["period_phase5"], 1e-7)),
            # The form the harness computes its tiles' feature in, as each set states it
            # (amendment 2026-12-10, sixth entry).
            **feature_form_echo(pf.DEFAULT_FEATURE_FORM, tau=3),
        }
        for i in range(spec.sets)
    ]


def runs(*, fail: bool = False) -> dict[str, list[dict[str, Any]]]:
    """Every run the rule schedules; with ``fail`` each final run reads 0.70 and fails its check."""
    out: dict[str, list[dict[str, Any]]] = {}
    for step in range(10):
        due = pf.next_runs(out)
        if not due:
            return out
        for i, spec in enumerate(due):
            if spec.stage == "final":
                share = 0.70 if fail else 0.80
            else:
                centre = pf.PROVISIONAL_POINTS[spec.injection]
                share = 1.0 / (1.0 + math.exp(-6.0 * math.log(spec.multiple / centre)))
            out[spec.name] = run_records(spec, share, 1000 * step + i)
    raise AssertionError("the rule did not end")


def envelope_of(verdict: pf.PeriodFloorsVerdict, *, git_commit: str = "deadbeef") -> dict[str, Any]:
    """Return the envelope :func:`~gcpsig.controls.runners._verdict.write_verdict` writes, as JSON."""
    return {
        "schema_version": VERDICT_SCHEMA_VERSION,
        "control_id": pf.CONTROL_ID,
        "timestamp": "2026-11-30T00:00:00+00:00",
        "git_commit": git_commit,
        "notes": "test fixture",
        "result": json.loads(json.dumps(pf.asdict_result(verdict))),
    }


@functools.cache
def _composed(fail: bool, c_phi: float, n_eggs: int) -> str:
    verdict = pf.compose_period_floors(
        runs(fail=fail),
        c_phi=c_phi,
        n_eggs=n_eggs,
        m_events=464,
        calendar_sha256="0" * 64,
        left={223: pf.FEWER_THAN_FIVE_WEEKS},
    )
    return json.dumps(envelope_of(verdict))


def passing_envelope(*, c_phi: float = 0.5, n_eggs: int = 30) -> dict[str, Any]:
    """A passing verdict at ``c_phi`` and ``n_eggs`` (the all-pass directory's 0.5 and 30)."""
    doc: dict[str, Any] = copy.deepcopy(json.loads(_composed(False, c_phi, n_eggs)))
    return doc


def failing_envelope() -> dict[str, Any]:
    """A verdict whose injections both failed their refinement: ``passed`` false, no floors."""
    doc: dict[str, Any] = copy.deepcopy(json.loads(_composed(True, 0.5, 30)))
    return doc
