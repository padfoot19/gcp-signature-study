"""Each in-memory harness, through its own entry point, in both forms of the §5.1 feature.

Amendment 2026-12-10 (sixth entry): every in-memory synthetic calibration computes the feature at
τ_s* = 3 through its exact polynomial form, "checked against iisignature through each harness's own
entry point", every verdict equal; every record states the form and the map's digest. The 20
replicates a harness at the registered geometry run on the cluster
(``scripts/study1_polynomial_feature_check.py``); these are the same comparisons at each harness's
small test geometry, so a harness whose form stopped reaching its features, or whose record stopped
stating it, fails here first.

**Oracle.** The amendment's: one draw, two forms. Every leaf of the two records that is not a float
is equal (a verdict, a carrying half, a triggering subset, a locus, a count); every p-value is equal;
every other float agrees to :data:`RELATIVE` (the features differ by at most 1.2e-13 term-scale,
``docs/phase2_diagnostics.md`` 2026-12-10, and a statistic's cancellation can amplify that by a few
orders, to which :data:`ABSOLUTE` is the floor near zero). And the record states the form it was
asked for, with the map's digest for the polynomial form.

Each harness's small geometry is its own test module's, imported from it, so this file adds no
fixture of its own.
"""

from __future__ import annotations

import math
import re
from dataclasses import asdict, is_dataclass, replace
from enum import Enum
from typing import Any

import numpy as np
import pytest

from gcpsig.controls.genuineness_control import carrier_triggered
from gcpsig.controls.runners import directional_cells_trigger as cells
from gcpsig.controls.runners import event_set_calibration as esc
from gcpsig.controls.runners import generator_routing as gr
from gcpsig.controls.runners import genuineness_validation as gvc
from gcpsig.controls.runners import genuineness_validation_period as gvp
from gcpsig.controls.runners import period_floors as pf
from gcpsig.controls.runners import period_reading as reading
from gcpsig.controls.runners.xor_ablation import run_xor_ablation
from gcpsig.paths.polynomial_feature import (
    FEATURE_FORM_FIELDS,
    FEATURE_FORM_IISIGNATURE,
    FEATURE_FORM_POLYNOMIAL,
    POLYNOMIAL_FEATURE_DIGEST,
)
from tests.alternatives.test_battery_calibration_driver import _toy_plan, bc
from tests.controls.runners.test_directional_cells_trigger import CELLS
from tests.controls.runners.test_generator_routing import SMALL
from tests.controls.runners.test_genuineness_validation import TINY as CENTRAL_TINY
from tests.controls.runners.test_genuineness_validation_period import EVENTS, YEARS
from tests.controls.runners.test_genuineness_validation_period import REASON as GVP_REASON
from tests.controls.runners.test_genuineness_validation_period import TINY as PERIOD_TINY
from tests.controls.runners.test_period_floors import REASON as FLOORS_REASON
from tests.controls.runners.test_period_floors import _set_calendar
from tests.controls.runners.test_period_reading import REASON as READING_REASON
from tests.controls.runners.test_period_reading import _layouts, _plan

RELATIVE = 1e-9
ABSOLUTE = 1e-13
FORMS = (FEATURE_FORM_IISIGNATURE, FEATURE_FORM_POLYNOMIAL)
_P_KEY = re.compile(r"(^|_)p(_|$)")


def _plain(obj: Any) -> Any:
    if is_dataclass(obj) and not isinstance(obj, type):
        return _plain(asdict(obj))
    if isinstance(obj, Enum):
        return obj.value
    if isinstance(obj, dict):
        return {str(k): _plain(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_plain(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return _plain(obj.tolist())
    if isinstance(obj, np.generic):
        return obj.item()
    return obj


def _disagreements(a: Any, b: Any, path: str = "", key: str = "") -> list[str]:
    """Every way two records of one draw disagree beyond the oracle (module docstring)."""
    if isinstance(a, dict) and isinstance(b, dict):
        if set(a) - set(FEATURE_FORM_FIELDS) != set(b) - set(FEATURE_FORM_FIELDS):
            return [f"{path}: keys {sorted(set(a) ^ set(b))}"]
        return [
            d
            for k in a
            if k not in FEATURE_FORM_FIELDS and k != "cpu_seconds"
            for d in _disagreements(a[k], b[k], f"{path}.{k}", k)
        ]
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{path}: {len(a)} against {len(b)} items"]
        return [
            d
            for i, (x, y) in enumerate(zip(a, b, strict=True))
            for d in _disagreements(x, y, f"{path}[{i}]", key)
        ]
    if isinstance(a, float) and isinstance(b, float) and not isinstance(a, bool):
        if math.isnan(a) and math.isnan(b):
            return []
        if _P_KEY.search(key):
            return [] if a == b else [f"{path}: p {a!r} against {b!r}"]
        if abs(a - b) <= RELATIVE * max(abs(a), abs(b)) + ABSOLUTE:
            return []
        return [f"{path}: {a!r} against {b!r}"]
    # By type too: True == 1.0 == 1 in Python, and a verdict that became a number disagrees.
    return [] if type(a) is type(b) and a == b else [f"{path}: {a!r} against {b!r}"]


def _both(run: Any) -> dict[str, Any]:
    return {form: _plain(run(form)) for form in FORMS}


def _states(record: dict[str, Any], form: str) -> None:
    digest = POLYNOMIAL_FEATURE_DIGEST if form == FEATURE_FORM_POLYNOMIAL else None
    assert (record["feature_form"], record["feature_digest"]) == (form, digest)


class TestTheComparison:
    """The oracle's own power: a flipped verdict, a moved p and a moved statistic are each caught."""

    def test_it_catches_each_kind(self) -> None:
        base = {"held": True, "p_keep": 0.01, "statistic_keep": 2.0e-4, "subsets": [["a", 1.0]]}
        assert _disagreements(base, dict(base)) == []
        assert _disagreements(base, {**base, "held": False})
        assert _disagreements(base, {**base, "p_keep": 0.0101})
        assert _disagreements(base, {**base, "statistic_keep": 2.0e-4 * (1 + 1e-7)})
        assert _disagreements(base, {**base, "subsets": [["b", 1.0]]})
        assert _disagreements(base, {**base, "held": 1.0})
        assert _disagreements(base, {**base, "feature_form": "polynomial"}) == []
        assert _disagreements(base, {**base, "statistic_keep": 2.0e-4 * (1 + 1e-12)}) == []


def test_the_event_set_replicate() -> None:
    """§9.1–§9.2's replicate (Test A, Test B's p, Phase 5), and (iv)'s with D⁽²⁾."""
    for spec in (SMALL, replace(SMALL, injection="shared_volatility", rho=0.4, with_d2=True)):
        out = _both(lambda form, s=spec: esc._run_replicate(replace(s, feature_form=form)))
        assert _disagreements(out[FEATURE_FORM_IISIGNATURE], out[FEATURE_FORM_POLYNOMIAL]) == []


def test_the_routing_replicate() -> None:
    out = _both(lambda form: gr.routing_replicate(replace(SMALL, feature_form=form), label="ii"))
    assert _disagreements(out[FEATURE_FORM_IISIGNATURE], out[FEATURE_FORM_POLYNOMIAL]) == []
    for form in FORMS:
        _states(out[form], form)


def test_the_period_floors_set() -> None:
    def run(form: str) -> dict[str, Any]:
        return pf.run_set(
            pf.event_tiles(_set_calendar()),
            "spread",
            20.0,
            c_phi=0.5,
            n_eggs=8,
            seed=np.random.SeedSequence(2),
            n_permutations=99,
            exploratory_reason=FLOORS_REASON,
            feature_form=form,
        )

    out = _both(run)
    assert _disagreements(out[FEATURE_FORM_IISIGNATURE], out[FEATURE_FORM_POLYNOMIAL]) == []
    for form in FORMS:
        _states(out[form], form)


def test_the_period_reading_replicate() -> None:
    """Replicate 0. Replicate 1's 99 permutations of five blocks draw the identity, whose statistic
    equals the observed one in exact arithmetic and is computed in another batch shape, so rounding
    decides whether it counts (``period_rule.run_period_test``'s notes): through iisignature it is
    the observed value to the bit and counts, through the polynomial form 1.1e-13 below it and does
    not, and p_keep reads 0.33 against 0.32. The same tie decides iisignature's own count on other
    inputs. At the lock-in's 414 blocks a permutation is the identity with probability 6^-414.
    """
    layouts = _layouts()[0]
    out = _both(
        lambda form: reading.run_replicate(
            layouts, "window_rho_w", 0, _plan(feature_form=form), exploratory_reason=READING_REASON
        )
    )
    assert _disagreements(out[FEATURE_FORM_IISIGNATURE], out[FEATURE_FORM_POLYNOMIAL]) == []
    for form in FORMS:
        _states(out[form], form)


@pytest.mark.parametrize("half", gvp.HALVES)
def test_the_period_arm_replicate(half: str) -> None:
    out = _both(
        lambda form: gvp.run_replicate(
            EVENTS,
            YEARS,
            half,
            0,
            replace(PERIOD_TINY, feature_form=form),
            exploratory_reason=GVP_REASON,
        )
    )
    assert _disagreements(out[FEATURE_FORM_IISIGNATURE], out[FEATURE_FORM_POLYNOMIAL]) == []
    for form in FORMS:
        _states(out[form], form)


@pytest.mark.parametrize("arm", ["uniform", "carrier"])
def test_the_central_arm_replicate(arm: str) -> None:
    def run(form: str) -> dict[str, Any]:
        report = gvc.validation_replicate(replace(CENTRAL_TINY, feature_form=form), arm, 0)
        return {"report": report, "carrier_triggered": carrier_triggered(report)}

    out = _both(run)
    assert _disagreements(out[FEATURE_FORM_IISIGNATURE], out[FEATURE_FORM_POLYNOMIAL]) == []


def test_the_directional_cells_replicate() -> None:
    out = _both(
        lambda form: cells.measure_trigger_replicate(
            CELLS[1], 0, n_event=8, n_baseline=12, feature_form=form
        )
    )
    assert _disagreements(out[FEATURE_FORM_IISIGNATURE], out[FEATURE_FORM_POLYNOMIAL]) == []
    for form in FORMS:
        _states(out[form], form)


def test_the_xor_ablation() -> None:
    out = _both(
        lambda form: run_xor_ablation(
            c_phi=1.0,
            T_seconds=60,
            depth=4,
            n_simulations=3,
            B=99,
            n_event_paths=6,
            n_baseline_paths=6,
            n_eggs_per_window=6,
            seed=5,
            feature_form=form,
        )
    )
    assert _disagreements(out[FEATURE_FORM_IISIGNATURE], out[FEATURE_FORM_POLYNOMIAL]) == []
    for form in FORMS:
        _states(out[form]["config_echo"], form)


def test_the_central_battery_replicate(monkeypatch: pytest.MonkeyPatch) -> None:
    """§9.4's battery on the central window, through ``run_block``, at the toy geometry."""
    monkeypatch.setattr(bc, "N_BOOT", 100)
    monkeypatch.setattr(bc, "TARGET_B", 49)
    sized = {"toy|family:Orion": {"magnitude": 0.3, "status": "sized"}}
    task = {"geometry": "toy", "cell": "family:Orion", "first": 0, "last": 1}

    def run(form: str) -> dict[str, Any]:
        monkeypatch.setitem(bc.FEATURE, "form", form)
        (row,) = bc.run_block({**_toy_plan(4), "feature_form": form}, sized, task)
        out: dict[str, Any] = row
        return out

    out = _both(run)
    assert _disagreements(out[FEATURE_FORM_IISIGNATURE], out[FEATURE_FORM_POLYNOMIAL]) == []
    for form in FORMS:
        _states(out[form], form)
