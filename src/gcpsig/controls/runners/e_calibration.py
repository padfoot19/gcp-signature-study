r"""§9.5's calibration of E, the number of §7.8-D2's roster epochs, on a synthetic main set.

**RETIRED** (amendment 2026-12-08, seventh entry): §9.5 is retired and E is ten by rule
(:data:`gcpsig.eventset.epochs.ERA_EPOCH_COUNT`), after the reach probe
(``docs/phase6_diagnostics.md`` 2026-12-07, second entry) found the plant out of reach. What
follows describes the superseded selection. ``s1-era-epoch-count-calibration``'s build keeps only
what the reach probe's record needs and retires the selection, the sizing and the real plan.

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
- :func:`select_epoch_count` (the selection, a tie read as exact equality, fork (d), and no E
  where the largest difference is zero or below, amendment 2026-12-07, third entry),
  :func:`sizing_state` (the bisection that sizes ``a``) and :func:`record_failures` (what a
  record must carry before the composer reads it).
- :func:`sizing_p`, the headline's pooled Test A that sizes the plant, on a named engine: the
  era check's sum engine in the real run (the owner's decision of 2026-12-06, Q12), production's
  in the pilot, which was built and submitted before that decision.
- The verdict (2026-12-07): the composed calibration is a lock-in verdict,
  :class:`ECalibrationResult` under :data:`E_CALIBRATION_ID`, written by the driver's ``compose``
  with its import manifest. :func:`verdict_failures` re-derives what it records (the rates and the
  selection from its checks, the bisection's state from its path) and reads its echo against
  :data:`REGISTERED_ECHO` (its sizing's 400 replicates a read among it) and its lock states
  against the Lock-in clause's order, and holds the egg-host file it read to the one the auxiliary
  manifest pins (:func:`locked_egghosts_sha256`, which raises :class:`EggHostsNotLockedError`
  while the manifest pins none); :func:`selected_epoch_count` is what K's writer and the lock-in
  gate read, and raises :class:`EpochCountUndecidedError` where §9.5 reached no E rather than pick
  one, for either of the two causes the amendment of 2026-12-07 (third entry) names, recorded in
  the verdict (``no_selection``).
- The sizing reach probe (2026-12-07, :data:`PROBE_KIND`): the sizing's first read alone, at the
  bracket's top on the real sizing's geometry and count, a dated pre-R measurement at its own seed
  (:data:`PROBE_SEED`) of whether the real sizing can reach its target. Its record is
  :class:`SizingReachResult` under :data:`SIZING_PROBE_ID`, the read's Type-I with its interval
  and whether it reaches (:func:`sizing_reach`); it is not §9.5's verdict and selects nothing.
  Beside it, the owner's diagnostic reads beyond the bracket (:data:`PROBE_DIAGNOSTIC_MAGNITUDES`,
  a = 40 and 400) on the same replicates, matches and seeds, which decide nothing
  (:func:`diagnostic_beyond_bracket`), and each replicate's mean span positions, events against
  baselines (:func:`span_positions`), from which the drift's first-order contrast at each a
  (:func:`first_order_contrast`).

References
----------
- ``docs/pre_registration.md`` §9.5, §7.8-D2, §9.4 (Geometry), §6.8.2, §4.5; amendments
  2026-12-05 (second entry) and 2026-12-07 (third entry: no E where none separates the archives
  or the plant is out of reach).
- ``docs/preregistration_design_notes.md`` 2026-12-06 (fourth entry), item 7: the decided forks;
  (ninth entry), item 1: the sizing's engine (Q12).
- ``docs/optimization_ledger.md`` row 26: the sum engine, measured against production.
- ``docs/drafts/s9_5_design_note.md`` §6 (the bracket, Q6) and §14 (K's wiring, the order).
- Salmon, Moraes, Dror & Shaw (2011), "Parallel random numbers: as easy as 1, 2, 3" (SC11): the
  Philox counter-based generator.
- Clopper & Pearson (1934), Biometrika 26:404–413: the interval on each rate.
"""

from __future__ import annotations

import json
import math
import resource
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from fractions import Fraction
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
from scipy.stats import binom

from gcpsig.acquisition._gcp_format import (
    TRIAL_SIZE,
    TRIAL_THEORETICAL_MEAN,
    UNSYNCHRONISED_EGGS,
)
from gcpsig.acquisition.phase1_run import (
    REGISTRY_SNAPSHOT_SHA256,
    Contact,
    LockState,
    contact_failures,
)
from gcpsig.alternatives import auxiliary as aux
from gcpsig.alternatives.egghosts import Period
from gcpsig.config import MAIN_SET, RNG_SEED
from gcpsig.controls import era_freeze as ef
from gcpsig.controls.runners import era_check as era
from gcpsig.controls.runners.level_locus_followup import clopper_pearson
from gcpsig.controls.runners.null_stream import TYPE_I_RATE_LEVEL
from gcpsig.eventset.epochs import ERA_EPOCH_COUNTS, RosterEpochs
from gcpsig.eventset.index import DAY_SECONDS, ArchiveIndex, DayCells
from gcpsig.eventset.matching import MatchedWindow
from gcpsig.eventset.plan import PlannedWindow
from gcpsig.mmd.permutation import (
    B_PREREG,
    linear_sum_permutation_test,
    require_prereg_permutations,
)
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
#: A run's kinds: §9.5's calibration after R, the pre-R pilot (a dated measurement at its own seed)
#: and a synthetic stand-in (a dry run of the real one). Only a real run's verdict registers E.
REAL_KIND: Final[str] = "real"
PILOT_KIND: Final[str] = "pilot"
STAND_IN_KIND: Final[str] = "synthetic_stand_in"
#: The sizing's bracket: ``a_max`` = 4 read first, 8 reads in all (the owner's decision of
#: 2026-12-06, the note's Q6). A target out of reach in it is reported and goes back to the owner;
#: the run does not widen it.
A_MAX: Final[float] = 4.0
SIZING_STEPS: Final[int] = 8
#: The sizing's replicates a read (the design note's §6, "The replicates. 400."), the real run's
#: count, which its verdict's reader holds it to (:data:`REGISTERED_ECHO`; 2026-12-07).
SIZING_REPLICATES: Final[int] = 400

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

#: §9.5's sizing reach probe (2026-12-07): the sizing's first read alone, at the bracket's top
#: (``a_max``) on the real sizing's geometry and count, a dated pre-R measurement of whether the
#: real sizing can reach its target. If it cannot, §9.5 selects no E and returns to the owner
#: (amendment 2026-12-07, third entry), so the owner reads this before choosing G and R. It sizes
#: no plant and selects nothing; its record is :class:`SizingReachResult` under
#: :data:`SIZING_PROBE_ID`, which K's writer never reads.
PROBE_KIND: Final[str] = "sizing_probe"
#: The probe's seed, a dated measurement's own (amendment 2026-10-08), fixed here before any
#: replicate and different from every other seed §9.5 draws from: ``RNG_SEED`` (the real run's and
#: a stand-in's), :data:`MEASUREMENT_SEED` (the pilot's) and the sizing-engine bench's 2026120634
#: (``scripts/study1_era_engine_bench.py``).
PROBE_SEED: Final[int] = 2026120701
#: The control id the probe's record carries, apart from :data:`E_CALIBRATION_ID`.
SIZING_PROBE_ID: Final[str] = "§9.5 (sizing reach probe)"
#: The probe's diagnostic reads beyond the bracket (the owner's request, 2026-12-07): a = 40 and
#: a = 400, on the same replicates, matches, trial keys and permutation seeds as its read at a_max,
#: so every difference between the three reads is paired. They are recorded as diagnosis and decide
#: nothing (:func:`diagnostic_beyond_bracket`): whether the real sizing reaches is read at a_max = 4
#: alone, and the bracket's a_max stays 4.
PROBE_DIAGNOSTIC_MAGNITUDES: Final[tuple[float, ...]] = (40.0, 400.0)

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

    #: The E selected; ``None`` where the largest difference is zero or below (amendment
    #: 2026-12-07, third entry).
    selected: int | None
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
    fourth entry, item 7). Where the largest difference is zero or below, no E separates a planted
    imbalance from a clean archive, and none is selected (``selected`` is ``None``; the E's at the
    maximum are still recorded): §9.5, "If the largest difference is zero or below [...] no E is
    selected: nothing is written to ``configs/registered.yaml`` for E, lock-in waits, and the
    decision returns to the protocol owner" (amendment 2026-12-07, third entry).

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
    selected = tied[0] if best > 0 else None
    return EpochCountSelection(selected=selected, differences=diffs, tied=tied)


def rate(k: int, n: int) -> dict[str, Any]:
    """Return a rate with its Clopper–Pearson 95% interval, as the report carries it."""
    return {"k": k, "n": n, "rate": k / n if n else None, "interval": clopper_pearson(k, n)}


def sizing_reach(state: SizingState) -> dict[str, Any]:
    """Return the sizing's first read as the reach probe reports it (:data:`PROBE_KIND`).

    The magnitude read (``a``, the bracket's top), its Type-I (the share of p below Test A's
    level, :func:`type_i_count`) with its Clopper–Pearson 95% interval (:func:`rate`), the target,
    and whether the read reaches it. ``reaches`` is the bisection's own verdict on that one read,
    :func:`sizing_state` at one step, so the probe says what the real sizing would conclude from
    the same count: at a share below the target the real run stops there and selects no E
    (amendment 2026-12-07, third entry).

    Raises
    ------
    ValueError
        If the first read is not recorded yet.
    """
    if not state.path:
        raise ValueError("the sizing's first read is not recorded")
    a, k, n = state.path[0]
    first = sizing_state({a: (k, n)}, a_max=a, steps=1)
    return {
        "a": a,
        "type_i": rate(k, n),
        "target": str(TARGET_TYPE_I),
        "reaches": first.reachable is True,
    }


def span_position(start: datetime, duration_seconds: int) -> float:
    """Return a window's mean position in the drift's span, over the seconds it reads.

    ``(t − t0)/(t1 − t0)`` averaged over the window's seconds ``start`` to
    ``start + duration_seconds − 1``, t0 and t1 the drift's span (:data:`DRIFT_START`,
    :data:`DRIFT_END`). The planted scale is linear in t (:func:`drift_scale`), so the window's mean
    planted variance scale is ``1 + a`` times this.
    """
    t0, t1 = DRIFT_START.timestamp(), DRIFT_END.timestamp()
    return (start.timestamp() + (duration_seconds - 1) / 2 - t0) / (t1 - t0)


def span_positions(record: Mapping[str, Any]) -> dict[str, Any]:
    """Return a sizing match's mean span positions: its events', its baselines' and the difference.

    Each window as the pooled Test A reads it (:func:`gcpsig.controls.era_freeze.placement_contrast`,
    one row an event window and one a baseline window), at :func:`span_position`. The difference is
    the baselines' mean minus the events'; at a magnitude ``a`` it gives the drift's first-order
    contrast (:func:`first_order_contrast`).

    Raises
    ------
    ValueError
        If the match has no event or no baseline.
    """
    events: list[float] = []
    baselines: list[float] = []
    for window, match in ef.placement_contrast(record):
        events.append(span_position(window.t_start, window.duration_seconds))
        baselines.extend(span_position(b, match.duration_seconds) for b in match.baselines)
    if not events or not baselines:
        raise ValueError(
            f"replicate {record.get('replicate')!r}: a match with {len(events)} events and "
            f"{len(baselines)} baselines has no contrast"
        )
    e, b = float(np.mean(events)), float(np.mean(baselines))
    return {
        "replicate": int(record["replicate"]),
        "events": e,
        "baselines": b,
        "baselines_minus_events": b - e,
    }


def first_order_contrast(
    positions: Sequence[Mapping[str, Any]], magnitude: float
) -> dict[str, Any]:
    """Return the drift's first-order contrast at ``magnitude`` over the replicates' matches.

    Per replicate, the relative difference of the mean planted variance scale between its
    baselines and its events, ``a·(b − e)/(1 + a·e)`` with ``e`` and ``b`` their mean span positions
    (:func:`span_positions`): the mean variance contrast Test A sees at first order. Its mean, least
    and greatest over the replicates.

    Raises
    ------
    ValueError
        If no replicate is given.
    """
    if not positions:
        raise ValueError("no replicate's span positions")
    a = float(magnitude)
    values = [
        a * float(p["baselines_minus_events"]) / (1.0 + a * float(p["events"])) for p in positions
    ]
    return {"mean": float(np.mean(values)), "least": min(values), "greatest": max(values)}


def span_record(positions: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Return the probe's span positions as its record carries them.

    The drift's span, each replicate's (:func:`span_positions`), and the difference's mean, least
    and greatest.

    Raises
    ------
    ValueError
        If no replicate is given.
    """
    if not positions:
        raise ValueError("no replicate's span positions")
    differences = [float(p["baselines_minus_events"]) for p in positions]
    return {
        "span": [DRIFT_START.isoformat(), DRIFT_END.isoformat()],
        "replicates": [dict(p) for p in positions],
        "baselines_minus_events": {
            "mean": float(np.mean(differences)),
            "least": min(differences),
            "greatest": max(differences),
        },
    }


def diagnostic_beyond_bracket(
    counts: Mapping[float, tuple[int, int]],
    positions: Sequence[Mapping[str, Any]],
    *,
    a_max: float,
) -> dict[str, Any]:
    """Return the probe's reads beyond the bracket as diagnosis that decides nothing.

    Each magnitude above ``a_max`` (:data:`PROBE_DIAGNOSTIC_MAGNITUDES`), in order: its Type-I with
    its Clopper–Pearson 95% interval (:func:`rate`) and the drift's first-order contrast beside it
    (:func:`first_order_contrast`). ``decides`` is ``False`` and no read carries a ``reaches``:
    whether the sizing reaches its target is the bisection's first read at ``a_max`` alone
    (:func:`sizing_reach`), and a read beyond the bracket moves nothing §9.5 decides.

    Raises
    ------
    ValueError
        If a magnitude is not above ``a_max``, or a count is impossible.
    """
    reads = []
    for a, (k, n) in sorted(counts.items()):
        if not float(a) > float(a_max):
            raise ValueError(f"a diagnostic read at a = {a} is not beyond the bracket's {a_max}")
        if not (n > 0 and 0 <= k <= n):
            raise ValueError(f"an impossible count at {a}: {k} of {n}")
        reads.append(
            {
                "a": float(a),
                "type_i": rate(int(k), int(n)),
                "first_order_contrast": first_order_contrast(positions, float(a)),
            }
        )
    return {"decides": False, "a_max": float(a_max), "reads": reads}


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


# ------------------------------------------------------------------------------------- the verdict


#: The construction a real run's verdict echoes (``config_echo``), each value §9.5's, Appendix A's
#: or the owner's decision recorded in the design note: the run's seed, §4.3's main set, the pinned
#: registry snapshot, §7.8-D2's 200 placements a group, B = 10,000, §9.5's grid, the bracket (Q6),
#: the sizing's 400 replicates a read (the note's §6; held since 2026-12-07), a plant that is sized
#: and not given, the sum engine for the sizing (Q12) and no exploratory reason. G and R (``sets``, ``redraws``; the note's open Q1 and Q7) are the owner's and are not
#: held to a value here; the checks must number them.
REGISTERED_ECHO: Final[dict[str, Any]] = {
    "kind": REAL_KIND,
    "seed": int(RNG_SEED),
    "first": MAIN_SET[0].isoformat(),
    "last": MAIN_SET[1].isoformat(),
    "registry_sha256": REGISTRY_SNAPSHOT_SHA256,
    "replicates": int(ef.PLACEMENTS_PER_EPOCH),
    "n_permutations": int(B_PREREG),
    "epochs": list(E_GRID),
    "a_max": A_MAX,
    "sizing_steps": SIZING_STEPS,
    "sizing_replicates": SIZING_REPLICATES,
    "magnitude": None,
    "sizing_engine": SIZING_ENGINE_SUM,
    "exploratory_reason": None,
}


#: Why a verdict that reads selects no E, as it records it (``no_selection``): §9.5's two causes
#: (amendment 2026-12-07, third entry). The plant out of reach in the bracket (the design note's
#: Q6): its Type-I stays below 0.10 at ``a_max``, so no planted archive is read and no check runs.
NO_SELECTION_OUT_OF_REACH: Final[str] = "plant_out_of_reach"
#: No E separates the archives: the largest P(adopt | planted) − P(adopt | clean) is zero or below.
NO_SELECTION_NO_SEPARATION: Final[str] = "no_e_separates"


class EpochCountUndecidedError(ValueError):
    """§9.5 reached no E, so there is none to register: the reader refuses rather than pick one.

    §9.5 (amendment 2026-12-07, third entry): "If the largest difference is zero or below, or if
    the planted archive cannot reach the target Type-I within the design note's bracket, no E is
    selected: nothing is written to ``configs/registered.yaml`` for E, lock-in waits, and the
    decision returns to the protocol owner, recorded as an amendment." ``cause`` names which:
    :data:`NO_SELECTION_OUT_OF_REACH` or :data:`NO_SELECTION_NO_SEPARATION`, as the verdict records
    it. A verdict whose sizing is unfinished, or whose read is short of the grid, is not one
    ``compose`` writes and is refused as not reading (:func:`verdict_failures`), not as undecided.
    """

    def __init__(self, cause: str, message: str) -> None:
        super().__init__(message)
        self.cause = cause


class EggHostsNotLockedError(ValueError):
    """The auxiliary manifest pins no egg-host file yet, so no real §9.5 verdict can be read.

    A real run reads the egg-host locked file (``data/auxiliary/egghosts_locked.csv``), whose
    sha256 ``configs/auxiliary_manifest.yaml`` pins once the owner's mapping review is done
    (:mod:`gcpsig.alternatives.auxiliary`). Until it does, a verdict cannot be held to the file
    the protocol locks, and it is refused with this type rather than read (2026-12-07).
    """


#: The manifest the egg-host file's sha256 is read from, at call time
#: (:data:`gcpsig.alternatives.auxiliary.DEFAULT_MANIFEST_PATH`, committed at R).
AUXILIARY_MANIFEST: Path = aux.DEFAULT_MANIFEST_PATH
#: The manifest's name for the egg-host locked file.
EGGHOSTS_DATASET: Final[str] = "egghosts"


def locked_egghosts_sha256() -> str:
    """Return the sha256 :data:`AUXILIARY_MANIFEST` pins for the egg-host locked file.

    Raises
    ------
    EggHostsNotLockedError
        If the manifest pins none yet (the egg-host lock is pending the owner's mapping review).
    ValueError
        If the manifest is not in its form (:func:`gcpsig.alternatives.auxiliary.read_manifest`).
    """
    sha = aux.read_manifest(AUXILIARY_MANIFEST)[EGGHOSTS_DATASET]
    if sha is None:
        raise EggHostsNotLockedError(
            f"{AUXILIARY_MANIFEST} pins no egg-host file yet: the egg-host lock is pending the "
            "owner's mapping review, so no real §9.5 verdict can be held to the file it locks"
        )
    return sha


def egghosts_failures(echo: Mapping[str, Any]) -> list[str]:
    """Return why the egg-host file a verdict's plan read is not the locked one; empty if it is.

    The plan records the locked file it read as ``{"egghosts_locked": path, "sha256": digest}``
    (``scripts/study1_e_calibration.py``'s ``_periods``); a draft snapshot read under the draft
    mapping is not the locked file.

    Raises
    ------
    EggHostsNotLockedError
        If the manifest pins no egg-host file yet (:func:`locked_egghosts_sha256`).
    """
    locked = locked_egghosts_sha256()
    source = echo.get("egghosts")
    if not isinstance(source, Mapping) or "egghosts_locked" not in source:
        return ["it read no egg-host locked file: a draft snapshot, or nothing"]
    if source.get("sha256") != locked:
        return [
            f"its egg-host file's sha256 {source.get('sha256')!r} is not the one the auxiliary "
            f"manifest pins, {locked}"
        ]
    return []


def no_selection_of(state: SizingState, selection: Mapping[str, Any] | None) -> str | None:
    """Return why a composed calibration selects no E, as its verdict records it, or ``None``.

    :data:`NO_SELECTION_OUT_OF_REACH` where the bisection found the target out of reach;
    :data:`NO_SELECTION_NO_SEPARATION` where the selection over the whole grid selected none
    (:func:`select_epoch_count`); ``None`` otherwise, an E selected or no selection made (the
    pilot, a partial grid). Amendment 2026-12-07, third entry.
    """
    if state.reachable is False:
        return NO_SELECTION_OUT_OF_REACH
    if selection is not None and selection.get("selected") is None:
        return NO_SELECTION_NO_SEPARATION
    return None


@dataclass(frozen=True)
class ECalibrationResult:
    """A composed §9.5 calibration, as its verdict records it (``scripts/study1_e_calibration.py``).

    The envelope's ``git_commit`` is the commit ``compose`` ran at, which every record and the plan
    must name; its import manifest ties the verdict to R (the lock-in gate's rule).
    """

    #: :data:`REAL_KIND`, :data:`PILOT_KIND` or :data:`STAND_IN_KIND`.
    kind: str
    #: The plan's construction: its kind, seed, span, inputs' hashes, counts, bracket, c, engine,
    #: reason, the commit it was written at (``plan_commit``), its bytes' sha256 and the lock
    #: state it was admitted under (``lock_state``; ``None`` for a pilot or a stand-in).
    config_echo: Mapping[str, Any]
    #: The lock state ``compose`` was admitted under; ``None`` for a pilot or a stand-in.
    lock_state: Mapping[str, Any] | None
    seed: int
    c_phi: float
    #: The planted archive's magnitude: the sized one, or the pilot's or a stand-in's given one.
    magnitude: float | None
    #: The bisection: ``engine``, ``path`` (``[a, rejections, replicates]`` a read), ``sized``,
    #: ``reachable`` and ``open``.
    sizing: Mapping[str, Any]
    #: Each E's P(adopt) on each archive, with its Clopper-Pearson interval (:func:`rate`).
    rates: Mapping[str, Any]
    #: ``selected``, ``tied`` and ``differences``; ``None`` for the pilot, a partial grid or a
    #: plant out of reach. ``selected`` is ``None`` where no E separates the archives.
    selection: Mapping[str, Any] | None
    #: Why no E is selected (:func:`no_selection_of`): :data:`NO_SELECTION_OUT_OF_REACH`,
    #: :data:`NO_SELECTION_NO_SEPARATION`, or ``None`` (amendment 2026-12-07, third entry).
    no_selection: str | None
    #: One entry a check: ``E``, ``set``, ``redraw``, ``merged_epochs`` and ``adopt`` by archive.
    checks: Sequence[Mapping[str, Any]]
    #: Each (E, set)'s merged epoch count, keyed ``E05/g00``.
    merged_epoch_counts: Mapping[str, int]
    #: Each piece's price (wall seconds, peak memory).
    cost: Mapping[str, Any]
    features_s_per_window: Mapping[str, float]


@dataclass(frozen=True)
class SizingReachResult:
    """§9.5's sizing reach probe, as its record carries it (:data:`SIZING_PROBE_ID`).

    Written by ``scripts/study1_e_calibration.py``'s ``compose`` on a probe's plan
    (:data:`PROBE_KIND`): the sizing's first read alone, at the bracket's top. It sizes no plant,
    runs no check and selects nothing, and it is not §9.5's verdict: K's writer reads E from
    :data:`E_CALIBRATION_ID` alone.
    """

    #: :data:`PROBE_KIND`.
    kind: str
    #: The plan's construction (the driver's ``ECHOED``), the commit it was written at
    #: (``plan_commit``) and its bytes' sha256.
    config_echo: Mapping[str, Any]
    seed: int
    c_phi: float
    n_permutations: int
    #: The bisection at its first read: ``engine``, ``path``, ``sized``, ``reachable``, ``open``
    #: (:func:`sizing_record_of`).
    sizing: Mapping[str, Any]
    #: The read that decides, at ``a_max``: ``a``, ``type_i`` with its interval, ``target`` and
    #: ``reaches`` (:func:`sizing_reach`), and the drift's ``first_order_contrast`` beside it.
    reach: Mapping[str, Any]
    #: The reads beyond the bracket, at :data:`PROBE_DIAGNOSTIC_MAGNITUDES` on the same replicates:
    #: each Type-I with its interval and contrast, ``decides`` ``False``
    #: (:func:`diagnostic_beyond_bracket`).
    diagnostic_beyond_bracket: Mapping[str, Any]
    #: Each replicate's match's mean span positions, events and baselines (:func:`span_record`).
    span_positions: Mapping[str, Any]
    #: Each piece's price (wall seconds, peak memory): the sizing's match, features and Test A at
    #: a_max, and the diagnostic reads' features and Test A.
    cost: Mapping[str, Any]


def adoption_counts(
    checks: Iterable[Mapping[str, Any]],
) -> dict[int, dict[str, list[bool]]]:
    """Return each E's adoptions by archive, in the checks' order."""
    adoptions: dict[int, dict[str, list[bool]]] = {}
    for check in checks:
        for archive in ARCHIVES:
            adoptions.setdefault(int(check["E"]), {}).setdefault(archive, []).append(
                bool(check["adopt"][archive])
            )
    return adoptions


def rates_and_selection(
    checks: Sequence[Mapping[str, Any]], *, kind: str
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Return each E's rates and §9.5's selection from the checks, as ``compose`` records them.

    The selection is :func:`select_epoch_count`'s over every E of the grid, and ``None`` for the
    pilot or a read that does not cover the grid.
    """
    adoptions = adoption_counts(checks)
    rates = {
        str(n): {a: rate(sum(v), len(v)) for a, v in by.items()} for n, by in adoptions.items()
    }
    if kind == PILOT_KIND or sorted(adoptions) != list(E_GRID):
        return rates, None
    chosen = select_epoch_count(
        {n: {a: (sum(v), len(v)) for a, v in by.items()} for n, by in adoptions.items()}
    )
    return rates, {
        "selected": chosen.selected,
        "tied": list(chosen.tied),
        "differences": {str(k): str(v) for k, v in chosen.differences.items()},
    }


def sizing_record_of(state: SizingState, engine: str) -> dict[str, Any]:
    """Return the bisection's state as the verdict records it."""
    return {
        "engine": engine,
        "path": [[a, k, n] for a, k, n in state.path],
        "sized": state.sized,
        "reachable": state.reachable,
        "open": state.next_magnitude is not None,
    }


def order_failures(state: LockState) -> list[str]:
    """Return why §9.5's real run may not run in ``state``; empty inside the Lock-in clause's window.

    After R: the pre-registration records R, the step's commit contains it, and ``src/`` and the
    driver are R's (:func:`gcpsig.acquisition.phase1_run.contact_failures`; §9.5 reads no archive
    file, so R's conditions are the tuning set's, which are R's alone). Before K: no commit has
    added ``configs/registered.yaml``, since K writes the E this run selects (the order §9.1, then
    §9.5's sizing and read, then K: the note's Q3).
    """
    failures = contact_failures(state, Contact.TUNING)
    if state.calibration_commit is not None:
        failures.append(
            f"the calibration commit K {state.calibration_commit[:12]} has added "
            "configs/registered.yaml: §9.5 selects the E that K writes, so it runs before K"
        )
    return failures


def _json(value: Any) -> Any:
    return json.loads(json.dumps(value))


def echo_deviations(echo: Mapping[str, Any]) -> list[str]:
    """Return each key of :data:`REGISTERED_ECHO` an echo does not hold at its registered value."""
    return [
        f"{key}: expected {want!r}, got {echo.get(key, '<missing>')!r}"
        for key, want in REGISTERED_ECHO.items()
        if _json(echo.get(key)) != _json(want)
    ]


def _lock_state_failures(where: str, record: Any) -> list[str]:
    if not isinstance(record, Mapping):
        return [f"{where} records no lock state"]
    try:
        state = LockState(**record)
    except TypeError:
        return [f"{where}'s lock state is not one"]
    return [f"{where} ran outside the Lock-in clause's window: {f}" for f in order_failures(state)]


def _check_failures(
    checks: Sequence[Mapping[str, Any]], echo: Mapping[str, Any], merged: Mapping[str, Any]
) -> list[str]:
    """Return why the checks are not one a (E, set, redraw) of the grid; empty if they are."""
    try:
        sets, redraws = int(echo["sets"]), int(echo["redraws"])
        seen = sorted((int(c["E"]), int(c["set"]), int(c["redraw"])) for c in checks)
    except (KeyError, TypeError, ValueError):
        return ["its checks or its counts cannot be read"]
    want = [(n, g, d) for n in E_GRID for g in range(sets) for d in range(redraws)]
    if seen != want:
        return [f"its checks are not one a (E, set, redraw) over E {E_GRID}, G = {sets}, {redraws}"]
    failures: list[str] = []
    for c in checks:
        where = f"check E = {c['E']}, set {c['set']}, redraw {c['redraw']}"
        adopt = c.get("adopt")
        if not isinstance(adopt, Mapping) or any(type(adopt.get(a)) is not bool for a in ARCHIVES):
            failures.append(f"{where} records no adoption")
        count = merged.get(f"E{int(c['E']):02d}/g{int(c['set']):02d}")
        if type(c.get("merged_epochs")) is not int or c["merged_epochs"] < 1:
            failures.append(f"{where} records no epoch count")
        elif count != c["merged_epochs"]:
            failures.append(f"{where}: its merge is not its set's")
    return failures


def verdict_failures(envelope: Mapping[str, Any], *, c_phi: float | None) -> list[str]:
    """Return every way ``envelope`` is not a real §9.5 verdict ``compose`` wrote; empty if none.

    Its control id is :data:`E_CALIBRATION_ID` and its kind a real run's, not the pilot's or a
    stand-in's. Its echo is :data:`REGISTERED_ECHO`'s, its c the one it ran at, and the event-set
    verdict's selected c where ``c_phi`` is given. The plan and ``compose`` were each admitted
    inside the Lock-in clause's window (:func:`order_failures`) and the plan was written at the
    verdict's commit. The bisection's state is :func:`sizing_state`'s on its own path and finished,
    and the plant the sized magnitude. With the target reached, the checks are one a (E, set,
    redraw) of the grid and the rates and the selection are what they give
    (:func:`rates_and_selection`); out of reach, no check is recorded and nothing is selected. Two
    verdicts read and select no E (amendment 2026-12-07, third entry): the plant out of reach, and a
    read whose largest difference is zero or below; each records its cause (``no_selection``,
    :func:`no_selection_of`). That R's code ran is the import tie's
    (:func:`gcpsig.controls.runners._verdict.import_tie_failures`), read by its readers with R.

    Since 2026-12-07 it also holds the sizing to the registered count, 400 replicates a read (the
    echo's ``sizing_replicates``, :data:`REGISTERED_ECHO`, and every read on its path), and the
    egg-host file its plan read to the sha256 the auxiliary manifest pins
    (:func:`egghosts_failures`).

    Raises
    ------
    EggHostsNotLockedError
        For a real run's verdict, while the manifest pins no egg-host file: it is not read.
    """
    if envelope.get("control_id") != E_CALIBRATION_ID:
        return [f"its control id is {envelope.get('control_id')!r}, not {E_CALIBRATION_ID!r}"]
    result = envelope.get("result")
    if not isinstance(result, Mapping):
        return ["it has no result"]
    if result.get("kind") != REAL_KIND:
        return [
            f"it is a {result.get('kind')!r} run's, not a real one's: only §9.5's real run sets E"
        ]
    echo, sizing = result.get("config_echo"), result.get("sizing")
    checks, merged = result.get("checks"), result.get("merged_epoch_counts")
    if not (
        isinstance(echo, Mapping)
        and isinstance(sizing, Mapping)
        and isinstance(checks, list)
        and isinstance(merged, Mapping)
    ):
        return ["its result lacks the echo, the sizing, the checks or the merge counts"]
    failures = [f"its echo is off the registered construction, {d}" for d in echo_deviations(echo)]
    failures += egghosts_failures(echo)
    if echo.get("c_phi") != result.get("c_phi") or result.get("seed") != echo.get("seed"):
        failures.append("its c or its seed is not its plan's")
    if c_phi is not None and result.get("c_phi") != c_phi:
        failures.append(f"it ran at c = {result.get('c_phi')}, not the selected c = {c_phi}")
    if echo.get("plan_commit") != envelope.get("git_commit"):
        failures.append("its plan was written at another commit than the verdict's")
    failures += _lock_state_failures("its plan", echo.get("lock_state"))
    failures += _lock_state_failures("its compose", result.get("lock_state"))
    if sizing.get("engine") != echo.get("sizing_engine"):
        failures.append("its sizing was scored on another engine than its plan's")
    if failures:
        return failures
    try:
        path = {float(a): (int(k), int(n)) for a, k, n in sizing["path"]}
        state = sizing_state(path, a_max=float(echo["a_max"]), steps=int(echo["sizing_steps"]))
    except (KeyError, TypeError, ValueError) as unreadable:
        return [f"its sizing cannot be read ({unreadable})"]
    if _json(sizing_record_of(state, str(sizing["engine"]))) != _json(sizing):
        return ["its sizing is not what its own path gives under the bisection"]
    short = [(a, n) for a, _, n in state.path if n != echo.get("sizing_replicates")]
    if short:
        return [
            f"its sizing read {short} (a, replicates), not {echo.get('sizing_replicates')} a read"
        ]
    if state.reachable is None:
        return ["its sizing is not finished, so no plant was sized for its checks"]
    if result.get("magnitude") != state.sized:
        failures.append(f"its plant {result.get('magnitude')} is not the sized {state.sized}")
    if state.reachable is False:
        if checks or result.get("rates") or result.get("selection") is not None:
            failures.append("its plant is out of reach in the bracket, and it records a read")
        if "no_selection" not in result or result["no_selection"] != no_selection_of(state, None):
            failures.append(
                f"it records no E selected as {result.get('no_selection')!r}, not as "
                f"{NO_SELECTION_OUT_OF_REACH!r}"
            )
        return failures
    failures += _check_failures(checks, echo, merged)
    if failures:
        return failures
    rates, selection = rates_and_selection(checks, kind=REAL_KIND)
    if _json(rates) != _json(result.get("rates")):
        failures.append("its rates are not what its checks give")
    if _json(selection) != _json(result.get("selection")):
        failures.append(
            "its selection is not what its checks give (§9.5: the maximum, a tie low, none at zero "
            "or below)"
        )
    cause = no_selection_of(state, selection)
    if "no_selection" not in result or result["no_selection"] != cause:
        failures.append(
            f"it records no E selected as {result.get('no_selection')!r}, not {cause!r}"
        )
    return failures


def selected_epoch_count(envelope: Mapping[str, Any], *, c_phi: float | None) -> int:
    """Return the E a real §9.5 verdict selects, as K registers it.

    Raises
    ------
    ValueError
        Listing :func:`verdict_failures`, if the verdict is not a real run's that reads.
    EpochCountUndecidedError
        If it reads and selects no E, with its ``cause``: the plant out of reach in the bracket
        (the design note's Q6), or no E whose difference is above zero. No E is picked in its
        place, and the decision returns to the owner (amendment 2026-12-07, third entry).
    EggHostsNotLockedError
        While the auxiliary manifest pins no egg-host file (:func:`verdict_failures`).
    """
    failures = verdict_failures(envelope, c_phi=c_phi)
    if failures:
        raise ValueError("; ".join(failures))
    result = envelope["result"]
    sizing = result["sizing"]
    if result["no_selection"] == NO_SELECTION_OUT_OF_REACH:
        raise EpochCountUndecidedError(
            NO_SELECTION_OUT_OF_REACH,
            f"the plant's Type-I stays below {TARGET_TYPE_I} at a_max = {sizing['path'][0][0]}: the "
            "target is out of reach in the bracket, so no planted archive is read and §9.5 selects "
            "no E; the outcome goes back to the owner (the design note's Q6; amendment 2026-12-07, "
            "third entry)",
        )
    if result["no_selection"] == NO_SELECTION_NO_SEPARATION:
        differences = result["selection"]["differences"]
        raise EpochCountUndecidedError(
            NO_SELECTION_NO_SEPARATION,
            f"no E separates the archives: the largest P(adopt | planted) - P(adopt | clean) is "
            f"{max(Fraction(v) for v in differences.values())}, zero or below, so §9.5 selects no E "
            "and the decision returns to the owner (amendment 2026-12-07, third entry)",
        )
    return int(result["selection"]["selected"])
