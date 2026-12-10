"""§6.9.4 Timing/archive-integrity test (data-handling confound).

Asks whether the archive's own data-quality artefacts track the event windows —
i.e. whether an apparent signal could be a data-handling artefact (the trigger
coordinate for Outcome 10) rather than RNG physics. It targets XOR channel (a)
(post-XOR data-handling), the only §6.9 test on that channel.

**The 3-vector** (per window, from the archive's integrity layer; the only
data-handling signals second-resolution data admits — no sub-second timing):
missing-trial rate (dropout), out-of-bound rate (corruption), active-set churn
(roster instability). See :func:`data_handling_feature`.

**Statistic.** Joint MMD on the 3-vector distribution, event vs matched-baseline
windows: **linear kernel headline, RBF robustness**, ``B`` permutations. The
linear kernel is headline here — the *inverse* of Phase 5's joint, and
deliberately so: archive artefacts rise *directionally* during events (more
missingness / flags / churn, same direction), so the effect lives in the mean
triple and a mean-distance (linear) kernel is the most powerful match, whereas
Phase 5 went RBF-primary precisely because Outcome 8's sign-balanced coupling
cancels in the mean. The 3-vector is coordinate-standardised on the pooled
sample before the joint MMD (a recorded judgment call — the spec is silent;
without it the linear/RBF statistic is dominated by whichever coordinate has the
largest raw variance, almost always missingness, and the other two contribute
nothing; pooled standardisation is permutation-invariant so it does not break
the null). Per-metric univariate MMDs are the breakdown.

**Out-of-bound rare-event diagnostic.** Out-of-bound flags are sparse, so their
*rate* is noisy but their *count ratio* is interpretable. The total event-vs-
baseline out-of-bound count is reported separately as a Poisson rate ratio with
CI, **outside** the continuous MMD (so one sparse coordinate does not destabilise
the joint).

**Scope — verdict vs Outcome 10.** A §6.9.4 rejection is a standalone reportable
finding ("archive-integrity metrics differ event-vs-baseline; the archive layer
is *not* clean"), meaningful regardless of the rest of the battery because it
conditions how every other result is read. But the *named* Outcome 10 ("the
signal is archive-handling") is a §7.7 rule-1 **conjunction** — §6.9.4 consistent
AND §6.9.1 ∧ §6.9.2 ∧ §6.9.3 all not-supported — so §6.9.4 is the trigger
coordinate, not sufficient. This module emits the verdict-as-input; it does not
select Outcome 10 (that is §7.7's rule 1, :func:`gcpsig.alternatives.attribution.attribute`). Outcome
10 stayed in the aggregator's ``_NOT_YET_IMPLEMENTABLE_OUTCOMES`` with a refined reason until
2026-12-06, when §9.4's battery verdict reached the lock-in gate and 10 left the table: no row of
§10 names it.

This is a §6.9 **battery** test, not a §6.8 **lock-in control**: it populates a
confound outcome rather than gating signal outcomes, so it lives under
``alternatives/`` and does not enter the aggregator's demotion sets — only its
provenance is audited.

References
----------
- ``docs/pre_registration.md`` §6.9.4, §9.4 (per-test power), §7.7 (rule 1),
  §7.4 (Outcome 10).
- Amendment 2026-12-09, tenth entry (decided that night; ``docs/drafts/amendments_2026-12-09_D.md``,
  branch ``s1-amend-drafts-final``): §6.9.4's Reporting adds the share of eggs silent through a
  window (:class:`SilentCounts`). The third entry, decided as drafted the same day: the period
  route's rate-ratio bootstrap resamples blocks (:func:`out_of_bound_rate_ratio`, ``paired``).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.mmd import (
    B_PREREG,
    linear_mmd_squared,
    permutation_test,
    rbf_mmd_squared,
    require_prereg_permutations,
)
from gcpsig.paths.window import Window

#: Verdict identifier for the §6.9.4 battery test.
CONTROL_ID: Final[str] = "§6.9.4"

#: §6.9.4 standardises the 3-vector before the MMD: the three metrics are a rate, a
#: rate and a ratio, on wholly different scales, so an unstandardised linear kernel is
#: dominated by whichever happens to be largest. Unconditional — a named constant so the
#: diagnostics echo reports what the code does rather than a separately-typed ``True``.
STANDARDISED: Final[bool] = True

#: Per-test decision threshold (§6.9.4 / §7.7: per-test α = 0.05).
DEFAULT_ALPHA: Final[float] = 0.05

#: Names of the 3-vector coordinates, in order.
METRIC_NAMES: Final[tuple[str, str, str]] = (
    "missing_trial_rate",
    "out_of_bound_rate",
    "active_set_churn",
)


# ---------------------------------------------------------------------------
# Adapter input
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class ArtefactWindow:
    """Per-window archive-integrity inputs for §6.9.4.

    The caller-supplied adapter (the Phase-4-chunk-5a pattern) builds these from
    the cleaned archive's own integrity layer: ``Window.valid_mask`` gives the
    ``trial_sum`` NaN pattern (→ missingness + churn) and ``Window.out_of_bound``
    gives the archive's out-of-bound flags. Use :func:`from_window`, which wires
    both; fixtures synthesize the masks directly.

    **This docstring said ``out_of_bound`` was "not carried on ``Window``" until
    2026-09-01, and it had been carried since 2026-08-25** (``7330123``, the §5.1
    paths review). The claim was load-bearing twice: it was the stated reason this
    adapter type exists at all, and it was why the only real-archive hookup wired
    ``np.zeros_like(valid_mask)`` in place of the archive's flags. Left standing,
    coordinate 2 of a **primary** test's 3-vector would have been identically zero
    on both arms the moment the archive returned — §6.9.4's Poisson rate-ratio
    diagnostic comparing 0 counts against 0 counts, a 2-vector test wearing a
    3-vector's name, with nothing in the suite to say so.

    ``commitment_registry.yaml`` had even recorded the field's arrival and named
    this module as the reason it was added — "the primitive now exists and is
    tested". The primitive existed; nobody wired the consumer that had been
    working around its absence. Found by the claims lens, 2026-09-01.

    Attributes
    ----------
    valid_mask
        Boolean ``(n_seconds, n_eggs)`` — ``True`` where ``trial_sum`` is
        non-null (the egg was online and delivered a trial that second).
    out_of_bound
        Boolean ``(n_seconds, n_eggs)`` — ``True`` where the (non-null) trial
        was flagged out-of-bound. Entries where ``valid_mask`` is ``False`` are
        ignored (no trial to flag).
    """

    valid_mask: npt.NDArray[np.bool_]
    out_of_bound: npt.NDArray[np.bool_]
    #: §6.9.4's missing-trial denominator: the number of eggs on the window's **roster**
    #: (present in the cleaned archive for the span), not the number that delivered a
    #: trial. Required rather than defaulted to ``valid_mask.shape[1]``, because that
    #: default *is* the defect — with it, an egg that delivered nothing all window leaves
    #: both numerator and denominator and the coordinate cannot see whole-egg outage.
    #: Amendment 2026-09-02.
    roster_width: int

    def __post_init__(self) -> None:
        """Validate the two masks are 2-D and share a shape."""
        if self.valid_mask.ndim != 2:
            raise ValueError(
                f"valid_mask must be 2-D (n_seconds, n_eggs); got {self.valid_mask.shape}"
            )
        if self.roster_width < self.valid_mask.shape[1]:
            raise ValueError(
                f"roster_width ({self.roster_width}) is smaller than the delivering-egg "
                f"axis ({self.valid_mask.shape[1]}); every egg that delivered a trial is "
                "on the roster by construction"
            )
        if self.valid_mask.shape != self.out_of_bound.shape:
            raise ValueError(
                "valid_mask and out_of_bound must share shape; "
                f"got {self.valid_mask.shape} vs {self.out_of_bound.shape}"
            )


def from_window(window: Window) -> ArtefactWindow:
    """Build the §6.9.4 adapter input from a cleaned-archive :class:`Window`.

    This is the production seam the module docstring describes. It existed only as a
    snippet inside the archive-gated test until 2026-09-01, and that snippet zeroed the
    out-of-bound mask — so the one path that would run on real data discarded coordinate 2.

    ``Window.out_of_bound`` is optional (hand-built windows and older fixtures omit it). A
    window without it is **rejected** rather than silently zero-filled: an all-false mask is
    indistinguishable from "the archive reported no out-of-bound trials", which is exactly
    the reading that made the original defect invisible. §6.9.4 is a primary test and the
    sole trigger for Outcome 10; it should refuse to run on an incomplete feature rather
    than report a coordinate it does not have.
    """
    if window.out_of_bound is None:
        raise ValueError(
            "Window carries no out_of_bound mask, so the §6.9.4 3-vector's second "
            "coordinate cannot be built. Windows from `build_window` carry it; a "
            "hand-built Window must supply it explicitly. Refusing rather than "
            "zero-filling — a zero mask reads as 'no out-of-bound trials'."
        )
    if window.out_of_bound_excluded:
        raise ValueError(
            "this window came from Window.without_out_of_bound() — the §8 sensitivity arm. "
            "Its out-of-bound flags are retained but no longer intersect valid_mask, so "
            "§6.9.4's coordinate 2 would be identically zero by construction on both arms "
            "(measured: primary [0.0, 0.019583, 0.0] against §8 [0.019583, 0.0, 0.039666], "
            "the excluded trials migrating into coordinate 1). Refusing rather than "
            "reporting a 2-vector under a 3-vector's name."
        )
    if not window.roster_egg_ids:
        raise ValueError(
            "this window has no roster, so §6.9.4's missing-trial denominator is undefined "
            "(0 of 0 cells). Either the Window was hand-built without `roster_egg_ids`, or "
            "`build_window` found no rows at all in the span — a TOTAL outage.\n\n"
            "Refusing both. The first would fall back to the delivering-egg axis, which is "
            "what made whole-egg outage invisible until 2026-09-02. The second is worse: "
            "`n_cells == 0` sends every coordinate down its `else 0.0` branch, so a window "
            "whose archive delivered NOTHING returns [0, 0, 0] — byte-identical to a perfect "
            "10-egg window, and 24 such event windows against clean baselines measured "
            "joint p = 1.0000, not rejected (2026-09-07). The 2026-09-02 roster fix caught "
            "partial outage and not this, because the roster it divides by is itself empty. "
            "An absence of data is not a measurement of perfect integrity; §6.9.6 refuses "
            "the same shape ('no active egg in this window; a periodogram is undefined')."
        )
    return ArtefactWindow(
        valid_mask=window.valid_mask,
        out_of_bound=window.out_of_bound,
        roster_width=len(window.roster_egg_ids),
    )


def data_handling_feature(window: ArtefactWindow) -> npt.NDArray[np.float64]:
    """Compute the §6.9.4 3-vector for one window.

    1. **missing-trial rate** — fraction of (**roster**-egg × second) cells with a null
       ``trial_sum`` (``valid_mask`` False), the roster being every egg present in the
       cleaned archive for the window's span. *Read "(active-egg × second)" until
       2026-09-07 — the wording §6.9.4 item 1 retired as degenerate on 2026-09-01, and
       which `docs/alternatives_review_2026-09-02.md` recorded as corrected when it was
       not: the edit aborted on an unrelated assertion and the write-up was composed from
       intent rather than from the file.*
    2. **out-of-bound rate** — fraction of *non-null* trials flagged out-of-bound.
    3. **active-set churn** — egg online↔offline transitions across consecutive
       seconds, normalised by window length × mean active-egg count.
    """
    vm = window.valid_mask
    oob = window.out_of_bound
    if window.roster_width <= 0:
        raise ValueError(
            "roster_width is 0, so every coordinate's denominator is 0 and each falls back "
            "to its healthiest value — a total outage would read as a pristine archive. "
            "Refusing; see `from_window` for the measurement."
        )
    n_seconds, _n_delivering = vm.shape
    # §6.9.4 item 1: "(roster-egg × second) cells", the roster being every egg present in
    # the cleaned archive for the span. NOT `vm.shape[1]`, which counts only the eggs that
    # delivered a trial — under that reading a silent egg leaves numerator and denominator
    # together and whole-egg outage moves no coordinate at all. Amendment 2026-09-02.
    n_cells = n_seconds * window.roster_width

    missing_rate = float(1.0 - vm.sum() / n_cells) if n_cells else 0.0

    n_non_null = int(vm.sum())
    oob_rate = float(int((oob & vm).sum()) / n_non_null) if n_non_null else 0.0

    if n_seconds >= 2:
        transitions = int(np.abs(np.diff(vm.astype(np.int64), axis=0)).sum())
    else:
        transitions = 0
    mean_active = float(vm.sum(axis=1).mean()) if n_seconds else 0.0
    denom = n_seconds * mean_active
    churn = float(transitions / denom) if denom > 0 else 0.0

    return np.array([missing_rate, oob_rate, churn], dtype=np.float64)


# ---------------------------------------------------------------------------
# §9.4 positive control — event-correlated artefact injection
# ---------------------------------------------------------------------------


def inject_event_correlated_missingness(
    windows: Sequence[ArtefactWindow],
    *,
    extra_missing_rate: float,
    extra_out_of_bound_rate: float = 0.0,
    extra_whole_egg_outage_rate: float = 0.0,
    seed: int | None = None,
) -> list[ArtefactWindow]:
    """Inject event-correlated data-handling artefacts into windows (§9.4 control).

    The §6.9.4 positive control: applied to the *event* windows only, this raises the
    data-handling-metric rates so that — if the entire observed headline signal were actually
    an archive artefact — §6.9.4 should catch it. §9.4 **requires** ≥80% power at the
    §9.2-threshold magnitude; that is the bar this injection exists to be sized against, and
    the tuning-set run that establishes it **has not happened**. ``extra_missing_rate`` is a
    required parameter with no calibrated value anywhere in the repository, and the §9.2
    threshold it would be sized to is itself absent pre-lock, so this function has no
    particular power — the magnitude is entirely the caller's.

    *(This read "≥80% power at the §9.2-threshold magnitude, per §9.4" until 2026-09-01,
    stating a pre-registered requirement as a delivered result, in the module that produces a
    primary verdict. `docs/alternatives_diagnostics.md` had it right — "requires ≥ 80% power;
    that tuning-set run is a §9.4 artefact (out of scope)". Found by the claims lens, C7.)* Each cell currently online is
    independently knocked offline with probability ``extra_missing_rate``
    (elevating missingness *and* churn), and surviving non-null cells are flagged
    out-of-bound with probability ``extra_out_of_bound_rate``. Artefact-free
    input → null MMD (Type-I); injected input → MMD rejects.

    ``extra_whole_egg_outage_rate`` is §9.4's **second arm** (amendment 2026-09-02): each
    delivering egg goes *entirely* silent for the window with that probability, dropping off
    the column axis while the roster width is unchanged — which is how the archive presents a
    device that stopped reporting. It is a different *geometry* from per-cell knockout, not a
    larger dose of it, and **both arms must clear the §9.4 ≥ 80% power gate**: the per-cell
    shape preserves every column, so before the roster denominator existed it was the only
    arm the coordinate could see at all.

    *(This paragraph lived in `run_timing_archive_test`'s Parameters block until 2026-09-07 —
    a function that does not take the argument, so an operator following the primary test's
    own docstring to size the mandatory arm got a `TypeError`, while the function that does
    take it documented it nowhere.)*
    """
    # Every rate is bounds-checked, including the newest. `extra_whole_egg_outage_rate`
    # was not, until 2026-09-07: its only use is `> 0.0`, under which a negative or NaN rate
    # made the arm a silent no-op that still read as an executed arm. Since the 2026-09-02
    # amendment requires BOTH §9.4 arms to clear the ≥ 80% gate, a mistyped or
    # NaN-propagated rate would record a passed gate for an arm that never fired — the same
    # "green calibration is evidence for power the test does not have" shape the roster fix
    # was written to remove. The `<= 1.0` here is deliberately closed where the siblings are
    # open: silencing every egg is a meaningful extreme, silencing every *cell* is not.
    if not 0.0 <= extra_whole_egg_outage_rate <= 1.0:
        raise ValueError(
            f"extra_whole_egg_outage_rate must lie in [0, 1]; got {extra_whole_egg_outage_rate}"
        )
    if not 0.0 <= extra_missing_rate < 1.0:
        raise ValueError(f"extra_missing_rate must lie in [0, 1); got {extra_missing_rate}")
    if not 0.0 <= extra_out_of_bound_rate < 1.0:
        raise ValueError(
            f"extra_out_of_bound_rate must lie in [0, 1); got {extra_out_of_bound_rate}"
        )
    rng = np.random.default_rng(RNG_SEED if seed is None else seed)
    out: list[ArtefactWindow] = []
    for w in windows:
        vm = w.valid_mask.copy()
        oob = w.out_of_bound.copy()

        # §9.4's second arm (amendment 2026-09-02). Whole-egg outage is a different
        # *geometry* from per-cell knockout, not merely a larger dose of it: a silent egg
        # leaves the delivering-egg axis entirely, so before the roster denominator existed
        # this arm moved no coordinate at all — 20% event-correlated whole-egg loss measured
        # joint p = 1.0000 while a 2% per-cell knockout measured p = 0.0010. A power claim
        # resting only on the per-cell shape does not discharge §9.4 for this coordinate.
        #
        # The egg is removed from the column axis, exactly as `build_window` would omit it,
        # while `roster_width` is preserved — that difference is what the coordinate reads.
        if extra_whole_egg_outage_rate > 0.0 and vm.shape[1]:  # NaN is False here, see guard
            # A tuple size selects numpy's ndarray overload; the scalar form is typed float.
            draws = rng.random((vm.shape[1],))
            silent = draws < extra_whole_egg_outage_rate
            if silent.any():
                keep = ~silent
                vm = vm[:, keep]
                oob = oob[:, keep]

        knock = rng.random(vm.shape) < extra_missing_rate
        vm &= ~knock  # knocked-offline cells become null
        oob &= vm  # a null cell carries no out-of-bound flag
        if extra_out_of_bound_rate > 0.0:
            flag = (rng.random(vm.shape) < extra_out_of_bound_rate) & vm
            oob |= flag
        out.append(ArtefactWindow(valid_mask=vm, out_of_bound=oob, roster_width=w.roster_width))
    return out


# ---------------------------------------------------------------------------
# Result bundle
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SilentCounts:
    """§6.9.4's share of eggs silent through a window, on each arm: its two counts.

    §6.9.4, Reporting (amendment 2026-12-09, tenth entry): "An egg is silent through a window when
    it is on the window's roster, as item 1 counts the roster, and delivers no trial in it: no
    second of the window holds a non-null trial of it. … The share is pooled: the number of (window,
    roster egg) pairs in which the egg is silent, over the number of (window, roster egg) pairs.
    Its denominator is therefore the sum of the windows' roster sizes. It is reported with both
    counts for the baselines, and beside it the same for the events. … It decides nothing."

    ``*_silent`` counts the silent pairs and ``*_roster`` the pairs, each summed over an arm's
    windows (:func:`silent_eggs`): on the central route the event and baseline windows §6.9.4
    reads, on the period route the event schedules' and the shadow schedules' kept tiles, each
    tile a window counted once, unweighted (``baseline_*`` is the shadows').
    """

    event_silent: int
    event_roster: int
    baseline_silent: int
    baseline_roster: int

    def report(self) -> dict[str, Any]:
        """Return the share as §6.9.4 reports it: each arm's two counts and their ratio.

        The share is ``None`` on an arm with no roster egg (no window), where it has no
        denominator.
        """

        def arm(silent: int, roster: int) -> dict[str, Any]:
            return {
                "silent": silent,
                "roster": roster,
                "share": silent / roster if roster else None,
            }

        return {
            "event": arm(self.event_silent, self.event_roster),
            "baseline": arm(self.baseline_silent, self.baseline_roster),
        }


def silent_eggs(window: ArtefactWindow) -> tuple[int, int]:
    """Return how many of a window's roster eggs are silent through it, and its roster's size.

    An egg on the roster (``roster_width``, every egg present in the cleaned archive for the span,
    as §6.9.4 item 1 counts it) is silent where no second of the window holds a non-null trial of
    it: it is off the delivering axis, or on it with every cell masked, as an egg the error list
    masks through the whole window is (§6.9.4, Reporting, amendment 2026-12-09, tenth entry).
    """
    delivering = int(np.asarray(window.valid_mask).any(axis=0).sum())
    return window.roster_width - delivering, window.roster_width


def silent_counts(
    event_windows: Sequence[ArtefactWindow], baseline_windows: Sequence[ArtefactWindow]
) -> SilentCounts:
    """Return §6.9.4's silent-egg counts pooled over each arm's windows (:class:`SilentCounts`)."""

    def pooled(windows: Sequence[ArtefactWindow]) -> tuple[int, int]:
        counts = [silent_eggs(w) for w in windows]
        return sum(k for k, _ in counts), sum(n for _, n in counts)

    (e_silent, e_roster), (b_silent, b_roster) = pooled(event_windows), pooled(baseline_windows)
    return SilentCounts(e_silent, e_roster, b_silent, b_roster)


@dataclass(frozen=True)
class TimingArchiveResult:
    """Output of :func:`run_timing_archive_test`.

    Stores scalar summaries (p-values / statistics), not the B-length
    permutation distributions, so the serialised verdict stays small.

    Attributes
    ----------
    control_id
        ``"§6.9.4"``.
    rejected
        ``True`` iff the joint **linear** (headline) MMD ``p < alpha``. The
        sharp-null decision: ``True`` = "consistent with data-handling
        artefact"; ``False`` = "not supported".
    verdict
        Human-readable decision string.
    joint_linear_p, joint_linear_statistic
        Headline joint MMD (linear kernel on the standardised 3-vector).
    joint_rbf_p, joint_rbf_statistic
        Robustness joint MMD (RBF, median-heuristic σ).
    per_metric_p, per_metric_statistic
        Length-3 per-coordinate univariate linear MMDs (the breakdown), ordered
        as :data:`METRIC_NAMES`.
    event_metric_means, baseline_metric_means
        Length-3 raw (unstandardised) coordinate means, for interpretation.
    out_of_bound_diagnostic
        The rare-event Poisson diagnostic (counts, rates, rate ratio, CI).
    silent_counts
        The share of eggs silent through a window, each arm's two counts (:class:`SilentCounts`;
        amendment 2026-12-09, tenth entry). Reported; it decides nothing.
    n_event_windows, n_baseline_windows, alpha, B
        Echo of the run.
    criterion, config_echo
        Audit dict and config echo for the verdict JSON.
    """

    control_id: str
    rejected: bool
    verdict: str
    joint_linear_p: float
    joint_linear_statistic: float
    joint_rbf_p: float
    joint_rbf_statistic: float
    per_metric_p: tuple[float, float, float]
    per_metric_statistic: tuple[float, float, float]
    event_metric_means: tuple[float, float, float]
    baseline_metric_means: tuple[float, float, float]
    out_of_bound_diagnostic: Mapping[str, Any]
    n_event_windows: int
    n_baseline_windows: int
    alpha: float
    B: int
    criterion: Mapping[str, Any]
    config_echo: Mapping[str, Any]
    silent_counts: SilentCounts


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def run_timing_archive_test(
    event_windows: Sequence[ArtefactWindow],
    baseline_windows: Sequence[ArtefactWindow],
    *,
    alpha: float = DEFAULT_ALPHA,
    B: int = B_PREREG,  # noqa: N803 — pre-reg symbol
    seed: int | None = None,
    exploratory_reason: str | None = None,
) -> TimingArchiveResult:
    """Run the §6.9.4 timing/archive-integrity test.

    Parameters
    ----------
    event_windows, baseline_windows
        Per-window :class:`ArtefactWindow` adapters for the event windows and
        their matched baselines. ``≥ 2`` on each side (unbiased MMD² needs
        ``n, m ≥ 2``).
    alpha
        Per-test decision threshold (default 0.05).
    B
        Permutation count (default locked ``B = 10_000``).
    seed
        Base seed; ``None`` derives from :data:`gcpsig.config.RNG_SEED`. Child
        streams are spawned per sub-test for deterministic p-values.
    exploratory_reason
        Non-``None`` marks the call as deliberately below the pre-registered floor.
        Pass a reason, never a placeholder.

    Raises
    ------
    ProtocolViolationError
        If ``B`` is below the floor and no ``exploratory_reason`` was given. §6.9.4 is
        one of the **five primary** battery tests (§6.9 "Battery composition"), reported
        "with equal prominence to the §6.1–§6.7 headline tests", and is the sole trigger
        for Outcome 10 — so it is a reportable verdict layer in the sense
        :func:`~gcpsig.mmd.permutation.require_prereg_permutations` means. The default
        ``B = B_PREREG`` was already correct; what was missing until 2026-08-27 was
        anything stopping a caller from lowering it.
    """
    require_prereg_permutations(
        B,
        context="§6.9.4 timing/archive-integrity verdict (primary battery test)",
        exploratory_reason=exploratory_reason,
    )
    if len(event_windows) < 2 or len(baseline_windows) < 2:
        raise ValueError("need ≥2 event and ≥2 baseline windows for the unbiased MMD²")
    if not 0.0 < alpha < 1.0:
        raise ValueError(f"alpha must lie in (0, 1); got {alpha}")
    if B < 1:
        # Redundant by design: `permutation_test` raises the same ValueError for the
        # same input. Kept because it fires before the feature matrices are built and
        # names §6.9.4 in the traceback. Consequently no test can distinguish this
        # guard from the downstream one, and the 2026-09-01 campaign records the
        # `B < 1` → `B < 0` mutant as equivalent for exactly that reason — not as a
        # test gap. Pinning the message text to kill it is forbidden by CLAUDE.md.
        raise ValueError(f"B must be ≥ 1; got {B}")

    event_feats = np.array([data_handling_feature(w) for w in event_windows], dtype=np.float64)
    baseline_feats = np.array(
        [data_handling_feature(w) for w in baseline_windows], dtype=np.float64
    )

    # Five deterministic child seeds: joint-linear, joint-rbf, and one per metric.
    seeds = _child_seeds(seed, 5)

    ev_std, bl_std = _standardise_pooled(event_feats, baseline_feats)
    joint_linear = permutation_test(ev_std, bl_std, linear_mmd_squared, B, seed=seeds[0])
    joint_rbf = permutation_test(ev_std, bl_std, _rbf_statistic, B, seed=seeds[1])

    per_metric = [
        permutation_test(
            event_feats[:, [i]], baseline_feats[:, [i]], linear_mmd_squared, B, seed=seeds[2 + i]
        )
        for i in range(3)
    ]

    oob_diag = _out_of_bound_diagnostic(event_windows, baseline_windows)

    rejected = bool(joint_linear.p_value < alpha)
    verdict = (
        "consistent with data-handling artefact (joint MMD rejects)"
        if rejected
        else "not supported (joint MMD null)"
    )

    def _triple(values: Sequence[float]) -> tuple[float, float, float]:
        a, b, c = (float(v) for v in values)
        return a, b, c

    event_means = _triple(event_feats.mean(axis=0))
    baseline_means = _triple(baseline_feats.mean(axis=0))
    per_metric_p = _triple([r.p_value for r in per_metric])
    per_metric_stat = _triple([r.observed for r in per_metric])

    config_echo: dict[str, Any] = {
        "alpha": float(alpha),
        "B": int(B),
        "kernel_headline": "linear",
        "kernel_robustness": "rbf_median_heuristic",
        "standardised": STANDARDISED,
        "metric_names": list(METRIC_NAMES),
        "seed": int(RNG_SEED if seed is None else seed),
    }
    criterion: dict[str, Any] = {
        "name": "§6.9.4 timing/archive-integrity MMD",
        "rule": (
            "joint linear MMD on the pooled-standardised 3-vector "
            "(missing-trial rate, out-of-bound rate, active-set churn), "
            "event vs matched baseline; reject iff p < alpha"
        ),
        "alpha": float(alpha),
        "joint": {
            "linear_p_value": float(joint_linear.p_value),
            "linear_statistic": float(joint_linear.observed),
            "rbf_p_value": float(joint_rbf.p_value),
            "rbf_statistic": float(joint_rbf.observed),
        },
        "per_metric": {
            name: {
                "p_value": per_metric_p[i],
                "statistic": per_metric_stat[i],
                "event_mean": event_means[i],
                "baseline_mean": baseline_means[i],
            }
            for i, name in enumerate(METRIC_NAMES)
        },
        "out_of_bound_diagnostic": dict(oob_diag),
        "rejected": rejected,
        "verdict": verdict,
        "outcome_10_scope": (
            "A rejection is a standalone reportable finding (archive-integrity "
            "differs event-vs-baseline); the named Outcome 10 additionally "
            "requires §7.7 rule 1 — §6.9.4 consistent AND §6.9.1/2/3 "
            "not-supported — which is a later chunk. This verdict is an input, "
            "not the outcome selection."
        ),
        "config": config_echo,
    }

    return TimingArchiveResult(
        control_id=CONTROL_ID,
        rejected=rejected,
        verdict=verdict,
        joint_linear_p=float(joint_linear.p_value),
        joint_linear_statistic=float(joint_linear.observed),
        joint_rbf_p=float(joint_rbf.p_value),
        joint_rbf_statistic=float(joint_rbf.observed),
        per_metric_p=per_metric_p,
        per_metric_statistic=per_metric_stat,
        event_metric_means=event_means,
        baseline_metric_means=baseline_means,
        out_of_bound_diagnostic=oob_diag,
        n_event_windows=len(event_windows),
        n_baseline_windows=len(baseline_windows),
        alpha=float(alpha),
        B=int(B),
        criterion=criterion,
        config_echo=config_echo,
        silent_counts=silent_counts(event_windows, baseline_windows),
    )


# ---------------------------------------------------------------------------
# Internals
# ---------------------------------------------------------------------------


def out_of_bound_diagnostic(
    event_windows: Sequence[ArtefactWindow],
    baseline_windows: Sequence[ArtefactWindow],
) -> dict[str, Any]:
    """Return §6.9.4's rare-event diagnostic alone, as :func:`run_timing_archive_test` reports it.

    For a set whose test is not run because every permutation ties (no window misses a trial,
    flags one or loses a roster egg; :func:`gcpsig.alternatives.battery_eval.artefact_free`):
    §6.9.4 reports the ratio where a count is zero too, by Haldane–Anscombe.
    """
    return _out_of_bound_diagnostic(event_windows, baseline_windows)


def out_of_bound_counts(window: ArtefactWindow) -> tuple[int, int]:
    """Return one window's out-of-bound count and its exposure, the non-null trials (§6.9.4).

    A flag on a null trial is not counted: there is no trial to flag.
    """
    return int((window.out_of_bound & window.valid_mask).sum()), int(window.valid_mask.sum())


def _out_of_bound_diagnostic(
    event_windows: Sequence[ArtefactWindow],
    baseline_windows: Sequence[ArtefactWindow],
) -> dict[str, Any]:
    """Event-vs-baseline out-of-bound count rate ratio with a Poisson log-CI, each window a unit.

    :func:`out_of_bound_rate_ratio` on each window's :func:`out_of_bound_counts`.
    """
    return out_of_bound_rate_ratio(
        [out_of_bound_counts(w) for w in event_windows],
        [out_of_bound_counts(w) for w in baseline_windows],
    )


def out_of_bound_rate_ratio(
    event_units: Sequence[tuple[int, int]],
    baseline_units: Sequence[tuple[int, int]],
    *,
    paired: bool = False,
) -> dict[str, Any]:
    """Return §6.9.4's out-of-bound rate ratio, from each unit's count and exposure.

    Each unit is ``(out-of-bound count, non-null trials)``: a window on the central route
    (:func:`out_of_bound_diagnostic`), each arm's units resampled on their own. On the period
    route ``paired`` is true and the units are blocks (:meth:`gcpsig.alternatives.period_battery.
    PeriodAccumulator.out_of_bound_diagnostic`): ``event_units[b]`` is block ``b``'s event
    schedule's kept tiles and ``baseline_units[b]`` its five shadow schedules' kept tiles
    together, and each bootstrap replicate draws one set of blocks for both arms, a block's six
    schedules together (§6.9.4, Reporting; amendment 2026-12-09, third entry, decided as drafted).
    The ratio and the Poisson interval read the arms' totals; the bootstrap interval resamples the
    units, so a fault that persists across a unit's seconds stays whole in every replicate.

    Raises
    ------
    ValueError
        If ``paired`` and the arms do not hold one unit a block each.

    Out-of-bound flags are sparse; the count ratio (over non-null exposure) is
    more interpretable than the per-window rate. CI by the log method
    ``exp(log RR ± 1.96 √(1/k_e + 1/k_b))``, on the Haldane–Anscombe counts; ``None`` throughout
    where an arm has no exposure.
    """
    if paired and len(event_units) != len(baseline_units):
        raise ValueError(
            f"a block bootstrap reads one unit a block on each arm: {len(event_units)} event "
            f"units, {len(baseline_units)} baseline units"
        )
    k_e = sum(k for k, _ in event_units)
    n_e = sum(n for _, n in event_units)
    k_b = sum(k for k, _ in baseline_units)
    n_b = sum(n for _, n in baseline_units)
    rate_e = k_e / n_e if n_e else 0.0
    rate_b = k_b / n_b if n_b else 0.0

    # Haldane-Anscombe: half a count added to each cell (§6.9.4, amendment 2026-09-07).
    #
    # The ratio was gated on `rate_b > 0.0`, so 450 flags entirely in the event arm and NO
    # flags anywhere both reported `rate_ratio=None, ci=(None, None)` — byte-identical. The
    # first is the strongest archive-corruption evidence this metric can carry; `k_b = 0` is
    # the *expected* state of a rare-event baseline. A degenerate input returning the
    # healthiest-looking output, in the statistic §6.9.4 names as its diagnostic.
    #
    # The correction makes both estimable and distinguishable at the cost of a small
    # shrinkage toward 1 when counts are large, which is the standard trade.
    rate_e_adj = (k_e + 0.5) / n_e if n_e else float("nan")
    rate_b_adj = (k_b + 0.5) / n_b if n_b else float("nan")
    rate_ratio = float(rate_e_adj / rate_b_adj) if n_e and n_b else None

    ci_low: float | None
    ci_high: float | None
    if rate_ratio is not None:
        se_log = math.sqrt(1.0 / (k_e + 0.5) + 1.0 / (k_b + 0.5))
        ci_low = float(rate_ratio * math.exp(-1.96 * se_log))
        ci_high = float(rate_ratio * math.exp(1.96 * se_log))
    else:
        ci_low = ci_high = None

    boot_low, boot_high = _unit_bootstrap_rate_ratio_ci(event_units, baseline_units, paired=paired)

    return {
        "event_out_of_bound_count": k_e,
        "baseline_out_of_bound_count": k_b,
        "event_exposure": n_e,
        "baseline_exposure": n_b,
        "event_rate": float(rate_e),
        "baseline_rate": float(rate_b),
        "rate_ratio": rate_ratio,
        "rate_ratio_ci95": [ci_low, ci_high],
        "rate_ratio_ci95_window_bootstrap": [boot_low, boot_high],
        "method": _BLOCK_METHOD if paired else _WINDOW_METHOD,
    }


_WINDOW_METHOD: Final[str] = (
    "Haldane-Anscombe rate ratio; Poisson log CI (assumes independent counts) "
    "reported alongside a window-level bootstrap CI (robust to within-window "
    "clustering). The GAP between the two intervals measures overdispersion, which "
    "§6.9.4 calls informative in its own right."
)
#: The period route's: its bootstrap resamples blocks, a block's six schedules together
#: (amendment 2026-12-09, third entry).
_BLOCK_METHOD: Final[str] = (
    "Haldane-Anscombe rate ratio; Poisson log CI (assumes independent counts) "
    "reported alongside a block bootstrap CI, each replicate resampling the blocks with a "
    "block's six schedules together (robust to clustering within a block). The GAP between the "
    "two intervals measures overdispersion, which §6.9.4 calls informative in its own right."
)


def _window_bootstrap_rate_ratio_ci(
    event_windows: Sequence[ArtefactWindow],
    baseline_windows: Sequence[ArtefactWindow],
    *,
    n_boot: int = 2000,
    seed: int | None = None,
) -> tuple[float | None, float | None]:
    """Percentile CI for the out-of-bound rate ratio, resampling **windows**.

    §6.9.4's Poisson interval uses ``√(1/k_e + 1/k_b)``, the log rate-ratio standard error for
    *independent* counts. Out-of-bound means ``|sum − 100| ≥ 45`` — about 6.4σ for
    Binomial(200, ½) — so essentially every flag is a hardware fault, and faults persist
    across consecutive seconds. The counts the interval consumes are therefore sums of
    *within-window clustered* events, and the assumption fails in exactly the regime the
    clause itself anticipates ("its clustering, if any, is itself informative").

    Measured 2026-09-07 with both arms drawn from one process, so the true ratio is 1:

    ==========================  =========  ==================
    flag process                var/mean   coverage of RR = 1
    ==========================  =========  ==================
    independent cells              1.02          93.8%
    overdispersed (bursts)        50.5           27.7%
    ==========================  =========  ==================

    Resampling whole windows keeps each window's internal clustering intact, so the
    between-window variance the Poisson form omits is carried by the resampling itself.

    Both intervals are reported. The Poisson one because §6.9.4 names it; this one because it
    is valid under clustering — and **the gap between them is the dispersion diagnostic**.
    Each window a unit (:func:`_unit_bootstrap_rate_ratio_ci`).
    """
    return _unit_bootstrap_rate_ratio_ci(
        [out_of_bound_counts(w) for w in event_windows],
        [out_of_bound_counts(w) for w in baseline_windows],
        n_boot=n_boot,
        seed=seed,
    )


def _unit_bootstrap_rate_ratio_ci(
    event_units: Sequence[tuple[int, int]],
    baseline_units: Sequence[tuple[int, int]],
    *,
    n_boot: int = 2000,
    seed: int | None = None,
    paired: bool = False,
) -> tuple[float | None, float | None]:
    """Percentile CI for the out-of-bound rate ratio, resampling units, each ``(count, exposure)``.

    The interval :func:`_window_bootstrap_rate_ratio_ci` describes, on units given by their
    counts: a window on the central route, each arm resampled on its own; a block on the period
    route, ``paired``, where one draw of blocks serves both arms (:func:`out_of_bound_rate_ratio`).
    ``(None, None)`` where an arm has no unit.
    """
    if not event_units or not baseline_units:
        return None, None
    rng = np.random.default_rng(RNG_SEED if seed is None else seed)

    def counts(
        units: Sequence[tuple[int, int]],
    ) -> tuple[npt.NDArray[np.int64], npt.NDArray[np.int64]]:
        k = np.array([k for k, _ in units], dtype=np.int64)
        n = np.array([n for _, n in units], dtype=np.int64)
        return k, n

    k_ev, n_ev = counts(event_units)
    k_bl, n_bl = counts(baseline_units)
    ratios = np.empty(n_boot, dtype=np.float64)
    for b in range(n_boot):
        i = rng.integers(0, len(k_ev), size=len(k_ev))
        # A block's event schedule and its five shadows are drawn together (amendment 2026-12-09,
        # third entry).
        j = i if paired else rng.integers(0, len(k_bl), size=len(k_bl))
        # Haldane-Anscombe on the resampled totals too, so a replicate with no baseline
        # flags contributes a finite ratio rather than dropping out and biasing the tail.
        e_num, e_den = k_ev[i].sum() + 0.5, max(int(n_ev[i].sum()), 1)
        b_num, b_den = k_bl[j].sum() + 0.5, max(int(n_bl[j].sum()), 1)
        ratios[b] = (e_num / e_den) / (b_num / b_den)
    return float(np.percentile(ratios, 2.5)), float(np.percentile(ratios, 97.5))


def _standardise_pooled(
    event: npt.NDArray[np.float64],
    baseline: npt.NDArray[np.float64],
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """Coordinate-standardise on the pooled sample (permutation-invariant).

    Mirrors :func:`gcpsig.network.phase5._standardise_pooled`: the pooled
    mean/std are invariant under the pooled-permutation null, so this does not
    affect permutation validity. Zero-variance coordinates pass through unscaled.
    """
    pooled = np.vstack([event, baseline])
    mean = pooled.mean(axis=0)
    std = pooled.std(axis=0)
    std = np.where(std > 0.0, std, 1.0)
    return (event - mean) / std, (baseline - mean) / std


def _rbf_statistic(
    X: npt.NDArray[np.float64],  # noqa: N803 — math symbol
    Y: npt.NDArray[np.float64],  # noqa: N803 — math symbol
) -> float:
    """RBF MMD² with median-heuristic σ (recomputed per call, pool-invariant)."""
    return rbf_mmd_squared(X, Y, sigma=None)


def _child_seeds(seed: int | None, n: int) -> list[int]:
    """Derive ``n`` independent, reproducible integer seeds (as in phase5)."""
    base = RNG_SEED if seed is None else seed
    children = np.random.SeedSequence(base).spawn(n)
    return [int(child.generate_state(1, dtype=np.uint64)[0]) for child in children]
