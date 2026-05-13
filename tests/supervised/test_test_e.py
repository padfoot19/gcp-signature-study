"""Tests for ``gcpsig.supervised.test_e`` (Test E — experimenter-selection replication).

Cover:

- API: result dataclass shape, locked-parameter validation, missing-baseline
  errors, minimum-subset-size requirements.
- **No selection effect**: Nelson and other events drawn from the same
  null generator → Δ-CI contains zero and the interpretation is
  ``no_selection_effect``.
- **Selection isolated**: Nelson events drawn from
  :class:`MeanShiftGenerator`, other events drawn from
  :class:`BinomialNullGenerator`, both subsets large enough for power
  ≥ 0.80 → interpretation is ``selection_effect_isolated``.
- **Underpowered null**: same generators as selection-isolated but
  with a tiny ``n_other`` so the other subset has insufficient power
  → interpretation is ``underpowered_null`` (the load-bearing test
  for the power-adequacy guard).
- **Bootstrap CI correctness**: under no-selection, the bootstrap CI
  contains zero on the spot-checked seed.
- **Per-event-date factory**: no two events share baseline path
  objects in the test fixtures (same shape rule as Test D, see
  ``docs/phase3_diagnostics.md`` 2026-05-09 entry).
- **Reproducibility**: identical seed → identical Δ and CI bounds.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.acquisition.registry import EventRecord
from gcpsig.controls.synthetic import BinomialNullGenerator, MeanShiftGenerator
from gcpsig.supervised import (
    POWER_THRESHOLD,
    TestEEventInput,
    TestEResult,
    run_test_e,
)

from .conftest import make_paths_from_generator

# ---------------------------------------------------------------------------
# Fixture helpers
# ---------------------------------------------------------------------------


def _make_record(event_id: int) -> EventRecord:
    """Minimal valid ``EventRecord`` keyed by ``event_id``."""
    return EventRecord(
        id=event_id,
        asterisk=False,
        description=f"synthetic-{event_id}",
        windows=(
            (
                datetime(2020, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
                datetime(2020, 1, 1, 0, 1, 0, tzinfo=timezone.utc),
            ),
        ),
        resolution="1-sec",
        recipe="Stouffer Z Meanshift",
        statistic="Chisquare 600 df weight",
        include_status="accepted",
        include_note=None,
        is_excluded=False,
    )


def _build_inputs(
    *,
    n_nelson: int,
    n_other: int,
    n_baselines_per_event: int,
    nelson_generator: object,
    other_generator: object,
    n_seconds: int = 60,
    n_eggs: int = 4,
    seed_offset: int = 0,
) -> tuple[
    list[TestEEventInput],
    dict[int, list[npt.NDArray[np.float64]]],
    list[int],
]:
    """Build ``(events, baselines_by_event, nelson_ids)`` for a Test E run.

    Each event gets its own independently seeded event path and its own
    independently seeded baseline pool — no two events share baseline
    path objects, matching the per-event-date factory pattern from Test
    D's diagnostics note (``docs/phase3_diagnostics.md`` 2026-05-09).
    """
    events: list[TestEEventInput] = []
    baselines: dict[int, list[npt.NDArray[np.float64]]] = {}
    nelson_ids: list[int] = []

    for k in range(n_nelson):
        event_id = 1_000 + k
        nelson_ids.append(event_id)
        ev_paths = make_paths_from_generator(
            nelson_generator,  # type: ignore[arg-type]
            n_paths=1,
            n_seconds=n_seconds,
            n_eggs=n_eggs,
            seed=100_000 + seed_offset * 1_000 + k,
        )
        ba_paths = make_paths_from_generator(
            BinomialNullGenerator(),
            n_paths=n_baselines_per_event,
            n_seconds=n_seconds,
            n_eggs=n_eggs,
            seed=200_000 + seed_offset * 1_000 + k,
        )
        events.append(TestEEventInput(record=_make_record(event_id), path=ev_paths[0]))
        baselines[event_id] = ba_paths

    for k in range(n_other):
        event_id = 2_000 + k
        ev_paths = make_paths_from_generator(
            other_generator,  # type: ignore[arg-type]
            n_paths=1,
            n_seconds=n_seconds,
            n_eggs=n_eggs,
            seed=300_000 + seed_offset * 1_000 + k,
        )
        ba_paths = make_paths_from_generator(
            BinomialNullGenerator(),
            n_paths=n_baselines_per_event,
            n_seconds=n_seconds,
            n_eggs=n_eggs,
            seed=400_000 + seed_offset * 1_000 + k,
        )
        events.append(TestEEventInput(record=_make_record(event_id), path=ev_paths[0]))
        baselines[event_id] = ba_paths

    return events, baselines, nelson_ids


def _classifier(nelson_ids: list[int]) -> Callable[[EventRecord], bool]:
    """Return ``is_nelson_attributed`` that checks membership in ``nelson_ids``."""
    nelson_set = frozenset(nelson_ids)

    def classify(record: EventRecord) -> bool:
        return record.id in nelson_set

    return classify


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------


class TestApi:
    def test_result_dataclass_shape(self) -> None:
        events, baselines, nelson_ids = _build_inputs(
            n_nelson=4,
            n_other=4,
            n_baselines_per_event=2,
            nelson_generator=BinomialNullGenerator(),
            other_generator=BinomialNullGenerator(),
        )
        res = run_test_e(
            events,
            baselines,
            _classifier(nelson_ids),
            depth=4,
            T_seconds=60,
            c_phi=0.05,
            B=50,
            seed=42,
            bootstrap_B=50,
        )
        assert isinstance(res, TestEResult)
        assert res.n_nelson == 4
        assert res.n_other == 4
        assert res.depth == 4
        assert res.T_seconds == 60
        assert res.c_phi == 0.05
        assert res.B == 50
        assert res.bootstrap_B == 50
        assert res.test_a_nelson.kernel == "linear"
        assert res.test_a_other.kernel == "linear"
        assert res.delta_ci[0] <= res.delta_ci[1]
        assert 0.0 <= res.other_subset_power <= 1.0
        assert res.interpretation in {
            "selection_effect_isolated",
            "no_selection_effect",
            "underpowered_null",
            "inconclusive",
        }

    def test_locked_depth_rejected(self) -> None:
        events, baselines, nelson_ids = _build_inputs(
            n_nelson=4,
            n_other=4,
            n_baselines_per_event=2,
            nelson_generator=BinomialNullGenerator(),
            other_generator=BinomialNullGenerator(),
        )
        with pytest.raises(ValueError, match="depth must be one of"):
            run_test_e(
                events,
                baselines,
                _classifier(nelson_ids),
                depth=3,
                T_seconds=60,
                c_phi=0.05,
                B=20,
                bootstrap_B=20,
                seed=0,
            )

    def test_locked_window_size_rejected(self) -> None:
        events, baselines, nelson_ids = _build_inputs(
            n_nelson=4,
            n_other=4,
            n_baselines_per_event=2,
            nelson_generator=BinomialNullGenerator(),
            other_generator=BinomialNullGenerator(),
        )
        with pytest.raises(ValueError, match="T_seconds must be one of"):
            run_test_e(
                events,
                baselines,
                _classifier(nelson_ids),
                depth=4,
                T_seconds=120,
                c_phi=0.05,
                B=20,
                bootstrap_B=20,
                seed=0,
            )

    def test_missing_baseline_entry_rejected(self) -> None:
        events, baselines, nelson_ids = _build_inputs(
            n_nelson=3,
            n_other=3,
            n_baselines_per_event=2,
            nelson_generator=BinomialNullGenerator(),
            other_generator=BinomialNullGenerator(),
        )
        del baselines[events[0].record.id]
        with pytest.raises(ValueError, match="baselines_by_event missing entry"):
            run_test_e(
                events,
                baselines,
                _classifier(nelson_ids),
                depth=4,
                T_seconds=60,
                c_phi=0.05,
                B=20,
                bootstrap_B=20,
                seed=0,
            )

    def test_empty_baseline_list_rejected(self) -> None:
        events, baselines, nelson_ids = _build_inputs(
            n_nelson=3,
            n_other=3,
            n_baselines_per_event=2,
            nelson_generator=BinomialNullGenerator(),
            other_generator=BinomialNullGenerator(),
        )
        baselines[events[0].record.id] = []
        with pytest.raises(ValueError, match="no baselines"):
            run_test_e(
                events,
                baselines,
                _classifier(nelson_ids),
                depth=4,
                T_seconds=60,
                c_phi=0.05,
                B=20,
                bootstrap_B=20,
                seed=0,
            )

    def test_singleton_nelson_subset_rejected(self) -> None:
        events, baselines, _nelson_ids = _build_inputs(
            n_nelson=3,
            n_other=3,
            n_baselines_per_event=2,
            nelson_generator=BinomialNullGenerator(),
            other_generator=BinomialNullGenerator(),
        )

        # Classify only the first event as Nelson → singleton Nelson subset.
        def classify_one(record: EventRecord) -> bool:
            return record.id == events[0].record.id

        with pytest.raises(ValueError, match="Nelson-attributed subset"):
            run_test_e(
                events,
                baselines,
                classify_one,
                depth=4,
                T_seconds=60,
                c_phi=0.05,
                B=20,
                bootstrap_B=20,
                seed=0,
            )

    def test_singleton_other_subset_rejected(self) -> None:
        events, baselines, _nelson_ids = _build_inputs(
            n_nelson=3,
            n_other=3,
            n_baselines_per_event=2,
            nelson_generator=BinomialNullGenerator(),
            other_generator=BinomialNullGenerator(),
        )

        # All-but-one classified as Nelson → singleton other subset.
        leave_other_id = events[-1].record.id

        def classify_all_but_one(record: EventRecord) -> bool:
            return record.id != leave_other_id

        with pytest.raises(ValueError, match="other-attributed subset"):
            run_test_e(
                events,
                baselines,
                classify_all_but_one,
                depth=4,
                T_seconds=60,
                c_phi=0.05,
                B=20,
                bootstrap_B=20,
                seed=0,
            )


# ---------------------------------------------------------------------------
# Reproducibility
# ---------------------------------------------------------------------------


class TestReproducibility:
    def test_same_seed_same_delta(self) -> None:
        events, baselines, nelson_ids = _build_inputs(
            n_nelson=4,
            n_other=4,
            n_baselines_per_event=2,
            nelson_generator=BinomialNullGenerator(),
            other_generator=BinomialNullGenerator(),
        )
        r1 = run_test_e(
            events,
            baselines,
            _classifier(nelson_ids),
            depth=4,
            T_seconds=60,
            c_phi=0.05,
            B=50,
            seed=777,
            bootstrap_B=50,
        )
        r2 = run_test_e(
            events,
            baselines,
            _classifier(nelson_ids),
            depth=4,
            T_seconds=60,
            c_phi=0.05,
            B=50,
            seed=777,
            bootstrap_B=50,
        )
        assert r1.delta_observed == r2.delta_observed
        assert r1.delta_ci == r2.delta_ci
        assert r1.other_subset_power == r2.other_subset_power
        assert r1.interpretation == r2.interpretation


# ---------------------------------------------------------------------------
# Per-event-date factory pattern
# ---------------------------------------------------------------------------


class TestPerEventDateFactory:
    """No two events share baseline path objects in the fixtures.

    The Test D 2026-05-09 diagnostics note records a bug where a
    factory that returned the same baseline list for every event broke
    the permutation test's i.i.d. assumption. Test E does not use a
    factory (baselines are passed directly), but the same shape rule
    applies to the ``baselines_by_event`` mapping: each event must own
    a distinct baseline pool. This test exercises that contract on the
    fixture helper itself, so a future change to the helper that
    accidentally aliased baselines across events would be caught here
    rather than producing spuriously over-rejecting Test E results.
    """

    def test_no_shared_baseline_objects_across_events(self) -> None:
        _events, baselines, _ = _build_inputs(
            n_nelson=4,
            n_other=4,
            n_baselines_per_event=3,
            nelson_generator=BinomialNullGenerator(),
            other_generator=BinomialNullGenerator(),
        )
        seen: set[int] = set()
        for paths in baselines.values():
            for p in paths:
                key = id(p)
                assert key not in seen, "baseline path object aliased across events"
                seen.add(key)


# ---------------------------------------------------------------------------
# No selection effect
# ---------------------------------------------------------------------------


class TestNoSelection:
    """Both subsets drawn from the same null generator.

    Δ should be small and the bootstrap CI should contain zero. The
    interpretation should be ``no_selection_effect`` (either because
    both subsets land in the same decision zone, or because Δ-CI
    includes zero with adequate power).
    """

    @pytest.mark.parametrize("seed", [11, 22, 33])
    def test_ci_contains_zero(self, seed: int) -> None:
        events, baselines, nelson_ids = _build_inputs(
            n_nelson=6,
            n_other=6,
            n_baselines_per_event=3,
            nelson_generator=BinomialNullGenerator(),
            other_generator=BinomialNullGenerator(),
            seed_offset=seed,
        )
        res = run_test_e(
            events,
            baselines,
            _classifier(nelson_ids),
            depth=4,
            T_seconds=60,
            c_phi=0.05,
            B=100,
            seed=seed,
            bootstrap_B=200,
        )
        lo, hi = res.delta_ci
        assert lo <= 0.0 <= hi, (
            f"no-selection 95% CI [{lo:.3e}, {hi:.3e}] should contain 0; "
            f"observed Δ = {res.delta_observed:.3e}"
        )

    def test_interpretation_is_no_selection_effect(self) -> None:
        events, baselines, nelson_ids = _build_inputs(
            n_nelson=6,
            n_other=6,
            n_baselines_per_event=3,
            nelson_generator=BinomialNullGenerator(),
            other_generator=BinomialNullGenerator(),
            seed_offset=4,
        )
        res = run_test_e(
            events,
            baselines,
            _classifier(nelson_ids),
            depth=4,
            T_seconds=60,
            c_phi=0.05,
            B=100,
            seed=4,
            bootstrap_B=200,
        )
        # Under matched null generators, the only outcomes that are
        # consistent with the spec are no_selection_effect (the
        # expected case) and possibly inconclusive (if a permutation
        # fluctuation lands Nelson and other in mismatched zones).
        # Selection-isolated and underpowered-null both require
        # Nelson clean rejection, which is statistically unlikely
        # under H0 with B = 100. Encode the expectation tightly:
        assert res.interpretation == "no_selection_effect"


# ---------------------------------------------------------------------------
# Selection effect isolated
# ---------------------------------------------------------------------------


@pytest.mark.slow
class TestSelectionIsolated:
    """Nelson from MeanShift(δ=0.5σ), other from BinomialNull.

    With ``n_nelson = n_other = 8`` and B = 200 permutations:

    - Nelson Test A should clean-reject (p < 0.005 for a δ = 0.5 σ
      mean shift at this sample size; cf. ``test_test_a.py``).
    - Other Test A should clean-null (p ≥ 0.20 under pure-null draws).
    - Δ-CI should exclude zero (Δ ≫ 0 with low bootstrap variance
      since both subsets are well-sampled).
    - Power of the other subset against a Nelson-sized effect should
      be ≥ 0.80 (n_other = 8 events is large enough to detect a
      δ = 0.5 σ shift).
    """

    def test_selection_isolated_at_adequate_power(self) -> None:
        events, baselines, nelson_ids = _build_inputs(
            n_nelson=8,
            n_other=8,
            n_baselines_per_event=3,
            nelson_generator=MeanShiftGenerator(delta_sigma=0.5),
            other_generator=BinomialNullGenerator(),
            seed_offset=5,
        )
        res = run_test_e(
            events,
            baselines,
            _classifier(nelson_ids),
            depth=4,
            T_seconds=60,
            c_phi=0.05,
            B=200,
            seed=5,
            bootstrap_B=300,
        )
        assert res.test_a_nelson.p_value < 0.005, (
            f"Nelson subset should clean-reject at delta=0.5 sigma; "
            f"got p={res.test_a_nelson.p_value}"
        )
        assert res.test_a_other.p_value >= 0.20, (
            f"other subset should be clean-null under pure null; got p={res.test_a_other.p_value}"
        )
        assert res.delta_observed > 0.0
        lo, hi = res.delta_ci
        assert lo > 0.0, f"Δ-CI should exclude 0 on the positive side; got [{lo:.3e}, {hi:.3e}]"
        assert res.delta_significant is True
        assert res.other_subset_power >= POWER_THRESHOLD, (
            f"other-subset power against MMD²_Nelson must reach {POWER_THRESHOLD}; "
            f"got {res.other_subset_power:.3f}"
        )
        assert res.interpretation == "selection_effect_isolated"


# ---------------------------------------------------------------------------
# Underpowered null  — load-bearing for the power-adequacy guard
# ---------------------------------------------------------------------------


@pytest.mark.slow
class TestUnderpoweredNull:
    """Modest Nelson effect (δ = 0.1 σ) + small ``n_other`` = underpowered.

    The selection-isolated test uses δ = 0.5 σ, which produces an
    MMD²_Nelson so large that the bootstrap-alt distribution
    overwhelms any plausible n_other null critical value and power
    saturates at 1.0. For the underpowered branch we need an effect
    near the n_other detection threshold — a modest Nelson signal
    that still clean-rejects at n_nelson = 12 but whose magnitude is
    comparable to what 3 events can resolve. δ = 0.1 σ at
    n_nelson = 12 lands in that regime: Nelson p ≤ 0.005, other-subset
    null, alt-bootstrap power near 0.72 — below the 0.80 threshold.
    """

    def test_small_other_subset_classifies_as_underpowered(self) -> None:
        events, baselines, nelson_ids = _build_inputs(
            n_nelson=12,
            n_other=3,
            n_baselines_per_event=2,
            nelson_generator=MeanShiftGenerator(delta_sigma=0.10),
            other_generator=BinomialNullGenerator(),
            seed_offset=6,
        )
        res = run_test_e(
            events,
            baselines,
            _classifier(nelson_ids),
            depth=4,
            T_seconds=60,
            c_phi=0.05,
            B=200,
            seed=6,
            bootstrap_B=300,
        )
        # Pre-conditions for the underpowered_null branch: Nelson
        # clean-rejects, other clean-nulls.
        assert res.test_a_nelson.p_value < 0.005, (
            f"Nelson should clean-reject at delta=0.10 sigma with n_nelson=12; "
            f"got p={res.test_a_nelson.p_value}"
        )
        assert res.test_a_other.p_value >= 0.20, (
            f"other subset should be clean-null; got p={res.test_a_other.p_value}"
        )
        # Load-bearing assertion: power drops below threshold.
        assert res.other_subset_power < POWER_THRESHOLD, (
            f"with n_other=3 against a delta=0.10 sigma Nelson effect, power should be "
            f"< {POWER_THRESHOLD}; got {res.other_subset_power:.3f}"
        )
        assert res.interpretation == "underpowered_null"


# ---------------------------------------------------------------------------
# Bootstrap CI correctness — spot-check coverage under no-selection
# ---------------------------------------------------------------------------


class TestBootstrapCi:
    """Spot-check that the bootstrap CI correctly straddles Δ.

    Under no-selection (both null), Δ → 0 in expectation. The
    bootstrap CI's nominal coverage is 95 %, so a single spot-check
    cannot statistically verify coverage rate, but it *can* verify
    that the CI is non-degenerate and that it contains the observed
    Δ — and, separately, that the bootstrap distribution is consistent
    with the observed value (the observed Δ lies inside the bootstrap
    distribution's bulk).
    """

    def test_ci_contains_observed_delta(self) -> None:
        events, baselines, nelson_ids = _build_inputs(
            n_nelson=6,
            n_other=6,
            n_baselines_per_event=3,
            nelson_generator=BinomialNullGenerator(),
            other_generator=BinomialNullGenerator(),
            seed_offset=7,
        )
        res = run_test_e(
            events,
            baselines,
            _classifier(nelson_ids),
            depth=4,
            T_seconds=60,
            c_phi=0.05,
            B=100,
            seed=7,
            bootstrap_B=400,
        )
        lo, hi = res.delta_ci
        # CI is a non-degenerate interval.
        assert lo < hi
        # CI brackets the observed value (this is *not* a coverage
        # guarantee — the bootstrap CI can fail to cover the *true* Δ
        # in any single draw — but a healthy percentile CI almost
        # always brackets the observed Δ, since the observed value is
        # the centre of the bootstrap distribution by construction).
        # We allow a small tolerance for the case where the observed
        # value lies just outside the percentile range by chance.
        spread = hi - lo
        assert lo - 0.5 * spread <= res.delta_observed <= hi + 0.5 * spread, (
            f"observed Δ = {res.delta_observed:.3e} lies far outside the "
            f"bootstrap CI [{lo:.3e}, {hi:.3e}]"
        )

    def test_ci_under_no_selection_covers_zero_across_seeds(self) -> None:
        # Across 5 independent seeds under matched null generators,
        # expect the CI to contain 0 in most cases (nominal 95 %
        # coverage). Pass if ≥ 4/5 contain 0. This is a coarse
        # coverage spot-check rather than a Type-I uniformity proof.
        contains = 0
        for seed in (101, 202, 303, 404, 505):
            events, baselines, nelson_ids = _build_inputs(
                n_nelson=6,
                n_other=6,
                n_baselines_per_event=3,
                nelson_generator=BinomialNullGenerator(),
                other_generator=BinomialNullGenerator(),
                seed_offset=seed,
            )
            res = run_test_e(
                events,
                baselines,
                _classifier(nelson_ids),
                depth=4,
                T_seconds=60,
                c_phi=0.05,
                B=80,
                seed=seed,
                bootstrap_B=200,
            )
            lo, hi = res.delta_ci
            if lo <= 0.0 <= hi:
                contains += 1
        assert contains >= 4, (
            f"under no-selection, expected ≥ 4/5 seeds to have CI covering 0; got {contains}/5"
        )
