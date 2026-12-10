r"""Phase 5 runner — cross-egg network-correlation analysis (§6.7).

Consumes matched event and baseline windows, builds the per-window primary
matrix and the exploratory matrices, and runs the :mod:`gcpsig.mmd`
permutation framework event-vs-baseline.

Primary object (``docs/pre_registration.md`` §6.7, as corrected by the
``docs/amendments.md`` 2026-06-24 amendment): **M_b**, the per-second cross-egg
correlation matrix — the Pearson correlation of each egg's de-meaned per-second
z-increment series over the window
(:func:`gcpsig.network.statistics.correlation_matrix`, shared verbatim with the
Study-2 §15 arm). The cosine-normalised level-1 *signature* Gram was retired as
the primary because its spectrum is dominated by the shared deterministic
time-augmentation + cumulative-drift channels (λ_max ≈ N, PR ≈ 1 for every
window), blinding the spectral summaries to inter-egg correlation; de-meaning
the increments removes that common mode, so M_b's spectrum tracks the
correlation (λ_max = 1 + (N−1)ρ under equicorrelation). The primary localises a
detected effect to relational inter-egg structure vs individual-variance
inflation (Outcome 1 vs 6) and resolves sign-balanced structure invisible to
the scalar aggregate (Outcome 8).

Reported tests:

- **Three per-summary tests on M_b** — off-diagonal mean, spectral radius,
  participation ratio — univariate MMD, linear kernel headline (mean-shift),
  RBF robustness.
- **Joint triple test** (primary verdict) — MMD on the coordinate-standardised
  M_b triple, **RBF** headline, linear alongside (def-3).
- **Exploratory second-moment test (the (iv)/Outcome-8 nonlinear target)** — the
  off-diagonal mean of ``D⁽²⁾``, the cosine-normalised cross-egg correlation of
  de-meaned squared per-second increments ``u_i(t) = z_i(t)² − ⟨z_i²⟩_t``. A
  linear off-diagonal mean is null under (iv) (zero linear correlation), so the
  nonlinear reading is **a present D⁽²⁾ beside a null M_b off-diagonal mean**, whether
  or not the M_b joint rejects (amendment 2026-11-28, fifth entry: it read "M_b null
  + D⁽²⁾ present"; on the registered (iv) run the joint detected (iv) through its
  spectral radius and participation ratio from ω = 0.1). (The earlier
  raw-``K⁽ⁿ⁾`` per-level decomposition is retired — amendment 2026-06-24.)

Diagnostic (logged, never primary): the leading-eigenvector localisation
``1/IPR`` of ``M_b`` (§7.8 B1).

Input contract: the runner takes already-constructed
:class:`gcpsig.paths.window.Window` objects; it builds both the M_b primary and
``D⁽²⁾`` from the trial sums (the per-second z-increments), so the per-egg
signature paths are no longer required for the Phase-5 primary. The §4.5
matched-baseline construction (and its Phase-5 exact-active-set preference,
def-4) is an orchestration-layer concern, deferred while the archive is under
repair — exactly as the supervised tests defer baseline drawing to their caller.

References
----------
- ``docs/pre_registration.md`` §6.7, §7.8 B1, §7.4 Outcomes 1/6/8.
- ``docs/amendments.md`` 2026-06-24 (M_b primary correction).
- ``docs/preregistration_design_notes.md`` 2026-06-14 (the *superseded* cosine-L1
  primary; the D⁽²⁾ (iv) statistic; def-1/3/4).
- ``docs/phase5_diagnostics.md`` 2026-09-08 (the N-dependence measurement behind the
  active-egg-count guard, and why the guard is on the count rather than the set).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Final, Literal

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.mmd import (
    PermutationResult,
    ProtocolViolationError,
    rbf_mmd_squared,
    require_prereg_permutations,
)
from gcpsig.mmd.bootstrap import rbf_event_bootstrap_interval
from gcpsig.mmd.kernels import linear_gram, median_heuristic_sigma, rbf_gram
from gcpsig.mmd.permutation import gram_permutation_test
from gcpsig.network.matrix import PHASE5_DEPTH
from gcpsig.network.statistics import (
    correlation_matrix,
    leading_eigenvector_participation,
    matrix_summary_triple,
    offdiagonal_mean,
)
from gcpsig.paths.transforms import z_score
from gcpsig.paths.window import Window

#: §6.7's draws of a window's null, against which its triple is read (amendment 2026-11-27).
NULL_DRAWS: Final[int] = 1_000
#: The stream a window's null draws come from, keyed by the window's start (amendment 2026-11-27).
NULL_STREAM: Final[int] = 6_701
#: Draws computed at once: memory holds this many ``(T, N)`` arrays.
_NULL_CHUNK: Final[int] = 50

#: What a reading does with a window or tile left with fewer than two Phase-5 eggs, which has no
#: M_b (§6.7). ``"leave_out"`` is the primary reading's: the window is left out of the
#: event-versus-baseline contrast, an event window taking its event out and a baseline window that
#: baseline, and the number left out is reported (amendment 2026-12-06, eighth entry).
#: ``"refuse"`` raises :class:`Phase5WindowLeftShortError`, which §8's arms turn into the arm's
#: refusal (sixth entry).
ShortWindows = Literal["leave_out", "refuse"]
SHORT_WINDOWS: Final[tuple[str, ...]] = ("leave_out", "refuse")
#: A rule decided window by window: given a window or tile left with fewer than two Phase-5 eggs,
#: what the reading does with that one (:data:`ShortWindows`). §8's arms read one: an arm refuses
#: only a window or tile its own removal made short, and leaves out one already short in the
#: primary reading, as the primary reading leaves it out (the owner's decision of 2026-12-08, item
#: 27 (a), amendment 2026-12-08, eighteenth entry; :func:`gcpsig.network.phase5_run.read_arm`).
ShortWindowRule = Callable[[Window], ShortWindows]


def short_rule(
    short_windows: ShortWindows | ShortWindowRule, *, name: str = "short_windows"
) -> ShortWindowRule:
    """Return ``short_windows`` as a rule read window by window.

    A fixed rule, one of :data:`SHORT_WINDOWS`, is every window's, and is checked here, before any
    window is read; a rule read window by window (:data:`ShortWindowRule`) is returned as it is.

    Raises
    ------
    ValueError
        If ``short_windows`` is neither of :data:`SHORT_WINDOWS` nor a rule; ``name`` says whose.
    """
    if callable(short_windows):
        return short_windows
    if short_windows not in SHORT_WINDOWS:
        raise ValueError(f"{name} is {short_windows!r}; expected one of {SHORT_WINDOWS} or a rule")
    fixed: ShortWindows = short_windows
    return lambda _window: fixed


#: Names of the three §6.7 scalar summaries, in feature-vector order.
SUMMARY_NAMES: Final[tuple[str, str, str]] = (
    "offdiagonal_mean",
    "spectral_radius",
    "participation_ratio",
)


@dataclass(frozen=True, eq=False)
class _WindowSummary:
    """Per-window products feeding the event-vs-baseline contrast."""

    primary_triple: npt.NDArray[np.float64]  # (3,) on M_b
    inverse_participation: float  # 1/IPR of M_b
    second_moment_offdiag: float | None  # off-diag mean of D⁽²⁾; None where no pair has a value
    second_moment_pairs_left_out: int  # egg pairs of D⁽²⁾ with no value (amendment 2026-12-04)
    #: The window's Phase-5 eggs, by id, and how many eggs it left out (amendment 2026-12-06, 6th).
    phase5_egg_ids: tuple[int, ...]
    eggs_left_out: int


@dataclass(frozen=True)
class SummaryTest:
    """Event-vs-baseline MMD for one M_b summary, both kernels.

    ``headline`` is the linear-kernel result (mean-shift); ``robustness`` is
    the RBF companion. ``event_mean`` / ``baseline_mean`` give the direction
    the squared MMD does not.
    """

    name: str
    event_mean: float
    baseline_mean: float
    headline: PermutationResult
    robustness: PermutationResult


@dataclass(frozen=True)
class SecondMomentTest:
    """Exploratory D⁽²⁾ off-diagonal-mean MMD — the (iv)/Outcome-8 target.

    Where fewer than two windows on either side have a D⁽²⁾, D⁽²⁾ is not run (§6.7, amendment
    2026-12-06, eighth entry): ``result`` and the two means are ``None`` and ``not_run`` says why;
    the per-window counts are kept, since they are the reason.
    """

    event_mean: float | None
    baseline_mean: float | None
    result: PermutationResult | None
    #: Per event window, in order: the egg pairs whose D⁽²⁾ entry has no value, because the two
    #: eggs share no measured second or one of them has a zero sum of squares on those they
    #: share. They are left out of that window's off-diagonal mean (amendment 2026-12-04,
    #: third entry).
    event_pairs_left_out: tuple[int, ...]
    #: The same per baseline window.
    baseline_pairs_left_out: tuple[int, ...]
    #: The event windows, and the baseline windows, where no pair has a value: they have no D⁽²⁾
    #: and are left out of this contrast (amendment 2026-12-06, sixth entry).
    event_windows_left_out: int = 0
    baseline_windows_left_out: int = 0
    #: Why D⁽²⁾ is not run, or ``None`` where it ran: fewer than two windows on a side of its
    #: contrast have a D⁽²⁾ (amendment 2026-12-06, eighth entry).
    not_run: str | None = None

    def ran(self) -> PermutationResult:
        """Return the test's result, for a caller that reads D⁽²⁾ only where it ran.

        Raises
        ------
        ValueError
            If D⁽²⁾ is not run (:attr:`not_run`), as :func:`run_phase5` raised before amendment
            2026-12-06 (eighth entry) recorded it not run.
        """
        if self.result is None:
            raise ValueError(f"D⁽²⁾ is not run: {self.not_run}")
        return self.result


@dataclass(frozen=True)
class Phase5Diagnostics:
    """Logged, never-primary diagnostics (means over windows)."""

    event_inverse_participation: float
    baseline_inverse_participation: float


@dataclass(frozen=True)
class Phase5Result:
    """Result bundle from :func:`run_phase5`.

    ``__test__ = False`` so pytest does not collect it as a test class.
    """

    offdiagonal_mean: SummaryTest
    spectral_radius: SummaryTest
    participation_ratio: SummaryTest
    joint_headline: PermutationResult  # RBF on coordinate-standardised M_b triples
    joint_robustness: PermutationResult  # linear on the same standardised triples
    second_moment: SecondMomentTest  # D⁽²⁾ (the (iv) / Outcome-8 nonlinear target)
    diagnostics: Phase5Diagnostics
    depth: int
    B: int
    #: The event and baseline windows read: those given, less any left out with fewer than two
    #: Phase-5 eggs (:attr:`event_windows_left_out`; amendment 2026-12-06, eighth entry).
    n_event_windows: int
    n_baseline_windows: int

    #: The distinct active-egg counts across **both** arms, ascending. Length 1 means every
    #: window carries the same ``N`` — the condition under which §6.7's spectral-radius and
    #: participation-ratio summaries are comparable event-vs-baseline at all.
    active_egg_counts: tuple[int, ...]
    #: Mean :attr:`gcpsig.paths.window.Window.coverage` over each arm. **Read these beside
    #: :attr:`active_egg_counts`, not instead of them.** The participation ratio is, to
    #: measurement precision, ``N / (1 + (N−1)/(c·T))`` on null data — a function of the
    #: *effective* sample ``c·T``, not of correlation. §6.7's exact-active-egg-set
    #: preference fixes ``N``; nothing in the protocol fixes ``c``, so an arm-to-arm
    #: coverage difference well inside §4.5 criterion 5's ±0.10 drives the joint headline
    #: to its floor on data with no effect in it (``docs/phase5_diagnostics.md``
    #: 2026-09-08). Recorded, deliberately **not** gated: choosing a coverage tolerance is
    #: a pre-registration matter, not an implementation choice — the position
    #: :meth:`Window.coverage` already takes.
    event_coverage: float
    baseline_coverage: float
    #: §6.7's **shortfall flag**: the caller's declared reason for taking the §4.5 count
    #: fallback, echoed verbatim and unconditionally, or ``None`` if the caller declared
    #: nothing. Read it with :attr:`active_egg_counts`, which is the *separate* question of
    #: whether N was uniform. Both are needed: §6.7's preference is on the active-egg
    #: **set**, and a caller can be in the fallback regime — no exact-set match existed —
    #: while still landing on equal counts, in which case the N-dependence is cancelled but
    #: the exact-set preference was not met. Echoing only on a count mismatch made this
    #: field assert *no shortfall was taken* for exactly that case.
    active_set_shortfall: str | None
    #: The null draws each window's triple was read against (§6.7, amendment 2026-11-27);
    #: ``None`` where the registered triple was read.
    null_draws: int | None = NULL_DRAWS
    #: The baselines whose Phase-5 eggs are not their own event's, where the caller said which
    #: event each baseline was matched to (``baseline_events``); ``None`` where it did not. A
    #: window's Phase-5 eggs are its active eggs less those :func:`phase5_eggs` leaves out, so this
    #: counts a departure §6.7's leaving out makes as well as one the match made (amendment
    #: 2026-12-06, sixth entry: §8's out-of-bound arm declares its departures here, as the
    #: error-list arm does). Only a departure the match made, in the active eggs, needs
    #: ``active_set_shortfall_reason``.
    baselines_off_event_set: int | None = None
    #: The joint headline's event-bootstrap 95% interval (§7.1, the §6.9.5 convention), where the
    #: caller asked for one (``bootstrap_resamples``); ``(None, None)`` where too few events allow
    #: one; ``None`` where not asked.
    joint_interval: tuple[float | None, float | None] | None = None
    #: Per event window read, in order: the eggs whose series has zero variance, so they are not
    #: one of the window's Phase-5 eggs and are left out of its M_b and D⁽²⁾ (§6.7, amendment
    #: 2026-12-06, sixth entry; :func:`phase5_eggs`).
    event_eggs_left_out: tuple[int, ...] = ()
    #: The same per baseline window read.
    baseline_eggs_left_out: tuple[int, ...] = ()
    #: The event windows left with fewer than two Phase-5 eggs, by their index in the
    #: ``event_windows`` given: each is left out of the contrast and takes its event out, its
    #: baselines with it (§6.7, amendment 2026-12-06, eighth entry; :data:`ShortWindows`).
    event_windows_left_out: tuple[int, ...] = ()
    #: The baseline windows left with fewer than two Phase-5 eggs, by their index in the
    #: ``baseline_windows`` given: each takes that baseline out.
    baseline_windows_left_out: tuple[int, ...] = ()
    #: The events, by their index in ``event_windows``, whose own window was read but every one of
    #: whose baselines was left out, so §4.5's rule for an event with no baseline takes them out.
    #: Read only where ``baseline_events`` was given.
    events_without_baseline: tuple[int, ...] = ()

    __test__ = False

    @property
    def primary_p_values(self) -> dict[str, float]:
        """The four reported p-values: three per-summary headlines + joint."""
        return {
            "offdiagonal_mean": self.offdiagonal_mean.headline.p_value,
            "spectral_radius": self.spectral_radius.headline.p_value,
            "participation_ratio": self.participation_ratio.headline.p_value,
            "joint": self.joint_headline.p_value,
        }


def _second_moment_offdiag(window: Window) -> float:
    """Off-diagonal mean of D⁽²⁾ for one window, with **unmeasured cells excluded**.

    ``D⁽²⁾`` is the cosine-normalised cross-egg correlation of the de-meaned
    squared per-second z-increments ``u_i(t) = z_i(t)² − ⟨z_i²⟩_t``. Each egg is
    de-meaned over its **own** measured seconds and a cell contributes to no
    cross-product where either egg is unmeasured — **per cell, not per second**
    (``docs/amendments.md`` 2026-09-08, second entry, as corrected the same day;
    ``docs/pre_registration.md`` §6.7).

    **Why.** ``z_score`` imputes null trials to ``0`` — §5.1's locked invariant,
    justified for the *path increment*. Inside D⁽²⁾ that imputation is not neutral:
    ``u_i(t) = −⟨z_i²⟩`` at every imputed second. When a whole second is missing the
    identical value lands on **every egg at once** — a deterministic rank-1 positive
    common factor, which is precisely what generator (iv), the construction D⁽²⁾ is
    *calibrated on*, injects deliberately. Measured on pure null data at ``N = 65``, a
    10 % shared-gap imbalance produced a separation of **191 sd**; excluding unmeasured
    cells takes it to **0.07** (``docs/phase5_diagnostics.md`` 2026-09-08).

    **Why per-cell and not per-second.** The first implementation dropped seconds at
    which *any* egg was unmeasured. That is correct only if gaps are shared, and the
    archive's are not: on the one real day (``tests/fixtures/basketdata-1998-08-21.csv``)
    cell coverage is 0.9171 while **fully-measured** seconds are 0.7007 — against
    ``∏ᵢcᵢ = 0.7057``, the independence prediction — and **no** second lacks every egg.
    Retention under a per-second rule is ``c^N``: at ``N = 65`` and ``c = 0.9171`` that
    is a handful of seconds — **1** at the fixture ``tests/network/test_phase5.py``
    uses — at which the per-second rule does not return a value at all: the D⁽²⁾
    Gram diagonal is zero and ``cosine_normalise`` raises. Over 20 independent mask
    draws at that geometry it **raises in 12** and returns ``|D⁽²⁾|`` up to
    **0.0136** in the other 8, against **0.000485** for leaving the imputation in
    place — so the per-second rule is worse than the defect wherever it returns at
    all. Zeroing the unmeasured cells
    instead costs no other egg's data, and is byte-identical at full coverage where
    every cell is measured.

    A singly-unmeasured cell never needed dropping for *bias* — its cross-product with a
    measured cell has zero expectation, which is why round 3's per-cell-missingness
    control saw no effect. It is dropped because it is not a measurement.

    The restriction is **not** applied to M_b: measurement says it would not help.
    M_b's off-diagonal mean is already coverage-unbiased, and its spectral summaries are
    biased by the *effective sample* ``c·T`` rather than by the imputation, so excluding
    the same cells moves them by nothing (``PR`` separation 11.76 → 11.79). That half is
    a live protocol gap, recorded in ``s1-phase5-coverage-matching`` and deferred to §9.

    **The estimator: pairwise-complete** (amendment 2026-12-04, third entry). Each pair is
    normalised over the seconds both eggs measured,
    ``D⁽²⁾_ij = Σ u_i u_j / √(Σ u_i² · Σ u_j²)``, every sum over the pair's common measured
    seconds ``T_ij``. Until then the numerator spanned ``T_ij`` while ``cosine_normalise``
    divided by norms over each egg's *own* measured seconds ``T_i, T_j ⊇ T_ij``: available-case
    estimation with marginal denominators (Little & Rubin 2002 §3.4), which multiplies the
    correlation by the coverage. Measured at ``N = 65``, ``T = 900`` with independent per-cell
    gaps, that estimator divided by the pairwise-complete one was ``0.9498 / 0.8498 / 0.7000``
    at ``c = 0.95 / 0.85 / 0.70``, and two arms carrying *identical true coupling* with a
    coverage gap of 0.10, the §4.5 criterion-5 bound, separated at **5.6 sd**
    (``docs/phase5_diagnostics.md`` 2026-09-08, fourth entry). §6.7 calls D⁽²⁾ a correlation,
    and this makes it one.

    What it gives up is positive semi-definiteness: a pairwise-complete matrix need not be
    PSD, where ``uᵀu`` normalised by its own diagonal was. Only the off-diagonal *mean* is
    read, for which PSD is not load-bearing, and the permutation applies the identical
    estimator to event and baseline windows, which is the ground Study 2's frozen default
    (``docs/gcp3_exploratory_design_notes.md``) accepts the same loss on.

    **A pair with no value.** A pair with no common measured second, or whose sum of squares on
    those seconds is zero for either egg, is left out of the off-diagonal mean, and
    :func:`_second_moment` counts it. An egg with fewer than two measured seconds therefore has no
    valued pair. A window in which no pair has a value has no D⁽²⁾ (amendment 2026-12-06, sixth
    entry): :func:`_second_moment` returns ``None`` for it, and :func:`run_phase5` leaves it out of
    D⁽²⁾'s contrast and counts it. This function, which returns a number, refuses it
    (``ValueError``).

    **At full coverage** every pair's common seconds are all of each egg's, and the norms are
    taken from the Gram matrix's own diagonal, so the value is the earlier estimator's to the
    bit (``tests/network/test_phase5.py``). The same holds for a pair whose two eggs measured
    the same seconds, which is every pair under whole-second gaps.

    References
    ----------
    - Little & Rubin (2002), *Statistical Analysis with Missing Data*, §3.4 —
      available-case vs pairwise-complete estimation. Not held in ``docs/papers/``.
    - ``docs/pre_registration.md`` §6.7 (D²); ``docs/amendments.md`` 2026-09-08
      (second entry), 2026-12-04 (third entry); ``docs/gcp3_exploratory_design_notes.md``
      (Study 2's frozen pairwise-complete default).
    """
    value, _ = _second_moment(window)
    if value is None:
        raise ValueError(
            "D⁽²⁾ has no egg pair with a value: each pair shares no measured second, or one of its "
            "eggs has a zero sum of squares on those it shares"
        )
    return value


def _second_moment(window: Window) -> tuple[float | None, int]:
    """D⁽²⁾'s off-diagonal mean for one window, and the number of egg pairs with no value.

    The construction is :func:`_second_moment_offdiag`'s. The mean is ``None`` where no pair has a
    value: the window has no D⁽²⁾ (§6.7, amendment 2026-12-06, sixth entry). An egg with fewer
    than two measured seconds has no valued pair: with one, its de-meaned square is zero there;
    with none, it has no cell to read.
    """
    z = z_score(window.trial_sums)  # (T, N) in window.egg_ids order
    valid = window.valid_mask
    n_valid = valid.sum(axis=0)
    squared = z * z
    # De-mean each egg over ITS OWN measured seconds, then zero the unmeasured cells so
    # they contribute to no cross-product. An imputed cell is not a measurement of z², and
    # this is the only way to say so that does not also discard the other eggs' data. An egg
    # with no measured second has no mean, and no cell it would be subtracted from.
    total = (squared * valid).sum(axis=0)
    mean = np.divide(total, n_valid, out=np.zeros_like(total), where=n_valid > 0)
    u = np.where(valid, squared - mean, 0.0)
    second_moment = u.T @ u  # ∝ Cov(z_i², z_j²) over pairwise-measured seconds; (N, N)
    # Each pair's norms over the seconds both eggs measured (amendment 2026-12-04, third
    # entry): [i, j] = Σ u_i(t)² over t in T_ij, since u_i is zero wherever egg i is unmeasured.
    measured = valid.astype(np.float64)
    pair_norm = (u * u).T @ measured
    # Where T_ij is all of egg i's seconds, that sum is egg i's own, the Gram's diagonal entry:
    # take it from there, so a full-coverage window is the cosine normalisation to the bit.
    covers = (measured.T @ measured) == n_valid[:, None]
    pair_norm = np.where(covers, np.diag(second_moment)[:, None], pair_norm)
    valued = (pair_norm > 0.0) & (pair_norm.T > 0.0)
    # A pair with no value is normalised by 1 and never read, so nothing divides by zero.
    inv_sqrt = 1.0 / np.sqrt(np.where(valued, pair_norm, 1.0))
    d2 = second_moment * (inv_sqrt * inv_sqrt.T)
    n = d2.shape[0]
    left_out = int((~valued)[np.triu_indices(n, k=1)].sum())
    if left_out == 0:
        return offdiagonal_mean(d2), 0
    off = valued & ~np.eye(n, dtype=bool)
    if not off.any():
        return None, left_out
    return float(d2[off].sum() / off.sum()), left_out


class Phase5WindowLeftShortError(ValueError):
    """A window or tile left with fewer than two Phase-5 eggs, so it has no M_b (§6.7).

    §6.7 (amendment 2026-12-06, sixth entry): an egg whose series in a window has zero variance is
    not one of the window's Phase-5 eggs, and "a window or tile left with fewer than two eggs has
    no M_b". In one of §8's arms the run that meets one its removal made short is refused
    (:class:`gcpsig.network.phase5_run.Phase5ArmRefusedError`; the owner's decision of 2026-12-08,
    item 27 (a)), and a reading asked to refuse one (``short_windows="refuse"``, or a
    :data:`ShortWindowRule` refusing it) raises this. In the primary reading such a
    window or tile is left out of the contrast and counted instead (amendment 2026-12-06, eighth
    entry), so the primary run does not raise it.

    Attributes
    ----------
    start
        The window's start.
    duration_seconds
        Its length in seconds.
    eggs
        The Phase-5 eggs it is left with, by id.
    left_out
        The eggs left out, by id.
    """

    def __init__(
        self,
        start: datetime,
        duration_seconds: int,
        eggs: tuple[int, ...],
        left_out: tuple[int, ...],
    ) -> None:
        self.start = start
        self.duration_seconds = duration_seconds
        self.eggs = eggs
        self.left_out = left_out
        super().__init__(
            f"the {duration_seconds}-second window at {start.isoformat()} is left with "
            f"{len(eggs)} Phase-5 egg(s) {list(eggs)} once the egg(s) {list(left_out)} whose "
            "series has zero variance are left out, so it has no M_b (§6.7, amendment "
            "2026-12-06, sixth entry)"
        )

    def __reduce__(
        self,
    ) -> tuple[
        type[Phase5WindowLeftShortError], tuple[datetime, int, tuple[int, ...], tuple[int, ...]]
    ]:
        """Pickle by the fields, so the error raised in a worker reaches the run as itself."""
        return (type(self), (self.start, self.duration_seconds, self.eggs, self.left_out))


#: Why the central reading is recorded not run where the windows **given** are fewer than two a
#: side, before any is left out: fewer than two matched events, which the amendment's "left by
#: these rules" does not name. Recorded not run on the owner's instruction of 2026-12-07 (agent
#: 42's brief), its own reason so the owner's decision on the case changes it here alone.
CENTRAL_GIVEN_TOO_FEW: Final[str] = (
    "Not run: the central reading was given fewer than two event windows or fewer than two "
    "baseline windows before any was left out, so it has no contrast; recorded not run as §6.7 "
    "records a reading left so by its rules (amendment 2026-12-07, second entry), a reading the "
    "amendment's words do not name"
)
#: Why the central reading is recorded not run where the windows **kept** are, once §6.7's rule for
#: a window with fewer than two Phase-5 eggs has left some out: the case the amendment names.
CENTRAL_LEFT_TOO_FEW: Final[str] = (
    "Not run: once the windows with fewer than two Phase-5 eggs were left out (amendment "
    "2026-12-06, eighth entry), the central reading kept fewer than two event windows or fewer "
    "than two baseline windows, so it has no contrast; a reading left so by these rules is "
    "recorded not run and decides nothing (§6.7, amendment 2026-12-07, second entry)"
)


class Phase5ReadingNotRunError(ValueError):
    """A reading with fewer than two event windows or two baseline windows: it has no contrast.

    §6.7 (amendment 2026-12-07, second entry): "A reading left by these rules with fewer than two
    event windows or fewer than two baseline windows, or a period reading left with no block, is
    recorded as not run, with its reason, and decides nothing, as D² is." The unbiased MMD² needs two
    windows a side, so :func:`run_phase5` has no p to give, and raises this where it raised a bare
    ``ValueError`` before; Phase 5's archive driver records the reading not run
    (:func:`gcpsig.network.phase5_run.read_arm`). A ``ValueError`` still, so a caller that reads
    Phase 5 on windows of its own making, a calibration's, is refused as it was.

    Raised where the windows given are fewer than two a side (``given``, its reason
    :data:`CENTRAL_GIVEN_TOO_FEW`) and where the windows kept are, once those left with fewer than
    two Phase-5 eggs are left out (:func:`kept_windows`; its reason :data:`CENTRAL_LEFT_TOO_FEW`).
    The second is the case the amendment names; the first is recorded not run too, on its own
    reason, the owner's to decide.

    Attributes
    ----------
    n_events, n_baselines
        The event and baseline windows the reading kept: those given, less those left out.
    given
        Whether the windows given were already fewer than two a side, so none was screened.
    event_windows_left_out, baseline_windows_left_out, events_without_baseline
        :class:`Phase5Result`'s three accounts of what was left out, each by index in the windows
        given; empty where ``given``.
    """

    def __init__(
        self,
        n_events: int,
        n_baselines: int,
        given: bool,
        event_windows_left_out: tuple[int, ...] = (),
        baseline_windows_left_out: tuple[int, ...] = (),
        events_without_baseline: tuple[int, ...] = (),
    ) -> None:
        self.n_events = n_events
        self.n_baselines = n_baselines
        self.given = given
        self.event_windows_left_out = event_windows_left_out
        self.baseline_windows_left_out = baseline_windows_left_out
        self.events_without_baseline = events_without_baseline
        if given:
            counts = f"given {n_events} event and {n_baselines} baseline window(s)"
        else:
            counts = (
                f"kept {n_events} event and {n_baselines} baseline window(s), "
                f"{len(event_windows_left_out)} event and {len(baseline_windows_left_out)} "
                f"baseline window(s) left out and {len(events_without_baseline)} event(s) left "
                "with no baseline"
            )
        super().__init__(f"{CENTRAL_GIVEN_TOO_FEW if given else CENTRAL_LEFT_TOO_FEW}: {counts}")

    def __reduce__(
        self,
    ) -> tuple[
        type[Phase5ReadingNotRunError],
        tuple[int, int, bool, tuple[int, ...], tuple[int, ...], tuple[int, ...]],
    ]:
        """Pickle by the fields, so the error raised in a worker reaches the run as itself."""
        return (
            type(self),
            (
                self.n_events,
                self.n_baselines,
                self.given,
                self.event_windows_left_out,
                self.baseline_windows_left_out,
                self.events_without_baseline,
            ),
        )


def zero_variance_series(z: npt.NDArray[np.floating]) -> npt.NDArray[np.bool_]:
    """Return, for each column of a ``(T, N)`` series, whether it has zero variance over its rows.

    The test is exact: a series has zero variance when all its values are equal (the owner's
    decision of 2026-12-09, item 23 (a)). Until then it was
    :func:`gcpsig.network.statistics.correlation_matrix`'s own float test, ``var == 0.0`` on the
    float64 rows, and an egg stuck at one trial sum through a 900-s window read as zero variance
    at only 13 of the 41 sums from 80 to 120 (86–88, 93, 94, 97, 100, 103, 106, 107 and 112–114).
    At the other 28 the computed variance is about 1e-30, so the egg stayed in, a row of
    correlations about 1e-16: one physical condition handled two ways, chosen by rounding.

    The exact test reads as flat every series ``correlation_matrix`` refuses on these rows, so a
    series this passes never meets that refusal: a float variance is zero only where every
    deviation from the float mean squares to zero, which needs the values equal or their spread
    under about 1e-162, and z-scores of distinct trial sums are at least 1/√50 apart. The converse
    is what changed: equal values can carry a float variance above zero, the float mean of 900
    copies of one value rounding off it. A series with no rows reads as not flat in every column,
    as it did under ``var == 0.0``, whose variance of no values is NaN.
    Shared by :func:`zero_variance_eggs`, over a window, and by §7.8-A1's lagged correlation,
    over each span its matrix reads (:func:`gcpsig.network.lagged.lagged_eggs`; amendment
    2026-12-06, eighth entry).
    """
    rows = np.ascontiguousarray(np.asarray(z).T, dtype=np.float64)
    if rows.shape[1] == 0:
        return np.zeros(rows.shape[0], dtype=np.bool_)
    return np.asarray((rows == rows[:, :1]).all(axis=1), dtype=np.bool_)


def zero_variance_eggs(window: Window) -> tuple[int, ...]:
    """Return the eggs, by id, whose z-score series in the window has zero variance (§6.7).

    The series is the one M_b reads, null trials imputed at 0 (§5.1), and the test is exact, all
    its values equal (:func:`zero_variance_series`; the owner's decision of 2026-12-09, item
    23 (a)), on the rows :func:`gcpsig.network.statistics.correlation_matrix` reads: an egg with no
    measured second, one whose measured seconds all sit at the expectation, or one that reports
    every second of the window at one value.
    """
    flat = zero_variance_series(z_score(window.trial_sums))
    return tuple(window.egg_ids[i] for i in np.flatnonzero(flat))


def left_short(window: Window) -> Phase5WindowLeftShortError | None:
    """Return the refusal a window left with fewer than two Phase-5 eggs meets, or ``None``.

    The eggs left out are :func:`zero_variance_eggs`'; the refusal is the one :func:`phase5_eggs`
    raises, built without copying the window, so a reading can leave the window out where the
    protocol leaves it out (amendment 2026-12-06, eighth entry) and raise it where it refuses.
    """
    left_out = zero_variance_eggs(window)
    out = set(left_out)
    eggs = tuple(e for e in window.egg_ids if e not in out)
    if len(eggs) >= 2:
        return None
    return Phase5WindowLeftShortError(window.t_start, window.duration_seconds, eggs, left_out)


def window_without(window: Window, left_out: Sequence[int]) -> Window:
    """Return the window without the eggs ``left_out``, by id; the window itself if none is.

    The window kept holds the other eggs' columns, its roster unchanged, and no archive directory,
    since it cannot be re-sliced from the archive. Shared by :func:`phase5_eggs` and §7.8-A1's
    :func:`gcpsig.network.lagged.lagged_window`.
    """
    if not left_out:
        return window
    out = set(left_out)
    columns = np.asarray(
        [i for i, egg in enumerate(window.egg_ids) if egg not in out], dtype=np.intp
    )
    return replace(
        window,
        egg_ids=tuple(window.egg_ids[i] for i in columns),
        trial_sums=np.ascontiguousarray(window.trial_sums[:, columns]),
        valid_mask=np.ascontiguousarray(window.valid_mask[:, columns]),
        out_of_bound=(
            None
            if window.out_of_bound is None
            else np.ascontiguousarray(window.out_of_bound[:, columns])
        ),
        parquet_dir=None,
    )


def phase5_eggs(window: Window) -> tuple[Window, tuple[int, ...]]:
    """Return the window on its Phase-5 eggs, and the eggs it leaves out, by id (§6.7).

    §6.7, as amended 2026-12-06 (sixth entry) and 2026-12-08 (nineteenth entry): "An egg whose
    series in a window has zero variance has no correlation. [...] It is not one of that window's
    Phase-5 eggs: it is left out of M_b and of D² for that window, in every reading, and the
    number left out is reported, counted over the windows and tiles the reading keeps in its
    contrast." The eggs
    left out are :func:`zero_variance_eggs`'; the window kept holds the other eggs' columns, its
    roster unchanged, and no archive directory, since it cannot be re-sliced from the archive. A
    window with nothing left out is returned itself, so its reading is unchanged to the bit.

    Raises
    ------
    Phase5WindowLeftShortError
        If fewer than two eggs remain: "a window or tile left with fewer than two eggs has no M_b".
    """
    left_out = zero_variance_eggs(window)
    kept = window_without(window, left_out)
    if len(kept.egg_ids) < 2:
        raise Phase5WindowLeftShortError(
            window.t_start, window.duration_seconds, kept.egg_ids, left_out
        )
    return kept, left_out


def registered_triple(window: Window) -> npt.NDArray[np.float64]:
    """Return a window's M_b triple as registered: §6.7's summaries, null trials imputed at 0.

    M_b is read on the window's Phase-5 eggs (:func:`phase5_eggs`, amendment 2026-12-06, sixth
    entry).

    Raises
    ------
    Phase5WindowLeftShortError
        If the window has fewer than two Phase-5 eggs.
    """
    eggs, _ = phase5_eggs(window)
    m_b = correlation_matrix(z_score(eggs.trial_sums).T)
    return np.asarray(matrix_summary_triple(m_b), dtype=np.float64)


def _batch_triples(z: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
    """Return the M_b triple of each ``(T, N)`` array of a batch, a batch at once.

    As ``np.corrcoef`` and :func:`gcpsig.network.statistics.matrix_summary_triple` compute it.
    """
    t, n = z.shape[1], z.shape[2]
    x = z - z.mean(axis=1, keepdims=True)
    cov = np.matmul(np.transpose(x, (0, 2, 1)), x) / (t - 1)
    sd = np.sqrt(np.einsum("kii->ki", cov))
    corr = cov / sd[:, :, None] / sd[:, None, :]
    np.clip(corr, -1.0, 1.0, out=corr)
    trace = np.einsum("kii->k", corr)
    off = (corr.sum(axis=(1, 2)) - trace) / (n * (n - 1))
    radius = np.abs(np.linalg.eigvalsh(corr)).max(axis=1)
    pr = trace**2 / np.einsum("kij,kji->k", corr, corr)
    return np.stack([off, radius, pr], axis=1)


def window_null_seed(window: Window) -> np.random.SeedSequence:
    """Return a window's null stream: the project's seed, :data:`NULL_STREAM` and the window's start."""
    return np.random.SeedSequence(
        [RNG_SEED, NULL_STREAM, int(window.t_start.timestamp()), int(window.duration_seconds)]
    )


def null_moments(
    valid_mask: npt.NDArray[np.bool_], *, draws: int, seed: np.random.SeedSequence
) -> npt.NDArray[np.float64]:
    """Return the ``(2, 3)`` mean and SD (ddof 1) of the M_b triple over null draws on these cells.

    Each draw is independent N(0, 1) trials on the valid cells and 0 elsewhere, as §5.1 imputes a
    null trial (amendment 2026-11-27).

    Raises
    ------
    ValueError
        If fewer than two draws are asked for, or a coordinate's null SD is zero or not finite.
    """
    if draws < 2:
        raise ValueError(f"a null's SD needs at least two draws; got {draws}")
    valid = np.asarray(valid_mask, dtype=bool)
    rng = np.random.default_rng(seed)
    rows = []
    for first in range(0, draws, _NULL_CHUNK):
        k = min(_NULL_CHUNK, draws - first)
        z = rng.standard_normal((k, *valid.shape))
        rows.append(_batch_triples(np.where(valid[None], z, 0.0)))
    triples = np.concatenate(rows)
    moments = np.stack([triples.mean(axis=0), triples.std(axis=0, ddof=1)])
    if not (np.isfinite(moments).all() and (moments[1] > 0.0).all()):
        raise ValueError(f"the window's null moments are degenerate: {moments.tolist()}")
    return moments


@dataclass(frozen=True, eq=False)
class NullTable:
    """Null moments by (egg count, seconds), for windows with every second valid.

    Such a window's null depends on its egg count and length alone, so one table of many draws
    is the per-window construction's limit as its draws grow (amendment 2026-11-27). A
    calibration whose windows are all of that kind may read it with a reason, as it may read
    fewer permutations; production draws each window's own (:data:`NULL_DRAWS`).
    """

    #: The draws each key's moments were read from.
    draws: int
    #: Each key's ``(2, 3)`` mean and SD, as :func:`null_moments` returns them.
    moments: Mapping[tuple[int, int], npt.NDArray[np.float64]]
    #: The draws a window outside the table reads of its own, as production does, seeded by
    #: :func:`window_null_seed`; ``None`` refuses such a window.
    fallback_draws: int | None = None

    # Holds arrays, so it compares by identity: a generated ``__eq__`` would raise on their
    # ambiguous truth (``tests/audit/test_numpy_dataclass_equality.py``).

    def lookup(self, window: Window) -> npt.NDArray[np.float64]:
        """Return the window's null moments: the table's, or its own draws outside the table.

        Raises
        ------
        ValueError
            If a second of the window is not valid, so its null is not the table's, and there is
            no ``fallback_draws``.
        KeyError
            If the table holds no moments for the window's egg count and length, and there is no
            ``fallback_draws``.
        """
        valid = np.asarray(window.valid_mask, dtype=bool)
        key = (len(window.egg_ids), int(window.duration_seconds))
        if valid.all() and key in self.moments:
            return self.moments[key]
        if self.fallback_draws is not None:
            return null_moments(valid, draws=self.fallback_draws, seed=window_null_seed(window))
        if not valid.all():
            raise ValueError("a null table holds windows with every second valid only")
        return self.moments[key]


def build_null_table(
    egg_counts: Sequence[int], duration_seconds: int, *, draws: int, seed: int
) -> NullTable:
    """Return a :class:`NullTable` for every-second-valid windows of these counts and length.

    Each key draws from its own stream, keyed on ``seed``, the count and the length.
    """
    return NullTable(
        draws=draws,
        moments={
            (n, duration_seconds): null_moments(
                np.ones((duration_seconds, n), dtype=bool),
                draws=draws,
                seed=np.random.SeedSequence([seed, n, duration_seconds]),
            )
            for n in sorted(set(egg_counts))
        },
    )


def standardised_triple(
    window: Window, *, draws: int = NULL_DRAWS, table: NullTable | None = None
) -> npt.NDArray[np.float64]:
    """Return a window's M_b triple read against its own null (§6.7, amendment 2026-11-27).

    The registered triple less its null mean, over its null SD, coordinate by coordinate, from
    ``draws`` draws of N(0, 1) trials on the window's valid cells at its egg count, seeded by
    :func:`window_null_seed`; or, given ``table``, from the table's moments for its key.

    The triple and its null are both read on the window's Phase-5 eggs (:func:`phase5_eggs`): an
    egg left out of M_b is not drawn in its null either (amendment 2026-12-06, sixth entry).

    Raises
    ------
    Phase5WindowLeftShortError
        If the window has fewer than two Phase-5 eggs.
    """
    eggs, _ = phase5_eggs(window)
    raw = registered_triple(eggs)
    moments = (
        table.lookup(eggs)
        if table is not None
        else null_moments(eggs.valid_mask, draws=draws, seed=window_null_seed(eggs))
    )
    return np.asarray((raw - moments[0]) / moments[1], dtype=np.float64)


def require_null_table(
    table: NullTable | None, *, context: str, exploratory_reason: str | None
) -> None:
    """Refuse a :class:`NullTable` without a reason: production draws each window's own null.

    Raises
    ------
    ProtocolViolationError
        If ``table`` is given and no reason is.
    TypeError
        If ``exploratory_reason`` is given and is not a non-blank string.
    """
    if table is None:
        return
    if exploratory_reason is None:
        raise ProtocolViolationError(
            f"{context}: §6.7 draws each window's own null (amendment 2026-11-27); a null table "
            "is a calibration's limit and needs a reason"
        )
    if not isinstance(exploratory_reason, str) or not exploratory_reason.strip():
        raise TypeError("exploratory_reason must be a non-blank string")


def require_null_draws(
    null_draws: int | None, *, context: str, exploratory_reason: str | None
) -> None:
    """Refuse fewer than §6.7's :data:`NULL_DRAWS`, or the registered triple, without a reason.

    ``None`` reads the registered triple, which is the standardised one's limit where every
    window has one egg count and every second valid: a calibration drawn so may read it, with a
    reason, as it may read fewer than B permutations.

    Raises
    ------
    ProtocolViolationError
        If ``null_draws`` is ``None`` or below :data:`NULL_DRAWS` and no reason is given.
    TypeError
        If ``exploratory_reason`` is given and is not a non-blank string.
    """
    if null_draws is not None and null_draws >= NULL_DRAWS:
        return
    if exploratory_reason is None:
        raise ProtocolViolationError(
            f"{context}: §6.7 reads each window's triple against {NULL_DRAWS} null draws "
            f"(amendment 2026-11-27); got {null_draws!r} without a reason"
        )
    if not isinstance(exploratory_reason, str) or not exploratory_reason.strip():
        raise TypeError("exploratory_reason must be a non-blank string")


def _summarise_window(
    window: Window, null_draws: int | None = NULL_DRAWS, table: NullTable | None = None
) -> _WindowSummary:
    """Build one window's primary matrix M_b and D⁽²⁾ and reduce to their summaries.

    The primary matrix is **M_b**, the per-second cross-egg correlation matrix:
    the Pearson correlation of each egg's de-meaned per-second z-increment
    series (``docs/pre_registration.md`` §6.7, as corrected by the 2026-06-24
    amendment). De-meaning removes the shared deterministic mode (the §5.1
    time-augmentation channel + cumulative drift) that pegs the level-1
    *signature* Gram's spectrum at ``λ_max ≈ N``, so M_b's spectral summaries
    track the inter-egg correlation. ``D⁽²⁾`` (the exploratory nonlinear /
    Outcome-8 locus) is unchanged.

    Both are read on the window's Phase-5 eggs (:func:`phase5_eggs`; amendment 2026-12-06, sixth
    entry), and the summary counts the eggs left out.

    Raises
    ------
    Phase5WindowLeftShortError
        If the window has fewer than two Phase-5 eggs.
    """
    eggs, left_out = phase5_eggs(window)
    m_b = correlation_matrix(z_score(eggs.trial_sums).T)
    if table is not None:
        triple = standardised_triple(eggs, table=table)
    elif null_draws is None:
        triple = np.asarray(matrix_summary_triple(m_b), dtype=np.float64)
    else:
        triple = standardised_triple(eggs, draws=null_draws)
    d2, d2_left_out = _second_moment(eggs)
    return _WindowSummary(
        primary_triple=triple,
        inverse_participation=leading_eigenvector_participation(m_b),
        second_moment_offdiag=d2,
        second_moment_pairs_left_out=d2_left_out,
        phase5_egg_ids=eggs.egg_ids,
        eggs_left_out=len(left_out),
    )


def _baselines_off_event_set(
    event_windows: Sequence[Window],
    baseline_windows: Sequence[Window],
    baseline_events: Sequence[int],
) -> int:
    """Return how many baselines' active eggs are not their own event's (§6.7's exact set).

    Raises
    ------
    ValueError
        If ``baseline_events`` does not name one event, in range, for each baseline, or leaves an
        event with no baseline.
    """
    owners = [int(k) for k in baseline_events]
    if len(owners) != len(baseline_windows):
        raise ValueError(
            f"baseline_events names {len(owners)} events for {len(baseline_windows)} baselines"
        )
    if any(not 0 <= k < len(event_windows) for k in owners):
        raise ValueError("baseline_events names an event outside event_windows")
    if set(owners) != set(range(len(event_windows))):
        raise ValueError("an event has no baseline: §4.5 excludes it from the contrast")
    return sum(
        b.egg_ids != event_windows[k].egg_ids for b, k in zip(baseline_windows, owners, strict=True)
    )


def _active_egg_counts(
    event_windows: Sequence[Window],
    baseline_windows: Sequence[Window],
) -> tuple[int, ...]:
    """Return the distinct active-egg counts across both arms, ascending.

    Length 1 is §6.7's cancelled-N-dependence condition. Both arms are pooled
    deliberately: heterogeneity *within* one arm contaminates the contrast exactly as
    heterogeneity *between* them does, because every window contributes one triple to
    one sample regardless of which arm it came from.
    """
    return tuple(sorted({len(w.egg_ids) for w in (*event_windows, *baseline_windows)}))


def _standardise_pooled(
    event: npt.NDArray[np.float64],
    baseline: npt.NDArray[np.float64],
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """Coordinate-standardise on the pooled sample (permutation-invariant).

    The mean/std are computed on the concatenation of the two samples, which
    is invariant under the pooled-permutation procedure, so standardisation
    does not affect permutation validity (the same argument as the
    median-heuristic invariance in ``gcpsig.mmd.kernels``).

    **Zero-variance coordinates pass through unscaled** (``std → 1.0``). Until
    2026-09-08 that sentence existed only in the *copy* of this function in
    ``alternatives/timing_archive.py`` — the definition carried the permutation-validity
    argument and the copy carried the degenerate-input policy, so neither statement of
    "the pooled coordinate standardisation" was complete. Two consumers reach this
    behaviour by different routes: ``controls/runners/event_set_calibration.py``
    **imports** this function, while ``alternatives/timing_archive.py`` **copies** it, so
    a change here reaches one and not the other. The bodies are byte-identical as of
    2026-09-08 and nothing enforces that.
    """
    pooled = np.vstack([event, baseline])
    mean = pooled.mean(axis=0)
    std = pooled.std(axis=0)
    std = np.where(std > 0.0, std, 1.0)
    return (event - mean) / std, (baseline - mean) / std


def _child_seeds(seed: int | None, n: int) -> list[int]:
    """Derive ``n`` independent, reproducible integer seeds."""
    base = RNG_SEED if seed is None else seed
    children = np.random.SeedSequence(base).spawn(n)
    return [int(child.generate_state(1, dtype=np.uint64)[0]) for child in children]


def _rbf_statistic(
    X: npt.NDArray[np.float64],
    Y: npt.NDArray[np.float64],
) -> float:
    """RBF MMD² with median-heuristic σ (recomputed per call, pool-invariant)."""
    return rbf_mmd_squared(X, Y, sigma=None)


def _rbf_pooled_gram(
    X: npt.NDArray[np.float64], Y: npt.NDArray[np.float64]
) -> npt.NDArray[np.float64]:
    """Return the RBF Gram of ``Z = X ∪ Y`` at the median-heuristic σ, the pooled sample's.

    What :func:`_rbf_statistic` builds on every draw, built once (``gram_permutation_test``):
    σ is the same under any partition of the pool, and every entry is to the last places, bit
    for bit on the kernels where an entry depends only on its pair of rows
    (``docs/optimization_ledger.md``, row 23, ≤ULP).
    """
    pooled = np.vstack([X, Y])
    return rbf_gram(pooled, pooled, median_heuristic_sigma(X, Y))


def _linear_pooled_gram(
    X: npt.NDArray[np.float64], Y: npt.NDArray[np.float64]
) -> npt.NDArray[np.float64]:
    """Return the linear Gram of ``Z = X ∪ Y``: what ``linear_mmd_squared`` builds each draw."""
    pooled = np.vstack([X, Y])
    return linear_gram(pooled, pooled)


def _scalar_mmd(
    event_col: npt.NDArray[np.float64],
    baseline_col: npt.NDArray[np.float64],
    B: int,
    seed: int,
) -> PermutationResult:
    """Linear-kernel univariate two-sample MMD on a scalar feature column."""
    return gram_permutation_test(event_col, baseline_col, _linear_pooled_gram, B, seed=seed)


@dataclass(frozen=True, eq=False)
class _Inputs:
    """What :func:`run_phase5`'s guards admit and its summaries read, before any test."""

    event_summaries: list[_WindowSummary]
    baseline_summaries: list[_WindowSummary]
    event_triples: npt.NDArray[np.float64]
    baseline_triples: npt.NDArray[np.float64]
    n_event: int
    n_baseline: int
    active_egg_counts: tuple[int, ...]
    off_event_set: int | None
    null_draws: int | None
    #: The windows read, after the windows left with fewer than two Phase-5 eggs are left out.
    event_windows: tuple[Window, ...] = ()
    baseline_windows: tuple[Window, ...] = ()
    #: What was left out, by index in the windows given (:class:`Phase5Result`'s fields).
    event_windows_left_out: tuple[int, ...] = ()
    baseline_windows_left_out: tuple[int, ...] = ()
    events_without_baseline: tuple[int, ...] = ()


@dataclass(frozen=True)
class KeptWindows:
    """The windows a reading keeps once its short windows are left out, and what it left out.

    Each is an index into the windows given: the kept events and baselines in their order, each
    kept baseline's event as its index among the kept events (``None`` where the windows were not
    tied to events), and :class:`Phase5Result`'s three accounts of what was left out.
    """

    events: tuple[int, ...]
    baselines: tuple[int, ...]
    #: Each kept baseline's event, as its index among the kept events.
    owners: tuple[int, ...] | None
    event_windows_left_out: tuple[int, ...]
    baseline_windows_left_out: tuple[int, ...]
    events_without_baseline: tuple[int, ...]


def kept_windows(
    event_windows: Sequence[Window],
    baseline_windows: Sequence[Window],
    baseline_events: Sequence[int] | None,
    short_windows: ShortWindows | ShortWindowRule,
    *,
    short_of: Callable[[Window], ValueError | None] | None = None,
) -> KeptWindows:
    """Apply §6.7's rule for a window left with fewer than two Phase-5 eggs (:data:`ShortWindows`).

    ``short_of`` returns a window's refusal where it is left too short, ``None`` where it is not:
    :func:`left_short` by default, §6.7's eggs; §7.8-A1 passes its own, the eggs its lag-augmented
    matrix leaves out (:func:`gcpsig.network.lagged.lagged_left_short`; amendment 2026-12-06,
    eighth entry), and the rule is the same.

    ``"refuse"`` raises at the first such window, the events' first and then the baselines', the
    order the summaries were read in before amendment 2026-12-06 (eighth entry). ``"leave_out"``
    leaves each out: an event window takes its event out, its baselines with it; a baseline window
    takes that baseline out; and an event whose window is read but every one of whose baselines is
    left out leaves under §4.5's rule for an event with no baseline. Without ``baseline_events``
    the windows are not tied to events, and each short window leaves its own side alone. A rule
    read window by window (:data:`ShortWindowRule`, §8's arms') decides each short window so: it is
    asked only of a window left short, in that order, and refuses at the first it refuses.

    Raises
    ------
    Phase5WindowLeftShortError
        Under ``"refuse"``, at the first short window; under a rule, at the first it refuses.
    ValueError
        If ``short_windows`` is neither rule nor a rule read window by window.
    """
    rule = short_rule(short_windows)
    short_of = left_short if short_of is None else short_of
    short_events: list[int] = []
    short_baselines: list[int] = []
    for side, windows in ((short_events, event_windows), (short_baselines, baseline_windows)):
        for k, window in enumerate(windows):
            short = short_of(window)
            if short is None:
                continue
            if rule(window) == "refuse":
                raise short
            side.append(k)
    out_events, out_baselines = set(short_events), set(short_baselines)
    if baseline_events is None:
        return KeptWindows(
            events=tuple(k for k in range(len(event_windows)) if k not in out_events),
            baselines=tuple(j for j in range(len(baseline_windows)) if j not in out_baselines),
            owners=None,
            event_windows_left_out=tuple(short_events),
            baseline_windows_left_out=tuple(short_baselines),
            events_without_baseline=(),
        )
    owners = [int(k) for k in baseline_events]
    baselines = [
        j
        for j in range(len(baseline_windows))
        if j not in out_baselines and owners[j] not in out_events
    ]
    held = {owners[j] for j in baselines}
    without = tuple(k for k in range(len(event_windows)) if k not in out_events and k not in held)
    events = tuple(k for k in range(len(event_windows)) if k in held)
    index = {k: i for i, k in enumerate(events)}
    return KeptWindows(
        events=events,
        baselines=tuple(baselines),
        owners=tuple(index[owners[j]] for j in baselines),
        event_windows_left_out=tuple(short_events),
        baseline_windows_left_out=tuple(short_baselines),
        events_without_baseline=without,
    )


def _read_inputs(
    event_windows: Sequence[Window],
    baseline_windows: Sequence[Window],
    *,
    B: int,
    exploratory_reason: str | None,
    active_set_shortfall_reason: str | None,
    null_draws: int | None,
    baseline_events: Sequence[int] | None,
    null_table: NullTable | None,
    short_windows: ShortWindows | ShortWindowRule,
) -> _Inputs:
    """Apply :func:`run_phase5`'s guards and read its windows' summaries and triples.

    Shared by :func:`run_phase5` and :func:`phase5_joint_headline`, so the joint headline read
    alone passes the same guards on the same windows. Raises as :func:`run_phase5` does.

    The guards read the windows as given, the match's; the summaries read the windows kept once
    those left with fewer than two Phase-5 eggs are left out or refused (:func:`kept_windows`).
    With none left out, every window is read, in the same order, so the reading is unchanged.
    """
    if isinstance(exploratory_reason, str) and not exploratory_reason.strip():
        # `require_prereg_permutations` checks `isinstance(..., str)` and returns, so `""`
        # walks through the guard that rejects `True` — and this is the sole §6.7 verdict
        # entry point, so a blank reason runs a reported verdict at B = 50. Checked here
        # because this function already refuses a blank `active_set_shortfall_reason`, and
        # an entry point that validates one of its two reason parameters is the defect.
        # The CANONICAL fix is at `mmd.permutation.require_prereg_permutations`, which would
        # close the same hole at all ten call sites; when that lands, this becomes redundant.
        raise ValueError(
            "exploratory_reason must be a non-blank reason; got "
            f"{exploratory_reason!r}. Pass a reason, never a placeholder."
        )
    require_prereg_permutations(
        B,
        context="Phase 5 — cross-egg network-correlation verdict (§6.7)",
        exploratory_reason=exploratory_reason,
    )
    if B < 1:
        raise ValueError(f"B must be ≥ 1; got B={B}")
    n_event = len(event_windows)
    n_baseline = len(baseline_windows)
    if n_event < 2 or n_baseline < 2:
        # The unbiased MMD² needs two windows a side: the reading has no contrast (§6.7, amendment
        # 2026-12-07, second entry). A ValueError still, as it was.
        raise Phase5ReadingNotRunError(n_event, n_baseline, given=True)

    if active_set_shortfall_reason is not None:
        if not isinstance(active_set_shortfall_reason, str):
            raise TypeError(
                "active_set_shortfall_reason must be a reason string or None; got "
                f"{type(active_set_shortfall_reason).__name__}"
            )
        if not active_set_shortfall_reason.strip():
            # `""` is the canonical placeholder: exactly as cheap to type as `True`, which
            # the TypeError above rejects, and it then makes `active_set_shortfall` FALSY —
            # reinstating the false disclosure the unconditional echo just removed.
            raise ValueError(
                "active_set_shortfall_reason must be a non-blank reason; got "
                f"{active_set_shortfall_reason!r}. Pass a reason, never a placeholder."
            )
    active_egg_counts = _active_egg_counts(event_windows, baseline_windows)
    off_event_set = (
        None
        if baseline_events is None
        else _baselines_off_event_set(event_windows, baseline_windows, baseline_events)
    )
    if off_event_set and active_set_shortfall_reason is None:
        raise ProtocolViolationError(
            f"Phase 5 (§6.7): {off_event_set} baseline windows' active eggs are not their own "
            "event's. §6.7 prefers an exact active-egg-set match and requires its shortfall "
            "flag where an event falls back to the §4.5 ±2 count criterion — pass "
            "active_set_shortfall_reason to declare that fallback."
        )
    if (
        baseline_events is None
        and len(active_egg_counts) > 1
        and active_set_shortfall_reason is None
    ):
        raise ProtocolViolationError(
            "Phase 5 (§6.7) was handed windows carrying "
            f"{len(active_egg_counts)} different active-egg counts {active_egg_counts}. "
            "The spectral-radius and participation-ratio summaries are near-deterministic "
            "in N, so this contrast reports composition, not correlation. §6.7 prefers an "
            "exact active-egg-set match for exactly this reason and requires its shortfall "
            "flag when falling back to the §4.5 ±2 count criterion — pass "
            "active_set_shortfall_reason to declare that fallback."
        )

    if null_table is None:
        require_null_draws(
            null_draws,
            context="Phase 5 — cross-egg network-correlation verdict (§6.7)",
            exploratory_reason=exploratory_reason,
        )
    else:
        require_null_table(
            null_table,
            context="Phase 5 — cross-egg network-correlation verdict (§6.7)",
            exploratory_reason=exploratory_reason,
        )
        null_draws = null_table.draws
    # §6.7: a window left with fewer than two Phase-5 eggs has no M_b. The primary reading leaves
    # it out of the contrast; an arm refuses (amendment 2026-12-06, sixth and eighth entries).
    kept = kept_windows(event_windows, baseline_windows, baseline_events, short_windows)
    events = tuple(event_windows[k] for k in kept.events)
    baselines = tuple(baseline_windows[j] for j in kept.baselines)
    if len(events) < 2 or len(baselines) < 2:
        # §6.7: a reading left by these rules with fewer than two windows a side is recorded not
        # run (amendment 2026-12-07, second entry); the archive driver records it so.
        raise Phase5ReadingNotRunError(
            len(events),
            len(baselines),
            False,
            kept.event_windows_left_out,
            kept.baseline_windows_left_out,
            kept.events_without_baseline,
        )
    event_summaries = [_summarise_window(w, null_draws, null_table) for w in events]
    baseline_summaries = [_summarise_window(w, null_draws, null_table) for w in baselines]

    event_triples = np.vstack([s.primary_triple for s in event_summaries])  # (n_event, 3)
    baseline_triples = np.vstack([s.primary_triple for s in baseline_summaries])
    # What is recorded counts the Phase-5 eggs each window's matrices read, so a departure §6.7's
    # leaving out makes is declared beside the match's (amendment 2026-12-06, sixth entry); the
    # guard above reads the match's, the active eggs.
    if kept.owners is not None:
        off_event_set = sum(
            b.phase5_egg_ids != event_summaries[k].phase5_egg_ids
            for b, k in zip(baseline_summaries, kept.owners, strict=True)
        )
    return _Inputs(
        event_summaries=event_summaries,
        baseline_summaries=baseline_summaries,
        event_triples=event_triples,
        baseline_triples=baseline_triples,
        n_event=len(events),
        n_baseline=len(baselines),
        active_egg_counts=active_egg_counts,
        off_event_set=off_event_set,
        null_draws=null_draws,
        event_windows=events,
        baseline_windows=baselines,
        event_windows_left_out=kept.event_windows_left_out,
        baseline_windows_left_out=kept.baseline_windows_left_out,
        events_without_baseline=kept.events_without_baseline,
    )


def run_phase5(
    event_windows: Sequence[Window],
    baseline_windows: Sequence[Window],
    *,
    depth: int = PHASE5_DEPTH,
    B: int,
    seed: int | None = None,
    exploratory_reason: str | None = None,
    active_set_shortfall_reason: str | None = None,
    null_draws: int | None = NULL_DRAWS,
    baseline_events: Sequence[int] | None = None,
    null_table: NullTable | None = None,
    bootstrap_resamples: int | None = None,
    bootstrap_seed: int | None = None,
    short_windows: ShortWindows | ShortWindowRule = "leave_out",
) -> Phase5Result:
    """Run the §6.7 cross-egg network-correlation analysis.

    Parameters
    ----------
    event_windows, baseline_windows
        Matched event and baseline :class:`gcpsig.paths.window.Window` objects
        (e.g. built in-memory or via :func:`gcpsig.paths.window.build_window`).
        At least two windows are required on each side (the unbiased MMD² needs
        ``n, m ≥ 2``); each window needs at least two active eggs. **That bound is
        the estimator's, not the test's**, and the two differ: the permutation null
        has only ``C(n+m, n)`` distinct label assignments, and for ``n = m`` the
        unbiased MMD² is **invariant under swapping the two samples** — the
        within-sample terms exchange and the cross term is unchanged — so every
        partition ties with its own complement. ``#{T_perm ≥ T_obs}`` therefore has
        a floor of **2**, not 1, and the smallest attainable p-value is
        ``2/C(2n, n)``:

        ==========  ===============  ==================
        ``n = m``   assignments      attainable floor
        ==========  ===============  ==================
        2           6                ``2/6 = 0.333``
        3           20               ``2/20 = 0.100``
        4           70               ``2/70 = 0.029``
        ==========  ===============  ==================

        So α = 0.05 is unreachable for *any* B and any data at **both** ``n = m = 2``
        and ``n = m = 3``; ``n = m = 4`` is the smallest honest geometry. Verified by
        exact enumeration and against ``B = 10,000`` on
        ``InterEggCorrelationGenerator(rho=0.95)``, the strongest §6.8 effect, which
        returns ``joint = 0.336`` at ``n = m = 2`` — that is the floor ``2/6``, not
        an effect that failed to reach α. (This paragraph said ``1/6`` until
        2026-09-08 while quoting ``0.336`` two sentences later; the measurement had
        been contradicting the arithmetic in place.) No minimum is enforced here
        because §6.7 fixes none and picking one is a pre-registration matter; both
        production callers pass counts in the tens to hundreds.
    depth
        Retained for call-site compatibility; **ignored** — the M_b primary and
        D⁽²⁾ are level-free (no signature levels). Echoed to
        :attr:`Phase5Result.depth`.
    B
        Permutation count. Production uses ``10_000`` (§6.7 / Appendix A);
        tests may use ``1_000``.
    seed
        Base seed. ``None`` derives from :data:`gcpsig.config.RNG_SEED`. Five child
        streams are spawned — one per *reported quantity*, not one per
        ``permutation_test`` call, of which there are nine. Each summary's linear
        headline and RBF robustness arm share a stream, and so do
        ``joint_headline`` and ``joint_robustness``: a headline and its own
        robustness companion are then calibrated against the **identical** B
        relabelings, so a difference between them is attributable to the kernel
        rather than to different draws. That is the same argument
        ``docs/optimization_ledger.md`` row 15 makes for the §15 sweep sharing one
        null ensemble across reducers. Deterministic given the seed either way.
    exploratory_reason
        Non-``None`` marks the call as deliberately below the pre-registered
        ``B_PREREG`` floor — calibration runs and unit tests. Pass a reason,
        never a placeholder; see
        :func:`gcpsig.mmd.permutation.require_prereg_permutations`.
    active_set_shortfall_reason
        §6.7's **shortfall flag**. Non-``None`` declares that no exact
        active-egg-set match was available and the §4.5 ±2 count fallback was
        taken, permitting a contrast whose windows carry different ``N``.
        Required — and a reason string rather than a boolean, for the reason
        :func:`gcpsig.mmd.permutation.require_prereg_permutations` gives — because
        the spectral-radius and participation-ratio summaries are near-deterministic
        in ``N``, so an undeclared count mismatch reports a rejection that is an
        artefact of composition. Echoed verbatim to
        :attr:`Phase5Result.active_set_shortfall` whether or not the counts turn out
        to differ — the declaration records that no exact-set match was available,
        which is §6.7's criterion and is not recoverable from the counts.

    null_draws
        The null draws each window's M_b triple is read against (§6.7, amendment 2026-11-27):
        :data:`NULL_DRAWS` by default. ``None`` reads the registered triple, the standardised
        one's limit where every window has one egg count and every second valid; it, and fewer
        draws, need ``exploratory_reason`` (:func:`require_null_draws`).
    baseline_events
        For each baseline window, the index in ``event_windows`` of the event it was matched to.
        Given, the shortfall flag is read as §6.7 states it, event by event: a baseline whose
        active eggs are not its own event's needs ``active_set_shortfall_reason``, and events
        may carry different counts from each other without one, since each is contrasted with
        its own exact-set baselines (``docs/preregistration_design_notes.md`` 2026-06-14,
        def-4). Not given, any two windows of different counts need it, the reading of the
        calibrations, whose windows have one count. An archive's events never have one count,
        so a run on one gives it; the count is recorded as
        :attr:`Phase5Result.baselines_off_event_set`.
    null_table
        A :class:`NullTable` the windows' null moments are read from in place of each window's
        own draws: a calibration's limit for windows with every second valid, which needs
        ``exploratory_reason`` (:func:`require_null_table`). The result records its draws.
    bootstrap_resamples, bootstrap_seed
        Given, the joint headline's event-bootstrap 95% interval is computed on the same
        standardised triples at the observed test's own median-heuristic bandwidth
        (:func:`gcpsig.mmd.bootstrap.rbf_event_bootstrap_interval`), which §7.1 reads at p ≥ 0.20
        to separate a clean null from tension. A real run passes Appendix A's 10,000.
    short_windows
        What a window left with fewer than two Phase-5 eggs does (:data:`ShortWindows`). The
        default is the primary reading's (§6.7, amendment 2026-12-06, eighth entry): it is left
        out of the contrast, an event window taking its event and that event's baselines out, a
        baseline window that baseline, and an event every one of whose baselines is left out
        leaving under §4.5's rule for an event with no baseline; each is reported
        (:attr:`Phase5Result.event_windows_left_out`, ``baseline_windows_left_out``,
        ``events_without_baseline``). ``"refuse"`` raises :class:`Phase5WindowLeftShortError`. A
        rule read window by window (:data:`ShortWindowRule`) decides each short window, as §8's
        arms read them: refused where the arm's removal made it short, left out as the primary
        leaves it where it was already short (the owner's decision of 2026-12-08, item 27 (a)).

    Returns
    -------
    Phase5Result
        The three per-summary M_b tests, the joint triple test, the D⁽²⁾
        second-moment test, the 1/IPR diagnostic, and run metadata.

    Raises
    ------
    ValueError
        If ``B < 1``. (D⁽²⁾'s contrast keeping fewer than two windows a side is not an error:
        D⁽²⁾ is recorded not run, :attr:`SecondMomentTest.not_run`, amendment 2026-12-06, eighth
        entry.)
    Phase5ReadingNotRunError
        A :class:`ValueError`: if either side has fewer than two windows, or fewer than two a side
        are kept once the windows with fewer than two Phase-5 eggs are left out. The reading has no
        contrast; the archive driver records it not run (amendment 2026-12-07, second entry).
    Phase5WindowLeftShortError
        A :class:`ValueError`, under ``short_windows="refuse"``, or a rule that refuses it, only:
        if a window has fewer than two Phase-5 eggs once the eggs whose series has zero variance
        are left out (:func:`phase5_eggs`, amendment 2026-12-06, sixth entry), so it has no M_b.
    ProtocolViolationError
        If ``B`` is below the pre-registered floor and no ``exploratory_reason``
        was given. §6.7 specifies "the same MMD framework (B = 10,000
        permutations)"; until 2026-08-27 that was documented here and enforced
        nowhere, so a production Phase-5 run at ``B = 200`` would have been
        accepted while flooring its achievable p-value at ``1/201``.

        Also if the windows carry more than one active-egg count and no
        ``active_set_shortfall_reason`` was given. §6.7 prefers an exact
        active-egg-set match precisely because it "cancels the N-dependence of the
        spectral-radius and participation-ratio summaries in the event-vs-baseline
        contrast", and until 2026-09-08 that too was documented and enforced
        nowhere: ``run_phase5`` never read :attr:`Window.egg_ids` at all, so it
        could neither prefer an exact set nor raise the shortfall flag. Measured on
        pure null-vs-null windows at ``B = 1000``, a count mismatch that is **legal
        under §4.5 criterion 3** (``|N_ev − N_bl| ≤ 2``) drives the joint headline
        and the participation-ratio p to their floor ``1/(B+1)`` on data with no
        effect in it — PR is ``5.906 ± 0.034`` at ``N = 6`` against ``7.805 ±
        0.059`` at ``N = 8``, a ~32σ separation — against ``p = 0.906`` for the same
        construction at matched ``N``. Egg *identity* is not load-bearing here and
        is deliberately not checked: the same contrast with disjoint egg ids at
        equal ``N`` returns a bit-identical p-value, because this function reads
        the ids only to count them.
        With ``baseline_events``, if a baseline's active eggs are not its own event's and no
        ``active_set_shortfall_reason`` was given.
    TypeError
        If ``active_set_shortfall_reason`` is neither ``None`` nor a string — the
        opt-out is a *reason*, and a stray ``True`` would reinstate the boolean flag
        the design avoids.
    ValueError
        Also if ``baseline_events`` does not name one event, in range, for each baseline, or
        leaves an event with no baseline: §4.5 excludes an event with none from the contrast.
    """
    inputs = _read_inputs(
        event_windows,
        baseline_windows,
        B=B,
        exploratory_reason=exploratory_reason,
        active_set_shortfall_reason=active_set_shortfall_reason,
        null_draws=null_draws,
        baseline_events=baseline_events,
        null_table=null_table,
        short_windows=short_windows,
    )
    event_summaries, baseline_summaries = inputs.event_summaries, inputs.baseline_summaries
    event_triples, baseline_triples = inputs.event_triples, inputs.baseline_triples
    n_event, n_baseline = inputs.n_event, inputs.n_baseline
    active_egg_counts, off_event_set = inputs.active_egg_counts, inputs.off_event_set
    null_draws = inputs.null_draws

    # One child seed per reported quantity — 3 per-summary tests + joint + D⁽²⁾ — NOT one
    # per permutation_test call: nine calls run on these five streams, because each headline
    # shares its stream with its own robustness companion (see `seed` in the docstring).
    seeds = _child_seeds(seed, 5)

    # --- three per-summary tests on M_b (linear headline, RBF robustness) ---
    summary_tests: list[SummaryTest] = []
    for col, name in enumerate(SUMMARY_NAMES):
        event_col = event_triples[:, col : col + 1]
        baseline_col = baseline_triples[:, col : col + 1]
        summary_tests.append(
            SummaryTest(
                name=name,
                event_mean=float(event_col.mean()),
                baseline_mean=float(baseline_col.mean()),
                headline=_scalar_mmd(event_col, baseline_col, B, seeds[col]),
                robustness=gram_permutation_test(
                    event_col, baseline_col, _rbf_pooled_gram, B, seed=seeds[col]
                ),
            )
        )

    # --- joint triple test on coordinate-standardised M_b triples ---
    event_std, baseline_std = _standardise_pooled(event_triples, baseline_triples)
    joint_headline = gram_permutation_test(
        event_std, baseline_std, _rbf_pooled_gram, B, seed=seeds[3]
    )
    joint_interval = None
    if bootstrap_resamples is not None:
        if bootstrap_seed is None:
            raise ValueError("a bootstrap interval needs its seed")
        joint_interval = rbf_event_bootstrap_interval(
            event_std,
            baseline_std,
            sigma=median_heuristic_sigma(event_std, baseline_std),
            n_boot=bootstrap_resamples,
            seed=bootstrap_seed,
        )
    joint_robustness = gram_permutation_test(
        event_std, baseline_std, _linear_pooled_gram, B, seed=seeds[3]
    )

    # --- exploratory D⁽²⁾ second-moment test (the (iv) / Outcome-8 nonlinear target) ---
    # The raw-K⁽ⁿ⁾ per-level decomposition is retired (amendment 2026-06-24): the §6.8
    # def-2 gate found the higher signature levels magnitude-dominated and non-relational.
    # A window where no pair has a value has no D⁽²⁾: it is left out of this contrast, and the
    # number left out is counted (§6.7, amendment 2026-12-06, sixth entry).
    event_valued = [s.second_moment_offdiag for s in event_summaries]
    baseline_valued = [s.second_moment_offdiag for s in baseline_summaries]
    event_d2 = np.array([[v] for v in event_valued if v is not None])  # (n_event valued, 1)
    baseline_d2 = np.array([[v] for v in baseline_valued if v is not None])
    # Where fewer than two windows on a side have a D⁽²⁾ its MMD² is undefined: D⁽²⁾ is recorded
    # not run, decides nothing, and the confirmatory tests read as if it were absent (§6.7,
    # amendment 2026-12-06, eighth entry). Its seed is spawned with the others, so no stream moves.
    ran = len(event_d2) >= 2 and len(baseline_d2) >= 2
    second_moment = SecondMomentTest(
        event_mean=float(event_d2.mean()) if ran else None,
        baseline_mean=float(baseline_d2.mean()) if ran else None,
        result=_scalar_mmd(event_d2, baseline_d2, B, seeds[4]) if ran else None,
        event_pairs_left_out=tuple(s.second_moment_pairs_left_out for s in event_summaries),
        baseline_pairs_left_out=tuple(s.second_moment_pairs_left_out for s in baseline_summaries),
        event_windows_left_out=n_event - len(event_d2),
        baseline_windows_left_out=n_baseline - len(baseline_d2),
        not_run=None
        if ran
        else (
            f"fewer than two windows on a side of D⁽²⁾'s contrast have a D⁽²⁾: {len(event_d2)} "
            f"event and {len(baseline_d2)} baseline windows of {n_event} and {n_baseline} (§6.7, "
            "amendment 2026-12-06, eighth entry)"
        ),
    )

    diagnostics = Phase5Diagnostics(
        event_inverse_participation=float(
            np.mean([s.inverse_participation for s in event_summaries])
        ),
        baseline_inverse_participation=float(
            np.mean([s.inverse_participation for s in baseline_summaries])
        ),
    )

    return Phase5Result(
        offdiagonal_mean=summary_tests[0],
        spectral_radius=summary_tests[1],
        participation_ratio=summary_tests[2],
        joint_headline=joint_headline,
        joint_robustness=joint_robustness,
        second_moment=second_moment,
        diagnostics=diagnostics,
        depth=depth,
        B=B,
        n_event_windows=n_event,
        n_baseline_windows=n_baseline,
        active_egg_counts=active_egg_counts,
        event_coverage=float(np.mean([w.coverage for w in inputs.event_windows])),
        baseline_coverage=float(np.mean([w.coverage for w in inputs.baseline_windows])),
        active_set_shortfall=active_set_shortfall_reason,
        null_draws=null_draws,
        baselines_off_event_set=off_event_set,
        joint_interval=joint_interval,
        event_eggs_left_out=tuple(s.eggs_left_out for s in event_summaries),
        baseline_eggs_left_out=tuple(s.eggs_left_out for s in baseline_summaries),
        event_windows_left_out=inputs.event_windows_left_out,
        baseline_windows_left_out=inputs.baseline_windows_left_out,
        events_without_baseline=inputs.events_without_baseline,
    )


def phase5_joint_headline(
    event_windows: Sequence[Window],
    baseline_windows: Sequence[Window],
    *,
    B: int,
    seed: int | None = None,
    exploratory_reason: str | None = None,
    active_set_shortfall_reason: str | None = None,
    null_draws: int | None = NULL_DRAWS,
    baseline_events: Sequence[int] | None = None,
    null_table: NullTable | None = None,
    short_windows: ShortWindows | ShortWindowRule = "leave_out",
) -> PermutationResult:
    """Return Phase 5's joint headline alone, as :func:`run_phase5` reports it.

    The same windows, guards, seed and draws as :func:`run_phase5`'s ``joint_headline``.

    For a calibration that reads only the joint headline's p, as §6.9.9's validation reads
    Phase 5's (amendment 2026-12-03, second entry), so the other eight tests are not run.

    Raises
    ------
    ProtocolViolationError, TypeError, ValueError
        As :func:`run_phase5`.
    """
    inputs = _read_inputs(
        event_windows,
        baseline_windows,
        B=B,
        exploratory_reason=exploratory_reason,
        active_set_shortfall_reason=active_set_shortfall_reason,
        null_draws=null_draws,
        baseline_events=baseline_events,
        null_table=null_table,
        short_windows=short_windows,
    )
    seeds = _child_seeds(seed, 5)
    event_std, baseline_std = _standardise_pooled(inputs.event_triples, inputs.baseline_triples)
    return gram_permutation_test(event_std, baseline_std, _rbf_pooled_gram, B, seed=seeds[3])
