r"""Tier A of the period rule's null-excess diagnosis: its four arms on a model of a tile's feature.

**Why.** The joint Outcome-1 run's null cell read the period rule's Test A at 37 of 400 (0.0925)
at 0.05. The suspected cause is seconds that schedules share: ``block_statistics``
(``study1_period_rule``) removes each tile's own squared norm once, so tiles that share seconds and
sit on one side in the observed labelling are not corrected, and the block null splits them. Tier A
reads the four arms of ``docs/drafts/outcome1_null_period_diagnosis.md`` (§3) at the plan's real
tile geometry, with the signature step replaced by a model of a tile's feature. It is a dated
measurement: it moves no cut, floor, rule or construction, and none of its rates is read as the
rule's level.

**The geometry** (``plan.json`` of the joint run, digest :data:`PLAN_SHA256`, read through its
driver's ``read_geometry`` and ``tree_plan``). The period rule's 464 events (#223 has fewer than
five shadows) hold 23,235 tiles; their five shadows 116,175. Measured on that plan (the
``covariance`` step records it again, :func:`sharing`):

- tile pairs of two schedules that share seconds share 21,342,733 pair-seconds: 90.8% in
  identical tiles (21,528 pairs: 1,494 of events, 20,034 of shadows), 6.6% in partial overlaps at
  offsets that are multiples of 3 s (mostly 60 s and 840 s), and 2.6% at offsets that are not
  (618 pairs at 1 s, sharing 899 s each, and 631 sharing a second or a few; all of them shadows);
- event and shadow tiles share no second; 180 pairs of one schedule's own tiles overlap, at 120,
  360 and 780 s;
- the shadows' union is 86,301,707 s with 16,535,113 covered twice or more, and the events' tiles
  share 1,345,020 s, the design note's figures.

**The grain** is one second. The tile starts allow nothing coarser: 1,488 shadow tiles start one
second before a quarter-hour and 12 at 11 s past a 15-s mark, so the offsets' greatest common
divisor is 1. The model gives each second a contribution of its own, realised as the pieces of time
between consecutive tile edges (:func:`contributions`), so tiles are correlated exactly in
proportion to the seconds they share and identical tiles are identical. Where an overlap's offset
is a multiple of 3 s, so the two tiles' 3-s sub-paths coincide, this is the production feature's
own second moment: a tile's feature is the mean of its 300 sub-path signatures, independent under
the null. At a 1-s offset the sub-paths do not coincide, and production's correlation above level
1 is lower than the model's 899/900; the ``covariance`` step measures it (``offset_one``), for the
2.6% of shared pair-seconds it applies to.

**The model.** A tile's feature is x = μ + A ζ, with ζ = Σ √(ℓ/900) z over the pieces of length ℓ
its seconds cover, each z a standard normal of its own, so ζ has identity covariance, two tiles'
ζ covariance (shared seconds / 900) · I, and the feature has the mean μ and covariance A Aᵀ of the
null tile features measured by the ``covariance`` step: :data:`COVARIANCE_TILES` tiles of a null
archive drawn by the joint run's own generator (``Archive`` / ``egg_trial_sums``, null plant, at a
replicate slot no joint replicate used, :data:`COVARIANCE_REP`), each feature by the tree's
``window_features`` at the plan's τ = 3, L = 5 and thirty eggs. **The form is not reduced**: A is
the measured covariance's eigen-factor at its numerical rank (:func:`model_form`), 44, the span of
§5.1's feature (the 3-s sub-path signature is a polynomial in three increments); the eigenvalues
dropped are round-off. Each part's (each of the ten groups', and the whole's, even's and odd's at
c) trace and effective rank (tr Σ)²/‖Σ‖²_F agree with the measured covariance's to
:data:`FORM_RTOL` (:func:`check_form`), checked again by every task before it draws.

**The arms** (the note's §2 table): events from the archive (A) or fresh (F), shadows likewise.
An archive read gives a tile the replicate's contributions at its seconds; a fresh read gives a
schedule's seconds contributions of its own, so a fresh schedule keeps what it shares with itself
and nothing with any other. The archive's and the fresh contributions are each drawn once a
replicate, so AA and AF read the same events and AA and FA the same shadows.

**The statistic** is the tree's own: each schedule's feature sum, its squares by group and its tile
count (``ScheduleStats``), read by ``period_groups`` and ``period_reading``
(``study1_parity_tree``) with B = :data:`N_PERM` over ``Geometry.period_events``; one permutation
seed a replicate, the same in every arm.

**The reading rule, fixed here before any replicate** (the note's §3):

- *A1, read first.* Arm AA's rejection share of the whole at 0.05 lies within the stored null
  cell's Wilson interval, :data:`A1_INTERVAL`, as the note words it. If it does not, tier A is
  reported failed and no arm is read.
- *R1*, per arm: the rejection share at 0.05 and at 0.01 of Test A's whole, its pair and Test B,
  each with its 95% Wilson interval; the KS distance of the whole's p's from uniform, its p, and
  their mean. *R2*: the paired differences r_AA − r_AF, r_AA − r_FA, r_AF − r_FF and r_FA − r_FF of
  the whole at 0.05, each with a paired bootstrap 95% interval (:data:`BOOTSTRAP` resamples of the
  replicates). *R3*, per arm: the whole statistic's standardised excess over its own permutation
  null, (observed − mean of the B permuted) / their SD, as its mean over replicates with a
  bootstrap interval.
- No statement of its own; where tier A and tier B both read, tier B's figures are the record.

Seed 2026121141, fixed here before any replicate, spread by ``SeedSequence([SEED, tag, …])`` under
this tier's tags 41001-41005 (:data:`TAG_COVARIANCE` … :data:`TAG_BOOTSTRAP`), chosen apart from
tier B's.

Usage::

    covariance --plan plan.json --out DIR
    packs --plan plan.json --out DIR --packs N [--first K]
    task --plan plan.json --out DIR --index k
    compose --plan plan.json --out DIR --result result.json

References
----------
- ``docs/drafts/outcome1_null_period_diagnosis.md`` (the hypothesis, the arms, tier A's model and
  its reading rule) and ``docs/drafts/outcome1_joint_reach_design.md`` Part 1.3 (the sharing).
- ``scripts/study1_outcome1_joint.py`` (the plan, its geometry, the null generator) and
  ``scripts/study1_parity_tree.py`` (``period_groups``, ``period_reading``).
- ``src/gcpsig/paths/features.py`` (§5.1's feature: the mean signature of the 3-s sub-paths).
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
from scipy import sparse, stats

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_outcome1_joint as joint
import study1_outcome1_joint_probe as probe
import study1_parity_rule as parity
import study1_parity_tree as ptree
import study1_period_rule as period
import study1_period_tree as stage2
import study1_tree_power as tree

from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners._verdict import run_provenance, source_state, start_state, unmoved
from gcpsig.controls.runners.event_set_calibration import wilson_ci
from gcpsig.paths.signature import _level_offsets

F64 = npt.NDArray[np.float64]
I64 = npt.NDArray[np.int64]
Row = Mapping[str, Any]

#: Fixed here before any replicate, and recorded with every record and result (amendment
#: 2026-10-08).
SEED: Final[int] = 2026121141
#: This tier's seed tags, apart from tier B's.
TAG_COVARIANCE: Final[int] = 41_001
TAG_ARCHIVE: Final[int] = 41_002
TAG_FRESH: Final[int] = 41_003
TAG_PERMUTATION: Final[int] = 41_004
TAG_BOOTSTRAP: Final[int] = 41_005
#: The joint ``Archive``'s replicate slot the covariance's null tiles are drawn at: the seed and
#: its tag, far from the joint run's replicates 0-399.
COVARIANCE_REP: Final[int] = SEED * 100_000 + TAG_COVARIANCE
#: Null tiles the model's moments are measured on, and those also read 1 s later.
COVARIANCE_TILES: Final[int] = 60_000
OFFSET_PAIRS: Final[int] = 10_000
#: Distinct tile features a replicate holds at once.
CHUNK: Final[int] = 4_000
#: Null tiles the moments step derives and reads at once (about 1 GB of egg noise).
MOMENT_CHUNK: Final[int] = 1_000
#: An eigenvalue at or below this share of the largest is round-off: the factor drops it.
RANK_TOL: Final[float] = 1e-9
#: How closely the factor keeps each part's trace and effective rank (relative).
FORM_RTOL: Final[float] = 1e-9
#: The joint run's plan, as its driver's ``digest`` names it (the note's §2).
PLAN_SHA256: Final[str] = "f3c6c023da34910d95e6d12bb1a32b3502fe5d6317d83a3fc9bc51ccb72c65fc"
TILE: Final[int] = joint.TILE
MARGIN: Final[int] = joint.MARGIN
WEEK: Final[int] = joint.WEEK
SHADOWS: Final[int] = ptree.SHADOWS
N_GROUPS: Final[int] = len(ptree.SLICES)
N_PERM: Final[int] = 10_000
#: Set from cost alone before any rate is read (the note's §3): 1,000 if they fit in about 50
#: core-h. The workstation priced a replicate at well under a minute; the Vanda pilot confirms.
REPLICATES: Final[int] = 1_000
#: The arms: where events are read, then shadows (A the archive, F fresh).
ARMS: Final[tuple[str, ...]] = ("AA", "AF", "FA", "FF")
ALPHA: Final[float] = ptree.ALPHA
ALPHA_STRICT: Final[float] = 0.01
#: A1: the stored null cell's Wilson interval of 37 of 400, as the note words it.
A1_INTERVAL: Final[tuple[float, float]] = (0.068, 0.125)
A1_STORED: Final[tuple[int, int]] = (37, 400)
#: R2's paired differences, in the note's order.
R2_PAIRS: Final[tuple[tuple[str, str], ...]] = (
    ("AA", "AF"),
    ("AA", "FA"),
    ("AF", "FF"),
    ("FA", "FF"),
)
BOOTSTRAP: Final[int] = 10_000
#: The p's a record holds an arm by.
P_KEYS: Final[tuple[str, ...]] = ("whole", "even", "odd", "maxt")
PARTS: Final[tuple[str, ...]] = ptree.PARTS
#: Each group's weight in the whole: the tree's ``part_statistics`` of the unit vectors.
WHOLE_WEIGHTS: Final[F64] = np.asarray(
    [ptree.part_statistics(np.eye(N_GROUPS)[g])["whole"] for g in range(N_GROUPS)]
)


def _rng(*parts: int) -> np.random.Generator:
    return np.random.default_rng(np.random.SeedSequence([SEED, *parts]))


def permutation_seed(rep: int) -> int:
    """Return replicate ``rep``'s permutation seed, the same in every arm."""
    return int(np.random.SeedSequence([SEED, TAG_PERMUTATION, rep]).generate_state(1, np.uint32)[0])


# ---------------------------------------------------------------------------
# The geometry
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class Layout:
    """Every tile the period rule reads, schedule by schedule, at its first second in the archive.

    Schedule ``j · n + r`` is the period rule's ``r``-th event (``j = 0``) or its shadow ``j − 1``;
    its tiles are contiguous, block by block, as ``schedule_stats`` stacks them.
    """

    rows: tuple[int, ...]
    starts: I64
    schedule: I64
    tiles: I64

    @property
    def n_rows(self) -> int:
        """The period rule's events."""
        return len(self.rows)


def tile_layout(raw: Mapping[str, Any]) -> Layout:
    """Return the plan's tiles: each event's, and each of its five shadows', as the joint run reads them.

    An event's block is ``[first, first + n)`` (``JointSource.event``) and shadow j's the same moved
    by the j-th shadow week (``JointSource.shadow``); tile t starts ``MARGIN + TILE · t`` in (stage
    2's ``tile_windows`` at offset 0).

    Raises
    ------
    ValueError
        If a block does not hold its schedule's tiles and their margins.
    """
    geometry = joint.read_geometry(raw)
    plan = joint.tree_plan(raw)
    rows = geometry.period_events
    starts: list[int] = []
    schedule: list[int] = []
    tiles: list[int] = []
    for j in range(SHADOWS + 1):
        for r, e in enumerate(rows):
            weeks = geometry.shadow_weeks[e]
            assert weeks is not None
            shift = 0 if j == 0 else WEEK * weeks[j - 1]
            count = 0
            for (first, n), block in zip(geometry.blocks[e], plan.schedules[e].blocks, strict=True):
                if n != TILE * block.tiles + 2 * MARGIN:
                    raise ValueError(
                        f"schedule {e}: a block of {n} s does not hold {block.tiles} tiles"
                    )
                starts.extend(first + shift + MARGIN + TILE * t for t in range(block.tiles))
                count += block.tiles
            schedule.extend([j * len(rows) + r] * count)
            tiles.append(count)
    return Layout(
        rows=rows,
        starts=np.asarray(starts, dtype=np.int64),
        schedule=np.asarray(schedule, dtype=np.int64),
        tiles=np.asarray(tiles, dtype=np.int64),
    )


def period_plan(raw: Mapping[str, Any], layout: Layout) -> stage2.Plan:
    """Return the tree's plan restricted to the period rule's events, as ``run_set`` restricts it."""
    plan = joint.tree_plan(raw)
    return replace(
        plan,
        schedules=tuple(plan.schedules[e] for e in layout.rows),
        extents=tuple(plan.extents[e] for e in layout.rows),
    )


def fresh_starts(layout: Layout) -> I64:
    """Return the tiles moved so each schedule lies on a time line of its own: a fresh read."""
    base = layout.starts - int(layout.starts.min())
    spacing = int(base.max()) + TILE + 1
    out: I64 = base + layout.schedule * spacing
    return out


def contributions(starts: I64, length: int = TILE) -> sparse.csr_matrix:
    """Return each tile's weights on the pieces of time its seconds cover: √(piece / length).

    The pieces are the intervals between consecutive tile edges, so a piece's seconds belong to
    the same tiles; only covered pieces are columns. A row's squared weights add to 1, and two
    rows' inner product is the seconds they share over ``length``.
    """
    ends = starts + length
    bounds = np.unique(np.concatenate([starts, ends]))
    lo = np.searchsorted(bounds, starts)
    hi = np.searchsorted(bounds, ends)
    counts = hi - lo
    indptr = np.concatenate([[0], np.cumsum(counts)]).astype(np.int64)
    pieces = np.repeat(lo - indptr[:-1], counts) + np.arange(int(indptr[-1]), dtype=np.int64)
    used, columns = np.unique(pieces, return_inverse=True)
    seconds = (bounds[used + 1] - bounds[used]).astype(np.float64)
    data = np.sqrt(seconds[columns] / length)
    return sparse.csr_matrix((data, columns, indptr), shape=(starts.size, used.size))


def _overlaps(starts: I64, schedule: I64) -> tuple[I64, I64, I64]:
    """Return every pair of tiles that share a second: its offset and the two tiles."""
    order = np.argsort(starts, kind="stable")
    s = starts[order]
    offsets, first, second = [], [], []
    lag = 1
    while lag < s.size:
        d = s[lag:] - s[:-lag]
        hit = np.flatnonzero(d < TILE)
        if hit.size == 0:
            break
        offsets.append(d[hit])
        first.append(order[hit])
        second.append(order[hit + lag])
        lag += 1
    if not offsets:
        empty = np.zeros(0, dtype=np.int64)
        return empty, empty, empty
    return np.concatenate(offsets), np.concatenate(first), np.concatenate(second)


def _cover(starts: I64) -> tuple[int, int]:
    """Return the seconds the tiles cover, and those two or more cover."""
    edges = np.concatenate([starts, starts + TILE])
    steps = np.concatenate([np.ones(starts.size, np.int64), -np.ones(starts.size, np.int64)])
    order = np.lexsort((steps, edges))
    t, depth = edges[order], np.cumsum(steps[order])
    span = np.diff(t)
    depth = depth[:-1]
    return int(span[depth >= 1].sum()), int(span[depth >= 2].sum())


def sharing(layout: Layout) -> dict[str, Any]:
    """Return the plan's sharing geometry: identical tiles, aligned and misaligned partial overlaps.

    A pair's shared pair-seconds are 900 less its offset. "Aligned" is an offset that is a multiple
    of 3 s, where the two tiles' 3-s sub-paths coincide.
    """
    offset, a, b = _overlaps(layout.starts, layout.schedule)
    shared = TILE - offset
    n = layout.n_rows
    event_a, event_b = layout.schedule[a] < n, layout.schedule[b] < n
    within = layout.schedule[a] == layout.schedule[b]

    def tally(mask: npt.NDArray[np.bool_]) -> dict[str, Any]:
        identical = mask & (offset == 0)
        aligned = mask & (offset > 0) & (offset % 3 == 0)
        misaligned = mask & (offset % 3 != 0)
        nonzero = offset[mask & (offset > 0)]
        return {
            "pairs": int(mask.sum()),
            "pair_seconds": int(shared[mask].sum()),
            "identical": {"pairs": int(identical.sum()), "seconds": int(shared[identical].sum())},
            "aligned_partial": {"pairs": int(aligned.sum()), "seconds": int(shared[aligned].sum())},
            "misaligned_partial": {
                "pairs": int(misaligned.sum()),
                "seconds": int(shared[misaligned].sum()),
            },
            "offset_gcd": int(np.gcd.reduce(nonzero)) if nonzero.size else None,
        }

    events = layout.schedule < n
    union_events, twice_events = _cover(layout.starts[events])
    union_shadows, twice_shadows = _cover(layout.starts[~events])
    return {
        "tiles": {"events": int(events.sum()), "shadows": int((~events).sum())},
        "between_schedules": tally(~within),
        "event_event": tally(~within & event_a & event_b),
        "shadow_shadow": tally(~within & ~event_a & ~event_b),
        "event_shadow": tally(~within & (event_a != event_b)),
        "within_schedule": tally(within),
        "event_tiles": {"union": union_events, "covered_twice": twice_events},
        "shadow_tiles": {"union": union_shadows, "covered_twice": twice_shadows},
        "start_residues_mod_3": {str(r): int(np.sum(layout.starts % 3 == r)) for r in range(3)},
        "grain_seconds": 1,
    }


# ---------------------------------------------------------------------------
# The model's moments
# ---------------------------------------------------------------------------


def null_tile_features(
    raw: Mapping[str, Any], first_tile: int, n_tiles: int, *, offset: int = 0
) -> tuple[F64, float]:
    """Return ``n_tiles`` consecutive null tiles' features from the covariance's archive.

    Tile i is the 900 s from ``TILE · (first_tile + i) + offset``, its eggs derived by the joint
    run's ``egg_trial_sums`` from its ``Archive`` at :data:`COVARIANCE_REP` with no plant, its
    feature by the tree's ``window_features`` at the plan's geometry. The miss is the derivation's.
    """
    plan = joint.tree_plan(raw)
    archive = joint.Archive(COVARIANCE_REP)
    sums, miss = joint.egg_trial_sums(
        archive, joint.Plant([]), TILE * first_tile + offset, TILE * n_tiles
    )
    windows = np.ascontiguousarray(sums.reshape(n_tiles, TILE, joint.N_EGGS))
    features, _ = tree.window_features(windows, plan.geometry, with_triples=False)
    return features, miss


def measure_moments(
    raw: Mapping[str, Any], n_tiles: int = COVARIANCE_TILES, n_pairs: int = OFFSET_PAIRS
) -> dict[str, Any]:
    """Return the null tiles' mean and covariance, and the cross-covariance of tiles 1 s apart.

    Accumulated a chunk at a time about the first chunk's mean. The pairs are the first
    ``n_pairs`` tiles and the tiles 1 s after them.
    """
    shift: F64 | None = None
    total: F64 | None = None
    outer: F64 | None = None
    head: list[F64] = []
    miss = 0.0
    for first in range(0, n_tiles, MOMENT_CHUNK):
        m = min(MOMENT_CHUNK, n_tiles - first)
        x, chunk_miss = null_tile_features(raw, first, m)
        miss = max(miss, chunk_miss)
        if shift is None:
            shift = x.mean(axis=0)
            total = np.zeros_like(shift)
            outer = np.zeros((shift.size, shift.size))
        assert total is not None and outer is not None
        d = x - shift
        total += d.sum(axis=0)
        outer += d.T @ d
        if first < n_pairs:
            head.append(x[: n_pairs - first])
    assert shift is not None and total is not None and outer is not None
    mean_d = total / n_tiles
    mu = shift + mean_d
    sigma = (outer - n_tiles * np.outer(mean_d, mean_d)) / (n_tiles - 1)
    a = np.concatenate(head)[:n_pairs]
    later: list[F64] = []
    for first in range(0, n_pairs, MOMENT_CHUNK):
        x, chunk_miss = null_tile_features(raw, first, min(MOMENT_CHUNK, n_pairs - first), offset=1)
        miss = max(miss, chunk_miss)
        later.append(x)
    b = np.concatenate(later)
    cross = (a - a.mean(axis=0)).T @ (b - b.mean(axis=0)) / (n_pairs - 1)
    return {"mu": mu, "sigma": (sigma + sigma.T) / 2.0, "cross_one": cross, "max_miss": miss}


def _level_of(dim: int) -> npt.NDArray[np.int64]:
    """Return each registered column's signature level."""
    level = np.empty(dim, dtype=np.int64)
    for n, (a, b) in enumerate(_level_offsets(period.N_CHANNELS, len(ptree.SLICES) // 2)):
        level[a:b] = n + 1
    return level


def _summary(cov: F64) -> dict[str, Any]:
    """Return each group's trace and effective rank, and each part's at c (the φ-weighted one)."""

    def one(block: F64) -> dict[str, float | None]:
        tr = float(np.trace(block))
        fro = float(np.sum(block * block))
        return {"trace": tr, "effective_rank": tr * tr / fro if fro > 0.0 else None}

    groups = [one(cov[np.ix_(ptree.ORDER[a:b], ptree.ORDER[a:b])]) for a, b in ptree.SLICES]
    scale = ptree.C_PHI ** _level_of(cov.shape[0]).astype(np.float64)
    weighted = cov * np.outer(scale, scale)
    halves = {
        half: np.concatenate([ptree.ORDER[a:b] for a, b in ptree.SLICES[i::2]])
        for i, half in enumerate(ptree.HALVES)
    }
    parts = {"whole": one(weighted)}
    for half, index in halves.items():
        parts[half] = one(weighted[np.ix_(index, index)])
    return {"groups": groups, "parts": parts}


def model_form(sigma: F64) -> F64:
    """Return the factor A of the measured covariance at its numerical rank: Σ ≈ A Aᵀ.

    The eigenvectors whose eigenvalue exceeds :data:`RANK_TOL` of the largest, each scaled by its
    root; a coordinate the measurement found constant takes no noise.
    """
    values, vectors = np.linalg.eigh((sigma + sigma.T) / 2.0)
    keep = values > RANK_TOL * float(values.max())
    factor: F64 = vectors[:, keep] * np.sqrt(values[keep])
    factor[np.diag(sigma) == 0.0] = 0.0
    return factor


def form_misses(sigma: F64, factor: F64, rtol: float = FORM_RTOL) -> list[str]:
    """Return the parts whose trace or effective rank the factor does not keep, relative ``rtol``."""
    want, got = _summary(sigma), _summary(factor @ factor.T)
    floor = 1e-12 * float(want["parts"]["whole"]["trace"])
    items = [
        (f"group {g}", w, h)
        for g, (w, h) in enumerate(zip(want["groups"], got["groups"], strict=True))
    ]
    items += [(f"part {p}", want["parts"][p], got["parts"][p]) for p in PARTS]
    misses = []
    for name, w, h in items:
        if abs(h["trace"] - w["trace"]) > rtol * max(abs(w["trace"]), floor):
            misses.append(f"{name} trace")
        a, b = w["effective_rank"], h["effective_rank"]
        if (a is None) != (b is None) or (a is not None and abs(b - a) > rtol * a):
            misses.append(f"{name} effective rank")
    return misses


def check_form(sigma: F64, factor: F64) -> None:
    """Refuse a factor that does not keep every part's trace and effective rank.

    Raises
    ------
    ValueError
        If it does not.
    """
    misses = form_misses(sigma, factor)
    if misses:
        raise ValueError(f"the model's factor does not keep {', '.join(misses)}")


@dataclass(frozen=True, eq=False)
class Model:
    """The tile feature's mean and factor: x = μ + A ζ."""

    mu: F64
    factor: F64
    sha256: str


def _npz_bytes(mu: F64, sigma: F64, factor: F64) -> bytes:
    buffer = io.BytesIO()
    np.savez(buffer, mu=mu, sigma=sigma, factor=factor)
    return buffer.getvalue()


def covariance_paths(out: Path) -> tuple[Path, Path]:
    """Return the covariance step's record and its arrays."""
    return out / "covariance.json", out / "covariance.npz"


def load_model(out: Path, raw: Mapping[str, Any]) -> Model:
    """Return the model the covariance step wrote, refusing one not this plan's or whose form slips.

    Raises
    ------
    ValueError
        If the record is another plan's or seed's, its arrays are not the ones it names, or the
        factor does not keep each part's trace and effective rank (:func:`check_form`).
    """
    record_path, arrays_path = covariance_paths(out)
    record = json.loads(record_path.read_text(encoding="utf-8"))
    data = arrays_path.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    if record.get("plan_sha256") != joint.digest(raw) or record.get("seed") != SEED:
        raise ValueError("the covariance was measured under another plan or seed")
    if record.get("arrays_sha256") != sha:
        raise ValueError("the covariance's arrays are not the ones its record names")
    with np.load(io.BytesIO(data)) as arrays:
        mu, sigma, factor = (
            np.asarray(arrays[k], dtype=np.float64) for k in ("mu", "sigma", "factor")
        )
    check_form(sigma, factor)
    return Model(mu=mu, factor=factor, sha256=sha)


# ---------------------------------------------------------------------------
# One replicate
# ---------------------------------------------------------------------------


def schedule_sums(zeta: F64, model: Model, tiles: I64) -> tuple[F64, F64]:
    """Return each schedule's feature sum and its squares by group, from its tiles' ζ.

    As ``ptree.schedule_stats`` keeps them: sums in the registered column order, and each of
    ``group_order``'s ten groups' squared norms added over the schedule's tiles. A schedule's
    tiles are the ``tiles[s]`` rows after the schedules before it.

    Each distinct ζ is turned into its feature once, and every tile holding it reads that one
    vector, so identical tiles have identical features to the bit. Computed row by row in one
    matrix product they need not: BLAS gives two equal rows different last bits (2026-12-11, 40 of
    72 shapes on the workstation, one thread).
    """
    unique, inverse = np.unique(zeta, axis=0, return_inverse=True)
    owner = np.repeat(np.arange(tiles.size, dtype=np.int64), tiles)
    counts = sparse.csc_matrix(
        (np.ones(zeta.shape[0]), (owner, np.asarray(inverse).reshape(-1))),
        shape=(tiles.size, unique.shape[0]),
    )
    sums = np.zeros((tiles.size, model.mu.size))
    per_unique = np.empty((unique.shape[0], N_GROUPS))
    for a in range(0, unique.shape[0], CHUNK):
        x = model.mu + unique[a : a + CHUNK] @ model.factor.T
        ordered = x[:, ptree.ORDER]
        per_unique[a : a + CHUNK] = np.stack(
            [
                np.einsum("ij,ij->i", ordered[:, lo:hi], ordered[:, lo:hi])
                for lo, hi in ptree.SLICES
            ],
            axis=1,
        )
        sums += counts[:, a : a + CHUNK] @ x
    squares: F64 = np.asarray(counts @ per_unique)
    return sums, squares


def schedule_stats(sums: F64, squares: F64, tiles: I64) -> stage2.ScheduleStats:
    """Return the ``ScheduleStats`` the tree reads, from sums, squares and tile counts."""
    return stage2.ScheduleStats(sums, squares, sums / tiles[:, None].astype(np.float64), [])


def arm_reading(
    events: stage2.ScheduleStats,
    shadows: Sequence[stage2.ScheduleStats],
    pplan: stage2.Plan,
    *,
    seed: int,
    n_perm: int,
) -> dict[str, Any]:
    """Return one arm's period rule: the tree's ``period_groups`` and ``period_reading``."""
    observed, permuted = ptree.period_groups(events, shadows, pplan, seed=seed, n_perm=n_perm)
    assert permuted is not None
    reading = ptree.period_reading(observed, permuted)
    p = {k: float(reading["p"][k]) for k in P_KEYS}
    whole = permuted @ WHOLE_WEIGHTS
    return {
        "p": p,
        "pair": parity.pair(p["even"], p["odd"]),
        "test_b_p": float(reading["test_b_p"]),
        "statistic": {k: float(v) for k, v in reading["statistic"].items()},
        "groups": [float(v) for v in reading["groups"]],
        "null_whole": {"mean": float(whole.mean()), "sd": float(whole.std(ddof=1))},
    }


def draw_sources(layout: Layout, model: Model, rep: int) -> dict[str, tuple[F64, F64]]:
    """Return each source's schedule sums and squares: the archive's (``A``) and the fresh reads' (``F``).

    Every schedule is read from both, so an arm only chooses rows: each source's contributions are
    drawn once a replicate, from ``[SEED, 41002, rep]`` and ``[SEED, 41003, rep]``.
    """
    k = model.factor.shape[1]
    out: dict[str, tuple[F64, F64]] = {}
    for name, starts, tag in (
        ("A", layout.starts, TAG_ARCHIVE),
        ("F", fresh_starts(layout), TAG_FRESH),
    ):
        weights = contributions(starts)
        z = _rng(tag, rep).standard_normal((weights.shape[1], k))
        out[name] = schedule_sums(np.asarray(weights @ z), model, layout.tiles)
    return out


def arm_stats(
    sources: Mapping[str, tuple[F64, F64]], layout: Layout, arm: str
) -> tuple[stage2.ScheduleStats, list[stage2.ScheduleStats]]:
    """Return an arm's events, read from the source its first letter names, and its five shadows."""
    n = layout.n_rows

    def rows(source: str, j: int) -> stage2.ScheduleStats:
        sums, squares = sources[source]
        cut = slice(j * n, (j + 1) * n)
        return schedule_stats(sums[cut], squares[cut], layout.tiles[cut])

    return rows(arm[0], 0), [rows(arm[1], j + 1) for j in range(SHADOWS)]


def run_replicate(
    layout: Layout, pplan: stage2.Plan, model: Model, rep: int, *, n_perm: int = N_PERM
) -> dict[str, Any]:
    """Return one replicate's four arms, on one permutation seed, and the seconds each step took."""
    clock = time.process_time()
    seconds: dict[str, float] = {}

    def lap(key: str) -> None:
        nonlocal clock
        now = time.process_time()
        seconds[key] = now - clock
        clock = now

    sources = draw_sources(layout, model, rep)
    lap("sources")
    seed = permutation_seed(rep)
    arms: dict[str, Any] = {}
    for arm in ARMS:
        events, shadows = arm_stats(sources, layout, arm)
        arms[arm] = arm_reading(events, shadows, pplan, seed=seed, n_perm=n_perm)
        lap(f"arm_{arm}")
    return {
        "replicate": rep,
        "arms": arms,
        "permutation_seed": seed,
        "n_perm": n_perm,
        "seconds": seconds,
    }


# ---------------------------------------------------------------------------
# The steps
# ---------------------------------------------------------------------------


def _drivers() -> tuple[Path, ...]:
    return (
        Path(__file__),
        *(Path(str(m.__file__)) for m in (joint, probe, ptree, parity, stage2, period, tree)),
    )


def _commit() -> str:
    commits = {start_state(d) for d in _drivers()}
    if len(commits) != 1:
        raise RuntimeError(f"the drivers name commits {sorted(commits)}")
    (commit,) = commits
    return commit


def run_covariance(raw: Mapping[str, Any], out: Path, n_tiles: int = COVARIANCE_TILES) -> Path:
    """Measure the model's moments once, and write them with the sharing they are read against.

    Raises
    ------
    FileExistsError
        If the covariance is already written.
    """
    record_path, arrays_path = covariance_paths(out)
    if record_path.exists() or arrays_path.exists():
        raise FileExistsError(f"{record_path} or {arrays_path} is already written")
    commit = _commit()
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    moments = measure_moments(raw, n_tiles, min(OFFSET_PAIRS, n_tiles))
    measured_s = time.perf_counter() - clock
    sigma = moments["sigma"]
    factor = model_form(sigma)
    check_form(sigma, factor)
    values = np.sort(np.linalg.eigvalsh(sigma))[::-1]
    rank = factor.shape[1]
    measured = _summary(sigma)
    cross = _summary(moments["cross_one"])
    offset_one = [
        None if w["trace"] == 0.0 else c["trace"] / w["trace"]
        for w, c in zip(measured["groups"], cross["groups"], strict=True)
    ]
    layout = tile_layout(raw)
    data = _npz_bytes(moments["mu"], sigma, factor)
    record = {
        "measurement": "study1_outcome1_null_sim.covariance",
        "seed": SEED,
        "tag": TAG_COVARIANCE,
        "archive_rep": COVARIANCE_REP,
        "plan_sha256": joint.digest(raw),
        "geometry": {
            "tau": joint.tree_plan(raw).geometry.tau,
            "depth": joint.tree_plan(raw).geometry.depth,
            "n_eggs": joint.N_EGGS,
        },
        "tiles": n_tiles,
        "max_miss": moments["max_miss"],
        "arrays_sha256": hashlib.sha256(data).hexdigest(),
        "rank": rank,
        "eigenvalues": {
            "largest": float(values[0]),
            "kept_smallest_share": float(values[rank - 1] / values[0]),
            "dropped_largest_share": float(values[rank] / values[0])
            if rank < values.size
            else None,
        },
        "measured": measured,
        "model": _summary(factor @ factor.T),
        "form_rtol": FORM_RTOL,
        "offset_one": {"model": (TILE - 1) / TILE, "production_by_group": offset_one},
        "sharing": sharing(layout),
        "measured_s": measured_s,
    }
    for d in _drivers():
        unmoved(commit, d)
    record["provenance"] = run_provenance(
        started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=commit
    )
    out.mkdir(parents=True, exist_ok=True)
    write_exclusive(arrays_path, data)
    write_exclusive(record_path, json.dumps(record, indent=1).encode("utf-8"))
    return record_path


def task_name(rep: int) -> str:
    """Return a replicate's record stem."""
    return f"rep_{rep:04d}"


def run_task(raw: Mapping[str, Any], out: Path, rep: int, *, n_perm: int = N_PERM) -> Path | None:
    """Run one replicate and write its record once; ``None`` if it is already recorded.

    Raises
    ------
    ValueError
        If the replicate is off the table, or the model is refused (:func:`load_model`).
    RuntimeError
        If the code to run is not one clean commit, or moved while the task ran.
    """
    if not 0 <= rep < REPLICATES:
        raise ValueError(f"replicate {rep} is outside the {REPLICATES}")
    path = out / "records" / f"{task_name(rep)}.json"
    if path.exists():
        return None
    commit = _commit()
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    model = load_model(out, raw)
    layout = tile_layout(raw)
    row = run_replicate(layout, period_plan(raw, layout), model, rep, n_perm=n_perm)
    record = {
        "kind": "study1_outcome1_null_sim.task",
        "plan_sha256": joint.digest(raw),
        "covariance_sha256": model.sha256,
        "seed": SEED,
        "row": row,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=commit
        ),
    }
    for d in _drivers():
        unmoved(commit, d)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_exclusive(path, json.dumps(record).encode("utf-8"))
    return path


def due_packs(out: Path, n_packs: int, first: int | None = None) -> list[list[int]]:
    """Return the replicates not yet recorded, dealt into ``n_packs`` lines.

    Raises
    ------
    ValueError
        If ``n_packs`` is below one.
    """
    if n_packs < 1:
        raise ValueError(f"a pack count is at least 1; got {n_packs}")
    upto = REPLICATES if first is None else min(first, REPLICATES)
    done = {p.stem for p in (out / "records").glob("*.json")}
    due = [r for r in range(upto) if task_name(r) not in done]
    return [due[i::n_packs] for i in range(min(n_packs, len(due)))]


# ---------------------------------------------------------------------------
# Reading the records
# ---------------------------------------------------------------------------


def read_records(
    out: Path, raw: Mapping[str, Any], replicates: int = REPLICATES
) -> tuple[list[Row], str, str]:
    """Return each replicate's row, in order, their one commit and their one covariance.

    Raises
    ------
    ValueError
        If a replicate has no record, a record is off the table, another plan's, another seed's,
        another replicate's, misses an arm or a field, or the records name more than one commit
        or covariance.
    """
    records = out / "records"
    wanted = [task_name(r) for r in range(replicates)]
    missing = [w for w in wanted if not (records / f"{w}.json").exists()]
    if missing:
        raise ValueError(f"{len(missing)} of {replicates} replicates have no record: {missing[:5]}")
    strays = sorted(p.stem for p in records.glob("*.json") if p.stem not in set(wanted))
    if strays:
        raise ValueError(f"records off the table: {strays[:5]}")
    plan_digest = joint.digest(raw)
    rows: list[Row] = []
    commits: set[Any] = set()
    covariances: set[Any] = set()
    for r, name in enumerate(wanted):
        doc = json.loads((records / f"{name}.json").read_text(encoding="utf-8"))
        row = doc.get("row")
        if doc.get("plan_sha256") != plan_digest or doc.get("seed") != SEED:
            raise ValueError(f"{name} was written under another plan or seed")
        if not isinstance(row, dict) or row.get("replicate") != r:
            raise ValueError(f"{name} does not hold its own replicate")
        arms = row.get("arms") or {}
        for arm in ARMS:
            reading = arms.get(arm) or {}
            ok = (
                set(P_KEYS) <= set(reading.get("p") or {})
                and {"pair", "test_b_p"} <= set(reading)
                and set(PARTS) <= set(reading.get("statistic") or {})
                and {"mean", "sd"} <= set(reading.get("null_whole") or {})
            )
            if not ok:
                raise ValueError(f"{name}: arm {arm} is incomplete")
        rows.append({**row, "provenance": doc.get("provenance") or {}})
        commits.add((doc.get("provenance") or {}).get("git_head"))
        covariances.add(doc.get("covariance_sha256"))
    if len(commits) != 1 or None in commits:
        raise ValueError(f"the records name commits {sorted(map(str, commits))}, not one")
    if len(covariances) != 1 or None in covariances:
        raise ValueError("the records name more than one covariance")
    return rows, str(commits.pop()), str(covariances.pop())


def _rate(count: int, n: int) -> dict[str, Any]:
    low, high = wilson_ci(count, n)
    return {"count": count, "n": n, "rate": count / n, "wilson": [low, high]}


def a1(rows: Sequence[Row]) -> dict[str, Any]:
    """Return A1: arm AA's rejection share of the whole at 0.05 against :data:`A1_INTERVAL`."""
    n = len(rows)
    count = sum(float(r["arms"]["AA"]["p"]["whole"]) < ALPHA for r in rows)
    low, high = A1_INTERVAL
    share = count / n
    return {
        "count": count,
        "n": n,
        "share": share,
        "interval": [low, high],
        "stored": {"count": A1_STORED[0], "n": A1_STORED[1], "wilson": list(wilson_ci(*A1_STORED))},
        "held": low <= share <= high,
    }


def bootstrap_mean(values: Sequence[float] | F64, index: int) -> list[float]:
    """Return the mean's 95% bootstrap interval over replicates, seeded ``[SEED, 41005, index]``."""
    x = np.asarray(values, dtype=np.float64)
    idx = _rng(TAG_BOOTSTRAP, index).integers(0, x.size, size=(BOOTSTRAP, x.size))
    return [float(v) for v in np.quantile(x[idx].mean(axis=1), [0.025, 0.975])]


def _arm_values(rows: Sequence[Row], arm: str) -> dict[str, F64]:
    take = [r["arms"][arm] for r in rows]
    return {
        "whole": np.asarray([float(a["p"]["whole"]) for a in take]),
        "pair": np.asarray([float(a["pair"]) for a in take]),
        "test_b": np.asarray([float(a["test_b_p"]) for a in take]),
        "excess": np.asarray(
            [
                (float(a["statistic"]["whole"]) - float(a["null_whole"]["mean"]))
                / float(a["null_whole"]["sd"])
                for a in take
            ]
        ),
    }


def read_arms(rows: Sequence[Row]) -> dict[str, Any]:
    """Return R1-R3, per arm and between arms."""
    n = len(rows)
    values = {arm: _arm_values(rows, arm) for arm in ARMS}
    r1: dict[str, Any] = {}
    for arm, v in values.items():
        ks = stats.kstest(v["whole"], "uniform")
        r1[arm] = {
            reading: {
                f"at_{level}": _rate(int(np.sum(v[reading] < level)), n)
                for level in (ALPHA, ALPHA_STRICT)
            }
            for reading in ("whole", "pair", "test_b")
        }
        r1[arm]["whole_ks"] = {
            "distance": float(ks.statistic),
            "p": float(ks.pvalue),
            "mean_p": float(v["whole"].mean()),
        }
    r2 = {}
    for i, (a, b) in enumerate(R2_PAIRS):
        diff = (values[a]["whole"] < ALPHA).astype(np.float64) - (
            values[b]["whole"] < ALPHA
        ).astype(np.float64)
        r2[f"{a}-{b}"] = {
            "difference": float(diff.mean()),
            "bootstrap": bootstrap_mean(diff, i),
            "resamples": BOOTSTRAP,
        }
    r3 = {
        arm: {
            "mean": float(values[arm]["excess"].mean()),
            "bootstrap": bootstrap_mean(values[arm]["excess"], len(R2_PAIRS) + i),
            "resamples": BOOTSTRAP,
        }
        for i, arm in enumerate(ARMS)
    }
    return {"R1": r1, "R2": r2, "R3": r3}


def cost(rows: Sequence[Row]) -> dict[str, Any]:
    """Return a replicate's process seconds by step, wall time and peak memory."""
    steps: dict[str, list[float]] = {}
    for row in rows:
        for k, v in row["seconds"].items():
            steps.setdefault(k, []).append(float(v))
    walls = [float(row["provenance"].get("wall_s") or 0.0) for row in rows]
    return {
        "n": len(rows),
        "wall_s": {"mean": float(np.mean(walls)), "max": float(np.max(walls))},
        "by_step_mean_s": {k: float(np.mean(v)) for k, v in sorted(steps.items())},
        "peak_rss_gb": max(float(row["provenance"].get("peak_rss_self_gb") or 0.0) for row in rows),
        "hosts": sorted({str(row["provenance"].get("host")) for row in rows}),
    }


def compose(out: Path, raw: Mapping[str, Any], replicates: int = REPLICATES) -> dict[str, Any]:
    """Read the records by the rule fixed above: A1 first, then R1-R3 only if it holds.

    Raises
    ------
    ValueError
        If the records are incomplete or not this plan's (:func:`read_records`).
    """
    rows, commit, covariance = read_records(out, raw, replicates)
    compose_commit, compose_dirty = source_state(also=(Path(__file__),))
    doc: dict[str, Any] = {
        "measurement": "study1_outcome1_null_sim",
        "commit": commit,
        "compose_commit": compose_commit,
        "compose_dirty": compose_dirty,
        "plan_sha256": joint.digest(raw),
        "covariance_sha256": covariance,
        "seed": SEED,
        "replicates": len(rows),
        "cost": cost(rows),
    }
    check = a1(rows)
    if not check["held"]:
        return {**doc, "A1": check, "status": "failed"}
    return {**doc, "A1": check, "status": "read", **read_arms(rows)}


# ---------------------------------------------------------------------------
# The command line
# ---------------------------------------------------------------------------


def read_plan(path: Path) -> dict[str, Any]:
    """Return the joint run's plan, refusing any other.

    Raises
    ------
    ValueError
        If it is not the joint driver's plan at its seed, or not the plan :data:`PLAN_SHA256` names.
    """
    raw: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    joint.check_plan(raw)
    if joint.digest(raw) != PLAN_SHA256:
        raise ValueError(f"the plan's digest is {joint.digest(raw)}, not the joint run's")
    return raw


def main() -> int:
    """Measure the moments, deal the replicates, run one, or compose the records."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    for name in ("covariance", "packs", "task", "compose"):
        p = steps.add_parser(name)
        p.add_argument("--plan", type=Path, required=True)
        p.add_argument("--out", type=Path, required=True)
        if name == "packs":
            p.add_argument("--packs", type=int, required=True)
            p.add_argument("--first", type=int, default=None)
        if name == "task":
            p.add_argument("--index", type=int, required=True)
        if name == "compose":
            p.add_argument("--result", type=Path, required=True)
    args = parser.parse_args()
    try:
        raw = read_plan(args.plan)
    except ValueError as refused:
        sys.exit(f"refused: {refused}")
    if raw["geometry"]["B"] != N_PERM:
        sys.exit(f"refused: the plan's B is {raw['geometry']['B']}, not {N_PERM}")
    if args.step == "packs":
        for line in due_packs(args.out, args.packs, args.first):
            print(" ".join(map(str, line)))
        return 0
    if args.step == "compose":
        if args.result.exists():
            sys.exit(f"refused before reading: {args.result} already exists")
        try:
            doc = compose(args.out, raw, REPLICATES)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        write_exclusive(args.result, json.dumps(doc, indent=1).encode("utf-8"))
        print(
            f"{doc['status']}: {doc['replicates']} replicates at {doc['commit']} -> {args.result}"
        )
        return 0
    try:
        if args.step == "covariance":
            print(f"wrote {run_covariance(raw, args.out)}")
            return 0
        path = run_task(raw, args.out, args.index)
    except (RuntimeError, ValueError, FileExistsError) as refused:
        sys.exit(f"refused: {refused}")
    print("already recorded; skipped" if path is None else f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
