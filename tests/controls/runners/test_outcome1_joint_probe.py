"""The joint Outcome-1 run's sizing probe (``scripts/study1_outcome1_joint_probe.py``).

The probe sizes a design (``docs/drafts/outcome1_joint_reach_design.md``); these tests check the
three pieces of it the design leans on.

Oracles, by part:

- **The per-egg derivation** (Matheron's rule): the network-sum identity Σ z_i/√N = Z, exact; the
  joint law of generator (ii), (1 − ρ)I + ρ11ᵀ, and the conditional law given Z,
  (1 − ρ)(I − 11ᵀ/N), each against a sample at a ρ large enough to resolve. A derivation without
  the centring fails the identity and the law, so the checks have power.
- **The plants**: production's ``centred_window_start`` for where the window shape sits, and the
  per-event budget typed by hand, Z₀√(2/T), for the excess (N − 1)ρ.
- **The archive**: the planted block coordinates against the same seconds scaled whole and summed
  by production's ``monomial_block_sums``, with a segment that straddles two chunks.
"""

from __future__ import annotations

import importlib.util
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.anomaly.scan import STRIDE_SECONDS
from gcpsig.controls.anchor import GCP_ANCHOR_Z0
from gcpsig.controls.phase4_fields import ControlGrid
from gcpsig.controls.phase4_knn_archives import CHUNK_DAYS, monomial_block_sums
from gcpsig.paths.polynomial_feature import feature_span
from gcpsig.paths.window import centred_window_start

_ROOT = Path(__file__).parents[3]
_PATH = _ROOT / "scripts" / "study1_outcome1_joint_probe.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_outcome1_joint_probe", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_outcome1_joint_probe"] = module
    spec.loader.exec_module(module)
    return module


probe = _load()

_ORIGIN = datetime(2000, 1, 1, tzinfo=timezone.utc)


def _window(event_id: int, start_s: int, length_s: int) -> EventWindow:
    start = pd.Timestamp(_ORIGIN + timedelta(seconds=start_s))
    return EventWindow(event_id, start, start + pd.Timedelta(seconds=length_s))


def _uncentred(z_net: np.ndarray, rho: np.ndarray, eps: np.ndarray) -> np.ndarray:
    """The derivation with its centring left out: the fault the identity checks must catch."""
    n = eps.shape[1]
    out: np.ndarray = z_net[:, None] / math.sqrt(n) + np.sqrt(1.0 - rho)[:, None] * eps
    return out


def _draw(rho: float, n_eggs: int, seconds: int, seed: int) -> tuple[np.ndarray, ...]:
    rng = np.random.default_rng(seed)
    r = np.full(seconds, rho)
    z_net = rng.standard_normal(seconds) * math.sqrt(1.0 + (n_eggs - 1) * rho)
    eps = rng.standard_normal((seconds, n_eggs))
    return z_net, r, eps


class TestDerivation:
    RHO, N, SECONDS = 0.3, 6, 200_000

    def test_the_eggs_sum_to_the_archive_network_z(self) -> None:
        z_net, r, eps = _draw(self.RHO, self.N, 1_000, 1)
        eggs = probe.derive_eggs(z_net, r, eps)
        assert np.max(np.abs(eggs.sum(axis=1) / math.sqrt(self.N) - z_net)) < 1e-12
        wrong = _uncentred(z_net, r, eps)
        assert np.max(np.abs(wrong.sum(axis=1) / math.sqrt(self.N) - z_net)) > 0.1

    def test_the_eggs_have_generator_ii_joint_law(self) -> None:
        # Sample SE of a covariance entry is about 1/sqrt(200,000) = 0.0022; 0.012 is over 5 SE.
        z_net, r, eps = _draw(self.RHO, self.N, self.SECONDS, 2)
        target = (1.0 - self.RHO) * np.eye(self.N) + self.RHO
        cov = np.cov(probe.derive_eggs(z_net, r, eps), rowvar=False)
        assert np.max(np.abs(cov - target)) < 0.012
        wrong = np.cov(_uncentred(z_net, r, eps), rowvar=False)
        assert np.max(np.abs(wrong - target)) > 0.1

    def test_the_eggs_given_the_network_z_have_the_conditional_law(self) -> None:
        z_net, r, eps = _draw(self.RHO, self.N, self.SECONDS, 3)
        residual = probe.derive_eggs(z_net, r, eps) - z_net[:, None] / math.sqrt(self.N)
        target = (1.0 - self.RHO) * (np.eye(self.N) - 1.0 / self.N)
        assert np.max(np.abs(np.cov(residual, rowvar=False) - target)) < 0.012
        # The residual is uncorrelated with the network z it was conditioned on.
        assert np.max(np.abs(residual.T @ z_net / self.SECONDS)) < 0.012


class TestPlants:
    # Event 7: one window of an hour. Event 9: windows of 600 s and 1,200 s; its median second,
    # the 900th of 1,800, lies in the second.
    CALENDAR = (_window(7, 10_000, 3_600), _window(9, 50_000, 600), _window(9, 60_000, 1_200))

    def test_the_window_shape_sits_on_production_centred_window(self) -> None:
        segments = probe.effect_segments(self.CALENDAR, "window", 1.0, _ORIGIN)
        for (start, end, _), event in zip(segments, (7, 9), strict=True):
            windows = [w for w in self.CALENDAR if w.event_id == event]
            registered = [(w.start, w.end - pd.Timedelta(seconds=1)) for w in windows]
            expected = centred_window_start(registered, 900)
            assert start == round((expected - _ORIGIN).total_seconds())
            assert end - start == 900
        assert [s for s, _, _ in segments] == [10_000 + 1_800 - 450, 60_000 + 600 - 450]

    def test_the_window_excess_is_the_claimed_z_over_the_analysed_window(self) -> None:
        for multiple in (1.0, 0.757):
            for _, _, a in probe.effect_segments(self.CALENDAR, "window", multiple, _ORIGIN):
                assert a == pytest.approx(
                    multiple * GCP_ANCHOR_Z0 * math.sqrt(2.0 / 900), rel=1e-12
                )

    def test_the_spread_excess_spends_each_events_budget_over_its_registered_seconds(self) -> None:
        segments = probe.effect_segments(self.CALENDAR, "spread", 1.0, _ORIGIN)
        assert [(s, e) for s, e, _ in segments] == [
            (10_000, 13_600),
            (50_000, 50_600),
            (60_000, 61_200),
        ]
        budget = [GCP_ANCHOR_Z0 * math.sqrt(2.0 / s) for s in (3_600, 1_800, 1_800)]
        assert [a for _, _, a in segments] == pytest.approx(budget, rel=1e-12)
        # The netvar sum over an event's seconds against its null SD is the claimed Z0 in mean:
        # E[sum (Z^2 - 1)] / sqrt(2 S) = a S / sqrt(2 S).
        for a, s in zip([a for _, _, a in segments][:2], (3_600, 1_800), strict=True):
            assert a * s / math.sqrt(2.0 * s) == pytest.approx(GCP_ANCHOR_Z0, rel=1e-12)

    def test_an_unknown_shape_is_refused(self) -> None:
        with pytest.raises(ValueError):
            probe.effect_segments(self.CALENDAR, "hour", 1.0, _ORIGIN)


class TestArchive:
    DAYS = CHUNK_DAYS + 1  # two chunks, the second one day long

    def _whole(self, rep: int) -> np.ndarray:
        return np.concatenate(
            [probe.chunk_seconds(rep, c, self.DAYS) for c in range(-(-self.DAYS // CHUNK_DAYS))]
        )

    def test_the_null_archive_is_its_chunks_summed_by_block(self) -> None:
        grid = ControlGrid(_ORIGIN, self.DAYS)
        span = feature_span()
        null = probe.null_block_z(5, grid)
        # To the last bits, not exactly: a projection of the chunks and one of the whole can take
        # different BLAS kernels. Equal on this workstation, they differed on Vanda (2026-12-07).
        whole = monomial_block_sums(self._whole(5)) @ span.projection
        np.testing.assert_allclose(null, whole, rtol=1e-12, atol=1e-10)

    def test_a_plant_straddling_two_chunks_scales_exactly_its_seconds(self) -> None:
        grid = ControlGrid(_ORIGIN, self.DAYS)
        span = feature_span()
        boundary = CHUNK_DAYS * 86_400
        segments = [(boundary - 1_000, boundary + 500, 0.2), (boundary - 400, boundary - 100, 0.1)]
        null = probe.null_block_z(5, grid)
        planted, touched = probe.planted_block_z(5, grid, null, segments)
        x = self._whole(5)
        excess = np.zeros(x.size)
        for a, b, level in segments:
            excess[a:b] += level
        expected = monomial_block_sums(x * np.sqrt(1.0 + excess)) @ span.projection
        assert np.allclose(planted, expected, rtol=0.0, atol=1e-9)
        blocks = np.flatnonzero(excess.reshape(-1, STRIDE_SECONDS).any(axis=1))
        assert np.array_equal(touched, blocks)
        untouched = np.setdiff1d(np.arange(null.shape[0]), blocks)
        assert np.array_equal(planted[untouched], null[untouched])
        assert not np.allclose(planted[blocks], null[blocks])


def test_interval_cover_counts_union_and_overlap() -> None:
    assert probe._interval_cover([(0, 10), (5, 15), (20, 25), (22, 23)]) == (26, 20, 6)
