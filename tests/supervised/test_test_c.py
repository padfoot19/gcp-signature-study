"""Tests for ``gcpsig.supervised.test_c`` (Test C — signature feature classification).

Cover:

- API: result dataclass shape, locked-depth and minimum-sample-size
  validation, locked C grid.
- **Null case**: both subsets from :class:`BinomialNullGenerator` →
  ``chance_consistent`` is True for multiple seeds (AUC 95 % CI
  contains 0.5).
- **Signal case**: events from :class:`MeanShiftGenerator(δ=0.5σ)`
  vs null baselines → full-signature AUC CI excludes 0.5.
- **Per-level null**: all level AUCs centred near 0.5 under matched
  null generators.
- **Per-level XOR** echoing Test B's directional discipline:

  - Marginal bias → level-1 AUC > 0.5 with CI excluding 0.5. The
    "null on other levels" half is an idealisation (mechanism 1 in
    Test B's diagnostics).
  - Temporal correlation → at least one level n ≥ 2 has AUC > 0.5
    with CI excluding 0.5. The "null on level 1" half is an
    idealisation (mechanism 2).

- **Reproducibility**: same seed → identical AUCs.
- **Nested-CV correctness**: the inner GridSearchCV explores the full
  :data:`gcpsig.supervised.LOGISTIC_C_GRID`; outer-fold test indices partition
  the sample without overlap.
- **MMD-independence**: ``gcpsig.supervised.test_c`` does not import
  anything from ``gcpsig.mmd.*``.
"""

from __future__ import annotations

import ast
import math
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import pytest
from sklearn.model_selection import GridSearchCV, StratifiedKFold

from gcpsig.controls.synthetic import (
    BinomialNullGenerator,
    MarginalBiasGenerator,
    MeanShiftGenerator,
    TemporalCorrelationGenerator,
)
from gcpsig.supervised import LOGISTIC_C_GRID, TestCResult, run_test_c

from .conftest import make_paths_from_generator

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _null_pair(
    *,
    n_event: int = 15,
    n_baseline: int = 15,
    n_seconds: int = 60,
    n_eggs: int = 4,
    seed_offset: int = 0,
) -> tuple[list[npt.NDArray[np.float64]], list[npt.NDArray[np.float64]]]:
    null = BinomialNullGenerator()
    ev = make_paths_from_generator(
        null,
        n_paths=n_event,
        n_seconds=n_seconds,
        n_eggs=n_eggs,
        seed=10_000 + seed_offset,
    )
    ba = make_paths_from_generator(
        null,
        n_paths=n_baseline,
        n_seconds=n_seconds,
        n_eggs=n_eggs,
        seed=20_000 + seed_offset,
    )
    return ev, ba


def _signal_pair(
    *,
    delta: float = 0.5,
    n_event: int = 15,
    n_baseline: int = 15,
    n_seconds: int = 60,
    n_eggs: int = 4,
    seed_offset: int = 0,
) -> tuple[list[npt.NDArray[np.float64]], list[npt.NDArray[np.float64]]]:
    ev = make_paths_from_generator(
        MeanShiftGenerator(delta_sigma=delta),
        n_paths=n_event,
        n_seconds=n_seconds,
        n_eggs=n_eggs,
        seed=30_000 + seed_offset,
    )
    ba = make_paths_from_generator(
        BinomialNullGenerator(),
        n_paths=n_baseline,
        n_seconds=n_seconds,
        n_eggs=n_eggs,
        seed=40_000 + seed_offset,
    )
    return ev, ba


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------


class TestApi:
    def test_result_dataclass_shape(self) -> None:
        ev, ba = _null_pair()
        res = run_test_c(ev, ba, depth=4, seed=1)
        assert isinstance(res, TestCResult)
        assert res.depth == 4
        assert res.n_outer_folds == 5
        assert res.n_inner_folds == 5
        assert res.n_events == 15
        assert res.n_baselines == 15
        assert set(res.per_level_auc.keys()) == {1, 2, 3, 4}
        assert set(res.per_level_auc_ci.keys()) == {1, 2, 3, 4}
        lo, hi = res.full_signature_auc_ci
        assert 0.0 <= lo <= res.full_signature_auc <= hi <= 1.0

    def test_locked_depth_rejected(self) -> None:
        ev, ba = _null_pair()
        with pytest.raises(ValueError, match="depth must be one of"):
            run_test_c(ev, ba, depth=3, seed=0)

    def test_empty_event_paths_rejected(self) -> None:
        _, ba = _null_pair()
        with pytest.raises(ValueError, match="event_paths must contain"):
            run_test_c([], ba, depth=4, seed=0)

    def test_empty_baseline_paths_rejected(self) -> None:
        ev, _ = _null_pair()
        with pytest.raises(ValueError, match="baseline_paths must contain"):
            run_test_c(ev, [], depth=4, seed=0)

    def test_minimum_class_size_for_outer_folds(self) -> None:
        ev, ba = _null_pair(n_event=3, n_baseline=10)
        # 3-event class < 5-fold outer CV → expect rejection.
        with pytest.raises(ValueError, match="stratified 5-fold"):
            run_test_c(ev, ba, depth=4, seed=0)

    def test_minimum_inner_fold_count_validated(self) -> None:
        ev, ba = _null_pair(n_event=5, n_baseline=5)
        # 5 outer folds → outer train of each class has 4 samples;
        # 4 < n_inner_folds=5 → expect rejection.
        with pytest.raises(ValueError, match="inner 5-fold"):
            run_test_c(ev, ba, depth=4, seed=0)

    def test_n_outer_folds_below_two_rejected(self) -> None:
        ev, ba = _null_pair()
        with pytest.raises(ValueError, match="n_outer_folds must be"):
            run_test_c(
                ev,
                ba,
                depth=4,
                seed=0,
                n_outer_folds=1,
                n_inner_folds=2,
            )

    def test_n_inner_folds_below_two_rejected(self) -> None:
        ev, ba = _null_pair()
        with pytest.raises(ValueError, match="n_inner_folds must be"):
            run_test_c(
                ev,
                ba,
                depth=4,
                seed=0,
                n_outer_folds=2,
                n_inner_folds=1,
            )

    def test_c_grid_is_locked(self) -> None:
        # Sanity-check the locked C-grid value (pre-reg §6.3).
        assert LOGISTIC_C_GRID == (0.01, 0.1, 1.0, 10.0, 100.0)


# ---------------------------------------------------------------------------
# Reproducibility
# ---------------------------------------------------------------------------


class TestReproducibility:
    def test_same_seed_same_aucs(self) -> None:
        ev, ba = _null_pair(seed_offset=5)
        r1 = run_test_c(ev, ba, depth=4, seed=2026)
        r2 = run_test_c(ev, ba, depth=4, seed=2026)
        assert r1.full_signature_auc == r2.full_signature_auc
        assert r1.full_signature_auc_ci == r2.full_signature_auc_ci
        for n in r1.per_level_auc:
            assert r1.per_level_auc[n] == r2.per_level_auc[n]
            assert r1.per_level_auc_ci[n] == r2.per_level_auc_ci[n]


# ---------------------------------------------------------------------------
# Null behaviour
# ---------------------------------------------------------------------------


class TestNullBehaviour:
    @pytest.mark.parametrize("seed_offset", [1, 2, 3])
    def test_chance_consistent_under_matched_null(self, seed_offset: int) -> None:
        ev, ba = _null_pair(seed_offset=seed_offset)
        res = run_test_c(ev, ba, depth=4, seed=42 + seed_offset)
        lo, hi = res.full_signature_auc_ci
        assert lo <= 0.5 <= hi, (
            f"under matched null the AUC 95% CI must contain 0.5; "
            f"got CI=({lo:.3f}, {hi:.3f}), mean={res.full_signature_auc:.3f}"
        )
        assert res.chance_consistent is True

    def test_per_level_aucs_near_chance_on_average_under_null(self) -> None:
        """Average per-level AUC across the levels is near chance.

        Individual per-level AUCs can fluctuate substantially with
        5-fold CV at n = 30 (the per-fold test set has ~3 events vs
        ~3 baselines, so single-fold AUCs are noisy). The honest
        null check is on the **across-level average** — the mean of
        the per-level AUCs over levels 1..L should be near 0.5
        under matched null. A per-level CI failing to contain 0.5
        is not in itself evidence of signal at the locked CV
        granularity; only the full-signature CI is the pre-reg's
        binding null statement.
        """
        ev, ba = _null_pair(seed_offset=4)
        res = run_test_c(ev, ba, depth=4, seed=12345)
        aucs = np.array(
            [res.per_level_auc[n] for n in sorted(res.per_level_auc.keys())],
            dtype=np.float64,
        )
        mean_auc = float(np.mean(aucs))
        assert abs(mean_auc - 0.5) < 0.15, (
            f"average per-level AUC deviates too far from chance under matched null; "
            f"got mean={mean_auc:.3f}, per-level={aucs.tolist()}"
        )


# ---------------------------------------------------------------------------
# Signal behaviour
# ---------------------------------------------------------------------------


@pytest.mark.slow
class TestSignalBehaviour:
    def test_signal_excludes_chance(self) -> None:
        ev, ba = _signal_pair(delta=0.5, n_event=15, n_baseline=15, seed_offset=1)
        res = run_test_c(ev, ba, depth=4, seed=2026)
        lo, hi = res.full_signature_auc_ci
        assert lo > 0.5, (
            f"under delta=0.5 sigma signal the AUC 95% CI lower bound must exceed 0.5; "
            f"got CI=({lo:.3f}, {hi:.3f}), mean={res.full_signature_auc:.3f}"
        )
        assert res.chance_consistent is False
        assert res.full_signature_auc > 0.5


# ---------------------------------------------------------------------------
# Per-level XOR-ablation pattern (echoes Test B; directional only)
# ---------------------------------------------------------------------------


@pytest.mark.slow
class TestPerLevelXor:
    """Mirrors Test B's directional XOR-ablation claims.

    Test B's 2026-05-08 diagnostics entry documents why the strict
    "level-1 detects, others null" (and the symmetric claim for
    temporal correlation) idealisations do not hold under the locked
    Phase 2 pipeline. Test C inherits the same property — AUC, like
    MMD², is sensitive to any distributional difference, and marginal
    bias propagates to every signature level via the linear-trend
    mechanism while AR(1) inflates level-1's cumsum variance.

    The tests assert only the **directional** halves:

    - Marginal bias → level 1 has AUC > 0.5 with CI excluding 0.5.
    - Temporal correlation → at least one level ≥ 2 has AUC > 0.5
      with CI excluding 0.5.
    """

    def test_marginal_bias_detected_at_level_one(self) -> None:
        ev = make_paths_from_generator(
            MarginalBiasGenerator(p_offset=0.05),
            n_paths=15,
            n_seconds=60,
            n_eggs=4,
            seed=50_000,
        )
        ba = make_paths_from_generator(
            BinomialNullGenerator(),
            n_paths=15,
            n_seconds=60,
            n_eggs=4,
            seed=60_000,
        )
        res = run_test_c(ev, ba, depth=4, seed=7)
        lo1, hi1 = res.per_level_auc_ci[1]
        assert res.per_level_auc[1] > 0.5
        assert lo1 > 0.5, (
            f"level-1 CI=({lo1:.3f}, {hi1:.3f}) does not exclude 0.5 under marginal bias"
        )
        # No assertion on levels 2+: marginal bias propagates to every
        # signature level via the linear-trend mechanism (Test B
        # 2026-05-08 mechanism 1). Strict "null on other levels" is
        # an idealisation.

    def test_temporal_correlation_detected_at_higher_levels(self) -> None:
        # n_paths matches the n=25 used in Test B's 2026-05-08
        # XOR-ablation smoke table at rho=0.5; at n=15 the per-level
        # CIs are wide enough that the CI-excludes-0.5 directional
        # criterion is marginal even when AUC means are clearly
        # above 0.5. n=25 keeps the rho=0.5 spec value while giving
        # the CI room to exclude chance at the higher levels.
        ev = make_paths_from_generator(
            TemporalCorrelationGenerator(rho=0.5),
            n_paths=25,
            n_seconds=60,
            n_eggs=4,
            seed=70_000,
        )
        ba = make_paths_from_generator(
            BinomialNullGenerator(),
            n_paths=25,
            n_seconds=60,
            n_eggs=4,
            seed=80_000,
        )
        res = run_test_c(ev, ba, depth=4, seed=7)
        any_higher_detected = any(
            res.per_level_auc_ci[n][0] > 0.5 and res.per_level_auc[n] > 0.5 for n in range(2, 5)
        )
        assert any_higher_detected, (
            f"at least one level ≥ 2 must have CI excluding 0.5 from below "
            f"under temporal correlation; got "
            f"{[(n, res.per_level_auc[n], res.per_level_auc_ci[n]) for n in range(2, 5)]}"
        )
        # No assertion on level 1: AR(1) inflates the cumsum's
        # level-1 variance (Test B 2026-05-08 mechanism 2), so the
        # strict "null on level 1" is an idealisation.


# ---------------------------------------------------------------------------
# Nested-CV correctness
# ---------------------------------------------------------------------------


class TestNestedCvCorrectness:
    def test_inner_grid_search_explores_full_c_grid(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Capture ``GridSearchCV`` instances at fit time and audit param_grid.

        Patching ``GridSearchCV.__init__`` breaks sklearn's parameter
        introspection (it requires estimators to expose their
        parameters via the constructor signature). Patching ``fit``
        avoids that: by the time fit runs, ``self.param_grid`` is
        already set to whatever the caller passed.
        """
        # ``dict[str, Any]`` because sklearn's ``param_grid`` maps parameter
        # names to heterogeneous value-spaces (sequences, distributions,
        # objects); narrowing to a single value type is misleading here
        # and breaks the ``tuple(grid["clf__C"]) == LOGISTIC_C_GRID`` assertion.
        seen_grids: list[dict[str, Any]] = []
        original_fit = GridSearchCV.fit

        def capturing_fit(self, *args, **kwargs):  # type: ignore[no-untyped-def]
            seen_grids.append(dict(self.param_grid))
            return original_fit(self, *args, **kwargs)

        monkeypatch.setattr(GridSearchCV, "fit", capturing_fit)
        # Tiny CV configuration for speed: 2 × 2 nested CV still
        # exercises GridSearchCV at every inner fold.
        ev, ba = _null_pair(seed_offset=9)
        run_test_c(
            ev,
            ba,
            depth=4,
            seed=0,
            n_outer_folds=2,
            n_inner_folds=2,
        )
        assert seen_grids, "GridSearchCV was not invoked"
        for grid in seen_grids:
            assert "clf__C" in grid
            assert tuple(grid["clf__C"]) == LOGISTIC_C_GRID

    def test_outer_folds_partition_the_sample(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The outer test sets Test C *actually uses* are disjoint and exhaustive.

        History (2026-08-12). This test used to build its own
        ``StratifiedKFold(n_splits=5, shuffle=True, random_state=42)`` and assert
        the partition property on that — testing scikit-learn, with **zero lines
        of gcpsig executed**, so no mutation of ``test_c.py`` could fail it. Its
        docstring claimed it "exercises the same random_state derivation Test C
        uses internally", which was untrue: the source derives its seeds from the
        ``seed`` argument, not from a hardcoded 42. See
        ``docs/test_provenance_audit.md`` §2.1.

        It now captures the splitters Test C really constructs, following the
        ``GridSearchCV.fit`` capture pattern used above, and additionally pins
        the **inner child-seed rule** ``seed + 1 + fold_index`` — documented in a
        source comment as the reason inner partition order does not depend on
        outer-fold iteration order, and previously untested.
        """
        captured: list[dict[str, Any]] = []
        original_split = StratifiedKFold.split

        def capturing_split(self, X, y=None, groups=None):  # type: ignore[no-untyped-def]
            folds = list(original_split(self, X, y, groups))
            captured.append(
                {
                    "n_splits": self.n_splits,
                    "random_state": self.random_state,
                    "test_sets": [np.asarray(test).copy() for _, test in folds],
                    "n_samples": len(np.asarray(y)),
                }
            )
            yield from folds

        monkeypatch.setattr(StratifiedKFold, "split", capturing_split)

        seed, depth, n_outer, n_inner = 0, 4, 3, 2  # distinct fold counts separate the loops
        ev, ba = _null_pair(seed_offset=9)
        run_test_c(
            ev,
            ba,
            depth=depth,
            seed=seed,
            n_outer_folds=n_outer,
            n_inner_folds=n_inner,
        )

        outer = [c for c in captured if c["n_splits"] == n_outer]
        inner = [c for c in captured if c["n_splits"] == n_inner]
        assert outer, "the outer StratifiedKFold was never split"
        assert inner, "the inner StratifiedKFold was never split"

        # Partition, on every outer split Test C actually performed — not on a
        # splitter the test built for itself.
        for run in outer:
            all_test = np.concatenate(run["test_sets"])
            n_samples = run["n_samples"]
            assert len(all_test) == n_samples, "outer test sets do not cover the sample"
            assert len(np.unique(all_test)) == n_samples, "outer test sets overlap"
            assert sorted(all_test.tolist()) == list(range(n_samples))

        # Outer seeds: the full-signature run uses `seed`; level n uses
        # `seed + 1000·n`. The source comment gives the reason — it "keeps each
        # level's CV split sequence independent of the full-signature run" — and
        # nothing tested it. Collapsing the offset would silently correlate every
        # level's folds with the headline run's.
        expected_outer_seeds = {seed} | {seed + 1_000 * level for level in range(1, depth + 1)}
        assert {c["random_state"] for c in outer} == expected_outer_seeds, (
            "per-level CV seeds do not follow the documented seed + 1000·level rule"
        )

        # Inner seeds: within each outer run, `outer_seed + 1 + fold_index` — what
        # makes the inner partition independent of outer-fold iteration order,
        # also per a source comment, also previously untested.
        observed_inner = {c["random_state"] for c in inner}
        expected_inner = {
            outer_seed + 1 + fold for outer_seed in expected_outer_seeds for fold in range(n_outer)
        }
        # Equality, not subset. A subset check passes when the seeds *collapse* —
        # dropping `+ fold_index` yields {1, 1001, …}, still a subset of the
        # expected set — which is precisely the defect this is meant to catch.
        assert observed_inner == expected_inner, (
            "inner folds do not use the documented seed + 1 + fold_index derivation; "
            f"missing {sorted(expected_inner - observed_inner)}"
        )


# ---------------------------------------------------------------------------
# Independence from gcpsig.mmd
# ---------------------------------------------------------------------------


class TestMmdIndependence:
    """``gcpsig.supervised.test_c`` must not depend on the MMD harness.

    Test C is the only supervised test that runs independently of the
    MMD framework: it scores classification AUC directly. The pre-reg
    keeps Tests A/B/D/E coupled through the MMD harness and Test C
    coupled only through the path-signature representation. The
    structural distinction is preserved by walking ``test_c.py``'s AST
    and asserting no import path reaches ``gcpsig.mmd``.
    """

    def test_no_import_from_gcpsig_mmd(self) -> None:
        source_path = (
            Path(__file__).resolve().parents[2] / "src" / "gcpsig" / "supervised" / "test_c.py"
        )
        tree = ast.parse(source_path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("gcpsig.mmd"), (
                        f"test_c.py imports {alias.name}; the pre-reg keeps Test C "
                        f"independent of the MMD harness"
                    )
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                assert not module.startswith("gcpsig.mmd"), (
                    f"test_c.py imports from {module}; the pre-reg keeps Test C "
                    f"independent of the MMD harness"
                )


class TestFeaturesEntryEquivalence:
    """run_test_c_on_features == run_test_c on the same underlying data.

    The features entry (amendment 2026-07-11) applies the c^n level
    weighting to raw stacked signatures; on whole-window signatures this
    must reproduce the paths API exactly (same seed → same folds → the
    identical AUC floats).
    """

    def test_matches_paths_api_exactly(self) -> None:
        import numpy as np

        from gcpsig.paths.signature import truncated_signature
        from gcpsig.supervised.test_c import run_test_c, run_test_c_on_features

        rng = np.random.default_rng(20260711)
        ev_paths = [rng.standard_normal((30, 4)).cumsum(axis=0) + 0.3 for _ in range(8)]
        bl_paths = [rng.standard_normal((30, 4)).cumsum(axis=0) for _ in range(8)]
        via_paths = run_test_c(ev_paths, bl_paths, depth=4, seed=99)
        ev_raw = np.vstack([truncated_signature(p, 4)[None, :] for p in ev_paths])
        bl_raw = np.vstack([truncated_signature(p, 4)[None, :] for p in bl_paths])
        via_features = run_test_c_on_features(ev_raw, bl_raw, depth=4, seed=99, n_channels=4)
        assert via_features.full_signature_auc == via_paths.full_signature_auc
        assert via_features.full_signature_auc_ci == via_paths.full_signature_auc_ci
        assert via_features.per_level_auc == via_paths.per_level_auc
        assert via_features.chance_consistent == via_paths.chance_consistent

    def test_rejects_mismatched_dimension(self) -> None:
        import numpy as np
        import pytest

        from gcpsig.supervised.test_c import run_test_c_on_features

        rng = np.random.default_rng(0)
        with pytest.raises(ValueError):
            run_test_c_on_features(
                rng.standard_normal((8, 100)),
                rng.standard_normal((8, 100)),
                depth=4,
                seed=1,
                n_channels=4,
            )


# ---------------------------------------------------------------------------
# Internals that the public result cannot constrain
# ---------------------------------------------------------------------------


class TestPhiLevelStacking:
    """The ``c^n`` level weighting, asserted where it is computed.

    ``_stack_level_signatures`` docstrings a contract it shares with
    ``paths.signature.phi_scaled_signature`` — "the φ weight ``c^n`` is applied at
    the level block (consistent with :func:`phi_scaled_signature`)" — and nothing
    checked it. That claim is the one CLAUDE.md warns about by name: a duplicated
    implementation of a pre-registered formula, free to drift from its twin. It
    cannot be reached through ``run_test_c``'s result either, for the reason
    recorded in ``docs/phase3_diagnostics.md``: the CV pipeline standardises every
    column, which absorbs any per-level rescaling before it reaches an AUC.
    So the weighting has to be asserted here or nowhere.
    """

    @staticmethod
    def _paths() -> list[npt.NDArray[np.float64]]:
        rng = np.random.default_rng(20260817)
        return [rng.standard_normal((25, 3)).cumsum(axis=0) for _ in range(4)]

    @pytest.mark.parametrize("depth", [4, 5])
    def test_level_blocks_are_the_raw_signature_levels(self, depth: int) -> None:
        """Independent oracle: recompute each block from ``signature_levels``.

        Since the 2026-08-21 amendment there is no φ weight — Test C stacks the raw
        §5.1 levels — so the assertion is equality with ``signature_levels`` itself.
        """
        from gcpsig.paths.signature import signature_levels
        from gcpsig.supervised.test_c import _stack_level_signatures

        paths = self._paths()
        out = _stack_level_signatures(paths, depth=depth)
        assert set(out) == set(range(1, depth + 1)), (
            "levels are keyed 1..depth; a stray key would silently change what a "
            "downstream per-level loop iterates over"
        )
        for n in range(1, depth + 1):
            expected = np.vstack([signature_levels(p, depth)[n - 1][None, :] for p in paths])
            np.testing.assert_allclose(out[n], expected, rtol=0, atol=0)

    def test_levels_concatenate_to_the_flat_feature_matrix(self) -> None:
        """The consistency between the two things Test C stacks.

        The flat matrix and the per-level blocks must be the same numbers in the same
        order, or the headline AUC and the per-level AUCs describe different features.
        """
        from gcpsig.supervised.test_c import _stack_level_signatures, _stack_signatures

        depth = 4
        paths = self._paths()
        flat = _stack_signatures(paths, depth=depth)
        levels = _stack_level_signatures(paths, depth=depth)
        rejoined = np.hstack([levels[n] for n in range(1, depth + 1)])
        np.testing.assert_allclose(rejoined, flat, rtol=0, atol=0)


class TestTheZoneInputReadsTheSideThePTests:
    """§7.1 as amended 2026-11-09: Test C's tension cell is an interval wholly above 0.5.

    Oracle: the amendment's rule, read on the endpoints. An interval that contains 0.5 is not a
    tension, and one wholly below it is a clean null.
    """

    @pytest.mark.parametrize(
        ("ci", "expected"),
        [
            ((0.51, 0.60), True),
            ((0.40, 0.49), False),
            ((0.45, 0.55), False),
            ((0.50, 0.60), False),  # 0.5 is on the interval
            ((0.40, 0.50), False),
            ((0.5000001, 0.5000001), True),
        ],
    )
    def test_only_an_interval_above_chance_is_a_tension(
        self, ci: tuple[float, float], expected: bool
    ) -> None:
        from gcpsig.supervised.test_c import auc_interval_above_chance

        assert auc_interval_above_chance(ci) is expected

    def test_a_recorded_interval_is_read_as_json_gives_it(self) -> None:
        """The null-rate records keep the interval as a JSON list."""
        from gcpsig.supervised.test_c import auc_interval_above_chance

        assert auc_interval_above_chance([0.52, 0.58]) is True

    @pytest.mark.parametrize(
        "ci", [(0.6, 0.5), (float("nan"), 0.6), (0.5, float("inf")), (0.5,), (0.4, 0.5, 0.6)]
    )
    def test_what_is_not_an_interval_is_refused(self, ci: tuple[float, ...]) -> None:
        from gcpsig.supervised.test_c import auc_interval_above_chance

        with pytest.raises(ValueError):
            auc_interval_above_chance(ci)


class TestSummaryCi:
    """The per-fold Student-t CI — the interval the §6.3 decision rule reads.

    ``chance_consistent`` is ``ci_lo <= 0.5 <= ci_hi``, so this helper *is* Test C's
    verdict, and it had no direct test. Every existing assertion is either a
    containment check (satisfied by a CI that is too wide) or a same-seed
    comparison (satisfied by any CI at all), which leaves the dispersion estimate,
    the degrees of freedom and the half-width unconstrained.

    The oracle is the construction named in ``docs/phase3_diagnostics.md``
    ("AUC CI construction: per-fold t-CI"), ``mean ± t(0.975, K − 1) · sd / √K``,
    computed by hand here from a published t critical value rather than from scipy —
    so the assertion does not re-derive the interval the same way the source does.
    """

    #: t(0.975, 4), the two-sided 95 % critical value at 4 degrees of freedom.
    #: Standard table value (e.g. Abramowitz & Stegun 26.7); K = 5 outer folds.
    T_CRIT_4_DF = 2.776445

    def test_matches_the_hand_computed_t_interval(self) -> None:
        from gcpsig.supervised.test_c import _summary_ci

        # Chosen so mean = 0.6 exactly and the interval sits strictly inside (0, 1):
        # neither clip is active, so a wrong half-width cannot hide behind max/min.
        fold_aucs = np.array([0.6, 0.7, 0.5, 0.8, 0.4])
        sd = math.sqrt(0.1 / 4.0)  # Σ(x−x̄)² = 0.10, ddof = 1 → /4
        half_width = self.T_CRIT_4_DF * sd / math.sqrt(5.0)

        mean, (lo, hi) = _summary_ci(fold_aucs)
        assert mean == pytest.approx(0.6, abs=1e-12)
        assert lo == pytest.approx(0.6 - half_width, abs=1e-6)
        assert hi == pytest.approx(0.6 + half_width, abs=1e-6)
        assert 0.0 < lo < hi < 1.0, "clipping must not be masking the half-width"

    def test_dispersion_is_the_sample_sd_not_the_population_sd(self) -> None:
        """``ddof = 1``: with K folds the estimate has K − 1 degrees of freedom.

        A population SD would shrink every Test C interval by ``√((K−1)/K)`` — 11 %
        at K = 5 — making ``chance_consistent`` read False more often than the
        pre-registered construction says it should.
        """
        from gcpsig.supervised.test_c import _summary_ci

        fold_aucs = np.array([0.6, 0.7, 0.5, 0.8, 0.4])
        _, (lo, hi) = _summary_ci(fold_aucs)
        population_half_width = self.T_CRIT_4_DF * math.sqrt(0.1 / 5.0) / math.sqrt(5.0)
        assert (hi - lo) / 2.0 != pytest.approx(population_half_width, abs=1e-6)
        assert (hi - lo) / 2.0 == pytest.approx(
            self.T_CRIT_4_DF * math.sqrt(0.1 / 4.0) / math.sqrt(5.0), abs=1e-6
        )

    def test_degenerate_folds_return_a_point_interval(self) -> None:
        from gcpsig.supervised.test_c import _summary_ci

        mean, (lo, hi) = _summary_ci(np.array([0.75, 0.75, 0.75]))
        assert (mean, lo, hi) == (0.75, 0.75, 0.75)

    def test_a_single_fold_has_no_ci(self) -> None:
        """K = 1 gives ``ddof = 1`` a zero denominator; it must raise, not emit NaN.

        The guard is ``k < 2``; relaxed to ``k < 1`` the function returns a
        ``(nan, nan)`` interval, and ``nan <= 0.5 <= nan`` is False — a silent
        "not chance-consistent" verdict from one fold's worth of data.
        """
        from gcpsig.supervised.test_c import _summary_ci

        with pytest.raises(ValueError, match="at least 2 folds"):
            _summary_ci(np.array([0.7]))


class TestFeaturesEntryValidation:
    """The features entry's own guards, none of which its tests reached.

    ``test_rejects_mismatched_dimension`` above passes two ``(8, 100)`` matrices —
    equal to each other and both 2-D — so it is rejected by the *later*
    ``feature dim … does not match n_channels`` check, never by the shape guard on
    the line before. And the fold-count guard was only ever satisfied, never
    located: nothing ran at ``min(n_event, n_baseline) == n_outer_folds``, and
    nothing ran with unbalanced classes, so ``min`` and ``max`` were
    interchangeable there.
    """

    #: Σ_{n=1}^{4} 2^n — the feature dim for n_channels = 2 at depth 4.
    DIM = 30

    def _features(self, n_rows: int, dim: int | None = None) -> npt.NDArray[np.float64]:
        rng = np.random.default_rng(4242 + n_rows)
        return rng.standard_normal((n_rows, self.DIM if dim is None else dim))

    def test_unequal_feature_dimensions_rejected_by_the_shape_guard(self) -> None:
        from gcpsig.supervised.test_c import run_test_c_on_features

        with pytest.raises(ValueError, match="equal feature dim"):
            run_test_c_on_features(
                self._features(8),
                self._features(8, dim=20),
                depth=4,
                seed=1,
                n_channels=2,
                n_outer_folds=2,
                n_inner_folds=2,
            )

    def test_non_2d_input_rejected_by_the_shape_guard(self) -> None:
        from gcpsig.supervised.test_c import run_test_c_on_features

        with pytest.raises(ValueError, match="equal feature dim"):
            run_test_c_on_features(
                self._features(8),
                self._features(8).reshape(8, self.DIM, 1),
                depth=4,
                seed=1,
                n_channels=2,
                n_outer_folds=2,
                n_inner_folds=2,
            )

    def test_exactly_n_outer_folds_per_class_is_accepted(self) -> None:
        """The smallest legal sample size. ``<`` must not be ``<=``."""
        from gcpsig.supervised.test_c import run_test_c_on_features

        res = run_test_c_on_features(
            self._features(5),
            self._features(5),
            depth=4,
            seed=3,
            n_channels=2,
            n_outer_folds=5,
            n_inner_folds=2,
        )
        assert res.n_events == 5
        assert res.n_baselines == 5

    def test_the_smaller_class_is_what_the_fold_guard_reads(self) -> None:
        """Unbalanced classes: ``min``, not ``max``, decides whether K-fold can run.

        With ``max`` the guard passes and StratifiedKFold fails later with its own
        message, so the pre-registered explanation of *why* the run is impossible is
        replaced by an sklearn internal.
        """
        from gcpsig.supervised.test_c import run_test_c_on_features

        with pytest.raises(ValueError, match=r"min\(n_event, n_baseline\) = 3 < n_outer_folds = 5"):
            run_test_c_on_features(
                self._features(3),
                self._features(12),
                depth=4,
                seed=3,
                n_channels=2,
                n_outer_folds=5,
                n_inner_folds=2,
            )


class TestFeasibilityGuardBoundaries:
    """The inner-CV and feature-dimension guards, approached from both sides.

    The outer-fold guard was closed earlier in this audit. These two sit immediately
    below it and were never located: nothing ran at exactly the boundary, so `<` and
    `<=` were interchangeable, and nothing produced a zero-width feature matrix.

    The inner guard's arithmetic matters because it is a *prediction* about what the
    outer split will leave: `min_class * (K - 1) // K` is the smallest per-class count
    the inner CV will see. Floor division is the conservative direction, and true
    division would over-estimate it and let an infeasible configuration through to an
    sklearn error instead of the pre-registered message.
    """

    @staticmethod
    def _paths(n: int, seed: int) -> list[npt.NDArray[np.float64]]:
        return make_paths_from_generator(
            BinomialNullGenerator(), n_paths=n, n_seconds=60, n_eggs=4, seed=seed
        )

    def test_the_inner_fold_guard_sits_where_floor_division_puts_it(self) -> None:
        # 6 per class, K = 5 outer: inner training set holds 6*4//5 = 4 per class.
        # 4 inner folds is feasible; 5 is not, and true division (4.8) would say it is.
        ev, ba = self._paths(6, 41_000), self._paths(6, 42_000)
        common: dict[str, object] = {"depth": 4, "n_outer_folds": 5, "seed": 3}
        assert run_test_c(ev, ba, n_inner_folds=4, **common) is not None  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="inner 5-fold CV requires"):
            run_test_c(ev, ba, n_inner_folds=5, **common)  # type: ignore[arg-type]

    def test_a_zero_channel_path_is_refused_upstream(self) -> None:
        """``X_full.shape[1] < 1`` is unreachable, and this records why.

        The only way to reach a zero-width feature matrix is a zero-channel path, and
        `truncated_signature` refuses that first with its own message. So the guard in
        `run_test_c` is a second line of defence behind a stricter one, and both of its
        mutants are equivalent — there is no input that distinguishes them.

        What is worth pinning is that the refusal happens at all, and says something
        useful about the cause rather than dying inside sklearn.
        """
        empty = [np.zeros((60, 0)) for _ in range(15)]
        with pytest.raises(ValueError, match="at least 1 channel"):
            run_test_c(empty, empty, depth=4, seed=3)


class TestTheLabelPermutationP:
    """§6.3: B permutations of the event/non-event labels, each recomputing the full nested-CV
    AUC, with p = (1 + #{AUC_perm ≥ AUC_obs}) / (B + 1). Oracle: the permutation applied by hand
    with the documented stream, and the nested CV run on it directly."""

    @staticmethod
    def _features() -> tuple[np.ndarray, np.ndarray]:
        rng = np.random.default_rng(611)
        dim = 4 + 16 + 64 + 256
        return rng.standard_normal((10, dim)) + 0.3, rng.standard_normal((20, dim))

    def test_each_permutation_is_the_nested_cv_on_shuffled_labels(self) -> None:
        from sklearn.metrics import roc_auc_score

        from gcpsig.config import RNG_SEED
        from gcpsig.supervised.test_c import (
            LABEL_PERMUTATION_STREAM,
            label_permutation_aucs,
            nested_cv_out_of_fold,
        )

        ev, bl = self._features()
        got = label_permutation_aucs(ev, bl, depth=4, seed=17, permutations=range(2, 4))
        x = np.vstack([ev, bl])
        y = np.asarray([1] * 10 + [0] * 20)
        for k, value in zip(range(2, 4), got, strict=True):
            stream = np.random.SeedSequence(RNG_SEED, spawn_key=(LABEL_PERMUTATION_STREAM, k))
            shuffled = np.random.default_rng(stream).permutation(y)
            assert shuffled.sum() == 10, "the counts are kept"
            folds = nested_cv_out_of_fold(x, shuffled, n_outer_folds=5, n_inner_folds=5, seed=17)
            assert value == float(np.mean([roc_auc_score(a, b) for a, b in folds]))

    def test_blocks_compose(self) -> None:
        from gcpsig.supervised.test_c import label_permutation_aucs

        ev, bl = self._features()
        whole = label_permutation_aucs(ev, bl, depth=4, seed=3, permutations=range(0, 3))
        parts = np.concatenate(
            [
                label_permutation_aucs(ev, bl, depth=4, seed=3, permutations=range(0, 1)),
                label_permutation_aucs(ev, bl, depth=4, seed=3, permutations=range(1, 3)),
            ]
        )
        assert np.array_equal(whole, parts)

    def test_the_observed_auc_is_the_unpermuted_fit(self) -> None:
        """The p compares like with like: the observed AUC is run_test_c_on_features' fold mean."""
        from gcpsig.supervised.test_c import nested_cv_out_of_fold, run_test_c_on_features

        ev, bl = self._features()
        result = run_test_c_on_features(ev, bl, depth=4, seed=3)
        x, y = np.vstack([ev, bl]), np.asarray([1] * 10 + [0] * 20)
        from sklearn.metrics import roc_auc_score

        folds = nested_cv_out_of_fold(x, y, n_outer_folds=5, n_inner_folds=5, seed=3)
        assert result.full_signature_auc == float(np.mean([roc_auc_score(a, b) for a, b in folds]))

    @pytest.mark.parametrize(
        ("observed", "perms", "p"),
        [(0.6, [0.5, 0.6, 0.7], 3 / 4), (0.9, [0.5, 0.6], 1 / 3), (0.1, [0.5, 0.6], 1.0)],
    )
    def test_p_counts_ties_against_the_observed(
        self, observed: float, perms: list[float], p: float
    ) -> None:
        from gcpsig.supervised.test_c import label_permutation_p

        assert label_permutation_p(observed, np.asarray(perms)) == p

    @pytest.mark.parametrize(
        ("observed", "perms"),
        [
            (0.6, []),
            (float("nan"), [0.5]),
            (0.6, [0.5, float("nan")]),
            # Finite and no AUC: until 2026-12-15 an observed 1.7 read p = 1/(B + 1).
            (1.7, [0.5]),
            (-0.1, [0.5]),
            (0.6, [0.5, 1.7]),
            (0.6, [0.5, -0.1]),
        ],
    )
    def test_p_without_finite_input_is_refused(self, observed: float, perms: list[float]) -> None:
        from gcpsig.supervised.test_c import label_permutation_p

        with pytest.raises(ValueError):
            label_permutation_p(observed, np.asarray(perms, dtype=float))

    @pytest.mark.parametrize(("observed", "p"), [(0.0, 1.0), (1.0, 2 / 4)])
    def test_an_auc_at_either_end_of_its_range_is_read(self, observed: float, p: float) -> None:
        from gcpsig.supervised.test_c import label_permutation_p, permutation_shift_interval

        null = np.asarray([0.0, 0.5, 1.0])
        assert label_permutation_p(observed, null) == p
        lo, hi = permutation_shift_interval(observed, null)
        assert lo < observed < hi


class TestThePermutationShiftInterval:
    """§6.3's interval since amendment 2026-11-19: [AUC − (q₉₇.₅ − 0.5), AUC − (q₂.₅ − 0.5)], the
    quantiles those of the label-permutation AUCs, interpolated linearly between order statistics.

    Oracles: the amendment's definition on a null whose quantiles are known exactly; the
    measurement driver's own construction (``scripts/study1_test_c_interval.py``), which the
    choice was made on; and the identity that the amendment's §7.1 note rests on, that the
    interval and the p read off one null cannot put a result at p ≥ 0.20 above 0.5."""

    def test_the_definition_on_a_null_with_known_quantiles(self) -> None:
        from gcpsig.supervised.test_c import permutation_shift_interval

        # 101 evenly spaced AUCs from 0.40 to 0.60: the 2.5th percentile sits at rank 2.5, 0.405,
        # and the 97.5th at rank 97.5, 0.595, by linear interpolation.
        null = np.linspace(0.40, 0.60, 101)
        lo, hi = permutation_shift_interval(0.55, null)
        assert lo == pytest.approx(0.55 - (0.595 - 0.5), abs=1e-12)
        assert hi == pytest.approx(0.55 - (0.405 - 0.5), abs=1e-12)

    def test_it_is_the_construction_the_choice_was_measured_on(self) -> None:
        import importlib.util

        # Registered under the name its own test module loads it by: its dataclasses resolve their
        # annotations through ``sys.modules``.
        import sys

        from gcpsig.supervised.test_c import permutation_shift_interval

        driver = sys.modules.get("study1_test_c_interval")
        if driver is None:
            path = Path(__file__).resolve().parents[2] / "scripts" / "study1_test_c_interval.py"
            spec = importlib.util.spec_from_file_location("study1_test_c_interval", path)
            assert spec is not None and spec.loader is not None
            driver = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = driver
            spec.loader.exec_module(driver)
        rng = np.random.default_rng(1119)
        null = 0.5 + 0.02 * rng.standard_normal(999)
        aucs = np.asarray([0.47, 0.5, 0.52, 0.56])
        theirs = driver.perm_shift_interval(aucs, null, leave_one_out=False)
        for auc, (lo, hi) in zip(aucs, theirs, strict=True):
            assert permutation_shift_interval(float(auc), null) == (lo, hi)

    def test_a_weak_p_never_has_the_interval_wholly_above_chance(self) -> None:
        """The §7.1 note: wholly above 0.5 needs AUC > q₉₇.₅, so p ≤ (1 + 2.5% of B)/(B + 1)."""
        from gcpsig.supervised.test_c import (
            auc_interval_above_chance,
            label_permutation_p,
            permutation_shift_interval,
        )

        rng = np.random.default_rng(20261119)
        null = 0.5 + 0.02 * rng.standard_normal(10_000)
        above = 0
        for auc in np.linspace(0.44, 0.58, 2_801):
            p = label_permutation_p(float(auc), null)
            interval = permutation_shift_interval(float(auc), null)
            if auc_interval_above_chance(interval):
                above += 1
                assert p <= (1 + 0.025 * null.size) / (null.size + 1)
            if p >= 0.20:
                assert not auc_interval_above_chance(interval)
        assert above > 0, "no AUC on the grid put the interval above 0.5: the test read nothing"

    @pytest.mark.parametrize(
        ("observed", "perms", "level"),
        [
            (0.6, [], 0.95),
            (float("nan"), [0.5], 0.95),
            (0.6, [0.5, float("inf")], 0.95),
            (1.7, [0.5], 0.95),
            (-0.1, [0.5], 0.95),
            (0.6, [0.5, 1.7], 0.95),
            (0.6, [0.5, -0.1], 0.95),
            (0.6, [0.5, 0.6], 0.0),
            (0.6, [0.5, 0.6], 1.0),
        ],
    )
    def test_input_it_cannot_read_is_refused(
        self, observed: float, perms: list[float], level: float
    ) -> None:
        from gcpsig.supervised.test_c import permutation_shift_interval

        with pytest.raises(ValueError):
            permutation_shift_interval(observed, np.asarray(perms, dtype=float), level=level)


def test_grouped_folds_keep_every_group_whole() -> None:
    from gcpsig.supervised import test_c as tc

    rng = np.random.default_rng(3)
    groups = np.repeat(np.arange(40), 6)
    y = np.tile(np.asarray([1, 0, 0, 0, 0, 0]), 40)
    x = rng.standard_normal((y.size, 4))
    for train, test in tc._splitter(5, 11, grouped=True).split(x, y, groups):
        assert not set(groups[train]) & set(groups[test])
    # Ungrouped, the splitter is the registered StratifiedKFold.
    assert type(tc._splitter(5, 11, grouped=False)).__name__ == "StratifiedKFold"


def test_grouped_test_c_hands_its_groups_to_the_inner_search(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from gcpsig.supervised import test_c as tc

    seen: list[object] = []
    fit = GridSearchCV.fit

    def spy(self: object, X: object, y: object = None, **params: object) -> object:
        seen.append(params.get("groups"))
        return fit(self, X, y, **params)

    monkeypatch.setattr(GridSearchCV, "fit", spy)
    rng = np.random.default_rng(4)
    ev, bl = rng.standard_normal((40, 340)), rng.standard_normal((200, 340))
    groups = (np.arange(40), np.tile(np.arange(40), 5))
    result = tc.run_test_c_on_features(ev, bl, depth=4, seed=5, groups=groups)
    assert 0.0 <= result.full_signature_auc <= 1.0
    assert seen and all(g is not None for g in seen)
    seen.clear()
    tc.run_test_c_on_features(ev, bl, depth=4, seed=5)
    assert seen and all(g is None for g in seen)


def test_groups_of_the_wrong_length_are_refused() -> None:
    from gcpsig.supervised import test_c as tc

    rng = np.random.default_rng(6)
    ev, bl = rng.standard_normal((40, 340)), rng.standard_normal((200, 340))
    with pytest.raises(ValueError):
        tc.run_test_c_on_features(ev, bl, depth=4, seed=5, groups=(np.arange(39), np.arange(200)))


# ---------------------------------------------------------------------------------------------
# The registered-period reading's permutation, within each event's block (amendment 2026-11-25)
# ---------------------------------------------------------------------------------------------


def test_a_within_group_shuffle_moves_labels_only_inside_each_group() -> None:
    from gcpsig.supervised.test_c import permute_within_groups

    groups = np.repeat(np.arange(30), 6)
    y = np.zeros(180, dtype=np.int_)
    y[::6] = 1
    rng = np.random.default_rng(0)
    seen: dict[int, set[int]] = {g: set() for g in range(30)}
    for _ in range(200):
        out = permute_within_groups(y, groups, rng)
        assert all(out[groups == g].sum() == 1 for g in range(30))
        for g in range(30):
            seen[g].add(int(np.flatnonzero(out[groups == g])[0]))
    # Every schedule of every block is drawn as its event.
    assert all(drawn == set(range(6)) for drawn in seen.values())
    with pytest.raises(ValueError):
        permute_within_groups(y, groups[:-1], rng)


def test_grouped_label_permutation_reads_the_within_group_shuffle_and_grouped_folds() -> None:
    """Oracle: permutation k's AUC rebuilt from its stream, the within-group shuffle and the
    grouped nested CV, which run_test_c_on_features's grouped reading uses."""
    from gcpsig.config import RNG_SEED
    from gcpsig.supervised.test_c import (
        LABEL_PERMUTATION_STREAM,
        _per_fold_auc_via_nested_cv,
        label_permutation_aucs,
        permute_within_groups,
    )

    rng = np.random.default_rng(3)
    dim = sum(4**n for n in range(1, 5))
    events = rng.standard_normal((10, dim))
    baselines = rng.standard_normal((50, dim))
    owners = (tuple(range(10)), tuple(e for e in range(10) for _ in range(5)))
    got = label_permutation_aucs(
        events, baselines, depth=4, seed=7, permutations=range(2, 4), groups=owners
    )
    X = np.vstack([events, baselines])
    y = np.asarray([1] * 10 + [0] * 50, dtype=np.int_)
    labels = np.asarray(owners[0] + owners[1], dtype=np.int_)
    for i, k in enumerate(range(2, 4)):
        stream = np.random.SeedSequence(RNG_SEED, spawn_key=(LABEL_PERMUTATION_STREAM, k))
        permuted = permute_within_groups(y, labels, np.random.default_rng(stream))
        want = np.mean(
            _per_fold_auc_via_nested_cv(
                X, permuted, n_outer_folds=5, n_inner_folds=5, seed=7, groups=labels
            )
        )
        assert got[i] == pytest.approx(want, abs=1e-12)
    ungrouped = label_permutation_aucs(events, baselines, depth=4, seed=7, permutations=range(2, 4))
    assert not np.array_equal(got, ungrouped)
