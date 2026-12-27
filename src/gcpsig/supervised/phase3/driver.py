r"""Phase 3 on an archive, end to end: the contrasts, the tests, the verdict and the record's body.

The driver's top level (``docs/preregistration_design_notes.md`` 2026-11-14, steps 1–9; step 10, the replication
set's run, went with the set, amendment 2026-11-15). Two
calls, so that Test C's label permutations, the run's largest cost, can run as cluster blocks
between them:

1. :func:`prepare_phase3` builds every contrast from the archive: §5.3's four T-windows at
   τ_s = 3, the headline again at τ_s = 15, §8's two arms on the headline's own matches (D6), and
   §4.2's null stratum against its own baselines. Each matching draws its own stream, so a second
   call on the same inputs returns the same contrasts, which Test C's blocks are checked against
   by fingerprint.
2. :func:`run_phase3` runs Tests A to D on them, zones A, B and C, reads §7.2's verdict and §7.6's
   locus, and assembles the reports. Test A is read under §5.3's two window rules (amendment
   2026-11-25): the central window's headline cell and the second rule's blocks, which
   :func:`prepare_phase3` builds too (:mod:`gcpsig.supervised.phase3.period`). Tests A, B and D and
   the locus read the carrying rule, and Test C reads the rule's own Test C contrast, one row a
   schedule (``"period"`` in ``test_c_reads``), beside the central one. §6.8.6's gate runs on the
   carrying reading (:mod:`gcpsig.supervised.phase3.gate`). Phase 5 is not run here. §8's
   out-of-bound and error-list arms re-run both window rules as the headline reads them
   (amendment 2026-11-26, second entry); its active-egg strata re-read the central window's
   headline cell within each stratum, beside the count of events under 4 active eggs
   (:func:`gcpsig.supervised.phase3.reports.active_egg_strata`). It returns the record's body;
   :func:`gcpsig.supervised.phase3.record.write_phase3_record` writes it under its provenance.

Test C's interval is the permutation shift, read off the same label-permutation AUCs as its p
(amendment 2026-11-19; :func:`gcpsig.supervised.phase3.record.compose_label_permutation`).

Before either call reads an archive file, a real run passes the Phase-1 hold
(:func:`admit_archive_run`, ``proposal_v2.tex``, Phase 1: "On failure: a Phase 1 hold"): it is
released only on §11's three conditions for going on with check 2's failure disclosed (amendment
2026-12-27, second entry), by a Phase-1 verdict at the run's own commit, on an archive covering the
main set, and the release beside it. A dry run on a synthetic archive takes none.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Final

from gcpsig.acquisition.failure_disclosed import require_disclosed_release
from gcpsig.acquisition.registry import EventRegistry
from gcpsig.controls.genuineness import GenuinenessReport, excluded_by_share_cap
from gcpsig.eventset.admission import admit_windows
from gcpsig.eventset.epochs import RosterEpochs
from gcpsig.eventset.index import ArchiveIndex
from gcpsig.eventset.matching import MatchedWindow, match_contrast
from gcpsig.eventset.plan import LOCKED_DURATIONS, PlannedWindow, plan_event_windows
from gcpsig.mmd.permutation import require_prereg_permutations
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.supervised.phase3.features import (
    ArmLeftNoSubpathError,
    ContrastFeatures,
    contrast_features,
)
from gcpsig.supervised.phase3.gate import central_gate, period_gate_on_archive
from gcpsig.supervised.phase3.period import (
    PeriodBlocks,
    headline_period_blocks,
    period_arm_blocks,
    period_locus_result,
    period_reading,
    period_test_c_contrast,
    period_test_d,
)
from gcpsig.supervised.phase3.record import LabelPermutationRead
from gcpsig.supervised.phase3.reports import (
    ArmsTable,
    active_egg_strata,
    arm_rows_two_rules,
    carrying_signed_shift,
    echo_report,
    exclusion_report,
    null_stratum_report,
    robustness_curve,
)
from gcpsig.supervised.phase3.run import (
    HEADLINE_DEPTH,
    HEADLINE_KERNEL,
    HEADLINE_T,
    LOCUS_C,
    TEST_A_REJECTING_ZONES,
    Phase3Config,
    carrying_family_wise_p,
    effect_interval,
    headline_test_b,
    headline_test_c,
    locus_input,
    matching_rng,
    period_arm_name,
    phase3_verdict,
    read_test_c_two_rules,
    read_two_rules,
    run_headline_test_d,
    run_test_a_grid,
)
from gcpsig.supervised.test_a import TestAResult, run_test_a_on_features
from gcpsig.supervised.test_b import TestBResult, run_test_b_on_features
from gcpsig.supervised.test_d import PERTURBATION_LABELS

#: The second sub-path scale §7.8-A5 reads at the headline (Appendix A).
TAU_RUNG: Final[int] = 15
#: The arms §8 re-runs on the headline's matches (D6).
ARMS: Final[tuple[str, ...]] = ("out_of_bound_excluded", "error_list")
#: Why §8's error-list arm is not run: the run was given no archive cleaned under its list.
NOT_RUN_ERROR_LIST: Final[str] = "not run: no archive with GCP's error list applied was given"
#: The null stratum's matching stream, after the headline's (0) and Test D's (1 … 12).
_NULL_STRATUM_CONTRAST: Final[int] = 1 + len(PERTURBATION_LABELS)


@dataclass(frozen=True, eq=False)
class PreparedPhase3:
    """Every contrast a Phase-3 run reads, with what preparing them excluded and counted."""

    contrasts: dict[int, ContrastFeatures]
    tau_rung: ContrastFeatures
    headline_matched: tuple[tuple[PlannedWindow, MatchedWindow], ...]
    arms: dict[str, ContrastFeatures]
    #: §8's arms not run, each with why: the error-list arm given no archive.
    not_run_arms: dict[str, str]
    null_stratum: ContrastFeatures | None
    exclusions: dict[int, dict[str, object]]
    #: The set's windows two events register identically, each read once, and its partial overlaps,
    #: at every T (:meth:`gcpsig.eventset.plan.EventWindowPlan.window_sharing`; §4.2, the owner's
    #: decision of 2026-12-08, item 25 (a)). Each read-once event is in :attr:`exclusions` too,
    #: under rule ``identical_window``. ``period_tiles``: what the period rule's read-once pass took
    #: out, each position with the blocks that read its tiles first, and the pairs of blocks whose
    #: kept tiles partly overlap (:meth:`gcpsig.supervised.phase3.period.PeriodBlocks.
    #: sharing_record`; amendment 2026-12-09, seventh entry).
    window_sharing: dict[str, Any]
    #: Each headline window's active-egg count: §4.5 criterion 3's, the eggs with a valid trial
    #: in the window (``Window.egg_ids``), which §8's strata and §6.8.6's count tertiles read.
    active_eggs: dict[int, int]
    #: §5.3's second window rule: its blocks, built for the set's planned events at the headline T.
    period: PeriodBlocks
    #: The rule's Test C contrast, one row a schedule (§6.3, amendment 2026-11-25).
    period_test_c: ContrastFeatures
    #: §8's arms on the period rule: each arm's blocks and its Test C contrast, beside
    #: :attr:`arms` (amendment 2026-11-26, second entry).
    period_arms: dict[str, PeriodBlocks] = field(default_factory=dict)
    period_arm_test_c: dict[str, ContrastFeatures] = field(default_factory=dict)
    #: §8's arms refused, each with the window or tile its removal left with no complete sub-path
    #: (:meth:`~gcpsig.supervised.phase3.features.ArmLeftNoSubpathError.record`): the protocol's
    #: outcome on these archives, apart from an arm not run (2026-12-06).
    refused_arms: dict[str, dict[str, object]] = field(default_factory=dict)


def _matched(
    windows: tuple[PlannedWindow, ...],
    T: int,
    tau: int,
    contrast: int,
    *,
    index: ArchiveIndex,
    registry: EventRegistry,
    first_day: date,
    last_day: date,
    config: Phase3Config,
    era_epochs: RosterEpochs | None = None,
) -> list[tuple[PlannedWindow, MatchedWindow]]:
    matches = match_contrast(
        [(w.t_start, T) for w in windows],
        tau=tau,
        index=index,
        first_day=first_day,
        last_day=last_day,
        registry=registry,
        rng=matching_rng(config, T, tau, contrast),
        epochs=era_epochs,
    )
    return list(zip(windows, matches, strict=True))


def _with_baselines(
    pairs: list[tuple[PlannedWindow, MatchedWindow]],
    tau: int,
    unmatched: list[tuple[PlannedWindow, int]],
) -> list[tuple[PlannedWindow, MatchedWindow]]:
    """Keep the windows with at least one baseline; the rest leave the contrast (§4.5, step 5)."""
    unmatched.extend((w, tau) for w, m in pairs if not m.baselines)
    return [(w, m) for w, m in pairs if m.baselines]


def admit_archive_run(
    phase1_verdict: Path | None, *, synthetic_stand_in: bool, git_head: str | None
) -> dict[str, Any] | None:
    """Hold a real Phase-3 run until §11's hold ends; let a dry run through without a verdict.

    ``proposal_v2.tex``, Phase 1: "On failure: a Phase 1 hold". The driver calls this before it
    reads any archive file (the index is the first read): a real run is released only on §11's three
    conditions, by a Phase-1 verdict written at ``git_head``, the commit the run's records name, on
    an archive covering the main set, and the release beside it
    (:func:`gcpsig.acquisition.failure_disclosed.require_disclosed_release`; amendment 2026-12-27,
    second entry). Until then the verdict had to read ``reproduced``, as the texts of the drivers
    that call this still say. A dry run, on a synthetic archive, takes none.

    Returns
    -------
    dict or None
        For a real run, what its record carries of the verdict it was released on; ``None`` for a
        dry run.

    Raises
    ------
    Phase1HoldError
        For a real run whose verdict is missing or does not release it.
    TypeError
        If ``synthetic_stand_in`` is not a ``bool``.
    ValueError
        If a dry run is given a verdict, or a real run names no commit.
    """
    if type(synthetic_stand_in) is not bool:
        raise TypeError(f"synthetic_stand_in must be a bool; got {synthetic_stand_in!r}")
    if synthetic_stand_in:
        if phase1_verdict is not None:
            raise ValueError("a dry run reads a synthetic archive and takes no Phase-1 verdict")
        return None
    if git_head is None:
        raise ValueError("a real run names the commit its records carry, which the hold reads")
    return require_disclosed_release(phase1_verdict, git_head=git_head)


def prepare_phase3(
    processed_dir: Path | str,
    registry: EventRegistry,
    *,
    index: ArchiveIndex,
    first_day: date,
    last_day: date,
    config: Phase3Config,
    sample_set: str = "main",
    error_list_dir: Path | str | None = None,
    era_epochs: RosterEpochs | None = None,
) -> PreparedPhase3:
    """Build every contrast a Phase-3 run reads from the archive.

    ``error_list_dir`` is the archive cleaned with GCP's error list applied (§8's error-list
    arm); without one that arm is recorded as not run (:attr:`PreparedPhase3.not_run_arms`). An
    arm whose removal leaves a window or tile with no complete sub-path is recorded **refused**,
    with the unit it met (:attr:`PreparedPhase3.refused_arms`; §8, 2026-12-06): the protocol's
    outcome on these archives, which a re-run meets again, and not an arm not run. Any other
    refusal of an arm is raised. ``era_epochs`` are §7.8-D2's frozen epochs
    when the era check adopted the era-augmented match (mitigation (ii), §10): every §4.5 match
    then keeps only candidates starting in the window's epoch. ``None`` is §4.5's match.
    """
    plan = plan_event_windows(registry, durations=LOCKED_DURATIONS)
    common: dict[str, Any] = {
        "index": index,
        "registry": registry,
        "first_day": first_day,
        "last_day": last_day,
        "config": config,
        "era_epochs": era_epochs,
    }
    contrasts: dict[int, ContrastFeatures] = {}
    exclusions: dict[int, dict[str, object]] = {}
    headline_matched: list[tuple[PlannedWindow, MatchedWindow]] = []
    tau_rung: ContrastFeatures | None = None
    null_stratum: ContrastFeatures | None = None
    for T in LOCKED_DURATIONS:
        windows = plan.of(sample_set, T)  # type: ignore[arg-type]
        admitted = admit_windows(windows, index, tau=SUBPATH_TAU_HEADLINE)
        unmatched: list[tuple[PlannedWindow, int]] = []
        stratum_unmatched: list[tuple[PlannedWindow, int]] = []
        matched = _with_baselines(
            _matched(admitted.formal, T, SUBPATH_TAU_HEADLINE, 0, **common),
            SUBPATH_TAU_HEADLINE,
            unmatched,
        )
        contrasts[T] = contrast_features(processed_dir, matched, tau=SUBPATH_TAU_HEADLINE)
        admissions = [admitted]
        if T == HEADLINE_T:
            headline_matched = matched
            rung = admit_windows(windows, index, tau=TAU_RUNG)
            admissions.append(rung)
            tau_rung = contrast_features(
                processed_dir,
                _with_baselines(
                    _matched(rung.formal, T, TAU_RUNG, 0, **common), TAU_RUNG, unmatched
                ),
                tau=TAU_RUNG,
            )
            # §4.2's stratum is contrasted at the headline T only (amendment 2026-12-08, tenth
            # entry); a window no candidate matches leaves it and is reported, as the headline's are
            # (§4.5).
            if admitted.null_stratum:
                stratum = _with_baselines(
                    _matched(
                        admitted.null_stratum,
                        T,
                        SUBPATH_TAU_HEADLINE,
                        _NULL_STRATUM_CONTRAST,
                        **common,
                    ),
                    SUBPATH_TAU_HEADLINE,
                    stratum_unmatched,
                )
                null_stratum = contrast_features(processed_dir, stratum, tau=SUBPATH_TAU_HEADLINE)
        plan_exclusions = [e for e in plan.excluded if e.duration_seconds in (None, T)]
        exclusions[T] = exclusion_report(
            plan_exclusions, admissions, matched, unmatched, stratum_unmatched
        )
    assert tau_rung is not None
    period = headline_period_blocks(
        processed_dir,
        registry,
        index=index,
        first_day=first_day,
        last_day=last_day,
        sample_set=sample_set,
    )
    # §8's arms re-run both window rules as the headline reads them (amendment 2026-11-26,
    # second entry): the central contrast and the period blocks, each admitted on the primary's
    # cells. A window or a tile the arm's removal leaves with no complete sub-path refuses it.
    arms: dict[str, ContrastFeatures] = {}
    period_arms: dict[str, PeriodBlocks] = {}
    period_arm_test_c: dict[str, ContrastFeatures] = {}
    not_run: dict[str, str] = {}
    refused: dict[str, dict[str, object]] = {}
    sources = {"out_of_bound_excluded": processed_dir, "error_list": error_list_dir}
    for arm in ARMS:
        source = sources[arm]
        if source is None:
            not_run[arm] = NOT_RUN_ERROR_LIST
            continue
        try:
            central_arm = contrast_features(
                source, headline_matched, tau=SUBPATH_TAU_HEADLINE, arm=arm
            )
            period_arm = period_arm_blocks(period, source, arm=arm, tau=SUBPATH_TAU_HEADLINE)
        except ArmLeftNoSubpathError as refusal:
            refused[arm] = refusal.record()
            continue
        arms[arm] = central_arm
        period_arms[arm] = period_arm
        period_arm_test_c[arm] = period_test_c_contrast(period_arm, arm=period_arm_name(arm))
    active = {
        w.event_id: len(index.window(w.t_start, HEADLINE_T).active_egg_ids)
        for w, _ in headline_matched
    }
    return PreparedPhase3(
        contrasts=contrasts,
        tau_rung=tau_rung,
        headline_matched=tuple(headline_matched),
        arms=arms,
        not_run_arms=not_run,
        null_stratum=null_stratum,
        exclusions=exclusions,
        window_sharing={
            **plan.window_sharing(sample_set, LOCKED_DURATIONS),  # type: ignore[arg-type]
            "period_tiles": period.sharing_record(),
        },
        active_eggs=active,
        period=period,
        period_test_c=period_test_c_contrast(period),
        period_arms=period_arms,
        period_arm_test_c=period_arm_test_c,
        refused_arms=refused,
    )


def _test_a(result: TestAResult) -> dict[str, object]:
    return {
        "T_seconds": result.T_seconds,
        "depth": result.depth,
        "kernel": result.kernel,
        "mmd_squared": result.mmd_squared,
        "p_value": result.p_value,
    }


def _test_b(result: TestBResult) -> dict[str, object]:
    return {
        "c_phi": result.c_phi,
        "tau": result.sub_window_tau,
        "total_mmd_squared": result.total_mmd_squared,
        "level_mmd_squared": result.level_mmd_squared,
        "level_p_values_max_statistic": result.level_p_values,
        "level_p_values_unadjusted": result.level_p_values_unadjusted,
        "level_p_values_bonferroni": result.level_p_values_bonferroni,
        "max_statistic_p_value": result.max_statistic_p_value,
        "bonferroni_p_value": result.bonferroni_p_value,
        "level_share": result.level_share,
        "level_share_unscaled": result.level_share_unscaled,
        "odd_share": result.odd_share,
        "persistence_share": result.persistence_share,
        "lag_excess": result.lag_excess,
        # §6.2's "with their sampling covariance", which §7.8-C2's lag reading reads beside the
        # excesses (:func:`gcpsig.supervised.lag_structure.classify_lag_readout`). Empty where the
        # result has no lag readout.
        "lag_excess_covariance": result.lag_excess_covariance,
    }


def _gate_axes(gate: GenuinenessReport) -> list[dict[str, object]]:
    """§6.8.6's per-axis report, as the record carries it (``s1-genuineness-gate-inoperative-axis-report``).

    Each axis with its status, so an axis with no admissible subset reads non-triggering by
    construction rather than survived; every subset's R_s and admissible flag; the minimum
    ES_without over its admissible subsets, whether it keeps the cut and clears the floor; and the
    minimum over all its subsets beside it.
    """
    return [
        {
            "axis": axis.axis.value,
            "status": axis.status.value,
            "rows": [
                {
                    "family": row.subset.family.value,
                    "name": row.subset.name,
                    "share": row.subset.event_window_share,
                    "es_without": row.subset.es_without,
                    "attenuation": row.attenuation,
                    "admissible": row.admissible,
                }
                for row in axis.rows
            ],
            "min_es_without": axis.min_es_without,
            "keeps_cut": axis.keeps_cut,
            "clears_floor": axis.clears_floor,
            "min_es_without_all_subsets": axis.min_es_without_all_subsets,
        }
        for axis in gate.axes
    ]


def _gate_block(gate: GenuinenessReport, rule: str) -> dict[str, object]:
    """§6.8.6's gate as the record carries it: the verdict, its inputs, every subset and each axis."""
    return {
        "rule": rule,
        "verdict": gate.verdict.value,
        "es_full": gate.es_full,
        "es_floor": gate.es_floor,
        "triggering_subset": (
            gate.triggering_subset.name if gate.triggering_subset is not None else None
        ),
        "subsets": [
            {
                "family": subset.family.value,
                "name": subset.name,
                "share": subset.event_window_share,
                "es_without": subset.es_without,
            }
            for subset in gate.subsets
        ],
        # Each subset of a triggering family whose share keeps it from triggering, disclosed (the
        # owner's decision of 2026-12-03): on a period-carried rejection on the registered
        # calendar, the year 2011, 43 of 414 events under amendment 2026-12-09, seventh entry (47 of
        # 464 before).
        "cap_excluded": [
            {
                "family": subset.family.value,
                "name": subset.name,
                "share": subset.event_window_share,
            }
            for subset in excluded_by_share_cap(gate.subsets, share_cap=gate.share_cap)
        ],
        # §6.8.6's "Reporting. Per axis": each axis's status, R_s and flags, and its minima.
        "axes": _gate_axes(gate),
    }


def run_phase3(
    prepared: PreparedPhase3,
    config: Phase3Config,
    *,
    processed_dir: Path | str,
    index: ArchiveIndex,
    registry: EventRegistry,
    first_day: date,
    last_day: date,
    test_c_reads: Mapping[str, LabelPermutationRead],
    era_epochs: RosterEpochs | None = None,
) -> dict[str, Any]:
    """Run Tests A to D, the zones, the verdict, the locus and the reports; return the record body.

    ``era_epochs`` are §7.8-D2's frozen epochs when the era check adopted the era-augmented match;
    Test D's perturbations and §6.8.6's leave-outs are then matched within them, as
    :func:`prepare_phase3` matched the contrasts.

    ``test_c_reads`` holds each Test C contrast's composed label-permutation p and interval, keyed
    ``"primary"``, ``"period"`` and by arm
    (:func:`gcpsig.supervised.phase3.record.compose_label_permutation`). Test C is zoned on the
    reading with the smaller p (:func:`gcpsig.supervised.phase3.run.read_test_c_two_rules`);
    §6.3's chance criterion reads the primary's interval.

    Raises
    ------
    KeyError
        If the primary's or the period reading's Test C read is missing.
    """
    # The verdict layer holds §6.1's floor itself, before any test runs (the permutation-floor
    # wiring audit), as Phase3Config does when it is built.
    require_prereg_permutations(
        config.B, context="Phase 3 on the archive", exploratory_reason=config.exploratory_reason
    )
    headline = prepared.contrasts[HEADLINE_T]
    grid = run_test_a_grid(prepared.contrasts, config)
    head_a = grid[(HEADLINE_T, HEADLINE_DEPTH, HEADLINE_KERNEL)]
    test_b = headline_test_b(headline, config, c_phi=config.c_phi)
    locus_b = headline_test_b(headline, config, c_phi=LOCUS_C)
    test_c = headline_test_c(headline, config)
    interval = effect_interval(headline, config)
    read_c = test_c_reads["primary"]
    p_c = read_c.p
    period_c = headline_test_c(prepared.period_test_c, config)
    read_period_c = test_c_reads["period"]
    period = period_reading(
        prepared.period,
        c_phi=config.c_phi,
        n_permutations=config.B,
        exploratory_reason=config.exploratory_reason,
    )
    reading_c, zone_c = read_test_c_two_rules(
        test_c.full_signature_auc, read_c, period_c.full_signature_auc, read_period_c, config
    )
    test_d = run_headline_test_d(
        processed_dir,
        list(prepared.headline_matched),
        headline=head_a,
        index=index,
        registry=registry,
        first_day=first_day,
        last_day=last_day,
        config=config,
        era_epochs=era_epochs,
    )
    period_d = period_test_d(
        processed_dir,
        prepared.period,
        registry,
        index=index,
        first_day=first_day,
        last_day=last_day,
        tau=SUBPATH_TAU_HEADLINE,
        c_phi=config.c_phi,
        n_permutations=config.B,
        exploratory_reason=config.exploratory_reason,
    )
    two = read_two_rules(
        head_a,
        interval,
        test_b,
        test_d,
        period,
        {label: move.p_pair for label, move in period_d.items()},
        config,
    )
    reading, zone_a, zone_b, robust = two.reading, two.test_a, two.test_b, two.window_robust
    # §7.6 reads the carrying rule's Test B at c = 0.5; the period rule's on one row a schedule.
    locus_result = locus_input(
        reading.carrier,
        locus_b,
        lambda: period_locus_result(
            prepared.period,
            c_phi=LOCUS_C,
            n_permutations=config.B,
            tau=SUBPATH_TAU_HEADLINE,
            exploratory_reason=config.exploratory_reason,
        ),
    )
    verdict = phase3_verdict(
        zone_a, zone_b, zone_c, window_robust=robust, locus_result=locus_result
    )
    # §6.8.6 runs whatever Test A says, on the carrying reading (amendment 2026-11-25).
    gate = (
        central_gate(
            processed_dir,
            registry,
            prepared.headline_matched,
            headline,
            prepared.active_eggs,
            config,
            index=index,
            first_day=first_day,
            last_day=last_day,
            era_epochs=era_epochs,
        )
        if reading.carrier == "central"
        else period_gate_on_archive(
            processed_dir,
            registry,
            prepared.period,
            period.carrying_half,
            config,
            index=index,
            first_day=first_day,
            last_day=last_day,
        )
    )
    rung_events, rung_baselines = prepared.tau_rung.at_depth(HEADLINE_DEPTH)
    rung_a = run_test_a_on_features(
        rung_events,
        rung_baselines,
        depth=HEADLINE_DEPTH,
        T_seconds=HEADLINE_T,
        c_phi=config.c_phi,
        kernel=HEADLINE_KERNEL,
        B=config.B,
        seed=None,
        exploratory_reason=config.exploratory_reason,
    )
    # The level decomposition §7.8-A6 reads at τ_s = 15, without the lag readout, which only
    # τ_s = 3's sub-path moments recover (the design note's step 7; at 15 the inversion is singular).
    rung_b = run_test_b_on_features(
        rung_events,
        rung_baselines,
        depth=HEADLINE_DEPTH,
        T_seconds=HEADLINE_T,
        c_phi=config.c_phi,
        B=config.B,
        seed=None,
        exploratory_reason=config.exploratory_reason,
        tau=None,
    )
    shift = None
    if zone_a in TEST_A_REJECTING_ZONES:
        # §7.4's S on the carrying reading's windows (amendment 2026-12-08, eighth entry).
        shift = asdict(carrying_signed_shift(reading.carrier, headline, prepared.period, config))
    # §8's arms re-run both window rules as the headline reads them, so they are set beside the
    # headline's decision p's: Test A's combination, the carrying rule's Test B (the zone's own
    # derivation, round 1 reuse R2), and Test C's combination (amendment 2026-11-26, second entry).
    headline_b = carrying_family_wise_p(reading.carrier, test_b, period, config)
    headline_p = {"A": reading.p, "B": headline_b, "C": reading_c.p}
    rows = []
    for arm, contrast in prepared.arms.items():
        arm_period = period_reading(
            prepared.period_arms[arm],
            c_phi=config.c_phi,
            n_permutations=config.B,
            exploratory_reason=config.exploratory_reason,
        )
        name = period_arm_name(arm)
        arm_c = (
            (
                headline_test_c(contrast, config).full_signature_auc,
                test_c_reads[arm].p,
                headline_test_c(prepared.period_arm_test_c[arm], config).full_signature_auc,
                test_c_reads[name].p,
            )
            if arm in test_c_reads and name in test_c_reads
            else None
        )
        rows.extend(
            arm_rows_two_rules(contrast, arm_period, config, headline_p=headline_p, test_c=arm_c)
        )
    # §8's active-egg strata re-read the central window's headline cell, beside its p.
    strata = active_egg_strata(
        headline, config, active_eggs=prepared.active_eggs, headline_p=head_a.p_value
    )
    rows.extend(strata.rows())
    table = ArmsTable(tuple(rows))
    return {
        # The span the run read, which the post-lock reading checks is the main set (§4.3).
        "span": {"first_day": first_day.isoformat(), "last_day": last_day.isoformat()},
        "config": asdict(config),
        "zones": {"A": zone_a.value, "B": zone_b.value, "C": zone_c.value},
        "verdict": verdict.verdict.value,
        "window_robust": robust,
        "test_a_decision": {
            "p": reading.p,
            "carrier": reading.carrier,
            "central_p": head_a.p_value,
            "period_pair_p": period.p_pair,
            "statistic": reading.statistic,
            "floor": reading.floor,
            "interval": list(reading.interval),
        },
        "period_rule": {
            "events": len(prepared.period.event_ids),
            # The events in the rule, in block order: Phase 5 builds the same blocks through the
            # same helper, so the post-lock reading checks its record names these.
            "event_ids": list(prepared.period.event_ids),
            "tiles": int(prepared.period.sums.n_tiles.sum()),
            "left": {str(e): why for e, why in sorted(prepared.period.left.items())},
            "statistic_keep": period.statistic_keep,
            "statistic_flip": period.statistic_flip,
            "p_keep": period.p_keep,
            "p_flip": period.p_flip,
            "p_pair": period.p_pair,
            "carrying_half": period.carrying_half,
            "statistic_whole": period.statistic_whole,
            "p_whole": period.p_whole,
            "level_statistics": list(period.level_statistics),
            "level_p_unadjusted": list(period.level_p_unadjusted),
            "test_b_p": period.test_b_p,
            "interval": list(period.interval),
            "interval_rule": "permutation_shift (amendment 2026-11-25, third entry)",
            "test_d": {label: asdict(move) for label, move in period_d.items()},
        },
        "locus": verdict.locus.value if verdict.locus is not None else None,
        "test_a_grid": [_test_a(r) for _, r in sorted(grid.items())],
        "test_a_interval": list(interval),
        "test_b": _test_b(test_b),
        "test_b_locus_c": _test_b(locus_b),
        # The carrying rule's Test B at c = 0.5, the one §7.6's locus read: the central's
        # (``test_b_locus_c``) or the period rule's on one row a schedule. §7.8-C2's lag reading
        # reads its lag excesses and their covariance, which do not depend on c (amendment
        # 2026-11-25: every reading of Test A on the event set reads the carrying reading).
        "test_b_carrying_locus": {"rule": reading.carrier, **_test_b(locus_result)},
        "test_c": {
            "auc": test_c.full_signature_auc,
            "interval": list(read_c.interval),
            "interval_rule": "permutation_shift (amendment 2026-11-19)",
            # §6.3's chance criterion, read two-sided on that interval.
            "chance_consistent": bool(read_c.interval[0] <= 0.5 <= read_c.interval[1]),
            "label_permutation_p": p_c,
            "per_level_auc": test_c.per_level_auc,
            "period": {
                "auc": period_c.full_signature_auc,
                "interval": list(read_period_c.interval),
                "label_permutation_p": read_period_c.p,
                "per_level_auc": period_c.per_level_auc,
            },
            "decision": {
                "p": reading_c.p,
                "carrier": reading_c.carrier,
                "auc": reading_c.auc,
                "floor": reading_c.floor,
                "interval": list(reading_c.interval),
            },
        },
        "tau_rung": {
            "tau": TAU_RUNG,
            "test_a": _test_a(rung_a),
            "test_b": {
                **_test_b(rung_b),
                "tau": TAU_RUNG,
                "lag_excess": "read at tau_s = 3 only",
                "lag_excess_covariance": "read at tau_s = 3 only",
            },
        },
        "test_d": {
            "is_robust": test_d.is_robust,
            "curve": robustness_curve(
                test_d, [planned.event_id for planned, _ in prepared.headline_matched]
            ),
        },
        "test_b_locus_rule": reading.carrier,
        "gate": _gate_block(gate, reading.carrier),
        "signed_shift": shift,
        "echo": echo_report(headline, config),
        "null_stratum": null_stratum_report(prepared.null_stratum, config)
        if prepared.null_stratum
        else None,
        "exclusions": {str(t): report for t, report in prepared.exclusions.items()},
        # §4.2 (the owner's decision of 2026-12-08, item 25 (a)): each event read once through an
        # earlier one that registers the same windows, and each pair of windows partly overlapping;
        # and the period rule's tiles two events share, read once (2026-12-09, item 21 (b)).
        "window_sharing": prepared.window_sharing,
        "arms": {
            "count": table.count,
            "rows": [asdict(r) for r in table.rows],
            "not_run": prepared.not_run_arms,
            # §8's refusals: the window or tile each arm's removal left with no complete sub-path,
            # the protocol's outcome on these archives, apart from an arm not run (2026-12-06).
            "refused": prepared.refused_arms,
        },
        # §8's active-egg strata: each stratum's events, counts and Test A, the strata not run with
        # why, and the events under 4 active eggs, which enter none (amendment 2026-10-08, fourth
        # entry). The strata that run are rows of the table above too.
        "active_egg_strata": strata.record(),
    }
