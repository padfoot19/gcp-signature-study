r"""§7.8-D2 mitigation (i)'s verdict: per roster epoch, Test A's null p-values must look uniform.

The pre-committed era check (amendment 2026-10-01, second entry; its epochs, placement and pool by
amendment 2026-12-05, second entry). Each roster epoch, merged by :func:`merge_small_epochs` until
it can be tested, carries at least 200 pseudo-event replicates; each replicate is scored by Test
A, its draws formed from sufficient sums with Test A's p (:func:`epoch_replicate_p`; the owner's
decision of 2026-12-06), and the epoch's p-value stream is read by §6.8.1/§6.8.2's rule. Any
epoch failing adopts the era-augmented §4.5 match before the headline run.

* :func:`run_era_check` — the whole check on replicates held in memory.
* :func:`epoch_replicate_p` and :func:`era_check_verdict` — the same check in its two halves, so
  a cluster run scores each replicate where it is built and composes the verdict from the
  p-values: :func:`run_era_check` is exactly the second applied to the first.
* :func:`era_check_seed` — the one derivation of a replicate's permutation seed, from the master
  seed and the epoch's label, so a replicate's p does not depend on which task scored it.
* :func:`merge_small_epochs` — D2's merge rule, an epoch too small to test joining its neighbour;
  :func:`merge_with_reasons` also returns why each merge was made, which the era freeze records.
* :func:`pool_era_shares` — the per-event era audit D2 commits to on ragged real pools.
* :func:`clean_adoption_rate` — a clean archive's probability of adopting the era-augmented match
  at the freeze's epoch count after the merge, E′, which the write-up reports beside E′
  (amendment 2026-12-08, seventh entry). It is reported, and decides nothing.

**Why its own module.** These lived in :mod:`gcpsig.controls.runners.era_uniformity` until
2026-12-06, which reaches ``gcpsig.controls.anchor`` through its synthetic harness. The check runs
on the main set, so §7.8-D3's quarantine (``tests/controls/test_anchor_quarantine.py``) keeps it
and its driver off the anchor; the old module re-exports every name, unchanged.

References
----------
- ``docs/pre_registration.md`` §7.8-D2 and §10, as amended 2026-10-01 (second, fourth, fifth and
  seventh entries) and 2026-12-05 (second entry); §4.5 (10 matched baselines per event).
- ``docs/pre_registration.md`` §7.8-D2 as amended 2026-12-08 (seventh entry): E′ is reported with
  a clean archive's adoption probability at it, 1 − (1 − 0.0924)^E′.
- The owner's decision of 2026-12-10 on round 7's I1 and set F's joint case (option C), amendment
  2026-12-10, third entry: an epoch where some registered event has no possible placement within it,
  or one of whose seeded placements cannot be drawn, is too small to test, and merges.
- ``docs/phase6_diagnostics.md`` 2026-10-01 (third and fourth entries).
- Kolmogorov (1933), Smirnov (1948): the one-sample K–S test.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.controls.calibration_utils import KSResult
from gcpsig.controls.runners.null_stream import (
    DEFAULT_KS_ALPHA,
    NULL_CONTROL_REPLICATE_FLOOR,
    TypeIRateCheck,
    null_stream_rule,
)
from gcpsig.eventset.epochs import MERGED_SEPARATOR
from gcpsig.eventset.matching import N_BASELINE
from gcpsig.mmd.permutation import (
    B_PREREG,
    ProtocolViolationError,
    linear_sum_permutation_test,
    require_prereg_permutations,
)
from gcpsig.paths.features import N_CHANNELS, SUBPATH_TAU_HEADLINE, phi_weight
from gcpsig.paths.signature import (
    HEADLINE_DEPTH,
    LOCKED_DEPTHS,
    LOCKED_PHI_C_GRID,
    require_prereg_c,
)

#: The check's window length, §6.1's headline T. Read from the event-set calibration's default
#: until 2026-12-06; a test pins the two equal.
ERA_CHECK_T_SECONDS: Final[int] = 900

#: The id the check's verdict is written under.
ERA_CHECK_ID: Final[str] = "§7.8-D2 (era check)"


#: The check's floor: no fewer than 200 replicates per epoch, §6.8.1/§6.8.2's null-control floor
#: (§7.8-D2 as amended 2026-10-01, second entry).
ERA_CHECK_REPLICATE_FLOOR: Final[int] = NULL_CONTROL_REPLICATE_FLOOR

#: Seeds the per-replicate Test-A permutations apart from every other stream that starts at
#: ``RNG_SEED``.
_ERA_CHECK_SALT: Final[int] = 7821

#: The fewest registered events an epoch may carry and be tested on its own: Test A's unbiased
#: MMD² needs two windows a side. A smaller epoch merges (:func:`merge_small_epochs`; §7.8-D2 as
#: amended 2026-10-01, fourth entry).
MIN_EPOCH_EVENTS: Final[int] = 2

#: The fewest matched baselines a pseudo-event set may carry, for the same reason: two windows a
#: side. A 44-event set against one baseline has C(45, 44) = 45 labelings and passed the group
#: floor, so it was not merged, yet Test A cannot score it (the owner's decision on review finding
#: L5, chunk 5; amendment 2026-10-01, seventh entry).
MIN_SET_BASELINES: Final[int] = 2

#: The fewest distinct labelings, ``C(n_events + n_baselines, n_events)``, a pseudo-event set's
#: permutation group may have. The K–S conjunct assumes continuous p-values, and a small group
#: makes them discrete: a calibrated Test A failed the per-epoch rule 60 times in 60 at 6
#: labelings and 9 in 60 at 15, while from 28 it held the rule's nominal ~0.09 on the real path;
#: the continuous-p oracle reaches nominal at 36–45. 45 is where both agree (the owner's decision
#: on review finding F1, ``controls/runners/`` chunk 5; amendment 2026-10-01, fifth entry;
#: ``docs/phase6_diagnostics.md`` 2026-10-01, fourth entry).
MIN_PERMUTATION_GROUP: Final[int] = 45

#: The probability that one calibrated epoch fails the check's per-epoch rule (the K–S at 0.05 or
#: the Type-I rate conjunct), measured on an exactly calibrated Test A at 200 replicates an epoch:
#: 0.0924, SE 0.0020, over 20,000 epochs at seed 20261001 (``docs/phase6_diagnostics.md``
#: 2026-10-01, third entry; the K–S alone fails 0.0508, the rate conjunct alone 0.0464). The one
#: definition of the rate the write-up reports beside E′ (amendment 2026-12-08, seventh entry).
CLEAN_EPOCH_FAILURE_RATE: Final[float] = 0.0924


def clean_adoption_rate(merged_epoch_count: int) -> float:
    """Return a clean archive's probability of adopting the era-augmented match at E′ epochs.

    Each epoch is read unadjusted (amendment 2026-10-01, fourth entry) and fails with probability
    :data:`CLEAN_EPOCH_FAILURE_RATE` when every epoch is exactly null, so the check adopts with
    probability 1 − (1 − 0.0924)^E′ (``docs/phase6_diagnostics.md`` 2026-10-01, third entry: 0.384
    at 5, 0.621 at 10). ``merged_epoch_count`` is E′, the freeze's epoch count after
    :func:`merge_small_epochs`, not K's E: the check tests the merged epochs. The write-up reports
    the rate beside E′ (amendment 2026-12-08, seventh entry); it is the analytic rate, not a
    measurement of this archive, and it decides nothing: :func:`era_check_verdict` and every
    reader of the decision read the p-values alone.

    Raises
    ------
    ValueError
        If ``merged_epoch_count`` is not a positive integer: the check tests at least one epoch.

    References
    ----------
    - ``docs/pre_registration.md`` §7.8-D2 (amendment 2026-12-08, seventh entry).
    - ``docs/phase6_diagnostics.md`` 2026-10-01 (third entry).
    """
    if isinstance(merged_epoch_count, bool) or not isinstance(merged_epoch_count, int):
        raise ValueError(f"E' is a count of epochs, not {merged_epoch_count!r}")
    if merged_epoch_count < 1:
        raise ValueError(f"E' = {merged_epoch_count}: the check tests at least one epoch")
    return 1.0 - (1.0 - CLEAN_EPOCH_FAILURE_RATE) ** merged_epoch_count


def permutation_group_size(n_events: int, n_baselines: int) -> int:
    """Distinct labelings of a pseudo-event set: ``C(n_events + n_baselines, n_events)``."""
    return math.comb(n_events + n_baselines, n_events)


@dataclass(frozen=True)
class MergedEpoch:
    """An epoch the check tests: one roster epoch, or consecutive ones merged."""

    members: tuple[str, ...]
    n_events: int

    @property
    def label(self) -> str:
        """The members' labels joined by ``+``, the key :func:`run_era_check` takes."""
        return MERGED_SEPARATOR.join(self.members)


#: Why the merge rule finds an epoch too small to test, in the order it asks (§7.8-D2): fewer
#: than :data:`MIN_EPOCH_EVENTS` registered events; an event of it with no possible placement
#: within it; one of its seeded placements that cannot be drawn; a pseudo-event set with fewer
#: than :data:`MIN_SET_BASELINES` matched baselines; a set with fewer than
#: :data:`MIN_PERMUTATION_GROUP` distinct labelings. The second and third are the owner's decision
#: of 2026-12-10 on round 7's I1 and set F's joint case (option C), amendment 2026-12-10, third
#: entry.
TOO_FEW_EVENTS: Final[str] = "fewer_than_two_events"
NO_PLACEMENT: Final[str] = "an_event_with_no_placement"
NOT_DRAWN: Final[str] = "a_seeded_placement_not_drawn"
TOO_FEW_BASELINES: Final[str] = "fewer_than_two_baselines"
TOO_FEW_LABELINGS: Final[str] = "fewer_than_45_labelings"
MERGE_REASONS: Final[tuple[str, ...]] = (
    TOO_FEW_EVENTS,
    NO_PLACEMENT,
    NOT_DRAWN,
    TOO_FEW_BASELINES,
    TOO_FEW_LABELINGS,
)


@dataclass(frozen=True)
class MergeStep:
    """One application of the merge rule: an epoch too small to test, why, and what it joined.

    ``members`` is the too-small epoch (a roster epoch, or ones merged before), ``reason`` one of
    :data:`MERGE_REASONS`, and ``into`` the neighbour it merged into: the preceding epoch, or for
    the first the following one.
    """

    members: tuple[str, ...]
    reason: str
    into: tuple[str, ...]

    def as_record(self) -> dict[str, Any]:
        """Return the step as the era freeze records it."""
        return {"members": list(self.members), "reason": self.reason, "into": list(self.into)}


def merge_small_epochs(
    event_counts: Sequence[tuple[str, int]],
    *,
    smallest_baselines: Callable[[tuple[str, ...]], int] | None = None,
    placeable: Callable[[tuple[str, ...]], bool] | None = None,
    drawn: Callable[[tuple[str, ...]], bool] | None = None,
) -> tuple[MergedEpoch, ...]:
    """§7.8-D2's merge rule: an epoch too small to test joins its neighbour.

    The epochs it returns; :func:`merge_with_reasons` returns them with why each merge was made.
    """
    plan, _ = merge_with_reasons(
        event_counts, smallest_baselines=smallest_baselines, placeable=placeable, drawn=drawn
    )
    return plan


def merge_with_reasons(
    event_counts: Sequence[tuple[str, int]],
    *,
    smallest_baselines: Callable[[tuple[str, ...]], int] | None = None,
    placeable: Callable[[tuple[str, ...]], bool] | None = None,
    drawn: Callable[[tuple[str, ...]], bool] | None = None,
) -> tuple[tuple[MergedEpoch, ...], tuple[MergeStep, ...]]:
    """§7.8-D2's merge rule, with each merge it makes and why.

    An epoch is too small when it has fewer than :data:`MIN_EPOCH_EVENTS` registered events
    (amendment 2026-10-01, fourth entry; review finding I6), when one of its registered events has
    no possible placement within it, when one of its seeded placements cannot be drawn (both the
    owner's decision of 2026-12-10 on round 7's I1 and set F's joint case (option C), amendment
    2026-12-10, third entry), or when one of its pseudo-event sets has fewer than
    :data:`MIN_SET_BASELINES` matched baselines (2026-10-01, seventh entry; finding L5) or fewer
    than :data:`MIN_PERMUTATION_GROUP` distinct labelings (2026-10-01, fifth entry; finding F1). A too-small epoch
    merges into the preceding epoch, the first epoch into the following one, and the rule is
    re-applied to the merged epochs until every epoch can be tested. It is applied from metadata
    alone, before any value is read, and each pseudo-event set then has its (merged) epoch's
    registered event count.

    The rule asks in that order and stops at the first that holds, so an epoch with no placement
    is never asked whether its placements were drawn, and one whose placements were not all drawn
    is never asked for its baselines: it has no complete pseudo-event sets to count them on.

    Parameters
    ----------
    event_counts
        The roster epochs in chronological order, each with its registered event count.
    smallest_baselines
        For a candidate epoch (its member labels), the fewest §4.5-matched baselines among its
        pseudo-event sets. The producer computes it from metadata: the sets' dates and the match
        criteria read no value. ``None`` applies the event-count rule alone, and ``placeable``.
    placeable
        For a candidate epoch, whether every one of its registered events has a possible placement
        within it, enumerated from metadata
        (:func:`gcpsig.controls.runners.shuffled_event.first_placement`). ``None`` asks nothing.
    drawn
        For a candidate epoch, whether every one of its seeded placements was drawn: none gave up
        (:class:`gcpsig.controls.runners.shuffled_event.PlacementNotDrawnError`). The seeds are
        fixed, so it is decided from metadata. ``None`` asks nothing.

    Returns
    -------
    tuple of MergedEpoch, tuple of MergeStep
        The epochs the check tests, in chronological order; and each merge, in the order made.

    Raises
    ------
    ValueError
        If no epoch is given, a label repeats or contains ``+`` (the join character, so a merged
        label could equal another epoch's; review, chunk 5, seams S2), a count or a baseline count
        is negative, or the epochs merged into one still cannot be tested.
    TypeError
        If a label is not a string, a count or a baseline count not an integer, or ``placeable``
        or ``drawn`` returns anything but a bool.
    """
    if not event_counts:
        raise ValueError("event_counts is empty: there is no epoch to merge")
    labels = [label for label, _ in event_counts]
    for label, count in event_counts:
        if not isinstance(label, str):
            raise TypeError(f"epoch labels must be strings; got {label!r}")
        if MERGED_SEPARATOR in label:
            raise ValueError(f"epoch label {label!r} contains '+', the merged-label separator")
        if isinstance(count, bool) or not isinstance(count, (int, np.integer)):
            raise TypeError(f"epoch {label!r}: the event count must be an integer; got {count!r}")
        if count < 0:
            raise ValueError(f"epoch {label!r} has a negative event count, {count}")
    if len(set(labels)) != len(labels):
        raise ValueError(f"epoch labels repeat: {labels}")

    def too_small(members: list[str], n_events: int) -> str | None:
        """Return why the epoch cannot be tested, or ``None`` where it can."""
        if n_events < MIN_EPOCH_EVENTS:
            return TOO_FEW_EVENTS
        if placeable is not None:
            ok = placeable(tuple(members))
            if not isinstance(ok, bool):
                raise TypeError(f"placeable{tuple(members)} must be a bool; got {ok!r}")
            if not ok:
                return NO_PLACEMENT
        if drawn is not None:
            every = drawn(tuple(members))
            if not isinstance(every, bool):
                raise TypeError(f"drawn{tuple(members)} must be a bool; got {every!r}")
            if not every:
                return NOT_DRAWN
        if smallest_baselines is None:
            return None
        n_b = smallest_baselines(tuple(members))
        if isinstance(n_b, bool) or not isinstance(n_b, (int, np.integer)):
            raise TypeError(f"smallest_baselines{tuple(members)} must be an integer; got {n_b!r}")
        if n_b < 0:
            raise ValueError(f"smallest_baselines{tuple(members)} is negative, {n_b}")
        if n_b < MIN_SET_BASELINES:
            return TOO_FEW_BASELINES
        if permutation_group_size(n_events, int(n_b)) < MIN_PERMUTATION_GROUP:
            return TOO_FEW_LABELINGS
        return None

    groups: list[tuple[list[str], int]] = [([label], int(count)) for label, count in event_counts]
    steps: list[MergeStep] = []
    while True:
        found = next(
            ((i, why) for i, (m, n) in enumerate(groups) if (why := too_small(m, n)) is not None),
            None,
        )
        if found is None:
            break
        small, reason = found
        if len(groups) == 1:
            members, n = groups[0]
            raise ValueError(
                f"the epochs merged into one ({'+'.join(members)}, {n} events) still cannot be "
                f"tested ({reason})"
            )
        target = small + 1 if small == 0 else small - 1
        steps.append(MergeStep(tuple(groups[small][0]), reason, tuple(groups[target][0])))
        lo, hi = sorted((small, target))
        groups[lo : hi + 1] = [(groups[lo][0] + groups[hi][0], groups[lo][1] + groups[hi][1])]
    return tuple(MergedEpoch(members=tuple(m), n_events=n) for m, n in groups), tuple(steps)


@dataclass(frozen=True, eq=False)
class EpochReplicate:
    """One pseudo-event set and its matched baselines, drawn inside one roster epoch.

    ``eq=False``: the fields are arrays, so a generated ``__eq__`` would raise on their ambiguous
    truth value (``tests/audit/test_numpy_dataclass_equality.py``).

    Raw (c = 1) §5.1 sub-path features, as Test A's feature entry takes them, one row per window:
    the epoch's registered event count of pseudo-event windows, and up to §4.5's 10 matched
    baselines each. ``sub_window_tau`` is the τ_s the producer built them at, which
    :func:`run_era_check` requires to be the headline 3 s: a whole-window or τ_s = 15 stack has the
    same dimension, and on the same windows gave the opposite verdict (review, chunk 5, seams S1).
    The caller builds them. On real data that is §6.8.2's shuffled-event construction, each
    pseudo-event placed within its epoch and matched by §4.5 on the whole main set (amendment
    2026-12-05, second entry): :func:`gcpsig.controls.era_freeze.epoch_replicate` builds one from a
    frozen placement, and ``scripts/study1_era_check.py`` runs it. In tests it is
    :func:`gcpsig.controls.runners.era_uniformity.synthetic_epoch_replicates`.
    """

    event_features: npt.NDArray[np.float64]
    baseline_features: npt.NDArray[np.float64]
    sub_window_tau: int
    #: The windows' length in seconds. A 30-s or 300-s stack has the same feature dimension as a
    #: 900-s one, and on the same imbalance a 30-s stack passed where a 900-s one failed; the
    #: check echoed T = 900 for either (review, chunk 5, linear L2).
    window_seconds: int


@dataclass(frozen=True)
class EpochVerdict:
    """One epoch's verdict: Test A's null p-values against §6.8.1/§6.8.2's two-part rule."""

    epoch: str
    p_values: tuple[float, ...]
    ks: KSResult
    type_i: TypeIRateCheck
    passed: bool


@dataclass(frozen=True)
class EraCheckResult:
    """§7.8-D2 mitigation (i)'s verdict over every epoch.

    ``adopt_era_augmented_match`` is the pre-committed response: when any epoch fails, the frozen
    roster epoch joins the §4.5 match before the headline run (§10; amendment 2026-10-01, second
    entry). No outcome is demoted, and lock-in is not involved.

    ``meets_floors`` is whether every epoch had at least :data:`ERA_CHECK_REPLICATE_FLOOR`
    replicates and B was at least 10,000. A run below either, admitted by an
    ``exploratory_reason``, returns the same decision fields as the registered check, and nothing
    downstream gates on the difference (§10: lock-in is not involved), so the result carries it
    (review, chunk 5, invariants I5).

    ``registered`` is whether the whole configuration was the registered one: both floors met, and
    α = 0.05, L = 5, T = 900 s, the seed ``RNG_SEED`` and a c on the §9.1 grid. Without an
    ``exploratory_reason`` each of those is refused if off its registered value; with one, the
    run proceeds and this reads False (α, depth, T and the seed were unguarded, and α alone flipped
    the verdict with ``meets_floors`` true; review, chunk 5, linear L1). Only a result with
    ``registered`` true is the check §7.8-D2 commits to.
    """

    epochs: tuple[EpochVerdict, ...]
    passed: bool
    failing_epochs: tuple[str, ...]
    adopt_era_augmented_match: bool
    meets_floors: bool
    registered: bool
    config_echo: Mapping[str, Any]


def era_check_seed(epoch: str, replicate: int, *, seed: int | None = None) -> int:
    """Return the Test-A permutation seed of an epoch's replicate.

    The master seed (``None`` is ``RNG_SEED``), :data:`_ERA_CHECK_SALT` and the label's blake2b
    key make the epoch's sequence; replicate ``r`` is its ``r``-th spawned child, which does not
    depend on how many replicates the epoch has. The label enters through blake2b, never
    ``hash()``, which Python salts per process.

    Raises
    ------
    TypeError
        If ``epoch`` is not a string.
    ValueError
        If ``replicate`` is negative.
    """
    if not isinstance(epoch, str):
        raise TypeError(f"epoch labels must be strings; got {epoch!r}")
    if isinstance(replicate, bool) or replicate < 0:
        raise ValueError(f"a replicate is a non-negative integer; got {replicate!r}")
    master = int(RNG_SEED if seed is None else seed)
    key = int.from_bytes(hashlib.blake2b(epoch.encode(), digest_size=4).digest(), "big")
    child = np.random.SeedSequence([master, _ERA_CHECK_SALT, key], spawn_key=(int(replicate),))
    return int(child.generate_state(1, dtype=np.uint32)[0])


def _check_config(
    *,
    c_phi: float,
    depth: int,
    T_seconds: int,
    B: int,
    alpha: float,
    seed: int | None,
    exploratory_reason: str | None,
) -> None:
    """Refuse a configuration the check does not run without a reason (:func:`run_era_check`)."""
    context = "§7.8-D2 era check (Test A)"
    require_prereg_permutations(B, context=context, exploratory_reason=exploratory_reason)
    if not 0.0 < alpha < 1.0:
        raise ValueError(f"alpha must lie in (0, 1); got {alpha}")
    if not (math.isfinite(c_phi) and c_phi > 0.0):
        raise ValueError(f"c_phi must be positive and finite; got {c_phi}")
    if exploratory_reason is None:
        require_prereg_c(c_phi, context=context)
        off = [
            f"{name} = {value!r} (registered {want!r})"
            for name, value, want in (
                ("alpha", alpha, DEFAULT_KS_ALPHA),
                ("depth", depth, HEADLINE_DEPTH),
                ("T_seconds", T_seconds, ERA_CHECK_T_SECONDS),
                ("seed", RNG_SEED if seed is None else seed, RNG_SEED),
            )
            if value != want
        ]
        if off:
            raise ProtocolViolationError(
                f"{context}: {', '.join(off)}; pass exploratory_reason to run it anyway"
            )


def _check_epochs(
    given: Mapping[str, Sequence[Any]], plan: Sequence[MergedEpoch], exploratory_reason: str | None
) -> list[str]:
    """Refuse epochs that are not exactly the plan's, or short of the floor; return the plan's."""
    if not given:
        raise ValueError("replicates_by_epoch is empty: the check needs at least one epoch")
    for epoch in given:
        if not isinstance(epoch, str):
            raise TypeError(f"epoch labels must be strings; got {epoch!r}")
    epochs = [m.label for m in plan]
    if len(set(epochs)) != len(epochs):
        raise ValueError(f"the plan repeats a label: {epochs}")
    # An empty plan, or a plan epoch below MIN_EPOCH_EVENTS, needs no guard of its own: the first
    # cannot match a non-empty mapping, and the second's replicates must have exactly that many
    # event rows, which the two-row minimum refuses (both guards existed and could not be told
    # apart from their absence; round-4 power check).
    if set(epochs) != set(given):
        raise ValueError(f"the epochs given, {sorted(given)}, are not the plan's, {epochs}")
    for epoch in epochs:
        n = len(given[epoch])
        if n == 0:
            raise ValueError(f"epoch {epoch!r} has no replicates")
        if n < ERA_CHECK_REPLICATE_FLOOR and exploratory_reason is None:
            raise ProtocolViolationError(
                f"epoch {epoch!r} has {n} replicates, below the registered floor of "
                f"{ERA_CHECK_REPLICATE_FLOOR}; pass exploratory_reason to run it anyway"
            )
    return epochs


def check_epoch_replicate(
    rep: EpochReplicate,
    *,
    where: str,
    n_events: int,
    T_seconds: int = ERA_CHECK_T_SECONDS,
    depth: int = HEADLINE_DEPTH,
) -> None:
    """Refuse a replicate the check cannot score (:func:`run_era_check`'s replicate contract).

    Raises
    ------
    ValueError
        If its windows are not ``T_seconds`` long, its features are not at the headline τ_s or at
        ``depth``'s dimension, a side has fewer than two rows or a non-finite feature, its event
        count is not ``n_events``, it has more than §4.5's 10 baselines an event, or its
        permutation group is below :data:`MIN_PERMUTATION_GROUP`.
    """
    dim = sum(N_CHANNELS**n for n in range(1, depth + 1))
    if rep.window_seconds != T_seconds:
        raise ValueError(
            f"{where}: windows of {rep.window_seconds} s, but the check reads T_seconds = "
            f"{T_seconds}"
        )
    if rep.sub_window_tau != SUBPATH_TAU_HEADLINE:
        raise ValueError(
            f"{where}: features at tau_s = {rep.sub_window_tau}; the check reads Test A "
            f"at the headline tau_s = {SUBPATH_TAU_HEADLINE}"
        )
    for side, arr in (("event", rep.event_features), ("baseline", rep.baseline_features)):
        a = np.asarray(arr)
        if a.ndim != 2 or a.shape[0] < 2 or a.shape[1] != dim:
            raise ValueError(
                f"{where}: {side} features must be (n >= 2, {dim}) at depth {depth}; "
                f"got shape {a.shape}"
            )
        if not np.all(np.isfinite(a)):
            raise ValueError(f"{where}: non-finite {side} feature")
    n_ev, n_bl = len(rep.event_features), len(rep.baseline_features)
    if n_ev != n_events:
        raise ValueError(f"{where}: {n_ev} pseudo-events, but the epoch registers {n_events}")
    if n_bl > N_BASELINE * n_ev:
        raise ValueError(f"{where}: {n_bl} baselines, more than §4.5's {N_BASELINE} per event")
    if permutation_group_size(n_ev, n_bl) < MIN_PERMUTATION_GROUP:
        raise ValueError(
            f"{where}: {permutation_group_size(n_ev, n_bl)} distinct labelings, fewer than "
            f"{MIN_PERMUTATION_GROUP}; the K-S conjunct fails a calibrated test there. "
            "Merge the epoch (merge_small_epochs, smallest_baselines)"
        )


def epoch_replicate_p(
    rep: EpochReplicate,
    *,
    epoch: str,
    replicate: int,
    c_phi: float,
    depth: int = HEADLINE_DEPTH,
    T_seconds: int = ERA_CHECK_T_SECONDS,
    B: int = B_PREREG,
    seed: int | None = None,
    exploratory_reason: str | None = None,
) -> float:
    """Return one replicate's Test A p, as :func:`run_era_check` scores it.

    Test A on the replicate's features: the φ-weighted features at the given c and depth, the
    linear kernel's unbiased MMD², ``B`` permutations seeded by :func:`era_check_seed`, the
    Phipson–Smyth p. The caller validates the replicate first (:func:`check_epoch_replicate`).

    **The engine is the era check's own** (the owner's decision of 2026-12-06,
    ``docs/preregistration_design_notes.md`` 2026-12-06, fifth entry, item 3): Test A's
    statistic and permutation draws, each draw's statistic formed from sufficient sums
    (:func:`gcpsig.mmd.permutation.linear_sum_permutation_test`) where Test A's feature entry
    (:func:`gcpsig.supervised.test_a.run_test_a_on_features`) rebuilds three Grams a draw. The p
    is that entry's, draw for draw: the same seed and shuffles, the same observed statistic, and
    every draw near it evaluated as that entry evaluates it (``docs/optimization_ledger.md`` row
    26). It was the same in the real check and in §9.5's calibration of E, so §9.5 would have
    calibrated the check as it runs; §9.5 is retired (amendment 2026-12-08, seventh entry).
    Headline Test A keeps its own engine. The refusals are that entry's, in its
    order: the B floor, the depth, c, then the features' dimension.

    Raises
    ------
    ProtocolViolationError
        If ``B`` is below the floor without an ``exploratory_reason``.
    ValueError
        If ``depth`` is not a locked depth, ``c_phi`` is not positive and finite, a side's
        features are not at ``depth``'s dimension, or as the engine refuses (fewer than two rows a
        side, a non-finite statistic).
    """
    del T_seconds  # metadata in Test A's result; the p does not read it
    require_prereg_permutations(
        B,
        context="§7.8-D2 era check (Test A by sufficient sums)",
        exploratory_reason=exploratory_reason,
    )
    if depth not in LOCKED_DEPTHS:
        raise ValueError(f"depth must be one of {sorted(LOCKED_DEPTHS)}; got depth={depth}")
    if not (math.isfinite(c_phi) and c_phi > 0.0):
        raise ValueError(f"c_phi must be positive and finite; got {c_phi}")
    X = phi_weight(rep.event_features, c=c_phi, n_channels=N_CHANNELS, depth=depth)
    Y = phi_weight(rep.baseline_features, c=c_phi, n_channels=N_CHANNELS, depth=depth)
    result = linear_sum_permutation_test(X, Y, B, seed=era_check_seed(epoch, replicate, seed=seed))
    return float(result.p_value)


def era_check_verdict(
    p_values_by_epoch: Mapping[str, Sequence[float]],
    *,
    plan: Sequence[MergedEpoch],
    c_phi: float,
    depth: int = HEADLINE_DEPTH,
    T_seconds: int = ERA_CHECK_T_SECONDS,
    B: int = B_PREREG,
    alpha: float = DEFAULT_KS_ALPHA,
    seed: int | None = None,
    exploratory_reason: str | None = None,
) -> EraCheckResult:
    """§7.8-D2's verdict from each epoch's replicate p-values, in replicate order.

    The second half of :func:`run_era_check`: the same configuration and epoch checks, the
    §6.8.1/§6.8.2 rule per epoch, unadjusted across epochs, and the result. A p-value stream must
    be the one :func:`epoch_replicate_p` gives, replicate ``r`` at position ``r``.

    Raises
    ------
    ProtocolViolationError, ValueError, TypeError
        As :func:`run_era_check` refuses the configuration and the epochs, and as
        :func:`gcpsig.controls.runners.null_stream.null_stream_rule` refuses a p-value.
    """
    _check_config(
        c_phi=c_phi,
        depth=depth,
        T_seconds=T_seconds,
        B=B,
        alpha=alpha,
        seed=seed,
        exploratory_reason=exploratory_reason,
    )
    epochs = _check_epochs(p_values_by_epoch, plan, exploratory_reason)
    master_seed = int(RNG_SEED if seed is None else seed)
    verdicts: list[EpochVerdict] = []
    for epoch in epochs:
        p_values = tuple(float(p) for p in p_values_by_epoch[epoch])
        # §6.8.1/§6.8.2's rule, from its one source (review, chunk 5, reuse R3).
        rule = null_stream_rule(p_values, alpha=alpha)
        verdicts.append(
            EpochVerdict(
                epoch=epoch, p_values=p_values, ks=rule.ks, type_i=rule.rate, passed=rule.passed
            )
        )
    failing = tuple(v.epoch for v in verdicts if not v.passed)
    meets_floors = B >= B_PREREG and all(
        len(p_values_by_epoch[e]) >= ERA_CHECK_REPLICATE_FLOOR for e in epochs
    )
    registered = (
        meets_floors
        and alpha == DEFAULT_KS_ALPHA
        and depth == HEADLINE_DEPTH
        and T_seconds == ERA_CHECK_T_SECONDS
        and master_seed == RNG_SEED
        and float(c_phi) in LOCKED_PHI_C_GRID
    )
    return EraCheckResult(
        epochs=tuple(verdicts),
        passed=not failing,
        failing_epochs=failing,
        adopt_era_augmented_match=bool(failing),
        meets_floors=meets_floors,
        registered=registered,
        config_echo={
            "c_phi": c_phi,
            "depth": depth,
            "T_seconds": T_seconds,
            "B": B,
            "alpha": alpha,
            "seed": master_seed,
            "sub_window_tau": SUBPATH_TAU_HEADLINE,
            "plan": [[list(m.members), m.n_events] for m in plan],
            "n_replicates_by_epoch": {e: len(p_values_by_epoch[e]) for e in epochs},
            "exploratory_reason": exploratory_reason,
        },
    )


def run_era_check(
    replicates_by_epoch: Mapping[str, Sequence[EpochReplicate]],
    *,
    plan: Sequence[MergedEpoch],
    c_phi: float,
    depth: int = HEADLINE_DEPTH,
    T_seconds: int = ERA_CHECK_T_SECONDS,
    B: int = B_PREREG,
    alpha: float = DEFAULT_KS_ALPHA,
    seed: int | None = None,
    exploratory_reason: str | None = None,
) -> EraCheckResult:
    """§7.8-D2 mitigation (i): per epoch, Test A's null p-values must look uniform.

    For each roster epoch, every replicate's pseudo-event set is scored by Test A
    (:func:`epoch_replicate_p`: linear kernel, the given c, B = 10,000 by default, its draws
    formed from sufficient sums with Test A's p), and the epoch's p-value stream is tested by
    §6.8.1/§6.8.2's rule: one-sample K–S against U(0, 1) at ``alpha`` and the binomial Type-I
    rate conjunct (:func:`gcpsig.controls.runners.null_stream.type_i_rate_check`). The check
    passes only if every epoch does. Each epoch's permutation seeds derive from the master seed
    and that epoch's own label (:func:`era_check_seed`), so its verdict does not depend on which
    other epochs are present or on the mapping's order (they derived from its sorted position;
    review, chunk 5, invariants I3). Epochs are reported in the plan's chronological order. Every
    input is validated against the plan before any replicate is scored: the epochs must be
    exactly the plan's, and each set must have its epoch's registered event count — on the same
    windows a 2-event set passed where the registered 10 failed (review, chunk 5, seams S2).

    It is :func:`era_check_verdict` applied to :func:`epoch_replicate_p` of every replicate, after
    :func:`check_epoch_replicate` has passed every one.

    Each epoch is read at the per-arm levels, **unadjusted across epochs** (the owner's decision on
    review finding I1; amendment 2026-10-01, fourth entry). A calibrated epoch fails with
    probability about 0.092 (:data:`CLEAN_EPOCH_FAILURE_RATE`), so a clean archive adopts the
    era-augmented match with probability about 1 − 0.908^E (:func:`clean_adoption_rate`): 0.38 at
    5 epochs, 0.61 at 10, 0.85 at 20. A false adoption tightens the
    match and costs matched-pool size, not validity; a Bonferroni level across 10 epochs would
    catch one epoch at twice nominal Type-I with probability 0.45 rather than 0.87
    (``docs/phase6_diagnostics.md`` 2026-10-01).

    Parameters
    ----------
    replicates_by_epoch
        The pseudo-event replicates of each epoch the check tests (:class:`EpochReplicate`), keyed
        by :attr:`MergedEpoch.label`. Each epoch needs at least :data:`ERA_CHECK_REPLICATE_FLOOR`
        replicates; every replicate needs τ_s = 3, windows of ``T_seconds``, exactly its epoch's
        ``n_events`` finite event windows, and between 2 and 10 × ``n_events`` finite baseline
        windows (§4.5's shortfall is allowed), at ``depth``'s feature dimension, with at least
        :data:`MIN_PERMUTATION_GROUP` distinct labelings (amendment 2026-10-01, fifth entry; this
        contract omitted the group floor; linear L4).
    plan
        The epochs the check tests, from :func:`merge_small_epochs`, in chronological order.
    c_phi
        The c §9.1 locked for Test A, which must be on the §9.1 grid unless an
        ``exploratory_reason`` is given, and is always positive and finite: at c = 0 every
        p-value is 1 and the check adopts the match from no information (seams S4).
    depth, T_seconds, B
        Test A's configuration; the registered values are the defaults (L = 5, T = 900 s,
        B = 10,000). ``T_seconds`` must equal every replicate's ``window_seconds``.
    alpha
        The K–S level, in (0, 1); registered 0.05. The rate conjunct uses its own registered α.
    seed
        The master seed; ``None`` is ``RNG_SEED``, the registered seed.
    exploratory_reason
        Required to run below the replicate floor or the B floor, at a c off the §9.1 grid, or at
        an α, L, T or seed other than the registered one; recorded in the echo.

    Returns
    -------
    EraCheckResult
        Per-epoch verdicts, the overall verdict, whether the era-augmented match is adopted,
        whether both floors were met, and whether the whole configuration was registered.

    Raises
    ------
    ProtocolViolationError
        Without an ``exploratory_reason``: if an epoch is below the replicate floor, ``B`` below
        the B floor, or α, L, T or the seed off its registered value.
    ValueError
        If the plan repeats a label; the epochs given are not exactly the plan's (so an empty plan
        is refused); a plan epoch is below :data:`MIN_EPOCH_EVENTS` (through the two-row
        minimum); an epoch has no replicates; ``alpha`` is not in (0, 1); ``c_phi`` is not
        positive and finite, or off the §9.1 grid without a reason; or a replicate breaks the
        shape, count, finiteness, τ_s, window-length or group-floor contract above.
    TypeError
        If ``exploratory_reason`` or an epoch label is not a string.

    References
    ----------
    - ``docs/pre_registration.md`` §7.8-D2 and §10, as amended 2026-10-01 (second, fourth, fifth
      and seventh entries); §4.5 (10 matched baselines per event).
    - Kolmogorov (1933), Smirnov (1948): the one-sample K–S test.
    """
    _check_config(
        c_phi=c_phi,
        depth=depth,
        T_seconds=T_seconds,
        B=B,
        alpha=alpha,
        seed=seed,
        exploratory_reason=exploratory_reason,
    )
    epochs = _check_epochs(replicates_by_epoch, plan, exploratory_reason)
    n_events = {m.label: m.n_events for m in plan}
    for epoch in epochs:
        for r, rep in enumerate(replicates_by_epoch[epoch]):
            check_epoch_replicate(
                rep,
                where=f"epoch {epoch!r}, replicate {r}",
                n_events=n_events[epoch],
                T_seconds=T_seconds,
                depth=depth,
            )
    p_values = {
        epoch: [
            epoch_replicate_p(
                rep,
                epoch=epoch,
                replicate=r,
                c_phi=c_phi,
                depth=depth,
                T_seconds=T_seconds,
                B=B,
                seed=seed,
                exploratory_reason=exploratory_reason,
            )
            for r, rep in enumerate(replicates_by_epoch[epoch])
        ]
        for epoch in epochs
    }
    return era_check_verdict(
        p_values,
        plan=plan,
        c_phi=c_phi,
        depth=depth,
        T_seconds=T_seconds,
        B=B,
        alpha=alpha,
        seed=seed,
        exploratory_reason=exploratory_reason,
    )


def pool_era_shares(
    event_epochs: Sequence[int], baseline_epochs: Sequence[Sequence[int]]
) -> tuple[float, ...]:
    """Return each event's share of its matched baselines that share its epoch: D2's era audit.

    The ragged form of :func:`gcpsig.controls.runners.era_uniformity.era_imbalance_audit`: §4.5's
    pools are short of ten for some events, so each row has its own length.

    Raises
    ------
    ValueError
        If the two do not have one row each, or a pool is empty.
    """
    if len(event_epochs) != len(baseline_epochs):
        raise ValueError(
            f"row mismatch: {len(event_epochs)} events vs {len(baseline_epochs)} pools"
        )
    shares = []
    for k, (epoch, pool) in enumerate(zip(event_epochs, baseline_epochs, strict=True)):
        if not pool:
            raise ValueError(f"event row {k} has no baseline to audit")
        shares.append(sum(1 for b in pool if b == epoch) / len(pool))
    return tuple(shares)
