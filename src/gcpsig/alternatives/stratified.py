"""Test A by stratum, and paired differences between strata: §6.9.1's and §6.9.3's shared statistic.

§6.9.1 runs Test A on each hardware family's eggs and §6.9.3 on each event category's events. Both
then difference the strata's MMD² pair by pair, put a 95% interval on each difference by a
**paired bootstrap over events**, and read one verdict from the intervals. This module is that
statistic. What a stratum is, and how its windows are built, is the caller's:
:mod:`gcpsig.alternatives.device_family` and :mod:`gcpsig.alternatives.event_category`.

**The bootstrap, as §6.9.1 writes it.** Each iteration resamples the event set with replacement
and recomputes every stratum's MMD² on the resampled events against their matched baselines; one
resample serves every stratum, which is what pairs the differences. The interval is the 2.5th and
97.5th percentiles of a difference's replicates.

**Two readings of that sentence are implemented, and one correction it does not name.**

- ``baselines="matched"`` (the default): an event drawn twice brings its baselines twice.
  ``baselines="fixed"``: every replicate reads the stratum's whole baseline sample, which is how
  §6.9.5's convention resamples (:mod:`gcpsig.mmd.bootstrap`).
- ``tie_corrected`` (off by default): each replicate less one constant, the shift duplicated draws
  put back in expectation over the resamples (Efron's bias correction, the correction §6.9.5's
  interval takes; :func:`_tie_shift`). §6.9.1 calls the bias small and says it largely cancels in a
  difference. On the event arm the constant is ``tr(Σ̂_X)/n``, the stratum's event rows'
  covariance at divisor n − 1 over their number n. Where baselines are resampled with their events
  (``matched``) it is taken at the event-cluster level: the per-event baseline sums' spread about
  their share of the baseline mean, and their covariance with the event's own row, enter it
  beside the event arm's trace. Until 2026-12-09 each replicate was taken less its own rows' trace
  at divisor n on each resampled arm, which left (2n − 1)/n² of the event arm's shift, and on the
  matched arm read baselines as independent rows, so with an event's baselines sharing a
  component (intra-class correlation 0.3) about a fifth of the shift stayed, at every stratum size
  (round 1's conformance F1; round 8's conformance F2). The owner's decision of 2026-12-08, item
  6(a); its amendment is 2026-12-08's thirteenth entry (drafted in
  ``docs/drafts/amendments_2026-12-08_A.md``).

**A stratum whose bootstrap cannot be read** (amendment 2026-12-08, twenty-third entry). A
resample can leave a stratum at the minimum an arm with fewer than two rows: a family whose
family-qualified baselines sit in a few events, and a resample drawing none of them. The unbiased
MMD² is undefined there, and §6.9.1 reads such a stratum as one under the minimum, on either window
rule: its interval is withheld and each pair it is in is ``underpowered``, its Δ kept as a
descriptive figure (:func:`compose_stratified`). The case is counted where the resamples are drawn,
from the arms' row counts (:func:`_short_resamples`; the period rule's
:func:`gcpsig.alternatives.period_battery.short_block_resamples`), never inferred from a
replicate that is not finite, so a stratum whose bootstrap can be read is never so read. Until
2026-12-10 :func:`compose_stratified` raised, and the battery run stopped with no record.

The default is the text as written. On a scratch model of the feature the four readings differ
little: with no effect anywhere the verdict read ``consistent`` in at most 1.3% of sets under any
of them, and with one effect in every stratum in 4.0% to 7.5% uncorrected and 2.5% to 3.5%
corrected (``docs/alternatives_diagnostics.md`` 2026-11-20, under the per-replicate correction of
the time). The reading is recorded with every result.

A replicate is computed from sums. With c_e the times event e is drawn, a stratum's resampled
event sum is ``Σ c_e x_e`` and its squared-norm sum ``Σ c_e ‖x_e‖²``, and likewise for its
baselines through each event's baseline sum, so 5,000 replicates are a handful of matrix products.

References
----------
- ``docs/pre_registration.md`` §6.9.1, §6.9.3 (the statistic and its decision rule), §6.9.5 and
  ``docs/amendments.md`` 2026-09-07 (the tie correction), §9.4 (the provisional minimums);
  2026-12-08 (thirteenth entry: the correction a constant, the matched arm's at the
  event-cluster level; twenty-third entry: a stratum whose bootstrap cannot be read is read as
  one under the minimum).
- Gretton, Borgwardt, Rasch, Schölkopf & Smola (2012), *A kernel two-sample test*, JMLR 13: the
  unbiased MMD² estimator.
- Efron & Tibshirani (1993), *An Introduction to the Bootstrap*: the percentile interval; ch. 10,
  the bootstrap estimate of bias, E*[θ̂*] − θ̂, that the tie correction subtracts.
- ``docs/alternatives_diagnostics.md`` 2026-11-20 (the readings of the bootstrap on a scratch
  model).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations
from typing import Any, Final, Literal

import numpy as np
import numpy.typing as npt

from gcpsig.mmd.statistic import linear_mmd_squared
from gcpsig.paths.features import phi_weight

F64 = npt.NDArray[np.float64]

#: §6.9.1's and §6.9.3's provisional minimum of contributing events a stratum (§9.4 verifies it).
MIN_EVENTS: Final[int] = 30
#: B_bs, the paired bootstrap's iterations.
N_BOOT: Final[int] = 5_000
#: The level the verdict reads, two-sided: §6.9.1's 95% interval. Under §7.7's Bonferroni
#: fallback the test reads at α/4 = 0.0125 (:func:`gcpsig.alternatives.attribution.per_test_alpha`).
ALPHA: Final[float] = 0.05
#: The interval's percentiles at :data:`ALPHA`: a two-sided 95%.
CI_PERCENTILES: Final[tuple[float, float]] = (2.5, 97.5)


def interval_percentiles(alpha: float) -> tuple[float, float]:
    """Return a two-sided interval's percentiles at ``alpha``: (2.5, 97.5) at 0.05, exactly.

    Raises
    ------
    ValueError
        If ``alpha`` is not in (0, 1).
    """
    if not 0.0 < alpha < 1.0:
        raise ValueError(f"alpha must lie in (0, 1); got {alpha}")
    low = 100.0 * alpha / 2.0
    return low, 100.0 - low


#: The three verdicts a pair or a test can read.
CONSISTENT: Final[str] = "consistent"
NOT_SUPPORTED: Final[str] = "not_supported"
UNDERPOWERED: Final[str] = "underpowered"

BaselineResampling = Literal["matched", "fixed"]


@dataclass(frozen=True, eq=False)
class StratumContrast:
    """One stratum's contrast: its contributing events' features and their matched baselines'.

    ``eq=False`` because it carries arrays.

    Attributes
    ----------
    name
        The stratum's name: a hardware family, or an event category.
    event_ids
        The event each row of ``events`` belongs to. An event contributes at most one row.
    baseline_event_ids
        The event each row of ``baselines`` was matched to.
    events, baselines
        Raw (c = 1) §5.1 features, one row a window.
    """

    name: str
    event_ids: tuple[int, ...]
    baseline_event_ids: tuple[int, ...]
    events: F64
    baselines: F64


@dataclass(frozen=True)
class PairDifference:
    """One pair of strata: the difference of their MMD², its interval and what it reads.

    ``interval`` and ``excludes_zero`` are ``None`` where a stratum of the pair has fewer than the
    minimum of contributing events: the difference is then descriptive, as §6.9.1 says.
    """

    first: str
    second: str
    delta: float | None
    interval: tuple[float, float] | None
    excludes_zero: bool | None
    status: str


@dataclass(frozen=True)
class StratifiedResult:
    """What §6.9.1 or §6.9.3 reports: each stratum's MMD², each pair's difference, the verdict.

    ``rejected`` is ``True`` where the verdict is ``consistent``: the sharp null, every interval
    containing zero, is rejected, as :class:`~gcpsig.alternatives.timing_archive.TimingArchiveResult`
    reads its own.
    """

    control_id: str
    verdict: str
    rejected: bool
    strata: tuple[str, ...]
    contributing_events: Mapping[str, int]
    mmd2: Mapping[str, float | None]
    #: Each stratum's own interval from the same resamples, for §6.9.1's figure; ``None`` under the
    #: minimum.
    mmd2_interval: Mapping[str, tuple[float, float] | None]
    pairs: tuple[PairDifference, ...]
    #: Each stratum at the minimum whose bootstrap cannot be read, with how many of the
    #: ``n_boot`` resamples left it an arm of fewer than two rows: read as a stratum under the
    #: minimum (amendment 2026-12-08, twenty-third entry). Empty where every such stratum is read.
    unreadable: Mapping[str, int]
    min_events: int
    n_boot: int
    depth: int
    c_phi: float
    baselines: str
    tie_corrected: bool
    criterion: Mapping[str, Any]
    #: The level the pairs' intervals were read at (§7.7's fallback reads α/4).
    alpha: float = ALPHA


@dataclass(frozen=True, eq=False)
class _Sums:
    """A stratum's per-event sums over the event set's positions, φ-weighted."""

    present: F64
    x: F64
    xx: F64
    count_y: F64
    y: F64
    yy: F64


def _sums(stratum: StratumContrast, position: Mapping[int, int], depth: int, c_phi: float) -> _Sums:
    """Lay one stratum's rows over the event set: its event rows, and each event's baseline sums.

    Raises
    ------
    ValueError
        If an event has two rows, a row names an event outside the event set, or the feature
        arrays disagree with their owners.
    """
    if len(set(stratum.event_ids)) != len(stratum.event_ids):
        raise ValueError(f"{stratum.name}: an event contributes more than one row")
    if stratum.events.shape[0] != len(stratum.event_ids) or stratum.baselines.shape[0] != len(
        stratum.baseline_event_ids
    ):
        raise ValueError(f"{stratum.name}: the rows and their owners differ in number")
    strangers = (set(stratum.event_ids) | set(stratum.baseline_event_ids)) - set(position)
    if strangers:
        raise ValueError(f"{stratum.name}: events {sorted(strangers)[:5]} are not in the event set")
    x = phi_weight(stratum.events, c=c_phi, depth=depth)
    y = phi_weight(stratum.baselines, c=c_phi, depth=depth)
    n, dim = len(position), x.shape[1]
    out = _Sums(
        present=np.zeros(n),
        x=np.zeros((n, dim)),
        xx=np.zeros(n),
        count_y=np.zeros(n),
        y=np.zeros((n, dim)),
        yy=np.zeros(n),
    )
    rows = np.asarray([position[e] for e in stratum.event_ids], dtype=np.intp)
    out.present[rows] = 1.0
    out.x[rows] = x
    out.xx[rows] = np.einsum("ij,ij->i", x, x)
    owners = np.asarray([position[e] for e in stratum.baseline_event_ids], dtype=np.intp)
    np.add.at(out.count_y, owners, 1.0)
    np.add.at(out.y, owners, y)
    np.add.at(out.yy, owners, np.einsum("ij,ij->i", y, y))
    return out


def _tie_shift(sums: _Sums, *, baselines: BaselineResampling) -> float:
    """Return the tie correction: the shift resampling events with replacement adds to MMD².

    Efron's bias correction (Efron & Tibshirani 1993, ch. 10): E*[θ̂*] − θ̂, the bootstrap mean of
    the replicates' unbiased MMD² less the stratum's own, one constant for every replicate. With
    the stratum's n event rows x_e, x̄ their mean, and (``matched``) the M baselines resampled
    with their events, Y_e the sum of event e's k_e baseline rows and ȳ the baseline rows' mean:

    - ``Σ ‖x_e − x̄‖² / (n(n − 1))``, the event arm's ``tr(Σ̂_X)/n`` at divisor n − 1;
    - with ``matched``, ``+ Σ ‖Y_e − k_e ȳ‖² / (M(M − 1))``, the baseline arm's at the cluster level,
      which a shared component of an event's baselines enlarges;
    - with ``matched``, ``− 2 Σ ⟨x_e − x̄, Y_e − k_e ȳ⟩ / (nM)``, the cross term's: an event and its
      own baselines are drawn together, so their covariance enters the cross sum's resamples.

    Exact, to rounding, wherever a replicate's arm sizes cannot vary: the stratum holding every
    event of the set, each with the same number of baselines (with ``fixed``, the event arm is
    exact for any stratum: given how many of its events a resample draws, they are drawn
    uniformly). Where they vary, the stratum a subset of the set or the k_e unequal, the
    replicates are ratios of random sums and no constant is exact; the residual is of second
    order: 1% and 5% of the shift at six events, every resample enumerated
    (``tests/alternatives/test_stratified.py``), and within 0.008 of it at 30 to 300 events of a
    465-event set whose baselines share a component (round 8's conformance harness, re-run
    2026-12-09). ``nan`` where the stratum has fewer than two event rows or, with ``matched``,
    two baseline rows: it has no MMD² (:func:`stratum_mmd2`) for a shift to be read against, so
    its corrected replicates are left not finite. Under the battery's minimums (:data:`MIN_EVENTS`,
    which K may raise and not lower) :func:`compose_stratified` reads no interval for a stratum
    that small.
    """
    n = float(sums.present.sum())
    if n < 2.0:
        return float("nan")
    x_bar = (sums.present @ sums.x) / n
    centred_x = (sums.x - x_bar[None, :]) * sums.present[:, None]
    shift = float(np.einsum("ij,ij->", centred_x, centred_x)) / (n * (n - 1.0))
    if baselines == "fixed":
        return shift
    m = float(sums.count_y.sum())
    if m < 2.0:
        return float("nan")
    y_bar = sums.y.sum(axis=0) / m
    centred_y = sums.y - sums.count_y[:, None] * y_bar[None, :]
    shift += float(np.einsum("ij,ij->", centred_y, centred_y)) / (m * (m - 1.0))
    shift -= 2.0 * float(np.einsum("ij,ij->", centred_x, centred_y)) / (n * m)
    return shift


def _replicates(
    sums: _Sums, counts: F64, *, baselines: BaselineResampling, tie_corrected: bool
) -> F64:
    """Return a stratum's MMD² on each row of ``counts``: how often each event is drawn.

    The unbiased estimator on the resampled rows, duplicates read as distinct draws as §6.9.1
    states, less :func:`_tie_shift` where ``tie_corrected``. Not finite where a replicate leaves an
    arm with fewer than two rows: the estimator divides by n (n − 1).
    """
    n_x = counts @ sums.present
    s_x = counts @ sums.x
    q_x = counts @ sums.xx
    if baselines == "matched":
        n_y, s_y, q_y = counts @ sums.count_y, counts @ sums.y, counts @ sums.yy
    else:
        ones = np.ones(counts.shape[0])
        n_y = ones * sums.count_y.sum()
        s_y = ones[:, None] * sums.y.sum(axis=0)[None, :]
        q_y = ones * sums.yy.sum()
    norm_x = np.einsum("ij,ij->i", s_x, s_x)
    norm_y = np.einsum("ij,ij->i", s_y, s_y)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = (
            (norm_x - q_x) / (n_x * (n_x - 1.0))
            + (norm_y - q_y) / (n_y * (n_y - 1.0))
            - 2.0 * np.einsum("ij,ij->i", s_x, s_y) / (n_x * n_y)
        )
    if tie_corrected:
        out = out - _tie_shift(sums, baselines=baselines)
    return np.asarray(out, dtype=np.float64)


def _short_resamples(sums: _Sums, counts: F64, *, baselines: BaselineResampling) -> int:
    """Return how many rows of ``counts`` leave the stratum an arm with fewer than two rows.

    The event arm holds ``counts @ present`` rows; the baseline arm ``counts @ count_y`` where its
    baselines follow their events (``matched``), and every baseline row of the stratum where they
    are held fixed. The unbiased estimator divides each arm's sum by n (n − 1)
    (:func:`_replicates`), so where either is under two the replicate is undefined, and §6.9.1
    reads the stratum as one under the minimum (amendment 2026-12-08, twenty-third entry).
    """
    n_x = counts @ sums.present
    if baselines == "matched":
        n_y = counts @ sums.count_y
    else:
        n_y = np.full(counts.shape[0], sums.count_y.sum())
    return int(np.count_nonzero((n_x < 2.0) | (n_y < 2.0)))


def bootstrap_counts(n_events: int, n_boot: int, seed: int) -> F64:
    """Return how often each event is drawn in each bootstrap resample of the event set.

    Each of ``n_boot`` resamples draws ``n_events`` events with replacement.
    """
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, n_events, size=(n_boot, n_events))
    flat = (draws + n_events * np.arange(n_boot)[:, None]).ravel()
    counts = np.bincount(flat, minlength=n_boot * n_events).reshape(n_boot, n_events)
    return np.asarray(counts, dtype=np.float64)


def _weighted(stratum: StratumContrast, *, depth: int, c_phi: float) -> tuple[F64, F64]:
    """Return a stratum's φ-weighted event and baseline rows, as its statistic reads them."""
    return (
        phi_weight(stratum.events, c=c_phi, depth=depth),
        phi_weight(stratum.baselines, c=c_phi, depth=depth),
    )


def stratum_mmd2(stratum: StratumContrast, *, depth: int, c_phi: float) -> float | None:
    """Return a stratum's Test A statistic: the unbiased linear MMD² of its φ-weighted features.

    ``None`` where the stratum has fewer than two events or two baselines, which the estimator
    needs.
    """
    if min(stratum.events.shape[0], stratum.baselines.shape[0]) < 2:
        return None
    return float(linear_mmd_squared(*_weighted(stratum, depth=depth, c_phi=c_phi)))


def stratum_term_scale(stratum: StratumContrast, *, depth: int, c_phi: float) -> float:
    """Return a bound on each of :func:`stratum_mmd2`'s three terms: the larger arm's mean ‖x‖².

    Each term is a mean of inner products of φ-weighted rows, and ``|⟨x, y⟩| ≤ (‖x‖² + ‖y‖²) / 2``,
    so none exceeds the larger of the two arms' mean squared norms. MMD² is their difference, and
    its rounding error scales with them, not with it: the unit a tie between two computations of
    one stratum's MMD² is read in (:func:`gcpsig.alternatives.battery_run.network_tie_failure`).
    """
    events, baselines = _weighted(stratum, depth=depth, c_phi=c_phi)
    return max(
        float(np.mean(np.einsum("ij,ij->i", events, events))),
        float(np.mean(np.einsum("ij,ij->i", baselines, baselines))),
    )


def paired_bootstrap(
    strata: Sequence[StratumContrast],
    event_ids: Sequence[int],
    *,
    depth: int,
    c_phi: float,
    n_boot: int = N_BOOT,
    seed: int,
    baselines: BaselineResampling = "matched",
    tie_corrected: bool = False,
) -> dict[str, F64]:
    """Return each stratum's MMD² on every resample of the event set, one resample for all strata.

    Parameters
    ----------
    strata
        The strata, each with its contributing events' rows and their baselines'.
    event_ids
        The event set that is resampled: the headline contrast's events. A stratum's events are
        among them, and an event a stratum lacks contributes nothing to it when drawn.
    depth, c_phi
        The signature depth of the features and the φ-scaling c, as §6.1 locks them.
    n_boot, seed
        The iterations, and the seed of the resampling.
    baselines, tie_corrected
        The reading of the bootstrap (module docstring).

    Raises
    ------
    ValueError
        If the event set repeats an event, ``n_boot`` is not positive, ``baselines`` is unknown,
        two strata share a name, or a stratum's rows do not fit the event set.
    """
    replicates, _ = _paired_bootstrap(
        strata,
        event_ids,
        depth=depth,
        c_phi=c_phi,
        n_boot=n_boot,
        seed=seed,
        baselines=baselines,
        tie_corrected=tie_corrected,
    )
    return replicates


def _paired_bootstrap(
    strata: Sequence[StratumContrast],
    event_ids: Sequence[int],
    *,
    depth: int,
    c_phi: float,
    n_boot: int,
    seed: int,
    baselines: BaselineResampling,
    tie_corrected: bool,
) -> tuple[dict[str, F64], dict[str, int]]:
    """Return :func:`paired_bootstrap`'s replicates, and each stratum's short resamples.

    The second is :func:`_short_resamples` on the same draws: how many left the stratum an arm of
    fewer than two rows, which :func:`compose_stratified` reads.

    Raises
    ------
    ValueError
        As :func:`paired_bootstrap`.
    """
    if len(set(event_ids)) != len(event_ids):
        raise ValueError("the event set repeats an event")
    if n_boot < 1:
        raise ValueError(f"n_boot must be positive; got {n_boot}")
    if baselines not in ("matched", "fixed"):
        raise ValueError(f"baselines must be 'matched' or 'fixed'; got {baselines!r}")
    if len({s.name for s in strata}) != len(strata):
        raise ValueError("two strata share a name")
    position = {event: i for i, event in enumerate(event_ids)}
    counts = bootstrap_counts(len(event_ids), n_boot, seed)
    replicates: dict[str, F64] = {}
    short: dict[str, int] = {}
    for stratum in strata:
        sums = _sums(stratum, position, depth, c_phi)
        replicates[stratum.name] = _replicates(
            sums, counts, baselines=baselines, tie_corrected=tie_corrected
        )
        short[stratum.name] = _short_resamples(sums, counts, baselines=baselines)
    return replicates, short


def decide(pairs: Sequence[PairDifference]) -> str:
    """Return the test's verdict from its pairs, by §6.9.1's rule.

    ``consistent`` if some pair's interval excludes zero with both strata at the minimum;
    otherwise ``underpowered`` if some stratum is under it; otherwise ``not_supported``.
    """
    statuses = {pair.status for pair in pairs}
    if CONSISTENT in statuses:
        return CONSISTENT
    if UNDERPOWERED in statuses or not pairs:
        return UNDERPOWERED
    return NOT_SUPPORTED


def run_stratified_test(
    strata: Sequence[StratumContrast],
    event_ids: Sequence[int],
    *,
    control_id: str,
    depth: int,
    c_phi: float,
    seed: int,
    n_boot: int = N_BOOT,
    min_events: int = MIN_EVENTS,
    baselines: BaselineResampling = "matched",
    tie_corrected: bool = False,
    alpha: float = ALPHA,
) -> StratifiedResult:
    """Run the stratified statistic: each stratum's MMD², each pair's difference, and the verdict.

    A pair with a stratum under ``min_events`` contributing events, or at it with a resample that
    left it an arm of fewer than two rows (amendment 2026-12-08, twenty-third entry), is
    ``underpowered`` and gets no interval; its difference is reported where both MMD² exist. Any
    other pair is ``consistent`` where its interval excludes zero and ``not_supported`` where it
    contains it.

    Raises
    ------
    ValueError
        As :func:`paired_bootstrap` and :func:`compose_stratified`.
    """
    replicates, short = _paired_bootstrap(
        strata,
        event_ids,
        depth=depth,
        c_phi=c_phi,
        n_boot=n_boot,
        seed=seed,
        baselines=baselines,
        tie_corrected=tie_corrected,
    )
    return compose_stratified(
        [s.name for s in strata],
        {s.name: len(s.event_ids) for s in strata},
        {s.name: stratum_mmd2(s, depth=depth, c_phi=c_phi) for s in strata},
        replicates,
        short_resamples=short,
        control_id=control_id,
        min_events=min_events,
        n_boot=n_boot,
        depth=depth,
        c_phi=c_phi,
        baselines=baselines,
        tie_corrected=tie_corrected,
        resampled="events",
        alpha=alpha,
    )


def compose_stratified(
    names: Sequence[str],
    contributing: Mapping[str, int],
    observed: Mapping[str, float | None],
    replicates: Mapping[str, F64],
    *,
    short_resamples: Mapping[str, int],
    control_id: str,
    min_events: int,
    n_boot: int,
    depth: int,
    c_phi: float,
    baselines: str,
    tie_corrected: bool,
    resampled: str,
    alpha: float = ALPHA,
) -> StratifiedResult:
    """Return the stratified result from each stratum's statistic and its bootstrap replicates.

    Shared by the central reading (:func:`run_stratified_test`) and the period rule's
    (:mod:`gcpsig.alternatives.period_battery`), whose replicates resample blocks. ``resampled``
    names what the bootstrap draws, for the criterion. ``short_resamples`` gives, for each
    stratum, how many of the resamples left it an arm with fewer than two rows, counted where
    they were drawn (:func:`_short_resamples`; on the period rule's blocks,
    :func:`gcpsig.alternatives.period_battery.short_block_resamples`).

    A stratum at the minimum with any such resample has a bootstrap that cannot be read, and is
    read as a stratum under the minimum, on either window rule (§6.9.1 and §6.9.3, amendment
    2026-12-08, twenty-third entry; the owner's confirmation of 2026-12-09, question 10, per
    pair, as the minimum reads): no interval of its own, and each pair it is in
    ``underpowered``, its Δ kept. The result names it, with its count (``unreadable``). Until
    2026-12-10 the pair's difference raised here, and nothing caught the raise.

    Raises
    ------
    ValueError
        If a stratum that is read has a replicate that is not finite though no resample left it
        an arm of fewer than two rows: not the case the amendment reads, and not read as it. If a
        stratum's observed statistic is not finite (one that does not exist is ``None``), or a
        stratum that is read has none.
    """
    percentiles = interval_percentiles(alpha)
    for name in names:
        value = observed[name]
        if value is not None and not math.isfinite(value):
            raise ValueError(f"{name}'s observed statistic is not finite: {value}")
    unreadable = {
        name: int(short_resamples[name])
        for name in names
        if contributing[name] >= min_events and short_resamples[name] > 0
    }

    def read(name: str) -> bool:
        """Whether a stratum is read: at the minimum, and its bootstrap readable."""
        return contributing[name] >= min_events and name not in unreadable

    own: dict[str, tuple[float, float] | None] = {}
    for name, draws in replicates.items():
        if not read(name):
            own[name] = None
            continue
        if not np.isfinite(draws).all():
            raise ValueError(
                f"{name}'s replicates are not all finite, and no resample left it an arm of "
                "fewer than two rows"
            )
        if observed[name] is None:
            raise ValueError(f"{name} is read, and has no observed statistic")
        own[name] = (
            float(np.percentile(draws, percentiles[0])),
            float(np.percentile(draws, percentiles[1])),
        )
    pairs = []
    for a, b in combinations(list(names), 2):
        first, second = observed[a], observed[b]
        delta = None if first is None or second is None else first - second
        if not (read(a) and read(b)):
            pairs.append(PairDifference(a, b, delta, None, None, UNDERPOWERED))
            continue
        difference = replicates[a] - replicates[b]
        low, high = (float(np.percentile(difference, q)) for q in percentiles)
        excludes = low > 0.0 or high < 0.0
        pairs.append(
            PairDifference(
                a, b, delta, (low, high), excludes, CONSISTENT if excludes else NOT_SUPPORTED
            )
        )
    verdict = decide(pairs)
    return StratifiedResult(
        control_id=control_id,
        verdict=verdict,
        rejected=verdict == CONSISTENT,
        strata=tuple(names),
        contributing_events=dict(contributing),
        mmd2=dict(observed),
        mmd2_interval=own,
        pairs=tuple(pairs),
        unreadable=unreadable,
        min_events=min_events,
        n_boot=n_boot,
        depth=depth,
        c_phi=c_phi,
        baselines=baselines,
        tie_corrected=tie_corrected,
        alpha=alpha,
        criterion={
            "interval": (
                f"percentile, {percentiles[0]:g} to {percentiles[1]:g}, of the paired bootstrap "
                f"over {resampled}"
            ),
            "consistent": "some pair's interval excludes zero with both strata at the minimum",
            "underpowered": (
                "otherwise, some stratum under the minimum of contributing events, or at it with a "
                "resample that left it an arm of fewer than two rows (amendment 2026-12-08, "
                "twenty-third entry)"
            ),
            "not_supported": "otherwise",
        },
    )
