r"""Generators (ii), (iii) and (v) routed through §7.4's outcomes at the §7.1 zones.

Why this exists
---------------
Lock-in reminder 17, decided by the owner as amendment 2026-11-12 (decision 4): the recorded
routings of the generators count a rejection at α = 0.05 on each test, while the outcomes are read
on the zones. When the §9 calibration and the §6.8(v) control are re-run before lock, each
generator's routing at the zones is reported beside its α = 0.05 routing, §7.5 cells included.
It gates nothing. Amendment 2026-11-14 (third entry) records the owner's readings of how.

What it reads, per replicate
----------------------------
Each arm rebuilds its control's own replicates through the controls' spec builder, so the draws,
and Test A's p, are the ones the α = 0.05 routing counted:

- **(ii)** the §9 bracket curve's point at ρ_w (arm ``_ARM_CURVE``, at the selected c);
- **(iii)** the K4 battery's (iii) point matched to ρ_w's network variance (``_ARM_GEN_III``);
- **(v)** the §6.8(v) control's point at ρ_w (``_ARM_O8_VERDICT``);
- **null** the §9 Type-I arm's complete-null replicates, for Test C's shared null only.

On each generator replicate: Tests A and B's p-values and the headline MMD² (Test A's own
permutations); their one-sided interval, the event bootstrap at 10,000 resamples (amendment
2026-11-14, second entry); Test C's outer-fold AUCs; Phase 5's joint-RBF p, MMD² and its event
bootstrap interval; and, where Test A's p is below 0.05, §7.6's locus at c = 0.5. Each new draw
comes from a child of the replicate's seed after the four the control uses.

The readings that are not the real run's, each stated (amendment 2026-11-14, third entry)
--------------------------------------------------------------------------------------------
- **Test C's p** is the observed AUC against one shared null, the complete-null replicates' AUCs
  at the same geometry, not a per-replicate label permutation, which at B = 10,000 costs about
  850–1,300 core-hours a replicate. Under the complete null the AUC's spread across replicates is
  its permutation distribution, as the 2026-10-09 null-rate run read it.
- **Phase 4** has no archive to scan, so each replicate is routed twice, with §6.6's enrichment
  present and absent, and both tables are reported. Outcome 5's event-independent anomalies read
  as absent.
- **Test D** reads robust (a synthetic window has no neighbours to perturb), and the **§6.8.6
  gate** reads survived on a rejection and not applicable otherwise. Both choose only between
  positive outcomes.
- **Test C's interval** is §6.3's permutation shift (amendment 2026-11-19), read off the shared
  null its p reads, so at p ≥ 0.20 it is never wholly above 0.5, as on the archive.

References
----------
- ``docs/pre_registration.md`` §7.1, §7.2, §7.4 Outcome 8 (its dated note), §7.5, §7.6, §7.7.
- ``docs/amendments.md`` 2026-11-12 (decision 4) and 2026-11-14 (third entry).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final, Literal

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.controls.anchor import bracket_grid, rho_window_equivalent
from gcpsig.controls.runners.event_set_calibration import (
    _ARM_CURVE,
    _ARM_GEN_III,
    _ARM_O8_VERDICT,
    _ARM_TYPE_I,
    CURVE_REPLICATE_FLOOR,
    DEFAULT_CHUNK_SIZE,
    DEFAULT_DEPTH,
    DEFAULT_M_EVENTS,
    DEFAULT_N_BASELINE_PER_EVENT,
    DEFAULT_N_CAL,
    DEFAULT_T_SECONDS,
    EVENT_SET_INJECTION,
    GENERATOR_III_REPLICATE_FLOOR,
    GENERATOR_INJECTION,
    OUTCOME8_INJECTION,
    OUTCOME8_REPLICATE_FLOOR,
    _curve_specs,
    _ReplicateSpec,
    generator_iii_grid,
    replicate_outcome,
    simulate_replicate,
)
from gcpsig.mmd.bootstrap import (
    event_bootstrap_interval,
    interval_above_zero,
    rbf_event_bootstrap_interval,
)
from gcpsig.mmd.kernels import median_heuristic_sigma
from gcpsig.mmd.permutation import B_PREREG
from gcpsig.network.phase5 import _standardise_pooled
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE, phi_weight
from gcpsig.supervised.combination import Zone, combined_verdict, zone_of
from gcpsig.supervised.level_locus import LEVEL_LOCUS_C, LevelLocus, classify_level_locus
from gcpsig.supervised.outcome import (
    REJECTION_VERDICTS,
    GenuinenessGate,
    OutcomeInputs,
    assemble_base_outcome,
    read_phase5,
)
from gcpsig.supervised.phase3.run import BOOTSTRAP_RESAMPLES, TEST_A_REJECTING_ZONES
from gcpsig.supervised.test_b import FamilyWiseControl, run_test_b_on_features
from gcpsig.supervised.test_c import (
    auc_interval_above_chance,
    fold_auc_summary,
    full_signature_fold_aucs,
    label_permutation_p,
    permutation_shift_interval,
)

#: The generators routed, and the arm whose replicates are Test C's shared null.
GENERATOR_LABELS: Final[tuple[str, ...]] = ("ii", "iii", "v")
NULL_LABEL: Final[str] = "null"
#: Complete-null replicates read for Test C's shared null: the §9 Type-I arm's first 800. Its p
#: then resolves 1/801, below §7.1's 0.005 boundary.
N_NULL_REPLICATES: Final[int] = 800
#: ρ_w's index in the bracket grid and in (iii)'s matched grid (11 points; checked at import).
_RHO_W_INDEX: Final[int] = 8
#: Permutations for the locus run. §7.6 reads Test B's shares, odd share and persistence share,
#: never a permutation output, as §7.6's verification reads them at 100.
LOCUS_B: Final[int] = 100
_LOCUS_REASON: Final[str] = (
    "§7.6's locus reads Test B's shares, odd share and persistence share, which no permutation "
    "count changes (lock-in reminder 17's routing; amendment 2026-11-14, third entry)"
)
#: The p below which Test A can be in a rejecting zone, so the locus is computed.
_LOCUS_P: Final[float] = 0.05
#: Test C's interval rule: §6.3's permutation shift (amendment 2026-11-19), the only one.
TestCIntervalRule = Literal["permutation_shift"]


def _rho_w_point(n_eggs: int, T_seconds: int) -> tuple[float, float]:  # noqa: N803
    """Return ρ_w as the bracket grid holds it, and (iii)'s point matched to it."""
    grid = bracket_grid(n_eggs=n_eggs, T_w_seconds=float(T_seconds))
    rho_w = rho_window_equivalent(n_eggs, float(T_seconds))
    if abs(grid[_RHO_W_INDEX] - rho_w) > 1e-12 * rho_w:
        raise RuntimeError(f"the bracket grid's point {_RHO_W_INDEX} is not rho_w: {grid}")
    return grid[_RHO_W_INDEX], generator_iii_grid(n_eggs=n_eggs, T_seconds=T_seconds)[_RHO_W_INDEX]


def arm_specs(
    label: str,
    *,
    c_phi: float,
    seed: int | None = None,
    n_replicates: int | None = None,
    m_events: int = DEFAULT_M_EVENTS,
    n_baseline_per_event: int = DEFAULT_N_BASELINE_PER_EVENT,
    T_seconds: int = DEFAULT_T_SECONDS,  # noqa: N803
    n_eggs: int = DEFAULT_N_CAL,
    B: int = B_PREREG,  # noqa: N803
) -> list[_ReplicateSpec]:
    """Return an arm's replicate specs, built as its control builds them.

    ``c_phi`` is §9.1's selected c, at which the generators' controls run. The null arm is the
    Type-I arm's, at c = 1 as that run seeds it; Test C reads raw features, so its c is moot.
    ``n_replicates`` defaults to the control's own count.
    """
    rho_w, iii_point = _rho_w_point(n_eggs, T_seconds)
    common: dict[str, Any] = {
        "master_seed": int(RNG_SEED if seed is None else seed),
        "m_events": m_events,
        "n_baseline_per_event": n_baseline_per_event,
        "T_seconds": T_seconds,
        "n_eggs": n_eggs,
        "depth": DEFAULT_DEPTH,
        "B": B,
        "chunk_size": DEFAULT_CHUNK_SIZE,
        "sub_window_tau": SUBPATH_TAU_HEADLINE,
    }
    table: dict[str, tuple[int, float, float, int, Any, bool]] = {
        "ii": (_ARM_CURVE, rho_w, c_phi, CURVE_REPLICATE_FLOOR, EVENT_SET_INJECTION, True),
        "iii": (
            _ARM_GEN_III,
            iii_point,
            c_phi,
            GENERATOR_III_REPLICATE_FLOOR,
            GENERATOR_INJECTION["iii"],
            True,
        ),
        "v": (_ARM_O8_VERDICT, rho_w, c_phi, OUTCOME8_REPLICATE_FLOOR, OUTCOME8_INJECTION, True),
        NULL_LABEL: (_ARM_TYPE_I, 0.0, 1.0, N_NULL_REPLICATES, EVENT_SET_INJECTION, False),
    }
    if label not in table:
        raise ValueError(f"unknown arm {label!r}; expected one of {sorted(table)}")
    arm, rho, c, floor, injection, with_phase5 = table[label]
    return _curve_specs(
        arm=arm,
        grid=[rho],
        c_phi=c,
        n_replicates=floor if n_replicates is None else n_replicates,
        with_phase5=with_phase5,
        injection=injection,
        **common,
    )


def _seed(seq: np.random.SeedSequence) -> int:
    return int(seq.generate_state(1, dtype=np.uint32)[0])


def routing_replicate(spec: _ReplicateSpec, *, label: str) -> dict[str, Any]:
    """Return one replicate's record: every p, effect and interval the zones read.

    The null arm's record holds only Test C's outer-fold AUCs.
    """
    draws = simulate_replicate(spec)
    test_c_seq, boot_seq, p5_boot_seq, locus_seq = draws.seed_seq.spawn(4)
    folds = full_signature_fold_aucs(draws.X, draws.Y, depth=spec.depth, seed=_seed(test_c_seq))
    record: dict[str, Any] = {
        "arm": label,
        "replicate": spec.replicate,
        "rho": spec.rho,
        "c_phi": spec.c_phi,
        "test_c_fold_aucs": [float(a) for a in folds],
    }
    if label == NULL_LABEL:
        return record
    base = replicate_outcome(spec, draws)
    lo, hi = event_bootstrap_interval(
        phi_weight(draws.X, c=spec.c_phi, depth=spec.depth),
        phi_weight(draws.Y, c=spec.c_phi, depth=spec.depth),
        n_boot=BOOTSTRAP_RESAMPLES,
        seed=_seed(boot_seq),
    )
    if draws.ev_triples is None or draws.bl_triples is None:
        raise ValueError(f"{label}: the replicate drew no Phase-5 triples")
    ev_std, bl_std = _standardise_pooled(draws.ev_triples, draws.bl_triples)
    p5_lo, p5_hi = rbf_event_bootstrap_interval(
        ev_std,
        bl_std,
        sigma=median_heuristic_sigma(ev_std, bl_std),
        n_boot=BOOTSTRAP_RESAMPLES,
        seed=_seed(p5_boot_seq),
    )
    locus: str | None = None
    if base.test_a_p < _LOCUS_P:
        test_b = run_test_b_on_features(
            draws.X,
            draws.Y,
            depth=spec.depth,
            T_seconds=spec.T_seconds,
            c_phi=LEVEL_LOCUS_C,
            B=LOCUS_B,
            seed=_seed(locus_seq),
            exploratory_reason=_LOCUS_REASON,
            tau=spec.sub_window_tau,
        )
        locus = classify_level_locus(test_b).value
    record.update(
        test_a_p=base.test_a_p,
        test_a_mmd=base.test_a_mmd,
        level_mmds=list(base.level_mmds),
        test_b_p_unadjusted=list(base.test_b_p_unadjusted or ()),
        test_b_p_fwer=list(base.test_b_p_fwer or ()),
        effect_interval=[lo, hi],
        p5_joint_p=base.p5_joint_p,
        p5_joint_mmd=base.p5_joint_mmd,
        p5_summary_ps=list(base.p5_summary_ps or ()),
        p5_interval=[p5_lo, p5_hi],
        locus=locus,
    )
    return record


@dataclass(frozen=True)
class ZoneValues:
    """The registered values the zones read: §9.2's threshold, §6.3's floor, §6.7's floor."""

    effect_threshold: float
    auc_floor: float
    #: ``None`` when the Phase-5 curve never reached its target: Phase 5 then has no clean zone.
    phase5_floor: float | None
    test_b_family_wise: FamilyWiseControl = "max_statistic"
    test_c_interval: TestCIntervalRule = "permutation_shift"


def null_aucs(records: Sequence[Mapping[str, Any]]) -> npt.NDArray[np.float64]:
    """Return the shared null: each complete-null replicate's AUC, the mean of its folds."""
    if not records:
        raise ValueError("no complete-null records")
    if any(r["arm"] != NULL_LABEL for r in records):
        raise ValueError("Test C's shared null reads only the null arm's records")
    return np.asarray([float(np.mean(r["test_c_fold_aucs"])) for r in records], dtype=np.float64)


@dataclass(frozen=True)
class RoutedReplicate:
    """One replicate's zones, verdict and the outcome each Phase-4 branch gives it."""

    zones: tuple[Zone, Zone, Zone]
    phase5: str
    with_enrichment: str
    without_enrichment: str
    alpha_routing: str


def _outcome_key(inputs: OutcomeInputs) -> str:
    result = assemble_base_outcome(inputs)
    if result.outcome is not None:
        return f"Outcome {int(result.outcome)}"
    if result.section_7_5 is not None:
        label = result.section_7_5_label
        return f"§7.5 ({label})" if label is not None else "§7.5"
    if result.undetermined is not None:
        return "undetermined"
    return "no named outcome"


def route_replicate(
    record: Mapping[str, Any], *, zones: ZoneValues, null: npt.NDArray[np.float64]
) -> RoutedReplicate:
    """Route one generator replicate through §7.1's zones and §7.4's outcomes, both branches."""
    if zones.test_c_interval != "permutation_shift":
        raise ValueError(f"Test C interval {zones.test_c_interval!r} is not implemented")
    interval = (record["effect_interval"][0], record["effect_interval"][1])
    effect = record["test_a_mmd"] > zones.effect_threshold
    above = interval_above_zero(interval)
    zone_a = zone_of(
        record["test_a_p"], effect_exceeds_threshold=effect, effect_ci_excludes_null=above
    )
    unadjusted = record["test_b_p_unadjusted"]
    p_b = (
        min(record["test_b_p_fwer"])
        if zones.test_b_family_wise == "max_statistic"
        else min(1.0, len(unadjusted) * min(unadjusted))
    )
    zone_b = zone_of(p_b, effect_exceeds_threshold=effect, effect_ci_excludes_null=above)
    auc, _fold_ci = fold_auc_summary(np.asarray(record["test_c_fold_aucs"], dtype=np.float64))
    # The p and the interval read the same null, as they read the same permutations on the archive.
    zone_c = zone_of(
        label_permutation_p(auc, null),
        effect_exceeds_threshold=auc > zones.auc_floor,
        effect_ci_excludes_null=auc_interval_above_chance(permutation_shift_interval(auc, null)),
    )
    verdict = combined_verdict(zone_a, zone_b, zone_c, window_robust=True)
    locus: LevelLocus | None = None
    if zone_a in TEST_A_REJECTING_ZONES:
        if record["locus"] is None:
            raise ValueError(
                f"replicate {record['replicate']}: Test A rejects and no locus was run"
            )
        locus = LevelLocus(record["locus"])
    p5_lo, p5_hi = record["p5_interval"]
    phase5 = read_phase5(
        record["p5_joint_p"],
        record["p5_joint_mmd"],
        effect_floor=zones.phase5_floor,
        effect_ci_excludes_null=bool(p5_lo > 0.0 or p5_hi < 0.0),
    ).resolution
    gate = (
        GenuinenessGate.SURVIVED
        if verdict in REJECTION_VERDICTS
        else GenuinenessGate.NOT_APPLICABLE
    )
    keys = []
    for enrichment in (True, False):
        inputs = OutcomeInputs(
            verdict=verdict,
            test_a_zone=zone_a,
            test_b_zone=zone_b,
            test_c_zone=zone_c,
            locus=locus,
            phase4_enrichment=enrichment,
            phase4_event_independent_anomalies=False,
            phase5=phase5,
            genuineness_gate=gate,
            phase1_integrity_reproduced=True,
        )
        keys.append(_outcome_key(inputs))
    a_rejects = record["test_a_p"] < 0.05
    p5_rejects = record["p5_joint_p"] < 0.05
    alpha_routing = {(True, True): "both", (True, False): "A only", (False, True): "P5 only"}.get(
        (a_rejects, p5_rejects), "neither"
    )
    return RoutedReplicate(
        zones=(zone_a, zone_b, zone_c),
        phase5=phase5.value,
        with_enrichment=keys[0],
        without_enrichment=keys[1],
        alpha_routing=alpha_routing,
    )


def routing_table(
    records: Sequence[Mapping[str, Any]],
    *,
    zones: ZoneValues,
    null: npt.NDArray[np.float64],
) -> dict[str, Any]:
    """Return one arm's routing: both Phase-4 branches, Test A's zones and the α = 0.05 routing."""
    if not records:
        raise ValueError("no records to route")
    labels = {r["arm"] for r in records}
    if len(labels) != 1 or NULL_LABEL in labels:
        raise ValueError(f"route one generator arm at a time; got {sorted(labels)}")
    routed = [route_replicate(r, zones=zones, null=null) for r in records]
    return {
        "arm": labels.pop(),
        "n": len(routed),
        "enrichment_present": dict(Counter(r.with_enrichment for r in routed)),
        "enrichment_absent": dict(Counter(r.without_enrichment for r in routed)),
        "test_a_zone": dict(Counter(r.zones[0].value for r in routed)),
        "phase5": dict(Counter(r.phase5 for r in routed)),
        "alpha_0_05": dict(Counter(r.alpha_routing for r in routed)),
    }
