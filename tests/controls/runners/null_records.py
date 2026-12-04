"""Synthetic replicates and verdicts of §6.8.1's and §6.8.2's split-level arms, for their tests.

Each stream is a stratified uniform sample, ``(i + ½) / n`` for i < n, shuffled on its own seed, so
its K–S and its rate below 0.05 sit at the null's centre and every arm passes. ``excess`` names a
stream given ``k`` more values below 0.05, taken from its top: its K–S still passes (a shift of k/n
at the top of the distribution), and its rate conjunct fails at the arm's level when k is large
enough, the case the rate conjunct exists for.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Mapping
from dataclasses import asdict
from datetime import date
from typing import Any

import numpy as np

from gcpsig.config import RNG_SEED
from gcpsig.controls.runners._verdict import VERDICT_SCHEMA_VERSION
from gcpsig.controls.runners.null_control_verdict import STREAM_FIELDS, compose_null_control
from gcpsig.controls.runners.pseudorandom_substrate import SubstrateReplicate
from gcpsig.controls.runners.shuffled_event import SHUFFLED_STREAM, ShuffledReplicate

#: The echo the gate audits for both controls, at the registered construction.
ECHO: dict[str, Any] = {
    "synthetic_stand_in": False,
    "c_phi": 0.5,
    "seed": int(RNG_SEED),
    "B": 10_000,
    "depth": 5,
    "T_seconds": 900,
    "sub_window_tau": 3,
    "phase5_null_draws": 1_000,
}
#: §6.8.2's own: its stream and its placements' span, inside the tuning set.
SHUFFLED_ECHO: dict[str, Any] = {
    **ECHO,
    "stream": SHUFFLED_STREAM,
    "event_dates": {"start": date(1998, 8, 10).isoformat(), "end": date(1999, 12, 20).isoformat()},
}


def stream(n: int, seed: int, excess: int = 0) -> list[float]:
    """A stratified uniform stream of n, with ``excess`` of its top values moved below 0.05."""
    values = (np.arange(n) + 0.5) / n
    if excess:
        values[-excess:] = np.linspace(0.001, 0.049, excess)
    np.random.default_rng(seed).shuffle(values)
    return [float(v) for v in values]


def replicates(n: int = 200, *, excess: Mapping[str, int] | None = None) -> list[ShuffledReplicate]:
    """n replicates, each stream its own stratified uniform sample (``excess`` per stream)."""
    columns = {
        field: stream(n, 100 + i, (excess or {}).get(field, 0))
        for i, field in enumerate(STREAM_FIELDS)
    }
    return [
        ShuffledReplicate(
            replicate=r,
            central_p=columns["central_p"][r],
            keep_p=columns["keep_p"][r],
            flip_p=columns["flip_p"][r],
            pair_p=min(1.0, 2 * min(columns["keep_p"][r], columns["flip_p"][r])),
            combined_p=columns["combined_p"][r],
            p5_central_p=columns["p5_central_p"][r],
            p5_period_p=columns["p5_period_p"][r],
            p5_combined_p=columns["p5_combined_p"][r],
            p5_d2_p=columns["p5_d2_p"][r],
            n_events=41,
            n_blocks=38,
            central_only=0,
            fell_back=1,
            redraws={"registered": 1, "placement": 0, "admission": 0, "unmatched": 0},
        )
        for r in range(n)
    ]


def substrate_replicates(
    n: int = 200, *, excess: Mapping[str, int] | None = None
) -> list[SubstrateReplicate]:
    """§6.8.1's records of :func:`replicates`' streams, each with a clone report of its own."""
    return [
        SubstrateReplicate(
            replicate=r.replicate,
            central_p=r.central_p,
            keep_p=r.keep_p,
            flip_p=r.flip_p,
            pair_p=r.pair_p,
            combined_p=r.combined_p,
            n_events=41,
            n_baselines=410,
            n_blocks=r.n_blocks,
            clone={"mean": 100.0 + r.replicate / 1_000, "chi2": 1.0, "files": 518},
            p5_central_p=r.p5_central_p,
            p5_period_p=r.p5_period_p,
            p5_combined_p=r.p5_combined_p,
            p5_d2_p=r.p5_d2_p,
            p5_n_events=41,
            p5_n_baselines=410,
            p5_fell_back=1,
        )
        for r in replicates(n, excess=excess)
    ]


def envelope(
    control_id: str,
    *,
    echo: Mapping[str, Any] | None = None,
    excess: Mapping[str, int] | None = None,
    n: int = 200,
) -> dict[str, Any]:
    """The envelope :func:`~gcpsig.controls.runners._verdict.write_verdict` writes, as JSON."""
    result = compose_null_control(replicates(n, excess=excess), config_echo=dict(echo or ECHO))
    return {
        "schema_version": VERDICT_SCHEMA_VERSION,
        "control_id": control_id,
        "timestamp": "2026-11-30T00:00:00+00:00",
        "git_commit": "deadbeef",
        "notes": "test fixture",
        "result": json.loads(json.dumps(asdict(result))),
    }


def copied(doc: Mapping[str, Any]) -> dict[str, Any]:
    """A deep copy, to tamper with."""
    return copy.deepcopy(dict(doc))
