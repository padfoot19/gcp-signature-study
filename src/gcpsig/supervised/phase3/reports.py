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

S is read on the windows of the reading that carries Test A (amendment 2026-12-08, eighth entry, the
owner's decision of 2026-12-08 on item 1 (a), confirmed 2026-12-09; :func:`carrying_signed_shift`):
the echo's, where the central rule carries; where the period rule carries, its tiles, one row a
schedule, each schedule's mean tile netvar, with both p's from the rule's own block permutations
(:func:`period_signed_shift`). Until then S read the central windows whichever rule carried. A
tile's netvar is the mean of z_net(t)² over the seconds some egg reports (:func:`reported_netvar`;
amendment 2026-12-08, eighth entry), read from the tile's trials and not off its signature: a kept
tile can hold a second no egg reports, and the §5.1 feature reads only the seconds of the tile's
complete sub-paths.

§8's active-egg strata
----------------------
§8 reports the primary analysis "stratified by the event window's number of active eggs into
[4, 15), [15, 40) and 40 or more, each event against its own matched baselines as §6.9.5 reads its
strata; events with fewer than 4 active eggs enter no stratum, and their count is reported"
(amendment 2026-10-08, fourth entry). :func:`active_egg_strata` re-reads Test A's headline cell
(T = 900 s, L = 5, the linear kernel, τ_s = 3) within each stratum. An event's count is §4.5
criterion 3's, the one its baselines were matched on within ±2: the eggs with a valid trial in its
headline window, ``Window.egg_ids``. Strata are cut on the event's count, and its baselines travel
with it. The strata read the central window, since §8's text names the event window and its §4.5
matches, which only the central rule has. Each stratum draws its permutations from a stream of its
own (:data:`STRATA_STREAM`). A stratum with fewer than two events or two baselines is not run,
because the unbiased MMD² is undefined there; the protocol sets no other minimum. The strata
decide nothing (§8, amendment 2026-11-10, sixth entry).

References
----------
- ``docs/pre_registration.md`` §4.2, §4.5, §5.1, §5.3, §6.4, §6.9.5, §7.4 (Outcome 8), §8.
- ``docs/amendments.md`` 2026-10-08 (fourth entry: the strata's edges and the count under 4).
- Morrill, J., Fermanian, A., Kidger, P. and Lyons, T. (2021). A generalised signature method for
  multivariate time series feature extraction. arXiv:2006.00873 (the lead-lag transform).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Literal

import numpy as np
import numpy.typing as npt

from gcpsig.eventset.admission import Admission
from gcpsig.eventset.matching import MatchedWindow, short_causes
from gcpsig.eventset.plan import PlanExclusion, PlannedWindow
from gcpsig.mmd.permutation import require_prereg_permutations
from gcpsig.paths.features import N_CHANNELS
from gcpsig.paths.signature import truncated_signature_dim
from gcpsig.supervised.period_rule import (
    N_SHADOWS,
    SCHEDULES_PER_BLOCK,
    PeriodResult,
    Rule,
    combined_p,
    draw_choices,
)
from gcpsig.supervised.phase3.features import ContrastFeatures
from gcpsig.supervised.phase3.run import (
    HEADLINE_DEPTH,
    HEADLINE_KERNEL,
    HEADLINE_T,
    Phase3Config,
    carrying_family_wise_p,
    headline_test_b,
)
from gcpsig.supervised.test_a import TestAResult, run_test_a_on_features
from gcpsig.supervised.test_d import ROBUSTNESS_LABELS, TestDResult

if TYPE_CHECKING:
    from gcpsig.supervised.phase3.period import PeriodBlocks

#: The lead-lag path's channels, ``(τ_lead, S_lead, τ_lag, S_lag)`` (§5.1 step 5).
_S_LEAD: Final[int] = 1
_S_LAG: Final[int] = 3
#: The stream S's label permutations draw from, beside :data:`gcpsig.config.RNG_SEED`'s others:
#: the length-1 key ``(7301,)``. The tag is SHARED with
#: :data:`gcpsig.supervised.phase3.gate.GATE_STREAM`, whose leave-out streams are ``(7301, k)``;
#: never call ``.spawn()`` on this sequence, whose children would be exactly those streams.
SIGNED_SHIFT_STREAM: Final[int] = 7_301
#: §8's active-egg strata: [4, 15), [15, 40) and 40 or more.
ACTIVE_EGG_STRATA: Final[tuple[tuple[int, int | None], ...]] = ((4, 15), (15, 40), (40, None))
#: The strata's permutation streams' tag beside :data:`gcpsig.config.RNG_SEED`: stratum ``k``, in
#: :data:`ACTIVE_EGG_STRATA`'s order, draws from ``SeedSequence(root_seed, spawn_key=
#: (STRATA_STREAM, k))``. No other stream uses the tag.
STRATA_STREAM: Final[int] = 7_401
#: The window rule the strata read: §8 names the event window and its §4.5 matches.
STRATA_RULE: Final[str] = "central"
#: Why a stratum holding no event is not run.
STRATUM_EMPTY: Final[str] = "not run: no event's window has an active-egg count in this stratum"
#: Why a stratum with one event, or one baseline, is not run.
STRATUM_TOO_FEW: Final[str] = (
    "not run: the unbiased MMD² (§6.1) needs at least two events and two baselines; the protocol "
    "sets no minimum of its own for a stratum"
)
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


def reported_netvar(z_net: npt.NDArray[np.float64], reported: npt.NDArray[np.bool_]) -> float:
    """Return a window's netvar, the mean of z_net(t)² over the seconds some egg reports.

    Amendment 2026-12-08, eighth entry (§7.4 Outcome 8, consequence (iii)), decided as drafted on
    2026-12-09: on the period rule "A kept tile with a second no egg reports enters as that
    admission admits it, its netvar the mean of z_net(t)² over the seconds some egg reports, Z_net
    being undefined at N = 0 (§5.1)". ``z_net`` is the window's network series
    (:meth:`gcpsig.paths.window.Window.network_z_series`), ``0.0`` at a second no egg reports, and
    ``reported`` its seconds some egg reports (:meth:`gcpsig.paths.window.Window.
    reported_seconds`). On a window with every second reported it is :func:`window_netvar` of the
    window's whole signature, the echo's netvar. A second no egg reports is left out, and so is
    nothing else: the tile's §5.1 feature, which reads only its complete τ-second sub-paths, also
    leaves out the reported seconds that share a sub-path with one, so its level-2 pair is not
    this reading on such a tile (review round 3: until 2026-12-10 S read it off the feature).

    Raises
    ------
    ValueError
        If the two are not one series of seconds, or no second is reported.
    """
    z = np.asarray(z_net, dtype=np.float64)
    some = np.asarray(reported, dtype=np.bool_)
    if z.ndim != 1 or some.shape != z.shape:
        raise ValueError(f"need one series and its reported seconds; got {z.shape}, {some.shape}")
    if not some.any():
        raise ValueError("a window with no second reported has no netvar: Z_net is undefined")
    return float(np.mean(z[some] ** 2))


@dataclass(frozen=True)
class SignedShift:
    """§7.4's signed aggregate shift S, its two one-sided p-values and the direction read.

    ``rule`` is the window rule whose windows S read, the one carrying Test A (amendment 2026-12-08,
    eighth entry, the owner's decision of 2026-12-08, item 1 (a)): ``"central"``, the echo's windows
    and baselines; ``"period"``, the rule's schedules, one row each, ``n_events`` the blocks and
    ``n_baselines`` their shadows (:func:`period_signed_shift`).
    """

    statistic: float
    p_excess: float
    p_deficit: float
    direction: Direction
    n_events: int
    n_baselines: int
    B: int
    rule: Rule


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
    direction = shift_direction(observed, p_excess, p_deficit, alpha=alpha)
    return SignedShift(observed, p_excess, p_deficit, direction, n, m, B, "central")


def period_signed_shift(
    blocks: PeriodBlocks,
    *,
    B: int,
    seed: int,
    alpha: float = ARMS_ALPHA,
    exploratory_reason: str | None = None,
) -> SignedShift:
    """Return S on the period rule's tiles, with both one-sided p's from its block permutations.

    Amendment 2026-12-08, eighth entry (the owner's decision of 2026-12-08, item 1 (a), confirmed
    2026-12-09): where the period rule carries Test A, S is read "as §7.6 reads that rule: one row a
    schedule, each schedule's mean tile netvar, the event schedules against their shadow schedules,
    with S's two one-sided p-values from the period rule's own block permutations". S is the mean of
    the event schedules' rows less the mean of the shadow schedules' rows; each permutation picks,
    in every block at once, which of its six schedules is the event
    (:func:`gcpsig.supervised.period_rule.draw_choices`), from S's own stream ``seed``.

    **A tile's netvar is the mean of z_net(t)² over the seconds some egg reports** (amendment
    2026-12-08, eighth entry, decided as drafted on 2026-12-09; :func:`reported_netvar`), which
    the blocks hold summed over each schedule's kept tiles
    (:meth:`gcpsig.supervised.phase3.period.PeriodBlocks.schedule_netvars`). A kept tile can hold
    a second no egg reports: the rule's admission keeps a tile under §4.2's bar with one complete
    sub-path (§5.3, item 2). On a tile with every second reported this is the tile's mean_t
    z_net(t)², the central echo's netvar. Until 2026-12-10 it was read off the tile's §5.1 feature,
    which reads only the seconds of the tile's complete τ-second sub-paths, so a reported second
    sharing a sub-path with an unreported one was left out (review round 3, the lead off the
    surface); this docstring had called that reading the owner's decision of 2026-12-09, where
    the decided text reads the seconds some egg reports.

    Raises
    ------
    ValueError
        If fewer than two blocks are given, or the blocks hold no netvars (a calibration's, built
        without the archive's seconds).
    gcpsig.mmd.permutation.ProtocolViolationError
        If B is below §6.1's floor without a stated reason.
    """
    require_prereg_permutations(
        B, context="§7.4's signed shift S on the period rule", exploratory_reason=exploratory_reason
    )
    rows = blocks.schedule_netvars()
    n_blocks, n_schedules = rows.shape
    if n_blocks < 2 or n_schedules != SCHEDULES_PER_BLOCK:
        raise ValueError(
            f"S on the period rule needs two blocks of six schedules; got {rows.shape}"
        )
    total = float(rows.sum())
    n_shadows = N_SHADOWS * n_blocks

    def shift(event_sums: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
        return np.asarray(
            event_sums / n_blocks - (total - event_sums) / n_shadows, dtype=np.float64
        )

    observed = float(shift(np.asarray([rows[:, 0].sum()]))[0])
    choices = draw_choices(n_blocks, B, np.random.default_rng(seed))
    permuted = shift(rows[np.arange(n_blocks)[None, :], choices].sum(axis=1))
    p_excess = float((1 + np.sum(permuted >= observed)) / (B + 1))
    p_deficit = float((1 + np.sum(permuted <= observed)) / (B + 1))
    direction = shift_direction(observed, p_excess, p_deficit, alpha=alpha)
    return SignedShift(observed, p_excess, p_deficit, direction, n_blocks, n_shadows, B, "period")


def carrying_signed_shift(
    carrier: Rule,
    central: ContrastFeatures,
    period: PeriodBlocks,
    config: Phase3Config,
) -> SignedShift:
    """Return S on the windows of the reading that carries Test A (amendment 2026-12-08, eighth entry).

    ``"central"``: the headline contrast's echo windows at T = 900 s (:func:`signed_shift`);
    ``"period"``: the period rule's schedules, its kept tiles' netvars
    (:func:`period_signed_shift`). Both draw from S's own stream (:func:`signed_shift_seed`).
    Until 2026-12-10 the period rule's S read the tiles' features and took their sub-path scale
    ``tau`` here (review round 3).
    Until the owner's decision of 2026-12-08 (item 1 (a); review round 1, commitments lens K2), S
    read the central rule's windows whichever rule carried.

    Raises
    ------
    ValueError
        If ``carrier`` is neither rule.
    """
    seed = signed_shift_seed(config)
    if carrier == "central":
        return signed_shift(
            central.echo_events,
            central.echo_baselines,
            T_seconds=HEADLINE_T,
            B=config.B,
            seed=seed,
            exploratory_reason=config.exploratory_reason,
        )
    if carrier == "period":
        return period_signed_shift(
            period, B=config.B, seed=seed, exploratory_reason=config.exploratory_reason
        )
    raise ValueError(f"Test A is carried by the central or the period rule; got {carrier!r}")


def shift_direction(
    statistic: float, p_excess: float, p_deficit: float, *, alpha: float = ARMS_ALPHA
) -> Direction:
    """Return the direction §7.4 reads from S and its two one-sided p-values.

    Deficit when S < 0 and its p is below ``alpha``, excess when S > 0 and its p is, else
    indeterminate (§7.4 Outcome 8, binding consequence (iii)). The rule's one copy:
    :func:`signed_shift` reads its direction here, and the outcome report re-reads the record's
    (:func:`gcpsig.supervised.main_set_outcome.signed_shift_failures`).

    Raises
    ------
    ValueError
        If S is not finite or a p is outside [0, 1]: a NaN would read ``indeterminate``, a result.
    """
    if not math.isfinite(statistic):
        raise ValueError(f"S must be finite; got {statistic}")
    if not (0.0 <= p_excess <= 1.0 and 0.0 <= p_deficit <= 1.0):
        raise ValueError(f"S's p-values must lie in [0, 1]; got {p_excess} and {p_deficit}")
    if statistic < 0 and p_deficit < alpha:
        return "deficit"
    if statistic > 0 and p_excess < alpha:
        return "excess"
    return "indeterminate"


def signed_shift_seed(config: Phase3Config) -> int:
    """Return S's permutation seed: its own stream beside the root seed."""
    stream = np.random.SeedSequence(config.root_seed, spawn_key=(SIGNED_SHIFT_STREAM,))
    return int(stream.generate_state(1, dtype=np.uint32)[0])


def _headline_test_a(
    events: npt.NDArray[np.float64],
    baselines: npt.NDArray[np.float64],
    config: Phase3Config,
    *,
    seed: int | None = None,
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
        seed=seed,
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
    return arms_reading_of(arm_p < ARMS_ALPHA, headline_p < ARMS_ALPHA)


def arms_reading_of(arm_rejects: bool, headline_rejects: bool) -> str:
    """Return §8's reading of an arm beside the headline, each read as rejecting or not by its test.

    :func:`arms_reading` reads both at ``p < ARMS_ALPHA``. A test whose own decision is read
    otherwise passes its own: Phase 4's §6.6 test rejects at ``p < 0.01``, and Outcome 5's Q is
    read against its band (:func:`gcpsig.supervised.main_set_outcome.phase4_arm_rows`).
    """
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
    ``(AUC, p)`` then its period ``(AUC, p)``; ``None`` leaves C's row out, and nothing adds it
    later: the record is written once, and its step refuses while any contrast it prepares has no
    blocks (``scripts/study1_phase3_run.py``; round 1, K1). ``headline_p`` holds the headline's
    decision p per test.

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
    central_counts = (len(contrast.event_ids), len(contrast.baseline_event_ids))
    period_counts = (period.n_blocks, period.n_blocks * N_SHADOWS)
    p_a, carrier = combined_p(central_a.p_value, period.p_pair)
    # Test B's p is the zone's own derivation (round 1, reuse R2).
    p_b = carrying_family_wise_p(carrier, central_b, period, config)
    if carrier == "central":
        statistic, counts = central_a.mmd_squared, central_counts
    else:
        statistic, counts = period.carrying_statistic, period_counts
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


def stratum_label(lower: int, upper: int | None) -> str:
    """Return a stratum's name in §8's table: ``active eggs [4, 15)`` or ``active eggs >= 40``."""
    return f"active eggs [{lower}, {upper})" if upper is not None else f"active eggs >= {lower}"


def strata_seed(config: Phase3Config, stratum: int) -> int:
    """Return stratum ``stratum``'s permutation seed: its own stream beside the root seed."""
    sequence = np.random.SeedSequence(config.root_seed, spawn_key=(STRATA_STREAM, stratum))
    return int(sequence.generate_state(1, dtype=np.uint32)[0])


@dataclass(frozen=True)
class Stratum:
    """One of §8's active-egg strata: its events, their own baselines, and Test A on them.

    ``statistic`` and ``p_value`` are ``None`` for a stratum not run, and ``not_run`` says why.
    """

    lower: int
    #: ``None`` for the open stratum, 40 or more.
    upper: int | None
    #: The stratum's events, in the contrast's order.
    event_ids: tuple[int, ...]
    #: Their own matched baselines, which travel with them.
    n_baselines: int
    #: The stream the stratum's permutations draw from.
    spawn_key: tuple[int, int]
    statistic: float | None
    p_value: float | None
    not_run: str | None

    @property
    def label(self) -> str:
        """The stratum's name in §8's table."""
        return stratum_label(self.lower, self.upper)


@dataclass(frozen=True)
class ActiveEggStrata:
    """§8's active-egg strata on the primary analysis's headline contrast, and the count under 4."""

    #: The window rule the strata read (:data:`STRATA_RULE`).
    rule: str
    tau: int
    #: The run's events, in the contrast's order, each with its headline window's active-egg count.
    active_eggs: tuple[tuple[int, int], ...]
    #: The events with fewer than 4 active eggs, which enter no stratum.
    below_4: tuple[int, ...]
    strata: tuple[Stratum, ...]
    #: The central rule's headline p, beside which §8 reads each stratum.
    headline_p: float

    def rows(self) -> list[ArmRow]:
        """Return the strata run, as rows of §8's table; a stratum not run has none."""
        return [
            ArmRow(
                stratum.label,
                "A",
                stratum.statistic,
                stratum.p_value,
                len(stratum.event_ids),
                stratum.n_baselines,
                self.headline_p,
                _reading(stratum.p_value, self.headline_p),
                self.rule,
            )
            for stratum in self.strata
            if stratum.statistic is not None and stratum.p_value is not None
        ]

    def record(self) -> dict[str, object]:
        """Return the strata as the Phase-3 record carries them."""
        return {
            "rule": self.rule,
            "T_seconds": HEADLINE_T,
            "depth": HEADLINE_DEPTH,
            "kernel": HEADLINE_KERNEL,
            "tau": self.tau,
            "n_events": len(self.active_eggs),
            "events": [{"event": e, "active_eggs": n} for e, n in self.active_eggs],
            "below_4": {"n_events": len(self.below_4), "event_ids": list(self.below_4)},
            "strata": [
                {
                    "label": stratum.label,
                    "lower": stratum.lower,
                    "upper": stratum.upper,
                    "event_ids": list(stratum.event_ids),
                    "n_events": len(stratum.event_ids),
                    "n_baselines": stratum.n_baselines,
                    "spawn_key": list(stratum.spawn_key),
                    "statistic": stratum.statistic,
                    "p_value": stratum.p_value,
                    "not_run": stratum.not_run,
                }
                for stratum in self.strata
            ],
            "headline_p": self.headline_p,
        }


def active_egg_strata(
    contrast: ContrastFeatures,
    config: Phase3Config,
    *,
    active_eggs: Mapping[int, int],
    headline_p: float,
) -> ActiveEggStrata:
    """Return §8's active-egg strata: the headline Test A re-read within each stratum.

    An event belongs to the stratum its headline window's active-egg count falls in, and keeps its
    own matched baselines; an event under 4 enters none and is counted. Each stratum draws its
    permutations from its own stream (:func:`strata_seed`). A stratum with no event, or with fewer
    than two events or two baselines, is recorded not run with its count and why.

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
    counts = tuple((e, active_eggs[e]) for e in contrast.event_ids)
    events, baselines = contrast.at_depth(HEADLINE_DEPTH)
    strata = []
    for k, (lower, upper) in enumerate(ACTIVE_EGG_STRATA):
        members = tuple(e for e, n in counts if n >= lower and (upper is None or n < upper))
        held = set(members)
        ev_rows = [i for i, e in enumerate(contrast.event_ids) if e in held]
        bl_rows = [i for i, e in enumerate(contrast.baseline_event_ids) if e in held]
        key = (STRATA_STREAM, k)
        if not members:
            strata.append(Stratum(lower, upper, members, 0, key, None, None, STRATUM_EMPTY))
            continue
        if len(ev_rows) < 2 or len(bl_rows) < 2:
            strata.append(
                Stratum(lower, upper, members, len(bl_rows), key, None, None, STRATUM_TOO_FEW)
            )
            continue
        result = _headline_test_a(
            events[ev_rows], baselines[bl_rows], config, seed=strata_seed(config, k)
        )
        strata.append(
            Stratum(
                lower,
                upper,
                members,
                len(bl_rows),
                key,
                result.mmd_squared,
                result.p_value,
                None,
            )
        )
    floor = ACTIVE_EGG_STRATA[0][0]
    return ActiveEggStrata(
        rule=STRATA_RULE,
        tau=contrast.tau,
        active_eggs=counts,
        below_4=tuple(e for e, n in counts if n < floor),
        strata=tuple(strata),
        headline_p=headline_p,
    )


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
    stratum_unmatched: Sequence[tuple[PlannedWindow, int]] = (),
) -> dict[str, object]:
    """Return the exclusions with the rule that excluded each, and §5.3's and §4.5's counts.

    ``admissions`` are one T's admissions, one per τ_s; ``matched`` that T's matched windows at
    the headline τ_s; ``unmatched`` the windows no candidate matched, with the τ_s they were
    matched at, which leave the contrast (§4.5). ``stratum_unmatched`` are §4.2's null-stratum
    windows no candidate matched, which leave the stratum's own contrast; each is listed under
    the same rule, ``no_matched_baseline``, by registry id, beside the ``null_fraction`` exclusion
    that put it in the stratum. Until 2026-12-09 they left the stratum with no reason recorded, so
    a stratum every event of which went unmatched read as ``{"events": []}`` (round 12, I2; §4.5,
    amendment 2026-12-08, tenth entry). A reader tells the two apart by ``null_stratum_events``:
    §4.2's bar reads every τ_s alike, so an event in the stratum at a T is a formal window at no τ_s
    there. The counts are §5.3's sub-duration count
    (windows longer than their registered window), §4.5's short matches, and those short because
    of criterion 5 or of criterion 6 (amendment 2026-11-28), and by the draw's order.

    ``short_match_events`` lists each matched window drawn fewer than ten baselines by its event's
    registry id, with the number drawn, in the plan's registry order: reported, deciding nothing.
    Until 2026-12-09 the record carried only the count, so it could not say which events §4.5's
    shortfall rule had touched (round 1, commitments K3; the owner's decision of 2026-12-08, item
    2(a), amendment 2026-12-08, ninth entry). Phase 5's record lists its own match's
    (``baseline_shortfall``, :func:`gcpsig.network.phase5_run.baseline_shortfall`).

    Beside each listed event are its causes, read from the pool's capacities, the most
    non-overlapping baselines that fit (:class:`gcpsig.eventset.matching.MatchedWindow`; the
    owner's decision of 2026-12-09, item 20 (a)): ``because_of_criterion_5`` and
    ``because_of_criterion_6``, at most nine fitting with the criterion and ten or more without it;
    ``by_draw_order``, ten fitting and the draw finding fewer; and the three capacities they are
    read from. An event can be short because of both criteria, and one short for neither criterion
    nor the draw's order is short on the other criteria or the occupancy. Until 2026-12-09 the
    two counts compared the candidates without the criterion to ten, which a day's 121 candidates
    at T = 900 s pass with room for nine baselines. The counts decide nothing.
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
    excluded.extend(
        {
            "event": w.event_id,
            "duration_seconds": w.duration_seconds,
            "tau": tau,
            "rule": "no_matched_baseline",
            "detail": (
                "§4.2, §4.5: no candidate met the matching criteria, so the event leaves the null "
                "stratum's contrast"
            ),
        }
        for w, tau in stratum_unmatched
    )
    null_stratum = sorted({w.event_id for a in admissions for w in a.null_stratum})
    return {
        "excluded": excluded,
        "null_stratum_events": null_stratum,
        "sub_duration_count": sum(1 for planned, _ in matched if planned.sub_duration),
        "short_matches": sum(1 for _, m in matched if m.short),
        "short_match_events": [
            {
                "event": int(w.event_id),
                "baselines": len(m.baselines),
                **short_causes(m),
            }
            for w, m in matched
            if m.short
        ],
        "short_because_of_criterion_5": sum(1 for _, m in matched if m.short_because_of_coverage),
        "short_because_of_criterion_6": sum(1 for _, m in matched if m.short_because_of_share),
        "short_by_draw_order": sum(1 for _, m in matched if m.short_by_draw_order),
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


def robustness_curve(result: TestDResult, event_ids: Sequence[int]) -> list[dict[str, object]]:
    """Return Test D's curve: MMD² and p per perturbation, its band, what each excluded, and counts.

    ``decides`` marks the four perturbations §6.4's criterion reads (amendment 2026-11-18). The
    bands are reported and gate nothing.

    §6.4 reports "the excluded events, each with the rule that excluded it, and each perturbed
    window's matched-baseline count ... per perturbation". :class:`~gcpsig.supervised.test_d.
    TestDResult` keys both by the event's position in the windows Test D was given, so
    ``event_ids`` names them: the registry id of each, in that order (the headline contrast's,
    ``[planned.event_id for planned, _ in headline_matched]``). A row's ``excluded`` and
    ``baseline_counts`` are keyed by registry id. Until round 1 (invariants I3) ``excluded`` was
    keyed by the position, which read as an event id and was another event's, and the counts were
    not written. The registered row matches nothing of its own: its windows are the headline's,
    whose exclusions and short matches the record's ``exclusions`` hold, so both its maps are
    empty.

    Raises
    ------
    ValueError
        If ``event_ids`` is not one distinct id per event window Test D read, or a perturbation's
        exclusions or counts name a position outside it.
    """
    ids = [int(e) for e in event_ids]
    if len(ids) != result.n_event_windows or len(set(ids)) != len(ids):
        raise ValueError(
            f"Test D read {result.n_event_windows} event windows; {len(ids)} ids were given, "
            f"{len(set(ids))} distinct: an exclusion or count keyed by position names no event"
        )

    def by_id(by_position: Mapping[int, object], label: str) -> dict[str, object]:
        outside = sorted(i for i in by_position if not 0 <= i < len(ids))
        if outside:
            raise ValueError(f"Test D's {label} names positions {outside}, past its {len(ids)}")
        return {str(ids[i]): v for i, v in sorted(by_position.items())}

    rows: list[dict[str, object]] = [
        {
            "perturbation": "registered",
            "T_seconds": result.unperturbed_result.T_seconds,
            "mmd_squared": result.unperturbed_result.mmd_squared,
            "p_value": result.unperturbed_result.p_value,
            "decides": False,
            "same_band": True,
            "excluded": {},
            "baseline_counts": {},
        }
    ]
    for label, perturbed in result.perturbation_results.items():
        excluded = {i: str(r) for i, r in result.excluded_events.get(label, {}).items()}
        counts = {i: int(n) for i, n in result.baseline_counts.get(label, {}).items()}
        rows.append(
            {
                "perturbation": label,
                "T_seconds": perturbed.T_seconds,
                "mmd_squared": perturbed.mmd_squared,
                "p_value": perturbed.p_value,
                "decides": label in ROBUSTNESS_LABELS,
                "same_band": result.band_consistency[label],
                "excluded": by_id(excluded, label),
                "baseline_counts": by_id(counts, label),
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
