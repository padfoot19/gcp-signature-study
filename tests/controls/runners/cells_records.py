"""Synthetic records and verdicts of §7.6's directional cells, for §10's Test B trigger's tests.

A record is what :func:`gcpsig.controls.runners.directional_cells_trigger.measure_trigger_replicate`
returns, written here from its definition rather than by the module: the total is the exact sum of
the levels (``math.fsum``), each share a level over the total, the c = 1 levels each c = 0.5 level
over ``0.5^(2n)``, and the seed's entropy ``[RNG_SEED, 7_601, the label's word, the replicate]``.
Its geometry is §6.8.7's M = 467 event windows and 4,670 baselines (the owner's decision of
2026-12-03, at the M of the owner's decision of 2026-12-08, item 20 (a)), typed here.

Every replicate rejects at its mechanism level under both controls (unadjusted p 0.001, so
Bonferroni's 0.005, and an adjusted p of 0.002) unless ``bonferroni_only`` names it: those
replicates keep the unadjusted 0.001 and take an adjusted p of 0.06, so Bonferroni rejects and the
maximum does not. With ``k`` such replicates and none the other way, the exact one-sided McNemar p is
``2^-k`` (McNemar 1947: the discordant pairs split as a fair coin), so 5 fires at 0.05 and 4 does
not.
"""

from __future__ import annotations

import copy
import functools
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from typing import Any

from gcpsig.config import RNG_SEED
from gcpsig.controls.runners._verdict import VERDICT_SCHEMA_VERSION
from gcpsig.controls.runners.directional_cells_trigger import (
    CONTROL_ID,
    DEFAULT_FEATURE_FORM,
    compose_directional_cells,
    trigger_cells,
)
from gcpsig.controls.runners.level_locus_verification import Cell, label_word
from gcpsig.paths.polynomial_feature import feature_form_echo

#: The level MMD² at c = 0.5 every synthetic replicate carries: level 1 the largest share.
LEVELS: tuple[float, ...] = (4.0e-4, 1.0e-4, 3.0e-4, 1.0e-4, 1.0e-4)
#: The registered stream, typed from the module's docstring.
STREAM = 7_601


def record(
    cell: Cell,
    replicate: int,
    *,
    levels: Sequence[float] = LEVELS,
    bonferroni_only: bool = False,
    level: int = 1,
    n_event: int = 467,
    n_baseline: int = 4670,
    seed: int = RNG_SEED,
    stream: int = STREAM,
) -> dict[str, Any]:
    """One replicate's record, from the definitions in this module's docstring."""
    lv = [float(v) for v in levels]
    total = math.fsum(lv)
    unscaled = [m / 0.5 ** (2 * (n + 1)) for n, m in enumerate(lv)]
    unscaled_total = math.fsum(unscaled)
    fwer = [0.002] * 5
    if bonferroni_only:
        fwer[level - 1] = 0.06
    return {
        "cell": cell.label,
        "replicate": replicate,
        "entropy": [seed, stream, label_word(cell), replicate],
        "n_event": n_event,
        "n_baseline": n_baseline,
        "total": total,
        "level_mmd_squared": lv,
        "level_share": [m / total for m in lv] if total > 0.0 else [0.0] * len(lv),
        "level_share_unscaled": [m / unscaled_total for m in unscaled],
        "test_a_p": 0.001,
        "test_b_p_unadjusted": [0.001] * 5,
        "test_b_p_fwer": fwer,
        # The lock-in's form (amendment 2026-12-10, sixth entry).
        **feature_form_echo(DEFAULT_FEATURE_FORM, tau=3),
    }


def records(
    n_sim: int = 200, *, firing: Mapping[str, int] | None = None, **kwargs: Any
) -> dict[str, list[dict[str, Any]]]:
    """Every directional cell's ``n_sim`` records; ``firing``: a cell's Bonferroni-only count."""
    firing = firing or {}
    return {
        cell.label: [
            record(cell, i, bonferroni_only=i < firing.get(cell.label, 0), **kwargs)
            for i in range(n_sim)
        ]
        for cell in trigger_cells()
    }


def envelope_of(result: Any, *, git_commit: str = "deadbeef") -> dict[str, Any]:
    """Return the envelope :func:`~gcpsig.controls.runners._verdict.write_verdict` writes, as JSON."""
    doc: dict[str, Any] = {
        "schema_version": VERDICT_SCHEMA_VERSION,
        "control_id": CONTROL_ID,
        "timestamp": "2026-11-29T00:00:00+00:00",
        "git_commit": git_commit,
        "notes": "test fixture",
        "result": json.loads(json.dumps(asdict(result))),
    }
    return doc


@functools.cache
def _passing() -> str:
    return json.dumps(envelope_of(compose_directional_cells(records())))


def passing_envelope(*, firing: Mapping[str, int] | None = None) -> dict[str, Any]:
    """A verdict at the registered construction, composed by the module from :func:`records`.

    No cell fires unless ``firing`` says so. The unfired one is built once and copied.
    """
    if firing:
        return envelope_of(compose_directional_cells(records(firing=firing)))
    doc: dict[str, Any] = copy.deepcopy(json.loads(_passing()))
    return doc
