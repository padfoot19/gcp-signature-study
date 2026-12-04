r"""Phase 3's reports: §8's arms table, the exclusions and counts, the echo, S and Test D's curve.

The driver's sixth piece (``docs/preregistration_design_notes.md`` 2026-11-14, steps 8 and 9).
Nothing here changes a zone, a verdict or an outcome: §8's arms are reported beside the headline
(the arms reading, amendment 2026-11-12, decision 3), the echo is descriptive (§5.1), and S is a
reporting obligation on a Test-A rejection (§7.4 Outcome 8's direction disclosure).

The signed aggregate shift S
----------------------------
§7.4 defines S as (mean over event windows − mean over baseline windows) of the per-window network
variance ``mean_t z_net(t)²``, read on the windows the echo reads (amendment 2026-11-13, fourth
entry), with its two one-sided permutation p-values from one stream of B = 10,000 label
permutations. On the §5.1 path a window's ``Σ_t z_net(t)²`` is its cumulative network sum's
quadratic variation, which the lead-lag transform carries exactly in the antisymmetric level-2
pair of the lead and lag value channels, ``S^(S_lead, S_lag) − S^(S_lag, S_lead)``
(:func:`window_netvar`; measured equal to 14 digits). The level-2 diagonal, which §7.4's
parenthetical named until amendment 2026-11-28 (fourth entry), is ``(Σ_t z_net(t))² / 2``, the
squared total increment, not the variance.

References
----------
- ``docs/pre_registration.md`` §4.2, §4.5, §5.1, §5.3, §6.4, §7.4 (Outcome 8), §8.
- Morrill, J., Fermanian, A., Kidger, P. and Lyons, T. (2021). A generalised signature method for
  multivariate time series feature extraction. arXiv:2006.00873 (the lead-lag transform).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Literal

import numpy as np
import numpy.typing as npt

from gcpsig.eventset.admission import Admission
from gcpsig.eventset.matching import MatchedWindow
from gcpsig.eventset.plan import PlanExclusion, PlannedWindow
from gcpsig.mmd.permutation import require_prereg_permutations
from gcpsig.paths.features import N_CHANNELS
from gcpsig.paths.signature import truncated_signature_dim
from gcpsig.supervised.period_rule import N_SHADOWS, PeriodResult, combined_p
from gcpsig.supervised.phase3.features import ContrastFeatures
from gcpsig.supervised.phase3.run import (
    HEADLINE_DEPTH,
    HEADLINE_KERNEL,
    HEADLINE_T,
    Phase3Config,
    headline_test_b,
)
from gcpsig.supervised.test_a import TestAResult, run_test_a_on_features
from gcpsig.supervised.test_d import ROBUSTNESS_LABELS, TestDResult

#: The lead-lag path's channels, ``(τ_lead, S_lead, τ_lag, S_lag)`` (§5.1 step 5).
_S_LEAD: Final[int] = 1
_S_LAG: Final[int] = 3
#: The stream S's label permutations draw from, beside :data:`gcpsig.config.RNG_SEED`'s others.
SIGNED_SHIFT_STREAM: Final[int] = 7_301
#: §8's active-egg strata: [4, 15), [15, 40) and 40 or more.
ACTIVE_EGG_STRATA: Final[tuple[tuple[int, int | None], ...]] = ((4, 15), (15, 40), (40, None))
#: The level at which an arm and the headline are said to reject, for the arms reading.
ARMS_ALPHA: Final[float] = 0.05

Direction = Literal["excess", "deficit", "indeterminate"]


def _level2_index(i: int, j: int) -> int:
    return N_CHANNELS + i * N_CHANNELS + j


def window_netvar(rows: npt.NDArray[np.float64], *, T_seconds: int) -> npt.NDArray[np.float64]:
    """Return each echo row's network variance ``mean_t z_net(t)²``, read off its signature."""
    x = np.asarray(rows, dtype=np.float64)
    if x.ndim != 2 or x.shape[1] <= _level2_index(_S_LAG, _S_LEAD):
        raise ValueError(f"need whole-window signature rows to level 2; got shape {x.shape}")
    if T_seconds <= 0:
        raise ValueError(f"T_seconds must be positive; got {T_seconds}")
    area = x[:, _level2_index(_S_LEAD, _S_LAG)] - x[:, _level2_index(_S_LAG, _S_LEAD)]
    return np.asarray(area / T_seconds, dtype=np.float64)


@dataclass(frozen=True)
class SignedShift:
    """§7.4's signed aggregate shift S, its two one-sided p-values and the direction read."""

    statistic: float
    p_excess: float
    p_deficit: float
    direction: Direction
    n_events: int
    n_baselines: int
    B: int


def signed_shift(
    echo_events: npt.NDArray[np.float64],
    echo_baselines: npt.NDArray[np.float64],
    *,
    T_seconds: int,
    B: int,
    seed: int,
    alpha: float = ARMS_ALPHA,
    exploratory_reason: str | None = None,
) -> SignedShift:
    """Return S with both one-sided label-permutation p-values from one stream of B permutations.

    Deficit when S < 0 and its p is below ``alpha``, excess when S > 0 and its p is, else
    indeterminate (§7.4 Outcome 8's direction disclosure).

    Raises
    ------
    ValueError
        If either group has no window.
    gcpsig.mmd.permutation.ProtocolViolationError
        If B is below §6.1's floor without a stated reason.
    """
    require_prereg_permutations(
        B, context="§7.4's signed shift S", exploratory_reason=exploratory_reason
    )
    x = window_netvar(echo_events, T_seconds=T_seconds)
    y = window_netvar(echo_baselines, T_seconds=T_seconds)
    n, m = x.size, y.size
    if n == 0 or m == 0:
        raise ValueError("S needs at least one event window and one baseline window")
    observed = float(x.mean() - y.mean())
    pooled = np.concatenate([x, y])
    total = float(pooled.sum())
    rng = np.random.default_rng(seed)
    permuted = np.empty(B, dtype=np.float64)
    for b in range(B):
        first = float(pooled[rng.permutation(n + m)[:n]].sum())
        permuted[b] = first / n - (total - first) / m
    p_excess = float((1 + np.sum(permuted >= observed)) / (B + 1))
    p_deficit = float((1 + np.sum(permuted <= observed)) / (B + 1))
    direction: Direction = "indeterminate"
    if observed < 0 and p_deficit < alpha:
        direction = "deficit"
    elif observed > 0 and p_excess < alpha:
        direction = "excess"
    return SignedShift(observed, p_excess, p_deficit, direction, n, m, B)


def signed_shift_seed(config: Phase3Config) -> int:
    """Return S's permutation seed: its own stream beside the root seed."""
    stream = np.random.SeedSequence(config.root_seed, spawn_key=(SIGNED_SHIFT_STREAM,))
    return int(stream.generate_state(1, dtype=np.uint32)[0])


def _headline_test_a(
    events: npt.NDArray[np.float64], baselines: npt.NDArray[np.float64], config: Phase3Config
) -> TestAResult:
    dim = events.shape[1]
    width = truncated_signature_dim(N_CHANNELS, HEADLINE_DEPTH)
    if dim < width:
        raise ValueError(f"rows of width {dim} cannot be read at depth {HEADLINE_DEPTH}")
    return run_test_a_on_features(
        events[:, :width],
        baselines[:, :width],
        depth=HEADLINE_DEPTH,
        T_seconds=HEADLINE_T,
        c_phi=config.c_phi,
        kernel=HEADLINE_KERNEL,
        B=config.B,
        seed=None,
        exploratory_reason=config.exploratory_reason,
    )


@dataclass(frozen=True)
class ArmRow:
    """One row of §8's arms table: a test on one arm, its statistic, p and count."""

    arm: str
    test: str
    statistic: float
    p_value: float
    n_events: int
    n_baselines: int
    #: The headline's p on the same test, and the reading §8 gives the pair.
    headline_p: float
    reading: str
    #: The window rule carrying the arm's p: an arm reads both rules as the headline does
    #: (amendment 2026-11-26, second entry); a stratum reads the central window.
    carrier: str = "central"


def arms_reading(arm_p: float, headline_p: float) -> str:
    """Return §8's reading of an arm's p beside the headline's on the same test.

    One rule for every row of §8's table, Phase 3's and the cross-phase table's Phase-5 rows
    (:mod:`gcpsig.supervised.main_set_outcome`): an arm and the headline each reject at
    ``p < ARMS_ALPHA``.
    """
    return _reading(arm_p, headline_p)


def _reading(arm_p: float, headline_p: float) -> str:
    arm_rejects, headline_rejects = arm_p < ARMS_ALPHA, headline_p < ARMS_ALPHA
    if arm_rejects and not headline_rejects:
        return "rejects where the headline does not: not a rejection, and not evidence for the hypothesis"
    if headline_rejects and not arm_rejects:
        return "does not reject where the headline does: reported beside the outcome, which stands"
    return "agrees with the headline"


def arm_rows_two_rules(
    contrast: ContrastFeatures,
    period: PeriodResult,
    config: Phase3Config,
    *,
    headline_p: Mapping[str, float],
    test_c: tuple[float, float, float, float] | None = None,
) -> list[ArmRow]:
    """Return §8's rows for one arm under both window rules, as the headline reads them.

    Test A's p is twice the smaller of the arm's central p and its period pair, at most 1, and its
    statistic the carrying reading's; Test B is the carrying rule's family-wise p; Test C is twice
    the smaller of its two readings' label-permutation p (amendment 2026-11-26, second entry).
    ``period`` is the period rule on the arm's blocks
    (:func:`gcpsig.supervised.phase3.period.period_arm_blocks`). ``test_c`` is the arm's central
    ``(AUC, p)`` then its period ``(AUC, p)``; ``None`` leaves C's row out until both are
    composed. ``headline_p`` holds the headline's decision p per test.

    Raises
    ------
    ValueError
        If the contrast is not at the headline T and τ_s, or is the primary analysis.
    """
    if contrast.arm == "primary":
        raise ValueError("the primary analysis is the headline, not an arm")
    if contrast.duration_seconds != HEADLINE_T:
        raise ValueError(f"§8's arms re-run the headline T = {HEADLINE_T}")
    events, baselines = contrast.at_depth(HEADLINE_DEPTH)
    central_a = _headline_test_a(events, baselines, config)
    central_b = headline_test_b(contrast, config, c_phi=config.c_phi)
    control = config.test_b_family_wise
    central_counts = (len(contrast.event_ids), len(contrast.baseline_event_ids))
    period_counts = (period.n_blocks, period.n_blocks * N_SHADOWS)
    p_a, carrier = combined_p(central_a.p_value, period.p_pair)
    if carrier == "central":
        statistic, p_b, counts = (
            central_a.mmd_squared,
            central_b.family_wise_p_value(control),
            central_counts,
        )
    else:
        statistic, p_b, counts = (
            period.carrying_statistic,
            period.family_wise_p(control),
            period_counts,
        )
    rows = [
        ArmRow(
            contrast.arm,
            "A",
            statistic,
            p_a,
            *counts,
            headline_p["A"],
            _reading(p_a, headline_p["A"]),
            carrier,
        ),
        ArmRow(
            contrast.arm,
            "B",
            central_b.total_mmd_squared if carrier == "central" else period.carrying_statistic,
            p_b,
            *counts,
            headline_p["B"],
            _reading(p_b, headline_p["B"]),
            carrier,
        ),
    ]
    if test_c is not None:
        central_auc, central_p, period_auc, period_p = test_c
        p_c, carrier_c = combined_p(central_p, period_p)
        rows.append(
            ArmRow(
                contrast.arm,
                "C",
                central_auc if carrier_c == "central" else period_auc,
                p_c,
                *(central_counts if carrier_c == "central" else period_counts),
                headline_p["C"],
                _reading(p_c, headline_p["C"]),
                carrier_c,
            )
        )
    return rows


def _stratum_label(lo: int, hi: int | None) -> str:
    return f"active eggs [{lo}, {hi})" if hi is not None else f"active eggs >= {lo}"


def strata_rows(
    contrast: ContrastFeatures,
    config: Phase3Config,
    *,
    active_eggs: Mapping[int, int],
    headline_p: float,
) -> list[ArmRow]:
    """Return §8's active-egg strata: the headline Test A re-read within each stratum.

    An event belongs to the stratum its window's active-egg count falls in, and keeps its own
    matched baselines. A stratum with no event, or none with a baseline, has no row and is
    reported with its count by the caller.

    Raises
    ------
    ValueError
        If ``contrast`` is not the primary headline, or an event has no active-egg count.
    """
    if contrast.arm != "primary" or contrast.duration_seconds != HEADLINE_T:
        raise ValueError("the strata re-read the primary headline contrast")
    missing = sorted(set(contrast.event_ids) - set(active_eggs))
    if missing:
        raise ValueError(f"no active-egg count for events {missing}")
    events, baselines = contrast.at_depth(HEADLINE_DEPTH)
    rows = []
    for lo, hi in ACTIVE_EGG_STRATA:
        members = {
            e
            for e in contrast.event_ids
            if active_eggs[e] >= lo and (hi is None or active_eggs[e] < hi)
        }
        ev_rows = [i for i, e in enumerate(contrast.event_ids) if e in members]
        bl_rows = [i for i, e in enumerate(contrast.baseline_event_ids) if e in members]
        if len(ev_rows) < 2 or len(bl_rows) < 2:
            continue
        result = _headline_test_a(events[ev_rows], baselines[bl_rows], config)
        rows.append(
            ArmRow(
                _stratum_label(lo, hi),
                "A",
                result.mmd_squared,
                result.p_value,
                len(ev_rows),
                len(bl_rows),
                headline_p,
                _reading(result.p_value, headline_p),
            )
        )
    return rows


@dataclass(frozen=True)
class ArmsTable:
    """§8's table: every arm result with its statistic and p, and how many results it holds."""

    rows: tuple[ArmRow, ...]

    @property
    def count(self) -> int:
        """The number of results the table holds, which §8 requires it to state."""
        return len(self.rows)


def exclusion_report(
    plan_exclusions: Sequence[PlanExclusion],
    admissions: Sequence[Admission],
    matched: Sequence[tuple[PlannedWindow, MatchedWindow]],
    unmatched: Sequence[tuple[PlannedWindow, int]] = (),
) -> dict[str, object]:
    """Return the exclusions with the rule that excluded each, and §5.3's and §4.5's counts.

    ``admissions`` are one T's admissions, one per τ_s; ``matched`` that T's matched windows at
    the headline τ_s; ``unmatched`` the windows no candidate matched, with the τ_s they were
    matched at, which leave the contrast (§4.5). The counts are §5.3's sub-duration count
    (windows longer than their registered window), §4.5's short matches, and those short because
    of criterion 5 alone or of criterion 6 alone (amendment 2026-11-28).
    """
    excluded = [
        {
            "event": e.event,
            "duration_seconds": e.duration_seconds,
            "rule": e.rule,
            "detail": e.detail,
        }
        for e in plan_exclusions
    ]
    for admission in admissions:
        excluded.extend(
            {
                "event": e.event_id,
                "duration_seconds": e.duration_seconds,
                "tau": e.tau,
                "rule": e.rule,
                "detail": e.detail,
            }
            for e in admission.excluded
        )
    excluded.extend(
        {
            "event": w.event_id,
            "duration_seconds": w.duration_seconds,
            "tau": tau,
            "rule": "no_matched_baseline",
            "detail": "§4.5: no candidate met the matching criteria, so the event leaves the contrast",
        }
        for w, tau in unmatched
    )
    null_stratum = sorted({w.event_id for a in admissions for w in a.null_stratum})
    return {
        "excluded": excluded,
        "null_stratum_events": null_stratum,
        "sub_duration_count": sum(1 for planned, _ in matched if planned.sub_duration),
        "short_matches": sum(1 for _, m in matched if m.short),
        "short_because_of_criterion_5": sum(1 for _, m in matched if m.short_because_of_coverage),
        "short_because_of_criterion_6": sum(1 for _, m in matched if m.short_because_of_share),
    }


def echo_report(contrast: ContrastFeatures, config: Phase3Config) -> dict[str, object]:
    """Return the whole-window echo's Test A at the headline, with the windows it leaves out.

    Descriptive (§5.1): the echo reads only windows with every second reported, and the number
    it leaves out is reported beside it (amendment 2026-11-13, fourth entry).
    """
    left_out = {
        "events": len(contrast.event_ids) - len(contrast.echo_event_rows),
        "baselines": len(contrast.baseline_event_ids) - len(contrast.echo_baseline_rows),
    }
    if len(contrast.echo_event_rows) < 2 or len(contrast.echo_baseline_rows) < 2:
        return {"test_a": None, "left_out": left_out}
    result = _headline_test_a(contrast.echo_events, contrast.echo_baselines, config)
    return {
        "test_a": {"statistic": result.mmd_squared, "p_value": result.p_value},
        "left_out": left_out,
    }


def robustness_curve(result: TestDResult) -> list[dict[str, object]]:
    """Return Test D's curve: MMD² and p per perturbation, its band, and what each excluded.

    ``decides`` marks the four perturbations §6.4's criterion reads (amendment 2026-11-18). The
    bands are reported and gate nothing.
    """
    rows: list[dict[str, object]] = [
        {
            "perturbation": "registered",
            "T_seconds": result.unperturbed_result.T_seconds,
            "mmd_squared": result.unperturbed_result.mmd_squared,
            "p_value": result.unperturbed_result.p_value,
            "decides": False,
            "same_band": True,
            "excluded": {},
        }
    ]
    for label, perturbed in result.perturbation_results.items():
        rows.append(
            {
                "perturbation": label,
                "T_seconds": perturbed.T_seconds,
                "mmd_squared": perturbed.mmd_squared,
                "p_value": perturbed.p_value,
                "decides": label in ROBUSTNESS_LABELS,
                "same_band": result.band_consistency[label],
                "excluded": {
                    str(e): str(r) for e, r in result.excluded_events.get(label, {}).items()
                },
            }
        )
    return rows


def null_stratum_report(contrast: ContrastFeatures, config: Phase3Config) -> dict[str, object]:
    """Return §4.2's separate stratum: its events, and Test A against their own matched baselines.

    Descriptive (``s1-high-null-event-exclusion``): the stratum's windows exceed the null bar, so
    they are out of the formal analysis. ``contrast`` is built from them and their matches.
    """
    report: dict[str, object] = {
        "events": list(contrast.event_ids),
        "n_baselines": len(contrast.baseline_event_ids),
        "test_a": None,
    }
    if len(contrast.event_ids) >= 2 and len(contrast.baseline_event_ids) >= 2:
        events, baselines = contrast.at_depth(HEADLINE_DEPTH)
        result = _headline_test_a(events, baselines, config)
        report["test_a"] = {"statistic": result.mmd_squared, "p_value": result.p_value}
    return report
