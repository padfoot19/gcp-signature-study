"""Verification of the rebuilt §7.6 directional rule — pre-committed 2026-09-17, before any replicate.

What is being verified
----------------------
``docs/preregistration_design_notes.md`` 2026-09-17 proposes replacing §7.6's directional cut
(level-5 share ≥ 0.45 ∧ level-2 share ≤ 0.10) with ``odd_share ≥ 0.5`` — a majority of the
detected difference breaks the sign symmetry of the network path — implemented in
:mod:`gcpsig.supervised.level_locus`. The threshold is fixed by that argument, not by this
run. This run **checks** it, on the rule as implemented, through the real Test-B entry point,
at the production geometry, and records what the retired rule would have produced on the same
replicates. It adopts nothing: adoption is a separate, dated amendment written after the
verdict, and only if the verdict passes.

Everything below — the cells, their sizes, the replicate count, the seed and the pass criteria
— is fixed in this commit, before the first replicate runs.

*Status.* That is true of the pinned run (``5c82b21``, Atlas array 1008732[]; its job refused any
other ``src/``). The module has since moved under it: each record's ``locus`` reads the adopted
rule, whose correlation label also needs the persistence conjunct and which refuses τ_s ≠ 3. Since
amendment 2026-10-01 (fourth entry) the adopted tie-break reads the 2026-08-24 level-share region,
as criterion 3 does, so the adopted rule's directional reads are exactly this plan's; until then a
persistent profile the conjunct removed could read directional where this plan read neither
(review, chunk 5, invariants I2). No criterion reads the correlation label: criteria 1 and 2 count
directional reads, criterion 3 the two region fields, criterion 4 the total. So a re-run at HEAD at
this plan's geometry reproduces this plan's verdict; only the reported ``locus`` correlation and
neither columns can change (1 record in 28 at 8 v 12 windows). This said such a re-run "would still
not measure this plan, since its correlation label differs" (review, chunk 5, linear L2; claims C5
before it).

*The event count* (the owner's decision of 2026-12-03). This plan ran at 450 event and 4,500
baseline windows, the calibration's nominal M then. §6.8.7's M is 465 since amendment 2026-11-30
(third entry), and §10's directional cells re-run "at the verification's construction" at lock-in
(:mod:`gcpsig.controls.runners.directional_cells_trigger`), read at §9 beside the 465 curve. The
owner chose to move that run to 465: ``N_EVENT`` and ``N_BASELINE`` are now read from
``event_set_calibration`` (``DEFAULT_M_EVENTS``, and ten baselines an event), here and in the
persistence and lag verifications. ``DEFAULT_M_EVENTS`` is 467, the main set Test A reads, since
the owner's decision of 2026-12-08 (item 20 (a)), so a re-run at HEAD draws at 467 / 4,670. The
recorded run stays as recorded, at 450 / 4,500 at its own commit; a re-run at HEAD is a new run of
this plan, not this plan's record.

The cells
---------
*Directional* — a consistent network mean shift, generator (i), from GCP scale to the retired
rule's own calibration points:

- ``push_mean_z_matched`` (δ = 0.00203σ per egg: a 900-s window's mean z equals Z₀ = 0.334)
  — **reported, not gated**: the weakest anchor, where the whole set carries ≈ 5× the expected
  signal of the design's 80%-power point, so a sensitivity shortfall there is a power statement.
- ``push_netvar_matched`` (δ = 0.0229σ: the window's netvar Z equals Z₀ — the GCP's own
  statistic), ``push_0.1``, ``push_0.3`` (where the population odd share is lowest, 0.59),
  ``push_0.5`` and ``push_1.0`` (the retired rule's cells) — **gated for sensitivity**.

*Direction-free* — effects whose law is unchanged by negating the z-series, so the odd part of
expected MMD² is zero for identically distributed windows (the balanced mixed push below is the
exception; linear L4) — **gated for specificity**:

- ``coherence_rho_w``, ``coherence_5rho_w`` — generator (ii) at the §6.8.7 anchor and five
  times it; also **gated for non-interference** (the tie-break must not bind on them).
- ``mixed_push_netvar_matched`` — half the event windows pushed up by the netvar-matched δ,
  half down: the valence-mixed push. Its split is exactly balanced, and for a balanced set the
  unbiased estimator's odd part has expectation −‖a‖²/(n − 1), not zero (recorded median odd share
  −0.164): the cell tested the most favourable sign-mixed case. Zero holds when each event's sign
  is an independent fair coin; that case's directional rate is a reported measurement, owed from
  2026-10-01 (review, chunk 5, claims C2; amendment 2026-10-01, third entry) and measured on
  2026-12-08: directional in 0 of 200 at the netvar-matched size (amendment 2026-12-08, twentieth
  entry; ``docs/phase6_diagnostics.md`` 2026-12-08).
- ``variance_inflation_1.03`` — generator (iii), 3.65× the expected signal of coherence at ρ_w.
- ``temporal_ar_0.02`` — per-egg AR(1) with lag-1 correlation 0.02, 1.9× that signal.

*Mixtures* — coherence at 5ρ_w plus a push of 0.005σ, 0.0065σ or 0.012σ, spanning population
odd shares of 0.41, 0.54 and 0.77 in expectation, the middle one inside both regions —
**reported, not gated**: they show the tie-break and
the directional threshold acting on profiles that carry both mechanisms, which no pass
criterion can fairly score.

The pass criteria (all must hold; any failure fails the verification)
---------------------------------------------------------------------
1. **Sensitivity** — every gated directional cell reads ``DIRECTIONAL`` in at least
   :data:`SENSITIVITY_MIN_FRACTION` of its non-degenerate replicates.
2. **Specificity** — every gated direction-free cell reads ``DIRECTIONAL`` in at most
   :data:`SPECIFICITY_MAX_FRACTION` of its non-degenerate replicates.
3. **Non-interference** — in each coherence cell, the correlation and directional regions both
   hold in at most :data:`NON_INTERFERENCE_MAX_FRACTION` of non-degenerate replicates, so the
   rebuild changes the correlation branch's measured behaviour on its own calibration cells by
   at most that much.
4. **Completeness** — every gated cell has exactly :data:`N_SIM` replicates, of which at most
   :data:`DEGENERATE_MAX_FRACTION` have a non-positive total (where no share is defined).

If the verification fails, the rule is not adopted: §7.6 keeps its 2026-08-24 directional cut,
the failure is recorded, and the cut's unreachability at GCP scale is disclosed in its place.

References
----------
- ``docs/preregistration_design_notes.md`` 2026-09-17 (the proposal and the argument).
- ``docs/phase6_diagnostics.md`` 2026-09-17 (the measurements that prompted it).
- ``docs/pre_registration.md`` §7.6, §6.8 (generators), §6.8.7 (the anchors).
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Any, Final, Literal

import numpy as np
import numpy.typing as npt

from gcpsig.controls.anchor import GCP_ANCHOR_Z0, rho_window_equivalent
from gcpsig.controls.runners.event_set_calibration import (
    _N_CHANNELS,
    DEFAULT_M_EVENTS,
    DEFAULT_N_BASELINE_PER_EVENT,
    LevelPermResult,
    _c_weights,
    fast_linear_level_permutation_test,
)
from gcpsig.controls.runners.power_sweep import (
    _generate_window_trial_sums,
    _windows_from_trial_sums,
)
from gcpsig.controls.synthetic import TemporalCorrelationGenerator
from gcpsig.mmd.permutation import B_PREREG
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.paths.polynomial_feature import FEATURE_FORM_IISIGNATURE, stack_features
from gcpsig.paths.signature import _level_offsets
from gcpsig.supervised.level_locus import (
    LEVEL_LOCUS_C,
    LEVEL_LOCUS_DEPTH,
    LevelLocus,
    classify_level_locus,
    in_directional_region,
    in_level_share_region,
)
from gcpsig.supervised.test_b import level_permutation_p_values, run_test_b_on_features

#: Seed of the verification. Fixed here, before any replicate.
SEED: Final[int] = 2026091703
#: Production geometry (§6.8.7 event-set calibration): era-typical roster, headline window.
N_EGGS: Final[int] = 30
T_SECONDS: Final[int] = 900
#: The calibration's M and its baselines, read from it (the owner's decision of 2026-12-03): 467 and
#: 4,670 since the owner's decision of 2026-12-08 (item 20 (a)), 465 and 4,650 from amendment
#: 2026-11-30 (third entry). The recorded run drew 450 and 4,500 (``5c82b21``).
N_EVENT: Final[int] = DEFAULT_M_EVENTS
N_BASELINE: Final[int] = DEFAULT_M_EVENTS * DEFAULT_N_BASELINE_PER_EVENT
#: Replicates per cell — the §7.6 re-measurement scale (2026-08-25, 2026-08-26).
N_SIM: Final[int] = 200
#: Test-B permutations. Shares and the odd share are computed from the observed statistic
#: only, so B moves none of the quantities read here; it is kept at the harness's value.
B_SHARES: Final[int] = 100
EXPLORATORY_REASON: Final[str] = (
    "§7.6 rule verification: level shares and the odd share are read from the observed "
    "statistic only, which no permutation draw enters"
)

SENSITIVITY_MIN_FRACTION: Final[float] = 0.95
SPECIFICITY_MAX_FRACTION: Final[float] = 0.01
NON_INTERFERENCE_MAX_FRACTION: Final[float] = 0.01
DEGENERATE_MAX_FRACTION: Final[float] = 0.10


class Role(str, Enum):
    """What a cell's injection is, relative to the rule."""

    DIRECTIONAL = "directional"
    DIRECTION_FREE = "direction_free"
    MIXTURE = "mixture"


Generator = Literal[
    "push", "mixed_push", "coherence", "variance_inflation", "temporal_ar", "coherence_plus_push"
]


@dataclass(frozen=True)
class Cell:
    """One injection of the verification plan."""

    label: str
    role: Role
    gated: bool
    generator: Generator
    #: Per-egg mean shift, σ units of the trial sum.
    delta: float = 0.0
    #: Contemporaneous inter-egg correlation (generator (ii)).
    rho: float = 0.0
    #: Per-egg variance scale (generator (iii)).
    scale: float = 1.0
    #: Per-egg lag-1 autocorrelation.
    phi: float = 0.0
    #: Whether criterion 3 (non-interference) is read on this cell.
    non_interference: bool = False


def delta_mean_z_matched() -> float:
    """Per-egg shift whose 900-s window mean z equals Z₀: ``√N·δ·√T = Z₀``."""
    return float(GCP_ANCHOR_Z0 / (np.sqrt(N_EGGS) * np.sqrt(T_SECONDS)))


def delta_netvar_matched() -> float:
    """Per-egg shift whose 900-s window netvar Z equals Z₀.

    Netvar, the GCP's per-event statistic, is ``Σ_t (Z_net² − 1)/√(2T)``; a network drift ``m``
    adds ``m²`` per second, so ``m²·√(T/2) = Z₀`` — the relation ρ_w solves with ``(N−1)ρ`` for
    ``m²`` (§6.8.7).
    """
    return float(np.sqrt(GCP_ANCHOR_Z0 / np.sqrt(T_SECONDS / 2)) / np.sqrt(N_EGGS))


def verification_plan() -> tuple[Cell, ...]:
    """Return the pre-committed cells, in run order."""
    rho_w = float(rho_window_equivalent(N_EGGS, float(T_SECONDS)))
    d_z, d_nv = delta_mean_z_matched(), delta_netvar_matched()
    directional = Role.DIRECTIONAL
    free = Role.DIRECTION_FREE
    mixture = Role.MIXTURE
    return (
        Cell("push_mean_z_matched", directional, False, "push", delta=d_z),
        Cell("push_netvar_matched", directional, True, "push", delta=d_nv),
        Cell("push_0.1", directional, True, "push", delta=0.1),
        Cell("push_0.3", directional, True, "push", delta=0.3),
        Cell("push_0.5", directional, True, "push", delta=0.5),
        Cell("push_1.0", directional, True, "push", delta=1.0),
        Cell("coherence_rho_w", free, True, "coherence", rho=rho_w, non_interference=True),
        Cell("coherence_5rho_w", free, True, "coherence", rho=5 * rho_w, non_interference=True),
        Cell("mixed_push_netvar_matched", free, True, "mixed_push", delta=d_nv),
        Cell("variance_inflation_1.03", free, True, "variance_inflation", scale=1.03),
        Cell("temporal_ar_0.02", free, True, "temporal_ar", phi=0.02),
        Cell("coherence_5rho_w_plus_push_0.005", mixture, False, "coherence_plus_push",
             rho=5 * rho_w, delta=0.005),
        Cell("coherence_5rho_w_plus_push_0.0065", mixture, False, "coherence_plus_push",
             rho=5 * rho_w, delta=0.0065),
        Cell("coherence_5rho_w_plus_push_0.012", mixture, False, "coherence_plus_push",
             rho=5 * rho_w, delta=0.012),
    )  # fmt: skip


def label_word(cell: Cell) -> int:
    """Return the 32-bit word a cell's label enters a seed as: ``blake2b`` of the label.

    Never ``hash()``, which Python salts per process (the defect that made the 2026-08-25 §7.6
    re-measurement necessary).
    """
    return int.from_bytes(hashlib.blake2b(cell.label.encode(), digest_size=4).digest(), "big")


def replicate_seed_sequence(cell: Cell, replicate: int) -> np.random.SeedSequence:
    """Return the seed of one replicate: the verification seed, the cell label, the index."""
    return np.random.SeedSequence([SEED, label_word(cell), replicate])


#: The generators :func:`trial_sums_for` draws. The persistence verification draws its cells of
#: these kinds through it too, where it had its own byte-identical copies (review, chunk 5, R2).
BASE_GENERATORS: Final[frozenset[str]] = frozenset(
    {"push", "mixed_push", "coherence", "variance_inflation", "temporal_ar"}
)


def trial_sums_for(
    generator: str,
    *,
    n_windows: int,
    seed_seq: np.random.SeedSequence,
    delta: float = 0.0,
    rho: float = 0.0,
    scale: float = 1.0,
    phi: float = 0.0,
) -> npt.NDArray[np.float32]:
    """Draw ``(T, n_windows, N)`` trial sums from one base generator at this family's geometry.

    Raises
    ------
    ValueError
        If ``generator`` is not in :data:`BASE_GENERATORS`.
    """
    shape_kwargs = {"T_seconds": T_SECONDS, "n_eggs_per_window": N_EGGS}
    if generator == "push":
        return _generate_window_trial_sums(
            injection="mean_shift",
            magnitude=delta,
            n_paths=n_windows,
            seed_seq=seed_seq,
            **shape_kwargs,
        )
    if generator == "mixed_push":
        up_seq, down_seq = seed_seq.spawn(2)
        n_up = n_windows // 2
        up = _generate_window_trial_sums(
            injection="mean_shift",
            magnitude=delta,
            n_paths=n_up,
            seed_seq=up_seq,
            **shape_kwargs,
        )
        down = _generate_window_trial_sums(
            injection="mean_shift",
            magnitude=-delta,
            n_paths=n_windows - n_up,
            seed_seq=down_seq,
            **shape_kwargs,
        )
        return np.concatenate([up, down], axis=1)
    if generator == "coherence":
        return _generate_window_trial_sums(
            injection="inter_egg_correlation",
            magnitude=rho,
            n_paths=n_windows,
            seed_seq=seed_seq,
            **shape_kwargs,
        )
    if generator == "variance_inflation":
        return _generate_window_trial_sums(
            injection="variance_inflation",
            magnitude=scale,
            n_paths=n_windows,
            seed_seq=seed_seq,
            **shape_kwargs,
        )
    if generator == "temporal_ar":
        gen = TemporalCorrelationGenerator(rho=phi)
        blocks = [
            gen.generate(T_SECONDS, N_EGGS, seed=int(s.generate_state(1, dtype=np.uint32)[0]))
            for s in seed_seq.spawn(n_windows)
        ]
        return np.stack(blocks, axis=1)
    raise ValueError(f"unknown base generator {generator!r}")


def event_trial_sums(
    cell: Cell, *, n_windows: int, seed_seq: np.random.SeedSequence
) -> npt.NDArray[np.float32]:
    """Draw ``(T, n_windows, N)`` event-window trial sums for ``cell``."""
    if cell.generator in BASE_GENERATORS:
        return trial_sums_for(
            cell.generator,
            n_windows=n_windows,
            seed_seq=seed_seq,
            delta=cell.delta,
            rho=cell.rho,
            scale=cell.scale,
            phi=cell.phi,
        )
    shape_kwargs = {"T_seconds": T_SECONDS, "n_eggs_per_window": N_EGGS}
    if cell.generator == "coherence_plus_push":
        sums = _generate_window_trial_sums(
            injection="inter_egg_correlation",
            magnitude=cell.rho,
            n_paths=n_windows,
            seed_seq=seed_seq,
            **shape_kwargs,
        )
        # Generator (ii) emits X = 100 + √50·z unclipped, so adding δ·√50 shifts every z by δ.
        return (sums + np.float32(cell.delta * np.sqrt(50.0))).astype(np.float32)
    raise ValueError(f"unknown generator {cell.generator!r}")  # pragma: no cover


def baseline_trial_sums(
    *, n_windows: int, seed_seq: np.random.SeedSequence
) -> npt.NDArray[np.float32]:
    """Draw ``(T, n_windows, N)`` Binomial(200, 0.5) null trial sums — the matched baselines."""
    return _generate_window_trial_sums(
        injection="mean_shift",
        magnitude=0.0,
        n_paths=n_windows,
        T_seconds=T_SECONDS,
        n_eggs_per_window=N_EGGS,
        seed_seq=seed_seq,
    )


def window_features(
    trial_sums: npt.NDArray[np.floating], *, feature_form: str = FEATURE_FORM_IISIGNATURE
) -> npt.NDArray[np.float64]:
    """§5.1 features, one row per ``(T, n_windows, N)`` window, through the shared bridge.

    :func:`gcpsig.controls.runners.power_sweep._windows_from_trial_sums` then
    :func:`gcpsig.paths.features.stack_window_features`, the path the primary reads. This composed
    the steps itself (z-score, network average, sub-path signature): byte-identical, but a change
    to ``Window.network_z_series`` would have left this copy, and every re-run of the three
    verifications, on the old feature with no test failing (review, chunk 5, reuse R1; chunk 3's
    R1 and chunk 4's R1 moved the other synthetic controls). Every recorded draw is unchanged.

    ``feature_form`` is routed per caller (:func:`gcpsig.paths.polynomial_feature.stack_features`;
    amendment 2026-12-10, sixth entry). The dated verifications that read this keep the default,
    iisignature, the form their measurements were made in; §10's directional-cells trigger, a
    lock-in run, passes its own (``directional_cells_trigger.DEFAULT_FEATURE_FORM``).
    """
    return stack_features(
        _windows_from_trial_sums(trial_sums),
        tau=SUBPATH_TAU_HEADLINE,
        depth=LEVEL_LOCUS_DEPTH,
        form=feature_form,
    )


#: The 2026-08-24 correlation cuts, frozen. The live ``CORRELATION_LEVEL2_MIN`` /
#: ``CORRELATION_LEVEL5_MAX`` are §9-calibrated and may be re-set at lock, and the persistence
#: verification's pre-committed base region is the 2026-08-24 one: reading the live constants
#: here would have moved its base, coverage and removed counts under a re-cut with its own suite
#: green (review, chunk 5, linear L1). ``in_level_share_region`` follows the live cuts, as the
#: adopted tie-break should.
_RETIRED_CORRELATION_LEVEL2_MIN: Final[float] = 0.25
_RETIRED_CORRELATION_LEVEL5_MAX: Final[float] = 0.15


def retired_region_2026_08_24(level_share: Mapping[int, float], total: float) -> str:
    """§7.6 as written on 2026-08-24, with its cuts frozen — what that protocol would have read."""
    if total <= 0.0:
        return "neither"
    if (
        level_share[2] >= _RETIRED_CORRELATION_LEVEL2_MIN
        and level_share[5] <= _RETIRED_CORRELATION_LEVEL5_MAX
    ):
        return "correlation"
    if level_share[5] >= 0.45 and level_share[2] <= 0.10:
        return "directional"
    return "neither"


def level_permutation(
    ev: npt.NDArray[np.float64],
    bl: npt.NDArray[np.float64],
    replicate_seq: np.random.SeedSequence,
) -> LevelPermResult:
    """Run a replicate's level permutation at B = 10,000 on its fourth child seed.

    ``replicate_seq`` is the replicate's seed after its three children (event, baseline, Test B)
    are spawned; its fourth child seeds :func:`~gcpsig.controls.runners.event_set_calibration.
    fast_linear_level_permutation_test`. One pass serves Test A at every c
    (:meth:`~gcpsig.controls.runners.event_set_calibration.LevelPermResult.p_value_at_c`) and Test
    B's per-level p-values. Split out of :func:`directional_level_test` on 2026-12-05 so the §7.6
    follow-up measurement (:mod:`gcpsig.controls.runners.level_locus_followup`) reads Test A at
    every c of the grid on the same convention; the draws are unchanged.
    """
    (fallback_seq,) = replicate_seq.spawn(1)
    return fast_linear_level_permutation_test(
        ev,
        bl,
        offsets=_level_offsets(_N_CHANNELS, LEVEL_LOCUS_DEPTH),
        B=B_PREREG,
        seed=int(fallback_seq.generate_state(1, dtype=np.uint32)[0]),
    )


def directional_level_test(
    ev: npt.NDArray[np.float64],
    bl: npt.NDArray[np.float64],
    replicate_seq: np.random.SeedSequence,
) -> tuple[npt.NDArray[np.float64], dict[str, Any]]:
    """Run a directional replicate's level permutation at B = 10,000 on its fourth child seed.

    ``replicate_seq`` is the replicate's seed after its three children (event, baseline, Test B)
    are spawned; its fourth child seeds :func:`level_permutation`. Returns the observed per-level
    MMD² at c = 0.5 (the statistic the p-values are computed on) and the three fields §10's
    fallback trigger reads: Test A's p and Test B's per-level unadjusted and standardised-maxT
    p-values (amendment 2026-11-14, third entry).
    """
    depth = LEVEL_LOCUS_DEPTH
    level = level_permutation(ev, bl, replicate_seq)
    w = _c_weights(LEVEL_LOCUS_C, depth)
    unadjusted, adjusted = level_permutation_p_values(
        level.level_observed * w, level.level_permuted * w
    )
    return level.level_observed * w, {
        "test_a_p": level.as_permutation_result(LEVEL_LOCUS_C).p_value,
        "test_b_p_unadjusted": [unadjusted[n] for n in range(1, depth + 1)],
        "test_b_p_fwer": [adjusted[n] for n in range(1, depth + 1)],
    }


def replicate_features(
    cell: Cell,
    replicate_seq: np.random.SeedSequence,
    *,
    n_event: int = N_EVENT,
    n_baseline: int = N_BASELINE,
    feature_form: str = FEATURE_FORM_IISIGNATURE,
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64], np.random.SeedSequence]:
    """Draw one replicate's event and baseline features; return them and Test B's own child seed.

    The replicate's first three children, in order: the event windows, the baselines, and Test B's
    permutation draw. ``feature_form`` is :func:`window_features`'; it moves no draw.
    """
    event_seq, baseline_seq, test_seq = replicate_seq.spawn(3)
    ev = window_features(
        event_trial_sums(cell, n_windows=n_event, seed_seq=event_seq), feature_form=feature_form
    )
    bl = window_features(
        baseline_trial_sums(n_windows=n_baseline, seed_seq=baseline_seq), feature_form=feature_form
    )
    return ev, bl, test_seq


def measure_replicate(
    cell: Cell,
    replicate: int,
    *,
    n_event: int = N_EVENT,
    n_baseline: int = N_BASELINE,
    seed_sequence: np.random.SeedSequence | None = None,
) -> dict[str, Any]:
    """Run one replicate of ``cell`` through Test B and the §7.6 rule; return its record.

    A directional cell's record also carries Test A's p and Test B's per-level unadjusted and
    standardised-maxT p-values at B = 10,000, from the fast level permutation on a fourth child
    seed, for §10's fallback trigger (:func:`gcpsig.controls.runners.test_b_fallback.read_cell_trigger`;
    amendment 2026-11-14, third entry). The fourth child leaves the first three, and so every
    other field, as they were. They equal production Test B's on the same seed up to exact ties
    (amendment 2026-09-28, correction C7), which a geometry this size does not meet.

    ``seed_sequence`` replaces the replicate's seed (:func:`replicate_seed_sequence`), so another
    run can draw this construction on its own streams; the recorded run passed none.
    """
    replicate_seq = (
        replicate_seed_sequence(cell, replicate) if seed_sequence is None else seed_sequence
    )
    ev, bl, test_seq = replicate_features(
        cell, replicate_seq, n_event=n_event, n_baseline=n_baseline
    )
    res = run_test_b_on_features(
        ev,
        bl,
        depth=LEVEL_LOCUS_DEPTH,
        T_seconds=T_SECONDS,
        c_phi=LEVEL_LOCUS_C,
        B=B_SHARES,
        seed=int(test_seq.generate_state(1, dtype=np.uint32)[0]),
        exploratory_reason=EXPLORATORY_REASON,
        # §7.6 reads only τ_s = 3 results, and the result records the τ_s it is given (K5,
        # chunk 5); the shares, odd share and persistence share do not depend on it.
        tau=SUBPATH_TAU_HEADLINE,
    )
    depth = LEVEL_LOCUS_DEPTH
    shares = res.level_share
    # The 2026-08-24 region, which the adopted tie-break reads (amendment 2026-10-01, fourth entry).
    # These were local copies of the two predicates; the values are unchanged (reuse cut, chunk 5).
    # The record key stays ``correlation_region`` because evaluate() reads it on the recorded run
    # (1008732[]); it is the level-share region, which the other two verifications record as
    # ``base_correlation_region`` / ``level_share_region`` (review, chunk 5, seams S3).
    correlation_region = in_level_share_region(res)
    directional_region = in_directional_region(res)
    record: dict[str, Any] = {
        "cell": cell.label,
        "replicate": replicate,
        "total": res.total_mmd_squared,
        "level_mmd_squared": [res.level_mmd_squared[n] for n in range(1, depth + 1)],
        "level_mmd_squared_odd": [res.level_mmd_squared_odd[n] for n in range(1, depth + 1)],
        "level_share": [shares[n] for n in range(1, depth + 1)],
        "level_share_unscaled": [res.level_share_unscaled[n] for n in range(1, depth + 1)],
        "odd_share": res.odd_share,
        "odd_share_unscaled": res.odd_share_unscaled,
        "locus": classify_level_locus(res).value,
        "retired_region": retired_region_2026_08_24(shares, res.total_mmd_squared),
        "correlation_region": correlation_region,
        "directional_region": directional_region,
    }
    if cell.role is Role.DIRECTIONAL:
        _, fallback = directional_level_test(ev, bl, replicate_seq)
        record.update(fallback)
    return record


def summarise_cell(cell: Cell, records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Summarise one cell's replicates: locus counts, retired-rule counts, odd-share quantiles."""
    live = [r for r in records if r["total"] > 0.0]
    n_live = len(live)

    def count(key: str, value: Any) -> int:
        return sum(1 for r in live if r[key] == value)

    odd = np.asarray([r["odd_share"] for r in live], dtype=np.float64)
    summary: dict[str, Any] = {
        "label": cell.label,
        "role": cell.role.value,
        "gated": cell.gated,
        "n": len(records),
        "n_degenerate": len(records) - n_live,
        "locus": {loc.value: count("locus", loc.value) for loc in LevelLocus},
        "retired_region": {k: count("retired_region", k) for k in ("correlation", "directional", "neither")},
        "both_regions": sum(1 for r in live if r["correlation_region"] and r["directional_region"]),
    }  # fmt: skip
    if n_live:
        summary["odd_share_quantiles"] = {
            q: float(np.quantile(odd, float(q))) for q in ("0", "0.01", "0.05", "0.5", "0.95", "0.99", "1")
        }  # fmt: skip
        summary["median_level_share"] = np.median(
            np.asarray([r["level_share"] for r in live]), axis=0
        ).tolist()
    return summary


@dataclass(frozen=True)
class VerificationVerdict:
    """The pre-committed verdict: ``passed`` only if no criterion failed."""

    passed: bool
    failures: tuple[str, ...]
    summaries: tuple[dict[str, Any], ...]


def evaluate(
    records_by_label: Mapping[str, Sequence[Mapping[str, Any]]],
    plan: Sequence[Cell] | None = None,
) -> VerificationVerdict:
    """Apply the four pass criteria to the replicates of every planned cell.

    Raises
    ------
    ValueError
        If the plan gates no cell: with nothing gated no criterion can fail, and an empty or
        report-only plan read PASS (review, ``controls/runners/`` chunk 5, invariants I8).
    """
    cells = verification_plan() if plan is None else tuple(plan)
    if not any(cell.gated for cell in cells):
        raise ValueError("the plan gates no cell, so it has no verdict to give")
    failures: list[str] = []
    summaries = []
    for cell in cells:
        records = records_by_label.get(cell.label, ())
        summary = summarise_cell(cell, records)
        summaries.append(summary)
        if not cell.gated:
            continue
        n, n_live = summary["n"], summary["n"] - summary["n_degenerate"]
        if n != N_SIM:
            failures.append(f"{cell.label}: completeness — {n} replicates, expected {N_SIM}")
            continue
        if summary["n_degenerate"] > DEGENERATE_MAX_FRACTION * n:
            failures.append(
                f"{cell.label}: completeness — {summary['n_degenerate']}/{n} degenerate, "
                f"above {DEGENERATE_MAX_FRACTION:.0%}"
            )
            continue
        directional = summary["locus"][LevelLocus.DIRECTIONAL.value]
        if cell.role is Role.DIRECTIONAL and directional < SENSITIVITY_MIN_FRACTION * n_live:
            failures.append(
                f"{cell.label}: sensitivity — directional in {directional}/{n_live}, "
                f"below {SENSITIVITY_MIN_FRACTION:.0%}"
            )
        if cell.role is Role.DIRECTION_FREE and directional > SPECIFICITY_MAX_FRACTION * n_live:
            failures.append(
                f"{cell.label}: specificity — directional in {directional}/{n_live}, "
                f"above {SPECIFICITY_MAX_FRACTION:.0%}"
            )
        if (
            cell.non_interference
            and summary["both_regions"] > NON_INTERFERENCE_MAX_FRACTION * n_live
        ):
            failures.append(
                f"{cell.label}: non-interference — both regions held in "
                f"{summary['both_regions']}/{n_live}, above {NON_INTERFERENCE_MAX_FRACTION:.0%}"
            )  # fmt: skip
    return VerificationVerdict(
        passed=not failures, failures=tuple(failures), summaries=tuple(summaries)
    )
