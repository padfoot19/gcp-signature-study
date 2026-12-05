"""§7.8-D2's era check split in two: each replicate scored alone, then the verdict from the p-values.

``run_era_check`` was one call over every replicate's features. The real-archive driver
(``scripts/study1_era_check.py``) scores each replicate as its own task and composes the verdict
afterwards, so the check was split on 2026-12-06 into :func:`epoch_replicate_p` and
:func:`era_check_verdict`, with ``run_era_check`` their composition. Oracles:

- **the composition:** ``run_era_check`` on a set of replicates and ``era_check_verdict`` on the
  p-values ``epoch_replicate_p`` gives each, one at a time and in a shuffled order, are the same
  result, field for field. Test A runs for real (its production feature entry), at a small B with a
  reason;
- **NumPy's own spawn:** a replicate's seed is the ``r``-th child that ``SeedSequence.spawn`` gives
  the epoch's sequence, so it does not depend on how many replicates the epoch has;
- **the pins the driver relies on**, each against the constant it must equal.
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
from gcpsig.paths.signature import HEADLINE_DEPTH
from gcpsig.supervised.phase3.run import HEADLINE_T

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


class TestTheAudit:
    def test_shares_by_hand(self) -> None:
        shares = ec.pool_era_shares([0, 1], [[0, 0, 1, 0], [1, 0]])
        assert shares == (0.75, 0.5)

    def test_ragged_lengths_are_refused(self) -> None:
        with pytest.raises(ValueError):
            ec.pool_era_shares([0, 1], [[0]])
