r"""§7.8's supplementary analyses on Test A's statistic: A2's scan, C1's figure, C2's and B1's strata.

§7.8 lists five "**Supplementary analyses (all exploratory; descriptive; do not gate any §7.4
outcome).**" The lagged correlation (A1) reads Phase 5's M_b and lives in
:mod:`gcpsig.network.lagged`; the other four read Test A's statistic and live here:

- **Sub-window scan (probes A2):** "within each event window, a sliding 120 s sub-window;
  per-event maximum-MMD sub-window compared against baseline maxima computed identically (the
  matched-maxima null controls the look-elsewhere effect)" (:func:`run_sub_window_scan`).
- **Per-event effect-size distribution (probes C1):** "ranked per-event contributions to the
  headline MMD, reported as a figure" (:func:`per_event_contributions`). The figure is read
  under the estimator's own property: the unbiased MMD² leaves out each event's product with
  itself, so a shift in one event alone enters the statistic only through noise, and a rejection
  "carried by a few events" is carried by a shift two or more of them share.
- **Per-category level-1 MMD (probes C2):** "level-1 MMD computed within event categories
  (§6.9.3 coding) and by a coarse valence split" (:func:`per_category_level1`).
- **Event-origin-type stratification (probes B1):** "headline effect stratified by
  localised-origin vs diffuse-origin events" (:func:`origin_type_stratification`).

None names a test, so none carries a p (§12.1, amendment 2026-11-28, sixth entry): each returns
the statistics its bullet names, and a §12.1 ledger entry reads them
(:func:`gcpsig.supervised.ledger.assemble_ledger`). Nothing here reads an archive file, a coding
file or the event registry: the codings C2 and B1 read are inputs, built later from the
registry (§6.9.3's double coding; §6.9.8's origin coding) and gated on auxiliary data.

**Which reading of Test A.** Test A is read on two window rules, the central window and the
registered periods' tiles, and "wherever Test A is read on the event set, it is read on the
carrying reading" (§5.3, item 6). C1, C2 and B1 decompose or stratify that statistic, so they read
it on the reading :data:`HEADLINE_READING` names, through one contrast type for each rule:

- :class:`~gcpsig.alternatives.stratified.StratumContrast` for the central rule: one row a window,
  each baseline row with the event it was matched to, the statistic §6.1's unbiased linear MMD²;
- :class:`PeriodContrast` for the period rule: each event's block of six schedules' sums over its
  kept tiles (:class:`~gcpsig.supervised.period_rule.BlockSums`), the statistic §5.3's weighted
  one on the carrying half's coordinates (Test B's levels read both halves).

**Choices the text leaves open** are the module constants below, each with the value
recommended and why. The owner chose every recommended value on 2026-11-29, and that A2's
"matched-maxima null" names no test, so no supplementary carries a p (§12.1). A choice made
after the data are seen is analytical flexibility even for an exploratory analysis, so each is
fixed here, in code, first.

References
----------
- ``docs/pre_registration.md`` §7.8 (the supplementaries; A2, B1, C1 and C2), §5.1 (the sub-path
  feature), §5.3 (the period rule; item 6, the carrying reading), §6.1 (Test A's statistic),
  §6.2 (Test B's levels), §6.6 (a window scored only when every sub-path is complete), §6.9.3
  (the categories), §6.9.8 (the point origins), §12.1 (the ledger).
- ``docs/amendments.md`` 2026-10-07 (sixth entry: C1 read descriptively, no flag), 2026-11-25
  (the period rule), 2026-11-26 (second entry: the battery stratifies the carrying reading),
  2026-11-27 (second entry: §6.6's floor), 2026-11-28 (sixth entry: no p where no test is named).
- Gretton, Borgwardt, Rasch, Schölkopf & Smola (2012), *A kernel two-sample test*, JMLR 13, eq. 3:
  the unbiased MMD² estimator whose terms C1 shares out.
- Hoeffding (1948), *A class of statistics with asymptotically normal distribution*, Ann. Math.
  Statist. 19(3): a U-statistic as a sum over its sample's rows, the decomposition C1 reads.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt

from gcpsig.alternatives.event_category import CATEGORIES, UNCLASSIFIABLE
from gcpsig.alternatives.stratified import StratumContrast
from gcpsig.mmd.kernels import linear_gram
from gcpsig.mmd.statistic import linear_mmd_squared, unbiased_mmd_squared_from_grams
from gcpsig.paths.features import N_CHANNELS, SUBPATH_TAU_HEADLINE, complete_subpaths, phi_weight
from gcpsig.paths.signature import HEADLINE_DEPTH, _level_offsets, truncated_signature
from gcpsig.paths.transforms import lift_to_path
from gcpsig.paths.window import Window
from gcpsig.supervised.period_rule import (
    TILE_WEIGHT_POWER,
    BlockSums,
    Half,
    Rule,
    feature_groups,
    group_statistics,
)
from gcpsig.supervised.test_a import _require_valid_c

F64 = npt.NDArray[np.float64]

#: The depth every analysis here reads: §6.1's headline L = 5. Fixed by §6.1, not a choice.
SUPPLEMENTARY_DEPTH: Final[int] = HEADLINE_DEPTH

#: Which reading of Test A C1, C2 and B1 decompose or stratify. DECIDED 2026-11-29 by the owner, at
#: the recommended ``"carrying"``: the reading that carries Test A's result (§5.3, item 6), the
#: central window or the period rule's carrying half. C1 exists to expose "outlier-driven
#: rejections", and the rejection is the carrying reading's; the battery stratifies the carrying
#: reading for the same reason (amendment 2026-11-26, second entry). ``"central"`` reads the central
#: window always: §6.1's "Headline result: L = 5, T = 900 s, linear kernel", which the period rule
#: may not carry.
HEADLINE_READING: Final[str] = "carrying"

# --- A2: the sub-window scan -------------------------------------------------------------------

#: The sub-window, seconds. Fixed by §7.8 ("a sliding 120 s sub-window").
SCAN_SUB_WINDOW_SECONDS: Final[int] = 120

#: The sub-path scale the scan reads. DECIDED 2026-11-29 by the owner with :data:`SCAN_REFERENCE`,
#: at the recommended §5.1's headline τ_s* = 3 s: the scan's MMD is Test A's, the linear kernel on
#: the φ-weighted (locked c) sub-path signature at L = 5, so a 120-s sub-window is 40 of the
#: sub-paths Test A averages.
SCAN_TAU: Final[int] = SUBPATH_TAU_HEADLINE

#: How far the sub-window slides, seconds. DECIDED 2026-11-29 by the owner, at the recommended 3 s,
#: one sub-path: the finest stride on §5.1's partition, which a finer one would have to redraw. The
#: matched maxima control the look-elsewhere effect whatever the number of positions, so a finer
#: stride costs no validity and misses no burst straddling two coarser positions. Alternatives: 60 s
#: (half overlap), 120 s (disjoint).
SCAN_STRIDE_SECONDS: Final[int] = SUBPATH_TAU_HEADLINE

#: What a sub-window's MMD is taken against. DECIDED 2026-11-29 by the owner, at the recommended
#: ``"rest_of_window"``: the unbiased linear MMD² between the sub-window's 40 sub-path signatures
#: and the window's other sub-paths. It is computed identically for an event and a baseline by
#: construction, and it reads A2's assumption, an effect "concentrated in a brief sub-window moment
#: against an otherwise-flat window". It is not specific to that: an effect spread over the whole
#: window that widens the sub-path features' spread raises every position's noise and so the maximum
#: (measured in ``tests/supervised/test_supplementary.py``: ρ = 0.3 throughout, a standardised
#: difference of 374), so the scan is read beside Test A, as A2 reads it. Alternatives: the
#: sub-window against its matched baselines' sub-paths at the same position, which a baseline cannot
#: compute identically (it has one baseline fewer) and which any window-long effect raises; or each
#: window's maximum read against its own null with the sub-path order shuffled, which is specific to
#: concentration but replaces the matched-maxima null §7.8 names. Only ``"rest_of_window"`` is
#: built.
SCAN_REFERENCE: Final[str] = "rest_of_window"

#: The share of a window's sub-paths that must be complete for it to be scanned. DECIDED 2026-11-29
#: by the owner, at the recommended 1, every sub-path: a maximum over positions selects the
#: noisiest, and a sub-window of fewer complete sub-paths is noisier. §6.6 scores a window only when
#: every sub-path is complete for that reason (amendment 2026-11-27, second entry: with no floor a
#: partial window's score rose to +3.5). Only 1 is built; a window below it leaves the scan and is
#: counted.
SCAN_COMPLETE_SHARE: Final[float] = 1.0

#: How an event's maximum is set against its baselines' maxima. DECIDED 2026-11-29 by the owner, at
#: the recommended ``"matched_mean_difference"``: the mean over events of the event's maximum less
#: the mean of its own matched baselines' maxima, reported with both means and over the SD of the
#: baseline maxima. No p: §12.1 as amended. The alternative of each event's maximum's mid-rank among
#: its own baselines' maxima, averaged, is a per-event p in all but name, so it is not built.
SCAN_COMPARISON: Final[str] = "matched_mean_difference"

# --- C1: the per-event contributions -----------------------------------------------------------

#: How a per-event contribution to the unbiased MMD² is defined. DECIDED 2026-11-29 by the owner, at
#: the recommended ``"row_decomposition"``: the estimator's own terms shared by event. An event's
#: contribution is its row of the event-event sum and of the event-baseline sum, with its share of
#: the baseline-baseline term (:data:`BASELINE_TERM_SHARE`), so the contributions sum to the
#: statistic exactly and no event's is refitted. Alternatives: jackknife pseudo-values over n, which
#: also sum to it but mix each event's effect on the others' terms in at a factor of n − 1; the
#: leave-one-out drop, whose values sum to zero; and the event's distance from the baseline mean,
#: which does not sum to the statistic.
CONTRIBUTION: Final[str] = "row_decomposition"

#: How the baseline-baseline term, which carries no event, is shared out. DECIDED 2026-11-29 by the
#: owner, at the recommended ``"event_weight"``: in proportion to each event's weight in the event
#: sample, equally under the central rule. It shifts every contribution by one constant at the
#: central rule, so the ranking the figure shows does not depend on it.
BASELINE_TERM_SHARE: Final[str] = "event_weight"

# --- C2 and B1: the strata ---------------------------------------------------------------------

#: The fewest events a stratum's statistic is computed on. DECIDED 2026-11-29 by the owner, at the
#: recommended 2, the unbiased estimator's minimum, the counts reported beside it: nothing is
#: decided, and §12.1 reports an entry "whatever their result". §6.9.3's 30 is a decision rule's
#: power floor, which a descriptive analysis has no use for; A7's ≈ 48 is where the estimator's
#: variance was measured to grow.
MIN_STRATUM_EVENTS: Final[int] = 2

#: C2's coarse valence split. DECIDED 2026-11-29 by the owner, at the recommended a valence coded
#: per event apart from §6.9.3's categories, by §6.9.3's procedure (two raters from registry
#: metadata, disagreement to :data:`VALENCE_UNASSIGNED`, frozen before the main set is read).
#: Deriving it from the categories would read broadcast timing as valence: a New Year's broadcast
#: and a state funeral are both ``broadcast_synchronous``. The coding is unbuilt and archive-free;
#: the analysis takes it as input.
VALENCE_LABELS: Final[tuple[str, ...]] = ("positive", "negative")
#: An event the valence coding does not place: in neither half of the split.
VALENCE_UNASSIGNED: Final[str] = "unassigned"

#: B1's strata. Their source is §6.9.8's origin coding, as recommended (DECIDED 2026-11-29 by the
#: owner): an event with a coded point origin is ``"localised"``, every other ``"diffuse"``
#: ("diffuse/global events … have no single origin"). §6.9.3's ``diffuse_onset`` is a different
#: axis, timing, and its sudden disasters are §6.9.8's point-origin events. The coding is unbuilt;
#: it is an input.
ORIGIN_TYPES: Final[tuple[str, ...]] = ("localised", "diffuse")


@dataclass(frozen=True, eq=False)
class PeriodContrast:
    """The period rule's reading of the event set: each event's block, and the half that carries.

    ``sums`` holds raw (c = 1) block sums, as the Phase-3 run keeps them
    (:class:`gcpsig.supervised.phase3.period.PeriodBlocks`); ``event_ids[b]`` is block b's event.
    """

    event_ids: tuple[int, ...]
    sums: BlockSums
    carrying_half: Half

    def __post_init__(self) -> None:
        """Refuse ids that do not name each block once, or a half that is not one."""
        if len(self.event_ids) != self.sums.sums.shape[0]:
            raise ValueError(
                f"{len(self.event_ids)} event ids for {self.sums.sums.shape[0]} blocks"
            )
        if len(set(self.event_ids)) != len(self.event_ids):
            raise ValueError("an event has two blocks")
        if self.carrying_half not in ("keep", "flip"):
            raise ValueError(f"carrying_half is 'keep' or 'flip'; got {self.carrying_half!r}")


Contrast = StratumContrast | PeriodContrast


def headline_contrast(
    central: StratumContrast, period: PeriodContrast | None, carrying_rule: Rule
) -> Contrast:
    """Return the contrast :data:`HEADLINE_READING` reads, given which rule carries Test A.

    ``carrying_rule`` is :func:`gcpsig.supervised.period_rule.combined_p`'s second value.

    Raises
    ------
    ValueError
        If the period rule carries and no period contrast is given, or the reading is unknown.
    """
    if HEADLINE_READING == "central":
        return central
    if HEADLINE_READING != "carrying":
        raise ValueError(f"HEADLINE_READING is {HEADLINE_READING!r}; expected carrying or central")
    if carrying_rule == "central":
        return central
    if carrying_rule != "period" or period is None:
        raise ValueError(f"the {carrying_rule!r} rule carries and no period contrast was given")
    return period


def _reading_name(contrast: Contrast) -> str:
    if isinstance(contrast, PeriodContrast):
        return f"period rule, {contrast.carrying_half} half"
    return "central rule"


def _level1_columns() -> slice:
    first, end = _level_offsets(N_CHANNELS, SUPPLEMENTARY_DEPTH)[0]
    return slice(first, end)


def _half_groups(half: Half) -> list[int]:
    start = 0 if half == "keep" else 1
    return list(range(start, 2 * SUPPLEMENTARY_DEPTH, 2))


#: Level 1's two groups of :func:`gcpsig.supervised.period_rule.feature_groups`: both halves, as
#: Test B's level statistics read them.
_LEVEL1_GROUPS: Final[list[int]] = [0, 1]


def _central_statistic(events: F64, baselines: F64, columns: slice, c_phi: float) -> float | None:
    """§6.1's unbiased linear MMD² of the φ-weighted features on ``columns``; ``None`` below two."""
    if events.shape[0] < max(2, MIN_STRATUM_EVENTS) or baselines.shape[0] < 2:
        return None
    x = phi_weight(events, c=c_phi, depth=SUPPLEMENTARY_DEPTH)[:, columns]
    y = phi_weight(baselines, c=c_phi, depth=SUPPLEMENTARY_DEPTH)[:, columns]
    return float(linear_mmd_squared(x, y))


def _subset(sums: BlockSums, rows: npt.NDArray[np.bool_]) -> BlockSums:
    return BlockSums(sums=sums.sums[rows], squares=sums.squares[rows], n_tiles=sums.n_tiles[rows])


def _period_statistic(sums: BlockSums, groups: Sequence[int], c_phi: float) -> float | None:
    """§5.3's weighted statistic over ``groups``, as :func:`group_statistics` computes it."""
    n_blocks = sums.sums.shape[0]
    if n_blocks < max(2, MIN_STRATUM_EVENTS):
        return None
    observed = group_statistics(
        sums.at_c(c_phi, depth=SUPPLEMENTARY_DEPTH),
        feature_groups(SUPPLEMENTARY_DEPTH),
        np.zeros((1, n_blocks), dtype=np.int64),
    )[0]
    return float(observed[list(groups)].sum())


def _check_central(contrast: StratumContrast) -> None:
    if len(set(contrast.event_ids)) != len(contrast.event_ids):
        raise ValueError("an event contributes two rows to the central contrast")
    if contrast.events.shape[0] != len(contrast.event_ids) or contrast.baselines.shape[0] != len(
        contrast.baseline_event_ids
    ):
        raise ValueError("the contrast's ids do not name its rows")
    strangers = set(contrast.baseline_event_ids) - set(contrast.event_ids)
    if strangers:
        raise ValueError(
            f"baselines matched to events not in the contrast: {sorted(strangers)[:5]}"
        )


# ---------------------------------------------------------------------------
# C1: the per-event contributions
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PerEventContributions:
    """C1's figure: each event's contribution to the reading's statistic, largest first.

    No flag is computed (§7.8-C1, amendment 2026-10-07, sixth entry), and no p (§12.1).
    """

    reading: str
    #: The events, largest contribution first, ties in ascending id.
    event_ids: tuple[int, ...]
    contributions: tuple[float, ...]
    #: The reading's statistic, by its own estimator; the contributions sum to it.
    statistic: float

    @property
    def median(self) -> float:
        """The median contribution."""
        return float(np.median(self.contributions))

    @property
    def largest(self) -> float:
        """The largest contribution."""
        return float(self.contributions[0])

    @property
    def smallest(self) -> float:
        """The smallest contribution."""
        return float(self.contributions[-1])


def _central_contributions(contrast: StratumContrast, c_phi: float) -> tuple[F64, float]:
    x = phi_weight(contrast.events, c=c_phi, depth=SUPPLEMENTARY_DEPTH)
    y = phi_weight(contrast.baselines, c=c_phi, depth=SUPPLEMENTARY_DEPTH)
    n, m = x.shape[0], y.shape[0]
    if n < 2 or m < 2:
        raise ValueError(f"the unbiased MMD² needs two events and two baselines; got {n}, {m}")
    k_xx, k_yy, k_xy = linear_gram(x, x), linear_gram(y, y), linear_gram(x, y)
    t_yy = float(k_yy.sum() - np.trace(k_yy)) / (m * (m - 1))
    rows_xx = k_xx.sum(axis=1) - np.diag(k_xx)
    rows_xy = k_xy.sum(axis=1)
    out = rows_xx / (n * (n - 1)) - 2.0 * rows_xy / (n * m) + t_yy / n
    return np.asarray(out, dtype=np.float64), unbiased_mmd_squared_from_grams(k_xx, k_yy, k_xy)


def _period_contributions(contrast: PeriodContrast, c_phi: float) -> tuple[F64, float]:
    """Each block's share of §5.3's weighted statistic on the carrying half.

    With a_b = w_b / total the weight of each of block b's event tiles, u_b = a_b · (its event
    sum) and q_b = a_b² · (its event squares), the event-event term is
    ``Σ_b (⟨u_b, Σu⟩ − q_b) / (1 − Σa²)``, the event-baseline term ``Σ_b −2⟨u_b, ȳ⟩``, and block
    b takes the baseline-baseline term in its event weight's share, ``n_b a_b``. Summed over the
    blocks, this is :func:`group_statistics`' observed statistic, term by term.
    """
    sums = contrast.sums.at_c(c_phi, depth=SUPPLEMENTARY_DEPTH)
    n_blocks, n_schedules, _ = sums.sums.shape
    if n_blocks < 2:
        raise ValueError(f"the period statistic needs two blocks; got {n_blocks}")
    k = n_schedules - 1
    groups = feature_groups(SUPPLEMENTARY_DEPTH)
    tiles = sums.n_tiles.astype(np.float64)
    weight = tiles**TILE_WEIGHT_POWER
    total = float(weight @ tiles)
    a = weight / total
    u = sums.sums[:, 0, :] * a[:, None]
    q = sums.squares[:, 0, :] * (a**2)[:, None]
    own_x = float((weight**2) @ tiles) / total**2
    own_y = own_x / k
    mean_x = u.sum(axis=0)
    mean_y = (sums.sums[:, 1:, :] * weight[:, None, None]).sum(axis=(0, 1)) / (k * total)
    squares_y = (sums.squares[:, 1:, :] * (weight**2)[:, None, None]).sum(axis=(0, 1)) / (
        k * total
    ) ** 2
    share = tiles * a
    out = np.zeros(n_blocks, dtype=np.float64)
    for g in _half_groups(contrast.carrying_half):
        idx = groups[g]
        yy = (float(mean_y[idx] @ mean_y[idx]) - float(squares_y[g])) / (1.0 - own_y)
        out += (u[:, idx] @ mean_x[idx] - q[:, g]) / (1.0 - own_x)
        out += -2.0 * (u[:, idx] @ mean_y[idx]) + share * yy
    statistic = _period_statistic(contrast.sums, _half_groups(contrast.carrying_half), c_phi)
    if statistic is None:
        raise ValueError(f"the period statistic needs {MIN_STRATUM_EVENTS} blocks; got {n_blocks}")
    return out, statistic


def per_event_contributions(contrast: Contrast, *, c_phi: float) -> PerEventContributions:
    """Return C1's ranked per-event contributions to the reading's statistic.

    Parameters
    ----------
    contrast
        The reading (:func:`headline_contrast`): the central rule's windows, or the period
        rule's blocks and carrying half.
    c_phi
        The locked φ-scaling c (§6.1, §9.1).

    Returns
    -------
    PerEventContributions
        Largest first. Each is the event's row of the unbiased estimator (:data:`CONTRIBUTION`),
        with its share of the baseline-baseline term (:data:`BASELINE_TERM_SHARE`); they sum to
        the statistic.

    Raises
    ------
    ValueError
        If ``c_phi`` is not positive and finite, the contrast has fewer than two events or two
        baselines, or an event contributes two rows.

    References
    ----------
    - ``docs/pre_registration.md`` §7.8-C1 and its supplementary bullet; §6.1; §5.3.
    - Gretton et al. (2012), eq. 3; Hoeffding (1948).
    """
    _require_valid_c(c_phi)
    if CONTRIBUTION != "row_decomposition" or BASELINE_TERM_SHARE != "event_weight":
        raise ValueError(
            f"only the row decomposition with the event-weight share is built; got "
            f"{CONTRIBUTION!r}, {BASELINE_TERM_SHARE!r}"
        )
    if isinstance(contrast, PeriodContrast):
        values, statistic = _period_contributions(contrast, c_phi)
    else:
        _check_central(contrast)
        values, statistic = _central_contributions(contrast, c_phi)
    order = sorted(range(values.size), key=lambda i: (-values[i], contrast.event_ids[i]))
    return PerEventContributions(
        reading=_reading_name(contrast),
        event_ids=tuple(int(contrast.event_ids[i]) for i in order),
        contributions=tuple(float(values[i]) for i in order),
        statistic=float(statistic),
    )


# ---------------------------------------------------------------------------
# C2 and B1: the strata
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class StratumStatistic:
    """One stratum's statistic, on its events and their own baselines."""

    name: str
    n_events: int
    #: Baseline windows at the central rule; shadow schedules, five a block, at the period rule.
    n_baselines: int
    #: ``None`` below :data:`MIN_STRATUM_EVENTS` events or two baselines.
    statistic: float | None


def _labels(
    event_ids: Sequence[int], label_of: Mapping[int, str], allowed: Sequence[str], who: str
) -> list[str]:
    uncoded = sorted(set(event_ids) - set(label_of))
    if uncoded:
        raise ValueError(f"{who}: events {uncoded[:5]} have no label")
    labels = [label_of[e] for e in event_ids]
    strangers = sorted(set(labels) - set(allowed))
    if strangers:
        raise ValueError(f"{who}: labels {strangers} are not among {list(allowed)}")
    return labels


def _strata(
    contrast: Contrast,
    label_of: Mapping[int, str],
    allowed: Sequence[str],
    strata: Sequence[str],
    who: str,
    *,
    level1: bool,
    c_phi: float,
) -> tuple[StratumStatistic, ...]:
    """Each stratum's statistic: its events against their own baselines (§6.9.3's restriction)."""
    labels = np.asarray(_labels(contrast.event_ids, label_of, allowed, who))
    out = []
    if isinstance(contrast, PeriodContrast):
        groups = _LEVEL1_GROUPS if level1 else _half_groups(contrast.carrying_half)
        for name in strata:
            rows = labels == name
            out.append(
                StratumStatistic(
                    name=name,
                    n_events=int(rows.sum()),
                    n_baselines=int(rows.sum()) * (contrast.sums.sums.shape[1] - 1),
                    statistic=_period_statistic(_subset(contrast.sums, rows), groups, c_phi),
                )
            )
        return tuple(out)
    label_by_event = dict(zip(contrast.event_ids, labels.tolist(), strict=True))
    owners = np.asarray([label_by_event[e] for e in contrast.baseline_event_ids])
    columns = _level1_columns() if level1 else slice(None)
    for name in strata:
        rows, baseline_rows = labels == name, owners == name
        out.append(
            StratumStatistic(
                name=name,
                n_events=int(rows.sum()),
                n_baselines=int(baseline_rows.sum()),
                statistic=_central_statistic(
                    contrast.events[rows], contrast.baselines[baseline_rows], columns, c_phi
                ),
            )
        )
    return tuple(out)


def _pooled(contrast: Contrast, *, level1: bool, c_phi: float) -> float:
    if isinstance(contrast, PeriodContrast):
        groups = _LEVEL1_GROUPS if level1 else _half_groups(contrast.carrying_half)
        value = _period_statistic(contrast.sums, groups, c_phi)
    else:
        _check_central(contrast)
        value = _central_statistic(
            contrast.events,
            contrast.baselines,
            _level1_columns() if level1 else slice(None),
            c_phi,
        )
    if value is None:
        raise ValueError("the pooled statistic needs two events and two baselines")
    return value


@dataclass(frozen=True)
class CategoryLevel1:
    """C2: level-1 MMD² pooled, within §6.9.3's categories, and in each half of the valence split."""

    reading: str
    #: Over the whole contrast: Test B's level-1 statistic on the reading.
    pooled: float
    #: In :data:`gcpsig.alternatives.event_category.CATEGORIES`' order.
    categories: tuple[StratumStatistic, ...]
    #: Events coded ``unclassifiable``: in no category (§6.9.3), in the pooled statistic.
    n_unclassifiable: int
    #: In :data:`VALENCE_LABELS`' order.
    valence: tuple[StratumStatistic, ...]
    #: Events the valence coding leaves :data:`VALENCE_UNASSIGNED`.
    n_valence_unassigned: int


def per_category_level1(
    contrast: Contrast,
    *,
    category_of: Mapping[int, str],
    valence_of: Mapping[int, str],
    c_phi: float,
) -> CategoryLevel1:
    """Return C2's level-1 MMD², pooled and within each category and valence.

    Parameters
    ----------
    contrast
        The reading (:func:`headline_contrast`).
    category_of
        §6.9.3's locked coding of every event of the contrast: one of
        :data:`~gcpsig.alternatives.event_category.CATEGORIES` or ``unclassifiable``.
    valence_of
        The valence coding of every event: one of :data:`VALENCE_LABELS` or
        :data:`VALENCE_UNASSIGNED` (the source is an open choice; :data:`VALENCE_LABELS`).
    c_phi
        The locked φ-scaling c.

    Returns
    -------
    CategoryLevel1
        Level 1 is the level-1 block weighted by c, as Test B's level statistic reads it: at the
        period rule, both halves of level 1 with §5.3's tile weights. No p (§12.1).

    Raises
    ------
    ValueError
        If an event of the contrast is uncoded, a label is outside its coding, ``c_phi`` is not
        positive and finite, or the pooled contrast has fewer than two events or baselines.

    References
    ----------
    - ``docs/pre_registration.md`` §7.8-C2 and its supplementary bullet; §6.2; §6.9.3.
    """
    _require_valid_c(c_phi)
    pooled = _pooled(contrast, level1=True, c_phi=c_phi)
    categories = _strata(
        contrast,
        category_of,
        (*CATEGORIES, UNCLASSIFIABLE),
        CATEGORIES,
        "the category coding",
        level1=True,
        c_phi=c_phi,
    )
    valence = _strata(
        contrast,
        valence_of,
        (*VALENCE_LABELS, VALENCE_UNASSIGNED),
        VALENCE_LABELS,
        "the valence coding",
        level1=True,
        c_phi=c_phi,
    )
    return CategoryLevel1(
        reading=_reading_name(contrast),
        pooled=pooled,
        categories=categories,
        n_unclassifiable=sum(category_of[e] == UNCLASSIFIABLE for e in contrast.event_ids),
        valence=valence,
        n_valence_unassigned=sum(valence_of[e] == VALENCE_UNASSIGNED for e in contrast.event_ids),
    )


@dataclass(frozen=True)
class OriginStratification:
    """B1: the headline statistic on localised-origin and diffuse-origin events."""

    reading: str
    #: Over the whole contrast: the reading's statistic.
    pooled: float
    localised: StratumStatistic
    diffuse: StratumStatistic
    #: ``localised − diffuse``; ``None`` where either stratum has no statistic. Its sign is
    #: reported; which sign finite propagation predicts §7.8 does not state, so none is read.
    difference: float | None


def origin_type_stratification(
    contrast: Contrast, *, origin_of: Mapping[int, str], c_phi: float
) -> OriginStratification:
    """Return B1's headline statistic within localised-origin and diffuse-origin events.

    Parameters
    ----------
    contrast
        The reading (:func:`headline_contrast`).
    origin_of
        Every event of the contrast to one of :data:`ORIGIN_TYPES`, from §6.9.8's origin coding
        (localised: a coded point origin).
    c_phi
        The locked φ-scaling c.

    Returns
    -------
    OriginStratification
        Each stratum's statistic on its events and their own baselines, as §6.9.3 restricts Test
        A, and their difference. No p (§12.1).

    Raises
    ------
    ValueError
        If an event is uncoded or coded outside :data:`ORIGIN_TYPES`, ``c_phi`` is not positive
        and finite, or the pooled contrast has fewer than two events or baselines.

    References
    ----------
    - ``docs/pre_registration.md`` §7.8-B1 and its supplementary bullet; §6.9.3; §6.9.8.
    """
    _require_valid_c(c_phi)
    pooled = _pooled(contrast, level1=False, c_phi=c_phi)
    localised, diffuse = _strata(
        contrast,
        origin_of,
        ORIGIN_TYPES,
        ORIGIN_TYPES,
        "the origin coding",
        level1=False,
        c_phi=c_phi,
    )
    difference = (
        None
        if localised.statistic is None or diffuse.statistic is None
        else localised.statistic - diffuse.statistic
    )
    return OriginStratification(
        reading=_reading_name(contrast),
        pooled=pooled,
        localised=localised,
        diffuse=diffuse,
        difference=difference,
    )


# ---------------------------------------------------------------------------
# A2: the sub-window scan
# ---------------------------------------------------------------------------


def subpath_signatures(window: Window, *, tau: int = SCAN_TAU) -> F64 | None:
    """Return the raw (c = 1) truncated signature of each of a window's §5.1 sub-paths.

    The rows are the sub-paths §5.1 averages into Test A's feature, in time order, each lifted by
    :func:`gcpsig.paths.transforms.lift_to_path` and signed at :data:`SUPPLEMENTARY_DEPTH`; their
    mean is :func:`gcpsig.paths.features.window_feature`. ``None`` where fewer than
    :data:`SCAN_COMPLETE_SHARE` of them are complete: the window is not scanned.
    """
    if SCAN_COMPLETE_SHARE != 1.0:
        raise ValueError(f"SCAN_COMPLETE_SHARE is {SCAN_COMPLETE_SHARE}; only 1 is built")
    complete = complete_subpaths(window.reported_seconds(), tau=tau)
    if complete.size == 0 or not complete.all():
        return None
    z = window.network_z_series()
    rows = [
        truncated_signature(
            lift_to_path(z[j * tau : (j + 1) * tau], T=float(tau)), SUPPLEMENTARY_DEPTH
        )
        for j in range(complete.size)
    ]
    return np.asarray(np.vstack(rows), dtype=np.float64)


def sub_window_profile(window: Window, *, c_phi: float) -> F64 | None:
    """Return each sliding sub-window's MMD² against the rest of its window, or ``None``.

    Position k is the sub-window starting ``k · SCAN_STRIDE_SECONDS`` seconds into the window.
    Its value is the unbiased linear MMD² (:func:`gcpsig.mmd.unbiased_mmd_squared_from_grams`)
    between the φ-weighted signatures of the sub-paths inside it and those of the rest of the
    window (:data:`SCAN_REFERENCE`). ``None`` where the window is not scanned
    (:func:`subpath_signatures`).

    Raises
    ------
    ValueError
        If ``c_phi`` is not positive and finite, the stride or sub-window is not a whole number of
        sub-paths, or the window leaves fewer than two sub-paths outside the sub-window.
    """
    _require_valid_c(c_phi)
    if SCAN_REFERENCE != "rest_of_window":
        raise ValueError(f"SCAN_REFERENCE is {SCAN_REFERENCE!r}; only rest_of_window is built")
    if SCAN_SUB_WINDOW_SECONDS % SCAN_TAU or SCAN_STRIDE_SECONDS % SCAN_TAU:
        raise ValueError("the sub-window and the stride must be whole numbers of sub-paths")
    signatures = subpath_signatures(window)
    if signatures is None:
        return None
    width, stride = SCAN_SUB_WINDOW_SECONDS // SCAN_TAU, SCAN_STRIDE_SECONDS // SCAN_TAU
    m = signatures.shape[0]
    if m - width < 2:
        raise ValueError(
            f"a {window.duration_seconds}-s window leaves {m - width} sub-paths outside the "
            f"{SCAN_SUB_WINDOW_SECONDS}-s sub-window; the estimator needs two"
        )
    x = phi_weight(signatures, c=c_phi, depth=SUPPLEMENTARY_DEPTH)
    gram = linear_gram(x, x)
    index = np.arange(m)
    out = []
    for start in range(0, m - width + 1, stride):
        inside = index[start : start + width]
        outside = np.concatenate([index[:start], index[start + width :]])
        out.append(
            unbiased_mmd_squared_from_grams(
                gram[np.ix_(inside, inside)],
                gram[np.ix_(outside, outside)],
                gram[np.ix_(inside, outside)],
            )
        )
    return np.asarray(out, dtype=np.float64)


@dataclass(frozen=True)
class EventScan:
    """One event's scan: its maximum, where it sits, and its matched baselines' maxima."""

    event_id: int
    maximum: float
    #: Seconds from the window's start to the start of its maximum sub-window.
    offset_seconds: int
    #: Its scanned baselines' maxima, in their input order.
    baseline_maxima: tuple[float, ...]

    @property
    def baseline_mean(self) -> float:
        """The mean of its baselines' maxima."""
        return float(np.mean(self.baseline_maxima))


@dataclass(frozen=True)
class SubWindowScanResult:
    """A2's matched maxima: no p, since §7.8 names no test (§12.1, as amended 2026-11-28)."""

    events: tuple[EventScan, ...]
    #: Events whose window is not scanned, or none of whose baselines is.
    events_left_out: tuple[int, ...]
    #: Baselines not scanned, or matched to an event left out.
    n_baselines_left_out: int
    #: The mean over scanned events of their maxima.
    event_mean_maximum: float | None
    #: The mean over scanned events of their own baselines' mean maximum.
    matched_baseline_mean_maximum: float | None
    #: ``event_mean_maximum − matched_baseline_mean_maximum``.
    difference: float | None
    #: The SD (ddof 1) of every scanned baseline maximum.
    baseline_maximum_sd: float | None
    #: ``difference / baseline_maximum_sd``.
    standardised_difference: float | None


def run_sub_window_scan(
    event_windows: Sequence[Window],
    baseline_windows: Sequence[Window],
    *,
    event_ids: Sequence[int],
    baseline_event_ids: Sequence[int],
    c_phi: float,
) -> SubWindowScanResult:
    """Run A2's sub-window scan on events and their matched baselines, computed identically.

    Parameters
    ----------
    event_windows, baseline_windows
        Test A's central windows at the headline T (§5.3) and their matched baselines (§4.5).
    event_ids
        Each event window's event, one each.
    baseline_event_ids
        Each baseline's event, which must be among ``event_ids``.
    c_phi
        The locked φ-scaling c.

    Returns
    -------
    SubWindowScanResult
        Each scanned event's maximum and its baselines' maxima, and the matched comparison
        (:data:`SCAN_COMPARISON`). No p (§12.1, as amended 2026-11-28, sixth entry).

    Raises
    ------
    ValueError
        If the ids do not name the windows, a baseline names an event not given, or a window is
        refused by :func:`sub_window_profile`.

    References
    ----------
    - ``docs/pre_registration.md`` §7.8-A2 and its supplementary bullet; §5.1; §6.1; §6.6.
    - ``docs/amendments.md`` 2026-11-27 (second entry: §6.6's floor, read here).
    """
    if SCAN_COMPARISON != "matched_mean_difference":
        raise ValueError(f"SCAN_COMPARISON is {SCAN_COMPARISON!r}; only the matched mean is built")
    if len(event_ids) != len(event_windows) or len(set(event_ids)) != len(event_ids):
        raise ValueError("event_ids must name each event window once")
    if len(baseline_event_ids) != len(baseline_windows):
        raise ValueError("baseline_event_ids must name one event for each baseline")
    strangers = set(baseline_event_ids) - set(event_ids)
    if strangers:
        raise ValueError(f"baselines matched to events not given: {sorted(strangers)[:5]}")

    def peak(window: Window) -> tuple[float, int] | None:
        profile = sub_window_profile(window, c_phi=c_phi)
        if profile is None:
            return None
        k = int(np.argmax(profile))
        return float(profile[k]), k * SCAN_STRIDE_SECONDS

    baseline_peaks = [peak(w) for w in baseline_windows]
    scans: list[EventScan] = []
    left_out: list[int] = []
    used_baselines = 0
    for event_id, window in zip(event_ids, event_windows, strict=True):
        own = [
            p[0]
            for p, owner in zip(baseline_peaks, baseline_event_ids, strict=True)
            if owner == event_id and p is not None
        ]
        event_peak = peak(window)
        if event_peak is None or not own:
            left_out.append(int(event_id))
            continue
        used_baselines += len(own)
        scans.append(EventScan(int(event_id), event_peak[0], event_peak[1], tuple(own)))
    all_maxima = [b for scan in scans for b in scan.baseline_maxima]
    event_mean = float(np.mean([s.maximum for s in scans])) if scans else None
    matched = float(np.mean([s.baseline_mean for s in scans])) if scans else None
    difference = None if event_mean is None or matched is None else event_mean - matched
    sd = float(np.std(all_maxima, ddof=1)) if len(all_maxima) >= 2 else None
    return SubWindowScanResult(
        events=tuple(scans),
        events_left_out=tuple(left_out),
        n_baselines_left_out=len(baseline_windows) - used_baselines,
        event_mean_maximum=event_mean,
        matched_baseline_mean_maximum=matched,
        difference=difference,
        baseline_maximum_sd=sd,
        standardised_difference=(
            None if difference is None or sd is None or sd == 0.0 else difference / sd
        ),
    )
