"""Tests for the §7.6 / §7.8-C2 follow-up measurement's construction and reading rule.

- **Plan pins** are change-detectors (``docs/testing_instructions.md`` §5). Their oracle is what the
  registry and the amendments name, typed here: the conditional cells of amendment 2026-10-01
  (second entry), the seven push-like cells of its third entry, the sixteen cells of 1009207[]
  (``docs/phase6_diagnostics.md`` 2026-09-19), the geometry of amendment 2026-11-30 (third entry).
- **Draws** are checked against what each generator is defined to inject, read back from the trial
  sums (a window's mean z), not against the code that drew them.
- **Test A** is checked against the reference permutation test on the φ-scaled features
  (:func:`gcpsig.mmd.permutation.permutation_test`), which the fast level path is defined to
  reproduce permutation by permutation.
- **The period rule's Test B** is checked against production's own §7.6 input,
  :func:`gcpsig.supervised.phase3.period.period_locus_result`.
- **The reading rule** is checked on planted records against counts typed by hand, at every
  boundary its definitions name, and the interval against the figure the registry records.
"""

from __future__ import annotations

import hashlib
from typing import Any

import numpy as np
import pytest
from scipy.stats import binom

from gcpsig.config import RNG_SEED
from gcpsig.controls.runners import lag_structure_verification as lag
from gcpsig.controls.runners import level_locus_followup as f
from gcpsig.controls.runners import level_locus_persistence_verification as persistence
from gcpsig.controls.runners import level_locus_verification as directional
from gcpsig.controls.runners.event_set_calibration import scale_levels
from gcpsig.mmd.permutation import permutation_test
from gcpsig.mmd.statistic import linear_mmd_squared
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.supervised.lag_structure import classify_lag_structure
from gcpsig.supervised.level_locus import classify_level_locus
from gcpsig.supervised.phase3.period import PeriodBlocks, period_locus_result
from gcpsig.supervised.test_b import run_test_b_on_features

#: The seven push-like cells: the FLAT cells of 1009207[] (phase6_diagnostics 2026-09-19's table).
SEVEN = (
    "mixed_push_netvar_matched",
    "push_netvar_matched",
    "push_0.1",
    "coherence_rho_w_plus_mixed_push_equal",
    "coherence_rho_w_plus_mixed_push_double",
    "coherence_rho_w_plus_mixed_push_half",
    "mixed_push_rho_star_equivalent",
)
#: The sixteen cells of 1009207[], in its run order.
SIXTEEN = (
    *SEVEN,
    "temporal_ar_0.02",
    "coherence_5rho_w_factor_ar_0.2",
    "coherence_rho_w_factor_ar_0.2",
    "coherence_rho_star",
    "coherence_rho_w",
    "coherence_5rho_w",
    "variance_inflation_1.03",
    "coherence_rho_w_factor_ar_0.5",
    "coherence_rho_w_factor_ar_0.9",
)


def _z(sums: Any) -> Any:
    """A trial sum's z: (X − 100) / √50, the binomial(200, ½) standardisation."""
    return (np.asarray(sums, dtype=np.float64) - 100.0) / np.sqrt(50.0)


def _interval(k: int, n: int) -> tuple[float, float]:
    interval = f.clopper_pearson(k, n)
    assert interval is not None
    return interval


# ------------------------------------------------------------------------------ plan pins


class TestThePlan:
    def test_the_cells_are_the_ones_the_registry_names(self) -> None:
        plan = f.measurement_plan()
        central = [c for c in plan if c.arm == "central"]
        period = [c for c in plan if c.arm == "period"]
        assert plan == (*central, *period)
        assert [c.label for c in period] == list(SIXTEEN)
        assert all(c.measurements == ("period_lag_reading",) for c in period)
        assert {c.label for c in central} == {*SEVEN, "coherence_rho_star", f.RANDOM_SIGN_LABEL}
        tagged = {
            m: {c.label for c in central if m in c.measurements}
            for m in ("conditional_specificity", "removed_population", "random_sign_push")
        }
        assert tagged == {
            "conditional_specificity": {"coherence_rho_star", "mixed_push_rho_star_equivalent"},
            "removed_population": set(SEVEN),
            "random_sign_push": {f.RANDOM_SIGN_LABEL},
        }

    def test_the_conditional_cells_sit_at_rho_star_and_its_matched_push(self) -> None:
        """§7.6: "generator (ii) at ρ* = 4.11×10⁻⁴"; the matched δ is the 2026-09-17 measurement."""
        coherence = lag.source_cell(f.lag_cell("coherence_rho_star"))
        push = lag.source_cell(f.lag_cell("mixed_push_rho_star_equivalent"))
        assert (coherence.generator, coherence.rho) == ("coherence", 4.11e-4)
        assert (push.generator, push.delta) == ("mixed_push", 0.012750415324899803)

    def test_the_geometry_is_the_production_one(self) -> None:
        """§6.8.7's M = 467, the main-set windows Test A reads (the owner's decision of 2026-12-08,
        item 20 (a); 465 from amendment 2026-11-30, third entry), ten baselines an event; N = 30,
        900 s."""
        assert (f.N_EVENT, f.N_BASELINE, f.N_EGGS, f.T_SECONDS) == (467, 4_670, 30, 900)
        assert (f.N_SIM, f.B_SHARES) == (200, 100)
        assert f.TEST_A_C_GRID == (0.25, 0.5, 1.0, 1.5, 2.0, 3.0)
        assert (f.HEADLINE_TEST_A_C, f.ALPHA, f.CENTRAL_CARRYING_ALPHA) == (0.5, 0.05, 0.025)

    def test_a_stale_label_is_refused(self) -> None:
        with pytest.raises(KeyError):
            f.lag_cell("push_0.7")


class TestTheTaskTable:
    def test_every_task_is_one_cell_s_replicate_once(self) -> None:
        """25 cells of 200: 5,000 tasks, the central cells' first."""
        assert f.n_tasks() == 5_000
        seen = set()
        for k in range(5_000):
            cell, replicate = f.task_of(k)
            assert f.task_index(cell.key, replicate) == k
            seen.add((cell.key, replicate))
        assert len(seen) == 5_000
        assert f.task_of(1_799)[0].arm == "central" and f.task_of(1_800)[0].arm == "period"
        assert f.task_of(1_800) == (f.Cell("period", SIXTEEN[0], ("period_lag_reading",)), 0)
        assert f.task_of(4_999)[0].label == SIXTEEN[-1] and f.task_of(4_999)[1] == 199

    @pytest.mark.parametrize("task", [-1, 5_000, True, 1.0])
    def test_a_task_off_the_table_is_refused(self, task: Any) -> None:
        with pytest.raises(ValueError):
            f.task_of(task)

    @pytest.mark.parametrize(
        ("key", "replicate"), [("central:push_0.7", 0), ("period:push_0.1", 200)]
    )
    def test_an_index_off_the_table_is_refused(self, key: str, replicate: int) -> None:
        with pytest.raises(ValueError):
            f.task_index(key, replicate)


class TestSeeds:
    def test_a_root_is_the_seed_the_arm_the_label_s_blake2b_word_and_the_index(self) -> None:
        """Oracle: the words written out with hashlib here."""
        word = int.from_bytes(hashlib.blake2b(b"push_0.1", digest_size=4).digest(), "big")
        for cell, code in (
            (f.Cell("central", "push_0.1", ()), 1),
            (f.Cell("period", "push_0.1", ()), 2),
        ):
            assert f.replicate_seed_sequence(cell, 7).entropy == [2026120501, code, word, 7]

    def test_the_seed_is_no_other_run_s(self) -> None:
        assert f.SEED == 2026120501
        assert f.SEED not in {RNG_SEED, directional.SEED, persistence.SEED, lag.SEED}

    def test_the_same_label_draws_differently_in_each_arm(self) -> None:
        a = f.replicate_seed_sequence(f.Cell("central", "push_0.1", ()), 0)
        b = f.replicate_seed_sequence(f.Cell("period", "push_0.1", ()), 0)
        assert a.generate_state(4).tolist() != b.generate_state(4).tolist()


# ------------------------------------------------------------------------------ draws


class TestTheRandomSignPush:
    def test_each_window_moves_by_its_own_coin(self) -> None:
        """At δ = 1 SD a window's mean z is ±1 to within 0.006 SE: it reads its sign back."""
        sums, signs = f.random_sign_push_trial_sums(
            delta=1.0, n_windows=40, seed_seq=np.random.SeedSequence(11)
        )
        means = _z(sums).mean(axis=(0, 2))
        assert np.array_equal(np.sign(means).astype(np.int8), signs)
        assert np.all(np.abs(np.abs(means) - 1.0) < 0.05)
        assert 0 < int((signs > 0).sum()) < 40

    def test_the_signs_are_fair_coins_not_a_balanced_split(self) -> None:
        """A balanced split of 20 always raises 10. Over 100 seeds the count of rising windows has
        the binomial(20, ½) law's spread: it takes many values, and its mean is 10 to within
        5 SE (SE = √(20/4)/√100 ≈ 0.224)."""
        ups = []
        for s in range(100):
            _sums, signs = f.random_sign_push_trial_sums(
                delta=0.0, n_windows=20, seed_seq=np.random.SeedSequence(s)
            )
            ups.append(int((signs > 0).sum()))
        assert len(set(ups)) > 5
        assert abs(np.mean(ups) - 10.0) < 5 * 0.224

    def test_a_set_with_every_window_one_way_is_drawn(self) -> None:
        seeds = [np.random.SeedSequence(s) for s in range(20)]
        one = [f.random_sign_push_trial_sums(delta=0.5, n_windows=1, seed_seq=s) for s in seeds]
        assert {int(signs[0]) for _sums, signs in one} == {1, -1}
        for sums, signs in one:
            assert np.sign(_z(sums).mean()) == signs[0]

    def test_the_central_cell_pushes_by_the_netvar_matched_size(self) -> None:
        """δ = √(Z₀/√(T/2))/√N with Z₀ = 0.334, N = 30, T = 900: 0.0229 SD (§6.8.7's anchor)."""
        delta = float(np.sqrt(0.334 / np.sqrt(450.0)) / np.sqrt(30.0))
        assert delta == pytest.approx(0.022909, abs=1e-6)
        cell = f.Cell("central", f.RANDOM_SIGN_LABEL, ("random_sign_push",))
        seq = np.random.SeedSequence(5)
        drawn, n_up = f.central_event_trial_sums(cell, n_windows=6, seed_seq=seq)
        expected, signs = f.random_sign_push_trial_sums(
            delta=delta, n_windows=6, seed_seq=np.random.SeedSequence(5)
        )
        assert np.array_equal(drawn, expected) and n_up == int((signs > 0).sum())

    def test_a_lag_cell_is_its_source_plan_s_draw(self) -> None:
        cell = f.Cell("central", "push_0.1", ("removed_population",))
        drawn, n_up = f.central_event_trial_sums(
            cell, n_windows=3, seed_seq=np.random.SeedSequence(2)
        )
        source = lag.event_trial_sums(
            f.lag_cell("push_0.1"), n_windows=3, seed_seq=np.random.SeedSequence(2)
        )
        assert np.array_equal(drawn, source) and n_up is None


class TestThePeriodDraws:
    @pytest.mark.parametrize(
        "label", ["mixed_push_netvar_matched", "coherence_rho_w_plus_mixed_push_equal"]
    )
    def test_a_sign_mixed_cell_splits_its_events_half_up_in_order(self, label: str) -> None:
        """The central cell raises its first ⌊n/2⌋ windows and lowers the rest; per event here."""
        source = lag.source_cell(f.lag_cell(label))
        assert f.period_signs(source, 5) == [1, 1, -1, -1, -1]

    def test_a_signless_cell_raises_every_event(self) -> None:
        source = lag.source_cell(f.lag_cell("coherence_rho_w"))
        assert f.period_signs(source, 5) == [1] * 5

    @pytest.mark.parametrize("sign", [1, -1])
    @pytest.mark.parametrize(
        "label", ["mixed_push_netvar_matched", "coherence_rho_w_plus_mixed_push_double"]
    )
    def test_every_tile_of_an_event_carries_its_sign(self, label: str, sign: int) -> None:
        """Over 200 tiles (5.4 M seconds × eggs, SE 4.3e-4), the mean z is sign·δ to 5 SE."""
        delta = lag.source_cell(f.lag_cell(label)).delta
        sums = f.period_event_trial_sums(
            label, n_tiles=200, sign=sign, seed_seq=np.random.SeedSequence(3)
        )
        assert sums.shape == (900, 200, 30)
        assert abs(_z(sums).mean() - sign * delta) < 5 * 4.3e-4

    def test_the_blend_s_raised_tiles_are_the_persistence_plan_s_raised_windows(self) -> None:
        """Oracle: the source plan's own construction, whose first half of windows rises."""
        label = "coherence_rho_w_plus_mixed_push_equal"
        source = lag.source_cell(f.lag_cell(label))
        assert isinstance(source, persistence.Cell)
        theirs = persistence.event_trial_sums(
            source, n_windows=6, seed_seq=np.random.SeedSequence(9)
        )
        ours = f.period_event_trial_sums(
            label, n_tiles=3, sign=1, seed_seq=np.random.SeedSequence(9)
        )
        assert np.array_equal(ours, theirs[:, :3, :])

    def test_the_blend_s_sign_enters_as_the_shift_alone(self) -> None:
        """Oracle: the blend's definition, X = 100 + √50·z + sign·δ√50 on generator (ii)'s draw,
        so at one seed a raised and a lowered event differ by exactly 2δ√50 in every trial sum.
        (The push has no such identity: at one seed its two signs are mirror binomial draws, so it
        is checked on each sign's mean above.)"""
        label = "coherence_rho_w_plus_mixed_push_equal"
        delta = lag.source_cell(f.lag_cell(label)).delta
        up = f.period_event_trial_sums(label, n_tiles=2, sign=1, seed_seq=np.random.SeedSequence(5))
        down = f.period_event_trial_sums(
            label, n_tiles=2, sign=-1, seed_seq=np.random.SeedSequence(5)
        )
        gap = up.astype(np.float64) - down.astype(np.float64)
        np.testing.assert_allclose(gap, 2 * delta * np.sqrt(50.0), atol=1e-4)

    @pytest.mark.parametrize(
        "label", ["temporal_ar_0.02", "coherence_rho_w_factor_ar_0.2", "push_0.1"]
    )
    def test_a_signless_cell_is_its_source_plan_s_draw(self, label: str) -> None:
        ours = f.period_event_trial_sums(
            label, n_tiles=2, sign=1, seed_seq=np.random.SeedSequence(4)
        )
        theirs = lag.event_trial_sums(
            f.lag_cell(label), n_windows=2, seed_seq=np.random.SeedSequence(4)
        )
        assert np.array_equal(ours, theirs)

    # A signed cell at sign 0 reaches the first guard alone; an unsigned one is refused by the
    # second whatever the first does (mutant F26).
    @pytest.mark.parametrize(
        ("label", "sign"),
        [("coherence_rho_w", -1), ("mixed_push_netvar_matched", 0), ("push_0.1", 0)],
    )
    def test_a_sign_the_cell_cannot_take_is_refused(self, label: str, sign: int) -> None:
        with pytest.raises(ValueError):
            f.period_event_trial_sums(
                label, n_tiles=1, sign=sign, seed_seq=np.random.SeedSequence(0)
            )

    @pytest.mark.parametrize("tiles", [[], [2, 0]])
    def test_a_calendar_with_an_empty_event_is_refused(self, tiles: list[int]) -> None:
        with pytest.raises(ValueError):
            f.period_block_sums("push_0.1", tiles, np.random.SeedSequence(0))


class TestThePeriodTestB:
    @pytest.fixture(scope="class")
    def blocks(self) -> Any:
        return f.period_block_sums("push_0.1", [2, 1, 3, 1, 2], np.random.SeedSequence(21))

    def test_each_block_holds_its_event_s_tiles_and_five_shadows(self, blocks: Any) -> None:
        assert blocks.n_tiles.tolist() == [2, 1, 3, 1, 2]
        assert blocks.sums.shape == (5, 6, 1_364)

    def test_the_event_schedules_carry_the_push_and_the_shadows_do_not(self, blocks: Any) -> None:
        """Row 0 of a block is its event. Oracle: a 0.1-SD push moves the network z by 0.1·√30
        ≈ 0.55 a second, so every event schedule's level-1 feature lies farther from the shadows'
        mean than any shadow's does (a shadow's sub-path mean moves by about √3/√300 ≈ 0.1)."""
        level1 = blocks.schedule_means()[:, :, :4]
        centre = level1[:, 1:, :].mean(axis=(0, 1))
        distance = np.linalg.norm(level1 - centre, axis=2)
        assert distance[:, 0].min() > distance[:, 1:].max()

    def test_it_reads_what_period_locus_result_reads(self, blocks: Any) -> None:
        """Oracle: production's §7.6 input for the period rule, on the same sums."""
        n = blocks.n_tiles.shape[0]
        period = PeriodBlocks(
            event_ids=tuple(range(n)),
            weeks=tuple((1, 2, 3, 4, 5) for _ in range(n)),
            tile_starts=tuple(() for _ in range(n)),
            kept=tuple(np.ones(int(t), dtype=np.bool_) for t in blocks.n_tiles),
            sums=blocks,
        )
        ref = period_locus_result(
            period,
            c_phi=0.5,
            n_permutations=f.B_SHARES,
            tau=SUBPATH_TAU_HEADLINE,
            exploratory_reason=f.EXPLORATORY_REASON,
        )
        ours = f.period_test_b(blocks, seed=7)
        assert f.reading_fields(ours) == f.reading_fields(ref)
        assert (ours.n_event_paths, ours.n_baseline_paths) == (5, 25)
        assert np.array_equal(ours.lag_excess_covariance, ref.lag_excess_covariance)

    def test_the_period_record_names_its_rows_and_tiles(self) -> None:
        cell = f.Cell("period", "push_0.1", ("period_lag_reading",))
        record = f.measure_period(cell, 0, [1, 2])
        assert (record["n_event"], record["n_baseline"], record["n_tiles"]) == (2, 10, 3)
        assert set(record) == f.PERIOD_KEYS and f.record_failures(record, cell, 0) == []
        assert record == f.measure_period(cell, 0, [1, 2])

    def test_a_central_cell_is_refused_by_the_period_arm(self) -> None:
        """On tiles the period arm reads (two events, as the record test above), so the refusal is
        the arm's own guard: one event is refused by Test B whatever the cell (mutant F25)."""
        with pytest.raises(ValueError):
            f.measure_period(f.Cell("central", "push_0.1", ()), 0, [1, 2])


# ------------------------------------------------------------------------------ the central arm


def _drawn(label: str, replicate: int) -> tuple[f.Cell, dict[str, Any], Any, Any, int]:
    """A small central replicate's record, its features redrawn from its own seed tree, and the
    seed of its fourth child (Test A's)."""
    cell = f.Cell("central", label, ("conditional_specificity",))
    record = f.measure_central(cell, replicate, n_event=8, n_baseline=12)
    seq = f.replicate_seed_sequence(cell, replicate)
    event_seq, baseline_seq, _test = seq.spawn(3)
    (level_seq,) = seq.spawn(1)
    sums, _ = f.central_event_trial_sums(cell, n_windows=8, seed_seq=event_seq)
    ev = directional.window_features(sums)
    bl = directional.window_features(
        directional.baseline_trial_sums(n_windows=12, seed_seq=baseline_seq)
    )
    return cell, record, ev, bl, int(level_seq.generate_state(1, dtype=np.uint32)[0])


class TestTheCentralReplicate:
    @pytest.fixture(scope="class")
    def drawn(self) -> tuple[f.Cell, dict[str, Any], Any, Any, int]:
        """A push strong enough that §7.6 reads it directional at 8 events."""
        return _drawn("push_0.1", 3)

    @pytest.fixture(scope="class")
    def near_null(self) -> tuple[f.Cell, dict[str, Any], Any, Any, int]:
        """ρ* at 8 events: Test A's p is interior, so a wrong seed or c would move it."""
        return _drawn("coherence_rho_star", 3)

    def test_test_a_is_the_reference_permutation_test_at_every_c(self, near_null: Any) -> None:
        """Oracle: the reference permutation test, linear MMD², on features φ-scaled at c, at the
        replicate's fourth child seed, B = 10,000. A draw that reproduces the observed partition
        ties the observed statistic up to summation order, so the two may differ by those ties'
        count (``test_event_set_calibration``'s tolerance); with none they must agree exactly.
        The fixture is not saturated: its p is off the floor 1/10,001 and differs across c."""
        _cell, record, ev, bl, seed = near_null
        assert min(record["test_a_p"]) > 10 / 10_001 and len(set(record["test_a_p"])) > 1
        for i, c in enumerate(f.TEST_A_C_GRID):
            ref = permutation_test(
                scale_levels(ev, c, d=4, depth=5),
                scale_levels(bl, c, d=4, depth=5),
                linear_mmd_squared,
                10_000,
                seed=seed,
            )
            near = np.abs(ref.permutation_distribution - ref.observed)
            ties = int(np.sum(near <= 1e-9 * max(abs(ref.observed), 1e-300)))
            assert abs(record["test_a_p"][i] - ref.p_value) <= ties / 10_001 + 1e-15, c

    def test_the_record_reads_the_adopted_rules_on_its_own_test_b(self, drawn: Any) -> None:
        cell, record, ev, bl, _seed = drawn
        res = run_test_b_on_features(
            ev,
            bl,
            depth=5,
            T_seconds=900,
            c_phi=0.5,
            B=100,
            exploratory_reason="the oracle's",
            tau=3,
        )
        assert record["locus"] == classify_level_locus(res).value == "directional"
        assert record["reading"] == classify_lag_structure(res).value
        assert record["level_share"] == [res.level_share[n] for n in range(1, 6)]
        assert record["persistence_share"] == res.persistence_share
        assert f.record_failures(record, cell, 3) == []

    def test_a_record_is_its_seed_s_alone(self, drawn: Any) -> None:
        cell, record, *_ = drawn
        assert record == f.measure_central(cell, 3, n_event=8, n_baseline=12)
        assert record != f.measure_central(cell, 4, n_event=8, n_baseline=12)
        assert record["n_up"] is None

    def test_the_random_sign_record_counts_its_rising_windows(self) -> None:
        cell = f.Cell("central", f.RANDOM_SIGN_LABEL, ("random_sign_push",))
        record = f.measure_central(cell, 0, n_event=8, n_baseline=12)
        event_seq = f.replicate_seed_sequence(cell, 0).spawn(3)[0]
        _sums, signs = f.random_sign_push_trial_sums(
            delta=directional.delta_netvar_matched(), n_windows=8, seed_seq=event_seq
        )
        assert record["n_up"] == int((signs > 0).sum())

    def test_a_period_cell_is_refused_by_the_central_arm(self) -> None:
        with pytest.raises(ValueError):
            f.measure_central(f.Cell("period", "push_0.1", ()), 0, n_event=8, n_baseline=12)


# ------------------------------------------------------------------------------ the reading rule


def _record(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "total": 1.0,
        "locus": "neither",
        "reading": "unresolved",
        "retired_region": "neither",
        "level_share_region": False,
        "persistence_share": 0.1,
        "test_a_p": [0.5] * 6,
    }
    return {**base, **over}


class TestRemovedByTheConjunct:
    """Amendment 2026-10-01 (third entry), C1: the 2026-08-24 region ∧ persistence share ≥ 0.5."""

    @pytest.mark.parametrize(
        ("region", "share", "removed"),
        [
            ("correlation", 0.5, True),
            ("correlation", 0.5 - 2**-20, False),
            ("correlation", 1.0, True),
            ("neither", 0.9, False),
            ("directional", 0.9, False),
        ],
    )
    def test_the_truth_table(self, region: str, share: float, removed: bool) -> None:
        record = _record(retired_region=region, persistence_share=share)
        assert f.removed_by_the_conjunct(record) is removed

    def test_the_frozen_region_decides_not_the_live_predicate(self) -> None:
        record = _record(
            retired_region="correlation", level_share_region=False, persistence_share=0.6
        )
        assert f.removed_by_the_conjunct(record) is True

    def test_the_population_counts_the_reading_among_the_removed(self) -> None:
        records = [
            _record(retired_region="correlation", persistence_share=0.7, reading="decaying"),
            _record(retired_region="correlation", persistence_share=0.7, reading="flat",
                    level_share_region=True),
            _record(retired_region="neither", persistence_share=0.7, reading="decaying"),
            _record(retired_region="correlation", persistence_share=0.2, reading="decaying",
                    level_share_region=True),
        ]  # fmt: skip
        got = f.removed_population(records)
        assert got["n_removed"] == 2 and got["n_persistent"] == 3
        assert got["reading_when_removed"] == {"flat": 1, "decaying": 1, "unresolved": 0}
        assert got["region_predicates_disagree"] == 1


class TestConditionalRates:
    def test_a_rejection_is_p_strictly_below_alpha(self) -> None:
        """§6.1: reject at p < α. p = α exactly does not; the next float below does."""
        at, below = [0.5] * 6, [0.5] * 6
        at[1], below[1] = 0.05, np.nextafter(0.05, 0.0)
        records = [
            _record(locus="directional", test_a_p=at),
            _record(locus="directional", test_a_p=below),
        ]
        head = f.conditional_rates(records)["headline"]
        assert (head["c"], head["alpha"], head["k"], head["n"]) == (0.5, 0.05, 1, 1)

    def test_each_c_reads_its_own_p(self) -> None:
        """A record rejecting at c = 3 only counts at c = 3 only."""
        p = [0.5] * 6
        p[5] = 0.001
        rates = f.conditional_rates([_record(locus="directional", test_a_p=p)])
        counts = {(e["c"], e["alpha"]): e["n"] for e in rates["by_c"]}
        assert counts == {(c, a): int(c == 3.0) for c in f.TEST_A_C_GRID for a in (0.05, 0.025)}

    def test_the_carrying_alpha_reads_half(self) -> None:
        p = [0.03] * 6
        rates = f.conditional_rates([_record(locus="directional", test_a_p=p)])
        by = {(e["c"], e["alpha"]): (e["k"], e["n"]) for e in rates["by_c"]}
        assert by[(0.5, 0.05)] == (1, 1) and by[(0.5, 0.025)] == (0, 0)

    def test_the_unconditional_rate_reads_the_live_replicates(self) -> None:
        records = [
            _record(locus="directional"),
            _record(locus="neither"),
            _record(locus="neither", total=0.0),
            _record(locus="neither", total=-1.0),
        ]
        rates = f.conditional_rates(records)
        assert (rates["n"], rates["n_live"]) == (4, 2)
        assert (rates["directional_live"]["k"], rates["directional_live"]["n"]) == (1, 2)


class TestClopperPearson:
    def test_the_registry_s_four_of_198(self) -> None:
        """The registry: "4 of 198 live replicates (2.0%; 95% Clopper-Pearson 0.55-5.1%)"."""
        low, high = _interval(4, 198)
        assert round(100 * low, 2) == 0.55 and round(100 * high, 1) == 5.1

    @pytest.mark.parametrize(("k", "n"), [(1, 10), (4, 198), (17, 40)])
    def test_each_bound_solves_its_tail_equation(self, k: int, n: int) -> None:
        """Clopper & Pearson (1934): P(X ≥ k | L) = 0.025 and P(X ≤ k | U) = 0.025."""
        low, high = _interval(k, n)
        assert binom.sf(k - 1, n, low) == pytest.approx(0.025, abs=1e-9)
        assert binom.cdf(k, n, high) == pytest.approx(0.025, abs=1e-9)

    def test_the_ends(self) -> None:
        assert _interval(0, 10)[0] == 0.0 and _interval(10, 10)[1] == 1.0
        assert f.clopper_pearson(0, 0) is None
        with pytest.raises(ValueError):
            f.clopper_pearson(3, 2)


class TestTheRecordAudit:
    @pytest.fixture(scope="class")
    def good(self) -> tuple[f.Cell, dict[str, Any]]:
        cell = f.Cell("central", "push_0.1", ("removed_population",))
        return cell, f.measure_central(cell, 1, n_event=8, n_baseline=12)

    def test_the_record_drawn_passes(self, good: Any) -> None:
        cell, record = good
        assert f.record_failures(record, cell, 1) == []

    @pytest.mark.parametrize(
        "corrupt",
        [
            {"entropy": [2026120501, 2, 0, 1]},
            {"cell": "push_0.3"},
            {"replicate": 2},
            {"reading": "level"},
            {"locus": "flat"},
            {"retired_region": "correlated"},
            {"test_a_p": [0.5] * 5},
            {"test_a_p": [0.5] * 5 + [0.0]},
            {"test_a_p": [0.5] * 5 + [1]},
        ],
    )
    def test_each_corruption_is_found(self, good: Any, corrupt: dict[str, Any]) -> None:
        cell, record = good
        assert f.record_failures({**record, **corrupt}, cell, 1) != []

    def test_a_record_of_the_other_arm_is_found_by_its_keys(self, good: Any) -> None:
        cell, record = good
        assert f.record_failures(record, f.Cell("period", cell.label, ()), 1) != []
