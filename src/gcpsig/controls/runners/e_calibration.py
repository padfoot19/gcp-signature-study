r"""§9.5's calibration of E, the number of §7.8-D2's roster epochs, on a synthetic main set.

§9.5 sets E before any main-set file is read: at each E ∈ {1, …, 10} it runs §7.8-D2's era check,
as the check runs, on a clean synthetic archive and on one with a planted era imbalance, reads
P(adopt) on each, and selects the E that maximises P(adopt | planted) − P(adopt | clean), a tie
going to the smaller E. This module is its harness; ``scripts/study1_e_calibration.py`` is its
driver, and that driver's module docstring is the design note §9.5 requires before any replicate.

What is reused, and what is new
-------------------------------
The check is §7.8-D2's own code, composed as its driver (``scripts/study1_era_check.py``) composes
it: each epoch's roster cut (:func:`gcpsig.controls.era_freeze.cut_main_set`), each group's
§6.8.2 placement within its span with §4.5 baselines from the whole main set
(:func:`~gcpsig.controls.era_freeze.draw_group_placement`, its Phase-5 draw sharing the matcher's
stream and an event with an empty match drawn again), the merge rule on the placements' baseline
floors (:func:`~gcpsig.controls.era_freeze.merge_plan`), each replicate's features
(:func:`~gcpsig.controls.era_freeze.epoch_replicate`), its contract
(:func:`~gcpsig.controls.runners.era_check.check_epoch_replicate`), its Test A p
(:func:`~gcpsig.controls.runners.era_check.epoch_replicate_p`) and the verdict, both conjuncts
unadjusted across epochs (:func:`~gcpsig.controls.runners.era_check.era_check_verdict`). The
three calls of the last step are made through the module, so a test can see which ran.

New here are only the synthetic archive and the calibration's own arithmetic:

- :class:`Coverage`: each egg reports every second its egg-host period is open, in the years it
  survives §9.4's 65-egg thinning (the owner's fork (a), design notes 2026-12-06, fourth entry,
  item 7). From it come the daily rosters the cut reads (:meth:`Coverage.header_rosters`) and the
  per-second valid-cell index §4.5's matcher reads (:meth:`Coverage.index`).
- :class:`TrialArchive`: trial values on that index, drawn by counter-based random access, so a
  second's value does not depend on which window reads it. The clean archive is Binomial(200, ½)
  by inverse CDF; the planted one is the same draw with its deviation from 100 scaled by
  ``√s(t)``, ``s(t) = 1 + a·(t − t0)/(t1 − t0)`` linear over the main set (fork (b)): a smooth
  drift in per-egg trial variance, aligned with no E's cut, and at ``a = 0`` the clean archive
  value for value.
- :func:`select_epoch_count` (the selection, a tie read as exact equality, fork (d)),
  :func:`sizing_state` (the bisection that sizes ``a``) and :func:`record_failures` (what a
  record must carry before the composer reads it).
- :func:`sizing_p`, the headline's pooled Test A that sizes the plant, on a named engine: the
  era check's sum engine in the real run (the owner's decision of 2026-12-06, Q12), production's
  in the pilot, which was built and submitted before that decision.

References
----------
- ``docs/pre_registration.md`` §9.5, §7.8-D2, §9.4 (Geometry), §6.8.2, §4.5; amendment
  2026-12-05 (second entry).
- ``docs/preregistration_design_notes.md`` 2026-12-06 (fourth entry), item 7: the decided forks;
  (ninth entry), item 1: the sizing's engine (Q12).
- ``docs/optimization_ledger.md`` row 26: the sum engine, measured against production.
- Salmon, Moraes, Dror & Shaw (2011), "Parallel random numbers: as easy as 1, 2, 3" (SC11): the
  Philox counter-based generator.
- Clopper & Pearson (1934), Biometrika 26:404–413: the interval on each rate.
"""

from __future__ import annotations

import math
import resource
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from fractions import Fraction
from typing import Any, Final

import numpy as np
import numpy.typing as npt
from scipy.stats import binom

from gcpsig.acquisition._gcp_format import (
    TRIAL_SIZE,
    TRIAL_THEORETICAL_MEAN,
    UNSYNCHRONISED_EGGS,
)
from gcpsig.alternatives.egghosts import Period
from gcpsig.config import MAIN_SET
from gcpsig.controls import era_freeze as ef
from gcpsig.controls.runners import era_check as era
from gcpsig.controls.runners.level_locus_followup import clopper_pearson
from gcpsig.controls.runners.null_stream import TYPE_I_RATE_LEVEL
from gcpsig.eventset.epochs import ERA_EPOCH_COUNTS, RosterEpochs
from gcpsig.eventset.index import DAY_SECONDS, ArchiveIndex, DayCells
from gcpsig.eventset.matching import MatchedWindow
from gcpsig.eventset.plan import PlannedWindow
from gcpsig.mmd.permutation import linear_sum_permutation_test, require_prereg_permutations
from gcpsig.paths.features import N_CHANNELS, phi_weight
from gcpsig.paths.signature import HEADLINE_DEPTH
from gcpsig.paths.window import Window
from gcpsig.supervised.phase3.run import HEADLINE_T
from gcpsig.supervised.test_a import run_test_a_on_features

#: The control id a composed calibration carries.
E_CALIBRATION_ID: Final[str] = "§9.5 (E calibration)"
#: §9.5's grid, the era check's own (:data:`gcpsig.eventset.epochs.ERA_EPOCH_COUNTS`).
E_GRID: Final[tuple[int, ...]] = tuple(ERA_EPOCH_COUNTS)
#: The planted archive's size: the headline's pooled Test A Type-I on the synthetic main set, twice
#: nominal (§9.5). Compared exactly.
TARGET_TYPE_I: Final[Fraction] = Fraction(1, 10)
#: The two archives, clean first.
ARCHIVES: Final[tuple[str, str]] = ("clean", "planted")

#: §9.5's streams, each under the run's seed: placements, check trials, the sizing match, the
#: sizing trials and the sizing Test A permutations. The era check's own placement and permutation
#: streams are 7_823 and 7_821; §9.4's lock-in streams are 9_401 and 9_402.
PLACEMENT_STREAM: Final[int] = 9_501
TRIAL_STREAM: Final[int] = 9_502
SIZING_MATCH_STREAM: Final[int] = 9_503
SIZING_TRIAL_STREAM: Final[int] = 9_504
SIZING_TEST_A_STREAM: Final[int] = 9_505

#: The pre-R pilot's seed, a dated measurement's own (amendment 2026-10-08), fixed here before any
#: replicate. The real calibration draws from ``RNG_SEED``.
MEASUREMENT_SEED: Final[int] = 2026120621

#: The pilot's c: the provisional value (``docs/phase6_diagnostics.md`` 2026-08-24; register S10).
#: A real run reads §9.1's selected c from the event-set verdict.
PILOT_C_PHI: Final[float] = 0.5

#: The sizing's two Test A engines (:func:`sizing_p`). ``"production"`` is Test A's feature entry,
#: :func:`gcpsig.supervised.test_a.run_test_a_on_features`, which rebuilds three Grams a draw and
#: which headline Test A runs on. ``"sum"`` is the era check's engine,
#: :func:`gcpsig.mmd.permutation.linear_sum_permutation_test`: the same draws, each draw's
#: statistic from sufficient sums, a draw near the observed statistic handed back to production's
#: estimator (``docs/optimization_ledger.md`` row 26). The real run's sizing scores on the sum
#: engine (the owner's decision of 2026-12-06, Q12, ``docs/preregistration_design_notes.md``
#: 2026-12-06, ninth entry); the pilot, built before it, on production's.
SIZING_ENGINE_PRODUCTION: Final[str] = "production"
SIZING_ENGINE_SUM: Final[str] = "sum"
SIZING_ENGINES: Final[tuple[str, str]] = (SIZING_ENGINE_PRODUCTION, SIZING_ENGINE_SUM)

#: The drift's span: the main set's first second to the second after its last day (§4.3).
DRIFT_START: Final[datetime] = datetime(
    MAIN_SET[0].year, MAIN_SET[0].month, MAIN_SET[0].day, tzinfo=UTC
)
DRIFT_END: Final[datetime] = datetime(
    MAIN_SET[1].year, MAIN_SET[1].month, MAIN_SET[1].day, tzinfo=UTC
) + timedelta(days=1)

#: The pieces a record's cost is read in, each with its wall seconds and the process's peak memory
#: at its end.
PIECE_FIELDS: Final[tuple[str, str]] = ("wall_s", "peak_rss_gb")

#: Binomial(200, ½)'s CDF at 0 … 200, its last entry exactly 1 so no uniform in [0, 1) passes it.
_CDF: Final[npt.NDArray[np.float64]] = np.concatenate(
    [binom.cdf(np.arange(TRIAL_SIZE), TRIAL_SIZE, 0.5), [1.0]]
)


# --------------------------------------------------------------------------------------- seeds


def _state(seed: int, *parts: int) -> np.random.SeedSequence:
    return np.random.SeedSequence(int(seed), spawn_key=tuple(int(p) for p in parts))


def placement_rng(
    seed: int, n_epochs: int, placement_set: int, positions: tuple[int, int], replicate: int
) -> np.random.Generator:
    """Return a group's placement stream: E, the placement set, the group's first and last epoch.

    Every archive and every trial redraw reads the placements drawn from it (common random
    numbers): the archives differ only in their trial values.
    """
    first, last = positions
    return np.random.default_rng(
        _state(seed, PLACEMENT_STREAM, n_epochs, placement_set, first, last, replicate)
    )


def trial_key(seed: int, placement_set: int, redraw: int) -> tuple[int, int]:
    """Return a check's trial key: the placement set and the redraw, the same at every E."""
    words = _state(seed, TRIAL_STREAM, placement_set, redraw).generate_state(2, np.uint64)
    return int(words[0]), int(words[1])


def sizing_match_rng(seed: int, replicate: int) -> np.random.Generator:
    """Return a sizing replicate's §4.5 match stream."""
    return np.random.default_rng(_state(seed, SIZING_MATCH_STREAM, replicate))


def sizing_trial_key(seed: int, replicate: int) -> tuple[int, int]:
    """Return a sizing replicate's trial key, the same at every magnitude."""
    words = _state(seed, SIZING_TRIAL_STREAM, replicate).generate_state(2, np.uint64)
    return int(words[0]), int(words[1])


def sizing_test_a_seed(seed: int, replicate: int) -> int:
    """Return a sizing replicate's Test A permutation seed, the same at every magnitude."""
    return int(_state(seed, SIZING_TEST_A_STREAM, replicate).generate_state(1)[0])


def group_positions(calendar: RosterEpochs, members: Sequence[str]) -> tuple[int, int]:
    """Return a group's first and last epoch positions in the calendar."""
    return calendar.labels.index(members[0]), calendar.labels.index(members[-1])


# ------------------------------------------------------------------------------------ coverage


def _unix(when: date | datetime) -> int:
    if isinstance(when, datetime):
        if when.tzinfo is None:
            raise ValueError(f"{when} is naive")
        return math.ceil(when.timestamp())
    return int(datetime(when.year, when.month, when.day, tzinfo=UTC).timestamp())


def _merged(intervals: Iterable[tuple[int, int]]) -> tuple[tuple[int, int], ...]:
    out: list[list[int]] = []
    for lo, hi in sorted(intervals):
        if out and lo <= out[-1][1]:
            out[-1][1] = max(out[-1][1], hi)
        else:
            out.append([lo, hi])
    return tuple((lo, hi) for lo, hi in out)


@dataclass(frozen=True)
class Coverage:
    """Each egg's reporting seconds over a span: sorted, disjoint, half-open Unix-second intervals.

    The synthetic archive's whole missingness model (fork (a)): an egg reports every second of
    its intervals and none outside them, and no day is missing.
    """

    first_day: date
    last_day: date
    intervals: Mapping[int, tuple[tuple[int, int], ...]]

    def _days(self) -> list[date]:
        return [
            self.first_day + timedelta(days=k)
            for k in range((self.last_day - self.first_day).days + 1)
        ]

    def eggs_on(self, day: date) -> tuple[int, ...]:
        """Return the eggs reporting at least one second of ``day``, ascending."""
        lo, hi = _unix(day), _unix(day) + DAY_SECONDS
        return tuple(
            egg
            for egg in sorted(self.intervals)
            if any(a < hi and b > lo for a, b in self.intervals[egg])
        )

    def day_rosters(self) -> tuple[frozenset[int], ...]:
        """Return each day's roster, the eggs reporting on it: what the cut reads (§9.5)."""
        return tuple(frozenset(self.eggs_on(d)) for d in self._days())

    def header_rosters(self, inputs: Mapping[str, Any]) -> ef.HeaderRosters:
        """Return the rosters as the real cut reads a fetch's headers, with their inputs."""
        return ef.HeaderRosters(
            first_day=self.first_day,
            last_day=self.last_day,
            rosters=self.day_rosters(),
            inputs=dict(inputs),
        )

    def index(self) -> ArchiveIndex:
        """Return the per-second valid-cell index §4.5's matcher reads.

        A day every egg of which reports throughout shares one read-only packed array per egg
        count, so the index holds little more than the days some period starts or ends in.
        """
        full: dict[int, npt.NDArray[np.uint8]] = {}
        days: dict[date, DayCells] = {}
        for day in self._days():
            lo = _unix(day)
            hi = lo + DAY_SECONDS
            eggs = self.eggs_on(day)
            if not eggs:
                continue
            spans = [
                [
                    (max(a, lo) - lo, min(b, hi) - lo)
                    for a, b in self.intervals[e]
                    if a < hi and b > lo
                ]
                for e in eggs
            ]
            if all(s == [(0, DAY_SECONDS)] for s in spans):
                if len(eggs) not in full:
                    packed = np.packbits(np.ones((len(eggs), DAY_SECONDS), dtype=bool), axis=1)
                    packed.flags.writeable = False
                    full[len(eggs)] = packed
                packed = full[len(eggs)]
            else:
                bits = np.zeros((len(eggs), DAY_SECONDS), dtype=bool)
                for row, pieces in enumerate(spans):
                    for a, b in pieces:
                        bits[row, a:b] = True
                packed = np.packbits(bits, axis=1)
                packed.flags.writeable = False
            days[day] = DayCells(day=day, egg_ids=eggs, packed=packed)
        return ArchiveIndex(first_day=self.first_day, last_day=self.last_day, days=days)

    def as_record(self) -> dict[str, Any]:
        """Return the coverage as its plan records it."""
        return {
            "first_day": self.first_day.isoformat(),
            "last_day": self.last_day.isoformat(),
            "intervals": {
                str(e): [list(iv) for iv in ivs] for e, ivs in sorted(self.intervals.items())
            },
        }

    @classmethod
    def from_record(cls, doc: Mapping[str, Any]) -> Coverage:
        """Read :meth:`as_record` back."""
        return cls(
            first_day=date.fromisoformat(doc["first_day"]),
            last_day=date.fromisoformat(doc["last_day"]),
            intervals={
                int(e): tuple((int(a), int(b)) for a, b in ivs)
                for e, ivs in doc["intervals"].items()
            },
        )


def coverage_of(
    periods: Iterable[Period],
    kept: Mapping[int, Iterable[int]],
    *,
    first_day: date = MAIN_SET[0],
    last_day: date = MAIN_SET[1],
    excluded: frozenset[int] = UNSYNCHRONISED_EGGS,
) -> Coverage:
    """Return each egg's reporting seconds: its egg-host periods, in the years it is kept.

    ``kept`` maps a year to the eggs §9.4's thinning keeps in it; an egg reports in year ``y``
    every second one of its periods is open (:meth:`gcpsig.alternatives.egghosts.Period.covers`)
    if it is kept in ``y``. ``excluded`` are §4.2's unsynchronised eggs, which the real index and
    the real header rosters both drop.

    Raises
    ------
    ValueError
        If the span is empty or a period's bound is naive.
    """
    if last_day < first_day:
        raise ValueError(f"the span {first_day} to {last_day} is empty")
    span = (_unix(first_day), _unix(last_day) + DAY_SECONDS)
    keep = {int(y): frozenset(int(e) for e in eggs) for y, eggs in kept.items()}
    pieces: dict[int, list[tuple[int, int]]] = {}
    for p in periods:
        if p.egg_id in excluded:
            continue
        lo = span[0] if p.valid_from is None else max(span[0], _unix(p.valid_from))
        hi = span[1] if p.valid_to is None else min(span[1], _unix(p.valid_to))
        for year in range(first_day.year, last_day.year + 1):
            if p.egg_id not in keep.get(year, frozenset()):
                continue
            a = max(lo, _unix(date(year, 1, 1)))
            b = min(hi, _unix(date(year + 1, 1, 1)))
            if a < b:
                pieces.setdefault(p.egg_id, []).append((a, b))
    return Coverage(
        first_day=first_day,
        last_day=last_day,
        intervals={egg: _merged(iv) for egg, iv in sorted(pieces.items())},
    )


# ------------------------------------------------------------------------------- trial values


def drift_scale(seconds: npt.NDArray[np.int64], magnitude: float) -> npt.NDArray[np.float64]:
    """Return ``s(t) = 1 + a·(t − t0)/(t1 − t0)`` at Unix seconds ``t``: the planted variance scale."""
    t0, t1 = DRIFT_START.timestamp(), DRIFT_END.timestamp()
    return np.asarray(
        1.0 + magnitude * (seconds.astype(np.float64) - t0) / (t1 - t0), dtype=np.float64
    )


class TrialArchive:
    """Trial values on an index's valid cells: clean at ``magnitude`` 0, planted above it.

    Egg ``e``'s value at Unix second ``t`` is drawn from Philox4x64 under ``key``, at the counter
    ``(t // 4, e, 0, 0)``, lane ``t mod 4``: random access, so every window reading a second reads
    the same value, and nothing is drawn for a second no window reads. The uniform is mapped to
    Binomial(200, ½) by its inverse CDF; the planted value is ``100 + √s(t)·(x − 100)`` on the same
    uniform, so the two archives share every draw (:func:`drift_scale`). :meth:`window` serves a
    window as ``build_window`` serves the cleaned archive's: its active eggs in order, float32
    trial sums, NaN and invalid where an egg did not report.
    """

    def __init__(
        self, index: ArchiveIndex, key: tuple[int, int], *, magnitude: float = 0.0
    ) -> None:
        if not math.isfinite(magnitude) or magnitude < 0:
            raise ValueError(
                f"the plant's magnitude must be finite and non-negative; got {magnitude}"
            )
        self.index = index
        self.key = np.array(key, dtype=np.uint64)
        self.magnitude = float(magnitude)

    def uniforms(self, egg: int, first: int, n: int) -> npt.NDArray[np.float64]:
        """Return egg ``egg``'s uniforms at Unix seconds ``first`` to ``first + n − 1``."""
        block = first // 4
        lane = first - 4 * block
        gen = np.random.Philox(key=self.key, counter=np.array([block, egg, 0, 0], dtype=np.uint64))
        raw = np.asarray(gen.random_raw(lane + n), dtype=np.uint64)[lane:]
        return np.asarray((raw >> np.uint64(11)).astype(np.float64) * 2.0**-53, dtype=np.float64)

    def values(self, egg: int, first: int, n: int) -> npt.NDArray[np.float64]:
        """Return egg ``egg``'s trial values at Unix seconds ``first`` to ``first + n − 1``."""
        x = np.searchsorted(_CDF, self.uniforms(egg, first, n), side="right").astype(np.float64)
        if self.magnitude == 0.0:
            return x
        scale = np.sqrt(drift_scale(np.arange(first, first + n, dtype=np.int64), self.magnitude))
        return np.asarray(
            TRIAL_THEORETICAL_MEAN + scale * (x - TRIAL_THEORETICAL_MEAN), dtype=np.float64
        )

    def window(self, t_start: datetime, duration_seconds: int) -> Window:
        """Return the window ``[t_start, t_start + duration_seconds)``."""
        if t_start.tzinfo is None or t_start.microsecond:
            raise ValueError(f"t_start must be aware and on the whole-second grid; got {t_start}")
        first = int(t_start.timestamp())
        pieces: list[tuple[int, DayCells, int, int]] = []
        t = first
        while t < first + duration_seconds:
            day = datetime.fromtimestamp(t, UTC).date()
            day_start = _unix(day)
            stop = min(first + duration_seconds, day_start + DAY_SECONDS)
            cells = self.index.days.get(day)
            if cells is not None:
                pieces.append((t - first, cells, t - day_start, stop - t))
            t = stop
        eggs = sorted({e for _, cells, _, _ in pieces for e in cells.egg_ids})
        column = {e: i for i, e in enumerate(eggs)}
        valid = np.zeros((duration_seconds, len(eggs)), dtype=bool)
        for offset, cells, within, length in pieces:
            cols = [column[e] for e in cells.egg_ids]
            valid[offset : offset + length, cols] = cells.valid(within, within + length).T
        active: npt.NDArray[np.bool_] = np.asarray(valid.any(axis=0), dtype=bool)
        ids = tuple(e for e, a in zip(eggs, active, strict=True) if a)
        mask = valid[:, active]
        sums = np.full(mask.shape, np.nan, dtype=np.float32)
        for col, egg in enumerate(ids):
            vals = self.values(egg, first, duration_seconds)
            sums[mask[:, col], col] = vals[mask[:, col]]
        return Window(
            t_start=t_start,
            duration_seconds=duration_seconds,
            egg_ids=ids,
            trial_sums=sums,
            valid_mask=mask,
        )


# ------------------------------------------------------------------------------- timed pieces


def peak_rss_gb() -> float:
    """Return the process's peak resident memory so far, in GiB (``ru_maxrss`` is KiB on Linux)."""
    return float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) / 1024**2


def _piece(started: float) -> dict[str, float]:
    """Return a piece's cost: wall seconds since ``started`` and the process's peak memory now."""
    return {"wall_s": time.perf_counter() - started, "peak_rss_gb": peak_rss_gb()}


# ---------------------------------------------------------------------------------- the check


def score_replicate(
    record: Mapping[str, Any],
    *,
    epoch: era.MergedEpoch,
    replicate: int,
    archives: Mapping[str, Callable[[datetime, int], Window]],
    c_phi: float,
    n_permutations: int,
    seed: int | None,
    exploratory_reason: str | None,
) -> dict[str, Any]:
    """Score one placement replicate of one epoch on each archive, as §7.8-D2's driver does.

    Its features (:func:`gcpsig.controls.era_freeze.epoch_replicate`), the check's contract on
    them (:func:`gcpsig.controls.runners.era_check.check_epoch_replicate`) and its Test A p
    (:func:`~gcpsig.controls.runners.era_check.epoch_replicate_p`, seeded by the check's
    :func:`~gcpsig.controls.runners.era_check.era_check_seed` under ``seed``), on each archive in
    turn. Returns each archive's p and each piece's cost, ``features_<archive>`` and
    ``test_a_<archive>``.
    """
    p: dict[str, float] = {}
    pieces: dict[str, dict[str, float]] = {}
    for name, source in archives.items():
        started = time.perf_counter()
        rep = ef.epoch_replicate(None, record, window_of=source)
        pieces[f"features_{name}"] = _piece(started)
        era.check_epoch_replicate(
            rep,
            where=f"{name}: epoch {epoch.label!r}, replicate {replicate}",
            n_events=epoch.n_events,
        )
        started = time.perf_counter()
        p[name] = era.epoch_replicate_p(
            rep,
            epoch=epoch.label,
            replicate=replicate,
            c_phi=c_phi,
            B=n_permutations,
            seed=seed,
            exploratory_reason=exploratory_reason,
        )
        pieces[f"test_a_{name}"] = _piece(started)
    return {"p": p, "pieces": pieces}


def check_verdict(
    p_values_by_epoch: Mapping[str, Sequence[float]],
    *,
    plan: Sequence[era.MergedEpoch],
    c_phi: float,
    n_permutations: int,
    seed: int | None,
    exploratory_reason: str | None,
) -> era.EraCheckResult:
    """Return one check's verdict from its epochs' p-values: §7.8-D2's, through its own rule."""
    return era.era_check_verdict(
        p_values_by_epoch,
        plan=plan,
        c_phi=c_phi,
        B=n_permutations,
        seed=seed,
        exploratory_reason=exploratory_reason,
    )


# ------------------------------------------------------------------------------------- sizing


def _jsonable(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    return value


def sizing_record(
    replicate: int, planned: Sequence[PlannedWindow], matched: Sequence[MatchedWindow]
) -> dict[str, Any]:
    """Return a sizing replicate's match as a placement record holds one.

    So the era check's readers (:func:`gcpsig.controls.era_freeze.placement_contrast`,
    :func:`~gcpsig.controls.era_freeze.epoch_replicate`) read it unchanged.
    """
    if len(planned) != len(matched):
        raise ValueError(f"{len(planned)} windows but {len(matched)} matches")
    return {
        "replicate": int(replicate),
        "events": [{"t_window": _jsonable(asdict(w))} for w in planned],
        "test_a": [_jsonable(asdict(m)) for m in matched],
    }


def sizing_p(
    record: Mapping[str, Any],
    *,
    source: Callable[[datetime, int], Window],
    c_phi: float,
    n_permutations: int,
    seed: int,
    engine: str,
    exploratory_reason: str | None = None,
) -> tuple[float, dict[str, dict[str, float]]]:
    """Return a sizing replicate's headline pooled Test A p on one archive, and its pieces' costs.

    The headline's Test A: every event's window against its §4.5 baselines, pooled, linear kernel,
    at the headline depth and T, c and ``n_permutations`` permutations seeded by ``seed`` (§6.1),
    on the named ``engine`` (:data:`SIZING_ENGINES`):

    - ``"production"``: Test A's feature entry (``run_test_a_on_features``), three Grams rebuilt
      a draw, as headline Test A runs. The pilot's sizing, built before Q12, scores on it.
    - ``"sum"``: the same test on the era check's engine (``linear_sum_permutation_test``), on the
      same φ-weighted features, ``n_permutations`` and ``seed``: the same draws, each draw's
      statistic from the groups' sums, and a draw within its guard band of the observed statistic
      evaluated by production's estimator, so its p is production's (``docs/optimization_ledger.md``
      row 26). The real run's sizing scores on it (the owner's decision of 2026-12-06, Q12,
      ``docs/preregistration_design_notes.md`` 2026-12-06, ninth entry): about 9.8 s a replicate
      at 468 + 4,680 rows on Vanda against production's 6,646 s. Headline Test A on the archive
      keeps production's engine.

    The B floor and the engine are refused here, before the replicate's features are built, the B
    floor as Test A refuses it; c is refused as Test A's feature entry refuses it.

    Raises
    ------
    ProtocolViolationError
        If ``n_permutations`` is below the pre-registered floor and no ``exploratory_reason`` is
        given.
    ValueError
        If ``engine`` is not one of :data:`SIZING_ENGINES`, ``c_phi`` is not positive and finite,
        or as the engine refuses the features.
    """
    require_prereg_permutations(
        n_permutations,
        context="§9.5's sizing (the headline's pooled Test A)",
        exploratory_reason=exploratory_reason,
    )
    if engine not in SIZING_ENGINES:
        raise ValueError(f"the sizing's engine must be one of {SIZING_ENGINES}; got {engine!r}")
    started = time.perf_counter()
    rep = ef.epoch_replicate(None, record, window_of=source)
    features = _piece(started)
    started = time.perf_counter()
    if engine == SIZING_ENGINE_SUM:
        if not (math.isfinite(c_phi) and c_phi > 0.0):
            raise ValueError(f"c_phi must be positive and finite; got {c_phi}")
        x = phi_weight(rep.event_features, c=c_phi, n_channels=N_CHANNELS, depth=HEADLINE_DEPTH)
        y = phi_weight(rep.baseline_features, c=c_phi, n_channels=N_CHANNELS, depth=HEADLINE_DEPTH)
        p = linear_sum_permutation_test(x, y, n_permutations, seed=seed).p_value
    else:
        p = run_test_a_on_features(
            rep.event_features,
            rep.baseline_features,
            depth=HEADLINE_DEPTH,
            T_seconds=HEADLINE_T,
            c_phi=c_phi,
            kernel="linear",
            B=n_permutations,
            seed=seed,
            exploratory_reason=exploratory_reason,
        ).p_value
    return float(p), {"features": features, "test_a": _piece(started)}


def type_i_count(p_values: Iterable[float]) -> tuple[int, int]:
    """Return how many of ``p_values`` reject at Test A's level, and how many there are."""
    ps = [float(p) for p in p_values]
    return sum(p < TYPE_I_RATE_LEVEL for p in ps), len(ps)


@dataclass(frozen=True)
class SizingState:
    """Where the bisection on the plant's magnitude stands."""

    #: Each magnitude read, in order, with its rejections and replicates.
    path: tuple[tuple[float, int, int], ...]
    #: The magnitude to read next; ``None`` once the bisection is done or cannot reach the target.
    next_magnitude: float | None
    #: The sized magnitude: the smallest read whose Type-I is at least the target.
    sized: float | None
    #: ``False`` if even the bracket's top reads below the target; ``None`` while open.
    reachable: bool | None


def sizing_state(
    rates: Mapping[float, tuple[int, int]],
    *,
    a_max: float,
    steps: int,
    target: Fraction = TARGET_TYPE_I,
) -> SizingState:
    """Return the bisection's state from the Type-I counts read so far.

    The first read is at ``a_max``; if its Type-I is below ``target`` the target is not reachable
    in the bracket and the bisection stops. Each later read is the midpoint of the bracket
    ``[lo, hi]``, ``hi`` moving down to it at a Type-I of at least ``target`` and ``lo`` up to it
    otherwise, for ``steps`` reads in all. The sized magnitude is the last ``hi``. Every read is
    made on the same replicates, so each step compares paired counts (common random numbers).

    Raises
    ------
    ValueError
        If ``a_max`` is not positive and finite, ``steps`` is below 1, or a count is impossible.
    """
    if not (math.isfinite(a_max) and a_max > 0):
        raise ValueError(f"a_max must be positive and finite; got {a_max}")
    if steps < 1:
        raise ValueError(f"steps must be at least 1; got {steps}")
    lo, hi = 0.0, float(a_max)
    a = hi
    path: list[tuple[float, int, int]] = []
    for step in range(steps):
        if a not in rates:
            return SizingState(tuple(path), a, None, None)
        k, n = rates[a]
        if not (n > 0 and 0 <= k <= n):
            raise ValueError(f"an impossible count at {a}: {k} of {n}")
        path.append((a, int(k), int(n)))
        hit = Fraction(int(k), int(n)) >= target
        if step == 0:
            if not hit:
                return SizingState(tuple(path), None, None, False)
        elif hit:
            hi = a
        else:
            lo = a
        a = (lo + hi) / 2
    return SizingState(tuple(path), None, hi, True)


# ----------------------------------------------------------------------------------- selection


@dataclass(frozen=True)
class EpochCountSelection:
    """§9.5's selection and the quantities behind it."""

    selected: int
    #: P(adopt | planted) − P(adopt | clean) at each E, exactly.
    differences: Mapping[int, Fraction]
    #: The E at the maximum, ascending; more than one is a tie, gone to the smallest.
    tied: tuple[int, ...]


def select_epoch_count(
    adoptions: Mapping[int, Mapping[str, tuple[int, int]]],
) -> EpochCountSelection:
    """Select E: the maximum of P(adopt | planted) − P(adopt | clean), a tie to the smaller E.

    ``adoptions[E][archive]`` is ``(adopting checks, checks)``. The differences are compared as
    exact fractions, so a tie is exact equality (the owner's fork (d), design notes 2026-12-06,
    fourth entry, item 7).

    Raises
    ------
    ValueError
        If no E is given, an E is off §9.5's grid, an archive is missing, or a count is impossible.
    """
    if not adoptions:
        raise ValueError("no E was read")
    diffs: dict[int, Fraction] = {}
    for e, by_archive in sorted(adoptions.items()):
        if e not in E_GRID:
            raise ValueError(f"E = {e} is off §9.5's grid {E_GRID}")
        rates = []
        for archive in ("planted", "clean"):
            if archive not in by_archive:
                raise ValueError(f"E = {e} has no {archive} archive")
            k, n = by_archive[archive]
            if not (n > 0 and 0 <= k <= n):
                raise ValueError(f"E = {e}, {archive}: an impossible count {k} of {n}")
            rates.append(Fraction(int(k), int(n)))
        diffs[e] = rates[0] - rates[1]
    best = max(diffs.values())
    tied = tuple(e for e in sorted(diffs) if diffs[e] == best)
    return EpochCountSelection(selected=tied[0], differences=diffs, tied=tied)


def rate(k: int, n: int) -> dict[str, Any]:
    """Return a rate with its Clopper–Pearson 95% interval, as the report carries it."""
    return {"k": k, "n": n, "rate": k / n if n else None, "interval": clopper_pearson(k, n)}


# ------------------------------------------------------------------------------------- records


def record_failures(
    doc: Mapping[str, Any], *, seed: int, commit: str, pieces: Sequence[str]
) -> list[str]:
    """Return why a stored record cannot be composed; empty when it can.

    A record must name the commit that computed it and the seed it drew from, both the run's,
    and carry each of ``pieces`` with its wall seconds and peak memory (:data:`PIECE_FIELDS`), so
    the pilot's prices and the run's provenance are read from the record, not inferred.
    """
    failures: list[str] = []
    if doc.get("git_commit") != commit:
        failures.append(f"computed at {doc.get('git_commit')!r}, not {commit!r}")
    record = doc.get("record")
    if not isinstance(record, Mapping):
        return [*failures, "no record"]
    if record.get("seed") != seed:
        failures.append(f"drawn from seed {record.get('seed')!r}, not {seed}")
    costs = record.get("pieces")
    if not isinstance(costs, Mapping):
        return [*failures, "no piece timings"]
    for piece in pieces:
        cost = costs.get(piece)
        if not isinstance(cost, Mapping) or not all(
            isinstance(cost.get(f), (int, float)) and math.isfinite(cost[f]) for f in PIECE_FIELDS
        ):
            failures.append(f"no {piece} timing")
    return failures
