"""Production's period rule computes what the measurement drivers measured.

The rule was adopted on the measurements of ``scripts/study1_period_rule.py`` (the tiles, the
weighted block statistic) and ``scripts/study1_parity_rule.py`` (the sign halves), with the
level weight c²ⁿ applied to unweighted group statistics. Production applies φ-weighting to the
features (§6.1) and reads the groups off them. The oracle is the drivers' own code on the same
features: the two must agree group by group, observed and permuted, and tile by tile.
"""

from __future__ import annotations

import importlib.util
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd

from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.paths.features import N_CHANNELS, phi_weight
from gcpsig.supervised import period_rule as pr

_ROOT = Path(__file__).parents[3]
DEPTH = 5
C = 0.5


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, _ROOT / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


period = _load("study1_period_rule")
parity = _load("study1_parity_rule")


def test_the_group_statistics_are_the_drivers_at_the_level_weights() -> None:
    rng = np.random.default_rng(21)
    dim = sum(N_CHANNELS**n for n in range(1, DEPTH + 1))
    tiles = [1, 3, 2, 5, 1, 4]
    raw = [rng.standard_normal((6, n, dim)) for n in tiles]
    raw[0][0] += 0.3
    groups = pr.feature_groups(DEPTH)
    choices = np.vstack(
        [np.zeros((1, len(tiles)), dtype=np.int64), pr.draw_choices(len(tiles), 25, rng)]
    )
    weighted = [phi_weight(f.reshape(-1, dim), c=C, depth=DEPTH).reshape(f.shape) for f in raw]
    ours = pr.group_statistics(pr.block_sums(weighted, groups), groups, choices)

    order, slices = parity.group_order(DEPTH)
    sums = np.stack([f[:, :, order].sum(axis=1) for f in raw])
    squares = np.stack(
        [
            np.stack(
                [
                    np.einsum("jtd,jtd->j", f[:, :, order][:, :, a:b], f[:, :, order][:, :, a:b])
                    for a, b in slices
                ],
                axis=1,
            )
            for f in raw
        ]
    )
    n = np.asarray(tiles, dtype=np.int64)
    theirs = period.block_statistics(
        sums, squares, n, n.astype(np.float64) ** -0.5, list(slices), choices
    )
    level_weights = np.repeat([C ** (2 * k) for k in range(1, DEPTH + 1)], 2)
    np.testing.assert_allclose(ours, theirs * level_weights, rtol=1e-9, atol=1e-15)


def test_the_tiles_are_the_drivers_on_inclusive_registry_ends() -> None:
    """The drivers read half-open calendar windows; the registry's ends are inclusive."""
    rows = [
        (7, "2006-03-01T10:00:00", "2006-03-01T11:05:00"),
        (7, "2006-03-02T10:00:00", "2006-03-02T10:10:00"),
        (8, "2007-05-05T00:00:00", "2007-05-05T06:00:00"),
        (9, "2008-01-01T00:00:00", "2008-01-01T00:15:00"),
    ]
    calendar = [
        EventWindow(e, pd.Timestamp(a, tz="UTC"), pd.Timestamp(b, tz="UTC")) for e, a, b in rows
    ]
    one = timedelta(seconds=1)
    for schedule in period.schedules(calendar):
        windows = [
            (
                datetime.fromisoformat(a).replace(tzinfo=UTC),
                datetime.fromisoformat(b).replace(tzinfo=UTC) - one,
            )
            for e, a, b in rows
            if e == schedule.event_id
        ]
        starts = pr.schedule_tile_starts(windows)
        assert len(starts) == schedule.n_tiles
        firsts = [
            starts[sum(b.tiles for b in schedule.blocks[:i])] for i in range(len(schedule.blocks))
        ]
        assert [int((f - firsts[0]).total_seconds()) for f in firsts] == [
            b.offset for b in schedule.blocks
        ]
