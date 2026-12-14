"""§7.8-D2's era check split in two: each replicate scored alone, then the verdict from the p-values.

``run_era_check`` was one call over every replicate's features. The real-archive driver
(``scripts/study1_era_check.py``) scores each replicate as its own task and composes the verdict
afterwards, so the check was split on 2026-12-06 into :func:`epoch_replicate_p` and
:func:`era_check_verdict`, with ``run_era_check`` their composition. Oracles:

- **the composition:** ``run_era_check`` on a set of replicates and ``era_check_verdict`` on the
  p-values ``epoch_replicate_p`` gives each, one at a time and in a shuffled order, are the same
  result, field for field. Test A runs for real (the era check's engine), at a small B with a
  reason;
- **production's Test A** (``docs/optimization_ledger.md`` row 26): ``epoch_replicate_p`` scores
  by sufficient sums, and its p is ``run_test_a_on_features``'s on the same features, c, B and
  seed, at group sizes down to the merge floor's; it refuses what production refuses, in order;
  and headline Test A, whose engine is not changed, still runs ``permutation_test`` with
  ``linear_mmd_squared`` (a spy, and the one module besides the engine's that names it);
- **NumPy's own spawn:** a replicate's seed is the ``r``-th child that ``SeedSequence.spawn`` gives
  the epoch's sequence, so it does not depend on how many replicates the epoch has;
- **the pins the driver relies on**, each against the constant it must equal;
- **the merge rule's words, worked by hand** for why each merge is made (:func:`merge_with_reasons`):
  §7.8-D2's three counts and the owner's two cases of 2026-12-10 (round 7's I1 and set F's joint
  case (option C), amendment 2026-12-10, third entry), an epoch where some event has no possible
  placement and one with a seeded placement that cannot be drawn, asked in that order.
"""

from __future__ import annotations

import hashlib

import numpy as np
import pytest

from gcpsig.config import RNG_SEED
from gcpsig.controls.runners import era_check as ec
from gcpsig.controls.runners import era_uniformity
from gcpsig.controls.runners.event_set_calibration import (
    DEFAULT_N_BASELINE_PER_EVENT,
    DEFAULT_T_SECONDS,
)
from gcpsig.eventset.epochs import MERGED_SEPARATOR
from gcpsig.eventset.matching import N_BASELINE
from gcpsig.paths.features import N_CHANNELS
from gcpsig.paths.signature import HEADLINE_DEPTH, truncated_signature_dim
from gcpsig.supervised.phase3.run import HEADLINE_T

# A run that reads trial values from a file computes the §5.1 feature through iisignature
# (amendment 2026-12-10, sixth entry): this module's runs, its module fixtures included, are held
# to it (``tests/conftest.py``, ``iisignature_only``).
pytestmark = pytest.mark.usefixtures("iisignature_only")

REASON = "unit test: the split's composition at a small B"
DIM = sum(N_CHANNELS**n for n in range(1, HEADLINE_DEPTH + 1))
PLAN = (ec.MergedEpoch(("e00",), 3), ec.MergedEpoch(("e01", "e02"), 4))
REPLICATES = 6


def _replicates() -> dict[str, list[ec.EpochReplicate]]:
    rng = np.random.default_rng([7_821, 2026, 12, 6])
    out: dict[str, list[ec.EpochReplicate]] = {}
    for m in PLAN:
        out[m.label] = [
            ec.EpochReplicate(
                event_features=rng.normal(size=(m.n_events, DIM)),
                baseline_features=rng.normal(size=(10 * m.n_events, DIM)),
                sub_window_tau=3,
                window_seconds=900,
            )
            for _ in range(REPLICATES)
        ]
    return out


class TestTheSplitIsTheWhole:
    def test_the_verdict_from_single_p_values_is_run_era_check_s(self) -> None:
        reps = _replicates()
        whole = ec.run_era_check(reps, plan=PLAN, c_phi=0.5, B=99, exploratory_reason=REASON)
        order = [(label, r) for label in reps for r in range(REPLICATES)]
        np.random.default_rng(1).shuffle(order)
        p: dict[str, dict[int, float]] = {label: {} for label in reps}
        for label, r in order:
            rep = reps[label][r]
            ec.check_epoch_replicate(rep, where="test", n_events=len(rep.event_features))
            p[label][r] = ec.epoch_replicate_p(
                rep, epoch=label, replicate=r, c_phi=0.5, B=99, exploratory_reason=REASON
            )
        split = ec.era_check_verdict(
            {label: [p[label][r] for r in range(REPLICATES)] for label in reps},
            plan=PLAN,
            c_phi=0.5,
            B=99,
            exploratory_reason=REASON,
        )
        assert split == whole
        assert len({v for vs in p.values() for v in vs.values()}) > 1  # the p-values vary

    def test_the_verdict_refuses_epochs_that_are_not_the_plan_s(self) -> None:
        with pytest.raises(ValueError):
            ec.era_check_verdict(
                {"e00": [0.5] * 200}, plan=PLAN, c_phi=0.5, B=10_000, exploratory_reason=None
            )

    def test_the_verdict_refuses_fewer_than_the_floor_without_a_reason(self) -> None:
        from gcpsig.mmd.permutation import ProtocolViolationError

        p = {m.label: [0.5] * (ec.ERA_CHECK_REPLICATE_FLOOR - 1) for m in PLAN}
        with pytest.raises(ProtocolViolationError):
            ec.era_check_verdict(p, plan=PLAN, c_phi=0.5)


#: One epoch holding the replicate floor's p-values, so the epoch check, which refuses a short
#: stream without a reason with the same type as the B floor, is met and cannot answer for it.
_ONE = (ec.MergedEpoch(("e1",), 12),)
_AT_THE_FLOOR = {
    _ONE[0].label: [
        (i + 0.5) / ec.ERA_CHECK_REPLICATE_FLOOR for i in range(ec.ERA_CHECK_REPLICATE_FLOOR)
    ]
}


class TestTheComposerRefusesTheConfiguration:
    """``era_check_verdict`` is the call ``scripts/study1_era_check.py``'s compose step makes, and
    ``era_freeze.era_verdict_failures`` re-derives every stored decision through it; neither calls
    ``run_era_check``. The configuration refusals were reached only through ``run_era_check``, where
    ``epoch_replicate_p`` checks B and c again, so the composer's own refusal could be deleted
    with every test green (end mutation campaign, batch C, ``era_check.py`` 454, 457 and 637;
    ``docs/testing_instructions.md`` §2.5)."""

    def test_b_below_the_floor_is_refused_without_a_reason(self) -> None:
        """Oracle: ``CLAUDE.md``, "Do not use B < 10,000 for any pre-registered permutation test",
        and ``run_era_check``'s Raises clause (``ProtocolViolationError`` for B below the floor
        without a reason), which ``era_check_verdict``'s adopts. The mirror: the same p-values at
        B = 10,000 compose the registered verdict, so the refusal is the floor's, not the input's."""
        from gcpsig.mmd.permutation import B_PREREG, ProtocolViolationError

        with pytest.raises(ProtocolViolationError):
            ec.era_check_verdict(_AT_THE_FLOOR, plan=_ONE, c_phi=1.0, B=1_000)
        assert ec.era_check_verdict(_AT_THE_FLOOR, plan=_ONE, c_phi=1.0, B=B_PREREG).registered

    @pytest.mark.parametrize("c_phi", [0.0, -1.0, float("inf")])
    def test_a_c_that_is_not_positive_and_finite_is_refused_even_with_a_reason(
        self, c_phi: float
    ) -> None:
        """Oracle: ``run_era_check``'s docstring, c "is always positive and finite: at c = 0 every
        p-value is 1 and the check adopts the match from no information". With a reason, so the
        registered-grid check (``require_prereg_c``, the same type without one) is not what
        answers; three p-values, which the reason admits."""
        with pytest.raises(ValueError):
            ec.era_check_verdict(
                {_ONE[0].label: [0.3, 0.6, 0.9]}, plan=_ONE, c_phi=c_phi, exploratory_reason=REASON
            )

    def test_a_positive_finite_c_off_the_grid_is_composed_with_a_reason(self) -> None:
        """The mirror: a guard refusing every c would pass the test above."""
        got = ec.era_check_verdict(
            {_ONE[0].label: [0.3, 0.6, 0.9]}, plan=_ONE, c_phi=0.7, exploratory_reason=REASON
        )
        assert got.registered is False and got.config_echo["c_phi"] == 0.7


class TestTheSeed:
    @pytest.mark.parametrize("label", ["e00", "e01+e02"])
    @pytest.mark.parametrize("replicate", [0, 1, 199])
    def test_a_replicate_s_seed_is_the_r_th_spawned_child(self, label: str, replicate: int) -> None:
        key = int.from_bytes(hashlib.blake2b(label.encode(), digest_size=4).digest(), "big")
        parent = np.random.SeedSequence([RNG_SEED, ec._ERA_CHECK_SALT, key])
        child = parent.spawn(replicate + 1)[replicate]
        want = int(child.generate_state(1, dtype=np.uint32)[0])
        assert ec.era_check_seed(label, replicate) == want

    def test_seeds_differ_by_epoch_and_replicate(self) -> None:
        seeds = {ec.era_check_seed(e, r) for e in ("e00", "e01") for r in range(50)}
        assert len(seeds) == 100

    @pytest.mark.parametrize(("epoch", "replicate"), [(0, 0), ("e00", -1), ("e00", True)])
    def test_a_seed_it_cannot_name_is_refused(self, epoch: object, replicate: object) -> None:
        with pytest.raises((TypeError, ValueError)):
            ec.era_check_seed(epoch, replicate)  # type: ignore[arg-type]


class TestThePins:
    def test_the_check_s_window_is_the_headline_t_and_the_calibration_s(self) -> None:
        assert ec.ERA_CHECK_T_SECONDS == HEADLINE_T == DEFAULT_T_SECONDS == 900

    def test_the_baselines_per_event_are_section_4_5_s(self) -> None:
        assert N_BASELINE == DEFAULT_N_BASELINE_PER_EVENT == 10

    def test_a_merged_label_joins_with_the_calendar_s_separator(self) -> None:
        assert PLAN[1].label == MERGED_SEPARATOR.join(("e01", "e02")) == "e01+e02"

    def test_era_uniformity_re_exports_the_same_objects(self) -> None:
        for name in (
            "run_era_check",
            "merge_small_epochs",
            "MergedEpoch",
            "EraCheckResult",
            "EpochReplicate",
            "ERA_CHECK_REPLICATE_FLOOR",
        ):
            assert getattr(era_uniformity, name) is getattr(ec, name)


class TestTheMergeReasons:
    """Why each merge is made (:func:`ec.merge_with_reasons`), worked by hand: an epoch with fewer
    than two events, with an event that has no possible placement, with a seeded placement that
    cannot be drawn (the owner's decision of 2026-12-10 on round 7's I1 and set F's joint case
    (option C), amendment 2026-12-10, third entry), with a set short of two baselines, or of 45
    labelings, joins the preceding epoch; the rule asks in that order and stops at the first."""

    COUNTS = (("a", 5), ("b", 3), ("c", 4))

    @staticmethod
    def _steps(counts: object, **kw: object) -> tuple[ec.MergeStep, ...]:
        _, steps = ec.merge_with_reasons(counts, **kw)  # type: ignore[arg-type]
        return steps

    def test_each_reason_by_hand(self) -> None:
        b = ("b",)
        assert self._steps((("a", 5), ("b", 1), ("c", 4))) == (
            ec.MergeStep(b, ec.TOO_FEW_EVENTS, ("a",)),
        )
        assert self._steps(self.COUNTS, placeable=lambda m: m != b) == (
            ec.MergeStep(b, ec.NO_PLACEMENT, ("a",)),
        )
        assert self._steps(self.COUNTS, drawn=lambda m: m != b) == (
            ec.MergeStep(b, ec.NOT_DRAWN, ("a",)),
        )
        assert self._steps(self.COUNTS, smallest_baselines=lambda m: 1 if m == b else 30) == (
            ec.MergeStep(b, ec.TOO_FEW_BASELINES, ("a",)),
        )
        # Two events against seven baselines: C(9, 2) = 36 labelings, short of 45; eight give 45.
        counts = (("a", 5), ("b", 2), ("c", 4))
        assert self._steps(counts, smallest_baselines=lambda m: 7 if m == b else 30) == (
            ec.MergeStep(b, ec.TOO_FEW_LABELINGS, ("a",)),
        )
        assert self._steps(counts, smallest_baselines=lambda m: 8 if m == b else 30) == ()
        # The plan is merge_small_epochs', whatever the reason.
        plan, _ = ec.merge_with_reasons(self.COUNTS, placeable=lambda m: m != b)
        assert plan == ec.merge_small_epochs(self.COUNTS, placeable=lambda m: m != b)
        assert plan == (ec.MergedEpoch(("a", "b"), 8), ec.MergedEpoch(("c",), 4))

    def test_the_first_epoch_joins_the_following_and_chains_are_recorded_in_order(self) -> None:
        """Only a group holding c can be placed: a joins b, the following epoch, and a+b, still the
        first and still unplaceable, joins c; both merges are recorded, in the order made."""
        plan, steps = ec.merge_with_reasons(
            (("a", 3), ("b", 0), ("c", 4)), placeable=lambda m: "c" in m
        )
        assert steps == (
            ec.MergeStep(("a",), ec.NO_PLACEMENT, ("b",)),
            ec.MergeStep(("a", "b"), ec.NO_PLACEMENT, ("c",)),
        )
        assert plan == (ec.MergedEpoch(("a", "b", "c"), 7),)

    def test_it_asks_in_order_and_stops_at_the_first(self) -> None:
        """An epoch of one event is never asked whether it can be placed; one that cannot be is
        never asked whether its placements were drawn; one whose placements were not all drawn is
        never asked for its baselines: it has no complete pseudo-event sets to count them on."""
        asked: dict[str, list[tuple[str, ...]]] = {"placeable": [], "drawn": [], "baselines": []}

        def placeable(m: tuple[str, ...]) -> bool:
            asked["placeable"].append(m)
            return m != ("c",)

        def drawn(m: tuple[str, ...]) -> bool:
            asked["drawn"].append(m)
            return m != ("e",)

        def baselines(m: tuple[str, ...]) -> int:
            asked["baselines"].append(m)
            return 30

        ec.merge_with_reasons(
            (("a", 5), ("b", 1), ("c", 3), ("d", 4), ("e", 4), ("f", 4)),
            placeable=placeable,
            drawn=drawn,
            smallest_baselines=baselines,
        )
        assert ("b",) not in asked["placeable"] and ("c",) in asked["placeable"]
        assert ("c",) not in asked["drawn"] and ("e",) in asked["drawn"]
        assert ("e",) not in asked["baselines"] and ("a",) in asked["baselines"]

    @pytest.mark.parametrize("answer", [1, None, "yes"], ids=["an-int", "none", "a-string"])
    def test_a_placeable_answer_that_is_not_a_bool_is_refused(self, answer: object) -> None:
        with pytest.raises(TypeError):
            ec.merge_with_reasons(self.COUNTS, placeable=lambda m: answer)  # type: ignore[arg-type,return-value]

    @pytest.mark.parametrize("answer", [0, None, "yes"], ids=["an-int", "none", "a-string"])
    def test_a_drawn_answer_that_is_not_a_bool_is_refused(self, answer: object) -> None:
        """A replicate, 0 among them, is not an answer: the caller says whether all were drawn."""
        with pytest.raises(TypeError):
            ec.merge_with_reasons(self.COUNTS, drawn=lambda m: answer)  # type: ignore[arg-type,return-value]
        # The mirror: a bool is read.
        assert ec.merge_small_epochs(self.COUNTS, drawn=lambda m: True) == tuple(
            ec.MergedEpoch((label,), n) for label, n in self.COUNTS
        )

    def test_every_epoch_without_a_placement_is_refused_merged_into_one(self) -> None:
        with pytest.raises(ValueError):
            ec.merge_with_reasons(self.COUNTS, placeable=lambda m: False)
        # The mirror: placeable once merged whole, it is one epoch.
        assert ec.merge_small_epochs(self.COUNTS, placeable=lambda m: len(m) == 3) == (
            ec.MergedEpoch(("a", "b", "c"), 12),
        )

    def test_a_step_s_record(self) -> None:
        step = ec.MergeStep(("b", "c"), ec.NO_PLACEMENT, ("a",))
        assert step.as_record() == {
            "members": ["b", "c"],
            "reason": "an_event_with_no_placement",
            "into": ["a"],
        }
        assert ec.MERGE_REASONS == (
            ec.TOO_FEW_EVENTS,
            ec.NO_PLACEMENT,
            ec.NOT_DRAWN,
            ec.TOO_FEW_BASELINES,
            ec.TOO_FEW_LABELINGS,
        )
        assert len(set(ec.MERGE_REASONS)) == 5


class TestTheAudit:
    def test_shares_by_hand(self) -> None:
        shares = ec.pool_era_shares([0, 1], [[0, 0, 1, 0], [1, 0]])
        assert shares == (0.75, 0.5)

    def test_ragged_lengths_are_refused(self) -> None:
        with pytest.raises(ValueError):
            ec.pool_era_shares([0, 1], [[0]])


class TestTheCleanAdoptionRate:
    """A clean archive's probability of adopting the era match at E′, reported beside E′ (amendment
    2026-12-08, seventh entry). Oracle: ``docs/phase6_diagnostics.md`` 2026-10-01 (third entry)'s
    table of 1 − 0.9076^E, at three decimals as that table prints it, and its per-epoch rate."""

    def test_the_per_epoch_rate_is_the_measured_one(self) -> None:
        assert ec.CLEAN_EPOCH_FAILURE_RATE == 0.0924

    @pytest.mark.parametrize(
        ("epochs", "printed"),
        [
            (1, 0.092),
            (2, 0.176),
            (5, 0.384),
            (8, 0.540),
            (10, 0.621),
            (15, 0.766),
            (20, 0.856),
            (30, 0.945),
            (50, 0.992),
        ],
    )
    def test_the_diagnostics_table(self, epochs: int, printed: float) -> None:
        assert round(ec.clean_adoption_rate(epochs), 3) == pytest.approx(printed, abs=1e-12)

    def test_the_amendment_s_figure_at_ten(self) -> None:
        """The seventh entry: "That is about 0.62 at ten"."""
        assert round(ec.clean_adoption_rate(10), 2) == 0.62

    @pytest.mark.parametrize("epochs", [0, -1, True, 2.0, "3"])
    def test_what_is_not_a_count_of_tested_epochs_is_refused(self, epochs: object) -> None:
        with pytest.raises(ValueError):
            ec.clean_adoption_rate(epochs)  # type: ignore[arg-type]


class TestTheEngineIsTheEraCheckSAlone:
    """Lever (i): the era check's Test A by sufficient sums, production's p, and no other caller."""

    @staticmethod
    def _rep(n: int, m: int, seed: int, dim: int = DIM) -> ec.EpochReplicate:
        rng = np.random.default_rng([seed, n, m])
        return ec.EpochReplicate(
            event_features=rng.normal(size=(n, dim)) * 0.3 + 0.05,
            baseline_features=rng.normal(size=(m, dim)) * 0.3,
            sub_window_tau=3,
            window_seconds=900,
        )

    @pytest.mark.parametrize(("n", "m"), [(2, 8), (2, 20), (3, 30), (12, 120)])
    @pytest.mark.parametrize("c_phi", [0.5, 1.0, 3.0])
    def test_its_p_is_production_test_a_s(self, n: int, m: int, c_phi: float) -> None:
        """At 2 + 8 rows (the merge floor's 45 labelings) about B/45 draws redraw the observed
        partition and tie it; the engine's band keeps the p production's there too."""
        from gcpsig.supervised.test_a import run_test_a_on_features

        for r in range(3):
            rep = self._rep(n, m, r)
            p = ec.epoch_replicate_p(
                rep, epoch="e03", replicate=r, c_phi=c_phi, B=999, exploratory_reason=REASON
            )
            production = run_test_a_on_features(
                rep.event_features,
                rep.baseline_features,
                depth=HEADLINE_DEPTH,
                T_seconds=900,
                c_phi=c_phi,
                kernel="linear",
                B=999,
                seed=ec.era_check_seed("e03", r),
                exploratory_reason=REASON,
            )
            assert p == production.p_value

    def test_it_scores_by_sums_and_never_by_the_gram_engine(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import gcpsig.mmd.permutation as pm
        import gcpsig.supervised.test_a as test_a

        seen: list[tuple[int, int, int]] = []
        from gcpsig.mmd.permutation import linear_sum_permutation_test as engine

        def spy(X: np.ndarray, Y: np.ndarray, B: int, *, seed: int | None = None) -> object:
            seen.append((len(X), len(Y), B))
            return engine(X, Y, B, seed=seed)

        def gram(*_a: object, **_k: object) -> object:
            raise AssertionError("the era check reached the Gram engine")

        monkeypatch.setattr(ec, "linear_sum_permutation_test", spy)
        monkeypatch.setattr(pm, "permutation_test", gram)
        monkeypatch.setattr(test_a, "permutation_test", gram)
        rep = self._rep(3, 30, 0)
        ec.epoch_replicate_p(
            rep, epoch="e00", replicate=0, c_phi=0.5, B=99, exploratory_reason=REASON
        )
        assert seen == [(3, 30, 99)]

    @pytest.mark.parametrize(
        ("change", "error"),
        [
            ({"B": 99, "exploratory_reason": None}, "protocol"),
            ({"B": 99, "exploratory_reason": None, "depth": 3}, "protocol"),
            ({"depth": 3}, "value"),
            ({"depth": 7}, "value"),
            ({"c_phi": 0.0}, "value"),
            ({"c_phi": -0.5}, "value"),
            ({"c_phi": float("nan")}, "value"),
            ({"c_phi": float("inf")}, "value"),
        ],
    )
    def test_it_refuses_what_production_refuses_in_its_order(
        self, change: dict[str, object], error: str
    ) -> None:
        from gcpsig.mmd.permutation import ProtocolViolationError
        from gcpsig.supervised.test_a import run_test_a_on_features

        expected = ProtocolViolationError if error == "protocol" else ValueError
        kw: dict[str, object] = {"c_phi": 0.5, "B": 99, "exploratory_reason": REASON}
        kw.update(change)
        # Features as wide as the depth asked, so that only the locked-depth refusal can refuse
        # an unlocked depth (at depth 5's width the φ-weighting's width check would too).
        width = truncated_signature_dim(N_CHANNELS, int(kw.get("depth", HEADLINE_DEPTH)))  # type: ignore[call-overload]
        rep = self._rep(3, 30, 0, dim=width)
        with pytest.raises(expected) as era_refusal:
            ec.epoch_replicate_p(rep, epoch="e00", replicate=0, **kw)  # type: ignore[arg-type]
        depth = kw.pop("depth", HEADLINE_DEPTH)
        with pytest.raises(expected) as production_refusal:
            run_test_a_on_features(
                rep.event_features,
                rep.baseline_features,
                depth=depth,  # type: ignore[arg-type]
                T_seconds=900,
                kernel="linear",
                seed=1,
                **kw,  # type: ignore[arg-type]
            )
        assert type(era_refusal.value) is type(production_refusal.value)

    def test_headline_test_a_still_runs_the_gram_engine(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Phase 3's headline read (``reports._headline_test_a``) and ``run_test_a_on_features``:
        ``permutation_test`` with ``linear_mmd_squared``, and the sum engine never reached."""
        import gcpsig.mmd.permutation as pm
        import gcpsig.supervised.test_a as test_a
        from gcpsig.mmd.statistic import linear_mmd_squared
        from gcpsig.supervised.phase3 import reports as rp
        from gcpsig.supervised.phase3.run import Phase3Config

        statistics: list[object] = []
        from gcpsig.mmd import permutation_test as production

        def spy(X: np.ndarray, Y: np.ndarray, statistic: object, **k: object) -> object:
            statistics.append(statistic)
            return production(X, Y, statistic, **k)  # type: ignore[arg-type]

        def sums(*_a: object, **_k: object) -> object:
            raise AssertionError("headline Test A reached the era check's engine")

        monkeypatch.setattr(test_a, "permutation_test", spy)
        monkeypatch.setattr(pm, "linear_sum_permutation_test", sums)
        monkeypatch.setattr(ec, "linear_sum_permutation_test", sums)
        rep = self._rep(3, 30, 0)
        config = Phase3Config(
            c_phi=0.5,
            effect_threshold=1e-3,
            auc_floor=0.54,
            period_floor_keep=4.5e-6,
            period_floor_flip=7.4e-6,
            period_auc_floor=0.52,
            B=99,
            exploratory_reason=REASON,
        )
        rp._headline_test_a(rep.event_features, rep.baseline_features, config, seed=1)
        test_a.run_test_a_on_features(
            rep.event_features,
            rep.baseline_features,
            depth=HEADLINE_DEPTH,
            T_seconds=900,
            c_phi=0.5,
            kernel="linear",
            B=99,
            seed=1,
            exploratory_reason=REASON,
        )
        assert statistics == [linear_mmd_squared, linear_mmd_squared]

    def test_only_the_era_check_and_the_sizing_name_the_sum_engine(self) -> None:
        """Read off the source tree itself: every module that names the engine is its own module,
        the era check's, or §9.5's sizing reach probe, the one part of §9.5's harness kept after
        its retirement (amendment 2026-12-08, seventh entry), whose sizing scores on it (the
        owner's decision of 2026-12-06, Q12, design notes ninth entry; the docstring's "its
        callers"). Adding a caller is a reviewed edit here."""
        from pathlib import Path

        src = Path(ec.__file__).resolve().parents[2]
        naming = sorted(
            p.relative_to(src).as_posix()
            for p in src.rglob("*.py")
            if "linear_sum_permutation_test" in p.read_text(encoding="utf-8")
        )
        assert naming == [
            "controls/runners/e_calibration.py",
            "controls/runners/era_check.py",
            "mmd/permutation.py",
        ]
