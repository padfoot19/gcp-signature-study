r"""§6.9.9's mask-family coordinate: each pair's event excess, by family class, and its test.

Implements §6.9.9 as specified by amendment 2026-12-03, the coordinate a base Outcome 8 is
attributed by (§7.7's scope paragraph):

- **A pair's excess.** A pair of eggs is read where both are active in the event's windows and in
  its baselines. Its excess is its mean squared M_b off-diagonal over the event's windows minus
  its mean over the event's baselines (:func:`block_excess`). A standing difference between device
  families, of hardware, era or siting, cancels in it. An egg §6.7 leaves out of a window's M_b
  for zero variance is not active in that window, and the pairs so left out are counted
  (:func:`pair_window`, :class:`PairExcesses`; amendment 2026-12-06, eighth entry).
- **The classes.** A block's family labels are its eggs' families at the event's windows (§6.9.1's
  map). **Deterministic** pairs have both eggs PEAR or Orion, of the same family or across them;
  **any-Mindsong** pairs at least one Mindsong egg and the other PEAR, Orion or Mindsong. A pair
  with an egg of any other family is not read. A window where an egg's family is not its label,
  a device changed between the event and a baseline, is not read for that egg's pairs.
- **The statistic.** The deterministic class's excess minus the any-Mindsong class's, each the
  mean over events of the event's mean over its pairs of the class (:func:`magnitude_statistic`).
- **The test.** One-sided toward a larger deterministic excess at α = 0.05: each event's family
  labels are permuted among its eggs, the same permutation for its windows and its baselines,
  each event's family counts kept, B = 10,000 (:func:`run_mask_family_test`). Event-bootstrap
  intervals are reported for each class.
- **The verdict.** The sign tier is gated, since the archive carries no per-egg mask-phase
  offset: a magnitude tier that fires gives ``magnitude_only`` (§7.5 with the device-family
  caveat), and one that does not gives ``not_supported`` (base Outcome 8 stands). The mask-phase
  route is low-prior (amendment 2026-12-03).

**The windows** are Phase 5's carrying reading's (:func:`carrying_excesses`): the central windows
with Phase 5's own baselines (:func:`central_excesses`), or the period rule's kept tiles with their
shadow tiles (:func:`period_excesses`). Each window's M_b is Phase 5's, the correlation of its
eggs' z-scored trial sums, null trials at 0 (:func:`gcpsig.network.phase5.registered_triple`), and
each egg's family is §6.9.1's at the window's start. An event is reduced to its pairs' excesses as
it is read, so the period reading's ~140,000 tiles are never held at once.

References
----------
- ``docs/pre_registration.md`` §6.9.9, §6.9.1 (the family map), §7.7 (scope paragraph).
- ``docs/amendments.md`` 2026-07-08; 2026-09-27; 2026-11-20 (second entry); 2026-12-03;
  2026-12-06 (eighth entry: a zero-variance egg is not active in that window).
- Good, P. (2005), *Permutation, Parametric and Bootstrap Tests of Hypotheses*, 3rd ed.,
  Springer — the permutation of labels within strata and the (b + 1)/(B + 1) p-value.
"""

from __future__ import annotations

import warnings
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.alternatives.attribution import MaskFamily
from gcpsig.mmd.permutation import B_PREREG, require_prereg_permutations
from gcpsig.network.inputs import CentralWindows
from gcpsig.network.phase5 import window_without, zero_variance_eggs
from gcpsig.network.statistics import correlation_matrix
from gcpsig.paths.transforms import z_score
from gcpsig.paths.window import Window
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised.phase3.period import PeriodBlocks

F64 = npt.NDArray[np.float64]
#: An egg's §6.9.1 family at a time (:func:`gcpsig.alternatives.egghosts.family_of`).
FamilyOf = Callable[[int, datetime], str]
#: Where a window's trials come from: the archive, or a synthetic stand-in.
WindowSource = Callable[[datetime, int], Window]

#: The families whose masks are period-2 and deterministic (PEAR ``1010``, Orion ``01``).
DETERMINISTIC_FAMILIES: Final[frozenset[str]] = frozenset({"PEAR_portable", "Orion"})
MINDSONG: Final[str] = "Mindsong"
#: §6.9.9's level; a base Outcome 8 engages it alone, so §7.7's fallback divides nothing.
ALPHA: Final[float] = 0.05
#: The sign tier's state while no per-egg mask-phase offset exists (amendment 2026-12-03).
SIGN_TIER_GATED: Final[str] = "gated"
#: Event-bootstrap resamples for the reported class intervals.
BOOTSTRAP_RESAMPLES: Final[int] = 10_000
#: Permutations drawn at once, bounding memory.
_CHUNK: Final[int] = 1_000

_DET, _MIND, _OUT = 0, 1, 2


def family_code(family: str) -> int:
    """Return a family's code: deterministic, Mindsong, or a family §6.9.9 does not read."""
    if family in DETERMINISTIC_FAMILIES:
        return _DET
    return _MIND if family == MINDSONG else _OUT


def pair_class(first: str, second: str) -> str | None:
    """Return a pair's §6.9.9 class, or ``None`` for a pair it does not read."""
    a, b = family_code(first), family_code(second)
    if _OUT in (a, b):
        return None
    if a == b == _DET:
        return "deterministic_same" if first == second else "deterministic_cross"
    return "any_mindsong"


@dataclass(frozen=True)
class PairWindow:
    """One window's M_b with its eggs and their families at the window."""

    eggs: tuple[int, ...]
    #: The eggs' Pearson correlation matrix over the window, in ``eggs``' order (§6.7's M_b).
    corr: F64
    families: tuple[str, ...]
    #: The pairs this statistic reads (:func:`pair_class`) that the window left out, one of their
    #: eggs having zero variance over it (amendment 2026-12-06, eighth entry; :func:`pair_window`).
    pairs_left_out: int = 0

    def __post_init__(self) -> None:
        """Refuse a matrix that is not the eggs' square, or families not one per egg."""
        n = len(self.eggs)
        if len(set(self.eggs)) != n:
            raise ValueError("a window's eggs must be distinct")
        if np.shape(self.corr) != (n, n):
            raise ValueError(
                f"a window of {n} eggs needs an {n} x {n} M_b; got {np.shape(self.corr)}"
            )
        if len(self.families) != n:
            raise ValueError("a window needs one family per egg")


@dataclass(frozen=True)
class EventBlock:
    """An event's windows and its baselines, as Phase 5's carrying reading holds them."""

    event_id: int
    windows: tuple[PairWindow, ...]
    baselines: tuple[PairWindow, ...]


@dataclass(frozen=True)
class BlockExcess:
    """One event's pair excesses: the eggs, their family labels, and the excess of each pair.

    ``excess[i, j]`` is the pair's excess, ``nan`` where the pair is not read; the matrix is
    symmetric with a ``nan`` diagonal.
    """

    event_id: int
    eggs: tuple[int, ...]
    labels: tuple[str, ...]
    excess: F64


def _accumulate(
    windows: Sequence[PairWindow], index: Mapping[int, int], labels: Sequence[str]
) -> tuple[F64, F64]:
    n = len(index)
    total, count = np.zeros((n, n)), np.zeros((n, n))
    for w in windows:
        keep = [
            k
            for k, (egg, fam) in enumerate(zip(w.eggs, w.families, strict=True))
            if egg in index and fam == labels[index[egg]]
        ]
        if len(keep) < 2:
            continue
        at = np.asarray([index[w.eggs[k]] for k in keep])
        sq = np.asarray(w.corr, dtype=np.float64)[np.ix_(keep, keep)] ** 2
        # A correlation that is not finite (an egg constant over the window) is not read.
        finite = np.isfinite(sq)
        np.fill_diagonal(finite, False)
        total[np.ix_(at, at)] += np.where(finite, sq, 0.0)
        count[np.ix_(at, at)] += finite
    return total, count


def block_excess(block: EventBlock) -> BlockExcess:
    """Return each read pair's excess in ``block``: its event mean of r² minus its baseline mean.

    The block's eggs are those active in its windows, each labelled with its family at the first
    window that holds it. A window where an egg's family is not its label is not read for that
    egg's pairs.

    Raises
    ------
    ValueError
        If the block holds no window.
    """
    if not block.windows:
        raise ValueError(f"event {block.event_id} holds no window")
    order: dict[int, str] = {}
    for w in block.windows:
        for egg, fam in zip(w.eggs, w.families, strict=True):
            order.setdefault(egg, fam)
    eggs = tuple(sorted(order))
    labels = tuple(order[e] for e in eggs)
    index = {e: i for i, e in enumerate(eggs)}
    ev_sum, ev_n = _accumulate(block.windows, index, labels)
    bl_sum, bl_n = _accumulate(block.baselines, index, labels)
    read = (ev_n > 0) & (bl_n > 0)
    with np.errstate(invalid="ignore", divide="ignore"):
        excess = np.where(read, ev_sum / ev_n - bl_sum / bl_n, np.nan)
    return BlockExcess(block.event_id, eggs, labels, excess)


def _codes(labels: Sequence[str]) -> npt.NDArray[np.int64]:
    return np.asarray([family_code(f) for f in labels], dtype=np.int64)


def _class_means(values: F64, read: F64, codes: npt.NDArray[np.int64]) -> tuple[F64, F64, F64, F64]:
    """Each permutation's deterministic and any-Mindsong sums and counts over one block.

    ``codes`` is ``(P, n)``: one row of family codes a permutation. A pair is summed once
    (the quadratic forms count each ordered pair, so both halves are halved).
    """
    det = (codes == _DET).astype(np.float64)
    valid = (codes != _OUT).astype(np.float64)
    q_det = np.einsum("pi,ij,pj->p", det, values, det) / 2.0
    c_det = np.einsum("pi,ij,pj->p", det, read, det) / 2.0
    q_val = np.einsum("pi,ij,pj->p", valid, values, valid) / 2.0
    c_val = np.einsum("pi,ij,pj->p", valid, read, valid) / 2.0
    return q_det, c_det, q_val - q_det, c_val - c_det


def magnitude_statistic(blocks: Sequence[BlockExcess]) -> dict[str, Any]:
    """Return §6.9.9's statistic and each class's mean over events, for reporting.

    The class means are the mean over events holding the class of the event's mean over its
    pairs of the class. ``statistic`` is ``None`` where either compared class is held by no event.
    """
    sums: dict[str, list[float]] = {
        k: []
        for k in ("deterministic", "any_mindsong", "deterministic_same", "deterministic_cross")
    }
    pairs = dict.fromkeys(sums, 0)
    for b in blocks:
        n = len(b.eggs)
        per: dict[str, list[float]] = {k: [] for k in sums}
        for i in range(n):
            for j in range(i + 1, n):
                v = b.excess[i, j]
                if np.isnan(v):
                    continue
                cls = pair_class(b.labels[i], b.labels[j])
                if cls is None:
                    continue
                per["any_mindsong" if cls == "any_mindsong" else "deterministic"].append(float(v))
                if cls != "any_mindsong":
                    per[cls].append(float(v))
        for k, vals in per.items():
            if vals:
                sums[k].append(float(np.mean(vals)))
                pairs[k] += len(vals)
    means = {k: (float(np.mean(v)) if v else None) for k, v in sums.items()}
    det, mind = means["deterministic"], means["any_mindsong"]
    return {
        "statistic": None if det is None or mind is None else det - mind,
        "means": means,
        "events": {k: len(v) for k, v in sums.items()},
        "pairs": pairs,
    }


def _prepared(blocks: Sequence[BlockExcess]) -> list[tuple[F64, F64, npt.NDArray[np.int64]]]:
    out = []
    for b in blocks:
        read = (~np.isnan(b.excess)).astype(np.float64)
        np.fill_diagonal(read, 0.0)
        values = np.nan_to_num(b.excess, nan=0.0)
        np.fill_diagonal(values, 0.0)
        out.append((values, read, _codes(b.labels)))
    return out


def _statistics(
    prepared: Sequence[tuple[F64, F64, npt.NDArray[np.int64]]],
    codes: Sequence[npt.NDArray[np.int64]],
) -> F64:
    """Return the statistic under each of ``P`` relabellings; ``codes[k]`` is block k's ``(P, n)``."""
    p = codes[0].shape[0]
    det_sum, det_n = np.zeros(p), np.zeros(p)
    mind_sum, mind_n = np.zeros(p), np.zeros(p)
    for (values, read, _), c in zip(prepared, codes, strict=True):
        q_det, c_det, q_mind, c_mind = _class_means(values, read, c)
        has_det, has_mind = c_det > 0, c_mind > 0
        det_sum += np.where(has_det, q_det / np.where(has_det, c_det, 1.0), 0.0)
        det_n += has_det
        mind_sum += np.where(has_mind, q_mind / np.where(has_mind, c_mind, 1.0), 0.0)
        mind_n += has_mind
    with np.errstate(invalid="ignore", divide="ignore"):
        return det_sum / det_n - mind_sum / mind_n


@dataclass(frozen=True)
class MaskFamilyResult:
    """§6.9.9's reading on one event set: the statistic, its test, the classes and the verdict."""

    statistic: float
    p_value: float
    alpha: float
    n_permutations: int
    magnitude_fires: bool
    sign_tier: str
    verdict: MaskFamily
    #: Each class's mean over events, its event-bootstrap 95% interval, and its counts.
    classes: dict[str, dict[str, Any]]
    statistic_interval: tuple[float, float]
    n_events: int
    exploratory_reason: str | None


def _bootstrap(
    blocks: Sequence[BlockExcess], n_boot: int, rng: np.random.Generator
) -> dict[str, tuple[float, float]]:
    per_block = [magnitude_statistic([b])["means"] for b in blocks]
    keys = ("deterministic", "any_mindsong", "deterministic_same", "deterministic_cross")
    table = {k: np.asarray([m[k] if m[k] is not None else np.nan for m in per_block]) for k in keys}
    draws = rng.integers(0, len(blocks), size=(n_boot, len(blocks)))
    out: dict[str, tuple[float, float]] = {}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # a resample holding no event of a class
        resampled = {k: np.nanmean(v[draws], axis=1) for k, v in table.items()}
    resampled["statistic"] = resampled["deterministic"] - resampled["any_mindsong"]
    for k, v in resampled.items():
        finite = v[np.isfinite(v)]
        out[k] = (
            (float(np.percentile(finite, 2.5)), float(np.percentile(finite, 97.5)))
            if finite.size
            else (float("nan"), float("nan"))
        )
    return out


def run_mask_family_test(
    excesses: Sequence[BlockExcess],
    *,
    seed: int | np.random.SeedSequence,
    n_permutations: int = B_PREREG,
    exploratory_reason: str | None = None,
    alpha: float = ALPHA,
    n_boot: int = BOOTSTRAP_RESAMPLES,
) -> MaskFamilyResult:
    """Read §6.9.9 on an event set's pair excesses: the magnitude tier's test and its verdict.

    ``excesses`` are the events' :class:`BlockExcess`, from :func:`block_excess` or
    :func:`carrying_excesses`.

    Each permutation relabels every event's eggs at once, each event by its own permutation of
    its family labels, so each event keeps its family counts. p = (1 + #{T* ≥ T}) / (B + 1),
    counting the observed labelling once.

    Raises
    ------
    ProtocolViolationError
        If ``n_permutations`` is below §7's B = 10,000 without an ``exploratory_reason``.
    ValueError
        If no event holds a read deterministic pair or no event a read any-Mindsong pair, so the
        statistic is undefined; or if ``alpha`` is outside (0, 1).
    """
    require_prereg_permutations(
        n_permutations, context="§6.9.9's magnitude tier", exploratory_reason=exploratory_reason
    )
    if not 0.0 < alpha < 1.0:
        raise ValueError(f"alpha must lie in (0, 1); got {alpha}")
    observed = magnitude_statistic(excesses)
    if observed["statistic"] is None:
        raise ValueError("§6.9.9 reads no deterministic pair or no any-Mindsong pair")
    rng = np.random.default_rng(seed)
    prepared = _prepared(excesses)
    # The observed labelling through the permutations' own arithmetic, so a relabelling with the
    # same classes ties it exactly; the per-pair loop's value is its cross-check.
    t_obs = float(_statistics(prepared, [c[None, :] for _, _, c in prepared])[0])
    if not np.isclose(t_obs, float(observed["statistic"]), rtol=1e-9, atol=1e-15):
        raise RuntimeError(f"the statistic's two computations disagree: {t_obs} against {observed}")
    exceed, drawn = 0, 0
    while drawn < n_permutations:
        p = min(_CHUNK, n_permutations - drawn)
        codes = [rng.permuted(np.tile(c, (p, 1)), axis=1) for _, _, c in prepared]
        t = _statistics(prepared, codes)
        exceed += int(np.sum(t >= t_obs))
        drawn += p
    p_value = (1 + exceed) / (n_permutations + 1)
    fires = p_value <= alpha
    intervals = _bootstrap(excesses, n_boot, rng)
    classes = {
        k: {
            "mean": observed["means"][k],
            "interval": intervals[k],
            "events": observed["events"][k],
            "pairs": observed["pairs"][k],
        }
        for k in observed["means"]
    }
    return MaskFamilyResult(
        statistic=t_obs,
        p_value=float(p_value),
        alpha=float(alpha),
        n_permutations=int(n_permutations),
        magnitude_fires=bool(fires),
        sign_tier=SIGN_TIER_GATED,
        verdict=MaskFamily.MAGNITUDE_ONLY if fires else MaskFamily.NOT_SUPPORTED,
        classes=classes,
        statistic_interval=intervals["statistic"],
        n_events=len(excesses),
        exploratory_reason=exploratory_reason,
    )


# ---------------------------------------------------------------------------
# The windows: Phase 5's carrying reading
# ---------------------------------------------------------------------------


def pair_window(window: Window, family_of: FamilyOf) -> PairWindow:
    """Return a window's M_b on its active eggs, with their families and the pairs left out.

    §6.9.9 (amendment 2026-12-06, eighth entry): "An egg §6.7 leaves out of a window's M_b for zero
    variance is not active in that window for this statistic, and the number of pairs so left out
    is reported." The eggs left out are §6.7's own (:func:`gcpsig.network.phase5.zero_variance_eggs`),
    and ``pairs_left_out`` counts the pairs this statistic reads (:func:`pair_class` at the
    window's families) that hold one of them. A window left with fewer than two active eggs holds
    no M_b and no pair (``corr`` is ``0 x 0``), and every pair it would have read is counted.
    """
    families = {egg: family_of(egg, window.t_start) for egg in window.egg_ids}
    out = set(zero_variance_eggs(window))
    eggs = tuple(window.egg_ids)
    left_out = sum(
        1
        for i, a in enumerate(eggs)
        for b in eggs[i + 1 :]
        if (a in out or b in out) and pair_class(families[a], families[b]) is not None
    )
    kept = window_without(window, tuple(out))
    if len(kept.egg_ids) < 2:
        return PairWindow((), np.zeros((0, 0)), (), left_out)
    m_b = correlation_matrix(z_score(kept.trial_sums).T)
    return PairWindow(
        tuple(kept.egg_ids),
        np.asarray(m_b, dtype=np.float64),
        tuple(families[egg] for egg in kept.egg_ids),
        left_out,
    )


@dataclass(frozen=True)
class PairExcesses:
    """The events' pair excesses on Phase 5's carrying reading, and the pairs left out.

    ``pairs_left_out`` is the sum of :attr:`PairWindow.pairs_left_out` over every window read, the
    events' and their baselines', an event with no window left included: each pair a window left
    out for an egg of zero variance, counted once in each window (amendment 2026-12-06, eighth
    entry).
    """

    blocks: tuple[BlockExcess, ...]
    pairs_left_out: int


def _windows(windows: Sequence[Window], family_of: FamilyOf) -> tuple[tuple[PairWindow, ...], int]:
    read = [pair_window(x, family_of) for x in windows]
    return tuple(w for w in read if len(w.eggs) >= 2), sum(w.pairs_left_out for w in read)


def central_excesses(central: CentralWindows, family_of: FamilyOf) -> PairExcesses:
    """Return each event's pair excesses on Phase 5's central windows and its own baselines."""
    out = []
    left_out = 0
    for i, (event_id, window) in enumerate(zip(central.event_ids, central.events, strict=True)):
        baselines = [
            b for b, e in zip(central.baselines, central.baseline_events, strict=True) if e == i
        ]
        own, own_out = _windows([window], family_of)
        shadows, shadows_out = _windows(baselines, family_of)
        left_out += own_out + shadows_out
        block = EventBlock(event_id, own, shadows)
        if block.windows:
            out.append(block_excess(block))
    return PairExcesses(tuple(out), left_out)


def period_excesses(
    blocks: PeriodBlocks, window_of: WindowSource, family_of: FamilyOf
) -> PairExcesses:
    """Return each event's pair excesses on its kept tiles against its shadow tiles (§5.3).

    Each event is read and reduced before the next, so its tiles are never all held at once.
    """
    out = []
    left_out = 0
    for event_id, starts, weeks, keep in zip(
        blocks.event_ids, blocks.tile_starts, blocks.weeks, blocks.kept, strict=True
    ):

        def tiles(schedule: Sequence[datetime], kept: Any = keep) -> list[Window]:
            return [window_of(t, pr.TILE_SECONDS) for t, k in zip(schedule, kept, strict=True) if k]

        own, own_out = _windows(tiles(starts), family_of)
        shadows, shadows_out = _windows(
            [w for week in weeks for w in tiles(pr.moved(starts, week))], family_of
        )
        left_out += own_out + shadows_out
        block = EventBlock(event_id, own, shadows)
        if block.windows:
            out.append(block_excess(block))
    return PairExcesses(tuple(out), left_out)


def carrying_excesses(
    carrier: str,
    *,
    central: CentralWindows,
    period: PeriodBlocks,
    window_of: WindowSource,
    family_of: FamilyOf,
) -> PairExcesses:
    """Return the pair excesses on the windows of the Phase-5 reading that carried.

    Raises
    ------
    ValueError
        If ``carrier`` is not ``"central"`` or ``"period"``.
    """
    if carrier == "central":
        return central_excesses(central, family_of)
    if carrier == "period":
        return period_excesses(period, window_of, family_of)
    raise ValueError(f"Phase 5's carrier is 'central' or 'period'; got {carrier!r}")
